"""Explicitly run an entry script from a trusted TRE .tre project archive.

Opening an archive never executes code. Invoking this command deliberately
runs its verified, declared Python entry; this is not a security sandbox.
"""
import argparse
import importlib.util
import json
import platform
from pathlib import Path
import sys
import sysconfig

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from project_entry import run_entry


def load_engine(directory):
    """Select the exact trusted native extension for the host interpreter."""
    # Reuse the desktop packaging binary and checksum checks. The import
    # below is intentionally local so package_game can use this function too.
    from package_game import native_file, original_hashes, strict_path, VERSIONS
    version=f"{sys.version_info.major}.{sys.version_info.minor}"
    system=platform.system().lower()
    if (sys.implementation.name!="cpython" or version not in VERSIONS or
        sysconfig.get_config_var("Py_GIL_DISABLED") or sys.maxsize<2**63-1 or
        system not in ("linux","windows") or platform.machine().lower() not in ("amd64","x86_64")):
        raise ValueError("TRE projects require standard x64 CPython 3.11–3.15 on Linux or Windows.")
    directory=strict_path(directory)
    if system=="linux":
        filename="tre.cpython-311-x86_64-linux-gnu.so" if version=="3.11" else "tre.abi3.so"
        names=[filename]
    else:
        filename="tre.cp311-win_amd64.pyd" if version=="3.11" else "tre.pyd"
        names=[filename,"SDL2.dll"]
    for name in names:
        native_file(strict_path(directory/name),system)
    original_hashes(directory,names)
    binary=directory/filename
    module=sys.modules.get("tre")
    if module is not None:
        if not getattr(module,"__file__",None) or not Path(module.__file__).samefile(binary):
            raise RuntimeError("Another TRE module is already loaded; use a fresh Python process.")
    else:
        # Never import tre from an archive or current working directory.
        spec=importlib.util.spec_from_file_location("tre",binary)
        if spec is None or spec.loader is None:
            raise ImportError("Cannot load the selected TRE native module.")
        module=importlib.util.module_from_spec(spec)
        sys.modules["tre"]=module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop("tre",None)
            raise
    if not callable(getattr(module,"openProject",None)) or not callable(getattr(module,"projectInfo",None)):
        raise RuntimeError("Selected TRE module does not support .tre projects; use a compatible Hana build.")
    return module


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=ROOT/"Compilations",help="Trusted host Compilations (before archive argument)")
    parser.add_argument("--verify-only",action="store_true",help="Verify and print manifest, do not execute the entry")
    parser.add_argument("archive",type=Path)
    parser.add_argument("arguments",nargs=argparse.REMAINDER,help="Arguments passed verbatim to the entry script")
    args=parser.parse_args()
    try:
        engine=load_engine(args.engine)
        if args.verify_only:
            if args.arguments:
                parser.error("--verify-only does not accept game arguments")
            print(json.dumps(engine.projectInfo(args.archive),ensure_ascii=True,indent=2))
            return
        project=engine.openProject(args.archive)
    except (OSError,ValueError,ImportError,RuntimeError) as exc:
        parser.exit(2,f"TRE project: {exc}\n")
    # Only a successful explicit run reaches the entry. Keep the verified
    # handle alive throughout execution; the archive itself is never changed.
    with project:
        entry=Path(project.entry)
        if entry.suffix.lower()!=".py":
            parser.exit(2,"TRE project: the declared entry is not a Python .py file.\n")
        forwarded=args.arguments
        if forwarded[:1]==["--"]:
            forwarded=forwarded[1:]
        run_entry(engine,entry,project.root,forwarded)


if __name__=="__main__":
    main()
