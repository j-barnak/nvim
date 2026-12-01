"""Helpers for the "rest of the root" source oracles (every entry but
QEMU/Linux and BPF/toolchains/fuzzing/RE): Python, Rust, C/C++, SDL, OpenGL,
SQLite, systemd, Docker/Podman, Ansible, man pages, firmware specs, Windows,
books, ...

The oracles themselves follow the shared interface of oracle_common.py
(PROJECT, SCOPE, version(), tree(), extract(tree), classify(rows, docs),
expected_page(row)) and are run by oracle_run.py. A project shown in several
versions (Python 3.11 ... 3.15, ns-3 3.47/3.48, the man sections, every
book) lists the others in VARIANTS: module-like objects with the same
interface, run by oracle_rest_run.py through oracle_run.run_project, so every
version gets the same checks and its own TSV (<project>-<version>.tsv).
"""
import os
import re
import subprocess
import types

import oracle_common as OC

DATA, FROZEN, FETCH = OC.DATA, OC.FROZEN, OC.FETCH


def tree_at(name, url, tag, patterns):
    """The project's source at `tag` (blobless, sparse, depth 1) under the
    shared oracle checkout dir, as oracle_common.sparse_tree makes it."""
    d = os.path.join(FETCH, "%s-%s" % (name, tag))
    if os.path.isdir(os.path.join(d, ".git")) and not patterns_missing(d, patterns):
        return d
    return OC.sparse_tree(name, url, tag, patterns)


def patterns_missing(d, patterns):
    try:
        have = subprocess.run(["git", "-C", d, "sparse-checkout", "list"], capture_output=True,
                              text=True, timeout=60).stdout.split()
    except Exception:
        return True
    return [p for p in patterns if p not in have]


