# Layered tile maps

`tilemap.py` provides the `TileMap` class for use in game scripts. Create a map, set tiles programmatically, query solid cells with `solid(x, y, layer)`, render using one HUD sprite per tile type, and persist map data with `save(path)` and `TileMap.load(path)`. `undo()` and `redo()` operate on programmatic changes. Each change invalidates only the affected sector. See the [tilemap and atlas example](examples/arena.py).
