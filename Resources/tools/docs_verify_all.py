#!/usr/bin/env python3
"""One command that verifies the :Docs viewer, entry by entry.

    docs_verify_all.py [--focus | --all] [--entry KEY ...] [--fast] [--jobs N]
                       [--walk] [--walk-redo] [--parity] [--probe] [--oracle-full]
                       [--slow] [--tmux] [--src] [--ui] [--full] [--no-invariants]
                       [--only CHECKS] [--report-only] [--out DIR] [--timeout-scale X]

Entries are enumerated LIVE from the :Docs root menu (root_entry_probe.lua
enum, the docs_dump.lua harness): every root row, grouped rows expanded to
their members (man1..manposix, the AFL++ / Nyx companion repos), the hidden
keys, and every book of the Books menu. --focus is the ROUND3_PLAN.md focus
list (FOCUS below), --all every entry, --entry KEY (repeatable) a few.

For every selected entry, every applicable check, in a bounded pool of
--jobs (default 2) workers; the whole run is nice'd, every child runs with a
timeout in its own process group, and every descendant carries a run token
in its environment, so all of them are killed on exit, on a timeout and on
SIGINT / SIGTERM (no detached processes survive the run).

  Tests    the entry's unit / simulation test files (TEST_MAP / CLASS_MAP
           below, plus files named after the key); a failure of a file that
           covers several entries goes to the entries it names (test id,
           subtest parameters, message), else to all of them ("shared").
  File / Grep / Symbol / Menus / Src
           test_root_entries.py's per-entry checks (file, grep+negative,
           symbol, opens/levels/rows/pages/preview/label_first/nav/no_builds,
           source), test_search_picker.py (Grep), test_src_lsp.py (Src), the
           headless navigation tests (Menus). The root-entry probe is reused
           from its last record (DOCS_ROOT_REANALYSE=1); --probe re-probes;
           an entry never probed is "-" without --probe.
  Oracle   test_oracle_<project>.py for the entry's oracle projects
           (ORACLE_MAP). A TSV newer than the oracle code is read as is;
           a stale or missing one is re-run SAMPLED (--oracle-sample, default
           150 names) into a private ORACLE_SCRATCH (the shared TSVs are never
           overwritten); --oracle-full runs the full oracle (resumable) into
           the shared one; --fast only reads fresh TSVs.
  Parity   test_parity.py judged on the existing docs_parity.py results of
           the entry's targets (frozen sets, site:/tree: providers);
           --parity first refreshes them with docs_parity.py (network).
  Lint     docs_lint.py's MUST_BE_ZERO categories over every file of the
           entry's lint sets (frozen sets, every built site version), with
           the exact file:line of each hit.
  Audit    docs_grep_audit.lua over the entry's symbol indexes (site/, api/,
           clone, frozen symbols.tsv; every version on disk).
  Walker   <scratch>/walk/<key>.json (docs_walk_all.py); --walk runs the
           walker for the selected entries first (--walk-redo from scratch).
  File / Grep / Symbol / Menus (also) docs_invariants.py, the generated
           invariants (fast tier by default, --full the full tier;
           --no-invariants only reads its last results).
  Src      (also) docs_src_invariants.py with --src.
  UI       docs_ui_smoke.py with --ui; the tmux test classes with --tmux.
  Canaries <out>/verify/canaries.json from docs_canaries.py (mutation
           canaries: every mutation must turn a check red).
--report-only runs nothing and judges the outputs of the last run again.
docscheck_step() is the hook for docscheck.py's "verify" step (:DocsCheck).

Writes <out>/CHECKLIST.md (summary, one row per entry, ✓ / ✗ / n-a / -;
each ✗ links to <out>/verify/fail/<entry>.md#<column> with the failing test
ids, oracle names, lint lines, audit misses, walker classes) and
<out>/checklist.json (machine-readable; every failure has an owner guess:
search, viewer, build, converter, content, test). <out> defaults to
~/Scratch/docs/verify. Exit status 0 when no selected entry has a ✗.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import collections
import concurrent.futures as cf
import ctypes
import datetime
import glob
import importlib
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.normpath(os.path.join(HERE, "..", ".."))
TESTS = os.path.join(HERE, "tests")
ORACLE_DIR = os.path.join(HERE, "oracle")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(CONFIG, "Resources", "docs")
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
# the shared work area of the :Docs tools: on disk (~/Scratch/docs) since the
# session scratchpad under /tmp (RAM-backed, wiped at reboot) was retired
SCRATCH = os.environ.get("DOCS_VERIFY_SCRATCH") or os.path.expanduser("~/Scratch/docs")
WALK = os.environ.get("DOCS_WALK_OUT") or os.path.join(SCRATCH, "walk")
PARITY = os.path.join(os.environ.get("DOCS_PARITY_DIR") or SCRATCH, "parity")
ORACLE_SHARED = os.environ.get("ORACLE_SCRATCH") or SCRATCH
ROOT_OUT = os.environ.get("DOCS_ROOT_OUT") or os.path.join(SCRATCH, "reports", "root_entries")
PROBE = os.path.join(TESTS, "root_entry_probe.lua")
# reports and every temp file on disk (/tmp is RAM-backed here); the old
# <scratchpad>/reports/{CHECKLIST.md,checklist.json,SIGNOFF.md,signoff.json,verify}
# are symlinks to these
OUT_DEFAULT = os.path.expanduser("~/Scratch/docs/verify")

COLS = ["Tests", "File", "Grep", "Symbol", "Menus", "Src", "Oracle", "Parity", "Lint", "Escapes", "Audit", "Walker", "UI",
        "Canaries"]
OWNERS = ["search", "viewer", "build", "converter", "content", "test"]
OWNER_DESC = {
    "search": "search.lua / docs_grep_fmt.py: ranking, matching, scopes",
    "viewer": "docs.lua: UI, menus, pickers, preview, navigation, src",
    "build": "docsbuild / indexes / symbols / sites / anchors",
    "converter": "webextract / mdnorm / prefilters / pdf2md",
    "content": "upstream material missing from :Docs",
    "test": "harness / expectation bug, crash, timeout",
}

# ── the focus list (scratchpad/ROUND3_PLAN.md) ───────────────────────────────
# Group keys expand to their members; book keys are the Books menu's keys.
FOCUS = [
    "kernel", "bcc",
    "qemu", "tame-the-qemu-sstic-2024", "qemu-internals",
    "ebpf", "cilium", "bpftrace",
    "libafl", "aflpp", "aflpp-repos", "kafl", "nyx",
    "python", "pydoc",
    "llvm", "clang", "lld", "lldb",
    "osdev",
    "cstd", "cppstd", "cppreference",
    "rust",
    "manpages",
    "frida", "miasm", "triton", "angr", "capstone", "unicorn", "lief", "pwntools", "dynamorio", "ghidra",
    "syzkaller",
    "nasm",
    "elf-tis", "elf-series", "dwarf", "abi", "tls",
    "docker",
    "cmake",
]

# --scope core (owner, 2026-12-01, widened the same day): QEMU (+ its two
# books, the QMP library), Linux, Ghidra, LIEF, Clang, LLVM, OSDev wiki,
# Binary Ninja, MaskRay, the linkers (ld, lld), kAFL, GDB (+ its Python API),
# ELF (+ DWARF / psABI / TLS), GAS, bpftrace, Python + pydoc, LibAFL, AFL++
# and its companion repos, Nyx, man pages, Rust, Unicorn, Capstone, angr,
# cppreference, pwntools. File / Grep / Symbol are the sign-off.
CORE = ["qemu", "tame-the-qemu-sstic-2024", "qemu-internals", "qemu-qmp", "kernel", "ghidra", "lief", "clang", "llvm",
        "osdev", "binja", "maskray-linker", "ld", "lld", "kafl", "gdb", "gdb-python", "elf-tis", "elf-series", "dwarf",
        "abi", "tls", "as", "bpftrace", "python", "pydoc", "libafl", "aflpp", "aflpp-repos", "nyx", "manpages", "rust",
        "unicorn", "capstone", "angr", "cppreference", "pwntools"]

# ── test files -> entries (explicit; files named after a key are added) ──────
# file -> keys it covers. A failure goes to the keys it names, else to all.
TEST_MAP = {
    "test_tasks_kernel.py": ["kernel"],
    "test_tasks_qemu.py": ["qemu"],
    "test_tasks_bpf.py": ["ebpf", "libbpf", "bpftrace", "bcc", "cilium", "aya"],
    "test_tasks_fuzzing.py": ["aflpp", "syzkaller", "kafl", "nyx", "libafl", "wtf", "qemuafl", "unicornafl", "libnyx",
                              "qemu-nyx", "nyx-packer", "qemu-libafl-bridge", "coresight-trace", "grammar-mutator",
                              "kvm-nyx"],
    "test_tasks_libafl.py": ["libafl"],
    "test_tasks_re.py": ["pwntools", "angr", "lief", "unicorn", "triton", "frida", "capstone", "miasm", "ghidra",
                         "dynamorio", "rbil", "macho", "pe", "panda", "tinyinst", "pyelftools", "volatility", "bap",
                         "drgn", "qbdi", "rizin", "x86-insns", "pydoc"],
    "test_tasks_lang.py": ["python", "cppreference", "rust", "cstd", "cppstd", "pydoc", "serde-guide", "opengl",
                           "sqlite", "dioxus-guide", "sdl3", "sdl2", "chumsky", "ocaml", "haskell"],
    "test_tasks_linker.py": ["lld", "ld", "elf-tis", "dwarf", "abi", "tls", "elf-series", "maskray-linker", "llvm",
                             "gcc", "binutils"],
    "test_tasks_toolchains.py": ["clang", "llvm", "lldb", "lld", "cmake", "gdb", "make", "bash", "valgrind", "gcc",
                                 "nasm"],
    "test_tasks_osdev.py": ["osdev", "gem5", "sel4-docs", "herd7", "multiboot", "uefi", "xen", "windriver",
                            "x86-insns", "spdm", "coreboot", "uboot", "winsdk", "bochs", "styx", "android"],
    "test_tasks_systools.py": ["docker", "systemd", "podman", "glibc", "bash", "valgrind", "ns3", "ansible", "gdb",
                               "syzkaller", "man1", "man2", "man3", "man4", "man5", "man7", "man8", "manposix"],
    "test_tasks_emulators.py": ["unicorn", "nyx", "xen", "gem5", "bochs", "lkl", "styx", "libnyx", "nyx-packer",
                                "kvm-nyx", "qemu-nyx"],
    "test_tasks_windows.py": ["winsdk", "pe", "windriver"],
    "test_cmake_docs.py": ["cmake"], "test_audit_cmake.py": ["cmake"],
    "test_audit_docker.py": ["docker"],
    "test_audit_ghidra.py": ["ghidra"], "test_ghidra_docs.py": ["ghidra"],
    "test_audit_nasm.py": ["nasm"], "test_nasm_docs.py": ["nasm"],
    "test_audit_pydoc.py": ["pydoc"], "test_pydoc_browser.py": ["pydoc"],
    "test_book_tame_qemu.py": ["tame-the-qemu-sstic-2024"], "test_book_tame_qemu_review.py": ["tame-the-qemu-sstic-2024"],
    "test_book_qemu_internals_review.py": ["qemu-internals"],
    "test_cppreference.py": ["cppreference"], "test_cppreference_build.py": ["cppreference"],
    "test_man_pages.py": ["man1", "man2", "man3", "man4", "man5", "man7", "man8", "manposix"],
    "test_gdb_python_docs.py": ["gdb-python"],
    "test_sphinx_kernel_qemu.py": ["kernel", "qemu"],
    "test_sphinx_python_build.py": ["python"], "test_sphinx_python_golden.py": ["python"],
    "test_sphinx_python_rules.py": ["python"],
    "test_source_api.py": ["qemu", "kernel", "libbpf", "unicorn", "capstone", "keystone", "xen", "uefi"],
    "test_content_sets.py": ["libafl", "ld", "as", "binutils", "gcc", "clang", "qemu"],
    "test_audit_ldd3.py": ["ldd3"], "test_conan_docs.py": ["conan"], "test_vcpkg_docs.py": ["vcpkg"],
    "test_rbil_build.py": ["rbil"], "test_hevea_build.py": ["herd7"], "test_madoko_build.py": ["programming-z3"],
    "test_texinfo_build.py": ["glibc"], "test_rustdoc_build.py": ["rust"],
    "test_src_lsp.py": [],  # by class (CLASS_MAP); the rest is global
    "test_search_picker.py": [],  # global: failures go to the entries they name
    "test_docs_ls.py": [], "test_docs_lua_loads.py": [], "test_docs_page_nav.py": [],
    "test_docs_back_and_builds.py": [], "test_navigation.py": [],
}
# "file::Class" -> keys (overrides TEST_MAP for that class)
CLASS_MAP = {
    "test_src_lsp.py::Kernel": ["kernel"], "test_src_lsp.py::KernelCdb": ["kernel"],
    "test_src_lsp.py::Qemu": ["qemu"], "test_src_lsp.py::Llvm": ["llvm", "clang", "lld", "lldb"],
    "test_src_lsp.py::RustPython": ["rust", "python"],
    "test_sphinx_kernel_qemu.py::KernelDoc": ["kernel"], "test_sphinx_kernel_qemu.py::Qemu": ["qemu"],
    "test_content_sets.py::LibaflApi": ["libafl"], "test_content_sets.py::GnuLd": ["ld"],
    "test_content_sets.py::GnuAs": ["as"], "test_content_sets.py::GnuBinutils": ["binutils"],
    "test_content_sets.py::GccManual": ["gcc"], "test_content_sets.py::GccInternals": ["gcc"],
    "test_content_sets.py::ClangSite": ["clang"], "test_content_sets.py::QemuApi": ["qemu"],
    "test_search_picker.py::KernelGrep": ["kernel"],
    "test_search_picker.py::FuzzingSim": ["aflpp", "libafl", "kafl", "nyx", "syzkaller"],
    "test_search_picker.py::ManPages": ["man1", "man2", "man3", "man4", "man5", "man7", "man8", "manposix"],
}
# files whose results land in another column than Tests
FILE_COLUMN = {
    "test_search_picker.py": "Grep", "test_src_lsp.py": "Src", "test_docs_ls.py": "Src",
    "test_docs_page_nav.py": "Menus", "test_docs_back_and_builds.py": "Menus", "test_navigation.py": "Menus",
    "test_parity.py": "Parity",
}
# run for every selection (cheap, cross-entry); failures naming no entry go to "(global)"
GLOBAL_TESTS = ["test_docs_lua_loads.py", "test_search_picker.py", "test_docs_ls.py", "test_docs_page_nav.py"]
# infrastructure suites with no entry: only with --all
INFRA_TESTS = ["test_mdnorm.py", "test_generators.py", "test_generators_properties.py", "test_rst_fallback.py",
               "test_prefilters_site.py", "test_update.py", "test_sets_a.py", "test_sets_b.py", "test_sets_c.py",
               "test_sets_c_lwn.py", "test_sets_d_a.py", "test_sets_d_b.py", "test_sets_d_books.py",
               "test_sets_d_books_pdf.py", "test_sets_d_books_repo.py", "test_sets_d_c.py", "test_sets_d_d.py",
               "test_sets_d_e.py", "test_tasks_books.py", "test_docs_back_and_builds.py",
               "test_docs_invariants.py", "test_docs_src_invariants.py", "test_docs_ui_smoke.py", "test_docs_verify_all.py"]
# slow files: only with --slow (or --all); left out by --fast too
SLOW_TESTS = {"test_docs_src_invariants.py", "test_docs_ui_smoke.py", "test_docs_invariants.py", "test_update.py", "test_src_lsp.py", "test_navigation.py", "test_cppreference_build.py",
              "test_sphinx_python_build.py", "test_rst_fallback.py", "test_docs_back_and_builds.py"}
# classes that drive real tmux pickers: the UI column, run only with --tmux / --ui
UI_CLASSES = {
    "test_search_picker.py": ["Live", "Soak", "Pane"], "test_navigation.py": ["Navigation", "Soak", "Pane"],
    "test_tasks_bpf.py": ["LivePicker"], "test_tasks_emulators.py": ["Live", "LiveEmulators"],
    "test_tasks_osdev.py": ["TestR2LivePicker"], "test_tasks_qemu.py": ["LivePicker", "QmpLivePicker", "MachineLiveNavigation"],
    "test_tasks_systools.py": ["LivePicker", "R2Live"], "test_tasks_toolchains.py": ["LiveTmux", "LiveToolchains"],
    "test_tasks_windows.py": ["Live"], "test_tasks_kernel.py": ["TmuxPicker", "Drv1Tmux"], "test_tasks_lang.py": ["R2Tmux"],
    "test_tasks_fuzzing.py": ["LivePicker"], "test_tasks_books.py": ["TestR2TmuxStudy"], "test_src_lsp.py": ["Tmux"],
}
# per-file timeouts (seconds, before --timeout-scale); default 1200
TEST_TIMEOUT = {"test_search_picker.py": 2400, "test_tasks_systools.py": 1800, "test_tasks_kernel.py": 1800,
                "test_tasks_qemu.py": 1800, "test_tasks_lang.py": 1800, "test_tasks_re.py": 1800,
                "test_tasks_osdev.py": 1800, "test_tasks_bpf.py": 1800, "test_tasks_toolchains.py": 1800}
# never run here
NOT_RUN = {"test_root_entries.py", "test_parity.py"}

# entry key -> oracle test files (test_oracle_<name>.py)
ORACLE_MAP = {
    "kernel": ["linux"], "bcc": ["bcc"], "qemu": ["qemu", "qemu_qmp"], "tame-the-qemu-sstic-2024": ["tame_qemu"],
    "qemu-internals": ["qemu_internals"], "ebpf": ["ebpf"], "cilium": ["cilium"], "bpftrace": ["bpftrace"],
    "libbpf": ["libbpf"], "libafl": ["libafl"], "aflpp": ["aflpp"], "qemuafl": ["qemuafl"],
    "unicornafl": ["unicornafl"], "qemu-nyx": ["qemu_nyx"], "libnyx": ["libnyx", "libnyx_readme"],
    "nyx-packer": ["nyx_packer"], "qemu-libafl-bridge": ["qemu_libafl_bridge"], "coresight-trace": ["coresight_trace"],
    "grammar-mutator": ["grammar_mutator"], "kvm-nyx": ["kvm_nyx"], "kafl": ["kafl"], "nyx": ["nyx"],
    "python": ["python"], "pydoc": ["pydoc"], "llvm": ["llvm"], "clang": ["clang"], "lld": ["lld"], "lldb": ["lldb"],
    "osdev": ["osdev"], "cstd": ["cstd"], "cppstd": ["cppstd"], "cppreference": ["cppreference"],
    "rust": ["rust_std", "rust_reference", "rust_books"],
    "man1": ["man"], "man2": ["man"], "man3": ["man"], "man4": ["man"], "man5": ["man"], "man7": ["man"],
    "man8": ["man"], "manposix": ["man"],
    "ghidra": ["ghidra_11_3_2", "ghidra_11_4_3", "ghidra_12_0_4", "ghidra_12_1_4", "ghidra_12_2"],
    "elf-tis": ["elf"], "abi": ["psabi"], "dwarf": ["dwarf"], "tls": ["tls"], "gdb-python": ["gdb_python"],
    "as": ["as"], "ld": ["ld"], "volatility": ["volatility3"], "sel4-docs": ["sel4"], "windriver": ["wdkddi"],
    "x86-insns": ["x86"], "programming-z3": ["z3"], "nbsd9": ["netbsd"],
}
# extra frozen sets an entry's search scope does not show (lint / audit / parity)
EXTRA_FROZEN = {"rust": ["rust-std"], "qemu": ["qemu-qmp"]}
# words a failure may use for an entry besides its key
ALIASES = {
    "kernel": ["linux"], "elf-tis": ["elf"], "abi": ["psabi", "x86-64-abi"], "rust": ["rust-std", "rust-reference"],
    "tame-the-qemu-sstic-2024": ["tame_qemu", "tame-the-qemu", "Tame the (Q)emu"],
    "qemu-internals": ["qemu_internals", "QEMU Internals"], "cppstd": ["c++ draft"], "elf-series": ["ELF (Series)"],
    "qemu-nyx": ["qemu_nyx"], "nyx-packer": ["nyx_packer"], "qemu-libafl-bridge": ["qemu_libafl_bridge"],
    "coresight-trace": ["coresight_trace"], "grammar-mutator": ["grammar_mutator"], "kvm-nyx": ["kvm_nyx"],
}

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
TOKEN_VAR = "DOCS_VERIFY_TOKEN"
RUN_ID = "dv%d.%d" % (os.getpid(), int(time.time()))
STOP = threading.Event()
AUDIT_REUSE = True
RESUME = False
REPORT_ONLY = False
LOG_LOCK = threading.Lock()
T0 = time.time()


def slug(s):
    return re.sub(r"[^\w\-.@]+", "_", s)[:80]


def walk_slug(s):
    """docs_walk_all.py's file name for a walk key (books@Title -> books_Title)."""
    return re.sub(r"[^\w\-.]+", "_", s)[:80]


