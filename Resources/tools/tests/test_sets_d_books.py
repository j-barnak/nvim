"""Structural checks for the chapter books that have no HTML stage.

Books: Resources/docs/books/<shelf>/<book>/NNN Title.{md,txt} (flattened by
mdrepo_build.py / pdf_build.sh) and the two mdBook trees under
Resources/docs/rust/. One test method per book per check, so a failure names
the book and the defect class; each assertion message lists up to 20
offenders as file:line.

Checks:
    universal   util.universal_problems is empty
    nonempty    no chapter file is empty / whitespace only
    targets     every relative image/link target exists on disk
    fences      code fences are balanced
    headings    the first heading is the title and no heading is more than one
                level deeper than the one before it (markdown books only: the
                PDF-derived .txt books are plain text, where a leading '#' is
                a code comment, not a heading)
"""
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402

DOCS = os.path.normpath(os.path.join(util.TOOLS, "..", "docs"))
SHOW = 20


def book_dirs():
    out = []
    root = os.path.join(DOCS, "books")
    for shelf in sorted(os.listdir(root)):
        sd = os.path.join(root, shelf)
        if os.path.isdir(sd):
            out += [os.path.join(sd, b) for b in sorted(os.listdir(sd))
                    if os.path.isdir(os.path.join(sd, b))]
    out += [os.path.join(DOCS, "rust", "rust-by-example"),
            os.path.join(DOCS, "rust", "too-many-lists")]
    return out


def chapters(book):
    out = []
    for dp, dn, fn in os.walk(book):
        dn[:] = sorted(d for d in dn if d != "media" and not d.startswith("."))
        out += [os.path.join(dp, f) for f in sorted(fn)
                if f.endswith((".md", ".txt")) and not f.startswith(".")]
    return out


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


_FENCE = re.compile(r"^ {0,3}(?:>[ \t]*)*([`~]{3,})(.*)$")
_LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*(<[^>]*>|(?:[^()\s]|\([^()]*\))*)"
                   r"(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
_REFDEF = re.compile(r"^ {0,3}\[[^\]^][^\]]*\]:\s*(\S+)")
_HEAD = re.compile(r"^(#{1,6})[ \t]+\S")
_SETEXT = re.compile(r"^(=+|-+)[ \t]*$")


def unbalanced_fence(text):
    """Line number of a fence still open at EOF, else None."""
    open_fence, at = "", 0
    for n, line in enumerate(text.split("\n"), 1):
        m = _FENCE.match(line)
        if not m:
            continue
        f, info = m.group(1), m.group(2)
        if not open_fence:
            if f[0] == "`" and "`" in info:
                continue                      # inline code, not a fence
            open_fence, at = f, n
        elif f[0] == open_fence[0] and len(f) >= len(open_fence) and not info.strip():
            open_fence = ""
    return at if open_fence else None


def dead_targets(path, text):
    out = []
    base = os.path.dirname(path)
    for n, line in util.prose_lines(text):
        bare = util.strip_code_spans(line)
        targets = [m.group(1) for m in _LINK.finditer(bare)]
        m = _REFDEF.match(bare)
        if m:
            targets.append(m.group(1))
        for t in targets:
            t = t.strip("<>")
            if not t or t.startswith("#") or re.match(r"[a-zA-Z][\w+.-]*:", t) or t.startswith("//"):
                continue
            p = urllib.parse.unquote(t.split("#", 1)[0].split("?", 1)[0])
            if not p:
                continue
            full = os.path.join(DOCS if p.startswith("/") else base, p.lstrip("/"))
            if not os.path.exists(full):
                out.append((n, t))
    return out


def heading_problems(text):
    """[(lineno, what)]: first heading not level 1, or a jump of >1 level."""
    out, prev, first = [], 0, True
    lines = list(util.prose_lines(text))
    for i, (n, line) in enumerate(lines):
        m = _HEAD.match(line)
        if m:
            lvl = len(m.group(1))
        elif (i > 0 and _SETEXT.match(line) and lines[i - 1][1].strip()
              and lines[i - 1][0] == n - 1
              and not _HEAD.match(lines[i - 1][1])
              and not lines[i - 1][1].lstrip().startswith(("|", "-", "*", ">", "+"))
              and (line.startswith("=") or len(line.strip()) >= 2)
              and (i < 2 or not lines[i - 2][1].strip() or lines[i - 2][0] != n - 2)):
            lvl = 1 if line.startswith("=") else 2
        else:
            continue
        if first and lvl != 1:
            out.append((n, "first heading is h%d, not the h1 title" % lvl))
        elif prev and lvl > prev + 1:
            out.append((n, "h%d follows h%d" % (lvl, prev)))
        first, prev = False, lvl
    if first:
        out.append((1, "no heading at all"))
    return out


class BooksCase(unittest.TestCase):
    maxDiff = None

    def _report(self, bad):
        self.assertEqual(0, len(bad), "%d offenders:\n%s" % (
            len(bad), "\n".join(bad[:SHOW])))


def _rel(p):
    return os.path.relpath(p, DOCS)


def _make(book):
    name = re.sub(r"\W", "_", os.path.basename(book))
    is_text = all(f.endswith(".txt") for f in chapters(book))

    def has_chapters(self):
        self.assertTrue(chapters(book), "no chapter files in %s" % book)

    def universal(self):
        bad = []
        for f in chapters(book):
            bad += ["%s:%d: %s: %s" % (_rel(f), n, what, line[:120])
                    for n, what, line in util.universal_problems(read(f))]
        self._report(bad)

    def nonempty(self):
        self._report([_rel(f) for f in chapters(book) if not read(f).strip()])

    def targets(self):
        bad = []
        for f in chapters(book):
            bad += ["%s:%d: %s" % (_rel(f), n, t) for n, t in dead_targets(f, read(f))]
        self._report(bad)

    def fences(self):
        bad = []
        for f in chapters(book):
            n = unbalanced_fence(read(f))
            if n:
                bad.append("%s:%d: fence never closed" % (_rel(f), n))
        self._report(bad)

    def headings(self):
        if is_text:
            self.skipTest("plain-text (PDF-derived) book: no markdown headings")
        bad = []
        for f in chapters(book):
            bad += ["%s:%d: %s" % (_rel(f), n, w) for n, w in heading_problems(read(f))]
        self._report(bad)

    for label, fn in (("chapters", has_chapters), ("universal", universal),
                      ("nonempty", nonempty), ("targets", targets),
                      ("fences", fences), ("headings", headings)):
        setattr(BooksCase, "test_%s__%s" % (name, label), fn)


for _b in book_dirs():
    _make(_b)

if __name__ == "__main__":
    unittest.main()
