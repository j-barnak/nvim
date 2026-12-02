#!/usr/bin/env python3
"""symbols.tsv for an AFL++ version directory (the :Docs aflpp clone).

    aflpp_symbols.py VDIR          writes VDIR/symbols.tsv (atomically)

VDIR is <data>/aflpp/<tag>: the sparse docs clone (docs/, the mode
directories). include/envs.h, src/afl-*.c and the afl-* scripts are read from
the full source clone of the same tag (<data>/../src/aflpp/<tag>, what :Src
opens; NVIM_DOCS_SRC moves it), so the docs clone stays documentation only.
A missing source clone is made the way :Src makes it (a shallow clone of the
tag); without one (offline) only the documented names are indexed. Rows are
name<TAB>kind<TAB>path (relative to VDIR; source rows reach into the source
clone with ../)<TAB>line, the layout :DocsSymbol reads for a version.

  AFL_* environment variables   every name include/envs.h lists (the set
        afl-fuzz and afl-cc accept). A variable the docs explain points at
        its line in docs/env_variables.md (kind "env"), else at the first
        doc that mentions it (kind "env"); one no doc mentions points at its
        line in include/envs.h (kind "env (source-only)"). Names the docs use
        that envs.h does not list are added too (kind "env (docs only)").
  custom mutator API            afl_custom_* functions, at their first
        mention in docs/custom_mutators.md (kind "custom mutator API").
  tools                         every afl-* program: the src/afl-*.c that
        has a main() or a usage() (afl-cc also under its other names:
        afl-clang-fast, afl-clang-lto, afl-gcc-fast ...), and the afl-* scripts at the top of the
        tree (kind "tool"), at the usage() text / the top of the script.
  tool options                  "afl-fuzz -i", "afl-cc -o" ...: each option
        line of a tool's usage() text (kind "option"), at that line; for the
        scripts, the option lines of their own help text.
"""
import os
import re
import sys
import tempfile

ENV = re.compile(r"\bAFL_[A-Z0-9_]*[A-Z0-9]\b")


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().split("\n")
    except OSError:
        return []


def doc_files(vdir):
    out = []
    for root, dirs, files in os.walk(vdir):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and not (root == vdir and d == "api"))   # the Source API pages
        for fn in sorted(files):
            if fn.endswith(".md"):
                out.append(os.path.relpath(os.path.join(root, fn), vdir))
    # env_variables.md first: it is the reference
    out.sort(key=lambda p: (p != "docs/env_variables.md", p))
    return out


def first_lines(vdir, files, rx):
    """name -> (path, line) of its first occurrence, files in order."""
    seen = {}
    for rel in files:
        fence = False
        for n, l in enumerate(read(os.path.join(vdir, rel)), 1):
            for m in rx.finditer(l):
                seen.setdefault(m.group(0), (rel, n))
    return seen


def usage_options(lines, start):
    """(option, line) of a usage() text starting at `start`."""
    out, depth = [], 0
    for n in range(start, min(len(lines), start + 400)):
        l = lines[n]
        depth += l.count("{") - l.count("}")
        for m in re.finditer(r'"\s{0,6}(-{1,2}[A-Za-z0-9][\w-]*)(?=[ \t=,]|\\n|")', l):
            out.append((m.group(1), n + 1))
        if depth <= 0 and n > start and "}" in l:
            break
    return out


