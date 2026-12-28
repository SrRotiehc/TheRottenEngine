# Live ray tracing in Hana

[API](../API.md#performance-controls) · [Runnable scene](../tools/graphics-feasibility/realtime.py) · [Português](GUIA.pt-BR.md#ray-tracing-e-multiplayer)

Use `createRayScene` for a camera that moves through a static environment. This pass follows actual rays through triangles, including objects outside the raster camera's field of view. It is optional. Regular `render()` calls still use the rasterizer. Use the updated desktop module from [Compilations](../Compilations/) for your Python version and architecture.

## Try the demo

From the Hana directory on Linux, run the following commands. On Windows PowerShell set `$env:PYTHONPATH = "$PWD\Compilations"` and use `python` instead of `python3`. On ARM64 use `Compilations/arm64`.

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

The first call prepares the acceleration structures. Each later call refreshes the camera, including roll, zoom and shake, plus the chosen light and background. The static snapshot keeps its own geometry. Recreate it after a mesh or material edit, object motion or world-origin change. A previous scene expires on `quit()`. Rendering several large scenes in alternation can rebuild the single cached GPU geometry. Release old frame references to allow render target reuse.

## Shared lighting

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

The Vulkan implementation builds a triangle BLAS and an instance TLAS, then runs a compute shader using `VK_KHR_ray_query`. It waits for a fence, reads the result through host-visible memory and uploads it into an OpenGL texture. This is a synchronous transfer, so a low-resolution direct GL texture can be faster. Measure both paths on the target device. No specific frame rate is guaranteed. If native rendering is too slow, try `width=1280` or disable shadows. On a 1920 × 1080 display that width traces 1280 × 720, about 44% of the native pixel count.

## Materials and limits

- Use static untextured models, including modular spheres and imported meshes without texture maps. Set `model.opacity(a)` with `0 ≤ a ≤ 1`. The effective alpha multiplies material-range alpha. `transparent=True` alone leaves a fully opaque color at 1.
- Alpha is applied at each surface. A single 50% pane transmits half the light. The two sides of a closed 50% shell transmit about one quarter. Shadow rays attenuate through up to eight surfaces. Reflected and transmitted rays share a budget of 24 intersections per primary sample. Use `reflectivities` for the mirror fraction of the surface color. This model does not simulate refractive glass.
- Output RGBA has opaque alpha after compositing with `background`. This pass uses the scene sun, ambient fill, local lights, optional sun shadows and mirror bounces. Textures, alpha cutouts, additive blending, animation, LOD, billboards, normal maps and custom raster materials are outside this pass. Draw menus and other HUD elements afterwards.
- A snapshot holds up to 512 models, 600,000 vertices and 200,000 triangles. Dimensions must be positive. GPU modes support up to 8192 per side and 16,777,216 pixels in total, subject to device limits. This includes 2560 × 1440, 3440 × 1440 and 3840 × 2160. They use one sample and 0–2 bounces. CPU images retain the limits of 2048 per side and 2,097,152 primary samples. Camera-relative GPU coordinates and far depth are limited to 1,000,000. [CPU rendering](../tools/graphics-feasibility/CPU_RAYTRACE.md) supports supersampling and three bounces.
- The GPU paths target Linux and Windows desktop. Android GLES and experimental WebGL builds do not enable them.

## Build and verification

The desktop CMake build fetches pinned Vulkan headers and embeds `src/RayQuery.spv`. Vulkan is loaded at runtime only on request. To build without Vulkan, configure CMake with `-DTRE_VULKAN_RAYS=OFF`. Shader maintainers can regenerate the binary using `python3 tools/ray_shader.py` on Linux with `libshaderc.so.1`. Both variants use `src/RayShader.h`.

The [Vulkan workflow](../../.github/workflows/hana-ray.yml) validates SPIR-V and runs pixel tests on Lavapipe with validation layers. A software run verifies the query path and output, while physical RTX throughput and driver behavior require a hardware run. Use `--backend rtx` and check the reported adapter on that machine.
