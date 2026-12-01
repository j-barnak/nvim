"""Emulators, hypervisors and snapshot fuzzers in :Docs (task simulation, round 2).

A systems developer builds a project per entry using only :Docs:

  Bochs    a bochsrc (cpu, memory, disks, boot, display, gdbstub/magic_break),
           an internal-debugger session, instrumentation callbacks
  Styx     an emulator script/plugin (ProcessorBuilder, hooks, plugins,
           styx-uconf, styx-trace, GDB, fuzzing)
  gem5     SE and FS configs in Python, a custom SimObject with params, CPU
           models, the memory system, stats, m5ops
  Xen      a domU config (xl.cfg(5)), xl commands, a hypercall caller from
           the public headers (Source API: xen/include/public), event
           channels, grant tables, the hypervisor guides
  Nyx      snapshot fuzzing setup, the paper, KVM-Nyx / QEMU-Nyx, the libnyx
           API, packer (the "AFL++ / Nyx companion repos" group)
  Unicorn  hooks, memory mapping, emulating a code snippet
  LKL      building, the LKL API, fuzzers

Each lookup is the text the developer types. Three layers:

  Lookups      (headless, always run) the SAME code paths the pickers use:
               :DocsGrep  -> M._grep_pipeline (rg | docs_grep_fmt.py, ranked)
               :DocsFile  -> M._file_entries + fzf --filter (the picker's opts)
               :DocsSymbol-> M.symbols rows (captured) + fzf --filter
               presence and rank <= N; expectedFailure (with the reason) only
               for genuine gaps / defects, which turn into "unexpected
               success" when the owner's fix lands.
  Gaps         names a developer needs whose documentation is NOT in the
               library today (asserted absent so the report stays true; each
               says where it really lives).
  LiveEmulators (DOCS_TMUX_TESTS=1) the REAL pickers in tmux, ONE nvim: every
               menu level of each entry (version pickers, Browse documentation,
               API index, Source API, Search this version, Explore source with
               gd), :DocsGrep <set> / :DocsGrep!, :DocsFile <set>,
               :DocsSymbol <set>; for each lookup the fzf count, rank of the
               right row, the preview, Enter's page and line, D back (query
               kept). Latencies are RECORDED (TSE_LIVE_REPORT json), never
               asserted: the machine these ran on had load ~200.

  cd ~/.config/nvim
  python3 -m unittest Resources/tools/tests/test_tasks_emulators.py -v
  DOCS_TMUX_TESTS=1 TSE_LIVE_REPORT=/tmp/live.json \
      python3 -m unittest Resources/tools/tests/test_tasks_emulators.LiveEmulators -v

Report: scratchpad/reports/tasksim_emulators.md (per-lookup table, defects by
owner with repro). Ground truth was checked against the real sources at the
version :Docs shows (Xen RELEASE-4.22.1, Unicorn 2.1.4, gem5 v26.0.0.0, Bochs
master, Styx main, LKL master, libnyx/packer/Nyx main); TSE_SRC=<dir> holding
those checkouts (bochs, xen, gem5, lkl, libnyx, nyx-packer, styx) enables the
SourceTruth class.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources", "docs")
SRC = os.path.expanduser("~/.local/share/nvim/src")
TSE_SRC = os.environ.get("TSE_SRC", "")
xfail = (lambda f: f) if os.environ.get("TASKS_SHOW_XFAIL") else unittest.expectedFailure


# ── the lookups ─────────────────────────────────────────────────────────────
# (project, kind, set, query, wants, N, land, status)
#   kind    grep | file | sym  (":DocsGrep <set>" / ":DocsFile <set>" /
#           ":DocsSymbol <set>"; set "" = :DocsGrep! the whole library)
#   wants   substrings of the right row (title, path or display text)
#   N       the right row must be within the first N rows
#   land    regex the landing line (or the 3 lines below it) must match
#           after Enter (live test); None = the page is enough
#   status  None = must pass today; "xfail:<reason>" = known defect/gap
L = [
    # ── Bochs: bochsrc ──────────────────────────────────────────────────────
    ("bochs", "file", "bochs", "bochsrc", ["The configuration file bochsrc"], 1, None, None),
    ("bochs", "grep", "bochs", "cpu: count", ["The configuration file bochsrc"], 1, r"cpu: count=", None),
    ("bochs", "grep", "bochs", "memory: guest", ["The configuration file bochsrc"], 1, r"memory: guest=", None),
    ("bochs", "grep", "bochs", "megs", ["The configuration file bochsrc"], 1, r"megs", None),
    ("bochs", "grep", "bochs", "romimage", ["The configuration file bochsrc"], 1, r"romimage", None),
    ("bochs", "grep", "bochs", "ata0-master", ["The configuration file bochsrc"], 1, r"ata0-master", None),
    ("bochs", "grep", "bochs", "display_library", ["The configuration file bochsrc"], 1, r"display_library", None),
    ("bochs", "grep", "bochs", "magic_break", ["The configuration file bochsrc"], 1, r"magic_break", None),
    ("bochs", "grep", "bochs", "gdbstub", ["The configuration file bochsrc"], 1, r"gdbstub", None),
    ("bochs", "file", "bochs", "cpu models", ["Pre-defined CPU models"], 1, None, None),
    # the boot section is "## 4.3.22. boot"; "boot:" first matches the intro
    # sample at line 7 of the same page (the row's "+6 more" covers 626)
    ("bochs", "grep", "bochs", "boot:", ["The configuration file bochsrc"], 1, r"boot:", None),
    # ── Bochs: internal debugger ────────────────────────────────────────────
    ("bochs", "file", "bochs", "internal debugger", ["[User] The Bochs internal debugger"], 1, None,
     "xfail:search: :DocsFile ranks '[Dev] Bochs debugger internals' above the page whose title "
     "contains the typed phrase '[User] The Bochs internal debugger' (word-AND match, shortest first)"),
    ("bochs", "grep", "bochs", "lbreak", ["The Bochs internal debugger"], 1, r"lbreak", None),
    ("bochs", "grep", "bochs", "info cpu", ["The Bochs internal debugger"], 1, r"info cpu", None),
    ("bochs", "grep", "bochs", "xp /", ["The Bochs internal debugger"], 1, r"xp /", None),
    ("bochs", "grep", "bochs", "writemem", ["The Bochs internal debugger"], 1, r"writemem", None),
    ("bochs", "grep", "", "ata0-master", ["[bochs-docs] [User] The configuration file bochsrc"], 1, r"ata0-master", None),
    # ── Bochs: instrumentation ──────────────────────────────────────────────
    ("bochs", "file", "bochs", "instrumentation", ["[Dev] The instrumentation feature"], 1, None, None),
    ("bochs", "grep", "bochs", "BX_INSTR_", ["The Bochs internal debugger"], 1, r"BX_INSTR_DEBUG_CMD", None),

    # ── Styx ────────────────────────────────────────────────────────────────
    ("styx", "grep", "styx", "ProcessorBuilder", ["About / Quickstart", "User Documentation / Bindings"], 2, r"ProcessorBuilder", None),
    ("styx", "grep", "styx", "add_hook", ["Styx as a Replacement for Unicorn", "About / Quickstart"], 3, r"add_hook", None),
    ("styx", "grep", "styx", "StyxHook", ["Adding New Hook Types"], 1, r"enum StyxHook", None),
    ("styx", "grep", "styx", "styx-uconf", ["Unified Configuration (styx-uconf)"], 1, r"styx-uconf", None),
    ("styx", "grep", "styx", "styx-trace", ["Target Instrumentation (styx-trace)"], 1, r"styx-trace", None),
    ("styx", "grep", "styx", "pip install", ["About / Installing"], 1, r"pip install", None),
    ("styx", "grep", "styx", "Fuzzer Plugin", ["About / Examples"], 1, r"Fuzzer Plugin", None),
    # the trait method (fn add_plugin) is 4th: three usage lines rank first
    ("styx", "grep", "styx", "add_plugin", ["Processor Implementation Details"], 5, r"add_plugin", None),
    ("styx", "grep", "styx", "gdb", ["Debuggable Emulation"], 1, r"(?i)gdb", None),
    ("styx", "grep", "styx", "CodeHook", ["About / Quickstart", "User Documentation / Bindings"], 2, r"CodeHook", None),
    ("styx", "file", "styx", "unicorn", ["Styx as a Replacement for Unicorn"], 1, None, None),
    ("styx", "file", "styx", "hook", ["Adding New Hook Types"], 1, None, None),
    ("styx", "file", "styx", "quickstart", ["About / Quickstart"], 1, None, None),

    # ── gem5: SE / FS configs ───────────────────────────────────────────────
    ("gem5", "file", "gem5", "simple config", ["Learning gem5 / Part 1 / Simple Config"], 1, None, None),
    ("gem5", "grep", "gem5", "SEWorkload.init_compatible", ["Part 1 / Simple Config", "Part 1 / Cache Config"], 2, r"SEWorkload\.init_compatible", None),
    ("gem5", "grep", "gem5", "m5.instantiate", ["Part 1 / Simple Config", "Part 2 / Parameters", "Part 2 / Hello Object"], 3, r"m5\.instantiate", None),
    ("gem5", "grep", "gem5", "system.membus", ["Part 1 / Simple Config"], 1, r"system\.membus", None),
    ("gem5", "grep", "gem5", "DDR3_1600_8x8", ["Part 1 / Simple Config"], 1, r"DDR3_1600_8x8", None),
    ("gem5", "grep", "gem5", "createInterruptController", ["Part 1 / Extending Configs", "Part 1 / Simple Config"], 2, r"createInterruptController", None),
    ("gem5", "grep", "gem5", "fs.py", ["Part 1 / Example Configs"], 1, r"fs\.py", None),
    ("gem5", "grep", "gem5", "X86TimingSimpleCPU", ["Part 1 / Simple Config"], 1, r"X86TimingSimpleCPU", None),
    # ── gem5: SimObject + params ────────────────────────────────────────────
    ("gem5", "grep", "gem5", "Param.Latency", ["Part 2 / Parameters"], 1, r"Param\.Latency", None),
    ("gem5", "grep", "gem5", "SimObject('", ["Part 2 / Hello Object"], 1, r"SimObject\('", None),
    ("gem5", "grep", "gem5", "HelloObjectParams", ["Part 2 / Hello Object"], 3, r"HelloObjectParams", None),
    ("gem5", "file", "gem5", "parameters", ["Learning gem5 / Part 2 / Parameters"], 1, None, None),
    # ── gem5: CPU models, memory, stats, m5ops ──────────────────────────────
    ("gem5", "grep", "gem5", "O3CPU", ["Documentation / Cpu Models / O3Cpu"], 1, r"O3CPU", None),
    ("gem5", "file", "gem5", "memory system", ["Documentation / Memory System"], 2, None, None),
    ("gem5", "grep", "gem5", "stats.txt", ["Part 1 / gem5 Stats"], 1, r"stats\.txt", None),
    ("gem5", "file", "gem5", "m5ops", ["Documentation / M5Ops"], 1, None, None),
    ("gem5", "grep", "gem5", "dumpresetstats", ["Documentation / M5Ops"], 1, r"dumpresetstats", None),
    # the C API (include/gem5/m5ops.h) is only shown by example: gem5 101 HW2/3
    ("gem5", "grep", "gem5", "m5_dump_reset_stats(", ["gem5 101 / Homework"], 2, None, None),
    ("gem5", "grep", "gem5", "m5_work_begin", ["Documentation / M5Ops"], 1, r"m5_work_begin", None),

    # ── Xen: domU config / xl ───────────────────────────────────────────────
    ("xen", "file", "xen", "xl.cfg", ["docs/man/xl.cfg.5.pod.in"], 1, None, None),
    ("xen", "grep", "xen", 'type="pvh"', ["docs/man/xl.cfg.5.pod.in"], 1, r'type="pvh"', None),
    ("xen", "grep", "xen", "vcpus=", ["docs/man/xl.cfg.5.pod.in"], 1, r"vcpus=N", None),
    ("xen", "grep", "xen", "maxmem", ["docs/man/xl.cfg.5.pod.in"], 1, r"maxmem=MBYTES", None),
    ("xen", "grep", "xen", "disk=", ["docs/man/xl.cfg.5.pod.in"], 1, r"disk=", None),
    ("xen", "grep", "xen", "vif=", ["docs/man/xl.cfg.5.pod.in"], 1, r"vif=", None),
    ("xen", "grep", "xen", "on_crash", ["docs/man/xl.cfg.5.pod.in"], 1, r"on_crash", None),
    ("xen", "grep", "xen", "xl create", ["docs/man/xl.1.pod.in"], 3, r"xl create", None),
    # xl(1) documents each command as "=item B<list> ...": the literal
    # "xl list" only hits a prose line
    ("xen", "grep", "xen", "xl list", ["docs/man/xl.1.pod.in"], 1, r"=item B<list>",
     "xfail:search: 'xl list' lands on a prose mention (xl.1.pod.in:307), not on the command's "
     "own entry '=item B<list> [OPTIONS] [domain-id ...]'; xl(1) commands are not indexed as names"),
    ("xen", "grep", "xen", "xl console", ["docs/man/xl.1.pod.in"], 3, r"=item B<console>",
     "xfail:search: 'xl console' never reaches xl.1.pod.in's '=item B<console>' entry; only "
     "dom0less.pandoc / overlay.txt / console.txt mention the phrase"),
    # ── Xen: hypercalls, event channels, grant tables (Source API) ──────────
    ("xen", "grep", "xen", "HYPERVISOR_event_channel_op", ["api/event_channel.h"], 1, r"HYPERVISOR_event_channel_op", None),
    # (the generated api/ row of a bare #define - "#define EVTCHNOP_alloc_unbound 6",
    # no doc comment - follows the hand-written sentence that names it, by design)
    ("xen", "grep", "xen", "EVTCHNOP_alloc_unbound", ["api/event_channel.h"], 2, r"EVTCHNOP_alloc_unbound", None),
    ("xen", "grep", "xen", "evtchn_alloc_unbound", ["api/event_channel.h"], 1, r"evtchn_alloc_unbound", None),
    ("xen", "grep", "xen", "GNTTABOP_setup_table", ["api/grant_table.h"], 1, r"GNTTABOP_setup_table", None),
    ("xen", "grep", "xen", "__HYPERVISOR_xen_version", ["api/xen.h"], 2, r"__HYPERVISOR_xen_version", None),
    ("xen", "grep", "xen", "XENVER_version", ["api/version.h"], 1, r"XENVER_version", None),
    ("xen", "grep", "xen", "hypercall_page", ["hypercall-abi.rst"], 2, r"hypercall_page", None),
    ("xen", "sym", "xen", "evtchn_send", ["evtchn_send"], 1, r"evtchn_send", None),
    ("xen", "sym", "xen", "gnttab_setup_table", ["gnttab_setup_table"], 1, r"gnttab_setup_table", None),
    ("xen", "sym", "xen", "xen_feature_info", ["xen_feature_info"], 1, r"xen_feature_info", None),
    ("xen", "file", "xen", "event_channel", ["api/event_channel.h.md"], 1, None, None),
    ("xen", "file", "xen", "hypercall-abi", ["hypercall-abi.rst"], 1, None, None),

    # ── Nyx family ──────────────────────────────────────────────────────────
    ("nyx", "grep", "nyx", "Pre-Snapshot", ["docs/01-Nyx-VMs.md"], 1, r"Pre-Snapshot", None),
    ("nyx", "grep", "nyx", "packer", ["README.md", "docs/01-Nyx-VMs.md"], 2, r"packer", None),
    ("nyx", "grep", "nyx", "KVM-Nyx", ["README.md"], 2, r"KVM-Nyx", None),
    ("nyx", "file", "nyx", "nyx-vms", ["docs/01-Nyx-VMs.md"], 1, None, None),
    # the paper is a row of the Nyx menu but not part of :DocsGrep nyx
    ("nyx", "grep", "nyx", "affine types", ["(USENIX Security 2021)"], 3, r"(?i)affine types",
     "xfail:search/build: :DocsGrep nyx does not search the Nyx paper (USENIX Sec 2021) that the Nyx "
     "menu opens; only kafl-docs carries it (add the paper set to nyx's scope companions)"),
    ("nyx", "grep", "", "Greybox Hypervisor Fuzzing", ["Nyx: Greybox Hypervisor Fuzzing"], 1, r"Greybox Hypervisor Fuzzing", None),
    ("nyx", "grep", "kvm-nyx", "insmod ./kvm-intel.ko", ["README.md"], 1, r"insmod", None),
    ("nyx", "grep", "kvm-nyx", "Intel-PT", ["README.md"], 1, r"Intel-PT", None),
    ("nyx", "grep", "libnyx", "C interface", ["README.md"], 1, None, None),
    ("nyx", "grep", "nyx-packer", "packer", ["README.md"], 1, r"(?i)packer", None),
    ("nyx", "grep", "aflpp", "NYX_MODE", ["nyx_mode"], 3, r"(?i)nyx_mode", None),
    ("nyx", "grep", "aflpp", "-X", ["nyx_mode/README.md"], 5, r"-X", None),

    # ── Unicorn ─────────────────────────────────────────────────────────────
    ("unicorn", "grep", "unicorn", "uc_open", ["api/unicorn/unicorn.h"], 1, r"uc_open", None),
    ("unicorn", "grep", "unicorn", "uc_mem_map", ["api/unicorn/unicorn.h"], 1, r"uc_mem_map", None),
    ("unicorn", "grep", "unicorn", "uc_mem_write", ["api/unicorn/unicorn.h"], 1, r"uc_mem_write", None),
    ("unicorn", "grep", "unicorn", "uc_hook_add", ["api/unicorn/unicorn.h"], 1, r"uc_hook_add", None),
    ("unicorn", "grep", "unicorn", "UC_HOOK_CODE", ["api/unicorn/unicorn.h", "docs/Hooks.md"], 2, r"UC_HOOK_CODE", None),
    ("unicorn", "grep", "unicorn", "uc_emu_start", ["api/unicorn/unicorn.h"], 1, r"uc_emu_start", None),
    ("unicorn", "grep", "unicorn", "UC_MODE_32", ["api/unicorn/unicorn.h"], 1, r"UC_MODE_32", None),
    ("unicorn", "grep", "unicorn", "uc_reg_read", ["api/unicorn/unicorn.h"], 1, r"uc_reg_read", None),
    ("unicorn", "grep", "unicorn", "UC_ERR_READ_UNMAPPED", ["api/unicorn/unicorn.h"], 1, r"UC_ERR_READ_UNMAPPED", None),
    ("unicorn", "grep", "unicorn", "UC_X86_REG_ECX", ["api/unicorn/x86.h"], 1, r"UC_X86_REG_ECX", None),
    ("unicorn", "sym", "unicorn", "uc_mem_map", ["uc_mem_map"], 1, r"uc_mem_map", None),
    ("unicorn", "sym", "unicorn", "uc_hook_add", ["uc_hook_add"], 1, r"uc_hook_add", None),
    ("unicorn", "sym", "unicorn", "UC_HOOK_MEM_INVALID", ["UC_HOOK_MEM_INVALID"], 1, r"UC_HOOK_MEM_INVALID", None),
    ("unicorn", "file", "unicorn", "hooks", ["docs/Hooks.md"], 1, None, None),
    ("unicorn", "file", "unicorn", "x86.h", ["api/unicorn/x86.h.md"], 1, None, None),
    ("unicorn", "grep", "unicorn-articles", "Uc(UC_ARCH_X86", ["Tutorial: Programming with C & Python"], 3, r"Uc\(UC_ARCH_X86", None),
    ("unicorn", "grep", "unicorn-articles", "mu.mem_map", ["Tutorial: Programming with C & Python"], 3, r"mem_map", None),

    # ── LKL ─────────────────────────────────────────────────────────────────
    ("lkl", "file", "lkl", "fuzz", ["Kernel Fuzzing in Userspace with LKL"], 1, None, None),
    ("lkl", "grep", "lkl", "lkl_host_ops", ["Kernel Fuzzing in Userspace with LKL", "LSSNA 2025"], 2, r"lkl_host_ops", None),
    ("lkl", "grep", "lkl", "make -C tools/lkl", ["eBPF-fuzzer"], 1, r"make -C tools/lkl", None),
    # only the Janus paper's listing shows it (the declaration is tools/lkl/include/lkl.h)
    ("lkl", "grep", "lkl", "lkl_disk_add", ["Janus: Fuzzing File Systems"], 1, r"lkl_disk_add", None),
    ("lkl", "grep", "lkl", "libFuzzer", ["Kernel Fuzzing in Userspace with LKL", "LSSNA 2025"], 2, r"libFuzzer", None),
    # the API is tools/lkl/include/lkl.h (+ lkl_host.h), the manual
    # Documentation/lkl/: both are LKL menu rows but outside :DocsGrep lkl
    ("lkl", "grep", "lkl", "lkl_start_kernel", ["lkl.h", "Documentation/lkl"], 1, r"lkl_start_kernel",
     "xfail:search/content: :DocsGrep lkl searches only the 10 articles; lkl_start_kernel's "
     "declaration (tools/lkl/include/lkl.h) and the manual (Documentation/lkl) are menu rows but "
     "never searched; the top hit is a prose line of a blog post"),
]

# Content gaps: (project, set, query, where it really lives at the version shown)
GAPS = [
    # the callback API is bochs/instrument/instrumentation.txt (+ instrument/stubs/
    # instrument.h) in the source; the manual's '[Dev] The instrumentation
    # feature' page reads 'Not written yet' upstream. Reachable: Bochs >
    # Explore source > instrument/instrumentation.txt
    ("bochs", "bochs", "bx_instr_initialize", "bochs/instrument/instrumentation.txt:36"),
    ("bochs", "bochs", "bx_instr_before_execution", "bochs/instrument/instrumentation.txt:205"),
    ("bochs", "bochs", "bx_instr_lin_access", "bochs/instrument/instrumentation.txt:219"),
    ("gem5", "gem5", "PYBIND11_EMBEDDED_MODULE", "src/python/pybind11 (source only)"),
    ("nyx", "libnyx", "nyx_new", "libnyx/src/ffi.rs + libnyx/test.c (README only in :Docs)"),
    ("nyx", "libnyx", "nyx_exec", "libnyx/src/ffi.rs"),
    ("nyx", "libnyx", "nyx_config_load", "libnyx/src/ffi.rs"),
    ("nyx", "nyx-packer", "nyx_packer.py", "packer/packer/nyx_packer.py (README does not name it)"),
    ("nyx", "kvm-nyx", "KVM_CAP_NYX_PT", "KVM-Nyx tree: include/uapi/linux/kvm.h (source only)"),
    ("lkl", "lkl", "lkl_sys_mount", "tools/lkl/include/lkl.h (generated lkl_sys_* wrappers)"),
    ("lkl", "lkl", "LKL_HIJACK_NET_IFTYPE", "Documentation/lkl/lkl.txt (LKL manual; menu row, not searched)"),
]


# ── headless runner: the pickers' own code paths ───────────────────────────
LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
vim.notify = function() end
local fz = require("fzf-lua")
local captured, copts
fz.fzf_exec = function(entries, o) captured = entries; copts = o end
fz.fzf_live = function() end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local function fzf_filter(lines, q, o)
  -- (symbol / file rows: the list pickers' own ranking, docs_grep_fmt.rank_list)
  local ranked = d._rank_rows and d._rank_rows(lines, q)
  if ranked then return ranked end
  local args = { "fzf", "--filter", q }
  local fo = (o and o.fzf_opts) or {}
  for _, k in ipairs({ "--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme" }) do
    if fo[k] then args[#args + 1] = k .. "=" .. tostring(fo[k]):gsub("^'(.*)'$", "%1") end
  end
  if fo["--exact"] then args[#args + 1] = "--exact" end
  local r = vim.system(args, { stdin = table.concat(lines, "\n") .. "\n" }):wait()
  return vim.split(r.stdout or "", "\n", { trimempty = true })
end
local function strip(s) return (s:gsub("\27%[[%d;]*m", "")) end
local res, fcache, scache = {}, {}, {}
for _, q in ipairs(req) do
  local scope = (q.set ~= "") and d._set_scope(q.set) or nil
  local list = {}
  if q.set ~= "" and not scope then
    list = { "NOSCOPE" }
  elseif q.kind == "grep" then
    local cmd = d._grep_pipeline(q.query, scope, { regex = false, source = false })
    local t0 = vim.uv.hrtime()
    for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. cmd .. " | head -n 20000" })) do
      local f = vim.split(r, "\t", { plain = true })
      list[#list + 1] = strip(f[1] or "") .. "\t" .. (f[2] or "") .. "\t" .. (f[3] or "") .. "\t" .. (f[4] or "")
    end
    list[#list + 1] = "MS:" .. math.floor((vim.uv.hrtime() - t0) / 1e6)
  elseif q.kind == "file" then
    local key = vim.inspect(scope or "*")
    if not fcache[key] then
      fcache[key] = d._file_entries(scope)
    end
    list = fzf_filter(fcache[key], q.query, { fzf_opts = { ["--exact"] = true, ["--tiebreak"] = "begin,length,index" } })
  elseif q.kind == "sym" then
    if not scache[q.set] then
      captured, copts = nil, nil
      fz.fzf_exec = function(entries, o) captured = entries; copts = o end
      pcall(d.symbols, q.set)
      -- the picker gets a table of rows, or (since 2026-11-30) a shell command
      -- that prints them (cat of the cached symbol list)
      if type(captured) == "string" then
        captured = vim.fn.systemlist({ "sh", "-c", captured })
      end
      scache[q.set] = { type(captured) == "table" and captured or {}, copts }
    end
    list = #scache[q.set][1] > 0 and fzf_filter(scache[q.set][1], q.query, scache[q.set][2]) or { "NOSYMBOLS" }
  elseif q.kind == "scopes" then
    list = { vim.json.encode(d._set_scopes(q.query) or vim.NIL) }
  end
  res[q.id] = list
end
vim.fn.writefile({ vim.json.encode(res) }, arg[2])
''')


def run_headless(queries):
    tmp = tempfile.mkdtemp(prefix="tasks-emu-")
    try:
        lua, inp, out = (os.path.join(tmp, n) for n in ("q.lua", "in.json", "out.json"))
        with open(lua, "w") as fh:
            fh.write(LUA)
        with open(inp, "w") as fh:
            json.dump(queries, fh)
        subprocess.run(["nvim", "--headless", "-l", lua, inp, out], cwd=CONFIG,
                       capture_output=True, timeout=3000)
        with open(out) as fh:
            return json.load(fh)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rows(lines):
    out = []
    for l in lines:
        if l.startswith("MS:") or l in ("NOSCOPE", "NOSYMBOLS"):
            continue
        f = l.split("\t")
        if len(f) >= 2 and f[1] in ("x", "n"):  # the picker's message rows
            continue
        out.append(l)
    return out


def position(lines, wants, kind="grep"):
    for i, l in enumerate(rows(lines), 1):
        if kind == "sym":
            name = re.split(r"\t|  ", l, maxsplit=1)[0].strip()
            if name in wants:
                return i
            continue
        low = l.lower()
        if any(w.lower() in low for w in wants):
            return i
    return None


def _need_tools():
    for tool in ("nvim", "rg", "fzf"):
        if not shutil.which(tool):
            raise unittest.SkipTest(tool + " missing")


def _queries():
    q = [{"id": "l%d" % i, "kind": k, "set": s, "query": qq} for i, (_p, k, s, qq, *_r) in enumerate(L)]
    q += [{"id": "g%d" % i, "kind": "grep", "set": s, "query": qq} for i, (_p, s, qq, _w) in enumerate(GAPS)]
    for name in ("bochs", "styx", "gem5", "xen", "nyx", "kvm-nyx", "libnyx", "nyx-packer", "packer",
                 "qemu-nyx", "unicorn", "unicorn-articles", "lkl"):
        q.append({"id": "scope:" + name, "kind": "scopes", "set": "", "query": name})
    for s in ("bochs", "styx", "gem5", "nyx", "lkl"):
        q.append({"id": "sym:" + s, "kind": "sym", "set": s, "query": "a"})
    return q


_R = None


def results():
    global _R
    if _R is None:
        _need_tools()
        _R = run_headless(_queries())
    return _R


def _make_lookup_test(i, row):
    proj, kind, set_, query, wants, n, _land, status = row

    def t(self):
        r = results().get("l%d" % i, [])
        if r[:1] == ["NOSCOPE"]:
            self.skipTest("set not downloaded: " + set_)
        if r[:1] == ["NOSYMBOLS"]:
            self.fail(":DocsSymbol %s has no symbol index" % set_)
        p = position(r, wants, kind)
        self.assertIsNotNone(p, "%s %s %r: %r not in the rows (top: %s)" % (
            kind, set_ or "!", query, wants, [x.split("\t")[0][:120] for x in rows(r)[:3]]))
        self.assertLessEqual(p, n, "%s %s %r: right row at %d, want <= %d (top: %s)" % (
            kind, set_ or "!", query, p, n, [x.split("\t")[0][:120] for x in rows(r)[:3]]))
        if kind == "grep" and _land:
            # a grep row shows the line Enter lands on ("Title:lnum  text")
            shown = rows(r)[p - 1].split("\t")[0]
            self.assertRegex(re.sub(r"^.*?:\d+  ", "", shown, count=1), _land,
                             "%s %r: the right page's row lands on %r" % (set_, query, shown[:160]))
    slug = re.sub(r"\W+", "_", "%s_%s_%s_%s" % (proj, kind, set_ or "all", query)).strip("_").lower()
    t.__name__ = "test_%03d_%s" % (i, slug[:70])
    if status and status.startswith("xfail:"):
        t.__doc__ = status[6:]
        t = xfail(t)
    return t


class Lookups(unittest.TestCase):
    """Every lookup of the seven projects through the pickers' code paths."""


