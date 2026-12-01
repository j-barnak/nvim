"""Task-simulation regression tests, round 2: fuzzing.

AFL++ in every mode with its companion repos (qemuafl, unicornafl, QEMU-Nyx,
libnyx, packer, qemu-libafl-bridge, coresight-trace, grammar-mutator,
KVM-Nyx), kAFL, What The Fuzz, syzkaller, Nyx and the fuzzing books. The
LibAFL projects (in-process, forkserver + Launcher, QEMU/Nyx/custom
components) are the "Round 2" section of test_tasks_libafl.py.

Projects (each lookup was typed into the REAL picker in tmux first;
scratchpad/reports/tasksim_fuzzing.md has the per-lookup table with latency,
rank, preview, landing line and D/back):
  AflCore      P1 afl-clang-fast/lto, persistent mode (__AFL_LOOP, shared-memory
               testcases), deferred forkserver, CmpLog, laf-intel, dictionaries
               (AFL_LLVM_DICT2FILE, -x), env vars, afl-cmin/tmin/plot, -M/-S
  AflBinOnly   P2 QEMU mode, Unicorn mode (unicornafl), Frida mode, Nyx mode,
               CoreSight, qemu-libafl-bridge
  AflCustom    P3 custom mutator C API, Python module, grammar mutator
  Kafl         P7 a kAFL agent (hypercall API) and kafl.yaml
  Wtf          P8 a wtf fuzzer module, backends, master/fuzz nodes, linux_mode
  Syzkaller    P9 a syzlang description, make extract/generate, manager config
  Nyx          P10 Nyx VM / packer / libnyx / KVM-Nyx snapshot setup
  Books        P11 study sessions in the fuzzing books

Each lookup is (id, picker, set, query, expected row fragments, rank bound, gap):
  picker  g = :DocsGrep <set>   (M._grep_pipeline: the ranked rows the picker shows)
          G = :DocsGrep!        (the whole library)
          f = :DocsFile <set>   (M._file_entries + fzf --filter with the picker's options)
          s = :DocsSymbol <set> (M.symbols(set) rows + fzf --filter with M._SYMBOL_FZF)
  gap     None: must pass.
          (owner, why): a defect routed to that owner (search, build, content);
          expectedFailure until the fix lands (then "unexpected success" is the
          signal to drop the marker).
          ("upstream", where): not in the project's documentation at all.
Rows of frozen web sets are labelled "W[<set>] <page title>" (from every
index.tsv, whatever column holds the URL).

The tmux class runs with DOCS_TMUX_TESTS=1 (one nvim; no latency bounds: the
machine this was written on ran at load ~200; latencies are in the report).
"""
import hashlib
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

import test_tasks_libafl as TL

CONFIG = TL.CONFIG
DATA = TL.DATA
FROZEN = TL.FROZEN
AFLPP = os.path.join(DATA, "aflpp", "v5.03c")
NEED = {
    "aflpp": AFLPP,
    "unicornafl": os.path.join(DATA, "unicornafl", "2.1.0"),
    "coresight-trace": os.path.join(DATA, "coresight-trace", "master"),
    "qemu-libafl-bridge": os.path.join(DATA, "qemu-libafl-bridge", "master"),
    "grammar-mutator": os.path.join(DATA, "grammar-mutator", "master"),
    "kafl": os.path.join(FROZEN, "kafl-docs"),
    "wtf": os.path.join(DATA, "wtf", "v0.5.8"),
    "wtf-articles": os.path.join(FROZEN, "wtf-articles"),
    "syzkaller": os.path.join(DATA, "syzkaller", "master"),
    "syzkaller-articles": os.path.join(FROZEN, "syzkaller-articles"),
    "nyx": os.path.join(DATA, "nyx", "master"),
    "nyx-packer": os.path.join(DATA, "nyx-packer", "master"),
    "libnyx": os.path.join(DATA, "libnyx", "master"),
    "kvm-nyx": os.path.join(DATA, "kvm-nyx", "master"),
    "snapshot-fuzzer": os.path.join(FROZEN, "snapshot-fuzzer"),
    "fuzzing-bitdefender": os.path.join(FROZEN, "fuzzing-bitdefender"),
    "fuzzingbook": os.path.join(FROZEN, "fuzzingbook"),
    "afl-under-the-hood": os.path.join(FROZEN, "afl-under-the-hood"),
    "aflpp-articles": os.path.join(FROZEN, "aflpp-articles"),
    "fuzzing-made-easy": os.path.join(FROZEN, "fuzzing-made-easy"),
    "testing-handbook": os.path.join(FROZEN, "testing-handbook"),
    "fuzzing-101-libafl": os.path.join(FROZEN, "fuzzing-101-libafl"),
}

