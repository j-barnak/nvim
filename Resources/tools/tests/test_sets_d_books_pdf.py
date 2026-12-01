"""Defect-class checks for everything the :Docs library got from a PDF.

Two kinds of file, both built by Resources/tools/pdf2md.py:
  * the PDF chapter books (pdf_build.sh book mode): elf-specification,
    sat-smt-by-example, writing-a-bootloader-from-scratch-cmu-15-410;
  * every PDF-derived page in Resources/docs/.webcache, as listed in
    Resources/tools/pdf_pages.tsv (papers, slide decks, the seL4 manual
    chapters, the decompilation-wiki "Full text" papers).

One test method per (book or page set) per defect class; every check runs over
EVERY file and an assertion lists up to 20 offenders as file:line.  The check
functions take (path, text) and know no book, so they also run on a scratch
build (see count_dir).

Defect classes (prose = outside fenced code; inline code spans ignored unless
the class is about code):
    ligatures      U+FB00..U+FB06 anywhere
    wrap_glyphs    listing wrap marks ⤦ ↪ and U+FFFD anywhere
    folios         a prose line that is only a page number / folio / section
                   number ("12", "xii", "2-3", "4.1")
    running_heads  a short prose line repeated 3+ times in one file
    leaders        table-of-contents dot leaders
    hyphen_splits  a prose line ending in "letter-", or "inter- national"
                   where the joined word occurs in the same file
    fused_notes    a footnote mark glued between sentence and word ("mode.1Since")
    footnotes      a [^n] reference with no definition, or the reverse
    broken_urls    a URL followed by a space and more URL ("…/Rotary_ encoder")
    code_spaces    spaces injected into code tokens: "#!/ usr", "(declare -fun",
                   "(check -sat", "(define -fun", "(get -model"
    lost_underscores  identifiers known to have lost their "_" (mem lower,
                   boot device, ...)
    unfenced_code  a prose line that starts like code (#include, def f(,
                   (declare-, (assert, import x)
    soup           six or more consecutive one-to-three-word paragraphs
                   (figure labels or table cells read out one per line)
    orphan_captions  a "*Figure N: ...*" caption with no figure, image, code,
                   table or PDF page link next to it
    code_folios    a lone page number between blank lines inside a listing
    structure      one h1 first, no heading level skips, balanced fences, no
                   raw HTML, no entities, no blank-line runs, no trailing
                   whitespace (the markdown-repo checks, reused)
"""
import hashlib
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
from test_sets_d_books import DOCS, chapters, read, heading_problems, unbalanced_fence  # noqa: E402
import test_sets_d_books_repo as R  # noqa: E402

SHOW = 20
TOOLS = util.TOOLS

PDF_BOOKS = [
    "books/books-compilers/elf-specification",
    "books/books-compilers/sat-smt-by-example",
    "books/books-os/writing-a-bootloader-from-scratch-cmu-15-410",
    "books/books-security/tame-the-qemu-sstic-2024",
]

# (an italic label, or a bold one where the PDF sets it bold: ruling 20)
CAPTION = re.compile(r"^(?:\*(Figure|Fig\.|Table|Listing|Algorithm)\s*[\w.-]+[:.]|"
                     r"\*\*(Figure|Fig\.|Table|Listing|Algorithm)\s*[\w.-]+[:.]\*\*)", re.I)


def registry():
    rows = []
    path = os.path.join(TOOLS, "pdf_pages.tsv")
    for row in open(path, encoding="utf-8"):
        if not row.strip() or row.startswith("#"):
            continue
        c = row.rstrip("\n").split("\t")
        rows.append((c[0], c[5] if len(c) > 5 else ""))
    return rows


def page_file(key):
    return os.path.join(DOCS, ".webcache", hashlib.sha256(key.encode()).hexdigest() + ".txt")


def prose(text):
    """(lineno, line) outside fences, code spans removed."""
    for n, ln, k in R.classify(text):
        if k == 0:
            yield n, util.strip_code_spans(ln)


def chk_ligatures(path, text):
    return [(n, "ligature %r" % m.group(0)) for n, ln in enumerate(text.split("\n"), 1)
            for m in [re.search(r"[ﬀ-ﬆ]", ln)] if m]


def chk_wrap_glyphs(path, text):
    return [(n, "wrap glyph %r" % m.group(0)) for n, ln in enumerate(text.split("\n"), 1)
            for m in [re.search(r"[⤦↪�]", ln)] if m]


