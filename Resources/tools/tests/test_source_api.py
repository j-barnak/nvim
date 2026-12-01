"""Source-header API sets of the C libraries (source_api_build.py, "ext" mode).

    <data>/<project>/<tag>/api/<header>.md + index.tsv + symbols.tsv

for libbpf, Unicorn, Capstone, Keystone, EDK II MdePkg (provider "uefi") and
the Xen public headers, each reached from its provider's version menu as
"Source API (headers)". For every project, at each version built on disk:
  * pages exist and index.tsv lists them;
  * the names a reader looks for first are rows of symbols.tsv, and each row
    points at a line of its page that names it;
  * :DocsGrep scoped to the API tree (require("config.docs")._grep_cmd(name,
    api_dir), the command the picker runs) finds the name on that page.
Plus the builder rules: a signature is a heading holding ONE code span, an
undocumented public declaration is still listed, doxygen tags become items.

Build the sets with
    python3 Resources/tools/source_api_build.py <project> <tag>
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
NVIM_CFG = os.path.dirname(os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)
DATA = os.path.abspath(os.path.expanduser(os.environ.get("NVIM_DOCS_DATA") or os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nvim", "docs")))

# project -> (names that must be indexed and found, the page each lives on)
EXPECT = {
    "libbpf": {"bpf_object__open_file": "libbpf.h.md", "bpf_map__fd": "libbpf.h.md",
               "bpf_object__load": "libbpf.h.md", "btf__new": "btf.h.md",
               "bpf_map_create": "bpf.h.md", "bpf_map_lookup_elem": None,
               "LIBBPF_OPTS": "libbpf_common.h.md"},
    "unicorn": {"uc_open": "unicorn/unicorn.h.md", "uc_emu_start": "unicorn/unicorn.h.md",
                "uc_mem_map": "unicorn/unicorn.h.md", "uc_engine": "unicorn/unicorn.h.md",
                "UC_ARCH_X86": "unicorn/unicorn.h.md", "UC_X86_REG_RAX": "unicorn/x86.h.md"},
    "capstone": {"cs_open": "capstone/capstone.h.md", "cs_disasm": "capstone/capstone.h.md",
                 "cs_insn": "capstone/capstone.h.md", "cs_detail": "capstone/capstone.h.md",
                 "cs_free": "capstone/capstone.h.md", "x86_insn": "capstone/x86.h.md",
                 "X86_INS_MOV": "capstone/x86.h.md", "cs_arm64": "capstone/arm64.h.md"},
    "keystone": {"ks_asm": "keystone/keystone.h.md", "ks_open": "keystone/keystone.h.md",
                 "ks_engine": "keystone/keystone.h.md", "KS_ARCH_X86": "keystone/keystone.h.md"},
    "uefi": {"EFI_BOOT_SERVICES": "Uefi/UefiSpec.h.md", "EFI_SYSTEM_TABLE": "Uefi/UefiSpec.h.md",
             "EFI_RUNTIME_SERVICES": "Uefi/UefiSpec.h.md", "EFI_ALLOCATE_PAGES": "Uefi/UefiSpec.h.md",
             "EFI_SIMPLE_TEXT_OUTPUT_PROTOCOL": "Protocol/SimpleTextOut.h.md",
             "EFI_TEXT_STRING": "Protocol/SimpleTextOut.h.md", "EFI_STATUS": None,
             "AllocatePool": "Library/MemoryAllocationLib.h.md"},
    "xen": {"HYPERVISOR_event_channel_op": "event_channel.h.md",
            "HYPERVISOR_grant_table_op": "grant_table.h.md",
            "evtchn_alloc_unbound": "event_channel.h.md", "EVTCHNOP_send": "event_channel.h.md",
            "__HYPERVISOR_event_channel_op": "xen.h.md", "shared_info": "xen.h.md",
            "vcpu_info": "xen.h.md"},
    # kernel-doc projects: plain "/* */" comments above a declaration count
    # (include/qapi/error.h), every public declaration is listed
    "qemu": {"error_setg": "qapi/error.h.md", "error_propagate": "qapi/error.h.md",
             "error_setg_errno": "qapi/error.h.md", "error_free": "qapi/error.h.md",
             "qemu_plugin_num_vcpus": None, "qemu_plugin_hwaddr_device_name": None,
             "qemu_plugin_register_vcpu_tb_trans_cb": None,
             "MachineClass": None, "TYPE_MACHINE": None,     # hw/boards.h before v11
             "object_new": "qom/object.h.md"},
    "linux": {"kmalloc": "include/linux/slab.h.md", "pm_runtime_get_sync": "include/linux/pm_runtime.h.md",
              "devm_kzalloc": None, "list_add": "include/linux/list.h.md"},
}
CLIBS = ["libbpf", "unicorn", "capstone", "keystone", "uefi", "xen"]
QEMU_REPOS = os.path.join(os.path.expanduser("~/.cache/nvim/docs-html"), "repos", "qemu-api")


def api_dirs(project):
    """Every built API tree of a project, newest version first."""
    out = [p for p in glob.glob(os.path.join(DATA, project, "*", "api"))
           if os.path.exists(os.path.join(p, "symbols.tsv"))]
    return sorted(out, key=os.path.getmtime, reverse=True)


def read_symbols(api):
    rows = []
    with open(os.path.join(api, "symbols.tsv"), encoding="utf-8") as fh:
        for ln in fh:
            parts = ln.rstrip("\n").split("\t")
            if len(parts) == 4:
                rows.append((parts[0], parts[1], parts[2], int(parts[3])))
    return rows


def grep_cmds(pairs):
    """[(name, api_dir)] -> the :DocsGrep command line for each, one nvim."""
    fd, path = tempfile.mkstemp(suffix=".lua")
    with os.fdopen(fd, "w") as fh:
        fh.write("""
