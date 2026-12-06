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
| Kernel | our build of DragonHeart (fork [kernel_motorola_cancunf](https://github.com/coffeegrind123/kernel_motorola_cancunf)), as prebuilts in our fork of YAAP's `device_motorola_cancunf-kernel`, branch `cancunf-lineage24` ([08-kernel.md](08-kernel.md)) |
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
   - still to verify: FCM delivery of a real message (needs a sender with Firebase credentials), Play Store sign-in and an install, and the Play Integrity verdict (expected to fail until phase 4).
   - location: **done 2026-11-17**. GrapheneOS's network location provider, its settings and the Wi-Fi scan fixes are ported ([06-gmscompat-port.md](06-gmscompat-port.md#location-follow-up-2026-11-16)). Indoors, a network fix arrives about 30 s after boot at ~10 m accuracy (details in "Location" below).
3. **Hardening**, one feature per build, each verified on the phone.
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
- herdr and the Ovis server: a setup step that AppSetup starts in Termux (`RUN_COMMAND`, which needs Termux's `allow-external-apps`). It installs proot Debian, then herdr and the Ovis server, with checksums.
- Play links: optionally make Aurora Store the handler for Play links on a fresh install. On 2026-11-16 this was set by hand: `pm set-app-links-user-selection` for `play.google.com` and `market.android.com`, plus "Always" in the chooser for `market://`.
 The same app also reaches pi on a PC. Both are unverified on Android 17 until tested on the phone.
