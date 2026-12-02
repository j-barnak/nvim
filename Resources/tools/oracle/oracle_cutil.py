"""Shared extraction helpers for the toolchain / BPF / fuzzing / RE oracles.

c_decls(path)      names declared in a C/C++ header, each with whether a
                   comment documents it (the comment block right above the
                   declaration, or a trailing //, /**< comment on its line).
doc_words(paths)   every identifier-like word in a project's own documentation
                   files (docs/*.rst, *.md, *.texi, man pages ...): a name in
                   this set is "documented upstream".
"""
import os
import re

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]*[A-Za-z0-9_]|[A-Za-z_]")

DOC_EXT = (".rst", ".md", ".txt", ".texi", ".texinfo", ".adoc", ".asciidoc", ".xml", ".html", ".1", ".2",
           ".3", ".5", ".7", ".8", ".man", ".pod", ".tex", ".org", ".markdown", ".rest")


def walk(root, exts=None, skip_dirs=(".git",)):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in skip_dirs]
        for f in fn:
            if exts is None or f.endswith(exts):
                yield os.path.join(dp, f)


def doc_files(root, exts=DOC_EXT):
    """The documentation files under root, minus a generated Source API tree
    (<ver>/api/ with symbols.tsv + source.txt, made by source_api_build.py /
    source_api_extra.py from the source itself): its pages are the source,
    not upstream documentation, so they must not make a name "documented"."""
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d != ".git" and not (
            os.path.exists(os.path.join(dp, d, "symbols.tsv")) and os.path.exists(os.path.join(dp, d, "source.txt")))]
        for f in fn:
            if exts is None or f.endswith(exts):
                yield os.path.join(dp, f)


def doc_words(paths, exts=DOC_EXT):
    """The words (identifiers, also dotted/dashed: -fsanitize, pwnlib.tubes)
    appearing in the documentation files under `paths` (files or dirs)."""
    words = set()
    for p in paths:
        files = [p] if os.path.isfile(p) else list(doc_files(p, exts))
        for f in files:
            try:
                txt = open(f, errors="replace").read()
            except OSError:
                continue
            for m in WORD.finditer(txt):
                w = m.group(0)
                words.add(w)
                # a dotted / scoped name also documents its last part
                for sep in (".", "::"):
                    if sep in w:
                        words.add(w.rsplit(sep, 1)[1])
    return words


def doc_text(paths, exts=DOC_EXT):
    out = []
    for p in paths:
        files = [p] if os.path.isfile(p) else list(doc_files(p, exts))
        for f in files:
            try:
                out.append(open(f, errors="replace").read())
            except OSError:
                pass
    return "\n".join(out)


_KEYWORDS = set("""if for while switch return sizeof typeof __typeof__ defined __attribute__ __declspec
__asm__ asm do else case default typedef struct union enum static inline const volatile extern
unsigned signed int char long short void float double bool _Bool __inline __inline__ alignof _Alignof
__builtin_expect likely unlikely offsetof __has_include __has_attribute __has_builtin""".split())


def _strip_strings(s):
    return re.sub(r'"(?:\\.|[^"\\])*"', '""', s)


