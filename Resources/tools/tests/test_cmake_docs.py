"""CMake in :Docs: the per-minor Sphinx builds of cmake.org/cmake/help/vX.Y/
mirrored by docsbuild (`site cmake X.Y`, recipe row `cmake site`) into
<data>/cmake/<X.Y>/site, and the entry that opens them (M._sites.cmake, the
root row "CMake (reference, manuals, per-version)", key `cmake`).

What is checked, for EVERY version of the window (the newest five minors):
  on disk      index.tsv / symbols.tsv / source.txt; no half-built tree;
  pages        one page per objects.inv std:doc (minus genindex/search), each
               in index.tsv, in the site's own contents order (cmake(1) first,
               the release notes after the guides), titles = the pages' h1;
  symbols      every cmake:* inventory row is in symbols.tsv (same count per
               kind), named as a reader types it (target_link_libraries,
               CMP0077, $<TARGET_FILE:tgt>, install(TARGETS ...)), and lands
               on its own definition line; command forms written as code
               blocks are cmake:signature rows on their first code line;
  rendering    code blocks fenced ```cmake byte-exact with the HTML's <pre>,
               version notes, callouts, no "%20" file names, links resolve;
  lint         docs_lint MUST_BE_ZERO = 0;
and through the real code paths of lua/config/docs.lua in one headless nvim
(fzf-lua's fzf_exec replaced by a recorder): the root row, the version picker,
the flat per-version menu, its API index, :DocsSymbol cmake, :DocsFile cmake
and :DocsGrep cmake (M._grep_pipeline: the ranked rows the live picker shows).

    python3 -m unittest Resources/tools/tests/test_cmake_docs.py
Nothing is fetched except objects.inv when it is not cached (docsbuild's
cache, conditional request).
"""
import collections
import glob
import html as htmllib
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
import urllib.parse

CONFIG = os.path.expanduser("~/.config/nvim")
TOOLS = os.path.join(CONFIG, "Resources", "tools")
sys.path.insert(0, TOOLS)
import docsbuild as DB  # noqa: E402

DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
CM = os.path.join(DATA, "cmake")
WINDOW = ["4.5", "4.4", "4.3", "4.2", "4.1"]
NEWEST = WINDOW[0]
# CMAKE_TEST_VERSIONS="4.5 4.4": the on-disk checks for those versions only
# (the window itself is still checked by the picker tests)
VERSIONS = (os.environ.get("CMAKE_TEST_VERSIONS") or "").split() or WINDOW
ROOT_NAME = "CMake (reference, manuals, per-version)"
MENU = ["Browse documentation", "API index (every documented name)", "Search this version", "Explore source"]


def site(v):
    return os.path.join(CM, v, "site")


def base(v):
    return "https://cmake.org/cmake/help/v%s/" % v


_INV = {}


def inventory(v):
    if v not in _INV:
        f = DB.fetch_ex(urllib.parse.urljoin(base(v), "objects.inv"), refresh=False)
        if not f.data:
            raise unittest.SkipTest("objects.inv of %s not cached and not reachable" % v)
        _INV[v] = DB.read_inventory(f.data)
    return _INV[v]


def read_rows(path):
    with open(path, encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip()]


def md_lines(v, rel, cache={}):
    k = (v, rel)
    if k not in cache:
        with open(os.path.join(site(v), rel), encoding="utf-8") as fh:
            cache[k] = fh.read().split("\n")
    return cache[k]


def unesc(s):
    return re.sub(r"\\(.)", r"\1", s)


