"""The :Docs search pickers, driven for real.

Two halves:

  Unit (no terminal): Resources/tools/docs_grep_fmt.py, the program the live
  :DocsGrep picker runs on every keystroke: its literal pattern is the same as
  docs.lua's literal_pattern, its case flag follows what was typed, and its
  ranking puts the documenting place first (API index name, heading,
  definition, title-matching page, body text) and collapses a page's body hits.

  Live (tmux): a fresh nvim in a tmux pane; :DocsGrep (scoped to sets of
  every kind, global, <leader>fg inside a page), :DocsFile, :DocsSymbol and
  the :Docs menu, with real keystrokes. Each test reads the screen: rows
  appear within a time bound, the expected entry is in the first rows, the
  live picker does not filter (matched == total), the preview shows the
  place, Enter opens the right page at the right line, no completion popup
  is visible over the picker, nothing is left running after the picker
  closes. Skipped without tmux.

Run:  python3 -m unittest Resources/tools/tests/test_search_picker.py -v
Timings are printed (DOCS_TIMINGS=1 prints every measurement).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
CONFIG = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
import docs_grep_fmt as fmt  # noqa: E402

DATA = os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources", "docs")
TIMINGS = []



def _rank_list_rows(rows, query):
    """docs_grep_fmt.rank_rows_auto: the list pickers' ranking (None for
    menus and other lists, which fzf ranks)."""
    import importlib
    import sys as _sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in _sys.path:
        _sys.path.insert(0, tools)
    return importlib.import_module("docs_grep_fmt").rank_rows_auto(list(rows), query)

def nvim_lua(code, timeout=120):
    """Run Lua in a headless nvim with docs.lua loaded; return stdout."""
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(vim.fn.stdpath("config"))\nlocal d = require("config.docs")\n' + code)
        path = fh.name
    try:
        r = subprocess.run(["nvim", "--headless", "-l", path], capture_output=True, text=True, timeout=timeout)
        return r.stdout + r.stderr
    finally:
        os.unlink(path)


def strip_ansi(s):
    return re.sub(r"\x1b\[[0-9;]*m", "", s)


# ───────────────────────────── unit tests ─────────────────────────────

QUERIES = ["foo\u00a0bar", "foo\u202fbar baz", "qmp", "qemu_plugin_install", "--enable-kvm", "-device", "kmalloc(", "*args", "list[int]",
           "os.path.join(", "lag compensation", "vector<int>", "a\\b", "it's \u201cquoted\u201d", "x \u2014 y",
           "wait...", "50%", "a|b", "{x}", "$HOME", "^x=y+z&", "foo:bar;baz@q?", "C++", "a.b.c",
           "local-dynamic", "machinestate", "\u00fcber stra\u00dfe", "x" * 300,
           "__NASM_VER__", "__?NASM_VER?__", "__init__", "a__b", "x__", "___x", "?__", "__?",
           "work queue", "page cache", "work  queue", "a b", "x2 y", "ELF.got", "os.path.join(", "a.b", ".x", "x."]


class PatternParity(unittest.TestCase):
    """The formatter builds ripgrep's pattern itself (no Lua per keystroke),
    so it must build exactly what docs.lua's literal_pattern builds."""

    @classmethod
    def setUpClass(cls):
        code = "local qs = vim.json.decode(%s)\nlocal out = {}\nfor i, q in ipairs(qs) do local p, m = d._literal_pattern(q); out[i] = { p, m } end\nio.stdout:write(vim.json.encode(out))" % json.dumps(json.dumps(QUERIES))
        out = nvim_lua(code)
        cls.lua = json.loads(out[out.index("["):])

    def test_same_pattern_as_lua(self):
        for q, (pat, ml) in zip(QUERIES, self.lua):
            p2, m2 = fmt.literal_pattern(q)
            self.assertEqual(p2, pat, q)
            self.assertEqual(m2, bool(ml), q)

    def test_patterns_compile_in_ripgrep(self):
        for q in QUERIES:
            pat, ml = fmt.literal_pattern(q)
            r = subprocess.run(["rg"] + (["--multiline"] if ml else []) + ["-e", pat, "--", os.devnull], capture_output=True, text=True)
            self.assertIn(r.returncode, (0, 1), (q, r.stderr))


class CaseFlag(unittest.TestCase):
    def test_lowercase_is_insensitive(self):
        self.assertEqual(fmt.case_flag("lag compensation"), "-i")
        self.assertEqual(fmt.case_flag("machinestate"), "-i")

    def test_identifier_case_is_sensitive(self):
        self.assertEqual(fmt.case_flag("MachineState"), "-s")
        self.assertEqual(fmt.case_flag("LLMP"), "-s")
        self.assertEqual(fmt.case_flag("R_X86_64_PC32"), "-s")

    def test_capital_option_is_sensitive(self):
        self.assertEqual(fmt.case_flag("-B"), "-s")
        self.assertEqual(fmt.case_flag("-b"), "-i")

    def test_capitalised_word_is_not(self):
        self.assertEqual(fmt.case_flag("Format strings"), "-i")
        self.assertEqual(fmt.case_flag("Lag Compensation"), "-i")

    def test_lua_and_python_agree(self):
        qs = ["Format strings", "TaskGroup", "LLMP", "R_X86_64_PC32", "lag compensation", "os.Path", "A", "x86 Paging", "-B", "-b", "Lag"]
        out = nvim_lua("local r = {}\nfor i, q in ipairs(vim.json.decode(%s)) do r[i] = d._case_flag(q) end\nio.stdout:write(vim.json.encode(r))" % json.dumps(json.dumps(qs)))
        lua = json.loads(out[out.index("["):])
        self.assertEqual(lua, [fmt.case_flag(q) for q in qs])

    def test_pattern_skippers_do_not_decide(self):
        # the old --smart-case saw [a-zA-Z] in the space skipper
        pat, _ = fmt.literal_pattern("lag compensation")
        self.assertIn("A-Z", pat)
        self.assertEqual(fmt.case_flag("lag compensation"), "-i")


class QueryMatching(unittest.TestCase):
    def test_grades(self):
        q = fmt.Query("qmp", False)
        self.assertEqual(q.grade("QMP"), 0)
        self.assertEqual(q.grade("QMP Index"), 1)
        self.assertEqual(q.grade("the QMP monitor"), 2)
        self.assertEqual(q.grade("qtest_qmp"), 3)
        self.assertEqual(q.grade("nothing"), 4)

    def test_long_option_either_form(self):
        q = fmt.Query("--enable-kvm", False)
        self.assertTrue(q.contains("-enable-kvm"))
        self.assertTrue(q.contains("--enable-kvm"))
        self.assertTrue(q.name_eq("-enable-kvm"))

    def test_hyphen_matches_space(self):
        self.assertTrue(fmt.Query("local-dynamic", False).contains("the local dynamic model"))

    def test_markdown_escapes(self):
        self.assertTrue(fmt.Query("__init__", False).contains(r"\_\_init\_\_"))

    def test_name_eq_last_component(self):
        q = fmt.Query("register", False)
        self.assertTrue(q.name_eq("ABCMeta.register"))
        self.assertTrue(q.name_eq("std::register"))
        self.assertFalse(q.name_eq("registered"))

    def test_case_sensitive_when_capital(self):
        q = fmt.Query("MachineState", False)  # mixed case: sensitive
        self.assertTrue(q.contains("MachineState *m"))
        self.assertFalse(q.contains("machinestate"))


def write_ctx(tmp, **kw):
    ctx = {"frozen_root": os.path.join(tmp, "frozen"), "data_root": os.path.join(tmp, "data"),
           "fly_dir": os.path.join(tmp, "data", ".flyidx"), "map": os.path.join(tmp, "map.tsv"),
           "label": "test", "scoped": True, "no_header": True}
    ctx.update(kw)
    p = os.path.join(tmp, "ctx.json")
    with open(p, "w") as fh:
        json.dump(ctx, fh)
    open(ctx["map"], "a").close()
    return p


def rank_rows(tmp, query, lines, **kw):
    ctx = write_ctx(tmp, **kw)
    data = "".join(SEP.join(map(str, ln)) + "\n" for ln in lines).encode()
    r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "rank", ctx, query],
                       input=data, capture_output=True)
    rows = [ln.split("\t") for ln in r.stdout.decode().splitlines()]
    return rows


SEP = "\x01"


class Ranking(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        site = os.path.join(self.tmp, "data", "proj", "v2", "site")
        os.makedirs(site)
        self.site = site
        pages = {
            "api.md": "# Monitor API\n\nSee `qmp_send` below.\n\n## qmp_send(QDict *args)\n\nSends.\n",
            "intro.md": "# Introduction\n\nqmp is mentioned here,\nand qmp again,\nand qmp.\n",
            "qmp.md": "# QMP\n\nThe protocol.\n",
            "code.md": "# Examples\n\n```\n# qmp_send example\nqmp_send(x)\n```\n",
            "long.md": "# Long\n\n" + "filler\n" * 4000 + "one qmp here\n",
        }
        for n, t in pages.items():
            with open(os.path.join(site, n), "w") as fh:
                fh.write(t)
        with open(os.path.join(site, "index.tsv"), "w") as fh:
            fh.write("(top)\tMonitor API\tapi.md\n(top)\tIntroduction\tintro.md\n(top)\tQMP\tqmp.md\n(top)\tExamples\tcode.md\n(top)\tLong\tlong.md\n")
        with open(os.path.join(site, "symbols.tsv"), "w") as fh:
            fh.write("qmp_send\tc:function\tapi.md\t5\nqmp\tstd:label\tqmp.md\t1\n")

    def rg(self, query, files):
        args = ["rg", "--line-number", "--column", "--no-heading", "--with-filename", "--field-match-separator", SEP,
                fmt.case_flag(query), "-e", fmt.literal_pattern(query)[0], "--"] + files
        out = subprocess.run(args, capture_output=True, text=True).stdout
        return [ln.split(SEP, 3) for ln in out.splitlines()]

    def all_files(self):
        return [os.path.join(self.site, n) for n in sorted(os.listdir(self.site)) if n.endswith(".md")] + [os.path.join(self.site, "symbols.tsv")]

    def test_api_index_exact_name_first(self):
        rows = rank_rows(self.tmp, "qmp_send", self.rg("qmp_send", self.all_files()))
        self.assertIn("qmp_send", strip_ansi(rows[0][0]))
        self.assertIn("API index", strip_ansi(rows[0][0]))
        # then the signature heading
        self.assertIn("## qmp_send", strip_ansi(rows[1][0]))

    def test_heading_above_body(self):
        rows = rank_rows(self.tmp, "qmp", self.rg("qmp", self.all_files()))
        disp = [strip_ansi(r[0]) for r in rows]
        first_heading = next(i for i, d in enumerate(disp) if "# QMP" in d)
        intro = next(i for i, d in enumerate(disp) if "Introduction" in d)
        self.assertLess(first_heading, intro)

    def test_code_comment_is_not_a_heading(self):
        rows = rank_rows(self.tmp, "qmp_send", self.rg("qmp_send", self.all_files()))
        disp = [strip_ansi(r[0]) for r in rows]
        code = next(i for i, d in enumerate(disp) if "Examples" in d)
        heading = next(i for i, d in enumerate(disp) if "## qmp_send" in d)
        self.assertLess(heading, code)

    def test_body_hits_collapse_with_count(self):
        rows = rank_rows(self.tmp, "qmp", self.rg("qmp", [os.path.join(self.site, "intro.md")]))
        self.assertEqual(len(rows), 1)
        self.assertIn("(+2 more on this page)", strip_ansi(rows[0][0]))

    def test_more_hits_first_among_body_hits_not_shorter_page(self):
        # page length is no ranking factor (canonical long pages sank)
        rows = rank_rows(self.tmp, "qmp", self.rg("qmp", [os.path.join(self.site, "long.md"), os.path.join(self.site, "intro.md")]))
        disp = [strip_ansi(r[0]) for r in rows]
        self.assertIn("Introduction", disp[0])  # 3 hits before 1
        with open(os.path.join(self.site, "long.md"), "a") as fh:
            fh.write("qmp\nqmp qmp\nqmp\nqmp\n")
        rows = rank_rows(self.tmp, "qmp", self.rg("qmp", [os.path.join(self.site, "long.md"), os.path.join(self.site, "intro.md")]))
        self.assertIn("Long", strip_ansi(rows[0][0]))

    def test_translation_symbol_rows_hidden(self):
        with open(os.path.join(self.site, "symbols.tsv"), "a") as fh:
            fh.write("qmp_send\tc:function\ttranslations/it_IT/api.md\t5\n")
        rows = rank_rows(self.tmp, "qmp_send", self.rg("qmp_send", [os.path.join(self.site, "symbols.tsv")]))
        self.assertFalse(any("translations" in r[2] for r in rows), rows)

    def test_hidden_fields_open_the_hit(self):
        rows = rank_rows(self.tmp, "qmp_send", self.rg("qmp_send", self.all_files()))
        r = rows[1]
        self.assertEqual(r[1], "f")
        self.assertTrue(r[2].endswith("/api.md"))
        self.assertEqual(r[3], "5")
        self.assertEqual(len(r), 9)

    def test_nothing_found_line(self):
        rows = rank_rows(self.tmp, "zzzz", [], scoped=True)
        self.assertEqual(rows[0][1], "n")
        self.assertIn("ctrl-a", rows[0][0])
        self.assertIn("ctrl-s", rows[0][0])

    def test_rg_error_is_shown(self):
        rows = rank_rows(self.tmp, "x", [["regex parse error: unclosed group"]])
        self.assertEqual(rows[0][1], "x")
        self.assertIn("regex parse error", rows[0][0])

    def test_run_mode_end_to_end(self):
        ctx = write_ctx(self.tmp, paths=self.all_files(), rg_args=["--line-number", "--column", "--no-heading", "--with-filename"])
        r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "run", ctx, "qmp_send"],
                           capture_output=True, text=True, timeout=20)
        rows = [ln.split("\t") for ln in r.stdout.splitlines()]
        self.assertTrue(rows, r.stderr)
        self.assertIn("API index", strip_ansi(rows[0][0]))


