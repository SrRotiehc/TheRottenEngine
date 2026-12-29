"""Global ray tracing in Hana. R toggles RT, L changes sunlight, F11 toggles fullscreen."""
import tre as be


def main():
    be.setGPU("discrete")
    be.start(1280, 720, "Ball", True)
    try:
        be.windowResizable(False)
        be.setFPS(60)
        be.camera.pitch(30)
        floor = be.loadModel("plane", "", (0, 0, 0), 5, (90, 45, 0))
        floor.addPhysics("static")
        floor.reflectivity(.3)
        ball = be.loadModel("sphere", "", (0, 1.5, 0), color=(255, 110, 55))
        ball.addPhysics("dynamic", friction=.5, restitution=.3)
        ball.airDrag(.5)

        rt = True
        warm = False
        be.setRayTracing(rt)
        last_title = ""
        while be.running() and not be.keyPressed("escape"):
            if be.keyPressed("r"):
                rt = not rt
                be.setRayTracing(rt)
            if be.keyPressed("l"):
                warm = not warm
                be.lighting.sunColor((255, 145, 70) if warm else (255, 240, 216))
                be.lighting.direction(1 if warm else -.65, 1, .55)

            dx = be.keyDown("d") - be.keyDown("a")
            dz = be.keyDown("s") - be.keyDown("w")
            ball.force((dx * 8, 0, dz * 8))
            if be.keyPressed("space") and ball.isGrounded():
                ball.applyImpulse((0, 6, 0))
            x, y, z = ball.pos()
            be.camera.pos(x, y + 5, z + 8)
            floor.render()
            ball.render()
            be.flip()

            mode = "raster"
            if rt:
                info = be.rayTracingInfo()
                mode = f"{info['backend']} {info['width']}x{info['height']} {info['fallback']}".strip()
            title = f"Ball | {mode} | R: ray tracing | L: sun | F11: fullscreen"
            if title != last_title:
                be.windowTitle(title)
                print(title, flush=True)
                last_title = title
    finally:
        be.quit()


if __name__ == "__main__":
    main()
