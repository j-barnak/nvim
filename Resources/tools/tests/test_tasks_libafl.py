"""Task-simulation regression tests: LibAFL / AFL++ / fuzzing lookups.

Each lookup is one a fuzzer developer makes while building a LibAFL fuzzer
(in-process, QEMU, forkserver, frida/nyx), writing custom components, or
reading the background material. They go through the REAL code paths of
lua/config/docs.lua, in one headless nvim per test class:

  grep   require("config.docs")._grep_pipeline(query, _set_scope(set) [, {regex}])
         run through sh: the ranked rows the live :DocsGrep picker lists
  file   _file_entries(_set_scope(set)), filtered by `fzf --filter` with the
         picker's own options (M._list_fzf_opts)
  sym    M.symbols(set) with fzf_exec stubbed, filtered with its options
         (M._SYMBOL_FZF); the whole library through the live symbol search
  root   the :Docs root menu (M.open) / Books menu entries, fzf-filtered
  view   M._clean_markdown(lines, dir), the viewer's mdBook include expansion

Presence tests must pass now. Ranking / missing-content tests are
expectedFailure with a message naming the fix; they turn green (and then
fail as "unexpected success", which is the signal to drop the marker) when
the search agent's ranking, the LibAFL API symbol set, or the viewer fix
lands. A set that is not downloaded skips cleanly.

Report: scratchpad/reports/tasksim_libafl.md.
"""
import json
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
DATA = os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources", "docs")
LIBAFL = os.path.join(DATA, "libafl", "0.16.1")
AFLPP = os.path.join(DATA, "aflpp")

LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local captured
fz.fzf_exec = function(entries) captured = entries end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local home = vim.env.HOME
local shamap = {}
for _, f in ipairs(vim.fn.glob(home .. "/.config/nvim/Resources/docs/*/index.tsv", false, true)) do
  local set = f:match("docs/([^/]+)/index.tsv$")
  for _, ln in ipairs(vim.fn.readfile(f)) do
    local t, u = ln:match("^([^\t]*)\t([^\t]+)")
    if u then shamap[vim.fn.sha256(u)] = "W[" .. set .. "] " .. vim.trim(t) end
  end
end
local function label(p)
  local sha = p:match("%.webcache/(%x+)%.txt$")
  if sha and shamap[sha] then return shamap[sha] end
  return p
