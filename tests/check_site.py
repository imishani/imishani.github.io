#!/usr/bin/env python3
"""Site checks. Usage: python3 tests/check_site.py <check>|all"""
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
STRIP_DIR = ROOT / "assets" / "img" / "strip"
BUDGET = 1572864
MAX_FILE = 600 * 1024


def load(path):
    """Read a file under _site/ as text."""
    return (SITE / path.lstrip("/")).read_text(encoding="utf-8")


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.items = [], []

    def handle_starttag(self, tag, attrs):
        item = [tag, dict(attrs), []]
        self.items.append(item)
        self.stack.append(item)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        for item in self.stack:
            item[2].append(data)


def parse(html):
    """Return a list of (tag, attrs, text) for every element."""
    c = _Collector()
    c.feed(html)
    return [(t, a, "".join(x).strip()) for t, a, x in c.items]


def check_strip():
    fails = []
    names = ["skill", "multirobot", "search", "software"]
    total = 0
    for n in names:
        p = STRIP_DIR / f"{n}.webp"
        if not p.is_file():
            fails.append(f"missing {p.relative_to(ROOT)}")
            continue
        data = p.read_bytes()
        total += len(data)
        if len(data) > MAX_FILE:
            fails.append(f"{n}.webp is {len(data)} bytes, over {MAX_FILE}")
        if n != "search":
            if b"ANIM" not in data or data.count(b"ANMF") <= 1:
                fails.append(f"{n}.webp is not a multi-frame animated WebP")
    if total >= BUDGET:
        fails.append(f"strip total {total} bytes >= {BUDGET}")
    return fails


CHECKS = {
    "strip": check_strip,
}


def main(argv):
    if len(argv) != 2 or (argv[1] != "all" and argv[1] not in CHECKS):
        print("usage: check_site.py <%s|all>" % "|".join(list(CHECKS) + ["all"]))
        return 2
    names = list(CHECKS) if argv[1] == "all" else [argv[1]]
    failed = False
    for n in names:
        fails = CHECKS[n]()
        for f in fails:
            print(f"FAIL [{n}] {f}")
        if fails:
            failed = True
        else:
            print(f"PASS [{n}]")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
