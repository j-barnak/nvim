#!/usr/bin/env python3
"""The Sphinx RST fallback converter (rst_convert.sh: rst_prepass.py ->
pandoc + rst_sphinx_filter.lua -> webextract clean -> mdnorm).

    python3 -m unittest Resources/tools/tests/test_rst_fallback.py -v

Three parts:
  Goldens  real pages from the git-clone trees, each a self-contained copy
           (fixtures/rst_fallback/<case>/tree: the page, conf.py and every
           file the conversion reads; labels.json: the cross-document labels
           the page uses, from the real tree). expected.md/.anc are the
           golden, hand-checked against the BUILT site's page (site.md/.anc)
           where the project publishes one: the headings and ids of the site
           page must all be there, except those listed (with the reason) in
           case.json "site_only".
  Rules    one Sphinx construct per test, from small real-shaped snippets.
  Sweep    every .rst under ~/.local/share/nvim/docs (DOCS_DATA overrides):
           no directive / role / version / substitution / [TABLE] leftovers,
           no failure, deterministic, every code block byte-exact. Set
           RST_FALLBACK_SWEEP=0 to skip it, =N to take every Nth file.

Making a case (the golden lands as expected.md.new for hand review):
    python3 test_rst_fallback.py --make NAME TREE_RELATIVE_PAGE [SITE_MD]
    e.g. --make py_shlex python/master/Doc/library/shlex.rst \\
                python/3.15/site/library/shlex.md
"""
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures", "rst_fallback")
CONVERT = os.path.join(TOOLS, "rst_convert.sh")
DOCS = os.path.expanduser(os.environ.get("DOCS_DATA", "~/.local/share/nvim/docs"))
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)
import rst_codecheck  # noqa: E402
import rst_leftovers  # noqa: E402
import rst_prepass  # noqa: E402


def convert(path, env=None):
    """-> (markdown, anc text, stderr, exit code)"""
    fd, anc = tempfile.mkstemp(suffix=".anc")
    os.close(fd)
    try:
        e = dict(os.environ)
        e.update(env or {})
        p = subprocess.run([CONVERT, path, anc], capture_output=True, text=True, env=e,
                           timeout=600)
        with open(anc, encoding="utf-8") as fh:
            a = fh.read()
    finally:
        os.remove(anc)
    return p.stdout, a, p.stderr, p.returncode


def python_default(path):
    conf = rst_prepass.read_conf(rst_prepass.find_root(path), rst_prepass.find_repo(path))
    h = conf["highlight"]
    return h in ("python3", "python", "py3", "default") or (h is None and conf["project"] == "Python")


def headings(md):
    """Heading texts without section numbers or link markup."""
    out = []
    fence = None
    for line in md.split("\n"):
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if m:
            fence = None if fence and m.group(1)[0] == fence[0] else (fence or m.group(1))
            continue
        if fence:
            continue
        m = re.match(r"^(#{1,6}) (.*)$", line)
        if m:
            t = m.group(2)
            t = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\([^)]*\)", r"\1", t)
            t = re.sub(r"^(\d+\.)+\d*\.? ", "", t)
            out.append(t.strip())
    return out


def anc_ids(text):
    return [l.split("\t")[0] for l in text.split("\n") if "\t" in l]


# ── goldens ──────────────────────────────────────────────────────────────

def cases():
    if not os.path.isdir(FIX):
        return []
    return sorted(d for d in os.listdir(FIX) if os.path.isfile(os.path.join(FIX, d, "case.json")))


def case_env(name):
    with open(os.path.join(FIX, name, "case.json"), encoding="utf-8") as fh:
        c = json.load(fh)
    env = {"RST_LABEL_INDEX": os.path.join(FIX, name, "labels.json")}
    if c.get("version"):
        env["RST_PROJECT_VERSION"] = c["version"]
    return c, env


_RESULTS = {}


