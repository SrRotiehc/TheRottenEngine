# TheRottenEngine (TRE) features

**V0.32 · Stella Octangula V2** | [Português](docs/FEATURES.pt-BR.md) | [Full documentation](README.md)

An overview of the current engine's capabilities, grouped by area. Experimental and optional features are identified.

[Graphics and rendering](#graphics-and-rendering) · [Cameras, windows and compositing](#cameras-windows-and-compositing) · [2D, models and animation](#2d-models-and-animation) · [Physics and spatial queries](#physics-and-spatial-queries) · [Input and game runtime](#input-and-game-runtime) · [Audio, video and capture](#audio-video-and-capture) · [Multiplayer and networking](#multiplayer-and-networking) · [Projects, saves and developer tools](#projects-saves-and-developer-tools) · [Platforms and distribution](#platforms-and-distribution)

[Stella gameplay](docs/STELLA_GAMEPLAY.pt-BR.md) adds fixed script ticks, live reload, prefabs, UI, continuous collision detection, joints, navigation, IK, positional ragdolls, scene streaming, a mixer and translations.

## Graphics and rendering

- **2D and 3D rendering:** sprites, HUD, primitive geometry and imported models; native C++ renderer with OpenGL 3.3 on desktop.
- **Lighting and shadows:** directional sun, ambient lighting, model-attached point lights and spotlights, configurable shadow maps and approximate diffuse bounce in raster mode.
- **Real-time ray tracing:** global switch or independent ray scenes, reflections and shadows, OpenGL GPU rendering and optional Vulkan ray queries on compatible devices (including NVIDIA RTX), plus CPU ray-traced image export. Global RT tracks animated poses. Hybrid OpenGL supports submaterial textures, cutouts, normal maps, emission, specular highlights and GGX/ORM. Unsupported batches use raster.
- **Upscaling:** bilinear, nearest, fast, adaptive and temporal reconstruction; adjustable sharpness and temporal history. Dynamic internal resolution is also available.
- **[Frame generation](README.md#frame-generation)** supports blend, guarded, flow, pyramid, cascade and desktop hybrid interpolation at 2×, 3× or 4×. The active window spaces swaps under a positive cap. The simulation clock advances independently of synthetic frames.
- **[Multiple scripts](README.md#multiple-scripts)** with private packages, relative imports, shared state, group events, scene callbacks and local dependency packaging.
- **Visual effects:** planar reflections, procedural ray-marched volumetric clouds, wave-based liquid surfaces and mesh deformation; these are targeted implementations, not general fluid or weather simulation.
- **Materials and textures:** normal maps, transparency and alpha cutouts in raster mode, live texture/material changes, configurable sampling and supported GPU texture formats/compression. Optional GGX shading, diffuse probes and desktop HDR-to-SDR, TAA, SSAO and screen-space reflections are experimental.

[More: Ray tracing and rendering](docs/REALTIME.md)

## Cameras, windows and compositing

- **Camera controls:** free three-axis rotation, roll-relative yaw and pitch, model attachment, FOV, projection/unprojection, shake and long render distance.
- **Independent views:** multiple windows and cameras, persistent render targets, camera feeds on 3D surfaces, HUD-to-world surfaces and 2D/3D texture transitions.
- **Post-processing:** camera color grading, focus/blur, custom camera filters and per-HUD GLSL fragment shaders; certain depth effects require raster depth.
- **Display and layers:** windowed/fullscreen/exclusive modes, internal resolution, background/world/HUD/overlay layers, alpha and luminance masks, multilayer composition and hidden offscreen rendering (without display swap).

[More: Camera and interface](API.md#camera-and-interface)

## 2D, models and animation

- **2D assets:** built-in shapes, per-object pivot, rotation, scaling and opacity, sprite sheets and animated images, texture atlases (edge padding), HUD groups and layered tilemaps (tool).
- **3D assets:** built-in meshes and modular spheres; OBJ/MTL, glTF/GLB, FBX, DAE, 3DS, PLY and STL import with format-specific limits.
- **Animation and geometry:** node and skeletal animation, clip switching, hierarchy editing, static triangle extraction/plane clipping, mesh replacement and OBJ export. Plane cuts remain open.
- **Instances and copies:** streamed and persistent instancing, independent clones, repeated models, spawnable groups, billboards and distance-based LOD.
- **Text and particles:** editable 2D fonts, true extruded 3D text, 2D/3D particle pools, bursts, continuous emission, gravity, wrapping and properties over lifetime.

[More: Geometry and materials](API.md#geometry-and-materials)

## Physics and spatial queries

- **2D and 3D rigid-body physics:** dynamic/static bodies, gravity, linear and angular motion, forces, impulses, friction, restitution and contact events.
- **Mesh collisions:** optional triangle-BVH collider based on the actual geometry, preserving holes and concavity for supported collision pairs; primitive collision shapes are also available.
- **Character controller:** capsule walking, acceleration, braking, sliding, jumping, steps, crouching and slope limits.
- **Queries:** raycasting in 2D/3D, batched 3D rays, overlap/contact queries, collision layers, masks and sensors.
- **Environment and precision:** configurable 2D/3D wind, optional drag, liquid surface impulses and heights, and floating-origin rebasing for large worlds.

[More: 3D physics](README.md#3d-physics)

## Input and game runtime

- [3D picking and pointer capture](tools/examples/picking/main.py) on posed triangles or physics colliders.

- **Input:** keyboard, mouse, relative capture/center lock, controller axes/buttons and rumble, multitouch and gestures, supported device sensors, and remappable action maps.
- **Game lifecycle:** scoped scenes with cleanup, scene restart, pause, time scaling, delta time, timers and gradual value changes.
- **Math and procedural generation:** vectors, interpolation, easing, remapping, seeded noise and independent deterministic random streams with serializable state.
- **Performance controls:** GPU selection and opt-in compatibility profiles, asynchronous asset decoding/preloading, cache limits, GPU warmup, static cell batching, culling, profiling and frame statistics.

[More: Input guide](docs/INPUT.md)

## Audio, video and capture

- **Audio:** reusable WAV, AIFF, MP3, FLAC and Ogg Vorbis assets, playback/loop/pause controls, master and per-voice volume, spatial audio, pitch and soft distortion.
- **Video and images:** video textures and animated images in 2D/3D, including optional audio/alpha for supported desktop media; static texture formats include PNG, JPEG, BMP, TGA, WebP, DDS, KTX/KTX2 and RGBE HDR decoded to display range.
- **Creation and capture:** framebuffer screenshots, in-memory RGBA images, crop and PNG/JPEG saving, PCM WAV writing, bounded frame recording and local FFmpeg media editing/export/muxing (where installed).
- **Device capture:** explicit audio input and desktop camera capture with supported devices and backends; Android has separate native media helpers, not full desktop capture parity.

[More: Media and export](API.md#offscreen-rendering-images-geometry-and-offline-export)

## Multiplayer and networking

- [Built-in game and server API](docs/STELLA_3D_REDE.pt-BR.md) with authoritative state, mutual TLS and opt-in NAT-PMP leases.

- **Optional multiplayer toolkit:** authoritative TCP servers/clients, matchmaking by mode/region/rating, room management and reconnects.
- **Synchronization:** host-authoritative 2D/3D physics state, snapshots, delta compression and adaptive interpolation/reconciliation. Remote connections require explicit configuration and mutual TLS. Hosting and relays remain external.

[More: Self-hosting and physics synchronization](tools/networking/HOSTING.md)

## Projects, saves and developer tools

- **Project archive (.tre):** package assets and scripts into one checksummed file; verify, inspect, preview and extract it with CLI or optional graphical viewer. Opening does not execute project code.
- **Persistence:** atomic JSON/TXT saves, app-scoped storage, file management and non-identifying system diagnostics.
- **Developer tooling:** Python type stubs, asset compatibility checks, structured error codes, local bug reports and benchmark utilities.

[More: .tre project archive](tools/PROJECT_FORMAT.md)

## Platforms and distribution

- **Desktop:** Linux and Windows native modules for x64 and ARM64, CPython 3.11–3.15 with GIL. Integrated/dedicated GPU selection, explicit Mesa support, portable builds and local wheel tooling.
- **Desktop game packaging:** local Linux .run and Windows .exe launcher bundles, with assets and optional developer-supplied Python runtime; not a universal installer.
- **Android (experimental):** native GLES 3.0/3.2 runtime, embedded Python, APK/AAB and XAPK-related export tools, multiple ABIs and mobile input. Emulator/build verification does not guarantee physical-device compatibility.
- **Web (experimental):** WebAssembly/WebGL2 export with a tested subset of graphics, input, assets and persistence; not desktop API parity.
- **Open-source license:** MIT for original engine code/documentation; modification, redistribution and commercial use allowed subject to license notices. Third-party terms remain applicable.

[More: Compatibility and deployment](tools/COMPATIBILITY.md)
