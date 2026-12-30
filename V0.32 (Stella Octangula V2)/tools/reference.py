"""Build or check the complete TRE Markdown reference against a local extension."""
import argparse
import ast
import inspect
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "REFERENCE.md"
TABLES = (ROOT.parent / "API.md", ROOT / "API.md")
ROW = re.compile(r'^\| <a name="([^"]+)"></a>(.+?) \| (.*) \|$')

# The embedded Python helpers have no nanobind docstring. Some native calls
# expose an opaque object or tuple. Spell out the useful shape in both cases.
RESULTS = {
    # Stella gameplay
    "ScriptGroup.watch": "None",
    "ScriptGroup.reload": "None",
    "tre.restart": "None",
    "tre.setCCD": "None",
    "tre.solveIK": "float",
    "Joint.step": "None",
    "Joint.close": "None",
    "tre.createJoint": "Joint",
    "Ragdoll.render": "None",
    "Ragdoll.close": "None",
    "tre.createRagdoll": "Ragdoll",
    "StateMachine.add": "StateMachine",
    "StateMachine.change": "None",
    "StateMachine.update": "None",
    "tre.stateMachine": "StateMachine",
    "Mixer.volume": "float",
    "Mixer.play": "Playback",
    "Mixer.stop": "None",
    "Mixer.close": "None",
    "tre.audioMixer": "Mixer",
    "Translations.select": "None",
    "tre.translations": "Translations",
    "PrefabInstance.render": "None",
    "PrefabInstance.close": "None",
    "Prefab.spawn": "PrefabInstance",
    "Prefab.close": "None",
    "tre.loadPrefab": "Prefab",
    "tre.findPath": "list[tuple[int,int]]",
    "NavMesh.locate": "int or None",
    "NavMesh.block": "None",
    "NavMesh.path": "list[tuple[float,float,float]]",
    "tre.createNavMesh": "NavMesh",
    "WorldStream.update": "dict",
    "WorldStream.close": "None",
    "tre.streamWorld": "WorldStream",
    "VirtualTexture.page": "TextureSource",
    "VirtualTexture.render": "None",
    "VirtualTexture.close": "None",
    "tre.virtualTexture": "VirtualTexture",
    "Interface.begin": "None",
    "Interface.button": "bool",
    "Interface.progress": "None",
    "Interface.slider": "float",
    "Interface.textBox": "str",
    "Interface.close": "None",
    "tre.createUI": "Interface",
    "tre.debugDraw": "None",
    "tre.setRenderThreads": "None",
    "tre.setPostEffects": "None",
    "tre.setPBR": "None",
    "LightProbes.sample": "tuple[float,float,float]",
    "LightProbes.apply": "None",
    "tre.bakeProbes": "LightProbes",
    "tre.pick3D": "(Model, distance, point) or None",
    "Mouse3D.update": "dict",
    "tre.mouse3D": "Mouse3D",
    "tre.mutualTLS": "Any",
    "GameServer.status": "dict",
    "GameServer.poll": "list[dict]",
    "GameServer.snapshot": "dict",
    "GameServer.close": "None",
    "tre.startServer": "GameServer",
    "GameClient.send": "int",
    "GameClient.poll": "list[dict]",
    "GameClient.snapshot": "dict",
    "GameClient.close": "None",
    "tre.connect": "GameClient",
    # End Stella
    "tre.loadScripts": "ScriptGroup", "ScriptGroup.add": "ModuleType",
    "ScriptGroup.get": "ModuleType", "ScriptGroup.enable": "None",
    "ScriptGroup.emit": "None", "ScriptGroup.remove": "None", "ScriptGroup.close": "None",
    "Camera.axes": "(right, up, forward)", "Model.axes": "(local X, local Y, local Z)",
    "tre.start": "None", "tre.setGPU": "list", "tre.timer": "Timer",
    "tre.gradualAdd": "callable", "tre.lerp": "number or tuple", "tre.setScene": "None", "tre.restartScene": "None",
    "tre.hudGroup": "HudGroup", "tre.atlas": "Atlas", "tre.createParticles": "Particles",
    "tre.loadAsync": "AssetTask", "tre.loadSphere": "Model", "tre.spriteSheet": "SpriteSheet",
    "tre.saveGame": "None", "tre.loadGame": "JSON value or str", "tre.createRandom": "RandomStream",
    "tre.vectorDot": "float", "tre.vectorCross": "(x, y, z)", "tre.vectorLength": "float",
    "tre.vectorNormalize": "tuple", "tre.vectorDistance": "float", "tre.clamp": "float",
    "tre.smoothstep": "float", "tre.remap": "float", "tre.noise2D": "float",
    "tre.bugReport": "dict", "tre.saveImage": "None", "tre.screenshot": "None",
    "tre.exportMedia": "str", "tre.cropImage": "(w, h, RGBA bytes)", "tre.saveWave": "None",
    "tre.recordVideo": "FrameRecorder", "tre.createSurfaceTransition": "SurfaceTransition",
    "tre.packProject": "str", "tre.projectInfo": "dict", "tre.openProject": "Project",
    "tre.extractProject": "str", "tre.openCameraInput": "CameraInput", "tre.muxMedia": "str",
    "tre.appDirectory": "str", "tre.openAppStorage": "AppStorage", "tre.systemInfo": "dict",
    "tre.setCompatibility": "None", "tre.capabilities": "dict", "tre.safeArea": "(x, y, w, h)",
    "tre.androidMedia": "str", "tre.gpuCapabilities": "dict or None",
    "tre.raycast": "(Model, distance, point) or None",
    "tre.raycast2D": "(Hud, distance, point) or None",
    "tre.raycastBatch": "list[hit or None]", "tre.controllers": "list[(id, name)]",
    "tre.controllerSensors": "list[str]", "tre.deviceSensors": "list[(id, type, name)]",
    "tre.sensorData": "(x, y, z)", "tre.controllerSensorData": "(x, y, z)",
    "tre.touchPoints": "list[(id, finger, x, y, pressure)]",
    "tre.touchGestures": "list[(id, x, y, dx, dy, scale, angle)]",
    "tre.captureFrame": "(w, h, RGBA bytes)", "tre.raytraceImage": "(w, h, RGBA bytes)",
    "tre.resolution": "(width, height)", "tre.displayModes": "list[(width, height, Hz)]",
    "Camera.shake": "None", "Camera.forward": "(x, y, z)", "Camera.right": "(x, y, z)",
    "Camera.up": "(x, y, z)", "Camera.distanceTo": "float",
    "Camera.worldToScreen": "(x, y, depth) or None", "Camera.screenToWorld": "(x, y, z)",
    "Model.lookAt": "None", "Model.addLOD": "None", "Model.renderInstances": "ModelGroup or None",
    "Model.slicePlane": "(Model or None, Model or None)", "Timer.cancel": "None",
    "HudGroup.move": "None", "HudGroup.shake": "None", "HudGroup.render": "None",
    "Atlas.sprite": "Hud", "AssetTask.ready": "bool", "AssetTask.result": "loaded asset",
    "SpriteSheet.animation": "SpriteAnimation", "SpriteSheet.sprite": "Hud",
    "SpriteSheet.play": "SpriteAnimation", "RandomStream.random": "float",
    "RandomStream.randint": "int", "RandomStream.uniform": "float", "RandomStream.choice": "item",
    "RandomStream.shuffle": "list", "RandomStream.state": "str", "RandomStream.restore": "None",
    "FrameRecorder.frameCount": "int", "FrameRecorder.append": "int",
    "FrameRecorder.cancel": "None", "FrameRecorder.finish": "str",
    "SurfaceTransition.toWorld": "Model", "SurfaceTransition.toHud": "Hud",
    "SurfaceTransition.render": "None", "Project.asset": "str", "Project.close": "None",
    "CameraInput.start": "None", "CameraInput.read": "(w, h, RGBA bytes) or None",
    "CameraInput.running": "bool", "CameraInput.format": "(width, height, fps)",
    "CameraInput.received": "int", "CameraInput.dropped": "int", "CameraInput.error": "str or None",
    "CameraInput.stop": "None", "CameraInput.close": "None", "AppStorage.mkdir": "None",
    "AppStorage.list": "list[(path, kind, size or None)]", "AppStorage.read": "bytes or str",
    "AppStorage.write": "int", "AppStorage.copy": "int", "AppStorage.move": "None",
    "AppStorage.space": "dict", "RayScene.render": "(w, h, RGBA bytes)",
    "tre.inputMap": "InputMap",
    "tre.bindAction": "None",
    "tre.actionContext": "None",
    "tre.actionDown": "bool",
    "tre.actionPressed": "bool",
    "tre.actionReleased": "bool",
    "tre.actionAxis": "float",
    "tre.own": "resource",
    "tre.registerScene": "None",
    "tre.changeScene": "None",
    "tre.loadScene": "None",
    "tre.unloadScene": "None",
    "tre.preload": "Preload",
    "tre.warmup": "None",
    "tre.setProfiler": "None",
    "tre.profilerReport": "dict",
    "tre.showProfiler": "None",
    "InputMap.clear": "None",
    "InputMap.context": "None",
    "InputMap.bind": "None",
    "InputMap.save": "None",
    "InputMap.value": "float",
    "InputMap.down": "bool",
    "InputMap.pressed": "bool",
    "InputMap.released": "bool",
    "Preload.progress": "dict",
    "Preload.ready": "bool",
    "Preload.result": "dict",
    "Preload.close": "None",
    "LiquidSurface.height": "float or None",
}


