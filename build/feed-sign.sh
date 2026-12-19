#!/bin/bash
# Sign an Updater feed payload into the envelope the Updater reads
# (ota/signed.json), with the key from build/feed-key.sh.
#
#   build/feed-sign.sh PAYLOAD OUT
#
# PAYLOAD is the JSON feed.py writes: {"format", "device", "issued",
# "expires", "updates"}. OUT gets {"payload": base64(PAYLOAD bytes),
# "signature": base64(DER ECDSA P-256 over SHA-256 of those bytes)}. The
# Updater verifies the signature over the exact bytes before parsing them,
# so nothing re-serialises the payload in between. The signature is checked
# here against the public key before OUT is written.
set -euo pipefail
VOL=${VOL:-lineage-build}
IMAGE=${IMAGE:-lineage-build:24}
payload=$1 out=$2
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# the private key never leaves the build volume: openssl runs there
docker run --rm -i -v "$VOL":/lin "$IMAGE" \
    openssl dgst -sha256 -sign /lin/keys/feed.pem < "$payload" > "$work/sig"
docker run --rm -v "$VOL":/lin "$IMAGE" openssl pkey -in /lin/keys/feed.pem -pubout > "$work/pub.pem"
openssl dgst -sha256 -verify "$work/pub.pem" -signature "$work/sig" "$payload" >/dev/null \
    || { echo "feed-sign: signature does not verify" >&2; exit 1; }

python3 -I - "$payload" "$work/sig" "$out" <<'PY'
import base64, json, sys
payload, sig, out = sys.argv[1:4]
body = {
    "payload": base64.b64encode(open(payload, "rb").read()).decode(),
    "signature": base64.b64encode(open(sig, "rb").read()).decode(),
}
with open(out, "w") as fh:
    json.dump(body, fh)
    fh.write("\n")
PY
echo "signed $(basename "$payload") -> $(basename "$out")" >&2
