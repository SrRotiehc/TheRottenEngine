"""Trusted binary wheel integrity and offline installation smoke test."""
import argparse
import base64
import csv
from email.parser import Parser
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from build_wheel import TARGETS, make_wheel, sha

SMOKE=r'''
import hashlib, importlib.metadata as md, pathlib, sys
import tre
assert md.version("TheRottenEngine")==sys.argv[1]
native=pathlib.Path(tre.__file__)
assert native.parent.name=="tre" and native.name.startswith("__init__.")
assert hashlib.sha256(native.read_bytes()).hexdigest()==sys.argv[2]
if sys.platform=="win32":
    assert (native.parent/"SDL2.dll").is_file()
    if sys.argv[3]:
        tre.setGPU("mesa",path=sys.argv[3])
else:
    tre.setGPU("mesa")
tre.start(96,64)
try:
    if sys.argv[3] or sys.platform.startswith("linux"):
        assert "Mesa" in tre._versions()["opengl"]
    model=tre.loadModel("cube",pos=(0,0,-2))
    model.render()
    tre.flip()
finally:
    tre.quit()
print("WHEEL_SMOKE_OK",sys.version.split()[0],native)
'''


def verify(args):
    target=args.platform
    source=args.compilations.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="tre-wheel-test-") as folder:
        root=Path(folder)
        first=root/"first";first.mkdir()
        second=root/"second";second.mkdir()
        wheels={}
        for version in ("3.11","3.12"):
            src,installed,tag=TARGETS[(target,version)]
            wheel=make_wheel(source,first,target,version,args.version,args.revision)
            duplicate=make_wheel(source,second,target,version,args.version,args.revision)
            assert wheel.read_bytes()==duplicate.read_bytes()
            wheels[version]=wheel
            try:
                make_wheel(source,first,target,version,args.version,args.revision)
            except FileExistsError:
                pass
            else:
                raise AssertionError("Existing wheel was overwritten")
            with zipfile.ZipFile(wheel) as archive:
                assert archive.testzip() is None
                assert archive.read("tre/"+installed)==(source/src).read_bytes()
                directory=f"therottenengine-{args.version}.dist-info/"
                assert archive.read(directory+"licenses/LICENSE.txt")== (source/"LICENSE.txt").read_bytes()
                assert archive.read(directory+"licenses/THIRD_PARTY_NOTICES.txt")== (source/"THIRD_PARTY_NOTICES.txt").read_bytes()
                if target=="windows":
                    assert archive.read("tre/SDL2.dll")== (source/"SDL2.dll").read_bytes()
                    assert archive.read(directory+"licenses/SDL2-LICENSE.txt")== (source/"SDL2-LICENSE.txt").read_bytes()
                else:
                    assert "tre/SDL2.dll" not in archive.namelist()
                metadata=Parser().parsestr(archive.read(directory+"METADATA").decode())
                assert metadata["Name"]=="TheRottenEngine" and metadata["Version"]==args.version
                assert not metadata.get_all("Requires-Dist")
                info=Parser().parsestr(archive.read(directory+"WHEEL").decode())
                assert info["Tag"]==tag and info["Root-Is-Purelib"]=="false"
                provenance=json.loads(archive.read(directory+"tre_build.json"))
                assert provenance["source_revision"]==args.revision
                assert provenance["source_files"][src]==sha((source/src).read_bytes())
                if target=="windows":
                    expected="python311.dll" if version=="3.11" else "python3.dll"
                    assert expected in provenance["windows_imported_dlls"]
                rows=list(csv.reader(io.StringIO(archive.read(directory+"RECORD").decode())))
                assert len(rows)==len(archive.namelist())
                assert {row[0] for row in rows}==set(archive.namelist())
                for name,digest,size in rows:
                    if name.endswith("/RECORD"):
                        assert digest==size==""
                    else:
                        payload=archive.read(name)
                        expected=base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).rstrip(b"=").decode()
                        assert digest=="sha256="+expected and int(size)==len(payload)
        # Reject tampered Compilations before any wheel output is written.
        bad=root/"tampered";bad.mkdir()
        name,_,_=TARGETS[(target,"3.12")]
        (bad/name).write_bytes(b"not the trusted binary")
        (bad/"SHA256SUMS").write_bytes((source/"SHA256SUMS").read_bytes())
        try:
            make_wheel(bad,root,target,"3.12",args.version,args.revision)
        except ValueError as error:
            assert "SHA256SUMS" in str(error),error
        else:
            raise AssertionError("Tampered artifact accepted")
        if args.build_only:
            print("WHEEL_BUILD_OK",target)
            return
        assert (target=="windows")== (sys.platform=="win32"),"Use --build-only for a foreign target"
        version="3.11" if sys.version_info[:2]==(3,11) else "3.12"
        src,_,_=TARGETS[(target,version)]
        venv.EnvBuilder(with_pip=True).create(root/"venv")
        python=root/"venv"/("Scripts/python.exe" if target=="windows" else "bin/python")
        env=dict(os.environ)
        env["PIP_DISABLE_PIP_VERSION_CHECK"]="1"
        env["SDL_AUDIODRIVER"]="dummy"
        if target=="linux" and not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
            env.setdefault("SDL_VIDEODRIVER","offscreen")
        if target=="linux":
            env["LIBGL_ALWAYS_SOFTWARE"]="1"
        def run(argv):
            subprocess.run([str(python),"-I",*argv],cwd=root,env=env,check=True,timeout=120)
        # Explicitly no network or dependency resolution.
        run(["-m","pip","install","--no-index","--no-deps","--no-cache-dir",str(wheels[version])])
        run(["-X","faulthandler","-c",SMOKE,args.version,sha((source/src).read_bytes()),str(args.mesa.resolve(strict=True)) if args.mesa else ""])
        run(["-m","pip","uninstall","-y","TheRottenEngine"])
        run(["-c","import importlib.util;assert importlib.util.find_spec('tre') is None"])
        print("WHEEL_INSTALL_OK",target,sys.version.split()[0])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compilations",type=Path,default=ROOT/"Compilations")
    parser.add_argument("--platform",choices=("linux","windows"),required=True)
    parser.add_argument("--version",required=True)
    parser.add_argument("--revision",required=True)
    parser.add_argument("--mesa",type=Path,help="trusted absolute Mesa DLL path (Windows)")
    parser.add_argument("--build-only",action="store_true")
    verify(parser.parse_args())
