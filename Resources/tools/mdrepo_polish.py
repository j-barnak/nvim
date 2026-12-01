#!/usr/bin/env python3
"""Repair passes for the markdown-repo books (used by mdrepo_build.py).

A documentation repo is written for the renderer of the site it is published
on, not for a reader of the file: GitBook Liquid tags, hand-written HTML
blocks, Mustache conditionals the course page resolves, links that go to the
live site for a chapter that sits right next to this one.  The :Docs viewer
shows the markdown itself, so every one of those is text the reader sees.
The functions here rewrite them into plain markdown.  They are generic (each
takes text and returns text, and none knows a book), so any plan in
mdrepo_build.py can use the ones its source needs; the per-book selection is
at the bottom (pre() runs before the media/link pass, post() after it).

    mustache()        {{#lang_is_x}} blocks -> labelled variants; bot-only
                      blocks dropped
    liquid()          GitBook {% hint %} -> "> [!NOTE]" callouts, {% code
                      title %} -> a bold line, {% tabs %} -> labelled
                      sections, {% file %} -> "*File:* [name](url)"
    gitbook_html()    <pre><code>, <figure>, one-line <table>, <details>
    entities()        &#x20; and friends outside code
    setext_to_atx()   underlined headings -> "#" headings
    fix_headings()    exactly one h1 (the first heading), no level skips
    fix_fences()      info strings -> real language names, a closing fence as
                      long as its opener, a blank line around a block
    label_fences()    a bare fence gets a language where its text leaves no
                      doubt
    squeeze()         runs of blank lines, trailing blanks
    localise_links()  absolute links to the book's own site/repo -> the
                      relative source path, which the link pass then points at
                      the chapter file
"""

import html
import os
import re
import subprocess
import sys
import urllib.parse

FENCE = re.compile(r"^([ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?)([`~]{3,})(.*)$")


def fence_map(lines):
    """Per line: 0 prose, 1 fence opener, 2 code, 3 fence closer."""
    out, cur = [], None
    for ln in lines:
        m = FENCE.match(ln)
        if cur is None:
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                cur = m.group(2)
                out.append(1)
            else:
                out.append(0)
        else:
            s = ln.strip()
            while s.startswith(">"):
                s = s[1:].lstrip()
            if (s and s[0] == cur[0] and len(s) >= len(cur)
                    and s == s[0] * len(s)):
                cur = None
                out.append(3)
            else:
                out.append(2)
    return out


