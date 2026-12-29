#!/usr/bin/env bash
# Experimental native renderer cross-build. No desktop build/release paths
# are changed. Supply already checksum-verified source distributions.
set -euo pipefail
if [ "$#" != 11 ]; then
  echo "Usage: $0 NDK_ROOT PYTHON_PREFIX NANOBIND_SOURCE SDL2_SOURCE FREETYPE_SOURCE WEBP_SOURCE JPEG_SOURCE ASSIMP_SOURCE AUDIO_CODECS CMAKE OUTPUT_DIR" >&2
  echo "Set TRE_ANDROID_ABI=x86_64 (default) or arm64-v8a and TRE_ANDROID_GLES30=1 only for the explicit limited CPU-skin fallback." >&2
  exit 2
fi
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
ndk="$(cd "$1" && pwd)";python="$(cd "$2" && pwd)";nb_src="$(cd "$3" && pwd)";sdl="$(cd "$4" && pwd)"
ft="$(cd "$5" && pwd)";webp="$(cd "$6" && pwd)";jpeg="$(cd "$7" && pwd)";assimp="$(cd "$8" && pwd)"
audio="$(cd "$9" && pwd)";cmake="${10}";mkdir -p "${11}";out="$(cd "${11}" && pwd)"
abi="${TRE_ANDROID_ABI:-x86_64}"
case "$abi" in x86_64) target=x86_64;; arm64-v8a) target=aarch64;; *) echo "Unsupported ABI $abi" >&2;exit 2;; esac
if [ "${TRE_ANDROID_GLES30:-0}" = 1 ]; then esflag=(-DTRE_EXPERIMENTAL_GLES30); profile=gles30; else esflag=(); profile=gles32; fi
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
cxx="$bin/${target}-linux-android24-clang++";test -x "$cxx"
test -f "$python/include/python3.14/Python.h"
prefix="$out/deps";mkdir -p "$prefix" "$out/obj" "$out/generated"
jobs="${TRE_ANDROID_JOBS:-4}"
common=(-DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" -DANDROID_ABI="$abi" -DANDROID_PLATFORM=android-24 -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_POLICY_VERSION_MINIMUM=3.5)
build(){
 local name="$1" src="$2";shift 2
 "$cmake" -S "$src" -B "$out/build-$name" "${common[@]}" "$@"
 "$cmake" --build "$out/build-$name" --parallel "$jobs"
 "$cmake" --install "$out/build-$name"
}
build sdl "$sdl" -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_TESTS=OFF
build freetype "$ft" -DBUILD_SHARED_LIBS=OFF -DFT_DISABLE_ZLIB=ON -DFT_DISABLE_BZIP2=ON -DFT_DISABLE_PNG=ON -DFT_DISABLE_HARFBUZZ=ON -DFT_DISABLE_BROTLI=ON
build webp "$webp" -DBUILD_SHARED_LIBS=OFF -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF -DWEBP_BUILD_DWEBP=OFF -DWEBP_BUILD_GIF2WEBP=OFF -DWEBP_BUILD_IMG2WEBP=OFF -DWEBP_BUILD_VWEBP=OFF -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF -DWEBP_BUILD_EXTRAS=OFF -DWEBP_BUILD_LIBWEBPMUX=OFF
build jpeg "$jpeg" -DENABLE_SHARED=OFF -DENABLE_STATIC=ON -DWITH_SIMD=OFF -DWITH_TOOLS=OFF -DWITH_TESTS=OFF
# MVP only: engine's own OBJ loader + selected Assimp importers. Keep
# desktop full-import defaults unchanged; do not advertise parity.
build assimp "$assimp" -DBUILD_SHARED_LIBS=OFF -DASSIMP_BUILD_TESTS=OFF -DASSIMP_BUILD_ASSIMP_TOOLS=OFF -DASSIMP_BUILD_ZLIB=OFF -DASSIMP_BUILD_NO_EXPORT=ON -DASSIMP_BUILD_ALL_IMPORTERS_BY_DEFAULT=OFF -DASSIMP_BUILD_GLTF_IMPORTER=ON -DASSIMP_BUILD_FBX_IMPORTER=ON -DASSIMP_BUILD_COLLADA_IMPORTER=ON -DASSIMP_BUILD_3DS_IMPORTER=ON -DASSIMP_BUILD_OBJ_IMPORTER=ON -DASSIMP_WARNINGS_AS_ERRORS=OFF
python3 - "$root" "$out/generated" <<'PY'
from pathlib import Path
import sys
root,out=map(Path,sys.argv[1:])
for header,var,path,zero in [('TreIcon.h','treIcon','src/tre-icon.png',False),('HanaSource.h','hanaSource','src/Hana.py',True)]:
    data=(root/path).read_bytes()+(b'\0' if zero else b'')
    (out/header).write_text('constexpr unsigned char '+var+'[] = {'+','.join(map(str,data))+'};\n')
PY
# Same dispatcher patch as desktop, applied to a private nanobind source copy.
nb="$out/nanobind-tre"
if [ ! -d "$nb/src" ]; then cp -a "$nb_src" "$nb";fi
python3 "$root/cmake/BindingErrors.py" "$nb_src/src/nb_func.cpp" "$nb/src/nb_func.cpp"
flags=(-std=c++17 -O1 -fPIC -fvisibility=hidden -DNDEBUG -DNB_COMPACT_ASSERTIONS -DNB_DOMAIN=tre_v030 -Wno-deprecated-declarations -ffunction-sections -fdata-sections -I"$out/generated" -I"$python/include/python3.14" -I"$nb/include" -I"$nb/ext/robin_map/include" -I"$prefix/include" -I"$prefix/include/freetype2" -I"$audio" -I"$root/src" -I"$nb/src" "${esflag[@]}")
compile(){ local name="$1" src="$2"; "$cxx" "${flags[@]}" -fno-strict-aliasing -c "$src" -o "$out/obj/$name.o"; }
compile tre "$root/tre.cpp" &
pt=$!
compile nb "$nb/src/nb_combined.cpp" &
pn=$!
for name in MediaPipe Audio AudioDecode Gpu Obj Primitives Physics Animation Scene Image Container Png Jpeg;do compile "$name" "$root/src/$name.cpp";done
wait "$pt";wait "$pn"
ext="tre.cpython-314-${target}-linux-android.so"
"$cxx" -shared -Wl,--gc-sections -Wl,--no-undefined -Wl,--exclude-libs,ALL -Wl,-soname,"$ext" -o "$out/$ext" "$out"/obj/*.o \
  -L"$prefix/lib" -L"$python/lib" -Wl,--start-group -lassimp -lwebpdecoder -lcpufeatures-webp -lturbojpeg -lfreetype -Wl,--end-group \
  -lpython3.14 -lSDL2 -lGLESv3 -lz -lm -ldl -llog -landroid
"$bin/llvm-readelf" -h -l -d --dyn-syms "$out/$ext" >"$out/elf.txt"
grep -q PyInit_tre "$out/elf.txt"
# Also provide an APK-friendly library filename; Python loads explicitly
# using spec_from_file_location("tre", .../libtre.so).
mkdir -p "$out/native"
cp "$out/$ext" "$out/native/libtre.so"
cp "$prefix/lib/libSDL2.so" "$out/native/"
cp "$ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/${target}-linux-android/libc++_shared.so" "$out/native/"
"$bin/llvm-strip" -s "$out/native/libtre.so"
"$bin/${target}-linux-android24-clang" -std=c11 -O2 -I"$python/include/python3.14" "$here/production_import.c" -L"$python/lib" -lpython3.14 -Wl,--no-undefined -o "$out/production_import"
if [ "${TRE_ANDROID_DUAL:-0}" = 1 ];then
  test "$profile" = gles32 || { echo "Use DUAL without GLES30" >&2;exit 2; }
  "$cxx" "${flags[@]}" -DTRE_EXPERIMENTAL_GLES30 -fno-strict-aliasing -c "$root/tre.cpp" -o "$out/tre30.o"
  objects=()
  for object in "$out"/obj/*.o;do if [ "$object" != "$out/obj/tre.o" ];then objects+=("$object");fi;done
"$cxx" -shared -Wl,--gc-sections -Wl,--no-undefined -Wl,--exclude-libs,ALL -Wl,-soname,libtre30.so -o "$out/native/libtre30.so" "$out/tre30.o" "${objects[@]}" \
  -L"$prefix/lib" -L"$python/lib" -Wl,--start-group -lassimp -lwebpdecoder -lcpufeatures-webp -lturbojpeg -lfreetype -Wl,--end-group \
  -lpython3.14 -lSDL2 -lGLESv3 -lz -lm -ldl -llog -landroid
  "$bin/llvm-strip" -s "$out/native/libtre30.so"
  profile=dual
else
  rm -f "$out/native/libtre30.so"
fi
printf '%s\n' "$profile" >"$out/renderer-profile.txt"
echo "Experimental Android TRE module cross-linked. Activity/renderer require separate runtime proof."
