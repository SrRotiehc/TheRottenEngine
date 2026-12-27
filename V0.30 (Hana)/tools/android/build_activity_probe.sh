#!/usr/bin/env bash
# Local SDLActivity APK exporter. Uses an already built native TRE module
# and Android CPython prefix; debug, unsigned, or explicitly signed release.
set -euo pipefail
if [ "$#" != 8 ] && [ "$#" != 9 ];then
 echo "Usage: $0 NDK_ROOT PYTHON_PREFIX SDL2_SOURCE ENGINE_BUILD_DIR ANDROID_JAR BUILD_TOOLS ECJ_JAR OUTPUT_DIR [TRUSTED_PROJECT_DIR_OR_TRE]" >&2
 echo "For a project set TRE_ANDROID_TRUST_PROJECT=1 and TRE_ANDROID_PACKAGE_ID=org.example.game; optionally TRE_ANDROID_ENTRY=main.py and TRE_ANDROID_LABEL." >&2
 echo "TRE_ANDROID_SIGNING=debug|unsigned|release (default debug); release requires local keystore/alias and secret environment variables." >&2
 exit 2
fi
if [ "$#" = 9 ] && { [ "${TRE_ANDROID_TRUST_PROJECT:-0}" != 1 ] || [ -z "${TRE_ANDROID_PACKAGE_ID:-}" ]; };then
 echo "Set explicit trust and package id before building a project." >&2;exit 2
fi
here="$(cd "$(dirname "$0")" && pwd)"
ndk="$(cd "$1"&&pwd)";python="$(cd "$2"&&pwd)";sdl="$(cd "$3"&&pwd)";engine="$(cd "$4"&&pwd)"
androidjar="$5";bt="$6";ecj="$7"
signing="${TRE_ANDROID_SIGNING:-debug}"
case "$signing" in
 debug) filename=tre-android-probe.apk;;
 unsigned) filename=tre-android-unsigned.apk;;
 release)
  filename=tre-android-probe.apk
  if [ -z "${TRE_ANDROID_KEYSTORE:-}" ] || [ ! -f "$TRE_ANDROID_KEYSTORE" ] || [ -z "${TRE_ANDROID_KEY_ALIAS:-}" ] ||
     [ -z "${TRE_ANDROID_KEYSTORE_PASSWORD:-}" ] || [ -z "${TRE_ANDROID_KEY_PASSWORD:-}" ];then
    echo "Release signing requires TRE_ANDROID_KEYSTORE, TRE_ANDROID_KEY_ALIAS, TRE_ANDROID_KEYSTORE_PASSWORD and TRE_ANDROID_KEY_PASSWORD; no key is generated." >&2;exit 2
  fi;;
 *) echo "TRE_ANDROID_SIGNING must be debug, unsigned or release." >&2;exit 2;;
esac
mkdir -p "$8";output="$(cd "$8"&&pwd)"
if [ -n "$(ls -A "$output")" ] && { [ ! -f "$output/.tre-android-output" ] || [ -L "$output/.tre-android-output" ]; };then
 echo "Use an empty or previously TRE-owned output directory." >&2;exit 2
fi
if { [ -e "$output/$filename" ] || [ -L "$output/$filename" ]; } && [ "${TRE_ANDROID_OVERWRITE:-0}" != 1 ];then
 echo "APK exists; choose another output directory or explicitly set TRE_ANDROID_OVERWRITE=1." >&2;exit 2
fi
printf 'TRE Android output\n' >"$output/.tre-android-output"
# Never mix stale classes/ABI/assets from another build. Build and verify in
# a private sibling directory and publish only after success.
app="$(mktemp -d "$output/.tre-build.XXXXXX")"
trap 'rm -rf -- "$app"' EXIT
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
python3 - "$manifest" "$app/AndroidManifest.xml" "$package" "$label" "$profile" "$signing" <<'PYPROJECT'
import os,re,sys,xml.etree.ElementTree as ET
base,out,package,label,profile,signing=sys.argv[1:]
if not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+",package):
    raise SystemExit("Package id must be lowercase reverse-domain notation.")
