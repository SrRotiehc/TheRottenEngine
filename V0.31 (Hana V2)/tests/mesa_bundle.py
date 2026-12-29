"""Mesa package opt-in checks (portable structural fixtures; optional real Windows smoke)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from package_game import MESA_CONFIG


def pe_fixture(dll=True,machine=0x8664):
    """Header-only test fixture; never an executable/runtime or release file."""
    data=bytearray(128)
    data[:2]=b"MZ"
    struct.pack_into("<I",data,60,64)
    data[64:68]=b"PE\0\0"
    struct.pack_into("<H",data,68,machine)
    struct.pack_into("<H",data,86,0x2000 if dll else 0x0002)
    return bytes(data)


def structural(root):
    game=root/"game"
    game.mkdir()
    (game/"main.py").write_text("raise AssertionError('must not execute while packaging')\n")
    engine=root/"engine"
    engine.mkdir()
    for name in ("tre.pyd","SDL2.dll"):
        (engine/name).write_bytes(pe_fixture())
    for name in ("LICENSE.txt","THIRD_PARTY_NOTICES.txt","SDL2-LICENSE.txt"):
        (engine/name).write_text("STRUCTURAL TEST ONLY")
    runtime=root/"runtime"
    runtime.mkdir()
    for name in ("python.exe","python3.dll","python312.dll"):
        (runtime/name).write_bytes(pe_fixture(dll=name.endswith(".dll")))
    (runtime/"LICENSE.txt").write_text("STRUCTURAL TEST ONLY")
    with zipfile.ZipFile(runtime/"python312.zip","w") as z:
        z.writestr("test.txt","STRUCTURAL TEST ONLY")
    mesa=root/"curated mesa"
    (mesa/"licenses").mkdir(parents=True)
    (mesa/"deps").mkdir()
    (mesa/"opengl32.dll").write_bytes(pe_fixture())
    (mesa/"deps/libgallium_wgl.dll").write_bytes(pe_fixture())
    (mesa/"licenses/MESA.txt").write_text("STRUCTURAL TEST ONLY: simulated notice")
    (mesa/"licenses/dependencies.txt").write_text("STRUCTURAL TEST ONLY: simulated component notices")
    base=[sys.executable,"-I",str(ROOT/"tools/package_game.py"),"--entry",str(game/"main.py"),
          "--engine",str(engine),"--platform","windows","--python-version","3.12","--runtime",str(runtime)]
    options=["--mesa-runtime",str(mesa),"--mesa-notice","licenses/MESA.txt","--mesa-notice","licenses/dependencies.txt"]
    def run(extra,output,ok=True):
        result=subprocess.run([*base,*extra,"--output",str(output)],cwd=root,
                              capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60)
        assert (result.returncode==0)==ok,(result.returncode,result.stdout,result.stderr)
        assert output.exists()==ok
        return result
    archive=root/"mesa.zip"
    run(options,archive)
    default=root/"default.zip"
    run([],default)
    second=root/"same.zip"
    run(options,second)
    assert archive.read_bytes()==second.read_bytes()
    with zipfile.ZipFile(default) as z:
        info=json.loads(z.read("manifest.json"))
        assert "mesa" not in info and not any(n.startswith("mesa/") for n in z.namelist())
    with zipfile.ZipFile(archive) as z:
        info=json.loads(z.read("manifest.json"))
        assert info["mesa"]=={"opengl":"mesa/opengl32.dll",
            "notices":["mesa/licenses/MESA.txt","mesa/licenses/dependencies.txt"],"selection":"explicit"}
        for file in ("opengl32.dll","deps/libgallium_wgl.dll","licenses/MESA.txt","licenses/dependencies.txt"):
            payload=z.read("mesa/"+file)
            assert payload==(mesa/file).read_bytes()
            assert hashlib.sha256(payload).hexdigest()==info["files"]["mesa/"+file]["sha256"]
        assert "app/opengl32.dll" not in z.namelist()
        target=root/"extracted spaces 雪"
        z.extractall(target)
    # Exercise the exact launcher helper, but never load a fake binary.
    namespace={"os":os}
    exec(MESA_CONFIG,namespace)
    configure=namespace["configure_packaged_mesa"]
    previous=os.environ.get("TRE_PACKAGED_MESA")
    try:
        os.environ.pop("TRE_PACKAGED_MESA",None)
        configure(target,{"platform":"windows"})
        assert "TRE_PACKAGED_MESA" not in os.environ
        configure(target,info)
        assert Path(os.environ["TRE_PACKAGED_MESA"]).samefile(target/"mesa/opengl32.dll")
        assert Path(os.environ["TRE_PACKAGED_MESA"]).is_absolute()
        (target/"mesa/opengl32.dll").unlink()
        try:
            configure(target,info)
        except SystemExit:
            pass
        else:
            raise AssertionError("Missing bundled DLL was accepted")
    finally:
        if previous is None:
            os.environ.pop("TRE_PACKAGED_MESA",None)
        else:
            os.environ["TRE_PACKAGED_MESA"]=previous
    bad=root/"bad.zip"
    run(["--mesa-runtime",str(mesa)],bad,False)
    run(["--mesa-notice","licenses/MESA.txt"],bad,False)
    run([*options,"--mesa-notice","../game/main.py"],bad,False)
    run([*options,"--mesa-notice","licenses/MESA.txt"],bad,False)
    run([*options,"--platform","linux"],bad,False)
    run(options,mesa/"inside.zip",False)
    dll=mesa/"opengl32.dll"
    dll.write_bytes(pe_fixture(machine=0x14c))
    run(options,bad,False)
    dll.write_bytes(pe_fixture(dll=False))
    run(options,bad,False)
    dll.write_bytes(pe_fixture())
    (mesa/"dxil.dll").write_bytes(pe_fixture())
    run(options,bad,False)
    (mesa/"dxil.dll").unlink()
    (mesa/"install.cmd").write_text("STRUCTURAL TEST ONLY")
    run(options,bad,False)
    (mesa/"install.cmd").unlink()
    (mesa/"licenses/MESA.txt").write_text("")
    run(options,bad,False)
    (mesa/"licenses/MESA.txt").write_text("STRUCTURAL TEST ONLY")
    # Symlink/reparse point rejection where the OS permits creation.
    link=mesa/"link.dll"
    try:
        link.symlink_to(dll)
    except (OSError,NotImplementedError):
        pass
    else:
        run(options,bad,False)
        link.unlink()
    print("MESA_BUNDLE_STRUCTURE_OK")


def real_smoke(root,args):
    # Optional, only with a caller-selected trusted, license-reviewed x64
    # Mesa directory. This private test archive is never published.
    if sys.platform!="win32" or not args.notice:
        raise SystemExit("Real Mesa bundle smoke needs Windows and --notice entries for a curated Mesa directory.")
    sys.path.insert(0,str(ROOT/"tests"))
    from windows_package import runtime_fixture
    runtime=root/"runtime"
    runtime_fixture(runtime)
    game=root/"source"
    game.mkdir()
    (game/"main.py").write_text(
        "import os,sys\nfrom pathlib import Path\nimport tre as be\n"
        "driver=Path(os.environ['TRE_PACKAGED_MESA'])\n"
        "assert driver.is_absolute() and driver.parent.name=='mesa'\n"
        "assert driver.parent.parent.samefile(Path.cwd().parent)\n"
        "be.setGPU('mesa',path=str(driver))\n"
        "be.start(64,64,'Bundled Mesa test')\n"
        "assert 'Mesa' in be._versions()['opengl']\n"
        "renderer=be.gpuName()\n"
        "if os.environ.get('GALLIUM_DRIVER')=='llvmpipe': assert 'llvmpipe' in renderer.lower(),renderer\n"
        "import ctypes\n"
        "kernel=ctypes.WinDLL('kernel32',use_last_error=True)\n"
        "kernel.GetModuleHandleW.argtypes=[ctypes.c_wchar_p]; kernel.GetModuleHandleW.restype=ctypes.c_void_p\n"
        "handle=kernel.GetModuleHandleW(str(driver)); assert handle,ctypes.get_last_error()\n"
        "buffer=ctypes.create_unicode_buffer(32768)\n"
        "kernel.GetModuleFileNameW.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_uint32]; kernel.GetModuleFileNameW.restype=ctypes.c_uint32\n"
        "assert kernel.GetModuleFileNameW(handle,buffer,len(buffer))>0\n"
        "assert Path(buffer.value).samefile(driver),(buffer.value,driver)\n"
        "be.loadModel('cube',pos=(0,0,-2)).render()\n"
        "be.flip()\nbe.quit()\nprint('PACKAGED_MESA_RENDER_OK',renderer,ascii(str(driver)))\n"
        "raise SystemExit(17)\n",encoding="utf-8")
    version=f"{sys.version_info.major}.{sys.version_info.minor}"
    archive=root/"game.zip"
    cmd=[sys.executable,"-I",str(ROOT/"tools/package_game.py"),"--entry",str(game/"main.py"),
         "--engine",str(args.engine.resolve(strict=True)),"--platform","windows","--python-version",version,
         "--runtime",str(runtime),"--mesa-runtime",str(args.mesa_runtime.resolve(strict=True)),"--output",str(archive)]
    for notice in args.notice:
        cmd.extend(("--mesa-notice",notice))
    subprocess.run(cmd,cwd=root,check=True,timeout=180)
    extracted=root/"extracted spaces 雪"
    with zipfile.ZipFile(archive) as z:
        z.extractall(extracted)
    env=dict(os.environ)
    env["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
    child=subprocess.run([str(extracted/"runtime/python.exe"),"-I",str(extracted/"launch.py")],
                         cwd=root,env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=90)
    assert child.returncode==17 and "PACKAGED_MESA_RENDER_OK" in child.stdout,(child.returncode,child.stdout,child.stderr)
    print(child.stdout.strip())
    print("MESA_BUNDLE_RENDER_OK")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations")
    parser.add_argument("--mesa-runtime",type=Path,help="Optional real Windows smoke: curated licensed Mesa x64 directory")
    parser.add_argument("--notice",action="append",default=[],help="Redistribution notice relative to real Mesa directory (repeat)")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tre-mesa-bundle-test-") as folder:
        root=Path(folder).resolve()
        test=root/"structure";test.mkdir()
        structural(test)
        if args.mesa_runtime:
            actual=root/"actual";actual.mkdir()
            real_smoke(actual,args)
        else:
            print("MESA_BUNDLE_RENDER_SKIPPED: no curated, license-reviewed Mesa runtime supplied")
