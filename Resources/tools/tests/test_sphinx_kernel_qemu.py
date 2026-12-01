"""The Linux kernel documentation (https://www.kernel.org/doc/html/<version>/) and the QEMU
documentation (https://www.qemu.org/docs/master/): selectors, goldens, kernel-doc shape,
anchors, and "search for an API and land on it".

Run:   cd ~/.config/nvim && python3 -m unittest discover -s Resources/tools/tests \
           -p 'test_sphinx_kernel_qemu*.py' -v

Fixtures (fixtures/sphinx_kernel_qemu/):

  <ver>_<page>.html/.json/.md/.anc   goldens. v7.2 is the newest version tested, and each page
                        type also has the OLDEST version that publishes it (v4.8 has only
                        media/, gpu/ and kernel-documentation; v4.19, v5.4, v5.15, v6.1 fill
                        in the rest). Long pages are cut down to the sections named in the
                        json "notes"; the page chrome (sidebar, breadcrumbs, footer) is kept
                        so the selector is really exercised.
  qemu_<page>.*         the same for QEMU.
  inv_v7.2/             64 pages of v7.2 cut down to 300 objects.inv entries drawn at random
                        (seed 2026), plus sample.tsv (name, kind, page, fragment, dispname).
  qemu_full/            the ten QEMU pages that document command-line options, whole, plus
                        inventory.tsv (every objects.inv entry on them).

The theme families (what the selector depends on):

  v4.8 - v6.1    sphinx_rtd_theme           div[itemprop=articleBody]
  v6.2 - latest  alabaster                  div.body[role=main]
  QEMU master    sphinx_rtd_theme           div[itemprop=articleBody]

Both are in docsbuild.SPHINX_SELECTORS in that order, so the default list ("-" in
recipes.tsv) resolves every version; test_selector_* proves it per fixture.

A full build can be checked too (nothing here builds one):

  DOCS_SITE_DIR=~/.local/share/nvim/docs/linux/v7.2/site \
  DOCS_OBJECTS_INV=/path/to/objects.inv \
      python3 -m unittest Resources/tools/tests/test_sphinx_kernel_qemu.py -k full_build -v

DOCS_SITE_DIR is the directory docsbuild.py wrote (<docname>.md + <docname>.anc);
DOCS_OBJECTS_INV is the site's objects.inv. Every c:function, c:macro, c:struct, c:union,
c:type, c:enum, c:member, c:enumerator, std:label, std:term and std:cmdoption entry must
have an anchor whose line names it, and every page must pass the universal checks. The same
two variables work for a QEMU build.
"""
import collections
import functools
import json
import os
import re
import sys
import unicodedata
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402
import docsbuild
from bs4 import BeautifulSoup

# Triage aid: DOCS_WEBEXTRACT=/path/to/webextract.py runs the fixtures through another copy of
# the extractor (the goldens were derived with one whose only change was a crash fix, see BUGS).
if os.environ.get("DOCS_WEBEXTRACT"):
    docsbuild.WEBEXTRACT = os.path.expanduser(os.environ["DOCS_WEBEXTRACT"])

AREA = "sphinx_kernel_qemu"
DIR = os.path.join(util.FIXTURES, AREA)
CASES = util.cases(AREA)
KERNEL = [c for c in CASES if c.startswith("v")]
QEMU = [c for c in CASES if c.startswith("qemu_")]


def safe(name):
    return re.sub(r"\W", "_", name)


# ── conversion, once per fixture ────────────────────────────────────────────

@functools.lru_cache(maxsize=None)
def converted(case):
    """(meta, html, markdown, {id: line}, [[id, line], ...]) for a golden case."""
    meta, html, _gold, _anc = util.load(AREA, case)
    md, rows = util.convert(html, meta.get("mode", "content"), meta["selector"],
                            meta["url"], meta["copts"], meta.get("clopts", ""),
                            anchors=True)
    amap = {}
    for i, n in rows:
        amap.setdefault(i, int(n))
    return meta, html, md, amap, [list(r) for r in rows]


@functools.lru_cache(maxsize=None)
def converted_file(path, url):
    """The same for a bare page of inv_v7.2/ or qemu_full/ (default selector list)."""
    with open(path, encoding="utf-8") as fh:
        html = fh.read()
    md, rows = util.convert(html, "content", "", url, "sphinx,anc,abs", "", anchors=True)
    amap = {}
    for i, n in rows:
        amap.setdefault(i, int(n))
    return html, md, amap


def article_of(html, selector):
    soup = BeautifulSoup(html, "lxml")
    return soup, soup.select(selector)


# ── helpers the shared harness lacks (candidates for util.py) ───────────────

_FENCE = re.compile(r"^((?:[ \t]*>[ \t]?)*[ \t]*)(`{3,}|~{3,})(.*)$")


def fenced_blocks(md):
    """[(lineno, info, text)] for every fenced block, with the fence's own prefix (list
    indentation, "> ") removed from each line, so the text can be compared with a <pre>."""
    out, cur = [], None
    for n, line in enumerate(md.split("\n"), 1):
        m = _FENCE.match(line)
        if cur is None:
            if m:
                cur = [n, m.group(1), m.group(2), m.group(3).strip(), []]
            continue
        if m and m.group(2)[0] == cur[2][0] and len(m.group(2)) >= len(cur[2]) \
                and not m.group(3).strip():
            out.append((cur[0], cur[3], "\n".join(cur[4])))
            cur = None
            continue
        pre = cur[1]
        if line.startswith(pre):
            line = line[len(pre):]
        elif not line.strip(" >\t"):
            line = ""
        elif line.startswith(pre.rstrip()):
            line = line[len(pre.rstrip()):]
        cur[4].append(line)
    return out


def _norm_pre(text):
    text = text.replace("\xa0", " ")
    return "\n".join(l.rstrip() for l in text.strip("\n").split("\n"))


