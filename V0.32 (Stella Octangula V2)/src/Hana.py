"""Small orchestration helpers embedded in the extension at build time."""
import math as _math
import random as _random

_timers = []
_scene = None
_cleanup = None
_elapsed = 0.0
# Independent progress readers may outlive a scene reset.
_progress_time = 0.0

# Explicit validation errors in the embedded Python orchestration helpers
# use the same category codes as the native dispatcher. Do not wrap or tag
# errors thrown by callbacks, game objects or Python argument binding.
def _tre_error(error, code):
    error.tre_code = code
    error.add_note(code)
    return error

class Timer:
    def __init__(self, seconds, callback, repeat):
        if not _math.isfinite(seconds) or seconds <= 0 or not callable(callback):
            raise _tre_error(ValueError("TRE timer requires a positive duration and a function"), "TRE-E002")
        self.interval = self.remaining = seconds
        self.callback = callback
        self.repeat = repeat
        self.active = True

    def cancel(self):
        self.active = False
        self.callback = None
        if self in _timers:
            _timers.remove(self)


def timer(seconds, callback, repeat=False):
    item = Timer(seconds, callback, repeat)
    _timers.append(item)
    return item


def gradualAdd(amount, speed):
    """Create a zero-based game-time ramp. Read it with ramp() or add ramp(increment=True)."""
    amount, speed = _finite_number(amount), _finite_number(speed)
    if speed <= 0:
        raise _tre_error(ValueError("TRE gradualAdd requires a positive speed"), "TRE-E002")
    start = _progress_time
    consumed = 0.0

    def read(*, increment=False):
        nonlocal consumed
        distance = max(0.0, _progress_time-start)*speed
        if distance >= abs(amount) or _math.isclose(distance, abs(amount), rel_tol=1e-12):
            value = amount
        else:
            value = _math.copysign(distance, amount)
        if not increment:
            return value
        change = value-consumed
        consumed = value
        return change

    return read


def lerp(start, end, t):
    if isinstance(start, (tuple, list)):
        return tuple(lerp(a,b,t) for a,b in zip(start,end,strict=True))
    return start+(end-start)*t


def _leave():
    global _cleanup, _elapsed
    for item in tuple(_timers):
        item.cancel()
    cleanup, _cleanup = _cleanup, None
    try:
        if cleanup is not None:
            cleanup()
    finally:
        # A cleanup callback can itself register timers, even before raising.
        for item in tuple(_timers):
            item.cancel()
        _close_owned(_owned)
        _elapsed = 0.0
        _camera_shake.reset()
        _cameraShake(0,0)


def setScene(factory):
    global _scene
    if not callable(factory):
        raise _tre_error(TypeError("TRE setScene expects a scene factory"), "TRE-E001")
    _scene = factory
    restartScene()


def restartScene():
    global _cleanup
    if _scene is None:
        raise _tre_error(RuntimeError("TRE register the scene first using setScene()"), "TRE-E003")
    _leave()
    pause(False)
    timeScale(1)
    try:
        _cleanup = _scene()
    except BaseException:
        _leave()
        raise
    if _cleanup is not None and not callable(_cleanup):
        _cleanup = None
        _leave()
        raise _tre_error(TypeError("TRE scene should return a cleanup function or None"), "TRE-E001")


def _afterFrame():
    global _elapsed, _progress_time
    global _input_epoch
    _input_epoch += 1
    for bindings in tuple(_maps):
        if bindings._state:
            window = currentWindow()
            for w,name in tuple(bindings._state):
                if w==window:
                    bindings._sample(name)
    if _profile is not None:
        _profile_update()
    for job in tuple(_loading):
        job._pump()
    dt = deltaTime()
    if not dt:
        return
    _elapsed += dt
    _progress_time += dt
    for item in tuple(_timers):
        item.remaining -= dt
        if item.active and item.remaining <= 0:
            callback = item.callback
            if item.repeat:
                item.remaining = item.interval - ((-item.remaining) % item.interval)
            else:
                item.cancel()
            callback()
            if isPaused():
                return
    _cameraShake(*_camera_shake.sample())


class _Shake:
    def __init__(self):
        self.reset()

    def reset(self):
        self.end = -1
        self.last = -1
        self.offset = (0,0)

    def start(self, intensity, duration, decay):
        if not (_math.isfinite(duration+intensity) and duration > 0 and intensity >= 0):
            raise _tre_error(ValueError("TRE invalid shake"), "TRE-E002")
        self.duration, self.intensity, self.decay = duration, intensity, decay
        self.end = _elapsed + duration
        self.last = -1

    def sample(self):
        if _elapsed >= self.end:
            return (0,0)
        if self.last != _elapsed:
            a = self.intensity*((self.end-_elapsed)/self.duration if self.decay else 1)
            self.offset = (_random.uniform(-a,a), _random.uniform(-a,a))
            self.last = _elapsed
        return self.offset


_camera_shake = _Shake()


def _method(cls):
    def install(f):
        f.__qualname__ = cls.__name__ + "." + f.__name__
        setattr(cls, f.__name__, f)
    return install


@_method(Camera)
def shake(self, intensity=1, duration=.5, decay=True):
    _camera_shake.start(intensity, duration, decay)
    _cameraShake(*_camera_shake.sample())


@_method(Camera)
def forward(self):
    return self.axes()[2]


@_method(Camera)
def right(self):
    return self.axes()[0]


@_method(Camera)
def up(self):
    return self.axes()[1]


@_method(Camera)
def distanceTo(self, target):
    return _math.dist(self.pos(),target.pos() if isinstance(target, Model) else target)


def _projection(cam):
    width,height = resolution()
    return width/2,height/2,height*.5*cam.zoom()/_math.tan(_math.radians(cam.fov()/2))


def _projection_origin(cam, shake):
    x,y,z = cam.pos()
    if shake:
        dx,dy = _viewOffset()
        x += dx
        y += dy
    return x,y,z


@_method(Camera)
def worldToScreen(self, position, *, shake=True):
    x,y,f = _projection(self)
    diff = tuple(a-b for a,b in zip(position,_projection_origin(self, shake),strict=True))
    u,v,d = (sum(a*b for a,b in zip(axis,diff)) for axis in self.axes())
    return (x+u*f/d,y-v*f/d,d) if d>0 else None


@_method(Camera)
def screenToWorld(self, position, depth, *, shake=True):
    x,y,f = _projection(self)
    a,b = position
    r,u,v = self.axes()
    return tuple(c+depth*(i*(a-x)/f+j*(y-b)/f+k) for c,i,j,k in zip(_projection_origin(self, shake),r,u,v))


@_method(Model)
def lookAt(self, target):
    self._face(target.pos() if isinstance(target,(Camera,Model)) else target)


@_method(Model)
def addLOD(self, distance, model):
    self._addLOD(distance, model if isinstance(model,Model) else loadModel(model))


class HudGroup:
    def __init__(self, items):
        self.items = list(items)
        self.x = self.y = 0
        self._shake = _Shake()

    def move(self, x, y):
        self.x += x
        self.y += y

    def shake(self, intensity=20, duration=.5, decay=True):
        self._shake.start(intensity,duration,decay)

    def render(self):
        dx,dy = self._shake.sample()
        _renderGroup(self.items,self.x+dx,self.y+dy)


def hudGroup(items):
    return HudGroup(items)


class _Lighting:
    def direction(self,x,y,z):
        _light("direction",(x,y,z))

    def sunColor(self, rgb):
        _light("sun", rgb)

    def skyColor(self, rgb):
        _light("sky", rgb)

    def groundColor(self, rgb):
        _light("ground", rgb)

    def exposure(self, value):
        _light("exposure", (value,0,0))

    def shadows(self, on):
        _light("shadows", (int(bool(on)),0,0))

    def shadowStrength(self, value):
        _light("strength", (value,0,0))

    def shininess(self, value):
        _light("shininess", (value,0,0))

    def intensity(self,value):
        _light("intensity",(value,0,0))

    def ambient(self,value):
        _light("ambient",(value,0,0))

    def indirect(self,value):
        _light("indirect",(value,0,0))

    def specular(self,value):
        _light("specular",(value,0,0))

    def fromModel(self, source, target=(0,0,0)):
        center = target.pos() if isinstance(target,(Model,Camera)) else target
        self.direction(*(a-b for a,b in zip(source.pos(),center,strict=True)))


class _Defaults:
    def smooth(self,on):
        setSmoothing(on)

    def castShadow(self,on):
        _defaultCast(on)

    def transparent(self,on):
        _defaultAlpha(on)


defaults = _Defaults()
lighting = _Lighting()


class Atlas:
    def __init__(self, image, columns, rows, padding=0):
        if columns < 1 or rows < 1:
            raise _tre_error(ValueError("TRE atlas needs positive grid dimensions"), "TRE-E002")
        self.source = loadHud(image)
        self.columns,self.rows = columns,rows
        w,h = self.source.size()
        if type(padding) is not int or padding<0 or (padding and 2*padding>=min(w/columns,h/rows)):
            raise ValueError("Padding must leave a nonempty sprite")
        self.padding = padding

    def sprite(self, index, pos=(0,0), size=None):
        if not 0 <= index < self.columns*self.rows:
            raise _tre_error(IndexError("TRE tile outside atlas"), "TRE-E004")
        h = self.source._sprite()
        x,y = index % self.columns,index // self.columns
        w,height = self.source.size()
        dx,dy = (self.padding/w,self.padding/height) if self.padding else (0,0)
        h.region(x/self.columns+dx,y/self.rows+dy,1/self.columns-2*dx,1/self.rows-2*dy)
        h.size(size or (w/self.columns-2*self.padding,height/self.rows-2*self.padding))
        h.pos(pos)
        h.layer("hud")
        return h


def atlas(image, columns, rows, *, padding=0):
    return Atlas(image,columns,rows,padding)


def createParticles(image="square", count=100, mode="2D", size=None, seed=1, layer=None, additive=False):
    if mode=="2D":
        template=loadHud(image, size=size)
        template.layer(layer or "background")
    elif mode=="3D":
        if isinstance(image,Model):
            template=image.clone()
            if size is not None:
                template.scale(size)
        elif image in ("square","plane","cube","sphere"):
            template=loadModel("plane" if image=="square" else image,scale=size or 1)
        else:
            template=loadModel("",image,scale=size or 1)
        template.layer(layer or "world")
        template.billboard(True)
        template.lighting(False)
        template.castShadow(False)
        template.alphaMode("additive" if additive else "blend")
    else:
        raise _tre_error(ValueError("TRE particle mode must be 2D or 3D"), "TRE-E002")
    return _particles(template,count,seed)


_workers = None


class AssetTask:
    def __init__(self, future, loader, path, options):
        self._future = future
        self._load = loader
        self._path = path
        self._options = options
        self._asset = None

    def ready(self):
        return self._future.done()

    def result(self):
        if not _graphicsThread():
            raise _tre_error(RuntimeError("TRE call result() on the thread that created the window"), "TRE-E003")
        if self._asset is None:
            self._future.result()
            self._asset = self._load(self._path, **self._options)
        return self._asset


def loadAsync(kind, path, *, size=None, pos=None, texture=None, options=None):
    global _workers
    import sys
    if sys.platform == "emscripten":
        raise _tre_error(RuntimeError("TRE WebGL loadAsync() cannot start OS threads; load assets synchronously between frames."), "TRE-E003")
    import os
    from concurrent.futures import ThreadPoolExecutor
    options=dict(options or {})
    if size is not None:
        options["scale" if kind=="model" else "size"]=size
    if pos is not None:
        options["pos"]=pos
    if texture is not None:
        options["texture"]=texture
    if kind not in ("model","image","texture","font","sound"):
        raise _tre_error(ValueError("TRE expected model, image, texture, font or sound"), "TRE-E002")
    if not _graphicsThread():
        raise _tre_error(RuntimeError("TRE start the window before loading assets"), "TRE-E003")
    if _workers is None:
        _workers = ThreadPoolExecutor(max_workers=4,thread_name_prefix="tre-asset")
    path = os.path.abspath(path)
    loader = dict(model=loadModel,image=loadHud,texture=loadTexture,font=loadFont,sound=loadSound)[kind]
    variant = dict(model=int(not options.get("texture")),image=_textureLimit(),texture=_textureLimit(),
                   font=options.get("size",24),sound=0)[kind]
    return AssetTask(_workers.submit(_preload,kind,path,variant), loader, path, options)


def _shutdown():
    global _workers, _scene, _cleanup
    try:
        _leave()
    finally:
        _scene = _cleanup = None
        _scene_registry.clear()
        _global_actions.clear()
        setProfiler(False)
        try:
            try:
                _close_owned(_persistent)
            finally:
                _close_camera_inputs()
        finally:
            workers, _workers = _workers, None
            if workers is not None:
                workers.shutdown(wait=True, cancel_futures=True)


def loadSphere(texture="", pos=(0,0,0), radius=.5, segments=48, rings=24, *,
               latitude=(-90,90), longitude=(-180,180), smoothNormals=True, inside=False,
               scale=1, rotation=(0,0,0), color=(255,255,255), transparent=None, lit=True):
    return loadModel("sphere",texture,pos,scale,rotation,transparent,color,lit=lit,
                     radius=radius,segments=segments,rings=rings,latitude=latitude,
                     longitude=longitude,smoothNormals=smoothNormals,inside=inside)


class SpriteSheet:
    """One cached atlas. Frame indices run left to right from the top row."""

    def __init__(self, image, columns, rows, margin=0, spacing=0):
        import operator
        self.texture = image if isinstance(image, TextureSource) else loadTexture(image)
        if type(self.texture) is not TextureSource:
            raise _tre_error(TypeError("TRE spriteSheet expects a still image or loadTexture() handle"), "TRE-E001")
        self.grid = tuple(map(operator.index, (columns, rows, margin, spacing)))
        cols, rows, margin, spacing = self.grid
        if margin < 0 or spacing < 0:
            raise _tre_error(ValueError("TRE negative margin or spacing"), "TRE-E002")
        for size, count in zip(self.texture.size(), (cols, rows)):
            inner = size - 2*margin - (count-1)*spacing
            if count < 1 or inner < count or inner % count:
                raise _tre_error(ValueError("TRE sprite sheet dimensions must fit the grid exactly"), "TRE-E002")
        self.count = cols*rows

    def animation(self, frames=None, fps=12, loop=True, autoplay=True):
        sequence = list(range(self.count) if frames is None else frames)
        return _sheetAnimation(self.texture, *self.grid, sequence, fps, loop, autoplay)

    def sprite(self, index, pos=(0,0), size=None):
        return loadHud(self.animation([index], autoplay=False), pos, size, smooth=False)

    def play(self, target, frames=None, fps=12, loop=True):
        clip = self.animation(frames, fps, loop)
        target.texture(clip)
        return clip


def spriteSheet(image, columns, rows, margin=0, spacing=0):
    return SpriteSheet(image, columns, rows, margin, spacing)


def _game_path(path):
    import os
    import pathlib
    try:
        path = os.fspath(path)
    except TypeError as error:
        raise _tre_error(TypeError("TRE saveGame/loadGame needs a text file path"), "TRE-E001") from error
    if not isinstance(path, str):
        raise _tre_error(TypeError("TRE saveGame/loadGame needs a text file path"), "TRE-E001")
    path = pathlib.Path(path)
    if path.suffix.lower() not in (".json", ".txt"):
        raise _tre_error(ValueError("TRE saveGame/loadGame supports .json and .txt"), "TRE-E002")
    return path


def _unique_game_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("TRE duplicate JSON save key: " + repr(key))
        result[key] = value
    return result


def saveGame(path, data):
    """Atomically save JSON-serializable game data or UTF-8 text at path."""
    import json
    import os
    import tempfile
    path = _game_path(path)
    if path.suffix.lower() == ".json":
        try:
            text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
            # Check the actual encoded names at every depth, including
            # numeric, boolean and None keys converted to strings by JSON.
            json.loads(text, object_pairs_hook=_unique_game_keys)
        except TypeError as error:
            raise _tre_error(error, "TRE-E001")
        except (ValueError, OverflowError) as error:
            raise _tre_error(error, "TRE-E002" if isinstance(error, ValueError) else "TRE-E005")
    else:
        if not isinstance(data, str):
            raise _tre_error(TypeError("TRE .txt save data must be a string"), "TRE-E001")
        text = data

    # Serialize and write completely before touching an existing save.
    # A sibling temporary file makes replacement atomic on ordinary local
    # filesystems. No implicit directory creation or second copy is needed.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=path.parent, prefix=".tre-save-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    except UnicodeError as error:
        raise _tre_error(error, "TRE-E002")
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                # Retain the original write/replace failure.
                pass


def loadGame(path):
    """Read a JSON game save or return the exact UTF-8 text of a TXT save."""
    import json
    path = _game_path(path)
    try:
        with path.open("r", encoding="utf-8", newline="") as stream:
            if path.suffix.lower() == ".txt":
                return stream.read()
            def invalid_constant(value):
                raise ValueError("TRE non-finite JSON value: " + value)
            def finite_float(value):
                number = float(value)
                return number if _math.isfinite(number) else invalid_constant(value)
            return json.load(stream, parse_constant=invalid_constant, parse_float=finite_float,
                             object_pairs_hook=_unique_game_keys)
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    except (ValueError, UnicodeError) as error:
        raise _tre_error(error, "TRE-E002")


# Stable, independent simulation RNG based on SplitMix64. All arithmetic is
# explicitly 64-bit, independent of Python's global random state and hash seed.
_rng_mask = (1 << 64) - 1
_rng_step = 0x9E3779B97F4A7C15


def _rng_mix(value):
    value = (value ^ (value >> 30)) * 0xBF58476D1CE4E5B9 & _rng_mask
    value = (value ^ (value >> 27)) * 0x94D049BB133111EB & _rng_mask
    return value ^ (value >> 31)


def _int_value(value):
    import operator
    try:
        if isinstance(value, bool):
            raise TypeError
        return operator.index(value)
    except TypeError as error:
        raise _tre_error(TypeError("TRE expected an integer"), "TRE-E001") from error


def _finite_number(value):
    if isinstance(value, (bool, str, bytes)):
        raise _tre_error(TypeError("TRE expected a finite real number"), "TRE-E001")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise _tre_error(TypeError("TRE expected a finite real number"), "TRE-E001") from error
    except OverflowError as error:
        raise _tre_error(error, "TRE-E005")
    if not _math.isfinite(number):
        raise _tre_error(ValueError("TRE expected a finite real number"), "TRE-E002")
    return number


def _finite_result(number):
    if not _math.isfinite(number):
        raise _tre_error(OverflowError("TRE math result is not finite"), "TRE-E005")
    return number


class RandomStream:
    """Independent deterministic RNG; intended for games, not cryptography."""

    def __init__(self, seed=0):
        self._state = _int_value(seed) & _rng_mask

    def _next64(self):
        self._state = (self._state + _rng_step) & _rng_mask
        return _rng_mix(self._state)

    def random(self):
        return (self._next64() >> 11) / (1 << 53)

    def randint(self, minimum, maximum):
        lo, hi = _int_value(minimum), _int_value(maximum)
        count = hi - lo + 1
        if count < 1:
            raise _tre_error(ValueError("TRE random range is reversed"), "TRE-E002")
        if count == 1:
            return lo
        bits = (count - 1).bit_length()
        while True:
            value = 0
            for shift in range(0, bits, 64):
                value |= self._next64() << shift
            value &= (1 << bits) - 1
            if value < count:
                return lo + value

    def uniform(self, minimum, maximum):
        lo, hi = _finite_number(minimum), _finite_number(maximum)
        if lo > hi:
            raise _tre_error(ValueError("TRE random range is reversed"), "TRE-E002")
        t = self.random()
        return min(hi, max(lo, (1-t)*lo + t*hi))

    def choice(self, items):
        if not isinstance(items, (tuple, list, str, bytes, range)):
            raise _tre_error(TypeError("TRE choice expects a sequence"), "TRE-E001")
        if len(items) == 0:
            raise _tre_error(IndexError("TRE cannot pick from an empty sequence"), "TRE-E004")
        return items[self.randint(0, len(items)-1)]

    def shuffle(self, items):
        if not isinstance(items, (tuple, list, str, bytes, range)):
            raise _tre_error(TypeError("TRE shuffle expects a sequence"), "TRE-E001")
        result = list(items)
        for i in range(len(result)-1, 0, -1):
            j = self.randint(0, i)
            result[i], result[j] = result[j], result[i]
        return result

    def state(self):
        """A versioned JSON-safe state token for resuming the stream."""
        return f"TRE-RNG1:{self._state:016x}"

    def restore(self, state):
        if not isinstance(state, str):
            raise _tre_error(TypeError("TRE expected a random state string"), "TRE-E001")
        if (not state.startswith("TRE-RNG1:") or len(state) != 25
                or any(c not in "0123456789abcdef" for c in state[9:])):
            raise _tre_error(ValueError("TRE invalid random state"), "TRE-E002")
        self._state = int(state[9:], 16)


def createRandom(seed=0):
    """Create a random stream that does not change Python's own RNG."""
    return RandomStream(seed)


def _vector(value):
    if not isinstance(value, (tuple, list)) or len(value) not in (2, 3, 4):
        raise _tre_error(TypeError("TRE expected a 2D, 3D or 4D vector"), "TRE-E001")
    return tuple(_finite_number(x) for x in value)


def _vector_pair(a, b):
    a, b = _vector(a), _vector(b)
    if len(a) != len(b):
        raise _tre_error(ValueError("TRE vector dimensions must match"), "TRE-E002")
    return a, b


def vectorDot(a, b):
    a, b = _vector_pair(a, b)
    try:
        return _finite_result(_math.fsum(_finite_result(x*y) for x, y in zip(a, b)))
    except OverflowError as error:
        if getattr(error, "tre_code", None):
            raise
        raise _tre_error(error, "TRE-E005")


def vectorCross(a, b):
    a, b = _vector_pair(a, b)
    if len(a) != 3:
        raise _tre_error(ValueError("TRE cross product expects two 3D vectors"), "TRE-E002")
    x, y, z = a
    u, v, w = b
    return tuple(_finite_result(c) for c in (y*w-z*v, z*u-x*w, x*v-y*u))


def vectorLength(value):
    return _finite_result(_math.hypot(*_vector(value)))


def vectorNormalize(value):
    value = _vector(value)
    scale = max(map(abs, value))
    if scale == 0:
        raise _tre_error(ValueError("TRE cannot normalize a zero vector"), "TRE-E002")
    scaled = tuple(x/scale for x in value)
    norm = _math.hypot(*scaled)
    return tuple(x/norm for x in scaled)


def vectorDistance(a, b):
    a, b = _vector_pair(a, b)
    return _finite_result(_math.hypot(*(x-y for x,y in zip(a,b))))


def clamp(value, minimum, maximum):
    value, lo, hi = map(_finite_number, (value, minimum, maximum))
    if lo > hi:
        raise _tre_error(ValueError("TRE clamp range is reversed"), "TRE-E002")
    return min(hi, max(lo, value))


