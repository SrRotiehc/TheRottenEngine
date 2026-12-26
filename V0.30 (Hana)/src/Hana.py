"""Small orchestration helpers embedded in the extension at build time."""
import math as _math
import random as _random

_timers = []
_scene = None
_cleanup = None
_elapsed = 0.0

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


def lerp(start, end, t):
    if isinstance(start, (tuple, list)):
        return tuple(lerp(a,b,t) for a,b in zip(start,end,strict=True))
    return start+(end-start)*t


def _leave():
    global _cleanup, _elapsed
    for item in tuple(_timers):
        item.cancel()
    cleanup, _cleanup = _cleanup, None
    if cleanup:
        cleanup()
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
    _cleanup = _scene()
    if _cleanup is not None and not callable(_cleanup):
        _cleanup = None
        raise _tre_error(TypeError("TRE scene should return a cleanup function or None"), "TRE-E001")


def _afterFrame():
    global _elapsed
    dt = deltaTime()
    if not dt:
        return
    _elapsed += dt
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


@_method(Camera)
def worldToScreen(self, position):
    x,y,f = _projection(self)
    diff = tuple(a-b for a,b in zip(position,self.pos(),strict=True))
    u,v,d = (sum(a*b for a,b in zip(axis,diff)) for axis in self.axes())
    return (x+u*f/d,y-v*f/d,d) if d>0 else None


@_method(Camera)
def screenToWorld(self, position, depth):
    x,y,f = _projection(self)
    a,b = position
    r,u,v = self.axes()
    return tuple(c+depth*(i*(a-x)/f+j*(y-b)/f+k) for c,i,j,k in zip(self.pos(),r,u,v))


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
    def __init__(self, image, columns, rows):
        if columns < 1 or rows < 1:
            raise _tre_error(ValueError("TRE atlas needs positive grid dimensions"), "TRE-E002")
        self.source = loadHud(image)
        self.columns,self.rows = columns,rows

    def sprite(self, index, pos=(0,0), size=None):
        if not 0 <= index < self.columns*self.rows:
            raise _tre_error(IndexError("TRE tile outside atlas"), "TRE-E004")
        h = self.source._sprite()
        x,y = index % self.columns,index // self.columns
        h.region(x/self.columns,y/self.rows,1/self.columns,1/self.rows)
        w,height = self.source.size()
        h.size(size or (w/self.columns,height/self.rows))
        h.pos(pos)
        h.layer("hud")
        return h


def atlas(image, columns, rows):
    return Atlas(image,columns,rows)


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
    global _workers
    _leave()
    if _workers is not None:
        _workers.shutdown(wait=True,cancel_futures=True)
        _workers = None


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


def saveGame(path, data):
    """Atomically save JSON-serializable game data or UTF-8 text at path."""
    import json
    import os
    import tempfile
    path = _game_path(path)
    if path.suffix.lower() == ".json":
        try:
            text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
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
            return json.load(stream, parse_constant=invalid_constant, parse_float=finite_float)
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
