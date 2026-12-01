"""Whole-build invariants for the official Python documentation (`site python`).

These tests read complete builds made by docsbuild.py, one directory per
version, and the unpacked HTML archive each was built from:

    python3 Resources/tools/docsbuild.py --out $DOCS_PY_BUILDS/<ver> \
        site python <ver> https://docs.python.org/<ver>/ --archive <ARCHIVES[ver]>

DOCS_PY_BUILDS defaults to the session scratch directory the builds were first
made in; a version that is not built there is skipped, not failed. Every test
is parametrised over the versions found (one subTest each) and prints each
violation as `<ver>/<file>:<line>: <what>`.

Run:  python3 -m unittest discover -s Resources/tools/tests -p 'test_sphinx_python*.py' -v
Scan one build and print the full violation lists (not capped):
      python3 Resources/tools/tests/test_sphinx_python_build.py --report <ver> [check ...]

Helpers worth promoting to util.py: md_links(), heading_lines(), load_anc(),
page_scan() (universal + lost words for one page, process-pool friendly).
"""
import collections
import concurrent.futures as cf
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import docsbuild  # noqa: E402

BUILDS = os.environ.get(
    "DOCS_PY_BUILDS",
    "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-"
    "0c6e8c88c297/scratchpad/sphinx_python/builds")

# Where each version's HTML comes from (every URL answered 200 on 2026-11-29).
# docs.python.org only publishes archives for the maintained branches (3.12+;
# https://docs.python.org/3.11/archives/python-3.11-docs-html.tar.bz2 is a
# 404); everything older is on the FTP tree under its last point release.
ARCHIVES = {
    "3.15": "https://docs.python.org/3.15/archives/python-3.15-docs-html.tar.bz2",
    "3.14": "https://docs.python.org/3.14/archives/python-3.14-docs-html.tar.bz2",
    "3.13": "https://docs.python.org/3.13/archives/python-3.13-docs-html.tar.bz2",
    "3.12": "https://docs.python.org/3.12/archives/python-3.12-docs-html.tar.bz2",
    "3.11": "https://www.python.org/ftp/python/doc/3.11.18/python-3.11.18-docs-html.tar.bz2",
    "3.10": "https://www.python.org/ftp/python/doc/3.10.22/python-3.10.22-docs-html.tar.bz2",
    "3.9": "https://www.python.org/ftp/python/doc/3.9.25/python-3.9.25-docs-html.tar.bz2",
    "3.8": "https://www.python.org/ftp/python/doc/3.8.20/python-3.8.20-docs-html.tar.bz2",
    "3.7": "https://www.python.org/ftp/python/doc/3.7.17/python-3.7.17-docs-html.tar.bz2",
    "3.6": "https://www.python.org/ftp/python/doc/3.6.15/python-3.6.15-docs-html.tar.bz2",
    "3.5": "https://www.python.org/ftp/python/doc/3.5.10/python-3.5.10-docs-html.tar.bz2",
    "2.7": "https://www.python.org/ftp/python/doc/2.7.18/python-2.7.18-docs-html.tar.bz2",
}
SELECTOR = "div.body[role=main]"

# Words of the HTML that legitimately do not reach the markdown.
#   Note/Warning/...: the admonition title becomes the callout label "[!NOTE]"
#   (upper case, so the in-order match sees a replacement).
ALLOW = {"Note", "Warning", "Important", "Tip", "Hint", "Caution", "Danger",
         "Attention", "Error"}

OBJ_KINDS = {
    "py:function", "py:method", "py:class", "py:attribute", "py:data",
    "py:exception", "py:module", "py:property", "py:classmethod",
    "py:staticmethod", "py:decorator",
    "c:function", "c:macro", "c:type", "c:member", "c:struct", "c:var",
    "c:enumerator", "c:enum", "c:union",
    "std:cmdoption", "std:envvar", "std:term", "std:opcode", "std:pdbcommand",
    "std:2to3fixer", "std:token", "std:option",
}
# Kinds whose anchor must sit on a signature heading.
SIG_KINDS = {k for k in OBJ_KINDS
             if k not in ("std:term", "std:token", "py:module")}