def prose_sub(text, fn):
    """Apply fn(chunk) to every run of prose lines; fenced code is untouched."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    out, buf = [], []
    for ln, k in zip(lines, kinds):
        if k == 0:
            buf.append(ln)
        else:
            if buf:
                out.append(fn("\n".join(buf)))
                buf = []
            out.append(ln)
    if buf:
        out.append(fn("\n".join(buf)))
    return "\n".join(out)


def outside_spans(chunk, fn):
    """Apply fn to the parts of a prose chunk that are not inline code."""
    parts = re.split(r"(`+[^`\n]*?`+)", chunk)
    for i in range(0, len(parts), 2):
        parts[i] = fn(parts[i])
    return "".join(parts)


def dedent(lines):
    ind = [len(l) - len(l.lstrip(" ")) for l in lines if l.strip()]
    n = min(ind) if ind else 0
    return [l[n:] if l.strip() else "" for l in lines]


def trim_blank(lines):
    lines = list(lines)
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def bold_label(title):
    """A label line: an identifier or a path is code, a phrase is plain."""
    t = title.strip()
    if re.search(r"[_/<>*()\[\]]", t) and " " not in t:
        return "**`%s`**" % t
    return "**%s**" % t


# ── Mustache (CodeCrafters stage descriptions) ──────────────────────────

LANG_NAMES = {
    "c": "C", "cpp": "C++", "csharp": "C#", "clojure": "Clojure",
    "crystal": "Crystal", "dart": "Dart", "elixir": "Elixir", "gleam": "Gleam",
    "go": "Go", "haskell": "Haskell", "java": "Java",
    "javascript": "JavaScript", "kotlin": "Kotlin", "nim": "Nim",
    "ocaml": "OCaml", "odin": "Odin", "php": "PHP", "python": "Python",
    "ruby": "Ruby", "rust": "Rust", "scala": "Scala", "swift": "Swift",
    "typescript": "TypeScript", "zig": "Zig",
}
MTAG = re.compile(r"^[ \t]*\{\{([#^/])\s*([A-Za-z0-9_]+)\s*\}\}[ \t]*$")
LIST_ITEM = re.compile(r"^([ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+)(.*)$")


def mustache(text, drop=("reader_is_bot",)):
    """Render the course page's per-language conditionals for a reader.

    The course site resolves "{{#lang_is_rust}} ... {{/lang_is_rust}}" against
    the language the student picked.  A book has no such choice, so every
    variant is kept and labelled: a variant that is a list item gets its
    language as a bold lead-in ("- **Rust:** ..."), a variant that is one or
    more paragraphs becomes a "> [!NOTE] Rust" callout.  Variants with the same
    text are folded into one ("C, C++").  A "{{^lang_is_x}}" block (shown for
    every language but x, nested once per excluded language) is labelled "Other
    languages".  Blocks in `drop` are instructions to an automated reader and
    are removed.  Any other tag stops the build: silently printing or
    swallowing a conditional this code does not understand is how the tags got
    into the book in the first place.
    """
    lines = text.split("\n")
    kinds = fence_map(lines)
    root = []
    stack = [(None, None, root)]
    for ln, k in zip(lines, kinds):
        m = MTAG.match(ln) if k == 0 else None
        if not m:
            if k == 0 and "{{" in re.sub(r"`[^`\n]*`", "", ln) and "}}" in ln:
                raise SystemExit("mustache: inline tag not handled: %r" % ln)
            stack[-1][2].append(ln)
            continue
        op, name = m.group(1), m.group(2)
        if op == "/":
            if stack[-1][1] != name:
                raise SystemExit("mustache: {{/%s}} closes {{%s}}" % (name, stack[-1][1]))
            stack.pop()
        else:
            node = (op, name, [])
            stack[-1][2].append(node)
            stack.append(node)
    if len(stack) != 1:
        raise SystemExit("mustache: {{%s}} never closed" % stack[-1][1])

    def label_of(name):
        if not name.startswith("lang_is_"):
            raise SystemExit("mustache: unknown section %r" % name)
        slug = name[len("lang_is_"):]
        return LANG_NAMES.get(slug, slug.capitalize())

    def render(nodes):
        # fold the nodes into (labels, lines) variants and plain lines
        items = []
        for nd in nodes:
            if isinstance(nd, str):
                items.append(nd)
                continue
            op, name, kids = nd
            if name in drop:
                continue
            if op == "^":
                inner = kids
                while True:
                    real = [k for k in inner if not (isinstance(k, str) and not k.strip())]
                    if len(real) == 1 and not isinstance(real[0], str) and real[0][0] == "^":
                        inner = real[0][2]
                    else:
                        break
                items.append((["Other languages"], trim_blank(render(inner))))
            else:
                items.append(([label_of(name)], trim_blank(render(kids))))
        # merge variants with identical text that follow one another
        merged = []
        for it in items:
            if not isinstance(it, str):
                j = len(merged) - 1
                while j >= 0 and isinstance(merged[j], str) and not merged[j].strip():
                    j -= 1
                if j >= 0 and not isinstance(merged[j], str) and merged[j][1] == it[1]:
                    merged[j][0].extend(it[0])
                    del merged[j + 1:]
                    continue
            merged.append(it)
        out = []
        for it in merged:
            if isinstance(it, str):
                out.append(it)
                continue
            labels, body = ", ".join(it[0]), it[1]
            if not body:
                continue
            m = LIST_ITEM.match(body[0])
            rest_is_item = m and all(
                not b.strip() or b.startswith(" ") for b in body[1:])
            if rest_is_item:
                out.append("%s**%s:** %s" % (m.group(1), labels, m.group(2)))
                out.extend(body[1:])
            else:
                if out and out[-1].strip():
                    out.append("")
                out.append("> [!NOTE] " + labels)
                out.extend((">" + (" " + b if b.strip() else "")) for b in body)
                out.append("")
        return out

    return "\n".join(render(root))


# ── GitBook Liquid tags ─────────────────────────────────────────────────

LTAG = re.compile(r"^[ \t]*\{%\s*(\w+)\b(.*?)%\}[ \t]*$")
HINT_KIND = {"info": "NOTE", "success": "TIP", "warning": "WARNING", "danger": "CAUTION"}


def _attrs(s):
    return dict(re.findall(r'(\w+)="([^"]*)"', s))


def liquid(text):
    """GitBook block tags -> markdown.

    hint     "> [!NOTE]" / TIP / WARNING / CAUTION callout, the body on the
             line after the marker (ruling 3), blank ">" lines only between
             the body's own paragraphs
    code     the title (a file name, usually) as a bold line above the fence;
             display-only attributes (overflow, lineNumbers) are dropped
    tabs     each tab's title as a bold line above its content
    file     "*File:* [caption](src)"; the caption is the tag's caption
             attribute, else the text the tag wraps, else the file name
    embed    "*Embed:* <url>"
    Any other tag stops the build.
    """
    lines = text.split("\n")
    kinds = fence_map(lines)
    out = []
    i, n = 0, len(lines)

    def block(start, name):
        """(body lines, index after the closing tag); nesting of `name` honoured."""
        depth, j = 1, start
        while j < n:
            m = LTAG.match(lines[j]) if kinds[j] == 0 else None
            if m and m.group(1) == name:
                depth += 1
            elif m and m.group(1) == "end" + name:
                depth -= 1
                if depth == 0:
                    return lines[start:j], j + 1
            j += 1
        raise SystemExit("liquid: {%% %s %%} never closed" % name)

    def gap():
        if out and out[-1].strip():
            out.append("")

    while i < n:
        m = LTAG.match(lines[i]) if kinds[i] == 0 else None
        if not m:
            out.append(lines[i])
            i += 1
            continue
        name, attrs = m.group(1), _attrs(m.group(2))
        if name == "hint":
            body, i = block(i + 1, "hint")
            body = trim_blank(liquid("\n".join(body)).split("\n"))
            kind = HINT_KIND.get(attrs.get("style", "info"), "NOTE")
            gap()
            out.append("> [!%s]" % kind)
            out.extend((">" + (" " + b if b.strip() else "")) for b in body)
            out.append("")
        elif name == "code":
            body, i = block(i + 1, "code")
            gap()
            if attrs.get("title"):
                out.append(bold_label(attrs["title"]))
                out.append("")
            out.extend(trim_blank(body))
            out.append("")
        elif name == "tabs":
            body, i = block(i + 1, "tabs")
            sub = liquid("\n".join(body)).split("\n")
            gap()
            out.extend(trim_blank(sub))
            out.append("")
        elif name == "tab":
            body, i = block(i + 1, "tab")
            sub = trim_blank(liquid("\n".join(body)).split("\n"))
            gap()
            out.append(bold_label(attrs.get("title", "Tab")))
            out.append("")
            out.extend(sub)
            out.append("")
        elif name == "file":
            src = attrs.get("src", "")
            cap = attrs.get("caption", "")
            j = i + 1
            # the wrapped form: caption text, then {% endfile %}
            k = j
            while k < n and k - j < 4 and not LTAG.match(lines[k]):
                k += 1
            if k < n and k - j < 4 and LTAG.match(lines[k]).group(1) == "endfile":
                cap = cap or " ".join(l.strip() for l in lines[j:k] if l.strip())
                j = k + 1
            base = os.path.basename(html.unescape(src).rstrip("/"))
            base = re.sub(r"%20", " ", base)
            cap = cap.strip()
            if cap and cap.lower() != base.lower():
                label = "%s (%s)" % (cap, base)
            else:
                label = base
            label = label.replace("[", "(").replace("]", ")")
            dest = "<%s>" % src if re.search(r"[ ()]", src) else src
            gap()
            out.append("*File:* [%s](%s)" % (label, dest))
            out.append("")
            i = j
        elif name == "embed":
            if i + 1 < n and LTAG.match(lines[i + 1]) and LTAG.match(lines[i + 1]).group(1) == "endembed":
                i += 1
            gap()
            out.append("*Embed:* <%s>" % attrs.get("url", ""))
            out.append("")
            i += 1
        else:
            raise SystemExit("liquid: tag %r not handled" % lines[i])
    return "\n".join(out)


# ── raw HTML blocks GitBook writes ──────────────────────────────────────

def _inline_html(s):
    """The inline HTML GitBook puts in captions and cells -> markdown."""
    s = re.sub(r"</?p>", " ", s)

    def a(m):
        url, txt = m.group(1), m.group(2).strip()
        return "<%s>" % url if txt == url else "[%s](%s)" % (txt, url)

    s = re.sub(r'<a\s+href="([^"]*)"[^>]*>(.*?)</a>', a, s, flags=re.S)
    s = re.sub(r"</?(?:strong|b)>", "**", s)
    s = re.sub(r"</?(?:em|i)>", "*", s)
    s = re.sub(r"<code>(.*?)</code>", r"`\1`", s, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _pandoc_table(tab):
    """One HTML table -> a pipe table (pandoc); a list in a cell goes inline."""
    def ul(m):
        items = re.findall(r"<li>(.*?)</li>", m.group(0), flags=re.S)
        return " ".join("• " + re.sub(r"</?p>", "", x).strip() for x in items)

    tab = re.sub(r"<[uo]l>.*?</[uo]l>", ul, tab, flags=re.S)
    res = subprocess.run(
        ["pandoc", "-f", "html", "-t", "gfm-raw_html", "--wrap=none"],
        input=tab, capture_output=True, text=True, check=True)
    return res.stdout.strip("\n")


def _sub_prose_start(rx, fn, text, count=0):
    """rx.sub over the whole text, but only for matches that begin on a prose
    line (a block that merely contains a fence still matches; one that sits
    inside a fence is code and does not)."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    starts, pos = [], 0
    for ln in lines:
        starts.append(pos)
        pos += len(ln) + 1
    import bisect
    done = [0]

    def guarded(m):
        if count and done[0] >= count:
            return m.group(0)
        at = m.start() + (len(m.group(0)) - len(m.group(0).lstrip()))
        if kinds[bisect.bisect_right(starts, at) - 1] != 0:
            return m.group(0)
        done[0] += 1
        return fn(m)

    return rx.sub(guarded, text)


