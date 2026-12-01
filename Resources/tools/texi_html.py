#!/usr/bin/env python3
"""A Texinfo manual at a git tag, rendered with makeinfo --html: the pages of
a release whose own HTML is not published any more.

docsbuild's `texi2html=<repo>@<ref>:<path/to/manual.texinfo>` recipe opt
fetches every index row through here: the row's URL names the node file
(`.../gdb.html/Values-From-Inferior.html`), the address actually read is

    texi+<repo>@<ref>:<path/to/manual.texinfo>!<node file>

and page() returns that node file of the manual as makeinfo writes it, split
by node (makeinfo's default for --html). The tree is a blobless, sparse,
depth-1 checkout of <ref> under <htmlcache>/repos/texi-<repo hash>-<ref>
(only the directories the manual reads); the rendering lives beside it in
html-<makeinfo version>/, built once per tag and makeinfo version (a tag does
not move, so nothing is fetched again). Concurrent fetches wait on one lock.

Per-manual preparation (MANUALS): files the project's Makefile generates
before makeinfo runs (GDB: gdb-cfg.texi from all-cfg.texi and GDBvn.texi from
gdb/version.in, as gdb/doc/Makefile.in writes them for a release build:
PKGVERSION "(GDB) ", the default bug URL) and the extra include directories
(readline's user manual).

    texi_html.py <repo>@<ref>:<manual.texinfo> [NODE-FILE]
        render (if needed) and print the output directory, or one page
"""
import fcntl
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

HTMLCACHE = os.environ.get("NVIM_DOCS_HTMLCACHE") or os.path.expanduser("~/.cache/nvim/docs-html")


def _gdb_prep(tree, docdir):
    with open(os.path.join(tree, "gdb", "version.in"), encoding="utf-8") as fh:
        version = fh.readline().strip()
    shutil.copyfile(os.path.join(docdir, "all-cfg.texi"), os.path.join(docdir, "gdb-cfg.texi"))
    with open(os.path.join(docdir, "GDBvn.texi"), "w", encoding="utf-8") as fh:
        fh.write("@set GDBVN %s\n@set VERSION_PACKAGE (GDB) \n"
                 "@set BUGURL @uref{https://www.gnu.org/software/gdb/bugs/}\n" % version)


# manual path -> (sparse paths, extra include dirs relative to the tree, prep)
MANUALS = {
    "gdb/doc/gdb.texinfo": (["/gdb/doc", "/gdb/version.in", "/readline/readline/doc"],
                            ["readline/readline/doc"], _gdb_prep),
}
# makeinfo variables per manual. GDB: FORMAT_MENU=menu writes every @menu as
# the release's own HTML does (makeinfo 7's default, a mini table of contents,
# leaves out the nodes that have no sectioning command: the six man pages
# under "Man Pages" were unreachable)
FLAGS = {"gdb/doc/gdb.texinfo": ["-c", "FORMAT_MENU=menu"]}


def _run(cmd, cwd=None, timeout=900):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, timeout=timeout, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if p.returncode != 0:
        raise RuntimeError("%s: %s" % (" ".join(cmd[:3]), (p.stderr or p.stdout)[-300:]))
    return p.stdout


def makeinfo_version():
    out = _run(["makeinfo", "--version"]).splitlines()[0]
    m = re.search(r"(\d+(?:\.\d+)+)", out)
    return m.group(1) if m else "unknown"


def parse(spec):
    """<repo>@<ref>:<manual>[!<page>] -> (repo, ref, manual, page)."""
    spec, _, page = spec.partition("!")
    repo, _, rest = spec.rpartition("@")
    ref, _, manual = rest.partition(":")
    if not (repo and ref and manual):
        raise ValueError("texi spec %r: want <repo>@<ref>:<manual.texinfo>" % spec)
    return repo, ref, manual, page


def tree_dir(repo, ref):
    h = hashlib.sha256(repo.encode()).hexdigest()[:10]
    return os.path.join(HTMLCACHE, "repos", "texi-%s-%s" % (h, re.sub(r"[^\w.-]", "_", ref)))


def checkout(repo, ref, manual):
    """The sparse tree of `ref` holding what `manual` reads (cloned once)."""
    d = tree_dir(repo, ref)
    if os.path.exists(os.path.join(d, manual)):
        return d
    sparse = MANUALS.get(manual, (["/" + os.path.dirname(manual)], [], None))[0]
    tmp = d + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    for attempt in range(4):
        try:
            _run(["git", "-c", "core.autocrlf=false", "clone", "-q", "-n", "--depth=1", "--filter=blob:none",
                  "--branch", ref, repo, tmp])
            break
        except RuntimeError as e:
            # sourceware answers 429 to a burst of clones: wait, then retry
            shutil.rmtree(tmp, ignore_errors=True)
            if "429" not in str(e) or attempt == 3:
                raise
            time.sleep(60 * (attempt + 1))
    _run(["git", "-C", tmp, "sparse-checkout", "set", "--no-cone"] + sparse)
    _run(["git", "-C", tmp, "checkout", "-q"])
    if not os.path.exists(os.path.join(tmp, manual)):
        raise RuntimeError("%s has no %s at %s" % (repo, manual, ref))
    shutil.rmtree(d, ignore_errors=True)
    os.replace(tmp, d)
    return d


def render(repo, ref, manual):
    """The directory of makeinfo's HTML of `manual` at `ref` (built once)."""
    tree = checkout(repo, ref, manual)
    flags = FLAGS.get(manual, [])
    tag = "-" + hashlib.sha256(" ".join(flags).encode()).hexdigest()[:6] if flags else ""
    out = os.path.join(tree, ".html-%s%s" % (makeinfo_version(), tag))
    if os.path.exists(os.path.join(out, "index.html")):
        return out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        if os.path.exists(os.path.join(out, "index.html")):
            return out
        _sparse, incs, prep = MANUALS.get(manual, ([], [], None))
        work = out + ".work"
        shutil.rmtree(work, ignore_errors=True)
        docdir = os.path.join(work, "doc")
        shutil.copytree(os.path.join(tree, os.path.dirname(manual)), docdir)
        if prep:
            prep(tree, docdir)
        cmd = ["makeinfo", "--html"] + flags + ["-I", docdir]
        for inc in incs:
            cmd += ["-I", os.path.join(tree, inc)]
        cmd += ["-o", os.path.join(work, "html"), os.path.join(docdir, os.path.basename(manual))]
        _run(cmd, cwd=docdir)
        shutil.rmtree(out, ignore_errors=True)
        os.replace(os.path.join(work, "html"), out)
        shutil.rmtree(work, ignore_errors=True)
    return out


def page(spec):
    """The bytes of one node file of the rendered manual (docsbuild's texi+)."""
    repo, ref, manual, name = parse(spec)
    if not name or "/" in name or name.startswith("."):
        raise ValueError("texi spec %r names no page" % spec)
    path = os.path.join(render(repo, ref, manual), name)
    if not os.path.exists(path):
        raise FileNotFoundError("no node file %s in %s at %s" % (name, manual, ref))
    with open(path, "rb") as fh:
        return fh.read()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    r, f, m, _p = parse(sys.argv[1])
    if len(sys.argv) > 2:
        sys.stdout.buffer.write(page(sys.argv[1].partition("!")[0] + "!" + sys.argv[2]))
    else:
        print(render(r, f, m))
