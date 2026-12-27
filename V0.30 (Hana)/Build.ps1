param([string]$Python311, [string]$Python312,
      [string]$Prefix = "$PSScriptRoot/.build/windows-deps",
      [switch]$DependenciesOnly,[ValidateSet("x64","ARM64")][string]$Arch="x64")
if ($Arch -eq "ARM64" -and !$PSBoundParameters.ContainsKey("Prefix")) {
    $Prefix = "$PSScriptRoot/.build/windows-deps-arm64"
}
$ErrorActionPreference = 'Stop'
$checks = Join-Path $PSScriptRoot 'cmake/BuildChecks.py'
if (!$DependenciesOnly) {
    if (!$Python311) { $Python311 = py -3.11 -c 'import sys; print(sys.executable)' }
    if (!$Python312) { $Python312 = py -3.12 -c 'import sys; print(sys.executable)' }
    & $Python311 -ISB $checks python 3.11
    if ($LASTEXITCODE) { throw 'TRE needs 64-bit CPython 3.11.' }
    & $Python312 -ISB $checks python 3.12
    if ($LASTEXITCODE) { throw 'TRE needs 64-bit CPython 3.12.' }
    $nbVersion = & $Python312 -c 'import nanobind; print(nanobind.__version__)'
    if ($LASTEXITCODE -or $nbVersion -ne '3.1.0') {
        throw 'TRE needs nanobind 3.1.0. Run py -3.12 -m pip install nanobind==3.1.0'
    }
    $nb = & $Python312 -m nanobind --cmake_dir
    if ($LASTEXITCODE) { throw 'TRE could not locate the nanobind CMake package.' }
}
$Prefix = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Prefix)
$script = "$PSScriptRoot/cmake/Windows.ps1"
$required = 'complete','lib/assimp.lib','lib/webpdecoder.lib','lib/turbojpeg.lib','lib/zlibstatic.lib',
            'lib/SDL2.lib','bin/SDL2.dll','bin/SDL2-LICENSE.txt','include/SDL2/SDL.h','include/assimp/Importer.hpp',
            'include/turbojpeg.h','include/webp/decode.h','include/zlib.h'
$missing = $required | Where-Object { !(Test-Path -LiteralPath "$Prefix/$_" -PathType Leaf) }
if ($missing -or (Get-Content -LiteralPath "$Prefix/complete") -ne (Get-FileHash $script).Hash) {
    & $script -Prefix $Prefix -Arch $Arch
}
if ($DependenciesOnly) { return }
$output = "$PSScriptRoot/Compilations"
$tag="amd64"
if ($Arch -eq "ARM64") { $output="$output/arm64"; $tag="arm64" }
New-Item -ItemType Directory -Force $output | Out-Null
Copy-Item "$PSScriptRoot/LICENSE" (Join-Path $output 'LICENSE.txt') -Force
foreach ($version in '3.11','3.12') {
    $python = if ($version -eq '3.11') { $Python311 } else { $Python312 }
    $build = "$PSScriptRoot/.build/win-$Arch-$version"
    cmake -S $PSScriptRoot -B $build -A $Arch "-DTRE_PYTHON_TARGET=$version" `
        "-DPython_EXECUTABLE=$python" "-Dnanobind_DIR=$nb" "-DCMAKE_PREFIX_PATH=$Prefix" `
        "-DZLIB_LIBRARY=$Prefix/lib/zlibstatic.lib" "-DZLIB_INCLUDE_DIR=$Prefix/include" `
        "-DCMAKE_LIBRARY_OUTPUT_DIRECTORY_RELEASE=$output" "-DCMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE=$output"
    if ($LASTEXITCODE) { throw "TRE could not configure Python $version" }
    cmake --build $build --config Release --parallel 4
    if ($LASTEXITCODE) { throw "TRE could not compile Python $version" }
}
Copy-Item "$Prefix/bin/SDL2.dll","$Prefix/bin/SDL2-LICENSE.txt" $output -Force
& $Python311 -ISB $checks module $output "tre.cp311-win_$tag.pyd"
if ($LASTEXITCODE) { throw 'TRE failed its Python 3.11 import check.' }
& $Python312 -ISB $checks module $output tre.pyd
if ($LASTEXITCODE) { throw 'TRE failed its stable ABI import check.' }
& $Python312 -ISB $checks manifest $output
if ($LASTEXITCODE) { throw 'TRE could not update SHA256SUMS.' }
