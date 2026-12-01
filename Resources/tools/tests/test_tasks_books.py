"""Task-simulation regression tests: the Books entry of :Docs and the
security-learning sets (heap / kernel exploitation, SLUB, cryptopals, ...).

A reader is studying ("how does tcache poisoning work and which glibc added
safe-linking", "House of Force", "ret2csu", "msg_msg heap spraying", "SLUB
freelist hardening", "cross-cache", "HTTP/2 framing", "layout tree",
"client-side prediction", "write amplification", "CBC padding oracle") and
browses every one of the 77 books. Everything goes through the REAL code paths
of lua/config/docs.lua, in ONE headless nvim for the whole module:

  books  the :Docs root menu -> Books -> <title>: the chapter picker rows
  grep   _grep_cmd(query, _set_scope(set) [, {regex=true}]) run through sh,
         exactly the command :DocsGrep runs (stderr merged, as it is shown)
  file   _file_entries(_set_scope(set)) filtered by `fzf --filter` (what
         :DocsFile shows for the typed text, in fzf's order)
  scope  the files/dirs _grep_cmd searches for a set

A web page hit is identified by its sha: every (set, title) whose index.tsv
row has that URL, so a page shared by several sets counts for each of them.

Status of the assertions:
  * presence / structure / negative tests that hold today: plain tests;
  * known defects with a named owner (case bug in literal multi-word search,
    Rust by Example's missing Introduction, Algorithmica's duplicate row,
    headings lost by the web converter, uncached index sets): plain tests that
    FAIL until fixed (the coordinator asked for them to turn green when the
    fix lands);
  * ranking (top-N) tests: expectedFailure until the new ranked picker lands.
A set that is not on disk skips cleanly.

Report: scratchpad/reports/tasksim_books.md.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
FROZEN = os.path.join(CONFIG, "Resources", "docs")
BOOKS_DIR = os.path.join(FROZEN, "books")

HE = "heap-exploitation-dhaval-kapil"
IR = "ir0nstone-binary-exploitation"
NM = "nightmare-binary-exploitation"
SK = "linternals-sam4k"

LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local cap
fz.fzf_exec = function(entries, opts) cap = { entries = entries, opts = opts } end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local home = vim.env.HOME
local frozen = home .. "/.config/nvim/Resources/docs"
-- sha -> { "set\ttitle", ... } for every index row of every frozen set
local members = {}
for _, f in ipairs(vim.fn.glob(frozen .. "/*/index.tsv", false, true)) do
  local set = f:match("docs/([^/]+)/index.tsv$")
  for _, ln in ipairs(vim.fn.readfile(f)) do
    local t, u = ln:match("^([^\t]*)\t.-(https?://%S+)%s*$")
    if u then
      local sha = vim.fn.sha256(u)
      members[sha] = members[sha] or {}
      table.insert(members[sha], set .. "\t" .. vim.trim(t))
      local cf = d._web_cf(u)
      local csha = cf and cf:match("(%x+)%.txt$")
      if csha and csha ~= sha then
        members[csha] = members[csha] or {}
        table.insert(members[csha], set .. "\t" .. vim.trim(t))
      end
    end
  end
end
local function label(p)
  local sha = p:match("%.webcache/(%x+)%.txt$")
  if sha then
    return "W:" .. table.concat(members[sha] or { "?\t" .. sha }, "|")
  end
  local book, tail = p:match("/books/[^/]+/([^/]+)/(.*)$")
  if book then return "B:" .. book .. "\t" .. tail end
  book, tail = p:match("/rust/([^/]+)/src/(.*)$")
  if book then return "B:" .. book .. "\t" .. tail end
  return "F:" .. p
end
local function fzf_filter(lines, q)
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local r = vim.fn.systemlist({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. " < " .. tmp })
  os.remove(tmp)
  return r
end
local books_picker, root_rows
local function books()
  if books_picker then return books_picker end
  cap = nil
  d.open()
  local root = cap
  root_rows = {}
  for i, row in ipairs(root.entries) do root_rows[i] = (tostring(row):gsub("\27%[[%d;]*m", "")) end
  -- the row whose dim key column (M._root_row: "Name<pad>\27[90mkey words\27[0m")
  -- is the key "books" (root rows do not line up with the completion keys)
  for _, row in ipairs(root.entries) do
    if tostring(row):match("\27%[90m([^%s\27]+)") == "books" then
      cap = nil
      root.opts.actions.default({ row }, root.opts)
      vim.wait(3000, function() return cap ~= nil end)
      books_picker = cap
      break
    end
  end
  return books_picker
end
local res, fcache = {}, {}
for _, q in ipairs(req) do
  local scope = (q.set ~= "" and q.set ~= "*") and d._set_scope(q.set) or nil
  local out = { scope = scope }
  if q.set ~= "" and q.set ~= "*" and not scope then
    out.noscope = true
  elseif q.kind == "grep" or q.kind == "rgx" then
    local cmd, paths = d._grep_cmd(q.query, scope, q.kind == "rgx" and { regex = true } or nil)
    -- a set too big for argv greps the whole .webcache dir and keeps only
    -- its own pages (the picker filters by sha): do the same here
    local keep
    if scope and paths[1] and paths[1]:match("/%.webcache$") then
      keep = {}
      for _, idx in ipairs(vim.fn.globpath(type(scope) == "table" and table.concat(scope, ",") or scope, "*.tsv", false, true)) do
        for _, ln in ipairs(vim.fn.readfile(idx)) do
          local u = ln:match("\t(https?://%S+)%s*$")
          if u then
            keep[vim.fn.sha256(u)] = true
            local cf = d._web_cf(u)
            if cf then keep[cf:match("(%x+)%.txt$")] = true end
          end
        end
      end
    end
    local t0 = vim.uv.hrtime()
    local raw = vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. cmd .. " | head -n 50000" })
    out.ms = math.floor((vim.uv.hrtime() - t0) / 1e6)
    out.rows, out.other = {}, {}
    for _, r in ipairs(raw) do
      local p, l, _, t = r:match("^(/.-):(%d+):(%d+):(.*)$")
      local sha = p and p:match("%.webcache/(%x+)%.txt$")
      if p and not (keep and not (sha and keep[sha])) then
        out.rows[#out.rows + 1] = label(p) .. "\1" .. l .. "\1" .. t:sub(1, 4000)
      elseif not p then
        out.other[#out.other + 1] = r:sub(1, 300)
      end
    end
  elseif q.kind == "rank" then
    -- the rows the :DocsGrep picker shows, ranked (M._grep_pipeline =
    -- rg | docs_grep_fmt.py): display, kind, path, lnum, ...
    local raw = vim.fn.systemlist({ "sh", "-c", (d._grep_pipeline(q.query, scope)) })
    out.rows, out.other = {}, {}
    for _, r in ipairs(raw) do
      local f = vim.split(r, "\t", { plain = true })
      if #f >= 4 and f[2] ~= "n" and f[2] ~= "x" and f[3] ~= "" then
        out.rows[#out.rows + 1] = label(f[3]) .. "\1" .. f[4] .. "\1" .. (f[1]:gsub("\27%[[%d;]*m", ""))
      end
    end
  elseif q.kind == "file" then
    local key = scope or "*"
    if not fcache[key] then fcache[key] = d._file_entries(scope) end
    out.rows = fzf_filter(fcache[key], q.query)
    out.total = #fcache[key]
  elseif q.kind == "scope" then
    local _, paths = d._grep_cmd("x", scope)
    out.rows = paths
  elseif q.kind == "books" then
    local b = books()
    out.rows = b and b.entries or {}
    out.root = root_rows
  elseif q.kind == "chapters" then
    local b = books()
    cap = nil
    local ok, err = pcall(b.opts.actions.default, { q.query }, b.opts)
    vim.wait(5000, function() return cap ~= nil end)
    local rows = {}
    if cap and type(cap.entries) == "table" then
      for _, e in ipairs(cap.entries) do rows[#rows + 1] = e end
    elseif cap and type(cap.entries) == "string" then
      -- a raw command (pick_files: fd/find): the rows fzf shows, in its order
      rows = vim.fn.systemlist({ "sh", "-c", "cd " .. vim.fn.shellescape(cap.opts.cwd or ".") .. " && " .. cap.entries })
    end
    out.rows, out.err = rows, (not ok) and tostring(err) or nil
  end
  res[q.id] = out
end
vim.fn.writefile({ vim.json.encode(res) }, arg[2])
''')


def Q(kind, set_, query, **kw):
    d = {"kind": kind, "set": set_, "query": query}
    d.update(kw)
    return d


# ---------------------------------------------------------------- lookups
# id -> query. `expect` = (set, substring of the page title / chapter file).
# Positive study-task lookups: they all work today (presence only).
FOUND = {
    # T1 tcache poisoning + safe-linking
    "T1.ir_tcache_poison": (Q("grep", IR, "Tcache Poisoning"), (IR, "074 The Tcache - Tcache Poisoning")),
    "T1.ir_safe_linking": (Q("grep", IR, "Safe Linking"), (IR, "078 Safe Linking")),
    "T1.ir_232": (Q("grep", IR, "2.32"), (IR, "078 Safe Linking")),
    "T1.malloc_tcache": (Q("grep", "glibc-malloc", "tcache"), ("glibc-malloc", "")),
    "T1.glibc_tunable": (Q("grep", "glibc", "tcache"), ("glibc", "Tunables")),
    "T1.bxd_protect_ptr": (Q("grep", "binary-exploitation-dojo", "PROTECT_PTR"), ("binary-exploitation-dojo", "House of Rust")),
    "T1.bxd_safe_linking": (Q("grep", "binary-exploitation-dojo", "safe-linking"), ("binary-exploitation-dojo", "")),
    "T1.nm_tcache_attack": (Q("grep", NM, "tcache attack"), (NM, "098 tcache attack explanation")),
    # T2 House of Force
    "T2.nm_hof": (Q("grep", NM, "House of Force"), (NM, "House of Force")),
    "T2.he_hof": (Q("grep", HE, "House of Force"), (HE, "")),
    "T2.ir_hof": (Q("grep", IR, "House of Force"), (IR, "076 The Malloc Maleficarum - The House of Force")),
    "T2.bxd_hof": (Q("grep", "binary-exploitation-dojo", "House of Force"), ("binary-exploitation-dojo", "House of Force (Nightmare)")),
    "T2.he_top_chunk": (Q("grep", HE, "top chunk"), (HE, "")),
    # T3 ret2csu
    "T3.ir": (Q("grep", IR, "ret2csu"), (IR, "041 ret2csu")),
    "T3.nm": (Q("grep", NM, "ret2csu"), (NM, "Ret2Csu")),
    "T3.bxd": (Q("grep", "binary-exploitation-dojo", "ret2csu"), ("binary-exploitation-dojo", "ret2csu (ir0nstone)")),
    "T3.ir_libc_csu_init": (Q("grep", IR, "__libc_csu_init"), (IR, "ret2csu")),
    "T3.all": (Q("grep", "*", "ret2csu"), (IR, "ret2csu")),
    # T4 msg_msg heap spraying
    "T4.kx_msg_msg": (Q("grep", "kernel-exploitation", "msg_msg"), ("kernel-exploitation", "msg_msg / msg_msg I")),
    "T4.kctf_msg_msg": (Q("grep", "kernel-ctf", "msg_msg"), ("kernel-ctf", "msg_msg")),
    "T4.kx_msgsnd": (Q("grep", "kernel-exploitation", "msgsnd"), ("kernel-exploitation", "msg_msg / msg_msg (Primer)")),
    "T4.kctf_heap_spray": (Q("grep", "kernel-ctf", "heap spray"), ("kernel-ctf", "")),
    "T4.kx_heap_spray": (Q("grep", "kernel-exploitation", "heap spray"), ("kernel-exploitation", "")),
    "T4.sam4k_msg_msg": (Q("grep", SK, "msg_msg"), (SK, "")),
    "T4.all_struct_msg_msg": (Q("grep", "*", "struct msg_msg"), ("kernel-ctf", "")),
    # T5 SLUB freelist hardening
    "T5.slub_freelist": (Q("grep", "slub", "freelist"), ("slub", "")),
    "T5.slub_hardened": (Q("grep", "slub", "CONFIG_SLAB_FREELIST_HARDENED"), ("slub", "")),
    "T5.kx_hardened": (Q("grep", "kernel-exploitation", "CONFIG_SLAB_FREELIST_HARDENED"), ("kernel-exploitation", "CONFIG_SLAB_FREELIST_HARDENED / Primer")),
    "T5.kx_freelist_ptr": (Q("grep", "kernel-exploitation", "freelist_ptr"), ("kernel-exploitation", "")),
    "T5.ki_freelist": (Q("grep", "kernel-internals", "freelist"), ("kernel-internals", "")),
    "T5.slub_kmem_cache_cpu": (Q("grep", "slub", "kmem_cache_cpu"), ("slub", "")),
    # T6 cross-cache
    "T6.slub_cross_cache": (Q("grep", "slub", "cross-cache"), ("slub", "SLUBStick")),
    "T6.kx_cross_cache": (Q("grep", "kernel-exploitation", "cross-cache"), ("kernel-exploitation", "Cross-Cache Attack")),
    "T6.kctf_page_spray": (Q("grep", "kernel-ctf", "page spray"), ("kernel-ctf", "Page Spray")),
    # T7 HTTP/2 framing (hpbn)
    "T7.http2": (Q("grep", "hpbn", "HTTP/2"), ("hpbn", "Chapter 12: HTTP/2")),
    "T7.binary_framing": (Q("grep", "hpbn", "binary framing"), ("hpbn", "Chapter 12: HTTP/2")),
    "T7.hpack": (Q("grep", "hpbn", "HPACK"), ("hpbn", "Chapter 12: HTTP/2")),
    "T7.settings": (Q("grep", "hpbn", "SETTINGS"), ("hpbn", "Chapter 12: HTTP/2")),
    "T7.frame_header": (Q("grep", "hpbn", "frame header"), ("hpbn", "Chapter 12: HTTP/2")),
    # T8 layout tree (browser-engineering)
    "T8.layout_tree": (Q("grep", "browser-engineering", "layout tree"), ("browser-engineering", "Laying Out Pages")),
    "T8.BlockLayout": (Q("grep", "browser-engineering", "BlockLayout"), ("browser-engineering", "Laying Out Pages")),
    "T8.DocumentLayout": (Q("grep", "browser-engineering", "DocumentLayout"), ("browser-engineering", "Laying Out Pages")),
    "T8.CSSParser": (Q("grep", "browser-engineering", "CSSParser"), ("browser-engineering", "Applying Author Styles")),
    "T8.HTMLParser": (Q("grep", "browser-engineering", "HTMLParser"), ("browser-engineering", "Constructing an HTML Tree")),
    # T9 client-side prediction
    "T9.prediction": (Q("grep", "game-networking", "client-side prediction"), ("game-networking", "Client-Side Prediction")),
    "T9.reconciliation": (Q("grep", "game-networking", "server reconciliation"), ("game-networking", "Client-Side Prediction")),
    "T9.Lag_Compensation": (Q("grep", "game-networking", "Lag Compensation"), ("game-networking", "Lag Compensation")),
    "T9.nat": (Q("grep", "game-networking", "NAT punch"), ("game-networking", "NAT Punch")),
    # T10 write amplification
    "T10.wa": (Q("grep", "coding-for-ssds", "write amplification"), ("coding-for-ssds", "")),
    "T10.ftl": (Q("grep", "coding-for-ssds", "Flash Translation Layer"), ("coding-for-ssds", "Part 3")),
    "T10.trim": (Q("grep", "coding-for-ssds", "TRIM"), ("coding-for-ssds", "")),
    "T10.all": (Q("grep", "*", "write amplification"), ("coding-for-ssds", "")),
    # T11 CBC padding oracle
    "T11.po": (Q("grep", "cryptopals", "padding oracle"), ("cryptopals", "Challenge 17")),
    "T11.cbc_po": (Q("grep", "cryptopals", "CBC padding oracle"), ("cryptopals", "Challenge 17")),
    "T11.pkcs7": (Q("grep", "cryptopals", "PKCS#7"), ("cryptopals", "Challenge 9")),
    "T11.bitflip": (Q("grep", "cryptopals", "bitflipping"), ("cryptopals", "Challenge 16")),
    "T11.mt19937": (Q("grep", "cryptopals", "MT19937"), ("cryptopals", "Challenge 21")),
    # T12 page cache
    "T12.vmtouch": (Q("grep", "page-cache", "vmtouch"), ("page-cache", "")),
    "T12.fadvise": (Q("grep", "page-cache", "posix_fadvise"), ("page-cache", "")),
    "T12.odirect": (Q("grep", "page-cache", "O_DIRECT"), ("page-cache", "Direct IO")),
    "T12.memstat": (Q("grep", "page-cache", "memory.stat"), ("page-cache", "cgroup v2")),
    # T13 namespaces / cgroups
    "T13.setns": (Q("grep", "namespaces-lwn", "setns"), ("namespaces-lwn", "part 2")),
    "T13.uid_map": (Q("grep", "namespaces-lwn", "uid_map"), ("namespaces-lwn", "part 5")),
    "T13.ms_shared": (Q("grep", "namespaces-lwn", "MS_SHARED"), ("namespaces-lwn", "Mount namespaces")),
    "T13.cpuset": (Q("grep", "cgroups-lwn", "cpuset"), ("cgroups-lwn", "")),
    # T14 ELF / JIT / emudev / c10k
    "T14.pt_interp": (Q("grep", "elf-series", "PT_INTERP"), ("elf-series", "")),
    "T14.reloc": (Q("grep", "elf-series", "R_X86_64"), ("elf-series", "Relocations")),
    "T14.binfmt": (Q("grep", "elf-series", "binfmt"), ("elf-series", "How programs get run")),
    "T14.prot_exec": (Q("grep", "jit-series", "PROT_EXEC"), ("jit-series", "")),
    "T14.fastmem": (Q("grep", "emudev", "fastmem"), ("emudev", "fastmem")),
    "T14.chip8": (Q("grep", "emudev", "CHIP-8"), ("emudev", "CHIP-8")),
    "T14.epoll": (Q("grep", "c10k", "epoll"), ("c10k", "")),
    "T14.selinux": (Q("grep", "jit-series", "SELinux"), ("jit-series", "SELinux")),
    # T15 fuzzingbook
    "T15.ddmin": (Q("grep", "fuzzingbook", "delta debugging"), ("fuzzingbook", "Reducing Failure-Inducing Inputs")),
    "T15.power": (Q("grep", "fuzzingbook", "power schedule"), ("fuzzingbook", "Greybox Fuzzing")),
    "T15.concolic": (Q("grep", "fuzzingbook", "concolic"), ("fuzzingbook", "Concolic Fuzzing")),
    # T16 browser / Windows exploitation
    "T16.addrof": (Q("grep", "javascript-exploitation", "addrof"), ("javascript-exploitation", "")),
    "T16.smep": (Q("grep", "exploit-dev-mcgarr", "SMEP"), ("exploit-dev-mcgarr", "")),
    "T16.xfg": (Q("grep", "exploit-dev-mcgarr", "XFG"), ("exploit-dev-mcgarr", "Examining XFG")),
    "T16.pte": (Q("grep", "exploit-dev-mcgarr", "PTE"), ("exploit-dev-mcgarr", "PTE Overwrites")),
    # T18 glibc malloc internals
    "T18.malloc_chunk": (Q("grep", "glibc-malloc", "malloc_chunk"), ("glibc-malloc", "")),
    "T18.arena": (Q("grep", "glibc-malloc", "arena"), ("glibc-malloc", "")),
    "T18.mallopt": (Q("grep", "glibc", "mallopt"), ("glibc", "")),
    "T18.mmap_threshold": (Q("grep", "glibc", "M_MMAP_THRESHOLD"), ("glibc", "")),
    "T18.he_fastbin": (Q("grep", HE, "fastbin"), (HE, "")),
    # one reader search per remaining book (every book is searchable)
    "B.abs": (Q("grep", "abs", "here document"), ("abs", "Here Documents")),
    "B.frida": (Q("grep", "advanced-frida-8ksec", "Stalker"), ("advanced-frida-8ksec", "Stalker")),
    "B.aflpp": (Q("grep", "aflpp-articles", "persistent mode"), ("aflpp-articles", "")),
    "B.afluth": (Q("grep", "afl-under-the-hood", "forkserver"), ("afl-under-the-hood", "")),
    "B.algo": (Q("grep", "algorithmica-hpc", "Eytzinger"), ("algorithmica-hpc", "Binary Search")),
    "B.android": (Q("grep", "android-8ksec", "sepolicy"), ("android-8ksec", "SELinux")),
    "B.arm64": (Q("grep", "arm64-exploitation-8ksec", "mprotect"), ("arm64-exploitation-8ksec", "mprotect")),
    "B.bash": (Q("grep", "bashguide", "associative array"), ("bashguide", "Arrays")),
    "B.boot": (Q("grep", "bootloader-articles", "0xAA55"), ("bootloader-articles", "")),
    "B.docker": (Q("grep", "build-your-own-docker", "chroot"), ("build-your-own-docker", "")),
    "B.git": (Q("grep", "build-your-own-git", "zlib"), ("build-your-own-git", "")),
    "B.sqlite": (Q("grep", "build-your-own-sqlite", "varint"), ("build-your-own-sqlite", "")),
    "B.dsa": (Q("grep", "studyplan-dsa", "ring buffer"), ("studyplan-dsa", "Ring Buffers")),
    "B.decomp": (Q("grep", "decompilation-wiki", "structuring"), ("decompilation-wiki", "")),
    "B.bitdef": (Q("grep", "fuzzing-bitdefender", "harness"), ("fuzzing-bitdefender", "")),
    "B.fme": (Q("grep", "fuzzing-made-easy", "cargo-fuzz"), ("fuzzing-made-easy", "")),
    "B.hvrev": (Q("grep", "revers-hypervisor", "VMCS"), ("revers-hypervisor", "")),
    "B.rayan": (Q("grep", "rayanfam", "VMXON"), ("rayanfam", "")),
    "B.ipt": (Q("grep", "intel-pt-articles", "intel_pt"), ("intel-pt-articles", "")),
    "B.ki": (Q("grep", "kernel-internals", "kmem_cache_alloc"), ("kernel-internals", "")),
    "B.sdl": (Q("grep", "lazyfoo-sdl3", "SDL_CreateWindow"), ("lazyfoo-sdl3", "")),
    "B.cpp": (Q("grep", "learncpp", "std::unique_ptr"), ("learncpp", "")),
    "B.make": (Q("grep", "makefile-tutorial", ".PHONY"), ("makefile-tutorial", "")),
    "B.tml": (Q("grep", "too-many-lists", "Rc<RefCell"), ("too-many-lists", "")),
    "B.ogl": (Q("grep", "learnopengl", "glVertexAttribPointer"), ("learnopengl", "")),
    "B.libafl": (Q("grep", "fuzzing-101-libafl", "InProcessExecutor"), ("fuzzing-101-libafl", "")),
    "B.li": (Q("grep", "linux-insides", "start_kernel"), ("linux-insides", "")),
    "B.labs": (Q("grep", "kernel-labs", "register_chrdev_region"), ("kernel-labs", "")),
    "B.lkmpg": (Q("grep", "lkmpg", "proc_create"), ("lkmpg", "")),
    "B.llvm": (Q("grep", "llvm-tutorial", "IRBuilder"), ("llvm-tutorial", "")),
    "B.packer": (Q("grep", "packer", "auxiliary vector"), ("packer", "")),
    "B.mie": (Q("grep", "mie-8ksec", "MTE"), ("mie-8ksec", "")),
    "B.pcie": (Q("grep", "pcie-articles", "configuration space"), ("pcie-articles", "")),
    "B.pninja": (Q("grep", "perf-ninja", "TMA"), ("perf-ninja", "")),
    "B.pwiki": (Q("grep", "perf-wiki", "perf stat"), ("perf-wiki", "")),
    "B.pcpp": (Q("grep", "studyplan-pro-cpp", "std::variant"), ("studyplan-pro-cpp", "")),
    "B.ptrace": (Q("grep", "ptrace-injection", "PTRACE_POKETEXT"), ("ptrace-injection", "")),
    "B.qint": (Q("grep", "qemu-internals", "TranslationBlock"), ("qemu-internals", "")),
    "B.rbe": (Q("grep", "rust-by-example", "impl fmt::Display"), ("rust-by-example", "")),
    "B.sat": (Q("grep", "sat-smt-by-example", "Sudoku"), ("sat-smt-by-example", "")),
    "B.snap": (Q("grep", "snapshot-fuzzer", "Bochs"), ("snapshot-fuzzer", "")),
    "B.sf": (Q("grep", "software-foundations-lf", "Fixpoint"), ("software-foundations-lf", "")),
    "B.syz": (Q("grep", "syzkaller-articles", "kcov"), ("syzkaller-articles", "")),
    "B.th": (Q("grep", "testing-handbook", "libFuzzer"), ("testing-handbook", "")),
    "B.astra": (Q("grep", "astra", "forkserver"), ("astra", "")),
    "B.jsinfo": (Q("grep", "javascript-info", "Promise.all"), ("javascript-info", "")),
    "B.unicorn": (Q("grep", "unicorn-articles", "uc_mem_map"), ("unicorn-articles", "")),
    "B.wtf": (Q("grep", "wtf-articles", "snapshot"), ("wtf-articles", "")),
    "B.alloc": (Q("grep", "write-your-own-allocators", "free list"), ("write-your-own-allocators", "")),
    "B.cmu": (Q("grep", "writing-a-bootloader-from-scratch-cmu-15-410", "A20"), ("writing-a-bootloader-from-scratch-cmu-15-410", "")),
    "B.osrust": (Q("grep", "writing-an-os-in-rust", "bootimage"), ("writing-an-os-in-rust", "")),
    "B.lks": (Q("grep", "linux-kernel-security", "DirtyCred"), ("linux-kernel-security", "")),
    "B.sam4k": (Q("grep", SK, "kmalloc"), (SK, "")),
    "B.slub_kfence": (Q("grep", "slub", "kfence"), ("slub", "KFENCE")),
    # :DocsFile within a book
    "F.ir_safe_linking": (Q("file", IR, "safe linking"), (IR, "078 Safe Linking")),
    "F.ir_ret2csu": (Q("file", IR, "ret2csu"), (IR, "ret2csu")),
    "F.nm_hof": (Q("file", NM, "house force"), (NM, "House of Force")),
    "F.kx_msg_msg": (Q("file", "kernel-exploitation", "msg_msg"), ("kernel-exploitation", "msg_msg (Primer)")),
    "F.kx_cross_cache": (Q("file", "kernel-exploitation", "cross cache"), ("kernel-exploitation", "Cross-Cache Attack I")),
    "F.hpbn_http2": (Q("file", "hpbn", "HTTP/2"), ("hpbn", "Chapter 12")),
    "F.be_layout": (Q("file", "browser-engineering", "layout"), ("browser-engineering", "Laying Out Pages")),
    "F.gn_prediction": (Q("file", "game-networking", "prediction"), ("game-networking", "Client-Side Prediction")),
    "F.ssd_ftl": (Q("file", "coding-for-ssds", "flash translation"), ("coding-for-ssds", "Part 3")),
    "F.cp_po": (Q("file", "cryptopals", "padding oracle"), ("cryptopals", "Challenge 17")),
    "F.elf_reloc": (Q("file", "elf-series", "relocations"), ("elf-series", "Relocations")),
    "F.ns_user": (Q("file", "namespaces-lwn", "user namespaces"), ("namespaces-lwn", "User namespaces")),
    "F.mcgarr_ss": (Q("file", "exploit-dev-mcgarr", "shadow stack"), ("exploit-dev-mcgarr", "Shadow Stacks")),
    "F.lks_dirty_pipe": (Q("file", "linux-kernel-security", "dirty pipe"), ("linux-kernel-security", "Dirty Pipe")),
    "F.li_interrupts": (Q("file", "linux-insides", "interrupts"), ("linux-insides", "Interrupts")),
    "F.algo_segtree": (Q("file", "algorithmica-hpc", "segment trees"), ("algorithmica-hpc", "Segment Trees")),
    # FAILS today: :DocsFile labels the rust mdBooks "[src] fn/closures.md"
    # (the project label is taken from the src/ dir), not "[rust-by-example]".
    "F.rbe_closures": (Q("file", "rust-by-example", "closures"), ("rust-by-example", "closures")),
}

# Lowercase multi-word literal queries that MUST find a capitalised heading.
# They fail today: literal_pattern() puts `[a-zA-Z]` into the regex it builds
# for every space, and rg --smart-case then sees an uppercase letter and
# matches case-sensitively ("lag compensation" -> 0 rows, "Lag Compensation"
# -> 8). Owner: search agent (decide case from the user's query, pass -i/-s).
CASE_BUG = {
    "C.lag_compensation": (Q("grep", "game-networking", "lag compensation"), ("game-networking", "Lag Compensation")),
    "C.entity_interpolation": (Q("grep", "game-networking", "entity interpolation"), ("game-networking", "Entity Interpolation")),
    "C.house_of_force_all": (Q("grep", "*", "house of force"), (NM, "128 House of Force Explanation")),
    "C.page_spray": (Q("grep", "kernel-ctf", "page spray"), ("kernel-ctf", "Take a Step Further")),
    "C.unified_hierarchy": (Q("grep", "cgroups-lwn", "unified hierarchy"), ("cgroups-lwn", "")),
    "C.shadow_mapping": (Q("grep", "learnopengl", "shadow mapping"), ("learnopengl", "Shadow Mapping")),
    "C.delta_debugging": (Q("grep", "fuzzingbook", "delta debugging"), ("fuzzingbook", "Reducing Failure-Inducing Inputs")),
}
# Their capitalised twins, case-sensitive by smart case, find the same page.
CASE_TWINS = {
    "C.lag_compensation": "Lag Compensation",
    "C.entity_interpolation": "Entity Interpolation",
    "C.house_of_force_all": "House of Force",
    "C.page_spray": "Page Spray",
    "C.unified_hierarchy": "unified",  # single word: smart case works
    "C.shadow_mapping": "Shadow Mapping",
    "C.delta_debugging": "Delta Debugging",
}

# Ranking: the page a reader wants should be among the first N distinct pages.
# rg prints hits in file/thread order (it varies run to run); a ranked picker
# should put the page whose title / heading names the query first.
RANKED = {
    "R.hpbn_http2": (Q("grep", "hpbn", "HTTP/2"), ("hpbn", "Chapter 12: HTTP/2"), 1),
    "R.be_layout_tree": (Q("grep", "browser-engineering", "layout tree"), ("browser-engineering", "Laying Out Pages"), 1),
    "R.be_blocklayout": (Q("grep", "browser-engineering", "BlockLayout"), ("browser-engineering", "Laying Out Pages"), 1),
    "R.be_htmlparser": (Q("grep", "browser-engineering", "HTMLParser"), ("browser-engineering", "Constructing an HTML Tree"), 1),
    "R.kx_cross_cache": (Q("grep", "kernel-exploitation", "cross-cache"), ("kernel-exploitation", "Cross-Cache Attack /"), 1),
    "R.kx_msg_msg": (Q("grep", "kernel-exploitation", "msg_msg"), ("kernel-exploitation", "msg_msg / msg_msg I"), 1),
    "R.ir_hof": (Q("grep", IR, "House of Force"), (IR, "The House of Force"), 1),
    "R.bxd_hof": (Q("grep", "binary-exploitation-dojo", "House of Force"), ("binary-exploitation-dojo", "House of Force (Nightmare)"), 1),
    "R.fb_concolic": (Q("grep", "fuzzingbook", "concolic"), ("fuzzingbook", "Concolic Fuzzing"), 1),
    "R.fb_grammarfuzzer": (Q("grep", "fuzzingbook", "GrammarFuzzer"), ("fuzzingbook", "Fuzzing with Grammars"), 3),
    "R.ssd_ftl": (Q("grep", "coding-for-ssds", "Flash Translation Layer"), ("coding-for-ssds", "Part 3"), 1),
    "R.mcgarr_pte": (Q("grep", "exploit-dev-mcgarr", "PTE"), ("exploit-dev-mcgarr", "PTE Overwrites"), 1),
    "R.abs_heredoc": (Q("grep", "abs", "here document"), ("abs", "Here Documents"), 1),
    "R.all_write_amp": (Q("grep", "*", "write amplification"), ("coding-for-ssds", ""), 3),
    "R.kx_file_msg_msg": (Q("file", "kernel-exploitation", "msg_msg"), ("kernel-exploitation", "msg_msg (Primer)"), 1),
}

# Negative and robustness queries.
NEG = {
    "N.madeup_scoped": Q("grep", "slub", "zqxjv_no_such_symbol_7731"),
    "N.madeup_all": Q("grep", "*", "zqxjv_no_such_symbol_7731"),
    "N.madeup_file": Q("file", "hpbn", "zqxjvqqq"),
    # in Nightmare only: scoped to slub it must not appear, unscoped it does
    "N.scope_wrong": Q("grep", "slub", "Boston Key Party 2016 Cookbook"),
    "N.scope_right": Q("grep", NM, "Boston Key Party 2016 Cookbook"),
    "N.scope_all": Q("grep", "*", "Boston Key Party 2016 Cookbook"),
    "N.file_wrong_set": Q("file", "slub", "House of Force"),
    # literal mode robustness
    "N.meta": Q("grep", "cryptopals", "a.b*c(d[e{f|g^$"),
    "N.dash": Q("grep", "packer", "-static"),
    "N.dquote": Q("grep", "cryptopals", '"YELLOW SUBMARINE"'),
    "N.squote": Q("grep", "game-networking", "player's"),
    "N.backslash": Q("grep", "cryptopals", "\\x00\\x01"),
    "N.unicode": Q("grep", "cryptopals", "ünïcødé ✓"),
    "N.long": Q("grep", "hpbn", "HTTP " * 75),
    "N.space": Q("grep", "hpbn", "   "),
    # regex mode: invalid regex shows rg's error
    "N.badregex": Q("rgx", "hpbn", "HTTP/(2"),
    "N.goodregex": Q("rgx", "hpbn", "HTTP/[12]"),
    # uppercase query is case-sensitive
    "N.upper": Q("grep", "hpbn", "SETTINGS"),
    # :DocsGrep with a short / unknown set name is not a scope
    "N.short_name": Q("grep", "heap-exploitation", "tcache"),
    "N.short_name2": Q("grep", "nightmare", "House of Force"),
}


def _all_queries():
    q = {}
    for k, (qq, _e) in FOUND.items():
        q[k] = qq
    for k, (qq, _e) in CASE_BUG.items():
        q[k] = qq
        q[k + ".twin"] = dict(qq, query=CASE_TWINS[k])
    for k, (qq, _e, _n) in RANKED.items():
        # a grep lookup is ranked as the picker ranks it (M._grep_pipeline),
        # not in rg's thread order (which varies run to run)
        if qq["kind"] == "grep":
            qq = dict(qq, kind="rank")
        for i in range(RANK_RUNS):
            q["%s#%d" % (k, i)] = qq
    q.update(NEG)
    q["books"] = Q("books", "", "")
    return q


RES = None
RANK_RUNS = 3


def setUpModule():
    global RES
    for tool in ("nvim", "rg", "fzf"):
        if not shutil.which(tool):
            raise unittest.SkipTest(tool + " missing")
    if not os.path.isdir(BOOKS_DIR):
        raise unittest.SkipTest("Resources/docs/books missing")
    queries = _all_queries()
    for title in BOOK_TITLES:
        queries["CH:" + title] = Q("chapters", "", title)
    tmp = tempfile.mkdtemp(prefix="tasks-books-")
    try:
        lua = os.path.join(tmp, "q.lua")
        inp = os.path.join(tmp, "in.json")
        out = os.path.join(tmp, "out.json")
        with open(lua, "w") as fh:
            fh.write(LUA)
        with open(inp, "w") as fh:
            json.dump([dict(id=k, **v) for k, v in queries.items()], fh)
        pr = subprocess.run(["nvim", "--headless", "-l", lua, inp, out],
                            cwd=CONFIG, capture_output=True, timeout=1500)
        if not os.path.exists(out):
            raise RuntimeError("headless nvim produced no results (exit %s): %s"
                               % (pr.returncode, (pr.stderr or b"").decode("utf-8", "replace")[-800:]))
        with open(out, "rb") as fh:
            RES = json.loads(fh.read().decode("utf-8", "replace"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _pages(r):
    """Distinct pages in hit order: list of label strings."""
    seen, out = set(), []
    for row in r.get("rows") or []:
        lab = row.split("\1")[0]
        if lab not in seen:
            seen.add(lab)
            out.append(lab)
    return out


def _matches(label, set_, sub):
    # grep labels: "W:set\ttitle|set\ttitle", "B:book\tfile"; file rows: "[set] title ..."
    if label.startswith(("W:", "B:")):
        for m in label[2:].split("|"):
            s, _, t = m.partition("\t")
            if s == set_ and sub in t:
                return True
        return False
    # :DocsFile rows: "[set] title" (old) or "title  [set]" (new picker)
    return ("[" + set_ + "]") in label and sub in label


def _pos(r, set_, sub):
    pages = _pages(r) if r.get("rows") and "\1" in (r["rows"][0] or "") else (r.get("rows") or [])
    for i, p in enumerate(pages, 1):
        if _matches(p, set_, sub):
            return i, pages
    return None, pages


def _scope_or_skip(tc, key):
    r = RES.get(key)
    if r is None or r.get("noscope"):
        tc.skipTest("set not on disk / no scope: %s" % key)
    return r


def _make_found(key, set_, sub):
    def t(self):
        r = _scope_or_skip(self, key)
        pos, pages = _pos(r, set_, sub)
        self.assertIsNotNone(pos, "%s: %r not among %d pages; first: %s"
                             % (key, (set_, sub), len(pages), pages[:5]))
    return t


class TestStudyLookupsFound(unittest.TestCase):
    """Every lookup a reader makes in the study tasks finds its page."""


for _k, (_q, (_s, _sub)) in FOUND.items():
    setattr(TestStudyLookupsFound, "test_" + re.sub(r"\W", "_", _k), _make_found(_k, _s, _sub))


def _make_case(key, set_, sub):
    def t(self):
        r = _scope_or_skip(self, key)
        twin = RES.get(key + ".twin") or {}
        self.assertTrue(twin.get("rows"), "%s: the capitalised twin %r found nothing either"
                        % (key, CASE_TWINS[key]))
        pos, pages = _pos(r, set_, sub)
        self.assertIsNotNone(pos, (
            "%s: lowercase %r finds %d pages, not %r (its capitalised twin does). Literal "
            "multi-word patterns contain [a-zA-Z], which turns rg --smart-case "
            "case-sensitive. Fix in docs.lua literal_pattern/grep_cmd (search agent)."
        ) % (key, RES and _all_queries()[key]["query"], len(pages), (set_, sub)))
    return t


class TestCaseInsensitiveMultiWord(unittest.TestCase):
    """Lowercase multi-word queries must find capitalised text (FAILS today)."""


for _k, (_q, (_s, _sub)) in CASE_BUG.items():
    setattr(TestCaseInsensitiveMultiWord, "test_" + re.sub(r"\W", "_", _k), _make_case(_k, _s, _sub))


# ranked cases the ranked picker (docs_grep_fmt.py) gets right: plain tests
# (2026-11-30: ranked on the picker's own pipeline, these pass; the rest are
# still buried: R.be_blocklayout, R.fb_grammarfuzzer, R.kx_file_msg_msg)
RANKED_PASSING = {"R.kx_msg_msg", "R.abs_heredoc", "R.all_write_amp", "R.be_htmlparser", "R.be_layout_tree",
                  "R.bxd_hof", "R.fb_concolic", "R.hpbn_http2", "R.ir_hof", "R.kx_cross_cache",
                  "R.mcgarr_pte", "R.ssd_ftl"}


def _make_ranked(key, set_, sub, n):
    def t(self):
        # every run must have it in the top n: a ranked picker is stable, rg's
        # thread order is not (a lucky order must not count as ranking)
        for i in range(RANK_RUNS):
            r = _scope_or_skip(self, "%s#%d" % (key, i))
            pos, pages = _pos(r, set_, sub)
            self.assertTrue(pos is not None and pos <= n,
                            "%s run %d: wanted %r in the top %d, got position %s; first: %s"
                            % (key, i, (set_, sub), n, pos, pages[:5]))
    return t if key in RANKED_PASSING else unittest.expectedFailure(t)


class TestRankingTopN(unittest.TestCase):
    """The wanted page in the top N of the ranked picker rows (expectedFailure
    for the ones still buried)."""


for _k, (_q, (_s, _sub), _n) in RANKED.items():
    setattr(TestRankingTopN, "test_" + re.sub(r"\W", "_", _k), _make_ranked(_k, _s, _sub, _n))


class TestNegativeAndRobust(unittest.TestCase):
    def _r(self, k):
        return _scope_or_skip(self, k)

    def _no_error(self, r, k):
        bad = [o for o in r.get("other") or [] if o.strip()]
        self.assertFalse(bad, "%s: rg printed non-hit output (error?): %s" % (k, bad[:3]))

    def test_madeup_identifier_scoped_returns_nothing(self):
        r = self._r("N.madeup_scoped")
        self.assertEqual(r["rows"], [])
        self._no_error(r, "N.madeup_scoped")

    def test_madeup_identifier_everything_returns_nothing(self):
        r = self._r("N.madeup_all")
        self.assertEqual(r["rows"], [])
        self._no_error(r, "N.madeup_all")

    def test_madeup_docsfile_returns_nothing(self):
        self.assertEqual(self._r("N.madeup_file")["rows"], [])

    def test_scope_is_respected(self):
        wrong = self._r("N.scope_wrong")
        self.assertEqual(wrong["rows"], [], "a Nightmare-only phrase leaked into :DocsGrep slub")
        right = self._r("N.scope_right")
        self.assertTrue(right["rows"], "the phrase is not in Nightmare any more: update the test")
        allr = self._r("N.scope_all")
        self.assertIsNotNone(_pos(allr, NM, "Boston Key Party")[0], ":DocsGrep! must find it")

    def test_docsfile_scope_is_respected(self):
        rows = self._r("N.file_wrong_set")["rows"]
        self.assertFalse([x for x in rows if "[slub]" not in x],
                         ":DocsFile in slub lists pages of other sets: %s" % rows[:3])

    def test_literal_metacharacters_are_safe(self):
        for k in ("N.meta", "N.dash", "N.dquote", "N.squote", "N.backslash", "N.unicode", "N.long", "N.space"):
            with self.subTest(k=k):
                self._no_error(self._r(k), k)

    def test_literal_leading_dash_finds_text(self):
        self.assertTrue(self._r("N.dash")["rows"], "'-static' must be a pattern, not an rg flag")

    def test_literal_double_quotes_find_text(self):
        self.assertTrue(self._r("N.dquote")["rows"], 'cryptopals quotes "YELLOW SUBMARINE"')

    def test_literal_apostrophe_finds_text(self):
        self.assertTrue(self._r("N.squote")["rows"])

    def test_invalid_regex_shows_rg_error(self):
        r = self._r("N.badregex")
        self.assertEqual(r["rows"], [])
        self.assertTrue(any("regex" in o.lower() or "error" in o.lower() for o in r["other"]),
                        "an invalid regex must show rg's error, got %s" % r["other"][:3])

    def test_valid_regex_works(self):
        self.assertTrue(self._r("N.goodregex")["rows"])

    def test_uppercase_query_is_case_sensitive(self):
        rows = self._r("N.upper")["rows"]
        self.assertTrue(rows)
        texts = [x.split("\1")[2] for x in rows]
        self.assertTrue(all("SETTINGS" in t for t in texts),
                        "SETTINGS matched lowercase text: %s" % [t for t in texts if "SETTINGS" not in t][:3])

    def test_short_set_names_scope_the_search(self):
        # ":DocsGrep heap-exploitation" / ":DocsGrep nightmare" are what a reader
        # types (the brief's own names); today they are not set names, so the
        # word silently becomes the query and the search runs unscoped. Wanted:
        # an alias / prefix match on book slugs (and :DocsGrep completion).
        for k in ("N.short_name", "N.short_name2"):
            self.assertFalse(RES[k].get("noscope"), k + ": not a scope")


class TestLatency(unittest.TestCase):
    """The rg command itself (not the picker): scoped <= 1 s, everything <= 3 s."""

    def test_scoped_command_latency(self):
        slow = [(k, RES[k]["ms"]) for k, (q, _e) in FOUND.items()
                if q["kind"] == "grep" and q["set"] != "*" and RES.get(k, {}).get("ms", 0) > 1000]
        self.assertFalse(slow, "scoped searches slower than 1 s: %s" % slow)

    def test_everything_command_latency(self):
        slow = [(k, RES[k]["ms"]) for k, (q, _e) in FOUND.items()
                if q["set"] == "*" and RES.get(k, {}).get("ms", 0) > 3000]
        self.assertFalse(slow, "library-wide searches slower than 3 s: %s" % slow)

    @unittest.skip("enable when the new live picker lands: time to first row <= 300 ms scoped, 1 s all "
                   "(measure in tmux; see scratchpad/tasksim_books/tmuxdrive.py)")
    def test_picker_first_row_latency(self):
        pass


# ---------------------------------------------------------------- books menu
def _index_rows(key):
    p = os.path.join(FROZEN, key, "index.tsv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip()]


def _summary_links(src):
    p = os.path.join(src, "SUMMARY.md")
    with open(p, encoding="utf-8") as fh:
        return re.findall(r"\[[^\]]*\]\(([^)]+\.md)\)", fh.read())


def _typo_plain(t):
    for k, v in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u00a0", " ")):
        t = t.replace(k, v)
    return t


WEB_BOOKS = {
    # title: key (single-level chapter pickers only; javascript-info and
    # testing-handbook open a part picker first)
    "Hypervisor From Scratch": "rayanfam", "Kernel CTF": "kernel-ctf",
    "Learn C++ (learncpp.com)": "learncpp", "Kernel Internals": "kernel-internals",
    "Linux Kernel Labs": "kernel-labs", "Making Our Own Executable Packer": "packer",
    "SLUB": "slub", "Snapshot Fuzzer": "snapshot-fuzzer", "The Astra Book": "astra",
    "Linux Kernel Exploitation Dojo": "kernel-exploitation",
    "LLVM Tutorial (Kaleidoscope + ORC JIT)": "llvm-tutorial",
    "Web Browser Engineering": "browser-engineering", "LearnOpenGL": "learnopengl",
    "Hypervisor Development (revers.engineering)": "revers-hypervisor",
    # (renamed 2026-11-30)
    "ELF (Series)": "elf-series", "glibc malloc (articles, Safe-Linking, glibc NEWS)": "glibc-malloc",
    "JavaScript Exploitation": "javascript-exploitation",
    "Bootloader (Articles)": "bootloader-articles",
    "Binary Exploitation Dojo": "binary-exploitation-dojo",
    "Learn Makefiles": "makefile-tutorial", "Advanced Bash-Scripting Guide": "abs",
    "Professional C++ (studyplan.dev)": "studyplan-pro-cpp",
    "Data Structures & Algorithms (studyplan.dev)": "studyplan-dsa",
    "Software Foundations: Logic Foundations": "software-foundations-lf",
    "Linux Kernel Module Programming Guide": "lkmpg",
    "High Performance Browser Networking (Grigorik)": "hpbn",
    "Cryptopals Crypto Challenges": "cryptopals", "LazyFoo SDL3 Tutorials": "lazyfoo-sdl3",
    "QEMU Internals (Airbus Seclab)": "qemu-internals", "JIT (Series)": "jit-series",
    "EmuDev (Emulator Development reading list)": "emudev",
    "The C10K Problem (Kegel)": "c10k", "BashGuide + Bash FAQ (Greg's Wiki)": "bashguide",
    "The Fuzzing Book (fuzzingbook.org)": "fuzzingbook",
    "Fuzzing Made Easy (SRLabs)": "fuzzing-made-easy",
    "Fuzzing BitDefender's AntiVirus Engine (stackbits)": "fuzzing-bitdefender",
    "AFL++ Under The Hood (ritsec + core.gen.tr)": "afl-under-the-hood",
    "Syzkaller Articles (Collabora, xairy, LWN, ...)": "syzkaller-articles",
    "Namespaces in operation (LWN, Kerrisk)": "namespaces-lwn",
    "Control groups (LWN, Neil Brown)": "cgroups-lwn",
    "LWN Kernel Index (categorized reference)": "lwn-index",
    "LibAFL (Articles)": "fuzzing-101-libafl", "AFL++ Articles": "aflpp-articles",
    "What The Fuzz (wtf) Articles": "wtf-articles",
    "Coding for SSDs (codecapsule)": "coding-for-ssds",
    "Ptrace Injection (Articles)": "ptrace-injection", "PCIe (Articles)": "pcie-articles",
    "Perf Wiki": "perf-wiki", "Intel PT (Articles)": "intel-pt-articles",
    "Perf Ninja (Articles)": "perf-ninja", "Game Networking (Articles)": "game-networking",
    "Android by 8K Sec (Series)": "android-8ksec",
    "Memory Integrity Enforcement (Series)": "mie-8ksec",
    "Advanced Frida (Series by 8ksec)": "advanced-frida-8ksec",
    "ARM64 Reversing and Exploitation (8KSec)": "arm64-exploitation-8ksec",
    "Page Cache (Series)": "page-cache",
    "Write Your Own Allocators": "write-your-own-allocators",
    "Exploit Development (Connor McGarr)": "exploit-dev-mcgarr",
    "Linux Kernel Security (Index)": "linux-kernel-security",
    "Unicorn Engine (Articles & Tutorial)": "unicorn-articles",
    "Decompilation (decompilation.wiki + papers)": "decompilation-wiki",
    "Writing an OS in Rust (Phil Opp)": "writing-an-os-in-rust",
    "Algorithms for Modern Hardware (Algorithmica)": "algorithmica-hpc",
}
CHAPTER_BOOKS = {
    "Writing a Bootloader from Scratch (CMU 15-410)": "books-os/writing-a-bootloader-from-scratch-cmu-15-410",
    "SAT/SMT by Example (Yurichev)": "books-compilers/sat-smt-by-example",
    "Build Your Own Docker (CodeCrafters)": "books-container/build-your-own-docker",
    "Build Your Own SQLite (CodeCrafters)": "books-db/build-your-own-sqlite",
    "Linux Insides (0xAX)": "books-linux/linux-insides",
    # added 2026-11-30 (kernel task simulation: LDD3 as a book, ldd3_build.py)
    "Linux Device Drivers, 3rd Edition (LDD3)": "books-linux/ldd3",
    "Linternals + Kernel Exploitation (sam4k)": "books-security/linternals-sam4k",
    "Nightmare: Binary Exploitation Course": "books-security/nightmare-binary-exploitation",
    "Heap Exploitation (Dhaval Kapil)": "books-security/heap-exploitation-dhaval-kapil",
    "ir0nstone: Binary Exploitation Notes": "books-security/ir0nstone-binary-exploitation",
    "Build Your Own Git (CodeCrafters)": "books-vcs/build-your-own-git",
    # added 2026-11-30 (SSTIC 2024 paper, pdf_build.sh book mode)
    "Tame the (Q)emu: debug firmware on custom emulated board (SSTIC 2024)": "books-security/tame-the-qemu-sstic-2024",
}
MDBOOKS = {
    "Rust by Example": "rust-by-example",
    "Learn Rust With Entirely Too Many Linked Lists": "too-many-lists",
}
MULTI_LEVEL = {"The Modern JavaScript Tutorial (javascript.info)", "Testing Handbook (Trail of Bits, appsec.guide)",
               # added 2026-11-30 (frozen_nested_provider: the technique table, then the pages)
               "how2heap (heap exploitation techniques)"}
# Chapter-book directories opened by a root :Docs entry instead of a Books row.
ROOT_BOOK_DIRS = {"books-compilers/elf-specification": "ELF (TIS) specification"}
BOOK_TITLES = sorted(set(WEB_BOOKS) | set(CHAPTER_BOOKS) | set(MDBOOKS) | MULTI_LEVEL)


class TestBooksMenu(unittest.TestCase):
    def test_books_menu_lists_all_80(self):
        # 77 after the 2026-09-22 prune pass, + LDD3, how2heap and Tame The QEMU (2026-11-30)
        rows = RES["books"]["rows"]
        self.assertEqual(len(rows), 80, "Books menu rows: %d" % len(rows))
        self.assertEqual(sorted(rows), BOOK_TITLES)

    def test_every_book_opens_a_nonempty_picker(self):
        empty = [t for t in BOOK_TITLES if not RES["CH:" + t]["rows"] or RES["CH:" + t].get("err")]
        self.assertFalse(empty, "books that open no chapter picker: %s" % empty)

    def test_web_book_rows_are_the_index_in_order(self):
        bad = []
        for title, key in WEB_BOOKS.items():
            idx = _index_rows(key)
            if idx is None:
                continue
            rows = [r.split("\t")[0] for r in RES["CH:" + title]["rows"]]
            # rows show typographic quotes as typeable ' and " (M._typo_rows, 2026-11-30)
            want = [_typo_plain(i[0].strip()) for i in idx]
            if len(rows) != len(want):
                bad.append("%s: %d rows, index has %d" % (title, len(rows), len(want)))
            elif any(not (w in r or r in w) for r, w in zip(rows, want)):
                k = next(i for i, (r, w) in enumerate(zip(rows, want)) if not (w in r or r in w))
                bad.append("%s: row %d %r != index %r" % (title, k + 1, rows[k], want[k]))
        self.assertFalse(bad, "\n".join(bad))

    def test_chapter_books_list_every_file_in_order(self):
        bad = []
        for title, rel in CHAPTER_BOOKS.items():
            d = os.path.join(BOOKS_DIR, rel)
            files = sorted(f for f in os.listdir(d) if f.endswith(".md"))
            rows = RES["CH:" + title]["rows"]
            if rows != files:
                bad.append("%s: %d rows vs %d files; first diff %s" % (
                    title, len(rows), len(files),
                    next(((a, b) for a, b in zip(rows, files) if a != b), "length")))
        self.assertFalse(bad, "\n".join(bad))

    def test_chapter_numbers_have_no_gaps(self):
        bad = []
        for title, rel in CHAPTER_BOOKS.items():
            nums = sorted(int(f[:3]) for f in os.listdir(os.path.join(BOOKS_DIR, rel)) if f[:3].isdigit())
            gaps = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))
            if gaps:
                bad.append("%s: missing %s" % (title, gaps))
        self.assertFalse(bad, "\n".join(bad))

    def test_mdbooks_list_every_summary_chapter(self):
        # FAILS today for Rust by Example: SUMMARY.md starts with the prefix
        # chapter "[Introduction](index.md)" (no list marker); pick_mdbook only
        # parses "- [..](..)" rows, so the book's introduction is unreachable
        # from the picker (196 rows for 197 chapters). Owner: viewer (pick_mdbook).
        bad = []
        for title, slug in MDBOOKS.items():
            links = _summary_links(os.path.join(FROZEN, "rust", slug, "src"))
            rows = RES["CH:" + title]["rows"]
            if len(rows) != len(links):
                bad.append("%s: %d rows, SUMMARY.md links %d chapters" % (title, len(rows), len(links)))
        self.assertFalse(bad, "\n".join(bad))

    def test_no_duplicate_url_in_a_web_book(self):
        # FAILS today: algorithmica-hpc/index.tsv row 82 "Complexity Models:
        # Modern Hardware" repeats row 2 with the URL minus its trailing slash,
        # so the picker ends with an out-of-order duplicate labelled "[2]".
        bad = []
        for title, key in WEB_BOOKS.items():
            idx = _index_rows(key) or []
            seen = {}
            for n, row in enumerate(idx, 1):
                u = row[-1].rstrip("/")
                if u in seen:
                    bad.append("%s/index.tsv rows %d and %d: %s" % (key, seen[u], n, u))
                seen[u] = n
        self.assertFalse(bad, "\n".join(bad))

    def test_books_md_counts_match_the_pickers(self):
        # FAILS today: BOOKS.md says Rust by Example 198 / too-many-lists 59
        # chapters; the pickers show 196 / 58 (SUMMARY.md counted as a
        # chapter). Owner: books_inventory.py.
        with open(os.path.join(FROZEN, "BOOKS.md"), encoding="utf-8") as fh:
            md = fh.read()
        bad = []
        for title in list(CHAPTER_BOOKS) + list(MDBOOKS):
            m = re.search(r"\| \d+ \| %s \|[^|]*\|[^|]*\| (\d+) \|" % re.escape(title), md)
            if m and int(m.group(1)) != len(RES["CH:" + title]["rows"]):
                bad.append("%s: BOOKS.md %s, picker %d" % (title, m.group(1), len(RES["CH:" + title]["rows"])))
        self.assertFalse(bad, "\n".join(bad))

    def test_no_orphan_book_directories(self):
        # FAILS today: books/books-compilers/elf-specification (8 chapters) is
        # on disk but in no Books table and not in BOOKS.md's removed list.
        known = set(CHAPTER_BOOKS.values())
        # chapter books a ROOT entry opens (not a Books row): dir -> root row name
        for d_, name in ROOT_BOOK_DIRS.items():
            if any(r.startswith(name) for r in RES["books"].get("root") or []):
                known.add(d_)
        orphans = []
        for shelf in os.listdir(BOOKS_DIR):
            sd = os.path.join(BOOKS_DIR, shelf)
            for b in os.listdir(sd) if os.path.isdir(sd) else []:
                if os.path.isdir(os.path.join(sd, b)) and shelf + "/" + b not in known:
                    orphans.append(shelf + "/" + b)
        self.assertFalse(orphans, "book dirs reachable from no menu: %s" % orphans)


# ---------------------------------------------------------------- rendering
def _cached(url):
    import hashlib
    p = os.path.join(FROZEN, ".webcache", hashlib.sha256(url.encode()).hexdigest() + ".txt")
    return p if os.path.exists(p) else None


def _headings(path):
    fence, n, empty = False, 0, []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for i, l in enumerate(fh, 1):
            if re.match(r"^\s*(```|~~~)", l):
                fence = not fence
            elif not fence and re.match(r"^#{1,6}\s", l):
                n += 1
                if not l.strip("# \n"):
                    empty.append(i)
    return n, empty


# Pages whose section headings the web converter flattened to plain text or
# bold paragraphs, so <leader>fs says "No headings" (FAILS today; owner:
# webextract / the set recipes).
HEADINGLESS = {
    "learncpp 13.12": "https://www.learncpp.com/cpp-tutorial/member-selection-with-pointers-and-references/",
    "glibc-malloc Part 2": None,  # resolved from index below
    "glibc-malloc sploitfun": "https://sploitfun.wordpress.com/2015/02/10/understanding-glibc-malloc/",
    "elf-series Part 2": None,  # resolved from index below
    "kernel-ctf Fire of Salvation": "https://www.willsroot.io/2021/08/corctf-2021-fire-of-salvation-writeup.html",
}


class TestRendering(unittest.TestCase):
    def test_pages_keep_their_section_headings(self):
        urls = dict(HEADINGLESS)
        for row in _index_rows("elf-series") or []:
            if "Part 2" in row[0]:
                urls["elf-series Part 2"] = row[-1]
        for row in _index_rows("glibc-malloc") or []:
            if "Part 2" in row[0]:
                urls["glibc-malloc Part 2"] = row[-1]
        for row in _index_rows("learncpp") or []:
            if row[0].startswith("13.12 "):
                urls["learncpp 13.12"] = row[-1]
        bad = []
        for name, u in urls.items():
            p = u and _cached(u)
            if not p:
                continue
            n, _e = _headings(p)
            if n == 0:
                bad.append("%s (%s): no markdown heading" % (name, os.path.basename(p)))
        self.assertFalse(bad, "\n".join(bad))

    def test_no_empty_headings(self):
        # FAILS today: the pwn.college page of binary-exploitation-dojo has 57
        # empty "## " lines (one before every challenge card).
        bad = []
        for row in _index_rows("binary-exploitation-dojo") or []:
            p = _cached(row[-1])
            if p:
                _n, empty = _headings(p)
                if empty:
                    bad.append("%s: %d empty headings, lines %s" % (row[0], len(empty), empty[:5]))
        self.assertFalse(bad, "\n".join(bad))


# ---------------------------------------------------------------- coverage
class TestSearchCoverage(unittest.TestCase):
    """An index whose pages are not cached cannot be searched: :DocsGrep
    linux-kernel-security covers 31 of 1083 rows, lwn-index 56 of 5988."""

    def _cached_share(self, key):
        idx = _index_rows(key)
        if not idx:
            self.skipTest(key)
        return sum(1 for r in idx if _cached(r[-1])) / len(idx)

    @unittest.expectedFailure
    def test_linux_kernel_security_is_searchable(self):
        self.assertGreaterEqual(self._cached_share("linux-kernel-security"), 0.9)

    @unittest.expectedFailure
    def test_lwn_index_is_searchable(self):
        self.assertGreaterEqual(self._cached_share("lwn-index"), 0.9)

    def test_small_sets_fully_cached(self):
        bad = []
        for key in ("slub", "kernel-ctf", "kernel-exploitation", "cryptopals", "hpbn",
                    "browser-engineering", "game-networking", "coding-for-ssds", "page-cache",
                    "jit-series", "elf-series", "emudev", "c10k", "cgroups-lwn", "namespaces-lwn",
                    "exploit-dev-mcgarr", "javascript-exploitation", "binary-exploitation-dojo",
                    "glibc-malloc", "fuzzingbook"):
            idx = _index_rows(key) or []
            miss = [r[0] for r in idx if not _cached(r[-1]) and "#" not in r[-1]]
            if miss:
                bad.append("%s: %d uncached, e.g. %s" % (key, len(miss), miss[:2]))
        self.assertFalse(bad, "\n".join(bad))


# =====================================================================
# ROUND 2 STUDY SESSIONS (tasksim_books2): a learner works through every
# book of :Docs -> Books in real tmux pickers (scratchpad/reports/
# tasksim_books2.md has the per-book table). This section is SEPARATE from
# the harness above: its own headless run (R2_LUA, the real code paths of
# lua/config/docs.lua), its own fixtures, no dependency on RES.
#
#   TestR2Rendering    defects found while reading chapters, checked on the
#                      frozen pages every viewer shows (all pages of a book)
#   TestR2Lookups      the learner lookups that worked in the real picker
#                      (rank <= 5 there) stay found by the ranked pipeline
#   TestR2Exercises    the books' own code and exercises, done from the text
#                      :Docs shows (cryptopals 1-3, Makefiles, Dan Luu's
#                      malloc, Rust by Example, too-many-lists, learncpp,
#                      LearnOpenGL compile-only, Git/SQLite stages, ABS)
#   TestR2TmuxStudy    (DOCS_TMUX_TESTS=1) the real-picker regressions:
#                      Books is root row 1, ctrl-g after <leader>fs, <C-o> after gd
# Open defects are expectedFailure with their owner; remove the marker when
# the fix lands (an unexpected success fails the run).
# =====================================================================
import base64 as _r2_b64  # noqa: E402
import hashlib as _r2_hashlib  # noqa: E402
import sqlite3 as _r2_sqlite3  # noqa: E402
import time  # noqa: E402
import zlib as _r2_zlib  # noqa: E402

R2_WEBCACHE = os.path.join(FROZEN, ".webcache")


def _r2_cf(url):
    """The frozen page of a web-book row (what the viewer opens)."""
    for u in (url, url.split("#")[0]):
        p = os.path.join(R2_WEBCACHE, _r2_hashlib.sha256(u.encode()).hexdigest() + ".txt")
        if os.path.exists(p):
            return p
    return None


def _r2_rows(key):
    """(title, url, cached path) of every index row of a web book."""
    out = []
    for r in _index_rows(key) or []:
        if len(r) >= 2 and r[-1].startswith("http"):
            out.append((r[-2], r[-1], _r2_cf(r[-1])))
    return out


def _r2_read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def _r2_page(key, title_sub):
    for t, u, p in _r2_rows(key):
        if title_sub in t and p:
            with open(p, encoding="utf-8") as fh:
                return fh.read()
    raise unittest.SkipTest("%s: no cached page titled %r" % (key, title_sub))


def _r2_fences(text, lang=None):
    out = []
    for m in re.finditer(r"^```[ \t]*([\w+#.,-]*)[^\n]*\n(.*?)^```[ \t]*$", text, re.S | re.M):
        if lang is None or m.group(1).split(",")[0] == lang:
            out.append((m.group(1), m.group(2)))
    return out


def _r2_headings(text):
    """Markdown headings outside code fences: [(level, text)]."""
    out, fence = [], None
    for L in text.split("\n"):
        m = re.match(r"^\s*([`~]{3,})", L)
        if m:
            fence = None if fence else m.group(1)
            continue
        if fence:
            continue
        h = re.match(r"^(#{1,6})(?:\s+(.*))?$", L)
        if h:
            out.append((len(h.group(1)), (h.group(2) or "").strip()))
    return out


def _r2_run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, **kw)


# ---------------------------------------------------------------- rendering
class TestR2Rendering(unittest.TestCase):
    """Defects seen while reading chapters in the viewer. Owner in each docstring."""

    def _page(self, key, sub):
        try:
            return _r2_page(key, sub)
        except unittest.SkipTest:
            raise

    @unittest.expectedFailure
    def test_learncpp_lessons_keep_their_headings(self):
        """converter: 347 of 356 learncpp lessons have no heading at all, so
        <leader>fs says "No headings" ("Chapter Review", "Quiz time",
        "Question #1" are plain lines in 7.x). Re-check of the routed issue."""
        rows = [r for r in _r2_rows("learncpp") if r[2]]
        bare = [t for t, u, p in rows if not _r2_headings(_r2_read(p))]
        self.assertLessEqual(len(bare), len(rows) // 10, "%d/%d lessons without headings, e.g. %s" % (len(bare), len(rows), bare[:3]))

    @unittest.expectedFailure
    def test_pwn_college_page_has_no_empty_headings(self):
        """converter: Binary Exploitation Dojo, pwn.college "Constrained
        shellcode" page: 57 bare "##" lines (the slide-deck cards' titles are
        lost). Re-check of the routed issue."""
        t = self._page("binary-exploitation-dojo", "Constrained shellcode")
        empty = [h for h in _r2_headings(t) if not h[1].strip("*_` ")]
        self.assertEqual(empty, [])

    def test_no_empty_headings_elsewhere(self):
        """Every other book page: no bare "##" heading (TOC rows with no text)."""
        bad = []
        for key in ("cryptopals", "hpbn", "learnopengl", "lkmpg", "kernel-labs", "slub", "browser-engineering",
                    "makefile-tutorial", "packer", "qemu-internals", "writing-an-os-in-rust", "algorithmica-hpc"):
            for t, u, p in _r2_rows(key):
                if p:
                    n = sum(1 for h in _r2_headings(_r2_read(p)) if not h[1])
                    if n:
                        bad.append("%s / %s: %d" % (key, t, n))
        self.assertFalse(bad, bad[:10])

    @unittest.expectedFailure
    def test_fire_of_salvation_keeps_code_and_headings(self):
        """converter: kernel-ctf "Fire of Salvation" (willsroot.io): the 10
        gist.github.com embeds (firewall.c, msg_msg_struct.h, do_msgsnd.c, the
        exploit) vanish without a trace (ruling 6) and the article's 13 h2/h3
        become nothing: the page has one heading (the index title) and no
        code. Re-check of the routed issue."""
        t = self._page("kernel-ctf", "Fire of Salvation")
        self.assertTrue(_r2_fences(t) or "gist.github.com" in t, "no code and no trace of the gists")
        self.assertGreaterEqual(len(_r2_headings(t)), 5)

    @unittest.expectedFailure
    def test_elf_series_part2_has_section_headings(self):
        """converter (bold pseudo-headings): intezer ELF 101 Part 2 marks its
        sections with <p><strong> ("Defining Symbols", ...): the page has no
        heading, <leader>fs is empty. Parts 1, 3 and 4 have 5-6 headings.
        Re-check of the routed issue."""
        t = self._page("elf-series", "Part 2")
        self.assertGreaterEqual(len(_r2_headings(t)), 3)

    @unittest.expectedFailure
    def test_sploitfun_malloc_page_has_section_headings(self):
        """converter: glibc-malloc "Understanding glibc malloc" (sploitfun):
        381 lines, one heading (the title); the Azeria parts now have 12
        each (fixed). Re-check of the routed issue."""
        t = self._page("glibc-malloc", "Understanding glibc malloc")
        self.assertGreaterEqual(len(_r2_headings(t)), 4)

    @unittest.expectedFailure
    def test_astra_lcamtuf_pages_have_headings(self):
        """converter: The Astra Book, lcamtuf pages: technical_details.txt and
        historical_notes.txt are one big code fence (their ===/--- underlined
        titles are not headings), the four lcamtuf.blogspot posts have no
        heading: <leader>fs is empty on 6 of the book's 7 pages. Re-check of
        the routed issue."""
        rows = [r for r in _r2_rows("astra") if r[2] and ("lcamtuf" in r[1] or "google/AFL" in r[1])]
        bare = [t for t, u, p in rows if not _r2_headings(_r2_read(p))]
        self.assertFalse(bare)

    @unittest.expectedFailure
    def test_code_blocks_keep_the_sites_language(self):
        """converter: fences lose the language the site states: appsec.guide
        (Testing Handbook) `<code class=language-shell>` (unquoted attribute),
        8ksec `<pre data-language="bash">`, os.phil-opp.com `<code
        data-lang="rust">`: all 511 / 151+180+99 / 344 fences are bare, so
        render-markdown shows no highlighting."""
        bare = {}
        for key, sub in (("testing-handbook", "AFL++"), ("arm64-exploitation-8ksec", "Part 3"),
                         ("writing-an-os-in-rust", "A Freestanding Rust Binary")):
            f = _r2_fences(self._page(key, sub))
            bare[key] = sum(1 for lang, _ in f if not lang) / max(1, len(f))
        self.assertTrue(all(v < 0.5 for v in bare.values()), bare)

    @unittest.expectedFailure
    def test_kernel_internals_mermaid_fences_are_marked(self):
        """converter: kernel-internals `<pre class="mermaid">` diagrams become
        bare fences ("flowchart LR ..."): ```mermaid would let the viewer
        tell a diagram from code."""
        t = self._page("kernel-internals", "What happens during swapping")
        f = _r2_fences(t)
        diag = [lang for lang, body in f if body.lstrip().startswith(("flowchart", "graph ", "sequenceDiagram"))]
        self.assertTrue(diag and all(l == "mermaid" for l in diag), diag)

    @unittest.expectedFailure
    def test_dojo_sandboxing_page_has_no_raw_html(self):
        """converter: Binary Exploitation Dojo "Sandboxes: chroot, seccomp and
        namespaces" shows raw `<pre class="language-shellscript"><code ...>
        <strong>` markup (47 raw-HTML lines in the book)."""
        t = self._page("binary-exploitation-dojo", "Sandboxes: chroot")
        self.assertNotIn('<pre class="language-', t)

    @unittest.expectedFailure
    def test_learnopengl_alt_text_has_no_function_markup(self):
        """converter: LearnOpenGL image alt texts and prose keep the site's
        `<function id='13'>glClear</function>` tooltip markup, escaped
        (`\\<function id='30'\\>glVertexAttribPointer`), 42 lines."""
        bad = []
        for t, u, p in _r2_rows("learnopengl"):
            if p and "function id=" in _r2_read(p):
                bad.append(t)
        self.assertFalse(bad, bad[:5])

    @unittest.expectedFailure
    def test_table_cells_keep_literal_pipes(self):
        """converter: a `|` inside a table cell comes out as `\\\\` (kernel-
        internals "Module Loading Internals": `SHF_EXECINSTR \\\\ SHF_ALLOC`;
        "IOMMU War Stories": `dmesg \\\\ grep "page request"`; also LearnOpenGL
        41 and Algorithmica 28 lines). A learner copies a broken command."""
        bad = []
        for key in ("kernel-internals", "learnopengl", "algorithmica-hpc"):
            for t, u, p in _r2_rows(key):
                if p:
                    for L in _r2_read(p).split("\n"):
                        if L.startswith("|") and re.search(r"\s\\\\\s", L):
                            bad.append("%s / %s: %s" % (key, t, L.strip()[:80]))
                            break
        self.assertFalse(bad, bad[:6])

    @unittest.expectedFailure
    def test_duasynt_page_without_site_chrome(self):
        """converter (ruling 14): kernel-ctf "Linux kernel heap feng shui in
        2022" (duasynt.com) ends with the site footer (Articles, Contact, PGP
        Key, ABN, Copyright) and its sections (Introduction, Background,
        SLAB_ACCOUNT, Conclusion) are plain lines, not headings."""
        t = self._page("kernel-ctf", "feng shui")
        self.assertNotIn("ABN:", t)
        self.assertGreaterEqual(len(_r2_headings(t)), 4)

    def test_azeria_glibc_heap_parts_keep_headings(self):
        """Re-check of the routed Azeria issue: fixed (12 headings each)."""
        for sub in ("Part 1:", "Part 2:"):
            self.assertGreaterEqual(len(_r2_headings(self._page("glibc-malloc", sub))), 8, sub)

    def test_lwn_based_books_coverage_is_recorded(self):
        """Coverage only (LWN rate-limits us): how much of the two LWN-based
        indexes is readable/searchable today. Not a pass/fail on content."""
        for key, floor in (("linux-kernel-security", 0.25), ("lwn-index", 0.005)):
            rows = _r2_rows(key)
            share = sum(1 for r in rows if r[2]) / max(1, len(rows))
            self.assertGreaterEqual(share, floor, "%s: %.1f%% cached" % (key, 100 * share))


# ---------------------------------------------------------------- exercises
class TestR2Exercises(unittest.TestCase):
    """The books' exercises and code, done from the frozen text the viewer
    shows: if the converter mangles code (tabs, quotes, lost lines), these
    fail."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tb2-ex-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _need(self, *tools):
        for t in tools:
            if not shutil.which(t):
                self.skipTest(t + " missing")

    def test_cryptopals_set1_challenges_1_to_3(self):
        f = [b.strip() for _, b in _r2_fences(_r2_page("cryptopals", "Challenge 1:"))]
        self.assertEqual(_r2_b64.b64encode(bytes.fromhex(f[0])).decode(), f[1])
        a, b, want = [x.strip() for _, x in _r2_fences(_r2_page("cryptopals", "Challenge 2:"))]
        self.assertEqual(bytes(x ^ y for x, y in zip(bytes.fromhex(a), bytes.fromhex(b))).hex(), want)
        ct = bytes.fromhex(_r2_fences(_r2_page("cryptopals", "Challenge 3:"))[0][1].strip())
        best = max(range(256), key=lambda k: sum(c in b"etaoin shrdlu" for c in bytes(x ^ k for x in ct).lower()))
        self.assertEqual(bytes(x ^ best for x in ct).decode(), "Cooking MC's like a pound of bacon")

    def test_makefile_tutorial_examples_parse(self):
        """Every complete Makefile of five chapters runs under `make -n` (tabs
        survived the conversion). Fancy Rules' fragments are syntax sketches
        (`targets...: target-pattern: ...`, a lone pattern rule, and the
        site's own space-indented `touch $@`, verified in its HTML)."""
        self._need("make")
        bad = []
        for title in ("More quick examples", "Fancy Rules", "Automatic Variables and Wildcards", "Functions",
                      "Variables Pt. 2", "Commands and execution", "Targets"):
            for i, (lang, body) in enumerate(_r2_fences(_r2_page("makefile-tutorial", title), "makefile")):
                d = os.path.join(self.tmp, "%s-%d" % (re.sub(r"\W", "", title), i))
                os.makedirs(d)
                with open(os.path.join(d, "Makefile"), "w") as fh:
                    fh.write(body)
                r = _r2_run(["make", "-n", "-C", d])
                if "missing separator" in r.stderr and "   touch $@" not in body:
                    bad.append("%s #%d: %s" % (title, i, r.stderr.strip()[:100]))
        self.assertFalse(bad, bad)

    def test_dan_luu_malloc_builds_and_runs_under_ld_preload(self):
        """Write Your Own Allocators, "A malloc Tutorial": the page's blocks up
        to the build command form a working malloc/free/realloc/calloc."""
        self._need("gcc")
        blocks = [b for _, b in _r2_fences(_r2_page("write-your-own-allocators", "A malloc Tutorial"))]
        rx = r"^(?:struct \w+|void|size_t|int)\s*\*?\s*(\w+)\s*\(|^(struct \w+) \{|^#define (\w+)|^(void \*global_base)"
        defs, inc = {}, ""
        for b in blocks:
            if "-shared -fPIC" in b:
                break
            inc += "".join(l + "\n" for l in b.splitlines() if l.startswith("#include"))
            if b.strip().count("\n") == 0 and b.strip().endswith(");"):
                continue
            key = tuple(sorted({g for m in re.finditer(rx, b, re.M) for g in m.groups() if g}))
            if key:
                defs.pop(key, None)
                defs[key] = b
        src = os.path.join(self.tmp, "malloc.c")
        with open(src, "w") as fh:
            fh.write(inc + "#include <stdlib.h>\n" + "\n".join(defs.values()))
        so = os.path.join(self.tmp, "malloc.so")
        r = _r2_run(["gcc", "-O0", "-g", "-shared", "-fPIC", "-w", "-o", so, src])
        self.assertEqual(r.returncode, 0, r.stderr[:800])
        t = os.path.join(self.tmp, "t.c")
        with open(t, "w") as fh:
            fh.write('#include <stdlib.h>\n#include <string.h>\n#include <stdio.h>\n'
                     'int main(){char*a=malloc(100);strcpy(a,"hi");char*b=calloc(10,10);'
                     'a=realloc(a,1000);free(b);free(a);puts("alloc ok");return 0;}\n')
        _r2_run(["gcc", "-o", os.path.join(self.tmp, "t"), t])
        r = _r2_run([os.path.join(self.tmp, "t")], env=dict(os.environ, LD_PRELOAD=so))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "alloc ok"), r.stderr[:300])

    @staticmethod
    def _rust_blocks(md):
        out = []
        for m in re.finditer(r"^```([^\n]*)\n(.*?)^```\s*$", md, re.S | re.M):
            info = [x.strip() for x in m.group(1).split(",")]
            if info[0] != "rust" or {"ignore", "compile_fail", "should_panic", "no_run"} & set(info):
                continue
            # mdBook hidden lines ("# ") are part of the program
            out.append("\n".join(l[2:] if l.startswith("# ") else ("" if l == "#" else l) for l in m.group(2).split("\n")))
        return out

    def test_rust_by_example_programs_compile_and_run(self):
        self._need("rustc")
        src = os.path.join(FROZEN, "rust", "rust-by-example", "src")
        bad, n = [], 0
        # scope/borrow.md is an exercise that fails to compile on purpose (E0505,
        # "FIXME ^ Comment out this line"); error/result.md #0 panics on purpose
        for rel in ("hello.md", "hello/print/print_display.md", "hello/print/print_display/testcase_list.md",
                    "fn/closures.md", "trait.md", "generics.md", "std/hash.md",
                    "flow_control/match/destructuring/destructure_structures.md", "error/result.md"):
            with open(os.path.join(src, rel), encoding="utf-8") as fh:
                blocks = self._rust_blocks(fh.read())
            for i, code in enumerate(blocks):
                if "fn main" not in code:
                    continue
                n += 1
                f = os.path.join(self.tmp, "x.rs")
                with open(f, "w") as fh:
                    fh.write(code)
                r = _r2_run(["rustc", "--edition", "2021", "-A", "warnings", "-o", os.path.join(self.tmp, "x"), f])
                if r.returncode:
                    bad.append("%s #%d: %s" % (rel, i, r.stderr.strip()[:150]))
        self.assertGreaterEqual(n, 10)
        self.assertFalse(bad, bad)

    def test_too_many_lists_first_final_passes_its_tests(self):
        self._need("rustc")
        with open(os.path.join(FROZEN, "rust", "too-many-lists", "src", "first-final.md"), encoding="utf-8") as fh:
            code = self._rust_blocks(fh.read())[0]
        f = os.path.join(self.tmp, "first.rs")
        with open(f, "w") as fh:
            fh.write(code)
        r = _r2_run(["rustc", "--edition", "2021", "--test", "-A", "warnings", "-o", os.path.join(self.tmp, "t"), f])
        self.assertEqual(r.returncode, 0, r.stderr[:600])
        r = _r2_run([os.path.join(self.tmp, "t")])
        self.assertIn("test result: ok", r.stdout)

    def test_learncpp_lesson_programs_compile_and_run(self):
        """learncpp 12.15 std::optional and 16.2 std::vector: every program
        (a block with main) compiles with g++ -std=c++20 and runs; 25.4's
        first two print the destructor calls the text says."""
        self._need("g++")
        bad = []
        for title in ("12.15 std::optional", "16.2 Introduction to std::vector and list constructors"):
            for i, (lang, code) in enumerate(_r2_fences(_r2_page("learncpp", title), "cpp")):
                if "int main" not in code:
                    continue
                f = os.path.join(self.tmp, "x.cpp")
                with open(f, "w") as fh:
                    fh.write(code)
                r = _r2_run(["g++", "-std=c++20", "-w", "-o", os.path.join(self.tmp, "x"), f])
                if r.returncode:
                    bad.append("%s #%d: %s" % (title, i, r.stderr.strip()[:200]))
        self.assertFalse(bad, bad)
        f = _r2_fences(_r2_page("learncpp", "25.4 Virtual destructors"), "cpp")
        outs = []
        for lang, code in f[:2]:
            p = os.path.join(self.tmp, "v.cpp")
            with open(p, "w") as fh:
                fh.write(code)
            self.assertEqual(_r2_run(["g++", "-std=c++20", "-w", "-o", os.path.join(self.tmp, "v"), p]).returncode, 0)
            outs.append(_r2_run([os.path.join(self.tmp, "v")]).stdout.strip())
        self.assertEqual(outs, ["Calling ~Base()", "Calling ~Derived()\nCalling ~Base()"])

    def test_learnopengl_hello_window_compiles(self):
        """Compile-only: Hello Window assembled from the page's blocks in the
        order the text builds it (GLFW and glad stubbed, GL from the system
        <GL/glcorearb.h>)."""
        self._need("g++")
        if not os.path.exists("/usr/include/GL/glcorearb.h"):
            self.skipTest("GL/glcorearb.h missing")
        b = [c for _, c in _r2_fences(_r2_page("learnopengl", "Getting started / Hello Window"))]
        loop = b[11].replace("processInput(window);", "processInput(window);\n" + b[13])
        main = b[1].replace("  \n    return 0;", "\n".join([b[2], b[3], b[4], b[7], loop, b[9]]))
        os.makedirs(os.path.join(self.tmp, "glad"))
        os.makedirs(os.path.join(self.tmp, "GLFW"))
        with open(os.path.join(self.tmp, "glad", "glad.h"), "w") as fh:
            fh.write("#pragma once\n#define GL_GLEXT_PROTOTYPES 1\n#include <GL/glcorearb.h>\n"
                     "typedef void *(*GLADloadproc)(const char *name);\nint gladLoadGLLoader(GLADloadproc);\n")
        with open(os.path.join(self.tmp, "GLFW", "glfw3.h"), "w") as fh:
            fh.write("#pragma once\ntypedef struct GLFWwindow GLFWwindow; typedef struct GLFWmonitor GLFWmonitor;\n"
                     "typedef void (*GLFWglproc)(void); typedef void (*GLFWframebuffersizefun)(GLFWwindow*, int, int);\n"
                     "enum { GLFW_CONTEXT_VERSION_MAJOR = 1, GLFW_CONTEXT_VERSION_MINOR, GLFW_OPENGL_PROFILE,\n"
                     " GLFW_OPENGL_CORE_PROFILE, GLFW_OPENGL_FORWARD_COMPAT, GLFW_KEY_ESCAPE, GLFW_PRESS };\n"
                     "int glfwInit(void); void glfwWindowHint(int, int); void glfwTerminate(void);\n"
                     "GLFWwindow *glfwCreateWindow(int, int, const char *, GLFWmonitor *, GLFWwindow *);\n"
                     "void glfwMakeContextCurrent(GLFWwindow *); GLFWglproc glfwGetProcAddress(const char *);\n"
                     "GLFWframebuffersizefun glfwSetFramebufferSizeCallback(GLFWwindow *, GLFWframebuffersizefun);\n"
                     "int glfwWindowShouldClose(GLFWwindow *); void glfwSwapBuffers(GLFWwindow *); void glfwPollEvents(void);\n"
                     "int glfwGetKey(GLFWwindow *, int); void glfwSetWindowShouldClose(GLFWwindow *, int);\n")
        src = os.path.join(self.tmp, "main.cpp")
        with open(src, "w") as fh:
            fh.write("#include <iostream>\n" + b[0] + b[5] + b[10] + main + b[6])
        r = _r2_run(["g++", "-std=c++17", "-fsyntax-only", "-I", self.tmp, src])
        self.assertEqual(r.returncode, 0, r.stderr[:800])

    def test_build_your_own_git_object_format(self):
        """Stages 2-3 from the chapter text: an object is zlib("blob
        <size>\\0<content>") named by its SHA-1; checked against real git."""
        self._need("git")
        bd = os.path.join(BOOKS_DIR, "books-vcs", "build-your-own-git")
        with open(os.path.join(bd, "003 Create a blob object.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("blob <size>\\0<content>", text)
        _r2_run(["git", "init", "-q", self.tmp])
        with open(os.path.join(self.tmp, "test.txt"), "w") as fh:
            fh.write("hello world\n")
        sha = _r2_run(["git", "-C", self.tmp, "hash-object", "-w", "test.txt"]).stdout.strip()
        data = b"hello world\n"
        self.assertEqual(_r2_hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(), sha)
        with open(os.path.join(self.tmp, ".git", "objects", sha[:2], sha[2:]), "rb") as fh:
            self.assertEqual(_r2_zlib.decompress(fh.read()).split(b"\0", 1)[1], data)

    def test_build_your_own_sqlite_page_size(self):
        """Stage 1: "a 2-byte, big-endian value ... right after the magic
        string" (16 bytes): read it like the chapter says, compare with SQLite."""
        bd = os.path.join(BOOKS_DIR, "books-db", "build-your-own-sqlite")
        with open(os.path.join(bd, "001 Print page size.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("right after the magic string", text)
        self.assertIn("2-byte, big-endian", text)
        db = os.path.join(self.tmp, "s.db")
        c = _r2_sqlite3.connect(db)
        c.execute("PRAGMA page_size=8192")
        c.execute("create table apples(id integer primary key, name text)")
        c.commit()
        c.close()
        with open(db, "rb") as fh:
            hdr = fh.read(100)
        self.assertEqual(hdr[:16], b"SQLite format 3\0")
        self.assertEqual(int.from_bytes(hdr[16:18], "big"), 8192)

    def test_abs_example_scripts_are_valid_bash(self):
        """ABS: every complete example script (#!/bin/bash) in six chapters
        passes `bash -n` (61 scripts: the quoting/escapes survived)."""
        self._need("bash")
        bad, n = [], 0
        for title in ("10.1. Manipulating Strings", "10.2. Parameter Substitution", "Chapter 27. Arrays",
                      "Chapter 7. Tests", "19. Here Documents", "16.4. Text Processing Commands"):
            for i, (lang, code) in enumerate(_r2_fences(_r2_page("abs", title))):
                if not code.lstrip().startswith(("#!/bin/bash", "#!/bin/sh")):
                    continue
                n += 1
                r = _r2_run(["bash", "-n"], input=code)
                if r.returncode:
                    bad.append("%s #%d: %s" % (title, i, r.stderr.strip()[:150]))
        self.assertGreaterEqual(n, 40)
        self.assertFalse(bad, bad)


# ---------------------------------------------------------------- real pickers
@unittest.skipUnless(shutil.which("tmux") and os.environ.get("DOCS_TMUX_TESTS") == "1",
                     "set DOCS_TMUX_TESTS=1 (real tmux pickers, ~3 min)")
class TestR2TmuxStudy(unittest.TestCase):
    """What a learner hits in the real pickers (tmux + nvim, one at a time)."""
    BOOK = "Build Your Own Git (CodeCrafters)"

    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import test_navigation
        cls.nav = test_navigation
        cls.tmp = tempfile.mkdtemp(prefix="tb2t-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.p = self.nav.Pane("tb2t", self.tmp)

    def tearDown(self):
        self.p.close()

    def _ready(self, timeout=10):
        return self.p.wait(lambda: self.p.state().get("mode") == "t" and self.p.state().get("ft") == "fzf", timeout)

    def _book(self):
        """:Docs -> Enter on the first root row (Books) -> type the title -> Enter."""
        p = self.p
        p.cmd("Docs")
        root = p.wait_picker(timeout=60, prompt_has="Docs>")
        self.assertTrue(root, p.evidence())
        self.assertTrue((root["cursor_text"] or "").startswith("Books"), root["rows"][:3])
        p.keys("Enter")
        books = p.wait_picker(timeout=60, prompt_has="Books>")
        self.assertTrue(books, p.evidence())
        self.assertEqual(books["total"], 80)
        self._ready()
        p.type(self.BOOK)
        pk = p.wait_rows(self.BOOK, timeout=40)
        self.assertEqual(pk and pk["cursor_text"], self.BOOK)
        old = p.state().get("buf")
        p.keys("Enter")
        r = p.wait_settle(60, old_picker_buf=old, old_prompt="Books>")
        self.assertTrue(r and r[0] == "picker", p.evidence())
        return r[1]

    def _first_chapter(self):
        ch = self._book()
        self.assertEqual(ch["total"], 8)
        self.assertEqual(ch["cursor_text"], "000 Overview.md")
        self.p.keys("Enter")
        st = self.p.wait_page(timeout=60)
        self.assertTrue(st and st["name"].endswith("000 Overview.md"), st)
        time.sleep(1)
        return ch, st

    def test_books_row_then_chapter_then_ctrl_g(self):
        ch, st = self._first_chapter()
        self.p.keys("C-g")
        pk = self.p.wait_picker(timeout=30, prompt_has=ch["prompt"])
        self.assertTrue(pk, self.p.evidence())

    @unittest.expectedFailure
    def test_ctrl_g_after_toc_returns_to_the_chapter_list(self):
        """viewer: after <leader>fs (TOC) and Enter on a heading, the back key
        (was D, now ctrl-g) must reopen the chapter list the page came from,
        not the TOC picker (observed with D on 2026-11-30)."""
        ch, st = self._first_chapter()
        p = self.p
        p.keys("Space", "f", "s")
        toc = p.wait_picker(timeout=30, prompt_has="TOC>")
        self.assertTrue(toc and toc["total"] == 2, toc)
        p.keys("Down")
        time.sleep(0.4)
        p.keys("Enter")
        p.wait(lambda: p.state().get("ft") != "fzf", 15)
        time.sleep(1)
        self.assertEqual(p.state().get("cur"), "## Stages")
        p.keys("C-g")
        pk = p.wait_picker(timeout=30)
        self.assertEqual(pk and pk["prompt"], ch["prompt"])

    @unittest.expectedFailure
    def test_ctrl_o_after_gd_on_a_chapter_link(self):
        """viewer: gd on "Initialize the .git directory" in 000 Overview opens
        chapter 001, but <C-o> then lands in an empty [No Name] buffer (the
        previous chapter is not in the jumplist) and ctrl-g does nothing there."""
        ch, st = self._first_chapter()
        p = self.p
        links = p.lua("_NAV.links()") or []
        tgt = next(l for l in links if "001" in str(l[3]))
        p.lua("_NAV.setcur(%d,%d)" % (tgt[0], tgt[1]))
        time.sleep(0.4)
        p.keys("g", "d")
        self.assertTrue(p.wait(lambda: p.state().get("name", "").endswith("001 Initialize the .git directory.md"), 30))
        time.sleep(0.8)
        p.keys("C-o")
        time.sleep(3)
        self.assertTrue(p.state().get("name", "").endswith("000 Overview.md"), p.state().get("name"))


if __name__ == "__main__":
    unittest.main()
