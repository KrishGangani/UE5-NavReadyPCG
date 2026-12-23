"""Assemble the Showcase videos (media only; Pillow + numpy + ffmpeg, no engine).

    python -I make_videos.py cards
        Title card, bench card, end card and the caption overlays (Inter, drawn by Pillow) -> Portfolio/Video/_parts/
    python -I make_videos.py retime
        Portfolio/Video/_capture/take_before_raw.mkv and take_after_raw.mkv (capture_gameplay.py: two runs of the same
        schedule, B0 in one and NavReady in the other; every frame the game presented, with the time it reached the
        desktop) -> take_live_60.mkv: the same frames, in order, at a constant 60 fps, the second run after the first with
        a plain cut, plus take_live_60.json with the frame-pacing numbers of both.
    python -I make_videos.py gameplay
        Portfolio/Video/NavReadyPCG_Gameplay_1080p60.mp4: the two runs, 1920x1080 at 60 fps, labelled "before" and
        "after"; ambience only. Then counts the repeated frames of the finished file (gameplay_repeats.json); it must
        pass the smoothness rule.
    retime and gameplay take --accept: finish although the rule is missed. The figures are printed and saved all the same.
    python -I make_videos.py cinematic
        Portfolio/Video/NavReadyPCG_Cinematic_1440p.mp4: title, the Movie Render Queue shots (2560x1440, 30 fps), the bench
        card, end card; 0.8 s cross-fades; CC0 ambience plus a quiet CC0 music bed.
Both files: H.264 High, yuv420p, +faststart, no metadata (-map_metadata -1, and the muxer's own tags are switched off).
Every number on a card or caption comes from the bench: batch 2026-11-21_112845_final (B0 and NavReady, 16 cells, two runs
each; Explanation/09); none comes from the Showcase.
Adapted from UE5-SquadQuery's Showcase pipeline; the cards, captions and cut are this project's.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)     # python -I leaves the script's folder off the path
import measure_repeats  # noqa: E402  (same folder)
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(ROOT, "Tools", "fonts")
VIDEO = os.path.join(ROOT, "Portfolio", "Video")
PARTS = os.path.join(VIDEO, "_parts")
CAPTURES = os.path.join(VIDEO, "_capture")
GAMEPLAY = os.path.join(VIDEO, "NavReadyPCG_Gameplay_1080p60.mp4")
TAKE = os.path.join(CAPTURES, "take_live_60.mkv")
# The two raw takes: one whole cycle of each is used, from its start, so both halves show the same cells at the same moments
# with the same camera path.
HALVES = tuple(os.path.join(CAPTURES, f"take_{name}_raw.mkv") for name in ("before", "after"))
AFTER_START = 0.1
TAKE_SECONDS = 47.0    # length of the gameplay video: 23.5 s of each run's 25 s cycle, before the forest sinks again
# How a take's frames are placed on the 60 fps time line (placed): each frame goes to the 1/60 s slot of the moment
# it reached the desktop, never before the slot after the previous frame's. The arrival times jitter by a refresh or two
# of the 165 Hz desktop, so a frame is only moved later when it arrived more than JITTER_SLOTS of a slot after its own
# slot: jitter is absorbed, while a frame the game really delivered late leaves its earlier frame on screen longer, as
# it was. The output lasts as long as the take did, within JITTER_SLOTS / 60 s.
JITTER_SLOTS = 0.75
DUPLICATE = 0.02       # a raw frame that differs from the one before by less is the same frame delivered twice; the slow camera's
                       # own new frames differ by more
STALL_MS = 80.0        # a frame this long means the game or the capture stalled: record again
LIVE_LEFT = 2290       # the real-time captions start here (3840-wide units): right of the game's own status lines
WAIT_LINE = (450, 951, 60, 22)   # x, y, w, h of the end of the "last cell" status line: lit only while it shows a time
HUD_LINE = (60, 866, 640, 36)   # x, y, w, h of the status line that names the method, orange or green
RENDERS = os.path.join(ROOT, "NavReadyPCG", "Saved", "MovieRenders")
AUDIO = os.path.join(ROOT, "NavReadyPCG", "ArtSource", "url")
# Loudness as measured: forest -46.3 LUFS (44.7 s, needs gain), music -27.8 LUFS (63.2 s, longer than the film).
FOREST = os.path.join(AUDIO, "forest_ambience", "Forest_Ambience_0.mp3")
MUSIC = os.path.join(AUDIO, "peaceful_forest", "peaceful_forest.mp3")
ACCENT = (120, 232, 160)       # NavReady: the green of a ready cell
BEFORE = (255, 146, 64)        # waiting, uncoordinated: amber
FADE = 0.8
ENCODE_TAIL = ["-map_metadata", "-1", "-fflags", "+bitexact", "-movflags", "+faststart"]
# The labels of the two runs: (kicker, title, note). The numbers on screen are the runs' own and illustrative.
LABELS = {
    "before": ("Before  \u00b7  uncoordinated (B0)", "Nothing says \u201cready\u201d.",
               "Red dots: the old navmesh says walkable, but something stands there now."),
    "after": ("After  \u00b7  NavReady", "Every cell reports.",
              "Bench: median 36.1 ms to navigable, later than B0's 20.4 ms."),
}
# The cinematic, in order: ("card", file, seconds) | ("shot", name, seconds used, caption or None).
# 70.5 s of parts minus 10 cross-fades of 0.8 s = 62.5 s: inside the brief's 60-68 s, and shorter than the music.
CUT = [("card", "title.png", 4.0),
       ("shot", "S01_trail", 6.0, None),
       ("shot", "S02_growth", 6.0, "cap_growth.png"),
       ("shot", "S03_before", 7.0, "cap_before.png"),
       ("shot", "S04_after", 7.0, "cap_after.png"),
       ("shot", "S05_close", 6.0, "cap_close.png"),
       ("shot", "S07_light", 6.0, None),
       ("card", "bench.png", 8.0),
       ("shot", "S06_high", 6.0, "cap_hash.png"),
       ("shot", "S08_lamps", 8.0, "cap_honest.png"),
       ("card", "end.png", 6.5)]


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def tracked(d, xy, text, f, fill, tr):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + tr


def card(path, lines, w=3840, h=2160):
    """lines: (kind, text) drawn top to bottom, left-aligned at a fixed margin, vertically centred as a block."""
    s = w / 3840
    img = Image.new("RGB", (w, h), (8, 7, 9))
    d = ImageDraw.Draw(img)
    styles = {"kicker": (font("Inter-SemiBold.ttf", int(36 * s)), ACCENT, 8, 90),
              "title": (font("InterDisplay-Light.ttf", int(210 * s)), (255, 255, 255), 0, 290),
              "head": (font("InterDisplay-Light.ttf", int(120 * s)), (255, 255, 255), 0, 190),
              "sub": (font("Inter-Regular.ttf", int(58 * s)), (255, 255, 255, 215), 0, 96),
              "fact": (font("InterDisplay-Light.ttf", int(64 * s)), (235, 235, 235), 0, 92),
              "note": (font("Inter-Regular.ttf", int(36 * s)), (170, 170, 170), 0, 60),
              "gap": (None, None, 0, 60),
              "author": (font("Inter-Medium.ttf", int(32 * s)), (190, 190, 190), 7, 60)}
    total = sum(int(styles[k][3] * s) for k, _ in lines)
    x, y = int(300 * s), (h - total) // 2
    for kind, text in lines:
        f, fill, tr, step = styles[kind]
        if f is not None:
            if kind == "kicker":
                d.rectangle([x, y - int(40 * s), x + int(120 * s), y - int(36 * s)], fill=ACCENT)
            if tr:
                tracked(d, (x, y), text.upper(), f, fill, int(tr * s))
            else:
                d.text((x, y), text, font=f, fill=fill)
        y += int(step * s)
    img.save(path)


def bench_card(path, w=3840, h=2160):
    """The short batch: B0 and NavReady side by side, and which target each measure had."""
    img = Image.new("RGB", (w, h), (8, 9, 8))
    d = ImageDraw.Draw(img)
    x0 = 300
    grey, white = (170, 170, 170), (235, 235, 235)
    d.rectangle([x0, 230, x0 + 120, 234], fill=ACCENT)
    tracked(d, (x0, 270), "MEASURED ON THE BENCH  \u00b7  16 CELLS  \u00b7  MEDIAN OF TWO RUNS",
            font("Inter-SemiBold.ttf", 36), ACCENT, 8)
    d.text((x0, 350), "A signal per cell, and what it costs.", font=font("InterDisplay-Light.ttf", 130), fill=(255, 255, 255))
    cols = (x0, x0 + 1330, x0 + 1990, x0 + 2650)
    head = font("Inter-SemiBold.ttf", 32)
    for x, label, colour in zip(cols, ("PER CELL, OR PER FRAME", "B0", "NAVREADY", "TARGET"), (grey, BEFORE, ACCENT, grey)):
        tracked(d, (x, 640), label, head, colour, 6)
    rows = (("Time to navigable, median", "20.4 ms", "36.1 ms", "not met"),
            ("Time to navigable, p95", "30.1 ms", "41.1 ms", "not met"),
            ("NavReady's own cost, median", "0.003 ms", "0.003 ms", "met"),
            ("NavReady's own cost, worst frame", "0.45 ms", "0.44 ms", "met"),
            ("Same content, run to run", "16 / 16 cells", "16 / 16 cells", "met"),
            ("Game thread, p99", "2.8 ms", "2.3 ms", "no target"))
    big = font("InterDisplay-Light.ttf", 72)
    for k, row in enumerate(rows):
        y = 736 + k * 148
        d.line([x0, y - 24, w - 300, y - 24], fill=(46, 50, 47), width=2)
        for x, text in zip(cols, row):
            fill = {"met": ACCENT, "not met": BEFORE, "no target": grey}.get(text, white)
            d.text((x, y), text, font=big, fill=fill)
    note = font("Inter-Regular.ttf", 34)
    lines = ("Cells become ready later with NavReady: it hands a finished cell to navigation one frame later, one cell per frame. The target was 1.10 times B0.",
             "Not measured: AI path failures and the time until AI is active. The project has no AI agents, so no claim is made about them.",
             "Batch 2026-11-21_112845_final, UE 5.8.4, packaged Development build, 1280x720, capped at 60 fps, RTX 5070 Laptop GPU.")
    for k, text in enumerate(lines):
        d.text((x0, 1690 + k * 58), text, font=note, fill=grey)
    img.save(path)


def caption(path, kicker, title, note, w=3840, h=2160, dark=False, left=190):
    """Transparent overlay: a caption at the bottom over a soft gradient, starting `left` (in 3840-wide units) from the left
    edge. dark: a stronger gradient, for the real-time clips (their own debug text is bright). With left > 190 the
    gradient also fades out towards the left, so the game's status lines in the bottom-left corner of the real-time picture
    stay as bright as the game drew them."""
    s = w / 3840
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = Image.new("L", (1, h), 0)
    for y in range(int(h * 0.62), h):
        t = max(0.0, (y - h * 0.62) / (h * 0.38))
        grad.putpixel((0, y), int((235 if dark else 215) * t ** (1.1 if dark else 1.2)))
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    alpha = np.asarray(grad.resize((w, h)), dtype=np.float32)
    if left > 190:
        columns = np.arange(w, dtype=np.float32)
        ramp = np.clip((columns - (left - 560) * s) / (600 * s), 0.0, 1.0)
        alpha *= (ramp * ramp * (3 - 2 * ramp))[None, :]            # smoothstep: no visible edge
    shade.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)
    x, y = int(left * s), h - int(430 * s)
    d.rectangle([x, y, x + int(120 * s), y + int(4 * s)], fill=ACCENT + (255,))
    tracked(d, (x, y + int(48 * s)), kicker.upper(), font("Inter-SemiBold.ttf", int(34 * s)), (255, 255, 255, 220), int(7 * s))
    d.text((x, y + int(110 * s)), title, font=font("InterDisplay-Light.ttf", int(110 * s)), fill=(255, 255, 255, 255))
    d.text((x, y + int(260 * s)), note, font=font("Inter-Regular.ttf", int(36 * s)), fill=(255, 255, 255, 170))
    img.save(path)


def cards():
    os.makedirs(PARTS, exist_ok=True)
    card(os.path.join(PARTS, "title.png"), [
        ("kicker", "Project 08  \u00b7  Unreal Engine 5.8  \u00b7  C++"), ("title", "NavReadyPCG"),
        ("sub", "A generated world that says when it is ready to walk in"), ("gap", ""), ("author", "Krish Gangani")])
    bench_card(os.path.join(PARTS, "bench.png"))
    card(os.path.join(PARTS, "end.png"), [
        ("kicker", "Measured on the bench  \u00b7  16 cells  \u00b7  two runs"), ("title", "NavReadyPCG"),
        ("fact", "One ready signal for every generated cell"),
        ("fact", "The same content in 16 of 16 cells, run after run"),
        ("fact", "0.003 ms of its own per frame at the median, 0.45 ms at most"), ("gap", ""),
        ("note", "Not met: cells become navigable later than without it (median 36.1 ms against 20.4 ms)."),
        ("note", "Not measured: AI path failures. There are no AI agents; the hiker walks a fixed line. The forest is for show."),
        ("note", "Art: Poly Haven (CC0)  \u00b7  Music: Samza (CC0)  \u00b7  Forest sound: TinyWorlds (CC0)  \u00b7  Mannequin and walk: Epic Games"),
        ("gap", ""), ("author", "Krish Gangani")])
    for name, text in {
        "growth": ("Runtime PCG", "The forest grows while you play.",
                   "The picture shows each cell's growth slowly; PCG itself places a cell's content all at once."),
        "before": ("Before  \u00b7  uncoordinated (B0)", "The content is there. Is navigation?",
                   "Amber: still waiting. Red: the old navmesh says walkable, but something stands there. No cell ever says it is done."),
        "after": ("After  \u00b7  NavReady", "Every cell reports when it is ready.",
                  "Green: read back from the rebuilt navmesh, after the cell's own ready event. The wait is held for 2.2 s to be seen."),
        "close": ("One cell", "Commit, rebuild, then ready.",
                  "Rocks, stumps and saplings leave holes in the green. NavReady watches only this cell's navmesh tiles."),
        "hash": ("Determinism", "Same seed, same forest.",
                 "Bench: the content hash matched in 16 of 16 cells, across runs, with and without a GPU, cooked and uncooked."),
        "honest": ("Honest limits", "It tells you when. It is not faster.",
                   "Bench: median 36.1 ms to navigable, against 20.4 ms. AI paths were not measured; the hiker is scenery."),
    }.items():
        caption(os.path.join(PARTS, f"cap_{name}.png"), *text)
    for name, text in LABELS.items():
        caption(os.path.join(PARTS, f"cap_take_{name}_1080.png"), *text, 1920, 1080, dark=True, left=LIVE_LEFT)
    print("cards written to", PARTS)


def find_switch(path):
    """The time in the 60 fps take at which the status line that names the method turns from orange to green."""
    x, y, w, h = HUD_LINE
    data = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"crop={w}:{h}:{x}:{y},format=rgb24", "-f", "rawvideo", "-"],
                          capture_output=True, check=True).stdout
    px = np.frombuffer(data, dtype=np.uint8).reshape(-1, w * h, 3).astype(np.int16)
    lit = px.max(axis=2) > 140
    diff = np.where(lit, px[:, :, 2] - px[:, :, 0], 0).sum(axis=1)      # blue minus red of the letters
    green = diff > 0
    first = int(np.argmax(green))
    if not green.any() or green[:first].any() or (~green[first:]).any() or first == 0:
        sys.exit(f"{path}: no single orange-to-green change found in the status line")
    return first / 60.0


def cycle_start(raw):
    """The time in a raw take at which its first whole cycle starts, from the status line that shows the last cell's
    wait: at that moment the line falls back from a time in milliseconds to the shorter word "waiting"."""
    x, y, w, h = WAIT_LINE
    data = subprocess.run(["ffmpeg", "-v", "error", "-i", raw, "-vf", f"crop={w}:{h}:{x}:{y},format=gray", "-fps_mode", "passthrough",
                           "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    px = np.frombuffer(data, dtype=np.uint8).reshape(-1, h, w)
    pts = np.array(packet_times(raw))
    lit = (px > 150).sum(axis=(1, 2)).astype(np.int64)           # the tail of the line: only a time reaches this far right
    starts = np.flatnonzero((lit[1:] < 5) & (lit[:-1] >= 20)) + 1
    if len(starts) == 0:
        sys.exit(f"{raw}: no start of a cycle found in the status line")
    return float(pts[starts[0]] - pts[0])


def packet_times(raw):
    return sorted(float(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", raw],
        capture_output=True, text=True, check=True).stdout.split())


def placed(raw, trim, wanted):
    """Which frames of a raw take are written, and for how many frames of the 60 fps file each one stays.
    A raw take holds every frame the game presented, once, stamped with the time it reached the desktop. The desktop is
    composed at the display's refresh rate, so a frame of the 60 fps game stays up for a whole number of refreshes,
    16.7 ms on average. Sampling that at a fixed 60 Hz clock (ffmpeg's fps filter) repeats one frame and drops another
    every time two of them land in the same 16.7 ms slot, although the game made 60 frames every second. So the frames
    are kept in order and each one goes to the 1/60 s slot of its arrival, never before the slot after the previous
    frame's, with JITTER_SLOTS of tolerance for the desktop's arrival jitter. Nothing is interpolated or dropped; a frame
    the game delivered late leaves the frame before it on screen for longer, as it was (the json lists every frame shown
    for 2 or more slots). A gap of STALL_MS or more stops the script (record again), unless --accept is given.
    Returns ({packet index: frames on screen}, the pacing numbers)."""
    raw_meta = json.load(open(os.path.splitext(raw)[0] + ".json", encoding="utf-8"))
    pts = packet_times(raw)
    diffs, _ = measure_repeats.frame_differences(raw)
    if len(diffs) + 1 != len(pts):
        sys.exit(f"{raw}: {len(pts)} packets but {len(diffs) + 1} decoded frames")
    pts = np.array(pts) - pts[0]
    new = np.concatenate([[True], diffs >= DUPLICATE])
    keep = np.flatnonzero(new & (pts >= trim))
    gaps = np.diff(pts[keep]) * 1000.0                          # how long each kept frame stayed up
    slots = (pts[keep] - pts[keep[0]]) * 60.0                   # each kept frame's arrival, in 1/60 s slots
    pos = np.zeros(len(keep), dtype=int)
    for i in range(1, len(keep)):
        pos[i] = max(pos[i - 1] + 1, int(np.floor(slots[i] - JITTER_SLOTS)))
    hold = np.concatenate([np.diff(pos), [1]])                  # output frames each kept frame stays on screen
    first_out = np.concatenate([[0], np.cumsum(hold)])          # the output frame each kept frame starts at
    if first_out[-1] < wanted:
        sys.exit(f"{raw}: only {first_out[-1]} output frames after the first {trim} s; {wanted} needed")
    used = int(np.searchsorted(first_out, wanted, side="left"))  # kept frames that are written
    keep, gaps, hold = keep[:used], gaps[:used], hold[:used]
    hold[-1] = wanted - first_out[used - 1]

    held = [{"seconds": round(float(first_out[i]) / 60.0, 3), "ms": round(float(gaps[i]), 1), "frames_held": int(hold[i])}
            for i in np.flatnonzero(hold[:-1] >= 2)]
    stalls = [round(float(g), 1) for g in gaps if g >= STALL_MS]
    refreshes = np.rint(gaps * raw_meta["capture_hz"] / 1000.0).astype(int)
    meta = {"source": os.path.basename(raw), "trim_seconds": trim, "frames": wanted, "captured_frames": int(len(pts)),
            "repeated_frames_skipped": int((~new[keep[0]:keep[-1] + 1]).sum()), "game_frames_written": used,
            "real_seconds": round(float(pts[keep[-1]] - pts[keep[0]]) + 1 / 60.0, 3), "capture_hz": raw_meta["capture_hz"],
            "refreshes_on_screen": {str(int(k)): int((refreshes == k).sum()) for k in np.unique(refreshes)},
            "gap_ms_mean_p99_max": [round(float(gaps.mean()), 2), round(float(np.percentile(gaps, 99)), 2),
                                    round(float(gaps.max()), 2)],
            "jitter_slots": JITTER_SLOTS, "output_repeats": int((hold - 1).sum()),
            "output_repeats_percent": round(100.0 * float((hold - 1).sum()) / wanted, 2),
            "longest_hold_frames": int(hold.max()), "held_frames": held}
    print(json.dumps({k: v for k, v in meta.items() if k != "held_frames"}, indent=1), flush=True)
    if stalls or meta["output_repeats_percent"] >= 2.0 or meta["longest_hold_frames"] > 3:
        print(f"{raw}: the take fails the smoothness rule (stalled frames, ms: {stalls}): record again", flush=True)
        if "--accept" not in sys.argv:       # --accept: use it all the same; its figures are then stated with the video
            sys.exit(1)
    return {int(k): int(n) for k, n in zip(keep, hold)}, meta


def retime():
    """The two raw takes, each placed on the 60 fps time line (placed), written one after the other with a plain cut."""
    size = 1920 * 1080 * 3 // 2              # one yuv420p frame
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "1920x1080",
                            "-framerate", "60", "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "10",
                            "-pix_fmt", "yuv420p", "-map_metadata", "-1", TAKE], stdin=subprocess.PIPE)
    parts = []
    for raw in HALVES:
        # Just after the cycle's start: its first frames, in which the old forest is removed, are not shown.
        times, meta = placed(raw, cycle_start(raw) + AFTER_START, int(round(TAKE_SECONDS * 30)))
        parts.append(meta)
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", raw, "-an", "-fps_mode", "passthrough", "-pix_fmt", "yuv420p",
                                "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        index = 0
        while True:
            frame = dec.stdout.read(size)
            if len(frame) < size:
                break
            for _ in range(times.get(index, 0)):
                enc.stdin.write(frame)
            index += 1
        if dec.wait() != 0:
            sys.exit(f"ffmpeg could not read {raw}")
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit("ffmpeg failed")
    switch = round(find_switch(TAKE), 3)
    if abs(switch - TAKE_SECONDS / 2) > 0.001:
        sys.exit(f"the status line changes at {switch} s, not at the cut: a take shows the wrong method")
    json.dump({"seconds": TAKE_SECONDS, "switch_seconds": switch, "parts": parts},
              open(os.path.splitext(TAKE)[0] + ".json", "w", encoding="utf-8"), indent=1)
    print("wrote", TAKE, "cut at", switch, "s", flush=True)


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.check_call(cmd)


def repeats(path):
    """Repeated frames of the finished file (the first and last second are left out: the fades). It must keep the
    smoothness rule: under 2 %, and no picture held for three or more extra frames."""
    diffs, fps = measure_repeats.frame_differences(path)
    repeat = diffs < 0.1
    part = repeat[int(fps):len(repeat) - int(fps)]
    longest = run_length = 0
    for r in part:
        run_length = run_length + 1 if r else 0
        longest = max(longest, run_length)
    out = {"video": os.path.basename(path), "threshold": 0.1, "frames": int(len(part)), "repeated_frames": int(part.sum()),
           "repeated_percent": round(100.0 * float(part.sum()) / max(1, len(part)), 3), "longest_run": longest}
    out["pass"] = out["repeated_percent"] < 2.0 and longest < 3
    return out


def switch_time():
    return json.load(open(os.path.splitext(TAKE)[0] + ".json", encoding="utf-8"))["switch_seconds"]


def gameplay():
    switch, total, f = switch_time(), TAKE_SECONDS, 0.4
    inputs = ["-i", TAKE]
    for name in ("before", "after"):
        inputs.extend(["-loop", "1", "-framerate", "60", "-t", str(total), "-i", os.path.join(PARTS, f"cap_take_{name}_1080.png")])
    inputs.extend(["-stream_loop", "-1", "-i", FOREST])
    chain = [f"[1:v]format=rgba,fade=t=in:st=0.4:d={f}:alpha=1,fade=t=out:st={switch - f:.3f}:d={f}:alpha=1[b]",
             f"[2:v]format=rgba,fade=t=in:st={switch:.3f}:d={f}:alpha=1[a]",
             "[0:v]setsar=1[t];[t][b]overlay=0:0:format=auto[tb];[tb][a]overlay=0:0:format=auto,"
             f"fade=t=in:d=0.5,fade=t=out:st={total - 1:.3f}:d=1,format=yuv420p[vout]",
             f"[3:a]volume=22dB,atrim=0:{total:.3f},"
             f"alimiter=limit=0.9,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[aout]"]
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "60",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, GAMEPLAY])
    result = repeats(GAMEPLAY)
    print(json.dumps(result, indent=1), flush=True)
    json.dump(result, open(os.path.join(CAPTURES, "gameplay_repeats.json"), "w", encoding="utf-8"), indent=1)
    if not result["pass"] and "--accept" not in sys.argv:
        sys.exit("the gameplay video fails the smoothness rule")


def numbered(sequence):
    """The frames of a rendered shot as 0000, 0001, ... (hard links). Returns (ffmpeg pattern, frames)."""
    source, links = os.path.join(RENDERS, sequence), os.path.join(PARTS, sequence)
    shutil.rmtree(links, ignore_errors=True)
    os.makedirs(links)
    frames = sorted((f for f in os.listdir(source) if f.endswith(".png")), key=lambda f: int(f.split(".")[-2]))
    for k, f in enumerate(frames):
        os.link(os.path.join(source, f), os.path.join(links, f"{k:04d}.png"))
    return os.path.join(links, "%04d.png"), len(frames)


def cinematic():
    norm = "fps=30,scale=2560:1440:flags=lanczos,format=yuv420p,setsar=1,settb=AVTB"
    inputs, chains, durations, labels = [], [], [], []
    idx = 0
    for k, item in enumerate(CUT):
        kind, seconds = item[0], item[2]
        if kind == "card":
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, item[1])])
            cap = None
        else:
            pattern, count = numbered("SEQ_" + item[1])
            if count < seconds * 30:
                sys.exit(f"SEQ_{item[1]}: {count} frames, {seconds * 30:.0f} needed")
            inputs.extend(["-framerate", "30", "-t", str(seconds), "-i", pattern])
            cap = item[3]
        if cap:
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, cap)])
            chains.append(f"[{idx}:v]{norm}[c{k}];[{idx + 1}:v]format=rgba,scale=2560:1440:flags=lanczos,fade=t=in:st=0.6:d=0.6:alpha=1,"
                          f"fade=t=out:st={seconds - 1.2:.2f}:d=0.6:alpha=1[o{k}];"
                          f"[c{k}][o{k}]overlay=0:0:format=auto,format=yuv420p,settb=AVTB[v{k}]")
            idx += 2
        else:
            chains.append(f"[{idx}:v]{norm}[v{k}]")
            idx += 1
        durations.append(seconds)
        labels.append(f"v{k}")
    prev, offset = labels[0], 0.0
    for k in range(1, len(labels)):
        offset += durations[k - 1] - FADE
        chains.append(f"[{prev}][{labels[k]}]xfade=transition=fade:duration={FADE}:offset={offset:.3f}[x{k}]")
        prev = f"x{k}"
    total = sum(durations) - FADE * (len(durations) - 1)
    chains.append(f"[{prev}]fade=t=in:d=1.0,fade=t=out:st={total - 1.5:.3f}:d=1.5[vout]")
    a, m = idx, idx + 1
    inputs.extend(["-stream_loop", "-1", "-i", FOREST, "-i", MUSIC])
    chains.append(f"[{a}:a]atrim=0:{total:.3f},volume=16dB,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[bir];"
                  f"[{m}:a]atrim=0:{total:.3f},volume=8dB,afade=t=in:d=3,afade=t=out:st={total - 4:.3f}:d=4[mus];"
                  f"[bir][mus]amix=inputs=2:normalize=0,alimiter=limit=0.9[aout]")
    out = os.path.join(VIDEO, "NavReadyPCG_Cinematic_1440p.mp4")
    print(f"cinematic: {total:.2f} s", flush=True)
    if not 60.0 <= total <= 68.0:
        sys.exit(f"cinematic: {total:.2f} s is outside the brief's 60-68 s; change CUT")
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "18", "-maxrate", "40M", "-bufsize", "80M", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, out])


if __name__ == "__main__":
    {"cards": cards, "retime": retime, "gameplay": gameplay, "cinematic": cinematic}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