# ════════════════════════════════════════════════════════════════════════════
# The lookups
# ════════════════════════════════════════════════════════════════════════════
AFL_CORE = [
    ('A01', 'f', 'aflpp', 'lto', ['instrumentation/README.lto.md'], 1, None),
    ('A02', 'g', 'aflpp', 'afl-clang-lto', ['instrumentation/README.lto.md'], 3, None),
    ('A03', 'f', 'aflpp', 'persistent mode', ['instrumentation/README.persistent_mode.md'], 1, None),
    ('A04', 'g', 'aflpp', '__AFL_FUZZ_TESTCASE_BUF', ['README.persistent_mode.md'], 1, None),
    ('A05', 'g', 'aflpp', '__AFL_LOOP', ['README.persistent_mode.md'], 1, None),
    ('A06', 'g', 'aflpp', 'deferred initialization', ['README.persistent_mode.md'], 2, None),
    ('A07', 'g', 'aflpp', '__AFL_INIT', ['README.persistent_mode.md'], 2, None),
    ('A08', 'g', 'aflpp', 'AFL_LLVM_CMPLOG', ['README.cmplog.md', 'env_variables.md'], 2, None),
    ('A09', 'f', 'aflpp', 'cmplog', ['instrumentation/README.cmplog.md'], 1, None),
    ('A10', 'g', 'aflpp', 'AFL_LLVM_LAF_ALL', ['env_variables.md', 'README.laf-intel.md', 'fuzzing_in_depth.md'], 3, None),
    ('A11', 'g', 'aflpp', 'AFL_LLVM_DICT2FILE', ['env_variables.md', 'README.llvm.md', 'fuzzing_in_depth.md'], 2, None),
    ('A12', 'f', 'aflpp', 'dictionaries', ['dictionaries/README.md'], 1, None),
    ('A13', 'g', 'aflpp', 'AFL_SKIP_CPUFREQ', ['env_variables.md'], 2, None),
    ('A14', 'g', 'aflpp', 'AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES', ['env_variables.md'], 2, None),
    ('A15', 'g', 'aflpp', 'AFL_USE_ASAN', ['env_variables.md'], 2, None),
    ('A16', 'g', 'aflpp', 'afl-cmin', ['fuzzing_in_depth.md', 'env_variables.md:1252'], 5, None),
    ('A17', 'g', 'aflpp', 'afl-tmin', ['fuzzing_in_depth.md'], 3, None),
    ('A18', 'g', 'aflpp', 'afl-plot', ['afl-fuzz_approach.md', 'fuzzing_in_depth.md', 'plot_ui/README.md'], 3, None),
    ('A19', 'g', 'aflpp', '-M main', ['fuzzing_in_depth.md'], 2, None),
    ('A20', 'g', 'aflpp', 'AFL_FINAL_SYNC', ['env_variables.md', 'fuzzing_in_depth.md'], 2, None),
    ('A21', 'g', 'aflpp', 'AFL_LLVM_ALLOWLIST', ['README.instrument_list.md'], 2, None),
    ('A22', 'g', 'aflpp', 'afl-system-config', ['fuzzing_in_depth.md', 'INSTALL.md'], 2, None),
    ('A23', 'g', 'aflpp', 'AFL_LLVM_INSTRUMENT', ['env_variables.md'], 2, None),
    ('A24', 'G', '*', 'AFL_TMPDIR', ['aflpp/v5.03c/docs/env_variables.md', 'aflpp/v5.03c/docs/fuzzing_in_depth.md'], 3, None),
    ('A25', 's', 'aflpp', 'AFL_MAP_SIZE', ['AFL_MAP_SIZE'], 1, ('build', 'no :DocsSymbol index for AFL++: the 300+ env vars of include/envs.h and the afl_custom_* API have no symbol rows')),
]

AFL_BINONLY = [
    ('B01', 'f', 'aflpp', 'binary-only', ['docs/fuzzing_binary-only_targets.md'], 1, ('search', ':DocsFile ranks three READMEs whose TITLE says binary-only above the file NAMED fuzzing_binary-only_targets.md')),
    ('B02', 'f', 'aflpp', 'qemu_mode', ['qemu_mode/README.md'], 1, ('search', ':DocsFile lists non-doc files (QEMUAFL_VERSION) and sub-READMEs before qemu_mode/README.md')),
    ('B03', 'g', 'aflpp', 'AFL_ENTRYPOINT', ['qemu_mode/README.md', 'fuzzing_binary-only_targets.md', 'env_variables.md'], 2, None),
    ('B04', 'g', 'aflpp', 'AFL_QEMU_PERSISTENT_ADDR', ['env_variables.md', 'qemu_mode/README.persistent.md'], 2, None),
    ('B05', 'g', 'aflpp', 'AFL_QEMU_PERSISTENT_GPR', ['qemu_mode/README.persistent.md', 'env_variables.md'], 2, None),
    ('B06', 'g', 'aflpp', 'AFL_COMPCOV_LEVEL', ['env_variables.md', 'qemu_mode/README.md', 'libcompcov/README.md'], 2, None),
    ('B07', 'f', 'aflpp', 'frida', ['frida_mode/README.md'], 1, ('search', ':DocsFile lists frida.map and test output (frida_stderr.txt) before frida_mode/README.md')),
    ('B08', 'g', 'aflpp', 'AFL_FRIDA_PERSISTENT_ADDR', ['frida_mode/README.md', 'env_variables.md'], 2, None),
    ('B09', 'g', 'aflpp', 'AFL_FRIDA_INST_RANGES', ['frida_mode/README.md'], 2, None),
    ('B10', 'f', 'aflpp', 'unicorn', ['unicorn_mode/README.md'], 1, ('search', ':DocsFile lists UNICORNAFL_VERSION and sample inputs; README second')),
    ('B11', 'g', 'unicornafl', 'uc_afl_fuzz', ['Readme.md'], 1, None),
    ('B12', 'g', 'unicornafl', 'place_input_callback', ['Readme.md', 'bindings/rust/README.md'], 1, None),
    ('B13', 'f', 'aflpp', 'nyx', ['nyx_mode/README.md'], 1, None),
    ('B14', 'g', 'aflpp', 'AFL_NYX_AUX_SIZE', ['nyx_mode/README.md'], 1, None),
    ('B15', 'g', 'aflpp', 'build_nyx_support', ['nyx_mode/README.md'], 1, None),
    ('B16', 'f', 'aflpp', 'coresight', ['coresight_mode/README.md'], 1, None),
    ('B17', 'g', 'coresight-trace', 'coresight-trace', ['README.md'], 1, None),
    ('B18', 'g', 'qemu-libafl-bridge', 'libafl_qemu', ['README.md'], 1, None),
    ('B19', 'g', 'aflpp', 'AFL_INST_LIBS', ['env_variables.md', 'qemu_mode/README.md'], 2, None),
    ('B20', 'G', '*', 'uc_afl_fuzz', ['unicornafl/2.1.0/Readme.md'], 3, None),
]