for _i, _row in enumerate(L):
    _t = _make_lookup_test(_i, _row)
    setattr(Lookups, _t.__name__, _t)


class Gaps(unittest.TestCase):
    """Names the projects need that :Docs cannot answer today (stated, not hidden)."""

    def test_gaps_still_absent(self):
        R = results()
        for i, (proj, set_, query, where) in enumerate(GAPS):
            with self.subTest(project=proj, set=set_, query=query):
                r = R.get("g%d" % i, [])
                if r[:1] == ["NOSCOPE"]:
                    continue
                self.assertEqual(rows(r), [], "%r is findable now in :DocsGrep %s: move it to L "
                                 "(it lives in %s)" % (query, set_, where))


class Scopes(unittest.TestCase):
    """What :DocsGrep <name> searches for the names this developer types."""

    def scope(self, name):
        v = results().get("scope:" + name, ["null"])[0]
        return json.loads(v) or []

    def test_bochs_scope_is_the_manuals(self):
        self.assertTrue(any(d.endswith("/bochs-docs") for d in self.scope("bochs")))

    def test_xen_scope_holds_docs_and_source_api(self):
        s = self.scope("xen")
        self.assertTrue(s and os.path.isdir(os.path.join(s[0], "api")), s)

    def test_unicorn_scope_holds_docs_and_headers(self):
        s = self.scope("unicorn")
        self.assertTrue(s and os.path.isdir(os.path.join(s[0], "api")), s)

    @xfail
    def test_packer_names_the_nyx_packer(self):
        """viewer/search: the AFL++ companion row is labelled 'packer', but
        :DocsGrep packer resolves to the unrelated book 'Making Our Own
        Executable Packer' (Resources/docs/packer); only 'nyx-packer' reaches it."""
        s = self.scope("packer")
        self.assertTrue(any("nyx-packer" in d for d in s), s)

    @xfail
    def test_qemu_nyx_has_a_scope(self):
        """search: :DocsGrep qemu-nyx says 'no doc set called qemu-nyx' although
        QEMU-Nyx is a root row (source-only: docs_mode none); the message should
        say it is source-only and point at Explore source."""
        self.assertTrue(self.scope("qemu-nyx"))

    @xfail
    def test_lkl_scope_includes_api_and_manual(self):
        """search: :DocsGrep lkl = the article set only; the LKL menu's manual
        (Documentation/lkl) and API headers (tools/lkl/include) are not searched."""
        s = self.scope("lkl")
        self.assertTrue(any("lkl/master" in d for d in s), s)

    def test_symbol_index_presence(self):
        """:DocsSymbol <set>: Xen and Unicorn have one (their Source API sets);
        the frozen web sets (Bochs, Styx, gem5, LKL articles) and Nyx do not."""
        R = results()
        have = {s: R.get("sym:" + s, ["NOSYMBOLS"])[:1] != ["NOSYMBOLS"] for s in ("bochs", "styx", "gem5", "nyx", "lkl")}
        self.assertEqual(have, {"bochs": False, "styx": False, "gem5": False, "nyx": False, "lkl": False})


