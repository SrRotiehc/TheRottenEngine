from js import document
import tre as be
be.start(96,64)
be.setFPS(20)
be.windowColor((0,0,0))
assert set(be.textureFormats())=={"r8","rg8","rgb8","rgba8"}
hud=[]
for i,(name,data,expected) in enumerate((
    ("r8",bytes((64,)),(64,0,0,255)),
    ("rg8",bytes((64,128)),(64,128,0,255)),
    ("rgb8",bytes((64,128,192)),(64,128,192,255)),
    ("rgba8",bytes((64,128,192,255)),(64,128,192,255)),
)):
    texture=be.createTexture(1,1,data,name)
    assert texture.textureFormat()==name and texture.size()==(1,1)
    hud.append((be.loadHud(texture,pos=(i*24,0),size=(24,64),smooth=False),expected))
try:be.createTexture(1,1,bytes(8),"rgba16f")
except ValueError:pass
else:raise AssertionError("unsupported format accepted")
try:be.createTexture(1,1,b"","rgba8")
except ValueError:pass
else:raise AssertionError("bad payload accepted")
checked=False
def frame():
    global checked
    if not be.running():return False
    for item,_ in hud:item.render()
    if not checked:
        w,h,rgba=be.captureFrame()
        for i,(_,expected) in enumerate(hud):
            offset=((h//2)*w+i*24+12)*4
            assert tuple(rgba[offset:offset+4])==expected,(i,tuple(rgba[offset:offset+4]),expected)
        document.body.dataset.textures="pass"
        checked=True
    if be.keyDown("u"):be.setFPS(0)
    be.flip()
    return True
