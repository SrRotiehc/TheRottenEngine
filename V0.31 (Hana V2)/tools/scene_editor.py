"""Optional V0.31 scene-editor prototype, entirely in TRE and Python stdlib."""
from dataclasses import dataclass
from pathlib import Path
import argparse
import importlib.util
import math
import os
import sys
import tempfile
import uuid

# --smoke opts into a local Linux software/offscreen SDL context. No assets,
# private games, external packages, or visible window are needed for the test.
if "--smoke" in sys.argv and sys.platform.startswith("linux"):
    os.environ["SDL_VIDEODRIVER"]="offscreen"
    os.environ.setdefault("SDL_AUDIODRIVER","dummy")
if importlib.util.find_spec("tre") is None:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

W,H=960,600
PANEL=656
PRIMITIVES=("cube","sphere","cylinder","cone","capsule","pyramid")
PALETTE=((90,174,235),(242,173,70),(103,210,142),(211,130,225),
         (232,100,100),(125,210,210))
MAX_OBJECTS=64

def clamp(v,low,high):
    return min(high,max(low,v))

def triple(v,low,high,name):
    if not isinstance(v,(tuple,list)) or len(v)!=3:
        raise ValueError(f"Expected three {name} values")
    if any(type(n) not in (int,float) or not low<=n<=high for n in v):
        raise ValueError(f"Invalid {name} range")
    return tuple(float(n) for n in v)

def validate_record(record):
    if not isinstance(record,dict) or set(record)-{"id"}!={"name","primitive","pos","scale","rotation","color"}:
        raise ValueError("Invalid object record")
    name=record["name"]
    primitive=record["primitive"]
    if not isinstance(name,str) or not 1<=len(name)<=24 or not name.isascii() or not name.isprintable():
        raise ValueError("Invalid name")
    if primitive not in PRIMITIVES:
        raise ValueError("Unsupported primitive")
    color=triple(record["color"],0,255,"color")
    if any(n!=int(n) for n in color):
        raise ValueError("Color must use integer RGB")
    uid=record.get("id")
    if uid is None and "id" not in record:
        uid=uuid.uuid4().hex
    if not isinstance(uid,str) or len(uid)!=32 or any(c not in "0123456789abcdef" for c in uid):
        raise ValueError("Invalid object ID")
    return dict(id=uid,name=name,primitive=primitive,pos=triple(record["pos"],-50,50,"position"),
                scale=triple(record["scale"],.1,8,"scale"),
                rotation=tuple(n%360 for n in triple(record["rotation"],-360,360,"rotation")),
                color=tuple(map(int,color)))

@dataclass
class Item:
    id: str
    name: str
    primitive: str
    color: tuple
    model: object

    @classmethod
    def create(cls,record):
        record=validate_record(record)
        model=be.loadModel(record["primitive"],pos=record["pos"],scale=record["scale"],
                           rotation=record["rotation"],color=record["color"],castShadow=False)
        try:
            # Static colliders are for editor picking, not simulation. TRE's
            # raycast uses world-space collider geometry and stable body IDs.
            model.addPhysics("static")
        except Exception:
            model.unload()
            raise
        return cls(record["id"],record["name"],record["primitive"],record["color"],model)

    def record(self):
        return dict(id=self.id,name=self.name,primitive=self.primitive,color=list(self.color),
                    pos=list(self.model.pos()),scale=list(self.model.scale()),rotation=list(self.model.rotation()))

