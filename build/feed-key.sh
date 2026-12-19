#!/bin/bash
# Create the Updater feed signing key on the build disk, once, and print its
# public key (base64 DER SubjectPublicKeyInfo) for the Updater's
# updater_feed_public_key resource.
#
#   build/feed-key.sh
#
# ECDSA P-256: the Updater verifies with SHA256withECDSA, which every Android
# version has. The key lives in /lin/keys next to the release keys (mode 700,
# never in this repo); losing it means a new key in a new build, and builds
# with the old key then reject every feed.
set -euo pipefail
VOL=${VOL:-lineage-build}
IMAGE=${IMAGE:-lineage-build:24}
"$(dirname "$0")/ensure-volume.sh" >/dev/null
docker run --rm -v "$VOL":/lin "$IMAGE" bash -c '
    set -euo pipefail
    K=/lin/keys/feed.pem
    if [ ! -f "$K" ]; then
        umask 077
        openssl ecparam -name prime256v1 -genkey -noout -out "$K.new"
        openssl pkcs8 -topk8 -nocrypt -in "$K.new" -out "$K"
        rm -f "$K.new"
        echo "created $K" >&2
    fi
    openssl pkey -in "$K" -pubout -outform DER | base64 -w0
    echo'
