#!/bin/bash
# Repack an upstream uBlock Origin release with our list, sign it with our key
# and publish it for Titanium (docs/10-appsetup.md "App policies").
#
#   build/ubo-publish.sh [UPSTREAM_TAG] [REV]   # default: latest uBO release, REV 0
#   DRY_RUN=1 build/ubo-publish.sh ...           # build + verify, publish nothing
#
# Steps: download uBlock0_<tag>.chromium.zip from gorhill/uBlock and check it
# against the SHA-256 GitHub records for the asset; build/ubo/package.py adds
# our key, update_url and list; build/ubo/crx3.py signs it with
# /lin/keys/ubo.pem inside the build image (the key never leaves the volume)
# and verifies the result against UBO_ID. Then a release "ubo-v<version>"
# (--latest=false, like Ovis) carries the CRX, and the branch "ubo" gets the
# update manifest Titanium polls (updates.xml, Chromium's gupdate format).
# REV starts at 0 for each upstream release; raise it to ship a change of ours
# on the same upstream version (Titanium updates only to a higher version).
set -euo pipefail

REPO=${REPO:-coffeegrind123/cancunf-lineage24-hardened}
UPSTREAM=gorhill/uBlock
VOL=${VOL:-lineage-build}
IMAGE=${IMAGE:-lineage-build:24}
STAGE=${STAGE:-${TMPDIR:-/tmp}/ubo-publish}
BRANCH=ubo
# Extension ID of /lin/keys/ubo.pem (build/ubo-key.sh); Titanium's policy pins it.
UBO_ID=bejklehnofkgibkkmmjalbfblpmcolpo
here=$(cd "$(dirname "$0")" && pwd)

tag=${1:-}
rev=${2:-0}
[[ $rev =~ ^[0-9]+$ ]] || { echo "REV must be a number: $rev" >&2; exit 1; }
if [ -z "$tag" ]; then
    tag=$(gh release view -R "$UPSTREAM" --json tagName --jq .tagName)
