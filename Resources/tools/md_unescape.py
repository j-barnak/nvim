#!/usr/bin/env python3
"""Remove the markdown escape backslashes a reader would see (ruling 13).

    from md_unescape import unescape;  new_text, n_removed = unescape(text)
    md_unescape.py FILE...   (rewrite in place; --check to only count)

The :Docs viewer shows markdown source. pandoc's gfm writer escapes every
character that MIGHT be markup (`Command.\\_\\_init\\_\\_`, `CAP\\_SETUID`,
`\\<file\\>`, `a \\| b`), mdnorm removes the ones it can prove are not needed,
and what is left is still shown to the reader as a backslash. The owner's
rule (2026-12-01): no escape backslash is ever visible. So, on every line
outside code (fences, indented code, inline code spans, link destinations,
autolinks), with CommonMark/GFM as the judge:

  - an identifier-like token that needs its escapes even standing alone
    (`\\_\\_init\\_\\_`, `\\_foo`, `\\<file\\>`, `\\*ptr`, `a\\*b`) becomes an inline
    code span holding the literal text - inside link text too:
    `[Command.\\_\\_init\\_\\_](#x)` -> ``[`Command.__init__`](#x)``;
  - every other escape is simply dropped where the bare character cannot
    start markup there: an intraword `_`, a `*` with spaces on both sides,
    `<` not followed by a letter, `/`, `!` or `?`, `>` / `#` / `+` / `-` /
    `.` / `)` / `!` not at the start of a line, `[`/`]` that form no link,
    a `|` outside a table, a `~` that is not next to another `~`;
  - the escapes that are left are the unavoidable ones: `\\|` inside a table
    cell, a `*`/`_` that would otherwise open emphasis.

Nothing is trusted to the rules alone. The page is parsed by pandoc before
and after (the same `-f gfm` reader the viewer's renderer agrees with) and
the two documents must be identical once an inline code span is read as its
text; a change that alters anything else is found by bisection over the
changed lines and only the safe ones are kept. An author's backslash (C
strings, regexes, Windows paths, `¯\\_(ツ)_/¯`) is an escaped backslash `\\\\` in
the markdown and is never touched: only a backslash that escapes one of the
characters below is a candidate.
"""
import json
import re
import subprocess
import sys

PANDOC = "pandoc"

# the characters pandoc's gfm writer escapes that this pass may unescape
_ESC_CH = "_*<>#|[]~$"
# ^ "$" and "\\" are left alone: "\\$" keeps a dollar from opening TeX in
#   the viewer, "\\\\" is an author's backslash.
_ESC_CH = _ESC_CH.replace("$", "")

_FENCE_RE = re.compile(r"^[ \t>]*(`{3,}|~{3,})")


def _classify(lines):
    try:
        import mdnorm
        return mdnorm.classify(lines)
    except Exception:
        out, fence = [], None
        for ln in lines:
            m = _FENCE_RE.match(ln)
            if m:
                if fence is None:
                    fence = m.group(1)[0]
                elif m.group(1)[0] == fence:
                    fence = None
                out.append("f")
            else:
                out.append("c" if fence else ("b" if not ln.strip() else "p"))
        return out