class LuaRows(unittest.TestCase):
    """The open / preview side reads the hidden fields (no Lua-side map)."""

    def test_grep_row_parses_formatter_rows(self):
        out = nvim_lua('local i = d._grep_row("disp\\tf\\t/x/y.md\\t12\\t3\\t\\tTitle\\tsome text\\t0")\n'
                       'io.stdout:write(vim.json.encode(i))')
        info = json.loads(out[out.index("{"):])
        self.assertEqual(info["path"], "/x/y.md")
        self.assertEqual(info["lnum"], 12)
        self.assertEqual(info["text"], "some text")

    def test_message_rows_open_nothing(self):
        out = nvim_lua('io.stdout:write(tostring(d._grep_row("No match\\tn\\t\\t0\\t0\\t\\t\\t\\t0")))')
        self.assertIn("nil", out)

    def test_set_names_resolve(self):
        out = nvim_lua('local r = {}\nfor _, n in ipairs({"angr", "binja", "dwarf5", "pwntools", "nosuchset"}) do r[n] = d._set_scopes(n) or false end\n'
                       'io.stdout:write(vim.json.encode(r))')
        r = json.loads(out[out.index("{"):])
        if os.path.isdir(os.path.join(FROZEN, "angr-docs")):
            # (the scope also holds angr's Source API set, data/angr/<ver>; order is no ranking)
            self.assertTrue(any(x.endswith("/angr-docs") for x in r["angr"]), r["angr"])
        if os.path.isdir(os.path.join(FROZEN, "binja-user-docs")):
            self.assertEqual(len(r["binja"]), 2)
        if os.path.isdir(os.path.join(DATA, "std", "dwarf5")):
            self.assertTrue(r["dwarf5"][0].endswith("std/dwarf5"))
        self.assertFalse(r["nosuchset"])

    def test_unique_prefix_is_a_set(self):
        out = nvim_lua('local r = {}\nfor _, n in ipairs({"heap-exploitation", "nightmare", "lin"}) do r[n] = d._set_scopes(n) or false end\n'
                       'io.stdout:write(vim.json.encode(r))')
        r = json.loads(out[out.index("{"):])
        if glob_one(FROZEN, "books/*/heap-exploitation*"):
            self.assertIn("heap-exploitation", r["heap-exploitation"][0])
        self.assertFalse(r["lin"])  # ambiguous: an error listing candidates, never a guess

    def test_list_matcher(self):
        """The options every list picker gets (M._list_fzf_opts), run through
        fzf --filter: short lists stay fuzzy (http2 finds HTTP/2), long ones
        are exact (no scattered-letter rows), shorter label first (6.1 -> v6.1)."""
        out = nvim_lua('io.stdout:write(vim.json.encode({ small = d._list_fzf_opts({"a", "b"}), big = d._list_fzf_opts("cat x") }))')
        r = json.loads(out[out.index("{"):])
        self.assertNotIn("--exact", r["small"])
        self.assertTrue(r["big"]["--exact"])

        def filt(rows, q, o):
            args = ["fzf", "--filter", q]
            for k, v in o.items():
                args += [k] if v is True else [k, str(v)]
            return subprocess.run(args, input="\n".join(rows), capture_output=True, text=True).stdout.splitlines()
        small = ["Chapter 11: HTTP/1.X", "Chapter 12: HTTP/2", "Chapter 13: Optimizing Application Delivery"]
        self.assertEqual(filt(small, "http2", r["small"])[0], "Chapter 12: HTTP/2")
        versions = ["v6.19", "v6.18", "v6.12", "v6.10", "v6.1"]
        self.assertEqual(filt(versions, "6.1", r["small"])[0], "v6.1")
        noise = ["dirty pipe: CVE-2022-0847", "d i r t y p i p e scattered", "Dirty Pipe explained"]
        got = filt(noise, "dirty pipe", r["big"])
        self.assertNotIn("d i r t y p i p e scattered", got)

    def test_grep_cmd_has_explicit_case(self):
        out = nvim_lua('io.stdout:write((d._grep_cmd("lag compensation", nil)))')
        self.assertIn(" -i ", out)
        self.assertNotIn("--smart-case", out)
        out = nvim_lua('io.stdout:write((d._grep_cmd("TaskGroup", nil)))')
        self.assertIn(" -s ", out)


def pipeline_rows(query, scope_expr="nil", state="nil"):
    """The rows the live picker would list (M._grep_pipeline run in sh)."""
    out = nvim_lua("io.stdout:write((d._grep_pipeline(%s, %s, %s)))" % (json.dumps(query), scope_expr, state))
    cmd = out.strip().splitlines()[-1]
    r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, timeout=60)
    rows = [ln.split("\t") for ln in r.stdout.splitlines()]
    return [strip_ansi(x[0]) for x in rows if len(x) > 1 and x[1] in "fwrmyuz"], r.stdout


class Pipeline(unittest.TestCase):
    """Whole-pipeline checks (no terminal): the integrations."""

    def test_api_reference_symbol_first(self):
        if not have_set(DATA, "qemu", "v11.1.4", "api"):
            self.skipTest("no qemu api/")
        rows, _ = pipeline_rows("MachineState", 'd._set_scope("qemu")')
        self.assertIn("MachineState", rows[0])
        self.assertIn("API index", rows[0])

    def test_man_pages_scope_and_name(self):
        if not have_set(DATA, "man", "index.tsv"):
            self.skipTest("no pre-rendered man pages")
        rows, _ = pipeline_rows("dlopen", 'd._set_scope("man")')
        # (dlopen(3) is the page the NAME line "dlclose, dlopen, dlmopen" opens
        # with: the index names it dlclose(3))
        self.assertTrue(rows[0].startswith(("[man system] dlopen(3)", "[man system] dlclose(3)")), rows[:3])
        self.assertIn("dlopen", rows[0])

    def test_header_documented_set(self):
        import glob
        if not glob.glob(os.path.join(DATA, "keystone", "*", "include")):
            self.skipTest("no keystone")
        rows, _ = pipeline_rows("ks_asm", 'd._set_scope("keystone")')
        self.assertTrue(any("keystone.h" in r for r in rows[:3]), rows[:5])
        self.assertFalse(any("bindings/" in r for r in rows), rows[:5])

    def test_global_finds_header_docs(self):
        if not have_set(DATA, "macho"):
            self.skipTest("no macho")
        rows, _ = pipeline_rows("segment_command_64")
        self.assertTrue(any("loader.h" in r for r in rows), rows[:5])

    def test_source_only_hit_says_ctrl_s(self):
        if not have_set(DATA, "libbpf"):
            self.skipTest("no libbpf")
        out = nvim_lua("io.stdout:write(vim.json.encode(d._set_scopes('libbpf') or {}))")
        rows, raw = pipeline_rows("bpf_object__open_file", 'd._set_scope("libbpf")')
        self.assertTrue(rows or "ctrl-s" in raw)

    def test_toggles_reset_for_a_new_search(self):
        out = nvim_lua("package.loaded['fzf-lua'] = { fzf_live = function() end, fzf_exec = function() end }\n"
                       "d._docs_grep({ scope = false })\n"
                       "io.stdout:write((d._grep_cmd('x', nil)))")
        self.assertNotIn("--multiline", out)  # literal mode, a sane default command

    def test_not_downloaded_message(self):
        out = nvim_lua("vim.notify = function(m) io.stdout:write(m) end\nd._unknown_set('libdrgn')")
        # (not downloaded; or on disk with no pages: "source only"; or unknown)
        self.assertTrue("not downloaded" in out or "source only" in out or "no doc set" in out, out)

    def test_symbol_lists_are_exact(self):
        out = nvim_lua("io.stdout:write(vim.json.encode(d._list_fzf_opts({'a'}, d._SYMBOL_FZF)))")
        o = json.loads(out[out.index("{"):])
        self.assertTrue(o.get("--exact"))  # kept even for a short list: no fuzzy junk
        self.assertEqual(o.get("--nth"), "1,2")  # the name, then the page it is on

    def test_man_list_name_first(self):
        out = nvim_lua('io.stdout:write(vim.json.encode(d._list_fzf_opts({"mmap2(2) - map files or devices into memory", "mmap(2) - map or unmap files or devices into memory"})))')
        o = json.loads(out[out.index("{"):])
        args = ["fzf", "--filter", "mmap"]
        for k, v in o.items():
            args += [k] if v is True else [k, str(v)]
        got = subprocess.run(args, input="mmap2(2) - map files or devices into memory\nmmap(2) - map or unmap files or devices into memory\n",
                             capture_output=True, text=True).stdout.splitlines()
        self.assertTrue(got[0].startswith("mmap(2)"), got)

    def test_names_equal_but_for_case_follow_the_query(self):
        """:DocsSymbol rows (python's API index: -B and -b): typing -b lists
        -b first, typing -B lists -B first."""
        out = nvim_lua(
            "local rows = {}\n"
            "for _, n in ipairs({'-B', '-b', '-Bx'}) do rows[#rows + 1] = n .. '\\t  (cmdoption)  [python 3.15] using/cmdline.md\\tf\\t/x\\t1\\t1\\t\\t\\t\\t1' end\n"
            "table.sort(rows, function(a, b) local x, y = a:match('^[^\\t]*'), b:match('^[^\\t]*')\n"
            " if #x ~= #y then return #x < #y end local lx, ly = x:lower(), y:lower() if lx ~= ly then return lx < ly end return x > y end)\n"
            "io.stdout:write(vim.json.encode({ rows = rows, opts = d._list_fzf_opts({'a'}, d._SYMBOL_FZF) }))")
        r = json.loads(out[out.index("{"):])
        for q, first in (("-b", "-b"), ("-B", "-B")):
            args = ["fzf", "--filter", q]
            for k, v in r["opts"].items():
                args += [k] if v is True else [k, str(v)]
            got = subprocess.run(args, input="\n".join(r["rows"]), capture_output=True, text=True).stdout.splitlines()
            self.assertEqual(got[0].split("\t")[0], first, (q, got))

    def test_typographic_quotes_are_typable(self):
        rows = ["What\u2019s New In Python 3.13", "Plain row"]
        out = nvim_lua("local o = { fzf_opts = {}, actions = {} }\n"
                       "local r = d._typo_rows(vim.json.decode(%s), o)\n"
                       "io.stdout:write(vim.json.encode({ rows = r, opts = o.fzf_opts, back = d._strip_typo(r[1]) }))" % json.dumps(json.dumps(rows)))
        r = json.loads(out[out.index("{"):])
        got = subprocess.run(["fzf", "--filter", "what's new 3.13"], input="\n".join(r["rows"]),
                             capture_output=True, text=True).stdout.splitlines()
        self.assertTrue(got and got[0].startswith("What's New"), got)
        self.assertEqual(r["back"], rows[0])  # the action gets the original row

    def test_api_dirs_are_found_for_any_provider(self):
        import glob
        dirs = glob.glob(os.path.join(DATA, "*", "*", "api", "symbols.tsv"))
        if not dirs:
            self.skipTest("no api/ reference built")
        out = nvim_lua("local r = {}\nfor i, f in ipairs(vim.json.decode(%s)) do\n"
                       " local vdir = vim.fs.dirname(vim.fs.dirname(f))\n"
                       " local prov = vim.fs.basename(vim.fs.dirname(vdir))\n"
                       " r[i] = vim.tbl_contains(d._version_symbol_files(prov, vdir), f)\nend\n"
                       "io.stdout:write(vim.json.encode(r))" % json.dumps(json.dumps(dirs)))
        r = json.loads(out[out.index("["):])
        self.assertTrue(all(r), [d for d, ok in zip(dirs, r) if not ok])

    def test_on_the_fly_sets_are_scopes(self):
        out = nvim_lua("io.stdout:write(vim.json.encode({ py = d._set_scopes('pydoc') or false, serde = d._set_scopes('serde') or false }))")
        r = json.loads(out[out.index("{"):])
        if os.path.exists(os.path.join(DATA, ".flyidx", "pydoc.txt")):
            self.assertEqual(r["py"], ["fly:pydoc"])
            rows, _ = pipeline_rows("asyncio", 'd._set_scope("pydoc")')
            # ("[pydoc] asyncio ..." or, with its version, "[pydoc] pydoc asyncio (Python 3.14) ...")
            self.assertTrue(rows and rows[0].startswith("[pydoc]") and " asyncio " in rows[0] + " "
                            and "tqdm" not in rows[0], rows[:3])
        if os.path.exists(os.path.join(DATA, ".flyidx", "crate-serde.txt")):
            self.assertEqual(r["serde"][0], "fly:crate-serde")  # (and the serde guide, when frozen)

    def test_companion_sets_join_their_entry(self):
        out = nvim_lua("io.stdout:write(vim.json.encode(vim.tbl_map(vim.fs.basename, d._set_scopes('qemu') or {})))")
        r = json.loads(out[out.index("["):])
        if os.path.isdir(os.path.join(FROZEN, "qemu-qmp")):
            self.assertIn("qemu-qmp", r)

    def test_wrong_case_identifier_falls_back_with_a_note(self):
        if not have_set(DATA, "python"):
            self.skipTest("python not downloaded")
        rows, raw = pipeline_rows("TaskGROUP", 'd._set_scope("python")', "{ header = true }")
        first = raw.splitlines()[0]
        self.assertIn("No match in the case typed", first)
        self.assertTrue(any("TaskGroup" in r for r in rows[:3]), rows[:3])

    def symbols_live(self, q):
        out = nvim_lua("io.stdout:write(d._symbols_ctx())")
        ctx = out.strip().splitlines()[-1]
        r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "symbols", ctx, q],
                           capture_output=True, text=True, timeout=60)
        rows = [l.split("\t") for l in r.stdout.splitlines()]
        return [strip_ansi(x[0]) for x in rows if len(x) > 1 and x[1] in "fwrmyuz"]

    def test_global_symbols_exact_name_first(self):
        if not have_set(DATA, "linux"):
            self.skipTest("linux not downloaded")
        rows = self.symbols_live("kmalloc")
        self.assertTrue(rows[0].startswith("kmalloc  ("), rows[:3])

    def test_global_symbols_case_follows_query(self):
        if not have_set(DATA, "python"):
            self.skipTest("python not downloaded")
        low, up = self.symbols_live("-b"), self.symbols_live("-B")
        self.assertTrue(low[0].startswith("-b  ("), low[:3])
        self.assertTrue(up[0].startswith("-B  ("), up[:3])

    def test_all_symbol_rows_file_keeps_its_format(self):
        """docs_ls indexes M._all_symbol_rows_file(): it must exist after the
        cache build, one row per name with 16 tab fields: name, "  (kind)
        [set] page", kind letter, path (@D/ or @F/ prefixed or absolute),
        lnum, col, ... and M._grep_row must read it back to a page and line."""
        out = nvim_lua("local f = d._all_symbol_rows_file()\n"
                       "local rows = vim.fn.filereadable(f) == 1 and vim.fn.readfile(f, '', 200) or {}\n"
                       "local info = rows[1] and d._grep_row(rows[1]) or false\n"
                       "io.stdout:write(vim.json.encode({ file = f, rows = rows, info = info, open = type(d._open_entry) }))")
        r = json.loads(out[out.index("{"):])
        if not r["rows"]:
            self.skipTest("no symbol cache built yet (docs_file_cache.lua)")
        self.assertEqual(r["open"], "function")
        for row in r["rows"]:
            f = row.split("\t")
            self.assertEqual(len(f), 16, row[:120])
            self.assertTrue(f[1].startswith("  ("), row[:120])
            self.assertIn(f[2], list("fwrmyuz"), row[:120])
            self.assertTrue(f[3].startswith(("@D/", "@F/", "/")), row[:120])
            self.assertTrue(f[4].isdigit(), row[:120])
        self.assertTrue(r["info"] and r["info"]["path"].startswith("/") and r["info"]["lnum"] >= 1, r["info"])

    def test_titles_show_their_initials(self):
        if not have_set(FROZEN, "osdev"):
            self.skipTest("no osdev")
        out = nvim_lua("local e = d._file_entries(d._set_scope('osdev'))\n"
                       "for _, x in ipairs(e) do if x:find('Interrupt Descriptor Table', 1, true) then io.stdout:write(x) break end end")
        self.assertIn("\u00b7IDT", out)

    def test_book_chapter_list_keeps_book_order(self):
        rows = ["001 Introduction", "002 Closures intro", "003 More closures", "004 Closures advanced"]
        out = nvim_lua('io.stdout:write(vim.json.encode(d._list_fzf_opts(vim.json.decode(%s))))' % json.dumps(json.dumps(rows)))
        o = json.loads(out[out.index("{"):])
        self.assertEqual(o["--tiebreak"], "begin,index")