AFL_CUSTOM = [
    ('C01', 'f', 'aflpp', 'custom mutators', ['docs/custom_mutators.md'], 1, None),
    ('C02', 'g', 'aflpp', 'afl_custom_fuzz', ['docs/custom_mutators.md'], 1, ('search', 'a passing mention in env_variables.md:711 ranks above the prototype block in docs/custom_mutators.md')),
    ('C03', 'g', 'aflpp', 'afl_custom_init', ['docs/custom_mutators.md'], 1, None),
    ('C04', 'g', 'aflpp', 'afl_custom_post_process', ['docs/custom_mutators.md'], 1, ('search', 'qemu_mode/README.md and Changelog.md rank above the API list in docs/custom_mutators.md:54')),
    ('C05', 'g', 'aflpp', 'afl_custom_queue_get', ['docs/custom_mutators.md'], 1, ('search', "Changelog.md:396 ('fix for afl_custom_queue_get') ranks above the API list in docs/custom_mutators.md:60")),
    ('C06', 'g', 'aflpp', 'afl_custom_describe', ['docs/custom_mutators.md'], 1, ('search', 'Changelog.md:1155 ranks above the API list in docs/custom_mutators.md:53')),
    ('C07', 'g', 'aflpp', 'AFL_CUSTOM_MUTATOR_LIBRARY', ['docs/custom_mutators.md', 'env_variables.md', 'custom_mutators/README.md', 'fuzzing_in_depth.md'], 3, None),
    ('C08', 'g', 'aflpp', 'AFL_CUSTOM_MUTATOR_ONLY', ['docs/custom_mutators.md', 'env_variables.md'], 2, None),
    ('C09', 'g', 'aflpp', 'AFL_PYTHON_MODULE', ['docs/custom_mutators.md', 'env_variables.md'], 2, None),
    ('C10', 'f', 'aflpp', 'mutators examples', ['custom_mutators/examples/README.md'], 1, None),
    ('C11', 'f', 'grammar-mutator', 'customizing', ['doc/customizing-grammars.md'], 1, None),
    ('C12', 'g', 'grammar-mutator', 'ENABLE_TESTING', ['doc/building-grammar-mutator.md'], 1, None),
    ('C13', 'g', 'grammar-mutator', 'grammar_generator', ['README.md', 'building-grammar-mutator.md'], 2, None),
    ('C14', 'g', 'grammar-mutator', 'AFL_CUSTOM_MUTATOR_LIBRARY', ['README.md'], 1, None),
    ('C15', 'f', 'aflpp', 'grammar_mutator', ['custom_mutators/grammar_mutator/README.md'], 1, ('search', ':DocsFile lists GRAMMAR_VERSION before the README')),
    ('C16', 'g', 'aflpp', 'dictionary', ['dictionaries/README.md', 'fuzzing_in_depth.md', 'target_intelligence/README.md', 'afl-fuzz_approach.md'], 5, None),
]

KAFL = [
    ('K01', 'f', 'kafl', 'hypercall', ['Hypercall API'], 1, None),
    ('K02', 'g', 'kafl', 'HYPERCALL_KAFL_ACQUIRE', ['Hypercall API'], 1, None),
    ('K03', 'g', 'kafl', 'HYPERCALL_KAFL_NEXT_PAYLOAD', ['Hypercall API'], 1, None),
    ('K04', 'g', 'kafl', 'GET_PAYLOAD', ['Hypercall API'], 1, None),
    ('K05', 'g', 'kafl', 'SUBMIT_PANIC', ['Hypercall API'], 1, None),
    ('K06', 'f', 'kafl', 'fuzzer configuration', ['Fuzzer Configuration'], 1, None),
    ('K07', 'g', 'kafl', 'abort_time', ['Fuzzer Configuration'], 1, None),
    ('K08', 'g', 'kafl', 'kafl fuzz', ['Fuzzer Configuration', 'kAFL workflow', 'Fuzzing campaign', 'Concepts'], 3, None),
    ('K09', 'g', 'kafl', 'kafl debug', ['Exploring campaign results', 'Fuzzer Configuration'], 2, None),
    ('K10', 'f', 'kafl', 'workdir', ['kAFL Workdir'], 1, None),
    ('K11', 'f', 'kafl', 'dvkm', ['DVKM'], 2, None),
    ('K12', 'g', 'kafl', 'kafl gui', ['User Interface'], 2, None),
    ('K13', 'f', 'kafl', 'building the agent', ['Building the agent'], 1, None),
    ('K14', 'g', 'kafl', 'ptdump_path', ['Fuzzer Configuration'], 1, None),
    ('K15', 'f', 'kafl', 'installation', ['Installation'], 1, None),
]

WTF = [
    ('W01', 'g', 'wtf', 'InsertTestcase', ['README.md'], 1, None),
    ('W02', 'g', 'wtf', 'Mutator_t', ['README.md'], 1, None),
    ('W03', 'g', 'wtf', 'regs.json', ['README.md'], 1, None),
    ('W04', 'g', 'wtf', '--runs', ['README.md'], 1, None),
    ('W05', 'g', 'wtf', '--edges', ['README.md'], 1, None),
    ('W06', 'g', 'wtf', 'bochscpu', ['README.md'], 1, None),
    ('W07', 'g', 'wtf', '--backend=kvm', ['linux_mode/README.md'], 1, None),
    ('W08', 'f', 'wtf', 'linux_mode', ['linux_mode/README.md'], 1, ('search', ':DocsFile lists NOTICE/LICENSE/scripts of linux_mode before linux_mode/README.md (rank 9)')),
    ('W09', 'g', 'wtf', 'symbol-store.json', ['README.md'], 2, None),
    ('W10', 'g', 'wtf', 'Minseting a corpus', ['README.md'], 1, None),
    ('W11', 'g', 'wtf', 'Tenet', ['README.md'], 1, None),
    ('W12', 'g', 'wtf', 'fuzzbkpt', ['linux_mode/README.md'], 1, None),
    ('W13', 'g', 'wtf-articles', 'snapshot', ['W[wtf-articles]'], 1, None),
    ('W14', 'f', 'wtf-articles', 'rdpegfx', ['RDPEGFX'], 1, None),
    ('W15', 'g', 'wtf', 'Target_t', ['README.md'], 1, None),
]

