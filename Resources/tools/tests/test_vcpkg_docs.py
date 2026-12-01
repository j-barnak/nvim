"""vcpkg in :Docs: the Learn pre-pass (vcpkgdocs.py), the tree builder
(vcpkg_docs_build.py), the docsbuild `mdrepo` site wiring, the docs.lua
provider, and the built tree on disk.

    python3 -m unittest Resources/tools/tests/test_vcpkg_docs.py -v

Set_vcpkg holds the self-contained cases (a synthetic vcpkg-docs checkout in a
temporary directory; no network), so docsbuild's tests gate runs them on
every `update vcpkg`. Library_vcpkg checks the live tree
(<data>/vcpkg/current/site) and is skipped when it was never built.
"""
import json
import os
import re
import shutil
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
import vcpkgdocs  # noqa: E402
import vcpkg_docs_build  # noqa: E402

DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
SITE = os.path.join(DATA, "vcpkg", "current", "site")


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent(text).lstrip("\n"))
    return p


def fake_repo(root):
    """A small vcpkg-docs checkout using every Learn construct the pass handles."""
    write(root, "includes/experimental.md", """
        > [!NOTE]
        > This section covers an experimental feature of vcpkg which may change or be removed at any time.
        > See [overlay ports](../vcpkg/concepts/overlay-ports.md).
        """)
    write(root, "vcpkg/zone-pivot-groups.json", json.dumps({"groups": [{"id": "shell", "pivots": [
        {"id": "shell-powershell", "title": "PowerShell"}, {"id": "shell-cmd", "title": "CMD"},
        {"id": "shell-bash", "title": "Bash"}]}]}))
    write(root, "vcpkg/TOC.yml", """
        - name: vcpkg documentation
          href: index.yml
        - name: Get started
          items:
          - name: Tutorial
            href: get_started/tutorial.md
        - name: Reference
          items:
          - name: Command-Line
            items:
            - name: vcpkg install
              href: commands/install.md
          - name: Portfile functions
            items:
            - name: vcpkg_cmake_configure
              href: maintainers/functions/vcpkg_cmake_configure.md
            - name: Internal
              items:
              - name: z_vcpkg_apply_patches
                href: maintainers/functions/internal/z_vcpkg_apply_patches.md
        - name: Glossary
          href: concepts/glossary.md
        - name: Resources
          items:
          - name: vcpkg website
            href: https://vcpkg.io/
        """)
    write(root, "vcpkg/index.yml", """
        ### YamlMime:Landing
        title: vcpkg documentation
        summary: vcpkg is a cross-platform C/C++ package manager.
        landingContent:
          - title: Get started
            linkLists:
              - linkListType: quickstart
                links:
                  - text: The tutorial
                    url: get_started/tutorial.md
        """)
    write(root, "vcpkg/examples/snippets/CMakeLists.txt", "cmake_minimum_required(VERSION 3.10)\n"
          "project(HelloWorld)\n\n  find_package(fmt CONFIG REQUIRED)\n")
    write(root, "vcpkg/get_started/includes/setup.md", """
        Run [the bootstrap](../../commands/install.md#options):

        ```console
        git clone https://github.com/microsoft/vcpkg.git
        ```
        """)
    write(root, "vcpkg/get_started/tutorial.md", """
        ---
        title: Tutorial
        description: hidden metadata
        zone_pivot_groups: shell
        ---
        # Tutorial: build it

        1. Set up

            [!INCLUDE [setup](includes/setup.md)]

        2. Bootstrap

            ::: zone pivot="shell-cmd"

            ```console
            bootstrap-vcpkg.bat
            ```

            ::: zone-end
            ::: zone pivot="shell-powershell"

            ```console
            .\\bootstrap-vcpkg.bat
            ```

            ::: zone-end
            :::zone pivot="shell-bash"

            ```console
            ./bootstrap-vcpkg.sh
            ```

            :::zone-end

        :::code language="CMake" source="../examples/snippets/CMakeLists.txt":::

        :::image type="complex" source="../resources/diagram.png" alt-text="A diagram":::
        Ports come from the registry.
        :::image-end:::

        ## <a name="editor"></a> :::no-loc text="EDITOR":::

        > [!div class="checklist"]
        > * Create a project
        > * Install packages

        > [!div class="nextstepaction"]
        > [Next: the glossary](../concepts/glossary.md)

        See [Azure](/azure/storage/), [glossary](/vcpkg/concepts/glossary#terms),
        [install](https://learn.microsoft.com/en-us/vcpkg/commands/install), and the port
        spec `curl[http2](!windows)`.

        ```PowerShell
        $env:VCPKG_ROOT = "C:\\vcpkg"
        ```
        """)
    write(root, "vcpkg/commands/install.md", """
        ---
        title: vcpkg install
        ---
        # vcpkg install

        [!INCLUDE [experimental](../../includes/experimental.md)]

        ## Options

        ### <a name="allow-unsupported"></a> `--allow-unsupported`

        Instead of stopping on an unsupported port, continue with a warning.

        ### `--x-buildtrees-root=<path>`

        Where builds go.
        """)
    write(root, "vcpkg/maintainers/functions/vcpkg_cmake_configure.md", """
        # vcpkg_cmake_configure

        Configure a CMake-based project.

        ## Usage

        ```cmake
        vcpkg_cmake_configure(SOURCE_PATH <source-path>)
        ```

        ## Parameters

        ### SOURCE_PATH

        The source.

        ### OPTIONS_RELEASE, OPTIONS_DEBUG

        Per configuration.
        """)
    write(root, "vcpkg/maintainers/functions/internal/z_vcpkg_apply_patches.md", """
        # z_vcpkg_apply_patches

        **Only for internal use in vcpkg helpers.**
        """)
    write(root, "vcpkg/concepts/glossary.md", """
        # Glossary

        ## Terms

        ### Triplet

        A triplet names a target.
        """)
    write(root, "vcpkg/users/triplets.md", """
        # Triplet variables

        ### VCPKG_TARGET_ARCHITECTURE

        The target architecture.
        """)
    write(root, "vcpkg/reference/vcpkg-json.md", """
        # vcpkg.json Reference

        ### <a id="builtin-baseline"></a> `"builtin-baseline"`

        A shortcut.

        ### <a name="dependency-host"></a> [Dependency][]: `"host"`

        A host dependency.

        ### `"version"`, `"version-semver"`

        Versions.

        [Dependency]: #dependency-host
        """)
    return root


