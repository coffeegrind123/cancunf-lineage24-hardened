# AppSetup: first-run installer and updater

AppSetup installs and updates the apps that ship outside the system image. Keeping them out of the image keeps the OTA under GitHub's 2 GiB release-file limit (Titanium Browser alone is 335 MB), and lets each app update on its own schedule.

Source: `apps/AppSetup` in the device tree (device patch 0020). It's a privileged system app (`/system_ext/priv-app`) with `INSTALL_PACKAGES`, signed with our release key.

## Apps and sources

| App | Package | Source | Pinned signing certificate (SHA-256) |
|---|---|---|---|
| Google Play services | `com.google.android.gms` | GrapheneOS app repository | `7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053` or its rotation `5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402` |
| Google Play Store | `com.android.vending` | GrapheneOS app repository | `7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053` |
| Aurora Store | `com.aurora.store` | Aurora's release feed (the one Aurora self-updates from) | `4c626157ad02bda3401a7263555f68a79663fc3e13a4d4369a12570941aa280f` |
| F-Droid | `org.fdroid.fdroid` | f-droid.org repository | `43238d512c1e5eb2d6569f4a3afbf5523418b82e0a3ed1552770abb9a9c9ccab` |
| Termux | `com.termux` | f-droid.org repository | `228fb2cfe90831c1499ec3ccaf61e96e8e1ce70766b9474672ce427334d41c42` |
| Termux:API | `com.termux.api` | f-droid.org repository | same key as Termux (they share the `com.termux` UID) |
| Titanium Browser | `io.github.jqssun.helium` | GitHub releases, arm64 asset | `095540494d53f48ca051bc86c392c46edb29725da5592bd8af3c3d027b3166bb` |
| Ovis | `sh.ovis.app` | This repository's newest `ovis-v*` release, `-universal.apk` asset (built from source, see below) | `a5016d9cd00b0182fbd54742b7c4081116a520747740aa93b1640f9534106f0f` (our own key) |

How the pins were checked (2026-11-16):
- **Aurora:** matches the fingerprint in Aurora's README.
- **F-Droid:** F-Droid's long-published client fingerprint.
- **Titanium:** publishes none. The November 2026 and June 2026 releases carry the same key.
- **Termux:** F-Droid signs both Termux apps with one key, as their shared UID requires. Termux's GitHub builds are deliberately not used: they're signed with `testkey_untrusted.jks`, whose private key and password are in termux-app. A pin on it would protect nothing, and any app signed with it could join Termux's shared UID.
- **Google:** the certificates GrapheneOS's signed index lists for these packages.
- **Ovis (2026-11-21):** our own key, `ovis` in `/lin/keys`, made for this app alone so it holds no signature permission of the ROM's keys.

GmsCore and the Play Store are Google's unmodified APKs; GrapheneOS's index is just a signed list of them. On Android 15 and later GrapheneOS doesn't install GSF, so neither does AppSetup.

## Ovis, built from source

