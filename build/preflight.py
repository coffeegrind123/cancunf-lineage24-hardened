"""Pick the compile steps worth running before a full build: the ones that
check the source changed since the last good build.

At JOBS=1 a full build reaches a changed module hours in, however short its
own compile is. Building these outputs first finds the error in minutes, and
the full build reuses them.

Runs in the build container (build/preflight.sh starts it):
  preflight.py plan [--since DATE]   print the targets, one per line
  preflight.py record                remember every project's commit as built
  preflight.py check                 list table entries out/ has no trace of:
                                     a typo, or a step that never ran

Only commits count: uncommitted edits are not looked at.
"""
import argparse
import json
import os
import re
import subprocess
import sys

SRC = os.environ.get("SRC", "/lin/src")
# The project list is the one apply-patches.sh uses.
PROJECTS = os.environ.get("PROJECTS", "/lin/manifests/apply-patches.sh")
STATE = os.environ.get("STATE", "/lin/logs/built-heads.json")
BRANCH = "lineage"

OUT = "out/soong/.intermediates/"
ARM64 = "android_arm64_armv8-2a-dotprod_cortex-a76"
API = OUT + "frameworks/base/api/"


def jar(module_dir, name, step="javac", variant="android_common"):
    return f"{OUT}{module_dir}/{variant}/{step}/{name}.jar"


def native(module_dir, name, variant="_shared"):
    return f"{OUT}{module_dir}/{ARM64}{variant}/unstripped/{name}"


# The test surface contains the others, so its stubs see every leaked API.
TEST_STUBS = (API + "test-api-stubs-docs-non-updatable/android_common/exportable/"
              "test-api-stubs-docs-non-updatable-stubs.srcjar")
# core/api/*.txt against the source; each needs its own ~4 min metalava run.
API_CHECKS = [f"{API}{s}api-stubs-docs-non-updatable/android_common/everything/check_current_api.timestamp"
              for s in ("", "system-", "test-", "module-lib-")]

FB = "frameworks/base/"
CONN = "packages/modules/Connectivity/"
PERM = "packages/modules/Permission/"
FRAMEWORK = OUT + FB + "framework-minus-apex/android_common/combined/framework.jar"
FRAMEWORK_RES = OUT + FB + "core/res/framework-res/android_common/package-res.apk"
SYSTEMUI = [jar(FB + "packages/SystemUI/SystemUI-core", "SystemUI-core", s) for s in ("kotlin", "javac")]
SETTINGS = OUT + "packages/apps/Settings/Settings/android_common/withres/Settings.jar"

