#!/usr/bin/env python3
"""Rustdoc of a published crate built on this machine, for the items docs.rs
does not show.

    rustdoc_local.py build SPEC                 build it (prints the doc dir)
    rustdoc_local.py page SPEC!REL              the HTML of one page on stdout
    rustdoc_local.py items SPEC                 the item paths of its all.html

SPEC is CRATE@VERSION[+FEATURE+FEATURE][~nd][~native][:TARGET]
(~nd: no default features; ~git: a crate of the LibAFL workspace at tag
VERSION that crates.io does not have, built from the tag's source; ~native: no DOCS_RS, the build scripts run in
full; ~oldmeson: with ~native, QEMU configured by meson 1.9.2 from a private
venv). A build directory name holds no "~": meson shell-quotes such paths in
QEMU's link response file and libafl_qemu_build 0.16.1 passes the quotes on to
ld ("cannot find '--dynamic-list=...'"):

  libafl_nyx@0.16.1                    the crate's default features, Linux
  libafl_qemu@0.16.1+systemmode+x86_64~nd     those features, no default ones
  libafl_frida@0.16.1:aarch64-unknown-linux-gnu  for another target

Why. docs.rs builds each crate once, with the features and target its
manifest asks for, so whatever that build compiles out is published nowhere:

  libafl_nyx       built for x86_64-apple-darwin there: every item is
                   cfg(target_os = "linux"), so the docs are the crate page
  libafl_qemu      built with usermode + x86_64: the systemmode API (Bios,
                   HostMemorySegments ...) and the per-architecture items
                   (capstone_thumb under arm) do not exist in that build
  libafl           built with all features: corpus_btreemap hides
                   TestcaseStorageItem, std hides the no-std items
  libafl_frida     built for x86_64 Linux: the aarch64 helpers and the
                   Apple-only pthread hooks are compiled out
  Windows-only     libafl_bolts::direct_log, libafl's windows hooks ...

docsbuild.py reads such pages through the recipe opt `rustdoclocal=SPEC`
(SPEC's CRATE may be `*`: the crate named in the URL). The index keeps the
docs.rs URL as the page's key, with `?variant=TAG` for a page that only a
variant build documents; page() puts a one-line note at the top of such a
page saying which build it comes from.

The build: a scratch package in ~/Scratch/docs/rustdoc/<SPEC as a name>
depending on CRATE = "=VERSION" (default-features and features as SPEC
says) from crates.io, `cargo fetch` (the only network use), then
`choom -n 1000 -- nice -n 10 cargo doc -p CRATE --no-deps --offline -j 4
[--target T]` (CARGO_BUILD_JOBS=4, MAKEFLAGS=-j4, TMPDIR under the root,
started only with >= 4 GB available), with CARGO_TARGET_DIR in that directory and DOCS_RS=1 (what docs.rs sets: build
scripts that compile native parts - libafl_nyx's QEMU-Nyx, libafl_qemu's
QEMU - skip them; rustdoc does not link, so the items still document). It is
reused while its all.html exists.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import html as htmlmod
import os
import re
import shutil
import subprocess
import sys

# Builds live on disk, never under /tmp (RAM-backed here): a QEMU build there
# competes with the build itself for memory.
ROOT = os.path.expanduser(os.environ.get("NVIM_RUSTDOC_LOCAL", "~/Scratch/docs/rustdoc"))
# One heavy build at a time, with bounded parallelism, as the first process the
# OOM killer picks (choom 1000), and only with this much memory available:
# compiling QEMU with unbounded jobs once took the whole session down.
JOBS = 4
MIN_AVAILABLE_MB = 4096


def _available_mb():
    try:
        with open("/proc/meminfo") as fh:
            for l in fh:
                if l.startswith("MemAvailable:"):
                    return int(l.split()[1]) // 1024
    except OSError:
        pass
    return 0


def _wait_for_memory(timeout=1800):
    import time
    t0 = time.time()
    while _available_mb() < MIN_AVAILABLE_MB:
        if time.time() - t0 > timeout:
            raise RuntimeError("less than %d MB available for %d s: not starting the build"
                               % (MIN_AVAILABLE_MB, timeout))
        time.sleep(30)
SPEC = re.compile(r"^([\w-]+)@([\w.-]+?)(?:\+([\w,+-]+?))?((?:~\w+)*)(?::([\w-]+))?$")


def flags(spec):
    m = SPEC.match(spec)
    return set((m.group(4) or "").split("~")) - {""} if m else set()


def parse(spec):
    m = SPEC.match(spec)
    if not m:
        raise RuntimeError("bad rustdoc-local spec %r" % spec)
    crate, version, feats, fl, target = m.groups()
    # features separated by "," or "+" (a recipes.tsv opt value cannot hold ",")
    return crate, version, [f for f in re.split(r"[,+]", feats or "") if f], "nd" in (fl or ""), target


def _dirname(crate, version, feats, nd, target, fl=()):
    name = "%s-%s" % (crate, version)
    if feats:
        name += "+" + "+".join(feats)
    if nd:
        name += "_nd"     # not "~": meson shell-quotes such paths in its link
        #                   response files, and libafl_qemu_build 0.16.1 then
        #                   passes '--dynamic-list=...' to ld quotes and all
    for f in sorted(fl):
        if f not in ("nd",):
            name += "_" + f
    if target:
        name += "@" + target     # not ":": cargo puts the dir in LD_LIBRARY_PATH
    return name


def doc_dir(spec):
    crate, version, feats, nd, target = parse(spec)
    d = os.path.join(ROOT, _dirname(crate, version, feats, nd, target, flags(spec)))
    return d, os.path.join(d, "target", *([target] if target else []), "doc", lib_name(spec))


def lib_name(spec):
    """The crate's library name, its docs directory (a ~git crate may rename
    it: libafl_libfuzzer_runtime's [lib] is afl_libfuzzer_runtime)."""
    crate, version = parse(spec)[:2]
    if "git" in flags(spec):
        with open(os.path.join(git_crate_dir(crate, version), "Cargo.toml"), encoding="utf-8") as fh:
            m = re.search(r'^\[lib\][^\[]*?^name\s*=\s*"([^"]+)"', fh.read(), re.M | re.S)
        if m:
            return m.group(1).replace("-", "_")
    return crate.replace("-", "_")


