#!/usr/bin/env python3
"""Source API sets of the projects whose public API is not all C headers,
beside the header sets of source_api_build.py and in the same layout:

    <data>/<project>/<version>/api/<page>.md
    <data>/<project>/<version>/api/index.tsv     section<TAB>title<TAB>path
    <data>/<project>/<version>/api/symbols.tsv   name<TAB>kind<TAB>path<TAB>line

    source_api_extra.py PROJECT [VERSION] [--force]

PROJECT (VERSION defaults to the one :Docs shows; angr, aflpp, libafl and
unicorn take any release tag, libnyx, kvm-nyx and nyx are built at master):
  angr      angr v10.0.7: every public module, class, function and method of
            the package, read with `ast` (signature + docstring)
  libnyx    libnyx main: the C API (libnyx/src/ffi.rs `pub extern "C" fn`),
            the Rust pub items of libnyx/src, the config crate's keys
  kvm-nyx   KVM-Nyx master: every #define its UAPI headers add over the
            upstream kernel it forks (v5.10.75): hypercalls, exit reasons, ioctls
  nyx       Nyx (the nyx-fuzz docs set): nyx.h (hypercalls, structs, fields,
            helpers), the packer's options, libnyx's config keys, and
            QEMU-Nyx's nyx/ device properties, environment and hypercalls
  aflpp     AFL++ v5.03c: include/*.h (source_api_build's header mode) plus
            the environment list (envs.h), the custom mutator API (the
            afl_custom_* symbols afl-fuzz looks up) and each tool's usage()
  libafl    LibAFL 0.16.1: the pub items of its crates that the rustdoc API
            set (libafl-api) has no page for (systemmode, feature-gated)
  unicorn   Unicorn 2.1.4: the header set of source_api_build.py plus the
            Python binding (unicorn_py3) and the headers' include guards
  capstone  Capstone 5.0.9: the header set plus the Python binding
            (bindings/python/capstone, its *_const modules left to the headers)

Every page renders like the header pages: `# title`, a "<label> <version> ·
[Source](url)" line, each item a heading holding its signature as ONE code
span, a `[source](url#Lnn)` link, the doc comment / docstring as markdown
(no visible escape backslashes, ruling 13). Pages are written to api.new and
the tree swapped in at the end, so a reader never sees half a set.

Source trees: the :Src checkout (<src>/<project>/<tag>), the oracles'
sparse clones (~/.cache/nvim/oracle-src/<name>-<tag>), the HTML cache's
repos/<name>-api/<tag>; else a sparse clone is made there.
"""
import argparse
import ast
import inspect
import os
import re
import shutil
import subprocess
import sys
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _oomguard  # noqa: E402,F401  (kill-first under OOM, TMPDIR on disk)
import docsbuild as d  # noqa: E402
import source_api_build as sab  # noqa: E402

FETCH = os.environ.get("ORACLE_SRC") or os.path.expanduser("~/.cache/nvim/oracle-src")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(os.path.dirname(HERE), "docs")


# ── source trees ────────────────────────────────────────────────────────────

def tree(name, url, tag, sparse, marker, src_names=()):
    """A checkout of url at tag holding `marker`: :Src's, an oracle's, the
    HTML cache's, else a new sparse clone in the HTML cache."""
    cands = []
    for s in (name,) + tuple(src_names):
        cands += [os.path.join(d.SRCROOT, s, tag), os.path.join(d.SRCROOT, s)]
    cands += [os.path.join(FETCH, "%s-%s" % (name, tag)),
              os.path.join(d.HTMLCACHE, "repos", name + "-api", tag)]
    for c in cands:
        if os.path.exists(os.path.join(c, marker)) and (c.endswith(tag) or tag in ("main", "master")
                                                         or _head_is(c, tag)):
            return c
    dest = os.path.join(d.HTMLCACHE, "repos", name + "-api", tag)
    tmp = dest + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "-n", "--depth=1",
                    "--filter=blob:none", "--branch", tag, url, tmp], check=True)
    subprocess.run(["git", "-C", tmp, "sparse-checkout", "set", "--no-cone"] + list(sparse), check=True)
    subprocess.run(["git", "-C", tmp, "checkout", "-q"], check=True)
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)
    return dest


def _head_is(path, tag):
    r = subprocess.run(["git", "-C", path, "describe", "--tags", "--exact-match"], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() in (tag, "v" + tag)


def head(path):
    r = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def ensure_sparse(path, patterns):
    """Add sparse-checkout patterns to a clone that lacks them."""
    if not os.path.isdir(os.path.join(path, ".git")):
        return
    r = subprocess.run(["git", "-C", path, "sparse-checkout", "list"], capture_output=True, text=True)
    if r.returncode != 0:
        return       # not sparse: everything is there
    want = [p for p in patterns if p not in r.stdout.split()]
    if want:
        subprocess.run(["git", "-C", path, "sparse-checkout", "add"] + want, check=True)


def gh(repo, ref):
    return lambda path, line=None: "https://github.com/%s/blob/%s/%s%s" % (
        repo, ref, path, "#L%d" % line if line else "")


# ── markdown helpers ────────────────────────────────────────────────────────

def span(text):
    """`text` as one code span, whatever backticks it holds."""
    text = re.sub(r"\s+", " ", text).strip()
    n = 1
    while "`" * n in text:
        n += 1
    tick = "`" * n
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return tick + pad + text + pad + tick


_ROLE = re.compile(r":(?:py:|c:|cpp:)?(?:class|func|meth|mod|attr|obj|data|exc|const|ref|doc|term|any|"
                   r"type|macro|member|struct|var|envvar|option|file|samp|program|code)?:`~?!?([^`]+)`")
# a token a reader would see mangled by markdown: dunders, *args, a
# backslash, a <tag>, an identifier with _ next to * / _: a code span
_HAZARD = re.compile(r"(?<![\w`*])(?:\*{1,2}[A-Za-z_]\w*(?![\w*])|[\w.]*__\w+__[\w.()]*|[\w./-]*\\[\S]*|<[A-Za-z/!][^<>\n]*>"
                     r"|[A-Za-z_][\w.]*_\*|\*_[\w.]+|[A-Za-z_]\w*_(?=[\s.,;:)]|$))")


def prose(ln):
    """One line of docstring prose as markdown that shows what it says:
    RST roles -> code spans, ``literal`` -> `literal`, hazards (see
    _HAZARD) -> code spans, a leading "#" or ">" kept literal."""
    out = []
    ln = _ROLE.sub(lambda m: span(m.group(1).split(" <")[0].lstrip("~!")), ln)
    for k, seg in enumerate(re.split(r"(``.+?``|`[^`\n]+`)", ln)):
        if k % 2:
            if seg.startswith("``"):
                seg = span(seg[2:-2])
            out.append(seg)
            continue
        seg = _ROLE.sub(lambda m: span(m.group(1).split(" <")[0]), seg)
        parts = re.split(r"(`[^`\n]+`)", seg)
        for j in range(0, len(parts), 2):
            parts[j] = _HAZARD.sub(lambda m: span(m.group(0)), parts[j])
        out.append("".join(parts))
    s = "".join(out)
    m = re.match(r"^(\s*)([#>]+|[=~^\"'`*+-]{3,}$)(.*)$", s)
    if m and not s.strip().startswith("```") and (m.group(2)[0] in "#>" or not m.group(3)):
        s = m.group(1) + span(m.group(2)) + m.group(3)
    return s


def doc_md(text, lang="python"):
    """A docstring (plain text / reStructuredText) as markdown lines:
    doctest runs and "::" literal blocks fenced, RST section titles bold,
    directives (.. note::, .. code-block::) via source_api_build.rst_blocks,
    prose made safe (prose())."""
    if not text:
        return []
    lines = _sections(inspect.cleandoc(text).split("\n"))
    out, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        s = ln.strip()
        if s.startswith(">>>"):
            j = i
            while j < n and lines[j].strip():
                j += 1
            block = [x[len(ln) - len(ln.lstrip()):] if x.startswith(ln[:len(ln) - len(ln.lstrip())]) else x
                     for x in lines[i:j]]
            out += _fence(block, "pycon")
            i = j
            continue
        if s.endswith("::") and not re.match(r"^\s*\.\.\s", ln):
            base = len(ln) - len(ln.lstrip())
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            k = j
            while k < n and (not lines[k].strip() or len(lines[k]) - len(lines[k].lstrip()) > base):
                k += 1
            body = lines[j:k]
            while body and not body[-1].strip():
                body.pop()
            if body:
                txt = s[:-2].rstrip()
                if txt:
                    out.append(ln[:base] + prose(txt + ":"))
                ind = min(len(b) - len(b.lstrip()) for b in body if b.strip())
                out += _fence([b[ind:] for b in body], lang)
                i = k
                continue
        if len(ln) - len(ln.lstrip()) >= 4 and s and (i == 0 or not lines[i - 1].strip()):
            prev = next((x for x in reversed(out) if x.strip()), "")
            if not re.match(r"^\s*(?:[-*+]|\d+[.)])\s", prev) and not prev.startswith("```") \
                    and not re.match(r"^\s*\.\.\s", prev):
                # an indented block: code or a diagram, shown as written
                j = i
                while j < n and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) >= 4):
                    j += 1
                body = lines[i:j]
                while body and not body[-1].strip():
                    body.pop()
                ind = min(len(b) - len(b.lstrip()) for b in body if b.strip())
                out += _fence([b[ind:] for b in body], "python" if lang == "python" and _looks_py(body) else "text")
                i = i + len(body)
                continue
        out.append(ln)
        i += 1
    # directives and section titles (fences pass through untouched)
    blocks, fence, cur = [], None, []
    for ln in out:
        if ln.startswith("```"):
            if fence is None:
                blocks += _directives(cur)
                cur = []
                fence = re.match(r"^`+", ln).group(0)
                blocks.append(ln)
            elif ln.strip() == fence:
                fence = None
                blocks.append(ln)
            else:
                blocks.append(ln)
            continue
        if fence is not None:
            blocks.append(ln)
        else:
            cur.append(ln)
    blocks += _directives(cur)
    return blocks


