#!/usr/bin/env python3
"""Index and symbol index of the frozen `ansible-modules` set: every page of
the ansible.builtin, ansible.posix and community.general collections in the
Ansible Collections reference (docs.ansible.com/projects/ansible/latest/
collections/...): modules, every plugin type, the collection guides and the
collection index pages. The rest of the 200-odd collections stay the
on-demand `ansible-collections` web set (ansible_collections_idx.py).

    ansible_modules_idx.py index
        Resources/docs/ansible-modules/index.tsv, category<TAB>title<TAB>url,
        from the site's own Sphinx inventory (objects.inv, std:doc rows
        under collections/<ns>/<coll>/). Category "<collection> — <type>"
        (ansible.builtin — modules, ... — lookup plugins, ... — guides);
        title the page's display title ("ansible.builtin.copy module – Copy
        files to remote locations"), sorted by it within a category; each
        collection's index page opens its list. Then: `docsbuild.py
        --delay 1 set ansible-modules` (recipe `div[itemprop=articleBody]
        antsibull,sphinx,anc,abs`).

    ansible_modules_idx.py symbols
        Resources/docs/ansible-modules/symbols.tsv: every module and plugin
        by its fully qualified name (ansible.builtin.copy) and by its short
        name (copy), kind "ansible:<type>" (ansible:module, ansible:lookup,
        ansible:filter, ...), at line 1 of its page. Names come from the
        index titles; a name not written on its page is left out.
"""
import os
import re
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "ansible-modules"
BASE = "https://docs.ansible.com/projects/ansible/latest/"
COLLS = ["ansible/builtin", "ansible/posix", "community/general"]
TYPES = ["module", "become", "cache", "callback", "cliconf", "connection", "filter",
         "httpapi", "inventory", "lookup", "netconf", "shell", "strategy", "test",
         "vars", "keyword", "role"]


def inventory():
    raw = d.fetch(BASE + "objects.inv", delay=1.0)[0]
    p = 0
    for _ in range(4):
        p = raw.index(b"\n", p) + 1
    for line in zlib.decompress(raw[p:]).decode("utf-8", "replace").splitlines():
        parts = line.split(" ", 4)
        if len(parts) == 5:
            yield parts


def kind_of(name):
    leaf = name.rsplit("/", 1)[-1]
    if leaf == "index":
        return None
    if "/docsite/" in name or "/" not in name:
        return "guide"
    m = re.search(r"_(%s)$" % "|".join(TYPES), leaf)
    return m.group(1) if m else "guide"


def index_cmd():
    groups = {}
    tops = {}
    for name, role, _p, uri, disp in inventory():
        if role != "std:doc":
            continue
        coll = next((c for c in COLLS if name.startswith("collections/" + c + "/")), None)
        if not coll:
            continue
        uri = uri.replace("$", name) if uri.endswith("$") else uri
        url = BASE + uri
        dotted = coll.replace("/", ".")
        k = kind_of(name)
        if k is None:
            tops[dotted] = (dotted + " — collection index", url)
            continue
        disp = name.rsplit("/", 1)[-1] if disp in ("-", "") else disp
        # a short description with an RST role the site prints literally
        # (":func:`sorted`"): the name as Sphinx would render it
        disp = re.sub(r":(?:py:)?(func|meth):`~?([^`]+?)`", r"\2()", disp)
        disp = re.sub(r":(?:py:)?[a-z]+:`~?([^`]+?)`", r"\1", disp)
        disp = re.sub(r":(?:py:)?[a-z]+:`~?([^`]*?)\.?$", r"\1.", disp)  # cut off by the inventory
        label = "modules" if k == "module" else ("guides" if k == "guide" else k + " plugins")
        groups.setdefault((dotted, label), []).append((disp, url))
    out = []
    for coll in COLLS:
        dotted = coll.replace("/", ".")
        labels = sorted({l for c, l in groups if c == dotted},
                        key=lambda l: (l != "modules", l == "guides", l))
        if dotted in tops:
            out.append("%s — index\t%s\t%s\n" % (dotted, tops[dotted][0], tops[dotted][1]))
        for l in labels:
            for disp, url in sorted(groups[(dotted, l)], key=lambda r: r[0].lower()):
                out.append("%s — %s\t%s\t%s\n" % (dotted, l, disp.replace("\t", " "), url))
    dd = os.path.join(d.DOCS, SET)
    os.makedirs(dd, exist_ok=True)
    d.write_atomic(os.path.join(dd, "index.tsv"), "".join(out))
    print("%s: %d pages" % (SET, len(out)))


def symbols_cmd():
    out, seen = [], set()
    for l in (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines():
        c = l.split("\t")
        if len(c) != 3:
            continue
        m = re.match(r"((?:[a-z0-9_]+\.){2}[A-Za-z0-9_]+) (\w+)\b", c[1])
        if not m or m.group(2) not in TYPES:
            continue
        t = d.read_text(os.path.join(d.WEBCACHE, d.sha(c[2]) + ".txt"))
        if t is None:
            continue
        t = re.sub(r"\\(.)", r"\1", t)
        fq = m.group(1)
        for nm in (fq, fq.rsplit(".", 1)[1]):
            if nm in t and (nm, c[2]) not in seen:
                seen.add((nm, c[2]))
                out.append((nm, "ansible:" + m.group(2), c[2], 1))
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
