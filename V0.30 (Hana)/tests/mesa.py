"""Run in a fresh process under Linux Mesa or the CI's preloaded Windows Mesa."""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Compilations"))
import tre

keys = ("LIBGL_ALWAYS_SOFTWARE", "GALLIUM_DRIVER", "__GLX_VENDOR_LIBRARY_NAME",
        "__NV_PRIME_RENDER_OFFLOAD", "__NV_PRIME_RENDER_OFFLOAD_PROVIDER",
        "__VK_LAYER_NV_optimus", "DRI_PRIME", "MESA_LOADER_DRIVER_OVERRIDE",
        "LIBGL_ALWAYS_INDIRECT", "__EGL_VENDOR_LIBRARY_FILENAMES",
        "__EGL_VENDOR_LIBRARY_DIRS")
before = {key: os.environ.get(key) for key in keys}
normal = list(tre.setGPU())
selection = {}
if len(sys.argv)>1:
    assert sys.platform=="win32"
    selection["path"]=str(Path(sys.argv[1]).resolve(strict=True))
    try:
        tre.setGPU("mesa",path="opengl32.dll")
    except ValueError:
        pass
    else:
        raise AssertionError("relative path was accepted")
selected = tre.setGPU("mesa", **selection)
assert list(selected) == normal
assert "Mesa" in str(selected)
if sys.platform.startswith("linux"):
    assert os.environ["LIBGL_ALWAYS_SOFTWARE"] == "1"
    assert os.environ["GALLIUM_DRIVER"] == "llvmpipe"
    assert os.environ["__GLX_VENDOR_LIBRARY_NAME"] == "mesa"
    assert "__NV_PRIME_RENDER_OFFLOAD" not in os.environ
tre.setGPU()
assert {key: os.environ.get(key) for key in keys} == before
tre.setGPU("mesa", **selection)
tre.start(96, 64)
try:
    renderer = tre.gpuName()
    assert "Mesa" in tre._versions()["opengl"], tre._versions()
    if sys.platform.startswith("linux"):
        assert "llvmpipe" in renderer or "softpipe" in renderer, renderer
    tre.loadModel("cube", pos=(0, 0, -2)).render()
    tre.flip()
    try:
        tre.setGPU("mesa")
    except RuntimeError:
        pass
    else:
        raise AssertionError("Cannot change GL renderer with an active context")
finally:
    tre.quit()
tre.setGPU()
assert {key: os.environ.get(key) for key in keys} == before
# Reopening with the same mode checks context and explicit library lifetime.
tre.setGPU("mesa", **selection)
tre.start(96,64)
try:
    assert "Mesa" in tre._versions()["opengl"]
    tre.flip()
finally:
    tre.quit()
tre.setGPU()
# The process retains the explicit ICD for safe driver teardown. Do not
# silently switch to the native driver using an ambiguous bare DLL name.
if selection:
    try:
        tre.start(96,64)
    except RuntimeError as exc:
        assert "restart Python" in str(exc), exc
    else:
        tre.quit()
        raise AssertionError("native startup unexpectedly accepted after explicit Mesa")
print("MESA_OK", renderer)
