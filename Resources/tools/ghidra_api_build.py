#!/usr/bin/env python3
"""Ghidra's Java API reference (the release's javadoc) as a :Docs set.

    <data>/ghidra/<tag>/api/<package path>/<Class>.md   one page per class
    <data>/ghidra/<tag>/api/<package path>/package.md   one page per package
    <data>/ghidra/<tag>/api/<page>.anc                  heading ids, line
    <data>/ghidra/<tag>/api/index.tsv                   section<TAB>title<TAB>path
    <data>/ghidra/<tag>/api/symbols.tsv                 name<TAB>kind<TAB>path<TAB>line
    <data>/ghidra/<tag>/api/source.txt

    ghidra_api_build.py TAG [TAG ...] [--dest DIR] [--force]

The javadoc is not in the git tree (the build generates it); each release
ships it as docs/GhidraAPI_javadoc.zip INSIDE the 450-600 MB release zip on
GitHub. Only that member is fetched: the release zip is read over HTTP range
requests (its central directory at the end, then the member's own bytes),
about 30-40 MB instead of the whole archive. The member is kept in the HTML
cache (<htmlcache>/ghidra-javadoc/<tag>/GhidraAPI_javadoc.zip, its own
directory) and read straight from the zip, never unpacked to disk.

Pages (ruling 12): the class's declaration as an h1 code span, then its
description, then one section per member group (Fields, Enum constants,
Constructors, Methods, ...) with every member's whole signature as an h3 code
span carrying the member's javadoc id (.anc), its description, parameters,
return value, exceptions and overrides as lists. A summary list of the
methods sits at the top. symbols.tsv: every package, class (simple and fully
qualified name), and every field, enum constant, constructor and method as
Class.member, pointing at its heading line.

The set is built under docsbuild's staging root (docs-stage/ghidra/<tag>), checked (no page is empty,
docs_lint MUST_BE_ZERO categories are zero, every symbol line holds its
name) and swapped in by rename; a failed check keeps the old set.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import argparse
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402  (paths, write_atomic, UA)

REPO = "https://github.com/NationalSecurityAgency/ghidra"
API = "https://api.github.com/repos/NationalSecurityAgency/ghidra/releases/tags/"
MEMBER_RE = re.compile(r"(^|/)docs/GhidraAPI_javadoc\.zip$")


# ── fetching only the javadoc member out of the release zip ────────────────
class RangeFile(io.RawIOBase):
    """A read-only, seekable view of a remote file over HTTP Range requests,
    with a read-ahead buffer (zipfile reads in small pieces)."""

    AHEAD = 4 << 20

    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0
        self.buf_start, self.buf = 0, b""
        self.fetched = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def _get(self, start, end):
        for attempt in range(5):
            try:
                req = urllib.request.Request(self.url, headers={"User-Agent": d.UA, "Range": "bytes=%d-%d" % (start, end)})
                with urllib.request.urlopen(req, timeout=120) as r:
                    if r.status != 206:
                        raise OSError("server ignored the Range request (HTTP %d)" % r.status)
                    data = r.read()
                if len(data) != end - start + 1:
                    raise OSError("short range read")
                self.fetched += len(data)
                return data
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(2 * (attempt + 1))

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b""
        if not (self.buf_start <= self.pos and self.pos + n <= self.buf_start + len(self.buf)):
            end = min(self.size, self.pos + max(n, self.AHEAD)) - 1
            self.buf_start, self.buf = self.pos, self._get(self.pos, end)
        o = self.pos - self.buf_start
        out = self.buf[o:o + n]
        self.pos += len(out)
        return out

    def readinto(self, b):
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def release_asset(tag):
    req = urllib.request.Request(API + tag, headers={"User-Agent": d.UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        rel = json.load(r)
    for a in rel.get("assets", []):
        if a["name"].endswith(".zip") and "PUBLIC" in a["name"]:
            return a["browser_download_url"], int(a["size"])
    raise SystemExit("%s: no release zip among the assets" % tag)


def fetch_javadoc(tag, out=None):
    """Path of the release's GhidraAPI_javadoc.zip, fetched on first use.
    Reads only what it needs: the central directory (zipfile parses it over
    exact-size range reads), then the member's local header (30 bytes, plus
    its name and extra field) and exactly its compressed bytes, inflated
    here and checked against the CRC the directory records."""
    import zlib
    cdir = os.path.join(d.HTMLCACHE, "ghidra-javadoc", tag)
    out = out or os.path.join(cdir, "GhidraAPI_javadoc.zip")
    if os.path.exists(out):
        return out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    url, size = release_asset(tag)
    t0 = time.time()
    rf = RangeFile(url, size)
    rf.AHEAD = 1 << 20                         # the directory: read in 1 MB pieces
    with zipfile.ZipFile(io.BufferedReader(rf, buffer_size=1 << 16)) as z:
        names = [n for n in z.namelist() if MEMBER_RE.search(n)]
        if not names:
            raise SystemExit("%s: the release zip has no docs/GhidraAPI_javadoc.zip" % tag)
        info = z.getinfo(names[0])
    hdr = rf._get(info.header_offset, info.header_offset + 29)
    if hdr[:4] != b"PK\x03\x04":
        raise SystemExit("%s: bad local header" % tag)
    nlen, xlen = int.from_bytes(hdr[26:28], "little"), int.from_bytes(hdr[28:30], "little")
    start = info.header_offset + 30 + nlen + xlen
    data = rf._get(start, start + info.compress_size - 1) if info.compress_size else b""
    if info.compress_type == zipfile.ZIP_DEFLATED:
        data = zlib.decompress(data, -15)
    elif info.compress_type != zipfile.ZIP_STORED:
        raise SystemExit("%s: unsupported compression %d" % (tag, info.compress_type))
    if zlib.crc32(data) != info.CRC or len(data) != info.file_size:
        raise SystemExit("%s: CRC/size mismatch in the fetched member" % tag)
    tmp = out + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, out)
    log("%s: GhidraAPI_javadoc.zip %.1f MB (%.1f MB compressed), %.1f MB read of the %.0f MB release zip, %.0f s"
        % (tag, len(data) / 1e6, info.compress_size / 1e6, rf.fetched / 1e6, size / 1e6, time.time() - t0))
    return out


# ── javadoc HTML -> plain, generator-neutral HTML -> docsbuild.convert ──────
def _bs(text):
    import bs4
    return bs4.BeautifulSoup(text, "lxml")


def _flat(el):
    """An element's text on one line (signatures wrap their parameters)."""
    return re.sub(r"\s+", " ", el.get_text().replace("\xa0", " ")).strip()


