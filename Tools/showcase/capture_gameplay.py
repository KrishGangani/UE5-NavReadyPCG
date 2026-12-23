"""Real-time capture of the Showcase for the gameplay video (media only; run it through tools/capture_exclusive.py).

    python -I -u Tools/showcase/capture_gameplay.py takes [--rest 240] [--only before|after] [--cvars ...]
    python -I -u Tools/showcase/capture_gameplay.py probe [--switch 0] [--trees 0.6 --plants 0.5 --reach 8000]

The gameplay video joins two runs of the packaged Showcase build, one uncoordinated (the benchmark's B0) and one with
NavReady, recorded from the same moment of the same schedule (make_videos.py "retime"). For each run:
  0. The machine rests --rest seconds (GPU temperature printed): nothing else runs, both job lanes are held.
  1. The game opens the Showcase map live (-NRShowcaseLive, NRShowcaseDirector.h) in a borderless 1920x1080 window at the
     top-left of the display, capped at 60 fps. The forest grows again every CYCLE_SECONDS: the same cells, seeds and
     camera path in every run. -NRShowcaseSwitch decides the mode: 0 = NavReady only, a large number = B0 only.
  2. --wait seconds after the schedule started (shaders, Lumen and the window settle), --seconds of the window are
     recorded with ffmpeg's gfxcapture source (Windows Graphics Capture: it follows the window, not the desktop). Every
     frame the game presents is written once, with the time it reached the desktop (-fps_mode passthrough; max_framerate =
     the display's refresh rate). make_videos.py "retime" turns the frames into a 60 fps file. NVENC, CQ 14.
  3. The game is stopped by its process id; <take>.json records the settings.
Probe: no recording. The run uses the CSV profiler (-csvCaptureFrames=, CsvProfiler.cpp:5177) and exits when it is
  complete (-ExitAfterCsvProfiling, :4309). Judged on the part of a cycle that a take would use: GPU median 13 ms or less,
  frame time p99 18.5 ms or less, no frame over 25 ms. No take before a probe passes.
Render cost: --cvars is set for this process only, with device-profile priority (-dpcvars=,
  DeviceProfileManager.cpp:737-768). No config file is written.
The results of this project come from the benchmark batches (Benchmarks/), never from this capture.
Adapted from UE5-AnimEventClock's Showcase pipeline.
"""
import argparse
import csv
import ctypes
import datetime as dt
import glob
import json
import os
import re
import statistics
import subprocess
import sys
import time

# Per-monitor-v2 DPI awareness for this script, so window rectangles are physical pixels.
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
GAME_DIR = os.path.join(ROOT, "Build_Showcase", "Windows", "NavReadyPCG")
EXE = os.path.join(GAME_DIR, "Binaries", "Win64", "NavReadyPCG.exe")
CSV_DIR = os.path.join(GAME_DIR, "Saved", "Profiling", "CSV")
CAPTURES = os.path.join(ROOT, "Portfolio", "Video", "_capture")
MAP = "/Game/Showcase/Maps/Showcase"
W, H = 1920, 1080
TIMES = ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime")
START_LINE = "LogNRShowcase: Display: Live: cycle 0"
CYCLE_SECONDS = 25     # the last cell is ready 18.7 s into a cycle; the forest sinks in its last 0.8 s
COUNTED = 23.5         # the part of a cycle that the video shows, and that a probe judges
CVARS = ("r.Shadow.Virtual.Enable=1,sg.GlobalIlluminationQuality=2,sg.ReflectionQuality=2,sg.ShadowQuality=2,sg.EffectsQuality=2,"
         "r.Shadow.Virtual.OnePassProjection.MaxLightsPerPixel=32,r.Shadow.Virtual.SMRT.RayCountLocal=0,"
         "r.Shadow.Virtual.ResolutionLodBiasLocalMoving=2,r.ScreenPercentage=67")
TAKES = {"before": 1000, "after": 0}     # -NRShowcaseSwitch: the cycle from which NavReady is on
STAMP = re.compile(r"^\[(\d{4})\.(\d\d)\.(\d\d)-(\d\d)\.(\d\d)\.(\d\d):(\d{3})\]")   # UTC (LogTimes=UTC is the engine's default)