# name, kind -> (page, text the landing line holds; a heading unless noted)
SYMBOLS = {
    ("target_link_libraries", "cmake:command"): ("command/target_link_libraries.md", "# target_link_libraries"),
    ("add_library", "cmake:command"): ("command/add_library.md", "# add_library"),
    ("FetchContent_Declare", "cmake:command"): ("module/FetchContent.md", "### `FetchContent_Declare`"),
    ("install(TARGETS <target>... [...])", "cmake:command"): ("command/install.md", "### `install(TARGETS <target>... [...])`"),
    ("CMP0077", "cmake:policy"): ("policy/CMP0077.md", "# CMP0077"),
    ("$<TARGET_FILE:tgt>", "cmake:genex"): ("manual/cmake-generator-expressions.7.md", "`$<TARGET_FILE:tgt>`"),
    ("$<BUILD_INTERFACE:...>", "cmake:genex"): ("manual/cmake-generator-expressions.7.md", "`$<BUILD_INTERFACE:...>`"),
    ("CMAKE_BUILD_TYPE", "cmake:variable"): ("variable/CMAKE_BUILD_TYPE.md", "# CMAKE_BUILD_TYPE"),
    ("CMAKE_CXX_STANDARD", "cmake:variable"): ("variable/CMAKE_CXX_STANDARD.md", "# CMAKE_CXX_STANDARD"),
    ("POSITION_INDEPENDENT_CODE", "cmake:prop_tgt"): ("prop_tgt/POSITION_INDEPENDENT_CODE.md", "# POSITION_INDEPENDENT_CODE"),
    ("COMPILE_DEFINITIONS", "cmake:prop_dir"): ("prop_dir/COMPILE_DEFINITIONS.md", "# COMPILE_DEFINITIONS"),
    ("COMPILE_DEFINITIONS", "cmake:prop_sf"): ("prop_sf/COMPILE_DEFINITIONS.md", "# COMPILE_DEFINITIONS"),
    ("TIMEOUT", "cmake:prop_test"): ("prop_test/TIMEOUT.md", "# TIMEOUT"),
    ("USE_FOLDERS", "cmake:prop_gbl"): ("prop_gbl/USE_FOLDERS.md", "# USE_FOLDERS"),
    ("ADVANCED", "cmake:prop_cache"): ("prop_cache/ADVANCED.md", "# ADVANCED"),
    ("CPACK_NEVER_OVERWRITE", "cmake:prop_inst"): ("prop_inst/CPACK_NEVER_OVERWRITE.md", "# CPACK_NEVER_OVERWRITE"),
    ("FindBoost", "cmake:module"): ("module/FindBoost.md", "# FindBoost"),
    ("GNUInstallDirs", "cmake:module"): ("module/GNUInstallDirs.md", "# GNUInstallDirs"),
    ("Ninja Multi-Config", "cmake:generator"): ("generator/Ninja Multi-Config.md", "# Ninja Multi-Config"),
    ("Unix Makefiles", "cmake:generator"): ("generator/Unix Makefiles.md", "# Unix Makefiles"),
    ("CMAKE_PREFIX_PATH", "cmake:envvar"): ("envvar/CMAKE_PREFIX_PATH.md", "# CMAKE_PREFIX_PATH"),
    ("cmake(1)", "cmake:manual"): ("manual/cmake.1.md", "# cmake(1)"),
    ("cmake-presets(7)", "cmake:manual"): ("manual/cmake-presets.7.md", "# cmake-presets(7)"),
    ("CPack DEB Generator", "cmake:cpack_gen"): ("cpack_gen/deb.md", "# CPack DEB Generator"),
    ("CMake Tutorial", "cmake:guide"): ("guide/tutorial/index.md", "# CMake Tutorial"),
    ("Step 1: Getting Started with CMake", "cmake:guide"): ("guide/tutorial/Getting Started with CMake.md",
                                                           "# Step 1: Getting Started with CMake"),
    ("list(TRANSFORM <list> (APPEND|PREPEND) <value> ...)", "cmake:command"):
        ("command/list.md", "`list(TRANSFORM <list> (APPEND|PREPEND) <value> ...)`"),
    ("target_link_libraries(<target> {INTERFACE|PUBLIC|PRIVATE} <item>... [{INTERFACE|PUBLIC|PRIVATE} <item>...]...)",
     "cmake:signature"): ("command/target_link_libraries.md", "target_link_libraries(<target>"),
}

# rows that exist only from a release on (the tutorial was rewritten in 4.2;
# its old steps stay as stub pages pointing at 4.1)
SINCE = {("Step 1: Getting Started with CMake", "cmake:guide"): (4, 2)}

