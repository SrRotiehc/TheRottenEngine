"""Local JSON/TXT save helpers must round-trip without a window."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import argparse

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--engine", type=Path, default=root / "Compilations")
engine = parser.parse_args().engine.resolve()
sys.path.insert(0, str(engine))
import tre
assert Path(tre.__file__).resolve().parent == engine


def fail(code, fn, *args):
    try:
        fn(*args)
    except Exception as error:
        assert error.tre_code == code, (repr(error), code)
    else:
        raise AssertionError(f"{fn.__name__} unexpectedly succeeded")


with TemporaryDirectory() as folder:
    folder = Path(folder)
    path = folder / "jogador.json"
    data = {"nome": "Coração", "level": 3, "position": [0, 1.5, -2], "items": [],
            "flags": [True, None, False]}
    assert tre.saveGame(path, data) is None
    assert tre.loadGame(path) == data
    original = path.read_bytes()
    assert "Coração".encode() in original
    for key, string in [(1,"1"),(1.5,"1.5"),(None,"null"),(True,"true")]:
        fail("TRE-E002", tre.saveGame, path, {"nested":[{key:1,string:2}]})
        assert path.read_bytes() == original
    alternate = folder / "numeric.json"
    tre.saveGame(alternate,{1:"one",2:"two"})
    assert tre.loadGame(alternate) == {"1":"one","2":"two"}
    alternate.write_text('{"nested":[{"a":1,"a":2}]}', encoding="utf-8")
    fail("TRE-E002", tre.loadGame, alternate)
    fail("TRE-E002", tre.saveGame, path, {"bad": float("nan")})
    fail("TRE-E001", tre.saveGame, path, {"bad": object()})
    assert path.read_bytes() == original
    fail("TRE-E001", tre.saveGame, path, {"bad": {1, 2}})

    # Failure while writing invalid Unicode must preserve the old file
    # and no temp file should be left behind.
    txt = folder / "notes.TXT"
    tre.saveGame(txt, "Olá\r\nlinha\n")
    assert tre.loadGame(txt) == "Olá\r\nlinha\n"
    fail("TRE-E002", tre.saveGame, txt, "\ud800")
    fail("TRE-E001", tre.saveGame, txt, 5)
    assert tre.loadGame(txt) == "Olá\r\nlinha\n"
    assert not list(folder.glob(".tre-save-*"))

    # Reject unsupported extensions and do not create missing directories.
    fail("TRE-E002", tre.saveGame, folder / "save.dat", {})
    fail("TRE-E011", tre.loadGame, folder / "missing.json")
    fail("TRE-E011", tre.saveGame, folder / "missing" / "save.json", {})
    assert not (folder / "missing").exists()
    path.write_text("{oops", encoding="utf-8")
    fail("TRE-E002", tre.loadGame, path)
    path.write_text('{"bad":Infinity}', encoding="utf-8")
    fail("TRE-E002", tre.loadGame, path)
    path.write_text('{\"bad\":1e999}', encoding="utf-8")
    fail("TRE-E002", tre.loadGame, path)
    path.write_bytes(b"\xff")
    fail("TRE-E002", tre.loadGame, path)

print("GAME_SAVES_OK", sys.version.split()[0])
