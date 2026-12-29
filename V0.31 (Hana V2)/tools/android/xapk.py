#!/usr/bin/env python3
"""Pack/verify/extract TRE's single-APK XAPK v2 profile using Android SDK tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tempfile
import zipfile

MAX_APK = 2 * 1024**3
MAX_MANIFEST = 128 * 1024
MAX_ICON = 4 * 1024**2
CHUNK = 1024**2
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
ABIS = {"arm64-v8a", "armeabi-v7a", "x86", "x86_64", "riscv64"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(tools, program, *args):
    tool = tools / program
    if os.name == "nt" and not tool.exists():
        tool = next((tools / (program + ext) for ext in (".exe", ".bat")
                     if (tools / (program + ext)).is_file()), tool)
    return subprocess.check_output([str(tool), *map(str, args)], text=True,
                                   encoding="utf-8", stderr=subprocess.STDOUT,
                                   timeout=120)


def copy_hash(src, dst, limit):
    digest = hashlib.sha256()
    size = 0
    while chunk := src.read(CHUNK):
        size += len(chunk)
        require(size <= limit, "payload exceeds size limit")
        digest.update(chunk)
        dst.write(chunk)
    return size, digest.hexdigest()


def metadata(apk, tools):
    # Verify original APK signature before trusting its metadata. Android SDK
    # also independently parses the binary AndroidManifest.xml.
    run(tools, "apksigner", "verify", "--verbose", apk)
    badging = run(tools, "aapt2", "dump", "badging", apk)
    tree = run(tools, "aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", apk)
    require(not re.search(r"(?m)^\s*A:\s+(?:android:)?split(?:[=(]|\s)", tree),
            "split APKs are not supported by this profile")
    require(not re.search(r"(?mi)^\s*A:\s+(?:android:|http://schemas.android.com/apk/res/android:)isSplitRequired[^=]*=\s*(?:\(type 0x12\))?\s*(?:0xffffffff|0x1|true)\b", tree),
            "base APK requires splits")
    lines = badging.splitlines()
    package_line = next((line for line in lines if line.startswith("package: ")), "")
    fields = dict(re.findall(r"(\w+)='([^']*)'", package_line))
    name = fields.get("name", "")
    require(PACKAGE.fullmatch(name) is not None and len(name) <= 220, "invalid APK package name")
    require(not fields.get("split") and "com.android.vending.splits.required" not in tree,
            "split APKs or split-required base APKs are not supported")
    require(fields.get("versionCode", "").isdigit() and not fields.get("versionCodeMajor"),
            "unsupported APK version code")
    def field(prefix, default=None):
        line = next((line for line in lines if line.startswith(prefix + ":'")), None)
        return default if line is None else line[len(prefix) + 2:-1]
    minimum = field("minSdkVersion", field("sdkVersion", "1"))
    target = field("targetSdkVersion", minimum)
    require(minimum.isdigit() and target.isdigit(), "non-numeric SDK level")
    label_line = next((line for line in lines if line.startswith("application: label='")), "")
    label_match = re.match(r"application: label='(.*)' icon=", label_line)
    label = field("application-label", label_match.group(1) if label_match else name) or name
    # Single self-contained APK: list the machine ABIs actually in its lib/ tree.
    with zipfile.ZipFile(apk) as z:
        entries = z.infolist()
        require(len(entries) <= 100000, "too many APK entries")
        abis = sorted({parts[1] for entry in entries if len(parts := entry.filename.split("/")) == 3
                       and parts[0] == "lib" and parts[2].endswith(".so")})
    require(set(abis) <= ABIS, "unknown native ABI")
    return {"xapk_version": 2, "package_name": name, "name": label,
            "locales_name": {"en": label}, "version_code": fields["versionCode"],
            "version_name": fields.get("versionName", ""), "min_sdk_version": minimum,
            "target_sdk_version": target, "native_code": abis,
            "permissions": sorted(set(re.findall(r"(?m)^uses-permission: name='([^']+)'", badging))),
            "icon": "icon.png", "split_apks": [{"file": name + ".apk", "id": "base"}]}


def png(data):
    require(33 <= len(data) <= MAX_ICON and data[:8] == b"\x89PNG\r\n\x1a\n" and
            data[8:16] == b"\x00\x00\x00\x0dIHDR", "invalid PNG icon header")
    width, height = struct.unpack(">II", data[16:24])
    require(1 <= width <= 1024 and 1 <= height <= 1024, "icon must be at most 1024x1024")
    return data


def unique_json(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def validate(archive, tools, temporary):
    require(archive.is_file() and archive.stat().st_size <= MAX_APK + MAX_ICON + MAX_MANIFEST + CHUNK,
            "XAPK missing or exceeds size limit")
    # This TRE profile deliberately uses classic ZIP with three entries and no
    # comment. Bound the central directory before zipfile allocates it.
    require(archive.stat().st_size >= 22, "truncated XAPK")
    with archive.open("rb") as source:
        source.seek(-22, os.SEEK_END)
        magic, disk, cd_disk, count, total, cd_size, cd_offset, comment = struct.unpack("<4s4H2IH", source.read(22))
    require(magic == b"PK\x05\x06" and disk == cd_disk == comment == 0 and count == total == 3
            and cd_size <= 65536 and cd_offset + cd_size == archive.stat().st_size - 22,
            "invalid or oversized XAPK central directory")
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) == 3 and len(set(e.filename for e in entries)) == 3,
                "expected exactly one APK, manifest.json and icon.png")
        for e in entries:
            require(e.compress_type == zipfile.ZIP_STORED and not (e.flag_bits & 1) and
                    not e.is_dir() and stat.S_IFMT(e.external_attr >> 16) in (0, stat.S_IFREG),
                    "only regular, unencrypted stored files are accepted")
            require('/' not in e.filename and '\\' not in e.filename and '\x00' not in e.orig_filename,
                    "unsafe archive path")
        require(z.getinfo("manifest.json").file_size <= MAX_MANIFEST and
                z.getinfo("icon.png").file_size <= MAX_ICON, "oversized manifest/icon")
        info = json.loads(z.read("manifest.json").decode("utf-8"), object_pairs_hook=unique_json)
        require(type(info) is dict and type(info.get("xapk_version")) is int and info["xapk_version"] == 2,
                "expected XAPK v2 manifest")
        package = info.get("package_name")
        require(isinstance(package, str) and PACKAGE.fullmatch(package) is not None and len(package) <= 220,
                "invalid package name")
        apk_name = package + ".apk"
        require(set(z.namelist()) == {apk_name, "manifest.json", "icon.png"}, "incorrect archive file list")
        require(0 < z.getinfo(apk_name).file_size <= MAX_APK, "invalid APK payload size")
        png(z.read("icon.png"))
        with z.open(apk_name) as src, temporary.open("xb") as dst:
            size, digest = copy_hash(src, dst, MAX_APK)
        expected = metadata(temporary, tools)
        expected.update(total_size=size, tre_sha256=digest)
        require(info == expected, "manifest does not match the signed APK and payload SHA-256")
        return expected


def publish(temp, destination, overwrite):
    if overwrite:
        os.replace(temp, destination)
    else:
        # Atomic no-clobber. Never silently replace an existing artifact.
        os.link(temp, destination)


def pack(apk, output, tools, icon, overwrite=False):
    require(apk.is_file() and 0 < apk.stat().st_size <= MAX_APK, "invalid input APK")
    require(output.suffix.lower() == ".xapk" and output.resolve() != apk.resolve(), "output must be a separate .xapk")
    require(overwrite or not output.exists(), "output exists")
    with tempfile.TemporaryDirectory(prefix=".tre-xapk-", dir=output.parent) as folder:
        folder = Path(folder)
        copied, archive = folder / "input.apk", folder / "output.xapk"
        with apk.open("rb") as src, copied.open("xb") as dst:
            size, digest = copy_hash(src, dst, MAX_APK)
        meta = metadata(copied, tools)
        meta.update(total_size=size, tre_sha256=digest)
        require(icon.is_file() and icon.stat().st_size <= MAX_ICON, "invalid icon file")
        with icon.open("rb") as src:
            image = png(src.read(MAX_ICON + 1))
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
            z.write(copied, meta["package_name"] + ".apk")
            z.writestr("manifest.json", json.dumps(meta, ensure_ascii=False, sort_keys=True).encode("utf-8"))
            z.writestr("icon.png", image)
        validate(archive, tools, folder / "verified.apk")
        publish(archive, output, overwrite)
        return meta


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="mode", required=True)
    for mode in ("pack", "verify", "extract"):
        p = sub.add_parser(mode)
        p.add_argument("source", type=Path)
        p.add_argument("--build-tools", required=True, type=Path)
        if mode != "verify":
            p.add_argument("output", type=Path)
            p.add_argument("--overwrite", action="store_true")
        if mode == "pack":
            p.add_argument("--icon", required=True, type=Path)
    a = cli.parse_args()
    try:
        tools = a.build_tools.resolve(strict=True)
        if a.mode == "pack":
            info = pack(a.source, a.output, tools, a.icon, a.overwrite)
        else:
            output = a.output if a.mode == "extract" else None
            if output is not None:
                require(output.suffix.lower() == ".apk" and output.resolve() != a.source.resolve(), "output must be a separate .apk")
                require(a.overwrite or not output.exists(), "output exists")
            with tempfile.TemporaryDirectory(prefix=".tre-xapk-", dir=output.parent if output else None) as folder:
                apk = Path(folder) / "verified.apk"
                info = validate(a.source, tools, apk)
                if output is not None:
                    publish(apk, output, a.overwrite)
        print(json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True))
    except (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        cli.exit(2, f"XAPK: {error}\n")


if __name__ == "__main__":
    main()