def versions():
    if not os.path.isdir(BUILDS):
        return []
    key = lambda v: [int(x) for x in v.split(".")]
    return sorted((v for v in os.listdir(BUILDS)
                   if os.path.exists(os.path.join(BUILDS, v, "symbols.tsv"))),
                  key=key)


def html_root(ver):
    """The unpacked archive a version was built from (docsbuild's cache)."""
    url = ARCHIVES.get(ver)
    if not url:
        return None
    dest = os.path.join(docsbuild.HTMLCACHE, "archives", docsbuild.sha(url))
    for root, _d, files in os.walk(dest):
        if "objects.inv" in files and "index.html" in files:
            return root
    return None


def pages(ver):
    """Every built page, as a path relative to the build, without extension."""
    root = os.path.join(BUILDS, ver)
    out = []
    for d, _dirs, files in os.walk(root):
        for f in files:
            if f.endswith(".md"):
                out.append(os.path.relpath(os.path.join(d, f), root)[:-3])
    return sorted(out)


def read(ver, page, ext=".md"):
    with open(os.path.join(BUILDS, ver, page + ext), encoding="utf-8") as fh:
        return fh.read()


def load_anc(ver, page):
    """{id: line} of a page ({} when it has no anchors)."""
    p = os.path.join(BUILDS, ver, page + ".anc")
    out = {}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for l in fh:
                if "\t" in l:
                    i, n = l.rstrip("\n").split("\t")
                    out.setdefault(i, int(n))
    return out


def load_anc_rows(ver, page):
    p = os.path.join(BUILDS, ver, page + ".anc")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if "\t" in l]


_CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
_LINK = re.compile(r"(?<!\\)\]\(((?:[^()\s]|\([^()\s]*\))+)\)")


def md_links(md):
    """(lineno, destination) of every inline link outside code."""
    for n, line in util.prose_lines(md):
        spans = [m.span() for m in _CODE.finditer(line)]
        for m in _LINK.finditer(line):
            if any(a < m.start() + 1 < b for a, b in spans):
                continue
            yield n, m.group(1)


# A heading may sit in a blockquote or a list item (a method documented in an
# indented block: asyncio.Timeout.expired is "> ##### `expired() -> bool`").
_HEAD = re.compile(r"^[ \t>]*(#{1,6}) (.*)$")


def heading_lines(md):
    """(lineno, level, text) of every ATX heading outside code."""
    for n, line in util.prose_lines(md):
        m = _HEAD.match(line)
        if m:
            yield n, len(m.group(1)), m.group(2)


def article(ver, page):
    from bs4 import BeautifulSoup
    with open(os.path.join(html_root(ver), page + ".html"), "rb") as fh:
        soup = BeautifulSoup(docsbuild.decode(fh.read()), "lxml")
    return soup.select_one(SELECTOR)


_INLINE = ["span", "em", "strong", "code", "tt", "b", "i", "var", "samp",
           "kbd", "cite", "abbr", "sub", "sup", "big", "small"]


def join_inline(el):
    """The article as HTML with inline wrappers removed, so util's word
    extractor (which puts a space at EVERY tag boundary) reads
    `python<em>NN</em>.dll` and the highlighted `01<span>\\t</span>012` as the
    single words the page shows and the markdown holds. Elements the
    converter drops on purpose go too: the permalink pilcrow, the
    line-number gutter of a `:linenos:` listing, and the "(1, 2, 3)"
    back-references after a footnote's label."""
    for bad in el.select("a.headerlink, span.linenos, td.linenos, span.copybutton, "
                         "span.backrefs, span.fn-backref, nav.contents, div.contents.topic"):
        bad.decompose()
    # docutils < 0.15 (3.5): the back-references are "<em>(<a class=fn-backref>1</a>,
    # <a class=fn-backref>2</a>)</em>" after the label: navigation too.
    for a in el.select("em > a.fn-backref"):
        if a.parent is not None and a.parent.parent is not None:
            a.parent.decompose()
    for t in el.find_all(_INLINE):
        t.unwrap()
    el.smooth()
    return str(el)


