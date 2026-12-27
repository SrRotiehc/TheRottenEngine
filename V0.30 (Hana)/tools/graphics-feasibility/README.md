# Advanced rendering research (possible V0.35)

**Status:** a read-only Vulkan feature probe plus a verified demonstration
of the spatial image scaling already provided by TRE. No Vulkan renderer,
ray-traced effect, temporal upscaler, vendor SDK integration or frame
generation is implemented. This directory does not affect TRE's native
build or default OpenGL path.

## Reproduce the hardware capability check

With a current Vulkan SDK/header package installed, build the probe:

```sh
cc -std=c11 -Wall -Wextra vulkan_probe.c -ldl -o vulkan_probe
./vulkan_probe
```

On Windows, from a Developer Command Prompt with Vulkan SDK headers
available:

```bat
cl /std:c11 /W4 /I"%VULKAN_SDK%\Include" vulkan_probe.c
vulkan_probe.exe
```

It dynamically loads the OS Vulkan loader, reports its version, creates a
minimal instance, enumerates physical devices, and queries real device
properties, extensions, queue families, memory heaps, and features for
compute, buffer device address, acceleration structures, ray queries,
ray-tracing pipelines, float16, timeline semaphores, synchronization2 and
dynamic rendering. It does **not** create a logical device, surface,
swapchain, submit commands, change drivers, or run a GPU workload. Extension
advertisement alone does not imply feature support; the probe prints both.
Device-local heap size is not available/free VRAM. A compute-only family is
not proof of independent asynchronous hardware execution. Swapchain
extension presence is not proof a specific window surface can present.

Run on each actual target system. In the development cloud, the genuine
output was:

```
loader_api=1.4.309
VULKAN_PROBE status=instance_creation_failed vk_result=-9
```

`-9` is `VK_ERROR_INCOMPATIBLE_DRIVER`; this environment has a Vulkan
loader but no usable ICD/device configuration exposed. No hardware Vulkan
features are verified by this result. It says nothing about a user's GPU.
The probe was compiled locally with Khronos headers from an existing SDK,
using C11 and warnings treated as errors. Windows compilation and positive
physical-device enumeration still need testing on appropriate hardware.

Exit codes: 0 = completed enumeration (possibly zero devices); 2 = loader
unavailable/invalid; 3 = instance or physical-device enumeration failed;
4 = partial query. Do not treat nonzero status as a benchmark or infer
unsupported hardware from a missing driver.

## Reproduce existing spatial presentation

Run from this directory with TRE's desktop compilation available:

```sh
python spatial_probe.py
```

A 32x16 internal render is displayed in a 128x64 window, a 4x linear/16x
pixel-count ratio. The fixture is a caller-created red/blue image with a
sharp boundary. The script reads the actual front-buffer row from TRE after
presenting, checks both sides and compares nearest vs linear filtering.
Requires a readable desktop GL front buffer and 1:1 window/drawable sizes;
platforms where this is unavailable report inconclusive or a readback
failure, not manufactured pixels.

Measured locally on software OpenGL:

| Mode | Pixels with both red and blue at the edge |
|---|---:|
| Nearest | 0 |
| Linear | 4 |

Linear edge colors included (223,0,32), (159,0,96), (96,0,159) and
(32,0,223); nearest preserved sharp colors. Renderer was llvmpipe LLVM
19.1.7. This demonstrates actual bilinear spatial interpolation, not
detail reconstruction or speedup. On a large real scene, reducing internal
resolution can reduce fragment-shading work; it does not guarantee frame
rate gains when CPU, geometry, shadow rendering, sync or presentation is
the bottleneck.

An existing API example for a 1920x1080 window:

```python
import tre as be
be.start(1920, 1080)
be.setResolution(1280, 720)
be.setSmoothing(True)  # linear final scale; False uses nearest sampling
# Draw at the internal resolution as usual.
# be.setResolution() restores automatic drawable-sized rendering.
```

In current Hana, this also changes HUD coordinates and input mapping to the
internal pixel grid. A production temporal upscaler should reconstruct
world color at the display resolution first, then draw native-resolution
HUD/text, instead of upscaling the entire UI with the scene. This probe does
not measure frame pacing, latency, or support for named vendor technology.

## Feasibility and order of implementation

### Current renderer

Hana uses an SDL/OpenGL rendering context and GLSL 330 shaders. Its
`RenderTarget::Scene` contains RGBA8 color and 24-bit depth; the presentation
path is a scaled framebuffer blit. It already has raster materials,
instancing, skins, shadow maps, screen effects, and independent render
targets. The current scene does not produce a complete per-pixel motion
vector buffer, jitter sequence, disocclusion metadata or reprojectable
temporal history. The CPU physics raycast and reflected offscreen camera
are **not** graphics ray tracing.