def signatures(tre, owner, name, fn):
    """Extract real defaults, keyword-only markers and every overload."""
    if owner == "tre" and name in ("setGPU", "start"):
        fn = tre._gpu_native if name == "setGPU" else tre._start_native
    if inspect.isfunction(fn):
        specs = [name + str(inspect.signature(fn))]
    else:
        specs = [line.split(" -> ", 1)[0] for line in (fn.__doc__ or "").splitlines()
                 if line.startswith(name + "(") and " -> " in line]
    if not specs:
        raise ValueError(f"No signature for {owner}.{name}")
    receiver = {"tre":"tre", "Camera":"tre.camera", "ModelGroup":"group",
                "TextureSource":"source"}.get(owner, owner[:1].lower() + owner[1:])
    calls = []
    for spec in specs:
        args = ast.parse("def " + spec + ": pass").body[0].args
        if owner != "tre" and args.args and args.args[0].arg == "self":
            args.args.pop(0)
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
            arg.annotation = None
        calls.append(f"`{receiver}.{name}({ast.unparse(args)})`")
    return "<br>".join(dict.fromkeys(calls))


def inventory(tre):
    owners = [tre] + [v for k, v in vars(tre).items()
                      if not k.startswith("_") and isinstance(v, type)]
    entries = {}
    for owner in owners:
        for name, fn in vars(owner).items():
            if name.startswith("_") or not callable(fn) or isinstance(fn, type):
                continue
            full = owner.__name__ + "." + name
            anchor = full.lower().replace("texturesource.", "source.").replace(".", "-")
            result = RESULTS.get(full)
            if result is None:
                types = [line.split(" -> ", 1)[1].replace("tre.", "")
                         for line in (fn.__doc__ or "").splitlines()
                         if line.startswith(name + "(") and " -> " in line]
                result = " or ".join(dict.fromkeys(types))
            if not result or anchor in entries:
                raise ValueError("Missing return type or duplicate entry for " + full)
            entries[anchor] = (owner.__name__, name, result, signatures(tre, owner.__name__, name, fn))
    stale = set(RESULTS) - {o+"."+n for o, n, _, _ in entries.values()}
    if stale:
        raise ValueError(f"Unknown return overrides: {sorted(stale)}")
    return entries


