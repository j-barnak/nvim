"""BPF / eBPF development, as lookups in :Docs (task simulation).

A BPF developer's real lookups (libbpf CO-RE + skeleton + ring buffer, attach
points, maps, XDP/tc, verifier, bpftrace, BCC, Aya, kernel docs, bpftool),
checked through the SAME code paths the pickers use:

  grep   :DocsGrep <set> <query>  require("config.docs")._grep_cmd(q, _set_scope(set))
                                  run as is (literal mode; set "" = :DocsGrep!)
  sym    :DocsSymbol linux        the rows M.symbols() lists for the kernel site
  file   :DocsFile (no doc open)  require("config.docs")._file_entries(nil) + fzf --filter
  menu   :Docs root / man 7 / man 8 / the eBPF page list: the rows the real
         picker shows (fzf-lua's fzf_exec recorded), filtered by fzf --filter
  live   the real :DocsGrep picker in tmux (fzf_live): must show results at all

Assertions:
  * presence: the answer is in the result at all (must pass);
  * rank: the answer is within the first N FILES (grep) / rows (fuzzy pickers).
    Lookups that already meet it are plain tests (regressions); those that do
    not are expectedFailure with the reason, and turn into "unexpected success"
    when ranking lands (then drop the marker);
  * gaps: content the library lacks today (asserted absent, so the report
    stays true; move to the presence tables when filled).

The real library is used; a test is skipped when its set is not downloaded.
Run:  python3 -m unittest Resources/tools/tests/test_tasks_bpf.py -v
      DOCS_NO_TMUX=1 skips the live-picker test; DOCS_SPEED_BOUNDS=1 turns
      its recorded latencies into assertions (off by default: the machine
      the simulations ran on sat at load ~200).

Round 2 (2026-11-30, scratchpad/reports/tasksim_bpf2.md): 13 projects (CO-RE
ring-buffer tracer, XDP firewall + AF_XDP, tc classifier, LSM, kprobe/fentry/
fexit/uprobe/USDT, iterators, struct_ops/sched_ext, every map type, verifier
errors, BTF/kfuncs/globals, BCC Python, bpftrace, Aya) typed into the real
pickers in tmux; Round2Lookups replays those lookups through the pickers' code
paths, Round2Negative checks scopes and "No match", Round2Artefacts compiles
the CO-RE tracer and XDP firewall against the kernel's BTF with the libbpf
headers from the library.
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NVIM_CFG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(NVIM_CFG, "Resources", "docs")
KSITE = os.path.join(DATA, "linux", "v7.2", "site")
FZF = shutil.which("fzf")

# ── the lookups ─────────────────────────────────────────────────────────────
# (task, set, query, expected path fragment(s), N, ranked_now)
#   set ""          = :DocsGrep! (everything)
#   "W:<title>"     = a frozen web page, matched by its index.tsv title
#   N               = the answer should be within the first N files of the
#                     RANKED list the live picker shows (_grep_pipeline,
#                     docs_grep_fmt.py; ranking landed 2026-11-29 ~23:45)
#   ranked_now      = True: meets N today (plain regression test)
#                     False: not yet (expectedFailure; the message names the
#                     rows that outrank it)
E = "ebpf/master/docs/"
GREP = [
    # T1 libbpf CO-RE execve tracer: skeleton + ring buffer
    ("T1", "", "vmlinux.h", ["libbpf/v1.8.0/docs/libbpf_overview.rst", E + "concepts/core.md",
                             "W:Networking & BPF / BPF/eBPF / BTF and CO-RE"], 3, True),  # (its "## vmlinux.h" section)
    ("T1", "ebpf", "BPF_CORE_READ", [E + "ebpf-library/libbpf/ebpf/BPF_CORE_READ.md"], 3, True),
    ("T1", "", "bpf_ringbuf_reserve", [E + "linux/helper-function/bpf_ringbuf_reserve.md"], 3, True),
    ("T1", "", "bpf_ringbuf_submit", [E + "linux/helper-function/bpf_ringbuf_submit.md"], 3, True),
    ("T1", "", "BPF_MAP_TYPE_RINGBUF", [E + "linux/map-type/BPF_MAP_TYPE_RINGBUF.md", "linux/v7.2/site/bpf/ringbuf.md"], 3, True),
    ("T1", "", "bpf_object__open_file", [E + "ebpf-library/libbpf/userspace/bpf_object__open_file.md"], 5, True),
    ("T1", "", "gen skeleton", ["W:libbpf and Skeletons", "linux/v7.2/site/bpf/prog_lsm.md",
                                E + "ebpf-library/libbpf/userspace/bpf_object__open_skeleton.md"], 3, True),
    ("T1", "", "libbpf-bootstrap", ["libbpf/v1.8.0/"], 3, True),
    ("T1", "", "ring_buffer__poll", [E + "ebpf-library/libbpf/userspace/ring_buffer__poll.md"], 5, True),
    # (libbpf's docs are a built site since 2026-11-30: site/program_types.md)
    ("T1", "libbpf", "SEC(\"tracepoint", ["libbpf/v1.8.0/docs/program_types.rst", "libbpf/v1.8.0/site/program_types.md"], 1, True),
    ("T1", "", "bpf_get_current_comm", [E + "linux/helper-function/bpf_get_current_comm.md"], 3, True),
    ("T1", "linux", "ring buffer", ["linux/v7.2/site/bpf/ringbuf.md"], 5, True),
    # T2 attach points: kprobe / fentry / tracepoint / uprobe / USDT
    ("T2", "ebpf", "fentry", [E + "linux/program-type/BPF_PROG_TYPE_TRACING.md", E + "linux/concepts/trampolines.md"], 3, True),
    ("T2", "linux", "kprobes", ["linux/v7.2/site/trace/kprobes.md"], 3, True),
    ("T2", "", "USDT", [E + "linux/concepts/usdt.md"], 3, True),
    ("T2", "", "BPF_USDT", [E + "ebpf-library/libbpf/ebpf/BPF_USDT.md"], 3, True),
    ("T2", "", "bpf_program__attach_uprobe_opts", [E + "ebpf-library/libbpf/userspace/bpf_program__attach_uprobe_opts.md"], 3, True),
    ("T2", "", "tp_btf", ["program_types"], 3, False),
    ("T2", "", "raw_tracepoint", [E + "linux/program-type/BPF_PROG_TYPE_RAW_TRACEPOINT.md"], 3, True),
    ("T2", "", "BPF_PROG_TYPE_KPROBE", [E + "linux/program-type/BPF_PROG_TYPE_KPROBE.md"], 3, True),
    ("T2", "bpftrace", "uprobe:", ["bpftrace/v0.27.1/docs/language.md", "bpftrace/v0.27.1/man/adoc/bpftrace.adoc"], 3, True),
    ("T2", "linux", "uprobe", ["linux/v7.2/site/trace/uprobetracer.md"], 3, True),
    # T3 maps
    ("T3", "", "BPF_MAP_TYPE_LRU_HASH", [E + "linux/map-type/BPF_MAP_TYPE_LRU_HASH.md"], 3, True),
    ("T3", "linux", "BPF_MAP_TYPE_LPM_TRIE", ["linux/v7.2/site/bpf/map_lpm_trie.md"], 3, True),
    ("T3", "", "map-in-map", [E + "linux/map-type/BPF_MAP_TYPE_HASH_OF_MAPS.md",
                              E + "linux/map-type/BPF_MAP_TYPE_ARRAY_OF_MAPS.md"], 3, False),
    ("T3", "", "BPF_MAP_TYPE_HASH_OF_MAPS", [E + "linux/map-type/BPF_MAP_TYPE_HASH_OF_MAPS.md"], 3, True),
    ("T3", "", "BPF_F_NO_PREALLOC", [E + "linux/map-type/BPF_MAP_TYPE_HASH.md", "linux/v7.2/site/bpf/map_hash.md",
                                     E + "linux/syscall/BPF_MAP_CREATE.md"], 3, True),  # (the flag's definition: map_flags of BPF_MAP_CREATE)
    ("T3", "", "LIBBPF_PIN_BY_NAME", [E + "linux/concepts/pinning.md", "pinning"], 3, True),
    ("T3", "", "/sys/fs/bpf", [E + "linux/concepts/pinning.md"], 3, False),
    ("T3", "", "bpf_map_lookup_percpu_elem", [E + "linux/helper-function/bpf_map_lookup_percpu_elem.md"], 3, True),
    ("T3", "linux", "BPF_MAP_TYPE_PERCPU_ARRAY", ["linux/v7.2/site/bpf/map_array.md"], 5, True),
    ("T3", "", "bpf_map_update_elem", [E + "linux/helper-function/bpf_map_update_elem.md"], 3, True),
    ("T3", "", "BPF_MAP_TYPE_ARENA", [E + "linux/map-type/BPF_MAP_TYPE_ARENA.md"], 5, True),
    # T4 XDP and tc
    # (passed in one run at ~11:30, row #6 at ~12:00 while the ranker changes: still pending)
    ("T4", "", "XDP_REDIRECT", [E + "linux/program-type/BPF_PROG_TYPE_XDP.md"], 3, True),
    ("T4", "", "bpf_redirect_map", [E + "linux/helper-function/bpf_redirect_map.md"], 3, True),
    ("T4", "cilium", "clsact", ["cilium/master/Documentation/reference-guides/bpf/progtypes.rst"], 3, True),
    ("T4", "", "AF_XDP", ["linux/v7.2/site/networking/af_xdp.md", E + "linux/concepts/af_xdp.md"], 3, True),
    ("T4", "", "bpf_skb_store_bytes", [E + "linux/helper-function/bpf_skb_store_bytes.md"], 3, True),
    ("T4", "", "TC_ACT_SHOT", [E + "linux/program-type/BPF_PROG_TYPE_SCHED_CLS.md"], 3, True),
    ("T4", "", "BPF_MAP_TYPE_XSKMAP", [E + "linux/map-type/BPF_MAP_TYPE_XSKMAP.md", "linux/v7.2/site/bpf/map_xskmap.md"], 3, True),
    ("T4", "", "bpf_tc_hook_create", [E + "ebpf-library/libbpf/userspace/bpf_tc_hook_create.md"], 3, True),
    ("T4", "", "xdp_md", [E + "linux/program-type/BPF_PROG_TYPE_XDP.md"], 3, False),
    ("T4", "", "bpf_redirect", [E + "linux/helper-function/bpf_redirect.md"], 3, True),
    # T5 verifier
    ("T5", "", "invalid mem access", ["linux/v7.2/site/bpf/verifier.md"], 3, True),
    ("T5", "linux", "verifier", ["linux/v7.2/site/bpf/verifier.md"], 1, True),
    ("T5", "", "bpf_loop", [E + "linux/helper-function/bpf_loop.md"], 3, True),
    ("T5", "", "bpf_spin_lock", [E + "linux/helper-function/bpf_spin_lock.md"], 3, True),
    ("T5", "linux", "__bpf_kfunc", ["linux/v7.2/site/bpf/kfuncs.md"], 1, False),
    ("T5", "", "KF_ACQUIRE", ["linux/v7.2/site/bpf/kfuncs.md"], 3, True),
    ("T5", "", "bpf_for_each", [E + "ebpf-library/libbpf/ebpf/bpf_for_each.md"], 3, True),
    ("T5", "", "bpf_dynptr", [E + "linux/concepts/dynptrs.md"], 3, False),
    ("T5", "", "kfunc", [E + "linux/concepts/kfuncs.md", "linux/v7.2/site/bpf/kfuncs.md"], 3, True),
    ("T5", "", "bpf_task_acquire", [E + "linux/kfuncs/bpf_task_acquire.md"], 5, True),
    ("T5", "", "BPF_LOG_LEVEL", [E], 3, True),
    # T6 bpftrace (v0.27: the reference guide is language.md + stdlib.md)
    ("T6", "bpftrace", "kstack", ["bpftrace/v0.27.1/docs/stdlib.md"], 3, True),
    ("T6", "bpftrace", "hist(", ["bpftrace/v0.27.1/docs/stdlib.md"], 3, True),
    ("T6", "bpftrace", "lhist", ["bpftrace/v0.27.1/docs/stdlib.md"], 3, True),
    ("T6", "bpftrace", "tracepoint:syscalls:sys_enter_openat", ["bpftrace/v0.27.1/docs/tutorial_one_liners.md"], 3, True),
    ("T6", "bpftrace", "@[comm] = count()", ["bpftrace/v0.27.1/docs/tutorial_one_liners.md"], 3, True),
    ("T6", "bpftrace", "interval:s:1", ["bpftrace/v0.27.1/"], 1, True),
    ("T6", "bpftrace", "uprobe:/bin/bash:readline", ["bpftrace/v0.27.1/"], 1, True),
    ("T6", "", "bpftrace -l", ["bpftrace/v0.27.1/"], 3, True),
    # T7 BCC
    ("T7", "bcc", "BPF_HASH", ["bcc/v0.37.0/docs/reference_guide.md"], 3, True),
    ("T7", "bcc", "attach_kprobe", ["bcc/v0.37.0/docs/reference_guide.md"], 3, True),
    ("T7", "bcc", "BPF_PERF_OUTPUT", ["bcc/v0.37.0/docs/reference_guide.md"], 3, True),
    ("T7", "bcc", "ring_buffer_poll", ["bcc/v0.37.0/docs/reference_guide.md"], 1, True),
    ("T7", "bcc", "TRACEPOINT_PROBE", ["bcc/v0.37.0/docs/reference_guide.md"], 1, True),
    ("T7", "bcc", "get_syscall_fnname", ["bcc/v0.37.0/docs/reference_guide.md"], 1, True),
    ("T7", "bcc", "BPF_RINGBUF_OUTPUT", ["bcc/v0.37.0/docs/reference_guide.md"], 1, True),
    ("T7", "bcc", "from bcc import BPF", ["bcc/v0.37.0/docs/tutorial_bcc_python_developer.md"], 3, True),
    # T8 Aya (book)
    ("T8", "aya", "#[xdp]", ["aya/master/src/"], 1, True),
    ("T8", "aya", "cargo generate", ["aya/master/src/book/start/"], 3, True),
    ("T8", "aya", "Ebpf::load", ["aya/master/src/"], 1, True),
    # co-re/*.md and examples/*/README.md come first: the book page is file #13
    ("T8", "aya", "bpf-linker", ["aya/master/src/book/start/development.md"], 3, True),
    ("T8", "aya", "aya_log", ["aya/master/src/"], 1, True),
    # T9 kernel-side docs
    ("T9", "linux", "BTF_KIND_FUNC", ["linux/v7.2/site/bpf/btf.md"], 1, True),
    ("T9", "linux", "bpf_iter", ["linux/v7.2/site/bpf/bpf_iterators.md"], 3, True),
    ("T9", "linux", "sched_ext", ["linux/v7.2/site/scheduler/sched-ext.md"], 1, True),
    ("T9", "", "BPF_PROG_TEST_RUN", [E + "linux/syscall/BPF_PROG_TEST_RUN.md"], 3, True),
    ("T9", "", "BPF_MAP_CREATE", [E + "linux/syscall/BPF_MAP_CREATE.md", "linux/v7.2/site/userspace-api/ebpf/syscall.md"], 3, True),
    ("T9", "", "bpf_probe_read_kernel", [E + "linux/helper-function/bpf_probe_read_kernel.md"], 3, True),
    ("T9", "linux", "JMP32", ["linux/v7.2/site/bpf/standardization/instruction-set.md"], 3, True),
    ("T9", "lwn-index", "BPF", ["W:A thorough introduction to eBPF"], 1, True),
    ("T9", "kernel-internals", "bpf_ringbuf_reserve", ["W:BPF Ring Buffer"], 1, True),
    # T10 bpftool / BTF tooling
    ("T10", "", "bpftool prog dump xlated", [""], 1, True),
    ("T10", "", "btf dump file", [""], 1, True),
    ("T10", "", "CONFIG_DEBUG_INFO_BTF", [""], 1, True),
    ("T10", "", "bpf_printk", [E + "ebpf-library/libbpf/ebpf/bpf_printk.md"], 3, True),
    # T11 LSM / struct_ops / tail calls / cgroups / timers
    ("T11", "", "bpf_tail_call", [E + "linux/helper-function/bpf_tail_call.md"], 3, True),
    ("T11", "", "BPF_PROG_TYPE_STRUCT_OPS", [E + "linux/program-type/BPF_PROG_TYPE_STRUCT_OPS"], 3, True),
    ("T11", "", "BPF_PROG_TYPE_SOCK_OPS", [E + "linux/program-type/BPF_PROG_TYPE_SOCK_OPS.md"], 3, True),
    ("T11", "", "bpf_timer_start", [E + "linux/helper-function/bpf_timer_start.md"], 3, True),
    ("T11", "", "bpf_ktime_get_ns", [E + "linux/helper-function/bpf_ktime_get_ns.md"], 3, True),
    ("T11", "", "SEC(\"lsm/", [""], 1, True),
]

# Lookups the library cannot answer today (content gaps). (task, set, query, why)
GREP_ABSENT = [
    # (filled 2026-11-30: BPF_CORE_READ - libbpf is a header-documented set, its
    # src/*.h are searched; "bpftool feature probe" - the man pages are pre-rendered)
    ("T5", "", "combined stack size", "verifier message text only in kernel/bpf/verifier.c"),
    ("T5", "", "infinite loop detected", "verifier message text only in kernel/bpf/states.c (v7.2)"),
    ("T5", "", "R1 type=scalar expected=fp", "verifier message text only in kernel/bpf/verifier.c"),
    ("T5", "", "math between pkt pointer", "verifier message text only in kernel/bpf/verifier.c"),
    ("T8", "aya", "PerfEventArray", "the Aya book never names it; the aya crate rustdoc does (docs.rs)"),
    ("T8", "aya", "#[kprobe]", "the Aya book's probes chapter has no code; aya-ebpf macros live on docs.rs/aya-ebpf"),
    ("T9", "lwn-index", "sched_ext", "LWN titles are in index.tsv (excluded from grep); only 1 of 154 [BPF] article bodies is cached"),
    ("T9", "lwn-index", "kfunc", "same: titles not searchable, bodies not fetched"),
    ("T9", "lwn-index", "struct_ops", "same: titles not searchable, bodies not fetched"),
]

# :DocsSymbol linux. Present: kfuncs the kernel documents with kernel-doc.
SYM_PRESENT = ["bpf_cgroup_acquire", "bpf_cgroup_ancestor", "bpf_cgroup_from_id"]
# BPF names a developer types that no symbol index has (helpers are UAPI
# comments in include/uapi/linux/bpf.h -> bpf-helpers(7); libbpf API is in
# libbpf.h doxygen comments; neither is in any symbols.tsv).
SYM_ABSENT = ["bpf_ringbuf_reserve", "bpf_loop", "bpf_object__open_file",
              "bpf_obj_new", "BPF_CORE_READ"]

# :DocsFile with no document open (all sets): (typed, wanted row fragment, N, ranked_now)
FILE = [
    ("bpf_ringbuf_reserve", "docs/linux/helper-function/bpf_ringbuf_reserve.md", 1, True),
    # LWN titles "(not downloaded)" and man-index rows "(not rendered yet)"
    # crowded the top at 23:30 (verifier row 17); fixed by 23:50 for verifier,
    # still row 8 for kfuncs and row 6 for bpftrace language.md
    ("verifier", "docs/linux/concepts/verifier.md", 2, True),
    ("kfuncs", "docs/linux/concepts/kfuncs.md", 2, True),
    ("bpftrace language", "docs/language.md", 1, True),  # passes 2026-11-30
    ("instruction-set", "instruction-set.md", 2, True),
    ("BPF_MAP_TYPE_LPM", "BPF_MAP_TYPE_LPM_TRIE", 1, True),
    # fuzzy junk: hwmon/xdp710.md, xdpe12284.md ... above every XDP page
    ("xdp", "docs/linux/program-type/BPF_PROG_TYPE_XDP.md", 5, False),
    # libbpf src/ringbuf.c first; the eBPF map-type page is not in the top 5
    ("ringbuf", "docs/linux/map-type/BPF_MAP_TYPE_RINGBUF.md", 3, False),
]

# Menu pickers: (prompt, typed, wanted row fragment, N, ranked_now)
MENU = [
    ("Docs> ", "libbpf", "libbpf", 1, True),
    ("Docs> ", "bpftrace", "bpftrace", 1, True),
    ("Docs> ", "bcc", "BCC", 1, True),
    ("Docs> ", "aya", "Aya", 1, True),
    ("Docs> ", "cilium", "eBPF guide (Cilium", 1, True),
    ("Docs> ", "kfunc", "eBPF reference", 1, True),
    ("Docs> ", "bpf helpers", "eBPF reference", 1, True),
    # The man sections are one root row now (2026-11-30): typing a section
    # at the root must still lead there - the "Man pages" row first - and the
    # section is then first in the "man> " menu.
    ("Docs> ", "man", "Man pages (sections 1-8)", 1, True),
    ("Docs> ", "man 7", "Man pages (sections 1-8)", 1, True),
    ("man> ", "7", "Miscellaneous (man 7)", 1, True),
    ("man> ", "man 7", "Miscellaneous (man 7)", 1, True),
    # the Aya row says neither "Rust" nor "eBPF"
    ("Docs> ", "rust ebpf", "Aya", 1, False),
    # "bpf": BAP / LKL / Ansible fuzzy rows follow the four BPF rows
    ("Docs> ", "bpf", "libbpf", 4, True),
    # (2026-11-30: section rows are "name(N)<pad>description<TAB>hidden fields")
    ("man 7> ", "bpf", "bpf-helpers(7)", 1, True),
    ("man 7> ", "helpers", "bpf-helpers(7)", 1, True),
    ("man 2> ", "bpf", "bpf(2)", 1, True),
    ("man 8> ", "bpftool-gen", "bpftool-gen(8)", 1, True),
    ("man 8> ", "tc-bpf", "tc-bpf(8)", 1, True),
    # bpftool (8) is row 7: every bpftool-* page wins fzf's length tiebreak
    ("man 8> ", "bpftool", "bpftool(8)", 1, True),
    ("eBPF helpers/maps/program-types> ", "verifier", "linux/concepts/verifier.md", 1, True),
    ("eBPF helpers/maps/program-types> ", "lpm", "linux/map-type/BPF_MAP_TYPE_LPM_TRIE.md", 1, True),
    ("eBPF helpers/maps/program-types> ", "bpf_loop", "linux/helper-function/bpf_loop.md", 1, True),
    ("eBPF helpers/maps/program-types> ", "tail call", "linux/concepts/tail-calls.md", 1, True),
    ("eBPF helpers/maps/program-types> ", "hash map", "linux/map-type/BPF_MAP_TYPE_HASH.md", 1, True),
    # ring_buffer__add/new/free/poll... (libbpf userspace) fuzzy-win over the map type: row 9
    ("eBPF helpers/maps/program-types> ", "ringbuf", "linux/map-type/BPF_MAP_TYPE_RINGBUF.md", 3, False),
    # 177 rows, libxdp functions first; the XDP program type is row 28
    ("eBPF helpers/maps/program-types> ", "xdp", "linux/program-type/BPF_PROG_TYPE_XDP.md", 3, False),
    # the list shows paths only: BPF_PROG_TYPE_TRACING never matches "fentry"
    ("eBPF helpers/maps/program-types> ", "fentry", "linux/program-type/BPF_PROG_TYPE_TRACING.md", 3, False),
]

# ── helpers ─────────────────────────────────────────────────────────────────
_CMDS = {}
_TITLES = None
_PICKERS = None
_FILES = None

SET_MARK = {
    "linux": os.path.join(KSITE, "symbols.tsv"),
    "ebpf": os.path.join(DATA, "ebpf", "master", "docs"),
    "libbpf": os.path.join(DATA, "libbpf", "v1.8.0", "docs"),
    "bpftrace": os.path.join(DATA, "bpftrace", "v0.27.1", "docs"),
    "bcc": os.path.join(DATA, "bcc", "v0.37.0", "docs"),
    "aya": os.path.join(DATA, "aya", "master", "src"),
    "cilium": os.path.join(DATA, "cilium", "master", "Documentation"),
}



def _rank_list_rows(rows, query):
    """docs_grep_fmt.rank_rows_auto: the list pickers' ranking (None for
    menus and other lists, which fzf ranks)."""
    import importlib
    import sys as _sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in _sys.path:
        _sys.path.insert(0, tools)
    return importlib.import_module("docs_grep_fmt").rank_rows_auto(list(rows), query)

def have_set(name):
    if not name:
        return os.path.isdir(SET_MARK["ebpf"])  # the BPF lookups need the BPF sets
    if name in SET_MARK:
        return os.path.exists(SET_MARK[name])
    return os.path.isfile(os.path.join(FROZEN, name, "index.tsv"))


def _skip_unless(set_):
    if not have_set(set_):
        raise unittest.SkipTest("%s not downloaded" % (set_ or "BPF sets"))


def nvim_lua(code, timeout=300):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, errors="replace", timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


def grep_cmds(queries):
    todo = [q for q in queries if q not in _CMDS]
    if todo:
        out = nvim_lua("""
