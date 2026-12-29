"""Persistent verified extraction and bounded project inspector tests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from project_tool import preview_file, png_thumbnail, jpeg_metadata


def png(width,height,raw,depth=8,color=6):
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,depth,color,0,0,0))+
            chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b""))


def rejected(fn,*args,kind=ValueError):
    try:
        fn(*args)
    except kind as error:
        assert error.tre_code==("TRE-E002" if kind is ValueError else "TRE-E011"),error
    else:
        raise AssertionError("Unexpectedly accepted: "+repr(args))


def verify_gui(engine,archive):
    try:
        import tkinter as tk
    except ImportError:
        print("PROJECT_GUI_SKIPPED: tkinter unavailable")
        return
    try:
        probe=tk.Tk()
        probe.destroy()
    except tk.TclError as error:
        print("PROJECT_GUI_SKIPPED: no usable Tk display:",error)
        return
    from unittest.mock import patch
    from project_tool import build_gui
    root=None
    controls=None
    def no_modal(*args,**kwargs):
        raise AssertionError("Unexpected GUI error: "+repr(args))
    with patch("tkinter.messagebox.showerror",side_effect=no_modal):
        try:
            root,controls=build_gui(engine,archive)
            root.update()
            state=controls["state"]
            assert state["manifest"]["entry"]=="main.py"
            assert set(state["items"].values())=={"main.py","assets/日本語.txt","assets/image.png"}
            tree=controls["tree"]
            def select(name):
                item=next(key for key,value in state["items"].items() if value==name)
                tree.selection_set(item)
                root.update()
                controls["preview"].invoke()
                root.update()
            select("assets/日本語.txt")
            assert "hello" in controls["details"].get("1.0","end")
            assert state["photo"] is None
            select("assets/image.png")
            assert "PNG" in controls["details"].get("1.0","end")
            assert state["photo"] is not None
            assert (state["photo"].width(),state["photo"].height())==(2,1)
            extracted=Path(state["project"].root)
            assert extracted.exists()
            controls["close"]()
            root=None
            assert not extracted.exists()
        finally:
            if root is not None:
                controls["close"]()
    print("PROJECT_GUI_OK")


def verify(e,call=lambda f,*a,**kw:f(*a,**kw),cli_engine=None):
    with tempfile.TemporaryDirectory(prefix="tre-extract-test-") as folder:
        root=Path(folder).resolve()
        source=root/"source"
        assets=source/"assets"
        assets.mkdir(parents=True)
        sentinel=root/"must-not-run.txt"
        (source/"main.py").write_text("from pathlib import Path\nPath("+repr(str(sentinel))+").write_text('executed')\n",encoding="utf-8")
        text=assets/"日本語.txt"
        text.write_text("hello\n\x1b[31mnot control\u202e\n",encoding="utf-8")
        picture=png(2,1,b"\0\xff\0\0\xff\0\xff\0\x00")
        (assets/"image.png").write_bytes(picture)
        archive=root/"project.tre"
        e.packProject(source,archive)
        original=archive.read_bytes()
        destination=root/"new folder 雪"
        result=Path(call(e.extractProject,archive,destination))
        assert result.samefile(destination)
        assert not sentinel.exists()
        assert archive.read_bytes()==original
        assert {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()} == {
            "main.py","assets/日本語.txt","assets/image.png"}
        for name in e.projectInfo(archive)["files"]:
            assert (destination/name).read_bytes()==(source/name).read_bytes()
        rejected(e.extractProject,archive,destination,kind=FileExistsError)
        empty=root/"empty"
        empty.mkdir()
        rejected(e.extractProject,archive,empty,kind=FileExistsError)
        assert not list(empty.iterdir())
        existing=root/"file"
        existing.write_text("preserve")
        rejected(e.extractProject,archive,existing,kind=FileExistsError)
        assert existing.read_text()=="preserve"
        rejected(e.extractProject,archive,root/"missing-parent/new",kind=OSError)
        link=root/"link"
        try:
            link.symlink_to(empty,target_is_directory=True)
        except (OSError,NotImplementedError):
            pass
        else:
            rejected(e.extractProject,archive,link,kind=FileExistsError)
            assert link.is_symlink()
        # A bad payload passes structural ZIP parsing, then fails digest/size
        # verification. Never publish a partly populated destination.
        corrupt=root/"corrupt.tre"
        with zipfile.ZipFile(archive) as z,zipfile.ZipFile(corrupt,"w") as out:
            for name in z.namelist():
                data=z.read(name)
                out.writestr(name,b"x"*len(data) if name=="main.py" else data)
        failed=root/"failed"
        rejected(e.extractProject,corrupt,failed)
        assert not failed.exists() and not sentinel.exists()
        assert not list(root.glob(".tre-extract-*"))
        traversal=root/"traversal.tre"
        with zipfile.ZipFile(archive) as z,zipfile.ZipFile(traversal,"w") as out:
            for name in z.namelist():
                out.writestr(name,z.read(name))
            out.writestr("../escape.txt",b"bad")
        rejected(e.extractProject,traversal,failed)
        assert not failed.exists() and not (root/"escape.txt").exists()
        # Two writers cannot replace each other, including an empty existing
        # directory. Directly exercise the commit primitive as well.
        racer=root/"race"
        def contender(_):
            try:
                return e.extractProject(archive,racer)
            except FileExistsError:
                return None
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(contender,range(2)))
        assert sum(value is not None for value in results)==1
        assert (racer/"main.py").read_bytes()==(source/"main.py").read_bytes()
        staging=root/"staged"
        staging.mkdir()
        (staging/"keep.txt").write_text("not replaced")
        try:
            e._publish_project_directory(staging,empty)
        except OSError:
            pass
        else:
            raise AssertionError("Atomic publisher replaced an existing directory")
        assert (staging/"keep.txt").exists() and not list(empty.iterdir())
        assert not list(root.glob(".tre-extract-*"))
        # Bounded text preview escapes controls, PNG is decoded only into a
        # generated RGB PPM, JPEG header inspection is not image decoding.
        description,thumb=preview_file(text)
        assert "\x1b" not in description and "\u202e" not in description
        assert "\\u001b" in description and "\\u202e" in description and thumb is None
        description,thumb=preview_file(destination/"assets/image.png",image=True)
        assert "2 × 1" in description
        assert thumb==b"P6\n2 1\n255\n\xff\0\0\x80\x80\x80"
        assert png_thumbnail(png(1,1,b"\0"+b"x"*(1024*1024))) is None
        assert png_thumbnail(png(10000,10000,b"\0\0\0\0\0")) is None
        assert png_thumbnail(picture[:-1]) is None
        jpeg=b"\xff\xd8\xff\xc0\x00\x08\x08\x00\x02\x00\x03\x01"
        assert jpeg_metadata(jpeg)==(3,2,8)
        assert jpeg_metadata(jpeg[:-1]) is None
        if cli_engine is not None:
            command=[sys.executable,"-I",str(ROOT/"tools/project_tool.py"),"--engine",str(cli_engine)]
            def cli(*args,check=True):
                return subprocess.run([*command,*map(str,args)],cwd=root,capture_output=True,
                                      text=True,encoding="utf-8",errors="replace",check=check,timeout=90)
            info=cli("inspect",archive,"--json")
            assert json.loads(info.stdout)["entry"]=="main.py"
            tree=cli("inspect",archive)
            assert "sha256:" in tree.stdout and "[entry]" in tree.stdout
            assert "PNG" in cli("preview",archive,"assets/image.png").stdout
            output=root/"cli-output"
            cli("extract",archive,output)
            assert (output/"main.py").read_bytes()==(source/"main.py").read_bytes()
            assert cli("extract",archive,output,check=False).returncode==2
            assert cli("extract",corrupt,failed,check=False).returncode==2
            assert not failed.exists()
            verify_gui(e,archive)
        assert not sentinel.exists()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations")
    args=parser.parse_args()
    from run_project import load_engine
    engine=load_engine(args.engine)
    verify(engine,cli_engine=args.engine.resolve(strict=True))
    print("PROJECT_EXTRACT_OK",sys.platform)