def _protected(line):
    """[(start, end)] of what is never edited on a line: inline code spans,
    link/image destinations "](...)", autolinks "<scheme:...>", raw HTML-ish
    "<tag ...>" pandoc left, and TeX "$...$"."""
    out = []
    i, n = 0, len(line)
    # code spans (CommonMark: a run of n backticks closes on the next run of n)
    while i < n:
        ch = line[i]
        if ch == "\\":
            i += 2
            continue
        if ch != "`":
            i += 1
            continue
        j = i
        while j < n and line[j] == "`":
            j += 1
        w = j - i
        k, close = j, -1
        while k < n:
            if line[k] == "`":
                e = k
                while e < n and line[e] == "`":
                    e += 1
                if e - k == w:
                    close = e
                    break
                k = e
            else:
                k += 1
        if close < 0:
            i = j
        else:
            out.append((i, close))
            i = close
    for m in re.finditer(r"\]\((?:[^()\s]|\([^()\s]*\))*(?:\s+\"[^\"]*\")?\)", line):
        k, bs = m.start() - 1, 0
        while k >= 0 and line[k] == "\\":
            bs, k = bs + 1, k - 1
        if bs % 2:
            continue                # an escaped "]" closes no link text
        out.append((m.start() + 1, m.end()))
    for m in re.finditer(r"(?<!\\)<[A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*>", line):
        out.append((m.start(), m.end()))
    for m in re.finditer(r"(?<![\\$])\$(?!\$)[^$\n]+?(?<![\\\s])\$(?!\d)", line):
        out.append((m.start(), m.end()))
    return sorted(out)


def _segments(line):
    """(text, editable) pieces of a line."""
    prot = _protected(line)
    segs, pos = [], 0
    for s, e in prot:
        if s < pos:
            if e > pos:
                segs.append((line[pos:e], False))
                pos = e
            continue
        if s > pos:
            segs.append((line[pos:s], True))
        segs.append((line[s:e], False))
        pos = e
    if pos < len(line):
        segs.append((line[pos:], True))
    return segs


# An identifier-like token, escapes included: word characters, dots, colons,
# "::", "->", a trailing "()" or "[]", escaped _ * < > [ ] in between.
_TOKEN = re.compile(
    r"(?<![\w\\`$])"
    r"((?:\\[_*<>\[\]]|[A-Za-z0-9_.:~/=,^+-]|->)+(?:\(\)|\\\[\\\])?)"
    r"(?![\w`])")


def _needs_code(tok):
    """True when a token's escapes are needed even with nothing around it,
    and the token reads as code: the bare form would open emphasis or a tag."""
    bare = re.sub(r"\\([_*<>\[\]])", r"\1", tok)
    if bare == tok or not re.search(r"[A-Za-z0-9]", bare):
        return False
    if re.search(r"(^|[^\w])_|_($|[^\w])", bare):       # __init__, _foo, foo_
        return True
    if "*" in bare and re.search(r"[A-Za-z0-9]", bare):
        # a wildcard or pointer in a code-ish token: reg=*_el2, foo*, *ptr,
        # 2*n, *.c, CONFIG_*, **argv; but not a word set off by literal
        # asterisks (*important*), which is prose
        # (nor a note mark before a capitalised word, "*By default ...")
        if not re.fullmatch(r"\*+[A-Za-z][a-z]*\*+[.,;:!?]*", bare) and \
                not re.fullmatch(r"\*+[A-Z][a-z]+[.,;:!?]*", bare):
            return True
    if re.fullmatch(r"<[A-Za-z][^<>]*>", bare) or re.search(r"<[A-Za-z/!?]", bare):
        return True                                        # <file>, vector<int>
    if re.search(r"\[.*\]", bare):                         # arr[0]
        return False                                        # (plain unescape)
    return False


def _bare(tok):
    return re.sub(r"\\([_*<>\[\]])", r"\1", tok)


