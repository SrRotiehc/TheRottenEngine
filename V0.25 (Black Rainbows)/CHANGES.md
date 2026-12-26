# TheRottenEngine V0.25 · Black Rainbows

Changes since [V0.20](../V0.20%20%28%E5%AE%87%E5%AE%99%E3%82%B9%E3%83%86%E3%83%BC%E3%82%B7%E3%83%A7%E3%83%B3%E3%81%AE%E3%83%AC%E3%83%99%E3%83%AB7%29/README.md). See the [guide](README.md), [API reference](../API.md) and [prebuilt modules](Compilations/).

## Upgrading

Replace the extension and keep `import tre` or `import tre as be`. On Windows include `SDL2.dll`. The public API grows from 149 to 241 functions and methods. All V0.20 names remain available. Inherited methods and overloads count once.

- `windowTitle()` now reads the selected window title. The existing positional setter still works.
- `loadHud(image=...)` and `loadModel(texture=...)` accept editable text and video sources. For models, `transparent=None` selects alpha for live sources and opaque rendering for ordinary textures. An explicit boolean takes precedence.
- Install FFmpeg and ffprobe on PATH for video files or external animation soundtracks. Silent image sequences, text and ordinary sounds do not require FFmpeg.
- Call `flip()` once after drawing all views. Windows share assets and simulation, with separate cameras, render resolutions, background colors and per-frame input.

### V0.25 camera effects

