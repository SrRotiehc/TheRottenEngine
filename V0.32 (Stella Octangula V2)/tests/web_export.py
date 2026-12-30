"""Host-only regression: metadata, project integrity, no execution, atomic path protection.
Dummy runtime/wheel are explicitly fake fixtures for the exporter's host validation;
actual production WASM / browser rendering is validated separately in web proof.
"""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"tools/web-export"))
import export_web as web

with tempfile.TemporaryDirectory() as tmp:
    directory=Path(tmp)
    rt=directory/"runtime";rt.mkdir()
    for n in web.RUNTIME_FILES:
        (rt/n).write_bytes(b"host test fixture, not a runtime")
    (rt/"package.json").write_text(json.dumps({"version":web.RUNTIME_VERSION}))
    (rt/"pyodide-lock.json").write_text(json.dumps({"info":{"python":"3.14.2","abi_version":"2026_0","platform":"emscripten_5_0_3"}}))
    wheel=directory/f"tre_web_experimental-0.0.1-cp314-cp314-{web.ABI}.whl"
    with zipfile.ZipFile(wheel,"w") as z:
        z.writestr("tre.cpython-314-wasm32-emscripten.so",b"\x00asm"+b"host-test-fixture")
    notices=directory/"notices";notices.mkdir()
    (notices/"LICENSE.txt").write_text("host test notice")
    src=directory/"game";src.mkdir()
    (src/"main.py").write_text("raise RuntimeError('NEVER EXECUTE AT EXPORT')\n")
    (src/"asset.txt").write_text("asset text")
    params=dict(runtime=rt,wheel=wheel,notices=notices)
    out=Path(web.export(src,directory/"out",entry="main.py",**params))
    _,api=web.project_source(web.ROOT/"src/Hana.py")
    assert api["projectInfo"](out/"project.tre")["entry"]=="main.py"
    assert (out/"index.html").exists() and (out/"game.js").exists()
    clone=Path(web.export(out/"project.tre",directory/"clone",**params))
    assert (clone/"project.tre").read_bytes()==(out/"project.tre").read_bytes()
    def fail(fn,kind):
        try:fn()
        except kind:return
        raise AssertionError("unsafe export accepted")
    fail(lambda:web.export(src,out,entry="main.py",**params),FileExistsError)
    fail(lambda:web.export(src,src/"recursive",entry="main.py",**params),ValueError)
    malicious=directory/"bad.tre"
    with zipfile.ZipFile(malicious,"w") as z:z.writestr("../escape.py","bad")
    fail(lambda:web.export(malicious,directory/"bad-export",**params),(ValueError,OSError))
    assert not (directory/"bad-export").exists()
    fail(lambda:web.export(out/"project.tre",directory/"entry-mismatch",entry="bad.py",**params),ValueError)
    # Deliberately invalid version is rejected before preparing files.
    (rt/"package.json").write_text(json.dumps({"version":"wrong"}))
    fail(lambda:web.export(src,directory/"bad-runtime",entry="main.py",**params),ValueError)
print("TRE_WEB_EXPORT_HOST_SAFETY_OK")
