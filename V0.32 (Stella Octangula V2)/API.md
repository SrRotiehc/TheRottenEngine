# TheRottenEngine V0.32 · Stella Octangula V2 API

[Complete reference · 614 public calls](REFERENCE.md) · [Keyboard names and input](docs/INPUT.md) · [Guia em português](docs/GUIA.pt-BR.md) · [Examples and installation](README.md)

TRE preserves the 241 [base entries](../API.md). This page covers the other 373 calls and explains changes to shared behavior. For new projects, begin with [the frame loop](#frame-and-coordinate-guide), [loading](#loading), [physics](#physics-and-groups), [controller input](#local-game-saves-and-input-devices) and [errors](#error-codes).

- Use `model.addPhysics("static", collider="mesh")` to follow triangle surfaces on imported or built-in geometry. Rigid transforms and vertex edits update collisions. For holes, stairs, rays, sensors and constraints see [mesh collisions](README.md#mesh-collisions).
- Use `model.addPhysics("dynamic", "capsule")` for an upright character. The local Y dimension includes both hemispheres.
- `a.hits(b)` returns each touched member of group `b` once. `a.hits(model)` still returns indices in `a`. `group.remove()` accepts a member or index.
- `tre.defaults.smooth(False)`, `tre.defaults.castShadow(False)` and `tre.defaults.transparent(True)` set defaults. Pass `None` to `transparent` to recover automatic live-source alpha. Per-object settings take precedence.
- `tre.lighting.direction(x, y, z)`, `.intensity(value)`, `.ambient(value)`, `.indirect(value)` and `.specular(value)` edit current lighting. `tre.lighting.fromModel(source, target=(0,0,0))` samples the direction from target to source. Call it again when their relative direction changes.
- `tre.lighting.sunColor(rgb)`, `skyColor(rgb)` and `groundColor(rgb)` take an RGB tuple in 0–255. `exposure(0..16)`, `shadows(on)`, `shadowStrength(0..1)` and `shininess(1..512)` update both renderers. [Lighting settings and limitations](docs/REALTIME.md#shared-lighting).
- `tre.renderStats()` adds `cpuMs`, `gpuMs`, `physicsMs`, `visibleModels`, `culledModels`, `staticUploads`, `drawCalls`, `triangles`, `collisionChecks` and `textureMemoryMB`. Read it after `flip()`. GPU timing reports the latest completed asynchronous query and may initially be zero. CPU time includes reconstruction and intermediate swaps, excluding intentional pacing waits. See [frame generation timings](README.md#frame-generation). Texture storage estimates include framebuffers and exclude driver overhead. Static instance counts reflect whole cells.


**New in V0.32** · [Script groups](#multiple-scripts) · [Frame Gen](#tre-setframeinterpolation) · [Gameplay](#stella-gameplay) · [Mouse picking](#tre-pick3d) · [PBR](#tre-setpbr) · [Multiplayer](#tre-startserver)

## Frame and coordinate guide

| When | What to do | Common mistake |
| --- | --- | --- |
| Before startup | Select an optional compatibility policy and GPU. Call `start()` once. | Switching adapters after the context exists. Read `gpuName()` to check the result. |
| After startup | Load reusable assets and create bodies. Keep references to models, including static walls and attachment targets. | Loading a new mesh or creating colliders every frame. |
| Before drawing | Read the last input poll, update state and set the camera and render resolution. | Multiplying a mouse delta or a velocity setter by frame time. |
| Draw | Submit the world first, then the HUD. Select each additional view before submitting its draws. | Calling `flip()` for each view advances the simulation multiple times. |
| End of the frame | Call `flip()` once. It presents the frame, polls input, runs rules, advances automatic simulation and updates scene timers. | Polling raw events separately can consume events before the regular input update. |
| On exit | Use `try/finally` around the running session and call `quit()`. | `stop()` ends the loop. Resources remain until cleanup. Recreate graphics handles after a new start. |

### Units and return values

- `deltaTime()` gives simulation seconds. Raw time starts at 1/60 and is capped at 0.1 before scaling. Use `rawDeltaTime()` for pause-menu animation. Pass degrees per second times `deltaTime()` to `rotate()`. Pass units per second directly to `velocity()`.
- HUD positions are top-left render pixels. Positive Y goes down. World Y goes up and the default camera faces negative Z. `model.move()` uses local axes. `model.pos()` reads or sets a world position on a detached model.
- `camera.worldToScreen(p)` can return None behind the eye. In front it returns `(x, y, depth)`, including off-screen coordinates. Check bounds against `resolution()` before drawing a marker. Depth is the distance along the forward axis. Match the `shake` flag when unprojecting.
- `raycast()` returns None or `(model, distance, point)`. The filter tests candidate layers. Body-to-body collisions also require both contact masks to allow each other. Use `1 << n` for a single layer and combine layers with a bitwise OR.
- A movable entity can have one physics body. `stepPhysics(dt)` takes seconds from 0 through 1 and suppresses the next automatic step. For a fully manual loop, disable automatic stepping explicitly. HUD physics has an independent switch.

### Contact events and ownership

Register contact tracking by polling an event on a body. That initial sample includes current overlaps. Poll each event you use after each simulation step. Each call drains that event type. By contrast, `keyPressed()` stays readable until the next poll. A sensor reports a contact without a physical push. If a peer replaces its body while overlapping, expect an exit for the previous body and an enter for its replacement. A released peer can no longer appear in the exit list.

A group owns its active members. `member.unload()` removes the member immediately and later indices can shift. To remove the indices from `group.hits(target)`, iterate in descending order. To find models from another group, use `group.hits(other_group)`. A paused group remains solid. Calling `rule()` with no arguments clears movement and both removal targets.

## Scene lifecycle

| Call | Behavior |
| --- | --- |
| <a name="tre-setscene"></a>`tre.setScene(factory)` | Start a scene. The factory sets up a round and may return a cleanup callback. |
| <a name="tre-restartscene"></a>`tre.restartScene()` | Cancel scene timers, run cleanup and cancel timers created during cleanup. Reset time before calling the registered factory. Keep common assets outside the factory. |
| <a name="tre-pause"></a>`tre.pause(on=True)` | Pause physics, animation clocks, particles, timers and group rules. Input, drawing and real-time UI remain available. |
| <a name="tre-ispaused"></a>`tre.isPaused()` | Read the pause flag. |
| <a name="tre-timescale"></a>`tre.timeScale(factor)` | Set the simulation multiplier from 0 to 10. Omit the argument to read it. |
| <a name="tre-rawdeltatime"></a>`tre.rawDeltaTime()` | Read the unscaled frame interval in seconds, capped at 0.1. |
| <a name="tre-timer"></a>`tre.timer(seconds, callback, repeat=False)` | Start a timer. Repeating callbacks run at most once per frame and retain their phase. |
| <a name="timer-cancel"></a>`Timer.cancel()` | Cancel a timer. Repeated calls are safe. |
| <a name="tre-gradualadd"></a>`tre.gradualAdd(amount, speed)` | Create once. Read `gain()` for progress from zero to the signed amount, at a positive speed in units per simulation second. Use `value += gain(increment=True)` to consume only the new portion. Pausing freezes it. After completion the total stays fixed and further increments are zero. |
| <a name="tre-lerp"></a>`tre.lerp(start, end, t)` | Interpolate numbers or equal-length vectors. Values outside 0 to 1 extrapolate. |

## GPU selection

The inherited `tre.setGPU(index=None)` also accepts `tre.setGPU("mesa", path=None)`. On Linux this requests the system Mesa software renderer (llvmpipe). On Windows use `path` with a trusted absolute path to a compatible Mesa `opengl32.dll`; TRE resolves OpenGL through the selected SDL library. Both modes require OpenGL 3.3 and verify the renderer on startup. Selecting a renderer is only allowed before `start()`. No argument resets the choice before startup and lists adapters; an active context may only list adapters. Mesa is external, not part of the compiled package. After loading an explicit Windows Mesa DLL, restart Python before switching to another renderer or DLL.

## Loading

| Call | Behavior |
| --- | --- |
| <a name="tre-loadasync"></a>`tre.loadAsync(kind, path, *, size=None, pos=None, texture=None, options=None)` | Queue CPU decoding for `"image"`, `"texture"`, `"model"`, `"font"` or `"sound"`. Use `task.ready()` to avoid waiting, then `task.result()` on the graphics thread to finish loading or raise the decode error. Start the window first. Supply extra loader arguments in the options dictionary. Browser build rejects OS-thread loading; load synchronously between frames. |
| <a name="assettask-ready"></a>`AssetTask.ready()` | Check completion without waiting. Failed tasks are also ready. |
| <a name="assettask-result"></a>`AssetTask.result()` | Wait if needed and finalize loading on the window thread. Images produce a Hud. Repeated calls return the same object. Decoder errors surface here. |
| <a name="tre-cachestats"></a>`tre.cacheStats()` | Read aggregate hits, misses, evictions and estimated cached payload bytes in `textureRAM`, `textureVRAM`, `meshRAM` and `sphereVRAM`. Keys include path, modification time and variant. |
| <a name="tre-clearcache"></a>`tre.clearCache()` | Drop cached resources and counters. Live objects retain references. Clear after editing external dependencies of a mesh. |

## Geometry and materials

| Call | Behavior |
| --- | --- |
| <a name="model-staticinstances"></a>`Model.staticInstances(positions, rotations=None, scales=None, colors=None, cellSize=16)` | Snapshot fixed poses. Supply one rotation, positive scale or RGB triplet per position when using these lists. |
| <a name="staticinstances-render"></a>`StaticInstances.render()` | Submit persistent GPU streams. Camera and shadow passes test each cell independently. |
| <a name="staticinstances-update"></a>`StaticInstances.update(index, pos, rotation=None, scale=None, color=None)` | Replace a pose and invalidate only the old and new cells. Omitted fields keep their values. |
| <a name="model-renderdistance"></a>`Model.renderDistance(distance)` | Cull beyond this distance in world units. Static batches use cell centers. Infinity disables the limit. |
| <a name="model-shadowdistance"></a>`Model.shadowDistance(distance)` | Limit casting independently of visibility. The global shadow volume still applies. |
| <a name="model-shadowquality"></a>`Model.shadowQuality(quality)` | Use 0, 1 or 2 for increasing shadow filter radii, or -1 for the global setting. |
| <a name="model-addlod"></a>`Model.addLOD(distance, model)` | Substitute geometry and material from a static model or path beyond a distance. Configure before making a static batch. The base physics shape stays active. |
| <a name="model-occlusionculling"></a>`Model.occlusionCulling(on=True)` | Query GPU visibility asynchronously. Stationary occluded objects can skip two draws before retesting. Prefer stable opaque objects. |
| <a name="model-alphamode"></a>`Model.alphaMode(mode, threshold=.5)` | Select opaque, cutout, blend or additive. Cutout tests normalized alpha. Draw blended content back to front. |
| <a name="model-region"></a>`Model.region(x, y, width, height)` | Set a normalized texture rectangle from the top left. |
| <a name="model-layer"></a>`Model.layer(name)` | Use world for a 3D model. HUD images support the other layers. |
| <a name="model-billboard"></a>`Model.billboard(mode=True)` | Face the camera by position. Use vertical for an upright sprite, screen for camera-parallel geometry or False to disable. Existing rotation acts as a local offset. |
| <a name="model-lookat"></a>`Model.lookAt(target)` | Turn local +Z once toward a model, camera or world point. In copy or face mode the aim becomes a local rotation relative to the inherited frame. Later parent rotations still apply. |
| <a name="tre-setmaterialsorting"></a>`tre.setMaterialSorting(on)` | Group opaque and cutout runs by shared geometry and material. Blended items act as barriers. Leave off when equal-depth order matters. |
| <a name="tre-rebaseorigin"></a>`tre.rebaseOrigin(offset)` | Subtract a shared offset from models, cameras, 3D particles and static batches. Shift application-owned coordinates separately. |

## Camera and interface

| Call | Behavior |
| --- | --- |
| <a name="camera-move"></a>`Camera.move(x=0, y=0, z=0, perSecond=False)` | Move locally including roll. Negative Z moves forward. Per-second mode uses scaled time. |
| <a name="camera-axes"></a>`Camera.axes()` | Return right, up and forward unit vectors in world space. |
| <a name="camera-forward"></a>`Camera.forward()` | Return local -Z in world space. |
| <a name="camera-right"></a>`Camera.right()` | Return local +X in world space. |
| <a name="camera-up"></a>`Camera.up()` | Return local +Y in world space. |
| <a name="camera-distanceto"></a>`Camera.distanceTo(target)` | Measure Euclidean distance to a model or position. |
| <a name="camera-isvisible"></a>`Camera.isVisible(model)` | Test base mesh bounds against the rendered frustum and distance limit, including camera shake. Ignores occlusion. |
| <a name="camera-worldtoscreen"></a>`Camera.worldToScreen(position, *, shake=True)` | Return pixel x, y and axial depth in world units, or None for points behind the eye. Includes the current shake offset by default. Use shake=False for the controller pose. |
| <a name="camera-screentoworld"></a>`Camera.screenToWorld(position, depth, *, shake=True)` | Unproject an (x,y) pixel using axial depth and the active render resolution. Match the shake flag used by worldToScreen. |
| <a name="camera-shake"></a>`Camera.shake(intensity=1, duration=.5, decay=True)` | Temporarily offset the view in world X and Y without changing the controller pose. |
| <a name="hud-anchor"></a>`Hud.anchor(x, y)` | Add fractions of the active resolution to the pixel position. Center a reticle with (.5,.5) and a negative half-size offset. |
| <a name="hud-layer"></a>`Hud.layer(name)` | Queue background before world, hud above world, or overlay after all effects. Auto preserves immediate submission. Use explicit layers consistently. |
| <a name="hud-region"></a>`Hud.region(x, y, width, height)` | Select normalized UVs. Regions sharing a texture can share a draw. |
| <a name="tre-atlas"></a>`tre.atlas(image, columns, rows, *, padding=0)` | Use a fixed grid. Set padding to the repeated edge width, in pixels per side, to exclude it from each sprite. |
| <a name="atlas-sprite"></a>`Atlas.sprite(index, pos=(0,0), size=None)` | Return an independent HUD sprite referencing a tile numbered from zero in row-major order. |
| <a name="tre-hudgroup"></a>`tre.hudGroup(items)` | Group HUD items without changing local positions. |
| <a name="hudgroup-move"></a>`HudGroup.move(x, y)` | Accumulate a pixel offset. |
| <a name="hudgroup-shake"></a>`HudGroup.shake(intensity=20, duration=.5, decay=True)` | Apply a shared temporary shake in pixels. |
| <a name="hudgroup-render"></a>`HudGroup.render()` | Submit items with the current offset and shake. |

## Physics and groups

| Call | Behavior |
| --- | --- |
| <a name="model-charactercontroller"></a>`Model.characterController(acceleration=40, deceleration=50, slopeLimit=45, stepHeight=.25)` | Configure a dynamic solid capsule. Y is up. Supply slope in degrees. |
| <a name="model-walk"></a>`Model.walk(x, z, speed=4)` | Set desired horizontal movement in world axes. Direction is capped at unit length. Pass zeros to brake. |
| <a name="model-jump"></a>`Model.jump(speed=3)` | Apply upward velocity when grounded. Returns whether the jump started. |
| <a name="model-crouch"></a>`Model.crouch(on=True, factor=.6)` | Resize the capsule with feet fixed. Returns False if blocked by a ceiling. Set the visible animation separately. |
| <a name="model-collisionlayer"></a>`Model.collisionLayer(bits)` | Assign the 32-bit membership field. The initial layer is 1. |
| <a name="model-collisionmask"></a>`Model.collisionMask(bits)` | Select layers for contacts. Both masks must accept the other body. Sensors report overlaps without impulses. |
| <a name="model-oncollisionenter"></a>`Model.onCollisionEnter()` | Drain new contacts. The first poll on each new body includes current contacts. Attached colliders follow their parents before sampling. Poll each step. |
| <a name="model-oncollisionstay"></a>`Model.onCollisionStay()` | Drain contacts retained since the last simulation step. |
| <a name="model-oncollisionexit"></a>`Model.onCollisionExit()` | Drain ended contacts whose models are still alive. If a peer replaces its body between samples, the old contact exits and an overlapping replacement enters. |
| <a name="tre-raycast"></a>`tre.raycast(origin, direction, distance, mask=0xffffffff)` | Return the nearest (model, distance, position) or None. Rays inside a primitive hit at zero. Mesh colliders return the nearest triangle surface in the ray direction. |
| <a name="tre-overlapsphere"></a>`tre.overlapSphere(position, radius, mask=0xffffffff)` | List bodies touching a sphere. The mask selects candidate layers independently of their contact masks. |
| <a name="tre-overlapbox"></a>`tre.overlapBox(position, size, mask=0xffffffff)` | List bodies in an axis-aligned box specified by center and full dimensions. The mask selects candidate layers as in raycast. |
| <a name="tre-overlapcone"></a>`tre.overlapCone(position, direction, angle, distance, mask=0xffffffff)` | List bodies intersecting a finite cone. Supply the half-angle in degrees between 0 and 90 and axial length. |
| <a name="model-group"></a>`Model.group()` | Create a spawnable group sharing mesh and material. Apply physics on the group for subsequent spawns. |
| <a name="modelgroup-reserve"></a>`ModelGroup.reserve(count)` | Preallocate reusable handles for static geometry. Externally held handles are excluded from reuse. |
| <a name="modelgroup-spawn"></a>`ModelGroup.spawn(pos)` | Add an independent copy with group physics, layers and rules. Returns the model. |
| <a name="modelgroup-activecount"></a>`ModelGroup.activeCount()` | Read active count excluding reserved capacity. |
| <a name="modelgroup-clear"></a>`ModelGroup.clear()` | Unload members while keeping template and configuration. |
| <a name="modelgroup-pause"></a>`ModelGroup.pause()` | Suspend rules and integration. Solid members remain obstacles with their velocities and spin preserved for resume. |
| <a name="modelgroup-resume"></a>`ModelGroup.resume()` | Resume the group. |
| <a name="modelgroup-collisionlayer"></a>`ModelGroup.collisionLayer(bits)` | Set layer membership for current and future members. |
| <a name="modelgroup-collisionmask"></a>`ModelGroup.collisionMask(bits)` | Set contact masks for current and future members. |
| <a name="modelgroup-removeoncollision"></a>`ModelGroup.removeOnCollision(other)` | Remove members touching another group. All movement runs before testing, then all removals commit together. Calling rule() clears both group and individual removal targets. |
| <a name="model-remove"></a>`Model.remove()` | Remove a member from its group or unload an independent model. Model.unload() does the same for spawned members, instances and counted clones. |

## Particle systems

| Call | Behavior |
| --- | --- |
| <a name="tre-createparticles"></a>`tre.createParticles(image="square", count=100, mode="2D", size=None, seed=1, layer=None, additive=False)` | Allocate a pool. Use a HUD shape or image for 2D, and a model, supported primitive or image for 3D. Additive applies to 3D. |
| <a name="particles-pos"></a>`Particles.pos(x, y, z=0)` | Set the emission point in pixels or world units. |
| <a name="particles-velocity"></a>`Particles.velocity(x, y, z=0)` | Set common velocity in units per second. |
| <a name="particles-gravity"></a>`Particles.gravity(x, y, z=0)` | Set acceleration in units per second squared. |
| <a name="particles-spread"></a>`Particles.spread(x, y, z=0)` | Randomize initial velocity by up to these amounts per axis. |
| <a name="particles-angularvelocity"></a>`Particles.angularVelocity(degrees, pivot=(.5,.5))` | Rotate the field around a normalized screen pivot in degrees per second. |
| <a name="particles-spin"></a>`Particles.spin(degrees)` | Spin individual sprites in degrees per second. |
| <a name="particles-wrap"></a>`Particles.wrap(on=True)` | Distribute a 2D field across the screen and wrap particles at its edges. |
| <a name="particles-lifetime"></a>`Particles.lifetime(seconds)` | Set lifetime. Without a rate, active particles respawn automatically. |
| <a name="particles-emission"></a>`Particles.emission(rate)` | Start rate-based emission in particles per second. Use zero for bursts only. |
| <a name="particles-emit"></a>`Particles.emit(count)` | Emit a burst, recycling oldest slots at capacity. |
| <a name="particles-coloroverlife"></a>`Particles.colorOverLife(start, end)` | Interpolate RGB triples from 0 to 255 over the lifetime. |
| <a name="particles-sizeoverlife"></a>`Particles.sizeOverLife(endScale)` | Interpolate from original size to a nonnegative scale. |
| <a name="particles-opacityoverlife"></a>`Particles.opacityOverLife(start, end)` | Interpolate opacity between values from 0 to 1. |
| <a name="particles-pause"></a>`Particles.pause(on=True)` | Freeze this emitter independently. |
| <a name="particles-render"></a>`Particles.render()` | Advance once per rendered frame and submit instanced sprites. An emitter that is never rendered does not advance. |

## Appearance and 3D text

| Call | Behavior |
| --- | --- |
| <a name="hud-texture"></a>`Hud.texture(source)` | Replace the HUD texture with a path, loaded texture or live texture source without replacing the HUD object. |
| <a name="model-haslight"></a>`Model.hasLight()` | Return whether this model's attached light is active. |
| <a name="model-light"></a>`Model.light(color=None, intensity=None, radius=None, offset=None, angle=None)` | Create/update a point light (180°) or spotlight (half-angle below 180°) linked to the model; local offset in world units. Call light(True/False) to turn it on/off. Raster and ray views both track the source transform each frame. |
| <a name="model-material"></a>`Model.material(*, texture=None, normalMap=None, color=None, opacity=None, lit=None, castShadow=None, receiveShadow=None, smooth=None, transparent=None, specular=None, shininess=None, emission=None)` | Change supplied material properties together, without reloading geometry; omitted arguments keep current values. Use texture(None) and normalMap(None) to restore original maps. |
| <a name="model-normalmap"></a>`Model.normalMap(source)` | Override the model's normal texture, or pass None to restore imported/original materials. |
| <a name="model-reflectivity"></a>`Model.reflectivity(value)` | Read the mirror weight with no argument. Set 0–1 for this model or -1 to inherit the global RT default. An explicit list in `createRayScene` takes priority. |
| <a name="model-opacity"></a>`Model.opacity(value)` | Set opacity to 0–1; omit the value to read it. Alpha settings determine blending. |
| <a name="model-removelight"></a>`Model.removeLight()` | Remove the attached light. |
| <a name="model-reshapesphere"></a>`Model.reshapeSphere(radius=None, segments=None, rings=None, latitude=None, longitude=None, smoothNormals=None, inside=None)` | Replace sphere geometry while preserving transform and body. An automatic collider follows the new geometry, using a sphere for full coverage and a box for partial coverage. Explicit collider choices stay fixed. |
| <a name="model-texture"></a>`Model.texture(source)` | Override diffuse texture with a path, cached handle or live source. None restores the original material. |
| <a name="spriteanimation-fps"></a>`SpriteAnimation.fps(value)` | Set the animation speed in frames per second, or omit value to read it. |
| <a name="spriteanimation-frame"></a>`SpriteAnimation.frame(index)` | Select a tile from the animation's sequence; omit index to read the current tile index. |
| <a name="spriteanimation-pause"></a>`SpriteAnimation.pause()` | Pause animation. |
| <a name="spriteanimation-play"></a>`SpriteAnimation.play(loop=None)` | Restart animation and optionally change looping. |
| <a name="spriteanimation-playing"></a>`SpriteAnimation.playing()` | Return whether animation is running. |
| <a name="spriteanimation-resume"></a>`SpriteAnimation.resume()` | Resume the current sequence. |
| <a name="spriteanimation-stop"></a>`SpriteAnimation.stop()` | Stop and reset to the first tile. |
| <a name="spriteanimation-update"></a>`SpriteAnimation.update(dt)` | Manually advance by seconds instead of automatically advancing on the next flip. |
| <a name="spritesheet-animation"></a>`SpriteSheet.animation(frames=None, fps=12, loop=True, autoplay=True)` | Create an independent live texture source using tile indices; omitted frames use the entire grid. |
| <a name="spritesheet-play"></a>`SpriteSheet.play(target, frames=None, fps=12, loop=True)` | Create an animation and apply it to an existing model or HUD; returns the animation handle. |
| <a name="spritesheet-sprite"></a>`SpriteSheet.sprite(index, pos=(0,0), size=None)` | Create a HUD for one tile, with nearest sampling. |
| <a name="tre-loadsphere"></a>`tre.loadSphere(texture='', pos=(0,0,0), radius=.5, segments=48, rings=24, *, latitude=(-90,90), longitude=(-180,180), smoothNormals=True, inside=False, scale=1, rotation=(0,0,0), color=(255,255,255), transparent=None, lit=True)` | Create configurable full or partial sphere geometry. Angles are degrees; inside reverses winding. |
| <a name="tre-loadtexture"></a>`tre.loadTexture(path)` | Load or reuse a GPU texture handle. A loaded handle can be shared across models and HUDs. |
| <a name="tre-spritesheet"></a>`tre.spriteSheet(image, columns, rows, margin=0, spacing=0)` | Create a sheet of uniform tiles from an image or loaded texture, with pixel margins and spacing. |
| <a name="tre-loadtext3d"></a>`tre.loadText3D(text, font, pos=(0,0,0), scale=1.0, rotation=(0,0,0), color=(255,255,255), *, depth=.1, lit=True, castShadow=None, receiveShadow=True)` | Create an ordinary model with extruded font-outline geometry, real sides, glyph holes and a centered origin. One font em is one unscaled world unit. |

Local lights are limited to the nearest active set supported by the renderer and act on lit models. They do not create a dedicated shadow map per light; emission is a material property, not a new light source.

## Error codes

Native TRE failures keep the usual exception class and original message. The engine adds `exception.tre_code` and a Python traceback note. Explicit TRE validations in the Python convenience layer also use these codes; ordinary Python exceptions and callbacks are not changed.

| Code | Category |
| --- | --- |
| TRE-E001 | Invalid argument type or overload |
| TRE-E002 | Invalid value |
| TRE-E003 | Runtime, resource or state failure |
| TRE-E004 | Index error |
| TRE-E005 | Overflow |
| TRE-E006 | Missing key |
| TRE-E007 | Buffer failure |
| TRE-E008 | Import failure reported through TRE |
| TRE-E009 | Attribute error |
| TRE-E010 | Memory allocation failure (best effort) |
| TRE-E011 | OS failure |
| TRE-E012 | Return value conversion failure |
| TRE-E013 | Internal/system error |

Do not rely on the code for finer-grained causes; retain the exception message. Annotation is best effort for severe failures.

## Local game saves and input devices

| Call | Behavior |
| --- | --- |
| <a name="tre-savegame"></a>`tre.saveGame(path, data)` | Save JSON-serializable data to .json or exact UTF-8 text to .txt. Writes a sibling temporary file and atomically replaces the target. Rejects duplicate names after JSON key conversion at any nesting level before replacing the old save. Does not create missing parent directories. |
| <a name="tre-loadgame"></a>`tre.loadGame(path)` | Read JSON data or exact UTF-8 text from a .txt file. Duplicate JSON names, invalid JSON, nonfinite values, unsupported extensions and missing files produce TRE error codes. |
| <a name="tre-controllers"></a>`tre.controllers()` | List connected SDL game controllers as (instance ID, name) pairs. IDs remain valid until disconnect; initialize after start(). |
| <a name="tre-controlleraxis"></a>`tre.controllerAxis(id, axis)` | Read normalized named SDL controller axis. Sticks range -1 to 1 and triggers 0 to 1. Use leftx, lefty, rightx, righty, lefttrigger or righttrigger. |
| <a name="tre-controllerdown"></a>`tre.controllerDown(id, button)` | Read a held SDL game controller button, such as a, b, x, y, start, leftshoulder or dpup. |
| <a name="tre-controllerpressed"></a>`tre.controllerPressed(id, button)` | Return the press edge collected during the latest flip, cleared on the next input poll. |
| <a name="tre-controllerrumble"></a>`tre.controllerRumble(id, low, high, duration_ms)` | Request vibration at low/high intensity from 0 to 1 for milliseconds; returns bool for device support/success. |
| <a name="tre-touchpoints"></a>`tre.touchPoints()` | Return active touch points for the selected window as (touch ID, finger ID, normalized x, normalized y, pressure). Convert to render pixels using the actual viewport if required. |

See the [complete binding guide](docs/INPUT.md) for all keyboard names, mouse buttons, controller inputs and touch gestures. The controller subsystem is initialized lazily, so keyboard-only games can skip discovery. SDL touch coordinates are window-normalized, not letterbox-aware. Controller bindings are SDL names rather than device-specific button labels. Native touch/rumble device hardware and Android remain separately validated targets.

## Math, diagnostics, physics and devices

| Call | Behavior |
| --- | --- |
| <a name="tre-createrandom"></a>`tre.createRandom(seed=0)` | Create an independent deterministic SplitMix64 game RNG; does not alter Python's random state. Not cryptographic. |
| <a name="randomstream-random"></a>`RandomStream.random()` | Uniform float in [0,1). |
| <a name="randomstream-randint"></a>`RandomStream.randint(minimum, maximum)` | Unbiased inclusive integer range. |
| <a name="randomstream-uniform"></a>`RandomStream.uniform(minimum, maximum)` | Uniform real value between finite bounds. |
| <a name="randomstream-choice"></a>`RandomStream.choice(items)` | Choose an element from a non-empty sequence. |
| <a name="randomstream-shuffle"></a>`RandomStream.shuffle(items)` | Return a shuffled new list, leaving input unchanged. |
| <a name="randomstream-state"></a>`RandomStream.state()` | Return versioned JSON-safe TRE-RNG1 token. |
| <a name="randomstream-restore"></a>`RandomStream.restore(state)` | Restore a TRE-RNG1 state token. |
| <a name="tre-vectordot"></a>`tre.vectorDot(a, b)` | Dot product for equal-sized finite vectors. |
| <a name="tre-vectorcross"></a>`tre.vectorCross(a, b)` | 3D vector cross product. |
| <a name="tre-vectorlength"></a>`tre.vectorLength(value)` | Euclidean vector magnitude. |
| <a name="tre-vectornormalize"></a>`tre.vectorNormalize(value)` | Normalize a non-zero finite vector. |
| <a name="tre-vectordistance"></a>`tre.vectorDistance(a, b)` | Euclidean distance of equal-sized vectors. |
| <a name="tre-clamp"></a>`tre.clamp(value, minimum, maximum)` | Restrict a number to the inclusive bounds. |
| <a name="tre-smoothstep"></a>`tre.smoothstep(edge0, edge1, value)` | Cubic Hermite interpolation clamped to 0–1. |
| <a name="tre-remap"></a>`tre.remap(value, inputMin, inputMax, outputMin, outputMax)` | Linearly map between ranges; allows extrapolation. |
| <a name="tre-noise2d"></a>`tre.noise2D(x, y, seed=0)` | Deterministic smooth 2D value noise using a separate seed. |
| <a name="tre-bugreport"></a>`tre.bugReport(path=None, *, description='', error=None, includeErrorText=False)` | Return a local JSON-compatible diagnostic snapshot; optional .json save. Raw exception text is opt-in; no automatic external submission, host name or environment collection. |
| <a name="model-replacemesh"></a>`Model.replaceMesh(source, keepMaterial=True)` | Share a loaded static source's GPU mesh in the receiver. Preserve transform, body and explicit collider settings. Update automatic bounds and shape. keepMaterial=False adopts source material ranges. Incompatible animated/skinned meshes and multi-material retention reject. |
| <a name="tre-raycast2d"></a>`tre.raycast2D(origin, direction, distance, mask=0xffffffff)` | Find nearest HUD collider using exact circle/oriented-box intersection. Return (Hud,distance,point) or None, normalized direction and pixel coordinates; sensors included, layer query mask. |
| <a name="hud-collisionlayer"></a>`Hud.collisionLayer(bits)` | Set the 32-bit membership bits for HUD physics (default 1). |
| <a name="hud-collisionmask"></a>`Hud.collisionMask(bits)` | Set the 32-bit accepted layers for physical HUD contacts. |
| <a name="tre-setwind"></a>`tre.setWind(velocity)` | Set independent 3D wind velocity (XYZ world units/s). |
| <a name="tre-getwind"></a>`tre.getWind()` | Read 3D wind vector. |
| <a name="tre-setwind2d"></a>`tre.setWind2D(velocity)` | Set independent 2D wind velocity (XY pixels/s). |
| <a name="tre-getwind2d"></a>`tre.getWind2D()` | Read 2D wind vector. |
| <a name="model-airdrag"></a>`Model.airDrag(coefficient=None)` | Set/read linear wind-relative drag (0–1e6 s^-1). Positive drag requires a dynamic body. Default 0. |
| <a name="hud-airdrag"></a>`Hud.airDrag(coefficient=None)` | Set/read linear wind-relative drag on dynamic HUD body; default 0. |
| <a name="particles-airdrag"></a>`Particles.airDrag(coefficient=None)` | Set/read optional drag for particles in their own 2D/3D wind field. Default 0. |
| <a name="tre-touchgestures"></a>`tre.touchGestures()` | Two-finger gesture rows (touchID, centerX, centerY, dx, dy, pinchScale, rotationDegrees) for the same pair across consecutive frames. Window-normalized pan, clockwise rotation, physical aspect-aware pinch. |
| <a name="tre-devicesensors"></a>`tre.deviceSensors()` | Enumerate available device accelerometer/gyroscope sensors as (id,type,name); does not enable sampling. |
| <a name="tre-setsensor"></a>`tre.setSensor(id, enabled)` | Explicitly enable/disable a standalone device sensor. |
| <a name="tre-sensordata"></a>`tre.sensorData(id)` | Read an enabled device sensor XYZ: accelerometer m/s² including gravity, gyroscope rad/s. |
| <a name="tre-controllersensors"></a>`tre.controllerSensors(id)` | List supported controller sensor types: accelerometer and/or gyroscope. |
| <a name="tre-setcontrollersensor"></a>`tre.setControllerSensor(id, type, enabled)` | Explicitly enable/disable a supported controller sensor. |
| <a name="tre-controllersensordata"></a>`tre.controllerSensorData(id, type)` | Read enabled controller sensor XYZ; unsupported/stale devices raise a diagnostic. |

Wind is a linear drag simulation, not a fluid solver. Wind alone does nothing when drag is zero. 2D and 3D wind are independent and reset on quit. Device sensors are never enabled automatically. Game report files remain local until the caller chooses to share.

## Offscreen rendering, images, geometry and offline export

| Call | Behavior |
| --- | --- |
| <a name="tre-createrendertarget"></a>`tre.createRenderTarget(width, height)` | Create an independent persistent offscreen render view and completed reusable TextureSource. Requires an active TRE graphics context. |
| <a name="rendertexture-capture"></a>`RenderTexture.capture(draw, background=(0,0,0), transparent=False)` | Synchronously render a callback into the target with its own persistent camera/effects. Switches be.camera to the target during the callback; restores main view afterwards. Does not flip or advance simulation. Sampling the same target uses previous completed image; nested capture/window operations are rejected. Transparent=True returns straight-alpha HUD-only output; 3D and camera effects are rejected in this mode. |
| <a name="rendertexture-resize"></a>`RenderTexture.resize(width, height)` | Reallocate target outside capture; clears completed texture. Inherited size/unload work as on other texture sources. |
| <a name="tre-raytraceimage"></a>`tre.raytraceImage(models, width, height, *, samples=1, bounces=1, reflectivities=None, lightDirection=None, ambient=None, background=(0,0,0), shadows=None, backend="cpu")` | Inherit [scene lights](docs/REALTIME.md#shared-lighting) by default. Trace untextured models at their current pose with opacity, shadow transmission and reflections. Returns (width, height, top-down RGBA bytes). CPU supports 1/4/9/16 samples and 0–3 bounces. Desktop backends `gpu` (OpenGL), `vulkan`, `rtx` and `auto` use one sample and 0–2 bounces. See [limits and backend selection](docs/REALTIME.md). |
| <a name="tre-createimage"></a>`tre.createImage(width, height, rgba)` | Create a reusable TextureSource from exact top-down RGBA bytes. Requires an active graphics context. |
| <a name="tre-setupscaling"></a>`tre.setUpscaling(mode='bilinear', sharpness=0.25, *, history=0.625, cut=False)` | Choose bilinear (default), nearest, fast, adaptive or temporal per window. Temporal reprojects the last reconstructed frame only when enlarging. Sharpness and history are in [0,1]. Use cut=True on scene changes. |
| <a name="tre-upscaletexture"></a>`tre.upscaleTexture(source, width, height, mode='adaptive', sharpness=0.25, *, previous=None, history=0.625)` | Enlarge a full RGBA8 texture on the GPU. Temporal accepts the previous real texture at the same input size. Omitting it uses adaptive spatial reconstruction. No hidden texture history. |
| <a name="tre-interpolateframes"></a>`tre.interpolateFrames(previous, current, t=0.5, motion=[0.0, 0.0], cut=False, mode='blend')` | Interpolate RGBA8 frames. Flow estimates local bidirectional motion. Pyramid searches three scales for larger displacements. Cascade also ranks bidirectional trajectories per tile, including diagonals. The optional displacement in source pixels (right/down positive) seeds flow or directly offsets blend and guarded. A cut selects the current frame. |
| <a name="tre-captureframe"></a>`tre.captureFrame()` | Capture current TRE view before flip, including queued layers/effects. Returns (internal width, height, top-down RGBA bytes) with composited opaque alpha; not OS screen or previous frame. |
| <a name="tre-saveimage"></a>`tre.saveImage(path, width, height, rgba, *, quality=90)` | Atomically write top-down RGBA bytes to PNG or JPEG. PNG retains alpha; JPEG discards it and uses quality 1–100. No graphics context required. |
| <a name="tre-screenshot"></a>`tre.screenshot(path, *, quality=90)` | Capture the current TRE frame and write PNG/JPEG. Call before flip after drawing. |
| <a name="model-extracttriangles"></a>`Model.extractTriangles(triangles)` | Create an independent static Model from zero-based triangle indices in requested order, preserving UVs/normals/material ranges. Source unchanged; new body/attachment not inherited; rigged/animated meshes rejected. |
| <a name="model-exportobj"></a>`Model.exportOBJ(path, overwrite=False)` | Export local static mesh geometry, UVs and normals as OBJ. No world transform, materials/textures, or animation; protects existing path unless overwrite authorized. |
| <a name="tre-exportmedia"></a>`tre.exportMedia(source, destination, *, start=0, end=None, pitch=1, volume=1, size=None, crop=None, overwrite=False, timeout=120)` | Offline edit/export explicit local audio/video files with optional FFmpeg/FFprobe. Trim seconds, pitch .5–2 (approximately preserve tempo), volume 0–4, video crop (left,top,width,height) and output size. No live recording; format/codec availability depends on installed encoder; atomic output, bounded timeout and no overwrite by default. |

| <a name="hud-mask"></a>`Hud.mask(source, mode="alpha", invert=False)` | Set a HUD-local alpha or luminance mask from an image path or TextureSource (including a live render target); None clears. Mask coordinates cover the full HUD independently of the main crop; invert reverses coverage. |
| <a name="model-sliceplane"></a>`Model.slicePlane(point, normal, epsilon=1e-6)` | Clip a static local-space mesh against a plane and return independent (positive, negative) models, using None for an empty side. Preserves UVs, interpolated normals and material ranges. Coplanar faces go positive; open cuts, no cap or CSG. |
| <a name="tre-cropimage"></a>`tre.cropImage(width, height, rgba, x, y, cropWidth, cropHeight)` | Return (width,height,bytes) for an in-bounds top-down RGBA rectangle, retaining alpha; no graphics context required. |
| <a name="tre-savewave"></a>`tre.saveWave(path, pcm, *, sampleRate=44100, channels=1, sampleWidth=2)` | Atomically write explicitly supplied PCM WAV bytes. Complete mono/stereo frames, 8-bit unsigned or 16/24/32-bit signed little-endian. No audio generation or device capture. |
| <a name="tre-recordvideo"></a>`tre.recordVideo(destination, fps=30, *, maxSeconds=30, maxFrames=1800, maxBytes=512*1024*1024, overwrite=False, timeout=120)` | Create a bounded silent MP4/WebM FrameRecorder using installed FFmpeg/FFprobe. Caller controls when frames are captured; not a desktop recorder. |
| <a name="framerecorder-append"></a>`FrameRecorder.append()` | Capture the current TRE view before flip and append one fixed-size frame; returns frame count. Enforces frame/duration/spool limits. |
| <a name="framerecorder-framecount"></a>`FrameRecorder.frameCount()` | Return recorded frame count. |
| <a name="framerecorder-finish"></a>`FrameRecorder.finish()` | Synchronously encode silent video at fixed FPS; publish atomically and clean temporary frames on success. Returns absolute destination path. |
| <a name="framerecorder-cancel"></a>`FrameRecorder.cancel()` | Discard recorded frames and clean temporary files; safe to call repeatedly. Context manager cancels unless finished. |

RenderTexture capture requires a TRE graphics context. A target is not a window or a video recorder. Render HUDs to a texture then use that texture on a 3D model. See the [local packaging tool](tools/PACKAGING.md) for desktop game bundles.


## Independent views, surfaces, shaders and GPU formats

| Call | Behavior |
| --- | --- |
| <a name="rendertexture-camera"></a>`RenderTexture.camera()` | Return a persistent RenderCamera handle. Use outside capture; inside callbacks use tre.camera. Handle rejects released owner or access during capture. |
| <a name="rendercamera-pos"></a>`RenderCamera.pos(x, y, z / xyz / ())` | Set or get independent absolute world position; retains double world coordinates. |
| <a name="rendercamera-rotation"></a>`RenderCamera.rotation(yaw, pitch, roll=0, free=False / ())` | Set absolute camera control angles, or read them. Legacy pitch limit unless free; free mode permits roll. |
| <a name="rendercamera-rotate"></a>`RenderCamera.rotate(yaw=0, pitch=0, roll=0, free=False)` | Apply relative camera rotation with existing local free mode. |
| <a name="rendercamera-fov"></a>`RenderCamera.fov(degrees / ())` | Get or set horizontal-independent vertical field of view (degrees). |
| <a name="hud-shader"></a>`Hud.shader(source=None, params=(0,0,0,0))` | Inline GLSL 330 vec4 hudColor(vec4 color,vec2 uv,vec4 params). Straight tinted RGBA and local top-left UV; output clamped and HUD mask applied afterward. Four finite bounded parameters. None restores default; compile failure leaves prior shader. |
| <a name="tre-createsurfacetransition"></a>`tre.createSurfaceTransition(texture, pos=(0,0), size=None, depth=2, *, smooth=None)` | Create independent HUD and world plane sharing a texture source, with projection-aligned transforms. |
| <a name="surfacetransition-toworld"></a>`SurfaceTransition.toWorld(depth)` | Align 3D plane to current HUD screen rectangle at positive axial depth; returns plane. |
| <a name="surfacetransition-tohud"></a>`SurfaceTransition.toHud()` | Project a front-facing positive-scale camera-parallel plane to rectangular HUD; return HUD. Reject tilted/back-facing planes. |
| <a name="surfacetransition-render"></a>`SurfaceTransition.render(progress=0)` | Draw HUD at 0, real world plane at 1, alpha-over blend between; preserve original opacity. |
| <a name="tre-textureformats"></a>`tre.textureFormats()` | List supported explicit sized texture formats for active GL context. WebGL2 currently exposes r8, rg8, rgb8 and rgba8. |
| <a name="tre-createtexture"></a>`tre.createTexture(width, height, pixels, format="rgba8")` | Create GPU texture from exact top-down raw interleaved bytes: r8, rg8, rgb8, rgba8, rgba16 UNORM, rgba16f IEEE half, rgba32f IEEE single (little-endian). Optional BC1/BC3 pre-encoded 4x4 blocks. Verifies GL storage; no fallback/decoding. WebGL2 accepts the core sized eight-bit formats only, using successful exact sized upload rather than unsupported desktop storage introspection. |
| <a name="source-textureformat"></a>`TextureSource.textureFormat()` | Return sized storage format (e.g. rgba8, rgba16f or bc3). Existing image/canvas/render targets retain RGBA8. |
| <a name="tre-gpucapabilities"></a>`tre.gpuCapabilities()` | Return independent dict of actual GL version/profile, vendor, renderer, shader version, limits, timer/occlusion query bits and compression advertised; None without context. Advertised compression is not a promise of decoder support. |


## Project archives (.tre)

| Call | Behavior |
| --- | --- |
| <a name="tre-packproject"></a>`tre.packProject(source, destination, entry="main.py", *, overwrite=False)` | Pack regular files from a selected project directory into one deterministic .tre ZIP-based archive with versioned manifest and per-file SHA-256, atomic output; returns absolute path. Reject links, invalid paths, excessive sizes and name collisions. Android requires kernel/filesystem RENAME_NOREPLACE for no-overwrite output; explicit error on older kernels. Browser uses synchronous single-thread virtual FS publication; synchronize the save mount for durability. |
| <a name="tre-projectinfo"></a>`tre.projectInfo(path)` | Verify archive structure, manifest and all file digests and return manifest dict. Does not execute project code. |
| <a name="tre-openproject"></a>`tre.openProject(path)` | Validate and extract an archive into a private temporary directory; return Project context-manager handle. No script execution or chdir. Keep alive while assets/media are used. |
| <a name="project-asset"></a>`Project.asset(relative_path)` | Resolve a declared archive member into its absolute temporary path for existing loaders. Reject unknown and invalid paths. |
| <a name="project-close"></a>`Project.close()` | Release temporary files; idempotent. Project.root and Project.entry are read-only path properties; extracted edits do not change archive. |

See [project archive format and limits](tools/PROJECT_FORMAT.md).


## Visual effects, waves, deformation and local audio input

| Call | Behavior |
| --- | --- |
| <a name="rendertexture-capturereflection"></a>`RenderTexture.captureReflection(point, normal, draw, background=(0,0,0))` | Render the active camera reflected geometrically across a world-space plane, with corrected handedness. Callback controls which side geometry is drawn; no automatic plane clipping or projected material UV. Main and stored cameras unchanged. |
| <a name="tre-rendervolume"></a>`tre.renderVolume(pos, size=(4,4,4), color=(255,255,255), *, density=.8, noise=.65, steps=48, offset=(0,0,0))` | Ray-march an axis-aligned ellipsoidal density field with procedural 3D noise, front-to-back absorption and approximate directional lighting; depth clips rays. Draw after opaque scene and before HUD, far-to-near among overlapping volumes. No cloud shadows or interacting scattering. |
| <a name="tre-createliquidsurface"></a>`tre.createLiquidSurface(size=(10,10), grid=(33,33), pos=(0,0,0), *, waveSpeed=2, damping=.5, maxHeight=1, color=(50,130,180), opacity=.8, lit=True, texture=None)` | Create XZ height-field with fixed edges, deterministic waves and dynamically updated mesh normals, grid 3–129 per axis. Not volumetric fluid/CFD. |
| <a name="liquidsurface-splash"></a>`LiquidSurface.splash(x, z, strength=1, radius=.5)` | Apply bounded localized velocity impulse using world XZ coordinates. |
| <a name="liquidsurface-step"></a>`LiquidSurface.step(dt)` | Advance the liquid by explicit seconds [0,1] with fixed 120Hz and bounded CFL subdivisions. |
| <a name="liquidsurface-height"></a>`LiquidSurface.height(x, z)` | Sample world Y of rendered triangular surface at XZ, or None outside. |
| <a name="liquidsurface-energy"></a>`LiquidSurface.energy()` | Read approximate wave energy diagnostic. |
| <a name="liquidsurface-reset"></a>`LiquidSurface.reset()` | Reset surface displacement and velocity to zero. |
| <a name="liquidsurface-render"></a>`LiquidSurface.render()` | Render updated liquid surface; does not step simulation automatically. |
| <a name="liquidsurface-unload"></a>`LiquidSurface.unload()` | Release GPU model and surface resources. |
| <a name="model-deformwave"></a>`Model.deformWave(amplitude, frequency=1, phase=0, axis="x")` | Sine-wave displaced static local mesh with analytic normals, evaluated from pre-effect baseline; frequency cycles per local unit, phase degrees. Axis displacement follows x→y→z→x. |
| <a name="model-deformtwist"></a>`Model.deformTwist(degreesPerUnit, axis="y")` | Twist cross-sections of static local mesh from baseline; preserve UVs/materials and update automatic collider bounds. |
| <a name="model-deformbend"></a>`Model.deformBend(degreesPerUnit, axis="y")` | Bend static local mesh along axis toward negative next axis; reject folded/invalid bend. |
| <a name="model-resetdeformation"></a>`Model.resetDeformation()` | Restore pre-effect mesh, preserving earlier manual edits. No effect on original resetMesh semantics. |
| <a name="tre-audioinputdevices"></a>`tre.audioInputDevices()` | List local SDL audio-input names. Empty enumeration may still permit a system default. Does not record. |
| <a name="tre-openaudioinput"></a>`tre.openAudioInput(device=None, *, sampleRate=44100, channels=1, sampleWidth=2, bufferSeconds=5)` | Open a bounded local PCM capture device paused; caller must explicitly start it. Mono/stereo unsigned 8 or signed LE16/32 bit, 8–192k Hz, .05–30s, max 64 MiB. |
| <a name="audioinput-start"></a>`AudioInput.start(clear=True)` | Explicitly start recording, optionally clear existing queued samples and overflow count. |
| <a name="audioinput-stop"></a>`AudioInput.stop()` | Pause capture and preserve queued data. |
| <a name="audioinput-running"></a>`AudioInput.running()` | Return whether capture currently runs. |
| <a name="audioinput-format"></a>`AudioInput.format()` | Return (sampleRate, channels, sampleWidth) for actual PCM format. |
| <a name="audioinput-available"></a>`AudioInput.available()` | Number of queued complete frames. |
| <a name="audioinput-dropped"></a>`AudioInput.dropped()` | Count of dropped incoming frames when bounded ring is full. |
| <a name="audioinput-read"></a>`AudioInput.read(maxFrames=None)` | Drain oldest complete PCM frames as bytes, optionally limited; compatible with saveWave. |
| <a name="audioinput-clear"></a>`AudioInput.clear()` | Clear queue and dropped-frame counter. |
| <a name="audioinput-close"></a>`AudioInput.close()` | Stop, discard data and release local device; idempotent. |
| <a name="tre-setsoundpitch"></a>`tre.setSoundPitch(playback, pitch=1.0)` | Change pitch and playback speed of one current/paused voice (0.25–4) without restarting; fractional source position preserved. No time-stretch or seek. |
| <a name="tre-setsounddistortion"></a>`tre.setSoundDistortion(playback, amount=0.0)` | Per-voice soft saturation (0–1) before spatial pan and gain, ramped over the mixer callback. Defaults preserve legacy audio path. |
| <a name="tre-opencamerainput"></a>`tre.openCameraInput(device, size=(640,480), fps=30, *, maxSeconds=60, frameTimeout=5)` | Create unstarted capture handle for caller-selected local V4L2 /dev/videoN (Linux) or one explicit DirectShow video name (Windows) using installed FFmpeg. No automatic camera access, audio or recording. Bounded duration, resolution and frame timeout. |
| <a name="camerainput-start"></a>`CameraInput.start()` | Explicitly open device and begin bounded frame capture after player approval. |
| <a name="camerainput-read"></a>`CameraInput.read()` | Consume latest (width,height,RGBA bytes) or None; raises diagnostic on failed capture. |
| <a name="camerainput-running"></a>`CameraInput.running()` | Return whether the local capture currently runs. |
| <a name="camerainput-format"></a>`CameraInput.format()` | Return requested output (width,height,fps). |
| <a name="camerainput-received"></a>`CameraInput.received()` | Count complete frames received. |
| <a name="camerainput-dropped"></a>`CameraInput.dropped()` | Count overwritten pending frames. |
| <a name="camerainput-error"></a>`CameraInput.error()` | Return capture diagnostic or None. |
| <a name="camerainput-stop"></a>`CameraInput.stop()` | Stop and reap FFmpeg process, retaining latest completed frame. |
| <a name="camerainput-close"></a>`CameraInput.close()` | Stop, discard pending frame and release; idempotent. |
| <a name="rendertexture-composite"></a>`RenderTexture.composite(layers, opacities=None, masks=None, invert=None, mode="alpha", smooth=False)` | GPU-compose ordered full-size texture sources bottom-to-top onto this transparent target, with optional per-layer opacity/mask/invert arrays. Source-over straight alpha, alpha or luminance mask, safe previous-output feedback. Empty input clears; preserves independent camera. |
| <a name="tre-startoffscreen"></a>`tre.startOffscreen(width=1280, height=720, *, driver=None)` | Start a hidden SDL OpenGL context with mandatory FBO and no window presentation/swap. Linux driver="offscreen" explicitly selects SDL software/headless-capable driver; Windows default hidden native WGL context still requires usable driver/desktop. No keyboard/mouse capture or visible window operations. |
| <a name="tre-isoffscreen"></a>`tre.isOffscreen()` | Return true while explicit offscreen mode is active. |
| <a name="tre-windowvisible"></a>`tre.windowVisible()` | Return SDL logical shown/hidden flag for current window. |
| <a name="tre-muxmedia"></a>`tre.muxMedia(video, audio, destination, *, fit="video", overwrite=False, timeout=120)` | Combine first visual stream and first audio stream of explicitly supplied local files. Align starts, fit video duration by padding/trimming audio or fit="shortest", output MP4/MOV/MKV/WebM reencoded, optional local FFmpeg/FFprobe, atomic and no overwrite by default. |
| <a name="tre-raycastbatch"></a>`tre.raycastBatch(rays, mask=0xffffffff)` | Up to 65,536 ordered ray specs (origin,direction,distance) or (origin,direction,distance,mask), validate whole input before querying. One world/BVH refresh, identical nearest-hit Model/distance/position or None per ray. Per-ray mask overrides default. |
| <a name="tre-extractproject"></a>`tre.extractProject(path, destination)` | Verify every member/digest of a local .tre v1 and persist to a new destination directory atomically without overwriting. Returns absolute path. Existing target or unsupported atomic no-clobber filesystem rejects; never runs project code. Linux/Windows native implementation; Android requires kernel/filesystem RENAME_NOREPLACE, otherwise explicit error. Single-threaded browser virtual filesystem also supports no-overwrite publication. Browser persistence needs the exported save mount and synchronization. |

## Application storage and non-identifying system diagnostics

Desktop-only app directories and bounded file operations. Linux uses the
per-user XDG roots; Windows uses LOCALAPPDATA. Relative member paths use /
separators and reject traversal, symbolic links, junctions, nonregular files
and hardlinks. Creation and replacement are opt-in. This is an application
helper, not a security sandbox against hostile concurrent filesystem mutation.
See [system helpers](tools/SYSTEM_HELPERS.md) for platform limits.

| Call / property | Behavior |
| --- | --- |
| <a name="tre-appdirectory"></a>`tre.appDirectory(appId, kind="data", create=False)` | Resolve absolute app-only directory under TRE/appId/kind, optionally create it. Kinds data, cache, config, log, temp; lowercase portable app ID. |
| <a name="tre-openappstorage"></a>`tre.openAppStorage(appId, kind="data", create=False, *, maxBytes=67108864, maxEntries=4096)` | Open existing or explicitly create a scoped AppStorage. Per-file operation limit 1–256 MiB, list entry limit 1–10,000. Not disk quota. |
| `AppStorage.root` | Read-only absolute app directory path property (not a callable). |
| <a name="appstorage-mkdir"></a>`AppStorage.mkdir(path, parents=False)` | Create relative directory; optionally create safe parent directories. Returns None. |
| <a name="appstorage-list"></a>`AppStorage.list(path="", recursive=False)` | Sorted (relativePath, kind, byteSize-or-None) rows within the app root. Bounded depth and entry count; rejects unsafe links/files. |
| <a name="appstorage-read"></a>`AppStorage.read(path, *, text=False)` | Read bounded regular-file bytes or strict UTF-8 text. |
| <a name="appstorage-write"></a>`AppStorage.write(path, data, *, overwrite=False)` | Atomically publish bounded bytes or UTF-8 text; returns byte count. No replacement by default. |
| <a name="appstorage-copy"></a>`AppStorage.copy(source, destination, *, overwrite=False)` | Bounded atomic single-file copy; returns byte count. |
| <a name="appstorage-move"></a>`AppStorage.move(source, destination, *, overwrite=False)` | Atomic same-filesystem rename of bounded regular file; no copy/delete fallback; returns None. |
| <a name="appstorage-space"></a>`AppStorage.space()` | Root filesystem total/free bytes and configured maxBytes/maxEntries. |
| <a name="tre-systeminfo"></a>`tre.systemInfo()` | Local non-identifying platform/CPU/RAM/Python resource facts and current TRE graphics/display capabilities; unavailable values None. No identifiers, raw environment, networking or telemetry. |

## Compatibility

The default remains strict. Select a profile before opening the primary window. Explicit GPU choices take priority. See the [distribution guide](tools/COMPATIBILITY.md) for packaging and device tests.

| Call | Behavior |
| --- | --- |
| <a name="tre-setcompatibility"></a>`tre.setCompatibility(profile="auto", *, mesa=None, silent=True)` | Choose auto, legacy, mobile or modern. None disables the policy for future starts. Linux accepts mesa=True for system Mesa. Windows accepts an absolute path to a trusted opengl32.dll. Without that opt-in only native choices are attempted. silent permits an inert playback when audio output fails. |
| <a name="tre-capabilities"></a>`tre.capabilities()` | Return the requested and effective profile, real driver and GL report, GPU skinning state, desktop GPU tracing availability, shadow size, silent output state, Android media availability and startup retry details. Before start the graphics report is None. |
| <a name="tre-safearea"></a>`tre.safeArea()` | Return (left, top, width, height) in top-left render pixels, including letterbox and Android cutout adjustments. Query again after orientation or resolution changes. |
| <a name="tre-androidmedia"></a>`tre.androidMedia(action="status", path=None)` | Request video from a local app-private file, photo via the system camera, stop video or poll status. A completed camera preview returns photo: followed by a JPEG path in saves. Requests are asynchronous. Desktop status returns unavailable. |

## Performance controls

Set display and lighting controls before submitting a frame. Display settings belong to the selected window. Cache budgets and the CPU ray worker setting are process-wide. A cache budget limits the retained entries, excluding objects still held by your game. A value of zero disables retention for that cache.

| Call | Behavior |
| --- | --- |
| <a name="tre-setlightlimit"></a>`tre.setLightLimit(count=16)` | Select 0–32 local point lights or spotlights per view. Zero disables local light contributions. The directional light is independent. |
| <a name="tre-setlightculling"></a>`tre.setLightCulling(on=True)` | Reject light volumes outside the camera view, prioritize intensity and projected influence, and restrict the shader to relevant cells of an 8×8 grid. Disable to compare with nearest-light selection. |
| <a name="tre-settexturecache"></a>`tre.setTextureCache(ramMB, gpuMB=None, entries=1024)` | Limit the decoded image and shared GPU upload caches independently in MiB. If omitted, the GPU budget matches RAM. Each cache initially retains up to 64 MiB. Adjust on the graphics thread. |
| <a name="tre-setmeshcache"></a>`tre.setMeshCache(ramMB, gpuMB=None, entries=1024)` | Limit imported CPU mesh data and generated modular sphere GPU geometry. Identically configured spheres share a mesh. The initial budget is 64 MiB for each cache. |
| <a name="tre-setraytracing"></a>`tre.setRayTracing(enabled=True, *, backend='auto', width=None, height=None, bounces=1, reflectivity=0.2, mode='strict', transfer='direct')` | Enable [global RT](docs/HANA_V2.pt-BR.md) before drawing. Global RT follows animated poses. Hybrid enables four texture/sampler/cutoff combinations including submaterial diffuse, normal and ORM maps, plus emission, highlights and GGX on desktop GL. Vulkan offers direct or experimental pbo transfer. |
| <a name="tre-raytracinginfo"></a>`tre.rayTracingInfo()` | Read the last backend, mode, size and fallback reason with zero-based model index. Includes textureSlots, surfaceSlots, geometryBuilds, refits, meshBuilds, materialUpdates, materialUploads, waitMs, readbackMs, uploadMs, transferBytes, dispatches and cacheHits. |
| <a name="tre-setraytracingthreads"></a>`tre.setRayTracingThreads(count=0)` | Use 1–32 CPU workers, including the calling thread. Zero selects up to 16 using the available hardware. Starts with one. Tiny frames limit parallelism and the web build uses one worker. |
| <a name="tre-createrayscene"></a>`tre.createRayScene(models, reflectivities=None)` | Snapshot the current pose of up to 512 models, 600,000 vertices and 200,000 triangles. Set opacity before capture. Optional mirror weights are in [0,1], one per model. Acceleration is built on first use. Move the camera freely and recreate the scene after modifying a model. Expires at quit(). |
| <a name="rayscene-render"></a>`RayScene.render(width, height, *, samples=1, bounces=1, lightDirection=None, ambient=None, background=(0,0,0), shadows=None, backend="cpu")` | Return (width, height, RGBA bytes) from the current camera. Use the current [scene lights](docs/REALTIME.md#shared-lighting) and the same backends as `raytraceImage`. Read `scene.backend` and `scene.device` after rendering. |
| <a name="rayscene-rendertexture"></a>`RayScene.renderTexture(width=None, height=None, *, bounces=1, lightDirection=None, ambient=None, background=(0,0,0), shadows=None, backend="auto", present=False)` | Return a live TextureSource. Omit `lightDirection` to follow the [scene sun and object lights](docs/REALTIME.md#shared-lighting). Both dimensions default to the current `tre.resolution()` each frame. Supply one to preserve the view aspect or both for a fixed grid. `present=True` also fills the active view with corrected projection before overlays and `flip()`. `auto` tries Vulkan hardware then OpenGL. `rtx` requires an NVIDIA RTX adapter. `gpu` keeps the output in GL. Vulkan stages through mapped memory before upload. See [real-time rendering](docs/REALTIME.md). |
| <a name="tre-setdynamicresolution"></a>`tre.setDynamicResolution(on, targetFPS=60, minScale=.5, maxScale=1.0)` | Adjust internal dimensions every 24 valid timing samples. Range 0.1–1.0 of the drawable dimensions. Smooths the larger of GPU time and host render time, excluding the final buffer swap and FPS cap. Disable to restore the previous resolution when no presentation option still needs a target. A successful manual setResolution call disables dynamic adjustment for that window, including when enabled by a compatibility profile. |
| <a name="tre-setframeinterpolation"></a>`tre.setFrameInterpolation(on, motion=[0.0, 0.0], cut=False, mode='blend', *, multiplier=2)` | Present 2–4 frames including the real one. With a positive FPS cap the active window spaces swaps and drops late slots. Hybrid combines rigid motion, log depth, adaptive flow and separate HUD composition in desktop windows. Flow, pyramid and cascade estimate local motion. Cascade shares one additional trajectory pass across all intermediate frames. Motion in framebuffer pixels (right/up positive) seeds flow or offsets blend and guarded. Guarded, flow, pyramid and cascade reset on camera jumps. Use cut=True on teleports. |

### Reading timings

Compare `realFPS` with `presentFPS` in `tre.renderStats()` after `flip()`. The first counts real presentations. The second includes generated frames. Check `presentIntervalsMs` to see how evenly swaps finish. See the [Frame Gen guide](README.md#frame-generation) for limits and GPU timing.

`renderStats()` also reports `objectLights`, `culledLights`, `interpolatedFrames`, `motionPasses`, `temporalFrames`, `historyResets` and cumulative `cacheEvictions`. `clearCache()` resets the cache counters. `lightingMs` times CPU light selection and tiling. `rayTracingMs` covers scene capture or tracing submitted in the frame. `upscaleMs` covers reconstruction and presentation work, including any intermediate swap. These three timers measure elapsed host time. Asynchronous GPU operations can complete later. `gpuMs` includes final reconstruction when supported. `networkMs` reports the last local tick or received snapshot processing time from the [optional multiplayer module](tools/networking/README.md). It excludes transport latency.


<a id="hana-v2-runtime"></a>

## Input, scenes and profiling

[Português e exemplos](docs/HANA_V2.pt-BR.md)

| Call | Behavior |
| --- | --- |
| <a name="inputmap-bind"></a>`inputMap.bind(name, keys, *, context=None)` | Replace the bindings for one action. Pass an empty list to unbind it. |
| <a name="inputmap-clear"></a>`inputMap.clear()` | Forget all bindings and restore the game context. |
| <a name="inputmap-context"></a>`inputMap.context(name)` | Select a named binding set, creating it if absent. |
| <a name="inputmap-down"></a>`inputMap.down(name)` | Read the held state of the action. |
| <a name="inputmap-pressed"></a>`inputMap.pressed(name)` | Read the rising edge of the action. |
| <a name="inputmap-released"></a>`inputMap.released(name)` | Read the falling edge of the action. |
| <a name="inputmap-save"></a>`inputMap.save(path)` | Write contexts, bindings and dead zone to a JSON file. |
| <a name="inputmap-value"></a>`inputMap.value(name)` | Read the maximum normalized strength of the mapped inputs. |
| <a name="preload-close"></a>`preload.close()` | Cancel queued work and discard its results. Already running worker jobs may finish privately. |
| <a name="preload-progress"></a>`preload.progress()` | Report finished count, total, cancellation, input bytes and an RGBA estimate for completed images. |
| <a name="preload-ready"></a>`preload.ready()` | True after completion, cancellation or failure. Retrieve the result to distinguish these outcomes. |
| <a name="preload-result"></a>`preload.result()` | Return loaded resources by name. A cancelled, incomplete or failed job raises an exception. |
| <a name="tre-actionaxis"></a>`tre.actionAxis(negative, positive)` | Return positive action strength minus negative strength, between −1 and 1. |
| <a name="tre-actioncontext"></a>`tre.actionContext(name)` | Switch the global action map to a different group of bindings. |
| <a name="tre-actiondown"></a>`tre.actionDown(name)` | Test whether an input bound to this action is held. |
| <a name="tre-actionpressed"></a>`tre.actionPressed(name)` | Test the rising edge once per frame in the selected window. |
| <a name="tre-actionreleased"></a>`tre.actionReleased(name)` | Test the falling edge of the combined action. |
| <a name="tre-bindaction"></a>`tre.bindAction(name, keys, *, context=None)` | Bind an action to a key or list of keys, mouse buttons, controller inputs and touch regions. |
| <a name="tre-changescene"></a>`tre.changeScene(name)` | Leave the current scene and run a registered factory. |
| <a name="tre-inputmap"></a>`tre.inputMap(path=None, *, deadzone=0.18)` | Build independent action bindings, optionally reading a saved JSON file. |
| <a name="tre-loadscene"></a>`tre.loadScene(name, factory=None)` | Optionally register a factory, then run the named scene. |
| <a name="tre-own"></a>`tre.own(resource, cleanup=None, *, persistent=False)` | Register an object and its optional zero-argument cleanup for reverse-order release on scene exit or shutdown. |
| <a name="tre-preload"></a>`tre.preload(source, *, perFrame=2, persistent=False)` | Load a directory, JSON manifest or list of assets with at most four pending workers. Process up to perFrame completions at each flip. |
| <a name="tre-profilerreport"></a>`tre.profilerReport(path=None)` | Copy frame history including window counters, GPU path, percentiles and cache statistics. Optionally save to JSON. |
| <a name="tre-registerscene"></a>`tre.registerScene(name, factory)` | Register a factory by name without entering the scene. |
| <a name="tre-setprofiler"></a>`tre.setProfiler(enabled=True, *, frames=240, thresholdMs=16.67)` | Enable or reset a ring of 1–10000 frames and define a slow-frame threshold in milliseconds. |
| <a name="tre-showprofiler"></a>`tre.showProfiler(enabled=True)` | Draw a green and orange chart, enabling collection if needed. Hiding the chart leaves collection active. |
| <a name="tre-unloadscene"></a>`tre.unloadScene(name=None)` | Leave the active scene, checking the name when supplied. |
| <a name="tre-warmup"></a>`tre.warmup(draw=None, *, upscaling=False, rayTracing=False)` | Compile selected desktop GPU paths. The optional draw callback renders raster materials in a temporary 64 × 64 target. |

## Multiple scripts

[Five-file example](tools/examples/scripts/) · [Lifecycle and shared state](README.md#multiple-scripts) · [Guia em português](docs/STELLA_V2.pt-BR.md)

| Call | Behavior |
| --- | --- |
| <a name="tre-loadscripts"></a>`tre.loadScripts(root, *names, shared=None, persistent=False, watch=False)` | Import trusted scripts from a directory or open Project. Run start, update and render phases in registration order on real flips. Scene-owned unless persistent. |
| <a name="scriptgroup-add"></a>`ScriptGroup.add(name)` | Register a module by dotted name or relative .py path and return it. Start on the next real flip. |
| <a name="scriptgroup-close"></a>`ScriptGroup.close()` | Stop started modules in reverse order and remove the private package. Idempotent. |
| <a name="scriptgroup-emit"></a>`ScriptGroup.emit(name, data=None)` | Queue a named event for active scripts of this group. Deliver on_event(game, name, data) in FIFO order after updates, before rendering, including while paused. Events from handlers wait for the next flip. |
| <a name="scriptgroup-enable"></a>`ScriptGroup.enable(name, on=True)` | Disable or resume callbacks without resetting module state. |
| <a name="scriptgroup-get"></a>`ScriptGroup.get(name)` | Return the registered module for direct calls. |
| <a name="scriptgroup-remove"></a>`ScriptGroup.remove(name)` | Unregister callbacks immediately and stop the module if started. Its imports remain cached until close. |

## Stella gameplay

[Guia e limites](docs/STELLA_GAMEPLAY.pt-BR.md)

| Call | Behavior |
| --- | --- |
| <a name="gameclient-close"></a>`gameClient.close()` | Disconnect and stop the background transport. |
| <a name="gameclient-poll"></a>`gameClient.poll()` | Drain client events and remember the latest authoritative state. |
| <a name="gameclient-send"></a>`gameClient.send(payload)` | Queue a JSON input object without blocking and return its sequence number. |
| <a name="gameclient-snapshot"></a>`gameClient.snapshot(*, smooth=True)` | Read the latest world after poll, optionally interpolating remote positions. |
| <a name="gameserver-close"></a>`gameServer.close()` | Release the TCP mapping and stop the server and its peers. |
| <a name="gameserver-poll"></a>`gameServer.poll()` | Drain player, callback and transport events without waiting. |
| <a name="gameserver-snapshot"></a>`gameServer.snapshot()` | Copy the latest authoritative world state. |
| <a name="gameserver-status"></a>`gameServer.status()` | Return players, tick, packet counters, external endpoint and NAT error if any. |
| <a name="interface-begin"></a>`interface.begin(*, pointer=None, pressed=None, down=None, text=None)` | Read input once before declaring this frame's controls. Optional overrides support replays. |
| <a name="interface-button"></a>`interface.button(label, rect, *, id=None)` | Draw a button and return True on activation. |
| <a name="interface-close"></a>`interface.close()` | End text input and release UI resources. |
| <a name="interface-progress"></a>`interface.progress(key, rect, value)` | Draw progress clamped to 0..1. |
| <a name="interface-slider"></a>`interface.slider(key, rect, value)` | Return a normalized gain after dragging, tapping or pressing arrow keys. |
| <a name="interface-textbox"></a>`interface.textBox(key, rect, value, *, limit=128)` | Edit a single line using SDL text input and Backspace. |
| <a name="joint-close"></a>`joint.close()` | Unregister the joint without removing either body. |
| <a name="joint-step"></a>`joint.step(dt)` | Apply the constraint once. Automatic at 120 Hz unless auto=False. |
| <a name="lightprobes-apply"></a>`lightProbes.apply(*models)` | Update the extra linear diffuse irradiance at the origin of each model. |
| <a name="lightprobes-sample"></a>`lightProbes.sample(position)` | Interpolate up to four nearby probes by inverse squared distance. |
| <a name="mixer-close"></a>`mixer.close()` | Stop all channels of this mixer. |
| <a name="mixer-play"></a>`mixer.play(bus, sound, volume=1.0, loop=False, **options)` | Play a sound on a bus. Spatial options are forwarded to playSound(). |
| <a name="mixer-stop"></a>`mixer.stop(bus)` | Stop all active voices on one bus. |
| <a name="mixer-volume"></a>`mixer.volume(bus, value=None)` | Get or change a channel gain between zero and one, including paused sounds. |
| <a name="mouse3d-update"></a>`mouse3D.update(*, xy=None, down=None, blocked=False)` | Return hover, hit, enter, leave, press, drag, release and click. Capture persists until release. Block while interacting with the HUD. |
| <a name="navmesh-block"></a>`navMesh.block(face, blocked=True)` | Close or reopen a numbered walkable triangle for future routes. |
| <a name="navmesh-locate"></a>`navMesh.locate(point)` | Return the nearest face index under or above an XZ position, or None outside. |
| <a name="navmesh-path"></a>`navMesh.path(start, end)` | Find connected face portals in 3D. Empty means off mesh, closed or unreachable. |
| <a name="prefab-close"></a>`prefab.close()` | Stop all instances before releasing any extracted assets. |
| <a name="prefab-spawn"></a>`prefab.spawn(pos=None, **data)` | Instantiate with independent models, script scope and deeply copied default data. |
| <a name="prefabinstance-close"></a>`prefabInstance.close()` | Remove only this instance, its body, scripts and sound resources. |
| <a name="prefabinstance-render"></a>`prefabInstance.render()` | Draw the root model. A render hook may do this instead. |
| <a name="ragdoll-close"></a>`ragdoll.close()` | Free proxies and resume the original animation if it was running. |
| <a name="ragdoll-render"></a>`ragdoll.render()` | Copy simulated bone positions to the paused skeleton and draw it. |
| <a name="scriptgroup-reload"></a>`scriptGroup.reload()` | Reimport the group, including relative imports, preserving shared state and enabled flags. |
| <a name="scriptgroup-watch"></a>`scriptGroup.watch(enabled=True, *, interval=0.25)` | Watch this group's modules and reload changed source before the next start phase. |
| <a name="statemachine-add"></a>`stateMachine.add(name, update=None, *, enter=None, exit=None, animation=None, loop=True)` | Register callbacks enter(), update(dt), exit() and an optional animation clip. |
| <a name="statemachine-change"></a>`stateMachine.change(name, *, fade=None)` | Enter a different state and blend its animation over fade seconds. |
| <a name="statemachine-update"></a>`stateMachine.update(dt)` | Advance the active state. A returned state name requests a transition. |
| <a name="translations-select"></a>`translations.select(language)` | Select a catalog for subsequent lookups. |
| <a name="tre-audiomixer"></a>`tre.audioMixer(*, persistent=False)` | Create a mixer scoped to this scene or the whole game. |
| <a name="tre-bakeprobes"></a>`tre.bakeProbes(points, *, rays=32, distance=32.0, sky=(0.16, 0.19, 0.25), bounce=0.5, mask=4294967295)` | Bake sky visibility and one diffuse color bounce against CPU physics geometry. |
| <a name="tre-connect"></a>`tre.connect(host='127.0.0.1', port=7777, *, tls=None, serverName=None)` | Join a server by IP address. Remote access requires mutual TLS with a verified server name or IP. |
| <a name="tre-createjoint"></a>`tre.createJoint(a, b, kind='distance', *, length=None, stiffness=80.0, damping=8.0, axis=(0, 1, 0), auto=True)` | Make a distance, rope, damped spring or planar hinge constraint between two models. |
| <a name="tre-createnavmesh"></a>`tre.createNavMesh(vertices, triangles=None, *, maxSlope=50.0)` | Build a walkable graph from world-space triangles or a frozen snapshot of a model. |
| <a name="tre-createragdoll"></a>`tre.createRagdoll(model, nodes=None, *, radius=0.08, mass=1.0)` | Create a scene-owned positional ragdoll from the chosen skeletal nodes. |
| <a name="tre-createui"></a>`tre.createUI(font=None, *, size=None)` | Create immediate controls. Pass a loaded font for labels and an optional design resolution. |
| <a name="tre-debugdraw"></a>`tre.debugDraw(*models, rays=(), vectors=(), contacts=(), bounds=())` | Draw projected 3D collider bounds, ray segments, vectors, contact points and world AABBs. |
| <a name="tre-findpath"></a>`tre.findPath(grid, start, end, *, diagonal=False, limit=100000)` | A* on rectangular rows. Coordinates are (x,y), truthy cells block passage. |
| <a name="tre-loadprefab"></a>`tre.loadPrefab(source)` | Load a trusted dictionary, JSON file or project archive containing prefab.json. |
| <a name="tre-mouse3d"></a>`tre.mouse3D(models=None, *, button=1, drag=False, distance=None, mask=4294967295)` | Create a 3D mouse controller. Set drag=True to move the captured model in the initial camera plane. |
| <a name="tre-mutualtls"></a>`tre.mutualTLS(cert, key, ca, *, server=False)` | Load a trusted CA and a local certificate and private key. Set server=True only for the server identity. |
| <a name="tre-pick3d"></a>`tre.pick3D(models=None, *, xy=None, distance=None, mask=4294967295)` | Pick the nearest posed triangle of the supplied models, or a physics collider by mask when models is omitted. Return (model, distance, world point) or None. |
| <a name="tre-restart"></a>`tre.restart()` | Restart a standalone desktop Python game with its original arguments or restart the Android activity. |
| <a name="tre-setccd"></a>`tre.setCCD(body, enabled=True)` | Sweep a dynamic sphere, circle or box against static boxes and balls during each physics step. |
| <a name="tre-setpbr"></a>`tre.setPBR(model, *, metallic=0.0, roughness=0.5, occlusion=1.0, orm=None, enabled=True)` | Use GGX in raster and hybrid OpenGL rays. Set metallic, roughness and occlusion in 0..1 and optionally supply a packed RGB occlusion/roughness/metallic map. |
| <a name="tre-setposteffects"></a>`tre.setPostEffects(*, hdr=False, exposure=1.0, taa=False, ssao=0.0, ssr=0.0, adaptive=True)` | Configure the selected desktop window's raster postprocessing and hybrid interpolation policy. |
| <a name="tre-setrenderthreads"></a>`tre.setRenderThreads(count=1)` | Use one or two CPU threads to prepare long opaque material-sorted draw runs on desktop. |
| <a name="tre-solveik"></a>`tre.solveIK(model, chain, target, *, iterations=12, tolerance=0.001)` | Solve a parent-to-child chain in model space with FABRIK and apply node translations. |
| <a name="tre-startserver"></a>`tre.startServer(port=7777, *, host='127.0.0.1', state=None, onInput=None, onJoin=None, onLeave=None, onTick=None, tickRate=30, maxPlayers=8, tls=None, nat=False, gateway=None)` | Start an authoritative desktop server without a window. Remote binds require mutual TLS. Enable nat for a temporary NAT-PMP lease. |
| <a name="tre-statemachine"></a>`tre.stateMachine(model=None, *, fade=0.15)` | Create an independent gameplay or animation state machine. |
| <a name="tre-streamworld"></a>`tre.streamWorld(loader, *, size=64, radius=2, budget=2, unload=None)` | Create an XZ chunk stream from a loader(x,z) returning a disposable object. |
| <a name="tre-translations"></a>`tre.translations(catalog, language=None, *, fallback=None)` | Load a language dictionary or JSON file. Call the result with a key. |
| <a name="tre-virtualtexture"></a>`tre.virtualTexture(loader, *, pages=64)` | Cache the most recently requested tiles from loader(x,y,mip), a path or texture provider. |
| <a name="virtualtexture-close"></a>`virtualTexture.close()` | Drop cached references. Visible models keep their own references. |
| <a name="virtualtexture-page"></a>`virtualTexture.page(x, y, mip=0)` | Get a resident page, or decode and upload it on the graphics thread. |
| <a name="virtualtexture-render"></a>`virtualTexture.render(rect, *, size=256, mip=0)` | Draw visible tiles of a virtual 2D surface, given its HUD bounds and pixel tile size. |
| <a name="worldstream-close"></a>`worldStream.close()` | Release all remaining cells. |
| <a name="worldstream-update"></a>`worldStream.update(position)` | Load up to budget chunks and evict distant cells. Return the resident dictionary. |

## Alphabetical index

- [AppStorage.copy](#appstorage-copy)
- [AppStorage.list](#appstorage-list)
- [AppStorage.mkdir](#appstorage-mkdir)
- [AppStorage.move](#appstorage-move)
- [AppStorage.read](#appstorage-read)
- [AppStorage.space](#appstorage-space)
- [AppStorage.write](#appstorage-write)
- [AssetTask.ready](#assettask-ready)
- [AssetTask.result](#assettask-result)
- [Atlas.sprite](#atlas-sprite)
- [AudioInput.available](#audioinput-available)
- [AudioInput.clear](#audioinput-clear)
- [AudioInput.close](#audioinput-close)
- [AudioInput.dropped](#audioinput-dropped)
- [AudioInput.format](#audioinput-format)
- [AudioInput.read](#audioinput-read)
- [AudioInput.running](#audioinput-running)
- [AudioInput.start](#audioinput-start)
- [AudioInput.stop](#audioinput-stop)
- [Camera.axes](#camera-axes)
- [Camera.distanceTo](#camera-distanceto)
- [Camera.forward](#camera-forward)
- [Camera.isVisible](#camera-isvisible)
- [Camera.move](#camera-move)
- [Camera.right](#camera-right)
- [Camera.screenToWorld](#camera-screentoworld)
- [Camera.shake](#camera-shake)
- [Camera.up](#camera-up)
- [Camera.worldToScreen](#camera-worldtoscreen)
- [CameraInput.close](#camerainput-close)
- [CameraInput.dropped](#camerainput-dropped)
- [CameraInput.error](#camerainput-error)
- [CameraInput.format](#camerainput-format)
- [CameraInput.read](#camerainput-read)
- [CameraInput.received](#camerainput-received)
- [CameraInput.running](#camerainput-running)
- [CameraInput.start](#camerainput-start)
- [CameraInput.stop](#camerainput-stop)
- [FrameRecorder.append](#framerecorder-append)
- [FrameRecorder.cancel](#framerecorder-cancel)
- [FrameRecorder.finish](#framerecorder-finish)
- [FrameRecorder.frameCount](#framerecorder-framecount)
- [GameClient.close](#gameclient-close)
- [GameClient.poll](#gameclient-poll)
- [GameClient.send](#gameclient-send)
- [GameClient.snapshot](#gameclient-snapshot)
- [GameServer.close](#gameserver-close)
- [GameServer.poll](#gameserver-poll)
- [GameServer.snapshot](#gameserver-snapshot)
- [GameServer.status](#gameserver-status)
- [Hud.airDrag](#hud-airdrag)
- [Hud.anchor](#hud-anchor)
- [Hud.collisionLayer](#hud-collisionlayer)
- [Hud.collisionMask](#hud-collisionmask)
- [Hud.layer](#hud-layer)
- [Hud.mask](#hud-mask)
- [Hud.region](#hud-region)
- [Hud.shader](#hud-shader)
- [Hud.texture](#hud-texture)
- [HudGroup.move](#hudgroup-move)
- [HudGroup.render](#hudgroup-render)
- [HudGroup.shake](#hudgroup-shake)
- [InputMap.bind](#inputmap-bind)
- [InputMap.clear](#inputmap-clear)
- [InputMap.context](#inputmap-context)
- [InputMap.down](#inputmap-down)
- [InputMap.pressed](#inputmap-pressed)
- [InputMap.released](#inputmap-released)
- [InputMap.save](#inputmap-save)
- [InputMap.value](#inputmap-value)
- [Interface.begin](#interface-begin)
- [Interface.button](#interface-button)
- [Interface.close](#interface-close)
- [Interface.progress](#interface-progress)
- [Interface.slider](#interface-slider)
- [Interface.textBox](#interface-textbox)
- [Joint.close](#joint-close)
- [Joint.step](#joint-step)
- [LightProbes.apply](#lightprobes-apply)
- [LightProbes.sample](#lightprobes-sample)
- [LiquidSurface.energy](#liquidsurface-energy)
- [LiquidSurface.height](#liquidsurface-height)
- [LiquidSurface.render](#liquidsurface-render)
- [LiquidSurface.reset](#liquidsurface-reset)
- [LiquidSurface.splash](#liquidsurface-splash)
- [LiquidSurface.step](#liquidsurface-step)
- [LiquidSurface.unload](#liquidsurface-unload)
- [Mixer.close](#mixer-close)
- [Mixer.play](#mixer-play)
- [Mixer.stop](#mixer-stop)
- [Mixer.volume](#mixer-volume)
- [Model.addLOD](#model-addlod)
- [Model.airDrag](#model-airdrag)
- [Model.alphaMode](#model-alphamode)
- [Model.billboard](#model-billboard)
- [Model.characterController](#model-charactercontroller)
- [Model.collisionLayer](#model-collisionlayer)
- [Model.collisionMask](#model-collisionmask)
- [Model.crouch](#model-crouch)
- [Model.deformBend](#model-deformbend)
- [Model.deformTwist](#model-deformtwist)
- [Model.deformWave](#model-deformwave)
- [Model.exportOBJ](#model-exportobj)
- [Model.extractTriangles](#model-extracttriangles)
- [Model.group](#model-group)
- [Model.hasLight](#model-haslight)
- [Model.jump](#model-jump)
- [Model.layer](#model-layer)
- [Model.light](#model-light)
- [Model.lookAt](#model-lookat)
- [Model.material](#model-material)
- [Model.normalMap](#model-normalmap)
- [Model.occlusionCulling](#model-occlusionculling)
- [Model.onCollisionEnter](#model-oncollisionenter)
- [Model.onCollisionExit](#model-oncollisionexit)
- [Model.onCollisionStay](#model-oncollisionstay)
- [Model.opacity](#model-opacity)
- [Model.reflectivity](#model-reflectivity)
- [Model.region](#model-region)
- [Model.remove](#model-remove)
- [Model.removeLight](#model-removelight)
- [Model.renderDistance](#model-renderdistance)
- [Model.replaceMesh](#model-replacemesh)
- [Model.resetDeformation](#model-resetdeformation)
- [Model.reshapeSphere](#model-reshapesphere)
- [Model.shadowDistance](#model-shadowdistance)
- [Model.shadowQuality](#model-shadowquality)
- [Model.slicePlane](#model-sliceplane)
- [Model.staticInstances](#model-staticinstances)
- [Model.texture](#model-texture)
- [Model.walk](#model-walk)
- [ModelGroup.activeCount](#modelgroup-activecount)
- [ModelGroup.clear](#modelgroup-clear)
- [ModelGroup.collisionLayer](#modelgroup-collisionlayer)
- [ModelGroup.collisionMask](#modelgroup-collisionmask)
- [ModelGroup.pause](#modelgroup-pause)
- [ModelGroup.removeOnCollision](#modelgroup-removeoncollision)
- [ModelGroup.reserve](#modelgroup-reserve)
- [ModelGroup.resume](#modelgroup-resume)
- [ModelGroup.spawn](#modelgroup-spawn)
- [Mouse3D.update](#mouse3d-update)
- [NavMesh.block](#navmesh-block)
- [NavMesh.locate](#navmesh-locate)
- [NavMesh.path](#navmesh-path)
- [Particles.airDrag](#particles-airdrag)
- [Particles.angularVelocity](#particles-angularvelocity)
- [Particles.colorOverLife](#particles-coloroverlife)
- [Particles.emission](#particles-emission)
- [Particles.emit](#particles-emit)
- [Particles.gravity](#particles-gravity)
- [Particles.lifetime](#particles-lifetime)
- [Particles.opacityOverLife](#particles-opacityoverlife)
- [Particles.pause](#particles-pause)
- [Particles.pos](#particles-pos)
- [Particles.render](#particles-render)
- [Particles.sizeOverLife](#particles-sizeoverlife)
- [Particles.spin](#particles-spin)
- [Particles.spread](#particles-spread)
- [Particles.velocity](#particles-velocity)
- [Particles.wrap](#particles-wrap)
- [Prefab.close](#prefab-close)
- [Prefab.spawn](#prefab-spawn)
- [PrefabInstance.close](#prefabinstance-close)
- [PrefabInstance.render](#prefabinstance-render)
- [Preload.close](#preload-close)
- [Preload.progress](#preload-progress)
- [Preload.ready](#preload-ready)
- [Preload.result](#preload-result)
- [Project.asset](#project-asset)
- [Project.close](#project-close)
- [Ragdoll.close](#ragdoll-close)
- [Ragdoll.render](#ragdoll-render)
- [RandomStream.choice](#randomstream-choice)
- [RandomStream.randint](#randomstream-randint)
- [RandomStream.random](#randomstream-random)
- [RandomStream.restore](#randomstream-restore)
- [RandomStream.shuffle](#randomstream-shuffle)
- [RandomStream.state](#randomstream-state)
- [RandomStream.uniform](#randomstream-uniform)
- [RayScene.render](#rayscene-render)
- [RayScene.renderTexture](#rayscene-rendertexture)
- [RenderCamera.fov](#rendercamera-fov)
- [RenderCamera.pos](#rendercamera-pos)
- [RenderCamera.rotate](#rendercamera-rotate)
- [RenderCamera.rotation](#rendercamera-rotation)
- [RenderTexture.camera](#rendertexture-camera)
- [RenderTexture.capture](#rendertexture-capture)
- [RenderTexture.captureReflection](#rendertexture-capturereflection)
- [RenderTexture.composite](#rendertexture-composite)
- [RenderTexture.resize](#rendertexture-resize)
- [ScriptGroup.add](#scriptgroup-add)
- [ScriptGroup.close](#scriptgroup-close)
- [ScriptGroup.emit](#scriptgroup-emit)
- [ScriptGroup.enable](#scriptgroup-enable)
- [ScriptGroup.get](#scriptgroup-get)
- [ScriptGroup.reload](#scriptgroup-reload)
- [ScriptGroup.remove](#scriptgroup-remove)
- [ScriptGroup.watch](#scriptgroup-watch)
- [SpriteAnimation.fps](#spriteanimation-fps)
- [SpriteAnimation.frame](#spriteanimation-frame)
- [SpriteAnimation.pause](#spriteanimation-pause)
- [SpriteAnimation.play](#spriteanimation-play)
- [SpriteAnimation.playing](#spriteanimation-playing)
- [SpriteAnimation.resume](#spriteanimation-resume)
- [SpriteAnimation.stop](#spriteanimation-stop)
- [SpriteAnimation.update](#spriteanimation-update)
- [SpriteSheet.animation](#spritesheet-animation)
- [SpriteSheet.play](#spritesheet-play)
- [SpriteSheet.sprite](#spritesheet-sprite)
- [StateMachine.add](#statemachine-add)
- [StateMachine.change](#statemachine-change)
- [StateMachine.update](#statemachine-update)
- [StaticInstances.render](#staticinstances-render)
- [StaticInstances.update](#staticinstances-update)
- [SurfaceTransition.render](#surfacetransition-render)
- [SurfaceTransition.toHud](#surfacetransition-tohud)
- [SurfaceTransition.toWorld](#surfacetransition-toworld)
- [TextureSource.textureFormat](#source-textureformat)
- [Timer.cancel](#timer-cancel)
- [Translations.select](#translations-select)
- [tre.actionAxis](#tre-actionaxis)
- [tre.actionContext](#tre-actioncontext)
- [tre.actionDown](#tre-actiondown)
- [tre.actionPressed](#tre-actionpressed)
- [tre.actionReleased](#tre-actionreleased)
- [tre.androidMedia](#tre-androidmedia)
- [tre.appDirectory](#tre-appdirectory)
- [tre.atlas](#tre-atlas)
- [tre.audioInputDevices](#tre-audioinputdevices)
- [tre.audioMixer](#tre-audiomixer)
- [tre.bakeProbes](#tre-bakeprobes)
- [tre.bindAction](#tre-bindaction)
- [tre.bugReport](#tre-bugreport)
- [tre.cacheStats](#tre-cachestats)
- [tre.capabilities](#tre-capabilities)
- [tre.captureFrame](#tre-captureframe)
- [tre.changeScene](#tre-changescene)
- [tre.clamp](#tre-clamp)
- [tre.clearCache](#tre-clearcache)
- [tre.connect](#tre-connect)
- [tre.controllerAxis](#tre-controlleraxis)
- [tre.controllerDown](#tre-controllerdown)
- [tre.controllerPressed](#tre-controllerpressed)
- [tre.controllerRumble](#tre-controllerrumble)
- [tre.controllers](#tre-controllers)
- [tre.controllerSensorData](#tre-controllersensordata)
- [tre.controllerSensors](#tre-controllersensors)
- [tre.createImage](#tre-createimage)
- [tre.createJoint](#tre-createjoint)
- [tre.createLiquidSurface](#tre-createliquidsurface)
- [tre.createNavMesh](#tre-createnavmesh)
- [tre.createParticles](#tre-createparticles)
- [tre.createRagdoll](#tre-createragdoll)
- [tre.createRandom](#tre-createrandom)
- [tre.createRayScene](#tre-createrayscene)
- [tre.createRenderTarget](#tre-createrendertarget)
- [tre.createSurfaceTransition](#tre-createsurfacetransition)
- [tre.createTexture](#tre-createtexture)
- [tre.createUI](#tre-createui)
- [tre.cropImage](#tre-cropimage)
- [tre.debugDraw](#tre-debugdraw)
- [tre.deviceSensors](#tre-devicesensors)
- [tre.exportMedia](#tre-exportmedia)
- [tre.extractProject](#tre-extractproject)
- [tre.findPath](#tre-findpath)
- [tre.getWind2D](#tre-getwind2d)
- [tre.getWind](#tre-getwind)
- [tre.gpuCapabilities](#tre-gpucapabilities)
- [tre.gradualAdd](#tre-gradualadd)
- [tre.hudGroup](#tre-hudgroup)
- [tre.inputMap](#tre-inputmap)
- [tre.interpolateFrames](#tre-interpolateframes)
- [tre.isOffscreen](#tre-isoffscreen)
- [tre.isPaused](#tre-ispaused)
- [tre.lerp](#tre-lerp)
- [tre.loadAsync](#tre-loadasync)
- [tre.loadGame](#tre-loadgame)
- [tre.loadPrefab](#tre-loadprefab)
- [tre.loadScene](#tre-loadscene)
- [tre.loadScripts](#tre-loadscripts)
- [tre.loadSphere](#tre-loadsphere)
- [tre.loadText3D](#tre-loadtext3d)
- [tre.loadTexture](#tre-loadtexture)
- [tre.mouse3D](#tre-mouse3d)
- [tre.mutualTLS](#tre-mutualtls)
- [tre.muxMedia](#tre-muxmedia)
- [tre.noise2D](#tre-noise2d)
- [tre.openAppStorage](#tre-openappstorage)
- [tre.openAudioInput](#tre-openaudioinput)
- [tre.openCameraInput](#tre-opencamerainput)
- [tre.openProject](#tre-openproject)
- [tre.overlapBox](#tre-overlapbox)
- [tre.overlapCone](#tre-overlapcone)
- [tre.overlapSphere](#tre-overlapsphere)
- [tre.own](#tre-own)
- [tre.packProject](#tre-packproject)
- [tre.pause](#tre-pause)
- [tre.pick3D](#tre-pick3d)
- [tre.preload](#tre-preload)
- [tre.profilerReport](#tre-profilerreport)
- [tre.projectInfo](#tre-projectinfo)
- [tre.rawDeltaTime](#tre-rawdeltatime)
- [tre.raycast2D](#tre-raycast2d)
- [tre.raycast](#tre-raycast)
- [tre.raycastBatch](#tre-raycastbatch)
- [tre.raytraceImage](#tre-raytraceimage)
- [tre.rayTracingInfo](#tre-raytracinginfo)
- [tre.rebaseOrigin](#tre-rebaseorigin)
- [tre.recordVideo](#tre-recordvideo)
- [tre.registerScene](#tre-registerscene)
- [tre.remap](#tre-remap)
- [tre.renderVolume](#tre-rendervolume)
- [tre.restart](#tre-restart)
- [tre.restartScene](#tre-restartscene)
- [tre.safeArea](#tre-safearea)
- [tre.saveGame](#tre-savegame)
- [tre.saveImage](#tre-saveimage)
- [tre.saveWave](#tre-savewave)
- [tre.screenshot](#tre-screenshot)
- [tre.sensorData](#tre-sensordata)
- [tre.setCCD](#tre-setccd)
- [tre.setCompatibility](#tre-setcompatibility)
- [tre.setControllerSensor](#tre-setcontrollersensor)
- [tre.setDynamicResolution](#tre-setdynamicresolution)
- [tre.setFrameInterpolation](#tre-setframeinterpolation)
- [tre.setLightCulling](#tre-setlightculling)
- [tre.setLightLimit](#tre-setlightlimit)
- [tre.setMaterialSorting](#tre-setmaterialsorting)
- [tre.setMeshCache](#tre-setmeshcache)
- [tre.setPBR](#tre-setpbr)
- [tre.setPostEffects](#tre-setposteffects)
- [tre.setProfiler](#tre-setprofiler)
- [tre.setRayTracing](#tre-setraytracing)
- [tre.setRayTracingThreads](#tre-setraytracingthreads)
- [tre.setRenderThreads](#tre-setrenderthreads)
- [tre.setScene](#tre-setscene)
- [tre.setSensor](#tre-setsensor)
- [tre.setSoundDistortion](#tre-setsounddistortion)
- [tre.setSoundPitch](#tre-setsoundpitch)
- [tre.setTextureCache](#tre-settexturecache)
- [tre.setUpscaling](#tre-setupscaling)
- [tre.setWind2D](#tre-setwind2d)
- [tre.setWind](#tre-setwind)
- [tre.showProfiler](#tre-showprofiler)
- [tre.smoothstep](#tre-smoothstep)
- [tre.solveIK](#tre-solveik)
- [tre.spriteSheet](#tre-spritesheet)
- [tre.startOffscreen](#tre-startoffscreen)
- [tre.startServer](#tre-startserver)
- [tre.stateMachine](#tre-statemachine)
- [tre.streamWorld](#tre-streamworld)
- [tre.systemInfo](#tre-systeminfo)
- [tre.textureFormats](#tre-textureformats)
- [tre.timer](#tre-timer)
- [tre.timeScale](#tre-timescale)
- [tre.touchGestures](#tre-touchgestures)
- [tre.touchPoints](#tre-touchpoints)
- [tre.translations](#tre-translations)
- [tre.unloadScene](#tre-unloadscene)
- [tre.upscaleTexture](#tre-upscaletexture)
- [tre.vectorCross](#tre-vectorcross)
- [tre.vectorDistance](#tre-vectordistance)
- [tre.vectorDot](#tre-vectordot)
- [tre.vectorLength](#tre-vectorlength)
- [tre.vectorNormalize](#tre-vectornormalize)
- [tre.virtualTexture](#tre-virtualtexture)
- [tre.warmup](#tre-warmup)
- [tre.windowVisible](#tre-windowvisible)
- [VirtualTexture.close](#virtualtexture-close)
- [VirtualTexture.page](#virtualtexture-page)
- [VirtualTexture.render](#virtualtexture-render)
- [WorldStream.close](#worldstream-close)
- [WorldStream.update](#worldstream-update)