FOLIO = re.compile(r"^\s*(?:page\s+)?(?:\d{1,4}|[ivxlc]{1,7}|[A-Z]?\d{1,3}[-–]\d{1,3}|\d{1,2}(?:\.\d{1,2}){1,3}\.?)\s*$", re.I)


def chk_folios(path, text):
    return [(n, ln.strip()) for n, ln in prose(text) if FOLIO.match(ln)]


def chk_running_heads(path, text):
    heads = re.findall(r"(?m)^#{2,6} (.*)$", text)
    if len(heads) >= 20 and len(set(heads)) < 0.8 * len(heads):
        return []                   # a slide deck: a repeated slide line is content
    seen = {}
    for n, ln in prose(text):
        s = ln.strip()
        # (emphasis does not make a label a running head: the seL4 manual's
        # repeated "*Description:* See Section 2.2" is a field label)
        e = re.sub(r"(?<!\\)\*+", "", s)
        if 5 <= len(s) <= 80 and not re.match(r"^(#|[-*+] |\d+\. |\||>|\[\^|!\[|\*{1,2}Figure)", s) \
                and not re.match(r"^[\W\d]+$", s) and not re.search(r"[.:;]$|^\w[\w ]{0,20}: ", e):
            seen.setdefault(s, []).append(n)
    return [(v[0], "%dx %r" % (len(v), k)) for k, v in seen.items() if len(v) >= 3]


def chk_leaders(path, text):
    return [(n, ln.strip()[:80]) for n, ln in prose(text)
            if re.search(r"(?:\.\s?){6,}\s*[\w-]{1,6}\s*$", ln)]


def chk_hyphen_splits(path, text):
    words = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}", text))
    out = []
    for n, ln in prose(text):
        s = ln.rstrip()
        if re.search(r"[a-z]{2}-$", s) and not s.startswith(("|", "#")):
            out.append((n, "line ends in a hyphen: ..." + s[-40:]))
            continue
        for m in re.finditer(r"\b([A-Za-z]{2,})- ([a-z]{2,})\b", s):
            if (m.group(1) + m.group(2)).lower() in words:
                out.append((n, m.group(0)))
    return out


def chk_fused_notes(path, text):
    return [(n, m.group(0)) for n, ln in prose(text)
            for m in [re.search(r"[a-z]{2}[.,;:]\d{1,2}[A-Z][a-z]", ln)] if m]


def chk_footnotes(path, text):
    refs = {}
    defs = {}
    for n, ln, k in R.classify(text):
        if k:
            continue
        m = re.match(r"^\[\^([^\]\s]+)\]:", ln)
        if m:
            defs.setdefault(m.group(1), n)
        for mm in re.finditer(r"\[\^([^\]\s]+)\]", ln[m.end():] if m else ln):
            refs.setdefault(mm.group(1), n)
    out = [(n, "[^%s] has no definition" % r) for r, n in refs.items() if r not in defs]
    out += [(n, "[^%s] is never referenced" % d) for d, n in defs.items() if d not in refs]
    return out


def chk_broken_urls(path, text):
    out = []
    for n, ln in prose(text):
        for m in re.finditer(r"(https?://[^\s<>()\]]*[/_\-=?&#.])>?\s+([a-z0-9_][\w.-]*[/_.][\w./#-]*)", ln):
            if "/" in m.group(2) or re.search(r"\.(html?|pdf|php|txt|md|aspx?)$", m.group(2)):
                out.append((n, m.group(0)[:80]))
    return out


CODE_SPACES = re.compile(r"#!/ usr|\((?:declare|define|check|get|set) -(?:fun|const|sat|model|logic|option)\b")


def chk_code_spaces(path, text):
    return [(n, m.group(0)) for n, ln in enumerate(text.split("\n"), 1)
            for m in [CODE_SPACES.search(ln)] if m]


LOST_US = re.compile(r"\b(?:mem (?:lower|upper)|boot (?:device|loader name)|mmap (?:length|addr)|mods (?:count|addr)|cmd line)\b")


def chk_lost_underscores(path, text):
    if "bootloader" not in path:
        return []
    out = []
    for n, ln, k in R.classify(text):
        hay = ln if k == 2 else " ".join(re.findall(r"`([^`]*)`", ln))
        m = LOST_US.search(hay)
        if m:
            out.append((n, m.group(0)))
    return out


