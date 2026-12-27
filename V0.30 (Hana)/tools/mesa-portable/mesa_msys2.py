"""Stage a portable Windows Mesa llvmpipe runtime from official MSYS2 packages.

No package installation, driver download during game startup, or system mutation.
The companion script verifies detached signatures with the MSYS2 keyring before
calling stage. The lock captures exact package versions, archive hashes and
signature hashes. Only the WGL loader/megadriver and their PE dependencies are
copied; all selected package license files and corresponding-source references
are preserved.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tempfile
import urllib.request

PREFIX = "ucrt64"
MESA = "mingw-w64-ucrt-x86_64-mesa"
MESA_VERSION = "26.3.3-1"
MESA_SHA256 = "7499acea27b94137fa23c21b3671a57e2ea9450810a804f80c3046cac27242d5"
MIRROR = "https://mirror.msys2.org/mingw/ucrt64/"
SOURCES = "https://mirror.msys2.org/mingw/sources/"
MAX_PACKAGE = 1024**3
MAX_DLL = 512*1024**2
MAX_NOTICE = 16*1024**2
SYSTEM = set("""
advapi32.dll bcrypt.dll bcryptprimitives.dll cfgmgr32.dll combase.dll
comctl32.dll comdlg32.dll crypt32.dll d3d9.dll d3d11.dll d3d12.dll
d3dcompiler_47.dll dbghelp.dll dcomp.dll dwmapi.dll dxgi.dll gdi32.dll
gdi32full.dll imm32.dll iphlpapi.dll kernel32.dll kernelbase.dll
mpr.dll msimg32.dll msvcrt.dll ncrypt.dll netapi32.dll normaliz.dll ntdll.dll
ole32.dll oleaut32.dll powrprof.dll propsys.dll psapi.dll rpcrt4.dll secur32.dll
setupapi.dll shcore.dll shell32.dll shlwapi.dll ucrtbase.dll user32.dll
userenv.dll version.dll winhttp.dll wininet.dll winmm.dll winspool.drv
ws2_32.dll wtsapi32.dll
""".split())
# These are not needed by the explicit llvmpipe path. Never stage a
# proprietary DirectX compiler, graphics driver or Windows system DLL.
OPTIONAL_PROPRIETARY = {"dxil.dll", "dxcompiler.dll", "winpixeventruntime.dll"}


def fail(message):
    raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024**2):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2)+"\n", encoding="utf-8")


def checked_url(filename):
    if not re.fullmatch(r"mingw-w64-ucrt-x86_64-[A-Za-z0-9_.+~-]+-any\.pkg\.tar\.zst", filename):
        fail("Unexpected MSYS2 package filename: "+filename)
    return MIRROR+filename


def check_lock(lock):
    if lock.get("format")!=1 or lock.get("prefix")!=PREFIX or not isinstance(lock.get("packages"),list):
        fail("Invalid Mesa package lock")
    names=set()
    for pkg in lock["packages"]:
        name, version, filename, sha = (pkg.get(k,"") for k in ("name","version","filename","sha256"))
        if (name in names or not re.fullmatch(r"mingw-w64-ucrt-x86_64-[A-Za-z0-9_.+~-]+",name)
                or not filename.startswith(name+"-") or not re.fullmatch("[0-9a-f]{64}",sha)
                or pkg.get("url")!=checked_url(filename)
                or not re.fullmatch(r"[A-Za-z0-9_.+~:-]+",version)):
            fail("Invalid locked package: "+str(name))
        if pkg.get("signature_sha256") and not re.fullmatch("[0-9a-f]{64}",pkg["signature_sha256"]):
            fail("Invalid signature hash")
        names.add(name)
    mesa=next((p for p in lock["packages"] if p["name"]==MESA), None)
    if mesa is None or (mesa["version"],mesa["sha256"])!=(MESA_VERSION,MESA_SHA256):
        fail("Mesa release does not match the pinned official 26.3.3-1 archive")
    return lock


def discover(records, output):
    """Initial lock from pacman sync metadata; never used silently once frozen."""
    packages={}
    for line in records.read_text(encoding="utf-8").splitlines():
        if "|" not in line:
            continue
        fields=line.split("|")
        if len(fields)!=6:
            fail("Unexpected pacman print format")
        name, version, base, filename, sha, licenses=fields
        version_file=filename.removeprefix(name+"-").removesuffix("-any.pkg.tar.zst")
        if not re.fullmatch(r"[A-Za-z0-9_.+~-]+",base) or not re.fullmatch(r"[A-Za-z0-9_.+~-]+",version_file):
            fail("Invalid source package name or version")
        pkg={"name":name,"version":version,"base":base,"filename":filename,"sha256":sha.lower(),
             "url":checked_url(filename),"licenses":licenses,
             "source":SOURCES+base+"-"+version_file+".src.tar.zst"}
        if name in packages and packages[name]!=pkg:
            fail("Conflicting package metadata: "+name)
        packages[name]=pkg
    lock=check_lock({"format":1,"prefix":PREFIX,"packages":sorted(packages.values(),key=lambda p:p["name"])})
    write_json(output,lock)


def download(url,path,limit,expected=None):
    if path.exists():
        if expected and digest(path)==expected:
            return
        fail("Refusing to overwrite an unverified cached download: "+str(path))
    temporary=path.with_suffix(path.suffix+".partial")
    try:
        size=0
        with urllib.request.urlopen(url,timeout=60) as response, temporary.open("xb") as f:
            while chunk:=response.read(1024**2):
                size+=len(chunk)
                if size>limit:
                    fail("Upstream package exceeds size limit")
                f.write(chunk)
        if expected and digest(temporary)!=expected:
            fail("Upstream package checksum mismatch: "+path.name)
        temporary.rename(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def fetch(lock_path, cache):
    lock=check_lock(json.loads(lock_path.read_text(encoding="utf-8")))
    cache.mkdir(parents=True,exist_ok=True)
    for pkg in lock["packages"]:
        target=cache/pkg["filename"]
        sig=cache/(pkg["filename"]+".sig")
        print("Fetching",pkg["name"],pkg["version"],flush=True)
        download(pkg["url"],target,MAX_PACKAGE,pkg["sha256"])
        download(pkg["url"]+".sig",sig,1024**2,pkg.get("signature_sha256"))
        pkg["signature_sha256"]=digest(sig)
    write_json(lock_path,lock)


def archive_members(tar, archive):
    result=subprocess.run([str(tar),"-tf",archive.as_posix()],check=True,capture_output=True,text=True,encoding="utf-8")
    members={}
    for raw in result.stdout.splitlines():
        name=raw.removeprefix("./")
        if name.endswith("/"):
            continue
        p=PurePosixPath(name)
        if p.is_absolute() or str(p)!=name or ".." in p.parts or "\\" in name or ":" in name:
            fail("Unsafe package archive member: "+raw)
        if name in members:
            fail("Duplicate package archive member: "+name)
        members[name]=raw
    return members


def archive_file(tar,archive,member,destination,limit):
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open("xb") as f:
        proc=subprocess.Popen([str(tar),"-xOf",archive.as_posix(),member],stdout=subprocess.PIPE)
        size=0
        try:
            while chunk:=proc.stdout.read(1024**2):
                size+=len(chunk)
                if size>limit:
                    fail("Selected package member exceeds limit: "+member)
                f.write(chunk)
            if proc.wait()!=0 or not size:
                fail("Missing or empty regular package member: "+member)
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def pe_dependencies(path):
    """Read normal and delay-load import names from AMD64 PE DLL."""
    data=path.read_bytes()
    if len(data)<64 or data[:2]!=b"MZ":
        fail("Not a PE DLL: "+path.name)
    pe=struct.unpack_from("<I",data,60)[0]
    if pe+24>len(data) or data[pe:pe+4]!=b"PE\0\0":
        fail("Invalid PE header")
    machine,count,_,_,_,opt_size,flags=struct.unpack_from("<HHIIIHH",data,pe+4)
    opt=pe+24
    sections_at=opt+opt_size
    if (machine!=0x8664 or not flags&0x2000 or not 1<=count<=96 or opt_size<112
        or sections_at+40*count>len(data) or struct.unpack_from("<H",data,opt)[0]!=0x20b):
        fail("Expected AMD64 PE32+ DLL: "+path.name)
    image_base=struct.unpack_from("<Q",data,opt+24)[0]
    directory_count=struct.unpack_from("<I",data,opt+108)[0]
    sections=[struct.unpack_from("<IIII",data,sections_at+40*i+8) for i in range(count)]
    def offset(rva,amount=1):
        for virtual_size,address,raw_size,raw in sections:
            delta=rva-address
            if 0<=delta and delta+amount<=raw_size and raw+delta+amount<=len(data):
                return raw+delta
        fail("Invalid PE RVA in "+path.name)
    def name(rva):
        start=offset(rva)
        end=data.find(b"\0",start,min(len(data),start+512))
        if end<0:
            fail("Unterminated PE import name")
        value=data[start:end].decode("ascii").lower()
        if not re.fullmatch(r"[a-z0-9_.+~-]+\.(?:dll|drv)",value):
            fail("Invalid DLL import name: "+value)
        return value
    def imports(index,delay=False):
        at=opt+112+8*index
        if directory_count<=index or at+8>sections_at:
            return set()
        table,size=struct.unpack_from("<II",data,at)
        if not table:
            return set()
        stride=32 if delay else 20
        if not stride<=size<=1024**2:
            fail("Invalid PE import table size")
        result=set()
        for i in range(0,size-stride+1,stride):
            values=struct.unpack_from("<8I" if delay else "<5I",data,offset(table+i,stride))
            if not any(values):
                return result
            target=values[1] if delay else values[3]
            if delay and not values[0]&1:
                target-=image_base
            result.add(name(target))
        fail("Unterminated PE import table")
    return imports(1),imports(13,True)


def stage(lock_path,cache,output,tar):
    lock=check_lock(json.loads(lock_path.read_text(encoding="utf-8")))
    if output.exists() or output.is_symlink():
        fail("Output already exists")
    if not output.parent.is_dir():
        fail("Output parent must exist")
    dlls={}
    inventory={}
    for pkg in lock["packages"]:
        archive=cache/pkg["filename"]
        signature=cache/(pkg["filename"]+".sig")
        if digest(archive)!=pkg["sha256"] or digest(signature)!=pkg.get("signature_sha256"):
            fail("Locked package or signature checksum mismatch: "+pkg["name"])
        items=archive_members(tar,archive)
        inventory[pkg["name"]]=(archive,items,pkg)
        for member,raw in items.items():
            p=PurePosixPath(member)
            if p.parent.as_posix()=="ucrt64/bin" and p.suffix.lower()==".dll":
                key=p.name.casefold()
                if key in dlls:
                    fail("Ambiguous DLL in package set: "+key)
                dlls[key]=(pkg["name"],raw)
    # The WGL loader loads Gallium by name, so include both even if PE
    # import metadata alone doesn't describe that runtime dependency.
    queue=["opengl32.dll","libgallium_wgl.dll"]
    copied={}
    system=set()
    optional=set()
    owners=set()
    with tempfile.TemporaryDirectory(prefix="tre-mesa-",dir=output.parent) as folder:
        target=Path(folder)/"runtime"
        target.mkdir()
        while queue:
            dll=queue.pop(0)
            if dll in copied:
                continue
            if dll in OPTIONAL_PROPRIETARY:
                fail("A required proprietary component cannot be staged: "+dll)
            if dll in SYSTEM or dll.startswith(("api-ms-win-","ext-ms-win-")):
                system.add(dll)
                continue
            if dll not in dlls:
                fail("Unresolved non-system dependency: "+dll)
            owner,member=dlls[dll]
            archive,_,_=inventory[owner]
            dest=target/dll
            archive_file(tar,archive,member,dest,MAX_DLL)
            direct,delayed=pe_dependencies(dest)
            copied[dll]={"sha256":digest(dest),"owner":owner,"imports":sorted(direct),"delay_imports":sorted(delayed)}
            owners.add(owner)
            queue.extend(sorted(direct))
            for dep in sorted(delayed):
                if dep in OPTIONAL_PROPRIETARY:
                    optional.add(dep)
                else:
                    queue.append(dep)
        notices=[]
        packages=[]
        for owner in sorted(owners):
            archive,items,pkg=inventory[owner]
            licenses=[(name,raw) for name,raw in items.items() if name.startswith("ucrt64/share/licenses/")]
            if not licenses:
                fail("No packaged license notices for selected component: "+owner)
            paths=[]
            for name,raw in sorted(licenses):
                rel="licenses/"+owner+"/"+name.removeprefix("ucrt64/share/licenses/")
                path=target/rel
                archive_file(tar,archive,raw,path,MAX_NOTICE)
                paths.append({"path":rel,"sha256":digest(path)})
                notices.append(rel)
            packages.append({**pkg,"notice_files":paths})
        write_json(target/"MESA-PROVENANCE.json",{"format":1,"renderer":"llvmpipe","packages":packages,
            "dlls":copied,"host_windows_dlls":sorted(system),"excluded_optional_proprietary_delay_imports":sorted(optional),
            "source_obligations":"Preserve original notices. Obtain and provide exact corresponding source where required; this is not a legal audit."})
        lines=["TRE portable Mesa — signed MSYS2 UCRT64 package provenance",
               "No proprietary graphics driver is supplied. Original notices are copied byte-for-byte.",
               "See MESA-PROVENANCE.json for binary hashes, component owners, source-package URLs and licenses.",
               "Redistribution must preserve these notices and satisfy any corresponding-source requirements;",
               "upstream source-package references are not a substitute for those obligations.", ""]
        for pkg in packages:
            lines.extend([f"{pkg['name']} {pkg['version']}",f"  package: {pkg['url']}",f"  SHA256: {pkg['sha256']}",
                          f"  source: {pkg['source']}",f"  licenses: {pkg['licenses']}"])
            for item in pkg["notice_files"]:
                lines.append("  notice: "+item["path"])
        (target/"REDISTRIBUTION-NOTICES.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
        if output.exists() or output.is_symlink():
            fail("Output already exists")
        target.rename(output)
    print("MESA_PORTABLE_STAGE_OK",len(copied),"DLLs",len(owners),"package owners")
    print((output/"MESA-PROVENANCE.json").read_text(encoding="utf-8"),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="task",required=True)
    disc=subs.add_parser("discover")
    disc.add_argument("records",type=Path)
    disc.add_argument("lock",type=Path)
    dl=subs.add_parser("fetch")
    dl.add_argument("lock",type=Path)
    dl.add_argument("cache",type=Path)
    st=subs.add_parser("stage")
    st.add_argument("lock",type=Path)
    st.add_argument("cache",type=Path)
    st.add_argument("output",type=Path)
    st.add_argument("--tar",required=True,type=Path)
    args=parser.parse_args()
    if args.task=="discover":
        discover(args.records,args.lock)
    elif args.task=="fetch":
        fetch(args.lock,args.cache)
    else:
        stage(args.lock,args.cache,args.output,args.tar)


if __name__=="__main__":
    main()
