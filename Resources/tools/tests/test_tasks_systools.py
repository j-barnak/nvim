"""System tools, man pages and operations, as lookups in :Docs (task simulation).

A systems developer's real lookups (syscalls and their flags/errors, man 7
overviews, glibc functions, bash, make, gdb/lldb, valgrind, systemd units,
docker/podman, ansible, ns-3, syzkaller, perf, the build-your-own books),
checked through the SAME code paths the pickers use:

  grep   :DocsGrep <set> <query>  require("config.docs")._grep_cmd(q, _set_scope(set))
                                  run as is (literal mode; set "" = :DocsGrep!).
                                  A big web set (glibc: 775 pages > the 300-file
                                  cap) greps the whole .webcache and the picker
                                  drops other sets' pages by sha: done here too.
  file   :DocsFile (no doc open)  _file_entries(nil) + fzf --filter --scheme=path
  menu   :Docs root / man 1-8 / glibc versions: the rows the real picker shows
         (fzf_exec recorded), filtered like fzf-lua filters them
         (fzf_exec's default --scheme=path)
  sym    :DocsSymbol (all)        the built sites' symbols.tsv rows
  live   the real pickers in tmux: results shown at all, the right row, Enter
         opens the right page, and the time to the first result

Man pages are rendered on first open and only then is their TEXT searchable
(their name + one-line description is, from the apropos index). The man pages
the grep lookups need are rendered first, the way the owner would have opened
them (M._fly_open of the picker's own row).

Assertions: presence (must pass); rank within N (plain when already met,
expectedFailure with the reason when buried); gaps (asserted absent so the
report stays true; move them to the presence tables when filled); negative
cases (nothing found, scope respected, odd input safe); speed (live).

The real library is used; a test is skipped when its set is not downloaded.
Run:  python3 -m unittest Resources/tools/tests/test_tasks_systools.py -v
      DOCS_NO_TMUX=1 skips the live-picker tests.
"""
import glob
import hashlib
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
FZF = shutil.which("fzf")
GDBM = os.path.join(DATA, "std", "gdb-manual")

# ── man pages the grep lookups read (section, name): rendered in setUp ──────
MAN_PAGES = [
    (2, "epoll_ctl"), (2, "epoll_wait"), (7, "epoll"), (2, "io_uring_setup"), (2, "io_uring_enter"),
    (2, "io_uring_register"), (7, "io_uring"), (2, "clone"), (7, "namespaces"), (7, "user_namespaces"),
    (7, "cgroups"), (7, "capabilities"), (2, "mmap"), (2, "madvise"), (7, "signal"), (2, "sigaction"),
    (7, "signal-safety"), (7, "socket"), (7, "tcp"), (5, "systemd.service"), (5, "systemd.exec"),
    (5, "systemd.timer"), (1, "bash"), (3, "getaddrinfo"), (2, "perf_event_open"), (2, "userfaultfd"),
    (3, "pthread_attr_setstacksize"),
]

# ── the lookups ─────────────────────────────────────────────────────────────
# (task, set, query, expected label fragment(s), N, ranked_now)
#   labels: "M:<title>" a rendered man page, "I:<text>" a man index row
#   (name + description, opens the page), "W:<title>" a frozen web page by
#   its index.tsv title, else a path fragment under the data dir.
#   N = the answer should be within the first N FILES; ranked_now True = met
#   today (regression), False = buried (expectedFailure), None = presence only.
GREP = [
    # T1 epoll server: flags, errors, socket options
    ("T1", "", "EPOLLEXCLUSIVE", ["M:epoll_ctl(2)"], 3, None),
    ("T1", "", "EPOLLET", ["M:epoll(7)", "M:epoll_ctl(2)"], 3, None),
    ("T1", "", "SO_REUSEPORT", ["M:socket(7)"], 3, None),
    ("T1", "", "TCP_NODELAY", ["M:tcp(7)"], 3, None),
    ("T1", "glibc", "Waiting for Input or Output", ["W:13.9 Waiting for Input or Output"], 1, True),  # ranked picker: passes 2026-11-30
    # T2 io_uring
    ("T2", "", "IORING_SETUP_SQPOLL", ["M:io_uring_setup(2)"], 3, None),
    ("T2", "", "IORING_ENTER_GETEVENTS", ["M:io_uring_enter(2)"], 3, None),
    ("T2", "", "IORING_REGISTER_BUFFERS", ["M:io_uring_register(2)"], 3, None),
    ("T2", "", "io_uring_queue_init", ["I:io_uring_queue_init(3)"], 1, None),
    # T3 container sandbox (namespaces, cgroups, capabilities, the docker book)
    ("T3", "", "CLONE_NEWPID", ["M:clone(2)", "M:namespaces(7)"], 5, None),
    ("T3", "", "cgroup.subtree_control", ["M:cgroups(7)"], 3, None),
    ("T3", "", "CAP_SYS_ADMIN", ["M:capabilities(7)"], 5, True),  # ranked picker: passes 2026-11-30
    ("T3", "", "uid_map", ["M:user_namespaces(7)"], 3, None),
    ("T3", "build-your-own-docker", "chroot", ["build-your-own-docker"], 1, None),
    ("T3", "systemd", "Container Interface", ["W:Container Interface"], 1, None),
    # T4 memory
    ("T4", "", "MAP_FIXED_NOREPLACE", ["M:mmap(2)"], 3, None),
    ("T4", "", "MADV_DONTNEED", ["M:madvise(2)"], 3, None),
    ("T4", "", "UFFDIO_REGISTER", ["M:userfaultfd(2)"], 3, None),
    ("T4", "glibc", "M_MMAP_THRESHOLD", ["W:Malloc Tunable Parameters"], 3, None),
    # T5 signals
    ("T5", "", "SA_RESTART", ["M:sigaction(2)", "M:signal(7)"], 3, None),
    ("T5", "", "async-signal-safe", ["M:signal-safety(7)"], 3, None),
    ("T5", "", "Interruption of system calls and library functions by signal handlers", ["M:signal(7)"], 1, None),
    ("T5", "glibc", "SA_RESTART", ["W:25.3.5 Flags for sigaction"], 3, None),
    ("T5", "bashguide", "trap", ["W:"], 1, None),
    # T6 bash
    ("T6", "bashguide", "${parameter%%pattern}", ["W:Parameters"], 1, True),
    ("T6", "bashguide", "declare -A", ["W:Arrays"], 3, None),
    ("T6", "abs", "Manipulating Strings", ["W:10.1. Manipulating Strings", "W:Manipulating Strings"], 3, None),
    ("T6", "", "BASH_REMATCH", ["M:bash(1)"], 3, None),
    ("T6", "", "globstar", ["M:bash(1)"], 3, None),
    ("T6", "", "Parameter Expansion", ["M:bash(1)"], 3, None),
    # T7 make
    ("T7", "makefile-tutorial", "%.o: %.c", ["W:Fancy Rules"], 1, True),
    ("T7", "makefile-tutorial", "$@", ["W:Automatic Variables and Wildcards"], 3, None),
    ("T7", "", "order-only prerequisites", ["M:GNU Make manual"], 3, None),
    ("T7", "", "Static Pattern Rules", ["M:GNU Make manual"], 3, None),
    ("T7", "makefile-tutorial", ".PHONY", ["W:"], 1, None),
    # T8 gdb (the manual is reached through its own scope; see GREP_ABSENT for :DocsGrep!)
    # (2026-12-01: the GDB manual is the frozen per-release set gdb-manual-<ver>
    # (one page per node) and the Python API gdb-python-<ver>; std/gdb-manual's
    # chapter files are gone: the same sections, named by their node)
    ("T8", "", "reverse-step", ["W:Reverse Execution"], 5, None),
    ("T8", "", "catch syscall", ["W:Set Catchpoints"], 5, None),
    ("T8", "gdb", "reverse-step", ["W:Reverse Execution"], 3, None),
    ("T8", "gdb", "record full", ["W:Process Record and Replay"], 3, True),
    ("T8", "gdb", "gdb.Breakpoint", ["W:Breakpoints In Python"], 3, True),
    ("T8", "gdb", "catch syscall", ["W:Set Catchpoints"], 3, None),
    ("T8", "gdb", "tbreak", ["W:Set Breaks"], 3, None),
    # T10 valgrind
    ("T10", "valgrind", "--gen-suppressions", ["W:Using and understanding the Valgrind core"], 3, True),
    ("T10", "valgrind", "definitely lost", ["W:Memcheck: a memory error detector"], 3, None),
    ("T10", "valgrind", "VALGRIND_MAKE_MEM_DEFINED", ["W:Memcheck: a memory error detector"], 1, True),
    ("T10", "valgrind", "ms_print", ["W:Massif: a heap profiler"], 3, None),
    ("T10", "valgrind", "Possible data race", ["W:Helgrind: a thread error detector"], 1, True),
    ("T10", "valgrind", "still reachable", ["W:5.2. With Memcheck"], 3, None),
    # T11 systemd units
    ("T11", "", "ProtectSystem=", ["M:systemd.exec(5)"], 3, None),
    ("T11", "", "NoNewPrivileges=", ["M:systemd.exec(5)"], 3, None),
    ("T11", "", "RestartSec=", ["M:systemd.service(5)"], 3, None),
    ("T11", "", "OnCalendar=", ["M:systemd.timer(5)"], 3, None),
    # (systemd.special(7), in the set since 2026-11-30, is the page that defines the unit)
    ("T11", "systemd", "network-online.target", ["W:Running Services After the Network Is Up",
                                                  "W:systemd.special(7)"], 1, True),
    ("T11", "systemd", "PrivateTmp", ["W:#12: Securing Your Services"], 3, None),
    # T12 docker
    ("T12", "docker", "--mount=type=cache", ["W:Dockerfile reference"], 1, True),
    ("T12", "docker", "multi-stage", ["W:Building best practices", "W:Dockerfile reference"], 1, None),
    ("T12", "docker", "HEALTHCHECK", ["W:Dockerfile reference"], 1, True),
    ("T12", "docker", "COPY --link", ["W:Dockerfile reference"], 1, True),
    ("T12", "docker", "ENTRYPOINT", ["W:Dockerfile reference"], 1, True),  # ranked picker: passes 2026-11-30
    # T13 podman rootless + quadlet
    ("T13", "podman", "PublishPort=", ["W:podman-systemd.unit(5)"], 3, None),
    ("T13", "podman", "[Container]", ["W:podman-systemd.unit(5)"], 1, True),  # ranked picker: passes 2026-11-30
    ("T13", "podman", "subuid", ["W:Basic Setup and Use of Podman in a Rootless environment"], 3, None),
    ("T13", "podman", "AutoUpdate=registry", ["W:podman-systemd.unit(5)", "W:podman auto-update"], 3, True),
    # T14 ansible (guides at stable-2.19)
    ("T14", "ansible", "become_user", ["ansible/stable-2.19/docs/docsite/rst/playbook_guide/playbooks_privilege_escalation.rst"], 3, None),
    ("T14", "ansible", "loop_control", ["ansible/stable-2.19/docs/docsite/rst/playbook_guide/playbooks_loops.rst"], 3, None),
    # T15 ns-3
    ("T15", "ns3", "UdpEchoServerHelper", ["ns3/ns-3.48/doc/tutorial"], 3, True),
    ("T15", "ns3", "NS_LOG_COMPONENT_DEFINE", ["ns3/ns-3.48/doc/"], 3, None),
    ("T15", "ns3", "first.cc", ["ns3/ns-3.48/doc/tutorial"], 1, None),
    ("T15", "ns3", "PointToPointHelper", ["ns3/ns-3.48/doc/tutorial"], 3, None),
    ("T15", "ns3", "InternetStackHelper", ["ns3/ns-3.48/doc/tutorial"], 3, None),
    # T16 syzkaller / syzlang
    ("T16", "syzkaller", "resource fd", ["syzkaller/master/docs/syscall_descriptions_syntax.md"], 1, True),
    ("T16", "syzkaller", "len[", ["syzkaller/master/docs/syscall_descriptions_syntax.md"], 3, True),
    ("T16", "syzkaller", "syz-extract", ["syzkaller/master/docs/syscall_descriptions"], 3, None),
    ("T16", "syzkaller", "pseudo-syscalls", ["syzkaller/master/docs/pseudo_syscalls.md"], 3, None),
    ("T16", "syzkaller-articles", "driver", ["W:Driver Fuzzing", "W:Driver fuzzing"], 3, None),
    # T17 glibc as a user of its functions
    ("T17", "glibc", "pthread_getattr_default_np", ["W:36 Threads / 36.2 POSIX Threads / 36.2.9"], 1, None),
    ("T17", "glibc", "glibc.malloc.tcache_count", ["W:39 Tunables"], 3, None),
    ("T17", "glibc", "dl_iterate_phdr", ["W:37 Dynamic Linker"], 3, None),
    ("T17", "glibc", "strerror_r", ["W:Error Messages"], 3, None),
    ("T17", "glibc", "backtrace_symbols", ["W:Backtraces"], 3, None),
    ("T17", "", "AI_PASSIVE", ["M:getaddrinfo(3)"], 3, None),
    # T18 perf
    ("T18", "perf-wiki", "perf stat -e", ["W:Tutorial / perf stat"], 3, True),
    ("T18", "perf-ninja", "false sharing", ["W:"], 1, None),
    ("T18", "perf-ninja", "Top-Down", ["W:"], 1, None),
    ("T18", "", "PERF_TYPE_HARDWARE", ["M:perf_event_open(2)"], 3, None),
    # T19 build-your-own books
    ("T19", "build-your-own-git", "zlib", ["build-your-own-git"], 1, None),
    ("T19", "build-your-own-git", "tree object", ["build-your-own-git"], 1, None),
    ("T19", "build-your-own-sqlite", "varint", ["build-your-own-sqlite"], 1, True),
    ("T19", "build-your-own-sqlite", "page header", ["build-your-own-sqlite"], 1, None),
]

