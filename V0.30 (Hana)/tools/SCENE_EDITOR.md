# Optional V0.35 experiment: TRE scene editor

`scene_editor.py` is a small proof of an editor built *inside TRE*: the
viewport, object selection, editable objects, inspector HUD, and rendering
are all implemented using the public engine API. It is not a production IDE
or a new V0.30 core feature.

## Run

With a compatible TRE build in the sibling `Compilations/` folder:

```sh
python3 scene_editor.py --scene my_scene.json
```

An alternate compatible build can be selected using `PYTHONPATH`. No third
party Python package, font, model, or image asset is required. The inspector
uses a small original generated pixel font and TRE HUD objects.

The editor starts with three primitive objects. Press **F9** to load the
specified JSON file, or **F5** to save the current scene to that file (which
atomically replaces an existing scene file). The default path is
`tre_editor_scene.json` in the current working directory. There is no
automatic save or file upload.

| Controls | Action |
|---|---|
| Left click in viewport / Tab / Shift+Tab | Select by physics raycast / cycle selection |
| 1, 2, 3, 4, 5, 6 | Add cube, sphere, cylinder, cone, capsule, pyramid |
| Delete | Remove selected object |
| W/A/S/D | Translate in world X/Z |
| Q/E | Translate down/up in Y |
| R/F | Rotate around Y |
| T/G | Rotate around X |
| Y/H | Rotate around Z |
| Z/X | Shrink/grow uniformly |
| Arrow keys | Orbit camera around the origin |
| Mouse wheel | Zoom orbital camera |
| F5 / F9 | Save / load JSON scene |
| Escape | Exit |

The right-hand panel displays the selected object's position, rotation and
scale. The yellow marker shows its projected center. The left-click picking
uses the object's static physics collider rather than exact visible-triangle
intersection. Simulation is disabled; the editor is not a physics sandbox.

## Scene data

The versioned JSON schema uses `schema: 1`, a selected object index (or
null), and up to 64 objects. Each object stores a name, whitelisted primitive,
world position, positive scale, XYZ rotation, and integer RGB color. Loads
validate the full schema before replacing the old scene; an invalid file
cannot substitute a filesystem path for a primitive. Model creation failures
roll back the staged objects and retain the current scene.

This proof intentionally has no external asset importer, material/node
editor, undo stack, scripting console, timeline, project compiler or
multi-user support. Those would be separate editor features. No arbitrary
mesh editing is implied by these transform tools.

## Synthetic test

```sh
python3 scene_editor.py --smoke
```

The Linux smoke mode explicitly uses the SDL offscreen video driver and
synthetic geometry only. It selects a real TRE collider via projection and
raycast; edits position, rotation, scale; creates all six primitives; saves,
loads, rejects an invalid scene transactionally; captures real FBO pixels
from the 3D viewport and generated HUD; and exercises a changed inspector
label. Files are written only to a temporary directory. The expected result
is `TRE_SCENE_EDITOR_SMOKE_OK`.

Verified on the Linux V0.30 M4 build with the software GL/offscreen path.
Interactive mouse/keyboard operation with a physical display and Windows
operation have not been manually tested.
