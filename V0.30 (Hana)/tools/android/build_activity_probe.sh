#!/usr/bin/env bash
# Local signed-debug SDLActivity demonstration. Uses an already built
# experimental native TRE module and an Android CPython prefix.
set -euo pipefail
if [ "$#" != 8 ] && [ "$#" != 9 ];then
 echo "Usage: $0 NDK_ROOT PYTHON_PREFIX SDL2_SOURCE ENGINE_BUILD_DIR ANDROID_JAR BUILD_TOOLS ECJ_JAR OUTPUT_DIR [TRUSTED_PROJECT_DIR_OR_TRE]" >&2
 echo "For a project set TRE_ANDROID_TRUST_PROJECT=1 and TRE_ANDROID_PACKAGE_ID=org.example.game; optionally TRE_ANDROID_ENTRY=main.py and TRE_ANDROID_LABEL." >&2
 exit 2
fi
if [ "$#" = 9 ] && { [ "${TRE_ANDROID_TRUST_PROJECT:-0}" != 1 ] || [ -z "${TRE_ANDROID_PACKAGE_ID:-}" ]; };then
 echo "Set explicit trust and package id before building a project." >&2;exit 2
fi
here="$(cd "$(dirname "$0")" && pwd)"
ndk="$(cd "$1"&&pwd)";python="$(cd "$2"&&pwd)";sdl="$(cd "$3"&&pwd)";engine="$(cd "$4"&&pwd)"
androidjar="$5";bt="$6";ecj="$7";mkdir -p "$8";app="$(cd "$8"&&pwd)"
if [ -n "$(ls -A "$app")" ] && [ ! -f "$app/.tre-android-output" ];then
 echo "Use an empty output directory." >&2;exit 2
fi
if [ -f "$app/tre-android-probe.apk" ] && [ "${TRE_ANDROID_OVERWRITE:-0}" != 1 ];then
 echo "APK exists; choose another output directory or explicitly set TRE_ANDROID_OVERWRITE=1." >&2;exit 2