# Not found today (gap or bug): (task, set, query, expected-but-missing frags, why).
# Asserted absent so the report stays true; when one starts passing, move it to GREP.
GREP_ABSENT = [
    # (2026-11-30: the lldb docs are downloaded now: "GDB to LLDB command map", SBDebugger found)
    # (2026-11-30: bash(1) phrase found now: the man pages are pre-rendered unhyphenated)
    ("T11", "systemd", "Restart=on-abnormal", ["W:"],
     "systemd.io has no unit-directive reference (systemd.service(5) etc.); only the man pages do"),
    ("T12", "docker", "depends_on", ["W:Compose file reference"],
     "the frozen Compose file reference is the landing page only; services/networks/volumes subpages missing"),
    ("T12", "docker", "docker network create", ["W:Dockerfile reference", "W:Building best practices"],
     "no Docker networking / CLI reference pages in the frozen docker set (9 pages)"),
    ("T14", "ansible-collections", "ansible.builtin.copy", ["W:ansible.builtin.copy module"],
     "collections reference is fetched per page on open: its 11891-row index is not searched"),
    ("T17", "glibc", "getaddrinfo (", ["W:"],
     "the glibc manual only mentions getaddrinfo once (Host Names); it has no entry for it (man 3 does)"),
    ("T17", "glibc", "pthread_attr_setstacksize", ["W:36 Threads"],
     "the glibc manual does not document pthread_attr_* (man 3 does)"),
    ("T18", "perf-wiki", "--call-graph dwarf", ["W:"], "perf-wiki pages do not mention --call-graph dwarf (perf-record(1) does)"),
]

# :DocsFile (no doc open): (typed, wanted row fragment, N, ranked_now)
FILE = [
    # (typed, alternatives: each a list of fragments the wanted row contains, N, ranked_now)
    # A man page row (2026-11-30, later): "name(N) — desc  [man system] name.N"
    # (was "name(N) - desc  [man N]" / "name.N.txt  [man system] manN/name.N.txt").
    ("epoll_wait", [["epoll_wait(2) — ", "[man system]"], ["[man system] epoll_wait.2"]], 3, True),
    ("io_uring_enter", [["io_uring_enter(2) — ", "[man system]"], ["[man system] io_uring_enter.2"]], 3, True),
    ("clone3", [["clone3(2)"], ["[man system] clone3.2"]], 3, True),
    ("user_namespaces", [["user_namespaces(7) — ", "[man system]"], ["[man system] user_namespaces.7"]], 1, True),
    # (the systemd set's own copy of the page counts too)
    ("systemd.exec", [["systemd.exec(5) — ", "[man system]"], ["[man system] systemd.exec.5"],
                      ["systemd.exec(5) — ", "[systemd]"]], 1, True),
    ("pthread_attr_setstacksize", [["pthread_attr_setstacksize(3)"], ["[man system] pthread_attr_setstacksize.3"]], 1, True),
    ("Running programs backward", [["008 Running programs backward", "[std gdb-manual]"]], 1, True),
    ("Securing Your Services", [["#12: Securing Your Services"]], 1, True),
    ("Memcheck", [["Memcheck: a memory error detector", "[valgrind-manual]"]], 3, True),
    ("Automatic Variables", [["Automatic Variables and Wildcards"]], 1, True),
    ("Process isolation", [["build-your-own-docker"]], 1, True),
    ("Tunables", [["39 Tunables", "[glibc]"]], 3, True),
    ("syscall_descriptions_syntax", [["syzkaller"]], 1, True),
    ("bash", [["bash(1) — ", "[man system]"], ["[man system] bash.1"]], 1, True),
    # (Debian installs the page as lldb-23.1, listed "lldb-23(1) ... (also lldb)": the same page)
    ("lldb", [["lldb(1) — ", "[man system]"], ["[man system] lldb.1"], ["(also lldb)", "[man system]"]], 3, True),
    # podman quadlet / quadlet rm / list / print / install come first: row 6
    ("quadlet", [["podman-systemd.unit(5)", "[podman]"]], 3, False),
    # the GNU Make manual row is one of ~80000 fuzzy 'make' matches
    ("make", [["GNU Make manual", "[GNU Make]"]], 5, False),
]
# Pages that exist in the library but are not listed by :DocsFile (gaps).
FILE_ABSENT = [
    # (2026-11-30: ansible.builtin.copy is listed now)
    ("PointToPointHelper", "ns-3 API classes index (4040 rows) is not in :DocsFile"),
]

# Menu pickers: (prompt, typed, wanted row prefix, N, ranked_now)
MENU = [
    # (2026-11-30: the man sections are ONE root row, "Man pages (sections
    # 1-8)", opening the "man> " menu; :Docs man2 etc. still open a section.)
    # What is typed at the root must still lead there - that row first - and
    # the section is then first in "man> ".
    ("Docs> ", "man2", "Man pages (sections 1-8)", 1, True),
    ("Docs> ", "syscall", "Man pages (sections 1-8)", 1, True),
    ("Docs> ", "man 3", "Man pages (sections 1-8)", 1, True),
    ("Docs> ", "man 5", "Man pages (sections 1-8)", 1, True),
    ("Docs> ", "man 8", "Man pages (sections 1-8)", 1, True),
    ("man> ", "man2", "System calls (man 2)", 1, True),
    ("man> ", "syscall", "System calls (man 2)", 1, True),
    ("man> ", "man 3", "Library functions (man 3)", 1, True),
    ("man> ", "man 5", "File formats (man 5)", 1, True),
    ("man> ", "man 8", "System administration (man 8)", 1, True),
    ("man> ", "man 7", "Miscellaneous (man 7)", 1, True),
    ("Docs> ", "bash", "Bash (man bash)", 1, True),
    ("Docs> ", "make", "GNU Make manual", 1, True),
    ("Docs> ", "gdb", "GDB (manual", 1, True),
    ("Docs> ", "lldb", "lldb", 1, True),
    ("Docs> ", "valgrind", "Valgrind", 1, True),
    ("Docs> ", "systemd", "systemd (", 1, True),
    ("Docs> ", "docker", "Docker (", 1, True),
    ("Docs> ", "podman", "Podman (", 1, True),
    ("Docs> ", "ansible", "Ansible (", 1, True),
    ("Docs> ", "ns-3", "ns-3", 1, True),
    ("Docs> ", "glibc", "glibc (", 1, True),
    ("Docs> ", "syzkaller", "syzkaller", 1, True),
    ("Docs> ", "list", "List all sources", 1, True),
    ("Docs> ", "update", "Update all cached docs", 1, True),
    ("Docs> ", "man 7", "Man pages (sections 1-8)", 1, True),
    # root names carry no keywords: no row matches at all
    ("Docs> ", "makefile", "GNU Make manual", 1, False),
    ("Docs> ", "memcheck", "Valgrind", 1, True),
    ("Docs> ", "debugger", "GDB (manual", 1, True),
    ("Docs> ", "container", "Docker (", 1, True),  # (root key words since 2026-11-30)
    # man sections: an exact page name should be row 1
    # (2026-11-30: section rows are "name(N)<pad>description<TAB>hidden fields")
    ("man 2> ", "epoll_wait", "epoll_wait(2)", 1, True),
    ("man 2> ", "io_uring_setup", "io_uring_setup(2)", 1, True),
    ("man 2> ", "clone3", "clone3(2)", 1, True),
    ("man 2> ", "perf_event_open", "perf_event_open(2)", 1, True),
    ("man 2> ", "ptrace", "ptrace(2)", 1, True),
    ("man 2> ", "mmap", "mmap(2)", 1, True),
    ("man 2> ", "socket", "socket(2)", 1, True),
    ("man 2> ", "clone", "clone(2)", 1, True),
    ("man 2> ", "seccomp", "seccomp(2)", 1, True),
    ("man 3> ", "getaddrinfo", "getaddrinfo(3)", 1, True),
    ("man 3> ", "pthread_attr_setstacksize", "pthread_attr_setstacksize(3)", 1, True),
    ("man 3> ", "malloc", "malloc(3)", 1, True),
    ("man 3> ", "exit", "exit(3)", 1, True),
    ("man 7> ", "signal", "signal(7)", 1, True),
    ("man 7> ", "cgroups", "cgroups(7)", 1, True),
    ("man 7> ", "capabilities", "capabilities(7)", 1, True),
    ("man 7> ", "namespaces", "namespaces(7)", 1, True),
    ("man 7> ", "user_namespaces", "user_namespaces(7)", 1, True),
    ("man 7> ", "io_uring", "io_uring(7)", 1, True),
    ("man 7> ", "ip", "ip(7)", 1, True),
    ("man 5> ", "systemd.exec", "systemd.exec(5)", 1, True),
    ("man 5> ", "systemd.service", "systemd.service(5)", 1, True),
    ("man 5> ", "proc", "proc(5)", 3, True),
    ("man 1> ", "gdb", "gdb(1)", 1, True),
    ("man 1> ", "journalctl", "journalctl(1)", 1, True),
    ("man 1> ", "make", "make(1)", 1, True),
    ("man 1> ", "valgrind", "valgrind(1)", 1, True),
    ("man 1> ", "perf", "perf(1)", 3, True),
    ("man 1> ", "git", "git(1)", 3, True),
    ("man 1> ", "ls", "ls(1)", 3, True),
    ("man 8> ", "ip", "ip(8)", 3, True),
    ("man 8> ", "tc", "tc(8)", 3, True),
    ("man 8> ", "iptables", "iptables(8)", 3, True),
    ("man 8> ", "bpftool", "bpftool(8)", 1, True),
    ("man 8> ", "mount", "mount(8)", 1, True),
    ("man 8> ", "ld.so", "ld.so(8)", 1, True),
    ("man 4> ", "null", "null(4)", 1, True),
    ("man 4> ", "random", "random(4)", 1, True),
    ("glibc version> ", "2.42", "glibc-2.42", 1, True),
]

