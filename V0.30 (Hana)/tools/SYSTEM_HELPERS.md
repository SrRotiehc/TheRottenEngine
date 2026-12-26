# Optional system helpers and distribution / website evaluation

This is a technical decision note, not a promise of upcoming features. Keep
the engine focused on game-facing abstractions rather than reimplementing the
Python standard library.

## File, device and system APIs: what is useful

| Need | Hana already offers | Recommendation |
|---|---|---|
| Game progress and portable project files | Atomic `saveGame`/`loadGame`, verified `packProject`/`projectInfo`/`openProject`, context-managed asset paths | Use these. General file existence, directory creation, copying and JSON belong in Python's `pathlib`, `shutil`, `json`. No duplicate aliases needed. |
| Render/format capability | `gpuName`, `gpuCapabilities`, `ver`, render statistics and local `bugReport` | Keep one capability report with real hardware/driver limits; document unavailable state instead of guessing. Avoid collecting serial numbers, MAC addresses, unrelated logs or paths. |
| Game input | Mouse/keyboard, controllers and rumble, touch gestures, opt-in device/controller sensors | Retain lazy, bounded SDL input and clear availability errors. Validate hardware separately; no raw arbitrary USB/HID scanner. |
| Live media | Explicitly started, bounded local microphone and camera handles; local frame capture and media export | Keep access opt-in and local. Explain OS permissions in game UI, release on stop/quit, preserve finite buffers. Do not silently record, upload or stream. Physical microphone/camera tests remain necessary. |
| Timers / runtime behavior | Frame deltas, timers, pause, time scale, CPU/GPU stats | Prefer engine simulation time; wall-clock/process tools are Python's `time` and `os`. Avoid an engine shell/process-execution API. |
| Persistent per-user storage | Caller-selected writable paths and saves | A small `userDataDir(appId, create=False)` helper could make games easier to distribute, if several real games need it. It should only resolve one validated application's data directory (XDG on Linux, local app data on Windows; scoped storage backend separately on Android/Web), not enumerate user files. Default no directory creation, no cloud sync, no implicit migration. |
| Clipboard / OS services | Application code can opt into a platform-specific library | Defer until a clear text-entry/accessibility use case; never poll clipboard by default. Don't expose generic privileged device or host control. |

If the data-directory helper is added later, first define an app ID format,
path escape and symlink policy, XDG/Windows test cases, permission/failure
codes, lifecycle, and mobile/browser semantics. It should return a path
without reading data. Avoid a new dependency solely to duplicate two simple
path calculations. Browser storage is origin-scoped; Android storage must use
application-scoped directories and the platform permission model.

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
Open `http://127.0.0.1:8000/V0.30%20(Hana)/tools/site/` on the same machine.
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
