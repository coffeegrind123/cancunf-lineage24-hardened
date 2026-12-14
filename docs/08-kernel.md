# Kernel: our own cancunf kernel

**Repo:** [coffeegrind123/kernel_motorola_cancunf](https://github.com/coffeegrind123/kernel_motorola_cancunf), branch `android12-5.10`, built on [cyberknight777/dragonheart_kernel_motorola_cancunf](https://github.com/cyberknight777/dragonheart_kernel_motorola_cancunf) with its full history (and Google's and Linux's under it). The prebuilts the ROM ships are in [coffeegrind123/device_motorola_cancunf-kernel](https://github.com/coffeegrind123/device_motorola_cancunf-kernel), branch `cancunf-lineage24`, built on YAAP's repo of the same name.

Both started as GitHub forks and became standalone repos on 2026-12-13, under the same names. They carry only our branches; DragonHeart's and YAAP's other branches stay in their own repos. "Fork" in the records below means the kernel repo.

**Kernel commit IDs changed on 2026-12-14.** The 50 commits on `android12-5.10` after Cyber Knight's last one (`b61eab4add71`) were re-attributed: the committer is now coffeegrind123 on all of them, and so is the author on the 6 that had our placeholder author (`lineage-build`). Every other author (Daniel Micay, Kees Cook and others whose commits were ported) is unchanged, as are every tree, message and date; Google's merged history is untouched. The prebuilts repo's 18 commits from 2026-11-29 on were re-attributed the same day (author and committer coffeegrind123; they had the placeholder for both), and the kernel IDs in their messages were changed to the new ones; trees and dates are unchanged. The IDs in this document are the new ones of both repos. The old kernel IDs are listed in [Old kernel commit IDs](#old-kernel-commit-ids) at the end, with the old prebuilt IDs.

## Why

The ROM shipped YAAP's prebuilt `5.10.240-DragonHeart` (built 2026-05-05) until build 28; since build 29 it ships our own build at 5.10.272. Kernel fixes then depend on one community maintainer publishing a prebuilt. Building it ourselves lets every release:
- carry current Android kernel security fixes
- carry current upstream 5.10 stable releases
- add GrapheneOS's kernel hardening where it applies

## Facts (checked 2026-11-07)

**Upstream.** Linux 5.10 is a maintained longterm series: kernel.org released **5.10.274** on 2026-11-06 and does not mark it end-of-life. DragonHeart is at **5.10.240**, 34 stable releases behind. The projected end-of-life date has not been verified here; check kernel.org's releases page each cycle.

**Google.** `kernel/common` branches `android12-5.10` and `android12-5.10-lts` are active (last commits 2026-11-04). They carry the monthly Android kernel security fixes and Google's merges of 5.10 stable.

**DragonHeart.**
- Full source for this phone, including MediaTek's drivers: `drivers/misc/mediatek` (123 entries) with `ccci_util` (modem), `drivers/soc/mediatek`, `drivers/gpu/mediatek`.
- Device config `build.config.cancunf` and build script `kramel.sh`.
- It already merges Google's GKI releases in dated branches (`20250916/android12-5.10`, and others).

**Modules.** We build the kernel **and all modules**, so Google's frozen module interface (KMI) does not constrain changes. First check: compare the modules we build against the prebuilt's 173 `vendor_dlkm` modules and its `vendor_boot` dlkm cpio, to catch any binary-only module.

**GrapheneOS.** It has no 5.10 kernel any more. Its current kernels are Pixel 6.1 and 6.18.
- [`GrapheneOS/kernel_common-6.1`](https://github.com/GrapheneOS/kernel_common-6.1), branch `17`, carries **93 commits** on top of `android14-6.1-lts` at Linux 6.1.182.
- 67 of those are GrapheneOS's own work; the rest are backported fixes.
- The boundary is the first commit not committed by Daniel Micay, the `Merge 6.1.182 into android14-6.1-lts` commit, and the list is kept locally.
- Everything has to be backported from 6.1 to 5.10.

**LineageOS.** No kernel hardening. It offers build integration: `vendor/lineage/build/tasks/kernel.mk` can build the kernel from `TARGET_KERNEL_SOURCE` inside the ROM build, instead of the current `TARGET_NO_KERNEL_OVERRIDE` prebuilt route.

## GrapheneOS kernel hardening, sorted for 5.10

**A. Config hardening.** Mostly portable. Check that each option exists in 5.10.

| Change | 5.10 note |
|---|---|
| `INIT_ON_FREE_DEFAULT_ON`, zero memory in early boot | **done (build 31)**: `init_on_free` exists since 5.3; early zeroing backported, see "Hardening 2" below |
| BPF JIT hardening by default | **done (build 32)**: one line, applied unchanged; see "Hardening 3" below |
| disable `LDISC_AUTOLOAD` | **done (build 33)**: one defconfig line; see "Hardening 4" below |
| disable `BINFMT_MISC` | **done (build 34)**: one defconfig line; see "Hardening 5" below |
| disable TIPC | **done (build 35)**: defconfig; changes `struct net_device`, see "Hardening 6" below |
| restrict sysrq: default mask 0, no serial sysrq, ignore `sysrq_always_enabled` | **done (build 36)**: defconfig plus a one-line `sysrq.c` change; see "Hardening 7" below |
| disable memory hotplug, randomize the linear map again | **done (build 37)**: defconfig plus a revert; changes `struct zone`, see "Hardening 8" below |
| disable `HIBERNATION`, POSIX mqueue | already off in our config: nothing to do |
| `DEBUG_CREDENTIALS`, `DEBUG_SG` | **done (build 40)**: two defconfig lines; `DEBUG_CREDENTIALS` changes `struct cred`, see "Hardening 10" below |
| lockdown LSM, confidentiality mode | **done (build 51)**, see "Hardening 17" below; started at `security_init()`, not `_EARLY` |
| forced module signing, sha256 | **done (build 47)**, see "Hardening 16" below |
| max mmap entropy; arm64 stack entropy from mmap entropy | **done (build 38)**: defconfig plus a 3-line `elf.h` change; see "Hardening 9" below |
| `RANDOMIZE_KSTACK_OFFSET_DEFAULT` | **done (build 30)**: upstream since 5.13, not in `android12-5.10`; backported, see "Hardening 1" below |
| `ARM64_BTI_KERNEL` | present since 5.8, but the Cortex-A78/A55 cores are ARMv8.2 and lack BTI, so it does nothing here |
| `RANDSTRUCT_FULL` | clang randstruct arrived in 5.19; 5.10 only has the GCC plugin. **Skip** (we build with clang) |
| 48-bit address space plus higher mmap bits | changes the user VA layout; needs testing with vendor GPU/camera blobs. Goes with `FLAG_COMPAT_VA_39_BIT` (C) |

**B. Self-contained code hardening.** Backport each one and test it.
- slub random canaries (`fb40683df3`), including canaries on bulk-alloc failure (`e4c76d08d7`): **done (build 41)**, see "Hardening 11" below; costs about 110 MiB of slab here
- `__ro_after_init` and `__read_only` markings, read-only sysctl constants: **done (build 42)**, see "Hardening 12" below
- randomized lower bits of `brk` and of the argument block; `brk` gap guarantee: **done (build 43)**, see "Hardening 13" below
- page-sanitization verification: **done (build 44)**, see "Hardening 14" below
- `kmem_cache_free` with the wrong cache becomes a bug, and kfence respects `BUG_ON_DATA_CORRUPTION`: **done (build 45)**, see "Hardening 15" below

**C. Needs GrapheneOS userspace.** Port together with the matching framework feature.
- **SELinux `tsec_flags`:** restricting dynamic code execution, blocking ptrace, zygote context caching. These back GrapheneOS's per-app exploit-protection settings.
- **Process attribute flags:** `DISABLE_HARDENED_MALLOC` (the kernel side of hardened_malloc opt-outs for MediaTek vendor processes), `OVERRIDE_PREV_SELINUX_CTX_TO_INIT`, `FLAG_COMPAT_VA_39_BIT`.
- **`deny_new_usb`** (also covering USB gadgets): the kernel side of GrapheneOS's USB-C port toggle.
- **Android "paranoid" socket check:** the kernel side of the Network permission toggle.

**D. Skip.** Pixel, virtualization, x86, UEFI, Tegra, build scripts, ABI updates, SVE for protected guests. Also `tcpm` alt-mode options, unless this phone's USB-C stack uses `tcpm`.

**E. Backported upstream fixes** (about 26, for example blk-crypto, HID, f_midi, fscrypt, RFCOMM, exec, procfs). For each one, check whether 5.10 stable or `android12-5.10` already has it. Backport the ones that apply and are missing.

## Building

- In the capped build container on the build disk (CLAUDE.md exception, extended to this kernel on 2026-11-07).
- [`build/kernel.sh`](../build/kernel.sh) builds it with the clang DragonHeart's `kramel.sh` pins (LineageOS `clang-r416183b`), source and output in `/lin/kernel`, then compares the module set with the prebuilt.
- **Defconfig: `dragonheart-frozen_defconfig`, not `dragonheart_defconfig`** (checked 2026-11-29). The shipped prebuilt's `/proc/config.gz` matches the frozen defconfig except for 3 options (`MMI_RELAY`, the default zram compressor). `dragonheart_defconfig`, which `build.config.cancunf` and `kramel.sh` default to, differs from the shipped kernel in 314 options: it turns off `CFI_CLANG`, `SHADOW_CALL_STACK`, `UBSAN` (bounds, trap), `KASAN` (HW tags) and `KFENCE`, and drops other SoCs' drivers. Building from it would remove hardening the phone runs today.
- **First build (2026-11-29, `dragonheart_defconfig`, before the finding above):** 993 s in the capped container, 325 modules. Every one of the prebuilt's 324 unique modules (173 `vendor_dlkm`, 176 in the `vendor_boot` `dlkm.cpio`, 25 in both) was built; only `log_store.ko` was extra. So there's no binary-only module.
- **Frozen build (2026-11-29, `dragonheart-frozen_defconfig`):** 719 s, 573 modules. All 324 shipped modules are built; the 249 extras are other MediaTek SoCs' drivers (MT6789, MT6833, ...) the device never loads. Its `.config` matches the phone's `/proc/config.gz` except for the same 3 options. `CONFIG_IKHEADERS` needs `cpio`, which the ROM image lacks, so the kernel builds in `lineage-kernel:24` ([`build/Dockerfile.kernel`](../build/Dockerfile.kernel): the ROM image plus `cpio`).
- **Our kernel can't load the shipped modules.** Checked 2026-11-29 by reading each shipped `vendor_dlkm` module's `__versions` table against our `Module.symvers`: 1127 imported symbols have other CRCs (`MODVERSIONS`), none are missing. The control, our own modules against our `Module.symvers`, gave 0 mismatches. So a `fastboot boot` of our kernel alone can't work, and kernel and modules always ship together.
- **Packaging:** `build/kernel.sh package` assembles `/lin/kernel/prebuilt`, a drop-in replacement for `device/motorola/cancunf-kernel`. The `vendor_boot` module ramdisk is rebuilt the way `kramel.sh` does it. Checked against the prebuilt: the same 1093 files, the same 182 `dlkm.cpio` entries, and identical `modules.dep`, `modules.load` and `modules.softdep`. `kernel-headers` are unchanged. It's published as branch `cancunf-lineage24` of [coffeegrind123/device_motorola_cancunf-kernel](https://github.com/coffeegrind123/device_motorola_cancunf-kernel) (a fork of YAAP's prebuilt repo, commit `0371448`).

### Boot test 1 (2026-11-29): bootloop

- **Build 26** (`1795948120`) = build 25 plus our kernel package (fork commit `b61eab4add71`, frozen defconfig). Its target files carry our `Image.gz` and modules (hashes match). Installed in slot A through the Updater, with no errors.
- **Result:** it bootloops. No boot-reason entry, `SYSTEM_LAST_KMSG` or `aee_exp` survived from the failed boots, so it never got far into userspace and no kernel log is available.
- **Recovery:** in the bootloader (power + volume down, USB connected): `fastboot set_active b`, then `fastboot reboot`, through `~/android/win/fb.sh`. Build 25 booted from slot B. This bootloader doesn't report `slot-retry-count`, so don't count on an automatic fallback.
- **Ruled out:** the module set (complete), the ramdisk layout (identical), the config (3 trivial options), and the toolchain (the same clang r416183b as the prebuilt, `cyberknight777@builder`).
- **Source drift:** the prebuilt is DragonHeart `r3b1`, commit `d54ae6168657` (2026-05-05, matching its build date). Our fork has 22 commits on top. Those include the dtb change `fenrir=true` in `bootargs` (the only dtb difference: decompiled ours and the prebuilt's, and diffed), the dtbo-image import with `cust.dtsi`, `UPSTREAM: selinux: enable genfscon labeling for securityfs`, cpufreq-hw thermal pressure, MediaTek GPU CVE fixes and a revert, rtmutex backports, and goodix fingerprint fixes.
- **The prebuilt's source isn't this branch exactly.** Our build of `d54ae6168657` (r3b1, the prebuilt's own release) has the same 1127 CRC mismatches against the shipped modules as the newer commit. Exactly half of the 2243 distinct symbols the modules import match: the ones with simple argument types, like `__arch_copy_to_user` or the `KREE_*` calls. The rest involve kernel structs (`__alloc_skb`, `__class_create`, cfg80211). So the prebuilt was built from struct definitions this branch doesn't have. Its recovered symbol table (`vmlinux-to-elf` on the shipped `Image`) shows no missing feature; the remaining name differences are inlining and counter noise.
- **What the 22 commits change in the package:** `Image.gz`, the dtb (`fenrir=true` only), `dlkm.cpio`, `goodix_fps_tee.ko` and `pvrsrvkm_mt6855_sec.ko`. Every other module is byte-identical between the two builds.

### Boot test 2 (2026-11-29): r3b1 with our toolchain and packaging

- **Build 27** (`1795956237`) = build 25 plus our build of `d54ae6168657`, installed as the `debug/sdlog` debug OTA (signed with `build/debug-sign.sh`, which now also keeps its temp files on the build disk).
- **Result: it bootloops too, and recovery fails as well.** Recovery runs on the same slot's kernel and vendor_boot module ramdisk, so the failure happens before any userspace: in the kernel itself, or in first-stage init loading the vendor_boot modules. No log reached the card, the phone's boot-reason history or `SYSTEM_LAST_KMSG`. Back on build 25 with `fastboot set_active b`.
- **Conclusion:** the cause isn't in the 22 newer commits. It's in how our kernel is built or packaged, compared with YAAP's (which comes from struct definitions this branch doesn't have; see the CRC finding above). Image headers: YAAP's declares 0x2680000 bytes at load, ours 0x24A0000; both are valid arm64 images.
- **Boot images compared** (`unpack_bootimg`, build 25 vs build 27): boot headers are identical except the kernel size (YAAP 14,717,812 bytes, ours 16,757,140). In vendor_boot the dtb is byte-identical, `vendor_ramdisk00` (first stage) is the same size, `vendor_ramdisk01` (recovery) differs only by the debug scripts, and `vendor_ramdisk02` is our `dlkm.cpio`. So the only differences are the kernel image and the module ramdisk.

### Logs of failed boots

- **`expdb`** (`/dev/block/by-name/expdb`, 128 MB, readable as root) keeps the bootloader logs: preloader, LK, BL31 and the GZ hypervisor, for many recent boots. Pulled with `adb pull /dev/block/sdc3` after "Rooted debugging" (Developer options) and `adb root`.
- **What it shows for our boots:** LK loads our kernel normally ("booting linux @ 0x40000000, ramdisk @ 0x66f00000, dtb @ 0x47c80000", then "jump to linux kernel 64Bit"), and GZ hands over ("boot linux-64 via EL2, pc=0x40000000"). The next boot's preloader records `[pmic_check_rst] AP Watchdog` and `mtk_boot_reason = 4`. On MediaTek an ordinary reboot also resets through the watchdog, so this doesn't by itself tell a hang from a panic.
- **pstore does exist** (this corrects [09-first-install.md](09-first-install.md)): LK passes it on the command line, `ramoops.mem_address=0x48090000 ramoops.mem_size=0xe0000 ramoops.console_size=0x40000 ramoops.pmsg_size=0x10000`, so it's in neither dtb. That is where the 11:08 `SYSTEM_LAST_KMSG` came from. After our failed boots, `/sys/fs/pstore` on the next build-25 boot was empty.
- **pstore survives a normal reboot** (checked 2026-11-29 on build 25 with markers written to `/dev/pmsg0` and `/dev/kmsg`): afterwards `/sys/fs/pstore` held `console-ramoops-0` (13.7 KB, the last stretch before the reset, ending "reboot: Restarting system") and `pmsg-ramoops-0` with the marker. Still open: whether passing through the bootloader menu or fastboot wipes it. Every failed boot so far went that way before build 25 came back, so empty pstore after them doesn't yet prove our kernel never wrote anything.
- **Fastboot mode wipes the pstore console** (checked 2026-11-29): a marker written on build 25, then `adb reboot bootloader` and about an hour in fastboot mode, then `fastboot reboot`. Afterwards `console-ramoops-0` was gone and the pmsg marker wasn't found. A normal reboot keeps both (above). Every failed boot so far was recovered through the bootloader menu, so the empty pstore after them proves nothing.
- **YAAP's prebuilt is the same source as our build 27:** its commit "Update prebuilts 202605051211" records "Kernel HEAD: d54ae6168657". So the differences (half the module-facing symbol CRCs, and a hang for ours) come from how it was built, not from the source. At that commit `kramel.sh` names `dragonheart_defconfig`, but the shipped kernel's config is the frozen one, so YAAP's build was driven differently from both `kramel.sh`'s default and ours.
- **DragonHeart's own script reproduces our build, not YAAP's** (2026-11-29). `kramel.sh img mod` at `d54ae6168657`, set to the frozen defconfig, in the same capped container, gives a 16,762,904-byte `Image.gz` (ours: 16,757,140; YAAP's: 14,717,812). It has **0 of 17,790** exported symbol CRCs different from our build, and the same 1127 of 2243 mismatches against YAAP's modules. So the published source at that commit, built the published way, doesn't reproduce the kernel YAAP ships. YAAP's build had changes that were never committed (the struct definitions differ while the config and recorded commit match), and the kernel the public source produces hangs on this phone. DragonHeart publishes no binary releases to compare against.
- **The bootloader does fall back by itself** (2026-11-29): with build 27 in slot A and the phone left untouched, it went offline at 18:03:34 and was back on build 25 in slot B at 18:07:09 (215 s), without the bootloader menu. Earlier tests were simply interrupted too soon. A watcher script saved pstore and `expdb` straight away.

### Root cause (2026-11-29): an incomplete module set, not the kernel

pstore held `dmesg-ramoops-0`, our kernel's panic record. It booted normally to 0.557 s, then:

```
mtk_cmdq_drv_ext: Unknown symbol mt_irq_dump_status (err -2)
Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00
```

First-stage init couldn't load `mtk-cmdq-drv-ext.ko` from the vendor_boot ramdisk, so init exited and the kernel panicked. A check of every symbol each shipped module imports against what vmlinux and the other shipped modules export found two providers that are built but not shipped:

| Missing module | Symbols | Needed by |
|---|---|---|
| `irq-dbg.ko` (`CONFIG_MTK_IRQ_DBG`) | `mt_irq_dump_status` | `mtk-cmdq-drv-ext`, `adsp`, `ccci_md_all`, `ccci_ccif`, `ccci_dpmaif`, `camera_rsc_isp60` |
| `blocktag.ko` (`CONFIG_MTK_BLOCK_IO_TRACER`) | `mmc_mtk_biolog_*`, `ufs_mtk_biolog_*` | `cqhci`, `mtk-mmc`, `mtk-mmc-dbg`, `ufs-mediatek-mod` (UFS storage) |

YAAP's shipped modules import neither, so its build had these two debug options off at compile time, though its embedded config says `m`. They don't explain the CRC differences: with both off, our build still differs from YAAP's modules in the same 1127 of 2243 symbols. That doesn't matter for us, because our kernel and modules are built and shipped together.

- **Fix:** `build/kernel.sh` turns off `MTK_IRQ_DBG`, `MTK_IRQ_DBG_LEGACY` and `MTK_BLOCK_IO_TRACER` (`CONFIG_OFF`) after the defconfig, matching what the shipped modules were built with. `package` now fails unless every import of every shipped module resolves.
- **Boot test 3 (2026-11-29): it boots.** Build 28 (`1795969096`, debug OTA with `debug/sdlog`) = build 25 plus our kernel from fork `b61eab4add71` with the three options off. It came up in slot A 71 s after the reboot: `5.10.240-DragonHeart #4 ... (build@cancunf-lineage24-hardened)`.
  - Against the build-25 baseline on the prebuilt kernel: the same 321 loaded modules (none missing, none extra), and every service running there also runs here.
  - Wi-Fi on and online (ping 3/3, ~21 ms), three camera devices, the rear camera took two photos with no crash, modem baseband reported, charging (status 2), 12 input devices, fingerprint HAL up.
  - Kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports.
  - Suspend and resume with the cable out (over Wi-Fi adb): 78 s2idle suspend cycles in 90 s with the screen off, 2 attempts aborted by a wakeup with no failing device recorded, and screen, Wi-Fi and adb back after wake.
  - Bluetooth (2026-11-29, build 28, release variant): turned on, a discovery scan found 3 nearby devices, no `WMT`/BT errors in `dmesg`.
  - Not yet checked: fingerprint enrolment, a long soak.
- **In use:** the local manifest points `device/motorola/cancunf-kernel` at branch `cancunf-lineage24` of our fork of YAAP's prebuilt repo, commit `960dba3` (this kernel; since build 29, `4896140`, see Google merge 1 below). Rebuild with `build/kernel.sh && build/kernel.sh package`, then commit `/lin/kernel/prebuilt` to that branch. The three options are turned off by `build/kernel.sh`; the fork's defconfig is unchanged.
- **The earlier "0 missing symbols" check was the wrong check:** it compared YAAP's modules with everything our build exports (all 573 modules), not the modules we ship with each other.
- **`fastboot boot` isn't available:** Moto's bootloader answers "command is not implemented!" (tried 2026-11-29 with build 27's boot.img). So a kernel can't be tried once without installing it into a slot.
- **Outputs:** `Image.gz`, `dtb`, `dtbo.img`, `vendor_dlkm` modules, and the `vendor_boot` dlkm cpio. These go into our own fork of `device_motorola_cancunf-kernel`, which the local manifest then points at instead of YAAP's.
- Building in-tree through LineageOS `kernel.mk` is the later alternative.

**First milestone:** our build of unmodified DragonHeart. Its module set must match the prebuilt's, and it must boot to the same state as the prebuilt. Only after that come the merges and the hardening.

### Google merge 1 (2026-11-29): 5.10.240 to 5.10.272

- Merged Google `android12-5.10` at `4c7c54d52825` (2026-11-25, `SUBLEVEL = 272`) into the fork: 7174 commits, merge `7fe9842fc981`. `android12-5.10.272_r00` is the newest tag; the branch head is slightly past it.
- 12 conflicts, all in files MediaTek, Motorola or DragonHeart had changed:

| File | Resolution |
|---|---|
| `scripts/Kbuild.include`, `scripts/Makefile.compiler` | keep DragonHeart's `Makefile.compiler` split; add Google's `gcc-min-version` and `clang-min-version` there in place of `cc-ifversion` |
| `arch/mips/loongson64/Platform` | `gcc-min-version` with the 5-digit `ld` version the tree uses |
| `drivers/dma/mediatek/mtk-uart-apdma.c` | keep MediaTek's `support_bits` code, which already writes the upper address bits (the bug Google's fix addresses); take the `-ENOMEM` fix |
| `drivers/i2c/busses/i2c-mt65xx.c` | keep MediaTek's locals, add Google's `write_then_read_en` WRRD fix |
| `drivers/usb/gadget/function/f_uvc.c`, `uvc_v4l2.c` | take Google's locking fixes, keep the event ops |
| `fs/fuse/file.c` | asynchronous release put, with Android's extra inode argument |
| `kernel/sched/idle.c` | Google's version, which supersedes the earlier backport we carried |
| `kernel/sched/cpufreq_schedutil.c` | the 64-bit rate-limit fix applied to the up/down tunables |
| `security/selinux/hooks.c` | genfscon for `functionfs`, as Google has it |
| `mtk-vcodec` `mtk_vcodec_fw_scp.c`, `venc_h264_if.c` | stay deleted |

- **Build fix** (`0eeac220ea3f`): the merge brings kernel-wide `MIN()`/`MAX()` in `minmax.h`, which collide with local definitions in DragonHeart's newer lz4 and in `rpmb-mtk`, `GT9966`, `stp_uart` and `swpm_module.h` (`-Werror,-Wmacro-redefined`). Each now does `#undef` first and keeps its own definition. `MFLAGS=-k build/kernel.sh` listed them all in one run.
- **Build trap:** stopping the build container (`docker stop`) mid-genksyms left an empty `net/ipv4/fib_rules.o.symversions`, which the next run took as up to date, and vmlinux failed to link (`R_AARCH64_ABS32 ... __crc___fib_lookup`). After a stopped build, delete any empty `*.symversions` whose object exports symbols.
- Result: `5.10.272-DragonHeart`, every shipped module built (`MODULES MISSING: 0`), symbol closure clean. Fork `android12-5.10` at `0eeac220ea3f`; prebuilt fork commit `4896140`.
- **Boot test (2026-11-30): build 29** (`1795987518`, release variant) installed in slot A through the Updater, booted in 52 s with no pstore panic record. Against build 28:
  - the same 321 loaded modules; the same running services apart from two first-boot jobs (`apexd`, `dexopt_chroot_setup`);
  - kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports;
  - `/dev/usb-ffs/adb` labelled `functionfs` (the selinux genfscon change), no denials;
  - Wi-Fi online (~21 ms), 3 cameras and a photo taken in Moto Camera, modem baseband, 12 input devices, GPU;
  - Bluetooth on and a scan found 2 devices;
  - charging over USB (221 mA in);
  - fingerprint enrolment by the owner and a strong-biometric unlock, 0 HAL deaths;
  - suspend with the cable out: 320 s2idle cycles in 90 s with the screen off, 6 aborts all on `alarmtimer` (an alarm due), Wi-Fi back after wake.

### Checks for each hardening build

Each hardening feature ships in its own build after these checks on the phone (`lineage-build/port/kcheck.sh check` against the previous build's baseline):
- boot into the new slot with no pstore panic record;
- the same loaded modules and settled services;
- a kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports;
- functionfs (adb), Wi-Fi online, 3 camera devices, modem baseband, battery, 12 input devices, fingerprint HAL up with no HAL deaths, GPU, Bluetooth adapter on, and no new crashes;
- the feature's own proof, with a control on the previous build or with the feature switched off.

**Skipped to save time (owner's decision, 2026-11-30).** These are not run for a hardening build unless the feature touches that area:
- **Taking a photo** in Moto Camera: `kcheck` only counts camera devices. Last photo on build 29.
- **Suspend and resume** with the cable out. Last run on build 33: 69 cycles in 5 min, 2 `alarmtimer` aborts.
- **Charging over USB.** Last checked on build 29.
- **Fingerprint enrolment and a biometric unlock:** only the HAL is checked. Last done on build 29.
- **Bluetooth discovery scan** (owner's decision, 2026-12-01): `kcheck` only checks that the adapter turns on. The scan needs the phone unlocked (the pairing screen stays behind the keyguard otherwise). Last scan on build 37: found a device.
- **GNSS fix:** only the HAL and `mnld` are checked. Satellites last tracked in GPSTest on build 33.
- **Repeated reboots** (six on build 31). Last soak on build 45 (below).
- **Soak, build 45 (2026-12-02 to 12-03):** about 24.7 h idle off the cable, from 31% battery at 18:51 to a low-battery shutdown at 19:35 the next day (batterystats `SHUTDOWN`; boot reason `shutdown,battery`, logged later by the charger-mode boot). It drained about 1% per hour, roughly 50 mA, so the phone was reaching deep sleep. Dropbox recorded no crash, ANR, tombstone or kernel panic in that window. The power loss cleared pstore, so that boot's kernel log is gone. On the next boot (2026-12-05): no kernel reports, no crashes, GmsCompat running, Slab 456 MB after 3.5 min (build 41 had 389 MB 4 min after boot).
- **Performance A/B:** only when the feature has a runtime cost (features 2 and 3).

Never tested, because they need something we don't have: calls, SMS and IMS (no SIM), and Wi-Fi throughput (the internet connection caps both the phone and the build host at 2.6 MB/s).

A Google stable merge ("Each release cycle" below) changes drivers, so it still runs the full list, suspend included.

### Proving checks that end in `BUG()` without a reboot

Many hardening features detect corruption with `BUG()` or `BUG_ON()`. On this phone `kernel.panic_on_oops` is 1, so any such report is a panic: the phone reboots, and the report survives only in pstore. That is why hardening 2 avoided LKDTM's `READ_AFTER_FREE`, and why hardening 10 proved `DEBUG_SG` from the vmlinux instead of tripping a check. Since hardening 11 there is a better way: turn the panic into an ordinary oops for the length of one test.

`panic_on_oops` is a plain sysctl that root can write. With it at 0, a `BUG()` in process context prints the full report to the kernel log (`kernel BUG at <file>:<line>`, `pc`, call trace) and kills only the task that hit it, which exits with status 139. The kernel carries on, tainted (`D`). So:

1. Put the trigger in a test module, behind a procfs file (since build 51 lockdown refuses writable debugfs files), so it runs in the context of whatever process writes or reads that file. Don't trigger it at module load: the oops would kill `insmod` with the module half loaded.
2. As root: save the old value, `echo 0 > /proc/sys/kernel/panic_on_oops`, run the trigger from a throwaway shell (`sh -c 'echo overflow > /proc/canarycheck'`), and put the old value back straight away, whatever the result.
3. Read the report from `dmesg`. Several tests can run in one boot.
4. Plain reboot when done, to clear the taint and any state the killed task left behind.

Conditions and pitfalls:
- **Every oops leaves the kernel somewhat dirty, so always reboot straight after the tests.** After the oopses of hardenings 14 and 15, RCU logged `WARNING ... rcu_eqs_enter` when that CPU next went idle, even after the wrong-cache `BUG()`, which holds no lock. On arm64 5.10 a kernel-mode oops enters the exception path and never leaves it (the task exits instead), which likely leaves RCU's idle accounting unbalanced on that CPU. Worse when the `BUG()` fires with IRQs off or a lock held: the page check (hardening 14) fires inside the page allocator, and the KFENCE report (hardening 15) fires under KFENCE's raw `meta->lock`. The task then exits with a raised `preempt_count`, and a held raw spinlock stays held, so a later user of it spins forever. Read the code path for locks before the run, start the watcher first, and reboot immediately after such a test.
- **Where it still panics or hangs.** An oops in interrupt context, in the idle task or in `init` still panics. A task killed while holding a lock leaves the lock held, and the next task to take it hangs. The slab canary checks run before SLUB takes any lock, so they are safe. For a new check, read the code path to see what is held at the `BUG()`.
- **Don't `rmmod` a module after an oops in one of its procfs handlers.** The dead task never released the proc entry, so `proc_remove()` waits forever. Run the remaining tests against the loaded module, then reboot.
- **Never leave `panic_on_oops` at 0.** The script restores it immediately after each test. A reboot also brings back the boot-time value of 1.
- **MediaTek's exception handler (aee) did not force a reboot on an oops:** three oopses on build 41, and the phone stayed up.
- **Kernel addresses from `/proc/kallsyms` read as 0, even for root,** because Android sets `kernel.kptr_restrict`. Lower it to 0 for the lookup and put it back. A test that takes an address must refuse 0: on 2026-12-02 an early `rocheck.sh` passed nine zero addresses and got nine NULL-pointer oopses instead of nine tests.
- A deliberate panic with the pstore record read after the reboot (see "Logs of failed boots") works too. It needs a reboot per test, and the record lives in pstore only until the next boot.

`lineage-build/port/canarycheck.sh` implements steps 1 to 3 for the slab canaries (hardening 11). Reuse its pattern for later checks that end in `BUG()`: `__ro_after_init` write faults, a wrong-cache `kmem_cache_free`, `BUG_ON_DATA_CORRUPTION`.

### Hardening 1 (2026-11-30): kernel stack offset randomisation

On every system call the kernel stack now starts at a random offset (6 bits, 16-byte steps, up to 1008 bytes), so an exploit can't rely on a fixed stack layout across calls. GrapheneOS turns it on by default (`50d3cc7f0c`); 5.10 lacks the code, so it was backported.

- Fork branch `kstack-offset` on `0eeac220ea3f`, upstream commits in order, each with a `[ backport to 5.10 ]` note where context differed:
  - `0d66ccc16270` jump_label `DECLARE_STATIC_KEY_MAYBE` (prerequisite), `51cba1ebc60d` init_on_alloc static branches;
  - `39218ff4c625` core, `70918779aec9` arm64 hook in `invoke_syscall()`, `2515dd6ce8e5`, `8cb37a5974a4`, `efa90c11f62e`, `375561bd6195`, `1ff297584fad`, `9c573cd31343`;
  - `6db1208bf95b` arm64 part only, with `get_random_int()` (5.10 has no `get_random_u16()`), `872bb37f6829`;
  - `37beb4256016` (2026-03, Cc stable): the offset is kept per task, not per CPU. It applies to arm64, which calls the hooks with preemption on: with per-CPU state a task could migrate during a syscall and leave the next offset on the old CPU unchanged, hence predictable.
  - Skipped `a96ef5848cb0` (2026-03): it swaps the CRNG for a per-CPU non-cryptographic PRNG to save syscall time. A speed gain that weakens the random source.
- **Our own fix for clang 12:** upstream's `efa90c11f62e` refuses the feature for Clang < 14 with `INIT_STACK_ALL_ZERO`, our exact setup (clang-r416183b, 12.0.5), because Clang < 14 has no `__builtin_alloca_uninitialized()` and zero-fills the offset area on every syscall. The top Makefile now collects the auto-init flags in `CC_FLAGS_AUTO_VAR_INIT`; arm64 builds `syscall.o` without them (it is already built without the stack protector) and selects a new `HAVE_ARCH_RANDOMIZE_KSTACK_NO_AUTO_INIT` that satisfies the Kconfig check. Every local in `syscall.c` is assigned before use.
  - Control: the same `__builtin_alloca` with clang 12 emits one `memset` call with the auto-init flags and none without.
  - In the LTO `vmlinux`, `invoke_syscall` reads `current->kstack_offset`, masks it with `0x3f0`, lowers `sp`, and has no `memset` and no stack canary. Shadow call stack and the CFI check on the syscall pointer stay in place.
- Defconfig: `RANDOMIZE_KSTACK_OFFSET=y`, `RANDOMIZE_KSTACK_OFFSET_DEFAULT=y`. `randomize_kstack_offset=off` on the command line turns it off.
- Also on the branch: `68ef8735d253` LKDTM `REPORT_STACK`, source only. `CONFIG_LKDTM` stays off; the test module is built outside the shipped tree.
- **Proof on the phone** (`lineage-build/port/kstack-entropy.sh`: loads a test-only `lkdtm.ko` with adb root, 1000 `REPORT_STACK` writes from one shell process, unloads it):
  - build 30: 1000 samples, **64 distinct offsets** (6 bits), -912 to +96 bytes from the first sample;
  - control, build 29: 1000 samples, 1 distinct offset (all 0). Build 29's `lkdtm.ko` is the same module with its import CRCs rewritten for build 29, computed by genksyms over build 29's source; the method matched all 61 CRCs that build 29's own modules carry.
- **Boot test: build 30** (`1796036485`, release) in slot B, back on adb 70 s after reboot, no pstore panic record. Against build 29: the same 321 modules; services the same apart from first-boot `apexd`/`artd`; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras and a Moto Camera photo; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth scan found 4 devices. The suspend test was skipped for this build at the owner's call.
- Fork `android12-5.10` at `b087a04a68be`; prebuilt fork commit `e5c8bfc`.

### Hardening 2 (2026-11-30): zero memory on free, and in early boot

Freed pages and slab objects are now zeroed, so a use-after-free read or a stale-data leak sees zeros instead of the old contents. GrapheneOS turns `INIT_ON_FREE_DEFAULT_ON` on (`4ab3fd8331`) and also zeroes all free memory early in boot (`8cfa00e17a`), before the kernel's memblock allocator hands any of it out raw (`memblock_phys_alloc` does not zero).

- Fork branch `init-on-free` on `b087a04a68be`:
  - `8f2e58b25b8a` defconfig: `INIT_ON_FREE_DEFAULT_ON=y` (`INIT_ON_ALLOC_DEFAULT_ON` was already on). `init_on_free=0` on the command line turns it off.
  - `5877ec714bd8` "zero memory in early boot" (Daniel Micay), backported: arm64 only, the declaration placed inside `__KERNEL__` in `memblock.h`, and the first `pr_info` given its missing newline. `bootmem_init()` calls `early_memzero()` over every free memblock range, before `early_memtest()`. In the LTO `vmlinux`, `bootmem_init` calls `early_memzero` right after `memblock_end_of_DRAM`.
  - Memory the bootloader hands over is left alone: free ranges exclude reserved and no-map regions, and every bootloader buffer on this phone is a reserved `mblock-*` region (pstore at 0x48090000 sits in `mblock-10-pstore`, so panic logs survive).
  - The kernel already zeroes boot memory with `init_on_free` when `memblock_free_all()` gives it to the buddy allocator (`__free_pages_core` goes through `free_pages_prepare`; 6.1 does the same), so the early pass adds the window before that.
- Coexistence: `KASAN_HW_TAGS` is built in but inactive here (`arm64.nomte` on the command line; these cores have no MTE), so the software zeroing path runs. KFENCE stays on.
- **Proof on the phone** (`lineage-build/port/freecheck.sh` loads the test-only `freecheck.ko`, source in `lineage-build/port/freecheck/`). It fills objects with 0xa5, frees them with IRQs off (so nothing on that CPU can reuse them), reads them back and counts the bytes. It also prints the `init_on_alloc`/`init_on_free` static keys. The boot banner (`mem auto-init: ...`) is not available: the log ring here starts about 40 s into boot, and `loglevel=0` keeps it out of the pstore console.
  - build 31: `init_on_alloc=1 init_on_free=1`; **no pattern byte survives** in kmalloc-64/256/1024/4096, a private 512-byte cache, or order-0 and order-2 pages; everything is zero except SLUB's 8-byte freelist word per object.
  - control, build 30: the pattern survives, all of it apart from that freelist word (for example 203,200 of 204,800 bytes for kmalloc-1024 and every byte of the freed pages). The module's import CRCs did not change between the two kernels, so the same `.ko` loads on both.
  - LKDTM's `READ_AFTER_FREE` was not used: it calls `BUG()` when it finds the memory poisoned, and `panic_on_oops=1` here. (Later checks like it use the method in "Proving checks that end in `BUG()` without a reboot".)
- **Cost**, A/B on one kernel: `freetoggle.ko` (test only) switches the `init_on_free` key off until the next reboot. Off is safe, because the allocator then zeroes on allocation again. On again is not, so there is no switch back, and a reboot restores it. Two pairs (on, off, reboot), `freebench.sh` pinned to cpu7, 5 runs each:
  - 3000 fork+exec+exit: 36.99 vs 35.97 s and 37.25 vs 36.31 s, so **+2.7%**;
  - 512 MiB write to /data with fsync: 1.40 / 1.43 s on vs 1.50 / 1.51 s off. With `init_on_alloc` also on, the page cache gets zeroed at allocation when free-zeroing is off, and at free when it is on, which falls outside the timed write. The cost moves rather than disappears;
  - Settings cold start: 659 / 661 ms on vs 653 / 662 ms off, no difference.
  - Boot: zeroing runs at 10.5 GB/s in the kernel (`freecheck zero_mb`), and the phone has 3.6 GB of RAM. Each boot pass over free memory costs about 0.35 s and there are two (early, then `memblock_free_all`), about 0.7 s in total. Both run before the kernel clock starts, so only wall time shows them. Build 31 plain reboots: adb back in 37.5 / 38.1 / 39.5 s, boot completed in 50.5 / 76.2 / 51.8 s. There is no build 30 figure on the same footing: its 70 s was a first boot after an OTA, and the slots weren't switched just to measure.
  - Unpinned runs of one build differed by 17% depending on which core ran the loop, which is why the benchmark is pinned.
- **Boot test: build 31** (`1796048360`, release) in slot A, back on adb 90 s after the install reboot (a first boot after an OTA), no pstore panic record. `kcheck.sh check` against build 30: the same 321 modules; services the same apart from first-boot `artd`; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras and a Moto Camera photo; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth found 5 devices. Five more reboots during the cost tests were clean. Suspend not run.
- Fork `android12-5.10` at `5877ec714bd8`; prebuilt fork commit `ac69648`.

### Hardening 3 (2026-11-30): BPF JIT constant blinding by default

`net.core.bpf_jit_harden` now defaults to 2, so the JIT blinds the constants of every BPF program, root's included. Each 32-bit immediate is emitted as `(imm ^ rnd)` followed by an XOR with `rnd`, using a fresh random value for each program. A JIT spray then cannot plant attacker-chosen bytes in executable kernel memory. GrapheneOS `efb9ffb108` (Daniel Micay).

- Fork commit `495e99bc5223` on `5877ec714bd8`, branch `bpf-jit-harden`: `int bpf_jit_harden __read_mostly = 2;` in `kernel/bpf/core.c`, applied unchanged. Value 1 would blind only programs from callers without `CAP_SYS_ADMIN`; Android's own programs are loaded by root, so 1 would leave them all unblinded.
- Config facts (build 30's `.config`): `BPF_JIT=y`, `BPF_JIT_ALWAYS_ON=y`, `BPF_JIT_DEFAULT_ON=y`, `BPF_UNPRIV_DEFAULT_OFF` not set. At boot, netbpfload (`packages/modules/Connectivity/bpf/loader/NetBpfLoad.cpp`) writes `bpf_jit_enable=1`, `bpf_jit_kallsyms=1` and `unprivileged_bpf_disabled=0`, and never touches `bpf_jit_harden`, so the compiled-in default holds. Nothing in the ROM tree, device or vendor init writes it either.
- Side effect: `bpf_jit_kallsyms_enabled()` returns false whenever `bpf_jit_harden` is set, so JIT-compiled BPF programs no longer appear in `/proc/kallsyms` (181 → 111 `bpf_prog_` lines; the 70 program symbols are gone). GrapheneOS ships the same behaviour.
- The change only initialises a variable, so no exported symbol changed CRC: all 173 `vendor_dlkm` modules are byte-identical to build 31's.
- **Proof on the phone** (`lineage-build/port/bpfcheck.sh` loads the test-only `bpfcheck.ko`, source in `lineage-build/port/bpfcheck/`). The module builds a classic BPF filter holding 16 distinct 32-bit constants and has `bpf_prog_create()` convert and JIT it. It reports `jited`/`blinded`, and counts how many constants still appear verbatim as the arm64 `MOVZ lo16; MOVK hi16, lsl #16` pair that `emit_a64_mov_i()` emits. It then looks up every program pinned under `/sys/fs/bpf` and reports its `blinded` flag. A root module is `CAP_SYS_ADMIN`, so the test tells 2 apart from 1.
  - build 32: `bpf_jit_harden = 2`; test filter `blinded=1`, **0 of 16 constants visible**, 52 instructions instead of 20; **all 70 boot-pinned programs blinded** (netd, clatd, tethering offload, lmkd memevents, GPU, uprobestats). They all loaded: the same 70 as on build 31.
  - control, build 31 (the same `.ko`): `bpf_jit_harden = 0`; test filter `blinded=0`, 16 of 16 constants visible; 0 of 70 pinned programs blinded.
  - With `AB=1`, `bpfcheck.sh` also loads the test filter with `bpf_jit_harden=0` on build 32 (unblinded, 16/16 visible), then restores 2 and checks it.
- **Cost:**
  - Blinding adds two instructions per constant, and the JIT image roughly doubles: netd's `egress_stats` grows from 2360 to 4003 instructions (15.6 to 31.1 KB), and `ingress_stats` from 1330 to 2244.
  - The 16-constant test filter, A/B on one kernel: 8.70 → 13.72 ns per run (median of 15 × 20000 runs), so about 0.3 ns per blinded constant executed.
  - Wi-Fi: a 50 MB HTTPS download ran at 2.6 MB/s on the phone, the same as from the build host to the same server. The internet connection caps it, so it can't show a per-packet difference; the phone had 741% of 800% CPU idle during it. Netd's per-packet programs run a fraction of their instructions per packet, so the added cost is a few nanoseconds per packet.
  - Program load: a one-off blinding pass at boot; adb was back 42 s after the install reboot.
- **Boot test: build 32** (`1796059610`, release) in slot B, back on adb 42 s after the install reboot, with no pstore panic record (`pmsg` only). `kcheck.sh check` against build 31: the same 321 modules; services the same apart from first-boot `apexd` and `artd`; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth found 2 devices. **Suspend** with the cable out: 517 suspend cycles and 11 aborts (last `alarmtimer`, as on build 29) in the first 9 minutes, no kernel reports.
- Fork `android12-5.10` at `495e99bc5223`; prebuilt fork commit `67a715a`.

### Hardening 4 (2026-11-30): no line-discipline autoload

`CONFIG_LDISC_AUTOLOAD` is off, so `dev.tty.ldisc_autoload` defaults to 0. A caller without `CAP_SYS_MODULE` that asks for an unregistered line discipline (`TIOCSETD`) now gets `EPERM` in `tty_ldisc_get()` before `request_module("tty-ldisc-N")`, so unprivileged code can no longer pull a rarely used ldisc module (n_gsm, n_hdlc, slip, ...) into the kernel. GrapheneOS `4e3c221812` (Daniel Micay).

- Fork commit `e64df6de8ddf` on `495e99bc5223`, branch `ldisc-autoload`: `# CONFIG_LDISC_AUTOLOAD is not set` in `dragonheart-frozen_defconfig`, which set it to `y` explicitly (GrapheneOS changes `gki_defconfig`, which we don't build from).
- Facts from build 32: registered ldiscs (`/proc/tty/ldiscs`) are `n_tty` 0, `input` 2, `n_hci` 15, `n_mtkstp` 16, `n_null` 27. All are built in except `n_mtkstp` (MediaTek connectivity, `wmt_drv`), which init loads explicitly. No shipped module provides another ldisc, so autoload could find nothing: no function changes.
- **Already mostly dead on Android:** AOSP `init.rc` writes an empty `kernel.modprobe` at early-init, and `__request_module()` returns `-ENOENT` at once when the path is empty. The config closes the path for good (and for the window before early-init) instead of relying on that write.
- The change touches no exported symbol: all `vendor_dlkm` modules are byte-identical to build 32's; only `Image.gz` and the `vendor_boot` ramdisk changed.
- **Proof on the phone** (`lineage-build/port/ldisccheck.sh`; `ldisccheck/ldisccheck.c` is a static no-libc arm64 binary). As the unprivileged `shell` user it opens a pty and tries `TIOCSETD` for N_GSM 21, N_HDLC 13, N_PPP 3, N_SLIP 1, N_NCI 25 and, as the control, the registered N_NULL 27. A kprobe on `__request_module` counts the calls it causes. `AB=1` reruns with the sysctl at 0 on the same kernel and restores it.
  - build 32, `ldisc_autoload` = 1: the five unregistered ldiscs fail with `EINVAL`, **5 `__request_module` calls**; N_NULL succeeds.
  - build 32 with the sysctl set to 0: `EPERM`, 0 calls; N_NULL succeeds. Output in `port/ldisccheck-b32.txt`.
  - **build 33, `ldisc_autoload` = 0 (the new default): `EPERM`, 0 calls**; N_NULL succeeds. Flipping the sysctl to 1 on build 33 brings back `EINVAL` and 5 calls, the positive control for the probe. Output in `port/ldisccheck-b33.txt`.
- **Cost:** none. Only `TIOCSETD` to an unregistered ldisc takes the changed path. `n_hci` (Bluetooth) and `n_mtkstp` (connsys: Wi-Fi, GNSS) register without autoload, and `/proc/tty/ldiscs` is unchanged.
- **Boot test: build 33** (`1796069674`, release) in slot A, with no pstore panic record. `kcheck.sh check` against build 32: the same 321 modules; services the same; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth scan found a device. GNSS: GPSTest tracked Galileo and BeiDou satellites with SNR indoors. Suspend with the cable out: 69 cycles and 2 aborts (`alarmtimer`) in 5 minutes of screen-off, no kernel reports.
- Fork `android12-5.10` at `e64df6de8ddf`; prebuilt fork commit `8b3cc8a`.

### Hardening 5 (2026-12-01): no binfmt_misc

`CONFIG_BINFMT_MISC` is off, so the kernel no longer has the `binfmt_misc` filesystem, which lets root register an interpreter for any file format. Android never uses it, so it is attack surface only. GrapheneOS `e5be7d3ece` (Daniel Micay).

- Fork commit `1a714712f4f0` on `e64df6de8ddf`, branch `binfmt-misc`: `# CONFIG_BINFMT_MISC is not set` in `dragonheart-frozen_defconfig` (GrapheneOS deletes the `=y` line from `gki_defconfig`).
- Nothing used it on build 33: listed in `/proc/filesystems` but never mounted, `/proc/sys/fs/binfmt_misc` empty, and no init `.rc` under `/system`, `/vendor` or `/odm`, or in the device and vendor trees, mentions it. Every `vendor_dlkm` module is byte-identical to build 33's; only `Image.gz` and the `vendor_boot` ramdisk changed.
- **Proof on the phone** (as root): build 33 lists `binfmt_misc` in `/proc/filesystems` and `mount -t binfmt_misc none <dir>` succeeds, showing `register` and `status`. Build 34 lists no `binfmt_misc`, the mount fails with `ENODEV` ("No such device"), and `/proc/sys/fs/binfmt_misc` does not exist. Output in `port/binfmtcheck-b33.txt`, `binfmtcheck-b34.txt`.
- **Cost:** none.
- **Boot test: build 34** (`1796108828`, release) in slot B, with no pstore panic record. `kcheck.sh check` against build 33: the same 321 modules; services the same; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth scan found a device.
- Fork `android12-5.10` at `1a714712f4f0`; prebuilt fork commit `f8fc4d1`.

### Hardening 6 (2026-12-01): no TIPC

`CONFIG_TIPC` is off, so the kernel no longer has the TIPC cluster-messaging protocol (`AF_TIPC`): a large, rarely used network stack that has had remotely and locally reachable memory bugs. GrapheneOS `638f50af1c` (Daniel Micay).

- Fork commit `8547dfed716a` on `1a714712f4f0`, branch `tipc`: `# CONFIG_TIPC is not set` in `dragonheart-frozen_defconfig`, and its dependents `TIPC_MEDIA_UDP`, `TIPC_CRYPTO` and `TIPC_DIAG` removed. GrapheneOS's change to the qcom and vivo ABI symbol lists doesn't apply here.
- Nothing used it on build 34: `/proc/net/protocols` showed TIPC with 0 sockets, and no init `.rc` mentions it.
- **Not the same thing:** MediaTek GenieZone's `gz_main_mod` and `gz_tz_system` import `tipc_k_connect`, `tipc_k_read` and similar. Those are Trusty IPC (`drivers/misc/mediatek/geniezone/gz-trusty/trusty-ipc.c`), not net/tipc, and they stay. `package`'s symbol closure passed, and on build 35 all `gz_*` modules are live, with `/dev/gz_kree` and `trusty-ipc-dev0` present.
- **ABI change:** `struct net_device` has a `tipc_ptr` field under `IS_ENABLED(CONFIG_TIPC)` (`include/linux/netdevice.h`), so the struct shrinks. The CRCs of symbols whose types reach it change (`init_net`, `dev_get_by_name`, `device_create`, ...), and 123 `vendor_dlkm` modules differ from build 34's. That is safe only because we build and ship every module together with the kernel; a module built for build 34 won't load on build 35.
- **Proof on the phone** (`lineage-build/port/tipccheck/tipccheck.c`, a static no-libc binary, run as root): build 34 opens `AF_TIPC` sockets of all four types (RDM, SEQPACKET, STREAM, DGRAM); build 35 gets `EAFNOSUPPORT` for each, and TIPC is gone from `/proc/net/protocols`. The `AF_INET` control opens on both. Output in `port/tipccheck-b34.txt`, `tipccheck-b35.txt`.
- **Cost:** none.
- **Boot test: build 35** (`1796114186`, release) in slot A, with no pstore panic record. `kcheck.sh check` against build 33: the same 321 modules; services the same; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth scan found a device.
- Fork `android12-5.10` at `8547dfed716a`; prebuilt fork commit `caccbb2`.

### Hardening 7 (2026-12-01): restricted sysrq

The kernel's magic sysrq keys now start disabled (mask 0 instead of 1), serial-console sysrq (a break on the UART followed by a key) is compiled out, and the `sysrq_always_enabled` boot parameter is ignored. Android's `init.rc` already writes `kernel.sysrq=0` at early-init, so this closes the window before that and the command-line override. GrapheneOS `9781c875ee` and `8041dc5c93` (Daniel Micay).

- Fork commits on `8547dfed716a`, branch `sysrq`: `4c836b5d820d` (`MAGIC_SYSRQ_DEFAULT_ENABLE=0x0`, `MAGIC_SYSRQ_SERIAL` off, and `MAGIC_SYSRQ_SERIAL_SEQUENCE` with it, in `dragonheart-frozen_defconfig`; GrapheneOS's ABI-list removals of `uart_try_toggle_sysrq` don't apply here) and `2c6e152bf8ab` (`sysrq_always_enabled_setup()` only prints "sysrq always enabled ignored.", applied unchanged).
- `/proc/sysrq-trigger` stays (`0220 root:system`; llkd and bugreports use it). Its writes skip the sysrq mask, so `echo w` as root works on both builds.
- `MAGIC_SYSRQ_SERIAL` guards only functions in `serial_core.h`, no struct field, and no shipped module imports `uart_try_toggle_sysrq` or `handle_sysrq`: every `vendor_dlkm` module is byte-identical to build 35's; only `Image.gz` and the `vendor_boot` ramdisk changed.
- **Proof from the kernel image** (`port/sysrqcheck-b35-vmlinux.txt`, `sysrqcheck-b36-vmlinux.txt`): in build 35's `vmlinux`, `sysrq_enabled` starts at 1 in `.data`, `sysrq_always_enabled` exists, `uart_try_toggle_sysrq` exists, and the string is "sysrq always enabled.". In build 36's, `sysrq_enabled` starts at 0, `sysrq_always_enabled` is gone (nothing writes it any more, so LTO drops it), `uart_try_toggle_sysrq` is gone, and `sysrq_always_enabled_setup` disassembles to a `printk` of "sysrq always enabled ignored." and `return 1`.
- **Proof on the phone** (root; `port/sysrqcheck-b35.txt`, `sysrqcheck-b36.txt`): `uart_try_toggle_sysrq` is in `/proc/kallsyms` on build 35 and absent on build 36; `kernel.sysrq` is 0 at runtime on both (init); `echo w > /proc/sysrq-trigger` prints "Show Blocked State" on both.
- **Cost:** none.
- **Boot test: build 36** (`1796122421`, release) in slot B, with no pstore panic record. `kcheck.sh check` against build 33 after a plain reboot: the same 321 modules; services the same; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth scan found a device.
- **Seen on the first boot after the OTA, not caused by this change** (userspace is the same as build 35's): `system_server` aborted once in `StorageManagerService.isHevcDecoderSupported()` -> `MediaCodecList`, with `IllegalArgumentException: lower must be less than or equal to upper` from `VideoCapabilities` parsing, and the runtime restarted (Bluetooth's restart then aborted in HCI init). It did not recur on a plain reboot then; it recurred on build 52's second boot (docs/05 "A1"), so it is intermittent; fixed in build 53 (docs/05 "Boot-time codec abort"). Separately, GMS 26.40.32 (unchanged since 2026-11-16) crashes in a background worker on `NetworkMonitorImpl.onAvailable`, because it calls `sendBroadcastAsUser` for user -1 (`USER_ALL`), which GmsCompat didn't redirect. Root cause found later the same day: GmsCompat was off on every boot that loaded GMS from the package parser cache, since 2026-11-29 or earlier, not caused by any kernel build; fixed in build 39 (docs/06 "Fixed: GmsCompat off ...").
- Fork `android12-5.10` at `2c6e152bf8ab`; prebuilt fork commit `7279461`.

### Hardening 8 (2026-12-01): no memory hotplug, randomized linear map

`CONFIG_MEMORY_HOTPLUG` is off, so the kernel can no longer add or remove RAM at runtime: `/sys/devices/system/memory` and the online/offline paths are gone. A phone never hotplugs memory. With hotplug gone, the revert of a 2020 FROMGIT commit brings back KASLR of the linear map (the kernel's direct mapping of all RAM). That commit sized the random range from the CPU's physical address range (1 TiB here) instead of from real DRAM, and with `VA_BITS=39` the linear region is only 256 GiB, so the linear map was never randomized on this phone: every slab and page address sat at a fixed offset from its physical address. GrapheneOS `3f80828bc7` and `1d86e1f024` (Daniel Micay).

- Fork commits on `2c6e152bf8ab`, branch `memhotplug`: `116133691175` (`# CONFIG_MEMORY_HOTPLUG is not set` in `dragonheart-frozen_defconfig`, which drops `MEMORY_HOTPLUG_SPARSE`, `MEMORY_HOTPLUG_DEFAULT_ONLINE` and `MEMORY_HOTREMOVE`; `ZONE_DEVICE` was already off; GrapheneOS's ABI-list removals don't apply here) and `14c7551701d4` (revert of `9ed19a53401e` "FROMGIT: arm64: mm: account for hotplug memory when randomizing the linear region", clean).
- Nothing used hotplug on build 36: all 32 memory blocks (128 MiB each) online, `auto_online_blocks` offline, no init `.rc` touches them. No shipped module (173 in `vendor_dlkm`, 176 in the `vendor_boot` ramdisk) imports a hotplug symbol; the only built-in callers are core code behind `#ifdef` (`arch/arm64/mm/mmu.c`, `kernel/resource.c`). `package`'s symbol closure passed.
- **ABI change:** `struct zone` (`span_seqlock`) and `struct pglist_data` (`node_size_lock`) lose their hotplug fields, so 130 `vendor_dlkm` modules differ from build 36's. As with TIPC, safe only because every module ships with the kernel; test modules for build 36 or older won't load.
- **Proof on the phone** (`lineage-build/port/linmapcheck.sh N`, root, N plain reboots): it reads `_text` and the lowest slab address in `/proc/net/unix` and `/proc/net/netlink` (with `kptr_restrict` briefly 1) and prints how many GiB above `PAGE_OFFSET` (`ffffff8000000000`) the linear map starts. Build 36, four boots: `_text` moves every boot (image KASLR works; the bootloader passes `kaslr-seed`), the linear map starts at 0 GiB every time. Build 37, four boots: 134, 160, 12 and 107 GiB. `/sys/devices/system/memory` exists on build 36 and is gone on build 37. Output in `port/linmapcheck-b36.txt`, `linmapcheck-b37.txt`.
- **Cost:** none expected (one multiply at boot).
- **pstore still works:** ramoops sits at a fixed physical address (`0x48090000`), mapped with `ioremap`, so the linear map moving doesn't affect it; the three plain reboots each kept `console-ramoops-0` and `pmsg-ramoops-0`. The first boot after the install had an empty `/sys/fs/pstore` (build 36's first boot did have records); not seen again.
- **Boot test: build 37** (`1796128521`, release) in slot A, with no pstore panic record. `kcheck.sh check` against build 33: the same 321 modules; services the same; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth scan found a device (run once the owner unlocked: on a locked phone the pairing screen stays behind the keyguard and no scan runs). The GMS crashes from build 36 show up here too (fixed in build 39, docs/06).
- Installed with the phone locked: `update_engine_client --update --payload=file:///data/ota_package/update.zip --offset=<payload.bin offset> --size=<size> --headers="<payload_properties.txt>"` as root. Without `--update` the client exits 0 in a few ms and does nothing. update_engine logs to `/data/misc/update_engine_log/`, not to logcat. It is about 4 times slower while the phone dozes; `svc power stayon true` plus a wake key fixes that.
- Fork `android12-5.10` at `14c7551701d4`; prebuilt fork commit `dab107d`.

### Hardening 9 (2026-12-01): maximum mmap and stack randomization from boot

Two changes. `ARCH_MMAP_RND_BITS` goes from 18 to 24 and `ARCH_MMAP_RND_COMPAT_BITS` from 11 to 16, the maximums for 39-bit VA. Android `init` writes those maximums to `vm.mmap_rnd_bits` and `vm.mmap_rnd_compat_bits` once it runs, so this covers init itself and anything started before that. The stack placement mask follows the same values instead of a hard-wired 18 bits (64-bit) and 11 bits (32-bit), so the sysctls now also widen stack randomization, for every process. GrapheneOS `1e148a5071` (flawedworld) and `ab9f106255` (Daniel Micay).

- Fork commits on `14c7551701d4`, branch `mmap-rnd`: `03314d3320c1` (defconfig) and `446a3cd870c2` (`STACK_RND_MASK` in `arch/arm64/include/asm/elf.h` built from `mmap_rnd_bits`/`mmap_rnd_compat_bits`, applied unchanged). The phone runs 32-bit processes (zygote, `mediaserver`, `drmserver`, ...), so the compat value matters.
- 22 `vendor_dlkm` modules differ from build 37's, but only in the hash suffix of LTO-promoted local symbol names (`pwm_version.llvm.<hash>`) and the build ID: `.text`, `.data`, `.rodata`, `__versions`, `.init.text` and `.exit.text` are byte-identical in all 22. `asm/elf.h` feeds the bitcode hash, not the code.
- **Proof on the phone** (`lineage-build/port/stackcheck.sh <maps32> 400`, root; `maps32` is a static no-libc ARM binary in `port/stackcheck/` that prints its own `/proc/self/maps`): for 400 fresh execs each, how far below the top of user space the `[stack]` ends, and with `REBOOTS=n` where init's stack and highest mapping sit on each boot.

  | | build 37 | build 38 |
  |---|---|---|
  | 64-bit exec stack, max below top | 1021 MiB (mask: 1 GiB) | 65508 MiB (mask: 64 GiB) |
  | 32-bit exec stack, max below top | 7 MiB (mask: 8 MiB) | 255 MiB (mask: 256 MiB) |
  | init stack below top, per boot | 445, 348, 855, 120 MiB | 5686, 38262 MiB |
  | init highest mapping below its stack | 1242, 732, 644, 1359 MiB | 95796, 55992 MiB |

  On build 37 the sysctls were already 24/16, yet exec'd stacks stayed inside the old fixed masks. Output in `port/stackcheck-b37.txt`, `stackcheck-b38.txt` (the third build 38 boot sample was lost when the Windows adb server exited; see below).
- **Cost:** none measured; the mmap base moves down by up to 64 GiB more to leave room for the stack range, out of a 512 GiB address space.
- **Boot test: build 38** (`1796141746`, release) in slot B, with no pstore panic record. `kcheck.sh check` against build 33: the same 321 modules; services the same; kernel log free of panic, CFI, UBSAN, KASAN and KFENCE reports (only Trustonic `DEBUG:` lines); functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth on. The crash buffer holds the GmsCompat crashes fixed in build 39 (docs/06 "Fixed: GmsCompat off ...").
- Fork `android12-5.10` at `446a3cd870c2`; prebuilt fork commit `36ce7ea`. Build 38 was not published: build 39 (`1796144789`, the same kernel plus the GmsCompat parser-cache fix, docs/06) shipped it.

### Hardening 10 (2026-12-01): credential and scatterlist checks

Two debug options that GrapheneOS ships turned on, because they catch memory corruption in use. `DEBUG_CREDENTIALS` gives every `struct cred` a magic value (`CRED_MAGIC`) and a subscriber count, and checks both whenever a task's credentials are installed, overridden, used by SELinux or `open`, or released at exit. Corrupted or freed credentials then stop the kernel (`BUG()`, which is a panic here: `panic_on_oops=1`) instead of being used. `DEBUG_SG` adds `BUG_ON`s to the inline scatterlist helpers: no page pointer on a chain entry (`sg_assign_page`, `sg_page`), and no `sg_set_buf` on an address outside the linear map (a vmalloc or `VMAP_STACK` buffer, whose `virt_to_page` would be wrong). GrapheneOS `4cf3294463` and `f737827927` (Daniel Micay).

- Fork commits on `446a3cd870c2`, branch `debug-checks`: `88a97cac3839` (`CONFIG_DEBUG_SG=y`) and `febfa52e3a20` (`CONFIG_DEBUG_CREDENTIALS=y`), both in `dragonheart-frozen_defconfig`. GrapheneOS's `abi_gki_aarch64_pixel` hunk is dropped: this tree has no Pixel symbol list and `TRIM_UNUSED_KSYMS` is off. Both depend only on `DEBUG_KERNEL` (already on) and survived `olddefconfig`.
- On 5.10, `DEBUG_SG` adds no struct field (the old `sg_magic` is gone), only inline checks. `DEBUG_CREDENTIALS` adds `subscribers`, `put_addr` and `magic` to `struct cred` (now 184 bytes, magic at offset 16).
- **ABI change:** all 173 changed `vendor_dlkm`/`vendor_boot` modules have moved import CRCs (1074 distinct symbols, from `__alloc_skb` to `PDE_DATA`), because `struct cred` reaches almost every header through `task_struct`. Safe only because every module ships with the kernel; test modules for build 39 or older won't load.
- **Proof, `DEBUG_CREDENTIALS`** (`lineage-build/port/credcheck.sh [credcheck.ko]`, root; module source in `port/credcheck/`). The module takes fresh credentials from `prepare_creds()`, checks the magic, overwrites it, asks `creds_are_invalid()`, and puts it back before `abort_creds()`, so it reports instead of hitting `BUG()`. Kprobes count calls to the checkers for 5 s while the script runs execs from a second shell.
  - Build 39 (control): none of `creds_are_invalid`, `__invalid_creds`, `__validate_process_creds`, `validate_creds_for_do_exit` in `/proc/kallsyms`.
  - Build 40: all four present; magic `0x43736564` = `CRED_MAGIC`; fresh creds valid, corrupted creds invalid (`RESULT PASS`); 5811 and 6717 `creds_are_invalid` calls and 529 and 487 `__validate_process_creds` calls in 5 s, over two runs. The load is a second shell exec-ing `true`; each exec costs about 0.33 s on the phone. `validate_creds_for_do_exit` got 0 hits: LTO inlined it into `do_exit`, which reaches `__validate_process_creds` directly.
  - Output in `port/credcheck-b39.txt`, `credcheck-b40.txt`.
- **Proof, `DEBUG_SG`** (`lineage-build/port/bugtable.py <vmlinux> scatterlist.h`, from the vmlinux, since a runtime trip would panic). It counts `__bug_table` entries (`GENERIC_BUG_RELATIVE_POINTERS` and `DEBUG_BUGVERBOSE` record file and line for each) by source line. Build 39: 37 sites, all at `scatterlist.h:95` (the always-on alignment check). Build 40: 252 sites, the same 37 plus 80 at line 97 (`sg_assign_page`), 104 at line 127 (`sg_page`) and 31 at line 143 (`sg_set_buf`). Output in `port/sgcheck-b39.txt`, `sgcheck-b40.txt`. No driver tripped a check during boot or `kcheck` (storage, USB, Wi-Fi, camera, crypto, modem all use scatterlists).
- **Cost:** not measured. `DEBUG_CREDENTIALS` adds atomic subscriber updates and a magic compare to each credential change and to exec, exit and `open`; `DEBUG_SG` adds a compare and branch per scatterlist helper. No runtime switch exists for an A/B on one kernel.
- **Boot test: build 40** (`1796154416`, release) in slot B, first boot in 42 s, no pstore panic record. `kcheck.sh check` against build 33: the same 321 modules; services the same (`apexd` still running on the first boot); kernel log free of panic, CFI, UBSAN, KASAN, KFENCE and `CRED:` reports; functionfs; Wi-Fi; 3 cameras; modem; 12 input devices; fingerprint, 0 HAL deaths; GPU; Bluetooth on; empty crash buffer; GmsCompat process up.
- Fork `android12-5.10` at `febfa52e3a20`; prebuilt fork commit `2f0d0ea`.

### Hardening 11 (2026-12-02): slab canaries

Every SLUB object gets an 8-byte canary right after it (after the free pointer when that sits outside the object). Each cache has two secrets: the canary holds `(secret ^ its own address) & CANARY_MASK`, using the "active" secret while the object is allocated and the "inactive" one while it is free. Allocation checks for inactive and switches to active; free checks for active and switches to inactive; hardened usercopy checks for active before copying a slab object to or from user space. A mismatch is a `BUG()`, which is a panic here (`panic_on_oops=1`). This catches linear overflows past an object (detected at its free), double frees that freelist hardening misses (A, B, A), and use-after-free reads and writes through `copy_*_user`. On 64-bit the canary's lowest byte is always 0, so the canary also ends a string that overruns the object. GrapheneOS `fb40683df3` (Daniel Micay; KFENCE compatibility by Levente Polyak) and `e4c76d08d7` (Abhinav Jhanwar: switch the canaries on the bulk-alloc error path too, or its free hits `BUG()`).

- Fork commits on `febfa52e3a20`, branch `slab-canary`: `3bf95132e6a5` (the canaries), `fee4b4fe7d80` (bulk-alloc error path) and `424a400cf2b5` (ours: compute the canary address with the KASAN tag stripped).
- **5.10 notes:** the option goes in `init/Kconfig`; `struct page` instead of `struct slab`; 5.10's `build_detached_freelist()` also calls `slab_free_hook()` for KFENCE objects and passes `canary=false`. The option needs `!SLAB_MERGE_DEFAULT`, which was already off; `olddefconfig` gives `CONFIG_SLAB_CANARY=y` by default. Without our third commit, an active KASAN HW-tags setup would have hit `BUG()` on every free: the object pointer carries a different tag at setup, allocation and free, and `__check_heap_object()` strips the tag before it checks. HW tags are inactive here (`arm64.nomte`), so that commit changes nothing on this phone.
- **ABI change:** `struct kmem_cache` gains two words, so the 80 modules that import slab symbols have new CRCs. A test module built for build 40 or older won't load on 41.
- **Proof** (`lineage-build/port/canarycheck.sh <ko> [overflow|doublefree|uaf|bench:N]`, root; module source in `port/canarycheck/`). At load, the module prints the layout of a private 64-byte cache and of every kmalloc cache. On a canary kernel it also checks 1000 objects. Each test runs in the writing shell's own context with `panic_on_oops` set to 0 for the duration, so a detection kills only that shell with an oops; see "Proving checks that end in `BUG()` without a reboot" above. Reboot afterwards (the kernel is tainted).
  - Build 40 (control): private cache size 64. A 1-byte overflow followed by a free: "NOT detected". `copy_to_user` from a freed object: "NOT detected"; it copied 64 bytes, 8 of them non-zero (the obfuscated free pointer). The double-free test is refused there: it would corrupt the freelist silently.
  - Build 41: private cache size 72, canary at offset 64. Of 1000 objects, 1000 held the active canary while allocated and 1000 the inactive one after free. The first byte was 0 in all 1000, and the two secrets differ. The overflow (one `0x41` byte at +64, then free) hit `kernel BUG at mm/slub.c:480` (`check_canary`) in `slab_free_freelist_hook` from `kmem_cache_free`. The A, B, A double free hit the same BUG on the second free of A. The usercopy from a freed object hit it in `__check_heap_object` from `__check_object_size`, before any byte was copied. Each time, only the writing shell died (exit 139).
  - From the vmlinux (`bugtable.py <vmlinux> mm/slub.c`): build 41 has 8 inlined `check_canary` BUG sites at `slub.c:480`; build 40 has none. The other 26 `slub.c` sites are unchanged.
  - Output in `port/canarycheck-b40.txt`, `canarycheck-b41*.txt`, `slubbug-b40.txt`, `slubbug-b41.txt`.
- **Cost, memory: about 110 MiB more slab.** The 8 bytes alone would be small. But 5.10 aligns every power-of-two kmalloc cache to its own size (`create_boot_cache()`: `kmalloc(4096)` must be page-aligned), so object plus canary rounds up to the next power of two: kmalloc-128 now takes 256 bytes per object, kmalloc-4k 8192. GrapheneOS's 6.1 tree has the same rule, so their kernels pay this too. `port/slabcost.py` packs build 40's live objects (after 9 h 51 min of uptime) with build 41's layout: 309 → 420 MiB, **+110.6 MiB (+36%)**. kmalloc-4k accounts for +53 MiB, kmalloc-128 for +23 MiB, the other kmalloc caches for +22 MiB, and the 8 bytes in every other cache for the rest. That is 3% of this phone's 3.6 GB. Build 41 already had 389 MB of slab 4 minutes after boot; build 40 had 347 MB after 9 h 51 min. Dropping the alignment for kmalloc would save most of it, but drivers rely on it, so it stays.
- **Cost, time** (`bench:200000`, 200,000 alloc+free pairs pinned to cpu7, two runs each): private 64-byte cache 84.1/85.8 ns → 86.2/88.7 ns (+3%); `kmalloc(64)` 84.5/84.5 → 90.6/96.1 ns (+7 to 14%). For kmalloc, `init_on_free` now also zeroes the larger padding.
- **Boot test: build 41** (`1796196197`, release) in slot A, adb back 73 s after an OTA reboot, plain reboot 36 s. `kcheck.sh check` against build 33: the same 321 modules, services the same (`apexd` running on the first boot), kernel log free of panic, CFI, UBSAN, KASAN, KFENCE and `CRED:` reports. functionfs, Wi-Fi, 3 cameras, modem, 12 input devices and GPU all checked. Fingerprint: 0 HAL deaths. Bluetooth on, crash buffer empty.
- Fork `android12-5.10` at `424a400cf2b5`; prebuilt fork commit `e358330`.

### Hardening 12 (2026-12-02): read-only after boot: softirq table, slab state, sysctl bounds

Variables that are set during boot and never written again move into `.data..ro_after_init`, which `mark_rodata_ro()` maps read-only when boot ends. A kernel write primitive can then no longer change them; the write faults. The targets are classic overwrite targets: the softirq handler table (`softirq_vec`, function pointers), the slab allocator's global state and boot-time configuration, and the minimum and maximum bounds that sysctl handlers check writes against (raise `max_extfrag_threshold` or `long_max`, and the sysctl accepts any value). GrapheneOS `e665e61245` (`__read_only`), `8265b3d2e6`, `edefb0a87e`, `ce25d0993e`, `dde22b2c72`, `f477fb8b15` (Daniel Micay, from PaX's KERNEXEC).

- Fork commits on `424a400cf2b5`, branch `ro-after-init`: `a6934d4e5265` (`__read_only`), `b153215ad1f9` (`softirq_vec`, page-aligned), `9ab5f2004fde` (`slab_state`, `slab_nomerge`), `3498e95508d7` (`kmem_cache`), `18bc3e4cbef5` (`slub_debug`, `slub_debug_string`, `disable_higher_order_debug`, `slub_min_order`, `slub_max_order`, `slub_min_objects`) and `cc279ab6a08c` (sysctl bounds).
- **5.10 notes:** the slab commits only needed new context. The sysctl commit is different on 5.10. There, the bounds live in `kernel/sysctl.c` and are mostly writable `static int`s, which is what PaX protected; by 6.1 most had become `const` or moved. So every bound in the file that is only an `extra1`/`extra2` or read-only `.data` is marked: 18 in all. That covers GrapheneOS's set, plus the `SCHED_DEBUG` granularity and tunable-scaling bounds and the `COMPACTION` extfrag bounds. The `const` arrays (`sysctl_vals`, `android_gki_sysctl_vals`, `cap_last_cap`) are left alone: on arm64, `.rodata` turns read-only at the same `mark_rodata_ro()` as `.data..ro_after_init`, so moving them would change nothing. `sixty` isn't built (`LOCKUP_DETECTOR` is off).
- **Safety check before the build:** a write after `mark_rodata_ro()` would now fault, so every writer of every marked variable was read. All are `__init`: the 11 `open_softirq()` callers (`softirq_init`, `rcu_init`, `init_timers`, `hrtimers_init`, `init_sched_fair_class`, `blk_mq_init`, `irq_poll_setup`, `net_dev_init`), `kmem_cache_init`, `create_kmalloc_caches`, `slab_sysfs_init` (a late initcall, which still runs before `mark_rodata_ro()`), and the `__setup` handlers. `parse_slub_debug_flags()` also runs at cache creation, but it writes `disable_higher_order_debug` only when called with `init=true`, from `setup_slub_debug`. `open_softirq` is not exported, so modules can't write the table.
- **LTO:** `slab_nomerge` no longer exists in the vmlinux. It starts `true` (`SLAB_MERGE_DEFAULT` is off) and `setup_slab_nomerge` only stores `true`, so LTO folded it into a constant. LTO also renames statics with a `$<hash>` or `.llvm.<n>` suffix; the proof scripts accept both.
- **ABI:** no import CRC changed. 35 modules differ only in build IDs and LTO hashes (`__versions` identical), so the same test module loads on builds 41 and 42.
- **Proof, static** (`lineage-build/port/rostatic.py <System.map> <symbols>`; symbol list in `port/rocheck/symbols.txt`). Build 41: all 27 marked variables sit in `.data` (15) or `.bss` (12). Build 42: all 27 sit between `__start_ro_after_init` and `__end_ro_after_init`. Output in `port/rostatic-b41.txt`, `rostatic-b42.txt`.
- **Proof, runtime** (`lineage-build/port/rocheck.sh <ko> <symbol>:<size> ...`, root; module source in `port/rocheck/`). For each symbol, the module reads the value at its `kallsyms` address and writes the same value back from a throwaway shell, with `panic_on_oops=0` for that one write (see "Proving checks that end in `BUG()` without a reboot"). Nine targets: `softirq_vec`, `kmem_cache`, `slab_state`, `slub_debug`, `slub_min_order`, `ngroups_max`, `long_max`, `hung_task_timeout_max`, `max_extfrag_threshold`.
  - Build 41 (control): all nine writes succeeded.
  - Build 42: all nine faulted with `Unable to handle kernel write to read-only memory at virtual address <the symbol>` (ESR `0x9600004e`, a permission fault on a write), and only the writing shell died. Reads still gave the right values (`ngroups_max` 65536, `max_extfrag_threshold` 1000, `long_max` 2^63-1).
  - The sysctls still enforce their bounds: `vm.extfrag_threshold` takes 500 and rejects 1001, `kernel.ngroups_max` stays read-only, `kernel.hung_task_timeout_secs` takes a write.
  - Output in `port/rocheck-b41.txt`, `rocheck-b42.txt`.
- **Cost:** none measurable. The variables only change section; `softirq_vec` now starts on its own page (`__aligned(PAGE_SIZE)` in place of cache-line alignment).
- **Boot test: build 42** (`1796205546`, release) in slot B, adb back 53 s after the OTA reboot, plain reboot 41 s, no panic record of its own. pstore held build 41's nine oopses from the test run, which shows that pstore keeps oopses as well as panics. `kcheck.sh check` against build 33: the same 321 modules and services; kernel log clean; functionfs, Wi-Fi, 3 cameras, modem, 12 input devices, fingerprint (0 HAL deaths), GPU and Bluetooth all fine; empty crash buffer. Its kernel-log pattern used to match the `BUG:` in Trustonic's `DEBUG:` lines (logged at each PIN unlock); it now looks for `[^E]BUG:` and `kernel BUG at`.
- Fork `android12-5.10` at `cc279ab6a08c`; prebuilt fork commit `970f10f`.

### Hardening 13 (2026-12-02): randomized low bits of the heap start and the argument block

Stock 5.10 randomizes where a new process's `brk` heap starts (within 1 GiB, 32 MiB for 32-bit processes), but only in whole pages, so the low 12 bits are always 0. It also places the argument and environment strings at a fixed offset within the top stack page. A leaked or guessed page address then gives the exact address of the heap start and of `argv`/`envp`. Now both also get random low bits: `arch_randomize_brk()` returns `brk + random % range + PAGE_SIZE`, which is unaligned and at least one page past the end of `.bss` (stock can put the heap directly after `.bss`), and exec XORs random low bits into the top of the argument block. The `brk` syscall treats an unaligned heap start as an empty heap, so the first page is mapped only when the heap is first grown (no early heap mapping for programs that never use `brk`). Bionic's allocators use `mmap`, so on Android this mostly hardens static binaries and programs that call `sbrk`. GrapheneOS `c39992b0bc`, `46a242c157`, `d1e21c52b5` and `3b6967ca42` (Daniel Micay, after PaX's RANDUSTACK; the argument-block change respects `ADDR_NO_RANDOMIZE`, from Levente Polyak).

- Fork commits on `cc279ab6a08c`, branch `brk-rnd`: `576d3db475fb`, `08a1459359b9`, `70bf7fe377a7` (all three applied unchanged) and `4950a9c3bf8d` (exec: the include goes after `linux/io_uring.h`).
- **5.10 notes:** arm64 uses the generic `arch_randomize_brk()` in `mm/util.c` (`ARCH_WANT_DEFAULT_TOPDOWN_MMAP_LAYOUT`). `COMPAT_BRK` is off, so `min_brk` is `start_brk`, which is what the unaligned-heap handling in `brk()` expects.
- **ABI:** none. Every module is byte-identical; only `Image.gz` and the `vendor_boot` ramdisk changed.
- **Proof** (`lineage-build/port/brkcheck.sh [N]`, adb shell user, no root; source in `port/brkcheck/`, a static no-libc binary built for arm64 and for 32-bit ARM with the kernel's clang). Each exec prints its start `brk`, the end of its `.bss`, its stack pointer and the address of `argv[0]`. Over 200 execs per binary:
  - Build 42 (control): 1 distinct page offset of the start `brk` (always 0) and 1 of `argv[0]` (always `0x894`), for both 64- and 32-bit. In one 32-bit exec out of 200, the heap started directly after `.bss` (gap 0).
  - Build 43: 64-bit, 194 distinct `brk` page offsets and 195 of `argv[0]`; 32-bit, 198 and 193. Smallest gap after `.bss`: `0x1bf5` (32-bit) and `0x1a15df` (64-bit), never under one page.
  - The binary's `t` mode grows the heap by 1 byte, then over three pages, shrinks it back to the start and grows it again, writing into each new range. It passed on both builds and both ABIs; on build 43 that includes an unaligned start (`0x1b5a2eed`, `0x18a4467`).
  - The stack pointer's page offset already varied on both builds (135 to 147 distinct): arm64's `arch_align_stack()` randomizes it within the page.
  - Output in `port/brkcheck-b42.txt`, `brkcheck-b43.txt`.
- **Cost:** none measurable; a few random bytes per exec.
- **Boot test: build 43** (`1796215254`, release) in slot A, adb back 61 s after the OTA reboot, no panic record of its own (pstore still held build 42's nine `rocheck` faults). `kcheck.sh check` against build 33: the same 321 modules and services, kernel log clean. functionfs, Wi-Fi, 3 cameras, modem, 12 input devices, fingerprint (0 HAL deaths), GPU and Bluetooth all fine; crash buffer empty.
- Fork `android12-5.10` at `4950a9c3bf8d`; prebuilt fork commit `312d7b0`.

### Hardening 14 (2026-12-02): verify that freed pages stay zero

With `init_on_free` (hardening 2), every page is zeroed when it is freed. Now every page is also checked when it is next allocated: `prep_new_page()` reads each page of the new allocation and calls `BUG()` if any byte is non-zero. A write to a page after it was freed is caught at the next allocation, before the new owner can use stale data or a planted value. That covers kernel code, a driver, a DMA engine or the TEE. It also guarantees that `__GFP_ZERO` allocations really are zero: 5.10 skips zeroing on allocation when `init_on_free` is on and relies on the free-time zeroing alone. GrapheneOS `1c179c83c8` (Daniel Micay), `CONFIG_PAGE_SANITIZE_VERIFY`, default y.

- Fork commit on `4950a9c3bf8d`, branch `page-verify`: `9b015f76b66b`.
- **5.10 notes:** `verify_zero_highpage()` goes after `clear_highpage()`, outside the `CONFIG_HIGHMEM` blocks; the option goes at the end of the memory-initialization menu (5.10 has no `ZERO_CALL_USED_REGS`).
- **Checked before building**, because a page that reaches the free lists without being zeroed would trip the check at its first allocation, probably during boot. 5.10's `post_alloc_hook()` already skips zeroing on allocation when `init_on_free` is on, so the check sees each page exactly as the free path left it. Every route into the free lists goes through `free_pages_prepare()`, which zeroes: boot (`__free_pages_core`), `free_reserved_page()`, CMA (`init_cma_reserved_pageblock`), pcp drains (pages already prepared). Android's page-allocator vendor hooks that could divert pages (`free_unref_page_bypass`, `rmqueue_bulk_bypass`, `pcplist_add_cma_pages_bypass`, ...) are registered nowhere in the tree, and every module we ship is built from it.
- **ABI:** no import CRC changed (72 modules differ only in build IDs and LTO hashes).
- **Proof** (`lineage-build/port/pagecheck.sh <ko> [uaf] [bench:N]`, root; module source in `port/pagecheck/`). `uaf` keeps IRQs off on one CPU while it allocates an order-0 page, frees it, writes `0x5a` at offset 100 (a write after free) and allocates again. The per-CPU free list is LIFO, so the same page comes back.
  - Build 43 (control), 3 runs: the same page came back each time with `0x5a` still in it, a dirty page handed out despite `init_on_free`.
  - Build 44: `kernel BUG at include/linux/highmem.h:321` (`verify_zero_highpage`) in `prep_new_page` ← `get_page_from_freelist` ← `test_uaf`. The BUG fires with IRQs off and the pcp lock held, so this oops is less clean than those in hardenings 11 and 12: the dying shell exited with `preempt_count 2`, and CPU 6 then logged an RCU warning (`rcu_eqs_enter`) in idle. The phone stayed up and was rebooted right away. Output in `port/pagecheck-b43.txt`, `pagecheck-b44.txt`, `pagecheck-b44-uaf-dmesg.txt`.
  - No false positives: a clean boot, `kcheck`, and a DMA stress with the camera previewing (an active camera client) for 20 s, a 15 s `screenrecord` (GPU and video encoder, 16 MB written) and a 50 MB Wi-Fi download produced no BUG.
- **Cost:** the check reads every allocated page. In isolation (`bench`, 100,000 alloc+free pairs, pinned to cpu7) an order-0 pair goes from 133 to 395 ns and an order-3 pair from 543 to 2615 ns, so about 262 ns per page verified while the page is still in cache. In real work it's much less. `freebench.sh` (two runs: 3000 fork+exec, a 512 MiB `dd`, a Settings cold start) allocated 3.24 million pages in 64 s (`/proc/vmstat pgalloc_*`, which counts pages). At 262 ns each that's 0.85 s, **about 1.5%** of the work; up to about 2.5% if the pages being checked have gone cold in DRAM. There's no runtime switch for a same-kernel A/B: turning `init_on_free` off also turns allocation-time zeroing back on.
- **Boot test: build 44** (`1796221647`, release) in slot B, adb back 41 s after the OTA reboot, kernel log clean. `kcheck.sh check` against build 33: the same 321 modules and services; functionfs, Wi-Fi, 3 cameras, modem, 12 input devices, fingerprint (0 HAL deaths), GPU and Bluetooth all fine; crash buffer empty.
- Fork `android12-5.10` at `9b015f76b66b`; prebuilt fork commit `a0b2341`.

### Hardening 15 (2026-12-02): corruption reports stop the kernel: wrong-cache frees and KFENCE

`BUG_ON_DATA_CORRUPTION` (already on here) turns detected list and data corruption into `BUG()` instead of a warning. Two more detectors now follow it. Freeing a slab object to a cache it doesn't belong to (`kmem_cache_free(A, object from B)`, a sign of type confusion or a forged pointer) used to `WARN` and quietly free the object to its real cache. Now it is a `BUG()`. A KFENCE report (out-of-bounds access, use-after-free or corrupted canary on a sampled allocation) used to be logged while the kernel carried on; now the report is followed by `BUG()`. Here `BUG()` means a panic (`panic_on_oops=1`). GrapheneOS `2257d8256c` (anupritaisno1) and `64fb6ce4b8` (Daniel Micay).

- Fork commits on `9b015f76b66b`, branch `data-corruption`: `bddd141b70e2` (applied unchanged) and `43170141025c` (5.10 open-codes the `panic_on_warn` check that 6.1 calls `check_panic_on_warn()`; the `BUG_ON` goes in front of it).
- **ABI:** none. Every module is byte-identical; only `Image.gz` and the ramdisk changed.
- **Risk:** any KFENCE report, including one from a vendor driver, now takes the phone down instead of being logged. No KFENCE report has appeared in any `kcheck` kernel log from build 29 to 45.
- **Proof** (`lineage-build/port/datacheck.sh <ko> wrongcache kfence`, root; module source in `port/datacheck/`; one `.ko` serves both builds). `wrongcache` frees an object of `datacheck_b` to `datacheck_a`. `kfence` allocates `kmalloc(32)` until KFENCE samples one (406 and 700 tries), writes one byte into its canary area (beside the object, in the same page), then frees it.
  - Build 44 (control): `cache_from_obj: Wrong slab cache. datacheck_a but object is from datacheck_b`, a `WARNING` at `mm/slab.h:512`, and the free went ahead; `BUG: KFENCE: memory corruption in dc_write`, and the shell carried on. Both shells exited 0.
  - Build 45: `kernel BUG at mm/slab.h:511` in `kmem_cache_free`, and `kernel BUG at mm/kfence/report.c:263` in `kfence_report_error` ← `kfence_guarded_free`, right after the KFENCE report. Both shells died (exit 139).
  - The KFENCE `BUG()` is not lock-free: 5.10's `kfence_guarded_free()` checks the canaries while holding the object's raw `meta->lock` with IRQs off, and the oops leaves that lock held (the shell exited with `preempt_count 2`). The phone was rebooted right away.
  - Output in `port/datacheck-b44.txt`, `datacheck-b45.txt`, `datacheck-b45-dmesg.txt`.
- **Cost:** none; both paths run only after corruption has been detected.
- **Boot test: build 45** (`1796226872`, release) in slot A, adb back 52 s after the OTA reboot, kernel log clean. `kcheck.sh check` against build 33: the same 321 modules and services; functionfs, Wi-Fi, 3 cameras, modem, 12 input devices, fingerprint (0 HAL deaths), GPU and Bluetooth all fine; crash buffer empty.
- Fork `android12-5.10` at `43170141025c`; prebuilt fork commit `bfe3b71`.

### Hardening 16 (2026-12-05): forced module signing

The kernel now loads only modules signed with our key. An unsigned module, one signed with any other key, or a signed module changed after signing is refused with `EKEYREJECTED`, so root alone can no longer load code into the kernel. GrapheneOS `5e5cdfed81` (forced signing) and `f299c06764` (sha256), both Daniel Micay; GrapheneOS's base also had `MODULE_SIG_PROTECT`, a GKI option that 5.10 lacks.

- Fork commit on `43170141025c`, branch `module-sig`: `7d93027cf3cc`. It adds `MODULE_SIG`, `MODULE_SIG_FORCE`, `MODULE_SIG_ALL` and `MODULE_SIG_SHA256` to `dragonheart-frozen_defconfig`.
- **The key** is a persistent RSA-4096 key and certificate in `/lin/keys/kernel-modules.pem`, kept with the release keys and never in a repo. `build/kernel.sh` sets `MODULE_SIG_KEY` to it and stops if it is missing, instead of letting the kernel generate a random one. The certificate is built into vmlinux. Keeping one key means test modules can still be signed for a shipped kernel after `/lin/kernel/out` is rebuilt. Anyone holding the key can load code into the kernel; anyone holding the release keys can already replace the whole system.
- **Every module must be stripped before it is signed.** The signature is appended after the ELF data, and `llvm-strip`/`llvm-objcopy` drop anything after it. `build/kernel.sh` now strips inside `modules_install` (`INSTALL_MOD_STRIP=1`, which strips and then signs) instead of stripping afterwards, and refuses to package an unsigned module.
- **Build 46 hung at the boot logo**, because the Android build strips every vendor_dlkm module again as it copies it into the image (`copy-and-strip-kernel-module`). All 173 shipped unsigned. The kernel refused each one, so Wi-Fi, display, audio, the modem and the rest never loaded. Android stalled behind the logo without a panic, so the bootloader never fell back to the other slot. Recovered with fastboot `set_active a`. The vendor_boot modules came through, because they ship as a ready-made cpio. Fix: device patch `0024` sets `BOARD_DO_NOT_STRIP_VENDOR_MODULES := true` (the modules are already stripped of debug info, so the size is unchanged). `build/build.sh` now fails a ROM build in which any vendor_dlkm module is unsigned. Checked against build 46's output: it reports 173 of 173 unsigned and fails.
- **Before turning it on**, all 321 modules loaded on the phone (build 45) were checked as root against our package: all come from our build (176 in the vendor_boot cpio, 173 in vendor_dlkm), and no `.ko` exists anywhere else on the phone. All 349 packaged signatures verify against the certificate with `openssl cms -verify`.
- **ABI:** `struct module` gains `sig_ok`, so the `module_layout` CRC changes. A test module built for build 45 or older won't load. From now on, test modules must be signed: `lineage-build/port/modsign.sh <ko>`.
- **Proof** (`lineage-build/port/sigcheck.sh <dir>`, root; module source `port/sigcheck/`; `port/sigcheck-mk.sh` builds four copies: unsigned, signed with our key, signed with a throwaway key, and signed then changed in one byte).
  - Build 45 (control): no `sig_enforce` parameter; the unsigned copy loads.
  - Build 47: `sig_enforce` is `Y`. The unsigned, wrong-key and tampered copies are refused ("Key was rejected by service"). The signed copy loads with `sig_ok=1`. All 321 vendor modules are loaded, none with the unsigned-module taint (E).
  - Output in `port/sigcheck-b45.txt`, `sigcheck-b47.txt`.
- **Cost:** none measurable. Build 47's first boot after the OTA reached `boot_completed` in 51 s (first boots usually take 70 to 90 s).
- **Boot test: build 47** (`1796481062`, release) in slot B. `kcheck.sh check` against build 33: the same 321 modules and services; functionfs, Wi-Fi, 3 cameras, modem, 12 input devices, fingerprint (0 HAL deaths), GPU and Bluetooth all fine; crash buffer empty.
- Fork `android12-5.10` at `7d93027cf3cc`; prebuilt fork commit `99d1bd9`.

### Hardening 17 (2026-12-06): lockdown LSM, confidentiality mode

The kernel is now locked down in confidentiality mode for its whole life after early boot, so root can neither change the running kernel nor read its memory. Locked out on 5.10: unsigned modules (already refused since hardening 16), `/dev/mem`, kexec, hibernation, hardware-type module parameters, writable debugfs files (they can't even be opened for reading), all of tracefs, kprobes, perf samples with interrupt registers, and the BPF helpers that read kernel memory or write user memory (`probe_read`, `probe_read_kernel`, `probe_read_str`, `probe_write_user`). `/proc/kcore` isn't built here. GrapheneOS `36555149d2` (Daniel Micay).

- Fork commit on `7d93027cf3cc`, branch `lockdown`: `ab32f5854da5`. It adds `SECURITY_LOCKDOWN_LSM` and `LOCK_DOWN_KERNEL_FORCE_CONFIDENTIALITY` to `dragonheart-frozen_defconfig`; `lockdown` was already first in `CONFIG_LSM`.
- **Not `SECURITY_LOCKDOWN_LSM_EARLY`, which GrapheneOS sets.** With it, build 48 (`1796492025`) never booted: it hung early with no panic and no pstore record, the hardware watchdog reset it (expdb: `RAM_CONSOLE wdt status 0x6`), and after a few tries the bootloader fell back to the other slot by itself. Cause: this bootloader passes the ramoops region on the kernel command line, and `ramoops.mem_address` is declared `module_param_hw` (`fs/pstore/ram.c`). `_EARLY` turns lockdown on at the start of `start_kernel()`, before the command line is parsed, so `param_check_unsafe()` (`kernel/params.c`) refuses that one parameter and leaves it 0, while `ramoops.mem_size` is accepted. `ramoops_register_dummy()` checks only the size and maps physical address 0, which is not RAM on MT6855 (RAM starts at `0x40000000`; the real region is `0x48090000`). It is the only hardware-type parameter on this command line. Pixels describe ramoops in the device tree, so GrapheneOS never meets this. Without `_EARLY`, lockdown starts at `security_init()`: after the command line is parsed and before the first initcall, driver, module load or userspace process. Only the bootloader can set the command line.
- How it was narrowed down, one build each, none published: build 49 had the LSM in but switched off (`FORCE_NONE`) and booted; raising it to confidentiality at runtime (`/sys/kernel/security/lockdown`) worked and the proofs below already passed. Build 50 forced confidentiality without `_EARLY` and booted. Then the code path above was read and the address on build 50 confirmed (`/sys/module/ramoops/parameters/mem_address` = `0x48090000`, the ramoops regions in `/proc/iomem`).
- **Checked before enabling, against the phone's own BPF objects** (all 40 pulled; helpers read from the bytecode): netbpfload loads only the networking objects, and none of them calls a removed helper. The platform objects that do (`memevents`, `timeInState`, `dmabufIter`, `lock_contention`) are not marked critical, so bpfloader carries on without them; `timeInState`, `dmabufIter` and `lock_contention` didn't load before either. lmkd runs without memevents (it logs and keeps its PSI monitoring). debugfs is not mounted on this Android. No built module needs tracefs, a trace instance, a tracer or a kprobe to initialise.
- **What stops working:** perfetto, `atrace` and systrace (tracefs is empty); `dumpsys gpu --gpumem` ("Failed to initialize GPU memory eBPF": the gpuMem program loads but can't attach without tracefs); lmkd's BPF memory events. Battery CPU-time stats still work. Our own proofs can no longer use kprobes or debugfs: `kstack-entropy.sh` (LKDTM's debugfs file) and `ldisccheck.sh`'s kprobe counter only work on builds before 51; new proofs use procfs test modules.
- **Proof** (`lineage-build/port/lockcheck.sh`, root; `port/lockcheck/lockcheck.c` is a static no-libc arm64 binary). It shows the lockdown state, the tracefs entry count, a read of a writable debugfs file, BPF tracepoint programs calling each removed helper against a control helper, and a kprobe opened through `perf_event_open()`. It raises `RLIMIT_MEMLOCK` first: BPF memory is charged per user, every root process shares uid 0's count, and the adb shell's 64 KiB limit made every `bpf()` call fail with EPERM before the verifier ran.
  - Build 47 (control): no lockdown file, 36 tracefs entries, the debugfs read works, all five programs load, the kprobe opens.
  - Build 51: `none integrity [confidentiality]`, 0 tracefs entries, the debugfs read gets EPERM, the four programs are refused (EINVAL, "unknown func bpf_probe_read_kernel#113" and so on) while the control loads, the kprobe gets EPERM. `sigcheck.sh` still refuses unsigned, wrong-key and tampered modules and loads the signed one.
  - Output in `port/lockcheck-b47.txt`, `lockcheck-b49diag-runtime.txt`, `lockcheck-b50diag.txt`, `lockcheck-b51.txt`, `sigcheck-b51.txt`, `lockdown-b51-services.txt`.
- **Cost:** none measurable; build 51's first boot after the OTA reached `boot_completed` in 41 s. Every vendor_dlkm module is byte-identical to build 47's.
- **Boot test: build 51** (`1796509145`, release) in slot A. `kcheck.sh check` against build 33: the same 321 modules and services; functionfs, Wi-Fi, 3 cameras, modem, 12 input devices, fingerprint (0 HAL deaths), GPU and Bluetooth all fine; crash buffer empty. BPF pins match build 47 except memevents. Build 50's first boot after its OTA had one `mediaswcodec` SIGSEGV while the codec list was being regenerated; it did not recur on a plain reboot or on build 51.
- Fork `android12-5.10` at `ab32f5854da5`; prebuilt fork commit `a697d72`.

## Each release cycle

This is part of step 3 in [07-maintenance.md](07-maintenance.md).

1. Merge Google `android12-5.10`, bringing the security fixes plus the 5.10 stable merges.
2. Pull in DragonHeart's new device commits.
3. Re-check GrapheneOS `kernel_common-6.1` (and 6.18) for new hardening commits since the last recorded head, kept in [`ported.json`](../ported.json) under `kernel`, and sort them into A to E.
4. Build, then test on the phone: boot, modem/IMS, Wi-Fi, Bluetooth, camera, GPU, fingerprint, charging, suspend and resume. Check `dmesg` for hardening trips in MediaTek drivers.

## After 5.10's end of life

- Google's `android12-5.10` continues on Google's schedule.
- The Civil Infrastructure Platform maintains a super-long-term `linux-cip` 5.10. Its end date and how well it merges with Android's kernel are **not verified**; check that before relying on it.
- Moving to a newer kernel series is not realistic: MediaTek's 5.10 vendor drivers would all have to be ported.

## Old kernel commit IDs

Before the re-attribution of 2026-12-14 (see the top), in branch order.

| Old | New |
|---|---|
| `d16d31542de6` | `7fe9842fc981` |
| `a82aa0d7fdcb` | `0eeac220ea3f` |
| `d73e7386df07` | `df892f299d1b` |
| `d8fef6911462` | `8c6ab63071e1` |
| `429ac7c5080f` | `1479f5d9d8b5` |
| `b96f2170dfd4` | `b91362aa6b88` |
| `29fe6db78ed0` | `baa2282f3f7e` |
| `c2f119886854` | `06379807b92e` |
| `3d41095abffc` | `e97b2a652929` |
| `6b7a5ff278af` | `b7550a7d2225` |
| `dfa4f899b3c3` | `b321b26acf3b` |
| `7f15202229f9` | `f80c3fb826c5` |
| `7ad3b58b16d1` | `60f877e1d5b1` |
| `1d9481ab6563` | `27f9e0eb5495` |
| `ace5d0f1fb10` | `f3b2c258f1aa` |
| `b1e04a8aaa9a` | `6b74e9383f6f` |
| `9ef2f93f5782` | `1e54ee2daafe` |
| `35d759ff0b30` | `b087a04a68be` |
| `78168f014332` | `8f2e58b25b8a` |
| `4107c389a61f` | `5877ec714bd8` |
| `0ebe7e9f66ad` | `495e99bc5223` |
| `6669a06c23fa` | `e64df6de8ddf` |
| `c2cc7e8d3864` | `1a714712f4f0` |
| `a79fca0dfcb1` | `8547dfed716a` |
| `cfecc34f655e` | `4c836b5d820d` |
| `67aad1352aa0` | `2c6e152bf8ab` |
| `ed9265f06a30` | `116133691175` |
| `aa6938ed09b8` | `14c7551701d4` |
| `7e621941bf89` | `03314d3320c1` |
| `10e101bf01bf` | `446a3cd870c2` |
| `e6eebc15cb68` | `88a97cac3839` |
| `fe0a69e2d271` | `febfa52e3a20` |
| `8b8033d422ae` | `3bf95132e6a5` |
| `750fd9d64661` | `fee4b4fe7d80` |
| `7bf60642dc51` | `424a400cf2b5` |
| `6ab1c000d54c` | `a6934d4e5265` |
| `7e76168d3645` | `b153215ad1f9` |
| `6e87e341552d` | `9ab5f2004fde` |
| `c92b777b2c05` | `3498e95508d7` |
| `7dcb980c046e` | `18bc3e4cbef5` |
| `02176a7187f7` | `cc279ab6a08c` |
| `fdb528497cff` | `576d3db475fb` |
| `43c6eeb780b5` | `08a1459359b9` |
| `d91354a283a0` | `70bf7fe377a7` |
| `d0866934ab12` | `4950a9c3bf8d` |
| `5284d5568985` | `9b015f76b66b` |
| `7680a71d8ec5` | `bddd141b70e2` |
| `376f0e432d42` | `43170141025c` |
| `8e3bc1c47449` | `7d93027cf3cc` |
| `a5449b8dc310` | `ab32f5854da5` |

Prebuilts repo (`device_motorola_cancunf-kernel`, branch `cancunf-lineage24`):

| Old | New |
|---|---|
| `17a221a` | `4896140` |
| `d2cc1cf` | `e5c8bfc` |
| `d870db4` | `ac69648` |
| `dced875` | `67a715a` |
| `9c02d03` | `8b3cc8a` |
| `bc3310b` | `f8fc4d1` |
| `dda2294` | `caccbb2` |
| `d382b13` | `7279461` |
| `6f50b1f` | `dab107d` |
| `f83b0b8` | `36ce7ea` |
| `5d0db22` | `2f0d0ea` |
| `850e247` | `e358330` |
| `806ff52` | `970f10f` |
| `0ed01fd` | `312d7b0` |
| `888f452` | `a0b2341` |
| `156cb45` | `bfe3b71` |
| `7c4caec` | `99d1bd9` |
| `9a6c464` | `a697d72` |
