"""Leftover detectors for RST converted to Markdown: what a Sphinx source
looks like when a converter did not understand it. Shared by
test_rst_fallback.py and the whole-tree sweep.

Every pattern looks only at prose: fenced code and inline code spans are
skipped (a page about reStructuredText quotes directives in code)."""
import re

_FENCE = re.compile(r"^[ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d+[.)])[ \t]+)?(`{3,}|~{3,})")
_CODESPAN = re.compile(r"(`+)(?:(?!\1).)+?\1(?!`)|(?<![\\$])\$(?!\s)[^$\n]+?(?<!\s)\$(?!\d)")

PATTERNS = {
    # a directive line pandoc printed as text
    "directive": re.compile(r"^[ \t]*(?:>[ \t]*)*\.\. [A-Za-z][\w:-]*::"),
    # a role pandoc printed as text
    "role": re.compile(r":[a-z][a-z:]*:`"),
    # a bare version line: what `.. versionadded:: 3.3` becomes in pandoc
    "bare_version": re.compile(r"^[ \t]*(?:>[ \t]*)*v?\d+\.\d+(?:\.\d+)*[ \t]*$"),
    # an unresolved substitution reference
    # (a |name| nothing defines stays as the author wrote it, as Sphinx
    # prints it; only pandoc's failed-substitution link counts)
    "subst": re.compile(r"##SUBST##|\[\\\|[^|\]]+\\\|\]\("),
    # pandoc's placeholder for a table it could not write
    "table_placeholder": re.compile(r"^\s*(?:>\s*)*\[TABLE\]\s*$"),
    # a file-wide field printed as text
    "file_field": re.compile(r"^(?:orphan|:orphan:|tocdepth|:tocdepth:.*|nosearch)\s*$"),
}
# a role's target syntax left in a code span: `~mod.name`, `!name`
ROLE_PREFIX = re.compile(r"`[~!][A-Za-z_][\w.]*(?:\(\))?`")


def prose_lines(md):
    fence = None
    for line in md.split("\n"):
        m = _FENCE.match(line)
        if m:
            tok = m.group(1)
            if fence is None:
                fence = tok
                continue
            if tok[0] == fence[0] and len(tok) >= len(fence) and not line.strip(" \t>`~-*+0123456789.)"):
                fence = None
                continue
        if fence is None:
            yield line


def count(md):
    c = dict.fromkeys(list(PATTERNS) + ["role_prefix"], 0)
    for line in prose_lines(md):
        c["role_prefix"] += len(ROLE_PREFIX.findall(line))
        bare = _CODESPAN.sub("", line)
        is_table = bare.lstrip(" >").startswith("|")
        for k, rx in PATTERNS.items():
            c[k] += len(rx.findall(bare)) if k in ("role", "subst") else bool(rx.search(bare))
    return c


def hits(md, kinds=None):
    """[(kind, line)] for every leftover, for test messages."""
    out = []
    for line in prose_lines(md):
        bare = _CODESPAN.sub("", line)
        is_table = bare.lstrip(" >").startswith("|")
        if (kinds is None or "role_prefix" in kinds) and ROLE_PREFIX.search(line):
            out.append(("role_prefix", line))
        for k, rx in PATTERNS.items():
            if kinds is not None and k not in kinds:
                continue
            if rx.search(bare):
                out.append((k, line))
    return out