def _interval_t(value, lo, hi):
    if lo == hi:
        raise _tre_error(ValueError("TRE interval endpoints must differ"), "TRE-E002")
    # Scale the subtraction to avoid overflowing when an interval crosses
    # zero at very large finite magnitudes.
    width = hi-lo
    if not _math.isfinite(width):
        scale = max(abs(lo), abs(hi))
        return (value/scale-lo/scale)/(hi/scale-lo/scale)
    difference = value-lo
    if not _math.isfinite(difference):
        return value/width-lo/width
    return difference/width


def smoothstep(edge0, edge1, value):
    lo, hi, value = map(_finite_number, (edge0, edge1, value))
    if lo >= hi:
        raise _tre_error(ValueError("TRE smoothstep requires an increasing interval"), "TRE-E002")
    if value <= lo:
        return 0.0
    if value >= hi:
        return 1.0
    t = _interval_t(value, lo, hi)
    return t*t*(3-2*t)


def remap(value, inputMin, inputMax, outputMin, outputMax):
    value, lo, hi, out_lo, out_hi = map(_finite_number,
        (value, inputMin, inputMax, outputMin, outputMax))
    t = _interval_t(value, lo, hi)
    if t == 0:
        return out_lo
    if t == 1:
        return out_hi
    return _finite_result((1-t)*out_lo + t*out_hi)


def noise2D(x, y, seed=0):
    """Continuous seeded 2D value noise in [0,1], with no RNG mutation."""
    x, y = _finite_number(x), _finite_number(y)
    seed = _int_value(seed) & _rng_mask
    ix, iy = _math.floor(x), _math.floor(y)
    fx, fy = x-ix, y-iy
    # Quintic smoothing gives zero first and second derivatives at cell edges.
    def fade(t):
        return t*t*t*(t*(t*6-15)+10)
    def corner(a, b):
        h = _rng_mix(seed ^ _rng_mix(a & _rng_mask)
                     ^ _rng_mix((b+_rng_step) & _rng_mask))
        return (h >> 11) / (1 << 53)
    u, v = fade(fx), fade(fy)
    bottom = lerp(corner(ix,iy), corner(ix+1,iy), u)
    top = lerp(corner(ix,iy+1), corner(ix+1,iy+1), u)
    return lerp(bottom, top, v)


def bugReport(path=None, *, description="", error=None, includeErrorText=False):
    """Return a local diagnostic snapshot; optionally save it as JSON."""
    import platform
    import re
    if not isinstance(description, str) or (error is not None and not isinstance(error, BaseException)):
        raise _tre_error(TypeError("TRE bugReport expects a description and optional exception"), "TRE-E001")
    if not isinstance(includeErrorText, bool):
        raise _tre_error(TypeError("TRE includeErrorText must be a bool"), "TRE-E001")
    report = {
        "schema": 1,
        "engine": dict(_versions()),
        "python": platform.python_version(),
        "system": platform.system(),
        "architecture": platform.machine(),
        "description": description,
        "running": running(),
    }
    if report["running"]:
        report["windowSize"] = list(windowSize())
        report["resolution"] = list(resolution())
        report["renderStats"] = {
            key: value for key, value in renderStats().items()
            if type(value) in (int, float) and _math.isfinite(value)
        }
    if error is not None:
        code = getattr(error, "tre_code", None)
        report["error"] = {"type": type(error).__name__,
                           "code": code if isinstance(code, str) and re.fullmatch(r"TRE-E[0-9]{3}", code) else None}
        if includeErrorText:
            report["error"]["message"] = str(error)
    if path is not None:
        path = _game_path(path)
        if path.suffix.lower() != ".json":
            raise _tre_error(ValueError("TRE bugReport writes a .json file"), "TRE-E002")
        saveGame(path, report)
        # Return JSON-compatible lists for identical in-memory/file snapshots.
    import json
    return json.loads(json.dumps(report, allow_nan=False))


def _export_image_path(path):
    import os
    import pathlib
    try:
        path = os.fspath(path)
    except TypeError as error:
        raise _tre_error(TypeError("TRE image export expects a text path"), "TRE-E001") from error
    if not isinstance(path, str):
        raise _tre_error(TypeError("TRE image export expects a text path"), "TRE-E001")
    path = pathlib.Path(path)
    if path.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        raise _tre_error(ValueError("TRE image export supports .png, .jpg and .jpeg"), "TRE-E002")
    return path


def _rgba_arguments(width, height, rgba, quality):
    width, height, quality = map(_int_value, (width, height, quality))
    if (width <= 0 or height <= 0 or width > 16384 or height > 16384
            or width * height > 8192**2 or not 1 <= quality <= 100):
        raise _tre_error(ValueError("TRE invalid image dimensions or JPEG quality (1..100)"), "TRE-E002")
    if not isinstance(rgba, bytes):
        raise _tre_error(TypeError("TRE image export expects RGBA bytes"), "TRE-E001")
    if len(rgba) != width*height*4:
        raise _tre_error(ValueError("TRE expected width*height*4 RGBA bytes (top row first)"), "TRE-E002")
    return width, height, quality


def _write_png(stream, width, height, rgba):
    import struct
    import zlib
    def chunk(kind, data):
        stream.write(struct.pack(">I", len(data)))
        stream.write(kind)
        stream.write(data)
        stream.write(struct.pack(">I", zlib.crc32(data, zlib.crc32(kind))))
    stream.write(b"\x89PNG\r\n\x1a\n")
    chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    compressor = zlib.compressobj(6)
    stride = width*4
    view = memoryview(rgba)
    # PNG filter 0, streamed row by row. No giant intermediate raw image.
    for y in range(height):
        data = compressor.compress(b"\0") + compressor.compress(view[y*stride:(y+1)*stride])
        if data:
            chunk(b"IDAT", data)
    data = compressor.flush()
    if data:
        chunk(b"IDAT", data)
    chunk(b"IEND", b"")


def saveImage(path, width, height, rgba, *, quality=90):
    """Save top-down, straight RGBA bytes as PNG or RGB JPEG (quality 1..100)."""
    import os
    import tempfile
    path = _export_image_path(path)
    width, height, quality = _rgba_arguments(width, height, rgba, quality)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, prefix=".tre-image-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            if path.suffix.lower() == ".png":
                _write_png(stream, width, height, rgba)
            else:
                stream.write(_encodeJpeg(width, height, rgba, quality))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def screenshot(path, *, quality=90):
    """Export the active TRE render view at internal resolution, before flip()."""
    path = _export_image_path(path)
    quality = _int_value(quality)
    if not 1 <= quality <= 100:
        raise _tre_error(ValueError("TRE JPEG quality must be 1..100"), "TRE-E002")
    width, height, rgba = captureFrame()
    saveImage(path, width, height, rgba, quality=quality)


# Offline editing: only explicit local media files, never URLs/playlists or
# implicit capture devices. Force known demuxers instead of autodetection.
_media_inputs = {
    ".wav": "wav", ".mp3": "mp3", ".flac": "flac", ".ogg": "ogg",
    ".opus": "ogg", ".m4a": "mov", ".mp4": "mov", ".mov": "mov",
    ".mkv": "matroska", ".webm": "matroska",
}
_media_outputs = {
    ".wav": ("wav", None, "pcm_s16le"),
    ".mp3": ("mp3", None, "libmp3lame"),
    ".flac": ("flac", None, "flac"),
    ".ogg": ("ogg", None, "libvorbis"),
    ".opus": ("ogg", None, "libopus"),
    ".m4a": ("ipod", None, "aac"),
    ".mp4": ("mp4", "mpeg4", "aac"),
    ".mov": ("mov", "mpeg4", "aac"),
    ".mkv": ("matroska", "mpeg4", "aac"),
    ".webm": ("webm", "libvpx-vp9", "libopus"),
}


def _media_path(value):
    import os
    from pathlib import Path
    try:
        value = os.fspath(value)
    except TypeError as error:
        raise _tre_error(TypeError("TRE media requires a text path"), "TRE-E001") from error
    if not isinstance(value, str):
        raise _tre_error(TypeError("TRE media requires a text path"), "TRE-E001")
    if not value or "\0" in value or "://" in value or value.startswith(("//", "\\\\")):
        raise _tre_error(ValueError("TRE media requires a local file path"), "TRE-E002")
    return Path(os.path.abspath(value))