end
-- fzf --filter with the options the real picker gives that list
local function fzf_filter(lines, q, opts)
  -- (symbol / file rows: the list pickers' own ranking, docs_grep_fmt.rank_list)
  local ranked = d._rank_rows and d._rank_rows(lines, q)
  if ranked then return ranked end
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local args = {}
  for k, v in pairs(opts or d._list_fzf_opts(lines, {})) do
    if v == true then args[#args + 1] = k elseif v ~= false then args[#args + 1] = k .. "=" .. vim.fn.shellescape(tostring(v)) end
  end
  local r = vim.fn.systemlist({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. " " .. table.concat(args, " ") .. " < " .. tmp })
  os.remove(tmp)
  return r
end
-- the ranked rows of a formatter command (display, kind, path, lnum, ...)
local function ranked(cmd)
  local out = {}
  for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. cmd })) do
    local f = vim.split(r, "\t", { plain = true })
    if f[2] and f[2]:match("^[fwrmyuz]$") then
      out[#out + 1] = label(f[3]) .. ":" .. f[4] .. ":" .. (f[8] or "") .. "  " .. (f[1]:gsub("\27%[[%d;]*m", ""))
    end
  end
  return out
end
local res, fcache, scache, roots = {}, {}, {}, nil
for _, q in ipairs(req) do
  local scope = (q.set ~= "" and q.set ~= "*") and (d._set_scope_arg or d._set_scope)(q.set) or nil
  local list = {}
  if q.kind == "grep" or q.kind == "rgx" then
    -- the ranked rows the live picker lists (M._grep_pipeline)
    list = ranked(d._grep_pipeline(q.query, scope, q.kind == "rgx" and { regex = true } or nil))
  elseif q.kind == "file" then
    local key = scope or "*"
    if not fcache[key] then fcache[key] = d._file_entries(scope) end
    list = fzf_filter(fcache[key], q.query, d._list_fzf_opts(fcache[key], { ["--tiebreak"] = "begin,chunk,length,index" }))
  elseif q.kind == "sym" then
    if q.set == "" or q.set == "*" then
      -- the whole library: the live symbol search (M._symbols_live_cmd)
      local cmd = d._symbols_live_cmd():gsub("<query>", function() return vim.fn.shellescape(q.query) end)
      list = ranked(cmd)
    else
      local key = q.set
      if not scache[key] then
        captured = nil
        pcall(d.symbols, q.set)
        scache[key] = type(captured) == "table" and captured
          or (type(captured) == "string" and vim.fn.systemlist({ "sh", "-c", captured })) or {}
      end
      list = #scache[key] > 0 and vim.tbl_map(function(r) return (r:gsub("\t.*$", "")) end,
        fzf_filter(scache[key], q.query, d._list_fzf_opts({ "a" }, d._SYMBOL_FZF))) or {}
    end
  elseif q.kind == "root" then
    if not roots then
      captured = nil; d.open()
      -- (a root row shows the entry's name, then its key and search words
      -- dimmed: the name is what these tests compare)
      roots = vim.tbl_map(function(r) return (r:gsub("\27%[[%d;]*m", "")) end, captured or {})
    end
    list = vim.tbl_map(function(r) return (r:gsub("%s%s+.*$", "")) end, fzf_filter(roots, q.query))
  elseif q.kind == "raw" or q.kind == "rawrgx" then
    -- the command's raw output (stderr is merged by _grep_cmd's 2>&1) and
    -- its wall time, as the last row "MS:<n>"
    local cmd = d._grep_cmd(q.query, scope, q.kind == "rawrgx" and { regex = true } or nil)
    local t0 = vim.uv.hrtime()
    list = vim.fn.systemlist({ "sh", "-c", "timeout 60 " .. cmd .. " | head -n 50000" })
    list[#list + 1] = "MS:" .. math.floor((vim.uv.hrtime() - t0) / 1e6)
  elseif q.kind == "view" then
    list = d._clean_markdown(vim.fn.readfile(q.query), vim.fs.dirname(q.query))
  end
  res[q.id] = list
end
vim.fn.writefile({ vim.json.encode(res) }, arg[2])
''')


def _run(queries):
    tmp = tempfile.mkdtemp(prefix="tasks-libafl-")
    try:
        lua = os.path.join(tmp, "q.lua")
        inp = os.path.join(tmp, "in.json")
        out = os.path.join(tmp, "out.json")
        with open(lua, "w") as fh:
            fh.write(LUA)
        with open(inp, "w") as fh:
            json.dump([dict(id=k, **v) for k, v in queries.items()], fh)
        subprocess.run(["nvim", "--headless", "-l", lua, inp, out],
                       cwd=CONFIG, capture_output=True, timeout=900)
        with open(out) as fh:
            return json.load(fh)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _need(*paths):
    for p in paths:
        if not os.path.exists(p):
            raise unittest.SkipTest("not downloaded: " + p)
    for tool in ("nvim", "rg", "fzf"):
        if not shutil.which(tool):
            raise unittest.SkipTest(tool + " missing")


def Q(kind, set_, query):
    return {"kind": kind, "set": set_, "query": query}


QUERIES = {
    # T1 in-process fuzzer
    "inproc": Q("grep", "libafl", "InProcessExecutor"),
    "forksrv": Q("grep", "libafl", "ForkserverExecutor"),
    "launcher": Q("grep", "libafl", "Launcher"),
    "llmp": Q("grep", "libafl", "LLMP"),
    "stdsched": Q("grep", "libafl", "StdScheduledMutator"),
    "havocsched": Q("grep", "libafl", "HavocScheduledMutator"),
    "havoc_mut": Q("grep", "libafl", "havoc_mutations"),
    "simplemon": Q("grep", "libafl", "SimpleMonitor"),
    "timeobs": Q("grep", "libafl", "TimeObserver"),
    "maxmap": Q("grep", "libafl", "MaxMapFeedback"),
    "harness": Q("grep", "libafl", "harness"),
    "f_baby": Q("file", "libafl", "baby"),
    "f_spawn": Q("file", "libafl", "spawn"),
    "f_launcher": Q("file", "libafl", "launcher"),
    "f_llmp": Q("file", "libafl", "llmp"),
    "f_qemu": Q("file", "libafl", "qemu"),
    "s_inproc": Q("sym", "", "InProcessExecutor"),
    "s_sched": Q("sym", "", "HavocScheduledMutator"),
    "s_mutator": Q("sym", "", "Mutator"),
    "s_libafl": Q("sym", "libafl", "Executor"),
    "f101_inproc": Q("grep", "fuzzing-101-libafl", "InProcessExecutor"),
    # T2 qemu
    "qemuexec": Q("grep", "libafl", "QemuExecutor"),
    "edgemod": Q("grep", "libafl", "EdgeCoverageModule"),
    "f101_qemu": Q("grep", "fuzzing-101-libafl", "QemuExecutor"),
    "qemu_plugin": Q("grep", "qemu", "qemu_plugin_register_vcpu_tb_exec_cb"),
    # T3 AFL++
    "mapsize": Q("grep", "aflpp", "AFL_MAP_SIZE"),
    "afl_loop": Q("grep", "aflpp", "__AFL_LOOP"),
    "cmplog": Q("grep", "aflpp", "cmplog"),
    "f_cmplog": Q("file", "aflpp", "cmplog"),
    "f_persist": Q("file", "aflpp", "persistent"),
    "custom_fuzz": Q("grep", "aflpp", "afl_custom_fuzz"),
    "uth_fork": Q("grep", "afl-under-the-hood", "forkserver"),
    # T4 frida / nyx / kafl
    "f_frida": Q("file", "libafl", "frida"),
    "nyxexec": Q("grep", "libafl", "NyxExecutor"),
    "kafl_hc": Q("grep", "kafl-docs", "hypercall"),
    # T5 custom components
    "is_int": Q("grep", "libafl", "is_interesting"),
    "serdeany": Q("grep", "libafl", "SerdeAny"),
    "f_meta": Q("file", "libafl", "metadata"),
    # T6 sancov / libfuzzer / concolic
    "pcguard_lib": Q("grep", "libafl", "trace-pc-guard"),
    "pcguard_llvm": Q("grep", "llvm", "trace-pc-guard"),
    "pcguard_all": Q("grep", "*", "trace-pc-guard"),
    "f_libfuzzer": Q("file", "libafl", "libfuzzer"),
    "fb_concolic": Q("grep", "fuzzingbook", "concolic"),
    # T7 perf / triage
    "afltmin": Q("grep", "aflpp", "afl-tmin"),
    "crash_exit": Q("grep", "aflpp", "AFL_CRASH_EXITCODE"),
    "f_statsd": Q("file", "libafl", "statsd"),
    # T8 reading
    "f101_tcpdump": Q("file", "fuzzing-101-libafl", "tcpdump"),
    "fb_greybox": Q("file", "fuzzingbook", "greybox"),
    "art_cmplog": Q("grep", "aflpp-articles", "CmpLog"),
    "all_fuzzing101": Q("file", "*", "fuzzing 101"),
    # root menu
    "r_libafl": Q("root", "", "libafl"),
    "r_afl": Q("root", "", "afl"),
    "r_aflpp": Q("root", "", "aflpp"),
    "r_fuzz": Q("root", "", "fuzz"),
    "r_frida": Q("root", "", "frida"),
    "r_kafl": Q("root", "", "kafl"),
    # viewer
    "v_baby": Q("view", "", os.path.join(LIBAFL, "docs/src/baby_fuzzer/baby_fuzzer.md")),
}


def has(lines, needle):
    return any(needle in l for l in lines)


def pos(lines, needle):
    for i, l in enumerate(lines):
        if needle in l:
            return i + 1
    return 0


class TasksLibAFL(unittest.TestCase):
    R = None

    @classmethod
    def setUpClass(cls):
        _need(LIBAFL, AFLPP, os.path.join(FROZEN, "fuzzing-101-libafl"))
        cls.R = _run(QUERIES)

    def r(self, key):
        return self.R.get(key, [])

    # ── presence: must work today ─────────────────────────────────────────
    def test_t1_inprocess_executor_page(self):
        self.assertTrue(has(self.r("inproc"), "core_concepts/executor.md"))

    def test_t1_launcher_spawn_instances(self):
        self.assertTrue(has(self.r("launcher"), "message_passing/spawn_instances.md"))

    def test_t1_llmp_message_passing(self):
        self.assertTrue(has(self.r("llmp"), "message_passing/message_passing.md"))

    def test_t1_rename_note_in_migration(self):
        # StdScheduledMutator was renamed in 0.15; the rename note must be findable
        self.assertTrue(has(self.r("stdsched"), "MIGRATION.md"))
        self.assertTrue(has(self.r("havocsched"), "MIGRATION.md"))

    def test_t1_file_picker_book_pages(self):
        self.assertTrue(has(self.r("f_baby")[:3], "baby_fuzzer/baby_fuzzer.md"))
        self.assertEqual(pos(self.r("f_spawn"), "spawn_instances.md"), 1)

    def test_t1_articles_inprocess(self):
        self.assertTrue(has(self.r("f101_inproc"), "W[fuzzing-101-libafl] Part I"))

    def test_t3_forkserver_executor(self):
        self.assertTrue(has(self.r("forksrv"), "core_concepts/executor.md"))

    def test_t2_qemu_articles_and_plugin_api(self):
        self.assertTrue(has(self.r("f101_qemu"), "QEMU Mode"))
        self.assertTrue(has(self.r("qemu_plugin"), "tcg-plugins"))

    def test_t3_aflpp_env_persistent_cmplog_custom(self):
        self.assertTrue(has(self.r("mapsize"), "docs/env_variables.md"))
        self.assertTrue(has(self.r("afl_loop"), "README.persistent_mode.md"))
        self.assertTrue(has(self.r("cmplog"), "README.cmplog.md"))
        self.assertTrue(has(self.r("custom_fuzz"), "docs/custom_mutators.md"))
        self.assertTrue(has(self.r("uth_fork"), "Forkserver"))

    def test_t4_frida_nyx_kafl(self):
        self.assertEqual(pos(self.r("f_frida"), "advanced_features/frida.md"), 1)
        self.assertTrue(has(self.r("nyxexec"), "advanced_features/nyx.md"))
        self.assertTrue(has(self.r("kafl_hc"), "W[kafl-docs]"))

    def test_t5_feedback_metadata(self):
        self.assertTrue(has(self.r("is_int"), "core_concepts/feedback.md"))
        self.assertTrue(has(self.r("serdeany"), "design/metadata.md"))
        self.assertEqual(pos(self.r("f_meta"), "design/metadata.md"), 1)

    def test_t6_sancov_libfuzzer_concolic(self):
        self.assertTrue(has(self.r("pcguard_lib"), "getting_started/crates.md"))
        self.assertTrue(has(self.r("f_libfuzzer"), "libafl_libfuzzer/README.md"))
        self.assertTrue(has(self.r("fb_concolic"), "W[fuzzingbook]"))

    def test_t7_triage(self):
        self.assertTrue(has(self.r("afltmin"), "fuzzing_in_depth.md"))
        self.assertTrue(has(self.r("crash_exit"), "env_variables.md"))
        self.assertTrue(has(self.r("f_statsd")[:3], "statsd_monitor.md"))

    def test_t8_reading(self):
        self.assertEqual(pos(self.r("f101_tcpdump"), "Part III"), 1)
        self.assertEqual(pos(self.r("fb_greybox"), "Greybox Fuzzing"), 1)
        self.assertTrue(has(self.r("all_fuzzing101"), "fuzzing-101-libafl"))

    def test_root_menu_names(self):
        self.assertEqual(self.r("r_libafl")[:1], ["LibAFL"])
        self.assertEqual(self.r("r_afl")[:1], ["AFL++"])

    # ── missing content / index gaps (expected to fail until fixed) ───────
    @unittest.expectedFailure
    def test_gap_book_listing_code_searchable(self):
        """The baby-fuzzer chapter SHOWS havoc_mutations / HavocScheduledMutator /
        SimpleMonitor (expanded {{#rustdoc_include}} of docs/listings/*.rs), but
        :DocsGrep excludes .rs, so the page is unfindable by them. Fix (search):
        search docs/listings with the book, or index the expanded page."""
        self.assertTrue(has(self.r("havoc_mut"), "baby_fuzzer.md"))
        self.assertTrue(has(self.r("simplemon"), "baby_fuzzer.md"))
        self.assertTrue(has(self.r("havocsched"), "baby_fuzzer.md"))

    def test_gap_libafl_api_symbols(self):
        """No LibAFL API reference: :DocsSymbol has no libafl/libafl_bolts/
        libafl_targets/libafl_qemu/libafl_cc items. Fix (new content): freeze
        docs.rs rustdoc for those crates at the version on disk (0.16.1) like
        rust-std (symbols=rustdoc)."""
        self.assertTrue(has(self.r("s_inproc"), "InProcessExecutor"))
        self.assertTrue(has(self.r("s_sched"), "HavocScheduledMutator"))
        self.assertTrue(self.r("s_libafl"), ":DocsSymbol libafl: no symbol index")

    def test_gap_api_types_not_in_prose(self):
        """TimeObserver / QemuExecutor / EdgeCoverageModule appear in no LibAFL
        prose doc; only the API reference (docs.rs) documents them."""
        self.assertTrue(self.r("timeobs"))
        self.assertTrue(self.r("qemuexec"))
        self.assertTrue(self.r("edgemod"))

    def test_gap_clang_sanitizercoverage(self):
        """clang/docs/SanitizerCoverage.md is in the llvm clone but the llvm scope
        (and :DocsGrep!) searches only the built llvm/docs site."""
        self.assertTrue(has(self.r("pcguard_llvm"), "SanitizerCoverage"))
        self.assertTrue(has(self.r("pcguard_all"), "SanitizerCoverage.md"))

    # ── search behaviour (expected to fail until ranking/filters land) ───
    def test_rank_inprocess_heading_first(self):
        """executor.md has '## InProcessExecutor'; it was hit 8, after
        frida.md / migration-0.12.md / baby_fuzzer.md mentions. Now the API
        index row (libafl-api, the ranking's tier 1) leads and the book's
        heading follows it."""
        self.assertLessEqual(pos(self.r("inproc"), "core_concepts/executor.md"), 2)

    def test_rank_llmp_book_page_top3(self):
        self.assertLessEqual(pos(self.r("llmp"), "message_passing/message_passing.md") or 99, 3)

    def test_rank_cmplog_readme_top3(self):
        self.assertLessEqual(pos(self.r("cmplog"), "README.cmplog.md") or 99, 3)

    def test_no_cargo_toml_noise(self):
        """Cargo.toml feature comments (and gramatron grammar JSON) are not docs."""
        for key in ("harness", "llmp", "maxmap"):
            self.assertFalse(has(self.r(key), "Cargo.toml"), key)

    @unittest.expectedFailure
    def test_file_picker_docs_before_source(self):
        """:DocsFile lists .rs/.c sources with the docs; a doc file should win."""
        self.assertLessEqual(pos(self.r("f_cmplog"), "README.cmplog.md") or 99, 3)
        self.assertLessEqual(pos(self.r("f_persist"), "README.persistent_mode.md") or 99, 3)
        self.assertLessEqual(pos(self.r("f_qemu"), "crates/libafl_qemu/README.md") or 99, 3)
        self.assertLessEqual(pos(self.r("f_llmp"), "message_passing/message_passing.md") or 99, 3)

    def test_smart_case_camel_query(self):
        """'CmpLog' (as the LibAFL docs write it) misses the appsec.guide page that
        writes 'cmplog'/'CMPLOG': smart-case turns a CamelCase query case-sensitive."""
        self.assertTrue(has(self.r("art_cmplog"), "W[aflpp-articles]"))

    def test_symbols_substring_first(self):
        """:DocsSymbol 'Mutator' ranks IoSliceMut::align_to / unique_lock<Mutex>
        (scattered subsequence) first; a substring match should come first."""
        top = self.r("s_mutator")[:5]
        self.assertTrue(top and all("Mutator" in l for l in top), top)

    @unittest.expectedFailure
    def test_root_menu_keys_and_fuzz(self):
        """Root menu matches display names only: 'aflpp' (the key) does not find
        AFL++ (eBPF ABI reference instead), 'fuzz' lists neither LibAFL nor AFL++
        nor the fuzzing Books, 'frida'/'kafl' put junk 2nd (Cilium, Docker)."""
        self.assertEqual(self.r("r_aflpp")[:1], ["AFL++"])
        self.assertTrue(has(self.r("r_fuzz"), "LibAFL"))
        self.assertTrue(has(self.r("r_fuzz"), "AFL++"))
        self.assertEqual(len(self.r("r_frida")), 1, self.r("r_frida"))
        self.assertEqual(len(self.r("r_kafl")), 1, self.r("r_kafl"))

    # ── viewer ────────────────────────────────────────────────────────────
    def test_view_rustdoc_include_anchor(self):
        """LibAFL listings mark anchors as '/* ANCHOR: use */'; include_select
        only accepts 'ANCHOR: use' at end of line, so every anchored include
        falls back to the whole file: baby_fuzzer.md renders as ~1600 lines
        with the ANCHOR comments visible."""
        lines = self.r("v_baby")
        self.assertFalse(has(lines, "ANCHOR:"))
        self.assertLess(len(lines), 700)


# ── negative cases and speed (owner requirement) ─────────────────────────
LONG = ("LibAFL InProcessExecutor harness " * 10)[:300]
NEG = {
    "none": Q("raw", "libafl", "Zq9xFrobnicateLibAFLNope"),
    "none_all": Q("raw", "*", "Zq9xFrobnicateLibAFLNope"),
    "leak_aflpp_in_libafl": Q("raw", "libafl", "__AFL_LOOP"),
    "leak_aflpp_all": Q("raw", "*", "__AFL_LOOP"),
    "leak_libafl_in_aflpp": Q("raw", "aflpp", "HavocScheduledMutator"),
    "leak_libafl_all": Q("raw", "*", "HavocScheduledMutator"),
    "meta_parens": Q("raw", "libafl", ".cores(&Cores"),
    "meta_dash": Q("raw", "libafl", "-fsanitize=fuzzer"),
    "meta_quote": Q("raw", "libafl", '"low level message passing"'),
    "meta_squote": Q("raw", "libafl", "it's"),
    "meta_backslash": Q("raw", "libafl", "\\x00"),
    "meta_star": Q("raw", "libafl", "*mut u8"),
    "unicode": Q("raw", "fuzzing-101-libafl", "Fuzzing — ünïcode ✓"),
    "long": Q("raw", "libafl", LONG),
    "blank": Q("raw", "libafl", "   "),
    "bad_regex": Q("rawrgx", "libafl", "Executor(unclosed"),
    "good_regex": Q("rawrgx", "libafl", "Inprocess|InProcessExecutor::new"),
    "lower_heading": Q("raw", "libafl", "a simple libafl fuzzer"),
    "upper_case_sens": Q("raw", "libafl", "LLMP"),
    "f_none": Q("file", "libafl", "zzqqxxvv"),
    "f_other_set": Q("file", "libafl", "env_variables"),
    "s_none": Q("sym", "libafl", "zzqqxxvv"),
    "line_check": Q("raw", "libafl", "NyxExecutor"),
    "t_scoped_warm": Q("raw", "libafl", "Launcher"),
    "t_scoped": Q("raw", "libafl", "InProcessExecutor"),
    "t_aflpp": Q("raw", "aflpp", "AFL_MAP_SIZE"),
    "t_all": Q("raw", "*", "InProcessExecutor"),
}


def rows(lines):
    """Result rows (path:line:col:text), without the timing row."""
    return [l for l in lines if not l.startswith("MS:")]


def ms(lines):
    for l in lines:
        if l.startswith("MS:"):
            return int(l[3:])
    return None


def hits(lines):
    return [l for l in rows(lines) if l.count(":") >= 3 and l.startswith("/")]


class TasksLibAFLNegative(unittest.TestCase):
    R = None

    @classmethod
    def setUpClass(cls):
        _need(LIBAFL, AFLPP, os.path.join(FROZEN, "fuzzing-101-libafl"))
        cls.R = _run(NEG)

    def r(self, key):
        return self.R.get(key, [])

    def assertClean(self, key):
        """No rg error/usage text in the merged stderr."""
        bad = [l for l in rows(self.r(key)) if not l.startswith("/")]
        self.assertEqual(bad, [], key)

    # absent identifiers: nothing, cleanly
    def test_absent_identifier_returns_nothing(self):
        for key in ("none", "none_all"):
            self.assertEqual(rows(self.r(key)), [], key)

    # scope is respected, and unscoped search finds the other set
    def test_scope_does_not_leak(self):
        self.assertFalse([l for l in hits(self.r("leak_aflpp_in_libafl")) if "/aflpp/" in l])
        self.assertTrue([l for l in hits(self.r("leak_aflpp_all")) if "/aflpp/" in l])
        self.assertFalse([l for l in hits(self.r("leak_libafl_in_aflpp")) if "/libafl/" in l])
        self.assertTrue([l for l in hits(self.r("leak_libafl_all")) if "/libafl/" in l and "MIGRATION.md" in l])

    # literal mode: metacharacters, leading '-', quotes, backslash, unicode, long, blank
    def test_literal_metacharacters(self):
        self.assertTrue(has(hits(self.r("meta_parens")), "libafl_sugar/README.md"))
        self.assertTrue(has(hits(self.r("meta_dash")), "libafl_libfuzzer/README.md"))
        self.assertTrue(has(hits(self.r("meta_quote")), "getting_started/crates.md"))
        for key in ("meta_parens", "meta_dash", "meta_quote", "meta_squote",
                    "meta_backslash", "meta_star", "unicode", "long"):
            self.assertClean(key)

    def test_blank_query_is_harmless(self):
        # whitespace only must not error; it may match many lines, but must
        # finish (timeout 60 in the harness) and print no rg error
        self.assertClean("blank")
        self.assertIsNotNone(ms(self.r("blank")))

    # regex mode
    def test_invalid_regex_shows_rg_error(self):
        txt = "\n".join(rows(self.r("bad_regex")))
        self.assertIn("regex parse error", txt)

    def test_valid_regex_alternation(self):
        self.assertTrue(has(hits(self.r("good_regex")), "core_concepts/executor.md"))

    # case: lowercase multi-word finds the capitalised heading; uppercase is sensitive
    def test_lowercase_multiword_finds_heading(self):
        h = [l for l in hits(self.r("lower_heading")) if "baby_fuzzer.md:1:" in l]
        self.assertTrue(h and h[0].endswith("# A Simple LibAFL Fuzzer"), h)

    def test_uppercase_query_case_sensitive(self):
        h = hits(self.r("upper_case_sens"))
        self.assertTrue(h)
        self.assertTrue(all("LLMP" in l.split(":", 3)[3] for l in h))

    # :DocsFile / :DocsSymbol non-matching and cross-set names
    def test_file_picker_nonmatching_and_scoped(self):
        self.assertEqual(self.r("f_none"), [])
        self.assertEqual(self.r("f_other_set"), [])  # env_variables.md is AFL++ only

    def test_symbol_picker_nonmatching(self):
        self.assertEqual(self.r("s_none"), [])

    # open / preview land on the right line: the hit's line number points at
    # the matched text in the file the picker opens
    def test_hit_line_numbers_point_at_match(self):
        h = hits(self.r("line_check"))
        self.assertTrue(h)
        for l in h:
            path, lnum, _col, _text = l.split(":", 3)
            with open(path, encoding="utf-8", errors="replace") as fh:
                line = fh.read().split("\n")[int(lnum) - 1]
            self.assertIn("NyxExecutor", line, l)

    # speed: the search command itself (the live picker cannot be timed while
    # it hangs; tasksim_libafl.md records the tmux timings)
    def test_speed_scoped_command(self):
        for key in ("t_scoped", "t_aflpp"):
            self.assertLessEqual(ms(self.r(key)), 300, key)

    def test_speed_whole_library_command(self):
        """:DocsGrep! command within 1 s (warm cache: ~330 ms measured; the
        first cold run after boot was ~1.3 s)."""
        self.assertLessEqual(ms(self.r("t_all")), 1000)

    def test_speed_live_picker(self):
        """Live :DocsGrep shows 0/0 forever (RPC callback hang, known): first
        result line must appear <= 300 ms (scoped) after the last keystroke."""
        # (the hang is fixed; the live command itself, timed: the tmux timing
        # is test_search_picker.Live)
        out = subprocess.run(["nvim", "--headless", "-c",
                              'lua io.stdout:write((require("config.docs")._grep_pipeline("InProcessExecutor", require("config.docs")._set_scope("libafl"))))',
                              "-c", "qa"], capture_output=True, text=True, cwd=CONFIG, timeout=120)
        cmd = out.stdout.strip().splitlines()[-1]
        import time
        best = 9.0
        for _ in range(3):
            t0 = time.monotonic()
            p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, timeout=60)
            best = min(best, time.monotonic() - t0)
        self.assertTrue(p.stdout.strip())
        self.assertLessEqual(best, 0.3, "scoped search took %.0f ms" % (best * 1000))



# ════════════════════════════════════════════════════════════════════════════
# Round 2 (2026-11-30): three LibAFL 0.16.1 projects, every lookup typed into
# the REAL picker in tmux first (scratchpad/reports/tasksim_fuzzing.md: the
# per-lookup table with latency, rank, preview, landing line and D/back, and
# the build/run logs of the two fuzzers written from these lookups).
#
#   R2InProcess    P4 in-process fuzzer for a libFuzzer harness (libafl_targets
#                  sancov_pcguard_hitcounts + libfuzzer, observers, feedbacks,
#                  objective, state, corpus, scheduler, mutator, stage, monitor)
#   R2ForkLauncher P5 ForkserverExecutor on an afl-clang-fast binary, spawned on
#                  several cores by the Launcher (LLMP, restarting managers)
#   R2Advanced     P6 libafl_qemu, Nyx, custom Feedback/Observer/Scheduler/
#                  Stage/Mutator, metadata (SerdeAny), CmpLog, tokens
#
# (id, picker, set, query, expected row fragments, rank bound, gap):
#   picker  g = :DocsGrep libafl (book + crate READMEs + the libafl-api set),
#           f = :DocsFile libafl, s = :DocsSymbol libafl (the libafl-api index)
#   gap     None must pass; (owner, why) is a defect, expectedFailure until fixed.
# Web rows are labelled "W[<set>] <title>" from whichever index.tsv column
# holds the URL (libafl-api's index has crate, title, url).
# ════════════════════════════════════════════════════════════════════════════
R2_LIBAFL_INPROC = [
    ('L01', 'f', 'libafl', 'baby', ['baby_fuzzer/baby_fuzzer.md'], 1, None),
    ('L02', 's', 'libafl', 'StdFuzzer', ['libafl::fuzzer::StdFuzzer'], 1, None),
    ('L03', 's', 'libafl', 'InProcessExecutor', ['libafl::executors::inprocess::InProcessExecutor'], 1, None),
    ('L04', 's', 'libafl', 'HitcountsMapObserver', ['HitcountsMapObserver'], 1, None),
    ('L05', 's', 'libafl', 'MaxMapFeedback', ['libafl::feedbacks::map::MaxMapFeedback'], 1, None),
    ('L06', 's', 'libafl', 'CrashFeedback', ['libafl::feedbacks::CrashFeedback'], 1, None),
    ('L07', 's', 'libafl', 'feedback_or', ['libafl::feedback_or!'], 1, None),
    ('L08', 's', 'libafl', 'StdState', ['libafl::state::StdState'], 1, None),
    ('L09', 's', 'libafl', 'InMemoryCorpus', ['InMemoryCorpus'], 1, None),
    ('L10', 's', 'libafl', 'OnDiskCorpus', ['OnDiskCorpus'], 1, None),
    ('L11', 's', 'libafl', 'QueueScheduler', ['libafl::schedulers::queue::QueueScheduler'], 1, None),
    ('L12', 's', 'libafl', 'havoc_mutations', ['havoc_mutations'], 1, None),
    ('L13', 's', 'libafl', 'StdMutationalStage', ['libafl::stages::mutational::StdMutationalStage'], 1, None),
    ('L14', 's', 'libafl', 'SimpleEventManager', ['libafl::events::simple::SimpleEventManager'], 1, None),
    ('L15', 's', 'libafl', 'SimpleMonitor', ['libafl::monitors::SimpleMonitor'], 1, None),
    ('L16', 's', 'libafl', 'tuple_list', ['tuple_list!'], 1, ('search', 'symbol tiebreak begin: the tuple_list_ex crate rows (shallower) bury libafl_bolts::bolts_prelude::tuple_list! at 22')),
    ('L17', 's', 'libafl', 'libfuzzer_test_one_input', ['libafl_targets::libfuzzer::libfuzzer_test_one_input'], 1, None),
    ('L18', 's', 'libafl', 'std_edges_map_observer', ['libafl_targets::coverage::std_edges_map_observer'], 1, None),
    ('L19', 'g', 'libafl', 'sancov_pcguard_hitcounts', ['libafl_targets/README.md', 'getting_started/crates.md'], 2, None),
    ('L20', 'g', 'libafl', 'fuzz_loop', ['baby_fuzzer.md', 'fuzz_loop'], 2, None),
    ('L21', 's', 'libafl', 'TimeObserver', ['libafl::observers::TimeObserver'], 1, None),
    ('L22', 's', 'libafl', 'BytesInput', ['libafl::inputs::bytes::BytesInput'], 1, ('search', 'symbol tiebreak begin: libafl::inputs::BytesInputConverter and its 70 members (match starts earlier) bury the exact type alias at 74')),
    ('L23', 's', 'libafl', 'ExitKind', ['libafl::executors::ExitKind'], 1, None),
    ('L24', 'g', 'libafl', 'libafl_cc', ['crates.md', 'libafl_cc'], 2, None),
    ('L25', 's', 'libafl', 'HasTargetBytes', ['libafl::inputs::HasTargetBytes'], 1, None),
]

R2_LIBAFL_FORK = [
    ('M01', 's', 'libafl', 'ForkserverExecutor', ['libafl::executors::forkserver::ForkserverExecutor'], 1, None),
    ('M02', 's', 'libafl', 'ForkserverExecutorBuilder', ['ForkserverExecutorBuilder'], 1, None),
    ('M03', 'g', 'libafl', 'ForkserverExecutor', ['core_concepts/executor.md', 'ForkserverExecutor'], 3, None),
    ('M04', 's', 'libafl', 'StdShMemProvider', ['StdShMemProvider'], 1, None),
    ('M05', 's', 'libafl', 'Launcher', ['libafl::events::launcher::Launcher'], 1, None),
    ('M06', 's', 'libafl', 'Cores', ['Cores'], 1, None),
    ('M07', 's', 'libafl', 'LlmpRestartingEventManager', ['LlmpRestartingEventManager'], 1, None),
    ('M08', 's', 'libafl', 'setup_restarting_mgr_std', ['setup_restarting_mgr_std'], 1, None),
    ('M09', 's', 'libafl', 'EventConfig', ['libafl::events::EventConfig'], 1, None),
    ('M10', 's', 'libafl', 'MultiMonitor', ['MultiMonitor'], 1, None),
    ('M11', 'g', 'libafl', 'Launcher', ['Struct libafl::events::launcher::Launcher', 'message_passing/spawn_instances.md'], 1, None),
    ('M12', 'g', 'libafl', 'LLMP', ['message_passing/message_passing.md'], 3, None),
    ('M13', 'f', 'libafl', 'configurations', ['message_passing/configurations.md'], 1, None),
    ('M14', 's', 'libafl', 'ClientDescription', ['ClientDescription'], 1, None),
    ('M15', 's', 'libafl', 'CentralizedLauncher', ['CentralizedLauncher'], 1, None),
    ('M16', 'g', 'libafl', 'run_client', ['Struct libafl::events::launcher::Launcher', 'spawn_instances.md'], 1, None),
]

R2_LIBAFL_ADV = [
    ('Q01', 's', 'libafl', 'QemuExecutor', ['libafl_qemu::executor::QemuExecutor'], 1, None),
    ('Q02', 's', 'libafl', 'Emulator', ['libafl_qemu::emu::Emulator'], 1, None),
    ('Q03', 's', 'libafl', 'StdEdgeCoverageModule', ['StdEdgeCoverageModule'], 1, None),
    ('Q04', 'f', 'libafl', 'libafl_qemu', ['crates/libafl_qemu/README.md'], 2, ('search', ':DocsFile libafl: 800 libafl-api page titles (Enum libafl_qemu::...) bury crates/libafl_qemu/README.md at ~700')),
    ('Q05', 'g', 'libafl', 'NyxHelper', ['advanced_features/nyx.md'], 1, None),
    ('Q06', 's', 'libafl', 'NyxExecutor', ['NyxExecutor'], 1, ('upstream', 'libafl-api now has every published workspace crate, libafl_nyx included, but docs.rs built libafl_nyx 0.16.1 with its items cfg-gated out: only the crate page (which names NyxHelper/NyxExecutor) exists; an item row needs a local rustdoc build with the nyx target')),
    ('Q07', 'g', 'libafl', 'is_interesting', ['Trait libafl::feedbacks::Feedback', 'core_concepts/feedback.md'], 1, None),
    ('Q08', 's', 'libafl', 'Feedback', ['libafl::feedbacks::Feedback'], 1, None),
    ('Q09', 's', 'libafl', 'Mutator', ['libafl::mutators::Mutator'], 1, None),
    ('Q10', 's', 'libafl', 'MutationResult', ['libafl::mutators::MutationResult'], 1, None),
    ('Q11', 's', 'libafl', 'Stage', ['libafl::stages::Stage'], 1, ('search', 'symbol tiebreak begin: libafl::state::StageStack members bury the Stage trait at 81')),
    ('Q12', 's', 'libafl', 'CalibrationStage', ['CalibrationStage'], 1, None),
    ('Q13', 's', 'libafl', 'PowerQueueScheduler', ['PowerQueueScheduler'], 1, None),
    ('Q14', 'f', 'libafl', 'metadata', ['design/metadata.md'], 1, None),
    ('Q15', 'g', 'libafl', 'SerdeAny', ['libafl_bolts::SerdeAny', 'SerdeAny', 'design/metadata.md'], 1, None),
    ('Q16', 'f', 'libafl', 'observer', ['core_concepts/observer.md'], 1, None),
    ('Q17', 's', 'libafl', 'Observer', ['libafl::observers::Observer'], 1, None),
    ('Q18', 's', 'libafl', 'Scheduler', ['libafl::schedulers::Scheduler'], 1, None),
    ('Q19', 'g', 'libafl', 'objective', ['core_concepts/feedback.md', 'baby_fuzzer.md'], 5, None),
    ('Q20', 's', 'libafl', 'Corpus', ['libafl::corpus::Corpus'], 1, None),
    ('Q21', 'g', 'qemu-libafl-bridge', 'QEMU LibAFL Bridge', ['README.md'], 1, None),
    ('Q22', 's', 'libafl', 'CmpLogObserver', ['CmpLogObserver'], 1, None),
    ('Q23', 's', 'libafl', 'I2SRandReplace', ['I2SRandReplace'], 1, None),
    ('Q24', 's', 'libafl', 'Tokens', ['libafl::mutators::token_mutations::Tokens'], 1, None),
]

R2_PROJECTS = (("R2InProcess", R2_LIBAFL_INPROC), ("R2ForkLauncher", R2_LIBAFL_FORK), ("R2Advanced", R2_LIBAFL_ADV))
R2_KIND = {"g": "grep", "G": "grep", "f": "file", "s": "sym"}
R2_EXTRA = {
    # the paths a developer reaches from those pages, checked below
    "x_bolts_rands": Q("sym", "libafl", "libafl_bolts::rands::StdRand"),
    "x_bolts_tuples": Q("sym", "libafl", "libafl_bolts::tuples::tuple_list"),
    "x_impl_serdeany": Q("sym", "libafl", "impl_serdeany"),
    "x_whole_bytesinput": Q("sym", "", "BytesInput"),
}
_R2 = {}
_R2_LABELS = {}


def _r2_labels():
    if not _R2_LABELS:
        import glob
        import hashlib
        for f in glob.glob(os.path.join(FROZEN, "*", "index.tsv")):
            st = os.path.basename(os.path.dirname(f))
            with open(f, errors="replace") as fh:
                for ln in fh:
                    c = ln.rstrip("\n").split("\t")
                    for i, x in enumerate(c):
                        if x.startswith("http"):
                            _R2_LABELS[hashlib.sha256(x.encode()).hexdigest()] = "W[%s] %s" % (st, c[i - 1].strip() if i else "")
                            break
    return _R2_LABELS


def _r2_lab(row):
    import re
    m = re.search(r"\.webcache/([0-9a-f]{64})\.txt", row)
    if m and m.group(1) in _r2_labels():
        return row.replace(m.group(0), _r2_labels()[m.group(1)])
    return row


def r2_data():
    if not _R2:
        qs = {}
        for _n, rows_ in R2_PROJECTS:
            for (i, k, st, q, _f, _r, _g) in rows_:
                qs[i] = {"kind": R2_KIND[k], "set": st, "query": q}
        qs.update(R2_EXTRA)
        _R2.update(_run(qs))
    return _R2


def r2_rank(i, frags):
    rs = [_r2_lab(r) for r in r2_data().get(i, [])]
    for j, r in enumerate(rs, 1):
        if any(f.lower() in r.lower() for f in frags):
            return j, rs
    return 0, rs


def _r2_make(lid, kind, st, q, frags, n, gap):
    def t(self):
        _need(LIBAFL, os.path.join(FROZEN, "libafl-api"))
        r, rs = r2_rank(lid, frags)
        self.assertTrue(0 < r <= n, "%s %s %s %r: %s at row %d of %d (want <= %d); top: %s"
                        % (lid, kind, st, q, frags, r, len(rs), n, [x[:90] for x in rs[:3]]))
    t.__doc__ = "%s %s %s %r -> %s (rank <= %d)%s" % (lid, kind, st, q, frags, n, ("; GAP (%s): %s" % gap) if gap else "")
    return unittest.expectedFailure(t) if gap else t


for _name, _rows in R2_PROJECTS:
    _cls = type(_name, (unittest.TestCase,), {"__doc__": "Round-2 LibAFL project %s" % _name})
    for (_i, _k, _s, _q, _f, _n, _g) in _rows:
        import re as _re
        setattr(_cls, "test_%s_%s_%s" % (_i, _k, _re.sub(r"\W+", "_", _q).strip("_")), _r2_make(_i, _k, _s, _q, _f, _n, _g))
    globals()[_name] = _cls
del _cls


class R2ApiPaths(unittest.TestCase):
    """What compiling the fuzzer against the docs taught (cargo, libafl 0.16.1)."""

    def setUp(self):
        _need(LIBAFL, os.path.join(FROZEN, "libafl-api"))

    @unittest.expectedFailure
    def test_default_feature_paths_of_bolts_items(self):
        """(content) :DocsSymbol libafl lists StdRand / tuple_list! / Merge /
        ShMem / StdShMemProvider / Cores ONLY as libafl_bolts::bolts_prelude::*,
        a module gated behind the non-default `prelude` feature: the documented
        `use libafl_bolts::bolts_prelude::StdRand` fails with E0432 ("the item
        is gated behind the `prelude` feature"). The default paths are the
        re-exports libafl_bolts::rands (fast_rands), ::tuples (tuple_list_ex),
        ::shmem (shmem_providers), ::llmp (ll_mp) that docs.rs lists on the
        crate page; index them (or the re-exported crates) too."""
        self.assertTrue(r2_data().get("x_bolts_rands"))
        self.assertTrue(r2_data().get("x_bolts_tuples"))

    def test_reexported_macro_impl_serdeany(self):
        """impl_serdeany! (libafl_bolts re-export of serde_anymap, named in
        crates/serde_anymap/README.md:29-36) has a symbol row (2026-11-30)."""
        self.assertTrue(r2_data().get("x_impl_serdeany"))

    def test_whole_library_symbol_search_puts_the_exact_type_first(self):
        """The live whole-library symbol search (:DocsSymbol with no set) ranks
        exact names first; the scoped list (R2InProcess L22) does not."""
        top = r2_data().get("x_whole_bytesinput", [])[:3]
        self.assertTrue(top and any("libafl::inputs::bytes::BytesInput:" in l or "BytesInput  " in l for l in top), top)


if __name__ == "__main__":
    unittest.main()