# :DocsSymbol: C library / syscall names have no symbol rows (no man/glibc
# symbol index); what the fuzzy list shows first instead.
SYM_ABSENT = ["pthread_attr_setstacksize", "epoll_wait", "io_uring_setup", "clone3", "getaddrinfo"]

# ── helpers ─────────────────────────────────────────────────────────────────
_CMDS = {}
_TITLES = None
_PICKERS = None
_FILES = None
_RENDERED = False

SET_MARK = {
    "": os.path.join(DATA, ".flyidx", "man-2.txt"),
    "gdb": GDBM,
    "ansible": os.path.join(DATA, "ansible", "stable-2.19"),
    "ansible-collections": os.path.join(DATA, "ansible-collections", "index.tsv"),
    "ns3": os.path.join(DATA, "ns3", "ns-3.48"),
    "syzkaller": os.path.join(DATA, "syzkaller", "master", "docs"),
    "valgrind": os.path.join(FROZEN, "valgrind-manual", "index.tsv"),
    "build-your-own-docker": os.path.join(FROZEN, "books", "books-container", "build-your-own-docker"),
    "build-your-own-git": os.path.join(FROZEN, "books", "books-vcs", "build-your-own-git"),
    "build-your-own-sqlite": os.path.join(FROZEN, "books", "books-db", "build-your-own-sqlite"),
}
# sets whose scope is a frozen web set (filter the whole-.webcache grep by sha)
WEB_SETS = {
    "glibc": ["glibc"], "systemd": ["systemd"], "docker": ["docker"], "podman": ["podman"],
    "valgrind": ["valgrind-manual", "valgrind-faq", "valgrind-quickstart"], "bashguide": ["bashguide"],
    "abs": ["abs"], "makefile-tutorial": ["makefile-tutorial"], "perf-wiki": ["perf-wiki"],
    "perf-ninja": ["perf-ninja"], "syzkaller-articles": ["syzkaller-articles"],
    "ansible-collections": [],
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
    if name in SET_MARK:
        return os.path.exists(SET_MARK[name])
    return os.path.isfile(os.path.join(FROZEN, name, "index.tsv"))


def _skip_unless(set_):
    if not have_set(set_):
        raise unittest.SkipTest("%s not downloaded" % (set_ or "man index"))


def nvim_lua(code, timeout=600):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        # (-l runs no init.lua: loading docs.lua defines :Docs and its commands)
        fh.write('require("config.docs")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, errors="replace", timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


def render_man_pages():
    """Open the MAN_PAGES once (cached renders), as the owner would have."""
    global _RENDERED
    if _RENDERED or not shutil.which("man"):
        return
    _RENDERED = True
    nvim_lua("""
local d = require("config.docs")
vim.notify = function() end
for _, p in ipairs(vim.json.decode(%s)) do
  local row = d._man_row(p[1], p[2])
  local cf = d._render_cache(row.key)
  if vim.fn.filereadable(cf) ~= 1 then
    pcall(d._fly_open, row)
    vim.wait(20000, function() return vim.fn.filereadable(cf) == 1 and vim.fn.getfsize(cf) > 0 end, 50)
  end
end
""" % json.dumps(json.dumps(MAN_PAGES)))


def grep_cmds(queries, state=None):
    key = lambda q: (q[0], q[1], json.dumps(state, sort_keys=True))
    todo = [q for q in queries if key(q) not in _CMDS]
    if todo:
        out = nvim_lua("""
local d = require("config.docs")
local q = vim.json.decode(%s)
local st = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do
  local scope = nil
  if e[2] ~= "" then scope = d._set_scope(e[2]) or ("/nonexistent/" .. e[2]) end
  res[i] = (d._grep_cmd(e[1], scope, st ~= vim.NIL and st or nil))
end
io.stdout:write(vim.json.encode(res))
""" % (json.dumps(json.dumps([list(q) for q in todo])), json.dumps(json.dumps(state))))
        for q, c in zip(todo, json.loads(out[out.index("["):])):
            _CMDS[key(q)] = c
    return [_CMDS[key(q)] for q in queries]


_PIPES = {}


def ranked_files(query, set_):
    """Files in the order the :DocsGrep picker lists them: its ranked rows
    (M._grep_pipeline = rg | docs_grep_fmt.py), labelled like files_in_order.
    (rg's own file order changes from run to run; ranks are asserted on this.)"""
    k = (query, set_)
    if k not in _PIPES:
        out = nvim_lua("""
local d = require("config.docs")
local e = vim.json.decode(%s)
local scope = nil
if e[2] ~= "" then scope = d._set_scope(e[2]) or ("/nonexistent/" .. e[2]) end
io.stdout:write(vim.json.encode({ (d._grep_pipeline(e[1], scope)) }))
""" % json.dumps(json.dumps([query, set_])))
        cmd = json.loads(out[out.index("["):])[0]
        p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
        files = []
        for ln in p.stdout.split("\n"):
            f = ln.split("\t")
            if len(f) < 4 or f[1] in ("n", "x") or not f[2]:
                continue
            lab = label(f[2])
            if lab not in files:
                files.append(lab)
        _PIPES[k] = files
    return _PIPES[k]


def sha_set(sets):
    shas = set()
    for s in sets:
        idx = os.path.join(FROZEN, s, "index.tsv")
        if not os.path.exists(idx):
            idx = os.path.join(DATA, s, "index.tsv")
        if not os.path.exists(idx):
            continue
        for ln in open(idx, errors="replace"):
            url = ln.rstrip("\n").split("\t")[-1]
            if url.startswith("http"):
                shas.add(hashlib.sha256(url.encode()).hexdigest())
                shas.add(hashlib.sha256(url.split("#")[0].encode()).hexdigest())
    return shas


def run_grep(query, set_, state=None, timeout=300):
    cmd = grep_cmds([(query, set_)], state)[0]
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=timeout)
    lines = [l for l in p.stdout.split("\n") if l]
    if set_ in WEB_SETS:
        shas = sha_set(WEB_SETS[set_])
        keep = []
        for l in lines:
            m = re.search(r"/\.webcache/(?:local/)?([0-9a-f]{64})\.txt:", l)
            if m and m.group(1) in shas:
                keep.append(l)
            elif not m and not l.startswith("/"):  # an rg error line
                keep.append(l)
        lines = keep
    return lines


def titles():
    global _TITLES
    if _TITLES is None:
        _TITLES = {}
        for idx in glob.glob(os.path.join(FROZEN, "*", "index.tsv")) + glob.glob(os.path.join(DATA, "*", "index.tsv")):
            for ln in open(idx, errors="replace"):
                parts = ln.rstrip("\n").split("\t")
                if len(parts) >= 2 and parts[-1].startswith("http"):
                    t = parts[-2]
                    for u in (parts[-1], parts[-1].split("#")[0]):
                        _TITLES.setdefault(hashlib.sha256(u.encode()).hexdigest(), "W:" + t)
        for rt in (os.path.join(DATA, ".webcache", "rendered.tsv"), os.path.join(DATA, ".webcache", "local", "rendered.tsv")):
            if os.path.exists(rt):
                for ln in open(rt, errors="replace"):
                    p = ln.rstrip("\n").split("\t")
                    if len(p) >= 3:
                        _TITLES[p[0]] = "M:" + p[2]
    return _TITLES


def label(line):
    path = line.split(":", 1)[0]
    m = re.search(r"/\.webcache/(?:local/)?([0-9a-f]{64})\.txt$", path)
    if m:
        return titles().get(m.group(1), "sha:" + m.group(1)[:8])
    if "/.flyidx/" in path:
        mm = re.match(r"^.*?:\d+:\d+:(.*)$", line)
        return "I:" + (mm.group(1) if mm else "")
    if path.startswith(DATA + "/"):
        return path[len(DATA) + 1:]
    if path.startswith(FROZEN + "/"):
        return path[len(FROZEN) + 1:]
    return path


def files_in_order(lines):
    out = []
    for l in lines:
        f = label(l)
        if f not in out:
            out.append(f)
    return out


def matches(f, frags):
    for fr in frags:
        mm = re.match(r"^M:(.+)\((\d)\)$", fr)
        if mm and f == "man/system/man%s/%s.%s.txt" % (mm.group(2), mm.group(1), mm.group(2)):
            return True  # the full-text man set (data/man/system) holds the same page
        if fr[:2] in ("W:", "M:", "I:"):
            if f.startswith(fr[:2]) and fr[2:] in f[2:]:
                return True
        elif fr in f and f[:2] not in ("W:", "M:", "I:"):
            return True
    return False


def position(files, frags):
    return next((i + 1 for i, f in enumerate(files) if matches(f, frags)), None)


def fzf_filter(rows, query, opts=()):
    # :DocsSymbol <set> / :DocsFile rows are ranked by the picker's own rule
    # (docs_grep_fmt.rank_list, the live picker's ranking), not by fzf
    ranked = _rank_list_rows(rows, query)
    if ranked is not None:
        return ranked
    # fzf-lua's fzf_exec passes --scheme=path by default
    p = subprocess.run([FZF, "--filter", query, "--scheme=path"] + list(opts), input="\n".join(rows),
                       capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines()


def file_rows(scope_set=None):
    global _FILES
    if scope_set is None and _FILES is not None:
        return _FILES
    out = nvim_lua("""
local d = require("config.docs")
local s = %s
io.stdout:write(vim.json.encode((d._file_entries(s ~= "" and d._set_scope(s) or nil))))
""" % json.dumps(scope_set or ""))
    rows = json.loads(out[out.index("["):]) if "[" in out else []
    if scope_set is None:
        _FILES = rows
    return rows


def sym_rows():
    rows = []
    for f in glob.glob(os.path.join(DATA, "*", "*", "site", "symbols.tsv")) + glob.glob(os.path.join(FROZEN, "*", "symbols.tsv")):
        for ln in open(f, errors="replace"):
            p = ln.rstrip("\n").split("\t")
            if len(p) == 4 and p[1] != "c:functionParam":
                rows.append("%s  (%s)  %s" % (p[0], p[1], p[2]))
    return rows


PICK_LUA = r"""
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild.py", 1, true) or s:find("setsid", 1, true) or s:find(" pull", 1, true) or s:find("ls-remote", 1, true) then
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

ROUTES = [['require("config.docs").open()'], ['require("config.docs").open()', "Man pages (sections 1-8)"]] + [
    ['vim.cmd("Docs man%d")' % s] for s in (1, 2, 3, 4, 5, 7, 8)
] + [['vim.cmd("Docs glibc")']]


def pickers():
    global _PICKERS
    if _PICKERS is None:
        out = nvim_lua(PICK_LUA.replace("ROUTES", json.dumps(json.dumps(ROUTES))))
        _PICKERS = json.loads(out[out.index("{"):]) if "{" in out else {}
    return _PICKERS


def picker_fzf_opts(fzf_opts):
    out = []
    for k in ("--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme"):
        if k in fzf_opts and fzf_opts[k] not in (True, False):
            out += [k + "=" + str(fzf_opts[k])]
    if fzf_opts.get("--no-sort"):
        out.append("--no-sort")
    return out


def _row_rank(got, want):
    return next((i + 1 for i, r in enumerate(got) if r.startswith(want)), None)


# ── tests ───────────────────────────────────────────────────────────────────
class Grep(unittest.TestCase):
    """:DocsGrep <set> <query>: the page that answers it is in the result."""

    @classmethod
    def setUpClass(cls):
        render_man_pages()
        grep_cmds([(g[2], g[1]) for g in GREP + GREP_ABSENT if have_set(g[1])])
        global _TITLES
        _TITLES = None  # renders may have added rendered.tsv rows

    def test_presence(self):
        for task, set_, q, exp, _n, _r in GREP:
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                files = files_in_order(run_grep(q, set_))
                self.assertIsNotNone(position(files, exp),
                                     "%s: :DocsGrep %s %r does not reach %s; first files: %s"
                                     % (task, set_ or "!", q, exp, files[:5]))

    def test_rank_regressions(self):
        for task, set_, q, exp, n, ranked in GREP:
            if ranked is not True:
                continue
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                files = ranked_files(q, set_)
                pos = position(files, exp)
                self.assertTrue(pos and pos <= n, "%s: %r answer is file #%s, want top %d; first: %s"
                                % (task, q, pos, n, files[:5]))

    def test_gaps_are_still_gaps(self):
        for task, set_, q, exp, why in GREP_ABSENT:
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                if set_ == "gdb" or (task == "T8" and not os.path.isdir(GDBM)):
                    self.skipTest("GDB manual not built")
                files = files_in_order(run_grep(q, set_))
                self.assertIsNone(position(files, exp),
                                  "%r now reaches %s: the gap (%s) was filled - move it to GREP" % (q, exp, why))


def worst_position(q, set_, exp, runs=3):
    """rg's file order differs between runs: the worst position over a few
    runs, so a buried answer does not pass by luck."""
    worst, files = 0, []
    for _ in range(runs):
        files = files_in_order(run_grep(q, set_))
        pos = position(files, exp)
        if pos is None:
            return None, files
        worst = max(worst, pos)
    return worst, files


def _make_rank_xfail(task, set_, q, exp, n):
    @unittest.expectedFailure
    def t(self):
        _skip_unless(set_)
        render_man_pages()
        files = ranked_files(q, set_)
        pos = position(files, exp)
        self.assertTrue(pos and pos <= n,
                        "%s: :DocsGrep %s %r - %s is file #%s, want top %d (ranking: the page that DEFINES the "
                        "name - a man page's own entry, a heading, a reference table row - before pages that "
                        "merely mention it; table-of-contents lines of a big page last). First: %s"
                        % (task, set_ or "!", q, exp, pos, n, files[:5]))
    return t


class GrepRank(unittest.TestCase):
    """Buried today; expectedFailure until :DocsGrep ranks results.

    rg prints files in a different order on every run (parallel search), so
    a lookup whose answer is one of several matching files has no stable
    position today: those are presence-only (ranked_now None) above."""

    def test_order_is_deterministic(self):
        """:DocsGrep gdb tbreak gave 5 different top-3 orders in 6 runs."""
        if not os.path.isdir(GDBM):
            self.skipTest("GDB manual not built")
        orders = {tuple(files_in_order(run_grep("tbreak", "gdb"))[:3]) for _ in range(5)}
        self.assertEqual(1, len(orders), "same query, %d different orders: %s" % (len(orders), list(orders)[:2]))


for _i, (_t, _s, _q, _e, _n, _r) in enumerate(GREP):
    if _r is False:
        setattr(GrepRank, "test_%02d_%s_%s" % (_i, _t, "".join(c if c.isalnum() else "_" for c in _q)[:40]),
                _make_rank_xfail(_t, _s, _q, _e, _n))


class Scopes(unittest.TestCase):
    """:DocsGrep <set> names for this area."""

    @classmethod
    def setUpClass(cls):
        out = nvim_lua("""
local d = require("config.docs")
local res = {}
for _, n in ipairs({"man1","man2","man3","man4","man5","man7","man8","bash","make","binutils","gdb","valgrind","systemd","docker","podman","ansible","ns3","glibc","syzkaller","lldb"}) do
  res[n] = d._set_scopes(n) or false
end
io.stdout:write(vim.json.encode(res))
""")
        cls.s = json.loads(out[out.index("{"):])

    def test_sets_with_scopes(self):
        for n in ("gdb", "valgrind", "systemd", "docker", "podman", "ansible", "ns3", "glibc", "syzkaller"):
            with self.subTest(set=n):
                if not have_set(n if n != "valgrind" else "valgrind"):
                    self.skipTest("not downloaded")
                self.assertTrue(self.s.get(n), ":DocsGrep %s has no scope" % n)

    def test_valgrind_is_all_three_sets(self):
        got = {os.path.basename(d) for d in (self.s.get("valgrind") or [])}
        self.assertEqual({"valgrind-manual", "valgrind-faq", "valgrind-quickstart"}, got)

    def test_man_sections_bash_make_are_scopes(self):
        """`:DocsGrep man2 EINTR` searches the whole library for "man2 EINTR":
        man1..8, bash, make and binutils are menu keys but not search scopes
        (their rendered pages live in .webcache/local, the index in .flyidx)."""
        missing = [n for n in ("man1", "man2", "man3", "man4", "man5", "man7", "man8", "bash", "make") if not self.s.get(n)]
        self.assertEqual([], missing, "no :DocsGrep scope for %s" % missing)

    def test_scope_does_not_depend_on_what_was_browsed(self):
        """2026-11-29: after `:Docs glibc`, _set_scopes("podman") became
        {podman, glibc} (M._entry_sets walks mutable upvalues such as
        last_picker) and :DocsGrep podman PublishPort= said "No match"."""
        if not (have_set("podman") and have_set("glibc")):
            self.skipTest("podman/glibc not frozen")
        out = nvim_lua("""
local fzf = require("fzf-lua"); fzf.fzf_exec = function() end; fzf.fzf_live = function() end
vim.notify = function() end
local d = require("config.docs")
local function names(n) return vim.tbl_map(function(x) return vim.fs.basename(x) end, d._set_scopes(n) or {}) end
local before = { podman = names("podman"), systemd = names("systemd"), valgrind = names("valgrind") }
vim.cmd("Docs glibc"); vim.wait(3000)
local after = { podman = names("podman"), systemd = names("systemd"), valgrind = names("valgrind") }
io.stdout:write(vim.json.encode({ before = before, after = after }))
""")
        r = json.loads(out[out.index("{"):])
        for k in ("podman", "systemd", "valgrind"):
            with self.subTest(set=k):
                self.assertEqual(sorted(r["before"][k]), sorted(r["after"][k]),
                                 "scope of %s changed after browsing glibc" % k)


class ManText(unittest.TestCase):
    """How the man pages are rendered for the viewer and for search."""

    @unittest.expectedFailure
    def test_render_is_not_hyphenated(self):
        """Neither the on-open render (.webcache/local) nor the full-text man set
        (data/man/system) may break words at line ends ('ar-\\nguments'): render
        with `man --nh --nj` (no hyphenation, no justification) so a phrase
        typed from the page is found. 2026-11-30: 949 broken lines in bash(1)."""
        if not shutil.which("man"):
            self.skipTest("no man")
        render_man_pages()
        out = nvim_lua('local d = require("config.docs"); io.stdout:write(d._render_cache("man:1:bash"))')
        files = [out.strip().splitlines()[-1] if out.strip() else "", os.path.join(DATA, "man", "system", "man1", "bash.1.txt")]
        files = [f for f in files if os.path.exists(f)]
        if not files:
            self.skipTest("bash(1) not rendered")
        for f in files:
            n = len(re.findall("\u2010\n", open(f, errors="replace").read()))
            self.assertEqual(0, n, "%s has %d hyphenated line ends (render with man --nh --nj)" % (f, n))


    def test_unopened_page_text_is_not_searchable_but_its_name_is(self):
        """A man page never opened: only its index row (name - description) is found."""
        _skip_unless("")
        files = files_in_order(run_grep("io_uring_queue_init_params", ""))
        self.assertTrue(any(f.startswith("I:io_uring_queue_init_params(3)") for f in files), files[:5])


class Files(unittest.TestCase):
    """:DocsFile with no document open."""

    @classmethod
    def setUpClass(cls):
        if not FZF:
            raise unittest.SkipTest("fzf not installed")
        cls.rows = file_rows()

    def test_ranked(self):
        for typed, want, n, ranked in FILE:
            if not ranked:
                continue
            with self.subTest(typed=typed):
                got = fzf_filter(self.rows, typed)
                pos = next((i + 1 for i, r in enumerate(got) if any(all(w in r for w in alt) for alt in want)), None)
                self.assertTrue(pos and pos <= n, "%r: %s is row %s; first %s" % (typed, want, pos, got[:5]))

    def test_gaps_still_absent(self):
        for typed, why in FILE_ABSENT:
            with self.subTest(typed=typed):
                got = fzf_filter(self.rows, typed)
                self.assertFalse(any(typed.lower() in r.lower() for r in got[:20]),
                                 "%r is now listed (%s): move it to FILE" % (typed, why))

    def test_ns3_raw_tree_junk(self):
        """:DocsFile lists ns-3's raw doc tree, build files included."""
        junk = [r for r in self.rows if "[ns3 " in r and re.search(r"(Makefile|\.py|/\.hidden)$", r)]
        if not have_set("ns3"):
            self.skipTest("ns3 not downloaded")
        self.assertTrue(junk, "ns-3 build files no longer listed: drop this test")

    def test_std_complete_marker_not_listed(self):
        """A build stamp ('.complete') must not be listed as a page (it was on 2026-11-29)."""
        self.assertFalse([r for r in self.rows if r.endswith("] .complete")])



def _make_file_xfail(typed, want, n):
    @unittest.expectedFailure
    def t(self):
        got = fzf_filter(self.rows, typed)
        pos = next((i + 1 for i, r in enumerate(got) if any(all(w in r for w in alt) for alt in want)), None)
        self.assertTrue(pos and pos <= n, ":DocsFile %r: %s is row %s, want top %d (fuzzy junk first: %s)"
                        % (typed, want, pos, n, got[:5]))
    return t


for _i, (_ty, _w, _n, _r) in enumerate(FILE):
    if not _r:
        setattr(Files, "test_xf_%02d_%s" % (_i, "".join(c if c.isalnum() else "_" for c in _ty)), _make_file_xfail(_ty, _w, _n))


class Menus(unittest.TestCase):
    """:Docs root, man 1-8 and the glibc version list, as the real pickers list them."""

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
        return _row_rank(got, want), got

    def test_ranked(self):
        for prompt, typed, want, n, ranked in MENU:
            if not ranked:
                continue
            with self.subTest(picker=prompt, typed=typed):
                pos, got = self.rank(prompt, typed, want)
                self.assertTrue(pos and pos <= n, "%s%s: %s is row %s; first %s" % (prompt, typed, want, pos, got[:5]))

    def test_every_man_section_lists_pages(self):
        for s in (1, 2, 3, 4, 5, 7, 8):
            with self.subTest(section=s):
                rows = self.p.get("man %d> " % s, {}).get("rows", [])
                self.assertGreater(len(rows), 20 if s != 4 else 5)

    @unittest.expectedFailure
    def test_man_sections_without_subsection_noise(self):
        """`apropos -s 2` also lists 2const / 2type pages (PR_SET_NO_NEW_PRIVS (2const),
        open_how (2type)); man 3 lists 3perl/3pm/3const, man 7 7ssl. They push the
        syscalls down: rank them after the plain section or group them."""
        rows = self.p.get("man 2> ", {}).get("rows", [])
        # (rows are "name(2const)<pad>desc" since 2026-11-30, "name (2const)" before)
        self.assertFalse([r for r in rows if re.match(r"^\S+ ?\(2[a-z]+\)", r)])

    def test_glibc_versions_current(self):
        """The glibc version list is current (glibc-2.44 listed; fixed 2026-11-30)."""
        rows = self.p.get("glibc version> ", {}).get("rows", [])
        self.assertIn("glibc-2.44", rows)


def _make_menu_xfail(prompt, typed, want, n):
    @unittest.expectedFailure
    def t(self):
        pos, got = self.rank(prompt, typed, want)
        self.assertTrue(pos and pos <= n, "%s%s: %s is row %s, want top %d (exact name first; "
                        "--tiebreak=begin fixes most man rows); fuzzy rows first: %s"
                        % (prompt, typed, want, pos, n, got[:5]))
    return t


for _i, (_p, _ty, _w, _n, _r) in enumerate(MENU):
    if not _r:
        setattr(Menus, "test_xf_%02d_%s" % (_i, "".join(c if c.isalnum() else "_" for c in _p + _ty)[:50]),
                _make_menu_xfail(_p, _ty, _w, _n))


class Symbols(unittest.TestCase):
    """:DocsSymbol (everything): no C library / syscall index exists."""

    @classmethod
    def setUpClass(cls):
        if not FZF:
            raise unittest.SkipTest("fzf not installed")
        cls.rows = sym_rows()
        cls.names = {r.split("  (", 1)[0] for r in cls.rows}

    def test_libc_names_row_one_when_indexed(self):
        """(were absent from :DocsSymbol; since 2026-12-01 the man pages' and the
        API sets' indexes list them: an indexed name is row 1)"""
        for name in SYM_ABSENT:
            with self.subTest(name=name):
                if name in self.names:
                    got = fzf_filter(self.rows, name)
                    self.assertTrue(got and got[0].split("  (", 1)[0] == name, got[:3])

    def test_nonmatching_name_shows_nothing_misleading(self):
        """`epoll_wait` fuzzy-matches 'optparse.Option.callback_kwargs' (python)
        as the first row: a name that is not indexed should show nothing (or
        only substring matches), not scattered-letter junk."""
        got = fzf_filter(self.rows, "epoll_wait")
        self.assertFalse([r for r in got[:5] if "epoll_wait" not in r], got[:5])


class Negative(unittest.TestCase):
    """Made-up names, scope leaks, odd input."""

    def test_made_up_identifier_finds_nothing(self):
        for set_ in ("", "systemd", "glibc", "gdb", "ns3"):
            with self.subTest(set=set_ or "ALL"):
                _skip_unless(set_)
                self.assertEqual([], run_grep("zzqxNoSuchIdent42", set_))

    def test_scope_respected(self):
        _skip_unless("valgrind")
        self.assertEqual([], run_grep("network-online.target", "valgrind"))
        files = files_in_order(run_grep("network-online.target", ""))
        self.assertTrue(any("Running Services After the Network Is Up" in f for f in files), files[:5])
        for f in files_in_order(run_grep("Quadlet", "systemd")):
            self.assertNotIn("podman", f.lower())

    def test_odd_literal_input_is_safe(self):
        qs = ["${parameter%%pattern}", "$(patsubst %.c,%.o,$(wildcard *.c))", "-MMD", "--gen-suppressions",
              '"enable_syscalls"', "C:\\Windows", "a|b", "(", "[Container]", "na\u00efve", "\u201cOff\u201d", "x" * 300]
        for q in qs:
            with self.subTest(query=q[:40]):
                lines = run_grep(q, "systemd")
                self.assertFalse([l for l in lines if l.startswith("rg:")], "literal %r gave an rg error" % q[:40])

    def test_literal_metachar_query_still_finds(self):
        _skip_unless("bashguide")
        self.assertTrue(run_grep("${parameter%%pattern}", "bashguide"))
        self.assertTrue(run_grep("$(patsubst %.c,%.o,$(wildcard *.c))", ""))
        self.assertTrue(run_grep("--gen-suppressions", "valgrind"))

    def test_invalid_regex_shows_rg_error(self):
        lines = run_grep("(", "bashguide", state={"regex": True})
        self.assertTrue(lines and lines[0].startswith("rg: regex parse error"), lines[:2])

    def test_whitespace_only_query_searches_nothing(self):
        """`   ` (spaces only) matched every whitespace run (2091 rows in systemd)
        until late 2026-11-29; _grep_cmd now returns a no-op command."""
        self.assertEqual([], run_grep("   ", "systemd"))

    def test_case(self):
        _skip_unless("systemd")
        self.assertTrue(run_grep("running services after the network is up", "systemd"),
                        "lowercase multi-word did not find the capitalised heading")
        self.assertEqual([], run_grep("RUNNING SERVICES", "systemd"), "uppercase query must be case-sensitive")

    def test_scoped_docsfile_has_no_other_sets(self):
        rows = file_rows("systemd")
        self.assertTrue(rows)
        self.assertFalse([r for r in rows if "Quadlet" in r or "[podman]" in r])


class LivePicker(unittest.TestCase):
    """The real pickers in tmux: results at all, the right row, Enter opens it,
    and the time from the last keystroke to the first result."""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("DOCS_NO_TMUX") or not shutil.which("tmux"):
            raise unittest.SkipTest("tmux live test disabled")
        _skip_unless("systemd")
        cls.sess = "systoolstest%d" % os.getpid()
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.sess, "-x", "200", "-y", "50", "nvim"],
                       cwd=NVIM_CFG, check=True)
        time.sleep(3)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.sess], capture_output=True)

    def pane(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.sess, "-p"], capture_output=True, text=True).stdout

    def lookup(self, cmd, query, wait=15):
        s = self.sess
        subprocess.run(["tmux", "send-keys", "-t", s, "Escape", "Escape"])
        time.sleep(0.4)
        subprocess.run(["tmux", "send-keys", "-t", s, ":" + cmd, "Enter"])
        time.sleep(2.5)
        subprocess.run(["tmux", "send-keys", "-t", s, "-l", query])
        t0 = time.time()
        while time.time() - t0 < wait:
            m = re.search(r"(\d+)/(\d+)", self.pane())
            if m and int(m.group(1)) > 0:
                ms = (time.time() - t0) * 1000
                time.sleep(1.0)
                return int(m.group(1)), ms, self.pane()
            time.sleep(0.05)
        m = re.search(r"(\d+)/(\d+)", self.pane())
        return (int(m.group(1)) if m else None), None, self.pane()

    def open_first(self):
        subprocess.run(["tmux", "send-keys", "-t", self.sess, "Enter"])
        time.sleep(3)
        p = self.pane()
        subprocess.run(["tmux", "send-keys", "-t", self.sess, ":enew", "Enter"])
        time.sleep(0.5)
        return p

    def test_grep_scoped_results_and_open(self):
        n, ms, p = self.lookup("DocsGrep systemd", "network-online.target")
        self.assertTrue(n and n > 0, ":DocsGrep systemd network-online.target shows %s results" % n)
        # (the title cut in its middle to the picker's width: "Running Ser…After the Network Is Up")
        self.assertRegex(p, "Running Ser[^\\n]*?(?:\u2026|vices )After the Network Is Up")
        opened = self.open_first()
        self.assertIn("network-online.target", opened, "Enter did not land on a line with the match")

    def test_grep_everything_results(self):
        n, ms, p = self.lookup("DocsGrep!", "IORING_SETUP_SQPOLL")
        self.assertTrue(n and n > 0, ":DocsGrep! IORING_SETUP_SQPOLL shows %s results" % n)
        self.assertLess(ms, 1000, "whole library: first result after %.0f ms" % ms)

    def test_grep_scoped_speed(self):
        self.lookup("DocsGrep bashguide", "declare -A")  # warm-up
        n, ms, _ = self.lookup("DocsGrep bashguide", "declare -A")
        self.assertTrue(n and n > 0)
        self.assertLess(ms, 300, "scoped set: first result after %.0f ms" % ms)

    def test_docsfile_finds_man_page_and_opens_it(self):
        n, ms, p = self.lookup("DocsFile", "epoll_wait")
        self.assertTrue(n and n > 0, ":DocsFile epoll_wait shows %s rows" % n)
        # name(section) — NAME line; the row is cut in its middle ("…") to the
        # picker's width (docs_grep_fmt.fit_list_row), so the visible ends
        self.assertRegex(p, "epoll_wait\\(2\\) \u2014 wait for\\S*(?: \\S+)*?(?:\u2026|an I/O event)")
        opened = self.open_first()
        self.assertIn("epoll_wait(2)", opened.splitlines()[0] + opened, "Enter did not open epoll_wait(2)")

    def test_docsfile_speed(self):
        """2026-11-29 ~23:35: :DocsFile (165k rows) showed its first row after
        3.2-6.1 s; fixed later that night. Bound: the whole library <= 1 s."""
        n, ms, _ = self.lookup("DocsFile", "systemd.exec")
        self.assertTrue(ms is not None and ms < 1000, ":DocsFile first row after %s ms" % ms)