def log(msg):
    with LOG_LOCK:
        sys.stderr.write("[verify %s +%4ds] %s\n" % (time.strftime("%H:%M:%S"), time.time() - T0, msg))
        sys.stderr.flush()


# ── processes: own group, token in the environment, killed on every exit ─────

_libc = None


def _pdeathsig():
    """In the child: die with the runner (PR_SET_PDEATHSIG = SIGKILL)."""
    try:
        global _libc
        if _libc is None:
            _libc = ctypes.CDLL("libc.so.6", use_errno=True)
        _libc.prctl(1, signal.SIGKILL, 0, 0, 0)
    except Exception:
        pass


def procs_with_token(prefix):
    """PIDs of our user's processes whose environment holds TOKEN=<prefix...>."""
    want = ("%s=%s" % (TOKEN_VAR, prefix)).encode()
    out = []
    me = os.getpid()
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == me:
            continue
        try:
            with open("/proc/%s/environ" % d, "rb") as fh:
                env = fh.read()
        except OSError:
            continue
        for item in env.split(b"\0"):
            if item.startswith(want):
                out.append(int(d))
                break
    return out


def kill_token(prefix):
    for _ in range(4):
        pids = procs_with_token(prefix)
        if not pids:
            return
        for p in pids:
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        time.sleep(0.2)


_LIVE = {}
_LIVE_LOCK = threading.Lock()
_SHIM = []
OPENERS = ["xdg-open", "gio", "open", "sensible-browser", "x-www-browser", "www-browser", "firefox", "chromium",
           "google-chrome", "kde-open", "gnome-open", "exo-open"]


def opener_shim():
    """A PATH directory whose desktop openers only record their arguments
    (<dir>/opened.log): no check may open anything on the owner's desktop."""
    if not _SHIM:
        d = os.path.join(OUT_DEFAULT, "shim")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "ripgreprc"), "w") as fh:
            fh.write("--threads=2\n")
        for n in OPENERS:
            f = os.path.join(d, n)
            with open(f, "w") as fh:
                fh.write('#!/bin/sh\necho "$(date +%%T) %s $*" >> "%s/opened.log"\nexit 0\n' % (n, d))
            os.chmod(f, 0o755)
        _SHIM.append(d)
    return _SHIM[0]