_SECT = ("Args", "Arguments", "Parameters", "Params", "Other Parameters", "Keyword Args", "Keyword Arguments",
         "Kwargs", "Returns", "Return", "Yields", "Yield", "Raises", "Raise", "Exceptions", "Attributes",
         "Warns", "Members", "Fields")
_ITEM_HEAD = re.compile(r"^(\*{0,2}[A-Za-z_][\w.]*)\s*(?:\(([^)]*)\))?\s*:(?!:)\s*(.*)$")
_NP_ITEM = re.compile(r"^(\*{0,2}[A-Za-z_][\w.]*(?:\s*,\s*\*{0,2}[A-Za-z_]\w*)*)\s*:\s*(.+)$")


_FIELDLIST = re.compile(r"^\s*:(param|parameter|arg|argument|key|keyword|kwarg|type|return|returns|rtype|raise|raises|"
                        r"except|exception|ivar|cvar|var|vartype|yield|yields|ytype|meta|note|warning|deprecated)"
                        r"(\s+[^:]+)?:(?!`)(.*)$")
_FIELD_LABEL = {"param": "param", "parameter": "param", "arg": "param", "argument": "param", "key": "param",
                "keyword": "param", "kwarg": "param", "returns": "return", "raises": "raise", "except": "raise",
                "exception": "raise", "yields": "yield"}


def _sections(lines):
    """Google-style ("Args:" + indented items) and numpy-style
    ("Parameters" / "----------" + "name : type" items) docstring
    sections as a bold label and a list, so a reader sees one item per
    parameter instead of a run-on paragraph."""
    out, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        s = ln.strip()
        fl = _FIELDLIST.match(ln)
        if fl:
            # a Sphinx field (:param x: text, :return: text, :ivar y:)
            # with its continuation lines -> one list item
            base = len(ln) - len(ln.lstrip())
            text = [fl.group(3).strip()]
            j = i + 1
            while j < n and lines[j].strip() and not _FIELDLIST.match(lines[j]) and \
                    len(lines[j]) - len(lines[j].lstrip()) > base:
                text.append(lines[j].strip())
                j += 1
            if not out or not out[-1].startswith("- *"):
                out.append("")
            what = _FIELD_LABEL.get(fl.group(1), fl.group(1))
            arg = fl.group(2).strip() if fl.group(2) else ""
            out.append(ln[:base] + "- *%s*%s: %s" % (what, " " + span(arg) if arg else "", " ".join(t for t in text if t)))
            if j >= n or not _FIELDLIST.match(lines[j]):
                out.append("")
            i = j
            continue
        g = re.match(r"^(%s):\s*$" % "|".join(_SECT), s)
        npy = s in _SECT and i + 1 < n and re.match(r"^\s*-{3,}\s*$", lines[i + 1])
        if not (g or npy):
            out.append(ln)
            i += 1
            continue
        base = len(ln) - len(ln.lstrip())
        j = i + (2 if npy else 1)
        body = []
        while j < n:
            b = lines[j]
            if b.strip() and len(b) - len(b.lstrip()) <= base and not npy:
                break
            if npy and b.strip() and b.strip() in _SECT and j + 1 < n and re.match(r"^\s*-{3,}", lines[j + 1]):
                break
            if npy and not b.strip():
                # a blank line ends the section unless an item follows (a
                # line at the section's indent with an indented line under it)
                k = j + 1
                while k < n and not lines[k].strip():
                    k += 1
                if not (k + 1 < n and len(lines[k]) - len(lines[k].lstrip()) <= base and lines[k + 1].strip()
                        and len(lines[k + 1]) - len(lines[k + 1].lstrip()) > base) or lines[k].strip() in _SECT:
                    break
            body.append(b)
            j += 1
        while body and not body[-1].strip():
            body.pop()
        items = []
        ind = min([len(b) - len(b.lstrip()) for b in body if b.strip()] or [0])
        for b in body:
            if not b.strip():
                continue
            if len(b) - len(b.lstrip()) == ind or not items:
                items.append([b.strip(), []])
            else:
                items[-1][1].append(b.strip())
        if not items:
            out.append(ln)
            i += 1
            continue
        label = (g.group(1) if g else s)
        out += ["", "**%s:**" % label, ""]
        for first, rest in items:
            m = (_NP_ITEM if npy else _ITEM_HEAD).match(first)
            desc = " ".join(rest)
            if npy:
                head = ("%s : %s" % (span(m.group(1)), m.group(2))) if m else span(first) if \
                    re.fullmatch(r"[\w.\[\], ]+", first) else first
                out.append("- " + head + (": " + desc if desc else ""))
            elif m and len(m.group(1)) < 40 and (m.group(3) or m.group(2) or desc):
                out.append("- %s%s: %s" % (span(m.group(1)), " (%s)" % m.group(2) if m.group(2) else "",
                                           (m.group(3) + " " + desc).strip()))
            else:
                out.append("- " + (first + " " + desc).strip())
        out.append("")
        i = j
    return out


def _looks_py(body):
    try:
        ast.parse(inspect.cleandoc("\n".join(body)))
        return True
    except (SyntaxError, ValueError):
        return False


def _directives(lines):
    if not lines:
        return []
    got = sab.rst_blocks(lines)
    res, fence = [], None
    for ln in got:
        m = re.match(r"^(`{3,})", ln)
        if m and (fence is None or m.group(1) == fence):
            fence = None if fence else m.group(1)
            res.append(ln)
            continue
        if fence:
            res.append(ln)
            continue
        if re.match(r"^\*\*[^*].*\*\*$", ln.strip()):
            res.append(ln)          # a section title made bold by rst_blocks
            continue
        if len(ln) - len(ln.lstrip()) >= 4:
            res.append(ln)          # indented: shown as written
            continue
        res.append(prose(ln))
    return res


def _fence(body, lang):
    tick = "```"
    while tick in "\n".join(body):
        tick += "`"
    return ["", tick + lang] + body + [tick, ""]


class Page:
    """A page being written: lines, and the symbols on them."""

    def __init__(self, title, label, version, url):
        self.lines = ["# " + title, "", "%s %s · [Source](%s)" % (label, version, url), ""]
        self.syms = []

    def add(self, *lines):
        self.lines += list(lines)

    def heading(self, level, sig, url, names, extra=None):
        if self.lines and self.lines[-1].strip():
            self.lines.append("")
        self.lines.append("#" * level + " " + span(sig))
        at = len(self.lines)
        for nm, kind in names:
            self.syms.append((nm, kind, at))
        self.lines += ["", "[source](%s)" % url if url else ""]
        if extra:
            self.lines += [""] + extra
        self.lines.append("")
        return at

    def text(self):
        where = []
        md = sab.tidy("\n".join(self.lines), where)
        syms = [(n, k, where[ln - 1]) for n, k, ln in self.syms]
        return md.rstrip("\n") + "\n", syms


