from pathlib import Path
import tre as be
from js import document
be.start(320,240,"TRE Web assets")
be.setResolution(320,240)
be.setFPS(0)
be.setLighting(False)
be.camera.pos(0,0,5)
red=be.loadHud("assets/red.jpg",(0,0),(24,24),smooth=False)
blue=be.loadHud("assets/blue.webp",(24,0),(24,24),smooth=False)
model=be.loadModel("assets/triangle.glb",color=(255,205,50),lit=False)
other=be.loadModel("assets/triangle.gltf",color=(255,205,50),lit=False)
sound=be.loadSound("assets/test.wav")
assert abs(sound.duration()-.5)<.02,sound.duration()
playback=None
checked=False
def frame():
    global playback,checked
    if not be.running(): return False
    model.render();red.render();blue.render()
    if not checked:
        w,h,rgba=be.captureFrame()
        def pixel(x,y):
            return tuple(rgba[(y*w+x)*4:(y*w+x)*4+3])
        assert pixel(10,10)[0]>230 and pixel(10,10)[1]<30,pixel(10,10)
        assert pixel(34,10)==(20,50,240),pixel(34,10)
        assert pixel(160,120)==(255,205,50),pixel(160,120)
        be.saveImage("/tmp/browser.jpg",w,h,rgba)
        assert Path("/tmp/browser.jpg").read_bytes()[:2]==b"\xff\xd8"
        document.body.dataset.assets="pass"
        checked=True
    if playback is None and be.keyDown("s"):
        playback=be.playSound(sound,volume=.4)
        assert be.isSoundPlaying(playback)
        document.body.dataset.audio="playing"
    elif playback is not None and not be.isSoundPlaying(playback):
        document.body.dataset.audio="finished"
    be.flip()
    return True
