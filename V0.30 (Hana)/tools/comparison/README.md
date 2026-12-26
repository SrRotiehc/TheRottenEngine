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

From this directory (with the compatible Hana module in Compilations):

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
