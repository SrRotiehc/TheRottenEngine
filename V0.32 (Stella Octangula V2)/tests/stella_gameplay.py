"""Regression and public API coverage for the Stella gameplay services."""
from pathlib import Path
import json
import os
import sys
import tempfile
import time
import wave


def verify(be,call):
    be.start(240,160)
    try:
        be.setFPS(0)
        with tempfile.TemporaryDirectory() as folder:
            exercise(be,call,Path(folder))
    finally:
        be.quit()


def exercise(be,call,root):
    from unittest.mock import patch
    # Inspect the full restart request without replacing this test process.
    with patch.object(os,"execv") as execute, patch.object(be,"running",return_value=False):
        call(be.restart)
        assert execute.call_args.args[1][1:]==sys.orig_argv[1:]
    src = root/"src"
    src.mkdir()
    (src/"bot.py").write_text("from .settings import k\ndef fixed_update(g,dt):\n assert dt==1/120\n g.shared['data']['ticks']+=k\n")
    value = src/"settings.py"
    value.write_text("k=1")
    (src/"prefab.json").write_text(json.dumps(dict(model=dict(obj="cube"),scripts=["bot"],
             physics=dict(body="dynamic",gravity=False),data=dict(ticks=0,items=[]))))
    be.packProject(str(src),str(root/"bot.tre"),entry="bot.py")
    template = call(be.loadPrefab,str(root/"bot.tre"))
    one = call(template.spawn,(0,0,-4))
    two = call(template.spawn,(2,0,-4))
    one.data["items"].append(2)
    assert not two.data["items"]
    call(one.render)
    call(one.scripts.watch,True,interval=.05)
    be.flip()
    time.sleep(.025)
    be.flip()
    assert one.data["ticks"]==two.data["ticks"]>0
    be.pause()
    prev = one.data["ticks"]
    be.flip()
    assert one.data["ticks"]==prev
    be.pause(False)
    group = be.loadScripts(src,"bot",shared=dict(data=dict(ticks=0)))
    before = group.get("bot")
    value.write_text("k=")
    try:
        group.reload()
        raise AssertionError("Invalid source installed")
    except SyntaxError:
        assert group.get("bot") is before
    value.write_text("k=7")
    call(group.reload)
    assert group.get("bot").k==7
    group.close()
    call(be.setCCD,one.model)
    joint = call(be.createJoint,one.model,two.model,kind="spring",length=1.)
    call(joint.step,1/120)
    assert one.model.velocity()[0]>0>two.model.velocity()[0]
    call(joint.close)
    be.camera.pos(0,0,0)
    call(be.debugDraw,one.model,rays=[((-1,0,-4),(1,0,-4))],vectors=[((0,0,-4),(0,1,0))],
         contacts=[(0,0,-4)],bounds=[((-1,-1,-5),(1,1,-3))])
    call(one.close)
    assert not two.closed
    call(template.close)
    assert two.closed
    assert call(be.findPath,[[0,1],[0,0]],(0,0),(1,1),diagonal=True)==[(0,0),(0,1),(1,1)]
    nav = call(be.createNavMesh,[(0,0,0),(1,0,0),(1,0,1),(0,0,1)],[(0,1,2),(2,3,0)])
    a,b = (.8,0,.2),(.2,0,.8)
    assert call(nav.path,a,b)==[a,(.5,0.,.5),b]
    call(nav.block,call(nav.locate,a))
    assert not nav.path(a,b)
    dropped = []
    stream = call(be.streamWorld,lambda x,z:(x,z),radius=0,size=5,unload=dropped.append)
    assert (-1,0) in call(stream.update,(-.01,0,0))
    stream.update((20,0,0))
    call(stream.close)
    assert dropped==[(-1,0),(4,0)]
    pages = call(be.virtualTexture,lambda x,y,m:be.createImage(2,2,b"\xff"*16),pages=2)
    assert call(pages.page,0,0) is pages.page(0,0)
    call(pages.render,(0,0,80,80),size=40)
    call(pages.close)
    actor = be.loadModel(str(Path(__file__).resolve().parents[1]/"Scout.gltf"))
    sm = call(be.stateMachine,actor)
    call(sm.add,"idle",lambda dt:"walk",animation="Idle")
    sm.add("walk",animation="Walk")
    call(sm.change,"idle")
    call(sm.update,.02)
    assert actor.currentAnimation()=="Walk"
    names = ["Waist","Chest","Suit"]
    actor.stopAnimation()
    error = call(be.solveIK,actor,names,(.15,1.5,0),iterations=64)
    assert error<.01,error
    doll = call(be.createRagdoll,actor,names,radius=.01)
    call(doll.render)
    call(doll.close)
    tr = call(be.translations,{"pt":{"go":"Jogar"},"en":{"go":"Play","name":"{player}!"}},"pt",fallback="en")
    assert tr("go")=="Jogar" and tr("name",player="Ana")=="Ana!"
    call(tr.select,"en")
    assert tr("go")=="Play"
    ui = call(be.createUI,size=(240,160))
    call(ui.begin,pointer=(10,10),pressed=True,text="á")
    assert call(ui.textBox,"name",(0,0,50,20),"")=="á"
    call(ui.progress,"health",(0,25,50,5),.75)
    assert not call(ui.button,"go",(30,60,20,20))
    ui.begin(pointer=(30,5),pressed=True)
    assert call(ui.slider,"gain",(0,0,60,20),0.)==.5
    call(ui.close)
    wav = root/"test.wav"
    with wave.open(str(wav),"wb") as out:
        out.setparams((1,2,16000,0,"NONE","NONE"))
        out.writeframes(bytes(32000))
    sound = be.loadSound(str(wav))
    mixer = call(be.audioMixer)
    v = call(mixer.play,"fx",sound,loop=True)
    assert call(mixer.volume,"fx",.3)==.3 and be.isSoundPlaying(v)
    call(mixer.stop,"fx")
    call(mixer.close)
    be.flip()
    check_renderer(be,call)
    check_batch(be)
    print("STELLA_GAMEPLAY_OK")