def _code(text):
    """An inline code span holding text exactly."""
    runs = [len(m) for m in re.findall(r"`+", text)]
    fence = "`" * (max(runs) + 1 if runs else 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return fence + pad + text + pad + fence


def _edit_text(seg, line_start, in_table, aggressive=False):
    """Rewrite one editable piece. line_start: the piece begins the line's
    content (after list/quote markers), where some characters are markup."""
    # 1. identifier-like tokens that need their escapes -> code spans
    def tok(m):
        t = m.group(1)
        tail = re.search(r"[.:,-]+$", t)       # sentence punctuation is not the token's
        end = t[tail.start():] if tail and not t.endswith("()") else ""
        core = t[:len(t) - len(end)]
        if "\\" in core and _needs_code(core):
            return _code(_bare(core)) + end
        return t
    # an escaped URL in angle brackets ("*fork.c \<https://git.kernel.org/...\>*",
    # docutils' unresolved link text): the autolink it reads as
    seg = re.sub(r"\\<((?:https?|ftp)://[^\s<>\\]+)\\>", r"<\1>", seg)
    # a C pointer type ending at punctuation, "[const char \*]",
    # "(PyObject \*\*)": the type is code
    seg = re.sub(r"(?<![\w`*\\])((?:(?:const|unsigned|signed|struct|enum|union|volatile)\s+)*"
                 r"[A-Za-z_]\w*)\s((?:\\\*)+)(?=[\]),;:]|\s*$)",
                 lambda m: _code(m.group(1) + " " + m.group(2).replace("\\", "")), seg)
    # a placeholder of several words, "\<cpu number\>": one code span
    seg = re.sub(r"\\<([A-Za-z][^<>\\\n]{0,60}?)\\>",
                 lambda m: _code("<" + m.group(1) + ">") if " " in m.group(1) else m.group(0), seg)
    # "\*not emph\*" (literal asterisks around words) is no pointer
    # an ACPI name with its root backslash, "\\_SB.GPO1" / "\\\\\\_SB" (written raw
    # in a kernel doc comment: markdown ate the backslash and showed
    # "_SB.GPO1"): a code span shows it as the author wrote it
    seg = _acpi_code(seg)
    # a quoted literal holding the author's own backslashes
    # (“\\\\\\[\\e\\[0;34m\\\\\\](gdb)...”: a prompt's escape sequences) is code,
    # its text as the page shows it
    def _lit(m):
        body = m.group(2)
        # (only when markdown escapes hide part of it: "\\[" ... ; a literal
        # whose only backslashes are the author's own "\\\\" already reads right)
        if not re.search(r"(?<!\\)(?:\\\\)*\\[\[\]_*<>`]", body):
            return m.group(0)
        shown = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", body)
        return m.group(1) + _code(shown) + m.group(3)
    seg = re.sub(r"([“\"])([^\s“”\"]*\\\\[^\s“”\"]*)([”\"])", _lit, seg)
    # "\\<ID>BODY": a tag-like name whose closing ">" pandoc left bare
    seg = re.sub(r"\\<([A-Za-z][\w.-]*)>", lambda m: _code("<" + m.group(1) + ">"), seg)
    # "#include", "#define": a preprocessor directive word is code
    seg = re.sub(r"(?<![\w`\\])\\#((?:include|define|undef|ifdef|ifndef|if|elif|else|endif|"
                 r"pragma|error|warning|line|import|!)\b)", lambda m: _code("#" + m.group(1)), seg)
    # "\<20200623172327.5701-1-kristen@linux.intel.com\>" in a table cell (a
    # mail header's Message-ID / In-Reply-To on a list archive): without the
    # escapes an email autolink, so the bracketed id is code, as the page
    # shows it (ruling 13; a mailbox in prose keeps its needed escapes)
    if in_table:
        seg = re.sub(r"\\<([^\s<>\\|`]+@[^\s<>\\|`]+)\\>",
                     lambda m: _code("<" + m.group(1) + ">"), seg)
    # "<?>" after a generic type (Ghidra's Javadoc "Types.BPrim\<?>"): a
    # processing instruction to markdown, so code
    seg = re.sub(r"\\<\?((?:\s*(?:extends|super)\s+[\w.]+)?)\\?>",
                 lambda m: _code("<?" + m.group(1) + ">"), seg)
    # "\*not emph\*" (literal asterisks around words) is no pointer
    phrases = [(m.start(), m.end()) for m in
               re.finditer(r"\\\*(?=[A-Za-z][^*\\\n]*\s)[^*\\\n]*?[A-Za-z]\\\*(?!\w)", seg)]

    def tok2(m):
        if any(a <= m.start() < b for a, b in phrases):
            return m.group(1)
        return tok(m)
    seg = _TOKEN.sub(tok2, seg)
    # split again around the code spans just made, edit only the text
    out = []
    for part, editable in _segments(seg):
        if not editable:
            out.append(part)
            continue
        out.append(_drop_escapes(part, line_start and not out, in_table, aggressive))
    return "".join(out)


def _drop_escapes(s, at_start, in_table, aggressive=False):
    res = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            d = s[i + 1]
            if d == "\\":
                res.append(s[i:i + 2])        # an author's backslash: exact
                i += 2
                continue
            if d not in _ESC_CH:
                res.append(c)
                i += 1
                continue
            prev = s[i - 1] if i > 0 else ""
            nxt = s[i + 2] if i + 2 < n else ""
            head = at_start and not "".join(res).strip()
            keep = False
            if d == "_":
                # intraword is never emphasis in GFM; any other one only
                # when nothing pairs with it (aggressive: pandoc decides)
                keep = not (prev.isalnum() and nxt.isalnum()) and not aggressive
            elif d == "*":
                keep = not ((not prev or prev.isspace()) and (not nxt or nxt.isspace())) \
                    and not aggressive
            elif d == "<":
                keep = bool(re.match(r"[A-Za-z/!?]", nxt))
            elif d == "#":
                keep = head and (not nxt or nxt in " \t#")   # (only "# x" is a heading)
            elif d == ">":
                keep = head
            elif d in "[]":
                keep = False                  # pandoc decides (verified)
            elif d == "|":
                keep = in_table
            elif d == "~":
                keep = prev == "~" or nxt == "~"
            if keep:
                res.append(s[i:i + 2])
            else:
                res.append(d)
            i += 2
            continue
        res.append(c)
        i += 1
    return "".join(res)


_PREFIX = re.compile(r"^((?:[ \t]*>)*[ \t]*(?:(?:[-+*]|\d{1,9}[.)])[ \t]+)*)")


def _join_spans(line):
    """`SIZE`\\_`OF`\\_`BITMAP`: code spans the source split at an escaped
    underscore (or other escaped punctuation) are one identifier."""
    def rep(m):
        parts = re.split(r"`\\([_*.\-])`", m.group(0)[1:-1])
        text = "".join(p if k % 2 == 0 else p for k, p in enumerate(parts))
        return _code(text)
    return re.sub(r"`[^`\s]+`(?:\\[_*.\-]`[^`\s]+`)+", rep, line)


def _edit_line(line, aggressive=False):
    if "\\" not in line:
        return line
    line = _join_spans(line)
    pm = _PREFIX.match(line)
    pre, body = line[:pm.end()], line[pm.end():]
    in_table = body.lstrip().startswith("|")
    out, first = [], True
    for part, editable in _segments(body):
        out.append(_edit_text(part, first, in_table, aggressive) if editable else part)
        first = False
    return pre + "".join(out)


# ---- verification -----------------------------------------------------------

def _pandoc(text):
    try:
        import mdnorm                     # (its reader, its pandoc, its errors)
        return mdnorm.pandoc_json(text)["blocks"]
    except ImportError:
        pass
    p = subprocess.run([PANDOC, "-f", "gfm", "-t", "json"], input=text.encode("utf-8"),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:200])
    return json.loads(p.stdout)["blocks"]


