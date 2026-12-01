"""SFML oracle: every public class, struct, enum and public member function
of the SFML headers at 3.1.0 (the version the sfml-dev.org/documentation
pages :Docs froze carry), from include/SFML/**/*.hpp.
documented = a /// Doxygen block stands before it (the API reference is
generated from those); source-only = undocumented (where = header:line).
Classes: their :DocsSymbol sfml row first (api) and their page found by
:DocsGrep; members: looked up through their class (member: any rank),
:DocsSymbol "sf::Class::member" row first (api).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "sfml"
SCOPE = "sfml"
TAG = "3.1.0"
SKIP_CALLS = {"if", "for", "while", "switch", "return", "sizeof", "static_assert", "decltype", "alignas",
              "noexcept", "requires", "assert", "SFML_DEPRECATED"}


def version():
    return TAG


def tree():
    return R.tree_at("sfml", "https://github.com/SFML/SFML", TAG, ["/include/"])


def extract(tree):
    rows, seen = [], set()
    for path in sorted(glob.glob(os.path.join(tree, "include", "SFML", "**", "*.hpp"), recursive=True)):
        rel = os.path.relpath(path, tree)
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        stack = []          # [(kind, name, depth_at_open, access)]
        depth = 0
        doc = False
        pending = None      # (kind, name) waiting for its "{"
        for n, raw in enumerate(lines, 1):
            line = raw.strip()
            if line.startswith("///"):
                if not line.startswith("////////"):
                    doc = True
                continue
            if line.startswith("//") or not line:
                if not line:
                    pass
                continue
            if line.startswith("#"):
                continue
            code = re.sub(r"//.*", "", line)
            m = re.match(r"^namespace\s+([\w:]+)", code)
            if m:
                pending = ("namespace", m.group(1))
            m = re.match(r"^(?:template\s*<.*>\s*)?(class|struct|enum class|enum|union)\s+(?:SFML_\w+_API\s+)?(?:\[\[[^\]]*\]\]\s*)?([A-Za-z_]\w*)\b(?!\s*;)", code)
            if m and not code.endswith(";"):
                kind = m.group(1)
                pending = (kind, m.group(2))
                ns = [s[1] for s in stack]
                if ns and ns[0] == "sf" and all(s[3] != "private" for s in stack if s[0] != "namespace"):
                    full = "::".join(ns + [m.group(2)])
                    if full not in seen:
                        seen.add(full)
                        rows.append({"name": full, "kind": "sfml:" + kind.replace(" ", "-"),
                                     "where": "%s:%d" % (rel, n), "cls": "documented" if doc else "source-only",
                                     "need": "def", "api": doc, "evidence": "/// block" if doc else ""})
                doc = False
            elif stack and stack[-1][0] in ("class", "struct") and stack[-1][3] == "public" and depth == stack[-1][2]:
                m = re.match(r"^(?:\[\[[^\]]*\]\]\s*)*(?:(?:static|virtual|explicit|constexpr|inline|friend|const|SFML_\w+_API)\s+)*"
                             r"(?:[\w:<>,\s\*&]+?\s+[\*&]*)?(~?[A-Za-z_]\w*|operator\s*\S+?)\s*\(", code)
                if m and m.group(1) not in SKIP_CALLS and not code.startswith(("return", "using", "typedef")):
                    full = "::".join([s[1] for s in stack] + [m.group(1).replace(" ", "")])
                    if full.startswith("sf::") and full not in seen:
                        seen.add(full)
                        rows.append({"name": full, "query": full, "kind": "sfml:member", "where": "%s:%d" % (rel, n),
                                     "cls": "documented" if doc else "source-only", "need": "def", "member": True,
                                     "api": doc, "evidence": "/// block" if doc else ""})
                doc = False
            elif not code.startswith(("{", "}")):
                doc = False if code.endswith(";") else doc
            acc = re.match(r"^(public|protected|private)\s*:", code)
            if acc and stack:
                k, nm, dp, _a = stack[-1]
                stack[-1] = (k, nm, dp, acc.group(1))
            for ch in code:
                if ch == "{":
                    depth += 1
                    if pending:
                        k, nm = pending
                        stack.append((k, nm, depth, "private" if k == "class" else "public"))
                        pending = None
                elif ch == "}":
                    if stack and stack[-1][2] == depth:
                        stack.pop()
                    depth -= 1
            if code.endswith(";"):
                pending = None if pending and pending[0] != "namespace" else pending
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
