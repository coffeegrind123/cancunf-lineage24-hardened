#!/bin/bash
# Compile what changed since the last good build before starting the full one,
# so a compile error shows in minutes instead of hours in. The full build
# reuses everything built here.
#
#   build/preflight.sh                              # against the recorded build
#   build/preflight.sh --since "2026-01-31 08:00 +0000"   # or against that time
#   build/preflight.sh record                       # after a good full build
#
# MEM, JOBS and the other settings of build.sh apply. Exits non-zero when a
# step fails; every error is in the log, because it builds with -k.
set -euo pipefail

VOL=${VOL:-lineage-build}
IMAGE=${IMAGE:-lineage-build:24}
NAME=${NAME:-lineage-build}
here=$(dirname "$0")

planner() {
    docker run --rm -i -u 1000 --memory=512m -v "$VOL":/lin "$IMAGE" python3 -I - "$@" < "$here/preflight.py"
}

if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
    echo "container $NAME exists: a build is running" >&2
    exit 1
fi
"$here/ensure-volume.sh"

if [ "${1:-}" = record ]; then
    planner record
    exit
fi

plan=$(planner plan "$@")
if [ -z "$plan" ]; then
    echo "preflight: nothing to check"
    exit 0
fi
mapfile -t targets <<< "$plan"
echo "preflight: ${#targets[@]} targets"
# build.sh takes one TARGET, and splits MFLAGS into words: the rest go there.
export TARGET=${targets[0]}
export MFLAGS="-k ${targets[*]:1}"
exec "$here/build.sh"
