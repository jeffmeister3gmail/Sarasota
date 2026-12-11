#!/usr/bin/env python3
"""Publish the Area Intel app's data to the public site.

The private Area Intel app (a claude.ai artifact) keeps four database
documents: intel/meta, intel/projects, intel/neighborhoods, intel/feed.
This script turns them into the public site's data.json and refreshes the
fallback copy inside index.html.

Usage (from the repo root):
  python3 scripts/publish.py build DIR   # DIR holds meta.json, projects.json,
                                          # neighborhoods.json, feed.json (the
                                          # "data" object of each document)
  python3 scripts/publish.py check        # lint data.json for personal wording
  python3 scripts/publish.py finalize     # check, then copy data.json into
                                          # index.html's <script id="snap">
  python3 scripts/publish.py page APP.html  # rebuild index.html (and
                                          # favicon.svg) from the app's page,
                                          # saved with read_file; run before
                                          # finalize

The app's page marks its personal parts: everything between
<!--private:start--> and <!--private:end--> is dropped, <!--public:...-->
comments are unwrapped, data-public-label="X" replaces an element's title
and aria-label with X, and `const PUBLIC = false;` becomes true (which hides
fit scores, the "When I'm ready" tab and loads data.json instead of the app's
database). If the page fails the leak checks, index.html is left unchanged.

The public site must not carry anything personal: no budget, search
criteria, buy triggers, smaller-home search, names, or wording addressed to
the reader as a buyer ("your road to Soleta", "in budget"). `build` drops the
private fields; `check` lists any personal wording left in the text so it can
be rewritten in neutral terms before publishing.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
INDEX = ROOT / "index.html"

META_KEYS = ["updated", "weekOf", "headline", "know", "zones"]
PRIVATE_ITEM_KEYS = {"fit"}  # fit is scored against personal criteria; the site colors by age only

PERSONAL = re.compile(
    r"\b(you|your(?! observer)|you['’]d|you['’]re|yours|jeff|in budget|"
    r"over budget|under budget|within budget|my budget|our budget)\b",
    re.I,
)


def load(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return d.get("data", d) if isinstance(d, dict) and "data" in d and len(d) <= 6 else d


def build(src):
    src = Path(src)
    meta = load(src / "meta.json")
    out = {
        "meta": {k: meta[k] for k in META_KEYS if k in meta},
        "projects": load(src / "projects.json")["items"],
        "feed": load(src / "feed.json")["items"],
        "neighborhoods": [
            {k: v for k, v in it.items() if k not in PRIVATE_ITEM_KEYS}
            for it in load(src / "neighborhoods.json")["items"]
        ],
    }
    # Keep the newest 60 feed items, newest first.
    out["feed"] = sorted(out["feed"], key=lambda i: i.get("d", ""), reverse=True)[:60]
    DATA.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {DATA.name}: {len(out['projects'])} projects, "
          f"{len(out['neighborhoods'])} neighborhoods, {len(out['feed'])} feed items")
    return check()


def walk(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")
    elif isinstance(node, str) and not node.startswith("http"):
        yield path, node


def check():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    problems = []
    for key in ("meta", "projects", "feed", "neighborhoods"):
        if key not in d:
            problems.append(f"missing top-level key: {key}")
    for extra in set(d.get("meta", {})) - set(META_KEYS):
        problems.append(f"private field in meta: {extra}")
    for p, s in walk(d):
        if PERSONAL.search(s):
            problems.append(f"{p}: {s}")
    for coll in ("projects", "neighborhoods"):
        for it in d.get(coll, []):
            for _, url in it.get("sources", []):
                if not str(url).startswith("https://"):
                    problems.append(f"{coll}/{it.get('id')}: non-https source {url}")
            x, y = it.get("x"), it.get("y")
            if not (isinstance(x, (int, float)) and isinstance(y, (int, float))
                    and 0 <= x <= 1000 and 0 <= y <= 640):
                problems.append(f"{coll}/{it.get('id')}: pin off the map ({x}, {y})")
    if problems:
        print("NOT READY — fix these in data.json (neutral, public wording):")
        for line in problems:
            print("  -", line)
        return 1
    print("check passed")
    return 0


def finalize():
    if check():
        return 1
    d = json.loads(DATA.read_text(encoding="utf-8"))
    html = INDEX.read_text(encoding="utf-8")
    snap = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    new, n = re.subn(
        r'(<script type="application/json" id="snap">)(.*?)(</script>)',
        lambda m: m.group(1) + snap + m.group(3), html, count=1, flags=re.S)
    if n != 1:
        print("could not find the snap block in index.html")
        return 1
    INDEX.write_text(new, encoding="utf-8")
    print("index.html fallback copy refreshed")
    return 0


DESCRIPTION = ('<meta name="description" content="What’s being built in Lakewood Ranch, '
               'LWR Southeast and the Soleta / Myakka City corridor: a map, weekly news and timeline.">')
# Mike Snyder's pin (photo and location) is public with his permission (Dec 11, 2026); his address is not.
PAGE_LEAKS = ["Sunset Pines", "private:start",
              "private:end", 'id="v-ready"', "When I’m ready", "Your search", "Buy signals",
              "up to $1.5M", "Fit = "]


def page(app_path):
    import base64
    import urllib.parse
    raw = Path(app_path).read_text(encoding="utf-8")
    start = raw.find("<!DOCTYPE html>")
    end = raw.find("</html>", start)
    if start < 0 or end < 0:
        print("could not find the page inside the downloaded file")
        return 1
    html = raw[start:end + len("</html>")] + "\n"
    html = re.sub(r"<!--private:start-->.*?<!--private:end-->\n?", "", html, flags=re.S)
    html = re.sub(r"<!--public:(.*?)-->", lambda m: m.group(1), html, flags=re.S)
    # An element with data-public-label="X" gets title and aria-label "X" on the site
    # (e.g. a person's pin keeps the name but loses the home address).
    def relabel(m):
        tag, label = m.group(0), m.group(1)
        tag = re.sub(r'\s(title|aria-label)="[^"]*"', lambda a: f' {a.group(1)}="{label}"', tag)
        return re.sub(r'\sdata-public-label="[^"]*"', "", tag)
    html = re.sub(r'<[^<>]*\sdata-public-label="([^"]*)"[^<>]*>', relabel, html)
    html, n = re.subn(r"const PUBLIC = false;", "const PUBLIC = true;", html)
    if n != 1:
        print("the app page has no `const PUBLIC = false;` switch; not publishing the page")
        return 1
    m = re.search(r'<link rel="icon" type="image/svg\+xml" href="data:image/svg\+xml,([^"]+)">', html)
    if m:
        (ROOT / "favicon.svg").write_text(urllib.parse.unquote(m.group(1)) + "\n", encoding="utf-8")
        html = html.replace(m.group(0), '<link rel="icon" type="image/svg+xml" href="favicon.svg">')
    if "<meta name=\"description\"" not in html:
        html = html.replace("</title>", "</title>\n" + DESCRIPTION, 1)
    d = json.loads(DATA.read_text(encoding="utf-8"))
    snap = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    html, n = re.subn(r'(<script type="application/json" id="snap">)(.*?)(</script>)',
                      lambda mm: mm.group(1) + snap + mm.group(3), html, count=1, flags=re.S)
    if n != 1:
        print("the app page has no snap block; not publishing the page")
        return 1
    leaks = [w for w in PAGE_LEAKS if w in html]
    if leaks:
        print("NOT PUBLISHED — personal content left in the page (add private markers in the app):")
        for w in leaks:
            print("  -", w)
        return 1
    INDEX.write_text(html, encoding="utf-8")
    print("index.html rebuilt from the app page")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build" and len(sys.argv) == 3:
        sys.exit(build(sys.argv[2]))
    if cmd == "check":
        sys.exit(check())
    if cmd == "page" and len(sys.argv) == 3:
        sys.exit(page(sys.argv[2]))
    if cmd == "finalize":
        sys.exit(finalize())
    print(__doc__)
    sys.exit(2)
