"""One small test per converter rule the Python documentation depends on.

The golden fixtures (test_sphinx_python_golden.py) are whole page sections, so
one root cause (a leading blank line, say) fails dozens of them at once. Each
test here is the smallest HTML that shows ONE rule, taken from the real markup
of docs.python.org (the page it comes from is named in the docstring), with the
markdown the viewer must show. A failure names the rule that is broken.

Unless a test is about the first line, the comparison ignores leading blank
lines so that the leading-blank-line bug does not mask every other rule.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402

WRAP = ('<html><body><div class="document"><div class="body" role="main">\n'
        '%s\n</div></div></body></html>')
SEL = "div.body[role=main]"


def conv(fragment, anchors=False):
    md, anc = util.convert(WRAP % fragment, selector=SEL, copts="sphinx=python,anc",
                           anchors=True)
    return (md, dict((i, int(n)) for i, n in anc)) if anchors else md


def body(md):
    """Everything after the '# T' title line, without surrounding blank lines."""
    md = md.lstrip("\n")
    assert md.startswith("# T\n"), md[:40]
    return md[4:].strip("\n")


class FirstLine(unittest.TestCase):
    def test_no_leading_blank_line(self):
        """library/abc.html: <span id="module-abc"></span> sits before the
        <h1>. The anchor token is removed from its own line and the blank line
        after it stays, so the file starts with an empty line and every anchor
        of the page is one line late relative to a file without it."""
        md, anc = conv('<section id="s"><span id="module-x"></span><h1>T</h1>'
                       '<p>p</p></section>', anchors=True)
        self.assertEqual(md, "# T\n\np\n")
        self.assertEqual(anc, {"s": 1, "module-x": 1})

    def test_title_does_not_link_to_itself(self):
        """2.7 library/abc.html: the module name in the <h1> is a link to the
        heading's own id."""
        md = conv('<div class="section" id="module-abc"><h1><span class="section-number">28.8. </span>'
                  '<a class="reference internal" href="#module-abc"><code class="xref py py-mod docutils literal notranslate">'
                  '<span class="pre">abc</span></code></a> — Abstract Base Classes'
                  '<a class="headerlink" href="#module-abc">¶</a></h1><p>p</p></div>')
        self.assertEqual(md.lstrip("\n"), "# 28.8. `abc` — Abstract Base Classes\n\np\n")


class NothingLost(unittest.TestCase):
    def test_line_blocks_do_not_truncate_the_page(self):
        """2.7 and 3.5 library/xml.sax.handler.html lose everything after the
        second feature constant (1,761 words): the extract keeps
        role="main" on its root <div>, pandoc then reads only that element,
        and pandoc's div.line-block reader leaves a </div> behind per block,
        so the root "closes" early and the rest of the page is outside it."""
        lb = ('<dl class="data"><dt id="%s"><code class="sig-name descname">%s</code></dt>'
              '<dd><div class="line-block">\n<div class="line">value: 1</div>\n'
              '<div class="line">access: read-only</div>\n</div>\n</dd></dl>\n')
        md = conv('<div class="section" id="s"><h1>T</h1>\n' + lb % ("a", "a") + lb % ("b", "b")
                  + lb % ("c", "c") + '<p>The end.</p></div>')
        self.assertIn("`c`", md)
        self.assertIn("The end.", md)
        self.assertEqual(body(md), "## `a`\n\nvalue: 1  \naccess: read-only\n\n"
                                   "## `b`\n\nvalue: 1  \naccess: read-only\n\n"
                                   "## `c`\n\nvalue: 1  \naccess: read-only\n\nThe end.")

    def test_section_called_comments_is_kept(self):
        """reference/lexical_analysis.html, every version: the section
        "Comments" has id="comments", which the generic rule deletes as a
        blog's reader-comment block (51 words and the std:label `comments`)."""
        md, anc = conv('<section id="s"><h1>T</h1><section id="comments"><h2>Comments</h2>'
                       '<p>A comment starts with a hash.</p></section></section>', anchors=True)
        self.assertEqual(body(md), "## Comments\n\nA comment starts with a hash.")
        self.assertIn("comments", anc)

    def test_local_contents_list_is_dropped_and_headings_are_plain(self):
        """faq/programming.html (3.11+): <nav class="contents local"> is the
        page's own question list; ruling 5 drops it. The headings must not
        link back into it (a.toc-backref)."""
        md = conv('<section id="s"><h1>T</h1><nav class="contents local" id="contents"><ul class="simple">'
                  '<li><p><a class="reference internal" href="#q" id="id1">Q one?</a></p></li>'
                  '<li><p><a class="reference internal" href="#r" id="id2">Q two?</a></p></li></ul></nav>'
                  '<section id="q"><h2><a class="toc-backref" href="#id1" role="doc-backlink">Q one?</a>'
                  '<a class="headerlink" href="#q">¶</a></h2><p>A.</p></section></section>')
        self.assertEqual(body(md), "## Q one?\n\nA.")

    def test_inline_svg_leaves_its_title(self):
        """c-api/lifecycle.html, howto/logging.html: an inline <svg> diagram.
        Neither a base64 data: URI nor nothing at all: the reader must be told
        a figure stood here, by its <title>."""
        md = conv('<section id="s"><h1>T</h1><p>The figure:</p><svg height="10pt" width="10pt" '
                  'xmlns="http://www.w3.org/2000/svg"><g id="graph0" class="graph"><title>Life Events</title>'
                  '<text x="1" y="1">tp_new</text></g></svg><p>Explanation.</p></section>')
        self.assertNotIn("data:image", md)
        self.assertIn("Life Events", md)


