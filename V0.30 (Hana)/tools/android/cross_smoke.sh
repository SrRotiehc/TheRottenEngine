#!/usr/bin/env bash
# Build the isolated physics portability probe using an already pinned NDK,
# Android CPython prefixes and nanobind source. No SDK, APK or app needed.
set -euo pipefail
if [ "$#" != 5 ]; then
    printf 'Usage: %s NDK_ROOT PYTHON_ARM64_PREFIX PYTHON_X86_64_PREFIX NANOBIND_SOURCE OUTPUT_DIR\n' "$0" >&2
    exit 2
fi
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
NDK="$(cd "$1" && pwd)"
ARM="$(cd "$2" && pwd)"
X64="$(cd "$3" && pwd)"
NB="$(cd "$4" && pwd)"
mkdir -p "$5"
OUT="$(cd "$5" && pwd)"
BIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
for spec in "arm64-v8a:aarch64:$ARM" "x86_64:x86_64:$X64"; do
    IFS=: read -r abi target prefix <<<"$spec"
    CXX="$BIN/${target}-linux-android24-clang++"
    dst="$OUT/$abi"; mkdir -p "$dst"
    echo "=== $abi / API 24 / target Python 3.14 ==="
    test -x "$CXX"
    test -f "$prefix/include/python3.14/Python.h"
    test -f "$prefix/lib/libpython3.14.so"
    # Real physics test suite, statically linked (can execute on matching
    # Linux kernel as an isolated Bionic executable, not an Android app).
    "$CXX" -std=c++17 -O2 -static "$ROOT/src/Physics.cpp" \
        "$ROOT/tests/physics.cpp" -o "$dst/physics_test_static"
    # Real shared native module with a C ABI diagnostic entry point.
    "$CXX" -std=c++17 -O2 -fPIC -fvisibility=hidden -shared -static-libstdc++ \
        -I"$ROOT/src" "$HERE/physics_probe.cpp" "$ROOT/src/Physics.cpp" \
        -Wl,-soname,libtre_physics_probe.so -Wl,--no-undefined \
        -o "$dst/libtre_physics_probe.so"
    # Actual pinned nanobind source compiled against Android CPython headers.
    flags=(-std=c++17 -O2 -fPIC -fvisibility=hidden -DNB_COMPACT_ASSERTIONS
        -I"$prefix/include/python3.14" -I"$NB/include" -I"$NB/ext/robin_map/include")
    "$CXX" "${flags[@]}" -DNDEBUG -fno-strict-aliasing -ffunction-sections -fdata-sections \
        -c "$NB/src/nb_combined.cpp" -o "$dst/nb_combined.o"
    "$CXX" "${flags[@]}" -c "$HERE/python_probe.cpp" -o "$dst/python_probe.o"
    ext="tre_android_probe.cpython-314-${target}-linux-android.so"
    "$CXX" -shared -static-libstdc++ -Wl,--gc-sections -Wl,--no-undefined \
        -L"$prefix/lib" -L"$dst" "$dst/python_probe.o" "$dst/nb_combined.o" \
        -lpython3.14 -ltre_physics_probe -Wl,-soname,"$ext" -o "$dst/$ext"
    "$BIN/${target}-linux-android24-clang" -std=c11 -O2 \
        -I"$prefix/include/python3.14" "$HERE/python_runner.c" \
        -L"$prefix/lib" -lpython3.14 -Wl,--no-undefined -o "$dst/python_runner"
    "$BIN/llvm-readelf" -h -l -d --dyn-syms "$dst/libtre_physics_probe.so" "$dst/$ext" >"$dst/elf.txt"
    grep -q 'PyInit_tre_android_probe' "$dst/elf.txt"
    grep -q 'tre_android_physics_probe' "$dst/elf.txt"
    # No host glibc lib names, target dependencies only.
    if grep -E 'NEEDED.*\[(libc\.so\.6|libstdc\+\+\.so\.6|libpthread\.so\.0|libm\.so\.6)\]' "$dst/elf.txt"; then
        echo "Host Linux library linked into Android probe" >&2; exit 1
    fi
    case "$abi" in
        arm64-v8a) grep -q 'Machine:.*AArch64' "$dst/elf.txt";;
        x86_64) grep -q 'Machine:.*Advanced Micro Devices X86-64' "$dst/elf.txt";;
    esac
    # Every native LOAD segment must be aligned for Android 16 KiB devices.
    python3 - "$BIN/llvm-readelf" "$dst/libtre_physics_probe.so" "$dst/$ext" <<'PY'
import subprocess,sys
for path in sys.argv[2:]:
    rows=subprocess.check_output([sys.argv[1],"-lW",path],text=True).splitlines()
    segments=[row for row in rows if row.strip().startswith("LOAD ")]
    assert segments and all(int(row.split()[-1],16)>=16384 for row in segments),(path,segments)
    print(path,"ELF LOAD alignment >=16 KiB")
PY
    rm "$dst/nb_combined.o" "$dst/python_probe.o"
done
echo "Cross-compiled probes; native app/extension import NOT verified."