class Triage(unittest.TestCase):
    """The regressions found in the 2026-11-30 triage, each kept fixed."""

    def capture(self, call, timeout=300):
        """The rows and fzf options a docs picker is opened with (fzf-lua's
        fzf_exec replaced; a shell command is run for its rows)."""
        out = nvim_lua("vim.opt.rtp:prepend(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
                       "local fz = require('fzf-lua')\nlocal got = {}\n"
                       "fz.fzf_exec = function(e, o) got.e, got.o = e, o end\n"
                       "pcall(%s)\n"
                       "if type(got.e) == 'string' then got.e = vim.fn.systemlist({ 'sh', '-c', got.e }) end\n"
                       "io.stdout:write(vim.json.encode({ e = got.e or {}, o = (got.o or {}).fzf_opts or {} }))" % call,
                       timeout=timeout)
        r = json.loads(out[out.index("{"):])
        return [strip_ansi(x) for x in r["e"]], r["o"]

    @staticmethod
    def fzf_filter(rows, q, opts):
        # :DocsSymbol <set> / :DocsFile rows are ranked by the picker's own rule
        # (docs_grep_fmt.rank_list, the live picker's ranking), not by fzf
        ranked = _rank_list_rows(rows, q)
        if ranked is not None:
            return ranked
        args = ["fzf", "--filter", q]
        for k, v in opts.items():
            if k not in ("--header", "--header-lines", "--prompt", "--preview", "--bind"):
                args += [k] if v is True else [k, str(v)]
        return subprocess.run(args, input="\n".join(rows), capture_output=True, text=True).stdout.splitlines()

    def test_1_root_menu_man_words(self):
        """:Docs, "man 7" / "man7" / "syscalls" / "posix": the Man pages entry first."""
        rows, opts = self.capture("d.open")
        self.assertTrue(rows, "root menu not captured")
        for q in ("man 7", "man7", "man2", "syscalls", "posix", "man pages", "man"):
            got = self.fzf_filter(rows, q, opts)
            self.assertTrue(got and got[0].startswith("Man pages"), (q, got[:2]))

    def test_2_cpp_name_without_a_middle_namespace(self):
        """std::views::filter finds std::ranges::views::filter, scoped and global."""
        if not have_set(FROZEN, "cppreference") and not have_set(DATA, "cppreference"):
            self.skipTest("no cppreference")
        rows, opts = self.capture("d.symbols, 'cppreference'")
        got = self.fzf_filter(rows, "std::views::filter", opts)
        self.assertTrue(got and got[0].startswith("std::ranges::views::filter"), got[:3])
        out = nvim_lua("io.stdout:write(d._symbols_ctx())")
        ctx = out.strip().splitlines()[-1]
        r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "symbols", ctx, "std::views::filter"],
                           capture_output=True, text=True, timeout=120)
        names = [strip_ansi(l.split("\t")[0]) for l in r.stdout.splitlines()
                 if l.count("\t") >= 8 and l.split("\t")[1] in "fwrmyuz"]
        self.assertTrue(any(n.startswith("std::ranges::views::filter") for n in names[:3]), names[:5])

    def test_5_api_headings_after_the_hand_written_page(self):
        """A heading in a generated api/ page comes after the same heading in
        the set's hand-written docs (its API-index row still leads)."""
        tmp = tempfile.mkdtemp()
        try:
            site = os.path.join(tmp, "data", "proj", "v2", "site")
            api = os.path.join(tmp, "data", "proj", "v2", "api", "include")
            os.makedirs(site)
            os.makedirs(api)
            hand, gen = os.path.join(site, "devices.md"), os.path.join(api, "dev.h.md")
            with open(hand, "w") as fh:
                fh.write("# Devices\n\n## dev_realize\n\nHow a device is realized.\n")
            with open(gen, "w") as fh:
                fh.write("# dev.h\n\n## dev_realize\n\nGenerated.\n")
            lines = [(gen, 3, 4, "## dev_realize"), (hand, 3, 4, "## dev_realize")]
            rows = [strip_ansi(r[0]) for r in rank_rows(tmp, "dev_realize", lines)]
            hi = next(i for i, r in enumerate(rows) if "devices" in r.lower() or "Devices" in r)
            gi = next(i for i, r in enumerate(rows) if "dev.h" in r)
            self.assertLess(hi, gi, rows)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_6_alias_pages_are_rows_of_their_own(self):
        """:DocsFile clone3 lists "clone3(2) -> clone(2)", and the row opens clone.2."""
        if not have_set(DATA, "man", "index.tsv"):
            self.skipTest("no pre-rendered man pages")
        out = nvim_lua("for _, x in ipairs(d._file_entries(nil)) do\n"
                       "  if x:find('^clone3%(') then io.stdout:write((x:gsub('\\27%[[%d;]*m', '')), '\\n') end\n"
                       "end", timeout=600)
        self.assertIn("clone3(2) \u2192 clone(2)", out)
        cache = os.path.expanduser("~/.cache/nvim/docs-files/all-docs.tsv")
        with open(cache, encoding="utf-8", errors="replace") as fh:
            rows = [l.split("\t") for l in fh if l.startswith("clone3(2) \u2192")]
        self.assertTrue(rows)
        self.assertTrue(rows[0][2].endswith("/man2/clone.2.txt"), rows[0][:4])

    def test_7_staging_dirs_are_never_listed_or_searched(self):
        """A download in progress (*.new, *.tmp, .stage*) is not a doc set."""
        out = nvim_lua("local bad = {}\n"
                       "for _, x in ipairs(d._file_entries(nil)) do\n"
                       "  local p = vim.split(x, '\\t', { plain = true })[3] or ''\n"
                       "  if p:find('%.new/') or p:find('%.new%.[^/]*/') or p:find('%.tmp/') or p:find('/%.stage') then bad[#bad + 1] = p end\n"
                       "end\n"
                       "io.stdout:write(vim.json.encode({ bad = bad, cmd = d._grep_cmd('x', nil) }))", timeout=600)
        r = json.loads(out[out.index("{"):])
        self.assertEqual([], r["bad"][:5])
        for g in ("!**/*.new/**", "!**/*.tmp/**", "!**/.stage*/**"):
            self.assertIn(g, r["cmd"])


    def test_nasm_macro_alias_spelling(self):
        """NASM's standard macros are written __?NASM_VER?__ and also answer to
        __NASM_VER__ (never written so): either spelling finds them, in
        :DocsGrep, the scoped :DocsSymbol list and the global symbol search."""
        if not have_set(FROZEN, "nasm-docs"):
            self.skipTest("no nasm-docs")
        for q in ("__NASM_VER__", "__?NASM_VER?__"):
            rows, _ = pipeline_rows(q, 'd._set_scope("nasm")')
            self.assertTrue(rows and "__?NASM_VER?__" in rows[0], (q, rows[:3]))
        rows, opts = self.capture("d.symbols, 'nasm'")
        got = self.fzf_filter(rows, "__NASM_VERSION_ID__", opts)
        self.assertTrue(got and got[0].startswith("__?NASM_VERSION_ID?__"), got[:3])
        out = nvim_lua("io.stdout:write(d._symbols_ctx())")
        ctx = out.strip().splitlines()[-1]
        for q in ("__NASM_VERSION_ID__", "__?NASM_VERSION_ID?__"):
            r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "symbols", ctx, q],
                               capture_output=True, text=True, timeout=120)
            names = [strip_ansi(l.split("\t")[0]) for l in r.stdout.splitlines()
                     if l.count("\t") >= 8 and l.split("\t")[1] in "fwrmyuz"]
            self.assertTrue(names and names[0].startswith("__?NASM_VERSION_ID?__"), (q, names[:3]))
        # (and a plain __init__ is still matched as typed)
        self.assertTrue(fmt.Query("__init__", False).full("__init__"))


    def test_4_global_symbols_case_exact_first(self):
        """:DocsSymbol (all) Mutator: the trait named so first; mutator: a
        name whose last component is exactly "mutator"."""
        if not have_set(FROZEN, "libafl-api") and not have_set(DATA, "libafl"):
            self.skipTest("no libafl")
        out = nvim_lua("io.stdout:write(d._symbols_ctx())")
        ctx = out.strip().splitlines()[-1]
        for q, last in (("Mutator", "::Mutator"), ("mutator", "::mutator")):
            r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "symbols", ctx, q],
                               capture_output=True, text=True, timeout=120)
            names = [strip_ansi(l.split("\t")[0]).split("  (")[0] for l in r.stdout.splitlines()
                     if l.count("\t") >= 8 and l.split("\t")[1] in "fwrmyuz"]
            self.assertTrue(names and names[0].endswith(last), (q, names[:3]))

    def test_3_sentence_is_prose_and_api_declarations_in_between(self):
        """A wrapped sentence that starts with a code span is prose, not a
        definition term. A generated API entry with a body or a doc comment
        (struct MachineState) leads; a function's bare prototype comes after
        the hand-written headings, before mentions; an enumerator's or a
        macro's bare listing before pages that only mention it."""
        q = fmt.Query("vmlinux.h", False)
        self.assertGreaterEqual(fmt.classify(q, "``vmlinux.h`` in your BPF program eliminates dependency", "x")[0], 3)
        self.assertEqual(fmt.classify(q, "``vmlinux.h``", "x")[0], 2)
        self.assertEqual(fmt.classify(q, "- `vmlinux.h`: all kernel types", "x")[0], 2)
        if have_set(DATA, "qemu"):
            rows, _ = pipeline_rows("monitor_printf", 'd._set_scope("qemu")')
            api = next((i for i, r in enumerate(rows) if "API index" in r), None)
            style = next((i for i, r in enumerate(rows) if "QEMU Coding Style" in r), None)
            howto = next((i for i, r in enumerate(rows) if "How to write monitor commands" in r), None)
            if None not in (api, style, howto):
                # (a function's prototype leads; then the how-to that uses it
                # three times, then the one sentence that names it)
                self.assertLess(api, howto, rows[:4])
                self.assertLess(howto, style, rows[:4])
            rows, _ = pipeline_rows("SCX_DSQ_GLOBAL", 'd._set_scope("linux")') if have_set(DATA, "linux", "v7.2", "api") else ([], "")
            if rows:
                # (an enumerator's listing is still its definition: before pages
                # that only mention it, when no hand-written page defines it)
                self.assertTrue(any("API index" in r for r in rows[:2]), rows[:3])
            rows, _ = pipeline_rows("MachineState", 'd._set_scope("qemu")')
            self.assertIn("API index", rows[0])

    def test_family_of_names_is_one_row(self):
        """hw_compat begins 40 names of boards.h: one row for them, after the
        page that explains the hw_compat_X_Y arrays."""
        if not have_set(DATA, "qemu"):
            self.skipTest("no qemu")
        rows, _ = pipeline_rows("hw_compat", 'd._set_scope("qemu")')
        self.assertIn("Backwards compatibility", rows[0])
        fam = [r for r in rows if "API index" in r and "boards.h" in r]
        self.assertEqual(1, len(fam), fam[:3])
        self.assertIn("more names)", fam[0])

    def test_s6_source_api_plugin_header_first(self):
        """QEMU's Source API menu, "plugin": the public qemu-plugin.h before the
        internal plugin.h / plugin-gen.h."""
        import glob
        vers = sorted(glob.glob(os.path.join(DATA, "qemu", "v*", "api", "index.tsv")))
        if not vers:
            self.skipTest("no qemu Source API")
        ver = os.path.basename(os.path.dirname(os.path.dirname(vers[-1])))
        rows, opts = self.capture("d._source_api, 'qemu', %s" % json.dumps(ver))
        got = self.fzf_filter(rows, "plugin", opts)
        self.assertTrue(got and "qemu-plugin.h" in got[0].split("\t")[1].split(" \u00b7 ")[0], [g[:80] for g in got[:3]])

    def test_sr2_docsfile_arm_virt(self):
        """:DocsFile qemu, "arm virt": the Arm 'virt' board page before AMD
        Versal Virt (a title opening with a quoted name starts its row with it)."""
        if not have_set(DATA, "qemu"):
            self.skipTest("no qemu")
        out = nvim_lua("local e = d._file_entries(d._set_scope('qemu'))\n"
                       "io.stdout:write(vim.json.encode({ e = e, o = d._list_fzf_opts(e, {}) }))", timeout=600)
        r = json.loads(out[out.index("{"):])
        got = self.fzf_filter([strip_ansi(x) for x in r["e"]], "arm virt", r["o"])
        self.assertTrue(got and "system/arm/virt.md" in got[0], got[:3])


KERNEL_CASES = [  # (query, what one of the first 3 rows must contain, what must not lead)
    ("kmalloc", ["Memory Management APIs  kmalloc", "### kmalloc()", "void *kmalloc("], None),
    ("copy_to_user", ["### copy_to_user()", "#define copy_to_user(", "uaccess.h  copy_to_user"], "copy_to_user_"),
    ("module_param", ["moduleparam.h  module_param"], "List of maintainers"),
    ("platform_driver", ["struct platform_driver {", "platform_device.h  platform_driver  ("], "kunit_platform_driver"),
    ("work queue", ["Workqueue:1"], None),
    ("of_match_table", ["Device drivers infrastructure", "DeviceTree Kernel API"], None),
]


@unittest.skipUnless(os.path.isdir(os.path.join(DATA, "linux", "v7.2", "site")), "linux v7.2 not downloaded")
class KernelGrep(unittest.TestCase):
    """:DocsGrep linux, the owner's queries: the exact name's documentation
    within the first three rows, never a longer name, a table of
    maintainers or a mention first."""

    def test_ranked(self):
        bad = []
        for q, want, never_first in KERNEL_CASES:
            rows, _ = pipeline_rows(q, 'd._set_scope("linux")')
            top = rows[:3]
            if not any(w in r for r in top for w in want):
                bad.append((q, top))
            if never_first and rows and never_first in rows[0]:
                bad.append((q, "first: " + rows[0][:100]))
        self.assertEqual([], bad)

    def test_exact_index_row_streams_first(self):
        """A scope without man pages shows its index's exact row before
        ripgrep has read the pages (pass 1 output comes first)."""
        out = nvim_lua("local c = d._grep_pipeline('kmalloc', d._set_scope('linux'), nil)\nio.stdout:write(c)")
        cmd = out.strip().splitlines()[-1]
        p = subprocess.Popen(["sh", "-c", cmd], stdout=subprocess.PIPE, text=True)
        first = [p.stdout.readline() for _ in range(2)]
        p.kill()
        p.wait()
        self.assertTrue(any("kmalloc" in strip_ansi(l) and "API index" in strip_ansi(l) for l in first), first)

    @unittest.skipIf(os.environ.get("DOCS_NO_SPEED"), "DOCS_NO_SPEED set")
    def test_scoped_speed(self):
        """First rows of a scoped linux search within 150 ms on an idle machine
        (skipped when the load average is above the number of CPUs)."""
        if os.getloadavg()[0] > (os.cpu_count() or 1):
            self.skipTest("machine busy (load %.0f)" % os.getloadavg()[0])
        out = nvim_lua("local c = d._grep_pipeline('kmalloc', d._set_scope('linux'), nil)\nio.stdout:write(c)")
        cmd = out.strip().splitlines()[-1]
        best = 99.0
        for _ in range(3):
            t0 = time.monotonic()
            p = subprocess.Popen(["sh", "-c", cmd], stdout=subprocess.PIPE, text=True)
            p.stdout.readline()
            p.stdout.readline()
            best = min(best, time.monotonic() - t0)
            p.kill()
            p.wait()
        TIMINGS.append(("DocsGrep linux 'kmalloc' first rows (pipeline)", best))
        self.assertLess(best, 0.150)