vim.opt.rtp:prepend(vim.fn.stdpath("config"))
local d = require("config.docs")
local q = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do res[i] = (d._grep_cmd(e[1], e[2], nil)) end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps(pairs)))
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, errors="replace", timeout=120)
    finally:
        os.unlink(path)
    return json.loads(p.stdout)


class SourceApiSets(unittest.TestCase):
    def check_project(self, project):
        dirs = api_dirs(project)
        self.assertTrue(dirs, "%s: no API set built under %s/%s/<tag>/api "
                        "(python3 Resources/tools/source_api_build.py %s <tag>)" % (project, DATA, project, project))
        for api in dirs:
            with self.subTest(api=api):
                pages = [p for p in glob.glob(os.path.join(api, "**", "*.md"), recursive=True)]
                self.assertGreater(len(pages), 0, api)
                with open(os.path.join(api, "index.tsv"), encoding="utf-8") as fh:
                    listed = {l.rstrip("\n").split("\t")[2] for l in fh if l.count("\t") == 2}
                self.assertEqual(listed, {os.path.relpath(p, api) for p in pages}, "index.tsv vs pages")
                rows = read_symbols(api)
                by_name = {}
                for r in rows:
                    by_name.setdefault(r[0], []).append(r)
                pairs = []
                for name, page in EXPECT[project].items():
                    self.assertTrue(name in by_name, "%s missing from %s/symbols.tsv" % (name, api))
                    hits = by_name[name]
                    if page:
                        self.assertIn(page, [h[2] for h in hits], "%s not indexed on %s" % (name, page))
                    for _n, _k, rel, line in hits:
                        with open(os.path.join(api, rel), encoding="utf-8") as fh:
                            text = fh.read().split("\n")
                        self.assertLessEqual(line, len(text), "%s: line %d past the end of %s" % (name, line, rel))
                        self.assertIn(name.lower(), text[line - 1].lower(),
                                      "%s: line %d of %s does not name it: %r" % (name, line, rel, text[line - 1]))
                    pairs.append([name, api])
                for (name, _), cmd in zip(pairs, grep_cmds(pairs)):
                    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True,
                                       errors="replace", timeout=120)
                    files = {l.split(":", 1)[0] for l in p.stdout.split("\n") if l}
                    want = {os.path.join(api, h[2]) for h in by_name[name]}
                    self.assertTrue(files & want or any(f.endswith(tuple(h[2] for h in by_name[name])) for f in files),
                                    "%s: :DocsGrep in %s does not reach its page %s (got %s)"
                                    % (name, api, sorted(want), sorted(files)[:5]))

    def test_libbpf(self):
        self.check_project("libbpf")

    def test_unicorn(self):
        self.check_project("unicorn")

    def test_capstone(self):
        self.check_project("capstone")

    def test_keystone(self):
        self.check_project("keystone")

    def test_uefi_mdepkg(self):
        self.check_project("uefi")

    def test_xen_public(self):
        self.check_project("xen")

    def test_qemu(self):
        self.check_project("qemu")

    def test_linux(self):
        self.check_project("linux")

    def test_qemu_plugin_api_complete(self):
        """Every QEMU_PLUGIN_API function of the plugin header is a symbol,
        at every version whose source is at hand."""
        import re
        checked = 0
        for api in api_dirs("qemu"):
            tag = os.path.basename(os.path.dirname(api))
            hdr = [h for h in (os.path.join(QEMU_REPOS, tag, "include", d, "qemu-plugin.h")
                               for d in ("plugins", "qemu")) if os.path.exists(h)]
            if not hdr:
                continue
            with open(hdr[0], encoding="utf-8") as fh:
                src = fh.read()
            names = set()
            for m in re.finditer(r"QEMU_PLUGIN_API\b(.*?);", src, re.S):
                if "#define" in src[max(0, m.start() - 20):m.start()]:
                    continue
                mm = re.search(r"(\w+)\s*\(", m.group(1))
                if mm:
                    names.add(mm.group(1))
            syms = {r[0] for r in read_symbols(api)}
            with self.subTest(tag=tag):
                self.assertGreater(len(names), 50)
                self.assertEqual(sorted(names - syms), [], "plugin API functions not indexed at " + tag)
            checked += 1
        self.assertGreater(checked, 0, "no QEMU source tree to check the plugin API against")


