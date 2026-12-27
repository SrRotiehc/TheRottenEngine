"""Non-executing diagnostics and portable archive checks."""
import os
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
    if sys.platform.startswith("linux"):
        import zipfile
        archive=root/"bundle.zip"
        staged=root/"teste 雪.run"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("run.sh","#!/bin/sh\nprintf '%s' \"$1\"\n")
        linux_portable.pack(archive,staged)
        assert subprocess.check_output([str(staged),"two words"])==b"two words"
        with staged.open("ab") as out:out.write(b"x")
        assert subprocess.run([str(staged)],capture_output=True).returncode!=0
print("PORTABILITY_TOOLS_OK")
