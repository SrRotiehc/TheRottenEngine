# Android native CPU and embedded Python portability proof

Status: **native physics and a small nanobind extension proven in Android
x86_64 API 24; ARM64 CPU physics proven under QEMU user mode.**
This is not a full TRE build, an SDLActivity application, a game APK, or an
Android graphics compatibility claim. The earlier GLES shader probe is separate.

## Pinned inputs

Downloaded from the publishers and verified before extraction:

| Component | URL / version | Verified digest |
|---|---|---|
| Android NDK r28c (28.2.13676358) | https://dl.google.com/android/repository/android-ndk-r28c-linux.zip | SHA1 `a7b54a5de87fecd125a17d54f73c446199e72a64` (Google repository2-1.xml) |
| CPython 3.14.11 aarch64 | https://www.python.org/ftp/python/3.14.11/python-3.14.11-aarch64-linux-android.tar.gz | SHA256 `7d4ee7897a964d7045a4f0938d19491583a5e747165d69ad25dfa038189e8ab4` |
| CPython 3.14.11 x86_64 | https://www.python.org/ftp/python/3.14.11/python-3.14.11-x86_64-linux-android.tar.gz | SHA256 `01b813a6500a0408a5294883dec293ccd8aff1c8a906e4701aa097176c4b0cd0` |
| nanobind 3.1.0 source dist | https://pypi.org/project/nanobind/3.1.0/ | SHA256 `6661e3dc1434d78781ccf7913442d90361dab395c3424efadb63bbb6ddea7ea3` |
| Android API24 x86_64 default system image | https://dl.google.com/android/repository/sys-img/android/x86_64-24_r08.zip | SHA1 `f6559e1949a5879f31a9662f4f0e50ad60181684` |
| Android emulator 37.4.5 / build 17302827 | https://dl.google.com/android/repository/emulator-linux_x64-17302827.zip | SHA1 `353722f5ea175d007df3dab42df06b362f51bead` |
| Android platform-tools 37.0.4 | https://dl.google.com/android/repository/platform-tools_r37.0.4-linux.zip | SHA1 `ea47cb02c83c6194957d618fe62c3d68bccd7f38` |
| Debian QEMU-user 10.0.13+ds-0+deb13u1 amd64 | https://deb.debian.org/debian/pool/main/q/qemu/qemu-user_10.0.13+ds-0+deb13u1_amd64.deb | SHA256 `ca6ede739327a20ae5a3498230c8a3a9a072c586e131bc6bcc1201eb1725e336` |