SYZ = [
    ('Z01', 'f', 'syzkaller', 'syscall descriptions syntax', ['docs/syscall_descriptions_syntax.md'], 1, None),
    ('Z02', 'g', 'syzkaller', 'resource fd[int32]', ['syscall_descriptions_syntax.md'], 1, None),
    ('Z03', 'g', 'syzkaller', 'ptr[in', ['syscall_descriptions_syntax.md'], 1, None),
    ('Z04', 'g', 'syzkaller', 'len[buf]', ['syscall_descriptions_syntax.md', 'syscall_descriptions.md'], 2, None),
    ('Z05', 'g', 'syzkaller', 'make extract', ['syscall_descriptions_syntax.md', 'syscall_descriptions.md', 'contributing.md'], 2, None),
    ('Z06', 'g', 'syzkaller', 'syz-sysgen', ['syscall_descriptions.md'], 2, None),
    ('Z07', 'g', 'syzkaller', 'enable_syscalls', ['syscall_descriptions.md', 'kfuzztest.md', 'syz_verifier.md'], 3, None),
    ('Z08', 'f', 'syzkaller', 'configuration', ['docs/configuration.md'], 1, None),
    ('Z09', 'g', 'syzkaller', 'kernel_obj', ['configuration.md', 'setup_ubuntu-host_qemu-vm_x86-64-kernel.md', 'linux/setup'], 3, None),
    ('Z10', 'f', 'syzkaller', 'qemu x86-64', ['linux/setup_ubuntu-host_qemu-vm_x86-64-kernel.md'], 1, None),
    ('Z11', 'g', 'syzkaller', 'CONFIG_KCOV', ['kernel_configs.md', 'setup', 'kfuzztest.md'], 3, None),
    ('Z12', 'g', 'syzkaller', 'syz-repro', ['reproducing_crashes.md', 'strace.md:37'], 3, None),
    ('Z13', 'f', 'syzkaller', 'pseudo syscalls', ['docs/pseudo_syscalls.md'], 1, None),
    ('Z14', 'g', 'syzkaller', 'syz-execprog', ['reproducing_crashes.md', 'executing_syzkaller_programs'], 3, None),
    ('Z15', 'g', 'syzkaller', 'ioctl$', ['syscall_descriptions.md', 'syscall_descriptions_syntax.md', 'program_syntax.md'], 3, None),
    ('Z16', 'g', 'syzkaller-articles', 'syz-manager', ['W[syzkaller-articles]'], 1, None),
    ('Z17', 'f', 'syzkaller-articles', 'driver fuzzing', ['Driver Fuzzing'], 1, None),
    ('Z18', 'g', 'syzkaller', 'bin/syz-manager -config', ['setup', 'usage.md', 'README.md'], 3, None),
]

NYX = [
    ('N01', 'f', 'nyx', 'aflplusplus', ['docs/02-AFLplusplus-Nyx.md'], 1, None),
    ('N02', 'f', 'nyx', 'nyx vms', ['docs/01-Nyx-VMs.md'], 1, None),
    ('N03', 'g', 'nyx', 'nyx_packer.py', ['01-Nyx-VMs.md'], 1, None),
    ('N04', 'g', 'nyx', 'Pre-Snapshot', ['01-Nyx-VMs.md'], 1, None),
    ('N05', 'g', 'nyx-packer', 'Nyx-Packer', ['README.md'], 1, None),
    ('N06', 'g', 'libnyx', 'libnyx', ['README.md'], 1, None),
    ('N07', 'g', 'kvm-nyx', 'Intel-PT', ['README.md'], 1, None),
    ('N08', 'g', 'aflpp', 'AFL_NYX_REUSE_SNAPSHOT', ['nyx_mode/README.md'], 1, None),
    ('N09', 'g', 'kafl', 'kAFL/Nyx Hypercall API', ['Hypercall API'], 1, None),
    ('N10', 'f', 'snapshot-fuzzer', 'snapshots', ['Snapshots, Code-Coverage'], 1, None),
    ('N11', 'g', 'snapshot-fuzzer', 'Bochs', ['W[snapshot-fuzzer]'], 1, None),
    ('N12', 'g', 'nyx', 'nyx.ini', ['01-Nyx-VMs.md'], 1, None),
    ('N13', 'f', 'fuzzing-bitdefender', 'bitdefender', ['BitDefender'], 1, None),
    ('N14', 'G', '*', 'KVM-Nyx', ['kvm-nyx/master/README.md', 'nyx/master'], 5, None),
]

BOOKS = [
    ('R01', 'f', 'fuzzingbook', 'greybox', ['Greybox Fuzzing'], 1, None),
    ('R02', 'g', 'fuzzingbook', 'GreyboxFuzzer', ['W[fuzzingbook] Greybox Fuzzing'], 1, None),
    ('R03', 'f', 'fuzzingbook', 'reducing', ['Reducing Failure-Inducing Inputs'], 1, None),
    ('R04', 'g', 'fuzzingbook', 'delta debugging', ['Reducing Failure-Inducing Inputs'], 2, None),
    ('R05', 'f', 'fuzzingbook', 'grammars', ['Fuzzing with Grammars'], 2, None),
    ('R06', 'f', 'afl-under-the-hood', 'forkserver', ['Initialization and Forkserver'], 1, None),
    ('R07', 'g', 'afl-under-the-hood', '__afl_area_ptr', ['W[afl-under-the-hood]'], 1, None),
    ('R08', 'f', 'afl-under-the-hood', 'persistent', ['Persistent Mode'], 1, None),
    ('R09', 'g', 'aflpp-articles', 'libxml2', ['W[aflpp-articles]'], 1, None),
    ('R10', 'f', 'aflpp-articles', 'qemu mode', ['QEMU mode workflow'], 1, None),
    ('R11', 'f', 'fuzzing-made-easy', 'golibafl', ['GoLibAFL'], 1, None),
    ('R12', 'g', 'fuzzing-made-easy', 'LLVMFuzzerTestOneInput', ['W[fuzzing-made-easy]'], 1, None),
    ('R13', 'f', 'testing-handbook', 'libafl', ['LibAFL'], 1, None),
    ('R14', 'g', 'testing-handbook', 'cargo fuzz', ['W[testing-handbook]'], 1, None),
    ('R15', 'f', 'testing-handbook', 'fuzzing dictionary', ['Fuzzing dictionary'], 1, None),
    ('R16', 'f', 'fuzzing-101-libafl', 'part v', ['Part V'], 2, None),
    ('R17', 'g', 'fuzzingbook', 'power schedule', ['Greybox Fuzzing'], 2, None),
    ('R18', 'f', 'testing-handbook', 'snapshot', ['Snapshot Fuzzing'], 1, None),
]

PROJECTS = (("AflCore", AFL_CORE), ("AflBinOnly", AFL_BINONLY), ("AflCustom", AFL_CUSTOM), ("Kafl", KAFL),
            ("Wtf", WTF), ("Syzkaller", SYZ), ("Nyx", NYX), ("Books", BOOKS))
