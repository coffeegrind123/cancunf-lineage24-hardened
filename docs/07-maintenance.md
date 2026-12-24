# Maintenance: security updates, re-porting, OTA releases

The goal is a fresh, signed update every few months, or monthly when wanted. It is built from current sources, with GrapheneOS's changes re-ported, published as a GitHub release, and installed on the phone over the air.

## What gets security fixes, and from where

GrapheneOS ships almost weekly. Each release combines:
1. AOSP's monthly security patches
2. GrapheneOS's own fixes and hardening
3. Pixel firmware, driver and kernel updates
4. Vanadium updates

On this phone each layer has a different source and cadence:

| Layer | Source of fixes | How we get them |
|---|---|---|
| Android framework and system | LineageOS merges the monthly ASB into `lineage-24.0` | `repo sync` + rebuild. Monthly at best, and only when we release. |
| Ported GrapheneOS code (GmsCompat, hardening) | GrapheneOS `17` branches | Re-port at each release (below). GmsCompat commits landed weekly through October 2026. |
| Browser (Titanium) | Its author, every few days | Independent of the ROM, because it updates itself. The preload just has to keep the author's signature. |
| Kernel | Our [kernel_motorola_cancunf](https://github.com/coffeegrind123/kernel_motorola_cancunf) (DragonHeart base) | Each release: merge Google `android12-5.10` (security fixes plus 5.10 stable), DragonHeart's device commits, and GrapheneOS's hardening as it applies. See [08-kernel.md](08-kernel.md). Upstream 5.10 is maintained (5.10.274 on 2026-11-06); its end-of-life date is to be checked each cycle. |
| Vendor blobs (MediaTek and Motorola HALs, IMS, drivers) | Motorola firmware, currently `V1TDS35H.83-20-5-11` (Android 15), according to the header of `proprietary-files.txt` | Only when Motorola ships newer firmware and the blobs are re-extracted. |
| Firmware (preloader, lk, tee, gz, md1img modem, scp, sspm, ...) | Same Motorola build. The tree ships these images in `vendor/motorola/cancunf/radio/` and lists them in `AB_OTA_PARTITIONS` | **Every OTA flashes them.** Newer Motorola firmware reaches the phone through our own OTA once re-extracted. |

So the framework layer can track monthly patches. The kernel, vendor and firmware layers move only as fast as Motorola and the kernel maintainer, which is well behind a Pixel running GrapheneOS. The "Android security patch" date in Settings reflects only the framework layer.

**Never flash or accept stock firmware newer than the blobs.** According to PixelOS's install guide, stock `V1TDS35H.83-20-5-14` (and `V1TDS35H.83-20-5-8-2-1-3` in Brazil) raises anti-rollback again, after which flashing ROMs built on older firmware **hardbricks the phone**. Turn off stock system updates before unlocking, and never ship firmware in our OTA beyond what the vendor blobs were extracted from. Before adopting newer Motorola firmware, check its anti-rollback values against what every installed phone runs.

**First install and anti-rollback.** Because the OTA carries Android 15 firmware, the first install moves the bootloader chain from the stock Android 14 `12-7-6` firmware to Android 15. This raises anti-rollback, so restoring a `12-7-6` backup exactly becomes impossible afterwards. Restoring to stock is still possible, to Android 15 stock firmware. PixelOS confirms the ROM zip itself is the firmware step: no separate stock Android 15 flash is needed. A phone on firmware older than `U1TDS34.94-12-7-5` must flash the first build twice so both slots get post-ARB firmware. Per-device partitions (IMEI, calibration) are not touched by the firmware images.

## Release keys

OTA updates only work if every release is signed with the **same keys** as the installed build:
- platform, shared, media, networkstack and others (`sign_target_files_apks`)
- the OTA key
- the AVB key
- the `gmscompat_lib` key

- **Generated 2026-11-12** with [`build/keys.sh`](../build/keys.sh). It writes `development/tools/make_key` certificates (bluetooth, cyngn-app, media, networkstack, nfc, platform, releasekey, sdk_sandbox, shared, testcert, testkey, verity, gmscompat_lib), one RSA-4096 key per APEX in the build, and an RSA-4096 AVB key with its `avb_pkmd.bin`. The certificate subject carries the project name only. Re-running it never overwrites a key; it only adds keys for new APEXes.
- **Ovis key, generated 2026-11-21:** `ovis.pk8`/`ovis.x509.pem` (RSA-4096, `OU=Apps/CN=Ovis`), also in `build/keys.sh`. It signs only the Ovis APK we build from source ([`build/ovis-publish.sh`](../build/ovis-publish.sh)); AppSetup pins its certificate, SHA-256 `a5016d9cd00b0182fbd54742b7c4081116a520747740aa93b1640f9534106f0f`. Losing it means installed copies of Ovis can't take our updates.
- **Kernel module key, generated 2026-12-05:** `kernel-modules.pem` (RSA-4096 key and certificate in one file, `CN=cancunf-lineage24-hardened kernel module signing key`, SHA-256 fingerprint `A0:FC:FF:6D:39:3F:70:E0:C2:3F:8A:A3:18:89:DD:8A:03:65:AF:7E:78:C7:90:84:21:FA:7C:BA:FB:91:24:42`). `build/kernel.sh` signs every module with it, and the kernel refuses modules signed with anything else ([08-kernel.md](08-kernel.md), "Hardening 16"). Losing it only means the next kernel carries a new certificate; kernel and modules always ship together.
- **uBlock Origin key, generated 2026-12-20:** `ubo.pem` (RSA-3072, PKCS#8), made by [`build/ubo-key.sh`](../build/ubo-key.sh). It signs only our uBlock Origin package for Titanium ([`build/ubo-publish.sh`](../build/ubo-publish.sh)); its extension ID is `bejklehnofkgibkkmmjalbfblpmcolpo`, which Titanium's ROM policy and the publish script pin. Losing it means a new ID, a new policy in a ROM update, and installed copies that never update again.
- **Never commit them.** They live on the build disk (`/lin/keys`, mode 700), with an offline encrypted backup kept by the owner.
- [`build/sign.sh`](../build/sign.sh) re-signs a finished build without recompiling. It writes three files to `/lin/release/<build id>/`: the signed target files (kept, because incrementals need them), the release OTA and the fastboot images.
  - Verified on the first release:
    - Settings is on our platform key, Etar and Launcher on releasekey, Dialer on shared.
    - APEX containers and payloads are on their own keys.
    - `vbmeta`/`vbmeta_system` are signed with our AVB key (SHA256_RSA4096).
    - `otacerts.zip` holds only our releasekey.
    - The build tags read `release-keys`.
  - `META/apkcerts.txt` and `META/apexkeys.txt` are copied through unchanged, so check real signatures, not those files.
- Motorola's bootloader does not take a custom AVB key, so the bootloader stays unlocked and AVB does not enforce our key. Signing with it still keeps `vbmeta` consistent across our releases.
- **Losing them** means the installed phone can't take our updates and needs a clean flash with userdata wiped.
- **Leaking them** means someone else can sign updates the phone will accept.
- Development builds use test keys and are never published as OTAs.

## The update procedure (every few months)

Run by the agent, after the owner approves the build:

1. **Prepare.** Re-attach the build disk if needed (`scripts/windows/attach-build-disk.ps1`), then run `build/ensure-volume.sh`.
2. **Sync.** Run `repo sync` (`build/sync.sh`). Record the new LineageOS security patch level (`PLATFORM_SECURITY_PATCH` in `build/release/` or `build/make/core/version_defaults.mk`).
3. **Check what changed upstream**, and note each item in the release notes:
   - `yaap/device_motorola_cancunf@seventeen`: new commits since the last release. Read them before building.
   - The firmware version in the header of `proprietary-files.txt`. A change means new vendor blobs and firmware. **Read its `signing-info.txt` anti-rollback values before publishing**, because an increase is permanent for every installed phone.
   - The kernel: merge Google `android12-5.10`, pick up DragonHeart's new commits, and re-check GrapheneOS's kernel hardening ([08-kernel.md](08-kernel.md)). Then `build/kernel.sh && build/kernel.sh package` (it signs every module with `/lin/keys/kernel-modules.pem` and stops without it, refuses an unsigned module, and refuses a module set whose imports don't resolve), commit `/lin/kernel/prebuilt` to branch `cancunf-lineage24` of our `device_motorola_cancunf-kernel` repo, and check out that commit in `device/motorola/cancunf-kernel`. A kernel that doesn't boot is diagnosed from its panic record: install it in the other slot and leave the phone untouched until the bootloader falls back (08-kernel.md, "Root cause").
   - Kernel commits are made as `coffeegrind123 <103264516+coffeegrind123@users.noreply.github.com>` (set in both kernel clones on the build disk); ported commits keep their original author.
   - Whether our `patches/` still apply: `build/apply-patches.sh`, where a conflict stops the run.
4. **Re-port GrapheneOS.** For each repo in [06-gmscompat-port.md](06-gmscompat-port.md), list GrapheneOS's new commits since the last ported head recorded in [`ported.json`](../ported.json):
   - Follow-ups and `fixup!`s of ported features: cherry-pick them.
   - Reverts: apply them.
   - New hardening: judge each one against this hardware (Pixel-only changes are skipped).
   - If GrapheneOS rebased onto a new AOSP tag (`android-17.0.0_rN`), re-check the base with the same `ls-remote` method used in the survey.
   - Update `ported.json` with the new heads.
   - Run `build/gmscompat-config-check.py` in the build container. Every class and method the synced GmsCompatConfig names must exist, or GmsCompat rejects its config on our userdebug build and can't start ([06-gmscompat-port.md](06-gmscompat-port.md)).
5. **Build and sign.**
   - `build/zram.sh on` (after any VM restart; check with `build/zram.sh status`).
   - [`build/preflight.sh`](../build/preflight.sh) first. It compiles the modules whose source changed since the last good build, and the full build reuses the results. Without it a full build reaches a broken module hours in: build 71's PackageInstaller compile takes 3 s and failed 3.3 h into the run. After a good full build, run `build/preflight.sh record`; with nothing recorded, pass that build's start time with `--since`. It names the changed files it has no target for: add a rule to [`build/preflight.py`](../build/preflight.py). After a sync, `preflight.py check` lists table entries that `out/` has no trace of.
   - `TARGET=target-files-package build/build.sh`. Analysis needs about 8 GB of RAM plus up to ~9 GiB of compressed zram pool (default cap 12G); see "Build host memory" below.
     - Launch it detached (`setsid nohup build/build.sh > log 2>&1 < /dev/null &`) when the caller may be killed: `docker run` forwards a signal to its parent into the build container, so a build can die with its shell.
     - `MFLAGS=-k` keeps going after the first error, so one run lists every compile error.
     - Pick `JOBS` by what the change rebuilds. A SystemUI (Kotlin) change needs `JOBS=1` (kotlinc takes an 8 GB heap; `JOBS=2` and `3` were killed by the VM guard, build 55). A `frameworks/base` change that rebuilds `services` and the R8 apps runs at `JOBS=3`. A near-full native rebuild (a bionic header) ran at `JOBS=6` with `MEM=10g`. Since build 66 every app and jar is dex-preopted, so a change that reaches `framework.jar` rebuilds and recompiles nearly everything: build 66 was 16,719 actions, 14.6 h at `JOBS=1`.
     - Check `docker stats` for other heavy containers first. The VM guard counts the whole VM, so another project's container growing by a few GB stops the build (build 63's first attempt at `MEM=10g`; `MEM=8g JOBS=1` then finished in 2 h 20 min).
     - Run [`build/cachedrop.sh`](../build/cachedrop.sh) beside the build (detached, like the build): it drops the VM's page cache whenever the VM's free memory falls below 3 GB, so WSL hands the pages back to Windows. Two whole-VM crashes with Windows at 0.4 GB free (build 58) led to it.
     - It fails a build in which any `vendor_dlkm` module lacks its signature: the kernel refuses unsigned modules, and a build that ships them stalls at the boot logo (build 46). Its last line is `BUILD EXIT <rc>`; scripts should check its exit code.
   - If `build/make/tools/releasetools` changed (a patch to `sign_target_files_apks.py`, for example), run `TARGET=otatools build/build.sh` first. `target-files-package` doesn't rebuild the host signing tools, so `sign.sh` would silently use the old ones: on 2026-11-16 that left `GmsCompatLib.apk` signed with the in-tree dev key.
   - `build/sign.sh`. It fails the release unless every `otacerts.zip` holds only our release certificate.
   - Check that no APK kept a dev key: `grep 'signing:' <sign log> | grep -v /lin/keys` must list nothing (`NOT signing:` lines are prebuilts that keep their own signatures).
   - Test-keys output is for development only.
6. **Make the packages:**
   - The full OTA comes from `sign.sh`.
   - Incrementals come from `publish.sh`, which calls `build/incremental.sh <source id> [target id]` for each recent older build. Keep every `*-signed-target_files.zip` on the build disk: an incremental needs the old one, and every build kept there gets a feed file.
7. **Test on the phone before publishing.**
   - Install over the previous release with the Updater's local import ([09-first-install.md](09-first-install.md#updating-an-installed-phone)): `adb push` the zip to `Download/`, then **Install local update**, **Install**, and reboot.
   - Check over adb: build date and slot, `sys.boot_completed`, no services stuck in `restarting`, crash buffer and `/data/tombstones`.
   - With the JIT off, the first boot after an OTA is slower (build 66: adb back after 172 s, against 71 s before), and the background dexopt job then recompiles user apps for several minutes, with an "Optimizing apps" notification and a completion notification. Measure app speed only after it completes.
   - Hands-on: Wi-Fi, Bluetooth, cameras (including Night Vision, which exercises the camera HAL padding shim), fingerprint, GPS outdoors, IMS once a SIM is in. Later phases add GmsCompat Play services, the Play Integrity verdict, a banking app, the agent bridge, Titanium and Ovis.
   - **The other slot is a rollback only until the snapshot merge.** This is Virtual A/B: once the new build boots and is marked successful, `update_engine` merges its snapshots (about 40 s after boot; `Merge finished with state MergeCompleted` in `/data/misc/update_engine_log/`), and from then on both slots use the one copy of `system`, `vendor`, `product` and the rest in `super`. Switching back after that boots the old slot's `boot`, `vendor_boot` and `vbmeta` with the new build's system (tried 2026-12-20: slot `_a` came up reporting build 69): a mix, not the old build. The bootloader's fallback after failed boots still works, because a build that never boots is never merged. Without fastboot, the active slot can be set as root through the boot HAL: `service call android.hardware.boot.IBootControl/default 9 i32 <0|1>` (`setActiveBootSlot`; 1 is `getActiveBootSlot`, 5 `getSuffix`, 6 `isSlotBootable`). This ROM has no `bootctl`.
   - If the build fails to boot, the logs are on the SD card through a debug OTA: `build/debug-sign.sh debug/sdlog` (see [09-first-install.md](09-first-install.md#logging-without-adb-debugsdlog)).
8. **Publish:** `build/publish.sh` (see below). Write the security patch levels of every layer into the release notes.

### Build host memory

- The build container is capped at 8 GB of RAM. Analysis puts ~26 GB of its heap in zram, at about 4:1 compression, and the zram pool also holds other workloads' cold pages (3 to 5 GiB measured). An 8 GiB pool cap filled and the pressure watchdog killed two builds, and a 10 GiB cap stopped build 66 in analysis while other workloads held 5 GiB of it; 12G is now the default (`build/zram.sh`). The cap is write-only and can be raised live: `echo 12G > /sys/block/zram0/mem_limit` from a privileged container; `mm_stat` shows it.
- Don't run other heavy jobs during analysis (another project's CI, large adb pushes).
- Claude Code stops idle background shells when memory gets low, and `build.sh`'s watchdog lives in that shell. The `claude` alias sets `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`, so only the build's own guards end a build. If a build container is ever left running without its `build.sh`, stop it: it has no memory guard.

## DNS filter

- After a sync that moves `packages/modules/DnsResolver`, check that `res_nsend()` is still the one function every lookup passes; the filter wraps it ([11-dns-filter.md](11-dns-filter.md)).
- Raise `versionCode` in `apps/DnsFilter/AndroidManifest.xml` in every build that changes the app, as for [AppSetup](10-appsetup.md#version-code).
- The table format has two implementations, `DnsFilterCore.cpp` and `DnsFilterTable.java`. A change needs both and a new magic; CI checks that they agree.

## uBlock Origin for Titanium, and its list

- **The list** updates itself: the Blocklist workflow (`.github/workflows/lists.yml`) merges `lists/sources.txt` daily onto the `lists` branch. When a run fails, check its summary table: a source that died shows its error, and a list that shrank under 70% is refused (the last good one stays up). Fix or replace the source in `sources.txt`, noting why next to it.
- **A new uBlock Origin release:** `build/ubo-publish.sh` (latest stable upstream release, REV 0), after reading the upstream changelog. Titanium picks it up from `ubo/updates.xml` within a few hours. A change of ours on the same upstream version: `build/ubo-publish.sh <version> <REV+1>`. `DRY_RUN=1` builds and checks without publishing.
- **Check after a publish** on the phone (Titanium): `chrome://extensions` shows the new version; uBO's dashboard lists "cancunf merged blocklist" as on.

## OTA delivery from GitHub

What runs today, measured on build `1794688012` (2026-11-14):

```
build.sh -> sign.sh -> publish.sh ---> GitHub release cancunf-<build id>   (full OTA + incrementals)
                         |        \--> branch "ota": feed.json, <id>.json, ota.json  (the feed)
                  incremental.sh
phone: Updater -> raw.githubusercontent.com/.../ota/feed.json -> zip URL -> update_engine
```

Builds after `1794905814` all read the same `ota/feed.json`: the full OTA plus every incremental, each tagged with its source build. Updater patch 0001 drops incrementals made from another build, and drops the full OTA when an incremental to the same build applies, so each phone sees exactly what it can install. That works for builds that were never published too.

Earlier builds read older URIs, so their files stay: builds after `1794688012` through `1794905814` read `.../ota/{incr}.json`, where `{incr}` is the installed `ro.build.version.incremental` (our build id). Builds up to `1794688012` read the fixed `.../ota/ota.json`, which always holds the full OTA. A build with the `{incr}` URI that `publish.sh` never wrote a file for (a local build made after the last publish) gets HTTP 404, and the Updater shows "The update check failed"; that was the reason for `feed.json`.

Verified on build `1794922880` after its publish (2026-11-21): the update check read `feed.json`, logged the full OTA as not newer than the current build and each of the three incrementals as being for another build, and showed "Last checked" with no error. Before the publish, the same check got HTTP 404, since `feed.json` didn't exist yet.

**`build/publish.sh [build id]`** (defaults to the newest `/lin/release/<id>/`):

1. Finds every older build with signed target files in `/lin/release`. The newest `INCR_SOURCES` (default 3) get an incremental from `build/incremental.sh`, named `lineage-<version>-incr-<source id>-signed.zip`. It keeps an existing one after checking its metadata, and refuses a package whose metadata isn't A/B from that source to this target.
2. Reads the facts from the signed packages themselves (`build/feed.py` checks them): `ro.build.date.utc`, SDK level, security patch, `ro.lineage.releasetype` and version, each zip's size, SHA-256 and `ota-property-files`. It refuses a build that isn't `release-keys`.
3. Creates release `cancunf-<id>` as a draft, then stages, uploads and deletes one OTA at a time (the staging directory is on the nearly full C:), retries a failed upload up to 3 times (GitHub's upload endpoint sometimes drops a large body with HTTP 408), checks GitHub's own SHA-256 of every uploaded asset against ours, and only then publishes the release as latest. The signing scripts keep releasetools' multi-GB temp files on the build disk (`TMPDIR=/lin/tmp/...`) for the same reason.
4. Force-pushes a one-commit `ota` branch with the feed files, and waits until `raw.githubusercontent.com` serves each one identically:
   - `feed.json`: the full OTA and every incremental, for builds after `1794905814`.
   - `<source id>.json` for every older build: its incremental, or the full OTA when it is older than the newest `INCR_SOURCES`. An incremental entry also carries `files[0].pre_build_incremental` (its source build), which our Updater patch uses for the label and to block it on any other build; stock LineageOS Updaters ignore the field.
   - `<id>.json` for the new build itself: `[]`, which the Updater shows as no update.
   - `ota.json`: the full OTA, for builds with the fixed URI.

   For the `{incr}` builds, one without a file gets HTTP 404, which the Updater shows as an error. Those are builds `1794905814` and older, which no longer run anywhere; their directories were pruned on 2026-12-07 (step 6).
5. Deletes every older `cancunf-*` release and its tag. Only the latest release is kept on GitHub, and the old ones go only after the new feed is live, so the feed never points at a deleted file.
6. Prunes the build disk: deletes every `/lin/release/<id>` older than the new build, and every `debug-*` build, except the `INCR_SOURCES` it just made incrementals from. Those stay because the next publish makes its incrementals from their signed target files. A build newer than the one being published is never touched. Each build takes about 8 GB; keeping them all had filled the 590 GB build disk to 94% by build 55. `PRUNE=0` skips this step.

`DRY_RUN=1` makes the incrementals, prints the feed files and publishes nothing (and prunes nothing).

Measured on build `1794730100` (2026-11-15): each incremental takes about 2.5 minutes to make. From the previous build it was 220 KB (only the feed URI changed); from builds with the camera and secure-element patches missing it was about 6 MB. The phone installed the full OTA by streaming in 11.5 minutes, with nothing stored on `/data`. Uploading a 1.68 GB full OTA takes about 25 minutes on this connection (~1 MB/s).

Incremental install, measured on build `1794738550` over `1794730100` (2026-11-15, no source change between them): the feed `1794730100.json` offered the 215 KB incremental; `update_engine` logged `Detected a 'delta' payload` with `source_slot: A`, fetched one 206,101-byte range (`payload.bin`) through GitHub's redirect, verified the signature against `otacerts.zip` and every target partition by hash, ran postinstall, and reported `Update successfully applied` 52 seconds after tapping Install. That Updater labelled the entry "Full install: Safe to install over any previous build": stock LineageOS maps every installable entry to that string without looking at the package. Updater patch 0001 fixes that from build `1794744737` on. Verified on the phone (2026-11-15):

- **1794738550 -> 1794744737** (the patch itself, 3.26 MB incremental, still shown as "Full install" by the old Updater): delta from slot B, 57 s. The Updater's database migrated from version 4 to 5 on first start and kept its saved entry.
- **1794744737 -> 1794749579** (211 KB): the patched Updater shows "Incremental update: Installs only over the build running now"; delta from slot A, 58 s. After the reboot it ran on slot B; the snapshot merge finished in 3.4 s.
- **Wrong source:** importing the incremental from `1794738550` on `1794744737` with "Install local update" shows "Incremental update for a different build; it can't be installed over this one." and offers no Install button. The package's own metadata (`precondition.build_incremental`) supplied the source build.

**Updater on the phone: the LineageOS Updater**, with the feed set by device patch 0018 (`lineage.updater.uri`). Facts from its source that shaped the design:

- **The feed client doesn't follow redirects** (`followRedirects(false)`), so the feed can't be a release asset or `releases/latest/download/...`, which are both redirects. `raw.githubusercontent.com` answers 200 directly.
- **The zip download follows one redirect** on the same scheme (`setUseDuplicateLinks(true)`), which is exactly what a GitHub release asset needs (`github.com` → `release-assets.githubusercontent.com`).
- **Property values are capped at 91 bytes.** `https://raw.githubusercontent.com/coffeegrind123/cancunf-lineage24-hardened/ota/cancunf.json` was 92 and failed the build; `.../ota/{incr}.json` is exactly 91 and `.../ota/feed.json` is 89. A longer repository or branch name doesn't fit.
- **`{device}`, `{type}` and `{incr}` are replaced in the URI** (`UpdatesNetworkDataSource.kt`). A non-2xx answer is an error, not "no updates".
- An entry is offered only if its `type` matches `ro.lineage.releasetype` (`UNOFFICIAL`), its `datetime` is newer than the installed `ro.build.date.utc`, and its `os_sdk_level` is not lower. A published build can't be reinstalled by mistake.
- **Streaming:** each entry carries `ota_property_files` (the package's `ota-property-files` metadata). With it, and "stream updates" on (the default), the Updater reads `payload_properties.txt` with a range request and has `update_engine` fetch `payload.bin` straight from the release URL, so the zip is never stored on `/data`. Both follow GitHub's redirect: `SingleRangeHttpFetcher` uses OkHttp's default, and `update_engine` sets `CURLOPT_FOLLOWLOCATION` with up to 10 redirects. A range request through the redirect returns 206 (checked with curl, 2026-11-15). Turning streaming off in the Updater's preferences falls back to download, verify, install.
- Without the property, the Updater contacts `download.lineageos.org`. Builds with patch 0018 no longer do.

**Hosting limits.** GitHub release files must be under 2 GiB. The full OTA is 1.68 GB; growth from GmsCompat, Pixel assets and preloads (phases 2, 7, 10) could cross it, so check every release. The fastboot images zip (2.37 GB) is only needed for a first install and isn't published.

**GrapheneOS's Updater features, ported into the LineageOS Updater (build 68 on; the feed checks and TLS proven on the phone, see below).** Compared on 2026-12-19 ([GrapheneOS/platform_packages_apps_Updater](https://github.com/GrapheneOS/platform_packages_apps_Updater), branch `17`): replacing the app would lose streaming (its updates are downloaded whole; streaming only runs under a test property), local import, history and pause/resume, and its SELinux domain collides with LineageOS's `updater_app`. So its behaviour is ported instead, as Updater patches 0002-0009:

| Patch | What it does |
|---|---|
| 0002 | if an incremental fails, the full OTA of that build is offered again (GrapheneOS does the same) |
| 0003 | **automatic updates**: the periodic check installs the newest update, streamed, under the user's conditions (network: any / not roaming / unmetered; battery not low; only while charging). GrapheneOS's defaults: on, any network, battery not low, charging not required. Interval option and default: 6 hours. The Updater is on the power-save allowlist (`sysconfig_org.lineageos.updater.xml`) so the job may start its install service |
| 0004 | the "pending reboot" notification stays until the reboot; optional reboot when the device is idle (off by default) |
| 0005 | the failure notification gives update_engine's error code and name; with automatic updates on, a retry 10 minutes later |
| 0006 | TLS 1.3 only for every connection the app makes (checked: `raw.githubusercontent.com`, `github.com`, `release-assets.githubusercontent.com`, range requests through the redirect). update_engine's own fetch of a streamed payload isn't covered |
| 0007 | a downloaded package must match the feed's SHA-256 (the stock app read it and never compared it) and its metadata: A/B, this device, the feed's build timestamp, an incremental only from the running build, no downgrade or wipe flag |
| 0008 | free cached data for the whole package before a download (`FLAG_ALLOCATE_AGGRESSIVE`) |
| 0009 | **signed feed**, see below |

**Signed feed.** Neither upstream checks more than TLS, so whoever controls the server or the account can drop a build from the list or keep serving an old list. From build 68 (device patch 0025) the Updater reads `ota/signed.json`: `{"payload": base64, "signature": base64}`, an ECDSA P-256 signature (SHA256withECDSA) over the exact payload bytes. The payload is `{"format": 1, "device", "issued", "expires", "updates": [the feed.json list]}`. The Updater, which carries the public key (`updater_feed_public_key`), refuses a list that isn't signed with it, is for another device, was issued before the newest one it already accepted (no replay of an old list), or has expired (a server replaying the newest list is noticed once it runs out). It shows the reason in the app and in a notification.

- The key is `/lin/keys/feed.pem` on the build disk, made by [`build/feed-key.sh`](../build/feed-key.sh); it never leaves the volume: [`build/feed-sign.sh`](../build/feed-sign.sh) signs there and checks the signature with the public key before writing the file. Losing the key means a new key in a new build; builds with the old one then refuse every feed.
- [`build/publish.sh`](../build/publish.sh) writes `signed.json` with every release (`feed.py` makes the payload; validity `FEED_VALID_DAYS`, default 45).
- **Re-sign at least every five weeks when there is no release:** [`build/feed-refresh.sh`](../build/feed-refresh.sh) re-signs the list on the `ota` branch with new dates and changes nothing else. A lapsed list stops updates on build 68 and later until it is re-signed.
- Builds before 68 keep reading `feed.json`, which every publish still writes.

**Proven on the phone (build 68, `1797750838`, 2026-12-20)** with `lineage-build/port/updcheck.sh`: `lineage.updater.uri` pointed at each test feed in turn (an `ota-test` branch, deleted afterwards; every test feed signed with the real key had already expired when pushed), and the Updater's own log line recorded:

| Feed | Result |
|---|---|
| live `ota/signed.json` | accepted (last accepted `issued` 1797713298) |
| `ota/feed.json` (unsigned) | `FeedRejectedException: not a signed feed` |
| signed with a throwaway key | `bad signature` |
| signed, device `notcancunf` | `feed for notcancunf, not cancunf` |
| signed, issued a day before the live list | `feed issued 1797626898, one issued 1797713298 was seen before` |
| signed, newer, expired a minute after issue | `feed expired at 1797755016` |
| a TLS 1.2-only server | `SSLHandshakeException`: no handshake |

A capture of the live check (`tcpdump`) shows one ClientHello to `raw.githubusercontent.com` offering only TLS 1.3 (`supported_versions` `0x304`). 

**Automatic install and idle reboot, tested with build 70 (2026-12-24, phone on 69):**

- **The idle reboot works.** With the switch on and an update installed, `IdleRebootWorker` rebooted the phone 36 minutes after the screen went off.
- **The automatic install has never worked.** `AutoInstaller` took its list from the database, which doesn't store whether an update is online, so it always logged `nothing to install automatically`. Fixed in Updater 0011, for build 71. Builds up to 70 have the fault, so **71 has to be installed by hand** (Install in the Updater), and the build after it is the first that can prove the fix.
- **A phone that had the old weekly check kept it** while its settings showed 6 hours: the job was scheduled with `KEEP`. Fixed in Updater 0012. Until then, turning the periodic check off and on reschedules it, and also checks at once, which is the way to test without waiting.

**A bootloop on the first try of build 68:** Updater 0003 requested `START_FOREGROUND_SERVICES_FROM_BACKGROUND` (signature|privileged) without adding it to the app's privapp allowlist. With `ro.control_privapp_permissions=enforce`, PackageManager throws in `onSystemReady` and `system_server` dies on every boot; platform signing does not exempt an app (only apps sharing the system uid pass). The phone fell back to build 67 by itself after 397 s. The permission is now allowlisted, and `lineage-build/port/privappcheck.sh <build id>` (every privileged permission each priv-app requests against its allowlists, from the signed target-files) must pass before any install: it fails on exactly that line for the broken build and passes for 67 and the rebuilt 68.