def write_set(api, pages, repo_line, force=False):
    """Write pages [(rel, Page|(md, syms), section, title)] as the set at
    `api` (staged in api.new, swapped in)."""
    stage = api + ".new"
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    index, symbols = [], []
    for rel, page, sec, title in pages:
        md, syms = page.text() if isinstance(page, Page) else page
        out = os.path.join(stage, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(md)
        index.append((sec, title, rel))
        symbols += [(n, k, rel, ln) for n, k, ln in syms]
    order = {"Overview": 0}
    index.sort(key=lambda r: (order.get(r[0], 1), r[0], r[1]))
    with open(os.path.join(stage, "symbols.tsv"), "w", encoding="utf-8") as fh:
        fh.write("".join("%s\t%s\t%s\t%d\n" % x for x in symbols))
    with open(os.path.join(stage, "index.tsv"), "w", encoding="utf-8") as fh:
        fh.write("".join("%s\t%s\t%s\n" % r for r in index))
    with open(os.path.join(stage, "source.txt"), "w", encoding="utf-8") as fh:
        fh.write(repo_line + "\n")
    old = api + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(api):
        os.replace(api, old)
    os.replace(stage, api)
    shutil.rmtree(old, ignore_errors=True)
    print("%s: %d pages, %d symbols" % (api, len(pages), len(symbols)), file=sys.stderr)
    return len(symbols)


def title_of(name, syms, k=4):
    uniq = list(dict.fromkeys(s[0].rsplit(".", 1)[-1].split("::")[-1] for s in syms if s[0] != name))[:k + 1]
    short = uniq[:k]
    return name + ("  (" + ", ".join(short) + (", ..." if len(uniq) > k else "") + ")" if short else "")


# ── Python packages ─────────────────────────────────────────────────────────

PY_SKIP = ("tests", "test", "testing", "examples", "_vendor", "vendor")


def _sig(node, owner=None):
    """`def owner.name(args) -> ret`; owner is the dotted path the name is
    reached by (angr.project.Project), so the heading holds the whole name
    a reader searches for."""
    a = ast.unparse(node.args)
    r = " -> " + ast.unparse(node.returns) if node.returns is not None else ""
    pre = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    return "%s%s(%s)%s" % (pre, (owner + "." if owner else "") + node.name, a, r)


def _decos(node):
    out = []
    for dco in node.decorator_list:
        try:
            out.append("@" + ast.unparse(dco))
        except Exception:
            pass
    return out


def py_pages(pkg_root, pkg_name, label, version, blob, rel_base, short_names=False,
             skip_mods=lambda mod: False, data_rows=True):
    """One page per public module of a package: [(rel, Page, section, title)]."""
    out = []
    files = []
    for dp, dn, fns in os.walk(pkg_root):
        dn[:] = sorted(x for x in dn if not x.startswith((".", "__pycache__")))
        files += [os.path.join(dp, f) for f in fns if f.endswith((".py", ".pyi"))]
    for path in sorted(files):
        rel = os.path.relpath(path, pkg_root)
        parts = rel[:-3 if rel.endswith(".py") else -4].split(os.sep)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if any(p.startswith("_") or p in PY_SKIP for p in parts):
            continue
        if path.endswith(".pyi") and os.path.exists(path[:-1]):
            continue
        mod = ".".join([pkg_name] + parts)
        if skip_mods(mod):
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                src = open(path, encoding="utf-8", errors="replace").read()
                tree_ = ast.parse(src)
        except (SyntaxError, ValueError):
            continue
        allv = None
        for node in tree_.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                try:
                    allv = set(ast.literal_eval(node.value))
                except Exception:
                    pass
        srel = os.path.join(rel_base, rel)
        pg = Page(mod, label, version, blob(srel))
        pg.syms.append((mod, "py:module", 1))
        pg.add(*doc_md(ast.get_docstring(tree_)))
        data = []
        for node in tree_.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and data_rows:
                tg = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in tg:
                    if isinstance(t, ast.Name) and not t.id.startswith("_") and t.id != "__all__" and \
                            True:
                        try:
                            v = ast.unparse(node.value) if node.value is not None else ""
                        except Exception:
                            v = ""
                        v = re.sub(r"\s+", " ", v)
                        ann = ": " + ast.unparse(node.annotation) if isinstance(node, ast.AnnAssign) else ""
                        data.append((t.id, node.lineno, "%s%s%s" % (mod + "." + t.id, ann, " = " + (v if len(v) <= 100 else v[:97] + "...") if v else "")))
                continue
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            # every name the module defines, in __all__ or not (capstone
            # 2.x leaves CsError out of __all__; it is still raised to you)
            if node.name.startswith("_"):
                continue
            q = mod + "." + node.name
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(b) for b in node.bases] + [ast.unparse(k) for k in node.keywords]
                sig = "class %s%s" % (q, "(%s)" % ", ".join(bases) if bases else "")
                names = [(q, "py:class")] + ([(node.name, "py:class")] if short_names else [])
                pg.heading(2, sig, blob(srel, node.lineno), names, _decos(node) and [" ".join(span(x) for x in _decos(node))])
                pg.add(*doc_md(ast.get_docstring(node)))
                init = next((b for b in node.body if isinstance(b, ast.FunctionDef) and b.name == "__init__"), None)
                if init is not None and len(init.args.args) + len(init.args.kwonlyargs) > 1:
                    pg.add("", "Constructor: " + span(_sig(init, node.name).replace(".__init__", "")
                                                      .replace("def ", "", 1)), "")
                for b in node.body:
                    if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)) and not b.name.startswith("_"):
                        names = [(q + "." + b.name, "py:method")]
                        if short_names:
                            names.append((b.name, "py:method"))
                        dec = _decos(b)
                        pg.heading(3, _sig(b, q), blob(srel, b.lineno), names,
                                   dec and [" ".join(span(x) for x in dec)])
                        pg.add(*doc_md(ast.get_docstring(b)))
            else:
                names = [(q, "py:function")] + ([(node.name, "py:function")] if short_names else [])
                dec = _decos(node)
                pg.heading(2, _sig(node, mod), blob(srel, node.lineno), names, dec and [" ".join(span(x) for x in dec)])
                pg.add(*doc_md(ast.get_docstring(node)))
        if data:
            pg.add("", "## Module data", "")
            for nm, lineno, sig in data:
                pg.heading(3, sig, blob(srel, lineno), [(mod + "." + nm, "py:data")]
                           + ([(nm, "py:data")] if short_names else []))
        page_rel = mod.replace(".", "/") + ".md"
        if parts and os.path.basename(path).startswith("__init__"):
            page_rel = mod.replace(".", "/") + "/index.md"
        md, syms = pg.text()
        sec = mod.rsplit(".", 1)[0] if "." in mod else mod
        out.append((page_rel, (md, syms), sec, title_of(mod, syms)))
    return out


# ── Rust crates ─────────────────────────────────────────────────────────────

_RITEM = re.compile(r"^(\s*)pub\s+(?:unsafe\s+|const\s+|async\s+|extern\s+\"[^\"]*\"\s+)*"
                    r"(fn|struct|enum|trait|type|const|static|mod|union)\s+([A-Za-z_]\w*)")
_IMPL = re.compile(r"^\s*(?:unsafe\s+)?impl\b(?:\s*<(?:[^<>]|<(?:[^<>]|<[^<>]*>)*>)*>)?\s+(?:(?:[\w:]+(?:<.*?>)?)\s+for\s+)?"
                   r"&?(?:mut\s+)?([\w:]+)")
_TRAIT = re.compile(r"^\s*pub\s+(?:unsafe\s+)?trait\s+(\w+)")


def _code(ln):
    return re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])\'|//.*$', "", ln)


def rust_doc_above(lines, i):
    """The doc of the item at lines[i]: its `///` lines, else a plain
    `/* */` or `//` comment directly above (libnyx's ffi.rs), attributes
    between allowed."""
    j = i - 1
    while j >= 0 and lines[j].strip().startswith("#["):
        j -= 1
    doc = []
    while j >= 0 and lines[j].strip().startswith("///"):
        doc.insert(0, re.sub(r"^\s*///\s?", "", lines[j]))
        j -= 1
    if doc:
        return doc, True
    if j >= 0 and lines[j].strip().endswith("*/"):
        k = j
        while k >= 0 and "/*" not in lines[k]:
            k -= 1
        if k >= 0:
            block = "\n".join(lines[k:j + 1])
            block = re.sub(r"^\s*/\*+|\*+/\s*$", "", block.strip())
            return [re.sub(r"^\s*\*\s?", "", x).strip() for x in block.split("\n")], False
    plain = []
    while j >= 0 and lines[j].strip().startswith("//") and not lines[j].strip().startswith("//!"):
        plain.insert(0, re.sub(r"^\s*//\s?", "", lines[j]))
        j -= 1
    return plain, False


