"""Run on Mesa or native hardware (Linux/Windows); no GPU feature is assumed."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Compilations"))
import tre as e

if "--old-context" in sys.argv:
    assert e.gpuCapabilities() is None
    try:
        e.start(96, 64)
    except RuntimeError as exc:
        assert "OpenGL 3.3" in str(exc), exc
        assert e.gpuCapabilities() is None
        assert exc.tre_code == "TRE-E003"
    else:
        e.quit()
        raise AssertionError("Legacy context unexpectedly accepted")
    print("GL_LEGACY_REJECT_OK")
    sys.exit(0)

assert e.gpuCapabilities() is None
for _ in range(2):
    e.start(96, 64)
    try:
        info = e.gpuCapabilities()
        assert info["version"] >= (3, 3)
        assert info["profile"] == "core"
        assert info["renderer"] == e.gpuName()
        actual = e._versions()
        assert (info["version_string"], info["vendor"], info["glsl"]) == (
            actual["opengl"], actual["vendor"], actual["glsl"])
        limits = info["limits"]
        assert limits["max_vertex_attributes"] >= 16
        assert limits["max_texture_size"] >= 1024
        assert limits["max_fragment_texture_units"] >= 5
        assert limits["max_combined_texture_units"] >= 6
        assert limits["max_texture_buffer_texels"] > 0
        assert all(n > 0 for n in limits["max_viewport"])
        assert info["gpu_timer_bits"] >= 0
        assert info["occlusion_query_bits"] >= 0
        assert all(isinstance(info["compression"][key], bool) for key in (
            "bc1_bc2_bc3", "bc4_bc5", "bc6h_bc7", "etc2_eac", "astc_ldr"))
        assert info["compression"]["bc4_bc5"]
        assert all(isinstance(n, int) for n in info["compression"]["enumerated_gl_formats"])
        # Returned data is independent of the cached engine state.
        info["limits"]["max_texture_size"] = 0
        assert e.gpuCapabilities()["limits"]["max_texture_size"] > 0
        model = e.loadModel("cube", pos=(0, 0, -2))
        model.occlusionCulling(True)
        for _frame in range(8):
            model.render()
            e.flip()
    finally:
        e.quit()
    assert e.gpuCapabilities() is None

# Mesa supports forcing an intentionally insufficient native GL version.
# Run in a fresh process so its override cannot affect the real-context tests.
if sys.platform.startswith("linux") and "Mesa" in info["version_string"]:
    env = os.environ.copy()
    env["MESA_GL_VERSION_OVERRIDE"] = "3.0"
    subprocess.run([sys.executable, "-ISBu", __file__, "--old-context"],
                   env=env, check=True, timeout=30)
print("GL_CAPABILITIES_OK")
