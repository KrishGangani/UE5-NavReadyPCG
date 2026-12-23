# 09 · Testing And Benchmarks: NavReadyPCG

**Rule:** every check is recorded with its date, its exact command and its result, **including failures**. The full functional and benchmark sections are filled in during Phases 5–8. Results from earlier phases are recorded as they happen.

**Every Unreal job runs through the machine-wide queue** (`tools\ue_queue.py run --project P08 …`), which runs one job at a time for all ten portfolio projects and keeps a log per job. The job id is given for each run.

---

## Phase 4 · Foundation checks (2026-11-21)

All six checks run in one queue job: `Tools\phase4_checks.bat` (`05` A8). Toolchain for every build: **MSVC 14.44.35229**, Windows SDK 10.0.22621.0 (UBT log line "Using Visual Studio 14.44.35229 toolchain").

### Run 1: job `20261121_010634_02ba08` (exit 0, 251.6 s)

| # | Check | Command (from `P08_NavReadyPCG\`) | Result |
|---|---|---|---|
| F-1 | Editor target builds | `Tools\build.bat NavReadyPCGEditor Development` | ✅ Succeeded in 63.4 s; 12 actions; **0 errors, 0 warnings**. `UnrealEditor-NavReadyPCG.dll` and `UnrealEditor-NavReadyPCGCore.dll` linked, so the plugin's private `PCG` and `NavigationSystem` dependencies resolve and link in the editor |
| F-2 | Game target builds | `Tools\build.bat NavReadyPCG Development` | ✅ Succeeded in 39.8 s; 24 actions; **0 errors, 0 warnings**. `NavReadyPCG.exe` linked (monolithic, including PCG and the navigation system) |
| F-3 | Uncooked game loads the map, both systems present, quits | `Tools\smoke_game.bat` (`UnrealEditor-Cmd … -game -nullrhi …`) | ✅ Exit 0. `Mounting Project plugin NavReadyPCGCore`; `InternalLoadLibrary: 'NavReadyPCGCore'`; `Template_Default` loaded in 0.098 s; `pcg.FrameTime = "5"`, `pcg.RuntimeGeneration.NumGeneratingComponents = "16"`, `ai.navigation.MaxDirtyAreasCountWhileSuspended = "32768"`, all `LastSetBy: Constructor`. **0 errors.** ⚠️ **22 warnings:** 21 `LogEditorDataStorageUI` (engine-side, from running the editor binary in `-game`; UE5-UpdateBudget saw the same) and **1 `LogEnhancedInput`** ("does not have a valid PlayerInput object"), which is project configuration → fixed (below) |
| F-4 | Package a **Development** build | `Tools\package.bat` | ✅ BUILD SUCCESSFUL; BuildCookRun 73.0 s (cook 34.1 s, stage 35.7 s); 516 packages cooked; cook "Success - 0 error(s), 0 warning(s)"; **0 errors, 0 warnings** in the whole step. Output `Build\Windows\NavReadyPCG.exe` (983 MB staged, git-ignored) |
| F-5 | Packaged build runs without a GPU | `Tools\smoke_packaged.bat nullrhi` | ✅ Exit 0; map loaded in 0.030 s; the same three cvar values, so **PCG and the navigation system are in the packaged build**. **0 errors.** ⚠️ 1 warning: the same `LogEnhancedInput` line |
| F-6 | Packaged build runs on the GPU | `Tools\smoke_packaged.bat gpu` | ✅ Exit 0; D3D12, SM6; **chosen adapter 0 = NVIDIA GeForce RTX 5070 Laptop GPU** (driver 610.47), not the integrated Intel UHD; map loaded in 0.114 s; the same cvar values. **0 errors.** ⚠️ 1 warning: the same `LogEnhancedInput` line. Observation: 35 s passed between the window closing and "Preparing to exit" (first GPU run of a fresh build); checked again in run 2 |

**Fix after run 1:**
1. **The warning.** The engine's default player input class is the legacy `UPlayerInput` (`Runtime/Engine/Private/UserInterface/InputSettings.cpp:52`); the Enhanced Input plugin casts it to `UEnhancedPlayerInput` (`EnhancedInputSubsystems.cpp:79`) and warns when the cast fails (`:118`). Added `Config\DefaultInput.ini` with the two class lines Epic's template ships (`05` A7).
2. **An inert flag.** `-ExitAfterSeconds=0`, copied from UE5-UpdateBudget's smoke script, has no reader anywhere in 5.8.4's `Engine/Source` or `Engine/Plugins/Runtime` (grep, 2026-11-21). The runs exited because of `quit`. Removed from both smoke scripts.
3. **The engine wrote a block into `DefaultEngine.ini`** during F-3 (`AndroidFileServerEditor` settings with a random `SecurityToken`). First left as written; after run 2, on a portfolio-wide rule, the block was deleted and the plugin disabled in the `.uproject`, then checked in run 3 (`05` A1, A7).

### Run 2 (after the fix): job `20261121_011834_043b10` (exit 0, 92.1 s)