def read_tables():
    entries = {}
    for path in TABLES:
        body = path.read_text(encoding="utf-8").split("## Compatibility helpers")[0]
        body = body.split("## Alphabetical index")[0]
        for line in body.splitlines():
            if not line.startswith('| <a name="'):
                continue
            anchor, signature, description = ROW.fullmatch(line).groups()
            if anchor in entries:
                raise ValueError("Repeated API anchor " + anchor)
            # The combined file lives in the version directory.
            if path.parent == ROOT.parent:
                description = description.replace("V0.30%20%28Hana%29/", "")
                description = description.replace("](#", "](../API.md#")
            if anchor in ("model-addphysics", "modelgroup-addphysics"):
                description += (' Stella Octangula V2 also supports `collider="mesh"` using the model’s indexed triangle '
                                'surfaces. Omit `size` and `offset`. See [mesh collisions](README.md#mesh-collisions).')
            entries[anchor] = signature, description
    return entries


def render(tre):
    calls = inventory(tre)
    tables = read_tables()
    if calls.keys() != tables.keys():
        raise ValueError(f"Module/table mismatch: {sorted(calls.keys() ^ tables.keys())}")
    groups = defaultdict(list)
    for anchor, (owner, name, result, signature) in calls.items():
        _, description = tables[anchor]
        groups[owner].append((name, anchor, signature, result, description))
    order = sorted(groups, key=lambda key: (key != "tre", key.lower()))
    lines = [
        "# TheRottenEngine V0.32 · Stella Octangula V2 reference", "",
        "[Getting started](README.md) · [Keyboard and input](docs/INPUT.md) · "
        "[Guia em português](docs/GUIA.pt-BR.md) · [Frame timing](API.md#frame-and-coordinate-guide) · "
        "[Error codes](API.md#error-codes) · [Compatibility](tools/COMPATIBILITY.md)", "",
        f"Find all **{len(calls)} public functions and methods** below. Each name counts once across overloads. "
        "Search for a method name or choose the type of object you already have.", "",
        "## Objects", "",
        " · ".join(f"[{o} ({len(groups[o])})](#{o.lower()})" for o in order), "",
        "## How to read the tables", "",
        "- Use `import tre`. Call module functions as `tre.loadModel(...)` and camera methods on `tre.camera`. "
        "For other types, use the returned instance. For example, `ball = tre.loadSphere()` gives a `Model`, so call `ball.render()`.",
        "- A bare `*` starts keyword-only arguments. Arguments before `/` are positional only. For a getter/setter pair such as `model.pos()` and "
        "`model.pos(x, y, z)` the getter returns a value and the setter usually returns `None`.",
        "- Each heading identifies the receiver type. Example names such as `hud`, `group`, `sound` and "
        "`spriteSheet` are variables in your script. `tre.camera` is the shared view for the selected window.",
        "- Times use seconds unless the parameter specifies another unit. Angles use degrees. "
        "HUD coordinates start at the top left. RGB color channels use 0–255 and opacity uses 0–1.",
        "- For grouped settings such as `tre.defaults` and `tre.lighting` see the [V0.32 overview](API.md). "
        "For inherited methods, also see [TextureSource](#texturesource).", "",
        "<!-- Generated by tools/reference.py from both API.md files and the compiled extension. -->", "",
    ]
    for owner in order:
        lines.extend(["## " + owner, "", "[Objects](#objects) · [Input names](docs/INPUT.md#key-names)",
                      "", "| Call | Returns | Behavior |", "| --- | --- | --- |"])
        for _, anchor, signature, result, description in sorted(groups[owner], key=lambda row:row[0].lower()):
            lines.append(f'| <a name="{anchor}"></a>{signature} | `{result}` | {description} |')
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT/"Compilations")
    parser.add_argument("--check", action="store_true", help="Compare without rewriting the file")
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    sys.path.insert(0, str(engine))
    import tre
    if Path(tre.__file__).resolve().parent != engine or tre.__version__ != "0.32":
        raise SystemExit("Select the TRE V0.32 module directory with --engine")
    document = render(tre)
    if args.check:
        if OUTPUT.read_text(encoding="utf-8") != document:
            raise SystemExit("Stale reference. Run python tools/reference.py with the TRE V0.32 module.")
    else:
        OUTPUT.write_text(document, encoding="utf-8", newline="\n")
    print("HANA_REFERENCE_OK", document.count('| <a name="'))


if __name__ == "__main__":
    main()
