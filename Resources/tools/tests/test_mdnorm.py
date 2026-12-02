"""mdnorm.py (the pandoc-verified markdown normaliser) and docs_lint.py.

    cd ~/.config/nvim
    python3 -m unittest discover -s Resources/tools/tests -p 'test_mdnorm.py' -v

Fixtures     fixtures/mdnorm/<case>.input is markdown as the pipeline hands it
             to mdnorm (webextract content | pandoc | webextract clean);
             <case>.md is what mdnorm must make of it. Each case also checks
             the guarantee: the result is verified, a second run changes
             nothing, and the independent (paranoid) comparison of the input
             with the result passes.
Backslashes  ruling 13: an author's literal backslash is shown once, as
             written, and never stripped (`a,\\; b`, `C:\\_tmp`, `48\\%`).
Guarantee    a file ends verified or untouched.
Pipeline     the HTML repros of sets_a G9 and sets_d G5, through the real
             pipeline: the stored form reads back as the author's text.
Goldens      normalise(golden) == golden for every fixtures/*/*.md: a golden
             is mdnorm's fixed point, or one of the two is wrong.
Lint         docs_lint.py's categories, its false positives, built sites.
"""
import glob
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402
import docsbuild  # noqa: E402
import mdnorm  # noqa: E402
import docs_lint  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "mdnorm")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def plain(md):
    """What pandoc reads in the markdown, as text: the reader's view."""
    p = subprocess.run(["pandoc", "-f", "gfm", "-t", "plain", "--wrap=none"],
                       input=md.encode("utf-8"), stdout=subprocess.PIPE, check=True)
    return p.stdout.decode("utf-8")


def norm(text):
    out, rep = mdnorm.normalise(text, paranoid=True)
    return out, rep


class Fixtures(unittest.TestCase):
    """Every fixtures/mdnorm/<case>.input against its <case>.md."""

    @classmethod
    def generate(cls):
        for path in sorted(glob.glob(os.path.join(FIX, "*.input"))):
            case = os.path.basename(path)[:-6]

            def t(self, case=case):
                self.check(case)
            setattr(cls, "test_" + case, t)

    def check(self, case):
        src = read(os.path.join(FIX, case + ".input"))
        want = read(os.path.join(FIX, case + ".md"))
        got, rep = norm(src)
        self.assertTrue(rep["verified"], rep["failed"])
        self.assertEqual("", rep["failed"])
        self.assertEqual(want, got)
        again, rep2 = mdnorm.normalise(got)
        self.assertEqual(got, again, "second run changed the file")


Fixtures.generate()


class Backslashes(unittest.TestCase):
    """Ruling 13. The stored form is markdown whose text, read back by pandoc,
    is exactly what the author wrote; the viewer conceals the first backslash
    of an escape, so `\\\\;` shows as the one backslash of `\\;`."""

    def setUp(self):
        self.src = read(os.path.join(FIX, "literal_backslash.input"))
        self.out, self.rep = norm(self.src)

    def test_text_read_back_is_unchanged(self):
        self.assertEqual(plain(self.src), plain(self.out))

    def test_author_backslashes_read_back_once(self):
        text = plain(self.out)
        for s in ("a,\\; b \\{x\\}", "C:\\_tmp", "C:\\tmp", "\\\\server\\share",
                  "48\\%)", "(\\*)", 'egrep "\\cite\\{[^\\}]*\\}"', "\\(a\\) \\$x",
                  "^\\s*\\d+\\.\\d+$", "%s/\\\\section{\\([^}]*\\)}/=\\1=/gc"):
            self.assertIn(s, text)

    def test_stored_form(self):
        # one backslash more than shown before punctuation, none extra before
        # a letter (`C:\tmp`, `\n`): CommonMark escapes only punctuation
        for s in ("a,\\\\; b \\\\{x\\\\}", "C:\\\\_tmp", "C:\\tmp", "48\\\\%)",
                  "%s/\\\\\\section{\\\\([^}]*\\\\)}/=\\1=/gc"):
            self.assertIn(s, self.out)

    def test_lone_backslash_before_punctuation_is_never_stripped(self):
        # hand-written markdown: not pandoc's escapes, not mdnorm's to remove
        out, _ = norm("TeX a,\\; b \\{x\\} and 48\\% and \\(x\\) and it\\'s.\n")
        self.assertEqual("TeX a,\\; b \\{x\\} and 48\\% and \\(x\\) and it\\'s.\n", out)

    def test_pandoc_escapes_go(self):
        out, _ = norm("\\_\\_init\\_\\_()\n\narr\\[0\\] and char \\*p and -\\> and x\\_y\n")
        self.assertEqual("`__init__()`\n\narr[0] and char *p and -> and x_y\n", out)

    def test_escaped_backslash_before_a_letter_is_dropped(self):
        out, _ = norm("a path C:\\\\Users\\\\me and a \\\\n in prose\n")
        self.assertEqual("a path C:\\Users\\me and a \\n in prose\n", out)

    def test_tex_inside_math_is_tex(self):
        out, _ = norm("\\$\\$ \\log(-1),\\\\; \\arccos(1.01) \\$\\$\n")
        self.assertEqual("$$ \\log(-1),\\; \\arccos(1.01) $$\n", out)


