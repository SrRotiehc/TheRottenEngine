"""Standalone host and project diagnostics. Never imports TRE or game code."""
import argparse
import ast
import json
import os
import platform
import re
import shutil
import sys
import sysconfig
import unicodedata
from pathlib import Path, PurePosixPath

VC_DLLS = ("msvcp140.dll","msvcp140_2.dll","vcruntime140.dll","vcruntime140_1.dll")
# Check only path-bearing slots. In particular loadAsync's first argument
# is the asset kind and a sheet's other arguments are grid dimensions.
LOADERS = {name: ((0,), ("path","file")) for name in (
    "loadTexture","loadSound","loadVideo","loadFont","loadImage","loadProject",
    "openProject","projectInfo","extractProject","loadLighting","read_text","read_bytes","windowIcon","open")}
LOADERS.update({
    "loadModel": ((0,1,7), ("obj","path","file","texture","normalMap")),
    "loadAsync": ((1,), ("path","texture")),
    "loadSphere": ((0,), ("texture",)),
    "loadHud": ((0,), ("image","path","file")),
    "createParticles": ((0,), ("image",)),
    "atlas": ((0,), ("image",)),
    "spriteSheet": ((0,), ("image",)),
    "SpriteSheet": ((0,), ("image",)),
    "material": ((), ("texture","normalMap")),
    "texture": ((0,), ("source",)),
    "normalMap": ((0,), ("source",)),
})
MEDIA = {"loadVideo","recordVideo","exportMedia","muxMedia","openCameraInput"}
DESKTOP = MEDIA | {"createWindow","startOffscreen","setMouseCap","setGPU"}
EXTENSIONS = {".jpg",".jpeg",".gif",".aif",".aiff",".aifc",".m4a",".opus",".oga",".png",".bmp",".webp",".obj",".dds",".ktx",".ktx2",".tga",".glb",
              ".gltf",".mp4",".txt",".wav",".flac",".mp3",".ogg",".ttf",".otf",".json",
              ".fbx",".3ds",".stl",".ply",".dae",".tre",".mov",".webm",".avi",".csv"}

def vc_dlls(arch):
    # Native MSVC ARM64 builds do not import the x64 exception helper.
    return VC_DLLS[:-1] if arch in ("arm64","aarch64") else VC_DLLS

def windows_machine(path):
    with path.open("rb") as f:
        header=f.read(64)
        if len(header)!=64 or header[:2]!=b"MZ":return None
        f.seek(int.from_bytes(header[60:64],"little"))
        if f.read(4)!=b"PE\0\0":return None
        return int.from_bytes(f.read(2),"little")

def host(engine=None):
    from ctypes.util import find_library
    report={"os":platform.system(),"arch":platform.machine(),"version":platform.release(),
            "python":platform.python_version(),"issues":[],"warnings":[],
            "media":{tool:bool(shutil.which(tool)) for tool in ("ffmpeg","ffprobe")}}
    issues=report["issues"]
    if (sys.implementation.name!="cpython" or not (3,11)<=sys.version_info[:2]<=(3,15)
        or sys.maxsize<2**63-1 or sysconfig.get_config_var("Py_GIL_DISABLED")):
        issues.append("Select standard 64-bit CPython 3.11–3.15 with GIL.")
    arch=platform.machine().lower()
    if arch not in ("x86_64","amd64","aarch64","arm64"):issues.append("Unsupported desktop CPU")
    if sys.platform.startswith("linux"):
        report["libc"]=platform.libc_ver()
        report["sessions"]={k:bool(os.getenv(k)) for k in ("DISPLAY","WAYLAND_DISPLAY")}
        for lib in ("GL","SDL2-2.0","z","stdc++"):
            if not find_library(lib):report["warnings"].append("Check system library "+lib)
        if engine:
            name="tre.abi3.so" if sys.version_info[:2]!=(3,11) else "tre"+sysconfig.get_config_var("EXT_SUFFIX")
            binary=Path(engine)/name
            if binary.is_file():
                raw=binary.read_bytes()
                if raw[:6]!=b"\x7fELF\x02\x01" or int.from_bytes(raw[18:20],"little")!=(183 if arch in ("arm64","aarch64") else 62):
                    issues.append("Wrong module architecture")
                for soname in (b"libOpenGL.so.0",b"libGLX.so.0"):
                    if soname+b"\0" in raw and not find_library(soname[3:].split(b".")[0].decode()):
                        issues.append("Missing "+soname.decode())
                tags=[tuple(map(int,v.split(b"."))) for v in re.findall(rb"\bGLIBC_([0-9]+\.[0-9]+(?:\.[0-9]+)?)\x00",raw)]
                if tags:
                    report["glibcRequired"]=".".join(map(str,max(tags)))
                    kind,version=report["libc"]
                    if kind!="glibc" or not version or tuple(map(int,version.split(".")))<max(tags):
                        issues.append("Check glibc >= "+report["glibcRequired"])
            else:issues.append("Missing "+name)
    elif sys.platform=="win32":
        # Only check known runtime locations. Do not load third-party DLLs.
        dirs=[Path(sys.executable).parent,Path(os.environ.get("SystemRoot","C:/Windows"))/"System32"]
        if engine:
            dirs.append(Path(engine))
            arm=arch in ("arm64","aarch64")
            for name in ("SDL2.dll","tre.cp311-win_"+("arm64" if arm else "amd64")+".pyd"
                         if sys.version_info[:2]==(3,11) else "tre.pyd"):
                binary=Path(engine)/name
                if not binary.is_file():issues.append("Missing "+name)
                elif windows_machine(binary)!=(0xaa64 if arm else 0x8664):
                    issues.append("Check architecture of "+name)
        for dll in vc_dlls(arch):
            if not any((d/dll).is_file() for d in dirs):issues.append("Check Visual C++ Redistributable: "+dll)
    return report

