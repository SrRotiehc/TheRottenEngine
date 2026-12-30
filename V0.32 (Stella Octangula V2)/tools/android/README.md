# Android port prerequisites (initial Hana roadmap audit)

**V0.32 runtime and export** · [PORTABILITY.md](PORTABILITY.md) records the consolidated Android launcher, lifecycle, atomic project operations and explicit local signing choices. [CROSS_SMOKE.md](CROSS_SMOKE.md), [RENDERER_PROBE.md](RENDERER_PROBE.md) and [M5C_RUNTIME.md](M5C_RUNTIME.md) document earlier verified experiments; their original limitations/status below are historical where superseded. Physical-device and production distribution certification remain separate.

**Historical status at the initial audit** · No Android module, wheel or APK had been produced at that checkpoint.
This guide records the missing platform work and a reproducible graphics-language probe.
It does not change the desktop runtime or advertise Android compatibility.

## Verified locally

The current development host is Linux x86_64 and has OpenJDK 21 and Mesa EGL/GLES
but no Android SDK/NDK, adb, sdkmanager, avdmanager, Gradle, Clang or CMake on PATH.
No /dev/kvm was available. Searching the usual SDK locations under /opt,
 /usr/local and ~/Android/Sdk found no Android toolchain.

The current renderer intentionally rejects ES contexts in `src/GLCapabilities.h`.
The current CMake target uses host OpenGL and host Python 3.11 or 3.12;
a renamed Linux .so is **not** an Android extension.

Run the supplied probe on a Linux machine with EGL and GLES3.2 Mesa drivers:

```sh
EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 \
  XDG_CACHE_HOME=/tmp/tre-gles-cache python3 tools/android/gles_probe.py
```

It compiled and linked all 11 tested built-in shader variants on Mesa
25.0.7 (llvmpipe, ES 3.2 / GLSL ES 3.20) **after** changing their language
prologue and adding explicit high-precision defaults. The unmodified GLSL 330
variants all failed on that ES context, as expected. This is a shader port
feasibility result, not rendering on a phone or even an Android emulator.

## Prioritized implementation

1. **Cross toolchain and app embedding.**
   Begin with official CPython 3.13/3.14, version-specific extension, Linux
   cross build, x86_64 emulator and arm64-v8a device. CPython's Android
   embedding is supported from 3.13; retain existing desktop 3.11/3.12 builds.
   Use a pinned SDK, NDK r28+ and an AGP 8.5.1+ compatible Gradle/JDK
   combination. Use the CPython-supported prebuilt Android distribution
   or build its Android artifacts from the exact release tag. Pin versions
   and hashes once verified. Adopt a project minimum API 24 or higher
   provisionally, and require GLES 3.2 at runtime (API level alone does not
   prove GPU support). Verify the chosen Python release's actual minimum API.
   Page-size compatibility is mandatory: check every shared library, including
   libpython, SDL2, C++ runtime and codecs, for 16 KiB ELF and APK alignment.

   Separate host Python (generates embedding metadata and binding code)
   from target Python headers, ABI tags, libpython and nanobind module.
   Do not run the target Python binary directly on host. Verify target
   architectures with readelf; set CMake's toolchain and search roots so
   libassimp, WebP decoder, TurboJPEG, zlib, static FreeType and SDL2 cannot
   accidentally resolve to desktop libraries. Current audio decoders are
   vendored single-file C/C++ inputs fetched with pinned checksums; preserve that.
   FreeType has its own pinned source. Link GLESv3/EGL, not OpenGL::GL.
   For reference, the eventual native build command will include these
   NDK toolchain options (not yet an executable Hana build):

   ```sh
   cmake -S . -B build-android-arm64 -G Ninja \
     -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
     -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-24 \
     -DANDROID_STL=c++_shared
   ```

   Use distinct build dirs for arm64-v8a and x86_64. Configure host/target
   Python discovery explicitly; the current `find_package(Python ... Interpreter
   Development.Module)` behavior needs changing. Use CMake cross-compiling
   policies deliberately rather than mixing host and target artifacts.

   First acceptance: an SDL2 Android application (SDLActivity + native
   SDL_main) loads correctly packaged shared libraries and an embedded
   CPython interpreter starts from app assets, imports a tiny nanobind module,
   then exits without a crash. No TRE engine claim at this stage.

