# Build host: Windows + WSL2 + Docker Desktop

The host is a Ryzen 9 3900X with 32 GB of RAM. The WSL VM is capped at 22 GB of memory and is shared with other workloads. The NVMe is nearly full; a 10 TB HDD has space. Android builds in that VM have twice exhausted memory and swap and taken Docker Desktop down. The setup below is built so that only the build can die, and so that Android 17's 30 GB analysis still completes.

## Disk: ext4 inside a VHDX on the spare drive

[`scripts/windows/make-build-disk.ps1`](../scripts/windows/make-build-disk.ps1) (elevated):

1. `diskpart`: create an expanding VHDX (default 600 GB maximum) on the spare drive.
2. `wsl --mount --vhd … --bare`, then identify the new block device by diffing `lsblk` before and after.
   - Only that device is formatted.
   - Physical Windows drives are never exposed to WSL as block devices.
3. `mkfs.ext4 -L lineage -m 0` on it.
4. `wsl --mount --vhd … --name lineage`, which gives `/mnt/wsl/lineage` in every WSL distro.

Not NTFS or the 9p mount: Android's build does millions of small-file operations. Not the nearly full NVMe either. The trade-off is that an HDD makes the first build slow.

The attachment does not survive a reboot or `wsl --shutdown`. Re-attach with [`attach-build-disk.ps1`](../scripts/windows/attach-build-disk.ps1).

## Docker sees it as a raw device, not a path

A bind mount of `/mnt/wsl/lineage` into a Docker Desktop container **does not reach the disk**. The daemon has its own mount namespace, and there the path is an empty directory on Docker's own 127 MB disk. Verified with `df`: `/dev/sde 127M` instead of the 590 GB disk.

All WSL distros and Docker Desktop share one VM kernel, so the VHDX is visible to the daemon as a block device. A `local`-driver volume mounts it directly:

```sh
docker volume create --driver local --opt type=ext4 --opt device=/dev/sdX --opt o=noatime lineage-build
```

[`build/ensure-volume.sh`](../build/ensure-volume.sh) finds the device by filesystem label and recreates the volume when the letter moves. Run it before every use: a volume pointing at a stale `/dev/sdX` would mount some other disk.

## Memory: Soong analysis needs zram

**Android 17's Soong analysis does not fit in this VM.** Measured on this tree:
- `soong_build` alone needs over 30 GB: about 8 GB in RAM plus 26 GB swapped. AOSP's stated minimum is 64 GB of RAM.
- A heap profile taken inside the cap showed module variants at about half the live heap and build actions at most of the rest, still growing when the ninja file was being written.
- **Nothing within reach of a memory cap gets it under 12 GB:**
  - incremental analysis is already off with Kati
  - `GOMEMLIMIT` only slows growth
  - pruning a fifth of the `Android.bp` files and dropping Windows host variants saved little
  - Android 17's on-demand variants are forced off with Kati, and forcing them on broke Kati
- **Disk swap froze the whole VM**: every Go GC cycle walks the entire heap, so paging it through a VHDX stalls everything. At the cgroup limit without swap, the kernel evicts file cache for minutes instead of OOM-killing.

**What works: zram as the VM's only swap.**
- [`build/zram.sh`](../build/zram.sh) `on` loads the zram module (the WSL kernel ships it; there is no zswap), makes a 40 GB zram device the only swap, and swaps the VHDX swap off. This is runtime only, so run it again after any VM restart.
- lzo-rle compresses Soong's heap about 4:1.
- Analysis of the full tree takes about 25 minutes and completes; `m nothing` takes about 28.

[`build/build.sh`](../build/build.sh) detects zram and switches to:
- **`--memory=8g`, `--memory-swap=44g`.** The 36 GiB swap share stays below the zram total; peak use measured was 26 GB.
- **`GOGC=30`.** Every page of the heap ends up swapped, so trading GC CPU for a smaller heap pays.
- **`-j5`.** siso holds about 5 GB of graph, and every javac gets a 4 GB heap. At `-j10` the Java-heavy part thrashed (57% full memory stall for an hour); at `-j5` stall stayed under 1%.
- **Two watchdogs.**
  - Kill on sustained cgroup memory pressure (`PSI_KILL`, 45% "full" for 60 s; healthy zram runs sit at 8–20%).
  - Kill when the VM's own `MemAvailable` stays under 700 MB for 30 s. `/proc/meminfo` inside the container is the VM's.