def src_dir(vdir):
    """The full source clone of the same tag (:Src, <data>/../src/aflpp/<tag>):
    the docs clone holds the documentation only, so that searching it is not
    flooded with C sources."""
    data = os.path.dirname(os.path.dirname(vdir))
    root = os.environ.get("NVIM_DOCS_SRC") or os.path.join(os.path.dirname(data), "src")
    d = os.path.join(root, "aflpp", os.path.basename(vdir))
    if not os.path.isdir(os.path.join(d, "include")) and not os.environ.get("AFLPP_SYMBOLS_NO_CLONE"):
        # the tag's source, checked out as :Src does (a shallow clone of that
        # tag only), so every version gets its tool and option rows
        import subprocess
        tag = os.path.basename(vdir)
        tmp = d + ".partial"
        subprocess.run(["rm", "-rf", tmp])
        os.makedirs(os.path.dirname(d), exist_ok=True)
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--no-tags", "--branch", tag,
                            "https://github.com/AFLplusplus/AFLplusplus", tmp],
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if r.returncode == 0 and os.path.isdir(os.path.join(tmp, "include")):
            subprocess.run(["git", "-C", tmp, "config", "remote.origin.fetch",
                            "+refs/tags/%s:refs/tags/%s" % (tag, tag)])
            os.replace(tmp, d)
        else:
            subprocess.run(["rm", "-rf", tmp])
            sys.stderr.write("aflpp_symbols: no source checkout of %s: %s\n"
                             % (tag, r.stderr.decode("utf-8", "replace")[-200:]))
    return d if os.path.isdir(os.path.join(d, "include")) else None