def find_window(timeout_s):
    """The game's top-level window (class UnrealWindow) once its client area is W x H at the top-left of the screen and has
    kept the same size for three polls; (hwnd, client rect in pixels)."""
    user32 = ctypes.windll.user32
    end = time.time() + timeout_s
    hwnd, client, same = None, None, 0
    while time.time() < end:
        hwnd = user32.FindWindowW("UnrealWindow", None)
        if hwnd:
            rect = (ctypes.c_long * 4)()
            user32.GetClientRect(hwnd, rect)
            pt = (ctypes.c_long * 2)(0, 0)
            user32.ClientToScreen(hwnd, pt)
            now = (pt[0], pt[1], rect[2], rect[3])
            same = same + 1 if now == client else 0
            client = now
            if same >= 2 and client == (0, 0, W, H):
                break
        time.sleep(0.5)
    return hwnd, client


def keep_timer_resolution(pid):
    """Tells Windows to honour this process's 1 ms timer request always (SetProcessInformation, ProcessPowerThrottling,
    IGNORE_TIMER_RESOLUTION off). The engine's frame limiter sleeps until 2 ms before the frame is due (UnrealEngine.cpp,
    UpdateTimeAndHandleMaxTickRate) and asks for a 1 ms timer (WindowsPlatformMisc.cpp:1076); Windows 11 may ignore that
    for a process whose window is covered. A sleep then ends on the 15.6 ms timer: a 60 fps cap gave a 17/17/29 ms cycle."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x0200, False, pid)          # PROCESS_SET_INFORMATION
    state = (ctypes.c_ulong * 3)(1, 0x4, 0)                  # version, control mask, state mask
    ok = bool(handle) and bool(kernel.SetProcessInformation(handle, 4, state, ctypes.sizeof(state)))
    if handle:
        kernel.CloseHandle(handle)
    print("timer policy set" if ok else f"timer policy NOT set (error {ctypes.get_last_error()})", flush=True)


def keep_on_top(hwnd):
    """Puts the game's window above every other window without moving, sizing or activating it, so nothing covers it."""
    user32 = ctypes.windll.user32
    user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
    ok = user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)   # NOSIZE, NOMOVE, NOACTIVATE
    print(f"window on top: {bool(ok)}", flush=True)


def display_refresh_hz():
    """The primary display's refresh rate (GetDeviceCaps VREFRESH = 116)."""
    hdc = ctypes.windll.user32.GetDC(0)
    hz = ctypes.windll.gdi32.GetDeviceCaps(hdc, 116)
    ctypes.windll.user32.ReleaseDC(0, hdc)
    return hz if hz > 1 else 60


def logged_time(log, text):
    """UTC time of the first log line that holds text, or None."""
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = STAMP.match(line) if text in line else None
                if m:
                    y, mo, d, h, mi, s, ms = (int(g) for g in m.groups())
                    return dt.datetime(y, mo, d, h, mi, s, ms * 1000, tzinfo=dt.timezone.utc)
    return None


def game_command(args, log):
    # A packaged game is not DPI aware by default ([/Script/Engine.UserInterfaceSettings] bAllowHighDPIInGameMode=False,
    # BaseEngine.ini, read by FSlateApplication::InitHighDPI), so on a scaled display Windows would stretch the back
    # buffer. Turning it on for this run makes -ResX/-ResY physical pixels; -ForceRes stops the engine shrinking the window
    # to fit the work area (GameEngine.cpp:413-414). -novsync: UnrealEngine.cpp:2559. -FORCELOGFLUSH
    # (OutputDeviceFile.cpp:575) writes every log line at once, so this script sees the schedule start when it does.
    return [EXE, MAP, "-windowed", f"-ResX={W}", f"-ResY={H}", "-ForceRes", "-WinX=0", "-WinY=0",
            "-ini:Engine:[/Script/Engine.UserInterfaceSettings]:bAllowHighDPIInGameMode=True",
            "-ini:Game:[/Script/EngineSettings.GeneralProjectSettings]:bUseBorderlessWindow=True",
            "-ini:Engine:[/Script/Engine.RendererSettings]:r.GenerateMeshDistanceFields=True",
            "-NRShowcaseLive", f"-NRShowcaseCycle={CYCLE_SECONDS}", f"-NRShowcaseSwitch={args.switch}",
            f"-NRShowcasePlants={args.plants:g}", f"-NRShowcaseTrees={args.trees:g}", f"-NRShowcaseReach={args.reach}",
            f"-NRShowcaseSway={args.sway}", *(["-NRShowcaseNoPlantShadows"] if args.no_plant_shadows else []),
            # The engine's own on-screen warnings are off: they would sit in the picture. They stay in game.log.
            f"-ExecCmds=t.MaxFPS {args.max_fps},DisableAllScreenMessages", f"-abslog={log}", "-novsync", "-FORCELOGFLUSH", "-nosound", "-nosplash",
            "-traceautostart=0"] + \
        ([f"-dpcvars={args.cvars}"] if args.cvars else []) + \
        ([f"-csvCaptureFrames={args.probe_frames}", "-ExitAfterCsvProfiling"] if args.what == "probe" else [])


