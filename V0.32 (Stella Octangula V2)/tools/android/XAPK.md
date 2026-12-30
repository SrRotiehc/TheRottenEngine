# Local XAPK export (single-APK v2 profile)

TRE's Android builder creates a self-contained signed APK per ABI. The optional
`tools/android/xapk.py` wrapper packages **one of those finalized APKs**, without
altering, re-signing, or executing it. It uses Python 3.11+ and the Android SDK
Build Tools (`aapt2`, `apksigner`; tested with 35.0.0) on the Linux build host.
A PNG icon must be supplied explicitly (TRE includes `src/tre-icon.png`); it
must be at most 1024x1024 and 4 MiB. Use an icon you are authorized to distribute.

After building and signing the APK, run the following commands from `V0.32 (Stella Octangula V2)`.

```sh
python3 tools/android/xapk.py pack build/tre-android-probe.apk game.xapk \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0" --icon src/tre-icon.png
python3 tools/android/xapk.py verify game.xapk \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0"
python3 tools/android/xapk.py extract game.xapk recovered.apk \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0"
sha256sum build/tre-android-probe.apk recovered.apk
```

`pack`, `verify`, and `extract` print the manifest. Existing artifacts are never
replaced unless `--overwrite` is explicitly supplied to pack/extract. Without
it, atomic hardlink publication is required on the local output filesystem;
errors leave existing outputs intact. Extract publishes **only the APK** to the
explicit output path; it never extracts arbitrary ZIP entries. Verify/extract
accept this TRE profile, not arbitrary third-party XAPK archives.

The v2 ZIP layout is `manifest.json`, `icon.png`, and `<package_name>.apk`. Its
manifest's `split_apks` records the single `base` file; `native_code` reports
ABIs actually present under `lib/` in the signed APK. SDK package/version/label,
minimum/target API and permissions come from `aapt2`, not user guesses. The
additional `tre_sha256` field records the exact original APK bytes. Every
operation verifies the APK with Android SDK `apksigner`. The outer ZIP is **not**
separately signed and is not a substitute for verifying APK signer identity.
The SHA is integrity metadata, not a trusted externally signed assertion.

For the narrow TRE profile, the ZIP must use ordinary unencrypted stored files,
with three entries, no duplicate/path traversal/symlink entries, no ZIP64 or
comments, and bounded directory/manifest/icon/APK size (2 GiB APK maximum).
Metadata and hash are rechecked against the embedded signed APK before publish.
The tool rejects known split-required APKs; it does not create configuration
splits, combine independent full APKs of different ABIs, make OBB files, create
AABs, or choose an ABI at install time. Export one XAPK per finalized APK/ABI.
APK remains preferable for direct Android install; you can recover the verified
original with `extract` and use Android's ordinary package installer or `adb`.

## Format and verification boundaries