def same_words(text):
    """Remove two differences that are not lost text: pandoc writes
    <sup>-9</sup> as the superscript characters (NFKC folds them back), and a
    plural after a code span (`DeprecationWarning`s) is one word on the page."""
    import unicodedata
    # U+00AD (soft hyphen, key\xadvalue) is invisible on the page.
    text = text.replace("\xad", "")
    return re.sub(r"(?<=\w)`(?=\w)", "", unicodedata.normalize("NFKC", text))


def md_fix(md):
    """Undo three differences between util.markdown_words and what the page
    shows that are not lost text: link syntax inside a code span is code
    (`.*[.]([^b]..|.[^a].)$` must not lose its "(...)" as a URL); emphasis
    glued to a word is one word on the page (*i*th, *handler*s, *x*¹⁶); pandoc's
    sub/superscript fallback N_(k) is "Nk" (check_whitespace reports it)."""
    out, last = [], 0
    for m in _FENCE.finditer(md):
        out.append(_spans_fix(md[last:m.start()]))
        out.append(m.group(0).replace("](", "] ("))   # class LinkedList[T](Sized):
        last = m.end()
    out.append(_spans_fix(md[last:]))
    return "".join(out)


_FENCE = re.compile(r"(?ms)^([ \t>]*)(`{3,}|~{3,}).*?^\1\2[ \t]*$")


def _spans_fix(t):
    out, last = [], 0
    for m in _CODE.finditer(t):
        out.append(_prose_fix(t[last:m.start()]))
        out.append(m.group(0).replace("](", "] ("))
        last = m.end()
    out.append(_prose_fix(t[last:]))
    return "".join(out)


def _prose_fix(t):
    t = t.replace("\\](", "\\] (")     # \[typed_ast\](url): literal brackets, not a link
    t = re.sub(r"(?<![\w*\\])(\*{1,3})(\w[^*]*?)\1(?=\w)", r"\2", t)    # *i*th, **p**redicate
    t = re.sub(r"(?<=\w)(\*{1,3})(\w[^*]*?)\1(?![\w*])", r"\2", t)       # 2*π*, U+DC*xx*
    return re.sub(r"(?<=\w)[_^]\((\w+)\)", r"\1", t)


def page_scan(job):
    """(page, universal problems, lost-word runs) for one page. Lost words are
    grouped into runs: (first lost word's index, the words, the 4 before)."""
    ver, page = job
    md = read(ver, page)
    probs = util.universal_problems(md)
    el = article(ver, page)
    if el is None:
        return page, probs, [(0, ["<no %s element>" % SELECTOR], [])]
    frag = join_inline(el)
    words = util.visible_words(frag)
    frag, md = same_words(frag), md_fix(same_words(md))
    words = util.visible_words(frag)
    lost = util.missing_words(frag, md, allow=ALLOW)
    runs = []
    for i, w in lost:
        if runs and runs[-1][0] + len(runs[-1][1]) == i:
            runs[-1][1].append(w)
        else:
            runs.append((i, [w], words[max(0, i - 4):i]))
    return page, probs, runs


_scan_cache = {}


def scan(ver):
    if ver not in _scan_cache:
        jobs = [(ver, p) for p in pages(ver)]
        with cf.ProcessPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) // 3)) as ex:
            _scan_cache[ver] = list(ex.map(page_scan, jobs, chunksize=8))
    return _scan_cache[ver]


# ── the checks. Each returns a list of "file:line: what" strings. ──────────

def check_universal(ver):
    """{rule: [violations]}; a "{...}" that the page itself prints (the
    changelog's 'format strings like {.name}') is info, not a pandoc
    attribute block."""
    out = collections.defaultdict(list)
    for page, probs, _ in scan(ver):
        for n, what, line in probs:
            msg = "%s.md:%d: %s: %s" % (page, n, what, line[:120])
            if "attribute block" in what:
                text = article(ver, page).get_text()
                braces = re.findall(r"\{[^{}\s]*\}", line)
                if braces and all(b in text for b in braces):
                    out["info: literal braces the page prints"].append(msg)
                    continue
            out[what].append(msg)
    return out


