#!/usr/bin/env python3
"""Prepare a :Docs source tree for its language servers.

    src_prepare.py [--force] [--jobs N] <project> <tree>

<project> is the first segment of the tree's name under stdpath("data")/src
(linux, qemu, libafl, pwntools, ...); <tree> is the checkout. Called by
lua/config/src_lsp.lua in the background after "Explore source" clones a tree
(niced, idle I/O class), and by hand to redo one (--force).

What it makes, per kind of tree (a tree can be several kinds at once):

  kernel   make O=<tree>/.build defconfig + modules_prepare (generated
           headers), then a dry run (`make -n -k all`) whose compiler lines
           become compile_commands.json, merged with what
           scripts/clang-tools/gen_compile_commands.py finds in the .cmd files
           prepare left. Every other .c file of the tree (drivers the
           defconfig leaves out, other x86 code) gets an entry copied from the
           nearest real one, so references cover the whole tree. Without
           flex/bison (kconfig cannot be built) the generated headers of the
           running kernel (/lib/modules/$(uname -r)/build) are copied in and
           every entry is synthesised from the kbuild flags.
  qemu     configure --target-list=x86_64-softmmu,aarch64-softmmu
           --disable-docs in <tree>/build, then ninja on the generated
           sources only (qapi, trace, decodetree, config-host.h; nothing is
           compiled); gaps filled as for the kernel.
  meson    meson setup <tree>/build (configure only).
  cmake    cmake -B <tree>/build -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
           (configure only).
  make     a configured Makefile: its `make -n -k` compiler lines (nothing
           runs). Otherwise, and whenever a configure step fails, a
           synthesised database plus compile_flags.txt: the tree's include
           directories and _GNU_SOURCE.
  rust     `cargo metadata --offline` decides: when the workspace resolves
           from the local cargo cache, rust-analyzer loads it as is (offline,
           no build scripts, no proc macros, no check on save); otherwise a
           rust-project.json is generated from the tree's Cargo.toml files
           (in-tree crates and their path/workspace dependencies, default
           features, the toolchain's sysroot), so nothing is ever downloaded
           or built.
  python   nothing to make; ty runs with the tree as its root.

compile_commands.json always ends up at the tree root (clangd's index then
lives in <tree>/.cache/clangd). Every step is recorded in
<tree>/.src_prepare.json with the tree's commit, the tool versions, the
packages that were missing and the coverage (.c/.cpp files with an entry,
real and synthesised, plus a sample parsed with clang -fsyntax-only). A run
is skipped when the record says the same commit was already prepared with
the same script version and the same set of missing tools; installing a
missing package therefore upgrades a degraded tree on its next open.

Progress goes to stdout as `::step <name> <message>` lines, read by
src_lsp.lua for its notifications. Exit status 0 = ok or degraded (usable),
1 = failed, 2 = usage, 3 = another run holds the lock.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import fcntl
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import time

SCHEMA = 5
C_EXTS = (".c",)
CXX_EXTS = (".cc", ".cpp", ".cxx", ".c++")
SKIP_DIRS = {".git", ".build", "build", ".cache", "node_modules", "target", ".venv", "venv",
             "__pycache__", "dist", "out", ".tox"}
# Tool -> the Ubuntu package that provides it, for the "missing" report.
PKG = {
    "flex": "flex", "bison": "bison", "bc": "bc", "perl": "perl", "make": "make",
    "gelf.h": "libelf-dev", "openssl": "libssl-dev", "meson": "meson", "ninja": "ninja-build",
    "cmake": "cmake", "pkg-config": "pkgconf", "cc": "gcc", "clang": "clang", "cargo": "cargo",
    "rustc": "rustc", "python2": "python2 (not packaged on Ubuntu 26.04)", "python3-venv": "python3-venv", "glib-2.0": "libglib2.0-dev",
    "pixman-1": "libpixman-1-dev", "slirp": "libslirp-dev",
}

T0 = time.time()


def step(name, msg=""):
    print("::step %s %s" % (name, msg), flush=True)


def which(t):
    return shutil.which(t)


def run(argv, cwd=None, log=None, env=None, timeout=3600):
    """Run argv, return (rc, combined output tail). Output also appended to log."""
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace", timeout=timeout)
        out, rc = p.stdout, p.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = (e.stdout or "") if isinstance(e.stdout, str) else "", 124
    except OSError as e:
        out, rc = str(e), 127
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write("$ %s  (cwd %s)\n%s\n[rc=%d]\n" % (" ".join(map(shlex.quote, argv)), cwd, out, rc))
    return rc, out


def tool_version(t):
    if not which(t):
        return None
    rc, out = run([t, "--version"], timeout=30)
    first = (out.strip().splitlines() or [""])[0]
    return first[:120]


def git_head(tree):
    rc, out = run(["git", "-C", tree, "rev-parse", "HEAD"], timeout=60)
    head = out.strip() if rc == 0 else None
    rc, out = run(["git", "-C", tree, "describe", "--tags", "--always"], timeout=60)
    return head, (out.strip() if rc == 0 else None)


def walk_sources(tree, exts, skip_top=(), skip_rel=()):
    """Relative paths of files under tree with one of exts, skipping SKIP_DIRS
    anywhere, top-level dirs in skip_top and relative dir prefixes in skip_rel."""
    out = []
    for root, dirs, files in os.walk(tree):
        rel = os.path.relpath(root, tree)
        rel = "" if rel == "." else rel
        keep = []
        for d in dirs:
            if d in SKIP_DIRS or d.startswith(".") or (not rel and d in skip_top):
                continue
            r = (rel + "/" + d) if rel else d
            if any(r == s or r.startswith(s + "/") for s in skip_rel):
                continue
            keep.append(d)
        dirs[:] = keep
        for f in files:
            if f.endswith(exts):
                out.append((rel + "/" + f) if rel else f)
    return out


def count_ext(tree, exts, limit=200000):
    n = 0
    for root, dirs, files in os.walk(tree):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        n += sum(1 for f in files if f.endswith(exts))
        if n > limit:
            break
    return n


# ── compile database helpers ───────────────────────────────────────────────

def entry_args(e):
    if "arguments" in e:
        return list(e["arguments"])
    return shlex.split(e["command"])


def entry_file(e):
    f = e["file"]
    return os.path.normpath(f if os.path.isabs(f) else os.path.join(e["directory"], f))


def slim(args):
    """Drop what does not change the AST (warnings, dependency files) so the
    database stays small; clangd's diagnostics are off in source trees."""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-MF", "-MT", "-MQ"):
            skip = True
            continue
        if a.startswith(("-W", "-MD", "-MMD", "-MF", "-MT", "-MQ")) and not a.startswith("-Wa,"):
            continue
        if a in ("-M", "-MM", "-MP"):
            continue
        out.append(a)
    return out


