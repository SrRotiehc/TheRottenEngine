# Local Web export (experimental)

Use the matching wheel built in ../web-experiment and a local Pyodide 314.0.8
distribution. Run `python export_web.py --help`. The exporter reuses the official
TRE-project v1 verifier from ../../src/Hana.py. It exports a directory or verified
.tre archive into a new local web directory, with assets, licenses, runtime and
wheel. It performs no network calls or code execution at export. Serve the result
using HTTP localhost or HTTPS. Start runs trusted project entry only after a
button click. The Python entry must define a nonblocking `frame()` callback,
called at browser requestAnimationFrame cadence; return False to stop.

## Example

Run the commands from `V0.32 (Stella Octangula V2)` after building the experimental wheel and
obtaining the pinned official Pyodide runtime.

```sh
python3 tools/web-export/export_web.py tools/web-export/demo ./demo_web \
  --entry main.py --runtime /path/to/pyodide-314.0.8 \
  --wheel /path/to/tre_web_experimental-0.0.1-cp314-cp314-pyemscripten_2026_0_wasm32.whl \
  --notices tools/web-export/notices
cd demo_web
python3 -m http.server 8000 --bind 127.0.0.1
```

Open http://127.0.0.1:8000 and click Start game. The original demo uses the
TRE native cube and HUD with a tiny included PNG asset. A/D moves the cube.
For a project archive use `my_game.tre` as source (its entry is from manifest).
The browser runtime and wheel are copied locally; no CDN is used at runtime.
Do not execute untrusted project scripts: integrity hashes are not signatures.

Real validation: Chromium ran the exported official .tre, displayed exact
PNG cyan pixels (30,200,255), green/red cube/HUD test pixels and accepted SDL
keyboard presses/releases, moving cube centroid 160.5 to 203.68. The final
pre-integration M5 experimental wheel SHA-256 was
`c9a6796c2c92994f16afc338902b2c0649158aea506d573b49c380125ee7c941`.
This is not an assertion that every desktop API or game works in a browser.

### Current M5C portability retest

The recompiled integrated M5C WebAssembly module passed the direct Chromium
checks for real 3D/HUD, SDL key press/release, independent RenderTexture camera,
invalidated camera handle and raycastBatch parity. The exported verified .tre
ran 48 frames; the PNG pixel remained (30,200,255) and the yellow cube moved
from screen centroid x=160.5 to 208.15 with D pressed. Latest experimental wheel
SHA-256: `43d8feab6cb82044a51e7cc11c81062661223e8736a71e5d69210043f944aae8`.
FFmpeg muxMedia remains explicitly unsupported in WebAssembly. The browser
virtual-filesystem extraction and persistence behavior is described below.
The browser build retains a limited rendering/input subset, not desktop parity.


### Browser storage and controls

The exporter mounts an IndexedDB-backed virtual directory for save files before
entry initialization. Use the existing saveGame/loadGame APIs with
os.environ["TRE_WEB_SAVE_DIR"] as the directory. For example:

    import os
    from pathlib import Path
    save = Path(os.environ["TRE_WEB_SAVE_DIR"]) / "state.json"
    be.saveGame(str(save), {"score": 10})

If TRE_WEB_SAVE_PERSISTENT is "0", storage permission or IndexedDB failed:
the game can still use temporary files, but they will not survive reload.
The export displays this state. While running it synchronizes every two
seconds, on hidden-page events (best effort), and after graceful Stop or a
frame() returning False. Wait for the synchronized status before closing the
page; a sudden tab/process exit is not a guaranteed disk commit. The browser
may clear/evict origin storage. Use one active tab per save namespace.

The default save namespace is the SHA-256 of the project archive. To keep
progress across game revisions, pass --save-id my-game (1..64 ASCII alphanumeric,
underscore or hyphen) when exporting each revision and serve from the same
origin. It is isolated by namespace, not a substitute for user accounts.
extractProject() now safely publishes a verified directory without overwriting
in the current single-threaded browser virtual filesystem; use the mounted
save directory if it should persist after synchronization. This is not a
native host filesystem transaction. openProject() remains temporary.

Stop game shuts down the engine and closes the verified temporary project;
reload to play again. Pointer press focuses the canvas; the responsive canvas
retains its aspect and does not scroll during touch gestures. Native SDL touch
points and keyboard were verified in Chromium. loadAsync() explicitly rejects
browser OS-thread use; load synchronously between frames. Native desktop loops
that block the browser event loop still require a cooperative frame() entry.

Regression fixture: copy tests/lifecycle_entry.py to a clean project's main.py
and copy demo/assets/marker.png into assets/marker.png. Export with the current
WASM wheel and a stable --save-id, serve it locally; run
tests/browser_lifecycle.cjs with TRE_WEB_TEST_RUNTIME set to a directory
containing playwright and @sparticuz/chromium in node_modules. It tests
keyboard, native SDL touch coordinates, verified extraction no-overwrite, save
reload and Stop using a fresh browser context.

Browser packProject() also supports validated no-clobber output in this
single-threaded virtual filesystem. Output written under TRE_WEB_SAVE_DIR
requires synchronization for durability. A denied IndexedDB mount visibly
falls back to temporary storage. A quota/write error during final synchronization
shows stopped-unsaved, retains in-memory changes, and offers Retry save; do not
reload while unsaved. Chromium tests exercise both denied storage and an actual
128 KiB quota, including successful retry at 16 MiB.

Native asset regression: generate a project with

    python tests/generate_asset_project.py /tmp/tre-web-assets

(host Pillow is required only to create original tiny fixtures), export it,
then run tests/browser_assets.cjs with TRE_WEB_TEST_RUNTIME and TRE_WEB_TEST_URL
set. It verifies rendered GLB geometry, JPEG/WebP colors, JPEG capture, and actual
WAV playback through the WebAudio graph. GLTF is loaded separately. For storage
policy tests, export tests/storage_entry.py as main.py in an otherwise empty
project and use tests/browser_storage.cjs denied, then tests/browser_storage.cjs
quota, with a new browser profile for each.

The browser scheduler now honors positive setFPS values without blocking the
event loop. It allows 0/default to use browser refresh; the browser may throttle
inactive tabs and devices. It cannot exceed browser RAF frequency. Tests verify
a 20 FPS cap and uncapping to about 60 FPS in the tested browser. Native WebGL2
raw textures r8, rg8, rgb8 and rgba8 have pixel-level regression coverage using
createTexture; float and compressed raw texture formats explicitly reject.
The test project consists of timing_texture_entry.py as main.py and uses
browser_timing_texture.cjs after export.

### Integrated portability retest

The exact combined candidate `4d1cda76ccc2fcbad9c25df7d1a3a3ab69a3a972`
was rebuilt and tested in actual headless Chromium with all four browser
regression suites. Source comparison verified all tracked Web build/export
paths match the integrated candidate. Keyboard/touch, project pack/extract,
IndexedDB reload, GLTF/GLB, native image/audio, denial/quota recovery, exact
core texture pixels and cooperative FPS (19.998 to 59.994) passed. Integrated
wheel SHA-256: `7bd260197fc389ad6a3a09f338bda2e21fa98386ccce770b029f1461981ee257`.
This is a software Chromium target test, not certification of all native APIs,
physical GPUs or other browsers.
