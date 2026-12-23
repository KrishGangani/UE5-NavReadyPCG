# 08 · Debugging And Profiling: NavReadyPCG

How to see what the project does and what it costs, with the tools that exist in the repository. The debug view `nr.Debug` was planned and not built (`02`).

## The benchmark's own traces

| Question | Where to look |
|---|---|
| Did every cell become ready, and when? | `Saved/NRRuns/` and `Benchmarks/Raw/*_cells.csv`: one line per cell with its times and its content hash |
| What does NavReady cost? | CSV column `Exclusive/GameThread/NavReady` in a capture; `python -I Tools\csv_stats.py <capture> --columns Exclusive/GameThread/NavReady` |
| Where does the navigation time go? | CSV columns `Exclusive/GameThread/NavigationBuild` and `NavigationBuildDetailed/*` |
| Did a run mean anything? | The director's summary line in the run's log. It fails a run when a cell isn't ready, when its props don't block the navmesh, or when the content changed between "generated" and "ready" |
| Is the content the same as before? | `Tools\compare_hashes.py` on the logs of two runs |

Useful engine commands in a Development build: `show Navigation` (the navmesh), `stat unit`, `log LogNavigationDirtyArea VeryVerbose` (who marks which area), `pcg.RuntimeGeneration.EnableDebugOverlay 1`.

## When a cell never becomes ready

1. **State stays `Generating`:** PCG never finished it. Is the generation source inside the radius? Is there an `APCGWorldActor`?
2. **State stays `Generated`:** no navmesh generator yet, or other cells are ahead in the commit queue (one per frame).
3. **State stays `Committed`:** tiles inside the cell's grown bounds are still waiting. Look for something that marks the same area as changed again and again, such as a moving object that affects navigation.
4. **Ready at once, but the props are walkable:** the props are not in the navmesh. Collision must block Pawn, and the area must be marked (`06` §30).

## Showcase media pipeline (Stage B, 2026-12-23)

Not a measurement: the Showcase is for show, and none of its numbers is a result.

**Seeing the wait.** The log prints one line per cell, `Cell 3 ready 21.4 ms after PCG finished: 512 of 2288 points blocked` (example). If "blocked" is 0, the props have no collision or never reached navigation.

**Renders.** Movie Render Queue runs in `-game` mode with a warm-up of 64 frames per camera cut. The plugin works during it as in a game: PCG generates, tiles rebuild, cells report. The real-time status panel does not appear in these renders; the live frames come from the recorded runs.

**The real-time recording** is made by `Tools\showcase\capture_gameplay.py takes`. It is two runs, not one with a switch: B0 and NavReady, each with the same cells, seeds, schedule and camera path. Each run starts after a pause of 240 s, so the GPU starts cool, and only when the PC is quiet. `make_videos.py` takes one whole round of each and joins them with a plain cut:

