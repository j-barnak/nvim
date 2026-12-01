#!/usr/bin/env python3
"""A compile_commands.json for a Linux tree that covers (nearly) every file.

    kernel_cdb.py <tree> [--arch x86_64,arm64,...] [--out FILE] [--jobs N]
                  [--yes] [--keep-going-only] [--report FILE] [--force]

A defconfig database only knows the files (and #ifdef branches) that one
.config builds. This one is the union of several RECORD-ONLY builds:

  for each arch (default: x86_64 first, then arm64, riscv, arm, powerpc,
  s390, loongarch, mips), in O=<tree>/.cdb/<arch>:
    make LLVM=<-suffix> ARCH=<arch> allmodconfig      (RUST off; --yes adds
                                                       an allyesconfig pass)
    make ... -k prepare                                (generated headers)
    make ... -k CC=<recorder> all                      (nothing is compiled)

  The recorder stands in for $(CC): an invocation that compiles one source
  file to an object (-c ... -o x.o) is appended to <O>/.cdb-log.jsonl
  (argv, cwd, source) and answered with an empty object and dependency file,
  so Kbuild walks on; anything else (version probes, cc-option tests,
  asm-offsets' -S) runs the real clang. `make -k` keeps a failing directory
  (links of the empty objects, objtool, vdso) from stopping the walk.

Merge: one entry per source file, the first arch in --arch order that
compiled it wins (x86_64 by default), so arch/arm64/** and arm-only drivers
come from arm64 and so on. Then every .c/.S of the tree that no arch
compiled (tools/, samples/, choice-exclusive configs, dead code) gets a
synthetic entry copied from the nearest compiled file (same directory, else
the closest ancestor; the same arch for arch/<a>/**), retargeted at the
file. The report (JSON, --report; default <tree>/.cdb/report.json) lists
per top-level directory how many files are compiled-real / synthetic /
none, per arch how many entries each record build produced, the time per
step, and the synthetic files.

Limits that no database can lift: a compile sees ONE side of an #if; branches
that are mutually exclusive (a choice between two allocators, two
endiannesses) can never all be active in one entry. clangd greys those out
as inactive regions and gd/hover inside them answer nothing; the :Docs source
trees fall back to ctags (.srctags) and then ripgrep there
(lua/config/src_lsp.lua), and an owner's checkout keeps its own tag search.

Needs: make, flex, bison, bc, perl and an LLVM toolchain (clang, ld.lld,
llvm-ar/nm/objcopy/objdump/readelf/strip; versioned names such as clang-23
are found). libelf-dev only matters for objtool, which this never needs: without it
objtool is stubbed out (see HOST_RECORDER).
Exit 0 = database written, 1 = nothing usable, 2 = usage, 3 = missing tools.

Resumable: an arch whose record build finished (<O>/.cdb-done) is not
redone unless --force; Ctrl-C / SIGTERM leaves the finished arches in place.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ARCHES = ["x86_64", "arm64", "riscv", "arm", "powerpc", "s390", "loongarch", "mips"]
SRC_ARCH_DIR = {"x86_64": "x86", "i386": "x86", "arm64": "arm64", "riscv": "riscv", "arm": "arm",
                "powerpc": "powerpc", "s390": "s390", "loongarch": "loongarch", "mips": "mips"}
LLVM_TOOLS = ["clang", "ld.lld", "llvm-ar", "llvm-nm", "llvm-objcopy", "llvm-objdump", "llvm-readelf", "llvm-strip"]
SRC_EXTS = (".c", ".S")
SKIP = {".git", ".cdb", ".build", ".cache", "build"}

RECORDER = r'''#!/usr/bin/env python3
# kernel_cdb.py recorder: logs object compiles, answers them with empty files.
import json, os, sys
real = os.environ["KCDB_REAL"]
a = sys.argv[1:]
def passthru():
    os.execvp(real, [real] + a)
if "-c" not in a or "-o" not in a or "-S" in a or "-E" in a:
    passthru()
out = a[a.index("-o") + 1] if a.index("-o") + 1 < len(a) else ""
srcs = [x for x in a if x.endswith((".c", ".S")) and not x.startswith("-") and os.path.isfile(x)]
if len(srcs) != 1 or not out.endswith(".o"):
    passthru()
rec = json.dumps({"directory": os.getcwd(), "file": srcs[0], "arguments": [real] + a, "output": out})
fd = os.open(os.environ["KCDB_LOG"], os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
os.write(fd, (rec + "\n").encode())
os.close(fd)
# objects other build steps read are really compiled: scripts/mod/empty.o
# (-> elfconfig.h) and the vDSOs, which `prepare` links to generate
# vdso-offsets.h; everything else gets an empty stand-in
src_abs = os.path.abspath(srcs[0])
if "/scripts/" in src_abs or out.startswith("scripts/") or "/vdso" in src_abs or "/vdso" in out:
    passthru()
dep = None
for i, x in enumerate(a):
    if x.startswith("-Wp,-MMD,") or x.startswith("-Wp,-MD,"):
        dep = x.split(",", 2)[2]
    elif x == "-MF" and i + 1 < len(a):
        dep = a[i + 1]
open(out, "w").close()
if dep:
    with open(dep, "w") as fh:
        fh.write("%s: %s\n" % (out, srcs[0]))
'''

# Stands in for $(HOSTCC) when libelf-dev is missing: objtool and
# resolve_btfids (prerequisites of `prepare`, built with libelf) become an
# empty object per source and a no-op executable; nothing recorded needs them.
HOST_RECORDER = r'''#!/usr/bin/env python3
import os, sys
real = os.environ["KCDB_REAL_HOST"]
a = sys.argv[1:]
LIBELF_DIRS = ("/tools/objtool/", "/tools/bpf/resolve_btfids/")
out = a[a.index("-o") + 1] if "-o" in a and a.index("-o") + 1 < len(a) else ""
srcs = [x for x in a if x.endswith(".c") and not x.startswith("-")]
if "-c" in a and srcs and all(any(d in os.path.abspath(s) for d in LIBELF_DIRS) for s in srcs):
    dep = None
    for i, x in enumerate(a):
        if x.startswith(("-Wp,-MD,", "-Wp,-MMD,")):
            dep = x.split(",", 2)[2]
        elif x == "-MF" and i + 1 < len(a):
            dep = a[i + 1]
    if dep:
        with open(dep, "w") as fh:
            fh.write("%s: %s\n" % (out, srcs[0]))
    os.execvp(real, [real, "-c", "-x", "c", os.devnull, "-o", out])
if "-c" not in a and "-E" not in a and out and any(out.endswith(d + n) for d, n in
        (("/tools/objtool/", "objtool"), ("/tools/bpf/resolve_btfids/", "resolve_btfids"))):
    with open(out, "w") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(out, 0o755)
    sys.exit(0)
os.execvp(real, [real] + a)
'''

_stop = False


def on_signal(signum, frame):
    global _stop
    _stop = True
    raise KeyboardInterrupt


def log(msg):
    print("::step %s" % msg, flush=True)


def find_llvm():
    """(suffix, {tool: path}) for the newest complete LLVM toolchain: the
    unversioned names (suffix "") or <tool>-<N>."""
    for suf in ["-%d" % v for v in range(40, 13, -1)] + [""]:
        paths = {t: shutil.which(t + suf) for t in LLVM_TOOLS}
        if all(paths.values()):
            return suf, paths
    return None, {}


def missing_tools():
    miss = [t for t in ("make", "flex", "bison", "bc", "perl") if not shutil.which(t)]
    if find_llvm()[0] is None:
        miss.append("llvm")
    return miss


def run(argv, cwd, logf, env=None, timeout=None):
    t = time.time()
    with open(logf, "a") as fh:
        fh.write("\n$ %s\n" % " ".join(argv))
        fh.flush()
        p = subprocess.run(argv, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT, timeout=timeout)
    return p.returncode, round(time.time() - t, 1)


def set_config(tree, obj, opts):
    cfg = os.path.join(tree, "scripts", "config")
    if os.path.isfile(cfg):
        subprocess.run([cfg, "--file", os.path.join(obj, ".config")] + opts, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)


def have_libelf(cc):
    p = subprocess.run([cc, "-E", "-x", "c", "-"], input="#include <gelf.h>\n", text=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p.returncode == 0


def record_arch(tree, arch, jobs, suf, real_cc, force, yes, logdir, gcc=False):
    obj = os.path.join(tree, ".cdb", arch)
    os.makedirs(obj, exist_ok=True)
    done = os.path.join(obj, ".cdb-done")
    jl = os.path.join(obj, ".cdb-log.jsonl")
    info = {"arch": arch}
    if os.path.isfile(done) and os.path.isfile(jl) and not force:
        info["resumed"] = True
        return jl, info
    logf = os.path.join(logdir, "make-%s.log" % arch)
    open(logf, "w").close()
    wrap = os.path.join(tree, ".cdb", "recorder")
    with open(wrap, "w") as fh:
        fh.write(RECORDER)
    os.chmod(wrap, 0o755)
    if gcc:
        # older trees whose scripts cannot parse today's LLVM versions
        # (5.x's lld-version.sh): the host's gcc, native arch only
        real_cc = shutil.which("gcc")
        base = ["make", "-C", tree, "O=" + obj, "ARCH=" + arch, "HOSTCC=gcc"]
        info["toolchain"] = "gcc"
    else:
        base = ["make", "-C", tree, "O=" + obj, "ARCH=" + arch, "LLVM=" + (suf or "1")]
    env = dict(os.environ, KCDB_REAL=real_cc, KCDB_LOG=jl, KCDB_REAL_HOST=real_cc)
    if not have_libelf(real_cc):
        hw = os.path.join(tree, ".cdb", "host-recorder")
        with open(hw, "w") as fh:
            fh.write(HOST_RECORDER)
        os.chmod(hw, 0o755)
        base.append("HOSTCC=" + hw)
        info["objtool"] = "stubbed (libelf-dev missing)"
    configs = ["allmodconfig"] + (["allyesconfig"] if yes else [])
    if os.path.exists(jl):
        os.remove(jl)
    for cfgname in configs:
        log("%s: %s" % (arch, cfgname))
        rc, s = run(base + [cfgname], tree, logf, env)
        info[cfgname + "_secs"] = s
        if rc != 0:
            info["error"] = "%s failed (see %s)" % (cfgname, logf)
            return None, info
        # Rust would really compile; BTF needs pahole and a real link;
        # neither adds C files to the database.
        set_config(tree, obj, ["--disable", "RUST", "--disable", "DEBUG_INFO_BTF", "--disable", "WERROR",
                               "--disable", "MODVERSIONS", "--disable", "LTO_CLANG"])
        run(base + ["olddefconfig"], tree, logf, env)
        log("%s: prepare (generated headers)" % arch)
        rc, s = run(base + ["-k", "-j%d" % jobs, "prepare"], tree, logf, env)
        info[cfgname + "_prepare_secs"] = s
        log("%s: record-only build" % arch)
        rc, s = run(base + ["-k", "-j%d" % jobs, "CC=" + wrap, "all"], tree, logf, env)
        info[cfgname + "_record_secs"] = s
    n = sum(1 for _ in open(jl)) if os.path.isfile(jl) else 0
    info["recorded"] = n
    if n < 200:  # a handful from prepare only: the walk itself failed
        info["error"] = "record build logged nothing (see %s)" % logf
        return None, info
    open(done, "w").close()
    return jl, info


def walk(tree):
    out = []
    for root, dirs, files in os.walk(tree):
        rel = os.path.relpath(root, tree)
        rel = "" if rel == "." else rel
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        for f in files:
            if f.endswith(SRC_EXTS):
                out.append((rel + "/" + f) if rel else f)
    return out


def norm_file(e):
    f = e["file"]
    return os.path.normpath(f if os.path.isabs(f) else os.path.join(e["directory"], f))


def retarget(tmpl, tree, rel, tmpl_rel):
    """A synthetic entry for tree-relative `rel` from compiled entry `tmpl`
    (whose file is `tmpl_rel`): same flags, its directory pair and KBUILD_*
    names switched to the new file, output under .cdb/synthetic."""
    d, td = os.path.dirname(rel), os.path.dirname(tmpl_rel)
    base = os.path.splitext(os.path.basename(rel))[0]
    mod = re.sub(r"[^A-Za-z0-9_]", "_", base)
    absf = os.path.join(tree, rel)
    old_abs = norm_file(tmpl)
    args, skip = [], False
    srctree_rel = os.path.relpath(tree, tmpl["directory"])  # usually ../..
    for a in tmpl["arguments"]:
        if skip:
            skip = False
            args.append(os.path.join(tree, ".cdb", "synthetic", os.path.splitext(rel)[0] + ".o"))
            continue
        if a == "-o":
            skip = True
            args.append(a)
            continue
        if a == tmpl["file"] or (a.endswith(SRC_EXTS) and not a.startswith("-")
                                and os.path.normpath(os.path.join(tmpl["directory"], a)) == old_abs):
            args.append(absf)
            continue
        if td and a == "-I" + os.path.join(srctree_rel, td):
            a = "-I" + os.path.join(tree, d)
        elif td and a == "-I" + td:
            a = "-I" + d
        elif a.startswith("-DKBUILD_MODFILE="):
            a = '-DKBUILD_MODFILE="%s"' % os.path.splitext(rel)[0]
        elif a.startswith("-DKBUILD_BASENAME="):
            a = '-DKBUILD_BASENAME="%s"' % mod
        elif a.startswith("-DKBUILD_MODNAME="):
            a = '-DKBUILD_MODNAME="%s"' % mod
        elif a.startswith("-D__KBUILD_MODNAME="):
            a = "-D__KBUILD_MODNAME=kmod_" + mod
        elif a.startswith(("-Wp,-MMD,", "-Wp,-MD,")):
            continue
        args.append(a)
    args.insert(1, "-I" + os.path.join(tree, d))
    if rel.endswith(".S") and not tmpl_rel.endswith(".S"):
        args = [x for x in args if not x.startswith("-std=")]
        args.insert(1, "-D__ASSEMBLY__")
        args.insert(1, "assembler-with-cpp")
        args.insert(1, "-x")
    return {"directory": tmpl["directory"], "file": absf, "arguments": args}


def merge(tree, logs, order):
    """One entry per file, first arch in `order` wins. Returns (entries by
    abs file, arch by abs file)."""
    best, arch_of = {}, {}
    for arch in order:
        jl = logs.get(arch)
        if not jl or not os.path.isfile(jl):
            continue
        with open(jl) as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                f = norm_file(e)
                if f in best or not os.path.isfile(f):
                    continue
                # warnings and dependency-file flags do not change the AST
                # (and clangd's diagnostics are off in the :Docs trees);
                # dropping them halves the database
                args = [a for a in e["arguments"]
                        if not (a.startswith("-W") and not a.startswith(("-Wa,", "-Wl,")))]
                best[f] = {"directory": e["directory"], "file": f, "arguments": args}
                arch_of[f] = arch
    return best, arch_of


def tools_entry(tree, rel):
    """tools/ is user space (perf, bpftool, selftests, objtool...): kernel
    flags would hide libc. Its own include tree, the tool's dirs, libc."""
    parts = rel.split("/")
    host = SRC_ARCH_DIR.get(os.uname().machine.replace("aarch64", "arm64"), "x86")
    incs = ["tools/include", "tools/include/uapi", "tools/arch/%s/include" % host,
            "tools/arch/%s/include/uapi" % host, "tools/lib"]
    if len(parts) > 2:
        tool = "/".join(parts[:2])
        incs += [tool, tool + "/include", tool + "/util", tool + "/lib"]
    incs.append(os.path.dirname(rel))
    absf = os.path.join(tree, rel)
    args = ["clang", "-std=gnu11", "-D_GNU_SOURCE", "-D__EXPORTED_HEADERS__"]
    args += ["-I" + os.path.join(tree, d) for d in incs if os.path.isdir(os.path.join(tree, d))]
    if rel.endswith(".S"):
        args += ["-x", "assembler-with-cpp"]
    args += ["-c", absf]
    return {"directory": tree, "file": absf, "arguments": args}