def summarize(values):
    v = sorted(values)
    return {"median": round(statistics.median(v), 2), "p99": round(v[int(0.99 * (len(v) - 1))], 2), "max": round(v[-1], 2)}


def report_probe(before):
    """The frames of the first whole cycle that a take would use: from just after its start (the frames that remove the old
    forest are never shown), COUNTED seconds long. Prints the times, the GPU passes and what the slow frames spent."""
    new = sorted(set(glob.glob(os.path.join(CSV_DIR, "*.csv"))) - before, key=os.path.getmtime)
    if not new:
        print("probe: no CSV written", flush=True)
        return 3
    csv.field_size_limit(1 << 30)            # the CSV's last row holds the run's metadata in one long field
    with open(new[-1], newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))
    head, events = rows[0], rows[0].index("EVENTS")
    start = next((i for i, row in enumerate(rows) if i and len(row) > events and "Cycle_1" in row[events]), None)
    if start is None:
        print("probe: the first whole cycle never started", flush=True)
        return 3
    data = []
    for row in rows[start + 6:start + 6 + int(COUNTED * 60)]:
        try:
            data.append([float(v or 0) if i != events else 0.0 for i, v in enumerate(row)])
        except ValueError:
            break                             # the metadata rows at the end
    column = {name: [row[i] for row in data] for i, name in enumerate(head)}
    frames = column["FrameTime"]
    result = {"frames": len(frames), "over_17_5_ms": sum(v > 17.5 for v in frames), "over_25_ms": sum(v > 25.0 for v in frames),
              **{k: summarize(column[k]) for k in TIMES}}
    print("PROBE", json.dumps(result), flush=True)
    ok = (len(frames) >= COUNTED * 55 and result["GPUTime"]["median"] <= 13.0 and result["FrameTime"]["p99"] <= 18.5
          and result["over_25_ms"] == 0)
    print("PROBE PASS" if ok else "PROBE MISS", flush=True)
    passes = sorted(((round(statistics.median(v), 2), k) for k, v in column.items() if k.startswith("GPU/")), reverse=True)
    print("GPU medians", passes[:16], flush=True)
    parts = ("GameThreadTime", "Exclusive/GameThread/Tickables", "Exclusive/GameThread/NavReady", "NRShowcase/Director",
             "Exclusive/GameThread/NavigationBuild")
    worst = sorted(range(len(frames)), key=lambda i: -column["GameThreadTime"][i])[:14]
    for i in sorted(worst):
        print("SLOW", round(i / 60.0, 2), "s", {k.split("/")[-1]: round(column[k][i], 3) for k in parts if k in column}, flush=True)
    for k in parts[2:4]:
        if k in column:
            print("OWN", k, summarize(column[k]), flush=True)
    return 0 if ok else 8


def record(args, out, log, hwnd, client):
    """The game is running: wait for its schedule, record its window."""
    print(f"window {hwnd or 0:#x}, client area (x, y, w, h) = {client}", flush=True)
    if client != (0, 0, W, H):
        print(f"client area is not {W}x{H} at 0,0; refusing to record a scaled or clipped capture", flush=True)
        return 4, None
    end = time.time() + 60.0
    while logged_time(log, START_LINE) is None:
        if time.time() > end:
            print("the director never started its schedule", flush=True)
            return 5, None
        time.sleep(0.1)
    started = logged_time(log, START_LINE)
    time.sleep(max(0.0, args.wait - (dt.datetime.now(dt.timezone.utc) - started).total_seconds()))
    hz = display_refresh_hz()
    ff = ["ffmpeg", "-hide_banner", "-y", "-f", "lavfi",
          "-i", f"gfxcapture=hwnd={hwnd}:capture_cursor=0:max_framerate={hz},hwdownload,format=bgra",
          "-t", str(args.seconds), "-fps_mode", "passthrough", "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq",
          "-rc", "vbr", "-cq", "14", "-b:v", "0", "-pix_fmt", "yuv420p", "-map_metadata", "-1", out]
    print("FFMPEG", " ".join(ff), flush=True)
    start = dt.datetime.now(dt.timezone.utc)
    # High priority: a recorder that is scheduled late loses frames the game did present.
    code = subprocess.call(ff, creationflags=subprocess.HIGH_PRIORITY_CLASS)
    return code, {"capture_start_utc": start.isoformat(), "seconds": args.seconds, "wait_seconds": args.wait,
                  "first_cycle_utc": started.isoformat(), "cycle_seconds": CYCLE_SECONDS, "switch_cycle": args.switch,
                  "max_fps": args.max_fps, "plants": args.plants, "trees": args.trees, "reach": args.reach,
                  "plant_shadows": not args.no_plant_shadows, "sway": args.sway, "cvars": args.cvars, "capture_hz": hz,
                  "ffmpeg_exit": code}