def _media_number(value, name, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _tre_error(TypeError("TRE " + name + " must be a number"), "TRE-E001")
    if not lo <= value <= hi:
        raise _tre_error(ValueError(f"TRE {name} must be in [{lo}, {hi}]"), "TRE-E002")
    return float(value)


def _media_dims(value, name, count):
    if not isinstance(value, (list, tuple)) or len(value) != count or any(type(v) is not int for v in value):
        raise _tre_error(TypeError(f"TRE {name} requires {count} integer values"), "TRE-E001")
    return tuple(value)


def _media_tool(name):
    import sys
    if sys.platform == "emscripten":
        raise _tre_error(RuntimeError("TRE WebGL media processing requires a browser backend; FFmpeg subprocess is unavailable."), "TRE-E003")
    if sys.platform == "android":
        raise _tre_error(RuntimeError("TRE Android does not yet have a native video decoder/encoder backend."), "TRE-E003")
    import shutil
    exe = shutil.which(name)
    if exe is None:
        raise _tre_error(RuntimeError("TRE could not find " + name + "; install FFmpeg and add it to PATH."),
                         "TRE-E003")
    return exe


def _windows_media_run(args, timeout, stdout, stderr):
    """Wait for the entire owned Windows process tree, not just a shim."""
    import subprocess
    import time
    process,job=_spawn_media_process(args,stdout,stderr)
    deadline=time.monotonic()+timeout
    try:
        # Output is a temporary file rather than PIPE. Even a shim that exits
        # before its child cannot deadlock communicate() or publish an output
        # that a still-running descendant continues writing.
        while job.active():
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise subprocess.TimeoutExpired(args,timeout)
            time.sleep(min(.02,remaining))
        return process.wait(timeout=1)
    finally:
        # On timeout or error this kills every owned descendant. On success
        # the job is empty, but close its handle just the same.
        job.terminate()
        process.wait(timeout=2)


def _media_command(args, timeout, capture=False):
    import subprocess
    import sys
    import tempfile
    try:
        with tempfile.TemporaryFile() as errors:
            if sys.platform=="win32":
                with tempfile.TemporaryFile() as output:
                    status=_windows_media_run(args,timeout,output if capture else subprocess.DEVNULL,errors)
                    output.seek(0)
                    data=output.read() if capture and status==0 else None
            else:
                result = subprocess.run(args, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                                        stderr=errors, timeout=timeout, shell=False,
                                        creationflags=0)
                status,data=result.returncode,result.stdout
            if status:
                errors.seek(0)
                reason = errors.read(4096).decode("utf-8", errors="replace").strip()
                raise _tre_error(RuntimeError("TRE media command failed: " + reason), "TRE-E003")
            return data if capture else None
    except subprocess.TimeoutExpired as error:
        raise _tre_error(TimeoutError("TRE media command timed out"), "TRE-E011") from error
    except OSError as error:
        raise _tre_error(error, "TRE-E011")


def _media_probe(source, demuxer, timeout):
    import json
    data = _media_command([_media_tool("ffprobe"), "-v", "error",
                           "-protocol_whitelist", "file,pipe", "-f", demuxer,
                           "-show_entries", "format=duration:stream=index,codec_type,width,height:stream_disposition=attached_pic",
                           "-of", "json", "-i", str(source)], min(timeout, 15), True)
    try:
        info = json.loads(data)
        duration = float(info["format"]["duration"])
        if not _math.isfinite(duration) or not 0 < duration <= 86400:
            raise ValueError("duration")
        streams = info["streams"]
        video = next((s for s in streams if s.get("codec_type") == "video"
                      and not s.get("disposition", {}).get("attached_pic")), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        return duration, video, audio
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise _tre_error(RuntimeError("TRE requires finite local media with duration up to 24 hours"),
                         "TRE-E003") from error


def exportMedia(source, destination, *, start=0, end=None, pitch=1, volume=1,
                size=None, crop=None, overwrite=False, timeout=120):
    """Edit/export a local audio/video file synchronously using optional FFmpeg.

    start/end are seconds on the source timeline. pitch is a ratio in [.5, 2]
    (tempo approximately preserved); volume is linear gain in [0, 4].
    crop=(left, top, width, height), then size=(width, height) for video;
    output video uses even dimensions. An audio destination discards video.
    Returns the absolute output path; never modifies source or downloads tools.
    """
    import os
    import tempfile
    source, destination = _media_path(source), _media_path(destination)
    if type(overwrite) is not bool:
        raise _tre_error(TypeError("TRE overwrite must be a bool"), "TRE-E001")
    start = _media_number(start, "start", 0, 86400)
    pitch = _media_number(pitch, "pitch", .5, 2)
    volume = _media_number(volume, "volume", 0, 4)
    timeout = _media_number(timeout, "timeout", 1, 600)
    if end is not None:
        end = _media_number(end, "end", 0, 86400)
        if end <= start:
            raise _tre_error(ValueError("TRE end must follow start"), "TRE-E002")
    demuxer = _media_inputs.get(source.suffix.lower())
    output = _media_outputs.get(destination.suffix.lower())
    if demuxer is None or output is None:
        raise _tre_error(ValueError("TRE unsupported media extension"), "TRE-E002")
    muxer, video_codec, audio_codec = output
    try:
        if not source.is_file():
            raise FileNotFoundError(str(source))
        if destination.is_symlink():
            raise ValueError("TRE destination cannot be a symlink")
        if source == destination or (destination.exists() and source.samefile(destination)):
            raise ValueError("TRE cannot overwrite the input media")
        if destination.exists() and not overwrite:
            raise FileExistsError(str(destination))
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    except ValueError as error:
        raise _tre_error(error, "TRE-E002")
    duration, video, audio = _media_probe(source, demuxer, timeout)
    if start >= duration or (end is not None and end > duration + .001):
        raise _tre_error(ValueError("TRE edit range exceeds source duration"), "TRE-E002")
    if not video_codec and (crop is not None or size is not None):
        raise _tre_error(ValueError("TRE crop/size require a video destination"), "TRE-E002")
    if video_codec and video is None:
        raise _tre_error(ValueError("TRE video destination requires a visual track"), "TRE-E002")
    if audio is None and (not video_codec or pitch != 1 or volume != 1):
        raise _tre_error(ValueError("TRE audio export/effects require an audio track"), "TRE-E002")
    filters = []
    if video_codec:
        width, height = video.get("width", 0), video.get("height", 0)
        if not 1 <= width <= 8192 or not 1 <= height <= 8192:
            raise _tre_error(ValueError("TRE video dimensions must be in 1..8192"), "TRE-E002")
        if crop is not None:
            x, y, w, h = _media_dims(crop, "crop", 4)
            if min(x,y) < 0 or w < 2 or h < 2 or x+w > width or y+h > height:
                raise _tre_error(ValueError("TRE crop must be inside the source video"), "TRE-E002")
            filters.append(f"crop={w}:{h}:{x}:{y}:exact=1")
            width, height = w,h
        if size is not None:
            width,height = _media_dims(size,"size",2)
            filters.append(f"scale={width}:{height}")
        if any(v < 2 or v > 8192 or v % 2 for v in (width,height)):
            raise _tre_error(ValueError("TRE output video dimensions must be even and in 2..8192"),
                             "TRE-E002")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".tre-media-", suffix=destination.suffix,
                                         dir=destination.parent, delete=False) as stream:
            temporary = stream.name
        # All options are constructed from whitelisted formats and validated numbers.
        args = [_media_tool("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-y",
                "-protocol_whitelist", "file,pipe", "-filter_threads", "1", "-threads", "2",
                "-f", demuxer, "-ss", format(start,".9f"), "-noautorotate", "-i", str(source),
                "-t", format((min(end,duration) if end is not None else duration)-start,".9f"),
                "-map_metadata", "-1", "-map_chapters", "-1"]
        if video_codec:
            args += ["-map", f"0:{video['index']}", "-c:v", video_codec, "-pix_fmt", "yuv420p",
                     "-threads:v", "2"]
            if video_codec == "mpeg4":
                args += ["-q:v", "3"]
            if filters:
                args += ["-vf", ",".join(filters)]
        else:
            args += ["-vn"]
        if audio is not None:
            args += ["-map", f"0:{audio['index']}", "-c:a", audio_codec]
            sound = []
            if pitch != 1:
                sound += ["aresample=48000", f"asetrate={round(48000*pitch)}",
                          "aresample=48000", f"atempo={1/pitch}"]
            if volume != 1:
                sound += [f"volume={volume}"]
            if sound:
                args += ["-af", ",".join(sound)]
        else:
            args += ["-an"]
        args += ["-sn", "-dn", "-f", muxer, temporary]
        _media_command(args, timeout)
        # Validate output before publishing; no partial result at destination.
        _, converted_video, converted_audio = _media_probe(temporary, _media_inputs[destination.suffix.lower()], timeout)
        if (video_codec and converted_video is None) or (audio is not None and converted_audio is None):
            raise _tre_error(RuntimeError("TRE media export produced an incomplete result"), "TRE-E003")
        if overwrite:
            os.replace(temporary, destination)
        else:
            # Atomically publish without replacing an output created concurrently.
            os.link(temporary, destination)
            os.unlink(temporary)
        temporary = None
        return str(destination)
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def cropImage(width, height, rgba, x, y, cropWidth, cropHeight):
    """Copy a top-down RGBA rectangle; return (width, height, bytes)."""
    width, height, _ = _rgba_arguments(width, height, rgba, 90)
    x, y, cropWidth, cropHeight = map(_int_value, (x, y, cropWidth, cropHeight))
    if (x < 0 or y < 0 or cropWidth <= 0 or cropHeight <= 0
            or x+cropWidth > width or y+cropHeight > height):
        raise _tre_error(ValueError("TRE crop must be entirely inside the source image"), "TRE-E002")
    if (x,y,cropWidth,cropHeight) == (0,0,width,height):
        # Bytes are immutable; a full-image crop needs no new allocation.
        return width,height,rgba
    stride, row = width*4, cropWidth*4
    view = memoryview(rgba)
    result = b"".join(view[j*stride+x*4:j*stride+x*4+row]
                      for j in range(y,y+cropHeight))
    return cropWidth,cropHeight,result


def saveWave(path, pcm, *, sampleRate=44100, channels=1, sampleWidth=2):
    """Save caller-supplied interleaved PCM bytes as a local integer PCM WAV."""
    import os
    import struct
    import tempfile

    path = _media_path(path)
    if path.suffix.lower() != ".wav" or path.is_symlink():
        raise _tre_error(ValueError("TRE saveWave expects a .wav file, not a symlink"), "TRE-E002")
    if not isinstance(pcm, bytes):
        raise _tre_error(TypeError("TRE saveWave expects PCM bytes"), "TRE-E001")
    sampleRate, channels, sampleWidth = map(_int_value, (sampleRate, channels, sampleWidth))
    if not 1000 <= sampleRate <= 384000 or channels not in (1,2) or sampleWidth not in (1,2,3,4):
        raise _tre_error(ValueError("TRE WAV expects 1000..384000 Hz, 1 or 2 channels and 1..4 bytes per sample"),
                         "TRE-E002")
    block = channels*sampleWidth
    size = len(pcm)
    padding = size & 1
    # Match the file and decoded-memory limits of the engine sound decoder.
    if (not size or size % block or size+44+padding > 128*1024*1024
            or size//sampleWidth > (256*1024*1024)//4):
        raise _tre_error(ValueError("TRE PCM must contain complete frames within the sound size limit"),
                         "TRE-E002")

    # Write RIFF explicitly: sample bytes are caller-supplied little-endian,
    # 8-bit PCM unsigned and 16/24/32-bit PCM signed. RIFF pads odd chunks.
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF",36+size+padding,
                         b"WAVE",b"fmt ",16,1,channels,sampleRate,
                         sampleRate*block,block,sampleWidth*8,b"data",size)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb",dir=path.parent,prefix=".tre-wave-",
                                         suffix=".tmp",delete=False) as stream:
            temporary = stream.name
            stream.write(header)
            stream.write(pcm)
            if padding:
                stream.write(b"\0")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
        temporary = None
    except OSError as error:
        raise _tre_error(error,"TRE-E011")
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


class FrameRecorder:
    """Explicit fixed-rate recorder of TRE views; no desktop or audio capture."""

    def __init__(self, destination, fps=30, *, maxSeconds=30, maxFrames=1800,
                 maxBytes=512*1024*1024, overwrite=False, timeout=120):
        import tempfile
        from pathlib import Path
        self._destination = _media_path(destination)
        if self._destination.suffix.lower() not in (".mp4", ".webm"):
            raise _tre_error(ValueError("TRE recorder supports .mp4 and .webm"), "TRE-E002")
        if type(fps) is not int or type(maxFrames) is not int or type(maxBytes) is not int or type(overwrite) is not bool:
            raise _tre_error(TypeError("TRE fps, maxFrames and maxBytes require integers; overwrite requires bool"), "TRE-E001")
        if not 1 <= fps <= 120 or not 1 <= maxFrames <= 72000 or not 1 <= maxBytes <= 4*1024**3:
            raise _tre_error(ValueError("TRE recorder limits: fps 1..120, maxFrames 1..72000, maxBytes 1..4 GiB"), "TRE-E002")
        seconds = _media_number(maxSeconds, "maxSeconds", 1/fps, 600)
        self._fps = fps
        self._maxFrames = min(maxFrames, int(seconds*fps+1e-9))
        self._maxBytes = maxBytes
        self._overwrite = overwrite
        self._timeout = _media_number(timeout, "timeout", 1, 600)
        self._closed = False
        self._frames = 0
        self._bytes = 0
        self._size = None
        self._check_destination()
        _media_tool("ffmpeg")
        _media_tool("ffprobe")
        try:
            self._temp = tempfile.TemporaryDirectory(prefix="tre-frames-")
            self._folder = Path(self._temp.name)
        except OSError as error:
            raise _tre_error(error, "TRE-E011")

    def _check_destination(self):
        try:
            if self._destination.is_symlink():
                raise ValueError("TRE recorder destination cannot be a symlink")
            if self._destination.exists() and not self._overwrite:
                raise FileExistsError(str(self._destination))
            if not self._destination.parent.is_dir():
                raise FileNotFoundError(str(self._destination.parent))
            if self._destination.exists() and not self._destination.is_file():
                raise ValueError("TRE recorder destination must be a regular file")
        except ValueError as error:
            raise _tre_error(error, "TRE-E002")
        except OSError as error:
            raise _tre_error(error, "TRE-E011")

    def _check_open(self):
        if self._closed:
            raise _tre_error(RuntimeError("TRE recorder is closed"), "TRE-E003")

    def frameCount(self):
        return self._frames

    def append(self):
        """Capture one active TRE view now, before flip; returns frame count."""
        self._check_open()
        if self._frames >= self._maxFrames:
            raise _tre_error(ValueError("TRE recording reached its frame/duration limit"), "TRE-E002")
        width,height,rgba = captureFrame()
        # yuv420p encoders need even dimensions. Refuse rather than silently
        # crop/scale the view, and keep every frame at the same resolution.
        if (not 2 <= width <= 4096 or not 2 <= height <= 4096 or width%2 or height%2):
            raise _tre_error(ValueError("TRE recording requires even dimensions in 2..4096"), "TRE-E002")
        if self._size is not None and self._size != (width,height):
            raise _tre_error(ValueError("TRE recording resolution changed"), "TRE-E002")
        _rgba_arguments(width,height,rgba,90)
        path = self._folder / f"{self._frames:06d}.png"
        committed = False
        try:
            # Compress each frame once on disk. Never retain frames in Python
            # memory across calls; byte cap counts actual PNG storage.
            with path.open("wb") as stream:
                _write_png(stream,width,height,rgba)
                nbytes = stream.tell()
            if self._bytes + nbytes > self._maxBytes:
                raise _tre_error(ValueError("TRE recording reached its temporary frame byte limit"), "TRE-E002")
            self._bytes += nbytes
            self._frames += 1
            self._size = width,height
            committed = True
            return self._frames
        except OSError as error:
            raise _tre_error(error, "TRE-E011")
        finally:
            if not committed:
                try:
                    path.unlink()
                except OSError:
                    pass

    def cancel(self):
        """Discard stored frames; idempotent, never alters destination."""
        if not self._closed:
            try:
                self._temp.cleanup()
            except OSError as error:
                raise _tre_error(error, "TRE-E011")
            self._closed = True

    def finish(self):
        """Synchronously encode the accepted frames and atomically publish video."""
        import os
        import tempfile
        self._check_open()
        if not self._frames:
            raise _tre_error(RuntimeError("TRE recorder has no frames"), "TRE-E003")
        self._check_destination()
        muxer,codec,_ = _media_outputs[self._destination.suffix.lower()]
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(prefix=".tre-record-", suffix=self._destination.suffix,
                                             dir=self._destination.parent, delete=False) as stream:
                temporary = stream.name
            args = [_media_tool("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-y",
                    "-protocol_whitelist", "file,pipe", "-filter_threads", "1", "-threads", "2",
                    "-f", "image2", "-framerate", str(self._fps), "-start_number", "0",
                    "-i", str(self._folder / "%06d.png"), "-map", "0:v:0",
                    "-frames:v", str(self._frames), "-c:v", codec, "-threads:v", "2",
                    "-pix_fmt", "yuv420p", "-an", "-sn", "-dn", "-map_metadata", "-1",
                    "-map_chapters", "-1"]
            args += ["-q:v", "3"] if codec == "mpeg4" else ["-crf", "32", "-b:v", "0"]
            args += ["-f", muxer, temporary]
            _media_command(args, self._timeout)
            duration,video,audio = _media_probe(temporary, _media_inputs[self._destination.suffix.lower()], self._timeout)
            if (video is None or audio is not None or (video.get("width"),video.get("height"))!=self._size
                    or abs(duration-self._frames/self._fps)>max(.05,1/self._fps)):
                raise _tre_error(RuntimeError("TRE recording output validation failed"), "TRE-E003")
            if os.path.getsize(temporary) > self._maxBytes:
                raise _tre_error(ValueError("TRE recording output exceeds its byte limit"), "TRE-E002")
            if self._overwrite:
                os.replace(temporary,self._destination)
            else:
                os.link(temporary,self._destination)
                os.unlink(temporary)
            temporary = None
        except OSError as error:
            raise _tre_error(error, "TRE-E011")
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
        result = str(self._destination)
        self.cancel()
        return result

    def __enter__(self):
        self._check_open()
        return self

    def __exit__(self, *_):
        self.cancel()


def recordVideo(destination, fps=30, *, maxSeconds=30, maxFrames=1800,
                maxBytes=512*1024*1024, overwrite=False, timeout=120):
    """Start an explicit silent frame recording session, with no frame hooks."""
    return FrameRecorder(destination, fps, maxSeconds=maxSeconds, maxFrames=maxFrames,
                         maxBytes=maxBytes, overwrite=overwrite, timeout=timeout)


def _surface_dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def _surface_angles(right,up,normal):
    # Inverse of the engine's Rz * Ry * Rx model rotation convention.
    h = _math.hypot(right[0],right[1])
    if h < 1e-9:
        angles = (0,_math.atan2(-right[2],h),_math.atan2(-up[0],up[1]))
    else:
        angles = (_math.atan2(up[2],normal[2]),_math.atan2(-right[2],h),
                  _math.atan2(right[1],right[0]))
    return tuple(_math.degrees(v)%360 for v in angles)


def _surface_pivot_offset(size,pivot,angle):
    # Match HudGeometry::transform(), whose positive angle turns
    # counterclockwise on screen. Preserve a user-defined off-center pivot.
    w,h = size
    px,py = pivot
    x,y = (px-.5)*w,(py-.5)*h
    c,s = _math.cos(angle),_math.sin(angle)
    return (1-c)*x-s*y,(1-c)*y+s*x


class SurfaceTransition:
    """A shared texture shown as a HUD and as an actual world-space unit plane.

    Transform conversions preserve the screen rectangle, rotation and HUD
    pivot for an active camera-parallel plane. They are not mesh conversion.
    The two objects are independently editable and never auto-rendered.
    """

    def __init__(self, texture, pos=(0,0), size=None, depth=2, *, smooth=None):
        # Use a single TextureSource for a still image, video, image canvas or
        # completed RenderTexture. The explicit plane primitive has unit size,
        # unlike the aspect-adjusted implicit plane returned by loadModel("").
        self.texture = loadTexture(texture) if isinstance(texture,str) else texture
        self.hud = loadHud(self.texture,pos=pos,size=size,transparent=True,smooth=smooth)
        self.plane = loadModel("plane",self.texture,transparent=True,lit=False,
                               castShadow=False,receiveShadow=False,smooth=smooth)
        self.toWorld(depth)

    def toWorld(self, depth):
        """Align the plane to the active HUD rectangle at positive axial depth."""
        depth = _finite_number(depth)
        if depth <= .1:
            raise _tre_error(ValueError("TRE surface depth must exceed the camera near plane (0.1)"), "TRE-E002")
        pos,size = self.hud.pos(),self.hud.size()
        if min(size) <= 0:
            raise _tre_error(ValueError("TRE surface HUD dimensions must be positive"), "TRE-E002")
        angle = _math.radians(self.hud.rotation())
        dx,dy = _surface_pivot_offset(size,self.hud.pivot(),angle)
        center = (pos[0]+size[0]*.5+dx,pos[1]+size[1]*.5+dy)
        _,_,f = _projection(camera)
        r,u,forward = camera.axes()
        c,s = _math.cos(angle),_math.sin(angle)
        right = tuple(c*x+s*y for x,y in zip(r,u))
        up = tuple(-s*x+c*y for x,y in zip(r,u))
        normal = tuple(-x for x in forward)
        xyz = camera.screenToWorld(center,depth)
        dims = tuple(_finite_result(v*depth/f) for v in size)
        self.plane.pos(xyz)
        self.plane.scale(dims+(1,))
        self.plane.rotation(_surface_angles(right,up,normal))
        return self.plane

    def toHud(self):
        """Project a positive-scale, camera-parallel plane back into the HUD."""
        projected = camera.worldToScreen(self.plane.pos())
        if projected is None or projected[2] <= .1:
            raise _tre_error(ValueError("TRE surface plane must be in front of the near plane"), "TRE-E002")
        r,u,forward = camera.axes()
        pr,pu,pn = self.plane.axes()
        if _surface_dot(pn,forward) > -1+1e-7:
            raise _tre_error(ValueError("TRE cannot exactly project a tilted or back-facing plane to a rectangular HUD"), "TRE-E002")
        scale = self.plane.scale()
        if min(scale[:2]) <= 0:
            raise _tre_error(ValueError("TRE surface plane scale must be positive"), "TRE-E002")
        _,_,f = _projection(camera)
        x,y,d = projected
        size = tuple(_finite_result(v*f/d) for v in scale[:2])
        angle = _math.atan2(_surface_dot(pr,u),_surface_dot(pr,r))
        dx,dy = _surface_pivot_offset(size,self.hud.pivot(),angle)
        self.hud.size(size)
        self.hud.pos(x-size[0]*.5-dx,y-size[1]*.5-dy)
        self.hud.rotation(_math.degrees(angle)%360)
        return self.hud

    def render(self, progress=0):
        """Render HUD at 0, plane at 1, or a normal alpha-over blend between."""
        progress = _finite_number(progress)
        if not 0 <= progress <= 1:
            raise _tre_error(ValueError("TRE surface transition progress must be in [0,1]"), "TRE-E002")
        # Temporary opacity is captured in the draw submission. Respect the
        # user's original opacity and restore it even if a render call fails.
        h,m = self.hud.opacity(),self.plane.opacity()
        try:
            if progress > 0:
                self.plane.opacity(m*progress)
                self.plane.render()
            if progress < 1:
                self.hud.opacity(h*(1-progress))
                self.hud.render()
        finally:
            self.hud.opacity(h)
            self.plane.opacity(m)


def createSurfaceTransition(texture, pos=(0,0), size=None, depth=2, *, smooth=None):
    """Create a shared HUD/world representation from a local or live texture."""
    return SurfaceTransition(texture,pos,size,depth,smooth=smooth)


# Portable TRE project container v1. ZIP/DEFLATE, not executable and not signed.
# Strict bounds keep central-directory allocation, extraction and disk usage
# predictable even for archives supplied by an untrusted party.
_project_manifest = "TRE-PROJECT.json"
_project_max_archive = 1024**3 + 32*1024**2
_project_max_total = 1024**3
_project_max_file = 256*1024**2
_project_max_files = 10000
_project_max_manifest = 4*1024**2
_project_max_directory = 8*1024**2
_project_chunk = 1024**2


def _project_invalid(message):
    return _tre_error(ValueError("TRE project: " + message), "TRE-E002")


def _project_path(path, archive=False):
    import os
    from pathlib import Path
    try:
        value = os.fspath(path)
    except TypeError as error:
        raise _tre_error(error, "TRE-E001")
    if not isinstance(value, str):
        raise _tre_error(TypeError("TRE project requires text paths"), "TRE-E001")
    if not value or "\0" in value:
        raise _project_invalid("empty path or null character")
    result = Path(value)
    if archive and result.suffix.lower() != ".tre":
        raise _project_invalid("archive filename must end in .tre")
    return result


def _project_name(name):
    import unicodedata
    if not isinstance(name, str) or not name or len(name) > 512:
        raise _project_invalid("invalid member name")
    try:
        if len(name.encode("utf-8")) > 512:
            raise _project_invalid("member path exceeds 512 UTF-8 bytes")
    except UnicodeError as error:
        raise _project_invalid("invalid Unicode member name") from error
    parts = name.split("/")
    reserved = {"con", "prn", "aux", "nul", "conin$", "conout$"}
    reserved |= {a + b for a in ("com", "lpt") for b in "123456789¹²³"}
    for part in parts:
        if (part in ("", ".", "..") or part.endswith((" ", ".")) or
            len(part.encode("utf-8")) > 255 or part.split(".", 1)[0].rstrip(" ").casefold() in reserved or
            any(ord(c) < 32 or ord(c) == 127 or c in '\\:*?"<>|' for c in part)):
            raise _project_invalid("unsafe or nonportable member: " + repr(name))
    return tuple(unicodedata.normalize("NFC", p.casefold()) for p in parts)


def _project_names(names):
    # Reject duplicate files, case/Unicode-normalization aliases, inconsistent
    # parent directory spelling, and file-vs-directory prefix collisions.
    seen = {_project_name(_project_manifest): (_project_manifest, True)}
    for name in names:
        keys = _project_name(name)
        parts = name.split("/")
        for i in range(len(parts)):
            key = keys[:i+1]
            value = ("/".join(parts[:i+1]), i==len(parts)-1)
            old = seen.get(key)
            if old is not None and (old != value or value[1]):
                raise _project_invalid("duplicate/colliding member: " + repr(name))
            seen[key] = value


def _project_regular(path, directory=False):
    import stat
    metadata = path.lstat()
    if (stat.S_ISLNK(metadata.st_mode) or
        getattr(metadata, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400) or
        not (stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode))):
        raise _project_invalid("symlink, junction or nonregular source: " + str(path))
    return metadata


def _project_zip_info(name):
    import zipfile
    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    # Level 1 is standard DEFLATE, avoids excessive expansion ratios and is
    # considerably faster than max compression for game assets.
    if hasattr(info,"compress_level"):
        info.compress_level = 1
    else:
        info._compresslevel = 1 # CPython 3.11 and 3.12
    return info


def _android_publish_noreplace(source,destination):
    import errno
    import os
    code=_androidRenameNoReplace(os.fspath(source),os.fspath(destination))
    if code:
        reason=("Android filesystem/kernel does not permit atomic no-overwrite rename"
                if code in (errno.ENOSYS,errno.EINVAL,errno.EOPNOTSUPP,errno.EPERM,errno.EACCES)
                else os.strerror(code))
        raise OSError(code,"TRE "+reason,str(destination))


def packProject(source, destination, entry="main.py", *, overwrite=False):
    """Pack a directory's regular files into a deterministic version-1 .tre."""
    import hashlib
    import json
    import os
    import sys
    import tempfile
    import zipfile
    source = _project_path(source)
    destination = _project_path(destination, archive=True)
    _project_name(entry)
    if not isinstance(overwrite, bool):
        raise _tre_error(TypeError("TRE overwrite must be bool"), "TRE-E001")
    temporary = None
    try:
        _project_regular(source, directory=True)
        source = source.resolve(strict=True)
        destination = destination.parent.resolve(strict=True) / destination.name
        if destination.is_relative_to(source):
            raise _project_invalid("destination must be outside the source directory")
        if not overwrite and (destination.exists() or destination.is_symlink()):
            raise FileExistsError(str(destination))
        files = []
        declared_total = 0
        def onerror(error):
            raise error
        for directory, children, names in os.walk(source, followlinks=False, onerror=onerror):
            from pathlib import Path
            directory = Path(directory)
            for child in children:
                _project_regular(directory/child, directory=True)
            for child in names:
                path = directory/child
                metadata = _project_regular(path)
                name = path.relative_to(source).as_posix()
                _project_name(name)
                declared_total += metadata.st_size
                files.append((name, path, metadata.st_size))
                if (metadata.st_size > _project_max_file or declared_total > _project_max_total
                    or len(files) > _project_max_files):
                    raise _project_invalid("project exceeds file/count/total size limit")
        files.sort()
        _project_names(name for name, _, _ in files)
        if entry not in {name for name, _, _ in files}:
            raise _project_invalid("entry must be an included file with its exact relative name")
        manifest = {"format":"TRE-project", "version":1, "entry":entry, "files":{}}
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".tre-project-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            with zipfile.ZipFile(stream,"w",allowZip64=False) as archive:
                for name, path, expected in files:
                    _project_regular(path)
                    digest, size = hashlib.sha256(), 0
                    with path.open("rb") as inp, archive.open(_project_zip_info(name),"w") as out:
                        while chunk := inp.read(_project_chunk):
                            size += len(chunk)
                            if size > expected:
                                raise _project_invalid("source changed during packaging: "+name)
                            digest.update(chunk)
                            out.write(chunk)
                    if size != expected:
                        raise _project_invalid("source changed during packaging: "+name)
                    manifest["files"][name] = {"size":size,"sha256":digest.hexdigest()}
                encoded = json.dumps(manifest, sort_keys=True, ensure_ascii=False,
                                     separators=(",",":")).encode("utf-8")
                if len(encoded) > _project_max_manifest:
                    raise _project_invalid("manifest exceeds size limit")
                archive.writestr(_project_zip_info(_project_manifest),encoded)
            stream.flush()
            if stream.tell() > _project_max_archive:
                raise _project_invalid("archive exceeds size limit")
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary,destination)
            temporary = None
        elif sys.platform == "emscripten":
            # Pyodide's single-threaded virtual FS can check and publish
            # synchronously; unlike a native hardlink it is not a cross-tab
            # or persistent-storage transaction. The web runner syncs IDBFS.
            if os.path.lexists(destination):
                raise FileExistsError(str(destination))
            os.rename(temporary,destination)
            temporary = None
        elif os.name == "nt":
            # Windows rename refuses to replace an existing destination.
            os.rename(temporary,destination)
            temporary = None
        else:
            import sys
            if sys.platform=="android":
                _android_publish_noreplace(temporary,destination)
                temporary=None
            else:
                # Atomic create without clobbering a file created by another
                # process after our initial check. Never weaken no-overwrite.
                os.link(temporary,destination)
        return str(destination)
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    except (zipfile.LargeZipFile, UnicodeError) as error:
        raise _project_invalid(str(error)) from error
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _project_preflight(stream):
    # Parse the bounded standard ZIP end record BEFORE ZipFile constructs a
    # list of member objects. V1 deliberately does not accept ZIP64, multi-
    # disk ZIP, self-extracting/prefixed archive or trailing arbitrary data.
    import struct
    stream.seek(0,2)
    length = stream.tell()
    if not 22 <= length <= _project_max_archive:
        raise _project_invalid("archive exceeds size limit or is truncated")
    stream.seek(max(0,length-65557))
    tail = stream.read(65557)
    offset = tail.rfind(b"PK\x05\x06")
    if offset < 0 or len(tail)-offset < 22:
        raise _project_invalid("missing ZIP end record")
    _, disk, cd_disk, disk_count, count, size, start, comment = struct.unpack_from("<4s4H2LH",tail,offset)
    if (disk or cd_disk or disk_count != count or not 1 <= count <= _project_max_files+1
        or size > _project_max_directory or not size or start < 0
        or start+size != length-len(tail)+offset or len(tail)-offset != 22+comment):
        raise _project_invalid("unsupported ZIP layout or excessive directory size/count")
    stream.seek(0)
    if stream.read(4) != b"PK\x03\x04":
        raise _project_invalid("not a standard project ZIP")
    # Count actual central records before ZipFile allocates file objects,
    # including when the end record lies about its member count.
    stream.seek(start)
    directory = stream.read(size)
    position = 0
    for _ in range(count):
        if directory[position:position+4] != b"PK\x01\x02" or position+46 > size:
            raise _project_invalid("invalid ZIP central directory")
        name_len, extra_len, comment_len = struct.unpack_from("<3H",directory,position+28)
        position += 46+name_len+extra_len+comment_len
        if position > size:
            raise _project_invalid("truncated ZIP central directory")
    if position != size:
        raise _project_invalid("ZIP member count mismatch")
    stream.seek(0)


def _project_read(path, target=None):
    """Verify every file by streaming; if target is present write only there."""
    import hashlib
    import json
    import re
    import stat
    import zipfile
    import zlib
    path = _project_path(path, archive=True)
    try:
        _project_regular(path)
        with path.open("rb") as stream:
            _project_preflight(stream)
            with zipfile.ZipFile(stream) as archive:
                infos = archive.infolist()
                names = [item.filename for item in infos]
                if len(names) != len(set(names)) or _project_manifest not in names:
                    raise _project_invalid("duplicate members or missing manifest")
                _project_names(name for name in names if name != _project_manifest)
                total = 0
                for item in infos:
                    system_mode = (item.external_attr >> 16) & 0o170000
                    if (item.orig_filename != item.filename or item.is_dir() or system_mode not in (0,stat.S_IFREG)
                        or item.external_attr & 0x410 or item.flag_bits & 1
                        or item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                        raise _project_invalid("unsupported member type/compression: "+repr(item.filename))
                    limit = _project_max_manifest if item.filename == _project_manifest else _project_max_file
                    if item.file_size > limit or item.compress_size > _project_max_archive:
                        raise _project_invalid("member exceeds size limit")
                    if item.file_size > 16*_project_chunk and item.file_size > 1000*max(1,item.compress_size):
                        raise _project_invalid("excessive ZIP expansion ratio")
                    if item.filename != _project_manifest:
                        total += item.file_size
                        if total > _project_max_total:
                            raise _project_invalid("project exceeds total decompressed size limit")
                def unique_pairs(pairs):
                    output = {}
                    for key,value in pairs:
                        if key in output:
                            raise _project_invalid("duplicate manifest key")
                        output[key] = value
                    return output
                raw = archive.read(_project_manifest)
                manifest = json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs)
                if (not isinstance(manifest,dict) or set(manifest)!={"format","version","entry","files"} or
                    manifest["format"]!="TRE-project" or type(manifest["version"]) is not int or manifest["version"]!=1 or
                    not isinstance(manifest["entry"],str) or not isinstance(manifest["files"],dict)):
                    raise _project_invalid("unsupported project manifest/version")
                files = manifest["files"]
                if manifest["entry"] not in files or set(files)!=set(names)-{_project_manifest}:
                    raise _project_invalid("manifest entry or members do not match ZIP")
                # Validate all metadata before touching the extraction directory.
                for name, record in files.items():
                    item = archive.getinfo(name)
                    if (not isinstance(record,dict) or set(record)!={"size","sha256"} or
                        type(record["size"]) is not int or record["size"]!=item.file_size or
                        not isinstance(record["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",record["sha256"])):
                        raise _project_invalid("invalid manifest file metadata: "+repr(name))
                import contextlib
                for name, record in files.items():
                    output = contextlib.nullcontext(None)
                    if target is not None:
                        dest = target.joinpath(*name.split("/"))
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        output = dest.open("xb")
                    digest, size = hashlib.sha256(), 0
                    with output as out, archive.open(name) as inp:
                        while chunk := inp.read(_project_chunk):
                            size += len(chunk)
                            if size > record["size"]:
                                raise _project_invalid("member expanded beyond declared size")
                            digest.update(chunk)
                            if out is not None:
                                out.write(chunk)
                    if size != record["size"] or digest.hexdigest()!=record["sha256"]:
                        raise _project_invalid("member checksum/size mismatch: "+repr(name))
                return manifest
    except OSError as error:
        raise _tre_error(error, "TRE-E011")
    except (zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeError, RuntimeError, EOFError,
            RecursionError, zlib.error) as error:
        raise _project_invalid("invalid or damaged archive: "+str(error)) from error
    except ValueError as error:
        if getattr(error,"tre_code",None):
            raise
        raise _project_invalid("invalid manifest: "+str(error)) from error


def projectInfo(path):
    """Return the verified manifest (every byte checked, no extraction)."""
    return _project_read(path)


class Project:
    """Verified temporary project files. Does not import or run the entry."""
    def __init__(self,path):
        import tempfile
        from pathlib import Path
        try:
            self._temporary = tempfile.TemporaryDirectory(prefix="tre-project-")
        except OSError as error:
            raise _tre_error(error,"TRE-E011")
        self._root = Path(self._temporary.name)
        try:
            self._manifest = _project_read(path,self._root)
        except BaseException:
            self._temporary.cleanup()
            self._temporary = None
            raise

    @property
    def root(self):
        if self._temporary is None:
            raise _tre_error(RuntimeError("TRE project is closed"),"TRE-E003")
        return str(self._root)

    @property
    def entry(self):
        return self.asset(self._manifest["entry"])

    def asset(self,relative_path):
        """Absolute path to a verified project member; valid until close()."""
        from pathlib import Path
        root = Path(self.root)
        _project_name(relative_path)
        if relative_path not in self._manifest["files"]:
            raise _tre_error(FileNotFoundError("TRE project asset not found: "+relative_path),"TRE-E011")
        return str(root.joinpath(*relative_path.split("/")))

    def close(self):
        """Release temporary files. Stop streaming media before closing."""
        if self._temporary is not None:
            try:
                self._temporary.cleanup()
            except OSError as error:
                raise _tre_error(error,"TRE-E011")
            self._temporary = None

    def __enter__(self):
        self.root
        return self

    def __exit__(self,*args):
        self.close()


def openProject(path):
    """Verify and safely extract a .tre to a disposable Project handle."""
    return Project(path)


def _publish_project_directory(staging, destination):
    # Both paths are siblings, so a successful directory rename publishes
    # all verified files together. Never use POSIX rename/replace here: it
    # can overwrite an existing empty directory during a race.
    import os
    import sys
    if sys.platform == "emscripten":
        # The supported Pyodide runtime has one Python thread. This check and
        # rename execute synchronously without yielding to browser callbacks.
        # The virtual filesystem publishes the verified directory in one step.
        # IndexedDB durability still requires a subsequent browser sync; it is
        # not a native disk transaction and concurrent tabs are not supported.
        if os.path.lexists(destination):
            raise FileExistsError(str(destination))
        os.rename(staging, destination)
    elif os.name == "nt":
        os.rename(staging, destination)  # Windows refuses existing targets
    elif sys.platform=="android":
        _android_publish_noreplace(staging,destination)
    elif sys.platform.startswith("linux"):
        import errno
        try:
            import ctypes
        except ImportError as error:
            raise OSError(errno.ENOSYS, "Atomic extraction requires the standard ctypes module") from error
        library = ctypes.CDLL(None, use_errno=True)
        rename = getattr(library, "renameat2", None)
        if rename is None:
            raise OSError(errno.ENOSYS, "Atomic no-overwrite directory rename is unavailable")
        rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                           ctypes.c_char_p, ctypes.c_uint)
        rename.restype = ctypes.c_int
        # Linux RENAME_NOREPLACE, absolute paths, AT_FDCWD.
        if rename(-100, os.fsencode(staging), -100, os.fsencode(destination), 1):
            code = ctypes.get_errno()
            message = ("Destination filesystem does not support atomic no-overwrite directory rename"
                       if code in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP) else os.strerror(code))
            raise OSError(code, message, str(destination))
    else:
        raise OSError("Atomic no-overwrite extraction is not available on this platform")


