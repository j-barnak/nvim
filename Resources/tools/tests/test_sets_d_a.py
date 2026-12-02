"""sets_d, part A: x86-insns (felixcloutier.com/x86) and triton-docs (Doxygen).

Fixtures: fixtures/sets_d/x86-insns__*.{html,json,md}, triton-docs__*.{...}.
The five generated tests per fixture come from test_sets_d_base.make_tests;
the classes below add (1) a proof that every golden itself holds every word of
its article, so a hand-written golden cannot have lost text, and (2) one small
inline reproduction per converter bug, so a fix can be checked without reading
a 200-line diff.

x86-insns is built by x86_insns_build.sh, not by docsbuild.convert alone: the
"pre"/"post"/"post_re" fixture fields carry the fc_tables.py pre-filter, the
sed stage and align_tables.py. recipes.tsv has no column for those yet.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import test_sets_d_base as base  # noqa: E402

SETS = ["x86-insns", "triton-docs"]
X86 = "https://www.felixcloutier.com/x86/t"
TRI = "https://triton-library.github.io/documentation/doxygen/t.html"


class SetsDA(unittest.TestCase):
    maxDiff = None


base.make_tests(SetsDA, SETS)


def table_rows(md):
    return [l for _n, l in util.prose_lines(md) if l.startswith("|")]


class GoldenSanity(unittest.TestCase):
    """The goldens are hand-corrected; prove they lost nothing and obey the
    rules they are meant to specify."""

    def test_fixture_count(self):
        for s in SETS:
            self.assertEqual(4, len(base.set_cases([s])), s)

    def test_golden_has_every_word(self):
        # As a multiset: the cpuid golden repeats the table header under each
        # lifted sub-header, which moves words without losing any.
        import collections
        for case in base.set_cases(SETS):
            meta, html, _md, gold = base.run(case)
            need = collections.Counter(util.visible_words(base.article(meta, html)))
            have = collections.Counter(util.markdown_words(gold))
            lost = sorted(w for w in (need - have) if w not in meta.get("allow", {}))
            self.assertEqual([], lost[:20], case)

    def test_golden_universal(self):
        for case in base.set_cases(SETS):
            _meta, _html, _md, gold = base.run(case)
            self.assertEqual([], util.universal_problems(gold), case)

    def test_golden_chrome(self):
        for case in base.set_cases(SETS):
            meta, _html, _md, gold = base.run(case)
            self.assertEqual([], [s for s in meta.get("absent", []) if s in gold], case)
            self.assertEqual([], [s for s in meta.get("present", []) if s not in gold], case)

    def test_golden_tables_rectangular(self):
        """Every row of a table has as many cells as its separator row."""
        for case in base.set_cases(SETS):
            _meta, _html, _md, gold = base.run(case)
            lines = gold.split("\n")
            for i, l in enumerate(lines):
                if re.match(r"^\|[ :|-]+\|$", l) and "-" in l:
                    n = l.count("|")
                    j = i - 1
                    self.assertEqual(n, len(re.findall(r"(?<!\\)\|", lines[j])), (case, j + 1))
                    j = i + 1
                    while j < len(lines) and lines[j].startswith("|"):
                        self.assertEqual(n, len(re.findall(r"(?<!\\)\|", lines[j])), (case, j + 1))
                        j += 1


class Structure(unittest.TestCase):
    """Properties of the tool's output on the real fixtures, one defect each."""

    def md(self, case):
        return base.run(case)[2]

    def each(self, set_name):
        return [(c, self.md(c)) for c in base.set_cases([set_name])]

    def test_x86_no_needless_escapes_in_prose(self):
        # `#UD`, `ADX[bit 19]`, `DEST[63:0]` never need a backslash. (mdnorm
        # keeps one only where pandoc would read markup: `1\.`, `\<tag-like\>`,
        # paired `\*`; those lines are pinned by the goldens.)
        for case, md in self.each("x86-insns"):
            bad = [(n, l[:80]) for n, l in util.prose_lines(md)
                   if re.search(r"\\[#\[\]()+-]", util.strip_code_spans(l))]
            self.assertEqual([], bad[:10], case)

    def test_x86_code_is_fenced_not_indented(self):
        for case, md in self.each("x86-insns"):
            if "<pre" in base.run(case)[1]:
                self.assertIn("```", md, case)
            ind = [n for n, l in util.prose_lines(md) if l.startswith("    ")]
            self.assertEqual([], ind[:5], case)

    def test_x86_exception_row_is_not_a_table_header(self):
        for case, md in self.each("x86-insns"):
            self.assertNotRegex(md, r"(?m)^\| \\?#[A-Z]{2}[^\n]*\n\| -", case)

    def test_x86_no_pandoc_superscript(self):
        for case, md in self.each("x86-insns"):
            self.assertNotIn("^(", md, case)

    def test_x86_table_padding_is_capped(self):
        """No cell is padded past align_tables.py's 100-column cap (+2 for the cell's own spaces): a long row
        is long because of its text, never because of spaces."""
        for case, md in self.each("x86-insns"):
            for l in table_rows(md):
                self.assertNotRegex(l, r" {103,}", case)

    def test_x86_tables_rectangular(self):
        for case, md in self.each("x86-insns"):
            lines = md.split("\n")
            for i, l in enumerate(lines):
                if re.match(r"^\|[ :|-]+\|$", l) and "-" in l:
                    self.assertEqual(l.count("|"),
                                     len(re.findall(r"(?<!\\)\|", lines[i - 1])), (case, i))

    @unittest.expectedFailure  # out of scope (owner's :Docs list, 2026-12): triton-docs
    def test_triton_title_is_the_only_h1(self):
        for case, md in self.each("triton-docs"):
            h1 = [l for _n, l in util.prose_lines(md) if l.startswith("# ")]
            self.assertEqual(1, len(h1), (case, h1))

    def test_triton_fragments_are_fenced(self):
        for case, md in self.each("triton-docs"):
            self.assertNotIn("\\>\\>\\>", md, case)
            if case != "triton-docs__mode":
                self.assertGreaterEqual(md.count("```"), 2, case)

    def test_triton_no_toc_no_tooltips(self):
        for case, md in self.each("triton-docs"):
            self.assertNotIn("Table of Contents", md, case)
            self.assertNotIn("**Definition**", md, case)


