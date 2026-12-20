#!/bin/bash
# Create the signing key for our uBlock Origin package on the build disk, once,
# and print its extension ID and public key (base64 DER SubjectPublicKeyInfo).
#
#   build/ubo-key.sh
#
# RSA-3072, PKCS#8. The extension ID is derived from this key: Titanium's
# policy (ROM file app_restrictions/io.github.jqssun.helium.xml) and
# build/ubo-publish.sh pin that ID. Losing the key means a new ID, a new policy
# in a ROM update, and installed copies that never update again. The key lives
# in /lin/keys next to the release keys (mode 700, never in this repo).
set -euo pipefail
VOL=${VOL:-lineage-build}
IMAGE=${IMAGE:-lineage-build:24}
here=$(dirname "$0")
"$here/ensure-volume.sh" >/dev/null
tar -C "$here/ubo" -cf - crx3.py | docker run --rm -i -v "$VOL":/lin "$IMAGE" bash -c '
    set -euo pipefail
    w=$(mktemp -d); trap "rm -rf $w" EXIT
    tar -C "$w" -xf -
    K=/lin/keys/ubo.pem
    if [ ! -f "$K" ]; then
        umask 077
        openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$K"
        echo "created $K" >&2
    fi
    openssl pkey -in "$K" -pubout -outform DER > "$w/pub.der"
    echo "extension id: $(python3 "$w/crx3.py" id "$w/pub.der")"
    echo "public key:   $(base64 -w0 "$w/pub.der")"'
