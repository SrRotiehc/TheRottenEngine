# Experimental native TRE WebGL2 build

This isolated build targets Pyodide 314.0.8, CPython 3.14.2, Emscripten 5.0.3,
SDL2 2.32.10 PIC, nanobind 3.1.0. It is an early browser port, not the desktop
release and not API parity. The regular root CMakeLists.txt is unchanged.
Use the exact matching SDK, build `embuilder --pic build sdl2 zlib freetype`,
install pyodide-build 0.39.4 and its 314.0.8 xbuild environment. Build the pinned
Assimp, WebP and TurboJPEG static libraries with

    bash build-deps.sh /absolute/path/to/tre-web-deps
    export TRE_WEB_DEPS=/absolute/path/to/tre-web-deps

Set PYODIDE_XBUILDENV_PATH, then execute `pyodide build --exports pyinit .` here.
See [local exporter and validation evidence](../web-export/README.md) for the matching demo and browser results.

GPU timers, GPU texture-buffer skinning, wireframe, native headless and
multiwindow, microphone, volume rendering, compressed/float raw texture formats
and native OS-thread loading are not implemented in this browser build. Browser
GPU selection cannot override the browser/OS policy. The WebGL2 core raw formats
r8, rg8, rgb8 and rgba8 are supported, and positive setFPS caps are cooperative
RAF scheduling (never faster than browser refresh; no blocking sleeps). Primitives, OBJ, PNG, HUD,
cooperative callbacks and SDL keyboard movement have real browser coverage.

The default native asset build reuses production Assimp scene import, WebP
decoding, TurboJPEG encoding/decoding and native WAV/MP3/FLAC/Vorbis decoders.
GLTF/GLB, JPEG/WebP and WAV playback have real Chromium tests; FBX/STL/PLY/
COLLADA/3DS are compiled, not individually browser-tested. Video/FFmpeg and
native audio capture remain unavailable. The optional TRE_WEB_NATIVE_ASSETS=OFF
configuration is a reduced smoke-test build, not the default export.