XEN_API = os.path.join(DATA, "xen", "RELEASE-4.22.1", "api")
STYX_WEB = os.path.join(FROZEN, "styx-docs")


def _web_page(set_, title):
    import hashlib
    with open(os.path.join(FROZEN, set_, "index.tsv"), encoding="utf-8") as fh:
        for line in fh:
            t, _, url = line.rstrip("\n").partition("\t")
            if t == title:
                h = hashlib.sha256(url.split("\t")[0].encode()).hexdigest()
                with open(os.path.join(FROZEN, ".webcache", h + ".txt"), encoding="utf-8") as f2:
                    return f2.read()
    raise unittest.SkipTest("%s: %s not in the set" % (set_, title))


class PageContent(unittest.TestCase):
    """What the pages these lookups land on actually say (converter/build defects)."""

    def setUp(self):
        if not os.path.isdir(XEN_API):
            self.skipTest("xen RELEASE-4.22.1 api not built")

    def read(self, name):
        with open(os.path.join(XEN_API, name), encoding="utf-8") as fh:
            return fh.read()

    def test_xen_event_channel_structs_rendered(self):
        md = self.read("event_channel.h.md")
        self.assertIn("struct evtchn_alloc_unbound {", md)
        self.assertIn("#define EVTCHNOP_alloc_unbound", md)

    @xfail
    def test_xen_grant_entry_v1_struct_rendered(self):
        """build (source_api_build.py): grant_table.h:111-115 '#define
        grant_entry_v1 grant_entry' (compat, interface < 0x0003020a) shadows
        'struct grant_entry_v1 {' (:115): the struct and its fields (flags, domid,
        frame) are missing from grant_table.h.md and :DocsSymbol lists
        grant_entry_v1 only as c:macro."""
        self.assertIn("struct grant_entry_v1 {", self.read("grant_table.h.md"))

    @xfail
    def test_xen_bitfield_ranges_not_split(self):
        """build (source_api_build.py): mmuext_op's 'foreigndom[15:0]' doc
        comment is cut at the colon into a bold field name: xen.h.md:59
        '- **`foreigndom[15`**: 0]: FD, ...' (also [31:16] on :60)."""
        self.assertNotIn("**`foreigndom[15`**", self.read("xen.h.md"))

    @xfail
    def test_styx_code_line_numbers_not_in_code(self):
        """converter (webextract, Sphinx 'linenos' tables): styx-docs Quickstart's
        code blocks start with a block of bare line numbers ' 1', ' 2', ... ' 23'
        (the highlighttable's number column) before the code."""
        page = _web_page("styx-docs", "About / Quickstart")
        self.assertNotRegex(page, r"```\n 1\n 2\n 3\n")

    @xfail
    def test_styx_inline_code_with_space_kept(self):
        """converter: ``(start, end]`` in user/bindings.rst renders as
        '`(start,`` ``end]`' (one code span split at its space) on
        'User Documentation / Bindings' (two places)."""
        page = _web_page("styx-docs", "User Documentation / Bindings")
        self.assertNotIn("`` ``", page)

    @xfail
    def test_bochs_note_boxes_keep_their_text(self):
        """converter (bochs-docs DocBook <note>): note bodies are lost. On
        '[User] The configuration file bochsrc' 12 notes render as a bare
        '> **Note**'; user.dbk:3631 'Bochs fails to allocate more than 1024MB
        on most 32-bit systems ... --enable-large-ramfile' (memory option) and
        user.dbk:4309 'Make sure the proper ata option is enabled' are missing."""
        page = _web_page("bochs-docs", "[User] The configuration file bochsrc")
        self.assertIn("1024MB on most 32-bit", page)
        self.assertIn("Make sure the proper", page)