def extractProject(path, destination):
    """Verify and persist a .tre project in a new directory; never run its code."""
    import shutil
    import tempfile
    from pathlib import Path
    path = _project_path(path, archive=True)
    target = _project_path(destination)
    staging = None
    try:
        target = target.parent.resolve(strict=True) / target.name
        if target.exists() or target.is_symlink():
            raise FileExistsError(str(target))
        # Private sibling temporary directory: no files become visible at
        # the requested destination until every streamed digest is verified.
        staging = Path(tempfile.mkdtemp(prefix=".tre-extract-", dir=target.parent))
        try:
            _project_read(path, staging)
            _publish_project_directory(staging, target)
            staging = None  # do not delete a renamed/committed directory
        finally:
            if staging is not None:
                shutil.rmtree(staging)
        return str(target)
    except OSError as error:
        if getattr(error, "tre_code", None) is not None:
            raise
        raise _tre_error(error, "TRE-E011")


def _camera_device(device):
    import re
    import sys
    if not isinstance(device,str):
        raise _tre_error(TypeError("TRE camera input requires an explicit local device name or path"),"TRE-E001")
    if sys.platform.startswith("linux"):
        if re.fullmatch(r"/dev/video[0-9]{1,4}",device) is None:
            raise _tre_error(ValueError("TRE Linux camera input requires an explicit /dev/videoN path"),"TRE-E002")
        return "v4l2",device
    if sys.platform=="win32":
        # DShow's colon/equals grammar could introduce a second input (audio).
        # Accept a single explicit printable device name, never a URL.
        if (not device or len(device)>256 or not device.isprintable() or
                device.strip()!=device or any(ch in device for ch in (":","=",'"'))):
            raise _tre_error(ValueError("TRE Windows camera input requires one DirectShow video device name"),"TRE-E002")
        return "dshow","video="+device
    raise _tre_error(RuntimeError("TRE camera input supports Linux V4L2 and Windows DirectShow"),"TRE-E003")


def _camera_command(device,size,fps,maxSeconds):
    import os
    import stat
    backend,source=_camera_device(device)
    if backend=="v4l2":
        try:
            info=os.lstat(source)
            if not stat.S_ISCHR(info.st_mode):
                raise ValueError("TRE camera input requires a local character device, not a file or symlink")
        except ValueError as error:
            raise _tre_error(error,"TRE-E002")
        except OSError as error:
            raise _tre_error(error,"TRE-E011")
    w,h=size
    return [_media_tool("ffmpeg"),"-nostdin","-v","error","-xerror",
            "-protocol_whitelist","file,pipe","-filter_threads","1","-threads","2",
            "-f",backend,"-thread_queue_size","4","-rtbufsize","16M",
            "-framerate",str(fps),"-video_size",f"{w}x{h}","-i",source,
            "-map","0:v:0","-an","-sn","-dn","-t",str(maxSeconds),
            "-vf",f"scale={w}:{h},fps={fps}","-threads:v","1",
            "-pix_fmt","rgba","-c:v","rawvideo","-f","rawvideo","pipe:1"]


class _CameraWindowsJob:
    """Own a Windows media process and every descendant, including shims.

    Creation is suspended, so the child cannot spawn outside the job before
    assignment. The job is kill-on-close and never targets unrelated PIDs.
    """
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c,self.w=c,w
        k=c.WinDLL("kernel32",use_last_error=True)
        self.k=k

        class BasicLimits(c.Structure):
            _fields_=[("PerProcessUserTimeLimit",c.c_longlong),("PerJobUserTimeLimit",c.c_longlong),
                      ("LimitFlags",w.DWORD),("MinimumWorkingSetSize",c.c_size_t),
                      ("MaximumWorkingSetSize",c.c_size_t),("ActiveProcessLimit",w.DWORD),
                      ("Affinity",c.c_size_t),("PriorityClass",w.DWORD),("SchedulingClass",w.DWORD)]
        class IoCounters(c.Structure):
            _fields_=[(name,c.c_ulonglong) for name in
                      ("ReadOperationCount","WriteOperationCount","OtherOperationCount",
                       "ReadTransferCount","WriteTransferCount","OtherTransferCount")]
        class ExtendedLimits(c.Structure):
            _fields_=[("BasicLimitInformation",BasicLimits),("IoInfo",IoCounters),
                      ("ProcessMemoryLimit",c.c_size_t),("JobMemoryLimit",c.c_size_t),
                      ("PeakProcessMemoryUsed",c.c_size_t),("PeakJobMemoryUsed",c.c_size_t)]
        class Accounting(c.Structure):
            _fields_=[(name,c.c_longlong) for name in
                      ("TotalUserTime","TotalKernelTime","ThisPeriodTotalUserTime","ThisPeriodTotalKernelTime")]
            _fields_ += [(name,w.DWORD) for name in
                         ("TotalPageFaultCount","TotalProcesses","ActiveProcesses","TotalTerminatedProcesses")]
        self.Accounting=Accounting
        class ThreadEntry(c.Structure):
            _fields_=[("dwSize",w.DWORD),("cntUsage",w.DWORD),("th32ThreadID",w.DWORD),
                      ("th32OwnerProcessID",w.DWORD),("tpBasePri",w.LONG),
                      ("tpDeltaPri",w.LONG),("dwFlags",w.DWORD)]
        self.ThreadEntry=ThreadEntry
        k.CreateJobObjectW.argtypes=[c.c_void_p,w.LPCWSTR]
        k.CreateJobObjectW.restype=w.HANDLE
        k.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD]
        k.SetInformationJobObject.restype=w.BOOL
        k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
        k.AssignProcessToJobObject.restype=w.BOOL
        k.QueryInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)]
        k.QueryInformationJobObject.restype=w.BOOL
        k.TerminateJobObject.argtypes=[w.HANDLE,w.UINT]
        k.TerminateJobObject.restype=w.BOOL
        k.CloseHandle.argtypes=[w.HANDLE]
        k.CloseHandle.restype=w.BOOL
        k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
        k.OpenProcess.restype=w.HANDLE
        k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD]
        k.CreateToolhelp32Snapshot.restype=w.HANDLE
        k.Thread32First.argtypes=[w.HANDLE,c.POINTER(ThreadEntry)]
        k.Thread32First.restype=w.BOOL
        k.Thread32Next.argtypes=[w.HANDLE,c.POINTER(ThreadEntry)]
        k.Thread32Next.restype=w.BOOL
        k.OpenThread.argtypes=[w.DWORD,w.BOOL,w.DWORD]
        k.OpenThread.restype=w.HANDLE
        k.ResumeThread.argtypes=[w.HANDLE]
        k.ResumeThread.restype=w.DWORD

        self.handle=k.CreateJobObjectW(None,None)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        limits=ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags=0x2000 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(self.handle,9,c.byref(limits),c.sizeof(limits)):
            error=c.WinError(c.get_last_error())
            k.CloseHandle(self.handle)
            self.handle=None
            raise error

    def assign_and_resume(self,pid):
        c,k=self.c,self.k
        # The Popen process is still suspended and has a live process handle.
        # Open only this owned PID with the assignment-required rights.
        process=k.OpenProcess(0x0100|0x0001,False,pid) # SET_QUOTA | TERMINATE
        if not process:
            raise c.WinError(c.get_last_error())
        try:
            if not k.AssignProcessToJobObject(self.handle,process):
                raise c.WinError(c.get_last_error())
        finally:
            k.CloseHandle(process)

        # subprocess closes the primary thread handle on return from Create-
        # Process. Retrieve the sole thread of this still-suspended process
        # using documented Toolhelp APIs, not undocumented NtResumeProcess.
        snapshot=k.CreateToolhelp32Snapshot(0x00000004,0) # TH32CS_SNAPTHREAD
        if snapshot==c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        try:
            entry=self.ThreadEntry()
            entry.dwSize=c.sizeof(entry)
            tids=[]
            ok=k.Thread32First(snapshot,c.byref(entry))
            if not ok:
                raise c.WinError(c.get_last_error())
            while ok:
                if entry.th32OwnerProcessID==pid:
                    tids.append(entry.th32ThreadID)
                entry.dwSize=c.sizeof(entry)
                ok=k.Thread32Next(snapshot,c.byref(entry))
            if c.get_last_error()!=18: # ERROR_NO_MORE_FILES
                raise c.WinError(c.get_last_error())
            if len(tids)!=1:
                raise RuntimeError("TRE could not identify the suspended camera process thread")
            thread=k.OpenThread(0x0002,False,tids[0]) # THREAD_SUSPEND_RESUME
            if not thread:
                raise c.WinError(c.get_last_error())
            try:
                previous=k.ResumeThread(thread)
                if previous==0xffffffff:
                    raise c.WinError(c.get_last_error())
                if previous!=1:
                    raise RuntimeError("TRE camera process was not in the expected suspended state")
            finally:
                k.CloseHandle(thread)
        finally:
            k.CloseHandle(snapshot)

    def active(self):
        info=self.Accounting()
        if not self.k.QueryInformationJobObject(self.handle,1,self.c.byref(info),self.c.sizeof(info),None):
            raise self.c.WinError(self.c.get_last_error())
        return info.ActiveProcesses

    def terminate(self):
        if self.handle:
            # Even if the shim's own process already exited, its children
            # remain in this job. Closing the last job handle is a second
            # guarantee that no descendant can retain our pipe handles.
            self.k.TerminateJobObject(self.handle,1)
            if not self.k.CloseHandle(self.handle):
                raise self.c.WinError(self.c.get_last_error())
            self.handle=None

    def __del__(self):
        try:self.terminate()
        except Exception:pass


def _spawn_media_process(args,stdout,stderr,bufsize=0):
    import subprocess
    import sys
    if sys.platform!="win32":
        try:
            return subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                                    bufsize=bufsize,shell=False),None
        except OSError as error:
            raise _tre_error(error,"TRE-E011")
    job=process=None
    try:
        job=_CameraWindowsJob()
        process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                                 bufsize=bufsize,shell=False,creationflags=0x08000000|0x00000004)
        job.assign_and_resume(process.pid)
        return process,job
    except BaseException as error:
        # Never resume an unassigned Windows child or leave a suspended shim.
        if job is not None:
            try:job.terminate()
            except OSError:pass
        if process is not None:
            if process.poll() is None:
                try:process.kill()
                except OSError:pass
            try:process.wait(timeout=2)
            except (OSError,subprocess.TimeoutExpired):pass
            if process.stdout is not None:process.stdout.close()
            if process.stderr is not None:process.stderr.close()
        if not isinstance(error,Exception):
            raise
        raise _tre_error(RuntimeError("TRE could not establish media process ownership: "+str(error)),"TRE-E003") from error


class _CameraSession:
    # Child stdout is drained by a single reader; only the newest complete
    # RGBA frame is retained. The daemon watchdog enforces wall-clock limits
    # even if a camera/driver stalls before returning its first frame.
    def __init__(self,args,size,maxSeconds,frameTimeout):
        import subprocess
        import sys
        import threading
        import time
        self.size=size
        self.started=time.monotonic()
        self.last=self.started
        self.maxSeconds=maxSeconds
        self.timeout=frameTimeout
        self.lock=threading.Lock()
        self.process_lock=threading.Lock()
        self.stopping=threading.Event()
        self.done=threading.Event()
        self.latest=None
        self.frames=0
        self.lost=0
        self.failure=None
        self.stderr=bytearray()
        self.threads=[]
        self.process,self._job=_spawn_media_process(args,subprocess.PIPE,subprocess.PIPE)
        try:
            for name,target in (("errors",self._errors),("frames",self._reader),("watch",self._watch)):
                worker=threading.Thread(target=target,name="tre-camera-"+name,daemon=True)
                worker.start()
                self.threads.append(worker)
        except BaseException:
            self.stop()
            raise

    def _set_failure(self,message):
        with self.lock:
            if self.failure is None:
                self.failure=message

    def _errors(self):
        try:
            while True:
                data=self.process.stderr.read(1024)
                if not data:
                    return
                with self.lock:
                    remaining=max(0,4096-len(self.stderr))
                    self.stderr.extend(data[:remaining])
        except OSError:
            pass

    def _terminate(self):
        import subprocess
        self.stopping.set()
        # Stop and watchdog can race; serialize all termination attempts.
        with self.process_lock:
            if self._job is not None:
                self._job.terminate()
                self._job=None
            if self.process.poll() is None:
                try:
                    self.process.terminate()
                except OSError:
                    pass
                try:
                    self.process.wait(timeout=.75)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=2.)

    def _reader(self):
        import subprocess
        import time
        w,h=self.size
        try:
            buffer=bytearray(w*h*4)
            view=memoryview(buffer)
            while not self.stopping.is_set():
                offset=0
                while offset<len(view) and not self.stopping.is_set():
                    count=self.process.stdout.readinto(view[offset:])
                    if not count:
                        break
                    offset+=count
                if offset!=len(view) or self.stopping.is_set():
                    break
                frame=bytes(buffer)
                with self.lock:
                    if self.latest is not None:
                        self.lost+=1
                    self.latest=(w,h,frame)
                    self.frames+=1
                    self.last=time.monotonic()
        except (OSError,ValueError) as error:
            if not self.stopping.is_set():
                self._set_failure("TRE camera pipe error: "+str(error))
        except BaseException:
            if not self.stopping.is_set():
                self._set_failure("TRE camera frame reader failed")
        finally:
            try:
                status=self.process.wait(timeout=1.)
                if not self.stopping.is_set():
                    if status!=0:
                        self._set_failure("TRE camera capture exited with status "+str(status))
                    elif not self.frames or time.monotonic()-self.started<self.maxSeconds-.5:
                        self._set_failure("TRE camera stream ended early")
            except subprocess.TimeoutExpired:
                if not self.stopping.is_set():
                    self._set_failure("TRE camera stream stopped returning frames")
                try:
                    self._terminate()
                except (OSError,subprocess.TimeoutExpired):
                    self._set_failure("TRE could not terminate camera process")
            finally:
                # A Windows shim may have exited while a descendant still owns
                # stderr or inherited other handles; reap that job on EOF too.
                try:
                    if self._job is not None:
                        self._terminate()
                except (OSError,subprocess.TimeoutExpired):
                    self._set_failure("TRE could not terminate camera process tree")
                self.done.set()

    def _watch(self):
        import subprocess
        import time
        while not self.done.wait(.05):
            if self.stopping.is_set():
                return
            now=time.monotonic()
            with self.lock:
                last=self.last
                frames=self.frames
            if now-self.started>=self.maxSeconds:
                if not frames:
                    self._set_failure("TRE camera produced no frames before its duration limit")
            elif now-last>=self.timeout:
                self._set_failure("TRE camera frame timeout")
            else:
                continue
            try:
                self._terminate()
            except (OSError,subprocess.TimeoutExpired):
                self._set_failure("TRE could not terminate camera process")
            return

    def running(self):
        # The job's root may be only a launcher. Frames, not the root's exit,
        # determine session completion while the owned Windows tree is alive.
        if self._job is not None:
            return not self.stopping.is_set() and not self.done.is_set()
        return not self.stopping.is_set() and self.process.poll() is None

    def read(self):
        with self.lock:
            frame=self.latest
            self.latest=None
            failure=self.failure
            reason=bytes(self.stderr)
        if frame is None and failure:
            details=reason.decode("utf-8",errors="replace").strip()
            raise _tre_error(RuntimeError(failure+(": "+details if details else "")),"TRE-E003")
        return frame

    def error(self):
        with self.lock:
            if not self.failure:
                return None
            details=bytes(self.stderr).decode("utf-8",errors="replace").strip()
            return self.failure+(": "+details if details else "")

    def stop(self):
        import subprocess
        import threading
        try:
            self._terminate()
            for worker in self.threads:
                if worker is not threading.current_thread():
                    worker.join(timeout=3.)
                    if worker.is_alive():
                        raise RuntimeError("TRE camera reader did not finish")
            self.process.stdout.close()
            self.process.stderr.close()
        except (OSError,subprocess.TimeoutExpired,RuntimeError) as error:
            raise _tre_error(RuntimeError("TRE camera cleanup failed: "+str(error)),"TRE-E003") from error


import weakref as _camera_weakref
_camera_inputs=_camera_weakref.WeakSet()


class CameraInput:
    """Explicit local video-only capture; at most one pending RGBA frame."""
    def __init__(self,device,size=(640,480),fps=30,*,maxSeconds=60,frameTimeout=5):
        _camera_device(device) # lexical/device-backend validation, no open
        w,h=_media_dims(size,"camera size",2)
        fps=_int_value(fps)
        if not 16<=w<=1920 or not 16<=h<=1080 or not 1<=fps<=60:
            raise _tre_error(ValueError("TRE camera output size is 16..1920 x 16..1080, fps 1..60"),"TRE-E002")
        self._device=device
        self._size=w,h
        self._fps=fps
        self._duration=_media_number(maxSeconds,"maxSeconds",1,300)
        self._timeout=_media_number(frameTimeout,"frameTimeout",.25,30)
        self._session=None
        self._closed=False
        _camera_inputs.add(self)

    def _check(self):
        if self._closed:
            raise _tre_error(RuntimeError("TRE camera input is closed"),"TRE-E003")

    def start(self):
        """Explicitly open the selected capture device and begin reading."""
        self._check()
        if self.running():
            raise _tre_error(RuntimeError("TRE camera input is already running"),"TRE-E003")
        if self._session is not None:
            self._session.stop()
        # Bound aggregate active children, not just the memory of one camera.
        if sum(1 for camera_input in tuple(_camera_inputs) if camera_input.running())>=4:
            raise _tre_error(RuntimeError("TRE supports at most four simultaneous camera inputs"),"TRE-E003")
        self._session=_CameraSession(_camera_command(self._device,self._size,self._fps,self._duration),
                                     self._size,self._duration,self._timeout)

    def read(self):
        """Consume the newest complete (width,height,RGBA bytes) or None."""
        self._check()
        return self._session.read() if self._session is not None else None

    def running(self):
        return not self._closed and self._session is not None and self._session.running()

    def format(self):
        return self._size+(self._fps,)

    def received(self):
        if self._session is None:
            return 0
        with self._session.lock:
            return self._session.frames

    def dropped(self):
        if self._session is None:
            return 0
        with self._session.lock:
            return self._session.lost

    def error(self):
        return self._session.error() if self._session is not None else None

    def stop(self):
        """Stop the child process and retain the last completed frame."""
        self._check()
        if self._session is not None:
            self._session.stop()

    def close(self):
        """Release the device/process and discard any pending frame."""
        if not self._closed:
            if self._session is not None:
                self._session.stop()
                self._session=None
            self._closed=True

    def __enter__(self):
        self._check()
        return self

    def __exit__(self,*_):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def openCameraInput(device,size=(640,480),fps=30,*,maxSeconds=60,frameTimeout=5):
    """Configure one local camera. No capture starts until CameraInput.start()."""
    return CameraInput(device,size,fps,maxSeconds=maxSeconds,frameTimeout=frameTimeout)


def _close_camera_inputs():
    import warnings
    for camera_input in tuple(_camera_inputs):
        try:
            camera_input.close()
        except Exception as error:
            # Continue closing other devices even if a driver failed.
            warnings.warn("TRE camera shutdown: "+str(error),RuntimeWarning)


import atexit as _camera_atexit
_camera_atexit.register(_close_camera_inputs)