local d = require("config.docs")
local q = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do
  local scope = nil
  if e[2] ~= "" then scope = d._set_scope(e[2]) or ("/nonexistent/" .. e[2]) end
  res[i] = (d._grep_cmd(e[1], scope, nil))
end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps([list(q) for q in todo])))
        for q, c in zip(todo, json.loads(out)):
            _CMDS[q] = c
    return [_CMDS[q] for q in queries]


def run_grep(query, set_):
    cmd = grep_cmds([(query, set_)])[0]
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
    return [l for l in p.stdout.split("\n") if l]


_PIPES = {}


def pipe_cmds(queries):
    """[(query, set)] -> the command the live picker runs (ranked rows), one nvim."""
    todo = [q for q in queries if q not in _PIPES]
    if todo:
        out = nvim_lua("""
vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")
local d = require("config.docs")
local q = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do
  local scope = nil
  if e[2] ~= "" then scope = d._set_scope(e[2]) or ("/nonexistent/" .. e[2]) end
  local ok, c = pcall(d._grep_pipeline, e[1], scope, nil)
  res[i] = ok and c or ""
end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps([list(q) for q in todo])))
        for q, c in zip(todo, json.loads(out[out.index("["):])):
            _PIPES[q] = c
    return [_PIPES[q] for q in queries]


def have_pipeline():
    return bool(pipe_cmds([("bpf_loop", "ebpf")])[0]) if have_set("ebpf") else False


def run_pipeline(query, set_):
    """The ranked rows the live :DocsGrep shows, as (display, path) in order."""
    cmd = pipe_cmds([(query, set_)])[0]
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
    import re
    rows = []
    for l in p.stdout.split("\n"):
        if not l.strip():
            continue
        disp = re.sub(r"\x1b\[[0-9;]*m", "", l.split("\t", 1)[0])
        path = next((f for f in l.split("\t") if f.startswith("/")), "")
        rows.append((disp, path))
    return rows


def pipeline_files(query, set_):
    out = []
    for disp, path in run_pipeline(query, set_):
        f = label(path) if path else disp
        if "/.webcache/" in path or "/.flyidx/" in path:
            import re
            f = "W:" + re.split(r":\d+(?::\d+)?\s", disp.split("] ", 1)[-1], 1)[0]
        if f not in out:
            out.append(f)
    return out


def titles():
    global _TITLES
    if _TITLES is None:
        _TITLES = {}
        for idx in glob.glob(os.path.join(FROZEN, "*", "index.tsv")):
            for ln in open(idx, errors="replace"):
                parts = ln.rstrip("\n").split("\t")
                if len(parts) >= 2:
                    _TITLES[hashlib.sha256(parts[1].encode()).hexdigest()] = parts[0]
    return _TITLES


def label(path):
    base = os.path.basename(path)
    if "/.webcache/" in path and base.endswith(".txt"):
        return "W:" + titles().get(base[:-4], base)
    if path.startswith(DATA + "/"):
        return path[len(DATA) + 1:]
    return path


def files_in_order(lines):
    out = []
    for l in lines:
        f = label(l.split(":", 1)[0])
        if f not in out:
            out.append(f)
    return out


def matches(f, frags):
    for fr in frags:
        if fr.startswith("W:"):
            if f.startswith("W:") and fr[2:] in f:
                return True
        elif fr == "" or (fr in f and not f.startswith("W:")):
            return True
    return False


def position(files, frags):
    return next((i + 1 for i, f in enumerate(files) if matches(f, frags)), None)


# The matching the real list pickers use (docs.lua M._list_fzf_opts for a
# long list): exact substrings, plain-text scheme, earliest / shortest chunk.
PICKER_OPTS = ("--exact", "--tiebreak=begin,chunk,length,index")


def fzf_filter(rows, query, opts=PICKER_OPTS):
    # :DocsSymbol <set> / :DocsFile rows are ranked by the picker's own rule
    # (docs_grep_fmt.rank_list, the live picker's ranking), not by fzf
    ranked = _rank_list_rows(rows, query)
    if ranked is not None:
        return ranked
    p = subprocess.run([FZF, "--filter", query] + list(opts), input="\n".join(rows),
                       capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines()


def sym_rows():
    rows = []
    with open(os.path.join(KSITE, "symbols.tsv"), errors="replace") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) == 4 and p[1] != "c:functionParam":
                rows.append("[linux v7.2] %s  (%s)  %s" % (p[0], p[1], p[2]))
    return rows


def file_rows():
    global _FILES
    if _FILES is None:
        out = nvim_lua("""
vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")
local d = require("config.docs")
io.stdout:write(vim.json.encode(d._file_entries(nil)))
""")
        _FILES = json.loads(out[out.index("["):]) if "[" in out else []
    return _FILES


# Drive the real pickers non-interactively: fzf_exec is recorded, a route's
# rows are chosen through the picker's own default action. Clones, site
# builds and the background prewarm are refused.
PICK_LUA = r"""
local lazy = vim.fn.stdpath("data") .. "/lazy"
vim.opt.rtp:append(lazy .. "/fzf-lua")
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild.py", 1, true) or s:find("setsid", 1, true) or s:find(" pull", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
vim.notify = function() end
local fzf = require("fzf-lua")
local caps = {}
fzf.fzf_exec = function(entries, opts) caps[#caps + 1] = { entries = entries, opts = opts or {} } end
fzf.fzf_live = function(fn, opts) caps[#caps + 1] = { entries = {}, opts = opts or {} } end
local function rows(e)
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local r = real_system({ "sh", "-c", e }, { text = true }):wait()
    return vim.split(r.stdout or "", "\n", { trimempty = true })
  end
  local got, done = {}, false
  pcall(e, function(x) if x == nil then done = true else got[#got + 1] = x end end)
  vim.wait(20000, function() return done end, 50)
  return got
end
local out = {}
for _, route in ipairs(vim.json.decode(ROUTES)) do
  caps = {}
  assert(load(route[1]))()
  vim.wait(30000, function() return #caps > 0 end, 50)
  for i = 2, #route + 1 do
    local c = caps[#caps]
    if not c then break end
    local ents = rows(c.entries)
    local plain = {}
    for k, v in ipairs(ents) do plain[k] = (tostring(v):gsub("\27%[[%d;]*m", "")) end
    out[tostring(c.opts.prompt)] = { rows = plain, opts = c.opts.fzf_opts or {} }
    local step = route[i]
    if not step then break end
    local row
    for k, v in ipairs(plain) do if v == step or v:find(step, 1, true) then row = ents[k]; break end end
    if not row then break end
    local n = #caps
    local act = c.opts.actions and c.opts.actions["default"]
    if type(act) == "table" then act = act.fn or act[1] end
    pcall(act, { row }, c.opts)
    vim.wait(30000, function() return #caps > n end, 50)
    if #caps == n then break end
  end
end
io.stdout:write(vim.json.encode(out))
"""

# (2026-11-30: the root lists the man sections as ONE row, "Man pages
# (sections 1-8)", which opens the "man> " menu of sections)
MANPAGES = "Man pages (sections 1-8)"
ROUTES = [
    ['require("config.docs").open()', "eBPF reference"],
    ['require("config.docs").open()', MANPAGES, "Miscellaneous (man 7)"],
    ['require("config.docs").open()', MANPAGES, "System administration (man 8)"],
    ['require("config.docs").open()', MANPAGES, "System calls (man 2)"],
]


def pickers():
    global _PICKERS
    if _PICKERS is None:
        out = nvim_lua(PICK_LUA.replace("ROUTES", json.dumps(json.dumps(ROUTES))))
        _PICKERS = json.loads(out[out.index("{"):]) if "{" in out else {}
    return _PICKERS


def picker_fzf_opts(fzf_opts):
    out = []
    for k in ("--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme", "--algo"):
        if k in fzf_opts:
            out += [k, str(fzf_opts[k])]
    for k in ("--exact", "--no-sort"):
        if fzf_opts.get(k):
            out.append(k)
    return out


# ── tests ───────────────────────────────────────────────────────────────────
class Grep(unittest.TestCase):
    """:DocsGrep <set> <query>: the page that answers it is in the result."""

    @classmethod
    def setUpClass(cls):
        grep_cmds([(g[2], g[1]) for g in GREP if have_set(g[1])] +
                  [(g[2], g[1]) for g in GREP_ABSENT if have_set(g[1])])

    def test_presence(self):
        for task, set_, q, exp, _n, _r in GREP:
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                files = files_in_order(run_grep(q, set_))
                self.assertIsNotNone(position(files, exp),
                                     "%s: :DocsGrep %s %r does not reach %s; first files: %s"
                                     % (task, set_ or "!", q, exp, files[:5]))

    def test_rank_regressions(self):
        """Lookups whose answer is already within the first N ranked files."""
        if not have_pipeline():
            self.skipTest("no _grep_pipeline (ranked picker) in docs.lua")
        pipe_cmds([(g[2], g[1]) for g in GREP if have_set(g[1])])
        for task, set_, q, exp, n, ranked in GREP:
            if ranked is not True:
                continue
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                files = pipeline_files(q, set_)
                pos = position(files, exp)
                self.assertTrue(pos and pos <= n, "%s: %r answer is file #%s, want top %d; first: %s"
                                % (task, q, pos, n, files[:5]))

    def test_gaps_are_still_gaps(self):
        for task, set_, q, why in GREP_ABSENT:
            with self.subTest(task=task, query=q):
                _skip_unless(set_)
                self.assertEqual([], run_grep(q, set_)[:3],
                                 "%r is now found: the gap (%s) was filled - move it to GREP" % (q, why))

    def test_libbpf_api_needs_source_toggle(self):
        """The libbpf API reference is the doxygen comments in src/libbpf.h.
        Until 2026-11-30 only ctrl-s (+source) reached it from the libbpf set;
        now :DocsGrep libbpf (no toggle) reaches it: the built site's api.md
        and the source API set's api/libbpf.h.md render those comments (the
        rendered text has no "@brief", so the name itself is searched)."""
        _skip_unless("libbpf")
        out = nvim_lua("""
local d = require("config.docs")
io.stdout:write((d._grep_cmd("bpf_object__open_file", d._set_scope("libbpf"))))
""")
        p = subprocess.run(["sh", "-c", out], capture_output=True, text=True, errors="replace")
        self.assertTrue("api/libbpf.h.md" in p.stdout or "site/api.md" in p.stdout, p.stdout[:300])


def _make_rank_xfail(task, set_, q, exp, n):
    @unittest.expectedFailure
    def t(self):
        _skip_unless(set_)
        if not have_pipeline():
            self.skipTest("no _grep_pipeline (ranked picker) in docs.lua")
        files = pipeline_files(q, set_)
        pos = position(files, exp)
        self.assertTrue(pos and pos <= n,
                        "%s: :DocsGrep %s %r - %s is file #%s, want top %d (ranking: a page whose FILE NAME "
                        "is the query, then headings/definitions, before examples that merely use it). First: %s"
                        % (task, set_ or "!", q, exp, pos, n, files[:5]))
    return t


class GrepRank(unittest.TestCase):
    """Outranked today in the live picker's ranked list; expectedFailure."""


for _i, (_t, _s, _q, _e, _n, _r) in enumerate(GREP):
    if _r is False:
        setattr(GrepRank, "test_%02d_%s_%s" % (_i, _t, "".join(c if c.isalnum() else "_" for c in _q)[:40]),
                _make_rank_xfail(_t, _s, _q, _e, _n))


class Symbols(unittest.TestCase):
    """:DocsSymbol linux."""

    def setUp(self):
        _skip_unless("linux")
        if not FZF:
            self.skipTest("fzf not installed")

    def test_kfuncs_listed_and_first(self):
        rows = sym_rows()
        for name in SYM_PRESENT:
            with self.subTest(name=name):
                got = fzf_filter(rows, name)
                self.assertTrue(got and ("] %s  (" % name) in got[0], "%s: first rows %s" % (name, got[:3]))

    def test_bpf_api_not_in_any_index(self):
        """Gap: helpers / libbpf API / bpf_experimental.h kfuncs have no symbol rows."""
        rows = sym_rows()
        names = {r.split("] ", 1)[1].split("  (", 1)[0] for r in rows}
        for name in SYM_ABSENT:
            with self.subTest(name=name):
                self.assertFalse(name in names, "%s is now indexed - move it to SYM_PRESENT" % name)

    def test_ebpf_set_has_a_symbol_index(self):
        """Fixed 2026-11-30: the eBPF ABI reference (one page per helper/kfunc/
        map/program type/syscall command/libbpf function) has a symbols.tsv
        built from its page paths (ebpf_symbols.py), so :DocsSymbol ebpf lists
        bpf_ringbuf_reserve, bpf_obj_new_impl, BPF_MAP_TYPE_RINGBUF ..."""
        _skip_unless("ebpf")
        files = glob.glob(os.path.join(DATA, "ebpf", "*", "symbols.tsv"))
        self.assertTrue(files, "no ebpf/<ver>/symbols.tsv")
        names = {}
        with open(files[0], errors="replace") as fh:
            for l in fh:
                f = l.rstrip("\n").split("\t")
                if len(f) == 4:
                    names[f[0]] = f[1]
        self.assertGreater(len(names), 1000)
        for name, kind in (("bpf_ringbuf_reserve", "helper"), ("bpf_obj_new_impl", "kfunc"),
                           ("BPF_MAP_TYPE_RINGBUF", "map type"), ("BPF_PROG_TYPE_XDP", "program type"),
                           ("BPF_MAP_CREATE", "syscall command"), ("bpf_object__open_file", "libbpf function")):
            with self.subTest(name=name):
                self.assertEqual(names.get(name), kind)

    def test_aya_api_lacks_kernel_side_crate(self):
        """Gap: the Aya API index holds the user-space `aya` crate only, not `aya-ebpf`."""
        items = os.path.join(DATA, "aya-api", "items.tsv")
        if not os.path.exists(items):
            self.skipTest("Aya API index not fetched")
        crates = {l.split("\t", 1)[0].split("::")[0] for l in open(items, errors="replace") if "\t" in l}
        self.assertNotIn("aya_ebpf", crates)


class Files(unittest.TestCase):
    """:DocsFile with no document open."""

    @classmethod
    def setUpClass(cls):
        if not FZF:
            raise unittest.SkipTest("fzf not installed")
        _skip_unless("ebpf")
        cls.rows = file_rows()

    def test_ranked(self):
        for typed, want, n, ranked in FILE:
            if not ranked:
                continue
            with self.subTest(typed=typed):
                got = fzf_filter(self.rows, typed)
                pos = next((i + 1 for i, r in enumerate(got) if want in r), None)
                self.assertTrue(pos and pos <= n, "%r: %s is row %s; first %s" % (typed, want, pos, got[:5]))


def _make_file_xfail(typed, want, n):
    @unittest.expectedFailure
    def t(self):
        got = fzf_filter(self.rows, typed)
        pos = next((i + 1 for i, r in enumerate(got) if want in r), None)
        self.assertTrue(pos and pos <= n, ":DocsFile %r: %s is row %s, want top %d (fuzzy junk first: %s)"
                        % (typed, want, pos, n, got[:5]))
    return t


for _i, (_ty, _w, _n, _r) in enumerate(FILE):
    if not _r:
        setattr(Files, "test_xf_%02d_%s" % (_i, "".join(c if c.isalnum() else "_" for c in _ty)), _make_file_xfail(_ty, _w, _n))


class Menus(unittest.TestCase):
    """:Docs root, man 2/7/8 and the eBPF page list, as the real pickers list them."""

    @classmethod
    def setUpClass(cls):
        if not FZF:
            raise unittest.SkipTest("fzf not installed")
        cls.p = pickers()

    def rank(self, prompt, typed, want):
        if prompt not in self.p:
            self.skipTest("picker %r not reached" % prompt)
        pk = self.p[prompt]
        got = fzf_filter(pk["rows"], typed, picker_fzf_opts(pk["opts"]))
        return next((i + 1 for i, r in enumerate(got) if want in r), None), got

    def test_ranked(self):
        for prompt, typed, want, n, ranked in MENU:
            if not ranked:
                continue
            with self.subTest(picker=prompt, typed=typed):
                pos, got = self.rank(prompt, typed, want)
                self.assertTrue(pos and pos <= n, "%s%s: %s is row %s; first %s" % (prompt, typed, want, pos, got[:5]))


def _make_menu_xfail(prompt, typed, want, n):
    @unittest.expectedFailure
    def t(self):
        pos, got = self.rank(prompt, typed, want)
        self.assertTrue(pos and pos <= n, "%s%s: %s is row %s, want top %d; fuzzy rows first: %s"
                        % (prompt, typed, want, pos, n, got[:5]))
    return t


for _i, (_p, _ty, _w, _n, _r) in enumerate(MENU):
    if not _r:
        setattr(Menus, "test_xf_%02d_%s" % (_i, "".join(c if c.isalnum() else "_" for c in _p + _ty)[:50]),
                _make_menu_xfail(_p, _ty, _w, _n))


def run_grep_raw(query, set_, regex=False):
    """(returncode, stdout+stderr lines) of the picker's command, regex or literal."""
    out = nvim_lua("""
local d = require("config.docs")
local scope = %s
if scope ~= "" then scope = d._set_scope(scope) end
io.stdout:write(d._grep_cmd(vim.json.decode(%s), scope ~= "" and scope or nil, %s))
""" % (json.dumps(set_), json.dumps(json.dumps(query)), "{ regex = true }" if regex else "nil"))
    p = subprocess.run(["sh", "-c", out], capture_output=True, text=True, errors="replace", timeout=300)
    return p.returncode, [l for l in (p.stdout + p.stderr).split("\n") if l]


class Negative(unittest.TestCase):
    """What must NOT happen: junk, leaks across scopes, errors on odd input."""

    def setUp(self):
        _skip_unless("ebpf")

    def test_made_up_identifier_returns_nothing(self):
        for set_ in ("ebpf", "bcc", ""):
            with self.subTest(set=set_ or "ALL"):
                _skip_unless(set_)
                rc, lines = run_grep_raw("bpf_frobnicate_xyzzy_42", set_)
                self.assertEqual([], lines, "made-up name gave rows: %s" % lines[:3])
                self.assertIn(rc, (0, 1))

    def test_no_match_shows_one_helpful_line(self):
        """The live picker: a made-up name gives exactly one 'No match' line."""
        if not have_pipeline():
            self.skipTest("no _grep_pipeline")
        for set_ in ("ebpf", ""):
            with self.subTest(set=set_ or "ALL"):
                rows = run_pipeline("bpf_frobnicate_xyzzy_42", set_)
                self.assertEqual(1, len(rows), rows[:3])
                self.assertTrue(rows[0][0].startswith("No match for"), rows[0][0])
                self.assertEqual("", rows[0][1], "the no-match line must not open a file")

    def test_scoped_no_match_points_to_other_sets(self):
        """A BCC-only name searched in ebpf says where it is found."""
        if not have_pipeline():
            self.skipTest("no _grep_pipeline")
        _skip_unless("bcc")
        rows = run_pipeline("get_syscall_fnname", "ebpf")
        self.assertEqual(1, len(rows))
        self.assertIn("bcc", rows[0][0])

    def test_scope_is_respected(self):
        """get_syscall_fnname is BCC-only: not in the ebpf scope, found by :DocsGrep!."""
        _skip_unless("bcc")
        self.assertEqual([], run_grep("get_syscall_fnname", "ebpf"))
        self.assertTrue(any("/bcc/" in l for l in run_grep("get_syscall_fnname", "")))
        ebpf_dir = os.path.join(DATA, "ebpf") + "/"
        leaks = [l for l in run_grep("bpf_ringbuf_reserve", "ebpf") if not l.startswith(ebpf_dir)]
        self.assertEqual([], leaks[:3], "ebpf-scoped search returned rows from elsewhere")

    def test_odd_literal_queries_are_safe(self):
        odd = ["bpf_map_*(", "-target bpf", "--help", 'SEC("xdp")', "a\\b\\", "[0-9]+", "(?i)ringbuf",
               "ŝçhèd_ëxt ✓", "x" * 300, "   ", "'", "$(echo pwned)", "`id`"]
        for q in odd:
            with self.subTest(query=q[:30]):
                rc, lines = run_grep_raw(q, "ebpf")
                self.assertIn(rc, (0, 1), "rg exited %s for %r: %s" % (rc, q, lines[:2]))
                self.assertFalse(any("error" in l.lower() and "ebpf/master" not in l for l in lines[:5]),
                                 "%r produced an error line: %s" % (q, lines[:2]))
                self.assertFalse(any("pwned" == l.strip() or l.startswith("uid=") for l in lines),
                                 "%r was executed by the shell" % q)

    def test_literal_metachar_query_matches_literally(self):
        rc, lines = run_grep_raw('SEC("xdp")', "ebpf")
        self.assertTrue(lines, 'SEC("xdp") (literal) found nothing')
        self.assertTrue(all('SEC("xdp")' in l for l in lines[:20]))

    def test_invalid_regex_shows_rg_error(self):
        rc, lines = run_grep_raw("bpf_(map", "ebpf", regex=True)
        self.assertEqual(2, rc)
        self.assertTrue(any("regex parse error" in l for l in lines), "no rg error shown: %s" % lines[:3])

    def test_lowercase_words_find_capitalised_heading(self):
        files = files_in_order(run_grep("bpf ring buffer", "linux"))
        self.assertIn("linux/v7.2/site/bpf/ringbuf.md", files)
        files = files_in_order(run_grep("tail calls", "ebpf"))
        self.assertIn(E + "linux/concepts/tail-calls.md", files)

    def test_heading_with_inline_code_is_findable(self):
        """'# Helper function `bpf_loop`': the backticks break a typed phrase."""
        files = files_in_order(run_grep("helper function bpf_loop", "ebpf"))
        self.assertIn(E + "linux/helper-function/bpf_loop.md", files)

    def test_uppercase_query_is_case_sensitive(self):
        lines = run_grep("RINGBUF", "ebpf")
        self.assertTrue(lines)
        self.assertTrue(all("RINGBUF" in l.split(":", 3)[-1] for l in lines),
                        "uppercase query matched lowercase text")

    def test_hit_coordinates_point_at_the_text(self):
        """The line/col a row carries is where the viewer and preview jump."""
        for q in ("bpf_ringbuf_reserve", "BPF_MAP_TYPE_LPM_TRIE"):
            for l in run_grep(q, "ebpf")[:10]:
                path, ln, col, _text = l.split(":", 3)
                with open(path, errors="replace") as fh:
                    line = fh.read().split("\n")[int(ln) - 1]
                self.assertEqual(q.lower(), line.encode()[int(col) - 1:int(col) - 1 + len(q)].decode(errors="replace").lower())

    def test_file_and_symbol_nonmatch_show_nothing(self):
        if not FZF:
            self.skipTest("fzf")
        self.assertEqual([], fzf_filter(sym_rows(), "'bpf_frobnicate_xyzzy"))
        out = nvim_lua("""
vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")
local d = require("config.docs")
io.stdout:write(vim.json.encode(d._file_entries(d._set_scope("ebpf"))))
""")
        rows = json.loads(out[out.index("["):])
        self.assertTrue(rows)
        self.assertEqual([], fzf_filter(rows, "'zzqxj_nonexistent"))
        self.assertEqual([], [r for r in rows if "[bcc" in r or "reference_guide" in r][:3],
                         "the ebpf-scoped :DocsFile lists other sets")


class LivePicker(unittest.TestCase):
    """The real pickers in tmux (fzf_live for :DocsGrep, fzf_exec for :DocsFile):
    results must appear, Enter must open the hit, and latency is recorded.
    On 2026-11-29 23:16 :DocsGrep showed 0/0 for every query and :DocsFile
    (all sets) took ~9.5 s to list its rows; both fixed by ~23:50 (see report)."""

    LAT = {}

    @classmethod
    def setUpClass(cls):
        if os.environ.get("DOCS_NO_TMUX") or not shutil.which("tmux"):
            raise unittest.SkipTest("tmux live test disabled")
        _skip_unless("ebpf")
        cls.sess = "bpftest%d" % os.getpid()
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.sess, "-x", "200", "-y", "50", "nvim"],
                       cwd=NVIM_CFG, check=True)
        time.sleep(3)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.sess], capture_output=True)
        if cls.LAT:
            print("\nlive picker latency (s):", json.dumps(cls.LAT, indent=1))

    def pane(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.sess, "-p"], capture_output=True, text=True).stdout

    def keys(self, *k, literal=False):
        subprocess.run(["tmux", "send-keys", "-t", self.sess] + (["-l"] if literal else []) + list(k))

    def picker(self, cmd, query, wait=30):
        """Open `cmd`, wait for its prompt and initial list, type `query`.
        Returns (count, total, open_s, first_result_s, pane)."""
        import re
        for _ in range(3):
            if "\u256d" in self.pane():
                self.keys("Escape")
                time.sleep(0.4)
        self.keys(":" + cmd, "Enter")
        t0 = time.time()
        count_re = re.compile(r"> .*?(\d+)/(\d+)(?:\.\.|\s)")
        prev, opened = None, None
        while time.time() - t0 < wait:
            time.sleep(0.05)
            m = count_re.search(self.pane())
            if m and m.group(0) == prev:
                opened = time.time() - t0
                break
            prev = m.group(0) if m else None
        self.keys(query, literal=True)
        t1 = time.time()
        first = None
        while time.time() - t1 < wait:
            time.sleep(0.05)
            pn = self.pane()
            m = count_re.search(pn)
            if m and int(m.group(1)) > 0:
                first = time.time() - t1
                break
        time.sleep(0.5)
        pn = self.pane()
        m = count_re.search(pn)
        self.LAT[cmd + " | " + query] = {"open": opened, "first_result": first}
        return (int(m.group(1)) if m else None, int(m.group(2)) if m else None, opened, first, pn)

    def test_docsgrep_scoped_shows_results(self):
        n, _t, _o, first, _p = self.picker("DocsGrep ebpf", "bpf_ringbuf_reserve")
        self.assertTrue(n and n > 0, ":DocsGrep ebpf bpf_ringbuf_reserve shows %s results (the command finds ~107)" % n)

    def test_docsgrep_all_shows_results(self):
        n, _t, _o, first, _p = self.picker("DocsGrep!", "BPF_MAP_TYPE_LPM_TRIE")
        self.assertTrue(n and n > 0, ":DocsGrep! BPF_MAP_TYPE_LPM_TRIE shows %s results" % n)

    def test_docsfile_lists_and_opens(self):
        n, total, _o, _f, pn = self.picker("DocsFile", "helper-function/bpf_ringbuf_reserve")
        self.assertTrue(n and n > 0, "no :DocsFile row")
        self.assertIn("bpf_ringbuf_reserve", pn)
        self.keys("Enter")
        time.sleep(3)
        pn = self.pane()
        self.assertIn("bpf_ringbuf_reserve", pn.split("\n")[0] + pn, "Enter did not open the page")

    def test_speed_scoped_grep(self):
        """Owner bound: scoped set <= 300 ms from last keystroke to first row."""
        self.picker("DocsGrep ebpf", "bpf_map")  # warm-up
        _n, _t, _o, first, _p = self.picker("DocsGrep ebpf", "bpf_redirect_map")
        self.assertIsNotNone(first, "no row at all")
        if os.environ.get("DOCS_SPEED_BOUNDS"):
            self.assertLessEqual(first, 0.3, "first row after %s s" % first)

    def test_speed_whole_library_grep(self):
        """Owner bound: whole library <= 1 s."""
        _n, _t, _o, first, _p = self.picker("DocsGrep!", "bpf_ringbuf_submit")
        self.assertIsNotNone(first, "no row at all")
        if os.environ.get("DOCS_SPEED_BOUNDS"):
            self.assertLessEqual(first, 1.0, "first row after %s s" % first)

    def test_speed_docsfile_open(self):
        """:DocsFile (all sets) lists its rows within 1 s (9.5 s at 23:20, 0.4 s after the cache landed)."""
        _n, _t, opened, _f, _p = self.picker("DocsFile", "xdp")
        self.assertIsNotNone(opened, "the list never completed")
        if os.environ.get("DOCS_SPEED_BOUNDS"):
            self.assertLessEqual(opened, 1.0, "list complete after %s s" % opened)


# ── Round 2 (2026-11-30): 13 projects built through the REAL pickers in tmux ──
# Every row below was typed into the real picker (tmux, see
# scratchpad/reports/tasksim_bpf2.md for latency, rank, preview, landing line
# and D); here the same lookups are replayed headlessly through the code the
# pickers run:
#   g  :DocsGrep <set>   M._grep_pipeline(q, M._set_scope(set)) (ranked rows)
#   s  :DocsSymbol <set> the rows M.symbols(set) hands fzf + its fzf options
#   f  :DocsFile <set>   M._file_entries(scope) + M._list_fzf_opts
# (id, kind, set, query, expected row fragments (path or page title), N, gap)
# (libbpf's own "LIBBPF API" page renders the same headers' doc comments as
# the generated api/ pages: either is the answer, as for QEMU's qdev_new)
#   gap None                -> regression: the answer is within the first N rows
#   gap ("rank", why)       -> expectedFailure: found, but below N
#   gap ("upstream", why)   -> expectedFailure: no upstream document has it
# The artefacts these lookups built (9 BPF objects + skeletons + 4 libbpf
# loaders, BCC tool, bpftrace scripts, Aya workspace) are checked by
# Round2Artefacts when their build dir is given (BPF_TASKSIM_BUILD=...).
R2_COLLECT_LUA = r"""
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
vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")
local fz = require("fzf-lua")
local caps = {}
fz.fzf_exec = function(e, o) caps[#caps + 1] = { e = e, o = o or {} } end
fz.fzf_live = function(_, o) caps[#caps + 1] = { e = {}, o = o or {} } end
local d = require("config.docs")
local IN = vim.json.decode(INPUT)
local out = { pipe = {}, sym = {}, files = {}, scopes = {} }
local function scope_of(set)
  if set == "" then return nil end
  return d._set_scope(set) or ("/nonexistent/" .. set)
end
for i, g in ipairs(IN.grep) do
  local ok, c = pcall(d._grep_pipeline, g[1], scope_of(g[2]))
  out.pipe[i] = ok and c or ""
end
for _, set in ipairs(IN.sym) do
  caps = {}
  pcall(d.symbols, set)
  vim.wait(20000, function() return #caps > 0 end, 20)
  local c = caps[1]
  local rows = c and c.e or {}
  if type(rows) == "string" then
    rows = vim.split(vim.system({ "sh", "-c", rows }, { text = true }):wait().stdout or "", "\n", { trimempty = true })
  elseif type(rows) == "function" then
    local got, done = {}, false
    pcall(rows, function(x) if x == nil then done = true else got[#got + 1] = x end end)
    vim.wait(20000, function() return done end, 20)
    rows = got
  end
  for k, v in ipairs(rows) do rows[k] = (tostring(v):gsub("\27%[[%d;]*m", "")) end
  out.sym[set] = { rows = rows, opts = (c and c.o.fzf_opts) or vim.empty_dict(), prompt = c and c.o.prompt }
end
-- :DocsFile <set>: the real picker (M._docs_file), its rows and fzf options
for _, set in ipairs(IN.files) do
  caps = {}
  pcall(d._docs_file, set)
  vim.wait(20000, function() return #caps > 0 end, 20)
  local c = caps[1]
  local ents = c and c.e or {}
  if type(ents) == "string" then
    ents = vim.split(vim.system({ "sh", "-c", ents }, { text = true }):wait().stdout or "", "\n", { trimempty = true })
  end
  for k, v in ipairs(ents) do ents[k] = (tostring(v):gsub("\27%[[%d;]*m", "")) end
  out.files[set] = { rows = ents, opts = (c and c.o.fzf_opts) or vim.empty_dict(), prompt = c and c.o.prompt }
end
for _, set in ipairs(IN.scopes) do
  out.scopes[set] = d._set_scopes(set) or vim.empty_dict()
end
io.stdout:write(vim.json.encode(out))
"""

_R2 = None
_R2PIPE = {}
_ANSI = __import__("re").compile(r"\x1b\[[0-9;]*m")


def r2data():
    global _R2
    if _R2 is None:
        grep = sorted({(q, s) for (_i, k, s, q, _e, _n, _g) in R2 if k == "g"} |
                      {(q, s) for (_n, s, q, _w) in R2_NEG})
        inp = {"grep": [list(x) for x in grep],
               "sym": sorted({s for (_i, k, s, _q, _e, _n, _g) in R2 if k == "s"}),
               "files": sorted({s for (_i, k, s, _q, _e, _n, _g) in R2 if k == "f"}),
               "scopes": ["bpf", "ebpf", "libbpf", "bpftrace", "bcc", "aya", "aya-api", "cilium", "man8"]}
        out = nvim_lua(R2_COLLECT_LUA.replace("INPUT", json.dumps(json.dumps(inp))), timeout=900)
        _R2 = json.loads(out[out.index("{"):])
        _R2["gi"] = {tuple(x): i for i, x in enumerate(grep)}
    return _R2


def r2_pipe(q, set_):
    """[(display text incl. page title, path, lnum)] as :DocsGrep <set> lists them."""
    key = (q, set_)
    if key not in _R2PIPE:
        cmd = r2data()["pipe"][r2data()["gi"][key]]
        rows = []
        if cmd:
            p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
            for l in p.stdout.split("\n"):
                if not l.strip():
                    continue
                f = (_ANSI.sub("", l).split("\t") + [""] * 9)[:9]
                path = next((x for x in f if x.startswith("/")), "")
                lnum = next((x for x in f[1:] if x.isdigit()), "")
                rows.append((f[0] + " " + f[6], path, lnum))
        _R2PIPE[key] = rows
    return _R2PIPE[key]


def _sym_fzf_args(fo):
    out = []
    for k in ("--exact", "--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme", "--algo"):
        v = (fo or {}).get(k)
        if v is None or v is False:
            continue
        out.append(k if v is True else "%s=%s" % (k, v))
    return out


def r2_lookup(kind, set_, q):
    if kind == "g":
        return r2_pipe(q, set_)
    pk = (r2data()["sym"] if kind == "s" else r2data()["files"]).get(set_) or {}
    got = fzf_filter(pk.get("rows") or [], q, _sym_fzf_args(pk.get("opts")))
    return [(" ".join(str(r).split("\t")[:3]), "", "") for r in got]


def _r2_rank(rows, exp):
    for k, row in enumerate(rows, 1):
        hay = (row[0] + " " + row[1]).lower()
        if any(e.lower() in hay for e in exp):
            return k
    return 0


def _make_r2(lid, kind, set_, q, exp, n, gap):
    def t(self):
        if not FZF:
            self.skipTest("fzf not installed")
        for s in (set_.split()[0] if set_ else "",):
            if s in SET_MARK:
                _skip_unless(s)
        rows = r2_lookup(kind, set_, q)
        r = _r2_rank(rows, exp)
        picker = {"g": ":DocsGrep", "s": ":DocsSymbol", "f": ":DocsFile"}[kind] + " " + (set_ or "!")
        why = (" - %s: %s" % gap) if gap else ""
        self.assertTrue(0 < r <= n, "%s %s %r: %s at row %d of %d (want <= %d)%s; top: %s"
                        % (lid, picker, q, exp, r, len(rows), n, why, [row[0][:90] for row in rows[:3]]))
        if kind == "g" and rows[r - 1][1] and rows[r - 1][2]:
            # Enter lands on the row's line: it (or the next) holds the query
            try:
                lines = open(rows[r - 1][1], errors="replace").read().split("\n")
            except OSError:
                lines = []
            ln = int(rows[r - 1][2])
            near = "\n".join(lines[max(0, ln - 1):ln + 1]).lower()
            key = q.strip().split()[0].lower().strip("\"'(")
            self.assertIn(key, near, "%s %r: row %d opens %s:%s, which does not show it"
                          % (lid, q, r, rows[r - 1][1], ln))
    if gap:
        return unittest.expectedFailure(t)
    return t


E2 = "ebpf/master/docs/"
L2 = "libbpf/v1.8.0/"
K2 = "linux/v7.2/site/"
BT = "bpftrace/v0.27.1/"
R2 = [
    # P1 CO-RE tracer + ring buffer (libbpf, skeleton)
    ("P1-02", "g", "libbpf", "vmlinux.h", [L2 + "site/libbpf_overview.md"], 1, None),
    ("P1-03", "s", "libbpf", "BPF_CORE_READ", ["api/bpf_core_read.h.md", "[libbpf v1.8.0] api.md"], 1, None),
    ("P1-04", "g", "ebpf", "BPF_CORE_READ", [E2 + "ebpf-library/libbpf/ebpf/BPF_CORE_READ.md"], 1, None),
    ("P1-05", "g", "libbpf", "bpf_object__open_file", [L2 + "api/libbpf.h.md", "LIBBPF API"], 1, None),
    ("P1-06", "s", "libbpf", "bpf_object__load", ["api/libbpf.h.md"], 1, None),
    ("P1-07", "s", "libbpf", "bpf_program__attach", ["api/libbpf.h.md"], 1, None),
    ("P1-08", "g", "libbpf", "ring_buffer__new", [L2 + "api/libbpf.h.md", "LIBBPF API"], 1, None),
    ("P1-09", "s", "ebpf", "ring_buffer__poll", ["userspace/ring_buffer__poll.md"], 1, None),
    ("P1-10", "g", "ebpf", "bpf_ringbuf_reserve", [E2 + "linux/helper-function/bpf_ringbuf_reserve.md"], 1, None),
    ("P1-12", "g", "man8", "skeleton", ["bpftool-gen"], 1, None),
    ("P1-13", "f", "libbpf", "program_types", ["program_types.md"], 1, None),
    ("P1-14", "g", "libbpf", "tp_btf", [L2 + "site/program_types.md", L2 + "site/api.md"], 2, None),
    ("P1-15", "g", "ebpf", "bpf_get_current_pid_tgid", [E2 + "linux/helper-function/bpf_get_current_pid_tgid.md"], 1, None),
    ("P1-18", "g", "", "BPF_CORE_READ_STR_INTO", [E2 + "ebpf-library/libbpf/ebpf/BPF_CORE_READ_STR_INTO.md"], 1, None),
    # P2 XDP firewall + AF_XDP
    ("P2-01", "g", "ebpf", "xdp_md", [E2 + "linux/program-type/BPF_PROG_TYPE_XDP.md"], 3,
     ("rank", "39 rows; kfunc pages whose signature takes `struct xdp_md *` come first, the XDP program type is row ~21")),
    ("P2-02", "s", "ebpf", "BPF_PROG_TYPE_XDP", ["program-type/BPF_PROG_TYPE_XDP.md"], 1, None),
    ("P2-03", "g", "ebpf", "XDP_DROP", [E2 + "linux/program-type/BPF_PROG_TYPE_XDP.md"], 1, None),
    ("P2-04", "g", "cilium", "XDP_TX", ["reference-guides/bpf/progtypes.rst"], 1, None),
    ("P2-05", "g", "ebpf", "bpf_xdp_adjust_head", [E2 + "linux/helper-function/bpf_xdp_adjust_head.md"], 1, None),
    ("P2-06", "s", "ebpf", "bpf_redirect_map", ["helper-function/bpf_redirect_map.md"], 1, None),
    ("P2-07", "g", "linux", "AF_XDP", [K2 + "networking/af_xdp.md"], 3, None),
    ("P2-08", "g", "linux", "XDP_USE_NEED_WAKEUP", [K2 + "networking/af_xdp.md"], 1, None),
    ("P2-09", "s", "libbpf", "bpf_xdp_attach", ["api/libbpf.h.md"], 1, None),
    ("P2-10", "g", "ebpf", "XDP_FLAGS_SKB_MODE", [E2 + "ebpf-library/libbpf/userspace/bpf_xdp_attach.md"], 1,
     ("rank", "bpf_xdp_query / bpf_xdp_query_id pages (which only mention the flag) come before bpf_xdp_attach (row 3)")),
    ("P2-11", "s", "ebpf", "BPF_MAP_TYPE_DEVMAP", ["map-type/BPF_MAP_TYPE_DEVMAP.md"], 1, None),
    ("P2-12", "g", "ebpf", "bpf_fib_lookup", [E2 + "linux/helper-function/bpf_fib_lookup.md"], 1, None),
    ("P2-13", "s", "libbpf", "bpf_htons", ["api.md", "bpf_endian.h"], 1, None),
    ("P2-15", "s", "ebpf", "BPF_MAP_TYPE_XSKMAP", ["map-type/BPF_MAP_TYPE_XSKMAP.md"], 1, None),
    # P3 tc classifier
    ("P3-01", "g", "ebpf", "__sk_buff", [E2 + "linux/program-context/__sk_buff.md"], 1, None),
    ("P3-02", "s", "libbpf", "bpf_tc_attach", ["api/libbpf.h.md"], 1, None),
    ("P3-03", "g", "libbpf", "BPF_TC_INGRESS", [L2], 1, None),
    ("P3-04", "g", "ebpf", "TC_ACT_OK", [E2 + "linux/program-type/BPF_PROG_TYPE_SCHED_CLS.md"], 2, None),
    ("P3-05", "g", "cilium", "direct-action", ["cilium/master/"], 1, None),
    ("P3-07", "s", "ebpf", "bpf_skb_load_bytes", ["helper-function/bpf_skb_load_bytes.md"], 1, None),
    ("P3-08", "g", "libbpf", "tcx/ingress", [L2 + "site/program_types.md"], 1, None),
    ("P3-09", "s", "libbpf", "bpf_program__attach_tcx", ["api/libbpf.h.md"], 1, None),
    ("P3-10", "g", "libbpf", "bpf_tc_hook_create", [L2 + "api/libbpf.h.md", "LIBBPF API"], 1, None),
    ("P3-12", "g", "ebpf", "BPF_PROG_TYPE_SCHED_ACT", [E2 + "linux/program-type/BPF_PROG_TYPE_SCHED_ACT.md"], 1, None),
    # P4 LSM
    ("P4-01", "g", "linux", "BPF_PROG_TYPE_LSM", [K2 + "bpf/prog_lsm.md"], 3,
     ("rank", "2 rows only (the libbpf program-types table and uapi bpf.h): LSM BPF Programs (prog_lsm.rst) "
              "never spells BPF_PROG_TYPE_LSM - it is found by `lsm/` or `LSM BPF`")),
    ("P4-02", "g", "ebpf", "BPF_PROG_TYPE_LSM", [E2 + "linux/program-type/BPF_PROG_TYPE_LSM.md"], 1, None),
    ("P4-03", "f", "linux", "prog_lsm", ["bpf/prog_lsm.md"], 1, None),
    ("P4-04", "g", "ebpf", "lsm_hook_defs", [E2 + "linux/program-type/BPF_PROG_TYPE_LSM.md"], 1, None),
    ("P4-05", "g", "linux", "CONFIG_BPF_LSM", [K2 + "bpf/prog_lsm.md"], 1,
     ("upstream", "no v7.2 Documentation/ file names CONFIG_BPF_LSM (only kernel/bpf/Kconfig / security/Kconfig)")),
    ("P4-07", "s", "libbpf", "bpf_program__attach_lsm", ["api/libbpf.h.md"], 1, None),
    ("P4-08", "s", "libbpf", "BPF_PROG", ["bpf_tracing.h", "[libbpf v1.8.0] api.md"], 1, None),
    ("P4-10", "g", "linux", "file_mprotect", [K2 + "bpf/prog_lsm.md"], 1, None),
    # P5 kprobe / fentry / fexit / uprobe / USDT
    ("P5-01", "g", "libbpf", "BPF_KPROBE", [L2 + "api/bpf_tracing.h.md", "LIBBPF API"], 2, None),
    ("P5-02", "s", "libbpf", "BPF_KRETPROBE", ["api.md", "bpf_tracing.h"], 1, None),
    ("P5-03", "s", "libbpf", "bpf_program__attach_kprobe_opts", ["api/libbpf.h.md"], 1, None),
    ("P5-04", "g", "ebpf", "fexit", [E2 + "linux/program-type/BPF_PROG_TYPE_TRACING.md"], 1, None),
    ("P5-05", "g", "libbpf", "fentry/", [L2 + "site/program_types.md"], 3,
     ("rank", "the section table writes `fentry+`, never `fentry/`; the libbpf.h doc comments that mention "
              "fentry/fexit programs come first")),
    ("P5-06", "s", "libbpf", "bpf_program__attach_uprobe_opts", ["api/libbpf.h.md"], 1, None),
    ("P5-07", "g", "libbpf", "uprobe.multi", [L2 + "site/program_types.md"], 1, None),
    ("P5-08", "g", "ebpf", "BPF_USDT", [E2 + "ebpf-library/libbpf/ebpf/BPF_USDT.md"], 1, None),
    ("P5-09", "s", "libbpf", "bpf_program__attach_usdt", ["api/libbpf.h.md"], 1, None),
    ("P5-12", "g", "ebpf", "bpf_get_func_ip", [E2 + "linux/helper-function/bpf_get_func_ip.md"], 1, None),
    ("P5-13", "g", "linux", "uprobe_events", [K2 + "trace/uprobetracer.md"], 1, None),
    ("P5-14", "g", "ebpf", "bpf_get_attach_cookie", [E2 + "linux/helper-function/bpf_get_attach_cookie.md"], 1, None),
    # P6 iterators
    ("P6-01", "f", "linux", "bpf_iterators", ["bpf/bpf_iterators.md"], 1, None),
    ("P6-02", "g", "linux", "bpf_iter__task", [K2 + "bpf/bpf_iterators.md"], 1, None),
    ("P6-03", "g", "libbpf", "iter/", [L2 + "site/program_types.md"], 1,
     ("rank", "0 rows: the section table writes `iter+` / `iter.s+` and footnote 13 `iter[.s]/<struct-name>`; "
              "nothing says `iter/task` literally")),
    ("P6-04", "s", "libbpf", "bpf_program__attach_iter", ["api/libbpf.h.md"], 1, None),
    ("P6-05", "s", "libbpf", "bpf_iter_create", ["api/bpf.h.md"], 1, None),
    ("P6-06", "g", "ebpf", "BPF_SEQ_PRINTF", [E2 + "ebpf-library/libbpf/ebpf/bpf_seq_printf.md"], 1, None),
    ("P6-09", "s", "ebpf", "bpf_iter_num_new", ["kfuncs/bpf_iter_num_new.md"], 1, None),
    ("P6-10", "g", "ebpf", "bpf_for", [E2 + "ebpf-library/libbpf/ebpf/bpf_for.md"], 1, None),
    ("P6-11", "g", "linux", "bpf_iter_link_info", ["include/uapi/linux/bpf.h", K2 + "bpf/bpf_iterators.md"], 1, None),
    # P7 struct_ops / sched_ext
    ("P7-01", "f", "linux", "sched-ext", ["scheduler/sched-ext.md"], 1, None),
    ("P7-02", "g", "linux", "SCX_DSQ_GLOBAL", [K2 + "scheduler/sched-ext.md"], 1, None),
    ("P7-03", "s", "ebpf", "scx_bpf_dsq_insert", ["scx_bpf_dsq_insert.md"], 1, None),
    ("P7-04", "g", "ebpf", "BPF_PROG_TYPE_STRUCT_OPS", [E2 + "linux/program-type/BPF_PROG_TYPE_STRUCT_OPS.md"], 1, None),
    ("P7-05", "g", "libbpf", "struct_ops", [L2 + "site/program_types.md"], 2, None),
    ("P7-06", "s", "libbpf", "bpf_map__attach_struct_ops", ["api/libbpf.h.md"], 1, None),
    ("P7-08", "g", "ebpf", "sched_ext_ops", [E2 + "linux/program-type/BPF_PROG_TYPE_STRUCT_OPS/sched_ext_ops.md"], 3, None),
    ("P7-10", "g", "linux", "select_cpu", [K2 + "scheduler/sched-ext.md"], 1, None),
    ("P7-11", "g", "linux", "SEC(\".struct_ops", [K2 + "scheduler/sched-ext.md"], 1, None),
    ("P7-12", "s", "ebpf", "scx_bpf_create_dsq", ["scx_bpf_create_dsq.md"], 1, None),
    ("P7-13", "g", "ebpf", "tcp_congestion_ops", ["tcp_congestion_ops.md"], 1, None),
    # P8 map types
    ("P8-01", "s", "ebpf", "BPF_MAP_TYPE_HASH", ["map-type/BPF_MAP_TYPE_HASH.md"], 1, None),
    ("P8-02", "s", "ebpf", "BPF_MAP_TYPE_ARRAY", ["map-type/BPF_MAP_TYPE_ARRAY.md"], 1, None),
    ("P8-03", "g", "linux", "BPF_MAP_TYPE_PERCPU_HASH", [K2 + "bpf/map_hash.md"], 1, None),
    ("P8-04", "s", "ebpf", "BPF_MAP_TYPE_LRU_HASH", ["map-type/BPF_MAP_TYPE_LRU_HASH.md"], 1, None),
    ("P8-05", "f", "linux", "map_lpm_trie", ["bpf/map_lpm_trie.md"], 1, None),
    ("P8-06", "s", "ebpf", "BPF_MAP_TYPE_RINGBUF", ["map-type/BPF_MAP_TYPE_RINGBUF.md"], 1, None),
    ("P8-07", "s", "ebpf", "BPF_MAP_TYPE_PERF_EVENT_ARRAY", ["map-type/BPF_MAP_TYPE_PERF_EVENT_ARRAY.md"], 1, None),
    ("P8-08", "s", "ebpf", "BPF_MAP_TYPE_STACK_TRACE", ["map-type/BPF_MAP_TYPE_STACK_TRACE.md"], 1, None),
    ("P8-09", "g", "ebpf", "bpf_get_stackid", [E2 + "linux/helper-function/bpf_get_stackid.md"], 1, None),
    ("P8-10", "s", "ebpf", "BPF_MAP_TYPE_PROG_ARRAY", ["map-type/BPF_MAP_TYPE_PROG_ARRAY.md"], 1, None),
    ("P8-11", "f", "linux", "map_bloom_filter", ["bpf/map_bloom_filter.md"], 1, None),
    ("P8-12", "s", "ebpf", "BPF_MAP_TYPE_ARENA", ["map-type/BPF_MAP_TYPE_ARENA.md"], 1, None),
    ("P8-13", "g", "ebpf", "bpf_arena_alloc_pages", [E2 + "linux/kfuncs/bpf_arena_alloc_pages.md"], 1, None),
    ("P8-14", "g", "libbpf", "__uint(max_entries", [L2], 1,
     ("upstream", "libbpf's own docs never show a BTF-defined map (`__uint(type, ...)` / `SEC(\".maps\")`); "
                  "the eBPF reference map-type pages do (`:DocsGrep ebpf __uint(max_entries`)")),
    ("P8-15", "g", "ebpf", "bpf_perf_event_output", [E2 + "linux/helper-function/bpf_perf_event_output.md"], 1, None),
    ("P8-16", "s", "ebpf", "BPF_MAP_TYPE_PERCPU_ARRAY", ["map-type/BPF_MAP_TYPE_PERCPU_ARRAY.md"], 1, None),
    ("P8-17", "g", "ebpf", "bpf_map_peek_elem", [E2 + "linux/helper-function/bpf_map_peek_elem.md"], 1, None),
    ("P8-19", "g", "ebpf", "__uint(max_entries", [E2 + "linux/map-type/", E2 + "linux/concepts/maps.md"], 3, None),  # (the maps concept page defines a map so)
    # P9 verifier errors (messages checked against kernel/bpf/*.c at v7.2)
    ("P9-01", "g", "linux", "invalid mem access", [K2 + "bpf/verifier.md"], 1, None),
    ("P9-02", "g", "", "invalid access to packet", [K2 + "bpf/verifier.md", K2 + "bpf/btf.md"], 2, None),
    ("P9-03", "g", "", "R0 !read_ok", ["/bpf/verifier."], 1, None),
    ("P9-05", "g", "", "Unreleased reference", ["/bpf/verifier."], 1, None),
    ("P9-06", "g", "", "back-edge from insn", ["/bpf/verifier"], 1,
     ("upstream", "v7.2 prints it from kernel/bpf/cfg.c; no Documentation/ page quotes it")),
    ("P9-07", "g", "", "BPF program is too large", ["/bpf/verifier", "bpf(2)", "bpf.2"], 3, None),
    ("P9-09", "g", "libbpf", "kernel_log_level", [L2 + "api/libbpf.h.md"], 1, None),
    ("P9-11", "g", "", "unbounded memory access", ["/bpf/verifier"], 1,
     ("upstream", "kernel/bpf/verifier.c only; the hits are bpftrace's internals_development.md and LWN-style notes")),
    ("P9-13", "g", "ebpf", "BPF_LOG_LEVEL", [E2 + "linux/syscall/BPF_PROG_LOAD.md"], 5, None),
    ("P9-14", "g", "", "math between", ["/bpf/verifier"], 1,
     ("upstream", "`math between %s pointer and register with unbounded min value` is kernel/bpf/verifier.c only")),
    ("P9-15", "f", "linux", "verifier", ["bpf/verifier.md"], 1, None),
    ("P9-16", "g", "", "invalid read from stack", ["/bpf/verifier"], 1,
     ("upstream", "the v7.2 message (verifier.c:3824 `invalid read from stack off %d+%d size %d`); verifier.rst "
                  "still quotes the old `invalid indirect read from stack`")),
    # P10 BTF / kfuncs / globals
    ("P10-01", "g", "linux", "BTF_KIND_STRUCT", [K2 + "bpf/btf.md"], 1, None),
    ("P10-04", "g", "ebpf", "__ksym", [E2 + "linux/concepts/kfuncs.md", E2 + "ebpf-library/libbpf/ebpf/__ksym.md"], 3, None),
    ("P10-05", "g", "linux", "KF_ACQUIRE", [K2 + "bpf/kfuncs.md"], 1, None),
    ("P10-06", "s", "ebpf", "bpf_obj_new_impl", ["kfuncs/bpf_obj_new_impl.md"], 1, None),
    # (the expectation is a libbpf page about .rodata globals: the words now also
    # match a macro body in LIBBPF API, which is no answer)
    ("P10-08", "g", "libbpf", "const volatile", [".rodata"], 1,
     ("upstream", "libbpf's docs never show .rodata `const volatile` globals; bpftool-gen(8) and the eBPF "
                  "reference do (`:DocsGrep man8 const volatile`)")),
    ("P10-09", "s", "libbpf", "btf__load_vmlinux_btf", ["api/btf.h.md"], 1, None),
    ("P10-10", "s", "libbpf", "bpf_core_field_exists", ["bpf_core_read.h", "[libbpf v1.8.0] api.md"], 1, None),
    ("P10-11", "g", "linux", "BTF_ID_FLAGS", [K2 + "bpf/kfuncs.md", "api/include/linux/btf_ids.h"], 1, None),
    ("P10-12", "s", "libbpf", "bpf_map__set_initial_value", ["api/libbpf.h.md"], 1, None),
    ("P10-13", "g", "ebpf", "__kconfig", [E2 + "ebpf-library/libbpf/ebpf/__kconfig.md"], 1, None),
    ("P10-14", "g", "linux", "BTF_KIND_FUNC_PROTO", [K2 + "bpf/btf.md"], 1, None),
    ("P10-15", "s", "linux", "bpf_cgroup_acquire", ["bpf/kfuncs.md"], 1, None),
    ("P10-16", "g", "man8", "const volatile", ["bpftool-gen"], 1, None),
    # P11 BCC
    ("P11-02", "g", "bcc", "attach_kprobe", ["bcc/v0.37.0/docs/reference_guide.md"], 2, None),
    ("P11-03", "g", "bcc", "BPF_PERF_OUTPUT", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-04", "g", "bcc", "perf_buffer_poll", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-05", "g", "bcc", "open_perf_buffer", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-06", "g", "bcc", "attach_uretprobe", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-07", "g", "bcc", "trace_print", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-08", "g", "bcc", "BPF_HISTOGRAM", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-09", "g", "bcc", "print_log2_hist", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-10", "g", "bcc", "USDT(", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-11", "f", "bcc", "tutorial_bcc_python", ["tutorial_bcc_python_developer.md"], 1, None),
    ("P11-13", "g", "bcc", "kprobe__", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-14", "g", "bcc", "BPF_RINGBUF_OUTPUT", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    ("P11-15", "g", "bcc", "get_syscall_fnname", ["bcc/v0.37.0/docs/reference_guide.md"], 1, None),
    # P12 bpftrace
    ("P12-02", "g", "bpftrace", "kprobe:", [BT + "docs/language.md"], 1, None),
    ("P12-03", "g", "bpftrace", "tracepoint:syscalls:sys_enter_openat", [BT + "docs/tutorial_one_liners.md"], 1, None),
    ("P12-04", "g", "bpftrace", "@[comm] = count()", [BT + "docs/tutorial_one_liners.md"], 2, None),
    ("P12-05", "g", "bpftrace", "hist(", [BT + "docs/stdlib.md"], 2, None),
    ("P12-06", "g", "bpftrace", "nsecs", [BT + "docs/stdlib.md"], 1, None),
    ("P12-07", "g", "bpftrace", "interval:s:", [BT + "docs/language.md"], 1, None),
    ("P12-08", "g", "bpftrace", "printf(", [BT + "docs/stdlib.md"], 1, None),
    ("P12-09", "g", "bpftrace", "BEGIN", [BT + "docs/language.md", BT + "docs/stdlib.md"], 1, None),
    ("P12-10", "g", "bpftrace", "--dry-run", [BT + "man/adoc/bpftrace.adoc"], 1, None),
    ("P12-11", "g", "bpftrace", "ustack", [BT + "docs/stdlib.md"], 1, None),
    ("P12-12", "g", "bpftrace", "str(", [BT + "docs/stdlib.md"], 3, None),
    ("P12-14", "g", "bpftrace", "usdt:", [BT + "docs/language.md"], 1, None),
    ("P12-15", "g", "bpftrace", "fentry:", [BT + "docs/language.md"], 1, None),
    ("P12-16", "g", "bpftrace", "args.filename", [BT + "docs/tutorial_one_liners.md"], 1, None),
    ("P12-17", "g", "bpftrace", "kretprobe", [BT + "docs/language.md"], 1, None),
    # P13 Aya
    ("P13-02", "g", "aya", "#[xdp]", ["aya/master/src/book/programs/xdp.md"], 1, None),
    ("P13-03", "g", "aya", "Ebpf::load", ["aya/master/src/book/"], 1, None),
    ("P13-04", "g", "aya", "aya_ebpf", ["aya/master/src/book/programs/xdp.md"], 1, None),
    ("P13-06", "g", "aya", "program_mut", ["aya/master/src/book/"], 1, None),
    ("P13-07", "g", "aya", "XdpContext", ["aya/master/src/book/"], 1, None),
    ("P13-08", "g", "aya", "HashMap", ["aya/master/src/book/"], 1, None),
    ("P13-09", "g", "aya", "bpf-linker", ["aya/master/src/book/start/development.md"], 3, None),
    ("P13-10", "g", "aya", "EbpfLogger", ["aya/master/src/book/"], 1, None),
    ("P13-11", "g", "aya", "#[map]", ["aya/master/src/book/programs/xdp.md"], 1, None),
    ("P13-15", "s", "aya-api", "XdpMode", ["XdpMode"], 1, None),
    ("P13-17", "s", "aya-api", "EbpfLoader", ["EbpfLoader"], 1, None),
]

# Negative lookups: (name, set, query, why) - each must give the single "No match" row
R2_NEG = [
    ("libbpf", "libbpf", "bpf_frobnicate_xyzzy", "made-up name, libbpf scope"),
    ("aya", "aya", "bpf_frobnicate_xyzzy", "made-up name, aya scope"),
    ("bpftrace", "bpftrace", "bpf_frobnicate_xyzzy", "made-up name, bpftrace scope"),
    ("cilium", "cilium", "bpf_frobnicate_xyzzy", "made-up name, cilium scope"),
    ("all", "", "bpf_frobnicate_xyzzy", "made-up name, everything"),
]


class Round2Lookups(unittest.TestCase):
    """Round 2: the lookups the 13 BPF projects made in the real pickers, replayed
    through the pickers' own code paths (see R2)."""


for _row in R2:
    setattr(Round2Lookups, "test_%s_%s" % (_row[0].replace("-", "_"), "".join(c if c.isalnum() else "_" for c in _row[3])[:36]),
            _make_r2(*_row))


class Round2Negative(unittest.TestCase):
    """Made-up names give exactly the one "No match" row in every BPF scope; no scope leaks."""

    def test_made_up_name_gives_no_match_row(self):
        if not have_set("ebpf"):
            self.skipTest("BPF sets not downloaded")
        for name, set_, q, why in R2_NEG:
            with self.subTest(scope=name):
                rows = r2_pipe(q, set_)
                self.assertEqual(1, len(rows), "%s: %s" % (why, rows[:3]))
                self.assertTrue(rows[0][0].startswith("No match for"), rows[0][0])
                self.assertEqual("", rows[0][1], "the no-match row must not open a file")

    def test_bpf_scopes_resolve_to_their_own_sets(self):
        sc = r2data()["scopes"]
        self.assertTrue(all("/ebpf/" in d for d in sc.get("ebpf") or []), sc.get("ebpf"))
        self.assertTrue(all("/libbpf/" in d for d in sc.get("libbpf") or []), sc.get("libbpf"))
        self.assertEqual(["fly:Aya-API"], sc.get("aya-api"))

    @unittest.expectedFailure
    def test_docsgrep_bpf_means_the_bpf_sets(self):
        """`:DocsGrep bpf` resolves to bpftrace alone (a prefix alias), so a BPF
        developer typing it for "the BPF docs" never sees ebpf/libbpf/kernel bpf/.
        Owner: search (M._set_scopes / _SCOPE_ALIAS)."""
        sc = r2data()["scopes"].get("bpf") or []
        self.assertTrue(any("/ebpf/" in d for d in sc), sc)

    @unittest.expectedFailure
    def test_docssymbol_aya_lists_the_aya_api(self):
        """`:DocsSymbol aya` says "no symbol index for aya" although the Aya API
        set (aya-api, 255 items) has one: the menu key should reach it.
        Owner: search (M.symbols set resolution)."""
        self.assertIn("aya", r2data()["sym"])
        self.assertTrue(r2data()["sym"]["aya"]["rows"])


# The CO-RE ring-buffer tracer of project P1, as built in the simulation (every
# API traced to a :Docs page, see the report). Compiled here against the
# kernel's own BTF (bpftool btf dump) and libbpf v1.8.0's headers from the
# :Docs library, then checked with llvm-objdump / bpftool gen skeleton.
CORE_RINGBUF_BPF = r'''
#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
#include <bpf/bpf_core_read.h>
char LICENSE[] SEC("license") = "GPL";
struct event { int pid, ppid; char comm[16]; char filename[128]; };
const volatile unsigned int targ_uid = (unsigned int)-1;
unsigned long long events_dropped;
struct {
	__uint(type, BPF_MAP_TYPE_RINGBUF);
	__uint(max_entries, 256 * 1024);
} rb SEC(".maps");
SEC("tp_btf/sched_process_exec")
int BPF_PROG(handle_exec, struct task_struct *p, pid_t old_pid, struct linux_binprm *bprm)
{
	unsigned int uid = (unsigned int)bpf_get_current_uid_gid();
	struct event *e;
	if (targ_uid != (unsigned int)-1 && uid != targ_uid)
		return 0;
	e = bpf_ringbuf_reserve(&rb, sizeof(*e), 0);
	if (!e) { __sync_fetch_and_add(&events_dropped, 1); return 0; }
	e->pid = bpf_get_current_pid_tgid() >> 32;
	e->ppid = BPF_CORE_READ(p, real_parent, tgid);
	bpf_get_current_comm(&e->comm, sizeof(e->comm));
	bpf_probe_read_kernel_str(&e->filename, sizeof(e->filename), BPF_CORE_READ(bprm, filename));
	bpf_ringbuf_submit(e, 0);
	return 0;
}
'''

# P2's XDP firewall core: bounds checks, LPM trie blocklist, XSKMAP redirect.
XDP_FW_BPF = r'''
#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_endian.h>
char LICENSE[] SEC("license") = "GPL";
struct lpm_v4_key { __u32 prefixlen; __u32 addr; };
struct {
	__uint(type, BPF_MAP_TYPE_LPM_TRIE);
	__type(key, struct lpm_v4_key);
	__type(value, __u8);
	__uint(map_flags, BPF_F_NO_PREALLOC);
	__uint(max_entries, 1024);
} blocklist SEC(".maps");
struct { __uint(type, BPF_MAP_TYPE_XSKMAP); __type(key, __u32); __type(value, __u32); __uint(max_entries, 64); } xsks SEC(".maps");
SEC("xdp")
int xdp_firewall(struct xdp_md *ctx)
{
	void *data = (void *)(long)ctx->data, *data_end = (void *)(long)ctx->data_end;
	struct ethhdr *eth = data;
	struct iphdr *ip = (void *)(eth + 1);
	struct lpm_v4_key key = { 32, 0 };
	if ((void *)(ip + 1) > data_end || eth->h_proto != bpf_htons(0x0800))
		return XDP_PASS;
	key.addr = ip->saddr;
	if (bpf_map_lookup_elem(&blocklist, &key))
		return XDP_DROP;
	return bpf_redirect_map(&xsks, ctx->rx_queue_index, XDP_PASS);
}
'''

# struct filename's members sit in a tagged anonymous struct on 7.x kernels
# (`struct __filename_head;` inside it): vmlinux.h only exposes them to C with
# -fms-extensions. No :Docs page (and no upstream doc) says so.
FILENAME_BPF = r'''
#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
char LICENSE[] SEC("license") = "GPL";
SEC("fentry/do_unlinkat")
int BPF_PROG(unlink_fentry, int dfd, struct filename *name)
{
	bpf_printk("%s", name->name);
	return 0;
}
'''


class Round2Artefacts(unittest.TestCase):
    """The BPF objects built during the simulation compile and are well formed
    (no root: nothing is loaded)."""

    @classmethod
    def setUpClass(cls):
        need = [shutil.which(t) for t in ("clang", "bpftool", "llvm-objdump")]
        if not all(need) or not os.path.exists("/sys/kernel/btf/vmlinux"):
            raise unittest.SkipTest("clang / bpftool / llvm-objdump / kernel BTF missing")
        cls.libbpf_src = os.path.join(DATA, "libbpf", "v1.8.0", "src")
        if not os.path.isfile(os.path.join(cls.libbpf_src, "bpf_helpers.h")):
            raise unittest.SkipTest("libbpf v1.8.0 source headers not in the :Docs library")
        cls.tmp = tempfile.mkdtemp(prefix="bpf_tasksim_")
        inc = os.path.join(cls.tmp, "inc", "bpf")
        os.makedirs(inc)
        for h in ("bpf_helpers.h", "bpf_helper_defs.h", "bpf_core_read.h", "bpf_tracing.h", "bpf_endian.h"):
            shutil.copy(os.path.join(cls.libbpf_src, h), inc)
        with open(os.path.join(cls.tmp, "inc", "vmlinux.h"), "w") as fh:
            subprocess.run(["bpftool", "btf", "dump", "file", "/sys/kernel/btf/vmlinux", "format", "c"],
                           stdout=fh, check=True, timeout=600)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(getattr(cls, "tmp", "/nonexistent"), ignore_errors=True)

    def build(self, name, src, extra=()):
        c = os.path.join(self.tmp, name + ".bpf.c")
        o = os.path.join(self.tmp, name + ".bpf.o")
        with open(c, "w") as fh:
            fh.write(src)
        p = subprocess.run(["clang", "-target", "bpf", "-g", "-O2", "-D__TARGET_ARCH_x86", "-I" + os.path.join(self.tmp, "inc")]
                           + list(extra) + ["-c", c, "-o", o], capture_output=True, text=True, timeout=600)
        return p, o

    def sections(self, o):
        p = subprocess.run(["llvm-objdump", "-h", o], capture_output=True, text=True, timeout=120)
        return {ln.split()[1] for ln in p.stdout.splitlines() if ln.strip()[:1].isdigit() and len(ln.split()) > 1}

    def test_core_ringbuf_tracer_builds_with_skeleton(self):
        p, o = self.build("execsnoop", CORE_RINGBUF_BPF, ["-fms-extensions", "-Wno-microsoft-anon-tag"])
        self.assertEqual(0, p.returncode, p.stderr[-2000:])
        secs = self.sections(o)
        for s in ("tp_btf/sched_process_exec", ".maps", ".rodata", ".bss", ".BTF", ".BTF.ext"):
            self.assertIn(s, secs)
        sk = subprocess.run(["bpftool", "gen", "skeleton", o], capture_output=True, text=True, timeout=300)
        self.assertEqual(0, sk.returncode, sk.stderr[-1000:])
        for want in ("struct execsnoop_bpf {", "execsnoop_bpf__open_and_load", "unsigned int targ_uid;",
                     "unsigned long long events_dropped;", "struct bpf_map *rb;"):
            self.assertIn(want, sk.stdout)

    def test_xdp_firewall_builds(self):
        p, o = self.build("xdp_fw", XDP_FW_BPF, ["-fms-extensions", "-Wno-microsoft-anon-tag"])
        self.assertEqual(0, p.returncode, p.stderr[-2000:])
        self.assertTrue({"xdp", ".maps"} <= self.sections(o))
        btf = subprocess.run(["bpftool", "btf", "dump", "file", o], capture_output=True, text=True, timeout=120).stdout
        self.assertIn("FUNC 'xdp_firewall'", btf)
        self.assertIn("VAR 'blocklist'", btf)

    def test_libbpf_loader_links_against_system_libbpf(self):
        """P1's generic loader (bpf_object__open_file -> bpf_object__load ->
        bpf_program__attach -> ring_buffer__new/poll) links with libbpf-dev."""
        pc = subprocess.run(["pkg-config", "--cflags", "--libs", "libbpf"], capture_output=True, text=True)
        if pc.returncode != 0 or not shutil.which("cc"):
            self.skipTest("libbpf-dev (pkg-config libbpf) or cc missing")
        c = os.path.join(self.tmp, "loader.c")
        with open(c, "w") as fh:
            fh.write(r'''#include <stdio.h>
#include <bpf/libbpf.h>
static int cb(void *ctx, void *d, size_t n) { (void)ctx; (void)d; return (int)n; }
int main(int argc, char **argv) {
	LIBBPF_OPTS(bpf_object_open_opts, oo, .kernel_log_level = 1);
	struct bpf_object *obj = bpf_object__open_file(argc > 1 ? argv[1] : "x.bpf.o", &oo);
	if (!obj || bpf_object__load(obj)) return 1;
	struct bpf_link *l = bpf_program__attach(bpf_object__find_program_by_name(obj, "handle_exec"));
	struct ring_buffer *rb = ring_buffer__new(bpf_map__fd(bpf_object__find_map_by_name(obj, "rb")), cb, NULL, NULL);
	ring_buffer__poll(rb, 100);
	ring_buffer__free(rb); bpf_link__destroy(l); bpf_object__close(obj);
	return 0;
}
''')
        p = subprocess.run(["cc", "-O2", "-Wall", c, "-o", os.path.join(self.tmp, "loader")] + pc.stdout.split(),
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(0, p.returncode, p.stderr[-1500:])

    def test_vmlinux_h_needs_ms_extensions_on_this_kernel(self):
        """Without -fms-extensions, struct filename has no `name` (the 7.x
        kernels' tagged anonymous member); with it, the program builds."""
        with open(os.path.join(self.tmp, "inc", "vmlinux.h"), errors="replace") as fh:
            if "struct __filename_head;" not in fh.read():
                self.skipTest("this kernel's struct filename has no tagged anonymous member")
        p, _o = self.build("fname_plain", FILENAME_BPF)
        self.assertNotEqual(0, p.returncode)
        self.assertIn("no member named 'name'", p.stderr)
        p, _o = self.build("fname_ms", FILENAME_BPF, ["-fms-extensions", "-Wno-microsoft-anon-tag"])
        self.assertEqual(0, p.returncode, p.stderr[-1500:])


if __name__ == "__main__":
    unittest.main()
