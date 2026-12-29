# Hana V2 scene and tile editors

The optional 3D editor uses the public TRE API for selection, rendering and its inspector.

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
| U / I | Undo or redo up to 64 edits |
| N | Snap selection to a half-unit grid |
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

The versioned JSON schema uses `schema: 2`, a selected object index (or
null), and up to 64 objects. Legacy version 1 files receive IDs when first loaded. Each object stores a stable ID, name, whitelisted primitive,
world position, positive scale, XYZ rotation, and integer RGB color. Loads
validate the full schema before replacing the old scene; an invalid file
cannot substitute a filesystem path for a primitive. Model creation failures
roll back the staged objects and retain the current scene.

In a running game import `Scene` from `scene_editor`, call `scene.load(path)`, draw `item.model.render()` for each item in `scene.items` and finish with `scene.close()`. The class recreates static primitive colliders. Use `item.id` to reconnect external data after loading or undoing.

## Tile editor

Run `python tilemap.py map.json`. Use 1–4 to pick the tile, Q/E to change the layer, the left/right buttons to paint/erase, U/I to undo/redo and F5 to save. Tile 4 is solid. The top left marks the brush and layer. In a game, load `TileMap.load(path)`, query `board.solid(x,y,layer)` and call `board.render(sprites)`. Edits invalidate one sector at a time. See [arena](examples/arena.py).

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

Verified on the Linux V0.31 build with the software GL/offscreen path.
Interactive mouse/keyboard operation with a physical display and Windows
operation have not been manually tested.