# the manuals the owner named: page -> its h1
MANUALS = {
    "manual/cmake.1.md": "cmake(1)", "manual/ctest.1.md": "ctest(1)", "manual/cpack.1.md": "cpack(1)",
    "manual/cmake-buildsystem.7.md": "cmake-buildsystem(7)", "manual/cmake-language.7.md": "cmake-language(7)",
    "manual/cmake-generator-expressions.7.md": "cmake-generator-expressions(7)",
    "manual/cmake-presets.7.md": "cmake-presets(7)", "manual/cmake-packages.7.md": "cmake-packages(7)",
    "manual/cmake-toolchains.7.md": "cmake-toolchains(7)", "manual/cmake-file-api.7.md": "cmake-file-api(7)",
    "manual/cmake-cxxmodules.7.md": "cmake-cxxmodules(7)", "manual/cmake-commands.7.md": "cmake-commands(7)",
    "manual/cmake-variables.7.md": "cmake-variables(7)", "manual/cmake-properties.7.md": "cmake-properties(7)",
    "manual/cmake-modules.7.md": "cmake-modules(7)", "manual/cmake-policies.7.md": "cmake-policies(7)",
    "manual/cmake-generators.7.md": "cmake-generators(7)", "manual/cmake-env-variables.7.md": "cmake-env-variables(7)",
    "manual/cpack-generators.7.md": "cpack-generators(7)", "release/index.md": "CMake Release Notes",
}


class OnDisk(unittest.TestCase):
    def test_window_built(self):
        for v in VERSIONS:
            for f in ("index.tsv", "symbols.tsv", "source.txt", ".buildinfo.json"):
                self.assertTrue(os.path.exists(os.path.join(site(v), f)), "%s %s" % (v, f))
            with open(os.path.join(site(v), "source.txt")) as fh:
                self.assertEqual(fh.readline().strip(), base(v))

    def test_no_partial_trees(self):
        for v in os.listdir(CM):
            d = os.path.join(CM, v)
            if os.path.isdir(d):
                self.assertFalse(os.path.exists(os.path.join(d, "site.new")), v)
                self.assertFalse(v.endswith((".tmp", ".new", ".old")), v)

    def test_no_percent_encoded_file_names(self):
        """objects.inv writes "generator/Unix%20Makefiles.html": the page on
        disk is "Unix Makefiles.md", the name a link resolves to once decoded."""
        for v in VERSIONS:
            bad = [p for p in glob.glob(os.path.join(site(v), "**", "*%*"), recursive=True)]
            self.assertEqual(bad, [], v)
            for sec, title, rel in read_rows(os.path.join(site(v), "index.tsv")):
                self.assertNotIn("%", rel, v)
            self.assertTrue(os.path.exists(os.path.join(site(v), "generator", "Unix Makefiles.md")), v)


class Pages(unittest.TestCase):
    def test_every_document_is_a_page(self):
        for v in VERSIONS:
            inv = inventory(v)
            want = {p[:-5] + ".md" for p in DB.inventory_pages(inv)}
            docs = {urllib.parse.unquote(u.split("#")[0])[:-5] + ".md" for _n, k, u, _d in inv if k == "std:doc"}
            self.assertTrue(docs <= want | {"genindex.md", "search.md"}, v)
            rows = read_rows(os.path.join(site(v), "index.tsv"))
            have = {r[2] for r in rows}
            self.assertEqual(sorted(want - have), [], "%s: pages not in index.tsv" % v)
            self.assertEqual(sorted(have - want), [], "%s: index rows not in objects.inv" % v)
            self.assertEqual(len(rows), len(have), "%s: duplicate rows" % v)
            for r in rows:
                self.assertTrue(os.path.exists(os.path.join(site(v), r[2])), r)
                self.assertTrue(os.path.exists(os.path.join(site(v), r[2][:-3] + ".anc")), r)
            self.assertGreater(len(rows), 2000, v)

    def test_named_manuals_and_titles(self):
        for v in VERSIONS:
            rows = {r[2]: r for r in read_rows(os.path.join(site(v), "index.tsv"))}
            for rel, h1 in MANUALS.items():
                self.assertIn(rel, rows, "%s %s" % (v, rel))
                self.assertEqual(rows[rel][1], h1, v)
                self.assertEqual(md_lines(v, rel)[0], "# " + h1, "%s %s" % (v, rel))

    def test_sections_in_contents_order(self):
        """Sections are the index's own toctree entries, in its order."""
        for v in VERSIONS:
            rows = read_rows(os.path.join(site(v), "index.tsv"))
            secs = []
            for s, _t, _r in rows:
                if s not in secs:
                    secs.append(s)
            self.assertEqual(rows[0][2], "index.md", v)
            for a, b in (("cmake(1)", "ctest(1)"), ("ctest(1)", "cpack(1)"), ("cpack(1)", "cmake-gui(1)"),
                         ("cmake-buildsystem(7)", "cmake-commands(7)"), ("cmake-commands(7)", "cmake-variables(7)"),
                         ("cpack-generators(7)", "CMake Tutorial"), ("CMake Tutorial", "CMake Release Notes")):
                self.assertIn(a, secs, v)
                self.assertIn(b, secs, v)
                self.assertLess(secs.index(a), secs.index(b), "%s: %s before %s" % (v, a, b))
            by = collections.defaultdict(list)
            for s, t, r in rows:
                by[s].append(r)
            self.assertIn("command/target_link_libraries.md", by["cmake-commands(7)"], v)
            self.assertIn("policy/CMP0077.md", by["cmake-policies(7)"], v)
            self.assertIn("module/FindBoost.md", by["cmake-modules(7)"], v)
            self.assertIn("prop_tgt/POSITION_INDEPENDENT_CODE.md", by["cmake-properties(7)"], v)
            self.assertIn("generator/Unix Makefiles.md", by["cmake-generators(7)"], v)
            self.assertIn("envvar/CMAKE_PREFIX_PATH.md", by["cmake-env-variables(7)"], v)
            self.assertIn("cpack_gen/deb.md", by["cpack-generators(7)"], v)
            tut = by["CMake Tutorial"]
            self.assertTrue(any(r.startswith("guide/tutorial/") and r != "guide/tutorial/index.md" for r in tut), v)
            self.assertTrue(any(r.startswith("release/") and r != "release/index.md"
                                for r in by["CMake Release Notes"]), v)
            self.assertNotIn("(other)", secs, v)
            # one run per group: the old tutorial's redirect stubs are their
            # own group, not a second "CMake Tutorial" after the release notes
            runs = [s for i, (s, _t, _r) in enumerate(rows) if i == 0 or rows[i - 1][0] != s]
            self.assertEqual(len(runs), len(set(runs)), v)