# ════════════════════════════════════════════════════════════════════════════
# ROUND 2 (2026-11-30): project-driven lookups, every picker, landing lines.
#
# A systems developer builds real things with only :Docs (artefacts and the
# live tmux record: scratchpad/reports/tasksim_systems.md):
#   R2_SYSTEMD  units of every type (service Exec*/Restart*/sandboxing/resource
#               control, socket, timer, path, mount, automount, swap, slice,
#               target, template instances, drop-ins), journald, networkd,
#               tmpfiles, sysusers                (systemd-analyze verify: clean)
#   R2_DOCKER   Dockerfile (multi-stage, every instruction), Compose (services,
#               networks, volumes, healthchecks, profiles, secrets), networking, CLI
#   R2_PODMAN   quadlets (.container/.pod/.network/.volume/.build), pods, rootless
#   R2_HERD     litmus tests and a cat model (herd7/litmus7 manuals, herdtools7)
#   R2_NS3      a p2p + CSMA simulation with helpers and tracing (ns-3.48)
#   R2_ANSIBLE  a playbook with roles, handlers, templates, vault and
#               ansible.builtin / ansible.posix / community.general modules
#   R2_MAN      epoll, io_uring, signals, pthreads, sockets, mmap, ptrace, prctl,
#               seccomp (programs built and run), /proc and sysfs (man 5), admin
#               tools (man 8), POSIX pages
#   R2_BASH     a script using every expansion/array/trap/redirect (runs; shellcheck clean)
#   R2_MAKE     a Makefile with pattern/static rules, functions, order-only prereqs
#   R2_CRYPTO   constant-time helpers checked against the cryptocoding rules
#   R2_GLIBC    version-specific behaviour (tunables, 2.36/2.38 additions, per-version source)
#   R2_BOOKS    C10K, Coding for SSDs, HPBN, Game Networking, Web Browser
#               Engineering, Perf Wiki, Perf Ninja, Cryptopals, allocators,
#               Build Your Own Docker/Git/SQLite, ABS, BashGuide, Learn Makefiles
#   R2_LKL      LKL and MaskRay's linker notes
#
# Each lookup: (id, picker, set, query, expected row fragments, rank bound, line, gap)
#   picker  g  :DocsGrep <set> <query>   M._grep_pipeline(q, M._set_scope(set)) (set "" = :DocsGrep!)
#           s  :DocsSymbol <set>         M._symbol_rows(set) | fzf --filter with M._SYMBOL_FZF
#           f  :DocsFile <set>           M._file_entries(M._set_scope(set)) | fzf --filter, LIST_FZF
#   line    a regex the hit's own line (path:lnum, +-2 lines) must match: Enter lands there
#   gap     None (must pass) | ("rank", why): found but buried (expectedFailure)
#           | ("content", where) / ("build", what): not findable (expectedFailure, owner + where it lives)
# Live picker checks (tmux; DOCS_TMUX_TESTS=1): R2Live. No latency bounds are
# asserted (the machine runs at load ~200); latencies are recorded in the report.
# ════════════════════════════════════════════════════════════════════════════
R2_ANSI = re.compile(r"\x1b\[[0-9;]*m")
R2_LIST_FZF = {"--tiebreak": "begin,chunk,length,index", "--no-multi": True}

