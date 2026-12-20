param([string]$Python311, [string]$Python312,
      [string]$Prefix = "$PSScriptRoot/.build/windows-deps",
      [switch]$DependenciesOnly)
$ErrorActionPreference = 'Stop'
$script = "$PSScriptRoot/cmake/Windows.ps1"
if (!(Test-Path "$Prefix/complete") -or (Get-Content "$Prefix/complete") -ne (Get-FileHash $script).Hash) {
    & $script -Prefix $Prefix
}
if ($DependenciesOnly) { return }
if (!$Python311) { $Python311 = py -3.11 -c 'import sys; print(sys.executable)' }
if (!$Python312) { $Python312 = py -3.12 -c 'import sys; print(sys.executable)' }
$nb = & $Python312 -m nanobind --cmake_dir
if ($LASTEXITCODE) { throw 'Install nanobind 3.1.0 for Python 3.12 before running Build.ps1.' }
$output = "$PSScriptRoot/Compilations"
New-Item -ItemType Directory -Force $output | Out-Null
foreach ($version in '3.11','3.12') {
    $python = if ($version -eq '3.11') { $Python311 } else { $Python312 }
    $build = "$PSScriptRoot/.build/win-$version"
    cmake -S $PSScriptRoot -B $build -A x64 "-DTRE_PYTHON_TARGET=$version" `
        "-DPython_EXECUTABLE=$python" "-Dnanobind_DIR=$nb" "-DCMAKE_PREFIX_PATH=$Prefix" `
        "-DZLIB_LIBRARY=$Prefix/lib/zlibstatic.lib" "-DZLIB_INCLUDE_DIR=$Prefix/include" `
        "-DCMAKE_LIBRARY_OUTPUT_DIRECTORY_RELEASE=$output" "-DCMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE=$output"
    if ($LASTEXITCODE) { throw "TRE could not configure Python $version" }
    cmake --build $build --config Release --parallel 4
    if ($LASTEXITCODE) { throw "TRE could not compile Python $version" }
}
Copy-Item "$Prefix/bin/*" $output -Force
$files = 'tre.cp311-win_amd64.pyd','tre.pyd','SDL2.dll','SDL2-LICENSE.txt','THIRD_PARTY_NOTICES.txt'
$files | ForEach-Object { (Get-FileHash "$output/$_").Hash.ToLower() + '  ' + $_ } |
    Set-Content "$output/SHA256SUMS" -Encoding ascii