def c_decls(path, api_macros=()):
    """-> [dict(name, kind, line, doc)] for the header at `path`.
    kind: function, macro, struct, union, enum, enumerator, typedef.
    Only top-level declarations (and enumerators inside a top-level enum)."""
    try:
        lines = open(path, errors="replace").read().split("\n")
    except OSError:
        return []
    # extern "C" { ... } is transparent
    prev = ""
    for k, l in enumerate(lines):
        st = l.strip()
        if re.match(r'^extern\s+"C(?:\+\+)?"\s*\{\s*$', st) or \
                (st in ("}", "};") and re.match(r"^#\s*if(?:def)?\s*(?:defined\s*\(?\s*)?__cplusplus", prev)):
            lines[k] = ""
        if st:
            prev = st
    out = []
    seen = set()
    depth = 0          # brace depth outside comments
    in_comment = False
    last_comment_end = -10  # line index where the last comment block ended
    enum_stack = []    # True when the current brace block is an enum body
    stmt = []          # the current top-level statement's lines
    stmt_start = None
    stmt_doc = False

    def add(name, kind, ln, doc):
        if not name or name in _KEYWORDS or name.startswith("__") and kind == "macro" and name.endswith("_H"):
            return
        key = (name, kind)
        if key in seen:
            # a re-declaration that is documented upgrades the entry
            if doc:
                for e in out:
                    if e["name"] == name and e["kind"] == kind:
                        e["doc"] = True
            return
        seen.add(key)
        out.append({"name": name, "kind": kind, "line": ln + 1, "doc": bool(doc)})

    i = 0
    cont_macro = False
    while i < len(lines):
        raw = lines[i]
        line = raw
        trailing_doc = False
        # comments
        code = ""
        j = 0
        while j < len(line):
            if in_comment:
                k = line.find("*/", j)
                if k < 0:
                    j = len(line)
                    break
                in_comment = False
                last_comment_end = i
                j = k + 2
                continue
            if line.startswith("/*", j):
                if code.strip():
                    trailing_doc = True
                in_comment = True
                j += 2
                continue
            if line.startswith("//", j):
                if code.strip():
                    trailing_doc = True
                else:
                    last_comment_end = i
                break
            code += line[j]
            j += 1
        if in_comment and not code.strip():
            i += 1
            continue
        s = code.strip()
        if cont_macro:
            cont_macro = s.endswith("\\")
            i += 1
            continue
        if not s:
            if not in_comment and last_comment_end != i:
                pass
            i += 1
            continue
        documented = last_comment_end >= i - 1 or trailing_doc
        if s.startswith("#"):
            m = re.match(r"#\s*define\s+([A-Za-z_]\w*)", s)
            if m and depth == 0:
                add(m.group(1), "macro", i, documented)
            cont_macro = s.endswith("\\")
            i += 1
            continue
        s = _strip_strings(s)
        if depth == 0 and not stmt:
            stmt_start = i
            stmt_doc = documented
        if enum_stack and enum_stack[-1] and depth >= 1:
            for m in re.finditer(r"(?:^|,)\s*([A-Za-z_]\w*)\s*(?:=|,|$)", s):
                add(m.group(1), "enumerator", i, documented)
        if depth == 0:
            stmt.append(s)
        opens = s.count("{")
        closes = s.count("}")
        if opens:
            head = " ".join(stmt) if depth == 0 else s
            m = re.search(r"\b(struct|union|enum)\s+([A-Za-z_]\w*)?\s*(?::\s*\w+\s*)?\{", head)
            if depth == 0 and m:
                if m.group(2):
                    add(m.group(2), m.group(1), stmt_start, stmt_doc)
                enum_stack.append(m.group(1) == "enum")
            elif depth == 0 and re.search(r"\)\s*(?:const\s*)?\{", head):
                # an inline function body
                fm = re.search(r"([A-Za-z_]\w*)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*(?:const\s*)?\{", head)
                if fm:
                    add(fm.group(1), "function", stmt_start, stmt_doc)
                enum_stack.append(False)
            else:
                m2 = re.search(r"\benum\b[^{]*\{", s)
                enum_stack.append(bool(m2) or (depth == 0 and bool(re.search(r"\benum\b", head))))
            if opens > 1:
                enum_stack.extend([False] * (opens - 1))
        if opens and depth == 0 and enum_stack and enum_stack[-1]:
            tail = s.split("{", 1)[1]
            for m in re.finditer(r"(?:^|,)\s*([A-Za-z_]\w*)\s*(?:=|,|$|\})", tail):
                add(m.group(1), "enumerator", i, documented)
        depth += opens - closes
        for _ in range(closes):
            if enum_stack:
                enum_stack.pop()
        if depth < 0:
            depth = 0
        if depth == 0 and (s.endswith(";") or s.endswith("}") or closes):
            full = " ".join(stmt)
            stmt = []
            # typedef ... NAME;  /  typedef ret (*NAME)(...);
            if full.startswith("typedef"):
                m = re.search(r"\(\s*\*\s*([A-Za-z_]\w*)\s*\)\s*\(", full) or \
                    re.search(r"([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;\s*$", full)
                if m:
                    add(m.group(1), "typedef", stmt_start, stmt_doc)
            elif "(" in full and "{" not in full:
                # a prototype: the identifier before the first ( that is not a macro call
                body = re.sub(r"\b(" + "|".join(map(re.escape, api_macros)) + r")\b(\s*\([^()]*\))?", " ", full) \
                    if api_macros else full
                body = re.sub(r"__attribute__\s*\(\(.*?\)\)", " ", body)
                m = re.search(r"([A-Za-z_]\w*)\s*\(", body)
                if m and m.group(1) not in _KEYWORDS:
                    pm = re.match(r"^[\w\s\*,]*?\(\s*\*\s*([A-Za-z_]\w*)\s*\)", body)
                    if not pm:
                        add(m.group(1), "function", stmt_start, stmt_doc)
        i += 1
    return out


