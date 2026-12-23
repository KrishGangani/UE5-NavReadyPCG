"""Draw the result charts and the architecture picture for the README and the portfolio folder.

    python -I Tools\\showcase\\make_charts.py

Reads the committed captures of the batch 2026-11-21_112845_final (Benchmarks\\Summaries, written by Tools\\run_bench.py, and
Benchmarks\\Raw through Tools\\csv_stats.py); no result is typed here. Writes
  Media\\time_to_navigable.png   from generation start to navigation ready, per cell, with the target that was missed
  Media\\frame_cost.png          the game thread and NavReady's own cost per frame
  Media\\architecture.png        what happens to one cell, without and with NavReady
plus the same pictures as Portfolio\\02_result_time_to_navigable.png, 03_result_frame_cost.png and 04_architecture.png.
Adapted from UE5-SquadQuery's Showcase pipeline.
"""
import os
import re
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "Tools"))     # python -I leaves it off the path
import csv_stats  # noqa: E402
FONTS = os.path.join(HERE, "..", "fonts")
BATCH = "2026-11-21_112845_final"
W, H, M = 2400, 1350, 120
SURFACE, INK, SOFT, FAINT, GRID = "#0E1116", "#F2F4F7", "#B4BBC6", "#8A93A1", "#262C36"
COLOURS = {"B0": "#E08A3C", "NR": "#4FBF7C"}            # uncoordinated: amber; NavReady: the green of a ready cell
NAMES = {"B0": "B0", "NR": "NavReady"}
FOOTER = f"Batch {BATCH}, 16 cells, 2 runs each, UE 5.8.4, packaged Development, 60 fps cap"


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name + ".ttf"), size)


TITLE, SUB = font("InterDisplay-Light", 72), font("Inter-Regular", 34)
HEAD, LABEL, VALUE, NOTE = font("Inter-SemiBold", 36), font("Inter-Regular", 32), font("Inter-SemiBold", 34), font("Inter-Regular", 28)


def paragraph(d, x, y, text, f, fill, width, step):
    line = ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if d.textlength(trial, font=f) > width:
            d.text((x, y), line, font=f, fill=fill)
            y, trial = y + step, word
        line = trial
    d.text((x, y), line, font=f, fill=fill)
    return y + step


def canvas(title, sub, footer):
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    d.text((M, 84), title, font=TITLE, fill=INK)
    paragraph(d, M, 186, sub, SUB, SOFT, W - 2 * M, 46)
    d.text((M, H - 76), footer, font=NOTE, fill=FAINT)
    d.text((W - M - d.textlength("Krish Gangani", font=NOTE), H - 76), "Krish Gangani", font=NOTE, fill=FAINT)
    return img, d