def _fix_links(el, rel, pages):
    """Javadoc's links as the set's: X.html -> X.md (relative, as written),
    in-page fragments kept, the JDK's external links kept absolute, links to
    pages the set does not carry (index-all, constant-values) unwrapped."""
    base = os.path.dirname(rel)
    for a in el.find_all("a"):
        href = a.get("href")
        member = "member-name-link" in (a.get("class") or [])
        a.attrs = {k: v for k, v in a.attrs.items() if k == "href"}
        if member:
            a["class"] = "member-name-link"
        if not href:
            a.unwrap()
            continue
        if re.match(r"[a-z]+:", href):
            continue
        path, _, frag = href.partition("#")
        if not path:
            continue
        target = os.path.normpath(os.path.join(base, path))
        if target.endswith(".html") and target[:-5] + ".md" in pages:
            a["href"] = path[:-5] + ".md" + ("#" + frag if frag else "")
        else:
            a.unwrap()


def _notes(dl, soup):
    """A javadoc <dl class="notes"> as labelled paragraphs and lists."""
    out = []
    label, items = None, []

    def flush():
        if label is None:
            return
        listy = label.rstrip(":") in ("Parameters", "Type Parameters", "Throws", "See Also",
                                      "All Implemented Interfaces", "All Superinterfaces",
                                      "Direct Known Subclasses", "All Known Implementing Classes",
                                      "All Known Subinterfaces", "Record Components")
        if listy and (len(items) > 1 or label.rstrip(":") in ("Parameters", "Throws", "Type Parameters")):
            out.append("<p><strong>%s</strong></p><ul>%s</ul>" % (html.escape(label), "".join("<li>%s</li>" % i for i in items)))
        else:
            out.append("<p><strong>%s</strong> %s</p>" % (html.escape(label), " ".join(items)))
    for ch in dl.find_all(["dt", "dd"], recursive=False):
        if ch.name == "dt":
            flush()
            label, items = _flat(ch), []
        else:
            ul = ch.find("ul", class_="tag-list") or ch.find("ul", class_="tag-list-long")
            if ul:
                items += [li.decode_contents().strip() for li in ul.find_all("li", recursive=False)]
            else:
                items.append(ch.decode_contents().strip())
    flush()
    return "\n".join(out)