class Rules(unittest.TestCase):
    """The single rules the fixtures exercise, one line each."""

    def same(self, src, want):
        got, rep = norm(src)
        self.assertTrue(rep["verified"])
        self.assertEqual(want, got)
        self.assertEqual(got, mdnorm.normalise(got)[0])

    def test_source_bracket_link(self):
        self.same("x [\\[source\\]](https://e.org/m.html#f) y\n", "x [source](https://e.org/m.html#f) y\n")

    def test_docutils_reference_keeps_its_label(self):
        self.same("see [\\[1\\]](#id3) and [\\[friis\\]](#friis).\n", "see [[1]](#id3) and [[friis]](#friis).\n")

    def test_docutils_definition_keeps_its_label(self):
        self.same("\\[[1](#id1)\\] T. Author, 1999.\n", "[[1](#id1)] T. Author, 1999.\n")
        self.same("[[1](#id1)] T. Author, 1999.\n", "[[1](#id1)] T. Author, 1999.\n")

    def test_source_link_to_a_fragment_is_a_label(self):
        self.same("x [\\[source\\]](#viewcode) y\n", "x [[source]](#viewcode) y\n")

    def test_compact_table_is_not_padded(self):
        src = "| a | b |\n|----|----|\n| \\- | \\- |\n| \\_\\_u8 | x\\_y |\n"
        self.same(src, "| a | b |\n|----|----|\n| - | - |\n| __u8 | x_y |\n")

    def test_aligned_table_delimiter_row_resized(self):
        src = "| macro  | x |\n|--------|---|\n| \\_IO   | a |\n| \\_IOW  | b |\n"
        self.same(src, "| macro | x |\n|-------|---|\n| _IO   | a |\n| _IOW  | b |\n")

    def test_column_narrows_to_pandocs_minimum(self):
        # `\_\_u8` made the column six wide; `__u8` needs four. A column of
        # one-character operators (`\+`, docusaurus_bpftrace_language) is
        # already at pandoc's minimum of three, `| +   |` under `|-----|`,
        # which is how pandoc lays out every such column (sx_nbsphinx).
        self.same("| x      | y |\n|--------|---|\n| \\_\\_u8 | a |\n| ab     | b |\n",
                  "| x    | y |\n|------|---|\n| __u8 | a |\n| ab   | b |\n")
        self.same("|     | op       |\n|-----|----------|\n| \\+  | addition |\n| \\-  | minus    |\n",
                  "|     | op       |\n|-----|----------|\n| +   | addition |\n| -   | minus    |\n")

    def test_aligned_table_in_blockquote(self):
        src = "> | macro  | x |\n> |--------|---|\n> | \\_IO   | a |\n> | \\_IOW  | b |\n"
        self.same(src, "> | macro | x |\n> |-------|---|\n> | _IO   | a |\n> | _IOW  | b |\n")

    def test_placeholder_of_several_words_is_one_code_span(self):
        self.same("> \\<cpu number\\>,...,\\<cpu number\\>\n", "> `<cpu number>,...,<cpu number>`\n")

    def test_broken_placeholder_range_is_one_span(self):
        # v4.19 kernel-parameters: the page's own typo `-cpu number>`
        self.same("> \\<cpu number\\>-cpu number\\>:\\<used size\\>/\\<group size\\>\n",
                  "> `<cpu number>-cpu number>:<used size>/<group size>`\n")

    def test_synopsis_line_is_one_span(self):
        # fortinet: placeholders separated only by spaces
        self.same("\\<tag\\> \\<command\\> \\<arg1 arg2 …\\>\n", "`<tag> <command> <arg1 arg2 …>`\n")
        self.same("- \\<a\\> \\<b\\>\n", "- `<a> <b>`\n")
        # not in prose: each placeholder is its own span
        self.same("Use \\<a\\> and \\<b\\> here.\n", "Use `<a>` and `<b>` here.\n")

    def test_footnote_definition_is_prose(self):
        # emudev dominator: `[^6]: ...` is not a link reference definition
        self.same("x[^6]\n\n[^6]: SAP AG. 2012 \\[2008\\]. Retrieved 2013.\n",
                  "x[^6]\n\n[^6]: SAP AG. 2012 [2008]. Retrieved 2013.\n")
        # a real reference definition is still left alone
        self.same("[a]: http://x.org/\\_y\n\nsee [a]\n", "[a]: http://x.org/\\_y\n\nsee [a]\n")

    def test_identifier_tokens_become_code(self):
        self.same("the \\_binary\\_ multipliers and **\\_\\_X\\_\\_ is** and **\\<address\\>**\n",
                  "the `_binary_` multipliers and **`__X__` is** and **`<address>`**\n")

    def test_neighbours_alike(self):
        src = ("- http+ssh://\\<user\\>@\\<host\\>\\[:port\\]\n"
               "- http+unix://\\</run/podman/podman.sock\\>\n")
        self.same(src, "- `http+ssh://<user>@<host>[:port]`\n- `http+unix://</run/podman/podman.sock>`\n")

    def test_no_half_placeholder_spans(self):
        # `<arg1 arg2>` split over two tokens: never `\`<arg1\`` alone
        out, _ = norm("\\<tag\\> \\<command\\> \\<arg1 arg2 …\\>\n")
        self.assertNotIn("`<arg1`", out)

    def test_needed_escapes_stay(self):
        for s in ("3\\) macros with arguments\n", "1\\. not a list\n", "\\# not a heading\n",
"Report bugs to \\<xen-devel@lists.xenproject.org\\>.\n"):
            self.same(s, s)

    def test_identifier_needing_escapes_is_code(self):
        # ruling 13 (2026-12-01): no visible escape; an identifier that needs
        # its escapes even alone is a code span, inside emphasis and link
        # text too
        self.same("a *\\*\\*kwargs* parameter\n", "a *`**kwargs`* parameter\n")
        self.same("see [Command.\\_\\_init\\_\\_](#x)\n", "see [`Command.__init__`](#x)\n")
        self.same("**[const char \\*]**\n", "**[`const char *`]**\n")
        # code-ish tokens with a wildcard or a product are code too
        self.same("it uses 3\\*2^k elements and 0.2\\*n fewer\n",
                  "it uses `3*2^k` elements and `0.2*n` fewer\n")
        self.same("reg=\\*_el2 and CONFIG\\_\\* and \\*.c and \\#include x\n",
                  "`reg=*_el2` and `CONFIG_*` and `*.c` and #include x\n")
        self.same("\\#define FOO 1\n", "#define FOO 1\n")    # (no space: not a heading)

    def test_stressed_words_are_emphasis(self):
        # words set off by literal asterisks (the plain-text way of stressing
        # them: Javadoc, wikis, mailing lists) are the emphasis the author
        # meant; a pointer, a wildcard or a product is not touched
        self.same("\\*really bad\\* prose\n", "*really bad* prose\n")
        self.same("it \\*immediately\\* dominates\n", "it *immediately* dominates\n")
        self.same("char \\*p and 3\\*2^k\n", "char `*p` and `3*2^k`\n")

    def test_acpi_names_are_code(self):
        # an ACPI path written raw in a kernel doc comment: markdown ate its
        # root backslash ("\\_SB.GPO1" showed as "_SB.GPO1"); a code span
        # shows it as written, and lint then has nothing to count
        self.same('(e.g. "\\_SB.GPO1")\n', '(e.g. "`\\_SB.GPO1`")\n')
        self.same("the \\_SB.PCI0 device and \\\\\\_GPE.\\_L02 method\n",
                  "the `\\_SB.PCI0` device and `\\_GPE._L02` method\n")
        import docs_lint
        out = norm('(e.g. "\\_SB.GPO1")\n')[0]
        self.assertEqual(0, docs_lint.lint_text(out, "x.md")[0].get("unneeded_escape", 0))

    def test_code_keeps_its_backslashes_and_lint_agrees(self):
        # an API page's example written as prose ("Aml *sb = aml_scope("\\_SB");",
        # QEMU hw/acpi/aml-build.h): the author's ACPI path, left exactly
        src = ("Example of usage:\nAml *sb = aml_scope(\"\\_SB\");\n\n"
               "```c\nx = \"\\_SB\";\n```\n\n    y = \"\\_SB\";\n\nUse `\"\\_SB\"` here.\n")
        import md_unescape
        # (the ACPI root name \\_SB in the prose example becomes code, which
        # shows its backslash; the fence, indented code and span are untouched)
        want = src.replace('aml_scope("\\_SB")', 'aml_scope("`\\_SB`")')
        self.assertEqual(want, md_unescape.unescape(src)[0])
        out = norm(src)[0]
        self.assertIn('Aml *sb = aml_scope("`\\_SB`");', out)
        self.assertIn('x = "\\_SB";', out)
        import docs_lint
        counts = docs_lint.lint_text(src, "x.md")[0]
        self.assertEqual(0, counts.get("unneeded_escape", 0))
        counts = docs_lint.lint_text("CAP\\_SETUID and [x.\\_\\_init\\_\\_](#a)\n", "x.md")[0]
        self.assertEqual(5, counts.get("unneeded_escape", 0))

    def test_fancy_list_marker_escape_goes(self):
        self.same("\\(1\\) You can and \\(II\\) too\n", "(1) You can and (II) too\n")

    def test_mathjax_dollars(self):
        self.same("an arrow \\$A \\rightarrow B\\$ and chapter \\$A\\$ and \\$x\\_i\\$\n",
                  "an arrow $A \\rightarrow B$ and chapter $A$ and $x_i$\n")

    def test_shell_variables_are_not_math(self):
        out, _ = norm("search \\$prefix\\$file and PATH=\\$HOME/bin:\\$PATH\n")
        j = mdnorm.pandoc_json(out)
        self.assertEqual(0, mdnorm.count_nodes(j, "Math"), out)