class Footnotes(unittest.TestCase):
    """The rendering the tool settled on, and the only one the viewer can
    follow in both directions through the .anc file:

        reference   [[N]](#<id of the note>)        shows "[N]", as the site does
        note        [[N](#<id of its first reference>)] text

    (GFM's own `[^N]` / `[^N]: text` reads as well, but nothing in the viewer
    follows it.) What matters either way: the page's own number, the brackets,
    one block per note, no empty stub definitions, both docutils generations."""
    def test_docutils_018_footnote(self):
        """library/configparser.html: one footnote referenced twice. pandoc
        turns each role=doc-noteref into its own numbered note with an EMPTY
        definition and renumbers them in reading order, so the page's "[2]"
        read "[^1]" and "[^2]"; the real note was left as a paragraph under a
        label line of back-links. (Seen in the first builds; kept as the
        regression test for the link form.)"""
        md = conv('<section id="s"><h1>T</h1><p>One <a class="footnote-reference brackets" href="#f2" id="r1" role="doc-noteref">'
                  '<span class="fn-bracket">[</span>2<span class="fn-bracket">]</span></a> and again '
                  '<a class="footnote-reference brackets" href="#f2" id="r2" role="doc-noteref"><span class="fn-bracket">[</span>2'
                  '<span class="fn-bracket">]</span></a>.</p><p class="rubric">Footnotes</p><aside class="footnote-list brackets">'
                  '<aside class="footnote brackets" id="f2" role="doc-footnote"><span class="label"><span class="fn-bracket">[</span>2'
                  '<span class="fn-bracket">]</span></span><span class="backrefs">(<a role="doc-backlink" href="#r1">1</a>,'
                  '<a role="doc-backlink" href="#r2">2</a>)</span><p>The note.</p></aside></aside></section>')
        self.assertEqual(body(md), "One [[2]](#f2) and again [[2]](#f2).\n\n**Footnotes**\n\n[[2](#r1)] The note.")

    def test_docutils_015_footnote(self):
        """2.7 library/abc.html: the reference is <a class="footnote-reference
        brackets">1</a> (brackets drawn by CSS), the note a dl.footnote."""
        md = conv('<div class="section" id="s"><h1>T</h1><p>One <a class="footnote-reference brackets" href="#f1" id="r1">1</a>.</p>'
                  '<p class="rubric">Footnotes</p><dl class="footnote brackets"><dt class="label" id="f1"><span class="brackets">'
                  '<a class="fn-backref" href="#r1">1</a></span></dt><dd><p>The note.</p></dd></dl></div>')
        self.assertEqual(body(md), "One [[1]](#f1).\n\n**Footnotes**\n\n[[1](#r1)] The note.")

    def test_footnote_reference_in_a_table_header(self):
        """c-api/typeobj.html 'tp slots' table."""
        md = conv('<section id="s"><h1>T</h1><table class="docutils align-default"><thead><tr class="row-odd">'
                  '<th class="head"><p>Slot <a class="footnote-reference brackets" href="#slots" id="id1" role="doc-noteref">'
                  '<span class="fn-bracket">[</span>1<span class="fn-bracket">]</span></a></p></th><th class="head"><p>Info</p></th></tr></thead>'
                  '<tbody><tr class="row-odd"><td><p>(<a class="reference internal" href="#g"><code class="xref c c-member docutils literal notranslate">'
                  '<span class="pre">tp_getattr</span></code></a>)</p></td><td><p>X</p></td></tr></tbody></table>'
                  '<aside class="footnote-list brackets"><aside class="footnote brackets" id="slots" role="doc-footnote"><span class="label">'
                  '<span class="fn-bracket">[</span><a role="doc-backlink" href="#id1">1</a><span class="fn-bracket">]</span></span>'
                  '<p>A slot name in parentheses is deprecated.</p></aside></aside></section>')
        self.assertEqual(body(md), "| Slot [[1]](#slots)   | Info |\n|----------------------|------|\n"
                                   "| ([`tp_getattr`](#g)) | X    |\n\n"
                                   "[[1](#id1)] A slot name in parentheses is deprecated.")