def check_renderer(be,call):
    be.setFPS(0)
    call(be.setRenderThreads,2)
    box = be.loadModel("cube",pos=(0,0,-4))
    floor = be.loadModel("cube",pos=(0,-1,-4),scale=(10,.1,10))
    floor.addPhysics("static")
    call(be.setPBR,box,metallic=.4,roughness=.3,orm=be.createImage(1,1,bytes((255,200,190,255))))
    probes = call(be.bakeProbes,[(0,0,-4),(1,0,-4)],rays=8)
    assert call(probes.sample,(0,0,-4))[0]>0
    call(probes.apply,box)
    call(be.setPostEffects,hdr=True,taa=True,ssao=.5,ssr=.45,adaptive=False)
    be.setFrameInterpolation(True,mode="hybrid",multiplier=2)
    crosshair = be.loadHud("square",pos=(118,78),size=(4,4))
    for i in range(5):
        box.pos(.03*i,0,-4)
        floor.render()
        box.render()
        crosshair.render()
        be.flip()
        row = be.renderStats()
        assert row["frameGenQuality"]==1 and row["cameraPasses"]>0,row
        if i:
            assert row["motionObjects"]>=1 and row["interpolatedFrames"]==1,row
        else:
            assert row["historyResets"]==1
    print("HYBRID_OK",row["motionObjects"],row["frameGenGpuMs"],row["shaderCacheHits"])
    be.setFrameInterpolation(False)
    be.setPostEffects()
    be.setRenderThreads(1)
    be.setMaterialSorting(False)
    box.render()
    be.flip()


def check_batch(be):
    # A higher swap count is insufficient: inspect the actual synthetic image.
    be.windowColor((0,0,0))
    be.setPostEffects(adaptive=False)
    be.setFrameInterpolation(True,mode="hybrid",multiplier=2,cut=True)
    a,b = [be.loadModel("cube",lit=False,color=c) for c in [(255,0,0),(0,0,255)]]
    ui = be.loadHud("square",pos=(1,1),size=(12,12),color=(80,210,127))
    for i,x in enumerate((-.36,-.12,.12)):
        a.pos(x,.68,-4)
        b.pos(-x,-.68,-4)
        if i==2:
            be._readNextGenerated()
        a.render()
        b.render()
        ui.render()
        be.flip()
    row = be.renderStats()
    assert row["motionObjects"]==2 and row["instancedDraws"]>0,row
    w,h,pixels = be._generatedRGBA()
    assert len(pixels)==4*w*h and w>0
    assert bytes((80,210,127,255)) in pixels
    centers = []
    for channel in (0,2):
        xs = [(k//4)%w+.5 for k in range(channel,len(pixels),4) if pixels[k]>220]
        assert len(xs)>100
        centers.append(sum(xs)/len(xs))
        assert abs(centers[-1]-w*.5)<w*.011,(centers,w,h)
    print("BATCH_INTERMEDIATE_OK",w,h,centers)


if __name__=="__main__":
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