LINUX_REPOS = os.path.join(os.path.expanduser("~/.cache/nvim/docs-html"), "repos", "linux-api")


class SourceApiRows(unittest.TestCase):
    """docscheck's rule for API trees: a symbols.tsv row's line shows its
    name, and a name is an identifier declared there."""

    def test_every_row_line_shows_its_name(self):
        import re
        import docsbuild as B
        bad = []
        for project in EXPECT:
            for api in api_dirs(project):
                cache = {}
                for name, kind, rel, line in read_symbols(api):
                    if rel not in cache:
                        if len(cache) > 256:
                            cache.clear()
                        with open(os.path.join(api, rel), encoding="utf-8", errors="replace") as fh:
                            cache[rel] = fh.read().split("\n")
                    ls = cache[rel]
                    text = ls[line - 1] if 1 <= line <= len(ls) else ""
                    if B._short(name).lower() not in B._plain(text) or (
                            kind.startswith("c:") and not re.fullmatch(r"[A-Za-z_]\w*", name)):
                        bad.append("%s: %s (%s) -> %s:%d %r" % (os.path.relpath(api, DATA), name, kind, rel, line, text[:60]))
        self.assertEqual([], bad[:10], "%d rows on a line without their name" % len(bad))

    def test_kernel_doc_name_differs_from_declaration(self):
        """"ecc_aloc_point() - Allocate ECC point." above ecc_alloc_point()
        (fixed upstream later): the row is the declaration's, the stated
        name an alias on a line that shows it; prose ("... (SFS)") is not
        a name."""
        checked = 0
        for api in api_dirs("linux"):
            tag = os.path.basename(os.path.dirname(api))
            src = os.path.join(LINUX_REPOS, tag, "include", "crypto", "internal", "ecc.h")
            rows = {}
            for r in read_symbols(api):
                rows.setdefault(r[0], []).append(r)
            self.assertNotIn("SFS", rows, api)
            if not os.path.exists(src):
                continue
            with open(src, encoding="utf-8", errors="replace") as fh:
                typo = "ecc_aloc_point()" in fh.read()
            with self.subTest(tag=tag):
                self.assertIn("ecc_alloc_point", rows)
                self.assertEqual(rows["ecc_alloc_point"][0][1], "c:function")
                if typo:
                    self.assertIn("ecc_aloc_point", rows)
                    rel, line = rows["ecc_aloc_point"][0][2], rows["ecc_aloc_point"][0][3]
                    with open(os.path.join(api, rel), encoding="utf-8") as fh:
                        self.assertIn("ecc_aloc_point", fh.read().split("\n")[line - 1])
                    checked += 1
        self.assertGreater(checked, 0, "no Linux version with the ecc_aloc_point comment to check")


class SourceApiLinks(unittest.TestCase):
    """No page of any API set has a link with an empty or "#"-only target
    (kernel-doc's "pr_err[_once/_ratelimited]()" read as a link)."""

    def test_no_empty_links(self):
        import re
        empty = re.compile(r"\[[^\]\n]*\]\(\s*#?\s*\)")
        bad = []
        for project in EXPECT:
            for api in api_dirs(project):
                for path in glob.glob(os.path.join(api, "**", "*.md"), recursive=True):
                    fence = None
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        for no, ln in enumerate(fh, 1):
                            m = re.match(r"^(`{3,})", ln)
                            if m and (fence is None or m.group(1) == fence):
                                fence = None if fence else m.group(1)
                                continue
                            if fence:
                                continue
                            prose = re.sub(r"(`+)[^`]*\1", "", ln)
                            if empty.search(prose):
                                bad.append("%s:%d: %s" % (os.path.relpath(path, DATA), no, ln.strip()[:100]))
        self.assertEqual([], bad[:10], "%d empty links" % len(bad))


