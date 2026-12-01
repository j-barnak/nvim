"""Independent review checks for the :Docs book "Tame The QEMU".

Source: SSTIC 2024, "Tame the (q)emu: debug firmware on custom emulated board"
(Damien Cauquil), a 61-page LaTeX PDF. The ground truth in
fixtures/book_tame_qemu/truth.json was built by the reviewer from the PDF
itself, NOT from the converter's output:

  * headings: from the fonts (NimbusRomNo9L-Medi 12pt = section, 10.9pt =
    subsection; the PDF outline holds only the title);
  * listings: every character placed on the Courier column grid from its x
    position (mutool stext); gutter line numbers dropped; lstlisting wrap rows
    (the hook arrow) joined back onto their logical line with one space;
  * prose blocks: font-run reconstruction (italic -> *x*, mono -> `x`, bold ->
    **x**), every line-end hyphen decided by hand (memory-mapped, SPI-related,
    qemu-system-arm keep theirs), running heads / folios / figure labels dropped;
  * references: the URLs of the PDF's own link annotations.

Every check runs over the whole book (all chapter files, concatenated in
picker order) and fails with the first offenders listed.
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))  # nvim config root
DOCS = os.path.join(ROOT, "Resources", "docs")
TRUTH = json.load(open(os.path.join(HERE, "fixtures", "book_tame_qemu", "truth.json"), encoding="utf-8"))
SHOW = 15


def find_book():
    """Locate the book through the BOOKS table in docs.lua (title 'Tame The QEMU')."""
    key, line = None, None
    for l in open(os.path.join(ROOT, "lua", "config", "docs.lua"), encoding="utf-8"):
        m = re.search(r'\{\s*module\s*=\s*"[^"]*",\s*key\s*=\s*"([^"]+)"', l)
        if m:
            key = m.group(1)
        if re.search(r'title\s*=\s*"Tame The QEMU', l, re.I):
            line = l.strip()
            break
    if not line or not key:
        return line, None
    slug = re.search(r'slug\s*=\s*"([^"]+)"', line)
    cands = []
    if slug:
        cands.append(os.path.join(DOCS, "books", key, slug.group(1)))
    cands += glob.glob(os.path.join(DOCS, "books", key, "*tame*qemu*"))
    for c in cands:
        if os.path.isdir(c) and glob.glob(os.path.join(c, "[0-9][0-9][0-9] *.md")):
            return line, c
    return line, None


BOOK_LINE, BOOK = find_book()


def chapters():
    return sorted(glob.glob(os.path.join(BOOK, "[0-9][0-9][0-9] *.md")))


def book_text():
    return "\n".join(open(p, encoding="utf-8").read() for p in chapters())


def strip_fences(text):
    """Prose only: fenced blocks replaced by a blank line."""
    out, fence = [], None
    for line in text.split("\n"):
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append("")
            continue
        if m:
            fence = m.group(1)
            out.append("")
            continue
        out.append(line)
    return "\n".join(out)


def fences(text):
    """[(lang, body_lines, start_line_index)]"""
    res, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        m = re.match(r"^(`{3,}|~{3,})\s*([\w+-]*)", lines[i])
        if m:
            f, lang, j = m.group(1), m.group(2), i + 1
            while j < len(lines) and not (lines[j].startswith(f[0] * len(f)) and lines[j].strip() == lines[j].strip()[0] * len(lines[j].strip())):
                j += 1
            res.append((lang, lines[i + 1:j], i))
            i = j + 1
            continue
        i += 1
    return res


def norm(s):
    """Markup-free, whitespace-collapsed text of one block."""
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[\^\d+\]", "", s)
    s = re.sub(r"\[([^\]]*)\]\((?:[^()]|\([^)]*\))*\)", r"\1", s)
    s = re.sub(r"<(https?://[^>]+|[^<>@\s]+@[^<>\s]+)>", r"\1", s)
    s = s.replace("²", "^(2)")
    s = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", s)
    s = s.replace("**", "").replace("`", "")
    s = s.replace("*", "")
    s = re.sub(r"(?<!\w)_(?=\S)([^_]*?\S)_(?!\w)", r"\1", s)
    s = re.sub(r"^\s*(?:[-+*]\s+)?(?:(?:\d+\.|\\?\[\d+\\?\])(?=\s))?\s*", "", s)
    return re.sub(r"\s+", " ", s).strip()


def blocks(text):
    """Prose blocks: paragraphs and list items, each joined to one line."""
    out = []
    for para in re.split(r"\n\s*\n", strip_fences(text)):
        for item in re.split(r"\n(?=\s*(?:[-+*]|\d+\.|\\?\[\d+\\?\])\s)", para.strip()):
            if item.strip():
                out.append(item.strip())
    return out


@unittest.skipIf(False, "")
class TameQemuBook(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(BOOK_LINE, "no BOOKS item titled 'Tame The QEMU' in lua/config/docs.lua")
        self.assertIsNotNone(BOOK, "book directory not found for: %s" % BOOK_LINE)

    # ---- table of contents -------------------------------------------------
    def test_books_menu_title(self):
        t = re.search(r'title\s*=\s*"([^"]+)"', BOOK_LINE).group(1)
        self.assertTrue(t.startswith("Tame The QEMU"), t)

    def test_heading_tree(self):
        got = []
        for p in chapters():
            fence = False
            for line in open(p, encoding="utf-8"):
                if re.match(r"^\s*(`{3,}|~{3,})", line):
                    fence = not fence
                    continue
                m = None if fence else re.match(r"^(#{1,6}) (.*)$", line.rstrip("\n"))
                if m:
                    got.append((len(m.group(1)), norm(m.group(2))))
        want = [("%s %s" % (h["number"], h["title"])).strip() for h in TRUTH["headings"]]
        texts = [t for _, t in got]
        missing = [w for w in want if w not in texts]
        self.assertEqual(missing, [], "headings missing / misspelt")
        extra = [t for t in texts if t not in want and t != TRUTH["title"] and t != "Front Matter"]
        self.assertEqual(extra, [], "unexpected headings (figure labels, run-in /hw labels, captions ...)")
        order = [t for t in texts if t in want]
        self.assertEqual(order, want, "heading order / duplicates")
        lvl = {t: l for l, t in got if t in want}
        key = lambda h: ("%s %s" % (h["number"], h["title"])).strip()  # noqa: E731
        for h in TRUTH["headings"]:
            if "." in h["number"]:
                sec = [x for x in TRUTH["headings"] if x["number"] == h["number"].split(".")[0]][0]
                self.assertEqual(lvl[key(h)], lvl[key(sec)] + 1, "level of " + key(h))
        secs = {lvl[key(h)] for h in TRUTH["headings"] if "." not in h["number"]}
        self.assertEqual(len(secs), 1, "sections (and References) not all at one level")

    def test_section_picker(self):
        names = [re.sub(r"^\d{3} ", "", os.path.basename(p)[:-3]) for p in chapters()]
        secs = [("%s %s" % (h["number"], h["title"])).strip() for h in TRUTH["headings"] if "." not in h["number"]]
        listed = [n for n in names if n in secs]
        self.assertEqual(listed, secs, "chapter files (the section picker) must list every section in order: %r" % names)
        other = [n for n in names if n not in secs]
        self.assertLessEqual(len(other), 1, "unexpected chapter files: %r" % other)

    def test_title_and_author(self):
        t = book_text()
        self.assertIn(TRUTH["title"], norm(t))
        self.assertIn(TRUTH["author"], t)
        self.assertRegex(t, r"`dcauquil@quarkslab\.com`|<dcauquil@quarkslab\.com>|\(mailto:dcauquil@quarkslab\.com\)")

    # ---- body ---------------------------------------------------------------
    def test_every_prose_block_present_once_in_order(self):
        got = [norm(b) for b in blocks(book_text())]
        pos, missing, dup, disorder = -1, [], [], []
        for b in TRUTH["blocks"]:
            w = norm(b)
            idx = [i for i, g in enumerate(got) if g == w]
            if not idx:
                missing.append(w[:100])
                continue
            if len(idx) > 1:
                dup.append(w[:80])
            if idx[0] < pos:
                disorder.append(w[:80])
            pos = max(pos, idx[0])
        self.assertEqual(missing[:SHOW], [], "%d prose blocks missing or altered" % len(missing))
        self.assertEqual(dup, [], "duplicated blocks")
        self.assertEqual(disorder, [], "blocks out of reading order")

    def test_inline_code_spans(self):
        t = book_text()
        ok_alt = {"dcauquil@quarkslab.com": "<dcauquil@quarkslab.com>", "ObjectClass)": "`ObjectClass`)"}
        miss = [c for c in TRUTH["inline_code"] if "`%s`" % c not in t and ok_alt.get(c, "\0") not in t]
        self.assertEqual(miss, [], "inline code spans lost")

    def test_emphasis(self):
        t = strip_fences(book_text())
        miss = [e for e in TRUTH["emphasis"]
                if "*%s*" % e not in t and "_%s_" % e not in t and not e.startswith("Listing") and not e.startswith("Fig.")]
        self.assertEqual(miss[:SHOW], [], "%d italic spans lost" % len(miss))

    def test_bold(self):
        t = book_text()
        for b in ["Abstract.", "/hw", "/qom and /qobject", "/target", "SAMD21", "W25Q16", "SYSCTRL", "GCLK",
                  "to understand why it has been implemented this way"]:
            self.assertIn("**%s**" % b, t)

    def test_no_furniture(self):
        bad, seen = [], {}
        for p in chapters():
            for n, line in enumerate(strip_fences(open(p, encoding="utf-8").read()).split("\n"), 1):
                s = line.strip()
                if s in TRUTH["running_heads"]:
                    seen[s] = seen.get(s, 0) + 1
                    if seen[s] > 1:  # the title / author line itself is allowed once
                        bad.append("%s:%d running head %r" % (os.path.basename(p), n, s))
                if re.fullmatch(r"\d{1,2}", s):
                    bad.append("%s:%d folio %r" % (os.path.basename(p), n, s))
                if s in TRUTH["figure_labels"]:
                    bad.append("%s:%d figure label %r" % (os.path.basename(p), n, s))
        self.assertEqual(bad[:SHOW], [])

    def test_no_broken_characters(self):
        t = book_text()
        for ch, name in [("\ufb01", "fi lig"), ("\ufb02", "fl lig"), ("\ufb00", "ff lig"), ("\ufb03", "ffi lig"),
                         ("\ufffd", "U+FFFD"), ("\u21aa", "wrap arrow"), ("\u2192", "arrow"), ("\u00ad", "soft hyphen")]:
            self.assertNotIn(ch, t, name)
        prose = strip_fences(t)
        self.assertEqual(re.findall(r"\w*[a-z]- [a-z]{2,}", prose)[:SHOW], [], "hyphenation split left in prose")
        self.assertEqual(re.findall(r"<[a-z]+[ >][^\n]{0,40}", prose)[:SHOW], [], "raw HTML")

    # ---- code ---------------------------------------------------------------
    def test_listings_byte_exact(self):
        t = book_text()
        fs = fences(t)
        bodies = ["\n".join(l.expandtabs(8).rstrip() for l in body) for _, body, _ in fs]
        self.assertEqual(len(fs), len(TRUTH["listings"]), "number of fenced blocks")
        bad = []
        for i, L in enumerate(TRUTH["listings"]):
            want = "\n".join(L["lines"])
            if want not in bodies:
                bad.append("Listing %s (p%d)" % (L["n"] or L["key"], L["page"]))
        self.assertEqual(bad, [], "listings not byte-exact")

    def test_listing_languages_and_order(self):
        fs = fences(book_text())
        bodies = ["\n".join(l.expandtabs(8).rstrip() for l in body) for _, body, _ in fs]
        pos, bad = -1, []
        for L in TRUTH["listings"]:
            want = "\n".join(L["lines"])
            if want not in bodies:
                continue
            i = bodies.index(want)
            if fs[i][0] not in L["langs"]:
                bad.append("Listing %s lang %r not in %r" % (L["n"] or L["key"], fs[i][0], L["langs"]))
            if i < pos:
                bad.append("Listing %s out of order" % (L["n"] or L["key"]))
            pos = i
        self.assertEqual(bad, [])

    def test_listing_captions(self):
        lines = book_text().split("\n")
        fs = fences("\n".join(lines))
        bodies = ["\n".join(l.expandtabs(8).rstrip() for l in body) for _, body, _ in fs]
        bad = []
        for L in TRUTH["listings"]:
            if not L["n"]:
                continue
            want = "\n".join(L["lines"])
            if want not in bodies:
                bad.append("Listing %d: code missing" % L["n"])
                continue
            _, body, start = fs[bodies.index(want)]
            near = lines[max(0, start - 3):start] + lines[start + len(body) + 2:start + len(body) + 5]
            cap = [norm(x) for x in near if re.search(r"Listing\W*%d\b" % L["n"], x)]
            if not cap:
                bad.append("Listing %d: no caption next to the code" % L["n"])
            elif not cap[0].endswith(norm(L["caption_md"])):
                bad.append("Listing %d: caption %r" % (L["n"], cap[0]))
        self.assertEqual(bad, [])

    # ---- figures, footnotes, references -----------------------------------
    def test_figures(self):
        prose = strip_fences(book_text()).split("\n")
        bad = []
        for F in TRUTH["figures"]:
            hit = [i for i, x in enumerate(prose) if re.search(r"(Fig\.|Figure)\W*%d\b" % F["n"], x)
                   and norm(F["caption_md"]) in norm(x)]
            if not hit:
                bad.append("Fig. %d caption missing" % F["n"])
                continue
            i = hit[0]
            ctx = "\n".join(prose[max(0, i - 4):i + 4])
            if not re.search(r"!\[[^\]]*\]\([^)]+\)|\]\([^)]*\.(png|jpe?g|svg|pdf)[^)]*\)", ctx):
                bad.append("Fig. %d has no image/link next to its caption" % F["n"])
        self.assertEqual(bad, [])

    def test_footnote(self):
        t = book_text()
        self.assertRegex(t, r"available on Github ?\[\^1\] with test", "footnote 1 anchor after 'Github'")
        self.assertRegex(t, r"(?m)^\[\^1\]: <?https://github\.com/quarkslab/sstic-tame-the-qemu>?\s*$")

    def test_references(self):
        t = book_text()
        m = re.search(r"(?m)^#+ References\s*$", t)
        self.assertIsNotNone(m, "References heading")
        refs = t[m.end():]
        bad = []
        for n, url in TRUTH["references"].items():
            line = [l for l in refs.split("\n") if re.match(r"^\s*(?:[-*+]\s+)?(\\?\[%s\\?\]|%s\.)\s" % (n, n), l)]
            if not line:
                bad.append("[%s] entry missing" % n)
                continue
            if "<%s>" % url not in line[0] and "](%s)" % url not in line[0]:
                bad.append("[%s] URL not a clickable %s" % (n, url))
        self.assertEqual(bad, [])
        self.assertNotRegex(t, r"https? ?: ?/ / ", "URL with typeset spaces")

    # ---- lint ----------------------------------------------------------------
    def test_docs_lint_must_be_zero(self):
        with tempfile.TemporaryDirectory() as d:
            js = os.path.join(d, "lint.json")
            r = subprocess.run([sys.executable, os.path.join(TOOLS, "docs_lint.py"), "--site", BOOK, "--json", js],
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
