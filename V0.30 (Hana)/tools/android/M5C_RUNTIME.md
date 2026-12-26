# M5C Android retest

The M5C current native source, with Android platform guards, was rebuilt
for NDK r28c / Android API 24 / CPython 3.14.11. This is a repeat of the
experimental renderer/local debug APK proof, not a release certification.

- Native C++17 syntax: x86_64 and aarch64, GLES 3.2 and explicit GLES 3.0
  profiles, four checks passed. Desktop C++17 syntax also passed.
- Full native engine modules cross-linked with no undefined link symbols:
  x86_64 GLES 3.0, aarch64 GLES 3.2. All LOAD alignments 0x4000.
- Current native physics and raycast_batch assertion suites passed for
  both NDK targets: x86_64 static Android Bionic executable on matching
  Linux kernel and aarch64 static executable via QEMU-user. These runs
  are not measurements of Android phone performance.
- Host Android project preparation tests passed with the M5C archive
  validator (trusted directory, .tre archive, deterministic payload,
  wrong entry, invalid archive and non-overwrite).
- Both local debug APKs assembled and passed v2/v3 signature verification,
  16 KiB APK zip alignment and all 79 packaged native ELF alignments.
  No release key or SDK binaries included.

Actual Android API24 x86_64 emulator / forced TCG / GLES30 runtime,
using the reusable official .tre project exporter and separate Android
SOURCE_MOUSE instrumentation. The test project includes a nested asset,
app-private save, platform guards, current batch raycast, exact 3D/HUD
pixels, and independent keyboard/mouse/touch assertions:

    TRE_ANDROID_ACTIVITY_IMPORT_OK
    TRE_ANDROID_PROJECT_ENTRY .../main.py
    TRE_PROJECT_ASSET_AND_SAVE_OK
    TRE_ANDROID_PLATFORM_GUARDS_OK
    TRE_ANDROID_ATOMIC_NOCLOBBER_UNAVAILABLE
    TRE_ANDROID_TEMP_PROJECT_OK
    TRE_ANDROID_RAYCAST_BATCH_OK
    TRE_ANDROID_PROJECT_RENDER_OK (128, 96, (255, 0, 0), (0, 0, 255))
    TRE_ANDROID_KEYBOARD_OK
    TRE_ANDROID_MOUSE_OK (9, 26)
    MOUSE_PRIMARY_INJECTION true true
    TRE_ANDROID_TOUCH_OK [(0, 0, 0.2750000059604645, 0.2982456088066101, 1.0)]
    TRE Android Activity script finished
    M5C_ANDROID_PROJECT_ALL_OK

The test specifically ignores SDL's synthetic mouse-to-touch ID -1, so
the touch marker independently verifies a true touchscreen-source
event (id 0). The script exits as soon as all input assertions pass;
instrumentation touch-up may therefore report false after the Activity
has ended.

Android API24 app-private SELinux denied the hardlink used by the
default atomic no-clobber packProject method. The test verified TRE-E011
and that no destination was created, then explicitly selected
overwrite=True for a nonexistent archive in its own new private
temporary directory; packing, projectInfo and openProject verified
temporary extraction all succeeded. No no-clobber guarantee was
weakened. New persistent extractProject and muxMedia calls immediately
reject on Android with TRE-E003, before filesystem changes.

Local proof APK hashes (debug signing, not user-game or public releases):

| ABI/profile | SHA256 | Runtime |
|---|---|---|
| x86_64 GLES30 | 6832f66e42984cc9920b676aacaa61217499030d3695e4aad9e9253a82414af7 | Actual Android API24 emulator PASS |
| arm64-v8a GLES32 | 5cda80ee15ca6f1d7a22110d60508c7a4d7a5f732652b12773a26c5c319cb8da | Real cross-built module/APK; device untested |

See RENDERER_PROBE.md for build/export instructions, explicit profile
limits and remaining physical-device, production release signing, XAPK,
graphics/lifecycle and codec work.