class Scene:
    def __init__(self):
        self.items=[]
        self.selected=None

    @property
    def current(self):
        return self.items[self.selected] if self.selected is not None else None

    def add(self,primitive,pos=None):
        if primitive not in PRIMITIVES or len(self.items)>=MAX_OBJECTS:
            raise ValueError("Primitive or scene limit")
        n=len(self.items)
        if pos is None:
            pos=(0,.5,0) if not self.current else (
                clamp(self.current.model.pos()[0]+1.5,-50,50),self.current.model.pos()[1],
                self.current.model.pos()[2])
        item=Item.create(dict(name=f"{primitive.upper()} {n+1:02d}",primitive=primitive,
                              pos=pos,scale=(1,1,1),rotation=(0,0,0),color=PALETTE[n%len(PALETTE)]))
        self.items.append(item)
        self.selected=n
        return item

    def cycle(self,direction=1):
        if not self.items:self.selected=None
        elif self.selected is None:self.selected=0 if direction>0 else len(self.items)-1
        else:self.selected=(self.selected+direction)%len(self.items)

    def pick(self,pixel):
        if pixel[0]>=PANEL:return self.selected
        origin=be.camera.pos()
        target=be.camera.screenToWorld(pixel,1)
        direction=tuple(a-b for a,b in zip(target,origin))
        hit=be.raycast(origin,direction,200)
        self.selected=next((i for i,item in enumerate(self.items) if hit and hit[0] is item.model),None)
        return self.selected

    def translate(self,delta):
        if self.current:
            model=self.current.model
            model.pos(tuple(clamp(a+b,-50,50) for a,b in zip(model.pos(),delta)))

    def rotate(self,delta):
        if self.current:
            model=self.current.model
            model.rotation(tuple((a+b)%360 for a,b in zip(model.rotation(),delta)))

    def resize(self,factor):
        if self.current:
            model=self.current.model
            model.scale(tuple(clamp(a*factor,.1,8) for a in model.scale()))

    def remove(self):
        if self.selected is not None:
            index=self.selected
            self.items.pop(index).model.unload()
            self.selected=min(index,len(self.items)-1) if self.items else None

    def snapshot(self):
        return {"schema":2,"selected":self.selected,"objects":[item.record() for item in self.items]}

    def save(self,path):
        if Path(path).suffix.lower()!=".json":
            raise ValueError("Scene file must end in .json")
        be.saveGame(path,self.snapshot())

    def load(self,path):
        if Path(path).suffix.lower()!=".json":
            raise ValueError("Scene file must end in .json")
        self.restore(be.loadGame(path))

    def snap(self,step=.5):
        if not math.isfinite(step) or step<=0:
            raise ValueError("Grid step must be positive")
        if self.current:
            model=self.current.model
            model.pos(tuple(clamp(round(x/step)*step,-50,50) for x in model.pos()))

    def restore(self,payload):
        if (not isinstance(payload,dict) or set(payload)!={"schema","selected","objects"}
                or type(payload["schema"]) is not int or payload["schema"] not in (1,2) or
                not isinstance(payload["objects"],list) or len(payload["objects"])>MAX_OBJECTS):
            raise ValueError("Unsupported scene schema or object limit")
        selected=payload["selected"]
        if selected is not None and (type(selected) is not int or not 0<=selected<len(payload["objects"])):
            raise ValueError("Invalid selection")
        records=[validate_record(r) for r in payload["objects"]]
        if (payload["schema"]==2 and any("id" not in row for row in payload["objects"])) or len({r["id"] for r in records})!=len(records):
            raise ValueError("Missing or duplicate object ID")
        # Transactional load: invalid or failed model creation leaves the old
        # editable scene alive. No arbitrary model/image paths in this schema.
        staged=[]
        try:
            for record in records:staged.append(Item.create(record))
        except Exception:
            for item in staged:item.model.unload()
            raise
        old=self.items
        self.items,self.selected=staged,selected
        for item in old:item.model.unload()

    def close(self):
        for item in self.items:item.model.unload()
        self.items.clear()
        self.selected=None