def _autolink_text(k):
    """An autolink "<url>" read back as the text it was: Link whose text is
    its own destination."""
    if isinstance(k, dict) and k.get("t") == "Link":
        _attr, inl, (url, _title) = k["c"]
        txt = "".join(i["c"] if i.get("t") == "Str" else i["c"][1] if i.get("t") == "Code"
                      else " " if i.get("t") == "Space" else "\0" for i in inl)
        if txt.rstrip("\\") == url.rstrip("\\"):
            # (gfm's bare-URL autolink takes "https://x/a\" of an escaped
            # "\<https://x/a\>" with the backslash in it)
            return {"t": "Str", "c": url.rstrip("\\")}
    return k


_MAIL_ID = re.compile(r"<([^\s<>@`]+@[^\s<>@`]+)>$")
_URL_IN_BRACKETS = re.compile(r"<((?:https?|ftp)://[^\s<>]*?)\\?>")


def _norm(x):
    """pandoc JSON with inline Code read as its text and adjacent text merged."""
    if isinstance(x, list):
        out = []
        for k in x:
            mail = isinstance(k, dict) and k.get("t") == "Code" and \
                _MAIL_ID.match(k["c"][1])
            if mail:
                # a bracketed mail id made code reads as what gfm made of the
                # escaped text: "<", the address autolinked, ">"
                addr = mail.group(1)
                x2 = [{"t": "Str", "c": "<"},
                      {"t": "Link", "c": [["", [], []], [{"t": "Str", "c": addr}],
                                          ["mailto:" + addr, ""]]},
                      {"t": "Str", "c": ">"}]
                for k2 in _norm(x2):
                    if k2.get("t") == "Txt" and out and out[-1].get("t") == "Txt":
                        out[-1]["c"] += k2["c"]
                    else:
                        out.append(k2)
                continue
            k = _norm(_autolink_text(k))
            if isinstance(k, dict) and k.get("t") in ("Str", "Space", "Code") and \
                    out and isinstance(out[-1], dict) and out[-1].get("t") == "Txt":
                out[-1]["c"] += k["c"]
            elif isinstance(k, dict) and k.get("t") in ("Str", "Space", "Code"):
                out.append({"t": "Txt", "c": k["c"]})
            else:
                out.append(k)
        for k in out:
            if isinstance(k, dict) and k.get("t") == "Txt" and "://" in k["c"]:
                k["c"] = _URL_IN_BRACKETS.sub(r"\1", k["c"])
            if isinstance(k, dict) and k.get("t") == "Txt" and "_" in k["c"]:
                # (an ACPI name reads the same with or without its root
                # backslash: the code span restores what the escape ate)
                k["c"] = _ACPI_TXT.sub("", k["c"])
        return out
    if isinstance(x, dict):
        t = x.get("t")
        if t == "Str":
            return {"t": "Str", "c": x["c"]}
        if t == "Space":
            return {"t": "Space", "c": " "}
        if t == "Code":
            return {"t": "Code", "c": x["c"][1]}
        if t == "Header":
            lvl, _attr, inl = x["c"]
            return {"t": "Header", "c": [lvl, _norm(inl)]}
        return {kk: _norm(v) for kk, v in x.items()}
    return x


