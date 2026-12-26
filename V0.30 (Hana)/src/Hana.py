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
    import shutil
    exe = shutil.which(name)
    if exe is None:
        raise _tre_error(RuntimeError("TRE could not find " + name + "; install FFmpeg and add it to PATH."),
                         "TRE-E003")
    return exe


def _media_command(args, timeout, capture=False):
    import subprocess
    import sys
    import tempfile
    try:
        with tempfile.TemporaryFile() as errors:
            result = subprocess.run(args, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                                    stderr=errors, timeout=timeout, shell=False,
                                    creationflags=0x08000000 if sys.platform == "win32" else 0)
            if result.returncode:
                errors.seek(0)
                reason = errors.read(4096).decode("utf-8", errors="replace").strip()
                raise _tre_error(RuntimeError("TRE media command failed: " + reason), "TRE-E003")
            return result.stdout if capture else None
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
