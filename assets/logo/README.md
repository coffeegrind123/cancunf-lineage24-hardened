# Logo

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo-dark.svg">
    <img src="logo-light.svg" alt="logo" width="300">
  </picture>
</p>

The mark joins the two projects this build comes from. LineageOS's motif (a centre ring with a dot, and two side rings joined by an arch) gets two more bonds on each side ring. Each side ring then reads as a carbon atom with three bonds, as in GrapheneOS's graphene lattice. On light backgrounds the LineageOS part is teal `#167c80` (LineageOS's accent) and the bonds are ink `#1a1a1a`. On dark backgrounds the LineageOS part is a lighter teal `#3fb6ba` and the bonds are light grey `#e6e6e6`; the boot animation and recovery, which are always black, use the light grey alone, as LineageOS's do.

Both source marks are their projects' trademarks; this mark only refers to them.

## Files

| File | What it is |
|---|---|
| `gen_logo.py` | the geometry, in one place; writes the SVGs below |
| `logo-light.svg`, `logo-dark.svg` | the wide mark for light and dark backgrounds |
| `logo-mono.svg` | one colour (ink) |
| `logo.svg` | one file that follows the viewer's colour scheme |
| `icon-light.svg`, `icon-dark.svg` | the mark centred in a square |
| `render_os.py` | renders every OS asset below from the same geometry |
| `Logo Candidates.html`, `logo-{a,b,c}*.svg`, `ref-*.svg` | the three first drafts (C was picked) and the two reference logos |

## Where it replaces the LineageOS logo in the OS

Every place in the source tree that showed the LineageOS logo was found by searching for the logo's path data and its resource names; each place gets a light and a dark version wherever the screen follows the system theme.

| Place | Project | Files | Light / dark |
|---|---|---|---|
| Boot animation | `vendor/lineage` | `bootanimation/bootanimation.tar`: 60 intro frames, a 90-frame loop, a 120-frame outro, 1620x540, rescaled to the screen at build time | dark only: the boot screen is black before any theme applies, as LineageOS's is (`bootanimation-dark.zip` stays a link to the same file) |
| Recovery header | `bootable/recovery` | `res-{m,h,xh,xxh,xxxh}dpi/images/logo_image.png`, `logo_image_switch.png`: the old logo erased and ours drawn at the same place, 15% wider for its wider shape | dark only: recovery's UI is always black |
| Recovery install animation | `bootable/recovery` | `res-*/images/loop00000-00029.png` | dark only |
| Setup wizard welcome animation | `packages/apps/SetupWizard` | `raw/lottie_welcome.json`, `raw-night/lottie_welcome.json` (same 512x260 canvas and breathing motion as LineageOS's) | both |
| Setup wizard finish screen, LineageOS features page icon | `packages/apps/SetupWizard` | `drawable/logo.xml`, `drawable-night/logo.xml` | both |
| About phone easter egg, octopus egg | `packages/apps/LineageParts` | `drawable/logo_lineage.xml`, `drawable-night/logo_lineage.xml` (2:1, as both callers set 2:1 bounds; PlatLogo whitens it) | both |
| Updater device card | `packages/apps/Updater` | `app/src/main/res/drawable/lineage_mark_tight.xml`: the mark cropped to its ink, one colour (the card tints it white); missed by the first search because its name and path data differ, added for build 69 | one colour |
| AppSetup launcher icon (ours, not a LineageOS logo) | `device/motorola/cancunf` | `apps/AppSetup/res/mipmap-anydpi/ic_launcher.xml` (adaptive: the mark above an install arrow on teal), `drawable/ic_launcher_{foreground,monochrome}.xml`, `values/ic_launcher_background.xml`; device patch 0026 | one look; the monochrome layer serves themed icons |
| Unused platform logo | `packages/apps/LineageParts` | `drawable-nodpi/platlogo_lineage.xml` (nothing references it; replaced so no old logo is left in the build) | n/a |

## Bootloader splash: can't be replaced

The first screen ("hello moto") is frame 0 of the `logo` partition, drawn by the bootloader (LK). Its format is understood: `build/logo-img.py` repacks both stock images byte for byte and can swap frame 0. But the partition is signed by Motorola-PKI (a cert1/cert2 trailer), and LK checks that signature even with the bootloader unlocked.

Tested on 2026-12-20 (build 68, slot `_a`, with build 67 in `_b`): our frame 0 written into `logo_a` gave a black screen. LK's log (`expdb`):

```
[SEC] logo cert chain vfy pass
[SEC] image logo header auth fail. (0x101010)
panic (caller ...): ASSERT FAILED at (platform/mediatek/common/loader/load_image.c:160): 0
HALT: action = reboot(0), reason = SW Panic(9)
```

LK panics and reboots before the A/B logic runs, so the retry count never drops and the phone never falls back to the other slot. It loops on a black screen until the owner enters fastboot (power + volume down). `fastboot flash logo_a <backup>` restored it; the stock splash showed again and both `logo_a` and `logo_b` hashed equal to their backups. Without Motorola's key the splash stays stock. **Never ship a modified `logo` partition.**

To regenerate: `python3 gen_logo.py`, then `python3 render_os.py OUT SRC`, where `SRC/recovery/res-<dpi>/images/` holds recovery's original `logo_image*.png` (the old logo is located and erased in them). The text assets (vector drawables, Lottie) are patches like every other change (`patches/packages_apps_LineageParts`, `patches/packages_apps_SetupWizard`). The binary ones (the boot animation and recovery's PNGs) are plain files under `patches/vendor_lineage/files/` and `patches/bootable_recovery/files/`, which `build/apply-patches.sh` copies over the tree and commits after the patches: a binary diff in a patch is base85 text, and the repository's text checks read it.
