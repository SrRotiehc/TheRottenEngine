"""Windows native launcher integration, using only the installed CI CPython.

Build a test-only embeddable-layout fixture from sys.base_prefix; no external
runtime download, no release artifact. Packaging real games still requires the
user's trusted embeddable CPython distribution.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
TOOL=ROOT/"tools"/"package_game.py"


def runtime_fixture(target):
    """Copy the active Windows installation's binary runtime, not site packages."""
    source=Path(sys.base_prefix)
    digits=f"{sys.version_info.major}{sys.version_info.minor}"
    target.mkdir()
    required=["python.exe","python3.dll",f"python{digits}.dll","LICENSE.txt"]
    for name in required:
        file=source/name
        assert file.is_file(),f"CI CPython runtime file missing: {file}"
        shutil.copyfile(file,target/name)
    # Native stdlib extension modules and their DLL dependencies.
    for directory in (source,source/"DLLs"):
        for file in sorted(directory.iterdir()):
            if file.is_file() and file.suffix.lower() in (".dll",".pyd"):
                dest=target/file.name
                if not dest.exists():
                    shutil.copyfile(file,dest)
    # Use the installed standard library; omit third-party packages, caches,
    # tests, and graphical demo packages. This is a test runtime only.
    lib=source/"Lib"
    excluded={"site-packages","__pycache__","test","tests","tkinter","idlelib","turtledemo"}
    with zipfile.ZipFile(target/f"python{digits}.zip","w",compression=zipfile.ZIP_STORED) as z:
        for directory,dirs,files in os.walk(lib):
            dirs[:]=sorted(d for d in dirs if d not in excluded)
            for name in sorted(files):
                file=Path(directory)/name
                if file.suffix.lower() in (".pyc",".pyo"):
                    continue
                z.write(file,file.relative_to(lib).as_posix())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mesa",required=True,type=Path,help="absolute path of the trusted CI Mesa opengl32.dll")
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations")
    args=parser.parse_args()
    assert sys.platform=="win32"
    mesa=args.mesa.resolve(strict=True)
    version=f"{sys.version_info.major}.{sys.version_info.minor}"
    with tempfile.TemporaryDirectory(prefix="TRE package test ") as folder:
        root=Path(folder)
        runtime=root/"runtime fixture"
        runtime_fixture(runtime)
        game=root/"game source 雪"
        game.mkdir()
        assets=game/"assets"
        assets.mkdir()
        (assets/"value.txt").write_text("42",encoding="utf-8")
        (game/"not-included.txt").write_text("private fixture",encoding="utf-8")
        expected=["", "two words", 'literal "quotes"', "trailing\\",
                  'slash-before-quote\\\"', 'double trailing\\\\',
                  "%PATH%", "!VAR!", "& echo injected > sentinel.txt",
                  "| < > ^", "星", "tab\tvalue"]
        script=(
            "import os,sys\nfrom pathlib import Path\nimport tre as be\n"
            f"assert sys.argv[1:]=={expected!r},sys.argv\n"
            "assert Path(sys.executable).parent.name=='runtime'\n"
            "assert Path.cwd().name=='app'\n"
            "assert Path('assets/value.txt').read_text()=='42'\n"
            "assert not Path('not-included.txt').exists()\n"
            "assert not Path('sentinel.txt').exists()\n"
            "be.setGPU('mesa',path=os.environ['TRE_TEST_MESA'])\n"
            "be.start(64,64,'windows packaging test')\n"
            "assert 'Mesa' in be._versions()['opengl']\n"
            "be.flip()\nbe.stop()\nbe.quit()\n"
            "Path('save.txt').write_text('saved')\n"
            "print('WINDOWS_PACKAGE_GAME_OK')\n"
            "raise SystemExit(19)\n"
        )
        (game/"main.py").write_text(script,encoding="utf-8")
        archive=root/"game.zip"
        subprocess.run([sys.executable,str(TOOL),"--entry",str(game/"main.py"),
                        "--asset","assets","--engine",str(args.engine.resolve()),
                        "--platform","windows","--python-version",version,
                        "--runtime",str(runtime),"--build-launcher","--output",str(archive)],
                       cwd=root,check=True,timeout=180)
        extracted=root/"extracted with spaces 雪"
        with zipfile.ZipFile(archive) as z:
            manifest=json.loads(z.read("manifest.json"))
            assert "Game.exe" in manifest["files"] and z.read("Game.exe")[:2]==b"MZ"
            assert hashlib.sha256(z.read("Game.exe")).hexdigest()==manifest["files"]["Game.exe"]["sha256"]
            assert "app/not-included.txt" not in z.namelist()
            z.extractall(extracted)  # archive generated locally by the tested bundler
        env=dict(os.environ)
        # The launcher's child must use its sibling runtime, even with no
        # installed Python on PATH. The test's Mesa is from existing pinned CI.
        env["PATH"]=str(Path(os.environ["SystemRoot"])/"System32")
        env["TRE_TEST_MESA"]=str(mesa)
        env["PYTHONUTF8"]="1"
        output=subprocess.run([str(extracted/"Game.exe"),*expected],cwd=root,
                              env=env,capture_output=True,text=True,encoding="utf-8",
                              errors="replace",timeout=90)
        assert output.returncode==19,(output.returncode,output.stdout,output.stderr)
        assert "WINDOWS_PACKAGE_GAME_OK" in output.stdout,(output.stdout,output.stderr)
        assert (extracted/"app/save.txt").read_text()=="saved"
        assert not (root/"sentinel.txt").exists()
        assert not (extracted/"app/sentinel.txt").exists()
        # Explicit launcher path must fail rather than find Python globally.
        (extracted/"runtime").rename(extracted/"runtime-away")
        try:
            failed=subprocess.run([str(extracted/"Game.exe")],cwd=root,env=env,
                                  capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=30)
            assert failed.returncode==2 and "missing runtime" in failed.stderr,failed
        finally:
            (extracted/"runtime-away").rename(extracted/"runtime")
    print("WINDOWS_PACKAGE_EXE_OK")


if __name__=="__main__":
    main()
