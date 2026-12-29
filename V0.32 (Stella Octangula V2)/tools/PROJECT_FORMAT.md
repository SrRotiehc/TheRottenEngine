# TRE project archive (.tre), format v1

A project archive contains ordinary project files and assets in one portable
file. It isn't an executable, installer, Python runtime, DRM system or signature.
It is a standard ZIP archive (stored or DEFLATE members), readable by existing
ZIP tools. No asset format conversion is performed.

```python
import tre as be

# Export your explicitly chosen source directory. Put the output outside it.
be.packProject("my_game", "my_game.tre", entry="main.py")
manifest = be.projectInfo("my_game.tre")
print(manifest["entry"], len(manifest["files"]))

# Opening verifies and extracts in a private temporary directory; does not
# execute main.py, import any project module or change the working directory.
with be.openProject("my_game.tre") as project:
    print(project.entry)  # absolute path to the declared entry file
    be.start(640, 480)
    try:
        cube = be.loadModel("cube", project.asset("textures/cube.png"))
        while be.running():
            cube.render()
            be.flip()
    finally:
        be.quit()
# Temporary project files are now gone.
```

When using `tre_doctor.py --archive game.tre --engine Compilations --smoke`, allow additional startup time for cold shader compilation with `--smoke-timeout 150`. The default is 30 seconds.