def lost_pre_blocks(article, md):
    """The <pre> blocks of an element that are not in the markdown byte for byte (leading
    whitespace, tabs and blank lines included; only trailing blanks are forgiven)."""
    have = collections.Counter(_norm_pre(t) for _n, _i, t in fenced_blocks(md))
    bad = []
    for pre in article.find_all("pre"):
        if pre.find_parent("pre") is not None:
            continue
        want = _norm_pre(pre.get_text())
        if want.strip() and not have[want]:
            bad.append(want)
    return bad


def display_width(s):
    """Columns a string takes in a terminal: wide (CJK, emoji) characters count two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else
               (0 if unicodedata.combining(c) else 1) for c in s)


_ESC = re.compile(r"\\([<>_*\[\]#$!.)(~`+=^{}&'\"|-])")


def backslash_escapes(md):
    """[(lineno, line)] for prose lines showing a pandoc escape. A "\\|" inside a table
    row is the one escape GFM needs, and is not reported."""
    out = []
    for n, line in util.prose_lines(md):
        bare = util.strip_code_spans(line)
        table = bool(re.match(r"\s*(>\s*)*\|", line))
        for m in _ESC.finditer(bare):
            if m.group(1) == "|" and table:
                continue
            out.append((n, line))
            break
    return out


_LINK = re.compile(r"\]\(((?:[^()\s]|\([^()]*\))*)\)")


def relative_links(md):
    """Link targets that are neither absolute, nor a #fragment, nor mailto: after a
    single-page conversion with the abs opt nothing else can be followed."""
    bad = []
    for n, line in util.prose_lines(md):
        for m in _LINK.finditer(util.strip_code_spans(line)):
            t = m.group(1)
            if not re.match(r"(https?:|mailto:|ftp:|#|irc:|git:)", t):
                bad.append((n, t))
    return bad


def lost_words(article, md):
    """util.missing_words for an article element, without its two false alarms on Sphinx
    pages: a highlighted listing is one <span> per token, so "512M" reads as "512", "M"
    (each <pre> and <code> is flattened to its text first), and neither the permalinks nor
    the default admonition titles are page text."""
    art = BeautifulSoup(str(article), "lxml")
    for a in art.select("a.headerlink"):
        a.decompose()
    for title in art.select("p.admonition-title"):
        if title.get_text(strip=True).rstrip(":") in DEFAULT_TITLES:
            title.decompose()      # folded into the callout marker, "> [!WARNING]"
    for el in art.find_all(["pre", "code"]):
        if el.find_parent(["pre", "code"]) is None:
            el.string = el.get_text()
    # an option term is written as one code span (ruling 12): "-g
    # <var>width</var>x<var>height</var>" is the word "widthxheight" (ruling 22)
    for el in art.select("section > dl:not([class]) > dt, section > dl.simple > dt"):
        el.string = " ".join(el.get_text().split())
    return [w for _i, w in util.missing_words(str(art), md)]


def plain(s):
    """Letters and digits only, lower case, link targets dropped: 'cec-msg-fl-raw' and
    '`CEC_MSG_FL_RAW`' compare equal."""
    s = re.sub(r"\]\((?:[^()\s]|\([^()]*\))*\)", "]", s)
    return re.sub(r"[\W_]+", "", s, flags=re.UNICODE).lower()


INV_KINDS = ("c:function", "c:macro", "c:struct", "c:union", "c:type", "c:enum",
             "c:member", "c:enumerator", "std:label", "std:term", "std:cmdoption")


def inventory_miss(name, kind, frag, disp, anchors, lines):
    """None when the entry's anchor exists and its line names the entry, else the reason.
    A C object must land on its signature heading. A label without a title of its own (the
    inventory then repeats the label as its display name) can only be required to land on
    a line with text on it."""
    if frag not in anchors:
        return "no anchor"
    n = anchors[frag]
    if not 1 <= n <= len(lines):
        return "anchor line out of range"
    line = lines[n - 1]
    if not plain(line):
        return "lands on a line without text"
    if kind.startswith("c:"):
        want = name.split(".")[-1]
    elif kind == "std:cmdoption":
        want = name.split(".", 1)[1] if "." in name else name
    else:
        if disp == name:
            return None
        want = disp
    if plain(want) and plain(want) not in plain(line):
        return "line does not name it"
    if kind.startswith("c:") and not re.match(r"#{1,6} ", line):
        return "line is not a heading"
    return None


def read_anc(path):
    amap = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for l in fh:
                a, _, n = l.rstrip("\n").partition("\t")
                if n:
                    amap.setdefault(a, int(n))
    return amap


def split_args(sig):
    """The top-level, comma-separated arguments of 'ret name(args)'."""
    m = re.match(r"^[^(]*\((.*)\)$", sig)
    if not m:
        return None
    args, depth, cur = [], 0, ""
    for ch in m.group(1):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            args.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        args.append(cur.strip())
    return args


# ── 1. goldens ──────────────────────────────────────────────────────────────

class Golden(unittest.TestCase):
    """Every line of the page, and every anchor. (util.GoldenCase does the same; this
    class shares one conversion per fixture with the other classes, which halves the run.)"""
    maxDiff = None


class Universal(unittest.TestCase):
    pass


def _add_golden(case):
    def golden(self):
        _meta, _html, md, _amap, rows = converted(case)
        gold = util.load(AREA, case)[2]
        self.assertIsNotNone(gold, "no golden")
        self.assertEqual(md, gold)

    def anchors(self):
        _meta, _html, _md, _amap, rows = converted(case)
        anc = util.load(AREA, case)[3]
        self.assertIsNotNone(anc, "no golden anchors")
        self.assertEqual(rows, anc)

    def universal(self):
        md = converted(case)[2]
        self.assertEqual([], util.universal_problems(md)[:20])
    setattr(Golden, "test_golden_" + safe(case), golden)
    setattr(Golden, "test_anchors_" + safe(case), anchors)
    setattr(Universal, "test_universal_" + safe(case), universal)


for _c in CASES:
    _add_golden(_c)


# ── 2. selectors ────────────────────────────────────────────────────────────

# Everything a theme draws around the article.
CHROME = ("div.sphinxsidebar", "nav.wy-nav-side", "nav.wy-nav-top", "div[role=navigation]",
          "ul.wy-breadcrumbs", "div.rst-footer-buttons", "div[role=contentinfo]", "footer",
          "div.footer", "div.related", "div#searchbox", "div[role=search]",
          "div.language-selection", "div.rst-versions")
# Admonition titles the sphinx opt folds into the callout marker ("> [!NOTE]").
DEFAULT_TITLES = {"Note", "Tip", "Hint", "Important", "Warning", "Attention", "Caution",
                  "Danger", "Error"}


class Selector(unittest.TestCase):
    """The recipe's selector, per version family: it matches exactly one element, it is
    what the default selector list picks, the article comes through whole, and none of the
    theme's chrome does."""


