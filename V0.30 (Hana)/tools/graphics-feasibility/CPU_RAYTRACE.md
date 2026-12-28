# Offline CPU ray tracing in Hana

```python
import tre as be

be.startOffscreen(320, 240)  # be.start(...) also works
be.camera.pos(0, 0, 5)
wall = be.loadModel("plane", pos=(0, 0, -2), scale=6, color=(120, 180, 255))
ball = be.loadModel("sphere", color=(230, 230, 230))
pixels = be.raytraceImage(
    [wall, ball], 320, 240,
    samples=4, bounces=1,
    reflectivities=[0, .5],
    background=(20, 30, 50),
)
be.saveImage("raytrace.png", *pixels)
be.quit()
```

To display the image within a normal TRE scene, use
`be.loadHud(be.createImage(*pixels), size=(320, 240)).render()` and then
`be.flip()`. The CPU call itself does not submit raster draws, change
lighting, advance physics, flip, or replace the current frame.

## Scope

This is real deterministic **CPU triangle ray tracing** (Whitted-style
direct diffuse illumination, directional hard shadows and ideal specular
mirror reflection). Every call reads the explicit models' current static
geometry, applies translation, rotation and nonuniform scale, handles
inverse-transpose vertex normals (flat if absent), and builds an AABB BVH.
Primary rays use the current camera perspective, roll, zoom, near/far
depth and camera-relative coordinates. The returned image is top-down
RGBA8 with opaque alpha; use existing image APIs to display/export it.

By default the CPU reads the [current sun and attached lights](../../docs/REALTIME.md#shared-lighting).
An explicit `lightDirection` selects the neutral sun for this call.
The vector points toward the sun. An explicit `ambient` supplies a flat fill. `shadows=False` disables occlusion, while each model's
`castShadow`, `receiveShadow` and `lighting` switches are otherwise
respected. `reflectivities` is an optional list of numbers in [0,1], one
per model, distinct from raster material specular settings. `bounces=0`
disables secondary reflections; at the last bounce the local diffuse
surface is returned. Scene lighting runs in linear RGB with display gamma 2.2.
The result uses normalized display RGB.

The input is deliberately limited to static opaque and translucent **untextured** meshes
(including transformed primitives and compatible imported static mesh
material colors). Opacity affects transmitted rays and shadows. Texture/normal maps, cutout materials,
animated/skinned meshes, explicit raster emission/specular, billboards
and LOD models are rejected instead of being misleadingly rendered.
Implicit GPU instances, HUDs, camera postprocessing, existing shadow maps,
raster view/distance culling of geometry and raster material
effects are not included. Supply each desired independent Model.
The camera clip planes apply to primary rays; secondary rays may hit
geometry outside the primary view. Models must already be loaded in an
active graphics context, including hidden offscreen mode. Nested
RenderTexture.capture() is rejected.

Limits: 512 models, 600,000 vertices, 200,000 triangles, relative geometry
within 1e9 units of the camera; width/height 1–2048, samples exactly
1/4/9/16, total primary samples ≤2,097,152, reflection bounces 0–3.
The renderer stops with an error if 100 million BVH/face tests are
exceeded, preventing pathological scenes from producing unbounded work.
The CPU phase releases the Python GIL after copying the native scene; no
Python or engine/GPU state is accessed in that phase.

For live textures, Vulkan ray queries and NVIDIA RTX use the
[desktop GPU guide](../../docs/REALTIME.md).
Use small dimensions and scene geometry first; the latency is dependent
on CPU, triangle distribution, samples, reflections and shadow rays.