def muxMedia(video, audio, destination, *, fit="video", overwrite=False, timeout=120):
    """Combine first visual and first audio tracks from two local media files.

    fit="video" keeps the visual timeline, trimming excess sound or padding
    shorter sound with silence. fit="shortest" stops at the earlier track end.
    Both timelines align their first decoded sample/frame at time zero.
    Video and audio are re-encoded for the destination container.
    """
    import sys
    if sys.platform == "emscripten":
        raise _tre_error(RuntimeError("TRE WebGL media muxing requires a browser backend; FFmpeg subprocess is unavailable."), "TRE-E003")
    if sys.platform == "android":
        raise _tre_error(RuntimeError("TRE Android media muxing requires a native video/audio backend, which is not available yet."), "TRE-E003")
    import os
    import tempfile
    video,audio,destination=map(_media_path,(video,audio,destination))
    if not isinstance(fit,str) or fit not in ("video","shortest"):
        raise _tre_error(ValueError("TRE mux fit must be 'video' or 'shortest'"),"TRE-E002")
    if type(overwrite) is not bool:
        raise _tre_error(TypeError("TRE overwrite must be a bool"),"TRE-E001")
    timeout=_media_number(timeout,"timeout",1,600)
    video_format=_media_inputs.get(video.suffix.lower())
    audio_format=_media_inputs.get(audio.suffix.lower())
    output=_media_outputs.get(destination.suffix.lower())
    if video_format is None or audio_format is None or output is None or output[1] is None:
        raise _tre_error(ValueError("TRE mux requires supported local sources and an MP4/MOV/MKV/WebM destination"),
                         "TRE-E002")
    muxer,video_codec,audio_codec=output
    try:
        if destination.is_symlink():
            raise ValueError("TRE destination cannot be a symlink")
        for source in (video,audio):
            if not source.is_file():
                raise FileNotFoundError(str(source))
            if source==destination or (destination.exists() and source.samefile(destination)):
                raise ValueError("TRE cannot overwrite an input media file")
        if destination.exists() and not overwrite:
            raise FileExistsError(str(destination))
        if destination.exists() and not destination.is_file():
            raise ValueError("TRE destination must be a regular file")
    except OSError as error:
        raise _tre_error(error,"TRE-E011")
    except ValueError as error:
        raise _tre_error(error,"TRE-E002")

    _,visual,_=_media_probe(video,video_format,timeout)
    _,_,sound=_media_probe(audio,audio_format,timeout)
    if visual is None or sound is None:
        raise _tre_error(ValueError("TRE mux requires a visual track in video and an audio track in audio"),"TRE-E002")
    width,height=visual.get("width",0),visual.get("height",0)
    if any(v<2 or v>8192 or v%2 for v in (width,height)):
        raise _tre_error(ValueError("TRE mux video dimensions must be even and in 2..8192"),"TRE-E002")
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(prefix=".tre-mux-",suffix=destination.suffix,
                                         dir=destination.parent,delete=False) as stream:
            temporary=stream.name
        args=[_media_tool("ffmpeg"),"-nostdin","-v","error","-xerror","-y",
              "-filter_threads","1","-threads","2"]
        # Input options must be repeated for each source. The path and forced
        # demuxer were validated; MOV external data references stay disabled.
        def add_input(path,demuxer,visual_input):
            args.extend(["-protocol_whitelist","file,pipe","-f",demuxer])
            if demuxer=="mov":
                args.extend(["-enable_drefs","0","-use_absolute_path","0"])
            if visual_input:
                args.append("-noautorotate")
            args.extend(["-i",str(path)])
        add_input(video,video_format,True)
        add_input(audio,audio_format,False)
        args += ["-map",f"0:{visual['index']}","-map",f"1:{sound['index']}",
                 "-map_metadata","-1","-map_chapters","-1",
                 "-vf","setpts=PTS-STARTPTS","-af","asetpts=PTS-STARTPTS"+(",apad" if fit=="video" else ""),
                 "-c:v",video_codec,"-pix_fmt","yuv420p","-threads:v","2",
                 "-c:a",audio_codec,"-ar","48000","-shortest","-t","86400","-sn","-dn"]
        if video_codec=="mpeg4":
            args += ["-q:v","3"]
        args += ["-f",muxer,temporary]
        _media_command(args,timeout)
        _,result_video,result_audio=_media_probe(temporary,_media_inputs[destination.suffix.lower()],timeout)
        if (result_video is None or result_audio is None or
                (result_video.get("width"),result_video.get("height"))!=(width,height)):
            raise _tre_error(RuntimeError("TRE mux output did not contain the expected visual and audio tracks"),
                             "TRE-E003")
        if overwrite:
            os.replace(temporary,destination)
        else:
            os.link(temporary,destination)
            os.unlink(temporary)
        temporary=None
        return str(destination)
    except OSError as error:
        raise _tre_error(error,"TRE-E011")
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


# Application-scoped storage and resource diagnostics
# These helpers manage game-owned files. They are not a sandbox for arbitrary
# Python code or protection against hostile concurrent filesystem mutation.
import os as _storage_os
import stat as _storage_stat
import pathlib as _storage_pathlib
import contextlib as _storage_contextlib
import functools as _storage_functools


def _storage_invalid(message):
    return _tre_error(ValueError("TRE app storage: "+message), "TRE-E002")


def _storage_os_errors(function):
    @_storage_functools.wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except OSError as error:
            if getattr(error,"tre_code",None):
                raise
            raise _tre_error(error,"TRE-E011")
    return wrapped


def _storage_platform():
    import sys
    if sys.platform.startswith("linux") and sys.platform!="android" and not hasattr(sys,"getandroidapilevel"):
        return "linux"
    if sys.platform=="win32":
        return "windows"
    raise _tre_error(RuntimeError("TRE app storage is available on desktop Linux and Windows; mobile/browser storage requires its own app-scoped backend."),"TRE-E003")


def _storage_parts(path, empty=False):
    if not isinstance(path,str):
        raise _tre_error(TypeError("TRE app storage member names must be relative strings with / separators"),"TRE-E001")
    if not path and empty:
        return ()
    try:
        _project_name(path)
    except ValueError as error:
        raise _storage_invalid("unsafe or nonportable relative path") from error
    parts=tuple(path.split("/"))
    if len(parts)>16 or any(p.startswith(".tre-storage-") for p in parts):
        raise _storage_invalid("path exceeds 16 components or uses a reserved staging name")
    return parts


def _storage_identity(info):
    return info.st_dev,info.st_ino


def _storage_check(info, directory=False):
    stat=_storage_stat
    if (stat.S_ISLNK(info.st_mode) or
        getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400)):
        raise _storage_invalid("symbolic links and reparse points are not allowed")
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise _storage_invalid("expected a directory")
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
        raise _storage_invalid("expected a regular file with no other hard links")
    return info


@_storage_os_errors
def appDirectory(appId, kind="data", create=False):
    """Resolve an application-only desktop directory. Creation is opt-in."""
    import re
    if not isinstance(appId,str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,62}[a-z0-9]|[a-z0-9]",appId) or ".." in appId:
        raise _storage_invalid("appId must be 1..64 lowercase ASCII letters/digits, with optional internal ._-")
    _storage_parts(appId)
    if kind not in ("data","cache","config","log","temp"):
        raise _storage_invalid("kind must be data, cache, config, log or temp")
    if type(create) is not bool:
        raise _tre_error(TypeError("TRE appDirectory create must be bool"),"TRE-E001")
    os=_storage_os
    Path=_storage_pathlib.Path
    if _storage_platform()=="windows":
        base=Path(os.environ.get("LOCALAPPDATA",""))
        if not base.is_absolute():
            raise _tre_error(RuntimeError("TRE LOCALAPPDATA is unavailable"),"TRE-E003")
    else:
        home=Path.home()
        names={"data":("XDG_DATA_HOME",home/".local/share"),
               "cache":("XDG_CACHE_HOME",home/".cache"),
               "config":("XDG_CONFIG_HOME",home/".config"),
               "log":("XDG_STATE_HOME",home/".local/state"),
               "temp":("XDG_CACHE_HOME",home/".cache")}
        key,fallback=names[kind]
        value=Path(os.environ.get(key,""))
        base=value if value.is_absolute() else fallback
    # The OS/user-selected base can itself be relocated; establish its
    # canonical location. Never follow links inside TRE/appId/kind.
    base=base.resolve()
    if create:
        base.mkdir(parents=True,exist_ok=True)
    current=base
    for part in ("TRE",appId,kind):
        current=current/part
        if create:
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
        try:
            _storage_check(current.lstat(),True)
        except FileNotFoundError:
            if create:
                raise
    return str(current)


class AppStorage:
    """Bounded local file operations confined to one explicit app directory."""
    @_storage_os_errors
    def __init__(self, appId, kind="data", create=False, *, maxBytes=64*1024**2, maxEntries=4096):
        if type(maxBytes) is not int or not 1<=maxBytes<=256*1024**2:
            raise _storage_invalid("maxBytes must be 1..256 MiB (integer bytes)")
        if type(maxEntries) is not int or not 1<=maxEntries<=10000:
            raise _storage_invalid("maxEntries must be 1..10000")
        self._root=_storage_pathlib.Path(appDirectory(appId,kind,create))
        self._identity=_storage_identity(_storage_check(self._root.lstat(),True))
        self._maxBytes=maxBytes
        self._maxEntries=maxEntries
        self._linux=_storage_platform()=="linux"

    @property
    def root(self):
        """Absolute app directory; not a permission boundary for Python."""
        return str(self._root)

    def _check_root(self):
        for parent in (self._root.parent.parent,self._root.parent):
            _storage_check(parent.lstat(),True)
        if _storage_identity(_storage_check(self._root.lstat(),True))!=self._identity:
            raise _storage_invalid("app root was replaced")

    @_storage_contextlib.contextmanager
    def _directory(self, parts, create=False):
        os=_storage_os
        self._check_root()
        if self._linux:
            flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
            fd=os.open(self._root,flags)
            try:
                if _storage_identity(os.fstat(fd))!=self._identity:
                    raise _storage_invalid("app root was replaced")
                for part in parts:
                    if create:
                        try:
                            os.mkdir(part,0o700,dir_fd=fd)
                        except FileExistsError:
                            pass
                    info=_storage_check(os.stat(part,dir_fd=fd,follow_symlinks=False),True)
                    child=os.open(part,flags,dir_fd=fd)
                    if _storage_identity(os.fstat(child))!=_storage_identity(info):
                        os.close(child)
                        raise _storage_invalid("directory changed during access")
                    os.close(fd)
                    fd=child
                yield fd
            finally:
                os.close(fd)
        else:
            path=self._root
            for part in parts:
                path=path/part
                if create:
                    try:
                        path.mkdir(mode=0o700)
                    except FileExistsError:
                        pass
                _storage_check(path.lstat(),True)
            yield path

    def _name(self,directory,name):
        return (name,{"dir_fd":directory}) if self._linux else (directory/name,{})

    def _stat(self,directory,name,optional=False):
        path,kw=self._name(directory,name)
        try:
            return _storage_os.stat(path,follow_symlinks=False,**kw)
        except FileNotFoundError:
            if not optional:
                raise
            return None

    def _destination(self,directory,name,overwrite):
        if type(overwrite) is not bool:
            raise _tre_error(TypeError("TRE overwrite must be bool"),"TRE-E001")
        info=self._stat(directory,name,True)
        if info is not None:
            if not overwrite:
                raise FileExistsError(name)
            _storage_check(info)

    @_storage_os_errors
    def mkdir(self,path,parents=False):
        """Create a new app-relative directory. Existing regular dirs are okay."""
        if type(parents) is not bool:
            raise _tre_error(TypeError("TRE parents must be bool"),"TRE-E001")
        parts=_storage_parts(path)
        if parents:
            with self._directory(parts,True):
                return None
        with self._directory(parts[:-1]) as directory:
            name,kw=self._name(directory,parts[-1])
            try:
                _storage_os.mkdir(name,0o700,**kw)
            except FileExistsError:
                _storage_check(self._stat(directory,parts[-1]),True)

    @_storage_os_errors
    def list(self,path="",recursive=False):
        """Sorted (relative path, 'file'/'directory', size or None) rows."""
        if type(recursive) is not bool:
            raise _tre_error(TypeError("TRE recursive must be bool"),"TRE-E001")
        prefix=_storage_parts(path,True)
        rows=[]
        def walk(parts):
            if len(parts)>16:
                raise _storage_invalid("directory depth exceeds 16")
            with self._directory(parts) as directory:
                with _storage_os.scandir(directory) as scan:
                    for entry in scan:
                        rel=parts+(entry.name,)
                        _storage_parts("/".join(rel))
                        # On Windows DirEntry.stat omits inode/link counts; use a real stat.
                        info=self._stat(directory,entry.name)
                        folder=_storage_stat.S_ISDIR(info.st_mode)
                        _storage_check(info,folder)
                        if len(rows)>=self._maxEntries:
                            raise _storage_invalid("enumeration exceeds maxEntries")
                        rows.append(("/".join(rel),"directory" if folder else "file",None if folder else info.st_size))
                        if recursive and folder:
                            walk(rel)
        walk(prefix)
        return sorted(rows)

    @_storage_os_errors
    def read(self,path,*,text=False):
        """Read one bounded regular file as bytes or strict UTF-8 text."""
        if type(text) is not bool:
            raise _tre_error(TypeError("TRE text must be bool"),"TRE-E001")
        with self._reader(path) as (stream, size):
            data=stream.read(size+1)
            if len(data)!=size:
                raise _storage_invalid("file size changed during read")
        if text:
            try:
                return data.decode("utf-8")
            except UnicodeError as error:
                raise _storage_invalid("file is not valid UTF-8 text") from error
        return data

    @_storage_contextlib.contextmanager
    def _reader(self,path):
        parts=_storage_parts(path)
        os=_storage_os
        with self._directory(parts[:-1]) as directory:
            checked=_storage_check(self._stat(directory,parts[-1]))
            if checked.st_size>self._maxBytes:
                raise _storage_invalid("file exceeds maxBytes")
            name,kw=self._name(directory,parts[-1])
            flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)
            # O_NONBLOCK prevents a swapped FIFO from hanging Linux open.
            flags|=getattr(os,"O_NONBLOCK",0)
            fd=os.open(name,flags,**kw)
            with os.fdopen(fd,"rb") as stream:
                opened=_storage_check(os.fstat(stream.fileno()))
                if _storage_identity(opened)!=_storage_identity(checked):
                    raise _storage_invalid("file changed during access")
                if opened.st_size>self._maxBytes:
                    raise _storage_invalid("file exceeds maxBytes")
                yield stream,opened.st_size

    @_storage_os_errors
    def write(self,path,data,*,overwrite=False):
        """Atomically publish bounded bytes or UTF-8 text; no overwrite by default."""
        if isinstance(data,str):
            if len(data)>self._maxBytes:
                raise _storage_invalid("data exceeds maxBytes")
            try:
                data=data.encode("utf-8")
            except UnicodeError as error:
                raise _storage_invalid("invalid UTF-8 text") from error
        elif isinstance(data,(bytes,bytearray,memoryview)):
            if memoryview(data).nbytes>self._maxBytes:
                raise _storage_invalid("data exceeds maxBytes")
            data=bytes(data)
        else:
            raise _tre_error(TypeError("TRE write accepts bytes, bytearray, memoryview or text"),"TRE-E001")
        if len(data)>self._maxBytes:
            raise _storage_invalid("data exceeds maxBytes")
        return self._publish(path,(data,),overwrite)

    def _publish(self,path,chunks,overwrite):
        import secrets
        os=_storage_os
        total=0
        parts=_storage_parts(path)
        with self._directory(parts[:-1]) as directory:
            self._destination(directory,parts[-1],overwrite)
            temporary=".tre-storage-"+secrets.token_hex(16)
            stage,kw=self._name(directory,temporary)
            dest,dkw=self._name(directory,parts[-1])
            fd=os.open(stage,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600,**kw)
            try:
                with os.fdopen(fd,"wb") as stream:
                    for chunk in chunks:
                        total+=len(chunk)
                        if total>self._maxBytes:
                            raise _storage_invalid("file exceeds maxBytes")
                        stream.write(chunk)
                    stream.flush()
                    os.fsync(stream.fileno())
                self._destination(directory,parts[-1],overwrite)
                if self._linux:
                    if overwrite:
                        os.replace(stage,dest,src_dir_fd=directory,dst_dir_fd=directory)
                    else:
                        os.link(stage,dest,src_dir_fd=directory,dst_dir_fd=directory,follow_symlinks=False)
                        os.unlink(stage,dir_fd=directory)
                elif overwrite:
                    os.replace(stage,dest)
                else:
                    os.rename(stage,dest)
            finally:
                try:
                    os.unlink(stage,**kw)
                except FileNotFoundError:
                    pass
        return total

    @_storage_os_errors
    def copy(self,source,destination,*,overwrite=False):
        """Bounded atomic file copy within this app root."""
        _storage_parts(source); _storage_parts(destination)
        if _project_name(source)==_project_name(destination):
            raise _storage_invalid("source and destination must differ")
        with self._reader(source) as (stream,size):
            def chunks():
                remaining=size
                while remaining:
                    data=stream.read(min(remaining,256*1024))
                    if not data:
                        raise _storage_invalid("file shrank during copy")
                    remaining-=len(data)
                    yield data
                if stream.read(1):
                    raise _storage_invalid("file grew during copy")
            return self._publish(destination,chunks(),overwrite)

    @_storage_os_errors
    def move(self,source,destination,*,overwrite=False):
        """Atomic same-filesystem file move; no fallback copy/delete."""
        os=_storage_os
        src=_storage_parts(source)
        dst=_storage_parts(destination)
        if _project_name(source)==_project_name(destination):
            raise _storage_invalid("source and destination must differ")
        with self._directory(src[:-1]) as a,self._directory(dst[:-1]) as b:
            info=_storage_check(self._stat(a,src[-1]))
            if info.st_size>self._maxBytes:
                raise _storage_invalid("file exceeds maxBytes")
            self._destination(b,dst[-1],overwrite)
            existing=self._stat(b,dst[-1],True)
            if existing is not None and _storage_identity(existing)==_storage_identity(info):
                raise _storage_invalid("source and destination refer to the same file")
            if self._linux:
                if overwrite:
                    os.replace(src[-1],dst[-1],src_dir_fd=a,dst_dir_fd=b)
                else:
                    import errno
                    try:
                        import ctypes
                    except ImportError as error:
                        raise OSError(errno.ENOSYS,"Atomic no-overwrite move requires ctypes") from error
                    library=ctypes.CDLL(None,use_errno=True)
                    rename=getattr(library,"renameat2",None)
                    if rename is None:
                        raise OSError(errno.ENOSYS,"Atomic no-overwrite move unavailable")
                    rename.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
                    rename.restype=ctypes.c_int
                    if rename(a,os.fsencode(src[-1]),b,os.fsencode(dst[-1]),1):
                        code=ctypes.get_errno()
                        raise OSError(code,os.strerror(code),destination)
            elif overwrite:
                os.replace(a/src[-1],b/dst[-1])
            else:
                os.rename(a/src[-1],b/dst[-1])
        return None

    @_storage_os_errors
    def space(self):
        """Filesystem capacity for this root and configured operation limits."""
        import shutil
        self._check_root()
        usage=shutil.disk_usage(self._root)
        return {"total":usage.total,"free":usage.free,
                "maxBytes":self._maxBytes,"maxEntries":self._maxEntries}


def openAppStorage(appId,kind="data",create=False,*,maxBytes=64*1024**2,maxEntries=4096):
    return AppStorage(appId,kind,create,maxBytes=maxBytes,maxEntries=maxEntries)


def systemInfo():
    """Non-identifying resource facts; no telemetry or raw environment data."""
    import os
    import platform
    import sys
    _storage_platform()
    total=available=None
    if sys.platform=="win32":
        try:
            import ctypes
            class Memory(ctypes.Structure):
                _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[
                    (name,ctypes.c_ulonglong) for name in
                    ("total","available","pageTotal","pageAvailable","virtualTotal","virtualAvailable","extended")]
            value=Memory()
            value.length=ctypes.sizeof(value)
            kernel=ctypes.WinDLL("kernel32",use_last_error=True)
            kernel.GlobalMemoryStatusEx.argtypes=[ctypes.POINTER(Memory)]
            kernel.GlobalMemoryStatusEx.restype=ctypes.c_int
            if kernel.GlobalMemoryStatusEx(ctypes.byref(value)):
                total,available=int(value.total),int(value.available)
        except (ImportError,OSError,AttributeError):
            pass
    elif sys.platform.startswith("linux") and not hasattr(sys,"getandroidapilevel"):
        try:
            # Only these aggregate RAM facts, never arbitrary procfs reads.
            with open("/proc/meminfo","rt",encoding="ascii") as stream:
                for line in stream:
                    key,_,raw=line.partition(":")
                    if key=="MemTotal":
                        total=int(raw.split()[0])*1024
                    elif key=="MemAvailable":
                        available=int(raw.split()[0])*1024
                    if total is not None and available is not None:
                        break
        except (OSError,ValueError,IndexError):
            pass
    logical=os.cpu_count()
    usable=getattr(os,"process_cpu_count",lambda:None)()
    if usable is None and hasattr(os,"sched_getaffinity"):
        try:
            usable=len(os.sched_getaffinity(0))
        except OSError:
            pass
    if usable is None:
        usable=logical
    graphics=None
    displays=None
    if running():
        graphics=gpuCapabilities()
        try:
            displays=monitorCount()
        except RuntimeError:
            pass
    return {"platform":platform.system(),"architecture":platform.machine(),
            "python":platform.python_version(),"bits":64 if sys.maxsize>2**32 else 32,
            "logicalCPU":logical,"availableCPU":usable,"ramTotal":total,"ramAvailable":available,
            "displayCount":displays,"graphics":graphics}

# Compatibility is opt-in. Existing applications keep the original native
# validation, explicit GPU selection and quality settings.
_compat = {"profile":None,"mesa":None,"silent":False,"attempts":[],"effective":None}
_start_native = start
_gpu_native = setGPU
_gpu_explicit = False

def setGPU(*args, **kwargs):
    global _gpu_explicit
    result = _gpu_native(*args, **kwargs)
    if not _compatState()[0]:
        _gpu_explicit = bool(args and args[0] is not None or kwargs.get("index") is not None)
    return result

def setCompatibility(profile="auto", *, mesa=None, silent=True):
    """Choose an optional start policy before opening the main window."""
    import os, sys
    if _compatState()[0]:
        raise RuntimeError("Call setCompatibility before start().")
    if profile not in (None,"auto","legacy","mobile","modern") or type(silent) is not bool:
        raise ValueError("Select auto, legacy, mobile, modern or None and a boolean silent option.")
    if mesa is not None and mesa is not False:
        if sys.platform == "win32":
            from pathlib import Path
            dll = Path(os.fspath(mesa))
            if not dll.is_absolute() or dll.name.lower()!="opengl32.dll" or not dll.is_file():
                raise ValueError("Select the absolute path to a trusted Mesa opengl32.dll.")
            mesa=str(dll.resolve())
        elif not (sys.platform.startswith("linux") and mesa is True):
            raise ValueError("Use mesa=True on Linux or a trusted DLL path on Windows.")
    _compat.update(profile=profile, mesa=mesa, silent=bool(profile and silent), attempts=[], effective=None)
    _compatPolicy(profile is not None,_compat["silent"],0)

def _start_compatible(args,kwargs):
    import os, sys
    from contextlib import contextmanager
    linux=sys.platform.startswith("linux") and not hasattr(sys,"getandroidapilevel")
    desktop=linux or sys.platform=="win32"
    # Never override the player's explicit display or graphics selection.
    drivers=[None]
    if linux and not os.environ.get("SDL_VIDEODRIVER"):
        if os.environ.get("WAYLAND_DISPLAY"): drivers.append("wayland")
        if os.environ.get("DISPLAY"): drivers.append("x11")
    attempts=_compat["attempts"]=[]
    choices=[None]
    if desktop and not _gpu_explicit:
        choices=["discrete"] # The native selector also retries the default adapter.
        if _compat["mesa"]: choices.append("mesa")
    @contextmanager
    def select_driver(name):
        before=os.environ.get("SDL_VIDEODRIVER")
        if name: os.environ["SDL_VIDEODRIVER"]=name
        try: yield
        finally:
            if name:
                if before is None:os.environ.pop("SDL_VIDEODRIVER",None)
                else:os.environ["SDL_VIDEODRIVER"]=before
    for adapter in choices:
        for driver in drivers:
            try:
                if adapter=="discrete": _gpu_native("discrete")
                elif adapter=="mesa":
                    if linux:_gpu_native("mesa")
                    else:_gpu_native("mesa",path=_compat["mesa"])
                with select_driver(driver): _start_native(*args,**kwargs)
                return
            except RuntimeError as exc:
                if _compatState()[0]:raise
                attempts.append((driver or "default",adapter or "configured",str(exc)))
                if adapter==choices[-1] and driver==drivers[-1]:
                    if desktop and not _gpu_explicit:_gpu_native()
                    exc.add_note("TRE initialization attempts: "+repr(attempts))
                    raise

