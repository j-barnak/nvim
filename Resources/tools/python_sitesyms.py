#!/usr/bin/env python3
"""Extra symbol rows for the built docs.python.org sites (docsbuild.py's
`sitesyms=python_sitesyms.py` site recipe opt).

extra_symbols(built, version, known) -> [(name, kind, page.md, line)]
(known: {name: (kind, page.md, line)} of the rows already there)

A class directive with two signatures (set / frozenset in 3.11-3.12):
combined_class_aliases mirrors the members filed under the last name.

A module documented under two names on one page (3.15's profiling.tracing,
also `.. module:: cProfile`): the second name mirrors the first's rows
(module_aliases), so cProfile.runctx still finds profiling.tracing.runctx.

Names a module exports in __all__ that its page names but never documents
with a directive, so objects.inv has no entry: argparse.SUPPRESS,
configparser.DEFAULTSECT, cProfile.run, inspect.CORO_CLOSED, lzma.FILTER_X86,
the multiprocessing.dummy names, ... A :DocsSymbol row for each, at the
first line of the module's page that names it in a code span (`SUPPRESS`,
`argparse.SUPPRESS`, `run()`), kind py:__all__. A name the page never
mentions gets no row (it is not documented there).

__all__ is read (with ast, never imported or run) from the module's source
at that version: the :Src clone <src>/python/<version>/Lib when there is one
(NVIM_DOCS_SRC), else the CPython source cache the verification tools keep
(~/.cache/nvim/oracle-src/cpython-v<version>.*). Without either nothing is
added. A module's page is the one with its "module-<name>" anchor.
"""
import ast
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")


def _lib(version):
    if not version or not re.match(r"\d+\.\d+$", str(version)):
        return None
    src = os.environ.get("NVIM_DOCS_SRC") or os.path.expanduser("~/.local/share/nvim/src")
    for d in [os.path.join(src, "python", version, "Lib")] + sorted(
            glob.glob(os.path.expanduser("~/.cache/nvim/oracle-src/cpython-v%s.*/Lib" % version)), reverse=True):
        if os.path.isdir(d):
            return d
    return None


def _module_file(lib, mod):
    p = os.path.join(lib, *mod.split("."))
    for cand in (p + ".py", os.path.join(p, "__init__.py")):
        if os.path.exists(cand):
            return cand
    return None