fi
printf 'TRE Android experimental output\n' >"$app/.tre-android-output"
abi="${TRE_ANDROID_ABI:-x86_64}"
case "$abi" in x86_64) target=x86_64;;arm64-v8a) target=aarch64;;*)exit 2;;esac
mkdir -p "$app/classes" "$app/dex" "$app/assets" "$app/apk-files/lib/$abi"
python3 - "$sdl/android-project/app/src/main/java" "$here/activity/TreActivity.java" "$app/sources.txt" <<'PYSOURCES'
from pathlib import Path
import sys
root,activity,out=map(Path,sys.argv[1:])
out.write_text("\n".join('"'+str(p).replace('"','\\"')+'"' for p in [*root.rglob("*.java"),activity])+"\n")
PYSOURCES
# ECJ runs on a JRE; D8 resolves Android API and performs Java desugaring.
java -jar "$ecj" -source 1.8 -target 1.8 -classpath "$androidjar" -d "$app/classes" @"$app/sources.txt"
(cd "$app/classes" && zip -qr "$app/classes.jar" .)
"$bt/d8" --lib "$androidjar" --min-api 24 --output "$app/dex" "$app/classes.jar"
cp "$app/dex/classes.dex" "$app/apk-files/"
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin";libdir="$app/apk-files/lib/$abi"
"$bin/${target}-linux-android24-clang" -std=c11 -O2 -fPIC -shared -fvisibility=hidden -I"$python/include/python3.14" -I"$engine/deps/include" "$here/activity/main.c" -L"$python/lib" -L"$engine/deps/lib" -lpython3.14 -lSDL2 -llog -Wl,--no-undefined -Wl,-soname,libmain.so -o "$libdir/libmain.so"
cp "$engine/native/"*.so "$libdir/"
cp -L "$python"/lib/lib*.so "$libdir/"
for so in "$libdir"/*.so;do "$bin/llvm-strip" -s "$so";done
python3 - "$bin/llvm-readelf" "$libdir" "$python/lib/python3.14" <<'PYELF'
from pathlib import Path
import subprocess,sys
paths=[*Path(sys.argv[2]).glob("*.so"),*Path(sys.argv[3]).rglob("*.so")]
for path in paths:
    lines=subprocess.check_output([sys.argv[1],"-lW",str(path)],text=True).splitlines()
    aligns=[int(line.split()[-1],16) for line in lines if line.strip().startswith("LOAD ")]
    if not aligns or min(aligns)<16384:raise SystemExit(f"Native ELF lacks 16 KiB alignment: {path}")
print("All packaged native ELF files have >=16 KiB LOAD alignment:",len(paths))
PYELF
rm -f "$app/assets/python.zip" "$app/assets/project.zip" "$app/assets/project-entry.txt" "$app/assets/project-id.txt"
(cd "$python" && zip -qr "$app/assets/python.zip" lib/python3.14)
sha256sum "$app/assets/python.zip" | cut -d' ' -f1 > "$app/assets/python-id.txt"
profile="$(cat "$engine/renderer-profile.txt")"
case "$profile" in gles30|gles32);;*)echo "Unrecognized renderer profile: $profile" >&2;exit 2;;esac
manifest="$here/activity/AndroidManifest.xml"
package="org.tre.probe";label="TRE Android experimental probe"
if [ "$#" = 9 ];then
  if [ "${TRE_ANDROID_TRUST_PROJECT:-0}" != 1 ] || [ -z "${TRE_ANDROID_PACKAGE_ID:-}" ];then
    echo "Activate only your trusted project: set TRE_ANDROID_TRUST_PROJECT=1 and an explicit TRE_ANDROID_PACKAGE_ID." >&2;exit 2
  fi
  entry=();if [ -n "${TRE_ANDROID_ENTRY:-}" ];then entry=(--entry "$TRE_ANDROID_ENTRY");fi
  hana=();if [ -n "${TRE_ANDROID_HANA_SOURCE:-}" ];then hana=(--hana "$TRE_ANDROID_HANA_SOURCE");fi
  python3 "$here/prepare_project.py" "${9}" "$app/assets" "${entry[@]}" "${hana[@]}"
  package="$TRE_ANDROID_PACKAGE_ID";label="${TRE_ANDROID_LABEL:-TRE game}"
fi
python3 - "$manifest" "$app/AndroidManifest.xml" "$package" "$label" "$profile" <<'PYPROJECT'
import re,sys,xml.etree.ElementTree as ET
base,out,package,label,profile=sys.argv[1:]
if not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+",package):
    raise SystemExit("Package id must be lowercase reverse-domain notation.")
tree=ET.parse(base)
tree.getroot().set("package",package)
ns="http://schemas.android.com/apk/res/android"
tree.getroot().find("application").set("{"+ns+"}label",label)
tree.getroot().find("uses-feature").set("{"+ns+"}glEsVersion","0x00030000" if profile=="gles30" else "0x00030002")
ET.register_namespace("android",ns)
tree.write(out,encoding="utf-8",xml_declaration=True)
PYPROJECT
manifest="$app/AndroidManifest.xml"
rm -f "$app/unsigned.apk" "$app/aligned.apk" "$app/tre-android-probe.apk"
"$bt/aapt2" link --manifest "$manifest" -I "$androidjar" -A "$app/assets" -o "$app/unsigned.apk"
(cd "$app/apk-files" && zip -q -0 -r "$app/unsigned.apk" classes.dex lib)
"$bt/zipalign" -P 16 -f 4 "$app/unsigned.apk" "$app/aligned.apk"
key="${TRE_ANDROID_DEBUG_KEYSTORE:-${XDG_STATE_HOME:-$HOME/.local/state}/tre/android-debug.keystore}"
if [ -L "$key" ];then echo "Debug keystore must not be a symlink" >&2;exit 2;fi
if [ ! -f "$key" ];then
 (umask 077; mkdir -p "$(dirname "$key")"; keytool -genkeypair -keystore "$key" -storepass android -keypass android -alias tre-debug -dname 'CN=Local TRE Android debug' -keyalg RSA -validity 365 -keysize 2048)
fi
# The local debug key is deliberately outside APK assets and not published.
chmod 600 "$key"
"$bt/apksigner" sign --ks "$key" --ks-pass pass:android --key-pass pass:android --out "$app/tre-android-probe.apk" "$app/aligned.apk"
"$bt/apksigner" verify --verbose "$app/tre-android-probe.apk"
"$bt/zipalign" -c -P 16 4 "$app/tre-android-probe.apk"
echo "Signed LOCAL DEBUG probe APK: $app/tre-android-probe.apk"