def chk_unfenced_code(path, text):
    pat = re.compile(r"^\s*(?:#include\s*[<\"]|def \w+\(.*\):|\((?:declare-fun|assert|check-sat)\b|import \w+\s*$|int main\s*\()")
    return [(n, ln.strip()[:60]) for n, ln, k in R.classify(text) if k == 0 and pat.match(ln)]


def chk_soup(path, text):
    out, run, start = [], 0, 0
    paras = []
    for n, ln in prose(text):
        paras.append((n, ln))
    blocks, cur = [], []
    for n, ln in paras:
        if ln.strip():
            cur.append((n, ln))
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    for b in blocks:
        n, ln = b[0]
        s = ln.strip()
        short = len(b) == 1 and len(s.split()) <= 3 and not re.match(r"^(#|[-*+] |\d+\. |\||>|\[\^|!\[|\*)", s)
        if short:
            if run == 0:
                start = n
            run += 1
        else:
            if run >= 6:
                out.append((start, "%d one-to-three-word paragraphs in a row" % run))
            run = 0
    if run >= 6:
        out.append((start, "%d one-to-three-word paragraphs in a row" % run))
    return out


def chk_orphan_captions(path, text):
    lines = text.split("\n")
    kinds = [k for _, _, k in R.classify(text)]
    blocks = []                 # (first line no, text, kind)
    i = 0
    while i < len(lines):
        if not lines[i].strip() and kinds[i] == 0:
            i += 1
            continue
        j = i
        if kinds[i] == 1:
            while j < len(lines) and kinds[j] != 3:
                j += 1
            blocks.append((i + 1, "```", "code"))
        else:
            while j + 1 < len(lines) and lines[j + 1].strip() and kinds[j + 1] == 0:
                j += 1
            blocks.append((i + 1, "\n".join(lines[i:j + 1]), "text"))
        i = j + 1
    out = []
    for k, (n, t, kind) in enumerate(blocks):
        if kind == "text" and CAPTION.match(t):
            near = blocks[max(0, k - 2):k] + blocks[k + 1:k + 3]
            ok = any(b[2] == "code" or b[1].startswith(("![", "|")) or "#page=" in b[1] for b in near)
            if not ok and "#page=" not in t and "the figure is in the PDF" not in t:
                out.append((n, t[:70]))
    return out


def chk_code_folios(path, text):
    rows = list(R.classify(text))
    out = []
    for i in range(1, len(rows) - 1):
        n, ln, k = rows[i]
        if k == 2 and re.match(r"^\s*\d{1,4}\s*$", ln) and rows[i - 1][2] == 2 and rows[i + 1][2] == 2 \
                and not rows[i - 1][1].strip() and not rows[i + 1][1].strip():
            out.append((n, ln.strip()))
    return out


def chk_structure(path, text):
    out = []
    for name in ("one_h1", "fence_shape", "blank_runs", "raw_html", "entities", "trailing_ws", "callouts"):
        out += [(n, "%s: %s" % (name, m)) for n, m in R.CHECKS[name](path, text, "")]
    n = unbalanced_fence(text)
    if n:
        out.append((n, "fence never closed"))
    return out


CHECKS = {
    "ligatures": chk_ligatures,
    "wrap_glyphs": chk_wrap_glyphs,
    "folios": chk_folios,
    "running_heads": chk_running_heads,
    "leaders": chk_leaders,
    "hyphen_splits": chk_hyphen_splits,
    "fused_notes": chk_fused_notes,
    "footnotes": chk_footnotes,
    "broken_urls": chk_broken_urls,
    "code_spaces": chk_code_spaces,
    "lost_underscores": chk_lost_underscores,
    "unfenced_code": chk_unfenced_code,
    "soup": chk_soup,
    "orphan_captions": chk_orphan_captions,
    "code_folios": chk_code_folios,
    "structure": chk_structure,
}


def files_of(target):
    """target: a book directory, or ("pages", set name)."""
    if isinstance(target, tuple):
        return [page_file(k) for k, st in registry() if st == target[1] and os.path.exists(page_file(k))]
    return [f for f in chapters(target) if f.endswith(".md")]


KNOWN_FILE = os.path.join(HERE, "fixtures", "sets_d_books_pdf", "known.tsv")