R2_COLLECT_LUA = r"""
vim.notify = function() end
local d = require("config.docs")
local IN = vim.json.decode(INPUT)
local out = { pipe = {}, sym = {}, file = {} }
local function scope_of(set)
  if set == "" then return nil end
  return d._set_scope(set) or ("/nonexistent/" .. set)
end
for i, g in ipairs(IN.grep) do
  out.pipe[i] = (d._grep_pipeline(g[1], scope_of(g[2])))
end
for _, s in ipairs(IN.sym) do
  local ok, rows = pcall(d._symbol_rows, s ~= "" and s or nil)
  rows = ok and rows or {}
  out.sym[s] = { rows = rows, opts = d._list_fzf_opts(rows, d._SYMBOL_FZF) }
end
local LIST = vim.json.decode(LISTFZF)
for _, s in ipairs(IN.file) do
  local ok, rows = pcall(d._file_entries, s ~= "" and scope_of(s) or nil)
  rows = ok and rows or {}
  out.file[s] = { rows = rows, opts = d._list_fzf_opts(rows, LIST) }
end
io.stdout:write(vim.json.encode(out))
"""


class R2Data:
    """One headless nvim per lookup table: the picker commands and row lists."""

    def __init__(self, lookups):
        self.lookups = lookups
        self.grep_keys = sorted({(q, s) for (_i, k, s, q, *_r) in lookups if k == "g"})
        syms = sorted({s for (_i, k, s, *_r) in lookups if k == "s"})
        files = sorted({s for (_i, k, s, *_r) in lookups if k == "f"})
        out = nvim_lua(R2_COLLECT_LUA.replace("INPUT", json.dumps(json.dumps(
            {"grep": [list(k) for k in self.grep_keys], "sym": syms, "file": files})))
            .replace("LISTFZF", json.dumps(json.dumps(R2_LIST_FZF))), timeout=1800)
        self.d = json.loads(out[out.index("{"):]) if "{" in out else {"pipe": [], "sym": {}, "file": {}}
        self.idx = {k: i for i, k in enumerate(self.grep_keys)}
        self._pipe = {}

    def grep(self, q, set_):
        """Ranked rows: (display, kind, path, lnum, col, provider, title, text, exact)."""
        k = (q, set_)
        if k not in self._pipe:
            cmd = self.d["pipe"][self.idx[k]]
            p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=600)
            self._pipe[k] = [(R2_ANSI.sub("", l).split("\t") + [""] * 9)[:9] for l in p.stdout.split("\n") if l]
        return self._pipe[k]

    def rows(self, kind, set_, q):
        """-> [(text to match, path, lnum)] in picker order."""
        if kind == "g":
            return [(r[0] + " " + r[6] + " " + r[2], r[2], r[3]) for r in self.grep(q, set_) if r[1] not in ("n", "x")]
        src = self.d["sym" if kind == "s" else "file"].get(set_) or {}
        got = r2_fzf(src.get("rows") or [], q, src.get("opts") or {})
        return [(R2_ANSI.sub("", r).replace("\t", " "), "", "") for r in got]


