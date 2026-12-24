#!/bin/bash
# Re-apply this repo's patches on top of the synced tree. Runs inside the
# build container with the repo's patches/ mounted at /lin/manifests/patches.
#
# patches/<project_with_underscores>/NNNN-*.patch maps to the project path
# from the local manifest, e.g. device_motorola_cancunf -> device/motorola/cancunf.
# Each project gets a local "lineage" branch on top of the synced revision, so
# `repo sync` can move the base and this script reapplies cleanly.
#
# Binary files don't go in patches: a binary diff is base85 text, which bloats
# the patch and trips the repo's text checks. A project's binary files live
# as plain files under patches/<project>/files/, laid out like the project;
# after its patches they are copied over the tree and committed with the
# message in patches/<project>/files.commit.
set -euo pipefail

SRC=${SRC:-/lin/src}
PATCHES=${PATCHES:-/lin/manifests/patches}
BRANCH=${BRANCH:-lineage}   # another name lets a scratch worktree verify without moving the live branch

declare -A PATHS=(
    [device_motorola_cancunf]=device/motorola/cancunf
    [vendor_motorola_cancunf]=vendor/motorola/cancunf
    [build_blueprint]=build/blueprint
    [build_make]=build/make
    [build_soong]=build/soong
    [packages_apps_DisplayFeatures]=packages/apps/DisplayFeatures
    [packages_apps_Updater]=packages/apps/Updater
    # GmsCompat port (docs/06-gmscompat-port.md)
    [art]=art
    [bionic]=bionic
    [frameworks_av]=frameworks/av
    [frameworks_base]=frameworks/base
    [frameworks_native]=frameworks/native
    [frameworks_opt_telephony]=frameworks/opt/telephony
    [libcore]=libcore
    [packages_apps_GmsCompat]=packages/apps/GmsCompat
    [packages_apps_Settings]=packages/apps/Settings
    [packages_modules_AppSearch]=packages/modules/AppSearch
    [packages_modules_Bluetooth]=packages/modules/Bluetooth
    [packages_modules_ConfigInfrastructure]=packages/modules/ConfigInfrastructure
    [packages_modules_Connectivity]=packages/modules/Connectivity
    [packages_modules_DnsResolver]=packages/modules/DnsResolver
    [packages_modules_Nfc]=packages/modules/Nfc
    [packages_modules_Permission]=packages/modules/Permission
    [packages_modules_StatsD]=packages/modules/StatsD
    [packages_modules_Wifi]=packages/modules/Wifi
    [packages_providers_DownloadProvider]=packages/providers/DownloadProvider
    [packages_providers_TelephonyProvider]=packages/providers/TelephonyProvider
    [system_sepolicy]=system/sepolicy
    [system_tools_aidl]=system/tools/aidl
    [tools_metalava]=tools/metalava
    # Location port (docs/06-gmscompat-port.md, Location)
    [vendor_lineage]=vendor/lineage
    # Backuptool misfiring on erofs (docs/04)
    [system_update_engine]=system/update_engine
    # Phase 3 hardening (docs/05)
    [system_netd]=system/netd
    [system_core]=system/core
    [system_vold]=system/vold
    [packages_modules_adb]=packages/modules/adb
    [packages_providers_ContactsProvider]=packages/providers/ContactsProvider
    # LLNDK ABI reference for bionic's explicit_bzero (docs/05 B2)
    [prebuilts_abi-dumps_vndk]=prebuilts/abi-dumps/vndk
    # Our logo in place of the LineageOS logo (assets/logo/README.md); vendor_lineage carries the boot animation
    [bootable_recovery]=bootable/recovery
    [packages_apps_LineageParts]=packages/apps/LineageParts
    [packages_apps_SetupWizard]=packages/apps/SetupWizard
    # Trust's "Discover Trust" onboarding counted as seen (docs/05)
    [lineage_sdk]=lineage-sdk
)

# Binary edits to vendor blobs. They can't ship as patches because this repo
# carries no proprietary files, so they run here, after that project's text
# patches, and are committed on the same "lineage" branch. Each must produce
# what the device tree's extract-files.py fixups would produce on re-extraction.
PATCHELF="$SRC/prebuilts/extract-tools/linux-x86/bin/patchelf-0_18"

blobfix_vendor_motorola_cancunf() {
    local p=proprietary/vendor

    # libmnl -> libmnl_mtk (FIX_SONAME), mnld re-linked: device patch 0003.
    git mv "$p/lib64/mt6855/libmnl.so" "$p/lib64/mt6855/libmnl_mtk.so"
    "$PATCHELF" --set-soname libmnl_mtk.so "$p/lib64/mt6855/libmnl_mtk.so"
    "$PATCHELF" --replace-needed libmnl.so libmnl_mtk.so "$p/bin/mnld"

    # libformatter -> libformatter_mtk, codec2 libs re-linked; libladder and
    # wlan_assistant come from hardware/mediatek instead: device patch 0006.
    git mv "$p/lib64/libformatter.so" "$p/lib64/libformatter_mtk.so"
    "$PATCHELF" --set-soname libformatter_mtk.so "$p/lib64/libformatter_mtk.so"
    local lib
    for lib in libcodec2_mtk_vdec libcodec2_mtk_venc; do
        "$PATCHELF" --replace-needed libformatter.so libformatter_mtk.so "$p/lib64/$lib.so"
    done
    # libsink-mtk needs the old AudioTrack constructor: device patch 0014.
    "$PATCHELF" --add-needed libaudioclient_shim.so proprietary/system_ext/lib64/libsink-mtk.so
    git add proprietary/system_ext/lib64/libsink-mtk.so
    # libcamhal_pad pads allocations for the ArcSoft overread; it has to be the
    # first DT_NEEDED so its malloc precedes libc's: device patch 0019.
    "$PATCHELF" --add-needed libcamhal_pad.so "$p/bin/hw/mt6855/camerahalserver"

    git rm -q "$p/lib/libladder.so" "$p/lib64/libladder.so" \
        "$p/bin/wlan_assistant" "$p/etc/init/wlan_assistant.rc"

    git add -A "$p"
    git commit -q -m "cancunf: Apply blob fixups from apply-patches.sh"
}

for proj in "${!PATHS[@]}"; do
    dir="$SRC/${PATHS[$proj]}"
    [ -d "$PATCHES/$proj" ] || continue
    cd "$dir"
    git config user.name lineage-build
    git config user.email build@localhost

    # Base = whatever repo checked out (the manifest revision).
    base=$(git rev-parse "m/lineage-24.0" 2>/dev/null || git rev-parse "HEAD@{upstream}" 2>/dev/null || git rev-parse HEAD)
    git checkout -q -B "$BRANCH" "$base"
    if compgen -G "$PATCHES/$proj/*.patch" >/dev/null; then
        git am -q --3way "$PATCHES/$proj"/*.patch
    fi
    if [ -d "$PATCHES/$proj/files" ]; then
        cp -a "$PATCHES/$proj/files/." .
        git add -A
        git commit -q -F "$PATCHES/$proj/files.commit"
    fi
    if declare -F "blobfix_$proj" >/dev/null; then
        "blobfix_$proj"
    fi
    echo "$proj: $(git log --oneline "$base"..HEAD | wc -l) patch(es) on $(git rev-parse --short "$base")"
done
