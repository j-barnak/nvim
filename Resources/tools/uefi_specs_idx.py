#!/usr/bin/env python3
"""Index and symbol index of the frozen `uefi-specs` set: the UEFI Forum's
HTML specifications on uefi.org/specs (Sphinx builds), each at its newest
published version: UEFI 2.11, Platform Initialization (PI) 1.10 and ACPI 6.6.

    uefi_specs_idx.py index
        Resources/docs/uefi-specs/index.tsv, category<TAB>title<TAB>url: one
        row per chapter page, in the order of each spec's own table of
        contents (its index.html toctree), titled by the page's title in
        the spec's inventory; categories "UEFI 2.11", "PI 1.10 — Volume I"
        ... "PI 1.10 — Volume V" (a PI page's volume is its V<n>_ prefix),
        "ACPI 6.6". The "List of Figures" / "List of Tables" pages (tables
        of contents) have no row. Then `docsbuild.py --delay 1 set
        uefi-specs` (recipe `div[itemprop=articleBody]  sphinx=c,anc,abs`).

    uefi_specs_idx.py symbols
        Resources/docs/uefi-specs/symbols.tsv from the built pages:
          uefi:interface  a section heading that names an interface member
                          or a protocol / structure ("7.2.1.
                          EFI_BOOT_SERVICES.AllocatePages()" ->
                          EFI_BOOT_SERVICES.AllocatePages; "EFI_PEI_SERVICES")
          uefi:constant   every #define NAME in a C listing
          uefi:type       every typedef'd name in a C listing ("} EFI_TIME;",
                          "typedef UINT64 EFI_PHYSICAL_ADDRESS;")
          acpi:table      an ACPI table or structure heading's signature
                          acronym ("5.2.9. Fixed ACPI Description Table (FADT)"
                          -> FADT)
          acpi:asl        an ASL operator / term heading of the ASL reference
                          ("19.6.3. Acquire (Acquire a Mutex)" -> Acquire)
        each at its line (the heading, or the listing line).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "uefi-specs"
SPECS = [("UEFI 2.11", "https://uefi.org/specs/UEFI/2.11/"),
         ("PI 1.10", "https://uefi.org/specs/PI/1.10/"),
         ("ACPI 6.6", "https://uefi.org/specs/ACPI/6.6/")]
ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V"}


def titles(base):
    raw = d.fetch(base + "objects.inv", delay=1.0)[0]
    return {urllib.parse.urljoin(base, u): disp for _n, k, u, disp in d.read_inventory(raw)
            if k == "std:doc"}


def toc(base):
    from bs4 import BeautifulSoup
    s = BeautifulSoup(d.decode(d.fetch(base + "index.html", delay=1.0)[0]), "lxml")
    out, seen = [], set()
    for a in s.select("div.toctree-wrapper a.reference.internal[href], "
                      "div[role=navigation] a.reference.internal[href]"):
        href = a["href"]
        if "#" in href:
            continue
        url = urllib.parse.urljoin(base + "index.html", href)
        if url not in seen and url.startswith(base):
            seen.add(url)
            out.append(url)
    return out


def index_cmd():
    rows = []
    for name, base in SPECS:
        tt = titles(base)
        order = toc(base)
        # pages the toctree does not reach, in docname order, after it
        order += sorted(u for u in tt if u not in order and not u.endswith("/index.html"))
        for url in order:
            rel = url[len(base):]
            if re.search(r"List_of_(Figures|Tables)", rel) or rel == "index.html":
                continue
            title = tt.get(url) or rel
            if title in ("<no title>", "-"):
                title = re.sub(r"[_/]", " ", rel[:-5])
            cat = name
            m = re.search(r"(?:^|/)V(\d)_", rel)
            if name.startswith("PI") and m:
                cat = "%s — Volume %s" % (name, ROMAN.get(m.group(1), m.group(1)))
            elif name.startswith("PI"):
                cat = name + " — Front matter"
            rows.append((cat, title, url))
    # categories in first-seen order would interleave PI front matter; group
    order = []
    for c, _t, _u in rows:
        if c not in order:
            order.append(c)
    rows.sort(key=lambda r: order.index(r[0]))
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"),
                   "".join("%s\t%s\t%s\n" % (c, t.replace("\t", " "), u) for c, t, u in rows))
    print("%s: %d pages" % (SET, len(rows)))


HEAD = re.compile(r"^(#{1,6}) (?:[A-Z]?\d+(?:\.\d+)*\.? )?(.+?)\s*$")
IFACE = re.compile(r"^((?:EFI|PEI|DXE|MM|SMM|EFI_PEI|PCD|TCG|ACPI|SMBIOS)[A-Z0-9_]*(?:\.[A-Za-z_]\w*)?)(?:\(\))?$")
ACRONYM = re.compile(r"\(([A-Z][A-Z0-9]{2,5})\)$")
DEFINE = re.compile(r"^\s*#define\s+([A-Z_][A-Z0-9_]{2,})\b")
TYPEDEF_END = re.compile(r"^\s*\}\s*([A-Z_][A-Z0-9_]{2,})\s*;")
TYPEDEF_ONE = re.compile(r"^\s*typedef\s+[^;(]*?\b([A-Z_][A-Z0-9_]{2,})\s*;")


def symbols_cmd():
    out, seen = [], set()

    def add(nm, kind, url, i):
        if (nm, url) not in seen:
            seen.add((nm, url))
            out.append((nm, kind, url, i))

    for l in (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines():
        c = l.split("\t")
        if len(c) != 3:
            continue
        cat, _title, url = c
        t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
        if t is None:
            continue
        asl = "/ACPI/" in url and "ASL_Reference" in url
        fence = False
        for i, line in enumerate(t.split("\n"), 1):
            if line.startswith("```"):
                fence = not fence
                continue
            if fence:
                m = DEFINE.match(line)
                if m:
                    add(m.group(1), "uefi:constant", url, i)
                    continue
                m = TYPEDEF_END.match(line) or TYPEDEF_ONE.match(line)
                if m:
                    add(m.group(1), "uefi:type", url, i)
                continue
            m = HEAD.match(line)
            if not m:
                continue
            text = re.sub(r"\\(.)", r"\1", m.group(2)).strip("` ")
            mi = IFACE.match(text)
            if mi:
                add(mi.group(1), "uefi:interface", url, i)
                continue
            if "/ACPI/" in url:
                ma = ACRONYM.search(text)
                if ma:
                    add(ma.group(1), "acpi:table", url, i)
                    continue
                if asl:
                    mo = re.match(r"([A-Z][A-Za-z0-9]+) \(", text)
                    if mo and len(m.group(1)) >= 3:
                        add(mo.group(1), "acpi:asl", url, i)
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