class FuzzingSim(unittest.TestCase):
    """The fuzzing simulation's findings (scratchpad/reports/tasksim_fuzzing.md)."""

    @staticmethod
    def file_rows(set_):
        out = nvim_lua("local e = d._file_entries(d._set_scope(%s))\n"
                       "io.stdout:write(vim.json.encode({ e = e, o = d._list_fzf_opts(e, {}) }))" % json.dumps(set_), timeout=600)
        r = json.loads(out[out.index("{"):])
        return [strip_ansi(x) for x in r["e"]], r["o"]

    def test_1_docsfile_readme_by_directory_and_docs_first(self):
        if not have_set(DATA, "aflpp"):
            self.skipTest("no aflpp")
        rows, opts = self.file_rows("aflpp")
        for q, want in (("qemu_mode", "qemu_mode/README.md"), ("frida", "frida_mode/README.md"),
                        ("unicorn", "unicorn_mode/README.md"), ("grammar_mutator", "grammar_mutator/README.md")):
            got = Triage.fzf_filter(rows, q, opts)
            self.assertTrue(got and got[0].startswith(want), (q, got[:3]))
        self.assertTrue(any(r.startswith("\u00b7 QEMUAFL_VERSION") for r in rows))  # marked: no document
        out = nvim_lua("io.stdout:write(vim.json.encode({ d._non_doc_file('LICENSE', 'x/LICENSE'), d._non_doc_file('README', 'x/README'),"
                       " d._non_doc_file('frida.map', 'x/frida.map'), d._non_doc_file('intro.rst', 'x/intro.rst') }))")
        self.assertEqual(json.loads(out[out.index("["):]), [True, False, True, False])

    def test_2_symbols_exact_item_before_shallower_paths(self):
        if not have_set(FROZEN, "libafl-api"):
            self.skipTest("no libafl-api")
        rows, opts = Triage().capture("d.symbols, 'libafl'")
        self.assertEqual(opts.get("--tiebreak"), "index")
        for q, want in (("BytesInput", "libafl::inputs::bytes::BytesInput"), ("Stage", "libafl::stages::Stage")):
            got = Triage.fzf_filter(rows, q, opts)
            self.assertTrue(got and got[0].split("\t")[0] == want, (q, [g.split("\t")[0] for g in got[:3]]))

    def test_4_api_list_before_changelog_and_mentions(self):
        if not have_set(DATA, "aflpp"):
            self.skipTest("no aflpp")
        for q in ("afl_custom_fuzz", "afl_custom_post_process", "afl_custom_queue_get"):
            rows, _ = pipeline_rows(q, 'd._set_scope("aflpp")')
            self.assertTrue(rows and "docs/custom_mutators.md" in rows[0], (q, rows[:2]))
        self.assertTrue(fmt.CHANGELOG_RE.search("Changelog.md") and not fmt.CHANGELOG_RE.search("changelog_parser.md"))
        q = fmt.Query("afl_custom_fuzz", False)
        self.assertGreaterEqual(fmt.classify(q, "afl_custom_fuzz() creates additional mutations", "x")[0], 3)

    def test_5_book_heading_before_api_members_for_a_word(self):
        if not have_set(DATA, "libafl"):
            self.skipTest("no libafl")
        rows, _ = pipeline_rows("objective", 'd._set_scope("libafl")')
        self.assertTrue(rows and "## Objectives" in rows[0], rows[:3])

    def test_6_no_match_for_a_code_name_names_explore_source(self):
        ctx = {"label": "aflpp v5.03c", "scoped": True}
        line = fmt.none_line(ctx, "AFL_NYX_HANDLE_INVALID_WRITE")
        self.assertIn(":Docs aflpp > Source API / Explore source", line)
        self.assertIn("ctrl-s", line)
        self.assertNotIn("Explore source", fmt.none_line(ctx, "lag compensation"))

    def test_7_source_only_entry_says_so(self):
        if not os.path.isdir(os.path.join(DATA, "qemuafl")):
            self.skipTest("no qemuafl checkout")
        out = nvim_lua("vim.notify = function(m) io.stdout:write(m) end\nd._unknown_set('qemuafl')")
        self.assertIn("source only", out)
        self.assertNotIn("not downloaded", out)

    def test_8_root_menu_fuzz(self):
        rows, opts = Triage().capture("d.open")
        got = Triage.fzf_filter(rows, "fuzz", opts)[:10]
        for want in ("AFL++", "LibAFL", "syzkaller", "AFL++ / Nyx companion", "kAFL", "Nyx", "Books"):
            self.assertTrue(any(g.startswith(want) for g in got), (want, got))

    def test_9_prompt_counter_and_preview(self):
        out = nvim_lua("local o = d._fit_prompt({ prompt = 'Docs files (libafl 0.16.1 + libafl-api, +source)> ',"
                       " fzf_opts = { ['--with-nth'] = '1' } })\n"
                       "io.stdout:write(vim.json.encode({ p = o.prompt, o = o.fzf_opts, w = d._docs_winopts.preview.wrap }))")
        r = json.loads(out[out.index("{"):])
        self.assertLessEqual(len(r["p"]), 33)
        self.assertEqual(r["o"]["--info"], "inline-right")
        self.assertTrue(r["o"]["--no-hscroll"])
        self.assertIs(r["w"], False)

    def test_3_scoped_search_reads_only_the_scope_pages(self):
        tmp = tempfile.mkdtemp()
        try:
            wc = os.path.join(tmp, "frozen", ".webcache")
            os.makedirs(wc)
            for sha in ("a" * 64, "b" * 64):
                open(os.path.join(wc, sha + ".txt"), "w").close()
            with open(os.path.join(tmp, "shas.txt"), "w") as fh:
                fh.write("a" * 64 + "\n")
            ctx = json.load(open(write_ctx(tmp, scope_shas=os.path.join(tmp, "shas.txt"))))
            lib = fmt.Lib(ctx)
            got = fmt.expand_webcache(lib, [wc, "/x/site"])
            self.assertEqual(got, ["/x/site", os.path.join(wc, "a" * 64 + ".txt")])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class InvariantHooks(unittest.TestCase):
    """The hooks docs_invariants.py calls (the real code paths), and the
    invariants' search findings of 2026-12-01."""

    def test_run_with_lines(self):
        tmp = tempfile.mkdtemp()
        try:
            site = os.path.join(tmp, "data", "p", "v", "site")
            os.makedirs(site)
            page = os.path.join(site, "a.md")
            with open(page, "w") as fh:
                fh.write("# A\n\n## EventListener Tutorial\n\n### EventListener\n")
            ctx = json.load(open(write_ctx(tmp)))
            rows = fmt.run_with_lines(ctx, "EventListener", ["%s:3:4:## EventListener Tutorial" % page,
                                                              "%s:5:5:### EventListener" % page])
            self.assertIn("### EventListener", strip_ansi(rows[0]).split("\t")[0])  # the exact heading, not "... Tutorial"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_name_eq_dotted_tail(self):
        """(the gdb-python builder's rule) `Value.cast` names gdb.Value.cast,
        `DisassembleInfo.address` names gdb.disassembler.DisassembleInfo.address,
        never address_part."""
        q = fmt.Query("DisassembleInfo.address", False)
        self.assertTrue(q.name_eq("gdb.disassembler.DisassembleInfo.address"))
        self.assertFalse(q.name_eq("gdb.disassembler.DisassembleInfo.address_part"))
        self.assertTrue(fmt.Query("Value.cast", False).name_eq("gdb.Value.cast"))
        self.assertTrue(fmt.Query("cast", False).name_eq("gdb.Value.cast"))
        self.assertTrue(fmt.NEWS_TITLE_RE.search("glibc NEWS (release notes, every version)"))

    def test_nyx_scope_has_kafl_docs_packer_and_libnyx(self):
        out = nvim_lua("io.stdout:write(vim.json.encode(d._set_scopes('nyx') or {}))")
        sc = json.loads(out[out.index("["):])
        for want in ("kafl-docs", "nyx-packer", "libnyx"):
            if want == "kafl-docs" and not have_set(FROZEN, "kafl-docs"):
                continue
            if want != "kafl-docs" and not have_set(DATA, want):
                continue
            self.assertTrue(any(want in x for x in sc), (want, sc))

    def test_qemu_struct_members_and_qom_types(self):
        """c:member rows (DeviceClass.realize) lead for the qualified name, do
        not flood a bare `realize`; a TYPE_* defined in a .c file finds its
        qom-types row first."""
        api = (sorted(glob_one(DATA, "qemu", "v*", "api", "symbols.tsv")) or [None])[-1]
        if not api or "DeviceClass.realize\tc:member" not in open(api, encoding="utf-8", errors="replace").read():
            self.skipTest("no c:member rows in the qemu api set")
        rows, _ = pipeline_rows("DeviceClass.realize", 'd._set_scope("qemu")')
        self.assertIn("DeviceClass.realize  (c:member", rows[0])
        rows, _ = pipeline_rows("realize", 'd._set_scope("qemu")')
        self.assertFalse(any("(c:member" in r for r in rows[:3]), rows[:3])
        rows, _ = pipeline_rows("TYPE_PCI_BRIDGE_DEV", 'd._set_scope("qemu")')
        self.assertIn("TYPE_PCI_BRIDGE_DEV", rows[0])

    def test_rust_members_do_not_flood(self):
        """rustdoc rows path::Type::member, Type::member and bare member: one row
        per place (the best-named), Vec::push first for Vec::push and for push
        (the type with the larger API first), the struct before same-named
        members."""
        sym = os.path.join(FROZEN, "rust-std", "symbols.tsv")
        if not os.path.exists(sym):
            self.skipTest("no rust-std")
        rows, _ = pipeline_rows("Vec::push", 'd._set_scope("rust-std")')
        self.assertIn("Vec::push  (rust:method", rows[0])
        self.assertFalse(any("std::vec::Vec::push  (" in r for r in rows[:3]), rows[:3])  # (same place: one row)
        rows, _ = pipeline_rows("push", 'd._set_scope("rust-std")')
        if "\npush\trust:method" in open(sym, encoding="utf-8", errors="replace").read():
            self.assertIn("std::vec::Vec", rows[0])
        rows, _ = pipeline_rows("Vec", 'd._set_scope("rust-std")')
        self.assertIn("(rust:struct", rows[0])
        # :DocsSymbol rust-std: one row per place in the Type::member form;
        # a type's own method before one it has from Deref (slice::windows
        # before Vec::windows), then the larger API (Vec::push first)
        out = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
                       "local o = {}\nfor _, q in ipairs({'push', 'windows', 'Vec'}) do\n"
                       "  local r = d._ranked_rows('sym', 'rust-std', q)\n"
                       "  o[q] = { r[1] or '', r[2] or '', r[3] or '' }\nend\n"
                       "io.stdout:write(vim.json.encode(o))", timeout=300)
        o = json.loads(out[out.index("{"):])
        self.assertTrue(o["push"][0].startswith("Vec::push\t"), o["push"])
        self.assertTrue(o["windows"][0].startswith("slice::windows\t"), o["windows"])
        self.assertIn("(rust:struct", o["Vec"][0])
        names = [r.split("\t")[0] for r in o["push"]]
        self.assertEqual(len(names), len(set(r.split("\t")[3] if len(r.split("\t")) > 3 else r for r in o["push"])), o["push"])

    def test_api_definitions_beat_mentions(self):
        """An exact-name definition row of a generated api/ set comes before
        pages that only mention the word (claripy's true / xor - not the
        heading "### Xor = 64" nor "### signed = True"), after a hand-written
        definition (README.persistent_mode.md's #define); a struct member
        found by its last component stays after the hand-written docs
        (class_init); a title with its acronym is a heading about it (LLMP)."""
        if have_set(DATA, "angr", "v10.0.7", "api"):
            for qy in ("true", "xor"):
                rows, _ = pipeline_rows(qy, 'd._set_scope("angr")')
                self.assertIn("claripy.ast.", rows[0], (qy, rows[:3]))
        rows, _ = pipeline_rows("__AFL_FUZZ_TESTCASE_BUF", 'd._set_scope("aflpp")')
        if rows:
            self.assertIn("README.persistent_mode.md", rows[0])
        rows, _ = pipeline_rows("class_init", 'd._set_scope("qemu")')
        if rows:
            self.assertFalse(any("(c:member" in r for r in rows[:2]), rows[:3])
        rows, _ = pipeline_rows("LLMP", 'd._set_scope("libafl")')
        if rows:
            self.assertTrue(any("message_passing.md" in r for r in rows[:3]), rows[:3])

    def test_signature_heading_typed_whole_or_its_start(self):
        """A heading typed as shown - a whole signature or its start - is that
        heading, not "the query among its parameters" (pydoc invariants:
        tkinter propagate(flag=['_noarg_']), jinja from_string(source: ...)."""
        q = fmt.Query("propagate(flag=['_noarg_'])", {})
        self.assertEqual(fmt.classify(q, "#### `propagate(flag=['_noarg_'])`", "t")[:2], (1, 0))
        self.assertEqual(fmt.classify(q, "#### `pack_propagate(flag=['_noarg_'])`", "t")[0], 4)
        q = fmt.Query("from_string(source: str | jinja2.nodes.Template, *args, kwargs) ->", {})
        self.assertEqual(fmt.classify(q, "###### `from_string(source: str | jinja2.nodes.Template, *args, kwargs) -> "
                                         "jinja2.environment.Template`", "t")[0], 1)
        q = fmt.Query("Error **errp", {})  # (still: a parameter is no heading about it)
        self.assertEqual(fmt.classify(q, "### `bool qdev_realize(DeviceState *dev, BusState *bus, Error **errp)`", "t")[0], 4)

    def test_heading_with_literal_backslash_sequences(self):
        """A pasted heading with literal \n sequences and a trailing "\…"
        (pydoc's ansible RETURN = '\n current:\n ...') finds its line: the
        literal pattern keeps backslashes literal (rg and the formatter)."""
        import glob
        pages = [p for p in glob.glob(os.path.expanduser("~/.local/share/nvim/docs/.webcache/local/*.txt"))[:4000]
                 if os.path.getsize(p) < 200000]
        page = line = None
        for p in pages:
            for n, t in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                if t.startswith("### `") and "RETURN = '\\n" in t:
                    page, line = p, (n, t.rstrip("\n"))
                    break
            if page:
                break
        if not page:
            self.skipTest("no pydoc RETURN heading rendered")
        n, t = line
        q = re.sub(r"^#+\s+", "", t).replace("`", "")
        rows = fmt.run_with_lines({"paths": [page]}, q, ["%s:%d:1:%s" % (page, n, t)])
        self.assertTrue(rows and (":%d" % n) in strip_ansi(rows[0]), rows[:1])
        argv = fmt.rg_argv({}, q, [page])
        out = subprocess.run(argv[:1] + ["-n", "--no-filename"] + argv[1:], capture_output=True, text=True).stdout
        self.assertTrue(out.startswith("%d" % n), out[:200])

    def test_docs_symbol_from_a_versioned_page(self):
        """:DocsSymbol with no set, run from a page of a versioned provider
        (libafl/0.16.1/src, qemu/<ver>/site...): that provider's index at the
        page's version with its companions (libafl-api), labelled
        "<prov> <ver>" - never the directory name ('src', 'v0.37.0')."""
        out = nvim_lua(
            "vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
            "local dr = vim.fn.stdpath('data') .. '/docs'\nlocal res, notes = {}, {}\n"
            "d.notify = function(m) notes[#notes + 1] = m end\n"
            "for _, rel in ipairs({ 'libafl/0.16.1/src', 'qemu/v11.1.4/site', 'linux/v7.2/site', 'aflpp/v5.03c', 'python/3.15/site' }) do\n"
            "  if vim.fn.isdirectory(dr .. '/' .. rel) == 1 then\n"
            "    vim.cmd('enew'); vim.b.docs_dir = dr .. '/' .. rel\n"
            "    local got\n    d._list_capture = function(file) got = file end\n"
            "    pcall(d.symbols, nil)\n    d._list_capture = nil\n"
            "    res[rel] = got and #vim.fn.readfile(got) or 0\n  end\nend\n"
            "io.stdout:write(vim.json.encode({ res = res, notes = notes }))", timeout=600)
        r = json.loads(out[out.index("{"):])
        for rel, n in r["res"].items():
            self.assertGreater(n, 0, (rel, r["notes"]))
        self.assertFalse([m for m in r["notes"] if "no symbol index" in m], r["notes"])

    def test_oracle_round4_matching(self):
        """Qualified names the docs write otherwise: a re-export path
        (claripy.SI -> angr.rustylib.claripy.ast.bv.SI), the leaf on its
        module's page when every other row only has longer names
        (configparser.Interpolation, difflib.Match in the case typed); a man
        page's struct (addrinfo: "struct addrinfo {" before NAME lines that
        only hold getaddrinfo; io_uring_sqe: no io_uring_sqe_* page first);
        the match kept in the row's text (vfio_intx_update at column 394)."""
        if have_set(DATA, "angr", "v10.0.7", "api"):
            rows, _ = pipeline_rows("claripy.SI", 'd._set_scope("angr")')
            self.assertIn("claripy.ast.bv.SI", rows[0])
        rows, _ = pipeline_rows("configparser.Interpolation", 'd._set_scope("python")')
        if rows:
            self.assertTrue(re.search(r"(?<![\w])Interpolation(?![\w])", rows[0]), rows[:2])
        rows, _ = pipeline_rows("difflib.Match", 'd._set_scope("python")')
        if rows:
            self.assertIn("Match(", rows[0])
        rows, _ = pipeline_rows("addrinfo", 'd._set_scope("man3")')
        if rows:
            self.assertIn("struct addrinfo {", rows[0])
        rows, _ = pipeline_rows("io_uring_sqe", 'd._set_scope("man")')
        if rows:
            self.assertIn("struct io_uring_sqe {", rows[0])
        rows, _ = pipeline_rows("vfio_intx_update", 'd._set_scope("qemu")')
        if rows:
            self.assertTrue(any("vfio_intx_update" in r for r in rows[:3]), rows[:3])

    def test_kernel_parameter_entry_and_man_listing(self):
        """A kernel command-line parameter's entry ("pci=option[,option...]
        [PCI,EARLY]", in a code block) is its definition: `pci=` finds it
        first. :DocsFile manN: a page whose NAME line does not list its own
        name is a row of its own (clang-23); an alias is listed in its own
        section (FD_SET(3) -> select(2)); the page before its alias rows;
        manposix is the POSIX pages."""
        rows, _ = pipeline_rows("pci=", 'd._set_scope("linux")')
        if rows:
            self.assertIn("pci=option", rows[0])
        out = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
                       "local o = {}\nfor _, c in ipairs({ {'man1','clang-23'}, {'man3','FD_SET'}, {'man3','sd_bus_error_map'}, {'manposix','nan'} }) do\n"
                       "  o[c[1] .. ' ' .. c[2]] = d._ranked_rows('file', c[1], c[2])[1] or ''\nend\n"
                       "io.stdout:write(vim.json.encode(o))", timeout=600)
        o = json.loads(out[out.index("{"):])
        idx = open(os.path.expanduser("~/.local/share/nvim/docs/man/index.tsv"), encoding="utf-8", errors="replace").read()
        if "\tclang-23\t" in idx:
            self.assertTrue(o["man1 clang-23"].startswith("clang-23(1)"), o)
        if "\tFD_SET\t" in idx:
            self.assertTrue(o["man3 FD_SET"].startswith("FD_SET(3) \u2192 select(2)"), o)
        if "\tsd_bus_error_map\t" in idx:
            self.assertTrue(o["man3 sd_bus_error_map"].startswith("sd_bus_error_add_map(3)"), o)
        if "nan.3posix" in idx:
            self.assertTrue(o["manposix nan"].startswith("nan(3posix)"), o)

    def test_latency_scoped_global_and_open(self):
        """Measured 2026-12-01 on the idle machine (load < 2), 10 runs each:
        :DocsGrep scoped median <= 150 ms (qemu, linux, python, pydoc, libafl,
        rust-std, cppreference, man, gdb-python), whole library <= 500 ms;
        :DocsFile / :DocsSymbol open from their disk cache <= 200 ms (every
        scope is cached now, not only lists over 2,000-3,000 rows). Skipped
        while the machine is busy (the 1-min load >= 2)."""
        if os.getloadavg()[0] >= 2:
            self.skipTest("load %.1f: latency is measured on an idle machine" % os.getloadavg()[0])
        sets = (("qemu", "qom_init"), ("linux", "kmalloc"), ("python/3.14", "asyncio.TaskGroup"), ("libafl", "StdFuzzer"),
                ("rust-std", "Vec::push"), ("cppreference", "std::vector"), ("man", "epoll_wait"), ("gdb-python", "gdb.Value"))
        code = "local o = {}\n"
        for st, qy in sets:
            code += "o[#o + 1] = d._grep_pipeline(%s, d._set_scope(%s), nil)\n" % (json.dumps(qy), json.dumps(st))
        code += "o[#o + 1] = d._grep_pipeline('kmalloc', nil, nil)\nio.stdout:write(vim.json.encode(o))"
        out = nvim_lua(code, timeout=300)
        cmds = json.loads(out[out.index("["):])
        for (st, qy), c in zip(list(sets) + [("ALL", "kmalloc")], cmds):
            ts = []
            for _ in range(6):
                t = time.monotonic()
                subprocess.run(["sh", "-c", c], capture_output=True)
                ts.append(time.monotonic() - t)
            med = sorted(ts[1:])[2] * 1000
            self.assertLessEqual(med, 500 if st == "ALL" else 150, "%s %s: median %.0f ms" % (st, qy, med))
        opened = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\nlocal o = {}\n"
                          "for _, st in ipairs({'qemu', 'gdb-python', 'rust-std', 'linux'}) do\n"
                          "  for _, k in ipairs({'file', 'sym'}) do\n"
                          "    d._list_capture = function() end\n"
                          "    local t = vim.uv.hrtime()\n"
                          "    if k == 'sym' then pcall(d.symbols, st) else pcall(d._docs_file, d._set_scope_arg(st), false) end\n"
                          "    o[st .. ' ' .. k] = (vim.uv.hrtime() - t) / 1e6\n    d._list_capture = nil\n  end\nend\n"
                          "io.stdout:write(vim.json.encode(o))", timeout=600)
        o = json.loads(opened[opened.index("{"):])
        # (the first open after an index changed builds the cache: run twice)
        slow = {k: v for k, v in o.items() if v > 200}
        if slow:
            opened = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\nlocal o = {}\n"
                              "for _, st in ipairs({'qemu', 'gdb-python', 'rust-std', 'linux'}) do\n"
                              "  for _, k in ipairs({'file', 'sym'}) do\n"
                              "    d._list_capture = function() end\n"
                              "    local t = vim.uv.hrtime()\n"
                              "    if k == 'sym' then pcall(d.symbols, st) else pcall(d._docs_file, d._set_scope_arg(st), false) end\n"
                              "    o[st .. ' ' .. k] = (vim.uv.hrtime() - t) / 1e6\n    d._list_capture = nil\n  end\nend\n"
                              "io.stdout:write(vim.json.encode(o))", timeout=600)
            o = json.loads(opened[opened.index("{"):])
            self.assertFalse({k: v for k, v in o.items() if v > 200}, o)

    def test_signoff_round_matching(self):
        """Sign-off misses: markup inside a heading typed without it
        ("Trap-`VM-Exit`", "(`-device nyx,...`)", "[`libafl_frida`](...)",
        "`Debug`-formatted"); an index row pointing into the source checkout
        (afl-cmin -A in src/aflpp/.../afl-cmin.bash) is source, not docs;
        an api/ page's own heading before that page's lines that only use
        the name (struct queue_entry); a longer name in an index (Appendix,
        address_space_unmap) is a related row."""
        import tempfile as _tf
        d = _tf.mkdtemp(dir=os.environ.get("TMPDIR"))
        f = os.path.join(d, "p.md")
        with open(f, "w") as fh:
            fh.write("## Device properties (`-device nyx,NAME=VALUE`)\n### 2.2 Trap-`VM-Exit` and Paravirtualization\n"
                     "### [`libafl_frida`](https://github.com/AFLplusplus/LibAFL/tree/main/crates/libafl_frida)\n"
                     "Causes `self` to use its `Octal` implementation when `Debug`-formatted.\n")
        for qy, ln in (("Device properties (-device nyx,NAME=VALUE)", "1"), ("2.2 Trap-VM-Exit and Paravirtualization", "2"),
                       ("[libafl_frida](https://github.com/AFLplusplus/LibAFL/tree/main/crates/libafl_frida)", "3"),
                       ("its Octal implementation when Debug-formatted", "4")):
            argv = fmt.rg_argv({}, qy, [f])
            out = subprocess.run(argv[:1] + ["-n", "--no-filename"] + argv[1:], capture_output=True, text=True).stdout
            self.assertTrue(out.startswith(ln), (qy, out[:80]))
        shutil.rmtree(d, ignore_errors=True)
        rows, _ = pipeline_rows("[libafl_frida](https://github.com/AFLplusplus/LibAFL/tree/main/crates/libafl_frida)",
                                'd._set_scope("libafl")')
        if have_set(DATA, "libafl", "0.16.1", "docs"):
            self.assertTrue(rows and "crates.md:76" in rows[0], rows[:2])  # (the query is the link itself)
        rows, _ = pipeline_rows("-A", 'd._set_scope("aflpp")')
        if rows:
            self.assertFalse(any("/src/aflpp/" in r for r in rows), rows[:3])
        rows, _ = pipeline_rows("struct queue_entry", 'd._set_scope("aflpp")')
        if rows:
            self.assertIn("### struct queue_entry", rows[0])
        q = fmt.Query("append", False)
        lib = fmt.Lib({"paths": []})
        self.assertTrue(q.grade("Appendix") >= 1)

    def test_no_as_written_note_when_an_exact_row_exists(self):
        """:DocsGrep pydoc numpy.dtypes: row 1 is the module's own index
        entry, so the header must not say "No match ... as written"."""
        out = nvim_lua("io.stdout:write((d._grep_pipeline([==[numpy.dtypes]==], d._set_scope('pydoc'), nil)))", timeout=300)
        c = out.strip().splitlines()[-1]
        m = re.search(r"run '([^']+)'", c)
        if not m:
            self.skipTest("no pydoc scope")
        ctx = json.load(open(m.group(1)))
        ctx["no_header"] = False
        nf = os.path.join(os.environ.get("TMPDIR") or tempfile.gettempdir(), "ctx-asw-%d.json" % os.getpid())
        json.dump(ctx, open(nf, "w"))
        r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "run", nf, "numpy.dtypes"],
                           capture_output=True, text=True, timeout=120)
        os.unlink(nf)
        lines = r.stdout.splitlines()
        if len(lines) < 2 or "numpy.dtypes" not in strip_ansi(lines[1]):
            self.skipTest("numpy not in the pydoc index")
        self.assertNotIn("as written", strip_ansi(lines[0]))

    def test_search_never_silently_empty(self):
        """Under load a capstone enumerator came back "No match" now and then:
        the search context and its scope list (ctx-*.json, scope-*.txt) were
        written in place by one nvim while another process read them, so a
        half-written scope list dropped the page. They are written to a
        temporary file and renamed (M._write_atomic). And a search past its
        time budget with nothing kept yet keeps reading (up to HARD_EXTRA),
        and says it timed out instead of "No match"."""
        src = open(os.path.join(CONFIG, "lua", "config", "docs", "search.lua"), encoding="utf-8").read()
        for f in ("{ js }, f)", "keys, scope_file)", "lines, scope_map)", "{ js }, ctxfile)"):
            self.assertIn("M._write_atomic(" + f, src)
            self.assertNotIn("pcall(vim.fn.writefile, " + f, src)
        out = nvim_lua("local p = vim.fn.tempname()\nlocal ok = d._write_atomic({ 'a', 'b' }, p)\n"
                       "io.stdout:write(vim.json.encode({ ok = ok and true or false, l = vim.fn.readfile(p) }))")
        r = json.loads(out[out.index("{"):])
        self.assertTrue(r["ok"])
        self.assertEqual(r["l"], ["a", "b"])
        # the collector: past the deadline with no hit it reads on
        q = fmt.Query("NEEDLE_X", False)
        lib = fmt.Lib({"paths": []})
        c = fmt.Collector(lib, q, time.monotonic() - 1, 10 ** 6)
        lines = [b"/nonexistent/a.md\x01x\x011\x01unparsed\n" for i in range(3000)]  # (lines kept as nothing)
        lines.append(b"/nonexistent/a.md\x013001\x011\x01## NEEDLE_X\n")
        c.feed(lines)
        self.assertFalse(c.truncated)
        self.assertTrue(c.hits)
        old = fmt.HARD_EXTRA
        try:
            fmt.HARD_EXTRA = 0
            c = fmt.Collector(lib, q, time.monotonic() - 1, 10 ** 6)
            c.feed(lines)
            self.assertTrue(c.truncated)
        finally:
            fmt.HARD_EXTRA = old

    def test_no_break_spaces_are_spaces(self):
        """Pages keep U+00A0 / U+202F / U+2007 in prose: a typed space finds
        them, a typed no-break space finds a plain space (rg pattern, Lua
        mirror - PatternParity - and the list pickers' matching)."""
        import tempfile as _tf
        d = _tf.mkdtemp(dir=os.environ.get("TMPDIR"))
        f = os.path.join(d, "p.md")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("one foo\u00a0bar two\nthree foo bar four\nfive foo\u202fbar six\nseven foo\u2007bar\n")
        for qy, want in (("foo bar", 4), ("foo\u00a0bar", 4), ("foo\u202fbar", 4)):
            argv = fmt.rg_argv({}, qy, [f])
            out = subprocess.run(argv, capture_output=True, text=True).stdout
            self.assertEqual(len(out.splitlines()), want, (qy, out))
        shutil.rmtree(d, ignore_errors=True)
        rows = ["Foo\u00a0Bar guide  [x] a.md\tf\t/a.md\t1\t1", "Other  [x] b.md\tf\t/b.md\t1\t1"]
        self.assertTrue(fmt.rank_list(rows, "foo bar", "file")[0].startswith("Foo\u00a0Bar"))
        rows = ["Foo Bar guide  [x] a.md\tf\t/a.md\t1\t1"]
        self.assertTrue(fmt.rank_list(rows, "foo\u00a0bar", "file"))

    def test_is_translation_matches_the_formatter(self):
        paths = ["/x/docs/tutorial_one_liners_chinese.md", "/x/a/zh_CN/b.md", "/x/doc/intro.md",
                 "/x/translations/a.rst", "https://docs.x.org/ja/latest/a", "/x/docs/japanese_food.md"]
        out = nvim_lua("local r = {}\nfor _, p in ipairs(vim.json.decode(%s)) do r[#r + 1] = d._is_translation(p) end\n"
                       "io.stdout:write(vim.json.encode(r))" % json.dumps(json.dumps(paths)))
        got = json.loads(out[out.index("["):])
        self.assertEqual(got, [bool(fmt.TRANSLATION_RE.search(p)) for p in paths])

    def test_man_section_symbols_only_that_section(self):
        if not have_set(DATA, "man", "system", "man2"):
            self.skipTest("no rendered man pages")
        out = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
                       "local r = d._ranked_rows('sym', 'man2', '')\nlocal bad = {}\n"
                       "for _, x in ipairs(r) do local f = vim.split(x, '\\t', { plain = true })[4] or ''\n"
                       "  if not f:find('/man2/', 1, true) then bad[#bad + 1] = x:sub(1, 80) end end\n"
                       "io.stdout:write(vim.json.encode({ n = #r, bad = bad }))", timeout=600)
        r = json.loads(out[out.index("{"):])
        self.assertGreater(r["n"], 100)
        self.assertEqual([], r["bad"][:5])


