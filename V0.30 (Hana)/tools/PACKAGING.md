# Local desktop game packaging

This opt-in tool packages your own game on your computer. It reads only the
entry script, the assets and directories you explicitly list, the selected TRE
compilation files, and a Windows runtime you explicitly provide. It does not
download dependencies or upload anything.

## Linux x86-64: runnable .run

From the Hana version directory:

```sh
python3 tools/package_game.py   --entry /path/to/game/main.py   --asset assets --asset settings.json   --engine Compilations --platform linux --python-version 3.12   --output /path/to/output/MyGame.run
./MyGame.run
```

Asset paths are relative to the entry script's directory (or absolute paths
inside that directory). List each asset root or individual file; subdirectories
are recursively included, paths are retained. Include additional Python modules
the game imports as explicit assets. The game runs with the extracted app as its
working directory so relative texture/audio/font paths work normally. Pass game
arguments after the launcher name; use `--` if the game itself has an
`--extract` option.

The .run contains the selected TRE module, game files and redistribution notices,
**not** a Python interpreter or operating-system libraries. The recipient must
have an x86-64 Linux environment with standard CPython of the exact selected
version (3.11 through 3.15, with the GIL), SDL2 2.0.16+, zlib, a compatible glibc
and C++ runtime, and an OpenGL 3.3 core driver. FFmpeg/FFprobe are needed only
for games using those video features. Extra Python packages are not collected
automatically. Use `TRE_PYTHON=/path/to/python3.12 ./MyGame.run` if python3
points to a different interpreter.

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

## Windows x86-64: optional ZIP staging

Provide an extracted **trusted** x86-64 CPython embeddable distribution matching
the chosen Python version. The tool checks the expected runtime files and
PE architecture, bundles the corresponding TRE module and SDL2.dll, includes
the runtime and engine notices, and writes an isolated Python search-path file.
Do not point it at an unrelated system Python install or a directory containing
private files.

```powershell
python tools/package_game.py --entry C:\Games\MyGame\main.py --asset assets --engine Compilations --platform windows --python-version 3.12 --runtime C:\Trusted\python-3.12-embed-amd64 --output C:\Output\MyGame.zip
```

Extract the ZIP and launch `run.cmd` (which invokes the actual bundled
`runtime\python.exe` without needing a system Python installation). This is a
**bundle, not a generated game EXE or installer**. No synthetic .exe or renamed
Python script is produced. A compatible Microsoft Visual C++ runtime and OpenGL
driver are still required. This Windows staging path requires a caller-provided
distribution and has not yet been verified end-to-end on a clean Windows
machine. Native installer/.exe generation, Android APK/XAPK and browser
exports remain separate work.

## Integrity and restrictions

- The selected binary must have matching ELF/PE x86-64 architecture and the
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
