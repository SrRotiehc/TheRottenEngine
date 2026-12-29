"""Actual native engine .tre runner and Linux desktop package integration."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from run_project import load_engine

SCRIPT=r'''
import os,sys
from pathlib import Path
import tre as be
from sibling import VALUE
from root_import import ROOT_VALUE

assert __name__=="__main__"
assert Path.cwd().name != "scripts"
assert (Path.cwd()/"assets"/"value.txt").read_text()=="42"
assert VALUE+ROOT_VALUE==42
assert Path(sys.argv[0]).name=="main.py"
assert Path(sys.argv[0]).parent.name=="scripts"
if sys.argv[1:] == ["--fail"]:
    raise SystemExit(19)
assert sys.argv[1:]==["two words","--flag"],sys.argv
mesa=os.environ.get("TRE_TEST_MESA")
if mesa:
    be.setGPU("mesa",path=mesa)
elif sys.platform.startswith("linux"):
    be.setGPU("mesa")
be.start(64,64,"trusted .tre fixture")
be.setFPS(0)
cube=be.loadModel("cube",pos=(0,0,-2))
counter=0
def frame():
    global counter
    counter+=1
    cube.render()
    be.flip()
    if counter==3:
        Path("done.txt").write_text("3")
        print("PROJECT_ENTRY_OK",Path.cwd())
        return False
    return True
'''

NORMAL=r'''
import os,sys
import tre as be
mesa=os.environ.get("TRE_TEST_MESA")
if mesa:
    be.setGPU("mesa",path=mesa)
elif sys.platform.startswith("linux"):
    be.setGPU("mesa")
be.start(64,64,"desktop entry")
be.flip()
def frame():
    raise AssertionError("normal desktop loop must not be invoked again")
print("NORMAL_ENTRY_OK")
'''


def verify(args):
    engine=load_engine(args.engine)
    environment=dict(os.environ)
    environment["SDL_AUDIODRIVER"]="dummy"
    environment["TRE_PYTHON"]=sys.executable
    if args.mesa:
        environment["TRE_TEST_MESA"]=str(args.mesa.resolve(strict=True))
    elif sys.platform.startswith("linux"):
        environment["LIBGL_ALWAYS_SOFTWARE"]="1"
        if not (environment.get("DISPLAY") or environment.get("WAYLAND_DISPLAY")):
            environment.setdefault("SDL_VIDEODRIVER","offscreen")
    with tempfile.TemporaryDirectory(prefix="tre runner test ") as folder:
        root=Path(folder).resolve()
        source=root/"source with spaces"
        (source/"scripts").mkdir(parents=True)
        (source/"assets").mkdir()
        (source/"assets/value.txt").write_text("42")
        (source/"scripts/sibling.py").write_text("VALUE=21\n")
        (source/"root_import.py").write_text("ROOT_VALUE=21\n")
        (source/"scripts/main.py").write_text(SCRIPT,encoding="utf-8")
        (source/"normal.py").write_text(NORMAL,encoding="utf-8")
        archive=root/"project.tre"
        engine.packProject(source,archive,entry="scripts/main.py")
        before=archive.read_bytes()
        def run(command,check=True):
            return subprocess.run([str(x) for x in command],cwd=root,env=environment,
                                  capture_output=True,text=True,encoding="utf-8",errors="replace",
                                  check=check,timeout=90)
        runner=[sys.executable,"-I",ROOT/"tools/run_project.py","--engine",args.engine.resolve()]
        info=run([*runner,"--verify-only",archive])
        assert json.loads(info.stdout)["entry"]=="scripts/main.py"
        assert "PROJECT_ENTRY_OK" not in info.stdout
        executed=run([*runner,archive,"two words","--flag"])
        marker=[line for line in executed.stdout.splitlines() if line.startswith("PROJECT_ENTRY_OK ")]
        assert len(marker)==1,(executed.stdout,executed.stderr)
        extracted=Path(marker[0].removeprefix("PROJECT_ENTRY_OK "))
        assert not extracted.exists(),extracted
        assert not (root/"done.txt").exists()
        assert run([*runner,archive,"--fail"],check=False).returncode==19
        normal=root/"normal.tre"
        engine.packProject(source,normal,entry="normal.py")
        assert "NORMAL_ENTRY_OK" in run([*runner,normal]).stdout
        invalid=root/"invalid.tre"
        with zipfile.ZipFile(archive) as z, zipfile.ZipFile(invalid,"w") as out:
            for name in z.namelist():
                data=z.read(name)
                out.writestr(name,data+b"\n# changed" if name=="scripts/main.py" else data)
        for flags in ([],["--verify-only"]):
            rejected=run([*runner,*flags,invalid,"two words","--flag"] if not flags else [*runner,*flags,invalid],check=False)
            assert rejected.returncode==2 and "PROJECT_ENTRY_OK" not in rejected.stdout
        assert archive.read_bytes()==before
        if sys.platform.startswith("linux"):
            version=f"{sys.version_info.major}.{sys.version_info.minor}"
            base=[sys.executable,"-I",ROOT/"tools/package_game.py","--project",archive,
                  "--engine",args.engine.resolve(),"--platform","linux","--python-version",version]
            output=root/"game.run"
            completed=run([*base,"--output",output])
            assert "PROJECT_ENTRY_OK" not in completed.stdout # packaging doesn't run it
            with zipfile.ZipFile(output) as z:
                manifest=json.loads(z.read("manifest.json"))
                assert manifest["entry"]=="scripts/main.py"
                assert z.read("app/assets/value.txt")==b"42"
                assert z.read("app/scripts/main.py")==SCRIPT.encode()
            assert "PROJECT_ENTRY_OK" in run([output,"two words","--flag"]).stdout
            assert run([output,"--fail"],check=False).returncode==19
            persistent=root/"persistent"
            run([output,"--extract",persistent])
            assert "PROJECT_ENTRY_OK" in run([persistent/"run.sh","two words","--flag"]).stdout
            assert (persistent/"app/done.txt").read_text()=="3"
            assert not (root/"done.txt").exists()
            failed=root/"invalid.run"
            assert run([*base,"--project",invalid,"--output",failed],check=False).returncode!=0
            assert not failed.exists()
            assert run([*base,"--asset","assets","--output",failed],check=False).returncode!=0
            assert not failed.exists()
            # Reject engine shadowing, not silently choose project DLL/modules.
            (source/"tre.py").write_text("raise AssertionError('wrong engine')")
            conflict=root/"conflict.tre"
            engine.packProject(source,conflict,entry="scripts/main.py")
            assert run([*base,"--project",conflict,"--output",failed],check=False).returncode!=0
            assert not failed.exists()
    print("PROJECT_RUNNER_OK",sys.platform)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations")
    parser.add_argument("--mesa",type=Path,help="Trusted absolute Mesa DLL path for Windows")
    verify(parser.parse_args())