class Guarantee(unittest.TestCase):
    """A file ends verified or untouched."""

    def test_untouched_when_nothing_is_safe(self):
        # pandoc's own output that does not read back as itself: the escaped
        # brackets and the www autolink cannot be changed without changing it
        src = "[\\[Return to www.kegel.com\\]](http://www.kegel.com)\n"
        out, rep = norm(src)
        self.assertEqual(src, out)
        self.assertFalse(rep["changed"])

    def test_untouched_when_pandoc_fails(self):
        saved = mdnorm.PANDOC
        mdnorm.PANDOC = "false"
        try:
            out, rep = mdnorm.normalise("x \\_y\\_ z\n")
        finally:
            mdnorm.PANDOC = saved
        self.assertEqual("x \\_y\\_ z\n", out)
        self.assertFalse(rep["verified"])
        self.assertTrue(rep["failed"].startswith("pandoc"))

    def test_every_change_reads_back_the_same(self):
        # independent of mdnorm's bookkeeping: pandoc's plain text of input
        # and output, for the cases whose text must not change at all
        for case in ("literal_backslash", "tables", "consistency"):
            src = read(os.path.join(FIX, case + ".input"))
            # (one intended change: words set off by literal asterisks are
            # emphasis now, ruling 13 / owner 2026-12, so the reader sees the
            # stressed words without the asterisks)
            want = re.sub(r"(?<![\w*])\*([A-Za-z][A-Za-z' -]{0,60}[A-Za-z])\*(?![\w*])", r"\1", plain(src))
            self.assertEqual(want, plain(read(os.path.join(FIX, case + ".md"))), case)

    def test_second_run_is_free(self):
        # the cheap gate: nothing left to try costs no pandoc call
        out, _ = mdnorm.normalise("plain text, *emphasis*, `code`\n")
        _, rep = mdnorm.normalise(out)
        self.assertEqual(0, rep["pandoc_calls"])

    def test_calls_are_bounded(self):
        # per-page cost is pandoc calls; a typical page needs a handful
        _, rep = mdnorm.normalise(read(os.path.join(FIX, "tables.input")))
        self.assertLessEqual(rep["pandoc_calls"], 8)