PRE_CODE = re.compile(r"<pre\b([^>]*)>\s*<code\b([^>]*)>(.*?)</code>\s*</pre>", re.S)
FIGURE = re.compile(
    r"<figure>\s*<img\s+src=\"([^\"]*)\"(?:\s+alt=\"([^\"]*)\")?[^>]*>\s*"
    r"(?:<figcaption>(.*?)</figcaption>)?\s*</figure>", re.S)
TABLE = re.compile(r"<table\b.*?</table>", re.S)
DETAILS = re.compile(
    r"^([ \t]*)<details[^>]*>[ \t]*\n(.*?)\n[ \t]*</details>[ \t]*$", re.S | re.M)
SUMMARY = re.compile(r"^\s*<summary>(.*?)</summary>[ \t]*\n?", re.S)
UI_SUMMARY = re.compile(r"^(click to (expand|collapse|expand/collapse)|expand|show|details)$", re.I)


def gitbook_html(text):
    """Hand-written / editor-written HTML blocks -> markdown.

    <pre><code class="lang-x">   a fenced block; GitBook marks highlighted
                                 lines with <strong>, which a fence cannot
                                 show, so the tags go and the code text stays
    <figure><img><figcaption>    ![alt](src) and the caption in italics under it
    <table>...</table>           a pipe table (headerless -> empty header row)
    <details><summary>T</summary> the summary as a bold line, the body
                                 unwrapped and dedented; a summary that is
                                 only the widget's own "Click to expand" is
                                 dropped
    """
    def pre(m):
        cls = re.search(r'class="[^"]*\blang(?:uage)?-([\w+#-]+)', m.group(1) + " " + m.group(2))
        code = re.sub(r"</?(?:strong|em|b|i|span)\b[^>]*>", "", m.group(3))
        code = html.unescape(code).strip("\n")
        tick = "```"
        while tick in code:
            tick += "`"
        return "\n%s%s\n%s\n%s\n" % (tick, cls.group(1) if cls else "", code, tick)

    # <pre> first, on the whole text: its body is code and must not be read as
    # markdown by anything below (it is not inside a fence yet)
    text = _sub_prose_start(PRE_CODE, pre, text)

    def details(m):
        body = m.group(2)
        title = ""
        s = SUMMARY.match(body)
        if s:
            title = _inline_html(s.group(1))
            body = body[s.end():]
        lines = dedent(trim_blank(body.split("\n")))
        inner = details_all("\n".join(lines))
        head = []
        if title and not UI_SUMMARY.match(title):
            head = [bold_label(title) if not re.search(r"[*`\[]", title) else title, ""]
        return "\n".join(head + [inner])

    def details_all(t):
        prev = None
        while prev != t:
            prev = t
            t = _sub_prose_start(DETAILS, details, t, count=1)
        return t

    text = details_all(text)

    def figure(m):
        src, alt, cap = html.unescape(m.group(1)), m.group(2) or "", m.group(3) or ""
        dest = "<%s>" % src if re.search(r"[ ()]", src) else src
        out = "![%s](%s)" % (html.unescape(alt), dest)
        cap = _inline_html(cap)
        if cap:
            out += "\n\n*%s*" % cap.replace("*", "")
        return out

    def fix(chunk):
        chunk = FIGURE.sub(figure, chunk)
        chunk = TABLE.sub(lambda m: "\n" + _pandoc_table(m.group(0)) + "\n", chunk)
        return chunk

    return prose_sub(text, fix)


COMMENT = re.compile(r"[ \t]*<!--(.*?)-->[ \t]*\n?", re.S)