ALL = [r for _n, rows in PROJECTS for r in rows]

KIND = {"g": "grep", "G": "grep", "f": "file", "s": "sym"}

# negative cases, scope and query-shape checks (raw = the command's own output)
LONG = ("afl-fuzz persistent mode shared memory " * 10)[:300]
NEG = {
    "none": TL.Q("raw", "aflpp", "Zq9xNoSuchAflEnvVar"),
    "none_all": TL.Q("raw", "*", "Zq9xNoSuchAflEnvVar"),
    "none_kafl": TL.Q("raw", "kafl", "Zq9xNoSuchHypercall"),
    "leak_afl_in_kafl": TL.Q("raw", "kafl", "__AFL_LOOP"),
    "leak_kafl_in_aflpp": TL.Q("raw", "aflpp", "HYPERCALL_KAFL_ACQUIRE"),
    "leak_syz_in_wtf": TL.Q("raw", "wtf", "syz_open_dev"),
    "leak_wtf_in_syz": TL.Q("raw", "syzkaller", "InsertTestcase"),
    "meta_syzlang": TL.Q("raw", "syzkaller", "ptr[in, string"),
    "meta_dollar_star": TL.Q("raw", "syzkaller", "write$UHID_*"),
    "meta_dash": TL.Q("raw", "aflpp", "-x dict"),
    "meta_backslash": TL.Q("raw", "aflpp", "\\x00"),
    "meta_quote": TL.Q("raw", "aflpp", '"FUZZ"'),
    "meta_paren": TL.Q("raw", "aflpp", "__AFL_LOOP(10000)"),
    "unicode": TL.Q("raw", "fuzzingbook", "Fuzzing — ünïcode ✓"),
    "long": TL.Q("raw", "aflpp", LONG),
    "blank": TL.Q("raw", "aflpp", "   "),
    "bad_regex": TL.Q("rawrgx", "kafl", "HYPERCALL_KAFL_(ACQUIRE"),
    "good_regex": TL.Q("rawrgx", "aflpp", "AFL_NYX_(AUX_SIZE|REUSE_SNAPSHOT)"),
    "lower_heading": TL.Q("raw", "grammar-mutator", "running the fuzzer"),
    "upper_sens": TL.Q("raw", "kvm-nyx", "KVM"),
    "source_only_env": TL.Q("raw", "aflpp", "AFL_NYX_HANDLE_INVALID_WRITE"),
    "f_none": TL.Q("file", "aflpp", "zzqqxxvv"),
    "f_other_set": TL.Q("file", "kafl", "env_variables"),
    "f_syz_no_afl": TL.Q("file", "syzkaller", "persistent_mode"),
    "s_none": TL.Q("sym", "libafl", "zzqqxxvv"),
    "r_fuzz": TL.Q("root", "", "fuzz"),
    "r_afl": TL.Q("root", "", "afl"),
    "r_syz": TL.Q("root", "", "syzkaller"),
    "r_wtf": TL.Q("root", "", "wtf"),
    "r_kafl": TL.Q("root", "", "kafl"),
    "r_nyx": TL.Q("root", "", "nyx"),
    "r_companion": TL.Q("root", "", "companion"),
    "r_qemuafl": TL.Q("root", "", "qemuafl"),
    "r_libafl": TL.Q("root", "", "libafl"),
    "r_snapshot": TL.Q("root", "", "snapshot"),
}

_LABELS = None


def labels():
    """sha256(url) -> 'W[<set>] <title>' over every frozen index.tsv (the URL
    may be the 2nd or 3rd column)."""
    global _LABELS
    if _LABELS is None:
        _LABELS = {}
        for f in glob.glob(os.path.join(FROZEN, "*", "index.tsv")):
            st = os.path.basename(os.path.dirname(f))
            with open(f, errors="replace") as fh:
                for ln in fh:
                    c = ln.rstrip("\n").split("\t")
                    for i, x in enumerate(c):
                        if x.startswith("http"):
                            _LABELS[hashlib.sha256(x.encode()).hexdigest()] = "W[%s] %s" % (st, c[i - 1].strip() if i else "")
                            break
    return _LABELS


def lab(row):
    m = re.search(r"\.webcache/([0-9a-f]{64})\.txt", row)
    if m and m.group(1) in labels():
        return row.replace(m.group(0), labels()[m.group(1)])
    return row


_DATA = None


def data():
    global _DATA
    if _DATA is None:
        qs = {}
        for (i, k, st, q, _f, _n, _g) in ALL:
            qs[i] = {"kind": KIND[k], "set": "*" if k == "G" else st, "query": q}
        qs.update(NEG)
        _DATA = TL._run(qs)
    return _DATA


def rows(i):
    return [lab(r) for r in data().get(i, [])]


def rank(rs, frags):
    for j, r in enumerate(rs, 1):
        if any(f.lower() in r.lower() for f in frags):
            return j
    return 0


def _fold(s):
    return re.sub(r"[‐-―−]", "-", s).lower()


def _need_set(tc, st):
    p = NEED.get(st)
    if p and not os.path.exists(p):
        tc.skipTest("not downloaded: " + p)
    for tool in ("nvim", "rg", "fzf"):
        if not shutil.which(tool):
            tc.skipTest(tool + " missing")


def _make(lid, kind, st, q, frags, n, gap):
    def t(self):
        _need_set(self, st)
        rs = rows(lid)
        r = rank(rs, frags)
        picker = {"g": ":DocsGrep " + st, "G": ":DocsGrep!", "f": ":DocsFile " + st, "s": ":DocsSymbol " + st}[kind]
        self.assertTrue(0 < r <= n, "%s %s %r: %s at row %d of %d (want <= %d); top: %s"
                        % (lid, picker, q, frags, r, len(rs), n, [x[:90] for x in rs[:3]]))
        if kind in "gG":
            # Enter lands on the row's line: that line (+-1) shows the query
            raw = data()[lid][r - 1]
            m = re.match(r"^(/[^:]+):(\d+):", raw)
            if m and os.path.exists(m.group(1)):
                with open(m.group(1), errors="replace") as fh:
                    lines = fh.read().split("\n")
                ln = int(m.group(2))
                near = "\n".join(lines[max(0, ln - 2):ln + 1])
                word = _fold(q.split()[0]).lstrip("-")
                self.assertIn(word, _fold(near), "%s %r: row %d opens %s:%s, which does not show it"
                              % (lid, q, r, m.group(1), ln))
    t.__doc__ = "%s %s %s %r -> %s (rank <= %d)%s" % (lid, kind, st, q, frags, n,
                                                       ("; GAP (%s): %s" % gap) if gap else "")
    return unittest.expectedFailure(t) if gap else t


