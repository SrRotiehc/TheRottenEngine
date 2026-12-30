# TheRottenEngine V0.32 · Stella Octangula V2

Published on [main](https://github.com/SrRotiehc/TheRottenEngine/pull/10) on 30 December 2026. [Downloads](Compilations/) · [Migration from Hana V2](docs/HANA_V2.pt-BR.md) · [Full reference](REFERENCE.md) · [Measurements](docs/MEDICOES_STELLA.pt-BR.md)

V0.32 retains all 540 public calls from V0.31 and adds 25 functions and 49 methods, bringing the total to 614. Existing games can keep their single-file loops. Install the matching V0.32 module and update [tre.pyi](tre.pyi) for editor completion.

## Scripts and projects

- [Script groups](docs/STELLA_V2.pt-BR.md) support relative imports, shared state, queued events, scene cleanup and opt-in reload. Modules can define `start`, `update`, `on_event`, `render`, `fixed_update` and `stop`. The fixed hook runs before each automatic 120 Hz simulation step.
- Use `restartScene()` to re-enter a scene, `restart()` to restart the game and `loadPrefab()` to spawn independent objects with their own state. See the [gameplay guide](docs/STELLA_GAMEPLAY.pt-BR.md).
- The [desktop packager](tools/PACKAGING.md) accepts `--scripts` to collect local dependencies. The [five-file example](tools/examples/scripts/) also runs from a trusted `.tre` archive.

## Frame generation and timing

- `setFrameInterpolation` accepts a keyword-only `multiplier` of 2, 3 or 4, including the real frame. With a positive FPS cap, the active window spaces presentations and skips late intermediate frames. Generated frames never run extra Python or physics updates.
- The [six display modes](README.md#frame-generation) include the existing `blend`, `guarded` and `flow`, three-scale bidirectional `pyramid`, `cascade` with a shared trajectory pass and experimental desktop `hybrid` with object motion, depth, optical flow and separate HUD composition.
- `renderStats()` reports real and total presentation rates, timing and skipped frames. Compare modes with the [benchmark](tools/benchmark_framegen.py). More intermediate frames require additional GPU time and can reduce the real frame rate.

## Interaction, lighting and materials

- [Mouse picking](tools/examples/picking/main.py) adds triangle queries and press, capture, drag and release handling for 3D models.
- Global [ray tracing](docs/REALTIME.md) follows animated poses. Hybrid OpenGL supports submaterial textures, cutouts, normal maps, emission, highlights and GGX/ORM. Check `rayTracingInfo()` for the active backend and raster fallback.
- The [desktop raster pipeline](docs/STELLA_3D_REDE.pt-BR.md) adds PBR and an RGBA16F HDR target with exposure and tone mapping to SDR. The ray tracing pass still outputs RGBA8. Optional effects include TAA, SSAO and SSR.

## Gameplay and assets

- [Gameplay tools](docs/STELLA_GAMEPLAY.pt-BR.md) add UI, translations, mixing, debug drawing, continuous collision detection, joints, navigation on triangle meshes, inverse kinematics and positional ragdolls. The guide lists the supported physics shapes and solver limits.
- Scene streaming, texture paging, light probes and shader caching help organize larger projects. Use the [API by topic](API.md#stella-gameplay) to check each system's scope.

## Multiplayer

- Desktop games can import `tre` in a [server script](tools/examples/multiplayer/server.py) and a [game script](tools/examples/multiplayer/game.py). `startServer()` and `connect()` expose state, inputs and server callbacks.
- Remote connections require [mutual TLS](docs/STELLA_3D_REDE.pt-BR.md). Optional `nat=True` requests a temporary NAT-PMP port mapping on compatible gateways. It does not provide a relay or guarantee a route through carrier-grade NAT.

# TheRottenEngine V0.31 · Hana V2

Published on `main` on 29 December 2026. [Portuguese migration notes](../V0.31%20%28Hana%20V2%29/docs/HANA_V2.pt-BR.md) · [Measurements](docs/MEDICOES_V2.pt-BR.md)

- Added opt-in `collider="mesh"` for 3D physics and scene queries. A local triangle BVH preserves holes and concave surfaces, tracks mesh edits and supports shared static geometry. Try `tools/examples/plataforma.py`.
- Updated spatial queries, per-window performance reporting and an atlas tool with edge padding.
- Added an action map, scoped scenes, bounded asset preloading, GPU warmup and adaptive physics playback.
- Added separate ray material updates, mesh acceleration reuse, OpenGL diffuse maps with cutouts and experimental Vulkan PBO uploads.
- Added nearest and four-tap spatial filtering, guarded temporal interpolation and separate intermediate swap timing.
- Added opt-in `temporal` upscaling and `flow` frame interpolation. A shared GPU motion field supports local movement in both directions. Per-window history resets on cuts, size changes and camera jumps.
- Added motion and temporal counters, pixel regression tests, a `--temporal` benchmark and U/F toggles in the ball example.
- Added four Python examples, a generated module stub, packaging checks, a layered tile map, editor history and benchmarks.
- The optional standalone 3D scene editor and 2D visual tile editor were subsequently removed from `main`; the programmable tilemap runtime remains available.

# TheRottenEngine V0.30 · Hana

Released on 27 December 2026. Hana follows [V0.25](../V0.25%20%28Black%20Rainbows%29/README.md). See the [guide](README.md), [new API](API.md) and [base reference](../API.md).

## Global ray tracing

- `setRayTracing(True)` routes normal model submissions through the desktop ray renderer, including rigid physics motion. `rayTracingInfo()` reports the last 3D batch. See [supported materials](docs/REALTIME.md#global-ray-tracing).
- Cache mesh reads, changed model ranges and the last matching ray image. Separate large surfaces in the OpenGL tree and stop shadow traversal on opaque hits. Reuse Vulkan buffers and submit both acceleration structure builds with the trace.
- Adjust sun, sky and ground colors, shadows, exposure and shininess through `lighting` in either renderer. Use `model.reflectivity()` for optional mirror weights.

## Lighting and gradual addition

- Raster and ray views now share the sun and live point lights and spotlights. Single-tap raster shadows keep their weight at texel boundaries. See [shared lighting](docs/REALTIME.md#shared-lighting).
- [`gradualAdd(amount, speed)`](API.md#tre-gradualadd) returns a reader for the total or the next increment, driven by simulation time.

## Live rays and multiplayer

- [Live ray textures](docs/REALTIME.md) now support static translucent surfaces, partial shadows, cached OpenGL BVH traversal and optional Vulkan KHR ray queries. Use `backend="rtx"` to require an NVIDIA RTX device.
- [Room hosting](tools/networking/HOSTING.md) adds matchmaking, room administration and host-authoritative 2D and 3D physics synchronization over the existing optional TCP transport. Original single-server clients remain supported.
- The original release and its desktop checksums stay pinned in [the snapshot index](VERSIONS.md). Use the updated compilations for GPU backend selection.

## V0.30 reference

- Browse all 511 public functions and methods in [one reference](REFERENCE.md), including return values, overloads and links to topic guides.
- Look up [keyboard names, mouse buttons, gamepad controls and touch gestures](docs/INPUT.md). Try the [Portuguese examples](docs/GUIA.pt-BR.md).
- Desktop packages include both x64 and ARM64 Windows and Linux modules. See [compatibility](tools/COMPATIBILITY.md) for hardware limits and Android deployment.

## Logic and lifecycle fixes

- Reject duplicate JSON keys on read and before replacing a save, including collisions after key conversion. Check literal asynchronous loads, texture maps, sprite sheets and AIFF paths during strict export.
- Cancel timers created during cleanup. Finish worker and native shutdown even when the scene callback raises, then propagate the error to the caller.
- Follow attached colliders during physics substeps. Give replacement bodies a fresh contact history. Use candidate layers consistently in all 3D volume and ray queries.
- Improve sphere and capsule ray intersections at long distances. Refresh automatic collider shapes on sphere edits and mesh replacement.
- Keep paused groups solid, evaluate reciprocal removal rules together and clear all removal targets with `rule()`. Keep counts and queries current when members unload.
- Project and unproject through the rendered camera by default. Pass `shake=False` for logical aiming. Preserve `lookAt()` on attached models as a local adjustment.
- Give manual render resolution precedence over dynamic scaling for the current window. Re-enable scaling with `setDynamicResolution(True)`.

## Compatibility update

- Add opt-in startup profiles, capabilities, safe areas and Android media requests.
- Supply native ARM64 targets and glibc 2.28 build tooling. Support SDL 2.0.16 for normal windows and reserve the newer hint API for explicit offscreen selection.
- Check assets before export. Support a relocatable Linux runtime, flexible CPython selection and app-local Windows CRT files.
- Build dual-ABI APK or AAB with alternate GLES profiles and recover lost Android contexts by restarting the process. Games must save and reload their own checkpoints.

## Performance update

- Local lights use camera clipping, influence-based selection and tiled masks. Select up to 32 lights.
- Adjust cache memory and entry limits. LRU eviction preserves hot entries. Modular spheres share geometry and app storage copies use bounded chunks.
- Save static ray scenes, parallelize CPU rows and render directly to GPU textures. Shader programs, geometry uploads and idle output buffers are reused.
- Adaptive reconstruction shares samples and bypasses sharpening at zero. Dynamic resolution and automatic intermediate presentation are separate opt-in settings.
- Batch inputs, decouple network and simulation rates, send smaller patches, compress snapshots and sample interpolated remote positions with the optional transport.
- Timing and eviction counters are documented in the [API](API.md#performance-controls).

## Rendering

- Static groups store transforms in per-cell GPU buffers. Camera and light passes share those buffers and test their own view volumes. Changes rebuild affected cells only.
- Control model distance, shadow distance, shadow filtering, LOD, asynchronous occlusion, billboarding and alpha modes. Opt into material sorting to group compatible opaque draws.
- Use an atlas and shared HUD sprites for related images. Group HUD elements for motion and shake. Explicit layers separate backgrounds, the world, HUD and overlay.
- Adjust lights directly, sample a direction from a model, and change defaults for new objects. The lighting API keeps reusable shadow contents when possible. Explicit file reloads still invalidate the map.
- Camera helpers expose local movement and projection. A floating-origin shift updates renderable and physics transforms together. Long-range shading delays logarithmic depth computation until after alpha rejection.

## Simulation and loading

- A native capsule controller adds walking, acceleration, braking, sliding, jump, step height, crouch and a slope limit. The solver caches unchanged static shapes and narrows the one-actor contact set before sorting.
- New spatial queries, collision masks and contact events support sensors. Spawnable groups share resources and reuse inactive model handles.
- The game clock supports pause and time scaling. Scene factories can reset game state without replacing the Python process. Audio and external media keep their own controls.
- Native 2D and 3D particle pools support wrapping, pivot rotation, bursts, continuous emission and changes over lifetime.
- Decoding jobs run on CPU workers. Asset caches cover images, meshes, fonts and sound. Camera, shadow, physics, texture and asynchronous GPU metrics supplement existing render statistics.
- The Python convenience functions ship inside the extension. The runtime still uses `import tre` or `import tre as be` with no external Python packages.

## Appearance, graphics and diagnostics

- Local model-attached point/spot lights, reusable textures, live material overrides, modular spheres and sprite-sheet animation.
- Real extruded font-outline geometry with `loadText3D()`; existing editable raster text stays unchanged.
- Explicit Mesa selection through `setGPU("mesa")`, with actual renderer verification rather than silent fallback.
- Stable error categories in `exc.tre_code` and traceback notes, preserving the existing Python exception classes and messages.
- Original Hana code and documentation use the MIT License; dependency and asset notices retain their original terms.

## Roadmap milestone 1

- Added two asset-free playable 2D and 3D examples (Catch the Light and Crystal Circuit).
- Fixed persistent instance cell membership after precision-losing origin shifts; rebase validates coordinates before committing and preserves unchanged GPU streams.
- Added atomic JSON/TXT save/load, connected controller IDs, normalized axes, held/pressed buttons, optional rumble and selected-window touch points.
- Expanded cross-platform regression tests and API documentation.

## Roadmap milestone 2

- Deterministic independent game RNG, state save/restore, vector math, easing/remap, seeded value noise and local diagnostic reports.
- Fast shared static mesh replacement with receiver transform/physics preserved.
- Exact HUD raycast2D, collision layers/masks and tests for circle/rotated box/sensors.
- Independent 2D/3D wind and optional linear drag on dynamic bodies and particles (disabled by default).
- Multi-touch pinch/pan/rotation deltas and explicit optional accelerometer/gyro device/controller APIs.

## Roadmap milestone 3 foundations

- Persistent offscreen render textures with independent view state, reusable for HUD and 3D surfaces.
- Current-frame pixel capture, PNG/JPEG export and raw RGBA texture creation.
- Extract selected static triangles as independent models and export OBJ geometry.
- Local FFmpeg editing/export with trim, pitch/volume, crop/resize.
- Local desktop packaging utility with a deterministic Linux .run and Windows embeddable-runtime staging.

## Validation

The native solver tests cover capsule contacts, rays, cones, masks, steps and ceiling clearance. The [Python audit](tests/api.py) exercises both versions of the API. The [rendering suite](tests/rendering.py) checks pixels, shadow reuse and transitions between persistent and streamed instance buffers. The [workload benchmark](tests/hana_benchmark.py) uses built-in geometry and requires no game assets.


## Roadmap milestone 3 continued

- HUD-local alpha/luminance masks, including live texture sources; HUD-only transparent render targets retain straight alpha.
- True static mesh plane clipping with interpolated attributes; cut surfaces remain open.
- In-memory RGBA image cropping and atomic integer PCM WAV writing.
- Bounded, explicit fixed-FPS recording of rendered TRE frames to silent MP4/WebM using installed FFmpeg.
- Windows x64 native Unicode launcher with bundled caller-supplied Python runtime, correct argument forwarding, asset cwd and exit status. The ZIP package is not a single-file installer.
- Fixed captureFrame for a window drawing directly to its drawable (no setResolution FBO).
- Added camera-origin precision regression for ordinary models, streamed instances and offscreen cameras at 2^40, with logical coordinates preserved.


## Roadmap milestone 3 extended

- Independent persistent RenderCamera handles, with position, rotations and field of view.
- Per-HUD GLSL 330 fragment color functions with four parameters and transactional compile.
- Native HUD and world-plane representations share a live texture using SurfaceTransition.
- Explicit sized GPU texture storage: R/RG/RGB/RGBA8, RGBA16/16F/32F, optional pre-encoded BC1/BC3.
- GPU capability report and core profile/limit validation; optional unavailable timers and occlusion queries fall back conservatively.
- Single-file .tre project archive: deterministic standard ZIP, versioned SHA-256 manifest, safe temporary opening and verified asset resolution, never automatically executes project scripts.


## Roadmap milestone 4 graphics and simulation

- Genuine planar-camera reflection capture and corrected reflection handedness.
- Depth-clipped bounded ray-marched procedural volumetric clouds.
- Native fixed-step liquid height fields with impulses, damping, sampled heights and mesh updates.
- Native static mesh wave/twist/bend deformation with analytic normals and independent reset.
- Explicit paused-by-default SDL audio input, bounded PCM ring, overflow diagnostics and release.
- Cached static collider geometry and BVH ray query acceleration with live transform validation, masks and original equal-hit ordering.
- Per-voice pitch/playback speed and soft saturation, preserving default native mixer fast path.
- Explicit local camera input through V4L2/DirectShow FFmpeg with bounded RGBA latest-frame queue, watchdog and cleanup.

## Roadmap milestone 5

- GPU source-over composition of transparent render targets with per-layer masks, opacity, inversion and prior-output feedback.
- Hidden offscreen graphics context, mandatory framebuffer and no display swap.
- Local deterministic native wheels and compatibility evaluation; no PyPI publication.
- Reproducible Android NDK / CPython native ABI physics proof and GLES shader audit.
- Additional matched Godot raster workload and optimized ray-query comparisons.

## Roadmap experimental Web and optional future proofs

- Guarded WebGL2 native C++ build and local trusted directory/.tre exporter; actual Chromium image, 3D/HUD and keyboard tests passed for the M5 experimental subset.
- Optional loopback authoritative networking, native scene editor proof, and offline documentation site source; intentionally not production services or IDE.

- Local muxMedia joins explicitly provided video and audio tracks, with fit/padding, verified output and safe atomic publication.
- Optional Vulkan advanced feature probe and actual spatial scaling pixel proof; no ray-tracing/temporal/frame-generation support declared.
- Native raycastBatch reuses one world snapshot for multiple exact ray queries.
- Explicit trusted .tre runner and desktop packaging directly from verified project archive.
- Verified persistent .tre extraction and local project inspector (tree, manifest, text and bounded PNG previews, optional Tk GUI).
- Guarded experimental Android native GLES backend with local debug APK export for trusted project directory/.tre, real x86_64 emulator Activity rendering and input proof plus ARM64 full native build.
- Optional developer-supplied curated x64 Mesa runtime bundling with explicit local loader path and redistribution notices; no system install or automatic override.
- Windows finite FFmpeg/FFprobe and streaming process-tree timeout/cleanup uses private job ownership, including wrapper descendants.
