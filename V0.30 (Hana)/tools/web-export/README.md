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

From the Hana version directory, after building the experimental wheel and
obtaining the pinned official Pyodide runtime:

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
Persistent atomic extractProject and FFmpeg muxMedia are explicitly unsupported
in WebAssembly; openProject remains supported for temporary verified members.
The browser build retains a limited rendering/input subset, not desktop parity.
