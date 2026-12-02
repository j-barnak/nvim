#!/usr/bin/env python3
"""Count what is still wrong with the text of the :Docs library. Read-only.

    docs_lint.py [--set NAME] [--site DIR] [--no-sites] [--json FILE] [--worst N] [--jobs N]

One row per doc set: every Resources/docs/<set> that has an index (*.tsv, the
pages being Resources/docs/.webcache/<sha256(url)>.txt, the URL also tried
with its #fragment removed), every chapter book books/<module>/<slug> and
rust/<book> (real files), and one "(link-only webcache pages)" row for the
cache files no index cites (reached only by following a link from another
page). A page cited by two indexes is counted in both rows and once in the
total. Then one row per built site version: every *.md under
~/.local/share/nvim/docs/<name>/<version>/site (row "site <name>/<version>").
--site DIR lints that one directory (a site, or any tree of *.md) and nothing
else; --no-sites leaves the built sites out.

The viewer shows these files as text in a markdown buffer, so everything
counted here is something the reader sees or a search trips over: pandoc's
backslash escapes, hover-text link titles, entities, raw HTML, Sphinx and
rustdoc residue, code the highlighter cannot recognise. Every category is
counted OUTSIDE fenced code, indented code and inline code spans (a `\\n` in a
listing is not an escape, `<div>` in backticks is not raw HTML); the line
classifier and the code-span scanner are mdnorm.py's, so the two tools agree
on what is code. The exceptions are the categories that are ABOUT code: a
fence with no language, an indented block, and the informational count of
`!name` / `~mod.name` code spans. The latter is what a Sphinx role leaves
behind when only its `:role:` prefix was stripped, but it is also how WinDbg
commands (`!pte`), Rust negative bounds (`!Unpin`) and C++ (`!s.fail()`) are
written, so it is reported and deliberately neither scored nor required to be
zero.

Pages that are not markdown at all (pdftotext output: a PDF or .txt source
URL, a form feed, a *.txt chapter of a PDF book) are only checked for the
file-level categories; their layout indentation is not 4000 code blocks.

Exit status is 1 when any category in MUST_BE_ZERO is non-zero: those are the
ones mdnorm.py and webextract.py are supposed to have eliminated, so a
regression there is a bug and not a backlog.
"""
import argparse
import collections
import concurrent.futures
import hashlib
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mdnorm  # noqa: E402  (classify, code_spans, strip_titles: one definition of "code")

