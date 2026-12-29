import os
from pathlib import Path
import tre as be
from js import document
root=Path(os.environ["TRE_WEB_SAVE_DIR"])
persistent=os.environ["TRE_WEB_SAVE_PERSISTENT"]
document.body.dataset.persistent=persistent
save=root/"small.json"
value=be.loadGame(str(save))["visits"] if save.exists() else 0
be.saveGame(str(save),{"visits":value+1})
document.body.dataset.visits=str(value+1)
be.start(160,120,"TRE browser storage policy")
be.setFPS(0)
def frame():
    if not be.running():return False
    if getattr(document.body.dataset,"writeLarge",None)=="1":
        be.saveGame(str(root/"big.txt"),"x"*4_000_000)
        document.body.dataset.writeLarge="done"
    be.flip()
    return True
