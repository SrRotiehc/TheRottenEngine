"""Render generated, asymmetric test images. No game files or external assets."""
import ctypes
from pathlib import Path
import struct
import sys
import tempfile


def make_image(path, colors, columns=1, pad=0):
    rows = len(colors)//columns
    width, height = (columns*8+(columns+1)*pad, rows*8+(rows+1)*pad)
    data = bytearray(struct.pack("<BBB9xHHBB", 0, 0, 2, width, height, 24, 32))
    for y in range(height):
        for x in range(width):
            col, i = divmod(x-pad, 8+pad)
            row, j = divmod(y-pad, 8+pad)
            color = colors[row*columns+col] if max(i,j)<8 else (0,0,0)
            data.extend(reversed(color))
    path.write_bytes(data)
    return str(path)


def verify(b, call):
    b.start(160,120)
    b.setFPS(0)
    try:
        with tempfile.TemporaryDirectory() as directory:
            exercise(b, call, Path(directory))
    finally:
        b.quit()


def exercise(b, call, directory):
    gl = ctypes.WinDLL("opengl32.dll") if sys.platform=="win32" else ctypes.CDLL("libGL.so.1")
    pixel = (ctypes.c_ubyte*4)()

    def read(obj, after_draw=None):
        obj.render()
        if after_draw:
            after_draw()
        b.renderScene()
        w,h = b.resolution()
        gl.glReadPixels(w//2,h//2,1,1,0x1908,0x1401,pixel)
        b.flip()
        return tuple(pixel[:3])

    red,green,blue,white = (255,0,0),(0,255,0),(0,0,255),(255,255,255)
    atlas = make_image(directory/"grid.tga",[red,green,blue,white],2,1)
    first = make_image(directory/"first.tga",[red])
    second = make_image(directory/"second.tga",[green])
    b.camera.pos(0,0,0)
    b.camera.yaw(0)
    b.camera.pitch(0)
    b.lighting.ambient(0)
    b.lighting.indirect(0)
    b.lighting.intensity(0)
    b.lighting.specular(0)
    wall = b.loadModel("plane",pos=(0,0,-4),scale=4)
    lamp = b.loadModel("cube",pos=(0,0,-2))
    call(lamp.light,red,radius=4)
    assert call(lamp.hasLight)
    lit = read(wall)
    assert lit[0]>100 and max(lit[1:])<3, lit
    assert b.renderStats()["objectLights"]==1
    lamp.pos(9,0,-2)
    assert max(read(wall))<3
    lamp.pos(0,0,-2)
    lamp.light(color=green, angle=25)
    assert read(wall)[1]>100
    lamp.rotation(0,180,0)
    assert max(read(wall))<3
    lamp.light(False)
    assert not lamp.hasLight()
    lamp.light(True)
    call(lamp.removeLight)
    assert not lamp.hasLight() and max(read(wall))<3
    call(wall.material, emission=1, specular=0, shininess=32, receiveShadow=False, castShadow=False)
    assert min(read(wall))>240
    call(wall.opacity,.5)
    assert wall.opacity()==.5
    wall.material(lit=False,opacity=1,smooth=False,texture=first)
    wall.addPhysics("static")
    original = wall.clone()
    handle = call(b.loadTexture,second)
    assert handle.size()==(8,8)
    b.loadTexture(second).unload()
    b.clearCache()
    assert read(wall,lambda:call(wall.texture,handle))==red
    assert read(wall)==green and read(original)==red
    assert wall.pos()==(0,0,-4) and wall.hasPhysics()
    call(wall.normalMap,first)
    wall.normalMap(None)
    wall.texture(None)
    assert read(wall)==white
    wall.texture(first)
    try:
        wall.material(color=blue,opacity=2)
    except ValueError:
        assert wall.color()==white
    else:
        raise AssertionError("invalid material")
    sheet = call(b.spriteSheet,atlas,2,2,margin=1,spacing=1)
    sprite = call(sheet.sprite,2,pos=(0,0),size=(160,120))
    assert read(sprite)==blue
    call(sprite.texture,handle)
    assert read(sprite)==green
    clip = call(sheet.play,wall,[0,1,3,2],fps=8,loop=False)
    assert call(clip.playing) and call(clip.fps)==8
    call(clip.pause)
    call(clip.frame,1)
    assert read(wall,lambda:clip.frame(3))==green
    assert read(wall)==white
    call(clip.resume)
    call(clip.update,.25)
    assert clip.frame()==2 and not clip.playing()
    call(clip.play,loop=True)
    clip.fps(4)
    clip.update(1.25)
    assert clip.frame()==1
    call(clip.stop)
    assert clip.frame()==0 and not clip.playing()
    other = call(sheet.animation,[3,0],autoplay=False)
    sprite.texture(other)
    assert read(sprite)==white and read(wall)==red
    assert b.loadAsync("texture",second).result().size()==(8,8)
    ball = call(b.loadSphere,handle,pos=(0,0,-4),segments=12,rings=6,radius=1,lit=False)
    assert read(ball)==green
    ball.addPhysics("static")
    call(ball.reshapeSphere,radius=2,longitude=(0,180),latitude=(0,90),inside=True)
    assert ball.hasPhysics() and ball.pos()==(0,0,-4)
    ball.render()
    b.flip()
    for invalid in (lambda:b.loadSphere(segments=2),lambda:sheet.animation([4]),
                    lambda:b.spriteSheet(handle,3,3),lambda:lamp.light(radius=0)):
        try:
            invalid()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid geometry, frame or light accepted")
