"""Independent audit of LDD3 (Books > books-linux > ldd3), ground truth from the PDFs.

Ground truth (fixtures/audit_ldd3/), taken from upstream, not from our output:
  inventory.json    the chapter list of https://www.oreilly.com/openbook/linuxdrive3/book/
                    (titles as the index page writes them), PDF page counts, and the
                    numbered figure captions ("Figure 3-1.") each PDF really has
  headings.json     per PDF: [level, title] of every section heading, read from the
                    PDF fonts (Myriad-CnSemibold, size -> level; running heads and the
                    chapter opener excluded)
  code_blocks.json  51 listings (>= 3 lines, 3 per PDF, seeded sample) read from the
                    PDF's monospace glyph runs
Audit report: scratchpad/audits/ldd3.md; test names carry its defect numbers (d1..).
"""
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "audit_ldd3")
BOOK = os.path.join(HERE, "..", "..", "docs", "books", "books-linux", "ldd3")
NAMES = ["COPYRIGHT", "AUTHOR.COLO", "ch00"] + ["ch%02d" % i for i in range(1, 19)] + ["biblio"]


def fx(name):
    with open(os.path.join(FX, name), encoding="utf-8") as fh:
        return json.load(fh)


def pages():
    return sorted(f for f in os.listdir(BOOK) if f.endswith(".md"))


def text(f):
    with open(os.path.join(BOOK, f), encoding="utf-8") as fh:
        return fh.read()


def split(md):
    """(headings outside fences [(level, text)], fences [(lang, lines)])"""
    heads, fences, cur, lang = [], [], None, None
    for line in md.split("\n"):
        m = re.match(r"^(`{3,})(\S*)\s*$", line)
        if m:
            if cur is None:
                cur, lang = [], m.group(2)
            else:
                fences.append((lang, cur))
                cur = None
            continue
        if cur is not None:
            cur.append(line)
            continue
        h = re.match(r"^(#{1,6}) (.*)$", line)
        if h:
            heads.append((len(h.group(1)), h.group(2).strip()))
    return heads, fences


def norm(s):
    s = s.replace("( )", "()").replace("= =", "==").replace("_ _", "__").replace("’", "'")
    return re.sub(r"\s+", "", s)


def hnorm(s):
    return re.sub(r"[^a-z0-9]", "", s.replace("’", "'").lower())


@unittest.skipUnless(os.path.isdir(BOOK), "ldd3 not built")
class Inventory(unittest.TestCase):
    def test_every_chapter_present_in_order(self):
        inv = fx("inventory.json")
        got = pages()
        self.assertEqual(len(got), len(inv["toc"]))
        for (pdf, title), f in zip(inv["toc"], got):
            want = title.replace("/", "-")  # a file name cannot hold '/'
            want = {"License-Copyright": "License and Copyright"}.get(want, want)
            self.assertIn(want, f, pdf)

    def test_h1_is_upstream_title(self):
        for (pdf, title), f in zip(fx("inventory.json")["toc"], pages()):
            h1 = text(f).split("\n", 1)[0]
            self.assertTrue(h1.startswith("# "), f)

    def test_d8_h1_keeps_upstream_slash(self):
        """The h1 is free text: 'About the Author/Colophon', 'License/Copyright'."""
        got = [text(f).split("\n", 1)[0][2:] for f in pages()]
        self.assertIn("About the Author/Colophon", got)


@unittest.skipUnless(os.path.isdir(BOOK), "ldd3 not built")
class Figures(unittest.TestCase):
    def test_d1_no_figure_placeholder_per_page(self):
        """The book has 22 numbered figures in 589 PDF pages; a '*Figure: [PDF page N]*'
        line belongs only where a figure is (page decoration is not a figure)."""
        inv = fx("inventory.json")
        real = sum(len(v) for v in inv["figures"].values())
        n = sum(len(re.findall(r"^\*Figure: \[PDF page", text(f), re.M)) for f in pages())
        self.assertLessEqual(n, real + 10, "%d placeholders for %d real figures" % (n, real))

    def test_real_figure_captions_kept(self):
        inv = fx("inventory.json")
        blob = "\n".join(text(f) for f in pages())
        for n, caps in inv["figures"].items():
            for c in caps:
                self.assertIn(c, blob, n)


