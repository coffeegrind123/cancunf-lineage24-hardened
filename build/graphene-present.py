#!/usr/bin/env python3
# For each GrapheneOS patch, measure how much of it our tree already has.
# Usage (inside lineage-port): graphene-present.py <dir of <repo>.<sha>.patch files>
# Patches: gh api -H "Accept: application/vnd.github.patch" repos/GrapheneOS/<repo>/commits/<sha>
# Output, tab-separated: repo sha added added% removed removed% missing-files subject
# added%  = share of its significant '+' lines found in the target file now
# removed% = share of its significant '-' lines still present (high = not applied)
# A patch is "present" when added% is high and removed% is low. Removed lines
# that the same patch adds back (code moved into a helper) are not counted.
# Short or trivial lines (braces, imports, comments) are skipped, so a
# one-line change can score -1: read those by hand.
import os, re, sys

REPOS = {
    "platform_frameworks_base": "frameworks/base",
    "platform_bionic": "bionic",
    "platform_system_sepolicy": "system/sepolicy",
    "platform_art": "art",
    "platform_libcore": "libcore",
    "platform_frameworks_native": "frameworks/native",
    "platform_packages_modules_Permission": "packages/modules/Permission",
    "platform_frameworks_opt_telephony": "frameworks/opt/telephony",
    "platform_packages_apps_Settings": "packages/apps/Settings",
    "platform_build": "build/make",
    "platform_system_core": "system/core",
    "platform_system_zygote": "system/zygote",
    "platform_system_logging": "system/logging",
    "platform_system_vold": "system/vold",
    "platform_system_netd": "system/netd",
    "platform_system_extras": "system/extras",
    "platform_system_fs_fs_mgr": "system/fs/fs_mgr",
    "platform_external_selinux": "external/selinux",
    "platform_frameworks_av": "frameworks/av",
    "platform_packages_modules_Connectivity": "packages/modules/Connectivity",
    "platform_packages_modules_NetworkStack": "packages/modules/NetworkStack",
    "platform_packages_modules_DnsResolver": "packages/modules/DnsResolver",
    "platform_packages_modules_adb": "packages/modules/adb",
    "platform_packages_providers_MediaProvider": "packages/providers/MediaProvider",
    "platform_packages_providers_ContactsProvider": "packages/providers/ContactsProvider",
    "platform_packages_services_Telephony": "packages/services/Telephony",
    "platform_packages_apps_DocumentsUI": "packages/apps/DocumentsUI",
    "platform_packages_modules_Wifi": "packages/modules/Wifi",
    "platform_packages_modules_Bluetooth": "packages/modules/Bluetooth",
    "platform_packages_modules_Nfc": "packages/modules/Nfc",
    "platform_packages_providers_DownloadProvider": "packages/providers/DownloadProvider",
}
SRC = "/lin/src"
MIN_LEN = 12
TRIVIAL = re.compile(r'^(\}|\{|\);|\)|\*/|/\*\*|\*|//.*|import .*|#include.*|@Override|return;|break;|else \{|\} else \{|try \{|\} catch.*|<.*/>|</.*>)$')

cache = {}
def lines_of(path):
    if path not in cache:
        try:
            with open(path, errors="replace") as f:
                cache[path] = set(l.strip() for l in f)
        except OSError:
            cache[path] = None
    return cache[path]

def check(patch, base):
    with open(patch, errors="replace") as f:
        readd = set(l[1:].strip() for l in f if l.startswith("+") and not l.startswith("+++"))
    add = rem = add_hit = rem_hit = 0
    missing_files = 0
    cur = None
    with open(patch, errors="replace") as f:
        for l in f:
            if l.startswith("+++ "):
                p = l[4:].strip()
                cur = None if p == "/dev/null" else lines_of(os.path.join(base, p[2:]))
                if p != "/dev/null" and cur is None:
                    missing_files += 1
                continue
            if l.startswith("--- ") or l.startswith("diff --git"):
                continue
            if l[:1] not in "+-":
                continue
            s = l[1:].strip()
            if len(s) < MIN_LEN or TRIVIAL.match(s):
                continue
            if l[0] == "+":
                add += 1
                if cur is not None and s in cur:
                    add_hit += 1
            else:
                if s in readd:
                    continue
                rem += 1
                if cur is not None and s in cur:
                    rem_hit += 1
    return add, add_hit, rem, rem_hit, missing_files

d = sys.argv[1]
for name in sorted(os.listdir(d)):
    repo, sha, _ = name.split(".")
    a, ah, r, rh, mf = check(os.path.join(d, name), os.path.join(SRC, REPOS[repo]))
    subj = ""
    with open(os.path.join(d, name), errors="replace") as f:
        for l in f:
            if l.startswith("Subject:"):
                subj = re.sub(r"^Subject: (\[PATCH[^]]*\] )?", "", l.strip())
                break
    ap = 100 * ah // a if a else -1
    rp = 100 * rh // r if r else -1
    print(f"{repo[9:]}\t{sha}\t{a}\t{ap}\t{r}\t{rp}\t{mf}\t{subj}")
