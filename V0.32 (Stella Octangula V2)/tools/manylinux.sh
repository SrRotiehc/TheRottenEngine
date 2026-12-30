#!/usr/bin/env bash
# Inside a PyPA manylinux_2_28 container on a clean checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
arch=$(uname -m)
case $arch in x86_64) target=x64;; aarch64) target=arm64;; *) exit 2;; esac
export RUNNER_TEMP="$(mktemp -d)" CMAKE_POLICY_VERSION_MINIMUM=3.5
trap 'rm -rf -- "$RUNNER_TEMP"' EXIT
export PATH=/opt/python/cp312-cp312/bin:/opt/python/cp311-cp311/bin:$PATH
dnf install -y mesa-libGL-devel mesa-libEGL-devel libX11-devel libXext-devel libXcursor-devel \
    libXrandr-devel libXi-devel libXScrnSaver-devel alsa-lib-devel wayland-devel \
    wayland-protocols-devel libxkbcommon-devel zlib-devel
python3.12 -m pip install 'cmake>=3.28,<4' nanobind==3.1.0
source_at() {
    mkdir "$RUNNER_TEMP/src-$1"
    curl --retry 3 -fsSL "https://codeload.github.com/$2/tar.gz/$3" -o "$RUNNER_TEMP/$1.tar.gz"
    tar -xf "$RUNNER_TEMP/$1.tar.gz" -C "$RUNNER_TEMP/src-$1" --strip-components=1
}
source_at jpeg libjpeg-turbo/libjpeg-turbo 1c00544ba99ec151c3f4aa3c93c099f9079950cc
source_at assimp assimp/assimp a79ff6bbce54d3e01186a918dc6374ed55317426
source_at webp webmproject/libwebp 4fa21912338357f89e4fd51cf2368325b59e9bd9
curl --retry 3 -fsSL https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-2.32.10.tar.gz -o "$RUNNER_TEMP/sdl.tar.gz"
echo "5f5993c530f084535c65a6879e9b26ad441169b3e25d789d83287040a9ca5165  $RUNNER_TEMP/sdl.tar.gz" | sha256sum -c -
tar xf "$RUNNER_TEMP/sdl.tar.gz" -C "$RUNNER_TEMP"
cmake -S "$RUNNER_TEMP/SDL2-2.32.10" -B "$RUNNER_TEMP/sdl" -DCMAKE_INSTALL_PREFIX="$RUNNER_TEMP/sdl-out" \
 -DCMAKE_INSTALL_LIBDIR=lib -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build "$RUNNER_TEMP/sdl" --target install --parallel 4
export PKG_CONFIG_PATH="$RUNNER_TEMP/sdl-out/lib/pkgconfig"
export LD_LIBRARY_PATH="$RUNNER_TEMP/sdl-out/lib:${LD_LIBRARY_PATH:-}"
prefix="$RUNNER_TEMP/formats"
mkdir -p "$prefix"/{include,lib}
cmake -S "$RUNNER_TEMP"/src-assimp -B "$RUNNER_TEMP/assimp" -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DASSIMP_NO_EXPORT=ON \
  -DASSIMP_BUILD_TESTS=OFF -DASSIMP_BUILD_ASSIMP_TOOLS=OFF -DASSIMP_BUILD_SAMPLES=OFF \
  -DASSIMP_INSTALL=OFF -DASSIMP_BUILD_ZLIB=OFF -DASSIMP_BUILD_MINIZIP=ON \
  -DASSIMP_WARNINGS_AS_ERRORS=OFF -DASSIMP_BUILD_ALL_IMPORTERS_BY_DEFAULT=OFF \
  -DASSIMP_BUILD_GLTF_IMPORTER=ON -DASSIMP_BUILD_FBX_IMPORTER=ON \
  -DASSIMP_BUILD_COLLADA_IMPORTER=ON -DASSIMP_BUILD_3DS_IMPORTER=ON \
  -DASSIMP_BUILD_PLY_IMPORTER=ON -DASSIMP_BUILD_STL_IMPORTER=ON