class NoEscapesShown(unittest.TestCase):
    """Ruling 13: no markdown escape backslash is ever visible - grep rows,
    symbol / file rows, the page viewer's cursor line - while a backslash
    inside a code span (a C string, a regex) is the author's and stays; the
    search still finds either form."""

    def test_grep_row_text_and_labels(self):
        self.assertEqual(fmt.clean(r"### Command.\_\_init\_\_(self)"), "### Command.__init__(self)")
        self.assertEqual(fmt.unescape_md(r"a \| b `re\.x` \*c\*"), "a | b `re\\.x` *c*")
        h = fmt.Hit(kind="f", path="/x/p.md", lnum=3, col=1, text=r"Command.\_\_init\_\_ runs",
                    label=r"[gdb] Command.\_\_init\_\_", group="/x/p.md")
        disp = strip_ansi(fmt.row(h).split("\t")[0])
        self.assertNotIn("\\", disp)
        self.assertIn("Command.__init__", disp)

    def test_search_matches_either_form(self):
        q = fmt.Query("__init__", False)
        self.assertTrue(q.contains(r"Command.\_\_init\_\_"))
        self.assertTrue(q.contains("Command.__init__"))

    def test_list_rows_and_viewer(self):
        out = nvim_lua("io.stdout:write(d._unescape_md([[Command.\\_\\_init\\_\\_ `a\\.b` \\| x]]))")
        self.assertIn("Command.__init__ `a\\.b` | x", out)
        src = open(os.path.join(CONFIG, "lua", "config", "docs.lua"), encoding="utf-8").read()
        self.assertIn('"concealcursor", "nvc"', src)  # the cursor line hides escapes in normal and visual mode