def html_comments(text, unwrap_note=None):
    """HTML comments are invisible on the published page; drop them.

    The one exception is a comment that holds a whole section of the document
    (headings and all): with `unwrap_note` set it is kept, uncommented, under a
    note saying where it comes from, because the reader of a book has no other
    way to reach text the site retired but the source still carries.
    """
    def one(m):
        body = m.group(1)
        if unwrap_note and re.search(r"(?m)^#{1,6} ", body) and body.count("\n") >= 6:
            return "\n> [!NOTE]\n> %s\n\n%s\n" % (unwrap_note, body.strip("\n"))
        return ""

    return _sub_prose_start(COMMENT, one, text)


def drop_hard_breaks(text):
    """Remove every trailing-space hard break (for a book that has them only by
    accident: lines of one sentence ending in two spaces)."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    return "\n".join(l.rstrip() if k == 0 else l for l, k in zip(lines, kinds))



ENT = re.compile(r"&(#x[0-9a-fA-F]+|#\d+|[A-Za-z][A-Za-z0-9]*);")


def entities(text):
    """Character references outside code -> the character.

    GitBook's editor writes a trailing or leading space as "&#x20;" so its own
    parser keeps it; in a file that is a visible six-character token, so at a
    line edge it goes and elsewhere it is a space.  A "<" that would now start
    an HTML tag keeps a backslash.
    """
    def one(m):
        ch = html.unescape(m.group(0))
        if ch == m.group(0):
            return ch
        if ch == "<":
            return "\\<"
        if ch in "*_`[]\\":
            return "\\" + ch
        return ch

    def chunk(c):
        def part(p):
            p = re.sub(r"(?m)^([ \t]*(?:[-*+]|\d+[.)])?[ \t]*)&#x20;[ \t]*", r"\1", p)
            p = re.sub(r"(?m)[ \t]*&#x20;[ \t]*$", "", p)
            p = re.sub(r"[ \t]*&#x20;[ \t]*", " ", p)
            return ENT.sub(one, p)
        return outside_spans(c, part)

    return prose_sub(text, chunk)


# ── headings ────────────────────────────────────────────────────────────

ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")


def setext_to_atx(text):
    """"Title" over a line of = or - becomes "# Title" / "## Title".

    Only a one-line paragraph can be a setext heading here: the line above
    must be text (not a list item, quote, table row, heading or HTML), and the
    line above that blank.  A "---" under anything else is a rule or a table
    separator and is left alone.
    """
    def chunk(c):
        ls = c.split("\n")
        out = []
        for i, ln in enumerate(ls):
            m = SETEXT.match(ln)
            if (m and out and out[-1].strip()
                    and (len(out) < 2 or not out[-2].strip())
                    and not re.match(r"^\s*([-*+>|#<]|\d+[.)]\s)", out[-1])
                    and not out[-1].startswith("    ")
                    and (m.group(1)[0] == "=" or len(m.group(1)) >= 2)):
                out[-1] = ("# " if m.group(1)[0] == "=" else "## ") + out[-1].strip()
                continue
            out.append(ln)
        return "\n".join(out)

    return prose_sub(text, chunk)


def fix_headings(text, title=None):
    """One h1, and no heading more than one level below the one before it.

    The first heading is the chapter title whatever level the source gave it.
    Every later heading is placed by nesting, not by its number: it goes one
    level below the nearest earlier heading that the source ranked above it,
    so "h1, h3, h3, h4" reads "h1, h2, h2, h3" and two source h1s read "h1,
    h2".  A chapter with no heading at all gets `title` as its h1.  GitBook's
    empty anchor elements and closing "#" runs are dropped from the heading
    line.
    """
    lines = text.split("\n")
    kinds = fence_map(lines)
    stack, first = [], True
    seen_any = False
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k != 0:
            continue
        m = ATX.match(ln)
        if not m:
            continue
        seen_any = True
        src = len(m.group(1))
        body = re.sub(r"\s*<a\b[^>]*>\s*</a>\s*", " ", m.group(2)).strip()
        if first:
            new, first = 1, False
        else:
            while stack and stack[-1] >= src:
                stack.pop()
            new = min(len(stack) + 2, 6)
            stack.append(src)
        lines[i] = "#" * new + " " + body
    if not seen_any and title:
        lines = ["# " + title, ""] + lines
    return "\n".join(lines)


def heading_gaps(text):
    """A blank line above and below every heading."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    out = []
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        h = k == 0 and ATX.match(ln)
        if h and out and out[-1].strip():
            out.append("")
        if (not h and ln.strip() and out and kinds[i - 1] == 0
                and i > 0 and ATX.match(lines[i - 1])):
            out.append("")
        out.append(ln)
    return "\n".join(out)


# ── fences ──────────────────────────────────────────────────────────────

# what the sources write -> the name a highlighter knows
LANG_ALIAS = {
    "assembly": "asm", "nasm": "asm", "x86asm": "asm", "gas": "asm",
    "makefile": "make", "linker-script": "ld", "ld-script": "ld",
    "shell": "bash", "zsh": "bash", "shell-session": "console",
    "markup": "html", "js": "javascript", "ts": "typescript", "py": "python",
    "python3": "python", "c++": "cpp", "golang": "go", "yml": "yaml",
    "plain": "text", "plaintext": "text", "txt": "text", "none": "text",
    "git": "diff", "patch": "diff", "rs": "rust",
}


def norm_lang(info):
    """A fence info string -> one lower-case language name ("" for none)."""
    w = info.strip().strip("{}").split(",")[0].split()
    if not w:
        return ""
    w = w[0].lstrip(".").lower()
    return LANG_ALIAS.get(w, w)


def fix_fences(text):
    """Normalise every fence line.

    The info string becomes a real language name (norm_lang); the closing
    fence is rewritten to exactly the opener's run of backticks (linux-insides
    closes one three-backtick block with four); a block that starts at the
    left margin gets a blank line above and below it, so it never reads as
    part of the paragraph it follows.  Blocks inside a list item or a quote
    keep their spacing: a blank line there would turn a tight list loose.
    """
    lines = text.split("\n")
    kinds = fence_map(lines)
    out, opener = [], None
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k == 1:
            m = FENCE.match(ln)
            opener = m
            lang = norm_lang(m.group(3))
            if not m.group(1) and out and out[-1].strip():
                out.append("")
            out.append(m.group(1) + m.group(2) + lang)
        elif k == 3:
            pre = re.match(r"^([ \t]*(?:>[ \t]*)*)", ln).group(1)
            out.append(pre + opener.group(2))
            if not opener.group(1) and i + 1 < len(lines) and lines[i + 1].strip():
                out.append("")
        else:
            out.append(ln)
    if kinds and kinds[-1] in (1, 2):          # never closed: close it
        out.append(opener.group(2))
    return "\n".join(out)


