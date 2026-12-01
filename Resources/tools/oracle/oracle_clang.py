"""Clang oracle (llvmorg-23.1.6, the release :Docs builds): from the source at the tag
  * driver options  clang/include/clang/Options/Options.td: every `def` with a
                    Flag/Joined/Separate/... spelling, plus the f/fno-, m/mno-,
                    g/gno- pairs the Bool*/OptIn*/SimpleMFlag/BooleanFFlag
                    multiclasses generate (`defm`)
  * attributes      clang/include/clang/Basic/Attr.td spellings
  * builtins        clang/include/clang/Basic/Builtins*.td spellings
                    (target builtins skipped)
documented  = options: visible to the clang driver (ClangOption / CLOption,
              the `let Visibility` blocks honoured) and not HelpHidden - the
              ones ClangCommandLineReference is generated from (need=def);
              attributes: the record has a Documentation other than
              Undocumented - AttributeReference is generated from it
              (need=def); builtins: named by clang/docs/*.rst (need=mention)
source-only = cc1/flang-only or hidden options, Undocumented attributes,
              builtins the docs never name
Checked against `:DocsGrep clang` (the clang site at llvmorg-23.1.6).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "clang"
SCOPE = "clang"
TAG = "llvmorg-23.1.6"
PATTERNS = ["/clang/include/clang/Driver/", "/clang/include/clang/Options/", "/clang/include/clang/Basic/Attr.td",
            "/clang/include/clang/Basic/AttrDocs.td", "/clang/include/clang/Basic/Builtins*.td", "/clang/docs/",
            "/lld/ELF/Options.td", "/lld/docs/", "/llvm/lib/Passes/PassRegistry.def", "/llvm/docs/",
            "/lldb/source/Commands/", "/lldb/docs/", "/llvm/include/llvm/Option/OptParser.td"]
DRIVER_VIS = ("ClangOption", "CLOption", "DXCOption")
MULTI = {"BoolFOption": ("f", "fno-"), "BooleanFFlag": ("f", "fno-"), "OptInCC1FFlag": ("f", "fno-"),
         "OptOutCC1FFlag": ("f", "fno-"), "OptInFC1FFlag": ("f", "fno-"), "OptOutFC1FFlag": ("f", "fno-"),
         "BoolGOption": ("g", "gno-"), "BoolMOption": ("m", "mno-"), "SimpleMFlag": ("m", "mno-"),
         "BoolWOption": ("W", "Wno-")}


def version():
    return TAG


def tree():
    return U.src_tree("llvm", "https://github.com/llvm/llvm-project", TAG, PATTERNS)


def _records(text):
    """Top-level statements of a .td file with the active `let` context:
    [(stmt, lets, line)]."""
    out = []
    lets = []
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    text = re.sub(r"\[\{.*?\}\]", lambda m: '""' + "\n" * m.group(0).count("\n"), text, flags=re.S)

    def nocomment(line):
        k = 0
        while True:
            k = line.find("//", k)
            if k < 0:
                return line
            if line[:k].count('"') % 2 == 0:
                return line[:k]
            k += 2
    text = "\n".join(nocomment(l) for l in text.split("\n"))
    i, n = 0, len(text)
    stmt_start = 0
    depth = 0
    buf = []
    line = 1
    while i < n:
        c = text[i]
        if c == '"':
            k = i + 1
            while k < n and text[k] != '"':
                k += 2 if text[k] == "\\" else 1
            buf.append(text[i:k + 1])
            i = k + 1
            continue
        if c == "\n":
            line += 1
        buf.append(c)
        if c in "<[(":
            depth += 1
        elif c in ">])":
            depth -= 1 if depth > 0 else 0
        elif c == "{" and depth == 0:
            s = "".join(buf).strip()
            if s.startswith("let ") and s.rstrip("{").strip().endswith("in"):
                lets.append(s[4:-1].strip()[:-2].strip())
                buf = []
                i += 1
                continue
            # a record body: read to the matching }
            k, d2 = i + 1, 1
            while k < n and d2:
                if text[k] == "{":
                    d2 += 1
                elif text[k] == "}":
                    d2 -= 1
                k += 1
            buf.append(text[i + 1:k])
            out.append(("".join(buf).strip(), list(lets), line))
            line += text[i + 1:k].count("\n")
            buf = []
            i = k
            continue
        elif c == "}" and depth == 0:
            if lets:
                lets.pop()
            buf = []
        elif c == ";" and depth == 0:
            s = "".join(buf).strip()
            if s.startswith("let ") and " in " in s and not s.endswith("}"):
                pass
            out.append((s, list(lets), line))
            buf = []
        i += 1
    return out


def _vis(stmt, lets):
    m = re.search(r"Visibility<\[([^\]]*)\]>", stmt)
    if m:
        return m.group(1)
    for l in reversed(lets):
        m = re.search(r"Visibility\s*=\s*\[([^\]]*)\]", l)
        if m:
            return m.group(1)
    return "ClangOption"


def _hidden(stmt, lets):
    if "HelpHidden" in stmt:
        return True
    return any(re.search(r"Flags\s*=\s*\[[^\]]*HelpHidden", l) for l in lets)


def extract(tree):
    rows, seen = [], set()
    od = os.path.join(tree, "clang", "include", "clang", "Options", "Options.td")
    if not os.path.exists(od):
        od = os.path.join(tree, "clang", "include", "clang", "Driver", "Options.td")
    rel = os.path.relpath(od, tree)
    for stmt, lets, line in _records(open(od, errors="replace").read()):
        m = re.match(r"(?:let [^;{]*?in\s+)?def\s+(\w+)\s*:\s*(Flag|Joined|Separate|JoinedOrSeparate|CommaJoined|"
                     r"JoinedAndSeparate|MultiArg|KeyPathAndMacro)\w*\s*<\s*\[([^\]]*)\]\s*,\s*\"([^\"]+)\"", stmt, re.S)
        if m:
            prefixes = re.findall(r'"([^"]+)"', m.group(3))
            pre = "-" if "-" in prefixes else (prefixes[0] if prefixes else "-")
            nm = pre + m.group(4)
            vis = _vis(stmt, lets)
            driver = any(v in vis for v in DRIVER_VIS)
            if nm not in seen:
                seen.add(nm)
                rows.append({"name": nm, "kind": "option", "where": "%s:%d" % (rel, line),
                             "visible": driver and not _hidden(stmt, lets)})
            continue
        m = re.match(r"defm\s+(\w+)\s*:\s*(\w+)\s*<\s*\"([^\"]+)\"", stmt)
        if m and m.group(2) in MULTI:
            pos, neg = MULTI[m.group(2)]
            hidden = _hidden(stmt, lets)
            for p in (pos, neg):
                nm = "-" + p + m.group(3)
                if nm not in seen:
                    seen.add(nm)
                    rows.append({"name": nm, "kind": "option", "where": "%s:%d" % (rel, line),
                                 "visible": not hidden})
    at = os.path.join(tree, "clang", "include", "clang", "Basic", "Attr.td")
    for stmt, lets, line in _records(open(at, errors="replace").read()):
        m = re.match(r"def\s+(\w+)\s*:\s*(\w*Attr)\b", stmt)
        if not m:
            continue
        sp = re.search(r"let Spellings\s*=\s*\[(.*?)\];", stmt, re.S)
        if not sp:
            continue
        doc = re.search(r"let Documentation\s*=\s*\[(.*?)\]", stmt, re.S)
        documented = bool(doc) and "Undocumented" not in doc.group(1)
        for s in re.findall(r'"([A-Za-z_]\w*)"', sp.group(1)):
            if s in ("gnu", "clang", "msvc", "omp", "riscv", "_Clang") or s in seen:
                continue
            seen.add(s)
            rows.append({"name": s, "kind": "attribute", "where": "clang/include/clang/Basic/Attr.td:%d (%s)" % (line, m.group(1)),
                         "visible": documented})
    for bf in sorted(glob.glob(os.path.join(tree, "clang", "include", "clang", "Basic", "Builtins*.td"))):
        base = os.path.basename(bf)
        if base not in ("Builtins.td", "BuiltinsBase.td"):
            continue
        for m in re.finditer(r'let Spellings\s*=\s*\[([^\]]*)\]', open(bf, errors="replace").read()):
            for s in re.findall(r'"(\w+)"', m.group(1)):
                if s not in seen:
                    seen.add(s)
                    rows.append({"name": s, "kind": "builtin", "where": "clang/include/clang/Basic/" + base})
    return rows


def classify(rows, docs):
    words = U.doc_words([os.path.join(docs.tree, "clang", "docs")], (".rst", ".md", ".txt"))
    for r in rows:
        if r["kind"] in ("option", "attribute"):
            if r.get("visible"):
                r.update({"cls": "documented", "need": "def",
                          "evidence": "ClangCommandLineReference" if r["kind"] == "option" else "AttrDocs.td"})
            else:
                r["cls"] = "source-only"
        else:
            if r["name"] in words:
                r.update({"cls": "documented", "need": "mention", "evidence": "clang/docs/*.rst"})
            else:
                r["cls"] = "source-only"
    return rows


def expected_page(row):
    return {"option": r"ClangCommandLineReference", "attribute": r"AttributeReference"}.get(row["kind"])
