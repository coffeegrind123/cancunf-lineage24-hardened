#!/bin/bash
# Survey GrapheneOS's own commits (on top of AOSP android-17.0.0_r1) per repo.
# History only (blob:none), for planning the port. Output: /lin/graphene/<repo>.log
set -uo pipefail
TAG=android-17.0.0_r1
mkdir -p /lin/graphene && cd /lin/graphene
# GrapheneOS repo  ->  AOSP project path
while read -r gos aosp; do
    [ -z "$gos" ] && continue
    if [ ! -d "$gos" ]; then
        git clone -q --filter=blob:none --no-checkout -b 17 "https://github.com/GrapheneOS/$gos" "$gos" || { echo "CLONE-FAIL $gos"; continue; }
    fi
    git -C "$gos" fetch -q --filter=blob:none "https://android.googlesource.com/$aosp" "refs/tags/$TAG:refs/tags/$TAG" || { echo "TAG-FAIL $gos"; continue; }
    n=$(git -C "$gos" rev-list --count "$TAG..17")
    git -C "$gos" log --no-merges --format='%h %ad %an | %s' --date=short "$TAG..17" > "$gos.log"
    echo "$gos commits_on_top=$n gmscompat=$(grep -ci gmscompat "$gos.log")"
done <<'LIST'
platform_frameworks_base platform/frameworks/base
platform_libcore platform/libcore
platform_art platform/art
platform_bionic platform/bionic
platform_build platform/build
platform_packages_apps_Settings platform/packages/apps/Settings
platform_frameworks_opt_telephony platform/frameworks/opt/telephony
platform_system_sepolicy platform/system/sepolicy
platform_packages_modules_Permission platform/packages/modules/Permission
platform_frameworks_native platform/frameworks/native
platform_system_core platform/system/core
platform_system_zygote platform/system/zygote
platform_system_logging platform/system/logging
platform_system_vold platform/system/vold
platform_system_netd platform/system/netd
platform_system_extras platform/system/extras
platform_system_fs_fs_mgr platform/system/fs/fs_mgr
platform_external_selinux platform/external/selinux
platform_frameworks_av platform/frameworks/av
platform_packages_modules_Connectivity platform/packages/modules/Connectivity
platform_packages_modules_NetworkStack platform/packages/modules/NetworkStack
platform_packages_modules_DnsResolver platform/packages/modules/DnsResolver
platform_packages_modules_Wifi platform/packages/modules/Wifi
platform_packages_modules_Bluetooth platform/packages/modules/Bluetooth
platform_packages_modules_adb platform/packages/modules/adb
platform_packages_modules_Nfc platform/packages/modules/Nfc
platform_packages_providers_MediaProvider platform/packages/providers/MediaProvider
platform_packages_providers_ContactsProvider platform/packages/providers/ContactsProvider
platform_packages_providers_DownloadProvider platform/packages/providers/DownloadProvider
platform_packages_services_Telephony platform/packages/services/Telephony
platform_packages_apps_DocumentsUI platform/packages/apps/DocumentsUI
platform_packages_apps_Launcher3 platform/packages/apps/Launcher3
LIST
echo SURVEY-DONE