COMPILER_RX = re.compile(r"^(?:.*/)?(?:(?:[\w.+-]+-)?(?:gcc|g\+\+|cc|c\+\+)|clang(?:\+\+)?)(?:-\d+(?:\.\d+)*)?$")
SRC_EXTS = C_EXTS + CXX_EXTS + (".S", ".s")


def parse_dry_run(text, cwd):
    """compile_commands entries from `make -n` output: every shell segment
    that runs a compiler with -c on one C/C++ source."""
    entries = []
    for line in text.splitlines():
        if not re.search(r"\.(c|cc|cpp|cxx|c\+\+)\b", line):
            continue
        for seg in re.split(r"\s;\s|;\s|\s&&\s|\|\|", line):
            seg = seg.strip()
            try:
                toks = shlex.split(seg)
            except ValueError:
                continue
            if not toks or not COMPILER_RX.match(toks[0]):
                continue
            srcs = [t for t in toks[1:] if t.endswith(C_EXTS + CXX_EXTS) and not t.startswith("-")]
            if not srcs:
                continue
            if len(srcs) == 1 and "-c" in toks:
                entries.append({"directory": cwd, "file": srcs[0], "arguments": toks})
                continue
            # compile-and-link in one go (AFL++: `cc ... src/afl-fuzz*.c -o
            # afl-fuzz`): one entry per source, compile-only
            base, skip = [], False
            for t in toks:
                if skip:
                    skip = False
                    continue
                if t == "-o":
                    skip = True
                    continue
                if t in srcs or t.startswith(("-l", "-Wl,")) or t.endswith((".o", ".a", ".so")):
                    continue
                base.append(t)
            for src in srcs:
                entries.append({"directory": cwd, "file": src, "arguments": base + ["-c", src]})
    return entries


def write_cdb(path, entries):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, indent=0, separators=(",", ":"))
    os.replace(tmp, path)


def unknown_flags(entries, compiler):
    """Flags clang rejects (gcc-only ones from a gcc build, e.g.
    -fzero-init-padding-bits=all, -mrecord-mcount), found by handing clang
    every distinct -f/-m/-O/--param flag of the database at once; they are
    stripped database-wide."""
    bad = set()
    if not which(compiler):
        return bad
    flags = set()
    for e in entries:
        for x in entry_args(e)[1:]:
            if x.startswith(("-f", "-m", "-O", "--param")) and "=" not in x[:2]:
                flags.add(x)
    flags = sorted(flags)
    for _ in range(6):
        cmd = [compiler, "-fsyntax-only", "-w", "-x", "c", "-c", os.devnull] + [x for x in flags if x not in bad]
        rc, out = run(cmd, timeout=120)
        found = set(re.findall(r"(?:unknown argument|unsupported option|unknown warning option)[^']*'([^']+)'", out))
        found |= set(re.findall(r"optimization flag '([^']+)' is not supported", out))
        found |= set(re.findall(r"argument unused during compilation: '([^']+)'", out)) & set(flags)
        found -= bad
        if not found:
            break
        bad |= found
    return bad


def sample_parse(entries, compiler, n=40, jobs=4):
    """How many of a random sample of entries clang parses with no error."""
    if not entries or not which(compiler):
        return None
    rnd = random.Random(1)
    pick = rnd.sample(entries, min(n, len(entries)))
    procs, ok, bad = [], 0, []
    def finish(p, e):
        nonlocal ok
        out = p.communicate()[0]
        if p.returncode == 0 and " error:" not in out:
            ok += 1
        else:
            bad.append(entry_file(e))
    for e in pick:
        args = entry_args(e)
        f = e["file"]
        is_cxx = f.endswith(CXX_EXTS)
        comp = compiler + ("++" if is_cxx and not compiler.endswith("++") else "")
        cmd = [comp] + args[1:]
        # replace -c/-o output with a syntax-only check
        clean, skip = [], False
        for x in cmd:
            if skip:
                skip = False
                continue
            if x == "-o":
                skip = True
                continue
            if x == "-c":
                continue
            clean.append(x)
        clean += ["-fsyntax-only", "-w", "-ferror-limit=1"]
        procs.append((subprocess.Popen(clean, cwd=e["directory"], stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, errors="replace"), e))
        if len(procs) >= jobs:
            finish(*procs.pop(0))
    for p, e in procs:
        finish(p, e)
    return {"sampled": len(pick), "parsed_clean": ok, "failed_examples": sorted(bad)[:5]}


def fill_gaps(entries, tree, files, adjust=None):
    """Give every file in `files` (tree-relative) without an entry one copied
    from the nearest real entry: same directory, else the closest ancestor,
    else any. `adjust(args, rel_src, template_rel)` rewrites per-file flags.
    Returns the synthesised entries."""
    by_dir = {}
    covered = set()
    for e in entries:
        f = entry_file(e)
        covered.add(f)
        rel = os.path.relpath(f, tree)
        if rel.startswith(".."):
            continue
        by_dir.setdefault(os.path.dirname(rel), e)
    if not by_dir:
        return []
    any_e = next(iter(by_dir.values()))
    out = []
    for rel in files:
        absf = os.path.join(tree, rel)
        if absf in covered:
            continue
        d = os.path.dirname(rel)
        tmpl = None
        while True:
            if d in by_dir:
                tmpl = by_dir[d]
                break
            if not d:
                break
            d = os.path.dirname(d)
        tmpl = tmpl or any_e
        trel = os.path.relpath(entry_file(tmpl), tree)
        args = entry_args(tmpl)
        old = tmpl["file"]
        new_args, skip = [], False
        for a in args:
            if skip:
                skip = False
                new_args.append(os.path.join(tmpl["directory"], ".src-synth", rel + ".o"))
                continue
            if a == "-o":
                skip = True
                new_args.append(a)
                continue
            if a == old or (os.path.isabs(a) and a == entry_file(tmpl)):
                new_args.append(absf)
                continue
            new_args.append(a)
        if absf not in new_args:
            new_args.append(absf)
        is_cxx = rel.endswith(CXX_EXTS)
        if is_cxx != trel.endswith(CXX_EXTS):
            new_args = [x for x in new_args if not x.startswith("-std=")]
            new_args.insert(1, "-std=gnu++20" if is_cxx else "-std=gnu11")
            if is_cxx:
                new_args[0] = re.sub(r"(clang|gcc|cc)$", lambda m: {"clang": "clang++", "gcc": "g++", "cc": "c++"}[m.group(1)], new_args[0])
        new_args.insert(1, "-I" + os.path.join(tree, os.path.dirname(rel)))
        if adjust:
            new_args = adjust(new_args, rel, trel)
        out.append({"directory": tmpl["directory"], "file": absf, "arguments": new_args, "synthesized": True})
    return out


