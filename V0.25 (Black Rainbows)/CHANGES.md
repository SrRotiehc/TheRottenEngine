# TheRottenEngine V0.25 · Black Rainbows

Development changes since [V0.20](../V0.20%20(宇宙ステーションのレベル7)/README.md). See the [guide](README.md) for setup and the benchmark.

## New features

- Draw [HUD instances](README.md#hud-instances) from one source with per-copy positions, angles, sizes, scales, pivots, colors and opacity.
- Stream [video and image animations](README.md#video-and-animated-images) with audio, alpha, looping, pause, volume and seeking. Share a source across HUDs and 3D materials.
- Simulate [HUD physics](README.md#2d-physics) in pixels with oriented boxes and circles.
- Draw independent camera views in [multiple windows](README.md#multiple-windows) with shared assets and a single simulation clock.
- Update [FreeType text](README.md#editable-text) in 2D and 3D without rebuilding the HUD or model.
- [Attach models](README.md#attach-a-model-to-an-angle) to a camera or a model with independent, copied or target-facing orientation.

## Camera and shadows

- Keep shadow casters and receivers together when the camera changes between draws. Update the camera before drawing or call `renderScene()` to start another view in the same frame.
- Use `camera.point(distance, yaw=0, pitch=0)` or `model.point(distance, yaw=0, pitch=0)` to query a world position without moving the source. See [examples](README.md#get-a-world-point-from-a-direction).

## Fixes

- Make ground queries follow attached platforms immediately and synchronize HUD collision bounds with edited text before rendering.
- Stop playback when a video seek fails. Retry decoding safely if the file becomes available again.
- Release the extra SDL window if restoring the original OpenGL context fails during creation.

## Performance

- Skip HUD transform updates in static-only worlds. Reuse the initial center during motion updates and skip trigonometry for unrotated sprites.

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

- Report the TRE call, accepted signatures and supplied types on binding failures. Exercise every public entry point with both a valid call and an invalid keyword in CI.

- Identify the invalid parameter, received type and expected shape for common model, HUD, audio, animation and startup arguments. Include failing keyframe and instance indices where available.
- Give recovery steps for missing model files, unsupported formats, missing physics bodies, unloaded models, invalid animation names and window or driver errors.
- Test exception categories, failed-call recovery and paths containing spaces, accented letters and Japanese characters in [tests/diagnostics.py](tests/diagnostics.py).
