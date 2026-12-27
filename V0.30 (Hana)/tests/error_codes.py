"""Stable TRE error codes without changing exception classes or messages."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "Compilations"))
import tre


def expect(kind, code, text, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except kind as error:
        assert type(error) is kind
        assert text in str(error), str(error)
        assert error.tre_code == code, (code, error)
        assert code in error.__notes__
        assert code not in str(error), "The legacy message must stay unchanged"
        return error
    raise AssertionError(f"{fn} did not fail")


# Native argument overload and explicitly validated arguments/state.
expect(TypeError, "TRE-E001", "TRE", tre.start, "no", 480)
expect(RuntimeError, "TRE-E003", "start", tre.loadModel, "cube")
expect(ValueError, "TRE-E002", "setFPS", tre.setFPS, float("nan"))
expect(TypeError, "TRE-E001", "setScene", tre.setScene, 4)
expect(ValueError, "TRE-E002", "timer", tre.timer, -1, lambda: None)

tre.start(128, 96)
try:
    obj = tre.loadModel("cube")
    expect(RuntimeError, "TRE-E003", "addPhysics", obj.velocity)
    expect(TypeError, "TRE-E001", "three", obj.pos, (2,))
    expect(ValueError, "TRE-E002", "collider", obj.addPhysics, collider="bad")
    expect(RuntimeError, "TRE-E003", "missing-test-file.glb", tre.loadModel,
           "missing-test-file.glb")
    # Calls with no errors still work after diagnostics.
    obj.pos(1, 2, 3)
    assert obj.pos() == (1, 2, 3)
    obj.render()
    tre.flip()
finally:
    tre.quit()

# Exceptions not originating from TRE must remain ordinary Python errors.
original = ValueError("game error")
def game_callback():
    raise original
tre.start(128, 96)
try:
    try:
        tre.setScene(game_callback)
    except ValueError as error:
        assert error is original
        assert not hasattr(error, "tre_code")
    else:
        raise AssertionError("callback did not run")
finally:
    tre.quit()
print("ERROR_CODES_OK", sys.version.split()[0])
