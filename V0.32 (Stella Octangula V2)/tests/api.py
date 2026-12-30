"""Call every public binding in a valid state. Discovery fails on untested additions."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

os.environ["SDL_AUDIODRIVER"] = "dummy"
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "Compilations"))
import tre as e

scopes = [e] + [v for k,v in vars(e).items() if not k.startswith("_") and isinstance(v,type)]
public = {f.__qualname__ for cls in scopes for k,f in vars(cls).items()
          if not k.startswith("_") and callable(f) and not isinstance(f,type)}
tested = set()


def call(function, *args, **kwargs):
    result = function(*args, **kwargs)
    tested.add(function.__qualname__)
    return result


def window():
    assert call(e.gpuCapabilities) is None
    assert isinstance(call(e.setGPU), list)
    assert isinstance(e.setGPU("discrete"),list)
    call(e.start, 320, 240, "TRE audit")
    assert call(e.running)
    call(e.setFPS, 0)
    with tempfile.TemporaryDirectory() as project_root:
        Path(project_root,"logic.py").write_text("def start(game): game.shared['ready'] = True\n")
        scripts = call(e.loadScripts,project_root)
        module = call(scripts.add,"logic")
        assert module is call(scripts.get,"logic.py")
        call(scripts.enable,"logic")
        call(scripts.emit,"ready")
        e.flip()
        assert scripts.shared["ready"]
        call(scripts.remove,"logic")
        call(scripts.close)
    call(e.ver)
    assert call(e.gpuName) and call(e.deltaTime) > 0
    assert call(e.gpuCapabilities)["version"] >= (3, 3)
    assert call(e.systemInfo)["graphics"]["version"] >= (3, 3)
    call(e.windowTitle, "Teste 雨")
    assert call(e.windowTitle) == "Teste 雨"
    call(e.windowIcon, str(root / "src/tre-icon.png"))
    call(e.windowColor, (2,3,4))
    call(e.windowResizable, True)
    call(e.windowBordered, True)
    call(e.windowLimits, (120,90), (960,720))
    call(e.windowAspect, 4/3)
    call(e.windowSize, 320,240)
    assert call(e.windowSize) == (320,240)
    call(e.windowAspect)
    call(e.windowLimits)
    call(e.windowPosition, 5,5)
    assert len(call(e.windowPosition)) == 2
    call(e.windowCenter)
    assert 0 <= call(e.windowMonitor) < call(e.monitorCount)
    call(e.windowMonitor, e.windowMonitor())
    assert isinstance(call(e.displayModes),list)
    assert 0 <= call(e.windowOpacity) <= 1
    if sys.platform == "win32":
        call(e.windowOpacity, .8)
        assert abs(e.windowOpacity()-.8)<.01
        call(e.windowOpacity, 1.)
    call(e.windowAlwaysOnTop, False)
    for action in [e.windowHide, e.windowShow, e.windowFocus, e.windowMaximize,
                   e.windowRestore, e.windowMinimize, e.windowRestore]:
        call(action)
    assert isinstance(call(e.windowFocused),bool)
    call(e.toggleFullscreen)
    call(e.windowMode, "windowed")
    assert call(e.windowMode)=="windowed"
    primary = call(e.currentWindow)
    secondary = call(e.createWindow, 180,120,"Second")
    call(e.useWindow,secondary)
    assert call(e.windowOpen,secondary) and e.currentWindow()==secondary
    call(e.closeWindow,secondary)
    assert call(e.windows)==[primary] and e.currentWindow()==primary
    call(e.setRenderDepth,10000)
    call(e.setRenderDepth)
    call(e.setResolution,192,128)
    assert call(e.resolution)==(192,128)
    call(e.setMouseCap,False)
    call(e.setMouseGrab,False)
    call(e.setMouseLock,True)
    assert call(e.mouseLock) and e.mousePosXY()==(96,64)
    call(e.setMouseLock,False)
    assert not call(e.mouseLock)
    assert not call(e.mouseCap) and not call(e.mouseGrab)
    for f in (e.mousePos,e.mousePosXY,e.mouseScroll):
        assert len(call(f))==2
    for f in (e.keyDown,e.keyPressed):
        assert isinstance(call(f,"a"),bool)
    for f in (e.mouseBTDown,e.mouseBTPressed):
        assert isinstance(call(f,1),bool)
    call(e.setWireframe,False)
    call(e.setShade,(255,255,255))
    call(e.setSmoothing,True)
    assert call(e.smoothing)
    for f in (e.setGpuSkinning,e.setInstancing,e.setHudBatching):
        call(f,True)
    call(e.loadLighting,str(root / "lighting.txt"))
    call(e.setLighting,True)
    c=e.camera
    call(c.pos,0,0,5)
    call(c.yaw,0)
    call(c.pitch,0)
    call(c.fov,60)
    call(c.zoom,1.5)
    call(c.blur,1)
    call(c.focus,5,2,4)
    call(c.exposure,1)
    call(c.brightness,.25)
    call(c.saturation,.5)
    call(c.contrast,1.25)
    call(c.gamma,2)
    call(c.vignette,.5)
    call(c.includeHud,True)
    call(c.filter,"sepia",.25)
    with tempfile.TemporaryDirectory() as temp:
        file=Path(temp)/"fade.glsl"
        file.write_text("vec3 filterColor(vec3 c, vec2 p) { return c*params.x; }")
        call(c.loadFilter,str(file))
    call(c.filterParams,.5)
    call(c.filterStrength,.75)
    assert c.zoom()==1.5 and c.blur()==1 and c.focus()==(5,2,4)
    assert c.contrast()==1.25 and c.saturation()==.5 and c.gamma()==2
    assert c.exposure()==1 and c.brightness()==.25 and c.vignette()==.5
    assert c.filterParams()==(.5,0,0) and c.filterStrength()==.75 and c.includeHud()
    call(c.resetEffects)
    assert c.zoom()==1 and c.filter()=="none" and c.focus()[0]==0
    call(c.rotate,0,0)
    assert call(c.point,5)==(0,0,0)
    call(c.rotate,0,120,30,free=True)
    assert call(c.roll)==30 and c.pitch()==120
    call(c.rotate,0,0,free=False)
    assert c.roll()==0 and c.pitch()==89
    call(c.pitch,0)
    anchor=call(e.loadModel,"cube",pos=(2,3,4))
    call(c.attachTo,anchor,2)
    assert call(c.isAttached) and c.pos()==(2,3,2)
    call(anchor.pos,3,4,5)
    assert c.pos()==(3,4,3)
    call(c.detach)
    assert not c.isAttached()
    call(anchor.unload)
    call(c.pos,0,0,5)


def body(item,other,dims):
    zero = (0,)*dims
    call(item.addPhysics,gravity=False)
    call(other.addPhysics,"static")
    assert call(item.hasPhysics) and call(item.collidesWith,other)
    assert isinstance(call(item.isGrounded),bool)
    call(item.collision,False)
    call(item.gravity,True)
    assert not item.collision() and item.gravity()
    call(item.force,zero)
    call(item.velocity,zero)
    assert call(item.rotationLocked)
    call(item.rotationLocked,False)
    spin=(0,0,90) if dims==3 else 90
    call(item.angularVelocity,spin)
    assert call(item.angularVelocity)==spin
    call(item.rotationLocked,True)
    assert item.angularVelocity()==(zero if dims==3 else 0)
    call(item.applyImpulse,(1,)*dims)
    assert item.velocity()==(1,)*dims
    call(item.removePhysics)
    other.removePhysics()


def groups():
    base=e.loadModel("cube")
    player=e.loadModel("cube")
    player.addPhysics("static")
    assert base.renderInstances([]) is None
    one=base.renderInstances([(0,0,0),(4,0,0)],collision=True)
    assert isinstance(one,e.ModelGroup) and len(one)==2
    assert call(one.hits,player)==[0] and player.collidesWith(one)
    assert call(one.collidesWith,player)
    call(one.removePhysics)
    assert not one[0].hasPhysics()
    one[-1].addPhysics("static")
    try:
        one.addPhysics()
    except RuntimeError:
        assert not one[0].hasPhysics() and one[1].hasPhysics()
    else:
        raise AssertionError("group addPhysics must roll back")
    call(one.unload)
    line=call(base.instances,[(4,0,0),(0,0,0)],[(0,0,0),(0,90,0)],
              [(2,1,1),(1,1,1)],[(5,10,20),(30,40,50)],collision=True)
    assert line.hits(player)==[1] and line[0].scale()==(2,1,1)
    assert line[1].color()==(30,40,50) and line[1].rotation()==(0,90,0)
    line.unload()
    clones=call(base.clone,count=4,step=(4,0,0))
    assert [c.pos()[0] for c in clones]==[0,4,8,12]
    call(clones.addPhysics,"kinematic",sensor=True)
    call(clones.move,z=1)
    call(clones.rotate,y=90)
    call(clones.color,(12,34,56))
    assert clones[1].color()==(12,34,56) and clones[2].rotation()[1]==90
    clones.move(z=-1,local=False)
    held=clones[0]
    call(clones.rule,move=(0,0,.1),removeOn=player)
    call(clones.render)
    clones.render()
    assert clones[1].pos()==(4,0,0)
    e.flip()
    assert len(clones)==3 and not held.hasPhysics()
    assert abs(clones[0].pos()[2]-.1*e.deltaTime())<1e-9
    assert clones[0].pos()[0]==4 and not player.collidesWith(clones)
    clones.rule()
    call(clones.remove,-1)
    assert len(clones)==2
    clones.unload()
    assert not len(clones)
    player.unload()
    print("GROUPS_OK")


def rolling():
    # Match the visible angle, collider orientation and speed at contact.
    ramp=e.loadModel("plane",pos=(0,-1,0),scale=8,rotation=(90,45,20))
    ball=e.loadModel("sphere")
    ramp.addPhysics("static")
    ball.addPhysics()
    assert not ball.rotationLocked()
    e.stepPhysics(.6)
    assert ball.pos()[0]<0 and ball.angularVelocity()[2]>0 and ball.rotation()[2]>0
    assert ball.isGrounded()
    ball.rotationLocked(True)
    angle=ball.rotation()
    e.stepPhysics(.1)
    assert ball.rotation()==angle
    ball.angularVelocity(0,90,0)
    assert not ball.rotationLocked()
    ball.unload()
    ramp.unload()

    ramp=e.loadHud("square",pos=(0,150),size=(400,10),rotation=340)
    disk=e.loadHud("circle",pos=(190,118),size=(20,20))
    ramp.addPhysics("static")
    disk.addPhysics()
    e.stepPhysics2D(.4)
    assert disk.pos()[0]>190 and disk.angularVelocity()<0
    assert 0<disk.rotation()<360 and disk.isGrounded()
    disk.unload()
    ramp.unload()

    # Positive public HUD spin matches rotate() despite the downward Y axis.
    bar=e.loadHud("square",pos=(50,60),size=(40,10),pivot=(0,0))
    bar.addPhysics("kinematic")
    bar.angularVelocity(90)
    e.stepPhysics2D(1)
    assert abs(bar.rotation()-90)<.01
    assert abs(bar.pos()[0]-65)<.01 and abs(bar.pos()[1]-85)<.01
    bar.unload()


def scene():
    call(e.setPhysicsAuto,False)
    groups()
    call(e.setPhysicsAuto2D,False)
    call(e.setGravity,(0,-10,0))
    call(e.setGravity2D,(0,600))
    assert call(e.getGravity)==(0,-10,0) and call(e.getGravity2D)==(0,600)
    rolling()
    a=call(e.loadModel,"cube")
    b=e.loadModel("cube")
    h=call(e.loadHud,"square",size=(15,15))
    k=e.loadHud("square")
    body(a,b,3)
    body(h,k,2)
    call(e.stepPhysics,1/60)
    call(e.stepPhysics2D,1/60)
    for obj,dims in [(a,3),(h,2)]:
        call(obj.pos,(0,)*dims)
        call(obj.rotate,5)
        call(obj.rotation,*([0]*dims if dims==3 else [0]))
        call(obj.move,*([0]*dims))
        call(obj.color,(200,180,80))
        call(obj.smooth,False)
        call(obj.transparent,False)
        assert obj.pos()==(0,)*dims and obj.color()==(200,180,80)
    for f in (a.lighting,a.receiveShadow,a.castShadow):
        call(f,True)
    call(a.scale,1)
    variant=call(a.clone, color=(5,10,15))
    assert len(call(variant.repeat,2))==2 and variant.color()==(5,10,15)
    assert len(call(a.axes))==3 and call(a.point,2)==(0,0,-2)
    call(b.attachTo,a,1,rotation="copy")
    assert call(b.isAttached)
    call(b.attachmentRotation,"face")
    call(b.detach)
    assert not b.isAttached()
    verts=call(a.vertices)
    assert verts and call(a.triangles)
    call(a.setVertex,0,verts[0])
    call(a.setVertices,verts)
    call(a.setMesh,[(-1,0,0),(1,0,0),(0,1,0)],[(0,1,2)])
    call(a.resetMesh)
    actor=e.loadModel(str(root/"Scout.gltf"))
    assert "Head" in call(actor.nodes)
    assert isinstance(call(actor.bones),list)
    assert call(actor.nodeParent,"Beacon")=="Antenna"
    call(actor.setNodeParent,"Beacon","Head")
    call(actor.resetHierarchy)
    call(actor.setNode,"Antenna",scale=(1,2,1))
    assert len(call(actor.nodePosition,"Beacon"))==3
    call(actor.resetNode)
    call(a.addAnimation,"Jump",[{"time":0,"pos":(0,0,0)},{"time":1,"pos":(0,1,0)}])
    assert "Jump" in call(a.animations)
    call(a.playAnimation,"Jump")
    assert call(a.animationLength)==1 and call(a.currentAnimation)=="Jump"
    call(a.animationAuto,False)
    call(a.animationSpeed,1)
    call(a.animationTime,0)
    call(a.updateAnimation,.25)
    assert a.animationTime()==.25
    call(a.pauseAnimation)
    call(a.resumeAnimation)
    assert call(a.isAnimationPlaying)
    call(a.stopAnimation)
    call(a.render)
    call(b.renderInstances,[(-1,0,0),(1,0,0)])
    call(h.size,(16,18))
    call(h.opacity,.7)
    call(h.pivot,(.5,.5))
    assert len(call(h.imageSize))==2
    line=e.loadHud("line",points=[(10,20),(90,30)])
    call(line.thickness,3)
    assert len(call(line.points))==2 and line.thickness()==3
    call(h.render)
    call(h.renderInstances,[(25,10),(45,10)],rotations=[30,75])
    call(e.renderHuds,[line,k])
    call(e.renderScene)
    assert call(e.renderStats)["hudItems"]==5
    call(e.flip)
    call(h.unload)
    call(a.unload)


def media(folder):
    path=folder/"ação.wav"
    with wave.open(str(path),"wb") as file:
        file.setparams((1,2,8000,0,"NONE",""))
        file.writeframes(bytes(16000))
    sound=call(e.loadSound,str(path))
    assert call(sound.duration)==1
    emitter=e.loadModel("cube")
    voice=call(emitter.playSound,sound,.3,True,minDistance=1,maxDistance=10)
    call(e.setSoundSource,voice,(1,2,3))
    emitter.unload()
    assert e.isSoundPlaying(voice)
    e.stopSound(voice)
    player=call(e.playSound,sound,loop=True)
    call(e.setSoundVolume,player,.3)
    call(e.setSoundPitch,player,.75)
    call(e.setSoundDistortion,player,.5)
    call(e.setMasterVolume,.6)
    assert call(e.getMasterVolume)==.6
    call(e.pauseSound,player)
    assert call(e.isSoundPaused,player)
    call(e.resumeSound,player)
    assert call(e.isSoundPlaying,player)
    call(e.stopSound,player)
    call(e.stopAllSounds)
    call(sound.unload)
    fontpath=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts/arial.ttf" if sys.platform=="win32" else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font=call(e.loadFont,str(fontpath),22)
    assert call(font.size)==22
    sign3d=call(e.loadText3D,"A",font)
    sign3d.unload()
    label=call(e.loadText,"A",font)
    call(label.text,"Olá")
    assert call(label.font) is font and label.text()=="Olá"
    assert call(label.size)[0]>0
    call(label.unload)
    image=str(root/"src/tre-icon.png")
    clip=call(e.loadAnimation,[image,image],fps=2)
    assert call(clip.duration)==1 and call(clip.fps)==2
    assert not call(clip.hasAudio)
    call(clip.play,loop=True)
    assert call(clip.looping) and call(clip.playing)
    call(clip.pause)
    assert call(clip.paused)
    call(clip.volume,.25)
    call(clip.seek,.5)
    assert call(clip.time)==.5 and clip.volume()==.25
    call(clip.resume)
    call(clip.stop)
    clip.unload()
    film=folder/"vídeo.mov"
    subprocess.run(["ffmpeg","-v","error","-nostdin","-filter_threads","1","-loop","1",
                    "-framerate","5","-i",image,"-i",str(path),"-t","1","-c:v","qtrle",
                    "-pix_fmt","argb","-c:a","pcm_s16le",str(film)],check=True,timeout=30)
    video=call(e.loadVideo,str(film))
    assert video.hasAudio() and video.duration()>0
    video.play()
    e.loadHud(video).render()
    e.flip()
    video.unload()


window()
try:
    scene()
    with tempfile.TemporaryDirectory() as folder:
        media(Path(folder))
    call(e.stop)
    assert not e.running()
finally:
    call(e.quit)
# Hana coverage is collected separately in the same interpreter.
sys.path.insert(0,str(root/"tests"))
from hana import verify
verify(e, call)
from appearance import verify as verify_appearance
verify_appearance(e, call)
from input_devices import verify as verify_input_devices
verify_input_devices(e,call,tested.add)
with tempfile.TemporaryDirectory() as folder:
    save=Path(folder)/'game.json'
    call(e.saveGame,save,{'score':42})
    assert call(e.loadGame,save)=={'score':42}
from raycast2d import verify as verify_raycast2d
verify_raycast2d(e,call)
from wind import verify as verify_wind
verify_wind(e, call)
from tools_math import verify as verify_tools
verify_tools(e, call)
e.start(96,64)
try:
    a=e.loadModel("cube")
    source=e.loadModel("sphere")
    call(a.replaceMesh,source)
finally:
    e.quit()
from image_export import verify as verify_image_export
verify_image_export(e,call)
from mesh_edit import verify as verify_mesh_edit
verify_mesh_edit(e,call)
from media_export import verify as verify_media_export
verify_media_export(e,call)
e.start(128,96)
try:
    target=call(e.createRenderTarget,64,48)
    m=e.loadModel("cube")
    call(target.capture,lambda:m.render())
    call(target.resize,32,24)
    call(target.composite,[])
    target.unload()
finally:
    e.quit()
from data_creation import verify as verify_data_creation
verify_data_creation(e,call)
from mesh_slice import verify as verify_mesh_slice
verify_mesh_slice(e,call)
from frame_recording import verify as verify_frame_recording
verify_frame_recording(e,call)
e.start(96,64)
try:
    h=e.loadHud("square")
    call(h.mask,None)
    call(h.shader,"vec4 hudColor(vec4 color, vec2 uv, vec4 params){return color;}")
    call(h.shader,None)
finally:
    e.quit()
from render_camera import verify as verify_render_camera
verify_render_camera(e,call)
from surface_transition import verify as verify_surface_transition
verify_surface_transition(e,call)
from texture_formats import verify as verify_texture_formats
verify_texture_formats(e,call)
e.start(96,64)
try:
    source=e.createImage(2,2,bytes((64,128,192,255))*4)
    call(e.setUpscaling,"adaptive",.25)
    enlarged=call(e.upscaleTexture,source,4,4)
    mid=call(e.interpolateFrames,enlarged,enlarged,.5)
    assert mid.size()==(4,4)
    call(e.setUpscaling)
finally:
    e.quit()
from project_archive import verify as verify_project_archive
verify_project_archive(e,call)
from project_extract import verify as verify_project_extract
verify_project_extract(e,call)
from reflection import verify as verify_reflection
verify_reflection(e,call)
from liquid import verify as verify_liquid
verify_liquid(e,call)
from deformation import verify as verify_deformation
verify_deformation(e,call)
from audio_input import verify as verify_audio_input
verify_audio_input(e,call)
e.start(96,64)
try:
    call(e.renderVolume,(0,0,0),density=0)
    e.flip()
    model=e.loadModel("cube",pos=(0,0,-4))
    call(model.reflectivity,.25)
    assert call(model.reflectivity)==.25
    call(e.setRayTracing,True,backend="gpu")
    model.render()
    e.flip()
    assert call(e.rayTracingInfo)["backend"]=="gpu"
    call(e.setRayTracing,False)
finally:
    e.quit()
from camera_input import verify as verify_camera_input
verify_camera_input(e,call)
from headless import verify as verify_headless
verify_headless(e,call)
from media_mux import verify as verify_media_mux
verify_media_mux(e,call)
from raycast_batch import verify as verify_raycast_batch
verify_raycast_batch(e,call)
from raytrace_image import verify as verify_raytrace_image
verify_raytrace_image(e,call)
from system_helpers import verify as verify_system_helpers
verify_system_helpers(e,call)
from performance_api import verify as verify_performance
verify_performance(e,call)
assert call(e.androidMedia)=="unavailable"
call(e.setCompatibility,"legacy")
e.start(160,120)
try:
    assert call(e.capabilities)["effective"]=="legacy"
    assert call(e.safeArea)==(0,0,*e.resolution())
    assert e.capabilities()["shadowSize"]<=1024
    assert not e.capabilities()["gpuSkinning"]
    e.flip()
finally:
    e.quit()
    e.setCompatibility(None)
e.start(128,96)
try:
    call(e.setProfiler,frames=5)
    call(e.showProfiler,True)
    call(e.warmup,upscaling=True)
    call(e.actionContext,"play")
    call(e.bindAction,"jump",["space","gamepad_a"])
    for fn in (e.actionPressed,e.actionDown,e.actionReleased):
        call(fn,"jump")
    call(e.actionAxis,"left","right")
    bindings=call(e.inputMap)
    call(bindings.context,"menu")
    call(bindings.bind,"select",["return","mouse:left"])
    for fn in (bindings.value,bindings.down,bindings.pressed,bindings.released):
        call(fn,"select")
    with tempfile.TemporaryDirectory() as directory:
        call(bindings.save,str(Path(directory)/"controls.json"))
        call(bindings.clear)
        task=call(e.preload,directory)
        assert call(task.ready) and not call(task.result)
        assert call(task.progress)["total"]==0
        call(task.close)
    released=[]
    call(e.registerScene,"test",lambda:None)
    call(e.loadScene,"test")
    call(e.own,object(),lambda:released.append(True))
    call(e.changeScene,"test")
    assert released==[True]
    call(e.unloadScene,"test")
    e.flip()
    assert call(e.profilerReport)["frames"]
    e.setProfiler(False)
finally:
    e.quit()
from stella_gameplay import verify as verify_gameplay
verify_gameplay(e,call)
from stella_interaction import verify as verify_interaction
from stella_online import verify as verify_online
verify_interaction(e,call)
verify_online(e,call)
assert tested==public, (sorted(public-tested), sorted(tested-public))
print("API_CALLS_OK",sys.version.split()[0],len(tested))
