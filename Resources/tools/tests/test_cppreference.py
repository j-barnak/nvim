"""Tests for the offline cppreference set: the prefilter's rules one by one
(hand-cut HTML in, exact markdown out) and golden pages.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_cppreference.py' -v

Fixtures (fixtures/cppreference/):
    <case>.html   the archive page (PeterFeicht/cppreference-doc v20250209,
                  html-book), whole, or cut down to the sections named in the
                  json's "notes" when the whole page is too long to review
    <case>.json   {"url", "page" (path under en/), "source", "notes"}
    <case>.md     golden, read line by line against the page
    <case>.anc    golden anchors (id<TAB>line)
    known.txt     every page path in the archive, so a link resolves the same
                  way here as in a build (a link to a page that is not in the
                  archive becomes plain text)

A page is converted with cppreference_build.convert_page, the function the
build itself calls: cppref_prefilter, then docsbuild.convert (webextract
content | pandoc | webextract clean | mdnorm), then the tables. util.convert
cannot be used for this set because the prefilter runs before webextract.
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import cppref_prefilter as pf  # noqa: E402
import cppreference_build as cb  # noqa: E402
import test_cppreference_build as tb  # noqa: E402  (reference_html, comparable_md)

AREA = "cppreference"
FIX = os.path.join(util.FIXTURES, AREA)
_KNOWN = None


def known():
    global _KNOWN
    if _KNOWN is None:
        with open(os.path.join(FIX, "known.txt"), encoding="utf-8") as fh:
            _KNOWN = set(l.strip() for l in fh if l.strip())
    return _KNOWN


_CACHE = {}


def run(case):
    if case not in _CACHE:
        meta, html, golden, anc = util.load(AREA, case)
        md, anchors = cb.convert_page(html, meta["page"], known())
        _CACHE[case] = (meta, html, md, golden, [list(a) for a in anchors], anc)
    return _CACHE[case]


def page(body, rel="cpp/test/page", title="std::test", extra=()):
    """A minimal archive page around `body`, converted; returns the markdown
    below the title heading."""
    html = ('<html><body><h1 id="firstHeading" class="firstHeading">%s</h1>'
            '<div id="mw-content-text" class="mw-content-ltr">%s</div></body></html>'
            % (title, body))
    md, _anc = cb.convert_page(html, rel, set(extra) | {rel})
    lines = md.split("\n")
    assert lines[0].startswith("# "), lines[0]
    return "\n".join(lines[1:]).strip("\n")


def anchors_of(body, rel="cpp/test/page"):
    html = ('<html><body><h1 id="firstHeading">T</h1><div id="mw-content-text">%s</div>'
            '</body></html>' % body)
    md, anc = cb.convert_page(html, rel, {rel})
    return md.split("\n"), dict((i, int(n)) for i, n in anc)


GESHI = '<span class="mw-geshi cpp source-cpp">%s</span>'


class Golden(unittest.TestCase):
    maxDiff = None


def _add_golden(case):
    def golden(self):
        _meta, _html, md, gold, _a, _b = run(case)
        self.assertIsNotNone(gold, "no golden for " + case)
        self.assertEqual(gold, md)

    def anchors(self):
        _meta, _html, _md, _gold, got, want = run(case)
        if want is None:
            self.skipTest("no .anc")
        self.assertEqual(want, got)

    def anchors_land_on_headings(self):
        """Every section id is recorded against the line of its heading."""
        _meta, html, md, _gold, got, _want = run(case)
        lines = md.split("\n")
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        got = dict((i, int(n)) for i, n in got)
        root = soup.select_one("#mw-content-text")
        for t in root.select(pf.CHROME):
            t.decompose()
        for hl in root.select("span.mw-headline[id]"):
            self.assertIn(hl["id"], got)
            line = lines[got[hl["id"]] - 1]
            self.assertTrue(line.startswith("#"), "%s -> %r" % (hl["id"], line))
            want = re.sub(r"\W", "", hl.get_text())
            have = re.sub(r"\W", "", re.sub(r"\]\((?:[^()\s]|\([^()]*\))*\)", "]", line))
            self.assertTrue(have.startswith(want[:20]) or want[:20] in have, (hl["id"], line))

    def universal(self):
        _meta, _html, md, _gold, _a, _b = run(case)
        self.assertEqual([], util.universal_problems(md)[:20])

    def no_text_lost(self):
        """util.missing_words against the page's content element, chrome
        removed and the intended reorderings applied (tb.reference_html).
        Nothing is on an allow-list; table header rows are left out of the
        in-order comparison (see reference_html) and counted instead."""
        _meta, html, md, _gold, _a, _b = run(case)
        self.assertEqual([], tb.ordered_lost(html, md)[:30])

    def every_word_counted(self):
        """Every word of the content element is on the page at least as
        often (no order): this is the check that covers table headers."""
        import collections
        _meta, html, md, _gold, _a, _b = run(case)
        want = collections.Counter(util.visible_words(tb.reference_html(html)))
        have = collections.Counter(util.markdown_words(tb.comparable_md(md)))
        self.assertEqual({}, {w: (c, have.get(w, 0)) for w, c in want.items()
                              if have.get(w, 0) < c})

    def no_escapes(self):
        _meta, _html, md, _gold, _a, _b = run(case)
        bad = []
        for n, line in util.prose_lines(md):
            bare = re.sub(r"\]\((?:[^()\s]|\([^()]*\))*\)", "]", util.strip_code_spans(line))
            if re.search(r"\\[<>\[\]_*#`~|]", bare):
                bad.append((n, line[:160]))
        self.assertEqual([], bad[:10])

    def no_chrome(self):
        _meta, _html, md, _gold, _a, _b = run(case)
        for word in ("[edit]", "Run this code", "Retrieved from", "Navigation", "CPPREF"):
            self.assertNotIn(word, md)

    def declarations(self):
        _meta, html, md, _gold, _a, _b = run(case)
        _ok, blocks = tb.fences(md)
        spans = [m.group(2) for line in md.split("\n") if line.lstrip().startswith("- `")
                 for m in re.finditer(r"(`+)((?:(?!\1).)+)\1", line)]
        code = re.sub(r"\s+", "", "\n".join(blocks + spans))
        for d in tb.decl_texts(html):
            self.assertIn(d, code)

    safe = re.sub(r"\W", "_", case)
    for name, fn in (("golden", golden), ("anchors", anchors), ("universal", universal),
                     ("anchors_land_on_headings", anchors_land_on_headings),
                     ("no_text_lost", no_text_lost), ("every_word_counted", every_word_counted),
                     ("no_escapes", no_escapes),
                     ("no_chrome", no_chrome), ("declarations", declarations)):
        setattr(Golden, "test_%s_%s" % (name, safe), fn)


for _case in util.cases(AREA):
    _add_golden(_case)


class Chrome(unittest.TestCase):
    """The words the conversion drops are navigation and buttons, nothing
    else: every element matched by pf.CHROME in the fixture pages is one of
    the kinds named here, identified by what it IS, not by its class."""

    def test_chrome_is_chrome(self):
        from bs4 import BeautifulSoup
        seen = {}
        for case in util.cases(AREA):
            _meta, html, _g, _a = util.load(AREA, case)
            root = BeautifulSoup(html, "lxml").select_one("#mw-content-text")
            for t in root.select(pf.CHROME):
                if t.find_parent(lambda p: p in root.select(pf.CHROME)) is not None:
                    continue
                text = pf.norm(t.get_text(" "))
                if not text:
                    continue
                cl = " ".join(t.get("class") or [t.get("id") or t.name])
                if "t-navbar" in cl:
                    # the navigation bar: nothing but links to other pages
                    # and their version marks
                    self.assertGreater(len(t.find_all("a")), 3, text[:80])
                    kind = "navbar"
                elif "t-example-live-link" in cl:
                    self.assertEqual("Run this code", text)
                    kind = "run button"
                elif "editsection" in cl or "t-template-editlink" in cl:
                    self.assertRegex(text, r"^\[ ?edit( template)? ?\]$")
                    kind = "edit link"
                elif "toc" in cl:
                    self.assertTrue(text.startswith("Contents"), text[:40])
                    kind = "table of contents"
                elif "mjax" in cl:
                    # the LaTeX twin of a formula, hidden by display:none; the
                    # page shows span.mjax-fallback, which is kept
                    self.assertIn("display:none", t.get("style", "").replace(" ", ""))
                    kind = "hidden formula source"
                elif "mw-cite-backlink" in cl:
                    self.assertRegex(text, r"^[↑^ a-z0-9.]+$")
                    kind = "footnote back-arrow"
                elif t.name in ("script", "style", "map"):
                    kind = t.name
                elif "t-image" in cl or "t-inheritance-diagram" in cl or "t-plot" in cl:
                    kind = "image"
                else:
                    self.fail("unexpected chrome %r: %r" % (cl, text[:80]))
                seen[kind] = seen.get(kind, 0) + 1
        for kind in ("navbar", "run button"):
            self.assertIn(kind, seen)


# ── the prefilter's rules, one at a time ────────────────────────────────────

def dcl(*rows, head=""):
    out = ['<table class="t-dcl-begin"><tbody>', head]
    for r in rows:
        out.append(r)
    out.append('<tr class="t-dcl-sep"><td></td><td></td><td></td></tr></tbody></table>')
    return "".join(out)


def dcl_row(code, num="", notes="", cls=""):
    return ('<tr class="t-dcl %s"><td> <div>%s</div></td><td> %s </td><td> %s </td></tr>'
            % (cls, GESHI % code, num, notes))


SINCE11 = '<span class="t-mark-rev t-since-cxx11">(since C++11)</span>'
CE20 = '<span class="t-mark-rev t-since-cxx20">(constexpr since C++20)</span>'
HEADER = ('<tr class="t-dsc-header"><td> <div>Defined in header <code>'
          '<a href="../header/vector.html">&lt;vector&gt;</a></code>\n</div></td><td></td><td></td></tr>')


class Declarations(unittest.TestCase):
    maxDiff = None

    def test_one_block_number_and_notes_as_comment(self):
        md = page(dcl(dcl_row("void push_back( const T&amp; value );", "(1)", CE20),
                      dcl_row("void push_back( T&amp;&amp; value );", "(2)",
                              SINCE11 + " <br/>" + CE20)))
        self.assertEqual(
            "``` cpp\n"
            "void push_back( const T& value );  // (1) (constexpr since C++20)\n"
            "void push_back( T&& value );  // (2) (since C++11) (constexpr since C++20)\n"
            "```", md)

    def test_header_line_above_with_link(self):
        md = page(dcl(dcl_row("class vector;"), head=HEADER), extra={"cpp/header/vector"})
        self.assertEqual(
            "Defined in header [`<vector>`](https://en.cppreference.com/w/cpp/header/vector.html)\n"
            "\n``` cpp\nclass vector;\n```", md)

    def test_multi_line_template_kept_comment_on_last_line(self):
        code = ("template&lt;<br/>\n<p>    class T,<br/>\n    class Allocator = "
                "<a href=\"../memory/allocator.html\">std::allocator</a>&lt;T&gt;<br/>\n</p>\n"
                "&gt; class vector;")
        md = page(dcl(dcl_row(code, "(1)"), dcl_row("class x;", "(2)", SINCE11)))
        self.assertEqual(
            "``` cpp\n"
            "template<\n    class T,\n    class Allocator = std::allocator<T>\n"
            "> class vector;  // (1)\n"
            "\n"
            "class x;  // (2) (since C++11)\n"
            "```", md)

    def test_two_headers_two_blocks(self):
        h2 = HEADER.replace("vector", "utility")
        md = page(dcl(dcl_row("int a;", "(1)"), h2, dcl_row("int b;", "(2)"), head=HEADER),
                  extra={"cpp/header/vector", "cpp/header/utility"})
        self.assertEqual(2, md.count("``` cpp"))
        self.assertLess(md.index("<vector>"), md.index("int a;"))
        self.assertLess(md.index("int a;"), md.index("<utility>"))
        self.assertLess(md.index("<utility>"), md.index("int b;"))

    def test_revision_group_shares_its_number(self):
        body = ('<table class="t-dcl-begin"><tbody></tbody>'
                '<tbody class="t-dcl-rev t-dcl-rev-num"><tr class="t-dcl-rev-aux"><td></td>'
                '<td rowspan="142">(1)</td><td></td></tr>'
                '<tr class="t-dcl t-until-cxx11"><td><div>' + GESHI % "locale() throw();" +
                '</div></td><td class="t-dcl-nopad"> </td><td>'
                '<span class="t-mark-rev t-until-cxx11">(until C++11)</span></td></tr>'
                '<tr class="t-dcl t-since-cxx11"><td> <div>' + GESHI % "locale() noexcept;" +
                '</div></td><td class="t-dcl-nopad"> </td><td> ' + SINCE11 + ' </td></tr>'
                '</tbody><tbody><tr class="t-dcl"><td> <div>' +
                GESHI % "explicit locale( const char* std_name );" +
                '</div></td><td> (3) </td><td class="t-dcl-nopad"> </td></tr></tbody></table>')
        self.assertEqual(
            "``` cpp\n"
            "locale() throw();  // (1) (until C++11)\n"
            "locale() noexcept;  // (1) (since C++11)\n"
            "explicit locale( const char* std_name );  // (3)\n"
            "```", page(body))

    def test_sub_heading_row_splits_the_block(self):
        md = page(dcl(dcl_row("concept c = true;"),
                      '<tr class="t-dcl-h"><td> <div>Helper templates</div></td><td></td>'
                      '<td></td></tr>',
                      dcl_row("struct s;", "", '<span class="t-mark t-mark-expos">'
                              '(<span title="For illustration">exposition only*</span>)</span>')))
        self.assertEqual("``` cpp\nconcept c = true;\n```\n\n**Helper templates**\n\n"
                         "``` cpp\nstruct s;  // (exposition only*)\n```", md)

    def test_c_page_fences_as_c(self):
        row = dcl_row("int printf( const char* format, ... );").replace("cpp source-cpp",
                                                                        "c source-c")
        self.assertTrue(page(dcl(row), rel="c/io/x").startswith("``` c\n"))

    def test_version_anchor_lands_on_the_block(self):
        row = ('<tr class="t-dcl"><td><div><span id="Version_7"></span>' + GESHI % "int v7;" +
               '</div></td><td> (7)</td><td></td></tr>')
        lines, anc = anchors_of("<p>intro</p>" + dcl(row))
        self.assertIn("Version_7", anc)
        self.assertEqual("``` cpp", lines[anc["Version_7"] - 1])


class Lists(unittest.TestCase):
    maxDiff = None

    def test_parameters(self):
        body = ('<table class="t-par-begin"><tr class="t-par"><td> value\n</td><td> -\n</td>'
                '<td> the value of the element to append\n</td></tr>'
                '<tr class="t-par"><td> first, last\n</td><td> -\n</td><td> the range</td></tr>'
                '<tr class="t-par-hitem"><td colspan="3"> Type requirements\n</td></tr>'
                '<tr class="t-par-req"><td colspan="3"> -<div class="spacer"></div><code>T</code>'
                ' must be <a href="../named_req/X.html">X</a>.\n</td></tr></table>')
        self.assertEqual(
            "- **value** – the value of the element to append\n"
            "- **first, last** – the range\n\n"
            "**Type requirements**\n\n"
            "- `T` must be X.", page(body))

    def test_parameter_with_blocks_keeps_them_in_the_item(self):
        body = ('<table class="t-par-begin"><tr class="t-par"><td> comp</td><td> -</td>'
                '<td> comparison object.<p>The signature should be:</p>'
                '<p>' + GESHI % "bool cmp(const T&amp; a);" + '</p></td></tr></table>')
        self.assertEqual("- **comp** – comparison object.\n\n  The signature should be:\n\n"
                         "  `bool cmp(const T& a);`", page(body))

    MEMBER = ('<tr class="t-dsc"><td> <div class="t-dsc-member-div"><div>'
              '<a href="%s"> <span class="t-lines">%s</span></a></div>%s</div>\n</td>'
              '<td>  %s <br/> <span class="t-mark">(%s)</span> </td></tr>')

    def test_member_list(self):
        rows = self.MEMBER % ("page/push_back.html", "<span>push_back</span>", "",
                              "adds an element to the end", "public member function")
        rows += self.MEMBER % (
            "page/begin.html", "<span>begin</span><span>cbegin</span>",
            '<div><span class="t-lines"><span></span><span>'
            '<span class="t-mark-rev t-since-cxx11">(C++11)</span></span></span></div>',
            "returns an iterator to the beginning", "public member function")
        md = page('<table class="t-dsc-begin">' + rows + "</table>",
                  extra={"cpp/test/page/push_back", "cpp/test/page/begin"})
        u = "https://en.cppreference.com/w/cpp/test/page/"
        self.assertEqual(
            "- [`push_back`](%spush_back.html) – adds an element to the end "
            "(public member function)\n"
            "- [`begin`](%sbegin.html), [`cbegin`](%sbegin.html) (C++11) – returns an iterator "
            "to the beginning (public member function)" % (u, u, u), md)

    def test_one_mark_beside_several_names_follows_the_last(self):
        rows = self.MEMBER % (
            "page/erase2.html",
            '<span>erase<span class="t-dsc-small">(std::vector)</span></span>'
            '<span>erase_if<span class="t-dsc-small">(std::vector)</span></span>',
            '<div><span class="t-lines"><span><span class="t-mark-rev t-since-cxx20">(C++20)'
            '</span></span></span></div>', "erases", "function template")
        md = page('<table class="t-dsc-begin">' + rows + "</table>",
                  extra={"cpp/test/page/erase2"})
        self.assertIn("[`erase(std::vector)`]", md)
        self.assertIn("[`erase_if(std::vector)`](https://en.cppreference.com/w/cpp/test/page/"
                      "erase2.html) (C++20) – erases (function template)", md)

    def test_operator_names_are_code_not_escapes(self):
        rows = self.MEMBER % (
            "page/op.html", "<span>operator==</span><span>operator&lt;</span>"
            "<span>operator&lt;=&gt;</span><span>operator[]</span>", "", "compares",
            "function template")
        md = page('<table class="t-dsc-begin">' + rows + "</table>", extra={"cpp/test/page/op"})
        for name in ("`operator==`", "`operator<`", "`operator<=>`", "`operator[]`"):
            self.assertIn(name, md)
        self.assertNotIn("\\", md)

    def test_constructor_is_not_code_and_self_link_is_plain(self):
        rows = ('<tr class="t-dsc"><td> <div class="t-dsc-member-div t-dsc-member-nobold-div">'
                '<div><strong class="selflink"> <span class="t-lines"><span>(constructor)</span>'
                '</span></strong></div></div></td><td> constructs <br/> <span class="t-mark">'
                '(public member function)</span></td></tr>')
        self.assertEqual("- (constructor) – constructs (public member function)",
                         page('<table class="t-dsc-begin">' + rows + "</table>"))

    def test_header_and_group_rows(self):
        body = ('<table class="t-dsc-begin">'
                '<tr class="t-dsc-header"><td colspan="2"> <div>Defined in header <code>'
                '<a href="../header/algorithm.html">&lt;algorithm&gt;</a></code> </div></td></tr>'
                '<tr class="t-dsc-hitem"><td> Member type</td><td> Definition</td></tr>'
                '<tr class="t-dsc"><td> <code>value_type</code></td><td> <code>T</code></td></tr>'
                '<tr><td colspan="2"> <h5> <span class="mw-headline" id="Capacity"> Capacity '
                '</span></h5></td></tr>'
                '<tr class="t-dsc"><td> <code>size_type</code></td><td> unsigned</td></tr>'
                '<tr class="t-dsc"><td colspan="2"> <div class="t-dsc-see"><span>'
                '<a href="../../c/x.html">C documentation</a></span> for '
                '<span class="t-dsc-see-tt"><span>setlocale</span></span></div></td></tr>'
                '</table>')
        md = page(body, extra={"cpp/header/algorithm", "c/x"})
        self.assertEqual(
            "**Defined in header [`<algorithm>`](https://en.cppreference.com/w/cpp/header/"
            "algorithm.html)**\n\n"
            "**Member type** – **Definition**\n\n"
            "- `value_type` – `T`\n\n"
            "## Capacity\n\n"
            "- `size_type` – unsigned\n"
            "- [C documentation](https://en.cppreference.com/w/c/x.html) for `setlocale`", md)

    def test_numbered_explanations_keep_their_labels(self):
        body = ('<div class="t-li1"><span class="t-li">1)</span> First.</div>'
                '<div class="t-li1"><span class="t-li">2,3)</span> Second.</div>'
                '<div class="t-li2"><span class="t-li">a)</span> Nested.</div>'
                '<div class="t-li1"><span class="t-li"></span> Continues the second.</div>')
        self.assertEqual("- **1)** First.\n\n- **2,3)** Second.\n\n  - **a)** Nested.\n\n"
                         "  Continues the second.", page(body))

    def test_grammar_box(self):
        body = ('<table class="t-sdsc-begin"><tr><td colspan="10" class="t-sdsc-sep"></td></tr>'
                '<tr class="t-sdsc"><td> <code><b>[</b></code><span class="t-spar">captures'
                '</span> \ufeff<code><b>] {</b></code> <span class="t-spar">body</span> '
                '<code><b>}</b></code>\n</td><td> (2)\n</td><td> <span class="t-mark-rev '
                't-until-cxx23">(until C++23)</span>\n</td></tr>'
                '<tr class="t-sdsc"><td> <code><b>static_cast&lt;</b></code> '
                '<span class="t-spar">type</span> <code><b>&gt;(</b></code> '
                '<span class="t-spar">expr</span> <code><b>)</b></code></td><td></td>'
                '<td class="t-sdsc-nopad"></td></tr></table>'
                '<div class="t-li1"><span class="t-li">2)</span> The simplest syntax.</div>')
        self.assertEqual(
            "- **(2)** `[`*captures* `] {` *body* `}` (until C++23)\n"
            "- `static_cast<` *type* `>(` *expr* `)`\n"
            "\n"
            "- **2)** The simplest syntax.", page(body))

    def test_indented_references_nest_under_their_standard(self):
        body = ('<div class="t-ref-std-11"><ul><li> C11 standard (ISO/IEC 9899:2011): </li></ul>'
                '<dl><dd><ul><li> 7.17 Atomics &lt;stdatomic.h&gt; (p: 273-286)</li></ul></dd>'
                '</dl><dl><dd><ul><li> 7.26 Threads (p: 376-387)</li></ul></dd></dl></div>')
        self.assertEqual("- C11 standard (ISO/IEC 9899:2011):\n"
                         "  - 7.17 Atomics \\<stdatomic.h\\> (p: 273-286)\n"
                         "  - 7.26 Threads (p: 376-387)", page(body).replace("<stdatomic.h>",
                                                                            "\\<stdatomic.h\\>"))


class Revisions(unittest.TestCase):
    maxDiff = None

    def test_alternatives_in_one_quote_each_labelled(self):
        body = ('<table class="t-rev-begin"><tr class="t-rev t-until-cxx11"><td>'
                '<code>T</code> must be copyable.</td><td><span class="t-mark-rev t-until-cxx11">'
                '(until C++11)</span></td></tr>'
                '<tr class="t-rev t-since-cxx11 t-until-cxx17"><td>\n<p>Depends.\n</p><p>More.'
                '</p></td><td><span class="t-mark-rev t-since-cxx11">(since C++11)</span><br/>'
                '<span class="t-mark-rev t-until-cxx17">(until C++17)</span></td></tr></table>')
        self.assertEqual("> **(until C++11)** `T` must be copyable.\n>\n"
                         "> **(since C++11) (until C++17)** Depends.\n>\n> More.", page(body))

    def test_box_around_a_section_marks_the_heading(self):
        body = ('<h3><span class="mw-headline" id="Notes">Notes</span></h3>'
                '<table class="t-rev-begin"><tr class="t-rev t-since-cxx17"><td>\n'
                '<h3><span class="mw-headline" id="Deduction_guides">Deduction guides</span></h3>'
                '<p>Text.</p></td><td><span class="t-mark-rev t-since-cxx17">(since C++17)'
                '</span></td></tr></table>')
        self.assertEqual("## Notes\n\n## Deduction guides (since C++17)\n\nText.", page(body))

    def test_inline_revision_and_marks_get_a_space(self):
        body = ('<p>meets <a href="x.html">Container</a><span class="t-rev-inl t-since-cxx11">'
                '<span>, <i>Aware</i></span><span><span class="t-mark-rev t-since-cxx11">'
                '(since C++11)</span></span></span>, and <code>f</code>'
                '<span class="t-mark-rev t-since-cxx20">(since C++20)</span>.</p>')
        self.assertEqual("meets Container, *Aware* (since C++11), and `f` (since C++20).",
                         page(body))

    def test_mark_after_a_break_is_a_label_not_a_line(self):
        body = ('<p><code>constexpr</code><br/><span class="t-mark-rev t-since-cxx17">'
                '(since C++17)</span></p>')
        self.assertEqual("`constexpr` (since C++17)", page(body))


class InlineCode(unittest.TestCase):
    def test_every_kind_is_one_span(self):
        body = ('<p>a <span class="t-c">' + GESHI % (
            '<span class="kw1">noexcept</span><span class="br0">(</span>'
            '<a href="x.html"><span class="kw1">std::<span class="me2">move</span></span></a>'
            '<span class="br0">(</span>x<span class="br0">)</span><span class="br0">)</span>')
            + '</span> b <tt>tt</tt> c <code>co<b>d</b>e</code>.</p>')
        self.assertEqual("a `noexcept(std::move(x))` b `tt` c `code`.", page(body))

    def test_link_around_whole_span_is_kept(self):
        body = ('<p><span class="t-lc"><a href="page/size.html">std::size</a></span> and '
                '<a href="page/size.html"><code>size()</code></a></p>')
        u = "https://en.cppreference.com/w/cpp/test/page/size.html"
        self.assertEqual("[`std::size`](%s) and [`size()`](%s)" % (u, u),
                         page(body, extra={"cpp/test/page/size"}))

    def test_touching_spans_merge(self):
        body = ('<p>like <span class="t-lc"><a href="page/r.html">reserve</a></span><code>(</code>'
                '<span class="t-lc"><a href="page/s.html">size</a></span><code>() + 1))</code>.</p>')
        self.assertEqual("like `reserve(size() + 1))`.",
                         page(body, extra={"cpp/test/page/r", "cpp/test/page/s"}))

    def test_range_is_one_span(self):
        body = ('<p>in <span class="t-c">' + GESHI % "[first," + '</span> <span class="t-c">' +
                GESHI % "last)" + "</span> and <code>a</code> <code>b</code></p>")
        self.assertEqual("in `[first, last)` and `a` `b`", page(body))

    def test_placeholders_are_italic(self):
        self.assertEqual("`#include <`*filename*`>`", page(
            '<p><code>#include &lt;</code><span class="t-spar">filename</span><code>&gt;</code></p>'))

    def test_template_names_need_no_escape(self):
        md = page('<p><code>std::vector&lt;bool&gt;</code>, <code>operator&lt;&lt;</code>, '
                  '<code>a[i]</code>, <code>__func__</code>, <code>*this</code></p>')
        self.assertEqual("`std::vector<bool>`, `operator<<`, `a[i]`, `__func__`, `*this`", md)


class Examples(unittest.TestCase):
    def test_example_source_and_output(self):
        body = ('<div class="t-example"><div class="t-example-live-link"><div class="coliru-btn '
                'coliru-btn-run-init">Run this code</div></div>\n<div dir="ltr" class="mw-geshi" '
                'style="text-align: left;"><div class="cpp source-cpp"><pre class="de1">'
                '<span class="co2">#include &lt;vector&gt;</span>\n&#160;\n<span class="kw4">int'
                '</span> main<span class="br0">(</span><span class="br0">)</span>\n{\n    '
                '<a href="../vector.html"><span class="kw1277">std::<span class="me2">vector'
                '</span></span></a><span class="sy1">&lt;</span><span class="kw4">int</span>'
                '<span class="sy1">&gt;</span> v<span class="sy4">;</span>\n}</pre></div></div>\n'
                '<p>Possible output:\n</p>\n<div dir="ltr" class="mw-geshi" style="text-align: '
                'left;"><div class="text source-text"><pre class="de1">8 4 -1\n  x</pre></div>'
                '</div>\n</div>')
        self.assertEqual("``` cpp\n#include <vector>\n\nint main()\n{\n    std::vector<int> v;\n}\n"
                         "```\n\nPossible output:\n\n```\n8 4 -1\n  x\n```", page(body))

    def test_c_example_is_c(self):
        body = ('<div class="t-example"><div dir="ltr" class="mw-geshi"><div class="c source-c">'
                '<pre class="de1">int main(void) {}</pre></div></div></div>')
        self.assertEqual("``` c\nint main(void) {}\n```", page(body, rel="c/x/y"))


def table(rows, cls="wikitable"):
    return '<table class="%s">%s</table>' % (cls, "".join(
        "<tr>%s</tr>" % "".join(c if c.startswith("<t") else "<td>%s</td>" % c for c in r)
        for r in rows))


class Tables(unittest.TestCase):
    maxDiff = None

    def test_data_table_keeps_code_links_and_pipes(self):
        md = page(table([["<th>Operator</th>", "<th>Description</th>"],
                         ["<code>a | b</code>", 'Bitwise OR, see <a href="page/or.html">here</a>.'],
                         ["<code>a || b</code> <code>op&lt;&lt;</code>", "x | y"]]),
                  extra={"cpp/test/page/or"})
        self.assertEqual(
            "| Operator          | Description |\n"
            "| ----------------- | --------------------- |\n"
            "| `a \\| b`          | Bitwise OR, see [here](https://en.cppreference.com/w/cpp/test/"
            "page/or.html). |\n"
            "| `a \\|\\| b` `op<<` | x \\| y |", md)

    def test_rowspan_repeats_colspan_pads(self):
        md = page(table([["<th>Macro</th>", "<th>Value</th>", "<th>Std</th>"],
                         ['<td rowspan="2"><code>__cpp_x</code></td>', "<code>1L</code>", "(C++17)"],
                         ["<code>2L</code>", "(C++20)"],
                         ['<td colspan="2">both</td>', "x"]]))
        self.assertEqual(
            "| Macro     | Value | Std |\n"
            "| --------- | ----- | ------- |\n"
            "| `__cpp_x` | `1L`  | (C++17) |\n"
            "| `__cpp_x` | `2L`  | (C++20) |\n"
            "| both      |       | x |", md)

    def test_no_row_is_padded_to_a_long_cell(self):
        long = "word " * 30
        md = page(table([["<th>DR</th>", "<th>Behavior</th>", "<th>Fix</th>"],
                         ["LWG 1", long, "required"], ["LWG 2", "short", "made so"]]))
        rows = md.split("\n")
        self.assertTrue(all(r.startswith("|") for r in rows))
        self.assertEqual("| LWG 2 | short" + " " * (cb.MAX_COL - 5) + " | made so |", rows[3])
        self.assertLess(max(len(r) for r in rows), cb.WIDE)

    def test_wide_prose_table_becomes_records(self):
        a, b = "published " * 14, "corrected " * 14
        md = page(table([["<th>DR</th>", "<th>Applied to</th>", "<th>Behavior as published</th>",
                          "<th>Correct behavior</th>"],
                         ['<a href="https://cplusplus.github.io/LWG/issue69">LWG 69</a>', "C++98",
                          a, b]], "dsctable"))
        self.assertEqual(
            "- **DR:** [LWG 69](https://cplusplus.github.io/LWG/issue69)\n"
            "  - **Applied to:** C++98\n"
            "  - **Behavior as published:** %s\n"
            "  - **Correct behavior:** %s" % (a.strip(), b.strip()), md)

    def test_block_content_becomes_records(self):
        md = page(table([["<th>Expression</th>", "<th>Semantics</th>"],
                         ["<code>C()</code>", "<ul><li>one</li><li>two</li></ul>"]]))
        self.assertEqual("- **Expression:** `C()`\n  - **Semantics:**\n\n    - one\n    - two",
                         md)

    def test_header_repeated_at_the_bottom_and_empty_column_go(self):
        md = page(table([["<th>F</th>", "<th>GCC</th>", "<th></th>"], ["x", "14", ""],
                         ["<th>F</th>", "<th>GCC</th>"]]))
        self.assertEqual("| F   | GCC |\n| --- | --- |\n| x   | 14 |", md)

    def test_hover_notes_are_listed_under_the_table(self):
        md = page(table([["<th>F</th>", "<th>Apple Clang</th>"],
                         ["x", '<span title="Xcode 16.0 (16A242d)">16.0.0*</span>']]))
        self.assertEqual("| F   | Apple Clang |\n| --- | ----------- |\n| x   | 16.0.0* |\n\n"
                         "- `16.0.0*` – Xcode 16.0 (16A242d)", md)

    def test_record_with_a_row_anchor_keeps_its_label_on_the_bullet(self):
        # the row's anchor (an empty <span id>) used to be the bullet's only
        # inline content: "- " alone, the record a paragraph below it
        # (feature_test's macros, acronyms, member tables)
        a, b = "published " * 14, "corrected " * 14
        body = table([["<th>Macro name</th>", "<th>Feature</th>", "<th>Value</th>", "<th>Notes</th>"],
                      ['<td id="__cpp_x"><code>__cpp_x</code></td>', a, "201603L", b]], "dsctable")
        md = page(body)
        self.assertTrue(md.startswith("- **Macro name:** `__cpp_x`\n  - **Feature:** "), md)
        lines, anc = anchors_of(body)
        self.assertIn("__cpp_x", lines[anc["__cpp_x"] - 1])

    def test_row_anchor_is_the_row(self):
        lines, anc = anchors_of("<p>p</p>" + table([
            ["<th>Macro</th>", "<th>Value</th>"],
            ['<td id="cpp_a"><code>__cpp_a</code></td>', "1"],
            ['<td id="cpp_b"><code>__cpp_b</code></td>', "2"]]))
        self.assertIn("__cpp_a", lines[anc["cpp_a"] - 1])
        self.assertIn("__cpp_b", lines[anc["cpp_b"] - 1])

    def test_table_in_a_list_item_is_indented(self):
        body = ('<table class="t-par-begin"><tr class="t-par"><td> T</td><td> -</td><td> type.' +
                table([["<th>A</th>", "<th>B</th>"], ["1", "2"]]) + "</td></tr></table>")
        self.assertEqual("- **T** – type.\n\n  | A   | B |\n  | --- | --- |\n  | 1   | 2 |",
                         page(body))

    def test_possible_implementation_box_is_unwrapped(self):
        body = ('<table class="eq-fun-cpp-table"><tr><th><a href="x.html">find (1)</a></th></tr>'
                '<tr><td><div dir="ltr" class="mw-geshi"><div class="cpp source-cpp">'
                '<pre class="de1">int f();</pre></div></div></td></tr></table>')
        self.assertEqual("**find (1)**\n\n``` cpp\nint f();\n```", page(body))


class Chrome2(unittest.TestCase):
    def test_navbar_edit_links_toc_and_maintenance_go(self):
        body = ('<div class="t-navbar"><div class="t-navbar-head"><a href="../x.html">C++</a>'
                '<div class="t-navbar-menu"><table class="t-nv-begin"><tr class="t-nv"><td>'
                '<a href="a.html">Containers</a></td></tr></table></div></div></div>'
                '<table id="toc" class="toc"><tr><td>Contents 1 Notes</td></tr></table>'
                '<h3><span class="editsection">[<a href="e">edit</a>]</span> '
                '<span class="mw-headline" id="Notes">Notes</span></h3><p>Text.</p>'
                '<div class="t-image"><p><img alt="a.svg" src="a.svg"/></p></div>')
        self.assertEqual("## Notes\n\nText.", page(body))

    def test_editors_note_is_a_quote(self):
        body = ('<p>Text.</p><table class="metadata plainlinks ambox mbox-small-left '
                'ambox-notice"><tr><td class="mbox-empty-cell"></td><td class="mbox-text">'
                'This section is incomplete<br/>Reason: moved to a separate '
                '<a href="page/spec.html">page</a>. </td></tr></table>')
        self.assertEqual("Text.\n\n> This section is incomplete  \n> Reason: moved to a separate "
                         "[page](https://en.cppreference.com/w/cpp/test/page/spec.html).",
                         page(body, extra={"cpp/test/page/spec"}))

    def test_dead_link_is_text_and_links_are_absolute(self):
        md = page('<p><a href="page/known.html#Notes">known</a>, <a href="gone.html">gone</a>, '
                  '<a class="new" href="https://en.cppreference.com/mwiki/index.php?title=x&amp;'
                  'action=edit&amp;redlink=1">red</a>, <a href="#Example">below</a>, '
                  '<a class="external text" href="https://wg21.link/P1">P1</a>, '
                  '<a href="operator%3D.html">assign</a></p>',
                  extra={"cpp/test/page/known", "cpp/test/operator="})
        self.assertEqual(
            "[known](https://en.cppreference.com/w/cpp/test/page/known.html#Notes), gone, red, "
            "[below](https://en.cppreference.com/w/cpp/test/page.html#Example), "
            "[P1](https://wg21.link/P1), "
            "[assign](https://en.cppreference.com/w/cpp/test/operator=.html)", md)

    def test_title_names_are_code(self):
        def title(t):
            html = ('<html><body><h1 id="firstHeading">%s</h1><div id="mw-content-text"><p>x</p>'
                    '</div></body></html>' % t)
            return cb.convert_page(html, "cpp/x", {"cpp/x"})[0].split("\n")[0]
        self.assertEqual("# `std::vector<T,Allocator>::push_back`",
                         title('<span style="font-size:0.7em">std::vector&lt;T,Allocator&gt;::'
                               '</span>push_back'))
        self.assertEqual("# `printf`, `fprintf`, `printf_s`", title("printf, fprintf, printf_s"))
        self.assertEqual("# Standard library header `<vector>`",
                         title("Standard library header &lt;vector&gt;"))
        self.assertEqual("# Lambda expressions (since C++11)",
                         title('Lambda expressions <span class="t-mark-rev">(since C++11)</span>'))
        self.assertEqual("# `operator<<(std::basic_ostream)`",
                         title("operator&lt;&lt;<small>(std::basic_ostream)</small>"))

    def test_heading_levels_are_ranked_and_anchored(self):
        lines, anc = anchors_of(
            '<h3><span class="mw-headline" id="Syntax">Syntax</span></h3><p>a</p>'
            '<h5><span class="mw-headline" id="Sub_part">Sub part</span></h5><p>b</p>'
            '<h3><span class="mw-headline" id="Member_functions">Member functions</span></h3>')
        self.assertEqual("## Syntax", lines[anc["Syntax"] - 1])
        self.assertEqual("### Sub part", lines[anc["Sub_part"] - 1])
        self.assertEqual("## Member functions", lines[anc["Member_functions"] - 1])

    def test_superscripts_and_footnotes(self):
        md = page('<p>2<sup>31</sup>-1, x<sub>n</sub>, O(N<span class="t-su">2<br/></span>), '
                  'see<sup class="reference" id="cite_ref-1"><a href="page.html#cite_note-1">[1]'
                  '</a></sup>.</p><ol class="references"><li id="cite_note-1">'
                  '<span class="mw-cite-backlink"><a href="page.html#cite_ref-1">↑</a></span> '
                  '<span class="reference-text">A note.</span></li></ol>')
        self.assertEqual("2³¹-1, xₙ, O(N²), see[¹](https://en.cppreference.com/w/cpp/test/"
                         "page.html#cite_note-1).\n\n1.  A note.", md)


class MoreRules(unittest.TestCase):
    maxDiff = None

    def test_heading_inside_a_table_before_its_rows_stays_in_front(self):
        """cpp/locale/time_get_byname: "<table><h3>Nested types</h3><tr>...";
        a browser shows the heading above the table, the build put it below."""
        body = ('<table class="t-dsc-begin"><h3><span class="mw-headline" id="Nested_types">'
                'Nested types</span></h3><tr class="t-dsc"><td><code>char_type</code></td>'
                '<td><code>CharT</code></td></tr></table><p>after</p>')
        self.assertEqual("## Nested types\n\n- `char_type` – `CharT`\n\nafter", page(body))

    def test_language_page_link_columns_keep_their_lines(self):
        """cpp/language, c/language: a classless table placing div.mainpagediv
        boxes is a layout, like the main page's table.mainpagetable; each box
        was flattened to one paragraph of up to 6,000 characters."""
        body = ('<table cellpadding="5"><tr valign="top"><td>'
                '<p><b><a href="../x.html">Basic concepts</a></b></p>'
                '<div class="mainpagediv"><p><a href="../y.html">Comments</a><br>\n'
                '<a href="../z.html">Types</a> – <a href="../w.html">Fundamental</a><br>\n'
                'Modules <span class="t-mark-rev t-since-cxx20">(C++20)</span></p></div>'
                '</td><td><p><b>Declarations</b></p></td></tr></table>')
        u = "https://en.cppreference.com/w/cpp/"
        self.assertEqual(
            "**[Basic concepts](%sx.html)**\n\n[Comments](%sy.html)  \n"
            "[Types](%sz.html) – [Fundamental](%sw.html)  \nModules (C++20)\n\n"
            "**Declarations**" % (u, u, u, u),
            page(body, extra={"cpp/x", "cpp/y", "cpp/z", "cpp/w"}))

    def test_unclosed_wiki_table_does_not_swallow_the_page(self):
        """cpp/language/declarations: "{|" twice. The parser hangs the rest of
        the page on the outer <table>; the page lost 1,700 words."""
        body = ('<p>before</p><table class="t-sdsc-begin"><table class="t-sdsc-begin">'
                '<tr class="t-sdsc"><td> <span class="t-spar">declarator</span> <code><b>;</b>'
                '</code></td><td></td><td></td></tr></table>'
                '<p>after the table</p><h3><span class="mw-headline" id="Notes">Notes</span></h3>'
                '<p>and the rest</p></table>')
        self.assertEqual("before\n\n- *declarator* `;`\n\nafter the table\n\n## Notes\n\n"
                         "and the rest", page(body))

    def test_indented_block_between_numbered_items_joins_the_item_above(self):
        body = ('<div class="t-li1"><span class="t-li">1)</span> Finds.</div>'
                '<dl><dd>Designed to be called repeatedly.</dd></dl>'
                '<div class="t-li1"><span class="t-li"></span> Undefined otherwise.</div>'
                '<div class="t-li1"><span class="t-li">2)</span> Same.</div>')
        self.assertEqual("- **1)** Finds.\n\n  Designed to be called repeatedly.\n\n"
                         "  Undefined otherwise.\n\n- **2)** Same.", page(body))

    def test_operators_box_is_read_down_its_columns(self):
        body = ('<table class="wikitable"><tr><th colspan="2">Common operators</th></tr>'
                '<tr><td><a href="page/a.html">assignment</a></td><td><a href="page/o.html">other'
                '</a></td></tr><tr><td rowspan="2"><p><span class="t-c">' +
                GESHI % "a = b<br/>\na += b" + '</span></p></td><td>comma<br/><br/>'
                '<span class="t-c">' + GESHI % "a, b" + '</span></td></tr><tr><td>conditional'
                '<br/><br/><span class="t-c">' + GESHI % "a ? b : c" + '</span></td></tr>'
                '<tr><th colspan="2">Special operators</th></tr><tr><td colspan="2"><p>'
                '<a href="page/s.html"><tt>static_cast</tt></a> converts<br/>'
                '<a href="page/n.html"><tt>new</tt></a> creates</p></td></tr></table>')
        u = "https://en.cppreference.com/w/cpp/test/page/"
        md = page(body, extra={"cpp/test/page/" + x for x in "aosn"})
        self.assertEqual(
            "**Common operators**\n\n"
            "- [assignment](%sa.html): `a = b` `a += b`\n"
            "- [other](%so.html): comma `a, b`; conditional `a ? b : c`\n\n"
            "**Special operators**\n\n"
            "- [`static_cast`](%ss.html) converts\n"
            "- [`new`](%sn.html) creates" % (u, u, u, u), md)

    def test_two_row_header_groups_join_on_one_line(self):
        rows = [['<th rowspan="1">Conversion<br/>Specifier</th>', "<th>Explanation</th>",
                 '<th colspan="3">Expected<br/>Argument Type</th>'],
                ['<th colspan="2">Length<br/>Modifier&#8594;</th>', "<th>hh</th>", "<th>h</th>",
                 "<th>(none)</th>"],
                ["<th><code>c</code></th>", "<td>Writes a <b>single character</b>.<p>The argument "
                 "is first converted.</p><ul><li>x</li></ul></td>", "N/A", "N/A",
                 "<code>int</code>"]]
        self.assertEqual(
            "- **Conversion Specifier:** `c`\n"
            "  - **Explanation:** Writes a **single character**.\n\n"
            "    The argument is first converted.\n\n"
            "    - x\n\n"
            "  - **Expected Argument Type:** Length Modifier→ hh: N/A; h: N/A; (none): `int`",
            page(table(rows)))

    def test_title_row_is_a_caption_and_a_wide_note_row_leaves_the_list(self):
        long = "word " * 45
        rows = [['<th colspan="2">Requirements</th>'], ["<th>Expression</th>", "<th>Effect</th>"],
                ["<code>a</code>", long], ['<th colspan="2">Notes</th>'],
                ['<td colspan="2">A note under the rows.</td>']]
        self.assertEqual(
            "**Requirements**\n\n- **Expression:** `a`\n  - **Effect:** %s\n\n**Notes**\n\n"
            "A note under the rows." % long.strip(), page(table(rows)))

    def test_link_strip_keeps_its_links(self):
        md = page('<p><tt><a href="#A">A</a> <a href="#C">C</a></tt></p>')
        u = "https://en.cppreference.com/w/cpp/test/page.html"
        self.assertEqual("[A](%s#A) [C](%s#C)" % (u, u), md)

    def test_no_backslash_for_stars_brackets_and_operators_in_prose(self):
        md = page('<p><small><span title="x">*</span> - a cell marked with the star '
                  '<span title="y">*</span>.</small></p>'
                  '<table class="wikitable"><tr><th>As member</th><th>As non-member</th></tr>'
                  '<tr><td>(a).operator[](b...)</td><td>operator&lt;&lt;(a, b)</td></tr></table>'
                  '<dl><dd>* a faked bullet</dd></dl>')
        self.assertNotIn("\\", md)
        self.assertIn("`*` - a cell marked with the star `*`.", md)
        self.assertIn("`(a).operator[](b...)`", md)
        self.assertIn("`operator<<(a, b)`", md)
        self.assertIn("• a faked bullet", md)

    def test_template_closed_in_a_second_element_is_one_span(self):
        md = page('<p>member only of <code>atomic&lt;<i>Integral</i></code> \ufeff<code>&gt;</code>'
                  ' specializations; the <span class="t-spar">arg-id</span>\u200a\ufeffs.</p>')
        self.assertEqual("member only of `atomic<Integral>` specializations; the *arg-id*s.", md)

    def test_padding_no_break_spaces_collapse(self):
        self.assertEqual("`constexpr` (since C++17)", page(
            '<p><code>constexpr</code>&#160;&#160;&#160;&#160;<br/><span class="t-mark-rev">'
            '(since C++17)</span></p>'))

    def test_header_row_of_a_declaration_box_keeps_its_version(self):
        """cpp/algorithm/swap: "Defined in header <algorithm> (until C++11)"."""
        head = ('<tr class="t-dsc-header"><td> <div>Defined in header <code>'
                '<a href="../header/algorithm.html">&lt;algorithm&gt;</a></code></div></td><td></td>'
                '<td><span class="t-mark-rev t-until-cxx11">(until C++11)</span></td></tr>')
        md = page(dcl(dcl_row("void swap( T&amp; a, T&amp; b );"), head=head),
                  extra={"cpp/header/algorithm"})
        self.assertEqual("Defined in header [`<algorithm>`](https://en.cppreference.com/w/cpp/header/"
                         "algorithm.html) (until C++11)\n\n``` cpp\nvoid swap( T& a, T& b );\n```",
                         md)

    def test_second_mark_of_a_name_is_not_lost(self):
        """cpp/utility/declval: result_of (C++11) (removed in C++20)."""
        rows = Lists.MEMBER % (
            "page/r.html", "<span>result_of</span><span></span><span>invoke_result</span>",
            '<div><span class="t-lines"><span><span class="t-mark-rev">(C++11)</span></span>'
            '<span><span class="t-mark-rev">(removed in C++20)</span></span>'
            '<span><span class="t-mark-rev">(C++17)</span></span></span></div>',
            "deduces the result type", "class template")
        md = page('<table class="t-dsc-begin">' + rows + "</table>", extra={"cpp/test/page/r"})
        u = "https://en.cppreference.com/w/cpp/test/page/r.html"
        self.assertEqual("- [`result_of`](%s) (C++11) (removed in C++20), [`invoke_result`](%s) "
                         "(C++17) – deduces the result type (class template)" % (u, u), md)

    def test_formula_parts(self):
        body = ('<p>is <span class="texhtml"><span class="t-mfrac">p<span class="t-su t-su-b">i'
                '</span><table><tr><td>b<span class="t-su t-su-b">i+1</span>-x</td></tr><tr><td>b'
                '<span class="t-su t-su-b">i+1</span>-b<span class="t-su t-su-b">i</span></td></tr>'
                '</table></span></span>, <span class="texhtml">∑<span class="t-su t-su-b">n-1<br/>'
                'j=0</span>X</span>, 2<sup>num</sup>π<sup>num-1</sup>, e<sup>x</sup>y.</p>')
        self.assertEqual("is pᵢ(bᵢ₊₁-x)/(bᵢ₊₁-bᵢ), ∑ⁿ⁻¹ⱼ₌₀X, 2^(num)π^(num-1), e^(x)y.", page(body))

    def test_two_names_set_side_by_side_stay_two(self):
        self.assertEqual("(i.e. `float`, `double` `long double`)", page(
            "<p>(i.e. <code>float</code>, <code>double</code><code>long double</code>)</p>"))

    def test_named_footnote_group_keeps_its_words(self):
        md = page('<p>Size-of<sup class="reference" id="cite_ref-1"><a href="page.html#cite_note-1">'
                  '[note 1]</a></sup></p>')
        self.assertEqual("Size-of[(note 1)](https://en.cppreference.com/w/cpp/test/page.html"
                         "#cite_note-1)", md)

    def test_heading_holding_a_block_is_still_a_heading(self):
        lines, anc = anchors_of('<h2><span class="mw-headline" id="A_C"><blockquote><code>'
                                '<a href="page.html#A">A</a>  <a href="page.html#C">C</a></code>'
                                '</blockquote></span></h2><h3><span class="mw-headline" id="A">A'
                                '</span></h3><p>x</p>')
        u = "https://en.cppreference.com/w/cpp/test/page.html"
        self.assertEqual("## [A](%s#A) [C](%s#C)" % (u, u), lines[anc["A_C"] - 1])
        self.assertEqual("### A", lines[anc["A"] - 1])

    def test_data_member_declared_in_a_member_list_is_the_items_name(self):
        """cpp/memory/pool_options."""
        body = ('<table class="t-dsc-begin"><tr class="t-dsc-hitem"><td> Member</td><td> Meaning'
                '</td></tr><tr class="t-dsc"><td>  <table class="t-dcl-begin"><tbody>'
                '<tr class="t-dcl"><td class="t-dcl-nopad"> <div>' +
                GESHI % "std::size_t max_blocks_per_chunk;" + '</div></td><td class="t-dcl-nopad">'
                '  </td><td class="t-dcl-nopad">  </td></tr><tr class="t-dcl-sep"><td></td><td>'
                '</td><td></td></tr></tbody></table> </td><td>  The maximum number of blocks.</td>'
                '</tr></table>')
        self.assertEqual("**Member** – **Meaning**\n\n- `std::size_t max_blocks_per_chunk;` – The "
                         "maximum number of blocks.", page(body))


if __name__ == "__main__":
    unittest.main()