def r2_fzf(rows, q, opts):
    ranked = _rank_list_rows(rows, q)
    if ranked is not None:
        return ranked
    if not rows or not FZF:
        return []
    args = [FZF, "--filter", q]
    for k, v in sorted((opts or {}).items()):
        if v is True:
            args.append(k)
        elif v not in (False, None) and k not in ("--header", "--header-lines", "--prompt", "--preview", "--bind"):
            args.append("%s=%s" % (k, v))
    p = subprocess.run(args, input="\n".join(str(r) for r in rows), capture_output=True, text=True,
                       errors="replace", timeout=300)
    return p.stdout.splitlines()


def r2_line_ok(path, lnum, rx):
    """The text Enter lands on (the hit's line, +-2: a heading above its text)."""
    if not path or not lnum:
        return True
    try:
        with open(os.path.expanduser(path), errors="replace") as fh:
            lines = fh.read().split("\n")
    except OSError:
        return False
    n = int(lnum)
    return bool(re.search(rx, "\n".join(lines[max(0, n - 3):n + 2])))


def r2_rank(rows, exp):
    return next((k for k, r in enumerate(rows, 1) if any(e.lower() in r[0].lower() for e in exp)), 0)


R2_PICKER = {"g": ":DocsGrep", "s": ":DocsSymbol", "f": ":DocsFile"}


def r2_make(lid, kind, set_, q, exp, n, line, gap, data_fn, need):
    def t(self):
        need(self, set_)
        rows = data_fn().rows(kind, set_, q)
        r = r2_rank(rows, exp)
        where = (" - %s: %s" % gap) if gap else ""
        self.assertTrue(0 < r <= n, "%s %s %s %r: %s at row %d of %d (want <= %d)%s; top: %s"
                        % (lid, R2_PICKER[kind], set_ or "!", q, exp, r, len(rows), n, where,
                           [row[0][:90] for row in rows[:3]]))
        if kind == "g" and line:
            _t, path, lnum = rows[r - 1]
            self.assertTrue(r2_line_ok(path, lnum, line), "%s: Enter on row %d lands on %s:%s, which does not "
                            "show %r" % (lid, r, path, lnum, line))
    t.__doc__ = "%s %s %s %r -> %s" % (lid, R2_PICKER[kind], set_ or "!", q, exp[0])
    return expectedFailure_if(gap)(t)


def expectedFailure_if(gap):
    return unittest.expectedFailure if gap else (lambda f: f)


def r2_need_factory(have):
    def need(self, set_):
        if not have(set_):
            self.skipTest("%s not on disk" % (set_ or "library"))
        if not FZF:
            self.skipTest("fzf not installed")
    return need


def r2_have(set_):
    if set_ in ("", "man", "man1", "man2", "man3", "man5", "man7", "man8", "bash", "make"):
        return os.path.exists(os.path.join(DATA, "man", "index.tsv"))
    for base in (FROZEN, DATA):
        if os.path.isfile(os.path.join(base, set_, "index.tsv")) or os.path.isfile(os.path.join(base, set_, "symbols.tsv")):
            return True
    trees = {"herdtools7": "herdtools7/master", "ns3": "ns3/ns-3.48", "ansible": "ansible/stable-2.19",
             "winsdk": "winsdk/master", "wdkddi": "wdkddi/master", "windriver": "windriver/master",
             "pe": "pe/master", "codeql": "codeql/v1.27.0"}
    if set_ in trees:
        return os.path.isdir(os.path.join(DATA, trees[set_]))
    books = glob.glob(os.path.join(FROZEN, "books", "*", set_))
    return bool(books)

