# Deploying a TRE V0.32 project

Run the commands from `V0.32 (Stella Octangula V2)`. Standard 64-bit CPython with the GIL is required on desktops. Android embeds its own CPython. Do not copy desktop modules to a phone.

## Startup and rendering

Without a call to `setCompatibility`, the strict behavior stays in effect. A project can opt in before opening a window.

```python
import tre as be

be.setCompatibility("auto")
be.start(1280, 720)
print(be.capabilities())
print(be.safeArea())
```

| Policy | What it does at startup |
| --- | --- |
| auto | Inspect the actual context. Choose mobile for GLES, legacy for known software renderers or small texture limits, modern for other desktop contexts. |
| legacy | CPU skinning, 1024 maximum shadow map, eight local lights, 48 MiB per texture and mesh cache, 50–100% dynamic scale with a 60 FPS target. |
| mobile | 512 maximum shadow map, eight local lights, 32 MiB per cache, 50–80% dynamic scale with a 60 FPS target. Use CPU skinning where texture buffers are unavailable. |
| modern | Preserve normal quality and the native features of the active context. Limit shadow resolution on devices reporting a maximum smaller than 2048. |
| None | Disable compatibility retries and substitutions before a future start. Explicit process-wide cache changes persist until reconfigured. |

The normal desktop minimum remains OpenGL 3.3 core. Explicit GPU choices take precedence. Otherwise the engine requests the dedicated adapter when possible and can retry the default. Windows driver preferences ultimately control adapter choice. Linux also retries available Wayland and X11 sessions unless the player already specified SDL_VIDEODRIVER. To allow a last software attempt, pass `mesa=True` on Linux or `mesa=absolute_dll_path` on Windows. Only supply a trusted Mesa distribution. Changing a loaded Windows graphics library can require a process restart.

The compatibility policy permits a silent audio output if initialization fails. Use `silent=False` to require a working output. Invalid sounds and unsupported codecs still raise errors. The game can inspect `capabilities()["silentOutput"]` after playing a clip. CPU image tracing can substitute for an unsupported GPU request to `raytraceImage`. Its regular work limits still apply. For direct GPU texture output use `renderTexture(..., backend="gpu")`. The [Vulkan path](../docs/REALTIME.md) stages pixels through mapped memory. Explicit `rtx` and `vulkan` requests raise on unsupported systems. Unsupported raw BC1 and BC3 textures can expand to RGBA8, increasing memory use. Dynamic scaling uses frame time and bounded caches limit retained memory. These are preventive measures, not recovery from an exhausted driver. A game can override the dynamic settings.

## Before export

```sh
python tools/tre_doctor.py --engine Compilations --project /path/to/game --target linux
python tools/tre_doctor.py --project /path/to/game --target android --strict
```

The standalone checker imports neither the engine nor the game. Host checks describe the machine running the command. The target flag controls script checks only. It examines literal asset references, letter case, absolute paths, third-party and platform-specific imports, media tools, native extensions and potential writes to read-only or temporary locations. The checker inspects literal paths in positional and keyword arguments, including `loadAsync(kind, path)`, `loadSphere`, `atlas`, `spriteSheet`, material maps and AIFF audio. For asynchronous models it also reads a literal texture in the options dictionary. Computed paths, lazy imports and optional dependencies need review. Desktop packaging prints advisory findings automatically. Add `--strict` to fail on findings. Use `TRE_ANDROID_STRICT=1` for Android. Keep saves in `openAppStorage` on desktop or TRE_SAVE_DIR in the Android app.

## Linux

The portable build targets glibc 2.28. The raw modules also need the C++ runtime, zlib, SDL2 2.0.16+ and the system OpenGL library (libGL.so.1). The wheels include SDL2 and use the same system GL library. Explicit SDL offscreen driver selection uses SDL 2.24+. Use `startOffscreen(driver=None)` with a working display on older SDL. Use the [portable workflow](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52077891939) for the tested Linux wheels built with auditwheel. Select the correct architecture and Python ABI. For old SDL installations that fail to open Wayland, try XWayland with SDL_VIDEODRIVER=x11 or a current SDL build. Local source builds may have a higher minimum. The manylinux target does not cover musl.

Use the [desktop exporter](PACKAGING.md). Add `--arch arm64 --engine Compilations/arm64` for ARM64 instead of the x64 engine directory. Use one distribution model per export.