def synthesize(tree, best, arch_of, files, order):
    """Entries for every file in `files` (tree-relative) that no arch
    compiled. Template: nearest compiled file by directory; for arch/<a>/**
    only templates of that arch's tree."""
    by_dir = {}
    for f, e in best.items():
        rel = os.path.relpath(f, tree)
        if rel.startswith(".."):
            continue
        key = os.path.dirname(rel)
        cur = by_dir.get(key)
        # prefer a .c template, and the first arch in order
        if cur is None or (cur["file"].endswith(".S") and f.endswith(".c")):
            by_dir[key] = e
    fallback = {}
    for a in order:
        for f, arch in arch_of.items():
            if arch == a and f.endswith(".c"):
                fallback[a] = best[f]
                break
    native = next((fallback[a] for a in order if a in fallback), None)
    out, src = {}, {}
    for rel in files:
        absf = os.path.join(tree, rel)
        if absf in best:
            continue
        if rel.startswith("tools/"):
            out[absf] = tools_entry(tree, rel)
            src[absf] = "(user-space tools/ flags)"
            continue
        d = os.path.dirname(rel)
        tmpl = None
        while True:
            if d in by_dir:
                tmpl = by_dir[d]
                break
            if not d or d == "arch":
                break
            d = os.path.dirname(d)
        if tmpl is None:
            m = re.match(r"arch/([^/]+)/", rel)
            want = next((a for a in order if SRC_ARCH_DIR.get(a) == (m and m.group(1))), None)
            tmpl = fallback.get(want) or native
        if tmpl is None:
            continue
        out[absf] = retarget(tmpl, tree, rel, os.path.relpath(tmpl["file"], tree))
        src[absf] = os.path.relpath(tmpl["file"], tree)
    return out, src


