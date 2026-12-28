"""Exercise the published input catalog and examples using the selected Hana build."""
import argparse
import json
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--engine", type=Path, default=root/"Compilations")
engine = parser.parse_args().engine.resolve()
sys.path.insert(0, str(engine))
import tre
assert Path(tre.__file__).resolve().parent == engine


def blocks(name, language):
    text = (root/"docs"/name).read_text(encoding="utf-8")
    return re.findall(r"^```" + language + r"\n(.*?)^```$", text, re.M | re.S)


def check_keys():
    names = [key for row in blocks("INPUT.md", "json") for key in json.loads(row)]
    assert len(names) == len(set(k.casefold() for k in names)) == 226
    tre.start(320, 240, "Input catalog")
    try:
        # SDL can rename a physical key at video initialization. Check both
        # queries against the active SDL mapping and the documented exception.
        missing = set()
        for key in names:
            available = tre._scancode(key) > 0
            if not available:
                missing.add(key)
            for query in (tre.keyPressed, tre.keyDown):
                for spelling in (key, key.lower()):
                    try:
                        result = query(spelling)
                    except ValueError:
                        assert not available, spelling
                    else:
                        assert available and type(result) is bool, spelling
        print("INPUT_CATALOG", tre._versions()["sdl_linked"], tre.capabilities()["videoDriver"],
              "available", len(names) - len(missing), "unavailable", sorted(missing))
        assert missing <= {"Application"}, missing
        assert "Application" in names and "Menu" in names and "F10" in names
        for expected, button in enumerate(("left", "middle", "right", "x1", "x2"), 1):
            for query in (tre.mouseBTDown, tre.mouseBTPressed):
                assert query(button) == query(expected) == query(button.upper() + " button")
        for name in ("Esc", "Enter", "Ctrl", "Shift", "KP Enter", "Ctrl+S"):
            try:
                tre.keyPressed(name)
            except ValueError:
                continue
            raise AssertionError(f"Update the invalid spelling in INPUT.md: {name}")
    finally:
        tre.quit()


def run_example(name, number, script):
    # Keep the original window, rendering, timing, asset and physics calls.
    # Limit the loop and trigger code paths that require real devices.
    saved = {k: getattr(tre,k) for k in ("running","flip","keyDown","keyPressed","mouseBTPressed")}
    frame = 0
    def flip():
        nonlocal frame
        saved["flip"]()
        frame += 1

    def pressed(key):
        saved["keyPressed"](key)
        return (frame, key) in {(0, "Space"), (1, "P"), (2, "P"), (3, "R")}

    def held(key):
        saved["keyDown"](key)
        return key in ("D","W","Left Shift") or (name in ("GETTING_STARTED.md", "PRIMEIROS_PASSOS.pt-BR.md") and key == "Right")

    def click(button):
        saved["mouseBTPressed"](button)
        return (frame, button) in {(0, "right"), (1, "left")}

    tre.running = lambda: saved["running"]() and frame < 5
    tre.flip, tre.keyPressed, tre.keyDown, tre.mouseBTPressed = flip, pressed, held, click
    scope = {"__name__": "__main__"}
    try:
        exec(compile(script, f"{name} example {number}", "exec"), scope)
        if "tre.start(" in script or "be.start(" in script:
            assert frame == 5 and not saved["running"](), (name,number,frame)
        if "binding" in scope or "stick_and_jump" in scope:
            tre.start(320, 240)
            if "binding" in scope:
                assert scope["binding"]("Ctrl+S","Space") == "Space"
                assert scope["binding"]("F10","Space") == "F10"
                expected = "Application" if tre._scancode("Application") else "Menu"
                assert scope["context_menu_key"]() == expected
                assert type(tre.keyPressed(expected)) is bool
                assert scope["read_actions"]("Space") == {"jump":True,"save":False,"forward":True}
            else:
                assert len(scope["stick_and_jump"]()) == 3
            tre.quit()
    finally:
        for k, value in saved.items():
            setattr(tre,k,value)
        if tre.gpuCapabilities() is not None:
            tre.quit()


check_keys()
count = 0
for name in ("INPUT.md", "GUIA.pt-BR.md", "REALTIME.md", "GETTING_STARTED.md", "PRIMEIROS_PASSOS.pt-BR.md"):
    for number, script in enumerate(blocks(name, "python"), 1):
        run_example(name, number, script)
        count += 1
assert count >= 9
print("DOCUMENTATION_OK", count, "examples, 226 key names")
