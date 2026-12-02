"""sets_d, group B: sel4-docs, sel4-manual, serde-guide, software-foundations-lf,
styx-docs.

    python3 -m unittest discover -s Resources/tools/tests -p 'test_sets_d_b.py' -v

SetsDB        the fixture tests (selector / words / chrome / universal / golden)
              for every fixtures/sets_d/<set>__*.json of the four HTML sets
Repro         the smallest HTML that shows each converter bug the goldens
              found, so a fix can be driven without a whole page
Sel4Manual    sel4-manual has no HTML stage (pdftotext per chapter, see
              sel4_pdf_build.sh): its 12 cache pages are walked instead
"""
import hashlib
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import test_sets_d_base as base  # noqa: E402

SETS = ["sel4-docs", "serde-guide", "software-foundations-lf", "styx-docs"]


class SetsDB(unittest.TestCase):
    maxDiff = None


base.make_tests(SetsDB, SETS)


def conv(fragment, copts="abs", selector="div.x"):
    html = '<html><body><div class="x">%s</div></body></html>' % fragment
    md, _ = util.convert(html, "content", selector, "https://e.org/a/b.html",
                         copts, "")
    return md


class Repro(unittest.TestCase):
    maxDiff = None

    # ── flatten_tables: every simple table is rebuilt from cell_runs() ──────
    def test_table_cell_keeps_inline_code(self):
        """sel4-docs api-doc: 'The <code>_service</code> is ...' in an error
        table. cell() keeps <code> only when it is the WHOLE cell."""
        md = conv('<table><thead><tr><th>Error</th><th>Cause</th></tr></thead>'
                  '<tbody><tr><td><code>seL4_X</code></td><td>The '
                  '<code>_service</code> is ignored if <code>NULL</code>.</td>'
                  '</tr></tbody></table>')
        self.assertIn("| `seL4_X` | The `_service` is ignored if `NULL`. |",
                      re.sub(r" {2,}", " ", md))

    def test_table_cell_keeps_emphasis(self):
        md = conv('<table><tr><th>A</th><th>B</th></tr><tr><td><em>it</em> and '
                  '<strong>bold</strong></td><td>x</td></tr></table>')
        self.assertIn("*it* and **bold**", md)

    def test_table_cell_no_space_before_punctuation(self):
        """fill() joins text runs with ' ', so 'ARM</a>, <a>' -> 'ARM , '."""
        md = conv('<table><tr><th>A</th><th>B</th></tr><tr><td>x</td><td>'
                  '<a href="/x#ARM">ARM</a>, <a href="/x#HYP">ARM_HYP</a>'
                  '</td></tr></table>')
        self.assertNotIn(") ,", md)
        self.assertIn("[ARM](https://e.org/x#ARM), [ARM_HYP]", md)

    def test_table_cell_icon_only_is_not_empty(self):
        """sel4-docs Hardware: the 'supported' cells hold only an inline <svg>
        tick; the rebuilt cell is empty, so the column says nothing."""
        md = conv('<table><tr><th>Board</th><th>SMMU</th></tr><tr><td>x</td><td>'
                  '<svg aria-hidden="true" viewbox="0 0 24 24"><path '
                  'd="m4.5 12.75 6 6 9-13.5"></path></svg></td></tr>'
                  '<tr><td>y</td><td>–</td></tr></table>')
        row = [l for l in md.split("\n") if l.startswith("| x")][0]
        self.assertRegex(row, r"\| x\s+\| *\S+ *\|")

    # ── sel4-docs ───────────────────────────────────────────────────────────
    def test_mdbook_heading_self_link(self):
        """mdBook wraps every heading's text in <a class=header href=#id>."""
        md = conv('<h1 id="t"><a class="header" href="#t">Tutorial: Using Rust'
                  '</a></h1><p>x</p>')
        self.assertEqual(md, "# Tutorial: Using Rust\n\nx\n")

    def test_icon_only_link_and_trailing_space(self):
        """examples.html cards: an <a> holding only an svg, an sr-only link
        with a trailing space, and text followed by an svg."""
        md = conv('<a href="https://e.org/z"><div><svg></svg></div></a>'
                  '<a href="https://e.org/z">\n<span class="sr-only">Link to HTTP '
                  'server</span>\n<span class="absolute inset-0"></span>\n</a>'
                  '<div>See the code &nbsp; <svg></svg></div>')
        md = re.sub(r"!\[[^]]*\]\(data:[^)]*\)", "", md)  # the build's sed
        self.assertNotIn("[](", md)
        self.assertIn("[Link to HTTP server](https://e.org/z)", md)
        self.assertEqual([], [l for l in md.split("\n") if l != l.rstrip(" \u00a0")])
        self.assertNotIn("\n\n\n", md)

    # ── serde-guide ─────────────────────────────────────────────────────────
    def test_gitbook_lang_class_labels_fence(self):
        """Legacy GitBook writes <code class="lang-rust">, not language-rust."""
        md = conv('<pre><code class="lang-rust">fn main() {}\n</code></pre>')
        self.assertEqual(md, "``` rust\nfn main() {}\n```\n")

    # ── software-foundations-lf (coqdoc) ────────────────────────────────────
    def test_coqdoc_title_and_subtitle(self):
        md = conv('<h1 class="libtitle">Induction<span class="subtitle">Proof by '
                  'Induction</span></h1>', "coqdoc,abs")
        self.assertEqual(md, "# Induction: Proof by Induction\n")

    def test_coqdoc_inlinecode_is_code(self):
        md = conv('<div class="doc">the <span class="inlinecode"><span class="id" '
                  'title="var">Basics.v</span></span> file and <span '
                  'class="inlinecode">(<span class="id" title="var">n</span>'
                  '</span> <span class="inlinecode">=?</span> <span '
                  'class="inlinecode"><span class="id" title="var">n</span>)'
                  '</span>.</div>', "coqdoc,abs")
        self.assertEqual(md, "the `Basics.v` file and `(n =? n)`.\n")

    def test_coqdoc_display_code_in_prose(self):
        """A [[ ]] display inside a doc comment: <br/> then one inlinecode span
        whose lines end in newlines (CSS: white-space: pre; br hidden)."""
        md = conv('<div class="doc">as follows:\n<br/>\n<span class="inlinecode">'
                  '&nbsp;&nbsp;&nbsp;&nbsp;1 star  = 1 point<br/>\n'
                  '&nbsp;&nbsp;&nbsp;&nbsp;2 stars = 2 points\n</span>    This '
                  'maps.</div>', "coqdoc,abs")
        self.assertEqual(md, "as follows:\n\n```\n1 star  = 1 point\n"
                             "2 stars = 2 points\n```\n\nThis maps.\n")

    def test_coqdoc_code_blank_lines_and_exercise_box(self):
        """hr.doublespaceincode is a blank line in the listing; the
        <font size=-2>&#9744;</font> end-of-exercise box is not code."""
        md = conv('<div class="code">\n<span class="id" title="keyword">Proof'
                  '</span>.<br/>\n&nbsp;&nbsp;<span class="id" title="var">'
                  'Admitted</span>.<br/><hr class=\'doublespaceincode\'/>\n'
                  '<span class="id" title="keyword">Theorem</span> x.<br/>\n'
                  '<font size=-2>&#9744;</font>\n</div>', "coqdoc,abs")
        self.assertEqual(md, "``` coq\nProof.\n  Admitted.\n\nTheorem x.\n```\n"
                             "\n\u2610\n")

    def test_literal_backticks_in_prose(self):
        md = conv("<p>just doing `make` should build</p>")
        self.assertEqual(md, "just doing `make` should build\n")

    # ── styx-docs (Sphinx + sphinx-immaterial) ──────────────────────────────
    def test_mermaid_div_is_a_block(self):
        md = conv('<figure><div class="mermaid">\n   graph TD\n    a --&gt; b\n'
                  '    b --- c\n  </div><figcaption><p>Cap.</p></figcaption>'
                  '</figure>', "sphinx,mkdocs,abs")
        self.assertEqual(md, "``` mermaid\ngraph TD\n a --> b\n b --- c\n```\n"
                             "\nCap.\n")

    def test_sphinx_simple_list_is_tight(self):
        md = conv('<ul class="simple"><li><p>one</p></li><li><p>two</p></li>'
                  '</ul>', "sphinx,mkdocs,abs")
        self.assertEqual(md, "- one\n- two\n")

    def test_cite_is_emphasis(self):
        """rst `text` (default role) is <cite>, shown italic; pandoc drops it."""
        md = conv("<p>the <cite>styx/</cite> dir</p>", "sphinx,mkdocs,abs")
        self.assertEqual(md, "the *styx/* dir\n")

    def test_sphinx_opt_is_needed_for_styx(self):
        """The recorded recipe (mkdocs,abs) ships `a`` ``b` and unlabelled
        listings; the page is Sphinx markup."""
        frag = ('<p><code class="docutils literal notranslate"><span class="pre">'
                'GPIO</span> <span class="pre">15</span></code></p>'
                '<div class="highlight-rust notranslate"><div class="highlight">'
                '<pre><span></span><span class="k">fn</span> <span class="nf">m'
                '</span>() {}\n</pre></div></div>')
        self.assertEqual(conv(frag, "sphinx,mkdocs,abs"),
                         "`GPIO 15`\n\n``` rust\nfn m() {}\n```\n")


