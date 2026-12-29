"""WASD, espaço para pular, F para mudar a interpolação e Esc para sair."""
from pathlib import Path
import sys
import tre as be


def main(smoke=False):
    be.start(640,360,"Stella Octangula V2 | Scripts")
    try:
        be.setFPS(0 if smoke else 60)
        game = be.loadScripts(Path(__file__).parent, "world", "actors.player", "follow")
        modes = ("off", "flow", "pyramid", "cascade")
        index = 3
        be.setFrameInterpolation(True, mode=modes[index], multiplier=2)
        frames = 0
        while be.running() and not be.keyPressed("escape"):
            if be.keyPressed("f"):
                index = (index + 1) % len(modes)
                be.setFrameInterpolation(index != 0, mode=modes[index] if index else "blend")
            be.flip()
            frames += 1
            if frames % 30 == 0:
                info = be.renderStats()
                be.windowTitle(f"{modes[index]} | {info['realFPS']:.1f} reais | {info['presentFPS']:.1f} enviados/s")
            if smoke and frames == 4:
                assert game.shared["ticks"] == 4
                assert be.renderStats()["motionPasses"] == 4
                assert game.shared["camera_ready"]
                break
    finally:
        be.quit()


if __name__ == "__main__":
    main("--smoke" in sys.argv)