2. **GLES backend compatibility before engine rendering.**
   `tre.cpp` must request SDL_GL_CONTEXT_PROFILE_ES and 3.2, use SDL_opengles2
   or GLES3/gl32 declarations and appropriate function pointer types, and
   `src/GLCapabilities.h` must have a separate, tested ES capability path
   instead of treating ES as a desktop OpenGL version. Preserve the desktop
   OpenGL 3.3 path. Check actual GLES strings/limits/extensions, including
   vertex attributes, texture buffers, MRTs and compressed formats. ES 3.2
   allows samplerBuffer; support for less capable 3.0/3.1 devices requires
   a distinct CPU skinning or alternative palette path and shader
   variants, not just requesting an older context.

   Source compatibility gaps:

   | Code | Real port needed |
   |---|---|
   | `#version 330 core` in built-in and custom GLSL | ES 320 prologue, explicit highp float/int/sampler precision. Preserve desktop custom shader contract; validate supported ES custom shaders. |
   | `glPolygonMode` used throughout engine and camera/HUD passes | No portable ES polygon mode. Skip calls for solid draws; implement wireframe from line indices/edge mesh or explicitly reject on mobile. |
   | `glDepthRange` | Use `glDepthRangef` on ES. |
   | `glDrawBuffer(GL_NONE)` for shadow depth FBO | Use `glDrawBuffers(1,&GL_NONE)` on ES; verify depth-only FBO and read buffer. |
   | `glGetBufferSubData` for CPU mesh extraction | ES path via `glMapBufferRange(GL_MAP_READ_BIT)` and unmap or retained CPU geometry; check map failures. |
   | desktop timer queries and `GL_QUERY_COUNTER_BITS` | Do not call unsupported queries based on a non-null proc address. Gate timers on disjoint-timer extension, use extension constants/functions and disjoint handling or report unavailable. |
   | GL texture format support | Query color renderability/filtering and compression correctly. Don't infer desktop BC support on ES. ETC2/EAC core and ASTC optional remain distinct; verify format-specific upload/readback. |
   | offscreen depth/color blit/copy, shadow/volume/reflection passes | Confirm GLES framebuffer formats, read/write bindings, depth copies and blits, alpha handling and feedback safety on emulator/device. |
   | GL loader / profiling | Separate required ES3.2 functions from optional extension paths; reject real missing functions clearly. |

   Run the shader probe on every future renderer variant (including
   custom materials supplied by the engine). Next acceptance: actual
   SDLActivity renders an unlit triangle, HUD, texture, 3D primitive and
   orthographic shadow pass on GLES3.2; verify pixels, no GL errors;
   extend to animations, log-depth, masks/alpha, render targets and
   volumetric effects after basic smoke passes.

3. **Android lifecycle, assets and device input.**
   `src/InputDevices.h` already tracks normalized SDL_FINGER events with
   touch and finger IDs, closes controllers, clears touches on focus loss
   and background. Confirm the fallback when SDL does not provide a window
   ID and no keyboard focus on Android. `tests/input_devices.py` injects
   SDL events on desktop; it does not validate touch dispatch on Android.
   Keep only the primary activity/surface on initial mobile build;
   multi-window, fullscreen mode/resizing, mouse lock and mouse warps
   currently assume desktop window semantics. Report unsupported modes
   rather than returning successful no-ops. `MouseLock.h` dynamically
   opens desktop SDL sonames; use target library linkage or a platform
   backend, not desktop X11/Wayland behavior. GPU selection in `Gpu.cpp`
   relies on desktop PCI/sysfs and GLVND variables; Android uses EGL/GLES
   driver chosen by OS, report actual GL vendor/renderer and reject
   desktop-specific adapter options.

   Context/surface loss is a key blocker: pause/resume, rotation, home,
   lock/unlock and activity recreation may invalidate GPU resources. Add
   deterministic graphics context generation/recreation and re-upload or
   invalidate textures, geometry, shaders, targets, programs and caches.
   Suspend frame timing/audio/input on background; don't hang or create
   duplicate controllers on resume.

   Assets in APK are not arbitrary real filesystem paths. Extract
   game files to an app-private asset root or add an SDL_RWops/asset
   manager path. Use app-private writable save directories and no assumed
   global paths; separate packaged resources from save data.
   Test fonts, meshes, normal textures and WAV/FLAC/OGG without network.
   External keyboards and mice should follow Android policy and SDL, not
   force desktop lock semantics. Verify two fingers simultaneously,
   pointer coordinates/pressure/events, keyboard and relative mouse if
   device supports it, controller reconnect, orientation and focus loss.

4. **Video and packaging.**
   Current `src/Media.h` and parts of `src/Hana.py` launch FFmpeg/ffprobe
   via subprocess, unavailable as a normal Android CPython app workflow.
   Use linked native FFmpeg or Android MediaCodec/MediaExtractor before
   claiming video and recording support; provide an explicit unsupported
   error while it is absent. Desktop ZIP launcher uses subprocess
   and executable Python, so it isn't an APK builder. Add a Gradle
   project with a manifest, SDL2 Activity, native launcher, embedded
   Python, assets and target .so dependencies only after the real port.
   Build a local debug APK and verify install/launch with adb; no user
   release signing or publishing unless requested.

   Acceptance checklist:
   - Native x86_64 APK installs and runs on an Android emulator.
   - arm64-v8a APK runs on real ARM64 GLES3.2 device.
   - Check APK native library ABI paths and ELF DT_NEEDED; no host
     glibc/Linux .so; only allowed Android system and packaged libs.
   - Check 16K alignment using Android's official script/tools,
     then boot a 16K emulator/device and verify import/start.
   - Render, physics, audio, text, input, saves, pause/resume and
     repeated activity recreation pass. Compare golden pixels
     with Linux where precision permits; log driver/version on failures.
   - Linux and Windows desktop CI remain green.
   - Explicitly document any features still unsupported; only then
     mark Android support as available.

## Official references

- [CPython Android embed/build guidance](https://docs.python.org/3.13/using/android.html)
- [PEP 738: Android Tier 3 in CPython 3.13](https://peps.python.org/pep-0738/)
- [CPython 3.13 Android build instructions](https://github.com/python/cpython/blob/3.13/Android/README.md)
- [SDL2 Android activity/build instructions](https://github.com/libsdl-org/SDL/blob/SDL2/docs/README-android.md)
- [Android NDK native APIs including GLES and EGL](https://developer.android.com/ndk/guides/stable_apis)
- [NDK CMake cross compilation](https://developer.android.com/ndk/guides/cmake)
- [CMake cross-compiling FindPython policy](https://cmake.org/cmake/help/latest/policy/CMP0190.html)
- [Android 16 KB page size compatibility](https://developer.android.com/guide/practices/page-sizes)