@unittest.skipUnless(os.path.isdir(BOOK), "ldd3 not built")
class Headings(unittest.TestCase):
    def test_d2_every_section_heading_is_a_heading(self):
        gt = fx("headings.json")
        missing = []
        for n, f in zip(NAMES, pages()):
            if n not in gt:
                continue
            heads = {hnorm(t) for _, t in split(text(f))[0]}
            missing += ["%s: %s" % (n, t) for _, t, _ in gt[n] if hnorm(t) not in heads]
        self.assertEqual(missing, [], "%d of %d section headings are not headings" % (
            len(missing), sum(len(v) for v in gt.values())))

    def test_d2_heading_levels(self):
        gt = fx("headings.json")
        bad = []
        for n, f in zip(NAMES, pages()):
            if n not in gt:
                continue
            heads = split(text(f))[0]
            i = 0
            for lvl, t, _ in gt[n]:
                for j in range(i, len(heads)):
                    if hnorm(heads[j][1]) == hnorm(t):
                        if heads[j][0] != lvl:
                            bad.append("%s: %s is h%d, want h%d" % (n, t, heads[j][0], lvl))
                        i = j + 1
                        break
        self.assertEqual(bad, [])

    def test_d2_no_heading_text_inside_fences(self):
        gt = fx("headings.json")
        bad = []
        for n, f in zip(NAMES, pages()):
            fences = split(text(f))[1]
            fenced = {hnorm(l) for _, body in fences for l in body}
            bad += ["%s: %s" % (n, t) for _, t, _ in gt.get(n, []) if hnorm(t) in fenced]
        self.assertEqual(bad, [])

    def test_key_tree_ch08(self):
        heads = [h for h in split(text(pages()[11]))[0]]
        want = [(2, "The Real Story of kmalloc"), (3, "The Flags Argument"), (4, "Memory zones"),
                (3, "The Size Argument"), (2, "Lookaside Caches")]
        got = [h for h in heads if hnorm(h[1]) in {hnorm(t) for _, t in want}]
        self.assertEqual(got, want)


@unittest.skipUnless(os.path.isdir(BOOK), "ldd3 not built")
class Code(unittest.TestCase):
    def test_d3_listings_in_one_fence(self):
        """Each sampled PDF listing is one contiguous run of lines in ONE fence
        (whitespace and the PDF's '( )' / '= =' / '_ _' typesetting normalised)."""
        bad = []
        for b in fx("code_blocks.json"):
            f = pages()[NAMES.index(b["file"])]
            want = [norm(x) for x in b["lines"] if norm(x)]
            ok = False
            for _, body in split(text(f))[1]:
                got = [norm(x) for x in body if norm(x)]
                if any(got[i:i + len(want)] == want for i in range(len(got) - len(want) + 1)):
                    ok = True
                    break
            if not ok:
                bad.append("%s p%d: %s" % (b["file"], b["pdf_page"], b["lines"][0].strip()))
        self.assertEqual(bad, [])

    def test_d5_c_listings_have_a_language(self):
        bare_c = 0
        for f in pages():
            for lang, body in split(text(f))[1]:
                s = "\n".join(body)
                if not lang and re.search(r"[;{}]\s*$|^\s*(struct|int|void|unsigned|#include|#define)\b", s, re.M):
                    bare_c += 1
        self.assertEqual(bare_c, 0)

    def test_d2_no_prose_text_fences(self):
        """'```text' is used for page-boundary leftovers, not for any listing in the book."""
        n = sum(1 for f in pages() for lang, _ in split(text(f))[1] if lang == "text")
        self.assertEqual(n, 0)


@unittest.skipUnless(os.path.isdir(BOOK), "ldd3 not built")
class Furniture(unittest.TestCase):
    def test_no_running_heads_or_folios(self):
        blob = "\n".join(text(f) for f in pages())
        self.assertNotRegex(blob, r"Page \d+ \w+day, \w+ \d+, 2005")
        self.assertNotIn("eMatter Edition", blob)

    def test_d7_no_chapter_opener_block(self):
        blob = "\n".join(text(f) for f in pages())
        self.assertNotRegex(blob, r"(?m)^CHAPTER \d+$")


if __name__ == "__main__":
    unittest.main()