def run(cmd, tag, timeout, log_file=None, env=None, cwd=CONFIG, input_text=None):
    """Run cmd; returns (rc, output-tail). rc 124 = timeout, 130 = interrupted.
    Its process group and every process carrying its token die afterwards."""
    if STOP.is_set():
        return 130, "interrupted"
    if REPORT_ONLY and tag not in ("enum", "scopes"):
        tail = ""
        if log_file and os.path.exists(log_file):
            with open(log_file, "rb") as fh:
                tail = fh.read()[-4000:].decode("utf-8", "replace")
        return 0, tail
    tok = "%s:%s" % (RUN_ID, tag)
    e = dict(os.environ)
    e.update(env or {})
    e[TOKEN_VAR] = tok
    # every tool the checks start reads the same work area as this runner
    e.setdefault("ORACLE_SCRATCH", ORACLE_SHARED)
    e.setdefault("DOCS_PARITY_DIR", os.path.dirname(PARITY))
    e.setdefault("DOCS_WALK_OUT", WALK)
    e.setdefault("DOCS_ROOT_OUT", ROOT_OUT)
    for v in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "XDG_SESSION_TYPE"):
        e.pop(v, None)
    e["BROWSER"] = "true"
    # a private temp dir per child, on disk (/tmp is RAM-backed with a per-user
    # quota), removed when the child ends: a killed nvim leaves its temp files
    base = e.get("TMPDIR") if e.get("TMPDIR") and not e["TMPDIR"].startswith("/tmp") else os.path.expanduser("~/Scratch/tmp")
    ctmp = os.path.join(base, "docs-verify", re.sub(r"[^\w.-]+", "_", tok)[:120])
    os.makedirs(ctmp, exist_ok=True)
    e["TMPDIR"] = ctmp
    e["PATH"] = opener_shim() + os.pathsep + e.get("PATH", "")
    e["RIPGREP_CONFIG_PATH"] = os.path.join(opener_shim(), "ripgreprc")  # rg -j2 in every check
    out = open(log_file, "w", encoding="utf-8") if log_file else subprocess.DEVNULL
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=e, stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                             start_new_session=True, preexec_fn=_pdeathsig)
    except OSError as ex:
        if log_file:
            out.close()
        import shutil
        shutil.rmtree(ctmp, ignore_errors=True)
        return 127, str(ex)
    with _LIVE_LOCK:
        _LIVE[p.pid] = tok
    rc = None
    try:
        if input_text is not None:
            try:
                p.stdin.write(input_text.encode())
                p.stdin.close()
            except OSError:
                pass
        t_end = time.time() + timeout
        while rc is None:
            try:
                rc = p.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                if STOP.is_set():
                    rc = 130
                elif time.time() > t_end:
                    rc = 124
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        kill_token(tok)
        try:
            p.wait(5)
        except Exception:
            pass
        with _LIVE_LOCK:
            _LIVE.pop(p.pid, None)
        if log_file:
            out.close()
        import shutil
        shutil.rmtree(ctmp, ignore_errors=True)
    tail = ""
    if log_file:
        try:
            with open(log_file, "rb") as fh:
                fh.seek(0, 2)
                n = fh.tell()
                fh.seek(max(0, n - 4000))
                tail = fh.read().decode("utf-8", "replace")
        except OSError:
            pass
    return rc, tail


def kill_all():
    with _LIVE_LOCK:
        pids = list(_LIVE)
    for pid in pids:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    kill_token(RUN_ID)


_PARTIAL = []  # a callable that writes the reports from what has finished


def _on_signal(signum, _frame):
    STOP.set()
    log("signal %d: killing every child" % signum)
    kill_all()
    for f in _PARTIAL:
        try:
            f()
            log("partial reports written")
        except Exception:
            pass
    os._exit(130 if signum == signal.SIGINT else 143)


# ── unittest worker mode (a child of the runner) ──────────────────────────────

def unittest_worker(out_file, test_file):
    """Run one test file, one JSON line per outcome (subtests separately)."""
    import unittest
    sys.path.insert(0, TESTS)
    sys.path.insert(0, HERE)
    fh = open(out_file, "w", encoding="utf-8")

    def ident(test):
        tid = test.id()
        m = re.match(r"^\w+ \(([\w.]+)\)", tid)  # setUpClass (mod.Class) error holders
        dotted = m.group(1) if m else tid.split(" ")[0]
        parts = dotted.split(".")
        cls = parts[1] if len(parts) > 1 else ""
        meth = parts[2] if len(parts) > 2 else ("" if not m else tid.split(" ")[0])
        return tid, cls, meth

    class Rec(unittest.TestResult):
        def w(self, test, status, msg="", sub=None):
            tid, cls, meth = ident(test)
            d = {"t": "r", "id": sub.id() if sub is not None else tid, "cls": cls, "method": meth, "status": status}
            if sub is not None:
                d["params"] = sub._subDescription()
            if msg:
                d["msg"] = msg[-4000:]
            fh.write(json.dumps(d) + "\n")
            fh.flush()

        def startTest(self, test):
            super().startTest(test)
            self._subfail = False

        def addSuccess(self, test):
            self.w(test, "pass")

        def addFailure(self, test, err):
            self.w(test, "fail", self._exc_info_to_string(err, test))

        def addError(self, test, err):
            self.w(test, "error", self._exc_info_to_string(err, test))

        def addSkip(self, test, reason):
            self.w(test, "skip", str(reason))

        def addExpectedFailure(self, test, err):
            self.w(test, "xfail")

        def addUnexpectedSuccess(self, test):
            self.w(test, "uxpass", "unexpected success: the expectedFailure no longer fails (stale expectation)")

        def addSubTest(self, test, subtest, err):
            if err is None:
                return
            st = "fail" if issubclass(err[0], test.failureException) else "error"
            self.w(test, st, self._exc_info_to_string(err, test), sub=subtest)

    name = os.path.basename(test_file)[:-3]
    try:
        if name == "test_root_entries" and os.environ.get("DOCS_VERIFY_ROOT_SPECS"):
            wanted = set(json.loads(os.environ["DOCS_VERIFY_ROOT_SPECS"]))
            mod = importlib.import_module(name)
            orig = mod.entry_specs
            mod.entry_specs = lambda en: [e for e in orig(en) if e[0] in wanted]
            loader = unittest.TestLoader()
            suite = unittest.TestSuite()
            for cname in sorted(mod.GENERATED):
                if mod.GENERATED[cname] in wanted:
                    suite.addTests(loader.loadTestsFromTestCase(getattr(mod, cname)))
                    if os.environ.get("DOCS_TMUX_TESTS") == "1":
                        suite.addTests(loader.loadTestsFromTestCase(getattr(mod, "Tmux_" + cname)))
        else:
            mod = importlib.import_module(name)
            suite = unittest.TestLoader().loadTestsFromModule(mod)
        skip = set(json.loads(os.environ.get("DOCS_VERIFY_SKIP_CLASSES") or "[]"))
        if skip:
            def flat(su):
                for t in su:
                    if isinstance(t, unittest.TestSuite):
                        yield from flat(t)
                    else:
                        yield t
            keep = unittest.TestSuite()
            for t in flat(suite):
                if type(t).__name__ in skip:
                    tid = t.id()
                    fh.write(json.dumps({"t": "r", "id": tid, "cls": type(t).__name__, "method": tid.split(".")[-1],
                                         "status": "skip", "msg": "real-terminal class: run with --tmux"}) + "\n")
                else:
                    keep.addTest(t)
            suite = keep
        r = Rec()
        suite.run(r)
    except Exception:
        fh.write(json.dumps({"t": "r", "id": name + " (import)", "cls": "", "method": "", "status": "error",
                             "msg": traceback.format_exc()[-4000:]}) + "\n")
    fh.write(json.dumps({"t": "end"}) + "\n")
    fh.close()
    return 0


def lint_worker(out_file, set_names_json):
    """docs_lint.py's MUST_BE_ZERO categories for these sets, every file and line."""
    sys.path.insert(0, HERE)
    import docs_lint as L
    names = json.loads(set_names_json)
    sets, missing, plain = L.discover()
    sets.update(L.discover_sites())
    res = {"sets": {}, "unknown": [n for n in names if n not in sets]}
    files = sorted({p for n in names if n in sets for p in sets[n]})
    work = [(p, p in plain) for p in files]
    results = {}
    if len(work) > 64:
        with cf.ProcessPoolExecutor(2) as ex:
            for r in ex.map(L.lint_file, work, chunksize=64):
                results[r[0]] = r[1:]
    else:
        for w in work:
            r = L.lint_file(w)
            results[r[0]] = r[1:]
    must = set(L.MUST_BE_ZERO)
    escapes = {}
    if len(work) > 64:
        with cf.ProcessPoolExecutor(2) as ex:
            for p, hits in ex.map(escape_scan, files, chunksize=64):
                escapes[p] = hits
    else:
        for p in files:
            escapes[p] = escape_scan(p)[1]
    for n in names:
        if n not in sets:
            continue
        hits = []
        for p in sets[n]:
            _sz, c, _e, lines = results[p]
            for k in sorted(must):
                if c.get(k):
                    hits.append({"path": p, "cat": k, "n": c[k], "lines": (lines or {}).get(k, [])[:20]})
        esc = [{"path": p, "n": len(escapes[p]), "lines": escapes[p][:12]} for p in sets[n] if escapes.get(p)]
        res["sets"][n] = {"files": len(sets[n]), "hits": hits, "no_cached_page": missing.get(n, 0), "escapes": esc}
    with open(out_file, "w", encoding="utf-8") as fh:
        json.dump(res, fh)
    return 0


ESC_ANY = re.compile(r"\\([!-/:-@\[-`{-~])")
IDENT_ESC = re.compile(r"[A-Za-z0-9]\\[_*]|\\[_*][A-Za-z0-9]")


def escape_scan(path):
    """Ruling 13: markdown escape backslashes the reader would see, outside
    code (fences, indented blocks, code spans). Allowed: \\| in a table row; a
    \\* or \\_ that is not part of an identifier-like token (it would
    otherwise emphasize). -> (path, [(line, text)])."""
    sys.path.insert(0, HERE)
    import mdnorm
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return path, []
    if "\\" not in text:
        return path, []
    lines = text.split("\n")
    try:
        cls = mdnorm.classify(lines)
    except Exception:
        return path, []
    out = []
    for i, (line, c) in enumerate(zip(lines, cls)):
        if c != "p" or "\\" not in line:
            continue
        spans = mdnorm.code_spans(line)
        prose, last = [], 0
        for a, b in spans or ():
            prose.append(line[last:a])
            prose.append(" " * (b - a))
            last = b
        prose.append(line[last:])
        pl = "".join(prose)
        table = line.lstrip().startswith("|")
        bad = False
        for m in ESC_ANY.finditer(pl):
            ch = m.group(1)
            if ch == "|" and table:
                continue
            if ch == "\\":
                continue  # an escaped backslash is the author's backslash
            if ch in "*_" and not IDENT_ESC.search(pl[max(0, m.start() - 1):m.end() + 1]):
                continue
            bad = True
            break
        if bad:
            out.append((i + 1, line.strip()[:160]))
    return path, out


# ── entries ───────────────────────────────────────────────────────────────────

class Entry(object):
    def __init__(self, key, label, kind, specs, walk_key, group=None):
        self.key, self.label, self.kind, self.specs, self.walk_key, self.group = key, label, kind, specs, walk_key, group
        self.scopes = []
        self.frozen = []      # frozen set rel paths
        self.providers = []   # DATA/<provider>
        self.lint_sets, self.audit_names, self.parity_targets = [], [], []
        self.oracle_files, self.test_files = [], []

    def tokens(self):
        return [self.key] + ALIASES.get(self.key, [])


def enumerate_entries(vdir, timeout):
    f = os.path.join(vdir, "enum.json")
    rc, tail = run(["nvim", "--headless", "-l", PROBE, "enum", f], "enum", timeout, os.path.join(vdir, "enum.log"))
    try:
        with open(f, encoding="utf-8") as fh:
            en = json.load(fh)
    except (OSError, ValueError):
        fb = os.path.join(ROOT_OUT, "enum.json")
        log("live enumeration failed (rc %s); using %s" % (rc, fb))
        with open(fb, encoding="utf-8") as fh:
            en = json.load(fh)
    groups = en.get("groups") or {}
    out, seen = [], {}
    for r in en.get("root", []):
        k = r.get("key")
        if not k or k in ("books", "list", "update"):
            continue
        if k in groups:
            for m in groups[k]["members"]:
                e = Entry(m, "%s / %s" % (groups[k]["name"].split(" (")[0], m), "member", ["member:%s:%s" % (k, m)], k, k)
                out.append(e)
                seen[m] = e
            continue
        e = Entry(k, r.get("label") or k, "root", ["root:%s" % k], k)
        out.append(e)
        seen[k] = e
    for h in en.get("hidden", []):
        if h["key"] in seen:
            continue
        e = Entry(h["key"], h["name"], "hidden", ["hidden:%s" % h["key"]], h["key"])
        out.append(e)
        seen[h["key"]] = e
    for b in en.get("books", []):
        t = b["title"]
        k = b.get("key") or "book:" + slug(t).lower()
        if k in seen:  # a hidden key that is also a book (qemu-internals)
            seen[k].specs.append("book:%s" % t)
            seen[k].walk_key = "books@" + t
            continue
        e = Entry(k, t, "book", ["book:%s" % t], "books@" + t)
        out.append(e)
        seen[k] = e
    return out, groups


