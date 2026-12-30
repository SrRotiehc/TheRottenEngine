# Experimental Android TRE renderer and local APK export

The native CPU and Android CPython embedding tests are documented in
[CROSS_SMOKE.md](CROSS_SMOKE.md). This extends that result to production TRE
renderer source and a local Android SDLActivity APK.
**Experimental backend, not a production Android release or complete
desktop feature parity.** Linux/Windows default OpenGL 3.3 and the separate
WebGL experimental flag remain unchanged.

## Actual verification

- NDK r28c API24 compiled and linked production Hana C++ sources, the same
  patched nanobind 3.1.0 dispatcher as desktop, official CPython 3.14.11,
  SDL2, FreeType, WebP, TurboJPEG, real Assimp and pinned audio decoders.
  No fake libtre or substitute renderer.
- x86_64 GLES3.2 build exported PyInit_tre and imported successfully in the
  actual API24 emulator (TRE_ANDROID_PRODUCTION_IMPORT_OK), with production
  bindings present. That import did not draw.
- The distinct explicit TRE_EXPERIMENTAL_GLES30 profile removes GPU
  palette shader path, uses CPU skinning, disables wireframe/GPU timers,
  rejects explicit internal texture storage and volumes, and uses
  GLSL ES 3.00. GLES3.2 remains the default experimental Android profile;
  lower profile is never selected silently.
- The actual Android API24 x86_64 SDLActivity APK using GLES30 installed,
  started native SDL_main, created a real Google SwiftShader OpenGL ES
  context, rendered a red TRE model cube and blue HUD to a 128×96 target,
  read exact pixels, rendered a loop and quit. Real logs:

      TRE_ANDROID_ACTIVITY_IMPORT_OK
      TRE_ANDROID_GL_CONTEXT_OK Android Emulator OpenGL ES Translator (Google SwiftShader)
      TRE_ANDROID_PIXELS (128, 96, (255, 0, 0), (0, 0, 255))
      TRE_ANDROID_RENDER_OK
      TRE_ANDROID_TOUCH_OK [(0, 0, 0.125, 0.1666666716337204, 1.0)]

- A self-contained project APK was built from an official .tre archive
  using the rebased renderer (Hana M5B source including web guards), explicit
  verified entry and nested asset. It installed and ran via SDLActivity.
  App-private save was written, exact cube/HUD pixels again matched.
  Android keyboard space event, touchscreen input and SDL touch-to-mouse
  mapping worked. Ordinary adb shell input mouse tap did not set SDL's
  expected Android button state before touch. A separate local signed
  Android instrumentation APK then injected SOURCE_MOUSE, TOOL_TYPE_MOUSE,
  BUTTON_PRIMARY and ACTION_DOWN/UP using UiAutomation (not SDL_PushEvent):
  distinct mouse input generated a TRE mouse-button marker before explicit
  touchscreen injection. No hardware mouse or phone tested.

      TRE_ANDROID_PROJECT_ENTRY .../main.py
      TRE_PROJECT_ASSET_AND_SAVE_OK
      TRE_ANDROID_PROJECT_RENDER_OK (128, 96, (255, 0, 0), (0, 0, 255))
      TRE_ANDROID_KEYBOARD_OK
      TRE_ANDROID_MOUSE_OK (21, 32)
      TRE_ANDROID_TOUCH_OK [(0, 0, 0.25, 0.34210526943206787, 1.0)]

- The separate mouse-source instrumentation run also logged:

      TRE_ANDROID_PROJECT_RENDER_OK (128, 96, (255, 0, 0), (0, 0, 255))
      TRE_ANDROID_KEYBOARD_OK
      TRE_ANDROID_MOUSE_OK (9, 26)
      TRE_ANDROID_TOUCH_OK [(-1, 0, 0.17499999701976776, 0.2763157784938812, 1.0)]
      TRE Android Activity script finished
      MOUSE_PRIMARY_INJECTION true true
      TOUCH_INJECTION true true

  SDL's touch id -1 is the synthetic touch derived from the mouse; actual
  touchscreen id 0 was independently tested above. Mouse marker occurred
  before explicit touchscreen injection. The test APK targets only the
  synthetic project package and uses the same local debug certificate.

- Full ARM64 GLES3.2 native production module also linked from rebased
  source. llvm-readelf confirms AArch64, exported PyInit_tre, Android
  Bionic/GLESv3/libpython3.14/SDL2 dependencies and all four LOAD
  segments have 0x4000 alignment. ARM64 Android application execution
  remains untested; earlier ARM64 physics executable ran under QEMU
  user-space, not an ARM phone.
