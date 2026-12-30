# Getting started with TheRottenEngine (TRE)

**V0.32 · Stella Octangula V2** | [Multiple scripts](../README.md#multiple-scripts) · [Frame generation](../README.md#frame-generation) | [Português](PRIMEIROS_PASSOS.pt-BR.md) | [Full guide](../README.md)

New to TRE? Start here. You only need basic Python. You do not have to learn C++ or compile the engine.

## 1. Set up your game folder

1. Install standard 64-bit Python 3.12, 3.13, 3.14 or 3.15. Python 3.11 also works with a version-specific module.
2. Use [Compilations](../Compilations/) from V0.32 on `main` or download your platform artifact from the [V0.32 builds](https://github.com/SrRotiehc/TheRottenEngine/actions/workflows/stella-v2-portable.yml?query=branch%3Amain). The Linux archive includes modules in `raw`.
3. Create a folder named `MyGame`. Copy only the files appropriate for your system:

| System (x64) | Python 3.12–3.15 | Python 3.11 |
| --- | --- | --- |
| Linux | `tre.abi3.so` | `tre.cpython-311-x86_64-linux-gnu.so` |
| Windows | `tre.pyd` and `SDL2.dll` | `tre.cp311-win_amd64.pyd` and `SDL2.dll` |

If your Python is ARM64, use the corresponding files under `arm64`. See the [full installation guide](../README.md#run-a-game).

Create a text file named `main.py` in the same folder (do not call it `tre.py`).

## 2. Open your first window

Paste this into `main.py`:

```python
import tre as be

be.start(800, 450, "My first game")

while be.running():
    be.flip()

be.quit()
```

Open a terminal in that folder and run `python main.py` on Windows or `python3 main.py` on Linux. A blank window should open. Close it normally.

- `import tre as be`: imports the engine.
- `start`: creates a window.
- `while be.running()`: repeats the code while the game window is open.
- `flip()`: presents the image and updates events.
- `quit()`: shuts down the engine.

## 3. Move a 2D object

Replace the contents of `main.py`:

```python
import tre as be

be.start(800, 450, "2D movement")
be.setFPS(60)

player = be.loadHud("circle", pos=(100, 200), size=(40, 40),
                    color=(100, 200, 255))
x = 100.0

while be.running():
    if be.keyDown("Right"):
        x += 200 * be.deltaTime()
    if be.keyDown("Left"):
        x -= 200 * be.deltaTime()

    player.pos(x, 200)
    player.render()
    be.flip()

be.quit()
```

Use the left and right arrow keys. `loadHud` creates the 2D object, `pos` moves it, and `render` draws it. `deltaTime()` returns frame time in seconds, so multiplying by speed keeps movement approximately consistent at different frame rates.

**Try it:** change its color, size or speed. To use an image, replace `"circle"` with `"player.png"` and put the image in your game folder.

## 4. Your first 3D object

Replace the code again:

```python
import tre as be

be.start(800, 450, "My first 3D scene")
be.setFPS(60)

cube = be.loadModel("cube", color=(255, 150, 80))

while be.running():
    cube.rotate(y=60 * be.deltaTime())
    cube.render()
    be.flip()

be.quit()
```

You will see a spinning cube. A 3D model has a position `(x, y, z)`: X is horizontal, Y is height and Z is depth. The initial camera already looks toward the cube. Try replacing `"cube"` with `"sphere"`.

### Optional: upscaling and frame generation

In the cube example, add these lines after `be.start()`, before the loop:

```python
be.setResolution(640, 360)
be.setUpscaling("temporal")
be.setFrameInterpolation(True, mode="flow", multiplier=2)  # optional
```

Upscaling renders below the 800 × 450 window resolution and reconstructs the image. Frame generation adds intermediate frames to smooth motion without another physics update. Either feature can be used independently. To restore the defaults, call `be.setFrameInterpolation(False)`, `be.setUpscaling()` and `be.setResolution()` before drawing.

See [upscaling modes and frame generation](../README.md#upscaling-modes) to choose a setting.

## 5. What to learn next

When both examples work, try creating a tiny game: a moving character, a target and a score.

- [Keyboard, mouse and touch](INPUT.md)
- [Stella Octangula V2 guide and examples](../README.md)
- [Stella Octangula V2 examples](../tools/examples/)
- [Complete function reference](../REFERENCE.md)

## If something does not work

- **`ModuleNotFoundError: No module named 'tre'`**: check that the correct module is beside `main.py` and its name has not changed.
- **Missing library or window fails to open**: check the [requirements](../README.md#run-a-game). On Windows keep SDL2.dll beside the module and install the Visual C++ runtime; on Linux check SDL2 and zlib. Desktop requires OpenGL 3.3 Core.
- **Blank window:** call `object.render()` before `be.flip()` every frame.

You do not need to read the entire API before making your first game. Learn functions as you need them.