def start(*args,**kwargs):
    if not _compat["profile"] or _compatState()[0]:
        return _start_native(*args,**kwargs)
    _start_compatible(args,kwargs)
    try:
        gl=gpuCapabilities()
        profile=_compat["profile"]
        if profile=="auto":
            software=any(x in gl["renderer"].lower() for x in ("llvmpipe","softpipe","swiftshader","basic render"))
            profile="mobile" if gl["profile"]!="core" else (
                "legacy" if software or gl["limits"]["max_texture_size"]<4096 else "modern")
        _compat["effective"]=profile
        if profile in ("mobile","legacy"):
            budget=32 if profile=="mobile" else 48
            _compatPolicy(True,_compat["silent"],512 if profile=="mobile" else 1024)
            setTextureCache(budget)
            setMeshCache(budget)
            setLightLimit(8)
            if not gl["limits"]["max_texture_buffer_texels"] or profile=="legacy":
                setGpuSkinning(False)
            setDynamicResolution(True,targetFPS=60,minScale=.5,maxScale=.8 if profile=="mobile" else 1.)
        elif gl["limits"]["max_texture_size"]<2048:
            _compatPolicy(True,_compat["silent"],1024)
    except Exception:
        quit()
        raise

def capabilities():
    """Return actual context data and the selected compatibility policy."""
    import sys
    alive,driver,skin,shadow,silent=_compatState()
    gl=gpuCapabilities() if alive else None
    return {"profile":_compat["profile"],"effective":_compat["effective"] if alive else None,
            "videoDriver":driver,"graphics":gl,"gpuSkinning":bool(alive and skin),
            "gpuRayTracing":bool(gl and gl["profile"]=="core"),"silentOutput":silent,
            "shadowSize":shadow if alive else None,"attempts":list(_compat["attempts"]),
            "androidMedia":sys.platform=="android" and "_androidRequest" in globals()}

def safeArea():
    """Return the visible content rectangle in top-left render coordinates."""
    w,h=resolution()
    if "_androidRequest" not in globals():return (0,0,w,h)
    ww,hh,l,t,r,b=map(int,_androidRequest("insets",b"").decode().split())
    if ww<=0 or hh<=0:return (0,0,w,h)
    scale=min(ww/w,hh/h)
    def edges(size,screen,first,last):
        bar=(screen-size*scale)*.5
        a=min(size,max(0,_math.ceil((first-bar)/scale-1e-6)))
        z=max(a,min(size,_math.floor((screen-last-bar)/scale+1e-6)))
        return a,z-a
    x,width=edges(w,ww,l,r)
    y,height=edges(h,hh,t,b)
    return x,y,width,height

def androidMedia(action="status",path=None):
    """Start full-screen native video or request a photo. Poll status on the game thread."""
    import os
    if action not in ("status","video","photo","stop"): raise ValueError("Unknown Android media action")
    if "_androidRequest" not in globals():
        if action=="status":return "unavailable"
        raise RuntimeError("Android Activity required")
    if action=="video":
        path=os.path.realpath(os.fspath(path))
        if not os.path.isfile(path): raise FileNotFoundError(path)
    elif path is not None:raise ValueError("Only video accepts a path")
    return _androidRequest(action,(path or "").encode("utf-8")).decode("utf-8")

# Stella Octangula V2. Optional services stay dormant until a game uses them.
import weakref as _weakref
_maps = _weakref.WeakSet()
_input_epoch = 0
_profile = None
_profile_sprite = None
_loading = []
_owned = []
_persistent = []
_scene_registry = {}


class InputMap:
    """Action bindings by context. Each selected window gets its own input history."""
    def __init__(self, path=None, *, deadzone=.18):
        if not 0 <= deadzone < 1:
            raise ValueError("deadzone must be in [0,1)")
        _maps.add(self)
        self.deadzone = deadzone
        self.clear()
        if path is not None:
            data = loadGame(path)
            if data.get("version") != 1:
                raise ValueError("Unsupported input map")
            for group, bindings in data["contexts"].items():
                for name, keys in bindings.items():
                    self.bind(name, keys, context=group)
            self.context(data["active"])
            self.deadzone = float(data.get("deadzone",deadzone))
            if not 0 <= self.deadzone < 1:
                raise ValueError("deadzone must be in [0,1)")

    def clear(self):
        self._contexts = {"game": {}}
        self._active = "game"
        self._state = {}

    def context(self, name):
        if not isinstance(name, str) or not name:
            raise ValueError("Expected context name")
        if self._active != name:
            self._state.clear()
        self._active = name
        self._contexts.setdefault(name, {})

    def bind(self, name, keys, *, context=None):
        if isinstance(keys, str):
            keys = [keys]
        bindings = tuple(keys)
        if not isinstance(name, str) or not name or not all(isinstance(k, str) and k for k in bindings):
            raise ValueError("Expected an action name and input names")
        for k in bindings:
            if k.startswith("touch:"):
                bounds = tuple(map(float, k[6:].split(",")))
                if len(bounds)!=4 or not (0<=bounds[0]<bounds[2]<=1 and 0<=bounds[1]<bounds[3]<=1):
                    raise ValueError("Use touch:left,top,right,bottom in normalized coordinates")
        self._contexts.setdefault(context or self._active, {})[name] = bindings
        self._state.clear()

    def save(self, path):
        saveGame(path, {"version":1, "deadzone":self.deadzone, "contexts":self._contexts, "active":self._active})

    def _sample(self, name):
        key = (currentWindow(), name)
        prev = self._state.get(key)
        if prev and prev[0] == _input_epoch:
            return prev
        was = bool(prev and prev[1] and prev[0]+1 == _input_epoch)
        v, edge = 0., False
        if windowFocused():
            pads = None
            for token in self._contexts[self._active].get(name, ()):
                if token.startswith("touch:"):
                    x0,y0,x1,y1 = map(float, token[6:].split(","))
                    active = any(x0<=x<=x1 and y0<=y<=y1 for _,_,x,y,_ in touchPoints())
                    v = max(v, float(active))
                elif token.startswith(("gamepad_", "axis:")):
                    if pads is None:
                        pads = controllers()
                    for pad, _ in pads:
                        if token.startswith("axis:"):
                            axis = token[5:]
                            value = controllerAxis(pad,axis.lstrip("+-"))
                            if axis.startswith("-"):
                                value = -value
                            v = max(v, (value-self.deadzone)/(1-self.deadzone))
                        else:
                            v = max(v, float(controllerDown(pad,token[8:])))
                            edge |= controllerPressed(pad,token[8:])
                elif token.startswith("mouse:"):
                    button = int(token[6:]) if token[6:].isdigit() else token[6:]
                    v = max(v, float(mouseBTDown(button)))
                    edge |= mouseBTPressed(button)
                else:
                    v = max(v, float(keyDown(token)))
                    edge |= keyPressed(token)
        state = (_input_epoch, v, not was and (bool(v) or edge), was and not v)
        self._state[key] = state
        return state

    def value(self, name):
        return self._sample(name)[1]

    def down(self, name):
        return bool(self.value(name))

    def pressed(self, name):
        return self._sample(name)[2]

    def released(self, name):
        return self._sample(name)[3]


_global_actions = InputMap()


def inputMap(path=None, *, deadzone=.18):
    return InputMap(path, deadzone=deadzone)


def bindAction(name, keys, *, context=None):
    _global_actions.bind(name, keys, context=context)


def actionContext(name):
    _global_actions.context(name)


def actionPressed(name):
    return _global_actions.pressed(name)


def actionDown(name):
    return _global_actions.down(name)


def actionReleased(name):
    return _global_actions.released(name)


def actionAxis(negative, positive):
    return _global_actions.value(positive) - _global_actions.value(negative)


def _close_owned(items):
    pending = items[:]
    items.clear()
    first = None
    for obj, cleanup in reversed(pending):
        try:
            cleanup()
        except Exception as exc:
            if first is None:
                first = exc
    if first is not None:
        raise first


def own(resource, cleanup=None, *, persistent=False):
    """Release this resource in reverse registration order when leaving its scope."""
    if cleanup is None:
        for name in ("close", "cancel", "unload"):
            fn = getattr(resource, name, None)
            if callable(fn):
                cleanup = fn
                break
    if not callable(cleanup):
        raise TypeError("Supply a zero-argument cleanup callback")
    if any(x is resource for group in (_owned, _persistent) for x,_ in group):
        raise ValueError("Resource already has an owner")
    (_persistent if persistent else _owned).append((resource, cleanup))
    return resource


def registerScene(name, factory):
    if not isinstance(name,str) or not name or not callable(factory):
        raise TypeError("Expected a non-empty scene name and callable")
    _scene_registry[name] = factory


def changeScene(name):
    setScene(_scene_registry[name])


def loadScene(name, factory=None):
    if factory is not None:
        registerScene(name, factory)
    changeScene(name)


def unloadScene(name=None):
    global _scene
    if name is not None and (name not in _scene_registry or _scene_registry[name] is not _scene):
        raise ValueError("Only the active scene can be unloaded")
    _scene = None
    _leave()


class Preload:
    """A bounded priority queue. GPU work remains on the graphics thread."""
    def __init__(self, entries, budget, persistent):
        if type(budget) is not int or budget < 1:
            raise ValueError("perFrame must be a positive integer")
        self._queue = sorted(entries, key=lambda row: -row.get("priority",0))
        self._active = []
        self._results = {}
        self._error = None
        self._closed = False
        self._count = len(entries)
        self._budget = budget
        self._bytes = self._decoded = 0
        import os
        names = set()
        for e in self._queue:
            name = e.get("name", e["path"])
            if name in names or e["kind"] not in ("texture","image","model","sound","font"):
                raise ValueError("Use unique asset names and supported kinds")
            self._bytes += os.path.getsize(e["path"])
            names.add(name)
        self._fill()
        if self._count:
            _loading.append(self)
        own(self,persistent=persistent)

    def _fill(self):
        while self._queue and len(self._active)<4:
            row = self._queue.pop(0)
            task = loadAsync(row["kind"], row["path"], options=row.get("options"))
            self._active.append((row.get("name",row["path"]),task))

    def _pump(self):
        if self._closed:
            return
        try:
            available = [p for p in self._active if p[1].ready()]
            for item in available[:self._budget]:
                asset = item[1].result()
                self._results[item[0]] = asset
                if hasattr(asset,"size") and callable(asset.size):
                    size = asset.size()
                    if isinstance(size,tuple) and len(size)==2:
                        self._decoded += int(size[0]*size[1]*4)
                self._active.remove(item)
            self._fill()
        except Exception as exc:
            self._error = exc
        if self.ready() and self in _loading:
            _loading.remove(self)

    def progress(self):
        return {"finished":len(self._results),"total":self._count,
                "sourceBytes":self._bytes,"estimatedRgbaBytes":self._decoded,"cancelled":self._closed}

    def ready(self):
        return self._closed or self._error is not None or len(self._results)==self._count

    def result(self):
        if self._closed:
            raise RuntimeError("Preload closed")
        if self._error:
            raise self._error
        if not self.ready():
            raise RuntimeError("Preload is still running. Continue calling flip()")
        return dict(self._results)

    def close(self):
        if self in _loading:
            _loading.remove(self)
        self._closed = True
        for _,task in self._active:
            task._future.cancel()
        self._active.clear()
        self._queue.clear()
        self._results.clear()


def preload(source, *, perFrame=2, persistent=False):
    """Accept a directory, JSON manifest, or list of asset specifications."""
    from pathlib import Path
    if isinstance(source,(str,Path)):
        path = Path(source)
        if path.is_dir():
            kinds = {"png":"texture","jpg":"texture","jpeg":"texture","webp":"texture",
                     "obj":"model","gltf":"model","glb":"model","ttf":"font",
                     "wav":"sound","ogg":"sound","mp3":"sound"}
            source = [{"kind":kinds[p.suffix[1:].lower()],"path":str(p),"name":p.relative_to(path).as_posix()}
                      for p in sorted(path.rglob("*")) if p.is_file() and p.suffix[1:].lower() in kinds]
        else:
            source = [dict(row,name=row.get("name",row["path"]),path=str(path.parent/row["path"])) for row in loadGame(path)]
    return Preload([dict(row) for row in source], perFrame, persistent)


def warmup(draw=None, *, upscaling=False, rayTracing=False):
    """Prepare only selected GPU paths and optionally draw into a disposable target."""
    if draw is not None and not callable(draw):
        raise TypeError("Expected a drawing callback")
    _prepareGraphics(bool(upscaling),bool(rayTracing))
    if draw is not None:
        target = createRenderTarget(64,64)
        try:
            target.capture(draw)
        finally:
            target.unload()


_profile_windows = {}
_profile_previous = {}


def _profileWindow(traced):
    if _profile is None:
        return
    window = currentWindow()
    stats = renderStats()
    row = _profile_windows.setdefault(window, {"window":window,"resolution":resolution(),
                                             "render":{}, "ray":None})
    for key in ("hudDraws","hudItems","drawCalls","visibleModels","hudTextureBreaks",
                "hudCapacityBreaks","hudStateBreaks","draws3D","rayTracingMs","triangles"):
        delta = stats[key]-_profile_previous.get(key,0)
        _profile_previous[key] = stats[key]
        row["render"][key] = row["render"].get(key,0)+delta
    if traced:
        row["ray"] = rayTracingInfo()
    if "cache" not in row:
        row["cache"] = cacheStats()


def setProfiler(enabled=True, *, frames=240, thresholdMs=16.67):
    global _profile, _profile_time
    import collections, time
    _profile_time = time.perf_counter()
    _profileEnabled(bool(enabled))
    _profile_windows.clear()
    _profile_previous.clear()
    if type(frames) is not int or not 1<=frames<=10000 or not 0<thresholdMs<1e6:
        raise ValueError("Use 1..10000 frames and a positive finite threshold")
    if not enabled:
        showProfiler(False)
    _profile = (collections.deque(maxlen=frames),thresholdMs) if enabled else None


def _profile_update():
    history, limit = _profile
    stats = renderStats()
    global _profile_time
    import time
    now = time.perf_counter()
    ms = (now-_profile_time)*1000
    _profile_time = now
    windows = list(_profile_windows.values())
    _profile_windows.clear()
    _profile_previous.clear()
    history.append({"windows":windows,"frame":_input_epoch, "window":currentWindow(), "ms":ms,
                    "slow":ms>limit, "resolution":resolution(), "render":stats,
                    "hint":"Use atlas() for alternating HUD textures" if stats["hudTextureBreaks"]>=32 else "",
                    "ray":rayTracingInfo(), "cache":cacheStats()})


def profilerReport(path=None):
    import copy
    rows = copy.deepcopy(list(_profile[0])) if _profile else []
    times = sorted(r["ms"] for r in rows)
    report = {"frames":rows, "slowFrames":sum(r["slow"] for r in rows)}
    for p in (50,95,99):
        report["p"+str(p)+"Ms"] = times[_math.ceil(p*len(times)/100)-1] if times else 0.
    if path is not None:
        saveGame(path, report)
    return report


def showProfiler(enabled=True):
    global _profile_sprite
    if enabled and _profile is None:
        setProfiler()
    if not enabled:
        _profile_sprite = None
    _profileOverlayEnabled(bool(enabled))


