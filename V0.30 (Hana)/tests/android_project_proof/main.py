# Synthetic test project; no BURN/zpace assets.
import os,time,tempfile,sys
from pathlib import Path
import tre
assert Path('nested/check.txt').read_text()=='TRE test asset\n'
assert os.environ.get('TRE_SAVE_DIR')
Path(os.environ['TRE_SAVE_DIR'],'probe-save.txt').write_text('saved from explicit project entry')
_tre_log('TRE_PROJECT_ASSET_AND_SAVE_OK')
if sys.platform=="android":
    # The new persistent extraction/mux APIs must reject before touching paths.
    for function,args in ((tre.extractProject,("missing.tre","never-created")),
                          (tre.muxMedia,("missing.mp4","missing.wav","never-created.mp4"))):
        try:function(*args)
        except RuntimeError as error:assert error.tre_code=="TRE-E003",error
        else:raise AssertionError("unsupported Android operation accepted")
    assert not Path("never-created").exists() and not Path("never-created.mp4").exists()
    _tre_log('TRE_ANDROID_PLATFORM_GUARDS_OK')
    # Temporary project operations are supported on Android and use the
    # same format as desktop. Keep all synthetic files app-private.
    with tempfile.TemporaryDirectory(dir=os.environ['TRE_SAVE_DIR']) as root:
        source=Path(root)/"source";source.mkdir()
        (source/"main.py").write_text("raise RuntimeError('never run this code')")
        (source/"asset.txt").write_text("checked")
        arc=Path(root)/"check.tre"
        try:
            tre.packProject(source,arc)
        except PermissionError as error:
            # Android app-private SELinux can forbid hardlinks. Preserve the
            # no-clobber promise; choose explicit overwrite only in our
            # private temporary directory with a nonexistent destination.
            assert error.tre_code=="TRE-E011" and not arc.exists(),error
            _tre_log('TRE_ANDROID_ATOMIC_NOCLOBBER_UNAVAILABLE')
            tre.packProject(source,arc,overwrite=True)
        assert tre.projectInfo(arc)["entry"]=="main.py"
        with tre.openProject(arc) as project:
            assert Path(project.asset("asset.txt")).read_text()=="checked"
    _tre_log('TRE_ANDROID_TEMP_PROJECT_OK')
tre.setFPS(30)
tre.start(128,96,'TRE project export')
tre.setResolution(128,96)
tre.setLighting(False)
tre.windowColor((0,0,0))
cube=tre.loadModel('cube',color=(255,0,0),lit=False)
cube.addPhysics("static",size=(1,1,1))
rays=[((0,0,5),(0,0,-1),10),((10,10,10),(1,0,0),1)]
hits=tre.raycastBatch(rays)
assert hits==[tre.raycast(*ray) for ray in rays]
assert hits[0][0] is cube and abs(hits[0][1]-4.5)<1e-5 and hits[1] is None
_tre_log('TRE_ANDROID_RAYCAST_BATCH_OK')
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
    # SDL's mouse-to-touch synthetic device uses touch ID -1.
    # Require an actual touchscreen event for this independent assertion.
    points=tre.touchPoints()
    if not touch and any(point[0]!=-1 for point in points):
        touch=True;_tre_log('TRE_ANDROID_TOUCH_OK '+repr(points))
    if keyboard and mouse and touch: break
tre.quit()