# (id, picker, set, query, expected row fragments, rank bound, landing-line regex, gap)
R2_SYSTEMD = [
    ("SD01", "g", "systemd", "Type=notify", ["systemd.service(5)"], 1, r"Type=", None),
    ("SD02", "g", "systemd", "RestartSteps=", ["systemd.service(5)"], 1, r"RestartSteps=", None),
    ("SD03", "s", "systemd", "ProtectSystem=", ["ProtectSystem=", "systemd.exec(5)"], 1, None, None),
    ("SD04", "g", "systemd", "SystemCallFilter=", ["systemd.exec(5)"], 1, r"SystemCallFilter=", None),
    ("SD05", "s", "systemd", "MemoryMax=", ["systemd.resource-control(5)"], 1, None, None),
    ("SD06", "g", "systemd", "ListenStream=", ["systemd.socket(5)"], 1, r"ListenStream=", None),
    ("SD07", "g", "systemd", "OnCalendar=", ["systemd.timer(5)"], 1, r"OnCalendar=", None),
    ("SD08", "g", "systemd", "PathExistsGlob=", ["systemd.path(5)"], 1, r"PathExistsGlob=", None),
    ("SD09", "g", "systemd", "TimeoutIdleSec=", ["systemd.automount(5)"], 1, r"TimeoutIdleSec=", None),
    ("SD11", "g", "systemd", "DefaultInstance=", ["systemd.unit(5)"], 1, r"DefaultInstance=", None),
    ("SD12", "g", "systemd", "drop-in", ["systemd.unit(5)"], 5, r"[Dd]rop-in", None),
    ("SD13", "g", "systemd", "SystemMaxUse=", ["journald.conf(5)"], 1, r"SystemMaxUse=", None),
    ("SD14", "g", "systemd", "RequiredForOnline=", ["systemd.network(5)"], 1, r"RequiredForOnline=", None),
    ("SD15", "g", "systemd", "Kind=", ["systemd.netdev(5)"], 3, r"Kind=", None),
    ("SD16", "f", "systemd", "tmpfiles.d", ["tmpfiles.d(5)"], 1, None, None),
    ("SD17", "f", "systemd", "sysusers.d", ["sysusers.d(5)"], 1, None, None),
    ("SD18", "g", "systemd", "KillMode=", ["systemd.kill(5)"], 1, r"KillMode=", None),
    ("SD19", "g", "systemd", "Instance name", ["systemd.unit(5)"], 1, r"[Ii]nstance name", None),
    ("SD20", "g", "systemd", "systemd-analyze verify", ["systemd-analyze(1)"], 1, r"verify", None),
    ("SD21", "s", "systemd", "sd_notify", ["sd_notify (", "sd_notify  ("], 1, None,
     ("build", "systemd/symbols.tsv has directives, files, D-Bus, options... but no libsystemd C function "
               "(sd_notify, sd_bus_open, sd_journal_print): the set's man 3 pages are there "
               "(Man: libsystemd C API (3)); index their NAME lines as systemd:function")),
    ("SD22", "g", "systemd", "RestrictAddressFamilies=", ["systemd.exec(5)"], 1, r"RestrictAddressFamilies=", None),
    ("SD23", "g", "systemd", "Priority=", ["systemd.swap(5)"], 8, r"Priority=", None),
    ("SD24", "g", "systemd", "Slice=", ["systemd.resource-control(5)"], 1, r"Slice=", None),
    ("SD25", "g", "systemd", "AllowIsolate=", ["systemd.unit(5)"], 1, r"AllowIsolate=", None),
    ("SD26", "g", "systemd", "LoadCredential=", ["systemd.exec(5)"], 1, r"LoadCredential=", None),
    ("SD29", "g", "systemd", "must be named after", ["systemd.swap(5)", "systemd.mount(5)", "systemd.automount(5)"], 5,
     r"named after", None),
]
R2_DOCKER = [
    ("DK01", "s", "docker", "HEALTHCHECK", ["HEALTHCHECK", "Dockerfile reference"], 1, None, None),
    ("DK02", "g", "docker", "--mount=type=cache", ["Dockerfile reference"], 1, r"type=cache", None),
    ("DK03", "g", "docker", "COPY --from=", ["Dockerfile reference", "multi-stage", "Multi-stage"], 3, r"--from=", None),
    ("DK04", "s", "docker", "ONBUILD", ["ONBUILD"], 1, None, None),
    ("DK05", "s", "docker", "STOPSIGNAL", ["STOPSIGNAL"], 1, None, None),
    ("DK06", "g", "docker", "depends_on", ["Define services"], 3, r"depends_on", None),
    ("DK08", "g", "docker", "profiles", ["profiles", "Profiles"], 5, r"profiles", None),
    ("DK10", "g", "docker", "docker network create", ["docker network create"], 1, r"docker network create", None),
    ("DK13", "g", "docker", "ipam", ["networks", "Networks"], 3, r"ipam", None),
    ("DK15", "f", "docker", "Compose file reference", ["Compose file reference"], 1, None, None),
    ("DK16", "g", "docker", "# syntax=", ["Dockerfile reference"], 3, r"syntax=", None),
    ("DK17", "s", "docker", "ARG", ["ARG ", "ARG\t", "ARG  ("], 1, None, None),
    ("DK19", "g", "docker", "--profile", ["docker compose", "profiles"], 5, r"--profile", None),
    ("DK20", "g", "docker", "start_period", ["Workload specification", "Define services"], 3, r"start_period", None),
]
R2_PODMAN = [
    ("PM01", "g", "podman", "[Pod]", ["podman-systemd.unit(5)"], 1, r"\[Pod\]", None),
    ("PM02", "g", "podman", "PodmanArgs=", ["podman-systemd.unit(5)"], 1, r"PodmanArgs=", None),
    ("PM03", "g", "podman", "podman pod create", ["podman pod create"], 3, r"podman pod create", None),
    ("PM07", "g", "podman", "Volume=", ["podman-systemd.unit(5)"], 3, r"Volume=", None),
    ("PM08", "g", "podman", "[Build]", ["podman-systemd.unit(5)"], 1, r"\[Build\]", None),
    ("PM09", "g", "podman", "podman system migrate", ["podman system migrate"], 3, r"migrate", None),
    ("PM11", "f", "podman", "rootless", ["ootless"], 3, None, None),
    ("PM12", "g", "podman", "--userns=keep-id", ["podman run", "podman create", "podman"], 5, r"keep-id", None),
]
R2_HERD = [
    ("HD02", "g", "herd7", "acyclic", ["herd7"], 1, r"acyclic", None),
    ("HD05", "g", "herd7", "irreflexive", ["herd7"], 1, r"irreflexive", None),
    ("HD06", "f", "herdtools7", "aarch64.cat", ["aarch64.cat"], 1, None, None),
    ("HD08", "g", "herd7", "-mach", ["litmus7"], 1, r"-mach", None),
    ("HD09", "f", "herdtools7", "x86tso.cat", ["x86tso.cat"], 1, None, None),
    ("HD12", "g", "herd7", "-show", ["herd7"], 1, r"-show", None),
    ("HD13", "g", "herd7", "-cat", ["herd7"], 1, r"-cat", None),
]
R2_NS3 = [
    ("NS02", "g", "ns3", "PointToPointHelper", ["tutorial", "point-to-point"], 3, r"PointToPointHelper", None),
    ("NS03", "g", "ns3", "CsmaHelper", ["csma", "tutorial"], 3, r"CsmaHelper", None),
    ("NS04", "g", "ns3", "Ipv4AddressHelper", ["tutorial", "internet"], 3, r"Ipv4AddressHelper", None),
    ("NS05", "g", "ns3", "EnablePcapAll", ["tutorial", "tracing"], 3, r"EnablePcapAll", None),
    ("NS06", "g", "ns3", "AsciiTraceHelper", ["tutorial", "tracing"], 3, r"AsciiTraceHelper", None),
    ("NS07", "g", "ns3", "Simulator::Stop", ["tutorial", "manual", "events"], 3, r"Simulator::Stop", None),
    ("NS08", "g", "ns3", "MobilityHelper", ["mobility", "tutorial"], 3, r"MobilityHelper", None),
    ("NS09", "g", "ns3", "Config::Connect", ["tracing", "manual", "tutorial"], 3, r"Config::Connect", None),
    ("NS14", "g", "ns3", "NodeContainer", ["tutorial", "network"], 3, r"NodeContainer", None),
]
R2_ANSIBLE = [
    ("AN01", "s", "ansible", "ansible.builtin.copy", ["ansible.builtin.copy"], 1, None, None),
    ("AN02", "g", "ansible", "listen:", ["handlers"], 3, r"listen", None),
    ("AN03", "g", "ansible", "encrypt_string", ["vault"], 3, r"encrypt_string", None),
    ("AN05", "s", "ansible", "ansible.builtin.template", ["ansible.builtin.template"], 1, None, None),
    ("AN06", "s", "ansible", "ansible.posix.sysctl", ["ansible.posix.sysctl"], 1, None, None),
    ("AN07", "s", "ansible", "community.general.ufw", ["community.general.ufw"], 1, None, None),
    ("AN09", "g", "ansible", "daemon_reload", ["systemd"], 3, r"daemon_reload", None),
    ("AN12", "g", "ansible", "loop_control", ["loops"], 3, r"loop_control", None),
    ("AN14", "s", "ansible", "ansible.builtin.user", ["ansible.builtin.user"], 1, None, None),
    ("AN15", "g", "ansible", "become_method", ["privilege"], 3, r"become_method", None),
]
R2_MAN = [
    ("MN02", "g", "", "EPOLLONESHOT", ["epoll_ctl"], 3, r"EPOLLONESHOT", None),
    ("MN03", "f", "", "io_uring_prep_read", ["io_uring_prep_read"], 3, None, None),
    ("MN04", "g", "man2", "SA_SIGINFO", ["sigaction"], 3, r"SA_SIGINFO", None),
    ("MN05", "g", "man3", "PTHREAD_MUTEX_ERRORCHECK", ["pthread_mutexattr"], 3, r"PTHREAD_MUTEX_ERRORCHECK", None),
    ("MN06", "g", "man7", "SO_REUSEADDR", ["socket.7", "socket(7)"], 3, r"SO_REUSEADDR", None),
    ("MN07", "g", "man2", "MAP_ANONYMOUS", ["mmap.2", "mmap(2)"], 3, r"MAP_ANONYMOUS", None),
    ("MN08", "g", "man2", "PTRACE_SEIZE", ["ptrace.2", "ptrace(2)"], 3, r"PTRACE_SEIZE", None),
    ("MN10", "g", "man2", "SECCOMP_SET_MODE_FILTER", ["seccomp.2", "seccomp(2)"], 3, r"SECCOMP_SET_MODE_FILTER", None),
    ("MN11", "g", "man5", "/proc/pid/maps", ["proc_pid_maps"], 3, r"/proc/pid/maps", None),
    ("MN12", "g", "man5", "pid_max", ["proc_sys_kernel", "proc_sys"], 3, r"pid_max", None),
    ("MN13", "f", "", "sysfs", ["sysfs(5)", "sysfs.5"], 3, None, None),
    ("MN16", "s", "man", "signalfd", ["signalfd"], 1, None, None),
    ("MN17", "s", "man", "epoll_wait", ["epoll_wait"], 1, None, None),
    ("MN18", "g", "man2", "CLONE_PIDFD", ["clone.2", "clone(2)"], 3, r"CLONE_PIDFD", None),
    ("MN19", "g", "man2", "IORING_OP_READV", ["io_uring_enter"], 3, r"IORING_OP_READV", None),
    ("MN20", "g", "man7", "SIGRTMIN", ["signal.7", "signal(7)"], 3, r"SIGRTMIN", None),
    ("MN23", "g", "man2", "SECCOMP_RET_ERRNO", ["seccomp"], 3, r"SECCOMP_RET_ERRNO", None),
    ("MN25", "g", "man2", "IORING_OFF_SQ_RING", ["io_uring_setup"], 3, r"IORING_OFF_SQ_RING", None),
]
R2_BASH = [
    ("BA01", "g", "bash", "${parameter:-word}", ["bash"], 1, r"parameter:-word", None),
    ("BA03", "g", "bash", "mapfile", ["bash"], 1, r"mapfile", None),
    ("BA04", "g", "bash", "errtrace", ["bash"], 1, r"errtrace", None),
    ("BA05", "g", "bashguide", "Process Substitution", ["Process Substitution", "Input And Output", "Bash"], 3, r"Process Substitution", None),
    ("BA06", "g", "abs", "Here Documents", ["Here Documents"], 3, r"Here Documents", None),
    ("BA07", "g", "bash", "nameref", ["bash"], 1, r"nameref", None),
    ("BA08", "g", "bash", "PIPESTATUS", ["bash"], 1, r"PIPESTATUS", None),
    ("BA11", "g", "bash", "coproc", ["bash"], 1, r"coproc", None),
    ("BA12", "g", "bash", "extglob", ["bash"], 1, r"extglob", None),
    ("BA14", "g", "bash", "BASH_REMATCH", ["bash"], 1, r"BASH_REMATCH", None),
    ("BA15", "g", "bash", "{varname}", ["bash"], 1, r"\{varname\}", None),
]
R2_MAKE = [
    ("MK04", "g", "makefile-tutorial", "$^", ["Automatic Variables"], 3, r"\$\^", None),
    ("MK10", "g", "", "Static Pattern Rules", ["GNU Make manual"], 3, r"Static Pattern",
     ("scope", "GNU Make is not in the owner's list (2026-12); the tutorial's headings rank first")),
    ("MK11", "f", "", "GNU Make manual", ["GNU Make manual"], 3, None, None),
]
R2_CRYPTO = [
    ("CC02", "g", "cryptocoding", "memcmp", ["Compare secret"], 1, r"memcmp", None),
    ("CC04", "g", "cryptocoding", "explicit_bzero", ["Clean memory"], 1, r"explicit_bzero", None),
    ("CC05", "g", "cryptocoding", "/dev/urandom", ["randomness"], 1, r"urandom", None),
    ("CC07", "g", "cryptocoding", "table look-ups", ["table look-ups"], 1, r"table look-ups", None),
    ("CC08", "g", "cryptopals", "timing leak", ["iming"], 3, r"timing leak", None),
    ("CC10", "g", "man3", "explicit_bzero", ["bzero"], 3, r"explicit_bzero", None),
    ("CC12", "g", "man2", "getrandom", ["getrandom"], 3, r"getrandom", None),
]
R2_GLIBC = [
    ("GL02", "g", "glibc", "glibc.malloc.arena_max", ["Tunables"], 3, r"arena_max", None),
    ("GL03", "g", "glibc", "GLIBC_TUNABLES", ["Tunables"], 3, r"GLIBC_TUNABLES", None),
    ("GL04", "g", "glibc", "strlcpy", ["Copying", "String"], 3, r"strlcpy", None),
    ("GL05", "g", "glibc", "arc4random", ["andom"], 3, r"arc4random", None),
    ("GL10", "g", "glibc", "glibc.pthread.rseq", ["Tunables"], 3, r"rseq", None),
    ("GL11", "f", "glibc", "Tunables", ["Tunables"], 3, None, None),
    ("GL13", "g", "glibc", "explicit_bzero", ["Erasing Sensitive Data", "explicit_bzero"], 3, r"explicit_bzero", None),
]
R2_BOOKS = [
    ("BK02", "g", "c10k", "epoll", ["C10K"], 1, r"epoll", None),
    ("BK03", "g", "coding-for-ssds", "write amplification", ["Part"], 3, r"[Ww]rite amplification", None),
    ("BK04", "g", "hpbn", "Nagle", ["Chapter", "TCP"], 3, r"Nagle", None),
    ("BK05", "g", "game-networking", "Lag Compensation", ["Lag Compensation"], 1, r"[Ll]ag [Cc]ompensation", None),
    ("BK07", "g", "perf-wiki", "perf record", ["perf record", "Tutorial"], 3, r"perf record", None),
    ("BK09", "g", "cryptopals", "PKCS#7", ["PKCS#7"], 3, r"PKCS#7", None),
    ("BK11", "g", "build-your-own-docker", "chroot", ["build-your-own-docker", "Docker"], 3, r"chroot", None),
    ("BK13", "g", "build-your-own-sqlite", "varint", ["sqlite", "SQLite"], 3, r"varint", None),
    ("BK15", "g", "makefile-tutorial", "Pattern Rules", ["Pattern Rules"], 1, r"Pattern Rules", None),
]
R2_LKL = [
    ("LK02", "g", "lkl", "lkl_start_kernel", ["lkl", "LKL"], 3, r"lkl_start_kernel", None),
    ("LK06", "g", "maskray-linker", "IFUNC", ["indirect function"], 3, r"IFUNC", None),
    ("LK08", "g", "maskray-linker", "copy relocation", ["Copy relocations"], 3, r"[Cc]opy relocation", None),
    ("LK11", "g", "maskray-linker", "TLSDESC", ["thread-local"], 3, r"TLSDESC", None),
]