def _add_selector(case):
    def matches(self):
        meta, html, _md, _amap, _rows = converted(case)
        soup, els = article_of(html, meta["selector"])
        self.assertEqual(1, len(els), "%s must match exactly one element" % meta["selector"])
        first = next((s for s in docsbuild.SPHINX_SELECTORS if soup.select(s)), None)
        self.assertEqual(meta["selector"], first,
                         "the default selector list must pick the article")
        rtd = bool(soup.select("nav.wy-nav-side"))
        alabaster = bool(soup.select("div.sphinxsidebar"))
        self.assertNotEqual(rtd, alabaster, "unknown theme")
        self.assertEqual("div[itemprop=articleBody]" if rtd else "div.body[role=main]",
                         meta["selector"])

    def whole_article(self):
        meta, html, md, _amap, _rows = converted(case)
        _soup, els = article_of(html, meta["selector"])
        art = els[0]
        for junk in art.select("a.headerlink, div.language-selection, span.fn-bracket, "
                               "span.backrefs, a.fn-backref, span.label"):
            junk.decompose()
        self.assertEqual([], lost_words(art, md)[:30])

    def no_chrome(self):
        meta, html, md, _amap, _rows = converted(case)
        soup, els = article_of(html, meta["selector"])
        art = els[0]
        inside = " ".join(art.get_text(" ").split())
        for lang in art.select("div.language-selection"):
            inside = inside.replace(" ".join(lang.get_text(" ").split()), "")
        flat = " ".join(re.sub(r"[\[\]*`]", "", md).split())
        leaked = []
        for sel in CHROME:
            for el in soup.select(sel):
                for piece in el.get_text("\n").split("\n"):
                    piece = " ".join(piece.split())
                    if len(piece) < 4 or piece in inside:
                        continue
                    if piece in flat:
                        leaked.append((sel, piece))
        self.assertEqual([], leaked[:10])
        self.assertFalse(md.startswith("English\n"),
                         "the language picker (div.language-selection) is not article text")
        self.assertTrue(md.lstrip("\n").startswith("#"), "a page starts with its title")
        self.assertFalse(md.startswith("\n"), "no blank line before the title")
    setattr(Selector, "test_selector_" + safe(case), matches)
    setattr(Selector, "test_whole_article_" + safe(case), whole_article)
    setattr(Selector, "test_no_chrome_" + safe(case), no_chrome)


for _c in CASES:
    _add_selector(_c)


# ── 3. invariants on every fixture ──────────────────────────────────────────

class Invariants(unittest.TestCase):
    pass


def _add_invariants(case):
    def pre(self):
        meta, html, md, _amap, _rows = converted(case)
        art = article_of(html, meta["selector"])[1][0]
        # A <pre> inside a table cell has no byte-exact home in a GFM table; the goldens
        # say what must happen to it (fenced, between the two halves of the table).
        bad = lost_pre_blocks(art, md)
        self.assertEqual([], [b[:200] for b in bad[:3]],
                         "every <pre> must be a fenced block with its text unchanged")

    def escapes(self):
        md = converted(case)[2]
        bad = backslash_escapes(md)
        self.assertEqual([], bad[:8], "%d lines show a backslash escape" % len(bad))

    def links(self):
        md = converted(case)[2]
        self.assertEqual([], relative_links(md)[:10])

    def nested_links(self):
        md = converted(case)[2]
        bad = [(n, l) for n, l in util.prose_lines(md)
               if re.search(r"\[\[[^\]]*\]\([^)]*\)\]\(", util.strip_code_spans(l))]
        self.assertEqual([], bad[:5], "a link inside a link")

    def headings(self):
        md = converted(case)[2]
        bad = []
        for n, line in util.prose_lines(md):
            if re.match(r"#{7,}", line):
                bad.append((n, "deeper than h6", line))
            m = re.match(r"(#{1,6}) (.*)$", line)
            if not m:
                continue
            text = m.group(2)
            if text.count("`") % 2:
                bad.append((n, "unbalanced code span", line))
            if re.fullmatch(r"\[.*\]\(#[^)]*\)", text):
                bad.append((n, "heading is a link to the table of contents", line))
            if "\uf0c1" in text or "¶" in text:
                bad.append((n, "permalink glyph", line))
        self.assertEqual([], bad[:10])

    def anchors_resolve(self):
        """Every in-page link of the page lands on a recorded anchor: a fragment that
        resolves on the site must resolve in the viewer."""
        meta, html, md, amap, _rows = converted(case)
        art = article_of(html, meta["selector"])[1][0]
        ids = {e.get("id") for e in art.find_all(id=True)}
        missing = []
        for n, line in util.prose_lines(md):
            for m in _LINK.finditer(line):
                t = m.group(1)
                if t.startswith("#") and len(t) > 1 and t[1:] in ids and t[1:] not in amap:
                    missing.append((n, t))
        lost = sorted(i for i in ids if i and i not in amap)
        self.assertEqual([], missing[:10])
        self.assertEqual([], lost[:10], "ids of the article with no anchor recorded")

    def tables(self):
        """A table keeps its shape: every row has as many cells as the delimiter row, and
        no row is padded by more than the widest cell needs."""
        md = converted(case)[2]
        lines = md.split("\n")
        bad = []
        i = 0
        while i < len(lines):
            m = re.match(r"^(\s*(?:>\s?)*)\|(?=[^\n]*-)[-:| ]+\|\s*$", lines[i])
            if not m or i == 0:
                i += 1
                continue
            ncol = lines[i].count("|") - 1
            row_rx = r"^\s*(?:>\s?)*\|.*\|\s*$"
            j = i - 1 if re.match(row_rx, lines[i - 1]) else i
            rows = []
            while j < len(lines) and re.match(row_rx, lines[j]):
                rows.append((j + 1, lines[j]))
                j += 1
            j = max(j, i + 1)
            for n, row in rows:
                cells = len(re.findall(r"(?<!\\)\|", row)) - 1
                if cells != ncol:
                    bad.append((n, "%d cells, %d columns" % (cells, ncol), row[:80]))
            aligned = len(set(display_width(r) for _n, r in rows)) == 1
            if not aligned and not re.fullmatch(r"\s*(?:>\s?)*(\|-{4})+\|\s*", lines[i]):
                bad.append((i + 1, "aligned table with ragged rows", lines[i][:80]))
            i = j
        self.assertEqual([], bad[:8])

    for name, fn in (("pre", pre), ("escapes", escapes), ("links", links),
                     ("nested_links", nested_links), ("headings", headings),
                     ("anchors_resolve", anchors_resolve), ("tables", tables)):
        setattr(Invariants, "test_%s_%s" % (name, safe(case)), fn)


