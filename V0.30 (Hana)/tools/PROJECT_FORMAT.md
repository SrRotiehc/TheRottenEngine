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

- `packProject(source, destination, entry="main.py", *, overwrite=False)` returns
  the absolute path to the archive. Writes through a sibling temporary file and
  commits atomically; existing destinations are not replaced unless explicitly
  requested. On POSIX, atomic no-overwrite requires filesystem hardlink support.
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
