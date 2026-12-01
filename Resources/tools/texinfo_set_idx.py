#!/usr/bin/env python3
"""Index and symbol index of a frozen Texinfo (makeinfo --html, split by node)
manual: the GNU ld/as/binutils/gprof manuals on sourceware.org, the GCC
manuals on gcc.gnu.org.

    texinfo_set_idx.py index SET BASE_URL
        Resources/docs/SET/index.tsv from the manual's own Table of Contents
        (index.html): one row per node page, in reading order, titled by its
        place in the contents ("Linker Scripts / SECTIONS Command / Output
        Section Address", section numbers dropped, like the glibc set). A
        contents entry that points INTO a page (#fragment: a subsection
        makeinfo kept on its parent's page) is not a row of its own; its
        title is searchable on that page anyway. Then build the pages with
        `docsbuild.py --delay 0.5 set SET` (recipe: `texinfo,anc,abs`).

    texinfo_set_idx.py symbols SET
        Resources/docs/SET/symbols.tsv (name<TAB>kind<TAB>url<TAB>line) from
        the manual's index nodes (rows whose title ends in "Index"): every
        entry ("LOADADDR(section)", ".pushsection directive", "-flto") names
        the page and anchor it indexes; the line comes from that page's .anc
        (docsbuild's `anc` opt), else 1. Kind: "<set>:<index>", e.g.
        "gcc:option", "ld:index". The node HTML is read from docsbuild's
        cache (no request when the set was just built).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import html as htmlmod
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402


def toc_rows(base, refresh=False):
    from bs4 import BeautifulSoup
    if not base.endswith("/"):
        base += "/"
    soup = BeautifulSoup(d.decode(d.fetch(base + "index.html", refresh=refresh, delay=1.0)[0]), "lxml")
    box = soup.select_one("div.contents") or soup.select_one("div.region-contents")
    if box is None:
        raise SystemExit("no Table of Contents on " + base)
    rows, seen = [], set()

    def walk(ul, trail):
        for li in ul.find_all("li", recursive=False):
            a = li.find("a", href=True)
            if a is None:
                continue
            title = re.sub(r"^(?:Appendix [A-Z]\s+|[0-9]+(?:\.[0-9]+)*\.?\s+|[A-Z]\.[0-9]+(?:\.[0-9]+)*\.?\s+)", "",
                           a.get_text(" ", strip=True))
            title = re.sub(r"\s+", " ", title)
            here = trail + [title]
            href = a["href"]
            if "#" not in href:
                url = urllib.parse.urljoin(base, href)
                if url not in seen:
                    seen.add(url)
                    rows.append((" / ".join(here), url))
            sub = li.find("ul", recursive=False)
            if sub is not None:
                walk(sub, here)

    top = box.find("ul")
    if top is not None:
        walk(top, [])
    return rows


def index_cmd(name, base):
    rows = toc_rows(base)
    out = os.path.join(d.DOCS, name)
    os.makedirs(out, exist_ok=True)
    d.write_atomic(os.path.join(out, "index.tsv"), "".join("%s\t%s\n" % r for r in rows))
    print("%s: %d rows" % (name, len(rows)))


def _kind(name, title):
    t = title.split(" / ")[-1].lower()
    t = re.sub(r"\bindex\b", "", t).strip()
    t = re.sub(r"^(gnu|gcc|ld|as|binutils|gprof|cpp)\b", "", t).strip()
    t = {"": "index", "concept": "index", "concept and symbol": "index",
         "options": "option"}.get(t, t)
    return "%s:%s" % (name, re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "index")


_TEXT = {}


def page_text(url):
    """The built page's text, markdown escapes removed (None when the page
    is not built)."""
    if url not in _TEXT:
        t = d.read_text(os.path.join(d.WEBCACHE, d.sha(url) + ".txt"))
        _TEXT[url] = None if t is None else re.sub(r"\\(.)", r"\1", t)
    return _TEXT[url]


def symbols_cmd(name):
    from bs4 import BeautifulSoup
    rows = d.set_urls(name)
    pages = {u for _t, u in rows}
    out, seen = [], set()
    for title, url in rows:
        if not re.search(r"\bIndex$", title):
            continue
        kind = _kind(name, title)
        soup = BeautifulSoup(d.decode(d.fetch(url, delay=1.0)[0]), "lxml")
        # makeinfo 7: <td class="printindex-index-entry"><a href="Page.html#index-x">entry</a>
        cells = soup.select("td.printindex-index-entry a[href], td[valign=top] > a[href]")
        for a in cells:
            entry = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            entry = entry.rstrip(":").strip()
            if not entry:
                continue
            target = urllib.parse.urljoin(url, a["href"])
            page, _, frag = target.partition("#")
            if page not in pages:
                continue
            line = d.anc_lookup(d._anc(page), frag) if frag else 1
            # "LOADADDR( section )" is written LOADADDR(section) on the page;
            # an option index entry drops the dash the page writes ("flto")
            entry = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", entry))
            if kind.endswith(":option") and re.match(r"^[A-Za-z]", entry):
                entry = "-" + entry
            # a symbol must be findable on its page (the search audit's rule):
            # concept phrases ("padding the location counter ...") and
            # generated negative forms (-fno-x of a -fx entry) are not
            text = page_text(page)
            if text is None:
                continue
            # the as manual indexes ".pushsection" as "pushsection directive":
            # the row is the name as it is typed
            m = re.fullmatch(r"([A-Za-z_][\w.]*) directive", entry)
            names = ["." + m.group(1)] if m else [entry]
            for nm in names:
                nm = htmlmod.unescape(nm)
                if nm not in text or (nm, page, line) in seen:
                    continue
                seen.add((nm, page, line))
                out.append((nm, kind, page, line or 1))

    path = os.path.join(d.DOCS, name, "symbols.tsv")
    if out:
        d.write_atomic(path, d.symbols_text(out))
    print("%s: %d symbols" % (name, len(out)))


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "index":
        index_cmd(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 3 and sys.argv[1] == "symbols":
        for n in sys.argv[2:]:
            symbols_cmd(n)
    else:
        sys.exit(__doc__)