def _profileOverlay():
    global _profile_sprite
    if _profile is None or not _profile[0]:
        return
    if _profile_sprite is None:
        _profile_sprite = loadHud("square")
    w,h = resolution()
    rows = list(_profile[0])[-min(120,max(1,w//3)):]
    limit = _profile[1]
    sizes = [(2,max(1,min(h//3,int(r["ms"]*25/limit)))) for r in rows]
    _profile_sprite.renderInstances([(i*3,h-sz[1]) for i,sz in enumerate(sizes)],sizes=sizes,
        colors=[(255,95,50) if r["slow"] else (60,220,160) for r in rows])

# Each group is a private Python package. Relative imports use normal Python
# semantics without adding a project's paths or names to the global search path.
_script_groups = []
_package_serial = 0
_script_dispatch = False


class ScriptGroup:
    """A set of trusted game modules managed by loadScripts()."""

    def __init__(self, root, shared):
        import sys, types
        from importlib.machinery import ModuleSpec
        from pathlib import Path
        self._project = root if isinstance(root, Project) else None
        self._root = Path(root.root if self._project else root).resolve(strict=True)
        if not self._root.is_dir():
            raise NotADirectoryError(str(self._root))
        self.shared = {} if shared is None else shared
        self._entries = {}
        self._closed = self._closing = False
        self._events = []
        global _package_serial
        _package_serial += 1
        self._period = 0
        self._prefix = f"_tre_scripts_{id(self):x}_{_package_serial}"
        pkg = types.ModuleType(self._prefix)
        pkg.__package__ = self._prefix
        pkg.__path__ = [str(self._root)]
        pkg.__spec__ = ModuleSpec(self._prefix, None, is_package=True)
        pkg.__spec__.submodule_search_locations = pkg.__path__
        sys.modules[self._prefix] = pkg

    @property
    def root(self):
        if self._closed:
            raise RuntimeError("TRE script group is closed")
        return self._project.root if self._project else str(self._root)

    def _check(self):
        if self._closed or self._closing:
            raise RuntimeError("TRE script group is closed")
        if self._project:
            self._project.root

    @staticmethod
    def _key(name):
        if not isinstance(name, str):
            raise TypeError("TRE expected a module name or relative .py path")
        key = name.removesuffix(".py").replace("\\", "/").replace("/", ".")
        if not all(part.isidentifier() and part != "__init__" for part in key.split(".")):
            raise ValueError(f"TRE invalid script name {name!r}")
        return key

    def add(self, name):
        """Import a script now. Its first start runs at the next real flip."""
        import importlib
        self._check()
        key = self._key(name)
        if key in self._entries:
            raise ValueError(f"TRE script already registered: {key}")
        module = importlib.import_module("." + key, self._prefix)
        hooks = {}
        for stage in ("start", "fixed_update", "update", "on_event", "render", "stop"):
            fn = getattr(module, stage, None)
            if fn is not None:
                if not callable(fn):
                    raise TypeError(f"TRE expected callable {key}.{stage}")
                hooks[stage] = fn
        if not hooks:
            raise ValueError(f"TRE {key} has no start, fixed_update, update, on_event, render or stop hook")
        self._entries[key] = _Script(module, hooks)
        if self in _script_groups:
            _syncFixed()
        return module

    def _stamp(self):
        import sys
        signatures = {}
        for key, mod in tuple(sys.modules.items()):
            if key.startswith(self._prefix + ".") and getattr(mod, "__file__", None):
                path = mod.__file__
                try:
                    import os
                    stat = os.stat(path)
                    signatures[path] = (stat.st_mtime_ns, stat.st_size)
                except OSError:
                    signatures[path] = None
        return signatures

    def watch(self, enabled=True, *, interval=.25):
        """Watch this group's modules and reload changed source before the next start phase."""
        import time
        self._check()
        interval = _finite_number(interval)
        if interval < .05:
            raise ValueError("interval must be at least 0.05 s")
        self._period = interval if enabled else 0
        self._deadline = time.monotonic()+interval
        self._files = self._stamp() if enabled else {}

    def _poll(self):
        import time, warnings
        if self._period and time.monotonic() >= self._deadline:
            self._deadline = time.monotonic()+self._period
            stamp = self._stamp()
            if stamp != self._files:
                self._files = stamp
                try:
                    self.reload()
                except Exception as error:
                    warnings.warn(f"TRE reload failed in {self._root}: {error}", RuntimeWarning)

    def reload(self):
        """Reimport the group, including relative imports, preserving shared state and enabled flags."""
        import sys, importlib
        from importlib.machinery import PathFinder, SourceFileLoader
        self._check()
        if _script_dispatch:
            raise RuntimeError("Call reload() outside a script callback or use watch()")
        # Always read fresh source, even for identical file sizes in the same second.
        class Fresh(SourceFileLoader):
            def get_code(loader, fullname):
                return loader.source_to_code(loader.get_data(loader.path), loader.path)

        class Finder:
            def find_spec(finder, fullname, path=None, target=None):
                if fullname.startswith(candidate._prefix + "."):
                    spec = PathFinder.find_spec(fullname, path)
                    if spec and isinstance(spec.loader, SourceFileLoader):
                        spec.loader = Fresh(fullname, spec.origin)
                    return spec

        candidate = ScriptGroup(self._project or self._root, self.shared)
        finder = Finder()
        sys.meta_path.insert(0, finder)
        try:
            importlib.invalidate_caches()
            for key, old in self._entries.items():
                candidate.add(key)
                candidate._entries[key].enabled = old.enabled
        except BaseException:
            candidate.close()
            raise
        finally:
            sys.meta_path.remove(finder)
        self._closing = True
        try:
            for key, old in reversed(self._entries.items()):
                if old.started:
                    old.call(key, "stop", self)
                    old.started = False
            self._prefix, candidate._prefix = candidate._prefix, self._prefix
            self._entries, candidate._entries = candidate._entries, self._entries
            self._events.clear()
            self._files = self._stamp()
        finally:
            self._closing = False
            candidate.close()
            _syncFixed()


    def emit(self, name, data=None):
        """Queue a group-local event for the next dispatch before rendering."""
        self._check()
        if not isinstance(name, str):
            raise TypeError("TRE event name must be a string")
        if not name.strip():
            raise ValueError("TRE event name cannot be empty")
        self._events.append((name, data))

    def get(self, name):
        if not self._closing:
            self._check()
        return self._entries[self._key(name)].module

    def enable(self, name, on=True):
        self._check()
        self._entries[self._key(name)].enabled = bool(on)

    def remove(self, name):
        self._check()
        key = self._key(name)
        item = self._entries.pop(key)
        _syncFixed()
        if item.started:
            item.call(key, "stop", self)

    def close(self):
        import sys
        if self._closed or self._closing:
            return
        self._closing = True
        if self in _script_groups:
            _script_groups.remove(self)
            _scriptsActive(bool(_script_groups))
            _syncFixed()
        for scope in (_owned, _persistent):
            scope[:] = [pair for pair in scope if pair[0] is not self]
        try:
            first = None
            for key, item in reversed(self._entries.items()):
                if item.started:
                    try:
                        item.call(key, "stop", self)
                    except BaseException as exc:
                        if first is None:
                            first = exc
            if first is not None:
                raise first
        finally:
            self._closed = True
            self._closing = False
            self._entries.clear()
            self._events.clear()
            for name in tuple(sys.modules):
                if name == self._prefix or name.startswith(self._prefix + "."):
                    sys.modules.pop(name, None)
            self._project = None


class _Script:
    def __init__(self, module, hooks):
        self.module, self.hooks = module, hooks
        self.enabled, self.started = True, False

    def call(self, key, stage, *args):
        fn = self.hooks.get(stage)
        if fn is not None:
            try:
                fn(*args)
            except BaseException as exc:
                exc.add_note(f"TRE script {key}.{stage} ({self.module.__file__})")
                raise


def loadScripts(root, *names, shared=None, persistent=False, watch=False):
    """Load trusted modules under a directory or an open Project, in order."""
    if shared is not None and not isinstance(shared, dict):
        raise TypeError("TRE shared must be a dictionary")
    group = ScriptGroup(root, shared)
    try:
        for name in names:
            group.add(name)
        own(group, persistent=persistent)
        _script_groups.append(group)
        _scriptsActive(True)
        _syncFixed()
        if watch:
            group.watch()
        return group
    except BaseException:
        group.close()
        raise


def _dispatchScriptEvents(groups):
    # Freeze all queues together. A handler may enqueue into any group,
    # but cannot trigger a recursive handler chain during this flip.
    batches = []
    for group, entries in groups:
        if group._events:
            batches.append((group, entries, group._events))
            group._events = []
    for group, entries, events in batches:
        for name, data in events:
            if group._closed:
                break
            for key, item in entries:
                if item.started and item.enabled and group._entries.get(key) is item:
                    item.call(key, "on_event", group, name, data)


def _runScripts():
    global _script_dispatch
    if _script_dispatch:
        raise RuntimeError("TRE only the main loop can call flip()")
    for group in tuple(_script_groups):
        if group._period and not group._closed:
            group._poll()
    _script_dispatch = True
    try:
        # Snapshot registration, not enabled state. A removed/replaced item
        # cannot render after an update or after a change of scene.
        groups = []
        for group in _script_groups:
            group._check()
            groups.append((group, tuple(group._entries.items())))
        for stage in ("start", "update", "render"):
            if stage == "render":
                _dispatchScriptEvents(groups)
            for group, entries in groups:
                for key, item in entries:
                    if not item.enabled or group._entries.get(key) is not item:
                        continue
                    if stage == "start":
                        if not item.started:
                            item.started = True
                            item.call(key, stage, group)
                    elif item.started:
                        if stage == "update":
                            if isPaused():
                                break
                            item.call(key, stage, group, deltaTime())
                        else:
                            item.call(key, stage, group)
    finally:
        _script_dispatch = False

# Stella gameplay services. A project only pays for the fixed callback while
# one or more active components actually request it.
_constraints = []


def _syncFixed():
    _fixedActive(bool(_constraints) or any("fixed_update" in item.hooks
                 for group in _script_groups for item in group._entries.values()))


def _fixedTick(dt):
    global _script_dispatch
    _script_dispatch = True
    try:
        for group in tuple(_script_groups):
            for key, item in tuple(group._entries.items()):
                if isPaused():
                    return
                if item.enabled and item.started and group._entries.get(key) is item:
                    item.call(key, "fixed_update", group, dt)
        for constraint in tuple(_constraints):
            if not constraint.closed and not isPaused():
                constraint.step(dt)
    finally:
        _script_dispatch = False


def restart():
    """Restart a standalone desktop Python game with its original arguments or restart the Android activity."""
    import os, sys
    if "_androidRequest" in globals():
        _androidRequest("restart", b"")
        stop()
        return
    argv = getattr(sys, "orig_argv", ())
    if (sys.platform in ("emscripten", "wasi") or not sys.executable or
            not argv or not sys.argv or sys.argv[0] in ("", "-", "-c") or
            not os.path.isfile(sys.argv[0]) or not os.path.isfile(sys.executable)):
        raise RuntimeError("TRE restart needs a standalone game script. Use restartScene() in an embedded host.")
    if running():
        quit()
    os.execv(sys.executable, [sys.executable, *argv[1:]])


def setCCD(body, enabled=True):
    """Sweep a dynamic sphere, circle or box against static boxes and balls during each physics step."""
    _ccd(body, bool(enabled))


def _forget(obj):
    for pool in (_owned, _persistent):
        pool[:] = [pair for pair in pool if pair[0] is not obj]


def _xyz(v):
    x, y, z = v
    return tuple(_finite_number(n) for n in (x,y,z))


def _add(a,b):
    return tuple(x+y for x,y in zip(a,b,strict=True))


def _sub(a,b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def _mul(v,k):
    return tuple(x*k for x in v)


def _unit(v):
    n = _math.hypot(*v)
    if n < 1e-12:
        raise ValueError("Zero length vector")
    return _mul(v,1/n)


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def _localVector(axes, vector):
    a,b,c = axes
    dual = (vectorCross(b,c), vectorCross(c,a), vectorCross(a,b))
    det = _dot(a,dual[0])
    if abs(det)<1e-12:
        raise ValueError("Singular transform")
    return tuple(_dot(n,vector)/det for n in dual)


def _aimNodes(model, names, points):
    # Apply parent corrections first. Convert each displacement through the
    # current full basis, including any scale inherited from the parent.
    for name in names:
        model.resetNode(name)
    for name, point in zip(names,points,strict=True):
        offset = _sub(point, model.nodePosition(name))
        model.setNode(name, pos=_localVector(_nodeBasis(model,name),offset))


def solveIK(model, chain, target, *, iterations=12, tolerance=.001):
    """Solve a parent-to-child chain in model space with FABRIK and apply node translations."""
    chain = tuple(chain)
    if not 2 <= len(chain) <= 256 or not 1 <= iterations <= 128 or not 0 < tolerance <= 1:
        raise ValueError("Expected 2..256 joints, 1..128 iterations and a positive tolerance <= 1")
    target = _xyz(target)
    for a,b in zip(chain,chain[1:]):
        if model.nodeParent(b)!=a:
            raise ValueError("IK chain must follow direct parents")
    for name in chain:
        model.resetNode(name)
    points = [tuple(model.nodePosition(n)) for n in chain]
    root = points[0]
    lengths = [_math.dist(a,b) for a,b in zip(points,points[1:])]
    if min(lengths)<1e-8:
        raise ValueError("IK requires distinct joint origins")
    def place(origin, old, length):
        v = _sub(old,origin)
        return _add(origin,_mul(_unit(v) if _math.hypot(*v)>1e-10 else (1.,0.,0.),length))
    if _math.dist(root,target)>=sum(lengths):
        for i,L in enumerate(lengths):
            points[i+1] = place(points[i],target,L)
    else:
        # Break symmetry for a straight limb folding back on itself.
        if len(points)>2 and _math.dist(points[-1],target)>tolerance:
            direction = _unit(_sub(points[1],root))
            if _math.hypot(*vectorCross(direction,_sub(target,root)))<1e-7:
                axis = (0,1,0) if abs(direction[1])<.9 else (1,0,0)
                points[1] = _add(points[1],_mul(axis,.25*lengths[0]))
        for _ in range(iterations):
            points[-1] = target
            for i in reversed(range(len(lengths))):
                points[i] = place(points[i+1],points[i],lengths[i])
            points[0] = root
            for i,L in enumerate(lengths):
                points[i+1] = place(points[i],points[i+1],L)
            if _math.dist(points[-1],target)<=tolerance:
                break
    _aimNodes(model, chain, points)
    return _math.dist(model.nodePosition(chain[-1]),target)


class Joint:
    """A 3D position constraint between body origins with inverse-mass weighting."""
    def __init__(self,a,b,kind,length,stiffness,damping,axis):
        self.closed = False
        self.a, self.b, self.kind = a,b,kind
        self.axis = _unit(_xyz(axis))
        self.stiffness,self.damping = map(_finite_number,(stiffness,damping))
        self.length = _math.dist(a.pos(), b.pos()) if length is None else _finite_number(length)
        self.plane = _dot(_sub(b.pos(),a.pos()),self.axis)
        if a is b or kind not in ("distance","rope","spring","hinge") or min(self.length,self.stiffness,self.damping)<0:
            raise ValueError("Use distinct bodies, nonnegative settings and distance, rope, spring or hinge")
        if not (_bodyInfo(a)[3]+_bodyInfo(b)[3]):
            raise ValueError("At least one joint endpoint must be dynamic")

    def step(self,dt):
        """Apply the constraint once. Automatic at 120 Hz unless auto=False."""
        if self.closed or not 0 < dt <= 1:
            raise ValueError("Closed joint or invalid dt")
        a,b = self.a,self.b
        if not a.hasPhysics() or not b.hasPhysics():
            self.close()
            return
        wa,wb = _bodyInfo(a)[3],_bodyInfo(b)[3]
        if not wa+wb:
            return
        def correct(n,err,spring=False):
            rel = _dot(_sub(b.velocity(),a.velocity()),n)
            if spring:
                impulse = (self.stiffness*err+self.damping*rel)*dt/(1+dt*(self.damping+dt*self.stiffness)*(wa+wb))
            else:
                impulse = (rel+.25*err/dt)/(wa+wb)
            if self.kind=="rope":
                impulse = max(0.,impulse)
            if wa:
                a.applyImpulse(_mul(n,impulse))
            if wb:
                b.applyImpulse(_mul(n,-impulse))
        p = _sub(b.pos(),a.pos())
        if self.kind=="hinge":
            correct(self.axis,_dot(p,self.axis)-self.plane)
        d = _math.hypot(*p)
        if self.kind=="rope" and d<self.length:
            return
        if d>1e-10:
            correct(_mul(p,1/d),d-self.length,self.kind=="spring")

    def close(self):
        """Unregister the joint without removing either body."""
        if not self.closed:
            self.closed = True
            if self in _constraints:
                _constraints.remove(self)
            _forget(self)
            _syncFixed()


def createJoint(a,b,kind="distance",*,length=None,stiffness=80.,damping=8.,axis=(0,1,0),auto=True):
    """Make a distance, rope, damped spring or planar hinge constraint between two models."""
    joint = Joint(a,b,kind,length,stiffness,damping,axis)
    if auto:
        _constraints.append(joint)
        _syncFixed()
        own(joint)
    return joint


class Ragdoll:
    """Physics proxies for selected named nodes. The animated model remains the visible mesh."""
    def __init__(self,model,nodes,radius,mass):
        names = tuple(model.bones() if nodes is None else nodes)
        if not names or len(set(names))!=len(names) or not 0 < radius or not 0 < mass:
            raise ValueError("Expected distinct bones, a positive radius and a positive mass")
        self.model,self.bodies,self.joints = model,{},[]
        self._playing = model.isAnimationPlaying()
        self.closed = False
        def depth(n):
            d = 0
            while n:
                n = model.nodeParent(n)
                d += 1
            return d
        self._names = sorted(names,key=depth)
        model.pauseAnimation()
        try:
            axes,scale = model.axes(),model.scale()
            for name in self._names:
                pos = model.pos()
                for n,x,s in zip(axes,model.nodePosition(name),scale):
                    pos = _add(pos,_mul(n,x*s))
                ball = loadSphere(pos=pos,radius=radius,segments=8,rings=6)
                self.bodies[name] = ball
                ball.addPhysics("dynamic","sphere",mass=mass)
                parent = model.nodeParent(name)
                while parent and parent not in self.bodies:
                    parent = model.nodeParent(parent)
                if parent:
                    self.joints.append(createJoint(self.bodies[parent],ball))
        except BaseException:
            self.close()
            raise

    def render(self):
        """Copy simulated bone positions to the paused skeleton and draw it."""
        if self.closed:
            raise RuntimeError("Ragdoll closed")
        points = [_localVector(self.model.axes(),_sub(ball.pos(),self.model.pos())) for ball in self.bodies.values()]
        _aimNodes(self.model,self._names,[tuple(x/s for x,s in zip(p,self.model.scale())) for p in points])
        self.model.render()

    def close(self):
        """Free proxies and resume the original animation if it was running."""
        if self.closed:
            return
        self.closed = True
        for joint in self.joints:
            joint.close()
        for n,ball in self.bodies.items():
            ball.unload()
            self.model.resetNode(n)
        if self._playing:
            self.model.resumeAnimation()
        _forget(self)


def createRagdoll(model,nodes=None,*,radius=.08,mass=1.):
    """Create a scene-owned positional ragdoll from the chosen skeletal nodes."""
    return own(Ragdoll(model,nodes,radius,mass))


class StateMachine:
    """Named gameplay states with optional blended animation transitions."""
    def __init__(self,model,fade):
        self.model,self.fade = model,_finite_number(fade)
        self._states = {}
        self.current = None
        self.elapsed = 0.
        self._switching = False

    def add(self,name,update=None,*,enter=None,exit=None,animation=None,loop=True):
        """Register callbacks enter(), update(dt), exit() and an optional animation clip."""
        if not isinstance(name,str) or not name or name in self._states:
            raise ValueError("Expected a unique, nonempty state name")
        if any(f is not None and not callable(f) for f in (enter,update,exit)):
            raise TypeError("State callbacks must be callable")
        if animation is not None and (not self.model or animation not in self.model.animations()):
            raise ValueError("State requires a model and a valid animation name")
        self._states[name] = enter,update,exit,animation,loop
        return self

    def change(self,name,*,fade=None):
        """Enter a different state and blend its animation over fade seconds."""
        if self._switching:
            raise RuntimeError("Nested state transition")
        enter,_,_,clip,loop = self._states[name]
        duration = self.fade if fade is None else _finite_number(fade)
        if duration<0:
            raise ValueError("Negative animation fade")
        if self.current == name:
            return
        self._switching = True
        try:
            if self.current is not None:
                leave = self._states[self.current][2]
                if leave:
                    leave()
            if clip:
                self.model.playAnimation(clip,loop=loop,fade=duration,restart=True)
            self.current,self.elapsed = name,0.
            if enter:
                enter()
        finally:
            self._switching = False

    def update(self,dt):
        """Advance the active state. A returned state name requests a transition."""
        dt = _finite_number(dt)
        if dt<0:
            raise ValueError("Negative time step")
        self.elapsed += dt
        callback = self._states[self.current][1]
        if callback:
            next_state = callback(dt)
            if next_state is not None:
                self.change(next_state)


def stateMachine(model=None,*,fade=.15):
    """Create an independent gameplay or animation state machine."""
    return StateMachine(model,fade)


class Mixer:
    """Independent named volume buses for active and future playback."""
    def __init__(self):
        self._voices,self._levels = {},{}

    def volume(self,bus,value=None):
        """Get or change a channel gain between zero and one, including paused sounds."""
        if value is None:
            return self._levels.get(bus,1.)
        gain = _finite_number(value)
        if not 0<=gain<=1:
            raise ValueError("Expected volume from 0 to 1")
        self._levels[bus] = gain
        for voice,base in self._active(bus):
            setSoundVolume(voice,base*gain)
        return gain

    def _active(self,bus):
        voices = self._voices.setdefault(bus,[])
        voices[:] = [(v,b) for v,b in voices if isSoundPlaying(v) or isSoundPaused(v)]
        return voices

    def play(self,bus,sound,volume=1.,loop=False,**options):
        """Play a sound on a bus. Spatial options are forwarded to playSound()."""
        volume = _finite_number(volume)
        active = self._active(bus)
        voice = playSound(sound,volume*self.volume(bus),loop,**options)
        active.append((voice,volume))
        return voice

    def stop(self,bus):
        """Stop all active voices on one bus."""
        for voice,_ in self._voices.pop(bus,[]):
            stopSound(voice)

    def close(self):
        """Stop all channels of this mixer."""
        for bus in tuple(self._voices):
            self.stop(bus)
        _forget(self)


def audioMixer(*,persistent=False):
    """Create a mixer scoped to this scene or the whole game."""
    return own(Mixer(),persistent=persistent)


class Translations:
    """Local language catalogs with fallback and named placeholders."""
    def __init__(self,catalog,language,fallback):
        self._catalog = loadGame(catalog) if not isinstance(catalog,dict) else catalog
        if not self._catalog or not all(isinstance(rows,dict) and all(isinstance(v,str) for v in rows.values()) for rows in self._catalog.values()):
            raise ValueError("Use {language: {key: text}}")
        self.fallback = fallback or next(iter(self._catalog))
        self.select(self.fallback)
        self.select(language or self.fallback)

    def select(self,language):
        """Select a catalog for subsequent lookups."""
        if language not in self._catalog:
            raise KeyError(language)
        self.language = language

    def __call__(self,key,**values):
        text = self._catalog[self.language].get(key,self._catalog[self.fallback].get(key,key))
        return text.format_map(values) if values else text


def translations(catalog,language=None,*,fallback=None):
    """Load a language dictionary or JSON file. Call the result with a key."""
    return Translations(catalog,language,fallback)


class PrefabInstance:
    """A live model with owned behavior, physics, game data and sound sources."""
    def __init__(self,prefab,pos,data):
        import copy
        self._parent = prefab
        self.closed = False
        self.scripts = self.model = None
        self.sounds = {}
        spec = prefab._spec
        self.data = copy.deepcopy(spec.get("data",{}))
        self.data.update(data)
        try:
            settings = dict(spec.get("model",{}))
            for key in ("obj","texture","normalMap"):
                if key in settings and isinstance(settings[key],str) and settings[key] and not (
                    key=="obj" and settings[key] in ("cube","sphere","square","plane","circle","cylinder","cone","capsule")):
                    settings[key] = prefab._asset(settings[key])
            settings.setdefault("obj","cube")
            if pos is not None:
                settings["pos"] = _xyz(pos)
            self.model = loadModel(**settings)
            if "physics" in spec:
                self.model.addPhysics(**spec["physics"])
            if spec.get("ccd"):
                setCCD(self.model)
            for name,path in spec.get("sounds",{}).items():
                self.sounds[name] = loadSound(prefab._asset(path))
            if spec.get("scripts"):
                self.scripts = loadScripts(prefab._project or prefab._root,*spec["scripts"],
                                           shared=dict(instance=self,model=self.model,data=self.data,sounds=self.sounds))
            prefab._instances.add(self)
        except BaseException:
            self.close()
            raise

    def render(self):
        """Draw the root model. A render hook may do this instead."""
        if self.closed:
            raise RuntimeError("Instance closed")
        self.model.render()

    def close(self):
        """Remove only this instance, its body, scripts and sound resources."""
        if self.closed:
            return
        self.closed = True
        self._parent._instances.discard(self)
        try:
            if self.scripts:
                self.scripts.close()
        finally:
            for sound in self.sounds.values():
                sound.unload()
            if self.model:
                self.model.unload()


class Prefab:
    """Reusable scene template. Only a trusted explicit scripts list can execute code."""
    def __init__(self,source):
        import copy
        from pathlib import Path
        self._instances = set()
        self._project = None
        self.closed = False
        try:
            if isinstance(source,dict):
                self._root,self._spec = Path.cwd(),copy.deepcopy(source)
            else:
                src = Path(source).resolve(strict=True)
                if src.suffix==".tre":
                    self._project = openProject(str(src))
                    self._root = Path(self._project.root)
                    src = Path(self._project.asset("prefab.json"))
                self._root,self._spec = src.parent,loadGame(str(src))
            if not isinstance(self._spec,dict) or self._spec.keys()-{"model","physics","scripts","data","sounds","ccd"}:
                raise ValueError("Expected a prefab description with model, physics, scripts, data, sounds or ccd")
            if not isinstance(self._spec.get("scripts",[]),list):
                raise TypeError("scripts must be a list")
        except BaseException:
            self.close()
            raise

    def _asset(self,name):
        if self._project:
            return self._project.asset(name)
        path = (self._root / name).resolve(strict=True)
        if not path.is_relative_to(self._root):
            raise ValueError("Expected a local prefab asset")
        return str(path)

    def spawn(self,pos=None,**data):
        """Instantiate with independent models, script scope and deeply copied default data."""
        if self.closed:
            raise RuntimeError("Prefab closed")
        return PrefabInstance(self,pos,data)

    def close(self):
        """Stop all instances before releasing any extracted assets."""
        if not self.closed:
            self.closed = True
            try:
                _close_owned([(i,i.close) for i in tuple(self._instances)])
            finally:
                if self._project:
                    self._project.close()
                _forget(self)


def loadPrefab(source):
    """Load a trusted dictionary, JSON file or project archive containing prefab.json."""
    return own(Prefab(source))


def _route(start,end,neighbors,position,limit):
    import heapq
    queue = [(0.,0.,start)]
    best,parent = {start:0.},{}
    while queue:
        _,cost,node = heapq.heappop(queue)
        if cost!=best[node]:
            continue
        if node==end:
            path = [node]
            while path[-1]!=start:
                path.append(parent[path[-1]])
            return path[::-1]
        if len(best)>limit:
            raise RuntimeError("TRE path search budget exceeded")
        for nxt in neighbors(node):
            distance = cost+_math.dist(position(node),position(nxt))
            if distance < best.get(nxt,_math.inf):
                parent[nxt],best[nxt] = node,distance
                heuristic = _math.dist(position(nxt),position(end))
                heapq.heappush(queue,(distance+heuristic,distance,nxt))
    return []


def findPath(grid,start,end,*,diagonal=False,limit=100000):
    """A* on rectangular rows. Coordinates are (x,y), truthy cells block passage."""
    import operator
    h,w = len(grid),len(grid[0]) if len(grid) else 0
    if not w or any(len(row)!=w for row in grid) or limit<1:
        raise ValueError("Expected nonempty rectangular grid and positive search limit")
    def free(x,y):
        return 0<=x<w and 0<=y<h and not grid[y][x]
    def neighbors(p):
        x,y = p
        for a,b in ((1,0),(0,1),(-1,0),(0,-1)):
            if free(x+a,y+b):
                yield x+a,y+b
        if diagonal:
            for a,b in ((1,1),(1,-1),(-1,1),(-1,-1)):
                if free(x+a,y) and free(x,y+b) and free(x+a,y+b):
                    yield x+a,y+b
    a,b = (tuple(map(operator.index,p)) for p in (start,end))
    if not free(*a) or not free(*b):
        return []
    return _route(a,b,neighbors,lambda p:p,limit)


class NavMesh:
    """Static triangulated walkable surfaces connected by shared edges."""
    def __init__(self,vertices,faces,slope):
        if not 0<=slope<90:
            raise ValueError("Expected slope between 0 and 90 degrees, exclusive of 90")
        v = list(map(_xyz,vertices))
        self._faces,self._links,self._centers,self._disabled = [],[],[],set()
        edges = {}
        for indices in faces:
            if any(i<0 or i>=len(v) for i in indices):
                raise IndexError("Invalid navmesh face")
            a,b,c = (v[i] for i in indices)
            n = vectorCross(_sub(b,a),_sub(c,a))
            size = _math.hypot(*n)
            if size<1e-10 or abs(n[1])<size*_math.cos(_math.radians(slope)):
                continue
            idx = len(self._faces)
            self._faces.append((a,b,c))
            self._centers.append(_mul(_add(_add(a,b),c),1/3))
            self._links.append({})
            for p,q in ((a,b),(b,c),(c,a)):
                edge = tuple(sorted((p,q)))
                for other in edges.setdefault(edge,[]):
                    self._links[idx][other] = self._links[other][idx] = _mul(_add(p,q),.5)
                edges[edge].append(idx)
        if not self._faces:
            raise ValueError("No walkable triangles")

    def locate(self,point):
        """Return the nearest face index under or above an XZ position, or None outside."""
        x,y,z = _xyz(point)
        best,face = _math.inf,None
        for index,(a,b,c) in enumerate(self._faces):
            d,e = _sub(b,a),_sub(c,a)
            det = d[0]*e[2]-d[2]*e[0]
            u = ((x-a[0])*e[2]-(z-a[2])*e[0])/det
            v = ((z-a[2])*d[0]-(x-a[0])*d[2])/det
            if min(u,v,1-u-v)>=-1.e-8:
                distance = abs(y-(a[1]+u*d[1]+v*e[1]))
                if distance<best:
                    best,face = distance,index
        return face

    def block(self,face,blocked=True):
        """Close or reopen a numbered walkable triangle for future routes."""
        if not 0<=face<len(self._faces):
            raise IndexError("Unknown walkable face")
        (self._disabled.add if blocked else self._disabled.discard)(face)

    def path(self,start,end):
        """Find connected face portals in 3D. Empty means off mesh, closed or unreachable."""
        start,end = _xyz(start),_xyz(end)
        a,b = self.locate(start),self.locate(end)
        if a is None or b is None or a in self._disabled or b in self._disabled:
            return []
        path = _route(a,b,lambda i:(n for n in self._links[i] if n not in self._disabled),
                      self._centers.__getitem__,len(self._faces))
        if not path:
            return []
        return [start]+[self._links[i][j] for i,j in zip(path,path[1:])]+[end]


def createNavMesh(vertices,triangles=None,*,maxSlope=50.):
    """Build a walkable graph from world-space triangles or a frozen snapshot of a model."""
    if isinstance(vertices,Model):
        model = vertices
        axes,scale,origin = model.axes(),model.scale(),model.pos()
        def world(p):
            result = origin
            for n,x,s in zip(axes,p,scale,strict=True):
                result = _add(result,_mul(n,x*s))
            return result
        vertices = map(world,model.vertices())
        triangles = model.triangles()
    return NavMesh(vertices,triangles,maxSlope)


class WorldStream:
    """Load near cells first, with hysteresis for camera motion near boundaries."""
    def __init__(self,loader,size,radius,budget,unload):
        self.size = _finite_number(size)
        if self.size<=0 or not isinstance(radius,int) or not 0<=radius<=64 or not isinstance(budget,int) or budget<1:
            raise ValueError("Expected positive chunk size and budget, radius 0..64")
        self._loader,self._unload,self._radius,self._budget = loader,unload,radius,budget
        self.cells = {}
        self.closed = False

    def _drop(self,key):
        cell = self.cells.pop(key)
        if self._unload:
            self._unload(cell)
        else:
            method = getattr(cell,"close",None) or getattr(cell,"unload",None)
            if method:
                method()

    def update(self,position):
        """Load up to budget chunks and evict distant cells. Return the resident dictionary."""
        if self.closed:
            raise RuntimeError("Stream closed")
        x,_,z = _xyz(position)
        x,z = _math.floor(x/self.size),_math.floor(z/self.size)
        r = self._radius
        for a,b in tuple(self.cells):
            if max(abs(a-x),abs(b-z))>r+1:
                self._drop((a,b))
        pending = [(i*i+j*j,x+i,z+j) for i in range(-r,r+1) for j in range(-r,r+1)
                   if (x+i,z+j) not in self.cells]
        for _,a,b in sorted(pending)[:self._budget]:
            self.cells[a,b] = self._loader(a,b)
        return self.cells

    def close(self):
        """Release all remaining cells."""
        self.closed = True
        _forget(self)
        _close_owned([(k,lambda key=k:self._drop(key)) for k in self.cells])


def streamWorld(loader,*,size=64,radius=2,budget=2,unload=None):
    """Create an XZ chunk stream from a loader(x,z) returning a disposable object."""
    return own(WorldStream(loader,size,radius,budget,unload))


class VirtualTexture:
    """Software-managed mip tiles for tiled surfaces. The caller chooses visible pages."""
    def __init__(self,loader,capacity):
        import collections
        if type(capacity) is not int or not 1<=capacity<=65536:
            raise ValueError("Expected page count in 1..65536")
        self._pages = collections.OrderedDict()
        self._capacity,self._loader = capacity,loader
        self.closed = False

    def page(self,x,y,mip=0):
        """Get a resident page, or decode and upload it on the graphics thread."""
        key = mip,x,y
        if self.closed or not all(type(i) is int and i>=0 for i in key):
            raise ValueError("Closed cache or invalid page")
        if key not in self._pages:
            source = self._loader(x,y,mip)
            tile = loadTexture(str(source)) if not isinstance(source,TextureSource) else source
            if len(self._pages)>=self._capacity:
                self._pages.popitem(last=False)
            self._pages[key] = tile
        self._pages.move_to_end(key)
        return self._pages[key]

    def render(self,rect,*,size=256,mip=0):
        """Draw visible tiles of a virtual 2D surface, given its HUD bounds and pixel tile size."""
        left,top,width,height = rect
        if min(size,width,height)<=0:
            raise ValueError("Positive area and tile size required")
        w,h = resolution()
        span = size*2**mip
        for y in range(max(0,int(-top//span)),_math.ceil(min(height,h-top)/span)):
            for x in range(max(0,int(-left//span)),_math.ceil(min(width,w-left)/span)):
                tile = self.page(x,y,mip)
                loadHud(tile,pos=(left+x*span,top+y*span),size=(span,span)).render()

    def close(self):
        """Drop cached references. Visible models keep their own references."""
        self.closed = True
        self._pages.clear()
        _forget(self)


def virtualTexture(loader,*,pages=64):
    """Cache the most recently requested tiles from loader(x,y,mip), a path or texture provider."""
    return own(VirtualTexture(loader,pages))


class Interface:
    """Immediate HUD controls in design pixels with optional letterbox scaling."""
    def __init__(self,font,size):
        self.font,self.size = font,size
        self._box = loadHud("square")
        self._labels = {}
        self._last,self._items = [],[]
        self.focus = self._drag = None
        self._editing = self._touch = False
        self.closed = False
        self._scale = 1.
        self._origin = (0,0)

    def begin(self,*,pointer=None,pressed=None,down=None,text=None):
        """Read input once before declaring this frame's controls. Optional overrides support replays."""
        if self.closed:
            raise RuntimeError("Interface closed")
        w,h = resolution()
        if self.size:
            sw,sh = self.size
            self._scale = min(w/sw,h/sh)
            self._origin = (w-sw*self._scale)/2,(h-sh*self._scale)/2
        self._last,self._items = self._items,[]
        for key in self._labels.keys()-set(self._last):
            del self._labels[key]
        points = touchPoints()
        self._pointer = pointer if pointer is not None else mousePosXY()
        if points and pointer is None:
            self._pointer = points[0][2]*w,points[0][3]*h
        self._pressed = (mouseBTPressed(1) or bool(points and not self._touch)) if pressed is None else pressed
        self._down = (mouseBTDown(1) or bool(points)) if down is None else down
        self._touch = bool(points)
        self._text = _textInput() if text is None else text
        pads = controllers()
        self._accept = keyPressed("return") or any(controllerPressed(i,"a") for i,_ in pads)
        if self._pressed or self.focus not in self._last:
            self.focus = None
            self._edit(False)
        if not self._down:
            self._drag = None
        if self._last and (keyPressed("tab") or any(controllerPressed(i,"y") for i,_ in pads)):
            index = self._last.index(self.focus)+1 if self.focus in self._last else 0
            self.focus = self._last[index%len(self._last)]
            self._edit(False)

    def _edit(self,on):
        if self._editing != on:
            _editText(on)
            self._editing = on

    def _rect(self,key,rect):
        if key in self._items:
            raise ValueError("Use a unique control ID")
        self._items.append(key)
        x,y,w,h = (_finite_number(n)*self._scale for n in rect)
        if min(w,h)<=0:
            raise ValueError("Control dimensions must be positive")
        x,y = x+self._origin[0],y+self._origin[1]
        px,py = self._pointer
        hover = x<=px<x+w and y<=py<y+h
        click = self._pressed and hover
        if click:
            self.focus = key
            self._pressed = False
        color = (59,102,162) if self.focus==key else (56,72,99) if hover else (30,41,61)
        self._box.render(pos=(x,y),size=(w,h),color=color)
        return click,x,y,w,h

    def _label(self,key,label,x,y,w,h):
        if self.font is None or not label:
            return
        if key not in self._labels:
            text = loadText(label,self.font)
            self._labels[key] = text,loadHud(text)
        text,hud = self._labels[key]
        if text.text()!=label:
            text.text(label)
        tw,th = text.size()
        scale = min(self._scale,.92*w/max(1,tw),.85*h/max(1,th))
        hud.render(pos=(x+(w-tw*scale)/2,y+(h-th*scale)/2),size=(tw*scale,th*scale))

    def button(self,label,rect,*,id=None):
        """Draw a button and return True on activation."""
        key = id if id is not None else label
        click,*bounds = self._rect(key,rect)
        self._label(key,label,*bounds)
        return click or (self.focus==key and self._accept)

    def _fill(self,x,y,w,h,value):
        if value>0:
            self._box.render(pos=(x,y),size=(w*value,h),color=(56,193,182))

    def progress(self,key,rect,value):
        """Draw progress clamped to 0..1."""
        _,*bounds = self._rect(key,rect)
        self._fill(*bounds,max(0.,min(1.,_finite_number(value))))

    def slider(self,key,rect,value):
        """Return a normalized gain after dragging, tapping or pressing arrow keys."""
        click,x,y,w,h = self._rect(key,rect)
        if click:
            self._drag = key
        if self._drag==key:
            value = (self._pointer[0]-x)/w
        elif self.focus==key:
            value += .05*(keyPressed("right")-keyPressed("left"))
        value = max(0.,min(1.,_finite_number(value)))
        self._fill(x,y,w,h,value)
        return value

    def textBox(self,key,rect,value,*,limit=128):
        """Edit a single line using SDL text input and Backspace."""
        _,*bounds = self._rect(key,rect)
        if self.focus==key:
            self._edit(True)
            if keyPressed("backspace"):
                value = value[:-1]
            value = (value+"".join(c for c in self._text if c.isprintable()))[:limit]
            if self._accept:
                self.focus = None
                self._edit(False)
        self._label(key,value+("|" if self.focus==key else ""),*bounds)
        return value

    def close(self):
        """End text input and release UI resources."""
        if not self.closed:
            self.closed = True
            self._edit(False)
            self._labels.clear()
            self._box = None
            _forget(self)


def createUI(font=None,*,size=None):
    """Create immediate controls. Pass a loaded font for labels and an optional design resolution."""
    if size is not None and (len(size)!=2 or min(map(_finite_number,size))<=0):
        raise ValueError("Expected a positive design resolution")
    return own(Interface(font,size))


def debugDraw(*models,rays=(),vectors=(),contacts=(),bounds=()):
    """Draw projected 3D collider bounds, ray segments, vectors, contact points and world AABBs."""
    pen = loadHud("line",points=[(0,0),(1,1)],thickness=2)
    def line(a,b,color):
        p,q = camera.worldToScreen(a),camera.worldToScreen(b)
        if p and q and _math.dist(p[:2],q[:2])>.01:
            pen.render(points=[p[:2],q[:2]],color=color)
    def box(center,axes,half,color):
        points = []
        for i in range(8):
            p = center
            for axis,n in enumerate(axes):
                p = _add(p,_mul(n,half[axis] if i&(1<<axis) else -half[axis]))
            points.append(p)
        for i,p in enumerate(points):
            for bit in (1,2,4):
                if not i&bit:
                    line(p,points[i|bit],color)
    for model in models:
        center,axes,half,_,sphere,extent = _bodyInfo(model)
        if sphere:
            half = extent
        box(center,axes,half,(76,230,154))
    for lo,hi in bounds:
        box(_mul(_add(lo,hi),.5),((1,0,0),(0,1,0),(0,0,1)),_mul(_sub(hi,lo),.5),(90,130,255))
    for a,b in rays:
        line(a,b,(255,210,70))
    for a,v in vectors:
        line(a,_add(a,v),(236,104,255))
    for point in contacts:
        p = camera.worldToScreen(point)
        if p:
            loadHud("circle",pos=(p[0]-3,p[1]-3),size=(6,6),color=(255,75,75)).render()


def setRenderThreads(count=1):
    """Use one or two CPU threads to prepare long opaque material-sorted draw runs on desktop."""
    _renderThreads(count)


def setPostEffects(*,hdr=False,exposure=1.,taa=False,ssao=0.,ssr=0.,adaptive=True):
    """Configure the selected desktop window's raster postprocessing and hybrid interpolation policy."""
    exposure,ssao,ssr = map(_finite_number,(exposure,ssao,ssr))
    if not (0<exposure<=32 and 0<=ssao<=1 and 0<=ssr<=1):
        raise ValueError("Expected exposure in (0,32] and ssao/ssr in [0,1]")
    _stellaEffects(bool(hdr),bool(taa),ssao,ssr,exposure,bool(adaptive))


def setPBR(model,*,metallic=0.,roughness=.5,occlusion=1.,orm=None,enabled=True):
    """Opt into the raster GGX material with metallic, roughness and ambient occlusion in 0..1."""
    values = tuple(map(_finite_number,(metallic,roughness,occlusion)))
    if any(x<0 or x>1 for x in values):
        raise ValueError("PBR parameters must be in [0,1]")
    _surface(model,values if enabled else (-1.,.5,1.),orm if enabled else None)


class LightProbes:
    """Static diffuse irradiance samples in world coordinates."""
    def __init__(self,samples):
        self.samples = tuple((_xyz(p),_xyz(rgb)) for p,rgb in samples)
        if not self.samples:
            raise ValueError("Expected at least one light probe")

    def sample(self,position):
        """Interpolate up to four nearby probes by inverse squared distance."""
        import heapq
        point = _xyz(position)
        samples = heapq.nsmallest(4,((_math.dist(point,p),rgb) for p,rgb in self.samples))
        if samples[0][0]<1e-6:
            return samples[0][1]
        weights = [1/(distance*distance) for distance,_ in samples]
        total = sum(weights)
        return tuple(sum(w*sample[1][i] for w,sample in zip(weights,samples))/total for i in range(3))

    def apply(self,*models):
        """Update the extra linear diffuse irradiance at the origin of each model."""
        for model in models:
            _irradiance(model,self.sample(model.pos()))


def bakeProbes(points,*,rays=32,distance=32.,sky=(.16,.19,.25),bounce=.5,mask=4294967295):
    """Bake sky visibility and one diffuse color bounce against CPU physics geometry."""
    if type(rays) is not int or not 4<=rays<=512 or not 0<=bounce<=1 or not 0<_finite_number(distance)<=1e9:
        raise ValueError("Expected 4..512 rays, positive distance and bounce in [0,1]")
    sky = _xyz(sky)
    if min(sky)<0:
        raise ValueError("Negative irradiance")
    directions = []
    for i in range(rays):
        y = (i+.5)/rays
        radius = _math.sqrt(1-y*y)
        angle = i*2.399963229728653
        directions.append((_math.cos(angle)*radius,y,_math.sin(angle)*radius))
    output = []
    for point in points:
        p = _xyz(point)
        hits = raycastBatch([(p,v,distance) for v in directions],mask)
        value = [0.,0.,0.]
        for v,hit in zip(directions,hits):
            if hit:
                # Approximate the incoming sky at the hit by a visibility ray.
                q = _add(hit[2],_mul(v,-.002))
                visible = raycast(q,(0,1,0),distance,mask) is None
                gain = bounce*(1.-hit[1]/distance) if visible else 0.
                albedo = tuple((c/255.)**2.2*gain for c in hit[0].color())
            else:
                albedo = (1.,1.,1.)
            for channel in range(3):
                value[channel] += sky[channel]*albedo[channel]*2*v[1]/rays
        output.append((p,value))
    return LightProbes(output)

def _pointerRay(xy):
    xy = mousePosXY() if xy is None else xy
    x,y = map(_finite_number,xy)
    w,h = resolution()
    if not (0<=x<w and 0<=y<h):
        return None
    origin = _projection_origin(camera,True)
    direction = _unit(_sub(camera.screenToWorld((x,y),1.),origin))
    return origin,direction


def pick3D(models=None, *, xy=None, distance=None, mask=0xffffffff):
    """Pick the nearest posed triangle of the supplied models, or a physics collider by mask when models is omitted. Return (model, distance, world point) or None."""
    ray = _pointerRay(xy)
    if ray is None:
        return None
    origin,direction = ray
    axial = _dot(direction,camera.axes()[2])
    near,far = _clipDepth()
    lo,hi = near/axial,far/axial
    if distance is not None:
        hi = min(hi,_finite_number(distance))
    if hi<=lo:
        return None
    if models is None:
        hit = raycast(_add(origin,_mul(direction,lo)),direction,hi-lo,mask)
        return (hit[0],hit[1]+lo,hit[2]) if hit else None
    nearest = None
    for model in (models,) if isinstance(models,Model) else models:
        length = _pickMesh(model,origin,direction,lo,hi)
        if length is not None and (nearest is None or length<hi):
            nearest,hi = model,length
    if nearest is not None:
        return nearest,hi,_add(origin,_mul(direction,hi))


class Mouse3D:
    """One independent hover and pointer capture per mouse button."""
    def __init__(self,models,button,drag,distance,mask):
        self.models,self.button,self.drag = models,button,drag
        self.distance,self.mask = distance,mask
        self.hover = self.held = self._start = None
        self._down = self._moved = False

    def update(self, *, xy=None, down=None, blocked=False):
        """Return hover, hit, enter, leave, press, drag, release and click. Capture persists until release. Block while interacting with the HUD."""
        xy = mousePosXY() if xy is None else tuple(xy)
        down = mouseBTDown(self.button) if down is None else bool(down)
        hit = None if blocked else pick3D(self.models,xy=xy,distance=self.distance,mask=self.mask)
        old = self.hover
        self.hover = hit[0] if hit else None
        events = dict(hover=self.hover,hit=hit,enter=None,leave=None,press=None,drag=None,release=None,click=None)
        if old is not self.hover:
            events.update(leave=old,enter=self.hover)
        if down and not self._down and hit:
            events["press"] = self.held = self.hover
            self._start,self._moved = xy,False
            self._normal = camera.axes()[2]
            self._anchor = hit[2]
            self._offset = _sub(self.held.pos(),self._anchor)
        if self.held is not None:
            self._moved |= _math.dist(xy,self._start)>2
            if not down or blocked:
                events["release"] = self.held
                if not blocked and not self._moved and self.hover is self.held:
                    events["click"] = self.held
                self.held = None
            elif self._moved:
                ray = _pointerRay(xy)
                if ray and _dot(ray[1],self._normal)>1e-6:
                    depth = _dot(_sub(self._anchor,ray[0]),self._normal)/_dot(ray[1],self._normal)
                    if depth>0:
                        events["drag"] = _add(_add(ray[0],_mul(ray[1],depth)),self._offset)
                        if self.drag:
                            self.held.pos(events["drag"])
        self._down = down
        return events


def mouse3D(models=None, *, button=1, drag=False, distance=None, mask=0xffffffff):
    """Create a 3D mouse controller. Set drag=True to move the captured model in the initial camera plane."""
    if models is not None and not isinstance(models,(Model,list,tuple)):
        models = tuple(models)
    return Mouse3D(models,button,drag,distance,mask)


_networkModule = None


def _network():
    global _networkModule
    if _networkModule is None:
        import sys, types
        if "_netBytes" not in globals():
            raise RuntimeError("Multiplayer requires the TRE desktop build")
        module = types.ModuleType("_tre_multiplayer")
        sys.modules[module.__name__] = module
        try:
            exec(compile(_netBytes,"<tre_net>","exec",dont_inherit=True),vars(module))
        except BaseException:
            sys.modules.pop(module.__name__,None)
            raise
        _networkModule = module
    return _networkModule


def mutualTLS(cert, key, ca, *, server=False):
    """Load a trusted CA and a local certificate and private key. Set server=True only for the server identity."""
    net = _network()
    return (net.server_tls if server else net.client_tls)(cert,key,ca)


class _NetworkResource:
    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()


class GameServer(_NetworkResource):
    def __init__(self,server):
        self._server = server
        self.port,self.host = server.port,server.host
        self._lease = None

    def status(self):
        """Return players, tick, packet counters, external endpoint and NAT error if any."""
        status = self._server.status()
        status.update(endpoint=self._lease and self._lease.endpoint,natError=self._lease and self._lease.error)
        return status

    def poll(self):
        """Drain player, callback and transport events without waiting."""
        return self._server.poll()

    def snapshot(self):
        """Copy the latest authoritative world state."""
        return self._server.snapshot().get("state",{})

    def close(self):
        """Release the TCP mapping and stop the server and its peers."""
        try:
            if self._lease:
                self._lease.close()
        finally:
            self._server.close()


def startServer(port=7777, *, host="127.0.0.1", state=None, onInput=None, onJoin=None,
                onLeave=None, onTick=None, tickRate=30, maxPlayers=8, tls=None, nat=False, gateway=None):
    """Start an authoritative desktop server without a window. Remote binds require mutual TLS. Enable nat for a temporary NAT-PMP lease."""
    net = _network()
    host,address = net._host(host)
    if type(nat) is not bool or (gateway is not None and not nat):
        raise ValueError("Specify nat=True when supplying a gateway")
    if nat and (tls is None or address.version!=4 or address.is_loopback or not address.is_private):
        raise ValueError("NAT requires mutual TLS and the server's private LAN IPv4 address")
    server = net.Server(state,on_input=onInput,on_join=onJoin,on_leave=onLeave,on_tick=onTick,
                        tick_rate=tickRate,max_clients=maxPlayers,deltas=True,compression=True)
    server.start(port,host=host,tls=tls,allow_remote=tls is not None)
    game = GameServer(server)
    try:
        if nat:
            game._lease = net._PortMapping(host,server.port,gateway)
            game._lease.start()
        return game
    except BaseException:
        game.close()
        raise


class GameClient(_NetworkResource):
    def __init__(self,client):
        self._client,self.id = client,client.id
        self._state = {}

    def send(self, payload):
        """Queue a JSON input object without blocking and return its sequence number."""
        return self._client.send_input(payload)

    def poll(self):
        """Drain client events and remember the latest authoritative state."""
        import copy
        events = self._client.poll()
        for event in events:
            if event["type"]=="state":
                self._state = copy.deepcopy(event["state"])
        return events

    def snapshot(self, *, smooth=True):
        """Read the latest world after poll, optionally interpolating remote positions."""
        import copy
        data = copy.deepcopy(self._state)
        if smooth and "positions" in data:
            data["positions"] = self._client.sample()
        return data

    def close(self):
        """Disconnect and stop the background transport."""
        self._client.close()


def connect(host="127.0.0.1", port=7777, *, tls=None, serverName=None):
    """Join a server by IP address. Remote access requires mutual TLS with a verified server name or IP."""
    return GameClient(_network().Client.connect(port,host=host,tls=tls,server_hostname=serverName,
                      allow_remote=tls is not None,deltas=True,compression=True,interpolation="positions"))