class ListRanking(unittest.TestCase):
    """:DocsSymbol <set> and :DocsFile rank in docs_grep_fmt.rank_list (the
    live picker's command and the tests' helper): the name typed first."""

    @staticmethod
    def sym(name, rest="  (x:y)  [s] p"):
        return "%s\t%s\tf\t/p\t1\t1\t\t\t\t1" % (name, rest)

    @staticmethod
    def file(disp, path="/p/x.md"):
        return "%s\tf\t%s\t1\t1\t\t\t\t0\tl" % (disp, path)

    def names(self, rows, q, kind):
        return [r.split("\t")[0] for r in fmt.rank_list(rows, q, kind)]

    def test_exact_full_name_before_aliases_and_longer_names(self):
        rows = [self.sym("docker build", "  (docker:command)  [docker] docker buildx build"),
                self.sym("docker buildx b", "  (docker:command)  [docker] docker buildx build"),
                self.sym("docker buildx build")]
        self.assertEqual(self.names(rows, "docker buildx build", "sym")[0], "docker buildx build")

    def test_last_component_before_shallower_paths(self):
        rows = [self.sym("libafl::inputs::BytesInputConverter"), self.sym("libafl::inputs::BytesInputConverter::new"),
                self.sym("tuple_list_ex"), self.sym("libafl::inputs::bytes::BytesInput"),
                self.sym("libafl_bolts::bolts_prelude::tuple_list!")]
        self.assertEqual(self.names(rows, "BytesInput", "sym")[0], "libafl::inputs::bytes::BytesInput")
        self.assertEqual(self.names(rows, "tuple_list", "sym")[0], "libafl_bolts::bolts_prelude::tuple_list!")

    def test_case_typed_first(self):
        rows = [self.sym("libafl::mutators::Mutator"), self.sym("libafl::grammartec::mutator")]
        self.assertEqual(self.names(rows, "mutator", "sym")[0], "libafl::grammartec::mutator")
        self.assertEqual(self.names(rows, "Mutator", "sym")[0], "libafl::mutators::Mutator")

    def test_rust_bare_name_row_folds_into_its_path_row(self):
        """docsbuild indexes a rustdoc item under its path AND its bare name at
        the same page and line: the picker lists the item once, as its path,
        first; two items of one name: the shorter path first."""
        def r(name, kind, title, page):
            return "%s\t  (rust:%s)  [libafl-api] %s\tw\t%s\t1\t1\t\t\t\t1" % (name, kind, title, page)
        rows = [r("Emulator", "struct", "Struct libafl_qemu::emu::Emulator", "/w/emu"),
                r("Mutator", "struct", "Struct libafl::common::nautilus::grammartec::mutator::Mutator", "/w/gm"),
                r("Mutator", "trait", "Trait libafl::mutators::Mutator", "/w/m"),
                r("Mutator", "associatedtype", "Trait libafl::stages::mutational::MutationalStage", "/w/ms"),
                r("libafl::mutators::Mutator", "trait", "Trait libafl::mutators::Mutator  (also libafl::Mutator)", "/w/m"),
                r("libafl_qemu::emu::Emulator", "struct", "Struct libafl_qemu::emu::Emulator", "/w/emu"),
                r("libafl::common::nautilus::grammartec::mutator::Mutator", "struct",
                  "Struct libafl::common::nautilus::grammartec::mutator::Mutator", "/w/gm"),
                r("Emulator::fmt", "method", "Struct libafl_qemu::emu::Emulator", "/w/emu")]
        self.assertEqual(self.names(rows, "Emulator", "sym")[:2], ["libafl_qemu::emu::Emulator", "Emulator::fmt"])
        got = self.names(rows, "Mutator", "sym")
        self.assertEqual(got[:2], ["libafl::mutators::Mutator", "libafl::common::nautilus::grammartec::mutator::Mutator"])
        self.assertEqual(len(got), len(set(got)) + 0, got)
        # the path typed: the path row alone, as before
        self.assertEqual(self.names(rows, "libafl_qemu::emu::Emulator", "sym")[0], "libafl_qemu::emu::Emulator")

    def test_files_title_stem_man_and_web_paths(self):
        rows = [self.file("docker compose exec  [docker]  (/reference/cli/docker/compose/exec/)"),
                self.file("docker container exec  [docker]  (/reference/cli/docker/exec/)"),
                self.file("\u00b7 bash.dict  [aflpp v5.03c] dictionaries/bash.dict", "/a/bash.dict"),
                self.file("Bash FAQ  [bashguide]", "/b/faq.md"),
                self.file("bash(1) \u2014 GNU Bourne-Again SHell  [man system] bash.1", "/m/man1/bash.1.txt")]
        self.assertTrue(self.names(rows, "docker exec", "file")[0].startswith("docker container exec"))
        self.assertTrue(self.names(rows, "bash", "file")[0].startswith("bash(1)"))
        self.assertIsNone(fmt.rank_rows_auto(["Books", "AFL++"], "afl"))  # a menu: fzf ranks it

    def test_live_command_and_entry_point(self):
        """d._ranked_rows(kind, set, query) - the picker's own path - for the
        sets on disk."""
        if not have_set(DATA, "cmake"):
            self.skipTest("no cmake")
        out = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
                       "io.stdout:write(vim.json.encode({ s = d._ranked_rows('sym', 'cmake', 'CMAKE_BUILD_TYPE'),"
                       " f = d._ranked_rows('file', 'qemu', 'monitor') }))", timeout=600)
        r = json.loads(out[out.index("{"):])
        self.assertIn("(cmake:variable)", r["s"][0])
        if r["f"]:
            self.assertTrue(r["f"][0].startswith("QEMU Monitor"), r["f"][:2])


class AuditFixes(unittest.TestCase):
    """CMake, Docker, pydoc and viewer audits (2026-11-30)."""

    def test_term_that_only_begins_with_the_query_is_a_related_name(self):
        """Sphinx parameter lists ("- **true_set** (frozenset)" for `true`) rank
        as a heading of a longer name does (### true_set): after the exact
        definitions, not above claripy's `true`."""
        q = fmt.Query("true", {})
        self.assertEqual(fmt.classify(q, "- **true_set** ([*frozenset*](https://x))", "x")[0],
                         fmt.classify(q, "### true_set", "x")[0])
        self.assertEqual(fmt.classify(q, "- **true** (bool)", "x")[:2], (2, 0))
        # (a plural is the same word; a non-identifier query keeps the old grade)
        self.assertEqual(fmt.classify(fmt.Query("Emulator", {}), "- **Emulators** list", "x")[0], 2)
        self.assertEqual(fmt.classify(fmt.Query("-device", {}), "- **-device** x", "x")[0], 2)

    def test_link_destination_with_parentheses(self):
        t = ("- `void` [`launch`](#launch(ghidra.GhidraApplicationLayout,java.lang.String%5B%5D))"
             "`(GhidraApplicationLayout layout, String[] args)` \u2014 The entry point of 'analyzeHeadless.bat'.")
        self.assertEqual(fmt.clean(t), "- void launch(GhidraApplicationLayout layout, String[] args) \u2014 "
                         "The entry point of 'analyzeHeadless.bat'.")
        self.assertEqual(fmt.clean('see [x](a.md "title") now'), "see x now")

    def test_d6_cmake_variable_before_envvar(self):
        if not have_set(DATA, "cmake"):
            self.skipTest("no cmake")
        for q in ("CMAKE_BUILD_TYPE", "CMAKE_EXPORT_COMPILE_COMMANDS"):
            rows, _ = pipeline_rows(q, 'd._set_scope("cmake")')
            self.assertIn("(cmake:variable", rows[0], (q, rows[:2]))
        rows, opts = Triage().capture("d.symbols, 'cmake'")
        got = Triage.fzf_filter(rows, "CMAKE_BUILD_TYPE", opts)
        self.assertIn("(cmake:variable)", got[0])

    def test_d7_page_about_a_file(self):
        if not have_set(DATA, "cmake"):
            self.skipTest("no cmake")
        rows, _ = pipeline_rows("CMakePresets.json", 'd._set_scope("cmake")')
        self.assertTrue(any("cmake-presets(7)" in r for r in rows[:3]), rows[:3])

    def test_dotted_name_matches_other_separators(self):
        q = fmt.Query("ELF.got", False)
        self.assertTrue(q.contains("see ELF::got for the table"))
        self.assertTrue(q.contains("ELF.got"))
        self.assertFalse(q.contains("ELFxgot"))

    def test_words_anywhere_on_a_line_after_phrases(self):
        if not have_set(FROZEN, "angr-docs"):
            self.skipTest("no angr-docs")
        rows, _ = pipeline_rows("explore find avoid", 'd._set_scope("angr")')
        self.assertTrue(rows and "explore" in rows[0].lower(), rows[:2])

    def test_d2_overloads_keep_a_row_each(self):
        """One row per (name, page, line): gdb-python 18.1's 760 index rows are
        760 :DocsSymbol rows; the second gdb.Value.__init__ shows its line."""
        sym = os.path.join(FROZEN, "gdb-python-18.1", "symbols.tsv")
        if not os.path.exists(sym):
            self.skipTest("no gdb-python-18.1")
        want = sum(1 for l in open(sym, encoding="utf-8", errors="replace") if l.strip())
        out = nvim_lua("vim.opt.rtp:append(vim.fn.stdpath('data') .. '/lazy/fzf-lua')\n"
                       "local r = d._ranked_rows('sym', 'gdb-python', '')\nlocal n = 0\n"
                       "for _, x in ipairs(r) do if x:find('[gdb-python-18.1]', 1, true) then n = n + 1 end end\n"
                       "local v = d._ranked_rows('sym', 'gdb-python', 'gdb.Value.__init__')\n"
                       "io.stdout:write(vim.json.encode({ n = n, v = v }))", timeout=600)
        r = json.loads(out[out.index("{"):])
        self.assertEqual(r["n"], want)
        self.assertGreaterEqual(len(r["v"]), 2)
        self.assertNotEqual(r["v"][0].split("\t")[1], r["v"][1].split("\t")[1])
        # (the grep picker keeps overloads too: one row per name, page and line)
        self.assertIn('k = (h.path, h.lnum, re.split(r"::|\\.", h.sym)[-1] if h.sym else h.name)', open(fmt.__file__).read())

    def test_d13_background_warm_up(self):
        out = nvim_lua("io.stdout:write(type(d._warm))")
        self.assertIn("function", out)