cmake --build "$RUNNER_TEMP/assimp" --target assimp --parallel 4
cp -r "$RUNNER_TEMP"/src-assimp/include/assimp "$prefix/include/"
cp -r "$RUNNER_TEMP/assimp/include/assimp/." "$prefix/include/assimp/"
cp "$(find "$RUNNER_TEMP/assimp" -name libassimp.a -print -quit)" "$prefix/lib/"
cmake -S "$RUNNER_TEMP"/src-webp -B "$RUNNER_TEMP/webp" -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
  -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF -DWEBP_BUILD_DWEBP=OFF \
  -DWEBP_BUILD_GIF2WEBP=OFF -DWEBP_BUILD_IMG2WEBP=OFF -DWEBP_BUILD_VWEBP=OFF \
  -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF -DWEBP_BUILD_EXTRAS=OFF
cmake --build "$RUNNER_TEMP/webp" --target webpdecoder --parallel 4
cp -r "$RUNNER_TEMP"/src-webp/src/webp "$prefix/include/"
cp "$(find "$RUNNER_TEMP/webp" -name libwebpdecoder.a -print -quit)" "$prefix/lib/"
cmake -S "$RUNNER_TEMP"/src-jpeg -B "$RUNNER_TEMP/jpeg" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DENABLE_SHARED=OFF -DENABLE_STATIC=ON \
  -DWITH_TOOLS=OFF -DWITH_TESTS=OFF -DWITH_SYSTEM_ZLIB=ON
cmake --build "$RUNNER_TEMP/jpeg" --target turbojpeg-static --parallel 4
mkdir -p "$RUNNER_TEMP/codec/lib" "$RUNNER_TEMP/codec/include"
cp "$RUNNER_TEMP/jpeg/libturbojpeg.a" "$RUNNER_TEMP/codec/lib/"
cp "$RUNNER_TEMP"/src-jpeg/src/turbojpeg.h "$RUNNER_TEMP/codec/include/"
export CMAKE_PREFIX_PATH="$RUNNER_TEMP/codec:$RUNNER_TEMP/formats"
export TRE_STATIC_JPEG=ON CMAKE_BUILD_PARALLEL_LEVEL=2
mkdir -p portable/{raw,wheels} "$RUNNER_TEMP/tre"
output="$PWD/portable"
cp -r src cmake CMakeLists.txt LICENSE tre.cpp Build.sh "$RUNNER_TEMP/tre/"
mkdir -p "$RUNNER_TEMP/tre/tools/networking"
cp tools/networking/tre_net.py "$RUNNER_TEMP/tre/tools/networking/"
cp tools/ray_shader.py "$RUNNER_TEMP/tre/tools/"
cp Compilations/*txt "$output/raw/"
cp "$RUNNER_TEMP/SDL2-2.32.10/LICENSE.txt" "$output/raw/SDL2-LICENSE.txt"
bash "$RUNNER_TEMP/tre/Build.sh"
modules="$RUNNER_TEMP/tre/Compilations"
if [[ $target == arm64 ]]; then modules+="/arm64"; fi
cp "$modules/"*.so "$output/raw/"
for module in "$output/raw/"*.so; do
    patchelf --remove-rpath "$module"
    python3.12 - "$module" <<'PY'
import re,sys,subprocess
table=subprocess.check_output(["readelf","-VW",sys.argv[1]],text=True)
symbols=[tuple(map(int,x.split("."))) for x in re.findall(r'Name: GLIBC_([0-9.]+)',table)]
print(sys.argv[1],max(symbols))
assert max(symbols)<=(2,28)
PY
done
python3.12 cmake/BuildChecks.py manifest "$output/raw"
for v in 3.11 3.12; do
    python3.12 tools/build_wheel.py --platform linux --arch "$target" --python-version "$v" \
      --compilations "$output/raw" --output "$RUNNER_TEMP" --version 0.32.dev1 --revision "$GITHUB_SHA"
done
for wheel in "$RUNNER_TEMP/"*.whl; do
    auditwheel repair --plat "manylinux_2_28_$arch" --wheel-dir "$output/wheels" "$wheel"
done
