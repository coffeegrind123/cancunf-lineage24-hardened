#!/bin/bash
# Checks the DNS filter's code without building the ROM, from the patches the
# ROM is built from. Runs in CI (.github/workflows/dns-filter.yml).
#
#   core   the resolver's lookup and message code (gtest, ASan and UBSan)
#   files  loading, replacing and refusing table files, and the dump
#   java   the table written by Java is read by C++, and the app's list parser
#          agrees with lists/merge.py
#   app    resources, manifest and AIDL compile, and the app typechecks
#          against the public SDK; DnsFilterService parses
#
# Usage: tests/dns-filter/run.sh PART WORK_DIR
# "files" writes to /data/misc/dns_filter, so only run it on a throwaway machine.
set -euo pipefail

PART=$1
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
mkdir -p "$2"
W=$(cd "$2" && pwd)
CXXFLAGS=(-std=c++20 -g -O1 -Wall -Wextra -Werror -Wsign-compare
    -fsanitize=address,undefined -fno-sanitize-recover=all)

# extract PROJECT GLOB...: the matching files, as the project's patches leave them.
extract() {
    local project=$1 patch glob includes=()
    shift
    for glob in "$@"; do includes+=("--include=$glob"); done
    mkdir -p "$W/$project"
    [ -d "$W/$project/.git" ] || git init -q "$W/$project"
    for patch in "$REPO/patches/$project"/*.patch; do
        grep -q "^+++ b/.*DnsFilter" "$patch" || continue
        git -C "$W/$project" apply "${includes[@]}" "$patch"
    done
}

FW=$W/frameworks_base/core/java
APP=$W/device_motorola_cancunf/apps/DnsFilter
RESOLVER=$W/packages_modules_DnsResolver

core() {
    extract packages_modules_DnsResolver 'DnsFilter*'
    clang++ "${CXXFLAGS[@]}" -I "$RESOLVER" "$RESOLVER"/DnsFilterCore{,Test}.cpp \
        -o "$W/core_test" -lgtest -lgtest_main -lcrypto -lresolv
    "$W/core_test"
}

files() {
    extract packages_modules_DnsResolver 'DnsFilter*'
    # Only libc++, which Android uses, annotates std::mutex for the lock
    # analysis; Ubuntu's gtest and libbase need libstdc++ to run.
    clang++ -std=c++20 -stdlib=libc++ -D_LIBCPP_ENABLE_THREAD_SAFETY_ANNOTATIONS -fsyntax-only \
        -Wall -Wextra -Werror -Wthread-safety -I "$RESOLVER" -I "$HERE/stubs" \
        -isystem /usr/include/android "$RESOLVER/DnsFilter.cpp"
    clang++ "${CXXFLAGS[@]}" -I "$RESOLVER" -I "$HERE/stubs" \
        -isystem /usr/include/android \
        "$RESOLVER"/DnsFilter{,Core}.cpp "$HERE/files_test.cpp" -o "$W/files_test" \
        -L/usr/lib/x86_64-linux-gnu/android -Wl,-rpath,/usr/lib/x86_64-linux-gnu/android \
        -lbase -lgtest -lgtest_main -lcrypto -lresolv
    sudo install -d -o "$(id -u)" /data/misc/dns_filter
    "$W/files_test"
}

java_() {
    extract frameworks_base '*/dnsfilter/*'
    extract device_motorola_cancunf 'apps/DnsFilter/*'
    mkdir -p "$W/classes"
    javac -Xlint:all -Werror -d "$W/classes" "$FW/android/ext/dnsfilter/DnsFilterTable.java" \
        "$APP/src/app/cancunf/dnsfilter/ListParser.java" \
        "$HERE/java/app/cancunf/dnsfilter/Check.java"
    java -cp "$W/classes" app.cancunf.dnsfilter.Check selftest
    java -cp "$W/classes" app.cancunf.dnsfilter.Check table "$W/java.tbl"
    core_with_table "$W/java.tbl"

    java -cp "$W/classes" app.cancunf.dnsfilter.Check parse "$HERE/sample-list.txt" > "$W/java.hashes"
    python3 "$HERE/merge_hashes.py" "$HERE/sample-list.txt" > "$W/merge.hashes"
    diff "$W/merge.hashes" "$W/java.hashes"
    echo "sample list: $(wc -l < "$W/java.hashes") entries, same as merge.py"

    # The list the app downloads by default, as published today.
    curl -fsSL -o "$W/published.txt" \
        https://raw.githubusercontent.com/coffeegrind123/cancunf-lineage24-hardened/lists/cancunf-blocklist.txt
    java -cp "$W/classes" app.cancunf.dnsfilter.Check parse "$W/published.txt" > "$W/java.hashes"
    python3 "$HERE/merge_hashes.py" "$W/published.txt" > "$W/merge.hashes"
    cmp "$W/merge.hashes" "$W/java.hashes"
    [ "$(wc -l < "$W/java.hashes")" -gt 100000 ]
    echo "published list: $(wc -l < "$W/java.hashes") entries, same as merge.py"
}

core_with_table() {
    extract packages_modules_DnsResolver 'DnsFilter*'
    clang++ "${CXXFLAGS[@]}" -I "$RESOLVER" "$RESOLVER"/DnsFilterCore{,Test}.cpp \
        -o "$W/table_test" -lgtest -lgtest_main -lcrypto -lresolv
    DNS_FILTER_JAVA_TABLE=$1 "$W/table_test" --gtest_filter='*ReadsTableWrittenByJava' |
        tee "$W/table_test.out"
    grep -q '\[  PASSED  \] 1 test' "$W/table_test.out"
}

app() {
    extract frameworks_base '*/dnsfilter/*' '*/DnsFilterService.java'
    extract device_motorola_cancunf 'apps/DnsFilter/*'
    local platform tools gen=$W/gen
    platform=$(ls -d "$ANDROID_HOME"/platforms/android-[0-9]* | sort -V | tail -1)
    tools=$(ls -d "$ANDROID_HOME"/build-tools/[0-9]* | sort -V | tail -1)
    echo "SDK: $platform, $tools"
    mkdir -p "$gen" "$W/app_classes"

    "$tools/aapt2" compile --dir "$APP/res" -o "$W/res.zip"
    "$tools/aapt2" link -I "$platform/android.jar" --manifest "$APP/AndroidManifest.xml" \
        --min-sdk-version 33 --java "$gen" -o "$W/app.ap_" "$W/res.zip"

    # The public SDK has neither PermissionEnforcer nor our permission.
    sed -i '/@EnforcePermission/d' "$FW/android/ext/dnsfilter/IDnsFilterManager.aidl"
    "$tools/aidl" --lang=java -I "$FW" -p "$platform/framework.aidl" -o "$gen" \
        "$FW"/android/ext/dnsfilter/*.aidl

    javac -Xlint:deprecation -Werror -proc:none --release 17 -d "$W/app_classes" \
        -cp "$platform/android.jar" \
        $(find "$gen" "$APP/src" "$HERE/stubs" "$FW" -name '*.java')
    javac -d "$W/app_classes" "$HERE/java/ParseOnly.java"
    java -cp "$W/app_classes" ParseOnly \
        "$W/frameworks_base/services/core/java/com/android/server/ext/DnsFilterService.java"
}

case $PART in
    core | files | app) "$PART" ;;
    java) java_ ;;
    *) echo "unknown part $PART" >&2; exit 2 ;;
esac
