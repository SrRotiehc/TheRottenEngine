"""Use Mesa only inside this test process on a Windows runner without a GPU."""
import ctypes
import faulthandler
import os
from pathlib import Path
import runpy
import sys

mesa, test, *args = sys.argv[1:]
with os.add_dll_directory(mesa):
    driver = ctypes.WinDLL(str(Path(mesa) / "opengl32.dll"))
    sys.argv = [test] + (args or (["--events"] if test == "smoke.py" else []))
    # Report a blocked native frame or driver call with the Python site
    # while the runner can still collect logs and finish the other jobs.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        faulthandler.enable()
        faulthandler.dump_traceback_later(120, exit=True)
    try:
        print("TRE_WINDOWS_BEGIN", test, flush=True)
        runpy.run_path(test, run_name="__main__")
        print("TRE_WINDOWS_DONE", test, flush=True)
    finally:
        faulthandler.cancel_dump_traceback_later()
