#!/usr/bin/env python3
"""Index and symbol index of the frozen `docker` set: the docs.docker.com
reference and the guides it links to most, beside the softchris tutorial.

    docker_set_idx.py index
        Rewrites Resources/docs/docker/index.tsv as category<TAB>title<TAB>url
        from the site's sitemap.xml, one category per URL prefix (GROUPS, a
        page listed once, under its first prefix): Dockerfile reference,
        Build checks (reference/build-checks/), Building images
        (build/building/), Build cache, Bake, Compose file reference,
        Compose how-tos (+ compose/intro/compose-application-model/),
        Networking (engine/network/), Storage (engine/storage/) and CLI
        reference (every reference/cli/ page, sorted by command: "docker
        container run"); each group's own top page first. A page's title is
        its own <h1>. Rows outside those prefixes (the softchris tutorial)
        are kept, last, under "Guides"; get-started/ (now a landing page,
        its guides moved to Docker Learn) is dropped. Then
        `docsbuild.py --delay 1 update docker` (recipe `article.prose
        dockerdocs,chroma,...`: dockerdocs puts the page's h1 first).

    docker_set_idx.py symbols
        Resources/docs/docker/symbols.tsv (name<TAB>kind<TAB>url<TAB>line)
        from the built pages:
          docker:instruction  every Dockerfile instruction heading ("## FROM",
                              "## MAINTAINER (deprecated)")
          docker:directive    the parser directives (syntax, escape, check:
                              the h3s under "## Parser directives")
          docker:command      every CLI command at its page's title line
                              ("docker container run"), its aliases at the
                              summary table's Aliases row ("docker run"), and
                              an alias page (titled "docker run (alias of
                              docker container run)", a one-line page) at its
                              own title
          docker:build-check  every build check rule ("JSONArgsRecommended")
          compose:key         every Compose file key a heading names, each
                              name of a comma-joined heading on its own
                              ("device_read_bps, device_write_bps"), and the
                              top-level services / version / name keys at
                              their first code mention
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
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
          ("Build checks (docker build --check)", SITE + "reference/build-checks/"),
          ("Building images", SITE + "build/building/"),
          ("Build cache", SITE + "build/cache/"),
          ("Bake", SITE + "build/bake/"),
          ("Compose file reference", SITE + "reference/compose-file/"),
          ("Compose how-tos", SITE + "compose/how-tos/"),
          ("Compose how-tos", SITE + "compose/intro/compose-application-model/"),
          ("Networking", SITE + "engine/network/"),
          ("Storage", SITE + "engine/storage/"),
          ("CLI reference", SITE + "reference/cli/")]
# Old rows that are not kept: docs.docker.com/get-started/ now serves a
# marketing landing page and its guides moved to the separate Docker Learn
# site (docker-overview/ redirects there), so it has no article to show.
DROP = (SITE + "get-started/",)


def h1_of(url):
    from bs4 import BeautifulSoup
    try:
        data, _ = d.fetch(url, delay=1.0)
    except Exception as e:  # a page in the sitemap that is gone
        print("skip %s: %s" % (url, e), file=sys.stderr)
        return None
    s = BeautifulSoup(d.decode(data), "lxml")
    h = s.select_one("header.reading-header h1") or s.find("h1")
    title = " ".join(h.get_text(" ", strip=True).split()) if h else None
    # an alias page (a copy of its command's page, rel=canonical naming it):
    # "docker run (alias of docker container run)"
    c = s.find("link", rel="canonical")
    if title and c is not None and c.get("href", "").rstrip("/") != url.rstrip("/") \
            and "/reference/cli/" in url:
        alias = " ".join(url.rstrip("/").split("/reference/cli/", 1)[1].split("/"))
        title = "%s (alias of %s)" % (alias, title)
    return title


def index_cmd():
    sm = d.decode(d.fetch(SITE + "sitemap.xml", delay=1.0)[0])
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    out, done = [], set()
    for cat, pre in GROUPS:
        urls = sorted({u for u in locs if u.startswith(pre) and u not in done})
        done.update(urls)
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
        if len(cols) < 2 or any(cols[-1].startswith(p) for _c, p in GROUPS) \
                or cols[-1] in DROP:
            continue
        keep.append("Guides\t%s\t%s\n" % (cols[-2], cols[-1]))
    d.write_atomic(idx, "".join(out + keep))
    print("%s: %d reference pages + %d guide rows" % (SET, len(out), len(keep)))


def page(url):
    t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
    return None if t is None else t.split("\n")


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
            directives = False
            for i, l in enumerate(lines, 1):
                m = re.match(r"(#{2,3}) ([A-Z]{2,}(?: [A-Z]+)?)(?: \(deprecated\))?\s*$", l)
                if m:
                    add(m.group(2), "docker:instruction", url, i)
                    continue
                # the parser directives (# syntax=, # escape=, # check=): the
                # h3s under "## Parser directives"
                if re.match(r"## ", l):
                    directives = l.strip() == "## Parser directives"
                    continue
                m = re.match(r"### `?([a-z]+)`?\s*$", l)
                if directives and m:
                    add(m.group(1), "docker:directive", url, i)
        elif cat == "CLI reference":
            # the page's title heading (line 1, dockerdocs prefilter)
            name = title.split(" (alias of ")[0]
            at = next((i for i, l in enumerate(lines[:3], 1) if l == "# " + name), 1)
            add(name, "docker:command", url, at)
            for i, l in enumerate(lines[:14], 1):
                m = re.match(r"\|\s*Aliases\s*\|(.*)\|\s*$", l)
                if m:
                    for a in re.findall(r"`([^`]+)`", m.group(1)):
                        add(a, "docker:command", url, i)
        elif cat == "Build checks (docker build --check)" and url != SITE + "reference/build-checks/":
            add(title, "docker:build-check", url, 1)
        elif cat == "Compose file reference":
            for i, l in enumerate(lines, 1):
                # "#### `device_read_bps`, `device_write_bps`": one key each
                m = re.match(r"(#{2,5}) (`?[a-z_][a-z0-9_.-]*`?(?:, `?[a-z_][a-z0-9_.-]*`?)*)\s*$", l)
                if not m:
                    continue
                for key in re.split(r",\s*", m.group(2)):
                    add(key.strip("`"), "compose:key", url, i)
            # a top-level element whose page heads it in prose ("Services
            # top-level elements", "Version top-level element (obsolete)"):
            # the first line that writes the key as code
            slug = url[len(SITE + "reference/compose-file/"):].strip("/")
            for key in {"services": ["services"], "version-and-name": ["version", "name"]}.get(slug, []):
                n = next((i for i, l in enumerate(lines, 1) if "`" + key + "`" in l), None)
                if n:
                    add(key, "compose:key", url, n)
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