for _c in CASES:
    _add_invariants(_c)


# ── 4. the kernel-doc shape ─────────────────────────────────────────────────

# (case, id, the exact line the id must sit on). The prototype is the heading, as one code
# span, spelled as the site prints it: Sphinx >= 3 writes "void *kmalloc(", Sphinx 1.x/2.x
# wrote "void * kmalloc(" and that is what those versions' pages show.
SIGNATURES = [
    ("v7.2_mm-api", "c.kmalloc", "### `void *kmalloc(size_t size, gfp_t flags)`"),
    ("v7.2_mm-api", "c.kmalloc_array", "### `void *kmalloc_array(size_t n, size_t size, gfp_t flags)`"),
    ("v7.2_mm-api", "c.kvfree", "### `void kvfree(const void *addr)`"),
    ("v7.2_mm-api", "c.get_user", "### `get_user`"),
    ("v7.2_mm-api", "c.kmem_cache_args", "### `struct kmem_cache_args`"),
    ("v7.2_mm-api", "c.kmem_cache_create_usercopy",
     "### `struct kmem_cache *kmem_cache_create_usercopy(const char *name, unsigned int size, "
     "unsigned int align, slab_flags_t flags, unsigned int useroffset, unsigned int usersize, "
     "void (*ctor)(void*))`"),
    ("v7.2_mm-api", "c.fgf_t", "#### `type fgf_t`"),
    ("v7.2_mm-api", "c.vm_fault_reason", "### `enum vm_fault_reason`"),
    ("v7.2_kernel-api", "c.crc8",
     "#### `u8 crc8(const u8 table[CRC8_TABLE_SIZE], const u8 *pdata, size_t nbytes, u8 crc)`"),
    ("v7.2_kernel-api", "c.list_sort",
     "#### `void list_sort(void *priv, struct list_head *head, list_cmp_func_t cmp)`"),
    ("v7.2_driver-basics", "c.kthread_create_on_node",
     "### `struct task_struct *kthread_create_on_node(int (*threadfn)(void *data), void *data, "
     "int node, const char namefmt[], ...)`"),
    ("v7.2_driver-basics", "c.prev_cputime", "### `struct prev_cputime`"),
    ("v7.2_kunit-test", "c.kunit_status", "## `enum kunit_status`"),
    ("v7.2_kunit-test", "c.KUNIT_CASE", "## `KUNIT_CASE`"),
    ("v7.2_kfuncs", "c.bpf_task_acquire",
     "#### `__bpf_kfunc struct task_struct *bpf_task_acquire(struct task_struct *p)`"),
    ("v7.2_vidioc-querycap", "c.V4L.VIDIOC_QUERYCAP", "### `VIDIOC_QUERYCAP`"),
    ("v7.2_vidioc-querycap", "c.V4L.v4l2_capability", "### `type v4l2_capability`"),
    ("v6.1_mm-api", "c.kmalloc", "### `void *kmalloc(size_t size, gfp_t flags)`"),
    ("v6.1_mm-api", "c.get_user", "### `get_user`"),
    ("v5.15_mm-api", "c.kmalloc", "### `void * kmalloc(size_t size, gfp_t flags)`"),
    ("v5.15_mm-api", "c.kvfree", "### `void kvfree(const void *addr)`"),
    ("v5.15_mm-api", "c.get_user", "### `get_user(x, ptr)`"),
    ("v5.15_kunit-test", "c.kunit_case", "## `struct kunit_case`"),
    ("v5.4_mm-api", "c.kmalloc", "### `void * kmalloc(size_t size, gfp_t flags)`"),
    ("v4.19_mm-api", "c.kmalloc", "### `void * kmalloc(size_t size, gfp_t flags)`"),
    ("v4.19_mm-api", "c.access_ok", "### `access_ok(type, addr, size)`"),
    ("v4.19_mm-api", "c.kvfree", "### `void kvfree(const void * addr)`"),
    ("v4.19_kernel-api", "c.crc8", "#### `u8 crc8(const u8 table, u8 * pdata, size_t nbytes, u8 crc)`"),
    ("v4.19_driver-basics", "c.prev_cputime", "### `struct prev_cputime`"),
    ("v4.19_net-kapi", "c.sock_type", "#### `enum sock_type`"),
    ("v4.8_v4l2-dev", "c.v4l2_prio_state", "### `struct v4l2_prio_state`"),
    ("v4.8_v4l2-dev", "c.v4l2_prio_init", "### `void v4l2_prio_init(struct v4l2_prio_state * global)`"),
    ("v4.8_vidioc-querycap", "_CPPv25ioctliiP15v4l2_capability",
     "### `int ioctl(int fd, int request, struct v4l2_capability *argp)`"),
    ("qemu_memory", "c.memory_region_init_io",
     "### `void memory_region_init_io(MemoryRegion *mr, Object *owner, const MemoryRegionOps *ops, "
     "void *opaque, const char *name, uint64_t size)`"),
    ("qemu_memory", "c.MemoryRegionSection", "### `struct MemoryRegionSection`"),
    ("qemu_memory", "c.flatview_cb", "### `flatview_cb`"),
    ("qemu_qemu-img", "cmdoption-qemu-img-h", "### `-h, --help`"),
    ("qemu_qemu-img", "cmdoption-qemu-img-T",
     "### `-T, --trace [[enable=]PATTERN][,events=FILE][,file=FILE]`"),
    ("qemu_qmp-ref", "command-QMP-run-state.query-status", "### `Command query-status (Since: 0.14)`"),
    ("qemu_qmp-ref", "object-QMP-run-state.StatusInfo", "### `Object StatusInfo (Since: 0.14)`"),
    ("qemu_qmp-ref", "event-QMP-run-state.SHUTDOWN", "### `Event SHUTDOWN (Since: 0.12)`"),
]