def scan(files,target,minor=None):
    """Inspect only explicitly selected project files. Return advisory findings."""
    keys={unicodedata.normalize("NFC",n.casefold()):n for n in files}
    local={x.split("/")[0].split(".")[0] for x in files}
    found=[]
    def warn(reason):found.append(f"{name}:{node.lineno}: {reason}")
    def literal(arg):
        if isinstance(arg,ast.Constant) and isinstance(arg.value,str):return arg.value
        if isinstance(arg,ast.Call) and isinstance(arg.func,ast.Name) and arg.func.id=="Path" and len(arg.args)==1:
            return literal(arg.args[0])
    for name,path in files.items():
        if name.endswith((".dll",".pyd",".so")):
            if target=="android" or (target=="windows")==(name.endswith(".so")):
                found.append(name+": check native dependency for "+target)
        if not name.endswith(".py"):continue
        if path.stat().st_size>4*1024**2:
            found.append(name+": skipped oversized script")
            continue
        try:
            code=path.read_bytes()
            tree=ast.parse(code,name,feature_version=min(minor or sys.version_info.minor,sys.version_info.minor))
        except (SyntaxError,ValueError,RecursionError) as exc:
            found.append(f"{name}: check Python syntax for target ({exc})")
            continue
        for node in ast.walk(tree):
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                modules=[a.name for a in node.names] if isinstance(node,ast.Import) else ([] if node.level else [node.module])
                for module in modules:
                    m=module.split(".")[0]
                    if m not in sys.stdlib_module_names and m!="tre" and m not in local:
                        warn("check dependency for target: "+m)
                    if (m in ("winreg","msvcrt","winsound") and target!="windows") or (target=="windows" and m in ("fcntl","pwd","termios","grp")):
                        warn("platform-specific module: "+m)
            if not isinstance(node,ast.Call):continue
            method=getattr(node.func,"attr",getattr(node.func,"id",""))
            if target=="android" and method in DESKTOP:warn("check Android alternative for "+method)
            if target!="android" and method in MEDIA:warn("verify FFmpeg and FFprobe on target")
            if method in ("saveGame","write_text","write_bytes","saveWave","saveImage","screenshot"):
                warn("check writable persistent save location")
            if method not in LOADERS:continue
            positions,keywords=LOADERS[method]
            values=[node.args[i] for i in positions if i<len(node.args)]
            values.extend(k.value for k in node.keywords if k.arg in keywords)
            if method=="loadAsync":
                for k in node.keywords:
                    if k.arg=="options" and isinstance(k.value,ast.Dict):
                        values.extend(v for key,v in zip(k.value.keys,k.value.values)
                                      if literal(key) in ("texture","normalMap"))
            if method.startswith("read_") and isinstance(node.func,ast.Attribute):values.append(node.func.value)
            for arg in values:
                ref=literal(arg)
                if not ref:continue
                if re.match(r"^([a-zA-Z]:[\\/]|/|\\\\)",ref):
                    warn("absolute path: "+ref)
                    continue
                if PurePosixPath(ref).suffix.lower() not in EXTENSIONS:continue
                cleaned=str(PurePosixPath(ref.replace("\\","/")))
                match=keys.get(unicodedata.normalize("NFC",cleaned.casefold()))
                if not match:warn("missing asset: "+ref)
                elif match!=cleaned or "\\" in ref:warn(f"exact asset spelling: {ref} -> {match}")
    return sorted(set(found))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",type=Path)
    p.add_argument("--project",type=Path)
    p.add_argument("--target",choices=("linux","windows","android"),default="windows" if os.name=="nt" else "linux")
    p.add_argument("--strict",action="store_true")
    args=p.parse_args()
    result=host(args.engine)
    if args.project:
        root=args.project.resolve(strict=True)
        if not root.is_dir():p.error("Select a project directory")
        files={x.relative_to(root).as_posix():x for x in root.rglob("*")
               if x.is_file() and not x.is_symlink() and not {".git",".venv","__pycache__"}.intersection(x.relative_to(root).parts)}
        result["warnings"]+=scan(files,args.target)
    print(json.dumps(result,indent=2))
    sys.exit(int(bool(result["issues"] or (args.strict and result["warnings"]))))
