# Synthetic test project; no BURN/zpace assets.
import os,time
from pathlib import Path
import tre
assert Path('nested/check.txt').read_text()=='TRE test asset\n'
assert os.environ.get('TRE_SAVE_DIR')
Path(os.environ['TRE_SAVE_DIR'],'probe-save.txt').write_text('saved from explicit project entry')
_tre_log('TRE_PROJECT_ASSET_AND_SAVE_OK')
tre.setFPS(30)
tre.start(128,96,'TRE project export')
tre.setResolution(128,96)
tre.setLighting(False)
tre.windowColor((0,0,0))
cube=tre.loadModel('cube',color=(255,0,0),lit=False)
hud=tre.loadHud('square',pos=(0,0),size=(24,24),color=(0,0,255))
cube.render();hud.render()
w,h,rgba=tre.captureFrame()
def pixel(x,y):return tuple(rgba[4*(y*w+x):4*(y*w+x)+3])
assert (w,h)==(128,96)
assert pixel(64,48)==(255,0,0) and pixel(8,8)==(0,0,255)
_tre_log('TRE_ANDROID_PROJECT_RENDER_OK '+repr((w,h,pixel(64,48),pixel(8,8))))
keyboard=mouse=touch=False
end=time.monotonic()+40
while tre.running() and time.monotonic()<end:
    cube.render();hud.render();tre.flip()
    if not keyboard and tre.keyPressed('space'):
        keyboard=True;_tre_log('TRE_ANDROID_KEYBOARD_OK')
    if not mouse and tre.mouseBTPressed('left'):
        mouse=True;_tre_log('TRE_ANDROID_MOUSE_OK '+repr(tre.mousePosXY()))
    if not touch and tre.touchPoints():
        touch=True;_tre_log('TRE_ANDROID_TOUCH_OK '+repr(tre.touchPoints()))
    if keyboard and mouse and touch: break
tre.quit()