# Original compact 5x7 pixel glyphs. This tiny HUD font is generated at
# runtime, so a demo never needs an external font or texture file.
GLYPHS={
 "A":(14,17,17,31,17,17,17),"B":(30,17,17,30,17,17,30),"C":(14,17,16,16,16,17,14),
 "D":(30,17,17,17,17,17,30),"E":(31,16,16,30,16,16,31),"F":(31,16,16,30,16,16,16),
 "G":(14,17,16,23,17,17,14),"H":(17,17,17,31,17,17,17),"I":(31,4,4,4,4,4,31),
 "J":(7,2,2,2,2,18,12),"K":(17,18,20,24,20,18,17),"L":(16,16,16,16,16,16,31),
 "M":(17,27,21,21,17,17,17),"N":(17,25,21,19,17,17,17),"O":(14,17,17,17,17,17,14),
 "P":(30,17,17,30,16,16,16),"Q":(14,17,17,17,21,18,13),"R":(30,17,17,30,20,18,17),
 "S":(15,16,16,14,1,1,30),"T":(31,4,4,4,4,4,4),"U":(17,17,17,17,17,17,14),
 "V":(17,17,17,17,17,10,4),"W":(17,17,17,21,21,21,10),"X":(17,17,10,4,10,17,17),
 "Y":(17,17,10,4,4,4,4),"Z":(31,1,2,4,8,16,31),
 "0":(14,17,19,21,25,17,14),"1":(4,12,4,4,4,4,14),"2":(14,17,1,2,4,8,31),
 "3":(30,1,1,14,1,1,30),"4":(2,6,10,18,31,2,2),"5":(31,16,16,30,1,1,30),
 "6":(14,16,16,30,17,17,14),"7":(31,1,2,4,8,8,8),"8":(14,17,17,14,17,17,14),
 "9":(14,17,17,15,1,1,14),".":(0,0,0,0,0,12,12),"-":(0,0,0,31,0,0,0),
 "+":(0,4,4,31,4,4,0),"/":(1,1,2,4,8,16,16),":":(0,12,12,0,12,12,0),
 "?":(14,17,1,6,4,0,4)," ":(0,0,0,0,0,0,0),
}

class Label:
    def __init__(self,pos,color=(218,227,239),scale=2):
        self.pos,self.color,self.scale=pos,color,scale
        self.value=None
        self.texture=None
        self.hud=None

    def draw(self,text):
        text=text.upper()
        if text!=self.value:
            lines=text.splitlines() or [" "]
            width=max(1,max(map(len,lines)))*6
            height=len(lines)*9
            data=bytearray(width*height*4)
            rgba=bytes((*self.color,255))
            for row,line in enumerate(lines):
                for col,char in enumerate(line):
                    for y,bits in enumerate(GLYPHS.get(char,GLYPHS["?"])):
                        for x in range(5):
                            if bits & (1<<(4-x)):
                                at=((row*9+y)*width+col*6+x)*4
                                data[at:at+4]=rgba
            texture=be.createImage(width,height,bytes(data))
            size=(width*self.scale,height*self.scale)
            if self.hud is None:
                self.hud=be.loadHud(texture,pos=self.pos,size=size,transparent=True,smooth=False)
            else:
                self.hud.texture(texture)
                self.hud.size(size)
                self.texture.unload()
            self.texture=texture
            self.value=text
        self.hud.render()