R2_ALL = (R2_SYSTEMD + R2_DOCKER + R2_PODMAN + R2_HERD + R2_NS3 + R2_ANSIBLE + R2_MAN + R2_BASH + R2_MAKE
          + R2_CRYPTO + R2_GLIBC + R2_BOOKS + R2_LKL)
_R2DATA = None


def r2_data():
    global _R2DATA
    if _R2DATA is None:
        render_man_pages()
        _R2DATA = R2Data(R2_ALL)
    return _R2DATA


class R2Lookups(unittest.TestCase):
    """Round 2: every lookup of the systems projects through the picker's own code path."""


_r2_need = r2_need_factory(r2_have)
for _row in R2_ALL:
    _lid, _k, _s, _q, _e, _n, _ln, _gap = _row
    setattr(R2Lookups, "test_%s_%s" % (_lid, re.sub(r"\W+", "_", _q)[:40]),
            r2_make(_lid, _k, _s, _q, _e, _n, _ln, _gap, r2_data, _r2_need))


class R2Negative(unittest.TestCase):
    """Made-up names give 'No match', scopes never leak, odd input is safe."""

    def _rows(self, q, set_):
        d = R2Data([("neg", "g", set_, q, [], 1, None, None)])
        return d.rows("g", set_, q)

    def test_made_up_names_find_nothing(self):
        for set_, q in (("systemd", "zzqxRestartQuux="), ("docker", "zzqxNoSuchInstr"), ("man2", "zzqxNoSuchSyscall42"),
                        ("ansible", "zzqx.builtin.nothing"), ("herd7", "zzqxcat")):
            with self.subTest(set=set_):
                if not r2_have(set_):
                    self.skipTest("not on disk")
                self.assertEqual([], self._rows(q, set_))

    def test_scoped_grep_does_not_leak(self):
        for set_, q, foreign in (("podman", "ExecStart=", "[systemd]"), ("docker", "ExecStart=", "[systemd]"),
                                 ("herd7", "fence", "[maskray")):
            with self.subTest(set=set_):
                if not r2_have(set_):
                    self.skipTest("not on disk")
                rows = self._rows(q, set_)
                self.assertFalse([r for r in rows if r[0].startswith(foreign)], rows[:3])

    def test_odd_input_is_safe(self):
        for q in ("-cat", "--profile", "${!prefix*}", "{varname}", "[Pod]", "PE32+", "a\\b", "“quoted”", " " * 3, "x" * 300):
            with self.subTest(q=q[:20]):
                rows = self._rows(q, "systemd")
                self.assertFalse([r for r in rows if r[0].startswith("rg:")], rows[:2])


class R2Live(unittest.TestCase):
    """The real pickers in tmux for one lookup per picker kind: rows shown,
    Enter lands on the hit's line, ctrl-g (the page's back key) resumes the
    picker with its query. Latency is recorded, never asserted (load ~200).
    DOCS_TMUX_TESTS=1 enables it."""

    CASES = [
        ("DocsGrep systemd", "RestartSteps=", r"systemd\.service\(5\)", r"RestartSteps="),
        ("DocsSymbol docker", "HEALTHCHECK", r"^HEALTHCHECK\b", r"HEALTHCHECK"),
        ("DocsFile systemd", "tmpfiles.d", r"tmpfiles\.d\(5\)", None),
        ("DocsGrep man2", "PTRACE_SEIZE", r"ptrace", r"PTRACE_SEIZE"),
    ]

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("DOCS_TMUX_TESTS") or not shutil.which("tmux"):
            raise unittest.SkipTest("DOCS_TMUX_TESTS=1 runs the live pickers")
        import test_navigation as nav
        cls.tmp = tempfile.mkdtemp(prefix="r2s", dir="/tmp")  # short: a unix socket path is <= 108 bytes
        cls.p = nav.Pane("r2sys", cls.tmp)
        cls.p.wait(lambda: cls.p.state(), 90, 0.5)
        cls.lat = []

    @classmethod
    def tearDownClass(cls):
        cls.p.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        if cls.lat:
            print("\nR2Live latency (ms, keystroke -> rows): %s" % cls.lat)

    def test_cases(self):
        p = self.p
        for cmd, q, want, line in self.CASES:
            with self.subTest(cmd=cmd, q=q):
                for _ in range(3):
                    p.keys("Escape")
                    time.sleep(0.2)
                p.cmd(cmd)
                self.assertTrue(p.wait_picker(120), ":%s opened no picker" % cmd)
                p.type(q)
                t0 = time.monotonic()
                pk = p.wait_rows(q, 90)
                self.lat.append(round((time.monotonic() - t0) * 1000))
                self.assertTrue(pk, ":%s %r showed no rows" % (cmd, q))
                r = next((i for i, row in enumerate(pk["rows"]) if re.search(want, row)), None)
                self.assertIsNotNone(r, "%r not among %s" % (want, pk["rows"][:5]))
                p.select_index(r)
                st = p.state()
                p.keys("Enter")
                res = p.wait_settle(90, old_picker_buf=st.get("buf"), old_prompt=pk["prompt"])
                self.assertTrue(res and res[0] == "page", "Enter opened %s" % (res and res[0]))
                if line:
                    self.assertRegex(p.state().get("cur", ""), line)
                p.keys("C-g")
                back = p.wait_picker(60)
                self.assertTrue(back and back["query"] == q, "ctrl-g did not resume the picker with %r: %s"
                                % (q, back and back["query"]))


# Menus (every level the projects walked): (route, prompt, typed, wanted row prefix, rank bound, gap)
#   the rows and fzf options are the ones the real picker was handed (fzf_exec recorded, PICK_LUA),
#   filtered with exactly those options.
R2_MENU = [
    (['vim.cmd("Docs systemd")', "Man: unit and configuration files (5)"], "Man: unit and configuration files (5)> ",
     "systemd.mount", "systemd.mount(5)", 1, None),
    (['vim.cmd("Docs systemd")', "Man: concepts, directives index and syntax (7)"],
     "Man: concepts, directives index and syntax (7)> ", "systemd.directives", "systemd.directives(7)", 1, None),
    (['vim.cmd("Docs docker")', "Networking"], "Networking> ", "Bridge network driver", "Bridge network driver", 1, None),
    (['vim.cmd("Docs docker")', "CLI reference"], "CLI reference> ", "docker network create", "docker network create", 1, None),
    (['vim.cmd("Docs docker")', "CLI reference"], "CLI reference> ", "docker buildx build", "docker buildx build", 3,
     ("rank", "multi-word query in a 567-row menu: --exact splits it into AND terms, every 'docker buildx *' row "
              "matches 'build' and the shortest wins; the row that IS the typed phrase is row 29 "
              "(search: rank a row containing the whole typed phrase - or starting with it - first)")),
    (['vim.cmd("Docs podman")', "Commands"], "Commands> ", "podman kube generate", "podman kube generate", 1, None),
    (['vim.cmd("Docs podman")', "Reference"], "Reference> ", "Quadlet", "podman-systemd.unit(5)", 1, None),
    (['vim.cmd("Docs manpages")', "POSIX"], "man posix> ", "pthread_create", "pthread_create(3posix)", 1, None),
    (['vim.cmd("Docs manpages")', "System administration"], "man 8> ", "sysctl", "sysctl(8)", 1, None),
    (['vim.cmd("Docs manpages")', "System calls"], "man 2> ", "epoll_create1", "epoll_create", 2, None),
    (['vim.cmd("Docs ns3")', "ns-3.48"], "ns-3.48> ", "Tutorial", "Tutorial", 1, None),
    (['vim.cmd("Docs ns3")'], "ns-3 version> ", "3.47", "ns-3.47", 1, None),
    (['vim.cmd("Docs ansible")', "stable-2.19"], "stable-2.19> ", "Modules", "Modules: ansible.builtin", 1, None),
    (['vim.cmd("Docs glibc")', "glibc-2.39"], "glibc-2.39> ", "Explore source", "Explore source", 1, None),
    (['vim.cmd("Docs herd7")'], "herd7 manual> ", "litmus7", "litmus7: running litmus tests", 1, None),
    (['vim.cmd("Docs cryptocoding")'], "Cryptocoding> ", "constant time", "Compare secret strings in constant time", 1, None),
    (['vim.cmd("Docs maskray-linker")'], "MaskRay> ", "thread-local", "All about thread-local storage", 1, None),
    (['vim.cmd("Docs lkl")'], "LKL> ", "API headers", "API headers", 1, None),
]
_R2MENUS = None


def r2_menus():
    global _R2MENUS
    if _R2MENUS is None:
        routes = []
        for m in R2_MENU:
            if m[0] not in routes:
                routes.append(m[0])
        out = nvim_lua(PICK_LUA.replace("ROUTES", json.dumps(json.dumps(routes))), timeout=1800)
        _R2MENUS = json.loads(out[out.index("{"):]) if "{" in out else {}
    return _R2MENUS


def shown_prompt(p):
    """A prompt as the picker shows it (lua/config/docs/search.lua: wider than
    40 columns, cut at a word near 31 characters and ended with an ellipsis)."""
    if len(p) <= 40:
        return p
    body = re.sub(r">\s*$", "", p)[:31]
    m = re.match(r"^(.*\S)\s+\S*$", body)
    body = re.sub(r"[\s,;:(+/-]+$", "", m.group(1) if m else body)
    return body + "\u2026> "


def _r2_menu_test(i, route, prompt, typed, want, n, gap):
    def t(self):
        if not FZF:
            self.skipTest("fzf not installed")
        pk = r2_menus().get(prompt) or r2_menus().get(shown_prompt(prompt))
        self.assertIsNotNone(pk, "picker %r not reached by %s; reached: %s" % (prompt, route, sorted(r2_menus())[:12]))
        got = r2_fzf(pk["rows"], typed, pk.get("opts") or {})
        r = next((k for k, row in enumerate(got, 1) if row.startswith(want)), 0)
        self.assertTrue(0 < r <= n, "%s%s: %r is row %d of %d (want <= %d)%s; first: %s"
                        % (prompt, typed, want, r, len(got), n, (" - %s: %s" % gap) if gap else "", got[:4]))
    return expectedFailure_if(gap)(t)


class R2Menus(unittest.TestCase):
    """Round 2: each menu level the projects walked lists the wanted row first."""


for _i, _m in enumerate(R2_MENU):
    setattr(R2Menus, "test_%02d_%s" % (_i, re.sub(r"\W+", "_", _m[1] + _m[2])[:50]), _r2_menu_test(_i, *_m))


if __name__ == "__main__":
    unittest.main()
