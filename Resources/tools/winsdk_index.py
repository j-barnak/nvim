#!/usr/bin/env python3
"""Menu and symbol index for the Win32 API reference clone
(github.com/MicrosoftDocs/sdk-api, sparse sdk-api-src/).

    winsdk_index.py CLONE_DIR       writes CLONE_DIR/menu.tsv and
                                    CLONE_DIR/symbols.tsv (atomically)

The clone holds 65,914 pages under sdk-api-src/content/<header>/, named
nf-<header>-<name>.md and so on, so a file picker over it shows raw paths and
starts at "vsprov". Every page has YAML front matter with its real title
("VirtualAlloc function (memoryapi.h)") and UID ("NF:memoryapi.VirtualAlloc"),
and the sdk-api table of contents groups the headers by technology area:
content/_<area>/index.md is the area page (title "System Services") and
content/_<area>/config.json lists its headers.

menu.tsv   display<TAB>path (relative to CLONE_DIR), one row per page, in
           menu order: the core areas first (processes and threads, system
           services: memory, synchronisation, DLLs, heaps; files and storage;
           the registry; sockets and IP helper; security; process status;
           tool help; debugging), then every other area A-Z; inside an area,
           header by header, the header's overview page first.
           display = "<page title>  [<area> · <header>.h]"
symbols.tsv  name<TAB>kind<TAB>path<TAB>1 from the UID: NF -> function, NS ->
           struct, NE -> enum, NC -> callback, NN -> interface, NL -> class,
           NI -> ioctl, NA -> header; "VirtualAlloc", "IFileDialog::Show".
           Line 1: the viewer drops the front matter, so the page's h1 is its
           first line.

A header no area lists is filed under the area its pages name most often
(front matter tech.root), else "Other headers".
"""
import collections
import json
import os
import re
import sys
import tempfile

# area keys (content/_<key>), the core ones first, in this order
CORE = ["processthreadsapi", "base", "fs", "winprog", "winsock", "iphlp", "security",
        "psapi", "toolhelp", "debug"]
KIND = {"NF": "function", "NS": "struct", "NE": "enum", "NC": "callback", "NN": "interface",
        "NL": "class", "NI": "ioctl", "NA": "header", "NP": "property", "NB": "callback"}


def front(path, limit=4000):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(limit)
    except OSError:
        return {}
    if not head.startswith("---"):
        return {}
    out = {}
    for l in head.split("\n")[1:]:
        if l.strip() == "---":
            break
        m = re.match(r"([\w.-]+):\s*(.*)$", l)
        if m:
            v = m.group(2).strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            out[m.group(1)] = v
    return out


def main(clone):
    content = os.path.join(clone, "sdk-api-src", "content")
    if not os.path.isdir(content):
        sys.stderr.write("winsdk_index: no %s\n" % content)
        return 1
    # areas
    area_title, area_headers = {}, {}
    for d in os.listdir(content):
        if not d.startswith("_") or not os.path.isdir(os.path.join(content, d)):
            continue
        key = d[1:].lower()
        fm = front(os.path.join(content, d, "index.md"))
        area_title[key] = fm.get("title") or d[1:]
        hs = []
        try:
            with open(os.path.join(content, d, "config.json"), encoding="utf-8") as fh:
                hs = [h[:-2].lower() for h in json.load(fh).get("headers", []) if h.endswith(".h")]
        except (OSError, ValueError):
            pass
        area_headers[key] = hs
    rank = {k: i for i, k in enumerate(CORE)}

    def area_order(k):
        return (rank.get(k, len(CORE)), area_title.get(k, k).lower())

    header_areas = collections.defaultdict(list)
    for k, hs in area_headers.items():
        for h in hs:
            header_areas[h].append(k)
    # pages
    pages = collections.defaultdict(list)   # header -> [(title, rel, uid, tech)]
    for h in sorted(os.listdir(content)):
        hd = os.path.join(content, h)
        if h.startswith("_") or not os.path.isdir(hd):
            continue
        for fn in sorted(os.listdir(hd)):
            if not fn.endswith(".md"):
                continue
            fm = front(os.path.join(hd, fn))
            rel = "sdk-api-src/content/%s/%s" % (h, fn)
            pages[h].append((fm.get("title") or fn[:-3], rel, fm.get("UID", ""),
                             (fm.get("tech.root") or "").lower()))
    header_area = {}
    for h, ps in pages.items():
        cands = header_areas.get(h.lower())
        if cands:
            header_area[h] = min(cands, key=area_order)
            continue
        tc = collections.Counter(t for _t, _r, _u, t in ps if t and t in area_title)
        header_area[h] = tc.most_common(1)[0][0] if tc else "~other"
    area_title["~other"] = "Other headers"
    rows, syms = [], []
    for h in sorted(pages, key=lambda h: (area_order(header_area[h]), h.lower())):
        a = area_title[header_area[h]]
        ps = sorted(pages[h], key=lambda p: (not p[1].endswith("/index.md"), p[0].lower()))
        for title, rel, uid, _t in ps:
            rows.append("%s  [%s · %s.h]\t%s\n" % (title.replace("\t", " "), a, h, rel))
            m = re.match(r"([A-Z]{2}):(.+)$", uid)
            if m and m.group(1) != "NA":
                name = m.group(2)
                if name.lower().startswith(h.lower() + "."):
                    name = name[len(h) + 1:]
                if m.group(1) in ("NF", "NP") and "." in name:
                    name = name.replace(".", "::", 1)       # an interface method
                syms.append("%s\t%s\t%s\t1\n" % (name, KIND.get(m.group(1), m.group(1).lower()), rel))
    for name, data in (("menu.tsv", rows), ("symbols.tsv", syms)):
        fd, tmp = tempfile.mkstemp(dir=clone, prefix="." + name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.writelines(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, os.path.join(clone, name))
    sys.stderr.write("winsdk_index: %d pages in %d areas, %d symbols\n" % (
        len(rows), len(set(header_area.values())), len(syms)))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.stderr.write(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