def _block(sec):
    """The description and notes of a class or member section, as HTML."""
    out = []
    for el in sec.find_all(["div", "dl"], recursive=False):
        cls = el.get("class") or []
        if "deprecation-block" in cls:
            out.append("<blockquote><p>WARNING Deprecated</p>%s</blockquote>"
                       % "".join(str(x) for x in el.find_all("div", class_="deprecation-comment")))
        elif "block" in cls:
            out.append("<div>%s</div>" % el.decode_contents())
        elif el.name == "dl" and "notes" in cls:
            out.append(_notes(el, None))
        elif "horizontal-scroll" in cls:
            out.append(_block(el))
    return "\n".join(out)


KIND_OF_DETAILS = {
    "field-details": "java:field", "constructor-details": "java:constructor",
    "method-details": "java:method", "constant-details": "java:enumconstant",
    "member-details": "java:element", "record-component-details": "java:field",
}


def _type_kind(h1title):
    t = h1title.lower()
    for word, kind in (("annotation interface", "java:annotation"), ("enum", "java:enum"),
                       ("record", "java:record"), ("interface", "java:interface"),
                       ("exception", "java:class"), ("class", "java:class")):
        if t.startswith(word) or (" " + word + " ") in (" " + t + " "):
            return kind
    return "java:class"


def _cell(c):
    """One cell of a summary table: a member as its linked name plus the
    rest of its signature in code, a type as code, a description as text."""
    link = c.find("a", class_="member-name-link")
    if link is not None:
        name, full = _flat(link), _flat(c)
        rest = full[len(name):] if full.startswith(name) else ""
        # ONE code span, the whole signature linked: two touching spans
        # (`name``(params)`) show stray backticks once the viewer delinks
        return '<a href="%s"><code>%s</code></a>' % (
            html.escape(link.get("href", ""), quote=True), html.escape(name + rest))
    blk = c.find("div", class_="block")
    if blk is not None:
        inner = blk.decode_contents()
    elif "col-last" in (c.get("class") or []):
        inner = c.decode_contents()
    else:
        # a type: one code span (links between touching spans, `List``<`,
        # leave stray backticks once delinked); linked when it is one type
        flat = _flat(c)
        if not flat:
            return ""
        links = c.find_all("a")
        mods = flat[:-len(_flat(links[0]))].strip() if len(links) == 1 and flat.endswith(_flat(links[0])) else None
        if mods is not None:
            return '%s<a href="%s"><code>%s</code></a>' % (
                "<code>%s</code> " % html.escape(mods) if mods else "",
                html.escape(links[0].get("href", ""), quote=True), html.escape(_flat(links[0])))
        return "<code>%s</code>" % html.escape(flat)
    inner = re.sub(r"<wbr\s*/?>", "", inner)
    return re.sub(r"\s*\n\s*", " ", inner.replace("\xa0", " ")).strip()


