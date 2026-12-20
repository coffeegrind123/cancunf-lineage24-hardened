#!/usr/bin/env python3
"""Tests for merge.py: python3 -m unittest lists/test_merge.py (stdlib only)."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import merge as M  # noqa: E402


def stats():
    return {"skipped_modifier": 0, "skipped_rule": 0, "skipped_wildcard": 0, "skipped_invalid": 0}


class Parse(unittest.TestCase):
    def test_formats(self):
        text = "\n".join([
            "! comment", "# comment", "[Adblock Plus 2.0]", "",
            "||ads.example.com^", "||plain.example.org", "||imp.example.net^$important",
            "0.0.0.0 hosts.example.com", "127.0.0.1 localhost", "::1 ip6-localhost",
            "127.0.0.1 a.example.io b.example.io", "bare.example.dev",
            "*.wild.example.biz", "spam.example.xyz #Adware - Malware",
            "Upper.Example.COM.",
        ])
        st = stats()
        b, a = M.parse_auto(text, st)
        self.assertEqual(b, {"ads.example.com", "plain.example.org", "imp.example.net",
                             "hosts.example.com", "a.example.io", "b.example.io",
                             "bare.example.dev", "wild.example.biz", "spam.example.xyz",
                             "upper.example.com"})
        self.assertEqual(a, set())
        self.assertEqual(st, dict(stats(), skipped_invalid=2))  # the two localhost lines

    def test_skips_what_is_not_a_domain_rule(self):
        text = "\n".join([
            "||dns.example.com^$client=192.168.1.2", "||x.example.com^$dnstype=AAAA",
            "||bad.example.com^$badfilter", "/^ad[0-9]+\\.example\\.com$/",
            "://tracker.example.com/", "||a*b.example.com^", "ex*mple.com",
            "1.2.3.4", "0.0.0.0 0.0.0.0", "nodot", "-bad-.example.com",
        ])
        st = stats()
        b, a = M.parse_auto(text, st)
        self.assertEqual((b, a), (set(), set()))
        self.assertEqual(st["skipped_modifier"], 3)
        self.assertEqual(st["skipped_rule"], 2)
        self.assertEqual(st["skipped_wildcard"], 1)
        self.assertGreaterEqual(st["skipped_invalid"], 4)

    def test_exceptions(self):
        b, a = M.parse_auto("@@||ok.example.com^\n@@||ok2.example.com^|\n||x.example.com^", stats())
        self.assertEqual(a, {"ok.example.com", "ok2.example.com"})
        self.assertEqual(b, {"x.example.com"})

    def test_metamask(self):
        cfg = {"blacklist": ["phish.example.com", "1.2.3.4"], "whitelist": ["real.example.com"],
               "fuzzylist": ["example"]}
        st = stats()
        b, a = M.parse_metamask(json.dumps(cfg), st)
        self.assertEqual((b, a), ({"phish.example.com"}, {"real.example.com"}))
        self.assertEqual(st["skipped_invalid"], 1)


def tranco_zip(names):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("top-1m.csv", "\n".join(f"{i},{n}" for i, n in enumerate(names, 1)))
    return buf.getvalue()


class Merge(unittest.TestCase):
    """End to end through main() with sources.txt and the cache dir faked."""

    def run_merge(self, sources, files, top=(), previous=None):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "sources.txt")
            with open(src, "w") as fh:
                fh.write("\n".join(sources) + "\n")
            cache = os.path.join(d, "cache")
            os.makedirs(cache)
            for i, text in enumerate(files, 1):
                if text is not None:
                    with open(os.path.join(cache, f"{i:02d}"), "w") as fh:
                        fh.write(text)
            with open(os.path.join(cache, "tranco.zip"), "wb") as fh:
                fh.write(tranco_zip(list(top) + [f"filler{i}.example" for i in range(M.TOP_GUARD_N)]))
            argv = ["merge.py", os.path.join(d, "out"), "--cache", cache]
            if previous is not None:
                prev = os.path.join(d, "prev.txt")
                with open(prev, "w") as fh:
                    fh.write("".join(f"||p{i}.example.com^\n" for i in range(previous)))
                argv += ["--previous", prev]
            with mock.patch.object(M, "SOURCES", src), mock.patch.object(sys, "argv", argv):
                try:
                    M.main()
                    code = 0
                except SystemExit as e:
                    code = e.code
            out = os.path.join(d, "out", M.LIST_NAME)
            lines = None
            if os.path.exists(out):
                with open(out) as fh:
                    lines = fh.read().split("\n")
            with open(os.path.join(d, "out", "report.json")) as fh:
                report = json.load(fh)
            return code, lines, report

    def rules(self, lines):
        return [x for x in lines if x and not x.startswith("!")]

    def test_prune_allow_and_exceptions(self):
        code, lines, report = self.run_merge(
            ["https://a.test/1", "https://b.test/2"],
            ["||example.com^\n||sub.example.com^\n||gone.example.net^\n||cdn.example.org^",
             "@@||gone.example.net^\n@@||keep.example.com^\n0.0.0.0 other.example.org"])
        self.assertEqual(code, 0)
        self.assertEqual(self.rules(lines), [
            "@@||keep.example.com^",
            "||cdn.example.org^", "||example.com^", "||other.example.org^",
        ])
        self.assertEqual(report["rules"], 3)
        self.assertEqual(report["failed"], [])

    def test_failed_source_is_reported_not_fatal(self):
        code, lines, report = self.run_merge(["https://a.test/1", "https://b.test/2"],
                                             ["||x.example.com^", None])
        self.assertEqual(code, 0)
        self.assertEqual(report["failed"], ["https://b.test/2"])
        self.assertIn("1 failed this run", lines[4])

    def test_top_guard_only_on_marked_source(self):
        code, lines, report = self.run_merge(
            ["https://a.test/1 auto top-guard", "https://b.test/2"],
            ["popular.example.com\nwww.popular3.example.com\nphish.pages.example.com\nphish.example.net",
             "||popular2.example.com^"],
            top=["popular.example.com", "popular2.example.com", "popular3.example.com",
                 "pages.example.com"])
        self.assertEqual(code, 0)
        # A top site itself (or its www.) is dropped; a subdomain on a popular
        # shared host (phish.pages.example.com) is what phishing lists are for.
        self.assertEqual(self.rules(lines), ["||phish.example.net^", "||phish.pages.example.com^",
                                             "||popular2.example.com^"])
        self.assertEqual(report["sources"][0]["dropped_top_sites"], 2)

    def test_shrink_guard_refuses(self):
        code, lines, report = self.run_merge(["https://a.test/1"], ["||x.example.com^"], previous=10)
        self.assertNotEqual(code, 0)
        self.assertIsNone(lines)
        self.assertIn("refused", report)


if __name__ == "__main__":
    unittest.main()
