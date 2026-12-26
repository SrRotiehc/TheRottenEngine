# Experimental native TRE WebGL2 build

This isolated build targets Pyodide 314.0.8, CPython 3.14.2, Emscripten 5.0.3,
SDL2 2.32.10 PIC, nanobind 3.1.0. It is an early browser port, not the desktop
release and not API parity. The regular root CMakeLists.txt is unchanged.
Use the exact matching SDK, build `embuilder --pic build sdl2 zlib freetype`,
install pyodide-build 0.39.4 and its 314.0.8 xbuild environment, set
PYODIDE_XBUILDENV_PATH, then execute `pyodide build --exports pyinit .` here.
See [local exporter and validation evidence](../web-export/README.md) for the matching demo and browser results.

GPU timers, GPU texture-buffer skinning, wireframe, custom texture formats,
native headless and multiwindow, microphone, volume rendering and native FPS
caps are not implemented in this browser build. Primitives, OBJ, PNG, HUD,
cooperative callbacks and SDL keyboard movement have real browser coverage.