def _summary_list(tbl):
    """A member summary table as a list, one member per item: its type,
    its linked name with the rest of its signature, and the first sentence
    of its description (a pipe table of these ran to 300+ columns)."""
    heads = tbl.find_all("div", class_="table-header", recursive=False)
    n = len(heads) or 1
    cells = [c for c in tbl.find_all("div", recursive=False) if "table-header" not in (c.get("class") or [])]
    items = []
    for i in range(0, len(cells), n):
        row = cells[i:i + n]
        bits = []
        for c in row[:-1] if n > 1 else row:
            x = _cell(c)
            if x:
                bits.append(x)
        desc = _cell(row[-1]) if n > 1 else ""
        desc = re.sub(r"</?(p|div)\b[^>]*>", " ", desc).strip()
        items.append("<li>%s%s</li>" % (" ".join(bits), (" — " + desc) if desc else ""))
    return "<ul>%s</ul>" % "".join(items)


def _code_lang(main):
    """Javadoc examples are Java: <pre> gets <code class="language-java">
    when it reads like code, else language-text."""
    for pre in main.find_all("pre"):
        code = pre.find("code")
        if code is None:
            code = main.new_tag("code") if hasattr(main, "new_tag") else None
            if code is None:
                continue
            code.extend(list(pre.contents))
            pre.clear()
            pre.append(code)
        if not code.get("class"):
            txt = code.get_text()
            code["class"] = "language-java" if re.search(r"[;{}]|\w\(.*\)", txt) else "language-text"


def _split_code(el):
    """A <code> holding several links (a type list, a generic type) becomes
    its links each in code and the text between them plain, so no link is
    lost (a code span cannot hold links)."""
    for code in list(el.find_all("code")):
        links = code.find_all("a")
        if len(links) < 2 and not (links and _flat(links[0]) != _flat(code)):
            continue
        new = []
        for ch in list(code.children):
            if getattr(ch, "name", None) == "a":
                t = _flat(ch)
                new.append('<a href="%s"><code>%s</code></a>' % (html.escape(ch.get("href", ""), quote=True), html.escape(t)))
            elif isinstance(ch, str):
                t = str(ch).replace("\xa0", " ")
                if re.search(r"\S", t) and t.strip() not in (",", ", "):
                    lead = " " if t[:1].isspace() else ""
                    trail = " " if t[-1:].isspace() else ""
                    new.append(lead + "<code>%s</code>" % html.escape(t.strip()) + trail)
                else:
                    new.append(html.escape(t))
            else:
                new.append("<code>%s</code>" % html.escape(_flat(ch)))
        frag = _bs("<div>%s</div>" % "".join(new)).find("div")
        code.replace_with(*list(frag.children))