class Negative(unittest.TestCase):
    """Made-up names, scope leaks and odd input in these sets."""

    @classmethod
    def setUpClass(cls):
        _need_tools()
        qs = [
            ("neg_made_up", "xen", "xl_frobnicate_domain_zz"),
            ("neg_made_up_u", "unicorn", "uc_frobnicate_zz"),
            ("neg_leak_xen", "xen", "uc_mem_map"),
            ("neg_leak_unicorn", "unicorn", "EVTCHNOP_send"),
            ("neg_meta", "bochs", "cpu: count=2, ips=(10000000"),
            ("neg_dash", "gem5", "--cpu-type"),
            ("neg_quote", "xen", '"vcpus'),
            ("neg_backslash", "styx", "\\x00"),
            ("neg_unicode", "gem5", "γ-ray ✓"),
            ("neg_long", "xen", "x" * 300),
            ("neg_blank", "xen", "   "),
            ("case_lower_heading", "bochs", "the configuration file"),
            ("case_caps", "unicorn", "UC_HOOK_CODE"),
            ("case_lower_ident", "unicorn", "uc_hook_code"),
        ]
        cls.R = run_headless([{"id": i, "kind": "grep", "set": s, "query": q} for i, s, q in qs])

    def r(self, k):
        return rows(self.R.get(k, []))

    def test_made_up_identifiers_have_no_rows(self):
        self.assertEqual(self.r("neg_made_up"), [])
        self.assertEqual(self.r("neg_made_up_u"), [])

    def test_scoped_search_does_not_leak(self):
        for k, scope_frag in (("neg_leak_xen", "/xen/"), ("neg_leak_unicorn", "/unicorn/")):
            for row in self.r(k):
                self.assertIn(scope_frag, row.split("\t")[2], row)

    def test_metacharacters_are_literal(self):
        for k in ("neg_meta", "neg_dash", "neg_quote", "neg_backslash", "neg_unicode", "neg_long", "neg_blank"):
            self.assertNotIn("NOSCOPE", self.R.get(k, []), k)
        self.assertTrue(any("--cpu-type" in r for r in self.r("neg_dash")))
        self.assertTrue(any("vcpus" in r for r in self.r("neg_quote")))

    def test_lowercase_phrase_finds_capitalised_heading(self):
        self.assertTrue(any("The configuration file" in r for r in self.r("case_lower_heading")))

    def test_identifier_caps_are_case_sensitive(self):
        # all-caps is exact: every row shows the capitalised constant
        self.assertTrue(self.r("case_caps"))
        self.assertFalse([r for r in self.r("case_caps") if "UC_HOOK_CODE" not in r.split("\t")[0]])
        # lowercase is smart-case: it finds the capitalised constant
        self.assertTrue(any("UC_HOOK_CODE" in r for r in self.r("case_lower_ident")))