class Editor:
    def __init__(self,path):
        self.undo=[]
        self.redo=[]
        self.gesture=None
        self.path=Path(path)
        self.scene=Scene()
        self.scene.add("cube",(-2,.5,0))
        self.scene.add("sphere",(0,.5,0))
        self.scene.add("cylinder",(2,.5,0))
        self.scene.selected=0
        self.yaw,self.pitch,self.radius=18.,25.,13.
        self.status="READY"
        self.floor=be.loadModel("cube",pos=(0,-.08,0),scale=(16,.12,16),
                                color=(30,41,55),lit=False,castShadow=False)
        self.line=be.loadModel("cube",scale=(16,.015,.018),color=(51,65,83),lit=False,castShadow=False)
        self.grid=[(0,0,i) for i in range(-8,9)]
        self.other_grid=[(i,0,0) for i in range(-8,9)]
        self.panel=be.loadHud("square",pos=(PANEL,0),size=(W-PANEL,H),color=(14,20,32),transparent=False)
        self.marker=be.loadHud("circle",size=(9,9),color=(255,220,60),transparent=True)
        self.title=Label((PANEL+12,14),color=(95,207,244))
        self.controls=Label((PANEL+12,68))
        self.values=Label((PANEL+12,310),color=(255,219,130))
        self.message=Label((PANEL+12,514),color=(145,225,180))
        self.camera()

    def camera(self):
        az,el=math.radians(self.yaw),math.radians(self.pitch)
        be.camera.pos(self.radius*math.sin(az)*math.cos(el),self.radius*math.sin(el),
                      self.radius*math.cos(az)*math.cos(el))
        be.camera.yaw((-self.yaw)%360)
        be.camera.pitch(self.pitch)
        be.camera.fov(52)

    def history(self,back=True):
        stack,other=(self.undo,self.redo) if back else (self.redo,self.undo)
        self.gesture=None
        if stack:
            current=self.scene.snapshot()
            self.scene.restore(stack[-1])
            stack.pop()
            other.append(current)
            self.status="UNDO" if back else "REDO"

    def remember(self,before,gesture=None):
        after=self.scene.snapshot()
        if before["objects"]!=after["objects"]:
            if gesture is None or gesture!=self.gesture:
                self.undo.append(before)
                del self.undo[:-64]
            self.redo.clear()
        self.gesture=gesture

    def update(self):
        scene=self.scene
        if be.keyPressed("u") or be.keyPressed("i"):
            self.history(be.keyPressed("u"))
            return
        before=scene.snapshot()
        if be.keyPressed("n"):
            scene.snap()
            self.status="GRID 0.5"
        dt=min(.1,be.deltaTime())
        held=lambda key:int(be.keyDown(key))
        if be.keyPressed("tab"):scene.cycle(-1 if be.keyDown("left shift") else 1)
        if be.mouseBTPressed("left"):scene.pick(be.mousePosXY())
        for key,primitive in zip("123456",PRIMITIVES):
            if be.keyPressed(key):
                try:scene.add(primitive);self.status="ADDED "+primitive.upper()
                except ValueError as error:self.status=str(error)
        if be.keyPressed("delete"):scene.remove();self.status="REMOVED"
        move=(held("d")-held("a"),held("e")-held("q"),held("s")-held("w"))
        turn=(held("t")-held("g"),held("r")-held("f"),held("y")-held("h"))
        scale=held("x")-held("z")
        if any(move):scene.translate(tuple(v*3*dt for v in move))
        if any(turn):scene.rotate(tuple(v*90*dt for v in turn))
        if scale:scene.resize(math.exp(scale*dt))
        orbit=held("right")-held("left");tilt=held("up")-held("down")
        wheel=be.mouseScroll()[1]
        if orbit or tilt or wheel:
            self.yaw=(self.yaw+orbit*50*dt)%360
            self.pitch=clamp(self.pitch+tilt*45*dt,5,80)
            self.radius=clamp(self.radius-wheel*.8,4,40)
            self.camera()
        for key,action,label in (("f5",scene.save,"SAVED"),("f9",scene.load,"LOADED")):
            if be.keyPressed(key):
                try:action(self.path);self.status=label+" "+self.path.name
                except (OSError,RuntimeError,ValueError,TypeError) as error:
                    self.status="ERROR "+str(error)
                    print(self.status,file=sys.stderr)

        gesture=(scene.selected,move,turn,scale) if any(move) or any(turn) or scale else None
        self.remember(before,gesture)

    def render(self):
        self.floor.render()
        self.line.renderInstances(self.grid)
        self.line.renderInstances(self.other_grid,rotations=[(0,90,0)]*len(self.other_grid))
        for item in self.scene.items:item.model.render()
        selected=self.scene.current
        if selected:
            point=be.camera.worldToScreen(selected.model.pos())
            if point and 0<=point[0]<PANEL and 0<=point[1]<H:
                self.marker.pos(point[0]-4,point[1]-4)
                self.marker.render()
        self.panel.render()
        self.title.draw("TRE SCENE EDITOR\nOPTIONAL V0.31 PROOF")
        self.controls.draw("TAB / CLICK SELECT\n1-6 ADD   DEL REMOVE\nWASD XZ   QE Y\nRF YAW    TG PITCH\nYH ROLL   ZX SCALE\nARROWS ORBIT\nWHEEL ZOOM\nF5 SAVE   F9 LOAD\nESC QUIT")
        text=f"OBJECTS {len(self.scene.items):02d}\n"
        if selected:
            text+=selected.name+"\n"
            fmt=lambda v:" ".join(f"{n:.1f}" for n in v)
            text+="POSITION\n"+fmt(selected.model.pos())+"\nROTATION\n"+fmt(selected.model.rotation())+"\nSCALE\n"+fmt(selected.model.scale())
        else:text+="NO SELECTION"
        self.values.draw(text)
        self.message.draw(self.status[:24]+"\n"+self.status[24:48])

