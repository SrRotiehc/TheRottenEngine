# Live ray tracing in Hana

[API](../API.md#performance-controls) · [Runnable scene](../tools/graphics-feasibility/realtime.py) · [Português](GUIA.pt-BR.md#ray-tracing-e-multiplayer)

Use `createRayScene` for a camera that moves through a static environment. This pass follows actual rays through triangles, including objects outside the raster camera's field of view. It is optional. Regular `render()` calls still use the rasterizer. Use the updated desktop module from [Compilations](../Compilations/) for your Python version and architecture.

## Try the demo

From the Hana directory on Linux, run the following commands. On Windows PowerShell set `$env:PYTHONPATH = "$PWD\Compilations"` and use `python` instead of `python3`. On ARM64 use `Compilations/arm64`.

```sh
export PYTHONPATH="$PWD/Compilations"
python3 tools/graphics-feasibility/realtime.py --backend auto --width 640
python3 tools/graphics-feasibility/realtime.py --backend rtx --width 960
```

The demo pans behind a blue pane, a reflective ball and a floor. The title displays the actual backend, device and internal dimensions. Press Escape to quit. Use `--frames 120` for a fixed run. If the second command fails, check your GPU driver and try `--backend gpu`.

## A live view

```python
import tre

tre.start(960, 540, "Ray scene")
try:
    tre.setFPS(60)
    glass = tre.loadModel("plane", pos=(-0.5, 0, 1), scale=(1.5, 3, 1),
                          color=(50, 175, 250), transparent=True, lit=False)
    glass.opacity(0.35)
    ball = tre.loadSphere(radius=1, color=(255, 155, 75))
    scene = tre.createRayScene([glass, ball], reflectivities=[0.05, 0.2])
    panel = None
    while tre.running() and not tre.keyPressed("Escape"):
        x, y, z = tre.camera.pos()
        dx = tre.keyDown("D") - tre.keyDown("A")
        tre.camera.pos(x + dx * 2 * tre.deltaTime(), y, z)
        frame = scene.renderTexture(640, 360, backend="auto",
                                    background=(22, 30, 42), bounces=1)
        if panel is None:
            print(scene.backend, scene.device)
            panel = tre.loadHud(frame, size=tre.resolution(), transparent=False)
        else:
            panel.texture(frame)
        panel.render()
        tre.flip()
finally:
    tre.quit()
```

The first call prepares the acceleration structures. Each later call refreshes the camera, including roll, zoom and shake, plus the chosen light and background. The static snapshot keeps its own geometry. Recreate it after a mesh or material edit, object motion or world-origin change. A previous scene expires on `quit()`. Rendering several large scenes in alternation can rebuild the single cached GPU geometry. Release old frame references to allow render target reuse.

## Choosing a backend

| `backend` | Rendering path | Behavior |
| --- | --- | --- |
| `"auto"` | Prefer a Vulkan ray query adapter, prioritizing NVIDIA RTX, then OpenGL 3.3 | Default for `scene.renderTexture`. A failed Vulkan request selects OpenGL for subsequent automatic frames in that session. CPU Vulkan devices are skipped. |
| `"rtx"` | NVIDIA device reporting RTX and supporting the required Vulkan features | Strict. Raises `RuntimeError` if no qualifying adapter or loader is available. |
| `"vulkan"` | Vulkan 1.2 with KHR acceleration structures and ray queries | Strict. May use a software Vulkan driver when explicitly requested. |
| `"gpu"` | OpenGL 3.3 fragment shader with a stackless bounding volume hierarchy | Direct texture output in the active GL context. Works with compatible software GL as well. No RT cores required. |
| `"cpu"` | CPU BVH | Default for `scene.render` and `tre.raytraceImage`. For texture output use another backend. |

`scene.backend` and `scene.device` are read-only strings populated by rendering. `tre.gpuName()` describes the OpenGL presentation device, which can differ from the Vulkan compute device. `tre.setGPU` configures presentation. When the engine's compatibility profile is active, the legacy single-image `tre.raytraceImage(..., backend="gpu")` can substitute a CPU image on unsupported settings. Explicit RTX requests do not silently change backends.

The Vulkan implementation builds a triangle BLAS and an instance TLAS, then runs a compute shader using `VK_KHR_ray_query`. It waits for a fence, reads the result through host-visible memory and uploads it into an OpenGL texture. This is a synchronous transfer, so a low-resolution direct GL texture can be faster. Measure both paths on the target device. No specific frame rate is guaranteed. Start at 640 × 360 with one bounce, lower the internal resolution or disable shadows if needed, and leave the HUD at display resolution.

## Materials and limits

- Use static untextured models, including modular spheres and imported meshes without texture maps. Set `model.opacity(a)` with `0 ≤ a ≤ 1`. The effective alpha multiplies material-range alpha. `transparent=True` alone leaves a fully opaque color at 1.
- Alpha is applied at each surface. A single 50% pane transmits half the light. The two sides of a closed 50% shell transmit about one quarter. Shadow rays attenuate through up to eight surfaces. Reflected and transmitted rays share a budget of 24 intersections per primary sample. Use `reflectivities` for the mirror fraction of the surface color. This model does not simulate refractive glass.
- Output RGBA has opaque alpha after compositing with `background`. This pass uses a single directional light, ambient fill, optional shadows and mirror bounces. Textures, alpha cutouts, additive blending, animation, LOD, billboards, normal maps and custom raster materials are outside this pass. Draw menus and other HUD elements afterwards.
- A snapshot holds up to 512 models, 600,000 vertices and 200,000 triangles. Image dimensions are positive and at most 2048 per side. Total primary samples are limited to 2,097,152, enough for 1920 × 1080 at one sample. GPU modes use one sample and 0–2 bounces. Camera-relative GPU coordinates and far depth are limited to 1,000,000. [CPU rendering](../tools/graphics-feasibility/CPU_RAYTRACE.md) supports supersampling and three bounces.
- The GPU paths target Linux and Windows desktop. Android GLES and experimental WebGL builds do not enable them.

## Build and verification

The desktop CMake build fetches pinned Vulkan headers and embeds `src/RayQuery.spv`. Vulkan is loaded at runtime only on request. To build without Vulkan, configure CMake with `-DTRE_VULKAN_RAYS=OFF`. Shader maintainers can regenerate the binary using `python3 tools/ray_shader.py` on Linux with `libshaderc.so.1`. Both variants use `src/RayShader.h`.

The [Vulkan workflow](../../.github/workflows/hana-ray.yml) validates SPIR-V and runs pixel tests on Lavapipe with validation layers. A software run verifies the query path and output, while physical RTX throughput and driver behavior require a hardware run. Use `--backend rtx` and check the reported adapter on that machine.
