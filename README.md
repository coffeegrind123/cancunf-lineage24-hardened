<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/logo-dark.svg">
    <img src="assets/logo/logo-light.svg" alt="cancunf-lineage24-hardened logo" width="360">
  </picture>
</p>

# cancunf-lineage24-hardened

A LineageOS 24 (Android 17) build for the **moto g54 5G** (XT2343-2, `cancunf`, MediaTek Dimensity 7020 / MT6855), hardened with what GrapheneOS's work allows on this hardware. It also covers the full stock backup taken before any of it.

| Area | Status |
|---|---|
| Full stock backup, both slots, all partitions except userdata | done, hash-verified, factory `boot_a` proven against signed vbmeta |
| Restore tooling (fastboot set + root-only per-device partitions) | done; `boot_a` restore used for real |
| Bootloader unlock + temporary root (Magisk v27.0) | done; v28+ is refused by this bootloader, see [docs/03-root.md](docs/03-root.md) |
| Build host on Windows/WSL2 with a hard memory cap | done; Android 17 analysis runs with zram, see [docs/04-build-host.md](docs/04-build-host.md) |
| Plain LineageOS 24 for cancunf | done: release-signed builds run on the phone; hardware checked without a SIM (sensors, cameras, Wi-Fi, BT, NFC, GNSS, audio, modem). The first build bootlooped on a missing thermal-HAL library, fixed by device patch 0015; see [docs/09-first-install.md](docs/09-first-install.md). Port fixes in [docs/04-build-host.md](docs/04-build-host.md#our-changes-to-synced-trees) |
| Release keys and signing | done: [`build/keys.sh`](build/keys.sh), [`build/sign.sh`](build/sign.sh); keys stay on the build disk |
| GrapheneOS GmsCompat (sandboxed Google Play) | ported and running: GmsCore runs sandboxed, FCM registers, location requests are rerouted to the OS, and GrapheneOS's network location provider gives indoor fixes. Play Store sign-in and installs work (build 68, 2026-12-20). Next: FCM delivery. [docs/06-gmscompat-port.md](docs/06-gmscompat-port.md), [docs/05-plan.md](docs/05-plan.md#location) |
| GrapheneOS hardening, as far as hardware allows | kernel: GrapheneOS's config and code hardening done (phase 9, seventeen features), see the kernel row; framework (phase 3): the window manager PID/UID fix in build 52; the VPN lockdown leak fixes in build 54 (multicast, `SO_BINDTODEVICE` and NSD leaks closed, measured with a capture on Wi-Fi); nine GrapheneOS fixes of upstream bugs in build 55 (among them APN reads and ContactsProvider subqueries refused for apps targeting old SDKs, a PiP use-after-free, and the `RecoverySystem` signature check); bionic thread layout in build 57 (a random guard gap between each thread's stack and its `pthread_internal_t` and static TLS, a randomised stack top, 8 MiB default stacks); bionic libc internals in build 58 (stack guard read-only, zeroed leading canary byte, XOR-mangled thread-local destructors, write-protected `pthread_atfork` handlers, blocking `getentropy` with no `/dev/urandom` fallback, a real `explicit_bzero`); no `brk`/`sbrk` in build 59 (the legacy heap calls always fail; no vendor binary uses them); link and file-spoofing protections (`fs.protected_*`) and `nosuid,nodev,noexec` on `/proc` and `/sys` in build 60; no `execmem` for the zygotes in build 61 (they can't create anonymous executable memory; the JIT keeps working); package and install policy in build 62 (no instant apps, no adoptable storage, system app updates need fs-verity and a higher versionCode and are rechecked at every boot, no install pre-approval, app visibility filtering can't be turned off, the install dialog can't be dismissed by a stray tap); users and lock screen in build 63 (user IDs never reused, across reboots too; users can't be added from the lock screen; biometric lockouts permanent until the PIN, fingerprint after 5 tries; passwords up to 128 characters; notification contents hidden on the lock screen for new users; heap cleared after locking); privacy defaults in build 64 (apps never receive the hardware serial, no build fingerprint in screenshots, the SUPL server never gets the IMSI or phone number, no automatic location grant to the browser, no DHCP hostname, no hardware keepalives for unprivileged apps); dialog and caller checks in build 65 (Allow and Activate buttons in the USB debugging, permission and device admin dialogs ignore taps for their first second, apps can't set custom animations on other apps' screens, camera extensions and telephony services must be system apps); the ART JIT off in build 66 (everything compiled ahead of time, so no process needs to create executable memory, and `system_server` starts straight in its own SELinux domain; apps start about 25-30% faster, installs are slower and compiled code takes about 1.7 GiB more storage); auto-reboot in build 67 (the phone reboots after a set time locked, 18 h by default, set in Safety Center -> Exploit protection); Wi-Fi, Bluetooth and NFC auto-off timers ported for the next build; PIN scrambling in build 68 (one setting scrambles the lock screen PIN pad with a new `SecureRandom` layout on every appearance, the SIM PIN/PUK pad and the biometric prompt's PIN pad too, stored in a protected setting apps can't read); see [docs/05](docs/05-plan.md#phase-3-framework-hardening-sorted). Also fixed: an intermittent boot-time `system_server` abort on codec limits (build 53) |
| Root-free Play Integrity support | planned (phase 4) |
| VoLTE calls / SMS | phase 5. No SIM yet, so only the no-SIM half can be verified |
| pi coding agent with system access (privileged bridge, Computer Control) | planned (phase 6) |
| Apps outside the image (sandboxed Play, Aurora Store, F-Droid, Termux, Titanium Browser, Ovis built from source) | AppSetup installs and updates them, each pinned to its signing certificate: [docs/10-appsetup.md](docs/10-appsetup.md). From build 69 it also lists the ROM's app policies: Titanium gets uBlock Origin with our merged blocklist (the owner's AdGuard set, about 1.1 million domains, rebuilt daily), switchable off in AppSetup ([details](docs/10-appsetup.md#app-policies)) |
| OTA updates from GitHub releases, periodic re-port | running with the LineageOS Updater: one feed for every build, incrementals from the three newest older builds, streamed installs, both full and incremental verified on the phone. Since build 68 it also has GrapheneOS's Updater features (automatic installs, which don't work before build 71, full OTA after a failed incremental, install errors shown and retried, TLS 1.3 only, downloads checked against the feed) and reads only a feed signed with our key, refusing one for another device, older than the last, or expired (all proven on the phone except automatic installs, which wait for the next build). Runbook in [docs/07-maintenance.md](docs/07-maintenance.md) |
| System-wide DNS filter (ads, trackers, malicious sites) without root or the VPN slot | in build 70, off by default, proven on the phone: [docs/11-dns-filter.md](docs/11-dns-filter.md) |
| Built-in WireGuard and AmneziaWG VPN types (kernel tunnels run by the OS, no app or root) | planned (phase 11), see [docs/05](docs/05-plan.md#phase-11-built-in-wireguard-and-amneziawg-vpn) |
| Pixel look and feel (fonts, sounds, clocks, ThemePicker, optional Pixel Launcher) from PixelOS's Pixel repos | planned (phase 10) |
| Own kernel ([repo](https://github.com/coffeegrind123/kernel_motorola_cancunf)): Google `android12-5.10` fixes plus GrapheneOS hardening | our build of DragonHeart ships since build `1795969096` (2026-11-29); merged with Google `android12-5.10` at 5.10.272 since build `1795987518`; GrapheneOS hardening (phase 9): kernel stack offset randomisation since build `1796036485`; zeroing of freed memory and of memory at early boot since build `1796048360`; BPF JIT constant blinding for every program since build `1796059610`; no line-discipline module autoload since build `1796069674`; no `binfmt_misc` since build `1796108828`; no TIPC since build `1796114186`; restricted sysrq since build `1796122421`; no memory hotplug and a randomized linear map since build `1796128521`; maximum mmap and stack randomization since build `1796144789`; credential and scatterlist checks since build `1796154416`; slab canaries since build `1796196197`; the softirq table, slab state and sysctl bounds read-only after boot since build `1796205546`; randomized low bits of the heap start and argument block since build `1796215254`; freed pages verified still zero at allocation since build `1796221647`; wrong-cache frees and KFENCE reports stop the kernel since build `1796226872`; only modules signed with our key load since build `1796481062`; the lockdown LSM in confidentiality mode (no kernel memory reads or writes from root, no tracing, kprobes or writable debugfs) since build `1796509145`, [docs/08-kernel.md](docs/08-kernel.md) |

## Docs

1. [Stock backup and restore](docs/01-backup.md): what was dumped, how it was verified, and how to put it back.
2. [Windows fastboot with a Motorola bootloader](docs/02-windows-fastboot.md): the Zadig driver plus the interface GUID that `fastboot.exe` needs, driving adb from Docker, and adb over Wi-Fi.
3. [Unlock and root](docs/03-root.md): the unlock, why v28+ Magisk images fail with `Preflash validation failed`, and the v27.0 route.
4. [Build host](docs/04-build-host.md): an ext4 VHDX on a spare drive, a Docker volume on the raw device, and a cgroup-capped build container.
5. [Plan](docs/05-plan.md): why a device build rather than a GSI, the GrapheneOS port survey, and the banking limits.
6. [GmsCompat port](docs/06-gmscompat-port.md): what was ported from GrapheneOS for sandboxed Google Play, how the commit list was found, and every adaptation.
7. [Maintenance](docs/07-maintenance.md): which layers get security fixes and from where, release keys, the periodic update procedure, and OTA delivery from GitHub.
8. [Kernel](docs/08-kernel.md): our DragonHeart-based kernel, how GrapheneOS's 93 kernel hardening commits sort for 5.10, and the per-release kernel procedure.
9. [First install](docs/09-first-install.md): the install route that worked (SD card, not sideload), open recovery issues, and how the bootloop was diagnosed without adb.
10. [AppSetup](docs/10-appsetup.md): the first-run installer and updater, its sources and pinned signing certificates.
11. [DNS filter](docs/11-dns-filter.md): blocks ads, trackers and malicious sites for every app, without root or a VPN.

## Layout

```
scripts/backup/device-dump.sh        on-phone (root): image every partition, freeze rw filesystems, hash
scripts/restore/restore-fastboot.ps1 Windows: verified fastboot restore of the firmware set, both slots
scripts/restore/device-restore.sh    on-phone (root): restore nvdata/persist/... with readback verification
scripts/windows/*.ps1                fastboot GUID fix, build-disk creation and re-attach
build/                               Dockerfile, local manifest, sync, survey and capped build scripts
build/ensure-volume.sh               points the lineage-build Docker volume at the build disk (run first)
build/kernel.sh, Dockerfile.kernel   our kernel: capped build, then a package with a symbol-closure check
build/zram.sh                        compressed RAM swap for the VM, which Android 17's analysis needs
build/cachedrop.sh                   drops the VM page cache during a build when free memory runs low
build/keys.sh, build/sign.sh         release keys (on the build disk only) and release signing
build/preflight.sh                   compiles the changed modules first, so errors show before the full build
build/soong-prune.py                 generates the device's Soong prune list
build/debug-sign.sh                  signed DEBUG OTA: the build plus an overlay of extra files
build/publish.sh                     GitHub release + Updater feed (incremental.sh, feed.py)
build/ovis-publish.sh                signs a CI-built Ovis APK and publishes it for AppSetup
build/ubo-publish.sh, build/ubo/     repacks uBlock Origin with our list, signs it (CRX3), publishes it for Titanium
lists/                               the merged blocklist: sources, merger and its tests (published daily by CI)
tests/dns-filter/                    CI tests of the DNS filter, taken straight from the patches
debug/sdlog/                         debug overlay: boot logs to /metadata, copied to the SD card by recovery
patches/<project>/                   our commits on top of the synced trees (build/apply-patches.sh)
assets/logo/                         the logo, and the generator for every OS asset that showed the LineageOS logo
```

Nothing device-unique is in this repository: no images, serials, IMEIs or unlock data. Your own dump is yours to keep private, because it contains your IMEI, calibration data and device keys.

## Related work

All sources used so far: [REFERENCES.md](REFERENCES.md).

- [groxaxo/moto-g54-android17-lineageos24](https://github.com/groxaxo/moto-g54-android17-lineageos24): a LineageOS 24 GSI on cancunf via DSU. It registered IMS but calls were never tested. This repo takes the device-tree route instead ([why](docs/05-plan.md#why-not-a-gsi)).
- Device trees: [yaap/device_motorola_cancunf](https://github.com/yaap/device_motorola_cancunf) and [PixelOS-Devices/android_device_motorola_cancunf](https://github.com/PixelOS-Devices/android_device_motorola_cancunf), `seventeen` branches.
- [GrapheneOS](https://grapheneos.org): the source of GmsCompat and the hardening.
