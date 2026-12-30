# Optional system helpers and distribution / website evaluation

This is a technical decision note and guide to the implemented app-scoped helpers. Keep
the engine focused on game-facing abstractions rather than reimplementing the
Python standard library.

## File, device and system APIs: what is useful

| Need | TRE already offers | Recommendation |
|---|---|---|
| Game progress and portable project files | Atomic `saveGame`/`loadGame`, verified `packProject`/`projectInfo`/`openProject`, context-managed asset paths | Use these. General file existence, directory creation, copying and JSON belong in Python's `pathlib`, `shutil`, `json`. No duplicate aliases needed. |
| Render/format capability | `gpuName`, `gpuCapabilities`, `ver`, render statistics and local `bugReport` | Keep one capability report with real hardware/driver limits; document unavailable state instead of guessing. Avoid collecting serial numbers, MAC addresses, unrelated logs or paths. |
| Game input | Mouse/keyboard, controllers and rumble, touch gestures, opt-in device/controller sensors | Retain lazy, bounded SDL input and clear availability errors. Validate hardware separately; no raw arbitrary USB/HID scanner. |
| Live media | Explicitly started, bounded local microphone and camera handles; local frame capture and media export | Keep access opt-in and local. Explain OS permissions in game UI, release on stop/quit, preserve finite buffers. Do not silently record, upload or stream. Physical microphone/camera tests remain necessary. |
| Timers / runtime behavior | Frame deltas, timers, pause, time scale, CPU/GPU stats | Prefer engine simulation time; wall-clock/process tools are Python's `time` and `os`. Avoid an engine shell/process-execution API. |
| Persistent per-user storage | `appDirectory` and `openAppStorage` | Resolve one validated application's data/cache/config/log/temp directory, with optional creation and bounded scoped file operations. No global filesystem enumeration, cloud sync or implicit migration. Android/Web remain separate storage backends. |
| Clipboard / OS services | Application code can opt into a platform-specific library | Defer until a clear text-entry/accessibility use case; never poll clipboard by default. Don't expose generic privileged device or host control. |

The app directory helper defines app ID and path formats, symlink policy, XDG/Windows tests, failure codes and bounded operations. It returns a path without reading user data. Avoid a new dependency solely to duplicate two simple
path calculations. Browser storage is origin-scoped; Android storage must use
application-scoped directories and the platform permission model.


## Implemented app-scoped helper APIs

Desktop Linux and Windows now expose a small scoped file/storage API. It is
designed for saves, config files, cache entries and game logs, not arbitrary
host file discovery. Mobile/browser backends intentionally report an explicit
unsupported error; browser origin storage and Android app-private storage
must be implemented with their platform-specific lifecycle.

```python
import tre as be

# Resolve without creating anything.
print(be.appDirectory("studio.mygame", "data"))
store = be.openAppStorage("studio.mygame", "data", create=True)
store.mkdir("saves")
store.write("saves/slot1.txt", "level=2")  # atomic, no overwrite
print(store.read("saves/slot1.txt", text=True))
store.copy("saves/slot1.txt", "saves/backup.txt")
store.move("saves/backup.txt", "backup.txt")
print(store.list(recursive=True))
print(store.space())
print(be.systemInfo())
```

- appDirectory(appId, kind="data", create=False): returns a canonical app
  directory under the per-user XDG root (data/cache/config/state) on Linux,
  or LOCALAPPDATA on Windows, using TRE/appId/kind. Kinds are data, cache,
  config, log and temp. Temp is app-private under cache, not auto-deleted.
  appId is 1–64 lowercase ASCII letters/digits with optional internal ._-.
  Relative XDG overrides are ignored. Creation is explicit.
- openAppStorage(appId, kind="data", create=False, *, maxBytes=67108864,
  maxEntries=4096): returns AppStorage rooted at that directory. Default requires
  it already exist. root is the absolute path property.
- AppStorage.mkdir(path, parents=False) creates directory, existing safe
  directory is okay. list(path="", recursive=False) returns sorted
  (relativePath, "file"/"directory", bytes-or-None) tuples.
- read(path, *, text=False) returns bytes or strict UTF-8 text. write(path,
  data, *, overwrite=False) accepts bytes, bytearray, memoryview or UTF-8 text,
  returns written byte count and publishes atomically via a sibling staging
  file. Existing files are never replaced without explicit overwrite.