fi
[[ $tag =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "not a stable uBO release tag: $tag" >&2; exit 1; }
"$here/ensure-volume.sh" >/dev/null

version=$tag.$rev
rtag=ubo-v$version
crx=ubo-$version.crx
if gh release view "$rtag" -R "$REPO" >/dev/null 2>&1; then
    echo "release $rtag exists; raise REV to publish a new build of $tag" >&2
    exit 1
fi

rm -rf "$STAGE"
mkdir -p "$STAGE/in" "$STAGE/out"
zip=uBlock0_$tag.chromium.zip
gh release download "$tag" -R "$UPSTREAM" -p "$zip" -D "$STAGE/in"
want=$(gh api "repos/$UPSTREAM/releases/tags/$tag" --jq ".assets[] | select(.name==\"$zip\") | .digest")
got=sha256:$(sha256sum "$STAGE/in/$zip" | cut -d' ' -f1)
[ "$want" = "$got" ] || { echo "$zip is $got, GitHub records '$want'" >&2; exit 1; }
cp "$here/ubo/package.py" "$here/ubo/crx3.py" "$STAGE/in/"

tar -C "$STAGE/in" -cf - . | docker run --rm -i -v "$VOL":/lin -e ZIP="$zip" -e REV="$rev" \
    -e CRX="$crx" -e UBO_ID="$UBO_ID" "$IMAGE" bash -c '
    set -euo pipefail
    w=$(mktemp -d); trap "rm -rf $w" EXIT
    tar -C "$w" -xf -
    openssl pkey -in /lin/keys/ubo.pem -pubout -outform DER > "$w/pub.der"
    python3 "$w/package.py" "$w/$ZIP" "$w/unsigned.zip" "$w/pub.der" "$REV" > "$w/package.json"
    id=$(python3 "$w/crx3.py" pack /lin/keys/ubo.pem "$w/unsigned.zip" "$w/$CRX")
    [ "$id" = "$UBO_ID" ] || { echo "signed as $id, expected $UBO_ID" >&2; exit 1; }
    python3 "$w/crx3.py" verify "$w/$CRX" "$UBO_ID" >/dev/null
    tar -C "$w" -cf - "$CRX" package.json
' | tar -C "$STAGE/out" -xf -

# Check again outside the container, from the bytes that get uploaded.
python3 "$here/ubo/crx3.py" verify "$STAGE/out/$crx" "$UBO_ID" >/dev/null
python3 -c '
import io, json, re, sys, zipfile
sys.path.insert(0, sys.argv[4])
import crx3
eid, payload = crx3.verify(sys.argv[1], sys.argv[3])
z = zipfile.ZipFile(io.BytesIO(payload))
m = json.loads(z.read("manifest.json"))
a = json.loads(z.read("assets/assets.json"))
assert m["version"] == sys.argv[2], m["version"]
# uBO treats N.N.N followed by anything as a dev build (js/vapi-common.js)
assert not re.match(r"^\d+\.\d+\.\d+\D", m.get("version_name") or m["version"]), m.get("version_name")
assert m["update_url"].endswith("/ubo/updates.xml"), m["update_url"]
e = a["cancunf-blocklist"]
# selected on first launch through listMatchesEnvironment, never a "default" (package.py)
assert e.get("off") is True and re.search(r"\b" + re.escape(e["ua"]) + r"\b", "Mozilla/5.0 (Linux; Android 10; K)", re.I), e
assert e.get("submitter"), e
print("checked", eid, m["version"], m["update_url"])
' "$STAGE/out/$crx" "$version" "$UBO_ID" "$here/ubo"

sha=$(sha256sum "$STAGE/out/$crx" | cut -d' ' -f1)
url=https://github.com/$REPO/releases/download/$rtag/$crx
cat > "$STAGE/out/updates.xml" <<XML
<?xml version='1.0' encoding='UTF-8'?>
<gupdate xmlns='http://www.google.com/update2/response' protocol='2.0'>
  <app appid='$UBO_ID'>
    <updatecheck codebase='$url' version='$version' hash_sha256='$sha' />
  </app>
</gupdate>
XML
cat "$STAGE/out/updates.xml"

if [ -n "${DRY_RUN:-}" ]; then
    echo "DRY_RUN: built $STAGE/out/$crx (sha256 $sha); nothing published"
    exit 0
fi

notes="uBlock Origin $tag ([upstream release](https://github.com/$UPSTREAM/releases/tag/$tag), GPLv3), repackaged for Titanium Browser on this ROM: our merged blocklist added to its lists (on by default), our update URL, signed by us. Extension ID \`$UBO_ID\`.

The source is upstream's \`$zip\` (SHA-256 \`${got#sha256:}\`) plus build/ubo/package.py's changes to manifest.json and assets/assets.json.

SHA-256 of \`$crx\`: \`$sha\`"
gh release create "$rtag" -R "$REPO" --latest=false --target main \
    --title "uBlock Origin $version (for Titanium)" --notes "$notes" "$STAGE/out/$crx"
remote=$(gh api "repos/$REPO/releases/tags/$rtag" --jq ".assets[] | select(.name==\"$crx\") | .digest")
[ "$remote" = "sha256:$sha" ] || { echo "uploaded $crx reads back as '$remote', expected sha256:$sha" >&2; exit 1; }

# The update manifest on its own branch: one commit per release on top of the last.
g=$STAGE/git
git init -q "$g"
git -C "$g" remote add origin "https://github.com/$REPO.git"
if git -C "$g" fetch -q --depth 1 origin "$BRANCH" 2>/dev/null; then
    git -C "$g" checkout -q -B "$BRANCH" FETCH_HEAD
else
    git -C "$g" checkout -q --orphan "$BRANCH"
fi
cp "$STAGE/out/updates.xml" "$g/updates.xml"
git -C "$g" add updates.xml
git -C "$g" -c user.name="$(git -C "$here" config user.name)" -c user.email="$(git -C "$here" config user.email)" \
    commit -q -m "ubo: $version"
gh auth setup-git >/dev/null 2>&1 || true
git -C "$g" push -q origin "$BRANCH"
got_xml=$(curl -fsSL "https://raw.githubusercontent.com/$REPO/$BRANCH/updates.xml?$(date +%s)")
grep -q "version='$version'" <<<"$got_xml" || echo "warning: raw updates.xml does not show $version yet (CDN cache, up to 5 min)" >&2
echo "published $rtag: $crx sha256 $sha"