def x86(body):
    """An inline fragment through the whole x86-insns pipeline."""
    html = "<html><body><h1>T</h1>" + body + "</body></html>"
    html = base._filter("fc_tables.py", html)
    md, _ = util.convert(html, "content", "body", X86, "abs", "")
    return md


def plain(body, copts="abs", selector="body", url=X86):
    md, _ = util.convert("<html><body>" + body + "</body></html>", "content",
                         selector, url, copts, "")
    return md


class Repro(unittest.TestCase):
    """The smallest input that shows each bug. Expected text is the spec."""
    maxDiff = None

    # -- the generic table pass (webextract flatten_tables / cell_runs) ------

    def test_cell_keeps_bold(self):
        md = plain("<table><tr><th>A</th><th>B</th></tr><tr><td>1</td>"
                   "<td><strong>NOTES:</strong> x</td></tr></table>")
        self.assertIn("| **NOTES:** x", md)

    def test_cell_keeps_code_and_emphasis(self):
        md = plain("<table><tr><th>A</th></tr><tr><td><code>x_y</code> and "
                   "<em>it</em></td></tr></table>")
        self.assertIn("`x_y` and *it*", md)

    def test_cell_link_gets_no_spaces(self):
        md = plain("<table><tr><th>A</th></tr><tr><td>(see <a href='/x86/c'>"
                   "Figure 3-6</a>). EBX</td></tr></table>")
        self.assertIn("(see [Figure 3-6](https://www.felixcloutier.com/x86/c)). EBX", md)

    def test_cell_sup_sub_not_split_off(self):
        md = plain("<table><tr><th>A</th></tr><tr><td>Intel OverDrive<sup>®</sup> "
                   "Processor CO<sub>2</sub></td></tr></table>")
        self.assertNotIn("OverDrive ®", md)
        self.assertNotIn("CO 2", md)

    # -- pandoc's writer, never post-processed -------------------------------

    def test_registered_sign_superscript(self):
        self.assertIn("Intel® 64", plain("<p>the Intel<sup>®</sup> 64 manual</p>"))

    def test_hash_bracket_star_not_escaped(self):
        md = plain("<p>#UD If CPUID.(EAX=07H):EBX.ADX[bit 19] = 0.</p>"
                   "<p>(* Returns leaf. *)</p>"
                   "<p>IF (a &lt; b) or (c &gt; d)</p>")
        self.assertIn("#UD If CPUID.(EAX=07H):EBX.ADX[bit 19] = 0.", md)
        self.assertIn("(* Returns leaf. *)", md)
        self.assertIn("IF (a < b) or (c > d)", md)
        self.assertNotIn("\\", md)

    def test_bare_pre_is_fenced(self):
        md = plain("<p>x</p><pre>IF a\n    THEN b;\nFI;\n</pre>")
        self.assertIn("```\nIF a\n    THEN b;\nFI;\n```", md)

    def test_adjacent_pres_stay_two_blocks(self):
        md = plain("<pre>int a(void);\n</pre>\n<pre>int b(void);\n</pre>")
        self.assertEqual(4, md.count("```"), md)

    def test_symbol_font_angle_brackets(self):
        # xrstor/xrstors/xsaveopt/xsaves: Symbol-font U+F0E1/U+F0F1 are the
        # angle brackets of Intel's XRSTOR_INFO tuple.
        md = plain("<pre>XRSTOR_INFO := \uf0e1CPL,VMXNR\uf0f1;\n</pre>")
        self.assertIn("⟨CPL,VMXNR⟩", md)

    # -- fc_tables.py ---------------------------------------------------------

    def test_headerless_table_keeps_first_row_as_data(self):
        md = x86("<table><tr><td>#UD</td><td>If the LOCK prefix is used.</td></tr>"
                 "<tr><td>#SS(0)</td><td>For an illegal address.</td></tr></table>")
        rows = table_rows(md)
        self.assertEqual(4, len(rows), md)          # empty header, rule, 2 rows
        self.assertNotIn("UD", rows[0])

    def test_header_row_with_empty_th_stays_a_header(self):
        md = x86("<table><tr><th>Initial EAX Value</th><th></th></tr>"
                 "<tr><td>0H</td><td>EAX Maximum</td></tr></table>")
        self.assertNotIn("**Initial EAX Value**", md)
        # (ruling 20: pandoc's pipe-table layout, "|----|" under the header)
        self.assertRegex(md, r"\| Initial EAX Value +\| +\|\n\|-")

    def test_lifted_subheader_keeps_its_own_emphasis(self):
        md = x86("<table><tr><th>A</th><th>B</th></tr>"
                 "<tr><td colspan=2><em>Basic CPUID Information</em></td></tr>"
                 "<tr><td>0H</td><td>EAX</td></tr>"
                 "<tr><td colspan=2>Leaves above 2 are visible only when x.</td></tr>"
                 "<tr><td>4H</td><td>EBX</td></tr></table>")
        self.assertIn("\n*Basic CPUID Information*\n", md)
        self.assertIn("\nLeaves above 2 are visible only when x.\n", md)
        # every segment carries the table's real header, not a promoted data row
        self.assertEqual(2, len(re.findall(r"(?m)^\| A +\| B +\|$", md)), md)

    def test_single_cell_table_is_a_paragraph(self):
        md = x86("<figure><table><tr><td rowspan=3>31 30 ECX RDRAND F16C</td></tr>"
                 "</table><figcaption>Figure 3-7. Feature Information</figcaption></figure>")
        self.assertEqual([], table_rows(md), md)
        self.assertIn("31 30 ECX RDRAND F16C", md)

    # -- Doxygen (needs a new `doxygen` opt) ----------------------------------

    DOX = ('<div id="top"><div id="titlearea">libTriton</div></div>'
           '<div><div class="header"><div class="headertitle"><div class="title">MODE'
           '</div></div></div><div class="contents">%s</div></div>')

    def dox(self, inner):
        return plain(self.DOX % inner, "doxygen,abs", "div#top + div", TRI)

    def test_doxygen_title_and_heading_levels(self):
        md = self.dox('<div class="textblock"><h1><a class="anchor" id="d"></a>\n'
                      'Description</h1><hr/><p>x</p><h2><a class="anchor" id="e"></a>\n'
                      'Example</h2></div>')
        self.assertTrue(md.startswith("# MODE\n"), md)
        # ruling 18: a page's extra <h1>s are kept as written (no demotion)
        self.assertIn("\n# Description\n", md)
        self.assertIn("\n## Example\n", md)

    def test_doxygen_toc_removed(self):
        md = self.dox('<div class="toc"><h3>Table of Contents</h3><ul><li class="level1">'
                      '<a href="#d">Description</a></li></ul></div><p>x</p>')
        self.assertNotIn("Table of Contents", md)
        self.assertNotIn("(#d)", md)

    def test_doxygen_fragment_is_one_fenced_block(self):
        md = self.dox('<div class="fragment"><div class="line">&gt;&gt;&gt; '
                      '<span class="keywordflow">for</span> a <span class="keywordflow">in'
                      '</span> t:</div>\n<div class="line">...     <span class="comment">'
                      '# Build</span></div>\n<div class="line"> </div>\n<div class="line">'
                      '    <span class="keywordflow">return</span> a[0]</div>\n'
                      '</div><!-- fragment -->')
        self.assertIn("```\n>>> for a in t:\n...     # Build\n\n    return a[0]\n```", md)

    def test_doxygen_tooltips_removed(self):
        md = self.dox('<div class="fragment"><div class="line">ctx.<a class="code '
                      'hl_function" href="c.html#a">addCallback</a>(f);</div>\n'
                      '<div class="ttc" id="ac"><div class="ttname"><a href="c.html#a">'
                      'triton::Context::addCallback</a></div><div class="ttdoc">Adds a '
                      'callback.</div><div class="ttdef"><b>Definition</b> <a href="s.html">'
                      'context.hpp:316</a></div></div>\n</div><!-- fragment -->')
        self.assertIn("```\nctx.addCallback(f);\n```", md)
        self.assertNotIn("Definition", md)

    def test_mathjax_inline(self):
        md = self.dox(r"<p>replaces all \( A \oplus A \rightarrow A = 0\).</p>")
        self.assertIn(r"replaces all $A \oplus A \rightarrow A = 0$.", md)


if __name__ == "__main__":
    unittest.main()