FETCH = os.environ.get("ORACLE_SRC") or os.path.expanduser("~/.cache/nvim/oracle-src")


def src_tree(name, url, tag, patterns):
    """A blobless, depth-1, sparse checkout of url at tag, under
    FETCH/<name>-<tag> ("/" in the tag becomes "_"); made once."""
    import subprocess
    d = os.path.join(FETCH, "%s-%s" % (name, tag.replace("/", "_")))
    if os.path.isdir(os.path.join(d, ".git")):
        return d
    os.makedirs(FETCH, exist_ok=True)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "--filter=blob:none", "--depth", "1",
                    "--branch", tag, "--no-checkout", url, d], check=True, timeout=3600)
    if patterns:
        subprocess.run(["git", "-C", d, "sparse-checkout", "set", "--no-cone"] + list(patterns), check=True)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "-C", d, "checkout", "-q"], check=True, timeout=3600)
    return d


def words_in(text):
    return set(m.group(0) for m in IDENT.finditer(text))


RUST_ITEM = re.compile(r"^\s*pub\s+(?:unsafe\s+|const\s+|async\s+|extern\s+\"[^\"]*\"\s+)*"
                       r"(fn|struct|enum|trait|type|const|static|mod|union)\s+([A-Za-z_]\w*)")


def rust_items(root, skip=("tests", "benches", "examples", "target")):
    """pub items of the crate sources under root: [dict(name, kind, file,
    line, doc, depth)] (depth: 0 = at module level, >0 = inside an impl /
    trait). A `///` or `#[doc` right above (attributes allowed between)
    documents it; macro_rules! with #[macro_export] count as pub macros."""
    out = []
    for path in walk(root, (".rs",), skip_dirs=(".git",) + tuple(skip)):
        try:
            lines = open(path, errors="replace").read().split("\n")
        except OSError:
            continue
        depth = 0
        impl_depth = []
        doc = False
        export = False
        in_block = False          # inside /* ... */ (commented-out code)
        test_attr = False         # the next item is #[cfg(test)] / doctest-only
        test_until = None         # inside a test-only block: depth to leave at
        for i, ln in enumerate(lines):
            s = ln.strip()
            if in_block:
                if "*/" in s:
                    in_block = False
                continue
            if s.startswith("/*") and "*/" not in s:
                in_block = True
                continue
            if s.startswith("///") or s.startswith("#[doc") or s.startswith("//!"):
                doc = True
                continue
            if s.startswith("#[macro_export"):
                export = True
                continue
            if s.startswith("#[cfg") and re.search(r"\b(?:test|doctest)\b", s) and "not(test" not in s:
                test_attr = True
                continue
            if s.startswith("#[") or s.startswith("#!["):
                continue
            m = RUST_ITEM.match(ln)
            hidden = test_attr or test_until is not None
            if m and "pub(" not in s.split(m.group(1))[0] and not hidden:
                inner = bool(impl_depth)
                out.append({"name": m.group(2), "kind": m.group(1), "file": path, "line": i + 1, "doc": doc,
                            "inner": inner})
            m2 = re.match(r"^\s*macro_rules!\s*(\w+)", ln)
            if m2 and export and not hidden:
                out.append({"name": m2.group(1) + "!", "kind": "macro", "file": path, "line": i + 1, "doc": doc,
                            "inner": False})
            if test_attr and test_until is None and "{" in ln and re.match(r"^\s*(?:pub\s+)?mod\b", ln):
                test_until = depth            # a #[cfg(test)] mod: skip its body
            if re.match(r"^\s*(?:unsafe\s+)?impl\b|^\s*(?:pub\s+)?(?:unsafe\s+)?trait\b", ln) and "{" in ln:
                impl_depth.append(depth)
            code = re.sub(r'"(?:\\.|[^"\\])*"|//.*$', "", ln)
            depth += code.count("{") - code.count("}")
            while impl_depth and depth <= impl_depth[-1]:
                impl_depth.pop()
            if test_until is not None and depth <= test_until and "}" in code:
                test_until = None
            if s and not s.startswith("//"):
                doc = False
                export = False
                test_attr = False
    return out