class RankRules(unittest.TestCase):
    """The 2026-11-30 round-3 ranking rules, on small made-up pages."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.site = os.path.join(self.tmp, "data", "proj", "v2", "site")
        os.makedirs(self.site)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def page(self, name, text):
        p = os.path.join(self.site, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(text)
        return p

    def rows(self, query, files):
        pat, ml = fmt.literal_pattern(query)
        args = ["rg", "--line-number", "--column", "--no-heading", "--with-filename", "--field-match-separator", SEP,
                fmt.case_flag(query)] + (["--multiline"] if ml else []) + ["-e", pat, "--"] + files
        out = subprocess.run(args, capture_output=True, text=True).stdout
        return [strip_ansi(r[0]) for r in rank_rows(self.tmp, query, [ln.split(SEP, 3) for ln in out.splitlines()])]

    def test_code_span_line_is_no_fence(self):
        """"```x``` instead of ..." opening a line is a code span: the real
        fence after it still opens a block, so "# comment" in it is no heading."""
        a = self.page("a.md", "# A\n\n```x``` instead of y.\n\n```Python\n# enable USDT probe\nu = USDT(pid)\n```\n")
        b = self.page("b.md", "# B\n\n### 6. USDT probes\n\ntext\n")
        got = self.rows("USDT", [a, b])
        self.assertIn("USDT probes", got[0])

    def test_translation_after_main_docs(self):
        a = self.page("tutorial_chinese.md", "# T\n\n- args.filename\u7528\u6765\n")
        b = self.page("tutorial.md", "# T\n\nsee args.filename for the name.\n")
        got = self.rows("args.filename", [a, b])
        self.assertIn("tutorial.md", got[0])

    def test_trailing_paren_finds_the_reference_entry(self):
        a = self.page("lang.md", "# Lang\n\nside_effects({ printf(\"hi\") })\n")
        b = self.page("stdlib.md", "# Stdlib\n\n### printf\n\nPrints.\n")
        got = self.rows("printf(", [a, b])
        self.assertIn("### printf", got[0])

    def test_page_named_for_it_after_a_prefix(self):
        a = self.page("invocation.md", "# Invocation\n\n### -icount [shift=N]\n")
        b = self.page("tcg-icount.md", "# TCG Instruction Counting\n\nicount is the mode.\n")
        got = self.rows("icount", [a, b])
        self.assertIn("tcg-icount", got[0])

    def test_entry_that_points_elsewhere_and_best_line(self):
        """A list entry that only sends the reader to another page ranks after
        that page, and a page's row shows its best line, not its first."""
        a = self.page("ftrace.md", "# ftrace\n\n> uprobe_events:\n>\n> > Add probes. See [Uprobe-tracer](uprobetracer.md)\n")
        b = self.page("uprobetracer.md", "# Uprobe-tracer\n\nBuild with CONFIG_UPROBE_EVENTS=y.\n\n"
                      "Add probe points via /sys/kernel/tracing/uprobe_events and enable them.\n"
                      "Write to uprobe_events again.\n")
        got = self.rows("uprobe_events", [a, b])
        self.assertIn("uprobetracer", got[0])
        self.assertIn("probe points via", got[0])

    def test_parameter_in_a_signature_is_a_use(self):
        a = self.page("qom.md", "# QOM\n\n## bool qdev_realize(DeviceState *dev, Error **errp)\n")
        b = self.page("errors.md", "# Errors\n\n## Error **errp\n\nThe convention.\n")
        got = self.rows("Error **errp", [a, b])
        self.assertIn("errors.md", got[0])


MAN_CASES = [  # (query, the man page that must come first)
    ("epoll_wait", "epoll_wait(2)"), ("epoll_pwait", "epoll_wait(2)"), ("pthread_mutex_lock", "pthread_mutex_init(3)"),
    ("getaddrinfo", "getaddrinfo(3)"), ("io_uring_setup", "io_uring_setup(2)"), ("MAP_ANONYMOUS", "mmap(2)"),
    ("SO_REUSEPORT", "socket(7)"), ("O_CLOEXEC", "open(2)"), ("proc_pid_maps", "proc_pid_maps(5)"),
]


@unittest.skipUnless(os.path.exists(os.path.join(DATA, "man", "index.tsv")), "no pre-rendered man pages")
class ManPages(unittest.TestCase):
    """The Linux man pages: the page that documents a C name comes first in
    :DocsGrep!, its name finds it in :DocsFile (one row per page, alias pages
    folded in) and in :DocsSymbol."""

    @classmethod
    def setUpClass(cls):
        out = nvim_lua("local e = d._file_entries(nil)\nlocal man = {}\n"
                       "for _, x in ipairs(e) do if x:find('[man ', 1, true) then man[#man + 1] = x end end\n"
                       "io.stdout:write(vim.json.encode({ man = man, opts = d._list_fzf_opts('cat x', { ['--tiebreak'] = 'begin,chunk,length,index' }) }))",
                       timeout=600)
        r = json.loads(out[out.index("{"):])
        cls.man_rows, cls.opts = r["man"], r["opts"]

    def test_grep_whole_library_puts_the_man_page_first(self):
        bad = []
        for q, page in MAN_CASES:
            rows, _ = pipeline_rows(q)
            if not (rows and rows[0].startswith("[man system] " + page)):
                bad.append((q, rows[:2]))
        self.assertEqual([], bad)

    def test_a_page_is_named_by_its_file(self):
        """dlopen.3 is "dlopen(3) ... (also dlclose, dlmopen)", never named after
        the first name of its NAME line."""
        man3 = os.path.join(DATA, "man", "system", "man3")
        for stem in ("dlopen", "pthread_mutex_lock"):
            if not os.path.exists(os.path.join(man3, stem + ".3.txt")):
                continue
            rows, _ = pipeline_rows(stem)
            self.assertTrue(rows[0].startswith("[man system] %s(3)" % stem), (stem, rows[:2]))
            self.assertTrue(any(r.startswith(stem + "(3) ") for r in self.man_rows), stem)

    def test_linux_exact_then_linux_list_then_posix(self):
        """pthread_mutex_lock: the Linux page named so, else the Linux page whose
        NAME line lists it, and only after those the POSIX page (3posix)."""
        rows, _ = pipeline_rows("pthread_mutex_lock")
        pages = [r for r in rows if r.startswith("[man system] ")]
        posix = next((i for i, r in enumerate(pages) if "(3posix)" in r), None)
        linux = next((i for i, r in enumerate(pages) if "(3)" in r), None)
        self.assertIsNotNone(linux, pages[:3])
        if posix is not None:
            self.assertLess(linux, posix, pages[:4])
        self.assertTrue(rows[0].startswith("[man system] ") and "(3)" in rows[0], rows[:2])

    def test_docsfile_one_row_per_page(self):
        self.assertFalse([r for r in self.man_rows if r.endswith(".txt")][:3], "raw man file rows listed")
        self.assertEqual(len(self.man_rows), len(set(self.man_rows)))
        # an alias page (epoll_pwait.2, mmap64.3) is folded into the page it repeats
        # (an alias has a row of its own only in the "epoll_pwait(2) \u2192 epoll_wait(2)"
        # form, opening the page it repeats: never as a page of its own)
        self.assertFalse(any(r.startswith("epoll_pwait(2) ") and "\u2192" not in r.split("  [")[0] for r in self.man_rows),
                         "alias page listed apart")
        self.assertTrue(any(r.startswith("epoll_wait(2)") and "epoll_pwait" in r for r in self.man_rows))

    def test_docsfile_finds_the_page_by_name(self):
        args = ["fzf", "--filter"]
        extra = []
        for k, v in self.opts.items():
            extra += [k] if v is True else [k, str(v)]
        for q, page in MAN_CASES:
            if q.isupper() or q == "proc_pid_maps":
                continue  # (constants live inside a page; proc_pid_maps is a page name tested below)
            got = subprocess.run(args + [q] + extra, input="\n".join(self.man_rows), capture_output=True, text=True).stdout.splitlines()
            # (a name with a POSIX page of its own: that page, or the Linux page listing it)
            ok = got and (page in got[0] or got[0].startswith(q + "("))
            self.assertTrue(ok, (q, got[:2]))
        got = subprocess.run(args + ["proc_pid_maps"] + extra, input="\n".join(self.man_rows), capture_output=True, text=True).stdout.splitlines()
        self.assertTrue(got[0].startswith("proc_pid_maps(5)"), got[:2])

    def test_docssymbol_lists_the_name_first(self):
        out = nvim_lua("io.stdout:write(d._symbols_ctx())")
        ctx = out.strip().splitlines()[-1]
        for q, _ in MAN_CASES:
            if q.isupper():
                continue  # (tagged constants come with the man symbols index)
            r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "docs_grep_fmt.py"), "symbols", ctx, q],
                               capture_output=True, text=True, timeout=60)
            rows = [strip_ansi(l.split("\t")[0]) for l in r.stdout.splitlines()
                    if l.count("\t") >= 8 and l.split("\t")[1] in "fwrmyuz"]
            self.assertTrue(rows and rows[0].startswith(q + "  ("), (q, rows[:3]))


# ───────────────────────────── live tests ─────────────────────────────

def glob_one(*parts):
    import glob
    return glob.glob(os.path.join(*parts))


def have_set(*parts):
    return os.path.exists(os.path.join(*parts))


class Pane:
    """A fresh nvim in a tmux pane, with a server socket for state checks."""

    def __init__(self, name):
        self.name = name
        self.sock = os.path.join(tempfile.gettempdir(), "docs-picker-%s-%d.sock" % (name, os.getpid()))
        if os.path.exists(self.sock):
            os.unlink(self.sock)
        subprocess.run(["tmux", "kill-session", "-t", name], capture_output=True)
        subprocess.run(["tmux", "new-session", "-d", "-s", name, "-x", "320", "-y", "50",
                        "nvim --listen %s" % self.sock], check=True)
        self.wait(lambda s: os.path.exists(self.sock), 10)
        time.sleep(0.8)
        self.pid = int(subprocess.run(["tmux", "list-panes", "-t", name, "-F", "#{pane_pid}"],
                                      capture_output=True, text=True).stdout.split()[0])

    def close(self):
        subprocess.run(["tmux", "kill-session", "-t", self.name], capture_output=True)

    def keys(self, *k, literal=False):
        args = ["tmux", "send-keys", "-t", self.name]
        if literal:
            args.append("-l")
        subprocess.run(args + ["--"] + list(k), check=True)

    def type(self, text, delay=0.0):
        if delay:
            for c in text:
                self.keys(c, literal=True)
                time.sleep(delay)
        else:
            self.keys(text, literal=True)

    def cmd(self, c):
        self.keys("Escape")
        time.sleep(0.15)
        self.keys(":" + c, literal=True)
        self.keys("Enter")

    def screen(self):
        return subprocess.run(["tmux", "capture-pane", "-p", "-t", self.name], capture_output=True, text=True).stdout

    def expr(self, e):
        r = subprocess.run(["nvim", "--server", self.sock, "--remote-expr", e], capture_output=True, text=True, timeout=10)
        return r.stdout.strip()

    @staticmethod
    def wait(pred, timeout, step=0.02):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if pred(None):
                return time.monotonic() - t0
            time.sleep(step)
        return None

    def wait_screen(self, pred, timeout=5.0):
        got = {}

        def p(_):
            s = self.screen()
            got["s"] = s
            return pred(s)
        t = self.wait(p, timeout)
        return t, got.get("s", "")

    # ── reading the picker ──
    def counts(self, s=None):
        s = s or self.screen()
        m = re.search(r"(\d+)/(\d+)(?:\s*\((\d+)\))?\s*│", s)
        return (int(m.group(1)), int(m.group(2))) if m else None

    def rows(self, s=None):
        """The list rows of the picker (left pane), top first."""
        s = s or self.screen()
        out = []
        for ln in s.splitlines():
            m = re.match(r"^.*?│[▌ ]\s?(.*?)(?:··)?\s*│", ln)
            if m and ("▌" in ln.split("│")[1][:2] if len(ln.split("│")) > 1 else False):
                out.append(m.group(1).strip())
        return out

    def preview(self, s=None):
        s = s or self.screen()
        parts = []
        for ln in s.splitlines():
            cols = ln.split("│")
            if len(cols) >= 4:
                parts.append(cols[-2])
        return "\n".join(parts)

    def popup_visible(self):
        v = self.expr("pumvisible()")
        b = self.expr("luaeval('(package.loaded[\"blink.cmp\"] and require(\"blink.cmp\").is_visible()) and 1 or 0')")
        return v == "1" or b == "1"

    def descendants(self):
        out = subprocess.run(["ps", "-e", "-o", "pid=,ppid=,args="], capture_output=True, text=True).stdout
        kids, procs = {}, {}
        for ln in out.splitlines():
            p = ln.split(None, 2)
            if len(p) < 3:
                continue
            pid, ppid = int(p[0]), int(p[1])
            kids.setdefault(ppid, []).append(pid)
            procs[pid] = p[2]
        res, stack = [], [self.pid]
        while stack:
            x = stack.pop()
            for c in kids.get(x, []):
                res.append(procs[c])
                stack.append(c)
        return res


def timed(name, secs):
    TIMINGS.append((name, secs))
    if os.environ.get("DOCS_TIMINGS"):
        print("  %-55s %s" % (name, "%.0f ms" % (secs * 1000) if secs is not None else "TIMEOUT"), file=sys.stderr)