| # | Check | Result |
|---|---|---|
| F-1, F-2 | Editor and game builds | ✅ Succeeded, **0 errors, 0 warnings**. Both were up to date (0 actions): only configuration and scripts changed, so run 1's F-1/F-2 remain the compile evidence |
| F-3 | Uncooked smoke | ✅ Exit 0; map in 0.050 s; the three cvar values as in run 1. **0 errors.** The `LogEnhancedInput` warning is **gone**. The remaining 21 warnings are all `LogEditorDataStorageUI: Unable to register widget factory '…' as purpose '0' isn't registered`: editor UI modules that the **editor binary** loads in `-game` mode, not project code, and absent from the packaged runs below |
| F-4 | Package Development | ✅ BUILD SUCCESSFUL; BuildCookRun 70.1 s (cook 31.5 s, stage 35.3 s); 516 packages cooked; **0 errors, 0 warnings** |
| F-5 | Packaged, no GPU | ✅ Exit 0; map in 0.036 s; the three cvar values; **0 errors, 0 warnings** |
| F-6 | Packaged, GPU | ✅ Exit 0; **adapter 0 = NVIDIA GeForce RTX 5070 Laptop GPU**; map in 0.070 s; the three cvar values; **0 errors, 0 warnings**. Shutdown took 0.25 s from the window closing to "Exiting" (run 1's 35 s gap did not recur, so it was a first-run effect of the fresh build, not a project problem) |

### Run 3 (Android File Server disabled): job `20261121_014938_07280f` (exit 0, 118.0 s)

Changed since run 2: `{ "Name": "AndroidFileServer", "Enabled": false }` in the `.uproject`, and the engine-written block deleted from `DefaultEngine.ini` (`05` A1, A7).

| # | Check | Result |
|---|---|---|
| F-1 | Editor build | ✅ Succeeded in 17.2 s; 4 actions (relinked for the changed plugin set); **0 errors, 0 warnings** |
| F-2 | Game build | ✅ Succeeded in 25.9 s; 3 actions; **0 errors, 0 warnings** |
| F-3 | Uncooked smoke | ✅ Exit 0; map in 0.050 s; the three cvar values. **0 errors**; only the 21 engine-side `LogEditorDataStorageUI` warnings of the editor binary (run 2). **`DefaultEngine.ini` was unchanged after this editor run**: no `AndroidFileServer` section reappeared, and the plugin no longer mounts |
| F-4 | Package Development | ✅ BUILD SUCCESSFUL; BuildCookRun 58.8 s (cook 20.9 s, stage 34.7 s); 516 packages cooked; **0 errors, 0 warnings** |
| F-5 | Packaged, no GPU | ✅ Exit 0; map in 0.021 s; the three cvar values; **0 errors, 0 warnings** |
| F-6 | Packaged, GPU | ✅ Exit 0; chosen adapter 0 (the RTX 5070 Laptop GPU, as in runs 1–2); map in 0.052 s; the three cvar values; **0 errors, 0 warnings** |

**Repository history:** the token had only been in local, never-pushed commits. Those commits were folded into one before hand-off, so it appears nowhere in the published history (checked with `git log -p`).

**Phase 4 result:** the editor and game targets build with **0 errors and 0 warnings**, the packaged Development build runs on the RTX GPU with **0 errors and 0 warnings**, and the packaged game contains both PCG and the navigation system.

**What Phase 4 taught us:**
- **Check what the launcher engine can link before designing around it.** Declaring the plugin's `PCG` and `NavigationSystem` dependencies before any code uses them cost nothing and proved, in the first build, that both link into the editor and the packaged game.
- **Treat every warning as a finding.** The one project-side warning came from a missing two-line config file, not from code, and would have repeated in every benchmark log.
- **Check copied flags against the engine you use.** A flag that does nothing is harmless today and misleading tomorrow.

---

## Step S1 · World spike (2026-11-21)

**Question (`03` S1, `01b #8`):** can a world built entirely at runtime, in a **packaged** build, get a navmesh and run PCG's runtime-generation scheduler? **Answer: yes.** The editor-scripted map fallback is not needed.

All runs: packaged Development build, `Tools\s1_checks.bat` through the queue (build both targets → package → `run_packaged.bat … "-NRSpike -NRExit"` without and with the GPU).

### Queue jobs, in order (failures included)

| Job | Result | What it showed |
|---|---|---|
| `20261121_025738_2c007e` | ❌ editor build failed (3 compile errors), **but the job reported exit 0** | `FPCGRuntimeGenerationRadii` members are protected (`C2248` ×2); `SetGraphLocal` needs `PCGGraph.h` (`C2664`). And the check script's `call :step … \|\| exit /b` returned 0 under `cmd /c` (`07`, `05` B6) |
| `20261121_030031_e2fbc3` | ❌ builds ok; spike **FAILED** in both runs, again with exit 0 | Navmesh: **PASS**. Graph wiring failed: the input node has no `"Input"` pin (`LogPCG: Error: From node DefaultInputNode does not have the Input label`). The game's non-forced exit dropped its return code. A `LogCrowdFollowing` warning at every exit |
| `20261121_031954_8afd7b` | ❌ exit 1 (correctly reported now) | Wiring still "failed": `AddLabeledEdge` returns "did the target pin drop edges", not success (`07`) |
| `20261121_034752_6bbeb7` | ✅ exit 0, 132.3 s | **All three checks PASS** in both runs, 0 warnings, 0 errors (table below) |
| `20261121_041759_85fac9` | ❌ editor build failed, **exit 6 reported correctly** (the fixed script) | The simplify pass's `GetNavigation(const UWorld*, …)` helper: `FNavigationSystem::GetCurrent<T>` returns a `const T*` for a const world (`C2440`). Fixed by taking `UWorld*` |
| `20261121_050716_007faa` | ✅ exit 0, 133.4 s | **The final S1 code** (after `code-review`, the simplify pass and the `const` fix): editor build 30.5 s and game build 31.8 s, both **0 errors, 0 warnings**; cook "Success - 0 error(s), 0 warning(s)"; all three checks PASS in both runs; 0 warnings and 0 errors in both game logs |

### The three checks (job `20261121_034752_6bbeb7`; the final job `20261121_050716_007faa` repeated them: path after 0.05 / 0.37 s, generation started at 3,500 / 3,497 cm with 110 instances, carve PASS at 4.01 / 4.02 s)

| # | Check | No GPU (`-nullrhi`) | GPU (RTX 5070, adapter 0) |
|---|---|---|---|
| S1-a | **Runtime navmesh:** a runtime bounds volume (with an added box) → the engine spawns and builds the `RecastNavMesh`; a corner-to-corner `FindPathSync` across the 200 m arena | ✅ result 3 (Success), not partial, 2 points, 268.7 m = the straight line, after 0.06 s | ✅ the same, after 0.35 s |
| S1-b | **Runtime generation:** a runtime-spawned `APCGWorldActor`; the camera starts 55 m from the cell's box and flies in; generation must start inside the 35 m radius | ✅ started at 3,500 cm, 110 instances, generated within one frame | ✅ started at 3,498 cm, 110 instances |
| S1-c | **Props reach navigation uncoordinated:** after generation and 2 idle navigation frames, no navmesh under prop 0, navmesh half-way to the next prop | ✅ under the prop: no; between: yes; ISM navigation-relevant: yes (4.01 s) | ✅ the same (4.02 s) |
| S1-d | Logs | ✅ 0 warnings, 0 errors | ✅ 0 warnings, 0 errors |
| S1-e | Builds | ✅ editor and game: 0 errors, 0 warnings; cook "Success - 0 error(s), 0 warning(s)" | |

**What S1 established, beyond the question:**
1. **Finding 2 of `01b` is now measured**, not only read in the source: CPU-spawned PCG instances with Pawn-blocking collision change the navmesh with no coordination at all (S1-c).
2. A runtime level needs three things the engine doesn't do on its own: navigation bounds with real extent, `RuntimeGeneration=Dynamic`, and an `APCGWorldActor`. The engine does spawn the navmesh itself.
3. **Three ways a check could falsely pass or fail were found and fixed** before any measurement depends on them: the batch exit code (0 for a failed step), the game's exit code (0 for a failed check), and two misread engine return values (`AddEdge`, `AddLabeledEdge`).

### Audit trail for S1

**`code-review` (medium), 10 findings, all fixed** (5 important, 5 nits):

| # | Finding | Fix |
|---|---|---|
| 1 | `if errorlevel 1` misses a crash (NTSTATUS codes are negative) | `if %ERRORLEVEL% neq 0 exit /b %ERRORLEVEL%`; reproduced: `-1073741819` now stops the script |
| 2 | The navmesh check could read navigation before its first build and lock in a FAIL | Every check is retried until it passes or the run times out |
| 3 | The navmesh check could never run if the build took longer than the camera's 4 s approach | The check no longer depends on the camera |
| 4 | The carve check could run before the new props' deferred octree registration | Retried until it passes (and still waits for 2 idle frames) |
| 5 | The projection's ±200 cm vertical extent could find navmesh on top of a prop | Query 10 cm above the floor, ±20 cm |
| 6 | A failed graph left a deferred, unfinished cell actor in the world | Graph first; `Destroy()` on a failed `Configure` |
| 7 | A set-up failure skipped the summary line | `FinishChecks` logs the summary on every path |
| 8 | A failed radius write left the override on with the unlimited default | `Configure` returns `false`; the override is set only if both writes succeeded |
| 9 | `-Key=Value` arguments were split by batch | Game arguments are one quoted string (`%~3`); tested |
| 10 | 05/06/04 didn't cover the new files | `05` Part B, `06` §7–16, `04` §7–15 |

**Simplify pass** (four angles, done by hand: this project runs no sub-agents), 6 changes, none changing behaviour: one `GetGeneratedComponents` helper instead of two copies of the tag filter (reuse); one `GetNavigation` lookup instead of three (reuse); `enum class EVerdict` instead of `0/1/-1` (simplification); `AllChecksPassed()` used instead of a duplicate expression; the unreachable "PENDING" text removed; the floor-scale expression named once. Efficiency: nothing material (the per-frame retries stop at the first pass and only run in the spike). Altitude: the fixes sit at the right depth (forced exit only on failure because Windows drops the code; reflection because the members are protected; config to remove the crowd manager).

---

## Step S2 · Content and the determinism hash (2026-11-21)

**Question (`03` S2, SC2):** does the same seed give the same content, run to run, with and without the GPU, cooked and uncooked; does another seed change every cell; and does the layout leave every open floor point reachable? **Answer: yes, after one calibration.** The first run found one enclosed sample point; narrowing the jitter removed it (below). The final job passes every check.

All runs: `Tools\s2_checks.bat` through the queue (build both targets → `run_tests.bat NavReadyPCG.Hash` → package → five runs with `run_game.bat … "-NRRun -NRSeed=… -NRRunTag=… -NRExit"`: seed 1 twice, seed 2, seed 1 on the GPU, seed 1 uncooked → `compare_hashes.py`).

### Queue jobs, in order

| Job | Result | What it showed |
|---|---|---|
| `20261121_055827_38d320` | ❌ exit 1 (correctly: the comparison failed), 192.5 s | Builds 0 errors / 0 warnings (editor 21.6 s, game 19.6 s); the 5 hash tests pass; cook "Success - 0 error(s), 0 warning(s)", 526 packages. **Determinism: PASS** (table below). **Pocket check: FAIL**: one sample point in cell 15 enclosed, in all four seed-1 runs (seed 2: none). Jitter was ±50 cm |
| `20261121_070934_305b46` | ✅ exit 0, 204.8 s | **The final S2 code** (jitter ±25 cm, pocket points logged): builds 0 errors / 0 warnings (editor 23.6 s, game 26.4 s); 5 of 5 hash tests; cook 0 / 0, 526 packages; **0 pocket points in every run**; determinism PASS again (seed 1 run hash `0x8CEE4992` in all four runs, seed 2 `0x5C3BCDAF`, 16 of 16 cells differ); `S2 check: PASS` |

### The checks (first job; the final job repeated S2-a to S2-h and S2-j with the same outcome, and passed S2-i)

| # | Check | Result |
|---|---|---|
| S2-a | Builds | ✅ editor and game: 0 errors, 0 warnings |
| S2-b | Unit tests `NavReadyPCG.Hash.*` | ✅ 5 of 5 (`Found 5 automation tests`; `Empty`, `IgnoresFloatNoise`, `OrderIndependent`, `QuaternionSign`, `SeesRealChanges`: Success; exit 0) |
| S2-c | Package | ✅ 0 errors, 0 warnings |
| S2-d | Layout facts logged by the director | ✅ both shapes span z −50 to 50 cm around their pivot (the centre: the scale range's premise); 988 cm tiles from the world origin, aligned with the cells; 16/16 cells with props that block navigation |
| S2-e | Content | ✅ 900 instances in every run; 49 / 56 / 64 per cell (mean 56.2), as the lattice predicts |
| S2-f | **Same seed, same content** | ✅ seed 1: run a = run b = GPU = uncooked in **16 of 16 cells** (run hash `0x29449002` in all four) |
| S2-g | **Another seed changes every cell** | ✅ seed 2: content differs in **16 of 16 cells** (run hash `0xA7EE575A`) |
| S2-h | Instance order (H6) | Observed: the order-dependent hash also matched in all 16 cells of all four seed-1 runs, so PCG produced the same instance order every time here. Reported, not required |
| S2-i | **No pockets** | First job ❌: cell 15, 1 of 156 open sample points unreachable, in every seed-1 run; seed 2: 0. **Final job ✅: 0 in every run** (149 to 167 open points per cell of 196) |
| S2-j | Logs | ✅ packaged runs: 0 warnings, 0 errors. Uncooked: 0 errors and the 21 engine-side `LogEditorDataStorageUI` warnings of the editor binary (as in Phase 4, F-3) |

**Timing facts** (functional runs; no timing claims are made from them): the navmesh was complete 0.05–0.28 s after begin play; a cell generated in 2–15 ms from start to done; the pocket check (about 2,500 path queries) took 0.18–0.21 s.

### What the first run taught us

1. **A layout can enclose a pocket even when every gap is wider than the agent.** With ±50 cm of jitter the narrowest gap is about 1 m, wider than the 68 cm agent, but the navmesh closes gaps narrower than about 1.15 m: the 34 cm radius is rounded up to two 19 cm voxels on each side, and rasterization can add up to a voxel more on each side **[inferred]**. One sample point in one cell of one seed was enclosed. **Change:** jitter ±25 cm, so the narrowest gap is about 1.5 m (`02` §14, `05` C3). The run's own check found it; the agents in S4 would otherwise have reported it as path failures.
2. **Without the GPU, game time runs ahead of the wall clock.** The same path in game time put the last cell's generation at 8.2 s without the GPU, 11.4 s uncooked, and 20.1 s on the GPU (where the path predicts 20.09 s). Without rendering a frame takes well under 0.5 ms, and the world clamps each frame's game time to at least `MinUndilatedFrameTime` = 0.5 ms (`BaseGame.ini:198`, `WorldSettings.cpp:334–343`, `LevelTick.cpp:1599`). So `-nullrhi` runs are for functional checks only; every measurement runs on the GPU (`07`).
3. **The content hash is stable across builds and RHIs**, and so is the instance order in this workload.

### Audit trail for S2

**`code-review` (medium), 9 findings: 8 fixed, 1 refuted** (4 important, 5 nits). Review of the working-tree diff against `474d40f`, before the first S2 build:

| # | Finding | Outcome |
|---|---|---|
| 1 | `run_game.bat`: in `uncooked` mode, `exit /b %ERRORLEVEL%` sat inside an `if ( … )` block, which cmd expands when it reads the block, so a failed uncooked run returned 0; with no editor start, `compare_hashes.py` could read an old log | **Fixed:** each launch on its own line (`goto :uncooked`); the old log is deleted first. Reproduced: 0 inside a block, 3 with the `goto` (`07`) |
| 2 | Props too low to block: centre-pivot shapes on the floor stand 50 cm × scale tall, so at scale 0.6 (30 cm) they are under the 35 cm step height, and their tops fall inside the pocket query band | **Fixed:** scale 0.9–1.4 (45–70 cm); jitter ±0.5 m so every gap stays ≥ about 1 m; the director logs the meshes' bounds so the pivot is a recorded fact (`02` §14, `05` C3) |
| 3 | The pocket check trusted one idle navigation frame (S1 required two) | **Fixed:** `RequiredIdleFrames = 2` in a row |
| 4 | A run passed even if no prop reached navigation (S1's carve check was gone) | **Fixed:** the run also needs props in every cell and at least one blocked sample point per cell |
| 5 | Delegates were bound, and `FinishSpawning` called, before the cell's record existed | **Fixed:** record and cell first |
| 6 | A cell generating before the flight would get a time measured from 0 (boot) | **Fixed:** it is logged as an error and fails the run |
| 7 | `compare_hashes.py` crashed on a missing log; an empty reference gave a misleading message | **Fixed:** reported as failures; self-test re-run |
| 8 | `run_tests.bat` would pass if the filter matched no test | **Refuted by the source:** zero matches is an error unless a command allows it (`bAllowZeroTestResults` defaults to false, `AutomationCommandline.cpp:346–355, 868`), and errors make `Quit` exit −1 (`:491–504`) |
| 9 | `-NRSeed` could overflow `BaseSeed × 100`; `-NRRunTag` could write outside `Saved/NRRuns` | **Fixed:** seed clamped to 0–1,000,000; tag through `FPaths::MakeValidFileName` |

**Simplify pass** (four angles, done by hand: this project runs no sub-agents): one `NRBench::ArenaCorner()` instead of two copies of the corner arithmetic (reuse); the header's command-line notes brought up to date. Efficiency: the pocket check runs about 2,500 path queries once, after the measurement, in about 0.2 s (above). Altitude: global idleness is used only by the director at the end of a run; per-cell readiness belongs to the plugin (S3), which must not use it (`07`).

---

## Step S3 · The readiness observer and the measurement harness (2026-11-21)

**Question (`03` S3):** does NavReady's probe report each cell's "tiles rebuilt" moment correctly, in time to measure M1 for every cell of a B0 run, with the CSV columns the comparison needs? **Answer:** yes for B0 (16 of 16 cells reach ready in every run, M1 measured per cell, all CSV columns present). The one-cell probe-vs-engine agreement check was not run (project closed early).

All runs: `Tools\s3_checks.bat` through the queue (build both targets → every `NavReadyPCG.*` test → package → `csv_stats.py` and `check_probe.py` self-tests → `run_bench.py --configs B0 --runs 1` (priming + 1 run, pinned, real time at 60 fps, real GPU) → `run_bench.py --cells 1 --no-prime` → `check_probe.py` on the one-cell capture).

### Queue jobs, in order (failures included)

| Job | Result | What it showed |
|---|---|---|
| `20261121_083650_13fc7a` | ❌ editor build failed, exit 6 (correctly reported) | `RecastNavMeshGenerator.h(21): fatal error C1083: Cannot open include file: 'Recast/Recast.h'`: the Recast headers belong to the `Navmesh` module, which `NavigationSystem` depends on privately. Fixed by adding `Navmesh` to the plugin's private dependencies (`05` D3b, `07`) |
| *(retry, cancelled when the project was closed early)* | — | Not run; the S3 code was built and run in the final job instead (below) |

### Audit trail for S3

**`code-review` (medium), 10 findings, all fixed** (3 important, 7 nits). Review of the working-tree diff against `1b217ff`, before the first S3 build:

| # | Finding | Fix |
|---|---|---|
| 1 | `s3_checks.bat`'s `:step` passed `%2 … %9`: eight arguments, so the benchmark steps lost their last options (`--label`, `--cells 1`, `--no-prime`) and the probe check would have found no capture | Arguments collected with `shift` in a loop; tested with ten arguments, one quoted, and with a failing command (`07`) |
| 2 | `check_probe.py` ignored tile tasks already running in the commit frame, and could call a correct run inconclusive | The commit frame counts; a self-test case for it |
| 3 | The readiness bounds used `GrowBoundingBox` (low, high), while the engine grows dirty areas by (high, low): narrower on one side if the two differ | The larger growth per axis on both sides (`05` D3) |
| 4 | `HasDirtyTiles(FBox)` doesn't see a tile in the middle of a time-sliced rebuild | `static_assert(RECAST_ASYNC_REBUILDING)`: time slicing only happens without asynchronous rebuilding, the default (`RecastNavMesh.h:28–32`) |
| 5 | A cell seen generated while no generator existed got ungrown bounds for good | It waits in `Generated` until a generator exists |
| 6 | The CSV events used the registry index, which moves when a cell unregisters | A stable `Id` per cell, given at registration |
| 7 | A run that never started its flight still logged `BenchEnd` and converted NavReady times from 0 | Both only if the flight started; otherwise −1 |
| 8 | `run_bench.py` accepted `--cells` outside 1–16 and labels with spaces | Both rejected |
| 9 | The S3 code had no matching `Explanation/` updates yet | `05` Part D, `06` §24–29, `04` §23–27, `07`, `01`/`02`/`03`, `Benchmarks/README.md` in this step |
| 10 | A late "generated" event after a cancel moved an idle cell to `Generated` | `OnGenerated` only from `Generating`; two test assertions |

**Simplify pass** (by hand): nothing removed. The subsystem's per-frame loop already reads only plain data; the two "ready" counts in the director (live components for the settle wait, copied records for the pass rule) answer different questions, so both stay. Efficiency: `HasDirtyTiles(FBox)` walks the pending and running tile lists for each committed or ready cell (16 cells × at most a few hundred tiles per frame); the cost is measured as `Exclusive/GameThread/NavReady` (SC6). Altitude: the probe lives in the plugin, the director only reads it.

---

## Final step · NavReady in its smallest working form, and the short batch (2026-11-21)

**Owner's direction:** finish now: the core feature in the game, one short batch (B0 vs NR, 2 runs + priming), no further campaigns, no code review.

| Job | Result | What it showed |
|---|---|---|
| `20261121_111500_859557` | ❌ exit 2, 116.7 s | Builds ✅ (0 errors, 0 warnings); **9 of 9 automation tests pass** (5 hash + 4 cell); package ✅ (cook 0 errors / 0 warnings). The batch didn't start: an unquoted `B0,NR` was split by cmd at the comma (`07`) |
| `20261121_111727_dfe693` | ❌ exit 1 | Builds, 9/9 tests and package ✅ again. Batch `2026-11-21_111841_final`: **B0 ✅ in both runs; NR ❌ in both runs**: every cell generated and was hashed (the hash at AI-ready matched the generated content in 16/16 cells), but **0 of 16 cells had props that block navigation**: switching an already populated ISM to navigation-relevant registers it without dirtying its area (`06` §30). Fix written: the commit calls `AddDirtyArea`; verified below |

**The batch** (pinned 0xFFFF, real time at 60 fps, RTX 5070 Laptop, 1280×720; raw files `Benchmarks/Raw/2026-11-21_111841_final_*`, summary `Benchmarks/Summaries/2026-11-21_111841_final_summary.md`):

| Metric | B0 (2 runs: median [min–max]) | NR |
|---|---|---|
| M1 time to navigable per cell, median | **20.1 ms** [19.7–20.5] | invalid (nothing was rebuilt) |
| M1 p95 | **28.5 ms** [25.9–31.2] | invalid |
| Settle (generated → ready), median | 12.9 ms [12.6–13.3] | invalid |
| `GameThreadTime` p99 | 2.7 ms [2.2–3.3] | 2.2–3.0 ms (but no navmesh work) |
| `GameThreadTime` max | 237 ms [227–248]: **includes the end-of-run pocket check** (≈ 0.2 s, inside the capture), so M3's worst frame is not measured cleanly | 32–36 ms |
| NavReady's own cost (`Exclusive/GameThread/NavReady`) | median 0.003 ms, max 0.19–0.22 ms per frame | median 0.003 ms, max 0.23–0.33 ms |
| Ready cells re-dirtied by a neighbour's edge props | 32 and 35 episodes per run | 0 (invalid) |
| Content hash | identical in every run (`0x8CEE4992`) | identical to B0 (`0x8CEE4992`): the navigation flag doesn't change the content |

### Verification of the fix (one more job, on the coordinator's request)

| Job | Result | What it showed |
|---|---|---|
| `20261121_112413_1c329d` | ⚠ exit 143, **not a test result** | Builds, 9/9 tests, package and the first two B0 runs passed; then my own shell's 175 s timeout killed the queue client, and the queue stopped the job during the first NR run. Re-run unchanged |
| `20261121_112721_9a0628` | ✅ exit 0 | Builds 0 errors / 0 warnings; **9/9 tests**; package 0 / 0; batch `2026-11-21_112845_final`: **all 5 runs pass, NR included**: in both NR runs 16/16 cells have props that block the navmesh, 16/16 reach ready, and NavReady's hash at ready matches the generated content in 16/16 cells |

**The batch** (pinned 0xFFFF, real time at 60 fps, RTX 5070 Laptop, 1280×720; raw `Benchmarks/Raw/2026-11-21_112845_final_*`, summary `Benchmarks/Summaries/2026-11-21_112845_final_summary.md`). Each value: median across the 2 runs [min–max]:

| Metric | B0 | NR |
|---|---|---|
| M1 time to navigable per cell, median | **20.4 ms** [19.1–21.8] | **36.1 ms** [34.4–37.9] |
| M1 p95 | 30.1 ms [25.7–34.5] | 41.1 ms [40.2–42.1] |
| Settle (generated → ready), median | 12.7 ms [11.4–14.0] | 28.3 ms [27.3–29.2] |
| `GameThreadTime` p99 | 2.8 ms [2.4–3.2] | **2.3 ms** [2.3–2.3] |
| `GameThreadTime` max | 243 ms (includes the end-of-run pocket check, ≈ 0.2 s, inside the capture) | 253 ms (same) |
| `Exclusive/GameThread/NavigationBuild` max | 3.9–4.7 ms | 2.6–2.9 ms |
| NavReady's own cost | median 0.0024–0.0027 ms, max 0.31–0.45 ms | median 0.0025–0.0027 ms, max 0.30–0.44 ms |
| Ready cells re-dirtied by a neighbour's edge props | 32, 35 | 38, 38 |
| Content hash (seed 1) | `0x8CEE4992` | `0x8CEE4992` |

**Reading it honestly.** NR is **slower** to navigable: about +16 ms per cell at the median. That is about one frame at 60 fps (16.7 ms), which fits NR's design **[inferred]**: B0's props dirty their tiles while PCG spawns them, but NR's commit runs in the NavReady tick after the "generated" event, the dirty areas are flushed on a later navigation tick, and in a burst the one-cell-per-frame budget queues cells. In exchange, NR's frames were cheaper: game-thread p99 2.3 ms vs 2.8 ms with non-overlapping run ranges, and a lower navigation-build peak. That is what one rebuild per cell instead of incremental rebuilds during generation would give **[inferred]**. With 2 runs per configuration this is a first reading, not a verdict.

## Success criteria: what the data shows

| # | Criterion | Status |
|---|---|---|
| SC1 | AI never paths through unready content | **not measured** (no measuring agents) |
| SC2 | Determinism | ✅ **met** for what was run: same seed → same hash in 16/16 cells across runs, GPU and no GPU, cooked and uncooked (S2), and in B0 and NR; another seed changes 16/16; NavReady's hash at ready = the generated content in 16/16 cells |
| SC3 | NR median M1 ≤ 1.10 × B0, NR p95 ≤ B0 p95 | ❌ **not met**: 36.1 vs 20.4 ms median (1.77×), 41.1 vs 30.1 ms p95. The B1 part was not measured |
| SC4 | AI activates promptly | **not measured** |
| SC5 | No worse worst frame | **not measured** cleanly: the max frame of both is the pocket check. p99 `GameThreadTime` is lower in NR (2.3 vs 2.8 ms, ranges don't overlap) |
| SC6 | NavReady median ≤ 0.05 ms, max ≤ 0.50 ms per frame | ✅ **met** in all runs: median ≤ 0.003 ms, max ≤ 0.45 ms |
| SC7 | Robust | partly: 16/16 cells reached ready in every run of both configurations; the edge-case tests were not written |

---

## Verification pass (2026-12-21)

**Scope (owner's direction):** confirm that the project works as it stands: it builds clean, the logic is correct, the tests are correct and pass. No new features, no new benchmark campaign. Nothing that was cut on 2026-11-21 was built in this pass.

### Build and tests

One queue job, `Tools\verify.bat` (build the editor target, build the game target, run every `NavReadyPCG.*` automation test):

| Job | Result | What it showed |
|---|---|---|
| `20261221_130118_c25de3` | ✅ exit 0, 92.2 s | Editor build `Result: Succeeded`, 16 actions, 39.8 s; game build `Result: Succeeded`, 29 actions, 37.5 s; **0 errors and 0 warnings** in the whole job log. Automation: `Found 9 automation tests based on 'NavReadyPCG'`, **9 of 9 `Result={Success}`** (4 `NavReadyPCG.Cell.*`, 5 `NavReadyPCG.Hash.*`), `TEST COMPLETE. EXIT CODE: 0`; 0 `Error:` and 0 `Warning:` lines in the editor's test log (`NavReadyPCG\Saved\Logs\Tests.log`) |

Toolchain as before: MSVC 14.44.35229, Windows SDK 10.0.22621.0. The only source change in this build is three comments (below), so no behaviour changed since the last benchmark batch.

**Not run in this pass:** packaging, the packaged smoke run and a benchmark batch. The last packaged runs are the ones of 2026-11-21 above (job `20261121_112721_9a0628`). No number in this file is new.

### Review by reading (plugin and game module)

Every source file was read against `02` and `05`. No defect was found that changes a result:

- The cell's transitions and the readiness rule (`NavReadyCell.cpp`) do what the four `Cell` tests assert, and the tests assert the right things: never ready in the commit frame; not ready with no navmesh, a lock, queued areas or dirty tiles; a late "generated" after a reset is ignored; episodes are counted, not frames.
- The hash tests use values away from rounding boundaries in the fields they perturb. One weak assertion, kept as it is: `NavReadyPCG.Hash.Empty` compares the empty hash with itself, which can't fail.
- The registry survives a listener that destroys a cell during a broadcast (slot emptied, compacted afterwards). This path has **no automated test**: it is covered only by reading.

**Docs that didn't match the code, corrected in this pass:**

| Where | What was wrong | Now |
|---|---|---|
| `NavReadySubsystem.h` (class comment), `NavReadySubsystem.cpp` (one comment), `NRCellActor.h` (one comment) | Still said "S3 only observes", from before the commit existed | Describe the commit as the code does it |
| `00` status line | "No gameplay code exists yet, and no results exist yet" | The real state: what is built and measured, what is not |
| `02` | Described as existing: a FIFO commit queue, a `GetContentHash()` Blueprint getter, `nr.Debug`, a warning for content spawned navigation-visible, switching a regenerated cell's components back to navigation-invisible, the CSV stat `CellsQueued`, `ANRAgent`, `UNRBaselineSubsystem` | A note at the top lists what is designed but not built; each place is marked **[not built]**; the stat names are the real ones (`CellsGenerated`, `CellsDirtyWhileReady`) |
| `05` E1, E3 | Didn't say in which order cells are committed; no entry for `verify.bat` | Registry order stated; `verify.bat` added |

### Deliberately not done (cut on 2026-11-21, still cut)

| Item | Effect on what the project can claim |
|---|---|
| S3's one-cell agreement check (`check_probe.py` on a `-NRCells=1` run) | The probe's "ready" moment has not been compared with the engine's own task count |
| S4: measuring agents, path checks, baselines B1–B3, the baseline capture | SC1 and SC4 not measured; SC3's B1 part not measured; hypotheses H1, H3 and H4 not tested |
| S5 in full: FIFO commit order, the "flag left on" warning, regeneration handling, the functional edge-case runs (cleanup mid-pipeline, cancelled generation, zero props, flag left on) | SC7 only partly shown (16/16 cells ready in every run). A forced regeneration that keeps its components is a known gap (`02` §8) |
| S6: `nr.Debug`, per-cell tile counts | No debug view; M7 and H2 not measured |
| S7: the `nr.CommitsPerFrame` sweep | The default of 1 is not backed by a sweep |
| Phase 7 edge cases, the 30-minute soak, 64 cells | No stability or scalability evidence beyond the 16-cell runs |
| Phase 8: the full matrix, a worst frame without the pocket check inside the capture | SC5 not measured cleanly; SC3 stays **not met** on the one short batch (2 runs per configuration) |
| `08` and `11` | Still stubs (`08` was written on 2026-12-23) |

The success-criteria table above is unchanged: SC2 and SC6 met on the 2026-11-21 batch; SC3 not met; SC1, SC4, SC5 not measured; SC7 partly.
---

## Stage B · Showcase media (2026-12-23; media only, no result changed)

The Showcase scene, its renders and its real-time recording ([05](05_Line_By_Line_Code_Explanation.md) Parts F and G, [08](08_Debugging_And_Profiling.md)), all made on 2026-12-23 and 24. **Nothing in this section is a result of the project:** no bench map, bench config, bench run or bench package was changed, and every number in the media is copied from batch `2026-11-21_112845_final` or from the determinism runs of S2 above. This section lists the Unreal jobs that made the media, what was checked, and what did not go as planned.

**Code changed for the media.** `ANRShowcaseDirector` (new, game module, `05` Part F); `Tools\package.bat` (the bench package now names the one map it cooks); `.gitignore` (the art, the generated Showcase content and `Build_Showcase\`); the scripts in `Tools\showcase\` with the shared `fetch_assets.py`, `annotate.py`, `fiverr_kit.py` and the fonts. The plugin `NavReady`, the bench classes, `NavReadyPCG.uproject` and `NavReadyPCG\Config\` are unchanged.

### The Unreal jobs (machine-wide queues, `tools\ue_queue.py`)

| Job | Label | Result |
|---|---|---|
| CPU `20261223_193347_4ec2ae` | First editor build of the Showcase class | **Failed** (exit 6): a const pointer passed to a non-const navigation call. Fixed |
| CPU `20261223_193934_449b90` | Art import, scene, sequences | **Failed** after 125.9 s: an editor subsystem that does not exist in a commandlet. Fixed |
| CPU `20261223_200205_ff45d0`, `204134_3c5c04` | Import, scene and sequence builds | ok, 110.3 s, 147.8 s |
| GPU `20261223_201445_fa8dc7`, `204146_cc4441`, `210729_18cd84` | 1920×1080 previews of the stills and shots | ok, 226.5 s, 673.3 s, 309.7 s |
| CPU `20261223_210842_9cc24c`, `214934_3e4d0b` | Build, scene, sequences, tests and the package `Build_Showcase` (the second one is the one recorded) | ok, 310.6 s, 611.5 s |
| CPU `20261223_211810_ab0415` | Packaged smoke of the unchanged bench `Build\` | ok, 6.5 s, exit 0 (below) |
| CPU `20261223_215958_ee3ec6` | `verify.bat` on the final code | **Not a test result:** stopped after 160 s by a time limit of the calling shell. Run again unchanged: |
| CPU `20261223_220308_2a91f8` | `verify.bat` on the final code | ok, 38.8 s: 9 of 9 tests (below) |
| GPU `20261223_211600_d234d2` … `211616_b03980` (8 jobs) | **The eight shots of the film, final** | ok, 2,576.5 s (below) |
| GPU `20261223_211608_2db81a` | **The 12 stills, final** | ok, 694.5 s (below) |
| CPU `20261223_230337_ea2b64` | Film, flash check, upload-kit video | ok, 231.7 s |
| CPU `20261223_214042_b6075b` | First five real-time probes | ok, 389.9 s: all five **missed** (`08`) |
| GPU `20261223_215152_7b18aa` | Two probes with a thinned forest, then the first pair of recordings | **Failed** at its end after 1,194.4 s: the script waited 30 s for the closed game to disappear, too short on a PC that other programs kept fully busy (now 180 s). The pair missed the smoothness rule for the same reason (`08`) |
| CPU `20261224_021128_b888f6`, `024636_d36fb9` | Video, stills and upload kit from that pair | The first stopped at the smoothness rule (exit 2); the second went on with it, to check the scripts. Replaced |
| GPU `20261224_021641_ed5603` | Probe and **the pair of recordings used**, on a quiet PC | ok, 1,468.4 s, rests and waiting for the other lane included |
| CPU `20261224_030715_e1fa5b` | `verify.bat` once more: a comment in the Showcase class had changed | ok, 98.0 s: 9 of 9 tests (below) |
| CPU `20261224_032155_6154ec` | Gameplay video, stills 13 and 14, comparison card, upload kit, checks | ok, 183.7 s |

### Render time of the film

2560×1440, 30 fps, 8 temporal samples per frame (`CFG_Final`), rendered at this size and not scaled up. A shot's time is its own editor process, start-up and warm-up included.

| Shot | Frames | Time | Per frame |
|---|---|---|---|
| S01 the trail | 180 | 287.7 s | 1.6 s |
| S02 the forest grows | 180 | 402.9 s | 2.2 s |
| S03 before: no cell reports | 210 | 289.6 s | 1.4 s |
| S04 after: every cell reports | 210 | 386.6 s | 1.8 s |
| S05 one cell | 180 | 260.3 s | 1.4 s |
| S06 from above | 180 | 312.3 s | 1.7 s |
| S07 morning light | 180 | 293.8 s | 1.6 s |
| S08 the lamps | 240 | 343.3 s | 1.4 s |
| **Total** | **1,560** | **2,576.5 s = 42.9 min** | 1.7 s |

Every shot was rendered at the final setting once.

### The 4K stills (`CFG_Still`: 3840×2160, 16 samples)

One job, 694.2 s for the 12 stills in three sequences (234.1, 217.8 and 242.3 s, start-up included). No virtual shadow map page-pool warning in this job's log. Two 1920×1080 frames of the real-time runs (13, 14) are not counted as 4K stills.

**Looked at:** every still in full and parts of them at 100 %, every annotated still, the before/after card and the four upload-kit images. Fixed after the previews, before the final render: a near-white hiker, flat bark on the tall trunks, visible rows in the ground's moss and the moment of still 08.

### The videos (ffprobe; checked by eye)

| File | Format | Length | Size | Checks |
|---|---|---|---|---|
| `NavReadyPCG_Cinematic_1440p.mp4` | 2560×1440, 30 fps, H.264 High, AAC | 62.5 s | 144.9 MB | Flash check: 0 flashes |
| `NavReadyPCG_Gameplay_1080p60.mp4` | 1920×1080, 60 fps, H.264 High, AAC | 47.0 s | 131.2 MB | Flash check: 0 seconds above the limit. **0.63 % repeated frames, never two in a row** (limit: under 2 %, no run of 3). Per run: B0 1.21 %, NavReady 0.28 % held (`08`) |
| `NavReadyPCG_Fiverr.mp4` | 1920×1080, 30 fps, H.264 High, AAC | 62.5 s | 47.5 MB | Flash check: 0 flashes; under the kit's 50 MB and 70 s |

- **Upload kit:** `fiverr_kit.py check` prints `KIT OK`; title 45 characters, description 1,025.
- **The scenery in the gameplay video is thinner** than in the film and the stills: 85 % of the trees, 70 % of the undergrowth, nothing beyond 150 m, no undergrowth shadows. The cells' own content is the same.
- **Looked at:** frames of every shot, nineteen frames across the film, twelve frames of the gameplay video, all 8 pages of the PDF, the before/after card and the cover. Fixed after that look: the card's bench lines had fallen below its edge, and the first thinned view left the hills bare.
- **Not checked by a person:** the sound. The levels were set from measured loudness; nobody listened to the mix.

### Bench tests and the bench package after the media work

- **Automation tests** (CPU `20261224_030715_e1fa5b`, after the last change to the Showcase class): "Found 9 automation tests based on 'NavReadyPCG'", 9 `Result={Success}`, `TEST COMPLETE. EXIT CODE: 0`, 0 `Error:` and 0 `Warning:` lines. Editor and game build `Result: Succeeded`.
- **Packaged smoke of the unchanged bench package** (CPU `20261223_211810_ab0415`, `Tools\smoke_packaged.bat`): exit 0, 0 `Error:` and 0 `Warning:` lines, log closed normally.
- **The bench package is untouched.** `Build\Windows` was fingerprinted (every file's path, size and modification time in one tree hash, plus the SHA-256 of its `.exe`, `.pak`, `.utoc` and `.ucas` files) before the media work, after the smoke run and at the very end: 60 files, the same hashes each time.

### What this stage does not show

- **The changed `Tools\package.bat` has not been run.** Running it would replace the measured bench package. The new flag, `-MapsToCook`, is the one `package_showcase.bat` uses, and that worked.
- **The recorded package was built before the last source change**, which only reworded a comment.
- No benchmark was run. SC1, SC4 and SC5 stay not measured, SC3 stays not met. **There are no AI agents**; the hiker walks a fixed line and is scenery.
- The times on screen in the real-time runs are those runs' own. They agree with the bench in direction only, and they are labelled illustrative.
