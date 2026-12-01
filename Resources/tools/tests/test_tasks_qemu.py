"""QEMU development, as lookups in :Docs (task simulation).

A QEMU developer's real lookups while writing a TCG plugin, adding a QMP/HMP
command, defining a machine type, writing a QOM device, debugging a guest,
working on migration, the block layer and accelerators/CPU models. Each one is
checked through the SAME code paths the pickers use:

  grep   :DocsGrep <set> <q>   require("config.docs")._grep_cmd(q, _set_scope(set))
                               run as is (default literal mode)
  sym    :DocsSymbol qemu      the rows M.symbols("qemu") hands to fzf-lua
                               (captured from fzf_exec), filtered with fzf --filter
  file   :DocsFile (in a doc)  require("config.docs")._file_entries(<qemu master site>)
  menu   :Docs -> QEMU -> version -> Browse -> sections -> pages: the rows the
         real pickers show (captured from fzf-lua's fzf_exec), filtered with
         the picker's own --delimiter / --with-nth

Three kinds of assertions:
  * presence (must pass): the page that answers the lookup is in the result;
  * rank (expectedFailure until ranking / exact-first matching lands): the
    answer is within the first N result LINES (grep, as the picker lists
    them) or is the first row (fuzzy pickers). When the search agent's
    work lands these turn into "unexpected success": drop the marker then;
  * content (expectedFailure until the content is added): names a QEMU
    developer looks up whose documentation lives in include/**/*.h doc
    comments, the QAPI schema or util/log.c, none of which the library has.

Ordering is asserted on the RANKED rows the picker shows
(M._grep_pipeline: rg | docs_grep_fmt.py), presence on ripgrep alone.
Negative cases (unknown names, scope leaks, metacharacters, blank/long/
unicode queries, invalid regex, case) are in class Negative.

The LIVE picker needs a terminal: DOCS_TMUX_TESTS=1 runs LivePicker, which
drives :DocsGrep / :DocsFile in tmux and asserts rows appear and the latency
bounds (scoped <= 300 ms, whole library <= 1 s to the first row). On
2026-11-29 ~23:10 the live :DocsGrep showed 0/0 for every query while
_grep_cmd answered; the rewritten picker (23:29) passes.
  cd Resources/tools/tests && DOCS_TMUX_TESTS=1 python3 -m unittest test_tasks_qemu.LivePicker -v

The real library is used; tests skip when QEMU's sites are not downloaded.
Run:  python3 -m unittest Resources/tools/tests/test_tasks_qemu.py -v
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NVIM_CFG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(NVIM_CFG, "Resources", "docs")
QDIR = os.path.join(DATA, "qemu")
MASTER = os.path.join(QDIR, "master", "site")
FZF = shutil.which("fzf")
# TASKS_SHOW_XFAIL=1 runs the expectedFailure tests as plain tests, to read
# why each one fails today.
xfail = (lambda f: f) if os.environ.get("TASKS_SHOW_XFAIL") else unittest.expectedFailure



def _rank_list_rows(rows, query):
    """docs_grep_fmt.rank_rows_auto: the list pickers' ranking (None for
    menus and other lists, which fzf ranks)."""
    import importlib
    import sys as _sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in _sys.path:
        _sys.path.insert(0, tools)
    return importlib.import_module("docs_grep_fmt").rank_rows_auto(list(rows), query)

def have_qemu():
    return os.path.isdir(QDIR) and any(
        os.path.isfile(os.path.join(QDIR, v, "site", "symbols.tsv")) for v in os.listdir(QDIR)
        if os.path.isdir(os.path.join(QDIR, v)))


def have_master():
    return os.path.isfile(os.path.join(MASTER, "index.tsv"))


def have_frozen(name):
    return os.path.isfile(os.path.join(FROZEN, name, "index.tsv"))


# ── the lookups ─────────────────────────────────────────────────────────────
# (task, set, query, expected path fragments, unused)
# Presence through ripgrep alone (_grep_cmd). Its raw output order is
# ripgrep's parallel order and changes from run to run (one "-plugin" search
# put invocation.md at line 2, 8, 233, 264 and 272 in five runs), so ORDER
# is asserted on the ranked picker rows instead (RANK, _grep_pipeline). Hits in a site's symbols.tsv
# count as the page the row points at (the picker opens that page).
GREP = [
    # T1 TCG plugin
    ("T1", "qemu", "qemu_plugin_register_vcpu_tb_trans_cb", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "qemu_plugin_register_vcpu_insn_exec_cb", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "qemu_plugin_register_vcpu_mem_cb", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "scoreboard", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "qemu_plugin_install", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "QEMU_PLUGIN_VERSION", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "qemu_plugin_u64_add", ["devel/tcg-plugins.md"], None),
    ("T1", "qemu", "contrib/plugins", ["about/emulation.md"], None),
    ("T1", "qemu", "libinsn.so", ["about/emulation.md"], None),
    ("T1", "qemu", "enable-plugins", ["about/emulation.md", "devel/tcg-plugins.md"], None),
    # "-plugin" matches the path field of every tcg-plugins.md row in symbols.tsv
    ("T1", "qemu", "-plugin", ["system/invocation.md"], None),
    ("T1", "", "qemu_plugin_register_vcpu_tb_trans_cb", ["qemu/"], None),
    # T2 QMP + HMP command
    # "qmp": 5460 lines, ~4400 of them only inside link destinations (#command-QMP-...)
    ("T2", "qemu", "qmp", ["devel/writing-monitor-commands.md", "interop/qmp-spec.md"], None),
    ("T2", "qemu", "hmp-commands.hx", ["devel/writing-monitor-commands.md"], None),
    ("T2", "qemu", "qmp_query", ["devel/writing-monitor-commands.md"], None),
    ("T2", "qemu", "{ 'command'", ["devel/qapi-code-gen.md"], None),
    ("T2", "qemu", "query-status", ["interop/qemu-qmp-ref.md"], None),
    ("T2", "qemu", "qapi_event_send", ["devel/qapi-code-gen.md"], None),
    ("T2", "qemu", "HumanReadableText", ["devel/writing-monitor-commands.md"], None),
    ("T2", "qemu", "monitor_printf", ["devel/writing-monitor-commands.md"], None),
    ("T2", "qemu", "qmp_capabilities", ["interop/qmp-spec.md"], None),
    ("T2", "qemu", "qtest_qmp", ["devel/testing/qtest.md"], None),
    # T3 machine type
    ("T3", "qemu", "MachineClass", ["devel/reset.md"], None),
    ("T3", "qemu", "hw_compat", ["devel/migration/compatibility.md", "devel/migration/main.md"], None),
    ("T3", "qemu", "type_init", ["devel/qom.md"], None),
    ("T3", "qemu", "type_register_static", ["devel/qom.md", "devel/qom-api.md"], None),
    ("T3", "qemu", "-machine help", ["system/"], None),
    # "-machine": 484 lines; the option's own heading in invocation.md is ~185th
    ("T3", "qemu", "-machine", ["system/invocation.md"], None),
    # the library does have a machine-type walkthrough, in another set
    ("T3", "qemu-internals", "MachineState", ["W:a new machine"], None),
    ("T3", "qemu-internals", "mc->init", ["W:a new machine"], None),
    # T4 QOM device
    ("T4", "qemu", "realize", ["devel/qdev-api.md", "devel/qom.md"], None),
    ("T4", "qemu", "device_class_set_props", ["devel/qdev-api.md"], None),
    ("T4", "qemu", "MemoryRegionOps", ["devel/memory.md"], None),
    ("T4", "qemu", "VMStateDescription", ["devel/migration/main.md"], None),
    ("T4", "qemu", "qemu_set_irq", ["devel/qdev-api.md"], None),
    ("T4", "qemu", "object_initialize_child", ["devel/qom-api.md", "devel/qdev-api.md"], None),
    ("T4", "qemu-internals", "sysbus_init_mmio", ["W:"], None),
    # T5 debugging
    ("T5", "qemu", "-gdb tcp", ["system/invocation.md", "system/gdb.md"], None),
    ("T5", "qemu", "-s -S", ["system/gdb.md"], None),
    ("T5", "qemu", "info registers", ["system/monitor.md"], None),
    ("T5", "qemu", "info mtree", ["system/monitor.md"], None),
    ("T5", "qemu", "trace-events", ["devel/tracing.md"], None),
    ("T5", "qemu", "simpletrace", ["devel/tracing.md"], None),
    ("T5", "qemu", "--trace", ["devel/tracing.md", "system/invocation.md"], None),
    ("T5", "qemu", "maintenance packet", ["system/gdb.md"], None),
    ("T5", "qemu", "-D logfile", ["system/invocation.md"], None),
    # T6 migration
    ("T6", "qemu", "VMSTATE_UINT32", ["devel/migration/main.md"], None),
    ("T6", "qemu", "savevm", ["system/monitor.md", "system/images.md"], None),
    ("T6", "qemu", "loadvm", ["system/monitor.md", "system/images.md"], None),
    ("T6", "qemu", "postcopy-ram", ["devel/migration/postcopy.md"], None),
    ("T6", "qemu", "post_load", ["devel/migration/main.md"], None),
    ("T6", "qemu", "VMSTATE_END_OF_LIST", ["devel/migration/main.md"], None),
    ("T6", "qemu", "migrate_set_capability", ["devel/migration/"], None),
    ("T6", "qemu", "-incoming", ["system/invocation.md", "devel/migration/main.md"], None),
    ("T4", "qemu", "sysbus_init_mmio", ["api/hw/core/sysbus.h"], None),
    ("T4", "qemu", "sysbus_init_irq", ["api/hw/core/sysbus.h"], None),
    ("T8", "qemu", "tcg_gen_addi_i32", ["api/tcg/tcg-op-common.h"], None),
    # T7 block layer
    # literal "qemu-img create" cannot reach the page's "### `create ..." heading
    ("T7", "qemu", "qemu-img create", ["tools/qemu-img.md"], None),
    ("T7", "qemu", "qemu-img convert", ["tools/qemu-img.md"], None),
    ("T7", "qemu", "blockdev-mirror", ["interop/live-block-operations.md"], None),
    ("T7", "qemu", "block-commit", ["interop/live-block-operations.md"], None),
    ("T7", "qemu", "blockdev-add", ["interop/qemu-qmp-ref.md"], None),
    ("T7", "qemu", "-blockdev", ["system/invocation.md"], None),
    ("T7", "qemu", "-drive", ["system/invocation.md"], None),
    # T8 accelerators / CPU models / TCG
    ("T8", "qemu", "-accel", ["system/invocation.md"], None),
    ("T8", "qemu", "-cpu host", ["system/qemu-cpu-models.md", "system/i386/cpu.md"], None),
    ("T8", "qemu", "TranslationBlock", ["devel/multi-thread-tcg.md", "devel/tcg.md"], None),
    ("T8", "qemu", "decodetree", ["devel/decodetree.md"], None),
    ("T8", "qemu", "icount", ["devel/tcg-icount.md"], None),
    # T9 testing / build
    ("T9", "qemu", "check-qtest", ["devel/testing/"], None),
    ("T9", "qemu", "check-functional", ["devel/testing/functional.md"], None),
    ("T9", "qemu", "--target-list", ["devel/"], None),
    ("T9", "qemu", "meson.build", ["devel/build-system.md"], None),
    # T10 memory API
    ("T10", "qemu", "address_space_rw", ["devel/loads-stores.md", "devel/memory.md"], None),
    ("T10", "qemu", "memory_region_add_subregion", ["devel/memory.md"], None),
]

# Content gaps: (task, set, query, where it really lives). Each must be absent
# from the QEMU docs today; the content tests assert they become findable.
GAPS = [
    # (2026-11-30: MachineState, TYPE_MACHINE, DEFINE_MACHINE, default_ram_size,
    # compat_props, CPUClass are found now: qemu/<ver>/api)
    # (sysbus_init_mmio, sysbus_init_irq, tcg_gen_addi_i32: found now, the
    # Source API lists every public declaration: moved to GREP)
    ("T10", "cpu_physical_memory_rw", "include/exec/cpu-common.h"),
]

# Ranked picker rows (M._grep_pipeline = rg | docs_grep_fmt.py, exactly what
# :DocsGrep shows): (task, set, query, expected fragments, N, xfail-reason).
# The answer must be among the first N rows; fragments match the row's path,
# display or page title. xfail-reason set = expectedFailure today.
RANK = [
    ("T1", "qemu", "-plugin", ["system/invocation.md"], 1, None),
    ("T1", "qemu", "qemu_plugin_install", ["devel/tcg-plugins.md"], 1, None),
    ("T1", "qemu", "scoreboard", ["devel/tcg-plugins.md"], 1, None),
    ("T2", "qemu", "query-status", ["interop/qemu-qmp-ref.md"], 1, None),
    ("T3", "qemu", "-machine", ["system/invocation.md"], 1, None),
    ("T3", "qemu-internals", "MachineState", ["a new machine"], 1, None),
    ("T3", "", "MachineState", ["a new machine"], 1, None),
    ("T4", "qemu", "VMStateDescription", ["devel/migration/main.md"], 1, None),
    ("T4", "qemu", "MemoryRegionOps", ["devel/memory.md"], 1, None),
    ("T5", "qemu", "trace-events", ["devel/tracing.md"], 1, None),
    ("T5", "qemu", "-D logfile", ["system/invocation.md"], 1, None),
    ("T6", "qemu", "-incoming", ["system/invocation.md"], 1, None),
    ("T6", "qemu", "subsection", ["devel/migration/main.md"], 1, None),
    ("T7", "qemu", "-blockdev", ["system/invocation.md"], 1, None),
    ("T7", "qemu", "-drive", ["system/invocation.md"], 1, None),
    ("T8", "qemu", "-accel", ["system/invocation.md"], 1, None),
    ("T8", "qemu", "-enable-kvm", ["system/invocation.md"], 1, None),
    # not yet: deprecated/removed-feature headings outrank the reference,
    # index pages outrank the how-to, examples outrank the page about the topic
    # (2026-11-30: passes - was row ~20 behind the QMP Index / reference headings)
    ("T2", "qemu", "qmp", ["devel/writing-monitor-commands.md", "interop/qmp-spec.md"], 5, None),
    ("T2", "qemu", "hmp-commands.hx", ["devel/writing-monitor-commands.md"], 1, None),
    ("T4", "qemu", "-device", ["system/invocation.md"], 1, "'## -device VGA' headings of device pages first"),
    ("T5", "qemu", "info mtree", ["system/monitor.md"], 1, None),  # passes 2026-11-30
    ("T5", "qemu", "--trace", ["devel/tracing.md", "system/invocation.md"], 3, None),
    ("T6", "qemu", "migrate_set_capability", ["devel/migration/"], 1, "Removed features headings first"),
    ("T7", "qemu", "qemu-img create", ["tools/qemu-img.md"], 3, None),
    ("T7", "qemu", "qemu-img convert", ["tools/qemu-img.md"], 3, None),
    ("T7", "qemu", "blockdev-add", ["interop/qemu-qmp-ref.md"], 1, None),
    ("T7", "qemu", "block-commit", ["interop/live-block-operations.md", "interop/qemu-qmp-ref.md"], 1, None),
    ("T8", "qemu", "-cpu host", ["system/qemu-cpu-models.md", "system/i386/cpu.md"], 3,
     "board pages' example command lines first; cpu-models ~11th"),
    ("T8", "qemu", "icount", ["devel/tcg-icount.md"], 3, None),
]

# Symbols a developer types at :DocsSymbol qemu: (task, query, expected display fragment)
SYM_PRESENT = [
    ("T1", "qemu_plugin_scoreboard_new", "qemu_plugin_scoreboard_new  (c:function)"),
    ("T1", "qemu_plugin_install", "qemu_plugin_install  (c:function)"),
    ("T1", "insn_exec_cb", "qemu_plugin_register_vcpu_insn_exec_cb"),
    ("T3", "TypeInfo", "TypeInfo  (c:struct)"),
    ("T3", "type_register", "type_register_static"),
    ("T4", "DeviceState", "DeviceState  (c:struct)"),
    ("T4", "DeviceClass", "DeviceClass  (c:struct)"),
    ("T4", "device_class_set_props", "device_class_set_props  (c:macro)"),
    ("T4", "memory_region_init_io", "memory_region_init_io  (c:function)"),
    ("T4", "qdev_new", "qdev_new  (c:function)"),
    ("T4", "OBJECT_DECLARE_SIMPLE_TYPE", "OBJECT_DECLARE_SIMPLE_TYPE"),
    ("T7", "qemu-img convert", "qemu-img.convert  (std:cmdoption)"),
    ("T9", "qtest_init", "qtest_init  (c:function)"),
    ("T10", "AddressSpace", "AddressSpace  (c:struct)"),
]
# exact name typed -> its own row must be FIRST (passes today; guards regressions)
SYM_FIRST = [
    ("qemu_plugin_scoreboard_new", "qemu_plugin_scoreboard_new  (c:function)"),
    ("qemu_plugin_install", "qemu_plugin_install  (c:function)"),
    ("DeviceState", "DeviceState  (c:struct)"),
    ("TypeInfo", "TypeInfo  (c:struct)"),
    ("qdev_new", "qdev_new  (c:function)"),
    ("memory_region_init_io", "memory_region_init_io  (c:function)"),
    ("qtest_init", "qtest_init  (c:function)"),
]
# names the symbol index lacks today (content / symbol-builder work)
SYM_MISSING = [
    ("T2", "query-status", "QAPI command: interop/qemu-qmp-ref.md anchor command-QMP-run-state.query-status"),
    ("T2", "STOP", "QAPI event: anchor event-QMP-run-state.STOP"),
    ("T2", "blockdev-add", "QAPI command"),
    ("T3", "MachineState", "include/hw/core/boards.h"),
    ("T3", "MachineClass", "include/hw/core/boards.h"),
    ("T5", "-machine", "system/invocation.md heading '### `-machine [type=]name...`'"),
    ("T5", "-plugin", "system/invocation.md heading '### `-plugin file=...`'"),
    ("T5", "-d", "system/invocation.md heading '### `-d item1[,...]`'"),
    ("T6", "VMSTATE_UINT32", "include/migration/vmstate.h"),
    ("T8", "CPUState", "include/hw/core/cpu.h"),
    ("T8", "-cpu", "system/invocation.md heading '### `-cpu model`'"),
]

# :DocsFile from inside a QEMU master page: (query, expected row fragment)
FILE_FIRST_OK = [
    ("tcg plugins", "QEMU TCG Plugins  devel/tcg-plugins.md"),
    ("migration framework", "Migration framework  devel/migration/main.md"),
    ("monitor", "QEMU Monitor  system/monitor.md"),
    ("gdb", "GDB usage  system/gdb.md"),
    ("memory", "The memory API  devel/memory.md"),
    ("cpu models", "system/qemu-cpu-models.md"),
    ("tcg ops", "TCG Intermediate Representation  devel/tcg-ops.md"),
    ("postcopy", "Postcopy  devel/migration/postcopy.md"),
    ("tracing", "Tracing  devel/tracing.md"),
    ("writing monitor", "devel/writing-monitor-commands.md"),
]
# junk ranked above the page today (symbol rows outrank the page title row)
FILE_FIRST_BAD = [
    ("qom", "The QEMU Object Model (QOM)  devel/qom.md"),
    ("qdev", "QEMU Device (qdev) API Reference  devel/qdev-api.md"),
    ("qdev api", "QEMU Device (qdev) API Reference  devel/qdev-api.md"),
    ("qom api", "QEMU Object Model (QOM) API Reference  devel/qom-api.md"),
    ("qapi", "How to use the QAPI code generator  devel/qapi-code-gen.md"),
    ("qmp", "QEMU QMP Reference Manual  interop/qemu-qmp-ref.md"),
]

# Browsing: route of rows to choose from :Docs, then (query, expected first row)
# (2026-11-30: the per-version menu is flat - Browse documentation, API index,
# Search this version, the extras, Raw docs/ tree, Explore source - so the old
# "Browse Documentation" -> second menu step ("site") is gone; its rows are vmenu's.)
VBROWSE = ["QEMU", "v11.1.4", "Browse documentation"]
ROUTES = {
    "root": [],
    "versions": ["QEMU"],
    "vmenu": ["QEMU", "v11.1.4"],
    "books": ["Books"],
    "sections": VBROWSE,
    "devel": VBROWSE + ["Developer Information"],
    "system": VBROWSE + ["System Emulation"],
    "interop": VBROWSE + ["System Emulation Management and Interoperability"],
    "tools": VBROWSE + ["Tools"],
}
MENU_OK = [
    ("root", "qemu", "QEMU"),
    ("root", "QEMU", "QEMU"),
    ("versions", "11.1", "v11.1.4"),
    ("vmenu", "api", "API index (every documented name)"),
    ("vmenu", "browse", "Browse documentation"),
    # QEMU Internals (Airbus) is a book: reached from Books, not the QEMU menu
    # (owner, 2026-11-30)
    ("books", "qemu internals", "QEMU Internals (Airbus Seclab)"),
    ("books", "airbus", "QEMU Internals (Airbus Seclab)"),
    ("vmenu", "source api", "Source API (include/ headers, -d log items)"),
    ("vmenu", "qmp", "python-qemu-qmp"),
    ("sections", "dev", "Developer Information"),
    ("sections", "tools", "Tools"),
    ("devel", "plugin", "QEMU TCG Plugins"),
    ("devel", "tcg plugin", "QEMU TCG Plugins"),
    ("devel", "qom", "The QEMU Object Model (QOM)"),
    ("devel", "qdev", "QEMU Device (qdev) API Reference"),
    ("devel", "memory", "The memory API"),
    ("devel", "monitor", "How to write monitor commands"),
    ("devel", "tracing", "Tracing"),
    ("devel", "pci", "PCI subsystem"),
    ("devel", "reset", "Reset in QEMU"),
    ("system", "monitor", "QEMU Monitor"),
    ("system", "gdb", "GDB usage"),
    ("system", "invocation", "Invocation"),
    ("system", "images", "Disk Images"),
    ("system", "i386 pc", "i440fx PC"),
    ("interop", "qmp", "QEMU QMP Reference Manual"),
    ("interop", "live block", "Live Block Device Operations"),
    ("tools", "qemu-img", "QEMU disk image utility"),
]
MENU_BAD = [
    # fuzzy junk first today
    ("versions", "10", "v10.", "v8.2.10 ranks above every v10.x"),
    ("devel", "qtest", "QTest Device Emulation Testing Framework", "Qtest Driver Framework (qgraph) first"),
    ("devel", "machine", "", "no machine-type page; fuzzy offers s390-dasd-ipl"),
]


# Negative / robustness lookups: name -> [query, set, regex]
LONG = "qemu_plugin " * 25  # 300 chars
NEG = {
    "unknown": ["qemu_plugin_frobnicate_xyzzy", "qemu", False],
    # a name only QEMU Internals (Airbus) has: its example board's init function.
    # (Was the owner's own failed lookup "machinestate"; since 2026-11-30 QEMU's
    # scope has api/ (include/hw/core/boards.h documents MachineState), so it is
    # no longer a name missing from QEMU.)
    "other_set_scoped": ["cpiom_machine_init", "qemu", False],
    "other_set_all": ["cpiom_machine_init", "", False],
    "in_scope": ["realize", "qemu", False],
    "meta": ["a.b*c(\\[", "qemu", False],
    "dash": ["-device", "qemu", False],
    "quotes": ["{ 'command': 'query-status'", "qemu", False],
    "dquotes": ['"execute"', "qemu", False],
    "backslash": ["\\n", "qemu", False],
    "unicode": ["qemu\u2013\u00fc\u2192x", "qemu", False],
    "long": [LONG, "qemu", False],
    "blank": ["   ", "qemu", False],
    "bad_regex": ["foo(", "qemu", True],
    "lower_heading": ["tcg plugins", "qemu", False],
    "upper": ["QMP", "qemu", False],
}
NEG["unicode"][0] = "qemu\u2013\u00fc\u2192x".encode().decode("unicode_escape")


# ── machinery ───────────────────────────────────────────────────────────────

def nvim_lua(code, timeout=300):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        # fzf-lua must be on the rtp: without it _file_entries() swallows the
        # error (pcall) and returns {}.
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


COLLECT_LUA = r"""
vim.notify = function() end
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild", 1, true) or s:find(" pull", 1, true) or s:find("fetch", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "blocked by test" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
local fz = require("fzf-lua")
local caps = {}
fz.fzf_exec = function(e, o) caps[#caps + 1] = { e = e, o = o or {} } end
fz.fzf_live = function(_, o) caps[#caps + 1] = { e = {}, o = o or {} } end
local d = require("config.docs")
local IN = vim.json.decode(INPUT)
local out = { grep = {}, menus = {} }
for i, g in ipairs(IN.grep) do
  local scope = nil
  if g[2] ~= "" then scope = d._set_scope(g[2]) or ("/nonexistent/" .. g[2]) end
  out.grep[i] = (d._grep_cmd(g[1], scope))
end
out.grep_scope = d._set_scope("qemu")
out.pipe = {}
for i, g in ipairs(IN.rank) do
  local scope = nil
  if g[2] ~= "" then scope = d._set_scope(g[2]) or ("/nonexistent/" .. g[2]) end
  out.pipe[i] = (d._grep_pipeline(g[1], scope, g[3] and { regex = true } or nil))
end
out.neg = {}
for name, g in pairs(IN.neg) do
  local scope = nil
  if g[2] ~= "" then scope = d._set_scope(g[2]) or ("/nonexistent/" .. g[2]) end
  out.neg[name] = (d._grep_cmd(g[1], scope, g[3] and { regex = true } or nil))
end
-- :DocsSymbol qemu
caps = {}
pcall(d.symbols, "qemu")
out.symbols = caps[1] and caps[1].e or {}
-- a big list is handed over as a command that prints it (a cached file)
if type(out.symbols) == "string" then
  out.symbols = vim.split(vim.system({ "sh", "-c", out.symbols }, { text = true }):wait().stdout or "", "\n", { trimempty = true })
end
out.sym_opts = caps[1] and caps[1].o.fzf_opts or vim.empty_dict()
-- :DocsFile from inside a master page
out.files = (d._file_entries(IN.master))
-- menus
local function rows_of(c)
  if type(c.e) == "table" then return c.e end
  return {}
end
for name, route in pairs(IN.routes) do
  caps = {}
  pcall(d.open)
  local ok = caps[1] ~= nil
  for _, want in ipairs(route) do
    if not ok then break end
    local c = caps[#caps]
    local row
    for _, r in ipairs(rows_of(c)) do
      if r == want or tostring(r):find(want, 1, true) == 1 then row = r break end
    end
    if not row then ok = false break end
    local n = #caps
    pcall(c.o.actions["default"], { row })
    vim.wait(20000, function() return #caps > n end, 20)
    ok = #caps > n
  end
  if ok then
    local c = caps[#caps]
    local fo = c.o.fzf_opts or {}
    out.menus[name] = { rows = rows_of(c), opts = next(fo) and fo or vim.empty_dict(), prompt = c.o.prompt }
  end
end
io.stdout:write(vim.json.encode(out))
"""

_DATA = None


def data():
    global _DATA
    if _DATA is None:
        inp = {"grep": [[q, s] for (_t, s, q, _e, _n) in GREP] + [[q, "qemu"] for (_t, q, _w) in GAPS],
               "master": MASTER, "routes": ROUTES, "neg": NEG,
               "rank": [[q, st, False] for (_t, st, q, _e, _n, _x) in RANK]
               + [[v[0], v[1], v[2]] for _k, v in sorted(NEG.items())]}
        out = nvim_lua(COLLECT_LUA.replace("INPUT", json.dumps(json.dumps(inp))))
        _DATA = json.loads(out)
    return _DATA


_TITLES = None


def titles():
    global _TITLES
    if _TITLES is None:
        import glob
        import hashlib
        _TITLES = {}
        for idx in glob.glob(os.path.join(FROZEN, "*", "index.tsv")):
            with open(idx, errors="replace") as fh:
                for ln in fh:
                    p = ln.rstrip("\n").split("\t")
                    if len(p) >= 2:
                        _TITLES[hashlib.sha256(p[-1].encode()).hexdigest()] = p[0]
    return _TITLES


_SYMLINE = re.compile(r"^(.*/site)/symbols\.tsv:\d+:[^\t]*\t[^\t]*\t([^\t]+)\t\d+")


def hit_page(line):
    """A result line -> the page it opens (symbols.tsv rows -> their page;
    frozen web pages -> 'W:<title>')."""
    m = _SYMLINE.match(line)
    if m:
        return m.group(1) + "/" + m.group(2)
    path = line.split(":", 1)[0]
    base = os.path.basename(path)
    if "/.webcache/" in path and base.endswith(".txt"):
        return "W:" + titles().get(base[:-4], base)
    return path


def page_matches(page, frags):
    for fr in frags:
        if fr.startswith("W:"):
            if page.startswith("W:") and fr[2:].lower() in page.lower():
                return True
        elif fr in page and not page.startswith("W:"):
            return True
    return False


_GREP_OUT = {}


def run_grep(i):
    if i not in _GREP_OUT:
        cmd = data()["grep"][i]
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
        _GREP_OUT[i] = [l for l in p.stdout.split("\n") if l]
    return _GREP_OUT[i]


def first_line_rank(lines, frags):
    for n, l in enumerate(lines, 1):
        if page_matches(hit_page(l), frags):
            return n
    return 0


def row_has(row, frag):
    """Every double-space-separated part of frag occurs in the row (the
    :DocsFile row layout puts the set label between title and path)."""
    return all(part in row for part in frag.split("  "))


# The options that decide what a picker lists and in which order (what
# docs_fzf_exec / M._list_fzf_opts / SYMBOL_FZF hand fzf). Filtering with only
# --delimiter/--with-nth (as this file did) ranked with fzf's defaults, not the
# picker's own --exact/--tiebreak/--nth/--ansi.
_MATCH_OPTS = ("--exact", "--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme",
               "--algo", "--ansi", "-i", "+i", "--literal")


def fzf_args(fo):
    args = []
    for k in _MATCH_OPTS:
        v = (fo or {}).get(k)
        if v is None or v is False:
            continue
        if v is True:
            args.append(k)
        else:
            args.append("%s=%s" % (k, str(v).replace("\\t", "\t")))
    return args


def sym_display(row):
    """What a :DocsSymbol row shows: "name<TAB>  (kind)  [set] page<TAB>hidden"
    with --with-nth=1,2 -> "name  (kind)  [set] page"."""
    return "".join(str(row).split("\t")[:2])


def fzf_filter(rows, query, opts=None):
    # :DocsSymbol <set> / :DocsFile rows are ranked by the picker's own rule
    # (docs_grep_fmt.rank_list, the live picker's ranking), not by fzf
    ranked = _rank_list_rows(rows, query)
    if ranked is not None:
        return ranked
    args = [FZF, "--filter", query] + fzf_args(opts)
    p = subprocess.run(args, input="\n".join(map(str, rows)), capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines()


def _need_qemu(tc):
    if not have_qemu():
        tc.skipTest("QEMU docs not downloaded")


def _need_fzf(tc):
    if not FZF:
        tc.skipTest("fzf not installed")


# ── tests ───────────────────────────────────────────────────────────────────

class Grep(unittest.TestCase):
    """:DocsGrep presence: every lookup that should work finds its page."""

    def test_presence(self):
        _need_qemu(self)
        bad = []
        for i, (task, set_, q, exp, _n) in enumerate(GREP):
            if set_ not in ("", "qemu") and not have_frozen(set_):
                continue
            lines = run_grep(i)
            if not first_line_rank(lines, exp):
                bad.append("%s :DocsGrep %s %r -> %d lines, none in %s; top: %s"
                           % (task, set_ or "!", q, len(lines), exp, [hit_page(l)[-60:] for l in lines[:3]]))
        self.assertEqual([], bad)

    def test_scope_is_a_built_site(self):
        _need_qemu(self)
        # (a list since 2026-11-30: the site, then the sets the QEMU menu holds,
        # e.g. Resources/docs/qemu-qmp)
        s = data()["grep_scope"]
        s = s if isinstance(s, list) else [s]
        self.assertTrue(s and s[0].endswith("/site"), "DocsGrep qemu should search a built site, got %r" % s)

    def test_gaps_are_still_gaps(self):
        """The content-gap names really are absent from the QEMU docs today
        (if one turns up, move it to GREP and delete it from GAPS)."""
        _need_qemu(self)
        off = len(GREP)
        found = [q for j, (_t, q, _w) in enumerate(GAPS) if run_grep(off + j)]
        self.assertEqual([], found)


_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_PIPE_OUT = {}


def run_pipe(i):
    """Ranked rows of RANK[i] (or of a NEG entry, index len(RANK)+k in sorted
    NEG order): [display, kind, path, lnum, col, provider, title, text, exact]."""
    if i not in _PIPE_OUT:
        cmd = data()["pipe"][i]
        t0 = time.time()
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=120)
        rows = [(_ANSI.sub("", l).split("\t") + [""] * 9)[:9] for l in p.stdout.split("\n") if l]
        _PIPE_OUT[i] = (rows, time.time() - t0)
    return _PIPE_OUT[i][0]


def run_pipe_neg(name):
    return run_pipe(len(RANK) + sorted(NEG).index(name))


def row_matches(row, frags):
    hay = " ".join((row[0], row[2], row[6])).lower()
    return any(fr.lower() in hay for fr in frags)


def _make_rank(i, task, set_, q, exp, n, why):
    def t(self):
        _need_qemu(self)
        if set_ not in ("", "qemu") and not have_frozen(set_):
            self.skipTest(set_ + " not present")
        # Rows of the generated source API reference (<ver>/api/, 2026-11-30)
        # are not counted: by design its API-index row for an exact name
        # leads (docs_grep_fmt.py), so the hand-written page is ranked among
        # the hand-written docs, exactly as before the API sets existed.
        rows = [row for row in run_pipe(i) if "/api/" not in row[2]]
        r = next((k for k, row in enumerate(rows, 1) if row_matches(row, exp)), 0)
        self.assertTrue(0 < r <= n, "%s :DocsGrep %s %r: %s at row %d of %d (want <= %d)%s; top: %s"
                        % (task, set_ or "!", q, exp, r, len(rows), n, (" - " + why) if why else "",
                           [row[0][:70] for row in rows[:3]]))
    return xfail(t) if why else t


class GrepRank(unittest.TestCase):
    """Order of the ranked :DocsGrep rows (the picker's own pipeline)."""


for _i, (_t, _s, _q, _e, _n, _x) in enumerate(RANK):
    setattr(GrepRank, "test_%s_%s_%s" % (_t, _s.replace("-", "_") or "all", re.sub(r"\W+", "_", _q).strip("_")),
            _make_rank(_i, _t, _s, _q, _e, _n, _x))


def _make_gap(j, task, q, where):
    @xfail
    def t(self):
        _need_qemu(self)
        lines = run_grep(len(GREP) + j)
        self.assertTrue(lines, "%s %r is documented only in %s, which the library lacks "
                        "(add a QEMU source-API set built from include/**/*.h doc comments)" % (task, q, where))
    return t


class Content(unittest.TestCase):
    """Names whose documentation is outside QEMU's published docs."""


for _j, (_t, _q, _w) in enumerate(GAPS):
    setattr(Content, "test_%s_%s" % (_t, re.sub(r"\W+", "_", _q).strip("_")), _make_gap(_j, _t, _q, _w))


class Symbols(unittest.TestCase):
    def setUp(self):
        _need_qemu(self)
        _need_fzf(self)
        self.rows = data()["symbols"]
        self.opts = data().get("sym_opts") or {}
        if not self.rows:
            self.skipTest("no QEMU symbol index")

    def test_present(self):
        bad = []
        for task, q, frag in SYM_PRESENT:
            got = [sym_display(r) for r in fzf_filter(self.rows, q, self.opts)]
            if not any(frag in r for r in got):
                bad.append("%s :DocsSymbol qemu %r: %r not listed (top %s)" % (task, q, frag, got[:3]))
        self.assertEqual([], bad)

    def test_exact_name_first(self):
        bad = []
        for q, frag in SYM_FIRST:
            got = [sym_display(r) for r in fzf_filter(self.rows, q, self.opts)]
            if not got or frag not in got[0]:
                bad.append("%r: first row %r" % (q, got[:1]))
        self.assertEqual([], bad)

    @xfail
    def test_qapi_and_options_and_headers_indexed(self):
        """QAPI commands/events (qapi-*-index / *-qmp-ref anchors), the
        system emulator's options (invocation.md headings) and include/
        kernel-doc types should be symbols."""
        bad = []
        for task, q, where in SYM_MISSING:
            got = [sym_display(r) for r in fzf_filter(self.rows, q, self.opts)]
            name = q.lstrip("-")
            if not any(re.search(r"\] -*%s[ .(]" % re.escape(name), r) for r in got[:5]):
                bad.append("%s %r (from %s): top %s" % (task, q, where, got[:2]))
        self.assertEqual([], bad)

    def test_missing_name_offers_no_lookalikes(self):
        """'machinestate' fuzzy-matched std:label rows ('interacting with a
        qemu instance'); a name with no exact/substring hit should say so
        rather than list subsequence junk first. (Passes since SYMBOL_FZF
        matches the name field with --exact. MachineState is a QEMU symbol
        now, so a name QEMU does not have is checked too.)"""
        for q in ("machinestate", "cpiom_machine_init"):
            got = [sym_display(r) for r in fzf_filter(self.rows, q, self.opts)]
            self.assertEqual([], [r for r in got if q not in r.lower()][:3], q)


class Files(unittest.TestCase):
    def setUp(self):
        _need_fzf(self)
        if not have_master():
            self.skipTest("QEMU master site not downloaded")
        self.rows = data()["files"]

    def test_not_empty(self):
        self.assertGreater(len(self.rows), 300, ":DocsFile in a QEMU page lists its pages")

    def test_first(self):
        bad = []
        for q, frag in FILE_FIRST_OK:
            got = fzf_filter(self.rows, q)
            if not got or not row_has(got[0], frag):
                bad.append("%r: first %r" % (q, got[:2]))
        self.assertEqual([], bad)

    @xfail
    def test_page_title_beats_symbol_rows(self):
        bad = []
        for q, frag in FILE_FIRST_BAD:
            got = fzf_filter(self.rows, q)
            if not got or not row_has(got[0], frag):
                bad.append("%r: wanted %r first, got %r" % (q, frag, got[:2]))
        self.assertEqual([], bad)


class Menus(unittest.TestCase):
    def setUp(self):
        _need_qemu(self)
        _need_fzf(self)
        self.m = data()["menus"]

    def _first(self, menu, q):
        m = self.m.get(menu)
        if not m:
            return None
        got = fzf_filter(m["rows"], q, m.get("opts"))
        # rows as the picker shows them (the root's dim key/words column is
        # ANSI-coloured: --ansi strips it before matching and display)
        got = [_ANSI.sub("", r) for r in got]
        return got

    def test_routes_reachable(self):
        self.assertEqual(sorted(ROUTES), sorted(self.m), "every QEMU picker on the route opens")

    def test_first(self):
        bad = []
        for menu, q, want in MENU_OK:
            got = self._first(menu, q)
            if got is None:
                bad.append("%s: picker not reached" % menu)
            elif not got or not got[0].startswith(want):
                bad.append("%s %r: first %r, want %r" % (menu, q, got[:2], want))
        self.assertEqual([], bad)


def _make_menu_bad(menu, q, want, why):
    @xfail
    def t(self):
        got = self._first(menu, q)
        self.assertTrue(got is not None, "picker %s not reached" % menu)
        if want == "":
            self.assertEqual([], got, why)
        else:
            self.assertTrue(got and got[0].startswith(want), "%s %r: %s; top %r" % (menu, q, why, got[:3]))
    return t


for _m, _q, _w, _y in MENU_BAD:
    setattr(Menus, "test_bad_%s_%s" % (_m, re.sub(r"\W+", "_", _q).strip("_")), _make_menu_bad(_m, _q, _w, _y))


_NEG_OUT = {}


def run_neg(name, limit=None):
    if name not in _NEG_OUT:
        cmd = data()["neg"][name]
        t0 = time.time()
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=120)
        _NEG_OUT[name] = ([l for l in p.stdout.split("\n") if l], time.time() - t0)
    return _NEG_OUT[name][0]


def _is_error(lines):
    return [l for l in lines[:5] if l.startswith("rg:") or "regex parse error" in l or l.startswith("error:")]


class Negative(unittest.TestCase):
    def setUp(self):
        _need_qemu(self)

    def test_unknown_identifier_returns_nothing(self):
        self.assertEqual([], run_neg("unknown"))

    def test_scope_is_respected(self):
        """'cpiom_machine_init' exists only in QEMU Internals: nothing under
        :DocsGrep qemu, found by :DocsGrep!"""
        if not have_frozen("qemu-internals"):
            self.skipTest("qemu-internals not present")
        self.assertEqual([], run_neg("other_set_scoped"))
        self.assertTrue(any(page_matches(hit_page(l), ["W:a new machine"]) for l in run_neg("other_set_all")))

    def test_hits_stay_in_scope(self):
        s = data()["grep_scope"]
        s = s if isinstance(s, list) else [s]
        # <qemu>/<ver> (site + api/) and the other trees of the scope list
        roots = tuple(os.path.dirname(x) + "/" if x.endswith("/site") else x + "/" for x in s)
        out = [l for l in run_neg("in_scope") if not l.startswith(roots)]
        self.assertTrue(run_neg("in_scope"))
        self.assertEqual([], out[:3])

    def test_literal_mode_is_safe(self):
        bad = {}
        for n in ("meta", "dash", "quotes", "dquotes", "backslash", "unicode", "long", "blank"):
            e = _is_error(run_neg(n))
            if e:
                bad[n] = e
        self.assertEqual({}, bad)

    def test_literal_finds_dash_and_quotes(self):
        self.assertTrue(any("system/invocation.md" in l for l in run_neg("dash")), "-device")
        self.assertTrue(any("interop/qemu-qmp-ref.md" in l or "devel/" in l for l in run_neg("dquotes")), '"execute"')

    def test_long_and_unknown_unicode_return_nothing(self):
        self.assertEqual([], run_neg("long"))
        self.assertEqual([], run_neg("unicode"))
        self.assertEqual([], run_neg("meta"))

    def test_whitespace_only_query_lists_nothing(self):
        """The picker lists nothing for '   ' (bare _grep_cmd would match
        100k+ lines, most of them empty: the pipeline must keep filtering it)."""
        self.assertEqual([], run_pipe_neg("blank"))

    def test_unknown_gives_one_no_match_line(self):
        rows = run_pipe_neg("unknown")
        self.assertEqual(1, len(rows), rows[:3])
        self.assertEqual("n", rows[0][1])
        self.assertIn("No match", rows[0][0])

    def test_scoped_miss_is_one_no_match_line(self):
        rows = run_pipe_neg("other_set_scoped")
        self.assertEqual(["n"], [r[1] for r in rows])

    def test_scoped_miss_names_the_sets_that_have_it(self):
        """'cpiom_machine_init' in qemu: 0 hits, but QEMU Internals has the answer.
        The no-match line should say where hits exist (e.g. "found in
        qemu-internals (5), podman (1): ctrl-a"), not only list the toggles."""
        rows = run_pipe_neg("other_set_scoped")
        self.assertIn("qemu-internals", rows[0][0])

    def test_invalid_regex_error_reaches_the_picker(self):
        self.assertTrue(any("regex parse error" in r[0] for r in run_pipe_neg("bad_regex")))

    def test_literal_metachars_through_the_picker(self):
        for n in ("meta", "dash", "quotes", "dquotes", "backslash", "unicode", "long"):
            rows = run_pipe_neg(n)
            self.assertFalse([r for r in rows if "parse error" in r[0] or r[0].startswith("rg:")], n)

    def test_invalid_regex_shows_rg_error(self):
        self.assertTrue(any("regex parse error" in l for l in run_neg("bad_regex")))

    def test_lowercase_multiword_finds_capitalised_heading(self):
        self.assertTrue(any(re.search(r"devel/tcg-plugins\.md:1:\d+:# QEMU TCG Plugins", l)
                            for l in run_neg("lower_heading")))

    def test_uppercase_is_case_sensitive(self):
        lines = [l for l in run_neg("upper") if "/symbols.tsv:" not in l]
        self.assertTrue(lines)
        self.assertEqual([], [l for l in lines if "QMP" not in l.split(":", 3)[-1]][:3])

    def test_docsfile_nonmatching_shows_nothing(self):
        _need_fzf(self)
        if not have_master():
            self.skipTest("master not downloaded")
        self.assertEqual([], fzf_filter(data()["files"], "zzqqxxnotapage"))

    def test_docssymbol_other_set_name_not_shown(self):
        _need_fzf(self)
        self.assertEqual([], fzf_filter(data()["symbols"], "bpf_map_lookup_elem", data().get("sym_opts")))

    def test_symbol_rows_open_on_their_line(self):
        """The line a :DocsSymbol row opens (and previews: same entry, same
        lnum) documents the name. M.symbols reads the same symbols.tsv."""
        if not have_master():
            self.skipTest("master not downloaded")
        want = {q for q, _f in SYM_FIRST}
        bad = []
        with open(os.path.join(MASTER, "symbols.tsv"), errors="replace") as fh:
            for ln in fh:
                p = ln.rstrip("\n").split("\t")
                if len(p) == 4 and p[0] in want and p[1] != "c:functionParam":
                    with open(os.path.join(MASTER, p[2]), errors="replace") as pg:
                        lines = pg.read().split("\n")
                    n = int(p[3])
                    if not any(p[0] in x for x in lines[max(0, n - 1):n + 2]):
                        bad.append("%s -> %s:%d %r" % (p[0], p[2], n, lines[n - 1][:60] if n <= len(lines) else None))
        self.assertEqual([], bad)


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 (needs tmux)")
class LivePicker(unittest.TestCase):
    """The real :DocsGrep picker in a terminal must show results. On
    2026-11-29 it showed 0/0 for every query (the fzf reload's RPC callback
    returned no rows) while _grep_cmd found them."""
    S = "test_tasks_qemu_%d" % os.getpid()

    @classmethod
    def setUpClass(cls):
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.S, "-x", "200", "-y", "50", "nvim"], check=True)
        time.sleep(3)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.S])

    def _run(self, cmd, q, wait=10):
        """-> (rows shown by fzf, seconds from the last keystroke to the first
        result row on screen; polled every 50 ms)."""
        t = ["tmux", "send-keys", "-t", self.S]
        subprocess.run(t + ["Escape", "Escape"])
        time.sleep(0.3)
        subprocess.run(t + [":" + cmd, "Enter"])
        time.sleep(1.5)
        subprocess.run(t + ["-l", "--", q])
        t0 = time.time()
        cur, dt = 0, None
        while time.time() - t0 < wait:
            time.sleep(0.05)
            pane = subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout
            m = re.search(r"(\d+)/(\d+)", pane)
            if m and int(m.group(1)) > 0:
                cur, dt = int(m.group(1)), time.time() - t0
                break
        subprocess.run(t + ["Escape", "Escape"])
        print("\n  live %-16s %-24r rows=%s first-row=%s" % (cmd, q, cur, "%.2fs" % dt if dt else "never"))
        return cur, dt

    def test_docsgrep_qemu_shows_rows(self):
        _need_qemu(self)
        self.assertGreater(self._run("DocsGrep qemu", "qemu_plugin_install")[0], 0)

    def test_docsgrep_all_shows_rows(self):
        self.assertGreater(self._run("DocsGrep!", "VMSTATE_UINT32", wait=20)[0], 0)

    def test_docsfile_shows_rows(self):
        self.assertGreater(self._run("DocsFile", "tcg plugins")[0], 0)

    def test_speed_scoped(self):
        """Scoped set: first row <= 300 ms after warm-up (bound for the new picker)."""
        _need_qemu(self)
        self._run("DocsGrep qemu", "realize")  # warm-up
        n, dt = self._run("DocsGrep qemu", "VMStateDescription")
        self.assertTrue(n and dt <= 0.3, "rows=%s first row after %s s" % (n, dt))

    def test_speed_all(self):
        """Whole library: first row <= 1 s after warm-up."""
        self._run("DocsGrep!", "realize", wait=20)
        n, dt = self._run("DocsGrep!", "MachineState", wait=20)
        self.assertTrue(n and dt <= 1.0, "rows=%s first row after %s s" % (n, dt))



# ═════════════════════════════════════════════════════════════════════════════
# QMP HALF (round 2, §2): a QMP command x-query-mydev + event MYDEV_CHANGED,
# a TCG plugin counting instructions and memory accesses (built and run with
# the installed qemu-x86_64), and -d / gdbstub / monitor / tracing debugging.
# Owned by the QMP-half simulation agent; the machine/device half has its own
# section. Report: scratchpad/reports/tasksim_qemu_qmp.md (per-lookup table
# from the real tmux pickers, plugin build/run log, defects by owner).
#
# Everything here is checked through the pickers' own code paths:
#   grep  M._grep_pipeline(q, M._set_scopes(set))  ranked rows as :DocsGrep shows
#   sym   M.symbols("qemu") rows, fzf --filter with the picker's fzf_opts
#   file  M._file_entries(M._set_scopes("qemu")) with M._list_fzf_opts
# and, where the QEMU source tree at the documented tag is on disk
# (~/.local/share/nvim/src/qemu/<ver>, "Explore source"), against the source:
# every QAPI command/event in qapi/*.json has its reference heading, every
# HMP command in hmp-commands*.hx is on the monitor page, every
# QEMU_PLUGIN_API function of qemu-plugin.h is a :DocsSymbol row.
# ═════════════════════════════════════════════════════════════════════════════

QSRC = os.path.expanduser(os.environ.get("NVIM_SRC_QEMU") or "~/.local/share/nvim/src/qemu")
QMP_REF = "QEMU QMP Reference Manual"
QMP_SPEC = "QEMU Machine Protocol Specification"
QAPI_GEN = "How to use the QAPI code generator"
WMC = "How to write monitor commands"
TCGP = "QEMU TCG Plugins"

# (id, set, query, expected row fragments, N, xfail-reason): the answer must be
# among the first N ranked rows. Fragments match the row's display/path/title.
QMPT_GREP = [
    # P1 QMP command + event
    ("P1_01", "qemu", "qapi schema language", [QAPI_GEN], 1, None),
    ("P1_03", "qemu", "{ 'command'", [QAPI_GEN], 1, None),
    ("P1_04", "qemu", "{ 'struct'", [QAPI_GEN], 1, None),
    ("P1_05", "qemu", "{ 'enum'", [QAPI_GEN], 1, None),
    ("P1_06", "qemu", "'discriminator'", [QAPI_GEN], 1, None),
    ("P1_07", "qemu", "{ 'event'", [QAPI_GEN], 1, None),
    ("P1_08", "qemu", "special features", [QAPI_GEN], 1, None),
    ("P1_09", "qemu", "naming rules", [QAPI_GEN], 1, None),
    ("P1_10", "qemu", "documentation comments", [QAPI_GEN], 1, None),
    ("P1_11", "qemu", "qapi/misc.json", [WMC, QAPI_GEN], 1, None),
    ("P1_12", "qemu", "Error **errp", [QAPI_GEN, WMC], 5,
     "row ~90 of 103: every API signature heading containing 'Error **errp' outranks the pages that explain it"),
    ("P1_14", "qemu", "qapi_event_send", [QAPI_GEN], 1, None),
    ("P1_15", "qemu", "hmp-commands.hx", [WMC], 1, None),
    # (monitor_printf: the generated prototype row (api/monitor/monitor.h) leads,
    # as copy_to_user's does in linux; WMC, the how-to that uses it, is next)
    ("P1_16", "qemu", "monitor_printf", [WMC], 2, None),
    ("P1_17", "qemu", "hmp_info_", [WMC], 1, None),
    ("P1_18", "qemu", "server greeting", [QMP_SPEC], 1, None),
    ("P1_19", "qemu", "qmp_capabilities", [QMP_REF], 1, None),
    ("P1_19b", "qemu", "qmp_capabilities", [QMP_SPEC], 10, None),
    ("P1_20", "qemu", '"error": { "class"', [QMP_SPEC], 1, None),
    ("P1_21", "qemu", "asynchronous events", [QMP_SPEC], 1, None),
    ("P1_27", "qemu", "qom-set", [QMP_REF, "QEMU Monitor"], 1, None),
    ("P1_29", "qemu", "blockdev-add", [QMP_REF], 1, None),
    ("P1_31", "qemu", "qmp-shell", ["qmp-shell"], 1, None),
    ("P1_33", "qemu", "async execute", ["qmp_client", "QMP Protocol"], 1, None),
    ("P1_34", "qemu", "qtest_qmp", ["QTest"], 1, None),
    # curly quotes in the page (Sphinx smart quotes) vs ASCII typed
    ("P1_36", "qemu", "optional 'if' member", [QAPI_GEN], 1, None),
    ("P1_37", "qemu", "This command is unstable", [QMP_REF], 1, None),
    # P2 TCG plugin
    ("P2_03", "qemu", "qemu_plugin_version", [TCGP, "qemu-plugin.h"], 1, None),
    ("P2_09", "qemu", "QEMU_PLUGIN_MEM_RW", [TCGP, "qemu-plugin.h"], 1, None),
    ("P2_14", "qemu", "QEMU_PLUGIN_INLINE_ADD_U64", [TCGP, "qemu-plugin.h"], 1, None),
    ("P2_19", "qemu", "enable-plugins", [TCGP, "Emulation"], 1, None),
    ("P2_20", "qemu", "contrib/plugins", ["Emulation", TCGP], 1, None),
    ("P2_21", "qemu", "-plugin", ["Invocation"], 1, None),
    ("P2_22", "qemu", "-d plugin", ["log-items", "Emulation"], 1, None),
    ("P2_23", "qemu", "libinsn.so", ["Emulation"], 1, None),
    ("P2_24", "qemu", "QEMU_PLUGIN_CB_NO_REGS", [TCGP, "qemu-plugin.h"], 1, None),
    # P3 debugging / operations
    ("P3_01", "qemu", "-d item1", ["Invocation"], 1, None),
    ("P3_02", "qemu", "in_asm", ["log-items", "Invocation"], 1, None),
    ("P3_03", "qemu", "-D logfile", ["Invocation"], 1, None),
    ("P3_04", "qemu", "-s -S", ["GDB usage"], 1, "target-avr.md's example command line ranks above gdb.md"),
    ("P3_05", "qemu", "target remote", ["GDB usage"], 1, None),
    ("P3_08", "qemu", "info mtree", ["QEMU Monitor"], 1, None),
    ("P3_09", "qemu", "info qtree", ["QEMU Monitor"], 1, None),
    ("P3_10", "qemu", "info registers", ["QEMU Monitor"], 1, None),
    ("P3_11", "qemu", "--trace", ["Tracing", "Invocation"], 3, None),  # (the programs' --trace rows are one row since 2026-11-30)
    ("P3_12", "qemu", "trace backends", ["Tracing"], 1, None),
    ("P3_13", "qemu", "trace-events", ["Tracing"], 1, None),
    ("P3_14", "qemu", "migrate_set_capability", ["QEMU Monitor", "Migration", "migration"], 3, None),
    ("P3_15", "qemu", "info migrate", ["QEMU Monitor"], 1, None),
    ("P3_17", "qemu", "LOG_GUEST_ERROR", ["log.h"], 3, None),
    ("P3_18", "qemu-internals", "MemoryRegion", ["deep dive"], 1, None),
    ("P3_19", "qemu-internals", "realize", ["deep dive"], 1, None),
    ("P3_20", "", "gdbstub", ["GDB usage", "gdbstub"], 3, None),
    # round 3 depth: a command with a struct ('boxed') argument and an async
    # completion event; a plugin with inline STORE / conditional / syscall
    # callbacks; user-mode gdbstub
    ("P1_40", "qemu", "'boxed'", [QAPI_GEN], 1, None),
    ("P1_41", "qemu", "DUMP_COMPLETED", [QMP_REF], 1, None),
    ("P1_43", "qemu", "'coroutine': true", [QAPI_GEN], 1, None),
    ("P2_33", "qemu", "QEMU_PLUGIN_INLINE_STORE_U64", [TCGP, "qemu-plugin.h"], 1, None),
    ("P2_34", "qemu", "QEMU_PLUGIN_COND_GE", [TCGP, "qemu-plugin.h"], 1, None),
    ("P2_37", "qemu", "tests/tcg/plugins/syscall.c", ["Emulation"], 1, None),
    ("P3_30", "qemu", "QEMU_GDB", ["User space emulator"], 1, None),
    ("P3_31", "qemu", "qqemu.sstepbits", ["GDB usage"], 1, None),
    # upstream documents the QEMU_STRACE variable only; '-strace' (qemu-x86_64 -h) has no doc
    ("P3_32", "qemu", "QEMU_STRACE", ["User space emulator"], 1, None),
    ("P3_33", "qemu", "-g endpoint", ["User space emulator"], 1, None),
]

# :DocsSymbol qemu: (id, typed, expected display "name (kind" (whitespace-
# insensitive), N, xfail-reason)
QMPT_SYM = [
    ("P1_22", "query-status", "query-status (qapi:command", 2, None),
    ("P1_23", "query-cpus-fast", "query-cpus-fast (qapi:command", 2, None),
    ("P1_24", "device_add", "device_add (qapi:command", 2, None),
    ("P1_25", "object-add", "object-add (qapi:command", 2, None),
    ("P1_26", "qom-get", "qom-get (qapi:command", 2, None),
    ("P1_28", "migrate", "migrate (qapi:command", 3, None),
    ("P1_30", "STOP", "STOP (qapi:event", 2, None),
    ("P1_32", "QMPClient", "QMPClient (py:class", 1, None),
    ("P1_35", "qtest_qmp", "qtest_qmp (c:function", 1, None),
    ("P2_02", "qemu_plugin_install", "qemu_plugin_install (c:function", 1, None),
    ("P2_04", "qemu_plugin_register_vcpu_tb_trans_cb", "qemu_plugin_register_vcpu_tb_trans_cb (c:", 1, None),
    ("P2_05", "qemu_plugin_tb_n_insns", "qemu_plugin_tb_n_insns (c:", 1, None),
    ("P2_06", "qemu_plugin_tb_get_insn", "qemu_plugin_tb_get_insn (c:", 1, None),
    ("P2_07", "qemu_plugin_register_vcpu_insn_exec_cb", "qemu_plugin_register_vcpu_insn_exec_cb (c:", 1, None),
    ("P2_08", "qemu_plugin_register_vcpu_mem_cb", "qemu_plugin_register_vcpu_mem_cb (c:", 1, None),
    ("P2_10", "qemu_plugin_mem_is_store", "qemu_plugin_mem_is_store (c:", 1, None),
    ("P2_11", "qemu_plugin_scoreboard_new", "qemu_plugin_scoreboard_new (c:", 1, None),
    ("P2_12", "qemu_plugin_scoreboard_u64", "qemu_plugin_scoreboard_u64 (c:", 1, None),
    ("P2_13", "qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu",
     "qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu (c:", 1, None),
    ("P2_15", "qemu_plugin_u64_sum", "qemu_plugin_u64_sum (c:", 1, None),
    ("P2_16", "qemu_plugin_outs", "qemu_plugin_outs (c:", 1, None),
    ("P2_17", "qemu_plugin_register_atexit_cb", "qemu_plugin_register_atexit_cb (c:", 1, None),
    ("P2_18", "qemu_plugin_bool_parse", "qemu_plugin_bool_parse (c:", 1, None),
    ("P2_26", "qemu_plugin_scoreboard_u64_in_struct", "qemu_plugin_scoreboard_u64_in_struct (c:", 1, None),
    ("P2_27", "qemu_plugin_scoreboard_find", "qemu_plugin_scoreboard_find (c:", 1, None),
    ("P2_28", "qemu_plugin_register_vcpu_mem_inline_per_vcpu",
     "qemu_plugin_register_vcpu_mem_inline_per_vcpu (c:", 1, None),
    ("P2_29", "qemu_plugin_scoreboard_free", "qemu_plugin_scoreboard_free (c:", 1, None),
    ("P3_16", "qemu_log_mask", "qemu_log_mask (c:", 1, None),
    # (error_setg, qemu_plugin_num_vcpus: the Source API lists plain-comment
    # declarations too since 2026-11-30; HMP 'info' subcommands are indexed)
    ("P1_13", "error_setg", "error_setg (c:", 1, None),
    ("P2_25", "qemu_plugin_num_vcpus", "qemu_plugin_num_vcpus (c:", 1, None),
    ("P3_21", "info mtree", "mtree (hmp:command", 3, None),
    # round 3 depth
    ("P1_42", "dump-guest-memory", "dump-guest-memory (qapi:command", 1, None),
    ("P1_44", "qtest_qmp_eventwait", "qtest_qmp_eventwait (c:", 1, None),
    ("P1_45", "aio_bh_schedule_oneshot", "aio_bh_schedule_oneshot (c:", 1, None),
    ("P1_46", "timer_new_ms", "timer_new_ms (c:", 1, None),
    ("P2_30", "qemu_plugin_register_vcpu_syscall_cb", "qemu_plugin_register_vcpu_syscall_cb (c:", 1, None),
    ("P2_31", "qemu_plugin_register_vcpu_syscall_ret_cb", "qemu_plugin_register_vcpu_syscall_ret_cb (c:", 1, None),
    ("P2_32", "qemu_plugin_register_vcpu_insn_exec_cond_cb", "qemu_plugin_register_vcpu_insn_exec_cond_cb (c:", 1, None),
    ("P2_35", "qemu_plugin_u64_get", "qemu_plugin_u64_get (c:", 1, None),
    ("P2_36", "qemu_plugin_u64_add", "qemu_plugin_u64_add (c:", 1, None),
    ("P2_38", "qemu_plugin_vcpu_syscall_cb_t", "qemu_plugin_vcpu_syscall_cb_t (c:", 1, None),
]

# :DocsFile qemu (site + api + qemu-qmp): (id, typed, expected first-row fragment, xfail-reason)
QMPT_FILE = [
    ("P1_02", "qapi code generator", QAPI_GEN, None),
    ("P2_01", "tcg plugins", TCGP, None),
    ("P3_06", "gdb", "GDB usage", None),
    ("P1_31f", "qmp-shell", "qmp-shell", None),
    ("P1_spec", "machine protocol", QMP_SPEC, None),
    ("P3_07", "monitor", "QEMU Monitor", None),  # (API pages listed as "API: monitor/hmp.h" since 2026-11-30)
]

QMPT_NEG = {
    # made-up names: exactly one "No match" row, never an error
    "mydev_cmd": ["x-query-mydev", "qemu"],
    "mydev_event": ["MYDEV_CHANGED", "qemu"],
    "schema_text": ["{ 'command': 'x-query-mydev', 'returns': 'MyDevInfo' }", "qemu"],
    # the QMP-library set is in QEMU's scope; QEMU Internals' scope must not leak QEMU's API
    "leak": ["qemu_plugin_register_vcpu_mem_cb", "qemu-internals"],
    # a name only in a .c file (linux-user/syscall.c, static): no match in the
    # docs; the row offers ctrl-s, which searches the Explore-source checkout
    "source_only": ["do_syscall1", "qemu"],
    "source_toggle": ["do_syscall1", "qemu", {"source": True}],
}
# grep after the NEG rows: does any page say static builds have no plugins?
QMPT_EXTRA = [["static and plugins", "qemu"]]

_QMPT = None


def qmpt_data():
    global _QMPT
    if _QMPT is None:
        inp = {"grep": [[q, s] for (_i, s, q, _f, _n, _x) in QMPT_GREP]
               + [list(v) for _k, v in sorted(QMPT_NEG.items())] + QMPT_EXTRA}
        lua = r"""
vim.notify = function() end
local fz = require("fzf-lua")
local caps = {}
fz.fzf_exec = function(e, o) caps[#caps + 1] = { e = e, o = o or {} } end
local d = require("config.docs")
local IN = vim.json.decode(INPUT)
local out = { pipe = {} }
for i, g in ipairs(IN.grep) do
  local scope = g[2] ~= "" and (d._set_scopes(g[2]) or { "/nonexistent/" .. g[2] }) or nil
  out.pipe[i] = d._grep_pipeline(g[1], scope, g[3])
end
caps = {}
pcall(d.symbols, "qemu")
local s = caps[1] and caps[1].e or {}
if type(s) == "string" then
  s = vim.split(vim.system({ "sh", "-c", s }, { text = true }):wait().stdout or "", "\n", { trimempty = true })
end
out.symbols = s
out.sym_opts = caps[1] and caps[1].o.fzf_opts or vim.empty_dict()
local ok, fe = pcall(d._file_entries, d._set_scopes("qemu"))
out.files = ok and fe or {}
out.file_opts = (ok and d._list_fzf_opts) and d._list_fzf_opts(fe, { ["--tiebreak"] = "begin,chunk,length,index" }) or vim.empty_dict()
out.versions = {}
for _, v in ipairs(vim.fn.readdir(vim.fn.stdpath("data") .. "/docs/qemu")) do out.versions[#out.versions + 1] = v end
io.stdout:write(vim.json.encode(out))
"""
        _QMPT = json.loads(nvim_lua(lua.replace("INPUT", json.dumps(json.dumps(inp)))))
    return _QMPT


_QMPT_PIPE = {}


def qmpt_rows(i):
    if i not in _QMPT_PIPE:
        p = subprocess.run(["sh", "-c", qmpt_data()["pipe"][i]], capture_output=True, text=True,
                           errors="replace", timeout=300)
        _QMPT_PIPE[i] = [(_ANSI.sub("", l).split("\t") + [""] * 9)[:9] for l in p.stdout.split("\n") if l]
    return _QMPT_PIPE[i]


def qmpt_neg_rows(name):
    return qmpt_rows(len(QMPT_GREP) + sorted(QMPT_NEG).index(name))


def _ws(s):
    return re.sub(r"\s+", " ", s)


def _make_qmpt_grep(i, id_, set_, q, frags, n, why):
    def t(self):
        _need_qemu(self)
        if set_ not in ("", "qemu") and not have_frozen(set_):
            self.skipTest(set_ + " not present")
        rows = qmpt_rows(i)
        r = next((k for k, row in enumerate(rows, 1) if row_matches(row, frags)), 0)
        self.assertTrue(0 < r <= n, "%s :DocsGrep %s %r: %s at row %d of %d (want <= %d)%s; top: %s"
                        % (id_, set_ or "!", q, frags, r, len(rows), n, (" - " + why) if why else "",
                           [row[0][:80] for row in rows[:3]]))
    return xfail(t) if why else t


class QmpGrep(unittest.TestCase):
    """QMP half: ranked :DocsGrep rows for the QMP/plugin/debugging lookups."""


for _i, (_id, _s, _q, _f, _n, _x) in enumerate(QMPT_GREP):
    setattr(QmpGrep, "test_%s_%s" % (_id, re.sub(r"\W+", "_", _q).strip("_")[:50]),
            _make_qmpt_grep(_i, _id, _s, _q, _f, _n, _x))


def _make_qmpt_sym(id_, q, frag, n, why):
    def t(self):
        _need_qemu(self)
        _need_fzf(self)
        d = qmpt_data()
        got = [_ws(sym_display(r)) for r in fzf_filter(d["symbols"], q, d.get("sym_opts"))]
        r = next((k for k, row in enumerate(got, 1) if _ws(frag) in row), 0)
        self.assertTrue(0 < r <= n, "%s :DocsSymbol qemu %r: %r at row %d (want <= %d)%s; top %s"
                        % (id_, q, frag, r, n, (" - " + why) if why else "", got[:3]))
    return xfail(t) if why else t


class QmpSymbols(unittest.TestCase):
    """QMP half: :DocsSymbol qemu rows for QAPI commands/events, the plugin API,
    the python-qemu-qmp library and qtest."""

    def test_qapi_name_listed_once_per_page(self):
        """A QAPI command was two rows in round 2, '(heading:code)' and
        '(qapi:command)', opening the same line of the same page (fixed for
        round 3). One row per name and page."""
        _need_qemu(self)
        _need_fzf(self)
        d = qmpt_data()
        got = [_ws(sym_display(r)) for r in fzf_filter(d["symbols"], "query-status", d.get("sym_opts"))]
        same = [r for r in got if r.startswith("query-status (") and "qemu-qmp-ref.md" in r]
        self.assertEqual(1, len(same), same)

for _id, _q, _f, _n, _x in QMPT_SYM:
    setattr(QmpSymbols, "test_%s_%s" % (_id, re.sub(r"\W+", "_", _q).strip("_")[:50]), _make_qmpt_sym(_id, _q, _f, _n, _x))


def _make_qmpt_file(id_, q, frag, why):
    def t(self):
        _need_qemu(self)
        _need_fzf(self)
        d = qmpt_data()
        got = fzf_filter(d["files"], q, d.get("file_opts"))
        self.assertTrue(got and frag.lower() in got[0].lower(),
                        "%s :DocsFile qemu %r: first %r, want %r%s" % (id_, q, got[:2], frag, (" - " + why) if why else ""))
    return xfail(t) if why else t


class QmpFiles(unittest.TestCase):
    """QMP half: :DocsFile qemu (site + qemu-qmp) by page name."""

    def test_lists_pages(self):
        _need_qemu(self)
        self.assertGreater(len(qmpt_data()["files"]), 300)

    def test_nonsense_lists_nothing(self):
        _need_qemu(self)
        _need_fzf(self)
        d = qmpt_data()
        self.assertEqual([], fzf_filter(d["files"], "zzqqxx mydev", d.get("file_opts")))


for _id, _q, _f, _x in QMPT_FILE:
    setattr(QmpFiles, "test_%s_%s" % (_id, re.sub(r"\W+", "_", _q).strip("_")), _make_qmpt_file(_id, _q, _f, _x))


class QmpNegative(unittest.TestCase):
    """QMP half: made-up names, schema text with quotes/braces, scope leaks."""

    def setUp(self):
        _need_qemu(self)

    def test_made_up_names_one_no_match_row(self):
        for n in ("mydev_cmd", "mydev_event", "schema_text"):
            rows = qmpt_neg_rows(n)
            self.assertEqual(["n"], [r[1] for r in rows], (n, [r[0][:80] for r in rows[:3]]))
            self.assertIn("No match", rows[0][0])

    def test_internals_scope_does_not_leak_qemu_api(self):
        if not have_frozen("qemu-internals"):
            self.skipTest("qemu-internals not present")
        rows = qmpt_neg_rows("leak")
        self.assertEqual([], [r[2] for r in rows if r[1] != "n" and "/docs/qemu/" in r[2]][:3])

    def test_source_only_name_offers_the_source_toggle(self):
        """do_syscall1 (static, linux-user/syscall.c) is in no doc: one
        No-match row that offers ctrl-s."""
        rows = qmpt_neg_rows("source_only")
        self.assertEqual(["n"], [r[1] for r in rows], [r[0][:80] for r in rows[:2]])
        self.assertIn("ctrl-s", rows[0][0])

    def test_source_toggle_reaches_the_explore_source_checkout(self):
        """With ctrl-s (+source) the definition in the Explore-source tree is a
        row (round 2: ctrl-s searched only source files inside the docs trees
        and found nothing)."""
        if not _qsrc("v11.1.4"):
            self.skipTest("no v11.1.4 checkout")
        rows = qmpt_neg_rows("source_toggle")
        self.assertTrue([r for r in rows if r[2].endswith("linux-user/syscall.c")],
                        [(r[0][:80], r[2][-40:]) for r in rows[:3]])

    def test_made_up_symbol_and_event_not_listed(self):
        _need_fzf(self)
        d = qmpt_data()
        for q in ("x-query-mydev", "MYDEV_CHANGED"):
            self.assertEqual([], fzf_filter(d["symbols"], q, d.get("sym_opts")), q)


def _qread(path):
    with open(path, errors="replace") as fh:
        return fh.read()


def _qsrc(ver):
    t = os.path.join(QSRC, ver)
    return t if os.path.isfile(os.path.join(t, "hmp-commands.hx")) else None


def _newest_with_tree():
    vs = sorted((v for v in os.listdir(QDIR) if v.startswith("v") and _qsrc(v)
                 and os.path.isfile(os.path.join(QDIR, v, "site", "interop", "qemu-qmp-ref.md"))),
                key=lambda v: [int(x) for x in re.findall(r"\d+", v)]) if os.path.isdir(QDIR) else []
    return vs[-1] if vs else None


class QmpSource(unittest.TestCase):
    """Source-checked: the names a QMP / plugin developer touches, read from
    QEMU's own source at the documented tag, are all in :Docs at that tag."""

    def setUp(self):
        _need_qemu(self)
        self.ver = _newest_with_tree()
        if not self.ver:
            self.skipTest("no QEMU source tree (Explore source) next to a built site")
        self.src = _qsrc(self.ver)
        self.vdir = os.path.join(QDIR, self.ver)

    def test_every_qapi_command_and_event_has_a_reference_heading(self):
        import glob
        ref = _qread(os.path.join(self.vdir, "site", "interop", "qemu-qmp-ref.md"))
        cmds, evs = set(), set()
        for f in glob.glob(os.path.join(self.src, "qapi", "*.json")):
            s = _qread(f)
            cmds |= set(re.findall(r"^\{ *'command': *'([\w-]+)'", s, re.M))
            evs |= set(re.findall(r"^\{ *'event': *'([\w-]+)'", s, re.M))
        self.assertGreater(len(cmds), 150)
        hc = set(re.findall(r"#+ `?Command ([\w-]+)", ref))
        he = set(re.findall(r"#+ `?Event ([\w-]+)", ref))
        self.assertEqual([], sorted(cmds - hc)[:20], "QAPI commands without a heading (%s)" % self.ver)
        self.assertEqual([], sorted(evs - he)[:20], "QAPI events without a heading (%s)" % self.ver)

    def test_every_hmp_command_is_on_the_monitor_page(self):
        mon = _qread(os.path.join(self.vdir, "site", "system", "monitor.md"))
        miss = []
        for hx, pre in (("hmp-commands.hx", ""), ("hmp-commands-info.hx", "info ")):
            for n in re.findall(r'\.name\s*=\s*"([^"]+)"', _qread(os.path.join(self.src, hx))):
                n = pre + n.split("|")[0]
                if not re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", mon):
                    miss.append(n)
        self.assertEqual([], miss)

    def _plugin_api(self):
        for rel in ("include/plugins/qemu-plugin.h", "include/qemu/qemu-plugin.h"):
            p = os.path.join(self.src, rel)
            if os.path.isfile(p):
                return re.findall(r"QEMU_PLUGIN_API\s*\n?[^;(]*?\b(qemu_plugin_\w+)\s*\(", _qread(p))
        self.skipTest("no qemu-plugin.h")

    # plain /* */ comments, not kernel-doc (the Source API lists them too since
    # 2026-11-30; test_plugin_api_source_only_names_are_symbols guards that)
    PLUGIN_SOURCE_ONLY = {"qemu_plugin_num_vcpus", "qemu_plugin_hwaddr_device_name"}

    def test_plugin_api_documented_names_are_symbols(self):
        api = self._plugin_api()
        syms = set()
        for f in ("api/symbols.tsv", "site/symbols.tsv"):
            p = os.path.join(self.vdir, f)
            if os.path.isfile(p):
                syms |= {l.split("\t", 1)[0] for l in _qread(p).split("\n")}
        self.assertGreater(len(api), 40)
        self.assertEqual([], [a for a in api if a not in syms and a not in self.PLUGIN_SOURCE_ONLY])

    def test_plugin_api_source_only_names_are_symbols(self):
        """qemu_plugin_num_vcpus / qemu_plugin_hwaddr_device_name have a one-line
        plain comment in qemu-plugin.h; a plugin author still needs them."""
        api = self._plugin_api()
        syms = {l.split("\t", 1)[0] for l in _qread(os.path.join(self.vdir, "api", "symbols.tsv")).split("\n")}
        self.assertEqual([], [a for a in api if a in self.PLUGIN_SOURCE_ONLY and a not in syms])


class QmpVersions(unittest.TestCase):
    """The plugin must be built against the header of the QEMU that runs it
    (QEMU_PLUGIN_VERSION: 5 in 10.2, 7 in 11.1; qemu_plugin_install refuses
    a plugin whose version is above what the running QEMU supports)."""

    def _installed_series(self):
        exe = shutil.which("qemu-x86_64")
        if not exe:
            self.skipTest("qemu-x86_64 not installed")
        out = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout
        m = re.search(r"version (\d+)\.(\d+)", out)
        return "v%s.%s." % m.groups() if m else None

    def test_installed_series_has_a_source_api_with_the_plugin_header(self):
        _need_qemu(self)
        pre = self._installed_series()
        vs = [v for v in os.listdir(QDIR) if v.startswith(pre)]
        self.assertTrue(vs, "no :Docs QEMU version for the installed %s*" % pre)
        hdr = [os.path.join(QDIR, v, "api", r) for v in vs
               for r in ("qemu/qemu-plugin.h.md", "plugins/qemu-plugin.h.md")]
        self.assertTrue([h for h in hdr if os.path.isfile(h)], hdr)

    def test_installed_series_has_a_built_site(self):
        """v10.2.4 is the series of the installed qemu-x86_64 10.2.1. In round 2
        it had only a stale site.new (29 Nov 21:08) and no site; it is built
        now (Browse documentation -> devel/tcg-plugins.md documents the 10.2
        API: tb_trans_cb(id, tb), no userdata)."""
        _need_qemu(self)
        pre = self._installed_series()
        vs = [v for v in os.listdir(QDIR) if v.startswith(pre)]
        self.assertTrue([v for v in vs if os.path.isfile(os.path.join(QDIR, v, "site", "index.tsv"))], vs)


# The plugin as written from the :Docs lookups (QEMU 10.2 API, v10.2.4 Source
# API include/qemu/qemu-plugin.h): inline scoreboard counters for instructions
# and memory accesses, a memory callback for loads/stores, qemu_plugin_outs.
MYPLUGIN_C = r'''
#include <inttypes.h>
#include <stdio.h>
#include <glib.h>
#include <qemu-plugin.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
typedef struct { uint64_t insns, mem, loads, stores; } VCPUCounts;
static struct qemu_plugin_scoreboard *counts;
static qemu_plugin_u64 insns, mem;
static void vcpu_mem(unsigned int vcpu, qemu_plugin_meminfo_t info, uint64_t vaddr, void *u)
{
    VCPUCounts *c = qemu_plugin_scoreboard_find(counts, vcpu);
    if (qemu_plugin_mem_is_store(info)) { c->stores++; } else { c->loads++; }
}
static void tb_trans(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu(insn, QEMU_PLUGIN_INLINE_ADD_U64, insns, 1);
        qemu_plugin_register_vcpu_mem_inline_per_vcpu(insn, QEMU_PLUGIN_MEM_RW, QEMU_PLUGIN_INLINE_ADD_U64, mem, 1);
        qemu_plugin_register_vcpu_mem_cb(insn, vcpu_mem, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, NULL);
    }
}
static void at_exit(qemu_plugin_id_t id, void *p)
{
    uint64_t l = 0, s = 0;
    for (int i = 0; i < qemu_plugin_num_vcpus(); i++) {
        VCPUCounts *c = qemu_plugin_scoreboard_find(counts, i);
        l += c->loads; s += c->stores;
    }
    char buf[160];
    snprintf(buf, sizeof buf, "myplugin: insns %" PRIu64 " mem %" PRIu64 " loads %" PRIu64 " stores %" PRIu64 "\n",
             qemu_plugin_u64_sum(insns), qemu_plugin_u64_sum(mem), l, s);
    qemu_plugin_outs(buf);
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    counts = qemu_plugin_scoreboard_new(sizeof(VCPUCounts));
    insns = qemu_plugin_scoreboard_u64_in_struct(counts, VCPUCounts, insns);
    mem = qemu_plugin_scoreboard_u64_in_struct(counts, VCPUCounts, mem);
    qemu_plugin_register_vcpu_tb_trans_cb(id, tb_trans);
    qemu_plugin_register_atexit_cb(id, at_exit, NULL);
    return 0;
}
'''


class QmpStaticNote(unittest.TestCase):
    """The installed qemu-x86_64 (Ubuntu qemu-user 10.2.1) is static-pie:
    'qemu: unknown option 'plugin''. configure (v10.2.4:1057) turns plugins
    off for --static ("static and plugins are mutually incompatible"), but
    about/emulation.md says "Any QEMU binary with TCG support has plugins
    enabled by default". Nothing in :Docs says static builds lack -plugin.
    (An upstream documentation gap: listed for NOT_UPSTREAM.md.)"""

    @xfail
    def test_docs_say_static_builds_have_no_plugins(self):
        _need_qemu(self)
        rows = qmpt_rows(len(QMPT_GREP) + len(QMPT_NEG))
        self.assertTrue([r for r in rows if r[1] != "n"], "no :Docs page says plugins need a non-static build")


def _qemu_user():
    """qemu-x86_64 to run plugins with: $QEMU_X86_64 (e.g. a dynamic build
    from the Explore-source checkout), else the one on PATH."""
    return os.environ.get("QEMU_X86_64") or shutil.which("qemu-x86_64")


class QmpPluginBuild(unittest.TestCase):
    """Build the plugin against the qemu-plugin.h of the QEMU series that runs
    it (from the Explore-source checkout at that tag), then run it:
    qemu-x86_64 -plugin ./libmyplugin.so -d plugin /bin/true.
    The installed Ubuntu qemu-x86_64 is static (no -plugin); set QEMU_X86_64
    to a dynamic build, e.g. <tree>/configure --target-list=x86_64-linux-user
    --enable-plugins --disable-system --disable-tools && ninja qemu-x86_64."""

    def _build(self, d):
        exe, cc = _qemu_user(), shutil.which("gcc") or shutil.which("cc")
        if not (exe and cc and shutil.which("pkg-config")):
            self.skipTest("needs qemu-x86_64, gcc, pkg-config")
        out = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout
        m = re.search(r"version (\d+)\.(\d+)", out)
        pre = "v%s.%s." % m.groups()
        hdr = None
        for v in sorted((v for v in (os.listdir(QSRC) if os.path.isdir(QSRC) else []) if v.startswith(pre)), reverse=True):
            for rel in ("include/qemu/qemu-plugin.h", "include/plugins/qemu-plugin.h"):
                if not hdr and os.path.isfile(os.path.join(QSRC, v, rel)):
                    hdr = os.path.dirname(os.path.join(QSRC, v, rel))
        if not hdr:
            self.skipTest("no source checkout of %s* (Docs: QEMU -> %s* -> Explore source)" % (pre, pre))
        glib = subprocess.run(["pkg-config", "--cflags", "glib-2.0"], capture_output=True, text=True)
        if glib.returncode:
            self.skipTest("glib-2.0 development files missing")
        c = os.path.join(d, "myplugin.c")
        with open(c, "w") as fh:
            fh.write(MYPLUGIN_C)
        so = os.path.join(d, "libmyplugin.so")
        b = subprocess.run([cc, "-shared", "-fPIC", "-O2", "-Wall", "-I", hdr] + glib.stdout.split()
                           + ["-o", so, c], capture_output=True, text=True)
        self.assertEqual(0, b.returncode, b.stderr)
        self.assertEqual("", b.stderr.strip(), "warnings")
        return exe, so

    def test_builds_against_the_matching_header(self):
        with tempfile.TemporaryDirectory() as d:
            self._build(d)

    def test_runs_and_counts(self):
        with tempfile.TemporaryDirectory() as d:
            exe, so = self._build(d)
            if "-plugin" not in subprocess.run([exe, "-h"], capture_output=True, text=True).stdout:
                self.skipTest("%s has no -plugin (a static build); set QEMU_X86_64" % exe)
            r = subprocess.run([exe, "-plugin", so, "-d", "plugin", "/bin/true"], capture_output=True,
                               text=True, timeout=120)
            self.assertEqual(0, r.returncode, r.stderr)
            m = re.search(r"myplugin: insns (\d+) mem (\d+) loads (\d+) stores (\d+)", r.stdout + r.stderr)
            self.assertTrue(m, r.stdout + r.stderr)
            insns, mem, loads, stores = map(int, m.groups())
            self.assertGreater(insns, 10000)
            self.assertGreater(mem, 1000)
            self.assertEqual(mem, loads + stores, "inline mem counter == loads + stores from the callback")

# Round 3 depth, QMP: a command with a struct ('boxed') argument whose
# completion is an async event, as qapi-code-gen.md describes, checked by
# QEMU's own generator from the Explore-source checkout.
MYDEV_JOB_JSON = """
{ 'pragma': { 'doc-required': true } }
##
# = MyDev jobs
##

##
# @MyDevStartArgs:
#
# @id: the device's QOM path
#
# @pattern: byte pattern to write
#
# @count: number of bytes (default 4096)
#
# Since: 11.2
##
{ 'struct': 'MyDevStartArgs',
  'data': { 'id': 'str', 'pattern': 'uint8', '*count': 'uint32' } }

##
# @x-mydev-start:
#
# Start a fill operation; completion is reported by @MYDEV_DONE.
#
# Features:
#
# @unstable: This command is experimental.
#
# Since: 11.2
##
{ 'command': 'x-mydev-start', 'data': 'MyDevStartArgs', 'boxed': true,
  'features': [ 'unstable' ] }

##
# @MyDevDone:
#
# @id: the device's QOM path
#
# @bytes: bytes written
#
# @error: error message, if the operation failed
#
# Since: 11.2
##
{ 'struct': 'MyDevDone',
  'data': { 'id': 'str', 'bytes': 'uint64', '*error': 'str' } }

##
# @MYDEV_DONE:
#
# Emitted when an @x-mydev-start operation completes.
#
# Since: 11.2
##
{ 'event': 'MYDEV_DONE', 'data': 'MyDevDone', 'boxed': true }
"""


class QmpQapiGen(unittest.TestCase):
    """The schema written from the lookups goes through scripts/qapi-gen.py of
    the checkout at the documented tag and yields the C the docs promise."""

    def _gen(self, text, d):
        tree = next((_qsrc(v) for v in ("v10.2.4", "v11.1.4") if _qsrc(v)), None)
        if not tree:
            self.skipTest("no QEMU checkout (Explore source)")
        f = os.path.join(d, "s.json")
        with open(f, "w") as fh:
            fh.write(text)
        env = dict(os.environ, PYTHONPATH=os.path.join(tree, "scripts"))
        return subprocess.run(["python3", os.path.join(tree, "scripts", "qapi-gen.py"), "-o",
                               os.path.join(d, "out"), "-p", "t-", f], capture_output=True, text=True, env=env)

    def test_boxed_command_and_event(self):
        with tempfile.TemporaryDirectory() as d:
            r = self._gen(MYDEV_JOB_JSON, d)
            self.assertEqual(0, r.returncode, r.stderr)
            import glob
            hdrs = "".join(_qread(h) for h in glob.glob(os.path.join(d, "out", "*.h")))
            self.assertIn("void qmp_x_mydev_start(MyDevStartArgs *arg, Error **errp);", hdrs)
            self.assertIn("void qapi_event_send_mydev_done(MyDevDone *arg);", hdrs)
            init = _qread(os.path.join(d, "out", "t-qapi-init-commands.c"))
            self.assertRegex(init, r'"x-mydev-start",\s*qmp_marshal_x_mydev_start, 0, 1u << QAPI_FEATURE_UNSTABLE')

    def test_boxed_needs_a_type_name(self):
        """qapi-code-gen.md: "If 'data' is a STRING, then STRING names a complex
        type"; inline members with 'boxed': true are rejected."""
        with tempfile.TemporaryDirectory() as d:
            r = self._gen("{ 'command': 'x-bad', 'data': { 'a': 'int' }, 'boxed': true }\n", d)
            self.assertNotEqual(0, r.returncode)
            self.assertIn("'data' should be a type name", r.stderr)


# Round 3 depth, plugin: scoreboard with inline ADD and STORE ops, a
# conditional callback (COND_GE) every `period` instructions, syscall entry /
# return callbacks (QEMU 10.2 API: callbacks take the plugin id).
MYPLUGIN2_C = r'''
#include <inttypes.h>
#include <stdio.h>
#include <glib.h>
#include <qemu-plugin.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
typedef struct { uint64_t insns, mem, touched, since, ticks, syscalls, write_bytes, failed; } Counts;
static struct qemu_plugin_scoreboard *sb;
static qemu_plugin_u64 insns, mem, touched, since, ticks;
static uint64_t period = 10000;
static void tick(unsigned int vcpu, void *u)
{
    qemu_plugin_u64_add(ticks, vcpu, 1);
    qemu_plugin_u64_set(since, vcpu, 0);
}
static void tb_trans(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu(insn, QEMU_PLUGIN_INLINE_ADD_U64, insns, 1);
        qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu(insn, QEMU_PLUGIN_INLINE_ADD_U64, since, 1);
        qemu_plugin_register_vcpu_insn_exec_cond_cb(insn, tick, QEMU_PLUGIN_CB_NO_REGS,
                                                    QEMU_PLUGIN_COND_GE, since, period, NULL);
        qemu_plugin_register_vcpu_mem_inline_per_vcpu(insn, QEMU_PLUGIN_MEM_RW, QEMU_PLUGIN_INLINE_ADD_U64, mem, 1);
        qemu_plugin_register_vcpu_mem_inline_per_vcpu(insn, QEMU_PLUGIN_MEM_RW, QEMU_PLUGIN_INLINE_STORE_U64, touched, 1);
    }
}
static void on_sys(qemu_plugin_id_t id, unsigned int vcpu, int64_t num, uint64_t a1, uint64_t a2,
                   uint64_t a3, uint64_t a4, uint64_t a5, uint64_t a6, uint64_t a7, uint64_t a8)
{
    Counts *c = qemu_plugin_scoreboard_find(sb, vcpu);
    c->syscalls++;
    if (num == 1) { c->write_bytes += a3; }
}
static void on_sys_ret(qemu_plugin_id_t id, unsigned int vcpu, int64_t num, int64_t ret)
{
    if (ret < 0) { ((Counts *)qemu_plugin_scoreboard_find(sb, vcpu))->failed++; }
}
static void at_exit(qemu_plugin_id_t id, void *p)
{
    uint64_t sc = 0, wb = 0, fl = 0;
    for (int i = 0; i < qemu_plugin_num_vcpus(); i++) {
        Counts *c = qemu_plugin_scoreboard_find(sb, i);
        sc += c->syscalls; wb += c->write_bytes; fl += c->failed;
    }
    char buf[256];
    snprintf(buf, sizeof buf, "myplugin2: insns %" PRIu64 " touched %" PRIu64 " ticks %" PRIu64 " period %" PRIu64
             " syscalls %" PRIu64 " write_bytes %" PRIu64 " failed %" PRIu64 "\n", qemu_plugin_u64_sum(insns),
             qemu_plugin_u64_get(touched, 0), qemu_plugin_u64_sum(ticks), period, sc, wb, fl);
    qemu_plugin_outs(buf);
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    for (int i = 0; i < argc; i++) {
        if (g_str_has_prefix(argv[i], "period=")) { period = g_ascii_strtoull(argv[i] + 7, NULL, 10); }
        else { return -1; }
    }
    sb = qemu_plugin_scoreboard_new(sizeof(Counts));
    insns = qemu_plugin_scoreboard_u64_in_struct(sb, Counts, insns);
    mem = qemu_plugin_scoreboard_u64_in_struct(sb, Counts, mem);
    touched = qemu_plugin_scoreboard_u64_in_struct(sb, Counts, touched);
    since = qemu_plugin_scoreboard_u64_in_struct(sb, Counts, since);
    ticks = qemu_plugin_scoreboard_u64_in_struct(sb, Counts, ticks);
    qemu_plugin_register_vcpu_tb_trans_cb(id, tb_trans);
    qemu_plugin_register_vcpu_syscall_cb(id, on_sys);
    qemu_plugin_register_vcpu_syscall_ret_cb(id, on_sys_ret);
    qemu_plugin_register_atexit_cb(id, at_exit, NULL);
    return 0;
}
'''


class QmpPlugin2(QmpPluginBuild):
    """Round 3: the inline STORE / conditional / syscall plugin, built against
    the installed series' header and run with -plugin ...,period=1000
    /bin/echo. The syscall and failure counts must equal -strace's."""

    def _build2(self, d):
        global MYPLUGIN_C
        saved = MYPLUGIN_C
        MYPLUGIN_C = MYPLUGIN2_C
        try:
            return self._build(d)
        finally:
            MYPLUGIN_C = saved

    def test_builds_against_the_matching_header(self):
        with tempfile.TemporaryDirectory() as d:
            self._build2(d)

    def test_runs_and_counts(self):
        with tempfile.TemporaryDirectory() as d:
            exe, so = self._build2(d)
            if "-plugin" not in subprocess.run([exe, "-h"], capture_output=True, text=True).stdout:
                self.skipTest("%s has no -plugin (a static build); set QEMU_X86_64" % exe)
            r = subprocess.run([exe, "-plugin", so + ",period=1000", "-d", "plugin", "/bin/echo", "hello-qmp"],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(0, r.returncode, r.stderr)
            self.assertIn("hello-qmp", r.stdout)
            m = re.search(r"insns (\d+) touched (\d+) ticks (\d+) period (\d+) syscalls (\d+) "
                          r"write_bytes (\d+) failed (\d+)", r.stdout + r.stderr)
            self.assertTrue(m, r.stdout + r.stderr)
            insns, touched, ticks, period, sc, wb, fl = map(int, m.groups())
            self.assertEqual(1, touched)
            self.assertEqual(insns // period, ticks, "one tick per `period` instructions")
            self.assertEqual(len("hello-qmp\n"), wb)
            st = subprocess.run([exe, "-strace", "/bin/echo", "hello-qmp"], capture_output=True, text=True, timeout=120)
            lines = [l for l in (st.stdout + st.stderr).split("\n") if re.match(r"\d+ \w+\(", l)]
            self.assertEqual(len(lines), sc, "syscalls seen by the plugin vs -strace")
            self.assertEqual(len([l for l in lines if "= -1 errno" in l]), fl)


@unittest.skipUnless(shutil.which("gdb"), "needs gdb")
class QmpGdbstub(unittest.TestCase):
    """Round 3: a user-mode gdbstub session as user/main.md (-g endpoint,
    QEMU_GDB) and system/gdb.md (target remote, qqemu.sstepbits) describe it,
    against $QEMU_X86_64 or the installed qemu-x86_64."""

    def test_session(self):
        exe = _qemu_user()
        if not exe:
            self.skipTest("qemu-x86_64 not installed")
        port = 20000 + os.getpid() % 20000
        q = subprocess.Popen([exe, "-g", str(port), "/bin/echo", "hi-gdb"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
        try:
            time.sleep(1)
            g = subprocess.run(["gdb", "-q", "-batch", "-nx", "-ex", "set pagination off",
                                "-ex", "target remote localhost:%d" % port,
                                "-ex", "info registers rip", "-ex", "stepi",
                                "-ex", "maintenance packet qqemu.sstepbits",
                                "-ex", "catch syscall write", "-ex", "continue",
                                "-ex", "info registers rdi rdx", "-ex", "delete", "-ex", "continue", "/bin/echo"],
                               capture_output=True, text=True, timeout=180)
            out = q.communicate(timeout=60)[0]
        finally:
            if q.poll() is None:
                q.kill()
        self.assertIn("_start", g.stdout)
        self.assertIn('received: "ENABLE=1,NOIRQ=2,NOTIMER=4"', g.stdout)
        self.assertRegex(g.stdout, r"Catchpoint 1 \(call to syscall write\)")
        self.assertRegex(g.stdout, r"rdx\s+0x7\s")
        self.assertIn("exited normally", g.stdout)
        self.assertIn("hi-gdb", out)


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 (needs tmux)")
class QmpLivePicker(unittest.TestCase):
    """QMP half through the real pickers in tmux: rows, landing line, and ctrl-g (back)."""
    S = "test_tasks_qemu_qmp_%d" % os.getpid()

    @classmethod
    def setUpClass(cls):
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.S, "-x", "200", "-y", "50", "nvim"], check=True)
        time.sleep(3)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.S])

    def _keys(self, *k):
        subprocess.run(["tmux", "send-keys", "-t", self.S] + list(k))

    def _pane(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout

    def _prompt(self):
        m = re.search(r"│([^│]*?>[^│]*?)\s+(\d+)/(\d+)", self._pane())
        return (m.group(1).strip(), int(m.group(2))) if m else (None, 0)

    def _open(self, cmd, q, wait=15):
        self._keys("Escape", "Escape")
        time.sleep(0.3)
        self._keys(":" + cmd, "Enter")
        time.sleep(1.5)
        self._keys("-l", "--", q)
        t0 = time.time()
        while time.time() - t0 < wait:
            p, n = self._prompt()
            if p and q[-6:] in p and n > 0:
                time.sleep(1.0)
                return self._prompt()
            time.sleep(0.05)
        return self._prompt()

    def _where(self):
        """(file name, current line) of the current window, written by nvim
        to a temp file (the command line echo is not parsed)."""
        fd, out = tempfile.mkstemp(suffix=".txt")
        os.close(fd)
        try:
            self._keys("Escape")
            time.sleep(0.2)
            self._keys(":lua local f=io.open(%s,'w') f:write(vim.fn.expand('%%:t')..'\\n'..vim.api.nvim_get_current_line()) f:close()"
                       % json.dumps(out).replace('"', "'"), "Enter")
            for _ in range(40):
                time.sleep(0.05)
                with open(out, errors="replace") as fh:
                    got = fh.read()
                if got:
                    f, _nl, line = got.partition("\n")
                    return f, line
            return None, None
        finally:
            os.unlink(out)

    def test_enter_lands_on_the_command_heading(self):
        _need_qemu(self)
        p, n = self._open("DocsSymbol qemu", "query-status")
        self.assertGreater(n, 0)
        self._keys("Enter")
        time.sleep(1.5)
        f, line = self._where()
        self.assertEqual("qemu-qmp-ref.md", f)
        self.assertIn("Command query-status", line or "")

    def test_plugin_symbol_lands_on_its_definition(self):
        _need_qemu(self)
        p, n = self._open("DocsSymbol qemu", "qemu_plugin_register_vcpu_mem_cb")
        self.assertGreater(n, 0)
        self._keys("Enter")
        time.sleep(1.5)
        f, line = self._where()
        self.assertIn("qemu_plugin_register_vcpu_mem_cb", line or "")

    def _d_keeps_query(self, cmd, q):
        _need_qemu(self)
        p, n = self._open(cmd, q)
        self.assertGreater(n, 0, "%s %r showed no rows" % (cmd, q))
        self._keys("Enter")
        time.sleep(1.5)
        self._keys("Escape")
        time.sleep(0.2)
        self._keys("C-g")
        time.sleep(2.0)
        p2, _n = self._prompt()
        self._keys("Escape", "Escape")
        self.assertTrue(p2 and p2.split(">")[0] == p.split(">")[0] and q in p2,
                        "%s: ctrl-g reopened %r, want %r with the query" % (cmd, p2, p))

    def test_ctrl_g_after_docsgrep_reopens_the_grep_with_its_query(self):
        """ctrl-g after a :DocsGrep hit reopens the grep with its query (round 2:
        the back key reopened the previous provider picker, or nothing in a
        fresh session, because the grep picker never called set_last_picker)."""
        self._d_keeps_query("DocsGrep qemu", "qapi_event_send")

    def test_ctrl_g_after_docssymbol_keeps_the_query(self):
        """ctrl-g (back) reopens :DocsSymbol qemu with its query (it used to
        come back empty)."""
        self._d_keeps_query("DocsSymbol qemu", "qemu_plugin_outs")

    def test_ctrl_g_in_explore_source_returns_to_the_menu(self):
        """Doc page -> :Docs qemu -> v11.1.4 -> Explore source -> a file -> ctrl-g
        reopens the version menu it came from, with its query (round 3). In
        round 2 the back key (then D) gave "E21: Cannot make changes" because
        src.lua bound it only when the tree was entered with gs from a page."""
        _need_qemu(self)
        tree = _qsrc("v11.1.4")
        if not tree:
            self.skipTest("no v11.1.4 checkout")
        p, n = self._open("DocsSymbol qemu", "qemu_plugin_outs")
        self._keys("Enter")
        time.sleep(1.5)
        for k in (":Docs qemu", "v11.1.4", "Explore source"):
            if k.startswith(":"):
                self._keys("Escape", "Escape", k, "Enter")
            else:
                self._keys("-l", "--", k)
                time.sleep(0.8)
                self._keys("Enter")
            time.sleep(1.5)
        self._keys("-l", "--", "contrib/plugins/hotblocks.c")
        time.sleep(2)
        self._keys("Enter")
        time.sleep(2)
        self._keys("Escape", "C-g")
        time.sleep(2)
        p2, _n = self._prompt()
        self._keys("Escape", "Escape")
        self.assertTrue(p2 and p2.startswith("v11.1.4>"), "ctrl-g from the source buffer opened %r" % p2)

    def test_section_query_does_not_leak_into_its_page_list(self):
        """:Docs qemu -> v10.2.4 -> Browse documentation, type 'developer',
        Enter: the 'Developer Information>' page list opens with 'developer'
        already typed (4/84 rows), so typing the page wanted ('tcg plugins')
        gives 0 rows until the query is cleared (round 3, tmux). The query of
        the menu that was left should stay with that menu (ctrl-g resume)."""
        _need_qemu(self)
        self._keys("Escape", "Escape", ":Docs qemu", "Enter")
        time.sleep(1.5)
        for q in ("v11.1.4", "browse", "developer"):
            self._keys("-l", "--", q)
            time.sleep(0.8)
            self._keys("Enter")
            time.sleep(1.5)
        p2, _n = self._prompt()
        self._keys("Escape", "Escape")
        self.assertTrue(p2 and p2.startswith("Developer Information>"), p2)
        self.assertEqual("", p2.split(">", 1)[1].strip(), p2)

    def test_ctrl_g_after_docsfile_keeps_the_query(self):
        """ctrl-g (back) reopens :DocsFile qemu with its query (it used to
        come back empty)."""
        self._d_keeps_query("DocsFile qemu", "tcg plugins")


# ════════════════════════════════════════════════════════════════════════════
# Round 2 (2026-11-30): three projects built through the REAL pickers in tmux
# (reports/tasksim_qemu_machine.md has the per-lookup table: typed text, rank,
# preview, landing line, ctrl-g back, latency). Ground truth is QEMU's own source at
# the documented tag (~/.local/share/nvim/src/qemu/<ver>) and the api/ set.
#
#   P1 ProjectBoard    a new `-machine mydev-board` (AArch64, GICv3, UART, FDT, boot)
#   P2 ProjectDevices  a sysbus UART + a PCI DMA device (QOM, qdev props, MMIO,
#                      IRQ/GPIO, VMState, reset, MSI-X, DMA, timers, chardev,
#                      tracing, qtest/functional)
#   P3 ProjectCpuTcg   CPU model tweak, TCG ops, accel, gdbstub/-d
#
# Each lookup is (id, picker, query, expected row fragments, rank bound, gap):
#   picker  g = :DocsGrep qemu (M._grep_pipeline: the ranked rows the picker shows)
#           s = :DocsSymbol qemu (rows of M.symbols("qemu") through fzf --filter
#               with the picker's own SYMBOL_FZF options)
#           f = :DocsFile qemu (M._file_entries(<qemu scope>) through fzf --filter
#               with LIST_FZF, as docs_fzf_exec hands it)
#   gap     None: must pass.
#           ("decl", where): a name DECLARED in a public header at this tag that
#               :Docs cannot find. Not an upstream gap: the Source API set lists
#               undocumented structs/macros/static inlines ("Declarations without
#               a doc comment") but drops undocumented prototypes, plain-/* */
#               documented prototypes and headers with no /** block at all
#               (source_api_build.py, qemu mode). A plain test: it FAILS until
#               the build owner indexes them.
#           ("upstream", where): genuinely not in QEMU's documentation anywhere
#               (expectedFailure; where it really lives is the message).
# ════════════════════════════════════════════════════════════════════════════
QM_VER = "v11.1.4"   # the version :DocsGrep qemu searches (its prompt says so)
QM_SRC = os.path.expanduser("~/.local/share/nvim/src/qemu/" + QM_VER)
QM_API = os.path.join(QDIR, QM_VER, "api")

QM_P1 = [
    ("P1_01", "s", "MachineClass", ["boards.h"], 1, None),
    ("P1_02", "g", "default_ram_size", ["boards.h"], 1, None),
    ("P1_03", "g", "possible_cpu_arch_ids", ["boards.h"], 1, None),
    ("P1_04", "g", "DEFINE_MACHINE", ["boards.h"], 1, None),
    ("P1_05", "g", "DEFINE_MACHINE_AARCH64", ["machines-qom.h"], 5,
     ("decl", "include/hw/arm/machines-qom.h:42 (#define, plain /* */ comment; the header has no /** block so no API page)")),
    ("P1_06", "g", "compat_props", ["boards.h"], 3, None),
    ("P1_07", "g", "hw_compat", ["Backwards compatibility", "devel/migration/compatibility.md"], 1, None),
    ("P1_08", "s", "OBJECT_DECLARE_SIMPLE_TYPE", ["qom/object.h"], 2, None),
    ("P1_09", "s", "memory_region_init_ram", ["memory.h", "devel/memory.md"], 1, None),
    ("P1_10", "g", "memory_region_init_alias", ["The memory API", "memory.h"], 1, None),
    ("P1_11", "g", "get_system_memory", ["address-spaces.h"], 5,
     ("decl", "include/system/address-spaces.h:25 (prototype under a plain /* */ comment)")),
    ("P1_12", "g", "memory_region_add_subregion", ["The memory API", "memory.h"], 1, None),
    # (the published page that documents qdev_new, devel/qdev-api.md, is
    # generated from the same header doc comment and leads; the raw api/
    # header page follows: the documenting page is in the top 2)
    ("P1_13", "s", "qdev_new", ["qdev.h", "devel/qdev-api.md"], 2, None),
    ("P1_14", "s", "sysbus_create_simple", ["sysbus.h"], 1, None),
    ("P1_15", "g", "sysbus_realize_and_unref", ["sysbus.h"], 5,
     ("decl", "include/hw/core/sysbus.h:89 (prototype, no comment)")),
    ("P1_16", "g", "sysbus_mmio_map", ["sysbus.h"], 5, ("decl", "include/hw/core/sysbus.h:83 (prototype, no comment)")),
    ("P1_17", "g", "sysbus_connect_irq", ["sysbus.h"], 5, ("decl", "include/hw/core/sysbus.h:80 (prototype, no comment)")),
    ("P1_18", "g", "qemu_fdt_setprop_cells", ["device_tree.h"], 1, None),
    ("P1_19", "g", "qemu_fdt_add_subnode", ["device_tree.h"], 5,
     ("decl", "include/system/device_tree.h:123 (prototype, no comment)")),
    ("P1_20", "s", "arm_load_kernel", ["hw/arm/boot.h"], 1, None),
    ("P1_21", "s", "arm_boot_info", ["hw/arm/boot.h"], 1, None),
    ("P1_22", "g", "gic-version", ["‘virt’ generic virtual platform", "system/arm/virt.md"], 1, None),
    ("P1_23", "s", "GICv3State", ["arm_gicv3_common.h"], 1, None),
    ("P1_24", "g", "aia=", ["RISC-V AIA", "riscv/virt", "Generic Virtual Platform"], 3, None),
    ("P1_25", "f", "kconfig", ["devel/kconfig.md"], 1, None),
    ("P1_27", "g", "source_set", ["build system", "devel/build-system.md"], 1, None),
    ("P1_28", "f", "arm virt", ["system/arm/virt.md"], 2, None),
    ("P1_29", "g", "highmem", ["‘virt’ generic virtual platform", "system/arm/virt.md"], 1, None),
    ("P1_32", "s", "riscv_load_kernel", ["riscv/boot.h"], 1,
     ("decl", "include/hw/riscv/boot.h:68 (prototype, no comment; the header has no /** block)")),
    ("P1_33", "g", "-machine", ["Invocation", "system/invocation.md"], 1, None),
    ("P1_34", "g", "max_cpus", ["boards.h"], 2, None),
    ("P1_35", "s", "compat_props_add", ["boards.h"], 1, None),
    ("P1_36", "s", "object_class_property_add_bool", ["qom/object.h"], 1,
     ("decl", "include/qom/object.h:1884 (prototype; only object_property_add_bool above it has a /** block)")),
    ("P1_37", "g", "qemu_fdt_setprop_string", ["device_tree.h"], 1, None),
    ("P1_38", "s", "qdev_connect_gpio_out", ["qdev"], 1, None),
    ("P1_39", "s", "qdev_realize", ["qdev"], 1, None),
    ("P1_41", "g", "aarch64_machine_interfaces", ["machines-qom.h"], 5,
     ("decl", "include/hw/arm/machines-qom.h:29 (extern array, plain comment)")),
    ("P1_42", "s", "serial_hd", ["system/system.h"], 1, ("decl", "include/system/system.h:75 (plain /* */ comment)")),
    ("P1_43", "s", "object_property_set_bool", ["qom/object.h", "devel/qom-api.md"], 1, None),  # (qom-api.md renders object.h's kernel-doc, as for qdev_new)
    ("P1_44", "s", "gicv3_class_name", ["arm_gicv3_common.h"], 1, None),
    ("P1_46", "f", "riscv virt", ["system/riscv/virt.md"], 2, None),
    ("P1_47", "g", "riscv,aplic", ["riscv"], 5,
     ("upstream", "the APLIC's DT compatible is only in hw/riscv/virt.c (fdt) and the Linux DT bindings "
                  "(Documentation/devicetree/bindings/interrupt-controller/riscv,aplic.yaml); QEMU's docs say aia=aplic")),
]
QM_P2 = [
    ("P2_01", "s", "TypeInfo", ["devel/qom-api.md", "qom/object.h"], 1, None),
    ("P2_02", "g", "class_init", ["The QEMU Object Model", "devel/qom.md"], 2, None),
    ("P2_03", "g", "instance_init", ["QEMU Object Model (QOM) API Reference", "devel/qom-api.md", "The QEMU Object Model"], 4, None),
    ("P2_04", "s", "DeviceClass", ["qdev"], 1, None),
    ("P2_05", "g", "device_class_set_props", ["qdev"], 1, None),
    ("P2_06", "g", "DEFINE_PROP_UINT32", ["qdev-properties.h"], 1, None),
    ("P2_07", "g", "DEFINE_PROP_CHR", ["qdev-properties-system.h"], 5,
     ("decl", "include/hw/core/qdev-properties-system.h:43 (#define; the header has no /** block so no API page)")),
    ("P2_08", "s", "MemoryRegionOps", ["memory.h"], 1, None),
    ("P2_09", "g", "DEVICE_LITTLE_ENDIAN", ["memory.h"], 1, None),
    ("P2_10", "g", "min_access_size", ["The memory API", "devel/memory.md"], 1, None),
    ("P2_11", "s", "qemu_set_irq", ["hw/core/irq.h"], 1, ("decl", "include/hw/core/irq.h:20 (prototype, no comment)")),
    ("P2_12", "g", "qdev_init_gpio_in", ["qdev"], 1, None),
    ("P2_13", "g", "sysbus_init_mmio", ["sysbus.h"], 5, ("decl", "include/hw/core/sysbus.h:71 (prototype, no comment)")),
    ("P2_14", "s", "VMStateDescription", ["vmstate.h"], 1, None),
    ("P2_15", "g", "VMSTATE_UINT32_ARRAY", ["vmstate.h"], 1, None),
    ("P2_16", "g", "minimum_version_id", ["Migration framework", "vmstate.h"], 1, None),
    ("P2_17", "g", "subsections", ["Migration framework"], 1, None),
    ("P2_18", "g", "resettable_class_set_parent_phases", ["resettable.h", "Reset in QEMU"], 1, None),
    ("P2_19", "g", "phases.hold", ["Reset in QEMU"], 1, None),
    ("P2_20", "s", "PCIDeviceClass", ["pci_device.h"], 1, None),
    ("P2_21", "g", "pci_register_bar", ["hw/pci/pci.h"], 5,
     ("decl", "include/hw/pci/pci.h:253 (prototype, no comment; only multi-process.md:221 names it)")),
    ("P2_22", "g", "msix_init", ["msix.h"], 5, ("decl", "include/hw/pci/msix.h:10 (prototype; the header has no /** block)")),
    ("P2_23", "s", "pci_dma_read", ["pci_device.h"], 1, None),
    ("P2_24", "g", "dma_memory_read", ["dma.h", "Load and Store"], 1, None),
    ("P2_25", "g", "address_space_rw", ["memory.h", "The memory API", "Load and Store"], 1, None),
    ("P2_26", "s", "timer_new_ns", ["qemu/timer.h"], 1, None),
    ("P2_27", "g", "timer_mod", ["timer.h"], 1, None),
    ("P2_28", "s", "qemu_chr_fe_set_handlers", ["char-fe.h"], 1, None),
    ("P2_29", "g", "qemu_chr_fe_write_all", ["char-fe.h"], 1, None),
    ("P2_30", "f", "tracing", ["devel/tracing.md"], 1, None),
    ("P2_31", "g", "trace-events", ["Tracing"], 1, None),
    ("P2_32", "g", "qtest_writel", ["QTest", "devel/testing/qtest.md"], 1, None),
    ("P2_33", "g", "set_machine", ["Functional testing", "devel/testing/functional.md"], 1, None),
    ("P2_34", "f", "pci subsystem", ["devel/pci.md"], 1, None),
    ("P2_35", "g", "OBJECT_DECLARE_TYPE", ["QEMU Object Model", "qom/object.h", "devel/qom"], 1, None),
    ("P2_36", "g", "unrealize", ["qdev"], 1, None),
    ("P2_37", "s", "SysBusDevice", ["sysbus.h"], 1, None),
    ("P2_38", "g", "VMSTATE_PCI_DEVICE", ["pci_device.h"], 1, None),
    ("P2_39", "s", "fifo8_push", ["fifo8.h"], 1, None),
    ("P2_40", "g", "VMSTATE_FIFO8", ["fifo8.h"], 1, None),
    ("P2_41", "g", "VMSTATE_MSIX", ["msix.h"], 5, ("decl", "include/hw/pci/msix.h:63 (#define; the header has no /** block)")),
    ("P2_42", "g", "msix_notify", ["msix.h"], 5, ("decl", "include/hw/pci/msix.h:42 (prototype; the header has no /** block)")),
    ("P2_43", "g", "INTERFACE_CONVENTIONAL_PCI_DEVICE", ["pci_device.h"], 1, None),
    ("P2_44", "g", "PCI_VENDOR_ID_QEMU", ["pci", "PCI"], 1, None),
    ("P2_45", "s", "qemu_chr_fe_accept_input", ["char-fe.h"], 1, None),
    ("P2_46", "s", "qemu_clock_get_ns", ["qemu/timer.h"], 1,
     ("decl", "include/qemu/timer.h:97 (documented in a plain /* comment headed 'qemu_clock_get_ns;' - its siblings "
              "qemu_clock_get_ms/us are indexed)")),
    ("P2_47", "s", "qdev_prop_set_uint32", ["qdev-properties.h"], 1,
     ("decl", "include/hw/core/qdev-properties.h (prototype, no comment)")),
    ("P2_48", "g", "trace_event_get_state", ["Tracing"], 2, None),
    ("P2_49", "g", "qtest_init", ["QTest", "qtest"], 1, None),
    ("P2_50", "g", "wait_for_console_pattern", ["functional"], 5,
     ("upstream", "not in docs/devel/testing/functional.rst; only the docstring in "
                  "tests/functional/qemu_test/cmd.py (wait_for_console_pattern)")),
]
QM_P3 = [
    ("P3_01", "f", "cpu models", ["system/qemu-cpu-models.md"], 1, None),
    ("P3_02", "g", "-cpu help", ["Invocation", "CPU model", "manpage"], 1, None),
    ("P3_03", "f", "arm cpu features", ["system/arm/cpu-features.md"], 1, None),
    ("P3_04", "g", "pauth-impdef", ["Arm CPU Features"], 1, None),
    ("P3_05", "g", "sve-default-vector-length", ["Arm CPU Features"], 1, None),
    ("P3_06", "s", "CPUState", ["hw/core/cpu.h"], 1, None),
    ("P3_07", "s", "CPUClass", ["hw/core/cpu.h"], 1, None),
    ("P3_08", "f", "tcg ops", ["devel/tcg-ops.md"], 1, None),
    ("P3_09", "g", "mov_i32", ["TCG Intermediate Representation"], 1, None),
    ("P3_10", "g", "tcg_gen_addi_i32", ["tcg-op-common.h"], 5,
     ("decl", "include/tcg/tcg-op-common.h:94 (prototype under a '/* 32 bit ops */' group comment; "
              "api/tcg/tcg-op-common.h.md exists but lists none of the tcg_gen_* ops)")),
    ("P3_11", "g", "TranslationBlock", ["tcg.h", "exec/translation-block.h", "Translator Internals", "Multi-threaded TCG"], 1, None),  # (the struct moved to exec/translation-block.h)
    ("P3_12", "f", "decodetree", ["devel/decodetree.md"], 1, None),
    ("P3_13", "g", "-accel", ["Invocation"], 1, None),
    # the rst says "--accel"; the page shows "–accel" (smartquotes): the
    # search folds dashes, so the typed "--" form must still reach it
    ("P3_14", "g", "--accel tcg,thread=single", ["Multi-threaded TCG"], 2, None),
    ("P3_15", "g", "-d item", ["Invocation"], 1, None),
    ("P3_16", "g", "in_asm", ["log-items", "-d log items"], 1, None),
    ("P3_17", "g", "-gdb tcp", ["GDB usage", "Invocation"], 1, None),
    ("P3_18", "g", "-s -S", ["GDB usage"], 2, None),
    ("P3_19", "g", "one-insn-per-tb", ["Invocation", "manpage", "User space", "Monitor"], 5, None),
    ("P3_20", "f", "gdb", ["system/gdb.md"], 1, None),
    ("P3_21", "g", "maintenance packet", ["GDB usage"], 1, None),
    ("P3_22", "f", "multi-threaded tcg", ["devel/multi-thread-tcg.md"], 1, None),
    ("P3_23", "s", "tcg_enabled", ["system/tcg.h"], 1, None),
    ("P3_24", "g", "-cpu max", ["Arm CPU Features", "CPU model", "Invocation", "virt"], 1, None),
]
# Round 3 (2026-11-30 evening): a second board and a second device type.
#   P4 ProjectRiscvBoard  `-machine mydev-rv`: hart array, ACLINT, PLIC, ROM reset
#                         vector, OpenSBI firmware + kernel + FDT
#   P5 ProjectVirtio      a virtio device (one queue) and its virtio-pci proxy
QM_P4 = [
    ("P4_01", "f", "riscv virt", ["system/riscv/virt.md"], 2, None),
    ("P4_02", "s", "RISCVHartArrayState", ["riscv_hart.h"], 1, None),
    ("P4_03", "g", "TYPE_RISCV_HART_ARRAY", ["riscv_hart.h"], 1, None),
    ("P4_04", "s", "sifive_plic_create", ["sifive_plic.h"], 1, None),
    ("P4_05", "s", "riscv_aclint_swi_create", ["riscv_aclint.h"], 1, None),
    ("P4_06", "s", "riscv_aclint_mtimer_create", ["riscv_aclint.h"], 1, None),
    ("P4_07", "g", "RISCV_ACLINT_DEFAULT_TIMEBASE_FREQ", ["riscv_aclint.h"], 1,
     ("decl", "include/hw/intc/riscv_aclint.h:78 (enumerator of an anonymous enum: anonymous-enum "
              "enumerators are not indexed)")),
    ("P4_08", "s", "riscv_load_kernel", ["riscv/boot.h"], 1, None),
    ("P4_09", "s", "riscv_load_fdt", ["riscv/boot.h"], 1, None),
    ("P4_10", "s", "riscv_setup_rom_reset_vec", ["riscv/boot.h"], 1, None),
    ("P4_11", "s", "RISCVBootInfo", ["riscv/boot.h"], 1, None),
    ("P4_12", "s", "riscv_find_firmware", ["riscv/boot.h"], 1, None),
    ("P4_13", "g", "riscv64_machine_interfaces", ["riscv/machines-qom.h"], 1, None),
    ("P4_14", "s", "riscv_plic_hart_config_string", ["riscv/boot.h"], 1, None),
    ("P4_15", "s", "memory_region_init_rom", ["memory.h", "devel/memory.md"], 1, None),  # (memory.md renders the same kernel-doc)
    ("P4_16", "g", "opensbi", ["virt", "RISC-V"], 3, None),
    ("P4_17", "g", "-bios", ["Invocation", "virt", "RISC-V"], 3, None),
    ("P4_18", "f", "riscv aia", ["riscv-aia"], 1, None),
    ("P4_19", "s", "riscv_aplic_create", ["riscv_aplic.h"], 1, None),
    ("P4_20", "g", "rva23s64", ["RISC-V", "riscv"], 5,
     ("upstream", "the RVA23 profile CPU models are only in target/riscv/cpu.c:2324 (.name = \"rva23s64\") "
                  "and `-cpu help`; docs/system/target-riscv.rst does not list them")),
    ("P4_21", "s", "create_board_device_tree", ["fdt-common.h"], 1, None),
    ("P4_22", "s", "MemMapEntry", ["hwaddr.h"], 1, None),
]
QM_P5 = [
    ("P5_01", "f", "virtio backends", ["devel/virtio-backends.md"], 1, None),
    ("P5_02", "s", "VirtIODevice", ["virtio.h"], 1, None),
    ("P5_03", "s", "VirtioDeviceClass", ["virtio.h"], 1, None),
    ("P5_04", "s", "virtio_init", ["virtio.h"], 1, None),
    ("P5_05", "s", "virtio_add_queue", ["virtio.h"], 1, None),
    ("P5_06", "s", "virtqueue_pop", ["virtio.h"], 1, None),
    ("P5_07", "s", "virtqueue_push", ["virtio.h"], 1, None),
    ("P5_08", "s", "virtio_notify", ["virtio.h"], 1, None),
    ("P5_09", "s", "iov_from_buf", ["iov.h"], 1, None),
    ("P5_10", "g", "VMSTATE_VIRTIO_DEVICE", ["virtio.h"], 1, None),
    ("P5_11", "s", "virtio_cleanup", ["virtio.h"], 1, None),
    ("P5_12", "s", "virtio_delete_queue", ["virtio.h"], 1, None),
    ("P5_13", "s", "VirtioPCIDeviceTypeInfo", ["virtio-pci.h"], 1, None),
    ("P5_14", "s", "virtio_pci_types_register", ["virtio-pci.h"], 1, None),
    ("P5_15", "s", "virtio_instance_init_common", ["virtio.h"], 1, None),
    ("P5_16", "g", "virtio_add_feature", ["virtio.h", "virtio-backends"], 1, None),
    ("P5_17", "g", "VIRTIO_ID_RNG", ["virtio_ids.h"], 1, None),
    ("P5_18", "g", "PCI_VENDOR_ID_REDHAT_QUMRANET", ["pci.h", "pci_ids.h", "PCI IDs"], 1, None),
    ("P5_20", "g", "VirtIOPCIProxy", ["virtio-pci.h", "Writing VirtIO"], 1, None),
    ("P5_21", "g", "DEV_NVECTORS_UNSPECIFIED", ["qdev.h", "virtio-pci.h"], 1,
     ("decl", "include/hw/core/qdev.h:73 (enumerator of an anonymous enum; only virtio-backends.md:79 uses it)")),
    ("P5_22", "g", "virtio_vdev_has_feature", ["virtio.h"], 1, None),
]
QM_ALL = QM_P1 + QM_P2 + QM_P3 + QM_P4 + QM_P5

MCOLLECT_LUA = r"""
vim.notify = function() end
local d = require("config.docs")
local IN = vim.json.decode(INPUT)
local scope = d._set_scope("qemu")
local out = { pipe = {}, files = {}, scope = scope }
for i, q in ipairs(IN.grep) do
  out.pipe[i] = (d._grep_pipeline(q, scope))
end
out.files = (d._file_entries(scope))
local LIST = { ["--tiebreak"] = "begin,chunk,length,index", ["--no-multi"] = true }
out.file_opts = d._list_fzf_opts(out.files, LIST)
out.sym_fzf = d._SYMBOL_FZF or vim.empty_dict()
io.stdout:write(vim.json.encode(out))
"""

_MDATA = None


def mdata():
    global _MDATA
    if _MDATA is None:
        grep_qs = sorted({q for (_i, k, q, _e, _n, _g) in QM_ALL if k == "g"})
        out = nvim_lua(MCOLLECT_LUA.replace("INPUT", json.dumps(json.dumps({"grep": grep_qs}))))
        _MDATA = json.loads(out)
        _MDATA["grep_index"] = {q: i for i, q in enumerate(grep_qs)}
    return _MDATA


_MPIPE = {}


def mpipe(q):
    """Ranked :DocsGrep qemu rows for q: [display, kind, path, lnum, col, provider, title, text, exact]."""
    if q not in _MPIPE:
        cmd = mdata()["pipe"][mdata()["grep_index"][q]]
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=180)
        _MPIPE[q] = [(_ANSI.sub("", l).split("\t") + [""] * 9)[:9] for l in p.stdout.split("\n") if l]
    return _MPIPE[q]


def _fold(s):
    # dashes folded (Sphinx en dashes), and "-"/"_" read as a space: the
    # heading "Trace events" is the right landing for "trace-events"
    return re.sub(r"[‐-―−_-]", " ", s).lower()


def _line_at(path, lnum):
    try:
        with open(path, errors="replace") as fh:
            lines = fh.read().split("\n")
    except OSError:
        return ""
    n = int(lnum or 0)
    return "\n".join(lines[max(0, n - 2):n + 1])


def m_lookup(kind, q):
    """-> list of (display text, path, lnum) as the picker lists them."""
    if kind == "g":
        return [(r[0] + " " + r[6], r[2], r[3]) for r in mpipe(q) if r[1] != "n"]
    if kind == "s":
        rows = data()["symbols"]
        got = fzf_filter(rows, q, data().get("sym_opts"))
        out = []
        for r in got:
            parts = str(r).split("\t")
            out.append((sym_display(r), "", ""))
        return out
    if kind == "f":
        got = fzf_filter(mdata()["files"], q, mdata().get("file_opts"))
        return [(r, "", "") for r in got]
    raise ValueError(kind)


def _make_m(lid, kind, q, exp, n, gap):
    def t(self):
        _need_qemu(self)
        _need_fzf(self)
        rows = m_lookup(kind, q)
        r = next((k for k, row in enumerate(rows, 1) if any(e.lower() in (row[0] + " " + row[1]).lower() for e in exp)), 0)
        where = (" - %s: %s" % gap) if gap else ""
        picker = {"g": ":DocsGrep qemu", "s": ":DocsSymbol qemu", "f": ":DocsFile qemu"}[kind]
        self.assertTrue(0 < r <= n, "%s %s %r: %s at row %d of %d (want <= %d)%s; top: %s"
                        % (lid, picker, q, exp, r, len(rows), n, where, [row[0][:80] for row in rows[:3]]))
        if kind == "g":
            # Enter lands on the row's line: that line (+-1) holds the query
            # (dashes folded: the pages keep Sphinx's en dashes)
            row = rows[r - 1]
            if row[1] and row[2]:
                near = _line_at(row[1], row[2])
                self.assertIn(_fold(q.split()[0]).strip(), _fold(near),
                              "%s %r: row %d opens %s:%s, which does not show it" % (lid, q, r, row[1], row[2]))
    if gap and gap[0] == "upstream":
        return xfail(t)
    return t


class _MachineBase(unittest.TestCase):
    pass


class ProjectBoard(_MachineBase):
    """P1: a new AArch64 board -machine mydev-board (MachineClass, memory map,
    CPUs, GICv3, sysbus UART, FDT, arm_load_kernel, -machine options, compat
    props, Kconfig/meson, docs page)."""


class ProjectDevices(_MachineBase):
    """P2: a sysbus UART and a PCI DMA device (QOM, qdev properties,
    MemoryRegionOps, IRQ/GPIO, VMState, Resettable, PCI BARs/MSI-X, DMA,
    timers, chardev, tracing, qtest/functional)."""


class ProjectCpuTcg(_MachineBase):
    """P3: CPU model tweak, TCG ops, accelerators, gdbstub and -d debugging."""


class ProjectRiscvBoard(_MachineBase):
    """P4: a second board, RISC-V virt-like `-machine mydev-rv` (hart array,
    ACLINT, PLIC, mask ROM reset vector, OpenSBI + kernel + FDT)."""


class ProjectVirtio(_MachineBase):
    """P5: a virtio device (VirtIODevice, one virtqueue, features, VMState)
    and its virtio-pci proxy (VirtioPCIDeviceTypeInfo)."""


for _cls, _set in ((ProjectBoard, QM_P1), (ProjectDevices, QM_P2), (ProjectCpuTcg, QM_P3),
                   (ProjectRiscvBoard, QM_P4), (ProjectVirtio, QM_P5)):
    for (_id, _k, _q, _e, _n, _g) in _set:
        setattr(_cls, "test_%s_%s_%s" % (_id, _k, re.sub(r"\W+", "_", _q).strip("_")), _make_m(_id, _k, _q, _e, _n, _g))


class SourceApiDeclarations(unittest.TestCase):
    """Build (source_api_build.py, qemu mode): every name a board/device author
    calls, DECLARED in a public header at the tag, is findable in the api/ set's
    symbols.tsv (as the undocumented structs/macros already are under
    "Declarations without a doc comment"). Verified against the tree at the tag."""
    NAMES = [
        ("sysbus_realize_and_unref", "include/hw/core/sysbus.h"),
        ("sysbus_mmio_map", "include/hw/core/sysbus.h"),
        ("sysbus_connect_irq", "include/hw/core/sysbus.h"),
        ("sysbus_init_mmio", "include/hw/core/sysbus.h"),
        ("sysbus_init_irq", "include/hw/core/sysbus.h"),
        ("qemu_set_irq", "include/hw/core/irq.h"),
        ("get_system_memory", "include/system/address-spaces.h"),
        ("create_device_tree", "include/system/device_tree.h"),
        ("qemu_fdt_add_subnode", "include/system/device_tree.h"),
        ("qemu_fdt_setprop_cell", "include/system/device_tree.h"),
        ("pci_register_bar", "include/hw/pci/pci.h"),
        ("msix_init", "include/hw/pci/msix.h"),
        ("msix_notify", "include/hw/pci/msix.h"),
        ("msi_init", "include/hw/pci/msi.h"),
        ("DEFINE_PROP_CHR", "include/hw/core/qdev-properties-system.h"),
        ("qdev_prop_set_chr", "include/hw/core/qdev-properties.h"),
        ("qdev_prop_set_uint32", "include/hw/core/qdev-properties.h"),
        ("serial_hd", "include/system/system.h"),
        ("DEFINE_MACHINE_AARCH64", "include/hw/arm/machines-qom.h"),
        ("pl011_create", "include/hw/char/pl011.h"),
        ("riscv_load_kernel", "include/hw/riscv/boot.h"),
        ("tcg_gen_addi_i32", "include/tcg/tcg-op-common.h"),
        ("qemu_clock_get_ns", "include/qemu/timer.h"),
        ("object_class_property_add_bool", "include/qom/object.h"),
        # round 3: enumerators of anonymous enums
        ("DEV_NVECTORS_UNSPECIFIED", "include/hw/core/qdev.h"),
        ("RISCV_ACLINT_DEFAULT_TIMEBASE_FREQ", "include/hw/intc/riscv_aclint.h"),
        ("RISCV_ACLINT_SWI_SIZE", "include/hw/intc/riscv_aclint.h"),
    ]

    def test_declared_names_are_indexed(self):
        tsv = os.path.join(QM_API, "symbols.tsv")
        if not os.path.isfile(tsv):
            self.skipTest("no %s api set" % QM_VER)
        have = set()
        with open(tsv, errors="replace") as fh:
            for ln in fh:
                have.add(ln.split("\t", 1)[0])
        bad = []
        for name, hdr in self.NAMES:
            path = os.path.join(QM_SRC, hdr)
            if os.path.isfile(path):
                with open(path, errors="replace") as fh:
                    if not re.search(r"\b%s\b" % re.escape(name), fh.read()):
                        bad.append("%s: oracle says it is no longer in %s (update this list)" % (name, hdr))
                        continue
            if name not in have:
                bad.append("%s (%s)" % (name, hdr))
        self.assertEqual([], bad, "declared in the headers at %s but absent from api/symbols.tsv "
                         "(owner: build, source_api_build.py: list undocumented prototypes and "
                         "headers without a /** block too)" % QM_VER)

    def test_index_summaries_have_no_type_words(self):
        """The Source API menu rows summarise each header's names; 'void',
        'int64_t' and repeated names are parser leftovers, not names
        (api/index.tsv: 'accel/accel-cpu-ops.h  (AccelOpsClass, void, void, int64_t, ...)')."""
        idx = os.path.join(QM_API, "index.tsv")
        if not os.path.isfile(idx):
            self.skipTest("no api index")
        bad = []
        with open(idx, errors="replace") as fh:
            for ln in fh:
                m = re.search(r"\(([^)]*)\)\t", ln)
                if m and re.search(r"(^|, )(void|int|int64_t|uint32_t|bool|char)(,|$)", m.group(1)):
                    bad.append(ln.split("\t")[1][:90])
        self.assertEqual([], bad[:5], "%d index rows list C type words as names" % len(bad))

    def test_macro_uses_are_not_function_symbols(self):
        """:DocsSymbol OBJECT_DECLARE_SIMPLE_TYPE lists a use in
        hw/arm/allwinner-r40.h as a (c:function) ABOVE the macro's definition in
        qom/object.h: a macro invocation is not a function declaration."""
        tsv = os.path.join(QM_API, "symbols.tsv")
        if not os.path.isfile(tsv):
            self.skipTest("no api set")
        bad = []
        with open(tsv, errors="replace") as fh:
            for ln in fh:
                p = ln.rstrip("\n").split("\t")
                if len(p) >= 3 and p[0] in ("OBJECT_DECLARE_SIMPLE_TYPE", "OBJECT_DECLARE_TYPE", "DECLARE_INSTANCE_CHECKER") \
                        and p[1] == "c:function":
                    bad.append("%s -> %s" % (p[0], p[2]))
        self.assertEqual([], bad[:5])


class VersionsOnDisk(unittest.TestCase):
    """Every QEMU version the version picker marks downloaded (✓) can be searched.
    v10.2.4 had api/ and an interrupted site.new/ but no site/: 'Search this
    version' started a network rebuild instead of searching (owner: build)."""

    def test_no_half_built_site(self):
        _need_qemu(self)
        bad = []
        for v in sorted(os.listdir(QDIR)):
            d = os.path.join(QDIR, v)
            if os.path.isdir(d) and os.path.isdir(os.path.join(d, "site.new")) and not os.path.isdir(os.path.join(d, "site")):
                bad.append(v)
        self.assertEqual([], bad, "site.new/ without site/ (an interrupted build left behind)")


class SourceTreePrepare(unittest.TestCase):
    """src_prepare.py: a QEMU tree that was prepared with meson keeps a real
    compile database. 2026-11-30 11:27 opening v11.1.4's Explore source re-ran
    prepare (schema 3 -> 4), 'configure failed: flex', and left build/ without
    build.ninja and compile_commands.json synthesized (owner: src-lsp). (flex
    itself is optional for QEMU: v10.2.4 is mode=meson with flex missing.)"""

    def test_qemu_trees_keep_meson_database(self):
        root = os.path.expanduser("~/.local/share/nvim/src/qemu")
        if not os.path.isdir(root):
            self.skipTest("no QEMU source trees")
        bad = []
        for v in sorted(os.listdir(root)):
            st = os.path.join(root, v, ".src_prepare.json")
            if not os.path.isfile(st):
                continue
            with open(st) as fh:
                j = json.load(fh)
            q = (j.get("results") or {}).get("qemu") or {}
            if j.get("status") == "running" or not j.get("finished"):
                continue  # being prepared right now: judge the finished state only
            if q.get("mode") != "meson":
                bad.append("%s: mode=%s status=%s missing=%s" % (v, q.get("mode"), q.get("status"), q.get("missing_tools")))
        self.assertEqual([], bad)


class MachineNegative(unittest.TestCase):
    """Negative lookups from the board/device work, through the ranked pipeline."""

    def setUp(self):
        _need_qemu(self)

    def test_made_up_name_is_one_no_match_row(self):
        rows = [r for r in _neg_pipe("qemu_mydev_frobnicate_xyzzy")]
        self.assertEqual(["n"], [r[1] for r in rows])

    def test_300_chars_is_one_no_match_row(self):
        rows = _neg_pipe("sysbus " * 50)
        self.assertEqual(["n"], [r[1] for r in rows])

    def test_scoped_symbol_and_file_do_not_leak(self):
        _need_fzf(self)
        self.assertEqual([], fzf_filter(data()["symbols"], "bpf_map_lookup_elem", data().get("sym_opts")))
        files = mdata()["files"]
        self.assertTrue(files)
        self.assertEqual([], [r for r in fzf_filter(files, "xdp tutorial", mdata().get("file_opts")) if "[qemu" not in r][:3])


def _neg_pipe(q):
    d = nvim_lua("vim.notify=function() end local d=require('config.docs') "
                 "io.stdout:write(d._grep_pipeline(%s, d._set_scope('qemu')))" % json.dumps(q))
    p = subprocess.run(["sh", "-c", d], capture_output=True, text=True, errors="replace", timeout=120)
    return [(_ANSI.sub("", l).split("\t") + [""] * 9)[:9] for l in p.stdout.split("\n") if l]


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 (needs tmux)")
class MachineLiveNavigation(unittest.TestCase):
    """Back-navigation in the real pickers (tmux). Plan §3: ctrl-g reopens the picker
    a page came from WITH its query; from Explore source, ctrl-g returns to where
    it came from. Owner: viewer (docs.lua / search.lua / src.lua)."""
    S = "test_tasks_qemu_nav_%d" % os.getpid()

    @classmethod
    def setUpClass(cls):
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.S, "-x", "220", "-y", "50", "nvim"], check=True)
        time.sleep(3)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.S])

    def _k(self, *k, lit=False):
        subprocess.run(["tmux", "send-keys", "-t", self.S] + (["-l", "--"] if lit else []) + list(k))

    def _cap(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout

    def _open_and_back(self, cmd, q):
        self._k("Escape", "Escape")
        time.sleep(0.3)
        self._k(":" + cmd, lit=True)
        self._k("Enter")
        time.sleep(2)
        self._k(q, lit=True)
        time.sleep(3)
        self._k("Enter")
        time.sleep(2.5)
        self._k("C-g")
        time.sleep(4)
        return self._cap()

    def test_D_after_docsgrep_reopens_grep_with_query(self):
        _need_qemu(self)
        pane = self._open_and_back("DocsGrep qemu", "VMSTATE_UINT32_ARRAY")
        self.assertRegex(pane, r"Docs grep \(qemu[^\n]*> VMSTATE_UINT32_ARRAY",
                         "ctrl-g after a :DocsGrep hit should reopen the grep with its query "
                         "(docs_grep never calls set_last_picker)")

    def test_D_after_docssymbol_keeps_query(self):
        _need_qemu(self)
        pane = self._open_and_back("DocsSymbol qemu", "timer_mod")
        self.assertRegex(pane, r"Docs symbols \(qemu\)> timer_mod", "ctrl-g reopened the symbol picker without its query")

    def test_ctrl_g_in_explore_source_returns_to_the_version_menu(self):
        """:Docs qemu -> v11.1.4 -> Explore source -> a file -> ctrl-g goes back
        to the version menu (round 2: D was unmapped there, E21)."""
        _need_qemu(self)
        if not os.path.isdir(QM_SRC):
            self.skipTest("no %s checkout" % QM_VER)
        self._k("Escape", "Escape")
        time.sleep(0.3)
        self._k(":Docs qemu", lit=True)
        self._k("Enter")
        time.sleep(1.5)
        for row in (QM_VER, "Explore source"):
            self._k(row, lit=True)
            time.sleep(0.8)
            self._k("Enter")
            time.sleep(2)
        self._k("hw/arm/imx8mm-evk.c", lit=True)
        time.sleep(2)
        self._k("Enter")
        time.sleep(2)
        self._k("C-g")
        time.sleep(2.5)
        pane = self._cap()
        self._k("Escape", "Escape")
        self.assertRegex(pane, r"%s>" % re.escape(QM_VER), "ctrl-g in a source buffer did not reopen the version menu")


@unittest.skipUnless(os.environ.get("DOCS_SPEED_TESTS") and shutil.which("tmux"),
                     "quiet-machine pass only: set DOCS_SPEED_TESTS=1 (the tasksim run was on load ~110)")
class MachineSpeed(unittest.TestCase):
    """Plan §5 bounds, keystroke -> first row in tmux. Asserted only in the
    separate quiet-machine pass; the loaded-machine timings are in the report."""
    S = "test_tasks_qemu_speed_%d" % os.getpid()

    @classmethod
    def setUpClass(cls):
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.S, "-x", "220", "-y", "50", "nvim"], check=True)
        time.sleep(3)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.S])

    def _first_row(self, cmd, q, wait=10):
        t = ["tmux", "send-keys", "-t", self.S]
        subprocess.run(t + ["Escape", "Escape"])
        time.sleep(0.3)
        t_open = time.time()
        subprocess.run(t + [":" + cmd, "Enter"])
        opened = None
        while time.time() - t_open < wait:
            pane = subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout
            if re.search(r"> *\s+\d+/\d+", pane):
                opened = time.time() - t_open
                break
            time.sleep(0.02)
        subprocess.run(t + ["-l", "--", q])
        t0 = time.time()
        while time.time() - t0 < wait:
            pane = subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout
            m = re.search(r"%s\s+(\d+)/(\d+)" % re.escape(q[-12:]), pane)
            if m and int(m.group(1)) > 0:
                return opened, time.time() - t0
            time.sleep(0.02)
        return opened, None

    def test_scoped_grep_150ms(self):
        self._first_row("DocsGrep qemu", "realize")
        _o, dt = self._first_row("DocsGrep qemu", "sysbus_create_simple")
        self.assertTrue(dt is not None and dt <= 0.150, dt)

    def test_all_grep_500ms(self):
        self._first_row("DocsGrep!", "realize")
        _o, dt = self._first_row("DocsGrep!", "MachineState")
        self.assertTrue(dt is not None and dt <= 0.500, dt)

    def test_symbol_and_file_open_200ms(self):
        self._first_row("DocsSymbol qemu", "qdev_new")
        o1, _ = self._first_row("DocsSymbol qemu", "qdev_new")
        o2, _ = self._first_row("DocsFile qemu", "tracing")
        self.assertTrue(o1 is not None and o1 <= 0.200, o1)
        self.assertTrue(o2 is not None and o2 <= 0.200, o2)


if __name__ == "__main__":
    unittest.main()
