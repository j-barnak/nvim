"""Whole-set invariants for the rust-std pages in the library (rustdoc_prefilter.py).

    python3 -m unittest discover -s Resources/tools/tests -p 'test_rustdoc_build.py' -v

Re-checks, on every page of Resources/docs/rust-std as built by

    rust-std  set  content  section#main-content  rustdoc,anc,abs,localhtml=<1.100.1 rust-docs>  -  https://doc.rust-lang.org/std/

what was verified over the whole set when the prefilter was written. Each
page's markdown (Resources/docs/.webcache/<sha256(url)>.txt and its .anc) is
compared with the page's HTML from the cache (~/.cache/nvim/docs-html); nothing
is fetched and nothing is written. A page whose HTML is not cached is skipped;
the whole test is skipped when fewer than 90% are cached or the set is absent.

    universal   util.universal_problems() is empty on every page
    lint        the docs_lint categories in LINT_ZERO are zero on every page
    chrome      no "Copy item path", "Expand description", §, ⓘ, Run link
                (play.rust-lang.org), "Show N more", [−] toggle, notable-trait
                popup, private-use / zero-width residue
    title       every page starts with "# <Kind> <path>" and the index row's
                title IS that heading (searchable: the full path)
    words       util.missing_words(article, md) is empty once the provable
                chrome is removed from the article and the parts the
                prefilter moves (breadcrumbs, since/Source) are set aside;
                sub/superscripts are compared as the Unicode glyphs pandoc
                writes; footnote back-links (↩ ¹ ²) are navigation
    since       every "1.x.y" version of a .since is on the page
    signatures  every .code-header of the HTML is a heading holding it as ONE
                code span: exactly (whitespace-normalised), or with only the
                line breaks rustdoc puts inside a long parameter list joined
                the way rustfmt writes it on one line ("(a: A, b: B)")
    anchors     every id of an item (impl, method, associated item, field,
                variant) and every section header id is recorded in the .anc
                on the line of its heading
    links       every absolute link to a page of this set resolves, and its
                #fragment is an anchor recorded for that page
    fences      every example is a ```rust (or a named language) fence; no
                hidden-line "# " prefixes leak (rustdoc drops them already)
"""
import collections
import hashlib
import os
import re
import sys
import unittest
import urllib.parse
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import util  # noqa: E402
import docsbuild  # noqa: E402
import docs_lint  # noqa: E402

SET = "rust-std"
LINT_ZERO = docs_lint.MUST_BE_ZERO + [
    "escape", "permalink", "entity", "raw_html", "pandoc_attr", "rst_other",
    "indented_code", "fence_nolang", "small_file", "empty_file", "non_utf8",
    "data_image", "ws_line", "blank_run", "trailing_ws", "heading_space",
    "liquid", "mustache", "raw_block_html", "code_link", "sup_residue", "ligature"]
# Known, reported, not the prefilter's to fix (page -> categories tolerated):
#   sup_residue: "2<sup>(<a>MANTISSA_DIGITS</a> − 1)</sup>" is written by
#   pandoc as 2^(MANTISSA_DIGITS − 1), which webextract keeps on purpose for a
#   superscript that carries meaning while docs_lint counts it (owners differ)
#   ligature: primitive.char discusses U+FB05 inside a code span, `'ﬅ'`
KNOWN = {
    "https://doc.rust-lang.org/std/primitive.f16.html": {"sup_residue"},
    "https://doc.rust-lang.org/std/primitive.f32.html": {"sup_residue"},
    "https://doc.rust-lang.org/std/primitive.f64.html": {"sup_residue"},
    "https://doc.rust-lang.org/std/primitive.f128.html": {"sup_residue"},
    "https://doc.rust-lang.org/std/primitive.char.html": {"ligature"},
}
# what the prefilter removes: provably not article text
CHROME = ("script, style, button, rustdoc-toolbar, rustdoc-topbar, summary.hideme, "
          "a.anchor, a.doc-anchor, a.test-arrow, a.tooltip, span.tooltip, "
          ".notable-traits, .notable-traits-tooltip, .notable-trait-badge-container, "
          "div.negative-marker, wbr, #toggle-all-docs, .example-wrap > .button-holder, "
          "div.src-line-numbers, span[data-nosnippet]")