def gpu_temperature():
    out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"], capture_output=True, text=True).stdout
    return out.strip() or "?"


def grab_window(log, hwnd, seconds):
    """One picture of the window, `seconds` after the schedule started, to check the framing and the text on screen. It is
    taken before the frames that the probe counts."""
    end = time.time() + 60.0
    while logged_time(log, START_LINE) is None and time.time() < end:
        time.sleep(0.2)
    time.sleep(seconds)
    subprocess.call(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"gfxcapture=hwnd={hwnd}:capture_cursor=0,hwdownload,format=bgra",
                     "-frames:v", "1", "-update", "1", os.path.join(CAPTURES, "probe.png")])


def one_run(args, out):
    """Starts the game, then records it (out) or lets the CSV profiler finish (probe). Returns an exit code."""
    log = os.path.join(CAPTURES, "game.log")
    if os.path.exists(log):
        os.remove(log)
    csv_before = set(glob.glob(os.path.join(CSV_DIR, "*.csv")))
    command = game_command(args, log)
    print(f"GAME ({gpu_temperature()} C)", " ".join(command), flush=True)
    game = subprocess.Popen(command)
    meta = None
    try:
        keep_timer_resolution(game.pid)
        hwnd, client = find_window(120)
        if hwnd:
            keep_on_top(hwnd)
        if args.what == "probe":
            grab_window(log, hwnd, args.shot_at)
            game.wait(timeout=400)
            return report_probe(csv_before)
        code, meta = record(args, out, log, hwnd, client)
    finally:
        if game.poll() is None:
            subprocess.call(["taskkill", "/T", "/F", "/PID", str(game.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            game.wait(timeout=180)             # until it is gone it holds game.log open; a busy PC needs long to clear it up
    if meta:
        with open(os.path.splitext(out)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
        print("META", json.dumps(meta), flush=True)
    return code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["takes", "probe"])
    ap.add_argument("--only", choices=list(TAKES))
    ap.add_argument("--rest", type=float, default=240.0, help="seconds without load before each take")
    ap.add_argument("--seconds", type=float, default=28.5)
    ap.add_argument("--wait", type=float, default=22.0, help="seconds between the start of the schedule and the recording")
    ap.add_argument("--switch", type=int, default=0, help="-NRShowcaseSwitch of a probe; a take sets its own")
    ap.add_argument("--plants", type=float, default=1.0, help="-NRShowcasePlants: share of the undergrowth around the cells")
    ap.add_argument("--trees", type=float, default=1.0, help="-NRShowcaseTrees: share of the trees and large rocks around the cells")
    ap.add_argument("--reach", type=int, default=0, help="-NRShowcaseReach: nothing around the cells further than this (cm; 0: all)")
    ap.add_argument("--no-plant-shadows", action="store_true", help="ferns, grass and twigs cast no shadow")
    ap.add_argument("--sway", type=int, default=6000, help="-NRShowcaseSway: plants further away than this (cm) stand still")
    ap.add_argument("--max-fps", type=int, default=60)
    ap.add_argument("--cvars", default=CVARS, help="-dpcvars= for this process only")
    ap.add_argument("--probe-frames", type=int, default=3500)
    ap.add_argument("--shot-at", type=float, default=11.0, help="probe: seconds of the schedule at which probe.png is taken")
    args = ap.parse_args()
    os.makedirs(CAPTURES, exist_ok=True)
    if args.what == "probe":
        return one_run(args, None)
    for name, switch in TAKES.items():
        if args.only and name != args.only:
            continue
        print(f"REST {args.rest:.0f} s before the {name} take ({gpu_temperature()} C)", flush=True)
        time.sleep(args.rest)
        args.switch = switch
        code = one_run(args, os.path.join(CAPTURES, f"take_{name}_raw.mkv"))
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