def git_ref(tree):
    try:
        return subprocess.run(["git", "-C", tree, "describe", "--tags", "--always"],
                              capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def variant(project, scope, version, tree, extract, classify=None, expected_page=None, doc=""):
    """A module-like object oracle_run.run_project accepts."""
    v = types.SimpleNamespace()
    v.PROJECT, v.SCOPE = project, scope
    v.version = version if callable(version) else (lambda: version)
    v.tree = tree if callable(tree) else (lambda: tree)
    v.extract = extract
    v.classify = classify or (lambda rows, docs: [dict(r, cls=r.get("cls", "documented")) for r in rows])
    if expected_page:
        v.expected_page = expected_page
    v.__doc__ = doc
    return v


def passthrough(rows, docs):
    for r in rows:
        r.setdefault("cls", "documented")
        r.setdefault("need", "def")
    return rows


# ── C headers ──────────────────────────────────────────────────────────────

_C_SKIP_CALL = {"if", "while", "for", "switch", "return", "sizeof", "defined", "__attribute__",
                "__declspec", "alignof", "_Alignas", "__typeof__", "typeof", "static_assert",
                "_Static_assert", "SDL_COMPILE_TIME_ASSERT", "SDL_DEPRECATED", "SDL_PRINTF_VARARG_FUNC",
                "SDL_PRINTF_VARARG_FUNCV", "SDL_SCANF_VARARG_FUNC", "SDL_SCANF_VARARG_FUNCV",
                "SDL_WPRINTF_VARARG_FUNC", "SDL_WPRINTF_VARARG_FUNCV", "SDL_ALLOC_SIZE", "SDL_ALLOC_SIZE2",
                "SDL_MALLOC", "SDL_ACQUIRE", "SDL_RELEASE", "SDL_TRY_ACQUIRE", "SDL_ACQUIRE_SHARED",
                "SDL_RELEASE_SHARED", "SDL_TRY_ACQUIRE_SHARED", "SDL_RELEASE_GENERIC", "SDL_IN_BYTECAP",
                "SDL_INOUT_Z_CAP", "SDL_OUT_Z_CAP", "SDL_OUT_CAP", "SDL_OUT_BYTECAP", "SDL_OUT_Z_BYTECAP",
                "SQLITE_DEPRECATED", "SQLITE_EXPERIMENTAL", "__nonnull", "__wur", "__THROW", "__asm__"}


def c_decls(text, doc_rx=r"^/\*\*(?!\*)|^///|CAPI3REF", sticky="blank"):
    """Every public C name a header declares, in order:
    [(name, kind, line, documented)], kind in function / macro / type /
    struct / enum / enumerator / funcptr / var.
    documented = a doc comment (doc_rx on the comment's text) stands before it:
    sticky="blank": the comment documents the declarations up to the next
    blank line (one doc block per function, SDL / doxygen);
    sticky="next-comment": up to the next comment block (sqlite's CAPI3REF
    blocks each cover a group of #defines and functions)."""
    out = []
    lines = text.split("\n")
    doc = False
    in_c = False
    ctext = []
    stmt, stmt_line = [], 0
    depth = 0
    enum_body = None
    i = 0
    pre_cont = False
    for n, raw in enumerate(lines, 1):
        line = raw
        if in_c:
            end = line.find("*/")
            if end < 0:
                ctext.append(line)
                continue
            ctext.append(line[:end])
            in_c = False
            cmt = "\n".join(ctext)
            doc = bool(re.search(doc_rx, cmt, re.M)) or (sticky == "next-comment" and doc and False)
            if sticky == "next-comment" and not re.search(doc_rx, cmt, re.M):
                pass
            line = line[end + 2:]
            if not line.strip():
                continue
        s = line.strip()
        if pre_cont:
            pre_cont = s.endswith("\\")
            continue
        if not s:
            if sticky == "blank" and not stmt:
                doc = False
            continue
        if s.startswith("/*") and not stmt:
            body = s[2:]
            if "*/" in body:
                cmt = body[:body.index("*/")]
                rest = body[body.index("*/") + 2:].strip()
                if re.search(doc_rx, "/*" + cmt, re.M):
                    doc = True
                if not rest:
                    continue
                line, s = rest, rest
                if rest.startswith("#"):
                    m = re.match(r"#\s*define\s+([A-Za-z_]\w*)", rest)
                    if m:
                        out.append((m.group(1), "macro", n, doc))
                    continue
            else:
                in_c = True
                ctext = ["/*" + body]
                continue
        if s.startswith("//"):
            if re.search(doc_rx, s, re.M):
                doc = True
            continue
        trailing_doc = "/**<" in s or "///<" in s
        if s.startswith("#"):
            m = re.match(r"#\s*define\s+([A-Za-z_]\w*)(\()?", s)
            if m and not m.group(1).startswith("_") and not re.search(r"_[hH]_?$", m.group(1)):
                out.append((m.group(1), "macro", n, doc or trailing_doc))
            pre_cont = s.endswith("\\")
            continue
        # strip trailing comments
        code = re.sub(r"/\*.*?\*/", " ", line)
        code = re.sub(r"//.*", "", code)
        if "/*" in code:
            code = code[:code.index("/*")]
            in_c = True
            ctext = [""]
        if not stmt:
            cs = code.strip()
            if not cs or cs.startswith(("extern \"C\"", "}")) or cs in ("{",):
                continue
            stmt_line = n
        stmt.append(code)
        depth += code.count("{") - code.count("}")
        joined = " ".join(stmt)
        if depth <= 0 and (";" in code or (code.strip().endswith("}") and depth == 0 and "=" not in joined)):
            for d in _c_stmt_names(joined):
                out.append((d[0], d[1], stmt_line, doc or trailing_doc))
            stmt = []
            depth = 0
            if sticky == "blank":
                pass
    return out


def _c_stmt_names(st):
    st = re.sub(r"\s+", " ", st).strip()
    if st.startswith("extern \"C\"") or st in ("}", "};"):
        return []
    res = []
    if re.match(r"(typedef\s+)?enum\b", st):
        body = re.search(r"\{(.*)\}", st)
        if body:
            for e in body.group(1).split(","):
                m = re.match(r"\s*([A-Za-z_]\w*)", e)
                if m:
                    res.append((m.group(1), "enumerator"))
        m = re.search(r"\}\s*([A-Za-z_]\w*)\s*;", st)
        if m:
            res.append((m.group(1), "type"))
        m = re.match(r"(?:typedef\s+)?enum\s+([A-Za-z_]\w*)", st)
        if m:
            res.append((m.group(1), "enum"))
        return res
    if re.match(r"(typedef\s+)?(struct|union)\b", st):
        m = re.match(r"(?:typedef\s+)?(?:struct|union)\s+([A-Za-z_]\w*)", st)
        if m:
            res.append((m.group(1), "struct"))
        if st.startswith("typedef"):
            m = re.search(r"\}?\s*\**\s*([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;\s*$", st)
            if m:
                res.append((m.group(1), "type"))
        return res
    if st.startswith("typedef"):
        m = re.search(r"\(\s*(?:\w+\s+)*\*\s*([A-Za-z_]\w*)\s*\)\s*\(", st)
        if m:
            return [(m.group(1), "funcptr")]
        m = re.search(r"([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;\s*$", st)
        return [(m.group(1), "type")] if m else []
    # function: the identifier before the first "(" that is not a macro wrapper
    for m in re.finditer(r"([A-Za-z_]\w*)\s*\(", st):
        nm = m.group(1)
        if nm in _C_SKIP_CALL or nm.isupper() and nm.endswith(("CALL", "API", "DECLSPEC")):
            continue
        pre = st[:m.start()]
        if pre.count("(") != pre.count(")"):
            continue
        if not pre.strip() or pre.strip().endswith(("=", "return")):
            break
        return [(nm, "function")]
    m = re.match(r"(?:extern\s+)?[\w\s\*]+?\b([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;$", st)
    if m and st.startswith("extern"):
        return [(m.group(1), "var")]
    return res




def header_rows(tree, globs, prefix=r".", doc_rx=r"^/\*\*(?!\*)|^///|CAPI3REF", sticky="blank",
                skip=None):
    """Rows for every public name of the headers under `tree` matching
    `globs`: cls documented when a doc comment stands before it."""
    import glob as _g
    rows, seen = [], set()
    for pat in globs:
        for path in sorted(_g.glob(os.path.join(tree, pat), recursive=True)):
            rel = os.path.relpath(path, tree)
            if skip and re.search(skip, rel):
                continue
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for name, kind, line, doc in c_decls(text, doc_rx, sticky):
                if not re.match(prefix, name) or name in seen:
                    continue
                seen.add(name)
                rows.append({"name": name, "kind": "c:" + kind, "where": "%s:%d" % (rel, line),
                             "cls": "documented" if doc else "source-only", "need": "def",
                             "evidence": ("doc comment at %s:%d" % (rel, line)) if doc else ""})
    return rows


def ms_docs_rows(content_root, rel_base=""):
    """Every reference page of a MicrosoftDocs API repo (sdk-api, wdk-ddi):
    its front matter UID ("NF:fileapi.CreateFileW") and the API name its
    title starts with ("CreateFileW function (fileapi.h)")."""
    import glob as _g
    rows = []
    for path in sorted(_g.glob(os.path.join(content_root, "**", "*.md"), recursive=True)):
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                head = fh.read(3000)
        except OSError:
            continue
        m = re.search(r"^UID:\s*(\S+)", head, re.M)
        if not m:
            continue
        uid = m.group(1)
        t = re.search(r"^title:\s*(.+)$", head, re.M)
        title = t.group(1).strip().strip("'\"") if t else ""
        api = title.split(" ")[0] if title else uid.split(".")[-1]
        kind = uid.split(":")[0]
        rel = os.path.relpath(path, content_root)
        rows.append({"name": api, "kind": "uid:" + kind, "where": "%s%s (%s)" % (rel_base, rel, uid),
                     "cls": "documented", "need": "def", "uid": uid, "page": rel,
                     "evidence": uid})
    return rows
