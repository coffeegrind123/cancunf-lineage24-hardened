#!/usr/bin/env python3
"""Print the entries lists/merge.py reads from a list, hashed as the DNS filter does."""
import collections
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../lists"))
import merge  # noqa: E402

with open(sys.argv[1], encoding="utf-8") as fh:
    block, allow = merge.parse_auto(fh.read(), collections.Counter())
for kind, names in (("block", block), ("allow", allow)):
    hashes = (int.from_bytes(hashlib.sha256(n.encode()).digest()[:8], "little") for n in names)
    print("".join(f"{kind} {h:016x}\n" for h in sorted(hashes)), end="")