class Set_vcpkg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="vcpkg-test-")
        cls.repo = fake_repo(os.path.join(cls.tmp, "repo"))
        cls.site = vcpkgdocs.Site(cls.repo)
        p = os.path.join(cls.repo, "vcpkg/get_started/tutorial.md")
        with open(p, encoding="utf-8") as fh:
            cls.tut = vcpkgdocs.prepass(fh.read(), p, cls.site)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ── the pre-pass ──
    def test_front_matter_dropped(self):
        self.assertTrue(self.tut.startswith("# Tutorial: build it"))
        self.assertNotIn("hidden metadata", self.tut)

    def test_include_inlined_indented_and_rebased(self):
        self.assertIn("    Run [the bootstrap](../commands/install.md#options):", self.tut)
        self.assertIn("    ```bash\n    git clone https://github.com/microsoft/vcpkg.git\n    ```", self.tut)
        self.assertNotIn("[!INCLUDE", self.tut)

    def test_include_from_repo_root_rebased(self):
        p = os.path.join(self.repo, "vcpkg/commands/install.md")
        md = vcpkgdocs.prepass(open(p, encoding="utf-8").read(), p, self.site)
        self.assertIn("> This section covers an experimental feature", md)
        self.assertIn("[overlay ports](https://learn.microsoft.com/en-us/vcpkg/concepts/overlay-ports)", md)

    def test_zones_labelled_and_console_language(self):
        for label, lang, cmd in (("CMD", "bat", "bootstrap-vcpkg.bat"),
                                 ("PowerShell", "powershell", ".\\bootstrap-vcpkg.bat"),
                                 ("Bash", "bash", "./bootstrap-vcpkg.sh")):
            self.assertRegex(self.tut, r"    \*\*%s\*\*\n\n    ```%s\n    %s\n" % (
                label, lang, re.escape(cmd)))
        self.assertNotIn("zone", self.tut)

    def test_code_include_byte_exact(self):
        self.assertIn("```cmake\ncmake_minimum_required(VERSION 3.10)\nproject(HelloWorld)\n\n"
                      "  find_package(fmt CONFIG REQUIRED)\n```", self.tut)

    def test_complex_image_and_description(self):
        self.assertIn("![A diagram](https://learn.microsoft.com/en-us/vcpkg/resources/diagram.png)\n\n"
                      "Ports come from the registry.", self.tut)
        self.assertNotIn(":::image", self.tut)

    def test_noloc_and_div(self):
        self.assertIn('## <a name="editor"></a> EDITOR', self.tut)
        self.assertIn("\n* Create a project\n* Install packages\n", self.tut)
        self.assertIn("\n[Next: the glossary](../concepts/glossary.md)\n", self.tut)
        self.assertNotIn("[!div", self.tut)

    def test_links_settled_code_untouched(self):
        self.assertIn("[Azure](https://learn.microsoft.com/en-us/azure/storage/)", self.tut)
        self.assertIn("[glossary](../concepts/glossary.md#terms)", self.tut)
        self.assertIn("[install](../commands/install.md)", self.tut)
        self.assertIn("`curl[http2](!windows)`", self.tut)

    def test_fence_languages(self):
        self.assertIn("```powershell\n$env:VCPKG_ROOT", self.tut)
        self.assertEqual(vcpkgdocs.lang_name("Console"), "bash")
        self.assertEqual(vcpkgdocs.lang_name("no-highlight"), "text")
        self.assertEqual(vcpkgdocs.lang_name("C++"), "cpp")
        self.assertEqual(vcpkgdocs.lang_name("YAML"), "yaml")

    # ── the builder ──
    def test_toc_order_and_sections(self):
        rows = vcpkg_docs_build.toc_rows(self.site)
        self.assertEqual(rows, [
            ("(top)", "vcpkg documentation", "index.md"),
            ("Get started", "Tutorial", "get_started/tutorial.md"),
            ("Reference / Command-Line", "vcpkg install", "commands/install.md"),
            ("Reference / Portfile functions", "vcpkg_cmake_configure",
             "maintainers/functions/vcpkg_cmake_configure.md"),
            ("Reference / Portfile functions", "z_vcpkg_apply_patches",
             "maintainers/functions/internal/z_vcpkg_apply_patches.md"),
            ("Glossary", "Glossary", "concepts/glossary.md"),
        ])

    def test_full_build(self):
        out = os.path.join(self.tmp, "out")
        rc = vcpkg_docs_build.main(["x", self.repo, out, "--jobs", "2"])
        self.assertEqual(rc, 0)
        idx = [l.rstrip("\n").split("\t") for l in open(os.path.join(out, "index.tsv"), encoding="utf-8")]
        self.assertEqual(idx[0], ["(top)", "vcpkg documentation", "index.md"])
        self.assertEqual(idx[-2:], [["Other pages", "vcpkg.json Reference", "reference/vcpkg-json.md"],
                                    ["Other pages", "Triplet variables", "users/triplets.md"]])
        page = open(os.path.join(out, "get_started/tutorial.md"), encoding="utf-8").read()
        # callouts, fences with languages, the link to another page
        self.assertNotIn(":::", page)
        self.assertIn("``` bat\n    bootstrap-vcpkg.bat", page)
        anc = open(os.path.join(out, "get_started/tutorial.anc"), encoding="utf-8").read()
        self.assertRegex(anc, r"(?m)^editor\t\d+$")
        inst = open(os.path.join(out, "commands/install.md"), encoding="utf-8").read()
        self.assertIn("> [!NOTE]\n> This section covers an experimental feature", inst)
        self.assertIn("### `--allow-unsupported`", inst)
        landing = open(os.path.join(out, "index.md"), encoding="utf-8").read()
        self.assertIn("- [The tutorial](get_started/tutorial.md)", landing)
        syms = {}
        for l in open(os.path.join(out, "symbols.tsv"), encoding="utf-8"):
            n, k, rel, line = l.rstrip("\n").split("\t")
            syms[n] = (k, rel, int(line))
        want = {
            "vcpkg install": "cli:command", "vcpkg install --allow-unsupported": "cli:option",
            "vcpkg install --x-buildtrees-root": "cli:option",
            "vcpkg_cmake_configure": "cmake:function", "vcpkg_cmake_configure SOURCE_PATH": "cmake:param",
            "vcpkg_cmake_configure OPTIONS_DEBUG": "cmake:param", "z_vcpkg_apply_patches": "cmake:function",
            "builtin-baseline": "json:field", "Dependency.host": "json:field", "version-semver": "json:field",
            "VCPKG_TARGET_ARCHITECTURE": "triplet:var",
        }
        for n, k in want.items():
            self.assertIn(n, syms)
            self.assertEqual(syms[n][0], k, n)
            kind, rel, line = syms[n]
            text = open(os.path.join(out, rel), encoding="utf-8").read().split("\n")[line - 1]
            self.assertIn(re.split(r"[.\s]", n)[-1].lower(), text.replace("\\", "").lower(), n)

    # ── wiring ──
    def test_recipe_row(self):
        recipe = docsbuild.site_recipe("vcpkg")[0]
        self.assertEqual(recipe.get("mode"), "mdrepo")
        self.assertEqual(docsbuild.site_opts("vcpkg").get("builder"), "vcpkg_docs_build.py")
        self.assertTrue(recipe.get("source", "").startswith("https://github.com/microsoft/vcpkg-docs"))

    def test_builder_dependencies_hashed(self):
        deps = docsbuild._local_imports(os.path.join(TOOLS, "vcpkg_docs_build.py"))
        self.assertIn("vcpkgdocs.py", deps)
        self.assertIn("mdrepo_polish.py", deps)
        self.assertNotIn("docsbuild.py", deps)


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