class _Project(unittest.TestCase):
    pass


for _name, _rows in PROJECTS:
    _cls = type(_name, (_Project,), {"__doc__": "Round-2 fuzzing project %s" % _name})
    for (_i, _k, _s, _q, _f, _n, _g) in _rows:
        setattr(_cls, "test_%s_%s_%s" % (_i, _k, re.sub(r"\W+", "_", _q).strip("_")), _make(_i, _k, _s, _q, _f, _n, _g))
    globals()[_name] = _cls
del _cls


# ════════════════════════════════════════════════════════════════════════════
# Negative cases, scope, query shapes, root menu
# ════════════════════════════════════════════════════════════════════════════
def raw_rows(key):
    return [l for l in data().get(key, []) if not l.startswith("MS:")]


def raw_hits(key):
    return [l for l in raw_rows(key) if l.startswith("/") and l.count(":") >= 3]


class Negative(unittest.TestCase):
    def setUp(self):
        _need_set(self, "aflpp")

    def clean(self, key):
        bad = [l for l in raw_rows(key) if not l.startswith("/")]
        self.assertEqual(bad, [], key)

    def test_absent_names_return_nothing(self):
        for key in ("none", "none_all", "none_kafl"):
            self.assertEqual(raw_rows(key), [], key)

    def test_scopes_do_not_leak(self):
        self.assertFalse([l for l in raw_hits("leak_afl_in_kafl") if "/aflpp/" in l])
        self.assertFalse([l for l in raw_hits("leak_kafl_in_aflpp") if "kafl" in l.lower() and "/aflpp/" not in l])
        self.assertEqual(raw_hits("leak_syz_in_wtf"), [])
        self.assertEqual(raw_hits("leak_wtf_in_syz"), [])

    def test_literal_metacharacters(self):
        self.assertTrue([l for l in raw_hits("meta_syzlang") if "syscall_descriptions_syntax.md" in l])
        self.assertTrue([l for l in raw_hits("meta_dollar_star") if "syscall_descriptions.md" in l])
        self.assertTrue([l for l in raw_hits("meta_paren") if "README.persistent_mode.md" in l])
        for key in ("meta_syzlang", "meta_dollar_star", "meta_dash", "meta_backslash", "meta_quote",
                    "meta_paren", "unicode", "long", "blank"):
            self.clean(key)

    def test_invalid_regex_shows_rg_error(self):
        self.assertIn("regex parse error", "\n".join(raw_rows("bad_regex")))

    def test_valid_regex_alternation(self):
        self.assertTrue([l for l in raw_hits("good_regex") if "nyx_mode/README.md" in l])

    def test_lowercase_multiword_finds_heading(self):
        h = [l for l in raw_hits("lower_heading") if l.rstrip().endswith("### Running the Fuzzer")]
        self.assertTrue(h, raw_hits("lower_heading")[:3])

    def test_uppercase_query_is_case_sensitive(self):
        h = raw_hits("upper_sens")
        self.assertTrue(h)
        self.assertTrue(all("KVM" in l.split(":", 3)[3] for l in h))

    def test_file_picker_nonmatching_and_scoped(self):
        self.assertEqual(data().get("f_none"), [])
        self.assertEqual(data().get("f_other_set"), [])
        self.assertEqual(data().get("f_syz_no_afl"), [])

    def test_symbol_picker_nonmatching(self):
        self.assertEqual(data().get("s_none"), [])

    def test_source_only_env_var_is_not_in_the_docs(self):
        """AFL_NYX_HANDLE_INVALID_WRITE / AFL_NYX_LOG are in include/envs.h
        (afl_environment_variables[]) but no AFL++ doc names them: genuinely
        source-only. The search must return nothing, cleanly (Explore source
        is where they live)."""
        self.assertEqual(raw_rows("source_only_env"), [])

    # root menu ----------------------------------------------------------------
    def root(self, key):
        return data().get(key, [])

    def test_root_names_first(self):
        self.assertEqual(self.root("r_afl")[:1], ["AFL++"])
        self.assertEqual(self.root("r_syz")[:1], ["syzkaller"])
        self.assertEqual(self.root("r_wtf")[:1], ["What The Fuzz (wtf)"])
        self.assertEqual(self.root("r_kafl")[:1], ["kAFL (Intel snapshot fuzzer)"])
        self.assertEqual(self.root("r_nyx")[:1], ["Nyx (snapshot fuzzer)"])
        self.assertEqual(self.root("r_libafl")[:1], ["LibAFL"])

    def test_root_companion_group_row(self):
        """The nine AFL++/Nyx companion repos are one grouped root row; its
        name lists members, so typing a member name still finds it."""
        self.assertTrue(any(r.startswith("AFL++ / Nyx companion repos") for r in self.root("r_companion")))
        self.assertTrue(any(r.startswith("AFL++ / Nyx companion repos") for r in self.root("r_qemuafl")))

    @unittest.expectedFailure
    def test_root_fuzz_lists_every_fuzzer(self):
        """(search/viewer) The root menu matches names and key words, but
        'fuzz' lists only wtf, Nyx, kAFL and LKL (tmux 2026-11-30): AFL++,
        LibAFL, syzkaller, the companion group and the Books row (13 fuzzing
        books) are missing - their key words do not include 'fuzz'."""
        r = self.root("r_fuzz")
        for want in ("AFL++", "LibAFL", "syzkaller"):
            self.assertTrue(any(x.startswith(want) for x in r), (want, r))

    def test_root_snapshot_finds_the_snapshot_fuzzers(self):
        r = self.root("r_snapshot")
        for want in ("Nyx (snapshot fuzzer)", "kAFL (Intel snapshot fuzzer)"):
            self.assertIn(want, r)


