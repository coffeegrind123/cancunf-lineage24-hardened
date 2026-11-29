#!/bin/bash
# Build the cancunf kernel (our DragonHeart fork) and all its modules, in a
# capped container on the build disk (docs/08-kernel.md).
#
#   build/kernel.sh            # defconfig + Image.gz, dtb, dtbo.img, modules
#   build/kernel.sh compare    # only compare the last build with the prebuilt
#   build/kernel.sh package    # assemble /lin/kernel/prebuilt from the last build
#
# Source:  /lin/kernel/src  (coffeegrind123/kernel_motorola_cancunf, android12-5.10)
# Clang:   /lin/kernel/clang (LineageOS clang-r416183b, the one kramel.sh pins)
# Output:  /lin/kernel/out, with dist/ holding Image.gz, mt6855.dtb, dtbo.img
#          and every module stripped of debug info, as kramel.sh does.
#
# The make arguments follow kramel.sh: O=, LLVM=<clang>/bin/; the tree sets
# ARCH itself. Build identity is generic (no personal user or host name).
#
# The comparison lists modules the prebuilt kernel ships (device/motorola/
# cancunf-kernel: vendor_dlkm/*.ko and vendor_boot dlkm.cpio) that this build
# lacks, and the reverse. A module only the prebuilt has is either config drift
# or a binary-only module; either must be resolved before the kernel replaces
# the prebuilt.
#
# package writes a drop-in replacement for device/motorola/cancunf-kernel:
# Image.gz, dtb/mt6855.dtb, modules/vendor_dlkm/*.ko (the prebuilt's module
# names, from our build) and modules/vendor_boot/dlkm.cpio rebuilt the way
# kramel.sh does it (depmod in a 0.0 tree, "/" prefixed modules.dep, newc cpio,
# lz4 -l -12), keeping the prebuilt's modules.load order. kernel-headers and
# README stay as they are. Our kernel cannot load the prebuilt's modules: 1127
# imported symbols have other CRCs (MODVERSIONS), so kernel and modules always
# ship together.
#
#   DEFCONFIG   default dragonheart-frozen_defconfig: the shipped prebuilt
#               (5.10.240-DragonHeart, 2026-05-05) matches it to 3 options,
#               with CFI, Shadow Call Stack, UBSAN trap, KASAN and KFENCE on.
#               kramel.sh defaults to dragonheart_defconfig, which differs
#               from the shipped kernel in 314 options and has none of those.
#   MEM / SWAP / CPUS / JOBS   container caps (defaults 8g / 12g / 6 / 6)
set -euo pipefail

VOL=${VOL:-lineage-build}
IMAGE=${IMAGE:-lineage-kernel:24}
MEM=${MEM:-8g}
SWAP=${SWAP:-12g}
CPUS=${CPUS:-6}
JOBS=${JOBS:-6}
DEFCONFIG=${DEFCONFIG:-dragonheart-frozen_defconfig}
MODE=${1:-build}
here=$(dirname "$0")

case "$MODE" in build|compare|package) ;; *) echo "usage: build/kernel.sh [build|compare|package]" >&2; exit 1 ;; esac
"$here/ensure-volume.sh" >/dev/null
# The ROM image plus cpio (build/Dockerfile.kernel); a package install only.
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    docker build -q -t "$IMAGE" -f "$here/Dockerfile.kernel" "$here" >/dev/null
fi