[Ovis](https://github.com/devswha/ovis) (MIT) ships its Android app only on Play, so we build it ourselves:

1. `gh workflow run ovis.yml -f ref=<devswha/ovis commit>` builds `app/android` at that full commit SHA in GitHub CI ([`.github/workflows/ovis.yml`](../.github/workflows/ovis.yml)): Bun installs from the lockfiles, `build:web`, `cap sync android`, then an unsigned `assembleRelease`. Gradle's wrapper jar is validated first. No secrets are involved. The artifact holds the APK and `ovis-build.json` (source commit, version, hash).
2. `build/ovis-publish.sh <run id>` checks the hash, aligns and signs the APK with v2 and v3 signatures on the build host, checks the signer against the pin, and publishes release `ovis-v<versionName>` with `--latest=false`, so the ROM release stays the repository's latest. `publish.sh` deletes only `cancunf-` releases. `DRY_RUN=1` signs without publishing.
3. AppSetup reads the newest published, non-prerelease `ovis-v*` release (GitHubReleaseSource's tag-prefix mode, device patch 0023) and installs its `-universal.apk` asset after the usual hash, size and signer checks.

Notes:
- Version names are compared before downloading, so a new build must carry a new upstream `versionName`. The script refuses to publish over an existing tag.
- Push notifications are unavailable: the build carries no `google-services.json`. Ovis's relay (`push.ovis.sh`) sends through Ovis's own Firebase project, whose app configuration isn't in the repository.
- Our build is a different signer from Play's, so it can't update a Play-installed Ovis, and the reverse. Uninstall one before installing the other.

## Trust rules

- **Signing certificate.** A downloaded APK is installed only if every current signer's certificate is pinned for that package. This holds whichever server or mirror served it.
- **GrapheneOS index.** Its signature trailer must verify against GrapheneOS's pinned Ed25519 repository key (the key GrapheneOS's own App Store client pins). It's refused if older than an index already seen, so a replayed old index can't steer installs to old versions.
- **Hashes and sizes.** A part's SHA-256 is checked when the source publishes one (GrapheneOS index, GitHub). Its size must match when known. Every download is size-capped.
- **Network.** HTTPS only, on every redirect hop. Requests send a generic `User-Agent`.
- **Versions.** No downgrades: an archive no newer than what's installed is discarded.
- **Order.** GmsCore is installed before the Play Store, Termux before Termux:API.

## Behaviour

- Opening AppSetup shows a checklist of the apps. **Install selected** installs or updates the checked ones without prompts.
- A daily `JobScheduler` job, on unmetered networks with battery not low, updates the managed apps that are installed. It never reinstalls an app the user removed.
- Aurora and F-Droid also update themselves, and the Play Store updates GmsCore and itself. AppSetup is the only updater for Titanium Browser.
- Sandboxed Google Play variants follow GmsCompat's version requirement (`staticDeps`), so a newer GmsCore that needs a newer GmsCompat waits for the ROM update that brings it.

## App policies

From build 69 the ROM can ship restrictions ("managed configurations") for apps no device admin manages. A file `/system_ext/etc/app_policies/<package>.xml`, in the format of the framework's per-user `res_<package>.xml` files, is what that app receives from `UserManager.getApplicationRestrictions()` when no admin set any (frameworks/base 0126, `RomAppPolicies`). Only the read-only `system_ext` partition can add one, so the set of apps is fixed by the build.

AppSetup's **App policies** section lists those files with a switch each (device patch 0027). Turning one off adds the package to `Settings.Secure app_policies_disabled` (AppSetup holds `WRITE_SECURE_SETTINGS` for that); the framework then returns nothing for it and sends the app `ACTION_APPLICATION_RESTRICTIONS_CHANGED`, as `setApplicationRestrictions` does.

Why a framework change: on Android 17 the flag `app_restrictions_coexistence` is on (read-only), so `UserManagerService` returns only the restrictions device admins set; a `res_` file written as root is ignored. A device admin of our own would make the phone "managed" in every app's eyes.

### uBlock Origin in Titanium Browser

The one policy shipped (`apps/AppSetup/policies/io.github.jqssun.helium.xml`): Chromium's `ExtensionSettings`, force-installing our uBlock Origin package with its icon pinned to the toolbar. While it is on, Titanium shows itself as managed and uBO can't be removed there; the switch in AppSetup removes it.

- **The package** ([`build/ubo-publish.sh`](../build/ubo-publish.sh), [`build/ubo/`](../build/ubo/)): upstream's `uBlock0_<version>.chromium.zip` from gorhill/uBlock, checked against GitHub's SHA-256 for the asset, with three changes: our public key (extension ID `bejklehnofkgibkkmmjalbfblpmcolpo`), our `update_url`, and our merged list added to its filter lists. Signed as CRX3 with `/lin/keys/ubo.pem` ([07](07-maintenance.md#release-keys)) and published as a `ubo-v<version>` release; the update manifest Titanium polls is `updates.xml` on the `ubo` branch. Version `N.N.N.REV`: REV starts at 0 for each upstream release and is raised to ship a change of ours.
- **The list** ([`lists/`](../lists/)): the owner's AdGuard set merged into one `||domain^` list, published daily by the Blocklist workflow on the `lists` branch, about 900,000 domains. AdGuard's semantics are kept (`@@` exceptions, a parent covers its subdomains, DNS-only modifiers skipped). Changes from the AdGuard set, noted in `sources.txt`: URLhaus's hostfile is gone (410 since 2026-10-21; AdGuard's `filter_11` is URLhaus), Phishing.Database moved and has no links file any more (its domain list is used, minus Tranco top-100k sites: it listed bit.ly, gravatar.com, nflxvideo.net and a bank), MetaMask's list moved into `config.json`. digitalside.it refused connections from here and from GitHub on 2026-12-20. The workflow refuses to publish a list that shrank under 70% of the last one.
- **In uBO** the list is on by default for a new install and can be turned off like any other. Two uBO details make that hold, both found on the phone: a version name with anything after `N.N.N` makes uBO a dev build that loads no stock lists, and a list counted as a default is deselected when uBO fetches upstream's `assets.json` minutes after install. The package avoids both ([`build/ubo/package.py`](../build/ubo/package.py)).
- **Why our list is inside the package:** Chromium on Android reads app restrictions into Chrome policies only, never into an extension's managed storage, so uBO's own admin settings can't be set this way.
- **Cost, measured:** about 23 MB more memory in uBO's background page (filters 78.9 MB with the list, 55.7 MB without); the list downloads as about 7 MB (gzip) once a day.
- **Proof on build 69** (2026-12-20): Titanium's `chrome://policy` lists `ExtensionSettings` from source Platform with no test policies set, and uBO `1.77.4.2` is installed as `EXTERNAL_POLICY_DOWNLOAD` from our release. Turning the switch off wrote `app_policies_disabled`, `RomAppPolicies` logged the change, and the running Titanium dropped the policy and removed uBO at once. Turning it back on restored the policy, but Titanium reinstalled uBO only once it was in the foreground (nothing for 2 minutes in the background, then 10 s after opening it).
- **Proof before the framework part** (build 68, `chrome://policy/test` in Titanium, which an unbranded Chromium allows): force-install from our release, the list selected and still selected after uBO's `assets.json` update, 1,218,773 network filters, a phishing page blocked with "found in: cancunf merged blocklist", and a clean removal when the policy goes.

## Version code

AppSetup's manifest sets its own `versionCode` (device patch 0028, from the build after 69). Without one, Soong stamps the platform SDK level (37) into every build, so an OTA that changes the app leaves its versionCode and `lastUpdateTime` as they were. Launcher3 keys its icon cache on those two values: after build 69 added the launcher icon, the launcher kept showing the blank icon it had cached, while App info showed the right one. Raise the versionCode in every build that changes AppSetup. A phone already showing the blank icon recovers on any `PACKAGE_CHANGED` for the app (as root: `pm disable` and `pm enable` its `.BootReceiver`).

## Changing a pin

A project rotating its key makes AppSetup refuse its updates. That's the intended failure. Check the new certificate against the project's own announcement, update `Catalog.java` and this table, and ship it in a ROM update.
