"""Conan 2 in :Docs: the site recipe (skip=, sitesyms=), conan_site_symbols.py,
docsbuild's site hooks, the docs.lua provider, and the built site on disk.

    python3 -m unittest Resources/tools/tests/test_conan_docs.py -v

Set_conan holds the self-contained cases (no network, no library), so
docsbuild's tests gate runs them on every `update conan`. Library_conan
checks the newest Conan version built under <data>/conan and is skipped when
none is.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
NVIM_CFG = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
import docsbuild  # noqa: E402
import conan_site_symbols  # noqa: E402

DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def newest_site():
    d = os.path.join(DATA, "conan")
    vers = [v for v in (os.listdir(d) if os.path.isdir(d) else [])
            if os.path.exists(os.path.join(d, v, "site", "index.tsv"))]
    vers.sort(key=lambda v: [int(x) for x in re.findall(r"\d+", v)], reverse=True)
    return os.path.join(d, vers[0], "site") if vers else None


SITE = newest_site()

INSTALL = textwrap.dedent("""
    # conan install

    ``` text
    $ conan install -h
    usage: conan install [-h] [-f FORMAT] [-b BUILD]
                         [path]

    options:
      -h, --help            show this help message and exit
      -f FORMAT, --format FORMAT
                            Select the output format: json
      -v [{quiet,error,warning,notice,status,verbose,debug,v,trace,vv}]
                            Level of detail of the output.
      -b BUILD, --build BUILD
                            Optional, specify which packages to build from source.
      -pr:b PROFILE_BUILD, --profile:build PROFILE_BUILD
                            Apply the specified profile to the build machine
      --lockfile-partial    Do not raise an error if some dependency is not found
    ```

    ``` bash
    $ conan install . --build=missing
    ```
    """).lstrip()

CACHE = textwrap.dedent("""
    # conan cache

    Perform file operations in the local cache.

    ## conan cache path

    ``` text
    $ conan cache path -h
    usage: conan cache path [-h] [--folder {export_source,source,build,metadata}]
                            reference

    options:
      --folder {export_source,source,build,metadata}
                            Path to show.
    ```
    """).lstrip()

GLOBAL = textwrap.dedent("""
    # global.conf

    ``` text
    $ conan config list
    core.cache:storage_path: Absolute path where the packages and database are stored
    tools.cmake.cmaketoolchain:generator: User defined CMake generator to use instead of default
    ```
    """).lstrip()

TOOLCHAIN = textwrap.dedent("""
    # CMakeToolchain

    ### conf

    - **tools.cmake.cmaketoolchain:toolchain_file** user toolchain file.
    - **tools.build:cxxflags** list of extra C++ flags.
    """).lstrip()

ATTRS = textwrap.dedent("""
    # Attributes

    ## Package reference

    ### name

    ### exports_sources

    ### build_policy, upload_policy
    """).lstrip()

METHOD = "# package_info()\n\nThe `package_info()` method is the one responsible.\n"


class Set_conan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = {
            "reference/commands/install.html": ({}, INSTALL),
            "reference/commands/cache.html": ({}, CACHE),
            "reference/config_files/global_conf.html": ({}, GLOBAL),
            "reference/tools/cmake/cmaketoolchain.html": ({}, TOOLCHAIN),
            "reference/conanfile/attributes.html": ({}, ATTRS),
            "reference/conanfile/methods/package_info.html": ({}, METHOD),
        }
        cls.rows = conan_site_symbols.extra_symbols(cls.built)
        cls.by = {}
        for n, k, rel, line in cls.rows:
            cls.by.setdefault(n, []).append((k, rel, line))

    def line_of(self, name):
        k, rel, line = self.by[name][0]
        md = self.built[rel[:-3] + ".html"][1]
        return md.split("\n")[line - 1]

    def test_cli_commands_and_options(self):
        for n in ("conan install", "conan install -f", "conan install --format", "conan install -v",
                  "conan install -b", "conan install --build", "conan install -pr:b",
                  "conan install --profile:build", "conan install --lockfile-partial",
                  "conan cache path", "conan cache path --folder"):
            self.assertIn(n, self.by, n)
        self.assertNotIn("conan install -h", self.by)
        self.assertNotIn("conan install --help", self.by)
        self.assertEqual(self.by["conan install"][0][0], "cli:command")
        self.assertEqual(self.by["conan install --build"][0][0], "cli:option")
        self.assertIn("--build BUILD", self.line_of("conan install --build"))
        self.assertTrue(self.line_of("conan install").startswith("usage: conan install"))
        # a command run in an example is not a help block
        self.assertFalse([n for n in self.by if "--build=missing" in n])

    def test_group_heading_command(self):
        self.assertEqual(self.by["conan cache"], [("cli:command", "reference/commands/cache.md", 1)])
        self.assertEqual(len(self.by["conan cache path"]), 1)    # the usage line only

    def test_conf_keys(self):
        self.assertEqual(self.by["tools.cmake.cmaketoolchain:generator"][0][:2],
                         ("conf", "reference/config_files/global_conf.md"))
        self.assertIn("core.cache:storage_path", self.by)
        self.assertIn("tools.cmake.cmaketoolchain:generator:", self.line_of("tools.cmake.cmaketoolchain:generator"))
        self.assertEqual(self.by["tools.build:cxxflags"][0][:2], ("conf", "reference/tools/cmake/cmaketoolchain.md"))

    def test_conanfile_members(self):
        self.assertEqual(self.by["package_info()"][0], ("conanfile:method", "reference/conanfile/methods/package_info.md", 1))
        self.assertIn("conanfile.package_info()", self.by)
        for n in ("conanfile.name", "conanfile.exports_sources", "conanfile.build_policy", "conanfile.upload_policy"):
            self.assertEqual(self.by[n][0][0], "conanfile:attribute", n)
        self.assertNotIn("conanfile.package reference", self.by)

    def test_every_row_line_shows_its_name(self):
        for n, _k, rel, line in self.rows:
            text = self.built[rel[:-3] + ".html"][1].split("\n")[line - 1]
            short = re.split(r"[.:\s]", n)[-1].replace("()", "")
            self.assertIn(short, text, n)

    # ── docsbuild wiring ──
    def test_recipe_opts(self):
        recipe, selector, copts, _cl = docsbuild.site_recipe("conan")
        self.assertEqual(recipe.get("kind"), "site")
        self.assertEqual(selector, ["div[itemprop=articleBody]"])
        self.assertIn("sphinx=python", copts)
        self.assertNotIn("skip=", copts)          # driver opts never reach webextract
        self.assertNotIn("sitesyms=", copts)
        self.assertEqual(docsbuild.site_skip("conan"), {"404.html"})
        self.assertEqual(docsbuild.site_opts("conan").get("sitesyms"), "conan_site_symbols.py")

    def test_hook_dedups(self):
        rows = ["conan install\tcli:command\treference/commands/install.md\t5\n"]
        got = docsbuild.site_hook_symbols("conan", self.built, rows)
        self.assertFalse([r for r in got if r.startswith("conan install\tcli:command\t")])
        self.assertTrue([r for r in got if r.startswith("conan install --build\t")])
        self.assertEqual(docsbuild.site_hook_symbols("python", self.built, []), [])


def nvim_lua(code):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(vim.fn.stdpath("config"))\n' + code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], capture_output=True, text=True,
                           timeout=300, cwd=NVIM_CFG)
        return p.stdout + p.stderr
    finally:
        os.remove(path)


class Provider_conan(unittest.TestCase):
    def test_provider_and_versions(self):
        out = nvim_lua("""
