# Plan

## Goal

LineageOS 24.0 (Android 17) built for `cancunf`, with:

1. working MediaTek IMS: VoLTE calls and SMS
2. GrapheneOS **GmsCompat**: Google Play as an ordinary sandboxed app with no special privileges
3. as much GrapheneOS hardening as this hardware and firmware allow
4. banking apps without root: Play Integrity support built into the framework

## Why not a GSI

- [groxaxo's port](https://github.com/groxaxo/moto-g54-android17-lineageos24) ran eyzner's LineageOS 24 GSI under DSU. To get there it needed:
  - restored VINTF requirements and a camera SELinux mapping
  - a Trustonic secure-storage relocation
  - a shared-UID allowlist and a patched third-party IMS APK
- IMS did register with voice and SMS capability, but **no call was ever placed**, and mobile data failed.
- Building our own Android 17 GSI would mean porting TrebleDroid to Android 17 first: its newest public branch is `android-16.0`. eyzner's LineageOS 24 GSI is binary-only.
- Meanwhile YAAP and PixelOS maintain **Android 17 (`seventeen`) device trees for cancunf**. They integrate MediaTek's own IMS app properly: `hardware/mediatek` frameworks, mediatek-ims permissions, and `ImsService` patches 0001–0008 including the TelephonyMetrics removal.
- A device build needs none of the GSI workarounds.

## Sources

| What | Where |
|---|---|
| LineageOS | `LineageOS/android` `lineage-24.0`, on top of AOSP `android-17.0.0_r1` |
| Kernel | our build of DragonHeart ([kernel_motorola_cancunf](https://github.com/coffeegrind123/kernel_motorola_cancunf)), as prebuilts in our [`device_motorola_cancunf-kernel`](https://github.com/coffeegrind123/device_motorola_cancunf-kernel), branch `cancunf-lineage24` ([08-kernel.md](08-kernel.md)) |
| Device, vendor, motcamera, `hardware/mediatek`, `sepolicy_vndr`, DisplayFeatures | `yaap/*@seventeen` ([manifest](../build/local_manifests/cancunf.xml)) |
| GmsCompat and hardening | `GrapheneOS/*@17`, also on top of `android-17.0.0_r1` |

The YAAP tree inherits `vendor/yaap/config/common_full_phone.mk`. Phase 1 replaces it with a `lineage_cancunf.mk` on `vendor/lineage/config/common_full_phone.mk`, and audits BoardConfig for YAAP-only variables.

## GrapheneOS port survey

Graphene's own commits on top of `android-17.0.0_r1` on branch `17`. The counts come from blob-less clones with the AOSP tag fetched alongside: [`build/graphene-survey.sh`](../build/graphene-survey.sh).

| Repo | Commits on top of AOSP | Marked `gmscompat:` |
|---|---|---|
| frameworks/base | 538 | 19 (21 mention GMS or Play in total; counted via the GitHub API down to AOSP base `94b4c163`) |
| packages/apps/Settings | 184 | 0 (but "per-app Play Integrity API settings", sandboxed Play links) |
| build | 61 | 4 (GmsCompat app, `gmscompat_lib` signing keys) |
| bionic | 56 | 2 (linker: open zips by fd path) |
| system/sepolicy | 31 | 0 |
| frameworks/opt/telephony | 24 | 3 (SMS OTP broadcasts to GmsCore) |
| packages/modules/Permission | 21 | 2 |
| art | 19 | 3 (DEX from fd, GmsCompatLibrary platform API access) |
| frameworks/native | 18 | 1 |
| libcore | 14 | 4 (Dynamite modules, IoBridge.open hook) |

Plus the app itself, `platform_packages_apps_GmsCompat@17`.

Because both projects share the same AOSP base, most of these should cherry-pick. Conflicts come where LineageOS has changed the same code. Each port is a commit series per repo with original authorship kept.

## Hardening: what ports and what doesn't

**Ports** (framework and userspace):
- GmsCompat
- hardened_malloc
- exec-based app spawning
- Network and Sensors permission toggles
- Storage and Contact Scopes
- PIN scrambling, auto-reboot, Wi-Fi and Bluetooth auto-off
- system-side SELinux hardening
- Vanadium WebView

**hardened_malloc caveat:** Graphene already ships a per-process opt-out (`libc_globals` flag, vendor-process override, extended to static binaries). It disables hardened_malloc for the vendor audio service and the modem platform even on Pixels. Expect MediaTek vendor processes to need the same; find them from tombstones on the phone.

**Doesn't port:**
- **Verified boot with our own keys.** Motorola offers no user-settable root of trust, so the bootloader stays unlocked. This is GrapheneOS's core property, so the result is materially weaker than GrapheneOS.
- **MTE.** The Cortex-A78/A55 cores lack it.
- **Secure-element features.** They depend on the Pixel Titan chip.
- **GrapheneOS's kernel patches as-is.** They target Pixel 6.1/6.18. Phase 9 backports what applies to our own 5.10 kernel.
- **Modem, TEE and firmware updates.** Only Motorola can provide those.

## Phase 3: framework hardening, sorted

Surveyed 2026-12-06: GrapheneOS's own commits on `android-17.0.0_r1` in 32 repos (the 10 in the table above, plus `system/core`, `system/zygote`, `system/logging`, `system/vold`, `system/netd`, `system/extras`, `system/fs/fs_mgr`, `external/selinux`, `frameworks/av`, the Connectivity, NetworkStack, DnsResolver, Wifi, Bluetooth, adb and Nfc modules, MediaProvider, ContactsProvider, DownloadProvider, `packages/services/Telephony` and DocumentsUI; [`build/graphene-survey.sh`](../build/graphene-survey.sh)). GrapheneOS carries its own commits in 149 projects; the others are its apps, Pixel device and kernel repos, and build tooling.

**Measured, not matched by title.** Our ROM tree is a shallow clone, and upstream fixes reach it in other forms, so each commit was fetched as a patch and checked against our tree by content ([`build/graphene-present.py`](../build/graphene-present.py)): the share of its added lines that are in the target file, and the share of its removed lines still there. Controls: two commits we ported score 100% with nothing left to remove; auto-reboot (not ported) scores 4%. Of 1,075 commits not in our port, **196 are already in our tree**, almost all of them Google's own security fixes, which LineageOS merged with the 2026-11-01 security patch level. Every Google fix that didn't score as present was read by hand against our tree: all are in it except the window manager one in A.

**A. Security fixes missing from our tree.** One build each, or a few per build when they touch the same area.
- **Window manager PID/UID mixup** (`ef402132a8`): **done (build 52)**, see [A1](#a1-2026-12-06-window-manager-piduid-mixup) below.
- **VPN lockdown leaks:** DNS leak when the VPN is down (netd `82da9204`), `SO_BINDTODEVICE` for apps under lockdown (`4cf9ccdf76`), `NsdService` connections (`ce1d010c49`), multicast (`67a5069ac0`, netd `dcef5ccb`), the `CLOSE_QUIC_CONNECTION` optimisation that bypasses the VPN (`d9ec5b946f`). **Done (build 54)**, see [VPN lockdown leaks](#vpn-lockdown-leaks-2026-12-06-build-54) below.
- **GrapheneOS fixes of upstream bugs:** `RecoverySystem.verifyPackage` (`69964de0a1`), the synthetic password protector ID collision check (`b2ccec0ad4`), a use-after-free in `PipTouchHandler` (`00b2ff99f2`), the password-metrics feature check (`8c796aab7e`), a calling-UID filter meant for instant apps (`22bb7f36b4`), `MATCH_ARCHIVED_PACKAGES` handling (`73614ac321`), the adb epoll fix (`4d73d56b`), strict SQL checks in ContactsProvider for every targetSdk (`c4129a1c`), APN read permission for every targetSdk (`1c8d5dc006`). **Done (build 55)**, see [GrapheneOS fixes of upstream bugs](#grapheneos-fixes-of-upstream-bugs-2026-12-07-build-55) below.
- Found while checking, not fixed anywhere yet: Android 17's `WindowState.setHiddenWhileLockedByAppLock()` has the sub-window bug that `dd49054ebe` fixed in `setHiddenWhileSuspended()` (it checks `mAttrs.type`, not the base type). It is behind the `appLockCore` flag, which is off.

**B. Self-contained hardening, no settings UI.** One feature per build.
1. **bionic, stack and thread layout:** guard pages between static TLS and the stack (`4aefb578a`), `pthread_internal_t` behind a guard page (`369305a66`), secondary stack randomisation (`ff25c2716`), 8 MiB default thread stacks on 64-bit (`d4cf925cb`), a better `pthread_attr` junk fill (`a613f9531`). **Done (build 57)**, see [B1](#b1-bionic-stack-and-thread-layout-2026-12-07-build-57) below.
2. **bionic, libc internals:** `__stack_chk_guard` read-only at runtime (`73467ccbb`), zeroed leading canary byte on 64-bit (`4eab7fcea`), XOR-mangled thread-local destructors (`69a6ac460`), `pthread_atfork` handlers in mmap'd, write-protected memory (`5e9626d25`, `123a997e0`), blocking `getrandom` with no urandom fallback (`c77a9aa83`), a real `explicit_bzero` (`e16c6cef0`). **Done (build 58)**, see [B2](#b2-bionic-libc-internals-2026-12-08-build-58) below.
3. **bionic, no `brk`/`sbrk`** (`6eba97552`): stubs that fail. Check vendor binaries first. **Done (build 59)**, see [B3](#b3-bionic-no-brksbrk-2026-12-12-build-59) below.
4. **Kernel mitigations set at boot** (`system/core` `9c80b632e`, `3e94915ce`, `d77429885`; sepolicy `70e70a99e`): `protected_symlinks`/`hardlinks`, `protected_fifos`/`regular`, tighter mount permissions. **Done (build 60)**, see [B4](#b4-kernel-mitigations-set-at-boot-2026-12-12-build-60) below.
5. **SELinux:** no `execmem` for the zygote (`f54b2a7ff`), no `system_server_startup` domain (`964dea0a3`). **Done: `f54b2a7ff` in build 61, `964dea0a3` with GrapheneOS's JIT-off series in build 66**, see [B5](#b5-selinux-no-execmem-for-the-zygotes-2026-12-13-build-61) and [B5b](#b5b-art-jit-off-then-no-system_server_startup-domain-2026-12-14-build-66) below.
6. **Package and install policy:** no instant apps (`95c91062dd`, `fd7b6f613f`, `4da0677884`), no APEX installs on user builds (`08bf41150e`), no adoptable storage (`f2da58ac5d`, vold `f51adc0`), fs-verity and boot-time checks for system package updates (`4c1074e998`, `52a602f010`, `a0f5e8629f`, `b2694253a3`), no pre-approved PackageInstaller sessions (`9533d6788f`), app visibility filtering can't be turned off (`74da4841bc`), the install confirmation can't be dismissed by a tap outside (`53f67148b8`). **Done (build 62)**, see [B6](#b6-package-and-install-policy-2026-12-13-build-62) below.
7. **Users and lock screen:** user IDs never recycled (`e26ffb9c81`), no "add users when locked" (`50e29c78c2`), biometric lockouts permanent until the PIN (`d5fa5efe26`, `4d07ea5dbe`), maximum password length 128 (`e0db6b0e3c`), secrets hidden on the lock screen by default (`95bab9ddc6`), garbage collection after locking (`39b7f08b53`). **Done (build 63)**, see [B7](#b7-users-and-lock-screen-2026-12-13-build-63) below. (This list first also cited `3dcd551918` for the lock screen; that commit is a Vanadium package workaround and isn't part of this item.)
8. **Privacy defaults:** `Build.SERIAL` always `UNKNOWN` (`1f613a1092`), no build fingerprint in screenshot EXIF (`fd4e55e418`), no IMSI or phone number to SUPL servers (`bd75ca83e6`), no automatic location grant to browsers (`a29a80b980`, Permission `638eea6b0`), no DHCP hostname by default (Wifi `7ffb1ae38a`), no unprivileged hardware keepalives (`8bb84f6b32`, Connectivity `6ab5be47d4`). **Done (build 64)**, see [B8](#b8-privacy-defaults-2026-12-13-build-64) below.
9. **Dialog and caller checks:** delayed Allow buttons in the USB debugging, runtime permission and device admin dialogs (`f9fc573b18`, Permission `f51d118d6`, Settings `a417bd02356`), custom activity animations restricted for third-party apps (`a5e27aed8f`), camera extensions must be a system app (`966ef49ff8`), telephony ignores non-system service packages (`659dca558c`, `830a7630a5`, `0b6797b4f0`, `e9c6f7e5fc`), `persist.adb.tls_server.enable` not persistent (`9ccf5708b`). **Done (build 65) except `9ccf5708b`, held until the reboot-heavy work is done**, see [B9](#b9-dialog-and-caller-checks-2026-12-14-build-65) below.

**C. Features with a settings screen.** A commit series each (framework, Settings, sepolicy), one per build.
- Auto-reboot after a set time locked (`404b6c1cae`, `system/core` `64779a076`, Settings `b6d2fa09d48`, sepolicy `f508ea338`, `8cb8bfaea`). **Done (build 67)**, see [C1](#c1-auto-reboot-2026-12-19-build-67) below.
- PIN scrambling for the lock screen and the SIM PIN (`957ee14fb2`, `ae1517bff4`, Settings `a45240409bf`, `579ff846998`, `9c006fa892b`).
- Wi-Fi, Bluetooth and NFC auto-off (`1923dafdd9`, `58580772bb`, Nfc `13451ce30`, `072e904b9`). **Done (build 70), the Wi-Fi timer not yet tested**, see [C3](#c3-wi-fi-bluetooth-and-nfc-auto-off-2026-12-21-build-70) below.
- NFC off and secure NFC on by default (Nfc `44399951a`, `b5a7627ba`). **Done (build 70)**, with [C3](#c3-wi-fi-bluetooth-and-nfc-auto-off-2026-12-21-build-70).
- Lock screen camera toggle (`4ce4118bc1`, `a2738a7f8c`); Quick Settings tiles that need an unlock (`ec4e25a587`, `c918191d61`).
- **Network permission and Sensors permission.** **Ported, waiting for build 71**, see [C4](#c4-network-and-sensors-permissions-2026-12-24-build-71) below. Kernel side of Network, still to do: phase 9 list C, the "paranoid" socket check.
- **Storage Scopes and Contact Scopes:** the framework infrastructure is in our port; still to do: MediaProvider `72492da1c`, ContactsProvider (`3f50c76d` and fixes), DocumentsUI, Telephony stubs, and the Permission UIs (`a3099f296`, `8362f4dd4`).
- Secure paste: per-app clipboard access (`96d35a691c` and 10 more, Settings UI).
- **Per-app exploit protection:** native debugging (`1c765cc996`), dynamic code loading from memory and storage (`873bb19fde`, art `2fd67903f1`, `7fe16a53d2`, libcore `794d320080d`), and the SELinux flags that carry them to the kernel (`1e74002b21`, `system/zygote` `3276f78`, `0567311`, `external/selinux` `2ce3a318`, logd forwarding `e0d5befb`, `7b755a0e`). Kernel side: phase 9 list C, `tsec_flags`.
- USB-C port security (`eab688d717`, Settings `0908f930d8d`, sepolicy `1d4a0affc`, `d2ee58503`, `system/core` `03542b736`). Kernel side: phase 9 list C, `deny_new_usb`. **First check** whether this phone's MediaTek USB HAL can turn data off; GrapheneOS drives the Pixel HAL.
- Duress PIN that wipes the phone (`0170b3e9d9`, `fc9b3fafa5`, vold `6195d6d`, `a47ab7c`, `6c67208`, `c11232a`). **First check** whether it works without Weaver on our Trustonic gatekeeper.
- Fingerprint plus PIN unlock (`fbf98d9cc3`, `f41c1edd6a`, `c7e12ba2c8`, `0f024b8c0c`, Settings).
- Connectivity checks setting (`b84afb5d5d` and the NetworkStack, DnsResolver and Connectivity commits), time from an HTTPS header in place of NTP (`efeef188c6`, `0a129bd99c`), per-connection MAC randomisation (Wifi `9390a453f1`, Settings `a13da537b4f`), Certificate Transparency list downloads (Connectivity `e77de9b029`).

**D. Larger runtime changes.** Each needs compatibility and cost measurements on this phone.
- **hardened_malloc:** the `external/hardened_malloc` repo, bionic's integration (Scudo stays for 32-bit, `9704800fc`), the runtime and per-program opt-outs (`e219d5e91`, `45c132b7d`, `f4c2aaec6`, `737a3a455`, `72978e793`, `3840af75d`), the init `disable_hardened_malloc` service option (`923c7d86c`), `max_map_count` (`e015be54b`). MediaTek vendor daemons will need opt-outs: find them from tombstones on a test build. The ArcSoft camera blob already needed device patches for buffer overreads.
- **Exec spawning:** apps started by exec rather than forked from the zygote, so each gets fresh ASLR and stack canaries (`c74617c8e9`, `63af4a7594`, `9c2f1182e9`, `1b2c8fa18c`, `04f0fb83b4`, `25729de9f4`, `system/zygote` `a741981`, `2773882`, `98a7856`, libcore `4d9d47d06e8`, `5968802e15a`). Costs app start time and memory; measure both.

**E. Skip.**
- Memory tagging, everything about it: these cores lack MTE.
- Pixel-only: battery and charging, Comfort View, side fingerprint, Exynos, goodix and Broadcom crash filters, Pixel camera services, EdgeTPU, Google eSIM, the prototype-Pixel warning, modem opt-outs, high EMF mode, Android Auto permissions.
- GrapheneOS apps, branding and build tooling: Vanadium switch, Camera, Info, App Store, Auditor, SetupWizard2, boot logo, adevtool and factory images, aapt2 additions, tests. Vanadium as the WebView is a separate decision.
- Launcher3 (we ship LineageOS's launcher), Seedvault, TalkBack defaults, Cloudflare DNS and connectivity-check server defaults (we keep LineageOS's).

**Order:** A first (window manager, VPN leaks, upstream bug fixes), then B in the order listed, then C (auto-reboot, PIN scrambling and the auto-off timers first; the Network and Sensors permissions next; exploit protection, USB-C and duress after their kernel or hardware checks), then D. Each feature: port, build, sign, install, the feature's own proof on the phone, publish.

### A1 (2026-12-06): window manager PID/UID mixup

- **Patch:** `patches/frameworks_base/0080` (GrapheneOS `ef402132a8`, unchanged). Build 52 (`1796547541`).
- **The bug:** `WindowManagerService.sanitizePrivateFlags()` called `hasPermission(perm, callingUid, callingPid)`, but `hasPermission` takes `(perm, pid, uid)`. It decides whether a window may add `PRIVATE_FLAG_TRUSTED_OVERLAY` or `PRIVATE_FLAG_IS_ROUNDED_CORNERS_OVERLAY` (needs `INTERNAL_SYSTEM_WINDOW`) or `PRIVATE_FLAG_INTERCEPT_GLOBAL_DRAG_AND_DROP` (needs `MANAGE_ACTIVITY_TASKS`) on relayout.
- **Worse than the survey thought.** No PID race is needed. When a window changes only its attributes, `ViewRootImpl` sends them with `relayoutAsync`, a `oneway` binder call, and for oneway calls `Binder.getCallingPid()` is 0. The swapped check then asks about **uid 0, root, and is granted**. So any app could add all three flags to its own window with `Window.setAttributes()`.
- **What the flags give:** `INTERCEPT_GLOBAL_DRAG_AND_DROP` is read straight from the window's attributes by `DragState.targetInterceptsGlobalDrag()`, with no other check. `IS_ROUNDED_CORNERS_OVERLAY` makes a window's surface `SKIP_SCREENSHOT` when it is created. `TRUSTED_OVERLAY`'s input trust has a second check (`WindowState.isWindowTrustedOverlay()` also needs the session's `mCanAddInternalSystemWindow`, checked correctly when the session opens), so that flag alone did not make an app's window a trusted overlay.
- **Proof:** `lineage-build/port/wmflagcheck.sh`, using a test app (`port/wmflagcheck/apk/`, signed with AOSP's public testkey, so it holds no signature permission). Its activity window starts without `TRUSTED_OVERLAY`, then asks for it through `Window.setAttributes()`. The app also logs `checkPermission(INTERNAL_SYSTEM_WINDOW)` with its real PID and UID in both orders: denied both ways on both builds, so a kept flag can only come from the PID 0 path.
  - Build 51 (`1796509145`, unfixed): WMS's copy of the window gains `TRUSTED_OVERLAY`, no warning.
  - Build 52: the flag is stripped, and WMS logs "Removing PRIVATE_FLAG_IS_ROUNDED_CORNERS_OVERLAY or PRIVATE_FLAG_TRUSTED_OVERLAY ... because it doesn't have INTERNAL_SYSTEM_WINDOW permission".
- A first attempt ran the test from `app_process` as shell. Android 17's `WindowManagerService.openSession()` refuses a process ActivityManager doesn't know ("Unknown pid"), so the test has to be an app. A copy signed with our platform key was not granted `INTERNAL_SYSTEM_WINDOW` either when installed as a user app, so it was no help as a positive control.
- **Checks on build 52:** `kcheck.sh` clean (no kernel reports, no crashes, camera, modem, Wi-Fi, fingerprint, Bluetooth), lockdown `[confidentiality]`, the GmsCompat process running. Build 51 ran 10.9 h before the update with nothing in its kernel log or crash buffer.
- **Not caused by this change, seen on build 52's second (plain) boot:** the `system_server` abort in `StorageManagerService.isHevcDecoderSupported()` first seen on build 36 (docs/08 "Hardening 7"): `IllegalArgumentException: lower must be less than or equal to upper` at `MediaCodecInfo.java:3531`, the `block-count` intersect in `VideoCapabilities` parsing, 30 s into `system_server`. The runtime restarted, Bluetooth's restart then aborted in HCI init (`hci_backend_aidl.cc:43`), and the boot completed. So it is intermittent, not first-boot-only. `new MediaCodecList()` parses the capabilities of every codec, so it may be any video codec, not an HEVC one; both HEVC decoders' XML ranges are consistent. The bad range most likely comes from what a codec component reports while it is still starting. Tombstones 12 (`system_server`) and 13 (Bluetooth), copies in `lineage-build/port/b52-crash/`. **Fixed in build 53**, see below.

### Boot-time codec abort (2026-12-06): fixed in build 53

- **Patch:** `patches/frameworks_base/0081` (ours). Build 53 (`1796555799`).
- **The crash:** building the codec list, `VideoCapabilities` intersects the XML `block-count` range with the range derived from the profile levels the codec reported. On some boots the two don't overlap, `Range.intersect()` throws, and the exception reaches `MediaCodecList`'s native caller as a pending exception, which aborts the process. In `system_server` that happens about 30 s in, from `StorageManagerService.isHevcDecoderSupported()`: the runtime restarts, and Bluetooth's restart then aborts in HCI init. `new MediaCodecList()` parses every codec, so the culprit can be any video codec. Every XML lower bound is 1, so on those boots the level-derived range must be empty: most likely a codec component reporting odd profile levels while it is still starting.
- **The fix:** the parse is caught per codec. The process logs the inputs (MIME type, level-derived limits, reported profile levels, the codec's info map) and keeps only the level-derived limits, the same catch-log-ignore the surrounding code already does for frame-rate and bitrate ranges.
- **Proof:** `lineage-build/port/codecboot.sh N DIR` reboots N times and reads each boot's crash buffer.
  - Build 52: **1 abort in 15 boots** (plus build 36's first boot and build 52's second).
  - Build 53: **0 in 75 boots**. At build 52's rate the chance of that is about 0.6%.
- **Not yet known:** which codec, and with what levels. The log line never showed up in the loop, but that proves nothing: the 256 KiB main buffer wraps before the script reads it, and `persist.logd.size.main` isn't honoured. Persistent logging (`logpersist.start --buffer=main`) is now on, so the next time it fires in normal use the line is in `/data/misc/logd/` (root): `grep "Ignoring XML video limits" /data/misc/logd/logcat*`.

### VPN lockdown leaks (2026-12-06, build 54)

**Status: done (build 54, `1796574365`).**

- **Patches:**

  | Tree | Patches | GrapheneOS commits |
  |---|---|---|
  | frameworks/base | 0082 | `e6d93e0397` (`ConnectivityUtil`, a module-lib API the Connectivity module calls) |
  | `system/netd` (new to `apply-patches.sh`) | 0001, 0002 | `dcef5ccb`, `d57ea8dc`: the multicast firewall (`mfw_*` iptables chains on `tun+`) |
  | `system/netd` | 0003 | `82da9204`: DNS marks under lockdown with the VPN down. Only the first hunk; the second is in LineageOS as `fb7e470` |
  | Connectivity | 0005 | `80cf200e43`: the stub NSD connector |
  | Connectivity | 0006 | `67a5069ac0`: multicast drop and refused group joins under lockdown |
  | Connectivity | 0007 | `4cf9ccdf76`: `SO_BINDTODEVICE` refused for regular apps under lockdown |
  | Connectivity | 0008 | `d9ec5b946f`: QUIC close off, adapted. LineageOS `7c04d86653` only defaults it off; this hard-codes it |
  | Connectivity | 0009 | `ce1d010c49`: NSD refused under lockdown, adapted: we lack GrapheneOS's network-permission constructor branch |

  All three repos replay cleanly from the manifest base.
- **Checked for this kernel:** the new BPF code calls `bpf_get_current_uid_gid` from the cgroup setsockopt program, which 5.10 allows there (`cgroup_base_func_proto`) and lockdown does not restrict. Our tree defines the setsockopt program for 5.10. The rest is `skb_load_bytes` and map lookups.
- **Proof:** `lineage-build/port/vpncheck.sh` with two test apps (`port/vpncheck/`).
  - `vpntest` is a black-hole `VpnService` made the always-on VPN with lockdown, through secure settings and a reboot (there is no shell command for it).
  - `vpnprobe` is a regular app. With the VPN up and with it down, it tries: `getaddrinfo` of a never-cached name, multicast joins of unused groups, a DNS query over a socket with `SO_BINDTODEVICE wlan0` to the Wi-Fi network's DNS server, the same query without it, and NSD discovery.
  - `tcpdump` on `wlan0` records what left the phone.
- **Build 53, unfixed control** (`vpncheck-b53-{up,down}.txt`). Three leaks onto Wi-Fi, with the VPN up and with it down:

  | Probe | Result on build 53 |
  |---|---|
  | `SO_BINDTODEVICE` | Allowed. The query went to the router's DNS server on `wlan0`, and the answer came back on the wire. |
  | Multicast join | Allowed. IGMPv3 and MLDv2 reports were sent. |
  | NSD discovery | Started. mDNS queries were sent. |
  | Plain UDP (control) | Blocked: no reply with the VPN up, `EACCES` with it down. |
  | `getaddrinfo` | Failed, and no query left the phone. Android 17's resolver already blocks this path, so `82da9204` is defence in depth here. |
- **Build 54, fixed** (`vpncheck-b54-{up,down}.txt`). Every leak is closed, with the VPN up and with it down:

  | Probe | Result on build 54 |
  |---|---|
  | Multicast joins (IPv4, IPv6) | Refused (`EPERM`). |
  | `SO_BINDTODEVICE` | Refused (`EPERM`). |
  | NSD discovery | Fails to start. |
  | Plain UDP, `getaddrinfo` | Blocked, as on build 53. |

  With the probe running, nothing but the control ping left on `wlan0`.
- **Capture control:** during each capture, root (exempt from lockdown) pings the Wi-Fi DNS server, and that ping has to appear in it. The first build 54 "down" captures were empty without it: tcpdump's output buffer never reached the file before the capture was killed. `tcpdump -l` fixed that. Build 53's captures had flushed, so its leak findings stand.
- **On the phone:**
  - netd running; the `setsockopt` and `getsockopt` BPF programs loaded, so the 5.10 verifier accepted the new code;
  - the `mfw_*` chains installed and hooked into `INPUT`, `FORWARD` and `OUTPUT`;
  - `kcheck.sh` clean (no kernel reports, no crashes, Wi-Fi, 3 cameras, modem, fingerprint, Bluetooth), lockdown `[confidentiality]`, GmsCompat running.
- adb over Wi-Fi dropped once in each "down" run on both builds and came back with `adb connect` to the port from `adb mdns services`. The scripts now match the phone under that `IP:port` name too.

### GrapheneOS fixes of upstream bugs (2026-12-07, build 55)

**Status: done (build 55, `1796630466`).** This completes list A.

- **Patches** (authorship kept; every one was checked absent from our tree by content first):

  | Tree | Patch | GrapheneOS commit | Fix |
  |---|---|---|---|
  | frameworks/base | 0083 | `69964de0a1` | `RecoverySystem.verifyPackage` accepted a signature block with several certificates or `SignedData` entries and checked only the first. Not directly exploitable (update_engine verifies again, with downgrade protection), but the first layer should hold on its own |
  | frameworks/base | 0084 | `00b2ff99f2` | PiP (`pip2`, which is on here): `PipTouchState` kept the `MotionEvent` object, which the input system recycles, and read it later. It now keeps only the event's source |
  | frameworks/base | 0085 | `8c796aab7e` | `DevicePolicyManagerService.getPasswordMinimumMetricsUnchecked` built the "no device admin feature" result and dropped it instead of returning it |
  | frameworks/base | 0086 | `22bb7f36b4` | activity resolution no longer applies a calling-UID filter meant for instant apps; the only setter passed the target's UID, or 0 (system) for the resolver |
  | frameworks/base | 0087 | `73614ac321` | `getPackageUid` with `MATCH_ARCHIVED_PACKAGES` returned a UID for a package that is neither installed nor archived for the user. That let an unprivileged installer install a package without confirmation if it had installed it in another user |
  | frameworks/base | 0088 | `1c8d5dc006` | APN read permission for every targetSdk |
  | frameworks/base | 0089 | `b2ccec0ad4` | synthetic password protector IDs: the collision check never looked at existing protectors. Adapted: our tree lacks GrapheneOS's `LockDomain` parameter, so one hunk's context differs |
  | `packages/modules/adb` (new to `apply-patches.sh`) | 0001 | `4d73d56b` | adbd: remove a JDWP connection's fd from epoll before handing it to the callback, which may close it first (adbd aborted with `EBADF`; GrapheneOS os-issue-tracker#2724) |
  | `packages/providers/ContactsProvider` (new to `apply-patches.sh`) | 0001 | `c4129a1c` | strict SQL checks for every targetSdk |

  All three repos replay cleanly from the manifest base.
- **Behaviour proof** for the two that drop a targetSdk gate: `lineage-build/port/listacheck.sh` with two test apps (`port/listacheck/`).
  - The test app targets SDK 29 and holds no permissions.
  - A helper app holding `READ_CONTACTS` grants it read access to one throwaway contact. The grant can't come from the shell: grants issued through `am` come from `system_server`, and `UriGrantsManagerService` refuses those.
  - **APN:** the test app queries `telephony/carriers` for the `apn` column only.
  - **Contacts:** it queries the granted contact with a subquery in the selection, `_id IN (SELECT _id)`. A subquery can read past the provider's own WHERE clause. A function in the projection is no test: ContactsProvider's `SqlChecker` refuses that on every targetSdk.

  | | Build 54 (`listacheck-b54.txt`) | Build 55 (`listacheck-b55.txt`) |
  |---|---|---|
  | `platform_compat` | `enableSinceTargetSdk=30` (APN), `=37` (contacts) | no targetSdk gate on either |
  | APN query | allowed: all 6,722 APN rows | `SecurityException: No permission to access APN settings` |
  | Contacts subquery | allowed, runs | `IllegalArgumentException: Invalid token SELECT` |
  | Contacts plain query (control) | allowed | allowed |

  The ContactsProvider aconfig flag `enforce_strict_sql_checks` is on, so the compat gate was the only thing in the way.
- **Code proof** for the six with no clean trigger on a phone (races, a use-after-free, an internal collision, a malformed signature): `lineage-build/port/listacode.sh <build id> <tag>` decompiles the build's signed target_files (framework.jar, services.jar, SystemUI.apk) with baksmali and checks each method. Build 54 is the control (`listacode-b54.txt`), build 55 the result (`listacode-b55.txt`):

  | Patch | Build 54 | Build 55 |
  |---|---|---|
  | 0083 | no "multiple certificates" / "multiple signedData" checks | both present |
  | 0084 | field `mLatestMotionEvent:MotionEvent`, stored by `onTouchEvent`, read by two `PipTouchHandler` lambdas | field `mLatestMotionEventSource:I` only (R8 inlined the getter) |
  | 0085 | `new PasswordMetrics(-1)` built, then falls through | `return-object` of it |
  | 0086 | `setFilterCallingUid` present, 8 field accesses | setter gone; the field keeps its `USER_NULL` default, and its 5 remaining reads go to a function that now ignores it |
  | 0087 | no `getArchiveState` check | present |
  | 0089 | `static generateProtectorId()J` | `synchronized generateProtectorId(I)J`, `mGeneratedProtectorIds`, existing protectors listed |

  adb 0001 is native code with no string change: its proof is the source and the replay. This phone has no adbd JDWP abort on record.
- **Build:** this one recompiled SystemUI (kotlinc with an 8 GB heap) next to metalava and R8. At `JOBS=3` and at `JOBS=2` those ran together, overflowed the 7.5 GiB cap into zram, and the VM guard killed the build twice with no action finished. `JOBS=1` built it in 55 minutes. Use `JOBS=1` for a change that touches SystemUI.
- **On the phone:** booted in 71 s; `kcheck.sh` clean (no kernel reports, no crashes, Wi-Fi, 3 cameras, modem, fingerprint, Bluetooth); lockdown `[confidentiality]`; GmsCompat running.

### B1: bionic stack and thread layout (2026-12-07, build 57)

**Status: done (build 57, `1796652290`).**

- **Patches** (`patches/bionic`; authorship kept, each checked absent by content first; all apply and replay cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | 0002 | `4aefb578a` | a guard page between the stack and static TLS (they used to share one read-write mapping) |
  | 0003 | `369305a66` | `pthread_internal_t` moves off the top of the stack into its own page(s) beside static TLS, behind that guard |
  | 0004 | `ff25c2716` | the guard becomes a random gap of 1 page up to half the stack size (64-bit), and the stack top gets a random offset of up to `sizeof(pthread_internal_t)` |
  | 0005 | `d4cf925cb` | default thread stack 8 MiB minus the signal stack on 64-bit (was 1 MiB minus it); `MAP_NORESERVE`, so only touched pages cost memory |
  | 0006 | `a613f9531` | `pthread_attr_destroy` fills with `0xdf` (was `0x42`, a plausible small value) |
  | 0007 | ours | see "Build 56 did not boot" below |

- **Build 56 did not boot** (`1796643244`, 0002-0006 only). The phone fell back to build 55 after 143 s. Nothing reached logd, pstore was empty, and the preloader record ends at the switch to `_b`. Cause: 0004 calls `arc4random_uniform()` in `__allocate_thread_mapping()`, which also runs before `main()` for the main thread, in every process, first-stage init included. This phone has nothing to seed the CRNG before init: no `rng` CPU feature (no RNDR) and no `/chosen/rng-seed` from the bootloader (only `kaslr-seed`). So `getrandom(GRND_NONBLOCK)` has no entropy yet, `/dev/urandom` doesn't exist yet, and `arc4random` aborts init, which panics the kernel. Our bionic already documents this failure in `private/bionic_arc4random.h`. Pixels get an `rng-seed` from their bootloader, and GrapheneOS's `getentropy` blocks (`c77a9aa83`, list B2), so GrapheneOS never meets it.
  - **Fix (0007):** use `__libc_arc4random_uniform_or_zero()`, which bionic already uses for the shadow call stack offset for the same reason. It is `arc4random_uniform()` in every process except first-stage init before the CRNG is ready; there it returns 0, which gives the one guard page the code already enforces and no top offset. Build 57 (0002-0007) booted in 51 s. 0007 is the only change between the two builds, which confirms the cause.
  - **Porting rule:** any GrapheneOS change that draws randomness on a path that runs before `main()` (libc init, the linker, static init) needs the same check here. Pixels always have a bootloader seed; this phone has none. B2's blocking `getrandom` (`c77a9aa83`) needs the same look: it would make first-stage init wait for the CRNG.
- **Proof:** `lineage-build/port/stackcheck.sh TAG [RUNS]` runs `port/stackcheck/stackcheck` (C, built with the NDK in a capped container by `stackcheck/build.sh`; dynamically linked, so it measures the phone's own `libc.so`). For four threads per run it reads `pthread_getattr_np`, `pthread_self()`, a static-TLS variable and `/proc/self/maps`. A forked child's thread then reads upward from its stack one byte per page until it reaches its own `pthread_internal_t`, as a linear overflow would. 5 runs each; build 55 is the control:

  | | Build 55 (`stackcheck-b55.txt`) | Build 57 (`stackcheck-b57.txt`) |
  |---|---|---|
  | default stack size | 1,015,808 | 8,355,840 |
  | `pthread_internal_t` | at the stack top, in the stack's mapping | in its own mapping, above a `---p` gap |
  | gap above the stack | none | 84 KiB to 3.75 MiB: 20 different values in 20 threads |
  | first frame to stack mapping end | 13,460 bytes, every thread | 340 to 852 bytes, varies per thread |
  | static TLS | 960 bytes above the stack top, same mapping | separate mapping, behind the gap |
  | `pthread_attr_destroy` fill | `0x42` | `0xdf` |
  | upward walk from the stack | reaches `pthread_internal_t`, no fault | `SIGSEGV` (`SEGV_ACCERR`) in the gap |

- **Build:** a bionic change, ~40,000 actions, but ccache kept it short; `JOBS=3` had one memory-stall line during packaging and no kill.
- **On the phone:** `kcheck.sh` clean (same modules, Wi-Fi, 3 cameras, modem, fingerprint with 0 HAL deaths, Bluetooth); the camera opened in photo and video mode; the only crashes since boot are the proof's own probes; lockdown `[confidentiality]`; GmsCompat running. No vendor blob depended on the old layout.

### B2: bionic libc internals (2026-12-08, build 58)

**Status: done (build 58, `1796736950`).**

- **Patches** (`patches/bionic`; authorship kept, each checked absent by content first; all apply and replay cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | 0008 | `73467ccbb` | `__stack_chk_guard` gets a page of its own, made read-only after `android_reset_stack_guards()` (which the zygote calls in every app) |
  | 0009 | `4eab7fcea` | on 64-bit the canary's leading byte is zero, so a string overflow that copies up to a NUL can't write the whole canary (56 random bits left) |
  | 0010 | `69a6ac460` | thread-local destructor pointers are stored XOR-ed with a per-process random cookie |
  | 0011 | `5e9626d25` | `pthread_atfork` handlers move from the heap to their own `mmap`'d pages, named `atfork handlers` |
  | 0012 | `123a997e0` | those pages are read-only except while a handler is being added or removed |
  | 0013 | `c77a9aa83` | `getentropy` calls `getrandom` without `GRND_NONBLOCK` and drops the `/dev/urandom` fallback (that fallback could return unseeded bytes) |
  | 0014 | `e16c6cef0` | `explicit_bzero` becomes an exported libc function, declared in `string.h` |
  | 0015 | ours | see "Randomness before `main()`" below |
  | `prebuilts_abi-dumps_vndk` 0001 | ours | see "Build" below |

- **Randomness before `main()` (0015).** 0010 draws its cookie with `arc4random_buf()` in `__libc_init_globals()`, which runs before `main()` in every process, first-stage init included. On this phone that aborts init, as 0004 did in build 56 (see B1). `__libc_arc4random_buf_or_die()` can't stand in: its 16 `AT_RANDOM` bytes are already taken by the stack guard and the setjmp cookie. 0015 draws the cookie only when `__libc_arc4random_ready()` is true, which is every process except first-stage init before the CRNG is ready. There the cookie stays zero, so that one process keeps unmangled pointers, as before. The other patches draw nothing new before `main()`: 0008 and 0009 keep using the existing `_or_die` call for the guard, and 0013 changes only `getentropy`, which the early-safe helpers never reach before the CRNG is ready (they check with a non-blocking `getrandom` first).
- **Blocking `getentropy` and boot time (0013).** On a Pixel the bootloader seeds the CRNG, so blocking costs nothing. This phone has no seed and no RNDR, so anything in first-stage init that asks for randomness after `main()` now waits for the CRNG instead of reading `/dev/urandom` before it's seeded. Measured with `/proc/bootprof` (`Kernel_init_done` to `INIT:early-init`, first-stage init's share of the boot), `port/bootbench.sh`:

  | | Build 57 (`bootbench-b57.txt`) | Build 58 (`bootbench-b58.txt` + first boot) |
  |---|---|---|
  | first-stage init | 1,439 / 1,448 / 1,471 ms | 1,462 / 1,469 / 1,575 / 1,598 ms |
  | reboot to `sys.boot_completed` | 50.1 / 67.5 / 93.0 s | 50.4 / 51.6 / 103.0 s |

  No wait shows up: two of four build 58 boots fall inside build 57's range, the other two are 100-130 ms longer, and the whole-boot times overlap.
- **Build:** 0014 edits `string.h`, which nearly every C and C++ file includes, so this was a near-full rebuild (about 186,000 actions, ccache missing on almost all of them), not B1's 40,000. At `JOBS=3` it ran at about 5,000 actions an hour; `JOBS=6` with a 10 GB cap ran at about 17,000 and compiled everything in 4 h. Two whole-VM crashes interrupted it (a docker bus error, with Windows at 0.4 GB of free RAM and the WSL VM holding 18.7 GB, mostly page cache); the second left Docker's data disk empty. [`build/cachedrop.sh`](../build/cachedrop.sh) now drops the VM's page cache during a build whenever the VM's free memory falls below 3 GB.
  - The finished build failed two steps: the libc LLNDK ABI check (`libc.so.llndk.abidiff`, arm and arm64) reports the new `explicit_bzero` as an extension and wants the reference dumps updated. GrapheneOS does the same in its abi-dumps repo ("update libc ABI"). `patches/prebuilts_abi-dumps_vndk/0001` (a new project in `apply-patches.sh`) adds only the two `explicit_bzero` entries to `prebuilts/abi-dumps/vndk/202604/64/{arm64,arm_arm64}/source-based/libc.so.lsdump`. A whole-file copy from our build would also have changed about 300 unrelated lines, because AOSP's references come from a generic `armv8-a` build and ours is cortex-a76. Both checks pass with the new references and fail with the old ones.
- **Proof:** `lineage-build/port/libccheck.sh TAG [RUNS]` runs `port/libccheck/libccheck` (C, NDK, dynamically linked against the phone's `libc.so`; built by `libccheck/build.sh` with `-fno-stack-protector`), then as root reads systemui's maps and disassembles the phone's `getentropy`. 3 runs each; build 57 is the control:

  | | Build 57 (`libccheck-b57.txt`) | Build 58 (`libccheck-b58.txt`) |
  |---|---|---|
  | `__stack_chk_guard` | shares a 32 KiB `rw-p` `.bss` mapping, not page-aligned | page-aligned, its own page |
  | after `android_reset_stack_guards()` | still `rw-p`; a write succeeds | `r--p`; a write gets `SIGSEGV` (`SEGV_ACCERR`) |
  | the same page in systemui (a zygote child) | `rw-p` | `r--p`, 4 KiB |
  | canary leading byte (TLS slot and global) | random | `00` in every run |
  | thread-local destructor record | the plain function pointer | XOR-mangled: one cookie per process, different in every process; the destructor still runs with its argument |
  | `pthread_atfork` handlers | in the heap | one `r--p` `[anon:atfork handlers]` page holding our handler; a write gets `SIGSEGV`; prepare, parent and child handlers still run in order |
  | `getentropy` | `getrandom(..., 1)` (`GRND_NONBLOCK`), then `open("/dev/urandom")` | `getrandom(..., 0)`, no fallback |
  | `explicit_bzero` | not exported | exported by `libc.so`, zeroes the buffer |

- **On the phone:** first boot to adb in about a minute; `kcheck.sh` clean (321 modules, same as the baseline, Wi-Fi, 3 cameras, modem, fingerprint with 0 HAL deaths, Bluetooth); the camera opened in photo and video mode; the only tombstones are the proof's own two write probes; lockdown `[confidentiality]`; GmsCompat running.

### B3: bionic, no `brk`/`sbrk` (2026-12-12, build 59)

**Status: done (build 59, `1797078246`).**

- **Patch:** `patches/bionic/0016` = GrapheneOS `6eba97552`: libc's `brk()` and `sbrk()` always fail with `ENOMEM` (`sbrk` returns `(void*)-1`, `sbrk(0)` included), and the 32-bit `__bionic_brk` the NDK accidentally exported starts at -1. The kernel's `brk` syscall is untouched; the allocators never use it (libc uses scudo; jemalloc isn't shipped and its `sbrk` path, DSS, is compiled out). Checked absent by content first; replays cleanly from the manifest base.
- **Who calls them:** `llvm-readelf --dyn-syms` over all 4,409 ELF files the build installs (system, system_ext, product, vendor, odm, the dlkm partitions, recovery), vendor blobs included. Only `e2fsck` and `resize2fs` (system and recovery) import `sbrk`. They call `sbrk(0)` only for their resource statistics (the heap growth printed with `-t`), so a failing stub makes that number 0 and changes nothing else. No vendor binary imports `brk`, `sbrk` or `__bionic_brk`.
- **Proof:** `lineage-build/port/sbrkcheck.sh TAG` runs `port/sbrkcheck/sbrkcheck64` and `sbrkcheck32` (C, NDK, dynamically linked, so they test the phone's 64-bit and 32-bit `libc.so`; `sbrkcheck/build.sh`), then summarises the boot's `e2fsck` log (`/dev/fscklogs/fsck`). Build 58 is the control:

  | | Build 58 (`sbrkcheck-b58.txt`) | Build 59 (`sbrkcheck-b59.txt`) |
  |---|---|---|
  | `sbrk(0)`, 64-bit and 32-bit | the current break | `(void*)-1`, `ENOMEM` |
  | `sbrk(4096)` | the old break; the new page is writable | `(void*)-1`, `ENOMEM` |
  | `brk(cur + 4096)` | 0 | -1, `ENOMEM` |
  | raw `brk` syscall | answers | answers (the kernel is unchanged) |
  | boot-time `e2fsck` (5 vendor ext4 partitions) | full checks after an unclean shutdown (`fs_stat` 0xb), no errors | "clean" after a clean shutdown (`fs_stat` 0x3), no errors |

  The two boots differ only in how the phone was shut down before them, which decides whether fs_mgr forces a full check. So on build 59, `e2fsck -fn -tt /dev/block/by-name/nvcfg` forced one (`sbrkcheck-b59-e2fsck.txt`): all five passes, exit 0, and "Memory used: 0k" from the stubbed `sbrk(0)`.
- **On the phone:** booted first time (slot `_b`); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened in photo and video mode; no new tombstones; lockdown `[confidentiality]`; GmsCompat running.

### B4: kernel mitigations set at boot (2026-12-12, build 60)

**Status: done (build 60, `1797092594`).**

- **Patches** (each checked absent by content first; both projects replay cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `system_core` 0001 | `9c80b632e` | `init.rc` sets `fs.protected_hardlinks` and `fs.protected_symlinks` to 1 |
  | `system_core` 0002 | `3e94915ce` | `init.rc` sets `fs.protected_fifos` and `fs.protected_regular` to 2 |
  | `system_core` 0003 | `d77429885` | first-stage init mounts `/proc` and `/sys` with `nosuid,nodev,noexec`, `/dev/pts` with `nosuid,noexec` |
  | `system_sepolicy` 0002 | `70e70a99e` | labels `protected_fifos` and `protected_regular` `proc_security`, so init may write them |

  `system_core` is a new project in `apply-patches.sh`. Before porting: no init script in the image sets these sysctls or runs anything from `/proc` or `/sys`, and no device or vendor policy labels the two paths (a second `genfscon` would fail the build).
- **What they stop:** in a sticky world-writable directory (such as `/data/local/tmp`-style shared dirs or `/tmp` on other systems), following another user's symlink, hard-linking a file you can't read or write, and opening another user's existing FIFO or regular file with `O_CREAT`: the classic link and pre-created-file races. On this kernel all four were off (0).
- **Proof:** `lineage-build/port/b4check.sh TAG` reads the four sysctls, their labels and the three mount entries, then, in a root-owned `1777` scratch dir, has uid 1000 create a file, a FIFO, a symlink and a `0600` file, and uid 2000 open the file and the FIFO with `O_CREAT`, follow the symlink and hard-link the private file. This userdebug build has no `su`, so `port/asuid/asuid` (NDK, `asuid/build.sh`) drops root to a given uid. Build 59 is the control:

  | | Build 59 (`b4check-b59.txt`) | Build 60 (`b4check-b60.txt`) |
  |---|---|---|
  | `protected_hardlinks` / `symlinks` | 0 / 0 | 1 / 1 |
  | `protected_fifos` / `regular` | 0 / 0, labelled `proc` | 2 / 2, labelled `proc_security` |
  | `/proc`, `/sys` | `rw,relatime` | `rw,nosuid,nodev,noexec,relatime` |
  | `/dev/pts` | `rw,relatime` | `rw,nosuid,noexec,relatime` |
  | other user's file, `O_CREAT` | allowed | refused (`Permission denied`) |
  | other user's FIFO, `O_CREAT` | allowed (blocks for a reader) | refused |
  | other user's symlink | followed | refused |
  | hard link to other user's `0600` file | allowed | refused |

  The SELinux policy is the same in both builds apart from the two labels, so the refusals come from the sysctls.
- **On the phone:** booted first time (slot `_a`); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened in photo and video mode; no new tombstones; lockdown `[confidentiality]`; GmsCompat running.

### B5: SELinux, no execmem for the zygotes (2026-12-13, build 61)

**Status: `f54b2a7ff` done (build 61, `1797112455`). `964dea0a3` done with GrapheneOS's JIT-off series in build 66, see [B5b](#b5b-art-jit-off-then-no-system_server_startup-domain-2026-12-14-build-66).**

- **Patch:** `system_sepolicy` 0003 = GrapheneOS `f54b2a7ff`: removes `allow { zygote app_zygote webview_zygote } self:process execmem`. All three rules were in our tree; no device, vendor or Lineage policy grants them back (only cuttlefish's, which isn't built). Replays cleanly from the manifest base.
- **JIT is on in this ROM** (`dalvik.vm.usejit=true`); GrapheneOS's commit message says it doesn't use the ART JIT. So before porting, build 60 was checked for what the zygotes really map: their only executable memory is the shared `memfd:jit-zygote-cache` (a shared file mapping, which SELinux checks as `memfd_file execute`, still allowed), and no zygote, `system_server`, app or WebView renderer holds an anonymous executable mapping. `execmem` was granted but unused.
- **What it stops:** a compromised zygote (every app and `system_server` is forked from one) can no longer create anonymous writable-and-executable memory or make anonymous memory executable, so injected code has to come from a labelled file.
- **Proof:** `lineage-build/port/b5check.sh TAG` pulls the loaded policy (`/sys/fs/selinux/policy`) and tests it with `sepolicy-analyze neverallow` and `checkpolicy -b -C` from the tree's host tools, then has Jelly load a page and reads `/proc/<pid>/maps` of the zygotes, `system_server`, Jelly and its WebView renderer, and counts `execmem` denials and crashes. Build 60 is the control:

  | | Build 60 (`b5check-b60.txt`) | Build 61 (`b5check-b61.txt`) |
  |---|---|---|
  | `zygote` / `app_zygote` / `webview_zygote` `execmem` | allowed / allowed / allowed | not allowed (all three) |
  | `system_server_startup` `execmem`; `system_server` | allowed; not allowed | the same |
  | zygote JIT cache (`memfd:jit-zygote-cache`, `r-xs`) | zygote64, zygote, webview_zygote | the same |
  | private JIT cache (`memfd:jit-cache`, `r-xs`) | `system_server`, Jelly, renderer | the same |
  | anonymous executable mappings, any of the six | 0 | 0 |
  | `execmem` denials; zygote denials; crashes | 0; 0; none | 0; 0; none |

- **`964dea0a3` (no `system_server_startup` domain) can't be ported on its own.** Zygote forks `system_server` into `system_server_startup`, ART's post-fork hook creates system_server's private JIT region there (`JitCodeCache::PostForkChildAction`, the memfd `r-x` view mapped at once "to catch any SELinux permission problems early"), and only then does `setcon` move it to `system_server`, which has neverallows on `execmem` and `memfd_file execute`. Without the startup domain the mapping is refused, `Initialize` returns false and ART aborts with `LOG(FATAL) "Could not create private region after zygote fork"`: `system_server` would crash on every boot. Build 60 shows the region (`r-xs memfd:jit-cache` in `system_server`). GrapheneOS can drop the domain because it turns the JIT off (build `5672822155`, `dalvik.vm.usejit=false`, plus ART `97b9f0b7e0`, `544fee9b5b`, `51c08d8fd7`, `741eacd8bc`, `b1a63cc68e`, `00b5d21ab1`, `7be9bb2105`, `2c1741d06b`, `00f0ae3c98` and frameworks_base `4451ddbc93`, `56069b0259`, `8460b94940` for compiler filters and background dexopt). **Decided (owner, 2026-12-13): port GrapheneOS's JIT-off series, then `964dea0a3`**, as its own build after B9 (B5b), measuring install time, storage and app speed before and after.
- **On the phone:** booted first time (slot `_b`, 51 s); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened; no new tombstones; lockdown `[confidentiality]`; GmsCompat running.

### B6: package and install policy (2026-12-13, build 62)

**Status: done (build 62, `1797132276`).**

- **Patches** (all 13 checked absent by content first; both projects replay cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `frameworks_base` 0090 | `95c91062dd` | `enable_ephemeral_feature` and `instant_apps_enabled` are `@Protected(immutableValue = "0")` |
  | `frameworks_base` 0091 | `fd7b6f613f` | `INSTALL_INSTANT_APP` refused for every caller, the shell and system included |
  | `frameworks_base` 0092 | `4da0677884` | `HIDE_EPHEMERAL_APIS = true`: most of PackageManagerService's instant-app code is off |
  | `frameworks_base` 0093 | `08bf41150e` | APEX install sessions refused on `user` builds |
  | `frameworks_base` 0094, `system_vold` 0001 | `f2da58ac5d`, vold `f51adc0` | no adoptable storage: vold never marks a disk adoptable, `DiskInfo.isAdoptable()` is false, `ro.storage_manager`'s `force_on` is gone |
  | `frameworks_base` 0095 | `52a602f010` | at every boot, a system app update in `/data` must have fs-verity, a higher versionCode than the image's, and a signature the image's package accepts; otherwise it is deleted (`PackageVerityExt`) |
  | `frameworks_base` 0096 | `4c1074e998` | installing a system app update needs fs-verity on every APK |
  | `frameworks_base` 0097 | `a0f5e8629f` | ... and a versionCode other than the image's (many system apps keep their SDK-level versionCode across minor OS updates, so an old copy could replace a fixed one) |
  | `frameworks_base` 0098 | `b2694253a3` | only the first-party app source or the shell (uid 2000) may update a system app |
  | `frameworks_base` 0099 | `9533d6788f` | `config_isPreApprovalRequestAvailable` false: no `requestUserPreapproval()` |
  | `frameworks_base` 0100 | `74da4841bc` | package visibility filtering ignores `package_manager_service/package_query_filtering_enabled` |
  | `frameworks_base` 0101 | `53f67148b8` | the install confirmation dialog isn't cancelled by a tap outside it |

  `system_vold` is a new project in `apply-patches.sh`. Nothing else in the tree uses `FLAG_ADOPTABLE` or `kAdoptable` (the patches remove both). The SD slot is `encryptable=userdata` in our fstab, so adoptable storage was really on.
- **What differs here from GrapheneOS:**
  - `08bf41150e` checks `Build.IS_USER`; this ROM is `userdebug`, so it is in the image (strings in `services.jar`) but has no effect.
  - The first-party app source is `app.grapheneos.apps` (`config_first_party_app_source_package_name`, from our GmsCompat port), which this ROM doesn't ship. So only the shell can update a system app, and through the shell the APK still needs fs-verity, which a session only sets up when the installer supplies a v4 `.idsig`. In practice system apps change only with OTAs. `adb root` installs run as uid 0, not the shell, and are refused as an unknown source.
  - GrapheneOS's debug-build escape hatches (`persist.disable_install_time_fsverity_check`, `persist.disable_same_versionCode_sys_pkg_update_check`, `persist.disable_boot_time_fsverity_check`, `persist.allow_unknown_system_app_updates`) need `Build.IS_DEBUGGABLE`, and this build has `ro.debuggable=0`, so they are inert: setting one changed nothing.
- **Proof:** `lineage-build/port/b6check.sh TAG [keep|visreboot]` with a test app (`port/b6check/`, built by `b6check/build.sh`: `org.cancunf.b6check`, targetSdk 34, `REQUEST_INSTALL_PACKAGES`, which installs through its own PackageInstaller session, asks for pre-approval, counts visible packages and shows the install confirmation; plus a code-less `b6dummy`). The system app used is the phone's own `/product/app/Jelly/Jelly.apk`: same signature and versionCode as the installed one, which is exactly what a downgrade to an older same-versionCode copy looks like. Build 61 is the control (`b6check-b61.txt`, `b6check-b61-visreboot.txt`; `b6check-b62*.txt`):

  | | Build 61 | Build 62 |
  |---|---|---|
  | `settings put` the two instant-app settings to 1 | read back 1 | read back 0 |
  | `pm install --instant b6dummy` | `Success` | `SecurityException: Installing instant apps is forbidden` |
  | `sm has-adoptable`; adoptable disks | true; `disk:179,0` (SD) | false; none |
  | Jelly update through an app's session | `PENDING_USER_ACTION` (would install after one tap) | `INSTALL_FAILED_SESSION_INVALID: System app updates from unknown sources are blocked` |
  | Jelly update with `pm install` as root | `Success` (now in `/data/app`) | refused, unknown source |
  | ... as uid 2000 (the shell) | (as root) | `APK doesn't have fs-verity` |
  | that build 61 update at build 62's first boot | | `Deleting invalid package ... versionCode of system image package (37) is >= versionCode of system package update (37)`; Jelly back on `/product` |
  | `requestUserPreapproval()` | `PENDING_USER_ACTION` | `-129: Request user pre-approval is currently not available` |
  | packages the test app sees: filtering on / `package_query_filtering_enabled` overridden to false and rebooted | 101 / **206** (of 206) | 101 / **101** |
  | tap outside the install confirmation | dismissed (launcher on top) | still showing (`InstallLaunch` on top) |

  Two notes on the method: a plain `device_config put` doesn't survive a reboot on this build (`device_config override` does), and the filter results are cached per app, so only a reboot shows the flag's effect on what an app sees.
- **On the phone:** booted first time (slot `_a`); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened; lockdown `[confidentiality]`; GmsCompat running. One tombstone at first boot: `mediaswcodec` SIGSEGV in `H2C2ComponentStore::querySupportedValues_sm`, the same signature as tombstones 09, 17 and 21 on builds 49-53, so it predates this work (open item); the service restarted.
- Build note: the first attempt at `JOBS=6` was stopped by the VM guard at 64% (`services.impl` jarjar and two R8 runs); `JOBS=3` finished in 35 min.

### B7: users and lock screen (2026-12-13, build 63)

**Status: done (build 63, `1797154203`).**

- **Patches** (all checked absent by content first; both projects replay cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `frameworks_base` 0102 | `e26ffb9c81` | when user IDs run out, creating a user fails ("Recycling user IDs is not allowed!") instead of reusing a deleted user's ID |
  | `frameworks_base` 0103 | `50e29c78c2` | `add_users_when_locked` is `@Protected(immutableValue = "0")` |
  | `frameworks_base` 0104 | `fd4a9c22cf` | SystemUI: that setting also gates adding a guest from the lock screen (a companion of `50e29c78c2`) |
  | `frameworks_base` 0105 | `d5fa5efe26` | AIDL biometrics: a timed lockout is upgraded to a permanent one (cleared only by the PIN, password or pattern), and the HAL can't clear lockouts (`onLockoutCleared` ignored) |
  | `frameworks_base` 0106 | `4d07ea5dbe` | HIDL fingerprint, the path this phone uses: permanent lockout after 5 failed attempts, not 20 |
  | `frameworks_base` 0107 | `e0db6b0e3c`, **adapted** | maximum password length 128. LineageOS had already raised it to 64, so the patch didn't apply; the same value is set by hand, GrapheneOS authorship kept |
  | `frameworks_base` 0108 | `95bab9ddc6` | new users get `lock_screen_allow_private_notifications` 0: notification contents hidden on the lock screen by default |
  | `frameworks_base` 0109 | `39b7f08b53`, conflict resolved | an explicit full GC in system_server and SystemUI when the keyguard shows, so freed secrets don't linger in the heap. GrapheneOS's context has its auto-reboot hook there (not ported, list C); only the GC block is kept |
  | `frameworks_base` 0110 | **ours** | user IDs are never reused, across reboots too (below) |
  | `packages_apps_Settings` 0016 | `709596e437a` | the "Add users from lock screen" toggle is gone (its controller returns `UNSUPPORTED_ON_DEVICE`) |

- **What differs here from GrapheneOS:**
  - **0110, user IDs reused after a reboot:** measured on build 62: create a user (ID 10), remove it, reboot, create another: it gets **ID 10 again**. `e26ffb9c81` only changes what happens when IDs run out; the IDs of removed users are remembered in memory only (`mRemovingUserIds`), so a reboot forgets them. GrapheneOS has the same gap. 0110 keeps a high-water mark, `nextUserId`, in `userlist.xml` and allocates only above it. A list written before 0110 has no `nextUserId`; there `nextSerialNumber` is the floor, since every user ever created took one serial number and IDs count up from 10 (17 on this phone). With 0102, the device can create about 21,000 users in its lifetime, then creating one fails.
  - The lockout changes can't be triggered on this phone as it is set up (no fingerprints enrolled, no screen lock), so they are proven in the compiled code only.
- **Proof:** `lineage-build/port/b7check.sh phone|userid|code TAG` plus `b7check-settings.sh` (Settings bytecode). Build 62 is the control (`b7check-b62-*.txt`; `b7check-b63-*.txt`, `b7check-settings-b62-b63.txt`):

  | | Build 62 | Build 63 |
  |---|---|---|
  | `settings put global add_users_when_locked 1` (as root) | read back 1 | `SecurityException: root is not allowed to access protected setting`; reads 0 |
  | a new user's `lock_screen_allow_private_notifications` | 1 | 0 (the owner's stays 1) |
  | password of 65 / 128 / 129 characters | refused / refused / refused (max 64) | set / set / refused (max 128) |
  | explicit GCs right after locking, system_server / SystemUI | 0 / 0 | 2 / 2 |
  | create, remove, reboot, create: the new user's ID | 10, a **reused** ID | 20, new; `userlist.xml` has `nextUserId="21"` afterwards |
  | HIDL fingerprint `getLockoutModeForUser` constants | `0x14` (20) and `0x5` | `0x5` only |
  | `d5fa5efe26` code (`Upgrading to a permanent lockout`, `ignoring ISessionCallback::onLockoutCleared`) | absent | present |
  | `Recycling user IDs is not allowed!`; `nextUserId` | absent | present |
  | `DevicePolicyManager.getPasswordMaximumLength` | `0x40` | `0x80` |
  | `runFinalization` in `KeyguardServiceDelegate.onShowingStateChanged`; in SystemUI | 0; 2 | 1; 3 |
  | Settings `AddUserWhenLockedPreferenceController.getAvailabilityStatus` | checks config, admin and restrictions | returns 3 (`UNSUPPORTED_ON_DEVICE`) |

  The GC test turns on a swipe keyguard for a moment and turns the lock screen off again; the owner still has no screen lock afterwards.
- **On the phone:** booted first time (slot `_b`, about 30 s to `boot_completed`); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened; GmsCompat running; no new tombstones.
- Build note: the SystemUI (Kotlin) changes made this a heavy build. The first attempt at `MEM=10g JOBS=1` was stopped by the VM guard at 75 min when another project's container grew to 3.7 GB; `MEM=8g JOBS=1` finished in 2 h 20 min.

### B8: privacy defaults (2026-12-13, build 64)

**Status: done (build 64, `1797168603`).**

- **Patches** (all checked absent by content first; every project replays cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `frameworks_base` 0111 | `1f613a1092` | ActivityManager hands every app `Build.UNKNOWN` as the serial when it starts, in place of the real one |
  | `frameworks_base` 0112 | `fd4e55e418` | screenshots carry no `Software: Android <build>` EXIF tag |
  | `frameworks_base` 0113, `packages_modules_Permission` 0003 | `a29a80b980`, `638eea6b0` | the system browser no longer gets location automatically, neither from the default grants nor from the browser role |
  | `frameworks_base` 0114, `packages_modules_Connectivity` 0010 | `8bb84f6b32`, `6ab5be47d4` | no hardware keepalive slots for unprivileged apps (nothing else in the tree uses those resources; checked with `git grep`) |
  | `frameworks_base` 0115 | `bd75ca83e6`, conflict resolved | the SUPL (assisted GPS) server never gets the IMSI or the phone number, emergencies included |
  | `packages_modules_Wifi` 0005 | `7ffb1ae38a` | "send DHCP hostname" is off by default. The saved setting is renamed `SendDhcpHostname2`, so networks saved earlier with the old default (`true`) stop sending it too |

- **What differs here from GrapheneOS:**
  - **0115:** AOSP 17 already withholds the IMSI and phone number from SUPL except during an emergency, so the old patch conflicted. GrapheneOS's current `17` method is a one-liner that never sends them; ours is now exactly that method.
  - **Why 0111 matters on Android 17:** `Build.SERIAL` is already a constant `unknown`, and `ActivityThread` no longer copies the value ActivityManager sends. But that value is still the real serial, delivered into every app targeting SDK 27 or lower (`ActivityThread.mBoundApplication.buildSerial`), where reflection reads it under the default hidden-API policy with no permission. Measured on build 63: it equals `ro.serialno`. 0111 stops ActivityManager from sending it.
- **Proof:** `lineage-build/port/b8check.sh phone|dhcp|code TAG`, with a test app targeting SDK 27 (`port/b8check/`). Build 63 is the control (`b8check-b63-*.txt`; `b8check-b64-*.txt`):

  | | Build 63 | Build 64 |
  |---|---|---|
  | SDK 27 app: `Build.SERIAL` / the serial ActivityManager delivered | `unknown` / **the real serial** | `unknown` / `unknown` |
  | SDK 27 app: unprivileged NAT-T hardware keepalive on Wi-Fi | started | refused, error -32 (`ERROR_INSUFFICIENT_RESOURCES`) |
  | `Android <build>` strings in a fresh screenshot | 2 | 0 |
  | a new user: browser (Jelly) `ACCESS_FINE_LOCATION` | granted, `GRANTED_BY_ROLE` | not granted |
  | saved home network | `SendDhcpHostname` true | `SendDhcpHostname2` false |
  | DHCP request after reconnecting (captured with `tcpdump` on the phone) | `Hostname (12)`: `"moto-g54-5G"` | no hostname option |
  | `GnssLocationProvider.onRequestSetID`: `getSubscriberId` / `getLine1Number` calls | 1 / 1 | 0 / 0 |
  | `attachApplicationLocked` reads of `sTheRealBuildSerial` | 1 | 0 |
  | `DefaultPermissionGrantPolicy` browser references | 1 | 0 |

  The DHCP test takes the phone off Wi-Fi for about 40 s; a script on the phone turns wireless debugging back on afterwards.
- **On the phone:** booted first time (slot `_a`, adb back after 62 s); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on, lockdown `[confidentiality]`); the camera opened; GmsCompat running; no new tombstones. The new test user got ID 23, after build 63's 22: IDs still aren't reused (B7).
- Build note: SystemUI changed again (0112), so `MEM=8g JOBS=1`: about 4 h, cgroup peak 8 GB, swap peak 17.3 GB.

### B9: dialog and caller checks (2026-12-14, build 65)

**Status: done (build 65, `1797221657`), except `system_core` `9ccf5708b`, held (below).**

- **Patches** (all checked absent by content first; every project replays cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `frameworks_base` 0116 | `f9fc573b18` | SystemUI's USB debugging dialog: Allow is disabled for its first second |
  | `packages_modules_Permission` 0004 | `f51d118d6`, **adapted** | the runtime permission dialog: every Allow button is disabled for its first second |
  | `packages_apps_Settings` 0017 | `a417bd02356` | the device admin dialog: Activate is disabled (and dimmed) for its first second |
  | `frameworks_base` 0117 | `a5e27aed8f` | a third-party app opening another package's activity can't set custom animations on it (its own activities still can) |
  | `frameworks_base` 0118 | `966ef49ff8` | the vendor camera extensions package must be a system app |
  | `frameworks_opt_telephony` 0003-0006 | `659dca558c`, `830a7630a5`, `0b6797b4f0`, `e9c6f7e5fc` | telephony ignores data service, device provisioning, WLAN/WWAN network service and Qualified Networks Service packages that aren't system apps (carrier config can name any package) |

- **What differs here from GrapheneOS:**
  - **Permission 0004:** GrapheneOS's version builds on its extra permission links commit (`ccbc20f51d`, part of Contact and Storage Scopes, list C, not ported yet). That commit adds a button constant, which makes GrapheneOS's `NEXT_BUTTON` 16 where ours is 15, plus the `mAppPackageName` field and the explicit `GrantPermissionsActivity` import that this patch uses. Ours matches our context, adds the import, and leaves the package name out of a debug log line. The behaviour is GrapheneOS's. The first build attempt failed on the missing field and import.
  - **Held: `system_core` `9ccf5708b`** (`persist.adb.tls_server.enable` stops persisting, so wireless debugging is off after every reboot). Every test in this project reconnects to the phone over wireless adb after a reboot, so porting it now would cut that off. It waits until the reboot-heavy work is done. GrapheneOS's stated reason is that persistent network adb weakens verified boot. This phone's bootloader stays unlocked with no verified boot of our own, so that reason mostly doesn't apply here, but the change still closes an always-listening adb port (pairing is still required to use it).
- **Proof:** `lineage-build/port/b9check.sh phone|code TAG`, with a test app (`port/b9check/`, test-only so its device admin can be removed). `dumpsys activity top` takes about 5 s on this phone, too slow to see a 1 s window, so the dialogs are tested by what a tap does. The script waits for the dialog window's `VRI[...]` logcat line, then taps the button a fixed delay later: three fast taps, then one at 2.5 s to show the coordinates are right. The fast delays were the shortest that work on build 64: 0.3 s for the permission dialog, 0.7 s for the device admin dialog (Settings' window takes taps from 0.5 to 0.7 s). Build 64 is the control (`b9check-b64-*.txt`; `b9check-b65-*.txt`):

  | | Build 64 | Build 65 |
  |---|---|---|
  | CAMERA dialog, tap "While using the app" 0.3 s after the window | granted 3/3 | refused 3/3 |
  | the same tap at 2.5 s | granted | granted |
  | the dialog's debug log | none | each Allow button disabled, then enabled 1.000 s later |
  | device admin dialog, tap Activate 0.7 s after the window | activated 3/3 | refused 3/3 |
  | the same tap at 2.5 s | activated | activated |
  | custom animation from the test app into Settings / into its own activity | (no log either way) | ignored, logged / kept |
  | `UsbDebuggingActivity.onCreate`: `getButton`, `setEnabled`, `postDelayed` | 0, 0, 0 | 1, 1, 1 |
  | `CameraExtensionManagerGlobal`: the system-app check | absent | present |
  | `isSystemPackage` calls in `DataServiceManager`, `AccessNetworksManager`, `NetworkRegistrationManager`, `UiccStateChangedLauncher` | 0 each | 1 each |
  | Settings `DeviceAdminAdd.delayActivationButton` | absent | present |

  Only the compiled code proves three of them: the USB debugging dialog closes at once without a USB cable ("USB disconnected"), and the phone is on Wi-Fi only; `ro.vendor.camera.extensions.package` is empty on this phone; and there's no SIM for the telephony services.
- **On the phone:** booted first time (slot `_b`, adb back after 71 s); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on, lockdown `[confidentiality]`); the camera opened; GmsCompat running; no new tombstones.
- Build note: `MEM=8g JOBS=1` (SystemUI changed). Two attempts were stopped by the VM guard with the build at about 5 GB: another project's containers had filled the zram pool with poorly compressible pages (ratio 1.6). `lineage-build/port/build-retry.sh` now waits for room and retries. Under it, the first try compiled everything (`BUILD rc=0`) but ended during the post-build module-signature check without a guard kill or an error message; the second redid the packaging and finished (`BUILD EXIT 0`, 173 modules, 0 unsigned).

### B5b: ART JIT off, then no system_server_startup domain (2026-12-14, build 66)

**Status: done (build 66, `1797227823`).** The owner chose GrapheneOS's approach on 2026-12-13 (see [B5](#b5-selinux-no-execmem-for-the-zygotes-2026-12-13-build-61)).

- **Patches** (all checked absent by content first; every project replays cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `build_make` 0010 | `5672822155` | `dalvik.vm.usejit=false`: the ART JIT is off |
  | `build_make` 0011 | `294a9af001` | every on-device dexopt reason compiles with the `speed` filter (all code ahead of time), not `verify` or `speed-profile` |
  | `build_make` 0012 | `74d9e46e47` | dex preopt is always on: the boot classpath, `system_server` and system apps are compiled when the ROM is built |
  | `build_make` 0013 | `0e713e9452` | the first boot after an OTA compiles user apps with `speed-profile` and leaves the full `speed` pass to the background job, so it isn't slowed down |
  | `art` 0003-0011 | `97b9f0b7e0`, `544fee9b5b`, `51c08d8fd7`, `741eacd8bc`, `b1a63cc68e`, `00b5d21ab1`, `7be9bb2105`, `2c1741d06b`, `00f0ae3c98` | no JIT profile saving; ART Service's background dexopt job starts at boot, skips packages already at `speed`, reports its progress, takes per-package compiler filter overrides, runs 2 at a time; pre-reboot dexopt of user apps uses `speed-profile`, and its asynchronous mode is off (marked temporary by GrapheneOS) |
  | `frameworks_base` 0119 | `8460b94940`, **adapted** | a notification while the background dexopt job runs, and one when it completes ("Tap to restart apps that were optimized") |
  | `frameworks_base` 0120, 0121 | `4451ddbc93`, `56069b0259` | per-package compiler filter overrides; VPN service apps always `speed` |
  | `system_sepolicy` 0004 | `964dea0a3` | no `system_server_startup` domain: the zygote starts `system_server` straight in its own domain, which can't map executable memory |

  Also `build/build.sh` no longer sets `WITH_DEXPREOPT=false`, which every build before this one did.
- **What differs here from GrapheneOS:** `frameworks_base` 0119 sits next to GrapheneOS entries our tree lacks (its prototype and missing-permission notifications, Bluetooth auto-off) and our tree has no `string_ext.xml`. Only this commit's own lines are added: its two notification channels, notification id 501, the public names (with `@hide`) and a `string_ext.xml` holding just its six strings. It can't be left out: ART's `741eacd8bc` calls the `PackageManagerLocal.onBgDexoptCompleted` it adds.
- **Proof:** `lineage-build/port/b5bcheck.sh phone|boot|code TAG`, with a Java benchmark app (`port/b5bcheck/`). Build 65 is the control (`b5bcheck-b65-*.txt`; `b5bcheck-b66-*.txt`):

  | | Build 65 | Build 66 |
  |---|---|---|
  | `dalvik.vm.usejit`; `pm.dexopt.install` / `bg-dexopt` / `first-boot` | true; `speed-profile` / `speed-profile` / `verify` | false; `speed` / `speed` / `speed` |
  | JIT code cache mappings in `system_server` / SystemUI / a fresh app | 5 / 6 / 6 | 0 / 0 / 0 |
  | `system_server_startup` in the loaded policy; `system_server` denials | present; 0 | absent; 0 |
  | compile status: Settings / Jelly / F-Droid | `verify` / `verify` / `speed-profile` | `speed` / `speed` / `speed` |
  | benchmark, round 1 then later rounds (integer mix) | 75 ms, then 37 | 50 ms, then 37 |
  | cold start, steady (Settings / Jelly / F-Droid) | about 530 / 540 / 600 ms | about 380 / 430 / 413 ms |
  | reinstall of F-Droid (12.8 MB APK) | 1.1 to 1.25 s | 8.8 s |
  | F-Droid's compiled code | 20.8 MB | 67 MB |
  | `/data/dalvik-cache`; ART apex dalvik-cache; `/data` used | 96 MiB; 49 MiB; 10.0 GiB | 775 MiB; 0 (now preopted in the image); 11.7 GiB |
  | preopted files in system / system_ext / product / vendor | 0 / 0 / 0 / 0 | 436 / 74 / 34 / 4 |
  | images: system / system_ext / product (MiB) | 689 / 302 / 481 | 765 / 404 / 483 |
  | full OTA | 1.57 GiB | 1.64 GiB (GitHub's limit is 2 GiB) |
  | plain reboot to `boot_completed` | 52.5, 57.9 s | 57.7, 63.2 s |

  So apps start about 25 to 30% faster and never run uncompiled code, at the cost of installs about 7 times slower, about 1.7 GiB more of `/data`, and about 5 s more per boot. That is GrapheneOS's trade-off too.
- **First boot after the OTA:** adb was back after 172 s (build 65: 71 s). The background dexopt job then compiled 12 user apps at `speed` and finished 7 minutes after boot, and the completion notification appeared ("App optimization has completed. Tap to restart apps that were optimized.").
- **On the phone:** `system_server` runs as `u:r:system_server:s0`, a child of the zygote; `kcheck.sh` clean (321 modules, 3 cameras, fingerprint, Bluetooth on, lockdown `[confidentiality]`); the camera opened; GmsCompat running; no new tombstones.
- Build note: dex preopt makes this build much bigger: 16,719 actions, 14.6 h at `MEM=8g JOBS=1` (SystemUI recompiled). The first attempt was stopped in Soong analysis by the pressure watchdog: other workloads held 5 GiB of the 10 GiB zram pool. The cap was raised to 12G live, and `build/zram.sh` now defaults to 12G.

### C1: auto-reboot (2026-12-19, build 67)

**Status: done (build 67, `1797693698`).**

- **Patches** (all checked absent by content first; every project replays cleanly from the manifest base):

  | Patch | GrapheneOS commit | Change |
  |---|---|---|
  | `frameworks_base` 0122 | `36ab95ceb1e` | SettingsLib: a `CategoryKey` for the Exploit protection screen |
  | `frameworks_base` 0123 | `404b6c1cae`, conflicts resolved | `AutoReboot` in `system_server`: when the keyguard shows, it arms init's timer through `sys.auto_reboot_ctl` with the timeout from the protected setting `settings_reboot_after_timeout`; unlocking stops it |
  | `system_core` 0004, 0005 | `64779a076`, `0159291e21e` | init's timer: a `CLOCK_BOOTTIME_ALARM` timer (it fires during suspend too) that reboots when it expires, stopped on unlock; not handled inside a microdroid VM |
  | `system_sepolicy` 0005, 0006 | `f508ea338`, `8cb8bfaea` | `system_server` may set `sys.auto_reboot_ctl`; init may use `wake_alarm` |
  | `packages_apps_Settings` 0018-0020 | `c8bdd21a194`, `aef933ff5f2`, `b6d2fa09d48` | the Exploit protection screen, its item in Safety Center, and the Auto reboot setting (Off, 72 h ... 10 minutes; default 18 h) |

- **What differs here from GrapheneOS:** in `KeyguardServiceDelegate` the `AutoReboot` call goes before the full-GC block that B7 ported (0109), as in GrapheneOS's current file. `ExtSettings` and `Settings.Global` needed their context adapted. Our `strings_ext` already had `exploit_protection_settings`, so 0018 adds only the category string. Our release has the new Safety Center UI on, so Settings' `SafetyCenterFragment` is the page that shows the item.
- **The setting is protected:** root can't read or write `settings_reboot_after_timeout` with `settings` or `content` ("root is not allowed to access protected setting"); SettingsProvider allows root only with no calling package. The proof sets it through the Settings UI, as a user would.
- **It only arms when a keyguard shows.** The owner has the lock screen disabled, so with the default 18 h it never fires for them; it does once they set a lock (a swipe keyguard is enough).
- **Proof:** `lineage-build/port/c1check.sh code|ui|phone TAG`. Build 66 is the control (`c1check-b66-code.txt`; `c1check-b67-*.txt`). The phone test turns on a swipe keyguard, picks 10 minutes in Settings, and restores both afterwards:

  | | Build 66 | Build 67 |
  |---|---|---|
  | init's timer strings (`started timer for`, `stopped timer`, `device was never unlocked`) | 0 / 0 / 0 | 1 / 1 / 1 |
  | `sys.auto_reboot_ctl` in `plat_property_contexts`; `system_server` may set it; init `wake_alarm` | absent; 0; 0 | `auto_reboot_ctl_prop`; 8 lines; 2 |
  | `AutoReboot` class; called from `KeyguardServiceDelegate`; `Settings.Global` key | absent; 0; 0 | present; 1; 1 |
  | Settings: CategoryKey, `ExploitProtectionFragment`, `AutoRebootPrefController`, strings | 0 each | 1 each |
  | Safety Center -> Exploit protection -> Auto reboot | absent | "18 hours"; list Off, 72 h ... 10 minutes |
  | 10 min chosen; lock, unlock after 15 s, then 660 s unlocked | | no reboot (same `boot_id`) |
  | 10 min chosen; lock and wait | | adb gone 612 s after locking; new `boot_id`, boot reason `reboot` |

  `system_server` logs `AutoReboot: onKeyguardShowingStateChanged, showing: true`, then `timeoutSeconds: 64800` with the default, and `showing: false` on unlock. init's own log lines were not captured: the kernel log keeps only about 40 s here (the fuel gauge floods it), and the background `dmesg -w` capture didn't start. The reboot itself is the proof that init's side works.
- **On the phone:** booted first time (slot `_b`, adb back after 52 s); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened; no new tombstones.
- Build note: `MEM=8g JOBS=1` under `build-retry.sh` (framework and Settings changed), built as target-files and signed; full OTA 1.64 GiB.

### C2: PIN scrambling (2026-12-20, build 68)

**Status: done (build 68, `1797750838`).**

LineageOS already had its own lock screen PIN scrambling: a toggle in `LineageSettings.System` (a table any app can read), shuffled with `Collections.shuffle` (`java.util.Random`), lock screen only. GrapheneOS's covers the SIM PIN/PUK pad too and keeps the setting in `Settings.Secure`. We replaced LineageOS's with GrapheneOS's and kept LineageOS's toggle as the one place to set it.

- **Patches:**

  | Patch | Source | Change |
  |---|---|---|
  | `frameworks_base` 0124 | GrapheneOS `957ee14fb2`, conflicts resolved | the settings `lockscreen_scramble_pin_layout` and `scramble_sim_pin_layout` (`Settings.Secure`, not `@Readable`, so apps targeting S+ can't read them; protected through `ExtSettings`); the keyguard and SIM pads scramble. LineageOS's `NumPadKey` kept, so the letters stay under the digits |
  | `frameworks_base` 0125 | ours | one scrambling in SystemUI: LineageOS's removed; a new layout on every appearance (GrapheneOS shuffles once per controller, and SystemUI keeps the controller, so we reshuffle in `startAppearAnimation`); `SecureRandom` for the biometric prompt's PIN pad too, where GrapheneOS uses Kotlin's default `Random`; `PinScrambling.java` resolves the SIM pad's "same as lock screen" default live; a LineageOS legacy "on" still counts |
  | `packages_apps_Settings` 0021 | ours | LineageOS's toggle stores the protected setting; a legacy value is moved over once and cleared |
  | `packages_apps_Settings` 0022, 0023 | GrapheneOS `579ff846998`, `9c006fa892b` | the SIM PIN/PUK setting and its toggle under Protect SIM card |

  Not ported: GrapheneOS's own toggle `a45240409bf` (needs its second-factor `LockDomain`) and `ae1517bff4` (second-factor PIN).
- **Proof:** `lineage-build/port/c2check.sh code|phone TAG`, build 67 the control (`c2check-b6{7,8}-*.txt`).

  | | Build 67 | Build 68 |
  |---|---|---|
  | `Settings.Secure` keys, `@Readable` | absent | declared, 0 `@Readable` |
  | SystemUI: `PinScrambling`; `SecureRandom` in the PIN pad; LineageOS's `Collections.shuffle` left | absent; 0; 1 | present; 4; 0 |
  | biometric prompt pad `SecureRandom` | 0 | 1 |
  | Settings writes `ExtSettings`, moves the legacy value | 0, 0 | 3, 1 |
  | bouncer layouts with scrambling off (phone, temporary PIN `1357`) | 3 of 3 identical | 8 of 8 identical (one dump found no keys) |
  | scrambling on | not tested | 8 appearances, 8 distinct layouts |
  | only the legacy LineageOS value on (an update from before 68) | 3 distinct of 3 | 8 distinct of 8 |

  The script unlocks each time by tapping the PIN where that appearance shows it; all 18 credentials the lock screen received in the 8-round run verified (`LockSettingsService`), none wrong. Three unlocks across the two runs failed on the harness, not the pad: in the one traced, the host's adb stalled 20 s between the last digit and Enter, the bouncer's 10 s inactivity timeout turned the screen off and dropped the entry, and the late Enter verified nothing. The SIM pad needs a SIM to test.
- **On the phone:** booted first time (slot `_a`, after the bootloop of the first try, see [07-maintenance.md](07-maintenance.md)); `kcheck.sh` clean (321 modules, 3 cameras, fingerprint with 0 HAL deaths, Bluetooth on); the camera opened; no new tombstones. One new kernel log entry: at 22 s, `cmdq_sec_late_init_wsm` failed an order-9 (2 MiB) `kzalloc` and the secure command queue session did not start (`session init failed:-6001`). The kernel is build 67's; earlier logs show `init sec context done`, so it reads as boot-time fragmentation. It may affect protected (DRM) video until the next reboot. Open item: watch for it on later boots.
- **Logo:** our logo in place of LineageOS's ships in the same build ([assets/logo](../assets/logo/README.md)); `logocheck.sh code` matches every replaced file, and About phone's easter egg shows our mark in light and dark. The Updater's device card still drew the LineageOS mark (a different file name and path data, which the first search missed); fixed as Updater 0010 for build 69. The bootloader splash can't be replaced: the bootloader checks its signature even unlocked (tested, see the logo README).

### C3: Wi-Fi, Bluetooth and NFC auto-off (2026-12-21, build 70)

**Status: in build 70 (`1798072609`, 2026-12-24). Bluetooth and NFC proven on the phone; the Wi-Fi timer is still to test, it needs adb over USB.**

Results with a 15 s timeout:

- Bluetooth: off 15 s after it was switched on with nothing connected. At "Never" still on after 28 s.
- NFC: off after 15 s, `Turning off NFC after timeout` in the log, no `SecurityException`. At "Never" still on after 22 s.
- NFC was off after the update, as expected. `svc nfc enable` fails from an unrooted adb shell (`Package android does not belong to 2000`); use `cmd nfc enable-nfc`.
- Not tested: a Bluetooth device or an NFC tag keeping the radio on, NFC staying on across a reboot, the three entries in Settings.

Settings › Security & privacy › Exploit protection gets three timeouts, each "Never" by default, from 15 seconds to 8 hours. Wi-Fi and Bluetooth turn off after that long without a connection. NFC turns off after that long without a tag or reader; a tap restarts the time.

| Patch | Source | Change |
|---|---|---|
| `frameworks_base` 0128 | GrapheneOS `1923dafdd9` | `WifiAutoOff` in `system_server` |
| `frameworks_base` 0129 | GrapheneOS `58580772bb`, conflicts resolved | `BluetoothAutoOff` in `system_server`; connected Bluetooth LE devices count as connections |
| `frameworks_base` 0130 | GrapheneOS `4b57b11190`, adapted | the NFC setting, and read access to it for the NFC app |
| `packages_modules_Nfc` 0002 | GrapheneOS `2967332f5a` | the timer itself, inside the NFC app |
| `packages_modules_Nfc` 0003, 0004 | GrapheneOS `44399951a`, `b5a7627ba` | NFC off by default; secure NFC (cards work only with the phone unlocked) on by default |
| `packages_apps_Settings` 0024-0027 | GrapheneOS `e6d4b4a606b`, `593be0a4c94`, `e325f5c106e`, `9bc2f0a55b` | the three entries |

- **Newer commits than the survey's.** The survey listed a placeholder NFC setting (`a94053c06d`) that only the Settings app may read. With it, the NFC app would throw a `SecurityException` on its first read. GrapheneOS's current branch gives the NFC app read access and a small class the NFC module may use, so those versions were ported.
- **Differs from GrapheneOS:** `NfcAutoOffSetting` carries `@hide`. Without it, a `@SystemApi` class counts as public API in our base and the API check fails. `KnownSystemPackage.NFC` is added by 0130.
- **Compared with GrapheneOS's current branch:** `WifiAutoOff` and `BluetoothAutoOff` are identical; the NFC change is the same apart from one import its test needs here.

- **The two NFC defaults reach only phones without a saved value.** On the test phone (build 69), `nfc_on` was never saved, so the update turns NFC off until it is switched on by hand. Secure NFC is saved as off, so there the new default changes nothing: turn on "Require device unlock" once by hand.

**Proof to run on the phone** (set the timeouts from the unrooted adb shell: root may not touch protected settings):

1. NFC: `settings put global nfc_off_timeout 15000`, NFC on, no tag: off after 15 s (`Turning off NFC after timeout` in logcat). A tag held for longer keeps it on. No `SecurityException` from `com.android.nfc`.
2. Bluetooth: `bluetooth_off_timeout`: off after 15 s without a device; stays on with one connected.
3. Wi-Fi: `wifi_off_timeout`, **with adb over USB**: it stays on while connected, and turns off 15 s after its network is forgotten or out of range.
4. After the update: NFC is off. Switched on by hand, it stays on across a reboot. Defaults in the APK: `enable_nfc_default` false, `secure_nfc_default` true.
5. All three at "Never" (0): nothing turns off. The three entries show in Settings and store what is picked.

### C4: Network and Sensors permissions (2026-12-24, build 71)

**Status: ported, for build 71. Most of it has compiled (2026-12-24); PermissionController and PackageInstaller failed and are fixed, the fixes not yet compiled. Nothing of it has run.**

Every app gets two more switches on its permissions page. **Network** is Android's `INTERNET`, which apps otherwise get at install and can't lose. **Sensors** (`OTHER_SENSORS`) covers the sensors Android has no permission for: movement, compass, barometer and the like. Both are allowed by default, as on GrapheneOS. The install dialog has a checkbox to install an app without Network. Settings has a switch to stop allowing Sensors for new apps, and an app that is denied sensors causes a notification.

| Project | GrapheneOS commits | Change |
|---|---|---|
| `frameworks_base` | `b1fc9e346d`, `ead3c0cd36`, `83205bcc3a`, `c159462f7b`, `814d776c8b`, `4a2c4fa706`, `9ab621aa7c` | the two permissions, compatibility for apps that expect Network, jobs that need a network, the notification, the install checkbox |
| `frameworks_base` | ours | the update step below |
| `frameworks_native` | `c3636ec0b4`, `f7ea87fb3a`, `920affc04a`, `f1457faa52`, `6c03d26b7e` | the sensor service checks the permission |
| `frameworks_av` (new project) | `6b1071a162`, `7d2e099613` | media played for an app needs that app's Network permission |
| `frameworks_av` | `165ff0138b` | a VPN leak: an app could have the media server send its RTP stream over a network of its choice, past a lockdown VPN |
| `libcore` | `b3fd0834199` | a denied app sees an unknown host, not a crash |
| `packages_modules_Connectivity` | `7bcec5f503`, `8a26e9c360` | a denied app sees the network as down |
| `packages_modules_Permission` | `bf0b06957`, `04a6c756b`, `628574d57d` | the permission pages |
| `packages_apps_Settings` | `60bde182d01` | the Sensors default |

**The update step is ours.** GrapheneOS grants both permissions to system apps and new installs only. Over an existing system that breaks every installed app in three ways:

1. `INTERNET` changes from an install-time to a runtime permission, and Android resets a permission's state when that happens.
2. `OTHER_SENSORS` is new, so installed apps have no state for it.
3. `ACCESS_LOCAL_NETWORK` comes with an install-time `INTERNET`. That grant ends, and the code that replaces it skips apps that already have a state. On the test phone 14 packages have it this way.

The step grants all three once, in the first package scan that has the permissions as runtime permissions. The definitions saved by the previous boot tell that scan apart. Raising AOSP's package state version would also work, but a later AOSP step with the same number would then be skipped.

**Differs from GrapheneOS:** the install dialog's null checks come from their current branch. Our base's version would crash in the layout without the checkbox.

**Proof to run on the phone:**

1. Before the update, save `dumpsys package` for all third-party apps. After it, `INTERNET` and `OTHER_SENSORS` are granted to each, and `ACCESS_LOCAL_NETWORK` is as it was.
2. Turn Network off for one app: it sees no network and doesn't crash. Reboot: still off.
3. Turn Sensors off for one app: no sensor events, one notification. Reboot: still off.
4. Install an app with the checkbox off: no Network. With it on: Network.
5. The Sensors default off: a new app has no Sensors, installed apps keep it.

## Banking

- Play Integrity spoofing goes **into the framework**, so no root is needed:
  - build properties presented to the GMS integrity check
  - keystore attestation hooks
- **The "device" verdict now needs hardware-backed attestation from an unrevoked keybox.** The keyboxes in circulation are other vendors' leaked private keys. This project does not source or ship one. The mechanism accepts a user-supplied keybox.
- **Without one, expect "basic" integrity only.** Some banks accept that; many don't.
- Relocking the bootloader with a custom OS is not possible on this phone.
- **Source to port:** PixelOS `frameworks_base@seventeen` has `core/java/android/security/pif/PlayIntegritySpoofService.java` and `core/java/com/android/internal/util/custom/PixelPropsUtils.java`, from the commit "spoof: Add Play Integrity spoofing with appcompat overrides" (2026-11-08). It handles the DroidGuard keybox path, spoofs a Pixel 10 Pro XL for GMS, and is configured through `Settings.Secure`. It is on the same Android 17 base and Apache-2.0. It is brand new, so pick up its follow-up fixes when porting.
- **Why LineageOS and not PixelOS as the base:** PixelOS builds for cancunf and is maintained by the device trees' author, but LineageOS is the more conservative and trusted base for security. We port selected PixelOS pieces (this spoofing, the Pixel look below) instead.

## Phases

0. **Build host:** done. See [04-build-host.md](04-build-host.md).
1. **Plain LineageOS 24 cancunf:**
   - product makefile and build: **done 2026-11-12.** Fourteen device patches, three vendor and one DisplayFeatures patch were needed ([04-build-host.md](04-build-host.md#our-changes-to-synced-trees)).
   - release keys and a release-signed OTA: done ([07-maintenance.md](07-maintenance.md#release-keys))
   - flash: **done 2026-11-14** from SD card; the phone is on Android 15 firmware (`V1TDS35H.83-20-5-11`), which the owner approved ([09-first-install.md](09-first-install.md)).
   - hardware matrix and IMS service startup: **done without a SIM** ([09-first-install.md](09-first-install.md#first-boot-hardware-check-over-adb-no-sim)). Calls wait for phase 5.
   - restore path: [01-backup.md](01-backup.md)
2. **GmsCompat port** plus sandboxed Play:
   - port: **done 2026-11-16**, about 100 GrapheneOS commits in 22 projects ([06-gmscompat-port.md](06-gmscompat-port.md)). It runs on the phone: GmsCore starts through the compatibility layer with its config, and the Play Store opens to its sign-in screen.
   - sandboxed Play, Aurora Store, F-Droid and Titanium Browser installed by AppSetup ([10-appsetup.md](10-appsetup.md)).
   - verified on the phone (2026-11-16, no Google account): GmsCore's device check-in and FCM registration (FCM Toolbox gets a token, "Online"); GmsCore's main process isn't frozen by the cached-app freezer while cached apps are; Play-services location requests are rerouted to the OS location service.
   - verified 2026-11-21 on build `1794922880`: GmsCore's main process stays unfrozen (a foreground service, adj 250) while cached apps, the Play Store and Maps among them, are frozen; GmsCore holds an established connection to FCM's port 5228; FCM Toolbox shows a token and "Online"; `GmsCompat` logs nothing and the crash buffer is empty.
   - Play Store sign-in and an install: **verified 2026-12-20** on build 68 (a Google account signed in to sandboxed Play; an app installed with installer `com.android.vending`). Aurora's anonymous accounts can miss country-restricted apps, which a signed-in Play account avoids.
   - still to verify: FCM delivery of a real message (needs a sender with Firebase credentials), and the Play Integrity verdict (expected to fail until phase 4).
   - location: **done 2026-11-17**. GrapheneOS's network location provider, its settings and the Wi-Fi scan fixes are ported ([06-gmscompat-port.md](06-gmscompat-port.md#location-follow-up-2026-11-16)). Indoors, a network fix arrives about 30 s after boot at ~10 m accuracy (details in "Location" below).
3. **Hardening**, one feature per build, each verified on the phone. The sorted list is in [Phase 3: framework hardening, sorted](#phase-3-framework-hardening-sorted).
   - A1, the window manager PID/UID fix: **done (build 52)**.
   - Boot-time codec abort in `system_server`: **fixed (build 53)**.
   - The VPN lockdown leaks: **done (build 54)**.
   - GrapheneOS's fixes of upstream bugs (the rest of list A): **done (build 55)**.
   - List B, one item per build: bionic thread layout (build 57), bionic libc internals (build 58), no `brk`/`sbrk` (build 59), kernel mitigations set at boot (build 60), no `execmem` for the zygotes (build 61), package and install policy (build 62), users and lock screen (build 63), privacy defaults (build 64), dialog and caller checks (build 65, one commit held), ART JIT off and no `system_server_startup` domain (B5b, build 66): **done**. Next: B9's held `9ccf5708b`.
   - List C, one feature per build: auto-reboot (C1, build 67), PIN scrambling (C2, build 68): **done**. The Wi-Fi, Bluetooth and NFC auto-off timers (C3): build 70, Wi-Fi still to test. Network and Sensors permissions (C4): ported, for build 71.
   - Our own addition, the system-wide DNS filter: **done, build 70** ([11-dns-filter.md](11-dns-filter.md)).
4. **Integrity support** in the framework.
5. **Calls and SMS end to end** once a SIM is available.
6. **On-device coding agent with system access.** Details in the section below.
7. **Apps outside the image:** Titanium Browser, Termux and Ovis through AppSetup. Details in the section below.
8. **OTA updates from GitHub**, with the GrapheneOS Updater (LineageOS Updater as fallback) and a periodic re-port and release procedure. Running now with the LineageOS Updater: one feed for every build, incrementals from the three newest older builds, streamed installs. See [07-maintenance.md](07-maintenance.md).
9. **Our own kernel**: a DragonHeart fork kept current with Google `android12-5.10` and GrapheneOS kernel hardening. See [08-kernel.md](08-kernel.md).
   - first milestone: **done 2026-11-29.** Our build of unmodified DragonHeart (frozen defconfig, with two MediaTek debug options off) ships in build `1795969096`: the same loaded modules as YAAP's prebuilt; Wi-Fi, cameras, modem, charging and suspend checked.
   - Google merge 1: **done 2026-11-30.** `android12-5.10` at 5.10.272 merged; ships in build `1795987518`, all checks passed on the phone, Bluetooth and fingerprint enrolment included.
   - hardening 1: **done 2026-11-30.** Kernel stack offset randomisation (upstream code backported to 5.10, on by default) ships in build `1796036485`; 64 distinct offsets measured on the phone against 1 on build 29.
   - hardening 2: **done 2026-11-30.** `INIT_ON_FREE_DEFAULT_ON` plus GrapheneOS's early-boot zeroing ship in build `1796048360`. On the phone, freed objects and pages read back as zeros, where build 30 kept every byte; fork+exec costs 2.7% more.
   - hardening 3: **done 2026-11-30.** BPF JIT constant blinding for every program (`bpf_jit_harden=2`) ships in build `1796059610`. On the phone, all 70 boot-loaded BPF programs are blinded and a test filter's constants no longer appear in its JIT image; build 31 blinded none.
   - hardening 4: **done 2026-11-30.** `LDISC_AUTOLOAD` off ships in build `1796069674`. An unprivileged `TIOCSETD` to an unregistered line discipline now fails with `EPERM` before `request_module`; build 32 reached it.
   - hardening 5: **done 2026-12-01.** `BINFMT_MISC` off ships in build `1796108828`; the `binfmt_misc` filesystem no longer exists (mounting it fails with `ENODEV`).
   - hardening 6: **done 2026-12-01.** TIPC off ships in build `1796114186`; `AF_TIPC` sockets fail with `EAFNOSUPPORT`.
   - hardening 7: **done 2026-12-01.** Restricted sysrq (default mask 0, no serial sysrq, `sysrq_always_enabled` ignored) ships in build `1796122421`.
   - hardening 8: **done 2026-12-01.** No memory hotplug, and the linear map randomized again, in build `1796128521`. Build 36's linear map sat at 0 GiB on every boot; build 37 placed it at 134, 160, 12 and 107 GiB on four boots.
   - hardening 9: **done 2026-12-01.** Maximum mmap and stack randomization (24/16 bits; stack entropy from mmap entropy) ships in build `1796144789` (built as `1796141746`, not published).
   - hardening 10: **done 2026-12-01.** `DEBUG_CREDENTIALS` and `DEBUG_SG` ship in build `1796154416`.
   - hardening 11: **done 2026-12-02.** Slab canaries ship in build `1796196197`. On the phone, a 1-byte overflow then free, an A-B-A double free and a usercopy from a freed object each hit `BUG()`; build 40 caught none of them. Cost: about 110 MiB more slab (power-of-two kmalloc objects double in size) and 3 to 14% per alloc+free pair.
   - hardening 12: **done 2026-12-02.** The softirq table, slab allocator state and 18 sysctl bounds are read-only after boot in build `1796205546`. On the phone, writing any of nine of them faults; build 41 accepted all nine writes.
   - hardening 13: **done 2026-12-02.** The heap start (`brk`) and the argument block get random low bits, and the heap starts at least one page after `.bss`, in build `1796215254`. On the phone, 194 of 200 execs started the heap at distinct page offsets; build 42 always used offset 0.
   - hardening 14: **done 2026-12-02.** Every allocated page is checked to still be zero (freed pages are zeroed since hardening 2), in build `1796221647`. On the phone, a write into a freed page now ends in `BUG()` at the next allocation; build 43 handed the dirty page out. Cost about 1.5% on an allocation-heavy benchmark.
   - hardening 15: **done 2026-12-02.** A slab object freed to the wrong cache, and any KFENCE report, now stop the kernel (`BUG_ON_DATA_CORRUPTION`) in build `1796226872`; build 44 only warned and carried on.
   - hardening 16: **done 2026-12-05.** Forced module signing (sha256, our own key) ships in build `1796481062`. On the phone, unsigned, wrong-key and tampered modules are refused and a signed one loads; build 45 loaded an unsigned one. The first try (build `1796474786`, never published) stalled at the boot logo: the ROM build stripped the signatures off every vendor_dlkm module (fixed by device patch 0024).
   - hardening 17: **done 2026-12-06.** The lockdown LSM in confidentiality mode ships in build `1796509145`. On the phone, BPF programs that read kernel memory or write user memory are refused, kprobes and writable debugfs files are refused, and tracefs is empty. It starts at `security_init()` rather than with GrapheneOS's `_EARLY`: with `_EARLY` (build `1796492025`, never published) the kernel refused the bootloader's ramoops address and hung at boot.
   - lists A (config) and B (code) are done. Left: list C, which needs GrapheneOS userspace and pairs with phase 3, and a Google merge each release cycle.
10. **Pixel look and feel**: Pixel fonts, sounds, clocks, ThemePicker and optionally Pixel Launcher, from PixelOS's Pixel vendor repos. Details in the section below.
11. **Built-in WireGuard and AmneziaWG VPN profiles**: kernel tunnels driven by the OS, no app and no root. See [Phase 11](#phase-11-built-in-wireguard-and-amneziawg-vpn) below.

## Phase 6: pi with free access to the system

No mature project combines an on-device coding agent with privileged control of the system. The pieces exist:

- **pi** ([earendil-works/pi](https://github.com/earendil-works/pi), MIT) officially supports Termux on Node 22. Custom tools plug in through MCP or `pi.registerTool` extensions, and extensions can intercept tool calls.
- **Phone-use agents** mostly drive the phone from a PC over adb (mobile-mcp, Mobilerun, AutoGLM, Mobile-Agent).
- **On-device MCP servers with system access** are all hobby projects with fewer than 50 stars.
- **Shizuku** has had no release since 2025-05.

Building the ROM ourselves lets us fill the gap properly:

1. **pi in Termux**, shipped with the ROM: Termux, Termux:API, Node 22.
2. **An agent bridge**: a priv-app signed with our platform key, running an MCP server on the phone that only the Termux uid (or a token holder) may connect to. It calls framework APIs directly:
   - Settings, including Secure and Global (`WRITE_SECURE_SETTINGS`)
   - installing and removing packages, granting permissions
   - force-stopping and starting apps
   - content providers
   - `INJECT_EVENTS` input and screenshots
   - its own AccessibilityService, enabled by default, for the UI tree
3. **A built-in Shizuku replacement**: an init service in its own SELinux domain that runs `cmd`, `pm`, `am` and `settings` at shell-uid level. This avoids depending on unmaintained Shizuku.
4. **Computer Control** (Android 17) for automating apps on a background virtual display.
   - `LineageOS/android_frameworks_base@lineage-24.0` has `libs/computercontrol/`.
   - It declares `ACCESS_COMPUTER_CONTROL` as `internal|privileged`, behind the flag `android.companion.virtualdevice.flags.computer_control_access`.
   - As the ROM builder we can grant it through `privapp-permissions` and give the bridge the assistant role.
   - **Open question:** whether its allowlists and the `com.android.extensions.computercontrol` extension work from LineageOS sources, or need Google components.
5. **Safety.** The bridge controls the whole phone, and anything the agent reads (pages, notifications, messages) can attempt prompt injection. So:
   - a pi extension asks for confirmation before installs, permission grants and risky settings changes
   - every bridge call is logged
   - optionally, the agent runs in its own Android user

## Phase 10: Pixel look and feel

PixelOS's Pixel features are a separate layer of Google binaries extracted from Pixel firmware, not part of its base. `vendor/custom/config/pixel.mk` in [PixelOS-AOSP/android_vendor_custom](https://github.com/PixelOS-AOSP/android_vendor_custom/blob/seventeen/config/pixel.mk) pulls them from public GitLab repos (`gitlab.com/PixelOS-AOSP/proprietary_vendor_pixel_*`, all with `seventeen` branches, checked 2026-11-09):

| Repo | What | Plan |
|---|---|---|
| `gsans`, `sounds`, `clocks` | Google Sans font, ringtones/notification sounds/wallpapers, lock-screen clocks | Add. Plain files and small APKs. |
| `themepicker` | Pixel wallpaper and style picker | Add. Uses the framework's theming, which LineageOS has. |
| `launcher` | Pixel Launcher | Optional, behind a build flag. As recents provider it needs framework config, and its search bar expects the Google app. Test it alongside GmsCompat. |
| `gms-17` | Google apps as privileged system apps | **Left out.** It contradicts GmsCompat's sandboxed Play. |

- These are Google's proprietary files. They are pulled into the tree at build time through the local manifest (with `android_vendor_pixel_extract-utils`), and never committed to this repo.
- Pixel-hardware features (Call Screen, Now Playing, Tensor camera processing) don't work on any non-Pixel phone.

## Phase 11: built-in WireGuard and AmneziaWG VPN

**Goal:** WireGuard and AmneziaWG as VPN types in Settings → VPN, next to IKEv2, run by the OS on kernel interfaces. No VPN app and no root. Always-on, lockdown and per-app VPN work as they do for IKEv2.

**Why it is new work** (checked 2026-12-06):
- AOSP has no WireGuard VPN type. Our Android 17 `VpnProfile` stops at type 9 (PPTP, L2TP/IPsec, IPsec XAuth/hybrid, IKEv2), and nothing in the framework's networking code or Settings' VPN screens mentions WireGuard.
- GrapheneOS doesn't plan it: [os-issue-tracker#2740](https://github.com/GrapheneOS/os-issue-tracker/issues/2740), open since 2023, says "we expect Android to implement it".
- No other ROM found has it.
- Today every WireGuard or AmneziaWG VPN on Android runs in an app. The apps' kernel backends (`WgQuickBackend`, `AwgQuickBackend`) need `su`. Without root they use the userspace Go implementation behind `VpnService`, so the kernel WireGuard we ship (`CONFIG_WIREGUARD=y`) goes unused.

**AmneziaWG** is WireGuard with traffic obfuscation (junk packets, padded handshakes, custom header values, protocol-mimicking packets in newer versions). The [kernel module](https://github.com/amnezia-vpn/amneziawg-linux-kernel-module) (GPLv2) is maintained, with "AWG 3.1" features as of 2026-11.
- On 5.10 it uses the kernel's crypto library, and our kernel already builds in everything it needs: curve25519, chacha20poly1305, blake2s, UDP tunnels and `dst_cache`.
- It has its own Kconfig (`CONFIG_AMNEZIAWG`).
- **It must be a loadable module.** It keeps upstream WireGuard's internal symbol names (`wg_noise_init` and so on), so built in next to `CONFIG_WIREGUARD=y` it would not link.

**Design, layer by layer:**
1. **Kernel:**
   - AmneziaWG added to our kernel fork as `drivers/net/amneziawg` and built as a module. The kernel build signs it with our module key, which forced signing requires.
   - Loaded at boot from the vendor_dlkm module list: Android has no `modprobe` helper for on-demand loading.
   - WireGuard is already built in.
2. **netd:** new `INetd` methods to create, configure and delete WireGuard and AmneziaWG interfaces over generic netlink (family `wireguard` or `amneziawg`, the same message layout plus AmneziaWG's extra attributes). netd already creates interfaces for other VPN types. Two details:
   - The tunnel's own UDP socket gets the underlying network's fwmark, with "protected from VPN" set, so that under lockdown the encrypted packets leave on the physical network and nothing else does. WireGuard has a per-interface `fwmark` setting for this.
   - Endpoint roaming follows the underlying network.
3. **SELinux:** netd's generic-netlink access to the two families; nothing for apps.
4. **Framework:**
   - New `VpnProfile` types (WireGuard, AmneziaWG), with private keys in the keystore as IKEv2 keys are.
   - In `Vpn.java`, a runner modelled on `IkeV2VpnRunner`: track the underlying network, set up the interface through netd, register the `NetworkAgent` (`agentConnect`), and rebuild on network change.
   - Status: handshake age and transfer counts.
5. **Settings:** the profile editor (keys, addresses, DNS, peers, allowed IPs, endpoint, keepalive, MTU, plus AmneziaWG's parameters), and import of a `wg-quick`/`awg-quick` config file or QR code.

**Order:** WireGuard end to end first. AmneziaWG then reuses everything: the module, a second netlink family, its parameters in the profile and the editor.

**Proof:**
- A test server on the LAN (WireGuard and AmneziaWG) from the build host.
- A handshake and traffic through the tunnel.
- The lockdown leak suite (`vpncheck.sh`) run against the built-in VPN: nothing outside the tunnel but its own UDP.
- Always-on across a reboot, network changes (Wi-Fi off and on), and per-app VPN.
- Battery and throughput measured against the WireGuard app's userspace backend, the expected gain.

**Protocol versions: the latest only** (owner, 2026-12-06).
- AmneziaWG tracks the current protocol. As of 2026-12-06 that is **3.1** in all four upstream projects: kernel module `v3.1.20261113`, `amneziawg-go` `v3.1.20261116`, `amneziawg-tools` `v3.1.20260812`, Android app `v3.1.20260814`.
- No compatibility with older AmneziaWG protocol versions.
- Each kernel module update moves the profile fields and the editor to whatever the new version adds.
- Plain WireGuard is a single protocol; nothing to choose.

**Open questions:**
- Whether AmneziaWG 3.1's packet types need anything beyond netlink attributes.
- Whether `IpSecService`'s tunnel interface accounting needs a WireGuard counterpart.

## Location

GrapheneOS's sandboxed Play gets locations in three layers. All three are ported ([06-gmscompat-port.md](06-gmscompat-port.md#location-follow-up-2026-11-16) has the commit list and what had to change).

1. **GmsCompat reroutes Play-services location calls to the OS location service**, so Google's location service never sees them. Ported with phase 2 and working: a Maps request reaches the OS `gps` provider.
2. **Network location from GrapheneOS's own provider**, the NetworkLocation app ([platform_packages_apps_NetworkLocation](https://github.com/GrapheneOS/platform_packages_apps_NetworkLocation)). It does Wi-Fi positioning against Apple's Wi-Fi location database, queried through GrapheneOS's proxy (TLS 1.3 only). It's opt-in in Settings › Location › Location services. Without it a position needs a GPS fix, which indoors usually means none. **Ported and verified (2026-11-17):** NetworkLocation holds its default permissions, and indoors a fix arrives about 30 s after boot at ~10 m accuracy (cell towers alone gave ~1.4 km). Two fixes beyond GrapheneOS's list were needed: the GrapheneOS Wi-Fi commits `eedb2526ab` and `64320f62bd` (every Wi-Fi scan was refused without them), and `patches/vendor_lineage/0001`, because LineageOS's overlay replaced the framework's `config_locationProviderPackageNames`.
3. **GNSS assistance through GrapheneOS's servers**: SUPL (`1259408b52`) and PSDS (`f47b691b97`) settings, plus `bd75ca83e6` (don't send the IMSI or phone number to the SUPL server), and their Settings pages (`d186cdd504`, `a2144665cd`). **Ported**, except `bd75ca83e6` (LineageOS has its own version) and with PSDS adapted to LineageOS's Assisted GPS switch. **Still to check on this phone:** GrapheneOS wrote these for Pixel GNSS stacks; MediaTek's `mnld` reads SUPL from its own vendor configuration (`agps_profiles_conf2.xml`), so the settings may need a vendor-side counterpart to take effect.

Each piece goes through the same dependency closure and reference checks as the GmsCompat port ([06-gmscompat-port.md](06-gmscompat-port.md)). It's checked on the phone indoors (Wi-Fi fix within seconds) and outdoors (GPS fix, time to first fix).

## Apps outside the image

None of these are in the system image. [AppSetup](10-appsetup.md) installs them on first run and keeps them updated, each pinned to its signing certificate. That keeps the full OTA under GitHub's 2 GiB file limit: Titanium alone is 335 MB.

**[Titanium Browser](https://github.com/jqssun/android-titanium-browser)**
- About 3.1k stars, GPL-2.0, releases every few days. Chromium, based on GrapheneOS Vanadium, with extension support.
- AppSetup installs the arm64 GitHub release with its author's signature, and is its only updater.
- It replaces the browser only. The system WebView is handled separately in phase 3.

**Termux and Termux:API** (phase 6 needs them)
- From F-Droid, not GitHub. Termux's GitHub builds are signed with a test key whose private half is public in termux-app, so a pin on it would protect nothing, and any app signed with it could join Termux's shared `com.termux` UID. The phase 6 bridge plans to trust that UID.

**[Ovis](https://github.com/devswha/ovis)**
- About 1.9k stars, MIT. A chat and terminal client for [herdr](https://github.com/herdrdev/herdr), a Rust runtime that hosts coding agents, including pi, in panes.
- Designed for a PC-side server with the phone as a remote client.
- The Android app (`sh.ovis.app`, Capacitor, in `app/android`) is only a Play Store beta with no APK release, so we **build it from source**, sign it with our own key, publish it as a release asset of this repo, and add it to AppSetup pinned to that key.

Running Ovis against an agent **on the phone** has two unsupported pieces:
- herdr's installer deliberately rejects Android. Its Linux arm64 binary was reported working in F-Droid Termux at v0.8.2 ([herdr #3857](https://github.com/herdrdev/herdr/issues/3857)), but not officially.
- The Ovis server is Bun, which has no native Android/bionic build.

The planned route is herdr plus the Ovis server inside a proot Debian in Termux, with the Ovis app connecting to `localhost:7317`. AppSetup can start that setup in Termux through its `RUN_COMMAND` intent once Termux is installed.

**AppSetup follow-ups**
- Ovis: **done 2026-11-21.** Built from source in CI, signed with our `ovis` key, published as an `ovis-v*` release, pinned in AppSetup ([10-appsetup.md](10-appsetup.md#ovis-built-from-source)).
- AppSetup icon and **App policies** with uBlock Origin in Titanium: **done, build 69** (`1797769725`, published 2026-12-20), proven on the phone ([10-appsetup.md](10-appsetup.md#app-policies)). After the OTA the launcher kept a blank cached icon for AppSetup, because the app's versionCode never changed (see 10-appsetup.md); device patch 0028 fixes that from the next build.
- Play links: Aurora's anonymous accounts can miss apps that Play offers only in some countries; signing in to sandboxed Play avoids that (verified 2026-12-20).
- herdr and the Ovis server: a setup step that AppSetup starts in Termux (`RUN_COMMAND`, which needs Termux's `allow-external-apps`). It installs proot Debian, then herdr and the Ovis server, with checksums.
- Play links: optionally make Aurora Store the handler for Play links on a fresh install. On 2026-11-16 this was set by hand: `pm set-app-links-user-selection` for `play.google.com` and `market.android.com`, plus "Always" in the chooser for `market://`.
 The same app also reaches pi on a PC. Both are unverified on Android 17 until tested on the phone.