class Symbols(unittest.TestCase):
    def test_counts_per_kind_match_objects_inv(self):
        for v in VERSIONS:
            inv = inventory(v)
            want = collections.Counter(k for _n, k, _u, _d in inv if k.startswith("cmake:"))
            got = collections.Counter(r[1] for r in read_rows(os.path.join(site(v), "symbols.tsv"))
                                      if r[1].startswith("cmake:") and r[1] != "cmake:signature")
            # every signature of a multi-form `.. genex::` is a row; the
            # inventory lists only each directive's first
            self.assertGreaterEqual(got.pop("cmake:genex", 0), want.pop("cmake:genex", 0), v)
            self.assertEqual(got, want, v)
            for k in ("cmake:command", "cmake:variable", "cmake:prop_tgt", "cmake:prop_dir", "cmake:prop_sf",
                      "cmake:prop_test", "cmake:prop_gbl", "cmake:prop_cache", "cmake:prop_inst",
                      "cmake:module", "cmake:policy", "cmake:generator", "cmake:envvar", "cmake:genex",
                      "cmake:manual", "cmake:guide", "cmake:cpack_gen"):
                self.assertGreater(got[k], 0, "%s %s" % (v, k))
            self.assertGreater(got["cmake:command"], 500, v)
            self.assertGreater(got["cmake:variable"], 1200, v)
            self.assertGreater(got["cmake:policy"], 180, v)

    def test_every_symbol_on_its_definition_line(self):
        """Every inventory row lands on a line that names it (a heading, the
        genex/signature heading, or for a module-defined command its own
        definition), never on line 1 of a page that is not its own."""
        for v in VERSIONS:
            bad = []
            for n, k, rel, ln in read_rows(os.path.join(site(v), "symbols.tsv")):
                if not k.startswith("cmake:"):
                    continue
                ln = int(ln)
                lines = md_lines(v, rel)
                self.assertLessEqual(ln, len(lines), (n, k, rel))
                text = unesc(lines[ln - 1])
                short = re.split(r"[(:<>$ ]", n.lstrip("$<"))[0] if k in ("cmake:genex", "cmake:signature") \
                    or "(" in n else n
                if short.lower() not in text.lower():
                    bad.append((n, k, rel, ln, text[:80]))
            self.assertLessEqual(len(bad), 0, "%s: %d off their line, e.g. %s" % (v, len(bad), bad[:8]))

    def test_named_symbols(self):
        for v in VERSIONS:
            rows = collections.defaultdict(list)
            for n, k, rel, ln in read_rows(os.path.join(site(v), "symbols.tsv")):
                rows[(n, k)].append((rel, int(ln)))
            for key, (rel, text) in SYMBOLS.items():
                if key in SINCE and tuple(map(int, v.split("."))) < SINCE[key]:
                    continue
                self.assertIn(key, rows, "%s: %s" % (v, key))
                hits = [ln for r, ln in rows[key] if r == rel]
                self.assertTrue(hits, "%s: %s on %s" % (v, key, rows[key]))
                lines = md_lines(v, rel)
                self.assertTrue(any(text in unesc(lines[ln - 1]) for ln in hits),
                                "%s: %s -> %r" % (v, key, [lines[ln - 1] for ln in hits]))
            # names as written: no "command:" style prefix, no lower-cased
            # command name (the domain's fetchcontent_declare), no document
            # path for a tutorial step
            for (n, k) in rows:
                if k.startswith("cmake:"):
                    typ = k.split(":", 1)[1]
                    self.assertFalse(n.startswith(typ + ":"), (n, k))
                    self.assertFalse(k == "cmake:guide" and "/" in n, n)
            self.assertNotIn(("fetchcontent_declare", "cmake:command"), rows, v)

    def test_genex_names_are_their_headings(self):
        for v in VERSIONS:
            gx = [r for r in read_rows(os.path.join(site(v), "symbols.tsv")) if r[1] == "cmake:genex"]
            self.assertGreater(len(gx), 100, v)
            for n, _k, rel, ln in gx:
                self.assertTrue(n.startswith("$<") and n.endswith(">"), n)
                self.assertIn(n, unesc(md_lines(v, rel)[int(ln) - 1]), (v, n))

    def test_signature_rows(self):
        for v in VERSIONS:
            sig = [r for r in read_rows(os.path.join(site(v), "symbols.tsv")) if r[1] == "cmake:signature"]
            self.assertGreater(len(sig), 120, v)
            for n, _k, rel, ln in sig:
                cmd = os.path.basename(rel)[:-3]
                self.assertTrue(n.startswith(cmd + "("), n)
                line = md_lines(v, rel)[int(ln) - 1]
                self.assertTrue(line.lstrip().startswith(cmd + "("), (v, n, line))
                self.assertEqual(md_lines(v, rel)[int(ln) - 2].strip(" >"), "``` cmake", (v, n))


