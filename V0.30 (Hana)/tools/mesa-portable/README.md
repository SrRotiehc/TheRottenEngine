# Portable Windows Mesa runtime: explicit MSYS2 staging

TRE's default native GPU path is unchanged. The optional local Windows package
can supply a private OpenGL implementation for compatibility when a normal GPU
driver is unavailable. This is a **software llvmpipe** path, not a replacement
for a proprietary/kernel graphics driver, and is expected to be slower.

## Pinned upstream

Use the official MSYS2 UCRT64 Mesa package, version **26.3.3-1**:
https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-mesa
(`mingw-w64-ucrt-x86_64-mesa-26.3.3-1-any.pkg.tar.zst`,
SHA256 `7499acea27b94137fa23c21b3671a57e2ea9450810a804f80c3046cac27242d5`).
The release includes the WGL loader, Gallium megadriver, and upstream license
files. The complete package also has unrelated Vulkan/video/compiler
components; the helper does **not** blindly copy them.

From a trusted MSYS2 UCRT64 shell with the official current MSYS2 package
keyring, Python 3.12 and libarchive/tar available:

```sh
# Maintainer refresh only, for the pinned Mesa package above:
bash tools/mesa-portable/prepare_mesa.sh /tmp/tre-mesa C:/Python312/python.exe
# Reproduce using the exact tested dependency lock, after it is recorded:
bash tools/mesa-portable/prepare_mesa.sh /tmp/tre-mesa C:/Python312/python.exe tools/mesa-portable/mesa-lock.json
```

Choose a new work directory. The explicit script fetches official archives into
that private directory, verifies SHA-256 and detached signatures using the
official keyring, and stages the actual PE import closure. Packages are **not
installed** by the script. The package lock records versions, exact archive URLs
and hashes, detached signature hashes, package license identifiers and
corresponding source-package URLs. It checks the Mesa release against the
published digest even during an intentional maintainer refresh. The native
system DLLs remain host dependencies, never copied from System32. Proprietary
DXIL and other optional proprietary dependencies are excluded; a required
proprietary import fails the stage. The output is intended specifically for
llvmpipe.

The resulting runtime folder includes the WGL loader and required open-source
DLLs, original package-specific license files, a text notice index and JSON
provenance (hashes, owner packages, actual PE imports, system dependencies).
A source-package reference is not itself a legal offer or a guarantee of
compliance. Before redistributing a game together with these binaries,
review the exact selected component licenses and, where required, make
complete corresponding source available with the binary distribution on
the same terms. The exact upstream package names and source references
are recorded to facilitate that work. The staging tool does not claim all
components have a single license. No driver binary or source package is
published by TRE; the private CI proof uploads only non-binary metadata.

## Package and select

Pass the staged runtime folder to the existing Windows package tool:

```powershell
python tools/package_game.py --entry MyGame/main.py --engine Compilations --platform windows --python-version 3.12 --runtime C:\Trusted\PythonEmbed --mesa-runtime C:\Path\tre-mesa\runtime --mesa-notice REDISTRIBUTION-NOTICES.txt --output MyGame.zip
```

The launcher sets `TRE_PACKAGED_MESA` to its own local DLL path. Choose this
explicitly in trusted game code before `start()`; for the software route:

```python
import os
import tre as be

os.environ["GALLIUM_DRIVER"] = "llvmpipe"
be.setGPU("mesa", path=os.environ["TRE_PACKAGED_MESA"])
be.start(960, 540)
print(be.gpuName(), be.gpuCapabilities())
```

No global PATH changes, system install, registry changes or proprietary
driver file deployment. Other renderer choices continue to work normally
in separate fresh processes. A compatible Windows OS, system runtime,
CPU and OpenGL 3.3-capable Mesa implementation are still needed.

The candidate Windows proof builds a real desktop game archive with only
the staged runtime, runs the package's embedded Python entry point with PATH
restricted to System32, checks that actual GL reports Mesa/llvmpipe, and
uses the Windows module API to confirm that the exact package-local
opengl32.dll is loaded. The process must exit normally with the intended
status code. The synthetic package-structure tests remain separate.