_ASM = re.compile(
    r"^\s*(?:[0-9a-f]+:\s+(?:[0-9a-f]{2}\s)+\s*)?"
    r"(?:mov[a-z]*|push[a-z]?|pop[a-z]?|call[a-z]?|jmp[a-z]?|lea[a-z]?|xor[a-z]?|add[a-z]?|sub[a-z]?|"
    r"ret[a-z]?|cmp[a-z]?|test[a-z]?|j[a-z]{1,3}|leave|nop|int|syscall|sysret[a-z]?|"
    r"and[a-z]?|or[a-z]?|sh[lr][a-z]?|inc[a-z]?|dec[a-z]?|cl[di]|st[di]|hlt|rep|"
    r"wrmsr|rdmsr|swapgs|iret[a-z]?|cld|std|bt[a-z]?|xchg[a-z]?|l[gi]dt[a-z]?|ljmp[a-z]?)\b"
    r"(?:\s|$)", re.I)
_ASM_DIR = re.compile(r"^\s*(?:\.(?:globl|global|section|text|data|bss|byte|word|long|quad|"
                      r"ascii|asciz|code16|code32|code64|org|align|fill|macro|endm)\b|"
                      r"[A-Za-z_.$][\w.$]*:\s*(?:$|[#;/]))")
_C_KW = re.compile(r"\b(?:int|void|char|struct|static|return|unsigned|long|if|else|for|while|"
                   r"sizeof|typedef|enum|union|const|extern|inline|define|include|u8|u16|u32|u64|"
                   r"__init|size_t|bool|goto|switch|case|break)\b")
_C_END = re.compile(r"(?:[;{},)\\]|\*/)\s*(?://.*|/\*.*\*/)?\s*$")
_C_START = re.compile(r"^\s*(?://|/\*|\*|#\s*(?:include|define|ifn?def|if|else|endif|undef|pragma)\b|\}|\{)")
_PY_PWN = re.compile(r"^\s*(?:from\s+\w+(?:\.\w+)*\s+import\s|import\s+\w+|def\s+\w+\(.*\):|"
                     r"#!/usr/bin/(?:env\s+)?python)")


def sniff(code):
    """A language for an unlabelled block, or "" when its text leaves doubt.

    Deliberately narrow: a wrong label is worse than none.  console needs a
    "$ " prompt on the first line; python needs imports/defs and no C syntax;
    asm needs four fifths of its lines to open on a mnemonic, directive or
    label; c needs a preprocessor line, or C keywords with nearly every line
    ending the way C statements do.
    """
    ls = [l for l in code.split("\n") if l.strip()]
    if not ls:
        return ""
    first = ls[0].strip()
    if re.match(r"^\$ \S", first):
        return "console"
    if re.match(r"^@\w+\{[^,]*,\s*$", first):
        return "bibtex"
    if first.startswith(">>> "):
        return "python"
    if any(re.match(r"^\s*(gdb-peda\$|gef➤|pwndbg>|\(gdb\)|\$ |# |~\$|.*[#$] $)", l) for l in ls[:2]):
        return ""
    n = len(ls)
    asm = sum(1 for l in ls if _ASM.match(l) or _ASM_DIR.match(l))
    if n >= 2 and asm >= 0.8 * n and any(_ASM.match(l) for l in ls):
        return "asm"
    py = sum(1 for l in ls if _PY_PWN.match(l))
    if py and re.search(r"(?m)^\s*(?:from\s+\w+(?:\.\w+)*\s+import\s|import\s+\w+\s*$|def\s+\w+\(.*\):\s*$)", code) \
            and not re.search(r"[{};]\s*$", ls[-1]) and not re.search(r"(?m)^\s*#\s*include\b", code):
        return "python"
    if re.search(r"(?m)^\s*#\s*(?:include\s*[<\"]|define\s+\w+|ifn?def\s+\w+)", code) \
            and not re.search(r"(?m)^\s*(?:from|import)\s+\w+", code):
        return "c"
    cish = sum(1 for l in ls if _C_END.search(l) or _C_START.match(l))
    if (n >= 2 and cish >= 0.9 * n and _C_KW.search(code)
            and re.search(r"[;{}]\s*$", code, re.M) and not re.search(r"(?m)^\s*\S+@\S+[:~]", code)
            and not re.search(r"(?m)^\s*(?:\$|>>>|def |fn |let |import |package |func )", code)):
        return "c"
    return ""


def label_fences(text, guess=sniff):
    """Give a bare top-level fence the language `guess` returns for its text."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    i = 0
    while i < len(lines):
        if kinds[i] == 1:
            m = FENCE.match(lines[i])
            j = i + 1
            while j < len(lines) and kinds[j] == 2:
                j += 1
            if not m.group(3).strip():
                body = lines[i + 1:j]
                if m.group(1):
                    w = len(m.group(1)) if not m.group(1).strip() else 0
                    body = [b[w:] if b[:w].strip() == "" else b for b in body]
                    body = [re.sub(r"^[ \t]*(?:>[ \t]?)+", "", b) for b in body] if ">" in m.group(1) else body
                lang = guess("\n".join(body))
                if lang:
                    lines[i] = m.group(1) + m.group(2) + lang
            i = j
        i += 1
    return "\n".join(lines)


# ── whitespace ──────────────────────────────────────────────────────────

def squeeze(text):
    """One blank line at most between blocks; no blank edges; no trailing
    blanks on a prose line except a two-space hard break that really breaks
    something (the next line is text); one final newline."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    out, okind = [], []
    for ln, k in zip(lines, kinds):
        if k == 0:
            hard = ln.endswith("  ") and ln.strip()
            ln = ln.rstrip()
            if hard:
                ln += "  "
            if not ln.strip() and out and not out[-1].strip() and okind[-1] == 0:
                continue
        out.append(ln)
        okind.append(k)
    for i, ln in enumerate(out):
        if okind[i] == 0 and ln.endswith("  ") and (
                i + 1 == len(out) or not out[i + 1].strip() or okind[i + 1] != 0
                or re.match(r"^\s*(?:[-*+>|#]|\d+[.)]\s)", out[i + 1])):
            out[i] = ln.rstrip()
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