### 1. Optional Vulkan compute/graphics backend first

Keep OpenGL as the default. Start an independent test harness, not a
full in-place renderer rewrite.

- Enumerate a genuine Vulkan device, validate required queues and features,
  query surface presentation support, then create a device and swapchain
  under validation layers.
- Render and read back a deterministic triangle, then a compute-written
  image; compare exact pixel and resize/recovery behavior.
- Introduce explicit per-frame resource lifetimes, descriptor bindings,
  memory allocation, image transitions and synchronization. Translation of
  TRE material and draw state should be tested against the OpenGL raster
  backend, with CPU-only and unsupported-device fallback.
- Measure CPU submit, GPU timestamps, and actual presentation before
  enabling optional effects. Preserve Linux/Windows and Python ABI
  compatibility. Android/Web require separate backend capability decisions.

### 2. A genuine ray-traced shadow (prefer first RT milestone)

On compatible hardware, build BLAS geometry from existing indexed mesh
data and a TLAS of instances, preserving transforms and visibility.
Implement a ray-query shadow pass first rather than immediately undertaking
a full path tracer. This exercises real acceleration-structure traversal
with a simple scene and retains the raster renderer for primary visibility.

Verify extension **and** queried feature support for acceleration structure,
buffer device address and ray query; include required dependency and format
checks when the logical device is created. Ray tracing pipeline features
are separate from ray-query support. Khronos describes the required
[ray tracing stages and acceleration structures](https://docs.vulkan.org/guide/latest/extensions/ray_tracing.html)
and provides a [ray-query implementation example](https://docs.vulkan.org/samples/latest/samples/extensions/ray_queries/README.html).

Acceptance: one deterministic known geometry produces correct shadow pixels;
compare against a CPU geometric reference. Then verify moving and instanced
objects, deformed/skinned geometry, rebuild/refit lifetimes, alpha cutouts,
resource budget and real measured GPU cost. Implement safe fallback on
software or unsupported devices. This is still not a global illumination
or path tracing implementation; later reflection/GI and denoising work
must have its own tests and budget.

### 3. Temporal upscaling (before generated frames)

A real temporal reconstruction pipeline needs correctly aligned current
low-resolution color/depth, motion vectors from **previous and current**
camera/object/instance/skinning state, projection jitter and reset rules,
history, exposure/color-space metadata, and special treatment for
transparency, particles and disocclusion. Render the final HUD separately
at output resolution. Verify camera cuts, changing render resolution,
window resizing, animation, fast motion and history invalidation.

AMD's official [FSR super-resolution integration guide](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-upscaler/)
documents depth, motion vectors, jitter and reactive masks. These data are
not replaceable with a simple blurred or enlarged framebuffer. A custom
basic temporal antialiasing/reconstruction experiment could validate the
inputs before selecting any vendor SDK; do not brand it FSR or DLSS.

### 4. Frame generation (last, opt-in)

Correct temporal inputs are prerequisites. Generate one intermediate
prediction between genuine rendered frames and present it via a suitable
swapchain/pacing integration. Generated frames do not advance simulation,
physics, input sampling, or game time. Expose real render FPS and presented
FPS separately; a higher presented count alone is not lower latency.

AMD documents [FSR frame interpolation](https://gpuopen.com/manuals/fsr_sdk/techniques/frame-interpolation/)
and its [swapchain implementation](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/Kits/FidelityFX/docs/techniques/frame-interpolation-swap-chain.md).
NVIDIA documents [DLSS Frame Generation](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS_G.md).
These integrations are not drop-in replacements for OpenGL's final blit.
Verify exact platform, hardware and official SDK feature queries before
enabling anything; never assume all GPUs that can upscale can generate
frames, or that all devices that support compute can trace hardware rays.

## SDK and redistribution review

TRE's freeware license does not automatically license third-party SDKs or
runtime binaries. AMD's [FSR SDK overview](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/Kits/FidelityFX/docs/getting-started/index.md)
describes MIT-licensed SDK source and DirectX 12/Vulkan integration; the
[third-party notice file](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/3rdpartynotice.md)
and the distribution's exact binary terms still need review. Pin the
specific SDK version and its hardware/API matrix before development. Newer
algorithms can have different hardware requirements than older ones.

NVIDIA's [Streamline integration repository](https://github.com/NVIDIA-RTX/Streamline)
describes separate feature DLL distribution and signing requirements. Its
[NGX/RTX SDK license](https://github.com/NVIDIA-RTX/Streamline/blob/main/external/ngx-sdk/license.txt)
governs use of the NVIDIA SDKs and cannot be replaced by TRE's freeware
terms. Review redistribution, notices, signing, runtime delivery and
required notifications with the project owner before shipping any SDK or
DLL. No third-party SDK, license acceptance, distribution or download is
part of this proof.

## Benchmark/acceptance matrix

Use identical deterministic scenes and camera paths, fixed simulation tick,
same display resolution, output quality and present mode. Run warmups,
multiple interleaved A/B blocks, fixed power profile; record actual GPU,
driver, OS/compositor and refresh rate. Test physical hardware (including
the developer's discrete and integrated GPU separately), Linux/Windows,
and unsupported/software fallback. Record:

- real render FPS and frame-generation presentation FPS separately;
- CPU submit, GPU timestamp and present wait (p50/p95/p99), memory/VRAM;
- click-to-photon latency using a hardware/external display measurement
  where available; otherwise label measured CPU/input-to-submit timings
  as proxies, never end-to-end latency;
- image differences against native-resolution and known-correct reference:
  static edges, animation, disocclusion, particles, HUD ghosting and
  camera-cut/resizing sequences;
- dropped/repeated/generated frames and display pacing under load, at
  different base render rates and refresh rates, with frame generation off
  as the baseline;
- actual fallback and cleanup when device features, SDK, surface or
  resources are unavailable.

Only claim the effect when real image/output tests, feature queries and
timing data pass on the supported platform. No RT/upscaling performance or
frame-generation latency results exist from the Vulkan-unavailable cloud
probe.

### Experimental desktop GLSL triangle ray tracing

`tre.raytraceImage(models, width, height, backend="gpu", ...)` is an explicitly
opt-in alternative to the CPU BVH renderer. The existing model snapshot is
shared: real opaque static untextured triangle geometry is transformed to
camera-relative coordinates, including material colors, transformed normals and
per-model reflectivity. A desktop GLSL 3.3 fullscreen draw performs **primary
triangle ray tests, shadow ray tests and mirror reflection rays** from the actual
scene geometry, not the raster depth buffer. Image readback returns top-down
RGBA bytes; no normal raster frame is rendered or advanced. This implementation
is brute-force, not GPU BVH/hardware RT, and is not intended for real-time scenes.
It has explicit 128-triangle, 512-pixel side, single-sample, two-reflection-bounce,
16 million worst-case triangle-test limits and camera-relative coordinate/far
depth ≤ 1,000,000. CPU remains the default and is preferred for larger scenes.
Both require a started TRE graphics context. GPU is rejected on experimental
Android GLES and WebGL. No texture/animation/alpha/PBR support or hardware RTX
claims.

Windows uses TRE's existing SDL-resolved GL dispatch for all commands, including
the selected Mesa driver. The GPU path allocates private temporary program, VAO,
texture data and output framebuffer and restores FBO, viewport, shader, VAO,
active texture/sampler, blend/depth/etc., and pixel pack/unpack state. It
deliberately makes a synchronous image and may stall; it does not install a
persistent alternate renderer or alter global render settings.

Two independent synthetic proofs on Linux Mesa:

```sh
LIBGL_ALWAYS_SOFTWARE=1 MESA_GL_VERSION_OVERRIDE=3.3 python3 tools/graphics-feasibility/ray_gpu_probe.py
c++ -std=c++17 -O2 -Isrc tools/graphics-feasibility/ray_gpu_native.cpp -l:libEGL.so.1 -l:libGL.so.1 -o /tmp/tre-gpu-ray-native
LIBGL_ALWAYS_SOFTWARE=1 MESA_GL_VERSION_OVERRIDE=3.3 /tmp/tre-gpu-ray-native
```

Both executed successfully on Mesa 25.0.7 llvmpipe, desktop OpenGL 3.3 core.
Pixels for diffuse illumination and an off-axis shadow blocker were 195 and 51;
a mirror revealed a red triangle behind the camera. Disabling shadows or
reflection bounces changes those exact pixels. The second proof compiles the
actual C++ GPU backend header, runs a real GL target/readback, tests later GL
state restoration, and requires no installed GL development headers. It provides
the small dispatch table using the system GL and EGL libraries; this is not a
full nanobind/SDL build. The desktop extension regression test
`tests/raytrace_gpu.py` is included for native Linux/Windows CI. Full extension
build/test and real dedicated-GPU measurement are pending.
