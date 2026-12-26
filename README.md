<img align="right" src="TRE_logo.png" width="170" alt="TheRottenEngine logo">

### TheRottenEngine (TRE)

**V0.25 · Black Rainbows**

A 2D and 3D engine for Python by SrRotiehc. Write game logic in Python and use a native C++17 module for graphics, input, animation, physics and audio. TRE runs on Windows x64 and Linux x86_64 using OpenGL 3.3 and SDL2.

[Get the modules](V0.25%20%28Black%20Rainbows%29/Compilations/) · [V0.25 guide](V0.25%20%28Black%20Rainbows%29/README.md) · [Function reference](API.md) · [Changes since V0.20](V0.25%20%28Black%20Rainbows%29/CHANGES.md) · [Compile](#compile)

## Install

Use standard 64-bit CPython with the GIL and an OpenGL 3.3 core driver. Download the files for your system from [Compilations](V0.25%20%28Black%20Rainbows%29/Compilations/) and put them beside your game script. Keep their filenames.

| CPython | Windows x64 | Linux x86_64 |
| --- | --- | --- |
| 3.11 | [tre.cp311-win_amd64.pyd](V0.25%20%28Black%20Rainbows%29/Compilations/tre.cp311-win_amd64.pyd) and [SDL2.dll](V0.25%20%28Black%20Rainbows%29/Compilations/SDL2.dll) | [tre.cpython-311-x86_64-linux-gnu.so](V0.25%20%28Black%20Rainbows%29/Compilations/tre.cpython-311-x86_64-linux-gnu.so) |
| 3.12, 3.13, 3.14, 3.15 | [tre.pyd](V0.25%20%28Black%20Rainbows%29/Compilations/tre.pyd) and [SDL2.dll](V0.25%20%28Black%20Rainbows%29/Compilations/SDL2.dll) | [tre.abi3.so](V0.25%20%28Black%20Rainbows%29/Compilations/tre.abi3.so) |

- **Windows** requires the Microsoft Visual C++ x64 runtime. Keep `SDL2.dll` in the same folder as the selected `.pyd`.
- **Linux** requires SDL2 2.0.16 or newer and zlib. The `.so` modules include the model, image, font and sound decoders.
- **Video** requires `ffmpeg` and `ffprobe` on PATH. Silent image sequences and ordinary sound effects run without them. The engine requires no additional Python packages.

Compare your downloads with [SHA256SUMS](V0.25%20%28Black%20Rainbows%29/Compilations/SHA256SUMS) using `Get-FileHash tre.pyd` in PowerShell or `sha256sum tre.abi3.so` on Linux. Substitute the filename you downloaded. Keep the [third-party notices](V0.25%20%28Black%20Rainbows%29/Compilations/THIRD_PARTY_NOTICES.txt) and the [SDL2 license](V0.25%20%28Black%20Rainbows%29/Compilations/SDL2-LICENSE.txt) when distributing the corresponding files.

## Your first scene

Save this script beside the module and run it with Python. The cube rotates at 60 degrees per second. Press Escape to exit or F11 to switch fullscreen modes.

```python
import tre

tre.start(960, 540)
cube = tre.loadModel("cube", rotation=(20, 0, 0))

while tre.running() and not tre.keyPressed("escape"):
    cube.rotate(y=60 * tre.deltaTime())
    cube.render()
    tre.flip()

tre.quit()
```

### Moving from V0.20

Replace the old extension in your game directory with the matching V0.25 files. Both `import tre` and `import tre as be` still work. All 149 public V0.20 functions and methods remain available. The [function reference](API.md) covers 241 entries including 92 additions. Use the [V0.20 guide](V0.20%20%28%E5%AE%87%E5%AE%99%E3%82%B9%E3%83%86%E3%83%BC%E3%82%B7%E3%83%A7%E3%83%B3%E3%81%AE%E3%83%AC%E3%83%99%E3%83%AB7%29/README.md) and [V0.20 API](https://github.com/SrRotiehc/TheRottenEngine/blob/f0b62d413386c1f38ff7a58c909452587d2c6f12/API.md) for older projects.

### Moving from BlueEngine V0.15

Replace `import BlueEngine as be` with the following line to keep the `be.*` calls in your game.

```python
import tre as be
```

Use the new binary. Renaming an old extension leaves its Python entry point unchanged. Run `python3 -c 'import tre as be; print(be.__file__); be.ver()'` to check the module and its version.

Lighting is enabled by default. To keep the older flat look, call `be.setLighting(False)` after `be.start()`. For a single model, use `be.loadModel("cube", lit=False, castShadow=False, receiveShadow=False)`. If you read pixels with OpenGL, call `be.renderScene()` before the readback. See the [migration notes](V0.20%20%28%E5%AE%87%E5%AE%99%E3%82%B9%E3%83%86%E3%83%BC%E3%82%B7%E3%83%A7%E3%83%B3%E3%81%AE%E3%83%AC%E3%83%99%E3%83%AB7%29/CHANGES.md) for changes to fullscreen shortcuts, image loading and render order.

## Examples

Browse the demos for [V0.25](Demos/V0.25/) or [V0.20](Demos/V0.20/). Each script loads its matching module from the version’s `Compilations/` directory. From the repository root, run `python3 Demos/V0.25/animation_demo.py` on Linux or `py -3.12 Demos/V0.25/animation_demo.py` on Windows.

| Example | Controls |
| --- | --- |
| [Animation and model editing](Demos/V0.25/animation_demo.py) | 1, 2 and 3 switch clips. Space pauses, E extends the antenna and R resets it. |
| [Camera effects](Demos/V0.25/camera_effects_demo.py) | Use 1–3 to shift focus, hold Z to zoom, B for blur, F to cycle presets, G to reload [print_screen.glsl](Demos/V0.25/print_screen.glsl), H to include the HUD and R to reset. |
| [Independent copies and attachments](Demos/V0.25/copies_demo.py) | A and D select a block, W and S move it and Space flips the marker. |
| [Lighting and shadows](Demos/V0.25/lighting_demo.py) | L toggles lighting and R reloads [lighting.txt](V0.25%20%28Black%20Rainbows%29/lighting.txt). |
| [Lighting on one model](Demos/V0.25/model_lighting_demo.py) | L, C and R switch lighting, casting and reception on the right robot. |
| [Physics](Demos/V0.25/physics_demo.py) | A and D move, Space jumps and R resets the ball. |
| [Positional audio](Demos/V0.25/spatial_audio_demo.py) | W and S change distance, A and D turn the camera, Space pauses or resumes, and R resets the view. Keep [spatial_demo.wav](Demos/V0.25/spatial_demo.wav) alongside the example. |
| [Rendering](Demos/V0.25/rendering_demo.py) | 1, 2 and 3 toggle GPU skinning, instancing and HUD batching. S prints frame statistics. |

## API guide

| Topic | Guide |
| --- | --- |
| 2D | [HUD instances](V0.25%20%28Black%20Rainbows%29/README.md#hud-instances) · [2D physics](V0.25%20%28Black%20Rainbows%29/README.md#2d-physics) |
| Media | [Video and animated images](V0.25%20%28Black%20Rainbows%29/README.md#video-and-animated-images) · [Editable text](V0.25%20%28Black%20Rainbows%29/README.md#editable-text) |
| Placement | [Points along a direction](V0.25%20%28Black%20Rainbows%29/README.md#get-a-world-point-from-a-direction) · [Model attachments](V0.25%20%28Black%20Rainbows%29/README.md#attach-a-model-to-an-angle) · [Independent copies](V0.25%20%28Black%20Rainbows%29/README.md#independent-model-copies) |
| Assets | [3D files and textures](V0.25%20%28Black%20Rainbows%29/README.md#load-models-and-textures) · [Built-in shapes](V0.25%20%28Black%20Rainbows%29/README.md#built-in-shapes) · [HUD and pivots](V0.25%20%28Black%20Rainbows%29/README.md#hud-shapes) · [Pixel art](V0.25%20%28Black%20Rainbows%29/README.md#pixel-art-and-image-filtering) |
| Motion | [Animations and mesh editing](V0.25%20%28Black%20Rainbows%29/README.md#model-animation-and-editing) · [Physics](V0.25%20%28Black%20Rainbows%29/README.md#3d-physics) |
| Graphics | [Camera effects and filters](V0.25%20%28Black%20Rainbows%29/README.md#camera-effects) · [Lights, normals and shadows](V0.25%20%28Black%20Rainbows%29/README.md#raster-lighting-and-shadows) · [Rendering performance](V0.25%20%28Black%20Rainbows%29/README.md#skinning-instancing-and-hud-batching) |
| Display | [Multiple windows](V0.25%20%28Black%20Rainbows%29/README.md#multiple-windows) · [Windows and monitors](V0.25%20%28Black%20Rainbows%29/README.md#window-controls) · [Internal resolution](V0.25%20%28Black%20Rainbows%29/README.md#internal-resolution) |
| Audio | [Loading and controlling sounds](V0.25%20%28Black%20Rainbows%29/README.md#play-sounds) · [Spatial audio](V0.25%20%28Black%20Rainbows%29/README.md#spatial-audio) |

### Game loop and input

- Call `start()` once, create reusable assets, draw 3D models followed by the HUD and call `flip()` once per frame. For multiple views, call `useWindow(id)` before each view and `flip()` once after drawing all views. The engine clears the background with `windowColor((r,g,b))`, presents the frame, reads events and advances automatic simulation. `stop()` ends the loop and `quit()` releases resources.
- Use [model groups](V0.25%20%28Black%20Rainbows%29/README.md#persistent-model-groups) to move clones together, give instances individual colliders and remove only members touching a target.
- `deltaTime()` returns seconds, initially 1/60 and capped at 0.1. `setFPS()` uses vsync, `setFPS(0)` removes the limit and a positive value sets a cap. Use `setGPU()` to list adapters. On Linux, call `setGPU("discrete")` before startup to prefer a dedicated GPU with automatic fallback, or `setGPU(index)` for an explicit request. On Windows with multiple GPUs, select the Python executable in Settings → System → Display → Graphics and restart the game. Read `gpuName()` after startup.
- `keyDown("w")` checks whether a key is held. `keyPressed("space")` detects a new press. Use `mouseBTDown("left")` and `mouseBTPressed("left")` for buttons. Other names include `middle`, `right`, `x1` and `x2`.
- `mousePos()` reads relative movement, `mousePosXY()` reads absolute HUD coordinates and `mouseScroll()` reads horizontal and vertical wheel motion. The cursor starts free. Use `setMouseGrab(True)` to keep it visible inside the window, `setMouseLock(True)` to lock to its center, `setMouseCap(True)` for mouse look or `setMouseCap(False)` to release it. Use `setMouseLock(False, restore=True)` to unlock to the previous position or `restore=False` to unlock at the center, on platforms that support cursor warping.

### Camera and objects

- Use `camera.zoom(1.5)` to magnify the view and `camera.focus(8, range=3, blur=6)` to focus eight world units ahead. Select a preset with `camera.filter("sepia", 0.6)` or supply [your own filter](V0.25%20%28Black%20Rainbows%29/README.md#write-a-custom-filter).
- Use `setRenderDepth(20000)` to extend the camera's far clipping plane beyond the default 5000 world units. Call before drawing. Longer ranges automatically use logarithmic depth to separate nearby layers in the distance.
- The camera starts at `(0, 0, 5)` with a 60-degree field of view. Use `camera.pos()`, `camera.yaw()`, `camera.pitch()` and `camera.fov()` as getters or pass a value to set them. `camera.rotate(yaw, pitch)` adds a relative turn. Positive pitch looks down and vertical movement stops at 89 degrees in either direction.
- Absolute angles use degrees from 0 to 360, with 360 wrapping to zero. Relative rotation accepts signed values. A model supports `pos()`, `move()`, `rotation()`, `rotate()`, `scale()`, `transparent()` and `color()`. Positive model scales multiply, negative values divide by their magnitude and zero uses the original size.
- Spheres and HUD circles with dynamic physics roll on surfaces with friction. See [rolling on a ramp](V0.25%20%28Black%20Rainbows%29/README.md#rolling-on-a-ramp) for 3D and 2D examples. Use `rotationLocked(False)` to let a box tip and `angularVelocity()` to read its spin in degrees per second.
- A model’s `move()` follows its rotated axes. Use `player.move(z=-4, perSecond=True)` once per frame for four units per second along local −Z. Use `local=False` for the previous world axes. The position returned by `player.pos()` is always in world space.
- For crisp pixel art, pass `smooth=False` to `loadHud()` or `loadModel()`. Call `sprite.smooth(True)` to switch back. Use `tre.setSmoothing(False)` for the whole game, including scaled internal resolutions.
- HUD positions use pixels from the top left. Use `hud.size()`, `hud.imageSize()`, `hud.opacity()` and `hud.render()`. A model or HUD can release its resources early with `unload()`. The 3D controls `setShade((r,g,b))` and `setWireframe(True)` leave the HUD unchanged.

## Compile

### TheRottenEngine V0.25

Follow the [build guide](V0.25%20%28Black%20Rainbows%29/README.md#build) for the compiler, dependencies and Python headers. Run the commands from the repository root. Each builder uses CPython 3.11 and 3.12 and writes the modules to `Compilations/` inside the version directory.

**Windows x64** with PowerShell 7 and Visual Studio 2022

```powershell
cd "V0.25 (Black Rainbows)"
py -3.12 -m pip install nanobind==3.1.0
./Build.ps1
py -3.12 -ISB smoke.py --events
```

**Linux x86_64**

```bash
cd "V0.25 (Black Rainbows)"
python3.12 -m pip install nanobind==3.1.0
bash Build.sh
python3.12 -ISB smoke.py --events
```

Both scripts validate the Python interpreters and nanobind, test the compiled modules and refresh `SHA256SUMS` for all binaries present in the version directory.

The [V0.25 workflow](.github/workflows/v025.yml) checks the packaged modules and builds from source on Windows and Linux. It exercises CPython 3.11 through 3.15. See the [benchmark](V0.25%20%28Black%20Rainbows%29/README.md#benchmark) and [API checks](V0.25%20%28Black%20Rainbows%29/README.md#api-checks-and-diagnostics) for details.

### TheRottenEngine V0.20

The [V0.20 build guide](V0.20%20%28%E5%AE%87%E5%AE%99%E3%82%B9%E3%83%86%E3%83%BC%E3%82%B7%E3%83%A7%E3%83%B3%E3%81%AE%E3%83%AC%E3%83%99%E3%83%AB7%29/README.md#build) and [Linux modules](V0.20%20%28%E5%AE%87%E5%AE%99%E3%82%B9%E3%83%86%E3%83%BC%E3%82%B7%E3%83%A7%E3%83%B3%E3%81%AE%E3%83%AC%E3%83%99%E3%83%AB7%29/Compilations/) remain available. The root `Build.sh` is for V0.05 and V0.10.

### BlueEngine V0.15 and earlier

Older versions keep their original `import BlueEngine as be` and require NumPy and Pillow. See the [V0.15 API and build instructions](https://github.com/SrRotiehc/TheRottenEngine/blob/510a1e64dfcabb1a61292469db0396508fac6671/README.md).

| Standard CPython with the GIL | File in [V0.15 / Compilations](V0.15%20%28Erl%20King%29/Compilations/) |
| --- | --- |
| 3.11 | `BlueEngine.cpython-311-x86_64-linux-gnu.so` |
| 3.12, 3.13, 3.14 and 3.15 | `BlueEngine.abi3.so` |

The V0.15 binaries were tested on all five versions. Free-threaded builds are outside this target.

#### Use a prebuilt module

Use an x86_64 Linux system with glibc 2.32 or newer, SDL2 and an OpenGL 3.3-capable driver. Copy the matching file beside your Python script and keep its original name. You can also keep both files in that directory. Move any old version-specific BlueEngine modules for 3.12–3.15 out of the import path because CPython prefers a version-specific extension over `abi3`.

In the project's Python environment, install NumPy and Pillow and check the path Python loaded.

```bash
python -m pip install numpy pillow
python -c 'import BlueEngine as be; print(be.__file__); be.ver()'
```

The loader in `main.py` is embedded in both modules. Only the build needs nanobind.

#### Build both files from source

Use the `Build.sh` inside the selected version directory. Use a C++17 compiler, CMake 3.26 or newer, pkg-config, SDL2 and OpenGL development files, and both CPython 3.11 and 3.12 with their headers. Package names and interpreter availability vary by distribution.

- Debian/Ubuntu — `sudo apt install build-essential cmake pkg-config libsdl2-dev libgl-dev python3.11-dev python3.12-dev`
- Fedora — `sudo dnf install gcc-c++ cmake pkgconf-pkg-config SDL2-devel mesa-libGL-devel python3.11-devel python3.12-devel`
- Arch — `sudo pacman -S base-devel cmake pkgconf sdl2-compat mesa` and install both Python versions separately.
- openSUSE — `sudo zypper install gcc-c++ cmake pkg-config SDL2-devel Mesa-libGL-devel python311-devel python312-devel`

Run these commands from the repository root in environments with pip available.

```bash
python3.11 -m pip install numpy pillow
python3.12 -m pip install numpy pillow nanobind==3.1.0
cd "V0.15 (Erl King)"
bash Build.sh
```

To use two virtual environments, run `bash Build.sh /path/to/py311/bin/python /path/to/py312/bin/python` from that same folder with the dependencies installed in those environments.

The script builds the CPython 3.11 module and uses CPython 3.12 as the minimum stable ABI target. It writes both files to `Compilations/`, removes stale 3.12–3.15 modules there and checks which file each interpreter imports. CPython 3.13–3.15 are optional for this check. Install NumPy and Pillow in each additional environment you want to test. Rebuild after editing either `BlueEngine.cpp` or `main.py`.

For a rendering check, run `python smoke.py` from the version directory with a graphical display available. It checks the imported file, opens a small window, draws a textured OBJ and a HUD, verifies their pixels and closes the window.

### BlueEngine V0.05 and V0.10

Use a separate extension for each Python version. Install the C++ compiler, SDL2, OpenGL and Python development packages for your distribution. Copy the [archived Build.sh](https://github.com/SrRotiehc/TheRottenEngine/blob/728f8f437dc937a3d3255684d886ffd70c4b16a8/Build.sh) into the old version folder alongside `BlueEngine.cpp` and `main.py`. Run the following commands there for each required interpreter.

```bash
python3.12 -m pip install pybind11 numpy pillow
bash Build.sh python3.12
```

To build several targets, use `bash Build.sh python3.12 python3.14`. Rebuild after editing the embedded `main.py`. The [legacy instructions](https://github.com/SrRotiehc/TheRottenEngine/blob/510a1e64dfcabb1a61292469db0396508fac6671/README.md#blueengine-versions-before-v015) also cover manual compilation.