# ── ground truth in the real sources (TSE_SRC=<dir of checkouts>) ──────────
def _src(*p):
    return os.path.join(TSE_SRC, *p)


@unittest.skipUnless(TSE_SRC and os.path.isdir(TSE_SRC), "TSE_SRC (verification checkouts) not set")
class SourceTruth(unittest.TestCase):
    """The answers :Docs gives match the sources at the version it shows."""

    def read(self, *p):
        with open(_src(*p), encoding="utf-8", errors="replace") as fh:
            return fh.read()

    def test_xen_public_headers_match_source_api(self):
        api = os.path.join(DATA, "xen", "RELEASE-4.22.1", "api")
        ev = self.read("xen", "xen", "include", "public", "event_channel.h")
        self.assertRegex(ev, r"#define EVTCHNOP_alloc_unbound\s+6")
        self.assertRegex(ev, r"struct evtchn_alloc_unbound \{")
        with open(os.path.join(api, "event_channel.h.md")) as fh:
            md = fh.read()
        self.assertIn("EVTCHNOP_alloc_unbound", md)
        self.assertIn("struct evtchn_alloc_unbound", md)

    def test_xl_cfg_options_exist_in_the_parser(self):
        parse = self.read("xen", "tools", "xl", "xl_parse.c")
        for opt in ("vcpus", "maxmem", "memory", "disk", "vif", "on_crash", "kernel", "type"):
            self.assertIn('"%s"' % opt, parse, opt)

    def test_bochsrc_options_exist_in_the_sample(self):
        rc = self.read("bochs", "bochs", ".bochsrc")
        for opt in ("cpu:", "memory:", "romimage:", "vgaromimage:", "ata0-master:", "boot:",
                    "display_library:", "magic_break:", "gdbstub:", "log:"):
            self.assertIn(opt, rc, opt)

    def test_bochs_debugger_commands_exist(self):
        dbg = self.read("bochs", "bochs", "bx_debug", "bx_lexer.l")
        for c in ("lbreak", "vbreak", "xp", "writemem", "info"):
            self.assertRegex(dbg, r'(?m)^(?:\w+\|)?%s\b' % re.escape(c), c)  # "lb|lbreak  { ..."

    def test_libnyx_c_api(self):
        ffi = self.read("libnyx", "libnyx", "src", "ffi.rs")
        for fn in ("nyx_config_load", "nyx_new", "nyx_exec", "nyx_set_afl_input", "nyx_shutdown"):
            self.assertIn("pub extern \"C\" fn %s(" % fn, ffi)

    def test_lkl_api(self):
        h = self.read("lkl", "tools", "lkl", "include", "lkl.h")
        self.assertIn("lkl_disk_add", h)
        hh = self.read("lkl", "tools", "lkl", "include", "lkl_host.h")
        self.assertIn("lkl_host_ops", hh)