XAPK is an APKPure-origin third-party format, not an Android platform standard.
The [vendor's explanation](https://apkpure.net/articles/apk-vs-xapk-difference-install)
describes a v2 manifest with the base APK and configuration splits, and
[OWASP's format overview](https://mas.owasp.org/MASTG/techniques/android/MASTG-TECH-0145/)
documents the single-APK case. The independent open-source [apkfile](https://github.com/david-lev/apkfile)
reader (PyPI `apkfile==1.4.2`) accepts the v2 structure and parses the base APK
itself via androguard. This narrow interoperability is verified; installation
through the proprietary APKPure or other commercial installer has **not** been
tested. Do not infer marketplace acceptance. Standard [APK distribution](https://developer.android.com/distribute/marketing-tools/alternative-distribution)
remains the Android-supported route.

## Integration tests

Use the actual SDK tools and a locally signed standalone APK (no third-party app,
private signing key, network upload or installer needed):

```sh
python3 -m venv .xapk-test-env
.xapk-test-env/bin/pip install apkfile==1.4.2 # optional independent reader
.xapk-test-env/bin/python tests/xapk.py build/tre-android-probe.apk \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0" \
  --icon src/tre-icon.png --independent
```

The test compares SHA-256, verifies pack/verify/extract, atomic no-clobber and
explicit replacement, rejects altered signatures even when the outer hash is
recomputed, mismatched metadata/hashes, malformed manifest, extra/duplicate ZIP
entries, traversal, symlinks, compression outside profile and corrupt icon
header. The optional independent reader verifies v2 package/version/min API and
ABI metadata against the base APK itself. The required runtime tool has no
Python third-party dependencies. The reader is a test-only dependency.

Initial host test used a real aapt2-compiled Android manifest from TRE's own
`tools/android/activity/AndroidManifest.xml`, signed with a disposable local
key: `INDEPENDENT_XAPK_PARSER_OK org.tre.probe 1 24 ()` and
`TRE_XAPK_ROUNDTRIP_REJECTION_OK`. This small metadata-only fixture has no native
engine payload and is not a playable APK. No private key or fixture is shipped.

For CI or host-only verification without a prebuilt engine, omit the APK and
supply an installed Android platform jar. This generates a disposable test
keystore and two real SDK-compiled APK manifests in a private temporary
directory, tests the standalone one, rejects an unsigned APK and a signed
base that requires splits; cleanup is automatic. `--independent` is optional.

```sh
python3 tests/xapk.py --android-jar "$ANDROID_HOME/platforms/android-35/android.jar" \
  --build-tools "$ANDROID_HOME/build-tools/35.0.0" --icon src/tre-icon.png
```

Verified locally using Build Tools 35.0.0, platform 35, Java keytool, and
independent reader apkfile 1.4.2: `INDEPENDENT_XAPK_PARSER_OK org.tre.xapk.fixture
42 24 ()`, `TRE_XAPK_ROUNDTRIP_REJECTION_OK`, and
`TRE_XAPK_UNSIGNED_AND_SPLIT_REQUIRED_REJECTED`. The host test also passed for a
locally compiled x86_64 Android NDK shared-library fixture; independent reader
reported `(Abi.X86_64,)`. None of these metadata fixtures is a playable game.

### Full TRE Android APK/XAPK roundtrip

The actual updated TRE Activity exporter produced standalone, locally signed
synthetic-project APKs containing Android CPython, SDL, native TRE renderer,
project and assets. Both APKs were wrapped, extracted, compared byte-for-byte
with originals and reverified by SDK `apksigner` (V2/V3 signatures). Independent
`apkfile==1.4.2` parsed package `org.tre.probe.project`, label `TRE Android runtime
proof`, version 1, min SDK 24, exact CPU ABI and zero split APKs for both.

| Build | Original/extracted APK SHA-256 | XAPK SHA-256 |
|---|---|---|
| x86_64 GLES 3.0 probe | `e6eef3ad33d0b387ba8ed2d16a97c861e305faa75b194d02f07160735f1d5a60` | `5e19262674c3899f322b115cf095107a72794437cae38d2b4d796b67ce77ea67` |
| arm64-v8a GLES 3.2 probe | `450e4027350692c47b29b316b02e5acd20256526ee38ad3eb92028e29b1bfc2d` | `439e86d87ec7c304ec88524f6d937fdd74c4ee9db496006a2805da22438d7e9e` |

These are synthetic local debug artifacts, not marketplace releases. APK
signatures and identity survive packaging; the XAPK itself is not signed.
The ARM64 package has a real cross-built native module but has not been
executed on an ARM64 physical device. Commercial XAPK installer behavior
remains unverified.

The x86_64 APK **extracted from the XAPK** (not the original build output) was
installed by Android's package manager on the API 24 emulator; the install
returned `Success` and the TRE Activity was launched. This confirms the
container can be recovered to an Android-installable original. Independent
reader and Android package manager validate different layers; neither is the
proprietary APKPure installer.
The first emulator run reached `TRE_ANDROID_ACTIVITY_IMPORT_OK`, project
entry, `TRE_PROJECT_ASSET_AND_SAVE_OK`, and platform guards, but the synthetic
project's then-current no-clobber filesystem assertion stopped on API 24's
`ENOSYS` for atomic no-replace rename. This is not an XAPK extraction or APK
signature failure. Do not treat this particular artifact as a complete
renderer/gameplay test. Follow the Android runtime guide for revised proof.

### Revised no-clobber-safe synthetic project

After revising the Android synthetic project to explicitly check the old
kernel failure and use an opted-in new-file overwrite for the test, both
full debug APKs were rebuilt with the current Activity exporter, wrapped and
extracted byte-identically. Both revised package manifests were independently
read successfully by apkfile and each extracted APK passed SDK signing checks.

| Build | Original/extracted APK SHA-256 | XAPK SHA-256 |
|---|---|---|
| x86_64 GLES 3.0 probe (revised) | `5ffd7e04d461a5ba28af15b7bc9f39c8a130b9b9f10d7b28dc92fe8e7eac813c` | `705d719f152f57710627f86c37a8453a6f31c2ae210522ac4d8fed5d835bba6e` |
| arm64-v8a GLES 3.2 probe (revised) | `d906a41872afcc498623d00088be5075b94406c52cf254d454fee6bfa214b8e7` | `65edf1970a4c7840b53a1bda74bbe50659d1f53eb3dbb02a5c1941e36655e59a` |

### Final v2 runtime proof artifacts

The startup test was corrected to isolate prior save state and write the
synthetic save atomically. The current debug APKs were rebuilt, independently
parsed as single-APK XAPK v2, extracted byte-identically and verified again
by Android Build Tools. The x86_64 V2 APK passed startup on the actual API 24
emulator: project assets/save, fail-safe legacy no-clobber handling, PNG/WAV/font
operations and exact red cube/blue HUD renderer pixels. This establishes working
native runtime in the tested GLES 3.0 emulator profile; ARM64 is cross-built
but still not executed on physical hardware. Proprietary XAPK installer and
multi-split compatibility remain untested.

| Build | Original/extracted APK SHA-256 | XAPK SHA-256 |
|---|---|---|
| x86_64 final v2 | `77edfcdb2b3ade3307daed7b9267dff9e2bec66e07aacacab775d0a8e5cf7a2a` | `721081cd039e46a862d63223fbf2c7713e86522e0ac8197314f0c8baf5bbb1a8` |
| arm64-v8a final v2 | `b5ae4a56dd97231b7048dc47240ee395a9c75e137e9dc8e2639eaa496a69fa34` | `ae79fd8743738493128ee7a8e95e484280eab4f131dd3e2fea23c44938ebcd16` |