# NVIM_DOCS_FROZEN / NVIM_DOCS_DATA (when set) lint another library: the update
# pipeline's staged copies and its tests.
ROOT = os.path.abspath(os.path.expanduser(os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(HERE, "..", "docs")))
CACHE = os.path.join(ROOT, ".webcache")
# the built sites: <name>/<version>/site, as docsbuild.build_site writes them
SITES = os.path.abspath(os.path.expanduser(os.environ.get("NVIM_DOCS_DATA") or os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nvim", "docs")))

# A non-zero count in any of these fails the run.
MUST_BE_ZERO = [
    "link_title",        # [text](dest "title")
    "bracket_link",      # [\[source\]](url)
    "lone_nbsp",         # a paragraph that is only &nbsp;
    "chrome",            # rustdoc "Copy item path" / "Expand description"
    "zero_width",        # U+200B U+200C U+200D U+2060 U+FEFF U+00AD
    "nul",               # NUL bytes
    "rst_role",          # :func:`x` and the rest of Sphinx's roles
    "sig_not_heading",   # a Sphinx signature left as an emphasised paragraph
    "bare_version",      # "3.3" alone on a line, then text (versionchanged)
    "unneeded_escape",   # a backslash the reader would see that markdown does not need (ruling 13)
]

# Every category, in display order: (key, column header, what it is).
CATEGORIES = [
    ("escape", "esc", "backslash escapes of pandoc's set (also broken down by character)"),
    ("unneeded_escape", "esc!", "escapes markdown does not need or identifier tokens left escaped (md_unescape's safe rules, ruling 13)"),
    ("link_title", "title", "link or image titles"),
    ("bracket_link", "[src]", "links whose text is an escaped [word]"),
    ("permalink", "perma", "[¶](...) / [#](...) heading permalinks"),
    ("entity", "ent", "&nbsp; &lt; &gt; &amp; left as entities"),
    ("lone_nbsp", "nbsp¶", "paragraphs that are only &nbsp;"),
    ("raw_html", "html", "<div <span <a href <table <br <img"),
    ("pandoc_attr", "attr", "{.class} {#id} and ::: fenced divs"),
    ("rst_role", "role", ":role:`x` with one of Sphinx's role names"),
    ("rst_other", "rst", ".. directive:: and |substitution|"),
    ("bang_code", "`!x`", "`!name` / `~mod.name` code spans (may be a role's leftover; may be WinDbg's `!pte`)"),
    ("bare_version", "ver", "a version number alone on a line, then text"),
    ("sig_not_heading", "sig", "Sphinx signatures that are not headings"),
    ("chrome", "chrome", "rustdoc/site chrome"),
    ("zero_width", "zw", "zero-width characters and soft hyphens"),
    ("nul", "nul", "NUL bytes"),
    ("non_utf8", "!utf8", "files that are not UTF-8"),
    ("indented_code", "icode", "indented code blocks"),
    ("fence_nolang", "nolang", "fenced blocks with no language"),
    ("long_table_row", "row>200", "pipe-table rows longer than 200 characters"),
    ("data_image", "data:", "images embedded as data: URIs, ](data:"),
    ("ws_line", "wsline", "lines of nothing but whitespace"),
    ("blank_run", "2blank", "more than one blank line in a row"),
    ("trailing_ws", "trail", "trailing whitespace that is not a two-space hard break"),
    ("heading_space", "#__", "headings with two or more spaces after the #"),
    ("sup_residue", "^(", "pandoc's ^(superscript) residue"),
    ("liquid", "{%", "{% liquid %} / Jinja template tags"),
    ("mustache", "{{#", "Mustache/Handlebars section tags {{#x}} {{/x}}"),
    ("raw_block_html", "<details", "raw <details> <summary> <figure> <figcaption>"),
    ("code_link", "`[]()`", "a markdown link written inside a code span"),
    ("ligature", "ligat", "typographic ligatures U+FB00-FB06"),
    ("missing_image", "img", "images whose local file is missing"),
    ("small_file", "<200b", "files under 200 bytes"),
    ("empty_file", "empty", "empty files"),
    ("no_cached_page", "norow", "index rows with no cached page"),
]
KEYS = [c[0] for c in CATEGORIES]

try:
    import md_unescape as _UNESC
except ImportError:          # (the category then reads 0)
    _UNESC = None
# Informational: reported, not part of the score.
UNSCORED = {"bang_code"}

ESC_RE = re.compile(r"\\(.)")
PERMALINK_RE = re.compile(r"\[[¶#]\]\(")
ENTITY_RE = re.compile(r"&(nbsp|lt|gt|amp);")
HTML_RE = re.compile(r"(?<!\\)<(?:(?:div|span|table|br|img)\b|a\s+href)", re.I)
# not a Go template's {{.Name}}, not a shell ${#var}
ATTR_RE = re.compile(r"(?<![\w\\${])\{[.#][A-Za-z][\w-]*(?:[ \t][^{}\n]*)?\}(?!\})")
# The roles Sphinx and its Python/C/C++ domains define; a made-up `:x:` is not one.
ROLE_RE = re.compile(
    r"(?<![\w:`]):(?:(?:py|c|cpp|js|rst|std):)?(?:func|meth|class|mod|attr|data|exc|obj|const|ref|doc|term|envvar"
    r"|option|file|kbd|samp|command|program|pep|rfc|any|type|member|macro|struct|enum|enumerator|var|param"
    r"|numref|download|guilabel|menuselection|abbr|math|sub|sup|code|token|keyword|dfn|manpage|mimetype"
    r"|makevar|regexp|eq|expr|texpr|concept|namespace|union|typedef|property|method|function|module"
    r"|exception|attribute|envvar|cmdoption|label|py):`")
DIRECTIVE_RE = re.compile(r"^[ \t>]*\.\. [A-Za-z][\w:-]*::(?:[ \t]|$)")
# |version|, |release|_ : lower-case and at least three letters, which |x| and
# |A| (absolute value, cardinality) are not
SUBST_RE = re.compile(r"(?<![\w|\\)(])\\?\|[a-z][a-z0-9_-]{2,30}\\?\|_{0,2}(?![\w|(])")
TILDE_CODE_RE = re.compile(r"~[A-Za-z_]\w*(?:\.\w+)+(?:\(\))?")
BANG_DOTTED_RE = re.compile(r"![A-Za-z_]\w*(?:\.\w+)+(?:\(\))?")
BANG_RE = re.compile(r"![A-Za-z_]\w*")
VERSION_RE = re.compile(r"[ \t>]*([1-9])\.\d{1,2}(\.\d{1,3})?")
# A version note's text is a whole sentence on its line (--wrap=none). A
# section title ("5.1" then "Front-End", "What are capabilities?"), a line of
# a PDF's text wrapped mid-sentence, or a table of contents' dot leaders is
# not; nor is a decimal ("0.4", "36.94": the major version is one digit, 1-9).
SENTENCE_END_RE = re.compile(r"[.:][*_)]{0,2}$")
SIG_PREFIX_RE = re.compile(r"\*(?:class|static|property|classmethod|exception|async) \*")
# name(args) [→ type] [[source](url)] and then the two spaces of a hard break.
# The name may be escaped (`\\_\\_init\\_\\_(`) or, after mdnorm.py, a code span
# with or without its argument list (`` `__init__`(*x*) ``, `` `__init__()` ``).
SIG_BREAK_RE = re.compile(
    r"(?:[a-z]+ )?`?[A-Za-z_\\][\w.\\]*`?\(.*\)`?(?:[ \t]*(?:→|-\\?>)[ \t].*?)?(?:\[(?:\\\[)?source(?:\\\])?\]\([^)]*\))?  ")
# A definition-list term that is one code span holding a whole call with its
# arguments, then a hard break: javascript.info's `str.slice(start [, end])`.
# A Sphinx signature never puts its arguments inside the name's code span.
DL_TERM_RE = re.compile(r"`[^`]*\([^`)]*[^`)\s][^`]*\)[^`]*`  ")
# A frozen page's picture (webextract clean opt media=SET) is written as
# "media/<content hash>.<ext>": the viewer resolves it against the set's own
# directory (Resources/docs/<set>/media/), not the page's (.webcache/). During
# an update the pictures wait in the staging pool (DOCS_MEDIA_ROOT, set by
# docsbuild) until the set is promoted. Names are content hashes, so a name
# found under any set's media/ is the picture.
_MEDIA_NAMES = None


def media_file_exists(local):
    global _MEDIA_NAMES
    if not local.startswith("media/") or "/" in local[6:]:
        return False
    if _MEDIA_NAMES is None or local[6:] not in _MEDIA_NAMES:
        # (rescanned on a miss: an update adds pictures while it runs)
        names = set()
        for root in (ROOT, os.environ.get("DOCS_MEDIA_ROOT")):
            if root and os.path.isdir(root):
                for d in os.listdir(root):
                    m = os.path.join(root, d, "media")
                    if os.path.isdir(m):
                        names.update(os.listdir(m))
        _MEDIA_NAMES = names
    return local[6:] in _MEDIA_NAMES


IMAGE_RE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
DATA_IMAGE_RE = re.compile(r"\]\(\s*<?data:")
HEADING_SPACE_RE = re.compile(r"#{1,6}(?:[ \t]{2,}|\t)\S")
# Only the superscripts that should have been plain text (ruling 1):
# ordinals and trade marks. A superscript that carries meaning (an exponent,
# `2^(MANTISSA_DIGITS − 1)` on the f32 page) is how pandoc writes one in GFM
# and stays.
SUP_RE = re.compile(r"\^\((?:st|nd|rd|th|®|™|TM|SM|©)\)")
INLINE_MATH_RE = re.compile(r"\$\$.*?\$\$|\$[^$\s](?:[^$]*?[^$\s])?\$")
LIQUID_RE = re.compile(r"\{%-?[ \t]*[A-Za-z]\w*\b[^\n]*?%\}")
MUSTACHE_RE = re.compile(r"\{\{[#/^][ \t]*[A-Za-z_][\w.-]*[^{}\n]*\}\}")
RAW_BLOCK_RE = re.compile(r"(?<!\\)</?(?:details|summary|figure|figcaption)\b", re.I)
# a link in markdown syntax inside a code span: the reader sees the brackets
# and the URL. Not `a[i](x)`, `v[0](1)`: the destination must look like one.
CODE_LINK_RE = re.compile(r"\[[^\]\n]+\]\((?:[a-z][a-z0-9+.-]*://|#|\.{0,2}/|mailto:)[^)\s]*\)"
                          r"|\[[^\]\n]+\]\([^)\s]+\.(?:md|html?)(?:#[^)\s]*)?\)")
LIGATURES = "\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06"
LIGATURE_RE = re.compile("[" + LIGATURES + "]")
CHROME_RE = re.compile(r"Copy item path")
MASK = "\x01"


def _strip_code_spans(line):
    return re.sub(r"(`+)(?:(?!\1).)+\1", "", line)


def sha(u):
    return hashlib.sha256(u.encode("utf-8")).hexdigest()


def lint_text(text, path):
    """-> (counts, escapes by character, {category: first line numbers})."""
    counts, esc, where = collections.Counter(), collections.Counter(), {}

    def hit(key, lineno, n=1):
        counts[key] += n
        w = where.setdefault(key, [])
        if len(w) < 5:
            w.append(lineno)

    lines = text.split("\n")
    cls = mdnorm.classify(lines)
    # unneeded_escape agrees with the pandoc check: a file with a candidate
    # line goes through md_unescape itself, and every backslash it takes off
    # a line is counted there (the cheap pre-check keeps a clean file free
    # of pandoc calls)
    unneeded = None
    if _UNESC is not None and "\\" in text and any(
            c not in "fci" and "\\" in ln and not _UNESC._code_like(ln) and
            _UNESC._edit_line(ln, aggressive=True) != ln
            for ln, c in zip(lines, cls)):
        try:
            new, k = _UNESC.unescape(text)
        except Exception:
            new, k = text, 0
        if k:
            nl = new.split("\n")
            if len(nl) == len(lines):
                unneeded = [max(0, a.count("\\") - b.count("\\")) for a, b in zip(lines, nl)]
    notprose = [c != "p" for c in cls]
    n = len(lines)
    opening = True
    prev_i = False
    for i, (line, c) in enumerate(zip(lines, cls)):
        no = i + 1
        if c == "f":
            if opening and not line.strip(" \t>").lstrip("-*+0123456789.) ").strip("`~ \t"):
                hit("fence_nolang", no)
            opening = not opening
            prev_i = False
            continue
        if c == "c":
            opening = False          # inside: the next fence line closes
            continue
        opening = True
        if c == "i":
            if not prev_i:
                hit("indented_code", no)
            prev_i = True
            continue
        if LIGATURE_RE.search(line):
            # In code a ligature is a character the author wrote on purpose
            # (rustdoc's char page quotes U+FB05); only prose ones are damage.
            k = len(LIGATURE_RE.findall(_strip_code_spans(line)))
            if k:
                hit("ligature", no, k)
        if c == "b":
            if line and not line.strip(" \t"):
                hit("ws_line", no)
            elif line != line.rstrip(" \t"):
                hit("trailing_ws", no)          # a blank `> ` line
            # one hit per run of blank lines; not inside an indented block,
            # whose blank lines are the code's own
            if i > 0 and cls[i - 1] == "b" and (i < 2 or cls[i - 2] != "b") and not prev_i:
                k = i + 1
                while k < n and cls[k] == "b":
                    k += 1
                if k >= n or cls[k] != "i":
                    hit("blank_run", no)
            continue
        prev_i = False
        if line != line.rstrip(" \t"):
            # a hard break is exactly two spaces after text, with more of the
            # paragraph on the next line
            hard = line.endswith("  ") and not line.endswith("   ") and line[-3:-2] not in (" ", "\t", "") \
                and i + 1 < n and cls[i + 1] == "p"
            if not hard:
                hit("trailing_ws", no)
        spans = mdnorm.code_spans(line)
        if spans:
            # blank the code spans out, keeping every other offset where it was
            parts, last = [], 0
            for s, e in spans:
                parts.append(line[last:s])
                parts.append(MASK * (e - s))
                last = e
                body = line[s:e].strip("`").strip()
                if "](" in body and CODE_LINK_RE.search(body):
                    hit("code_link", no)
                if body[:1] in "~!" and (TILDE_CODE_RE.fullmatch(body) or BANG_RE.fullmatch(body)
                                         or BANG_DOTTED_RE.fullmatch(body)):
                    hit("bang_code", no)
            parts.append(line[last:])
            prose = "".join(parts)
        else:
            prose = line
        if unneeded is not None and unneeded[i]:
            hit("unneeded_escape", no, unneeded[i])
        if "\\" in prose:
            for m in ESC_RE.finditer(prose):
                ch = m.group(1)
                if ch in mdnorm.ESC_SET:
                    esc[ch] += 1
                    hit("escape", no)
        if "](" in prose:
            t = mdnorm.strip_titles(line, spans)[1]
            ot = mdnorm.open_title(line, spans)
            if ot and mdnorm.close_title(lines, i + 1, ot[1], notprose):
                t += 1               # a title that runs on over the next lines
            if t:
                hit("link_title", no, t)
            k = len(mdnorm.BRACKET_LINK_RE.findall(prose))
            if k:
                hit("bracket_link", no, k)
            k = len(PERMALINK_RE.findall(prose))
            if k:
                hit("permalink", no, k)
            k = len(DATA_IMAGE_RE.findall(prose))
            if k:
                hit("data_image", no, k)
            for m in IMAGE_RE.finditer(prose):
                src = m.group(1)
                if re.match(r"(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#)", src):
                    continue
                local = urllib.parse.unquote(src.split("#", 1)[0].split("?", 1)[0])
                if local and not os.path.exists(os.path.join(os.path.dirname(path), local)) and \
                        not media_file_exists(local):
                    hit("missing_image", no)
        if "&" in prose:
            k = len(ENTITY_RE.findall(prose))
            if k:
                hit("entity", no, k)
            if line.strip(" \t>") == "&nbsp;":
                hit("lone_nbsp", no)
        if "<" in prose:
            k = len(HTML_RE.findall(prose))
            if k:
                hit("raw_html", no, k)
            k = len(RAW_BLOCK_RE.findall(prose))
            if k:
                hit("raw_block_html", no, k)
        if "{" in prose:
            k = len(ATTR_RE.findall(prose))
            if k:
                hit("pandoc_attr", no, k)
            if "{%" in prose:
                k = len(LIQUID_RE.findall(prose))
                if k:
                    hit("liquid", no, k)
            if "{{" in prose:
                k = len(MUSTACHE_RE.findall(prose))
                if k:
                    hit("mustache", no, k)
        if "^(" in prose:
            k = len(SUP_RE.findall(INLINE_MATH_RE.sub(lambda m: MASK * len(m.group(0)), prose)))
            if k:
                hit("sup_residue", no, k)
        body = prose.lstrip(" \t>")
        if body.startswith("#") and HEADING_SPACE_RE.match(body):
            hit("heading_space", no)
        if body.startswith(":::"):
            hit("pandoc_attr", no)
        if ":`" in line:
            # the role is prose, its argument the code span that follows it
            k = len(ROLE_RE.findall(line))
            if k:
                hit("rst_role", no, k)
        if body.startswith(".. ") and DIRECTIVE_RE.match(prose):
            hit("rst_other", no)
        table = body.startswith("|")
        if "|" in prose and not table:
            k = len(SUBST_RE.findall(prose))
            if k:
                hit("rst_other", no, k)
        if table and len(line) > 200:
            hit("long_table_row", no)
        if body[:1].isdigit():
            m = VERSION_RE.fullmatch(line)
            if m:
                k = i + 1
                while k < n and cls[k] == "b":
                    k += 1
                nxt = lines[k].lstrip(" \t>").rstrip() if k < n and cls[k] == "p" else ""
                # 1.x.y (rustdoc's "since") always; anything else only before
                # a sentence, where a section number stands before a title
                if nxt[:1].isalpha() and ". . ." not in nxt and \
                        ((m.group(2) and m.group(1) == "1") or SENTENCE_END_RE.search(nxt)):
                    hit("bare_version", no)
        if body.startswith("*") and SIG_PREFIX_RE.match(body):
            hit("sig_not_heading", no)
        elif line.endswith("  ") and "(" in line:
            # on the line itself, not the masked prose: the name is often code
            sig = line.lstrip(" \t>")
            if SIG_BREAK_RE.fullmatch(sig) and not DL_TERM_RE.fullmatch(sig):
                hit("sig_not_heading", no)
        if "Copy item path" in prose and body.startswith("#"):
            hit("chrome", no)
        elif line == "Expand description":
            hit("chrome", no)
        if mdnorm.ZW_RE.search(prose):
            k = sum(1 for ch in prose if ch in mdnorm.ZW_CHARS and ch != "\x00")
            if k:
                hit("zero_width", no, k)
            k = prose.count("\x00")
            if k:
                hit("nul", no, k)
    return counts, esc, where


def lint_file(args):
    path, plain = args
    counts, esc, where = collections.Counter(), collections.Counter(), {}
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return path, 0, counts, esc, where
    size = len(raw)
    if size == 0:
        counts["empty_file"] = 1
    elif size < 200:
        counts["small_file"] = 1
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        counts["non_utf8"] = 1
        return path, size, counts, esc, where
    if plain or "\f" in text:
        for no, line in enumerate(text.split("\n"), 1):
            if LIGATURE_RE.search(line):
                counts["ligature"] += len(LIGATURE_RE.findall(line))
                where.setdefault("ligature", []).append(no)
            if mdnorm.ZW_RE.search(line):
                k = sum(1 for ch in line if ch in mdnorm.ZW_CHARS and ch != "\x00")
                z = line.count("\x00")
                for key, v in (("zero_width", k), ("nul", z)):
                    if v:
                        counts[key] += v
                        where.setdefault(key, []).append(no)
        return path, size, counts, esc, where
    c, esc, w = lint_text(text, path)
    counts.update(c)
    where.update(w)
    return path, size, counts, esc, where


def md_tree(top):
    """Every *.md under top, sorted (a built site holds nothing else to read)."""
    out = []
    for root, dirs, names in os.walk(top):
        dirs.sort()
        out += [os.path.join(root, f) for f in sorted(names) if f.endswith((".md", ".markdown"))]
    return out


def discover_sites():
    """{"site <name>/<version>": [paths]}, one row per built site version."""
    sets = collections.OrderedDict()
    if not os.path.isdir(SITES):
        return sets
    for name in sorted(os.listdir(SITES)):
        top = os.path.join(SITES, name)
        if not os.path.isdir(top):
            continue
        for ver in sorted(os.listdir(top)):
            site = os.path.join(top, ver, "site")
            if os.path.isdir(site):
                sets["site %s/%s" % (name, ver)] = md_tree(site)
    return sets


def discover():
    """-> (sets {name: [paths]}, missing {name: rows with no cached page},
    plain: set of paths that are not markdown)."""
    sets, missing, plain = collections.OrderedDict(), collections.Counter(), set()
    cited = set()
    plain_hashes = mdnorm.plain_text_hashes(CACHE)
    cache = set(f[:-4] for f in os.listdir(CACHE) if f.endswith(".txt")) if os.path.isdir(CACHE) else set()

    def local_files(top):
        out = []
        for root, dirs, names in os.walk(top):
            dirs.sort()
            for name in sorted(names):
                if name.endswith((".md", ".markdown", ".txt")):
                    p = os.path.join(root, name)
                    out.append(p)
                    if name.endswith(".txt"):
                        plain.add(p)
        return out

    for d in sorted(os.listdir(ROOT)):
        top = os.path.join(ROOT, d)
        if not os.path.isdir(top) or d.startswith("."):
            continue
        if d in ("books", "rust"):
            for sub in sorted(os.listdir(top)):
                p = os.path.join(top, sub)
                if not os.path.isdir(p):
                    continue
                if d == "rust":
                    sets["rust/" + sub] = local_files(p)
                else:
                    for slug in sorted(os.listdir(p)):
                        q = os.path.join(p, slug)
                        if os.path.isdir(q):
                            sets["books/%s/%s" % (sub, slug)] = local_files(q)
            continue
        tsvs = sorted(f for f in os.listdir(top) if f.endswith(".tsv"))
        files, seen = [], set()
        for tsv in tsvs:
            with open(os.path.join(top, tsv), encoding="utf-8", errors="replace") as fh:
                for row in fh:
                    cols = row.rstrip("\n").split("\t")
                    if len(cols) < 2 or not cols[-1].startswith("http"):
                        continue          # a one-column row is a header
                    url = cols[-1]
                    for h in (sha(url), sha(url.split("#", 1)[0])):
                        if h in cache:
                            cited.add(h)
                            if h not in seen:
                                seen.add(h)
                                files.append(os.path.join(CACHE, h + ".txt"))
                            break
                    else:
                        missing[d] += 1
        files += local_files(top)
        if tsvs or files:
            sets[d] = files
    sets["(link-only webcache pages)"] = [os.path.join(CACHE, h + ".txt") for h in sorted(cache - cited)]
    for h in plain_hashes:
        plain.add(os.path.join(CACHE, h + ".txt"))
    return sets, missing, plain


def score_of(counts):
    return sum(v for k, v in counts.items() if k not in UNSCORED)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", metavar="NAME", help="only this doc set (a built site: 'site linux/v7.2')")
    ap.add_argument("--site", metavar="DIR", help="only the *.md tree under DIR (a built site)")
    ap.add_argument("--no-sites", action="store_true", help="leave out the built sites")
    ap.add_argument("--json", metavar="FILE", help="write every count as JSON")
    ap.add_argument("--worst", type=int, metavar="N", default=0,
                    help="list the N worst files of each set, with line numbers")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    a = ap.parse_args()
    if a.site:
        if not os.path.isdir(a.site):
            sys.exit("not a directory: %s" % a.site)
        top = os.path.abspath(a.site)
        name = top
        if top.startswith(SITES + os.sep):
            name = "site " + re.sub(r"/site$", "", os.path.relpath(top, SITES))
        sets, missing, plain = {name: md_tree(top)}, collections.Counter(), set()
    else:
        sets, missing, plain = discover()
        if not a.no_sites:
            sets.update(discover_sites())
    if a.set:
        if a.set not in sets:
            sys.exit("no such set: %s (try one of: %s ...)" % (a.set, ", ".join(list(sets)[:8])))
        sets = {a.set: sets[a.set]}
    todo = sorted({p for files in sets.values() for p in files})
    work = [(p, p in plain) for p in todo]
    results = {}
    if a.jobs > 1 and len(work) > 64:
        with concurrent.futures.ProcessPoolExecutor(a.jobs) as ex:
            for r in ex.map(lint_file, work, chunksize=64):
                results[r[0]] = r[1:]
    else:
        for w in work:
            r = lint_file(w)
            results[r[0]] = r[1:]

    rows, report = [], {"sets": {}, "must_be_zero": MUST_BE_ZERO}
    for name, files in sets.items():
        counts, esc, size = collections.Counter(), collections.Counter(), 0
        for p in files:
            sz, c, e, _w = results[p]
            size += sz
            counts.update(c)
            esc.update(e)
        if missing.get(name):
            counts["no_cached_page"] = missing[name]
        sc = score_of(counts)
        worst = []
        if a.worst:
            ranked = sorted(files, key=lambda p: -score_of(results[p][1]))[:a.worst]
            for p in ranked:
                s = score_of(results[p][1])
                if s:
                    worst.append({"path": os.path.relpath(p, ROOT if p.startswith(ROOT) else SITES), "score": s,
                                  "counts": dict(results[p][1]), "lines": results[p][3]})
        rows.append((name, len(files), size, sc, counts))
        report["sets"][name] = {"files": len(files), "plain_text_files": sum(1 for p in files if p in plain),
                                "bytes": size, "score": sc,
                                "per_100kb": round(sc / (size / 102400.0), 1) if size else 0,
                                "counts": {k: counts.get(k, 0) for k in KEYS},
                                "escapes_by_char": dict(esc.most_common()), "worst": worst}
    total, tesc, tsize = collections.Counter(), collections.Counter(), 0
    for p in todo:
        sz, c, e, _w = results[p]
        tsize += sz
        total.update(c)
        tesc.update(e)
    total["no_cached_page"] = sum(missing[n] for n in sets if n in missing)
    tscore = score_of(total)
    report["total"] = {"files": len(todo), "bytes": tsize, "score": tscore,
                       "per_100kb": round(tscore / (tsize / 102400.0), 1) if tsize else 0,
                       "counts": {k: total.get(k, 0) for k in KEYS},
                       "escapes_by_char": dict(tesc.most_common())}
    failing = {k: total[k] for k in MUST_BE_ZERO if total.get(k)}
    report["failing"] = failing

    shown = [c for c in CATEGORIES if total.get(c[0])]
    head = "%-44s %5s %7s %7s %7s" % ("set", "files", "KB", "score", "/100KB")
    head += "".join(" %7s" % c[1] for c in shown)
    print(head)
    for name, nfiles, size, sc, counts in sorted(rows, key=lambda r: -r[3]):
        line = "%-44s %5d %7d %7d %7.1f" % (name[:44], nfiles, size // 1024, sc,
                                            sc / (size / 102400.0) if size else 0)
        line += "".join(" %7s" % (counts.get(c[0]) or ".") for c in shown)
        print(line)
    line = "%-44s %5d %7d %7d %7.1f" % ("TOTAL (each file once)", len(todo), tsize // 1024, tscore,
                                        tscore / (tsize / 102400.0) if tsize else 0)
    print(line + "".join(" %7s" % (total.get(c[0]) or ".") for c in shown))
    print()
    for key, hdr, what in shown:
        flag = "  MUST BE ZERO" if key in MUST_BE_ZERO else ("  (not scored)" if key in UNSCORED else "")
        print("  %-8s %8d  %s%s" % (hdr, total[key], what, flag))
    if tesc:
        print("  escapes by character: " + "  ".join("\\%s %d" % kv for kv in tesc.most_common()))
    if a.worst:
        for name in sets:
            w = report["sets"][name]["worst"]
            if not w:
                continue
            print("\n%s" % name)
            for f in w:
                top = sorted(((k, v) for k, v in f["counts"].items() if k not in UNSCORED), key=lambda kv: -kv[1])[:5]
                print("  %6d  %s" % (f["score"], f["path"]))
                for k, v in top:
                    print("          %-16s %6d  lines %s" % (k, v, ",".join(map(str, f["lines"].get(k, [])))))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1, ensure_ascii=False, sort_keys=True)
    if failing:
        print("\nFAIL: must be zero: " + ", ".join("%s=%d" % kv for kv in failing.items()))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
