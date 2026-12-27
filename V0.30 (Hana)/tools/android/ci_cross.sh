#!/usr/bin/env bash
# Only the CI job fetches dependencies. Local exporters remain offline.
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$PWD"
work="$RUNNER_TEMP/hana-mobile"
mkdir -p "$work"
fetch(){
    curl --retry 3 -fsSL "$2" -o "$work/$1"
    echo "$3  $work/$1" | sha256sum -c -
}
src(){
    fetch "$1.tgz" "$2" "$3"
    mkdir -p "$work/$1"
    tar -xf "$work/$1.tgz" -C "$work/$1" --strip-components=1
}
sdk="$ANDROID_HOME"
ndk="$sdk/ndk/28.2.13676358"
"$sdk/cmdline-tools/latest/bin/sdkmanager" "ndk;28.2.13676358" "platforms;android-35" "build-tools;35.0.0"
fetch bundle.jar https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar a099cfa1543f55593bc2ed16a70a7c67fe54b1747bb7301f37fdfd6d91028e29
src sdl https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-2.32.10.tar.gz 5f5993c530f084535c65a6879e9b26ad441169b3e25d789d83287040a9ca5165
src freetype https://codeload.github.com/freetype/freetype/tar.gz/37515cf56ba3349656049edbed89ffc6f6466f2d 9efee8b0508e142f38d1c7e2e192d3e5041aa4bbf6c2ab1a901518211f76a914
src assimp https://codeload.github.com/assimp/assimp/tar.gz/refs/tags/v5.4.3 66dfbaee288f2bc43172440a55d0235dfc7bf885dda6435c038e8000e79582cb
src webp https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.5.0.tar.gz 7d6fab70cf844bf6769077bd5d7a74893f8ffd4dfb42861745750c63c2a5c92c
src jpeg https://codeload.github.com/libjpeg-turbo/libjpeg-turbo/tar.gz/refs/tags/3.1.2 560f6338b547544c4f9721b18d8b87685d433ec78b3c644c70d77adad22c55e6
src nb https://files.pythonhosted.org/packages/source/n/nanobind/nanobind-3.1.0.tar.gz 6661e3dc1434d78781ccf7913442d90361dab395c3424efadb63bbb6ddea7ea3
cmake -P cmake/AudioCodecs.cmake
build(){
    local cpu=$1 abi=$2
    fetch "$cpu.tgz" "https://www.python.org/ftp/python/3.14.11/python-3.14.11-$cpu-linux-android.tar.gz" "$3"
    mkdir -p "$work/$cpu"
    tar -xf "$work/$cpu.tgz" -C "$work/$cpu"
    header=$(find "$work/$cpu" -name Python.h -print -quit)
    test -f "$header"
    prefix=$(dirname "$(dirname "$(dirname "$header")")")
    ln -s "$prefix" "$work/python-$cpu"
    TRE_ANDROID_ABI="$abi" TRE_ANDROID_DUAL=1 bash tools/android/build_renderer_probe.sh "$ndk" "$prefix" \
        "$work/nb" "$work/sdl" "$work/freetype" "$work/webp" "$work/jpeg" "$work/assimp" \
        "$root/.build/audio-codecs" "$(command -v cmake)" "$work/engine-$cpu"
}
build x86_64 x86_64 01b813a6500a0408a5294883dec293ccd8aff1c8a906e4701aa097176c4b0cd0
build aarch64 arm64-v8a 7d4ee7897a964d7045a4f0938d19491583a5e747165d69ad25dfa038189e8ab4
export TRE_ANDROID_SECOND_ENGINE="$work/engine-aarch64" TRE_ANDROID_SECOND_PYTHON="$work/python-aarch64"
# Use the same SDK behavior as a release while retaining the debug signing key.
export TRE_ANDROID_TARGET_SDK=35
export TRE_ANDROID_BUNDLETOOL="$work/bundle.jar"
for format in apk aab; do
    TRE_ANDROID_FORMAT=$format bash tools/android/build_activity_probe.sh "$ndk" "$work/python-x86_64" \
        "$work/sdl" "$work/engine-x86_64" "$sdk/platforms/android-35/android.jar" "$sdk/build-tools/35.0.0" \
        javac "$root/mobile-out"
done