def rust_sig(lines, i):
    """The item's signature: from its line to the `{` or `;` that ends it
    (a struct/enum/trait's body excluded), whitespace collapsed; string
    literals (extern "C") kept."""
    buf, depth = [], 0
    for k in range(i, min(i + 40, len(lines))):
        raw = lines[k]
        c = re.sub(r'"(?:\\.|[^"\\])*"', lambda m: "\0" * len(m.group(0)), raw)
        cm = c.find("//")
        if cm >= 0:
            raw, c = raw[:cm], c[:cm]
        for pos, ch in enumerate(c):
            if ch in "([<":
                depth += 1
            elif ch in ")]>" and not (ch == ">" and pos and c[pos - 1] == "-"):
                depth -= 1
            elif ch in "{;" and depth <= 0:
                buf.append(raw[:pos])
                return re.sub(r"\s+", " ", " ".join(buf)).strip().rstrip(",")
        buf.append(raw)
    return re.sub(r"\s+", " ", " ".join(buf)).strip()


def rust_body(lines, i):
    """(first, last) line index of the item's braced body, or None."""
    depth, opened = 0, False
    for k in range(i, min(i + 2000, len(lines))):
        c = _code(lines[k])
        if not opened and ";" in c and "{" not in c and "(" not in c.split(";")[0][-1:]:
            if re.search(r";\s*$", c) and depth == 0:
                return None
        depth += c.count("{") - c.count("}")
        if "{" in c:
            opened = True
        if opened and depth <= 0:
            return (i, k)
    return None


def rust_items(path):
    """The pub items of one .rs file: [dict(name, kind, line (0-based),
    owner (impl/trait type or None), doc, sig)]; #[cfg(test)] code and
    /* */ blocks skipped."""
    lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    out, depth, owners, in_block, test_until, test_attr = [], 0, [], False, None, False
    for i, ln in enumerate(lines):
        s = ln.strip()
        if in_block:
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*") and "*/" not in s:
            in_block = True
            continue
        if s.startswith("#[cfg") and re.search(r"\b(?:test|doctest)\b", s) and "not(test" not in s:
            test_attr = True
            continue
        if s.startswith("#[") or s.startswith("//"):
            continue
        hidden = test_attr or test_until is not None
        m = _RITEM.match(ln)
        owner = owners[-1][1] if owners else None
        in_trait = bool(owners) and owners[-1][2]
        if m and not hidden and m.group(2) != "mod":
            doc, _ = rust_doc_above(lines, i)
            out.append(dict(name=m.group(3), kind=m.group(2), line=i, owner=owner, doc=doc, sig=rust_sig(lines, i)))
        elif in_trait and not hidden and re.match(r"^\s*(?:unsafe\s+)?(?:async\s+)?fn\s+(\w+)", ln) and \
                depth == owners[-1][0] + 1:
            nm = re.match(r"^\s*(?:unsafe\s+)?(?:async\s+)?fn\s+(\w+)", ln).group(1)
            doc, _ = rust_doc_above(lines, i)
            out.append(dict(name=nm, kind="fn", line=i, owner=owner, doc=doc, sig=rust_sig(lines, i)))
        code = _code(ln)
        if "{" in code and not hidden:
            mi, mt = _IMPL.match(ln), _TRAIT.match(ln)
            if mt:
                owners.append((depth, mt.group(1), True))
            elif mi:
                owners.append((depth, mi.group(1).split("::")[-1], False))
        if test_attr and test_until is None and "{" in code:
            test_until = depth
        depth += code.count("{") - code.count("}")
        while owners and depth <= owners[-1][0]:
            owners.pop()
        if test_until is not None and depth <= test_until and "}" in code:
            test_until = None
        if s:
            test_attr = False
    return out, lines


def rust_page(path, rel, label, version, blob, keep=lambda it: True, bare_fields=False, title=None):
    """A page of one .rs file's pub items (those `keep` accepts), or None."""
    items, lines = rust_items(path)
    items = [it for it in items if keep(it)]
    if not items:
        return None
    pg = Page(title or rel, label, version, blob(rel))
    for it in items:
        owner, nm, kind = it["owner"], it["name"], it["kind"]
        q = "%s::%s" % (owner, nm) if owner else nm
        names = [(q, "rust:" + ("method" if owner and kind == "fn" else kind))]
        if owner:
            names.append((nm, names[0][1]))
        pg.heading(3 if owner else 2, it["sig"] or ("pub %s %s" % (kind, nm)), blob(rel, it["line"] + 1), names)
        doc = it["doc"]
        if doc:
            pg.add(*_rust_doc_md(doc))
        if kind in ("struct", "enum", "union") and not owner:
            body = rust_body(lines, it["line"])
            if body and body[1] - body[0] < 120:
                code = lines[body[0]:body[1] + 1]
                ind = min(len(x) - len(x.lstrip()) for x in code if x.strip())
                code = [x[ind:] for x in code]
                pg.add("")
                at = len(pg.lines) + 3       # code[0]: after the blank and the fence line
                pg.add(*_fence(code, "rust"))
                for k, cl in enumerate(code[1:], 1):
                    c = _code(cl)
                    if kind == "enum":
                        mv = re.match(r"^\s{2,}([A-Z]\w*)\s*(?:[,({=]|$)", c)
                        if mv and not cl.strip().startswith("#"):
                            pg.syms.append(("%s::%s" % (nm, mv.group(1)), "rust:variant", at + k))
                    else:
                        mf = re.match(r"^\s*pub\s+(\w+)\s*:", c)
                        if mf:
                            pg.syms.append(("%s.%s" % (nm, mf.group(1)), "rust:field", at + k))
                            if bare_fields:
                                pg.syms.append((mf.group(1), "rust:field", at + k))
    return pg


def _rust_doc_md(doc):
    """rustdoc markdown as written, with ``` fences kept as rust code and
    lines that would read as markdown escapes left untouched."""
    out, fence = [], None
    for ln in doc:
        m = re.match(r"^\s*(`{3,})(.*)$", ln)
        if m:
            if fence is None:
                fence = m.group(1)
                lang = m.group(2).strip()
                lang = "rust" if lang in ("", "ignore", "no_run", "should_panic", "compile_fail", "rust,ignore",
                                          "rust,no_run", "text") or lang.startswith("rust") else lang
                out.append(fence + lang)
                continue
            if m.group(1) == fence:
                fence = None
                out.append(m.group(1))
                continue
        if fence is None and re.match(r"^\s*#\s", ln) is None:
            ln = _HAZARD.sub(lambda mm: span(mm.group(0)) if "\\" in mm.group(0) or "<" in mm.group(0) else mm.group(0), ln)
        out.append(ln)
    if fence:
        out.append(fence)
    return [""] + out + [""]


# ── projects ────────────────────────────────────────────────────────────────

def build_angr(tag="v10.0.7", force=False):
    root = tree("angr", "https://github.com/angr/angr", tag, ["/angr/"], "angr/__init__.py")
    blob = gh("angr/angr", tag)
    pages = py_pages(os.path.join(root, "angr"), "angr", "angr", tag, blob, "angr")
    api = os.path.join(d.DATA, "angr", tag, "api")
    return write_set(api, pages, "https://github.com/angr/angr at %s" % tag, force)


def build_libnyx(tag="master", force=False):
    root = tree("libnyx", "https://github.com/nyx-fuzz/libnyx", "main", ["/libnyx/", "/config/", "/README.md"],
                "libnyx/src/ffi.rs")
    ref = head(root) or "main"
    blob = gh("nyx-fuzz/libnyx", ref)
    pages = []
    ffi = rust_page(os.path.join(root, "libnyx/src/ffi.rs"), "libnyx/src/ffi.rs", "libnyx", "main", blob,
                    title="libnyx C API (libnyx/src/ffi.rs)")
    if ffi:
        pages.append(("c-api.md", ffi, "Overview", title_of("C API (ffi.rs: nyx_* functions)", ffi.syms)))
    for rel, t in (("libnyx/src/lib.rs", "Rust API (libnyx/src/lib.rs)"),
                   ("config/src/config.rs", "Config keys (config/src/config.rs)"),
                   ("config/src/loader.rs", "Config loader (config/src/loader.rs)"),
                   ("config/src/lib.rs", "Config crate (config/src/lib.rs)")):
        p = os.path.join(root, rel)
        if not os.path.exists(p):
            continue
        pg = rust_page(p, rel, "libnyx", "main", blob, bare_fields=rel.startswith("config/"), title=t)
        if pg:
            pages.append((rel + ".md", pg, os.path.dirname(rel), title_of(t, pg.syms)))
    api = os.path.join(d.DATA, "libnyx", "master", "api")
    return write_set(api, pages, "https://github.com/nyx-fuzz/libnyx at %s" % ref, force)


