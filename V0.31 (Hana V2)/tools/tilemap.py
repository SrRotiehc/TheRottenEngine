"""Sparse layered tile maps for game rendering, queries and persistence."""


class TileMap:
    def __init__(self, size=24, sector=16):
        if any(type(n) is not int or not 1<=n<=4096 for n in (size,sector)):
            raise ValueError("Use positive tile and sector sizes up to 4096")
        self.size, self.sector = size, sector
        self._cells, self._cache = {}, {}
        self._undo, self._redo = [], []

    def _change(self,key,value):
        z,x,y = key
        block = (z,x//self.sector,y//self.sector)
        self._cache.pop(block,None)
        if value is None:
            bucket = self._cells.get(block,{})
            bucket.pop((x,y),None)
            if not bucket:
                self._cells.pop(block,None)
        else:
            self._cells.setdefault(block,{})[x,y] = value

    def get(self,x,y,layer=0):
        return self._cells.get((layer,x//self.sector,y//self.sector),{}).get((x,y))

    def solid(self,x,y,layer=0):
        cell = self.get(x,y,layer)
        return bool(cell and cell[1])

    def set(self,x,y,tile,layer=0,solid=False):
        if any(type(v) is not int or abs(v)>1000000 for v in (layer,x,y)):
            raise ValueError("Invalid tile coordinates")
        if type(solid) is not bool or tile is not None and (type(tile) is not int or tile<0):
            raise ValueError("Use a nonnegative tile index or None, and a boolean solid flag")
        old = self.get(x,y,layer)
        new = None if tile is None else (tile,solid)
        if old!=new:
            key = (layer,x,y)
            self._change(key,new)
            self._undo.append((key,old,new))
            del self._undo[:-256]
            self._redo.clear()

    def undo(self):
        if self._undo:
            edit = self._undo.pop()
            self._change(edit[0],edit[1])
            self._redo.append(edit)

    def redo(self):
        if self._redo:
            edit = self._redo.pop()
            self._change(edit[0],edit[2])
            self._undo.append(edit)

    def save(self,path):
        import tre
        rows = [[z,x,y,t,s] for (z,_,_),block in sorted(self._cells.items())
                for (x,y),(t,s) in sorted(block.items())]
        tre.saveGame(path,dict(version=1,size=self.size,sector=self.sector,cells=rows))

    @classmethod
    def load(cls,path):
        import tre
        data = tre.loadGame(path)
        if data["version"]!=1:
            raise ValueError("Unsupported map")
        result = cls(data["size"],data["sector"])
        for z,x,y,tile,solid in data["cells"]:
            if tile is None or result.get(x,y,z) is not None:
                raise ValueError("Invalid or duplicated tile")
            result.set(x,y,tile,z,solid)
        result._undo.clear()
        return result

    def render(self,sprites,view=None):
        """One sprite per tile type, sized by the caller. View uses pixel units."""
        for key,block in sorted(self._cells.items()):
            if view is not None:
                left,top,w,h = view
                side = self.size*self.sector
                _,i,j = key
                if (i+1)*side<=left or (j+1)*side<=top or i*side>=left+w or j*side>=top+h:
                    continue
            if key not in self._cache:
                batch = {}
                for (x,y),(t,_) in block.items():
                    batch.setdefault(t,[]).append((x*self.size,y*self.size))
                self._cache[key] = batch
            for tile,positions in self._cache[key].items():
                if view is not None:
                    positions = [(x-left,y-top) for x,y in positions]
                sprites[tile].renderInstances(positions)