def rust_private_files(root):
    """Files of a crate whose module is declared private (`mod helpers;`, not
    `pub mod`): their pub items are not the crate's API unless re-exported."""
    out = set()
    for path in walk(root, (".rs",), skip_dirs=(".git",)):
        try:
            txt = open(path, errors="replace").read()
        except OSError:
            continue
        base = os.path.dirname(path)
        stem = os.path.splitext(os.path.basename(path))[0]
        sub = base if stem in ("lib", "mod", "main") else os.path.join(base, stem)
        for m in re.finditer(r"(?m)^\s*((?:pub(?:\([^)]*\))?\s+)?)mod\s+(\w+)\s*;", txt):
            if m.group(1).strip() == "pub":
                continue
            for cand in (os.path.join(sub, m.group(2) + ".rs"), os.path.join(sub, m.group(2), "mod.rs")):
                if os.path.exists(cand):
                    out.add(cand)
                    d = os.path.splitext(cand)[0] if not cand.endswith("mod.rs") else os.path.dirname(cand)
                    for p2 in walk(d, (".rs",), skip_dirs=(".git",)) if os.path.isdir(d) else []:
                        out.add(p2)
    return out


def rust_reexported_names(root, private=()):
    """Names a crate re-exports with `pub use` from a public module (a `pub
    use` inside a private module re-exports nothing to the outside)."""
    names = set()
    for path in walk(root, (".rs",), skip_dirs=(".git",)):
        if path in private:
            continue
        try:
            txt = open(path, errors="replace").read()
        except OSError:
            continue
        for m in re.finditer(r"(?ms)^\s*pub\s+use\s+([^;]+);", txt):
            for g in re.findall(r"(\w+)::\*", m.group(1)):
                names.add("mod:" + g)      # `pub use linux::*`: module linux is public
            names.update(re.findall(r"\b(\w+)\b(?!\s*::)", m.group(1)))
    return names


def header_rows(tree, globs, api_macros=(), skip=lambda n: False):
    """Rows for every declaration of the headers matching globs (relative to tree)."""
    import glob as _g
    rows, seen = [], set()
    for pat in globs:
        for f in sorted(_g.glob(os.path.join(tree, pat))):
            rel = os.path.relpath(f, tree)
            for d in c_decls(f, api_macros):
                nm = d["name"]
                if nm in seen or skip(nm) or nm.startswith("_"):
                    continue
                seen.add(nm)
                rows.append({"name": nm, "kind": d["kind"], "where": "%s:%d" % (rel, d["line"]), "hdoc": d["doc"],
                             "header": os.path.basename(f)})
    return rows


def classify_header_rows(rows, doc_paths, exts=(".md", ".rst", ".txt", ".html", ".tex")):
    """documented = a doc comment on the declaration (need=def, api) or the
    project's docs name it (need=mention)."""
    words = doc_words([p for p in doc_paths if os.path.exists(p)], exts)
    for r in rows:
        if r.get("hdoc"):
            r.update({"cls": "documented", "need": "def", "evidence": "doc comment in " + r.get("header", ""), "api": True})
        elif r["name"] in words:
            r.update({"cls": "documented", "need": "mention", "evidence": "docs"})
        else:
            r["cls"] = "source-only"
    return rows


def py_items(pkg_root, pkg_name, skip_parts=("tests", "test", "testing", "examples", "_vendor", "vendor"),
             methods=True):
    """Public API of a Python package from its source: [dict(name (qualified),
    short, kind (module|class|function|method), file, line, doc (has a
    docstring))]. Private modules/names (leading _) and test dirs skipped;
    __all__ honoured when a module defines it."""
    import ast
    out = []
    for path in sorted(walk(pkg_root, (".py", ".pyi"))):
        rel = os.path.relpath(path, pkg_root)
        parts = rel[:-3 if rel.endswith(".py") else -4].split(os.sep)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if any(p.startswith("_") or p in skip_parts for p in parts):
            continue
        mod = ".".join([pkg_name] + parts)
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(open(path, errors="replace").read())
        except (SyntaxError, ValueError):
            continue
        allv = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                try:
                    allv = set(ast.literal_eval(node.value))
                except Exception:
                    pass
        out.append({"name": mod, "short": parts[-1] if parts else pkg_name, "kind": "module", "file": path, "line": 1,
                    "doc": ast.get_docstring(tree) is not None})
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name.startswith("_") or (allv is not None and node.name not in allv):
                    continue
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                out.append({"name": mod + "." + node.name, "short": node.name, "kind": kind, "file": path,
                            "line": node.lineno, "doc": ast.get_docstring(node) is not None})
                if kind == "class" and methods:
                    for b in node.body:
                        if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)) and not b.name.startswith("_"):
                            out.append({"name": "%s.%s.%s" % (mod, node.name, b.name), "short": b.name,
                                        "kind": "method", "file": path, "line": b.lineno,
                                        "doc": ast.get_docstring(b) is not None})
    return out