- A memory trace (cgroup usage plus the three largest processes, every 10 s) next to each build log.

Without zram it falls back to `--memory=12g` with no swap, which cannot finish analysis but cannot take the VM down either.

Always set:
- **`NINJA_HIGHMEM_NUM_JOBS=1`.** Soong sizes its highmem pool from `/proc/meminfo` (`build/soong/ui/build/config.go`, `HighmemParallel()`), which inside a container still shows the whole VM.
- `--cpus=10`, low CPU shares and `nice`.
- Dex preopt is always on: the ART JIT is off, so system code must be compiled ahead of time (phase 3 B5b). Builds before 66 used `WITH_DEXPREOPT=false`.
- ccache on the same disk.

**Build-system fixes this needed** (our `patches/build_*`):
- **blueprint:** `SourceRootDirAllowed` sorted the shared prefix list on every lookup from parallel parse goroutines. With a long prune list, the race made skipped files get parsed. It now sorts once.
- **blueprint:** optional periodic heap dumps (`SOONG_PERIODIC_MEMPROFILE`), because `--memprofile` is only written when analysis finishes.
- **soong:** forward `GOMEMLIMIT`, `GOGC` and `GODEBUG` to `soong_build`, which otherwise runs with an empty environment.
- **soong:** give the KSP client kotlinc's 8 GB heap. The JVM default inside the cgroup, a quarter of 8 GiB, ran out on SystemUI.
- **make:** `DISABLE_HOST_CROSS_WINDOWS=true` drops the Windows host variants.
- **soong:** give metalava a 4 GiB heap. With the JVM default (a quarter of the container cap) the API stubs ran out of heap once the GmsCompat port added system APIs.