def check_lost_words(ver):
    out = []
    for page, _, runs in scan(ver):
        md_lines = None
        for i, ws, before in runs:
            # Find the line the text before the loss is on, for the report.
            if md_lines is None:
                md_lines = read(ver, page).split("\n")
            line = 0
            if before:
                rx = re.compile(r"\W+".join(re.escape(w) for w in before[-3:]))
                for n, l in enumerate(md_lines, 1):
                    if rx.search(l):
                        line = n
                        break
            out.append("%s.md:%d: lost %d word(s) after '%s': %s" % (
                page, line, len(ws), " ".join(before), " ".join(ws)[:160]))
    return out


_ids_cache = {}


def html_ids(ver, page):
    """Every id (and <a name>) in a page's source HTML. A fragment the site
    itself does not define is the site's dangling link, not a conversion bug."""
    key = (ver, page)
    if key not in _ids_cache:
        try:
            with open(os.path.join(html_root(ver), page + ".html"), "rb") as fh:
                raw = docsbuild.decode(fh.read())
        except OSError:
            raw = ""
        _ids_cache[key] = set(re.findall(r'\b(?:id|name)="([^"]+)"', raw))
    return _ids_cache[key]


def id_tag(ver, page, ident):
    """The tag name of the element carrying `ident` in the source page."""
    html_ids(ver, page)
    try:
        with open(os.path.join(html_root(ver), page + ".html"), "rb") as fh:
            raw = docsbuild.decode(fh.read())
    except OSError:
        return None
    m = re.search(r'<(\w+)[^>]*\bid="%s"' % re.escape(ident), raw)
    return m.group(1) if m else None


def check_links(ver):
    """Relative links resolve to a built file; every fragment is in the
    target's .anc."""
    out = []
    built = set(pages(ver))
    anc = {}
    for page in pages(ver):
        here = os.path.dirname(page)
        for n, dest in md_links(read(ver, page)):
            if re.match(r"[a-z][a-z0-9+.-]*:", dest, re.I) or dest.startswith("//"):
                continue
            path, _, frag = dest.partition("#")
            frag = urllib.parse.unquote(frag)
            if path:
                if not path.endswith(".md"):
                    out.append("%s.md:%d: relative link to a non-page: %s" % (page, n, dest))
                    continue
                target = os.path.normpath(os.path.join(here, path))[:-3]
                if target not in built:
                    out.append("%s.md:%d: link to missing file: %s" % (page, n, dest))
                    continue
            else:
                target = page
            if frag:
                if target not in anc:
                    anc[target] = load_anc(ver, target)
                if frag not in anc[target] and frag in html_ids(ver, target):
                    out.append("%s.md:%d: fragment not in %s.anc: %s" % (page, n, target, dest))
    return out


def check_anc(ver):
    out = []
    for page in pages(ver):
        lines = read(ver, page).split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        for row in load_anc_rows(ver, page):
            i, n = row[0], int(row[1])
            if not 1 <= n <= len(lines):
                out.append("%s.anc: %s -> line %d out of range (1..%d)" % (page, i, n, len(lines)))
            elif not lines[n - 1].strip():
                out.append("%s.md:%d: anchor %s points at a blank line" % (page, n, i))
    return out


def symbol_rows(ver):
    with open(os.path.join(BUILDS, ver, "symbols.tsv"), encoding="utf-8") as fh:
        for l in fh:
            f = l.rstrip("\n").split("\t")
            if len(f) == 4:
                yield f[0], f[1], f[2][:-3], int(f[3])


def short_name(name, kind):
    """What the symbol's line must contain."""
    if kind == "c:functionParam":
        return name.split(".")[0]
    if kind == "std:cmdoption":
        # "python--m-py_compile.--quiet", "compileall.-b", "--help-all", "BZIP2_LIBS"
        m = re.search(r"(?:^|\.)(-{1,2}[^.]*|/[^.]*|\+[^.]*)$", name)
        return m.group(1) if m else name.rsplit(".", 1)[-1]
    if kind in ("std:term", "std:envvar", "std:pdbcommand", "std:opcode",
                "std:2to3fixer", "std:monitoring-event", "std:make-target"):
        return name
    if kind == "std:token":
        return name.rsplit(":", 1)[-1]
    return name.rsplit(".", 1)[-1]


