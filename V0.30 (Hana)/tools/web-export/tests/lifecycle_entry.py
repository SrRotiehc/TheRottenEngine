import os
from pathlib import Path
import tre as be
from js import document
root=Path(os.environ["TRE_WEB_SAVE_DIR"])
assert os.environ["TRE_WEB_SAVE_PERSISTENT"]=="1"
save=root/"state.json"
visits=be.loadGame(str(save))["visits"] if save.exists() else 0
extracted=root/"verified-project"
if not extracted.exists():
    be.extractProject("/tmp/web-project.tre",str(extracted))
assert (extracted/"assets/marker.png").is_file()
try:be.extractProject("/tmp/web-project.tre",str(extracted))
except FileExistsError:pass
else:raise AssertionError("existing extraction destination overwritten")
backup=root/"backup.tre"
if not backup.exists():
    be.packProject(str(extracted),str(backup),entry="main.py")
assert be.projectInfo(str(backup))["entry"]=="main.py"
try:be.packProject(str(extracted),str(backup),entry="main.py")
except FileExistsError:pass
else:raise AssertionError("existing archive overwritten")
be.saveGame(str(save),{"visits":visits+1})
document.body.dataset.visits=str(visits+1)
be.start(320,240,"TRE Web persistence test")
be.setResolution(320,240)
be.setFPS(0)
be.setLighting(False)
cube=be.loadModel("cube",scale=2,color=(255,205,50),lit=False)
hud=be.loadHud("assets/marker.png",(4,4),(28,28),smooth=False)
position=0.0
def frame():
    global position
    if not be.running():return False
    if be.keyDown("d"):position=min(1.8,position+2.5*be.deltaTime())
    cube.pos(position,0,0)
    cube.render();hud.render()
    document.body.dataset.position=str(position)
    document.body.dataset.touches=str(len(be.touchPoints()))
    if be.touchPoints():
        document.body.dataset.touchx=str(be.touchPoints()[0][2])
    be.flip()
    return True