# (case, id of the object, the labelled sections its body must show, in order, each on a
# line of its own exactly as the site labels it).
SECTIONS = [
    ("v7.2_mm-api", "c.get_user", ["**Parameters**", "**Context**", "**Description**", "**Return**"]),
    ("v7.2_mm-api", "c.kmalloc", ["**Parameters**", "**Description**"]),
    ("v7.2_mm-api", "c.kvfree", ["**Parameters**", "**Description**", "**Context**"]),
    ("v7.2_mm-api", "c.kfree_sensitive", ["**Parameters**", "**Description**", "**Note**"]),
    ("v7.2_mm-api", "c.kmem_cache_args", ["**Definition**:", "**Members**", "**Description**"]),
    ("v7.2_mm-api", "c.vm_fault_reason", ["**Constants**"]),
    ("v7.2_kunit-test", "c.kunit_case", ["**Definition**:", "**Members**", "**Description**", "**Example**"]),
    ("v4.19_mm-api", "c.vfree", ["**Parameters**", "**Description**", "**NOTE**"]),
    ("v4.19_mm-api", "c.mempool_alloc", ["**Parameters**", "**Description**", "**Note**"]),
    ("v4.19_driver-basics", "c.prev_cputime", ["**Definition**", "**Members**", "**Description**"]),
    ("v4.19_net-kapi", "c.sock_type", ["**Constants**", "**Description**"]),
    ("v4.8_v4l2-dev", "c.v4l2_prio_state", ["**Definition**", "**Members**", "**Description**"]),
    ("qemu_memory", "c.flatview_cb", ["**Syntax**", "**Parameters**", "**Return**"]),
    ("qemu_memory", "c.memory_region_init_io", ["**Parameters**", "**Description**"]),
]