def _defines(path):
    """{name: (line 1-based, full #define text with continuations)}."""
    lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    out = {}
    i = 0
    while i < len(lines):
        m = re.match(r"^\s*#\s*define\s+([A-Za-z_]\w*)", lines[i])
        if m:
            j = i
            while lines[j].rstrip().endswith("\\") and j + 1 < len(lines):
                j += 1
            out.setdefault(m.group(1), (i + 1, lines[i:j + 1]))
            i = j + 1
            continue
        i += 1
    return out, lines


def _comment_before(lines, i):
    """The comment block (or trailing comment) of the 0-based line i."""
    txt = []
    m = re.search(r"/\*(.*?)\*/\s*$|//(.*)$", lines[i])
    if m:
        txt.append((m.group(1) or m.group(2) or "").strip())
    j = i - 1
    if j >= 0 and lines[j].strip().endswith("*/"):
        k = j
        while k >= 0 and "/*" not in lines[k]:
            k -= 1
        if k >= 0 and k > i - 12:
            block = " ".join(re.sub(r"^\s*(/\*+|\*+/?|\*)", "", x).replace("*/", "").strip() for x in lines[k:j + 1])
            if block.strip():
                txt.insert(0, block.strip())
    return [t for t in txt if t]


def build_kvm_nyx(tag="master", force=False):
    root = tree("kvm-nyx", "https://github.com/nyx-fuzz/KVM-Nyx", "master", ["/include/uapi/", "/arch/x86/include/uapi/"],
                "include/uapi/linux/kvm.h")
    # the upstream UAPI headers at the release KVM-Nyx forks (a sparse
    # clone of its own: a copy holding kvm.h alone would make every other
    # header look new)
    base = tree("linux-uapi", "https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git", "v5.10.75",
                ["/include/uapi/", "/arch/x86/include/uapi/"], "include/uapi/linux/kvm_para.h")
    ref = head(root) or "master"
    blob = gh("nyx-fuzz/KVM-Nyx", ref)
    pages, total = [], 0
    for top in ("include/uapi", "arch/x86/include/uapi"):
        for dp, dn, fns in os.walk(os.path.join(root, top)):
            dn.sort()
            for f in sorted(fns):
                if not f.endswith(".h"):
                    continue
                rel = os.path.relpath(os.path.join(dp, f), root)
                new, lines = _defines(os.path.join(root, rel))
                upath = os.path.join(base, rel)
                if not os.path.exists(upath) and not os.path.isdir(os.path.dirname(upath)):
                    continue       # (not a header of the upstream sparse tree)
                old = _defines(upath)[0] if os.path.exists(upath) else {}
                added = sorted((v[0], k, v[1]) for k, v in new.items() if k not in old)
                if not added:
                    continue
                pg = Page("KVM-Nyx additions: " + rel, "KVM-Nyx", "master (over Linux v5.10.75)", blob(rel))
                pg.add("The macros this header defines in KVM-Nyx that the upstream kernel it is based on "
                       "(Linux v5.10.75) does not: the Nyx/kAFL hypercalls, exit reasons and ioctls. "
                       "Each is listed with its definition and the comment beside it.", "")
                for ln, nm, text in added:
                    kind = "c:macro"
                    sig = re.sub(r"^#\s*define\s+", "", " ".join(x.rstrip("\\").strip() for x in text))
                    sig = "#define " + re.split(r"/\*|//", sig)[0].strip()
                    pg.heading(2, sig, blob(rel, ln), [(nm, kind)],
                               [prose(c) for c in _comment_before(lines, ln - 1)] or None)
                total += len(added)
                prel = "kvm-nyx/" + rel + ".md"
                pages.append((prel, pg, "KVM-Nyx additions", title_of(rel, pg.syms)))
    api = os.path.join(d.DATA, "kvm-nyx", "master", "api")
    return write_set(api, pages, "https://github.com/nyx-fuzz/KVM-Nyx at %s (diffed against Linux v5.10.75)" % ref, force)


def c_header(cfg, root, rel, tag, title=None):
    """source_api_build's header page of one C header (its ext mode, with
    cfg as the project) -> (md, syms) or None; plus bare member rows."""
    saved = (sab.P, sab.PROJ)
    sab.P, sab.PROJ = cfg, cfg["proj"]
    try:
        md, syms = sab.header_page(os.path.join(root, rel), rel, tag)
    finally:
        sab.P, sab.PROJ = saved
    if md is None:
        return None
    if title:
        md = re.sub(r"^# .*", "# " + title, md, count=1)
    return c_extras(md, syms, os.path.join(root, rel), rel, cfg, tag)


_FIELD = re.compile(r"^\s*(?:(?:const|volatile|struct|union|enum|unsigned|signed)\s+)*[A-Za-z_][\w]*[\s*]+"
                    r"([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)*(?::\s*\d+\s*)?;")


def c_extras(md, syms, path, rel, cfg, tag):
    """What a header page of source_api_build leaves out that a reader of
    these small headers looks up: each struct's fields (Struct.field and
    the bare field name, on the field's line of the declaration shown),
    and `static` (non-inline) helper functions defined in the header."""
    lines = md.split("\n")
    have = {(n, ln) for n, _k, ln in syms}
    names = {n for n, _k, _ln in syms}
    by_line = {}
    for n, k, ln in syms:
        by_line.setdefault(ln, []).append((n, k))
    out = list(syms)
    for i, ln in enumerate(lines):
        if not ln.startswith("#") or "struct" not in ln and "union" not in ln:
            continue
        owner = next((n for n, k in by_line.get(i + 1, []) if "." not in n), None)
        if not owner:
            continue
        # the declaration is the LAST fence before the next heading (a doc
        # comment's code example, fenced too, comes before it)
        j, k, fence = None, i + 1, None
        while k < len(lines) and (fence or not lines[k].startswith("#")):
            if lines[k].startswith("```"):
                if fence is None:
                    fence, start = re.match(r"^`+", lines[k]).group(0), k
                elif lines[k].strip() == fence:
                    fence = None
                    j = start
            k += 1
        if j is None:
            continue
        depth = 0
        k = j + 1
        while k < len(lines) and not lines[k].startswith("```"):
            code = re.sub(r"/\*.*?\*/|//.*$", "", lines[k])
            if depth == 1:
                m = _FIELD.match(code)
                if m:
                    for nm in (owner + "." + m.group(1), m.group(1)):
                        if (nm, k + 1) not in have:
                            out.append((nm, "c:member", k + 1))
                            have.add((nm, k + 1))
            depth += code.count("{") - code.count("}")
            k += 1
    src = open(path, encoding="utf-8", errors="replace").read().split("\n")
    blob = lambda r, n: cfg["blob"].format(tag=tag, path=r, line=n)  # noqa: E731
    add = []
    for i, ln in enumerate(src):
        m = re.match(r"^static\s+(?!inline)[\w\s*]+?\b([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{?\s*$", ln)
        if not m or m.group(1) in names:
            continue
        sig = re.sub(r"\s*\{\s*$", "", ln.strip())
        end = i
        depth = 0
        for k in range(i, min(i + 200, len(src))):
            depth += src[k].count("{") - src[k].count("}")
            end = k
            if depth == 0 and "}" in src[k]:
                break
        add.append((m.group(1), sig, i + 1, src[i:end + 1]))
    if add:
        if lines and lines[-1] == "":
            lines.pop()
        lines += ["", "## Static helper functions", ""]
        for nm, sig, at, body in add:
            lines += ["### " + span(sig), ""]
            out.append((nm, "c:function", len(lines) - 1))
            lines += ["[source](%s)" % blob(rel, at)] + _fence(body, "c")
        md = sab.tidy("\n".join(lines)).rstrip("\n") + "\n"
    return md, out


