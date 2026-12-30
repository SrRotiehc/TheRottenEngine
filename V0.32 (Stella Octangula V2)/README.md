# TheRottenEngine (TRE) V0.32 · Stella Octangula V2

**Current version on `main`** · [Modules for Linux and Windows](Compilations/) · [Features](FEATURES.md) / [Recursos](docs/FEATURES.pt-BR.md) · [Changes](CHANGES.md) · [MIT License](LICENSE)

**Start here** · [Getting started](docs/GETTING_STARTED.md) · [Primeiros passos](docs/PRIMEIROS_PASSOS.pt-BR.md) · [Feature examples](#feature-examples) · [All examples](tools/examples/)

**Graphics** · [Upscaling](#upscaling-modes) · [Frame Gen](#frame-generation) · [Ray tracing](docs/REALTIME.md) · [Medições](docs/MEDICOES_STELLA.pt-BR.md)

**Em português** · [Guia](docs/GUIA.pt-BR.md) · [Scripts e Frame Gen](docs/STELLA_V2.pt-BR.md) · [Upscaling](docs/GUIA.pt-BR.md#upscaling-e-frame-gen) · [Migração da V0.31](docs/HANA_V2.pt-BR.md)

**API** · [614 functions and methods](REFERENCE.md) · [By topic](API.md) · [Base API](../API.md) · [Keyboard and input](docs/INPUT.md) · [Python types](tre.pyi)

**Development** · [Build](#build) · [Desktop builds](https://github.com/SrRotiehc/TheRottenEngine/actions/workflows/stella-v2-portable.yml?query=branch%3Amain) · [CI](../.github/workflows/stella-v2.yml) · [Version history](VERSIONS.md) · [Feedback / bugs](FEEDBACK.md)

## Desktop interaction and multiplayer

[Mouse 3D, PBR, ray tracing and multiplayer in Portuguese](docs/STELLA_3D_REDE.pt-BR.md) · [Click and drag](tools/examples/picking/main.py) · [Server](tools/examples/multiplayer/server.py) · [Game](tools/examples/multiplayer/game.py)

Use `tre.pick3D(models)` for a triangle hit or `tre.mouse3D(models, drag=True)` for press, capture, drag and release. Start `python tools/examples/multiplayer/server.py` in one terminal and `python tools/examples/multiplayer/game.py` in another. Both scripts import only TRE and the standard library. Remote play requires mutual TLS. Opt-in NAT-PMP requests a temporary mapping on a compatible local router.

## Stella gameplay

[Português · Guia e limites](docs/STELLA_GAMEPLAY.pt-BR.md) · [Multiple-script example](tools/examples/scripts/)

Use `loadScripts(folder, "player", watch=True)` to reload a trusted group during development. Keep state in `game.shared`. The optional `fixed_update(game, dt)` hook runs at 120 Hz before automatic simulation ticks. `loadPrefab("enemy.tre")` reads a root `prefab.json`. Each `spawn()` creates independent model, physics and script state. See the [reference](REFERENCE.md) for UI, navigation, animation, audio, localization, streaming, debug drawing and continuous collision detection.

## Multiple scripts

The [five-file example](tools/examples/scripts/) separates the world, player, camera and configuration from the game loop. Run `python tools/examples/scripts/main.py` with the V0.32 module on your Python path. Use WASD and space to play. F cycles through frame generation modes.

```python
from pathlib import Path
import tre as be

be.start(1280, 720, "Ball")
try:
    be.setFPS(60)
    game = be.loadScripts(Path(__file__).parent, "world", "actors.player", "follow")
    while be.running() and not be.keyPressed("escape"):
        be.flip()
finally:
    be.quit()
```

Each module can define `start(game)`, `update(game, dt)`, `on_event(game, name, data)`, `render(game)` and `stop(game)`. At least one hook is required. The first four phases run inside the main loop's `flip()` before presentation, in registration order within each phase. Pausing suspends updates while rendering continues. Only real frames dispatch scripts. Leave the window lifecycle and `flip()` in the main script.

Each group has a private package for relative imports, plus a `game.shared` dictionary. Pass `shared=my_dict` to use an existing dictionary. Use `game.get("actors.player")` to access a registered module. `game.enable("follow", False)` suspends a script. `game.add("hud")` imports immediately and starts it at the next real flip. `game.remove("hud")` stops its callbacks immediately. Imports stay cached until `game.close()`. Closing stops started modules in reverse order. Scene changes close scene groups. Use `persistent=True` to keep a group until shutdown.

Call `game.emit("pickup", 10)` from one script to notify active listeners in the same group. The optional payload defaults to `None` and is passed by reference. Events are delivered in order after all updates and before rendering, even during pause. Events queued by a handler or renderer wait until the next real flip. Disabled modules miss deliveries. Closing a group discards its queue. See the [camera listener](tools/examples/scripts/follow.py).

Pass a directory or an open `Project` to `loadScripts`. Keep the project open while the group is active. Only load trusted code. See [script packaging](tools/PACKAGING.md) for `--scripts` and [the API](API.md#multiple-scripts) for individual operations.

## Frame generation

```python
# Configure once after start(), before drawing.
be.setFPS(60)
be.setFrameInterpolation(True, mode="flow", multiplier=2)
```

The multiplier counts the real frame. Use 2, 3 or 4 for one, two or three intermediate images. With a positive FPS cap, the active window spaces swaps through each real frame period and drops late intermediate slots. Secondary windows add no pacing waits. `setFPS(0)` removes the limiter. `setFPS()` relies on driver vsync, which can limit the simulation when several swaps block. Interpolation needs both endpoints and can add input latency.

- `blend` is the compatible default. `guarded` rejects some large color differences.
- `flow` estimates bidirectional motion per six-pixel block. Start here for independently moving objects.
- `pyramid` searches at strides of four, two and one source pixel. It refines both directions, checks endpoint agreement and looks for motion across empty gaps. This costs extra GPU time. Repeated textures and occlusions can still cause errors. Use `cut=True` for teleports.
- `cascade` builds on `pyramid`. A fourth pass collects two candidate trajectories per 6 × 6 tile from 16 neighboring tiles, including diagonals. It scores proximity and round-trip agreement once per real pair. Each intermediate image verifies motion and colors at both endpoints for its own time fraction. This can reduce per-pixel searches on static backgrounds. Competing paths or tight GPU budgets may favor other modes.
- `hybrid` is experimental on desktop. It combines rigid motion and log depth with a fallback flow pass. It composites the HUD separately and can shed the optical pass under sustained pressure. Check `motionObjects`, `frameGenGpuMs`, `frameGenQuality` and `skippedFrames`. Use `setPostEffects` to opt into temporal AA, HDR tone mapping, SSAO and SSR. Test each cost separately. The image-only API `interpolateFrames` has no geometry and retains the previous five modes.
- All generated images share the motion field of the last two real frames. Temporal upscaling reuses that field. The renderer alternates scene buffers to avoid copying each full frame into history. This retains a second depth attachment.

Read `be.renderStats()` after `flip()`. `realFPS` and `presentFPS` measure completed SDL swaps for real frames and all frames, respectively. The rates update at least 250 ms apart. `presentIntervalsMs` contains the last frame's swap intervals. These values cannot tell which frames the display actually showed. `frameGenMs` measures CPU submission work, `framePacingMs` measures intentional interpolation waits, and `skippedFrames` counts late slots. The profiler also reports `scriptMs`. Run `python tools/benchmark_framegen.py --size 1280 720 --fps 60 --multiplier 2` to compare all modes on your hardware. Use `--modes flow pyramid cascade` to narrow the comparison, `--scale 0.75` for reduced internal resolution and `--fps 0` for a separate uncapped run. The report includes `realVsOff` and `presentVsOff` ratios against the same scene without generation.

## Feature examples

Playable game demos will be added in a future update. See the [launch commands for Linux and Windows](../README.md#feature-examples). The links below open feature-specific examples.

| Feature example | What to try |
| --- | --- |
| [Multiple scripts](tools/examples/scripts/) | Move with WASD and jump with Space. Follow the imports from `main.py` to the player, world, camera and configuration. |
| [3D picking](tools/examples/picking/main.py) | Click and drag a model. Press R to toggle ray tracing. |
| [Server](tools/examples/multiplayer/server.py) and [game](tools/examples/multiplayer/game.py) | Run `server.py` first, then launch `game.py` in a second terminal on the same computer. |
| [Rolling ball](tools/examples/bola.py) | Press U for temporal upscaling, F for Frame Gen and R for ray tracing. |
| [Mesh collision](tools/examples/plataforma.py) | Press M to compare mesh and box collision. |
| [Layered tilemap](tools/examples/arena.py) | Explore atlas rendering and solid tile queries. |

## Camera markers and aiming

During camera shake, `be.camera.worldToScreen(point)` includes the same offset as the rendered view. This keeps HUD markers over their targets. For aiming from the controller pose use `be.camera.screenToWorld(pixel, depth, shake=False)`. Use the same flag on both conversions for a round trip.

A model attached with `rotation="copy"` or `rotation="face"` stores `lookAt(target)` as a one-time adjustment in the inherited frame. It follows subsequent rotations of that frame. Call `lookAt` again to track a moving target.

## Input and timing

Read [the input guide](docs/INPUT.md) for the keyboard catalog, alternative bindings, controller dead zones, mouse capture, touch coordinates and sensors. Use [the frame guide](API.md#frame-and-coordinate-guide) to choose simulation time, raw time or per-event deltas. See [all 614 public calls](REFERENCE.md) for parameter defaults and return types.

### Gradual addition

Create a reader once before the loop. For example, `gain = be.gradualAdd(255, 85)` goes from 0 to 255 in three simulation seconds. Use `round(gain())` to read an integer channel for a color. For an existing score, use `score += gain(increment=True)` each frame. Two incremental reads at the same game time only add the change once. The reader follows `be.pause()` and `be.timeScale()`. Create another reader to start again.

## Using TRE

Use a persistent batch for objects with fixed transforms, such as grass. Create the batch once after loading assets. A call to `update` uploads the changed cell on the next draw. Cross-cell moves also invalidate the previous cell. Smaller cells reduce offscreen work at the cost of more draw calls. Check `staticUploads`, `visibleModels` and `drawCalls` on the target machine.

```python
import tre as be

be.start(960, 540, "Stella Octangula V2")
leaf = be.loadModel("cube", scale=(.08, .6, .08), color=(58, 145, 85))
leaf.renderDistance(40)
leaf.shadowDistance(16)
positions = [(x * .5, -.5, -z) for x in range(-18, 19) for z in range(2, 42)]
plants = leaf.staticInstances(positions, cellSize=8)
while be.running() and not be.keyDown("escape"):
    plants.render()
    be.flip()
be.quit()
```

Use `model.group()` for moving copies. Call `reserve` once, configure group physics and rules, then `spawn` each member. Collision queries include sensors. A capsule controller expects Y up and world-space walk directions. Send `walk(0,0)` when movement keys are released. Rotate input into world coordinates using the camera axes. Use a scene factory when restarting a round.

Use explicit layers for the whole pass. Submit `background` for stars, `world` for models, `hud` for the cockpit and `overlay` for the pointer. Background and world receive camera effects together. `camera.includeHud(True)` adds the HUD to that pass. Overlay stays sharp. `renderScene()`, changing windows or changing lighting can end a batch, so update camera and light settings first.

For many independent files, submit several `loadAsync` tasks before calling `result()`. Up to four CPU workers decode files. The creating thread finalizes graphics in the order in which the game requests results. The per-type caches retain up to 1,024 entries and default to 64 MiB of estimated payload. They evict the least recently used entries individually. Imported mesh dependencies may need `clearCache()` after edits. Large resources that exceed a budget can require another read during finalization.

```python
stars = be.createParticles("square", 312, mode="2D", size=(5,5))
stars.wrap(True)
stars.velocity(10,5)
stars.angularVelocity(20)
# Inside the loop, before flip()
stars.render()
```

For a reproducible CPU comparison run `python tests/hana_benchmark.py` inside the version directory. It measures updates and submission for 1,080 transforms and 312 stars, excluding presentation and deferred work in `flip()`. The frame columns include presentation and a GPU completion wait to account for deferred work. Only the benchmark forces this wait. On an idle or newly opened view, the asynchronous GPU result can lag behind the submitted frame.

## Optimizing a scene

After `start()`, set budgets to match the working set of your game. The example below allows 256 MiB for decoded images and 512 MiB for shared texture uploads. Preload frequently used images with `loadTexture()` and pass the handle to `model.texture()` to avoid file checks. `AppStorage.copy` now streams in chunks of at most 256 KiB, and reads allocate according to the opened file size.

```python
be.setTextureCache(256, gpuMB=512)
be.setMeshCache(128, gpuMB=64)
be.setLightLimit(16)
be.setLightCulling(True)
be.setUpscaling("adaptive", sharpness=0)
be.setDynamicResolution(True, targetFPS=144, minScale=.65)
```

Light selection considers the visible volume, intensity, range and distance. Each screen tile skips lights whose projected bounds miss it. Setting sharpness to zero skips extra neighborhood taps. Dynamic resolution changes the coordinate space of the HUD. Read `be.resolution()` when laying out your UI. A manual `be.setResolution(...)` takes priority over compatibility presets and disables automatic scaling for the current window until you re-enable it. FPS targets guide the internal resolution and cannot guarantee a specific frame rate.

By default, `be.setFrameInterpolation(True)` enables an additional presentation between frames. It uses global motion or a crossfade. Independently moving objects can leave trails. A synchronized swap can reduce simulation throughput. Use `be.setFrameInterpolation(True, cut=True)` at a camera cut. Disable it to minimize input latency. The manual `interpolateFrames` function still works independently.

<a name="hana-v2-display-modes"></a>

### Upscaling modes

**Upscaling and frame generation (Frame Gen).** Upscaling reconstructs a smaller internal image at the drawable resolution. [Frame generation](#frame-generation) can add one to three intermediate presentations between real frames. Neither requires an AI model or vendor SDK. The increased presentation count is not a higher physics or input-update rate.

Use `be.setUpscaling("fast")` for a four-sample spatial pass or `be.setUpscaling("nearest")` for pixel art. Try `be.setFrameInterpolation(True, mode="guarded")` to reject large color changes. Supply `cut=True` once on a teleport. Both legacy interpolation modes use a single displacement for the whole frame, including its HUD. Measure real frame time alongside presentation count with [benchmark_display.py](tools/benchmark_display.py).

For automatic local motion, set the internal resolution below the drawable size and enable one or both options before drawing.

```python
be.setResolution(1280, 720)  # 1920 x 1080 drawable
be.setUpscaling("temporal", sharpness=.25, history=.625)
be.setFrameInterpolation(True, mode="flow")
```

The two modes share a forward/backward block matcher on the GPU. Temporal upscaling reprojects the last reconstructed image, checks it against both real frames and bounds it to the current neighborhood. The first frame uses adaptive reconstruction. Each window keeps its own history. A change of resolution or a large camera jump resets it. Use `be.setUpscaling("temporal", cut=True)` on a scene change, or `be.setFrameInterpolation(True, mode="flow", cut=True)` if only interpolating. With the default 2× multiplier, flow makes one intermediate presentation without another physics tick. Repeated patterns, rapid motion, uncovered surfaces and moving UI can still cause artifacts.

Run `python tools/examples/bola.py` and toggle U for temporal scaling, F for flow and R for global rays. Run `python tools/benchmark_display.py --temporal` to measure both modes on the current hardware. Check `motionPasses`, `temporalFrames` and `interpolatedFrames` in `renderStats()` after the flip.

### Global ray tracing

Stella traces animated poses and adds submaterial textures, normal maps, emission, custom highlights and GGX with ORM in `mode="hybrid"` on desktop OpenGL. See [supported material combinations](docs/REALTIME.md#global-ray-tracing).

Call `be.setRayTracing(True)` before drawing. Continue using `model.render()` for each visible game object and `be.flip()` once at the end of the frame. Obtain the actual backend, resolution, cache hits and fallback reason with `be.rayTracingInfo()`. The [global RT guide](docs/REALTIME.md#global-ray-tracing) covers compatible materials, live lighting, optional resolution overrides and a moving ball example. Use `be.setRayTracing(False)` to restore raster.

### Reuse static ray geometry

```python
be.setRayTracingThreads(8)
cube = be.loadModel("cube", pos=(0, 0, -3))
scene = be.createRayScene([cube])
# CPU pixels for export
width, height, pixels = scene.render(256, 144)
# In the game loop, after moving the camera
scene.renderTexture(present=True)
# Draw any HUD elements here
be.flip()
```

By default the ray grid follows the active view, including fullscreen. Use `scene.renderTexture(width=1280, present=True)` for fewer rays on a larger display. The image still fills the view. Omit `present=True` to get a texture without drawing, for example `preview = be.loadHud(scene.renderTexture(192, 108), pos=(8, 8))`. See [resolution and presentation](docs/REALTIME.md#resolution-and-presentation).

A reusable scene stores static geometry. The [sun and local lamps](docs/REALTIME.md#shared-lighting) follow the live scene in CPU, OpenGL and Vulkan renders. Omit `lightDirection` to switch between raster and ray views without changing the sun. Recreate it to include moved or edited models. Keep textures alive as long as needed. A reusable pool only overwrites idle outputs. See [limits and performance counters](API.md#performance-controls) and [multiplayer performance](tools/networking/README.md#lowering-simulation-and-transport-costs).

## Run a game

Use standard 64-bit CPython with the GIL and an OpenGL 3.3 core driver. Copy the matching files from [Compilations](Compilations/) beside your game script. Check them against [SHA256SUMS](Compilations/SHA256SUMS). Keep their filenames.

For **Windows ARM64 and Linux AArch64** select `Compilations/arm64` as a complete set. Avoid mixing it with the x64 files below. See [compatibility profiles, native dependencies and deployment](tools/COMPATIBILITY.md).

| CPython | Windows x64 | Linux x86_64 |
| --- | --- | --- |
| 3.11 | `tre.cp311-win_amd64.pyd` and `SDL2.dll` | `tre.cpython-311-x86_64-linux-gnu.so` |
| 3.12 through 3.15 | `tre.pyd` and `SDL2.dll` | `tre.abi3.so` |

Windows requires the Microsoft Visual C++ runtime matching the target architecture. Linux requires SDL2 2.0.16 or newer, zlib, the system OpenGL library (`libGL.so.1`) and compatible glibc and C++ runtimes. Explicit offscreen driver selection requires SDL 2.24+. The packaged modules need no Python packages at runtime. Video playback uses FFmpeg and FFprobe on PATH. [Media](#video-and-animated-images) · [Text](#editable-text) · [2D physics](#2d-physics) · [Windows](#multiple-windows) · [Attachments](#attach-a-model-to-an-angle). Both `import tre` and `import tre as be` access the same engine. The software OpenGL driver used for CI stays on the test machine; Mesa itself is not bundled. See [Choosing the GPU](#choosing-the-gpu-and-measuring-frame-time).

```python
import tre as be

be.start(960, 540)
cube = be.loadModel("cube", rotation=(20, 0, 0))

while be.running() and not be.keyPressed("escape"):
    cube.rotate(y=60 * be.deltaTime())
    cube.render()
    be.flip()

be.quit()
```

Run [model_lighting_demo.py](../Demos/V0.25/model_lighting_demo.py). L, C and R toggle lighting, shadow casting and shadow reception on the right robot only.

## Video and animated images

Use a single source as a HUD image, a plane texture or a texture on an existing mesh with UV coordinates. The source owns its playback clock. Showing it in two windows or on multiple surfaces plays the soundtrack once. Call `flip()` once per game frame.

```python
import tre as be

be.start(960, 540)
clip = be.loadVideo("intro.mov")
screen = be.loadModel(texture=clip, scale=3, lit=False)
preview = be.loadHud(clip, pos=(12, 12), size=(192, 108))
clip.play(loop=True, volume=0.6)

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("space"):
        if clip.playing():
            clip.pause()
        else:
            clip.resume()
    screen.render()
    preview.render()
    be.flip()

be.quit()
```

- `loadVideo(path, alpha=True, audio=True, sound="")` reads a local file. Use `sound` for an external soundtrack. The same file controls are available through `loadAnimation("walk.gif", sound="steps.wav")`. Put `ffmpeg` and `ffprobe` on PATH for this feature. The installed codecs determine support for MP4, MOV, WebM, GIF and APNG. Use a format that actually stores alpha, such as MOV with QTRLE or WebM with VP9 alpha and a libvpx decoder. Set `alpha=False` to force opaque pixels. Use `audio=False` to skip the audio device. A file without a soundtrack works as well.
- `loadAnimation(["idle0.png", "idle1.png"], fps=12, sound="", alpha=True)` loads equal-sized frames. An optional soundtrack path uses FFmpeg. Silent image sequences use TRE alone. The decoded sequence limit is 256 MiB. Use a video file for longer clips.
- `play(loop=False, volume=None)` starts at the current seek position or restarts active or finished playback. `pause()`, `resume()`, `stop()` and `seek(seconds)` control playback. Stop returns to the first frame. `volume()` reads the gain and `volume(0.5)` sets it in the range 0 to 1. Master volume also controls video sound.
- Query `time()`, `duration()`, `fps()`, `size()`, `hasAudio()`, `playing()`, `paused()` and `looping()`. Use `unload()` to release the decoder. Stop drawing the source before unloading it.
- File playback uses bounded frame queues and one second of stereo PCM per audio stream. Audio playback drives the clock when enabled. The engine samples variable-rate video at the average frame rate and animated GIF/APNG at 50 Hz. Loading, seeking and changing the loop setting can start decoder processes and wait for the first frame. Do those operations on transitions, outside the normal drawing loop. Use local assets you trust.

## Extruded 3D text

Create an ordinary 3D model from the outline of a scalable font, with real geometry on its front, back and sides. It can rotate, scale, cast shadows, use materials, be cloned, and receive physics like other models. Glyph holes and multiline text are supported. The font em maps to one world unit before model scaling; the visible geometry is centered on its origin.

```python
font = be.loadFont("game.ttf", 48)
title = be.loadText3D("Stella", font, pos=(0, 0, -4), depth=.15,
                      scale=2, color=(220, 180, 255))
# In the main loop:
title.rotate(y=30 * be.deltaTime())
title.render()
```

Load 3D text once rather than recreating its geometry every frame. For frequently changing text (scores, HUD and labels), keep using the editable texture source below. Use a scalable outline TTF/OTF. Complex shaping and bidirectional layout are not provided by this loader.

## Save local game progress

Use ordinary JSON values to store state, and keep game saves in a user-writable directory. UTF-8 TXT is also supported. The engine saves to a temporary file and replaces the destination only after a successful write, preserving a previous valid save if encoding or writing fails. Create the parent directory yourself.

```python
be.saveGame("save.json", {"level": 2, "score": 120, "name": "Player"})
state = be.loadGame("save.json")
be.saveGame("notes.txt", "Hello!")
```

No window or external Python package is needed. JSON saves reject non-finite numbers and duplicate names, including nested keys that become identical during encoding. For example, `1` and `"1"` cannot coexist in one object. The previous file stays intact on validation failure. Do not use save files as executable code.

## Game controllers and touch

After startup, read `be.controllers()`. Use the returned instance IDs rather than indexes: hot-plugged devices can change their IDs. The axis is normalized; apply your own deadzone. Buttons have held and per-frame pressed state.

```python
pads = be.controllers()
if pads:
    pad, name = pads[0]
    x = be.controllerAxis(pad, "leftx")
    if abs(x) < .15: x = 0
    if be.controllerPressed(pad, "a"):
        be.controllerRumble(pad, .3, .6, 150)

for touch_id, finger_id, x, y, pressure in be.touchPoints():
    # normalized window coordinates, e.g. x/y in [0, 1]
    pass
```

Rumble reports success/support as a Boolean; device capabilities vary. Multiple touch points are reported per window. Handle gesture interpretation in application logic; these APIs do not constitute Android export support. Automated tests use virtual SDL controllers and synthetic touch events, not physical motors or a phone.

### Gestures and sensors

Use `touchGestures()` after `flip()` for stable two-finger pinch/pan/clockwise rotation. Only a continuous pair emits deltas; changing fingers resets the baseline. Standalone and controller accelerometers/gyroscopes are optional. Enumerate availability, enable explicitly, and disable after use.

```python
for touch_id,cx,cy,dx,dy,pinch,angle in be.touchGestures():
    print(pinch, angle)
for sid, kind, name in be.deviceSensors():
    if kind == "accelerometer":
        be.setSensor(sid, True)
        print(be.sensorData(sid))
        be.setSensor(sid, False)
```

No sensor hardware is required for engine startup. Tests cover virtual/synthetic input and availability errors; actual device sensor units and physical rumble need hardware verification.

## Wind and air resistance

Wind is independent in world units/s (3D) and pixels/s (2D). Drag is optional on dynamic bodies and particles; zero is the historical behavior. A positive drag coefficient in inverse seconds accelerates toward the wind velocity, with stable analytical integration. This is a useful gameplay approximation, not computational fluid dynamics.

```python
be.setWind((5,0,0))
ball.addPhysics("dynamic","sphere")
ball.airDrag(.8)
be.setWind2D((70,0))
sprite.addPhysics("dynamic","circle")
sprite.airDrag(.4)
```

Particles also accept airDrag; reset wind explicitly with zero vector or quit.

## Math, random streams and local diagnostics

```python
rng = be.createRandom(42)
pos = (rng.uniform(-5,5), rng.uniform(-5,5))
state = rng.state()  # JSON-safe token
be.saveGame("rng.json", {"rng": state})
rng.restore(be.loadGame("rng.json")["rng"])
direction = be.vectorNormalize((3,4,0))
height = be.noise2D(pos[0],pos[1],seed=42)
```

Independent streams are deterministic and can be saved/restored; not suitable for cryptography. Use vectorDot, vectorCross, vectorLength, vectorDistance, clamp, smoothstep and remap for game math.

Create a diagnostic without uploading any data:

```python
report = be.bugReport("report.json", description="Steps to reproduce")
```

The report includes engine/Python/platform version, renderer and frame stats if active; no environment variables, host name or automatic absolute paths. Raw error text is excluded unless you explicitly request it. Review before sharing.

## Geometry replacement and 2D raycasts

Preload the new static source, then replace a mesh without rebuilding the receiving object's transform or body:

```python
shape = be.loadModel("cube")
sphere = be.loadSphere(radius=.7)
shape.replaceMesh(sphere)
```

The default retains a compatible receiver material. Pass keepMaterial=False to adopt the source material ranges. Existing explicit collision dimensions remain fixed, automatic bounds update, and shared source/clone handles stay independent. Animated/skinned sources or receivers can be rejected; use supported static assets.

For top-down/HUD physics:

```python
hit = be.raycast2D((20,100), (1,0), 500)
if hit is not None:
    hud, distance, point = hit
```

Only physics colliders participate; circle and oriented-box tests use actual shapes, sensors participate in queries, and layer-mask filtering is supported. A ray starting inside returns distance zero.

## Offscreen views and HUD on 3D surfaces

A render target owns its own camera pose and effect state. Draw into it via a synchronous callback, then reuse the completed image as any other live texture. Capture does not display another window or advance simulation; use at most the captures your frame budget permits.

```python
mirror_view = be.createRenderTarget(320,180)
monitor = be.loadModel(texture=mirror_view, lit=False)
def draw_remote_view():
    be.camera.pos(5,2,8)
    scene_model.render()
    hud_label.render()

# In the main loop, before rendering a monitor surface:
mirror_view.capture(draw_remote_view, background=(20,25,40))
monitor.render()
```

Keep the monitor model and target alive, load models/HUD once, and invoke capture between drawing operations. The same image is usable in a HUD or a 3D surface; capture temporarily switches be.camera and restores the selected window after success/errors. Self-sampling sees the previous completed frame. Resize outside capture. Nested capture, window selection and flip inside capture are not allowed. This is an offscreen view foundation, not video recording.

## Image creation and screenshots

Capture your application's current TRE frame, not the desktop. Draw first, call captureFrame/screenshot before flip. Frames captured immediately after flip with no new drawings produce a cleared background. The result uses internal render resolution; PNG screenshots have opaque alpha after composition.

```python
be.screenshot("frame.png")
width,height,rgba = be.captureFrame()
be.saveImage("frame.jpg",width,height,rgba,quality=90)
# Create a small runtime texture from caller-supplied RGBA bytes:
image = be.createImage(1,1,bytes((255,128,64,255)))
```

Raw PNG preserves alpha. JPEG is RGB only. Capturing synchronizes/reads pixels, so avoid it every frame unless needed.

## Extract and export meshes

Select existing triangle indices (zero-based) rather than arbitrary plane cutting. The result is a separate ordinary static model with independent geometry; no automatic physics, attachment, LOD or animation inheritance. Export a static local OBJ mesh; imported materials, texture files and world transforms are not exported.

```python
piece = model.extractTriangles([0,1])
piece.pos(2,0,-4)
piece.exportOBJ("piece.obj")
```

## Offline audio/video editing

Install FFmpeg and FFprobe separately. The editor accepts explicit local media files and writes a new output; source remains unchanged, existing destination needs overwrite=True. Format/codec support depends on the installed FFmpeg. Pitch is limited to .5–2 with approximate tempo preservation; crop and size use pixels. No live capture or network media.

```python
be.exportMedia("source.wav", "clip.mp3", start=1, end=4, pitch=1.1, volume=.8)
be.exportMedia("source.mp4", "clip.mp4", start=2, end=8, size=(640,360))
```

## Package desktop games locally

Use the [desktop packaging guide](tools/PACKAGING.md). The Linux .run requires a compatible local 64-bit CPython/SDL/OpenGL runtime and launches only the explicitly selected game/asset files. The Windows staging archive uses a caller-supplied trusted embeddable Python runtime. The Windows package can include a native Game.exe launcher; Android APK/XAPK and browser exporting have separate local toolchains and platform-specific constraints.

## Editable text

Load a scalable TTF or OTF file once. A text source has a transparent background. Its color comes from each HUD or model. FreeType is linked into the extension. No font package is needed.

```python
import tre as be

be.start(960, 540)
font = be.loadFont("game.ttf", 32)
score = be.loadText("Pontos 0", font)
counter = be.loadHud(score, pos=(12, 12))
sign = be.loadModel(texture=score, lit=False, scale=1.5)
points = 0

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("space"):
        points += 1
        score.text(f"Pontos {points}")
    sign.render()
    counter.render()
    be.flip()

be.quit()
```

`font.size()` returns the pixel height requested at load. `score.text()` and `score.font()` read the current values. Set a new font with `score.font(otherFont)`. `score.size()` reports the rasterized pixel dimensions. The engine caches glyphs and skips unchanged strings. UTF-8, line breaks, kerning and accents use the selected font. Complex script shaping and automatic fallback fonts are outside this renderer. A HUD follows the natural size until you set an explicit size. An implicit image plane follows the aspect ratio. A named primitive such as `"plane"` keeps its mesh.

## HUD instances

Load one shape, sprite, text source or video HUD and draw many copies with one call.

```python
import tre as be

be.start(960, 540)
bar = be.loadHud("square", size=(100, 18))

while be.running() and not be.keyPressed("escape"):
    bar.renderInstances(
        [(100, 160), (320, 160), (540, 160)],
        rotations=[0, 45, 90],
        colors=[(255, 90, 40), (80, 190, 255), (120, 240, 140)],
        opacities=[1, 0.8, 0.6],
    )
    be.flip()

be.quit()
```

Use `hud.renderInstances(positions, rotations=None, sizes=None, colors=None, opacities=None, *, scales=None, pivots=None)`. Every supplied list must have one entry per position. Omitted values come from the source HUD. Positions are top-left pixel pairs, rotations are individual angles from 0 to 360 degrees, colors are RGB triples and opacities range from 0 to 1. Use `sizes=[(width, height), ...]` for pixels or `scales=[(sx, sy), ...]` for positive multipliers of the original size. Pivots are normalized pairs.

Visible copies are drawn in order in groups of up to 4096, even with automatic HUD batching off. Copies share a texture and playback clock. Drawing them leaves the HUD transform and physics unchanged. Load separate HUDs when each needs its own body. Use `renderHuds(items)` for a list of distinct HUDs.

## 2D physics

HUDs, including sprites and text, have a separate world. Coordinates are pixels, positive Y points down and gravity starts at `(0, 980)` pixels per second squared. Use the same logical resolution for objects that interact.

```python
import tre as be

be.start(960, 540)
floor = be.loadHud("square", pos=(0, 480), size=(960, 60))
ball = be.loadHud("circle", pos=(180, 20), size=(48, 48))
floor.addPhysics("static")
ball.addPhysics(restitution=0.25)

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("space") and ball.isGrounded():
        ball.applyImpulse((0, -500))
    floor.render()
    ball.render()
    be.flip()

be.quit()
```

- `hud.addPhysics(body="dynamic", collider="auto", mass=1, gravity=True, friction=0.5, restitution=0, sensor=False, size=None, offset=None)` accepts dynamic, static and kinematic bodies. Auto uses a circle for circles and rings, and an oriented bounding box for every other HUD. Use `"circle"` or `"box"` explicitly to override this. Circle diameter is the larger dimension. Offset is relative to the rotated center. Sensors report contacts without pushing bodies apart.
- `velocity()`, `velocity(x, y)`, `force((x, y))`, `applyImpulse((x, y))`, `gravity(on)`, `collision(on)`, `collidesWith(other)`, `isGrounded()`, `hasPhysics()` and `removePhysics()` follow the 3D API. Vector queries return pairs. The solver follows the HUD angle and pivot. Use `hud.angularVelocity(90)` for a counterclockwise quarter turn per second and `hud.rotationLocked(True)` to stop rotation.
- `setGravity2D((x, y))`, `getGravity2D()`, `setPhysicsAuto2D(on)` and `stepPhysics2D(dt)` control only the HUD world. The same fixed step and manual-step rules apply as in 3D.

## Multiple windows

```python
import tre as be

be.start(960, 540, "Game")
game = be.currentWindow()
side = be.createWindow(480, 270, "Side view", resizable=True)
cube = be.loadModel("cube")

while be.running():
    for window in be.windows():
        be.useWindow(window)
        if window == side:
            be.camera.pos(5, 0, 0)
            be.camera.yaw(270)
        cube.render()
    be.flip()

be.quit()
```

- `createWindow(width=960, height=540, title="TheRottenEngine", resizable=False, monitor=0, bordered=True)` returns an ID and leaves the original selected. `windows()` lists open IDs in creation order. Use `currentWindow()`, `windowOpen(id)`, `useWindow(id)` and `closeWindow(id)`. A closed ID is invalid. Closing the last window ends the loop.
- Camera, background color, window settings, logical resolution and per-frame key and mouse events follow the selected window. `windowFocused()` reports keyboard focus. `windowTitle()` reads the title. Select a window before calling the existing window controls. Relative mouse mode is global to SDL.
- Geometry, textures, lighting settings, audio and simulation are shared. The GPU driver must allow one OpenGL context on both windows. Switching views finishes pending draws. A single `flip()` presents all drawn windows plus the selected one, polls events and advances the shared simulation once. Draw each view in one pass to minimize context switches.

## Attach a model to an angle

```python
pointer = be.loadModel("pointer.glb", rotation=(0, 180, 0))
pointer.attachTo(be.camera, 1, yaw=40, pitch=0)
```

`attachTo(target, distance=0, yaw=0, pitch=0, rotation="copy")` follows `target.point(distance, yaw, pitch)`. The yaw and pitch place the object. In this example 40° places it to one side. The 180° local turn reverses a mesh whose front points along +Z so it follows the camera's forward direction. Use the angle that matches your asset.

Set the correction at load time or call `pointer.rotation(0, 180, 0)` after attaching. Use `pointer.rotate(y=5)` to add five degrees. In `"copy"` and `"face"` modes these edits change the local correction. The engine applies it after orienting the attachment, including when the target pitches or rolls. Calling `pointer.rotation()` reads the resulting world angles. `pointer.axes()` returns the three world-space axis vectors.

| Rotation | Behavior |
| --- | --- |
| `"copy"` (default) | Follow the camera or parent model, including roll, and apply the local correction. |
| `"face"` | Aim +Z at the target before applying the correction. At zero distance keep the last facing frame. |
| `"keep"` | Follow position only. Use this for the previous default behavior. Edits set the world rotation. |

Change the mode with `pointer.attachmentRotation("face")` or call `attachTo()` again to change offsets. Use `isAttached()` to query a link. `detach()` preserves the last world pose. Keep the parent in a variable. Links are weak and stop following an unloaded or released model. A linked object can use a static or kinematic body. Detach it before adding dynamic physics. Cycles are rejected.

## Render distance

The 3D camera's far clipping plane defaults to 5000 world units. Increase or reduce the distance with:

```python
be.setRenderDepth(20000)
be.setRenderDepth()  # restore 5000
```

Call before drawing the frame (or before `start()`). Each window has its own setting. Pass a finite distance greater than 0.1. The near plane stays at 0.1. Distances above 5000 automatically use logarithmic depth for the camera. This improves separation between nearby surfaces around 20000 units and adds per-fragment work. The default distance keeps the standard depth test. Physics, HUD drawing and shadow distance are independent. Avoid placing two faces in exactly the same plane, since they still have identical depth.

## Camera effects

Run [camera_effects_demo.py](../Demos/V0.25/camera_effects_demo.py) from a checkout. Press 1, 2 or 3 to focus on the sphere, ring or cube. Hold Z to zoom. B toggles uniform blur, F cycles presets, G loads or reloads the example shader, H includes the viewfinder guides in the effect and R resets the camera effects.

Set the controls once after `start()` or adjust them before drawing a frame. Each window remembers its settings. The following example assumes the camera starts at Z = 5 looking at a subject centered at the origin.

```python
cam = be.camera
cam.zoom(1.3)
cam.focus(5, range=2, blur=6)
cam.contrast(1.15)
cam.saturation(0.9)
cam.filter("warm", strength=0.4)
cam.vignette(0.25)
```

- **Zoom** changes the projection. A factor of 2 doubles an object's projected size. Use `cam.zoom(1)` to restore the view. The base `cam.fov()`, camera position and HUD coordinates stay the same.
- **Focus** uses forward distance in world units. The example keeps the plane five units ahead sharp and reaches six pixels of blur at distances of three and seven units. A larger `range` widens the transition. Use `cam.focus(0)` to disable depth of field. This works with both regular and logarithmic depth. Partly transparent fragments use the depth of the opaque surface behind them.
- **Blur** sets a minimum radius everywhere. Use `cam.blur(4)` for an even blur with depth of field disabled or `cam.blur(0)` to remove the minimum. Both radii use internal render pixels.
- **Color** is applied after softening, in order of exposure, brightness, contrast, saturation, gamma, filter and vignette. Use `cam.filter("none")` to remove just the filter. Choose one preset or custom filter at a time. `cam.filterStrength(0.5)` blends it halfway with the adjusted image.
- **HUD** stays sharp by default. Draw the 3D scene first, then the HUD. For a 2D game, use `cam.includeHud(True)` to apply color filters and blur to the whole image. HUD elements do not write 3D depth, so use uniform blur for a 2D scene.
- **Reset** with `cam.resetEffects()`. This restores the defaults without changing the camera pose, attachment, field of view or rendering distance. See [all ranges and getters](../API.md#camera).

Color and custom filters share one full-screen pass. Blur and depth of field add a horizontal pass before it. With the default settings or zoom alone, TRE skips both. The first use can compile a shader and allocate textures. Use `renderScene()` for pixel readback. A preview followed by additional scene draws can require another pass.

### Keep a moving subject in focus

After moving the camera and the subject, project the subject's position onto the camera's forward axis. This keeps the same focal plane as the subject moves across the screen. With the subject behind the camera this example disables depth of field.

```python
eye = cam.pos()
ahead = cam.point(1)
target = ball.pos()
depth = sum((target[i] - eye[i]) * (ahead[i] - eye[i]) for i in range(3))
cam.focus(max(0, depth), range=3, blur=8)
```

### Write a custom filter

Save this function as `swap.glsl`. TRE supplies the GLSL 330 core version, uniforms and main function. The input color is the adjusted RGB value. Texture coordinates start at the bottom left and run from 0 to 1.

```glsl
vec3 filterColor(vec3 color, vec2 coord) {
    return mix(color, color.bgr, params.x);
}
```

Load the file once after opening the window. Change the parameters during play without recompiling.

```python
be.camera.loadFilter("swap.glsl")
be.camera.filterParams(0.8)
```

| GLSL name | Meaning |
| --- | --- |
| `vec3 params` | Values from `filterParams(x, y=0, z=0)`. Start at zero. |
| `vec2 resolution` | Internal render width and height in pixels. |
| `float time` | Seconds from the SDL clock. |
| `sampler2D scene` | Original image before blur and color adjustments. Sample it with `texture(scene, coord).rgb` for effects that need neighboring pixels. |
| `float cameraDepth(vec2 coord)` | Forward distance in world units reconstructed from the depth buffer. The background uses the far plane. |
| `float strength` | Filter blend amount. TRE mixes the returned color automatically. |

Use trusted local GLSL files up to 256 KiB. Call `loadFilter()` again after editing. File and shader errors raise an exception with the path and leave the previous filter active. See [print_screen.glsl](../Demos/V0.25/print_screen.glsl) for an adjustable two-ink print effect.

## Free camera and model attachment

The old `camera.rotate(yaw, pitch)` stays in normal mouse-look mode: yaw wraps, pitch stops at ±89° and roll is zero. To rotate around three axes without the pitch limit:

```python
be.camera.rotate(yaw=10, pitch=120, roll=15, free=True)
be.camera.rotate(0, 0, free=False)  # back to standard controls
```

Free mode accepts signed deltas and wraps angles through 360 degrees. Yaw, pitch and roll turn about the camera’s local up, right and view axes, in that order. With a 90-degree roll, yaw looks vertically and pitch looks horizontally; the controls follow the screen even upside down. `camera.roll()` reports the current angle. Returning to normal mode clears roll and clamps pitch. The default two-axis call remains backward compatible.

```python
be.camera.attachTo(player, distance=-4, pitch=15, rotation="keep")
be.camera.isAttached()
be.camera.detach()
```

The camera follows the model's local point; `rotation="keep"` preserves independent camera aiming, `"copy"` follows the object's world orientation with a local correction and `"face"` looks toward it with a local correction. Use yaw/pitch/rotate to adjust orientation. The target is weakly held; unloading the model releases the camera link. An attached camera cannot follow a chain that itself follows a camera. Each window keeps independent camera state and attachment.

## Independent model copies

Try [copies_demo.py](../Demos/V0.25/copies_demo.py) to select one block with A and D, move it with W and S and flip its marker with Space.

```python
block = be.loadModel("cube", pos=(-3, 0, -6))
row = block.repeat(6)
row[1].color((255, 110, 30))
row[3].scale((1, 2, 1))
tip = block.clone((0, 2, -6), scale=0.75, color=(40, 180, 255))
tip.setVertex(0, (0, 1, 0))

while be.running() and not be.keyPressed("escape"):
    tip.rotate(y=60 * be.deltaTime())
    block.render()
    for part in row:
        part.render()
    tip.render()
    be.flip()
```

`repeat(count, step=None, *, local=True, start=None)` returns a Python list of new models. The original stays separate. By default the first copy starts one scaled mesh width along local X, so adjacent cubes touch. For a custom row use `block.repeat(5, (0, 0, -2), local=False, start=(0, 1, -4))`. The first copy starts at the given world position. The step uses world axes when `local=False`. A flat mesh with zero width needs an explicit step.

`clone(pos=None, *, rotation=None, scale=None, color=None)` starts from the current world pose. Each copy has its own transform, tint, mesh edits and animation state. For example, call `twin = actor.clone((2, 0, -4))` and `twin.playAnimation("Wave")` if the asset includes that clip. Existing geometry and textures can be shared until a mesh edit requires private buffers. Copies start detached and without a physics body. Add physics or a new attachment to each copy as needed. For many identical objects sharing one pose, use `renderInstances()` to submit them together.

### Persistent model groups

Create the group once. In this example each cube travels along world X until it reaches the blue target. The engine removes only the member that touches it.

```python
import tre as be

be.setGPU("discrete")
be.start(960, 540)
be.camera.pos(0, 0, 12)
target = be.loadModel("cube", color=(60, 145, 255))
target.addPhysics("static")
cube = be.loadModel("cube")
row = cube.clone(count=10, pos=(-2, 0, 0), step=(-2, 0, 0))
row.addPhysics("kinematic", sensor=True)
row.rule(move=(2, 0, 0), removeOn=target)

while be.running() and len(row):
    target.render()
    row.render()
    be.flip()

be.quit()
```

For a list of positions use `trees = tree.instances(positions, rotations, collision=True)` before the loop. Call `trees.render()` each frame. Use `trees.hits(player)` to get current contact indices, `trees[i]` to edit one model and `trees.remove(i)` to unload it. Remove multiple indices in descending order. `player` needs a physics body. `tree.renderInstances(positions, collision=True)` also draws the new group immediately. Keep the returned group alive to keep the bodies. Recreating it every frame loses edits and allocates new bodies.

Rules run once per `flip()` even if a group is hidden. They move models directly before automatic physics, so avoid combining a rule with velocity on the same axis. Contact is sampled at the new position. A fast movement can skip a thin target. Calling `row.rule()` clears movement and both individual and group removal targets. Set movement first, then call `row.removeOnCollision(other)` to enable both. All groups finish moving before contact tests. Mutual removal applies to both sides. A paused group keeps its solid obstacles, and unloading a member immediately removes it from the group. See [all group methods](../API.md#model-groups).

### Choosing the GPU and measuring frame time

Call `tre.setGPU("discrete")` before `start()`. On Linux, TRE checks bound PCI display adapters for NVIDIA drivers, AMD VRAM or recognizable discrete model names and Intel Arc devices outside the usual integrated slot. Detection is best effort. With a single adapter or no clear candidate the system chooses. If video setup fails with a preferred device, TRE restores the original environment and retries once. Windows WGL follows the per-app graphics settings. Check `tre.gpuName()` after opening the window.

To explicitly select Mesa rather than the default hardware driver, call before `start()`:

```python
# Linux: system Mesa software rendering (llvmpipe).
be.setGPU("mesa")
be.start(960, 540)
print(be.gpuName())
```

On Windows, install or extract a trusted, compatible 64-bit Mesa driver separately, keeping its dependencies beside the DLL. Pass its absolute file path; TRE loads it directly when creating the context, so an external preload is not required.

```python
be.setGPU("mesa", path=r"C:\Mesa\x64\opengl32.dll")
be.start(960, 540)
print(be.gpuName())
```

The default hardware path and the existing discrete/adapter selection remain available. After loading an explicit Windows Mesa DLL, restart Python before switching to a different renderer or DLL; the library stays loaded for the process to preserve driver lifetime, while windows and GL contexts still close normally. The explicit Mesa mode validates the actual OpenGL implementation and raises an error if unavailable or incompatible. Mesa is not downloaded or bundled by TRE. Software rendering may be slower than a dedicated GPU. On Linux the mode requires a system Mesa software driver; the requested environment is local to the process.

For integrated graphics, try `indirect_samples = 4` in the lighting file. The default is 12. Fewer samples can make indirect lighting less even. The direct light and shadow filter remain active.

With `TRE_TRACE_STALLS=1`, call `renderStats()` after `flip()`. The previous frame includes `frameMs` (wall time), `threadMs` (calling thread CPU), `sceneMs`, `presentMs`, `flushMs`, `swapMs`, `limitMs`, `eventsMs` and `simulationMs`. `swapInterval` is the SDL setting. A long swap can include both display synchronization and waiting for queued GPU work. These numbers time host calls and cannot determine GPU utilization.

## Troubleshooting

- If Python cannot import `tre`, check the interpreter version, architecture and filenames above. On Windows, put `SDL2.dll` next to the selected `.pyd`. Run the game with that same interpreter.
- Call `tre.start()` before creating models and HUD items. Call `tre.createWindow()` to add a view in the same session. Use `tre.quit()` to close all windows before a new `tre.start()`.
- Use `print(tre.setGPU())` to list adapters. On Linux, call `tre.setGPU(index)` before startup for PRIME selection. On multi-GPU Windows systems the current WGL backend delegates selection to Windows. Choose the exact Python executable in Settings → System → Display → Graphics, relaunch it and check `tre.gpuName()` after startup.
- A TRE message such as `TRE loadModel().pos expects three numbers (x, y, z). Received tuple with 2 items.` points to the parameter to change. For example, use `tre.loadModel("cube", pos=(1, 2, 0))`. A HUD position uses two numbers.
- Missing assets report the path. Relative paths start in the current working directory. Pass UTF-8 names as Python strings. If an animation name is unknown, check `model.animations()` before playing it.

### Machine-readable failures

TRE exceptions keep their usual Python type and descriptive message. When TRE raises a recognized error, it also adds a stable `tre_code` string and a traceback note. Catch the usual exception type, inspect the code, and keep the message for diagnosis. Python exceptions from game callbacks are not relabeled.

```python
try:
    model = be.loadModel("missing.glb")
except RuntimeError as err:
    print(getattr(err, "tre_code", "UNKNOWN"), str(err))
```

See [error code categories](API.md#error-codes). Codes distinguish categories; the original message identifies the specific cause. Import errors before TRE is initialized cannot be annotated by the engine.

## Movement and mouse controls

`model.pos()` reads world coordinates. Setting a rotation turns the model around its own origin without changing that position. `model.axes()` returns its local X, Y and Z unit vectors in world coordinates, in that order. A 90° rotation around Y points local +Z along world +X.

`move()` follows those axes. **For an existing game that uses world directions, add `local=False`**. By default one call moves a fixed distance. Use `perSecond=True` to supply units per second. TRE multiplies by `deltaTime()` once. If you already do that multiplication in Python, keep the default. The first interval is 1/60 s and subsequent intervals are capped at 0.1 s to limit jumps after pauses.

Use W and S to drive and A and D to turn. Press G to confine or release the visible cursor.

```python
import tre

tre.start(960, 540)
tre.camera.pos(0, 5, 6)
tre.camera.pitch(40)
player = tre.loadModel("cube", scale=(0.6, 0.4, 1.2), color=(255, 160, 60))

while tre.running() and not tre.keyPressed("escape"):
    if tre.keyPressed("g"):
        tre.setMouseGrab(not tre.mouseGrab())
    if tre.keyDown("a"):
        player.rotate(y=90 * tre.deltaTime())
    if tre.keyDown("d"):
        player.rotate(y=-90 * tre.deltaTime())
    if tre.keyDown("w"):
        player.move(z=-4, perSecond=True)
    if tre.keyDown("s"):
        player.move(z=4, perSecond=True)
    player.render()
    tre.flip()

tre.quit()
```

| Cursor | Call |
| --- | --- |
| Free and visible, the default | `tre.setMouseCap(False)` or `tre.setMouseGrab(False)` |
| Visible and confined to the focused window | `tre.setMouseGrab(True)` |
| Hidden with relative motion for mouse look | `tre.setMouseCap(True)` |
| Confined to the center of the window | `tre.setMouseLock(True)` |

Use `tre.setMouseLock(True)` after startup to confine the cursor to the physical center of the focused window (Windows/X11 with SDL 2.0.18+). It follows window resizing and reports the center in render pixels from `mousePosXY()`. `mouseLock()` reads the selected window's lock state; `setMouseLock(False)` releases the center restriction and restores the previous grab. Pass an explicit second argument to release both center locking and relative capture/window grab: `setMouseLock(False, restore=True)` returns to the cursor position saved before locking, and `setMouseLock(False, restore=False)` leaves it free at the current window center. These positions are applied only while the locked window is focused; if no previous position was available, the center is used. Saved coordinates are clamped to the current window size after resizing. Native Wayland does not support explicit visible-cursor warping, so both choices release capture but the compositor determines the final position. Only one window owns the lock; it is released on close or quit. A visible cursor confined to one pixel has no look deltas; call `setMouseCap(True)` as well for continuous relative mouse look. `setMouseCap(False)` or `setMouseGrab(...)` clears the center lock. Native SDL2 Wayland cannot warp a visible cursor; it and older/unsupported SDL backends use hidden relative capture while focused with a fixed logical center instead. Support for physical confinement is compositor-dependent.

Buttons, the wheel, `mousePos()` deltas and `mousePosXY()` coordinates are available with a free cursor while the window receives mouse events. Once the pointer leaves the window, the desktop controls event delivery. In relative mode use deltas for turning. Call `mouseCap()` to check relative mode and `mouseGrab()` for the window grab. Support depends on the SDL video driver and compositor.

### Get a world point from a direction

Use `tre.camera.point(distance, yaw=0, pitch=0)` or `model.point(distance, yaw=0, pitch=0)` to return an XYZ tuple in world coordinates. The call leaves the camera, model and physics state unchanged. It performs no collision test. Distances use world units. Zero returns the current position. Negative distances reverse the direction.

```python
import tre as be

be.start(960, 540)
player = be.loadModel("cube", rotation=(0, 30, 0))
marker = be.loadModel("sphere", scale=0.15, lit=False, color=(255, 120, 40))

while be.running() and not be.keyPressed("escape"):
    player.rotate(y=45 * be.deltaTime())
    marker.pos(player.point(2))
    player.render()
    marker.render()
    be.flip()

be.quit()
```

- `be.camera.point(5)` returns a point five units ahead along the current viewing direction. With the initial camera it returns `(0, 0, 0)`.
- `player.point(2)` follows the same local direction as `player.move(z=-2)`, including all three model rotations. Scaling the model does not change the distance.
- Optional offsets use the caller's local axes and degrees. Positive yaw turns right, positive pitch turns down. Use `player.point(2, yaw=90)` for two units along local X or `be.camera.point(5, pitch=-30)` for a point above the viewing direction.

### Diagnosing occasional pauses

Run `TRE_TRACE_STALLS=1 python3 game.py` and exit normally after a pause. TRE prints the first frame separately, the highest interval after startup and up to 16 recent intervals of at least 150 ms. The timer uses elapsed time before the simulation cap. The summary compares elapsed seconds, simulated seconds and average FPS. The trace is off by default.

`cpu` counts CPU time on the calling thread. `clear`, `scene`, `hud`, `present`, `flush` and `swap` time graphics calls on that thread, including any waits. `audio` covers playback cleanup, `limit` the frame limiter, `events` SDL polling and `simulation` automatic physics and animation. `other` includes game code and work outside those sections. These timings cannot measure how long an image stays on a physical display.

## Model animation and editing

Run [animation_demo.py](../Demos/V0.25/animation_demo.py) with [Scout.gltf](Scout.gltf). Scout is one articulated model. Press 1 for idle, 2 to walk in place and 3 to wave. Space toggles pause, E extends the antenna, R resets it and Escape exits. The [demo](../Demos/V0.25/animation_demo.py) needs no extra packages.

### Switch clips without reloading

```python
import tre as be

be.start(960, 540, "Scout")
be.camera.pos(0, 1.6, 5)
robot = be.loadModel("Scout.gltf")
robot.playAnimation("Idle")

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("1"):
        robot.playAnimation("Idle", fade=0.2)
    if be.keyPressed("2"):
        robot.playAnimation("Walk", fade=0.2)
    if be.keyPressed("3"):
        robot.playAnimation("Wave", fade=0.2)
    robot.render()
    be.flip()

be.quit()
```

Each instance has an independent clock and pose. Use the exact names from `animations()`. Some exporters prefix clip names with the armature name. The engine assigns a name to unnamed clips and disambiguates duplicates.

| Method | Behavior |
| --- | --- |
| `playAnimation(name, loop=True, speed=1, fade=0, restart=False)` | Play or switch immediately. A positive fade blends from the current pose over that many seconds, even during another fade. Repeating the same active name updates speed and looping while keeping the current time. Set restart to replay from the start. |
| `currentAnimation()`, `isAnimationPlaying()` | Read the selected name and playback state. A one-shot holds its last pose and returns false when finished. |
| `pauseAnimation()`, `resumeAnimation()`, `stopAnimation()` | Pause preserves the pose. Stop clears the selection and restores the rest pose with any manual node edits. |
| `animationLength(name)`, `animationLength()` | Duration in seconds of a named clip or the selected one. |
| `animationTime()`, `animationTime(seconds)` | Get or seek within the selected clip. Seeking cancels a fade. |
| `animationSpeed()`, `animationSpeed(1.5)` | Get or set the positive playback multiplier. |
| `animationAuto(False)`, `updateAnimation(dt)` | Use your own clock, with elapsed time in seconds. Automatic advancement happens once at `flip()`, regardless of render count. A manual update skips that automatic step for this instance. |

### Create clips in code

Built-in shapes and OBJ files can also play user-defined clips. Each track takes a list of dictionaries. Start at zero with at least two strictly increasing times in seconds. Specify one or more of `pos`, `rotation` (XYZ degrees) and `scale` (three positive factors). Each property interpolates between its own keys and holds its nearest value outside that interval. Positions and scales use linear interpolation. Rotations take the shortest quaternion arc. Use intermediate keys for a full revolution.

```python
cube = be.loadModel("cube")
cube.addAnimation("Hover", [
    {"time": 0,   "pos": (0, 0, 0)},
    {"time": 0.5, "pos": (0, 0.6, 0)},
    {"time": 1,   "pos": (0, 0, 0)},
])
cube.playAnimation("Hover", speed=1.2)
```

The default track targets the virtual root `@model`. Supply `node="Head"` to animate one part of Scout. For a custom multi-part clip, call `addAnimation()` with the same name and a different node for each track. The longest track sets the duration. A custom track adds translation in parent coordinates, composes rotation after the rest rotation and multiplies the rest scale. Imported names and existing tracks are reserved.

### Edit the hierarchy and mesh at runtime

```python
robot.setNode("Head", rotation=(0, 20, 0))
robot.setNode("Antenna", scale=(1, 1.4, 1))
robot.resetNode("Head")

# Make the top of the cube narrower.
points = cube.vertices()
for i, (x, y, z) in enumerate(points):
    if y > 0:
        points[i] = (x / 2, y, z / 2)
cube.setVertices(points)
```

- `nodes()` includes the virtual root, joints, rigid pieces and grouping nodes. `bones()` lists skin joints. `nodePosition(name)` returns the posed origin in model space. `nodeParent(name)` returns the parent name or an empty string for the virtual root.
- `setNode(name, pos=(0,0,0), rotation=(0,0,0), scale=(1,1,1))` replaces a persistent local offset applied after sampling and blending. Children follow the node. `resetNode(name)` clears one offset and `resetNode()` clears all offsets.
- `setNodeParent(node, parent)` retains the local transform and tracks of the child. Its model-space pose can change. Cycles and moving the virtual root are rejected. `resetHierarchy()` restores the original parents.
- `vertices()` and `triangles()` return copies of bind positions and zero-based index triples. Use `vertices(posed=True)` for the currently deformed positions. All positions are model-local, before the instance's world transform.
- `setVertex(index, pos)` and `setVertices(points)` edit bind positions while preserving UVs, indices and skin weights. Prefer a batch for many edits. The shader computes flat face normals after geometry edits.
- `setMesh(vertices, triangles, uv=None)` replaces the topology of a single-part, single-material mesh without skin joints. UVs default to zero. For example, `cube.setMesh([(-1,0,0),(1,0,0),(0,1,0)], [(0,1,2)])` makes a triangle. `resetMesh()` restores the loaded geometry, normals and UVs.
- Changes are per instance and in memory. Automatic collider dimensions and centers follow mesh edits. Explicit collider parameters stay fixed. Playback and hierarchy edits affect appearance and shadows. Move the physics body separately for locomotion.

The importer reads node tracks and skin weights provided by Assimp. Use unique node names and bake constraints to transform keys when exporting. The player evaluates translation, quaternion rotation and scale. It uses linear blend skinning in the vertex shader when supported and uploads each changed pose once for both raster passes. The first edit of a static model reads its buffers back from the GPU. Morph targets, automatic root motion, source-specific spline curves and saving edited models to disk are outside this build.

## 3D physics

Physics is opt-in. Call `addPhysics()` on a loaded 3D model. Its existing position, rotation and scale define the collider. Keep a reference to every model you want to simulate, including the floor. Draw the objects normally. Physics runs independently of visibility.

```python
import tre as be

be.start(960, 540, "Jump")
floor = be.loadModel("cube", pos=(0, -1.25, 0), scale=(8, 0.5, 4))
floor.addPhysics("static")
ball = be.loadModel("sphere", pos=(0, 1.5, 0), color=(255, 110, 55))
ball.addPhysics()

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("space") and ball.isGrounded():
        ball.applyImpulse((0, 6, 0))
    floor.render()
    ball.render()
    be.flip()

be.quit()
```

Run [physics_demo.py](../Demos/V0.25/physics_demo.py). Use A and D to accelerate the orange ball, Space to jump, R to reset and Escape to quit.

### Rolling on a ramp

After `start()`, create the ramp and the ball once. Render both each frame. With automatic physics, `flip()` advances the simulation. Gravity pulls the ball down the slope and friction at the contact point turns it. Give the ball a patterned texture to make the spin visible.

```python
ramp = be.loadModel("plane", pos=(0, -1, -4), scale=8, rotation=(90, 45, 20))
ramp.addPhysics("static")
ball = be.loadModel("sphere", pos=(0, 0, -4))
ball.addPhysics()
```

For a 2D scene, the same interaction uses pixel coordinates and a circle collider.

```python
ramp = be.loadHud("square", pos=(0, 300), size=(800, 20), rotation=340)
ramp.addPhysics("static")
ball = be.loadHud("circle", pos=(380, 220), size=(40, 40))
ball.addPhysics()
```

Use `collider="sphere"` for an imported ball and `collider="circle"` for a round sprite. If either surface has zero friction, a sliding ball gains no spin from that contact. Use velocity or impulses for physical movement. Direct position edits can bypass the contact response.

### Attach a body

```python
model.addPhysics(body="dynamic", collider="auto", mass=1.0, gravity=True,
                 friction=0.5, restitution=0.0, sensor=False, size=None, offset=None)
```

| Option | Behavior |
| --- | --- |
| `body="dynamic"` | Gravity, force and impacts change velocity. Mass must be positive. |
| `body="static"` | Fixed solid such as a floor or wall. You can reposition it directly. |
| `body="kinematic"` | Moves by velocity and can push dynamic bodies. Ignores forces and gravity. |
| `collider="auto"` | Uses a sphere for a complete built-in sphere and an oriented bounding box for partial spheres and other models. Re-evaluated on `reshapeSphere()` and `replaceMesh()`. Override with `"sphere"`, `"box"`, `"capsule"` or `"mesh"`. |
| `collider="mesh"` | Match the indexed triangles of the 3D model. Applies to individual models and groups. |
| `size`, `offset` | Optional local triples for primitive colliders. Size sets full positive dimensions. Offset sets the center relative to the model origin. Defaults use the mesh bounds, including off-center imported geometry. A sphere uses the largest scaled dimension as its diameter. Zero-thickness geometry gets a thickness of 0.02 world units. |
| `friction`, `restitution` | Values from 0 to 1. Pair friction is the geometric mean. The greater restitution sets bounce. Slow impacts settle. |
| `sensor=True` | Detect overlap without blocking movement. Use a static sensor for a stationary pickup or goal. |

### Mesh collisions

```python
stage = be.loadModel("stage.obj")
stage.addPhysics("static", collider="mesh")
ball = be.loadModel("sphere", pos=(0, 3, 0))
ball.addPhysics("dynamic", collider="sphere")
```

Use this for openings, ramps and concave surfaces. Run `python tools/examples/plataforma.py` and press M to compare a mesh with its enclosing box. Space resets the balls. Only the middle ball passes through the opening in mesh mode.

- The broad phase rejects distant bodies with bounds. Final contacts, sensors, grounding, overlap queries and rays use the actual triangles. Contact works with boxes, spheres, capsules and other triangle surfaces. Both sides of a face are active. A body completely inside a closed mesh and clear of every surface has no contact. A ray cast there hits the first surface along its path.
- Set position, rotation and scale on the model. `size` and `offset` are invalid for mesh colliders. Topology or vertex edits, `reshapeSphere` and `replaceMesh` update the collider. The engine ignores zero-area faces. An initial mesh needs at least one valid triangle. Edits that collapse every triangle temporarily disable surface contacts.
- The engine builds a local triangle tree on demand. Unmodified static clones can share it. A rigid transform reuses the tree. Batch edits with `setVertices` to limit rebuilds. Collision uses the base geometry, independent of visual LOD, skin animation, shader displacement and transparent pixels in textures.
- Static, kinematic and dynamic bodies are supported. Prefer simple colliders on moving actors when possible. Two detailed meshes can be expensive. The solver resolves a representative contact per pair on each iteration. Dynamic meshes start with rotation locked and use box inertia when unlocked. Thin surfaces can be skipped at extreme speeds.

### Control movement and query contacts

| Method | Behavior |
| --- | --- |
| `be.setGravity((0, -9.81, 0))`, `be.getGravity()` | Set or read world acceleration. Y points up. Distances are in world units and time is in seconds. |
| `model.gravity(False)`, `model.gravity()` | Disable or check the gravity flag on this model. Turning off gravity preserves velocity. |
| `model.velocity(2, 0, 0)`, `model.velocity()` | Set or read world velocity. A tuple is also accepted. Static bodies cannot be given velocity. |
| `model.angularVelocity(0, 90, 0)`, `model.angularVelocity()` | Set or read world XYZ spin in degrees per second. Accepts a tuple. A nonzero value unlocks a dynamic or kinematic body. Static bodies cannot spin. |
| `model.rotationLocked(True)`, `model.rotationLocked()` | Stop spin and lock the current orientation against contact impulses. Use `False` to let a box tip. The lock also works on HUD bodies and leaves manual rotation available. |
| `model.applyImpulse((0, 6, 0))` | Instantly change dynamic velocity by impulse divided by mass. |
| `model.force((10, 0, 0))`, `model.force()` | Set or read a persistent force on a dynamic body. Pass `(0, 0, 0)` to stop applying it. |
| `model.collision(False)`, `model.collision()` | Disable or check collision detection and response. Motion continues. |
| `a.collidesWith(b)` | Check current contact or overlap, including sensors. Both models must have physics. A short impact may end before this query. |
| `model.isGrounded()` | Check current support against gravity. Sensors do not provide support. |
| `model.hasPhysics()`, `model.removePhysics()` | Inspect or detach the body. The pose stays intact. Remove before replacing a body. Unloading a model or quitting automatically detaches it. |

### Simulation clock and limits

The solver estimates both the initial speed and the speed after force and gravity when choosing collision substeps. The normal `flip()` advances physics once after presentation for the next frame. It uses the engine's capped frame delta and a fixed 1/120 s accumulator. For deterministic stepping, call `be.setPhysicsAuto(False)` and then `be.stepPhysics(dt)` with 0 to 1 second per call. Use `be.setPhysicsAuto(True)` to resume. A manual step suppresses automatic advancement at the next `flip()` even if auto mode is enabled. Rendering a model twice never steps it twice.

The native solver uses solid sphere, disk and box inertia. It applies normal and friction impulses at a representative contact point. Dynamic sphere and circle colliders start free to rotate. Dynamic boxes start locked to keep characters upright. Unlock them for off-center impacts. Rotation is about the collider center, including any offset. Box contacts use a single point, so a pile of rotating boxes can wobble. Concave models use simple proxies by default. Choose `collider="mesh"` for triangle contacts. Explicit capsules use a swept sphere along local Y. The solver takes up to 16 subdivisions per tick for speed. Extreme speeds or teleporting with `pos()` or `move()` can still skip thin obstacles. Use velocity for continuous movement.

## Raster lighting and shadows

3D lighting is enabled by default. The built-in GLSL 330 shaders use a directional sun, sky and ground ambient light, Blinn-Phong highlights, filtered shadow mapping and an approximate single bounce of diffuse light. The first raster pass stores depth, surface orientation and reflected color as seen from the sun. The camera pass uses this reflective shadow map to estimate nearby color bleed. No rays, path tracing, temporal reconstruction or frame generation are used.

Run [lighting_demo.py](../Demos/V0.25/lighting_demo.py). Press L to compare lighting with flat colors, R to reload [lighting.txt](lighting.txt), F11 for fullscreen and Escape to quit.

```python
import tre as be

be.start(1280, 720, "Lighting")
be.setResolution(960, 540)
be.camera.pos(0, 2, 5)
be.camera.pitch(18)
floor = be.loadModel("cube", pos=(0, -0.6, 0), scale=(12, 0.2, 12))
box = be.loadModel("cube", color=(220, 115, 55))

while be.running() and not be.keyPressed("escape"):
    box.rotate(y=30 * be.deltaTime())
    floor.render()
    box.render()
    be.flip()

be.quit()
```

Submit all 3D objects before drawing the HUD. The first visible HUD draw or `flip()` completes the 3D passes. A fully transparent or offscreen HUD can be skipped without closing a batch. Calls to `render()` capture transforms and keep their assets alive for that view. With shadows or indirect lighting enabled, the first queued model fixes the camera for the batch. A camera edit between two `render()` calls takes effect in the next batch so both models share a shadow map. Update the camera before the first model to use its new angle immediately. To draw two different views in one frame, call `renderScene()` before switching views. Also call it before reading the OpenGL framebuffer. The HUD always uses its own unlit shader.

### Skinning, instancing and HUD batching

Run [rendering_demo.py](../Demos/V0.25/rendering_demo.py). Press **1** for GPU skinning, **2** for 3D instancing and **3** for HUD batching. Each key switches one feature on or off. The three dots show which features are active. Green means on and orange means off. Press **S** to print the latest frame statistics in the terminal.

GPU skinning and instancing start enabled. The default HUD draws immediately so existing programs can read pixels right after drawing. Call `be.setHudBatching(True)` once after `start()` to batch normal HUD calls across a frame. To group just one list, call `be.renderHuds(items)` in immediate mode. The list is drawn before that call returns.

```python
import tre as be

be.start(960, 540)
be.camera.pos(0, 0, 6)
be.setHudBatching(True)
cube = be.loadModel("cube")
dot = be.loadHud("circle", size=(10, 10))
positions = [(-1.5, 0, 0), (0, 0, 0), (1.5, 0, 0)]
colors = [(255, 180, 65), (79, 215, 193), (100, 150, 255)]

while be.running() and not be.keyPressed("escape"):
    cube.renderInstances(positions, colors=colors)
    for i, tint in enumerate(colors):
        dot.render(pos=(20 + 16*i, 20), color=tint)
    be.flip()

be.quit()
```

- **Animation**. The CPU evaluates the hierarchy and sends the changed transforms to the vertex shader. The same pose drives positions and normals in both passes. Models with more than four influences on any vertex or a palette larger than the OpenGL texture buffer limit keep all their weights and use CPU deformation. `be.setGpuSkinning(False)` forces this path. An explicit `vertices(True)` query still computes posed geometry on the CPU.
- **Models**. Consecutive opaque submissions can share a draw if they share one mesh, pose, texture and normal map, have a single material and compatible lighting flags. Each instance can have a different transform and tint. The camera can also batch cutouts on built-in meshes when their static texture contains only alpha 0 or 255 and nearest sampling is active. In that case the second transparency pass has no pixels to blend, so TRE skips it. Linear filtering can create intermediate alpha at the edges. TRE keeps ordered blending for those textures and for translucent materials. Compatible single-material shadow casters can batch because their shadow test uses a single threshold. `be.setInstancing(False)` turns off merging. With global lighting disabled, single `render()` calls remain immediate unless assigned to the explicit world layer. Use `renderInstances()` to group copies in this mode.
- **Copies**. Call `model.renderInstances(positions, rotations=None, scales=None, colors=None)` to reuse one loaded model, including an imported mesh, in its current pose. Pass absolute XYZ positions and optionally one XYZ rotation in degrees (0 to 360), positive XYZ scale or RGB triple (0 to 255) per position. Omitted values come from the model. The default path creates visual copies only. Use [persistent groups](#persistent-model-groups) for independent animation clocks or colliders.
- **HUD**. The batch keeps each item's position, rotation, pivot, shape, opacity and color in submission order. Shapes can share a draw. Images can share a draw when they use the same texture object. A texture change, a subsequent 3D draw, `renderScene()`, `flip()` or `be.setHudBatching(False)` flushes pending items. Use `renderScene()` before reading pixels in batched mode. Both 3D and HUD batches split after 4,096 items.

Call `be.renderStats()` after `be.flip()` for the completed frame, or after `be.renderScene()` for work submitted so far. Counters reset for the next frame.

| Counter | What it measures |
| --- | --- |
| `draws3D`, `instancedDraws`, `instances` | Total 3D draw calls, the subset using instancing, and the number of copies in that subset. Camera and light passes count separately. A cached light map needs no new draw. |
| `shadowDraws`, `shadowPixels` | Draws in the light pass and texels cleared for its updates, summed over the frame. A reused map adds zero. A full 2048² update adds 4,194,304 texels. |
| `cameraPasses` | Full-screen draws for all camera effects, including explicit previews and secondary windows. |
| `hudDraws`, `hudItems` | HUD draw calls and the number of visible items submitted through them. |
| `gpuPoses`, `cpuPoses`, `poseBytes` | Changed poses uploaded through each path and their combined position/normal or matrix payload in bytes. Excludes static geometry, binding weights, indices and instance streams. |

### Edit lighting.txt

At startup the engine reads `lighting.txt` from the current working directory if present. The embedded defaults match the supplied file. Use `be.loadLighting()` to reload it or `be.loadLighting("levels/night.txt")` to load another preset. Missing keys take their built-in defaults. An invalid setting raises ValueError with its line number and leaves the previous preset active. Use `be.setLighting(False)` for the original unlit colors or `be.setLighting(True)` to enable the current lighting preset.

| Settings | Meaning |
| --- | --- |
| `enabled`, `shadows`, `normal_maps` | Independent true/false switches. |
| `sun_direction`, `sun_color`, `sun_intensity` | Nonzero world vector **toward** the sun, RGB and strength from 0 to 32. Y points up. |
| `sky_color`, `ground_color`, `ambient` | Hemisphere colors and ambient intensity from 0 to 8. Colors use three space-separated values from 0 to 255. |
| `indirect`, `bounce_radius` | Bounce strength from 0 to 4 and search radius from 0.01 to 100 world units. Set `indirect = 0` to skip the gather. This approximation only sees surfaces visible from the light and can leak color through thin geometry. |
| `specular`, `shininess`, `exposure` | Highlight strength from 0 to 8, exponent from 1 to 512, brightness multiplier from 0 to 16. |
| `normal_strength` | Tangent-space XY multiplier from 0 to 8. |
| `shadow_size`, `shadow_distance` | Map width in texels, a power of two from 128 to 4096, and half-width of camera-centered coverage from 0.1 to 5000 world units. Shadows fade near the boundary. |
| `shadow_filter`, `shadow_bias`, `shadow_strength` | PCF radius 0, 1 or 2, depth bias from 0 to 16 and direct-light attenuation from 0 to 1. |

The renderer tests each submitted mesh against the camera and light volumes independently. An object outside the camera can still cast shadows. For unchanged light passes, the engine reuses the previous map. It checks camera position, lighting settings, the ordered list of casters, material and mesh revisions, pose, transparency, color and shade. Rotating the camera in place can reuse the map. For stationary cameras, a moving or animated caster updates the rectangle covering its previous and current projections. The renderer clears that part of the depth map and redraws all casters intersecting it, preserving submission order and indirect lighting. As the camera moves, the renderer reuses overlapping texels and draws the newly exposed strips. It rebuilds the map when the light depth origin changes, the windows no longer overlap, lighting is reloaded or an update covers at least 75% of the map. Unchanged skin matrices reuse the previous GPU pose. A pose outside both the camera and light volumes is uploaded only when needed. Keep persistent models loaded across frames and avoid reloading identical lighting settings in the game loop.

With shadows enabled and `indirect = 0`, the light pass needs only depth. At 2048 × 2048 this avoids allocating 24 MiB of color and normal attachments. Fully opaque batches also skip the alpha discard in the shader. Effects and quality settings stay enabled by default.

For a scene with many pixel-art sprites, call `grass.smooth(False)` and submit the positions with `grass.renderInstances(positions, rotations)`. Use this only if you want nearest filtering. Check `renderStats()` after `flip()`. A low `draws3D` count can still accompany an expensive frame when the floor or a nearby surface covers most of the screen. Visible pixels can still sample the cached light map even if `shadowPixels` is zero. Compare with `indirect = 0` in a separate lighting file to isolate the cost of indirect light while keeping direct shadows.

For a lower GPU cost start with `shadow_size = 1024`, `shadow_filter = 1` and `indirect = 0`. Setting both `shadows = false` and `indirect = 0` skips the light pass.

### Normals and materials

Use `be.loadModel("cube", texture="wall.png", normalMap="wall_normal.png")` for an RGB tangent-space normal map (+Y, OpenGL convention). The engine builds a tangent frame from UV derivatives. Supply valid UVs. The native OBJ loader supports independent `vn` indices, including negative indices, and MTL `norm` or `map_Kn` entries. Assimp materials use the normals slot on the same UV channel as the base color. An explicit base texture overrides imported material maps. Supply `normalMap=` as well if needed. Models without vertex normals use flat face normals. Rounded built-ins have smooth normals. Node transforms and nonuniform model scaling use inverse-transpose normal transforms.

### Disable lighting for one model

Keep global lighting enabled. To draw a marker using its own color and texture and leave it out of the light pass, use these settings after `be.start()`.

```python
marker = be.loadModel("cube", color=(255, 175, 60),
                      lit=False, castShadow=False, receiveShadow=False)

# Apply the same settings to an existing object.
marker.lighting(False)
marker.castShadow(False)
marker.receiveShadow(False)
```

Each switch is independent. Set it to `True` to restore that behavior on subsequent draws.

| Option on load | Method | Effect when disabled |
| --- | --- | --- |
| `lit=False` | `model.lighting(False)` | Draw with the base texture, material color, tint and global shade. Skip lighting, normal mapping and shadow reception in the camera pass. The object can still cast a shadow. |
| `castShadow=False` | `model.castShadow(False)` | Leave this model out of the light pass, including its contribution to reflected light. Other objects keep their shadows. |
| `receiveShadow=False` | `model.receiveShadow(False)` | Keep the model lit and skip direct shadow attenuation. Indirect lighting remains enabled when configured. |

These controls apply to built-in shapes, imported models, animations and copies drawn with `renderInstances()`. They leave other models sharing the mesh unchanged. With `transparent=True`, texels with alpha at or below 0.5 do not enter the light pass.

## Pixel art and image filtering

By default TRE blends neighboring texels when it scales an image. Set `smooth=False` to sample the nearest texel instead. Save a small image as `sprite.png` next to this script and press Space to compare the two modes.

```python
import tre

tre.start(640, 360)
sprite = tre.loadHud("sprite.png", pos=(192, 52), size=(256, 256), smooth=False)

while tre.running() and not tre.keyPressed("escape"):
    if tre.keyPressed("space"):
        sprite.smooth(not sprite.smooth())
    sprite.render()
    tre.flip()

tre.quit()
```

- Use `tre.loadModel(texture="sprite.png", transparent=True, lit=False, smooth=False)` for a pixel art plane. The same option works on textured 3D meshes.
- Call `tre.setSmoothing(False)` to select nearest sampling for the whole game, including the final copy from an internal resolution to the window. `tre.setSmoothing(True)` restores linear filtering. `tre.smoothing()` reads the global setting.
- Images and models follow the global setting until you pass a boolean to `smooth`. Use `sprite.smooth(None)` to follow it again. Each draw keeps the filter selected when you called `render()`. This also works for batched sprites and instanced models.
- For even pixel sizes, use whole-number positions and integer scale factors. A 320 × 180 internal image fits a 1280 × 720 window at 4×. With a different internal size, the final copy may soften a sharp sprite if global smoothing is on.

Filtering affects color images. Normal maps, shadow filtering and the antialiasing of procedural HUD shapes keep their own settings.

## Internal resolution

Use `be.setResolution(1280, 720)` after startup and before drawing a frame. This sets the pixel grid for the 3D camera, HUD and `mousePosXY()`. `be.resolution()` reads it. The setting persists across windowed, fullscreen, borderless and exclusive transitions. The image is fitted to the drawable with black bars where needed. The final copy uses linear filtering by default. Use `be.setSmoothing(False)` for nearest-neighbor scaling. Mouse coordinates in the bars are outside the HUD. `be.setResolution()` restores automatic matching to the drawable.

The operating system window size is independent. Use `be.windowSize(1280, 720)` to resize the actual window or `be.windowMode("exclusive", 1920, 1080, 144)` to request a supported display mode. For example, a game can render at 1280 by 720 in a 1920 by 1080 fullscreen desktop without switching monitor modes.

## Window controls

`resizable` controls manual resizing only. F11, Alt+Enter and `toggleFullscreen()` work with fixed and resizable windows. They return to the saved window position, size and borders, then reuse the last fullscreen mode. The initial shortcut selects desktop fullscreen.

```python
import tre as be

be.start(960, 540, "Game")

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("1"):
        be.windowMode("windowed")
    if be.keyPressed("2"):
        be.windowMode("fullscreen")
    if be.keyPressed("3"):
        be.windowMode("borderless")
    if be.keyPressed("4"):
        be.windowMode("exclusive")
    be.flip()

be.quit()
```

| Mode | Behavior |
| --- | --- |
| `windowed` (default) | Ordinary window. Use `bordered=False` for a smaller undecorated window or `maximized=True` to start maximized. |
| `fullscreen` | SDL desktop fullscreen at the current desktop resolution. |
| `borderless` | Undecorated regular window sized to the monitor bounds. Panels and placement follow desktop policy. |
| `exclusive` | Requests an SDL fullscreen display mode. Omit both dimensions for the desktop resolution, or supply a supported width and height and optionally `refresh=144` in Hz. |

Call `windowMode()` to read the selected mode. `monitorCount()` returns the number of displays. Indices start at zero. `displayModes()` lists (width, height, Hz) tuples for the current display, or pass a monitor index. A refresh of zero uses the default. For example, use `be.windowMode("exclusive", 1920, 1080, 144)` only when listed. Unsupported combinations raise ValueError. By default the window is 1600 by 800, fixed and bordered on monitor 0, with the title "TheRottenEngine".

| Call | Effect |
| --- | --- |
| `windowSize(960, 540)` | Resize even a fixed window or request a supported exclusive resolution. Desktop modes follow the monitor. |
| `windowPosition(40, 80)`, `windowCenter()` | Move or center a window in windowed mode. |
| `windowMonitor(1)` | Move to another display. Returning from fullscreen restores the original window location. |
| `windowBordered(False)`, `windowResizable(True)` | Change the windowed preferences, including while fullscreen. |
| `windowLimits((320, 180), (1920, 1080))` | Set minimum and maximum window dimensions. Call without arguments to reset. |
| `windowAspect(16/9)` | Fit height to width within the limits on windowed resize. Call without arguments to unlock. |
| `windowMaximize()`, `windowMinimize()`, `windowRestore()` | Request a window state change. Maximization requires windowed mode. |
| `windowHide()`, `windowShow()`, `windowFocus()` | Hide, show or raise the window. |
| `windowTitle("Game")`, `windowIcon("icon.png")` | Set title and icon using the engine image loader. |
| `windowAlwaysOnTop(True)`, `windowOpacity(0.85)` | Request topmost placement or uniform opacity from 0 to 1. This applies to the entire window, including the HUD. |

Read size, position, monitor, border and resize preferences or opacity by calling the same function without arguments. SDL2 2.0.16 or newer is required. Compositors, particularly Wayland, may ignore placement, focus, icon, stacking or maximization requests and emulate exclusive fullscreen. Opacity can raise RuntimeError on unsupported backends. Per-pixel desktop transparency is unavailable.

## Implementation notes

- `src/Obj.cpp` reads OBJ positions, UVs and faces into interleaved float vertices and 32-bit indices. It preserves UV seams, negative indices, polygon fans and repeat wrapping for tiled UVs. The native reader now associates faces with their MTL materials.
- `src/Image.cpp` owns the RGBA8 storage for models and HUDs. It extends edge colors by two pixels without changing alpha. Texture uploads release CPU buffers once OpenGL has copied them.
- `src/Png.cpp` handles PNG chunks, CRCs, filters, palettes, transparency and Adam7 in the engine. It uses zlib for DEFLATE. `src/Jpeg.cpp` decodes JPEG into the same storage with libjpeg-turbo.
- `flip()` accumulates SDL input in C++ and measures frame time after the frame limiter. Only an explicit call to `_pollRaw()` constructs a Python list of event tuples. The first frame uses 1/60 second and subsequent deltas are capped at 0.1 seconds.
- `src/Gpu.cpp` implements Linux PCI discovery, PRIME selection and restoration of the previous environment. On Windows the engine enumerates DXGI adapters. See [Troubleshooting](#troubleshooting) for device selection.

## Built-in shapes

After `start()`, pass a shape name to `loadModel` or `loadHud`. Both return the same objects as their file-based counterparts. The following example runs without any asset files.

```python
import tre as be

be.start(960, 540, "Built-in shapes")
cube = be.loadModel("cube", scale=2, rotation=(25, 35, 0), color=(64, 155, 255))
dot = be.loadHud("circle", pos=(24, 24), size=(48, 48), color=(255, 185, 60))

while be.running() and not be.keyPressed("escape"):
    cube.rotate(y=45 * be.deltaTime())
    cube.render()
    dot.render()
    be.flip()

be.quit()
```

### 3D models

| Name | Dimensions at scale 1 |
| --- | --- |
| `cube` or `box` | Unit cube. Use `scale=(2, 1, 3)` for a rectangular box. |
| `sphere` | Diameter 1 |
| `cylinder`, `cone` | Diameter 1, height 1, vertical Y axis |
| `pyramid` | Square base with side 1, height 1 |
| `capsule` | Diameter 0.5, total height 1 along Y |
| `torus` | Outer diameter 1, tube diameter 0.25, ring in the XZ plane |
| `plane`, `quad` or `square` | Unit square in the XY plane |
| `circle`, `triangle` | Flat shapes in a unit square in the XY plane |

Models are centered on the origin. Use `pos`, `scale` and `rotation` as usual. A cube viewed straight on looks square. Rotate it or call `be.setWireframe(True)` to inspect its triangles. Lighting is enabled by default. Instances of the same shape share the GPU mesh until an instance needs its own pose or edited geometry.

Every shape has UV coordinates. For example, `be.loadModel("cube", texture="brick.png")` maps the entire image onto each face. An explicit primitive texture must exist. `be.loadModel("plane", texture="photo.jpg")` fits the image into a square. `be.loadModel(texture="photo.jpg")` retains the image's aspect ratio. The original blank `be.loadModel()` still becomes invisible with `transparent=True`.

### HUD shapes

| Name | Default size in pixels |
| --- | --- |
| `circle`, `ring`, `square` | 64 × 64 |
| `capsule` | 128 × 64 |
| `line` | 128 × 2, or a segment between two points |
| `polygon` | Bounding box of three required points |

Coordinates are in render pixels from the top left, with Y increasing downward. Create the shapes once after `be.start()`. Draw them after the 3D models and before `be.flip()`.

```python
marker = be.loadHud("polygon", points=[(40, 100), (150, 50), (110, 140)], color=(46, 207, 172))
stroke = be.loadHud("line", points=[(180, 125), (310, 60)], thickness=6, color=(255, 197, 95))
bar = be.loadHud("capsule", pos=(350, 75), size=(180, 40), color=(98, 162, 255))

# Inside the game loop
marker.render()
stroke.render()
bar.render()
```

- `polygon` fills exactly three distinct, non-collinear vertices. Either winding order works. Supply the vertices as a list or tuple of `(x, y)` pairs.
- `line` connects two distinct endpoints with flat ends. Without points, it starts horizontally. Its size is (length, thickness). Use `stroke.thickness(4)` to change the width in pixels without moving the endpoints.
- `capsule` fits semicircular ends to the shorter dimension. A tall size gives a vertical capsule and equal dimensions give a circle.

Read the current screen coordinates with `marker.points()` or `stroke.points()`. Replace them with `marker.points([(30, 20), (80, 35), (50, 90)])` or update and draw in one call with `stroke.render(points=[(10, 20), (90, 50)], thickness=3)`. New points set the position, dimensions and direction, and reset the extra rotation. Line thickness is preserved.

When combined with points, `size` overrides the dimensions, `thickness` sets the final line width, and `pos` places the top-left corner of the unrotated quad. For a line, rotation is relative to the direction defined by the endpoints. `imageSize()` returns the original pixel dimensions. Use `opacity` to fade any shape. Its outline is preserved with `transparent=False`.

The `triangle` and `ellipse` HUD presets have been removed. Use `polygon` with explicit points for a triangular HUD. `loadModel("triangle")` still creates a 3D model.

### Rotate HUD shapes and images

Each HUD has a rotation in degrees. Positive angles turn counterclockwise. `rotation=` and `.rotation(degrees)` set an angle from 0 to 360. `.rotate(degrees)` adds a signed turn, so it accepts negative values and multiple revolutions. `.rotation()` reads the current angle, with 360 wrapped to 0.

Use `square` for a rectangle by choosing unequal dimensions. For a diamond, rotate an equal-sided square by 45 degrees.

```python
# Create once after be.start()
panel = be.loadHud("square", pos=(40, 80), size=(160, 60))
tile = be.loadHud("square", pos=(260, 70), size=(80, 80), rotation=45)
needle = be.loadHud("line", points=[(500, 110), (570, 110)], thickness=5, pivot=(0, 0.5))

# Inside the game loop
panel.render()
tile.render()
needle.rotate(-90 * be.deltaTime())
needle.render()
```

By default the pivot is the center, `(0.5, 0.5)`. The two fractions run from 0 to 1 across the original width and height. Use `(0, 0)` for the top-left corner or `(0, 0.5)` for a line's first endpoint. The pivot follows changes in size. `pos()` still returns the top-left corner before rotation. For a square with side length `s` at 45 degrees, the visible width and height are both `s * sqrt(2)`.

Read or set the pivot with `hud.pivot()` or `hud.pivot((0.5, 1))`. You can also pass `pivot=` to `loadHud`, `render`, `rotation` and `rotate`. A new pivot stays in effect until changed and applies to the entire current angle. For example, `panel.render(rotation=30, pivot=(0, 0))` draws the panel around its top-left corner. The same controls apply to images. A solid circle or ring looks unchanged when rotated around its center.

### Color and file paths

Both loaders take an optional `color=(r, g, b)` with values from 0 to 255. White is the default. Read it with `.color()` and change it with `.color((255, 80, 0))`. A HUD also accepts `hud.render(color=(0, 220, 140))`, which keeps the new color. Color multiplies texture and material colors. The global `setShade` still applies to 3D models only.

Only the bare names above select built-in shapes, ignoring ASCII case. File paths such as `cube.obj`, `circle.png` and `assets/cube.glb` use the file loaders. For a file named exactly `cube` or `circle` in the working directory, pass `./cube` or `./circle`.

## Load models and textures

Use `loadModel()` after `start()`. Its first argument keeps the name `obj` for compatibility and accepts any supported model path. The filename extension selects the importer. For Blender, export a GLB with UVs and base color textures to keep the scene in one file.

```python
scene = be.loadModel("assets/room.glb")
car = be.loadModel(obj="assets/car.fbx", texture="paint.dds")
sign = be.loadModel("assets/sign.obj", transparent=True)
poster = be.loadModel(texture="poster.webp")
icon = be.loadHud("icon.ktx2", pos=(16, 16))
```

Each call returns one model or HUD. Draw it with `.render()`. The model's position, scale and rotation affect all of its parts together.

| Model | Geometry and color |
| --- | --- |
| OBJ + MTL | Native OBJ reader. Supports `mtllib`, `usemtl`, `map_Kd`, `Kd`, `d` and `Tr`. Place the MTL and images alongside the model or in subdirectories. |
| glTF 2.0 / GLB | Mesh instances, node and skeletal animation, texture coordinates, base color factors and images. External buffers, data URIs and embedded GLB images are supported. |
| FBX / COLLADA (.dae) / 3DS | Triangle geometry, node transforms, diffuse images and animation channels when supplied by the importer. |
| PLY / STL | Triangle geometry. PLY can supply UVs for an explicit texture. STL has no standard UV channel. |

Assimp imports the non-OBJ formats. The engine uses positions, texture coordinates and triangle indices. It retains node hierarchies, animation channels and skin bindings. Vertex colors and automatic import of additional PBR material channels are limited. Assign GGX and optional packed ORM maps using `setPBR()`. Export plain meshes without Draco compression. If an asset appears too large or small, set the model's `scale` to match its units.

### Texture selection

- With no explicit texture, each material uses its own base color or diffuse texture if available. The engine shares repeated images within the model and draws material ranges from a single vertex and index buffer.
- Passing `texture=` replaces the imported color and texture for every part. An image needs UV coordinates. Use `transparent=True` to enable alpha blending and material opacity.
- Keep automatically referenced files inside the model directory or its subdirectories. A texture path supplied directly to Python is relative to the game's working directory or absolute.
- A missing optional image leaves the model visible with its color. Invalid geometry, HUD images and standalone plane textures raise `RuntimeError`.

### Supported texture files

| Format | Supported data |
| --- | --- |
| PNG | Grayscale, RGB, indexed, grayscale with alpha and RGBA, including interlaced images |
| JPEG | Grayscale and RGB/YCbCr, baseline and progressive |
| BMP | Uncompressed 24-bit and 32-bit RGB |
| TGA | 24-bit and 32-bit true color, uncompressed or RLE |
| WebP | Static, lossy or lossless, including alpha |
| DDS | Legacy or DX10 header, common 8-bit uncompressed channels and BC1–BC7 blocks, including DXT1, DXT3 and DXT5 |
| KTX / KTX2 | Little-endian 2D textures with common unsigned 8-bit channels or BC blocks. No Basis Universal, supercompression, ASTC or ETC. |
| Radiance HDR | Y-major RGBE data, flat or scanline RLE. Converted to 8-bit sRGB for display. |

`loadModel` and `loadHud` share the same RGBA8 pipeline. For DDS and KTX, the engine decodes the largest 2D mip level on the CPU. Cube maps, arrays and volume textures are unsupported. BC4 and BC5 use unsigned channels. HDR and BC6H lose values outside the display range. This build does not provide HDR lighting. The maximum encoded image size is 256 MiB. A decoded image can contain up to 67,108,864 pixels, subject to the OpenGL driver limit per dimension.

## Play sounds

`loadSound(path)` decodes a WAV, AIFF, MP3, FLAC or Ogg Vorbis file and returns a reusable `Sound`. Use a string path. The engine accepts mono and stereo audio. Call `playSound(sound, volume=1.0, loop=False)` once per trigger. It starts a new playback immediately and returns a `Playback` handle. Changing a Python variable alone has no effect on a playing sound. Pass its new value to `setSoundVolume`.

```python
import tre as be

be.start(960, 540, "Sound test")
music = be.loadSound("music.ogg")
click = be.loadSound("click.wav")
volume = 0.5
track = be.playSound(music, volume=volume, loop=True)

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("space"):
        be.playSound(click)
    if be.keyPressed("p"):
        be.pauseSound(track)
    if be.keyPressed("r"):
        be.resumeSound(track)
    if be.keyPressed("up"):
        volume = min(1, volume + 0.1)
        be.setSoundVolume(track, volume)
    if be.keyPressed("down"):
        volume = max(0, volume - 0.1)
        be.setSoundVolume(track, volume)
    be.flip()

be.quit()
```

Use a `Playback` to control one instance or pass the `Sound` to control all its current instances. Future plays always use the volume passed to `playSound`. All volumes must be finite numbers from `0.0` (silent) to `1.0` (full level).

| Function | Effect |
| --- | --- |
| `setSoundVolume(target, volume)` | Change the level during playback or while paused. |
| `pauseSound(target)`, `resumeSound(target)` | Freeze and continue from the same sample. |
| `stopSound(target)` | End playback. A new play starts at the beginning. |
| `isSoundPlaying(target)`, `isSoundPaused(target)` | Check whether any matching instance is playing or paused, respectively. |
| `setMasterVolume(volume)`, `getMasterVolume()` | Set or read the multiplier applied to all sounds. The default is 1.0. |
| `stopAllSounds()` | Stop all playing and paused instances. |
| `sound.duration()`, `sound.unload()` | Read the length in seconds, or stop all copies and release this sound's PCM data. |

The SDL2 output opens on the first play. Loading and playback also work without a window. The mixer runs independently of `flip()` and supports up to 64 simultaneous instances, including paused ones. A further play raises `RuntimeError` until a channel becomes free. Completed handles cannot affect subsequent plays. `quit()` closes the device, stops all playback and resets master volume. Loaded sounds remain reusable until unloaded or released.

Files are decoded into memory at their original sample rate. The limits per sound are 128 MiB encoded and 256 MiB of float PCM. For example, a stereo track at 48 kHz uses about 22 MiB per minute. The mixer converts to 48 kHz stereo and clips the sum to the output range. Source audio at 48 kHz skips interpolation. Muted sounds still advance and finish on schedule. Lower the master volume when layering many loud sounds. Ogg Opus, AAC and streaming are outside this build.

### Spatial audio

Attach a sound to an individual model, including a copy created with `clone()` or `repeat()`. The camera is the listener. Start each sound once. The engine updates its direction and level at `flip()`, including while the model is off screen or follows another model.

```python
import tre as be

be.start(960, 540)
speaker = be.loadModel("sphere")
tone = be.loadSound("../Demos/V0.25/spatial_demo.wav")
voice = speaker.playSound(tone, 0.65, loop=True, minDistance=2, maxDistance=15)

while be.running() and not be.keyPressed("escape"):
    direction = be.keyDown("d") - be.keyDown("a")
    speaker.move(x=direction * 3, perSecond=True)
    speaker.render()
    be.flip()

be.quit()
```

For the full example, run [spatial_audio_demo.py](../Demos/V0.25/spatial_audio_demo.py) with [spatial_demo.wav](../Demos/V0.25/spatial_demo.wav) in the same directory. Use W and S to change distance, A and D to turn, Space to pause or resume and R to reset. Headphones make the left and right channels easy to compare.

| Call | Effect |
| --- | --- |
| `be.playSound(tone, source=speaker)` | Plays once on the model. Equivalent to `speaker.playSound(tone)`. Each call returns an independent `Playback`. |
| `be.playSound(tone, source=(4, 1, -3))` | Plays at a fixed world position. |
| `be.setSoundSource(voice, speaker, minDistance=2, maxDistance=15)` | Moves an existing playback to the model without seeking or resuming it. |
| `be.setSoundSource(voice, speaker.pos())` | Leaves it at the model's current XYZ point with the default distance range. |
| `be.setSoundSource(voice, None)` | Restores ordinary stereo for this playback. |

- `minDistance` defaults to 1 world unit and `maxDistance` to 50. Each play or retarget sets its own range. Use finite values with `0 <= minDistance < maxDistance`. The distance multiplier stays at 1 inside the inner radius and decreases linearly to 0 at the outer radius. At and beyond that radius, the playback continues silently and still occupies a mixer slot. Volume and master volume remain independent multipliers.
- The engine uses the full XYZ distance and the listener's right axis for equal-power stereo panning. A sound directly ahead, behind, above, below or at the camera is centered. Spatial stereo clips mix down to a mono point source before panning. The mixer smooths direction and distance changes over one output buffer. This mode does not simulate occlusion or headphone HRTFs.
- Keep the source model alive. Unloading or releasing it stops its attached playbacks, including paused loops. Copies start without sounds. Changing a source affects just one live `Playback`. Reassigning a stopped or finished playback raises `RuntimeError`.
- With multiple windows, select the listener window with `useWindow()` before `flip()`. All windows share one stereo output. With no source, music, interface sounds and existing video audio retain their normal stereo playback.

## Benchmark

For the new optimizations, run `python -ISB tests/performance_benchmark.py` on a desktop OpenGL 3.3 installation. This benchmark compares fresh and retained ray scenes, one and four CPU workers, image readback and GPU texture output, light culling, and adaptive reconstruction at 960×540. It warms up each path and reports the median and 95th percentile with explicit GPU synchronization confined to the benchmark.

Run the same script twice from this directory, with identical hardware, driver, power profile and Python version. The optional argument selects a different folder of binaries. Run each command in a fresh process.

```bash
python3.12 -ISB tests/benchmark.py "../V0.20 (宇宙ステーションのレベル7)/Compilations"
python3.12 -ISB tests/benchmark.py
```

Each case warms up for 10 iterations and reports the median and 95th percentile of the following 55 measurements in milliseconds. Lower is faster. The submission and simulation cases include static and mixed worlds in 3D and, where supported, 2D, with `flip()` outside the timer. They use thread CPU time on Linux and a high-resolution wall clock on Windows. The last case times the complete animated scene with 4,000 instances, a moving camera, a 288 × 180 render target, a 512 × 512 shadow map and `flip()`. It explicitly waits for rendering to finish for this test only. Compare each case separately, as a reduction in submission time does not guarantee the same reduction in frame time.

## API checks and diagnostics

[REFERENCE.md](REFERENCE.md) combines the two API tables with signatures from the compiled Python module. Edit the behavior in [the base API](../API.md) or [the V0.32 API](API.md). Update return shapes for Python helpers in [tools/reference.py](tools/reference.py). From this directory run `python -ISB tools/reference.py` to regenerate the file. Use `python -ISB tools/reference.py --check` to compare without rewriting it.

Run `python -ISB tests/documentation.py` with a display and a recent SDL2 to check the [input catalog](docs/INPUT.md) and execute the runnable examples in both guides. The test simulates short key presses and mouse clicks. Device support still depends on the driver and hardware.

Run [tests/api.py](tests/api.py) to exercise each public function and method in a valid state. The test compares the names it actually called against the live Python module, so a new binding requires a test. [tests/diagnostics.py](tests/diagnostics.py) passes an unexpected keyword to every entry, checks the reported function and argument, and tests selected invalid values, resource states and recovery paths. Each method counts once across its overloads.

Argument errors include the TRE function name, accepted signatures and received types. Native validation errors keep their Python exception class. The build prepares a private copy of the dispatcher from the pinned nanobind version. It leaves the installed package unchanged. The additional checks run on error paths.

CI exercises CPython 3.11 through 3.15 on Windows and Linux x64. Automated Windows graphics tests use Mesa. Audio tests use SDL dummy or file output. Physical GPU selection, display switching across adapters and speaker output need separate hardware tests. Put FFmpeg and ffprobe on PATH for the video and full API tests.

## Masks, cuts and frame recording

```python
# Use a HUD shape as a live mask source.
target = be.createRenderTarget(256, 256)
target.capture(mask_hud.render, transparent=True)
image_hud.mask(target, mode="alpha")
# Remove with image_hud.mask(None).

positive, negative = model.slicePlane((0, 0, 0), (1, 0, 0))
if positive is not None:
    positive.exportOBJ("positive.obj")

w, h, data = be.captureFrame()
w, h, data = be.cropImage(w, h, data, 0, 0, 32, 32)
be.saveImage("crop.png", w, h, data)

# Explicitly call append once per chosen frame, before flip.
recorder = be.recordVideo("scene.mp4", fps=30, maxSeconds=10)
# recorder.append()  # while drawing
# recorder.finish()  # encode after capturing
# recorder.cancel()  # discard instead
```

Masks cover the complete local HUD rectangle. Transparent targets are HUD-only and reject 3D geometry or camera effects. Plane cutting uses local coordinates and does not cap the open cut or support skinned meshes. The recorder requires FFmpeg/FFprobe and exports **silent TRE frames**, not the system desktop or microphone. FPS is the playback speed, not an automatic capture scheduler. For an existing PCM byte buffer, `saveWave(path, pcm, sampleRate=44100, channels=1, sampleWidth=2)` exports an integer WAV without synthesizing sound.

## Cross-layer composition

```python
canvas = be.createRenderTarget(640, 360)
canvas.composite([background, objects, overlay],
                 opacities=[1, 0.7, 1],
                 masks=[None, silhouette, None])
```

Each layer is a reusable texture source stretched to the target dimensions. Ordered bottom-to-top straight-alpha composition is handled on the GPU, with optional per-layer mask/inversion. This is an actual 2D layer compositor; transparent capture of arbitrary 3D geometry is not implied.

## Extract and inspect .tre projects

```python
be.extractProject("MyGame.tre", "ExtractedGame")
print(be.projectInfo("MyGame.tre")["files"])
```

Inspect without running the project using the local tool:

```sh
python3 -I tools/project_tool.py inspect MyGame.tre
python3 -I tools/project_tool.py preview MyGame.tre assets/logo.png
python3 -I tools/project_tool.py extract MyGame.tre ExtractedGame
python3 -I tools/project_tool.py gui MyGame.tre
```

The extracted directory must be new; files are verified before the final
atomic publish. The GUI needs Tk and a graphical display; previews are bounded
and never execute scripts. See [project format and inspector](tools/PROJECT_FORMAT.md).
Explicitly run trusted entries only with the separate project runner.

## Independent cameras, HUD shaders and GPU texture formats

```python
target = be.createRenderTarget(480, 270)
view = target.camera()
view.pos(0, 2, 8)
view.rotation(0, 0)
view.fov(75)
target.capture(draw_scene)
hud = be.loadHud(target, pos=(0,0))

hud.shader("vec4 hudColor(vec4 color, vec2 uv, vec4 params){return vec4(color.rgb * params.x, color.a);}", (0.8,0,0,0))
transition = be.createSurfaceTransition(target, pos=(40,40), size=(240,135), depth=3)
transition.render(0.5)
print(be.gpuCapabilities())
print(be.textureFormats())
```

The target camera is independently persistent. Configure its handle outside capture; inside a callback, use the usual `be.camera`. HUD color functions receive local normalized UV and straight RGBA; masks apply after the function. Surface transitions convert flat camera-parallel representations and do not replace arbitrary meshes. Use `createTexture(width,height,pixels,format=...)` when explicit GPU precision matters. BC1/BC3 accept already encoded blocks only on supporting drivers. Higher texture precision does not imply HDR output. GPU capability data reports actual OpenGL context characteristics, not a guarantee of every engine feature.

## Export and open a project archive (.tre)

```python
be.packProject("MyGame", "MyGame.tre", entry="main.py")
print(be.projectInfo("MyGame.tre")["entry"])
with be.openProject("MyGame.tre") as project:
    be.start(960,540)
    try:
        model = be.loadModel(project.asset("assets/model.obj"))
        model.render()
        be.flip()
    finally:
        be.quit()
```

All selected-directory regular files are packed in one portable archive; choose a clean project folder without private credentials or unrelated builds. Paths between assets are preserved. Opening verifies the archive and temporarily extracts it behind the API; it never executes scripts. Keep the handle open while the engine streams media. Save progress outside the temporary directory. See the [format specification and security limits](tools/PROJECT_FORMAT.md).

## Volumes, reflections, liquid surfaces and deformation

```python
reflection = be.createRenderTarget(640,360)
reflection.captureReflection((0,0,0), (0,0,1), draw_scene)
water = be.createLiquidSurface(size=(12,12), grid=(65,65))
water.splash(0,0, strength=2, radius=1)
water.step(be.deltaTime())
water.render()
be.renderVolume((0,4,-10), size=(8,3,8), density=.5, noise=.7, steps=48)
model.deformWave(.1, frequency=2, phase=45)
```

Reflection captures use actual mirrored camera geometry; render only objects on the reflected side, and map the texture with screen-aligned projection as needed. Volume integration stops at the scene depth and is rendered after opaque geometry and before HUD. Height-field waves are not full-fluid simulation; use `water.height(x,z)` for interactions. Static model deformation retains material and UVs, and `resetDeformation()` restores the pre-effect mesh. It rejects skinned/animated geometry and assigned LODs.

## Per-voice audio effects

```python
voice = be.playSound(sound, loop=True)
be.setSoundPitch(voice, 1.25)
be.setSoundDistortion(voice, 0.35)
```

Pitch changes playback speed; it is not independent time stretching. Saturation is applied before spatial gain and pan. Reset either setting to its default (1.0 or 0.0) without restarting the sound. See [audio mixer effects](tools/AUDIO_EFFECTS.md).

## Explicit local audio input

```python
devices = be.audioInputDevices()
capture = be.openAudioInput(sampleRate=44100, channels=1, sampleWidth=2)
try:
    capture.start()  # only after the player explicitly enables recording
    # During gameplay, drain capture.read() regularly to avoid overflow.
    capture.stop()
    pcm = capture.read()
    if pcm:
        be.saveWave("recorded.wav", pcm, sampleRate=44100, channels=1, sampleWidth=2)
finally:
    capture.close()
```

The engine opens paused and does not save/upload anything automatically. Device support and OS permissions vary; CI uses the synthetic SDL dummy driver, not a physical microphone. The bounded buffer drops new frames rather than overwriting older queued data; inspect `dropped()` and drain promptly.

## Batched ray queries

```python
rays = [((0,5,z), (0,-1,0), 10) for z in range(20)]
hits = be.raycastBatch(rays)
```

The results match individual raycast calls: each is None or
(model,distance,hitPosition). The batch validates all rays first and refreshes
the world snapshot once, avoiding repeated broadphase preparation. Specify a
default mask or a fourth value per ray. Use the
[matched benchmark](tools/comparison/tre_raycast_batch.py) to measure the
actual public API on your machine.

## Combine captured video and audio

Use `be.muxMedia("silent.mp4", "capture.wav", "gameplay.mp4")` to replace
the first video's sound track with an explicitly selected audio file. Default
`fit="video"` preserves video duration, padding or trimming audio; use
`fit="shortest"` to stop at the shorter track. Local FFmpeg/FFprobe are required.
No automatic microphone or camera recording is performed.

## Explicit local camera frames

```python
camera_input = be.openCameraInput("/dev/video0", (640,480), fps=30)
try:
    camera_input.start()  # only after player permission
    frame = camera_input.read()
    if frame is not None:
        w,h,rgba = frame
        texture = be.createImage(w,h,rgba)
finally:
    camera_input.close()
```

Linux uses an explicit V4L2 character-device path; Windows takes one local DirectShow video device name. Requires installed FFmpeg with the matching backend and OS camera permission. Maximum size 1920×1080, FPS 60, session 300 seconds and one pending frame. The engine does not access a camera until start, capture audio, record, upload, or stream automatically. Keep one handle alive as required; close it when finished. Tests use synthetic local FFmpeg frames; physical cameras remain unverified.

## Render without presenting a window

```python
be.startOffscreen(640, 360, driver="offscreen")  # Linux explicit SDL offscreen
try:
    model = be.loadModel("cube", color=(0,255,0), lit=False)
    model.render()
    be.screenshot("render.png")
finally:
    be.quit()
```

Use driver=None for a hidden native context on Windows/Linux. Offscreen flip does not swap or display. The graphics driver must support a usable context; the SDL offscreen backend on Linux can operate without DISPLAY where available. Window presentation and pointer capture operations are rejected. See [wheel packaging](tools/WHEELS.md) for optional development installs and [Android cross-smoke](tools/android/CROSS_SMOKE.md) for separately verified platform milestones.

## Browser export (WebGL2 target)

The [WebGL2 native build](tools/web-experiment/README.md) compiles TRE as a
CPython/WebAssembly extension. The [local exporter](tools/web-export/README.md)
produces a ready-to-serve directory from a trusted project folder or verified
.tre with a pinned Pyodide runtime and matching wheel. It never executes a
project while packaging. Games expose a nonblocking `frame()` callback.
Real Chromium tests cover 3D/HUD, keyboard/touch, GLTF/GLB, JPEG/WebP/PNG,
JPEG capture, WAV WebAudio, r8/rg8/rgb8/rgba8 raw texture pixels, cooperative
FPS caps, project pack/extract and IndexedDB persistence/reload with explicit
quota and denial recovery. This is a verified browser target subset, not
desktop parity. Native threads, FFmpeg/device capture, advanced formats
and OS-only operations are unsupported where documented. Browser save
durability requires successful sync; concurrent tabs are not supported.
No site is deployed automatically.

## Android APK, AAB and XAPK export

The [Android local exporter](tools/android/PORTABILITY.md) uses the supplied
toolchain and runtimes, native SDL Activity and verified .tre project. It
supports debug, unsigned and explicit release signing; no private keys are
bundled. x86_64 Android API24 was tested on the emulator; ARM64 is cross-built,
signed and 16 KiB aligned, not certified on a physical device. GLES3.0 is a
limited profile. Dual builds choose GLES 3.0 or 3.2 at launch. Older kernels may
not provide atomic no-overwrite rename for project files/directories; errors
are explicit and do not weaken the guarantee. Native FFmpeg/device operations
remain platform-limited. The launcher requests a fresh process after EGL loss. See [native video, camera and recovery](tools/COMPATIBILITY.md#android).

The separate [XAPK v2 tool](tools/android/XAPK.md) packs a signed, self-contained
APK, validates metadata/signatures and extracts the original byte-for-byte.
Tested with independently parsed TRE x86_64 and ARM64 APKs and Android package
manager installation of the extracted x86 APK. Multi-split and commercial
installer acceptance are not claimed. No public store upload is performed.

## Optional multiplayer and application storage

The [TRE multiplayer guide](tools/networking/README.md) covers self-hosting,
matchmaking by mode, region and skill, per-room controls, mutual TLS, compressed
snapshots and automatic 2D and 3D physics synchronization. Run the
[host and client demo](tools/networking/physics_demo.py) in two processes.
Desktop builds embed the authoritative transport. Use `tre.startServer` and `tre.connect` directly or use the tools below for standalone hosting.

[Application storage and diagnostics](tools/SYSTEM_HELPERS.md) are desktop
APIs for app-scoped safe relative file operations and non-identifying CPU,
RAM and current graphics information. Operations are bounded and overwrite
is explicit. Not a security sandbox or a substitute for system administration;
Android/Web storage paths are explicitly capability-limited.

## Opt-in ray tracing

[Render live ray-traced textures](docs/REALTIME.md) with an animated camera,
static and animated models, transparency, shadow transmission and reflections.
For submaterial textures, normal maps and GGX/ORM, use the [hybrid OpenGL path](docs/REALTIME.md#global-ray-tracing).
Use OpenGL 3.3, Vulkan KHR ray queries or a required RTX device. The [CPU renderer](tools/graphics-feasibility/CPU_RAYTRACE.md)
remains the default for image export. Ordinary raster scenes are unchanged.

## Local documentation preview

Follow the [local preview instructions](tools/site/README.md) to browse the V0.32 landing page from a checkout.

## Optional portable Mesa driver (Windows)

For games targeting systems with a missing suitable graphics driver,
the [desktop packager](tools/PACKAGING.md) can bundle a **developer-supplied,
curated, redistributable** Mesa x64 runtime and its notices. The packaged
launcher exposes the absolute local loader in TRE_PACKAGED_MESA so a game can
explicitly select it with setGPU("mesa", path=...). It never installs a driver
globally, downloads a runtime, or changes the normal GPU if the option is not
used. Verify the specific redistribution rights; no universal hardware
compatibility is promised. Linux may use the system Mesa driver/offscreen
backend if available. The [portable Mesa staging helper](tools/mesa-portable/README.md)
verifies frozen official MSYS2 UCRT64 package signatures/hashes, stages the
required PE dependency closure with notices and source provenance, and was
validated with a real packaged Windows game selecting bundle-local llvmpipe.
Follow the documented corresponding-source and redistribution obligations;
no driver package is published automatically.

## Build

Run `Build.sh` or `Build.ps1` inside `V0.32 (Stella Octangula V2)`. Both use [BuildChecks.py](cmake/BuildChecks.py) to validate 64-bit CPython with the GIL, verify the imported modules and regenerate `Compilations/SHA256SUMS`. A local rebuild includes existing binaries for both platforms in that file. The scripts require nanobind 3.1.0 for the custom error dispatcher. CMake fetches FreeType 2.15.0 from a pinned commit for both platforms. On Linux, `bash Build.sh --help` lists the interpreter arguments.

### Windows x64

Use Visual Studio 2022 with Desktop development with C++, a Windows SDK, CMake 3.26+, Git, PowerShell 7, NASM and x64 CPython 3.11 and 3.12 including their development headers. Put NASM on PATH for JPEG SIMD acceleration. From the version directory, run

```powershell
py -3.12 -m pip install nanobind==3.1.0
./Build.ps1
py -3.12 -ISB smoke.py --events
py -3.12 -ISB tests/diagnostics.py
py -3.12 -ISB tests/api.py
py -3.12 -ISB tests/media.py
```

Use `./Build.ps1 -Python311 "C:\Python311\python.exe" -Python312 "C:\Python312\python.exe"` to select specific interpreters. The first build downloads the SDL2 SDK and pinned sources for Assimp, zlib, WebP, TurboJPEG and the audio decoders. Subsequent builds reuse the native dependencies under `.build/`. The two modules, SDL2 runtime and checksums go into `Compilations/`.

### Linux x86_64

Use a compiler with C++17 floating-point `std::from_chars`, CMake 3.26+, pkg-config, CPython 3.11 and 3.12 with headers, SDL2, OpenGL, zlib, Assimp 5.2 or newer, libwebp and the TurboJPEG development files. Install the native development packages for your distribution.

- Fedora — `sudo dnf install gcc-c++ cmake pkgconf-pkg-config SDL2-devel mesa-libGL-devel zlib-ng-compat-devel turbojpeg-devel assimp-devel libwebp-devel`
- Debian or Ubuntu — `sudo apt install build-essential cmake pkg-config libsdl2-dev libgl-dev zlib1g-dev libturbojpeg0-dev libassimp-dev libwebp-dev`

The first configure downloads the four pinned [dr_libs](https://github.com/mackron/dr_libs) and [stb_vorbis](https://github.com/nothings/stb) source files to `.build/audio-codecs/`. CMake verifies their SHA-256 checksums. For an offline build, cache those files in that directory and pass an existing FreeType source tree to CMake with `FETCHCONTENT_SOURCE_DIR_TRE_FREETYPE`. Both Python modules include the audio decoders. Games require no additional audio libraries beyond SDL2.

From the V0.32 directory, run the following with both Python interpreters available.

```bash
python3.12 -m pip install nanobind==3.1.0
bash Build.sh
python3.12 -I -S smoke.py
python3.12 -I -S tests/formats.py
python3.12 -I -S tests/primitives.py
python3.12 -I -S tests/physics.py
python3.12 -I -S tests/animation.py
python3.12 -I -S tests/rendering.py
python3.12 -I -S tests/regressions.py
python3.12 -I -S tests/audio.py
python3.12 -I -S tests/diagnostics.py
python3.12 -I -S tests/api.py
python3.12 -I -S tests/media.py
```

You can also pass two interpreter paths to `bash Build.sh /path/to/python3.11 /path/to/python3.12`. The builder checks which file each available interpreter loads with Python site packages disabled. Use a graphical session for the rendering test, or run `xvfb-run -a python3.12 -I -S smoke.py --events` with Mesa and Xvfb for the automated input checks.

The audio test opens a small window and captures SDL output to a temporary file. It checks spatial direction, distance, independent emitters, pause continuity, channel reuse and cleanup. Use a display or Xvfb on Linux. CI also generates five short tone fixtures with FFmpeg for the decoder tests. Standalone sounds use the embedded decoders. Streamed video also requires FFmpeg and ffprobe at runtime.

Local builds normally link the system Assimp, WebP and TurboJPEG shared libraries. Install their matching runtimes when distributing those builds. The [portable Linux workflow](../.github/workflows/stella-v2-portable.yml) builds position-independent archives of Assimp 6.0.6, the libwebp 1.6.0 decoder and libjpeg-turbo 3.2.2 into both modules. It checks that the resulting binaries can run without these shared libraries. The BC decoder is the unmodified [bcdec 0.985](https://github.com/iOrange/bcdec/tree/80859ed3b7afb1c527a2a99d70c61457bea72d0c) header.

This software is based in part on the work of the Independent JPEG Group. See [third-party notices](Compilations/THIRD_PARTY_NOTICES.txt).

### Optional reconstruction

```python
import tre as be
be.start(1280,720)
be.setResolution(640,360)  # render at lower internal resolution
be.setUpscaling("adaptive", sharpness=0.25)
# normal running/render/flip loop remains unchanged
```

The adaptive filter uses local edge contrast. Temporal mode adds motion estimation and history on top of this spatial filter. Both use original GPU shaders. The display pass includes the final HUD. `captureFrame()` still returns the internal resolution. Reset with `setUpscaling()`.

For individual RGBA8 textures, the caller owns each pair of full images at equal input size.

```python
large = be.upscaleTexture(current, 1920, 1080, "temporal", previous=previous)
mid = be.interpolateFrames(previous, current, t=.5, mode="flow")
```

`upscaleTexture` accepts a previous real frame at input resolution. Omit it after a cut for a spatial result. `interpolateFrames` returns an intermediate texture, leaving presentation to the caller. It supports `blend`, `guarded`, `flow`, `pyramid` and `cascade`. The `hybrid` mode needs desktop window data. Set `cut=True` to copy the current image across a discontinuity. In `flow` mode, optional `motion=(dx,dy)` seeds the local search. Positive Y points down for textures and up for window framebuffers. The search uses 6 × 6 blocks with a radius of 15 source pixels per axis around the initial displacement, then refines to quarter pixels. In `blend` and `guarded`, the motion parameter sets a single displacement for the whole image.

## License and history

Stella Octangula V2 builds on [V0.31 · Hana V2](../V0.31%20%28Hana%20V2%29/README.md). The engine code and documentation use the MIT License. This means personal, educational and commercial use, modification and redistribution are permitted. Include the copyright and license notice with copies or substantial portions of the engine, and preserve applicable third-party notices. Third-party dependencies and assets retain their own licenses. Games made with the engine are not required to use MIT.