def hard_break_lists(text):
    """A run of short lines held together by trailing-space hard breaks is a
    list written without list markers ("1st bin: ...  " / "2nd bin: ...  ");
    make it a real one.  Lines that are only "." (the author's "and so on")
    become one "..." item."""
    lines = text.split("\n")
    kinds = fence_map(lines)
    out, i, n = [], 0, len(lines)
    while i < n:
        if kinds[i] == 0 and lines[i].endswith("  ") and lines[i].strip() \
                and not re.match(r"^\s*([-*+>|#]|\d+[.)]\s)", lines[i]) \
                and (i == 0 or not lines[i - 1].strip()):
            j = i
            while j < n and kinds[j] == 0 and lines[j].endswith("  ") and lines[j].strip():
                j += 1
            run = lines[i:j]
            if j < n and kinds[j] == 0 and lines[j].strip():
                run.append(lines[j])
                j += 1
            if len(run) >= 2 and all(len(r.strip()) <= 80 for r in run):
                items, dots = [], False
                for r in run:
                    r = r.strip()
                    if r in (".", "..", "..."):
                        if not dots:
                            items.append("- ...")
                        dots = True
                    else:
                        items.append("- " + r)
                        dots = False
                out.extend(items)
                i = j
                continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


# ── links to the book's own site ────────────────────────────────────────

def localise_links(records, src_root, matchers, extra=None):
    """Turn absolute links to the book's own published copy into source paths.

    `matchers` is a list of (compiled regex, fn(match) -> candidate source
    paths).  Each link destination that matches and resolves, case-blind, to a
    file or directory under src_root is replaced by the path relative to the
    linking chapter's own source directory, with its #fragment kept.  The
    ordinary link pass (mdrepo_build.rewrite) then points it at the numbered
    chapter file, or at the upstream URL if the target is not part of the
    book.  `extra` maps a lower-case source path to the path to use instead
    (SUMMARY.md, which is the book's contents page, to README.md).
    """
    index = {}
    for dp, dn, fn in os.walk(src_root):
        dn[:] = [d for d in dn if not d.startswith(".")]
        rel = os.path.relpath(dp, src_root)
        rel = "" if rel == "." else rel
        if rel:
            index[rel.lower()] = rel
        for f in fn:
            p = os.path.join(rel, f)
            index[p.lower()] = p
    extra = extra or {}
    stats = {"localised": 0, "left": 0}
    link = re.compile(r"(\]\(\s*<?)(https?://[^)\s>]+)")

    def resolve(url):
        url, _, frag = url.partition("#")
        for rx, fn in matchers:
            m = rx.match(url)
            if not m:
                continue
            for cand in fn(m):
                c = cand.strip("/").lower()
                c = extra.get(c, c)
                if "#" in c:
                    c, frag = c.split("#", 1)
                c = c.lower()
                for k in (c, c + ".md", c + "/readme.md"):
                    if k in index and os.path.isfile(os.path.join(src_root, index[k])):
                        return index[k], frag
            return None, frag
        return False, frag

    for r in records:
        here = os.path.dirname(os.path.normpath(r["src"]))

        def one(m, here=here):
            path, frag = resolve(m.group(2))
            if path is False:
                return m.group(0)
            if path is None:
                stats["left"] += 1
                return m.group(0)
            stats["localised"] += 1
            rel = os.path.relpath(path, here or ".")
            return m.group(1) + rel.replace(" ", "%20") + ("#" + frag if frag else "")

        r["body"] = prose_sub(r["body"], lambda c: link.sub(one, c))
    return stats


def heading_slug(heading):
    """GitHub-style anchor of a heading's text (what "#fragment" links name)."""
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    t = re.sub(r"[`*_\\]", "", t).strip().lower()
    t = re.sub(r"[^\w\- ]", "", t)
    return t.replace(" ", "-")


def heading_anchors(text):
    out, seen = [], {}
    lines = text.split("\n")
    for ln, k in zip(lines, fence_map(lines)):
        m = ATX.match(ln) if k == 0 else None
        if m:
            s = heading_slug(m.group(2))
            n = seen.get(s, 0)
            seen[s] = n + 1
            out.append(s if not n else "%s-%d" % (s, n))
    return out


def fix_fragments(records):
    """Make every "#fragment" on a chapter link name a heading that exists.

    Upstream anchors rot (a heading is reworded, the site's slugger differs
    from GitHub's).  A fragment that matches no heading of its target chapter
    is replaced by the one heading whose anchor contains it or is contained in
    it; if there is no such single heading the fragment is dropped, so the
    link still opens the right chapter instead of promising a place in it.
    """
    anchors = {r["out"]: heading_anchors(r["body"]) for r in records}
    link = re.compile(r"(\]\(\s*<?)([^)\s<>#]*)#([^)\s<>]+)")
    stats = {"ok": 0, "fixed": 0, "dropped": 0}
    for r in records:
        def one(m, r=r):
            path, frag = m.group(2), urllib.parse.unquote(m.group(3)).lower()
            if re.match(r"[A-Za-z][\w+.-]*:", path):
                return m.group(0)
            target = urllib.parse.unquote(path) if path else r["out"]
            have = anchors.get(target)
            if have is None:
                return m.group(0)
            if frag in have:
                stats["ok"] += 1
                return m.group(0)
            f2 = heading_slug(frag.replace("-", " "))
            near = [a for a in have if a == f2 or (len(f2) >= 4 and (f2 in a or a in f2 and len(a) >= 4))]
            if len(near) == 1:
                stats["fixed"] += 1
                return m.group(1) + path + "#" + near[0]
            stats["dropped"] += 1
            return m.group(1) + path if path else m.group(0)
        r["body"] = prose_sub(r["body"], lambda c: link.sub(one, c))
    return stats