class SetScopes(unittest.TestCase):
    """:DocsGrep/:DocsFile/:DocsSymbol <name> for every fuzzing entry."""

    def scopes(self, names):
        lua = ("vim.notify=function() end local d=require('config.docs') local o={} for _,n in ipairs(%s) do "
               "o[n]=d._set_scopes(n) or vim.NIL end io.stdout:write(vim.json.encode(o))"
               % ("{" + ",".join('"%s"' % n for n in names) + "}"))
        p = subprocess.run(["nvim", "--headless", "-c", "lua " + lua, "-c", "qa!"], cwd=CONFIG,
                           capture_output=True, text=True, timeout=300)
        return json.loads((p.stdout or p.stderr).strip().splitlines()[-1])

    def test_every_downloaded_entry_resolves(self):
        names = ["aflpp", "libafl", "kafl", "wtf", "syzkaller", "nyx", "unicornafl", "libnyx", "nyx-packer",
                 "qemu-libafl-bridge", "coresight-trace", "grammar-mutator", "kvm-nyx", "fuzzingbook",
                 "afl-under-the-hood", "aflpp-articles", "fuzzing-101-libafl", "fuzzing-made-easy",
                 "fuzzing-bitdefender", "snapshot-fuzzer", "testing-handbook", "wtf-articles", "syzkaller-articles"]
        s = self.scopes(names)
        missing = [n for n in names if s.get(n) in (None, []) and os.path.exists(NEED.get(n, FROZEN))]
        self.assertEqual(missing, [])
        self.assertTrue(any("libafl-api" in d for d in s["libafl"]), "libafl scope must include libafl-api")

    @unittest.expectedFailure
    def test_source_only_entries_have_a_helpful_message(self):
        """(search) qemuafl and QEMU-Nyx are source-only (docs_mode "none"):
        :DocsGrep qemuafl resolves to nothing, and _unknown_set then says "is
        not downloaded yet: open it once with :Docs qemuafl ... and :DocsGrep
        qemuafl searches it" - which is never true (tmux 2026-11-30). Say it
        has no docs and point to Explore source / :Src instead."""
        lua = ("local d=require('config.docs') local m={} vim.notify=function(s) m[#m+1]=s end "
               "d._unknown_set('qemuafl') io.stdout:write(table.concat(m,'|'))")
        p = subprocess.run(["nvim", "--headless", "-c", "lua " + lua, "-c", "qa!"], cwd=CONFIG,
                           capture_output=True, text=True, timeout=300)
        msg = p.stdout + p.stderr
        self.assertNotIn("not downloaded yet", msg)
        self.assertIn("source", msg.lower())


# ════════════════════════════════════════════════════════════════════════════
# Build and run what the docs taught (skips cleanly without the toolchains)
# ════════════════════════════════════════════════════════════════════════════
HARNESS = r'''
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifndef __AFL_FUZZ_TESTCASE_LEN
ssize_t fuzz_len;
unsigned char fuzz_buf[1024000];
  #define __AFL_FUZZ_TESTCASE_LEN fuzz_len
  #define __AFL_FUZZ_TESTCASE_BUF fuzz_buf
  #define __AFL_FUZZ_INIT() void sync(void);
  #define __AFL_LOOP(x) ((fuzz_len = read(0, fuzz_buf, sizeof(fuzz_buf))) > 0 ? 1 : 0)
  #define __AFL_INIT() sync()
#endif
__AFL_FUZZ_INIT();
static int parse(const unsigned char *d, size_t n) {
  if (n < 8 || memcmp(d, "FUZZ", 4) != 0) return 0;
  uint32_t magic = d[4] | d[5] << 8 | d[6] << 16 | (uint32_t)d[7] << 24;
  if (magic != 0xdeadbeef) return 1;
  for (size_t off = 8; off + 2 <= n;) {
    unsigned t = d[off], l = d[off + 1];
    off += 2;
    if (t == 0x42 && l > 16 && off < n && d[off] == 'X') abort();
    off += l;
  }
  return 2;
}
int main(void) {
#ifdef __AFL_HAVE_MANUAL_CONTROL
  __AFL_INIT();
#endif
  unsigned char *buf = __AFL_FUZZ_TESTCASE_BUF;
  while (__AFL_LOOP(10000)) {
    int len = __AFL_FUZZ_TESTCASE_LEN;
    parse(buf, (size_t)len);
  }
  return 0;
}
'''
CRASH = b"FUZZ\xef\xbe\xad\xde\x42\x30X"


def _afl_tool(name):
    for d in filter(None, [os.environ.get("AFL_PATH"), os.path.dirname(shutil.which(name) or "")]):
        p = os.path.join(d, name)
        if os.access(p, os.X_OK):
            return p
    return None


