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
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))  # nvim config root
DOCS = os.path.join(ROOT, "Resources", "docs")
TRUTH = json.load(open(os.path.join(HERE, "fixtures", "book_tame_qemu", "truth.json"), encoding="utf-8"))
SHOW = 15


def find_book():
    """Locate the book through the BOOKS table in docs.lua (title 'Tame the (Q)emu')."""
    key, line = None, None
    for l in open(os.path.join(ROOT, "lua", "config", "docs.lua"), encoding="utf-8"):
        m = re.search(r'\{\s*module\s*=\s*"[^"]*",\s*key\s*=\s*"([^"]+)"', l)
        if m:
            key = m.group(1)
        if re.search(r'title\s*=\s*"Tame the \(Q\)emu', l, re.I):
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
    s = re.sub(r"\[\[(\d+)\]\]\([^)]*\)", r"[\1]", s)  # ruling-1 citation [[N]](target)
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


def norm_md(s):
    """Block text with its markdown emphasis/code kept; links reduced to their text,
    citation links to their [N] label, list markers dropped, whitespace collapsed."""
    s = re.sub(r"\\\[\[(\d+)\]\([^)]*\)\\\]", r"[\1]", s)
    s = re.sub(r"\[\\\[(\d+)\\\]\]\([^)]*\)", r"[\1]", s)
    s = re.sub(r"\[\[(\d+)\]\]\([^)]*\)", r"[\1]", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\((?:[^()]|\([^)]*\))*\)", r"\1", s)
    s = re.sub(r"\s*\[\^1\]", "[^1]", s)
    s = re.sub(r"^\s*(?:[-+*]\s+)?(?:(?:\d+\.|\\?\[\d+\\?\])(?=\s))?\s*", "", s)
    return re.sub(r"\s+", " ", s).strip()


# the only accepted deviations from the PDF's markup (see REVIEW.md)
MD_ALT = {"`dcauquil@quarkslab.com`": "<dcauquil@quarkslab.com>", "`ObjectClass)`": "`ObjectClass`)"}