- Separate x86_64 and arm64-v8a local debug project APKs assembled;
  aapt2 dump badging verified native ABI and ES requirement (0x30000
  for x86 GLES30; 0x30002 for ARM GLES32). APK v2/v3 debug signature
  verification and 16 KiB ZIP alignment passed. All 12 packaged native
  libs and 67 embedded Python extension libs per ABI had native ELF
  LOAD alignment >=16 KiB. Alignment check, **not a run on a 16 KiB device.**
- SDK emulator lacked KVM and CPU VMX/SVM. Emulator itself allowed forced
  TCG via ANDROID_I_WANT_MY_TCG=yes. It booted API24; GLES3.0 SwiftShader
  is why the opt-in limited build was used. No GLES3.2 physical device run.

## Source and toolchain inputs

Use the verified NDK, Python, nanobind, emulator and system image
from CROSS_SMOKE.md. Native renderer also uses these pinned publisher
sources. Recorded SHA256 digests reproduce exact archives: SDL2 digest
verified against publisher release metadata; other source digests are
observed hashes for linked publisher tag/commit, not independently
signed release checksums.

| Dependency | Publisher archive | SHA256 |
|---|---|---|
| SDL2 2.32.10 | https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-2.32.10.tar.gz | 5f5993c530f084535c65a6879e9b26ad441169b3e25d789d83287040a9ca5165 |
| FreeType pinned commit | https://codeload.github.com/freetype/freetype/tar.gz/37515cf56ba3349656049edbed89ffc6f6466f2d | 9efee8b0508e142f38d1c7e2e192d3e5041aa4bbf6c2ab1a901518211f76a914 |
| Assimp 5.4.3 | https://codeload.github.com/assimp/assimp/tar.gz/refs/tags/v5.4.3 | 66dfbaee288f2bc43172440a55d0235dfc7bf885dda6435c038e8000e79582cb |
| WebP 1.5.0 | https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.5.0.tar.gz | 7d6fab70cf844bf6769077bd5d7a74893f8ffd4dfb42861745750c63c2a5c92c |
| libjpeg-turbo 3.1.2 | https://codeload.github.com/libjpeg-turbo/libjpeg-turbo/tar.gz/refs/tags/3.1.2 | 560f6338b547544c4f9721b18d8b87685d433ec78b3c644c70d77adad22c55e6 |

Audio decoder source filenames/exact SHA256 are specified in
cmake/AudioCodecs.cmake; download and verify those same files locally.
Dependencies are not downloaded by experimental build/export scripts.

APK assembly also requires Java runtime, ECJ (or compatible Java compiler),
Android SDK platform and build-tools. Actual proof pinned:

| Package | URL | Verified digest |
|---|---|---|
| SDK platform 35 rev 2 | https://dl.google.com/android/repository/platform-35_r02.zip | SHA1 0bb560a90a7a2cbd0dd8348224d518b638fe7949 |
| SDK build-tools 35 | https://dl.google.com/android/repository/build-tools_r35_linux.zip | SHA1 2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc |
| Eclipse JDT compiler 3.39.0 | https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar | SHA1 compared with publisher's .jar.sha1 file |

## Build and export

To reproduce the probe, supply the verified local dependencies from the version directory.
Use a distinct output directory per ABI/profile.

    TRE_ANDROID_ABI=x86_64 TRE_ANDROID_GLES30=1 bash tools/android/build_renderer_probe.sh \
      /path/ndk-r28c /path/cpython-x86_64/prefix /path/nanobind-3.1.0 \
      /path/SDL2 /path/freetype /path/libwebp /path/libjpeg-turbo /path/assimp \
      /path/verified-audio-codecs /path/cmake out/tre-x86_64-gles30

    TRE_ANDROID_ABI=arm64-v8a bash tools/android/build_renderer_probe.sh \
      /path/ndk-r28c /path/cpython-aarch64/prefix /path/nanobind-3.1.0 \
      /path/SDL2 /path/freetype /path/libwebp /path/libjpeg-turbo /path/assimp \
      /path/verified-audio-codecs /path/cmake out/tre-arm64-gles32

Builder writes real tre.cpython-314-<target>-linux-android.so,
APK-friendly native/libtre.so, SDL2 and libc++ shared libraries, link
report and explicit renderer profile. To export a user-selected **trusted**
project directory or .tre archive, pass it explicitly:

    TRE_ANDROID_ABI=x86_64 TRE_ANDROID_TRUST_PROJECT=1 \
    TRE_ANDROID_PACKAGE_ID=org.example.mygame \
    TRE_ANDROID_LABEL="My Game" \
    bash tools/android/build_activity_probe.sh \
      /path/ndk-r28c /path/cpython-x86_64/prefix /path/SDL2 \
      out/tre-x86_64-gles30 /path/android.jar /path/build-tools/35.0.0 \
      /path/ecj-3.39.0.jar out/mygame-android /path/mygame.tre

