# Local desktop game packaging

This opt-in tool packages your own game on your computer. It reads only the
entry script, local dependencies selected with `--scripts`, assets and directories you explicitly list, the selected TRE
compilation files, and the runtimes you explicitly provide. It does not
download dependencies or upload anything.

For ARM64, use `--arch arm64 --engine Compilations/arm64` and matching
runtimes. x64 is the default. Use `--strict` to block export on diagnostic
findings. Select `--compatibility auto` to enable adaptive startup in the
bundle. See [deployment requirements and limitations](COMPATIBILITY.md).

## Multiple scripts

For a game entered through a Python file, opt into `--scripts` to follow local Python imports and literal `loadScripts` calls without executing the game at build time.

```sh
python tools/package_game.py --entry tools/examples/scripts/main.py --scripts --engine Compilations --platform linux --output Ball.run
```

The collector follows static imports recursively under the entry directory. It includes package initializers and matches relative imports. A `loadScripts` call can use a literal directory relative to the game, `Path(__file__).parent` or `Path(__file__).resolve().parent`, followed by literal module names. Literal subdirectories and unpacked literal lists or tuples also work, for example `be.loadScripts(Path(__file__).parent / "scripts", *("world", "actors.player"))`. Inspect the payload before distribution. Static analysis can include imports in inactive branches.

For dynamic roots or names, omit `--scripts` and select the relevant files with repeated `--asset` options. Explicit assets are also useful for modules added with `group.add`, third-party packages, data files or calls hidden behind an alias. `--project` already includes the entire verified archive.

## Linux .run on x64 and ARM64

From the Hana version directory:

```sh
python3 tools/package_game.py   --entry /path/to/game/main.py   --asset assets --asset settings.json   --engine Compilations --platform linux --python-version 3.12   --output /path/to/output/MyGame.run
./MyGame.run
```

Asset paths are relative to the entry script's directory (or absolute paths
inside that directory). List each asset root or individual file; subdirectories
are recursively included, paths are retained. Without the optional script collector, include additional Python modules
as explicit assets. The game runs with the extracted app as its
working directory so relative texture/audio/font paths work normally. Pass game
arguments after the launcher name; use `--` if the game itself has an
`--extract` option.

By default the .run contains the selected TRE module, game files and
redistribution notices. The target needs standard CPython of the exact selected
version (3.11 through 3.15, with the GIL), SDL2 2.0.16+, zlib, a compatible glibc
and C++ runtime, and an OpenGL 3.3 core driver. FFmpeg/FFprobe are needed only
for games using those video features. Extra Python packages are not collected
automatically. Use `TRE_PYTHON=/path/to/python3.12 ./MyGame.run` if python3
points to a different interpreter.