# (a root name the ACPI namespace defines, or any name with a dotted path:
# "\\_IO" alone is the kernel's ioctl macro, not ACPI)
_ACPI = re.compile(r"(?<![\w`\\])(\\\\\\?_|\\_)([A-Z0-9]{1,3}(?:\.(?:\\?_[A-Z0-9]{1,3}|[A-Z][A-Z0-9_]{3}))+|"
                   r"(?:SB|GPE|PR|TZ|SI|GL|OS|OSI|REV)(?![\w.]))(?![\w\\])")
_ACPI_TXT = re.compile(r"\\(?=_[A-Z0-9]{1,3}(?:\.|\b))")


def _acpi_code(seg):
    return _ACPI.sub(lambda m: _code("\\_" + re.sub(r"\\(?=_)", "", m.group(2))), seg)


def _code_like(line):
    """A backslash inside a string literal of code written as prose (an API
    page's example 'Aml *sb = aml_scope("\\_SB");'): it may be the author's
    own (the ACPI path \\_SB), so the line is left exactly as it is. Only
    such a literal counts: "fuzz_one(char \\*\\*argv);" has none, its escapes
    are pandoc's and go as usual."""
    body = line.strip()
    lit = re.search(r"[\"'][^\"'\s]*\\[^\"'\s]*[\"']", body)
    return bool(lit and (re.search(r";\s*$", body) and re.search(r"\w\s*\(", body)
                         or re.search(r"[\"']\\[_*]", body)))