class Tables(unittest.TestCase):
    def test_cells_keep_inline_markup(self):
        """builtins/stdtypes.html, Boolean Operations."""
        md = conv('<section id="s"><h1>T</h1><table class="docutils align-default"><thead><tr class="row-odd"><th class="head"><p>Operation</p></th>'
                  '<th class="head"><p>Result</p></th></tr></thead><tbody><tr class="row-even"><td><p><code class="docutils literal notranslate">'
                  '<span class="pre">x</span> <span class="pre">or</span> <span class="pre">y</span></code></p></td><td><p>if <em>x</em> is true, '
                  'then <em>x</em>, else <code class="docutils literal notranslate"><span class="pre">False</span></code> (see '
                  '<a class="reference internal" href="#f"><code class="xref py py-func docutils literal notranslate"><span class="pre">f()</span>'
                  '</code></a>)</p></td></tr></tbody></table></section>')
        self.assertEqual(body(md),
                         "| Operation | Result                                                   |\n"
                         "|-----------|----------------------------------------------------------|\n"
                         "| `x or y`  | if *x* is true, then *x*, else `False` (see [`f()`](#f)) |")

    def test_cell_with_a_list_stays_a_table(self):
        """library/re.html, the (?P<name>...) table: each right-hand cell is a
        bullet list. The columns must survive (ruling 2: items inline, "• a • b"); the
        linearised form loses which context each way belongs to."""
        md = conv('<section id="s"><h1>T</h1><table class="docutils align-default"><thead><tr class="row-odd"><th class="head"><p>Context</p></th>'
                  '<th class="head"><p>Ways</p></th></tr></thead><tbody><tr class="row-even"><td><p>in the pattern</p></td><td><ul class="simple">'
                  '<li><p><code class="docutils literal notranslate"><span class="pre">(?P=quote)</span></code> (as shown)</p></li>'
                  '<li><p><code class="docutils literal notranslate"><span class="pre">\\1</span></code></p></li></ul></td></tr></tbody></table></section>')
        self.assertEqual(body(md),
                         "| Context        | Ways                             |\n"
                         "|----------------|----------------------------------|\n"
                         "| in the pattern | • `(?P=quote)` (as shown) • `\\1` |")

    def test_line_block_cells_become_rows(self):
        """builtins/functions.html: the index of built-ins is a layout table of
        four line-blocks; the page draws one line per name."""
        md = conv('<section id="s"><h1>T</h1><table class="docutils align-default"><thead><tr class="row-odd"><th class="head" colspan="2">'
                  '<p>Built-in Functions</p></th></tr></thead><tbody><tr class="row-even"><td><div class="line-block"><div class="line">'
                  '<strong>A</strong></div><div class="line"><a class="reference internal" href="#abs"><code class="xref py py-func docutils literal notranslate">'
                  '<span class="pre">abs()</span></code></a></div></div></td><td><div class="line-block"><div class="line"><strong>E</strong></div>'
                  '<div class="line"><a class="reference internal" href="#eval"><code class="xref py py-func docutils literal notranslate">'
                  '<span class="pre">eval()</span></code></a></div></div></td></tr></tbody></table></section>')
        self.assertEqual(body(md),
                         "| Built-in Functions |                   |\n"
                         "|--------------------|-------------------|\n"
                         "| **A**              | **E**             |\n"
                         "| [`abs()`](#abs)    | [`eval()`](#eval) |")

    def test_object_description_in_a_cell(self):
        """reference/datamodel.html 'Special read-only attributes': the first
        column is a dl.py.attribute (49 such tables on 31 pages of 3.15). It
        stays a table row; the name is a code span and carries the anchor."""
        md, anc = conv('<section id="s"><h1>T</h1><table class="docutils align-default"><thead><tr class="row-odd"><th class="head"><p>Attribute</p></th>'
                       '<th class="head"><p>Meaning</p></th></tr></thead><tbody><tr class="row-even"><td><dl class="py attribute">'
                       '<dt class="sig sig-object py" id="function.__doc__"><span class="sig-prename descclassname"><span class="pre">function.</span></span>'
                       '<span class="sig-name descname"><span class="pre">__doc__</span></span><a class="headerlink" href="#function.__doc__">¶</a></dt>'
                       '<dd></dd></dl></td><td><p>The docstring, or <code class="docutils literal notranslate"><span class="pre">None</span></code>.</p>'
                       '<div class="versionadded"><p><span class="versionmodified added">Added in version 3.10.</span></p></div></td></tr></tbody></table></section>',
                       anchors=True)
        self.assertEqual(body(md),
                         "| Attribute | Meaning |\n"
                         "|----|----|\n"
                         "| `function.__doc__` | The docstring, or `None`.<br>**Added in version 3.10.** |")
        self.assertEqual(md.lstrip("\n").split("\n")[anc["function.__doc__"] - 1 - (md.startswith("\n"))][:22],
                         "| `function.__doc__` |")

    def test_link_text_in_brackets(self):
        """library/audit_events.html: the reference column reads [1] [2]."""
        md = conv('<section id="s"><h1>T</h1><p>See <a class="reference internal" href="os.html#os.fork">[1]</a>.</p></section>')
        self.assertEqual(body(md), "See [[1]](os.html#os.fork).")

    def test_layout_table_of_biglinks(self):
        """2.7 .. 3.8 index.html: table.contentstable holds two columns of
        <p class="biglink">link<br>description</p>; a pipe table puts a whole
        column on one line. Ruling 2: a layout table is unwrapped to its blocks."""
        md = conv('<h1>T</h1><table class="contentstable" align="center"><tr><td width="50%"><p class="biglink">'
                  '<a class="biglink" href="tutorial/index.html">Tutorial</a><br/><span class="linkdescr">start here</span></p>'
                  '<p class="biglink"><a class="biglink" href="library/index.html">Library Reference</a><br/>'
                  '<span class="linkdescr">keep this under your pillow</span></p></td><td width="50%"><p class="biglink">'
                  '<a class="biglink" href="faq/index.html">FAQs</a><br/><span class="linkdescr">frequently asked questions</span></p></td></tr></table>')
        self.assertEqual(body(md),
                         "[Tutorial](tutorial/index.html)  \nstart here\n\n"
                         "[Library Reference](library/index.html)  \nkeep this under your pillow\n\n"
                         "[FAQs](faq/index.html)  \nfrequently asked questions")


