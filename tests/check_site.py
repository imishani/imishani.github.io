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


def check_home():
    fails = []
    html = load("index.html")
    els = parse(html)

    def cls(a):
        return (a.get("class") or "").split()

    def find(c):
        return [e for e in els if c in cls(e[1])]

    if len(find("home-band")) != 1:
        fails.append(f"expected 1 .home-band, found {len(find('home-band'))}")
    tag = [e[2] for e in find("tagline")]
    want = "PhD candidate, CMU Robotics Institute \u00b7 planning and learning for robot manipulation"
    if [" ".join(t.split()) for t in tag] != [want]:
        fails.append(f"tagline mismatch: {tag}")
    # strip images, in order: parse tiles then the first img after each
    srcs, tiles = [], 0
    for i, e in enumerate(els):
        if "strip-tile" in cls(e[1]):
            tiles += 1
            for f in els[i + 1:]:
                if f[0] == "img":
                    srcs.append(f[1].get("src", ""))
                    break
    names = ["skill", "multirobot", "search", "software"]
    if tiles != 4 or len(srcs) != 4 or not all(s.split("?")[0].endswith(f"strip/{n}.webp") for s, n in zip(srcs, names)):
        fails.append(f"strip tiles wrong: {tiles} tiles, srcs {srcs}")
    # area h3 titles
    titles, areas = [], find("area")
    for i, e in enumerate(els):
        if "area" in cls(e[1]):
            for f in els[i + 1:]:
                if f[0] == "h3":
                    titles.append(f[2])
                    break
    want_t = ["Skill-centric manipulation planning", "Multi-robot and multi-arm planning", "Search algorithms for robotics", "Software"]
    if len(areas) != 4 or titles != want_t:
        fails.append(f"area titles wrong: {titles}")
    # links inside .area: walk the raw stream with depth tracking
    sec = html[html.find('class="areas"'):]
    import re
    for m in re.finditer(r"<a\b[^>]*>", sec.split("home-news")[0]):
        h = re.search(r'href="([^"]*)"', m.group(0))
        if not h or not (h.group(1).startswith("http") or h.group(1).startswith("/")):
            fails.append(f"bad area link: {m.group(0)}")
    low = html.lower()
    if "think globally" in low:
        fails.append("contains 'Think Globally'")
    if "selected publications" in low:
        fails.append("contains 'selected publications'")
    news = find("home-news")
    if len(news) != 1:
        fails.append("expected 1 .home-news")
    else:
        seg = html[html.find("home-news"):]
        if "max-height" in seg[: seg.find("<table")]:
            fails.append(".home-news wrapper has max-height")
        rows = seg.count("<tr")
        if rows > 4:
            fails.append(f".home-news has {rows} rows")
    bio = find("home-bio")
    if not bio or "planning and learning for" not in bio[0][2]:
        fails.append(".home-bio missing 'planning and learning for'")
    return fails


CHECKS = {
    "strip": check_strip,
    "home": check_home,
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