@unittest.skipUnless(shutil.which("tmux"), "needs tmux")
class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Pane("docs-search-test")

    @classmethod
    def tearDownClass(cls):
        cls.p.close()
        if TIMINGS:
            print("\nTimings (keystroke -> first row on screen):", file=sys.stderr)
            for n, t in TIMINGS:
                print("  %-55s %s" % (n, "%.0f ms" % (t * 1000) if t is not None else "TIMEOUT"), file=sys.stderr)

    def tearDown(self):
        self.p.keys("Escape")
        time.sleep(0.2)
        self.p.keys("Escape")
        time.sleep(0.1)

    # ── helpers ──
    def open_picker(self, command, prompt_re=r"> "):
        self.p.cmd(command)
        t, s = self.p.wait_screen(lambda s: re.search(r"│(Docs grep \(|Docs files \(|Docs symbols \(|Docs> )", s) is not None, 15)
        self.assertIsNotNone(t, "picker did not open for %s:\n%s" % (command, self.p.screen()))
        time.sleep(0.3)  # fzf reads keys once it has drawn; not part of the timing
        return t

    SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def prompt_line(self, s):
        for ln in s.splitlines():
            if re.search(r"│(Docs grep \(|Docs files \(|Docs symbols \(|Docs> )", ln):
                return ln
        return ""

    def query(self, text, name, bound, want=None, top=5, delay=0.0):
        """Type `text`, wait for the rows; assert they appear within `bound`
        seconds, and `want` (regex) is in the first `top` rows. The time is
        from the last keystroke to the first screen where the prompt shows
        the query, no search is running and the count is settled."""
        self.p.type(text, delay)
        t0 = time.monotonic()
        tail = text[-12:].strip()
        state = {"last": None, "since": None, "first": None}

        def ready(s):
            pl = self.prompt_line(s)
            if tail and tail not in pl:
                return False
            if any(c in pl for c in self.SPIN):
                return False
            c = self.p.counts(s)
            if c is None:
                # a long query hides fzf's counter: count the rows instead
                r = self.p.rows(s)
                if not r and "No match" not in s:
                    return False
                c = (len(r), len(r))
            now = time.monotonic()
            if c != state["last"]:
                state["last"], state["since"] = c, now
                return False
            if state["first"] is None:
                state["first"] = state["since"]
            return now - state["since"] >= 0.25
        t, s = self.p.wait_screen(ready, max(bound * 4, 6))
        first = (state["first"] - t0) if state["first"] else None
        timed(name, first)
        self.assertIsNotNone(t, "no settled rows for %r:\n%s" % (text, s))
        rows = self.p.rows(s)
        if want:
            self.assertTrue(any(re.search(want, r, re.I) for r in rows[:top]),
                            "%r not in the first %d rows for %r:\n%s" % (want, top, text, "\n".join(rows[:12])))
        self.assertLessEqual(first, bound, "%s took %.0f ms (bound %.0f ms)" % (name, first * 1000, bound * 1000))
        return rows, s

    def assert_not_filtered(self, s):
        c = self.p.counts(s)
        self.assertIsNotNone(c)
        self.assertEqual(c[0], c[1], "the live picker filtered its rows: %d/%d" % c)

    def assert_no_popup(self):
        self.assertFalse(self.p.popup_visible(), "a completion popup is visible over the picker")

    # ── :DocsGrep scoped, every kind of set ──
    def test_grep_qemu_qmp(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        self.open_picker("DocsGrep qemu")
        rows, s = self.query("qmp", "DocsGrep qemu 'qmp'", 1.0, r"QMP")
        self.assert_not_filtered(s)
        self.assert_no_popup()
        self.assertGreater(len(rows), 5)

    def test_grep_qemu_option_heading_first_and_opens(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        self.open_picker("DocsGrep qemu")
        rows, s = self.query("--enable-kvm", "DocsGrep qemu '--enable-kvm'", 1.0, r"(### -enable-kvm|-enable-kvm .*API index)", top=1)
        self.assertTrue(any("### -enable-kvm" in r for r in rows[:2]), rows[:3])
        self.p.keys("Down") if "API index" in rows[0] else None
        time.sleep(0.6)
        self.assertIn("-enable-kvm", self.p.preview(), "preview does not show the hit")
        self.p.keys("Enter")
        time.sleep(1.5)
        line = self.p.expr("getline('.')")
        self.assertIn("enable-kvm", line, "Enter did not land on the hit: %r" % line)
        self.assertIn("invocation", self.p.expr("expand('%:p')") + self.p.expr("get(b:, 'docs_title', '')").lower() + self.p.screen().lower())

    def test_grep_linux_kmalloc_api_first(self):
        if not have_set(DATA, "linux"):
            self.skipTest("linux not downloaded")
        self.open_picker("DocsGrep linux")
        rows, s = self.query("kmalloc", "DocsGrep linux 'kmalloc'", 1.0, r"kmalloc .*API index", top=1)
        self.assert_not_filtered(s)

    def test_grep_python_taskgroup(self):
        if not have_set(DATA, "python"):
            self.skipTest("python not downloaded")
        self.open_picker("DocsGrep python")
        rows, s = self.query("TaskGroup", "DocsGrep python 'TaskGroup'", 1.0, r"TaskGroup", top=2)
        self.assert_not_filtered(s)

    def test_grep_frozen_sets(self):
        for setname, q, want in (("rust-std", "or_insert_with", r"or_insert_with"),
                                 ("pwntools-docs", "remote", r"remote"),
                                 ("cppreference", "memory_order_acquire", r"memory_order")):
            if not have_set(FROZEN, setname):
                continue
            with self.subTest(set=setname):
                self.open_picker("DocsGrep " + setname)
                rows, s = self.query(q, "DocsGrep %s %r" % (setname, q), 1.5, want)
                self.assertTrue(all(r.startswith("[" + setname) or r.startswith("[") for r in rows))
                self.tearDown()

    def test_grep_key_resolves_to_frozen_set(self):
        if not have_set(FROZEN, "angr-docs"):
            self.skipTest("no angr-docs")
        self.open_picker("DocsGrep angr")
        rows, s = self.query("explore(", "DocsGrep angr 'explore('", 1.5, r"\[angr-docs\]", top=3)

    def test_grep_book_and_git_clone(self):
        cases = []
        if have_set(FROZEN, "maskray-linker"):
            cases.append(("maskray-linker", "local-dynamic", r"local.dynamic"))
        if have_set(DATA, "aflpp"):
            cases.append(("aflpp", "cmplog", r"cmplog"))
        if have_set(FROZEN, "books", "books-compilers", "elf-specification"):
            cases.append(("elf-specification", "SHT_SYMTAB", r"SHT_SYMTAB"))
        for setname, q, want in cases:
            with self.subTest(set=setname):
                self.open_picker("DocsGrep " + setname)
                self.query(q, "DocsGrep %s %r" % (setname, q), 1.5, want)
                self.tearDown()

    def test_grep_scoped_never_leaks(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        self.open_picker("DocsGrep qemu")
        rows, s = self.query("memory", "DocsGrep qemu 'memory'", 1.5)
        self.assertTrue(rows)
        for r in rows:
            self.assertTrue(r.startswith("[qemu"), "row from another set: %r" % r)

    # ── :DocsGrep! global ──
    def test_global_relocation(self):
        self.open_picker("DocsGrep!")
        self.query("R_X86_64_PC32", "DocsGrep! 'R_X86_64_PC32'", 2.0, r"R_X86_64_PC32")

    def test_global_lowercase_multiword_finds_capitalised_heading(self):
        if not have_set(FROZEN, "game-networking"):
            self.skipTest("no game-networking")
        self.open_picker("DocsGrep!")
        self.query("lag compensation", "DocsGrep! 'lag compensation'", 2.0, r"# Lag Compensation", top=2)

    def test_global_uppercase_is_case_sensitive(self):
        self.open_picker("DocsGrep!")
        rows, s = self.query("LAG COMPENSATION ZQX", "DocsGrep! upper (no hit)", 2.0)
        self.assertIn("No match", s)
        self.assertEqual(self.p.counts(s), (0, 0))

    def test_global_machinestate_lowercase(self):
        self.open_picker("DocsGrep!")
        self.query("machinestate", "DocsGrep! 'machinestate'", 2.0, r"MachineState")

    def test_made_up_identifier_says_no_match(self):
        self.open_picker("DocsGrep!")
        rows, s = self.query("qzxv_not_a_real_name_1234", "DocsGrep! made-up name", 2.0)
        self.assertEqual(rows, [])
        self.assertIn("No match", s)  # in the header: the counter stays honest
        self.assertEqual(self.p.counts(s), (0, 0))

    def test_scoped_miss_names_the_sets_that_have_it(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        self.open_picker("DocsGrep qemu")
        rows, s = self.query("lag compensation", "DocsGrep qemu 'lag compensation' (miss)", 2.5)
        self.assertIn("found in", s)

    def test_leader_fg_inside_a_page(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        self.open_picker("DocsGrep qemu")
        self.query("-enable-kvm", "DocsGrep qemu '-enable-kvm'", 1.0, r"enable-kvm")
        self.p.keys("Enter")
        time.sleep(1.5)
        self.p.keys("Escape")
        self.p.keys(" ", "f", "g")
        t, s = self.p.wait_screen(lambda s: "Docs grep (qemu" in s, 5)
        self.assertIsNotNone(t, "<leader>fg in a QEMU page did not open the scoped search:\n" + s)
        self.query("qmp_capabilities", "<leader>fg (qemu page) 'qmp_capabilities'", 1.0, r"qmp_capabilities")

    # ── literal-mode safety and regex mode ──
    def test_literal_mode_is_safe(self):
        for q in ("kmalloc(", "-device", "\"quoted", "a\\b", "x \u2014 y", "[a-z]+", "x" * 120):
            with self.subTest(q=q[:20]):
                self.open_picker("DocsGrep!")
                rows, s = self.query(q, "DocsGrep! literal %r" % q[:12], 3.0)
                self.assertFalse(any("regex parse error" in r for r in rows), rows[:3])
                self.tearDown()

    def test_300_char_query(self):
        self.open_picker("DocsGrep!")
        self.p.type("y" * 300)
        time.sleep(2.5)
        s = self.p.screen()
        self.assertIn("Docs grep", s)
        self.assertNotIn("Traceback", s)
        self.assertNotIn("docs search failed", s)

    def test_scope_independent_of_browsing(self):
        """Browsing one provider must not change another set's scope."""
        if not (have_set(FROZEN, "podman") and have_set(FROZEN, "glibc")):
            self.skipTest("needs podman and glibc")
        self.p.cmd("Docs glibc")
        time.sleep(1.5)
        self.p.keys("Escape")
        time.sleep(0.3)
        self.open_picker("DocsGrep podman")
        rows, s = self.query("PublishPort=", "DocsGrep podman 'PublishPort=' after :Docs glibc", 1.5, r"PublishPort")
        self.assertIn("Docs grep (podman,", self.prompt_line(s))

    def test_whitespace_only_query(self):
        self.open_picker("DocsGrep!")
        self.p.type("   ")
        time.sleep(1.0)
        s = self.p.screen()
        self.assertIn("Docs grep", s)
        self.assertNotIn("Traceback", s)

    def test_regex_mode_shows_invalid_regex_error(self):
        self.open_picker("DocsGrep!")
        self.p.keys("C-r")
        t, s = self.p.wait_screen(lambda s: "regex)>" in s, 5)
        self.assertIsNotNone(t)
        time.sleep(0.5)
        rows, s = self.query("foo(", "DocsGrep! regex 'foo(' (invalid)", 3.0)
        self.assertTrue("regex parse error" in s or "unclosed" in s, rows[:3])
        self.p.keys("C-r")  # back to literal for the other tests
        time.sleep(0.8)

    def test_toggle_all_sets(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        self.open_picker("DocsGrep qemu")
        self.query("qmp", "DocsGrep qemu 'qmp' (before ctrl-a)", 1.0)
        self.p.keys("C-a")
        t, s = self.p.wait_screen(lambda s: "Docs grep (all" in s, 5)
        self.assertIsNotNone(t, "ctrl-a did not widen the search:\n" + s)
        self.p.keys("C-a")
        time.sleep(0.5)

    # ── keystrokes: never blocks, stale searches die ──
    def test_fast_typing_and_no_orphans(self):
        self.open_picker("DocsGrep!")
        t0 = time.monotonic()
        self.p.type("allocation", delay=0.03)
        # the editor answers while searches run
        e0 = time.monotonic()
        self.assertEqual(self.p.expr("1+1"), "2")
        self.assertLess(time.monotonic() - e0, 1.0, "the editor blocked while typing")
        rows, s = self.query("", "DocsGrep! 'allocation' typed at 30 ms/char", 3.0)
        self.assertTrue(any("alloc" in r.lower() for r in rows[:5]), rows[:5])
        self.p.keys("Escape")
        time.sleep(1.5)
        self.p.keys("Escape")
        time.sleep(0.5)
        # (fzf itself may stay, hidden for resume; nothing may still search)
        left = [a for a in self.p.descendants() if a.startswith("python3") or a.startswith("rg ")]
        self.assertEqual(left, [], "processes left after closing the picker: %s" % left)

    # ── :DocsFile ──
    def test_docsfile_global(self):
        t = self.open_picker("DocsFile!")
        timed(":DocsFile! (global) open", t)
        rows, s = self.query("Platform Devices and Drivers", "DocsFile! 'Platform Devices and Drivers'", 1.5,
                             r"^Platform Devices and Drivers", top=3)
        self.assert_no_popup()

    def test_docsfile_scoped(self):
        for setname, q, want in (("linux", "Platform Devices and Drivers", r"platform\.md"),
                                 ("qemu", "invocation", r"Invocation"),
                                 ("pwntools-docs", "tubes", r"tubes"),
                                 ("osdev", "Linker Scripts", r"Linker Scripts  \[osdev\]")):
            if not (have_set(DATA, setname) or have_set(FROZEN, setname)):
                continue
            with self.subTest(set=setname):
                t = self.open_picker("DocsFile " + setname)
                timed(":DocsFile %s open" % setname, t)
                self.query(q, "DocsFile %s %r" % (setname, q), 1.5, want, top=3)
                self.tearDown()

    def test_docsfile_unknown_set_is_an_error(self):
        self.p.cmd("DocsFile nosuchset_xyz")
        time.sleep(0.6)
        self.assertIn("no doc set called", self.p.screen())

    # ── :DocsSymbol ──
    def test_docssymbol_exact_first(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        t = self.open_picker("DocsSymbol qemu")
        timed(":DocsSymbol qemu open", t)
        rows, s = self.query("qmp", "DocsSymbol qemu 'qmp'", 1.0)
        self.assertTrue(rows[0].lower().startswith("qmp"), rows[:5])

    def test_docssymbol_global(self):
        t = self.open_picker("DocsSymbol")
        timed(":DocsSymbol (global) open", t)
        rows, s = self.query("kmalloc", "DocsSymbol 'kmalloc'", 1.5)
        self.assertTrue(rows[0].startswith("kmalloc"), rows[:5])

    # ── the :Docs menu and its pickers ──
    def test_root_menu_exact_first(self):
        for q, want in (("qemu", r"^QEMU"), ("aflpp", r"AFL\+\+"), ("kernel", r"Linux Kernel")):
            with self.subTest(q=q):
                self.open_picker("Docs")
                rows, s = self.query(q, "Docs menu %r" % q, 1.0, want, top=1)
                self.assert_no_popup()
                self.tearDown()


@unittest.skipUnless(shutil.which("tmux") and os.environ.get("DOCS_SOAK"), "set DOCS_SOAK=1 (300 search/open/close cycles, ~10 min)")
class Soak(unittest.TestCase):
    """300 search -> Enter -> close cycles in ONE nvim: Enter must still open
    the page at the end (the books simulation saw it stop after ~105)."""

    def test_300_cycles(self):
        if not have_set(DATA, "qemu"):
            self.skipTest("qemu not downloaded")
        p = Pane("docs-soak-test")
        try:
            qs = ["qmp", "migration", "-enable-kvm", "qom", "virtio"]
            for i in range(300):
                q = qs[i % len(qs)]
                p.cmd("DocsGrep qemu")
                t, s = p.wait_screen(lambda s: "Docs grep (qemu" in s, 6)
                self.assertIsNotNone(t, "cycle %d: picker did not open" % i)
                time.sleep(0.25)
                p.type(q)
                t, s = p.wait_screen(lambda s: "▌ [qemu" in s and q in s, 6)
                self.assertIsNotNone(t, "cycle %d: no rows" % i)
                time.sleep(0.2)
                before = p.expr("bufnr('%')")
                p.keys("Enter")
                ok = Pane.wait(lambda _: p.expr("get(b:, 'docs_dir', '')") != "" and p.expr("bufnr('%')") != before, 6)
                self.assertIsNotNone(ok, "cycle %d: Enter did not open the page" % i)
                p.keys("q")
                time.sleep(0.2)
        finally:
            p.close()


if __name__ == "__main__":
    unittest.main()