NDK SHA1 and emulator/image/tool hashes were compared against the official
[SDK metadata](https://dl.google.com/android/repository/repository2-1.xml) and
[system-image metadata](https://dl.google.com/android/repository/sys-img/android/sys-img2-1.xml).
Python hashes are listed on [python.org's release page](https://www.python.org/downloads/release/python-31411/).
The nanobind SHA256 comes from [PyPI JSON](https://pypi.org/pypi/nanobind/3.1.0/json);
the QEMU package digest from Debian trixie Packages metadata. These inputs
are not redistributed here. The Android Python build config confirms API24
and target-specific CPython 3.14 suffix.

Physics tested unchanged real engine source:
- `src/Physics.cpp` SHA256
  `4a221b418bf4ce093cb24557e5203e81fbc52a4f02f1b73b63e42d38a3dfcf24`
- `tests/physics.cpp` SHA256
  `92aa45cff191d29ceeb2b3b3b5e1387993d3d88bde62f8b4b2e6c42c450ed86c`

## Cross-compile

After extracting the verified NDK, both official Android Python packages
(each contains a `prefix` folder), and the nanobind sdist:

```sh
bash tools/android/cross_smoke.sh \
  /path/android-ndk-r28c /path/arm64/prefix /path/x86_64/prefix \
  /path/nanobind-3.1.0 out/android-probe
```

The script links production Physics.cpp with the existing native test suite
for both ABIs, and builds real `libtre_physics_probe.so`, an Android
`tre_android_probe.cpython-314-<target>-linux-android.so` nanobind module
linked to the official target libpython, and a C embedding runner. It uses
NDK API24, checks both exported entry points, no host glibc dependency,
and >=16KiB ELF LOAD alignment. The module is a probe only: do not substitute
it for `tre` or package it as a game.

Observed results:

```text
x86_64   Android API24 static physics test: NATIVE_PHYSICS_OK
arm64-v8a Android API24 static physics test (QEMU-user): NATIVE_PHYSICS_OK
arm64-v8a libtre_physics_probe.so ELF LOAD alignment >=16 KiB
arm64-v8a tre_android_probe.cpython-314-aarch64-linux-android.so ELF LOAD alignment >=16 KiB
x86_64 libtre_physics_probe.so ELF LOAD alignment >=16 KiB
x86_64 tre_android_probe.cpython-314-x86_64-linux-android.so ELF LOAD alignment >=16 KiB
```

For the static tests, the x86_64 Bionic executable also runs directly on
a matching Linux kernel. The ARM64 executable ran with extracted
`qemu-aarch64` from the listed QEMU-user package (not an Android OS).
The x86_64 embedding runner separately imported the extension using the
API24 Android dynamic linker and genuine Bionic system libraries extracted
from the official emulator image on a Linux kernel:

```text
ANDROID_CPYTHON_PHYSICS_OK 0.500000000 0.000000000 2.000000000
```

The values are settled sphere height, vertical velocity and ray-hit
distance. That run is genuine Android userspace/ABI, not the full Android OS.

## Actual Android emulator execution

The development host lacks VMX/SVM and /dev/kvm. Normal `-accel off` launch
was rejected by the emulator. The emulator itself suggested the explicit
forced TCG opt-in `ANDROID_I_WANT_MY_TCG=yes`. A private AVD with API24
x86_64 default system image, two CPU cores, 1024 MiB RAM, no GUI/audio,
SwiftShader and no snapshot successfully booted, with no KVM:

```sh
ANDROID_I_WANT_MY_TCG=yes emulator -avd TRE_API24 -no-window -no-audio \
  -no-boot-anim -no-snapshot -accel off -gpu swiftshader \
  -memory 1024 -cores 2 -port 5558
adb -s emulator-5558 shell getprop sys.boot_completed
adb -s emulator-5558 shell getprop ro.build.version.sdk
```

For reproducibility the AVD points at
`system-images/android-24/default/x86_64/`. Set SDK and AVD directories
to private writable locations. The actual test boot returned 1 and API24.
Copy the CPython prefix dereferencing symlinks before transfer
(the API24 adb shell does not allow all symlinks in an adb push).

```sh
mkdir -p payload/python payload/ext
cp -aL /path/x86_64/prefix/lib payload/python/
cp out/android-probe/x86_64/{libtre_physics_probe.so,tre_android_probe.cpython-314-x86_64-linux-android.so} payload/ext/
cp out/android-probe/x86_64/{python_runner,physics_test_static} payload/
adb -s emulator-5558 shell 'mkdir -p /data/local/tmp/treprobe/python/lib /data/local/tmp/treprobe/ext'
adb -s emulator-5558 push payload/python/lib/. /data/local/tmp/treprobe/python/lib/
adb -s emulator-5558 push payload/ext/. /data/local/tmp/treprobe/ext/
adb -s emulator-5558 push payload/python_runner payload/physics_test_static /data/local/tmp/treprobe/
adb -s emulator-5558 shell 'chmod 755 /data/local/tmp/treprobe/python_runner /data/local/tmp/treprobe/physics_test_static'
adb -s emulator-5558 shell /data/local/tmp/treprobe/physics_test_static
adb -s emulator-5558 shell 'LD_LIBRARY_PATH=/data/local/tmp/treprobe/python/lib:/data/local/tmp/treprobe/ext /data/local/tmp/treprobe/python_runner /data/local/tmp/treprobe/python /data/local/tmp/treprobe/ext'
```

Observed in the **Android OS** shell:

```text
ANDROID_BOOT_OK
24
NATIVE_PHYSICS_OK
WARNING: linker: /data/local/tmp/treprobe/python_runner: unsupported flags DT_FLAGS_1=0x8000001
ANDROID_CPYTHON_PHYSICS_OK 0.500000000 0.000000000 2.000000000
```

The linker warning from the older API24 loader did not prevent execution.
The ARM64 CPython extension is cross-linked but its import has not been
tested on an actual ARM64 Android device. The emulator's SwiftShader
reported GLES 3.0, not 3.2, so the renderer remains unverified in Android.
No APK or Activity was built. All platform lifecycle, codec, graphics,
asset and packaging acceptance gates in the Android port plan still apply.
