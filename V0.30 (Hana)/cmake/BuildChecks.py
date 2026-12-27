"""Build-time validation shared by the Linux and Windows V0.30 builders."""
import hashlib
import os
from pathlib import Path
import struct
import sys
import sysconfig
import tempfile


def fail(message):
    raise SystemExit("[TRE] " + message)


def check_python(target):
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    if (sys.implementation.name != "cpython" or version != target
            or struct.calcsize("P") != 8 or sysconfig.get_config_var("Py_GIL_DISABLED")):
        fail(f"Need 64-bit CPython {target} with the GIL. Found {sys.executable} ({version}).")


def check_module(directory, name):
    sys.path.insert(0, str(directory))
    import tre
    import tre as be
    if tre is not be or tre.__name__ != "tre" or tre.__version__ != "0.30":
        fail("Expected TheRottenEngine V0.30 with a shared module state.")
    expected = directory / name
    if Path(tre.__file__).resolve() != expected:
        fail(f"Expected {expected}, loaded {tre.__file__}.")
    print("  OK", sys.version.split()[0], tre.__file__)


def manifest(directory):
    # A checkout can contain both platforms. Never drop the other platform
    # from the published manifest when rebuilding just one of them.
    files = [directory / "tre.abi3.so", *sorted(directory.glob("tre.cpython-311-*.so")),
             *sorted(directory.glob("tre.cp311-win_*.pyd")), directory / "tre.pyd", directory / "SDL2.dll"]
    lines = []
    for path in files:
        if path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            lines.append(f"{digest}  {path.name}\n")
    if not lines:
        fail(f"No compiled modules in {directory}.")
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False,
                                     encoding="utf-8", newline="\n") as tmp:
        tmp.writelines(lines)
    try:
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, directory / "SHA256SUMS")
    finally:
        Path(tmp.name).unlink(missing_ok=True)


if __name__ == "__main__":
    command, value, *args = sys.argv[1:]
    if command == "python":
        check_python(value)
    elif command == "module":
        check_module(Path(value).resolve(), *args)
    elif command == "manifest":
        manifest(Path(value).resolve())
    else:
        fail(f"Unknown build check {command!r}.")
