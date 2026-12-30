"""Prepare a trusted directory or official .tre archive for Android packaging.

Reuse the exact project archive implementation in the trusted engine source;
do not duplicate its path/size/checksum rules and do not import project code.
"""
import argparse
import ast
import hashlib
from pathlib import Path
import tempfile
import shutil
import zipfile

def project_api(hana):
    tree=ast.parse(hana.read_text(encoding="utf-8"),filename=str(hana))
    names={"_tre_error","packProject","projectInfo","Project","openProject"}
    selected=[]
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.ClassDef)):
            if node.name in names or node.name.startswith("_project_"):selected.append(node)
        elif isinstance(node,ast.Assign):
            if all(isinstance(t,ast.Name) and t.id.startswith("_project_") for t in node.targets):
                selected.append(node)
    api={"__name__":"tre_project_validator"}
    code=ast.Module(body=selected,type_ignores=[])
    exec(compile(code,str(hana),"exec"),api)
    if not {"packProject","openProject","projectInfo"} <= api.keys():
        raise RuntimeError("This Hana source lacks the official TRE-project v1 validator.")
    return api

def prepare(source,output,entry=None,hana=None):
    source=Path(source)
    output=Path(output)
    hana=Path(hana) if hana else Path(__file__).resolve().parents[2]/"src/Hana.py"
    if source.is_dir() and output.resolve().is_relative_to(source.resolve()):
        raise ValueError("Output must be outside the project source.")
    api=project_api(hana)
    output.mkdir(parents=True,exist_ok=True)
    for name in ("project.zip","project-id.txt","project-entry.txt"):
        if (output/name).exists():raise FileExistsError(output/name)
    with tempfile.TemporaryDirectory(prefix="tre-android-input-") as tmp:
        if source.is_dir():
            archive=Path(tmp)/"input.tre"
            api["packProject"](source,archive,entry=entry or "main.py")
        else:
            archive=source
        manifest=api["projectInfo"](archive)
        selected=manifest["entry"]
        if entry is not None and selected!=entry:
            raise ValueError("The requested entry differs from the archive's verified manifest.")
        with api["openProject"](archive) as project:
            root=Path(project.root)
            import os,sys
            sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
            try:
                from tre_doctor import scan
            finally:sys.path.pop(0)
            warnings=scan({n:root/n for n in manifest["files"]},"android",14)
            for warning in warnings:print("TRE check:",warning,file=sys.stderr)
            if warnings and os.environ.get("TRE_ANDROID_STRICT")=="1":
                raise ValueError("Resolve Android project warnings or disable strict checks.")
            with zipfile.ZipFile(output/"project.zip","x",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                for name in sorted(manifest["files"]):
                    info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
                    info.create_system=3;info.external_attr=0o100644<<16
                    info.compress_type=zipfile.ZIP_DEFLATED
                    with root.joinpath(*name.split("/")).open("rb") as inp,z.open(info,"w") as dst:
                        shutil.copyfileobj(inp,dst,1024*1024)
        with (output/"project.zip").open("rb") as f:id=hashlib.file_digest(f,"sha256").hexdigest()
        (output/"project-id.txt").write_text(id,encoding="ascii")
        (output/"project-entry.txt").write_text(selected,encoding="utf-8")
        return selected

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source");p.add_argument("assets")
    p.add_argument("--entry");p.add_argument("--hana")
    args=p.parse_args()
    print("Verified project entry:",prepare(args.source,args.assets,args.entry,args.hana))
