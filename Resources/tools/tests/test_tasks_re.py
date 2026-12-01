"""Reverse engineering / binary analysis, as lookups in :Docs (task simulation).

The API/reference questions a developer asks while using angr, BAP, QBDI,
Capstone, Rizin, Binary Ninja, LIEF, pyelftools, QBinDiff, Qiling, PANDA,
Volatility 3, Unicorn, Keystone, pwntools, Triton, Miasm, Frida, DynamoRIO,
TinyInst, drgn/libdrgn, Ghidra, CodeQL, the x86 instruction reference, RBIL,
Mach-O and PE, checked through the SAME code paths the pickers use:

  grep  :DocsGrep <set> <query>   docs._grep_pipeline(q, _set_scope(set)): the
                                  ranked rows the live picker shows (set "" =
                                  :DocsGrep!); presence is also checked in the
                                  raw ripgrep output (docs._grep_cmd)
  sym   :DocsSymbol <set>         rows of docs.symbols(set) through fzf --filter
  file  :DocsFile in a doc of the set
                                  docs._file_entries(scope) through fzf --filter
  menu  :Docs <key>               the rows the provider's picker shows

Assertions:
  * presence (must pass): the expected page is in the result at all;
  * rank: the expected page is within the first N rows. Lookups that meet it
    today are plain regression tests; the others are expectedFailure with the
    reason and turn into "unexpected success" when ranking/content lands;
  * gaps: documentation the library lacks today (asserted absent so the report
    stays true; move a row to the presence table when the content is added);
  * negative cases and speed (owner, later): absent names, scope leaks,
    metacharacters, regex errors, case rules, open line, command latency.

Uses the real library; a row is skipped when its set is not downloaded.
Report: scratchpad/reports/tasksim_re.md.
Run:   python3 -m unittest Resources/tools/tests/test_tasks_re.py -v
"""
import json
import os
import shutil
import subprocess
import tempfile
import re
import textwrap
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
DATA = os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources", "docs")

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
-- the picker's own matching options (--exact, --delimiter, --with-nth ...)
local function fzf_filter(lines, q, o)
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local args = { "fzf", "--filter", q }
  local fo = (o and o.fzf_opts) or {}
  for _, k in ipairs({ "--delimiter", "--with-nth", "--nth", "--tiebreak" }) do
    if fo[k] then args[#args + 1] = k .. "=" .. tostring(fo[k]):gsub("^'(.*)'$", "%1") end
  end
  if fo["--exact"] then args[#args + 1] = "--exact" end
  local r = vim.system(args, { stdin = table.concat(lines, "\n") .. "\n" }):wait()
  os.remove(tmp)
  return vim.split(r.stdout or "", "\n", { trimempty = true })
end
local function strip(s) return (s:gsub("\27%[[%d;]*m", "")) end
local res, fcache, scache = {}, {}, {}
for _, q in ipairs(req) do
  local scope = (q.set ~= "") and d._set_scope(q.set) or nil
  local list = {}
  local state = { regex = q.regex or false, source = q.source or false }
  if q.set ~= "" and not scope then
    list = { "NOSCOPE" }
  elseif q.kind == "grep" then
    -- the live picker's pipeline: display<TAB>kind<TAB>path<TAB>lnum ...
    local cmd = d._grep_pipeline(q.query, scope, state)
    local t0 = vim.uv.hrtime()
    for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 60 " .. cmd .. " | head -n 20000" })) do
      local f = vim.split(r, "\t", { plain = true })
      list[#list + 1] = strip(f[1] or "") .. "\t" .. (f[2] or "") .. "\t" .. (f[3] or "") .. "\t" .. (f[4] or "")
    end
    list[#list + 1] = "MS:" .. math.floor((vim.uv.hrtime() - t0) / 1e6)
  elseif q.kind == "raw" then
    -- ripgrep alone (stderr merged), path:lnum:col:text, plus the wall time
    local cmd = d._grep_cmd(q.query, scope, state)
    local t0 = vim.uv.hrtime()
    list = vim.fn.systemlist({ "sh", "-c", "timeout 60 " .. cmd .. " | head -n 20000" })
    list[#list + 1] = "MS:" .. math.floor((vim.uv.hrtime() - t0) / 1e6)
  elseif q.kind == "file" then
    local key = scope or "*"
    if not fcache[key] then
      captured, copts = nil, nil
      local e = d._file_entries(scope)
      -- _file_entries stubs the picker itself; reuse :DocsFile's matching rules
      fcache[key] = { e, { fzf_opts = { ["--exact"] = true, ["--tiebreak"] = "begin,length,index" } } }
    end
    list = fzf_filter(fcache[key][1], q.query, fcache[key][2])
  elseif q.kind == "sym" then
    if not scache[q.set] then
      captured, copts = nil, nil
      pcall(d.symbols, q.set)
      scache[q.set] = { type(captured) == "table" and captured or {}, copts }
    end
    list = #scache[q.set][1] > 0 and fzf_filter(scache[q.set][1], q.query, scache[q.set][2]) or { "NOSYMBOLS" }
  elseif q.kind == "menu" then
    captured, copts = nil, nil
    pcall(vim.cmd, "Docs " .. q.set)
    vim.wait(8000, function() return captured ~= nil end, 50)
    list = type(captured) == "table" and fzf_filter(captured, q.query, copts) or { "NOMENU" }
  end
  res[q.id] = list
end
vim.fn.writefile({ vim.json.encode(res) }, arg[2])
''')


def _run(queries):
    tmp = tempfile.mkdtemp(prefix="tasks-re-")
    try:
        lua = os.path.join(tmp, "q.lua")
        inp = os.path.join(tmp, "in.json")
        out = os.path.join(tmp, "out.json")
        with open(lua, "w") as fh:
            fh.write(LUA)
        with open(inp, "w") as fh:
            json.dump(queries, fh)
        subprocess.run(["nvim", "--headless", "-l", lua, inp, out],
                       cwd=CONFIG, capture_output=True, timeout=1500)
        with open(out) as fh:
            return json.load(fh)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _need_tools():
    for tool in ("nvim", "rg", "fzf"):
        if not shutil.which(tool):
            raise unittest.SkipTest(tool + " missing")


def rows(lines):
    """Result rows without the timing row and the picker's message rows."""
    out = []
    for l in lines:
        if l.startswith("MS:") or l in ("NOSCOPE", "NOSYMBOLS", "NOMENU"):
            continue
        f = l.split("\t")
        if len(f) >= 2 and f[1] in ("x", "n"):  # message / "nothing found" row
            continue
        out.append(l)
    return out


def ms(lines):
    for l in lines:
        if l.startswith("MS:"):
            return int(l[3:])
    return None


def name_position(lines, names):
    """Symbol picker: the row whose NAME (first field, up to two spaces or a
    tab) is exactly one of `names`."""
    want = {n.strip() for n in names}
    for i, l in enumerate(rows(lines), 1):
        name = re.split(r"\t|  ", l, maxsplit=1)[0].strip()
        if name in want:
            return i
    return None


def title_of(row):
    """Grep row -> its '[set] Title' part (before ':<lnum>  ')."""
    return re.sub(r":\d+  .*$", "", row.split("\t")[0])


def position(lines, wants):
    for i, l in enumerate(rows(lines), 1):
        low = l.lower()
        if any(w.lower() in low for w in wants):
            return i
    return None


# ── the lookups ─────────────────────────────────────────────────────────────
# (task, set, query, wants (substring of row text or path), N, ranked_now)
#   ranked_now: True  = within N today (regression test)
#               False = not within N today (expectedFailure until ranking)
#               None  = order unstable today (presence only)
GREP = [
    ("angr", "angr-docs", "explore(", ["Simulation Managers", "angr.sim_manager:"], 3, None),
    ("angr", "angr-docs", "find=", ["Simulation Managers", "angr.exploration_techniques"], 3, None),
    ("angr", "angr-docs", "hook_symbol", ["Project.hook_symbol", "Hooks and SimProcedures"], 3, True),
    ("angr", "angr-docs", "SimProcedure", ["Hooks and SimProcedures", "angr.sim_procedure.SimProcedure"], 3, True),
    ("angr", "", "hook_symbol", ["[angr-docs]"], 5, True),
    ("bap", "bap", "Primus", ["Primus-Lisp"], 1, True),
    ("bap", "bap", "taint", ["Using-BAP-for-Taint-Analysis.md"], 1, True),
    ("bap", "bap", "BIL", ["Primus-Lisp", "Bil-accuracy", "Public-API"], 3, True),
    ("qbdi", "qbdi-docs", "addCodeCB", ["C++ API", "PyQBDI API", "Frida/QBDI API"], 3, True),
    ("qbdi", "qbdi-docs", "qbdi_addMemAccessCB", ["C API"], 1, True),
    ("qbdi", "qbdi-docs", "recordMemoryAccess", ["API"], 3, True),
    ("capstone", "capstone-docs", "CS_OPT_DETAIL", ["01. lang c", "04. op access"], 2, True),
    ("capstone", "capstone-docs", "cs_disasm_iter", ["11. iteration"], 1, True),
    ("capstone", "capstone-docs", "regs_access", ["04. op access"], 1, True),
    # the defining tutorial ("cs_insn *insn;") ranks below cs_insn_name() lines
    ("capstone", "capstone-docs", "cs_insn", ["01. lang c"], 2, False),
    ("capstone", "capstone-docs", "skipdata", ["10. skipdata"], 1, True),
    ("rizin", "rizin-book", "aaa", ["48 Code Analysis"], 3, False),
    ("rizin", "rizin-book", "rzpipe", ["62 Rz-pipe"], 1, True),
    ("rizin", "rizin-book", "rz-bin -i", ["83 Imports"], 3, None),
    ("rizin", "rizin-book", "pdf", ["43 Disassembling"], 3, None),
    ("binja", "binja-dev-docs", "load(", ["Automation", "Cookbook"], 3, None),
    ("binja", "binja-dev-docs", "PluginCommand.register", ["Cookbook", "Writing Plugins"], 1, True),
    ("binja", "binja-dev-docs", "mlil", ["BNIL Guide: MLIL"], 1, True),
    ("binja", "binja-dev-docs", "get_functions_at", ["Cookbook"], 1, True),
    ("binja", "binja-user-docs", "Type Archives", ["Type Archives"], 1, True),
    ("lief", "lief-docs", "add_section", ["Binary.add_section"], 1, True),
    ("lief", "lief-docs", "lief.parse", ["lief.parse"], 1, True),
    ("lief", "lief-docs", "lief.ELF.Section", ["lief.ELF.Section"], 1, True),
    ("pyelftools", "pyelftools", "get_dwarf_info", ["doc/user-guide.md"], 1, True),
    ("pyelftools", "pyelftools", "SymbolTableSection", ["doc/user-guide.md"], 1, True),
    ("qbindiff", "qbindiff-docs", "QBinDiff(", ["Differs"], 1, True),
    ("qbindiff", "qbindiff-docs", "BinExport", ["BinExport"], 1, True),
    ("qiling", "qiling-docs", "hook_address", ["14. Hook"], 1, True),
    ("qiling", "qiling-docs", "set_syscall", ["06. Hijack", "17. Syscall Api"], 2, True),
    ("qiling", "qiling-docs", "ql.mem.read", ["12. Memory"], 3, None),
    ("qiling", "qiling-docs", "ql.arch.regs", ["11. Register"], 1, True),
    ("panda", "panda", "begin_record", ["panda/docs/manual.md"], 1, True),
    ("panda", "panda", "@panda.cb_before_block_exec", ["pyplugins.md", "USAGE.md"], 1, True),
    ("panda", "panda", "taint2", ["plugins/taint2/README.md"], 1, True),
    ("volatility", "volatility", "windows.pslist", ["getting-started-windows-tutorial.rst"], 1, True),
    ("volatility", "volatility", "PluginInterface", ["simple-plugin.rst"], 2, True),
    ("volatility", "volatility", "get_requirements", ["simple-plugin.rst"], 3, None),
    ("volatility", "volatility", "ISF", ["symbol-tables.rst"], 1, True),
    # (2: since unicorn's header API set landed, its API-index row leads, then
    # Hooks.md's heading; an article quoting the uc_mem_map prototype leads the
    # articles, the tutorial's call follows)
    ("unicorn", "unicorn", "UC_HOOK_MEM_READ", ["docs/Hooks.md"], 2, True),
    ("unicorn", "unicorn-articles", "uc_mem_map", ["Tutorial: Programming with C & Python"], 2, True),
    ("unicorn", "unicorn-articles", "emu_start", ["Tutorial: Programming with C & Python"], 3, None),
    ("pwntools", "pwntools-docs", "recvuntil", ["pwnlib.tubes"], 1, True),
    ("pwntools", "pwntools-docs", "context.log_level", ["pwnlib.context", "About pwntools", "Getting Started"], 3, True),
    ("pwntools", "pwntools-docs", "p64", ["pwnlib.util.packing"], 2, True),
    ("triton", "triton-docs", "symbolizeRegister", ["TritonContext"], 1, True),
    ("triton", "triton-docs", "getPathConstraints", ["TritonContext"], 1, True),
    ("triton", "triton-docs", "setArchitecture", ["TritonContext"], 2, None),
    # the signature line in TritonContext ranks last behind ctx.processing() examples
    ("triton", "triton-docs", "processing(", ["TritonContext"], 3, False),
    ("miasm", "miasm-docs", "dis_multiblock", ["miasm.core.asmblock"], 3, None),
    ("miasm", "miasm-docs", "SymbolicExecutionEngine", ["miasm.ir.symbexec"], 1, True),
    ("miasm", "miasm-docs", "from_stream", ["miasm.analysis.binary"], 3, None),
    ("frida", "frida-docs", "Interceptor.attach", ["JavaScript API"], 1, True),
    ("frida", "frida-docs", "onEnter", ["JavaScript API"], 1, True),
    ("frida", "frida-docs", "Stalker.follow", ["JavaScript API", "Stalker"], 1, True),
    ("frida", "frida-docs", "NativeFunction", ["JavaScript API"], 1, True),
    ("frida", "frida-docs", "Module.getGlobalExportByName", ["JavaScript API"], 2, False),
    ("frida", "", "Interceptor.attach", ["[frida-docs] JavaScript API"], 3, True),
    ("dynamorio", "dynamorio-docs", "dr_insert_clean_call", ["Code Manipulation API", "average_bb_size", "Tool Event Model"], 3, True),
    ("dynamorio", "dynamorio-docs", "drwrap_wrap", ["Function Wrapping"], 1, True),
    ("dynamorio", "dynamorio-docs", "dr_client_main", ["average_bb_size", "Tool Event Model", "How to Build"], 3, True),
    ("tinyinst", "tinyinst", "-instrument_module", ["README.md"], 1, True),
    ("tinyinst", "tinyinst", "HookReplace", ["hook.md"], 1, True),
    ("tinyinst", "tinyinst", "coverage", ["README.md"], 1, True),
    ("drgn", "drgn-docs", 'prog["init_task"]', ["User Guide"], 1, True),
    ("drgn", "drgn-docs", "for_each_task", ["for_each_task"], 1, True),
    # (was a gap until 2026-11-30: the libdrgn C API, .dox/Programs.md)
    ("drgn", "", "drgn_program_find_object", ["libdrgn/master/.dox/Programs.md", "[libdrgn master]"], 3, None),
    ("x86", "x86-insns", "VMLAUNCH", ["Launch/Resume Virtual Machine"], 1, True),
    ("x86", "x86-insns", "RDTSCP", ["RDTSCP"], 1, True),
    ("x86", "x86-insns", "CMOVcc", ["CMOVcc — Conditional Move"], 1, True),
    ("x86", "x86-insns", "VMfailValid", ["Launch/Resume Virtual Machine"], 3, None),
    ("rbil", "rbil", "EXTENDED READ", ["Int 13/AH=42h"], 1, True),
    ("rbil", "rbil", "AH = 42h", ["Int 13/AH=42h"], 10, True),
    ("rbil", "rbil", "E820", ["Int 15/AX=E820h"], 1, True),
    ("rbil", "rbil", "SET VIDEO MODE", ["Int 10/AH=00h"], 1, True),
    ("macho", "macho", "segment_command_64", ["mach-o/loader.h"], 1, True),
    ("macho", "macho", "LC_MAIN", ["mach-o/loader.h"], 1, True),
    ("macho", "macho", "struct load_command", ["mach-o/loader.h"], 1, True),
    ("macho", "macho", "FAT_MAGIC", ["mach-o/fat.h"], 1, True),
    ("macho", "macho", "dyld_chained_fixups_header", ["mach-o/fixup-chains.h"], 1, True),
    ("pe", "pe", "IMAGE_SCN_MEM_EXECUTE", ["pe-format.md"], 1, True),
    ("pe", "pe", "Import Directory Table", ["pe-format.md"], 1, True),
    ("pe", "pe", "IMAGE_REL_AMD64_ADDR64", ["pe-format.md"], 1, True),
    ("pe", "pe", "IMAGE_FILE_DLL", ["pe-format.md"], 1, True),
    # :DocsGrep! ranks a windriver body line and llvm pages before pe-format.md
    ("pe", "", "IMAGE_SCN_MEM_EXECUTE", ["pe-format.md"], 3, False),
]

SYM = [
    ("angr", "angr-docs", "SimulationManager.explore", ["angr.sim_manager.SimulationManager.explore "], 1),
    ("angr", "angr-docs", "Project.hook", ["angr.project.Project.hook "], 1),
    ("qbdi", "qbdi-docs", "addCodeCB", ["QBDI::VM::addCodeCB"], 3),
    ("qbdi", "qbdi-docs", "qbdi_initVM", ["qbdi_initVM "], 1),
    ("qbdi", "qbdi-docs", "pyqbdi.VM.call", ["pyqbdi.VM.call "], 1),
    ("lief", "lief-docs", "lief.ELF.Binary.add", ["lief.ELF.Binary.add "], 1),
    ("lief", "lief-docs", "lief.ELF.Binary.write", ["lief.ELF.Binary.write "], 1),
    ("lief", "lief-docs", "lief.PE.Binary.imports", ["lief.PE.Binary.imports "], 1),
    ("lief", "lief-docs", "lief.MachO.Binary.commands", ["lief.MachO.Binary.commands "], 1),
    ("qbindiff", "qbindiff-docs", "qbindiff.QBinDiff", ["qbindiff.QBinDiff "], 1),
    ("pwntools", "pwntools-docs", "ELF.got", ["pwnlib.elf.elf.ELF.got "], 1),
    ("pwntools", "pwntools-docs", "ELF.symbols", ["pwnlib.elf.elf.ELF.symbols "], 1),
    ("pwntools", "pwntools-docs", "recvuntil", ["pwnlib.tubes.tube.tube.recvuntil "], 1),
    ("drgn", "drgn-docs", "for_each_task", ["drgn.helpers.linux.pid.for_each_task "], 1),
    ("drgn", "drgn-docs", "list_for_each_entry", ["drgn.helpers.linux.list.list_for_each_entry "], 1),
    ("drgn", "drgn-docs", "Program.stack_trace", ["drgn.Program.stack_trace "], 1),
    ("drgn", "drgn-docs", "find_task", ["drgn.helpers.linux.pid.find_task "], 1),
]

FILE = [
    ("angr", "angr-docs", "simulation managers", ["Simulation Managers"], 1),
    ("bap", "bap", "taint", ["Using-BAP-for-Taint-Analysis.md"], 1),
    ("qbdi", "qbdi-docs", "pyqbdi", ["PyQBDI"], 1),
    ("capstone", "capstone-docs", "op access", ["04. op access"], 1),
    ("rizin", "rizin-book", "calling conventions", ["51 Calling Conventions"], 1),
    ("binja", "binja-dev-docs", "cookbook", ["Cookbook"], 1),
    ("lief", "lief-docs", "elf hooking", ["04 - ELF Hooking"], 1),
    # the index names the format of each per-language API page (index_titles.py)
    ("lief", "lief-docs", "elf python", ["ELF — Python"], 1),
    ("pyelftools", "pyelftools", "user-guide", ["doc/user-guide.md"], 1),
    ("qbindiff", "qbindiff-docs", "features", ["Features"], 1),
    ("qiling", "qiling-docs", "hook", ["14. Hook"], 1),
    ("panda", "panda", "manual", ["panda/docs/manual.md"], 3),
    ("volatility", "volatility", "simple-plugin", ["simple-plugin.rst"], 1),
    ("unicorn", "unicorn", "hooks", ["docs/Hooks.md"], 1),
    ("pwntools", "pwntools-docs", "context", ["pwnlib.context"], 3),
    ("triton", "triton-docs", "pathconstraint", ["PathConstraint"], 1),
    ("miasm", "miasm-docs", "symbexec", ["miasm.ir.symbexec"], 1),
    ("frida", "frida-docs", "frida-trace", ["frida-trace"], 1),
    ("dynamorio", "dynamorio-docs", "function wrapping", ["Function Wrapping"], 1),
    ("tinyinst", "tinyinst", "hook", ["hook.md"], 1),
    ("drgn", "drgn-docs", "user guide", ["User Guide"], 1),
    ("x86", "x86-insns", "vmlaunch", ["VMLAUNCH"], 1),
    ("rbil", "rbil", "int 15h", ["INT 15h - SYSTEM / BIOS"], 1),
    ("rbil", "rbil", "13/AH=42", ["Int 13/AH=42h"], 1),
    ("macho", "macho", "loader.h", ["mach-o/loader.h"], 1),
    ("pe", "pe", "pe-format", ["pe-format.md"], 1),
]

MENU = [
    ("x86", "x86-insns", "vmlaunch", ["VMLAUNCH"], 1),
    ("x86", "x86-insns", "cpuid", ["CPUID — CPU Identification"], 1),
    ("x86", "x86-insns", "syscall", ["SYSCALL — Fast System Call"], 1),
    ("rbil", "rbil", "int 13", ["INT 13h - DISK"], 1),
    ("macho", "macho", "loader", ["loader.h"], 1),
    ("pe", "pe", "pe-format", ["pe-format.md"], 1),
    ("panda", "panda", "manual", ["manual.md"], 1),
    ("tinyinst", "tinyinst", "hook", ["hook.md"], 1),
]

# Documentation the library does not have today (NOT IN LIBRARY). Each row
# asserts the lookup finds nothing (or nothing from the named set), so the
# report stays true; when the content is added the test fails: move the row
# to GREP with the new expected page.
GAPS = [
    # (2026-11-30: uc_hook_add / uc_context_save are found now: unicorn's headers are searched;
    # drgn_program_find_object too (libdrgn master .dox): moved to GREP)
    # (why, set, query, kind, forbidden-or-required)
    ("BAP OCaml API (odoc) not in the set: wiki only", "bap", "Project.register_pass"),
    ("Capstone operand enums live in include/capstone/x86.h (not fetched)", "capstone-docs", "X86_OP_MEM"),
    ("Frida Gum C reference (frida.re/docs/gum/) not fetched: only a link page", "frida-docs", "gum_interceptor_attach"),
    ("DynamoRIO doxygen API (group__drmgr.html, dr_*.h) not fetched", "dynamorio-docs", "drmgr_register_bb_instrumentation_event"),
    ("Ghidra Javadoc not in the library", "", "FlatProgramAPI"),
    ("Ghidra Javadoc not in the library", "", "getFunctionAt"),
    ("CodeQL library docs not downloaded", "", "DataFlow::ConfigSig"),
    ("CodeQL library docs not downloaded", "", "TaintTracking::Global"),
]


def _queries():
    q = []
    for i, (_t, s, query, _w, _n, _r) in enumerate(GREP):
        q.append({"id": "g%d" % i, "kind": "grep", "set": s, "query": query})
    for i, (_t, s, query, _w, _n) in enumerate(SYM):
        q.append({"id": "s%d" % i, "kind": "sym", "set": s, "query": query})
    for i, (_t, s, query, _w, _n) in enumerate(FILE):
        q.append({"id": "f%d" % i, "kind": "file", "set": s, "query": query})
    for i, (_t, s, query, _w, _n) in enumerate(MENU):
        q.append({"id": "m%d" % i, "kind": "menu", "set": s, "query": query})
    for i, (_why, s, query) in enumerate(GAPS):
        q.append({"id": "x%d" % i, "kind": "grep", "set": s, "query": query})
    # known bugs (expectedFailure below)
    q += [
        {"id": "b_keystone", "kind": "grep", "set": "keystone", "query": "ks_asm"},
        {"id": "b_keystone_src", "kind": "grep", "set": "keystone", "query": "ks_asm", "source": True},
        {"id": "b_macho_all", "kind": "grep", "set": "", "query": "segment_command_64"},
        {"id": "b_pe_dynbase", "kind": "grep", "set": "pe", "query": "IMAGE_DLLCHARACTERISTICS_DYNAMIC_BASE"},
        {"id": "b_x86_vmlaunch", "kind": "grep", "set": "x86-insns", "query": "VMLAUNCH"},
        {"id": "b_x86_shlx", "kind": "grep", "set": "x86-insns", "query": "SHLX"},
        {"id": "b_drgn_dups", "kind": "grep", "set": "drgn-docs", "query": "task_state_to_char"},
        {"id": "b_rbil_desc", "kind": "file", "set": "rbil", "query": "extended read"},
        {"id": "b_rbil_int15", "kind": "file", "set": "rbil", "query": "int 15"},
        {"id": "b_qbindiff_labels", "kind": "sym", "set": "qbindiff-docs", "query": "export"},
        {"id": "b_pwn_title", "kind": "file", "set": "pwntools-docs", "query": "tubes"},
        {"id": "b_pyelf_src", "kind": "grep", "set": "pyelftools", "query": "iter_sections"},
        {"id": "b_pyelf_src_on", "kind": "grep", "set": "pyelftools", "query": "iter_sections", "source": True},
        {"id": "b_pwn_ctx", "kind": "sym", "set": "pwntools-docs", "query": "context.arch"},
        {"id": "b_keystone_file", "kind": "file", "set": "keystone", "query": "keystone.h"},
        {"id": "b_panda_file_noise", "kind": "file", "set": "panda", "query": "manual"},
    ]
    return q


class TasksRE(unittest.TestCase):
    R = None

    @classmethod
    def setUpClass(cls):
        _need_tools()
        cls.R = _run(_queries())

    def r(self, key):
        return self.R.get(key, [])

    def _skip_missing(self, key, s):
        lines = self.r(key)
        if lines[:1] == ["NOSCOPE"]:
            self.skipTest("set not downloaded: " + s)
        if lines[:1] in (["NOSYMBOLS"], ["NOMENU"]):
            self.skipTest("no symbol index / menu for " + s)

    # ── presence ───────────────────────────────────────────────────────────
    def test_grep_presence(self):
        for i, (t, s, q, w, _n, _r) in enumerate(GREP):
            with self.subTest(task=t, set=s or "(all)", query=q):
                if self.r("g%d" % i)[:1] == ["NOSCOPE"]:
                    continue
                self.assertIsNotNone(position(self.r("g%d" % i), w),
                                     "%s: %r not in :DocsGrep %s %r (top: %s)" % (
                                         t, w, s or "!", q, rows(self.r("g%d" % i))[:3]))

    def test_symbol_presence_and_rank(self):
        for i, (t, s, q, w, n) in enumerate(SYM):
            with self.subTest(task=t, query=q):
                if self.r("s%d" % i)[:1] in (["NOSCOPE"], ["NOSYMBOLS"]):
                    continue
                p = name_position(self.r("s%d" % i), w)
                self.assertIsNotNone(p, "%s: %r not in :DocsSymbol %s (top: %s)" % (t, q, s, rows(self.r("s%d" % i))[:3]))
                self.assertLessEqual(p, n, "%s: %r at %s" % (t, q, p))

    def test_file_presence_and_rank(self):
        for i, (t, s, q, w, n) in enumerate(FILE):
            with self.subTest(task=t, query=q):
                if self.r("f%d" % i)[:1] == ["NOSCOPE"]:
                    continue
                p = position(self.r("f%d" % i), w)
                self.assertIsNotNone(p, "%s: %r not in :DocsFile (%s)" % (t, q, s))
                self.assertLessEqual(p, n, "%s: %r at %s" % (t, q, p))

    def test_menu_presence_and_rank(self):
        for i, (t, s, q, w, n) in enumerate(MENU):
            with self.subTest(task=t, key=s, query=q):
                if self.r("m%d" % i)[:1] == ["NOMENU"]:
                    continue
                p = position(self.r("m%d" % i), w)
                self.assertIsNotNone(p, ":Docs %s %r" % (s, q))
                self.assertLessEqual(p, n)

    # ── rank (rows the live picker shows, ranked) ──────────────────────────
    def test_grep_rank_regressions(self):
        for i, (t, s, q, w, n, ranked) in enumerate(GREP):
            if ranked is not True:
                continue
            with self.subTest(task=t, set=s or "(all)", query=q):
                if self.r("g%d" % i)[:1] == ["NOSCOPE"]:
                    continue
                p = position(self.r("g%d" % i), w)
                self.assertTrue(p and p <= n, "%s: %r at %s, want <= %d" % (q, w, p, n))

    @unittest.expectedFailure
    def test_grep_rank_pending(self):
        """Buried today: the defining line/page should be within N once the
        ranking prefers exact identifiers in signatures and headings over
        call sites (cs_insn vs cs_insn_name(), Triton processing(), rizin aaa,
        the pe-format table row under :DocsGrep!, Frida's renamed export API)."""
        bad = []
        for i, (t, s, q, w, n, ranked) in enumerate(GREP):
            if ranked is False and self.r("g%d" % i)[:1] != ["NOSCOPE"]:
                p = position(self.r("g%d" % i), w)
                if not (p and p <= n):
                    bad.append((s, q, p))
        self.assertEqual(bad, [])

    # ── gaps: NOT IN LIBRARY today ─────────────────────────────────────────
    def test_gaps_still_absent(self):
        for i, (why, s, q) in enumerate(GAPS):
            with self.subTest(query=q, why=why):
                if self.r("x%d" % i)[:1] == ["NOSCOPE"]:
                    continue
                hits = rows(self.r("x%d" % i))
                ok = [h for h in hits if any(k in h.lower() for k in ("ghidra/", "codeql/", "libdrgn/"))]
                if s:
                    self.assertEqual(hits, [], "%s: now found (%s): move to GREP" % (q, hits[:2]))
                else:
                    self.assertEqual(ok, [], "%s: now found in its own set: move to GREP" % q)

    # ── known bugs (expectedFailure until fixed) ───────────────────────────
    def test_keystone_header_is_the_reference(self):
        """keystone.h IS the API reference but the source-type exclusion drops
        it (keystone is not in M._code_doc_sets like macho/triton/sqlite),
        while bindings in .cs/.rb/.def/.ml stay: :DocsGrep keystone ks_asm
        must show include/keystone/keystone.h first."""
        # (since the header API set landed, its rendered page api/keystone/keystone.h
        # leads with the API-index row; the raw header comes right after)
        self.assertEqual(position(self.r("b_keystone"), ["include/keystone/keystone.h", "api/keystone/keystone.h"]), 1)

    def test_keystone_header_found_with_source_toggle(self):
        p = position(self.r("b_keystone_src"), ["include/keystone/keystone.h"])
        self.assertIsNotNone(p)

    def test_macho_header_in_whole_library_search(self):
        """:DocsGrep! segment_command_64 shows only a LIEF C++ row: the Mach-O
        code-doc set is searched with headers only when scoped."""
        self.assertIsNotNone(position(self.r("b_macho_all"), ["mach-o/loader.h"]))

    @unittest.expectedFailure
    def test_pe_markup_split_constant(self):
        """pe-format.md writes IMAGE\\_DLLCHARACTERISTICS\\_ <br/> DYNAMIC\\_BASE:
        escapes and a <br/> inside the table cell hide the constant."""
        self.assertIsNotNone(position(self.r("b_pe_dynbase"), ["pe-format.md"]))

    def test_x86_shared_page_titles(self):
        """189 index URLs are shared by several mnemonics; the cached page
        takes the last row's title, so VMLAUNCH hits read 'VMRESUME — ...'
        and SHLX hits read 'SHRX — ...'."""
        t1 = [title_of(r) for r in rows(self.r("b_x86_vmlaunch"))]
        t2 = [title_of(r) for r in rows(self.r("b_x86_shlx"))]
        self.assertTrue([t for t in t1 if "VMLAUNCH" in t], t1)
        self.assertTrue([t for t in t2 if "SHLX" in t], t2)

    def test_drgn_anchor_rows_not_duplicated(self):
        """api.tsv lists helpers.html 62 times (one per #anchor); every copy is
        cached and searched, so one helper shows up once per chapter title."""
        titles = {re.sub(r":\d+  .*$", "", h.split("\t")[0]) for h in rows(self.r("b_drgn_dups"))
                  if "task_state_to_char(task" in h}
        self.assertLessEqual(len(titles), 1, sorted(titles)[:5])

    def test_rbil_function_titles_carry_description(self):
        """:DocsFile rbil 'extended read' finds nothing: function pages are
        titled 'Int 13/AH=42h' without the RBIL description line."""
        self.assertIsNotNone(position(self.r("b_rbil_desc"), ["Int 13/AH=42h"]))

    def test_rbil_int_overview_first(self):
        """:DocsFile rbil 'int 15' puts the overview 'INT 15h - SYSTEM / BIOS'
        at ~480 of ~2500 rows (short 'Int 15/AH=..' titles win in fzf)."""
        p = position(self.r("b_rbil_int15"), ["INT 15h - SYSTEM / BIOS"])
        self.assertTrue(p and p <= 5, p)

    @unittest.expectedFailure
    def test_symbol_usage_form_finds_class_attribute(self):
        """With --exact substring matching (new picker rule) the usage form
        'context.arch' no longer finds pwnlib.context.ContextType.arch
        (fuzzy did): the owner types what the code says."""
        self.assertIsNotNone(name_position(self.r("b_pwn_ctx"), ["pwnlib.context.ContextType.arch"]))

    def test_qbindiff_symbol_labels_are_names(self):
        """qbindiff symbols.tsv std:label rows show raw paths
        ('/qbindiff/doc/source/export.rst#csv') ahead of the API names."""
        top = rows(self.r("b_qbindiff_labels"))[:5]
        self.assertFalse([t for t in top if "/doc/source/" in t], top)

    def test_pwntools_titles_unescaped(self):
        """The tubes page title keeps a markdown escape: 'Talking to the World\\!'."""
        self.assertFalse([t for t in self.r("b_pwn_title") if "\\!" in t])

    def test_keystone_header_listed_in_docsfile(self):
        """:DocsFile inside Keystone lists bindings (Keystone.hs, .chs, .cs)
        for 'keystone.h' but not include/keystone/keystone.h, the reference."""
        self.assertIsNotNone(position(self.r("b_keystone_file"), ["include/keystone/keystone.h"]))

    def test_pyelftools_examples_need_source_toggle(self):
        """pyelftools has no API reference; iter_sections appears only in
        examples/*.py and scripts/readelf.py, reachable with ctrl-s."""
        self.assertIsNone(position(self.r("b_pyelf_src"), ["iter_sections"]))
        self.assertIsNotNone(position(self.r("b_pyelf_src_on"), ["examples/"]))

    def test_panda_docsfile_lists_docs_not_sources(self):
        """Was 911 rows (every .cpp/.h) with 'manual' matching ~400 under fuzzy
        matching; with the exact-substring rule and docs-first listing it is
        just panda/docs/manual.md."""
        self.assertLess(len(self.r("b_panda_file_noise")), 5)


# ── negative cases and speed (owner, later) ────────────────────────────────
NEG = [
    {"id": "none", "kind": "raw", "set": "frida-docs", "query": "zzqxFridaNoSuchApi"},
    {"id": "none_pipe", "kind": "grep", "set": "frida-docs", "query": "zzqxFridaNoSuchApi"},
    {"id": "none_all", "kind": "raw", "set": "", "query": "zzqxNoSuchIdentifier42"},
    {"id": "leak_in_capstone", "kind": "raw", "set": "capstone-docs", "query": "Interceptor.attach"},
    {"id": "leak_all", "kind": "raw", "set": "", "query": "Interceptor.attach"},
    {"id": "leak_pe_in_macho", "kind": "raw", "set": "macho", "query": "IMAGE_SCN_MEM_EXECUTE"},
    {"id": "meta_parens", "kind": "raw", "set": "frida-docs", "query": "Interceptor.attach(target"},
    {"id": "meta_dash", "kind": "raw", "set": "tinyinst", "query": "-instrument_module"},
    {"id": "meta_quote", "kind": "raw", "set": "drgn-docs", "query": 'prog["init_task"]'},
    {"id": "meta_squote", "kind": "raw", "set": "qiling-docs", "query": "ql.os.set_syscall('"},
    {"id": "meta_backslash", "kind": "raw", "set": "pe", "query": "IMAGE\\_DLLCHARACTERISTICS"},
    {"id": "meta_star", "kind": "raw", "set": "capstone-docs", "query": "cs_insn *insn"},
    {"id": "meta_brackets", "kind": "raw", "set": "x86-insns", "query": "ENCLV[ESETCONTEXT]"},
    {"id": "unicode", "kind": "raw", "set": "x86-insns", "query": "— Shift Without Affecting Flags"},
    {"id": "long", "kind": "raw", "set": "frida-docs", "query": "Interceptor " * 25},
    {"id": "blank", "kind": "raw", "set": "rbil", "query": "   "},
    {"id": "blank_pipe", "kind": "grep", "set": "rbil", "query": "   "},
    {"id": "bad_regex", "kind": "raw", "set": "frida-docs", "query": "Interceptor.attach(", "regex": True},
    {"id": "bad_regex_pipe", "kind": "grep", "set": "frida-docs", "query": "Interceptor.attach(", "regex": True},
    {"id": "good_regex", "kind": "raw", "set": "unicorn", "query": "UC_HOOK_MEM_(READ|WRITE)_UNMAPPED", "regex": True},
    {"id": "lower_heading", "kind": "raw", "set": "capstone-docs", "query": "skipdata mode"},
    {"id": "upper_case_sens", "kind": "raw", "set": "capstone-docs", "query": "SKIPDATA"},
    {"id": "f_none", "kind": "file", "set": "frida-docs", "query": "zzqxnosuchpage"},
    {"id": "f_other_set", "kind": "file", "set": "frida-docs", "query": "pe-format.md"},
    {"id": "s_none", "kind": "sym", "set": "pwntools-docs", "query": "zzqxnosuchsymbol"},
    {"id": "s_other_set", "kind": "sym", "set": "pwntools-docs", "query": "lief.ELF.Binary.add"},
    {"id": "line_check", "kind": "raw", "set": "macho", "query": "LC_SEGMENT_64"},
    {"id": "t_scoped", "kind": "raw", "set": "frida-docs", "query": "Interceptor.attach"},
    {"id": "t_scoped2", "kind": "raw", "set": "pe", "query": "IMAGE_SCN_MEM_EXECUTE"},
    {"id": "t_scoped_pipe", "kind": "grep", "set": "frida-docs", "query": "Interceptor.attach"},
    {"id": "t_all", "kind": "raw", "set": "", "query": "Interceptor.attach"},
    {"id": "t_all_pipe", "kind": "grep", "set": "", "query": "Interceptor.attach"},
]


def hits(lines):
    """Raw rg rows path:lnum:col:text."""
    return [l for l in lines if not l.startswith("MS:") and l.startswith("/") and l.count(":") >= 3]


class TasksRENegative(unittest.TestCase):
    R = None

    @classmethod
    def setUpClass(cls):
        _need_tools()
        for s in ("frida-docs", "capstone-docs", "x86-insns", "rbil"):
            if not os.path.isfile(os.path.join(FROZEN, s, "index.tsv")):
                raise unittest.SkipTest("frozen set missing: " + s)
        cls.R = _run(NEG)

    def r(self, key):
        lines = self.R.get(key, [])
        if lines[:1] == ["NOSCOPE"]:
            self.skipTest("set not downloaded for " + key)
        return lines

    def assertClean(self, key):
        bad = [l for l in self.r(key) if not l.startswith("MS:") and not l.startswith("/")]
        self.assertEqual(bad, [], key)

    def test_absent_identifier_returns_nothing(self):
        self.assertEqual(hits(self.r("none")), [])
        self.assertEqual(hits(self.r("none_all")), [])
        self.assertClean("none")
        # the picker shows exactly one helpful "nothing found" line, no rows
        pipe = [l for l in self.r("none_pipe") if not l.startswith("MS:")]
        self.assertEqual(len(pipe), 1, pipe)
        self.assertEqual(pipe[0].split("\t")[1], "n", pipe)
        self.assertIn("No match", pipe[0])

    def test_scope_does_not_leak(self):
        self.assertEqual(hits(self.r("leak_in_capstone")), [])
        self.assertTrue([l for l in hits(self.r("leak_all")) if "/.webcache/" in l])
        self.assertEqual(hits(self.r("leak_pe_in_macho")), [])

    def test_literal_metacharacters(self):
        self.assertTrue(hits(self.r("meta_parens")))
        self.assertTrue(hits(self.r("meta_dash")))
        self.assertTrue(hits(self.r("meta_quote")))
        self.assertTrue(hits(self.r("meta_star")))
        self.assertTrue(hits(self.r("meta_brackets")))
        self.assertTrue(hits(self.r("unicode")))
        for key in ("meta_parens", "meta_dash", "meta_quote", "meta_squote", "meta_backslash",
                    "meta_star", "meta_brackets", "unicode", "long"):
            self.assertClean(key)

    def test_blank_query_is_harmless(self):
        self.assertClean("blank")
        self.assertIsNotNone(ms(self.r("blank")))
        self.assertIsNotNone(ms(self.r("blank_pipe")))

    def test_invalid_regex_shows_rg_error(self):
        self.assertIn("regex parse error", "\n".join(self.r("bad_regex")))
        msg = [l for l in self.r("bad_regex_pipe") if not l.startswith("MS:")]
        self.assertTrue(msg and all(l.split("\t")[1] in ("x", "n") for l in msg), msg)
        self.assertIn("regex parse error", "\n".join(msg))

    def test_valid_regex_alternation(self):
        self.assertTrue([l for l in hits(self.r("good_regex")) if "docs/Hooks.md" in l])

    def test_lowercase_multiword_finds_heading(self):
        self.assertTrue([l for l in hits(self.r("lower_heading")) if l.endswith("## SKIPDATA mode")])

    def test_uppercase_query_case_sensitive(self):
        h = hits(self.r("upper_case_sens"))
        self.assertTrue(h)
        self.assertTrue(all("SKIPDATA" in l.split(":", 3)[3] for l in h))

    def test_file_picker_nonmatching_and_scoped(self):
        self.assertEqual(self.r("f_none"), [])
        self.assertEqual(self.r("f_other_set"), [])

    def test_symbol_picker_nonmatching_and_scoped(self):
        self.assertEqual(self.r("s_none"), [])
        self.assertEqual(self.r("s_other_set"), [])

    def test_hit_line_numbers_point_at_match(self):
        h = hits(self.r("line_check"))
        self.assertTrue(h)
        for l in h:
            path, lnum, _col, _text = l.split(":", 3)
            with open(path, encoding="utf-8", errors="replace") as fh:
                line = fh.read().split("\n")[int(lnum) - 1]
            self.assertIn("LC_SEGMENT_64", line, l)

    def test_speed_scoped_command(self):
        for key in ("t_scoped", "t_scoped2"):
            self.assertLessEqual(ms(self.r(key)), 300, key)

    def test_speed_whole_library_command(self):
        self.assertLessEqual(ms(self.r("t_all")), 1000)

    def test_speed_scoped_pipeline(self):
        """The full picker pipeline (rg | docs_grep_fmt.py) for a scoped set."""
        self.assertLessEqual(ms(self.r("t_scoped_pipe")), 1000)

    def test_speed_pipeline_owner_bounds(self):
        """Owner bounds (scoped <= 300 ms, whole library <= 1 s) applied to the
        full picker pipeline (rg | docs_grep_fmt.py). The real picker's
        last-keystroke-to-first-row times, measured in tmux with 50 ms polling
        for every lookup, are in tasksim_re.md."""
        self.assertLessEqual(ms(self.r("t_scoped_pipe")), 300)
        self.assertLessEqual(ms(self.r("t_all_pipe")), 1000)


if __name__ == "__main__":
    unittest.main()