# (path regex, outputs). Every rule that matches a changed file adds its outputs.
RULES = [
    (FB + r"core/api/", API_CHECKS + [TEST_STUBS]),
    (FB + r"(core|graphics|keystore|location|media|opex|sax|telecomm|telephony|wifi)/java/", [FRAMEWORK, TEST_STUBS]),
    (FB + r"core/res/", [FRAMEWORK_RES, FRAMEWORK]),
    (FB + r"core/jni/", [native(FB + "core/jni/libandroid_runtime", "libandroid_runtime.so")]),
    (FB + r"(services/(?!tests/)|apex/jobscheduler/service/)", [OUT + FB + "services/services/android_common/combined/services.jar"]),
    (FB + r"packages/PackageInstaller/",
     [jar(FB + "packages/PackageInstaller/PackageInstaller", "PackageInstaller")]),
    (FB + r"packages/SettingsLib/",
     [jar(FB + "packages/SettingsLib/SettingsLib", "SettingsLib", s) for s in ("kotlin", "javac")]),
    (FB + r"libs/WindowManager/Shell/",
     [jar(FB + "libs/WindowManager/Shell/WindowManager-Shell", "WindowManager-Shell", "kotlin")]),
    (FB + r"packages/SystemUI/", SYSTEMUI),
    (r"packages/apps/Settings/", [SETTINGS]),
    (r"packages/apps/Updater/", [jar("packages/apps/Updater/app/Updater", "Updater", s) for s in ("kotlin", "javac")]),
    (r"packages/apps/GmsCompat/lib/", [jar("packages/apps/GmsCompat/lib/GmsCompatLib", "GmsCompatLib")]),
    (r"packages/apps/GmsCompat/", [jar("packages/apps/GmsCompat/GmsCompat", "GmsCompat", s) for s in ("kotlin", "javac")]),
    (r"packages/apps/LineageParts/", [jar("packages/apps/LineageParts/LineageParts", "LineageParts")]),
    (r"packages/apps/SetupWizard/",
     [jar("packages/apps/SetupWizard/app/LineageSetupWizard", "LineageSetupWizard", "kotlin")]),
    (r"packages/providers/ContactsProvider/",
     [jar("packages/providers/ContactsProvider/ContactsProvider", "ContactsProvider")]),
    (r"packages/providers/DownloadProvider/",
     [jar("packages/providers/DownloadProvider/DownloadProvider", "DownloadProvider")]),
    (PERM + r"PermissionController/",
     [jar(PERM + "PermissionController/PermissionController-lib", "PermissionController-lib", s, "android_common_apex31")
      for s in ("kotlin", "javac")]),
    (PERM + r"service/", [jar(PERM + "service/service-permission.impl", "service-permission", "javac", "android_common_apex31")]),
    (PERM + r"framework-s/",
     [jar(PERM + "framework-s/framework-permission-s.impl", "framework-permission-s", "javac", "android_common_apex31")]),
    (CONN + r"framework/", [jar(CONN + "framework/framework-connectivity.impl", "framework-connectivity", "javac",
                                "android_common_apex31")]),
    (CONN + r"framework-t/", [jar(CONN + "framework-t/framework-connectivity-t.impl", "framework-connectivity-t", "javac",
                                  "android_common_apex31")]),
    (CONN + r"service/", [jar(CONN + "service/service-connectivity-pre-jarjar", "service-connectivity-pre-jarjar",
                              "javac", "android_common_apex31")]),
    (CONN + r"service-t/", [jar(CONN + "service-t/service-connectivity-tiramisu-pre-jarjar",
                                "service-connectivity-tiramisu-pre-jarjar", "javac", "android_common_apex31")]),
    (r"packages/modules/Wifi/framework/",
     [jar("packages/modules/Wifi/framework/framework-wifi-pre-jarjar", "framework-wifi-pre-jarjar")]),
    (r"packages/modules/Wifi/service/",
     [jar("packages/modules/Wifi/service/wifi-service-pre-jarjar", "wifi-service-pre-jarjar", "javac",
          "android_common_apex31")]),
    (r"packages/modules/Nfc/NfcNci/",
     [jar("packages/modules/Nfc/NfcNci/NfcNciApex", "NfcNciApex", "javac", "android_common_apex36")]),
    (r"packages/modules/Nfc/framework/",
     [jar("packages/modules/Nfc/framework/framework-nfc.impl", "framework-nfc", "javac", "android_common_apex36")]),
    (r"packages/modules/Bluetooth/framework/",
     [jar("packages/modules/Bluetooth/framework/framework-bluetooth.impl", "framework-bluetooth", "javac",
          "android_common_apex36")]),
    (r"packages/modules/DnsResolver/",
     [native("packages/modules/DnsResolver/libnetd_resolv", "libnetd_resolv.so", "_shared_cfi_apex31")]),
    (r"packages/modules/adb/", [native("packages/modules/adb/adbd", "adbd", "_apex31")]),
    (r"frameworks/opt/telephony/", [jar("frameworks/opt/telephony/telephony-common", "telephony-common")]),
    (r"frameworks/av/media/libmediaplayerservice/",
     [OUT + "frameworks/av/media/libmediaplayerservice/libmediaplayerservice/android_arm_armv8-2a_shared_cfi/"
      "unstripped/libmediaplayerservice.so"]),
    (r"frameworks/native/services/sensorservice/",
     [native("frameworks/native/services/sensorservice/libsensorservice", "libsensorservice.so")]),
    (r"frameworks/native/libs/sensor/", [native("frameworks/native/libs/sensor/libsensor", "libsensor.so")]),
    (r"frameworks/native/libs/binder/", [native("frameworks/native/libs/binder/libbinder", "libbinder.so")]),
    (r"libcore/ojluni/", [jar("libcore/core-oj", "core-oj", "javac", "android_common_apex31")]),
    (r"lineage-sdk/", [jar("lineage-sdk/org.lineageos.platform", "org.lineageos.platform")]),
    (r"device/motorola/cancunf/apps/AppSetup/", [jar("device/motorola/cancunf/apps/AppSetup/AppSetup", "AppSetup")]),
    (r"device/motorola/cancunf/apps/DnsFilter/", [jar("device/motorola/cancunf/apps/DnsFilter/DnsFilter", "DnsFilter")]),
    (r"art/runtime/", [native("art/runtime/libart", "libart.so", "_shared_apex31")]),
    (r"bionic/libc/", [native("bionic/libc/libc", "libc.so")]),
    (r"system/core/init/", [native("system/core/init/init_second_stage", "init", "")]),
    (r"system/netd/", [native("system/netd/server/netd", "netd", "_cfi")]),
    (r"system/vold/", [native("system/vold/vold", "vold", "")]),
    (r"system/update_engine/", [native("system/update_engine/update_engine", "update_engine", "")]),
]
RULES = [(re.compile(p), outs) for p, outs in RULES]

