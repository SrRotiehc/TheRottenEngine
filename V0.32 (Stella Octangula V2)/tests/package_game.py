"""Linux packaging integration test: deterministic, isolated, real TRE import."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
TOOL=ROOT/"tools"/"package_game.py"
ENGINE=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/"Compilations"

def execute(args,cwd=None,check=True):
    env=dict(os.environ)
    env["TRE_PYTHON"]=sys.executable
    env["LIBGL_ALWAYS_SOFTWARE"]="1"
    env["SDL_AUDIODRIVER"]="dummy"
    return subprocess.run([str(a) for a in args],cwd=cwd,env=env,check=check,
                          capture_output=True,text=True,timeout=90)

def main():
    if not sys.platform.startswith("linux"):
        raise SystemExit("Linux .run integration requires Linux")
    version=f"{sys.version_info.major}.{sys.version_info.minor}"
    with tempfile.TemporaryDirectory(prefix="tre package test ") as temp:
        root=Path(temp)
        game=root/"game with spaces"
        game.mkdir()
        assets=game/"assets"
        assets.mkdir()
        (assets/"value.txt").write_text("42",encoding="utf-8")
        (game/"not-selected.txt").write_text("not included",encoding="utf-8")
        (game/"game.py").write_text(
            'import sys\nfrom pathlib import Path\nimport tre as be\n'
            'assert Path("assets/value.txt").read_text()=="42"\n'
            'assert not Path("not-selected.txt").exists()\n'
            'if sys.argv[1:]==["--fail"]: raise SystemExit(7)\n'
            'assert sys.argv[1:]==["two words","--flag"]\n'
            'be.start(64,64,"packaging test")\n'
            'assert be.running()\n'
            'be.flip()\nbe.stop()\nbe.quit()\n'
            'Path("save.txt").write_text("saved")\n'
            'print("PACKAGE_GAME_OK")\n',encoding="utf-8")
        base=[sys.executable,TOOL,"--entry",game/"game.py","--asset","assets",
              "--engine",ENGINE,"--platform","linux","--python-version",version]
        # Follow the actual script tree, including cyclic relative imports,
        # without importing the game during the build.
        actors=game/"actors"
        actors.mkdir()
        (actors/"__init__.py").write_text("")
        (actors/"player.py").write_text("from ..common import value\ndef start(g): g.shared['x']=value\n")
        (game/"common.py").write_text("from .actors import player\nvalue=8\n")
        (game/"unused.py").write_text("raise AssertionError()")
        (game/"main.py").write_text(
            "import tre\nfrom pathlib import Path\n"
            "tre.start(64,64)\ng=tre.loadScripts(Path(__file__).parent,'actors.player')\n"
            "tre.flip()\nassert g.shared['x']==8\ntre.quit()\nprint('SCRIPT_GAME_OK')\n")
        bundle = root/"scripts.run"
        script_args=[sys.executable,TOOL,"--entry",game/"main.py","--scripts",
                     "--engine",ENGINE,"--platform","linux","--output",bundle]
        execute(script_args,cwd=root)
        with zipfile.ZipFile(bundle) as z:
            assert {n for n in z.namelist() if n.startswith("app/") and n.endswith(".py")} == {
                "app/main.py","app/common.py","app/actors/__init__.py","app/actors/player.py"}
        assert "SCRIPT_GAME_OK" in execute([bundle],cwd=root).stdout
        bundle.unlink()
        (actors/"player.py").unlink()
        missing = execute(script_args,cwd=root,check=False)
        assert missing.returncode and "Missing script: actors.player" in missing.stderr
        # A nested script root, with a literal module list and relative
        # imports inside that root. Confirm the two scripts can exchange events.
        scripts = game/"src"/"scripts"
        scripts.mkdir(parents=True)
        (scripts/"config.py").write_text("points = 10\n")
        (scripts/"coin.py").write_text("from .config import points\ndef start(g): g.emit('coin', points)\n")
        (scripts/"hud.py").write_text("def on_event(g, name, data): g.shared[name] = data\n")
        (scripts/"unused.py").write_text("raise AssertionError()\n")
        (game/"main.py").write_text(
            "import tre\nfrom pathlib import Path\ntre.start(64,64)\n"
            "g=tre.loadScripts(Path(__file__).resolve().parent / 'src' / 'scripts', *('coin', 'hud.py'))\n"
            "tre.flip()\nassert g.shared['coin']==10\ntre.quit()\nprint('NESTED_GAME_OK')\n")
        execute(script_args,cwd=root)
        with zipfile.ZipFile(bundle) as z:
            assert {n for n in z.namelist() if n.startswith("app/") and n.endswith(".py")} == {
                "app/main.py","app/src/scripts/coin.py","app/src/scripts/config.py","app/src/scripts/hud.py"}
        assert "NESTED_GAME_OK" in execute([bundle],cwd=root).stdout
        bundle.unlink()
        for path in ("'..'", "'/absolute'", "variable"):
            (game/"main.py").write_text(f"tre.loadScripts(Path(__file__).parent / {path}, 'coin')\n")
            invalid = execute(script_args,cwd=root,check=False)
            assert invalid.returncode and not bundle.exists()
        check=game/"check.py"
        check.write_text("import tre\ntre.loadAsync('texture','absent.png').result()\n")
        strict=[sys.executable,TOOL,"--entry",check,"--engine",ENGINE,"--platform","linux",
                "--python-version",version,"--strict","--output",root/"strict.run"]
        failed=execute(strict,cwd=root,check=False)
        assert failed.returncode and "absent.png" in failed.stderr and not (root/"strict.run").exists(),failed
        one=root/"one.run"; two=root/"two.run"
        execute([*base,"--output",one],cwd=root)
        execute([*base,"--output",two],cwd=root)
        assert hashlib.sha256(one.read_bytes()).digest()==hashlib.sha256(two.read_bytes()).digest()
        assert os.access(one,os.X_OK)
        with zipfile.ZipFile(one) as z:
            manifest=json.loads(z.read("manifest.json"))
            names=manifest["files"]
            assert set(z.namelist())==set(names)|{"manifest.json"}
            assert "app/game.py" in names and "app/assets/value.txt" in names
            assert "app/not-selected.txt" not in names
            assert "licenses/LICENSE.txt" in names
            for name,info in names.items():
                data=z.read(name)
                assert len(data)==info["size"]
                assert hashlib.sha256(data).hexdigest()==info["sha256"]
        # Launch with CWD elsewhere and distinctly separated arguments.
        run=execute([one,"two words","--flag"],cwd=root)
        assert "PACKAGE_GAME_OK" in run.stdout,(run.stdout,run.stderr)
        assert not (root/"save.txt").exists(), "temporary package wrote into caller cwd"
        assert execute([one,"--fail"],check=False).returncode==7
        # Persistent extract mode uses its own directory, never overwrites it.
        extracted=root/"extracted with spaces"
        execute([one,"--extract",extracted],cwd=root)
        run=execute([extracted/"run.sh","two words","--flag"],cwd=root)
        assert "PACKAGE_GAME_OK" in run.stdout,(run.stdout,run.stderr)
        assert (extracted/"app/save.txt").read_text()=="saved"
        assert execute([one,"--extract",extracted],check=False).returncode!=0
        # Selected path scope, output non-overwrite, symlink rejection.
        assert execute([*base,"--output",one],check=False).returncode!=0
        assert execute([*base,"--asset",".","--output",root/"bad.run"],check=False).returncode!=0
        (root/"outside.txt").write_text("private")
        assert execute([*base,"--asset",str(root/"outside.txt"),"--output",root/"bad.run"],check=False).returncode!=0
        (assets/"link").symlink_to(root/"outside.txt")
        assert execute([*base,"--output",root/"bad.run"],check=False).returncode!=0
        assert not (root/"bad.run").exists()
        (assets/"link").unlink()
        (assets/"VALUE.TXT").write_text("collision")
        assert execute([*base,"--output",root/"bad.run"],check=False).returncode!=0
        (assets/"VALUE.TXT").unlink()
        invalid_engine=root/"invalid-engine"; invalid_engine.mkdir()
        native="tre.cpython-311-x86_64-linux-gnu.so" if version=="3.11" else "tre.abi3.so"
        shutil.copyfile(ENGINE/native,invalid_engine/native)
        (invalid_engine/"SHA256SUMS").write_text("0"*64+"  "+native+"\n")
        assert execute([*base,"--engine",invalid_engine,"--output",root/"bad.run"],check=False).returncode!=0
        assert not (root/"bad.run").exists()
        # Wrong interpreter rejects before executing game.
        env=dict(os.environ,TRE_PYTHON=sys.executable)
        wrong="3.11" if version!="3.11" else "3.12"
        # Metadata mismatch tested via tampered manifest in a separate extraction.
        mf=extracted/"manifest.json"; info=json.loads(mf.read_text());info["python"]=wrong
        mf.write_text(json.dumps(info))
        assert execute([extracted/"run.sh","two words","--flag"],check=False).returncode!=0
        # Windows mode cannot generate a fake EXE or silently bundle installed Python.
        windows=[sys.executable,TOOL,"--entry",game/"game.py","--engine",ENGINE,
                 "--platform","windows","--python-version",version,"--output",root/"bad.zip"]
        assert execute(windows,check=False).returncode!=0
        assert not (root/"bad.zip").exists()
    print("PACKAGE_RUN_OK")

if __name__=="__main__":main()