def module_all(path):
    """The names of a module's literal __all__ (= and += of lists/tuples of
    strings), or [] when it has none."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read())
    except (SyntaxError, ValueError, OSError):
        return []
    names = []
    for node in tree.body:
        targets, value = [], None
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AugAssign):
            targets, value = [node.target], node.value
        if not any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
            continue
        if isinstance(value, (ast.List, ast.Tuple)):
            names += [e.value for e in value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return list(dict.fromkeys(names))


def module_aliases(built, known):
    """A page that documents one module under two names (3.15: the tracing
    profiler is `profiling.tracing`, with `.. module:: cProfile` kept for the
    old name, and objects.inv lists only profiling.tracing.*): every symbol of
    the first name gets a row under the other one, same page and line, and the
    other module name itself a py:module row."""
    out = []
    for rel, (anchors, _md) in sorted(built.items()):
        # only the module directives that head the page together (lines 7 and
        # 10 of profiling.tracing.rst), not the submodules a page documents
        # further down (multiprocessing.dummy on the multiprocessing page)
        mods = [(i[len("module-"):], int(n)) for i, n in anchors.items()
                if i.startswith("module-") and int(n) <= 5]
        if len(mods) < 2:
            continue
        page = rel[:-5] + ".md" if rel.endswith(".html") else rel
        main = next((m for m, _n in mods if any(k.startswith(m + ".") for k in known)), None)
        if not main:
            continue
        for alias, line in mods:
            if alias == main or any(k.startswith(alias + ".") for k in known):
                continue
            if alias not in known:
                out.append((alias, "py:module", page, int(line)))
            for k, (kind, kpage, kline) in known.items():
                if k.startswith(main + ".") and kpage == page:
                    out.append((alias + k[len(main):], kind, kpage, kline))
    return out


# Modules a release renamed whose old name its built pages no longer carry as
# an anchor (the 3.15 docs as built on 2026-11-29: cProfile is documented as
# profiling.tracing; the 3.15 branch later added `.. module:: cProfile` back,
# which module_aliases picks up once the site is rebuilt). Recorded in
# Resources/tools/oracle/NOT_UPSTREAM.md.
MOVED = {"3.15": {"cProfile": "profiling.tracing"}}


def moved_aliases(version, known, seen):
    out = []
    for old, new in MOVED.get(str(version), {}).items():
        if any(k == old or k.startswith(old + ".") for k in known):
            continue
        for k, (kind, page, line) in known.items():
            if k == new or k.startswith(new + "."):
                name = old + k[len(new):]
                if name not in seen:
                    seen.add(name)
                    out.append((name, kind, page, line))
    return out


def combined_class_aliases(built, known):
    """One class directive with several signatures (3.11/3.12 stdtypes:
    `.. class:: set([iterable])` / `frozenset([iterable])`): Sphinx files the
    members under the last name only, so objects.inv has frozenset.update,
    frozenset.add ... and no set.* at all. The signatures render as headings
    on consecutive lines (blank lines between); every member row of the last
    name below them is mirrored under each earlier name (set.update at the
    `update(*others)` heading). A name the inventory already has keeps its
    row (3.13+ documents set and frozenset separately)."""
    classes = {}
    for name, (kind, page, line) in known.items():
        if kind in ("py:class", "py:exception"):
            classes.setdefault(page, []).append((line, name))
    out = []
    for page, rows in classes.items():
        # built is keyed by the page's .html name, rows name the .md
        got = built.get(page) or built.get(re.sub(r"\.md$", ".html", page))
        if not got:
            continue
        lines = got[1].split("\n")
        rows.sort()
        group = [rows[0]] if rows else []
        groups = []
        for prev, cur in zip(rows, rows[1:]):
            between = lines[prev[0]:cur[0] - 1]   # lines strictly between the two
            if cur[0] > prev[0] and all(not x.strip() for x in between):
                group.append(cur)
            else:
                groups.append(group)
                group = [cur]
        groups.append(group)
        for g in groups:
            if len(g) < 2:
                continue
            last_line, last = g[-1]
            pre = last + "."
            for name, (kind, mpage, mline) in known.items():
                if not name.startswith(pre) or mpage != page or mline <= last_line:
                    continue
                member = name[len(pre):]
                for _l, other in g[:-1]:
                    alias = other + "." + member
                    if alias not in known:
                        out.append((alias, kind, page, mline))
    return out


def extra_symbols(built, version, known=None):
    known = known or {}
    out = module_aliases(built, known)
    out += combined_class_aliases(built, known)
    out += moved_aliases(version, known, {r[0] for r in out})
    lib = _lib(version)
    if not lib:
        return out
    for rel, (anchors, md) in sorted(built.items()):
        mods = [i[len("module-"):] for i in anchors if i.startswith("module-")]
        if not mods:
            continue
        lines = md.split("\n")
        for mod in mods:
            f = _module_file(lib, mod)
            if not f:
                continue
            for name in module_all(f):
                q = "%s.%s" % (mod, name)
                if q in known or name.startswith("_"):
                    continue
                # a code span (`SUPPRESS`, `argparse.SUPPRESS`, `run()`,
                # `ArgInfo(args, varargs, ...)`) or a list item that defines
                # it ("- CORO_CLOSED: Execution has completed.")
                qn = r"(?:%s\.)?%s" % (re.escape(mod), re.escape(name))
                rx = re.compile(r"`%s(?:\([^`]*\))?`|^\s*[-*]\s+(?:\*\*)?%s(?:\*\*)?\s*[:\u2014-]" % (qn, qn))
                fence = None
                for no, line in enumerate(lines, 1):
                    fm = FENCE.match(line)
                    if fence:
                        if fm and fm.group(1)[0] == fence[0]:
                            fence = None
                        continue
                    if fm:
                        fence = fm.group(1)
                        continue
                    if rx.search(line):
                        out.append((q, "py:__all__", rel[:-5] + ".md" if rel.endswith(".html") else rel, no))
                        break
    return out