# ~git crates: the repository whose tag VERSION holds them, cloned once into
# ROOT/src/<name>-<version> (shallow, that tag only)
GIT_REPO = ("LibAFL", "https://github.com/AFLplusplus/LibAFL")


def git_crate_dir(crate, version):
    name, url = GIT_REPO
    tree = os.path.join(ROOT, "src", "%s-%s" % (name, version))
    if not os.path.exists(os.path.join(tree, "Cargo.toml")):
        os.makedirs(os.path.dirname(tree), exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", version, url, tree], check=True,
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    for d, dirs, files in os.walk(tree):
        dirs[:] = [x for x in dirs if x not in (".git", "target", "fuzzers")]
        if "Cargo.toml" in files:
            with open(os.path.join(d, "Cargo.toml"), encoding="utf-8", errors="replace") as fh:
                if re.search(r'^name\s*=\s*"%s"' % re.escape(crate), fh.read(), re.M):
                    return d
    raise RuntimeError("no crate %s in %s" % (crate, tree))


def git_profiles(crate, version, spec):
    """A ~git crate's own workspace profiles ([profile.dev] panic = "abort":
    the libafl_qemu_asan crates are no_std staticlibs that do not compile
    with unwinding): the nearest manifest at or above the crate that has
    [profile.*] sections lends them to the scratch package."""
    if "git" not in flags(spec):
        return ""
    d = git_crate_dir(crate, version)
    stop = os.path.join(ROOT, "src")
    while d.startswith(stop) and d != stop:
        try:
            with open(os.path.join(d, "Cargo.toml"), encoding="utf-8") as fh:
                txt = fh.read()
        except OSError:
            txt = ""
        secs = re.findall(r"^\[profile\.[^\]]+\][^\[]*", txt, re.M)
        if secs:
            return "\n" + "".join(secs)
        d = os.path.dirname(d)
    return ""


MESON_VERSION = "1.9.2"


def ensure_meson_venv():
    """ROOT/meson-venv with meson MESON_VERSION and ninja (created once)."""
    venv = os.path.join(ROOT, "meson-venv")
    meson = os.path.join(venv, "bin", "meson")
    if not os.path.exists(meson):
        subprocess.run([sys.executable, "-m", "venv", venv], check=True)
        subprocess.run([os.path.join(venv, "bin", "pip"), "install", "-q", "meson==" + MESON_VERSION, "ninja"],
                       check=True)
    return venv


def build(spec, timeout=3600):
    crate, version, feats, nd, target = parse(spec)
    d, out = doc_dir(spec)
    if os.path.exists(os.path.join(out, "all.html")):
        return out
    os.makedirs(os.path.join(d, "src"), exist_ok=True)
    src = 'version = "=%s"' % version
    if "git" in flags(spec):
        # ~git: a workspace crate crates.io does not have (publish = false,
        # or never released): a path dependency on the tag's source tree
        src = 'path = "%s"' % git_crate_dir(crate, version)
    dep = '{ %s%s%s }' % (
        src, ", default-features = false" if nd else "",
        (", features = [%s]" % ", ".join('"%s"' % f for f in feats)) if feats else "")
    with open(os.path.join(d, "Cargo.toml"), "w") as fh:
        fh.write('[package]\nname = "rustdoc-local"\nversion = "0.0.0"\nedition = "2021"\npublish = false\n\n'
                 '[dependencies]\n%s = %s\n%s' % (crate, dep, git_profiles(crate, version, spec)))
    with open(os.path.join(d, "src", "lib.rs"), "w") as fh:
        fh.write("#![no_std]\n" if nd else "")
    tmp = os.path.join(ROOT, "tmp")
    os.makedirs(tmp, exist_ok=True)
    env = dict(os.environ, CARGO_TARGET_DIR=os.path.join(d, "target"), CARGO_BUILD_JOBS=str(JOBS),
               MAKEFLAGS="-j%d" % JOBS, TMPDIR=tmp)
    if "native" not in flags(spec):
        # ~native: let the build scripts do their native work (libafl_qemu's
        # systemmode bindings exist only after QEMU itself is configured;
        # the docs.rs stub covers usermode x86_64 alone)
        env["DOCS_RS"] = "1"
    else:
        if "oldmeson" in flags(spec):
            # an older meson for QEMU's configure, from a private venv (QEMU's
            # own pyvenv takes the meson of the python on PATH); not needed for
            # libafl_qemu 0.16.1 once the build dir has no shell-special
            # characters (see _dirname), kept for builds that do need it
            venv = ensure_meson_venv()
            env["PATH"] = os.path.join(venv, "bin") + os.pathsep + env.get("PATH", "")
            env["VIRTUAL_ENV"] = venv
        # QEMU's dtc subproject builds with -Werror, and glibc 2.42's C23
        # memchr returns const for a const argument: discarded-qualifiers
        # breaks libfdt (qemu-libafl-bridge as pinned by libafl_qemu 0.16.1)
        env["CFLAGS"] = (env.get("CFLAGS", "") + " -Wno-error=discarded-qualifiers").strip()
    tgt = ["--target", target] if target else []
    heavy = ["choom", "-n", "1000", "--"] if shutil.which("choom") else []
    for argv in (["cargo", "fetch"],      # every platform's deps (a target's own too)
                 heavy + ["nice", "-n", "10", "cargo", "doc", "-p", crate, "--no-deps", "--offline",
                          "-j", str(JOBS)] + tgt):
        if argv[0] != "cargo":
            _wait_for_memory()
        p = subprocess.run(argv, cwd=d, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout)
        with open(os.path.join(d, "build.log"), "ab") as fh:
            fh.write(b"$ " + " ".join(argv).encode() + b"\n" + p.stdout)
        if p.returncode != 0:
            raise RuntimeError("%s: %s" % (" ".join(argv), p.stdout.decode("utf-8", "replace")[-1500:]))
    if not os.path.exists(os.path.join(out, "all.html")):
        raise RuntimeError("cargo doc wrote no %s/all.html" % out)
    return out


def note(spec):
    crate, version, feats, nd, target = parse(spec)
    bits = []
    if feats:
        bits.append("features " + ", ".join(feats) + (" (no default features)" if nd else ""))
    elif nd:
        bits.append("no default features")
    if target:
        bits.append("target " + target)
    return "Documented from a local rustdoc build of %s %s%s: docs.rs does not show this item." % (
        crate, version, (" with " + "; ".join(bits)) if bits else "")


def page(addr):
    """SPEC!REL[?variant=TAG] -> bytes of the page (with the build's note at
    the top of the article when the address names a variant)."""
    spec, _, rel = addr.partition("!")
    rel, _, query = rel.partition("?")
    out = build(spec)
    path = os.path.normpath(os.path.join(out, rel or "index.html"))
    if not path.startswith(out + os.sep) and path != out:
        raise RuntimeError("outside the crate's docs: %s" % rel)
    with open(path, "rb") as fh:
        data = fh.read()
    if "variant=" in query:
        txt = data.decode("utf-8", "replace")
        n = '<p class="docs-variant-note"><em>%s</em></p>' % htmlmod.escape(note(spec))
        # after the page's heading block (the title and its path line come
        # first), else at the top of the article
        m = re.search(r'<div class="main-heading">', txt)
        end = -1
        if m:
            depth, pos = 0, m.start()
            for t in re.finditer(r"<(/?)div\b[^>]*>", txt[m.start():]):
                depth += -1 if t.group(1) else 1
                if depth == 0:
                    end = m.start() + t.end()
                    break
        if end > 0:
            txt = txt[:end] + n + txt[end:]
        else:
            txt = re.sub(r'(<section id="main-content"[^>]*>)', lambda mm: mm.group(1) + n, txt, count=1)
        data = txt.encode("utf-8")
    return data


def items(spec):
    """Relative page paths of every item the build documents (all.html)."""
    out = build(spec)
    with open(os.path.join(out, "all.html"), encoding="utf-8", errors="replace") as fh:
        txt = fh.read()
    return sorted(set(re.findall(r'href="((?:[a-z0-9_]+/)*[a-z]+\.[A-Za-z0-9_]+\.html)"', txt)))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["build"] and len(a) == 2:
        print(build(a[1]))
    elif a[:1] == ["page"] and len(a) == 2:
        sys.stdout.buffer.write(page(a[1]))
    elif a[:1] == ["items"] and len(a) == 2:
        print("\n".join(items(a[1])))
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