class Anchors(unittest.TestCase):
    def test_ids_on_boxes_and_listings(self):
        """library/typing.html (module-typing sits on the page's versionadded
        box: 80 links from other pages), library/shlex.html (a label on a
        warning), extending/first-extension-module.html (a label on a code
        block). The box is rebuilt with attrs = {} and the id goes with it:
        29 ids on 23 pages of 3.15."""
        md, anc = conv('<section id="s"><h1>T</h1><div class="versionadded" id="module-typing"><p><span class="versionmodified added">'
                       'Added in version 3.5.</span></p></div><div class="admonition warning" id="shlex-quote-warning">'
                       '<p class="admonition-title">Warning</p><p>Careful.</p></div><div class="highlight-c notranslate" id="src">'
                       '<div class="highlight"><pre><span></span><span class="kt">int</span> <span class="n">x</span><span class="p">;</span>\n'
                       '</pre></div></div></section>', anchors=True)
        lines = md.lstrip("\n").split("\n")
        off = 1 if md.startswith("\n") else 0
        self.assertEqual(lines[anc.get("module-typing", 0) - 1 - off], "> **Added in version 3.5.**")
        self.assertEqual(lines[anc.get("shlex-quote-warning", 0) - 1 - off], "> [!WARNING]")
        self.assertIn(lines[anc.get("src", 0) - 1 - off], ("``` c", "int x;"))

    def test_grammar_token_points_at_its_production(self):
        """reference/expressions.html: each production's name carries an id
        inside the <pre>. All of them are recorded on the fence line (251
        std:token symbols of 3.15), so every token of a 12-production block
        jumps to the same place."""
        md, anc = conv('<section id="s"><h1>T</h1><pre>\n<strong id="grammar-token-list-display">list_display</strong>'
                       ' ::=  "[" [<a class="reference internal" href="#grammar-token-list-comprehension"><code class="xref docutils literal notranslate">'
                       '<span class="pre">list_comprehension</span></code></a>] "]"\n<strong id="grammar-token-list-comprehension">list_comprehension</strong>'
                       ' ::=  expression list_for\n</pre></section>', anchors=True)
        lines = md.lstrip("\n").split("\n")
        off = 1 if md.startswith("\n") else 0
        self.assertTrue(lines[anc["grammar-token-list-display"] - 1 - off].startswith("list_display ::="))
        self.assertTrue(lines[anc["grammar-token-list-comprehension"] - 1 - off].startswith("list_comprehension ::="))


    def test_id_on_a_list_item(self):
        """2.7 library/stdtypes.html "Truth Value Testing": <li id="index-4">
        (an index target). The anchor marker is written as the item's first
        text, ahead of its <p>, and what is left is an item that opens with an
        empty "- " line (trailing space) and its text a paragraph below."""
        md, anc = conv('<section id="s"><h1>T</h1><ul id="index-3"><li><p><code class="docutils literal notranslate"><span class="pre">None</span>'
                       '</code></p></li><li id="index-4"><p><code class="docutils literal notranslate"><span class="pre">False</span></code></p></li>'
                       '<li><p>zero</p></li></ul></section>', anchors=True)
        self.assertEqual(body(md), "- `None`\n\n- `False`\n\n- zero")
        off = 1 if md.startswith("\n") else 0
        self.assertEqual(md.lstrip("\n").split("\n")[anc["index-4"] - 1 - off], "- `False`")

    def test_id_on_the_pre_of_a_production(self):
        """2.7 reference/simple_stmts.html: <pre id="index-17"><strong
        id="grammar-token-pass-stmt">. When the <pre> has an id of its own,
        neither id is recorded (5 std:token symbols of 2.7 fall back to line 1)."""
        md, anc = conv('<section id="s"><h1>T</h1><pre id="index-17">\n<strong id="grammar-token-pass-stmt">pass_stmt</strong> ::=  "pass"\n</pre></section>',
                       anchors=True)
        self.assertIn("index-17", anc)
        self.assertIn("grammar-token-pass-stmt", anc)