For tested abi3 games, `--flex-python` allows CPython 3.12 through 3.15.
Alternatively, `--runtime /path/to/standalone-python` embeds a curated
relocatable runtime with its license and dependencies. The latter mode
uses the selected Python version and the target's system graphics driver.
The [Linux checklist](COMPATIBILITY.md#linux) describes the expected layout.

A direct .run launches in a fresh temporary directory and deletes it when the
game exits. For persistent relative save paths or editable settings, extract it
to a new directory instead:

```sh
./MyGame.run --extract ./MyGame
./MyGame/run.sh
```

The extraction directory must not already exist. On a filesystem that removed
executable permission, use `chmod +x MyGame.run` first. For extraction in a
directory mounted noexec, choose a normal executable filesystem because the
native extension must be loadable.

## Windows ZIP on x64 and ARM64

Provide an extracted **trusted** x64 or ARM64 CPython embeddable distribution matching
the chosen Python version. The tool checks the expected runtime files and
PE architecture, bundles the corresponding TRE module and SDL2.dll, includes
the runtime and engine notices, and writes an isolated Python search-path file.
Do not point it at an unrelated system Python install or a directory containing
private files.

```powershell
python tools/package_game.py --entry C:\Games\MyGame\main.py --asset assets --engine Compilations --platform windows --python-version 3.12 --runtime C:\Trusted\python-3.12-embed-amd64 --output C:\Output\MyGame.zip
```

Extract the ZIP and launch `run.cmd` (which invokes the actual bundled
`runtime\python.exe` without needing a system Python installation).

For a real native executable launcher, add `--build-launcher` to the same
packaging command on Windows with CMake and Visual Studio 2022 x64 installed.
This compiles the small C++ launcher in [tools/launcher](launcher/) and adds
`Game.exe` to the ZIP. Or supply a trusted executable already compiled from
that source with `--windows-launcher C:\Path\tre-game-launcher.exe` (also
works when preparing the Windows archive on Linux). You can build it separately:

```powershell
cmake -S tools/launcher -B launcher-build -G "Visual Studio 17 2022" -A x64
cmake --build launcher-build --config Release
```

Extract the package and double-click `Game.exe`, or pass game arguments to
it from a terminal. It locates its own directory, starts the bundled Python
through the native Windows process API (not cmd or PATH search), preserves
the app-relative asset paths, and returns the game's actual exit code. The
launcher is a real PE executable, **not** an installer or self-extracting
single-file executable; the sibling files must remain next to it. The launcher
uses a static CRT, but the bundled runtime/TRE still require compatible runtime
libraries and OpenGL. A caller-provided trusted CPython distribution is always
required. The CI test can use an embeddable-layout fixture built from its
already installed CPython; that fixture is not distributed or a clean-PC
compatibility guarantee. Android APK/XAPK and browser exports remain separate
work.

For an authorized app-local Visual C++ runtime, add `--vc-runtime DIR`
and `--vc-notice NOTICE`. See [Windows prerequisites](COMPATIBILITY.md#windows).
Build the launcher for the target architecture. For ARM64 use `-A ARM64`.

## Optional local Mesa fallback (Windows x64)

A Windows desktop package may contain a **caller-supplied, trusted and
license-reviewed Mesa redistributable** as an opt-in alternative renderer.
TRE does not download a driver, install it system-wide, modify the registry,
replace Windows OpenGL files, or automatically choose it at game startup.

Prepare a curated x64 directory with Mesa's `opengl32.dll` at its root, all
compatible dependencies that the DLL needs (keep them together as required
by the distribution), and every applicable license/redistribution notice.
Do not use a Windows system directory, GPU vendor installation directory,
unreviewed full driver archive, or proprietary runtime files. The maintainer
must verify the rights and required notices for **all** bundled components;
a successful pack is not a license audit. Mesa itself uses multiple
component licenses, and vendor distributions can have separate terms.
See [Mesa licensing](https://docs.mesa3d.org/license.html); in particular,
do not assume a third-party driver archive includes all required notices.

Add these explicit options to the normal Windows packaging command:

```powershell
python tools/package_game.py --entry C:\Games\MyGame\main.py --engine Compilations --platform windows --python-version 3.12 --runtime C:\Trusted\PythonEmbed --mesa-runtime C:\Trusted\CuratedMesaX64 --mesa-notice licenses/MESA.txt --mesa-notice licenses/dependencies.txt --output C:\Output\MyGame.zip
```

(The paths and notice filenames above are examples; provide the real notices
for the exact selected binaries. On PowerShell enter the command on one line
or use its backtick continuation.) The same options work with `--project`
and the native `--build-launcher` packaging option. Notice names are
forward-slash relative paths inside the chosen runtime, repeatable. The
packager validates the loader and DLL architectures, rejects unsafe links
and archive collisions, and rejects installer scripts and known system/vendor
DLL names, including proprietary DXIL/runtime components. Filename checks
cannot establish provenance or legal rights. The curated tree is packaged at
`mesa/`, including its supplied notices, and the manifest records hashes and
the explicit loader/notice paths. No proprietary driver is supplied by TRE.

At startup, the generated launcher exposes the local absolute loader path as
`TRE_PACKAGED_MESA` **only if the bundle includes that option**. No DLL is
preloaded and the normal adapter path remains unchanged unless the game
explicitly chooses Mesa. For example, a game can let the player request it
using a command-line flag, before opening the window:

```python
import os
import sys
import tre as be

if "--mesa" in sys.argv[1:]:
    path = os.environ.get("TRE_PACKAGED_MESA")
    if not path:
        raise RuntimeError("No bundled Mesa runtime is available.")
    be.setGPU("mesa", path=path)
# Otherwise keep normal hardware/adapter selection.
be.start(960, 540)
```

TRE validates the actual renderer after context creation. Verify
`be.gpuName()` and `be.gpuCapabilities()` after startup; if the selected
library is not a compatible OpenGL 3.3 core Mesa implementation, initialization
fails rather than silently claiming success. Restart the Python process
before switching away from an explicitly loaded Windows Mesa DLL.
The optional software renderer can be substantially slower than a real GPU
driver; a Mesa build may use software or OS graphics acceleration depending
on its components and the system. This is a compatibility fallback, **not**
a replacement for a missing proprietary/kernel GPU driver and not support
for all hardware or Windows versions. Windows still needs its compatible OS
runtime and any required redistributable dependencies.

Linux does not support this Windows bundle option. Install the appropriate
Mesa/OpenGL/DRI or official vendor graphics drivers, SDL2 and the other TRE
runtime dependencies from the distribution's trusted packages. With a system
Mesa software implementation installed, select `be.setGPU("mesa")` before
startup when appropriate. Do not copy random `libGL.so`/vendor files between
systems; an OpenGL 3.3 context and compatible driver cannot be manufactured
merely by including a loader file.

Local structural test (no real driver required and no network):
`python -I tests/mesa_bundle.py`. On Windows, additionally pass a real,
curated license-reviewed runtime via `--mesa-runtime` and its repeatable
`--notice` paths to test the actual rendering context in the generated
bundle. The test packages into a private temporary directory and never
publishes it. Without that runtime it explicitly skips the rendering test.

## Package an existing .tre project

Instead of listing separate files, provide a verified `.tre` project archive:

```sh
python -I tools/package_game.py --project MyGame.tre --engine Compilations   --platform linux --python-version 3.12 --output MyGame.run
```

Use the analogous Windows arguments (`--platform windows`, trusted
`--runtime`, optional launcher and `.zip` output). The tool uses the existing
Hana `openProject()` verifier; no separate ZIP reader or project execution
is introduced during packaging. `--project` is mutually exclusive with
`--entry` and does not accept `--asset`, because the archive is already a
selected project. All its regular files and relative paths, including nested
entry scripts, are transferred to the bundle. The entry must be Python
`.py`. Existing package restrictions still apply. A project containing an
engine binary/module or SDL2 runtime at its root is rejected rather than
silently replacing it; choose the target engine with `--engine`.

The verifier runs with the host Python and host architecture even when the
bundle targets a different OS or Python version. If `--engine` contains only
the target's binaries, specify a separate trusted host Hana compilation
directory with `--verifier-engine /path/to/host/Compilations`. A current
Hana verifier that supports the project format is required.

On launch, packaged archive entries use the same behavior as
[run_project.py](run_project.py), including ordinary desktop scripts or an
initialization-only cooperative `frame()` loop. The original directory
packaging mode is unchanged. Running a package deliberately executes code;
checksums are not a sandbox, signature or authenticity guarantee. Local
persistent extraction behaves as before; direct archive runner extraction
is temporary.

## Integrity and restrictions

- The selected binary must have matching ELF/PE x64 or ARM64 architecture and the
  filename for CPython 3.11 or the stable ABI for 3.12–3.15. If the engine folder
  provides SHA256SUMS, the selected binaries must match it.
- The archive uses sorted file names and fixed timestamps; the same files and
  options on the same Python/zlib build produce identical bytes.
- SHA-256 and file sizes are stored in manifest.json and checked during .run
  extraction. This detects corruption, not the authenticity of an untrusted
  package: never execute a .run downloaded from an untrusted source.
- Output must not already exist; the bundler refuses symlinks/reparse points,
  path escapes, archive-name conflicts and selected version-control directories.
- The Linux integration test uses a tiny synthetic game and checks actual
  TRE import, window creation, a rendered frame, deterministic bytes, relative
  assets, command-line arguments and persistent extraction. It does not
  establish compatibility across every Linux distribution/GPU.
