# Synthetic test project; no BURN/zpace assets.
import os,time,tempfile,sys
from pathlib import Path
import tre
assert Path('nested/check.txt').read_text()=='TRE test asset\n', "nested asset mismatch"
assert os.environ.get('TRE_SAVE_DIR'), "missing app-private save directory"
save=Path(os.environ['TRE_SAVE_DIR'],'probe-save.txt')
if save.exists():
    assert save.read_text()=='saved from explicit project entry', "previous save mismatch: "+repr(save.read_text())
    _tre_log('TRE_ANDROID_RELAUNCH_SAVE_OK')
tre.saveGame(save,'saved from explicit project entry')
_tre_log('TRE_PROJECT_ASSET_AND_SAVE_OK')
if sys.platform=="android":
    # Missing native codec backend remains explicit, before touching paths.
    try:tre.muxMedia("missing.mp4","missing.wav","never-created.mp4")
    except RuntimeError as error:assert error.tre_code=="TRE-E003",error
    else:raise AssertionError("unsupported Android operation accepted")
    assert not Path("never-created.mp4").exists()
    _tre_log("TRE_ANDROID_PLATFORM_GUARDS_OK")
    with tempfile.TemporaryDirectory(dir=os.environ["TRE_SAVE_DIR"]) as root:
        source=Path(root)/"source";source.mkdir()
        (source/"main.py").write_text("raise RuntimeError('never run this code')")
        (source/"asset.txt").write_text("checked")
        arc=Path(root)/"check.tre"
        import errno
        unsupported={errno.ENOSYS,errno.EINVAL,errno.EOPNOTSUPP,errno.EPERM,errno.EACCES}
        atomic=True
        try:tre.packProject(source,arc)
        except OSError as error:
            # Old Android kernels and storage policies cannot be made atomic
            # by a check-then-rename fallback. Verify failed publication and
            # cleanup, then continue with explicit overwrite on a fresh path.
            assert error.tre_code=="TRE-E011" and error.errno in unsupported,error
            assert not arc.exists() and not list(Path(root).glob(".tre-project-*"))
            atomic=False
            _tre_log("TRE_ANDROID_ATOMIC_NOCLOBBER_UNAVAILABLE "+str(error.errno))
            tre.packProject(source,arc,overwrite=True)
        original=arc.read_bytes()
        try:tre.packProject(source,arc)
        except FileExistsError as error:assert error.tre_code=="TRE-E011",error
        else:raise AssertionError("existing archive was replaced")
        assert arc.read_bytes()==original
        assert tre.projectInfo(arc)["entry"]=="main.py"
        with tre.openProject(arc) as project:
            assert Path(project.asset("asset.txt")).read_text()=="checked"
        target=Path(root)/"persisted"
        if atomic:
            assert Path(tre.extractProject(arc,target))==target
            assert (target/"asset.txt").read_text()=="checked"
            try:tre.extractProject(arc,target)
            except FileExistsError as error:assert error.tre_code=="TRE-E011",error
            else:raise AssertionError("existing extraction was replaced")
            assert (target/"asset.txt").read_text()=="checked"
            # Test the kernel primitive independently of the Python precheck.
            first=Path(root)/"first";second=Path(root)/"second"
            first.write_text("first");second.write_text("second")
            assert tre._androidRenameNoReplace(str(first),str(second))==errno.EEXIST
            assert first.read_text()=="first" and second.read_text()=="second"
            a=Path(root)/"a";b=Path(root)/"b";a.mkdir();b.mkdir()
            assert tre._androidRenameNoReplace(str(a),str(b))==errno.EEXIST and a.is_dir() and b.is_dir()
            _tre_log("TRE_ANDROID_ATOMIC_PROJECT_OK")
        else:
            try:tre.extractProject(arc,target)
            except OSError as error:
                assert error.tre_code=="TRE-E011" and error.errno in unsupported,error
            else:raise AssertionError("persistent extraction unexpectedly succeeded")
            assert not target.exists() and not list(Path(root).glob(".tre-extract-*"))
            _tre_log("TRE_ANDROID_ATOMIC_EXTRACT_FAILSAFE_OK")
tre.setFPS(30)
tre.start(128,96,'TRE project export')
_tre_log("TRE_ANDROID_GL_VERSION "+repr(tre._versions().get("opengl"))+" "+str(tre.gpuName()))
tre.setResolution(128,96)
tre.setLighting(False)
tre.windowColor((0,0,0))
with tempfile.TemporaryDirectory(dir=os.environ["TRE_SAVE_DIR"]) as root:
    image=Path(root)/"pixel.png"
    tre.saveImage(image,2,2,bytes((30,210,90,255))*4)
    texture=tre.loadTexture(str(image))
    assert texture.size()==(2,2)
    tile=tre.loadHud(texture,pos=(0,0),size=(16,16),smooth=False)
    tile.render()
    w,h,rgba=tre.captureFrame()
    assert tuple(rgba[4*(5*w+5):4*(5*w+5)+3])==(30,210,90)
    tre.flip()
    tile.unload();texture.unload()
    wave=Path(root)/"silence.wav"
    tre.saveWave(wave,bytes(1600),sampleRate=8000,channels=1,sampleWidth=2)
    sound=tre.loadSound(str(wave))
    assert abs(sound.duration()-.1)<.001
    sound.unload()
_tre_log("TRE_ANDROID_IMAGE_WAVE_OK")
fontpath=Path("/system/fonts/Roboto-Regular.ttf")
if fontpath.is_file():
    font=tre.loadFont(str(fontpath),16)
    text=tre.loadText("TRE",font)
    assert text.size()[0]>0
    model=tre.loadText3D("TRE",font,lit=False)
    model.render()
    w,h,rgba=tre.captureFrame()
    assert any(rgba[i] or rgba[i+1] or rgba[i+2] for i in range(0,len(rgba),4))
    tre.flip()
    text.unload();model.unload()
    _tre_log("TRE_ANDROID_FONT_OK")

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
keyboard=mouse=touch=multitouch=resumed=False
end=time.monotonic()+90
_tre_log("TRE_ANDROID_LIFECYCLE_READY")
while tre.running() and time.monotonic()<end:
    before=time.monotonic()
    cube.render();hud.render();tre.flip()
    elapsed=time.monotonic()-before
    if not resumed and elapsed>.5 and tre.rawDeltaTime()==0:
        cube.render();hud.render()
        w,h,rgba=tre.captureFrame()
        assert pixel(64,48)==(255,0,0) and pixel(8,8)==(0,0,255)
        resumed=True;_tre_log("TRE_ANDROID_RESUME_OK "+repr(elapsed))
    if not keyboard and tre.keyPressed("space"):
        keyboard=True;_tre_log("TRE_ANDROID_KEYBOARD_OK")
    if not mouse and tre.mouseBTPressed("left"):
        mouse=True;_tre_log("TRE_ANDROID_MOUSE_OK "+repr(tre.mousePosXY()))
    points=[point for point in tre.touchPoints() if point[0]!=-1]
    if not touch and points:
        touch=True;_tre_log("TRE_ANDROID_TOUCH_OK "+repr(points))
    if not multitouch and len({(point[0],point[1]) for point in points})>=2:
        multitouch=True;_tre_log("TRE_ANDROID_MULTITOUCH_OK "+repr(points))
    if keyboard and mouse and touch and multitouch and resumed:break
assert keyboard and mouse and touch and multitouch and resumed, (keyboard,mouse,touch,multitouch,resumed)
_tre_log("TRE_ANDROID_RUNTIME_ALL_OK")
tre.quit()