- The game runs in a borderless window of exactly 1920×1080 pixels, always on top. Windows may stretch the timer of a covered window, and a 60 fps limit then gives frames of 17, 17 and 29 ms.
- `SetProcessInformation` tells Windows to always honour the game's request for a 1 ms timer.
- The recorder (ffmpeg, Windows Graphics Capture, the GPU's own H.264 encoder) writes every frame once, with the time it reached the desktop. Neither it nor the game is tied to certain CPU cores; in an earlier project that made no useful difference.
- `make_videos.py retime` puts each frame into the 1/60 s slot of its arrival. Nothing is interpolated. A frame that came late leaves the one before it on screen longer, as it was.
- The same rule is checked on each run's own timing and, with `measure_repeats.py`, on the finished file: under 2 % repeated frames and never three in a row. The figures are in `09`, Stage B.

**Probe first.** `capture_gameplay.py probe` runs the same scene for 23.5 s (1,410 frames) with the CSV profiler, after a rest of 150 s or more. It passes when the GPU's median is 13 ms or less, the 99th percentile of the frame time 18.5 ms or less and no frame is over 25 ms. It only decides the settings of the recording; its times are not results of the project. When only the frame spikes miss, the probe is repeated once, and then the recording is made and judged by its own held frames. A GPU median over 13 ms means: thin the view.

| Probe (packaged Showcase, 1920×1080, 60 fps limit) | GPU median | Frame p99 | Frames over 25 ms | |
|---|---|---|---|---|
| Full forest, 67 % screen percentage | 21.6 ms | 38.0 ms | 54 | missed |
| 60 % of the undergrowth, sway only within 25 m | 20.2 ms | 24.4 ms | 15 | missed |
| … and coarser sun shadows | 18.7 ms | 24.3 ms | 17 | missed |
| … at 60 % screen percentage | 17.0 ms | 22.5 ms | 12 | missed |
| … at 50 % | 15.0 ms | 45.3 ms | 58 | missed |
| Thinned view: 60 % of the trees, 50 % of the undergrowth, nothing beyond 90 m, no undergrowth shadows | 7.5 ms | 60.9 ms | 53 | GPU passed, spikes missed (busy PC) |
| The same, repeated | 7.7 ms | 50.4 ms | 34 | GPU passed, spikes missed (busy PC) |
| Denser again: 85 % of the trees, 70 % of the undergrowth, nothing beyond 150 m. **Quiet PC; used for the recording** | 6.5 ms | 19.9 ms | 11 | GPU passed; one slow frame per new cell |

**The forest in the real-time video is thinner than in the film and the stills.** The GPU could not draw the full forest in 13 ms. `-NRShowcaseTrees=`, `-NRShowcasePlants=`, `-NRShowcaseReach=` and `-NRShowcaseNoPlantShadows` thin the scenery around the cells, for these runs only. What PCG places in the cells is never thinned.

**The slow frame of every new cell is PCG creating the content.** In the last probe, on a quiet PC, exactly one frame per new cell was over 25 ms (28 to 31 ms), and no other frame. In that frame PCG's tick took 12 to 14 ms; for about 22 frames after it, PCG took about 8 ms per frame, until the cell was complete. When nothing is generated, it is 0.1 ms. Where the game thread's time went:

| Stat (last probe) | While a cell is generated |
|---|---|
| `Exclusive/GameThread/Tickables` (PCG's subsystem ticks here) | 11.6 to 14.1 ms in the cell's first frame, then median 8.3 ms |
| `Exclusive/GameThread/NavReady` (the plugin) | at most 0.05 ms |
| `NRShowcase/GameThread/Director` (the Showcase class) | median 0.3 ms, at most 1.2 ms, in the whole probe |

`SceneCulling/NumAddedInstances` is above zero in the frames that follow: components are added one after another. A Showcase cell picks from 40 mesh entries and PCG makes one component per mesh; the bench uses two meshes. PCG checks its budget (`pcg.FrameTime`, 5 ms) between steps, so a longer step still runs whole. That creating components is what takes the time is **[inferred]** from these counts; no trace was taken. Two things follow:

- NavReady does not cause this and does not cure it. It decides when a cell is *reported*, not how fast PCG *builds* it.
- Nothing was changed to hide it. The short hold when a cell appears in the real-time video is this frame. A larger game would use fewer meshes per cell, or create the components ahead of time.

**The first pair of recordings was disturbed by other programs on the PC** (2026-12-24, 02:00 to 02:11). Large builds of other software used the whole CPU (the load counter showed 100 %). The two probes before it have the same problem: in 31 of the 53 slow frames of the first one, neither PCG nor the project was working; the game simply did not get the processor. Its figures:

| Disturbed run | Held frames | Longest time one frame stayed | Longest gap |
|---|---|---|---|
| B0 | 5.89 % | 5 of the 60 fps frames | 97.0 ms |
| NavReady | 5.46 % | 3 | 67.0 ms |

The pair was recorded again once, by the same rule: rest, wait until the PC's CPU load is under 25 %, record. Those are the runs in the video (2026-12-24, other load 9 to 14 %):

| Recorded run | Held frames | Longest time one frame stayed | Longest gap |
|---|---|---|---|
| B0 | 1.21 % | 2 of the 60 fps frames | 37.0 ms |
| NavReady | 0.28 % | 2 | 37.0 ms |

Both pass (under 2 %, never three held frames in a row). The difference between the two is not a result: it is one short recording of each, on a PC that also ran the recorder.
