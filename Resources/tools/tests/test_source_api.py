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
import re
import shutil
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
             "object_new": "qom/object.h.md",
             # QOM type names defined only in .c files
             "TYPE_PCI_BRIDGE_DEV": "qom-types-in-c.md", "TYPE_PXB_HOST": "qom-types-in-c.md"},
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


def rustdoc_names(project, api):
    """Last path parts of the frozen rustdoc set that covers this API set's
    version (libafl-api for libafl <its docs.rs version>), else empty."""
    if project != "libafl":
        return set()
    ver = os.path.basename(os.path.dirname(api))
    sym = os.path.join(NVIM_CFG, "Resources", "docs", "libafl-api", "symbols.tsv")
    out = set()
    if os.path.exists(sym):
        with open(sym, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                c = ln.split("\t")
                if len(c) > 2 and "/%s/" % ver in c[2]:
                    out.add(c[0].split("::")[-1].rstrip("!"))
    return out


# (project, name) -> the first release that has it: older versions on disk
# are not held to it (Capstone 2.x: cs_disasm_ex, no SKIPDATA)
NEW_IN = {("capstone", "cs_disasm"): "3.0", ("capstone", "skipdata_mnem"): "3.0",
          ("capstone", "cs_detail"): "3.0"}


def _older(api, first):
    """Is the version of this api dir before `first` ("3.0")?"""
    if not first:
        return False
    import re
    v = [int(x) for x in re.findall(r"\d+", os.path.basename(os.path.dirname(api)))]
    return bool(v) and v < [int(x) for x in first.split(".")]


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
                rustdoc = rustdoc_names(project, api)
                for name, page in EXPECT[project].items():
                    if name not in by_name and name in rustdoc:
                        # (the source set holds only the items with no rustdoc page -
                        # source_api_extra.build_libafl's `have` filter: at the version
                        # the rustdoc set covers, the item is there)
                        continue
                    if name not in by_name and _older(api, NEW_IN.get((project, name))):
                        continue        # (the release predates the name)
                    self.assertTrue(name in by_name, "%s missing from %s/symbols.tsv" % (name, api))
                    hits = by_name[name]
                    if page:
                        # (an old release keeps its headers one level up: Capstone
                        # 2.x include/capstone.h -> capstone.h.md)
                        self.assertTrue(page in [h[2] for h in hits] or os.path.basename(page) in [h[2] for h in hits],
                                        "%s not indexed on %s" % (name, page))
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
                            kind.startswith("c:") and not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?", name)):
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


class SourceApiMembers(unittest.TestCase):
    """Struct/union members are rows "Struct.member" at the member's line
    (QOM class hooks a device author sets: DeviceClass.realize, vmsd)."""
    CASES = {"qemu": ["DeviceClass.realize", "DeviceClass.vmsd", "MachineClass.default_cpus",
                      "PCIDeviceClass.exit", "PCIDeviceClass.config_read"],
             "linux": ["file_operations.read", "file_operations.unlocked_ioctl", "device.parent"]}

    def test_members_indexed_on_their_line(self):
        for project, names in self.CASES.items():
            for api in api_dirs(project):
                rows = {}
                for r in read_symbols(api):
                    rows.setdefault(r[0], r)
                with self.subTest(api=api):
                    if not any(k == "c:member" for _n, k, _p, _l in rows.values()):
                        self.skipTest("%s predates member rows" % api)
                    for n in names:
                        self.assertIn(n, rows, "%s: %s" % (api, n))
                        _n, kind, rel, line = rows[n]
                        self.assertEqual(kind, "c:member")
                        with open(os.path.join(api, rel), encoding="utf-8") as fh:
                            text = fh.read().split("\n")[line - 1]
                        self.assertRegex(text, r"\b%s\b" % n.split(".")[1], "%s -> %s:%d" % (n, rel, line))


class SourceApiSkipsBuildDirs(unittest.TestCase):
    """The source navigation builds into the tree (kernel_cdb.py: O=<tree>/.cdb/<arch>):
    its generated .c files are no source. v7.2/v7.3 had index rows and pages
    exports/.cdb_x86_64.md ("EXPORT_SYMBOL in .cdb/x86_64/")."""

    def test_dot_dirs_are_not_scanned(self):
        import source_api_build as sab
        saved = sab.P
        tmp = tempfile.mkdtemp(prefix="sab-skip-", dir=os.environ.get("TMPDIR"))
        try:
            sab.P = sab.PROJECTS["linux"]
            for rel in ("lib/a.c", ".cdb/x86_64/lib/raid/tables.c", "fs/.build/gen.c"):
                os.makedirs(os.path.join(tmp, os.path.dirname(rel)), exist_ok=True)
                with open(os.path.join(tmp, rel), "w") as fh:
                    fh.write("int %s(void) { return 0; }\nEXPORT_SYMBOL(%s);\n" % ((os.path.basename(rel)[:-2],) * 2))
            out = sab.linux_extras(tmp, "v7.3")
            self.assertEqual([r[0] for r in out], ["exports/lib.md"])
            self.assertTrue(all(not f.startswith(".") and "/." not in f for f in sab.source_files(tmp)))
        finally:
            sab.P = saved
            shutil.rmtree(tmp, ignore_errors=True)


class AflCminPyOptions(unittest.TestCase):
    """AFL++ before v4.40c has no src/afl-cmin.c: afl-cmin is afl-cmin.py,
    its options an argparse parser. tool-usage.md lists them (v4.33c-v4.35c
    had no --as_queue row)."""

    def test_argparse_options_indexed_on_their_lines(self):
        import source_api_extra as sae
        tmp = tempfile.mkdtemp(prefix="cmin-", dir=os.environ.get("TMPDIR"))
        try:
            with open(os.path.join(tmp, "afl-cmin.py"), "w") as fh:
                fh.write("import argparse\n\nparser = argparse.ArgumentParser()\n"
                         "group = parser.add_argument_group(\"Misc\")\n"
                         "group.add_argument(\n    \"-T\",\n    dest=\"workers\",\n)\n"
                         "group.add_argument(\n    \"--as_queue\",\n    action=\"store_true\",\n)\n"
                         "group.add_argument(\"--no-dedup\", action=\"store_true\")\n"
                         "parser.add_argument(\"exe\", metavar=\"/path/to/target_app\")\n\n"
                         "args = parser.parse_args()\n")
            pg = sae.Page("t", "AFL++", "v4.33c", "u")
            sae.cmin_py_section(pg, tmp, sae.gh("AFLplusplus/AFLplusplus", "v4.33c"))
            md, syms = pg.text()
            lines = md.split("\n")
            got = {n: lines[ln - 1] for n, _k, ln in syms}
            self.assertEqual(sorted(got), ["--as_queue", "--no-dedup", "-T"])
            for n, line in got.items():
                self.assertIn('"%s"' % n, line)
            self.assertIn("afl-cmin.py#L3", md)
            self.assertNotIn("parse_args", md)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SourceApiEnumerators(unittest.TestCase):
    """Every enumerator of a line that lists several (unicorn 1.0.3's x86.h:
    "UC_X86_REG_FPSW, UC_X86_REG_FS, ..., UC_X86_REG_RAX,"), with or without
    "= value", comments between, macro calls in an initializer."""

    def test_multi_enumerator_line(self):
        import source_api_build as sab
        saved = sab.P
        try:
            for proj in ("unicorn", "linux"):
                sab.P = sab.PROJECTS[proj]
                got = sab.enumerators([
                    "typedef enum uc_x86_reg {",
                    "    UC_X86_REG_INVALID = 0,",
                    "    UC_X86_REG_FPSW, UC_X86_REG_FS, /* segment */ UC_X86_REG_GS,",
                    "    UC_X86_REG_IP, UC_X86_REG_RAX = BIT(3, 4), UC_X86_REG_RBP = 1 << 2, // last",
                    "    UC_X86_REG_ENDING",
                    "} uc_x86_reg;"])
                self.assertEqual([n for n, _k in got], [
                    "UC_X86_REG_INVALID", "UC_X86_REG_FPSW", "UC_X86_REG_FS", "UC_X86_REG_GS",
                    "UC_X86_REG_IP", "UC_X86_REG_RAX", "UC_X86_REG_RBP", "UC_X86_REG_ENDING"], proj)
                self.assertEqual(dict(got)["UC_X86_REG_RAX"], 3)
        finally:
            sab.P = saved

    def test_unicorn_103_x86_rax(self):
        api = os.path.join(DATA, "unicorn", "1.0.3", "api")
        if not os.path.exists(os.path.join(api, "symbols.tsv")):
            self.skipTest("no unicorn 1.0.3 set")
        rows = {r[0]: r for r in read_symbols(api)}
        self.assertIn("UC_X86_REG_RAX", rows)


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

    def test_params_and_return(self):
        md = self.page("capstone", "capstone/capstone.h.md")
        sec = md.split("## `size_t cs_disasm(", 1)[1].split("\n## ", 1)[0]
        self.assertIn("- **`code`**: buffer containing raw binary code to be disassembled.", sec)
        self.assertIn("**Returns:** the number of successfully disassembled instructions", sec)
        self.assertNotIn("@return", sec)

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


# ── source_api_extra.py sets (Python/Rust packages, Nyx, AFL++ extras) ──────
# project -> {name: page it must be indexed on (None: any)}; the source-only
# names the oracles listed with no row anywhere before these sets existed
EXTRA_EXPECT = {
    "angr": {"angr.analyses.loop_analysis.LoopAnalysisState": "angr/analyses/loop_analysis.md",
             "angr.project.Project.hook": None, "angr.sim_options": "angr/sim_options.md"},
    "libnyx": {"nyx_config_load": "c-api.md", "nyx_exec": "c-api.md", "NyxProcess": "libnyx/src/lib.rs.md",
               "option_set_reload_mode": "libnyx/src/lib.rs.md", "NyxReturnValue": "libnyx/src/lib.rs.md",
               "cow_primary_size": "config/src/config.rs.md"},
    "kvm-nyx": {"KVM_EXIT_KAFL_ACQUIRE": "kvm-nyx/include/uapi/linux/kvm.h.md",
                "HYPERCALL_KAFL_RAX_ID": "kvm-nyx/include/uapi/linux/kvm.h.md",
                "KVM_VMX_PT_CONFIGURE_CR3": "kvm-nyx/include/uapi/linux/kvm.h.md",
                "KVM_NYX_PT": "kvm-nyx/include/uapi/linux/kvm.h.md"},
    "nyx": {"HYPERCALL_KAFL_GET_PROGRAM": "nyx.h.md", "kAFL_ranges": "nyx.h.md", "enabled": "nyx.h.md",
            "is_nyx_vcpu": "nyx.h.md", "--nyx_net": "packer-options.md", "seed_path": "libnyx-config.md",
            "aux_buffer_size": "qemu-nyx/interface.md", "NYX_DISABLE_BLOCK_COW": "qemu-nyx/interface.md",
            "HYPERCALL_KAFL_MTF": "qemu-nyx/interface.md"},
    "aflpp": {"AFL_CMPLOG": "envs.md", "afl_custom_post_run": "custom-mutator-api.md",
              "afl_custom_fuzz": "custom-mutator-api.md", "--as_queue": "tool-usage.md",
              "afl_state_t": "afl-fuzz.h.md", "MAP_SIZE": "config.h.md"},
    "libafl": {"Accelerator": None, "DefaultDevices": None, "AcquireCommand": None, "IntelPTModule": None},
    # (names every binding has: 1.x/2.0 bindings/python/unicorn/unicorn.py, 2.1 unicorn_py3)
    # the Python binding (the C names are SourceApiSets' EXPECT["capstone"])
    "capstone": {"CsError": None, "cs_disasm_quick": None, "skipdata_mnem": None, "op_find": None},
    "unicorn": {"context_update": None, "emu_start": None, "UcError": None,
                "UNICORN_ENGINE_H": "headers-guards-and-platform.md", "usleep": "headers-guards-and-platform.md"},
}


VERSIONED_EXTRA = ("aflpp", "libafl")


class SourceApiExtraSets(SourceApiSets):
    """The sets source_api_extra.py builds: pages listed in index.tsv, the
    names above indexed on a line that shows them, :DocsGrep scoped to the
    set reaching their page, and no visible markdown escape (ruling 13)."""

    def check_project(self, project):
        global api_dirs
        import source_api_extra as x
        saved, saved_dirs = EXPECT.get(project), api_dirs
        EXPECT[project] = EXTRA_EXPECT[project]
        if project in VERSIONED_EXTRA:
            # names a release added (afl-cmin --as_queue, LibAFL's systemmode
            # items): checked at the version :Docs shows; other versions get
            # the page/index/row checks with the names they have
            api_dirs = lambda p: [a for a in saved_dirs(p) if os.path.basename(os.path.dirname(a)) == x.VERSIONS[p]]  # noqa: E731
        try:
            SourceApiSets.check_project(self, project)
        finally:
            api_dirs = saved_dirs
            if saved is None:
                EXPECT.pop(project)
            else:
                EXPECT[project] = saved

    def test_angr(self):
        self.check_project("angr")

    def test_angr_newest_only_names(self):
        """Names only recent angr has (angr.go and known_patterns.gating arrived after 9.2.205): checked
        on the newest version on disk, not on every older one."""
        dirs = sorted(api_dirs("angr"))
        if not dirs:
            self.skipTest("no angr api set")
        newest = max(dirs, key=lambda d: [int(x) for x in re.findall(r"\d+", os.path.basename(os.path.dirname(d)))] or [0])
        names = {r[0] for r in read_symbols(newest)}
        for n in ("angr.go.sim_type.GoSimType", "angr.analyses.decompiler.known_patterns.gating.all_of"):
            self.assertIn(n, names, newest)

    def test_libnyx(self):
        self.check_project("libnyx")

    def test_kvm_nyx(self):
        self.check_project("kvm-nyx")

    def test_nyx(self):
        self.check_project("nyx")

    def test_aflpp_extras(self):
        self.check_project("aflpp")

    def test_libafl(self):
        self.check_project("libafl")

    def test_unicorn_python(self):
        self.check_project("unicorn")

    def test_capstone_python(self):
        self.check_project("capstone")

    def test_unicorn_py3_binding(self):
        """2.1's unicorn_py3 package: its classes by short and full name."""
        for api in api_dirs("unicorn"):
            if not os.path.isdir(os.path.join(api, "python", "unicorn", "unicorn_py3")):
                continue
            names = {r[0] for r in read_symbols(api)}
            for n in ("UcAArch32", "unicorn.unicorn_py3.unicorn.Uc.context_update", "unicorn.unicorn_py3.arch.intel.UcIntel"):
                self.assertIn(n, names, api)

    def test_no_visible_escapes(self):
        import re
        bad = []
        for project in EXTRA_EXPECT:
            for api in api_dirs(project):
                for p in glob.glob(os.path.join(api, "**", "*.md"), recursive=True):
                    fence = None
                    with open(p, encoding="utf-8") as fh:
                        for i, ln in enumerate(fh, 1):
                            m = re.match(r"^(`{3,})", ln)
                            if m and (fence is None or m.group(1) == fence):
                                fence = None if fence else m.group(1)
                                continue
                            if fence:
                                continue
                            t = re.sub(r"(`+)(?:(?!\1).)+?\1", "", ln)
                            if re.search(r"\\[!-/:-@\[-`{-~]", t) and not re.search(r"^\|.*\\\|", ln):
                                bad.append("%s:%d %r" % (os.path.relpath(p, DATA), i, ln[:80]))
        self.assertEqual([], bad[:10], "%d visible escapes" % len(bad))

    # (the base class's own tests run once, in SourceApiSets)
    test_libbpf = test_capstone = test_keystone = test_uefi_mdepkg = test_xen_public = None
    test_qemu = test_linux = test_qemu_plugin_api_complete = test_unicorn = None


class SourceApiExtraBuilder(unittest.TestCase):
    """Docstring / doc comment rendering rules of source_api_extra.py."""

    def setUp(self):
        import source_api_extra as x
        self.x = x

    def test_google_args_become_a_list(self):
        md = "\n".join(self.x.doc_md("Read it.\n\nArgs:\n    a  : first\n        more\n    b  : second\n"))
        self.assertIn("- `a`: first more", md)
        self.assertIn("- `b`: second", md)

    def test_sphinx_fields_and_roles(self):
        md = "\n".join(self.x.doc_md("X.\n\n:param arch: The arch, see :func:`angr.foo.bar`.\n:rtype: int\n"))
        self.assertIn("- *param* `arch`: The arch, see `angr.foo.bar`.", md)
        self.assertNotIn(":func:", md)

    def test_doctest_and_literal_blocks_fenced(self):
        md = self.x.doc_md("Example::\n\n    x = 1\n\n>>> f(1)\n2\n")
        self.assertIn("```python", md)
        self.assertIn("```pycon", md)

    def test_hazards_become_code_spans(self):
        self.assertEqual(self.x.prose("pass *args and __init__ here"), "pass `*args` and `__init__` here")
        self.assertEqual(self.x.prose("a *real* emphasis"), "a *real* emphasis")

    def test_rust_signature_keeps_extern_c(self):
        lines = ['#[no_mangle]', 'pub extern "C" fn nyx_new(config: *mut c_void, worker_id: u32) -> *mut NyxProcess {', '}']
        self.assertEqual(self.x.rust_sig(lines, 1),
                         'pub extern "C" fn nyx_new(config: *mut c_void, worker_id: u32) -> *mut NyxProcess')

    def test_menu_rows(self):
        with open(os.path.join(NVIM_CFG, "lua", "config", "docs.lua"), encoding="utf-8") as fh:
            src = fh.read()
        for needle in ('M._api_menu("angr"', 'M._api_menu("aflpp"', 'M._api_menu("libafl"',
                       'M._with_api_row("libnyx"', 'M._with_api_row("kvm-nyx"', 'M._source_api("nyx", "master")'):
            self.assertIn(needle, src)
        import source_api_extra as x
        p = subprocess.run(["nvim", "--headless", "-c",
                            "lua local d = require('config.docs'); io.stdout:write(vim.json.encode(d._API_EXTRA))",
                            "-c", "qa!"], capture_output=True, text=True, timeout=60, cwd=NVIM_CFG)
        got = json.loads(p.stdout[p.stdout.index("{"):])
        self.assertEqual(set(got), set(x.BUILDERS))


if __name__ == "__main__":
    unittest.main()
