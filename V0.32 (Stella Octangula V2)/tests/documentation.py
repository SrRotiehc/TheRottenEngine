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
    # Display configuration snippets are explicitly inserted after start().
    # Supply that context and drive real presentation through history warmup.
    display_options = script.lstrip().startswith(("be.setResolution(", "be.setFrameInterpolation("))
    try:
        if display_options:
            tre.start(800,450,"Display options")
            tre.setFPS(0)
            scope["be"] = tre
        exec(compile(script, f"{name} example {number}", "exec"), scope)
        if display_options:
            for _ in range(3):
                tre.flip()
            info = tre.renderStats()
            if "be.setFrameInterpolation(True" in script:
                assert info["interpolatedFrames"] == 1, info
            elif "be.setFrameInterpolation(False)" in script:
                assert info["interpolatedFrames"] == 0, info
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


def multi_file_example():
    import tempfile
    scripts = blocks("STELLA_V2.pt-BR.md", "python")
    with tempfile.TemporaryDirectory() as directory:
        for file, source in zip(("main.py","jogador.py","visao.py","placar.py"), scripts, strict=False):
            (Path(directory)/file).write_text(source, encoding="utf-8")
        entry = Path(directory)/"main.py"
        saved = tre.running
        ticks = iter([True]*5 + [False])
        tre.running = lambda: next(ticks)
        try:
            exec(compile(scripts[0],str(entry),"exec"), {"__name__":"__main__","__file__":str(entry)})
            assert next(ticks,None) is None and not saved()
            tre.start(128,96,"Script events")
            tre.setFPS(0)
            group = tre.loadScripts(directory, "jogador", "visao", "placar")
            group.emit("moeda", 10)
            tre.flip()
            group.emit("moeda", 7)
            tre.flip()
            assert group.shared["pontos"] == 17
        finally:
            tre.running = saved
            if tre.gpuCapabilities() is not None:
                tre.quit()


check_keys()
multi_file_example()
count = 1
for name in ("INPUT.md", "GUIA.pt-BR.md", "REALTIME.md", "GETTING_STARTED.md", "PRIMEIROS_PASSOS.pt-BR.md"):
    for number, script in enumerate(blocks(name, "python"), 1):
        run_example(name, number, script)
        count += 1
assert count >= 9
print("DOCUMENTATION_OK", count, "examples, 226 key names")