def main(smoke=False,path="tre_editor_scene.json"):
    be.setFPS(0 if smoke else 60)
    if smoke and hasattr(be,"startOffscreen"):
        be.startOffscreen(W,H,driver="offscreen" if sys.platform.startswith("linux") else None)
    else:
        be.start(W,H,"TRE Scene Editor - optional prototype")
        be.setResolution(W,H)
        be.windowResizable(False)
    be.setPhysicsAuto(False)
    be.windowColor((8,13,21))
    be.setLighting(True)
    be.lighting.ambient(.55)
    be.lighting.indirect(0)
    editor=Editor(path)
    try:
        if smoke:
            # Test actual engine objects, selection ray, transformations, JSON
            # round trip, failure rollback, plus real rendered HUD/3D pixels.
            scene=editor.scene
            point=be.camera.worldToScreen(scene.items[0].model.pos())
            assert scene.pick(point[:2])==0
            scene.translate((.75,.25,-.5))
            scene.rotate((15,30,45))
            scene.resize(1.5)
            scene.add("cone",(-3,.5,-3))
            scene.add("capsule",(-1,.5,-3))
            scene.add("pyramid",(1,.5,-3))
            scene.cycle(-1)
            with tempfile.TemporaryDirectory() as directory:
                good=Path(directory)/"scene.json"
                bad=Path(directory)/"invalid.json"
                expected=scene.snapshot()
                scene.snap()
                editor.remember(expected)
                snapped=scene.snapshot()
                if snapped!=expected:
                    editor.history()
                    assert scene.snapshot()==expected
                    editor.history(False)
                    assert scene.snapshot()==snapped
                    editor.history()
                scene.save(good)
                scene.remove()
                scene.load(good)
                assert scene.snapshot()==expected
                corrupt=scene.snapshot()
                corrupt["objects"][0]["primitive"]="../../not-an-asset"
                be.saveGame(bad,corrupt)
                try:scene.load(bad)
                except ValueError:pass
                else:raise AssertionError("invalid primitive was accepted")
                assert scene.snapshot()==expected
                editor.status="SMOKE PASSED"
                editor.render()
                w,h,pixels=be.captureFrame()
                assert (w,h)==(W,H)
                def px(x,y):
                    i=(y*w+x)*4
                    return tuple(pixels[i:i+4])
                assert px(PANEL+2,H-2)==(14,20,32,255)
                assert any(px(x,y)[:3]==(95,207,244) for x in range(PANEL+12,PANEL+210) for y in range(14,30))
                assert len(set(pixels[i:i+4] for i in range(0,len(pixels),4)))>10
                be.flip()
                scene.cycle()
                editor.status="HUD UPDATED"
                editor.render()
                assert be.captureFrame()[:2]==(W,H)
                be.flip()
                print("TRE_SCENE_EDITOR_SMOKE_OK")
        else:
            while be.running():
                if be.keyPressed("escape"):break
                editor.update()
                editor.render()
                be.flip()
    finally:
        editor.scene.close()
        be.quit()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene",default="tre_editor_scene.json",help="JSON save/load path (F5/F9)")
    parser.add_argument("--smoke",action="store_true",help="automated synthetic scene test, no user save files")
    args=parser.parse_args()
    main(args.smoke,args.scene)