SCOPES_LUA = r"""
vim.opt.rtp:prepend(%r)
local docs = require("config.docs")
local keys = vim.json.decode(table.concat(vim.fn.readfile(%r), "\n"))
local out = {}
for _, k in ipairs(keys) do
  local ok, s = pcall(docs._set_scopes, k)
  out[k] = (ok and type(s) == "table") and s or vim.NIL
end
vim.fn.writefile({ vim.json.encode(out) }, %r)
"""


def load_scopes(entries, vdir, timeout):
    kf, of, lf = (os.path.join(vdir, x) for x in ("scope_keys.json", "scopes.json", "scopes.lua"))
    with open(kf, "w") as fh:
        json.dump([e.key for e in entries if not e.key.startswith("book:")], fh)
    with open(lf, "w") as fh:
        fh.write(SCOPES_LUA % (CONFIG, kf, of))
    run(["nvim", "--headless", "-l", lf], "scopes", timeout, os.path.join(vdir, "scopes.log"))
    try:
        with open(of, encoding="utf-8") as fh:
            sc = json.load(fh)
    except (OSError, ValueError):
        sc = {}
    for e in entries:
        e.scopes = [p for p in (sc.get(e.key) or []) if isinstance(p, str)]
        if not e.scopes and e.key.startswith("book:"):
            pass
        fz, pv = [], []
        for p in e.scopes:
            p = os.path.normpath(p)
            if p.startswith(FROZEN + os.sep):
                fz.append(os.path.relpath(p, FROZEN))
            elif p.startswith(DATA + os.sep):
                pv.append(os.path.relpath(p, DATA).split(os.sep)[0])
        for x in EXTRA_FROZEN.get(e.key, []):
            if os.path.isdir(os.path.join(FROZEN, x)):
                fz.append(x)
        e.frozen = sorted(set(fz))
        e.providers = sorted(set(pv))


def derive_sets(entries, lint_names, parity_targets):
    for e in entries:
        ls = set()
        for rel in e.frozen:
            for n in lint_names:
                if not n.startswith("site ") and (rel == n or rel.startswith(n + "/") or n.startswith(rel + "/")):
                    ls.add(n)
        for p in e.providers:
            ls.update(n for n in lint_names if n.startswith("site %s/" % p))
        e.lint_sets = sorted(ls)
        au = set()
        for p in e.providers:
            if glob.glob(os.path.join(DATA, p, "*", "symbols.tsv")) + glob.glob(os.path.join(DATA, p, "*", "site", "symbols.tsv")) \
                    + glob.glob(os.path.join(DATA, p, "*", "api", "symbols.tsv")):
                au.add(p)
        for rel in e.frozen:
            top = rel.split("/")[0]
            if os.path.isfile(os.path.join(FROZEN, top, "symbols.tsv")):
                au.add(top)
        e.audit_names = sorted(au)
        pt = set()
        cands = set()
        for rel in e.frozen:
            cands.update({rel, rel.split("/")[0], os.path.basename(rel)})
        for t in parity_targets:
            if ":" in t:
                if t.split(":", 1)[1].split("/", 1)[0] in e.providers:
                    pt.add(t)
            elif t in cands:
                pt.add(t)
        e.parity_targets = sorted(pt)


def map_tests(entries, args):
    keys = {e.key for e in entries}
    files = sorted(os.path.basename(f) for f in glob.glob(os.path.join(TESTS, "test_*.py")))
    by_entry = collections.defaultdict(set)
    for f in files:
        if f in NOT_RUN or f.startswith("test_oracle_"):
            continue
        ks = set(TEST_MAP.get(f, []))
        for cm, cks in CLASS_MAP.items():
            if cm.startswith(f + "::"):
                ks.update(cks)
        if f not in TEST_MAP:  # named after a key: test_<key>_docs.py, test_audit_<key>.py, ...
            stem = f[5:-3]
            for k in keys:
                kk = k.replace("-", "_")
                if re.search(r"(^|_)%s(_|$)" % re.escape(kk), stem):
                    ks.add(k)
        for k in ks:
            by_entry[k].add(f)
    for e in entries:
        e.test_files = sorted(by_entry.get(e.key, ()))
        names = ORACLE_MAP.get(e.key)
        if names is None:
            names = [e.key.replace("-", "_")]
        e.oracle_files = [("test_oracle_%s.py" % n) for n in names if os.path.isfile(os.path.join(TESTS, "test_oracle_%s.py" % n))]


# ── oracle freshness ─────────────────────────────────────────────────────────

def oracle_projects(test_file):
    """PROJECT names whose TSVs the oracle test file reads, and its deps."""
    src = open(os.path.join(TESTS, test_file), encoding="utf-8").read()
    m = re.search(r'^PROJECT = "([^"]+)"', src, re.M)
    if m:
        mod = None
        for f in glob.glob(os.path.join(ORACLE_DIR, "oracle_*.py")):
            if re.search(r'^PROJECT = "%s"' % re.escape(m.group(1)), open(f, encoding="utf-8").read(), re.M):
                mod = os.path.basename(f)
                break
        return [m.group(1)], ["oracle_common.py", "oracle_run.py"] + ([mod] if mod else [])
    m = re.search(r'^MODULE = "([^"]+)"', src, re.M)
    if m:
        sys.path.insert(0, ORACLE_DIR)
        try:
            import oracle_rest_run
            projs = [v.PROJECT for v in oracle_rest_run.variants(m.group(1))]
        except Exception:
            projs = []
        return projs, ["oracle_common.py", "oracle_run.py", "oracle_rest_run.py", "oracle_rest_common.py",
                       "oracle_%s.py" % m.group(1)]
    return [], []


def tsv_fresh(project, deps, base):
    tsv = os.path.join(base, "oracle", project + ".tsv")
    if not os.path.exists(tsv):
        return False
    t = os.path.getmtime(tsv)
    return not any(os.path.isfile(os.path.join(ORACLE_DIR, d)) and os.path.getmtime(os.path.join(ORACLE_DIR, d)) > t
                   for d in deps)


# ── owners ───────────────────────────────────────────────────────────────────

def owner_from_label(s):
    s = (s or "").lower().strip()
    for o in OWNERS:
        if s.startswith(o):
            return o
    if s.startswith(("oracle", "harness", "test")):
        return "test"
    if "src.lua" in s or s.startswith("ui"):
        return "viewer"
    return None


def owner_guess(text, col):
    t = text or ""
    m = re.search(r"\[owner: ([^\]]+)\]", t) or re.search(r"^\s*\[(search|viewer|build|converter|content|test)[^\]]*\]", t, re.M)
    if m:
        o = owner_from_label(m.group(1))
        if o:
            return o
    tl = t.lower()
    last = next((x.strip() for x in reversed(tl.splitlines()) if x.strip()), "")
    if re.match(r"^[\w.]*(error|exception)\b", last) and not last.startswith("assertionerror"):
        return "test"  # the test crashed (ImportError, CalledProcessError, KeyError, ...)
    if re.search(r"timed? ?out|timeout after|probe_failed|analysis crashed|was not recorded|unexpected success", tl):
        return "test"
    if col == "Lint":
        return "converter"
    if col == "Parity":
        return "converter" if re.search(r"coverage|code block|heading", tl) else "content"
    if col in ("Grep", "File", "Symbol", "Audit") or re.search(
            r"docsgrep|docssymbol|docsfile|_grep_pipeline|rank|no match|top \d|ranked|scope|grep", tl):
        if re.search(r"symbols\.tsv|index line|bad line|wrong page|anchor", tl):
            return "build"
        return "search"
    if col in ("Menus", "UI", "Src") or re.search(r"ctrl-g|picker|preview|menu|label|landing|opens|gd\b|explore source", tl):
        return "viewer"
    if re.search(r"lint|escape|raw html|entity|markup|render|heading|fence|table|smartquote", tl):
        return "converter"
    if re.search(r"not built|not on disk|missing page|symbols|index|site|version", tl):
        return "build"
    if re.search(r"upstream|missing from|absent|gap", tl):
        return "content"
    return "test" if col == "Tests" and "error" in tl[:200] else "viewer" if col == "Menus" else "search"


# ── checks ────────────────────────────────────────────────────────────────────