class KernelDoc(unittest.TestCase):
    def test_signature_headings(self):
        bad = []
        for case, anchor, want in SIGNATURES:
            _meta, _html, md, amap, _rows = converted(case)
            lines = md.split("\n")
            got = lines[amap[anchor] - 1] if anchor in amap else "(no anchor %s)" % anchor
            if got != want:
                bad.append((case, anchor, got, want))
        self.assertEqual([], bad)

    def test_labelled_sections(self):
        bad = []
        for case, anchor, labels in SECTIONS:
            _meta, _html, md, amap, _rows = converted(case)
            lines = md.split("\n")
            if anchor not in amap:
                bad.append((case, anchor, "no anchor"))
                continue
            start = amap[anchor]
            end = next((k for k in range(start, len(lines)) if re.match(r"#{1,6} ", lines[k])),
                       len(lines))
            body = lines[start:end]
            pos = -1
            for lab in labels:
                try:
                    pos = body.index(lab, pos + 1)
                except ValueError:
                    bad.append((case, anchor, "no line %r after the previous label" % lab))
                    break
        self.assertEqual([], bad)

    def test_one_entry_per_parameter(self):
        """Under a function heading, "Parameters" lists exactly the prototype's parameters,
        one bullet each, spelled as in the prototype."""
        bad = []
        checked = 0
        for case in CASES:
            md = converted(case)[2]
            lines = md.split("\n")
            for k, line in enumerate(lines):
                m = re.match(r"#{1,6} `(.*\))`$", line)
                if not m:
                    continue
                sig = m.group(1)
                if sig.count("(") != sig.count(")"):
                    # Sphinx 1.x could not parse a function-pointer parameter and the site
                    # itself prints "int (*cmp) (void *priv, ..." with a parenthesis missing
                    continue
                args = split_args(sig)
                if args is None or args in ([], ["void"]):
                    continue
                end = next((j for j in range(k + 1, len(lines))
                            if re.match(r"#{1,6} ", lines[j])), len(lines))
                body = lines[k + 1:end]
                if "**Parameters**" not in body:
                    continue
                p0 = body.index("**Parameters**")
                p1 = next((j for j in range(p0 + 1, len(body))
                           if re.fullmatch(r"\*\*[A-Za-z ]+\*\*:?", body[j])), len(body))
                bullets = [re.match(r"- \*\*`(.*)`\*\*$", b).group(1)
                           for b in body[p0 + 1:p1] if re.match(r"- \*\*`(.*)`\*\*$", b)]
                checked += 1
                if len(bullets) != len(args):
                    bad.append((case, k + 1, "%d bullets for %d parameters" % (len(bullets), len(args)),
                                line[:90]))
                    continue
                # Sphinx >= 3 pages print each parameter exactly as the prototype does.
                if case.split("_")[0] in ("v7.2", "v6.1", "qemu"):
                    for a, b in zip(args, bullets):
                        if plain(a) != plain(b):
                            bad.append((case, k + 1, "%r listed as %r" % (a, b), line[:60]))
        self.assertGreater(checked, 30)
        self.assertEqual([], bad[:10])

    def test_prototype_spacing(self):
        """No signature with spaces lost ("void*kmalloc", "size_tsize") or invented
        ("kmalloc ( size_t size )"), on pages built by Sphinx >= 3."""
        bad = []
        for case in CASES:
            if case.split("_")[0] not in ("v7.2", "v6.1", "qemu"):
                continue
            meta, html, md, amap, _rows = converted(case)
            art = article_of(html, meta["selector"])[1][0]
            lines = md.split("\n")
            for dt in art.select("dl.c > dt.sig[id]"):
                if dt["id"] not in amap:
                    bad.append((case, dt["id"], "no anchor"))
                    continue
                for a in dt.select("a.headerlink"):
                    a.decompose()
                site = " ".join(dt.get_text().replace("\xa0", " ").split())
                line = lines[amap[dt["id"]] - 1]
                m = re.match(r"#{1,6} `(.*)`$", line)
                if not m or m.group(1) != site:
                    bad.append((case, dt["id"], line, site))
        self.assertEqual([], bad[:10])

    def test_definition_is_a_code_block(self):
        """kernel-doc "Definition" of a struct: the member listing, fenced, verbatim."""
        for case, text in (("v7.2_mm-api", "struct kmem_cache_args {\n    unsigned int align;"),
                           ("v4.19_driver-basics", "struct prev_cputime {\n#ifndef CONFIG_VIRT_CPU_ACCOUNTING_NATIVE;\n  u64 utime;"),
                           ("qemu_memory", "struct MemoryRegionSection {\n    Int128 size;")):
            blocks = [t for _n, _i, t in fenced_blocks(converted(case)[2])]
            self.assertTrue(any(b.startswith(text) for b in blocks), case)

    def test_field_blocks(self):
        """virt/kvm/api: Capability / Architectures / Type / Parameters / Returns, each a
        bold label with its value on the same line, in the page's order."""
        for case in ("v7.2_kvm-api", "v5.15_kvm-api"):
            _meta, _html, md, amap, _rows = converted(case)
            lines = md.split("\n")
            n = amap["kvm-create-vm"]
            self.assertEqual("### 4.2 KVM_CREATE_VM", lines[n - 1])
            got = [l for l in lines[n:n + 12] if l]
            self.assertEqual(["**Capability:** basic", "**Architectures:** all",
                              "**Type:** system ioctl",
                              "**Parameters:** machine type identifier (KVM_VM_*)",
                              "**Returns:** a VM fd that can be used to control the new virtual machine."],
                             got[:5], case)

    def test_old_field_list_table(self):
        """Sphinx 1.x wrote a field list as table.field-list; it must read like the new one."""
        md = converted("v4.19_workqueue")[2]
        self.assertIn("**Date:** September, 2010\n", md)
        self.assertNotIn("| Date: |", md)
        self.assertNotIn("tj @ kernel", md)

    def test_footnotes(self):
        """A footnote reads as on the site, in every docutils generation (table.footnote,
        dl.footnote, aside.footnote): the reference is "[[N]](#<footnote id>)", the footnote
        is one paragraph opening "[[N](#<reference id>)] " where the site prints it, both ids
        are recorded on those lines, the site's number is kept, and pandoc's own footnote
        syntax (an empty "[^1]:" at the end of the page) is not left behind."""
        bad = []
        for case, num, ref_id, def_id in (("v7.2_kvm-api", "3", "id22", "id23"),
                                          ("v7.2_vidioc-querycap", "1", "id1", "f1"),
                                          ("v4.8_vidioc-querycap", "1", "id1", "f1"),
                                          ("qemu_sriov", "1", "id1", "id2")):
            _meta, _html, md, amap, _rows = converted(case)
            lines = md.split("\n")
            ref = "[[%s]](#%s)" % (num, def_id)
            start = "[[%s](#%s)] " % (num, ref_id)
            defs = [n for n, l in enumerate(lines, 1) if l.startswith(start) and len(l) > len(start)]
            refs = [n for n, l in enumerate(lines, 1) if ref in l]
            if len(defs) != 1:
                bad.append((case, "no footnote paragraph opening %r" % start))
            elif amap.get(def_id) != defs[0]:
                bad.append((case, "id %s is not on the footnote (line %d)" % (def_id, defs[0])))
            if not refs:
                bad.append((case, "no reference %r" % ref))
            elif amap.get(ref_id) not in refs:
                bad.append((case, "id %s is not on a line holding the reference" % ref_id))
            if re.search(r"(?m)^\[\^\d+\]:\s*$", md) or "[^" in md:
                bad.append((case, "pandoc footnote syntax left in the page"))
        self.assertEqual([], bad)

    def test_table_cells_keep_inline_markup(self):
        """Inside a table cell, code stays code and nothing gains spaces."""
        md = converted("v7.2_vidioc-querycap")[2]
        self.assertIn("| `driver`[16] |", md)
        self.assertIn("must clear the `V4L2_CAP_VIDEO_OVERLAY` flag", md)
        self.assertNotIn("driver \\[16\\]", md)
        md = converted("v5.4_ioctl-number")[2]
        self.assertNotIn("< <http", md)
        md = converted("v7.2_abi-stable")[2]
        self.assertIn("\n**/dev/fw[0-9]+**\n", md)

    def test_table_with_code_row_stays_a_table(self):
        md = converted("v4.8_vidioc-querycap")[2]
        self.assertIn("| __u8 | `driver`[16] | Name of the driver", md.replace("\\_", "_"))
        self.assertIn("``` c\n#define KERNEL_VERSION(a,b,c) (((a) << 16) + ((b) << 8) + (c))\n\n"
                      "__u32 version = KERNEL_VERSION(0, 8, 1);\n", md)

    def test_non_latin_text(self):
        md = converted("v7.2_zh_CN-coding-style")[2]
        self.assertTrue(md.startswith("# Linux 内核代码风格\n"))
        self.assertIn("## 1) 缩进", md)
        self.assertIn("> 以上主从、黑白名单规则不适用于中文文档，请勿更改中文术语！", md)
        md = converted("v4.19_zh_CN-coding-style")[2]
        self.assertTrue(md.startswith("# Linux 内核代码风格\n"))
        md = converted("v7.2_index")[2]
        for word in ("中文翻译", "繁體中文翻譯", "日本語訳", "한국어 번역", "Traducción al español"):
            self.assertIn("[%s](https://www.kernel.org/doc/html/v7.2/translations/" % word, md)

    def test_ascii_art_unchanged(self):
        """The diagram's columns line up only if its leading whitespace survives."""
        md = converted("v7.2_workqueue")[2]
        self.assertIn("```\nTIME IN MSECS  EVENT\n0              w0 starts and burns CPU\n"
                      "5              w0 sleeps\n", md)
        md = converted("qemu_memory")[2]
        self.assertIn("```\nsystem_memory: container@0-2^48-1\n |\n"
                      " +---- lomem: alias@0-0xdfffffff ---> #ram (0-0xdfffffff)\n |\n", md)
        md = converted("v7.2_kvm-api")[2]
        self.assertIn("```\nbits:  |  31 ... 28  | 27 ... 24 | 23  ... 16 | 15 ... 0 |\n"
                      "field: | vcpu2_index | irq_type  | vcpu_index |  irq_id  |\n```", md)

    def test_kernel_parameters_literal_block(self):
        """One giant <pre> since v4.x: a fenced block, 8-space indentation and the
        continuation lines' 24 spaces intact (never a table, never re-wrapped)."""
        for case in ("v7.2_kernel-parameters", "v4.19_kernel-parameters"):
            blocks = [t for _n, _i, t in fenced_blocks(converted(case)[2])]
            self.assertTrue(any(re.search(r"(?m)^        M68k    M68k architecture is enabled\.\n"
                                          r"                        These options have more", b)
                                or re.search(r"(?m)^M68k    M68k architecture is enabled\.\n"
                                             r"                These options have more", b)
                                for b in blocks), case)