docker run --rm --name lineage-kernel --memory="$MEM" --memory-swap="$SWAP" --cpus="$CPUS" \
    --cpu-shares=256 -e MODE="$MODE" -e JOBS="$JOBS" -e DEFCONFIG="$DEFCONFIG" -v "$VOL":/lin "$IMAGE" bash -c '
    set -euo pipefail
    K=/lin/kernel
    SRC=$K/src
    OUT=$K/out
    DIST=$OUT/dist
    PRE=/lin/src/device/motorola/cancunf-kernel
    [ -x "$K/clang/bin/clang" ] || { echo "no clang in $K/clang" >&2; exit 1; }
    [ -f "$SRC/Makefile" ] || { echo "no kernel source in $SRC" >&2; exit 1; }
    export KBUILD_BUILD_USER=build KBUILD_BUILD_HOST=cancunf-lineage24-hardened
    MAKE=(O="$OUT" LLVM="$K/clang/bin/")
    cd "$SRC"

    if [ "$MODE" = build ]; then
        start=$(date +%s)
        echo "kernel $(make -s kernelversion) at $(git rev-parse --short HEAD), $($K/clang/bin/clang --version | head -1)"
        echo "defconfig: $DEFCONFIG"
        nice -n 19 make "${MAKE[@]}" "$DEFCONFIG"
        nice -n 19 make -j"$JOBS" "${MAKE[@]}"
        nice -n 19 make -j"$JOBS" "${MAKE[@]}" modules
        rm -rf "$OUT/modules" "$DIST"
        make "${MAKE[@]}" INSTALL_MOD_PATH="$OUT/modules" modules_install >/dev/null
        mkdir -p "$DIST"
        cp -p "$OUT"/arch/arm64/boot/{Image.gz,dtbo.img,dts/mediatek/mt6855.dtb} "$DIST"/
        find "$OUT/modules" -type f -name "*.ko" -exec cp -p {} "$DIST"/ \;
        for m in "$DIST"/*.ko; do "$K/clang/bin/llvm-objcopy" --strip-debug "$m"; done
        echo "KERNEL BUILD OK in $(( $(date +%s) - start ))s: $(ls "$DIST"/*.ko | wc -l) modules"
        ls -la "$DIST"/Image.gz "$DIST"/dtbo.img "$DIST"/mt6855.dtb
    fi

    # Module set against the prebuilt
    [ -d "$DIST" ] || { echo "no build output in $DIST" >&2; exit 1; }
    t=$(mktemp -d)
    ls "$PRE/modules/vendor_dlkm" | grep "\.ko$" | sort -u > "$t/pre_dlkm"
    # dlkm.cpio is an LZ4 (legacy frame) newc archive; the image has no cpio,
    # so list its member names with python
    lz4 -dc "$PRE/modules/vendor_boot/dlkm.cpio" | python3 -c "
import sys, os
d = sys.stdin.buffer.read(); i = 0
while i + 110 <= len(d) and d[i:i+6] in (b\"070701\", b\"070702\"):
    size = int(d[i+54:i+62], 16); nlen = int(d[i+94:i+102], 16)
    name = d[i+110:i+110+nlen-1].decode()
    if name == \"TRAILER!!!\":
        break
    if name.endswith(\".ko\"):
        print(os.path.basename(name))
    i = (i + 110 + nlen + 3) & ~3
    i = (i + size + 3) & ~3
" | sort -u > "$t/pre_boot"
    [ -s "$t/pre_boot" ] || { echo "no modules read from dlkm.cpio" >&2; exit 1; }
    sort -u "$t/pre_dlkm" "$t/pre_boot" > "$t/pre"
    ls "$DIST" | grep "\.ko$" | sort -u > "$t/ours"
    echo "prebuilt: $(wc -l < "$t/pre_dlkm") vendor_dlkm + $(wc -l < "$t/pre_boot") vendor_boot = $(wc -l < "$t/pre") unique; ours: $(wc -l < "$t/ours")"
    echo "--- only in the prebuilt (missing from our build):"
    comm -23 "$t/pre" "$t/ours"
    echo "--- only in our build:"
    comm -13 "$t/pre" "$t/ours" | head -50
    echo "MODULES MISSING: $(comm -23 "$t/pre" "$t/ours" | wc -l)"
    [ "$MODE" = package ] || { rm -rf "$t"; exit 0; }
    [ "$(comm -23 "$t/pre" "$t/ours" | wc -l)" = 0 ] || { echo "cannot package: modules missing" >&2; exit 1; }

    P=$K/prebuilt
    rm -rf "$P" && mkdir -p "$P/dtb" "$P/modules/vendor_dlkm" "$P/modules/vendor_boot"
    cp -a "$PRE/kernel-headers" "$PRE/README.org" "$P"/
    cp "$DIST/Image.gz" "$P/Image.gz"
    cp "$DIST/mt6855.dtb" "$P/dtb/mt6855.dtb"
    while read -r m; do cp "$DIST/$m" "$P/modules/vendor_dlkm/$m"; done < "$t/pre_dlkm"

    # vendor_boot ramdisk modules, as kramel.sh builds them
    v=$t/vndr
    mkdir -p "$v/lib/modules/0.0/lib/modules"
    while read -r m; do cp "$DIST/$m" "$v/lib/modules/0.0/lib/modules/$m"; done < "$t/pre_boot"
    lz4 -dc "$PRE/modules/vendor_boot/dlkm.cpio" | (cd "$t" && cpio -i --quiet --to-stdout lib/modules/modules.load) \
        > "$v/lib/modules/0.0/lib/modules/modules.load"
    [ -s "$v/lib/modules/0.0/lib/modules/modules.load" ] || { echo "no modules.load in the prebuilt dlkm.cpio" >&2; exit 1; }
    depmod -b "$v" 0.0
    cp "$v"/lib/modules/0.0/modules.{alias,dep,softdep} "$v/lib/modules/0.0/lib/modules/"
    sed -i -e "s|\([^: ]*lib/modules/[^: ]*\)|/\1|g" "$v/lib/modules/0.0/lib/modules/modules.dep"
    ( cd "$v/lib/modules/0.0" && find lib | sort | cpio -o -H newc -R 0:0 --quiet ) \
        | lz4 -l -12 --favor-decSpeed > "$P/modules/vendor_boot/dlkm.cpio"

    # Same file list as the prebuilt, module for module
    lz4 -dc "$PRE/modules/vendor_boot/dlkm.cpio" | (cd "$t" && cpio -it --quiet) | sort > "$t/cpio_pre"
    lz4 -dc "$P/modules/vendor_boot/dlkm.cpio" | (cd "$t" && cpio -it --quiet) | sort > "$t/cpio_ours"
    if ! diff "$t/cpio_pre" "$t/cpio_ours"; then echo "dlkm.cpio file list differs from the prebuilt" >&2; exit 1; fi
    ( cd "$PRE" && find . -path ./.git -prune -o -type f -print | sort ) > "$t/tree_pre"
    ( cd "$P" && find . -type f | sort ) > "$t/tree_ours"
    if ! diff "$t/tree_pre" "$t/tree_ours"; then echo "prebuilt tree layout differs" >&2; exit 1; fi
    echo "PACKAGE OK: $P ($(wc -l < "$t/tree_ours") files, dlkm.cpio $(wc -l < "$t/cpio_ours") entries)"
    rm -rf "$t"
'