# Files no compile step checks: not worth a "no target" line.
QUIET = re.compile(r"(^|/)(tests?|cts|docs)/|\.(md|txt|png|webp)$|(^|/)OWNERS$")

# An API change shows as one of these in a framework diff, whether or not the
# author remembered core/api/*.txt. That is the case the check exists for.
API_LINE = re.compile(r"^[+-].*(@SystemApi|@TestApi|@FlaggedApi|@hide\b)|^[+-]\s+(public|protected)\s", re.M)
API_PATH = re.compile(FB + r"[a-z-]+/java/android/")


def git(project, *args):
    return subprocess.run(["git", "-C", os.path.join(SRC, project), *args],
                          capture_output=True, text=True, errors="replace")


def projects():
    found = re.findall(r"^\s*\[[\w-]+\]=(\S+)", open(PROJECTS).read(), re.M)
    if not found:
        sys.exit(f"no projects found in {PROJECTS}")
    return found


def heads():
    out = {}
    for p in projects():
        r = git(p, "rev-parse", "--verify", "-q", BRANCH)
        if r.returncode:
            print(f"WARNING: {p} has no branch {BRANCH}; skipped", file=sys.stderr)
            continue
        out[p] = r.stdout.strip()
    return out


def targets_for(files):
    """(targets in table order, changed files no rule covers)."""
    hit = set()
    missed = []
    for f in files:
        rules = [i for i, (p, _) in enumerate(RULES) if p.match(f)]
        hit.update(rules)
        if not rules and not QUIET.search(f):
            missed.append(f)
    return list(dict.fromkeys(o for i in sorted(hit) for o in RULES[i][1])), missed


def base_of(project, state, since):
    if since:
        # The reflog: a rebase or amend since then does not matter.
        r = git(project, "rev-parse", "--verify", "-q", f"{BRANCH}@{{{since}}}")
        return r.stdout.strip() if r.returncode == 0 else None
    return state.get(project)


def plan(since):
    state = {}
    if not since:
        if not os.path.exists(STATE):
            sys.exit(f"no {STATE} yet: pass the start time of the last good build with --since")
        state = json.load(open(STATE))
    files = []
    api = False
    for p, head in heads().items():
        base = base_of(p, state, since)
        if base == head:
            continue
        diff = git(p, "diff", "--name-only", base, head) if base else None
        if diff is None or diff.returncode:
            sys.exit(f"{p}: cannot compare with the last good build ({base or 'unknown commit'})")
        changed = [f"{p}/{f}" for f in diff.stdout.splitlines()]
        print(f"{p}: {len(changed)} files changed", file=sys.stderr)
        files += changed
        surface = [f[len(p) + 1:] for f in changed if API_PATH.match(f)]
        if surface and API_LINE.search(git(p, "diff", "-U0", base, head, "--", *surface).stdout):
            api = True
    targets, missed = targets_for(files)
    if api:
        targets = list(dict.fromkeys(API_CHECKS + targets))
    for f in missed:
        print(f"no preflight target for {f}", file=sys.stderr)
    print("\n".join(targets))


def check():
    known = set()
    # A step's own metrics prove a path even when its output is gone (a failed
    # step deletes it).
    for n in ("", ".0", ".1", ".2", ".3", ".4"):
        path = f"{SRC}/out/siso_metrics{n}.json"
        if os.path.exists(path):
            known.update(re.findall(r'"output":"([^"]+)"', open(path, errors="replace").read()))
    bad = sorted({o for _, outs in RULES for o in outs
                  if o not in known and not os.path.exists(os.path.join(SRC, o))})
    for o in bad:
        print(f"UNKNOWN {o}")
    print(f"{len({o for _, outs in RULES for o in outs})} outputs, {len(bad)} unknown")
    return 1 if bad else 0


def main():
    a = argparse.ArgumentParser()
    a.add_argument("mode", choices=("plan", "record", "check"))
    a.add_argument("--since")
    args = a.parse_args()
    if args.mode == "plan":
        plan(args.since)
    elif args.mode == "record":
        tmp = STATE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(heads(), f, indent=1)
        os.replace(tmp, STATE)
        print(f"recorded in {STATE}")
    else:
        sys.exit(check())


if __name__ == "__main__":
    main()