class Results(object):
    """Per (entry, column): failures, passes, skips, notes."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cells = collections.defaultdict(lambda: {"fail": [], "pass": 0, "skip": 0, "na": [], "notes": []})
        self.global_fail = []
        self.jobs = []

    def fail(self, key, col, fid, msg, owner, shared=False, source=""):
        with self.lock:
            self.cells[(key, col)]["fail"].append({"id": fid, "msg": (msg or "")[:3000], "owner": owner,
                                                   "shared": shared, "source": source})

    def ok(self, key, col, n=1):
        with self.lock:
            self.cells[(key, col)]["pass"] += n

    def skip(self, key, col, n=1):
        with self.lock:
            self.cells[(key, col)]["skip"] += n

    def na(self, key, col, why):
        with self.lock:
            self.cells[(key, col)]["na"].append(why)

    def note(self, key, col, s):
        with self.lock:
            self.cells[(key, col)]["notes"].append(s)


_RX = {}


def mention_rx(e):
    """A regex for an entry (or a bare key) as a word: qemu, not qemu-nyx."""
    key = e if isinstance(e, str) else e.key
    if key not in _RX:
        toks = sorted({key} | set(ALIASES.get(key, [])), key=len, reverse=True)
        _RX[key] = re.compile(r"(?<![\w-])(%s)(?![\w-])" % "|".join(re.escape(t) for t in toks), re.I)
    return _RX[key]


class TestJob(object):
    def __init__(self, file, column, keys, env=None, timeout=900, tag=None, cls_keys=None, note=""):
        self.file, self.column, self.keys = file, column, list(keys)
        self.env = env or {}
        self.timeout = timeout
        self.tag = tag or file[:-3]
        self.cls_keys = cls_keys  # callable(cls_name) -> keys or None
        self.note = note
        self.records = []
        self.rc = None
        self.secs = 0


def run_test_job(job, vdir, scale):
    out = os.path.join(vdir, "tests", job.tag + ".jsonl")
    lf = os.path.join(vdir, "tests", job.tag + ".log")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    t = time.time()
    env = {"DOCS_NO_TMUX": "1", "DOCS_NO_SPEED": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    env.update(job.env)
    done = False
    if RESUME and os.path.exists(out) and not job.env.get("ORACLE_TEST_RUN"):
        with open(out, encoding="utf-8", errors="replace") as fh:
            done = any('"t": "end"' in ln for ln in fh)
    if done:
        job.rc, tail = 0, ""
    else:
        job.rc, tail = run([sys.executable, os.path.abspath(__file__), "--_unittest", out, os.path.join(TESTS, job.file)],
                           job.tag, int(job.timeout * scale), lf, env=env)
    job.secs = time.time() - t
    recs, ended = [], False
    try:
        with open(out, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                if d.get("t") == "end":
                    ended = True
                else:
                    recs.append(d)
    except OSError:
        pass
    if not ended:
        why = {124: "timed out after %ds" % int(job.timeout * scale), 130: "interrupted"}.get(job.rc, "exit %s" % job.rc)
        recs.append({"id": "%s (run)" % job.file, "cls": "", "method": "", "status": "error",
                     "msg": "%s: the test run did not finish (%s); log %s\n%s" % (job.file, why, lf, tail[-1500:])})
    job.records = recs
    log("tests %-40s %5.0fs  %d results%s" % (job.tag, job.secs, len(recs), "" if ended else "  (incomplete: %s)" % job.rc))


ROOT_COLUMN = {"opens": "Menus", "levels": "Menus", "rows": "Menus", "pages": "Menus", "preview": "Menus",
               "label_first": "Menus", "nav": "Menus", "no_builds": "Menus", "grep": "Grep", "negative": "Grep",
               "file": "File", "symbol": "Symbol", "source": "Src"}


def attribute(job, entries_by_key, res):
    """Results of one test file -> cells. The file (or class) covers a set of
    keys; a failure goes to the keys it names among them, else to all of them
    (shared); only selected entries get cells. A file covering no key is
    global: a failure naming a selected entry goes to it, else to (global)."""
    for r in job.records:
        col = job.column
        full = None
        if job.cls_keys:
            full = job.cls_keys(r.get("cls") or "")
            if not full:
                continue  # a class of an entry / target outside the selection
        if job.file == "test_root_entries.py":
            m = re.match(r"test_\d+_(\w+)", r.get("method") or "")
            if r.get("cls", "").startswith("Tmux_"):
                col = "UI"
            elif m:
                col = ROOT_COLUMN.get(m.group(1), "Menus")
        if r.get("cls") in UI_CLASSES.get(job.file, ()):
            col = "UI"
        if full is None:
            ck = CLASS_MAP.get("%s::%s" % (job.file, r.get("cls")))
            full = ck if ck is not None else (TEST_MAP.get(job.file) or job.keys)
        mine = [k for k in full if k in entries_by_key]
        text = "%s %s %s" % (r.get("id", ""), r.get("params", ""), r.get("msg", ""))
        st = r["status"]
        if st in ("pass", "xfail", "skip"):
            for k in mine:
                (res.ok if st != "skip" else res.skip)(k, col)
            continue
        own = owner_guess(r["id"] + "\n" + r.get("msg", ""), col)
        if full:
            named = [k for k in full if mention_rx(k).search(text)] if len(full) > 1 else list(full)
            shared = not named
            targets = [k for k in (named or full) if k in entries_by_key]
            for k in targets:
                res.fail(k, col, r["id"], r.get("msg", ""), own, shared and len(full) > 1, job.file)
            continue
        named = [k for k in entries_by_key if mention_rx(k).search(text)]
        for k in named:
            res.fail(k, col, r["id"], r.get("msg", ""), own, False, job.file)
        if not named:
            res.global_fail.append({"id": r["id"], "msg": r.get("msg", "")[:3000], "column": col, "owner": own,
                                    "source": job.file})


def check_lint(e, vdir, res, scale):
    if not e.lint_sets:
        res.na(e.key, "Lint", "no lint set covers the scope (%s)" % (", ".join(e.scopes) or "no scope"))
        res.na(e.key, "Escapes", "no page set on disk to scan (%s)" % (", ".join(e.scopes) or "no scope"))
        return
    out = os.path.join(vdir, "lint", slug(e.key) + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    prev_ok = False
    if RESUME and os.path.exists(out):
        try:
            prev_ok = set(json.load(open(out, encoding="utf-8"))["sets"]) | set(json.load(open(out, encoding="utf-8")).get(
                "unknown", [])) == set(e.lint_sets)
        except (OSError, ValueError, KeyError):
            prev_ok = False
    rc, tail = (0, "") if prev_ok else run([sys.executable, os.path.abspath(__file__), "--_lint", out, json.dumps(e.lint_sets)],
                                           "lint-" + slug(e.key), int(900 * scale), out + ".log")
    try:
        d = json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError):
        res.fail(e.key, "Lint", "lint run", "docs_lint did not finish (rc %s): %s" % (rc, tail[-800:]), "test")
        return
    for n, s in d["sets"].items():
        if not s["hits"]:
            res.ok(e.key, "Lint")
        for h in s["hits"]:
            rel = h["path"].replace(FROZEN + "/", "Resources/docs/").replace(DATA + "/", "~/.local/share/nvim/docs/")
            res.fail(e.key, "Lint", "%s: %s %s" % (n, h["cat"], rel), "%s x%d at lines %s" % (h["cat"], h["n"], ",".join(map(str, h["lines"]))),
                     "converter", source="docs_lint.py")
    for n, st in d["sets"].items():
        esc = st.get("escapes") or []
        if not esc:
            res.ok(e.key, "Escapes")
        for x in esc[:200]:
            rel = x["path"].replace(FROZEN + "/", "Resources/docs/").replace(DATA + "/", "~/.local/share/nvim/docs/")
            res.fail(e.key, "Escapes", "%s: %s (%d lines)" % (n, rel, x["n"]),
                     "\n".join("%d: %s" % (ln, t) for ln, t in x["lines"]), "converter", source="ruling 13 scan")
        if len(esc) > 200:
            res.note(e.key, "Escapes", "%s: %d files with visible escapes, 200 listed" % (n, len(esc)))
    for n in d.get("unknown", []):
        res.note(e.key, "Lint", "lint set %s not found" % n)


AUDIT_LINE = re.compile(r"^\s+(NOT FOUND|WRONG PAGE|BAD LINE|NOT IN PAGE)\s+(.*)$")


def check_audit(e, vdir, res, scale):
    if not e.audit_names:
        res.na(e.key, "Audit", "no symbol index (symbols.tsv) in the entry's sets")
        return
    lf = os.path.join(vdir, "audit", slug(e.key) + ".log")
    os.makedirs(os.path.dirname(lf), exist_ok=True)
    deps = [os.path.join(HERE, "docs_grep_audit.lua"), os.path.join(HERE, "docs_grep_fmt.py"),
            os.path.join(CONFIG, "lua", "config", "docs.lua"), os.path.join(CONFIG, "lua", "config", "docs", "search.lua")]
    for n in e.audit_names:
        deps += glob.glob(os.path.join(DATA, n, "*", "symbols.tsv")) + glob.glob(os.path.join(DATA, n, "*", "*", "symbols.tsv"))
        deps += glob.glob(os.path.join(FROZEN, n, "*.tsv"))
    newest = max([os.path.getmtime(d) for d in deps if os.path.exists(d)] or [0])
    old = open(lf, encoding="utf-8", errors="replace").read() if os.path.exists(lf) else ""
    if AUDIT_REUSE and os.path.getmtime(lf if old else HERE) > newest and ("PASS:" in old or "FAIL:" in old) and \
            old.startswith("#audit " + " ".join(e.audit_names) + "\n"):
        res.note(e.key, "Audit", "reused the audit of %s (newer than its inputs; --fresh re-runs)" %
                 time.strftime("%F %T", time.localtime(os.path.getmtime(lf))))
        rc = 0
    else:
        rc, _tail = run(["sh", "-c", 'echo "#audit $*"; exec nvim --headless -l "$0" "$@"',
                         os.path.join(HERE, "docs_grep_audit.lua")] + e.audit_names,
                        "audit-" + slug(e.key), int(2700 * scale), lf)
    txt = open(lf, encoding="utf-8", errors="replace").read() if os.path.exists(lf) else ""
    if rc == 124 or ("PASS:" not in txt and "FAIL:" not in txt):
        res.fail(e.key, "Audit", "docs_grep_audit.lua %s" % " ".join(e.audit_names),
                 "the audit did not finish (rc %s); log %s\n%s" % (rc, lf, txt[-800:]), "test")
        return
    section = ""
    nfail = 0
    for ln in txt.splitlines():
        if ln and not ln.startswith(" ") and ":" in ln and ("symbols" in ln):
            section = ln.split(":")[0]
        m = AUDIT_LINE.match(ln)
        if m:
            nfail += 1
            kind = m.group(1)
            own = {"NOT FOUND": "search", "WRONG PAGE": "build", "BAD LINE": "build", "NOT IN PAGE": "converter"}[kind]
            res.fail(e.key, "Audit", "%s: %s %s" % (section, kind, m.group(2)[:160]), ln.strip(), own, source="docs_grep_audit.lua")
        elif re.match(r"^\s+\.\.\. (\d+) more", ln):
            res.note(e.key, "Audit", "%s: %s (listed failures are capped)" % (section, ln.strip()))
        elif ln.startswith("MISS "):
            nfail += 1
            res.fail(e.key, "Audit", "fixed query: " + ln[5:].strip(), ln, "search", source="docs_grep_audit.lua")
    if nfail == 0 and "PASS:" in txt:
        res.ok(e.key, "Audit")
    elif nfail == 0:
        m = re.search(r"FAIL: (\d+) problems", txt)
        res.fail(e.key, "Audit", "audit", "FAIL: %s problems (see %s)" % (m.group(1) if m else "?", lf), "search")


def walker_owner(cls):
    if cls.startswith("search:"):
        return "search"
    if cls.startswith(("lint", "page: ")) and cls != "page: wrong filetype":
        return "converter"
    if cls.startswith("link: "):
        return "build"
    return "viewer"


def check_walker(e, res):
    f = os.path.join(WALK, walk_slug(e.walk_key) + ".json")
    if not os.path.exists(f):
        res.note(e.key, "Walker", "no walk result (%s); run with --walk" % os.path.basename(f))
        return
    try:
        d = json.load(open(f, encoding="utf-8"))
    except (OSError, ValueError) as ex:
        res.fail(e.key, "Walker", "walk result", "unreadable %s: %s" % (f, ex), "test")
        return
    shared = e.walk_key != e.key and not e.walk_key.startswith("books@")
    counts = d.get("counts") or {}
    fails = d.get("failures") or {}
    for cls, ex in sorted(fails.items()):
        n = counts.get(cls, len(ex))
        res.fail(e.key, "Walker", "%s (%d)" % (cls, n), "\n".join(str(x) for x in ex[:8]), walker_owner(cls), shared,
                 "walk/" + os.path.basename(f))
    if not fails:
        res.ok(e.key, "Walker")
    if not d.get("walk_complete"):
        res.note(e.key, "Walker", "walk incomplete (%s)" % os.path.basename(f))


# tools that write <dir>/<slug>.json per entry (docs_invariants.py,
# docs_src_invariants.py, docs_ui_smoke.py): {"checks": {COL: {"passed": N,
# "failures": [{"id", "msg", "owner"}], "counts": {}} | {"na": why}}, "complete": bool}
TOOLS = {
    "invariants": ("docs_invariants.py", ["--tier", "fast"], 900),
    "src": ("docs_src_invariants.py", [], 1800),
    "ui": ("docs_ui_smoke.py", [], 1200),
}


SWEEP = os.path.expanduser("~/Scratch/docs/sweep")  # docs_ui_smoke / docs_src_invariants sweep outputs


def tool_json(name, vdir, key):
    """The newest result of a tool for an entry: <vdir>/<tool>/ or the sweep's."""
    cands = [os.path.join(vdir, name, walk_slug(key) + ".json"), os.path.join(SWEEP, name, walk_slug(key) + ".json")]
    cands = [c for c in cands if os.path.exists(c)]
    return max(cands, key=os.path.getmtime) if cands else cands and cands[0] or os.path.join(vdir, name, walk_slug(key) + ".json")


def check_tool(name, e, vdir, res, scale, run_it, extra=()):
    script, opts, tmo = TOOLS[name]
    d = os.path.join(vdir, name)
    f = os.path.join(d, walk_slug(e.key) + ".json")
    if not run_it:
        f = tool_json(name, vdir, e.key)
    if run_it and RESUME and os.path.exists(f):
        try:
            prev = json.load(open(f, encoding="utf-8"))
            want_tier = "full" if "full" in extra else "fast"
            if prev.get("complete") and (name != "invariants" or prev.get("tier") == want_tier):
                run_it = False
        except (OSError, ValueError):
            pass
    if run_it:
        if not os.path.isfile(os.path.join(HERE, script)):
            res.note(e.key, "Tests", "%s does not exist yet" % script)
            return
        os.makedirs(d, exist_ok=True)
        cmd = [sys.executable, os.path.join(HERE, script), "--entry", e.key, "--jobs", "1", "--out", d] + opts + list(extra)
        if name == "invariants":
            cmd += ["--spec", e.specs[0]]  # paired with --entry
        if "full" in extra:
            tmo *= 4
        rc, tail = run(cmd, "%s-%s" % (name, slug(e.key)), int(tmo * scale), f[:-5] + ".log")
        if rc not in (0, 1) and not os.path.exists(f):
            res.fail(e.key, "Tests", "%s %s" % (script, e.key), "did not finish (rc %s): %s" % (rc, tail[-800:]), "test")
            return
    if not os.path.exists(f):
        return
    try:
        dj = json.load(open(f, encoding="utf-8"))
    except (OSError, ValueError) as ex:
        res.fail(e.key, "Tests", "%s result" % script, "unreadable %s: %s" % (f, ex), "test")
        return
    for col, c in (dj.get("checks") or {}).items():
        if col not in COLS:
            continue
        if c.get("na"):
            res.na(e.key, col, "%s: %s" % (script, c["na"]))
            continue
        res.ok(e.key, col, c.get("passed", 0) or 0)
        counts = c.get("counts") or {}
        for fl in c.get("failures") or []:
            res.fail(e.key, col, fl.get("id", "?"), fl.get("msg", ""), fl.get("owner") if fl.get("owner") in OWNERS
                     else owner_guess(fl.get("msg", ""), col), source=script)
        listed = len(c.get("failures") or [])
        total = sum(v for v in counts.values() if isinstance(v, int)) if counts else listed
        if total > listed:
            res.note(e.key, col, "%s: %d failures, %d listed (counts: %s)" % (script, total, listed, counts))
    if not dj.get("complete", True):
        res.note(e.key, "Tests", "%s: incomplete run" % script)


