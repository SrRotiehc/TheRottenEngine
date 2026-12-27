#!/usr/bin/env bash
# Build pinned native asset libraries in an explicitly chosen workspace.
# Requires the verified Emscripten 5.0.3 SDK already activated, CMake and curl.
set -euo pipefail
if [[ "$#" != 1 ]]; then echo "Usage: $0 /absolute/path/to/web-deps" >&2;exit 2;fi
: "${EMSDK:?Activate the matching Emscripten 5.0.3 SDK first}"
emcc --version | head -n1 | grep -q '5\.0\.3' || { echo "Expected Emscripten 5.0.3" >&2;exit 2; }
mkdir -p "$1"
DEPS="$(cd "$1" && pwd)"
cd "$DEPS"
fetch(){
    local url="$1" file="$2" digest="$3"
    if [[ ! -f "$file" ]]; then
        curl -fL --retry 2 "$url" -o "$file.partial"
        echo "$digest  $file.partial" | sha256sum -c -
        mv "$file.partial" "$file"
    fi
    echo "$digest  $file" | sha256sum -c -
}
fetch https://github.com/assimp/assimp/archive/refs/tags/v6.0.6.tar.gz assimp.tar.gz 5f7ed412b76575621df0525a762b31da5874afff352b3a890c6308db4ac7204c
fetch https://github.com/webmproject/libwebp/archive/refs/tags/v1.6.0.tar.gz libwebp.tar.gz 93a852c2b3efafee3723efd4636de855b46f9fe1efddd607e1f42f60fc8f2136
fetch https://github.com/libjpeg-turbo/libjpeg-turbo/archive/refs/tags/3.1.2.tar.gz libjpeg-turbo.tar.gz 560f6338b547544c4f9721b18d8b87685d433ec78b3c644c70d77adad22c55e6
for file in assimp libwebp libjpeg-turbo; do tar -xzf "$file.tar.gz"; done
embuilder --pic build sdl2 zlib freetype
SYSROOT="$EMSDK/upstream/emscripten/cache/sysroot"
JOBS="${CMAKE_BUILD_PARALLEL_LEVEL:-4}"
emcmake cmake -S assimp-6.0.6 -B assimp-build \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF \
    -DASSIMP_BUILD_TESTS=OFF -DASSIMP_BUILD_ASSIMP_TOOLS=OFF -DASSIMP_INSTALL=OFF \
    -DASSIMP_NO_EXPORT=ON -DASSIMP_BUILD_ALL_IMPORTERS_BY_DEFAULT=OFF \
    -DASSIMP_BUILD_GLTF_IMPORTER=ON -DASSIMP_BUILD_FBX_IMPORTER=ON \
    -DASSIMP_BUILD_STL_IMPORTER=ON -DASSIMP_BUILD_PLY_IMPORTER=ON \
    -DASSIMP_BUILD_COLLADA_IMPORTER=ON -DASSIMP_BUILD_3DS_IMPORTER=ON \
    -DASSIMP_BUILD_ZLIB=OFF -DZLIB_LIBRARY="$SYSROOT/lib/wasm32-emscripten/pic/libz.a" \
    -DZLIB_INCLUDE_DIR="$SYSROOT/include" \
    -DCMAKE_CXX_FLAGS='-fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm' -DCMAKE_C_FLAGS='-fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm'
cmake --build assimp-build --target assimp --parallel "$JOBS"
emcmake cmake -S libwebp-1.6.0 -B webp-build \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF \
    -DWEBP_USE_THREAD=OFF -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF \
    -DWEBP_BUILD_DWEBP=OFF -DWEBP_BUILD_GIF2WEBP=OFF -DWEBP_BUILD_IMG2WEBP=OFF \
    -DWEBP_BUILD_VWEBP=OFF -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF \
    -DWEBP_BUILD_EXTRAS=OFF -DCMAKE_C_FLAGS='-fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm'
cmake --build webp-build --target webpdecoder --parallel "$JOBS"
emcmake cmake -S libjpeg-turbo-3.1.2 -B jpeg-turbo-build \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DENABLE_SHARED=OFF -DENABLE_STATIC=ON -DWITH_SIMD=OFF \
    -DWITH_TURBOJPEG=ON -DWITH_TOOLS=OFF -DWITH_TESTS=OFF -DCMAKE_C_FLAGS='-fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm'
cmake --build jpeg-turbo-build --target turbojpeg-static --parallel "$JOBS"
printf 'Native WASM libraries ready. Set TRE_WEB_DEPS=%s\n' "$DEPS"
