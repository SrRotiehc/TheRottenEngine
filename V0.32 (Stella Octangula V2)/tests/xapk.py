#!/usr/bin/env python3
"""Integration test: pass a trusted signed standalone APK and Android Build Tools."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import warnings
import zipfile


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024**2):
            digest.update(block)
    return digest.hexdigest()


def test(apk, build_tools, icon, independent):
    tool = Path(__file__).resolve().parents[1] / "tools/android/xapk.py"
    if not tool.exists():
        tool = Path(__file__).with_name("xapk.py")
    def cli(*args, fail=False):
        p = subprocess.run([sys.executable, str(tool), *map(str, args), "--build-tools", str(build_tools)],
                           capture_output=True, text=True, timeout=240)
        assert (p.returncode != 0) == fail, (p.returncode, p.stdout, p.stderr)
        return p.stdout
    with tempfile.TemporaryDirectory(prefix="tre-xapk-test-") as folder:
        folder = Path(folder)
        bundle, extracted = folder / "sample.xapk", folder / "extracted.apk"
        info = json.loads(cli("pack", apk, bundle, "--icon", icon))
        assert info["tre_sha256"] == sha(apk)
        assert info["total_size"] == apk.stat().st_size
        assert json.loads(cli("verify", bundle)) == info
        cli("extract", bundle, extracted)
        assert sha(extracted) == sha(apk)
        first = sha(bundle)
        cli("pack", apk, bundle, "--icon", icon, fail=True)
        cli("extract", bundle, extracted, fail=True)
        assert sha(bundle) == first and sha(extracted) == sha(apk)
        cli("pack", apk, bundle, "--icon", icon, "--overwrite")
        cli("extract", bundle, extracted, "--overwrite")
        assert sha(extracted) == sha(apk)
        with zipfile.ZipFile(bundle) as z:
            entries = [(n, z.read(n)) for n in z.namelist()]
        apk_name = info["package_name"] + ".apk"
        def malformed(name, entries, compress=zipfile.ZIP_STORED):
            path = folder / (name + ".xapk")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(path, "x", compression=compress) as z:
                    for entry, data in entries:
                        z.writestr(entry, data)
            cli("verify", path, fail=True)
            refused = folder / (name + ".apk")
            cli("extract", path, refused, fail=True)
            assert not refused.exists(), name
        def replace(entry, value):
            return [(n, value if n == entry else data) for n, data in entries]
        manifest = json.dumps({**info, "tre_sha256": "0" * 64}).encode()
        malformed("hash", replace("manifest.json", manifest))
        malformed("duplicate-json", replace("manifest.json", b'{"xapk_version":2,"xapk_version":2}'))
        malformed("manifest-version", replace("manifest.json", json.dumps({**info, "version_code": "999"}).encode()))
        malformed("extra", entries + [("extra", b"bad")])
        malformed("duplicate-zip", [(apk_name, b"bad") if n == "icon.png" else (n, d) for n, d in entries])
        malformed("path", [("../outside.apk" if n == apk_name else n, d) for n, d in entries])
        malformed("compression", entries, zipfile.ZIP_DEFLATED)
        malformed("bad-icon", replace("icon.png", b"not PNG"))
        symlink = zipfile.ZipInfo("icon.png")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        malformed("symlink", [(symlink if n == "icon.png" else n, d) for n, d in entries])
        # Change a byte inside the signed APK while making manifest/outer ZIP
        # metadata match. Only the independent Android signature check should
        # now reject it, not a stale hash.
        data = bytearray(next(d for n, d in entries if n == apk_name))
        data[100] ^= 1
        altered = bytes(data)
        altered_meta = json.dumps({**info, "tre_sha256": hashlib.sha256(altered).hexdigest()}).encode()
        malformed("signature", [(n, altered_meta if n == "manifest.json" else altered if n == apk_name else d)
                                 for n, d in entries])
        if independent:
            from apkfile import XapkFile
            x = XapkFile(bundle)
            assert x.package_name == x.base.package_name == info["package_name"]
            assert x.version_code == x.base.version_code == int(info["version_code"])
            assert x.min_sdk_version == x.base.min_sdk_version == int(info["min_sdk_version"])
            assert x.app_name == info["name"] and x.xapk_version == 2 and not x.splits
            assert sorted(x.base.abis) == info["native_code"], (x.base.abis, info["native_code"])
            print("INDEPENDENT_XAPK_PARSER_OK", x.package_name, x.version_code, x.min_sdk_version, x.base.abis)
        print("TRE_XAPK_ROUNDTRIP_REJECTION_OK", info["tre_sha256"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("apk", type=Path, nargs="?", help="A finalized signed APK; omit to build a metadata-only fixture")
    p.add_argument("--android-jar", type=Path, help="Android platform android.jar for local fixture generation")
    p.add_argument("--build-tools", required=True, type=Path)
    p.add_argument("--icon", required=True, type=Path)
    p.add_argument("--independent", action="store_true", help="Use optional apkfile==1.4.2 validation")
    a = p.parse_args()
    tools, icon = a.build_tools.resolve(), a.icon.resolve()
    if a.apk is not None:
        test(a.apk.resolve(), tools, icon, a.independent)
    elif a.android_jar is not None:
        # Real SDK-produced binary manifest and disposable local signature;
        # metadata-only fixture, no application code or external sample.
        with tempfile.TemporaryDirectory(prefix="tre-xapk-fixture-") as tmp:
            folder = Path(tmp)
            key = folder / "test.keystore"
            subprocess.run(["keytool", "-genkeypair", "-keystore", str(key), "-storepass", "android",
                            "-keypass", "android", "-alias", "test-only", "-dname", "CN=TRE XAPK test fixture",
                            "-keyalg", "RSA", "-keysize", "2048", "-validity", "1"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            key.chmod(0o600)
            template = ('''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
                package="org.tre.xapk.fixture" android:versionCode="42" android:versionName="fixture">
                <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="24"/>
                <application android:label="TRE XAPK fixture" {split}/></manifest>''')
            def signed(name, split):
                manifest = folder / (name + ".xml")
                unsigned, apk = folder / (name + "-unsigned.apk"), folder / (name + ".apk")
                manifest.write_text(template.format(split=split), encoding="utf-8")
                subprocess.run([str(tools / "aapt2"), "link", "--manifest", str(manifest),
                                "-I", str(a.android_jar.resolve()), "-o", str(unsigned)], check=True)
                subprocess.run([str(tools / "apksigner"), "sign", "--ks", str(key), "--ks-pass", "pass:android",
                                "--key-pass", "pass:android", "--out", str(apk), str(unsigned)], check=True)
                return apk, unsigned
            fixture, unsigned = signed("standalone", "")
            split_required, _ = signed("split-required", 'android:isSplitRequired="true"')
            test(fixture, tools, icon, a.independent)
            tool = Path(__file__).resolve().parents[1] / "tools/android/xapk.py"
            if not tool.exists():
                tool = Path(__file__).with_name("xapk.py")
            output = folder / "refused.xapk"
            for apk in (unsigned, split_required):
                run = subprocess.run([sys.executable, str(tool), "pack", str(apk), str(output),
                                      "--icon", str(icon), "--build-tools", str(tools)],
                                     capture_output=True, text=True, timeout=240)
                assert run.returncode != 0 and not output.exists(), run.stdout
            print("TRE_XAPK_UNSIGNED_AND_SPLIT_REQUIRED_REJECTED")
    else:
        p.error("supply a signed APK or --android-jar to generate a temporary fixture")