def class_page(text, rel, pages):
    """(html, title, members, simple name, kind) of one class page.
    members: [(name, kind, id)] for every documented member."""
    soup = _bs(text)
    main = soup.find("main")
    h1 = main.find("h1")
    title = _flat(h1)                                # "Class FlatProgramAPI"
    pkg = rel.rsplit("/", 1)[0].replace("/", ".")
    simple = os.path.basename(rel)[:-5]              # "Function.FunctionUpdateType"
    kind = _type_kind(title)
    _fix_links(main, rel, pages)
    for dl in main.find_all("dl", class_="notes"):
        _split_code(dl)
    _code_lang(soup)
    parts = []
    desc = main.find("section", class_="class-description")
    sig = desc.find("div", class_="type-signature") if desc else None
    parts.append('<h1 id="class-description"><code>%s</code></h1>'
                 % html.escape(_flat(sig) if sig else title))
    parts.append('<p>%s in package <a href="package-summary.md">%s</a></p>' % (html.escape(title), html.escape(pkg)))
    # nested divs repeat their children's text: keep each level's own name
    chain = []
    for x in main.find_all("div", class_="inheritance"):
        own = "".join(c.get_text() if getattr(c, "name", None) == "a" else (c if isinstance(c, str) else "")
                      for c in x.children).strip()
        if own:
            chain.append(own)
    if len(chain) > 1:
        parts.append("<p><strong>Inheritance:</strong> %s</p>" % " → ".join(html.escape(c) for c in chain))
    if desc:
        for dl in desc.find_all("dl", class_="notes", recursive=False):
            parts.append(_notes(dl, soup))
        for el in desc.find_all("div", recursive=False):
            cls = el.get("class") or []
            if "horizontal-scroll" in cls:
                for ch in el.find_all(["div", "dl"], recursive=False):
                    c2 = ch.get("class") or []
                    if "type-signature" in c2:
                        continue
                    if "block" in c2:
                        parts.append("<div>%s</div>" % ch.decode_contents())
                    elif "deprecation-block" in c2:
                        parts.append("<blockquote><p>WARNING Deprecated</p>%s</blockquote>"
                                     % "".join(str(x) for x in ch.find_all("div", class_="deprecation-comment")))
                    elif ch.name == "dl":
                        parts.append(_notes(ch, soup))
            elif "block" in cls:
                parts.append("<div>%s</div>" % el.decode_contents())
    # summaries: one table per summary section, inherited members as lists
    summ = main.find("section", class_="summary")
    if summ:
        for sec in summ.find_all("section", recursive=True):
            h2 = sec.find("h2", recursive=False)
            if not h2:
                continue
            parts.append("<h2>%s</h2>" % html.escape(_flat(h2)))
            for tbl in sec.find_all("div", class_="summary-table"):
                parts.append(_summary_list(tbl))
            for inh_div in sec.find_all("div", class_="inherited-list"):
                h3 = inh_div.find("h3")
                code = inh_div.find("code")
                if h3 and code:
                    parts.append("<p><strong>%s:</strong> %s</p>" % (html.escape(_flat(h3)), code.decode_contents()))
    members = []
    det = main.find("section", class_="details")
    if det:
        for grp in det.find_all("section", recursive=True):
            gcls = [c for c in (grp.get("class") or []) if c in KIND_OF_DETAILS]
            if not gcls:
                continue
            mkind = KIND_OF_DETAILS[gcls[0]]
            h2 = grp.find("h2", recursive=False)
            parts.append("<h2>%s</h2>" % html.escape(_flat(h2) if h2 else gcls[0]))
            for m in grp.find_all("section", class_="detail"):
                mid = m.get("id") or ""
                cv = CONSTANTS.get("%s.%s.%s" % (pkg, simple, mid))
                if cv is not None:
                    for dd in m.find_all("dd"):
                        if "Constant Field Values" in dd.get_text():
                            prev = dd.find_previous_sibling("dt")
                            nxt = dd.find_next_sibling()
                            if prev is not None and (nxt is None or nxt.name == "dt"):
                                prev.decompose()
                            dd.decompose()
                    for dl in m.find_all("dl", class_="notes"):
                        if not dl.find(["dt", "dd"]):
                            dl.decompose()
                h3 = m.find("h3")
                name = _flat(h3) if h3 else mid.split("(")[0]
                msig = m.find("div", class_="member-signature")
                sigtext = _flat(msig) if msig else name
                parts.append('<h3 id="%s"><code>%s</code></h3>' % (html.escape(mid, quote=True), html.escape(sigtext)))
                if cv is not None:
                    parts.append("<p><strong>Value:</strong> <code>%s</code></p>" % html.escape(cv))
                parts.append(_block(m))
                members.append((name, mkind, mid))
    page = "<html><body><main>%s</main></body></html>" % "\n".join(parts)
    page = re.sub(r"<wbr\s*/?>", "", page)
    return page, title, members, simple, kind, pkg