class LinkAtEndOfQuote(unittest.TestCase):
    """A full stop after a link that ends a quoted paragraph is kept (seen
    once on sets_b/lief-docs__pe_python golden l.257; not reproducible)."""

    URL = "https://lief.re/doc/latest/api/error_handling/index.html#lief.lief_errors"

    def test_variants(self):
        links = ["[`lief.lief_errors`](%s)" % self.URL,
                 '[`lief.lief_errors`](%s "lief.lief_errors")' % self.URL,
                 "[lief\\_errors](%s)" % self.URL]
        for pre in ("> ", "> > ", "1.  x\n\n    > ", "- x\n\n  > "):
            for link in links:
                src = (pre + "If the input file is a valid \\_x, return the [`PE_TYPE`]"
                       "(#lief.PE.PE_TYPE). Otherwise, return a " + link + ".\n")
                with self.subTest(src=src):
                    out, rep = norm(src)
                    self.assertTrue(rep["verified"])
                    self.assertTrue(out.rstrip("\n").endswith(")."), out)
                    self.assertEqual(plain(src).replace(' "lief.lief_errors"', ""),
                                     plain(out).replace(' "lief.lief_errors"', ""))

    def test_lief_fixture(self):
        meta, html, golden, _anc = util.load("sets_b", "lief-docs__pe_python")
        md, _ = util.convert(html, meta.get("mode", "content"), meta.get("selector", ""),
                             meta.get("url", ""), meta.get("copts", ""), meta.get("clopts", ""))
        tail = "#lief.lief_errors)."
        self.assertIn(tail, md)
        line = next(x for x in md.split("\n") if "lief.lief_errors" in x and "Otherwise" in x)
        self.assertTrue(line.endswith(tail), line)


