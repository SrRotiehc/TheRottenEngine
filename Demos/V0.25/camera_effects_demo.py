"""Camera effects. Use 1/2/3 to shift focus, hold Z to zoom and press G to reload GLSL."""
import math
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
engine = here.parents[1] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "Camera | 1-3 Focus   Z Zoom   B Blur   F Filter   G GLSL   H HUD   R Reset")
cam = be.camera
cam.pos(0, 0.8, 10)
cam.pitch(6)
cam.fov(43)
cam.focus(8, range=2.7, blur=8)
cam.vignette(0.25)
be.windowColor((28, 49, 68))

# The three exhibits are 5, 8 and 12 units in front of the camera.
objects = []
def add(shape, pos, scale, color, **options):
    item = be.loadModel(shape, pos=pos, scale=scale, color=color, **options)
    objects.append(item)
    return item

add("cube", (0, -1.85, 0), (50, 0.2, 44), (78, 110, 122))
add("cube", (0, 1, -8), (46, 22, 0.3), (51, 80, 99))
for x in range(-14, 15):
    add("cube", (x, 1, -7.7), (0.07, 13, 0.15), (92, 137, 147))
for x, z, radius in [(-2, 5, 1.5), (0, 2, 2.15), (4.5, -2, 2.6)]:
    add("cylinder", (x, -1.35, z), (radius, 0.8, radius), (36, 57, 76))
    add("cylinder", (x, -0.93, z), (radius, 0.04, radius), (255, 224, 167), lit=False)

add("sphere", (-2, -0.27, 5), 1.28, (255, 93, 56))
ring = add("torus", (0, 0.15, 2), 2.03, (255, 193, 62), rotation=(68, 20, 0))
add("cube", (4.5, 0.58, -2), 1.65, (71, 224, 211), rotation=(35, 26, 45))

# HUD guides stay clear unless H is pressed.
guides = []
for x, y in [(400, 190), (560, 190), (400, 350), (560, 350)]:
    for w, h in [(18, 2), (2, 18)]:
        pos = (x if x < 480 else x - w, y if y < 270 else y - h)
        guides.append(be.loadHud("square", pos=pos, size=(w, h), opacity=0.85))

filters = ["none", "grayscale", "sepia", "invert", "warm", "cool", "noir"]
while be.running() and not be.keyPressed("escape"):
    for key, distance in [("1", 5), ("2", 8), ("3", 12)]:
        if be.keyPressed(key):
            cam.focus(distance, range=2.7, blur=8)
    if be.keyPressed("b"):
        cam.blur(0 if cam.blur() else 5)
    if be.keyPressed("f"):
        current = cam.filter()
        i = filters.index(current) + 1 if current in filters else 0
        cam.filter(filters[i % len(filters)])
    if be.keyPressed("g"):
        try:
            cam.loadFilter(str(here / "print_screen.glsl"))
            cam.filterParams(5)
        except RuntimeError as error:
            print(error)
    if be.keyPressed("h"):
        cam.includeHud(not cam.includeHud())
    if be.keyPressed("r"):
        cam.resetEffects()

    dt = be.deltaTime()
    target = 1.65 if be.keyDown("z") else 1.0
    cam.zoom(target + (cam.zoom() - target) * math.exp(-10 * dt))
    ring.rotate(y=22 * dt)
    for obj in objects:
        obj.render()
    be.renderHuds(guides)
    be.flip()

be.quit()
