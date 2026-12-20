# TheRottenEngine V0.25 · Black Rainbows

Development changes since [V0.20](../V0.20%20(宇宙ステーションのレベル7)/README.md). See the [guide](README.md) for setup and the benchmark.

## Camera and shadows

- Keep shadow casters and receivers together when the camera changes between draws. Update the camera before drawing or call `renderScene()` to start another view in the same frame.
- Use `camera.point(distance, yaw=0, pitch=0)` or `model.point(distance, yaw=0, pitch=0)` to query a world position without moving the source. See [examples](README.md#get-a-world-point-from-a-direction).

## Performance

- Build native code for speed. Keep camera-relative coordinates in double precision and store the final GPU matrices in floats. Each queued model uses 128 fewer bytes for its model and normal matrices.
- Reuse the camera setup within an instance batch. When only positions or tints vary, compute the projected axes once and update only the translation column.
- Skip physics shape reconstruction in static worlds while preserving fractional simulation time. With one dynamic body, skip sorting when no other collider overlaps it.
- Use a high-resolution timer for explicit frame caps on supported Windows systems.
- Add reproducible CPU submission, physics and complete animated frame measurements in [tests/benchmark.py](tests/benchmark.py).

## Windows x64

- Add [Build.ps1](Build.ps1), native MSVC builds, a shared SDL2 runtime and CI jobs for both Python ABIs. The archived V0.05 folder loses the colon that prevented Git checkout on Windows.
- Read Unicode asset paths, enumerate graphics adapters through DXGI and report CPU time with native Windows thread timers. Windows controls multi-GPU selection for the WGL backend.
- Keep all V0.20 public function names and both Python import styles.

## Engine diagnostics

- Identify the invalid parameter, received type and expected shape for common model, HUD, audio, animation and startup arguments. Include failing keyframe and instance indices where available.
- Give recovery steps for missing model files, unsupported formats, missing physics bodies, unloaded models, invalid animation names and window or driver errors.
- Test exception categories, failed-call recovery and paths containing spaces, accented letters and Japanese characters in [tests/diagnostics.py](tests/diagnostics.py).
