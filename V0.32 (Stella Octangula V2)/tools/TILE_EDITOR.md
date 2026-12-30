# V0.32 · Stella Octangula V2 tile editor

Run `python tilemap.py map.json`. Use 1–4 to pick the tile, Q/E to change the layer, the left/right buttons to paint/erase, U/I to undo/redo and F5 to save. Tile 4 is solid. The top left marks the brush and layer. In a game, load `TileMap.load(path)`, query `board.solid(x,y,layer)` and call `board.render(sprites)`. Edits invalidate one sector at a time. See [arena](examples/arena.py).