def check_canaries(e, vdir, res):
    f = os.path.join(vdir, "canaries.json")
    try:
        r = json.load(open(f, encoding="utf-8"))["entries"].get(e.key)
    except (OSError, ValueError, KeyError):
        r = None
    if not r:
        res.note(e.key, "Canaries", "no canary run for this entry (docs_canaries.py --entry %s)" % e.key)
        return
    if r.get("error"):
        res.fail(e.key, "Canaries", "canary baseline", r["error"], "test", source="docs_canaries.py")
        return
    for m, x in sorted((r.get("mutations") or {}).items()):
        st = x.get("status")
        if st == "killed":
            res.ok(e.key, "Canaries")
        elif st == "n/a":
            res.note(e.key, "Canaries", "%s: n/a (%s)" % (m, x.get("why")))
        else:
            res.fail(e.key, "Canaries", "%s %s" % (m, st), "%s; %s" % (x.get("why") or "no check turned red: a hole in the suite",
                                                                    json.dumps(x.get("info") or {})), "test",
                     source="docs_canaries.py")


# ── report ───────────────────────────────────────────────────────────────────

def cell_status(c, col):
    if c is None:
        return "-"
    if c["fail"]:
        return "✗"
    if c["pass"]:
        return "✓"
    if c["na"] or c["skip"]:
        return "n-a"
    return "-"