def coverage(tree, files, entries):
    covered = {entry_file(e) for e in entries}
    real = {entry_file(e) for e in entries if not e.get("synthesized")}
    tot = len(files)
    with_entry = sum(1 for f in files if os.path.join(tree, f) in covered)
    with_real = sum(1 for f in files if os.path.join(tree, f) in real)
    return {
        "source_files": tot, "with_entry": with_entry, "with_real_entry": with_real,
        "pct_entry": round(100.0 * with_entry / tot, 1) if tot else None,
        "pct_real": round(100.0 * with_real / tot, 1) if tot else None,
    }


def include_dirs(tree, cap=64):
    """Directories worth an -I for a synthesised database: the root, every
    directory named include/inc (shallow first), capped."""
    dirs = [tree]
    for root, ds, _files in os.walk(tree):
        depth = os.path.relpath(root, tree).count(os.sep)
        ds[:] = sorted(d for d in ds if d not in SKIP_DIRS and not d.startswith("."))
        if depth > 4:
            ds[:] = []
            continue
        for d in ds:
            if d in ("include", "inc", "includes"):
                dirs.append(os.path.join(root, d))
        if len(dirs) >= cap:
            break
    return dirs[:cap]


def synth_cdb(tree, files, extra_flags=()):
    incs = ["-I" + d for d in include_dirs(tree)]
    base = ["-D_GNU_SOURCE"] + list(extra_flags) + incs
    out = []
    for rel in files:
        absf = os.path.join(tree, rel)
        is_cxx = rel.endswith(CXX_EXTS)
        args = (["clang++", "-std=gnu++20"] if is_cxx else ["clang", "-std=gnu11"]) + base + [
            "-I" + os.path.dirname(absf), "-c", absf]
        out.append({"directory": tree, "file": absf, "arguments": args, "synthesized": True})
    with open(os.path.join(tree, "compile_flags.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(["-xc", "-std=gnu11"] + base) + "\n")
    return out


def finish_cdb(tree, entries, rec, compiler="clang", strip_probe=True):
    """Strip gcc-only flags, slim, write <tree>/compile_commands.json, record
    coverage and a parse sample."""
    if strip_probe:
        bad = unknown_flags(entries, compiler)
        if bad:
            rec["stripped_flags"] = sorted(bad)
    else:
        bad = set()
    for e in entries:
        a = [x for x in slim(entry_args(e)) if x not in bad]
        e["arguments"] = a
        e.pop("command", None)
        e.pop("output", None)
        e["file"] = entry_file(e)
    write_cdb(os.path.join(tree, "compile_commands.json"), [
        {k: v for k, v in e.items() if k != "synthesized"} for e in entries])
    real = [e for e in entries if not e.get("synthesized")]
    synth = [e for e in entries if e.get("synthesized")]
    rec["entries"] = {"real": len(real), "synthesized": len(synth)}
    step("sample", "parsing a sample with clang")
    rec["parse_sample_real"] = sample_parse(real, compiler)
    rec["parse_sample_synth"] = sample_parse(synth, compiler)


# ── kinds ──────────────────────────────────────────────────────────────────

def detect_kinds(project, tree):
    kinds = []
    has = lambda p: os.path.exists(os.path.join(tree, p))
    if has("Kbuild") and has("Kconfig") and has("arch") and has("Makefile"):
        kinds.append("kernel")
    elif has("llvm/CMakeLists.txt") and has("clang/CMakeLists.txt"):
        kinds.append("llvm")
    elif has("qapi") and has("configure") and (has("meson.build") or has("Makefile")) and (
            has("scripts/qapi-gen.py") or has("qapi-schema.json") or has("qapi/qapi-schema.json")):
        kinds.append("qemu")
    else:
        ncc = count_ext(tree, C_EXTS + CXX_EXTS, limit=20)
        if ncc > 0 or has("CMakeLists.txt") or has("meson.build"):
            if has("CMakeLists.txt"):
                kinds.append("cmake")
            elif has("meson.build"):
                kinds.append("meson")
            elif ncc > 0:
                kinds.append("make")
    cargo = has("Cargo.toml") or any(
        os.path.isfile(os.path.join(tree, d, f, "Cargo.toml"))
        for d in ("crates", "libs", "")
        if os.path.isdir(os.path.join(tree, d))
        for f in (os.listdir(os.path.join(tree, d)) if d else os.listdir(tree)))
    if cargo or count_ext(tree, (".rs",), limit=1) > 0 and has("library"):
        kinds.append("rust")
    if count_ext(tree, (".py",), limit=5) >= 5:
        kinds.append("python")
    return kinds


def kernel_eligible(tree, arch="x86"):
    skip_top = {"Documentation", "tools", "samples", "scripts", "usr", "LICENSES"}
    archs = [d for d in os.listdir(os.path.join(tree, "arch")) if d != arch]
    return walk_sources(tree, C_EXTS, skip_top=skip_top, skip_rel=["arch/" + a for a in archs])


def kernel_adjust(build):
    """Per-file kbuild flags for a synthesised kernel entry: the directory
    pair (-I$(srctree)/dir -Idir) and the KBUILD_* names."""
    def adj(args, rel, trel):
        d, td = os.path.dirname(rel), os.path.dirname(trel)
        base = os.path.splitext(os.path.basename(rel))[0]
        mod = re.sub(r"[^A-Za-z0-9_]", "_", base)
        out = []
        for a in args:
            if td and a in ("-I../" + td, "-I" + td):
                a = "-I../" + d if a.startswith("-I../") else "-I" + d
            elif a.startswith("-DKBUILD_MODFILE="):
                a = '-DKBUILD_MODFILE="%s"' % os.path.splitext(rel)[0]
            elif a.startswith("-DKBUILD_BASENAME="):
                a = '-DKBUILD_BASENAME="%s"' % mod
            elif a.startswith("-DKBUILD_MODNAME="):
                a = '-DKBUILD_MODNAME="%s"' % mod
            elif a.startswith("-D__KBUILD_MODNAME="):
                a = "-D__KBUILD_MODNAME=kmod_" + mod
            out.append(a)
        return out
    return adj


def kernel_missing():
    miss = [t for t in ("flex", "bison", "bc", "perl", "make") if not which(t)]
    if not (which("cc") or which("gcc") or which("clang")):
        miss.append("cc")
    if not header_present("gelf.h"):
        miss.append("gelf.h")
    if not header_present("openssl/opensslv.h"):
        miss.append("openssl")
    return miss


def header_present(h):
    cc = which("cc") or which("gcc") or which("clang")
    if not cc:
        return False
    p = subprocess.run([cc, "-E", "-x", "c", "-"], input="#include <%s>\n" % h, text=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p.returncode == 0


SYNTH_KERNEL_FLAGS = [
    "-nostdinc", "-I../arch/x86/include", "-I./arch/x86/include/generated", "-I../include", "-I./include",
    "-I../arch/x86/include/uapi", "-I./arch/x86/include/generated/uapi", "-I../include/uapi",
    "-I./include/generated/uapi", "-include", "../include/linux/compiler-version.h", "-include",
    "../include/linux/kconfig.h", "-include", "../include/linux/compiler_types.h", "-D__KERNEL__",
    "--target=x86_64-linux-gnu", "-fshort-wchar", "-funsigned-char", "-fno-common", "-fno-PIE",
    "-fno-strict-aliasing", "-std=gnu11", "-fms-extensions", "-mno-sse", "-mno-mmx", "-mno-sse2",
    "-mno-3dnow", "-mno-avx", "-m64", "-mno-red-zone", "-mcmodel=kernel", "-O2",
]


def prep_kernel(tree, rec, jobs, log):
    # kernel_cdb.py (every arch, every file) already wrote the database: keep it.
    rep = os.path.join(tree, ".cdb", "report.json")
    gen = os.path.join(tree, ".cdb", "generated-by")
    ours = False
    try:
        ours = json.load(open(gen)).get("out") == os.path.join(tree, "compile_commands.json")
    except (OSError, ValueError):
        pass
    if ours and os.path.isfile(rep):
        r = json.load(open(rep))
        rec["mode"] = "kernel_cdb"
        rec["coverage"] = r.get("total")
        rec["entries"] = {"real": r.get("real"), "synthesized": r.get("synthetic")}
        rec["missing_tools"] = kernel_missing()
        return "ok"
    build = os.path.join(tree, ".build")
    os.makedirs(build, exist_ok=True)
    miss = kernel_missing()
    rec["missing_tools"] = miss
    llvm = all(which(t) for t in ("clang", "ld.lld", "llvm-ar", "llvm-nm", "llvm-objcopy"))
    mk = ["make", "-C", tree, "O=" + build, "ARCH=x86_64"] + (["LLVM=1"] if llvm else [])
    compiler = "clang"
    files = kernel_eligible(tree)
    entries = []
    if not {"flex", "bison", "make", "cc"} & set(miss):
        step("defconfig", "make defconfig")
        if not os.path.isfile(os.path.join(build, ".config")):
            rc, out = run(mk + ["defconfig"], log=log)
            rec["steps"].append({"name": "defconfig", "rc": rc})
            if rc != 0:
                return fail_kernel_degrade(tree, build, rec, files, log, "defconfig failed: " + out[-300:])
        step("modules_prepare", "generated headers (make modules_prepare)")
        rc, out = run(mk + ["-k", "-j%d" % jobs, "modules_prepare"], log=log)
        # objtool without libelf fails; the generated headers do not need it.
        ok_hdrs = os.path.isfile(os.path.join(build, "include/generated/autoconf.h")) and os.path.isfile(
            os.path.join(build, "include/generated/asm-offsets.h"))
        rec["steps"].append({"name": "modules_prepare", "rc": rc, "generated_headers": ok_hdrs,
                             "detail": "objtool needs libelf-dev" if "gelf.h" in out else ""})
        if not ok_hdrs:
            return fail_kernel_degrade(tree, build, rec, files, log, "modules_prepare made no headers")
        step("dry-run", "make -n -k all (compiler lines, nothing is built)")
        p = subprocess.run(mk + ["-n", "-k", "-j%d" % jobs, "all"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, text=True, errors="replace")
        entries = parse_dry_run(p.stdout, build)
        rec["steps"].append({"name": "dry-run", "entries": len(entries)})
        # .cmd files from prepare (host programs, asm-offsets, ...).
        gen = os.path.join(tree, "scripts/clang-tools/gen_compile_commands.py")
        if os.path.isfile(gen):
            out_json = os.path.join(build, "compile_commands.cmdfiles.json")
            rc, _ = run([sys.executable, gen, "-d", build, "-o", out_json], cwd=build, log=log)
            have = {entry_file(e) for e in entries}
            if rc == 0 and os.path.isfile(out_json):
                extra = [e for e in json.load(open(out_json))
                         if entry_file(e) not in have and os.path.isfile(entry_file(e))]
                entries += extra
                rec["steps"].append({"name": "gen_compile_commands", "entries": len(extra)})
        rec["mode"] = "kbuild" + ("-llvm" if llvm else "-gcc")
    else:
        return fail_kernel_degrade(tree, build, rec, files, log, "kconfig needs " + ", ".join(
            PKG[m] for m in miss if m in ("flex", "bison")))
    step("fill", "entries for the files defconfig leaves out")
    synth = fill_gaps(entries, tree, files, kernel_adjust(build))
    entries += synth
    rec["coverage"] = coverage(tree, files, entries)
    step("write", "compile_commands.json (%d entries)" % len(entries))
    finish_cdb(tree, entries, rec, compiler)
    return "ok"


def fail_kernel_degrade(tree, build, rec, files, log, why):
    """No kconfig: borrow the running kernel's generated headers (x86 only)
    and synthesise every entry from the standard kbuild flags."""
    rec["degraded"] = why
    host = "/lib/modules/%s/build" % os.uname().release
    copied = []
    if os.uname().machine == "x86_64" and os.path.isdir(host):
        step("host-headers", "generated headers from " + host)
        for sub in ("include/generated", "arch/x86/include/generated", "include/config"):
            src, dst = os.path.join(host, sub), os.path.join(build, sub)
            if os.path.isdir(src):
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                shutil.copytree(src, dst, symlinks=False, ignore_dangling_symlinks=True)
                copied.append(sub)
        rec["host_headers"] = {"from": host, "copied": copied}
    flags, i = [], 0
    while i < len(SYNTH_KERNEL_FLAGS):  # older trees lack some forced includes
        f = SYNTH_KERNEL_FLAGS[i]
        if f == "-include":
            hdr = SYNTH_KERNEL_FLAGS[i + 1]
            if os.path.isfile(os.path.join(build, hdr)):
                flags += [f, hdr]
            i += 2
            continue
        flags.append(f)
        i += 1
    if not os.path.isfile(os.path.join(tree, "include/linux/stdarg.h")) and which("clang"):
        # before 5.15 the kernel took <stdarg.h> from the compiler
        rc, res = run(["clang", "-print-resource-dir"], timeout=60)
        if rc == 0:
            flags += ["-isystem", os.path.join(res.strip(), "include")]
    entries = []
    for rel in files:
        d = os.path.dirname(rel)
        mod = re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(rel))[0])
        args = ["clang"] + flags + [
            "-I../" + d, "-I" + d, '-DKBUILD_MODFILE="%s"' % os.path.splitext(rel)[0],
            '-DKBUILD_BASENAME="%s"' % mod, '-DKBUILD_MODNAME="%s"' % mod, "-D__KBUILD_MODNAME=kmod_" + mod,
            "-c", "-o", os.path.join(build, os.path.splitext(rel)[0] + ".o"), "../" + rel]
        entries.append({"directory": build, "file": "../" + rel, "arguments": args, "synthesized": True})
    rec["mode"] = "synthesized-host-headers" if copied else "synthesized"
    rec["coverage"] = coverage(tree, files, entries)
    step("write", "compile_commands.json (%d synthesised entries)" % len(entries))
    finish_cdb(tree, entries, rec, "clang", strip_probe=False)
    return "degraded"


# Every target (configure's default when --target-list is not given) and
# every optional feature whose library is installed (meson's "auto"), so the
# database covers every target's sources. QEMU_ARGS is recorded in the build
# dir; a build configured with other arguments is reconfigured.
QEMU_ARGS = ["--disable-docs"]


def qemu_missing_from(out):
    miss = []
    for m in re.findall(r'Dependency "([^"]+)" not found|Program \'?([\w.+-]+)\'? not found|ERROR: (?:Cannot find|cannot find|missing) ([\w.+-]+)', out):
        name = next(x for x in m if x)
        miss.append(name)
    if "ensurepip" in out or "No module named venv" in out:
        miss.append("python3-venv")
    return sorted(set(miss))


def qemu_candidates():
    """configure argument lists, widest first."""
    if which("flex") and which("bison"):
        first = QEMU_ARGS
    else:
        first = QEMU_ARGS + ["--disable-hexagon-idef-parser"]
    return [first, QEMU_ARGS + ["--target-list=x86_64-softmmu,aarch64-softmmu"]]


def prep_qemu(tree, rec, jobs, log):
    build = os.path.join(tree, "build")
    files = qemu_eligible(tree)
    miss = [t for t in ("ninja", "pkg-config") if not which(t)]
    if not (which("cc") or which("gcc") or which("clang")):
        miss.append("cc")
    rec["missing_tools"] = miss
    if miss:
        return degrade_generic(tree, rec, files, "needs " + ", ".join(PKG.get(m, m) for m in miss))
    if not os.path.isfile(os.path.join(tree, "meson.build")):
        # QEMU before 5.2 (qemuafl's base is 2.1): Makefile-only, and its
        # configure and generators want Python 2, which current systems lack
        rec["missing_tools"] = [] if which("python2") else ["python2"]
        return degrade_generic(tree, rec, files, "QEMU %s predates meson; its configure needs Python 2%s" % (
            open(os.path.join(tree, "VERSION")).read().strip() if os.path.isfile(os.path.join(tree, "VERSION")) else "?",
            "" if which("python2") else " (not installed)"))
    cdb = os.path.join(build, "compile_commands.json")
    stamp = os.path.join(build, ".src_prepare_args")
    # Widest first: every target with hexagon's idef-parser needs flex+bison;
    # without them every target with that parser off; the two system
    # targets last.
    cands = qemu_candidates()
    # optional: only hexagon's idef-parser wants them (switched off without)
    rec["optional_missing"] = [t for t in ("flex", "bison") if not which(t)]
    have_args = open(stamp).read() if os.path.isfile(stamp) else None
    ready = os.path.isfile(os.path.join(build, "build.ninja")) and os.path.isfile(cdb)
    if ready and have_args is None:
        # a build configured before the stamp existed: its arguments are in
        # config.status, so a script/schema update never reconfigures a
        # working build just for want of the stamp
        try:
            last = open(os.path.join(build, "config.status")).read().strip().splitlines()[-1]
            args = shlex.split(last)[2:]
            have_args = " ".join(a for a in args if a != "$@")
            with open(stamp, "w") as fh:
                fh.write(have_args)
        except (OSError, IndexError, ValueError):
            pass
    if not (ready and have_args == " ".join(cands[0])):
        old = build + ".old"
        if ready:
            if os.path.isdir(old):
                shutil.rmtree(old)
            os.rename(build, old)
        elif os.path.isdir(build):
            shutil.rmtree(build)
        ok_args, out = None, ""
        for args in cands:
            if ready and have_args == " ".join(args):
                break  # what is there already is as good as this one
            os.makedirs(build, exist_ok=True)
            step("configure", "configure " + " ".join(args))
            rc, out = run([os.path.join(tree, "configure")] + args, cwd=build, log=log)
            rec["steps"].append({"name": "configure", "args": args, "rc": rc})
            if rc == 0 and os.path.isfile(cdb):
                ok_args = args
                with open(stamp, "w") as fh:
                    fh.write(" ".join(args))
                break
            shutil.rmtree(build, ignore_errors=True)
        if ok_args is None and ready:
            os.rename(old, build)  # keep the previous working build
        elif os.path.isdir(old):
            shutil.rmtree(old, ignore_errors=True)
        if not os.path.isfile(cdb):
            m = qemu_missing_from(out)
            rec["missing_tools"] = sorted(set((rec.get("missing_tools") or []) + m))
            return degrade_generic(tree, rec, files, "configure failed: " + (", ".join(m) or out.strip()[-300:]))
    if os.path.isfile(stamp):
        rec["configure_args"] = open(stamp).read().split()
    step("generated", "ninja: generated headers only (qapi, trace, decodetree, config-host.h)")
    rc, out = run(["ninja", "-C", build, "-t", "targets", "all"], timeout=600)
    targets = []
    for line in out.splitlines():
        t, _, kind = line.rpartition(": ")
        if kind.strip() == "CUSTOM_COMMAND" and re.search(r"\.(h|c|inc|def)$", t) and not t.startswith(("tests/", "pc-bios/")):
            targets.append(t)
    gen_rc = 0
    for i in range(0, len(targets), 400):
        r, _ = run(["ninja", "-C", build, "-k", "0", "-j%d" % jobs] + targets[i:i + 400], log=log)
        gen_rc = gen_rc or r
    rec["steps"].append({"name": "generated", "rc": gen_rc, "targets": len(targets)})
    entries = json.load(open(cdb))
    # Only the tree's own sources (generated qapi/trace .c files live in build/).
    synth = fill_gaps(entries, tree, files)
    entries += synth
    rec["mode"] = "meson"
    rec["coverage"] = coverage(tree, files, entries)
    step("write", "compile_commands.json (%d entries)" % len(entries))
    finish_cdb(tree, entries, rec, "clang")
    return "ok" if gen_rc == 0 else "degraded"


def qemu_eligible(tree):
    return walk_sources(tree, C_EXTS + CXX_EXTS, skip_top={"roms", "tests", "docs", "subprojects", "python", "contrib"})


def generic_files(tree):
    return walk_sources(tree, C_EXTS + CXX_EXTS, skip_top={"docs", "doc", "examples_disabled"})


OLD_REC = {}


def degrade_generic(tree, rec, files, why):
    rec["degraded"] = why
    # Never replace a database a real configure made with a synthesised one:
    # keep it (and say so) until a configure succeeds again.
    prev = OLD_REC.get("results", {})
    had_real = any((r.get("entries") or {}).get("real") for r in prev.values())
    if had_real and os.path.isfile(os.path.join(tree, "compile_commands.json")):
        step("keep", "kept the previous compile_commands.json (%s)" % why)
        for k, r in prev.items():
            if (r.get("entries") or {}).get("real"):
                for key in ("mode", "coverage", "entries", "configure_args"):
                    if key in r:
                        rec[key] = r[key]
        rec["kept_previous"] = True
        return "degraded"
    step("synthesize", "compile_flags.txt and a synthesised database (%s)" % why)
    entries = synth_cdb(tree, files)
    rec["mode"] = "synthesized"
    rec["coverage"] = coverage(tree, files, entries)
    finish_cdb(tree, entries, rec, "clang", strip_probe=False)
    return "degraded"


# llvm-project: configure llvm/ with the main subprojects, then build only
# the generated sources (tablegen .inc/.h/.def; that compiles the tblgen
# tools, nothing else).
LLVM_PROJECTS = "clang;clang-tools-extra;lld;lldb;mlir;polly;bolt"


def generated_targets(build):
    rc, out = run(["ninja", "-C", build, "-t", "targets", "all"], timeout=600)
    out_t = []
    for line in out.splitlines():
        t, _, kind = line.rpartition(": ")
        if kind.strip() == "CUSTOM_COMMAND" and re.search(r"\.(h|inc|def)$", t) and "/test" not in t:
            out_t.append(t)
    return out_t


def llvm_args():
    args = ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            "-DLLVM_ENABLE_PROJECTS=" + LLVM_PROJECTS, "-DLLVM_TARGETS_TO_BUILD=all",
            "-DLLDB_ENABLE_PYTHON=OFF", "-DLLDB_ENABLE_LUA=OFF", "-DLLDB_INCLUDE_TESTS=OFF",
            "-DLLVM_INCLUDE_TESTS=OFF", "-DLLVM_INCLUDE_BENCHMARKS=OFF",
            # no NDEBUG: code inside assert() stays live for clangd
            "-DLLVM_ENABLE_ASSERTIONS=ON"]
    if which("clang") and which("clang++"):
        args += ["-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++"]
    return args


def prep_llvm(tree, rec, jobs, log):
    files = [f for f in walk_sources(tree, C_EXTS + CXX_EXTS, skip_top={"build", "llvm-test-suite"})
             if not re.search(r"(^|/)(test|tests|unittests|benchmarks?)(/|$)", os.path.dirname(f))]
    miss = [t for t in ("cmake", "ninja") if not which(t)]
    rec["missing_tools"] = miss
    if miss:
        return degrade_generic(tree, rec, files, "needs " + ", ".join(miss))
    build = os.path.join(tree, "build")
    cdb = os.path.join(build, "compile_commands.json")
    args = llvm_args()
    stamp = os.path.join(build, ".src_prepare_args")
    want = " ".join(args)
    ready = os.path.isfile(cdb) and os.path.isfile(os.path.join(build, "build.ninja"))
    have = open(stamp).read() if os.path.isfile(stamp) else None
    if not (ready and have == want):
        step("configure", "cmake llvm/ with " + LLVM_PROJECTS)
        # cmake reconfigures in place and keeps the old cache on failure
        os.makedirs(build, exist_ok=True)
        rc, out = run(["cmake", "-S", os.path.join(tree, "llvm"), "-B", build] + args, log=log, timeout=3600)
        rec["steps"].append({"name": "cmake", "rc": rc})
        if rc != 0 or not os.path.isfile(cdb):
            rec["missing_tools"] = sorted(set(re.findall(r"Could NOT find (\w+)", out)))
            return degrade_generic(tree, rec, files, "cmake failed: " + out.strip()[-300:])
        with open(stamp, "w") as fh:
            fh.write(want)
    step("generated", "ninja: tablegen outputs only")
    # The umbrella targets of the tablegen'd sources (they build the *-tblgen
    # tools and run them, nothing more): every per-file .inc output would
    # also pull in generators that link whole libraries (libclang, MLIR).
    rc, out = run(["ninja", "-C", build, "-t", "targets", "all"], timeout=600)
    names = [l.split(": ")[0] for l in out.splitlines()]
    targets = sorted({t for t in names if "/" not in t and (
        re.search(r"(CommonTableGen|tablegen-targets)$", t)
        or t in ("intrinsics_gen", "omp_gen", "acc_gen", "mlir-headers", "mlir-generic-headers",
                 "clang-resource-headers"))})
    gen_rc = 0
    for i in range(0, len(targets), 400):
        r, _ = run(["ninja", "-C", build, "-k", "0", "-j%d" % jobs] + targets[i:i + 400], log=log, timeout=7200)
        gen_rc = gen_rc or r
    rec["steps"].append({"name": "generated", "rc": gen_rc, "targets": len(targets)})
    entries = json.load(open(cdb))
    entries += fill_gaps(entries, tree, files)
    rec["mode"] = "cmake-llvm"
    rec["configure_args"] = args
    rec["coverage"] = coverage(tree, files, entries)
    enabled = tuple(p + "/" for p in ["llvm"] + LLVM_PROJECTS.split(";"))
    rec["coverage_enabled_projects"] = coverage(tree, [f for f in files if f.startswith(enabled)], entries)
    step("write", "compile_commands.json (%d entries)" % len(entries))
    finish_cdb(tree, entries, rec, "clang")
    return "ok" if gen_rc == 0 else "degraded"


def prep_cmake(tree, rec, jobs, log):
    files = generic_files(tree)
    if not which("cmake"):
        rec["missing_tools"] = ["cmake"]
        return degrade_generic(tree, rec, files, "cmake not installed")
    build = os.path.join(tree, "build")
    step("configure", "cmake (configure only)")
    gen = ["-G", "Ninja"] if which("ninja") else []
    rc, out = run(["cmake", "-S", tree, "-B", build, "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
                   "-DCMAKE_BUILD_TYPE=Debug"] + gen, log=log, timeout=1800)
    rec["steps"].append({"name": "cmake", "rc": rc})
    cdb = os.path.join(build, "compile_commands.json")
    if rc != 0 or not os.path.isfile(cdb):
        rec["missing_tools"] = sorted(set(re.findall(r"Could NOT find (\w+)", out)))
        return degrade_generic(tree, rec, files, "cmake configure failed: " + out.strip()[-300:])
    entries = json.load(open(cdb))
    entries += fill_gaps(entries, tree, files)
    rec["mode"] = "cmake"
    rec["coverage"] = coverage(tree, files, entries)
    finish_cdb(tree, entries, rec, "clang")
    return "ok"


def prep_meson(tree, rec, jobs, log):
    files = generic_files(tree)
    if not (which("meson") and which("ninja")):
        rec["missing_tools"] = [t for t in ("meson", "ninja") if not which(t)]
        return degrade_generic(tree, rec, files, "meson/ninja not installed")
    build = os.path.join(tree, "build")
    step("configure", "meson setup (configure only)")
    argv = ["meson", "setup", build, tree] + (["--reconfigure"] if os.path.isdir(os.path.join(build, "meson-info")) else [])
    rc, out = run(argv, log=log, timeout=1800)
    rec["steps"].append({"name": "meson", "rc": rc})
    cdb = os.path.join(build, "compile_commands.json")
    if rc != 0 or not os.path.isfile(cdb):
        rec["missing_tools"] = qemu_missing_from(out)
        return degrade_generic(tree, rec, files, "meson setup failed: " + out.strip()[-300:])
    entries = json.load(open(cdb))
    entries += fill_gaps(entries, tree, files)
    rec["mode"] = "meson"
    rec["coverage"] = coverage(tree, files, entries)
    finish_cdb(tree, entries, rec, "clang")
    return "ok"


def prep_make(tree, rec, jobs, log):
    files = generic_files(tree)
    mf = next((m for m in ("GNUmakefile", "makefile", "Makefile") if os.path.isfile(os.path.join(tree, m))), None)
    if mf and which("make"):
        step("dry-run", "make -n -k (compiler lines, nothing is built)")
        p = subprocess.run(["make", "-C", tree, "-n", "-k"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, errors="replace", timeout=600)
        entries = parse_dry_run(p.stdout, tree)
        rec["steps"].append({"name": "make -n", "entries": len(entries)})
        if entries:
            entries += fill_gaps(entries, tree, files)
            rec["mode"] = "make-dry-run"
            rec["coverage"] = coverage(tree, files, entries)
            finish_cdb(tree, entries, rec, "clang")
            return "ok"
    if not mf:
        # C/C++ files in a tree without a C build (a Rust or Python project's
        # helpers): the synthesised database IS the setup, not a fallback.
        step("synthesize", "compile_flags.txt and a synthesised database (no C build system)")
        entries = synth_cdb(tree, files)
        rec["mode"] = "synthesized"
        rec["note"] = "no C/C++ build system in this tree"
        rec["coverage"] = coverage(tree, files, entries)
        finish_cdb(tree, entries, rec, "clang", strip_probe=False)
        return "ok"
    why = "no compiler lines from make -n (unconfigured autotools tree)"
    if which("bear"):
        why += "; bear is installed but a real build is not run in source trees"
    return degrade_generic(tree, rec, files, why)


# ── rust ───────────────────────────────────────────────────────────────────

def load_toml(path):
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        return None
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except Exception:
        return None


def prep_rust(tree, rec, log):
    r = {}
    rec["rust"] = r
    manifests = []
    for root, dirs, files in os.walk(tree):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        if "Cargo.toml" in files:
            manifests.append(os.path.join(root, "Cargo.toml"))
    r["manifests"] = len(manifests)
    root_toml = os.path.join(tree, "Cargo.toml")
    if os.path.isfile(root_toml) and which("cargo"):
        step("cargo", "cargo metadata --offline")
        env = dict(os.environ, CARGO_NET_OFFLINE="true")
        rc, out = run(["cargo", "metadata", "--offline", "--format-version", "1"], cwd=tree, env=env,
                      log=log, timeout=600)
        if rc == 0:
            r["mode"] = "cargo"
            r["linkedProjects"] = []
            return "ok"
        r["cargo_error"] = out.strip().splitlines()[-1:] if out.strip() else []
    step("rust-project", "rust-project.json from the tree's Cargo.toml files")
    proj = rust_project(tree, manifests)
    if not proj["crates"]:
        r["mode"] = "none"
        return "degraded"
    path = os.path.join(tree, "rust-project.json")
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(proj, fh, indent=1)
    os.replace(path + ".tmp", path)
    r["mode"] = "rust-project"
    r["linkedProjects"] = [path]
    r["crates"] = len(proj["crates"])
    # a generated rust-project.json is a complete, offline setup: in-tree
    # navigation works; only crates.io dependencies stay unresolved
    if r.get("cargo_error"):
        r["note"] = "cargo metadata --offline failed; using the generated rust-project.json"
    return "ok"


def rust_project(tree, manifests):
    """A rust-project.json: one crate per in-tree package (lib and bins),
    dependencies by in-tree name (path deps and workspace deps that resolve
    to an in-tree package), default features as cfgs, the toolchain sysroot."""
    pkgs = {}
    ws_deps = {}
    for m in manifests:
        t = load_toml(m)
        if not t:
            continue
        ws = t.get("workspace") or {}
        for name, spec in (ws.get("dependencies") or {}).items():
            if isinstance(spec, dict) and "path" in spec:
                ws_deps[name] = os.path.normpath(os.path.join(os.path.dirname(m), spec["path"]))
        pkg = t.get("package")
        if not pkg or not isinstance(pkg.get("name"), str):
            continue
        d = os.path.dirname(m)
        lib = (t.get("lib") or {}).get("path") or "src/lib.rs"
        ed = pkg.get("edition")
        edition = ed if isinstance(ed, str) else "2021"
        feats = t.get("features") or {}
        default = set()
        stack = list(feats.get("default", []))
        while stack:
            f = stack.pop()
            if isinstance(f, str) and f not in default and not f.startswith("dep:") and "/" not in f:
                default.add(f)
                stack += [x for x in feats.get(f, []) if isinstance(x, str)]
        deps = {}
        for sect in ("dependencies", "dev-dependencies", "build-dependencies"):
            for name, spec in (t.get(sect) or {}).items():
                if isinstance(spec, dict):
                    if "path" in spec:
                        deps[name] = os.path.normpath(os.path.join(d, spec["path"]))
                    elif spec.get("workspace"):
                        deps[name] = ("ws", spec.get("package", name))
        bins = []
        for b in t.get("bin") or []:
            if isinstance(b, dict) and b.get("path"):
                bins.append(os.path.join(d, b["path"]))
        if os.path.isfile(os.path.join(d, "src/main.rs")):
            bins.append(os.path.join(d, "src/main.rs"))
        pkgs[d] = {"name": pkg["name"], "dir": d, "lib": os.path.join(d, lib), "edition": edition,
                   "features": sorted(default), "all_features": sorted(k for k in feats if k != "default"),
                   "deps": deps, "bins": bins}
    crates, index = [], {}
    order = sorted(pkgs)
    for d in order:
        p = pkgs[d]
        if os.path.isfile(p["lib"]):
            index[d] = len(crates)
            crates.append({"pkg": d, "root": p["lib"], "is_lib": True})
    for d in order:
        for b in pkgs[d]["bins"]:
            if os.path.isfile(b):
                crates.append({"pkg": d, "root": b, "is_lib": False})
    out = []
    for c in crates:
        p = pkgs[c["pkg"]]
        deps = []
        for name, target in p["deps"].items():
            if isinstance(target, tuple):
                target = ws_deps.get(target[1])
            if target in index:
                deps.append({"crate": index[target], "name": name.replace("-", "_")})
        if not c["is_lib"] and c["pkg"] in index:
            deps.append({"crate": index[c["pkg"]], "name": p["name"].replace("-", "_")})
        out.append({
            "display_name": p["name"], "root_module": c["root"], "edition": p["edition"],
            "deps": deps, "is_workspace_member": True,
            "cfg": ['feature="%s"' % f for f in p["features"]] + ["debug_assertions"],
            "source": {"include_dirs": [p["dir"]], "exclude_dirs": [os.path.join(p["dir"], "target")]},
        })
    proj = {"crates": out}
    if which("rustc"):
        rc, sysroot = run(["rustc", "--print", "sysroot"], timeout=60)
        if rc == 0 and os.path.isdir(sysroot.strip()):
            proj["sysroot"] = sysroot.strip()
    return proj


def prep_python(tree, rec):
    rec["python"] = {"root": tree, "server": "ty", "ty": tool_version("ty")}
    return "ok"


# ── main ───────────────────────────────────────────────────────────────────

def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project")
    ap.add_argument("tree")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--no-nice", action="store_true")
    a = ap.parse_args(argv)
    tree = os.path.abspath(a.tree)
    if not os.path.isdir(tree):
        print("no such tree: " + tree, file=sys.stderr)
        return 2
    if not a.no_nice:
        try:
            os.nice(19)
        except OSError:
            pass
        if which("ionice"):
            subprocess.run(["ionice", "-c3", "-p", str(os.getpid())], stderr=subprocess.DEVNULL)
    lock = open(os.path.join(tree, ".src_prepare.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("::step busy another src_prepare is running on this tree", flush=True)
        return 3
    recp = os.path.join(tree, ".src_prepare.json")
    old = {}
    try:
        old = json.load(open(recp))
    except Exception:
        pass
    OLD_REC.clear()
    OLD_REC.update(old)
    head, desc = git_head(tree)
    kinds = detect_kinds(a.project, tree)
    missing_now = sorted(set(kernel_missing())) if "kernel" in kinds else []
    if (not a.force and old.get("schema") == SCHEMA and old.get("head") == head and head
            and old.get("status") in ("ok", "degraded") and old.get("kinds") == kinds
            # rerun only when a tool that was missing has been installed since
            and not (set(old.get("missing_probe", [])) - set(missing_now))
            and not ("llvm" in kinds and old.get("results", {}).get("llvm", {}).get("configure_args") != llvm_args())
            # or a QEMU build is narrower than what can be configured now
            and not ("qemu" in kinds and (old.get("results", {}).get("qemu", {}).get("configure_args")
                                          != qemu_candidates()[0]))):
        print("::step skip already prepared (%s, %s)" % (old.get("status"), desc), flush=True)
        return 0
    log = os.path.join(tree, ".src_prepare.log")
    open(log, "w").close()
    rec = {"schema": SCHEMA, "project": a.project, "tree": tree, "head": head, "describe": desc,
           "kinds": kinds, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "status": "running",
           "missing_probe": missing_now, "results": {}}
    rec["tools"] = {t: tool_version(t) for t in ("clang", "clangd", "make", "meson", "ninja", "cmake", "cargo",
                                                  "rust-analyzer", "ty", "ctags", "flex", "bison", "bear")}
    with open(recp + ".tmp", "w") as fh:
        json.dump(rec, fh, indent=1)
    os.replace(recp + ".tmp", recp)
    statuses = []
    for k in kinds:
        r = {"steps": []}
        rec["results"][k] = r
        t = time.time()
        step(k, "preparing (%s)" % k)
        try:
            if k == "kernel":
                st = prep_kernel(tree, r, a.jobs, log)
            elif k == "qemu":
                st = prep_qemu(tree, r, a.jobs, log)
            elif k == "llvm":
                st = prep_llvm(tree, r, a.jobs, log)
            elif k == "cmake":
                st = prep_cmake(tree, r, a.jobs, log)
            elif k == "meson":
                st = prep_meson(tree, r, a.jobs, log)
            elif k == "make":
                st = prep_make(tree, r, a.jobs, log)
            elif k == "rust":
                st = prep_rust(tree, r, log)
            elif k == "python":
                st = prep_python(tree, r)
            else:
                st = "ok"
        except Exception as e:  # keep going with the other kinds
            import traceback
            r["error"] = traceback.format_exc()[-2000:]
            st = "failed"
        r["status"] = st
        r["secs"] = round(time.time() - t, 1)
        statuses.append(st)
    miss = set()
    for r in rec["results"].values():
        miss |= set(r.get("missing_tools") or [])
    rec["missing_packages"] = sorted({PKG.get(m, m) for m in miss})
    rec["status"] = ("failed" if "failed" in statuses and len(set(statuses)) == 1
                     else "degraded" if ("degraded" in statuses or "failed" in statuses) else "ok")
    rec["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    rec["secs"] = round(time.time() - T0, 1)
    with open(recp + ".tmp", "w") as fh:
        json.dump(rec, fh, indent=1)
    os.replace(recp + ".tmp", recp)
    print("::step done %s in %.0fs%s" % (rec["status"], rec["secs"],
          (" (missing: " + ", ".join(rec["missing_packages"]) + ")") if rec["missing_packages"] else ""), flush=True)
    return 1 if rec["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