class Pipeline(unittest.TestCase):
    """sets_a G9 and sets_d G5 through the whole pipeline (webextract | pandoc
    | clean | mdnorm): the page shows one backslash, as written."""

    def conv(self, html):
        md, _ = util.convert('<div class="x">' + html + "</div>", selector="div.x")
        return md

    def test_tex_in_prose(self):
        md = self.conv(r"<p>a,\; b \{x\}</p>")
        self.assertEqual("a,\\\\; b \\\\{x\\\\}\n", md)
        self.assertEqual("a,\\; b \\{x\\}\n", plain(md))

    def test_percent_and_star(self):
        md = self.conv(r"<p>overhead = 48\%). Flags (\*) ok</p>")
        self.assertEqual("overhead = 48\\%). Flags (\\*) ok\n", plain(md))

    def test_egrep_line(self):
        md = self.conv(r'<p>egrep "\cite\{[^\}]*\}" and \(a\) \$x</p>')
        self.assertEqual('egrep "\\cite\\{[^\\}]*\\}" and \\(a\\) \\$x\n', plain(md))

    def test_windows_path(self):
        md = self.conv(r"<p>C:\_tmp and C:\tmp</p>")
        self.assertEqual("C:\\_tmp and C:\\tmp\n", plain(md))


class Goldens(unittest.TestCase):
    """normalise(golden) == golden for every fixtures/*/*.md."""

    def test_goldens_are_fixed_points(self):
        for path in sorted(glob.glob(os.path.join(HERE, "fixtures", "*", "*.md"))):
            name = os.path.relpath(path, os.path.join(HERE, "fixtures"))
            with self.subTest(golden=name):
                g = read(path)
                out, rep = mdnorm.normalise(g)
                # the pipeline ends every page with exactly one newline
                self.assertEqual(g, out.rstrip("\n") + "\n")