def md(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def write_reports(entries, res, args, out_dir, started, jobs_info):
    vdir = os.path.join(out_dir, "verify")
    fdir = os.path.join(vdir, "fail")
    os.makedirs(fdir, exist_ok=True)
    for f in glob.glob(os.path.join(fdir, "*.md")):
        os.remove(f)
    rows, js = [], {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "args": vars(args),
                    "runtime_s": round(time.time() - started), "columns": COLS, "owners": OWNER_DESC, "entries": {},
                    "global_failures": res.global_fail, "jobs": jobs_info}
    owner_tot = collections.Counter()
    green = red = incomplete = 0
    for e in entries:
        cells, cj = {}, {}
        fails_md = []
        for col in COLS:
            c = res.cells.get((e.key, col))
            st = cell_status(c, col)
            cells[col] = st
            cj[col] = {"status": st}
            if c:
                cj[col].update({"passed": c["pass"], "skipped": c["skip"], "na": c["na"], "notes": c["notes"],
                                "failures": c["fail"]})
                for f in c["fail"]:
                    owner_tot[f["owner"]] += 1
            if st == "✗":
                fails_md.append("## %s\n" % col)
                fails_md.append("%d failure(s); owners: %s\n" % (len(c["fail"]), ", ".join(
                    "%s %d" % kv for kv in collections.Counter(f["owner"] for f in c["fail"]).most_common())))
                for f in c["fail"]:
                    msg = f["msg"].strip()
                    fails_md.append("- **[%s]** `%s`%s%s" % (f["owner"], f["id"].replace("`", "'")[:300],
                                                              " (shared: names no entry)" if f["shared"] else "",
                                                              (" — " + f["source"]) if f.get("source") else ""))
                    if msg:
                        fails_md.append("\n  ```\n" + "\n".join("  " + x for x in msg[-1500:].splitlines()) + "\n  ```")
                for n in c["notes"]:
                    fails_md.append("- note: %s" % n)
                fails_md.append("")
        ff = os.path.join(fdir, slug(e.key) + ".md")
        if fails_md:
            with open(ff, "w", encoding="utf-8") as fh:
                fh.write("# %s (`%s`)\n\nFrom docs_verify_all.py, %s.\n\n" % (e.label, e.key, js["generated"]))
                fh.write("\n".join(fails_md) + "\n")
        is_red = any(v == "✗" for v in cells.values())
        is_inc = any(cells[c] == "-" for c in COLS if c not in ("UI", "Canaries"))
        red += is_red
        green += not is_red
        incomplete += (not is_red) and is_inc
        rows.append((e, cells, ff))
        js["entries"][e.key] = {"label": e.label, "kind": e.kind, "specs": e.specs, "scopes": e.scopes,
                                "lint_sets": e.lint_sets, "audit": e.audit_names, "parity_targets": e.parity_targets,
                                "test_files": e.test_files, "oracle_files": e.oracle_files, "walk_key": e.walk_key,
                                "status": "red" if is_red else "green", "cells": cj}
    what = ("core" if getattr(args, "scope", "") == "core" else "focus") if args.focus else "selected" if args.entry else "all"
    js["summary"] = {"scope": what, "entries": len(entries), "green": green, "red": red,
                     "green_with_missing_columns": incomplete, "failures_by_owner": dict(owner_tot.most_common()),
                     "global_failures": len(res.global_fail)}
    with open(os.path.join(out_dir, "checklist.json"), "w", encoding="utf-8") as fh:
        json.dump(js, fh, indent=1, ensure_ascii=False)
    L = ["# :Docs verification checklist", "",
         "Generated %s by `docs_verify_all.py %s` in %d min." % (
             js["generated"], " ".join(sys.argv[1:]), (time.time() - started) / 60), "",
         "**%s entries: %d green / %d red** (%d of the green have columns without data: \"-\")." % (
             what.capitalize(), green, red, incomplete), "",
         "Failures by owner: " + (", ".join("**%s** %d" % kv for kv in owner_tot.most_common()) or "none") +
         ("; not attributable to an entry: %d (end of this page)." % len(res.global_fail) if res.global_fail else "."), "",
         "✓ pass · ✗ fail (links to the failing ids) · n-a not applicable / all skipped · - no data yet", "",
         "| Entry | key | " + " | ".join(COLS) + " |",
         "|---|---|" + "---|" * len(COLS)]
    for e, cells, ff in rows:
        rel = os.path.relpath(ff, out_dir)
        L.append("| %s | `%s` | %s |" % (md(e.label[:60]), e.key, " | ".join(
            "[✗](%s#%s)" % (rel, c.lower()) if cells[c] == "✗" else cells[c] for c in COLS)))
    if res.global_fail:
        L += ["", "## Not attributable to an entry", ""]
        for g in res.global_fail[:200]:
            L.append("- [%s] `%s` (%s, %s): %s" % (g["owner"], g["id"][:200], g["column"], g["source"],
                                                   md(g["msg"].strip().splitlines()[-1] if g["msg"].strip() else "")[:300]))
    L += ["", "Owners: " + "; ".join("**%s** = %s" % kv for kv in OWNER_DESC.items()), ""]
    with open(os.path.join(out_dir, "CHECKLIST.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return js["summary"]


# ── sign-off table (owner: "find everything, miss nothing") ───────────────────

DOC_EXT = re.compile(r"\.(rst|md|txt|html?|texi|adoc|hx|json)(:|$)", re.I)


def oracle_stats(e, vdir):
    """Per oracle project of the entry: names, both-found, misses, where the
    names came from (source files vs documentation files)."""
    import csv
    out = []
    for f in e.oracle_files:
        projs, deps = oracle_projects(f)
        shared = sum(1 for v in ORACLE_MAP.values() if f[len("test_oracle_"):-3] in v) > 1
        if shared and e.key in projs:
            projs = [e.key]  # a module shared by several entries (man1..man8): this member's project only
        for p in projs:
            # the newest TSV: the shared one (full runs) or the private one
            # (sampled / judged-as-is copies of this runner)
            cands = [os.path.join(b, "oracle", p + ".tsv") for b in (os.path.join(vdir, "oracle_scratch"), ORACLE_SHARED)]
            cands = [c for c in cands if os.path.exists(c)]
            tsv = max(cands, key=os.path.getmtime) if cands else None
            if not tsv:
                out.append({"project": p, "missing_tsv": True})
                continue
            with open(tsv, encoding="utf-8", errors="replace") as fh:
                rows = list(csv.DictReader(fh, delimiter="\t"))
            # the oracle's own verdict per name: a documented name must be
            # found (found == yes: grep / symbol / file as the oracle requires);
            # a source-only name must be somewhere (docs or the Source API:
            # found in {docs, api}). sym_rank is only set where the oracle ran
            # the :DocsSymbol check; an empty one is "not checked", not a miss.
            doc = [r for r in rows if r.get("class") == "documented"]
            dmiss = [r for r in doc if r.get("found") != "yes"]
            snow = [r for r in rows if r.get("class") == "source-only" and r.get("found") == "no"]
            symchk = [r for r in rows if (r.get("sym_rank") or "") != ""]
            sym_not_first = [r for r in symchk if r.get("sym_rank") != "1"]
            where = [r.get("where") or "" for r in rows]
            from_docs = sum(1 for w in where if DOC_EXT.search(w.split(":")[0] if w else ""))
            out.append({"project": p, "names": len(rows), "missed": len(dmiss) + len(snow),
                        "documented": len(doc), "documented_missed": len(dmiss), "source_only_nowhere": len(snow),
                        "sym_checked": len(symchk), "sym_not_first": len(sym_not_first),
                        "from_doc_files": from_docs, "tsv": tsv,
                        "stale": not tsv_fresh(p, deps, ORACLE_SHARED)})
            continue
    return out


def write_signoff(entries, out_dir, vdir, res=None):
    rows, js = [], {}
    for e in entries:
        nodata = [c for c in ("File", "Grep", "Symbol", "Oracle", "Parity", "Tests", "Audit", "Src", "UI")
                  if res is not None and cell_status(res.cells.get((e.key, c)), c) == "-"]
        o = oracle_stats(e, vdir)
        inv = {}
        try:
            inv = json.load(open(os.path.join(vdir, "invariants", walk_slug(e.key) + ".json"), encoding="utf-8"))
        except (OSError, ValueError):
            pass
        ck = inv.get("checks") or {}
        gi = (ck.get("Grep") or {}).get("info") or {}
        fi = (ck.get("File") or {}).get("info") or {}
        def nfail(col):
            c = ck.get(col) or {}
            return sum((c.get("counts") or {}).values()) if c.get("counts") else len(c.get("failures") or [])
        up = miss = 0
        for t in e.parity_targets:
            try:
                pj = json.load(open(os.path.join(PARITY, t.replace("/", "__") + ".json"), encoding="utf-8"))
                up += pj["summary"].get("upstream", 0)
                miss += pj["summary"].get("missing", 0)
            except (OSError, ValueError, KeyError):
                pass
        def tool(name, col):
            try:
                d = json.load(open(tool_json(name, vdir, e.key), encoding="utf-8"))
                c = d["checks"].get(col) or {}
                if c.get("na"):
                    return "n/a"
                return "%d / %d" % (c.get("passed", 0) + len(c.get("failures") or []), sum((c.get("counts") or {}).values())
                                    if c.get("counts") else len(c.get("failures") or []))
            except (OSError, ValueError, KeyError):
                return "-"
        esc = "-"
        try:
            lj = json.load(open(os.path.join(vdir, "lint", slug(e.key) + ".json"), encoding="utf-8"))
            esc = str(sum(len(s.get("escapes") or []) for s in lj["sets"].values())) + " files"
        except (OSError, ValueError, KeyError):
            pass
        on = sum(x.get("names", 0) for x in o)
        flags = []
        for x in o:
            if x.get("missing_tsv"):
                flags.append("%s: no TSV" % x["project"])
            else:
                if x["stale"]:
                    flags.append("%s stale" % x["project"])
                if x["names"] and x["from_doc_files"] > 0.5 * x["names"]:
                    flags.append("%s: %d%% of names taken from documentation files, not source (shallow?)" % (
                        x["project"], 100 * x["from_doc_files"] // x["names"]))
        r = {"key": e.key, "oracle": o, "oracle_names": on, "oracle_missed": sum(x.get("missed", 0) for x in o),
             "source_only_nowhere": sum(x.get("source_only_nowhere", 0) for x in o),
             "sym_checked": sum(x.get("sym_checked", 0) for x in o), "sym_not_first": sum(x.get("sym_not_first", 0) for x in o),
             "documented_missed": sum(x.get("documented_missed", 0) for x in o),
             "upstream_pages": up, "upstream_missing": miss, "local_pages": fi.get("pages"), "file_failures": nfail("File"),
             "headings": gi.get("headings"), "headings_checked": gi.get("headings_checked"),
             "grep_failures": nfail("Grep"), "symbol_failures": nfail("Symbol"), "escapes": esc,
             "src": tool("src", "Src"), "ui": tool("ui", "UI"), "flags": flags, "tier": inv.get("tier"),
             "unfinished": nodata + (["invariants %s tier" % (inv.get("tier") or "not run")] if inv.get("tier") != "full" else [])}
        js[e.key] = r
        rows.append(r)
    # "do not regress" (owner, 2026-12-01): every entry is compared with its
    # last sign-off (signoff_store.json keeps the latest row of every entry
    # across runs; each run's rows also go to signoff_history/)
    store_f = os.path.join(out_dir, "signoff_store.json")
    try:
        store = json.load(open(store_f, encoding="utf-8"))
    except (OSError, ValueError):
        store = {}

    def num(v):
        m = re.match(r"\s*(\d+)", str(v if v is not None else ""))
        return int(m.group(1)) if m else None
    worse_if_up = ["oracle_missed", "documented_missed", "source_only_nowhere", "sym_not_first", "upstream_missing",
                   "file_failures", "grep_failures", "symbol_failures", "escapes"]
    worse_if_down = ["local_pages", "headings_checked", "oracle_names"]
    regressions = []
    for k, r in js.items():
        p = (store.get(k) or {}).get("row")
        if not p:
            continue
        for m in worse_if_up + worse_if_down:
            a, b = num(p.get(m)), num(r.get(m))
            if a is None or b is None:
                continue
            if (m in worse_if_up and b > a) or (m in worse_if_down and b < a):
                regressions.append({"entry": k, "metric": m, "before": a, "after": b,
                                    "since": (store.get(k) or {}).get("at")})
    js_out = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "regressions": regressions,
              "entries": js}
    with open(os.path.join(out_dir, "signoff.json"), "w", encoding="utf-8") as fh:
        json.dump(js_out, fh, indent=1)
    hist = os.path.join(out_dir, "signoff_history")
    os.makedirs(hist, exist_ok=True)
    with open(os.path.join(hist, time.strftime("%Y%m%d-%H%M%S") + ".json"), "w", encoding="utf-8") as fh:
        json.dump(js_out, fh, indent=1)
    if not REPORT_ONLY or not os.path.exists(store_f):
        for k, r in js.items():
            store[k] = {"at": js_out["generated"], "row": {m: r.get(m) for m in worse_if_up + worse_if_down}}
        with open(store_f, "w", encoding="utf-8") as fh:
            json.dump(store, fh, indent=1)
    L = ["# :Docs sign-off (zero misses required)", ""]
    if regressions:
        L += ["## REGRESSIONS (worse than the entry's previous sign-off)", ""]
        for g in regressions:
            L.append("- **REGRESSION** `%s` %s: %s -> %s (previous sign-off %s)" % (
                g["entry"], g["metric"], g["before"], g["after"], g["since"]))
        L.append("")
    else:
        L += ["No regression against the previous sign-off of these entries.", ""]
    L += [
         "Generated %s from the last docs_verify_all.py run. Oracle: names = every name the oracle extracted "
         "from the source / upstream; missed = documented-upstream names the oracle did not find (grep / symbol / "
         "file as it requires) + source-only names in neither the docs nor the Source API; :DocsSymbol checked / "
         "not first = names whose exact :DocsSymbol row the oracle checked / of them not the first row. Headings: checked / total (the fast tier samples past a cap; "
         "--full checks all). Src / UI: checked / failed." % datetime.datetime.now().isoformat(timespec="seconds"), "",
         "| entry | oracle names / missed (documented not found, source-only nowhere) | :DocsSymbol checked / not first | upstream pages / missing | local pages / File failures "
         "| headings checked / total / Grep failures | Symbol failures | escapes | src | UI | unfinished | notes |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append("| `%s` | %s / %s | %s | %s / %s | %s / %s | %s / %s / %s | %s | %s | %s | %s | %s | %s |" % (
            r["key"], r["oracle_names"] or "-", ("%d (%d, %d)" % (r["oracle_missed"], r["documented_missed"], r["source_only_nowhere"]))
            if r["oracle_names"] else "-", "%d / %d" % (r["sym_checked"], r["sym_not_first"]) if r["oracle_names"] else "-",
            r["upstream_pages"] or "-", r["upstream_missing"] if r["upstream_pages"] else "-",
            r["local_pages"] if r["local_pages"] is not None else "-", r["file_failures"],
            r["headings_checked"] if r["headings_checked"] is not None else "-", r["headings"] if r["headings"] is not None else "-",
            r["grep_failures"], r["symbol_failures"], r["escapes"], r["src"], r["ui"],
            md(", ".join(r["unfinished"])) or "complete", md("; ".join(r["flags"]))[:300]))
    with open(os.path.join(out_dir, "SIGNOFF.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


# ── :DocsCheck hook ──────────────────────────────────────────────────────────

def docscheck_step(Step, names=(), fast=True):
    """docscheck.py's "verify" step: this runner (the fast tier: --fast, the
    invariants' fast tier, existing walker / parity / probe results) on the
    named entries, else the focus list; one PROBLEM per red cell."""
    st = Step("verify")
    out = OUT_DEFAULT
    cmd = [sys.executable, os.path.abspath(__file__), "--out", out] + (["--fast"] if fast else [])
    for n in names or ():
        cmd += ["--entry", n]
    p = subprocess.run(cmd, cwd=CONFIG, capture_output=True, text=True)
    try:
        js = json.load(open(os.path.join(out, "checklist.json"), encoding="utf-8"))
    except (OSError, ValueError):
        st.problem("docs_verify_all.py", "no checklist (exit %s): %s" % (p.returncode, p.stderr[-500:]))
        return st.done("runner failed", status="fail")
    for k, e in js["entries"].items():
        for col, c in e["cells"].items():
            if c["status"] == "✗":
                fl = c.get("failures") or []
                st.problem("%s/%s" % (k, col), "%d failure(s), e.g. [%s] %s" % (len(fl), fl[0]["owner"], fl[0]["id"][:160])
                           if fl else "failed")
    s = js["summary"]
    return st.done("%d green / %d red; %s" % (s["green"], s["red"], os.path.join(out, "CHECKLIST.md")))


# ── main ─────────────────────────────────────────────────────────────────────

def select(entries, groups, args):
    by = {e.key: e for e in entries}
    if args.all:
        return entries
    want = list(args.entry) if args.entry else list(CORE if getattr(args, "scope", None) == "core" else FOCUS)
    out = []
    for k in want:
        if k in groups:
            out += [by[m] for m in groups[k]["members"] if m in by]
        elif k in by:
            out.append(by[k])
        else:
            hits = [e for e in entries if e.label.lower() == k.lower() or (e.kind == "book" and k.lower() in e.label.lower())]
            if hits:
                out += hits
            else:
                log("no entry %r" % k)
    seen, uniq = set(), []
    for e in out:
        if e.key not in seen:
            seen.add(e.key)
            uniq.append(e)
    return uniq


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--focus", action="store_true", help="the ROUND3_PLAN.md focus list (default)")
    g.add_argument("--all", action="store_true", help="every entry (+ infrastructure suites)")
    ap.add_argument("--entry", action="append", default=[], help="an entry key (repeatable); group keys expand")
    ap.add_argument("--scope", choices=["focus", "core"], default="focus",
                    help="core: QEMU, Linux, GDB, Python/pydoc, LibAFL, AFL++, Nyx (CORE)")
    ap.add_argument("--fast", action="store_true", help="no oracle runs, no probes, no slow test files")
    ap.add_argument("--slow", action="store_true", help="also the slow test files (SLOW_TESTS)")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--walk", action="store_true", help="run the walker for the selected entries first")
    ap.add_argument("--walk-redo", action="store_true", help="with --walk: discard earlier walks")
    ap.add_argument("--parity", action="store_true", help="refresh docs_parity.py results first (network)")
    ap.add_argument("--probe", action="store_true", help="re-probe the root entries (else reuse the last probe)")
    ap.add_argument("--oracle-full", action="store_true", help="full oracle runs for stale TSVs (hours)")
    ap.add_argument("--oracle-sample", type=int, default=150)
    ap.add_argument("--oracle-rerun", action="store_true", help="with --oracle-full: re-run every oracle in full")
    ap.add_argument("--oracle-run", action="store_true", help="re-run stale oracle TSVs (sampled) instead of judging them as is")
    ap.add_argument("--tmux", action="store_true", help="the real-terminal classes (DOCS_TMUX_TESTS=1)")
    ap.add_argument("--only", default="", help="comma list of checks: tests,oracle,parity,lint,audit,walker,root,"
                    "invariants,src,ui")
    ap.add_argument("--no-invariants", action="store_true", help="read docs_invariants.py results, do not run it")
    ap.add_argument("--full", action="store_true", help="docs_invariants.py full tier (sentence samples, global)")
    ap.add_argument("--src", action="store_true", help="run docs_src_invariants.py (the :Docs src column)")
    ap.add_argument("--ui", action="store_true", help="run docs_ui_smoke.py (tmux smoke, the UI column)")
    ap.add_argument("--out", default=os.environ.get("DOCS_VERIFY_OUT") or OUT_DEFAULT)
    ap.add_argument("--fresh", action="store_true", help="re-run audits even when the last one is newer than its inputs")
    ap.add_argument("--resume", action="store_true",
                    help="keep the finished results of the last run in <out>/verify (complete test files, lint, "
                    "invariants of the same tier) and run only the rest")
    ap.add_argument("--report-only", action="store_true",
                    help="run nothing: judge the outputs the last run left in <out>/verify again")
    ap.add_argument("--timeout-scale", type=float, default=1.0)
    ap.add_argument("--_unittest", nargs=2, metavar=("OUT", "FILE"), help=argparse.SUPPRESS)
    ap.add_argument("--_lint", nargs=2, metavar=("OUT", "SETS"), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args._unittest:
        return unittest_worker(*args._unittest)
    if args._lint:
        return lint_worker(*args._lint)
    if not args.all and not args.entry:
        args.focus = True
    global REPORT_ONLY, AUDIT_REUSE, RESUME
    RESUME = args.resume
    REPORT_ONLY = args.report_only
    AUDIT_REUSE = not args.fresh
    only = {x for x in args.only.split(",") if x}

    def want(c):
        return not only or c in only

    started = time.time()
    try:
        os.nice(10)
    except OSError:
        pass
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGHUP, _on_signal)
    import atexit
    atexit.register(kill_all)
    out_dir = args.out
    vdir = os.path.join(out_dir, "verify")
    os.makedirs(vdir, exist_ok=True)
    scale = args.timeout_scale

    entries_all, groups = enumerate_entries(vdir, int(300 * scale))
    entries = select(entries_all, groups, args)
    log("%d entries enumerated, %d selected" % (len(entries_all), len(entries)))
    load_scopes(entries, vdir, int(300 * scale))
    sys.path.insert(0, HERE)
    import docs_lint as L
    lint_names = list(L.discover()[0]) + list(L.discover_sites())
    ptargets = [f[:-5].replace("__", "/") for f in os.listdir(PARITY) if f.endswith(".json")] if os.path.isdir(PARITY) else []
    derive_sets(entries, lint_names, ptargets)
    map_tests(entries, args)
    by_key = {e.key: e for e in entries}
    res = Results()
    jobs_info = []

    # walker / parity refresh first (they feed the judges)
    if args.walk and want("walker"):
        wk = sorted({e.walk_key for e in entries})
        cmd = [sys.executable, os.path.join(HERE, "docs_walk_all.py"), "run", "--jobs", str(max(1, min(4, args.jobs)))]
        for k in wk:
            cmd += ["--redo" if args.walk_redo else "--entry", k]
        log("walker: %d entries" % len(wk))
        rc, _ = run(cmd, "walker", int(6 * 3600 * scale), os.path.join(vdir, "walker.log"))
        jobs_info.append({"job": "walker", "rc": rc})
    if args.parity and want("parity"):
        tg = set()
        for e in entries:
            tg.update(e.frozen)
            tg.update("site:" + p for p in e.providers)
        cmd = [sys.executable, os.path.join(HERE, "docs_parity.py"), "--jobs", str(max(2, args.jobs))] + sorted(tg)
        log("parity: %d targets" % len(tg))
        rc, _ = run(cmd, "parity", int(4 * 3600 * scale), os.path.join(vdir, "parity.log"))
        jobs_info.append({"job": "parity", "rc": rc})
        ptargets = [f[:-5].replace("__", "/") for f in os.listdir(PARITY) if f.endswith(".json")]
        derive_sets(entries, lint_names, ptargets)

    # ── test jobs (each file once) ──
    tjobs = []
    if want("tests"):
        files = collections.defaultdict(set)
        for e in entries:
            for f in e.test_files:
                files[f].add(e.key)
        for f in GLOBAL_TESTS + (INFRA_TESTS if args.all else []):
            if os.path.isfile(os.path.join(TESTS, f)):
                files.setdefault(f, set())
        for f, ks in sorted(files.items()):
            if f in SLOW_TESTS and (args.fast or not (args.slow or args.all)):
                for k in ks:
                    res.note(k, FILE_COLUMN.get(f, "Tests"), "%s not run (slow; --slow)" % f)
                continue
            env = {}
            if args.tmux:
                env["DOCS_TMUX_TESTS"] = "1"
                env.pop("DOCS_NO_TMUX", None)
            if f in UI_CLASSES and not (args.tmux or args.ui):
                env["DOCS_VERIFY_SKIP_CLASSES"] = json.dumps(UI_CLASSES[f])
            if f == "test_src_lsp.py" and args.all:
                env["SRC_ALL"] = "1"
            tjobs.append(TestJob(f, FILE_COLUMN.get(f, "Tests"), sorted(ks), env,
                                 timeout=2400 if f in SLOW_TESTS else TEST_TIMEOUT.get(f, 1200)))
    if want("oracle"):
        ofiles = collections.defaultdict(set)
        for e in entries:
            if not e.oracle_files:
                res.na(e.key, "Oracle", "no oracle module")
            for f in e.oracle_files:
                ofiles[f].add(e.key)
        priv = os.path.join(vdir, "oracle_scratch")
        for f, ks in sorted(ofiles.items()):
            projs, deps = oracle_projects(f)
            fresh = [p for p in projs if tsv_fresh(p, deps, ORACLE_SHARED)]
            stale = [p for p in projs if p not in fresh]
            env = {"ORACLE_ALL": "1", "ORACLE_REST_ALL": "1"}
            note = ""
            if args.oracle_full:
                timeout = 8 * 3600
                if args.oracle_rerun:
                    env["ORACLE_TEST_RUN"] = "1"  # every project re-run in full, whatever its TSV
                    stale = projs
                    # and from scratch: oracle_run resumes from its checkpoint
                    # (names judged by older code) unless the checkpoint goes
                    if not REPORT_ONLY:
                        for p in projs:
                            for ck in glob.glob(os.path.join(ORACLE_SHARED, "oracle_work", "checkpoint-%s-*.jsonl" % p)):
                                try:
                                    os.remove(ck)
                                except OSError:
                                    pass
                note = "full run of %s" % ", ".join(stale) if stale else ""
            elif stale:
                # a private ORACLE_SCRATCH: fresh TSVs copied (mtime kept); a
                # stale one judged as is (copied with a new mtime, so the test
                # does not start a full run) unless --oracle-run; a missing one
                # (or every stale one with --oracle-run) re-run SAMPLED.
                import shutil
                od = os.path.join(priv, "oracle")
                os.makedirs(od, exist_ok=True)
                missing = [p for p in stale if not os.path.exists(os.path.join(ORACLE_SHARED, "oracle", p + ".tsv"))]
                old = [p for p in stale if p not in missing]
                for p in fresh:
                    shutil.copy2(os.path.join(ORACLE_SHARED, "oracle", p + ".tsv"), os.path.join(od, p + ".tsv"))
                rerun = list(missing) + (old if args.oracle_run else [])
                for p in old:
                    if p not in rerun:
                        shutil.copyfile(os.path.join(ORACLE_SHARED, "oracle", p + ".tsv"), os.path.join(od, p + ".tsv"))
                for p in rerun:
                    try:
                        os.remove(os.path.join(od, p + ".tsv"))
                    except OSError:
                        pass
                if rerun and args.fast:
                    for k in ks:
                        res.note(k, "Oracle", "%s: no usable TSV for %s (not run: --fast)" % (f, ", ".join(rerun)))
                    if len(rerun) == len(projs):
                        continue
                env["ORACLE_SCRATCH"] = priv
                if rerun:
                    env["ORACLE_TEST_SAMPLE"] = str(args.oracle_sample)
                parts = []
                if old and not args.oracle_run:
                    parts.append("TSV older than the oracle code judged as is for %s (--oracle-run re-runs a sample)" % ", ".join(old))
                if rerun and not args.fast:
                    parts.append("sampled (%d names) run of %s (no usable TSV)" % (args.oracle_sample, ", ".join(rerun)))
                note = "; ".join(parts)
                timeout = 1800 if (rerun and not args.fast) else 600
            else:
                timeout = 600
            for k in ks:
                if note:
                    res.note(k, "Oracle", "%s: %s" % (f, note))
            j = TestJob(f, "Oracle", sorted(ks), env, timeout=timeout, note=note)
            tjobs.append(j)
    if want("parity"):
        tg = {}
        for e in entries:
            if not e.parity_targets:
                res.na(e.key, "Parity", "no docs_parity.py result for its sets (%s)" % (
                    ", ".join(e.frozen + ["site:" + p for p in e.providers]) or "none"))
            for t in e.parity_targets:
                tg.setdefault(t, set()).add(e.key)
        if tg:
            san = {"Parity_" + "".join(c if c.isalnum() else "_" for c in t): t for t in tg}

            def parity_keys(cls, san=san, tg=tg):
                t = san.get(cls)
                return sorted(tg[t]) if t else []
            tjobs.append(TestJob("test_parity.py", "Parity", sorted({k for v in tg.values() for k in v}),
                                 {"DOCS_PARITY_ALL": "1"}, timeout=600, cls_keys=parity_keys))
    if want("root"):
        specs = {}
        for e in entries:
            for s in e.specs:
                specs[s] = e.key
        have = {s for s in specs if os.path.exists(os.path.join(ROOT_OUT, "work", re.sub(r"[^\w\-.]+", "_", s)[:80], "result.json"))}
        todo = set(specs) if (args.probe and not args.fast) else have
        for s in set(specs) - todo:
            for c in ("Menus", "Grep", "File", "Symbol", "Src"):
                res.note(specs[s], c, "root-entry probe of %s has no record (run with --probe)" % s)
        if todo:
            only_keys = sorted({specs[s] if not s.startswith("book:") else s[5:].split(",")[0] for s in todo})
            env = {"DOCS_VERIFY_ROOT_SPECS": json.dumps(sorted(todo)), "DOCS_ROOT_ONLY": ",".join(only_keys),
                   "DOCS_ROOT_OUT": ROOT_OUT, "DOCS_ROOT_JOBS": str(max(1, min(4, args.jobs - 2)))}
            if not args.probe:
                env["DOCS_ROOT_REANALYSE"] = "1"
            if args.tmux:
                env["DOCS_TMUX_TESTS"] = "1"
            spec_cls = {}
            for s, k in specs.items():
                kind, _, rest = s.partition(":")
                cn = {"root": "Root", "member": "Member", "hidden": "Hidden", "book": "Book"}[kind] + "_" + \
                    re.sub(r"\W+", "_", rest).strip("_")[:70]
                spec_cls[cn] = k
                spec_cls["Tmux_" + cn] = k

            def root_keys(cls, spec_cls=spec_cls):
                k = spec_cls.get(cls) or spec_cls.get(re.sub(r"_\d+$", "", cls))
                return [k] if k else []
            tjobs.append(TestJob("test_root_entries.py", "Menus", sorted(set(specs.values())), env,
                                 timeout=(len(todo) * 300 + 600) if args.probe else 1200, cls_keys=root_keys))

    ejobs = []
    for e in entries:
        if want("lint"):
            ejobs.append(("lint", e))
        if want("audit"):
            ejobs.append(("audit", e))
        if want("walker"):
            check_walker(e, res)
        check_canaries(e, vdir, res)
        for name, flag in (("invariants", not args.no_invariants and not only or "invariants" in only),
                           ("src", args.src or "src" in only), ("ui", args.ui or "ui" in only)):
            if flag:
                ejobs.append((name, e))
            elif not only:
                check_tool(name, e, vdir, res, scale, False)

    # cheap and high-value first (invariants, lint, results read from disk,
    # short test files), then audits, then the long simulation suites
    def order(j):
        if isinstance(j, TestJob):
            return (1 if j.timeout <= 1200 else 3, j.timeout)
        kind, e = j
        big = any(p in ("linux", "python", "llvm", "qemu") for p in e.providers)
        return ({"invariants": 0, "lint": 0, "audit": 2}.get(kind, 2), 1 if big else 0)
    queue = sorted(tjobs + ejobs, key=order)
    log("%d test jobs, %d lint/audit jobs, pool %d" % (len(tjobs), len(ejobs), args.jobs))

    def do(j):
        if STOP.is_set():
            return
        try:
            _oomguard.wait_for_memory()
        except Exception:
            pass
        t = time.time()
        try:
            if isinstance(j, TestJob):
                run_test_job(j, vdir, scale)
                jobs_info.append({"job": j.tag, "rc": j.rc, "secs": round(j.secs), "results": len(j.records),
                                  "note": j.note})
            else:
                kind, e = j
                if kind in TOOLS:
                    check_tool(kind, e, vdir, res, scale, True, ["--tier", "full"] if (kind == "invariants" and args.full) else [])
                else:
                    (check_lint if kind == "lint" else check_audit)(e, vdir, res, scale)
                jobs_info.append({"job": "%s %s" % (kind, e.key), "secs": round(time.time() - t)})
                log("%-5s %-30s %5.0fs" % (kind, e.key, time.time() - t))
        except Exception:
            log("job crashed: %s" % traceback.format_exc()[-1500:])

    done_jobs = []

    def partial():
        for j in done_jobs:
            attribute(j, by_key, res)
        for j in tjobs:
            if j not in done_jobs:
                for k in j.keys:
                    if k in by_key:
                        res.note(k, j.column, "%s: interrupted before it finished" % j.file)
        write_reports(entries, res, args, out_dir, started, jobs_info)
    _PARTIAL.append(partial)

    def do2(j):
        do(j)
        if isinstance(j, TestJob) and not STOP.is_set():
            done_jobs.append(j)

    with cf.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        list(ex.map(do2, queue))
    _PARTIAL.clear()
    for j in tjobs:
        attribute(j, by_key, res)
    s = write_reports(entries, res, args, out_dir, started, jobs_info)
    try:
        write_signoff(entries, out_dir, vdir, res)
    except Exception:
        log("sign-off table failed: %s" % traceback.format_exc()[-800:])
    log("done in %.1f min: %s green / %s red; owners %s; CHECKLIST %s" % (
        (time.time() - started) / 60, s["green"], s["red"], s["failures_by_owner"], os.path.join(out_dir, "CHECKLIST.md")))
    return 1 if s["red"] else 0


if __name__ == "__main__":
    sys.exit(main())
