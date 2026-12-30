# Local binary wheels and PyPI feasibility (V0.32)

The [V0.32 portable workflow](../../.github/workflows/stella-v2-portable.yml) builds separate Linux x86_64 and AArch64 wheels
in manylinux_2_28 containers. It uses auditwheel to include SDL2 and runs
rendering tests from isolated installations with system GL dispatch. Use
artifacts from a successful run. Local builds with the commands below
retain platform-specific tags. See [deployment guidance](COMPATIBILITY.md)
for player packages, runtime dependencies and supported targets.

The distribution name in this *local prototype* is `TheRottenEngine` (wheel
normalization: `therottenengine`), while a game still uses `import tre as be`.
The PyPI name `tre` already belongs to an unrelated regex library
([PyPI tre](https://pypi.org/project/tre/)). Do not install that package by
mistake or install the two different `tre` modules in the same environment.
The suggested distribution name's availability/ownership is not established.

## Build a local wheel from trusted Compilations

The wheel version `0.32.dev1` matches [manylinux.sh](manylinux.sh). The imported module reports `tre.__version__ == "0.32"`.

From `V0.32 (Stella Octangula V2)`, create an output directory and pass the actual
revision of the compiled artifacts (not merely the checkout containing the
packaging script). The script performs no downloads, builds or publishing.

```sh
mkdir -p dist
python tools/build_wheel.py --compilations Compilations --output dist \
  --platform linux --python-version 3.12 --version 0.32.dev1 \
  --revision ACTUAL_40_CHARACTER_BUILD_COMMIT
python -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps \
  dist/therottenengine-0.32.dev1-cp312-abi3-linux_x86_64.whl
.venv/bin/python -c 'import tre as be; print(be.__version__)'
```

Use `--platform windows` on the Windows artifact directory. In PowerShell, use
`.\.venv\Scripts\python.exe` to install the local Windows wheel. Build a distinct
3.11 wheel for each platform by passing `--python-version 3.11`. The 3.12
parameter selects the already-built **CPython stable ABI** binary; it does not
compile an extension or magically convert Python versions.

| Existing Compilations input | Wheel tag | Supported interpreters |
|---|---|---|
| `tre.cpython-311-x86_64-linux-gnu.so` | `cp311-cp311-linux_x86_64` | CPython 3.11 x64 |
| `tre.abi3.so` | `cp312-abi3-linux_x86_64` | CPython 3.12–3.15 x64 |
| `tre.cp311-win_amd64.pyd` | `cp311-cp311-win_amd64` | CPython 3.11 x64 |
| `tre.pyd` | `cp312-abi3-win_amd64` | CPython 3.12–3.15 x64 |

Use `--arch arm64 --compilations Compilations/arm64` for the ARM64
equivalents tagged with `linux_aarch64` or `win_arm64`. Standard GIL-enabled
64-bit CPython is required. These wheels exclude free-threaded Python,
PyPy, macOS, Android, or WebAssembly. The metadata restricts the tested Python
range. ABI tags derive from the verified CI artifact convention: the tool
does not prove ABI stability for arbitrary caller-supplied binaries.

The extension bytes remain exactly unchanged. The wheel installs them as the
native package `tre/__init__.*` (Python loads its existing `PyInit_tre` entry
point, no Python wrapper); Windows `SDL2.dll` resides inside that same package
rather than globally in site-packages. The CPython 3.8+ Windows DLL search
rules include the extension's own folder
([CPython documentation](https://docs.python.org/3/whatsnew/3.8.html)).
The wheel retains the original license and third-party notices under the
dist-info licenses directory, validates SHA256SUMS against the supplied
binary files, checks ELF/PE x64 or ARM64 headers and actual PE Python/SDL imports,
and generates standards-compliant METADATA, WHEEL and RECORD. The caller's
revision and original binary hashes are recorded; they are integrity/provenance
metadata, not a signed attestation. Deterministic layout and standard ZIP
compression allow reproduction with the same input and compression version.
No packages are fetched and no existing wheel is overwritten.

## Historical prototype measurements

Linux prototype: M3 source candidate
`62411ff49b5aee9b787bbb8418a440136aad6941` compiled artifact, not a new Hana
release. The native ELF dynamic dependencies observed with `readelf -d` are:

- `libz.so.1`, `libGL.so.1`, `libSDL2-2.0.so.0`
- `libstdc++.so.6`, `libm.so.6`, `libgcc_s.so.1`, `libc.so.6`,
  `ld-linux-x86-64.so.2`

The highest imported symbol versions in the inspected stable-ABI binary are
GLIBC_2.38 and GLIBCXX_3.4.30. These are not a complete distro compatibility
proof; transitive dependencies and drivers matter too. The local Linux
wheel installs successfully in an isolated CPython 3.12 venv (offline
`pip`), imports the byte-identical extension, and starts a real Mesa context,
renders a cube, flips and quits. Offline uninstall is tested as well.
Both 3.11/abi3 wheels' RECORD/determinism are inspected.

Windows prototype: both M2 candidate
`945412ce32e7b72a4ddcbe852d8606783c06b5fd` compiled wheels are structurally
tested on Linux; actual Windows installation/rendering is a separate
required CI test. PE inspection verifies stable ABI imports `python3.dll`,
version-specific imports `python311.dll`, both import `SDL2.dll`, and
the binaries also depend on the OS/DXGI and MSVC/UCRT runtime DLLs
(e.g. `MSVCP140.dll`, `MSVCP140_2.dll`, `VCRUNTIME140.dll`).
The included SDL binary and license are from the existing Compilations.
This package does not include or download GPU drivers or proprietary
Microsoft redistributable installers. A compatible OS, installed graphics
driver, audio backend and matching VC runtime are still needed.

Run the reproducible verification (from the V0.32 directory), in a graphics-capable
environment, with the trusted artifacts' matching revision:

```sh
python tests/wheel_package.py --compilations Compilations --platform linux \
  --version 0.32.dev1 --revision ACTUAL_40_CHARACTER_BUILD_COMMIT
```

On Windows select `--platform windows` and optionally `--mesa C:\trusted\mesa\opengl32.dll`
for the same explicit driver test used by CI. Use `--build-only` to inspect
foreign-platform wheels without pretending to run a foreign binary.
The test creates a private temporary venv, does not use the internet for pip
installation, uses an actual engine window/render smoke, and verifies uninstall.

## Before publishing on PyPI

1. Establish an available distribution name owned by the maintainer and configure
   approved Trusted Publishing with versioned, tagged releases. Do not squat on
   existing `tre` or publish a development artifact as final.
2. Review the portable job's auditwheel results, bundled SDL2 notices and
   graphics dependencies for each release. Keep host graphics drivers and
   dispatch libraries outside wheels. Local platform tags alone do not
   establish compatibility with manylinux.
3. Test installation of wheels, not merely raw extensions, on clean supported
   Linux and Windows systems and every supported CPython version; include
   representative driver/runtime and missing-dependency tests. Check ABI
   stability and the tested CPython range explicitly.
4. Review all bundled license/notice terms and provide an accurate aggregate
   SPDX license expression for the distribution. The prototype includes all
   original license files without claiming that every component is MIT.
5. Run an isolated release verification and choose an approved publication
   workflow. No PyPI account action, TestPyPI upload or PyPI publication is
   performed by this prototype.

Reference: [Wheel distribution format](https://packaging.python.org/en/latest/specifications/binary-distribution-format/),
[Platform compatibility tags](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/),
[PEP 668 externally managed environments](https://packaging.python.org/en/latest/specifications/externally-managed-environments/),
[pipx vs pip](https://pipx.pypa.io/stable/explanation/comparisons.html).
Use a per-game Python venv and pip (or equivalent project environment manager)
because TRE is an importable library, not a standalone pipx command. For
players who should not install Python/SDL manually, keep the local desktop
game packaging and separate .tre project archive formats: they serve distinct
purposes.

### CI verification update

M5/M5B Linux and Windows candidate CI subsequently installed the generated
native wheel into a clean virtual environment and rendered a real image,
with the platform's selected driver and no network package downloads:
[Linux and Windows successful M5B run](https://github.com/SrRotiehc/TheRottenEngine/actions/runs/52020976849).
This confirms the tested binary wheel layout on both platforms, not universal
Linux distribution portability. PyPI publication remains deferred, including
manylinux policy and licensing review.