- Set zoom independently of FOV. Use depth of field, Gaussian blur, color adjustments, vignetting and preset filters on each window. The HUD stays sharp by default.
- Load and reload [custom GLSL filters](README.md#write-a-custom-filter) with live parameters. See the [interactive example](../Demos/V0.25/camera_effects_demo.py).
- Read `renderStats()["cameraPasses"]` to count the extra full-screen draws. The default camera keeps the original rendering path.

### V0.25 rolling and depth precision update

- Dynamic spheres and HUD circles now roll under friction. Read or set spin with `angularVelocity()` and let a box turn under off-center impacts with `rotationLocked(False)`. Dynamic boxes keep their previous upright behavior by default.
- Camera ranges above 5000 use logarithmic depth. This separates nearby textured layers at long distances and keeps geometry just inside the far plane visible. The standard depth path and shadow maps keep their previous precision and cost.

### V0.25 mouse center update

- `setMouseLock(on, restore=None)` confines the cursor to the window center where supported; `mouseLock()` reads the lock state. On unlock, use `restore=True` to release at the saved cursor position or `restore=False` to release at the center (explicit placement requires OS support); omit the argument for the previous mode-preserving behavior. Existing free, grab and relative modes remain available. Wayland and unsupported backends use focused relative capture with centered absolute coordinates.

### V0.25 render distance update

- `setRenderDepth(depth=5000)` sets the selected camera's far clip plane without changing the near plane or shadow range. Call before rendering.

### V0.25 camera update

- Camera rotation now accepts yaw, pitch and roll with `free=True` for full cyclic rotation. Yaw and pitch follow the local camera axes, including roll and inverted orientations. The existing two-axis mode remains the default.
- Cameras can follow a model with `camera.attachTo()`, `camera.detach()` and `camera.isAttached()`. Position-only following is the default; copy and face apply orientation corrections. Camera cycles are rejected.

### V0.25 maintenance update

- Add [persistent groups](README.md#persistent-model-groups) for 3D clones and instances. Apply one motion and contact rule to a group. Each member can have its own body.
- Prefer a discrete adapter with `setGPU("discrete")` on Linux. Windows uses the graphics preference of the Python executable.
- Tune `indirect_samples` from 1 to 12 in the lighting file. Read host frame timing in `renderStats()` with `TRE_TRACE_STALLS=1`.

- [Spatial audio](README.md#spatial-audio) follows individual models or world coordinates. Each playback has independent stereo panning, distance falloff and volume. Use `model.playSound()`, `tre.playSound(..., source=...)` or `tre.setSoundSource()`. Existing music and interface sounds keep their stereo mix by default.
- `attachTo()` now defaults to `rotation="copy"` and preserves a local orientation offset. Set it with `rotation()` or `rotate()` before or after attaching. Use `rotation="keep"` for position-only following.
- [Clone a model or build a row](README.md#independent-model-copies) with independent transforms, colors, mesh edits and animation clocks. Add physics or attachments to the new objects explicitly.
- The [version-specific builders](README.md#build) check interpreter and nanobind versions, verify imports and retain checksums for both platforms. The Windows builder also detects incomplete dependency caches. Both platforms use FreeType 2.15.0.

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

- Batch compatible nearest-filtered [cutout sprites](README.md#skinning-instancing-and-hud-batching) and skip their empty blended pass. Keep fractional transparency and filtered edges on the ordered path.
- Specialize the default 3×3 shadow filter and skip indirect samples outside the bounce radius before reading their normal and color. Keep all 12 sample directions and the default lighting settings.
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

## All 92 new public entries

| Owner | Added calls |
| --- | --- |
| `Camera` (20) | [`attachTo()`](../API.md#camera-attachto) · [`blur()`](../API.md#camera-blur) · [`brightness()`](../API.md#camera-brightness) · [`contrast()`](../API.md#camera-contrast) · [`detach()`](../API.md#camera-detach) · [`exposure()`](../API.md#camera-exposure) · [`filter()`](../API.md#camera-filter) · [`filterParams()`](../API.md#camera-filterparams) · [`filterStrength()`](../API.md#camera-filterstrength) · [`focus()`](../API.md#camera-focus) · [`gamma()`](../API.md#camera-gamma) · [`includeHud()`](../API.md#camera-includehud) · [`isAttached()`](../API.md#camera-isattached) · [`loadFilter()`](../API.md#camera-loadfilter) · [`point()`](../API.md#camera-point) · [`resetEffects()`](../API.md#camera-reseteffects) · [`roll()`](../API.md#camera-roll) · [`saturation()`](../API.md#camera-saturation) · [`vignette()`](../API.md#camera-vignette) · [`zoom()`](../API.md#camera-zoom) |
| `Font` (1) | [`size()`](../API.md#font-size) |
| `Hud` (13) | [`addPhysics()`](../API.md#hud-addphysics) · [`angularVelocity()`](../API.md#hud-angularvelocity) · [`applyImpulse()`](../API.md#hud-applyimpulse) · [`collidesWith()`](../API.md#hud-collideswith) · [`collision()`](../API.md#hud-collision) · [`force()`](../API.md#hud-force) · [`gravity()`](../API.md#hud-gravity) · [`hasPhysics()`](../API.md#hud-hasphysics) · [`isGrounded()`](../API.md#hud-isgrounded) · [`removePhysics()`](../API.md#hud-removephysics) · [`renderInstances()`](../API.md#hud-renderinstances) · [`rotationLocked()`](../API.md#hud-rotationlocked) · [`velocity()`](../API.md#hud-velocity) |
| `Model` (11) | [`angularVelocity()`](../API.md#model-angularvelocity) · [`attachmentRotation()`](../API.md#model-attachmentrotation) · [`attachTo()`](../API.md#model-attachto) · [`clone()`](../API.md#model-clone) · [`detach()`](../API.md#model-detach) · [`instances()`](../API.md#model-instances) · [`isAttached()`](../API.md#model-isattached) · [`playSound()`](../API.md#model-playsound) · [`point()`](../API.md#model-point) · [`repeat()`](../API.md#model-repeat) · [`rotationLocked()`](../API.md#model-rotationlocked) |
| `ModelGroup` (11) | [`addPhysics()`](../API.md#modelgroup-addphysics) · [`collidesWith()`](../API.md#modelgroup-collideswith) · [`color()`](../API.md#modelgroup-color) · [`hits()`](../API.md#modelgroup-hits) · [`move()`](../API.md#modelgroup-move) · [`remove()`](../API.md#modelgroup-remove) · [`removePhysics()`](../API.md#modelgroup-removephysics) · [`render()`](../API.md#modelgroup-render) · [`rotate()`](../API.md#modelgroup-rotate) · [`rule()`](../API.md#modelgroup-rule) · [`unload()`](../API.md#modelgroup-unload) |
| `Text` (2) | [`font()`](../API.md#text-font) · [`text()`](../API.md#text-text) |
| `TextureSource` (2) | [`size()`](../API.md#source-size) · [`unload()`](../API.md#source-unload) |
| `tre` (19) | [`closeWindow()`](../API.md#tre-closewindow) · [`createWindow()`](../API.md#tre-createwindow) · [`currentWindow()`](../API.md#tre-currentwindow) · [`getGravity2D()`](../API.md#tre-getgravity2d) · [`loadAnimation()`](../API.md#tre-loadanimation) · [`loadFont()`](../API.md#tre-loadfont) · [`loadText()`](../API.md#tre-loadtext) · [`loadVideo()`](../API.md#tre-loadvideo) · [`mouseLock()`](../API.md#tre-mouselock) · [`setGravity2D()`](../API.md#tre-setgravity2d) · [`setMouseLock()`](../API.md#tre-setmouselock) · [`setPhysicsAuto2D()`](../API.md#tre-setphysicsauto2d) · [`setRenderDepth()`](../API.md#tre-setrenderdepth) · [`setSoundSource()`](../API.md#tre-setsoundsource) · [`stepPhysics2D()`](../API.md#tre-stepphysics2d) · [`useWindow()`](../API.md#tre-usewindow) · [`windowFocused()`](../API.md#tre-windowfocused) · [`windowOpen()`](../API.md#tre-windowopen) · [`windows()`](../API.md#tre-windows) |
| `Video` (13) | [`duration()`](../API.md#video-duration) · [`fps()`](../API.md#video-fps) · [`hasAudio()`](../API.md#video-hasaudio) · [`looping()`](../API.md#video-looping) · [`pause()`](../API.md#video-pause) · [`paused()`](../API.md#video-paused) · [`play()`](../API.md#video-play) · [`playing()`](../API.md#video-playing) · [`resume()`](../API.md#video-resume) · [`seek()`](../API.md#video-seek) · [`stop()`](../API.md#video-stop) · [`time()`](../API.md#video-time) · [`volume()`](../API.md#video-volume) |