To run selected trusted modules, pass the open handle to `be.loadScripts(project, "world", "actors.player")`. Imports execute immediately. The callbacks run during normal `be.flip()` calls. Close the group or call `be.quit()` before leaving the project context. See the [multi-file game](examples/scripts/) and [script lifecycle](../README.md#multiple-scripts).

- `packProject(source, destination, entry="main.py", *, overwrite=False)` returns
  the absolute path to the archive. Writes through a sibling temporary file and
  commits atomically; existing destinations are not replaced unless explicitly
  requested. On desktop POSIX, atomic no-overwrite requires filesystem hardlink support.
  Android uses kernel RENAME_NOREPLACE (explicit TRE-E011 if unavailable).
  Web uses a synchronous checked rename in the single-thread virtual filesystem;
  use the exported IndexedDB save mount and sync for durability, not cross-tab
  atomic persistence.
- `projectInfo(path)` streams and verifies **all** files and returns the
  manifest, without extracting anything.
- `openProject(path)` returns a `Project` context manager after verification and
  safe temporary extraction. `project.root` and `project.entry` are absolute
  path strings, and `project.asset("relative/path")` resolves only declared
  members. `project.close()` is idempotent and removes temporary files.
  Keep the handle alive until finished with files, especially streaming media.
  The extraction is disposable; save game progress outside it. The archive is
  not changed when editing extracted files.
- All regular files under the chosen source (including hidden files) are copied
  verbatim; empty directories are omitted. Choose a clean project directory
  without credentials, VCS metadata, private files or irrelevant build outputs.
  Symlinks, Windows junctions and special files are rejected; don't mutate the
  source tree during packaging. Relative paths between assets are preserved, so
  referenced model/material textures remain available.
- Opening never runs code. Checksums detect damage, **not authenticity**. An
  attacker can compute valid hashes for malicious files, scripts, models or
  media. Only execute scripts or decode assets from trusted projects.

## Extract and inspect without executing

The project API also supports a **persistent extraction**:

```python
import tre as be

info = be.projectInfo("my_game.tre")  # verifies manifest and all file bytes
print(info["entry"], info["files"])
out = be.extractProject("my_game.tre", "my_game_extracted")
print(out)  # absolute path to the new directory
```

`extractProject(path, destination)` requires a new destination directory
whose parent already exists. It uses the same bounded archive validation
as `openProject` and verifies every file into a private sibling staging
directory before publishing the complete directory. It never replaces an
existing destination, extracts symlinks, executes code or changes the
working directory. Linux uses atomic `renameat2(RENAME_NOREPLACE)`; Windows
uses its no-replace rename; Android uses kernel RENAME_NOREPLACE, which may
fail explicitly on older kernels or restricted filesystems. The single-threaded
Web virtual filesystem uses a synchronous checked rename; persistence requires
successful IndexedDB synchronization, not a native cross-tab transaction.
If the selected native filesystem does not support
atomic no-overwrite directory rename, extraction fails explicitly instead
of falling back to an unsafe replacement. Failed validation removes the
staging directory. Successful native extraction is persistent; web extraction persists only after
successful synchronization to the save mount. The original archive
and its manifest stay unchanged. The metadata manifest can be read using
`projectInfo`. The extracted folder contains all project files, not the
reserved archive metadata member.

For an offline, human-readable viewer use the local command-line tool:

```sh
python -I tools/project_tool.py inspect my_game.tre
python -I tools/project_tool.py inspect my_game.tre --json
python -I tools/project_tool.py preview my_game.tre assets/readme.txt
python -I tools/project_tool.py extract my_game.tre my_game_extracted
python -I tools/project_tool.py gui my_game.tre
```

Pass `--engine /path/to/Compilations` before the subcommand when using a
separate trusted host build. Use an updated Hana compilation for persistent
extraction. The inspector never launches the entry or invokes external file
handlers, and never accesses the network. `inspect` shows the verified tree,
entry, byte sizes and full SHA-256 hashes. `preview` exposes at most 64 KiB
of UTF-8 text with terminal control characters escaped, image header
metadata (PNG/JPEG) or a short binary hex prefix. Previewing opens a verified
temporary project and releases it afterwards.

The optional `gui` command presents a project tree, byte sizes, hash prefixes,
full selected-file metadata, explicit Preview and Extract buttons. It needs
standard Python Tk support and a desktop display; the CLI needs neither.
Small non-interlaced 8-bit RGB/RGBA PNGs (≤512×512, ≤4 MiB source) can be
displayed with a bounded decoder that constructs synthetic RGB preview
pixels; no original image is handed to Tk's codec. Larger PNGs, JPEGs,
unrecognized or unsupported formats show metadata only. Text previews
are read-only; no script, PDF, HTML or other project content is executed.
The GUI holds preview files in a verified private temporary directory until
the archive is changed or the window closes.

Verification validates structure and checksums, not authorship or
authenticity. Do not run code from an unknown archive; extracted files may
contain executable project scripts, but the extraction and inspector
never execute them automatically.

## Run or distribute a trusted project

Opening or inspecting a project never executes its contents. To **deliberately
run** the declared Python entry of a trusted archive, select the current,
trusted Hana compilation matching your host interpreter:

```sh
python -I tools/run_project.py --engine Compilations --verify-only my_game.tre
python -I tools/run_project.py --engine Compilations my_game.tre "two words" --flag
```

Options such as `--engine` and `--verify-only` come before the archive path;
arguments after it go to the project script. The runner verifies the entire
archive, loads the selected engine from outside the project, temporarily
extracts its files, sets the working directory to the project root, runs
the declared `.py` entry as `__main__`, and preserves game exit codes.
Nested entry scripts can import project-root or sibling modules. Native
media/device lifetimes close and temporary files are removed on normal
exit and ordinary exceptions; a process forcibly terminated cannot guarantee
cleanup. Do not point the runner at an untrusted project as a security sandbox.
Game code gets the same permissions as any local Python script.

A normal desktop script with its own loop needs no change. A cooperative
entry (for example a browser-oriented project) can initialize TRE and define
a top-level `frame()` function which draws, calls `be.flip()` and returns
`False` to stop. If the entry leaves TRE running without calling `flip()`,
the runner calls that function until it returns `False` or TRE stops.
If the entry already flipped, stopped or quit, the runner does not start
another loop. Do not rely on this automatic detection if initialization itself
draws frames; use an explicit ordinary desktop entry loop instead.

For a persistent desktop game bundle, the [local packager](PACKAGING.md) also
accepts `--project my_game.tre` in place of separate `--entry` and `--asset`
options. Its verified project-relative hierarchy is retained, and the target
engine is selected separately. The packager verifies and copies files but
never runs the entry. See packaging documentation for host verifier selection,
runtimes and output formats.

## Format

ZIP root includes exact reserved member `TRE-PROJECT.json` (UTF-8 JSON):
```json
{
  "format":"TRE-project",
  "version":1,
  "entry":"main.py",
  "files":{
    "main.py":{"size":0,"sha256":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"}
  }
}
```
This example describes an empty script. Every non-manifest ZIP member must be
listed once with its exact relative path, uncompressed byte count and lowercase
SHA-256 digest. No directory entries, encrypted members, symlinks, special files,
ZIP64, split archives, self-extracting prefixes or trailing payloads.
Portable names use slash separators, no absolute paths, dot components, Windows
reserved device names, alternate streams, conflicting Unicode-normalized
case-folded names or file/directory collisions. The reader uses exclusive file
creation in a newly made private directory, not ZIP's general extraction API.

V1 limits: 10,000 regular files, 256 MiB per file, 1 GiB total uncompressed data,
archive size ≤1 GiB + 32 MiB, manifest ≤4 MiB, central directory ≤8 MiB, paths
≤512 UTF-8 bytes, components ≤255 UTF-8 bytes. Individual files over 16 MiB with
expansion ratios greater than 1000:1 are rejected. The reader checks the ZIP
directory before allocations and uses bounded streaming for payload verification.
Timestamps and file ordering are fixed, metadata normalized, compression standard
DEFLATE level 1. Repeated packs with identical files and compression implementation
produce identical bytes.