def run_case(name):
    if name not in _RESULTS:
        c, env = case_env(name)
        page = os.path.join(FIX, name, "tree", c["page"])
        _RESULTS[name] = (c, page) + convert(page, env)
    return _RESULTS[name]


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class Goldens(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            list(ex.map(run_case, cases()))

    def test_golden(self):
        for name in cases():
            with self.subTest(case=name):
                c, page, md, anc, err, rc = run_case(name)
                self.assertEqual(rc, 0, err)
                self.assertEqual(md, read(os.path.join(FIX, name, "expected.md")))

    def test_anchors(self):
        for name in cases():
            with self.subTest(case=name):
                c, page, md, anc, err, rc = run_case(name)
                self.assertEqual(anc, read(os.path.join(FIX, name, "expected.anc")))

    def test_anchor_lines_name_their_target(self):
        """Every id lands on a line with text (never a blank line)."""
        for name in cases():
            with self.subTest(case=name):
                c, page, md, anc, err, rc = run_case(name)
                lines = md.split("\n")
                for l in anc.split("\n"):
                    if "\t" in l:
                        i, n = l.split("\t")
                        self.assertTrue(lines[int(n) - 1].strip(), "%s -> blank line %s" % (i, n))

    def test_no_leftovers(self):
        for name in cases():
            with self.subTest(case=name):
                c, page, md, anc, err, rc = run_case(name)
                allowed = c.get("allowed_leftovers", [])
                hits = [h for h in rst_leftovers.hits(md) if h[1] not in allowed]
                self.assertEqual(hits, [])

    def test_code_byte_exact(self):
        for name in cases():
            with self.subTest(case=name):
                c, page, md, anc, err, rc = run_case(name)
                miss = rst_codecheck.missing_blocks(page, md, python_default(page))
                self.assertEqual(miss, [])

    def test_reads_like_the_built_site(self):
        """Every heading (signatures included, character for character) and
        every id of the built site's page is in the fallback, apart from the
        listed generated reference / cross-tree differences."""
        for name in cases():
            c, page, md, anc, err, rc = run_case(name)
            sm = os.path.join(FIX, name, "site.md")
            if not os.path.exists(sm):
                continue
            with self.subTest(case=name):
                only = c.get("site_only", {})
                want = [h for h in headings(read(sm)) if h not in only.get("headings", [])]
                have = set(headings(md))
                self.assertEqual([h for h in want if h not in have], [])
                sa = os.path.join(FIX, name, "site.anc")
                if os.path.exists(sa):
                    # idN are docutils' serial numbers (footnote references,
                    # captioned tables): no name to keep
                    ids = [i for i in anc_ids(read(sa)) if i not in only.get("ids", [])
                           and not re.match(r"^id\d+$", i)]
                    got = set(anc_ids(anc))
                    self.assertEqual([i for i in ids if i not in got], [])

    def test_deterministic(self):
        for name in cases()[:6]:
            with self.subTest(case=name):
                c, page, md, anc, err, rc = run_case(name)
                _c, env = case_env(name)
                md2, anc2, _e, _r = convert(page, env)
                self.assertEqual((md, anc), (md2, anc2))


# ── rules: one construct each ────────────────────────────────────────────

CONF = """project = 'Demo'
version = release = '9.9'
"""


def snippet(rst, conf=CONF, files=None, name="index.rst"):
    d = tempfile.mkdtemp(prefix="rstfb-")
    try:
        with open(os.path.join(d, "conf.py"), "w") as fh:
            fh.write(conf)
        for k, v in (files or {}).items():
            os.makedirs(os.path.dirname(os.path.join(d, k)), exist_ok=True)
            with open(os.path.join(d, k), "w") as fh:
                fh.write(v)
        p = os.path.join(d, name)
        with open(p, "w") as fh:
            fh.write(rst)
        md, anc, err, rc = convert(p, {"RST_LABEL_CACHE": os.path.join(d, ".labels")})
        if rc != 0:
            raise AssertionError(err)
        return md, dict(l.split("\t") for l in anc.split("\n") if "\t" in l)
    finally:
        shutil.rmtree(d)


PYCONF = "project = 'Python'\nhighlight_language = 'python3'\n"


class Rules(unittest.TestCase):
    maxDiff = None

    def test_python_function_heading_with_module_and_id(self):
        md, anc = snippet("Title\n=====\n\n.. module:: shlex\n\n.. function:: split(s, comments=False)\n\n"
                          "   Body.\n", PYCONF)
        self.assertIn("## `shlex.split(s, comments=False)`\n\nBody.", md)
        self.assertEqual(md.split("\n")[int(anc["shlex.split"]) - 1], "## `shlex.split(s, comments=False)`")
        self.assertEqual(anc["module-shlex"], "1")

    def test_class_members_nest_one_level_deeper(self):
        md, anc = snippet("T\n=\n\n.. module:: m\n\n.. class:: C(x)\n\n   Doc.\n\n   .. method:: go(y)\n\n"
                          "      Go.\n\n   .. attribute:: size\n\n      Size.\n", PYCONF)
        self.assertIn("## `class m.C(x)`", md)
        self.assertIn("### `go(y)`", md)
        self.assertIn("### `size`", md)
        self.assertIn("m.C.go", anc)
        self.assertIn("m.C.size", anc)

    def test_method_written_with_its_class(self):
        md, anc = snippet("T\n=\n\n.. module:: shlex\n\n.. method:: shlex.get_token()\n\n   Tok.\n", PYCONF)
        self.assertIn("## `shlex.get_token()`", md)
        self.assertIn("shlex.shlex.get_token", anc)

    def test_docutils_class_directive_is_not_a_python_class(self):
        md, _ = snippet("T\n=\n\n.. class:: borderless\n\nA paragraph.\n")
        self.assertNotIn("borderless", md)
        self.assertIn("A paragraph.", md)

    def test_c_function_macro_type_struct(self):
        md, anc = snippet("T\n=\n\n.. c:function:: int bpf(int command, union bpf_attr *attr)\n\n   Call.\n\n"
                          ".. c:macro:: FE_SET_PROPERTY\n\n.. c:type:: fe_type\n\n.. c:struct:: dvb_frontend\n\n"
                          "   .. c:member:: int id\n")
        self.assertIn("## `int bpf(int command, union bpf_attr *attr)`", md)
        self.assertIn("## `FE_SET_PROPERTY`", md)
        self.assertIn("## `type fe_type`", md)
        self.assertIn("## `struct dvb_frontend`", md)
        self.assertIn("### `int id`", md)
        for i in ("c.bpf", "c.FE_SET_PROPERTY", "c.fe_type", "c.dvb_frontend", "c.dvb_frontend.id"):
            self.assertIn(i, anc)

    def test_options_with_program_and_envvar(self):
        md, anc = snippet("T\n=\n\n.. program:: qemu-img\n\n.. option:: -f FMT, --format=FMT\n\n   Format.\n\n"
                          ".. envvar:: QEMU_AUDIO_DRV\n\n   Driver.\n\nSee :option:`-f` and :envvar:`QEMU_AUDIO_DRV`.\n")
        self.assertIn("## `-f FMT, --format=FMT`", md)
        self.assertIn("cmdoption-qemu-img-f", anc)
        self.assertIn("cmdoption-qemu-img-format", anc)
        self.assertIn("envvar-QEMU_AUDIO_DRV", anc)
        self.assertIn("See [`-f`](#cmdoption-qemu-img-f) and [`QEMU_AUDIO_DRV`](#envvar-QEMU_AUDIO_DRV).", md)

    def test_signature_spans_lines_and_heading_level_follows_section(self):
        md, _ = snippet("T\n=\n\nS\n-\n\nSub\n~~~\n\n.. function:: a(x)\n              b(y)\n\n   Both.\n")
        self.assertIn("#### `a(x)`\n\n#### `b(y)`\n\nBoth.", md)

    def test_heading_level_never_past_six(self):
        md, _ = snippet("A\n=\n\nB\n-\n\nC\n~\n\nD\n^\n\nE\n'\n\nF\n\"\n\n.. c:struct:: s\n\n   .. c:member:: int a\n")
        self.assertIn("###### `struct s`", md)
        self.assertIn("###### `int a`", md)

    def test_roles(self):
        md, _ = snippet("T\n=\n\n.. function:: split(s)\n\n   x\n\n"
                        "A :func:`split`, :func:`~os.path.join`, :meth:`!foo.bar`, :class:`Title <x.Y>`, "
                        ":pep:`8`, :rfc:`2822`, :kbd:`Ctrl-D`, :file:`/proc/{pid}/ns`, :samp:`print({x})`, "
                        ":guilabel:`&Cancel`, :menuselection:`File --> Open`, :dfn:`term`, :math:`a^2`, "
                        ":abbr:`LIFO (last-in, first-out)`, :c:func:`kmalloc`, :mod:`os`, :program:`gcc`.\n",
                        PYCONF)
        line = [l for l in md.split("\n") if l.startswith("A ")][0]
        self.assertEqual(
            line,
            "A [`split()`](#split), `join()`, `foo.bar()`, `Title`, "
            "[**PEP 8**](https://peps.python.org/pep-0008/), "
            "[**RFC 2822**](https://datatracker.ietf.org/doc/html/rfc2822.html), `Ctrl`-`D`, "
            "`/proc/pid/ns`, `print(x)`, Cancel, File \u2023 Open, *term*, $a^2$, "
            "LIFO (last-in, first-out), `kmalloc()`, `os`, **gcc**.")

    def test_ref_term_doc_in_page(self):
        md, _ = snippet("T\n=\n\n.. _sec-a:\n\nSection A\n---------\n\nSee :ref:`sec-a`, :ref:`that <sec-a>` and "
                        ":term:`spam`.\n\n.. glossary::\n\n   spam\n      Food.\n")
        self.assertIn("See [Section A](#sec-a), [that](#sec-a) and [spam](#term-spam).", md)
        self.assertIn("- **spam**\n\n  Food.", md)

    def test_ref_and_doc_to_another_document(self):
        md, _ = snippet("T\n=\n\nSee :ref:`other-label` and :doc:`other` and :doc:`Mine <other>`.\n",
                        files={"other.rst": ".. _other-label:\n\nOther Title\n===========\n\nText.\n"})
        self.assertIn("See [Other Title](other.rst#other-label) and [Other Title](other.rst) and "
                      "[Mine](other.rst).", md)

    def test_version_boxes(self):
        md, _ = snippet("T\n=\n\n.. versionadded:: 3.3\n\n.. versionchanged:: 3.12\n   Passing ``None``.\n\n"
                        ".. deprecated:: 3.4 Use x.\n\n.. deprecated-removed:: 3.4 3.6\n   Gone.\n\n"
                        ".. versionremoved:: 3.13\n   Removed.\n", "project='Demo'\nversion='3.15'\n")
        self.assertIn("> **Added in version 3.3.**", md)
        self.assertIn("> **Changed in version 3.12:** Passing `None`.", md)
        self.assertIn("> **Deprecated since version 3.4:** Use x.", md)
        self.assertIn("> **Deprecated since version 3.4, removed in version 3.6:** Gone.", md)
        self.assertIn("> **Removed in version 3.13:** Removed.", md)

    def test_callouts(self):
        md, _ = snippet("T\n=\n\n.. note:: Short.\n\n.. warning::\n\n   Careful.\n\n   Two.\n\n"
                        ".. seealso:: Module :mod:`os`\n\n.. admonition:: My Title\n\n   Body.\n\n"
                        ".. Tip::\n   Case.\n\n.. danger:: Hot.\n")
        self.assertIn("> [!NOTE]\n> Short.", md)
        self.assertIn("> [!WARNING]\n> Careful.\n>\n> Two.", md)
        self.assertIn("> [!NOTE] See also\n> Module `os`", md)
        self.assertIn("> [!NOTE] My Title\n> Body.", md)
        self.assertIn("> [!TIP]\n> Case.", md)
        self.assertIn("> [!CAUTION]\n> Hot.", md)

    def test_callout_content_right_under_header(self):
        md, _ = snippet("T\n=\n\n.. seealso::\n   :func:`os.walk`\n      Walk it.\n")
        self.assertIn("> [!NOTE] See also\n> - **`os.walk()`**\n>\n>   Walk it.", md)

    def test_only_keeps_the_html_branch(self):
        md, _ = snippet("T\n=\n\n.. only:: html\n\n   Web.\n\n.. only:: latex\n\n   Paper.\n\n"
                        ".. only:: not (epub or latex or html)\n\n   Never.\n")
        self.assertIn("Web.", md)
        self.assertNotIn("Paper", md)
        self.assertNotIn("Never", md)

    def test_file_wide_fields_dropped_but_body_fields_kept(self):
        md, _ = snippet(":orphan:\n:tocdepth: 2\n\nT\n=\n\n:Author: Someone\n:Date: 2010\n\nText.\n")
        self.assertTrue(md.startswith("# T\n"))
        self.assertIn("**Author:** Someone\n\n**Date:** 2010", md)

    def test_docfields_in_an_object(self):
        md, _ = snippet("T\n=\n\n.. function:: f(code, n)\n\n   Do.\n\n   :param code: The code.\n"
                        "   :type code: str\n   :param n: Count.\n   :returns: 0 on success.\n"
                        "   :raises ValueError: if bad.\n", PYCONF)
        self.assertIn("**Parameters:**\n\n- **code** (str) \u2013 The code.\n- **n** \u2013 Count.", md)
        self.assertIn("**Returns:** 0 on success.", md)
        self.assertIn("**Raises:**\n\n- **ValueError** \u2013 if bad.", md)

    def test_include_with_options_and_substitutions(self):
        md, _ = snippet("T\n=\n\n.. include:: part.txt\n   :start-after: BEGIN\n   :end-before: END\n\n"
                        "|ns3| and |version| and |copy| and a|b|c.\n\n.. include:: <isonum.txt>\n",
                        files={"part.txt": "skip\nBEGIN\nKept *text*.\n\n.. |ns3| replace:: *ns-3*\nEND\nno\n"})
        self.assertIn("Kept *text*.", md)
        self.assertNotIn("skip", md)
        self.assertNotIn("no\n", md)
        self.assertIn("*ns-3* and 9.9 and \u00a9 and a|b|c.", md)

    def test_undefined_substitution_stays_literal(self):
        md, _ = snippet("T\n=\n\nValues (PIK_Hash|PIK__Pragma|PIK___pragma) and |nothing|.\n")
        self.assertIn("(PIK_Hash|PIK__Pragma|PIK___pragma) and |nothing|.", md)

    def test_literalinclude(self):
        src = "import os\n\n\ndef keep(x):\n\treturn x\n\n\ndef other():\n    pass\n"
        md, _ = snippet("T\n=\n\n.. literalinclude:: ex.py\n   :pyobject: keep\n\n"
                        ".. literalinclude:: ex.py\n   :lines: 1,4-5\n   :caption: Ex\n",
                        files={"ex.py": src})
        self.assertIn("``` python\ndef keep(x):\n\treturn x\n```", md)
        self.assertIn("Ex\n\n``` python\nimport os\ndef keep(x):\n\treturn x\n```", md)

    def test_code_block_options(self):
        md, anc = snippet("T\n=\n\n.. code-block:: c\n   :caption: x.c\n   :name: listing-x\n   :linenos:\n\n"
                          "   int x;\n       int y;\n\n.. code-block:: python\n   :dedent: 4\n\n       a = 1\n\n"
                          "::\n\n    literal\n\n.. highlight:: c\n\n::\n\n    int z;\n")
        self.assertIn("x.c\n\n``` c\nint x;\n    int y;\n```", md)
        self.assertIn("listing-x", anc)
        self.assertIn("``` python\na = 1\n```", md)
        self.assertIn("```\nliteral\n```", md)
        self.assertIn("``` c\nint z;\n```", md)

    def test_math(self):
        md, _ = snippet("T\n=\n\nInline :math:`a^2` here.\n\n.. math::\n\n   \\sum_i x_i\n")
        self.assertIn("Inline $a^2$ here.", md)
        self.assertIn("$$\n\\sum_i x_i\n$$", md)

    def test_project_default_highlight(self):
        md, _ = snippet("T\n=\n\nCode::\n\n    x = 1\n", PYCONF)
        self.assertIn("Code:\n\n``` python\nx = 1\n```", md)

    def test_doctest_blocks(self):
        md, _ = snippet("T\n=\n\n.. function:: f()\n\n   Ex:\n\n      >>> f()  # doctest: +SKIP\n      1\n"
                        "      <BLANKLINE>\n", PYCONF)
        # (a fence cannot end in a blank line: the writer drops it)
        self.assertIn("Ex:\n\n``` python\n>>> f()\n1\n```", md)

    def test_footnotes_and_citations(self):
        md, anc = snippet("T\n=\n\nA claim [#f1]_ and another [#]_ and [CIT02]_.\n\n.. [#f1] First note.\n"
                          ".. [#] Second note.\n.. [CIT02] A citation.\n")
        self.assertIn("A claim [[1]](#f1) and another [[2]](#footnote-2) and [[CIT02]](#cit02).", md)
        self.assertRegex(md, r"\[\[1\]\(#id\d+\)\] First note\.")
        self.assertRegex(md, r"\[\[2\]\(#id\d+\)\] Second note\.")
        self.assertRegex(md, r"\[\[CIT02\]\(#id\d+\)\] A citation\.")
        for i in ("f1", "footnote-2", "cit02"):
            self.assertIn(i, anc)

    def test_flat_table_spans_and_cells_with_blocks(self):
        md, _ = snippet("T\n=\n\n.. flat-table:: Cap\n    :header-rows: 1\n\n    -  .. row 1\n\n"
                        "       -  :cspan:`1` Both\n\n       -  C\n\n    -  .. row 2\n\n       -  a\n\n"
                        "       -  b\n\n          * x\n          * y\n\n       -  c\n")
        self.assertIn("**Cap**", md)
        self.assertRegex(md, r"\| Both \| Both +\| C +\|")
        self.assertRegex(md, "\\| a +\\| b<br>\u2022 x \u2022 y \\| +\\|")

    def test_one_cell_table_unwrapped(self):
        md, _ = snippet("T\n=\n\n+-----+\n| u64 |\n+-----+\n")
        self.assertIn("\nu64\n", md + "\n")
        self.assertNotIn("|", md)

    def test_toctree_lists_the_documents(self):
        md, _ = snippet("T\n=\n\n.. toctree::\n   :maxdepth: 1\n   :caption: Parts\n\n   one\n   Custom <two>\n\n"
                        ".. toctree::\n   :hidden:\n\n   one\n",
                        files={"one.rst": "One Title\n=========\n", "two.rst": "Two\n===\n"})
        self.assertIn("**Parts**\n\n- [One Title](one.rst)\n- [Custom](two.rst)", md)
        self.assertEqual(md.count("one.rst"), 1)

    def test_generated_reference_note(self):
        md, _ = snippet("T\n=\n\n.. kernel-doc:: include/linux/slab.h\n   :functions: kmalloc\n\n"
                        ".. hxtool-doc:: qemu-options.hx\n\n.. qapi-doc:: qapi/qapi-schema.json\n")
        self.assertIn("*Generated reference (kernel-doc):* `include/linux/slab.h` (functions: kmalloc); it is in "
                      "the built site of the versions that have one.", md)
        self.assertIn("*Generated reference (hxtool-doc):* `qemu-options.hx`", md)
        self.assertIn("*Generated reference (qapi-doc):* `qapi/qapi-schema.json`", md)

    def test_removed_directives(self):
        md, anc = snippet("T\n=\n\n.. index:: single: x\n\nText.\n\n.. tabularcolumns:: |l|l|\n\n.. meta::\n"
                          "   :keywords: a\n\n.. contents::\n\n.. sectionauthor:: me\n\nEnd.\n")
        self.assertEqual(md, "# T\n\nText.\n\nEnd.\n")
        self.assertEqual(anc["index-0"], "3")

    def test_index_under_a_term_keeps_the_definition_list(self):
        md, _ = snippet("T\n=\n\nBooleans (:class:`bool`)\n   .. index:: single: False\n\n   Truth values.\n")
        self.assertIn("- **Booleans (`bool`)**\n\n  Truth values.", md)

    def test_label_before_directive_without_blank(self):
        md, anc = snippet("T\n=\n\n.. _warn-label:\n.. option:: -W arg\n\n   Warning control.\n")
        self.assertIn("## `-W arg`\n\nWarning control.", md)
        self.assertIn("warn-label", anc)

    def test_kernel_quotes_only_smartquotes(self):
        md, _ = snippet("T\n=\n\nIt's \"x\" -- y --- z...\n",
                        "project = 'The Linux Kernel'\nsmartquotes_action = 'q'\n")
        self.assertIn("It\u2019s \u201cx\u201d -- y --- z...", md)

    def test_sections_and_labels_get_docutils_ids(self):
        md, anc = snippet(".. _top-label:\n\nMy Title\n========\n\nRead and Write\n--------------\n\n"
                          "See `Read and Write`_.\n")
        self.assertEqual(anc["my-title"], "1")
        self.assertEqual(anc["top-label"], "1")
        self.assertEqual(anc["read-and-write"], "3")
        self.assertIn("See [Read and Write](#read-and-write).", md)


# ── the whole tree ───────────────────────────────────────────────────────

def _sweep_one(path):
    try:
        md, anc, err, rc = convert(path)
    except Exception as e:  # noqa: BLE001 (one page must not stop the sweep)
        return {"path": path, "rc": 1, "err": str(e)[:300]}
    res = {"path": path, "rc": rc, "err": err.strip()[:300]}
    if rc == 0:
        res["hits"] = rst_leftovers.hits(md)
        try:
            miss = rst_codecheck.missing_blocks(path, md, python_default(path))
        except OSError:
            miss = None
        res["miss"] = [m[:120] for m in miss] if miss else []
        res["md"] = md
    return res


# Leftover-looking lines that are what the source itself says (checked by
# hand): path suffix -> reason.
SOURCE_QUIRKS = {
    "Documentation/doc-guide/sphinx.rst": "quotes role syntax in ``...``` literals pandoc cannot pair",
    "translations/it_IT/doc-guide/sphinx.rst": "same text as doc-guide/sphinx.rst",
    "translations/zh_CN/doc-guide/sphinx.rst": "same text as doc-guide/sphinx.rst",
    "docs/devel/qapi-domain.rst": "quotes role syntax in ```...``` literals",
    "llvm/docs/MLGO.rst": "stray backtick in the source (`` ` :doc:`...` ``)",
    "clang-tools-extra/docs/clang-change-namespace.rst": "stray backtick before :program: in the source",
    "sound/cards/audiophile-usb.rst": "the document's own version line, v1.5",
    # code checks: pandoc's plain reading is the one that is wrong
    "traffic-control/doc/tbf.rst": "'::' then an unindented directive: docutils runs the directive",
    "doc/manual/source/callbacks.rst": "'.. code-block::text' (no space) is a comment to docutils",
}


def quirk(path):
    return any(path.endswith(k) for k in SOURCE_QUIRKS)


class Sweep(unittest.TestCase):
    """Every .rst on disk."""

    @classmethod
    def setUpClass(cls):
        mode = os.environ.get("RST_FALLBACK_SWEEP", "1")
        if mode == "0" or not os.path.isdir(DOCS):
            raise unittest.SkipTest("sweep disabled or no docs on disk")
        step = max(1, int(mode))
        files = []
        for d, dirs, names in os.walk(DOCS):
            dirs[:] = sorted(x for x in dirs if x not in ("site", ".git", ".webcache", ".convcache"))
            for n in sorted(names):
                if n.endswith(".rst"):
                    files.append(os.path.join(d, n))
        cls.files = files[::step]
        jobs = int(os.environ.get("RST_FALLBACK_JOBS", str(max(1, (os.cpu_count() or 2) - 2))))
        with concurrent.futures.ProcessPoolExecutor(jobs) as ex:
            cls.results = list(ex.map(_sweep_one, cls.files, chunksize=4))

    def test_every_page_converts(self):
        # (a tree being downloaded meanwhile: a file that is gone is no failure)
        bad = ["%s: %s" % (r["path"], r["err"]) for r in self.results
               if r["rc"] != 0 and os.path.exists(r["path"])]
        self.assertEqual(bad, [])

    def test_no_directive_role_version_subst_or_table_leftovers(self):
        bad = []
        for r in self.results:
            for k, line in r.get("hits", []):
                if k in ("directive", "role", "bare_version", "subst", "table_placeholder", "file_field") \
                        and not quirk(r["path"]):
                    bad.append("%s: %s: %s" % (r["path"], k, line[:160]))
        self.assertEqual(bad, [], "\n".join(bad[:40]))

    def test_role_prefixes_gone(self):
        """`~mod.name` / `!name` in a code span is a role leftover when the
        source writes it as a role; a literal of the source's own (a C++
        destructor `~X`, a grammar's `!RULE`) is fine."""
        bad = []
        for r in self.results:
            hits = [line for k, line in r.get("hits", []) if k == "role_prefix"]
            if not hits:
                continue
            with open(r["path"], encoding="utf-8", errors="replace") as fh:
                src = fh.read()
            for line in hits:
                for inner in rst_leftovers.ROLE_PREFIX.findall(line):
                    inner = inner.strip("`")
                    if re.search(r":`" + re.escape(inner) + r"(?:`|\s*<)", src):
                        bad.append("%s: %s" % (r["path"], inner))
        self.assertEqual(bad, [], "\n".join(bad[:30]))

    def test_code_blocks_byte_exact(self):
        bad = ["%s: %r" % (r["path"], m) for r in self.results for m in (r.get("miss") or [])
               if not quirk(r["path"])]
        self.assertEqual(bad, [], "\n".join(bad[:30]))

    def test_deterministic(self):
        sample = self.results[::50]
        for r in sample:
            if r["rc"] != 0:
                continue
            md, _a, _e, _rc = convert(r["path"])
            self.assertEqual(md, r["md"], r["path"])


# ── making a fixture ─────────────────────────────────────────────────────

def copy_title_only(f, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(f, encoding="utf-8", errors="replace") as fh:
        head = fh.read().split("\n")[:60]
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write("\n".join(head) + "\n")


def make_case(name, page_rel, site_rel=None):
    src = os.path.join(DOCS, page_rel)
    repo = rst_prepass.find_repo(src) or os.path.dirname(src)
    root = rst_prepass.find_root(src)
    rst_prepass.TOUCHED.clear()
    p = rst_prepass.Pass(src)
    with open(src, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    p.run(text)
    deps = set(rst_prepass.TOUCHED) | {os.path.abspath(src), os.path.join(root, "conf.py")}
    out = os.path.join(FIX, name)
    tree = os.path.join(out, "tree")
    if os.path.exists(tree):
        shutil.rmtree(tree)
    for f in sorted(deps):
        if not os.path.isfile(f) or not f.startswith(repo + os.sep):
            continue
        dst = os.path.join(tree, os.path.relpath(f, repo))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(f, dst)
    labels, terms = rst_prepass.label_index(root)
    low = text.lower()
    keep_l = {k: v for k, v in labels.items() if k in low}
    keep_t = {k: v for k, v in terms.items() if k in low}
    with open(os.path.join(out, "labels.json"), "w", encoding="utf-8") as fh:
        json.dump({"labels": keep_l, "terms": keep_t}, fh, indent=1, sort_keys=True, ensure_ascii=False)
    case = {"page": os.path.relpath(src, repo), "origin": page_rel,
            "version": rst_prepass.guess_version(root, repo) or ""}
    if site_rel:
        case["site"] = site_rel
        shutil.copyfile(os.path.join(DOCS, site_rel), os.path.join(out, "site.md"))
        sa = os.path.join(DOCS, site_rel[:-3] + ".anc")
        if os.path.exists(sa):
            shutil.copyfile(sa, os.path.join(out, "site.anc"))
    cj = os.path.join(out, "case.json")
    if os.path.exists(cj):
        with open(cj, encoding="utf-8") as fh:
            old = json.load(fh)
        for k in ("site_only", "allowed_leftovers", "checked"):
            if k in old:
                case[k] = old[k]
    with open(cj, "w", encoding="utf-8") as fh:
        json.dump(case, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    # files the output links to (the filter reads document titles itself:
    # kernel automarkup), copied until nothing new turns up; only their
    # head is needed (the title), the list goes to case.json "title_only"
    title_only = []
    for _round in range(4):
        _RESULTS.pop(name, None)
        c, page, md, anc, err, rc = run_case(name)
        added = 0
        pdir = os.path.dirname(os.path.join(repo, case["page"]))
        for m in re.finditer(r"\]\(([^)#\s]+\.(?:rst|txt))(?:#[^)]*)?\)", md):
            f = os.path.normpath(os.path.join(pdir, m.group(1)))
            dst = os.path.join(tree, os.path.relpath(f, repo))
            if f.startswith(repo + os.sep) and os.path.isfile(f) and not os.path.exists(dst):
                copy_title_only(f, dst)
                title_only.append(os.path.relpath(f, repo))
                added += 1
        # Documentation/... paths written in the text (automarkup)
        with open(src, encoding="utf-8", errors="replace") as fh:
            body = fh.read()
        for m in re.finditer(r"(?:\bDocumentation/)?(?:\.\./)*[\w\-/]+\.(?:rst|txt)", body):
            t = m.group(0)
            f = os.path.normpath(os.path.join(os.path.dirname(root), t) if t.startswith("Documentation/")
                                 else os.path.join(os.path.dirname(src), t))
            dst = os.path.join(tree, os.path.relpath(f, repo))
            if f.startswith(repo + os.sep) and os.path.isfile(f) and not os.path.exists(dst):
                copy_title_only(f, dst)
                title_only.append(os.path.relpath(f, repo))
                added += 1
        if not added:
            break
    if title_only:
        case["title_only"] = sorted(set(title_only))
        with open(cj, "w", encoding="utf-8") as fh:
            json.dump(case, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    with open(os.path.join(out, "expected.md.new"), "w", encoding="utf-8") as fh:
        fh.write(md)
    with open(os.path.join(out, "expected.anc.new"), "w", encoding="utf-8") as fh:
        fh.write(anc)
    print("%s: %d files, %d lines (rc %d) %s" % (name, len(os.listdir(tree)), md.count("\n"), rc, err[:200]))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--make":
        make_case(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
        sys.exit(0)
    unittest.main()