local s = require("config.docs")._sites.conan
io.stdout:write(vim.json.encode({ v = s.versions, src = s.source("2.35")[1].base, label = s.label }))
""")
        j = json.loads(out[out.index("{"):])
        v = j["v"]
        self.assertEqual(v[0], "2.35")
        self.assertEqual(v[-1], "2.0")
        self.assertEqual(len(v), 36)
        self.assertEqual(v, sorted(v, key=lambda x: [int(p) for p in x.split(".")], reverse=True))
        self.assertEqual(j["src"], "https://docs.conan.io/2.35/")
        lua = read(os.path.join(NVIM_CFG, "lua/config/docs.lua"))
        self.assertIn('{ name = "Conan 2 (C/C++ package manager)", key = "conan"', lua)


@unittest.skipUnless(SITE, "no Conan version built")
class Library_conan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = [l.rstrip("\n").split("\t") for l in read(os.path.join(SITE, "index.tsv")).split("\n") if l]
        cls.syms = [l.split("\t") for l in read(os.path.join(SITE, "symbols.tsv")).split("\n") if l]

    def test_pages_and_sections(self):
        rels = {r[2] for r in self.idx}
        self.assertGreaterEqual(len(rels), 380)
        self.assertNotIn("404.md", rels)
        for want in ("introduction.md", "installation.md", "tutorial.md", "reference/commands/install.md",
                     "reference/conanfile/methods/package_info.md", "reference/conanfile/attributes.md",
                     "reference/conanfile_txt.md", "reference/tools/cmake/cmaketoolchain.md",
                     "reference/tools/files/basic.md", "reference/tools/gnu/autotoolstoolchain.md",
                     "reference/tools/meson/mesontoolchain.md", "reference/tools/microsoft/msbuild.md",
                     "reference/config_files/global_conf.md", "reference/config_files/profiles.md",
                     "reference/config_files/settings.md", "reference/binary_model.md",
                     "reference/conan_server.md", "integrations/cmake.md", "integrations/bazel.md",
                     "integrations/premake.md", "integrations/xcode.md", "knowledge/faq.md",
                     "devops/devops.md"):
            self.assertIn(want, rels)
        secs = []
        for s, _t, _r in self.idx:
            if s not in secs:
                secs.append(s)
        for s in ("Introduction", "Installation", "Tutorial", "Devops guide", "Integrations", "Examples",
                  "Reference", "Knowledge"):
            self.assertIn(s, secs)

    def test_symbols(self):
        names = {r[0] for r in self.syms}
        for n in ("package_info()", "conanfile.package_info()", "conan install", "conan install --build",
                  "conan config install", "tools.cmake.cmaketoolchain:generator", "conanfile.exports_sources",
                  "conan.tools.cmake.toolchain.toolchain.CMakeToolchain", "conan.tools.files.get"):
            self.assertIn(n, names, n)
        for n, _k, rel, line in self.syms:
            lines = read(os.path.join(SITE, rel)).split("\n")
            self.assertLessEqual(int(line), len(lines), n)

    def test_lint_must_be_zero(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as fh:
            js = fh.name
        try:
            subprocess.run([sys.executable, os.path.join(TOOLS, "docs_lint.py"), "--site", SITE, "--json", js],
                           capture_output=True, timeout=900)
            rep = json.loads(read(js))
        finally:
            os.remove(js)
        for name, s in rep["sets"].items():
            for k in rep["must_be_zero"]:
                self.assertEqual(s["counts"].get(k, 0), 0, "%s %s" % (name, k))

    def test_search_lands(self):
        cases = [("package_info", "reference/conanfile/methods/package_info.md"),
                 ("conan install --build=missing", "reference/commands/install.md"),
                 ("tools.cmake.cmaketoolchain:generator", "reference/config_files/global_conf.md"),
                 ("tools.cmake.cmaketoolchain:generator", "reference/tools/cmake/cmaketoolchain.md")]
        out = nvim_lua("""
local d = require("config.docs")
local res = {}
for _, q in ipairs(vim.json.decode(%s)) do
  res[#res + 1] = vim.fn.system({ "sh", "-c", (d._grep_cmd(q, %s)) })
end
io.stdout:write(vim.json.encode(res))
""" % (json.dumps(json.dumps([c[0] for c in cases])), json.dumps(SITE)))
        res = json.loads(out[out.index("["):])
        for (q, page), hits in zip(cases, res):
            self.assertIn("/" + page + ":", hits, q)


if __name__ == "__main__":
    unittest.main()
