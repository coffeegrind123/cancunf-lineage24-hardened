#!/usr/bin/env python3
"""Turn uBlock Origin's Chromium release zip into the unsigned zip we sign.

    package.py UPSTREAM_ZIP OUT_ZIP PUBKEY_DER REV

Changes to upstream, nothing else:
  manifest.json      "key" (our public key, so the extension ID is ours and
                     fixed), "update_url" (our update manifest), and version
                     "<upstream>.<REV>" so a rebuild of the same upstream
                     release can still update installed copies. version_name
                     stays upstream's N.N.N: uBO reads version_name first and
                     treats "N.N.N" followed by anything (a 4th number, a
                     suffix) as a dev build, which loads assets.dev.json, a
                     file release zips don't have: no stock lists at all.
  assets/assets.json one more filter list, LIST_KEY, pointing at our merged
                     blocklist (lists/ in this repo). A fresh install selects
                     it, and the user can turn it off like any other list.
                     Two details make that hold (uBO 1.77, measured on the
                     phone):
                     - "off": true with "ua": "Mozilla". First launch selects
                       an off list whose "ua" matches the browser
                       (storage.js listMatchesEnvironment), as upstream does
                       for adguard-mobile. A list without "off" would count
                       as a default, and the "assets.json-updated" handler
                       deselects defaults missing from upstream's assets.json,
                       which uBO fetches minutes after install.
                     - "submitter": uBO's registry update drops only entries
                       without one (assets.js updateAssetSourceRegistry), so
                       the entry survives upstream's assets.json replacing
                       ours.

The output is deterministic (sorted names, fixed timestamps), so the same
inputs give the same zip and the same signed CRX hash for a given key.
"""
import base64
import io
import json
import re
import sys
import zipfile

REPO = "coffeegrind123/cancunf-lineage24-hardened"
UPDATE_URL = f"https://raw.githubusercontent.com/{REPO}/ubo/updates.xml"
LIST_URL = f"https://raw.githubusercontent.com/{REPO}/lists/cancunf-blocklist.txt"
LIST_KEY = "cancunf-blocklist"
LIST_ENTRY = {
    "content": "filters",
    "group": "multipurpose",
    "title": "cancunf merged blocklist (ads, trackers, malware, phishing)",
    "tags": "ads privacy malware",
    "off": True,
    "ua": "Mozilla",
    "updateAfter": 1,
    "contentURL": [LIST_URL],
    "supportURL": f"https://github.com/{REPO}/tree/main/lists",
    "submitter": "cancunf",
}
TOP = "uBlock0.chromium/"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
# uBO's own dev-build test on version_name || version (js/vapi-common.js)
UBO_DEVBUILD = re.compile(r"^\d+\.\d+\.\d+\D")


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    src, out, pub_path, rev = sys.argv[1:]
    if not rev.isdigit():
        sys.exit(f"REV must be a number, not {rev!r}")
    with open(pub_path, "rb") as fh:
        pub = fh.read()

    files = {}
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            if not info.filename.startswith(TOP):
                sys.exit(f"unexpected path outside {TOP}: {info.filename}")
            files[info.filename[len(TOP):]] = z.read(info)

    manifest = json.loads(files["manifest.json"])
    upstream = manifest["version"]
    if not VERSION.match(upstream):
        sys.exit(f"upstream version {upstream!r} is not N.N.N (a release candidate?)")
    if "key" in manifest or "update_url" in manifest:
        sys.exit("upstream manifest already has key or update_url; check what changed")
    manifest["version"] = f"{upstream}.{rev}"
    manifest["version_name"] = upstream
    shown = manifest["version_name"] or manifest["version"]
    if UBO_DEVBUILD.match(shown):
        sys.exit(f"uBO would take version {shown!r} for a dev build (vapi-common.js)")
    manifest["key"] = base64.b64encode(pub).decode()
    manifest["update_url"] = UPDATE_URL
    files["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()

    assets = json.loads(files["assets/assets.json"])
    if LIST_KEY in assets:
        sys.exit(f"upstream assets.json already has {LIST_KEY}")
    assets[LIST_KEY] = LIST_ENTRY
    files["assets/assets.json"] = (json.dumps(assets, indent=4, ensure_ascii=False) + "\n").encode()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, files[name])
    with open(out, "wb") as fh:
        fh.write(buf.getvalue())
    print(json.dumps({"upstream": upstream, "version": manifest["version"], "files": len(files)}))


if __name__ == "__main__":
    main()