class Lint(unittest.TestCase):
    """docs_lint.py: one line per category, and the false positives."""

    def counts(self, text):
        return docs_lint.lint_text(text, "/nonexistent/x.md")[0]

    def hits(self, text, key, n=1):
        self.assertEqual(n, self.counts(text).get(key, 0), "%s in %r" % (key, text))

    def test_data_image(self):
        self.hits("![x](data:image/png;base64,AAAA)\n", "data_image")

    def test_whitespace_only_line(self):
        self.hits("a\n   \nb\n", "ws_line")

    def test_blank_run(self):
        self.hits("a\n\n\nb\n\n\n\nc\n", "blank_run", 2)
        self.hits("    code\n\n\n    more code\n", "blank_run", 0)

    def test_trailing_whitespace(self):
        self.hits("a  \nb\n", "trailing_ws", 0)          # a hard break
        self.hits("a   \nb\n", "trailing_ws")
        self.hits("a \nb\n", "trailing_ws")
        self.hits("a  \n\nb\n", "trailing_ws")            # nothing to break to
        self.hits("a\t\nb\n", "trailing_ws")

    def test_heading_two_spaces(self):
        self.hits("#  Heading\n", "heading_space")
        self.hits("# Heading\n", "heading_space", 0)

    def test_superscript_residue(self):
        self.hits("the 21^(st) century\n", "sup_residue")
        self.hits("math $2^(n)$ is TeX\n", "sup_residue", 0)

    def test_liquid(self):
        self.hits("{% include note.html %}\n", "liquid")

    def test_raw_details(self):
        self.hits("<details><summary>More</summary>\n", "raw_block_html", 3)
        self.hits("<figure>\n", "raw_block_html")
        self.hits("`<details>` in code\n", "raw_block_html", 0)

    def test_link_in_code_span(self):
        self.hits("`[docs](https://x.org/y)`\n", "code_link")
        self.hits("`a[i](x)` and `v[0](1)`\n", "code_link", 0)

    def test_mustache(self):
        self.hits("{{#each items}} x {{/each}}\n", "mustache", 2)
        self.hits("{{.Name}} and {{ .Name }}\n", "mustache", 0)

    def test_ligatures(self):
        self.hits("ﬁeld and ﬂow\n", "ligature", 2)

    def test_go_templates_are_not_pandoc_attributes(self):
        self.hits("--format '{{.ImageName}} {{.Names}}' and {{range .Items}}x{{end}}\n", "pandoc_attr", 0)
        self.hits("text {.class} and {#id}\n", "pandoc_attr", 2)

    def test_bare_version(self):
        self.hits("3.3\n\nThe *x* parameter was added.\n", "bare_version")
        self.hits("1.0.0\n\nContains the success value\n", "bare_version")
        self.hits("5.1\n\nFront-End\n", "bare_version", 0)                 # a section number
        self.hits("4.1\n\nWhat are capabilities?\n", "bare_version", 0)
        self.hits("36.94\n\nTABLE IX: Statistics.\n", "bare_version", 0)   # a decimal
        self.hits("0.4\n\nnumber of instructions.\n", "bare_version", 0)
        self.hits("2.4\n\nOperating-system structure. . . . . . 12\n", "bare_version", 0)

    def test_sig_not_heading(self):
        # javascript.info: a definition-list term holding the whole call
        self.hits("`str.slice(start [, end])`  \nReturns the part.\n", "sig_not_heading", 0)
        # a Sphinx signature left as a paragraph
        self.hits("`__init__`(*project*)  \nInitialise.\n", "sig_not_heading")

    def test_sites_one_row_per_version(self):
        with tempfile.TemporaryDirectory() as d:
            for name, ver in (("linux", "v7.2"), ("linux", "v6.1"), ("qemu", "master")):
                os.makedirs(os.path.join(d, name, ver, "site", "sub"))
                with open(os.path.join(d, name, ver, "site", "sub", "a.md"), "w") as fh:
                    fh.write("# A\n\ntext \n")
            saved = docs_lint.SITES
            docs_lint.SITES = d
            try:
                sets = docs_lint.discover_sites()
            finally:
                docs_lint.SITES = saved
            self.assertEqual(["site linux/v6.1", "site linux/v7.2", "site qemu/master"], list(sets))
            self.assertTrue(all(len(v) == 1 for v in sets.values()))

    def test_site_option(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "a.md"), "w") as fh:
                fh.write("# A\n\ntext \n\n\n\nmore\n")
            p = subprocess.run([sys.executable, os.path.join(util.TOOLS, "docs_lint.py"), "--site", d,
                                "--json", os.path.join(d, "r.json")], stdout=subprocess.PIPE)
            import json
            with open(os.path.join(d, "r.json")) as fh:
                r = json.load(fh)
            self.assertEqual(1, len(r["sets"]))
            self.assertEqual(1, r["total"]["counts"]["trailing_ws"])
            self.assertEqual(1, r["total"]["counts"]["blank_run"])
            self.assertEqual(0, p.returncode)


if __name__ == "__main__":
    unittest.main()