**Pruning.** [`build/soong-prune.py`](../build/soong-prune.py) writes the device's `soong-prune.mk` (`PRODUCT_SOURCE_ROOT_DIRS`). It skips CTS, automotive, Qualcomm and test trees, splitting directories until nothing kept still references a pruned module. Three things to know about blueprint's matching:
- Prefixes are plain string prefixes, so directories need a trailing slash.
- A namespace-declaring `Android.bp` must never be pruned on its own.
- Implicit module-type dependencies (a tradefed suite's `<name>-tradefed-tests`) and `":name"` source references must count as uses.

**If the VM dies mid-build:**
- siso records steps as done whose output never reached the disk. Delete everything in `out/` written in the minutes before the crash.
- siso skips rewriting a response file it believes is unchanged, so crash-truncated `.rsp` files come back empty: links fail with "undefined symbol: main" and archives come out empty. Delete every `.rsp` under `out/`. That re-runs every step that uses one, about 6 hours here.

On 2026-11-12 a Windows Update install of WSL 3.0.5.0 killed the VM mid-build. Pause updates while a long build runs.

[`build/sync.sh`](../build/sync.sh) runs `repo init` for `lineage-24.0` (`--depth=1 --git-lfs`), copies [`build/local_manifests/cancunf.xml`](../build/local_manifests/cancunf.xml) in, and syncs with 4 jobs. It runs at idle I/O priority so it doesn't swamp the HDD.

## Our changes to synced trees

Our changes live as `git format-patch` files in [`patches/<project>/`](../patches). [`build/apply-patches.sh`](../build/apply-patches.sh) re-applies them on a local `lineage` branch on top of the synced revision, so a later `repo sync` can move the base. Run it after every sync and before building.

The first patch replaces YAAP's product with `lineage_cancunf`. The rest port YAAP's June trees to LineageOS 24, each found by an actual build failure:

| Patch | What and why |
|---|---|
| device 0002, vendor 0001 | `hardware/mediatek/libaedv` is no longer its own Soong namespace |
| device 0003, vendor 0002 | the MediaTek `libmnl` blob clashes with `external/libmnl` (now `vendor_available`): renamed `libmnl_mtk` with `FIX_SONAME`, `mnld` relinked |
| device 0004 | keep the device USB gadget rc (`mediatek_gadget.use_custom_usb_gadget_rc`) |
| device 0005 | touch HAL ported from HIDL `vendor.lineage.touch@1.0` to AIDL |
| device 0006, vendor 0003 | `libformatter` clashes with a host Rust library (renamed `libformatter_mtk`); `libladder` and `wlan_assistant` now come from `hardware/mediatek` |
| device 0007 | Soong pruning (`soong-prune.mk`) |
| device 0008 | export the `power-libperfmgr` Soong namespace |
| device 0009, 0012 | MotoActions on the LineageOS SDK instead of YAAP framework classes; the pocket state now comes from the proximity sensor in the app; two doze strings LineageOS dropped |
| device 0010, 0011 | sepolicy: drop a type `sepolicy_vndr` now declares; label the camera app list with LineageOS's `camera2_extensions_prop` instead of a Qualcomm-only type |
| device 0013 | FCM target level 6 to 7: Android 17 has no level-6 framework matrix, so the OTA's VINTF check failed |
| device 0014, vendor 0004 | `libsink-mtk` (IMS video calls) gets LineageOS's `libaudioclient_shim` for an `AudioTrack` constructor Android 17 removed |
| DisplayFeatures 0001 | YAAP-only DC-dimming settings keys defined in the app (cancunf has no DC-dimming node) |

Later patches fix what the first installs found on the phone, or add features:

| Patch | What and why |
|---|---|
| device 0015 | export the `pixelstats` Soong namespace: `pixelatoms-cpp.so` was linked against but never installed, and the thermal HAL failed to load ([09-first-install.md](09-first-install.md)) |
| device 0016 | keep the UICC secure-element HAL instances in the SKU manifests; an empty override erased them |
| device 0017, 0019, 0021, vendor 0005 | `libcamhal_pad` pads large allocations in camerahalserver, because Motorola's ArcSoft low-light blob reads past large buffers. 0017 preloaded it, which never took effect (AT_SECURE strips `LD_PRELOAD`); 0019 and vendor 0005 link it as the blob's first `DT_NEEDED`; 0021 makes it `DF_1_GLOBAL` so the dlopened blob binds to it ([09-first-install.md](09-first-install.md)) |
| device 0018 | `lineage.updater.uri` points the Updater at our feed, `ota/feed.json` ([07-maintenance.md](07-maintenance.md#ota-delivery-from-github)) |
| Updater 0001 | label incremental entries as incremental and block one made from another build; the stock Updater called every entry "Full install". It also drops feed entries that don't apply to the running build, so one feed serves every build |
| device 0020, 0022, 0023 | AppSetup: first-run installer and updater for sandboxed Google Play, Aurora Store, F-Droid, Termux, Termux:API, Titanium Browser and Ovis (built from source, signed by us), each pinned to its signing certificate ([10-appsetup.md](10-appsetup.md)) |
| device 0024 | `BOARD_DO_NOT_STRIP_VENDOR_MODULES`: the kernel enforces module signatures, and the default copy into vendor_dlkm runs `llvm-strip`, which drops the appended signature. Build 46 shipped 173 unsigned modules and stalled at the boot logo ([08-kernel.md](08-kernel.md), "Hardening 16") |
| vendor/lineage 0001 | LineageOS's `config_locationProviderPackageNames` overlay replaced the framework list, so NetworkLocation got no default permission grants; the overlay now matches GrapheneOS's list (fused + NetworkLocation, no `com.google.android.gms`) ([06-gmscompat-port.md](06-gmscompat-port.md#location-follow-up-2026-11-16)) |
| update_engine 0001 | Backuptool's "has system been mounted R/W" check read the ext4 mount count even on erofs, where those bytes are part of the UUID. Every update then tried a R/W mount of erofs, which fails, and ran the script from an empty `/postinstall` ("Backuptool postinstall step failed. ret=32512"). It now checks the ext4 magic first. Verified 2026-11-21 on the install of `1795267521` from `1795264804`: both partitions logged `is not ext4`, then `Skipping backuptool scripts`, with no error |
| frameworks/base 0080 | phase 3 A1: the window manager PID/UID fix (GrapheneOS `ef402132a8`) ([05-plan.md](05-plan.md#a1-2026-12-06-window-manager-piduid-mixup)) |
| frameworks/base 0081 | `system_server` aborted at boot about one boot in 15 on contradictory video codec limits; the parse is now caught per codec and logged ([05-plan.md](05-plan.md#boot-time-codec-abort-2026-12-06-fixed-in-build-53)) |
| frameworks/base 0082, netd 0001-0003, Connectivity 0005-0009 | phase 3: GrapheneOS's VPN lockdown leak fixes (build 54); `system/netd` joined `apply-patches.sh` for these ([05-plan.md](05-plan.md#vpn-lockdown-leaks-2026-12-06-build-54)) |
| frameworks/base 0083-0089, adb 0001, ContactsProvider 0001 | phase 3: GrapheneOS's fixes of upstream bugs (build 55) ([05-plan.md](05-plan.md#grapheneos-fixes-of-upstream-bugs-2026-12-07-build-55)) |
| bionic 0002-0007 | phase 3 B1: thread stack and TLS layout (build 57) ([05-plan.md](05-plan.md#b1-bionic-stack-and-thread-layout-2026-12-07-build-57)) |
| bionic 0008-0015, abi-dumps_vndk 0001 | phase 3 B2: libc internals (build 58); the ABI dump follows bionic's changed headers ([05-plan.md](05-plan.md#b2-bionic-libc-internals-2026-12-08-build-58)) |
| bionic 0016 | phase 3 B3: `brk`/`sbrk` always fail (build 59) ([05-plan.md](05-plan.md#b3-bionic-no-brksbrk-2026-12-12-build-59)) |
| system/core 0001-0003, sepolicy 0002 | phase 3 B4: `fs.protected_*` and `nosuid,nodev,noexec` on `/proc` and `/sys` (build 60) ([05-plan.md](05-plan.md#b4-kernel-mitigations-set-at-boot-2026-12-12-build-60)) |
| sepolicy 0003 | phase 3 B5: no `execmem` for the zygotes (build 61) ([05-plan.md](05-plan.md#b5-selinux-no-execmem-for-the-zygotes-2026-12-13-build-61)) |
| frameworks/base 0090-0101, vold 0001 | phase 3 B6: package and install policy (build 62); `system/vold` joined `apply-patches.sh` for these ([05-plan.md](05-plan.md#b6-package-and-install-policy-2026-12-13-build-62)) |
| frameworks/base 0102-0110, Settings 0016 | phase 3 B7: users and lock screen (build 63); 0110 is ours, not GrapheneOS's ([05-plan.md](05-plan.md#b7-users-and-lock-screen-2026-12-13-build-63)) |
| frameworks/base 0111-0115, Permission 0003, Wifi 0005, Connectivity 0010 | phase 3 B8: privacy defaults (build 64) ([05-plan.md](05-plan.md#b8-privacy-defaults-2026-12-13-build-64)) |
| frameworks/base 0116-0118, Permission 0004, Settings 0017, opt/telephony 0003-0006 | phase 3 B9: dialog and caller checks (build 65) ([05-plan.md](05-plan.md#b9-dialog-and-caller-checks-2026-12-14-build-65)) |
| build/make 0010-0013, art 0003-0011, frameworks/base 0119-0121, sepolicy 0004 | phase 3 B5b: ART JIT off, dex preopt always on, GrapheneOS's dexopt policy, no `system_server_startup` domain (build 66) ([05-plan.md](05-plan.md#b5b-art-jit-off-then-no-system_server_startup-domain-2026-12-14-build-66)) |
| frameworks/base 0122-0123, system/core 0004-0005, sepolicy 0005-0006, Settings 0018-0020 | phase 3 C1: auto-reboot after a set time locked, with GrapheneOS's Exploit protection screen in Safety Center (build 67) ([05-plan.md](05-plan.md#c1-auto-reboot-2026-12-19-build-67)) |
| frameworks/base 0124-0125, Settings 0021-0023 | phase 3 C2: PIN scrambling, GrapheneOS's setting replacing LineageOS's own, reshuffled on every appearance with `SecureRandom` (build 68) ([05-plan.md](05-plan.md#c2-pin-scrambling-2026-12-20-build-68)) |
| Updater 0002-0009, device 0025 | GrapheneOS's Updater features ported into the LineageOS Updater, and the signed feed `ota/signed.json` (build 68) ([07-maintenance.md](07-maintenance.md)) |
| vendor/lineage 0002, bootable/recovery, LineageParts 0001, SetupWizard 0001, Updater 0010 | our logo in place of LineageOS's: boot animation, recovery, setup wizard, About phone (build 68); the Updater's device card from build 69 ([assets/logo](../assets/logo/README.md)) |
| lineage-sdk 0001 | Trust counts the user as onboarded, so no "Discover Trust" prompt (build 69) |
| device 0026 | AppSetup's own launcher icon (build 69) ([assets/logo](../assets/logo/README.md)) |
| frameworks/base 0126, device 0027 | ROM app policies: restrictions shipped in `system_ext` for apps no device admin manages, a switch each in AppSetup; Titanium's force-installs our uBlock Origin with our merged blocklist (build 69) ([10-appsetup.md](10-appsetup.md#app-policies)) |
| device 0028 | AppSetup sets its own versionCode, so the launcher refreshes its icon after an OTA (build 70) ([10-appsetup.md](10-appsetup.md#version-code)) |
| DnsResolver 0001, frameworks/base 0127, system/core 0006, sepolicy 0007, device 0029 | system-wide DNS filter: the resolver blocks names from compiled lists, for every app, without root or a VPN (build 70) ([11-dns-filter.md](11-dns-filter.md)) |
| frameworks/base 0128-0130, Nfc 0002-0004, Settings 0024-0027 | phase 3 C3: Wi-Fi, Bluetooth and NFC turn off after a set time unused, GrapheneOS's timers; NFC off and secure NFC on by default (build 70) ([05-plan.md](05-plan.md#c3-wi-fi-bluetooth-and-nfc-auto-off-2026-12-21-next-build)) |
| frameworks/base 0131-0138, frameworks/native 0002-0006, frameworks/av 0001-0002, libcore 0004, Connectivity 0011-0012, Permission 0005-0007, Settings 0028 | phase 3 C4: per-app Network and Sensors permissions, granted once to installed apps by our update step (build 71) |
| frameworks/av 0003 | GrapheneOS's fix for apps sending RTP past the VPN through the media server (build 71) |
| Updater 0011, 0012 | the automatic install finds its update; a new check interval reaches a check already scheduled (build 71) |
| GmsCompat port | phase 2: about 100 GrapheneOS commits in 22 projects plus the GmsCompat, LogViewer and config apps, then GrapheneOS's location stack (NetworkLocation, SUPL/PSDS/geocoder settings, Wi-Fi scan access) ([06-gmscompat-port.md](06-gmscompat-port.md)) |

Binary edits to vendor blobs (renames, `patchelf`) are not stored as patches, because this repo carries no proprietary files. `apply-patches.sh` performs them after the vendor patches, matching what `extract-files.py` would now produce. `BRANCH=<name>` lets a scratch worktree verify the series without moving the live branch: the whole series reproduces the built trees byte for byte.

Checked before writing it:
- **The ROM build compiles no kernel.** `TARGET_NO_KERNEL_OVERRIDE := true` makes LineageOS skip its whole `kernel.mk` logic, and the tree's own rule copies the prebuilt `Image.gz`. Since build 29 that prebuilt is our own kernel, built separately by [`build/kernel.sh`](../build/kernel.sh) ([08-kernel.md](08-kernel.md)).
- **The IMS app is already patched.** The vendor `ImsService.apk` has zero `TelephonyMetrics` references and declares `mediatek-ims-base`/`mediatek-ims-oem-plugin`, which is YAAP's patch 0006.
