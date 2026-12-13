#!/bin/bash
# While a build container runs, drop the Docker VM's page cache whenever its
# free memory falls below MIN_MB, so WSL returns the pages to Windows.
# Windows at ~0.4 GB free preceded the VM crashes of 2026-12-08.
NAME=${1:-lineage-build}
MIN_MB=${MIN_MB:-3072}
sleep 60
while docker ps --format '{{.Names}}' | grep -qx "$NAME"; do
    free_mb=$(free -m | awk '/^Mem:/{print $4}')
    if [ "$free_mb" -lt "$MIN_MB" ]; then
        docker run --rm --privileged alpine sh -c 'sync; echo 1 > /proc/sys/vm/drop_caches' >/dev/null 2>&1
        echo "$(date -u +%T) free ${free_mb} MB -> $(free -m | awk '/^Mem:/{print $4}') MB"
    fi
    sleep 60
done