# ── 5. search for an API and land on it ─────────────────────────────────────

class Inventory(unittest.TestCase):
    """objects.inv -> an anchor on the line that names the entry."""

    def test_sample_v7_2(self):
        d = os.path.join(DIR, "inv_v7.2")
        with open(os.path.join(d, "sample.tsv"), encoding="utf-8") as fh:
            rows = [l.rstrip("\n").split("\t") for l in fh if l.strip()]
        self.assertEqual(300, len(rows))
        self.assertGreaterEqual(len({r[2] for r in rows}), 60)
        kinds = collections.Counter(r[1] for r in rows)
        for k in ("c:function", "c:macro", "c:struct", "c:type", "c:enum", "std:label"):
            self.assertGreaterEqual(kinds[k], 20, k)
        miss = []
        for name, kind, page, frag, disp in rows:
            _html, md, amap = converted_file(
                os.path.join(d, page.replace("/", "__")),
                "https://www.kernel.org/doc/html/v7.2/" + page)
            why = inventory_miss(name, kind, frag, disp, amap, md.split("\n"))
            if why:
                n = amap.get(frag)
                miss.append("%s %s %s#%s: %s%s" % (
                    kind, name, page, frag, why,
                    " (line %d: %r)" % (n, md.split("\n")[n - 1][:60]) if n else ""))
        self.assertEqual([], miss, "%d of %d entries" % (len(miss), len(rows)))

    def test_qemu_cmdoptions(self):
        """Every std:cmdoption of QEMU's objects.inv lands on a line holding the option."""
        d = os.path.join(DIR, "qemu_full")
        with open(os.path.join(d, "inventory.tsv"), encoding="utf-8") as fh:
            rows = [l.rstrip("\n").split("\t") for l in fh if l.strip()]
        n = 0
        miss = []
        for name, kind, page, frag, disp in rows:
            if kind not in INV_KINDS:
                continue
            _html, md, amap = converted_file(os.path.join(d, page.replace("/", "__")),
                                             "https://www.qemu.org/docs/master/" + page)
            n += kind == "std:cmdoption"
            why = inventory_miss(name, kind, frag, disp, amap, md.split("\n"))
            if why:
                miss.append("%s %s %s#%s: %s" % (kind, name, page, frag, why))
        self.assertEqual(308, n)
        self.assertEqual([], miss[:20], "%d misses" % len(miss))

    @unittest.skipUnless(os.environ.get("DOCS_SITE_DIR") and os.environ.get("DOCS_OBJECTS_INV"),
                         "set DOCS_SITE_DIR and DOCS_OBJECTS_INV to check a full build")
    def test_full_build_inventory(self):
        site = os.path.expanduser(os.environ["DOCS_SITE_DIR"])
        with open(os.path.expanduser(os.environ["DOCS_OBJECTS_INV"]), "rb") as fh:
            inv = docsbuild.read_inventory(fh.read())
        cache = {}
        total = collections.Counter()
        miss = collections.defaultdict(list)
        for name, kind, uri, disp in inv:
            page, _, frag = uri.partition("#")
            if page.endswith("/"):
                page += "index.html"
            if kind not in INV_KINDS or not frag or not page.endswith(".html"):
                continue
            base = os.path.join(site, page[:-5])
            total[kind] += 1
            if not os.path.exists(base + ".md"):
                miss["page not built"].append("%s %s %s" % (kind, name, page))
                continue
            if base not in cache:
                with open(base + ".md", encoding="utf-8") as fh:
                    cache[base] = (read_anc(base + ".anc"), fh.read().split("\n"))
            why = inventory_miss(name, kind, frag, disp, *cache[base])
            if why:
                miss[why].append("%s %s %s#%s" % (kind, name, page, frag))
        report = ["%s: %d (e.g. %s)" % (why, len(v), "; ".join(v[:3]))
                  for why, v in sorted(miss.items(), key=lambda kv: -len(kv[1]))]
        self.assertEqual([], report, "of %d entries %s" % (sum(total.values()), dict(total)))

    @unittest.skipUnless(os.environ.get("DOCS_SITE_DIR"),
                         "set DOCS_SITE_DIR to check every page of a full build")
    def test_full_build_pages(self):
        site = os.path.expanduser(os.environ["DOCS_SITE_DIR"])
        counts = collections.Counter()
        first = {}
        pages = 0
        for root, _dirs, files in os.walk(site):
            for f in files:
                if not f.endswith(".md"):
                    continue
                pages += 1
                p = os.path.join(root, f)
                with open(p, encoding="utf-8") as fh:
                    md = fh.read()
                probs = [(n, what) for n, what, _l in util.universal_problems(md)]
                probs += [(n, "backslash escape") for n, _l in backslash_escapes(md)]
                if md.startswith("English\n"):
                    probs.append((1, "language picker"))
                if md.startswith("\n"):
                    probs.append((1, "blank first line"))
                probs += [(n, "heading is a link to the table of contents")
                          for n, l in util.prose_lines(md)
                          if re.fullmatch(r"#{1,6} \[.*\]\(#[^)]*\)", l)]
                probs += [(n, "empty footnote definition") for n, l in util.prose_lines(md)
                          if re.fullmatch(r"\[\^\d+\]:\s*", l)]
                for n, what in probs:
                    counts[what] += 1
                    first.setdefault(what, "%s:%d" % (os.path.relpath(p, site), n))
        self.assertGreater(pages, 0)
        self.assertEqual([], ["%s: %d lines (first %s)" % (w, c, first[w])
                              for w, c in counts.most_common()], "%d pages" % pages)