def unescape(text, budget=400):
    return _unescape(text, budget)


def _unescape(text, budget=400):
    """-> (new text, number of backslashes removed).

    Verification is per chunk (a run of non-blank lines: a paragraph, a whole
    tight list, a table), each chunk parsed on its own before and after, a
    failing chunk bisected over its changed lines; then the whole page once
    more, and if that disagrees, nothing changes. A chunk read alone is a
    stricter test than in context (an indented line it holds is code there,
    and any change to code text fails), never a looser one."""
    if "\\" not in text or "\f" in text or "\r" in text:
        return text, 0
    lines = text.split("\n")
    cls = _classify(lines)
    cand, cons = {}, {}
    for i, (ln, c) in enumerate(zip(lines, cls)):
        if c in "fci" or "\\" not in ln:
            continue
        if _code_like(ln):
            # only an ACPI name there becomes code (its backslash shown);
            # every other backslash on the line stays as written
            new = "".join(_acpi_code(p) if ed else p for p, ed in _segments(ln))
            if new != ln:
                cand[i] = new
            continue
        new = _edit_line(ln, aggressive=True)
        if new != ln:
            cand[i] = new
            safe = _edit_line(ln)
            if safe != ln and safe != new:
                cons[i] = safe
    if not cand:
        return text, 0
    budget = max(budget, 2 * len(cand) + 50)
    # chunks: maximal runs of non-blank lines
    chunks, start = [], None
    for i, ln in enumerate(lines + [""]):
        if ln.strip():
            if start is None:
                start = i
        elif start is not None:
            chunks.append((start, i))
            start = None
    calls = [0]
    good = []
    for a, b in chunks:
        keys = [k for k in range(a, b) if k in cand]
        if not keys:
            continue
        if calls[0] >= budget:
            break
        try:
            calls[0] += 1
            base = _norm(_pandoc("\n".join(lines[a:b])))
        except Exception:
            continue

        def build(ks, a=a, b=b):
            out = list(lines[a:b])
            for k in ks:
                out[k - a] = cand[k]
            return "\n".join(out)

        def ok(ks, base=base, build=build):
            if calls[0] >= budget:
                return False
            calls[0] += 1
            try:
                return _norm(_pandoc(build(ks))) == base
            except Exception:
                return False

        def search(ks, accepted, ok=ok):
            if not ks:
                return
            if ok(accepted + ks):
                accepted.extend(ks)
                return
            if len(ks) == 1:
                return
            mid = len(ks) // 2
            search(ks[:mid], accepted)
            search(ks[mid:], accepted)

        acc = []
        search(keys, acc)
        # a line whose aggressive form changed the chunk tries the cautious
        # one (a lone "_"/"*" kept escaped)
        second = [k for k in keys if k not in acc and k in cons]
        if second:
            for k in second:
                cand[k] = cons[k]
            search(second, acc)
        good.extend(acc)
    if not good:
        return text, 0
    out = list(lines)
    for k in good:
        out[k] = cand[k]
    new = "\n".join(out)
    try:
        if _norm(_pandoc(new)) != _norm(_pandoc(text)):
            return text, 0
    except Exception:
        return text, 0
    removed = text.count("\\") - new.count("\\")
    return new, max(removed, 0)


def main(argv):
    check = "--check" in argv
    tot = 0
    for f in [a for a in argv if not a.startswith("--")]:
        t = open(f, encoding="utf-8").read()
        n, k = unescape(t)
        tot += k
        if k and not check:
            open(f, "w", encoding="utf-8").write(n)
        print("%6d  %s" % (k, f))
    print("total", tot)


if __name__ == "__main__":
    main(sys.argv[1:])
