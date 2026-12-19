#!/bin/bash
# Re-sign the published Updater feed with a new issue and expiry date,
# without a release.
#
#   build/feed-refresh.sh
#   DRY_RUN=1 build/feed-refresh.sh    # sign, print, push nothing
#
# A signed feed expires FEED_VALID_DAYS (45) after it is signed, and the
# Updater then refuses it: that is what stops a replayed old feed from
# holding phones on an old build unnoticed. When no release is due, run this
# every few weeks. It keeps the update list on the "ota" branch as it is and
# replaces only signed.json.
set -euo pipefail
REPO=${REPO:-coffeegrind123/cancunf-lineage24-hardened}
FEED_BRANCH=${FEED_BRANCH:-ota}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git clone -q --depth 1 -b "$FEED_BRANCH" "https://github.com/$REPO.git" "$work/repo"
python3 -I - "$here" "$work/repo/feed.json" "$work/signed.payload" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
from feed import signed_payload
updates = json.load(open(sys.argv[2]))
open(sys.argv[3], "wb").write(signed_payload(updates))
PY
"$here/feed-sign.sh" "$work/signed.payload" "$work/repo/signed.json"
python3 -I -c 'import base64,json,sys; p=json.loads(base64.b64decode(json.load(open(sys.argv[1]))["payload"])); print("issued", p["issued"], "expires", p["expires"], "updates", len(p["updates"]))' "$work/repo/signed.json"
if [ -n "${DRY_RUN:-}" ]; then
    echo "DRY_RUN: nothing pushed"
    exit 0
fi

# the branch stays a single commit, as publish.sh writes it
git -C "$work/repo" config core.hooksPath "$(git -C "$here" config core.hooksPath || true)"
git -C "$work/repo" add signed.json
git -C "$work/repo" -c user.name="$(git -C "$here" config user.name)" -c user.email="$(git -C "$here" config user.email)" \
    commit -q --amend -m "$(git -C "$work/repo" log -1 --format=%s) (feed re-signed $(date -u +%F))"
git -C "$work/repo" push -q -f "https://github.com/$REPO.git" "HEAD:$FEED_BRANCH"

u=https://raw.githubusercontent.com/$REPO/$FEED_BRANCH/signed.json
for i in $(seq 1 30); do
    if curl -fsS -H 'Cache-Control: no-cache' "$u?nocache=$RANDOM" | cmp -s - "$work/repo/signed.json"; then
        echo "feed verified: $u"; exit 0
    fi
    sleep 10
done
echo "feed $u does not show the new signature yet" >&2; exit 1