def build_nyx(tag="master", force=False):
    pages = []
    # nyx.h and the packer (nyx-fuzz/packer)
    pk = tree("nyx-packer", "https://github.com/nyx-fuzz/packer", "master", ["/nyx.h", "/packer/", "/README.md"], "nyx.h")
    pref = head(pk) or "master"
    pblob = gh("nyx-fuzz/packer", pref)
    cfg = dict(proj="nyx", label="Nyx packer", ext=True, line_docs=("//",), strip="",
               blob="https://github.com/nyx-fuzz/packer/blob/{tag}/{path}#L{line}", c_files=False)
    h = c_header(cfg, pk, "nyx.h", pref, "nyx.h (Nyx guest API: hypercalls, structs, helpers)")
    if h:
        pages.append(("nyx.h.md", h, "Overview", title_of("nyx.h: hypercalls, structs, helpers (nyx-fuzz/packer)", h[1])))
    cpy = os.path.join(pk, "packer", "common", "config.py")
    if os.path.exists(cpy):
        pages.append(argparse_page(cpy, "packer/common/config.py", pblob, "Nyx packer", "master",
                                   "Packer options (packer/common/config.py)", "Packer"))
    # libnyx's config keys
    ln_ = tree("libnyx", "https://github.com/nyx-fuzz/libnyx", "main", ["/libnyx/", "/config/", "/README.md"],
               "config/src/config.rs")
    lref = head(ln_) or "main"
    lblob = gh("nyx-fuzz/libnyx", lref)
    pg = rust_page(os.path.join(ln_, "config/src/config.rs"), "config/src/config.rs", "libnyx", lref[:12], lblob,
                   bare_fields=True, title="libnyx config keys (config/src/config.rs)")
    if pg:
        pages.append(("libnyx-config.md", pg, "libnyx", title_of("libnyx config keys (config.ron / config.rs)", pg.syms)))
    # QEMU-Nyx's nyx/ tree
    qtag = "qemu-nyx-4.2.0"
    qn = tree("qemu-nyx", "https://github.com/nyx-fuzz/QEMU-Nyx", qtag, ["/nyx/", "/README*"], "nyx/interface.c")
    pages += qemu_nyx_pages(qn, qtag)
    api = os.path.join(d.DATA, "nyx", "master", "api")
    return write_set(api, pages, "nyx-fuzz/packer at %s; nyx-fuzz/libnyx at %s; nyx-fuzz/QEMU-Nyx at %s"
                     % (pref, lref, qtag), force)


def argparse_page(path, rel, blob, label, ver, title, sec):
    """Every add_argument() option of a Python CLI with its help text."""
    src = open(path, encoding="utf-8", errors="replace").read()
    pg = Page(title, label, ver, blob(rel))
    try:
        tree_ = ast.parse(src)
    except SyntaxError:
        tree_ = None
    calls = []
    # names a help= refers to (modes_help = "..." built from literals)
    consts = {}
    for node in ast.walk(tree_) if tree_ else []:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                consts.setdefault(node.targets[0].id, ast.literal_eval(node.value))
            except Exception:
                pass
    for node in ast.walk(tree_) if tree_ else []:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
            args = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            kw = {k.arg: k.value for k in node.keywords if k.arg}
            hl = kw.get("help")
            htxt = _str_value(hl, consts)
            mv = kw.get("metavar")
            mtxt = mv.value if isinstance(mv, ast.Constant) and isinstance(mv.value, str) else ""
            dv = kw.get("default")
            calls.append((node.lineno, args, mtxt, htxt, ast.unparse(dv) if dv is not None else None))
    for lineno, args, mv, h, dv in sorted(calls):
        if not args:
            continue
        sig = " ".join(args) + (" " + mv if mv and args[0].startswith("-") else "")
        names = [(a, "cli:option") for a in args]
        hl = [re.sub(r"\s+", " ", x).strip() for x in h.split("\n") if x.strip()] if h else []
        extra = [prose(hl[0])] if len(hl) == 1 else ["- " + prose(x) for x in hl]
        if dv not in (None, "None", "''", '""'):
            extra += ["", "Default: " + span(dv)]
        pg.heading(2, sig, blob(rel, lineno), names, extra or None)
    return (os.path.splitext(os.path.basename(rel))[0] + "-options.md" if sec != "Packer" else "packer-options.md",
            pg, sec, title_of(title, pg.syms))


def _str_value(node, consts):
    """help= text: a literal, a name bound to a literal (a list or dict of
    them joined), else the expression as written."""
    if node is None:
        return ""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in consts:
        v = consts[node.id]
        if isinstance(v, str):
            return v
        if isinstance(v, (list, tuple)):
            return ", ".join(str(x) for x in v)
        if isinstance(v, dict):
            return "; ".join("%s: %s" % kv for kv in v.items())
    return span(ast.unparse(node))


def qemu_nyx_pages(root, tag):
    """QEMU-Nyx's nyx/ tree: the nyx device's properties, the environment
    variables it reads, the hypercalls it handles; and its headers."""
    blob = gh("nyx-fuzz/QEMU-Nyx", tag)
    props, envs, hcs = [], [], {}
    files = []
    for dp, dn, fns in os.walk(os.path.join(root, "nyx")):
        dn.sort()
        files += [os.path.join(dp, f) for f in sorted(fns) if f.endswith((".c", ".h"))]
    for f in files:
        rel = os.path.relpath(f, root)
        text = open(f, encoding="utf-8", errors="replace").read()
        lines = text.split("\n")
        # (a property may span lines: DEFINE_PROP_UINT32("aux_buffer_size",\n ...)
        for m in re.finditer(r'(DEFINE_PROP_\w+)\(\s*"([\w-]+)"\s*,\s*((?:[^()]|\([^()]*\))*)\)', text):
            props.append((m.group(2), m.group(1), re.sub(r"\s+", " ", m.group(3)), rel,
                          text[:m.start()].count("\n") + 1, lines))
        for i, ln in enumerate(lines):
            for m in re.finditer(r'getenv\(\s*"(\w+)"', ln):
                envs.append((m.group(1), rel, i + 1, lines))
            for m in re.finditer(r"\bKVM_EXIT_KAFL_([A-Z0-9_]+)", ln):
                key = m.group(1)
                if key not in hcs or ("case" in ln and "case" not in hcs[key][3]):
                    hcs[key] = (rel, i + 1, lines, ln)
    pages = []
    pg = Page("QEMU-Nyx: the nyx device, environment, hypercalls", "QEMU-Nyx", tag, blob("nyx"))
    pg.add("The `-device nyx,...` properties (nyx/interface.c), the environment variables the "
           "nyx/ code reads, and each kAFL/Nyx hypercall QEMU-Nyx handles (the `KVM_EXIT_KAFL_*` "
           "exit KVM-Nyx raises for `HYPERCALL_KAFL_*`).", "", "## Device properties (`-device nyx,NAME=VALUE`)", "")
    seen = set()
    for nm, macro, rest, rel, ln, lines in props:
        if nm in seen:
            continue
        seen.add(nm)
        pg.heading(3, "%s(\"%s\", %s)" % (macro, nm, rest.strip()), blob(rel, ln), [(nm, "qemu:device-prop")],
                   [prose(c) for c in _comment_before(lines, ln - 1)] or None)
    pg.add("", "## Environment variables", "")
    seen = set()
    for nm, rel, ln, lines in envs:
        if nm in seen:
            continue
        seen.add(nm)
        pg.heading(3, 'getenv("%s")' % nm, blob(rel, ln), [(nm, "env")],
                   [span(lines[ln - 1].strip())])
    pg.add("", "## Hypercalls handled", "")
    for key in sorted(hcs):
        rel, ln, lines, text = hcs[key]
        pg.heading(3, "HYPERCALL_KAFL_%s (KVM_EXIT_KAFL_%s)" % (key, key), blob(rel, ln),
                   [("HYPERCALL_KAFL_" + key, "nyx:hypercall"), ("KVM_EXIT_KAFL_" + key, "c:macro")],
                   [span(text.strip())])
    pages.append(("qemu-nyx/interface.md", pg, "QEMU-Nyx", title_of("QEMU-Nyx: device properties, environment, hypercalls", pg.syms)))
    cfg = dict(proj="qemu-nyx", label="QEMU-Nyx", ext=True, line_docs=("//",), strip="",
               blob="https://github.com/nyx-fuzz/QEMU-Nyx/blob/{tag}/{path}#L{line}", c_files=False)
    for f in files:
        rel = os.path.relpath(f, root)
        if not rel.endswith(".h"):
            continue
        try:
            h = c_header(cfg, root, rel, tag)
        except Exception as e:     # one odd header must not stop the set
            print("FAIL %s: %s" % (rel, e), file=sys.stderr)
            continue
        if h and h[1]:
            pages.append(("qemu-nyx/" + rel + ".md", h, "QEMU-Nyx " + os.path.dirname(rel), title_of(rel, h[1])))
    return pages


# AFL++: source_api_build's header mode over include/*.h, plus three pages
sab.PROJECTS.setdefault("aflpp", dict(
    label="AFL++", repo="https://github.com/AFLplusplus/AFLplusplus.git",
    blob="https://github.com/AFLplusplus/AFLplusplus/blob/{tag}/{path}#L{line}",
    sparse=["/include", "/src"], marker="include", inc=["include"], strip="include/",
    c_files=False, ext=True, line_docs=("//",)))


