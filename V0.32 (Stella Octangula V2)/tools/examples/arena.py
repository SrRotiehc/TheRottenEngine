"""TRE 0.32. Use as setas para percorrer o mapa. Os blocos laranja são sólidos."""
from pathlib import Path
import sys
import tre as be

sys.path.append(str(Path(__file__).resolve().parents[1]))
from tilemap import TileMap

smoke = "--smoke" in sys.argv
be.start(640,360,"Stella Octangula V2 | Arena")
try:
    be.setFPS(60)
    be.setSmoothing(False)
    be.setHudBatching(True)
    pixels = bytes((24,48,69,255, 38,77,93,255, 238,128,54,255, 106,255,183,255))
    folha = be.atlas(be.createImage(4,1,pixels),4,1)
    blocos = [folha.sprite(i,size=(20,20)) for i in range(4)]
    mapa = TileMap(20)
    for y in range(18):
        for x in range(32):
            parede = x in (0,31) or y in (0,17) or (y==8 and 10<x<24)
            mapa.set(x,y,2 if parede else (x+y)%2,solid=parede)
    x,y = 4,4
    while be.running() and not be.keyPressed("escape"):
        for tecla,dx,dy in (("right",1,0),("left",-1,0),("up",0,-1),("down",0,1)):
            if be.keyPressed(tecla) and not mapa.solid(x+dx,y+dy):
                x,y = x+dx,y+dy
        mapa.render(blocos)
        blocos[3].render(pos=(x*20,y*20))
        be.flip()
        if smoke:
            assert be.renderStats()["hudItems"]>=577
            break
finally:
    be.quit()