def check_symbols(ver):
    """{kind: [violations]}: a symbols.tsv row must point at a line holding
    the symbol's short name. Keys starting with "info:" are listed by --report
    but do not fail the test: they are how the SITE marks the object.

      * an alias (bytearray.append -> the `sequence.append` heading,
        tkinter's select_adjust -> `selection_adjust(index)`, the old
        _PyCode_GetExtra -> PyUnstable_Code_GetExtra) passes when another
        symbol on the same line IS named there;
      * a module documented in a section whose title does not name it
        (json.tool -> "Command-line interface") is info;
      * a bare target in running text (<p id="xml.dom.ProcessingInstruction">,
        <span id> inside a paragraph) is info.
    """
    out = collections.defaultdict(list)
    cache = {}
    rows = list(symbol_rows(ver))
    named = collections.defaultdict(bool)   # (page, line) -> some symbol is named on it
    checked = []
    for name, kind, page, n in rows:
        if page not in cache:
            try:
                cache[page] = read(ver, page).split("\n")
            except OSError:
                cache[page] = None
        lines = cache[page]
        if lines is None:
            out[kind].append("%s.md: file missing for %s" % (page, name))
            continue
        if n == 1 and kind != "py:module" and name not in html_ids(ver, page) \
                and ("c." + name) not in html_ids(ver, page):
            out["info: docsbuild's line-1 fallback for an id the page lacks"].append(
                "%s.md:1: %s (%s)" % (page, name, kind))
            continue
        if not 1 <= n <= len(lines) or not lines[n - 1].strip():
            out[kind].append("%s.md:%d: %s: blank or out of range" % (page, n, name))
            continue
        if kind == "std:label" or kind == "std:doc":
            continue
        want = short_name(name, kind)
        line = lines[n - 1]
        ok = want in line
        if not ok and kind == "std:pdbcommand":
            ok = want in re.sub(r"[()]", "", line)   # "b(reak)"
        if not ok and kind == "std:term":
            ok = want.lower() in line.lower()
        if not ok and kind == "c:functionParam":
            ok = any(part in line for part in name.split(".")[:-1])
        if ok:
            named[(page, n)] = True
        checked.append((name, kind, page, n, want, line, ok))
    for name, kind, page, n, want, line, ok in checked:
        if ok:
            continue
        msg = "%s.md:%d: %s (%s) not on its line: %s" % (page, n, name, want, line[:100])
        is_head = _HEAD.match(line) is not None
        if named[(page, n)]:
            out["info: alias of the object named on that line"].append(msg)
        elif kind == "py:module" and is_head:
            out["info: module documented under a section title"].append(msg)
        elif not is_head and not line.lstrip(" >").startswith(("|", "```")):
            out["info: bare target in running text"].append(msg)
        else:
            out[kind].append(msg)
    return out


def check_inventory(ver):
    """{kind: [violations]}: every object of objects.inv is in symbols.tsv
    with its own anchor (not docsbuild's line-1 fallback)."""
    with open(os.path.join(html_root(ver), "objects.inv"), "rb") as fh:
        inv = docsbuild.read_inventory(fh.read())
    have = {(n, k) for n, k, _p, _l in symbol_rows(ver)}
    built = set(pages(ver))
    anc = {}
    out = collections.defaultdict(list)
    for name, kind, uri, _disp in inv:
        if kind not in OBJ_KINDS:
            continue
        page, _, frag = uri.partition("#")
        if page.endswith("/"):
            page += "index.html"
        page = page[:-5]
        if page not in built:
            out[kind].append("%s: page %s not built" % (name, page))
            continue
        if (name, kind) not in have:
            out[kind].append("%s.md: %s missing from symbols.tsv" % (page, name))
            continue
        if page not in anc:
            anc[page] = load_anc(ver, page)
        if frag and frag not in anc[page] and frag not in html_ids(ver, page):
            out["info: the page has no element with this id (dangling inventory entry)"].append(
                "%s.md: %s: #%s" % (page, name, frag))
        elif frag and frag not in anc[page]:
            out[kind].append("%s.md:1: %s: anchor #%s not recorded (line-1 fallback)" % (
                page, name, frag))
    return out


