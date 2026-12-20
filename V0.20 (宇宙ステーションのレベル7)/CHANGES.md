# TheRottenEngine V0.20 · 宇宙ステーションのレベル7

Changes since **BlueEngine V0.15 (Erl King)** on Linux x86_64. The [guide](README.md) covers usage, limits and sample code.

## Upgrade an existing game

1. Copy `tre.cpython-311-x86_64-linux-gnu.so` for CPython 3.11 or `tre.abi3.so` for CPython 3.12–3.15 beside your game. Both target standard builds with the GIL. The two-file layout carries over from the updated V0.15 binaries.
2. Replace `import BlueEngine as be` with `import tre as be`. For new code, `import tre` exposes the same native module. The entry point is `PyInit_tre`. Changing a filename alone cannot upgrade an old binary.
3. Check the new default lighting. For the previous flat appearance, call `be.setLighting(False)` after starting the engine. To exclude a single object, pass `lit=False, castShadow=False, receiveShadow=False` to `loadModel()`.
4. Submit 3D draws before HUD elements. Call `renderScene()` before direct OpenGL pixel reads. Normal drawing still ends with `flip()`.
5. Check F11 and Alt+Enter bindings. Both now work with fixed windows. If you set a custom resolution, absolute mouse and HUD coordinates use that resolution.
6. Check assets against the [model and texture formats](README.md#load-models-and-textures). Pillow-specific formats need conversion. A bare built-in shape name selects a primitive. Use an explicit path for files with a matching name.
7. For movement along fixed world axes on rotated models, change `model.move(x=1)` to `model.move(x=1, local=False)`. Absolute `pos()` calls keep their world coordinates.

## What changed

- **Runtime and identity.** TheRottenEngine uses the `tre` module, a TRE window icon, the new default title, `tre.__version__` and updated `ver()` output. The C++17 extension handles input, timing, GPU discovery and selection, geometry and image processing. It no longer embeds the Python loader or depends on NumPy or Pillow. Python remains the game scripting interface.
- **Models and materials.** OBJ gains MTL groups, texture selection, diffuse colors, transparency and separate normal indices. Import glTF 2.0, GLB, FBX, COLLADA, 3DS, PLY and STL. Use embedded and external textures, material tints and explicit overrides where supported.
- **Images.** Native RGBA8 loading supports PNG, JPEG, BMP, TGA, WebP, DDS, KTX, KTX2 and Radiance HDR, including supported BC1–BC7 textures. HDR inputs are converted for SDR display. The model and HUD loaders share the same decoding and alpha-edge handling.
- **Pixel art.** Toggle linear or nearest-neighbor sampling for HUD images, 3D color textures and the final scaling of the internal resolution. [Compare the filters](README.md#pixel-art-and-image-filtering) with Space.
- **Shapes.** Create a cube, sphere, cylinder, cone, pyramid, capsule, torus, plane, circle or triangle without an external mesh. The aliases are `box`, `quad` and `square`. Shapes have UVs, normals and reusable geometry.
- **HUD.** Create a square, circle, ring, line, capsule or three-point polygon. Set color, line thickness, points and a normalized rotation pivot. V0.15 already allowed rotating image HUDs. The controls now extend to procedural shapes and off-center pivots.
- **Audio.** Decode WAV, AIFF, FLAC, MP3 and Ogg Vorbis. Play up to 64 simultaneous instances with separate volume and looping, per-sound or per-playback control and a master volume. Audio works without a window.
- **Display.** Switch between windowed, desktop fullscreen, borderless and exclusive modes. Select a monitor and refresh rate, change window attributes, set size constraints and restore the previous window state. The internal render resolution is independent of display size, preserves aspect ratio and follows the game across mode switches.
- **Lighting.** Rasterized sunlight, sky and ground ambient colors, specular highlights, filtered shadows, normal maps and an approximate single diffuse bounce are enabled by default. Reload `lighting.txt` at runtime. Control lighting, shadow casting and shadow reception independently per model. The HUD remains unlit.
- **Physics.** Dynamic, static and kinematic bodies support gravity, mass, friction, restitution, forces, impulses, sensors, oriented box and sphere contacts. Automatic and manual simulation use a 1/120 s step. Extreme motion can still cross thin surfaces beyond the 16-substep limit.
- **Animation.** Play imported node and skeletal clips or create keyframes in code. Switch clips with fades, pause, seek, loop, change speed or advance each instance independently. Read and edit nodes, hierarchy, vertices, UVs and triangle topology at runtime.
- **Performance.** GPU skinning with CPU fallback, shared meshes, instanced rendering, optional HUD batching, culling, deferred pose uploads and partial shadow-map updates reduce repeated work. Frame counters expose draw calls, shadow updates and pose transfer sizes.
- **Reliability.** Validated transforms, field of view, frame intervals, file paths and malformed image data. Corrected startup state, frame limiter timing, resolution changes after unloading, background clearing and accelerated collisions against thin surfaces.
- **Build and examples.** The version-specific build script and CMake targets generate two native `tre` modules. Linux CI tests both import styles, rendering, animation, physics, assets and audio with isolated interpreters and checks the stable ABI. Five example programs include an animated Scout model and a side-by-side lighting comparison.

## API additions

The V0.15 public names remain available under `tre`. The following inventory counts a name once per owner, excluding private names, overloads and version metadata. There are 50 new module functions, two new types and 51 new methods across the types.

| Owner | Area | New names |
| --- | --- | --- |
| `tre` | Image filtering | `setSmoothing()`, `smoothing()` |
| `tre` | Mouse | `setMouseGrab()`, `mouseGrab()` |
| `tre` | Window and displays | `windowMode()`, `toggleFullscreen()`, `monitorCount()`, `displayModes()`, `windowSize()`, `windowPosition()`, `windowCenter()`, `windowMonitor()`, `windowBordered()`, `windowResizable()`, `windowLimits()`, `windowAspect()`, `windowMaximize()`, `windowMinimize()`, `windowRestore()`, `windowHide()`, `windowShow()`, `windowFocus()`, `windowIcon()`, `windowAlwaysOnTop()`, `windowOpacity()` |
| `tre` | Resolution and lighting | `setResolution()`, `resolution()`, `loadLighting()`, `setLighting()` |
| `tre` | Rendering and counters | `renderScene()`, `renderStats()`, `setGpuSkinning()`, `setInstancing()`, `setHudBatching()`, `renderHuds()` |
| `tre` | Physics | `setGravity()`, `getGravity()`, `setPhysicsAuto()`, `stepPhysics()` |
| `tre` | Audio | `loadSound()`, `playSound()`, `setSoundVolume()`, `pauseSound()`, `resumeSound()`, `stopSound()`, `isSoundPlaying()`, `isSoundPaused()`, `setMasterVolume()`, `getMasterVolume()`, `stopAllSounds()` |
| `tre` | Types | `Sound`, `Playback` |
| `Model` | Orientation | `axes()` |
| `Model` | Rendering | `smooth()`, `color()`, `lighting()`, `castShadow()`, `receiveShadow()`, `renderInstances()` |
| `Model` | Physics | `addPhysics()`, `removePhysics()`, `hasPhysics()`, `velocity()`, `force()`, `applyImpulse()`, `gravity()`, `collision()`, `collidesWith()`, `isGrounded()` |
| `Model` | Animation | `animations()`, `animationLength()`, `addAnimation()`, `playAnimation()`, `currentAnimation()`, `isAnimationPlaying()`, `pauseAnimation()`, `resumeAnimation()`, `stopAnimation()`, `animationTime()`, `animationSpeed()`, `animationAuto()`, `updateAnimation()` |
| `Model` | Hierarchy | `nodes()`, `bones()`, `nodePosition()`, `nodeParent()`, `setNode()`, `resetNode()`, `setNodeParent()`, `resetHierarchy()` |
| `Model` | Geometry | `vertices()`, `triangles()`, `setVertex()`, `setVertices()`, `setMesh()`, `resetMesh()` |
| `Hud` | Images, shapes and pivots | `smooth()`, `color()`, `pivot()`, `points()`, `thickness()` |
| `Sound` | Duration and disposal | `duration()`, `unload()` |

## Existing calls with new options

| Call | Change |
| --- | --- |
| `start()` | Adds `mode`, `monitor`, `maximized`, `bordered` and `refresh`. The default window is still 1600 × 800. In exclusive mode, omitting both dimensions selects the desktop size. |
| `loadModel()` | Accepts a shape name or supported model path and adds `color`, `normalMap`, `lit`, `castShadow` and `receiveShadow`. |
| `loadHud()` and `loadModel()` | Accept `smooth=False` for pixel art or `smooth=True` for linear filtering. Omit the option to follow the global setting. |
| `loadHud()` and `Hud.render()` | Add `color`, `points`, `thickness` and `pivot`. A polygon requires three points and a line accepts two. |
| `Hud.rotation()` and `Hud.rotate()` | Accept an optional `pivot` when setting or changing the angle. |
| `flip()` | Finishes queued draws, polls input and advances physics and playing clips once per frame when automatic updates are enabled. |
| `running()` | Returns false before initialization and after stopping or quitting. |
| `Model.move()` | Uses local axes by default. Pass `local=False` for the previous world-space behavior and `perSecond=True` for units per second. |
| `mousePosXY()` | Maps the pointer to the internal HUD grid, accounting for letterboxing. |
| `ver()` | Reports the TRE name, compiler, Python, nanobind, SDL and active OpenGL information. |
