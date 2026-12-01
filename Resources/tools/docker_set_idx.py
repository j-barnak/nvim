#!/usr/bin/env python3
"""Index and symbol index of the frozen `docker` set: the docs.docker.com
reference (Dockerfile reference, the whole docker CLI reference, the Compose
file reference, Engine networking) beside the guides the set already had.

    docker_set_idx.py index
        Rewrites Resources/docs/docker/index.tsv as category<TAB>title<TAB>url
        from the site's sitemap.xml: "Dockerfile reference", "Compose file
        reference" (every reference/compose-file/ page, the top page first),
        "Networking" (engine/network/), "CLI reference" (every
        reference/cli/ page, sorted by command: "docker container run").
        A page's title is its own <h1>. Rows that are not under those
        prefixes (Get started, best practices, the softchris tutorial) are
        kept under "Guides". Then: `docsbuild.py --delay 1 set docker`.

    docker_set_idx.py symbols
        Resources/docs/docker/symbols.tsv (name<TAB>kind<TAB>url<TAB>line)
        from the built pages: every Dockerfile instruction (the reference's
        "## FROM" ... headings; kind docker:instruction), every CLI command
        (the page's title, "docker container run", plus its aliases from the
        summary table, "docker run"; kind docker:command) and every Compose
        file key (an identifier heading of a compose-file page, "### ports",
        under its top-level element; kind compose:key, compose:top-level for
        services/networks/volumes/configs/secrets/models/include/name).
"""
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "docker"
SITE = "https://docs.docker.com/"
GROUPS = [("Dockerfile reference", SITE + "reference/dockerfile/"),
          ("Compose file reference", SITE + "reference/compose-file/"),
          ("Networking", SITE + "engine/network/"),
          ("CLI reference", SITE + "reference/cli/")]


def h1_of(url):
    from bs4 import BeautifulSoup
    try:
        data, _ = d.fetch(url, delay=1.0)
    except Exception as e:  # a page in the sitemap that is gone
        print("skip %s: %s" % (url, e), file=sys.stderr)
        return None
    s = BeautifulSoup(d.decode(data), "lxml")
    h = s.select_one("header.reading-header h1") or s.find("h1")
    return " ".join(h.get_text(" ", strip=True).split()) if h else None


def index_cmd():
    sm = d.decode(d.fetch(SITE + "sitemap.xml", delay=1.0)[0])
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    out = []
    for cat, pre in GROUPS:
        urls = sorted({u for u in locs if u.startswith(pre)})
        if pre in urls:
            urls.remove(pre)
            urls.insert(0, pre)
        rows = []
        for u in urls:
            t = h1_of(u)
            if t:
                rows.append((t, u))
        if cat == "CLI reference":
            rows.sort(key=lambda r: (r[0].lower(), r[1]))
        out += ["%s\t%s\t%s\n" % (cat, t, u) for t, u in rows]
    idx = os.path.join(d.DOCS, SET, "index.tsv")
    keep = []
    for l in (d.read_text(idx, "") or "").splitlines():
        cols = l.split("\t")
        if len(cols) < 2 or any(cols[-1].startswith(p) for _c, p in GROUPS):
            continue
        keep.append("Guides\t%s\t%s\n" % (cols[-2], cols[-1]))
    d.write_atomic(idx, "".join(keep + out))
    print("%s: %d reference pages + %d guide rows" % (SET, len(out), len(keep)))


def page(url):
    t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
    return None if t is None else t.split("\n")


_TOP = {"services", "networks", "volumes", "configs", "secrets", "models", "include", "name", "version"}


def symbols_cmd():
    rows = []
    for line in (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines():
        c = line.split("\t")
        if len(c) == 3:
            rows.append(tuple(c))
    out, seen = [], set()

    def add(name, kind, url, n):
        if (name, url) not in seen:
            seen.add((name, url))
            out.append((name, kind, url, n))

    for cat, title, url in rows:
        lines = page(url)
        if lines is None:
            continue
        if cat == "Dockerfile reference":
            for i, l in enumerate(lines, 1):
                m = re.match(r"#{2,3} ([A-Z]{2,}(?: [A-Z]+)?)\s*$", l)
                if m:
                    add(m.group(1), "docker:instruction", url, i)
        elif cat == "CLI reference":
            add(title, "docker:command", url, 1)
            for i, l in enumerate(lines[:12], 1):
                m = re.match(r"\|\s*Aliases\s*\|(.*)\|\s*$", l)
                if m:
                    for a in re.findall(r"`([^`]+)`", m.group(1)):
                        add(a, "docker:command", url, 1)
        elif cat == "Compose file reference":
            top = None
            slug = url[len(SITE + "reference/compose-file/"):].strip("/")
            if slug in _TOP or slug == "version-and-name":
                top = slug
            for i, l in enumerate(lines, 1):
                m = re.match(r"(#{2,5}) `?([a-z_][a-z0-9_.-]*)`?\s*$", l)
                if not m:
                    continue
                key = m.group(2)
                kind = "compose:top-level" if (key in _TOP and len(m.group(1)) == 2) else "compose:key"
                add(key, kind, url, i)
    path = os.path.join(d.DOCS, SET, "symbols.tsv")
    if out:
        d.write_atomic(path, d.symbols_text(out))
    print("%s: %d symbols" % (SET, len(out)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "index":
        index_cmd()
    elif cmd == "symbols":
        symbols_cmd()
    else:
        sys.exit(__doc__)