# ── 6. QEMU ─────────────────────────────────────────────────────────────────

class Qemu(unittest.TestCase):
    INVOCATION = os.path.join(DIR, "qemu_full", "system__invocation.html")
    URL = "https://www.qemu.org/docs/master/system/invocation.html"

    def options(self):
        """(section id, option as typed) for every option system/invocation documents: the
        terms of the definition lists that are direct children of a section."""
        with open(self.INVOCATION, encoding="utf-8") as fh:
            soup = BeautifulSoup(fh.read(), "lxml")
        art = soup.select_one("div[itemprop=articleBody]")
        out = []
        for sec in art.find_all("section"):
            for dl in sec.find_all("dl", recursive=False):
                for dt in dl.find_all("dt", recursive=False):
                    text = " ".join(dt.get_text().split())
                    if text.startswith("-"):
                        out.append((sec.get("id"), text))
        return out

    def test_invocation_options_are_headings(self):
        """`-device driver[,prop=value[,...]]`, `-enable-kvm`, `-drive option[,option[,...]]]`:
        each is a heading holding the option exactly as typed, so it is in the table of
        contents and a search for "-enable-kvm" lands on it."""
        opts = self.options()
        self.assertGreater(len(opts), 200)
        for must in ("-device driver[,prop=value[,...]]", "-enable-kvm",
                     "-drive option[,option[,option[,...]]]", "-h", "-S"):
            self.assertIn(must, [o for _s, o in opts])
        _html, md, _amap = converted_file(self.INVOCATION, self.URL)
        headings = {m.group(1) for m in re.finditer(r"(?m)^#{2,6} `(.*)`$", md)}
        missing = [o for _s, o in opts if o not in headings]
        self.assertEqual([], missing[:8], "%d of %d options are not headings"
                         % (len(missing), len(opts)))

    def test_invocation_options_verbatim(self):
        """Whatever shape they take, every option's text is on the page exactly as typed, in
        one code span (brackets, commas and '|' untouched)."""
        _html, md, _amap = converted_file(self.INVOCATION, self.URL)
        spans = set(re.findall(r"`([^`\n]+)`", md))
        missing = [o for _s, o in self.options() if o not in spans]
        self.assertEqual([], missing[:8])

    def test_invocation_whole_page(self):
        html, md, _amap = converted_file(self.INVOCATION, self.URL)
        art = BeautifulSoup(html, "lxml").select_one("div[itemprop=articleBody]")
        self.assertEqual([], lost_words(art, md)[:20])
        self.assertEqual([], [b[:120] for b in lost_pre_blocks(art, md)][:3])
        self.assertEqual([], util.universal_problems(md)[:10])

    def test_qapi_reference(self):
        md = converted("qemu_qmp-ref")[2]
        for line in ("### `Command query-status (Since: 0.14)`", "**Return:** [`StatusInfo`](#object-QMP-run-state.StatusInfo)",
                     "### `Object StatusInfo (Since: 0.14)`", "**Members:**",
                     "- **running** (`boolean`) – true if all VCPUs are runnable, false if not runnable",
                     "### `Enum QapiErrorClass (Since: 1.2)`", "**Values:**",
                     "## Introduction", "## VM run state"):
            self.assertIn("\n" + line + "\n", "\n" + md)

    def test_monitor_commands(self):
        md = converted("qemu_monitor")[2]
        for line in ("- **`help` or `?` [*cmd*]**", "- **`commit`**", "- **`quit` or `q`**"):
            self.assertIn("\n" + line + "\n", md.replace("\\[", "[").replace("\\]", "]"))

    def test_table_captions(self):
        """Sphinx >= 7.2 with sphinx_rtd_theme draws the permalink as U+F0C1."""
        md = converted("qemu_i386-cpu")[2]
        self.assertIn("\n**x86-64 ABI compatibility levels**\n", md)
        self.assertNotIn("\uf0c1", md)

    def test_option_list(self):
        md = converted("qemu_vhost-user")[2]
        self.assertIn("\n- **`--socket-path=PATH`**\n", md)
        self.assertIn("\n- **`--print-capabilities`**\n", md)


if __name__ == "__main__":
    unittest.main()
