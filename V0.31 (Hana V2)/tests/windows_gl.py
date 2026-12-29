"""Use Mesa only inside this test process on a Windows runner without a GPU."""
import ctypes
import os
from pathlib import Path
import runpy
import sys

mesa, test, *args = sys.argv[1:]
with os.add_dll_directory(mesa):
    driver = ctypes.WinDLL(str(Path(mesa) / "opengl32.dll"))
    sys.argv = [test] + (args or (["--events"] if test == "smoke.py" else []))
    runpy.run_path(test, run_name="__main__")