class Inline(unittest.TestCase):
    def test_c_expr_is_code(self):
        """c-api/arg.html: the :c:expr: role (span.c-expr.sig-inline, 491 on 59
        pages of 3.15) is set in the code font; as plain text it also needs
        backslashes (`char \\*const\\*`)."""
        md = conv('<section id="s"><h1>T</h1><p>The parameter is <span class="c-expr sig sig-inline c"><span class="kt">char</span>'
                  '<span class="w"> </span><span class="p">*</span><span class="k">const</span><span class="p">*</span></span> in C, a '
                  '<span class="c-expr sig sig-inline c"><a class="reference internal" href="#c.PyObject"><span class="n">PyObject</span></a>'
                  '<span class="p">*</span></span>.</p></section>')
        self.assertEqual(body(md), "The parameter is `char *const*` in C, a [`PyObject*`](#c.PyObject).")

    def test_kbd_is_code(self):
        """using/cmdline.html (251 <kbd> on 28 pages of 3.15)."""
        md = conv('<section id="s"><h1>T</h1><p>Press <kbd class="kbd docutils literal notranslate">Ctrl</kbd>-'
                  '<kbd class="kbd docutils literal notranslate">D</kbd> to exit.</p></section>')
        self.assertEqual(body(md), "Press `Ctrl`-`D` to exit.")

    def test_bold_term_holding_strong(self):
        """whatsnew/3.6.html see-also entries (239 terms on 46 pages of 3.15):
        <dt><a><strong>PEP 498</strong></a> – ...</dt> must not nest ** in **."""
        md = conv('<section id="s"><h1>T</h1><dl class="simple"><dt><a class="pep reference external" href="https://peps.python.org/pep-0498/">'
                  '<strong>PEP 498</strong></a> – Literal String Interpolation.</dt><dd><p>PEP written by Eric V. Smith.</p></dd></dl></section>')
        self.assertEqual(body(md), "- **[PEP 498](https://peps.python.org/pep-0498/) – Literal String Interpolation.**\n\n"
                                   "  PEP written by Eric V. Smith.")


