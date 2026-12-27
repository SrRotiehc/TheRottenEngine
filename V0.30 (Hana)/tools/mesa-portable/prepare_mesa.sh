#!/usr/bin/env bash
# Explicit user/CI-only download and signature verification. No packages are
# installed into the system or user application by this script.
set -euo pipefail
if [[ "$MSYSTEM" != UCRT64 ]]; then
    echo "Run inside a trusted MSYS2 UCRT64 shell with current official keyring." >&2
    exit 2
fi
if [[ $# -lt 2 || $# -gt 3 ]]; then
    echo "Usage: prepare_mesa.sh <work-directory> <Windows-CPython-exe> [exact-lock.json]" >&2
    exit 2
fi
work="$(cygpath -u "$1")"
python="$(cygpath -u "$2")"
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$work"
if [[ -e "$work/runtime" ]]; then
    echo "Work directory already contains a runtime; choose a new directory." >&2
    exit 2
fi
py() {
    MSYS2_ARG_CONV_EXCL='*' "$python" -I "$(cygpath -w "$here/mesa_msys2.py")" "$@"
}
if [[ $# == 3 ]]; then
    cp "$(cygpath -u "$3")" "$work/mesa-lock.json"
else
    # Discovery is for the initial maintainers' lock refresh only, not a
    # silent update of the reproducible runtime. The Mesa release is pinned
    # even during discovery. Sync DB metadata is followed by detached
    # signature validation on every downloaded archive.
    pacman -Sp --noconfirm --print-format '%n|%v|%e|%f|%h|%L' mingw-w64-ucrt-x86_64-mesa > "$work/packages.txt"
    py discover "$(cygpath -w "$work/packages.txt")" "$(cygpath -w "$work/mesa-lock.json")"
fi
py fetch "$(cygpath -w "$work/mesa-lock.json")" "$(cygpath -w "$work/packages")"
shopt -s nullglob
packages=("$work"/packages/*.pkg.tar.zst)
if [[ "${#packages[@]}" == 0 ]]; then
    echo "No package archives were downloaded." >&2
    exit 2
fi
echo "MESA_LOCK_BEGIN"
cat "$work/mesa-lock.json"
echo "MESA_LOCK_END"
# pacman-key's wrapper can require root even for verification in MSYS2.
# Use GnuPG with the existing official public keyring and trust database
# copied to a private directory; do not copy private keys or change the
# system trust database. Reject valid signatures unless fully trusted.
keydir="$(pacman-conf GPGDir)"
mkdir -p "$work/trusted-public-keys"
for name in pubring.gpg pubring.kbx trustdb.gpg; do
    if [[ -f "$keydir/$name" ]]; then
        cp "$keydir/$name" "$work/trusted-public-keys/$name"
    fi
done
if [[ ! -f "$work/trusted-public-keys/trustdb.gpg" ]]; then
    echo "Official pacman trust database unavailable." >&2
    exit 2
fi
chmod -R u+rwX,go-rwx "$work/trusted-public-keys"
for package in "${packages[@]}"; do
    status="$(gpg --homedir "$work/trusted-public-keys" --batch --no-tty --no-auto-key-retrieve \
        --status-fd 1 --verify "$package.sig" "$package")"
    printf '%s\n' "$status"
    grep -q '^\[GNUPG:\] VALIDSIG ' <<< "$status"
    grep -Eq '^\[GNUPG:\] TRUST_(FULLY|ULTIMATE) ' <<< "$status"
done
echo "MESA_PACKAGE_SIGNATURES_OK ${#packages[@]}"
tar="$(command -v bsdtar || command -v tar)"
py stage "$(cygpath -w "$work/mesa-lock.json")" "$(cygpath -w "$work/packages")" \
    "$(cygpath -w "$work/runtime")" --tar "$(cygpath -w "$tar")"