def cmin_py_section(pg, root, blob):
    """afl-cmin before src/afl-cmin.c (v4.40c) is the Python afl-cmin.py: its
    options are an argparse parser (--as_queue, --crash-dir, -T all). Its
    section follows the C tools' usage() for every version that ships it."""
    f = "afl-cmin.py"
    p = os.path.join(root, f)
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace") as fh:
            src = fh.read().split("\n")
        a = next((i for i, ln in enumerate(src) if re.match(r"\s*parser\s*=\s*argparse\.ArgumentParser\(", ln)), None)
        b = next((i for i, ln in enumerate(src) if a is not None and i > a and re.match(r"\s*args\s*=\s*parser\.parse_args\(", ln)), None)
        if a is not None and b is not None:
            body = src[a:b]
            while body and not body[-1].strip():
                body.pop()
            pg.heading(2, "afl-cmin.py options (argparse)", blob(f, a + 1), [])
            at = len(pg.lines) + 3
            pg.add(*_fence(body, "python"))
            seen = set()
            for k, ln in enumerate(body):
                for o in re.findall(r'''["'](-{1,2}[A-Za-z][\w-]*)["']''', ln):
                    if o not in seen:
                        seen.add(o)
                        pg.syms.append((o, "cli:option", at + k))


def aflpp_pages(root, tag):
    # the scripts whose help text tool-usage.md shows (the clone is sparse:
    # /include and /src)
    ensure_sparse(root, ["/afl-addseeds", "/afl-whatsup", "/afl-wine-trace"])
    blob = gh("AFLplusplus/AFLplusplus", tag)
    out = []
    # the environment list
    rel = "include/envs.h"
    lines = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read().split("\n")
    pg = Page("AFL++ environment variables (include/envs.h)", "AFL++", tag, blob(rel))
    pg.add("Every variable AFL++'s tools accept (`afl_environment_variables[]`; a name not on this list "
           "makes afl-fuzz warn), and the deprecated ones. `docs/env_variables.md` explains most of them.", "")
    cur = None
    for i, ln in enumerate(lines):
        m = re.match(r"^\s*static\s+char\s*\*\s*(\w+)\[\]", ln)
        if m:
            cur = m.group(1)
            pg.add("", "## " + span(cur + "[]"), "", "[source](%s)" % blob(rel, i + 1), "")
            continue
        for e in re.findall(r'"(\w+)"', ln) if cur else []:
            pg.add("- %s · [envs.h:%d](%s)" % (span(e), i + 1, blob(rel, i + 1)))
            pg.syms.append((e, "env", len(pg.lines)))
    out.append(("envs.md", pg, "Overview", "Environment variables (include/envs.h)"))
    # the custom mutator API: the symbols afl-fuzz looks up
    hdr = open(os.path.join(root, "include/afl-fuzz.h"), encoding="utf-8", errors="replace").read().split("\n")
    pg = Page("AFL++ custom mutator API (afl_custom_*)", "AFL++", tag, blob("src/afl-fuzz-mutators.c"))
    pg.add("The functions a custom mutator library exports, as afl-fuzz looks them up "
           "(`dlsym` in src/afl-fuzz-mutators.c, the Python module's names in src/afl-fuzz-python.c), "
           "each with its member of `struct custom_mutator` (include/afl-fuzz.h) and its doc comment. "
           "See docs/custom_mutators.md.", "")
    seen = set()
    for f in ("src/afl-fuzz-mutators.c", "src/afl-fuzz-python.c"):
        src = open(os.path.join(root, f), encoding="utf-8", errors="replace").read().split("\n")
        for i, ln in enumerate(src):
            for nm in re.findall(r'"(afl_custom_\w+)"', ln):
                if nm in seen:
                    continue
                seen.add(nm)
                note = [x for x in _comment_before(src, i) if "afl_custom" in x or "required" in x or "optional" in x]
                extra = [prose(n) for n in note]
                # the struct member: its prototype and doc comment
                for k, h in enumerate(hdr):
                    if re.search(r"\(\s*\*\s*%s\s*\)" % re.escape(nm), h):
                        j = k
                        while j < len(hdr) and ";" not in hdr[j]:
                            j += 1
                        doc = []
                        b = k - 1
                        if b >= 0 and hdr[b].strip().endswith("*/"):
                            a = b
                            while a >= 0 and "/*" not in hdr[a]:
                                a -= 1
                            doc = [re.sub(r"^\s*(/\*+|\*/|\*)", "", x).rstrip().replace("*/", "") for x in hdr[a:b + 1]]
                            doc = [x for x in doc if x.strip()]
                        extra += ["", "In `struct custom_mutator` ([include/afl-fuzz.h:%d](%s)):" % (k + 1, blob("include/afl-fuzz.h", k + 1))]
                        extra += _fence([x.strip() for x in hdr[k:j + 1]], "c")
                        if doc:
                            extra += [""] + sab.body_md(sab.doxy(doc)).split("\n")
                        break
                pg.heading(2, nm, blob(f, i + 1), [(nm, "c:function")], extra or None)
    out.append(("custom-mutator-api.md", pg, "Overview", title_of("Custom mutator API (afl_custom_*)", pg.syms)))
    # each tool's usage()
    pg = Page("AFL++ tools: usage() of afl-fuzz, afl-showmap, afl-tmin, afl-analyze, afl-cmin, afl-cc; "
              "help text of afl-addseeds, afl-whatsup, afl-wine-trace", "AFL++", tag, blob("src"))
    pg.add("The help text each tool prints (`-h`), as its `usage()` writes it (afl-cc: `maybe_usage()`), "
           "and the help text of the scripts at the top of the tree.", "")
    for tool, fn in (("afl-fuzz", "usage"), ("afl-showmap", "usage"), ("afl-tmin", "usage"),
                     ("afl-analyze", "usage"), ("afl-cmin", "usage"), ("afl-cc", "maybe_usage")):
        f = "src/%s.c" % tool
        p = os.path.join(root, f)
        if not os.path.exists(p):
            continue
        src = open(p, encoding="utf-8", errors="replace").read()
        m = re.search(r"static void %s\(.*?\n\}" % fn, src, re.S)
        if not m:
            continue
        start = src[:m.start()].count("\n") + 1
        body = m.group(0).split("\n")
        pg.heading(2, "%s usage()" % tool, blob(f, start), [])
        at = len(pg.lines) + 3       # body[0]: after the blank and the fence line
        pg.add(*_fence(body, "c"))
        seen = set()
        for k, ln in enumerate(body):
            # an option line ("  -i dir ...") or a quoted option (afl-cc's
            # 'use "-hh"')
            for o in re.findall(r'"\s{2,}(-{1,2}[A-Za-z][\w-]*)\b', ln) + \
                    re.findall(r'\\"(-{1,2}[A-Za-z][\w-]*)\\"', ln):
                if o not in seen:
                    seen.add(o)
                    pg.syms.append((o, "cli:option", at + k))
    cmin_py_section(pg, root, blob)
    # the scripts' own help text: from the usage line to the last option line
    for tool in ("afl-addseeds", "afl-whatsup", "afl-wine-trace"):
        p = os.path.join(root, tool)
        if not os.path.isfile(p):
            continue
        src = open(p, encoding="utf-8", errors="replace").read().split("\n")
        first = next((i for i, l in enumerate(src) if re.search(r"(?i)\b(usage|syntax)\b", l)
                      and re.search(r"echo|print", l)), None)
        if first is None:
            continue
        last = first
        for i in range(first, min(len(src), first + 30)):
            if re.match(r"""^\s*(?:echo|print\()\s*["']?\s{0,4}-{1,2}[A-Za-z]""", src[i]):
                last = i
        body = src[first:last + 1]
        pg.heading(2, "%s usage" % tool, blob(tool, first + 1), [])
        at = len(pg.lines) + 3
        pg.add(*_fence(body, "python" if src[0].endswith("python3") else "sh"))
        seen = set()
        for k, ln in enumerate(body):
            for o in re.findall(r"""^\s*(?:echo|print\()\s*["']?\s{0,4}(-{1,2}[A-Za-z][\w-]*)\s""", ln):
                if o not in seen:
                    seen.add(o)
                    pg.syms.append((o, "cli:option", at + k))
    out.append(("tool-usage.md", pg, "Overview", "Tool options: usage() of afl-fuzz, afl-showmap, afl-tmin, afl-analyze, "
                "afl-cmin, afl-cc; afl-addseeds, afl-whatsup, afl-wine-trace"))
    return [(rel_, *pg_.text(), sec_, title_) for rel_, pg_, sec_, title_ in out]


def build_aflpp(tag="v5.03c", force=False):
    sab.PROJECTS["aflpp"]["extra_pages"] = lambda root, t: [(r, md, s, ti, sy) for r, md, sy, s, ti in aflpp_pages(root, t)]
    return _sab_build("aflpp", tag, force)


