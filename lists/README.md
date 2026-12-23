# Merged blocklist

One uBlock Origin list, `||domain^` per blocked domain, built from the domain blocklists in [`sources.txt`](sources.txt) (the owner's AdGuard set). Our uBlock Origin package for Titanium Browser subscribes to it ([docs/10-appsetup.md](../docs/10-appsetup.md#app-policies)), and it is the default list of the system-wide [DNS filter](../docs/11-dns-filter.md).

- Published daily by the Blocklist workflow ([`.github/workflows/lists.yml`](../.github/workflows/lists.yml)) on the `lists` branch: [`cancunf-blocklist.txt`](https://raw.githubusercontent.com/coffeegrind123/cancunf-lineage24-hardened/lists/cancunf-blocklist.txt), with `report.json` (per-source counts and failures). The branch holds one commit, replaced on every run.
- [`merge.py`](merge.py) keeps AdGuard's DNS semantics: `@@` exceptions win, a parent covers its subdomains, rules with DNS-only modifiers are skipped. A source marked `top-guard` loses entries that are Tranco top-100k sites. A list that shrank below 70% of the last one is not published.
- Tests: `python3 -m unittest lists/test_merge.py`.
- To add or drop a source, edit `sources.txt` and note why next to the line.

## MISP feeds

The [MISP default feeds](https://www.misp-project.org/feeds/) were checked on 2026-12-23 against that day's list (907,799 rules). One was added. Most of the rest list IP addresses or file hashes, which a domain list can't use.

| Feed | Result |
|---|---|
| **Infoblox** | **Added** with the `infoblox-zip` parser: 195,658 new rules. Harmless labels (`legitimate`, `parked`...), reports older than two years and Tranco top-100k sites are left out. Data © Infoblox, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| CERT Polska, OpenPhish, phishunt.io | already covered (98-100%) |
| PhishTank | 96% covered; what is left is mostly large sites that hosted one bad page (google.com, linkedin.com) |
| Threatview.io domains | 564,045 domains, 1% covered; blocks tawk.to, opencode.ai and all of trycloudflare.com and dpdns.org |
| Threatbase | blocks news sites (rt.com, sputniknews.com); its export stops at exactly 20,000 domains |
| TweetFeed | 2,121 new a month from tweets; blocks real shops and companies (camper.com, sej.co.jp, gskill.com) |
| Shreshta newly registered domains | new, not malicious |
| CIRCL, Botvrij, Rösti, Rectifyq, PrecisionSec | one file per event (up to 12,085 a run), many of them old reports |
| VXvault, honeynet, cybercrime-tracker, Unit 42 DiamondFox, MalSilo | URLs on hacked or shared hosts, or not updated for years |
| ThreatFox, URLhaus, PhishStats | 410 Gone; URLhaus is in the list through AdGuard's filter 11 |
| Bambenek, CoinBlockerLists, Benkow, CyberCure, hideNseek, DigitalSide | refused, gone or not answering |
