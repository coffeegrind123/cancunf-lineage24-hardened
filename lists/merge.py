#!/usr/bin/env python3
"""Merge the domain blocklists in sources.txt into one uBlock Origin list.

    python3 lists/merge.py OUT_DIR [--previous OLD_LIST] [--cache DIR]

Writes OUT_DIR/cancunf-blocklist.txt (one ||domain^ rule per blocked domain,
plus @@||domain^ for allowed domains under a blocked one) and
OUT_DIR/report.json (per-source counts, failures, totals).

Semantics follow AdGuard's for DNS-style lists, so the result blocks what the
same sources block in AdGuard:
  - "||d^" and plain/hosts/"*.d" entries block d and every subdomain of d.
  - "@@||d^" (from any source) unblocks d and its subdomains.
  - Rules with modifiers other than $important (AdGuard DNS-only ones such as
    $client, $dnstype, $denyallow, $badfilter, $ctag), regex rules, URL rules
    and rules with a wildcard inside the name can't be expressed as a domain:
    they are skipped and counted in the report.
A domain whose parent is already blocked is left out (the parent covers it).

A source marked "top-guard" in sources.txt loses every entry that is one of
the Tranco list's top TOP_GUARD_N sites (or its www. name): Phishing.Database's
domain list blocks bit.ly, gravatar.com and nflxvideo.net, for example.
Subdomains stay: phishing pages on shared hosts (x.pages.dev, y.weebly.com)
are what those lists are for. The curated lists are left as they are, since
popular tracker domains are what they block on purpose.

Standard library only; it runs in CI (.github/workflows/lists.yml).
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.join(HERE, "sources.txt")
LIST_NAME = "cancunf-blocklist.txt"
TITLE = "cancunf merged blocklist"
HOMEPAGE = "https://github.com/coffeegrind123/cancunf-lineage24-hardened/tree/main/lists"
USER_AGENT = "cancunf-lists/1 (+https://github.com/coffeegrind123/cancunf-lineage24-hardened)"
FETCH_TIMEOUT = 120
FETCH_TRIES = 3

TRANCO_URL = "https://tranco-list.eu/top-1m.csv.zip"
TOP_GUARD_N = 100_000

# A refused publish beats a silently gutted list: the merge fails when the
# result shrinks below this share of the previous one.
MIN_SHARE_OF_PREVIOUS = 0.7

HOST_IPS = {"0.0.0.0", "127.0.0.1", "::", "::1", "0", "255.255.255.255", "fe80::1%lo0", "ff00::0",
            "ff02::1", "ff02::2", "ff02::3"}
NOT_DOMAINS = {"localhost", "localhost.localdomain", "local", "broadcasthost", "ip6-localhost",
               "ip6-loopback", "ip6-localnet", "ip6-mcastprefix", "ip6-allnodes", "ip6-allrouters",
               "ip6-allhosts", "0.0.0.0"}

# Infoblox's reports stay in its repository for good, but abandoned malicious
# domains get registered again by others: only reports this recent count.
INFOBLOX_MAX_AGE = 2 * 365 * 86400
INFOBLOX_FILE = re.compile(r"/indicators/csv/[^/]*_(\d{8})(?:_iocs)?\.csv$")
# Labels that don't mean "block this". Every other label does: new reports
# often use a new actor's name as the label.
INFOBLOX_HARMLESS = {"legitimate", "parked", "unavailable", "suspended", "nameserver", "other",
                     "propaganda"}
INFOBLOX_CREDIT = ("! Includes data from Infoblox Threat Intel, CC BY 4.0, filtered:"
                   " https://github.com/infobloxopen/threat-intelligence")
LABEL = re.compile(r"^[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?$")
IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
ABP = re.compile(r"^(@@)?\|\|([^/^$|]+)(\^)?\|?(\$(.*))?$")


def domain(name):
    """Normalised domain, or None when `name` is not a plain domain name."""
    d = name.strip().lower().rstrip(".")
    if d in NOT_DOMAINS or IPV4.match(d) or len(d) > 253 or "." not in d:
        return None
    labels = d.split(".")
    if not all(LABEL.match(x) for x in labels) or labels[-1].isdigit():
        return None
    return d


def parse_auto(text, stats):
    block, allow = set(), set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "!#[":
            continue
        if " #" in line:
            line = line.split(" #", 1)[0].strip()

        m = ABP.match(line)
        if m:
            exc, name, _, _, mods = m.groups()
            if mods is not None and mods not in ("important",):
                stats["skipped_modifier"] += 1
                continue
            d = domain(name)
            if d is None:
                stats["skipped_invalid"] += 1
                continue
            (allow if exc else block).add(d)
            continue

        if line.startswith(("@@", "|", "/", "://")) or "://" in line or "$" in line:
            stats["skipped_rule"] += 1
            continue

        fields = line.split()
        if len(fields) >= 2 and fields[0] in HOST_IPS:
            names = fields[1:]
        elif len(fields) == 1:
            names = fields
        else:
            stats["skipped_invalid"] += 1
            continue
        for name in names:
            if name.startswith("*."):
                name = name[2:]
            if "*" in name:
                stats["skipped_wildcard"] += 1
                continue
            d = domain(name)
            if d is None:
                stats["skipped_invalid"] += 1
                continue
            block.add(d)
    return block, allow


def parse_metamask(text, stats):
    cfg = json.loads(text)
    block, allow = set(), set()
    for key, target in (("blacklist", block), ("whitelist", allow)):
        for name in cfg.get(key, []):
            d = domain(name)
            if d is None:
                stats["skipped_invalid"] += 1
                continue
            target.add(d)
    return block, allow


def parse_infoblox(data, stats):
    """The repository zip: one CSV per report (type,indicator,classification,
    detected_date), dated in its file name (vane_viper_20250912.csv)."""
    oldest = time.strftime("%Y%m%d", time.gmtime(time.time() - INFOBLOX_MAX_AGE))
    block = set()
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ValueError(str(e)) from e
    stats["skipped_old_files"] = 0
    with z:
        for name in z.namelist():
            m = INFOBLOX_FILE.search(name)
            if not m:
                continue
            if m.group(1) < oldest:
                stats["skipped_old_files"] += 1
                continue
            rows = csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig", "replace")))
            if not {"type", "indicator", "classification"} <= set(rows.fieldnames or ()):
                raise ValueError(f"{name}: unexpected columns {rows.fieldnames}")
            for row in rows:
                if row["type"] != "domain" or row["classification"] in INFOBLOX_HARMLESS:
                    stats["skipped_rule"] += 1
                    continue
                d = domain(row["indicator"].replace("[.]", "."))
                if d is None:
                    stats["skipped_invalid"] += 1
                    continue
                block.add(d)
    return block, set()


PARSERS = {"auto": parse_auto, "metamask-json": parse_metamask, "infoblox-zip": parse_infoblox}
# These parsers take the raw bytes; the others take decoded text.
BINARY_PARSERS = {"infoblox-zip"}


def read_sources():
    """[(url, parser, options)] from sources.txt: "URL [parser] [option...]"."""
    out = []
    with open(SOURCES) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            fields = line.split()
            fmt = fields[1] if len(fields) > 1 else "auto"
            opts = set(fields[2:])
            if fmt not in PARSERS:
                sys.exit(f"sources.txt: unknown parser '{fmt}' for {fields[0]}")
            if opts - {"top-guard"}:
                sys.exit(f"sources.txt: unknown option(s) {sorted(opts - {'top-guard'})} for {fields[0]}")
            out.append((fields[0], fmt, opts))
    return out


def top_sites(cache):
    """The Tranco list's top TOP_GUARD_N names. Fails the merge if it can't be
    read: publishing the guarded sources unguarded would block popular sites."""
    path = os.path.join(cache, "tranco.zip") if cache else None
    if path and os.path.exists(path):
        with open(path, "rb") as fh:
            data = fh.read()
    else:
        req = urllib.request.Request(TRANCO_URL, headers={"User-Agent": USER_AGENT})
        data = urllib.request.urlopen(req, timeout=FETCH_TIMEOUT).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        rows = z.read(z.namelist()[0]).decode().split()
    top = {r.split(",", 1)[1].lower() for r in rows[:TOP_GUARD_N]}
    if len(top) < TOP_GUARD_N * 0.99:
        sys.exit(f"Tranco list has {len(top)} names, expected {TOP_GUARD_N}")
    return top


def fetch(url):
    err = None
    for attempt in range(FETCH_TRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as r:
                return r.read(), None
        except Exception as e:  # noqa: BLE001 -- every failure is reported, none is fatal here
            err = f"{type(e).__name__}: {e}"
            time.sleep(2 * (attempt + 1))
    return None, err


def parents(d):
    parts = d.split(".")
    for i in range(1, len(parts) - 1):
        yield ".".join(parts[i:])


def covered(d, s):
    return d in s or any(p in s for p in parents(d))


def previous_count(path):
    if not path or not os.path.exists(path):
        return None
    with open(path) as fh:
        return sum(1 for line in fh if line.startswith("||"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--previous", help="the last published list, for the shrink guard")
    ap.add_argument("--cache", help="read sources from DIR/NN instead of fetching (tests)")
    args = ap.parse_args()

    sources = read_sources()
    block, allow = set(), set()
    report = {"generated": int(time.time()), "sources": []}
    top = top_sites(args.cache) if any("top-guard" in o for _, _, o in sources) else None
    for i, (url, fmt, opts) in enumerate(sources, 1):
        stats = {"url": url, "parser": fmt, "skipped_modifier": 0, "skipped_rule": 0,
                 "skipped_wildcard": 0, "skipped_invalid": 0}
        if args.cache:
            path = os.path.join(args.cache, f"{i:02d}")
            data, err = (None, "not cached")
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    data, err = fh.read(), None
        else:
            data, err = fetch(url)
        if data is None:
            stats["error"] = err
            report["sources"].append(stats)
            print(f"FAIL {url}: {err}", file=sys.stderr)
            continue
        try:
            body = data if fmt in BINARY_PARSERS else data.decode("utf-8", "replace")
            b, a = PARSERS[fmt](body, stats)
        except ValueError as e:
            stats["error"] = f"parse: {e}"
            report["sources"].append(stats)
            print(f"FAIL {url}: parse: {e}", file=sys.stderr)
            continue
        if "top-guard" in opts:
            dropped = {d for d in b if d in top or d.removeprefix("www.") in top}
            b -= dropped
            stats["dropped_top_sites"] = len(dropped)
            stats["dropped_sample"] = sorted(dropped)[:20]
        stats["block"], stats["allow"] = len(b), len(a)
        if not b and not a:
            stats["error"] = f"no entries ({len(data)} bytes read)"
            print(f"FAIL {url}: no entries", file=sys.stderr)
        report["sources"].append(stats)
        block |= b
        allow |= a
        print(f"ok   {url}: {len(b)} block, {len(a)} allow", file=sys.stderr)

    union = len(block)
    blocked = {d for d in block if not covered(d, allow)}
    blocked = {d for d in blocked if not any(p in blocked for p in parents(d))}
    # An allowed domain needs its own @@ rule only under a parent that stays blocked.
    exceptions = sorted(d for d in allow if any(p in blocked for p in parents(d)))

    report.update({"union": union, "rules": len(blocked), "exceptions": len(exceptions),
                   "failed": [s["url"] for s in report["sources"] if "error" in s]})

    prev = previous_count(args.previous)
    report["previous_rules"] = prev
    if prev and len(blocked) < prev * MIN_SHARE_OF_PREVIOUS:
        report["refused"] = f"{len(blocked)} rules is under {MIN_SHARE_OF_PREVIOUS:.0%} of the previous {prev}"

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "report.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    if "refused" in report:
        sys.exit("refused: " + report["refused"])

    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(report["generated"]))
    head = [
        f"! Title: {TITLE}",
        "! Expires: 1 day",
        f"! Homepage: {HOMEPAGE}",
        f"! Last modified: {stamp}",
        f"! {len(blocked)} blocked domains (each with its subdomains) from {len(sources)} sources;"
        f" {len(report['failed'])} failed this run",
    ]
    if any(fmt == "infoblox-zip" for _, fmt, _ in sources):
        head.append(INFOBLOX_CREDIT)
    with open(os.path.join(args.out, LIST_NAME), "w") as fh:
        fh.write("\n".join(head) + "\n")
        for d in exceptions:
            fh.write(f"@@||{d}^\n")
        for d in sorted(blocked):
            fh.write(f"||{d}^\n")
    print(f"{len(blocked)} rules, {len(exceptions)} exceptions (union {union}); "
          f"failed: {len(report['failed'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