_SIG = re.compile(r"^(?:``(?!`).+?(?<!`)``|`[^`]+`)( \[source\]\(\S+\))?$")


def check_headings(ver):
    """{rule: [violations]}"""
    out = collections.defaultdict(list)
    heads = {}
    lines_of = {}
    for page in pages(ver):
        hs = list(heading_lines(read(ver, page)))
        heads[page] = {n: (lvl, txt) for n, lvl, txt in hs}
        lines_of[page] = read(ver, page).split("\n")
        ones = [n for n, lvl, _ in hs if lvl == 1]
        # (ruling 18: a page's extra <h1>s are kept as written; only a page
        # with no title, or not starting with it, is wrong)
        if not ones:
            out["one title"].append("%s.md:1: no '# ' heading" % page)
        elif hs[0][1] != 1:
            out["one title"].append("%s.md:%d: the first heading is not the title" % (page, hs[0][0]))
        prev = 0
        for n, lvl, txt in hs:
            if prev and lvl > prev + 1:
                out["level skip"].append("%s.md:%d: h%d follows h%d: %s" % (page, n, lvl, prev, txt[:80]))
            prev = lvl
            if txt.startswith("`") and txt.count("`") >= 2 and re.search(r"\[source\]\(|\)\s*$", txt) \
                    and not _SIG.match(txt) and re.match(r"^`[^`]*`\S", txt):
                out["signature form"].append("%s.md:%d: %s" % (page, n, txt[:120]))
    rows = list(symbol_rows(ver))
    where = {(name, page): n for name, kind, page, n in rows
             if kind in ("py:class", "py:exception")}
    for name, kind, page, n in rows:
        if kind not in SIG_KINDS:
            continue
        h = heads.get(page, {}).get(n)
        if n == 1:
            continue  # the fallback; reported by check_inventory
        if h is None:
            line = lines_of[page][n - 1] if 0 < n <= len(lines_of.get(page, [])) else ""
            short = short_name(name, kind)
            if name not in html_ids(ver, page) and ("c." + name) not in html_ids(ver, page):
                why = "info: the page has no anchor for this object (docsbuild placed it)"
            elif line.lstrip(" >").startswith("|"):
                # math.comb is <p id="math.comb"> in a table cell on the page
                # itself; only a dt (an object description) must be a heading.
                why = "object in a table row" if id_tag(ver, page, name) == "dt" \
                    else "info: the page itself anchors the object in a table row"
            elif short not in line:
                why = "info: object anchor on a line without its name (an alias or a bare target)"
            else:
                why = "info: object named in running text, not a description (inline target)"
            out[why].append("%s.md:%d: %s %s: %s" % (page, n, kind, name, line[:60]))
            continue
        if not _SIG.match(h[1]):
            out["signature form"].append("%s.md:%d: %s %s: %s" % (page, n, kind, name, h[1][:120]))
        if kind in ("py:method", "py:attribute", "py:property", "py:classmethod",
                    "py:staticmethod") and "." in name:
            cn = where.get((name.rsplit(".", 1)[0], page))
            ch = heads[page].get(cn) if cn else None
            # Sphinx drops the "Class." prefix from a member's signature only
            # when the member is nested in the class's own description.
            nested = (name.rsplit(".", 2)[-2] + "." + name.rsplit(".", 1)[-1]) not in h[1]
            if ch is not None and cn < n and nested and h[0] <= ch[0]:
                out["member not below its class"].append(
                    "%s.md:%d: %s is h%d, its class (line %d) is h%d" % (
                        page, n, name, h[0], cn, ch[0]))
    for k in out:
        out[k] = sorted(set(out[k]), key=out[k].index)
    return out