class AflppHarness(unittest.TestCase):
    """The persistent-mode harness written from README.persistent_mode.md
    (:26 __AFL_FUZZ_INIT, :33 __AFL_INIT, :36 __AFL_FUZZ_TESTCASE_BUF,
    :39 __AFL_LOOP, :41 __AFL_FUZZ_TESTCASE_LEN, :70-77 the non-AFL
    fallback). AFL++ is not installed system-wide on the machine this was
    written on; set AFL_PATH to a build (the report used v5.03c built from
    source) to run the afl-clang-fast half."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tasks-fuzz-")
        with open(os.path.join(self.tmp, "t.c"), "w") as fh:
            fh.write(HARNESS)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fallback_build_runs_and_crashes(self):
        cc = shutil.which("clang") or shutil.which("cc")
        if not cc:
            self.skipTest("no C compiler")
        exe = os.path.join(self.tmp, "t")
        subprocess.run([cc, "-O1", "-o", exe, os.path.join(self.tmp, "t.c")], check=True, timeout=300)
        self.assertEqual(subprocess.run([exe], input=b"FUZZ1234", timeout=60).returncode, 0)
        self.assertEqual(subprocess.run([exe], input=CRASH, timeout=60).returncode, -6)

    def test_afl_clang_fast_build_and_showmap(self):
        afl_cc, showmap = _afl_tool("afl-clang-fast"), _afl_tool("afl-showmap")
        if not (afl_cc and showmap):
            self.skipTest("AFL++ not installed (set AFL_PATH)")
        exe = os.path.join(self.tmp, "t_afl")
        env = dict(os.environ, AFL_LLVM_DICT2FILE=os.path.join(self.tmp, "auto.dict"))
        subprocess.run([afl_cc, "-O1", "-o", exe, os.path.join(self.tmp, "t.c")], check=True, timeout=600, env=env)
        with open(os.path.join(self.tmp, "auto.dict")) as fh:
            d = fh.read()
        self.assertIn('"FUZZ"', d)                       # AFL_LLVM_DICT2FILE (env_variables.md:134)
        out = os.path.join(self.tmp, "map.txt")
        p = subprocess.run([showmap, "-q", "-o", out, "--", exe], input=b"FUZZ\xef\xbe\xad\xde", timeout=300)
        self.assertEqual(p.returncode, 0)
        with open(out) as fh:
            self.assertGreater(len(fh.read().split()), 3)


# ════════════════════════════════════════════════════════════════════════════
# The real pickers in tmux (DOCS_TMUX_TESTS=1)
# ════════════════════════════════════════════════════════════════════════════
LIVE = [
    # (command, query, row fragment, landing file tail, landing line text)
    ("DocsGrep aflpp", "__AFL_LOOP", "README.persistent_mode.md", "README.persistent_mode.md", "__AFL_LOOP"),
    ("DocsGrep kafl", "HYPERCALL_KAFL_NEXT_PAYLOAD", "Hypercall API", "kAFL/Nyx Hypercall API", "NEXT_PAYLOAD"),
    ("DocsGrep syzkaller", "resource fd[int32]", "syscall_descriptions_syntax.md", "syscall_descriptions_syntax.md", "resource fd[int32]"),
    ("DocsGrep wtf", "InsertTestcase", "README.md", "README.md", "InsertTestcase"),
    ("DocsFile nyx", "aflplusplus", "02-AFLplusplus-Nyx.md", "02-AFLplusplus-Nyx.md", None),
    ("DocsGrep unicornafl", "uc_afl_fuzz", "Readme.md", "Readme.md", "uc_afl_fuzz"),
]


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"), "set DOCS_TMUX_TESTS=1 (needs tmux)")
class LivePicker(unittest.TestCase):
    S = "test_tasks_fuzzing_%d" % os.getpid()
    WHERE = os.path.join(tempfile.gettempdir(), "test_tasks_fuzzing_where_%d.txt" % os.getpid())

    @classmethod
    def setUpClass(cls):
        subprocess.run(["tmux", "new-session", "-d", "-s", cls.S, "-x", "200", "-y", "50", "nvim"], check=True)
        time.sleep(8)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["tmux", "kill-session", "-t", cls.S])

    def keys(self, *k):
        subprocess.run(["tmux", "send-keys", "-t", self.S] + list(k))

    def pane(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.S, "-p"], capture_output=True, text=True).stdout

    def prompt(self):
        m = re.search(r"│([^│]*?>[^│]*?)\s+(\d+)/(\d+)", self.pane())
        return (m.group(1).strip(), int(m.group(2))) if m else (None, 0)

    def rows(self):
        out = []
        for l in self.pane().split("\n"):
            seg = l.split("│")[1].strip() if l.count("│") >= 2 else ""
            if seg.startswith("▌"):
                out.append(seg.lstrip("▌ "))
        return out

    def open(self, cmd, q, wait=60):
        self.keys("Escape", "Escape")
        time.sleep(0.4)
        self.keys(":" + cmd, "Enter")
        time.sleep(2.0)
        self.keys("-l", "--", q)
        t0 = time.time()
        while time.time() - t0 < wait:
            p, n = self.prompt()
            if p and q[-6:] in p and n > 0:
                time.sleep(1.5)
                return self.prompt()
            time.sleep(0.05)
        return self.prompt()

    def where(self):
        try:
            os.remove(self.WHERE)
        except OSError:
            pass
        self.keys("Escape")
        time.sleep(0.3)
        self.keys("-l", ":lua vim.fn.writefile({vim.api.nvim_buf_get_name(0), vim.api.nvim_get_current_line()}, '%s')" % self.WHERE)
        self.keys("Enter")
        t0 = time.time()
        while time.time() - t0 < 20 and not os.path.exists(self.WHERE):
            time.sleep(0.1)
        time.sleep(0.2)
        with open(self.WHERE, errors="replace") as fh:
            v = fh.read().split("\n")
        return v[0], v[1] if len(v) > 1 else ""

    def test_lookups_open_the_right_page_and_line(self):
        for cmd, q, frag, tail, text in LIVE:
            st = cmd.split()[1]
            if st in NEED and not os.path.exists(NEED[st]):
                continue
            p, n = self.open(cmd, q)
            self.assertGreater(n, 0, "%s %r: no rows" % (cmd, q))
            rs = self.rows()
            r = next((i for i, row in enumerate(rs, 1) if frag.lower() in row.lower()), 0)
            self.assertTrue(r, "%s %r: %s not on screen: %s" % (cmd, q, frag, rs[:4]))
            for _ in range(r - 1):
                self.keys("Down")
                time.sleep(0.1)
            self.keys("Enter")
            time.sleep(3)
            buf, line = self.where()
            self.assertTrue(buf.endswith(tail), (cmd, q, buf))
            if text:
                self.assertIn(text, line, (cmd, q, buf, line))

    # ctrl-g is the one back key in pages and pickers (D was dropped from
    # pages on 2026-11-30: "D, the old key, is Neovim's own again")
    def test_ctrl_g_after_docsgrep_keeps_the_query(self):
        p, n = self.open("DocsGrep aflpp", "AFL_MAP_SIZE")
        self.assertGreater(n, 0)
        self.keys("Enter")
        time.sleep(3)
        self.keys("Escape")
        time.sleep(0.3)
        self.keys("C-g")
        time.sleep(3)
        p2, _ = self.prompt()
        self.assertTrue(p2 and "AFL_MAP_SIZE" in p2 and p2.startswith("Docs grep"), p2)

    def test_ctrl_g_after_docsfile_keeps_the_query(self):
        p, n = self.open("DocsFile syzkaller", "configuration")
        self.assertGreater(n, 0)
        self.keys("Enter")
        time.sleep(3)
        self.keys("Escape")
        time.sleep(0.3)
        self.keys("C-g")
        time.sleep(3)
        p2, _ = self.prompt()
        self.assertTrue(p2 and "configuration" in p2, p2)


if __name__ == "__main__":
    unittest.main()