- copy(source, destination, *, overwrite=False) copies one bounded file
  atomically and returns byte count. move(source,destination,*,overwrite=False)
  uses atomic same-filesystem rename, never copy/delete fallback. Linux uses
  no-replace renameat2 for move and hardlink publication for new file writes;
  filesystems lacking those primitives fail rather than silently clobbering.
  Windows uses its no-replace rename. No recursive destructive operations.
- space() returns filesystem total/free in bytes plus configured limits.
  maxBytes is per read/write/copy/move operation (1–256 MiB), not a disk quota.
  maxEntries limits list scans (1–10,000); relative paths have max depth 16
  and use forward slashes. Parent directories must already exist unless
  explicitly created with mkdir.
- systemInfo() returns only platform/architecture/Python version and bitness,
  logical/available CPU count, total/available physical RAM (bytes if known),
  and actual graphics capabilities/display count while TRE is running.
  Unavailable values are None. No hostname, user name, device IDs, process
  lists, credentials, environment dump, automatic collection or network.

The scoped API rejects absolute paths, traversal, Windows device names,
alternate streams, symlinks, junctions/reparse points, nonregular files and
hardlinked files. It checks app-root identity and rejects substituted roots.
Linux traversal uses directory descriptors and O_NOFOLLOW; reads compare
opened-file identity before reading. Windows verifies path components and
opened identities, with atomic OS rename for publication. These are useful
application-level safeguards, **not a security sandbox against malicious
Python code, hostile concurrent directory mutation, mount changes or a
privileged local attacker**. In particular Windows path checks are not
dirfd-based. Use app directories owned by the game; do not let untrusted
processes modify their tree concurrently. The API never scans outside the
selected app directory and has no process-control/device-access API.

Native filesystem tests use temporary XDG/LOCALAPPDATA overrides, include
actual no-overwrite races, symlinks/junctions/hardlinks, root replacement,
bounds and failure cleanup. Physical device input remains in the existing
explicit SDL controller/touch/sensor/audio/camera APIs. No new raw device or
system-wide filesystem enumeration is introduced.

## Distribution: separate audiences

- **Engine developers:** keep Compilations and add local wheels for pip in a
  per-project virtual environment. See [WHEELS.md](WHEELS.md) for the tested
  prototype, precise ABI tags, PyPI name collision, native dependencies and
  manylinux/release gates. PyPI is worthwhile after compatibility proof;
  publication is a distinct maintainer decision. pipx is for command-line
  applications, not importing a library into the game project.
- **Game players:** use desktop packaging with a compatible runtime, or a
  verified project archive for asset exchange. A `.tre` archive is neither an
  executable nor a signed trust decision. Mobile APK and browser delivery
  need their own tested runtimes and feature/permission guarantees.
- **Engine contributors:** pin a source commit, build locally using the checked
  scripts, test both ABI families, check checksums and provide minimal bug
  reproductions. Do not turn diagnostics into automatic telemetry.

## Website source (local, unpublished)

The concise, responsive HTML landing page in [site/index.html](site/index.html)
uses the engine's existing public documentation, license and module table.
It is intentionally static: no backend, JavaScript, analytics, network fonts,
account system, tracking, private projects or user-specific data.

Preview from the repository root (or any local server serving the repository):
```sh
python3 -m http.server 8000 --bind 127.0.0.1
```
Open `http://127.0.0.1:8000/V0.32%20%28Stella%20Octangula%20V2%29/tools/site/` on the same machine.
The page links to repository files with relative paths; those files must
remain available alongside it. Opening the HTML locally also works for
reading, although directory navigation depends on the browser. External
repository links are optional and require a network connection.

### A future public website

1. Agree on a public domain/hosting destination and release branch. GitHub
   Pages is a low-maintenance option if the maintainer explicitly enables it.
   No account settings or deployment are changed by this source preview.
2. Use immutable release/tag links for binaries and checksums, source/license
   notices, and tested platform tables. Development builds must stay clearly
   distinguished from supported releases.
3. Link existing API/README instead of duplicating the full API reference.
   A version switcher or generated API index becomes worthwhile only once
   multiple supported releases need navigation.
4. Include examples that run against the selected version, mobile-friendly
   layout, keyboard navigation and accessible contrast. Keep the status of
   browser/Android work explicit: a native physics or shader proof is not a
   general-purpose game export.
5. Run link checks, desktop/mobile layout checks and release download/hash
   checks before publication. Avoid analytics by default; add only with a
   concrete reason and an explicit maintainer decision.

The static source is ready for local review, not an externally published
website. The engine's own desktop compatibility and experimental web/Android
evidence remain distinct milestones.