# ── unescape in headings and table rows ─────────────────────────────────

def unescape_rows(text):
    """GitBook's editor escapes every underscore ("prev\\_size", "\\_int\\_malloc").

    In a heading or a table row those backslashes are what the reader sees.
    An escaped identifier that would be emphasis without them (it starts or
    ends with "_" or "*") becomes a code span; any other needless escape of
    "_" between word characters is simply dropped.  Code spans are untouched.
    """
    tok = re.compile(r"(?<![\w\\`])((?:[\w.()>-]|\\[_*])*\\[_*](?:[\w.()>-]|\\[_*])*)(?![\w`])")

    def fix_tok(m):
        raw = m.group(1)
        plain = re.sub(r"\\([_*])", r"\1", raw)
        if not re.search(r"\w", plain):
            return raw                    # a lone escaped "*" (a footnote mark)
        if plain[0] in "_*" or plain.rstrip("().")[-1:] in "_*" or "*" in plain or "__" in plain:
            return "`" + plain + "`"
        return plain

    def row(ln):
        def part(p):
            p = re.sub(r"\\<(/?[\w ]+>)", r"`<\1`", p)          # \<reg> -> `<reg>`
            p = tok.sub(fix_tok, p)
            return re.sub(r"\\([().!+={}'\"-])", r"\1", p)       # never needed mid-line
        return outside_spans(ln, part)

    def chunk(c):
        out = []
        for ln in c.split("\n"):
            if "\\" in ln and (ATX.match(ln) or ln.lstrip().startswith("|")):
                ln = row(ln)
            out.append(ln)
        return "\n".join(out)

    return prose_sub(text, chunk)


def empty_links(text):
    """"[text]()" is a link the author never gave a target; keep the text."""
    return prose_sub(text, lambda c: outside_spans(
        c, lambda p: re.sub(r"(?<!!)\[([^\]\n]+)\]\(\s*\)", r"\1", p)))


def _split_row(row):
    """Cells of a pipe-table row (a "|" in a code span or escaped is text)."""
    cells, cur, i, n, tick = [], "", 0, len(row), 0
    while i < n:
        c = row[i]
        if c == "\\" and i + 1 < n:
            cur += row[i:i + 2]
            i += 2
            continue
        if c == "`":
            j = i
            while j < n and row[j] == "`":
                j += 1
            run = j - i
            if tick == 0:
                tick = run if row.find("`" * run, j) >= 0 else 0
            elif tick == run:
                tick = 0
            cur += row[i:j]
            i = j
            continue
        if c == "|" and not tick:
            cells.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    cells.append(cur)
    if cells and not cells[0].strip():
        cells = cells[1:]
    if cells and not cells[-1].strip():
        cells = cells[:-1]
    return [c.strip() for c in cells]


def tidy_tables(text, width=120):
    """Rewrite every pipe table in one shape.

    Sources pad by hand, forget the closing "|", or let one long cell push a
    row out of line.  Each table is re-laid from its cells: every row gets the
    header's column count and both edge pipes; columns are padded to a common
    width when the whole table then fits in `width` columns, and otherwise
    written compactly ("| a | b |" under "|---|---|"), the way pandoc lays out
    a table too wide to align.  Cell text and alignment colons are unchanged.
    """
    lines = text.split("\n")
    kinds = fence_map(lines)
    sep = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
    out, i, n = [], 0, len(lines)
    while i < n:
        if (kinds[i] == 0 and "|" in lines[i] and i + 1 < n and kinds[i + 1] == 0
                and "|" in lines[i + 1] and sep.match(lines[i + 1])
                and not lines[i].startswith("    ")
                and len(_split_row(lines[i])) == len(_split_row(lines[i + 1]))):
            j = i + 2
            while j < n and kinds[j] == 0 and lines[j].strip() and "|" in lines[j]:
                j += 1
            rows = [_split_row(l) for l in lines[i:j]]
            ncol = len(rows[0])
            aligns = rows[1]
            body = [rows[0]] + rows[2:]
            for r in body:
                while len(r) < ncol:
                    r.append("")
                if len(r) > ncol:
                    r[ncol - 1:] = [" | ".join(r[ncol - 1:])]
            w = [max(3, max(len(r[k]) for r in body)) for k in range(ncol)]
            if sum(w) + 3 * ncol + 1 <= width:
                def fmt(r):
                    return "| " + " | ".join(r[k].ljust(w[k]) for k in range(ncol)) + " |"

                def dash(k):
                    a = aligns[k]
                    return (":" if a.startswith(":") else "-") + "-" * w[k] + (":" if a.endswith(":") else "-")
                new = [fmt(body[0]), "|" + "|".join(dash(k) for k in range(ncol)) + "|"]
                new += [fmt(r) for r in body[1:]]
            else:
                def fmt(r):
                    return ("| " + " | ".join(r) + " |").replace("|  |", "| |")

                def dash(k):
                    a = aligns[k]
                    return (":" if a.startswith(":") else "-") + "--" + (":" if a.endswith(":") else "-")
                new = [fmt(body[0]), "|" + "|".join(dash(k) for k in range(ncol)) + "|"]
                new += [fmt(r) for r in body[1:]]
            out.extend(new)
            i = j
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


# ── mdnorm (the library's own normaliser), when it is there ─────────────

def mdnorm_pass(text):
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import mdnorm
    except Exception:
        return text
    try:
        new, _ = mdnorm.normalise(text)
        return new
    except Exception as e:          # never lose a chapter to the normaliser
        sys.stderr.write("mdrepo_polish: mdnorm skipped (%s)\n" % e)
        return text


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def patch(records, table):
    """Literal per-file repairs no rule can express.

    table: [(source path or "*", old, new)].  A patch that no longer applies
    is reported, not fatal: upstream may have fixed the text itself.
    """
    for src, old, new in table:
        hit = 0
        for r in records:
            if src in ("*", r["src"]) and old in r["body"]:
                r["body"] = r["body"].replace(old, new)
                hit += 1
        if not hit:
            sys.stderr.write("mdrepo_polish: patch no longer applies (%s): %r\n" % (src, old[:60]))


# ── per-book selection ──────────────────────────────────────────────────

