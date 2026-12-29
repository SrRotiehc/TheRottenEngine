#!/usr/bin/env python3
"""Experimental local TRE WebGL2 exporter. No network or code execution at export."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import os
import re
import shutil
import tempfile
import zipfile

RUNTIME_VERSION="314.0.8"
ABI="pyemscripten_2026_0_wasm32"
RUNTIME_FILES=("pyodide.mjs","pyodide.asm.mjs","pyodide.asm.wasm","python_stdlib.zip","pyodide-lock.json")
ROOT=Path(__file__).resolve().parents[2]


def project_source(path):
    """Reuse exact trusted TRE project v1 helper definitions from Hana.py."""
    src=Path(path).read_text("utf-8")
    tree=ast.parse(src,filename=str(path))
    nodes=[]
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)):
            name=node.name
            if name.startswith("_project_") or name in {"_tre_error","packProject","projectInfo","openProject","Project"}:
                nodes.append(node)
        elif isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            if node.targets[0].id.startswith("_project_"):
                nodes.append(node)
    source="\n\n".join(ast.get_source_segment(src,node) for node in nodes)+"\n"
    ns={}
    exec(compile(source,str(path),"exec"),ns)
    if not all(callable(ns.get(name)) for name in ("packProject","projectInfo","openProject")):
        raise ValueError("Official TRE project helpers are unavailable or changed")
    return source,ns


def fingerprint(path):
    h=hashlib.sha256()
    with path.open("rb") as file:
        while chunk:=file.read(1024*1024):
            h.update(chunk)
    return {"size":path.stat().st_size,"sha256":h.hexdigest()}


def require_regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular local file: {path}")


def verify_runtime(runtime):
    for name in (*RUNTIME_FILES,"package.json"):
        require_regular(runtime/name)
    meta=json.loads((runtime/"package.json").read_text("utf-8"))
    info=json.loads((runtime/"pyodide-lock.json").read_text("utf-8"))["info"]
    if meta["version"]!=RUNTIME_VERSION or info["python"]!="3.14.2" or info["abi_version"]!="2026_0" or info["platform"]!="emscripten_5_0_3":
        raise ValueError("Expected verified Pyodide 314.0.8 / Python 3.14.2 / Emscripten 5.0.3 runtime")


def verify_wheel(wheel):
    require_regular(wheel)
    if not wheel.name.endswith(f"-cp314-cp314-{ABI}.whl"):
        raise ValueError("Expected CPython 3.14 experimental TRE WebAssembly wheel")
    with zipfile.ZipFile(wheel) as z:
        modules=[i for i in z.infolist() if i.filename=="tre.cpython-314-wasm32-emscripten.so"]
        if len(modules)!=1 or modules[0].file_size>100*1024*1024:
            raise ValueError("Wheel is not a bounded TRE module")
        with z.open(modules[0]) as module:
            if module.read(4)!=b"\x00asm":
                raise ValueError("TRE binary is not WebAssembly")


def export(source,destination,*,entry=None,runtime,wheel,notices,save_id=None,hana_source=ROOT/"src/Hana.py"):
    if save_id is not None and (not isinstance(save_id,str) or re.fullmatch(r"[A-Za-z0-9_-]{1,64}",save_id) is None):
        raise ValueError("save_id must contain 1..64 ASCII letters, digits, underscores or hyphens")
    source=Path(source).absolute()
    if source.is_symlink():
        raise ValueError("Project source must not be a symbolic link")
    source=source.resolve(strict=True)
    runtime=Path(runtime).resolve(strict=True)
    wheel=Path(wheel).resolve(strict=True)
    notices=Path(notices).resolve(strict=True)
    destination=Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination=destination.resolve()
    if not destination.parent.is_dir():
        raise ValueError("Destination parent must exist")
    if source.is_dir() and destination.is_relative_to(source):
        raise ValueError("Export destination must be outside the project")
    if destination.is_relative_to(runtime) or destination.is_relative_to(notices):
        raise ValueError("Export destination must be outside the runtime and notices")
    verify_runtime(runtime)
    verify_wheel(wheel)
    api_source,api=project_source(hana_source)
    with tempfile.TemporaryDirectory(prefix=".tre-web-",dir=destination.parent) as tmp:
        stage=Path(tmp)/"export"
        stage.mkdir()
        project=stage/"project.tre"
        if source.is_dir():
            if entry is None:
                raise ValueError("Directory export requires --entry (e.g. main.py)")
            api["packProject"](source,project,entry=entry)
        elif source.suffix.lower()==".tre":
            # Verify before and after copying, and never import the entry here.
            api["projectInfo"](source)
            shutil.copyfile(source,project)
        else:
            raise ValueError("Source must be a project directory or TRE-project v1 .tre archive")
        manifest=api["projectInfo"](project)
        if entry is not None and manifest["entry"]!=entry:
            raise ValueError("Entry does not match verified .tre manifest")
        rt=stage/"runtime";rt.mkdir()
        for name in RUNTIME_FILES:
            shutil.copyfile(runtime/name,rt/name)
        destwheel=stage/"tre-web.whl"
        shutil.copyfile(wheel,destwheel)
        (stage/"project_api.py").write_text(api_source,encoding="utf-8")
        license_dir=stage/"LICENSES";license_dir.mkdir()
        files=list(notices.iterdir())
        if not files:
            raise ValueError("Supply runtime and TRE license notices")
        for p in files:
            require_regular(p)
            shutil.copyfile(p,license_dir/p.name)
        for name in ("index.html","game.js"):
            shutil.copyfile(Path(__file__).with_name(name),stage/name)
        records={str(p.relative_to(stage)).replace(os.sep,"/"):fingerprint(p)
                 for p in [project,destwheel,stage/"project_api.py",*(rt/n for n in RUNTIME_FILES)]}
        config={"format":"TRE-web-export","version":1,"experimental":True,
                "runtime":RUNTIME_VERSION,"abi":ABI,"entry":manifest["entry"],
                "project":manifest,"files":records,"save_id":save_id or records["project.tre"]["sha256"]}
        (stage/"export.json").write_text(json.dumps(config,ensure_ascii=False,indent=2)+"\n","utf-8")
        (stage/"README.txt").write_text(
            "Experimental TRE WebGL2 export. Serve directory via HTTP localhost or HTTPS.\n"
            "Example: python3 -m http.server 8000; open http://localhost:8000/\n"
            "Start game explicitly; execute only projects you trust. See LICENSES.\n"
            "Game entry defines frame() called via requestAnimationFrame; avoid blocking while loops.\n"
            "Web experiment: one canvas, no GPU timer, no model GPU skinning, no native FPS caps,\n"
            "no audio/media, JPEG/WebP or Assimp formats; native OBJ, PNG, primitives and HUD supported.\n"
            "No external publishing or network dependency for the exported runtime.\n","utf-8")
        # Publish only a complete verified directory, never overwrite.
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        stage.rename(destination)
    return str(destination)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("destination")
    p.add_argument("--entry")
    p.add_argument("--save-id",help="Stable browser save namespace across project revisions (1..64 ASCII letters/digits/_/-)")
    p.add_argument("--runtime",required=True)
    p.add_argument("--wheel",required=True)
    p.add_argument("--notices",required=True)
    p.add_argument("--hana-source",default=str(ROOT/"src/Hana.py"))
    a=p.parse_args()
    try:
        print(export(a.source,a.destination,entry=a.entry,runtime=a.runtime,wheel=a.wheel,
                     notices=a.notices,save_id=a.save_id,hana_source=a.hana_source))
    except (ValueError,RuntimeError,OSError,zipfile.BadZipFile) as e:
        p.exit(2,f"TRE web export: {e}\n")


if __name__=="__main__":
    main()