def _sab_build(project, tag, force):
    """source_api_build.build of a project into a staging tree, swapped in."""
    sab.PROJ, sab.P = project, sab.PROJECTS[project]
    dest = os.path.join(d.DATA, project)
    stage_root = os.path.join(d.DATA, project, ".api-stage")
    shutil.rmtree(stage_root, ignore_errors=True)
    ok = sab.build(tag, stage_root, force=True)
    new = os.path.join(stage_root, tag, "api")
    api = os.path.join(dest, tag, "api")
    if ok and os.path.exists(os.path.join(new, "index.tsv")):
        old = api + ".old"
        shutil.rmtree(old, ignore_errors=True)
        if os.path.isdir(api):
            os.replace(api, old)
        os.makedirs(os.path.dirname(api), exist_ok=True)
        os.replace(new, api)
        shutil.rmtree(old, ignore_errors=True)
    shutil.rmtree(stage_root, ignore_errors=True)
    return ok


# Unicorn: the header set plus the Python binding and the include guards
def unicorn_pages(root, tag):
    ensure_sparse(root, ["/bindings/python/"])
    blob = gh("unicorn-engine/unicorn", tag)
    out = []
    pkg = os.path.join(root, "bindings", "python", "unicorn")
    if os.path.isdir(pkg):
        for rel, (md, syms), sec, title in py_pages(
                pkg, "unicorn", "Unicorn", tag, blob, "bindings/python/unicorn", short_names=True,
                skip_mods=lambda m: m.split(".")[1:2] and m.split(".")[1].endswith(("_const", "_py2"))):
            out.append(("python/" + rel, md, "Python binding", "Python: " + title, syms))
    # include guards and the platform.h compatibility helpers
    pg = Page("Unicorn headers: include guards and platform.h helpers", "Unicorn", tag, blob("include/unicorn"))
    pg.add("Each public header's include guard (test it with `#ifdef` to know the header was "
           "included), and the helpers include/unicorn/platform.h defines for compilers that lack them.", "")
    inc = os.path.join(root, "include", "unicorn")
    for f in sorted(os.listdir(inc)) if os.path.isdir(inc) else []:
        if not f.endswith(".h"):
            continue
        rel = "include/unicorn/" + f
        lines = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read().split("\n")
        for i in range(len(lines) - 1):
            m = re.match(r"^\s*#\s*ifndef\s+(\w+)\s*$", lines[i])
            if m and re.match(r"^\s*#\s*define\s+%s\s*$" % m.group(1), lines[i + 1]):
                pg.heading(2, "#define %s" % m.group(1), blob(rel, i + 2), [(m.group(1), "c:macro")],
                           ["Include guard of %s." % span(rel)])
                break
        if f == "platform.h":
            for i, ln in enumerate(lines):
                m = re.match(r"^\s*static\s+(?:inline\s+)?[\w\s*]+?\b(\w+)\s*\(([^)]*)\)\s*\{?\s*$", ln)
                if m:
                    cond = ""
                    for k in range(i - 1, -1, -1):
                        if re.match(r"^\s*#\s*if", lines[k]):
                            cond = lines[k].strip()
                            break
                    pg.heading(2, re.sub(r"\s*\{\s*$", "", ln.strip()), blob(rel, i + 1), [(m.group(1), "c:function")],
                               ["Defined only under %s." % span(cond)] if cond else None)
    md, syms = pg.text()
    out.append(("headers-guards-and-platform.md", md, "Overview", title_of("Include guards and platform.h helpers", syms), syms))
    return out


# Capstone: the header set plus the Python binding (bindings/python/capstone)
def capstone_pages(root, tag):
    ensure_sparse(root, ["/bindings/python/"])
    blob = gh("capstone-engine/capstone", tag)
    out = []
    pkg = os.path.join(root, "bindings", "python", "capstone")
    if os.path.isdir(pkg):
        for rel, (md, syms), sec, title in py_pages(
                pkg, "capstone", "Capstone", tag, blob, "bindings/python/capstone", short_names=True,
                # (the *_const modules repeat the C enumerators the headers index)
                skip_mods=lambda m: m.split(".")[1:2] and m.split(".")[1].endswith(("_const", "_py2"))):
            out.append(("python/" + rel, md, "Python binding", "Python: " + title, syms))
    return out


def build_capstone(tag="5.0.9", force=False):
    cfg = sab.PROJECTS["capstone"]
    cfg["extra_pages"] = capstone_pages
    # Capstone 2.x keeps its headers in include/ itself (include/capstone.h),
    # 3.0 on in include/capstone/: read whichever this tag has
    saved = cfg.get("inc")
    sab.PROJ, sab.P = "capstone", cfg
    root = sab.clone(tag)
    if not os.path.isdir(os.path.join(root, "include", "capstone")) and \
            os.path.exists(os.path.join(root, "include", "capstone.h")):
        cfg["inc"] = ["include"]
    try:
        return _sab_build("capstone", tag, force)
    finally:
        cfg["inc"] = saved


def build_unicorn(tag="2.1.4", force=False):
    sab.PROJECTS["unicorn"]["extra_pages"] = unicorn_pages
    return _sab_build("unicorn", tag, force)


def build_libafl(tag="0.16.1", force=False):
    root = tree("libafl", "https://github.com/AFLplusplus/LibAFL", tag, ["/crates/"], "crates/libafl/src/lib.rs")
    if not os.path.exists(os.path.join(root, "crates/libafl/src/lib.rs")):
        root = os.path.join(d.DATA, "libafl", tag)
    blob = gh("AFLplusplus/LibAFL", tag)
    # what the rustdoc set (libafl-api) already has a page for, by last path part
    have = set()
    sym = os.path.join(FROZEN, "libafl-api", "symbols.tsv")
    if os.path.exists(sym):
        for ln in open(sym, encoding="utf-8", errors="replace"):
            nm = ln.split("\t", 1)[0]
            have.add(nm.split("::")[-1].rstrip("!"))
    pages = []
    crates = os.path.join(root, "crates")
    for crate in sorted(os.listdir(crates)):
        src = os.path.join(crates, crate, "src")
        # (libafl_nyx's items too: docs.rs builds it for macOS, where they
        # compile out; once the rustdoc-local pages are in libafl-api, the
        # `have` filter leaves them to that set)
        if not os.path.isdir(src):
            continue
        for dp, dn, fns in os.walk(src):
            dn[:] = sorted(x for x in dn if x not in ("tests", "benches", "examples", "target"))
            for f in sorted(fns):
                if not f.endswith(".rs"):
                    continue
                rel = os.path.relpath(os.path.join(dp, f), root)

                def keep(it):
                    return it["name"] not in have and not it["name"].startswith("_") and it["kind"] != "mod" \
                        and (it["owner"] is None or it["owner"] not in have)
                try:
                    pg = rust_page(os.path.join(root, rel), rel, "LibAFL", tag, blob, keep)
                except Exception as e:
                    print("FAIL %s: %s" % (rel, e), file=sys.stderr)
                    continue
                if pg and pg.syms:
                    pages.append((rel + ".md", pg, os.path.dirname(rel), title_of(rel, pg.syms)))
    api = os.path.join(d.DATA, "libafl", tag, "api")
    return write_set(api, pages, "https://github.com/AFLplusplus/LibAFL at %s (pub items without a rustdoc page)" % tag,
                     force)


BUILDERS = {"angr": build_angr, "libnyx": build_libnyx, "kvm-nyx": build_kvm_nyx, "nyx": build_nyx,
            "aflpp": build_aflpp, "libafl": build_libafl, "unicorn": build_unicorn,
            "capstone": build_capstone}
# the version :Docs shows (the default); libnyx, kvm-nyx and nyx are one
# clone at master, the rest take any release tag
VERSIONS = {"angr": "v10.0.7", "libnyx": "master", "kvm-nyx": "master", "nyx": "master", "aflpp": "v5.03c",
            "libafl": "0.16.1", "unicorn": "2.1.4", "capstone": "5.0.9"}
FIXED = ("libnyx", "kvm-nyx", "nyx")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", choices=sorted(BUILDERS))
    ap.add_argument("version", nargs="?")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.project in FIXED and a.version and a.version != VERSIONS[a.project]:
        sys.exit("%s: only %s is built (got %s)" % (a.project, VERSIONS[a.project], a.version))
    if hasattr(_oomguard, "wait_for_memory"):
        _oomguard.wait_for_memory()       # one build at a time, only with memory free
    r = BUILDERS[a.project](a.version or VERSIONS[a.project], a.force)
    sys.exit(0 if r is not False else 1)


if __name__ == "__main__":
    main()
