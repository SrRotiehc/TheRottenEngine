"""Build a self-extracting .run with a supplied relocatable Python tree."""
from pathlib import Path
import gzip
import hashlib
import os
import shutil
import tarfile
import zipfile

# Uses only system shell/coreutils and tar before invoking bundled Python.
# This is an integrity check, not a signature. Only run trusted games.
BOOT=r'''#!/bin/sh
set -eu
umask 077
stage=$(mktemp -d "${TMPDIR:-/tmp}/tre.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
tail -c +@START@ -- "$0" >"$stage/game.tgz"
actual=$(sha256sum <"$stage/game.tgz")
[ "${actual%% *}" = "@SHA@" ] || { echo 'TRE package checksum mismatch' >&2; exit 1; }
if [ "${1:-}" = --extract ]; then
    [ "$#" = 2 ] || exit 2
    mkdir -- "$2"
    tar -xzf "$stage/game.tgz" -C "$2"
    exit 0
fi
[ "${1:-}" != -- ] || shift
tar -xzf "$stage/game.tgz" -C "$stage"
"$stage/run.sh" "$@"
exit $?
'''
RUN=b'''#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
base=$(pwd -P)
export LD_LIBRARY_PATH="$base/runtime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$base/runtime/bin/python3" -I "$base/launch.py" "$@"
'''

def stage_runtime(payload,root,output,version,validate):
    if not root.is_dir() or output.is_relative_to(root):
        raise ValueError("Select a separate, curated relocatable Linux runtime directory")
    for name in ("bin/python3","lib/python"+version+"/os.py","LICENSE.txt"):
        if not (root/name).is_file():raise ValueError("Missing runtime file: "+name)
    # A curated standalone prefix must have no external links. Copy regular
    # aliases by value so extracted packages never depend on the build tree.
    for path in sorted(root.rglob("*")):
        target=path.resolve(strict=True)
        if not target.is_relative_to(root) or (path.is_symlink() and target.is_dir()):
            raise ValueError("External or directory link in runtime: "+str(path))
        if target.is_dir():continue
        if not target.is_file():raise ValueError("Runtime expects regular files")
        relative=path.relative_to(root).as_posix()
        if relative=="bin/python3" or ".so" in path.name:
            validate(target,"linux")
        payload.add("runtime/"+relative,target)
    payload.add("run.sh",RUN)

def pack(archive,staged):
    compressed=archive.with_suffix(".tgz")
    with (zipfile.ZipFile(archive) as files, compressed.open("wb") as raw,
          gzip.GzipFile(filename="", mode="wb", compresslevel=4, fileobj=raw, mtime=0) as stream,
          tarfile.open(fileobj=stream,mode="w|") as out):
        for item in files.infolist():
            info=tarfile.TarInfo(item.filename)
            info.mode=0o755 if item.filename=="run.sh" or item.filename.startswith("runtime/bin/") else 0o644
            info.size=item.file_size
            with files.open(item) as src:out.addfile(info,src)
    with compressed.open("rb") as src:
        prefix=BOOT.replace("@SHA@",hashlib.file_digest(src,"sha256").hexdigest()).encode()
        start=len(prefix)+1+10-len("@START@")
        src.seek(0)
        with staged.open("xb") as f:
            f.write(prefix.replace(b"@START@",f"{start:010d}".encode()))
            assert f.tell()+1==start
            shutil.copyfileobj(src,f)
    staged.chmod(0o755)