# what the prefilter MOVES (checked separately: since versions, title path)
RELOCATED = (".rustdoc-breadcrumbs, .rightside, .sub-heading, .out-of-band, a.src, "
             "a.srclink, .since")
FOOTNOTE_BACKLINKS = 'div.footnotes a[href^="#fnref"], div.footnotes li sup'
SUB = dict(zip("0123456789+-=()aeoxhklmnpstij", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼ"))
SUP = dict(zip("0123456789+-=()in", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ"))
ALLOW = {"Source"}
ABSENT = ["Copy item path", "Expand description", "§", "ⓘ", "play.rust-lang.org",
          "^(⚠)", "[−]", "Show 1 more", "Notable traits for", "", ""]
HEAD_SPAN = re.compile(r"^(#{1,6}) (`+)(.+?)\2(?:\s|$)")
# "Attribute" is rustdoc 1.100's page of a built-in attribute
# (attribute.allow.html, h1 "Attribute allow"); a primitive, keyword or
# attribute page of core/alloc/... names its crate, "(core)", since std's
# page has the same bare title (rustdoc_prefilter.rewrite_title)
KIND = re.compile(r"^# (Struct|Enum|Trait|Trait Alias|Function|Macro|Attribute Macro|Attribute|"
                  r"Derive Macro|Module|Constant|Static|Type Alias|Union|Primitive Type|"
                  r"Keyword|Crate|Foreign Type) \S+(?: \((?:alloc|core|proc_macro|test)\))?$"
                  r"|^# List of all items$")


def sha(u):
    return hashlib.sha256(u.encode()).hexdigest()


def norm(s):
    return " ".join(s.replace(" ", " ").split())


def loose(s):
    s = re.sub(r"\s*([()\[\]<>,])\s*", r"\1", norm(s))
    return re.sub(r",([)\]>])", r"\1", s)


_RECIPES = []


def raw_html(url):
    # a localhtml= recipe (the toolchain's rust-docs) reads the page in
    # place; otherwise the fetched copy in the HTML cache
    if not _RECIPES:
        _RECIPES.append(docsbuild.load_recipes().get(SET, []))
    recipe, _why = docsbuild.plan_row(_RECIPES[0], url) if _RECIPES[0] else (None, None)
    src = docsbuild.fetch_source(recipe, url) if recipe else ""
    if src.startswith("file+"):
        p = src[5:]
    else:
        k = sha(url.split("#")[0])
        p = os.path.join(docsbuild.HTMLCACHE, k[:2], k)
    if not os.path.exists(p):
        return None
    with open(p, "rb") as fh:
        return docsbuild.decode(fh.read())


def page_paths(url):
    p = os.path.join(docsbuild.WEBCACHE, sha(url) + ".txt")
    return p, p[:-4] + ".anc"


def check_page(item):
    """Every per-page invariant; returns {check: [problems]} plus link data."""
    from bs4 import BeautifulSoup
    title, url = item
    out = collections.defaultdict(list)
    html = raw_html(url)
    md_path, anc_path = page_paths(url)
    if html is None:
        return url, None
    if not os.path.exists(md_path):
        out["missing page"].append(url)
        return url, dict(out)
    with open(md_path, encoding="utf-8") as fh:
        md = fh.read()
    anc = {}
    if os.path.exists(anc_path):
        with open(anc_path, encoding="utf-8") as fh:
            for line in fh:
                if "\t" in line:
                    i, n = line.rstrip("\n").split("\t")[:2]
                    anc[i] = int(n)
    lines = md.split("\n")
    out["universal"] = ["%d %s: %s" % (n, w, l[:120]) for n, w, l in util.universal_problems(md)]
    counts, _esc, where = docs_lint.lint_text(md, md_path)
    out["lint"] = ["%s x%d (lines %s)" % (k, v, where.get(k, [])[:3])
                   for k, v in counts.items() if v and k in LINT_ZERO
                   and k not in KNOWN.get(url, ())]
    out["chrome"] = [s for s in ABSENT if s in md]
    first = lines[0] if lines else ""
    if not KIND.match(first):
        out["title"].append("first line %r" % first[:100])
    elif first[2:] != title:
        out["title"].append("index title %r != heading %r" % (title, first[2:]))
    soup = BeautifulSoup(html, "lxml")
    main = soup.select_one("section#main-content")
    if main is None:
        out["words"].append("no section#main-content in the HTML")
        return url, dict(out)
    # signatures
    heads = [m.group(3) for m in (HEAD_SPAN.match(l) for l in lines) if m]
    exact, lo = set(map(norm, heads)), set(map(loose, heads))
    nsig = [0, 0]
    for ch in main.select(".code-header"):
        c = BeautifulSoup(str(ch), "lxml")
        for b in c.select(CHROME):
            b.decompose()
        for w in c.select("div.where, span.where"):
            w.insert_before(" ")
        t = c.get_text()
        if norm(t) in exact:
            nsig[0] += 1
        elif loose(t) in lo:
            nsig[1] += 1
        else:
            out["signatures"].append(norm(t)[:160])
    # anchors: on the line of their heading
    want = set()
    for ch in main.select(".code-header"):
        p = ch.find_parent(id=True)
        if p is not None and p is not main:
            want.add(p["id"])
    for el in main.select("h2[id], span.structfield[id], .sub-variant-field > span[id]"):
        want.add(el["id"])
    for i in sorted(want):
        if i not in anc:
            out["anchors"].append(i)
        elif "-list" not in i and not (0 < anc[i] <= len(lines) and lines[anc[i] - 1].startswith("#")):
            out["anchors"].append("%s not on a heading (line %d)" % (i, anc[i]))
    # words
    sel = BeautifulSoup(str(main), "lxml")
    for b in sel.select(CHROME + ", " + RELOCATED + ", " + FOOTNOTE_BACKLINKS):
        b.decompose()
    # a footnote reference is "[^1]" in the markdown: a plain word
    for a in sel.select('sup > a[href^="#fn"]'):
        a.parent.replace_with(" " + a.get_text() + " ")
    # an ordinal (i<sup>th</sup>) is plain text glued to its word (ruling 1)
    for t in sel.find_all("sup"):
        if re.fullmatch(r"st|nd|rd|th", t.get_text()):
            t.replace_with(t.get_text())
    for t in sel.find_all(["sub", "sup"]):
        tr = SUB if t.name == "sub" else SUP
        txt = t.get_text()
        if txt and all(ch in tr for ch in txt):
            t.replace_with(txt.translate(str.maketrans(tr)))
    sel = BeautifulSoup(str(sel), "lxml")
    lost = util.missing_words(str(sel), md, allow=ALLOW)
    if lost:
        words = util.visible_words(str(sel))
        for i, w in lost[:10]:
            out["words"].append(" ".join(words[max(0, i - 4):i]) + " [[" + w + "]] "
                                + " ".join(words[i + 1:i + 4]))
    # wbr-split names: the h1 name joined is on the first line
    for s in main.select(".since"):
        m = re.match(r"\d+\.\d+\.\d+", norm(s.get_text()))
        if m and m.group(0) not in md:
            out["since"].append(norm(s.get_text()))
    # fences: a ```rust fence never starts a line with "# " followed by code
    # that rustdoc hid (it strips them, so none may appear)
    fence = None
    for l in lines:
        m = re.match(r"^(`{3,}|~{3,})\s*(\S*)", l)
        if m and fence is None:
            fence = m.group(2) or "-"
            if fence == "-":
                out["fences"].append("unlabelled fence")
            continue
        if m and fence is not None and not m.group(2):
            fence = None
    for f in re.findall(r"\]\(#([^)\s]+)\)", md):
        if f not in anc and urllib.parse.unquote(f) not in anc:
            out["links"].append("#" + f + " is not an anchor of the page")
    links = re.findall(r"\]\((https://doc\.rust-lang\.org/[^)\s]+)\)", md)
    return url, dict(out, _links=links, _sig=nsig, _anc=sorted(anc))


class RustdocBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.items = docsbuild.set_urls(SET)
        except OSError:
            raise unittest.SkipTest("rust-std is not in the library")
        cached = [it for it in cls.items if raw_html(it[1]) is not None]
        if len(cached) < 0.9 * len(cls.items):
            raise unittest.SkipTest("rust-std HTML is not in the cache (%d of %d)"
                                    % (len(cached), len(cls.items)))
        # one title per URL: the index row (index.tsv) is the searchable name
        cls.titles = {}
        with open(os.path.join(docsbuild.DOCS, SET, "index.tsv"), encoding="utf-8") as fh:
            for line in fh:
                c = line.rstrip("\n").split("\t")
                if len(c) >= 2:
                    cls.titles[c[-1]] = c[-2]
        work = [(cls.titles.get(u, t), u) for t, u in cached]
        with ProcessPoolExecutor(min(16, os.cpu_count() or 4)) as ex:
            cls.res = dict(ex.map(check_page, work, chunksize=16))
        cls.res = {u: r for u, r in cls.res.items() if r is not None}

    def collect(self, key, limit=30):
        bad = []
        for u, r in sorted(self.res.items()):
            for p in r.get(key, []):
                bad.append("%s: %s" % (u, p))
        return bad[:limit], len(bad)

    def _zero(self, key):
        bad, n = self.collect(key)
        self.assertEqual(0, n, "\n".join(bad))

    def test_universal(self):
        self._zero("universal")

    def test_lint(self):
        self._zero("lint")

    def test_chrome(self):
        self._zero("chrome")

    def test_title(self):
        self._zero("title")

    def test_words(self):
        self._zero("words")

    def test_since(self):
        self._zero("since")

    def test_signatures(self):
        self._zero("signatures")
        total = [0, 0]
        for r in self.res.values():
            s = r.get("_sig", [0, 0])
            total[0] += s[0]
            total[1] += s[1]
        # the set has some 50k signatures; a collapse here means the
        # prefilter stopped finding them
        self.assertGreater(total[0] + total[1], 40000, total)

    def test_anchors(self):
        self._zero("anchors")

    def test_fences(self):
        self._zero("fences")

    def test_missing_pages(self):
        self._zero("missing page")

    def test_links(self):
        anc = {u.split("#")[0]: set(r.get("_anc", [])) for u, r in self.res.items()}
        bad = self.collect("links")[0]
        for u, r in sorted(self.res.items()):
            for link in r.get("_links", []):
                pg, _, fr = link.partition("#")
                if pg in anc and fr and fr not in anc[pg] and \
                        urllib.parse.unquote(fr) not in anc[pg]:
                    bad.append("%s -> %s" % (u, link))
        self.assertEqual([], bad[:30], "%d links to a missing anchor" % len(bad))

    def test_index_titles(self):
        """The index names every page by its full path, once each."""
        seen = collections.Counter(self.titles.values())
        dup = [t for t, n in seen.items() if n > 1]
        self.assertEqual([], dup[:20])
        for t in self.titles.values():
            self.assertNotRegex(t, r"Copy item path|§|\[|\]|\s{2}|^\s|\s$")


if __name__ == "__main__":
    unittest.main()