class SourceApiPages(unittest.TestCase):
    """What the pages look like (ruling 12 and the generic C-library rules)."""

    def page(self, project, rel):
        dirs = api_dirs(project)
        if not dirs:
            self.fail("%s: no API set built" % project)
        with open(os.path.join(dirs[0], rel), encoding="utf-8") as fh:
            return fh.read()

    def test_signature_is_one_code_span_heading(self):
        md = self.page("capstone", "capstone/capstone.h.md")
        self.assertRegex(md, r"\n## `size_t cs_disasm\(csh handle, const uint8_t \*code, size_t code_size, "
                             r"uint64_t address, size_t count, cs_insn \*\*insn\)`\n")
        # the export macros are not part of the signature (the fence keeps them)
        self.assertNotIn("## `CAPSTONE_EXPORT", md)
        self.assertIn("CAPSTONE_EXPORT\nsize_t CAPSTONE_API cs_disasm(", md)

    def test_doxygen_params_and_return(self):
        md = self.page("libbpf", "libbpf.h.md")
        sec = md.split("bpf_object__open_file(const char *path", 1)[1].split("\n## ", 1)[0]
        self.assertIn("- **`path`**: BPF object file path", sec)
        self.assertIn("**Returns:** pointer to the new bpf_object", sec)
        self.assertNotIn("@brief", sec)
        self.assertNotIn("@param", sec)

    def test_retval_list(self):
        md = self.page("uefi", "Uefi/UefiSpec.h.md")
        sec = md.split("(EFIAPI *EFI_ALLOCATE_PAGES)", 1)[1].split("\n## ", 1)[0]
        self.assertIn("- **`EFI_SUCCESS`**: The requested pages were allocated.", sec)
        self.assertIn("- **`Type`**: [in] The type of allocation to perform.", sec)

    def test_plain_comment_above_declaration_is_its_doc(self):
        md = self.page("unicorn", "unicorn/unicorn.h.md")
        sec = md.split("## `uc_err uc_open(uc_arch arch, uc_mode mode, uc_engine **uc)`", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Create new instance of unicorn engine.", sec)
        self.assertIn("- **`arch`**: architecture type", sec)

    def test_undocumented_declarations_listed(self):
        md = self.page("keystone", "keystone/keystone.h.md")
        tail = md.split("## Declarations without a doc comment", 1)[1]
        self.assertIn("### `typedef struct ks_struct ks_engine`", tail)

    def test_xen_hypercall_prototype(self):
        md = self.page("xen", "event_channel.h.md")
        self.assertIn("## `enum neg_errnoval HYPERVISOR_event_channel_op(enum event_channel_op cmd, void *args)`", md)
        md = self.page("xen", "xen.h.md")
        self.assertIn("## `enum neg_errnoval HYPERVISOR_update_va_mapping_otherdomain(", md)


class SourceApiMenus(unittest.TestCase):
    def test_menu_entries(self):
        p = subprocess.run(
            ["nvim", "--headless", "-c",
             "lua local d = require('config.docs'); local m = d._api_menu('xen'); "
             "io.stdout:write(m[1].label .. '|' .. type(m[1].run))", "-c", "qa!"],
            capture_output=True, text=True, timeout=60, cwd=NVIM_CFG)
        self.assertIn("Source API (headers)|function", p.stdout + p.stderr)
        with open(os.path.join(NVIM_CFG, "lua", "config", "docs.lua"), encoding="utf-8") as fh:
            src = fh.read()
        for project in CLIBS:
            self.assertIn('extra_menu = M._api_menu("%s")' % project, src, project)

    def test_builder_knows_every_project(self):
        import source_api_build as sab
        for project in CLIBS:
            self.assertIn(project, sab.PROJECTS)
            self.assertTrue(sab.PROJECTS[project].get("ext"))
        for project in ("qemu", "linux"):
            self.assertTrue(sab.PROJECTS[project].get("plain"))


if __name__ == "__main__":
    unittest.main()
