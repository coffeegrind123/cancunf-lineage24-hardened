# DNS filter

AdGuard-style blocking for every app: ads, trackers and malicious sites, by refusing to look up their names. It needs no root, and it leaves the VPN slot free for a real VPN. Apps that refuse to run with a VPN or root see neither.

**Status: in build 70 (`1798072609`, 2026-12-24), off by default, proven on the phone** ([results](#on-the-phone)).

## How it works

```
 DNS filter app            system_server                netd
 (apps/DnsFilter)          (DnsFilterService)           (DnsResolver)
 downloads the lists  -->  checks the compiled list --> /data/misc/dns_filter/list
 compiles them             own rules, exempt apps   --> /data/misc/dns_filter/rules
 settings, log        <--  parses the dump          <-- counts, last 100 blocked names
```

- **The resolver** (`packages_modules_DnsResolver` 0001) checks each query in `res_nsend()`, which `getaddrinfo()`, `gethostbyname()` and `android_res_nsend()` all go through. The check comes before the cache, Private DNS and plain DNS. Android's Private DNS keeps working, and so does a VPN's DNS.
- **A blocked name gets NXDOMAIN**, not `0.0.0.0`: Linux connects `0.0.0.0` to the phone itself.
- **CNAME targets count.** A first-party name that leads to a blocked tracker is blocked too, unless the first-party name is allowed.
- **Precedence:** the user's allowed names, the user's blocked names, the list's exceptions, the list. A name covers its subdomains.
- **Never filtered:** the system's own lookups (app IDs below 10000), so a list that blocks DoH servers or connectivity check hosts can't break Private DNS or network validation; the apps the user exempts, in every profile; and the filter app, which must reach the list servers to repair a bad list.
- **Off by default.** Without a valid rules file the resolver filters nothing. A damaged file is refused and the one before it stays in use.

The app updates its lists daily on an unmetered network. Its default list is our merged one ([`lists/`](../lists/README.md)); hosts files, plain domain lists and `||domain^` lists can be added. Each list's last good copy is kept, so a dead server costs an update and not the list.

## Files and trust

| Piece | Patch |
|---|---|
| Lookup, file loading, dump | `packages_modules_DnsResolver` 0001 |
| `DnsFilterService`, the table format in Java, permission `MANAGE_DNS_FILTER` | `frameworks_base` 0127 |
| `/data/misc/dns_filter`, `0750 system root` | `system_core` 0006 |
| Labels: written by `system_server` only, read by netd | `system_sepolicy` 0007 |
| The app | `device_motorola_cancunf` 0029 |

- Downloaded text is parsed only in the app. `system_server` and netd see a compiled table: a header, sorted 8-byte hashes and a SHA-256. Both check it in full before use, and it is limited to 24 MiB (about 3 million names).
- `MANAGE_DNS_FILTER` is `signature|privileged`; the app gets it through its privapp allowlist.
- The log of blocked names lives in netd's memory only. `dumpsys dnsresolver`, and with it a bug report, shows counts but no names; `dumpsys dnsresolver dnsfilter` shows the names.

## What gets past it

- Apps that bring their own encrypted DNS (DoH or DoT), use fixed IP addresses, or send their own DNS packets. How many do is to be measured on the phone first; blocking known DoH servers and port 853 may follow.
- Devices on the phone's hotspot: their lookups take another path in the resolver.
- A blocked name is tried again as `blocked.example.<search domain>` on networks that set a search domain, as any name that doesn't exist (build 70 only, see below).

## Tests

[`tests/dns-filter/run.sh`](../tests/dns-filter/run.sh), run by the DNS filter workflow on every change, takes the code out of the patches:

- **core:** the lookup and the DNS messages, with ASan and UBSan. A small table is refused after a change to any one of its bytes and after any truncation.
- **files:** loading, replacing, refusing and removing table files, the dump, and eight threads at once. Locking is checked with `-Wthread-safety`.
- **java:** C++ reads a table written by Java, and the app's parser reads the same entries as `lists/merge.py` from a sample and from the published list (907,906 on 2026-12-21).
- **app:** resources, AIDL and Java compile against the public SDK. `DnsFilterService` is only parsed: it needs the whole framework.

The sepolicy `neverallow` was checked against build 69's compiled policy: only `init` and `system_server` can write a file type with these attributes.

## On the phone

Build 70, 2026-12-24, with the merged list (1,103,174 names). Lookups were made under the user IDs of installed apps, since the system's own, adb's included, are never filtered.

| Check | Result |
|---|---|
| Boot | twice, no SELinux denial for `dns_filter`, no crash |
| Filter off, and on without a list | lookups as before |
| Listed name, its subdomain | no such name, from `getaddrinfo` and from the `DnsResolver` API |
| Private DNS (strict, Quad9) | the same; unlisted names resolve |
| Allowed name that is listed | resolves, its subdomains too |
| Blocked name of one's own | no such name |
| CNAME: `dyna.wikimedia.org` blocked | `www.wikipedia.org` blocked, the log names the target |
| Exempt app | not filtered |
| Reboot | switch, list, rules and exemption kept |
| Lookup time, uncached names | median 55 ms on, 70 ms off: no cost that shows over the network's own variation |
| netd memory | 9.5 MB private with the list loaded |

**Found, fixed for build 71** (DnsResolver 0002, the first one not yet seen working on the phone):

1. **A blocked name was tried again with the network's search domain.** The name itself was never sent, but `blocked.example.lan` was, so the DNS server learned it anyway, and the refusal took a network round trip. `getaddrinfo` and `gethostbyname` now stop at the refusal. To check: `tcpdump` on port 53 shows nothing for a blocked name.
2. **After the first download the app said "no blocklist is loaded yet"** until Refresh was pressed: the resolver looked for a new file once a second at most, also when asked for its state. A test covers it.

**Still to check:** which apps get past the filter (DoH, DoT, their own DNS), and `gethostbyname`.
