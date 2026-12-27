"""Non-executing diagnostics and portable archive checks."""
import struct
import zipfile
from pathlib import Path
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import tre_doctor, package_game, linux_portable
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    src=root/"main.py"
    src.write_text("""raise AssertionError("Do not import game code")
import winreg, dependency_xyz
from pathlib import Path
Path("texturas/Chão.txt").read_text()
loadTexture("D:/games/image.png")
loadSound("missing.wav")
loadVideo("movie.mp4")
saveGame("state.json")
""",encoding="utf-8")
    messages=tre_doctor.scan({"main.py":src,"TEXTURAS/Chão.txt":src},"android")
    for expected in ("absolute path","exact asset spelling","missing asset","platform-specific","Android alternative","dependency_xyz","writable"):
        assert any(expected in m for m in messages),messages
    # Exercise app-local CRT staging with inert headers. No DLL gets loaded.
    for arch,machine in (("x64",0x8664),("arm64",0xaa64)):
        def pe(value=machine):
            data=bytearray(128)
            data[:2]=b"MZ"
            struct.pack_into("<I",data,60,64)
            struct.pack_into("<4sH",data,64,b"PE\0\0",value)
            return data
        engine=root/arch
        runtime=engine/"runtime"
        crt=engine/"crt"
        runtime.mkdir(parents=True)
        crt.mkdir()
        for name in ("tre.pyd","SDL2.dll"):
            (engine/name).write_bytes(pe())
            assert tre_doctor.windows_machine(engine/name)==machine
        for name in ("LICENSE.txt","SDL2-LICENSE.txt","THIRD_PARTY_NOTICES.txt"):
            (engine/name).write_text("TEST")
        for name in ("python.exe","python3.dll","python312.dll"):
            (runtime/name).write_bytes(pe())
        (runtime/"LICENSE.txt").write_text("TEST")
        with zipfile.ZipFile(runtime/"python312.zip","w") as z:z.writestr("test.txt","TEST")
        required=tre_doctor.vc_dlls(arch)
        assert ("vcruntime140_1.dll" in required)==(arch=="x64")
        for name in required:(crt/name).write_bytes(pe())
        output=root/(arch+".zip")
        cmd=[sys.executable,"-ISB",str(ROOT/"tools/package_game.py"),"--entry",str(src),
             "--platform","windows","--arch",arch,"--python-version","3.12","--runtime",str(runtime),
             "--engine",str(engine),"--output",str(output),"--vc-runtime",str(crt),
             "--vc-notice",str(engine/"LICENSE.txt"),"--compatibility","auto"]
        result=subprocess.run(cmd,capture_output=True)
        assert result.returncode==0,result.stderr
        with zipfile.ZipFile(output) as z:
            for name in required:assert z.read("runtime/"+name)==pe()
            assert z.read("licenses/VC-runtime.txt")==b"TEST"
        output.unlink()
        (crt/required[0]).write_bytes(pe(0x014c))
        result=subprocess.run(cmd,capture_output=True)
        assert result.returncode and b"Not a matching" in result.stderr and not output.exists(),result
    if sys.platform.startswith("linux"):
        archive=root/"bundle.zip"
        staged=root/"teste 雪.run"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("run.sh","#!/bin/sh\nprintf '%s' \"$1\"\n")
        linux_portable.pack(archive,staged)
        second=root/"second.run"
        linux_portable.pack(archive,second)
        assert staged.read_bytes()==second.read_bytes()
        assert subprocess.check_output([str(staged),"two words"])==b"two words"
        with staged.open("ab") as out:out.write(b"x")
        assert subprocess.run([str(staged)],capture_output=True).returncode!=0
print("PORTABILITY_TOOLS_OK")