# ── the live pickers (tmux) ─────────────────────────────────────────────────
# Menu walks: (project, label, steps). A step is ("cmd", ":text") or
# ("pick", query, wants) = type query in the current picker, the row holding
# one of `wants` is Enter'ed; ("page", regex) = a docs page is open and its
# text matches; ("src", query, wants) = in the source picker open a file;
# ("gd", word, path_regex) = put the cursor on `word` and press gd;
# ("D",) = press ctrl-g (back) and expect a picker back.
MENUS = [
    ("bochs", "Bochs > Documentation > bochsrc", [
        ("cmd", "Docs"), ("pick", "bochs", ["Bochs (x86/x64 emulator)"]),
        ("pick", "documentation", ["Documentation (User + Developer manuals)"]),
        ("pick", "configuration file bochsrc", ["The configuration file bochsrc"]),
        ("page", r"configuration file `?bochsrc"), ("D",)]),
    ("bochs", "Bochs > Documentation > internal debugger", [
        ("cmd", "Docs bochs"), ("pick", "documentation", ["Documentation"]),
        ("pick", "the bochs internal debugger", ["[User] The Bochs internal debugger"]),
        ("page", r"internal debugger"), ("D",)]),
    ("bochs", "Bochs > Explore source > instrument/instrumentation.txt", [
        ("cmd", "Docs bochs"), ("pick", "explore", ["Explore source"]),
        ("src", "instrumentation.txt", ["instrumentation.txt"]),
        ("text", r"bx_instr_initialize|bx_instr_init_env"), ("D",)]),
    ("styx", "Styx > newest > Browse Documentation > Quickstart", [
        ("cmd", "Docs styx"), ("pick", "", None),
        ("pick", "browse", ["Browse Documentation"]),
        ("pick", "quickstart", ["About / Quickstart"]), ("page", r"Quickstart"), ("D",)]),
    ("styx", "Styx > main > Explore source > examples", [
        ("cmd", "Docs styx"), ("pick", "main", ["main"]),
        ("pick", "explore", ["Explore source"]),
        ("src", "examples/ .rs", ["examples/"]), ("text", r"\w"), ("D",)]),
    ("gem5", "gem5 > Simple Config", [
        ("cmd", "Docs"), ("pick", "gem5", ["gem5 (simulator docs)"]),
        ("pick", "simple config", ["Learning gem5 / Part 1 / Simple Config"]),
        ("page", r"simple configuration|Simple Config"), ("D",)]),
    ("gem5", "gem5 > Hello Object", [
        ("cmd", "Docs gem5"), ("pick", "hello object", ["Part 2 / Hello Object"]),
        ("page", r"SimObject"), ("D",)]),
    ("xen", "Xen > version > Browse documentation > xl.cfg", [
        ("cmd", "Docs"), ("pick", "xen", ["Xen"]), ("pick", "RELEASE-4.22.1", ["RELEASE-4.22.1"]),
        ("pick", "browse", ["Browse"]), ("pick", "xl.cfg", ["xl.cfg"]), ("page", r"xl\.cfg|XL\.CFG"), ("D",)]),
    # (the Xen version menu is Browse Documentation / Source API (headers) /
    # Explore source: no "API index" or "Search this version" row; the API
    # index is :DocsSymbol xen)
    ("xen", "Xen > version > Source API (headers) > include > event_channel.h", [
        ("cmd", "Docs xen"), ("pick", "RELEASE-4.22.1", ["RELEASE-4.22.1"]),
        ("pick", "source api", ["Source API"]), ("pick", "include", ["include"]),
        ("pick", "event_channel", ["event_channel.h"]),
        ("page", r"evtchn_alloc_unbound"), ("D",)]),
    ("xen", "Xen > version > Source API (headers) > include > grant_table.h", [
        ("cmd", "Docs xen"), ("pick", "RELEASE-4.22.1", ["RELEASE-4.22.1"]),
        ("pick", "source api", ["Source API"]), ("pick", "include", ["include"]),
        ("pick", "grant_table", ["grant_table.h"]),
        ("page", r"GNTTABOP_setup_table"), ("D",)]),
    ("xen", "Xen > an older version (RELEASE-4.20.0, fetched on first use) > Browse Documentation", [
        ("cmd", "Docs xen"), ("pick", "RELEASE-4.20.0", ["RELEASE-4.20.0"]),
        ("pick", "browse", ["Browse"]), ("pick", "", None), ("text", r"\w"), ("D",)]),
    ("xen", "Xen > version > Explore source > public/event_channel.h + gd", [
        ("cmd", "Docs xen"), ("pick", "RELEASE-4.22.1", ["RELEASE-4.22.1"]),
        ("pick", "explore source", ["Explore source"]),
        ("src", "include/public/event_channel.h", ["xen/include/public/event_channel.h"]),
        ("gd", "evtchn_port_t", r"xen\.h|event_channel\.h"), ("D",)]),
    ("nyx", "Nyx > Documentation > 01-Nyx-VMs", [
        ("cmd", "Docs"), ("pick", "nyx snapshot", ["Nyx (snapshot fuzzer)"]),
        ("pick", "documentation", ["Documentation (nyx-fuzz/Nyx)"]),
        ("pick", "nyx-vms", ["01-Nyx-VMs"]), ("page", r"Nyx"), ("D",)]),
    ("nyx", "Nyx > Paper", [
        ("cmd", "Docs nyx"), ("pick", "paper", ["Paper: Nyx"]), ("page", r"Greybox Hypervisor Fuzzing"), ("D",)]),
    ("nyx", "AFL++ / Nyx companion repos > libnyx", [
        ("cmd", "Docs"), ("pick", "companion", ["AFL++ / Nyx companion repos"]),
        ("pick", "libnyx", ["libnyx"]), ("pick", "", None), ("page", r"libnyx"), ("D",)]),
    ("nyx", "AFL++ / Nyx companion repos > packer", [
        ("cmd", "Docs aflpp-repos"), ("pick", "packer", ["packer"]), ("pick", "", None),
        ("page", r"packer|Packer"), ("D",)]),
    ("nyx", "AFL++ / Nyx companion repos > KVM-Nyx", [
        ("cmd", "Docs aflpp-repos"), ("pick", "kvm-nyx", ["KVM-Nyx", "kvm-nyx"]), ("pick", "", None),
        ("page", r"KVM-Nyx|KVM-PT"), ("D",)]),
    # the fork's code is on the qemu-nyx-4.2.0 branch; its v* tags are upstream QEMU's
    ("nyx", "AFL++ / Nyx companion repos > QEMU-Nyx > qemu-nyx-4.2.0 > Explore source + gd", [
        ("cmd", "Docs aflpp-repos"), ("pick", "qemu-nyx", ["QEMU-Nyx"]), ("pick", "qemu-nyx-4.2.0", ["qemu-nyx-4.2.0"]),
        ("pick", "explore", ["Explore source"]),
        ("src", "nyx/hypercall/hypercall.c", ["nyx/hypercall/hypercall.c"]),
        ("gd", "handle_hypercall_kafl_acquire", r"hypercall\.c"), ("D",)]),
    ("unicorn", "Unicorn > 2.1.4 > Browse documentation > Hooks.md", [
        ("cmd", "Docs"), ("pick", "unicorn", ["Unicorn"]), ("pick", "2.1.4", ["2.1.4"]),
        ("pick", "browse", ["Browse"]), ("pick", "hooks", ["Hooks.md"]), ("page", r"UC_HOOK"), ("D",)]),
    ("unicorn", "Unicorn > 2.1.4 > API index > uc_mem_map", [
        ("cmd", "Docs unicorn"), ("pick", "2.1.4", ["2.1.4"]), ("pick", "api index", ["API index"]),
        ("pick", "uc_mem_map", ["uc_mem_map"]), ("page", r"uc_mem_map"), ("D",)]),
    ("unicorn", "Unicorn > 2.1.4 > Source API > x86.h", [
        ("cmd", "Docs unicorn"), ("pick", "2.1.4", ["2.1.4"]), ("pick", "source api", ["Source API"]),
        ("pick", "x86.h", ["x86.h"]), ("page", r"UC_X86_REG"), ("D",)]),
    ("unicorn", "Unicorn > 2.1.4 > Search this version > uc_emu_start", [
        ("cmd", "Docs unicorn"), ("pick", "2.1.4", ["2.1.4"]), ("pick", "search this version", ["Search this version"]),
        ("type", "uc_emu_start", ["unicorn.h"]), ("page", r"uc_emu_start"), ("D",)]),
    ("unicorn", "Unicorn > 2.1.4 > Explore source > samples/sample_x86.c + gd", [
        ("cmd", "Docs unicorn"), ("pick", "2.1.4", ["2.1.4"]), ("pick", "explore source", ["Explore source"]),
        ("src", "samples/sample_x86.c", ["samples/sample_x86.c"]),
        ("gd", "uc_mem_map", r"unicorn\.h|uc\.c"), ("D",)]),
    ("lkl", "LKL > API headers > lkl.h", [
        ("cmd", "Docs"), ("pick", "lkl", ["LKL (Linux Kernel Library"]),
        ("pick", "api headers", ["API headers"]), ("pick", "lkl.h", ["lkl.h"]),
        ("text", r"lkl_start_kernel|lkl_sys_"), ("D",)]),
    ("lkl", "LKL > Manual & Docs", [
        ("cmd", "Docs lkl"), ("pick", "manual", ["Manual & Docs"]), ("pick", "", None),
        ("text", r"\w"), ("D",)]),
    ("lkl", "LKL > Examples & tests > boot.c", [
        ("cmd", "Docs lkl"), ("pick", "examples", ["Examples & tests"]), ("pick", "boot.c", ["boot.c"]),
        ("text", r"lkl_"), ("D",)]),
    ("lkl", "LKL > Fuzzers > hid-fuzzer.c", [
        ("cmd", "Docs lkl"), ("pick", "fuzzers", ["Fuzzers"]), ("pick", "hid-fuzzer.c", ["hid-fuzzer.c"]),
        ("text", r"LLVMFuzzerTestOneInput|lkl_"), ("D",)]),
    ("lkl", "LKL > Articles > MobileHackingLab", [
        ("cmd", "Docs lkl"), ("pick", "articles", ["Articles & talks"]),
        ("pick", "mobilehackinglab", ["Kernel Fuzzing in Userspace with LKL"]), ("page", r"LKL"), ("D",)]),
]