def report_dirs(tree, files, real, synth):
    per = {}
    for rel in files:
        top = rel.split("/", 1)[0] if "/" in rel else "."
        if rel.startswith("arch/"):
            top = "/".join(rel.split("/")[:2])
        r = per.setdefault(top, {"real": 0, "synthetic": 0, "none": 0})
        absf = os.path.join(tree, rel)
        r["real" if absf in real else "synthetic" if absf in synth else "none"] += 1
    tot = {"real": 0, "synthetic": 0, "none": 0}
    for r in per.values():
        for k in tot:
            tot[k] += r[k]
    n = sum(tot.values())
    tot["files"] = n
    tot["pct_real"] = round(100.0 * tot["real"] / n, 1) if n else None
    tot["pct_any"] = round(100.0 * (tot["real"] + tot["synthetic"]) / n, 2) if n else None
    return per, tot


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("tree")
    ap.add_argument("--arch", default=",".join(ARCHES))
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--yes", action="store_true", help="also an allyesconfig pass per arch")
    ap.add_argument("--force", action="store_true", help="redo arches already recorded")
    ap.add_argument("--no-nice", action="store_true")
    a = ap.parse_args(argv)
    tree = os.path.abspath(a.tree)
    if not (os.path.isfile(os.path.join(tree, "Kbuild")) and os.path.isfile(os.path.join(tree, "Makefile"))):
        print("not a kernel tree: " + tree, file=sys.stderr)
        return 2
    miss = missing_tools()
    if miss:
        print("::missing %s" % " ".join(miss), flush=True)
        print("kernel_cdb: missing %s (Ubuntu: apt install %s)" % (
            ", ".join(miss), " ".join("clang lld llvm" if m == "llvm" else m for m in miss)), file=sys.stderr)
        return 3
    if not a.no_nice:
        try:
            os.nice(19)
        except OSError:
            pass
        if shutil.which("ionice"):
            subprocess.run(["ionice", "-c3", "-p", str(os.getpid())], stderr=subprocess.DEVNULL)
    signal.signal(signal.SIGTERM, on_signal)
    suf, paths = find_llvm()
    order = [x for x in a.arch.split(",") if x]
    out = a.out or os.path.join(tree, "compile_commands.json")
    logdir = os.path.join(tree, ".cdb")
    os.makedirs(logdir, exist_ok=True)
    rep = {"tree": tree, "llvm": suf or "unversioned", "arches": {}, "started": time.strftime("%FT%T")}
    t0 = time.time()
    logs = {}
    try:
        for arch in order:
            t = time.time()
            jl, info = record_arch(tree, arch, a.jobs, suf, paths["clang"], a.force, a.yes, logdir)
            if not jl and SRC_ARCH_DIR.get(arch) == SRC_ARCH_DIR.get(os.uname().machine.replace("aarch64", "arm64")) \
                    and shutil.which("gcc"):
                log("%s: LLVM walk failed; again with gcc" % arch)
                jl, info = record_arch(tree, arch, a.jobs, suf, paths["clang"], True, a.yes, logdir, gcc=True)
            info["secs"] = round(time.time() - t, 1)
            rep["arches"][arch] = info
            log("%s: %s entries recorded in %.0fs%s" % (arch, info.get("recorded", "resumed"), info["secs"],
                                                       (" — " + info["error"]) if info.get("error") else ""))
            if jl:
                logs[arch] = jl
    except KeyboardInterrupt:
        rep["interrupted"] = True
        log("interrupted; writing what the finished arches recorded")
    if not logs:
        print("kernel_cdb: no arch recorded anything", file=sys.stderr)
        return 1
    log("merging %d arches" % len(logs))
    best, arch_of = merge(tree, logs, order)
    gcc_entries = [e for e in best.values() if "gcc" in os.path.basename(e["arguments"][0])]
    if gcc_entries:
        sys.path.insert(0, HERE)
        from src_prepare import unknown_flags
        bad = unknown_flags(gcc_entries, paths["clang"])
        rep["stripped_gcc_flags"] = sorted(bad)
        for e in gcc_entries:
            e["arguments"] = [x for x in e["arguments"] if x not in bad]
    files = walk(tree)
    synth, synth_from = synthesize(tree, best, arch_of, files, order)
    per, tot = report_dirs(tree, files, best, synth)
    entries = list(best.values()) + list(synth.values())
    entries = [e for e in entries if os.path.isfile(e["file"])]
    tmp = out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(entries, fh, indent=0, separators=(",", ":"))
    os.replace(tmp, out)
    per_arch = {}
    for f, ar in arch_of.items():
        per_arch[ar] = per_arch.get(ar, 0) + 1
    rep.update({
        "generator": "kernel_cdb.py", "out": out, "entries": len(entries), "real": len(best),
        "synthetic": len(synth), "entries_won_per_arch": per_arch, "per_dir": per, "total": tot,
        "secs": round(time.time() - t0, 1),
        "exclusive_ifdefs": "One compile sees one side of each #if: mutually exclusive branches "
                            "(choices, endianness, 32/64-bit) stay inactive in clangd; gd there falls "
                            "back to ctags/ripgrep.",
        "synthetic_files": {os.path.relpath(f, tree): t for f, t in sorted(synth_from.items())},
    })
    rp = a.report or os.path.join(logdir, "report.json")
    with open(rp, "w") as fh:
        json.dump(rep, fh, indent=1)
    # marks the database as ours, so it may be replaced later without asking
    with open(os.path.join(logdir, "generated-by"), "w") as fh:
        json.dump({"generator": "kernel_cdb.py", "out": out, "at": time.strftime("%FT%T")}, fh)
    log("done: %d entries (%d real, %d synthetic), %.2f%% of %d .c/.S files, %.0fs" % (
        len(entries), len(best), len(synth), tot["pct_any"] or 0, tot["files"], rep["secs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