CODECRAFTERS = ("build-your-own-git", "build-your-own-sqlite", "build-your-own-docker")

LINUX_INSIDES_LINKS = [
    (re.compile(r"https?://0xax\.gitbook\.io/linux-insides/summary/?(.*)$"),
     lambda m: [re.sub(r"\.(md|html)$", "", m.group(1)) or "README.md"]),
    (re.compile(r"https?://0xax\.gitbooks\.io/linux-insides/content/(.*)$"),
     lambda m: [re.sub(r"\.(md|html)$", "", m.group(1))]),
    (re.compile(r"https?://0xax\.gitbooks?\.io/linux-insides/?$"), lambda m: ["README.md"]),
    (re.compile(r"https?://github\.com/0xAX/linux-insides/(?:blob|tree)/master/(.+)$"),
     lambda m: [m.group(1)]),
]

# The repo README opens with a centred HTML banner: an <h1>, a tagline, a row
# of in-page jump links, shields.io badges and the logo.  The title, tagline
# and logo are the book's; the jump links and badges are GitHub page chrome.
LINUX_INSIDES_BANNER = re.compile(
    r"\A<div align=\"center\">\s*<h1>(.*?)</h1>\s*<p><b>(.*?)</b></p>.*?"
    r"<img src=\"([^\"]+)\" alt=\"([^\"]*)\"[^>]*>\s*</div>", re.S)

IR0NSTONE_LINKS = [
    (re.compile(r"https?://ir0nstone\.gitbook\.io/notes/(.+)$"),
     lambda m: [m.group(1), re.sub(r"^types/", "binexp/", m.group(1))]),
    (re.compile(r"https?://github\.com/ir0nstone/cybersec-notes/(?:blob|tree)/master/(.+\.md)$"),
     lambda m: [m.group(1)]),
]

PATCHES = {
    "heap-exploitation-dhaval-kapil": [
        # GitBook-site chrome in the preface: the subscribe link and the
        # "read online / download PDF / ePUB" line (the downloads are gone)
        ("README.md", "- You can subscribe for updates on [the book website](https://www.gitbook.com/book/dhavalkapil/heap-exploitation/details).\n", ""),
    ],
    "ir0nstone-binary-exploitation": [
        # a stray subscripted comma the GitBook editor left between two spans
        ("*", " <sub>,</sub>", ","),
        # GitBook wrote a page reference it could no longer resolve as
        # "/broken/pages/<id>"; the page meant is the chapter's own child
        ("binexp/browser-exploitation/an-introduction-to-turbofan/README.md",
         "(/broken/pages/Png2We0Tt9aK40H8H3Hh)", "(a-typer-bug.md)"),
    ],
}
HEAP_READ_ONLINE = re.compile(r"(?m)^\[Read for free online\]\([^)]*\) \(recommended\) or download the .*\n")


def common(body, title):
    body = empty_links(body)
    body = setext_to_atx(body)
    body = fix_headings(body, title)
    body = fix_fences(body)
    body = label_fences(body)
    body = heading_gaps(body)
    return squeeze(body)


def pre(slug, records, src_root):
    """Everything that must happen before the media/link pass."""
    patch(records, PATCHES.get(slug, []))
    stats = None
    if slug == "linux-insides":
        for r in records:
            if r["src"] == "README.md":
                r["body"] = LINUX_INSIDES_BANNER.sub(
                    lambda m: "# %s\n\n**%s**\n\n![%s](%s)" % (
                        m.group(1), m.group(2), m.group(4), m.group(3)), r["body"])
                r["body"] = re.sub(r"<sup>(\d+)</sup>", r"^\1", r["body"])
            r["body"] = re.sub(r"(?<=\d)<sup>(\d+)</sup>", r"^\1", r["body"])
        # SUMMARY.md is the book's table of contents and the chapters link to
        # it as "the book"; it is not a chapter, so it is appended to the
        # overview (entries the author has not written yet lose their empty
        # link) and those links land on it.
        toc = read_text(os.path.join(src_root, "SUMMARY.md"))
        toc = re.sub(r"\A\s*#+[^\n]*\n", "", toc)
        toc = re.sub(r"\[([^\]]*)\]\(\)", r"\1", toc)
        for r in records:
            if r["src"] == "README.md":
                r["body"] = r["body"].rstrip("\n") + "\n\n# Table of Contents\n\n" + toc.strip("\n") + "\n"
        stats = localise_links(records, src_root, LINUX_INSIDES_LINKS,
                               extra={"summary.md": "README.md#table-of-contents"})
    if slug == "ir0nstone-binary-exploitation":
        stats = localise_links(records, src_root, IR0NSTONE_LINKS)
    for r in records:
        b = r["body"].replace("\r\n", "\n")
        if slug in CODECRAFTERS:
            b = html_comments(b, unwrap_note=(
                "The rest of this stage is commented out in the course source "
                "(the course site no longer shows it); it is kept here for reference."))
            b = gitbook_html(mustache(b))
        elif slug == "linux-insides":
            b = drop_hard_breaks(html_comments(b))
        elif slug == "ir0nstone-binary-exploitation":
            b = re.sub(r"\[([^\]\n]*)\]\(/broken/pages/\w+\)", r"\1", b)
            b = entities(liquid(gitbook_html(html_comments(b))))
        elif slug == "heap-exploitation-dhaval-kapil":
            b = HEAP_READ_ONLINE.sub("", b)
            b = hard_break_lists(b)
        r["body"] = common(b, r.get("title"))
    if stats:
        print("%s: own-site links localised=%d left=%d" % (slug, stats["localised"], stats["left"]))


def post(slug, records):
    """After the link pass: the library normaliser, then what it leaves."""
    for r in records:
        b = unescape_rows(r["body"])
        b = mdnorm_pass(b)
        b = tidy_tables(b)
        r["body"] = squeeze(b)
    st = fix_fragments(records)
    print("%s: chapter anchors ok=%d fixed=%d dropped=%d" % (slug, st["ok"], st["fixed"], st["dropped"]))


POLISHED = CODECRAFTERS + ("linux-insides", "heap-exploitation-dhaval-kapil",
                           "ir0nstone-binary-exploitation")