def package_page(text, rel, pages):
    soup = _bs(text)
    main = soup.find("main")
    _fix_links(main, rel, pages)
    pkg = rel.rsplit("/", 1)[0].replace("/", ".")
    parts = ['<h1 id="package-description"><code>package %s</code></h1>' % html.escape(pkg)]
    desc = main.find("section", class_="package-description")
    if desc:
        parts.append(_block(desc))
    for tbl_wrap in main.find_all("div", id=re.compile(r"summary$|summary-table$|class-summary")):
        cap = tbl_wrap.find("div", class_="caption")
        tbl = tbl_wrap.find("div", class_="summary-table")
        if not tbl:
            continue
        cells = [c for c in tbl.find_all("div", recursive=False) if "table-header" not in (c.get("class") or [])]
        heads = [_flat(h) for h in tbl.find_all("div", class_="table-header", recursive=False)]
        n = len(heads) or 2
        parts.append("<h2>%s</h2>" % html.escape(_flat(cap) if cap else "Classes"))
        t = ["<table><thead><tr>%s</tr></thead><tbody>" % "".join("<th>%s</th>" % html.escape(h) for h in heads)]
        for i in range(0, len(cells), n):
            tds = []
            for c in cells[i:i + n]:
                blk = c.find("div", class_="block")
                inner = blk.decode_contents() if blk else c.decode_contents()
                tds.append("<td>%s</td>" % re.sub(r"\s*\n\s*", " ", inner.replace("\xa0", " ")).strip())
            t.append("<tr>%s</tr>" % "".join(tds))
        t.append("</tbody></table>")
        parts.append("".join(t))
    return "<html><body><main>%s</main></body></html>" % "\n".join(parts), pkg


CONSTANTS = {}


def read_constants(text):
    """constant-values.html -> {pkg.Class.FIELD: value as written}."""
    out = {}
    for m in re.finditer(r'<code id="([^"]+)">.*?</div>\s*<div class="col-second[^"]*">.*?</div>\s*'
                         r'<div class="col-last[^"]*"><code>(.*?)</code></div>', text, re.S):
        out[html.unescape(m.group(1))] = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).replace("\xa0", " ")
    return out


def overview_page(text, pages):
    """allpackages-index.html -> the set's front page: every package."""
    soup = _bs(text)
    main = soup.find("main")
    _fix_links(main, "allpackages-index.html", pages)
    tbl = main.find("div", class_="summary-table")
    rows = []
    cells = [c for c in tbl.find_all("div", recursive=False) if "table-header" not in (c.get("class") or [])]
    for i in range(0, len(cells), 2):
        a, desc = cells[i], cells[i + 1]
        blk = desc.find("div", class_="block")
        rows.append("<tr><td>%s</td><td>%s</td></tr>" % (
            a.decode_contents().strip(),
            re.sub(r"\s*\n\s*", " ", (blk.decode_contents() if blk else "").replace("\xa0", " ")).strip()))
    return ("<html><body><main><h1>Ghidra API (javadoc)</h1><p>Every package of the Ghidra Java API, "
            "as the release's javadoc documents it.</p><table><thead><tr><th>Package</th><th>Description</th>"
            "</tr></thead><tbody>%s</tbody></table></main></body></html>" % "".join(rows))


# ── the build ───────────────────────────────────────────────────────────────
def log(msg):
    """Progress on stderr; a reader that went away (nvim quit while the
    build runs on) must not kill the build."""
    try:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


_W = {}


def _winit(zpath, pages, consts):
    _W["z"] = zipfile.ZipFile(zpath)
    _W["pages"] = pages
    CONSTANTS.update(consts)


def _work(rel):
    """Convert one javadoc page: (rel, md, anchors, meta) or (rel, None, err, None)."""
    try:
        text = _W["z"].read("api/" + rel).decode("utf-8")
        if rel.endswith("/package-summary.html"):
            page, pkg = package_page(text, rel, _W["pages"])
            meta = ("package", pkg)
        else:
            page, title, members, simple, kind, pkg = class_page(text, rel, _W["pages"])
            meta = ("class", title, members, simple, kind, pkg)
        try:
            md, anchors = d.convert(page, "content", "main", "", "anc", "", anc_path=os.devnull)
        except d.ConvertError:
            # a converter subprocess that died under load (an empty extract of a
            # page that converts fine): once more before calling it failed
            time.sleep(1)
            md, anchors = d.convert(page, "content", "main", "", "anc", "", anc_path=os.devnull)
        return rel, md, anchors, meta
    except Exception as e:  # one page must not stop the rest
        return rel, None, "%s: %s" % (type(e).__name__, e), None


