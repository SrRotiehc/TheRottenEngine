# TheRottenEngine V0.32 · Stella Octangula V2 · API by topic

**[Complete V0.32 reference · 614 public calls](V0.32%20%28Stella%20Octangula%20V2%29/REFERENCE.md)** · [Keyboard list](V0.32%20%28Stella%20Octangula%20V2%29/docs/INPUT.md#key-names) · [Guia em português](V0.32%20%28Stella%20Octangula%20V2%29/docs/GUIA.pt-BR.md)

This page covers the 241 shared entries. The [V0.32 API](V0.32%20%28Stella%20Octangula%20V2%29/API.md) covers the other 373, including [scenes](V0.32%20%28Stella%20Octangula%20V2%29/API.md#scene-lifecycle), [ray queries](V0.32%20%28Stella%20Octangula%20V2%29/API.md#physics-and-groups), [controllers](V0.32%20%28Stella%20Octangula%20V2%29/API.md#local-game-saves-and-input-devices) and [profiling](V0.32%20%28Stella%20Octangula%20V2%29/API.md#performance-controls). See the [V0.32 guide](V0.32%20%28Stella%20Octangula%20V2%29/README.md) for full examples. For projects pinned to Black Rainbows, see the [original V0.25 reference](https://github.com/SrRotiehc/TheRottenEngine/blob/df1094a6a0de4f6b862e8a118abb53494d5c8bb9/API.md).

**Stella Octangula V2** · [Multiple scripts](V0.32%20%28Stella%20Octangula%20V2%29/API.md#multiple-scripts) · [Frame Gen and upscaling](V0.32%20%28Stella%20Octangula%20V2%29/API.md#performance-controls) · [Gameplay, 3D interaction and networking](V0.32%20%28Stella%20Octangula%20V2%29/API.md#stella-gameplay) · [Migration from V0.31](README.md#moving-from-v031)

[Project](README.md) · [V0.25 guide](V0.25%20%28Black%20Rainbows%29/README.md) · [Alphabetical index](#alphabetical-index) · [Compatibility helpers](#compatibility-helpers)

Use `import tre` or `import tre as be`. With the alias, replace `tre.` with `be.` in the calls below. The names `model`, `hud` and `sound` stand for objects returned by `tre.loadModel()`, `tre.loadHud()` and `tre.loadSound()`. The names `font`, `text` and `video` refer to the objects returned by `tre.loadFont()`, `tre.loadText()` and `tre.loadVideo()` or `tre.loadAnimation()`.

References to Hana in the shared tables identify behavior introduced in that version and retained in V0.32. The tables below list the shared functions and methods by category, sorted by function name. Where a call has several forms, the first usually reads a value and the others change it. Times are in seconds unless marked otherwise. RGB components range from 0 to 255. Each method counts once across overloads. Text and video inherit two shared methods from `TextureSource`.

## Categories

[Animation](#animation) · [Audio](#audio) · [Camera](#camera) · [Engine and timing](#engine-and-timing) · [Graphics and lighting](#graphics-and-lighting) · [HUD](#hud) · [HUD physics](#hud-physics) · [Input](#input) · [Mesh editing](#mesh-editing) · [Model groups](#model-groups) · [Models](#models) · [Physics](#physics) · [Skeleton and hierarchy](#skeleton-and-hierarchy) · [Text and fonts](#text-and-fonts) · [Texture sources](#texture-sources) · [Video and animated images](#video-and-animated-images) · [Windows and displays](#windows-and-displays)

## First scene

This example rotates a cube at 60 degrees per second. Press Escape or close the window to exit.

```python
import tre

tre.start(960, 540)
model = tre.loadModel("cube", rotation=(20, 0, 0))
while tre.running() and not tre.keyPressed("escape"):
    model.rotate(y=60 * tre.deltaTime())
    model.render()
    tre.flip()
tre.quit()
```

## Animation

Model clips use seconds. A node track animates the model visually. Move the physics body separately for locomotion.

| Call | What it does |
| --- | --- |
| <a name="model-addanimation"></a>`model.addAnimation(name, frames, node="@model")` | Adds a clip or another node track to a custom clip. Supply at least two dictionaries with increasing `time` values starting at zero. Each needs `pos`, `rotation` or `scale`. The default target is the whole model. |
| <a name="model-animationauto"></a>`model.animationAuto()`<br>`model.animationAuto(on)` | Reads or sets whether `tre.flip()` advances this model’s clip automatically. Enabled by default. |
| <a name="model-animationlength"></a>`model.animationLength(name="")` | Returns the named clip’s duration in seconds. With no name, returns the active clip’s duration or zero if none is selected. |
| <a name="model-animations"></a>`model.animations()` | Returns the names of the imported and custom clips available on this model. |
| <a name="model-animationspeed"></a>`model.animationSpeed()`<br>`model.animationSpeed(speed)` | Reads or sets the positive playback multiplier. Use `0.5` for half speed. |
| <a name="model-animationtime"></a>`model.animationTime()`<br>`model.animationTime(seconds)` | Reads the playhead in seconds or seeks within the current clip. Seeking ends any transition in progress. |
| <a name="model-currentanimation"></a>`model.currentAnimation()` | Returns the selected clip’s name, including while paused, or an empty string when no clip is selected. |
| <a name="model-isanimationplaying"></a>`model.isAnimationPlaying()` | Returns whether the selected clip is playing. Pausing or reaching the end of a non-looping clip makes this false. |
| <a name="model-pauseanimation"></a>`model.pauseAnimation()` | Pauses the active clip and holds its current pose. |
| <a name="model-playanimation"></a>`model.playAnimation(name, loop=True, speed=1.0, fade=0.0, restart=False)` | Starts or switches clips. `fade` blends from the current pose over the given seconds. Set `restart=True` to replay the same clip from the beginning. |
| <a name="model-resumeanimation"></a>`model.resumeAnimation()` | Resumes a paused clip at its saved time. Select a clip first. Use `playAnimation()` to replay a finished clip. |
| <a name="model-stopanimation"></a>`model.stopAnimation()` | Clears the selected clip and restores the rest pose. Manual node offsets remain in effect. |
| <a name="model-updateanimation"></a>`model.updateAnimation(dt)` | Advances this model by `dt` seconds at its playback speed. A manually advanced playing clip skips the next automatic update. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Audio

`tre.loadSound()` returns reusable audio data. `tre.playSound()` returns a `Playback` handle for one copy. Pause, resume, stop and volume controls accept either that handle or a `Sound` to affect all its active copies. Use `setSoundSource` on a single `Playback`. The camera is the listener for [spatial audio](V0.32%20%28Stella%20Octangula%20V2%29/README.md#spatial-audio). Volume ranges from 0 to 1.

| Call | What it does |
| --- | --- |
| <a name="sound-duration"></a>`sound.duration()` | Returns the decoded clip’s length in seconds. |
| <a name="tre-getmastervolume"></a>`tre.getMasterVolume()` | Returns the mixer’s current volume multiplier. The initial value is `1.0`. |
| <a name="tre-issoundpaused"></a>`tre.isSoundPaused(sound)` | Returns whether any matching playback is paused. |
| <a name="tre-issoundplaying"></a>`tre.isSoundPlaying(sound)` | Returns whether any matching playback is running. A muted playback still advances. |
| <a name="tre-loadsound"></a>`tre.loadSound(path)` | Decodes a mono or stereo WAV, AIFF, FLAC, MP3 or Ogg Vorbis file into memory. Audio works without an open window. |
| <a name="tre-pausesound"></a>`tre.pauseSound(sound)` | Pauses matching playbacks and keeps their positions. |
| <a name="model-playsound"></a>`model.playSound(sound, volume=1.0, loop=False, *, minDistance=1.0, maxDistance=50.0)` | Starts a sound on this model and returns a `Playback`. It follows the model at each `flip()` and stops when the model unloads. |
| <a name="tre-playsound"></a>`tre.playSound(sound, volume=1.0, loop=False, *, source=None, minDistance=1.0, maxDistance=50.0)` | Plays ordinary stereo with `source=None`. Supply a model or world XYZ point for camera-relative panning and linear attenuation from full level at `minDistance` to silence at `maxDistance`. The mixer has 64 slots including paused copies. |
| <a name="tre-resumesound"></a>`tre.resumeSound(sound)` | Continues matching paused playbacks from their saved positions. |
| <a name="tre-setmastervolume"></a>`tre.setMasterVolume(volume)` | Sets the output multiplier for all current and future playbacks. |
| <a name="tre-setsoundsource"></a>`tre.setSoundSource(playback, source=None, *, minDistance=1.0, maxDistance=50.0)` | Switches one playing or paused instance to a model, an XYZ point or ordinary stereo (`None`). The cursor and volume stay unchanged. Each call sets the range in world units. Use finite values with `0 <= minDistance < maxDistance`. |
| <a name="tre-setsoundvolume"></a>`tre.setSoundVolume(sound, volume)` | Sets the gain of matching active or paused copies. A later `playSound()` call chooses its own volume. |
| <a name="tre-stopallsounds"></a>`tre.stopAllSounds()` | Stops every playing and paused copy and frees the mixer slots. |
| <a name="tre-stopsound"></a>`tre.stopSound(sound)` | Stops the selected copy or all copies of one sound. The loaded clip can be played again. |
| <a name="sound-unload"></a>`sound.unload()` | Stops every copy of this clip and releases its audio data. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Camera

Use the shared `tre.camera` object. The camera starts at `(0, 0, 5)` looking along negative Z. Angles use degrees. Set [effects](V0.32%20%28Stella%20Octangula%20V2%29/README.md#camera-effects) before the first draw of each window. Settings persist across frames.

| Call | What it does |
| --- | --- |
| <a name="camera-attachto"></a>`tre.camera.attachTo(target, distance=0.0, yaw=0.0, pitch=0.0, rotation="keep")` | Follows a loaded model's local point. Keep preserves independent view controls, copy follows the model with a local orientation correction, face looks toward it. Keep the model alive. Camera-dependent chains are rejected. |
| <a name="camera-blur"></a>`tre.camera.blur()`<br>`tre.camera.blur(value)` | Uniform Gaussian blur radius in render pixels, 0 to 32. Zero disables the uniform blur. |
| <a name="camera-brightness"></a>`tre.camera.brightness()`<br>`tre.camera.brightness(value)` | Adds a color offset from −1 to 1. Default 0. |
| <a name="camera-contrast"></a>`tre.camera.contrast()`<br>`tre.camera.contrast(value)` | Scales contrast about middle gray from 0 to 4. Default 1. |
| <a name="camera-detach"></a>`tre.camera.detach()` | Releases the target, preserving the current world view. |
| <a name="camera-exposure"></a>`tre.camera.exposure()`<br>`tre.camera.exposure(value)` | Adjusts exposure from −8 to 8 stops before brightness and contrast. Default 0. |
| <a name="camera-filter"></a>`tre.camera.filter()`<br>`tre.camera.filter(name, strength=1.0)` | Selects `"none"`, `"grayscale"`, `"sepia"`, `"invert"`, `"warm"`, `"cool"` or `"noir"`. Replaces the previous filter. The getter returns the preset name or custom file path. |
| <a name="camera-filterparams"></a>`tre.camera.filterParams()`<br>`tre.camera.filterParams(x, y=0.0, z=0.0)` | Reads or sets the three finite values supplied as `params` to a custom shader. The initial triple is zero. |
| <a name="camera-filterstrength"></a>`tre.camera.filterStrength()`<br>`tre.camera.filterStrength(value)` | Blends the selected filter with the adjusted image. Use 0 to bypass it or 1 for full strength. Loading a filter sets its strength. |
| <a name="camera-focus"></a>`tre.camera.focus()`<br>`tre.camera.focus(distance, range=2.0, blur=6.0)` | Sets the sharp plane at a distance along the viewing direction. Blur reaches its maximum (0–32 pixels) at `range` world units on either side. Range must be positive. Use `focus(0)` to switch off depth of field. The getter returns all three values. |
| <a name="camera-fov"></a>`tre.camera.fov()`<br>`tre.camera.fov(degrees)` | Reads or sets the vertical field of view. It starts at 60° and must be greater than 0° and less than 180°. |
| <a name="camera-gamma"></a>`tre.camera.gamma()`<br>`tre.camera.gamma(value)` | Sets the gamma correction from 0.1 to 4. Values above 1 lighten midtones. Default 1. |
| <a name="camera-includehud"></a>`tre.camera.includeHud()`<br>`tre.camera.includeHud(on)` | Includes 2D draws in the camera effects when enabled. Default `False` keeps the HUD sharp. Zoom applies only to 3D. |
| <a name="camera-isattached"></a>`tre.camera.isAttached()` | Reports whether the camera is still following a loaded model. |
| <a name="camera-loadfilter"></a>`tre.camera.loadFilter(path, strength=1.0)` | Compiles a local [GLSL filter](README.md#write-a-custom-filter) after `start()`. A failed load preserves the current filter. Strength is 0 to 1. |
| <a name="camera-pitch"></a>`tre.camera.pitch()`<br>`tre.camera.pitch(degrees)` | Reads or sets the vertical viewing angle. Use `20` to look down 20° or `340` to look up 20°. The normal rotation mode stops at 89° in either direction. In free mode, pitch wraps through 360°. |
| <a name="camera-point"></a>`tre.camera.point(distance, yaw=0.0, pitch=0.0)` | Returns a world XYZ tuple at the given distance along the view direction. Offsets are in degrees. Positive yaw looks right and positive pitch looks down. A negative distance goes behind the camera. |
| <a name="camera-pos"></a>`tre.camera.pos()`<br>`tre.camera.pos(x, y, z)`<br>`tre.camera.pos(xyz)` | Returns the camera’s world position as an XYZ tuple or sets it from three coordinates or one triple. |
| <a name="camera-reseteffects"></a>`tre.camera.resetEffects()` | Restores the default zoom, focus, color, blur, filter and HUD settings for the selected camera. Preserves FOV, clipping distance, pose and attachment. |
| <a name="camera-roll"></a>`tre.camera.roll()` | Returns the current roll angle in degrees. |
| <a name="camera-rotate"></a>`tre.camera.rotate(yaw=0.0, pitch=0.0, roll=0.0, free=False)` | Adds signed heading and tilt changes. Positive yaw turns right and positive pitch looks down. Pass free=True for unlimited rotation about the camera’s local up, right and view axes (yaw and pitch follow roll). Combined turns apply yaw, pitch then roll; normal mode clears roll and clamps pitch. With copied or facing attachments, edits adjust the local orientation. |
| <a name="camera-saturation"></a>`tre.camera.saturation()`<br>`tre.camera.saturation(value)` | Adjusts saturation from 0 (grayscale) to 4. Default 1. |
| <a name="camera-vignette"></a>`tre.camera.vignette()`<br>`tre.camera.vignette(value)` | Darkens the corners. Accepts 0 to 1 and defaults to 0. |
| <a name="camera-yaw"></a>`tre.camera.yaw()`<br>`tre.camera.yaw(degrees)` | Reads or sets the horizontal heading. `90` looks right and `270` looks left relative to the initial view. |
| <a name="camera-zoom"></a>`tre.camera.zoom()`<br>`tre.camera.zoom(factor)` | Sets the 3D magnification from 0.01 to 100. The default 1 restores the base `fov()`. Zoom alone needs no extra render pass. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Engine and timing

Start the engine once, keep your loaded objects alive, draw the scene and HUD, then call `tre.flip()` once per frame.

| Call | What it does |
| --- | --- |
| <a name="tre-deltatime"></a>`tre.deltaTime()` | Returns simulation seconds. The initial interval is 1/60. Hana caps raw time at 0.1 before applying timeScale and returns zero while paused. Multiply a speed by this value to get the displacement for a frame. |
| <a name="tre-flip"></a>`tre.flip()` | Presents the selected window and all other views drawn this frame, applies the FPS cap, polls events, and advances automatic 2D and 3D physics, animation and video once. |
| <a name="tre-quit"></a>`tre.quit()` | Closes all windows, stops media and audio, releases graphics resources and detaches physics bodies. In Hana, scene cleanup errors propagate after teardown. Call `start()` to begin another session. |
| <a name="tre-running"></a>`tre.running()` | Returns whether the engine is active. The loop can continue after closing a secondary window. |
| <a name="tre-setfps"></a>`tre.setFPS(fps=None)` | Uses vertical sync when omitted or set to `None`. Pass `0` for uncapped rendering or a positive number for a frame rate limit. |
| <a name="tre-start"></a>`tre.start(width=None, height=None, title="TheRottenEngine", resizable=False, mode="windowed", monitor=0, maximized=False, bordered=True, refresh=0)` | Creates the SDL window and OpenGL context. The default window is 1600 × 800. Loads `lighting.txt` from the working directory if present. See [Windows and displays](#windows-and-displays) for modes. |
| <a name="tre-stop"></a>`tre.stop()` | Makes `running()` return false. Call `quit()` after the loop to release resources. |
| <a name="tre-ver"></a>`tre.ver()` | Prints versions for TRE, Python, the native bindings, SDL and the compiler. With a window open, it also prints OpenGL and renderer details. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Graphics and lighting

Lighting is enabled by default. For individual objects, use [model controls](#models). Render resolution and physical window size can differ.

| Call | What it does |
| --- | --- |
| <a name="tre-gpuname"></a>`tre.gpuName()` | Returns the active OpenGL renderer name after `start()`. Use this to verify which GPU or software renderer is drawing. |
| <a name="tre-loadlighting"></a>`tre.loadLighting(path="lighting.txt")` | Reloads raster lighting and shadow settings from a text file. The default path is `lighting.txt`. Reload between frames because it invalidates the light map. |
| <a name="tre-renderscene"></a>`tre.renderScene()` | Flushes pending 3D and HUD draws without presenting the frame. Call it before reading pixels with OpenGL. |
| <a name="tre-renderstats"></a>`tre.renderStats()` | Returns a dictionary of draw calls, instances, HUD items, shadow updates and pose uploads. `cameraPasses` counts full-screen effect draws. Read it after `flip()` for the completed frame or after `renderScene()` for the frame so far. With `TRE_TRACE_STALLS=1` it also reports timing for the last completed frame, including `frameMs`, `threadMs`, `swapMs`, `limitMs` and `swapInterval`. |
| <a name="tre-resolution"></a>`tre.resolution()` | Returns the current internal render width and height in pixels. |
| <a name="tre-setgpu"></a>`tre.setGPU(index=None, path=None)` | In Hana, `"mesa"` requests software rendering. On Windows provide a trusted absolute DLL path. Before `start()`, use `"discrete"` to prefer a detected discrete GPU on Linux with a system-default retry on startup failure. An integer requests a specific Linux adapter. No argument lists adapters and resets the request before startup. WGL follows Windows graphics preferences. After startup only listing is allowed. Check `tre.gpuName()` for the actual renderer. |
| <a name="tre-setgpuskinning"></a>`tre.setGpuSkinning(on)` | Enables or disables vertex-shader skinning. Enabled by default. Unsupported rigs automatically use CPU deformation. |
| <a name="tre-sethudbatching"></a>`tre.setHudBatching(on)` | Groups compatible consecutive HUD items while preserving their order. Disabled by default. Turning it off submits pending HUD items. |
| <a name="tre-setinstancing"></a>`tre.setInstancing(on)` | Enables or disables merging compatible opaque model draws. Enabled by default. Transparent objects keep their draw order. |
| <a name="tre-setlighting"></a>`tre.setLighting(on)` | Turns lighting on or off for the scene. Per-model preferences are retained. |
| <a name="tre-setrenderdepth"></a>`tre.setRenderDepth(depth=5000.0)` | Sets the selected window camera’s far clipping plane in world units. Pass a finite number greater than 0.1, before drawing or before start(). Call without arguments to restore 5000. Distances above 5000 enable logarithmic camera depth for closely spaced surfaces. Shadow distance, HUD and physics stay unchanged. |
| <a name="tre-setresolution"></a>`tre.setResolution()`<br>`tre.setResolution(width, height)` | Sets a fixed internal render size in windowed and fullscreen modes. Call without arguments to follow the drawable size again. Change it before drawing. In Hana, both forms disable dynamic resolution in the current window. |
| <a name="tre-setshade"></a>`tre.setShade(color)` | Multiplies the color of subsequent 3D draws by an RGB tint. Use `(255, 255, 255)` to restore neutral shading. |
| <a name="tre-setsmoothing"></a>`tre.setSmoothing(on)` | Sets the default filter for existing and new HUD images and model color textures. Also controls the final scaling of the internal resolution. Use `False` for nearest-neighbor sampling or `True` for linear interpolation. |
| <a name="tre-setwireframe"></a>`tre.setWireframe(on)` | Draws 3D triangle edges instead of filled faces when enabled. The HUD keeps its normal appearance. |
| <a name="tre-smoothing"></a>`tre.smoothing()` | Reads the global filtering setting. It starts enabled and resets on `quit()`. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## HUD

HUD coordinates are render pixels measured from the top left. X increases to the right and Y increases downward. Draw HUD items after the 3D scene.

| Call | What it does |
| --- | --- |
| <a name="hud-color"></a>`hud.color()`<br>`hud.color(color)` | Returns or sets the RGB tint of an image or shape. |
| <a name="hud-imagesize"></a>`hud.imageSize()` | Returns the original image dimensions or the shape’s initial dimensions. Use `hud.size()` for the current display size. |
| <a name="tre-loadhud"></a>`tre.loadHud(image, pos=None, size=None, rotation=0.0, opacity=1.0, transparent=True, color=(255, 255, 255), points=None, thickness=None, pivot=None, smooth=None)` | Creates a HUD from an image path, live text or video, or a shape name. Choose `square`, `circle`, `ring`, `capsule`, `line` or `polygon`. A polygon needs three non-collinear points. An omitted size follows live content until explicitly set. Use `smooth=False` for pixel art. |
| <a name="hud-move"></a>`hud.move(x=0.0, y=0.0)` | Adds a signed pixel offset to the current position. |
| <a name="hud-opacity"></a>`hud.opacity()`<br>`hud.opacity(value)` | Reads or sets overall opacity from `0` (invisible) to `1` (fully opaque). |
| <a name="hud-pivot"></a>`hud.pivot()`<br>`hud.pivot(pivot)` | Reads or sets the rotation center as fractions of width and height. The default `(0.5, 0.5)` is the center. |
| <a name="hud-points"></a>`hud.points()`<br>`hud.points(points)` | Reads or replaces the screen coordinates of two line endpoints or three polygon vertices. New points reset the extra rotation. |
| <a name="hud-pos"></a>`hud.pos()`<br>`hud.pos(x, y)`<br>`hud.pos(xy)` | Reads or sets the top-left position of the unrotated item, as a pair or separate coordinates. |
| <a name="hud-render"></a>`hud.render(pos=None, size=None, rotation=None, opacity=None, transparent=None, color=None, points=None, thickness=None, pivot=None)` | Draws the item. Supplied attributes update the item and persist for later draws. Omitted values keep their current settings. |
| <a name="tre-renderhuds"></a>`tre.renderHuds(items)` | Draws a sequence of HUD items in the supplied order, grouping compatible items into batches. |
| <a name="hud-renderinstances"></a>`hud.renderInstances(positions, rotations=None, sizes=None, colors=None, opacities=None, *, scales=None, pivots=None)` | Draws ordered copies of one HUD. Use top-left XY pairs, angles in degrees, RGB triples, opacities from 0 to 1 and normalized pivots. Supply pixel sizes or positive XY scales. Each list must match the position count. Copies share the texture and playback clock and have no independent bodies. |
| <a name="hud-rotate"></a>`hud.rotate(degrees, pivot=None)` | Adds a signed angle in degrees, optionally changing the pivot. Positive turns are counterclockwise. |
| <a name="hud-rotation"></a>`hud.rotation()`<br>`hud.rotation(degrees, pivot=None)` | Reads or sets the absolute angle from 0° to 360°. For a line, this angle is relative to its endpoint direction. |
| <a name="hud-size"></a>`hud.size()`<br>`hud.size(width, height)`<br>`hud.size(wh)` | Reads or sets the displayed width and height in pixels. A line uses length and thickness. |
| <a name="hud-smooth"></a>`hud.smooth()`<br>`hud.smooth(on)` | Reads or sets the image filter. Use `False` for hard pixel edges, `True` for linear filtering or `None` to follow the global setting. Procedural shape edges are independent. |
| <a name="hud-thickness"></a>`hud.thickness()`<br>`hud.thickness(value)` | Reads or sets a line’s width in pixels while keeping its endpoints in place. |
| <a name="hud-transparent"></a>`hud.transparent()`<br>`hud.transparent(on)` | Reads or sets whether the image’s alpha channel is used. Shape outlines remain intact. |
| <a name="hud-unload"></a>`hud.unload()` | Releases the item’s image resources and removes it from use. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## HUD physics

Attach a body to each participating HUD, including floors. Positions use top-left render pixels. Rotation and pivot affect the collision shape. The HUD world runs independently of [3D physics](#physics). Dynamic circles roll on surfaces with friction. A textured sprite can use `collider="circle"`.

| Call | What it does |
| --- | --- |
| <a name="hud-addphysics"></a>`hud.addPhysics(body="dynamic", collider="auto", mass=1.0, gravity=True, friction=0.5, restitution=0.0, sensor=False, size=None, offset=None)` | Adds a `"dynamic"`, `"static"` or `"kinematic"` body. Auto uses a circle for circles and rings and an oriented box otherwise. Override with `"circle"` or `"box"`. Size and center offset are XY pairs in pixels. Sensors detect contacts without pushing. |
| <a name="hud-angularvelocity"></a>`hud.angularVelocity()`<br>`hud.angularVelocity(degrees)` | Reads or sets degrees per second, positive counterclockwise as in `hud.rotate()`. Nonzero speed unlocks rotation. Static bodies reject this setter. |
| <a name="hud-applyimpulse"></a>`hud.applyImpulse(xy)` | Changes a dynamic body’s velocity immediately by the impulse divided by its mass. |
| <a name="hud-collideswith"></a>`hud.collidesWith(other)` | Tests contact with another HUD body, including sensors. Both need physics and collision enabled. |
| <a name="hud-collision"></a>`hud.collision()`<br>`hud.collision(on)` | Reads or toggles contact detection and response for this HUD body. |
| <a name="hud-force"></a>`hud.force()`<br>`hud.force(xy)` | Reads or replaces the continuous XY force on a dynamic body. Set `(0, 0)` to clear it. |
| <a name="tre-getgravity2d"></a>`tre.getGravity2D()` | Returns the HUD world’s acceleration in pixels per second squared. The default is `(0, 980)`. |
| <a name="hud-gravity"></a>`hud.gravity()`<br>`hud.gravity(on)` | Reads or changes whether this body uses the 2D world’s gravity. |
| <a name="hud-hasphysics"></a>`hud.hasPhysics()` | Reports whether the HUD has a body. |
| <a name="hud-isgrounded"></a>`hud.isGrounded()` | Checks for a supporting contact along gravity. With zero gravity, the test uses screen down. |
| <a name="hud-removephysics"></a>`hud.removePhysics()` | Removes the physics body. The HUD keeps its last position and can still be drawn. |
| <a name="hud-rotationlocked"></a>`hud.rotationLocked()`<br>`hud.rotationLocked(on)` | Reads or changes the physics rotation lock. Locking stops spin and preserves the current angle. Dynamic circles start free and dynamic boxes start locked. Static bodies stay locked. |
| <a name="tre-setgravity2d"></a>`tre.setGravity2D(gravity)` | Sets the global XY acceleration for HUD bodies. Positive Y goes down the screen. |
| <a name="tre-setphysicsauto2d"></a>`tre.setPhysicsAuto2D(on)` | Enables or disables the default automatic 2D step on `tre.flip()`. The 3D setting is independent. |
| <a name="tre-stepphysics2d"></a>`tre.stepPhysics2D(dt)` | Advances the 2D world by 0 to 1 second using fixed 1/120-second ticks. The next `tre.flip()` skips its automatic 2D step. |
| <a name="hud-velocity"></a>`hud.velocity()`<br>`hud.velocity(xy)`<br>`hud.velocity(x, y)` | Reads or sets XY speed in pixels per second. Static bodies reject velocity changes. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Input

[All 226 key names](V0.32%20%28Stella%20Octangula%20V2%29/docs/INPUT.md#key-names) · [Mouse](V0.32%20%28Stella%20Octangula%20V2%29/docs/INPUT.md#mouse) · [Controllers](V0.32%20%28Stella%20Octangula%20V2%29/docs/INPUT.md#controllers) · [Touch and sensors](V0.32%20%28Stella%20Octangula%20V2%29/docs/INPUT.md#touch-and-sensors)

Read input inside the main loop. A press is an event for one frame, while a held state can span many frames. Mouse buttons accept `left`, `middle`, `right`, `x1` and `x2`, or the numbers 1 through 5 in that order.

| Call | What it does |
| --- | --- |
| <a name="tre-keydown"></a>`tre.keyDown(key)` | Returns the held state of a physical key. Use `"Return"` for Enter, `"Escape"` for Esc and `"Left Shift"` or `"Right Shift"`. Unknown names raise `ValueError`. |
| <a name="tre-keypressed"></a>`tre.keyPressed(key)` | Returns whether the key was pressed during the latest event poll. Keyboard auto-repeat is ignored. The flag stays readable until the next poll. F11 and Alt + Return also toggle fullscreen. |
| <a name="tre-mousebtdown"></a>`tre.mouseBTDown(button)` | Returns whether the specified mouse button is held. |
| <a name="tre-mousebtpressed"></a>`tre.mouseBTPressed(button)` | Returns whether the specified mouse button was pressed during the latest event poll. |
| <a name="tre-mousecap"></a>`tre.mouseCap()` | Returns whether the mouse is in relative mode. |
| <a name="tre-mousegrab"></a>`tre.mouseGrab()` | Reads the SDL window mouse grab setting. Use `mouseCap()` to check relative mode. |
| <a name="tre-mouselock"></a>`tre.mouseLock()` | Returns whether the selected window owns the center lock. |
| <a name="tre-mousepos"></a>`tre.mousePos()` | Returns accumulated relative mouse movement `(dx, dy)` for this frame. Works with the cursor free while the window receives motion events. |
| <a name="tre-mouseposxy"></a>`tre.mousePosXY()` | Returns absolute cursor coordinates in HUD pixels, accounting for internal resolution and letterboxing. Coordinates can fall outside the image. While center-locked, returns the center of the render image. |
| <a name="tre-mousescroll"></a>`tre.mouseScroll()` | Returns accumulated horizontal and vertical wheel motion as `(dx, dy)` for this frame. |
| <a name="tre-setmousecap"></a>`tre.setMouseCap(on)` | Pass `True` for hidden relative mouse look or `False` for a free, visible cursor. Pass False to clear a center lock too; True retains an active center lock in this window. Unsupported changes to relative mode can raise `RuntimeError`. |
| <a name="tre-setmousegrab"></a>`tre.setMouseGrab(on)` | Leaves relative mode and clears the center lock. Pass `True` to confine the visible pointer to the focused window or `False` to release it. |
| <a name="tre-setmouselock"></a>`tre.setMouseLock(on, restore=None)` | True confines the cursor to the center of the selected window. On release, `restore=True` frees the cursor at its saved position before locking; `restore=False` frees it at the center. With None/omitted the previous grab and relative-mode behavior is preserved. Explicit position requires a focused window and OS support. Windows/X11 support native confinement with SDL 2.0.18+. Wayland and unsupported backends use focused relative capture with a fixed logical center. Combine with setMouseCap(True) for continuous look deltas. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Mesh editing

Coordinates are local to the model. Edits affect only this instance and remain in memory. A collider derived from mesh bounds follows geometry edits.

| Call | What it does |
| --- | --- |
| <a name="model-resetmesh"></a>`model.resetMesh()` | Restores the loaded geometry, indices, normals and UVs for this instance. |
| <a name="model-setmesh"></a>`model.setMesh(vertices, triangles, uv=None)` | Replaces the topology of a single-part, single-material mesh without skin joints. Provide XYZ positions, zero-based triangle indices and optionally one UV pair per vertex. |
| <a name="model-setvertex"></a>`model.setVertex(index, pos)` | Changes one bind-pose position at a zero-based vertex index. The triangle indices and skin weights stay intact. |
| <a name="model-setvertices"></a>`model.setVertices(vertices)` | Replaces all bind-pose positions in one call. Keep the vertex count and order to preserve UVs, indices and skin weights. |
| <a name="model-triangles"></a>`model.triangles()` | Returns a copy of the triangle list. Each triangle holds three zero-based vertex indices. |
| <a name="model-vertices"></a>`model.vertices(posed=False)` | Returns a copy of the bind-pose positions. Use `posed=True` to read the deformed positions, which requires CPU evaluation. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Model groups

Keep the returned `ModelGroup` alive. Use `len(group)`, `group[i]` or iteration to access independent members. Removing members changes subsequent indices. Use `group.remove(i)` to remove a member even if other code holds a reference.

| Call | What it does |
| --- | --- |
| <a name="modelgroup-addphysics"></a>`group.addPhysics(body="static", collider="auto", mass=1, gravity=True, friction=0.5, restitution=0, sensor=False, size=None, offset=None)` | Creates one body per member. Rolls back the new bodies if any member fails. Use `"kinematic", sensor=True` for moving triggers. |
| <a name="modelgroup-collideswith"></a>`group.collidesWith(other)` | Returns whether any member touches another model. Both sides need physics. The reverse call `other.collidesWith(group)` also works. |
| <a name="modelgroup-color"></a>`group.color(rgb)` | Tints every member with the same RGB triple. |
| <a name="modelgroup-hits"></a>`group.hits(other)` | A model argument returns indices in this group, including sensors. In Hana a group argument returns matching models in the other group. Both sides need physics. |
| <a name="modelgroup-move"></a>`group.move(x=0, y=0, z=0, *, local=True, perSecond=False)` | Moves each member once. Set `local=False` for world axes and `perSecond=True` for a speed multiplied by the frame delta. |
| <a name="modelgroup-remove"></a>`group.remove(index)`<br>`group.remove(model)` | An index unloads one member and returns None. Negative indices count from the end. The Hana model overload returns whether the member was found and removed. |
| <a name="modelgroup-removephysics"></a>`group.removePhysics()` | Detaches every body and clears the contact target. A movement rule keeps running. |
| <a name="modelgroup-render"></a>`group.render()` | Submits all remaining models in order. Compatible members share draws. Calling it twice does not advance the rule. |
| <a name="modelgroup-rotate"></a>`group.rotate(x=0, y=0, z=0)` | Adds the same rotation in degrees to each member around its own origin. |
| <a name="modelgroup-rule"></a>`group.rule(*, move=(0,0,0), removeOn=None, local=False)` | Replaces the rule. Each `flip()` moves the group in units per second, then unloads only members overlapping `removeOn` before automatic physics. Keep the external target alive and give both sides bodies. `rule()` clears movement and both removal targets. In Hana, set movement before calling `removeOnCollision(otherGroup)`. |
| <a name="modelgroup-unload"></a>`group.unload()` | Unloads every member, releases bodies and clears the rule. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Models

Create a model once with `tre.loadModel()` and draw it each frame. The loader accepts OBJ, glTF, GLB, FBX, DAE, 3DS, PLY and STL. Built-in names include `cube`, `sphere`, `plane`, `circle`, `triangle`, `cylinder`, `cone`, `pyramid`, `capsule` and `torus`.

| Call | What it does |
| --- | --- |
| <a name="model-attachmentrotation"></a>`model.attachmentRotation(rotation)` | Switches a live attachment to `"copy"` (follow target), `"face"` (aim +Z at target) or `"keep"` (fixed world orientation). The first two apply the local correction after orienting the model. |
| <a name="model-attachto"></a>`model.attachTo(target, distance=0.0, yaw=0.0, pitch=0.0, rotation="copy")` | Follows `target.point(distance, yaw, pitch)` on `tre.camera` or a model. Yaw and pitch place the model. The default copies the target orientation and applies the model’s local rotation. Use `"face"` to face the target or `"keep"` for position only. Keep the target alive. Attached bodies must be static or kinematic. |
| <a name="model-axes"></a>`model.axes()` | Returns three unit vectors for local X, Y and Z in world coordinates. Rotation changes them. Position and scale leave them unchanged. |
| <a name="model-castshadow"></a>`model.castShadow(on)` | Includes or excludes this model from the light map. This also affects its contribution to indirect light. An unlit model can still cast a shadow. |
| <a name="model-clone"></a>`model.clone(pos=None, *, rotation=None, scale=None, color=None)`<br>`model.clone(*, count, step=(0,0,0), pos=None, rotation=None, scale=None, color=None, local=False)` | Without `count`, returns one independent model. With `count`, returns a `ModelGroup` starting at `pos` or the current pose. Each copy adds one step from the previous position. Mesh edits and animation clocks are independent. Add physics separately. |
| <a name="model-color"></a>`model.color()`<br>`model.color(color)` | Reads or sets the RGB tint multiplied into this model’s material colors. |
| <a name="model-detach"></a>`model.detach()` | Stops following the target and keeps the current world position and rotation. |
| <a name="model-instances"></a>`model.instances(positions, rotations=None, scales=None, colors=None, *, collision=False)` | Creates a persistent `ModelGroup` without drawing. Use `collision=True` for static colliders, or `group.addPhysics()` to choose a body type. |
| <a name="model-isattached"></a>`model.isAttached()` | Reports whether the link is still active. Unloading or releasing the target ends the link. |
| <a name="model-lighting"></a>`model.lighting(on)` | Enables or disables lighting on this model. With lighting off, the model keeps its texture and tint. Its shadow casting is controlled separately. |
| <a name="tre-loadmodel"></a>`tre.loadModel(obj="", texture="", pos=(0.0, 0.0, 0.0), scale=1.0, rotation=(0.0, 0.0, 0.0), transparent=None, color=(255, 255, 255), normalMap="", lit=True, castShadow=None, receiveShadow=True, smooth=None, *, radius=.5, segments=48, rings=24, latitude=(-90,90), longitude=(-180,180), smoothNormals=True, inside=False)` | Loads a mesh or built-in shape. Hana accepts the keyword-only geometry settings on `"sphere"`. Empty `obj` creates a plane. `texture` accepts an image path, text or video. With `transparent=None`, live sources enable transparency and other sources default to opaque. Use `normalMap` for surface detail and `smooth=False` for pixel art. |
| <a name="model-move"></a>`model.move(x=0.0, y=0.0, z=0.0, *, local=True, perSecond=False)` | Moves on the rotated model axes. Pass `local=False` for world axes. The keyword-only option `perSecond=True` multiplies the inputs by `tre.deltaTime()` once. The default uses distance per call. Direct moves can skip thin obstacles. |
| <a name="model-point"></a>`model.point(distance, yaw=0.0, pitch=0.0)` | Returns a world XYZ tuple along local −Z, including the model’s rotation and optional angular offsets. Distance ignores scale. Leaves the model in place. |
| <a name="model-pos"></a>`model.pos()`<br>`model.pos(x, y, z)`<br>`model.pos(xyz)` | Returns the world position or sets an absolute position with three numbers or one XYZ triple. |
| <a name="model-receiveshadow"></a>`model.receiveShadow(on)` | Toggles direct shadows falling on this model. It can still receive other lighting and cast shadows. |
| <a name="model-render"></a>`model.render()` | Draws the current pose with the transform and material settings in effect at the time of the call. |
| <a name="model-renderinstances"></a>`model.renderInstances(positions, rotations=None, scales=None, colors=None, *, collision=False)` | Draws absolute XYZ copies. Optional lists must match the positions. By default returns `None` and creates no bodies. With `collision=True` it also returns a new `ModelGroup` with static colliders. Keep this result and call `group.render()` on later frames. |
| <a name="model-repeat"></a>`model.repeat(count, step=None, *, local=True, start=None)` | Returns a list of `count` independent copies, excluding the original. The first starts at `start` (world XYZ) or one step from the source. The default step is the scaled mesh width along local X. Use `local=False` for a world-space step. |
| <a name="model-rotate"></a>`model.rotate(x=0.0, y=0.0, z=0.0)` | Adds signed angles in degrees to the local correction for `"copy"` and `"face"` attachments, or to the world angles otherwise. |
| <a name="model-rotation"></a>`model.rotation()`<br>`model.rotation(x, y, z)`<br>`model.rotation(xyz)` | Reads world XYZ angles. Sets the local correction on `"copy"` and `"face"` attachments or the world rotation otherwise. Specify degrees from 0 to 360. |
| <a name="model-scale"></a>`model.scale()`<br>`model.scale(x, y, z)`<br>`model.scale(value)` | Reads or sets scale uniformly or per axis. A value of `2` doubles the original size, `-2` halves it and `0` uses the original dimension. |
| <a name="model-smooth"></a>`model.smooth()`<br>`model.smooth(on)` | Reads or sets filtering for this model’s color textures. Use `False` for nearest sampling, `True` for linear filtering or `None` to follow the global setting. Normal maps keep their filter. |
| <a name="model-transparent"></a>`model.transparent()`<br>`model.transparent(on)` | Reads or sets whether rendering uses texture alpha and material opacity. Disabled by default for 3D models. |
| <a name="model-unload"></a>`model.unload()` | Stops animation, detaches the physics body and releases graphics references. In Hana it also removes the model from its group. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Physics

Attach a body to each participating model, including floors and walls. Keep a reference to every body’s model. TRE simulates linear and angular motion in fixed 1/120-second steps. A dynamic sphere rolls on surfaces with friction. For other meshes, select `collider="sphere"` for a ball or unlock the box collider for tipping.

| Call | What it does |
| --- | --- |
| <a name="model-addphysics"></a>`model.addPhysics(body="dynamic", collider="auto", mass=1.0, gravity=True, friction=0.5, restitution=0.0, sensor=False, size=None, offset=None)` | Attaches a `dynamic`, `static` or `kinematic` body. Choose `box`, `sphere`, `auto` or, in Hana, `capsule`. Use `sensor=True` to detect overlap without blocking. Remove an existing body before replacing it. |
| <a name="model-angularvelocity"></a>`model.angularVelocity()`<br>`model.angularVelocity(xyz)`<br>`model.angularVelocity(x, y, z)` | Reads or sets angular velocity around the world X, Y and Z axes in degrees per second. Nonzero speed unlocks rotation. Static bodies reject this setter. |
| <a name="model-applyimpulse"></a>`model.applyImpulse(xyz)` | Instantly changes a dynamic body’s velocity by the impulse vector divided by its mass. |
| <a name="model-collideswith"></a>`model.collidesWith(other)` | Returns whether the two bodies are touching or overlapping now, including sensors. This query reports contact. Solid bodies and the solver handle blocking. |
| <a name="model-collision"></a>`model.collision()`<br>`model.collision(on)` | Reads or sets collision detection and response on this body. Disabling collision keeps the body moving. |
| <a name="model-force"></a>`model.force()`<br>`model.force(xyz)` | Reads or replaces the persistent force on a dynamic body. Set it to `(0, 0, 0)` to stop applying force. |
| <a name="tre-getgravity"></a>`tre.getGravity()` | Returns the world acceleration as an XYZ tuple. The default is `(0, -9.81, 0)`. |
| <a name="model-gravity"></a>`model.gravity()`<br>`model.gravity(on)` | Reads or sets whether gravity affects this dynamic body. Turning it off preserves existing velocity. |
| <a name="model-hasphysics"></a>`model.hasPhysics()` | Returns whether this model currently has a physics body. |
| <a name="model-isgrounded"></a>`model.isGrounded()` | Returns whether a non-sensor surface supports the body against the direction of gravity. |
| <a name="model-removephysics"></a>`model.removePhysics()` | Detaches the body and leaves the model in its current pose. |
| <a name="model-rotationlocked"></a>`model.rotationLocked()`<br>`model.rotationLocked(on)` | Reads or changes the physics rotation lock. Locking stops spin and preserves the current angle. Dynamic spheres start free and dynamic boxes start locked. Static bodies stay locked. |
| <a name="tre-setgravity"></a>`tre.setGravity(gravity)` | Sets the global acceleration vector in world units per second squared. Y points up. |
| <a name="tre-setphysicsauto"></a>`tre.setPhysicsAuto(on)` | Controls automatic physics updates during `tre.flip()`. Enabled by default. Disable it for manual stepping. |
| <a name="tre-stepphysics"></a>`tre.stepPhysics(dt)` | Adds 0 to 1 second to the simulation accumulator. This suppresses the automatic step at the next `flip()`. |
| <a name="model-velocity"></a>`model.velocity()`<br>`model.velocity(xyz)`<br>`model.velocity(x, y, z)` | Reads or sets world velocity in units per second for dynamic or kinematic bodies. Supply an XYZ triple or three numbers. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Skeleton and hierarchy

Every model has a virtual root named `@model`. Node transforms affect the visible pose and shadows. The physics body follows the model’s world transform.

| Call | What it does |
| --- | --- |
| <a name="model-bones"></a>`model.bones()` | Lists the names of joints used to deform the mesh. |
| <a name="model-nodeparent"></a>`model.nodeParent(node)` | Returns a node’s parent name or an empty string for the virtual root. |
| <a name="model-nodeposition"></a>`model.nodePosition(node)` | Returns a node’s current origin in model space after animation, blending and local edits. |
| <a name="model-nodes"></a>`model.nodes()` | Lists all node names, including the virtual root, joints, rigid parts and groups. |
| <a name="model-resethierarchy"></a>`model.resetHierarchy()` | Restores the original parent relationships. Use `resetNode()` separately to clear manual offsets. |
| <a name="model-resetnode"></a>`model.resetNode(node="")` | Clears one node’s manual offset or all offsets when the name is omitted. |
| <a name="model-setnode"></a>`model.setNode(node, pos=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0))` | Replaces a persistent local offset applied after animation blending. Children follow the edited node. |
| <a name="model-setnodeparent"></a>`model.setNodeParent(node, parent)` | Reparents a node while preserving its local transform and tracks. Its model-space position may change. The root cannot move and cycles are rejected. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Text and fonts

Load a font once. Create a text source after `tre.start()` and update it whenever the content changes. The same text can appear in 2D and 3D. See [Texture sources](#texture-sources) for `text.size()` and `text.unload()`.

| Call | What it does |
| --- | --- |
| <a name="text-font"></a>`text.font()`<br>`text.font(font)` | Reads the current font or replaces it and redraws the text for every HUD and model that uses it. |
| <a name="tre-loadfont"></a>`tre.loadFont(path, size=24)` | Loads a scalable font such as TTF or OTF. The requested height must be 1–1024 pixels. Reuse the returned `Font` for multiple labels. |
| <a name="tre-loadtext"></a>`tre.loadText(text, font)` | Creates an editable, transparent `Text` source. Pass it to `tre.loadHud(text)` or `tre.loadModel(texture=text, lit=False)` after startup. |
| <a name="font-size"></a>`font.size()` | Returns the requested font height in pixels. Use `text.size()` to measure the rendered string. |
| <a name="text-text"></a>`text.text()`<br>`text.text(value)` | Reads the current string or updates it, preserving the font. Newlines are supported. Reusing an unchanged string skips rasterization. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Texture sources

Here `source` is a `Text` or `Video` returned by the engine. These methods are inherited by both types.

| Call | What it does |
| --- | --- |
| <a name="source-size"></a>`source.size()` | Returns the source dimensions as `(width, height)` in pixels. Call `text.size()` or `video.size()`. A HUD with explicit dimensions can have a different display size. |
| <a name="source-unload"></a>`source.unload()` | Releases a shared text or video source. For video, also stops playback and releases its decoders. Stop drawing dependent HUDs and models first. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Video and animated images

Pass the same `video` to `tre.loadHud(video)` or `tre.loadModel(texture=video, lit=False)`. `tre.flip()` advances playback once per frame across all views. See [Texture sources](#texture-sources) for `video.size()` and `video.unload()`. Install `ffmpeg` and `ffprobe` on PATH for file playback and external soundtracks.

| Call | What it does |
| --- | --- |
| <a name="video-duration"></a>`video.duration()` | Returns the length of the clip in seconds. |
| <a name="video-fps"></a>`video.fps()` | Returns the sampling rate in frames per second. GIF and APNG files are sampled at 50 Hz. |
| <a name="video-hasaudio"></a>`video.hasAudio()` | Reports whether a soundtrack is configured, including an external one. |
| <a name="tre-loadanimation"></a>`tre.loadAnimation(path, alpha=True, audio=True, sound="")`<br>`tre.loadAnimation(frames, fps=12.0, sound="", alpha=True)` | Opens an animated file or a list of equal-sized image paths as a `Video`. Sequences accept up to 240 FPS and 256 MiB of decoded frames. Silent image sequences need no FFmpeg. |
| <a name="tre-loadvideo"></a>`tre.loadVideo(path, alpha=True, audio=True, sound="")` | Opens a local video on its first frame. Set `alpha=False` to force opacity or `audio=False` for silence. With audio enabled, `sound` can replace the soundtrack with another file. |
| <a name="video-looping"></a>`video.looping()` | Returns the current loop setting. |
| <a name="video-pause"></a>`video.pause()` | Freezes playback and its audio at the current time. |
| <a name="video-paused"></a>`video.paused()` | Reports whether playback is paused. |
| <a name="video-play"></a>`video.play(loop=False, volume=None)` | Starts from the current seek point. Playing again while active, paused or finished restarts the clip. Set `loop=True` to repeat. Omit volume to keep its current value. |
| <a name="video-playing"></a>`video.playing()` | Reports whether the playback clock is running. |
| <a name="video-resume"></a>`video.resume()` | Continues paused playback at the saved time. |
| <a name="video-seek"></a>`video.seek(seconds)` | Displays the frame at a position from zero through the clip duration. Preserves playback or pause state until the end. Seeking a file may reopen the decoder. |
| <a name="video-stop"></a>`video.stop()` | Stops playback, clears looping and returns to the first frame. |
| <a name="video-time"></a>`video.time()` | Returns the current playback position in seconds. |
| <a name="video-volume"></a>`video.volume()`<br>`video.volume(volume)` | Reads or sets the soundtrack gain from 0 to 1. The master volume also applies. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Windows and displays

Monitor indices start at zero. Windowed preferences survive fullscreen changes. The desktop environment can restrict placement, focus, opacity or exclusive modes. Use `tre.start()` for the first window and `tre.createWindow()` for additional views. Draw each view before calling `tre.flip()` once for all of them.

| Call | What it does |
| --- | --- |
| <a name="tre-closewindow"></a>`tre.closeWindow(window)` | Closes the given window ID. Closing the selected window selects another open one. Closing the last window shuts down the engine. |
| <a name="tre-createwindow"></a>`tre.createWindow(width=960, height=540, title="TheRottenEngine", resizable=False, monitor=0, bordered=True)` | Creates an additional window after `tre.start()` and returns its ID. Leaves the previous window selected. Both windows need compatible OpenGL contexts. |
| <a name="tre-currentwindow"></a>`tre.currentWindow()` | Returns the selected window’s ID. Save it before switching views. |
| <a name="tre-displaymodes"></a>`tre.displayModes(monitor=-1)` | Lists supported `(width, height, refresh_hz)` triples for a monitor. The default `-1` selects the window’s current monitor. |
| <a name="tre-monitorcount"></a>`tre.monitorCount()` | Returns the number of displays reported by SDL. |
| <a name="tre-togglefullscreen"></a>`tre.toggleFullscreen()` | Switches between the saved windowed state and the last fullscreen mode, initially desktop fullscreen. F11 and Alt+Enter do the same. |
| <a name="tre-usewindow"></a>`tre.useWindow(window)` | Selects a window by ID for drawing, input, camera, background, resolution and window controls. A closed ID raises an error. |
| <a name="tre-windowalwaysontop"></a>`tre.windowAlwaysOnTop(on)` | Requests or clears placement above other windows. |
| <a name="tre-windowaspect"></a>`tre.windowAspect(ratio=0.0)` | Locks the windowed width-to-height ratio, for example `16/9`. Call without arguments to unlock it. |
| <a name="tre-windowbordered"></a>`tre.windowBordered()`<br>`tre.windowBordered(on)` | Reads or changes the border preference used in windowed mode. |
| <a name="tre-windowcenter"></a>`tre.windowCenter()` | Centers a windowed game on its current monitor. |
| <a name="tre-windowcolor"></a>`tre.windowColor(color=(0.0, 0.0, 0.0))` | Sets the RGB background used at the next frame clear. Calling it without arguments resets the color to black. |
| <a name="tre-windowfocus"></a>`tre.windowFocus()` | Raises the game window and requests input focus. |
| <a name="tre-windowfocused"></a>`tre.windowFocused()` | Reports whether the selected window has keyboard focus. |
| <a name="tre-windowhide"></a>`tre.windowHide()` | Hides the window while keeping its resources alive. |
| <a name="tre-windowicon"></a>`tre.windowIcon(path)` | Loads an image from the supplied path and uses it as the window icon. |
| <a name="tre-windowlimits"></a>`tre.windowLimits(minimum=(1, 1), maximum=(16384, 16384))` | Sets minimum and maximum windowed sizes as width-height pairs. Calling it with no arguments restores the defaults. |
| <a name="tre-windowmaximize"></a>`tre.windowMaximize()` | Requests a maximized window. Switch to windowed mode first. |
| <a name="tre-windowminimize"></a>`tre.windowMinimize()` | Minimizes the game window. |
| <a name="tre-windowmode"></a>`tre.windowMode()`<br>`tre.windowMode(mode, width=0, height=0, refresh=0)` | Returns the current mode or selects `windowed`, desktop `fullscreen`, `borderless` or `exclusive`. Only exclusive mode accepts a display resolution and refresh rate in Hz. |
| <a name="tre-windowmonitor"></a>`tre.windowMonitor()`<br>`tre.windowMonitor(index)` | Returns the current monitor index or moves the window to a specified display. |
| <a name="tre-windowopacity"></a>`tre.windowOpacity()`<br>`tre.windowOpacity(value)` | Reads or sets the entire window’s opacity, including the HUD, from 0 to 1. |
| <a name="tre-windowopen"></a>`tre.windowOpen(window)` | Returns whether an ID still belongs to an open window. |
| <a name="tre-windowposition"></a>`tre.windowPosition()`<br>`tre.windowPosition(x, y)` | Returns the window’s desktop coordinates. Set the position in windowed mode with separate X and Y values. |
| <a name="tre-windowresizable"></a>`tre.windowResizable()`<br>`tre.windowResizable(on)` | Reads or sets whether users can resize the window manually. Fullscreen switching remains available either way. |
| <a name="tre-windowrestore"></a>`tre.windowRestore()` | Restores a minimized or maximized window. |
| <a name="tre-windows"></a>`tre.windows()` | Returns the open window IDs in creation order, or an empty list after shutdown. |
| <a name="tre-windowshow"></a>`tre.windowShow()` | Shows a hidden window. |
| <a name="tre-windowsize"></a>`tre.windowSize()`<br>`tre.windowSize(width, height)` | Returns the window dimensions. Resizes a window even if manual resizing is disabled, or requests a supported exclusive mode. Use `setResolution()` for the internal image. |
| <a name="tre-windowtitle"></a>`tre.windowTitle()`<br>`tre.windowTitle(title)` | Reads the selected window’s title or sets it with one positional string. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Compatibility helpers

These low-level functions support older wrappers. For new games, prefer the public functions above. Mixing raw event polling with `tre.flip()` can consume events before the regular input update.

| Call | What it does |
| --- | --- |
| <a name="tre-internal-flip"></a>`tre._flip()` | Submits and presents the frame with the configured frame limit. Leaves input polling, frame timing and automatic simulation to the caller. |
| <a name="tre-internal-keyheld"></a>`tre._keyHeld(scancode)` | Checks the current keyboard state by numeric SDL scancode. |
| <a name="tre-internal-mouseheld"></a>`tre._mouseHeld(button)` | Checks a mouse button by its numeric ID from 1 to 5. |
| <a name="tre-internal-mouseposxy"></a>`tre._mousePosXY()` | Returns the same absolute render-space coordinates as `tre.mousePosXY()`. |
| <a name="tre-internal-pollraw"></a>`tre._pollRaw()` | Consumes queued SDL events and returns raw event tuples to the caller. |
| <a name="tre-internal-quit"></a>`tre._quit()` | Tears down the engine through the low-level shutdown path. |
| <a name="tre-internal-scancode"></a>`tre._scancode(name)` | Converts an SDL key name into a numeric scancode. Unknown names return zero. |
| <a name="tre-internal-start"></a>`tre._start(width, height, title, resizable=False)` | Creates the native window and graphics context without initializing the public loop’s first frame timing and input snapshot. |
| <a name="tre-internal-ticks"></a>`tre._ticks()` | Returns a high-resolution timer in milliseconds. Subtract two readings to measure an interval. |
| <a name="tre-internal-versions"></a>`tre._versions()` | Returns the version and renderer data used by `tre.ver()` as a dictionary. |

[Categories](#categories) · [A–Z](#alphabetical-index)

## Alphabetical index

Find a call by its name, ignoring the module or object prefix. Each link jumps to its entry.

| Letter | Functions and methods |
| --- | --- |
| **A** | [`model.addAnimation`](#model-addanimation) · [`group.addPhysics`](#modelgroup-addphysics) · [`hud.addPhysics`](#hud-addphysics) · [`model.addPhysics`](#model-addphysics) · [`hud.angularVelocity`](#hud-angularvelocity) · [`model.angularVelocity`](#model-angularvelocity) · [`model.animationAuto`](#model-animationauto) · [`model.animationLength`](#model-animationlength) · [`model.animations`](#model-animations) · [`model.animationSpeed`](#model-animationspeed) · [`model.animationTime`](#model-animationtime) · [`hud.applyImpulse`](#hud-applyimpulse) · [`model.applyImpulse`](#model-applyimpulse) · [`model.attachmentRotation`](#model-attachmentrotation) · [`camera.attachTo`](#camera-attachto) · [`model.attachTo`](#model-attachto) · [`model.axes`](#model-axes) |
| **B** | [`camera.blur`](#camera-blur) · [`model.bones`](#model-bones) · [`camera.brightness`](#camera-brightness) |
| **C** | [`model.castShadow`](#model-castshadow) · [`model.clone`](#model-clone) · [`closeWindow`](#tre-closewindow) · [`group.collidesWith`](#modelgroup-collideswith) · [`hud.collidesWith`](#hud-collideswith) · [`model.collidesWith`](#model-collideswith) · [`hud.collision`](#hud-collision) · [`model.collision`](#model-collision) · [`group.color`](#modelgroup-color) · [`hud.color`](#hud-color) · [`model.color`](#model-color) · [`camera.contrast`](#camera-contrast) · [`createWindow`](#tre-createwindow) · [`model.currentAnimation`](#model-currentanimation) · [`currentWindow`](#tre-currentwindow) |
| **D** | [`deltaTime`](#tre-deltatime) · [`camera.detach`](#camera-detach) · [`model.detach`](#model-detach) · [`displayModes`](#tre-displaymodes) · [`sound.duration`](#sound-duration) · [`video.duration`](#video-duration) |
| **E** | [`camera.exposure`](#camera-exposure) |
| **F** | [`camera.filter`](#camera-filter) · [`camera.filterParams`](#camera-filterparams) · [`camera.filterStrength`](#camera-filterstrength) · [`flip`](#tre-flip) · [`camera.focus`](#camera-focus) · [`text.font`](#text-font) · [`hud.force`](#hud-force) · [`model.force`](#model-force) · [`camera.fov`](#camera-fov) · [`video.fps`](#video-fps) |
| **G** | [`camera.gamma`](#camera-gamma) · [`getGravity`](#tre-getgravity) · [`getGravity2D`](#tre-getgravity2d) · [`getMasterVolume`](#tre-getmastervolume) · [`gpuName`](#tre-gpuname) · [`hud.gravity`](#hud-gravity) · [`model.gravity`](#model-gravity) |
| **H** | [`video.hasAudio`](#video-hasaudio) · [`hud.hasPhysics`](#hud-hasphysics) · [`model.hasPhysics`](#model-hasphysics) · [`group.hits`](#modelgroup-hits) |
| **I** | [`hud.imageSize`](#hud-imagesize) · [`camera.includeHud`](#camera-includehud) · [`model.instances`](#model-instances) · [`model.isAnimationPlaying`](#model-isanimationplaying) · [`camera.isAttached`](#camera-isattached) · [`model.isAttached`](#model-isattached) · [`hud.isGrounded`](#hud-isgrounded) · [`model.isGrounded`](#model-isgrounded) · [`isSoundPaused`](#tre-issoundpaused) · [`isSoundPlaying`](#tre-issoundplaying) |
| **K** | [`keyDown`](#tre-keydown) · [`keyPressed`](#tre-keypressed) |
| **L** | [`model.lighting`](#model-lighting) · [`loadAnimation`](#tre-loadanimation) · [`camera.loadFilter`](#camera-loadfilter) · [`loadFont`](#tre-loadfont) · [`loadHud`](#tre-loadhud) · [`loadLighting`](#tre-loadlighting) · [`loadModel`](#tre-loadmodel) · [`loadSound`](#tre-loadsound) · [`loadText`](#tre-loadtext) · [`loadVideo`](#tre-loadvideo) · [`video.looping`](#video-looping) |
| **M** | [`monitorCount`](#tre-monitorcount) · [`mouseBTDown`](#tre-mousebtdown) · [`mouseBTPressed`](#tre-mousebtpressed) · [`mouseCap`](#tre-mousecap) · [`mouseGrab`](#tre-mousegrab) · [`mouseLock`](#tre-mouselock) · [`mousePos`](#tre-mousepos) · [`mousePosXY`](#tre-mouseposxy) · [`mouseScroll`](#tre-mousescroll) · [`group.move`](#modelgroup-move) · [`hud.move`](#hud-move) · [`model.move`](#model-move) |
| **N** | [`model.nodeParent`](#model-nodeparent) · [`model.nodePosition`](#model-nodeposition) · [`model.nodes`](#model-nodes) |
| **O** | [`hud.opacity`](#hud-opacity) |
| **P** | [`video.pause`](#video-pause) · [`model.pauseAnimation`](#model-pauseanimation) · [`video.paused`](#video-paused) · [`pauseSound`](#tre-pausesound) · [`camera.pitch`](#camera-pitch) · [`hud.pivot`](#hud-pivot) · [`video.play`](#video-play) · [`model.playAnimation`](#model-playanimation) · [`video.playing`](#video-playing) · [`model.playSound`](#model-playsound) · [`playSound`](#tre-playsound) · [`camera.point`](#camera-point) · [`model.point`](#model-point) · [`hud.points`](#hud-points) · [`camera.pos`](#camera-pos) · [`hud.pos`](#hud-pos) · [`model.pos`](#model-pos) |
| **Q** | [`quit`](#tre-quit) |
| **R** | [`model.receiveShadow`](#model-receiveshadow) · [`group.remove`](#modelgroup-remove) · [`group.removePhysics`](#modelgroup-removephysics) · [`hud.removePhysics`](#hud-removephysics) · [`model.removePhysics`](#model-removephysics) · [`group.render`](#modelgroup-render) · [`hud.render`](#hud-render) · [`model.render`](#model-render) · [`renderHuds`](#tre-renderhuds) · [`hud.renderInstances`](#hud-renderinstances) · [`model.renderInstances`](#model-renderinstances) · [`renderScene`](#tre-renderscene) · [`renderStats`](#tre-renderstats) · [`model.repeat`](#model-repeat) · [`camera.resetEffects`](#camera-reseteffects) · [`model.resetHierarchy`](#model-resethierarchy) · [`model.resetMesh`](#model-resetmesh) · [`model.resetNode`](#model-resetnode) · [`resolution`](#tre-resolution) · [`video.resume`](#video-resume) · [`model.resumeAnimation`](#model-resumeanimation) · [`resumeSound`](#tre-resumesound) · [`camera.roll`](#camera-roll) · [`camera.rotate`](#camera-rotate) · [`group.rotate`](#modelgroup-rotate) · [`hud.rotate`](#hud-rotate) · [`model.rotate`](#model-rotate) · [`hud.rotation`](#hud-rotation) · [`model.rotation`](#model-rotation) · [`hud.rotationLocked`](#hud-rotationlocked) · [`model.rotationLocked`](#model-rotationlocked) · [`group.rule`](#modelgroup-rule) · [`running`](#tre-running) |
| **S** | [`camera.saturation`](#camera-saturation) · [`model.scale`](#model-scale) · [`video.seek`](#video-seek) · [`setFPS`](#tre-setfps) · [`setGPU`](#tre-setgpu) · [`setGpuSkinning`](#tre-setgpuskinning) · [`setGravity`](#tre-setgravity) · [`setGravity2D`](#tre-setgravity2d) · [`setHudBatching`](#tre-sethudbatching) · [`setInstancing`](#tre-setinstancing) · [`setLighting`](#tre-setlighting) · [`setMasterVolume`](#tre-setmastervolume) · [`model.setMesh`](#model-setmesh) · [`setMouseCap`](#tre-setmousecap) · [`setMouseGrab`](#tre-setmousegrab) · [`setMouseLock`](#tre-setmouselock) · [`model.setNode`](#model-setnode) · [`model.setNodeParent`](#model-setnodeparent) · [`setPhysicsAuto`](#tre-setphysicsauto) · [`setPhysicsAuto2D`](#tre-setphysicsauto2d) · [`setRenderDepth`](#tre-setrenderdepth) · [`setResolution`](#tre-setresolution) · [`setShade`](#tre-setshade) · [`setSmoothing`](#tre-setsmoothing) · [`setSoundSource`](#tre-setsoundsource) · [`setSoundVolume`](#tre-setsoundvolume) · [`model.setVertex`](#model-setvertex) · [`model.setVertices`](#model-setvertices) · [`setWireframe`](#tre-setwireframe) · [`font.size`](#font-size) · [`hud.size`](#hud-size) · [`source.size`](#source-size) · [`hud.smooth`](#hud-smooth) · [`model.smooth`](#model-smooth) · [`smoothing`](#tre-smoothing) · [`start`](#tre-start) · [`stepPhysics`](#tre-stepphysics) · [`stepPhysics2D`](#tre-stepphysics2d) · [`stop`](#tre-stop) · [`video.stop`](#video-stop) · [`stopAllSounds`](#tre-stopallsounds) · [`model.stopAnimation`](#model-stopanimation) · [`stopSound`](#tre-stopsound) |
| **T** | [`text.text`](#text-text) · [`hud.thickness`](#hud-thickness) · [`video.time`](#video-time) · [`toggleFullscreen`](#tre-togglefullscreen) · [`hud.transparent`](#hud-transparent) · [`model.transparent`](#model-transparent) · [`model.triangles`](#model-triangles) |
| **U** | [`group.unload`](#modelgroup-unload) · [`hud.unload`](#hud-unload) · [`model.unload`](#model-unload) · [`sound.unload`](#sound-unload) · [`source.unload`](#source-unload) · [`model.updateAnimation`](#model-updateanimation) · [`useWindow`](#tre-usewindow) |
| **V** | [`hud.velocity`](#hud-velocity) · [`model.velocity`](#model-velocity) · [`ver`](#tre-ver) · [`model.vertices`](#model-vertices) · [`camera.vignette`](#camera-vignette) · [`video.volume`](#video-volume) |
| **W** | [`windowAlwaysOnTop`](#tre-windowalwaysontop) · [`windowAspect`](#tre-windowaspect) · [`windowBordered`](#tre-windowbordered) · [`windowCenter`](#tre-windowcenter) · [`windowColor`](#tre-windowcolor) · [`windowFocus`](#tre-windowfocus) · [`windowFocused`](#tre-windowfocused) · [`windowHide`](#tre-windowhide) · [`windowIcon`](#tre-windowicon) · [`windowLimits`](#tre-windowlimits) · [`windowMaximize`](#tre-windowmaximize) · [`windowMinimize`](#tre-windowminimize) · [`windowMode`](#tre-windowmode) · [`windowMonitor`](#tre-windowmonitor) · [`windowOpacity`](#tre-windowopacity) · [`windowOpen`](#tre-windowopen) · [`windowPosition`](#tre-windowposition) · [`windowResizable`](#tre-windowresizable) · [`windowRestore`](#tre-windowrestore) · [`windows`](#tre-windows) · [`windowShow`](#tre-windowshow) · [`windowSize`](#tre-windowsize) · [`windowTitle`](#tre-windowtitle) |
| **Y** | [`camera.yaw`](#camera-yaw) |
| **Z** | [`camera.zoom`](#camera-zoom) |

[Categories](#categories) · [Back to the README](README.md)
