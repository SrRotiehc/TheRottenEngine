# Build the pinned release libraries once. The cache contains no Python files.
param([Parameter(Mandatory)][string]$Prefix,[ValidateSet("x64","ARM64")][string]$Arch="x64")
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$work = Join-Path (Split-Path $Prefix) "tre-deps-$Arch"
New-Item -ItemType Directory -Force "$Prefix/include","$Prefix/lib","$Prefix/bin",$work | Out-Null
function Invoke-Checked {
    $exe = $args[0]
    $options = $args[1..($args.Count-1)]
    & $exe @options
    if ($LASTEXITCODE) { throw "TRE dependency build failed running $exe $options" }
}
function Get-Source([string]$Name, [string]$Repo, [string]$Revision) {
    $src = "$work/$Name"
    Invoke-Checked git init -q $src
    if ($Name -eq 'assimp') {
        Invoke-Checked git -C $src sparse-checkout init --no-cone
        Invoke-Checked git -C $src sparse-checkout set --no-cone '/*' '!/test/' '!/samples/' '!/port/'
    }
    if (!(git -C $src remote | Where-Object { $_ -eq 'upstream' })) {
        Invoke-Checked git -C $src remote add upstream "https://github.com/$Repo.git"
    }
    Invoke-Checked git -C $src fetch -q --depth=1 --filter=blob:none upstream $Revision
    Invoke-Checked git -C $src checkout -q --detach FETCH_HEAD
}
function Build-Library([string]$Name, [string]$Target) {
    $build = "$work/build-$Name"
    Invoke-Checked cmake -S "$work/$Name" -B $build -A $Arch -DBUILD_SHARED_LIBS=OFF @args
    Invoke-Checked cmake --build $build --target $Target --config Release --parallel 4
}
function Copy-Archive([string]$Name, [string]$Mask, [string]$Dest) {
    $file = Get-ChildItem "$work/build-$Name" -Recurse -File -Filter $Mask | Select-Object -First 1
    if (!$file) { throw "Missing $Mask after building $Name" }
    Copy-Item $file.FullName "$Prefix/lib/$Dest.lib"
}
$version = '2.32.10'
Invoke-WebRequest "https://github.com/libsdl-org/SDL/releases/download/release-$version/SDL2-devel-$version-VC.zip" -OutFile "$work/sdl.zip"
if ((Get-FileHash "$work/sdl.zip").Hash -ne 'af347939395a58b365846aaea27391e69f9ec9d4dd650d6ac40802159b418a6e') {
    throw 'TRE could not verify the SDL2 SDK checksum.'
}
Expand-Archive "$work/sdl.zip" -DestinationPath $work -Force
$sdl = "$work/SDL2-$version"
Copy-Item "$sdl/include" "$Prefix/include/SDL2" -Recurse -Force
if ($Arch -eq "ARM64" -and !(Test-Path "$sdl/lib/ARM64/SDL2.lib")) {
    Get-Source sdl-native libsdl-org/SDL "refs/tags/release-$version"
    Build-Library sdl-native SDL2 -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_TESTS=OFF
    Copy-Archive sdl-native SDL2.lib SDL2
    $dll=Get-ChildItem "$work/build-sdl-native" -Recurse -File -Filter SDL2.dll | Select-Object -First 1
    Copy-Item $dll.FullName "$Prefix/bin"
} else {
    Copy-Item "$sdl/lib/$Arch/SDL2.lib" "$Prefix/lib"
    Copy-Item "$sdl/lib/$Arch/SDL2.dll" "$Prefix/bin"
}
$license = Get-ChildItem $sdl -Recurse -Filter 'LICENSE.txt' | Select-Object -First 1
if ($license) { Copy-Item $license.FullName "$Prefix/bin/SDL2-LICENSE.txt" }
else { Invoke-WebRequest "https://raw.githubusercontent.com/libsdl-org/SDL/release-$version/LICENSE.txt" -OutFile "$Prefix/bin/SDL2-LICENSE.txt" }

Get-Source assimp assimp/assimp a79ff6bbce54d3e01186a918dc6374ed55317426
Build-Library assimp assimp -DASSIMP_NO_EXPORT=ON -DASSIMP_BUILD_TESTS=OFF -DASSIMP_INSTALL=OFF `
    -DASSIMP_BUILD_ZLIB=ON -DASSIMP_BUILD_MINIZIP=ON -DASSIMP_WARNINGS_AS_ERRORS=OFF `
    -DASSIMP_BUILD_ALL_IMPORTERS_BY_DEFAULT=OFF -DASSIMP_BUILD_GLTF_IMPORTER=ON `
    -DASSIMP_BUILD_FBX_IMPORTER=ON -DASSIMP_BUILD_COLLADA_IMPORTER=ON `
    -DASSIMP_BUILD_3DS_IMPORTER=ON -DASSIMP_BUILD_PLY_IMPORTER=ON -DASSIMP_BUILD_STL_IMPORTER=ON
Copy-Archive assimp 'assimp*.lib' assimp
Copy-Archive assimp 'zlibstatic.lib' zlibstatic
Copy-Item "$work/assimp/include/assimp" "$Prefix/include" -Recurse -Force
Copy-Item "$work/build-assimp/include/assimp/*" "$Prefix/include/assimp" -Recurse -Force
Copy-Item "$work/assimp/contrib/zlib/zlib.h","$work/build-assimp/contrib/zlib/zconf.h" "$Prefix/include"
Get-Source webp webmproject/libwebp 4fa21912338357f89e4fd51cf2368325b59e9bd9
Build-Library webp webpdecoder -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF `
    -DWEBP_BUILD_DWEBP=OFF -DWEBP_BUILD_GIF2WEBP=OFF -DWEBP_BUILD_IMG2WEBP=OFF `
    -DWEBP_BUILD_VWEBP=OFF -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF -DWEBP_BUILD_EXTRAS=OFF
Copy-Archive webp '*webpdecoder.lib' webpdecoder
Copy-Item "$work/webp/src/webp" "$Prefix/include" -Recurse -Force
Get-Source jpeg libjpeg-turbo/libjpeg-turbo 1c00544ba99ec151c3f4aa3c93c099f9079950cc
# libspng is configured before FindZLIB runs in libjpeg-turbo 3.2.2.
# Provide the same zlib headers to that nested project.
$headers = "$Prefix/include".Replace('\','/')
Set-Content "$work/headers.cmake" ('include_directories("' + $headers + '")')
Build-Library jpeg turbojpeg-static "-DCMAKE_PROJECT_INCLUDE=$work/headers.cmake" -DENABLE_SHARED=OFF -DENABLE_STATIC=ON -DWITH_TOOLS=OFF -DWITH_TESTS=OFF -DWITH_SYSTEM_ZLIB=ON "-DZLIB_LIBRARY=$Prefix/lib/zlibstatic.lib" "-DZLIB_INCLUDE_DIR=$Prefix/include"
Copy-Archive jpeg '*turbojpeg*.lib' turbojpeg
Copy-Item "$work/jpeg/src/turbojpeg.h" "$Prefix/include"
Set-Content "$Prefix/complete" (Get-FileHash $PSCommandPath).Hash