def page_list(names):
    out = []
    for n in names:
        if not (n.startswith("api/") and n.endswith(".html")):
            continue
        rel = n[4:]
        # (resources/ and resources/icons/ are Ghidra's own packages, not
        # javadoc's asset folder: every .html under them is a class page)
        if "/" not in rel or rel.startswith(("legal/", "script-dir/", "resource-files/")) or "/class-use/" in rel:
            continue
        b = os.path.basename(rel)
        if b.startswith("package-") and b != "package-summary.html":
            continue
        if b in ("doc-files",) or "/doc-files/" in rel:
            continue
        out.append(rel)
    return sorted(out)


def check(api, symbols):
    """Problems with a built tree (an empty list = fit to go live)."""
    probs = []
    cache = {}
    for name, kind, rel, line in symbols:
        lines = cache.get(rel)
        if lines is None:
            with open(os.path.join(api, rel), encoding="utf-8") as fh:
                lines = cache[rel] = fh.read().split("\n")
        short = re.split(r"[.]", name)[-1]
        txt = lines[line - 1].replace("\\", "") if 0 < line <= len(lines) else ""
        if line > 1 and short not in txt:
            probs.append("symbol %s (%s) not on %s:%d" % (name, kind, rel, line))
    p = subprocess.run([sys.executable, os.path.join(HERE, "docs_lint.py"), "--site", api, "--json",
                        os.path.join(api, ".lint.json")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        with open(os.path.join(api, ".lint.json"), encoding="utf-8") as fh:
            rep = json.load(fh)
        os.remove(os.path.join(api, ".lint.json"))
        for _set, row in rep.get("sets", {}).items():
            for cat in rep.get("must_be_zero", []):
                if (row.get("counts") or {}).get(cat):
                    probs.append("lint %s = %d" % (cat, row["counts"][cat]))
    except (OSError, ValueError) as e:
        probs.append("lint did not run: %s %s" % (e, p.stderr[-300:]))
    return probs


def build(tag, dest_root=None, force=False, jobs=None):
    """Build under a lock: a second run (the menu opened twice, a test
    walking the menu while a build is going) waits for the first and then
    finds the set built, instead of converting into the same tree."""
    import fcntl
    root = os.path.join(dest_root or d.DATA, "ghidra", tag)
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, ".api.lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        return _build(tag, root, force, jobs)


def _build(tag, root, force, jobs):
    import concurrent.futures as cf
    api = os.path.join(root, "api")
    if os.path.exists(os.path.join(api, "index.tsv")) and not force:
        log("ghidra %s api: up to date (--force rebuilds)" % tag)
        return True
    zpath = fetch_javadoc(tag)
    z = zipfile.ZipFile(zpath)
    rels = page_list(z.namelist())
    pages = {r[:-5] + ".md" for r in rels}
    consts = read_constants(z.read("api/constant-values.html").decode("utf-8")) \
        if "api/constant-values.html" in z.namelist() else {}
    # Staged OUTSIDE the live library (docsbuild's staging root), so neither
    # the search nor a test ever reads a half-built set; promoted by rename.
    stage = os.path.join(d.STAGE, "ghidra", tag)
    new = os.path.join(stage, "api.%d" % os.getpid())
    for base, pat in ((stage, r"api\.\d+"), (root, r"\.?api\.(new|old|in)(\.\d+)?")):
        for n in os.listdir(base) if os.path.isdir(base) else []:
            if re.fullmatch(pat, n):           # trees of runs that died (we hold the lock)
                shutil.rmtree(os.path.join(base, n), ignore_errors=True)
    os.makedirs(new)
    t0 = time.time()
    index, symbols, failed = [], [], []
    pkgs = {}
    with cf.ProcessPoolExecutor(max_workers=jobs or min(16, os.cpu_count() or 1),
                                initializer=_winit, initargs=(zpath, pages, consts)) as ex:
        for k, (rel, md, anchors, meta) in enumerate(ex.map(_work, rels, chunksize=8), 1):
            if md is None:
                failed.append((rel, anchors))
                continue
            out = rel[:-5] + ".md"
            dest = os.path.join(new, out)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            d.write_page(dest, md, anchors, dest[:-3] + ".anc")
            anc = {}
            for a in anchors:
                anc.setdefault(a[0], int(a[1]))
            if meta[0] == "package":
                pkg = meta[1]
                pkgs[pkg] = out
                index.append((pkg, "Package %s (summary)" % pkg, out))
                symbols.append((pkg, "java:package", out, 1))
            else:
                _c, title, members, simple, kind, pkg = meta
                index.append((pkg, title, out))
                symbols.append((simple, kind, out, 1))
                symbols.append((pkg + "." + simple, kind, out, 1))
                for name, mkind, mid in members:
                    line = anc.get(mid)
                    if line is None:
                        continue
                    symbols.append(("%s.%s" % (simple, name), mkind, out, line))
            if k % 500 == 0:
                log("  %d / %d" % (k, len(rels)))
    ov = d.convert(overview_page(z.read("api/allpackages-index.html").decode("utf-8"), pages),
                   "content", "main", "", "anc", "", anc_path=os.devnull)[0]
    d.write_atomic(os.path.join(new, "overview.md"), ov)
    index.sort(key=lambda r: (r[0], 0 if r[1].startswith("Package ") else 1, r[1].lower()))
    index.insert(0, ("Overview", "All packages", "overview.md"))
    d.write_atomic(os.path.join(new, "index.tsv"), "".join("%s\t%s\t%s\n" % r for r in index))
    d.write_atomic(os.path.join(new, "symbols.tsv"), "".join("%s\t%s\t%s\t%d\n" % r for r in symbols))
    d.write_atomic(os.path.join(new, "source.txt"),
                   "%s release %s: docs/GhidraAPI_javadoc.zip of the release zip\n" % (REPO, tag))
    probs = check(new, symbols)
    budget = max(2, len(rels) // 100)
    log("ghidra %s api: %d pages built, %d failed, %d symbols, %.0f s"
        % (tag, len(rels) - len(failed), len(failed), len(symbols), time.time() - t0))
    for rel, err in failed[:20]:
        log("  FAILED %s: %s" % (rel, err))
    for p in probs[:20]:
        log("  CHECK %s" % p)
    if len(failed) > budget or probs:
        log("ghidra %s api: NOT promoted (the live set, if any, is kept; the build is in %s)" % (tag, new))
        return False
    old = os.path.join(root, ".api.old.%d" % os.getpid())   # dot: never listed or searched
    shutil.rmtree(old, ignore_errors=True)
    try:
        os.rename(new, os.path.join(root, ".api.in.%d" % os.getpid()))
    except OSError:                            # staging on another filesystem
        shutil.copytree(new, os.path.join(root, ".api.in.%d" % os.getpid()))
        shutil.rmtree(new, ignore_errors=True)
    if os.path.exists(api):
        os.rename(api, old)
    os.rename(os.path.join(root, ".api.in.%d" % os.getpid()), api)
    shutil.rmtree(old, ignore_errors=True)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--dest")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--jobs", type=int)
    a = ap.parse_args()
    ok = True
    for t in a.tags:
        if not re.fullmatch(r"Ghidra_[0-9]+(\.[0-9]+)*_build", t):
            log("not a Ghidra release tag: %s" % t)
            ok = False
            continue
        ok = build(t, a.dest, a.force, a.jobs) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