def live_lookups():
    """The search lookups the live test types: every row of L (grep / file / sym)."""
    return [{"id": "l%d" % i, "project": r[0], "kind": r[1], "set": r[2], "query": r[3],
             "wants": r[4], "n": r[5], "land": r[6], "status": r[7]} for i, r in enumerate(L)]


class Live:
    """One nvim in tmux driving the real pickers (test_navigation.Pane)."""

    def __init__(self, tmp):
        sys.path.insert(0, HERE)
        import test_navigation as nav  # the shared tmux pane (state helper, picker reader)
        self.nav = nav
        self.p = nav.Pane("tse%d" % os.getpid(), tmp)
        # fzf-lua's file picker shows "1/3338.." while fd still streams: read
        # the count without the dots (the shared reader expects digits at the end)
        orig = self.p.screen
        self.p.screen = lambda esc=False: re.sub(r"(\d+/\d+)\.\.+", r"\1  ", orig(esc))

    def close(self):
        self.p.close()

    def reset(self):
        p = self.p
        for _ in range(3):
            p.keys("Escape")
            time.sleep(0.15)
        st = p.state()
        if st.get("ft") == "fzf":
            p.keys("C-c")
            time.sleep(0.3)

    def open_cmd(self, cmd, timeout=90):
        self.reset()
        t0 = time.monotonic()
        self.p.cmd(cmd)
        pk = self.p.wait_picker(timeout=timeout, settle=0)
        return pk, (time.monotonic() - t0) * 1000

    def type_query(self, q, timeout=60):
        """Type q; ms from the last keystroke to the first frame that shows the
        query with rows (or a settled 0/N), then the settled picker."""
        p = self.p
        p.keys("C-u")
        time.sleep(0.2)
        if q:
            p.type(q)
        t0 = time.monotonic()
        first = None
        while time.monotonic() - t0 < timeout:
            pk = p.picker()
            if pk and pk["query"] is None and q and q in (pk["prompt"] or "") + self.prompt_line():
                pk["query"] = q  # (a cwd prompt: prompt and query read as one)
            if pk and (pk["query"] or "") == q and pk["rows"]:
                first = (time.monotonic() - t0) * 1000
                break
            if pk and (pk["query"] or "") == q and pk["count"] == 0 and time.monotonic() - t0 > 3:
                first = (time.monotonic() - t0) * 1000
                break
            time.sleep(0.05)
        settled = p.wait_rows(q, timeout=timeout, need_rows=False) if q else p.picker()
        if q and not settled:
            # a cwd prompt (fzf-lua files) never reads back as the query: settle on rows
            prev, t1 = None, time.monotonic()
            while time.monotonic() - t1 < 20:
                pk = p.picker()
                key = pk and (pk["count"], tuple(pk["rows"][:5]))
                if pk and q in self.prompt_line() and key == prev:
                    settled = pk
                    break
                prev = key
                time.sleep(0.4)
        return settled, first

    def prompt_line(self):
        for ln in self.p.screen().splitlines():
            if re.search(r"\d+/\d+", ln) and "│" in ln:
                return ln
        return ""

    def rank(self, pk, wants, exact_name=False):
        if not pk or not wants:
            return None
        for i, r in enumerate(pk["rows"], 1):
            t = r.split("  ")[0].strip() if exact_name else r
            if exact_name and t in wants:
                return i
            if not exact_name and any(w.lower() in r.lower() for w in wants):
                return i
        return None

    def enter_row(self, i, timeout=90):
        p = self.p
        st0 = p.state()
        pk0 = p.picker()
        p.select_index(i - 1)
        cur = (p.picker() or {}).get("cursor_text")
        p.keys("Enter")
        t0 = time.monotonic()
        before = getattr(self, "_before", {}) or {}
        r = p.wait_settle(timeout, old_picker_buf=st0.get("buf"), old_page_buf=before.get("buf"),
                          old_prompt=pk0 and pk0["prompt"])
        return r, (time.monotonic() - t0) * 1000, cur

    def nearby(self, st, n=4):
        lines = []
        for k in range(n):
            lines.append(self.p.lua("_NAV.getline(%d)" % (st.get("line", 1) + k)) or "")
        return lines

    # ── one search lookup ──
    def search(self, lk):
        rec = dict(lk)
        cmd = {"grep": "DocsGrep", "file": "DocsFile", "sym": "DocsSymbol"}[lk["kind"]]
        cmd = (cmd + "! " if lk["kind"] == "grep" and not lk["set"] else cmd + " " + lk["set"]).strip()
        rec["typed"] = ":%s  then  %s" % (cmd, lk["query"])
        self.reset()
        self._before = self.p.state()
        pk, open_ms = self.open_cmd(cmd)
        rec["open_ms"] = round(open_ms)
        if not pk:
            rec.update(result="PICKER PROBLEM", why="no picker after :%s" % cmd, screen=self.p.evidence(8),
                       notes=self.p.notes(3))
            return rec
        pk, first_ms = self.type_query(lk["query"])
        rec["first_row_ms"] = first_ms and round(first_ms)
        if not pk:
            rec.update(result="PICKER PROBLEM", why="rows never settled", screen=self.p.evidence(8))
            return rec
        rec["count"], rec["total"] = pk["count"], pk["total"]
        rec["top"] = [r[:150] for r in pk["rows"][:5]]
        rk = self.rank(pk, lk["wants"], exact_name=(lk["kind"] == "sym"))
        rec["rank"] = rk
        if rk is None:
            rec["result"] = "NOT FOUND" if pk["count"] == 0 else "NOT FOUND (not on screen)"
            return rec
        rec["result"] = "FOUND at %d" % rk if rk <= max(5, lk.get("n", 5)) else "BURIED (%d)" % rk
        self.p.select_index(rk - 1)
        t0 = time.monotonic()
        self.p.keys("Enter")
        before = self._before

        def landed():
            s = self.p.state()
            if s.get("ft") == "fzf" or not s.get("name"):
                return None
            if (s.get("buf"), s.get("src"), s.get("line")) != (before.get("buf"), before.get("src"), before.get("line")):
                return s
            return None
        st = self.p.wait(landed, 90, step=0.05)
        rec["enter_ms"] = round((time.monotonic() - t0) * 1000)
        if not st:
            rec["landing"] = "no new page/line after Enter"
            rec["result"] += "; Enter: NO PAGE"
            rec["screen"] = self.p.evidence(6)
            return rec
        time.sleep(0.6)
        st = self.p.state()
        rec["page"] = st.get("src") or st.get("name")
        rec["line"] = st.get("line")
        near = self.nearby(st)
        rec["landing_text"] = [x[:160] for x in near]
        if lk.get("land"):
            rec["land_ok"] = any(re.search(lk["land"], x) for x in near)
            if not rec["land_ok"]:
                # where the hit really is on the rendered page (diagnosis)
                for off in range(-40, 41):
                    t = self.p.lua("_NAV.getline(%d)" % (st.get("line", 1) + off)) or ""
                    if re.search(lk["land"], t):
                        rec["land_offset"] = off
                        rec["land_found"] = t[:160]
                        break
        # ctrl-g back to the picker with the query intact
        self.p.keys("C-g")
        back = self.p.wait_picker(timeout=30, settle=0.5)
        rec["D_back"] = bool(back)
        rec["D_query_kept"] = bool(back and (back["query"] or "") == lk["query"])
        return rec

    # ── one menu walk ──
    def menu(self, proj, label, steps):
        rec = {"project": proj, "label": label, "levels": [], "kind": "menu"}
        page = None
        for st in steps:
            op = st[0]
            if op == "cmd":
                self.reset()
                self._before = self.p.state()
                pk, ms = self.open_cmd(st[1])
                rec["levels"].append({"cmd": ":" + st[1], "open_ms": round(ms), "count": pk and pk["count"],
                                      "prompt": pk and pk["prompt"]})
                if not pk:
                    rec["result"] = "PICKER PROBLEM: no picker after :" + st[1]
                    rec["screen"] = self.p.evidence(8)
                    rec["notes"] = self.p.notes(3)
                    return rec
            elif op in ("pick", "type", "src"):
                q, wants = st[1], st[2]
                pk = self.p.picker()
                if not pk:
                    pk = self.p.wait_picker(timeout=120, settle=0.3)
                if not pk:
                    rec["result"] = "PICKER PROBLEM: no picker for %r" % q
                    rec["screen"] = self.p.evidence(10)
                    rec["notes"] = self.p.notes(4)
                    return rec
                lvl = {"prompt": pk["prompt"], "total": pk["total"], "rows_before": [r[:90] for r in pk["rows"][:12]]}
                pk2, first = self.type_query(q, timeout=90)
                lvl.update(query=q, first_row_ms=first and round(first), count=pk2 and pk2["count"],
                           top=[r[:120] for r in (pk2 or {}).get("rows", [])[:5]])
                rk = 1 if wants is None else self.rank(pk2, wants)
                lvl["rank"] = rk
                rec["levels"].append(lvl)
                if not rk:
                    rec["result"] = "NOT FOUND at level %r (%r)" % (pk["prompt"], q)
                    return rec
                if op == "src":
                    self.p.select_index(rk - 1)
                    lvl["chosen"] = (self.p.picker() or {}).get("cursor_text")
                    t0 = time.monotonic()
                    self.p.keys("Enter")
                    page = self.p.wait(lambda: (lambda s: s if s.get("ft") != "fzf" and s.get("name") else None)(self.p.state()), 120)
                    lvl["enter_ms"] = round((time.monotonic() - t0) * 1000)
                    if not page:
                        rec["result"] = "PICKER PROBLEM: no source buffer after Enter"
                        rec["screen"] = self.p.evidence(10)
                        return rec
                    time.sleep(0.8)
                    page = self.p.state()
                    rec["src_file"] = page.get("name")
                    continue
                res, ms, cur = self.enter_row(rk, timeout=300)
                lvl["enter_ms"] = round(ms)
                lvl["chosen"] = cur
                if res and res[0] == "page":
                    page = res[1]
                elif not res:
                    st2 = self.p.state()
                    if st2.get("ft") != "fzf" and st2.get("name"):
                        page = st2
                    else:
                        rec["result"] = "PICKER PROBLEM: nothing after Enter on %r" % cur
                        rec["screen"] = self.p.evidence(10)
                        rec["notes"] = self.p.notes(4)
                        return rec
            elif op in ("page", "text"):
                st2 = self.p.wait(lambda: (lambda s: s if s.get("ft") != "fzf" and s.get("name") else None)(self.p.state()), 60)
                if not st2:
                    rec["result"] = "NO PAGE"
                    rec["screen"] = self.p.evidence(10)
                    return rec
                page = st2
                body = self.p.lua("vim.json.encode(table.concat(vim.api.nvim_buf_get_lines(0, 0, 400, false), '\\n'))")
                if body is None:
                    body = self.p.expr("join(getline(1, 400), \"\\n\")")
                rec["page"] = st2.get("src") or st2.get("name")
                rec["line"] = st2.get("line")
                rec["first_line"] = (st2.get("first") or "")[:120]
                rec["text_ok"] = bool(re.search(st[1], body or ""))
            elif op == "gd":
                word, want = st[1], st[2]
                ok = self.p.expr("search('\\<%s\\>', 'w')" % word)
                rec["gd_word_line"] = ok
                st0 = self.p.state()
                t0 = time.monotonic()
                self.p.keys("g", "d")
                moved = self.p.wait(lambda: (lambda s: s if (s.get("name") != st0.get("name") or s.get("line") != st0.get("line") or s.get("ft") == "fzf") else None)(self.p.state()), 30)
                rec["gd_ms"] = round((time.monotonic() - t0) * 1000)
                if moved and moved.get("ft") == "fzf":
                    pk = self.p.wait_picker(timeout=30)
                    rec["gd"] = "picker: %s (%s rows)" % (pk and pk["prompt"], pk and pk["count"])
                    rec["gd_top"] = pk and [r[:120] for r in pk["rows"][:3]]
                    rec["gd_ok"] = bool(pk and any(re.search(want, r) for r in pk["rows"][:5]))
                    self.p.keys("Escape")
                    time.sleep(0.3)
                elif moved:
                    rec["gd"] = "%s:%s" % (moved.get("name"), moved.get("line"))
                    rec["gd_ok"] = bool(re.search(want, moved.get("name", "")))
                    rec["gd_line"] = (moved.get("cur") or "")[:150]
                else:
                    rec["gd"] = "did not move"
                    rec["gd_ok"] = False
                rec["clients"] = self.p.lua("_NAV.clients()")
            elif op == "D":
                self.p.keys("Escape")
                time.sleep(0.2)
                src_before = rec.get("src_file")
                self.p.keys("C-g")
                if src_before:
                    # from a source buffer <C-g> restores the doc / picker it came from
                    back = self.p.wait(lambda: (lambda s: s if s.get("ft") == "fzf" or (
                        s.get("name") and s.get("name") != src_before) else None)(self.p.state()), 30)
                    rec["D_back"] = bool(back)
                    rec["D_prompt"] = back and (back.get("name") or back.get("ft"))
                else:
                    back = self.p.wait_picker(timeout=30, settle=0.4)
                    rec["D_back"] = bool(back)
                    rec["D_prompt"] = back and back["prompt"]
        rec.setdefault("result", "OK")
        return rec


