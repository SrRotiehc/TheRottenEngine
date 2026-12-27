#!/usr/bin/env bash
# Test-only instrumentation; targets synthetic org.tre.probe.project APK.
# Sign with the same existing LOCAL debug key; never bundle or upload it.
set -euo pipefail
if [ "$#" != 5 ];then
 echo "Usage: $0 ANDROID_JAR BUILD_TOOLS ECJ_JAR EXISTING_DEBUG_KEYSTORE OUTPUT_DIR" >&2
 exit 2
fi
here="$(cd "$(dirname "$0")"&&pwd)"
jar="$1";bt="$2";ecj="$3";key="$4";mkdir -p "$5";out="$(cd "$5"&&pwd)"
test -f "$key";test ! -L "$key"
mkdir -p "$out/classes" "$out/dex"
java -jar "$ecj" -source 1.8 -target 1.8 -classpath "$jar" -d "$out/classes" "$here/MouseTest.java"
(cd "$out/classes" && zip -qr "$out/classes.jar" .)
"$bt/d8" --lib "$jar" --min-api 24 --output "$out/dex" "$out/classes.jar"
"$bt/aapt2" link --manifest "$here/AndroidManifest.xml" -I "$jar" -o "$out/unsigned.apk"
(cd "$out/dex" && zip -q -0 "$out/unsigned.apk" classes.dex)
"$bt/zipalign" -P 16 -f 4 "$out/unsigned.apk" "$out/aligned.apk"
"$bt/apksigner" sign --ks "$key" --ks-pass pass:android --key-pass pass:android --out "$out/mouse-test.apk" "$out/aligned.apk"
"$bt/apksigner" verify "$out/mouse-test.apk"
echo "Test-only instrumentation APK, no user project included: $out/mouse-test.apk"
