"""Finite media subprocess timeout/owned Windows shim tests, no device access."""
from pathlib import Path
import os
import sys
import tempfile
import time

def timeout(e,args,capture,seconds):
    start=time.monotonic()
    try:e._media_command(args,seconds,capture)
    except TimeoutError as exc:
        assert exc.tre_code=="TRE-E011",exc
    else:raise AssertionError("media command did not time out")
    assert time.monotonic()-start<seconds+5

def _exited(pid):
    import ctypes as c
    from ctypes import wintypes as w
    k=c.WinDLL("kernel32",use_last_error=True)
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
    k.OpenProcess.restype=w.HANDLE
    k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD]
    k.WaitForSingleObject.restype=w.DWORD
    k.CloseHandle.argtypes=[w.HANDLE]
    handle=k.OpenProcess(0x00100000,False,pid) # SYNCHRONIZE; read-only known PID
    if not handle:
        assert c.get_last_error()==87,c.get_last_error() # PID already gone
        return
    try:
        assert k.WaitForSingleObject(handle,1000)==0,"owned child survived the timeout"
    finally:
        k.CloseHandle(handle)

def _launcher(child,*args):
    # Synthetic package-manager shim exits after starting a descendant that
    # inherits stdout/stderr. No access to a real camera, microphone or network.
    code=("import subprocess,sys; "
          "subprocess.Popen([sys.executable,'-c',"+repr(child)+",*sys.argv[1:]], "
          "stdin=subprocess.DEVNULL,stdout=sys.stdout,stderr=sys.stderr)")
    return [sys.executable,"-c",code,*map(str,args)]

def verify(e):
    assert e._media_command([sys.executable,"-c","print('owned')"],5,True).strip()==b"owned"
    timeout(e,[sys.executable,"-c","import time; time.sleep(30)"],True,.2)
    if sys.platform=="win32":
        # The root can exit successfully before its child writes. Wait for the
        # job, not merely the root; preserve the complete captured output.
        delayed="import sys,time; time.sleep(.25); sys.stdout.write('complete'); sys.stdout.flush()"
        assert e._media_command(_launcher(delayed),5,True)==b"complete"
        with tempfile.TemporaryDirectory() as d:
            for capture in (True,False):
                pidfile=Path(d)/("capture.pid" if capture else "discard.pid")
                child=("import os,sys,time; from pathlib import Path; "
                       "Path(sys.argv[1]).write_text(str(os.getpid())); "
                       "sys.stdout.write('pending'); sys.stdout.flush(); time.sleep(30)")
                timeout(e,_launcher(child,pidfile),capture,2)
                assert pidfile.is_file(),"synthetic descendant never started"
                _exited(int(pidfile.read_text()))

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("MEDIA_PROCESS_OK")
