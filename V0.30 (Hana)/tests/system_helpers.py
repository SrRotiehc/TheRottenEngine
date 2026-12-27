"""App-scoped storage tests on real Linux/Windows filesystems; no user data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]


def expect(kind, fn, *args, **kwargs):
    try:
        fn(*args,**kwargs)
    except kind as error:
        assert getattr(error,"tre_code",None) in ("TRE-E002","TRE-E003","TRE-E011"),error
    else:
        raise AssertionError((fn,args,kwargs))


def verify(e,call=lambda f,*a,**kw:f(*a,**kw)):
    with tempfile.TemporaryDirectory(prefix="tre-storage-test-") as folder:
        root=Path(folder).resolve()
        env={"LOCALAPPDATA":str(root/"local")} if sys.platform=="win32" else {
            "XDG_DATA_HOME":str(root/"data"),"XDG_CACHE_HOME":str(root/"cache"),
            "XDG_CONFIG_HOME":str(root/"config"),"XDG_STATE_HOME":str(root/"state")}
        previous={key:os.environ.get(key) for key in env}
        os.environ.update(env)
        try:
            app="studio.game"
            initial=Path(call(e.appDirectory,app))
            assert not initial.exists() and not any(p.exists() for p in map(Path,env.values()))
            expect(FileNotFoundError,e.openAppStorage,app)
            paths={kind:Path(call(e.appDirectory,app,kind,True)) for kind in ("data","cache","config","log","temp")}
            assert len(set(paths.values()))==5 and all(path.is_relative_to(root) for path in paths.values())
            # Cross two copy block boundaries and keep exact bytes and count.
            large=e.openAppStorage("studio.streaming",create=True)
            payload=bytes(range(256))*2305 + b"end"
            large.write("source.bin",payload)
            assert large.copy("source.bin","copy.bin")==len(payload)
            assert large.read("copy.bin")==payload
            storage=call(e.openAppStorage,app,create=True,maxBytes=32,maxEntries=20)
            actual=Path(storage.root)
            assert actual.samefile(paths["data"])
            call(storage.mkdir,"nested")
            call(storage.mkdir,"nested/deep",parents=True)
            assert call(storage.write,"nested/save.txt","hello ã") == len("hello ã".encode("utf-8"))
            assert call(storage.read,"nested/save.txt",text=True)=="hello ã"
            expect(FileExistsError,storage.write,"nested/save.txt","replace")
            assert call(storage.write,"nested/save.txt",b"new",overwrite=True)==3
            assert call(storage.read,"nested/save.txt")==b"new"
            call(storage.copy,"nested/save.txt","nested/deep/copy.bin")
            assert call(storage.read,"nested/deep/copy.bin")==b"new"
            expect(FileExistsError,storage.copy,"nested/save.txt","nested/deep/copy.bin")
            call(storage.move,"nested/deep/copy.bin","moved.bin")
            assert not (actual/"nested/deep/copy.bin").exists()
            assert call(storage.read,"moved.bin")==b"new"
            call(storage.write,"moved.bin",b"x",overwrite=True)
            call(storage.copy,"nested/save.txt","moved.bin",overwrite=True)
            assert storage.read("moved.bin")==b"new"
            call(storage.move,"moved.bin","nested/save.txt",overwrite=True)
            assert not (actual/"moved.bin").exists() and storage.read("nested/save.txt")==b"new"
            rows=call(storage.list,recursive=True)
            assert rows==[("nested","directory",None),("nested/deep","directory",None),("nested/save.txt","file",3)]
            assert call(storage.list,"nested")==[("nested/deep","directory",None),("nested/save.txt","file",3)]
            space=call(storage.space)
            assert space["total"]>=space["free"]>=0 and space["maxBytes"]==32 and space["maxEntries"]==20
            sentinel=root/"outside.txt"
            sentinel.write_bytes(b"unchanged")
            for invalid in ("","../outside.txt","/outside","C:/outside","a\\outside","a:stream","CON","a//b","a/../b",".tre-storage-fake","/".join(["a"]*17)):
                expect(ValueError,storage.write,invalid,b"x")
            for invalid in ("../outside","A","CON","evil..app","a/b","a.",".","C:\\bad"):
                expect(ValueError,e.appDirectory,invalid)
            expect(ValueError,storage.write,"large",b"x"*33)
            expect(ValueError,storage.write,"large","x"*33)
            (actual/"external-large").write_bytes(b"x"*33)
            expect(ValueError,storage.read,"external-large")
            expect(ValueError,storage.copy,"external-large","clone")
            expect(ValueError,storage.move,"external-large","moved-large")
            (actual/"external-large").unlink()
            strict=call(e.openAppStorage,app,maxEntries=1)
            expect(ValueError,strict.list,recursive=True)
            # Hard links to outside are never read, overwritten or moved.
            hard=actual/"hard"
            os.link(sentinel,hard)
            expect(ValueError,storage.read,"hard")
            expect(ValueError,storage.write,"hard",b"x",overwrite=True)
            expect(ValueError,storage.move,"hard","other")
            expect(ValueError,storage.list,recursive=True)
            hard.unlink()
            # Linux symbolic links and Windows directory junctions are
            # checked without following or modifying their targets.
            outside=root/"outside"
            outside.mkdir()
            (outside/"secret.txt").write_bytes(b"private")
            linked=actual/"linked"
            if sys.platform=="win32":
                # Junction creation is possible without symlink privilege.
                # Only this synthetic temp fixture uses an OS command.
                result=subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(linked),str(outside)],
                                      capture_output=True,text=True)
                assert result.returncode==0,(result.stdout,result.stderr)
            else:
                linked.symlink_to(outside,target_is_directory=True)
            expect(ValueError,storage.read,"linked/secret.txt")
            expect(ValueError,storage.write,"linked/new",b"x")
            expect(ValueError,storage.mkdir,"linked/new",parents=True)
            expect(ValueError,storage.list,recursive=True)
            assert not (outside/"new").exists()
            if sys.platform=="win32":
                os.rmdir(linked)
            else:
                linked.unlink()
            linkfile=actual/"linkfile"
            try:
                linkfile.symlink_to(sentinel)
            except (OSError,NotImplementedError):
                print("APP_STORAGE_FILE_SYMLINK_SKIPPED: OS privilege unavailable")
            else:
                expect(ValueError,storage.read,"linkfile")
                expect(ValueError,storage.write,"linkfile",b"x",overwrite=True)
                linkfile.unlink()
            # No-clobber races: exactly one publisher succeeds, the other
            # values / sources remain unchanged.
            def writer(i):
                try:
                    storage.write("race",bytes([i]))
                    return i
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=4) as pool:
                winners=list(pool.map(writer,range(4)))
            winners=[i for i in winners if i is not None]
            assert len(winners)==1 and storage.read("race")==bytes(winners)
            storage.write("a",b"a")
            storage.write("b",b"b")
            def mover(name):
                try:
                    storage.move(name,"race-move")
                    return name
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=2) as pool:
                movers=list(pool.map(mover,("a","b")))
            winner=next(name for name in movers if name)
            assert sum(name is not None for name in movers)==1
            assert storage.read("race-move")==winner.encode()
            loser="a" if winner=="b" else "b"
            assert storage.read(loser)==loser.encode()
            assert not list(actual.rglob(".tre-storage-*"))
            # Replaced root must invalidate an existing handle.
            moved=actual.with_name("data-old")
            actual.rename(moved)
            actual.mkdir()
            expect(ValueError,storage.read,"race")
            actual.rmdir()
            moved.rename(actual)
            assert storage.read("race")==bytes(winners)
            assert sentinel.read_bytes()==b"unchanged"
            info=call(e.systemInfo)
            assert set(info)=={"platform","architecture","python","bits","logicalCPU","availableCPU","ramTotal","ramAvailable","displayCount","graphics"}
            assert info["bits"] in (32,64)
            for key in ("logicalCPU","availableCPU","ramTotal","ramAvailable"):
                assert info[key] is None or info[key]>0
            if info["ramTotal"] is not None and info["ramAvailable"] is not None:
                assert info["ramAvailable"]<=info["ramTotal"]
            if not e.running():
                assert info["graphics"] is None and info["displayCount"] is None
        finally:
            for key,value in previous.items():
                if value is None:
                    os.environ.pop(key,None)
                else:
                    os.environ[key]=value
    print("APP_STORAGE_OK",sys.platform)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations")
    parser.add_argument("--source",action="store_true",help="Candidate-only: execute the exact new embedded source section in the trusted base native module")
    args=parser.parse_args()
    sys.path.insert(0,str(args.engine.resolve(strict=True)))
    import tre
    if args.source:
        code=(ROOT/"src/Hana.py").read_text(encoding="utf-8")
        marker="# Application-scoped storage and resource diagnostics"
        exec(code[code.index(marker):],tre.__dict__)
    verify(tre)
    scopes=[tre]+[v for k,v in vars(tre).items() if not k.startswith('_') and isinstance(v,type)]
    public={f.__qualname__ for cls in scopes for k,f in vars(cls).items() if not k.startswith('_') and callable(f) and not isinstance(f,type)}
    print('SYSTEM_PUBLIC_APIS',len(public))
    if args.source:
        assert len(public)==489,len(public)
        import re
        tables,index=(ROOT.parent/'API.md').read_text(encoding='utf-8').split('## Alphabetical index')
        tables=tables.split('## Compatibility helpers')[0]
        extra,links=(ROOT/'API.md').read_text(encoding='utf-8').split('## Alphabetical index')
        rows=re.findall(r'<a name="([^"]+)"></a>',tables+extra)
        refs=re.findall(r'\]\(#([a-z0-9]+-[a-z0-9]+)\)',index+links)
        anchors={(('tre.'+name if '.' not in name else name).lower().replace('texturesource.','source.').replace('.','-')) for name in public}
        assert len(rows)==len(refs)==len(public),(len(rows),len(refs),len(public))
        assert set(rows)==set(refs)==anchors,(anchors-set(rows),set(rows)-anchors)
        print('SYSTEM_PACKAGED_API_DOCS_OK',len(public))