@unittest.skipIf(False, "")
class TameQemuBook(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(BOOK_LINE, "no BOOKS item titled 'Tame the (Q)emu' in lua/config/docs.lua")
        self.assertIsNotNone(BOOK, "book directory not found for: %s" % BOOK_LINE)

    # ---- table of contents -------------------------------------------------
    def test_books_menu_title(self):
        t = re.search(r'title\s*=\s*"([^"]+)"', BOOK_LINE).group(1)
        # the owner's title (2026-12-01)
        self.assertEqual("Tame the (Q)emu: debug firmware on custom emulated board (SSTIC 2024)", t)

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

    def test_prose_markup_exact(self):
        """Every block with its italics, bold, code spans, citations and footnote mark."""
        got = [norm_md(b) for b in blocks(book_text())]
        bad = []
        for b in TRUTH["blocks"]:
            w = norm_md(b)
            alts = [w] + [w.replace(k, v) for k, v in MD_ALT.items() if k in w]
            if not any(a in got for a in alts):
                bad.append(w[:120])
        self.assertEqual(bad[:SHOW], [], "%d blocks differ in markup" % len(bad))

    def test_citations_link_to_references(self):
        t = book_text()
        prose = strip_fences(t)
        self.assertEqual(re.findall(r"(?<![\\\[])\[\d{1,2}\](?!\()", prose), [], "bare [N] (the viewer hides the brackets)")
        want = sorted(int(n) for b in TRUTH["blocks"] if not re.match(r"\[\d+\] ", b)
                      for n in re.findall(r"\[(\d+)\]", re.sub(r"`[^`]*`", "", b)))
        # Ruling 1's house form [[N]](target) is the only accepted form (the viewer's _delink escapes the
        # visible [N] so it shows "Avatar2[1]"); escaped variants are refused.
        self.assertEqual(re.findall(r"\\\[\[\d+\]\([^)]*\)\\\]|\[\\\[\d+\\\]\]\([^)]*\)", prose)[:SHOW], [],
                         "citations must use ruling 1's [[N]](target)")
        links = [(a, ta, "", "") for a, ta in re.findall(r"\[\[(\d+)\]\]\(([^)]*)\)", prose)]
        got = []
        anc = {}
        for f in glob.glob(os.path.join(BOOK, "*.anc")):
            for row in open(f, encoding="utf-8"):
                k, _, ln = row.rstrip("\n").partition("\t")
                anc[(os.path.basename(f)[:-4] + ".md", k)] = int(ln)
        bad = []
        for a, ta, b, tb in links:
            n, target = int(a or b), ta or tb
            got.append(n)
            fn, _, frag = target.replace("%20", " ").partition("#")
            ln = anc.get((fn, frag))
            if ln is None:
                bad.append("[%d] -> %s: no anchor" % (n, target))
                continue
            line = open(os.path.join(BOOK, fn), encoding="utf-8").read().split("\n")[ln - 1]
            if not re.match(r"^\s*(?:[-*+]\s+)?(?:%d\.|\\?\[%d\\?\])\s" % (n, n), line):
                bad.append("[%d] -> %s line %d is %r" % (n, target, ln, line[:40]))
        self.assertEqual(sorted(got), want, "citation links")
        self.assertEqual(bad, [])

    def test_citations_on_screen(self):
        """What the real viewer buffer holds (docs_dump.lua page: the delinked lines). A visible [N]
        must be escaped there (\\[N\\], the escape is concealed); a bare [N] is concealed by
        treesitter's markdown_inline as a shortcut link and shows as a glued digit."""
        import shutil
        if not shutil.which("nvim"):
            self.skipTest("nvim not installed")
        want = {}
        for b in TRUTH["blocks"]:
            if re.match(r"\[\d+\] ", b):
                continue
            for w, n in re.findall(r"(\w+)\*?\[(\d+)\]", re.sub(r"`[^`]*`", "", b)):
                want[(w, n)] = want.get((w, n), 0) + 1
        seen, bare = {}, []
        with tempfile.TemporaryDirectory() as d:
            for p in chapters():
                if "References.md#ref-" not in open(p, encoding="utf-8").read():
                    continue
                out = tempfile.mkdtemp(dir=d)
                subprocess.run(["nvim", "--headless", "-l", os.path.join(TOOLS, "docs_dump.lua"), "page", p, BOOK, out],
                               capture_output=True, timeout=120, cwd=ROOT)
                shown = [f for f in glob.glob(os.path.join(out, "pages", "*.md")) if not f.endswith(".src.md")]
                self.assertTrue(shown, "no viewer dump for " + p)
                buf = open(shown[0], encoding="utf-8").read()
                for w, n in re.findall(r"(\w+)\*?\\\[(\d+)\\\]", buf):
                    seen[(w, n)] = seen.get((w, n), 0) + 1
                bare += [os.path.basename(p) + ": " + m for m in re.findall(r"\w+\*?(?<!\\)\[\d+\](?!\()", strip_fences(buf))]
        self.assertEqual(bare, [], "bare [N] in the viewer buffer (concealed on screen)")
        self.assertEqual(seen, want, "citations as the viewer shows them")

    def test_caption_markup_exact(self):
        t = book_text()
        bad = []
        for F in TRUTH["figures"]:
            # ruling 23: the label as the PDF sets it, bold
            if "**Fig. %d.** %s" % (F["n"], F["caption_md"]) not in t:
                bad.append("Fig. %d caption" % F["n"])
            for alt in re.findall(r"!\[([^\]]*)\]\([^)]*p0*%d-[^)]*\)" % F["page"], t):
                if norm(F["caption_md"]) in alt:
                    bad.append("Fig. %d alt repeats the caption" % F["n"])
        for L in TRUTH["listings"]:
            if L["n"] and not re.search(r"(?m)^\*\*Listing %d\.\*\* %s$" % (L["n"], re.escape(L["caption_md"])), t):
                bad.append("Listing %d caption" % L["n"])
        self.assertEqual(bad, [])

    def test_heading_markup(self):
        self.assertRegex(book_text(), r"(?m)^#+ 10\.1 Connecting the QEMU console to our \*SERCOM0\* interface$")

    def test_superscript_ruling_19(self):
        self.assertIn("SPI or I^(2)C Flash", book_text())

    def test_internal_links(self):
        """The PDF's 66 GoTo links ("listing N", "Fig N", "figure N", "see 5.2", "Section 8"): same
        sequence, label = target number, and each anchor lands on that listing / figure / heading."""
        want = [(x["kind"], x["n"]) for x in TRUTH["internal_links"]]
        got, bad = [], []
        lst = {str(L["n"]): "\n".join(L["lines"]) for L in TRUTH["listings"] if L["n"]}
        heads = {h["number"]: "%s %s" % (h["number"], h["title"]) for h in TRUTH["headings"] if h["number"]}
        for p in chapters():
            text = strip_fences(open(p, encoding="utf-8").read())
            for label, href, kind, num in re.findall(r"(?<!!)\[([\d.]+)\]\(([^)#]*)#(listing|fig|section)-([\d.]+)\)", text):
                got.append((kind, label))
                if label != num:
                    bad.append("%s label %s -> #%s-%s" % (os.path.basename(p), label, kind, num))
                fn = os.path.join(BOOK, urllib.parse.unquote(href)) if href else p
                anc = {}
                if os.path.exists(fn[:-3] + ".anc"):
                    for row in open(fn[:-3] + ".anc", encoding="utf-8"):
                        k, _, ln = row.rstrip("\n").partition("\t")
                        anc[k] = int(ln)
                ln = anc.get("%s-%s" % (kind, num))
                if ln is None or not os.path.exists(fn):
                    bad.append("%s: #%s-%s has no anchor in %s" % (os.path.basename(p), kind, num, os.path.basename(fn)))
                    continue
                lines = open(fn, encoding="utf-8").read().split("\n")
                at = lines[ln - 1]
                if kind == "listing":
                    body = []
                    for l in lines[ln:]:
                        if l.startswith("```"):
                            break
                        body.append(l.expandtabs(8).rstrip())
                    ok = at.startswith("```") and "\n".join(body) == lst.get(num)
                elif kind == "fig":
                    ok = at.startswith("![Fig. %s]" % num) or at.startswith(("*Fig. %s.*" % num, "**Fig. %s.**" % num))
                else:
                    ok = re.match(r"^#+ (.*)$", at) is not None and norm(at.lstrip("#")) == heads.get(num)
                if not ok:
                    bad.append("%s: #%s-%s lands on %r" % (os.path.basename(p), kind, num, at[:50]))
        self.assertEqual(got, want, "internal link sequence")
        self.assertEqual(bad[:SHOW], [])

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
            m = re.search(r"escapes by character: (.*)", r.stdout)
            # ruling 13 (2026-12-01): no escape at all; the italic identifier qdev_prop_set*() is a
            # code span, and the ruling-1 citation form [[N]](target) needs none
            self.assertIn(m.group(1).strip() if m else "", ("", "none"), "backslash escapes in prose")


class TameQemuFinalReview(unittest.TestCase):
    """Defects found by the final independent review (2026-12-01), each checked
    against the PDF (pdftoppm render + mutool stext fonts)."""

    def setUp(self):
        self.assertIsNotNone(BOOK, "book directory not found")

    def test_r13_no_escape_backslash_in_prose(self):
        """Ruling 13: no markdown escape backslash on disk outside code.  PDF p.3:
        'various qdev_prop_set*() functions' (italic identifier).  Expected the
        identifier as a code span `qdev_prop_set*()`; actual (003 2 The QEMU Object
        Model.md:13) '*qdev_prop_set\\*()*'."""
        bad = []
        for p in chapters():
            fence = False
            for i, line in enumerate(open(p, encoding="utf-8"), 1):
                if re.match(r"^\s*(`{3,}|~{3,})", line):
                    fence = not fence
                    continue
                if fence:
                    continue
                prose = re.sub(r"`[^`]*`", "", line)
                if "\\" in prose:
                    bad.append("%s:%d: %s" % (os.path.basename(p), i, line.strip()[:120]))
        self.assertEqual(bad, [], "escape backslashes visible on disk (ruling 13)")

    def test_r13_qdev_prop_set_is_code_span(self):
        t = open(os.path.join(BOOK, "003 2 The QEMU Object Model.md"), encoding="utf-8").read()
        self.assertTrue("various `qdev_prop_set*()` functions" in t,
                        "003 2 The QEMU Object Model.md:13 expected `qdev_prop_set*()` as a code span, got %r"
                        % re.search(r"various (\S+) functions", t).group(1))

    def test_ctrl_o_after_citation_gd_returns_to_citation(self):
        """Real book, headless viewer: 002 1 Introduction.md:15 'Android Emulator[3]'
        gd -> 015 References.md:5 (ok).  Expected: one <C-o> returns to
        002 1 Introduction.md line 15.  Actual (tmux, 2026-12-01): the first <C-o>
        lands on 015 References.md:1 (the anchor jump's jumplist entry at the top of
        the new page), a second <C-o> is needed.  Viewer (docs.lua M._page_jump)."""
        sys.path.insert(0, HERE)
        from test_docs_page_nav import LUA, run
        intro = os.path.join(BOOK, "002 1 Introduction.md")
        refs = os.path.join(BOOK, "015 References.md")
        r = run(LUA + r"""
local a, b = %s, %s
d._open(a) wait_page(a)
local ln = find("Android Emulator[3]")
put(ln, "[3]") local col = vim.api.nvim_win_get_cursor(0)[2] key("gd") wait_page(b) vim.wait(300)
local at = { vim.b.docs_src, vim.api.nvim_win_get_cursor(0)[1] }
key("<C-o>") vim.wait(800)
io.stdout:write(vim.json.encode({ ln = ln, col = col, at = at, back = { vim.b.docs_src, vim.api.nvim_win_get_cursor(0)[1], vim.api.nvim_win_get_cursor(0)[2] } }))
""" % (json.dumps(intro), json.dumps(refs)), DOCS)
        self.assertEqual([refs, 5], r["at"], r)
        # the exact line and column of the citation (coordinator, 2026-12-01)
        self.assertEqual([intro, r["ln"], r["col"]], r["back"], "one <C-o> after gd to a reference: %s" % r)

    def test_fig5_does_not_split_the_list(self):
        """PDF p.11-12: '...QEMU already provides the following components:' is ONE
        two-item list (Cortex-M0+ CPU; M25P80 SPI Flash); Fig. 5 is a float at the
        top of p.12.  Expected: both items in one list, Fig. 5 after it.  Actual
        (004 3 Methodology.md:34-39): item 1, Fig. 5 + caption, item 2 (two lists)."""
        t = open(os.path.join(BOOK, "004 3 Methodology.md"), encoding="utf-8").read()
        self.assertRegex(t, r"(?m)^- A Cortex-M0\+ ARM CPU[^\n]*\n- A compatible SPI Flash",
                         "004 3 Methodology.md:34-39 list split by Fig. 5")

    def test_raster_figures_keep_source_resolution(self):
        """Fig. 7 (p.38, MPLabX listing screenshot, embedded 831x439) and Fig. 10
        (p.41, datasheet table, embedded 1034x307) are re-rendered at 110 dpi and
        quantised to 64 colours: 493x264 / 493x154 px, their small text is barely
        legible.  Expected: at least the embedded image's width.  Converter
        (pdf2md.render_png dpi=110)."""
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("PIL")
        want = {"tame-the-qemu-sstic-2024-p038-79-93.png": 831, "tame-the-qemu-sstic-2024-p041-79-93.png": 1034}
        bad = []
        for name, w in want.items():
            p = os.path.join(BOOK, "media", name)
            if not os.path.exists(p):
                cand = glob.glob(os.path.join(BOOK, "media", "*-p%s-*" % name.split("-p")[1][:3]))
                p = cand[0] if cand else p
            got = Image.open(p).size[0] if os.path.exists(p) else 0
            if got < w:
                bad.append("%s: %d px wide, embedded source %d px" % (os.path.basename(p), got, w))
        self.assertEqual(bad, [], "figures below the PDF's own image resolution")


if __name__ == "__main__":
    unittest.main()
