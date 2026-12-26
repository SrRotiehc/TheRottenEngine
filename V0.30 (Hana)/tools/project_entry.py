"""Execution helper for an explicitly trusted, already-verified project.

This is also embedded verbatim into desktop packages of .tre projects so
cooperative and normal desktop entries have identical behavior.
"""
import os
from pathlib import Path
import runpy
import sys


def run_entry(engine, entry, root, arguments):
    entry=Path(entry).resolve(strict=True)
    root=Path(root).resolve(strict=True)
    if not entry.is_relative_to(root) or entry.suffix.lower()!=".py" or not entry.is_file():
        raise ValueError("The TRE project entry must be an included Python .py file.")
    cwd=Path.cwd()
    old_args=sys.argv
    old_path=sys.path[:]
    try:
        os.chdir(root)
        sys.argv=[str(entry),*arguments]
        # Asset paths are relative to project root; allow sibling imports
        # for nested entry scripts as well. The selected native engine has
        # already been loaded and cannot be shadowed by the project's path.
        sys.path.insert(0,str(root))
        if entry.parent!=root:
            sys.path.insert(1,str(entry.parent))

        # A regular desktop entry can already contain its own loop. Only
        # enter a cooperative top-level frame() if the engine is still
        # running and the entry did not call flip() during initialization.
        native_flip=engine.flip
        flipped=False

        def entry_flip(*args,**kwargs):
            nonlocal flipped
            flipped=True
            return native_flip(*args,**kwargs)

        engine.flip=entry_flip
        try:
            namespace=runpy.run_path(str(entry),run_name="__main__")
        finally:
            if engine.flip is entry_flip:
                engine.flip=native_flip

        frame=namespace.get("frame")
        if callable(frame) and not flipped and engine.running():
            while engine.running():
                if frame() is False:
                    break
    finally:
        # Finish native media/device lifetimes before temporary archive files
        # are removed. Always move out of the directory before cleanup on
        # Windows. Game exceptions and SystemExit are not converted to success.
        try:
            engine.quit()
        finally:
            os.chdir(cwd)
            sys.argv=old_args
            sys.path[:]=old_path