- System Python is the default. Specify the exact version with `--python-version`.
- With `--flex-python`, a tested abi3 game can launch with CPython 3.12–3.15. This does not make third-party packages or Python syntax portable. Version-specific native dependencies and the CPython 3.11 build cannot use this flag.
- With `--runtime /path/to/relocatable-prefix`, a .run includes a developer-supplied Python distribution. Supply a curated, redistributable standalone tree with bin/python3, lib/pythonX.Y/os.py, its native and standard-library dependencies and LICENSE.txt. Include all applicable redistribution notices. Test a copy on a clean target. The launcher needs sh, coreutils, gzip, tar and an executable temporary directory. Use `--extract NEW_DIRECTORY` on a noexec temporary mount and launch run.sh there. The runtime's lib directory is preferred for the child process. Keep system glibc and graphics drivers on the target system.

## Windows

Select a trusted embeddable CPython of the exact version and architecture. For ARM64 pass `--arch arm64 --engine Compilations/arm64`. The native launcher checks SDL and Visual C++ prerequisites before starting Python, and opts into Windows long path support where enabled. A machine with the appropriate Microsoft Visual C++ v14 Redistributable installed needs no extra CRT files.

For an app-local build, supply `--vc-runtime PATH_TO_REDISTRIBUTABLE_CRT --vc-notice NOTICE_FILE`. Only use the developer's authorized redistribution set for the target architecture. The exporter checks the required DLL names and machine headers. Native ARM64 modules use three CRT libraries. The x64 modules also require vcruntime140_1.dll. It never takes DLLs from the system automatically. Test with an actual clean installation and a real display. Add `--compatibility auto` to enable the packaged policy. With the existing explicit `--mesa-runtime` and notice options, that permits a final retry with the packaged Mesa DLL. The Mesa staging tool currently supports x64 only.

## Android

Use [the native toolchain](android/RENDERER_PROBE.md) and [local exporter](android/PORTABILITY.md). Keep each ABI in its own build directory. Set `TRE_ANDROID_DUAL=1` when running build_renderer_probe.sh to produce both GLES 3.2 and the CPU-skinning GLES 3.0 implementation in each native build. Leave TRE_ANDROID_GLES30 unset for dual builds. The Activity selects the graphics implementation using the device configuration. The GLES 3.0 feature limits still apply.

To package two architectures, run build_activity_probe.sh with the first ABI and matching prefix, and set TRE_ANDROID_SECOND_ENGINE and TRE_ANDROID_SECOND_PYTHON to the second ABI's equivalents. The exporter verifies the ELF architecture and 16 KiB segment alignment, packages separate Python assets, and selects the correct runtime from the installed library directory. Single-ABI builds still work.

For a bundle, set `TRE_ANDROID_FORMAT=aab` and `TRE_ANDROID_BUNDLETOOL=/path/to/bundletool-all.jar`. The exporter generates a protobuf base module, builds and validates the AAB and uses jarsigner for debug or release signing. The default APK path still uses zipalign and apksigner. The Java compiler argument may be javac or a local ECJ jar. Nothing is submitted to a store.

```python
be.androidMedia("video", "movies/intro.mp4")
# In a separate user-initiated action
be.androidMedia("photo")
status = be.androidMedia()
```

Video uses the device's native playback overlay for local app-private files. Call `androidMedia("stop")` to dismiss it. Camera capture opens the system camera and stores its returned preview JPEG in private saves when available. A successful result starts with `photo:`. Other results include idle, requested, busy, playing, complete, stopped, cancelled and error messages. Check status before starting another operation. These helpers do not provide a live 3D movie texture, continuous webcam stream or FFmpeg export on Android.

Use `safeArea()` to lay out controls after resizing or rotation. If the EGL context is lost or the OS forces Activity recreation, the Activity requests a clean game restart, limited to one per minute, through a separate recovery Activity. Save checkpoints during gameplay. In-memory objects and unsaved progress do not survive a restart.

## Verification

`python -ISB tests/compatibility.py --no-audio` exercises all profiles, rendered pixels, ray fallback and unavailable audio. Use a real desktop or specify --driver x11, wayland or offscreen where supported. Windows accepts --mesa followed by an absolute reviewed DLL path. The desktop matrix checks hosted runners and Linux distributions. Dedicated clean Windows 10 and 11 machines must be explicitly selected using the lab workflow input. The Android workflow builds a test APK and AAB and checks rendered pixels on emulators. Use the physical device test on Mali and Adreno phones before relying on device-specific behavior.
