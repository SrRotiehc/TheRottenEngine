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
