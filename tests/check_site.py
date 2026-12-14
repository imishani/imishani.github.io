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
            fails.append(".home-news wrapper has an inline max-height")
        if "news-scroll" not in seg[: seg.find("<table")]:
            fails.append(".home-news lacks the .news-scroll box")
        rows = seg.count("<tr")
        want = len(list((SITE.parent / "_news").glob("*.md")))
        if rows != want:
            fails.append(f".home-news has {rows} rows, expected all {want}")
        css = load("assets/css/main.css")
        if not re.search(r"\.news-scroll\{[^}]*overflow-y:auto", css.replace(" ", "")):
            fails.append(".news-scroll is not a scroll box (overflow-y:auto) in main.css")
    links = html[html.find("home-links"):]
    links = links[: links.find("</p>")]
    if "github.com" in links:
        fails.append("contact row still has a GitHub link")
    if "50K+" in html:
        fails.append("home still mentions '50K+'")
    awards = re.findall(r'<span class="award">(.*?)</span>', html)
    if len(awards) != 3 or not all("★" in a for a in awards):
        fails.append(f"expected 3 starred .award badges, got {awards}")
    import re
    if not re.search(r"<h2[^>]*>\s*research\s*</h2>", html):
        fails.append("home lacks a 'research' h2 heading")
    css = load("assets/css/main.css")
    if not re.search(r"\.area\s*\{[^}]*scroll-margin-top", css):
        fails.append(".area lacks scroll-margin-top in main.css")
    bio = find("home-bio")
    if not bio or "planning and learning for" not in bio[0][2]:
        fails.append(".home-bio missing 'planning and learning for'")
    return fails


def check_css():
    fails = []
    css = load("assets/css/main.css")
    if "#1f8f66" not in css:
        fails.append("main.css lacks #1f8f66")
    if "Inter" not in css:
        fails.append("main.css lacks Inter")
    if "Roboto Slab" in css:
        fails.append("main.css still mentions Roboto Slab")
    import re
    heads = re.findall(r'<link[^>]*fonts\.googleapis\.com[^>]*>', load("index.html"))
    want = ("/css2?", "wght@400;500;600;700", "Material+Icons")
    if not any("Inter" in h and all(w in h for w in want) for h in heads):
        fails.append("index.html head has no css2 Google Fonts link with Inter 400-700 and Material+Icons")
    return fails


def check_dark_css():
    import re
    css = load("assets/css/main.css")
    for m in re.finditer(r'\[data-theme=["\']?dark["\']?\]\s*\{([^}]*)\}', css):
        if re.search(r'--global-theme-color:\s*#7fd1ae', m.group(1)):
            return []
    return ["no [data-theme=dark] rule sets --global-theme-color to #7fd1ae"]


def check_mobile_css():
    import re
    css = load("assets/css/main.css")
    for m in re.finditer(r'@media[^{]*max-width[^{]*\{', css):
        depth, i = 1, m.end()
        while i < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        body = css[m.end():i]
        one = re.search(r'\.areas\s*\{[^}]*grid-template-columns:\s*(1fr|repeat\(1,\s*1fr\))\s*[;}]', body)
        two = re.search(r'\.strip\s*\{[^}]*grid-template-columns:\s*repeat\(2,\s*1fr\)', body)
        if one and two:
            return []
    return ["no max-width media query sets .areas to 1 column and .strip to 2 columns"]


def check_pages():
    import re
    fails = []
    html = load("index.html")
    nav = html[html.find('id="navbarNav"'):]
    nav = nav[: nav.find("</nav>")]
    links = [" ".join(t.split()).lower() for t in re.findall(r'<a class="nav-link"[^>]*>(.*?)</a>', nav, re.S)]
    links = [re.sub(r"<[^>]+>", "", t).replace("(current)", "").strip() for t in links]
    if links != ["publications", "software", "cv"]:
        fails.append(f"navbar links are {links}")
    pubs = load("publications/index.html")
    for t in ("Fast-MOSAIC", "Multi-Robot Motion Planning with Diffusion Models"):
        if t not in pubs:
            fails.append(f"publications page lacks {t}")
    if "Applied Scientist II Intern" not in load("cv/index.html"):
        fails.append("cv page lacks 'Applied Scientist II Intern'")
    rows = load("news/index.html").count("<tr")
    want_rows = len(list((SITE.parent / "_news").glob("*.md")))
    if rows != want_rows:
        fails.append(f"/news/ has {rows} rows, expected {want_rows}")
    foot = html[html.find("<footer"):]
    if "Newell-Simon Hall" not in foot:
        fails.append("footer lacks Newell-Simon Hall")
    if not ((SITE / "projects/4_project/index.html").is_file() or (SITE / "projects/4_project.html").is_file()):
        fails.append("projects/4_project page missing")
    return fails


CHECKS = {
    "strip": check_strip,
    "home": check_home,
    "css": lambda: check_css() + check_dark_css() + check_mobile_css(),
    "pages": check_pages,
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