class Provider_vcpkg(unittest.TestCase):
    def test_provider_and_site_spec(self):
        out = nvim_lua("""
local d = require("config.docs")
local s = d._sites.vcpkg
io.stdout:write(vim.json.encode({ label = s.label, versions = s.versions,
  src = s.source("current")[1].base, none = #s.source("x"),
  conan = d._sites.conan and d._sites.conan.versions[1] }))
""")
        j = json.loads(out[out.index("{"):])
        self.assertEqual(j["versions"], ["current"])
        self.assertEqual(j["src"], "https://github.com/microsoft/vcpkg-docs")
        self.assertEqual(j["none"], 0)
        with open(os.path.join(NVIM_CFG, "lua/config/docs.lua"), encoding="utf-8") as fh:
            lua = fh.read()
        self.assertIn('{ name = "vcpkg (C/C++ package manager)", key = "vcpkg"', lua)
        self.assertLessEqual(len("vcpkg (C/C++ package manager)"), 54)


@unittest.skipUnless(os.path.exists(os.path.join(SITE, "index.tsv")), "vcpkg docs not built")
class Library_vcpkg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = [l.rstrip("\n").split("\t") for l in open(os.path.join(SITE, "index.tsv"), encoding="utf-8")]
        cls.syms = [l.rstrip("\n").split("\t") for l in open(os.path.join(SITE, "symbols.tsv"), encoding="utf-8")]

    def test_every_page_of_the_repo(self):
        self.assertGreaterEqual(len(self.idx), 200)
        rels = {r[2] for r in self.idx}
        for r in rels:
            self.assertTrue(os.path.exists(os.path.join(SITE, r)), r)
        for want in ("commands/install.md", "reference/vcpkg-json.md", "users/triplets.md",
                     "maintainers/functions/vcpkg_from_github.md", "users/config-environment.md",
                     "reference/binarycaching.md", "users/assetcaching.md", "consume/manifest-mode.md",
                     "consume/classic-mode.md", "concepts/overlay-ports.md", "maintainers/registries.md",
                     "users/versioning.md", "users/buildsystems/cmake-integration.md",
                     "troubleshoot/build-failures.md"):
            self.assertIn(want, rels)
        secs = []
        for s, _t, _r in self.idx:
            if s not in secs:
                secs.append(s)
        self.assertEqual(secs[:3], ["(top)", "Get started", "Consume packages"])
        self.assertIn("Reference / Command-Line", secs)
        self.assertIn("Reference / Portfile functions", secs)
        self.assertEqual(secs[-1], "Other pages")

    def test_symbols(self):
        names = {r[0]: r for r in self.syms}
        for n in ("vcpkg_cmake_configure", "vcpkg_from_github", "vcpkg_copy_pdbs", "vcpkg_cmake_install",
                  "VCPKG_TARGET_TRIPLET", "VCPKG_TARGET_ARCHITECTURE", "VCPKG_ROOT", "VCPKG_BINARY_SOURCES",
                  "builtin-baseline", "vcpkg install", "vcpkg install --allow-unsupported", "x-aws",
                  "x-azurl", "--triplet", "VCPKG_POLICY_EMPTY_PACKAGE", "vcpkg_cmake_configure SOURCE_PATH",
                  "Registry.baseline", "overlay-ports"):
            self.assertIn(n, names, n)
        for n, _k, rel, line in self.syms:
            lines = open(os.path.join(SITE, rel), encoding="utf-8").read().split("\n")
            self.assertLessEqual(int(line), len(lines), n)
            short = re.split(r"[.:\s]", n)[-1].lower()
            self.assertIn(short, lines[int(line) - 1].replace("\\", "").lower(), n)

    def test_no_learn_residue(self):
        bad = re.compile(r":::|\[!INCLUDE|\[!div|zone pivot|^---$")
        for _s, _t, rel in self.idx:
            fence = False
            for ln in open(os.path.join(SITE, rel), encoding="utf-8"):
                if re.match(r"\s*(```|~~~)", ln):
                    fence = not fence
                elif not fence:
                    self.assertIsNone(bad.search(ln), "%s: %s" % (rel, ln))

    def test_lint_must_be_zero(self):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as fh:
            js = fh.name
        try:
            subprocess.run([sys.executable, os.path.join(TOOLS, "docs_lint.py"), "--site", SITE, "--json", js],
                           capture_output=True, timeout=600)
            rep = json.load(open(js))
        finally:
            os.remove(js)
        for name, s in rep["sets"].items():
            for k in rep["must_be_zero"]:
                self.assertEqual(s["counts"].get(k, 0), 0, "%s %s" % (name, k))

    def test_search_lands(self):
        cases = [("vcpkg_cmake_configure", "maintainers/functions/vcpkg_cmake_configure.md"),
                 ("VCPKG_TARGET_TRIPLET", "users/buildsystems/cmake-integration.md"),
                 ("builtin-baseline", "reference/vcpkg-json.md"),
                 ("--allow-unsupported", "commands/install.md"),
                 ("x-script", "users/assetcaching.md")]
        out = nvim_lua("""
local d = require("config.docs")
local res = {}
for _, q in ipairs(vim.json.decode(%s)) do
  local cmd = d._grep_cmd(q, %s)
  res[#res + 1] = vim.fn.system({ "sh", "-c", cmd })
end
io.stdout:write(vim.json.encode(res))
""" % (json.dumps(json.dumps([c[0] for c in cases])), json.dumps(SITE)))
        res = json.loads(out[out.index("["):])
        for (q, page), hits in zip(cases, res):
            self.assertIn("/" + page + ":", hits, q)


if __name__ == "__main__":
    unittest.main()