For a directory, set TRE_ANDROID_ENTRY=main.py or another exact included
file; for a .tre use validated manifest entry (conflicting explicit entry
rejected). Host builder reuses trusted engine project validator, verifies
members/hashes without executing game. Use only source/assets you trust
and have permission to distribute. Project opens only when built Android
Activity explicitly launched; native launcher extracts bundled assets to
app-private storage, sets cwd and sys.path to project root and executes
precisely the declared Python entry. Set save paths under
os.environ["TRE_SAVE_DIR"] for app-private saves independent of versioned
project root.

The local debug key generated under user's state directory (or explicit
TRE_ANDROID_DEBUG_KEYSTORE location), mode 0600, never included in APK
or project assets. No network/upload/release signing. TRE_ANDROID_OVERWRITE=1
explicitly permits replacing an APK in a builder-owned output directory;
unrelated existing directories rejected. Without optional project arg,
the same tool builds the built-in cube/HUD/input diagnostic app.

Install on a matching local emulator or authorized device:

    adb install out/mygame-android/tre-android-probe.apk
    adb shell am start -n org.example.mygame/org.tre.probe.TreActivity
    adb logcat -s TREProbe

A synthetic reusable test project lives in tests/android_project_proof/.
It exercises exact pixels, keyboard/mouse/touch and a bundled nested asset
plus save file. Host archive preparation tests:
python3 tests/android_project_builder.py.

Separate mouse-source instrumentation replay (only against the synthetic
project exported using package org.tre.probe.project, not arbitrary apps):

    bash tools/android/input-test/build.sh /path/android.jar \
      /path/build-tools/35.0.0 /path/ecj-3.39.0.jar \
      /path/existing/local/debug.keystore out/input-test
    adb install out/input-test/mouse-test.apk
    adb shell am instrument -w org.tre.input/org.tre.input.MouseTest
    adb logcat -s TREProbe TREInputTest

## Remaining gaps

- No real ARM64 device rendering/import or GLES3.2 runtime test yet.
  Emulator validated limited GLES30 profile.
- GLES30 disables GPU skinning (CPU instead), wireframe, custom GPU
  texture storage, GPU timers and volumes. GLES32 uses palette texture
  buffers but timers and desktop wireframe remain explicitly unavailable.
  Android adapter choice OS-owned; only default GPU supported.
  Android center mouse locking and multi-window support unavailable.
- Android context loss, Activity recreation, orientation, external
  physical mouse/controller/keyboard combinations, sound devices and
  full codec parity require more platform testing. External subprocess
  video/recording deliberately unsupported on Android without native
  codec backend, including muxMedia (explicit TRE-E003). Android
  extractProject persistent atomic no-overwrite directory publication
  is unavailable (explicit TRE-E003). Verified projectInfo and openProject
  temporary extraction remain available. Android app-private SELinux may deny
  the hardlinks required by packProject's default atomic no-overwrite path;
  this fails with TRE-E011 without replacing anything. Use overwrite=True only
  if replacement is explicitly allowed, or use the desktop exporter.
  Experimental Assimp builder enables selected importers
  (OBJ, glTF, FBX, Collada, 3DS) only; no other format parity claim.
- APK proof targets API24 and local debug signature; not modern Play
  Store targeting/signing/distribution pipeline. Full release signing
  requires developer's own key and explicit release configuration.
  XAPK not standardized Android package; this proof creates genuine
  self-contained APK, not renamed ZIP or untested XAPK/OBB/split bundle.

### Current M5C integrated project proof (API24 x86_64 emulator)

The actual signed debug Activity APK imported the current TRE production
module and activated the verified .tre project, read a nested asset and wrote
an app-private save. The test passed early platform guards, preserved default
no-clobber failure when Android API24 denies hardlinks (target absent),
packed a newly selected private TemporaryDirectory path with explicit
overwrite=True, opened and verified that temporary .tre, and verified raycast
batch identity/distance/miss parity. It rendered at 128x96 with exact cube red
(255,0,0) and HUD blue (0,0,255), handled keyboard input, injected Android
SOURCE_MOUSE BUTTON_PRIMARY and distinct touchscreen id 0, and completed
normally. No physical device is claimed from emulator input. Both x86_64 and
ARM64 full M5C debug APKs were rebuilt, linked, signature v2/v3 verified and
79 native/stdlib ELFs per ABI aligned at least 16 KiB; ARM64 remains unrun.

Proof APK SHA-256 (not production release binaries):
- x86_64 (emulator verified): `6832f66e42984cc9920b676aacaa61217499030d3695e4aad9e9253a82414af7`
- ARM64 (cross-built, not device-tested): `5cda80ee15ca6f1d7a22110d60508c7a4d7a5f732652b12773a26c5c319cb8da`
