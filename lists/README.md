# Merged blocklist

One uBlock Origin list, `||domain^` per blocked domain, built from the domain blocklists in [`sources.txt`](sources.txt) (the owner's AdGuard set). Our uBlock Origin package for Titanium Browser subscribes to it ([docs/10-appsetup.md](../docs/10-appsetup.md#app-policies)), and it is the default list of the system-wide [DNS filter](../docs/11-dns-filter.md).

- Published daily by the Blocklist workflow ([`.github/workflows/lists.yml`](../.github/workflows/lists.yml)) on the `lists` branch: [`cancunf-blocklist.txt`](https://raw.githubusercontent.com/coffeegrind123/cancunf-lineage24-hardened/lists/cancunf-blocklist.txt), with `report.json` (per-source counts and failures). The branch holds one commit, replaced on every run.
- [`merge.py`](merge.py) keeps AdGuard's DNS semantics: `@@` exceptions win, a parent covers its subdomains, rules with DNS-only modifiers are skipped. A source marked `top-guard` loses entries that are Tranco top-100k sites. A list that shrank below 70% of the last one is not published.
- Tests: `python3 -m unittest lists/test_merge.py`.
- To add or drop a source, edit `sources.txt` and note why next to the line.