tree=ET.parse(base)
tree.getroot().set("package",package)
ns="http://schemas.android.com/apk/res/android"
key=lambda s:"{"+ns+"}"+s
tree.getroot().find("application").set(key("label"),label)
tree.getroot().find("application").set(key("debuggable"),"true" if signing=="debug" else "false")
tree.getroot().find("uses-feature").set(key("glEsVersion"),"0x00030000" if profile=="gles30" else "0x00030002")
target=os.environ.get("TRE_ANDROID_TARGET_SDK","35" if signing in ("release","unsigned") else "24")
version=os.environ.get("TRE_ANDROID_VERSION_CODE","1")
version_name=os.environ.get("TRE_ANDROID_VERSION_NAME","0.30")
if not target.isascii() or not target.isdigit() or not 24<=int(target)<=1000:
    raise SystemExit("TRE_ANDROID_TARGET_SDK must be an integer >=24.")
if not version.isascii() or not version.isdigit() or not 1<=int(version)<=2100000000:
    raise SystemExit("Invalid TRE_ANDROID_VERSION_CODE.")
if not version_name or len(version_name)>128 or not version_name.isprintable():
    raise SystemExit("Invalid TRE_ANDROID_VERSION_NAME.")
tree.getroot().find("uses-sdk").set(key("targetSdkVersion"),target)
tree.getroot().set(key("versionCode"),version)
tree.getroot().set(key("versionName"),version_name)
mic=os.environ.get("TRE_ANDROID_MICROPHONE","0")
if mic not in ("0","1"):raise SystemExit("TRE_ANDROID_MICROPHONE must be 0 or 1.")
if mic=="1":
    permission=ET.Element("uses-permission",{key("name"):"android.permission.RECORD_AUDIO"})
    tree.getroot().insert(0,permission)
ET.register_namespace("android",ns)
tree.write(out,encoding="utf-8",xml_declaration=True)
PYPROJECT
manifest="$app/AndroidManifest.xml"
rm -f "$app/unsigned.apk" "$app/aligned.apk" "$app/final.apk"
"$bt/aapt2" link --manifest "$manifest" -I "$androidjar" -A "$app/assets" -o "$app/unsigned.apk"
(cd "$app/apk-files" && zip -q -0 -r "$app/unsigned.apk" classes.dex lib)
"$bt/zipalign" -P 16 -f 4 "$app/unsigned.apk" "$app/aligned.apk"
if [ "$signing" = debug ];then
 key="${TRE_ANDROID_DEBUG_KEYSTORE:-${XDG_STATE_HOME:-$HOME/.local/state}/tre/android-debug.keystore}"
 if [ -L "$key" ];then echo "Debug keystore must not be a symlink" >&2;exit 2;fi
 if [ ! -f "$key" ];then
  (umask 077; mkdir -p "$(dirname "$key")"; keytool -genkeypair -keystore "$key" -storepass android -keypass android -alias tre-debug -dname 'CN=Local TRE Android debug' -keyalg RSA -validity 365 -keysize 2048)
 fi
 # The local debug key is deliberately outside APK assets and not published.
 chmod 600 "$key"
 "$bt/apksigner" sign --ks "$key" --ks-pass pass:android --key-pass pass:android --out "$app/final.apk" "$app/aligned.apk"
elif [ "$signing" = release ];then
 # Passwords are read by apksigner from the caller's environment, not
 # printed or placed in the command line or the APK. Use the caller's own
 # existing keystore without chmod, key creation, or publication.
 "$bt/apksigner" sign --ks "$TRE_ANDROID_KEYSTORE" --ks-key-alias "$TRE_ANDROID_KEY_ALIAS" \
   --ks-pass env:TRE_ANDROID_KEYSTORE_PASSWORD --key-pass env:TRE_ANDROID_KEY_PASSWORD \
   --out "$app/final.apk" "$app/aligned.apk"
else
 cp "$app/aligned.apk" "$app/final.apk"
fi
if [ "$signing" != unsigned ];then "$bt/apksigner" verify --verbose "$app/final.apk";fi
"$bt/zipalign" -c -P 16 4 "$app/final.apk"
python3 - "$app/final.apk" "$output/$filename" "${TRE_ANDROID_OVERWRITE:-0}" <<'PYPUBLISH'
import os,sys
source,destination,overwrite=sys.argv[1:]
if overwrite=="1":os.replace(source,destination)
else:
    os.link(source,destination) # atomic no-overwrite, same local filesystem
    os.unlink(source)
PYPUBLISH
echo "Verified $signing local APK: $output/$filename"
