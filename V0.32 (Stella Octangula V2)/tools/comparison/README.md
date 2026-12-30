# Matched ray-query comparison: TRE and Godot

This is a practical **CPU collision-query** test, not an FPS test or overall
engine ranking. Both implementations create 1,024 axis-aligned static unit
boxes on a 32×32 grid spaced 2 units apart. Each batch casts 512 vertical rays,
half through boxes and half between them. Every batch must produce 256 nearest
hits at distance 4.5. After 3 warm-up batches, 20 measured batches report wall
time for the public query APIs, including per-query language and result
construction overhead. Godot uses its default configured 3D physics backend;
TRE uses its native solver. Other engine features and query acceleration
structures differ. Do not extrapolate these results to full-game performance.

Run the following commands from this directory with a compatible TRE module in `Compilations`. The figures below refer to their original builds.

```sh
python3 tre_raycast.py
godot --headless --audio-driver Dummy --fixed-fps 60 --path godot
```

For software/headless Linux TRE: prefix the first command with
`SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=3 SDL_AUDIODRIVER=dummy`.
Godot deliberately uses its headless dummy renderer; TRE creates a real GL
context but never draws scene geometry. Do not compare graphics performance
from these runs. Run on AC power, repeat on the same CPU and keep other loads
quiet. Both scripts print all samples, median and p95. Godot's
[PhysicsDirectSpaceState3D query API](https://docs.godotengine.org/en/stable/classes/class_physicsdirectspacestate3d.html)
and TRE's nearest raycast are the matched public interfaces.

## Baseline observed December 26, 2026

Single cloud-container run, AMD EPYC 9V45 host (number of vCPUs not confirmed),
TRE V0.30 M3 candidate with CPython 3.12.16 and Mesa llvmpipe, Godot 4.8-stable
official GDScript, configured default physics backend. Not a hardware gaming
benchmark. Both passed exact hits and distance.

| Batch of 512 raycasts | Median | P95 |
|---|---:|---:|
| TRE M3 | 14.169 ms | 15.142 ms |
| Godot 4.8 | 0.578 ms | 0.718 ms |

This exposes a real static-query bottleneck in the baseline. Engine-wide
performance cannot be inferred; full GPU rendering comparisons require a
working display and equivalent output, tested separately on real hardware.

## Unlit raster workload (experimental)

`rendering/tre_draw.py` and `rendering/godot/draw.gd` draw 1,024 small green
cubes with GPU instancing in a 640×360 unlit scene, camera FOV 60°, same
geometry/grid and deterministic camera movement. The two engines disable VSync,
and record application-level frame intervals after warm-up; neither forces a
GPU wait, so this is **not pure GPU execution time**. Both validate actual green
pixels after measurement. This tests one optimized workload only, not an
overall engine ranking.

Run on the same working desktop display and driver:

```sh
python3 rendering/tre_draw.py
godot --path rendering/godot --rendering-method gl_compatibility --audio-driver Dummy --resolution 640x360
```

TRE M3B's preliminary software/offscreen run passed 68,024 green pixels,
median 1.240 ms and p95 3.148 ms. Godot's scene construction was verified
with its headless dummy driver, but this is not rendering. This cloud host
blocked X11 Unix sockets, so no matched Godot raster timing is claimed locally.
A dedicated optional M5 candidate CI step exercises both with Xvfb and Mesa
software rendering. It verifies the official Godot archive's release SHA-256,
not a guessed build. For actual RTX performance repeat on the same machine.

## Ray query optimization retest (same container, three alternating runs)

Re-ran the exact 1,024-box/512-ray script using CI-built, checksum-verified
Linux artifacts for M3 (`62411ff4`) and M4 (`7732c1c1`) in alternating order,
then repeated Godot three times. All runs produced 256 hits and exact distances.
Median of three run medians, and median of three run p95 values:

| Batch of 512 raycasts | Median | Median p95 |
|---|---:|---:|
| TRE M3 | 13.383 ms | 15.515 ms |
| TRE M4 BVH | 4.127 ms | 4.327 ms |
| Godot 4.8 | 0.517 ms | 0.594 ms |

The public API is about 3.24× faster than the previous TRE build in this workload,
but Godot remains faster in this specific query benchmark. One M3 run experienced
a 143.683 ms p95 during concurrent container work; using repeated runs reduces
but does not eliminate scheduling noise. This is not an RTX gaming benchmark.

### Matched real software raster comparison (CI candidate M5)

The optional Linux CI step did run both actual engines with Xvfb + Mesa
llvmpipe (LLVM 20.1.2, 256 bits), 640×360, 1,024 visible instanced cubes,
unlit, VSync off. Both pixel checks passed:

| 120 measured application intervals | Green pixels | Median | P95 |
|---|---:|---:|---:|
| TRE 0.30 M5 | 68,024 | 3.284 ms | 3.417 ms |
| Godot 4.8 stable | 68,474 | 3.872 ms | 4.054 ms |

Source: [Linux CI run 52019307224](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52019307224).
TRE's measured median was approximately 15% lower in this workload. The
different runtime/event-loop timing boundaries and software driver mean this
does not establish pure GPU performance, frame pacing on an RTX, or general
superiority; the raycast benchmark above in fact favors Godot for individual
queries. Repeat on the same real hardware for any game-specific choice.

### Public batch query retest on full M5C extension

Using the actual CI-built Linux M5C extension from
[run 52021368419, commit 7fbcda77](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52021368419),
the matched 1,024 colliders / 512 rays test ran three times, alternating the
individual and batched modes. All results matched exactly (256 hits at
distance 4.5), including Model identity. Median of run medians:
individual **4.151 ms**, raycastBatch **0.132 ms** (~31.5x faster here).
Median run p95: 4.351 ms vs 0.154 ms. The raw repeated data is in
raycast-batch-m5c.json. This compares two APIs on the same engine and
world snapshot; it is not a frame-rate test or comparison to another
engine's batch API. Use the batch for repeated rays against one snapshot
when per-ray world edits are unnecessary.
