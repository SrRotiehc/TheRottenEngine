"""Project archive v1 round trip, integrity/security and real engine loading."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import warnings
import wave
import zipfile
import zlib

MANIFEST = "TRE-PROJECT.json"


def png(path):
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+
                     chunk(b"IHDR",struct.pack(">2I5B",2,2,8,6,0,0,0))+
                     chunk(b"IDAT",zlib.compress((b"\x00"+b"\xff\x00\x00\xff"*2)*2))+
                     chunk(b"IEND",b""))


def rejected(fn,*args,kind=ValueError,**kwargs):
    try:
        fn(*args,**kwargs)
    except kind as exc:
        assert exc.tre_code == ("TRE-E002" if kind is ValueError else
                                "TRE-E003" if kind is RuntimeError else "TRE-E011"),exc
    else:
        raise AssertionError("unexpectedly accepted: "+repr(args))


def make_archive(path,items,manifest=None):
    # Standard library ZIP producer (not the TRE packer).
    if manifest is None:
        records = {(name.filename if isinstance(name,zipfile.ZipInfo) else name):
                   {"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
                   for name,data in items}
        manifest = {"format":"TRE-project","version":1,"entry":"main.py","files":records}
    if isinstance(manifest,dict):
        manifest=json.dumps(manifest)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",UserWarning)
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
            for name,data in items:
                archive.writestr(name,data)
            archive.writestr(MANIFEST,manifest)


def verify(e,call=lambda f,*a,**kw:f(*a,**kw)):
    with tempfile.TemporaryDirectory(prefix="tre-test-project-") as directory:
        root=Path(directory)
        source=root/"project"
        assets=source/"assets"
        assets.mkdir(parents=True)
        (source/"main.py").write_text("raise AssertionError('ENTRY MUST NOT RUN')\n",encoding="utf-8")
        (assets/"sub").mkdir()
        (assets/"sub"/"日本語.txt").write_text("こんにちは",encoding="utf-8")
        png(assets/"texture.png")
        (assets/"triangle.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n",encoding="utf-8")
        with wave.open(str(assets/"tone.wav"),"wb") as audio:
            audio.setparams((1,2,8000,0,"NONE","not compressed"))
            audio.writeframes(b"\x00\x00"*800)
        first=root/"demo.tre"
        second=root/"same.tre"
        packed=Path(call(e.packProject,source,first))
        assert packed.is_absolute() and packed.samefile(first)
        call(e.packProject,source,second)
        assert first.read_bytes()==second.read_bytes()
        info=call(e.projectInfo,first)
        assert info["version"]==1 and info["entry"]=="main.py"
        with zipfile.ZipFile(first) as archive:
            assert archive.testzip() is None
            assert json.loads(archive.read(MANIFEST))==info
            for name,record in info["files"].items():
                assert archive.read(name)==(source/name).read_bytes()
                assert record["sha256"]==hashlib.sha256(archive.read(name)).hexdigest()
        project=call(e.openProject,first)
        with project:
            extracted=Path(project.root)
            assert Path(project.entry).read_text(encoding="utf-8").startswith("raise")
            assert Path(call(project.asset,"assets/sub/日本語.txt")).read_text(encoding="utf-8")=="こんにちは"
            rejected(project.asset,"../main.py")
            rejected(project.asset,"missing.png",kind=FileNotFoundError)
            e.start(96,64)
            try:
                image=project.asset("assets/texture.png")
                model=e.loadModel(project.asset("assets/triangle.obj"),image,pos=(0,0,-2))
                hud=e.loadHud(image,pos=(0,0))
                sound=e.loadSound(project.asset("assets/tone.wav"))
                assert abs(sound.duration()-.1)<.01
                model.render()
                hud.render()
                e.flip()
                sound.unload()
                model.unload()
                hud.unload()
            finally:
                e.quit()
        assert not extracted.exists()
        call(project.close)
        rejected(project.asset,"main.py",kind=RuntimeError)
        rejected(e.packProject,source,first,kind=FileExistsError)
        call(e.packProject,source,first,overwrite=True)
        assert first.read_bytes()==second.read_bytes()
        rejected(e.packProject,source,source/"inside.tre")
        rejected(e.packProject,source,root/"wrong.zip")
        rejected(e.packProject,source,root/"missing.tre",entry="MAIN.py")
        linked=source/"linked"
        try:
            linked.symlink_to(assets/"texture.png")
        except (OSError,NotImplementedError):
            pass # Windows may deny symlink creation to unprivileged users.
        else:
            rejected(e.packProject,source,root/"link.tre")
            linked.unlink()
        (source/MANIFEST.lower()).write_text("collision")
        rejected(e.packProject,source,root/"collision.tre")
        (source/MANIFEST.lower()).unlink()
        # Standard ZIP interoperability and adversarial cases.
        fixture=[("main.py",b"raise RuntimeError('never run')")]
        foreign=root/"foreign.tre"
        make_archive(foreign,fixture)
        assert e.projectInfo(foreign)["entry"]=="main.py"
        malicious=root/"bad.tre"
        cases=[fixture+[("../escape",b"x")],fixture+[("/escape",b"x")],
               fixture+[("C:/escape",b"x")],fixture+[("a\\escape",b"x")],
               fixture+[("file:stream",b"x")],fixture+[("CON.txt",b"x")],
               fixture+[("a.",b"x")],fixture+[("A/file",b"x"),("a/other",b"y")],
               fixture+[("main.py",b"duplicate")],
               fixture+[("é.txt",b"x"),("e\u0301.txt",b"y")],
               fixture+[("x",b"x"),("x/y",b"y")]]
        symlink=zipfile.ZipInfo("link")
        symlink.create_system=3
        symlink.external_attr=0o120777<<16
        cases.append(fixture+[(symlink,b"/tmp")])
        for items in cases:
            make_archive(malicious,items)
            rejected(e.projectInfo,malicious)
            rejected(e.openProject,malicious)
        make_archive(malicious,fixture+[("bomb",b"\x00"*(17*1024*1024))])
        rejected(e.openProject,malicious)
        # Forge central-directory uncompressed size without allocating data.
        make_archive(malicious,fixture)
        data=bytearray(malicious.read_bytes())
        central=data.index(b"PK\x01\x02")
        struct.pack_into("<I",data,central+24,300*1024*1024)
        malicious.write_bytes(data)
        rejected(e.openProject,malicious)
        make_archive(malicious,fixture)
        data=bytearray(malicious.read_bytes())
        end=data.rindex(b"PK\x05\x06")
        struct.pack_into("<2H",data,end+8,1,1)
        malicious.write_bytes(data)
        rejected(e.openProject,malicious)
        # Manifest valid ZIP CRC but modified content/size/hash.
        manifest=e.projectInfo(foreign)
        manifest["files"]["main.py"]["sha256"]="0"*64
        make_archive(malicious,fixture,manifest)
        rejected(e.projectInfo,malicious)
        rejected(e.openProject,malicious)
        manifest=e.projectInfo(foreign)
        manifest["entry"]="missing.py"
        make_archive(malicious,fixture,manifest)
        rejected(e.openProject,malicious)
        make_archive(malicious,fixture,'{"format":"TRE-project","format":"other"}')
        rejected(e.openProject,malicious)
        malicious.write_bytes(b"not ZIP")
        rejected(e.openProject,malicious)
        assert not (root/"escape").exists()


if __name__=="__main__":
    os.environ["SDL_AUDIODRIVER"]="dummy"
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("PROJECT_ARCHIVE_OK")