def run_live(only=None, report=None):
    tmp = tempfile.mkdtemp(prefix="tse-", dir="/tmp/claude-1000" if os.path.isdir("/tmp/claude-1000") else None)
    live = Live(tmp)
    out = {"menus": [], "lookups": [], "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if report and os.environ.get("TSE_RESUME") and os.path.exists(report):
        with open(report) as fh:
            out = json.load(fh)  # (resume after an interrupted run: keep what is done)
        out.pop("finished", None)
    done_m = {m["label"] for m in out["menus"]}
    done_l = {l["id"] for l in out["lookups"]}
    try:
        for proj, label, steps in MENUS:
            if (only and proj not in only) or label in done_m:
                continue
            for attempt in range(2):
                r = live.menu(proj, label, steps)
                r["attempt"] = attempt + 1
                if not str(r.get("result", "")).startswith("PICKER PROBLEM"):
                    break
            out["menus"].append(r)
            _flush(out, report)
        for lk in live_lookups():
            if (only and lk["project"] not in only) or lk["id"] in done_l:
                continue
            for attempt in range(2):
                r = live.search(lk)
                r["attempt"] = attempt + 1
                if not str(r.get("result", "")).startswith("PICKER PROBLEM"):
                    break
            out["lookups"].append(r)
            _flush(out, report)
    finally:
        live.close()
        shutil.rmtree(tmp, ignore_errors=True)
    out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _flush(out, report)
    return out


def _flush(out, report):
    if report:
        with open(report, "w") as fh:
            json.dump(out, fh, indent=1)


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS"), "set DOCS_TMUX_TESTS=1 (real pickers in tmux)")
class LiveEmulators(unittest.TestCase):
    """The real pickers, one nvim; latencies recorded, not asserted."""
    OUT = None

    @classmethod
    def setUpClass(cls):
        if not shutil.which("tmux"):
            raise unittest.SkipTest("tmux missing")
        only = set(filter(None, os.environ.get("TSE_ONLY", "").split(",")))
        cls.OUT = run_live(only or None, os.environ.get("TSE_LIVE_REPORT")
                           or os.path.join(tempfile.gettempdir(), "tasksim_emulators_live.json"))

    def test_menus_reach_their_page(self):
        for r in self.OUT["menus"]:
            with self.subTest(menu=r["label"]):
                self.assertEqual(r.get("result"), "OK", json.dumps(r)[:600])
                if "text_ok" in r:
                    self.assertTrue(r["text_ok"], r.get("page"))
                if "gd_ok" in r:
                    self.assertTrue(r["gd_ok"], r.get("gd"))
                self.assertTrue(r.get("D_back"), "D did not reopen a picker")

    def test_lookups_find_and_land(self):
        status = {("l%d" % i): row[7] for i, row in enumerate(L)}
        for r in self.OUT["lookups"]:
            if status.get(r["id"]):
                continue  # known defects: their headless twins are expectedFailure
            with self.subTest(lookup=r["typed"]):
                self.assertNotIn("PICKER PROBLEM", r.get("result", ""), json.dumps(r)[:500])
                self.assertIsNotNone(r.get("rank"), json.dumps(r)[:500])
                self.assertTrue(r.get("page"), json.dumps(r)[:500])
                if "land_ok" in r:
                    self.assertTrue(r["land_ok"], json.dumps(r)[:500])
                self.assertTrue(r.get("D_back"), "D did not reopen the search picker")
                self.assertTrue(r.get("D_query_kept"), "D lost the query")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--live":
        o = run_live(set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None, sys.argv[2])
        print(json.dumps({"menus": len(o["menus"]), "lookups": len(o["lookups"])}))
    else:
        unittest.main()