def table():
    """{config: {column: median}} from the batch summary's result table: a cell is "median [min-max]"."""
    out, head = {}, None
    for line in open(os.path.join(ROOT, "Benchmarks", "Summaries", BATCH + "_summary.md"), encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
        if cells is None:
            head = None
        elif head is None:
            head = cells
        elif cells[0] in COLOURS:
            out[cells[0]] = {key: float(re.match(r"-?[0-9.]+", cell).group()) for key, cell in zip(head[1:], cells[1:])}
    return out


def own_cost():
    """{config: (highest median of the runs, worst frame of the runs)} of NavReady's own time per frame, from the raw captures."""
    column, out = "Exclusive/GameThread/NavReady", {}
    for config in COLOURS:
        runs = [csv_stats.analyse(os.path.join(ROOT, "Benchmarks", "Raw", f"{BATCH}_{config}_r{r}.csv"), (column,))["columns"][column] for r in (1, 2)]
        out[config] = (max(r["median"] for r in runs), max(r["max"] for r in runs))
    return out


def bars(d, y, title, note, values, text, limit=None):
    """One measure: a bar per configuration on the same scale from zero."""
    x0, x1 = 1010, W - M - 330
    top = max(max(values.values()), limit or 0.0)
    d.text((M, y), title, font=HEAD, fill=INK)
    paragraph(d, M, y + 50, note, NOTE, SOFT, x0 - M - 260, 38)
    for k, (config, value) in enumerate(values.items()):
        yy = y + 2 + k * 66
        d.text((x0 - 24 - d.textlength(NAMES[config], font=NOTE), yy + 8), NAMES[config], font=NOTE, fill=SOFT)
        w = (x1 - x0) * value / top
        if w >= 1:
            d.rounded_rectangle((x0, yy, x0 + max(w, 6), yy + 48), 6, fill=COLOURS[config])
        d.text((x0 + max(w, 0) + 18, yy + 3), text(value), font=VALUE, fill=INK)
    d.line((x0, y - 8, x0, y + 126), fill=FAINT, width=3)
    return lambda v: x0 + (x1 - x0) * v / top


def time_to_navigable(t):
    img, d = canvas("A signal per cell, but the cell is ready later.",
                    "Milliseconds per cell, median of two runs. B0: runtime PCG and navigation without coordination. The same 16 cells, content and seed in both set-ups.", FOOTER)
    rows = (("Generation start to ready, median", "The target: at most 1.10 times B0", "M1 median"),
            ("Generation start to ready, p95", "The target: no more than B0", "M1 p95"),
            ("Content finished to ready, median", "The part that navigation takes", "Settle median"),
            ("Content finished to ready, p95", "", "Settle p95"))
    top = max(t[c]["M1 p95"] for c in COLOURS)
    for k, (title, note, column) in enumerate(rows):
        x = bars(d, 350 + k * 190, title, note, {c: t[c][column] for c in COLOURS}, lambda v: f"{v:.1f} ms", limit=top)
        target = {"M1 median": 1.10 * t["B0"]["M1 median"], "M1 p95": t["B0"]["M1 p95"]}.get(column)
        if target:
            for y in range(350 + k * 190 + 62, 350 + k * 190 + 126, 16):
                d.line((x(target), y, x(target), y + 8), fill=INK, width=3)
            d.text((x(target) - 60, 350 + k * 190 + 126), f"target {target:.1f} ms", font=NOTE, fill=INK)
    paragraph(d, M, 1130, "Both targets are missed. NavReady hands a finished cell to navigation in its next tick, one cell per frame, which costs about one frame at "
              "60 fps; B0's props change the navmesh while PCG still spawns them. AI path failures, the reason to wait, were not measured.", NOTE, SOFT, W - 2 * M, 42)
    return img


def frame_cost(t):
    cost = own_cost()
    img, d = canvas("0.003 ms per frame for watching every cell.",
                    "Milliseconds per frame on the game thread. NavReady's observer also runs in B0, so that B0's cells can be measured.", FOOTER)
    bars(d, 360, "Game thread, 99th percentile", "Median of two runs", {c: t[c]["GameThreadTime p99 (ms)"] for c in COLOURS}, lambda v: f"{v:.1f} ms")
    bars(d, 610, "NavReady's own cost, worst frame", "The scale ends at the target of 0.50 ms", {c: cost[c][1] for c in COLOURS}, lambda v: f"{v:.2f} ms", limit=0.5)
    bars(d, 860, "NavReady's own cost, median", "The scale ends at the target of 0.05 ms", {c: cost[c][0] for c in COLOURS}, lambda v: f"{v:.3f} ms", limit=0.05)
    paragraph(d, M, 1100, "Each measure has its own scale from zero. Both cost targets are met (0.05 ms at the median, 0.50 ms in the worst frame of both runs). The game thread's worst frame is not shown: "
              "an end-of-run check of about 0.2 s fell inside the capture, so that number is not clean.", NOTE, SOFT, W - 2 * M, 42)
    return img


def box(d, rect, head, lines, edge=GRID):
    d.rounded_rectangle(rect, 18, fill="#151A21", outline=edge, width=3)
    x, y = rect[0] + 32, rect[1] + 26
    d.text((x, y), head, font=HEAD, fill=INK)
    y += 60
    for line in lines:
        y = paragraph(d, x, y, line, NOTE, SOFT, rect[2] - rect[0] - 64, 38) + 6
    assert y <= rect[3], f"text runs out of the box '{head}'"


def arrow(d, a, b, colour=FAINT):
    d.line((*a, *b), fill=colour, width=4)
    s = 1 if b[0] > a[0] else -1
    d.polygon([(b[0] + 4 * s, b[1]), (b[0] - 18 * s, b[1] - 12), (b[0] - 18 * s, b[1] + 12)], fill=colour)


def architecture():
    img, d = canvas("PCG has filled a cell. When may anything walk there?",
                    "The same PCG graph, seed and navmesh. What changes is when navigation learns about the content, and who says it is done.",
                    "Green: the plugin NavReadyPCGCore. Not built: the measuring AI agents and the lock-based baselines.")
    old, new = COLOURS["B0"], COLOURS["NR"]
    d.text((M, 300), "UNCOORDINATED (B0)", font=HEAD, fill=old)
    box(d, (M, 360, 780, 640), "PCG spawns the props", ["Each batch of instances marks its navmesh tiles as changed at once, while the cell is still being filled."], old)
    box(d, (900, 360, 1560, 640), "Navigation rebuilds", ["Tiles are rebuilt in the background. The old navmesh stays in use until then."], old)
    box(d, (1680, 360, W - M, 640), "No signal per cell", ["The engine only says when the whole world is idle."], old)
    d.text((M, 710), "WITH NAVREADY", font=HEAD, fill=new)
    box(d, (M, 770, 780, 1130), "Generate, hidden", ["The props have collision but stay invisible to navigation.", "PCG reports the finished cell."], new)
    box(d, (900, 770, 1560, 1130), "Commit once", ["UNavReadySubsystem shows the finished cell to navigation, at most one cell per frame, and marks its area.",
                                                   "The rest of the world is not locked."], new)
    box(d, (1680, 770, W - M, 1130), "Watch, hash, ready", ["It asks the navmesh generator about this cell's tiles only.",
                                                            "When none is waiting: content hash, then the AI-ready event."], new)
    for y, colour in ((500, old), (950, new)):
        arrow(d, (780, y), (896, y), colour)
        arrow(d, (1560, y), (1676, y), colour)
    return img


def main():
    portfolio = os.path.join(ROOT, "Portfolio")
    os.makedirs(portfolio, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "Media"), exist_ok=True)
    results = table()
    for img, name, copy in ((time_to_navigable(results), "time_to_navigable.png", "02_result_time_to_navigable.png"),
                            (frame_cost(results), "frame_cost.png", "03_result_frame_cost.png"),
                            (architecture(), "architecture.png", "04_architecture.png")):
        path = os.path.join(ROOT, "Media", name)
        img.save(path, optimize=True)
        shutil.copyfile(path, os.path.join(portfolio, copy))
        print("wrote", path)


if __name__ == "__main__":
    main()