def html_pres(html):
    """(language, text) of every code block of a page's article."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    art = soup.select_one("div.body[role=main]")
    out = []
    for pre in art.find_all("pre"):
        div = pre.find_parent("div", class_=re.compile(r"^highlight-"))
        lang = None
        if div is not None:
            lang = [c for c in div["class"] if c.startswith("highlight-")][0][10:]
        out.append((lang, pre.get_text()))
    return out


def md_fences(md):
    """(language, text) of every fence, also inside quotes and list items:
    a fence's lines carry the prefix its opening line has ("> ", "  ")."""
    out, cur, fence, pre = [], None, None, ""
    for line in md.split("\n"):
        if fence is None:
            m = re.match(r"^((?:[ ]*>[ ]?)*[ ]*)(`{3,}|~{3,})\s*(\S*)\s*$", line)
            if m:
                pre, fence, cur = m.group(1), m.group(2), (m.group(3), [])
            continue
        body = line[len(pre):] if line.startswith(pre) else line[len(pre.rstrip()):]
        if body.strip() == fence:
            out.append((cur[0], "\n".join(cur[1]) + "\n"))
            fence = None
            continue
        cur[1].append(body)
    return out


class Rendering(unittest.TestCase):
    PAGES = ["command/target_link_libraries", "command/install", "command/add_custom_command",
             "manual/cmake-generator-expressions.7", "manual/cmake-presets.7", "manual/cmake-language.7",
             "module/FetchContent", "module/FindBoost", "guide/tutorial/A Basic Starting Point",
             "policy/CMP0077", "command/cmake_path", "manual/cmake-buildsystem.7"]

    def _html(self, v, rel):
        f = DB.fetch_ex(DB.site_url(base(v), rel + ".html"), refresh=False)
        if not f.data:
            self.skipTest("%s %s not cached" % (v, rel))
        return DB.decode(f.data)

    def test_code_blocks_byte_exact_and_fenced(self):
        for v in VERSIONS:
            for rel in self.PAGES:
                if not os.path.exists(os.path.join(site(v), rel + ".md")):
                    continue
                ups = html_pres(self._html(v, rel))
                ours = md_fences("\n".join(md_lines(v, rel + ".md")))
                self.assertEqual(len(ours), len(ups), "%s %s: %d fences for %d <pre>" % (v, rel, len(ours), len(ups)))
                for (ul, ut), (ol, ot) in zip(ups, ours):
                    # (a newline right after <pre> is not content: HTML drops it)
                    ut = ut[1:] if ut.startswith("\n") else ut
                    self.assertEqual(ot, ut if ut.endswith("\n") else ut + "\n", "%s %s" % (v, rel))
                    if ul == "cmake":
                        self.assertEqual(ol, "cmake", "%s %s" % (v, rel))

    def test_callouts_version_notes_no_chrome(self):
        md = "\n".join(md_lines(NEWEST, "command/target_link_libraries.md"))
        self.assertIn("> **Added in version 3.13:** The `<target>` doesn't have to be defined", md)
        self.assertIn("> [!NOTE]\n> Specifying the `SHELL:` prefix", md)
        self.assertNotIn("¶", md)
        self.assertNotIn("Table of Contents", md)
        self.assertNotIn("](#id", md)       # the in-article contents list is dropped
        inst = "\n".join(md_lines(NEWEST, "command/install.md"))
        self.assertIn("\n### `install(TARGETS <target>... [...])`\n", inst)
        gx = "\n".join(md_lines(NEWEST, "manual/cmake-generator-expressions.7.md"))
        self.assertIn("`$<TARGET_FILE:tgt>`", gx)

    def test_links_between_pages_resolve(self):
        for v in VERSIONS:
            bad = []
            for rel in self.PAGES + ["manual/cmake-generators.7", "index"]:
                p = os.path.join(site(v), rel + ".md")
                if not os.path.exists(p):
                    continue
                here = os.path.dirname(p)
                for target in re.findall(r"\]\(([^)#\s]+\.md)(?:#[^)\s]*)?\)", "\n".join(md_lines(v, rel + ".md"))):
                    if "://" in target:
                        continue
                    t = os.path.normpath(os.path.join(here, urllib.parse.unquote(target)))
                    if not os.path.exists(t):
                        bad.append((rel, target))
            self.assertEqual(bad, [], v)

    def test_lint_must_be_zero(self):
        for v in VERSIONS:
            p = subprocess.run(["python3", os.path.join(TOOLS, "docs_lint.py"), "--site", site(v),
                                "--json", "/dev/stdout"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, timeout=1800)
            self.assertEqual(p.returncode, 0, "%s: %s" % (v, p.stdout[-1500:]))


LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local captured, cap_opts
fz.fzf_exec = function(entries, opts) captured, cap_opts = entries, opts end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local out = {}
local function rows(e)
  if type(e) == "string" then return vim.fn.systemlist({ "sh", "-c", e }) end
  return e or {}
end
local function plain(r) return (r:gsub("\27%[[%d;]*m", "")) end
local function fzf_filter(lines, q, opts)
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local args = {}
  for k, v in pairs(opts) do
    if v == true then args[#args + 1] = k elseif v ~= false then args[#args + 1] = k .. "=" .. vim.fn.shellescape(tostring(v)) end
  end
  local r = vim.fn.systemlist({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. " " .. table.concat(args, " ") .. " < " .. tmp })
  os.remove(tmp)
  return r
end
local function first(list_rows, q)
  local r = fzf_filter(list_rows, q, d._list_fzf_opts({ "a" }, d._SYMBOL_FZF))
  local out = {}
  for i = 1, math.min(3, #r) do
    local f = vim.split(r[i], "\t", { plain = true })
    out[i] = { name = f[1], kind = f[2], path = f[4] and vim.fn.expand(f[4]), lnum = tonumber(f[5]) }
  end
  return out
end
captured = nil
d.open()
out.root = vim.tbl_map(plain, rows(captured))
-- the root row's action: the version picker
local root_act = cap_opts.actions["default"]
for _, r in ipairs(rows(captured)) do
  if plain(r):match("^CMake ") then
    captured = nil
    root_act({ r })
    break
  end
end
out.versions = vim.tbl_map(plain, rows(captured))
out.versions_prompt = cap_opts and cap_opts.prompt
out.window = d._window_tags("cmake")
local ver_act = cap_opts.actions["default"]
out.menus = {}
for _, v in ipairs(req.window) do
  captured = nil
  -- (only a built version: an unbuilt one would start its build)
  if vim.fn.filereadable(d._site_dir("cmake", v) .. "/index.tsv") == 1 then ver_act({ v }) end
  out.menus[v] = { rows = vim.tbl_map(plain, rows(captured)), prompt = cap_opts and cap_opts.prompt }
end
-- the newest version's menu: its API index and the browser
captured = nil
ver_act({ req.window[1] })
local menu_act = cap_opts.actions["default"]
captured = nil
menu_act({ "API index (every documented name)" })
local api_rows = rows(captured)
out.api_index_n = #api_rows
out.api_index = {}
for _, q in ipairs(req.queries) do out.api_index[q] = first(api_rows, q) end
captured = nil
menu_act({ "Browse documentation" })
out.browse = vim.tbl_map(plain, rows(captured))
-- :DocsSymbol cmake
captured = nil
pcall(d.symbols, "cmake")
local sym_rows = rows(captured)
out.docssymbol_n = #sym_rows
out.docssymbol = {}
for _, q in ipairs(req.queries) do out.docssymbol[q] = first(sym_rows, q) end
-- :DocsGrep cmake
local scope = d._set_scope("cmake")
out.scope = scope
out.grep = {}
for _, q in ipairs(req.greps) do
  local list = {}
  for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. d._grep_pipeline(q, scope) })) do
    local f = vim.split(r, "\t", { plain = true })
    if f[2] and f[2]:match("^[fwrmyuz]$") then
      list[#list + 1] = vim.fn.expand(f[3]) .. ":" .. f[4]
    end
  end
  out.grep[q] = list
end
vim.fn.writefile({ vim.json.encode(out) }, arg[2])
''')

# query typed in the API index / :DocsSymbol -> (name of the first row, page suffix)
QUERIES = {
    "target_link_libraries": ("target_link_libraries", "/command/target_link_libraries.md"),
    "CMP0077": ("CMP0077", "/policy/CMP0077.md"),
    "$<TARGET_FILE:": ("$<TARGET_FILE:tgt>", "/manual/cmake-generator-expressions.7.md"),
    "CMAKE_BUILD_TYPE": ("CMAKE_BUILD_TYPE", "/variable/CMAKE_BUILD_TYPE.md"),
    "FetchContent_Declare": ("FetchContent_Declare", "/module/FetchContent.md"),
    "POSITION_INDEPENDENT_CODE": ("POSITION_INDEPENDENT_CODE", "/prop_tgt/POSITION_INDEPENDENT_CODE.md"),
    "FindBoost": ("FindBoost", "/module/FindBoost.md"),
    "Ninja Multi-Config": ("Ninja Multi-Config", "/generator/Ninja Multi-Config.md"),
}
# :DocsGrep cmake query -> a page (suffix) among the first 5 rows
GREPS = {
    "target_link_libraries": "/command/target_link_libraries.md",
    "$<TARGET_FILE": "/manual/cmake-generator-expressions.7.md",
    "CMP0077": "/policy/CMP0077.md",
    "cmake_minimum_required": "/command/cmake_minimum_required.md",
    "CMAKE_EXPORT_COMPILE_COMMANDS": "/variable/CMAKE_EXPORT_COMPILE_COMMANDS.md",
}


def run_nvim():
    with tempfile.TemporaryDirectory() as tmp:
        script, req, res = (os.path.join(tmp, n) for n in ("t.lua", "req.json", "res.json"))
        with open(script, "w") as fh:
            fh.write(LUA)
        with open(req, "w") as fh:
            json.dump({"queries": list(QUERIES), "greps": list(GREPS), "window": WINDOW}, fh)
        p = subprocess.run(["nvim", "--headless", "-l", script, req, res], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=900)
        if not os.path.exists(res):
            raise AssertionError("nvim run failed: %s %s" % (p.stdout[-800:], p.stderr[-800:]))
        with open(res) as fh:
            return json.load(fh)


class Pickers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(os.path.join(site(NEWEST), "index.tsv")):
            raise unittest.SkipTest("CMake %s is not built" % NEWEST)
        cls.r = run_nvim()

    def test_root_row(self):
        rows = [r for r in self.r["root"] if r.startswith("CMake ")]
        self.assertEqual(len(rows), 1, self.r["root"][:5])
        self.assertTrue(rows[0].startswith(ROOT_NAME), rows[0])
        self.assertTrue(rows[0].rstrip().endswith("cmake"), rows[0])
        self.assertLessEqual(len(ROOT_NAME), 54)

    def test_versions_newest_first_window_prebuilt(self):
        v = self.r["versions"]
        self.assertEqual(v[:len(WINDOW)], WINDOW)
        self.assertEqual(self.r["window"], WINDOW)
        self.assertIn("3.31", v)
        self.assertEqual(v[-1], "3.0")
        key = [tuple(int(x) for x in s.split(".")) for s in v]
        self.assertEqual(key, sorted(key, reverse=True))
        self.assertEqual(self.r["versions_prompt"], "CMake version> ")

    def test_flat_menu_every_version(self):
        for v in WINDOW:
            m = self.r["menus"][v]
            self.assertEqual(m["rows"], MENU, v)
            self.assertEqual(m["prompt"], "CMake %s> " % v)

    def test_browse_sections(self):
        b = [r.split("\t")[0].strip() for r in self.r["browse"]]   # (a row: section, then its pages)
        for s in ("cmake(1)", "cmake-commands(7)", "cmake-variables(7)", "cmake-properties(7)",
                  "cmake-modules(7)", "cmake-policies(7)", "cmake-generator-expressions(7)",
                  "CMake Tutorial", "CMake Release Notes"):
            self.assertIn(s, b)
        self.assertLess(b.index("cmake(1)"), b.index("CMake Release Notes"))

    def _check(self, got, label):
        """The first row is the name typed; the row for the expected page is
        among the first rows of that name (CMAKE_BUILD_TYPE is a variable AND
        an environment variable: both rows are exact)."""
        for q, (name, suffix) in QUERIES.items():
            rows = [dict(g) for g in (got.get(q) or [])]
            for g in rows:
                if (g.get("path") or "").startswith("@D/"):
                    g["path"] = DATA + g["path"][2:]
            self.assertTrue(rows, "%s: %r no rows" % (label, q))
            self.assertEqual(rows[0].get("name"), name, "%s: %r first row %r" % (label, q, rows[0]))
            hit = [g for g in rows if g.get("name") == name and (g.get("path") or "").endswith(suffix)]
            self.assertTrue(hit, "%s: %r -> %r" % (label, q, rows))
            self.assertIn("/cmake/%s/site/" % NEWEST, hit[0]["path"])
            line = md_lines(NEWEST, hit[0]["path"].split("/site/", 1)[1])[hit[0]["lnum"] - 1]
            self.assertIn(name.split("(")[0].lstrip("$<").split(":")[0].lower(), unesc(line).lower(),
                          "%s: %r lands on %r" % (label, q, line))

    def test_api_index(self):
        self.assertGreater(self.r["api_index_n"], 4000)
        self._check(self.r["api_index"], "API index")

    def test_docssymbol_cmake(self):
        self._check(self.r["docssymbol"], ":DocsSymbol cmake")

    def test_docsgrep_cmake_scoped(self):
        sc = self.r["scope"]
        scopes = sc if isinstance(sc, list) else [sc]
        self.assertTrue(scopes and all("/cmake/%s/site" % NEWEST in s for s in scopes), scopes)
        for q, page in GREPS.items():
            top = self.r["grep"][q][:5]
            self.assertTrue(any(page + ":" in x for x in top), "%s: %s" % (q, top))
            for x in self.r["grep"][q]:
                self.assertIn("/cmake/", x)


class Audit(unittest.TestCase):
    def test_search_audit_passes(self):
        p = subprocess.run(["nvim", "--headless", "-l", os.path.join(TOOLS, "docs_grep_audit.lua"), "cmake"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=3600, cwd=CONFIG)
        self.assertIn("PASS", p.stdout, p.stdout[-2500:])
        for v in WINDOW:
            self.assertIn("cmake %s:" % v, p.stdout)
        self.assertNotIn("NOT FOUND", p.stdout)
        self.assertNotIn("WRONG PAGE", p.stdout)


if __name__ == "__main__":
    unittest.main()