def known():
    """{(relpath, check): allowed count}: what a check still finds after the
    rebuild and cannot be fixed from the PDF (charts drawn as loose text, a
    paywalled paper only left as pdftotext text, a listing whose wrapped
    line the PDF itself breaks).  Each row is reported in FIXLOG.md; a file
    may never get worse than its row says, and a file with no row must be
    clean."""
    out = {}
    if os.path.exists(KNOWN_FILE):
        for row in open(KNOWN_FILE, encoding="utf-8"):
            if row.startswith("#") or not row.strip():
                continue
            c = row.rstrip("\n").split("\t")
            out[(c[0], c[1])] = int(c[2])
    return out


def run_check(name, files, allow=None):
    fn, bad = CHECKS[name], []
    for f in files:
        text = read(f)
        rel = os.path.relpath(f, DOCS)
        found = ["%s:%d: %s" % (rel, n, msg) for n, msg in fn(f, text)]
        if allow is not None and found and len(found) <= allow.get((rel, name), -1):
            continue
        bad.extend(found)
    return bad


def count_dir(d):
    """{check: offenders} for every .md/.txt file under a directory."""
    files = [os.path.join(dp, f) for dp, _, fs in os.walk(d) for f in fs if f.endswith((".md", ".txt"))]
    return {name: len(run_check(name, files)) for name in CHECKS}


class PdfBooksCase(unittest.TestCase):
    maxDiff = None


def _add(case, label, target):
    for name in CHECKS:
        def test(self, name=name, target=target):
            files = files_of(target)
            self.assertTrue(files, "no files for %s" % (target,))
            bad = run_check(name, files, known())
            self.assertEqual(0, len(bad), "%d offenders:\n%s" % (len(bad), "\n".join(bad[:SHOW])))
        setattr(case, "test_%s__%s" % (label, name), test)


for _b in PDF_BOOKS:
    _add(PdfBooksCase, re.sub(r"\W", "_", os.path.basename(_b)), os.path.join(DOCS, _b))
for _s in sorted({st for _, st in registry()}):
    _add(PdfBooksCase, "pages_" + re.sub(r"\W", "_", _s), ("pages", _s))


class PdfBookLayout(unittest.TestCase):
    """The PDF books are markdown chapters now (docs.lua browses them with
    "-e md"); no .txt chapter may be left beside them."""

    def test_markdown_chapters(self):
        for b in PDF_BOOKS:
            fs = chapters(os.path.join(DOCS, b))
            self.assertTrue(fs, b)
            self.assertEqual([], [f for f in fs if f.endswith(".txt")], b)

    def test_registry_pages_exist(self):
        missing = [k for k, _ in registry() if not os.path.exists(page_file(k))]
        self.assertEqual([], missing)


class SelfTest(unittest.TestCase):
    BAD = {
        "ligatures": "Notiﬁcation\n",
        "wrap_glyphs": "```\nfoo(a, ⤦\n```\n",
        "folios": "text\n\n327\n\nmore\n",
        "running_heads": "Program Header\n\nx\n\nProgram Header\n\ny\n\nProgram Header\n",
        "leaders": "Introduction . . . . . . . . . . 1-1\n",
        "hyphen_splits": "the inter- national thing, international\n",
        "fused_notes": "in real mode.1Since lower memory\n",
        "footnotes": "text[^1]\n",
        "broken_urls": "see https://en.wikipedia.org/wiki/Rotary_ encoder/x here\n",
        "code_spaces": "```\n(declare -fun x () Int)\n```\n",
        "lost_underscores": "the `mem lower` field\n",
        "unfenced_code": "#include <stdio.h>\n",
        "soup": "a\n\nb\n\nc\n\nd\n\ne\n\nf\n",
        "orphan_captions": "# T\n\ntext\n\n*Figure 1: A thing*\n\nmore text\n",
        "code_folios": "```\na\n\n12\n\nb\n```\n",
        "structure": "# a\n\n### b\n",
    }

    def test_bad_samples_are_caught(self):
        for name, text in self.BAD.items():
            path = "/x/writing-a-bootloader/x.md"
            self.assertTrue(CHECKS[name](path, text), "%s did not flag its sample" % name)

    def test_good_sample_is_clean(self):
        good = ("# T\n\nA paragraph with a footnote[^1] and <https://example.org/a_b>.\n\n"
                "![Figure 1](media/x.png)\n\n*Figure 1: A thing*\n\n```python\n#!/usr/bin/env python3\n"
                "print(1)\n```\n\n## S\n\nMore text, state-of-the-art.\n\n[^1]: The note.\n")
        for name, fn in CHECKS.items():
            self.assertEqual([], fn("/x/y.md", good), name)


if __name__ == "__main__":
    unittest.main()
