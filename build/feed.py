#!/usr/bin/env python3
"""Write the Updater feed files for one release; called by build/publish.sh.

    feed.py <out dir> <repo> <tag> <build id> <legacy feed name>
            "<older build ids>" "<ids that get an incremental>" < facts

stdin holds one JSON object per line: the build ({"kind": "build"}) and then
every OTA package in its release directory ({"kind": "ota"}). Writes
<out dir>/<id>.json for every older build and for the build itself, plus the
legacy feed and feed.json, and prints the package paths to upload, one per line.

signed.payload is the same list as feed.json inside a payload with the device,
an issue date and an expiry date; publish.sh signs it into signed.json
(build/feed-sign.sh), the feed of builds whose Updater checks signatures.

feed.json is the feed for every build after 1794905814 (device patch 0018):
the full OTA plus every incremental, each with its source build. The Updater
(its patch 0001) keeps only the entries for the running build, so builds that
were never published can check for updates too. The per-build <id>.json files
remain for builds whose feed URI is ota/{incr}.json.

The feed format is the LineageOS Updater's (NetworkUpdate.kt): a list of
updates, each with one file; the Updater reads only files[0].
"""
import json
import os
import sys
import time

# Payload ranges the Updater needs to stream an A/B update (Constants.java).
STREAM_ENTRIES = ("payload_metadata.bin", "payload.bin", "payload_properties.txt")
RELEASE_KEYS = "release-keys"
FEED = "feed.json"
SIGNED_PAYLOAD = "signed.payload"
SIGNED_FORMAT = 1
DEVICE = os.environ.get("FEED_DEVICE", "cancunf")
# How long a signed feed stays valid. The Updater refuses an expired one, so a
# replayed old feed can't hold a phone on an old build unnoticed; re-sign with
# build/feed-refresh.sh well before this runs out when there is no release.
VALID_DAYS = int(os.environ.get("FEED_VALID_DAYS", "45"))


def fail(msg):
    sys.exit(f"feed.py: {msg}")


def stream_ranges(props, name):
    """Check ota-property-files has the entries streaming needs, as name:offset:size."""
    have = {}
    for token in filter(None, props.split(",")):
        parts = token.split(":")
        if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
            fail(f"{name}: malformed ota-property-files entry {token!r}")
        have[parts[0]] = parts
    missing = [e for e in STREAM_ENTRIES if e not in have]
    if missing:
        fail(f"{name}: ota-property-files lacks {', '.join(missing)}")
    return props


def entry(build, ota, url):
    file = {
        "filename": ota["name"],
        "sha256": ota["sha256"],
        "size": ota["size"],
        "url": url,
        "os_sdk_level": int(build["sdk"]),
        "os_patch_level": build["patch"],
        "ota_property_files": ota["props"],
    }
    # Our Updater patch labels an entry incremental, and blocks it on any
    # other installed build, when this is set. Stock Updaters ignore it.
    if ota["pre"]:
        file["pre_build_incremental"] = ota["pre"]
    return [{
        "datetime": int(build["datetime"]),
        "type": build["type"],
        "version": build["version"],
        "files": [file],
    }]


def signed_payload(updates):
    """The bytes feed-sign.sh signs. issued only ever grows: the Updater refuses
    a feed issued before one it has already seen."""
    issued = int(time.time())
    return json.dumps({
        "format": SIGNED_FORMAT,
        "device": DEVICE,
        "issued": issued,
        "expires": issued + VALID_DAYS * 86400,
        "updates": updates,
    }, separators=(",", ":")).encode()


def main():
    out, repo, tag, bid, legacy, older, incr = sys.argv[1:8]
    older, incr = older.split(), incr.split()

    facts = [json.loads(line) for line in sys.stdin if line.strip()]
    builds = [f for f in facts if f["kind"] == "build"]
    if len(builds) != 1:
        fail(f"expected one build record, got {len(builds)}")
    build = builds[0]
    for k in ("datetime", "sdk", "patch", "type", "version"):
        if not build[k]:
            fail(f"could not read {k} from build {bid}")
    if build["tags"] != RELEASE_KEYS:
        fail(f"build {bid} is not release-signed (ro.build.tags={build['tags']})")

    full, incrementals = None, {}
    for ota in (f for f in facts if f["kind"] == "ota"):
        if ota["ab"] != "AB" or ota["post"] != bid:
            fail(f"{ota['name']}: ota-type={ota['ab']} post-build-incremental={ota['post']}, "
                 f"expected AB and {bid}")
        stream_ranges(ota["props"], ota["name"])
        if not ota["pre"]:
            if full:
                fail(f"two full OTAs: {full['name']}, {ota['name']}")
            full = ota
        elif ota["pre"] in incr:
            incrementals[ota["pre"]] = ota
    if not full:
        fail(f"no full OTA for build {bid}")
    missing = [s for s in incr if s not in incrementals]
    if missing:
        fail(f"no incremental from {', '.join(missing)}")

    names = [full["name"]] + [o["name"] for o in incrementals.values()]
    if len(set(names)) != len(names):
        fail(f"duplicate asset names: {names}")

    def url(ota):
        return f"https://github.com/{repo}/releases/download/{tag}/{ota['name']}"

    feeds = {legacy: entry(build, full, url(full)), f"{bid}.json": []}
    feeds[FEED] = [u for ota in (full, *incrementals.values()) for u in entry(build, ota, url(ota))]
    for s in older:
        ota = incrementals.get(s, full)
        feeds[f"{s}.json"] = entry(build, ota, url(ota))

    with open(os.path.join(out, SIGNED_PAYLOAD), "wb") as fh:
        fh.write(signed_payload(feeds[FEED]))

    for name, body in feeds.items():
        with open(os.path.join(out, name), "w") as fh:
            json.dump(body, fh, indent=2)
            fh.write("\n")
        target = body[0]["files"][0]["filename"] if body else "(no update)"
        print(f"feed {name} -> {target}", file=sys.stderr)

    for ota in [full, *incrementals.values()]:
        print(f"{ota['path']}\t{ota['name']}\t{ota['size']}\t{ota['sha256']}")


if __name__ == "__main__":
    main()
