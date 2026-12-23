# P08 · Media

Charts and the Showcase screenshots. Every number in a chart or a caption comes from the bench batch `2026-11-21_112845_final` (B0 and NavReady, 16 cells, two runs each) or from the determinism runs of step S2 ([09](../Explanation/09_Testing_And_Benchmarks.md)); the Showcase scene measures nothing.

## Charts

Drawn by [`Tools/showcase/make_charts.py`](../Tools/showcase/make_charts.py) from the committed summary and captures. To redraw them: `python -I Tools\showcase\make_charts.py`.

| File | What it shows |
|---|---|
| `time_to_navigable.png` | Time from generation start, and from finished content, to navigation ready: B0 against NavReady, with the two targets that were missed |
| `frame_cost.png` | Game thread p99, and NavReady's own cost per frame against its two targets |
| `architecture.png` | What happens to one cell, without coordination and with NavReady |
| `b0_time_to_navigable.svg` | Every cell's time in B0 (made with the benchmark, 2026-11-21) |

## Showcase screenshots

Git holds 1920 px JPGs. The full-size PNGs (twelve stills at 3840×2160; two real-time frames at 1920×1080) are in the git-ignored `Portfolio/Screenshots/` and in the portfolio's shared drive folder. Made by [Tools/showcase/make_stills.py](../Tools/showcase/make_stills.py). The scene is a forest trail on a misty morning: twelve cells beside the trail, filled at runtime by the project's PCG graph, and a forest of ordinary scenery around them.

**What the marks mean.** Amber dot: the cell has new content, its navigation is not ready. Red dot: the old navmesh calls this point walkable, but something stands there now. Green dot: read back from the rebuilt navmesh after the cell's ready event. Grey dot (B0): the navmesh is right again, but nothing says so. Lamp at the trail: the cell's own signal, amber or green; dark without NavReady. The real wait is one or two frames; the picture holds it for 2.2 s. The walking mannequin follows a fixed line and is scenery: the project has no AI agents.

**Raw** (no text added). Stills 01–12 are rendered with Movie Render Queue at 3840×2160, 16 samples (2026-12-23; render times in 09, "Stage B"). 13 and 14 are frames of the two real-time runs and are not counted as 4K stills:

| File | Shot |
|---|---|
| [01_trail_wide_web.jpg](Screenshots/Raw/01_trail_wide_web.jpg) | The trail in the morning mist, no marks |
| [02_ready_trail_web.jpg](Screenshots/Raw/02_ready_trail_web.jpg) | The same trail with every cell ready |
| [03_ready_front_web.jpg](Screenshots/Raw/03_ready_front_web.jpg) | NavReady: near cells green, further cells still waiting |
| [04_before_front_web.jpg](Screenshots/Raw/04_before_front_web.jpg) | B0, the same camera and moment: no cell says it is ready |
| [05_waiting_close_web.jpg](Screenshots/Raw/05_waiting_close_web.jpg) | One cell that is still waiting |
| [06_ready_close_web.jpg](Screenshots/Raw/06_ready_close_web.jpg) | The same cell after its ready event |
| [07_high_web.jpg](Screenshots/Raw/07_high_web.jpg) | The trail from above the undergrowth |
| [08_top_web.jpg](Screenshots/Raw/08_top_web.jpg) | Cells in different states, from straight above |
| [09_undergrowth_web.jpg](Screenshots/Raw/09_undergrowth_web.jpg) | Ferns and saplings beside the trail |
| [10_lamp_web.jpg](Screenshots/Raw/10_lamp_web.jpg) | A cell's lamp, green |
| [11_back_web.jpg](Screenshots/Raw/11_back_web.jpg) | The trail in the other direction |
| [12_sunside_web.jpg](Screenshots/Raw/12_sunside_web.jpg) | Towards the sun |
| [13_live_before_web.jpg](Screenshots/Raw/13_live_before_web.jpg) | Real-time frame of the B0 run, 10 s into its round. 1920×1080 |
| [14_live_after_web.jpg](Screenshots/Raw/14_live_after_web.jpg) | Real-time frame of the NavReady run, at the same moment of its round. 1920×1080 |

**Annotated** (Inter captions). 01–06 are drawn by `Tools/annotate.py` from [Tools/showcase/annotations.json](../Tools/showcase/annotations.json); 07, 08 and 09 by `make_stills.py`:

| File | Caption | Numbers |
|---|---|---|
| [01_overview_annotated_web.jpg](Screenshots/Annotated/01_overview_annotated_web.jpg) | The forest says when it is ready. | 16 / 16 cells identical; own cost 0.003 ms, median |
| [02_problem_annotated_web.jpg](Screenshots/Annotated/02_problem_annotated_web.jpg) | Content first. Navigation some time later. | none |
| [03_after_annotated_web.jpg](Screenshots/Annotated/03_after_annotated_web.jpg) | Generate, commit, rebuild, ready. | none |
| [04_cell_annotated_web.jpg](Screenshots/Annotated/04_cell_annotated_web.jpg) | Its own tiles, not the whole world. | Own cost 0.45 ms, worst frame of both configurations |
| [05_map_annotated_web.jpg](Screenshots/Annotated/05_map_annotated_web.jpg) | Each cell on its own clock. | none |
| [06_honest_annotated_web.jpg](Screenshots/Annotated/06_honest_annotated_web.jpg) | It tells you when. It is not faster. | Time to navigable 20.4 → 36.1 ms, median; AI path failures not measured |
| [07_live_before_annotated_web.jpg](Screenshots/Annotated/07_live_before_annotated_web.jpg) | Nothing says "ready". (Frame 13) | The values in the picture are the run's own: illustrative |
| [08_live_after_annotated_web.jpg](Screenshots/Annotated/08_live_after_annotated_web.jpg) | Every cell reports. (Frame 14) | Bench medians in the caption; live values illustrative |
| [09_before_after_web.jpg](Screenshots/Annotated/09_before_after_web.jpg) | Before/after card: frames 13 and 14, each with a 1:1 detail and its live lines | Bench medians under each side; live values illustrative |

## Videos (not in git)

In the git-ignored `Portfolio/Video/` and the portfolio's shared drive folder. Made by [Tools/showcase/make_videos.py](../Tools/showcase/make_videos.py); how the real-time part was recorded and checked is in [08](../Explanation/08_Debugging_And_Profiling.md). All files: H.264 High, yuv420p, `+faststart`, no metadata.

| File | Format | Contents |
|---|---|---|
| `NavReadyPCG_Cinematic_1440p.mp4` | 2560×1440, 30 fps, AAC, 62.5 s, 144.9 MB | Title card → the trail → the forest grows → before: no cell reports → after: every cell reports → one cell close up → morning light → the bench card → the trail from above (caption: determinism) → the lamps (caption: the honest limit) → end card with the bench numbers, the CC0 credits and Krish Gangani. 0.8 s cross-fades; CC0 forest sound and a quiet CC0 music bed |
| `NavReadyPCG_Gameplay_1080p60.mp4` | 1920×1080, 60 fps, AAC, 47.0 s, 131.2 MB | Two real-time runs of the packaged Showcase, joined with a plain cut at 23.5 s: B0, then NavReady. Same cells, seeds, schedule and camera path. The scenery forest around the cells is thinner than in the film and the stills, to hold 60 fps while recording; the cells' own content is the same. The panel shows the mode, the cells filled, the cells reported ready and the last cell's wait. Forest sound only |

**Smoothness of the gameplay recording** (measured by `make_videos.py gameplay` with [measure_repeats.py](../Tools/showcase/measure_repeats.py); a frame is a repeat when it differs from the one before by less than 0.1 at 480×270 greyscale; the first and last second, the fades, are left out): 0.63 % repeated frames, never two in a row (limit: under 2 %, no run of three).

## Upload kit (not in git)

In `Portfolio/Fiverr/` and the shared drive folder. Built and checked by [Tools/fiverr_kit.py](../Tools/fiverr_kit.py) from [Tools/showcase/fiverr_kit.json](../Tools/showcase/fiverr_kit.json). `fiverr_kit.py check` prints `KIT OK`.

| File | What it is |
|---|---|
| `01_cover_1024x768.png` | The cover: a 4:3 part of still 02, darkened towards the bottom for the text, with the project name, one line and two bench results |
| `02_before_after_1024x768.png` | The before/after card (annotated 09) |
| `03_ready_cell_1024x768.png` | Still 06 with one line of text |
| `04_forest_1024x768.png` | Still 01 with one line of text |
| `NavReadyPCG_Fiverr.mp4` | The film at 1920×1080, 62.5 s, 47.5 MB |
| `NavReadyPCG_Project_Explained.pdf` | 8 pages in plain English: problem, investigation, solution, architecture, tests, measured results with their limits, the Showcase |
| `Fiverr_Portfolio.txt` | Listing title (45 characters) and description (1,025 characters) |