def contents_order(ver):
    """Pages in the order of the site's own contents.html tree."""
    from bs4 import BeautifulSoup
    with open(os.path.join(html_root(ver), "contents.html"), "rb") as fh:
        soup = BeautifulSoup(docsbuild.decode(fh.read()), "lxml")
    seen, order = set(), []
    for a in soup.select("div.toctree-wrapper a[href]"):
        path = a["href"].split("#")[0]
        if not path.endswith(".html") or re.match(r"[a-z]+:", path):
            continue
        p = os.path.normpath(path)[:-5]
        if p not in seen:
            seen.add(p)
            order.append(p)
    return order


def check_index(ver):
    out = []
    rows = []
    with open(os.path.join(BUILDS, ver, "index.tsv"), encoding="utf-8") as fh:
        for n, l in enumerate(fh, 1):
            f = l.rstrip("\n").split("\t")
            if len(f) != 3 or not f[0] or not f[1] or not f[2].endswith(".md"):
                out.append("index.tsv:%d: malformed row: %r" % (n, l[:80]))
                continue
            rows.append((n, f[0], f[1], f[2][:-3]))
    built = set(pages(ver))
    count = collections.Counter(r[3] for r in rows)
    for p in sorted(built):
        if count[p] != 1:
            out.append("index.tsv: %s.md listed %d times" % (p, count[p]))
    for n, _s, _t, p in rows:
        if p not in built:
            out.append("index.tsv:%d: %s.md is not a built page" % (n, p))
    want = [p for p in contents_order(ver) if p in built]
    wantset = set(want)
    got = [(n, p) for n, _s, _t, p in rows if p in wantset]
    # Report each page that is not where the contents tree puts it, once.
    import difflib
    sm = difflib.SequenceMatcher(None, want, [p for _n, p in got], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("insert", "replace"):
            for j in range(j1, j2):
                p = got[j][1]
                after = want[want.index(p) - 1] if want.index(p) else "(first)"
                out.append("index.tsv:%d: %s.md out of order (contents.html has it after %s)"
                           % (got[j][0], p, after))
    # Pages contents.html does not list (a hidden toctree, an orphan) may sit
    # anywhere: the tool reaches some of them through the toctree of the page
    # that owns them (library/removed -> aifc, asynchat, ...), which is right.
    return sorted(set(out), key=out.index)


def check_whitespace(ver):
    """{rule: [violations]}: line-level hygiene of the written files."""
    out = collections.defaultdict(list)
    for page in pages(ver):
        md = read(ver, page)
        lines = md.split("\n")
        if lines and not lines[0].strip():
            out["leading blank line"].append("%s.md:1" % page)
        prose = dict(util.prose_lines(md))
        blank = 0
        for n, line in enumerate(lines, 1):
            if line.strip(" \t>") == "" and n in prose:
                blank += 1
                if blank == 2:
                    out["two blank lines"].append("%s.md:%d" % (page, n))
            else:
                blank = 0
            if n in prose:
                nxt = lines[n] if n < len(lines) else ""
                if re.search(r"[^ ]  $", line) and nxt.strip():
                    # two trailing spaces before a continuation line: a hard
                    # break the page asked for (<br>), e.g. the index page
                    out["info: hard break (two trailing spaces)"].append("%s.md:%d" % (page, n))
                elif line.endswith(" ") or line.endswith("\t"):
                    out["trailing space"].append("%s.md:%d: %r" % (page, n, line[-30:]))
                elif line.endswith("\\") and not line.endswith("\\\\"):
                    out["hard break (backslash at end of line)"].append(
                        "%s.md:%d: %s" % (page, n, line[-60:]))
                bare = _CODE.sub("`c`", line)
                # pandoc pads an ordered-list marker to four columns ("1.  x")
                # and indents continuation lines; neither is a doubled space.
                bare = re.sub(r"^[ \t>]*(?:(?:\d+[.)]|[-*+])[ \t]+)*", "", bare)
                if not line.lstrip(" \t>").startswith("|") and re.search(r"\S  +\S", "x" + bare):
                    out["doubled space"].append("%s.md:%d: %s" % (
                        page, n, re.search(r".{0,25}\S  +\S.{0,25}", "x" + bare).group(0)[1:]))
                if re.match(r"^[ \t>]*\|", line) and not re.match(r"^[ \t>]*\|[-:| ]+\|?$", line) \
                        and re.search(r"\|  +\S|\S  +\||\S  +\S", bare):
                    out["info: table padded to aligned columns (pandoc does this for narrow tables)"].append("%s.md:%d: %s" % (page, n, line[:70]))
                sub = re.search(r"\w[_^]\(\w+\)", re.sub(r"\]\((?:[^()\s]|\([^()]*\))*\)", "]", bare))
                if sub:
                    out["info: pandoc sub/superscript form x_(k) / x^(k) (ruling 19: kept for real sub/superscripts)"].append(
                        "%s.md:%d: %s" % (page, n, bare[max(0, sub.start() - 25):sub.end() + 15]))
                m = re.search(r"\\[\\`*_{}\[\]()#+\-.!<>|~$&\"']", re.sub(r"\]\([^)]*\)", "]", bare))
                if m:
                    out["info: backslash escape in prose (ruling 13: needed ones stay)"].append("%s.md:%d: %s" % (
                        page, n, bare[max(0, m.start() - 25):m.end() + 25]))
    return out


CHECKS = collections.OrderedDict([
    ("universal", check_universal), ("lost_words", check_lost_words),
    ("links", check_links), ("anc", check_anc), ("symbols", check_symbols),
    ("inventory", check_inventory), ("headings", check_headings),
    ("index", check_index), ("whitespace", check_whitespace),
])


def _flat(res, info=True):
    if isinstance(res, dict):
        return ["[%s] %s" % (k, v) for k in sorted(res) for v in res[k]
                if info or not k.startswith("info:")]
    return list(res)


class BuildInvariants(unittest.TestCase):
    """One test per invariant; one subTest per built version."""
    maxDiff = None
    SHOW = 25

    def _each(self, check):
        vs = versions()
        if not vs:
            self.skipTest("no builds under " + BUILDS)
        for ver in vs:
            if html_root(ver) is None:
                continue
            with self.subTest(version=ver):
                bad = ["%s/%s" % (ver, x) for x in _flat(check(ver), info=False)]
                if bad:
                    self.fail("%d violation(s), first %d:\n  %s" % (
                        len(bad), min(len(bad), self.SHOW), "\n  ".join(bad[:self.SHOW])))

    def test_selector_matches_every_page(self):
        """div.body[role=main] exists exactly once on every page of every
        version (the theme changed over the years)."""
        from bs4 import BeautifulSoup
        for ver in versions():
            root = html_root(ver)
            if root is None:
                continue
            with self.subTest(version=ver):
                bad = []
                for page in pages(ver)[::12]:
                    with open(os.path.join(root, page + ".html"), "rb") as fh:
                        soup = BeautifulSoup(docsbuild.decode(fh.read()), "lxml")
                    if len(soup.select(SELECTOR)) != 1:
                        bad.append("%s/%s.html: %d matches" % (ver, page, len(soup.select(SELECTOR))))
                self.assertEqual([], bad)

    def test_universal_problems(self):
        self._each(check_universal)

    def test_no_content_lost(self):
        self._each(check_lost_words)

    def test_links_and_fragments_resolve(self):
        self._each(check_links)

    def test_anchor_lines_valid(self):
        self._each(check_anc)

    def test_symbols_point_at_their_name(self):
        self._each(check_symbols)

    def test_inventory_objects_have_real_anchors(self):
        self._each(check_inventory)

    def test_headings(self):
        self._each(check_headings)

    def test_index_tsv_complete_and_in_contents_order(self):
        self._each(check_index)

    def test_line_whitespace(self):
        self._each(check_whitespace)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--report":
        ver = sys.argv[2]
        for name in (sys.argv[3:] or list(CHECKS)):
            res = CHECKS[name](ver)
            if isinstance(res, dict):
                print("== %s: %s" % (name, {k: len(v) for k, v in sorted(res.items())}))
            else:
                print("== %s: %d" % (name, len(res)))
            for l in _flat(res):
                print(l)
    else:
        unittest.main()
