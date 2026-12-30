# Android runtime and local export (V0.32 · Stella Octangula V2)

The Android port uses the real TRE C++ engine, the official CPython 3.14
Android embedding distribution, SDL2 and GLES. It is an experimental
runtime with explicit platform limitations, **not a Play Store release
certification or full desktop feature parity**. See [CROSS_SMOKE.md](CROSS_SMOKE.md)
and [RENDERER_PROBE.md](RENDERER_PROBE.md) for the pinned, checksum-verified
NDK/SDK/Python/dependency inputs and native cross-build commands.

See [the compatibility guide](../COMPATIBILITY.md#android) for dual GLES profiles, ABI combinations, AAB generation, private video playback, camera previews and automatic restart. The earlier evidence below describes specific test builds.

## Runtime behavior

- Bundled Python and trusted .tre project assets are SHA-256 checked on first
  extraction, extracted into private sibling staging directories, then
  atomically published into digest-versioned app-private directories. A
  completion marker permits reuse across launches. The archive entry is
  validated before execution. Writes and saves belong in
  `os.environ["TRE_SAVE_DIR"]`, independent of versioned project assets.
- The launcher has a private Android `:tre` process. A normal home/resume
  cycle does not destroy the Activity. SDL's blocking Android event pump
  preserves the EGL context when supported and pauses its audio devices;
  TRE clears input state and excludes inactive wall-clock time from the
  resumed frame's delta. If SDL reports a newly created EGL context after
  loss, TRE stops explicitly rather than continuing with invalid GPU IDs.
  The bridge requests a fresh Activity and process after a lost context
  or a forced configuration recreation. This handoff is rate-limited to
  one per minute. Save progress explicitly before backgrounding. Closing the
  Activity waits for a cooperative game, with a bounded shutdown watchdog
  for an unresponsive script; after destruction, the private process exits
  so CPython/nanobind is never reinitialized in a stale cached process.
- The Activity handles density, locale, network, font and input configuration
  changes in place. It refreshes the usable content area after layout.
  The emulator check changes font scale after rendering and verifies that
  Android delivers the callback to the same running game process.
- On Android, `packProject(..., overwrite=False)` and `extractProject()`
  use the kernel's atomic `renameat2(RENAME_NOREPLACE)` directly through a
  native binding, avoiding Bionic API24's missing public wrapper and
  app-private SELinux hardlink restrictions. The destination is not
  replaced if it exists or appears in a race. Unsupported kernel/filesystem
  combinations fail with TRE-E011; no check-then-overwrite fallback exists.
  In particular, the old API24 emulator returned ENOSYS (38); the proof
  checks no destination/staging is left and uses explicit overwrite only
  for a fresh private test archive before verifying temporary openProject.
  Use a newer compatible kernel for persistent atomic extraction.
- Built-in keyboard, mouse, multi-touch, controller and sensor APIs use SDL
  events. Android mouse/keyboard behavior is subject to the OS and hardware.
  Mouse-center lock and multiple windows remain unavailable. GPU choice is
  OS-owned. Opt-in microphone packaging permission is described below.
- Android's native image/text and built-in sound/PCM APIs are linked in the
  real engine. FFmpeg-subprocess video playback, video recording, media
  export/mux and continuous camera capture remain unavailable. For local
  full-screen video and system-camera still previews, use `androidMedia`
  as described in the compatibility guide.

## Build a local APK

First cross-build the target-specific engine modules using the documented
`build_renderer_probe.sh`. Select the actual ABI and graphics profile. GLES
3.2 is the default; the explicitly selected GLES 3.0 CPU-skin profile has
feature limits (see the renderer guide). Do not package Linux or Windows
binaries as Android libraries.

Example with an already compiled ARM64 GLES3.2 engine and a trusted project:

```sh
TRE_ANDROID_ABI=arm64-v8a TRE_ANDROID_TRUST_PROJECT=1 \
TRE_ANDROID_PACKAGE_ID=org.example.mygame \
TRE_ANDROID_LABEL="My Game" \
TRE_ANDROID_VERSION_CODE=1 TRE_ANDROID_VERSION_NAME=0.32 \
TRE_ANDROID_TARGET_SDK=35 TRE_ANDROID_SIGNING=unsigned \
bash tools/android/build_activity_probe.sh \
  /path/ndk-r28c /path/cpython-aarch64/prefix /path/SDL2 \
  out/tre-arm64-gles32 /path/android.jar /path/build-tools/35.0.0 \
  /path/ecj-3.39.0.jar out/mygame /path/mygame.tre
```

The builder validates the .tre archive without running it, compiles the
Activity and native launcher, checks every packaged native ELF's 16 KiB
LOAD alignment, aligns the APK, and only publishes the final APK after all
checks succeed. Each build uses a fresh staging directory; unsuccessful
builds do not remove a previously exported APK. Replacing an existing
export requires `TRE_ANDROID_OVERWRITE=1`.

Signing options:

| Mode | Output | Behavior |
|---|---|---|
| `debug` (default) | `tre-android-probe.apk` | Uses a local debug key outside the project/package. Target defaults to 24 for older emulator testing; can set 35 explicitly. |
| `unsigned` | `tre-android-unsigned.apk` | Aligned, not installable until signed. Non-debuggable; target defaults to 35. |
| `release` | `tre-android-probe.apk` | Non-debuggable; target defaults to 35. Requires an existing user-selected local keystore and alias; no release key is generated. |

For release explicitly supply `TRE_ANDROID_KEYSTORE`, `TRE_ANDROID_KEY_ALIAS`,
`TRE_ANDROID_KEYSTORE_PASSWORD` and `TRE_ANDROID_KEY_PASSWORD` in your
local environment. The builder passes passwords to apksigner through
environment references instead of command-line values, does not modify or
publish the release keystore, and verifies the resulting APK signature.
Do not include credentials in your project, repository or command history.
A target/API level suitable for a future distribution channel must be
selected according to its requirements; this tool does not upload or
publish an app.

Microphone permission is **not** requested by default in the manifest.
If the game explicitly uses `openAudioInput()`, export with
`TRE_ANDROID_MICROPHONE=1`; SDL/Android can then request runtime permission
when the game opens input. Device/user denial remains an error. This does
not start recording automatically, and physical microphone compatibility
is not certified by the synthetic emulator test.

For a finalized **signed** APK, an optional single-APK XAPK wrapper is
documented in [XAPK.md](XAPK.md):

```sh
python3 tools/android/xapk.py pack out/mygame/tre-android-probe.apk game.xapk \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0" --icon src/tre-icon.png
```

Unsigned APKs must be signed first. XAPK is only a local distribution
container for a genuine verified APK, not a renamed APK or store upload.

## Verification and remaining gates

The native engine cross-linked for x86_64 API24 GLES30 and ARM64 API24
GLES32 using NDK r28c and CPython 3.14.11. Both target-SDK35 local debug
APKs passed v2/v3 signing, ZIP alignment and all 79 native ELF LOAD
alignment checks per ABI. An ARM64 target35 unsigned non-debuggable APK
also passed alignment; the release mode without credentials was rejected.
No release key was used or generated.

The actual x86_64 API24 emulator uses forced TCG / SwiftShader and cannot
establish physical-device GLES3.2 compatibility. ARM64 GLES3.2 is a cross-
build only until installation on an authorized device. 16 KiB alignment
checks do not substitute for a 16 KiB runtime device test. Physical
controllers, keyboards, mice, microphones, sensor availability, arbitrary
device codecs and forced EGL context-loss restoration across drivers
remain unverified. SDL's normal preserved-context resume and the explicit
context-loss failure policy are distinct; no transparent GPU asset rebuild
is claimed.

### Verified consolidated API24 runtime

A real x86_64 Android API24 AVD booted under forced TCG (no KVM), using
GLES 3.0 SwiftShader. The target-SDK35 debug APK was extracted from the
final local XAPK, compared byte-for-byte with the signed original, then
installed on that emulator. The actual embedded Python entry ran the
official synthetic .tre archive. Test-only Android UiAutomation injected
separate keyboard and SOURCE_MOUSE events, real touchscreen input and a
two-pointer gesture; these were not SDL_PushEvent simulations.

Observed log markers (the game exits as soon as all input assertions pass):

```text
TRE_ANDROID_ACTIVITY_IMPORT_OK
TRE_ANDROID_PROJECT_ENTRY .../project-v2-.../main.py
TRE_ANDROID_RELAUNCH_SAVE_OK
TRE_PROJECT_ASSET_AND_SAVE_OK
TRE_ANDROID_PLATFORM_GUARDS_OK
TRE_ANDROID_ATOMIC_NOCLOBBER_UNAVAILABLE 38
TRE_ANDROID_ATOMIC_EXTRACT_FAILSAFE_OK
TRE_ANDROID_GL_VERSION 'OpenGL ES 3.0 (OpenGL ES 3.0 SwiftShader 4.0.0.1)'
TRE_ANDROID_IMAGE_WAVE_OK
TRE_ANDROID_FONT_OK
TRE_ANDROID_RAYCAST_BATCH_OK
TRE_ANDROID_PROJECT_RENDER_OK (128, 96, (255, 0, 0), (0, 0, 255))
TRE_ANDROID_RESUME_OK 4.641831754000009
TRE_ANDROID_KEYBOARD_OK
TRE_ANDROID_MOUSE_OK (26, 26)
TRE_ANDROID_TOUCH_OK [(0, 0, 0.34375, 0.2982456088066101, 1.0)]
TRE_ANDROID_MULTITOUCH_OK [(0, 0, ...), (0, 1, ...)]
TRE_ANDROID_RUNTIME_ALL_OK
TRE Android Activity script finished
INSTRUMENTATION_CODE: 0
```

The Home/return cycle blocked for approximately 4.64 seconds; the proof
asserted resumed rawDeltaTime was zero and captured the same exact red
cube/blue HUD pixels, demonstrating preserved-context resume. A fresh
Activity process loaded the previously atomically written app-private save.
The two touch events used real touchscreen source ID 0, not SDL's
synthetic mouse-to-touch ID -1. Pointer-up injections may return false
because the synthetic game has already completed and its Activity exits.

Final signed debug proof files (not release-signed user games):

| Artifact | SHA-256 | Evidence |
|---|---|---|
| x86_64 GLES30 APK | `77edfcdb2b3ade3307daed7b9267dff9e2bec66e07aacacab775d0a8e5cf7a2a` | Actual API24 runtime PASS |
| x86_64 GLES30 XAPK | `721081cd039e46a862d63223fbf2c7713e86522e0ac8197314f0c8baf5bbb1a8` | Independently parsed; extracted APK equals original and ran |
| ARM64 GLES32 APK | `b5ae4a56dd97231b7048dc47240ee395a9c75e137e9dc8e2639eaa496a69fa34` | Cross-linked, signed/aligned; physical device untested |
| ARM64 GLES32 XAPK | `ae79fd8743738493128ee7a8e95e484280eab4f131dd3e2fea23c44938ebcd16` | Independently parsed, extracted APK equals original |
| x86_64 GLES32 APK | `de128caa0a43659dc8a442100745e50d0a1f56bc72c35ee45945a73aa5d21436` | Separate real cross-link and signed/aligned build; runtime requires GLES3.2 |

Host project-input regression returned ANDROID_PROJECT_INPUT_OK. The
optional microphone manifest flag was checked using a locally assembled
unsigned APK: `RECORD_AUDIO` appears only with the explicit opt-in. No
actual microphone was recorded and no physical inputs or phone were used.


### Modern API35 follow-up (boot verified; app result not verified)

The official API35 x86_64 default system image
(`x86_64-35_r02.zip`, SHA1 `2d857d170c0d1b827149565da34b3383e5306f7f`
from Google's SDK system-image metadata) was downloaded, verified and
booted in a second forced-TCG AVD. The retry completed Android boot in
179451 ms and returned:

```text
MODERN_BOOT_OK 35
kernel=6.6.30-android15-8-gdd9c02ccfe27-ab11987101
gl=196608
page=4096
MODERN_DRIVER_PROPERTY_NOT_GLES32 196608
```

The modern emulator advertised OpenGL ES 3.0 (196608), not GLES 3.2.
The explicit GLES30 APK was selected for the subsequent installation/test.
The cloud execution environment disconnected before the app installation
or entry point result could be observed, and reconnecting restored an
empty workspace (the SDK, AVD, and transient logs were no longer present).
No modern Android app runtime, modern-kernel renameat2 success, GLES3.2
context, or 16 KiB page runtime is claimed from that attempt. The API24
full actual runtime result above remains verified and the atomic
no-overwrite contract is unchanged.

After integration with the separate Web changes, the host
`tests/android_project_builder.py` returned ANDROID_PROJECT_INPUT_OK and
Hana.py / the Android proof Python script compiled against merged commit
`4d1cda76ccc2fcbad9c25df7d1a3a3ab69a3a972`. Inspection confirmed distinct
Web virtual filesystem, Windows, Linux and Android no-overwrite branches.
A new native Android syntax/link retest on that merged source was not run
because the cloud toolchain disappeared; the original Android candidate's
actual native cross-links and API24 runtime evidence are recorded above.