class Blocks(unittest.TestCase):
    def test_sidebar_and_topic_titles(self):
        """library/argparse.html (aside.sidebar "Tutorial"), howto/regex.html
        (aside.topic "Abstract"): a titled box, not a stray one-word paragraph.
        Ruling 3 (tight callouts): the body follows the title line with no
        blank ">" line between them."""
        md = conv('<section id="s"><h1>T</h1><aside class="sidebar"><p class="sidebar-title">Tutorial</p><p>This page is the reference.</p></aside>'
                  '<aside class="topic"><p class="topic-title">Abstract</p><p>This document is a tutorial.</p></aside></section>')
        self.assertEqual(body(md), "> **Tutorial**\n> This page is the reference.\n\n"
                                   "> **Abstract**\n> This document is a tutorial.")

    def test_list_item_holding_a_definition_list(self):
        """library/tkinter.html See-also box: <ul><li><dl class="simple">."""
        md = conv('<section id="s"><h1>T</h1><ul class="simple"><li><dl class="simple"><dt><a class="reference external" href="https://tkdocs.com/">'
                  'TkDocs</a></dt><dd><p>Extensive tutorial.</p></dd></dl></li></ul></section>')
        self.assertEqual(body(md), "- **[TkDocs](https://tkdocs.com/)**\n\n  Extensive tutorial.")

    def test_empty_blockquote_leaves_nothing(self):
        """2.7 library/stdtypes.html: the source has <blockquote><div></div>
        </blockquote>; it must not become a lone "> " line."""
        md = conv('<section id="s"><h1>T</h1><p>before</p><blockquote>\n<div></div></blockquote><p>after</p></section>')
        self.assertEqual(body(md), "before\n\nafter")

    def test_default_highlight_is_python_when_pygments_lexed_it(self):
        """2.7 library/abc.html: every listing is <div class="highlight-default">
        ("try Python"). A block Pygments did highlight (token spans inside) is
        Python; one it could not lex stays unlabelled."""
        md = conv('<div class="section" id="s"><h1>T</h1><div class="highlight-default notranslate"><div class="highlight"><pre><span></span>'
                  '<span class="k">class</span> <span class="nc">C</span><span class="p">:</span>\n    <span class="k">pass</span>\n</pre></div></div>'
                  '<div class="highlight-default notranslate"><div class="highlight"><pre><span></span>\\a      \\b\n</pre></div></div></div>')
        self.assertEqual(body(md), "``` python\nclass C:\n    pass\n```\n\n```\n\\a      \\b\n```")

    def test_signature_forms(self):
        """Signatures must read exactly as the site prints them."""
        def sig(html):
            return body(conv('<section id="s"><h1>T</h1>' + html + '</section>')).split("\n")[0]
        p = '<em class="sig-param"><span class="n"><span class="pre">%s</span></span></em>'
        self.assertEqual(sig(
            '<dl class="py function"><dt class="sig sig-object py" id="print"><span class="sig-name descname"><span class="pre">print</span></span>'
            '<span class="sig-paren">(</span><em class="sig-param"><span class="o"><span class="pre">*</span></span><span class="n"><span class="pre">objects</span></span></em>, '
            '<em class="sig-param"><span class="n"><span class="pre">sep</span></span><span class="o"><span class="pre">=</span></span>'
            '<span class="default_value"><span class="pre">\'</span> <span class="pre">\'</span></span></em>, '
            '<em class="sig-param"><span class="n"><span class="pre">end</span></span><span class="o"><span class="pre">=</span></span>'
            '<span class="default_value"><span class="pre">\'\\n\'</span></span></em><span class="sig-paren">)</span>'
            '<a class="headerlink" href="#print">¶</a></dt><dd><p>x</p></dd></dl>'),
            "## `print(*objects, sep=' ', end='\\n')`")
        self.assertEqual(sig(
            '<dl class="py function"><dt class="sig sig-object py" id="abs"><span class="sig-name descname"><span class="pre">abs</span></span>'
            '<span class="sig-paren">(</span>' + p % "number" + ', <span class="positional-only-separator o"><abbr title="Positional-only parameter separator (PEP 570)">'
            '<span class="pre">/</span></abbr></span><span class="sig-paren">)</span></dt><dd><p>x</p></dd></dl>'),
            "## `abs(number, /)`")
        self.assertEqual(sig(
            '<dl class="function"><dt id="range"><code class="sig-name descname">range</code><span class="sig-paren">(</span><em class="sig-param">start</em>, '
            '<em class="sig-param">stop</em><span class="optional">[</span>, <em class="sig-param">step</em><span class="optional">]</span>'
            '<span class="sig-paren">)</span><a class="headerlink" href="#range">¶</a></dt><dd><p>x</p></dd></dl>'),
            "## `range(start, stop[, step])`")
        self.assertEqual(sig(
            '<dl class="py method"><dt class="sig sig-object py" id="x.expired"><span class="sig-name descname"><span class="pre">expired</span></span>'
            '<span class="sig-paren">(</span><span class="sig-paren">)</span> <span class="sig-return"><span class="sig-return-icon">→</span> '
            '<span class="sig-return-typehint"><a class="reference internal" href="#bool"><span class="pre">bool</span></a></span></span></dt><dd><p>x</p></dd></dl>'),
            "## `expired() → bool`")
        self.assertEqual(sig(
            '<dl class="py decorator"><dt class="sig sig-object py" id="abc.abstractmethod"><span class="sig-prename descclassname"><span class="pre">@</span>'
            '<span class="pre">abc.</span></span><span class="sig-name descname"><span class="pre">abstractmethod</span></span></dt><dd><p>x</p></dd></dl>'),
            "## `@abc.abstractmethod`")
        self.assertEqual(sig(
            '<dl class="c function"><dt class="sig sig-object c" id="c.PyArg_ParseTuple"><span class="kt"><span class="pre">int</span></span><span class="w"> </span>'
            '<span class="sig-name descname"><span class="n"><span class="pre">PyArg_ParseTuple</span></span></span><span class="sig-paren">(</span>'
            '<a class="reference internal" href="#c.PyObject"><span class="n"><span class="pre">PyObject</span></span></a><span class="w"> </span>'
            '<span class="p"><span class="pre">*</span></span><span class="n"><span class="pre">args</span></span>, <span class="k"><span class="pre">const</span></span>'
            '<span class="w"> </span><span class="kt"><span class="pre">char</span></span><span class="w"> </span><span class="p"><span class="pre">*</span></span>'
            '<span class="n"><span class="pre">format</span></span>, <span class="p"><span class="pre">...</span></span><span class="sig-paren">)</span></dt><dd><p>x</p></dd></dl>'),
            "## `int PyArg_ParseTuple(PyObject *args, const char *format, ...)`")

    def test_overloads_and_member_depth(self):
        """Several <dt> for one <dd> are consecutive headings; a method is one
        level below its class; three names share one description."""
        md = conv('<section id="s"><h1>T</h1><dl class="py class"><dt class="sig sig-object py" id="range"><em class="property">'
                  '<span class="k"><span class="pre">class</span></span><span class="w"> </span></em><span class="sig-name descname"><span class="pre">range</span></span>'
                  '<span class="sig-paren">(</span><em class="sig-param"><span class="n"><span class="pre">stop</span></span></em><span class="sig-paren">)</span></dt>'
                  '<dt class="sig sig-object py"><em class="property"><span class="k"><span class="pre">class</span></span><span class="w"> </span></em>'
                  '<span class="sig-name descname"><span class="pre">range</span></span><span class="sig-paren">(</span><em class="sig-param"><span class="n">'
                  '<span class="pre">start</span></span></em>, <em class="sig-param"><span class="n"><span class="pre">stop</span></span></em><span class="sig-paren">)</span></dt>'
                  '<dd><p>A range.</p><dl class="py method"><dt class="sig sig-object py" id="range.count"><span class="sig-name descname"><span class="pre">count</span></span>'
                  '<span class="sig-paren">(</span><em class="sig-param"><span class="n"><span class="pre">x</span></span></em><span class="sig-paren">)</span></dt>'
                  '<dd><p>Count.</p></dd></dl></dd></dl></section>')
        self.assertEqual(body(md), "## `class range(stop)`\n\n## `class range(start, stop)`\n\nA range.\n\n### `count(x)`\n\nCount.")

    def test_version_boxes_and_admonitions(self):
        """Deprecated-removed, Availability, a version note nested in a note,
        a see-also box."""
        md = conv('<section id="s"><h1>T</h1><div class="deprecated-removed"><p><span class="versionmodified">Deprecated since version 3.11, '
                  'removed in version 3.13: </span>Class methods can no longer wrap descriptors.</p></div>'
                  '<div class="availability docutils container"><p><a class="reference internal" href="intro.html#availability">'
                  '<span class="std std-ref">Availability</span></a>: Unix, Windows.</p><p>The function is limited on WASI.</p></div>'
                  '<div class="admonition note"><p class="admonition-title">Note</p><p>Text.</p><div class="versionchanged"><p>'
                  '<span class="versionmodified changed">Changed in version 3.3: </span>More.</p></div></div>'
                  '<div class="admonition seealso"><p class="admonition-title">See also</p><p><a class="reference external" '
                  'href="https://peps.python.org/pep-0790/"><strong>PEP 790</strong></a> – schedule</p></div></section>')
        self.assertEqual(body(md),
                         "> **Deprecated since version 3.11, removed in version 3.13:** Class methods can no longer wrap descriptors.\n\n"
                         "[Availability](intro.html#availability): Unix, Windows.\n\nThe function is limited on WASI.\n\n"
                         "> [!NOTE]\n> Text.\n>\n> > **Changed in version 3.3:** More.\n\n"
                         "> [!NOTE] See also\n> [**PEP 790**](https://peps.python.org/pep-0790/) – schedule")

    def test_code_in_list_item_and_doctest(self):
        """library/argparse.html: a doctest block inside a bullet keeps the
        list indentation, the prompt and the blank line before the output."""
        md = conv('<section id="s"><h1>T</h1><ul><li><p><code class="docutils literal notranslate"><span class="pre">\'store\'</span></code> - stores. For example:</p>'
                  '<div class="highlight-python3 notranslate"><div class="highlight"><pre><span></span><span class="gp">&gt;&gt;&gt; </span>'
                  '<span class="n">p</span> <span class="o">=</span> <span class="n">f</span><span class="p">(</span><span class="p">)</span>\n'
                  '<span class="gp">... </span>    <span class="n">g</span><span class="p">()</span>\n\n<span class="go">Namespace(foo=\'1\')</span>\n</pre></div></div></li>'
                  '<li><p>second</p></li></ul></section>')
        self.assertEqual(body(md), "- `'store'` - stores. For example:\n\n  ``` python\n  >>> p = f()\n  ...     g()\n\n"
                                   "  Namespace(foo='1')\n  ```\n\n- second")


if __name__ == "__main__":
    unittest.main()