def sphinx_coverage(doc_dirs):
    """(modules covered by `.. automodule::` with :members:, names named by any
    auto*/py: directive, every word of the docs) for a Sphinx docs tree."""
    covered, named = set(), set()
    text = doc_text([d for d in doc_dirs if os.path.exists(d)], (".rst", ".md", ".txt", ".py"))
    for m in re.finditer(r"^\s*\.\.\s+(?:auto|py:)(\w+)::\s*([\w.]+)", text, re.M):
        kind, name = m.group(1), m.group(2)
        named.add(name)
        if kind in ("module", "automodule") or kind == "module":
            covered.add(name)
    for m in re.finditer(r"^\s*\.\.\s+automodule::\s*([\w.]+)", text, re.M):
        covered.add(m.group(1))
    for m in re.finditer(r":(?:py:)?(?:class|func|meth|mod|attr|obj|data|exc):`~?([\w.]+)`", text):
        named.add(m.group(1))
    words = set(re.findall(r"[A-Za-z_][\w.]*", text))
    return covered, named, words


def classify_py(rows, doc_dirs, docstring_counts=True):
    """documented = named by a Sphinx directive / role, or (docstring_counts)
    carrying a docstring in a module the docs automodule (or any module when
    the docs use no automodule at all); need=def. Else source-only."""
    covered, named, words = sphinx_coverage(doc_dirs)
    for r in rows:
        nm = r["name"]
        mod = r.get("module") or nm.rsplit(".", 1)[0]
        cls_ = nm.rsplit(".", 1)[0] if r["kind"] == "method" else None
        in_cov = any(nm.startswith(c + ".") or nm == c for c in covered) if covered else True
        if nm in named or (cls_ and cls_ in named and r.get("doc")):
            r.update({"cls": "documented", "need": "def", "evidence": "Sphinx directive/role"})
        elif docstring_counts and r.get("doc") and in_cov:
            r.update({"cls": "documented", "need": "def", "evidence": "docstring" + (" (automodule)" if covered else "")})
        elif r.get("short") in words and r["kind"] in ("class", "function") and nm.split(".")[-1] in words:
            # prose names the short name (ELFFile), not the dotted path: look that up
            r.update({"cls": "documented", "need": "mention", "evidence": "docs text (%s)" % nm,
                      "name": r["short"], "where": "%s [%s]" % (r.get("where", ""), nm)})
        else:
            r["cls"] = "source-only"
    return rows


DOCS_DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")


def readme_headings(tree, depth=2):
    """Every Markdown/RST heading (levels 1-4) of the doc files at most
    `depth` directories below tree: [dict(name, kind, where)]."""
    rows, seen = [], set()
    for f in walk(tree, (".md", ".rst", ".txt")):
        rel = os.path.relpath(f, tree)
        if rel.count("/") > depth:
            continue
        infence = False
        for i, ln in enumerate(open(f, errors="replace"), 1):
            if ln.startswith("```"):
                infence = not infence
                continue
            if infence:
                continue
            m = re.match(r"^(#{1,4})\s+(.+?)\s*#*\s*$", ln)
            if m:
                # the heading as displayed: link text, no backticks, no
                # emphasis markers; intraword underscores (HYPERCALL_KAFL_*,
                # new_from_loader) are part of the name and stay
                h = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(2)).replace("`", "")
                h = re.sub(r"(?<![\w\\])[*_]{1,3}(?=\S)|(?<=[^\s\\])[*_]{1,3}(?!\w)", "", h)
                h = re.sub(r"\\([^\w\s])", r"\1", h).strip()
                if len(h) >= 3 and h not in seen:
                    seen.add(h)
                    rows.append({"name": h, "kind": "heading", "where": "%s:%d" % (rel, i)})
    return rows