def main(vdir):
    vdir = os.path.abspath(vdir)
    if not os.path.isdir(os.path.join(vdir, "docs")):
        sys.stderr.write("aflpp_symbols: %s has no docs clone (api/ only?): nothing written\n" % vdir)
        return 1
    rows, have = [], set()
    src = src_dir(vdir)
    # paths into the source clone, relative to VDIR (the symbol file's dir)
    srel = (lambda p: os.path.relpath(os.path.join(src, p), vdir)) if src else None
    docs_text = {rel: read(os.path.join(vdir, rel)) for rel in doc_files(vdir)}

    def doc_home(name):
        """(rel, line) of the doc that mentions `name` most, at its first
        mention there (a heading mentioning it wins the line)."""
        rx = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
        best = None
        for rel, lines in docs_text.items():
            if re.search(r"(?i)changelog|important_changes", rel):
                continue        # a release note is no explanation
            if rel == "docs/env_variables.md" and len(docs_text) > 1:
                continue        # it lists each tool's env settings, not the tool
            hits = [i for i, l in enumerate(lines, 1) if rx.search(l)]
            if not hits:
                continue
            head = next((i for i in hits if lines[i - 1].lstrip().startswith("#")), hits[0])
            if best is None or len(hits) > best[0]:
                best = (len(hits), rel, head)
        return best and (best[1], best[2])

    # Names only the source has land in the version's Source API pages
    # (api/envs.md, api/tool-usage.md: source_api_extra.py), which are part
    # of the set; a :DocsSymbol row never points into the :Src clone. A name
    # the API pages do not show has no row (:Docs > Source API / Explore
    # source finds it).
    api_text = {p: read(os.path.join(vdir, "api", p)) for p in ("envs.md", "tool-usage.md")}

    def api_at(page, rx, section=None):
        lines = api_text.get(page) or []
        start, end = 0, len(lines)
        if section is not None:
            hs = [i for i, l in enumerate(lines) if l.startswith("## ")]
            # "`afl-cc usage" names afl-cc's section, never afl-cmin's
            at = next((i for i in hs if re.search(re.escape(section) + r"(?:\(\))?`", lines[i])), None)
            if at is None:
                return None
            start = at
            end = next((i for i in hs if i > at), len(lines))
        for i in range(start, end):
            if rx.search(lines[i]):
                return ("api/" + page, i + 1)
        return None

    def add(name, kind, rel, line):
        if rel is None:
            return
        if rel.startswith(".."):
            # into the source clone: the API page's line instead, else none
            if kind.startswith("env"):
                hit = api_at("envs.md", re.compile(r"`%s`" % re.escape(name)))
            elif kind == "tool":
                hit = api_at("tool-usage.md", re.compile(r"^## `%s usage(?:\(\))?`" % re.escape(name)))
            elif kind == "option":
                tool, _, opt = name.partition(" ")
                # the line that defines it ("  -i dir  - input ..."), else its
                # first mention in the tool's help text
                hit = api_at("tool-usage.md", re.compile(r"""(?:["']|echo\s+)\s{2,}%s(?![\w-])""" % re.escape(opt)),
                             section="`%s usage" % tool) or \
                    api_at("tool-usage.md", re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(opt)),
                           section="`%s usage" % tool)
            else:
                hit = None
            if hit is None:
                return
            rel, line = hit
        if (name, rel) not in have:
            have.add((name, rel))
            rows.append((name, kind, rel, line))

    docs = doc_files(vdir)
    in_docs = first_lines(vdir, docs, ENV)
    envs_h = srel("include/envs.h") if src else None
    listed = {}
    for n, l in enumerate(read(os.path.join(src, "include", "envs.h")) if src else [], 1):
        for m in re.finditer(r'"(AFL_[A-Z0-9_]+)"', l):
            listed.setdefault(m.group(1), n)
    for name in sorted(listed):
        if name in in_docs:
            add(name, "env", in_docs[name][0], in_docs[name][1])
        else:
            add(name, "env (source-only)", envs_h, listed[name])
    for name in sorted(in_docs):
        if name not in listed and re.match(r"AFL_[A-Z0-9_]{3,}$", name):
            add(name, "env (docs only)", in_docs[name][0], in_docs[name][1])
    cm = "docs/custom_mutators.md"
    for name, (rel, n) in sorted(first_lines(vdir, [cm], re.compile(r"\bafl_custom_\w+")).items()):
        add(name, "custom mutator API", rel, n)
    # C tools: src/afl-*.c with a usage()
    srcdir = os.path.join(src, "src") if src else ""
    for fn in sorted(os.listdir(srcdir)) if src and os.path.isdir(srcdir) else []:
        if not (fn.startswith("afl-") and fn.endswith(".c")):
            continue
        lines = read(os.path.join(srcdir, fn))
        u = next((i for i, l in enumerate(lines) if re.match(r"\s*(static\s+)?void\s+(maybe_)?usage\s*\(", l)), None)
        main_ = next((i for i, l in enumerate(lines) if re.match(r"\s*int\s+main\s*\(", l)), None)
        if u is None and main_ is None:
            continue
        tool = fn[:-2]
        rel = srel("src/" + fn)
        at = (u if u is not None else main_) + 1

        def add_tool(name):
            # the doc that explains the tool, else its usage() text
            home = doc_home(name)
            add(name, "tool", *(home if home else (rel, at)))
        add_tool(tool)
        if tool == "afl-cc":
            # the compiler driver's other names (one binary, chosen by argv[0])
            for alias in ("afl-clang-fast", "afl-clang-fast++", "afl-clang-lto", "afl-clang-lto++",
                          "afl-gcc-fast", "afl-g++-fast", "afl-c++", "afl-gcc", "afl-clang"):
                add_tool(alias)
        if u is not None:
            for opt, n in usage_options(lines, u):
                add("%s %s" % (tool, opt), "option", rel, n)
    # scripts at the top of the tree
    for fn in sorted(os.listdir(src)) if src else []:
        p = os.path.join(src, fn)
        if not fn.startswith("afl-") or not os.path.isfile(p) or os.path.islink(p):
            continue
        tool = re.sub(r"\.(bash|py|awk|sh)$", "", fn)
        home = doc_home(tool)
        add(tool, "tool", *(home if home else (srel(fn), 1)))
        for n, l in enumerate(read(p), 1):
            m = re.match(r"""^\s*(?:echo\s+["']?|print\(["']|printf\s+["'])?\s{0,4}(-{1,2}[A-Za-z0-9][\w-]*)\s+[-\w<\[]""", l)
            if m and ("echo" in l or "print" in l or l.startswith((" ", "\t", "-"))) and len(m.group(1)) <= 24:
                add("%s %s" % (tool, m.group(1)), "option", srel(fn), n)
    fd, tmp = tempfile.mkstemp(dir=vdir, prefix=".symbols")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write("%s\t%s\t%s\t%d\n" % r)
    os.chmod(tmp, 0o644)
    os.replace(tmp, os.path.join(vdir, "symbols.tsv"))
    kinds = {}
    for r in rows:
        kinds[r[1]] = kinds.get(r[1], 0) + 1
    sys.stderr.write("aflpp_symbols: %d rows %s\n" % (len(rows), kinds))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.stderr.write(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
