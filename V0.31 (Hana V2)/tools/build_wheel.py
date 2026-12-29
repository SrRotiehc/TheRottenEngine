"""Build local binary TRE wheels from already-built trusted Compilations.

No compilation, dependency download, manylinux claim, signing or publication.
The extension is installed as a native package (tre/__init__.*), retaining the
PyInit_tre symbol and import tre, and keeping Windows SDL2.dll beside it.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import zipfile

DISTRIBUTION = "therottenengine"
STAMP = (1980, 1, 1, 0, 0, 0)
TARGETS = {
    ("linux","3.11"): ("tre.cpython-311-x86_64-linux-gnu.so", "__init__.cpython-311-x86_64-linux-gnu.so", "cp311-cp311-linux_x86_64"),
    ("linux","3.12"): ("tre.abi3.so", "__init__.abi3.so", "cp312-abi3-linux_x86_64"),
    ("windows","3.11"): ("tre.cp311-win_amd64.pyd", "__init__.cp311-win_amd64.pyd", "cp311-cp311-win_amd64"),
    ("windows","3.12"): ("tre.pyd", "__init__.pyd", "cp312-abi3-win_amd64"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked_file(root,name):
    path=root/name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or invalid trusted Compilations member: {name}")
    if path.stat().st_size>256*1024**2:
        raise ValueError(f"Trusted member exceeds 256 MiB: {name}")
    return path.read_bytes()


def hashes(root):
    result={}
    for line in checked_file(root,"SHA256SUMS").decode("ascii").splitlines():
        if not line.strip():
            continue
        digest, name=line.split(maxsplit=1)
        name=name.strip().removeprefix("*")
        if not re.fullmatch("[a-fA-F0-9]{64}",digest) or name in result or "/" in name or "\\" in name:
            raise ValueError("Invalid or duplicate SHA256SUMS entry")
        result[name]=digest.lower()
    return result


def verify_elf(data, arch="x64"):
    # ELF64 little-endian x86-64 shared object. Trusted CI also checks that
    # PyInit_tre is the exported entry and no libpython is linked.
    if (len(data)<64 or data[:7]!=b"\x7fELF\x02\x01\x01" or
        struct.unpack_from("<2H",data,16)!=(3,183 if arch=="arm64" else 62)):
        raise ValueError("Expected Linux x86-64 ELF shared object")


def pe_imports(data, arch="x64"):
    """Check AMD64 PE32+ DLL and read its imported DLL names, not execute it."""
    if len(data)<64 or data[:2]!=b"MZ":
        raise ValueError("Expected Windows x64 DLL")
    pe=struct.unpack_from("<I",data,0x3c)[0]
    if pe+24>len(data) or data[pe:pe+4]!=b"PE\0\0":
        raise ValueError("Invalid PE header")
    machine, count, _, _, _, opt_size, flags=struct.unpack_from("<HHIIIHH",data,pe+4)
    opt=pe+24
    section=opt+opt_size
    if (machine!=(0xaa64 if arch=="arm64" else 0x8664) or not flags&0x2000 or not 1<=count<=96 or opt_size<128 or
        section+40*count>len(data) or struct.unpack_from("<H",data,opt)[0]!=0x20b):
        raise ValueError("Expected AMD64 PE32+ DLL")
    if struct.unpack_from("<I",data,opt+108)[0]<2:
        raise ValueError("PE import directory missing")
    table,size=struct.unpack_from("<II",data,opt+120)
    sections=[struct.unpack_from("<IIII",data,section+40*i+8) for i in range(count)]
    def offset(rva,amount=1):
        for virtual_size,address,raw_size,raw in sections:
            delta=rva-address
            if 0<=delta and delta+amount<=raw_size and raw+delta+amount<=len(data):
                return raw+delta
        raise ValueError("Invalid PE import RVA")
    if not table or size<20 or size>1024*1024:
        raise ValueError("PE import table missing or invalid")
    names=set()
    for i in range(0,size-19,20):
        imports=struct.unpack_from("<5I",data,offset(table+i,20))
        if not any(imports):
            return names
        start=offset(imports[3])
        end=data.find(b"\0",start,min(len(data),start+512))
        if end<0:
            raise ValueError("Invalid PE imported DLL name")
        names.add(data[start:end].decode("ascii").lower())
    raise ValueError("Unterminated PE import table")


def make_wheel(compilations, output, platform, python_version, version, revision, arch="x64"):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){1,2}(?:\.dev(?:0|[1-9][0-9]*))?",version):
        raise ValueError("Version must be normalized numeric PEP 440 (e.g. 0.31.dev3)")
    if not re.fullmatch("[0-9a-f]{40}",revision):
        raise ValueError("Provide the actual trusted build's full Git revision")
    source_name,installed_name,tag=TARGETS[(platform,python_version)]
    if arch=="arm64":
        def arm(s):
            return s.replace("x86_64","aarch64").replace("win_amd64","win_arm64")
        source_name,installed_name,tag=map(arm,(source_name,installed_name,tag))
    elif arch!="x64": raise ValueError("Invalid target architecture")
    compilations=Path(compilations).resolve(strict=True)
    output=Path(output)
    if not output.is_dir():
        raise ValueError("Output must be an existing directory")
    expected=hashes(compilations)
    source_files={}
    def binary(name):
        data=checked_file(compilations,name)
        digest=sha(data)
        if expected.get(name)!=digest:
            raise ValueError(f"SHA256SUMS missing or mismatched for {name}")
        source_files[name]=digest
        return data

    extension=binary(source_name)
    payload={"tre/"+installed_name:extension}
    stub=Path(__file__).resolve().parents[1]/"tre.pyi"
    if stub.is_file():
        payload["tre/__init__.pyi"]=stub.read_bytes()
        payload["tre/py.typed"]=b""
    dependencies=None
    if platform=="linux":
        verify_elf(extension,arch)
    else:
        dependencies=sorted(pe_imports(extension,arch))
        python_dll="python311.dll" if python_version=="3.11" else "python3.dll"
        linked_python={name for name in dependencies if re.fullmatch(r"python[0-9]+\.dll",name)}
        if linked_python!={python_dll} or "sdl2.dll" not in dependencies:
            raise ValueError("PE Python/SDL dependencies do not match the selected ABI")
        sdl=binary("SDL2.dll")
        pe_imports(sdl,arch) # architecture/type validation
        payload["tre/SDL2.dll"]=sdl

    info=f"{DISTRIBUTION}-{version}.dist-info"
    licenses=["LICENSE.txt","THIRD_PARTY_NOTICES.txt"]
    if platform=="windows" or (compilations/"SDL2-LICENSE.txt").is_file():
        licenses.append("SDL2-LICENSE.txt")
    for name in licenses:
        payload[info+"/licenses/"+name]=checked_file(compilations,name)
    metadata=(
        "Metadata-Version: 2.4\n"
        "Name: TheRottenEngine\n"
        f"Version: {version}\n"
        "Summary: TRE native game engine for Python (local binary distribution)\n"
        "Requires-Python: >=3.11,<3.16\n"
        "Project-URL: Source, https://github.com/SrRotiehc/TheRottenEngine\n"
        +"".join(f"License-File: {name}\n" for name in licenses)
        +"\nLocal binary wheel from trusted versioned Compilations; "
        "platform graphics/audio/runtime dependencies may be needed. Engine code is MIT; included third-party components have separate notices.\n"
    )
    payload[info+"/METADATA"]=metadata.encode("utf-8")
    payload[info+"/WHEEL"]=(
        "Wheel-Version: 1.0\nGenerator: TRE local build_wheel.py v1\n"
        f"Root-Is-Purelib: false\nTag: {tag}\n"
    ).encode("ascii")
    payload[info+"/top_level.txt"]=b"tre\n"
    # Revision is supplied by the caller from the build's provenance, not
    # asserted by the hash file (which checks integrity, not authenticity).
    payload[info+"/tre_build.json"]=json.dumps({
        "source_revision":revision,"source_files":source_files,
        "target":tag,"windows_imported_dlls":dependencies,
        "provenance":"caller-provided trusted build revision; SHA256SUMS verified",
    },sort_keys=True,indent=2).encode("utf-8")+b"\n"
    record=info+"/RECORD"
    lines=io.StringIO(newline="")
    writer=csv.writer(lines,lineterminator="\n")
    for name,data in sorted(payload.items()):
        digest=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        writer.writerow((name,"sha256="+digest,len(data)))
    writer.writerow((record,"",""))
    payload[record]=lines.getvalue().encode("utf-8")
    path=output/f"{DISTRIBUTION}-{version}-{tag}.whl"
    if path.exists() or path.is_symlink():
        raise FileExistsError(str(path))
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=output,prefix=".tre-wheel-",suffix=".tmp",delete=False) as stream:
            temporary=stream.name
            with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
                # Native module first, dist-info last as recommended by wheel spec.
                for name in sorted(payload,key=lambda n:(n.startswith(info+"/"),n==record,n)):
                    item=zipfile.ZipInfo(name,STAMP)
                    item.create_system=3
                    item.external_attr=0o100644<<16
                    archive.writestr(item,payload[name],compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name=="nt":
            os.rename(temporary,path) # fails instead of replacing
            temporary=None
        else:
            os.link(temporary,path) # atomically create, never clobber
    finally:
        if temporary is not None:
            os.unlink(temporary)
    return path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compilations",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--arch",choices=("x64","arm64"),default="x64")
    parser.add_argument("--platform",required=True,choices=("linux","windows"))
    parser.add_argument("--python-version",required=True,choices=("3.11","3.12"),help="3.12 selects the trusted abi3 build")
    parser.add_argument("--version",required=True,help="Distribution version; use a distinct .devN for prototypes")
    parser.add_argument("--revision",required=True,help="Exact source commit of the provided compiled binaries")
    args=parser.parse_args()
    try:
        print(make_wheel(args.compilations,args.output,args.platform,args.python_version,args.version,args.revision,args.arch))
    except (OSError,ValueError,struct.error) as error:
        parser.exit(1,f"TRE wheel: {error}\n")


if __name__=="__main__":
    main()
