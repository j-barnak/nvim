#!/usr/bin/env python3
"""The systemd manual pages (freedesktop.org/software/systemd/man/latest/)
inside the frozen `systemd` set, and the set's symbol index of every
directive systemd.directives(7) lists.

    systemd_man_idx.py index
        Rewrites Resources/docs/systemd/index.tsv: the manual pages first,
        one category per manual section, from the site's own systemd.index
        (titles "systemd.service(5) — Service unit configuration"), then the
        set's systemd.io rows as they were (every row whose URL is not under
        the man/latest/ prefix is kept in its place and order). Sections 1,
        5, 7 and 8 come whole; of section 3 (the libsystemd C API, 887 page
        names) only the pages systemd.directives points a directive at, and
        an alias page (the site publishes sd_bus_open_user.html as a byte
        copy of sd_bus_default.html) only once, under its first name. Then
        build the pages: `docsbuild.py --delay 1 set systemd` (recipe row
        `div.refentry  sdman,anc,abs`).

    systemd_man_idx.py symbols
        Resources/docs/systemd/symbols.tsv (name<TAB>kind<TAB>url<TAB>line)
        from systemd.directives: every entry (Restart=, ExecStart=,
        systemd.unit=, $LISTEN_FDS, SD_BUS_..., %i, /etc/crypttab, ...) once
        per page that documents it, at the line of that page's anchor (the
        `anc` opt; else 1). Kind "systemd:<group>" after the directives
        page's section ("systemd:unit", "systemd:kernel-command-line",
        "systemd:environment", "systemd:network", "systemd:option", ...).
        An entry is kept only when its name is written on that page (the
        search audit's rule). The HTML comes from docsbuild's cache.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import collections
import hashlib
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

BASE = "https://www.freedesktop.org/software/systemd/man/latest/"
SET = "systemd"
CATS = [("5", "Man: unit and configuration files (5)"),
        ("1", "Man: commands (1)"),
        ("8", "Man: services, generators and tools (8)"),
        ("7", "Man: concepts, directives index and syntax (7)"),
        ("3", "Man: libsystemd C API (3)")]


def soup(url):
    from bs4 import BeautifulSoup
    return BeautifulSoup(d.decode(d.fetch(url, delay=1.0)[0]), "lxml")


def body_key(url):
    """Two alias pages are the same document: compare without the <title>."""
    h = d.decode(d.fetch(url, delay=1.0)[0])
    return hashlib.sha256(re.sub(r"<title>.*?</title>", "", h, flags=re.S).encode()).hexdigest()


def directive_pages():
    s = soup(BASE + "systemd.directives.html")
    out = set()
    for a in s.select("dd a[href]"):
        if "://" not in a["href"]:
            out.add(urllib.parse.urljoin(BASE, a["href"].split("#")[0]))
    return out


def man_rows():
    """[(section, title, url)] in systemd.index order, one row per page."""
    s = soup(BASE + "index.html")
    rows, seen = [], set()
    for a in s.select("div.refsect1 p > a[href]"):
        url = urllib.parse.urljoin(BASE, a["href"].split("#")[0])
        if url in seen:
            continue
        seen.add(url)
        name = " ".join(a.get_text().split())
        m = re.search(r"\((\w+)\)$", name)
        sec = m.group(1) if m else "7"
        desc = ""
        t = a.next_sibling
        while t is not None and getattr(t, "name", None) != "br":
            desc += t.get_text() if hasattr(t, "get_text") else str(t)
            t = t.next_sibling
        desc = " ".join(desc.split()).lstrip("—- ").strip()
        rows.append((sec, name + (" — " + desc if desc else ""), url))
    return rows


def canonical_map(rows):
    """{url: canonical url} for the section 3 pages kept (aliases merged)."""
    want = directive_pages()
    by_key, out = {}, {}
    for sec, _t, url in rows:
        if sec != "3" or url not in want:
            continue
        k = body_key(url)
        out[url] = by_key.setdefault(k, url)
    return out


def index_cmd():
    rows = man_rows()
    canon = canonical_map(rows)
    by_sec = collections.defaultdict(list)
    for sec, title, url in rows:
        if sec == "3":
            if canon.get(url) != url:
                continue
        by_sec[sec].append((title, url))
    out = []
    for sec, cat in CATS:
        for title, url in by_sec.get(sec, []):
            out.append("%s\t%s\t%s\n" % (cat, title.replace("\t", " "), url))
    idx = os.path.join(d.DOCS, SET, "index.tsv")
    keep = [l for l in (d.read_text(idx, "") or "").splitlines(True)
            if l.strip() and not l.rstrip("\n").split("\t")[-1].startswith(BASE)]
    d.write_atomic(idx, "".join(out + keep))
    print("%s: %d manual pages + %d other rows" % (SET, len(out), len(keep)))


def _group(title):
    t = title.replace("¶", "").lower()
    t = re.sub(r"\(\d\)", "", t)
    t = re.sub(r"\b(directives|options|variables|fields)\b", "", t)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return {"unit": "unit", "on-the-kernel-command-line": "kernel-command-line",
            "environment": "environment", "command-line": "option",
            "program-configuration": "config", "miscellaneous-and": "misc",
            "etc-crypttab-etc-veritytab-and-etc-fstab": "crypttab",
            "systemd-nspawn": "nspawn", "home-area-user-account": "homed",
            "pam-configuration": "pam", "dns-resource-record-types": "dns-rr-type",
            "smbios-type-11": "smbios", "files-and-directories": "file",
            "constants": "constant", "specifiers": "specifier",
            "d-bus-interfaces": "dbus-interface", "d-bus-methods": "dbus-method",
            "d-bus-properties": "dbus-property", "d-bus-signals": "dbus-signal",
            "system-credentials": "credential", "journal": "journal-field"}.get(t, t or "directive")


_LINES = {}


def term_line(url, name):
    if url not in _LINES:
        t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt")) or ""
        _LINES[url] = t.split("\n")
    code = None
    for i, l in enumerate(_LINES[url], 1):
        if "`" + name in l.replace("\\", ""):
            if l.endswith("  ") and not l.startswith(" "):
                return i
            if code is None:
                code = i
    return code


def symbols_cmd():
    s = soup(BASE + "systemd.directives.html")
    rows = d.set_urls(SET)
    pages = {u for _t, u in rows}
    lib = [l.rstrip("\n").split("\t")[-1] for l in
           (d.read_text(os.path.join(d.DOCS, SET, "index.tsv"), "") or "").splitlines()
           if l.startswith(CATS[-1][1] + "\t")]
    want = directive_pages()
    canon = {}
    for sec, _t, url in man_rows():
        if url not in pages and sec == "3" and url in want:
            canon[url] = None
    # alias pages -> the page kept in the index
    if canon:
        keys = {body_key(u): u for u in lib}
        for u in list(canon):
            canon[u] = keys.get(body_key(u))
    texts = {}

    def text(url):
        if url not in texts:
            t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
            texts[url] = None if t is None else re.sub(r"\\(.)", r"\1", t)
        return texts[url]

    out, seen = [], set()
    for sect in s.select("div.refsect1"):
        h = sect.find("h2")
        if h is None:
            continue
        kind = "systemd:" + _group(h.get_text(" ", strip=True))
        if kind == "systemd:colophon":
            continue
        for dt in sect.select("dt"):
            name = " ".join(dt.select_one("span.term").get_text().split()) if dt.select_one("span.term") \
                else " ".join(dt.get_text().replace("¶", "").split())
            dd = dt.find_next_sibling("dd")
            if not name or dd is None:
                continue
            for a in dd.select("a[href]"):
                if "://" in a["href"]:
                    continue
                target = urllib.parse.urljoin(BASE, a["href"])
                page, _, frag = target.partition("#")
                if page not in pages:
                    page = canon.get(page) or page
                if page not in pages:
                    continue
                t = text(page)
                if t is None:
                    continue
                # The entry as the page writes it: the specifiers are listed
                # quoted ('"%i"'); an entry with a placeholder in it
                # ("ATTR{filename}", "--boot[=[ID]...]", "-dPATH") is written
                # with markup between its parts, so its anchor's own name
                # ("ATTR", "--boot", "-d") is what can be searched for.
                cands = [name, name.strip('"')]
                if frag:
                    cands.append(urllib.parse.unquote(frag).rstrip("{[:.=,"))
                nm = next((c for c in cands if c and len(c) > 1 and c in t), None)
                if nm is None:
                    continue
                line = d.anc_lookup(d._anc(page), urllib.parse.unquote(frag)) if frag else None
                if not line:
                    # A term sharing its <dt> with others ("Before=, After=")
                    # has no id of its own: the term line (a definition
                    # list term ends in a hard break) that names it.
                    line = term_line(page, nm)
                if (nm, page) in seen:
                    continue
                seen.add((nm, page))
                out.append((nm, kind, page, line or 1))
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
