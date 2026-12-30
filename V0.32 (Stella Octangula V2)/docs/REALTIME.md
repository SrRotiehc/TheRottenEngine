# Live ray tracing in V0.32 · Stella Octangula V2

[API](../API.md#performance-controls) · [Runnable scene](../tools/graphics-feasibility/realtime.py) · [Português](GUIA.pt-BR.md#ray-tracing-e-multiplayer)

Global ray tracing uses the normal draw loop. For a separate immutable snapshot, use `createRayScene`. Both paths trace triangles outside the camera frustum so a mirror can show objects behind the viewer. Raster is the startup default. Use the updated desktop module from [Compilations](../Compilations/) for your Python version and architecture.

## Global ray tracing

Try [Ball](../tools/graphics-feasibility/ball.py) with `python tools/graphics-feasibility/ball.py` and the module on `PYTHONPATH` as described below. Press R to switch renderer, L to move and recolor the sun, WASD to move, Space to jump and F11 for fullscreen.

```python
import tre as be

be.start(960, 540, "Global rays", True)
try:
    be.camera.pos(0, 3, 6)
    be.camera.pitch(23)
    floor = be.loadModel("plane", scale=7, rotation=(90, 0, 0))
    ball = be.loadModel("sphere", pos=(0, 0.5, 0), color=(255, 110, 55))
    floor.reflectivity(.3)
    rt = True
    be.setRayTracing(rt)
    while be.running() and not be.keyPressed("Escape"):
        if be.keyPressed("R"):
            rt = not rt
            be.setRayTracing(rt)
        floor.render()
        ball.render()
        be.flip()
finally:
    be.quit()
```

- Call `setRayTracing` after startup, before the first 3D submission of the frame. It affects desktop game windows until disabled or quit. An independent render target capture retains its own raster pass. Draw world objects together, then ordinary HUD and text. An immediate HUD, `renderScene()` or a window switch ends the batch. Each ray batch replaces scene color. Set `windowColor` for the background. Draw HUD overlays after the scene.
- The defaults are `backend="auto"`, native view resolution, `bounces=1` and `reflectivity=.2`. Use `backend="rtx"` to require an NVIDIA RTX device for compatible scenes. Use `width=1280` alone for a proportionate grid or both dimensions for a fixed grid. The result fills the view. Set `reflectivity=0` for diffuse materials. A model can override the default with `model.reflectivity(.3)` and restore it with `model.reflectivity(-1)`. No model registration is needed.
- The queued transforms, tints, opacity, lighting flags and mirror weights are sampled at draw time. Animated poses are materialized on the CPU when global rays are active. Rigid physics objects, groups and ordinary instance lists work within the scene limits below. A mixed batch with an unsupported texture, shader material, LOD, billboard, distance-only shadow caster, large instance stream, wireframe or excess geometry uses raster for the whole batch to preserve depth and visibility. Check `tre.rayTracingInfo()["fallback"]` after `flip()` or `renderScene()`. This reports the last batch. Shader or device errors for an explicitly requested backend are raised.
- An RGB edit updates material records. Rigid motion refits OpenGL BVH bounds or updates Vulkan instances. A mesh change may rebuild geometry. Camera motion and lights reuse it.
- `mode="strict"` supports simple materials. Use `mode="hybrid"` for up to four combinations of texture, sampler and cutoff, including separate diffuse textures per material range, tangent-space normal maps and packed RGB occlusion/roughness/metallic textures. The desktop OpenGL shader supports 32 sets of emission, gloss, specular and GGX parameters. Use `transparent=False` or `model.alphaMode("cutout", .5)`. Continuous texture alpha is unsupported. The optional mirror weight is attenuated by roughness and metallic response. The RT result uses RGBA8. The HDR target and tone mapping preserve highlights from the raster path. Check `textureSlots` and `surfaceSlots` in `rayTracingInfo()`. Auto selects OpenGL for these materials, explicit Vulkan and RTX use raster fallback for incompatible submissions.
- The optional `transfer="pbo"` stages Vulkan color through two alternating unpack buffers. The default `"direct"` sends mapped host memory to GL. The current frame is displayed in either mode. Compare both paths on an actual GPU via `python tools/benchmark_display.py --transfer vulkan`. Watch `waitMs`, `readbackMs` (staging only) and `uploadMs` alongside total time. The CPU-side call times can overlap asynchronous device work.
- `rayTracingInfo()` counts changed model ranges in `geometryUpdates`, new ray launches in `dispatches` and reused color images in `cacheHits`. Disabling resets these counters. Use [the benchmark](../tools/graphics-feasibility/bench_global.py) with and without `--manual` on the same machine. It measures a moving ball, a moving camera and a fixed scene using synchronized readback. It includes the cost of that readback.

### Ball measurements

These are software OpenGL results on Mesa llvmpipe (LLVM 19.1.7, four worker threads). They measure the cost of this example on one test host. An RTX laptop needs its own measurements. Both versions used one bounce, a mirror weight of 0.2 for each model, the same scene lighting, a native ray grid and synchronous RGBA readback. The baseline recreated the snapshot every frame, including when the camera alone moved. The new version used the global switch. Each number is the median of three run medians in milliseconds, after eight warm-up frames per case.

| Resolution | Measured frames per run | Motion | [Previous snapshot loop](https://github.com/SrRotiehc/TheRottenEngine/commit/b506dc9c5cee2bbd3d66542e6b1fe2c2e79cbd93) | [Global RT](https://github.com/SrRotiehc/TheRottenEngine/commit/bd77e05e2060c6e0ddfd16ef4225fdb998d41b3e) |
| --- | ---: | --- | ---: | ---: |
| 1280 × 720 | 45 | Ball and tracking camera | 22.95 | 14.56 |
| 1280 × 720 | 45 | Camera only | 26.14 | 14.45 |
| 1280 × 720 | 45 | Still | 27.27 | 3.54 |
| 1920 × 1080 | 30 | Ball and tracking camera | 59.74 | 32.68 |
| 1920 × 1080 | 30 | Camera only | 62.37 | 33.17 |
| 1920 × 1080 | 30 | Still | 52.54 | 8.62 |

Run `python tools/graphics-feasibility/bench_global.py --width 1920 --frames 30 --backend gpu`. To compare versions, use the same script with the previous build on `PYTHONPATH` and add `--manual`. With the same build on both sides this measures just the change in API usage. The still case benefits from image reuse. Moving objects still require GPU acceleration updates.

## Try the demo

From `V0.32 (Stella Octangula V2)` on Linux, run the following commands. On Windows PowerShell set `$env:PYTHONPATH = "$PWD\Compilations"` and use `python` instead of `python3`. On ARM64 use `Compilations/arm64`.

```sh
export PYTHONPATH="$PWD/Compilations"
python3 tools/graphics-feasibility/realtime.py
python3 tools/graphics-feasibility/realtime.py --fullscreen --backend rtx
python3 tools/graphics-feasibility/realtime.py --width 1280 --height 720
```

The demo pans behind a blue pane, a reflective ball and a floor. Resize the window or press F11 to switch to desktop fullscreen. The title and terminal show the backend, device, ray dimensions and view dimensions. Press 1 to follow the view, 2 for a width of 640 or 3 for 1280. The height follows the view aspect. Escape quits. Use `--frames 120` for a fixed run. If the second command fails, check your GPU driver and try `--backend gpu`.

## A live view

```python
import tre

tre.start(960, 540, "Ray scene", True)
try:
    tre.setFPS(60)
    glass = tre.loadModel("plane", pos=(-0.5, 0, 1), scale=(1.5, 3, 1),
                          color=(50, 175, 250), transparent=True, lit=False)
    glass.opacity(0.35)
    ball = tre.loadSphere(radius=1, color=(255, 155, 75))
    scene = tre.createRayScene([glass, ball], reflectivities=[0.05, 0.2])
    width = None
    while tre.running() and not tre.keyPressed("Escape"):
        x, y, z = tre.camera.pos()
        dx = tre.keyDown("D") - tre.keyDown("A")
        tre.camera.pos(x + dx * 2 * tre.deltaTime(), y, z)
        if tre.keyPressed("1"):
            width = None
        if tre.keyPressed("2"):
            width = 640
        scene.renderTexture(width=width, present=True, background=(22, 30, 42))
        # Draw menus or text here.
        tre.flip()
finally:
    tre.quit()
```

The first call prepares the acceleration structures. Each later call refreshes the camera, including roll, zoom and shake, plus the chosen light and background. The static snapshot keeps its own geometry. Recreate it after a mesh or material edit, object motion, pose or world-origin change. A previous scene expires on `quit()`. Rendering several large scenes in alternation can rebuild the single cached GPU geometry. Release old frame references to allow render target reuse.

## Shared lighting

Both renderers read the same settings. Set them before the first model in a batch. Color filters and ordinary camera grading run after the global ray pass. The ray image only contains color, so depth-dependent focus, fog or depth compositing do not have a ray depth buffer. Raster shadow-map size, filtering and indirect bounce settings remain specific to the raster implementation.

| Call | Effect |
| --- | --- |
| `tre.lighting.sunColor((255, 180, 90))` | Directional light RGB, 0–255 per channel |
| `tre.lighting.skyColor((100, 160, 255))` and `tre.lighting.groundColor((120, 90, 80))` | Upper and lower ambient RGB |
| `tre.lighting.intensity(1.4)` and `tre.lighting.ambient(.4)` | Sun intensity 0–32 and ambient multiplier 0–8 |
| `tre.lighting.shadows(True)` and `tre.lighting.shadowStrength(.85)` | Directional shadow enable and strength 0–1 |
| `tre.lighting.specular(.2)` and `tre.lighting.shininess(48)` | Highlight strength 0–8 and exponent 1–512 |
| `tre.lighting.exposure(1)` | Lighting multiplier 0–16 before display conversion |

Set the sun once with `tre.lighting.direction(x, y, z)`, `tre.lighting.fromModel(source, target)` or `sun_direction` in `lighting.txt`. The direction points from the surface toward the sun in world space. The CPU, OpenGL and Vulkan renderers read the current settings on each call, even for an existing `RayScene`. They share sun color, intensity, sky and ground ambient, exposure, specular settings, shadow strength and the global lighting switch.

- To switch between raster and ray rendering, leave `lightDirection`, `ambient` and `shadows` unset. Remove any fixed direction from older examples. A per-call `lightDirection` still selects the previous neutral directional shading with a default ambient of 0.2. It leaves the scene settings intact.
- An explicit `ambient` in [0, 1] supplies a flat fill for this call. `shadows=False` disables sun shadows for this call.
- Point lights and spotlights use the same emitter registry, camera-relative positions, local offsets, cone angles, colors, power, radius, culling and light limit as the forward renderer. Keep the source model alive. Moving a lamp, toggling it or calling `removeLight()` updates lighting without rebuilding geometry. If the lamp mesh is part of the ray snapshot, recreate the snapshot to change its visible geometry.
- Light positions match across modes. The raster pass uses a filtered shadow map and can add an indirect bounce. Ray tracing tests triangle visibility and supports reflected and transmitted rays. Local lights contribute direct lighting without their own shadow maps.

## Resolution and presentation

Use `scene.renderTexture(present=True)` in the game loop to fill the current view. This replaces a separate `loadHud`, `texture` and `render` sequence. Call `tre.flip()` once after drawing any overlays. The default grid follows `tre.resolution()` on every frame, including window resizes, fullscreen transitions and changes of active window. Normally this is the drawable size in pixels. A manual `tre.setResolution(w, h)` or dynamic resolution changes the whole view, including the HUD. Call `tre.setResolution()` before drawing to return to the native drawable.

| Call | Ray grid | Display |
| --- | --- | --- |
| `scene.renderTexture(present=True)` | Current view | Fills the view |
| `scene.renderTexture(width=1280, present=True)` | Height follows the view aspect, rounded to a pixel | Fills the view |
| `scene.renderTexture(960, 540, present=True)` | Fixed 960 × 540 | Uses the view aspect for the camera, even in a tall window |
| `scene.renderTexture(192, 108)` | Fixed 192 × 108 | Texture only, suitable for a preview |

All calls return a `TextureSource`. Use `.size()` on the result to inspect its actual dimensions. A single `height` also works. Omit both dimensions or pass `None` to restore automatic sizing. Set only the ray dimensions to reduce ray cost while keeping the HUD sharp. With `present=True`, the returned texture is projected for the view and can look distorted if reused at another aspect ratio.

Older scripts with `renderTexture(640, 360)` still request that exact grid. Remove the numbers to get native sampling. If a custom HUD is needed for filters, keep `present=False` and update both `panel.texture(frame)` and `panel.size(tre.resolution())` when the view changes. A fixed HUD created once with the old size can leave most of a fullscreen window empty.

## Choosing a backend

| `backend` | Rendering path | Behavior |
| --- | --- | --- |
| `"auto"` | Prefer a Vulkan ray query adapter, prioritizing NVIDIA RTX, then OpenGL 3.3 | Default for `scene.renderTexture`. A failed Vulkan request selects OpenGL for subsequent automatic frames in that session. CPU Vulkan devices are skipped. |
| `"rtx"` | NVIDIA device reporting RTX and supporting the required Vulkan features | Strict. Raises `RuntimeError` if no qualifying adapter or loader is available. |
| `"vulkan"` | Vulkan 1.2 with KHR acceleration structures and ray queries | Strict. May use a software Vulkan driver when explicitly requested. |
| `"gpu"` | OpenGL 3.3 fragment shader with a stackless bounding volume hierarchy | Direct texture output in the active GL context. Works with compatible software GL as well. No RT cores required. |
| `"cpu"` | CPU BVH | Default for `scene.render` and `tre.raytraceImage`. For texture output use another backend. |

`scene.backend` and `scene.device` are read-only strings populated by rendering. `tre.gpuName()` describes the OpenGL presentation device, which can differ from the Vulkan compute device. `tre.setGPU` configures presentation. When the engine's compatibility profile is active, the legacy single-image `tre.raytraceImage(..., backend="gpu")` can substitute a CPU image on unsupported settings. Explicit RTX requests do not silently change backends.

The global Vulkan implementation retains a BLAS per unique mesh and builds an instance TLAS, then runs a compute shader using `VK_KHR_ray_query`. It waits for a fence, reads the result through host-visible memory and uploads it into an OpenGL texture. This is a synchronous transfer, so a low-resolution direct GL texture can be faster. Measure both paths on the target device. No specific frame rate is guaranteed. If native rendering is too slow, try `width=1280` or disable shadows. On a 1920 × 1080 display that width traces 1280 × 720, about 44% of the native pixel count.

## Materials and limits

The restrictions below describe explicit snapshots and strict global mode. For textured surfaces, see [hybrid global rendering](#global-ray-tracing).

- Use untextured models in their current pose, including modular spheres and imported meshes without texture maps. Set `model.opacity(a)` with `0 ≤ a ≤ 1`. The effective alpha multiplies material-range alpha. `transparent=True` alone leaves a fully opaque color at 1.
- Alpha is applied at each surface. A single 50% pane transmits half the light. The two sides of a closed 50% shell transmit about one quarter. Shadow rays attenuate through up to eight surfaces. Reflected and transmitted rays share a budget of 24 intersections per primary sample. Use `reflectivities` for the mirror fraction of the surface color. This model does not simulate refractive glass.
- Output RGBA has opaque alpha after compositing with `background`. This pass uses the scene sun, ambient fill, local lights, optional sun shadows and mirror bounces. Textures, alpha cutouts, additive blending, LOD, billboards, normal maps and custom raster materials are outside this pass. Draw menus and other HUD elements afterwards.
- A snapshot holds up to 512 models, 600,000 vertices and 200,000 triangles. Dimensions must be positive. GPU modes support up to 8192 per side and 16,777,216 pixels in total, subject to device limits. This includes 2560 × 1440, 3440 × 1440 and 3840 × 2160. They use one sample and 0–2 bounces. CPU images retain the limits of 2048 per side and 2,097,152 primary samples. Camera-relative GPU coordinates and far depth are limited to 1,000,000. [CPU rendering](../tools/graphics-feasibility/CPU_RAYTRACE.md) supports supersampling and three bounces.
- The GPU paths target Linux and Windows desktop. Android GLES and experimental WebGL builds do not enable them.

## Build and verification

The desktop CMake build fetches pinned Vulkan headers and embeds `src/RayQuery.spv`. Vulkan is loaded at runtime only on request. To build without Vulkan, configure CMake with `-DTRE_VULKAN_RAYS=OFF`. Shader maintainers can regenerate the binary using `python3 tools/ray_shader.py` on Linux with `libshaderc.so.1`. Both variants use `src/RayShader.h`.

The [Vulkan checks in the V0.32 workflow](../../.github/workflows/stella-v2.yml) validate SPIR-V and run pixel tests on Lavapipe with validation layers. A software run verifies the query path and output, while physical RTX throughput and driver behavior require a hardware run. Use `--backend rtx` and check the reported adapter on that machine.