class Sel4Manual(unittest.TestCase):
    """The 12 pdftotext chapters of the seL4 reference manual."""

    @classmethod
    def setUpClass(cls):
        docs = util.docsbuild.DOCS
        cls.pages = []
        with open(os.path.join(docs, "sel4-manual", "index.tsv"),
                  encoding="utf-8") as fh:
            for line in fh:
                if "\t" not in line:
                    continue
                title, url = line.rstrip("\n").split("\t")[-2:]
                path = os.path.join(docs, ".webcache",
                                    hashlib.sha256(url.encode()).hexdigest() + ".txt")
                with open(path, encoding="utf-8") as f2:
                    cls.pages.append((title, os.path.basename(path)[:12], f2.read()))

    def _count(self, rx, flags=re.M):
        return [(t, h, len(re.findall(rx, text, flags)))
                for t, h, text in self.pages
                if re.search(rx, text, flags)]

    def test_twelve_chapters_none_empty(self):
        self.assertEqual(12, len(self.pages))
        self.assertEqual([], [t for t, _h, text in self.pages
                              if len(text.split()) < 100])

    def test_universal(self):
        self.assertEqual([], [(t, util.universal_problems(text)[:3])
                              for t, _h, text in self.pages
                              if util.universal_problems(text)])

    def test_title_is_first_line(self):
        self.assertEqual([], [t for t, _h, text in self.pages
                              if not text.startswith("# " + t + "\n")])

    def test_no_ligatures(self):
        """U+FB00..FB06: 'Notiﬁcation' cannot be found by typing it."""
        self.assertEqual([], self._count("[\ufb00-\ufb06]"))

    def test_no_running_headers(self):
        """'CHAPTER 4. MESSAGE PASSING (IPC)' / '4.2. ENDPOINTS' page heads."""
        self.assertEqual([], self._count(
            r"^(CHAPTER \d+\. [A-Z0-9 ()/,&-]+|\d+\.\d+\. [A-Z0-9 ()/,&:-]+)$"))

    def test_no_page_numbers(self):
        self.assertEqual([], self._count(r"(?:\A|\n\n)\d{1,3}(?=\n\n|\n?\Z)", 0))

    def test_sections_are_headings(self):
        """Every chapter has numbered sections; none is a markdown heading
        (the number and the title sit on separate lines, '5.1' / blank /
        'Notification Objects')."""
        self.assertEqual([], [t for t, _h, text in self.pages
                              if re.search(r"^\d+\.\d+$", text, re.M)
                              and not re.search(r"^##+ ", text, re.M)])

    @unittest.expectedFailure  # out of scope (owner's :Docs list, 2026-12): sel4-manual
    def test_no_backslash_escapes(self):
        self.assertEqual([], self._count(r"\\[_*#\[\]<>|]"))


if __name__ == "__main__":
    unittest.main()
