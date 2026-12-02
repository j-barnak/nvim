#!/usr/bin/env python3
"""PDF -> markdown for the :Docs library (books and single pages).

    pdf2md.py book  <src.pdf> <out-dir> [--chapters MAP] [--url U] [--split-pages N]
                                                  chapter book, NNN Title.md; with
                                                  --split-pages a top-level entry longer
                                                  than N pages is split into its sections
    pdf2md.py page  <src.pdf> [--title T] [--url U] [--kind paper|slides]
    pdf2md.py pages [--only SUBSTR] [--list]      every PDF page of the library
    pdf2md.py text  [--title T] < pdftotext-output   repair pass, no PDF at hand

Why not pdftotext. Its output is a picture of the page in characters: running
heads and folios sit in the body, the two columns of a paper are interleaved or
cut mid-sentence, a figure is a scatter of its labels, a footnote lands in the
middle of the sentence above it, a listing gets spaces where the typesetter
left gaps (`#!/ usr/bin/env`, `(check -sat)`) and loses the underscore TeX draws
as a rule (`mem lower`). None of that can be repaired from the text alone,
because the information that tells body from furniture is geometry and fonts.

So this reads the PDF through MuPDF (pdf_extract.js, run by `mutool run`):
every text run with its font, size, baseline and per-character x positions, and
the bounding box of every painted path and image. From that:

  furniture   a line in the top or bottom margin whose text (digits folded)
              repeats on other pages at the same height, and bare folios at a
              page edge, are dropped. Rotated text (arXiv stamps) is dropped.
  columns     per page, a gutter no line crosses, with real columns of text on
              both sides, splits the page; lines that span the gutter (title,
              wide figure captions) cut it into bands. Reading order is band by
              band, column by column.
  figures     painted paths and images are clustered; text inside a cluster
              that is a drawing (not a listing frame, not table rules) is the
              drawing's labels and is dropped, the caption stays and points at
              the PDF page (books get the region rendered into media/).
  footnotes   text under a footnote rule, or small text at the foot of a column
              that opens with a note number, leaves the flow and becomes GFM
              footnotes; superscript numbers that match become `[^n]`, other
              superscripts become `^n` (2^64 stays 2^64).
  headings    from the PDF outline (title and position), else from numbered
              bold/large lines.
  code        runs of monospace lines become fenced blocks; columns come from
              the x positions on the listing's own character grid, so tokens
              are not split and indentation is exact; wrap glyphs are removed
              and the wrapped line rejoined; TeX's rule underscores come back.
  paragraphs  lines are joined, hyphenation undone (checked against the
              document's own vocabulary), split URLs rejoined, paragraphs that
              run over a column or page break continued.
  tables      rows of aligned cells become a pipe table when the columns are
              clean, else a fenced text block that keeps the alignment.
  contents    printed tables of contents / figure lists (dot leaders) go.

Sources are fetched by URL into ~/.cache/nvim/docs-html/pdf/ and never stored
in the repository. Needs mutool (MuPDF) and, for book figures, pdftocairo.
"""
import collections
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.normpath(os.path.join(HERE, "..", "docs"))
CACHE = os.path.join(DOCS, ".webcache")
PDFCACHE = os.path.expanduser("~/.cache/nvim/docs-html/pdf")
UA = "docs-freeze/1.0"

MONO_RE = re.compile(
    r"mono|courier|typewriter|consol|cmtt|cmsltt|cmitt|cmvtt|lmtt|sftt|inconsolata|menlo|"
    r"firacode|fira ?mono|sourcecode|lettergothic|andale|nimbusmon|txtt|pcr|zi4|bera ?mono|"
    r"dejavusansm|ubuntumono|lucidacons|lucidasanstypewriter|luximono|terminal|"
    r"\btt\d|[-+]tt\b|prestige|ocr-?[ab]\b|monaco|hack-|iosevka|jetbrains|plex ?mono|"
    r"cascadia|robotomono|spacemono|anonymous|droid ?sans ?mono|notomono|nimbusmonl|"
    r"cmuty|cmutt|texgyrecursor|cour", re.I)
BOLD_RE = re.compile(r"bold|black|heavy|semibold|demi|cmbx|cmssbx|-bd|medi\b|\.b\b|bx\d", re.I)
ITAL_RE = re.compile(r"ital|obli|cmti|cmsl|-it\b|slant", re.I)
MATH_RE = re.compile(r"cmmi|cmsy|cmex|msam|msbm|math|symbol|mtsy|rsfs|eufm|stmary|txsy|pxsy|lasy|wasy", re.I)
LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
             "ﬅ": "st", "ﬆ": "st"}
BULLETS = "•◦▪▫‣●○■□⁃∙·➢➔▶►♦❖✓✔✗−–—*-"
CAPTION_RE = re.compile(r"^(Figure|Fig\.|Table|Listing|Algorithm|Algo\.|Code|Program|Example|Lst\.)\s*((?:[A-Z][-.])?\d+|[IVXLC]+)([-.]\d+)*\s*[:.–—|-]", re.I)
CAPTION_START = re.compile(r"^(Figure|Fig\.|Table|Listing|Algorithm|Algo\.)\s*((?:[A-Z][-.])?\d+|[IVXLC]+)([-.]\d+)*\b", re.I)


def die(msg):
    sys.stderr.write("pdf2md: %s\n" % msg)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
class Span:
    __slots__ = ("font", "flags", "size", "y", "text", "xs", "mono", "bold", "ital", "sup")

    def __init__(self, font, flags, size, y, text, xs):
        self.font = font.split("+", 1)[-1]
        self.flags = flags
        self.size = size
        self.y = y
        self.text = text
        self.xs = xs
        self.mono = False
        self.bold = "b" in flags or bool(BOLD_RE.search(self.font))
        self.ital = ("i" in flags or bool(ITAL_RE.search(self.font))) and not MATH_RE.search(self.font)
        self.sup = 0


class Seg:
    """One baseline run of text as MuPDF found it."""
    __slots__ = ("x0", "y0", "x1", "y1", "spans", "page", "drop")

    def __init__(self, x0, y0, x1, y1, page):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.spans = []
        self.page = page
        self.drop = False

    @property
    def text(self):
        return "".join(s.text for s in self.spans)

    @property
    def size(self):
        best, n = 0, -1
        for s in self.spans:
            k = len(s.text.strip())
            if k > n:
                best, n = s.size, k
        return best

    @property
    def base(self):
        best, n = 0, -1
        for s in self.spans:
            k = len(s.text.strip())
            if k > n:
                best, n = s.y, k
        return best


class Page:
    __slots__ = ("n", "w", "h", "segs", "gfx", "figs", "rules", "frames", "notes_y", "links", "jumps")

    def __init__(self, n, w, h):
        self.n, self.w, self.h = n, w, h
        self.segs, self.gfx = [], []
        self.figs, self.rules, self.frames = [], [], []
        self.links = []
        self.jumps = []             # internal links: (x0, y0, x1, y1, page, y, name)


def clean_text(t):
    out = []
    for ch in t:
        if ch in LIGATURES:
            out.append(LIGATURES[ch])
        elif ch == "­":
            out.append("-")
        elif ch in "           ":
            out.append(" ")
        elif ch in "​‌‍⁠﻿":
            continue
        elif ord(ch) < 32 and ch != "\t":
            out.append("\x00")
        elif 0xE000 <= ord(ch) <= 0xF8FF:
            # Symbol-font private use: bullets, arrows, check marks; a
            out.append("•")            # bullet is the only safe reading at a line start
        else:
            out.append(ch)
    return "".join(out)


def extract(pdf, first=None, last=None):
    """Run pdf_extract.js; return (outline, pages)."""
    cmd = ["mutool", "run", os.path.join(HERE, "pdf_extract.js"), pdf]
    if first:
        cmd += [str(first), str(last or first)]
    try:
        res = subprocess.run(cmd, capture_output=True, check=False)
    except FileNotFoundError:
        die("mutool (MuPDF) is needed")
    data = res.stdout.decode("utf-8", "replace")
    if "\nP\t" not in "\n" + data:
        die("mutool read no pages from %s: %s" % (pdf, res.stderr.decode("utf-8", "replace")[-300:]))
    outline, pages, page, seg = [], [], None, None
    for row in data.split("\n"):
        if not row:
            continue
        c = row.split("\t")
        k = c[0]
        if k == "S" and seg is not None:
            try:
                text = json.loads(c[5])
            except ValueError:
                continue
            xs = [int(v) / 10.0 for v in c[6].split(",")] if c[6] else []
            raw = clean_text(text)
            if len(raw) != len(text):
                # ligature expansion changed the length: spread the x positions
                nx, j = [], 0
                for ch in text:
                    rep = LIGATURES.get(ch)
                    x0 = xs[j] if j < len(xs) else 0
                    x1 = xs[j + 1] if j + 1 < len(xs) else x0
                    if rep:
                        # keep the letters in order at the glyph's origin
                        for q in range(len(rep)):
                            nx.append(x0 + 0.01 * q)
                    elif ch in "​‌‍⁠﻿":
                        pass
                    else:
                        nx.append(x0)
                    j += 1
                nx.append(xs[-1] if xs else 0)
                xs = nx
            if re.search(r"dingbat|wingding|webding", c[1], re.I):
                # an ornament font: whatever letter it is coded as, it is a bullet
                raw = re.sub(r"\S", "•", raw)
            seg.spans.append(Span(c[1], c[2], float(c[3]), float(c[4]), raw, xs))
        elif k == "L" and page is not None:
            seg = None
            if abs(float(c[5]) - 1) > 0.05 or abs(float(c[6])) > 0.05:
                continue            # rotated text: stamps, axis labels
            seg = Seg(float(c[1]), float(c[2]), float(c[3]), float(c[4]), page.n)
            page.segs.append(seg)
        elif k == "G" and page is not None:
            x0, y0, x1, y1 = float(c[2]), float(c[3]), float(c[4]), float(c[5])
            page.gfx.append((c[1], x0, y0, x1, y1, c[6] if len(c) > 6 else ""))
        elif k == "K" and page is not None and len(c) >= 6:
            page.links.append((float(c[1]), float(c[2]), float(c[3]), float(c[4]), c[5]))
        elif k == "J" and page is not None and len(c) >= 8:
            page.jumps.append((float(c[1]), float(c[2]), float(c[3]), float(c[4]), int(c[5]), float(c[6]),
                               re.sub(r"[^\w.%@-]", "", c[7])))
        elif k == "P":
            page = Page(int(c[1]), float(c[2]), float(c[3]))
            pages.append(page)
            seg = None
        elif k == "O":
            outline.append((int(c[1]), int(c[2]), float(c[3]), c[4].strip()))
    for p in pages:
        keep = []
        for s in p.segs:
            s.spans = [sp for sp in s.spans if sp.text]
            if not s.spans or not s.text.replace("\x00", "").strip():
                continue
            if s.x1 < 0 or s.x0 > p.w or s.y1 < 0 or s.y0 > p.h:
                continue
            keep.append(s)
        p.segs = keep
    return outline, pages


# ---------------------------------------------------------------------------
# Document model
# ---------------------------------------------------------------------------
class Row:
    """Segs on one baseline inside one column, left to right."""
    __slots__ = ("segs", "x0", "y0", "x1", "y1", "page", "left", "right", "kind", "level",
                 "text", "size", "mono", "bold", "base", "wide", "colid", "note")

    def __init__(self, segs):
        self.segs = sorted(segs, key=lambda s: s.x0)
        self.x0 = min(s.x0 for s in segs)
        self.x1 = max(s.x1 for s in segs)
        main = max(segs, key=lambda s: (len(s.text.strip()), s.size))
        self.y0, self.y1 = main.y0, main.y1
        self.base = main.base
        self.page = segs[0].page
        self.left = self.right = 0.0
        self.kind = ""
        self.level = 0
        self.size = main.size
        self.text = ""
        self.mono = False
        self.bold = False
        self.wide = False
        self.colid = None
        self.note = None


class Doc:
    def __init__(self, pdf, url="", kind="", first=None, last=None):
        self.pdf, self.url, self.kind = pdf, url, kind
        self.outline, self.pages = extract(pdf, first, last)
        if first and first > 1:
            self.outline = extract(pdf, 1, 1)[0]
        self.mono_fonts = set()
        self.body = 10.0
        self.vocab = collections.Counter()
        self.media = None           # (dir, relative prefix) when figures are rendered
        self.media_files = []
        self.hvocab = collections.Counter()
        self.slug = "doc"
        self._fonts()
        if not self.kind:
            self.kind = self._guess_kind()
        for p in self.pages:
            self._underscores(p)
        self._furniture()
        self._graphics()

    # -- fonts ---------------------------------------------------------------
    def _fonts(self):
        sizes = collections.Counter()
        adv = collections.defaultdict(list)
        for p in self.pages:
            for s in p.segs:
                for sp in s.spans:
                    n = len(sp.text.strip())
                    sizes[round(sp.size * 2) / 2.0] += n
                    if len(adv[sp.font]) < 4000 and len(sp.xs) == len(sp.text) + 1:
                        for i, ch in enumerate(sp.text):
                            if ch not in " \x00" and i + 1 < len(sp.text) and sp.text[i + 1] != " ":
                                adv[sp.font].append((ch, (sp.xs[i + 1] - sp.xs[i]) / sp.size))
        if sizes:
            self.body = sizes.most_common(1)[0][0]
        for font, lst in adv.items():
            if MONO_RE.search(font):
                self.mono_fonts.add(font)
                continue
            if MATH_RE.search(font) or len(lst) < 60:
                continue
            ws = [w for _, w in lst]
            chars = {c for c, _ in lst}
            med = statistics.median(ws)
            if med > 0.3 and len(chars) >= 12 and {"i", "m"} & chars and \
                    sum(1 for w in ws if abs(w - med) < 0.02) >= 0.97 * len(ws):
                self.mono_fonts.add(font)
        for p in self.pages:
            for s in p.segs:
                for sp in s.spans:
                    sp.mono = sp.font in self.mono_fonts
        # the body size is the text font's, not a listing's
        prose = collections.Counter()
        for p in self.pages:
            for s in p.segs:
                for sp in s.spans:
                    if not sp.mono:
                        prose[round(sp.size * 2) / 2.0] += len(sp.text.strip())
        if prose:
            self.body = prose.most_common(1)[0][0]
        # vocabulary for de-hyphenation: words seen whole
        for p in self.pages:
            for s in p.segs:
                words = s.text.split()
                if words and words[-1].endswith("-"):
                    words = words[:-1]          # a hyphenated fragment
                for w in words[1:] if len(words) > 1 else words:
                    w = w.strip(".,;:!?()[]{}\"'“”‘’")
                    if re.match(r"^[A-Za-z]+(-[A-Za-z]+)+$", w):
                        parts = w.lower().split("-")
                        self.hvocab[w.lower()] += 1
                        for k in range(len(parts) - 1):
                            self.hvocab[parts[k] + "-" + parts[k + 1]] += 1
                    for x in re.findall(r"[A-Za-z]+", w):
                        self.vocab[x.lower()] += 1

    def _guess_kind(self):
        if not self.pages:
            return "paper"
        land = sum(1 for p in self.pages if p.w > p.h * 1.15)
        if land >= 0.6 * len(self.pages):
            return "slides"
        return "paper"

    # -- TeX underscores -----------------------------------------------------
    def _underscores(self, p):
        """TeX draws `\\_` as a rule, so the text has a gap where an underscore
        is. A thin short rule sitting on a baseline inside a text run is one."""
        rules = [g for g in p.gfx if g[0] in "FS" and (g[4] - g[2]) < 1.2 and 1.5 <= (g[3] - g[1]) <= 9]
        if not rules:
            return
        used = set()
        for s in p.segs:
            for sp in s.spans:
                if len(sp.xs) != len(sp.text) + 1:
                    continue
                for gi, g in enumerate(rules):
                    if gi in used:
                        continue
                    gy = (g[2] + g[4]) / 2
                    if not (sp.y - 1.0 <= gy <= sp.y + sp.size * 0.3):
                        continue
                    if g[1] < sp.xs[0] - 0.5 or g[3] > sp.xs[-1] + sp.size:
                        continue
                    # the character slot the rule occupies
                    gx = (g[1] + g[3]) / 2
                    idx = None
                    for i in range(len(sp.text)):
                        if sp.xs[i] - 0.6 <= gx <= sp.xs[i + 1] + 0.6 and sp.text[i] == " ":
                            idx = i
                            break
                    if idx is not None:
                        sp.text = sp.text[:idx] + "_" + sp.text[idx + 1:]
                        used.add(gi)
                        continue
                    for i in range(1, len(sp.text) + 1):
                        if sp.xs[i - 1] <= g[1] + 0.8 and (i == len(sp.text) or sp.xs[i] >= g[3] - 0.8) \
                                and g[1] >= sp.xs[i] - 0.8 - (g[3] - g[1]) - 1:
                            if i <= len(sp.text) and abs(sp.xs[i] - g[1]) < 1.2 or \
                                    (i < len(sp.text) and sp.xs[i] >= g[3] - 0.8 and sp.xs[i] - g[3] < 1.5):
                                at = i
                                sp.text = sp.text[:at] + "_" + sp.text[at:]
                                sp.xs.insert(at, g[1])
                                used.add(gi)
                            break
        p.gfx = [g for g in p.gfx if not any(g is rules[i] for i in used)]

    # -- furniture -------------------------------------------------------------
    @staticmethod
    def _fold(t):
        t = re.sub(r"\d+", "0", t)
        t = re.sub(r"\b[ivxlc]+\b", "0", t)
        return re.sub(r"\s+", " ", t).strip().lower()

    @staticmethod
    def _folio(t):
        t = t.strip()
        return bool(re.match(r"^[\W_]*(page\s+)?(\d{1,4}|[ivxlcdm]{1,7})(\s*(of|/)\s*\d+)?[\W_]*$", t, re.I)
                    or re.match(r"^[A-Z]?\d{0,2}[-–.]\d{1,3}$", t)
                    or re.match(r"^\d{1,4}\s*\|\s*.{0,60}$", t) or re.match(r"^.{0,60}\s*\|\s*\d{1,4}$", t))

    def _slide_marks(self):
        """A slide deck's watermark / footer can sit anywhere on the page
        (xairy.io down the side): a short line repeated at the same place on
        a good share of the slides goes."""
        np_ = len(self.pages)
        if np_ < 4:
            return
        seen = collections.defaultdict(set)
        for p in self.pages:
            for s in p.segs:
                t = s.text.strip()
                if 0 < len(t) <= 60:
                    seen[(self._fold(t), round(s.x0 / 8), round(s.y0 / 8))].add(p.n)
        common = {k for k, v in seen.items() if len(v) >= max(3, 0.3 * np_)}
        for p in self.pages:
            p.segs = [s for s in p.segs if (self._fold(s.text.strip()), round(s.x0 / 8), round(s.y0 / 8)) not in common]

    def _furniture(self):
        np_ = len(self.pages)
        if self.kind == "slides":
            self._slide_marks()
        if self.kind == "slides":
            zone_t, zone_b = 0.0, 0.90
        else:
            zone_t, zone_b = 0.12, 0.86
        cand = collections.defaultdict(set)
        rows_of = {}
        for p in self.pages:
            rows = group_rows(p.segs)
            rows_of[p.n] = rows
            for r in rows:
                t = " ".join(s.text.strip() for s in r.segs)
                zone = "t" if r.y1 < p.h * zone_t else ("b" if r.y0 > p.h * zone_b else "")
                if zone:
                    cand[(zone, self._fold(t), round(r.base / 4))].add(p.n)
                    cand[(zone, self._fold(t), round(r.base / 4) + 1)].add(p.n)
        need = 2 if np_ < 6 else max(3, int(0.12 * np_)) if np_ < 60 else 6
        # a running head that repeats one of the document's own section
        # titles (odd pages of the ELF spec) need only recur twice
        titles = {norm(strip_num(o[3])) for o in self.outline}
        # a heading the outline places on this very page is never furniture,
        # however many chapters open with the same "Introduction"
        own = {(o[1], norm(strip_num(o[3]))) for o in self.outline}
        for p in self.pages:
            rows = rows_of[p.n]
            drop = set()
            for edge in ("t", "b"):
                seq = rows if edge == "t" else rows[::-1]
                inner = 0
                for r in seq:
                    zone = "t" if r.y1 < p.h * zone_t else ("b" if r.y0 > p.h * zone_b else "")
                    if zone != edge and inner == 0 and self._folio(" ".join(s.text.strip() for s in r.segs)) and \
                            (r.y1 < p.h * 0.16 if edge == "t" else r.y0 > p.h * 0.82) and \
                            not any(sp.mono for s in r.segs for sp in s.spans):
                        drop.update(id(s) for s in r.segs)
                        continue
                    if zone != edge:
                        # the sat-smt style footer block sits above the bottom zone start
                        if edge == "b" and r.y0 > p.h * 0.80 and inner == 0:
                            t = " ".join(s.text.strip() for s in r.segs)
                            key = self._fold(t)
                            hit = sum(1 for q in self.pages if any(
                                self._fold(" ".join(s.text.strip() for s in rr.segs)) == key and abs(rr.base - r.base) < 6
                                for rr in rows_of[q.n][-8:])) if len(key) > 20 else 0
                            if hit >= max(need, 0.5 * np_):
                                drop.update(id(s) for s in r.segs)
                                continue
                        break
                    t = " ".join(s.text.strip() for s in r.segs)
                    if (p.n, norm(strip_num(t))) in own:
                        break
                    key = self._fold(t)
                    n = max(len(cand[(zone, key, round(r.base / 4))]), len(cand[(zone, key, round(r.base / 4) + 1)]))
                    if self._folio(t) and inner == 0:
                        drop.update(id(s) for s in r.segs)
                    elif n >= need and len(key) >= 1:
                        drop.update(id(s) for s in r.segs)
                    elif n >= 1 and norm(strip_num(re.sub(r"^\d{1,4}\s+|\s+\d{1,4}$", "", t))) in titles and \
                            len(norm(t)) >= 4 and \
                            (r.y1 < p.h * 0.075 or r.y0 > p.h * 0.925):
                        drop.update(id(s) for s in r.segs)
                    elif np_ >= 2 and re.search(r"(^|\s)([A-Z]?\d{1,4}([-–.]\d{1,3})?|[ivxlc]{1,6})$|"
                                                r"^([A-Z]?\d{1,4}([-–.]\d{1,3})?|[ivxlc]{1,6})\s", t) \
                            and len(cand[(zone, key, round(r.base / 4))]) >= 2:
                        drop.update(id(s) for s in r.segs)
                    else:
                        inner += 1
                        if inner >= 1:
                            break
            if drop:
                p.segs = [s for s in p.segs if id(s) not in drop]

    # -- graphics --------------------------------------------------------------
    def _graphics(self):
        """Cluster painted boxes into figures, table rules, listing frames."""
        for p in self.pages:
            boxes = []
            for k, x0, y0, x1, y1, col in p.gfx:
                w, h = x1 - x0, y1 - y0
                if w <= 0 and h <= 0:
                    continue
                if w > p.w * 0.92 and h > p.h * 0.92:
                    continue                      # page background
                if x1 < 0 or y1 < 0 or x0 > p.w or y0 > p.h:
                    continue
                boxes.append([k, x0, y0, x1, y1, col])
            if self.kind == "slides":
                continue
            # horizontal rules (tables, footnotes, header rules)
            hr = [b for b in boxes if (b[4] - b[2]) < 2.2 and (b[3] - b[1]) > 12]
            p.rules = [(b[1], b[2], b[3], b[4]) for b in hr]
            clusters = cluster_boxes(boxes, 7.0)
            for cl in clusters:
                x0 = min(b[1] for b in cl)
                y0 = min(b[2] for b in cl)
                x1 = max(b[3] for b in cl)
                y1 = max(b[4] for b in cl)
                w, h = x1 - x0, y1 - y0
                if w < 18 or h < 12:
                    # tiny: a bullet, a checkbox, an underline fragment, a glyph
                    continue
                has_img = any(b[0] == "I" for b in cl)
                inside = [s for s in p.segs if x0 - 2 <= (s.x0 + s.x1) / 2 <= x1 + 2 and y0 - 2 <= (s.y0 + s.y1) / 2 <= y1 + 2]
                hl = [b for b in cl if (b[4] - b[2]) < 2.2 and (b[3] - b[1]) > 12]
                vl = [b for b in cl if (b[3] - b[1]) < 2.2 and (b[4] - b[2]) > 8]
                other = [b for b in cl if b not in hl and b not in vl and
                         not ((b[3] - b[1]) > 0.85 * w and (b[4] - b[2]) > 0.85 * h)]
                nchar = sum(len(s.text) for s in inside)
                mono = sum(len(sp.text) for s in inside for sp in s.spans if sp.mono)
                if has_img:
                    p.figs.append([x0, y0, x1, y1, "draw"])
                    continue
                if not inside:
                    if len(cl) >= 3 and len(other) + len(vl) >= 2:
                        p.figs.append([x0, y0, x1, y1, "draw"])
                    continue
                if nchar and mono >= 0.6 * nchar:
                    # a listing's frame or its per-line shading
                    p.frames.append((x0, y0, x1, y1, "code"))
                    continue
                if len(hl) >= 2 and len(vl) >= 2 and len(other) <= 2:
                    # rules round text (a ruled table, a record layout): the
                    # text stays in the flow, where the table reader takes it
                    p.frames.append((x0, y0, x1, y1, "table"))
                    continue
                if not vl and len(other) <= 1:
                    continue                    # a table's horizontal rules
                if len(other) <= 2:
                    p.frames.append((x0, y0, x1, y1, "box"))
                    continue
                p.figs.append([x0, y0, x1, y1, "draw"])
            # merge overlapping figure boxes
            merged = True
            while merged:
                merged = False
                for i in range(len(p.figs)):
                    for j in range(i + 1, len(p.figs)):
                        a, b = p.figs[i], p.figs[j]
                        if a[0] - 10 < b[2] and b[0] - 10 < a[2] and a[1] - 10 < b[3] and b[1] - 10 < a[3]:
                            p.figs[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]),
                                         "draw" if "draw" in (a[4], b[4]) else a[4]]
                            del p.figs[j]
                            merged = True
                            break
                    if merged:
                        break


def cluster_boxes(boxes, gap):
    """Union boxes whose rectangles come within `gap` points of each other."""
    n = len(boxes)
    if n > 6000:
        # a page of thousands of strokes is one drawing (a plot); do not pair them
        return [boxes]
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    order = sorted(range(n), key=lambda i: boxes[i][1])
    active = []
    for i in order:
        b = boxes[i]
        active = [j for j in active if boxes[j][3] + gap >= b[1]]
        for j in active:
            c = boxes[j]
            if c[2] - gap <= b[4] and b[2] - gap <= c[4]:
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[ra] = rb
        active.append(i)
    out = collections.defaultdict(list)
    for i in range(n):
        out[find(i)].append(boxes[i])
    return list(out.values())


def group_rows(segs):
    """Segs sharing a baseline -> Row, top to bottom."""
    rows = []
    for s in sorted(segs, key=lambda s: (round(s.base), s.x0)):
        placed = False
        for r in rows[-6:]:
            if abs(r.base - s.base) <= 1.6 or (s.size < 0.8 * r.size and r.y0 - 1 <= (s.y0 + s.y1) / 2 <= r.y1 + 1
                                                 and min(abs(s.x0 - q.x1) for q in r.segs) < 3
                                                 or r.size < 0.8 * s.size and s.y0 - 1 <= (r.y0 + r.y1) / 2 <= s.y1 + 1
                                                 and min(abs(r.x0 - s.x1), abs(s.x0 - r.x1)) < 3):
                r.segs.append(s)
                placed = True
                break
        if not placed:
            r = Row([s])
            rows.append(r)
    out = [Row(r.segs) for r in rows]
    out.sort(key=lambda r: (r.base, r.x0))
    return out


# ---------------------------------------------------------------------------
# Columns and reading order
# ---------------------------------------------------------------------------
def find_gutter(p, segs):
    """x of the gap between two text columns, or None.

    A gutter is a vertical strip in the middle half of the page that (almost)
    no text line crosses, with real columns of text on both sides: many lines,
    each column's lines mostly wide (a table's narrow first column or a
    listing's line numbers do not count) and mostly flush with the column's
    own left edge."""
    body = [s for s in segs if len(s.text.strip()) > 1]
    if len(body) < 12:
        return None
    best = None
    lo, hi = int(p.w * 0.3), int(p.w * 0.7)
    for x in range(lo, hi + 1, 2):
        cross = 0
        left, right = [], []
        for s in body:
            if s.x0 < x - 1 and s.x1 > x + 1:
                cross += 1
            elif s.x1 <= x + 1:
                left.append(s)
            else:
                right.append(s)
        if len(left) < 6 or len(right) < 6:
            continue
        if cross > 0.12 * (len(left) + len(right)):
            continue
        key = (cross, -min(len(left), len(right)))
        if best is None or key < best[0]:
            best = (key, x, left, right)
    if best is None:
        return None
    _, x, left, right = best

    def column_like(side):
        wide = [s for s in side if s.x1 - s.x0 > p.w * 0.18]
        if len(wide) < 0.5 * len(side) or len(wide) < 5:
            return False
        x0s = collections.Counter(round(s.x0 / 3) for s in wide)
        flush = x0s.most_common(1)[0][1]
        return flush >= 0.35 * len(wide)
    # both sides must be real columns; one side of justified prose is
    # enough when the other holds a listing or a figure's labels (narrow
    # lines), since a single-column page has no prose that ends at the gutter
    cl, cr = column_like(left), column_like(right)
    if not (cl and cr) and not ((cl or cr) and min(len(left), len(right)) >= 8):
        return None
    # centre the cut in the empty strip around x
    l1 = max(s.x1 for s in left)
    r0 = min(s.x0 for s in right)
    if r0 > l1:
        x = (l1 + r0) / 2
    return x


def reading_chunks(p, segs, kind):
    """[(chunk_id, [segs])] in reading order: full-width bands top to bottom,
    each band's columns left to right."""
    if not segs:
        return []
    g = None if kind == "slides" else find_gutter(p, segs)
    if g is None:
        return [(0, segs)]
    items = sorted(segs, key=lambda s: (s.y0, s.x0))
    out, cur_l, cur_r, cur_w = [], [], [], []
    cid = [0]

    def flush_cols():
        for side in (cur_l, cur_r):
            if side:
                out.append((cid[0], list(side)))
                cid[0] += 1
        cur_l.clear()
        cur_r.clear()

    def flush_wide():
        if cur_w:
            out.append((cid[0], list(cur_w)))
            cid[0] += 1
            cur_w.clear()
    for s in items:
        wide = s.x0 < g - 1 and s.x1 > g + 1
        if wide:
            flush_cols()
            cur_w.append(s)
        else:
            if cur_w:
                # a narrow line on the same baseline as the wide one belongs
                # with it (a centred title split by MuPDF)
                if abs(s.y0 - cur_w[-1].y0) < 2:
                    cur_w.append(s)
                    continue
                flush_wide()
            (cur_l if s.x1 <= g + 1 else cur_r).append(s)
    flush_wide()
    flush_cols()
    return out


# ---------------------------------------------------------------------------
# Lines
# ---------------------------------------------------------------------------
class Tok:
    __slots__ = ("t", "mono", "sup", "uri", "bold", "cell", "ital")

    def __init__(self, t, mono=False, sup=0, uri=None, bold=False, cell=0, ital=False):
        self.t, self.mono, self.sup, self.uri, self.bold = t, mono, sup, uri, bold
        self.cell = cell
        self.ital = ital


def same_style(a, b):
    # (a subscript is written as plain text: "t" and its italic subscript "n"
    # are one run, not "*t**n*")
    return a.mono == b.mono and (a.sup == 1) == (b.sup == 1) and a.uri == b.uri and a.bold == b.bold \
        and a.ital == b.ital


class Line:
    __slots__ = ("row", "page", "chunk", "x0", "x1", "y0", "y1", "base", "size", "mono",
                 "bold", "chars", "text", "toks", "nsegs", "gaps", "kind", "level",
                 "colx0", "colx1", "note", "cells_x", "numonly")

    def __init__(self):
        self.kind = ""
        self.level = 0
        self.note = None


def row_chars(row, doc):
    """[(ch, x0, x1, span)] for a row, left to right, superscripts marked on
    their spans."""
    out = []
    for s in row.segs:
        for sp in s.spans:
            if sp.size < 0.86 * row.size and sp.text.strip():
                if sp.y < row.base - 0.14 * row.size:
                    sp.sup = 1
                elif sp.y > row.base + 0.14 * row.size:
                    sp.sup = -1
            n = len(sp.text)
            xs = sp.xs if len(sp.xs) == n + 1 else None
            for i, ch in enumerate(sp.text):
                if xs:
                    a, b = xs[i], xs[i + 1]
                else:
                    a = s.x0 + (s.x1 - s.x0) * i / max(1, n)
                    b = s.x0 + (s.x1 - s.x0) * (i + 1) / max(1, n)
                if ch == "\x00":
                    continue
                out.append((ch, a, b, sp))
    out.sort(key=lambda c: c[1])
    return out


def link_at(p, x, y):
    for (a, b, c, d, u) in p.links:
        if a - 1 <= x <= c + 1 and b - 1 <= y <= d + 1:
            return u
    for (a, b, c, d, pg, dy, name) in getattr(p, "jumps", ()):
        # (a footnote mark's own link is the footnote: [^n] handles it; the
        # rectangle is tight, so the "." before a mark stays outside)
        if a <= x <= c and b - 1 <= y <= d + 1 and not name.lower().startswith("hfootnote"):
            # an internal link: resolved to a chapter file and anchor by
            # book() (resolve_jumps); a page keeps it as text
            return "jump:%d:%d:%s" % (pg, int(dy), name or "-")
    return None


def make_line(row, p, doc, chunk):
    ln = Line()
    ln.row, ln.page, ln.chunk = row, p.n, chunk
    ln.x0, ln.x1, ln.y0, ln.y1, ln.base, ln.size = row.x0, row.x1, row.y0, row.y1, row.base, row.size
    chars = row_chars(row, doc)
    ln.chars = chars
    nonsp = [c for c in chars if not c[0].isspace()]
    # a listing's line number is often set in the text font: judge the line
    # by what follows it
    k = 0
    while k < len(nonsp) and nonsp[k][0].isdigit() and not nonsp[k][3].mono and k < 4:
        k += 1
    if 0 < k < len(nonsp) and nonsp[k][1] - nonsp[k - 1][2] > 0.2 * row.size:
        body = nonsp[k:]
    else:
        body = nonsp
    ln.numonly = 0 < k == len(nonsp)
    tot = len(body) or 1
    ln.mono = sum(1 for c in body if c[3].mono) / tot >= 0.85
    ln.bold = sum(1 for c in nonsp if c[3].bold) / tot >= 0.85
    segs = sorted(row.segs, key=lambda s: s.x0)
    ln.nsegs = len(segs)
    # cell gaps: a stretch of white wider than 1.5 em between two characters
    # (MuPDF keeps some table rows as one line, so the characters decide,
    # not its line boundaries); each token records the cell it falls in
    ln.gaps = []
    toks, prev = [], None
    cell = 0
    cells_x = [None]
    ymid = (row.y0 + row.y1) / 2
    for ch, a, b, sp in chars:
        if ch.isspace():
            if toks and not toks[-1].t.endswith(" "):
                toks[-1].t += " "
            continue
        if prev is not None:
            gap = a - prev[1]
            if gap > 1.2 * row.size and sp.sup != 1:
                ln.gaps.append((prev[1], a))
                cell += 1
                cells_x.append(a)
                if toks and not toks[-1].t.endswith(" "):
                    toks[-1].t += " "
            elif gap > 0.13 * row.size and toks and not toks[-1].t.endswith(" "):
                toks[-1].t += " "
        if cells_x[cell] is None:
            cells_x[cell] = a
        uri = link_at(p, (a + b) / 2, ymid)
        sup = sp.sup
        if toks and toks[-1].mono == sp.mono and toks[-1].sup == sup and toks[-1].uri == uri \
                and toks[-1].bold == sp.bold and toks[-1].ital == sp.ital and toks[-1].cell == cell:
            toks[-1].t += ch
        else:
            if toks and toks[-1].t.endswith(" ") and (toks[-1].mono != sp.mono or toks[-1].uri != uri):
                # keep the space outside the code span / link
                toks[-1].t = toks[-1].t[:-1]
                toks.append(Tok(" ", cell=toks[-1].cell))
            toks.append(Tok(ch, sp.mono, sup, uri, sp.bold, cell, sp.ital))
        prev = (a, b, sp)
    ln.cells_x = cells_x
    while toks and not toks[-1].t.strip():
        toks.pop()
    if toks:
        toks[-1].t = toks[-1].t.rstrip()
    while toks and not toks[0].t.strip():
        toks.pop(0)
    if toks:
        toks[0].t = toks[0].t.lstrip()
    ln.toks = toks
    ln.text = "".join(t.t for t in toks)
    return ln


def page_lines(doc, p):
    """Lines of one page in reading order (figure labels and furniture are
    already gone)."""
    segs = [s for s in p.segs if not s.drop]
    out = []
    for cid, chunk in reading_chunks(p, segs, doc.kind):
        rows = group_rows(chunk)
        lines = [make_line(r, p, doc, (p.n, cid)) for r in rows]
        lines = [l for l in lines if l.text.strip()]
        if not lines:
            continue
        # (a listing's bare line numbers sit left of the margin: not text)
        x0s = collections.Counter(round(l.x0) for l in lines if not l.mono and not l.numonly)
        if x0s:
            # the column's left margin: the most common start, or the leftmost
            # start shared by at least two lines
            cands = [x for x, n in x0s.items() if n >= 2] or list(x0s)
            colx0 = min(cands)
        else:
            colx0 = min(l.x0 for l in lines)
        x1s = sorted(l.x1 for l in lines)
        colx1 = x1s[int(len(x1s) * 0.9)] if len(x1s) > 3 else x1s[-1]
        for l in lines:
            l.colx0, l.colx1 = colx0, colx1
        out.extend(lines)
    return out


# ---------------------------------------------------------------------------
# Figures: drop their labels (pages keep them as a layout block)
# ---------------------------------------------------------------------------
def figure_text(doc, p):
    """Mark the text inside each figure box; return [(box, [segs])].

    Labels set beside a drawing (axis names, the addresses down the side of a
    memory map) belong to it too: a short line level with the drawing, within
    a quarter page of it, whose row holds nothing else."""
    figs = []
    gut = find_gutter(p, p.segs) if (doc.kind != "slides" and p.figs) else None

    def same_side(s, bx0, bx1):
        """A drawing inside one column takes nothing from the other."""
        if gut is None:
            return True
        if bx0 >= gut - 2:
            return s.x0 >= gut - 2
        if bx1 <= gut + 2:
            return s.x1 <= gut + 2
        return True
    for bi, box in enumerate(p.figs):
        x0, y0, x1, y1, fkind = box
        bx0, bx1 = x0, x1
        grow = True
        while grow:
            grow = False
            for s in p.segs:
                if s.drop:
                    continue
                cy = (s.y0 + s.y1) / 2
                if not (y0 - 3 <= cy <= y1 + 3):
                    continue
                if x0 - 2 <= s.x0 and s.x1 <= x1 + 2:
                    continue
                if not same_side(s, bx0, bx1):
                    continue
                t = s.text.strip()
                if len(t) > 40 or CAPTION_START.match(t):
                    continue
                dist = (x0 - s.x1) if s.x1 <= x0 + 2 else (s.x0 - x1)
                if dist > p.w * 0.25:
                    continue
                # nothing else long on the same baseline (that would be prose
                # wrapping round the figure)
                if any(o is not s and abs(o.base - s.base) < 2 and len(o.text.strip()) > 40 for o in p.segs):
                    continue
                x0, x1 = min(x0, s.x0), max(x1, s.x1)
                y0, y1 = min(y0, s.y0), max(y1, s.y1)
                grow = True
        # a title set on the drawing's top or bottom edge ("SAMD21" over the
        # boxes of a block diagram): short, over the drawing, touching it,
        # and in the drawing's own lettering, not the body text's size
        for s in p.segs:
            if s.drop or not same_side(s, bx0, bx1):
                continue
            t = s.text.strip()
            if not t or len(t) > 24 or CAPTION_START.match(t) or any(sp.mono for sp in s.spans) or \
                    re.search(r"https?://|www\.|\.(com|org|net)\b", t):
                continue
            # (much larger or much smaller than the text: a sub-figure's
            # "(a) Cut A ..." caption in a near-body size is text, not art)
            if not (s.size >= doc.body * 1.15 or s.size <= doc.body * 0.8) or re.match(r"^\(?[a-z]\)\s", t) \
                    or not (x0 - 2 <= (s.x0 + s.x1) / 2 <= x1 + 2):
                continue
            # (a line of a multi-line title or paragraph set just over a
            # drawing is not its label: another line in the same size runs on
            # beside it, outside the box)
            if any(q is not s and not q.drop and abs(q.size - s.size) < 0.6 and
                   min(abs(q.y0 - s.y1), abs(s.y0 - q.y1)) <= 0.8 * s.size and q.x1 > s.x0 and q.x0 < s.x1 and
                   not (x0 - 2 <= (q.x0 + q.x1) / 2 <= x1 + 2 and y0 - 2 <= (q.y0 + q.y1) / 2 <= y1 + 2)
                   for q in p.segs):
                continue
            if 0 <= y0 - s.y1 <= 0.6 * s.size or 0 <= s.y0 - y1 <= 0.6 * s.size or \
                    (s.y0 < y0 < s.y1) or (s.y0 < y1 < s.y1):
                y0, y1 = min(y0, s.y0), max(y1, s.y1)
        box = [x0, y0, x1, y1, fkind]
        p.figs[bi] = box
        inside = []
        for s in p.segs:
            cx, cy = (s.x0 + s.x1) / 2, (s.y0 + s.y1) / 2
            if x0 - 2 <= cx <= x1 + 2 and y0 - 2 <= cy <= y1 + 2:
                if CAPTION_START.match(s.text.strip()):
                    continue
                if not same_side(s, bx0, bx1):
                    continue
                if len(s.text.strip()) > 45 and not any(sp.mono for sp in s.spans) and \
                        abs(s.size - doc.body) < 0.6:
                    continue                # a line of the text beside the drawing
                inside.append(s)
        # a box holding mostly running prose is a framed paragraph, not a
        # drawing: keep its text in the flow
        prose = sum(len(s.text) for s in inside if (s.x1 - s.x0) > 0.5 * (x1 - x0) and len(s.text) > 40)
        allc = sum(len(s.text) for s in inside)
        if allc and prose > 0.6 * allc:
            continue
        for s in inside:
            s.drop = True
        figs.append((box, inside))
    # two drawings stacked with nothing at all between them (a legend over
    # its diagram) under one caption are one figure (in a book, where the
    # figure is rendered as an image; a page keeps each with its labels)
    merged = doc.media is not None
    while merged:
        merged = False
        figs.sort(key=lambda f: f[0][1])
        for a in range(len(figs) - 1):
            (ba, sa), (bb, sb) = figs[a], figs[a + 1]
            if bb[1] <= ba[3] or bb[0] >= ba[2] or ba[0] >= bb[2]:
                continue
            lo, hi = min(ba[0], bb[0]), max(ba[2], bb[2])
            between = [x for x in p.segs if not x.drop and ba[3] - 1 < (x.y0 + x.y1) / 2 < bb[1] + 1
                       and x.x1 > lo and x.x0 < hi]
            if between:
                continue
            box = [lo, ba[1], hi, bb[3], "draw" if "draw" in (ba[4], bb[4]) else ba[4]]
            figs[a:a + 2] = [(box, sa + sb)]
            if ba in p.figs:
                p.figs.remove(ba)
            if bb in p.figs:
                p.figs[p.figs.index(bb)] = box
            merged = True
            break
    return figs


def layout_block(segs, size=None):
    """Text of loose segments placed on a character grid (diagram labels,
    a table that is not clean enough for pipes)."""
    segs = [s for s in segs if s.text.replace("\ufffd", "").strip()]
    if not segs:
        return []
    size = size or statistics.median(s.size for s in segs)
    cw = size * 0.5
    x0 = min(s.x0 for s in segs)
    rows = group_rows(segs)
    out, lastbase = [], None
    for r in rows:
        if lastbase is not None and r.base - lastbase > size * 2.2:
            out.append("")
        lastbase = r.base
        line = ""
        for s in sorted(r.segs, key=lambda s: s.x0):
            col = int(round((s.x0 - x0) / cw))
            t = s.text.replace("\ufffd", "").strip()
            if len(line) > col - 1 and line:
                line += " "
            else:
                line = line.ljust(col)
            line += t
        out.append(line.rstrip())
    while out and not out[-1].strip():
        out.pop()
    return out


def numeric_soup(segs):
    toks = [w for s in segs for w in s.text.split()]
    if not toks:
        return True
    num = sum(1 for w in toks if re.match(r"^[-+]?[\d.,%]+[kKmMxX%]?$", w))
    return num >= 0.5 * len(toks)


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
HEADNUM = re.compile(r"^((?:\d{1,2})(?:\.\d{1,2}){0,4}|[A-Z](?:\.\d{1,2}){1,3}|[IVX]{1,5})\.?\s+(?=[A-Z(`'\"\w])")
UNNUMBERED_HEADS = re.compile(
    r"^(abstract|references|bibliography|acknowledge?ments?|appendix(\s+[a-z])?|"
    r"conclusions?|introduction|related work|index terms|keywords|availability|"
    r"contents|preface|glossary|summary|discussion|evaluation|background|"
    r"future work|limitations|ethics|disclaimer|foreword|notes)\.?$", re.I)
LIST_MARK = re.compile(r"^(?:([•◦▪▫‣●○■□⁃∙➢➔▶►♦❖✓✔✗–—*−-])\s+|(\(?\d{1,2}[.)])\s+(?=\S)|(\([a-z]\)|[a-z]\))\s+(?=\S))")
PAGENO = r"(?:[A-Z]?-?\d{1,4}(?:[-–.]\d{1,4})?|[ivxlcdm]{1,7})"
LEADERS = re.compile(r"(?:\.\s*){5,}\s*\.?" + PAGENO + r"\s*$|(?:\s\.){3,}\s*\.?" + PAGENO + r"\s*$", re.I)
TOC_HEAD = re.compile(r"^((abridged|brief|short|detailed) )?(table of )?contents$|^(list of )?(figures|tables|listings|algorithms)$", re.I)
REFS_HEAD = re.compile(r"^(references|bibliography|works cited|literature)\.?$", re.I)
TERMINAL = re.compile(r"[.!?:;”\"')\]]$")


def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


def strip_num(t):
    return re.sub(r"^\s*(?:(?i:chapter|section|part|appendix)\s+)?(?:\d+(?:\.\d+)*|[A-Z](?:\.\d+)*|[IVXLC]+)[.:]?\s+", "", t)


class Block:
    __slots__ = ("kind", "lines", "level", "page", "y", "x0", "x1", "data", "marker", "indent", "chunk", "gutter")

    def __init__(self, kind, line=None, **kw):
        self.kind = kind
        self.lines = [line] if line is not None else []
        self.level = kw.get("level", 0)
        self.page = line.page if line is not None else kw.get("page", 0)
        self.y = line.y0 if line is not None else kw.get("y", 0)
        self.x0 = line.x0 if line is not None else kw.get("x0", 0)
        self.x1 = line.x1 if line is not None else kw.get("x1", 0)
        self.chunk = line.chunk if line is not None else None
        self.data = kw.get("data")
        self.marker = kw.get("marker")
        self.indent = kw.get("indent", 0)
        self.gutter = None


class Note:
    __slots__ = ("page", "marker", "toks")

    def __init__(self, page, marker, toks):
        self.page, self.marker, self.toks = page, marker, toks


def note_marker(l, body):
    if not l.toks:
        return None
    t0 = l.toks[0]
    if t0.sup == 1 and re.match(r"^\s*(\d{1,3}|[*†‡§¶a-z])\s*$", t0.t):
        return t0.t.strip()
    m = re.match(r"^(\d{1,3}|[*†‡§¶])\s+\S", l.text)
    if m and l.size < body * 0.95 and not l.mono:
        return m.group(1)
    return None


def in_listing(p, l, above):
    """Is line l part of a listing rather than a footnote?  A listing set in
    the small footnote size, with its line numbers in a still smaller text
    font, makes every numbered line look like a note ("18" raised over
    "/**"): inside a listing's frame, or a code line under another code line,
    it is code."""
    if any(f[4] == "code" and f[0] - 2 <= l.x0 and l.x1 <= f[2] + 2 and f[1] - 2 <= l.y0 and l.y1 <= f[3] + 2
           for f in p.frames):
        return True
    return bool(l.mono and above is not None and (above.mono or above.numonly) and above.chunk == l.chunk)


def split_footnotes(doc, p, lines):
    """Footnotes leave the flow: small lines at the foot of a column that open
    with a note mark (under a footnote rule when there is one)."""
    out, notes = [], []
    by_chunk = collections.OrderedDict()
    for l in lines:
        by_chunk.setdefault(l.chunk, []).append(l)
    for ch, ls in by_chunk.items():
        i = len(ls) - 1
        while i >= 0 and ls[i].size <= doc.body * 0.93 and ls[i].y0 > p.h * 0.5:
            i -= 1
        cand = ls[i + 1:]
        j = None
        for k, l in enumerate(cand):
            if in_listing(p, l, cand[k - 1] if k else (ls[i] if i >= 0 else None)):
                continue
            if note_marker(l, doc.body):
                j = k
                break
        if j is None or (i >= 0 and cand and cand[j].size >= ls[i].size - 0.3 and cand[j].toks[0].sup != 1
                         and not any(r[1] > ls[i].y1 - 1 and r[3] < cand[j].y0 + 2 and r[2] - r[0] < p.w * 0.5
                                     for r in p.rules)):
            out.extend(ls)
            continue
        out.extend(ls[:i + 1] + cand[:j])
        cur = None
        for l in cand[j:]:
            m = note_marker(l, doc.body)
            if m:
                toks = [Tok(t.t, t.mono, 0 if k == 0 else t.sup, t.uri, t.bold, ital=t.ital) for k, t in enumerate(l.toks)]
                if l.toks[0].sup == 1:
                    toks = toks[1:]
                else:
                    toks[0].t = re.sub(r"^\s*(\d{1,3}|[*†‡§¶])\s+", "", toks[0].t)
                cur = Note(p.n, m, [toks])
                notes.append(cur)
            elif cur is not None:
                cur.toks.append(list(l.toks))
    return out, notes


class Builder:
    """Turns the pages of a Doc into blocks."""

    def __init__(self, doc, book=False):
        self.doc = doc
        self.book = book
        self.blocks = []
        self.notes = {}             # page -> [Note]
        self.figs = {}              # page -> [(box, segs)]
        self.outline = collections.defaultdict(list)
        for d, pg, y, t in doc.outline:
            self.outline[pg].append([d, y, t, False])
        self.pitch = {}
        self.head_sizes = collections.Counter()
        self.depth0 = min((o[0] for o in doc.outline), default=0)
        # level of a top outline entry: a book chapter is h1, a page's top
        # sections are h2 (its h1 is the page title)
        self.outline_base = 1 if book else 2

    # -- measurements --------------------------------------------------------
    def measure(self, all_lines):
        d = collections.defaultdict(list)
        for a, b in zip(all_lines, all_lines[1:]):
            if a.chunk == b.chunk and abs(a.size - b.size) < 0.3:
                delta = b.base - a.base
                if 0.8 * a.size < delta < 2.2 * a.size:
                    d[round(a.size * 2) / 2].append(delta)
        self.pitch = {k: statistics.median(v) for k, v in d.items() if v}

    def pitch_of(self, size):
        k = round(size * 2) / 2
        if k in self.pitch:
            return self.pitch[k]
        return size * 1.2

    # -- heading tests ---------------------------------------------------------
    def outline_heading(self, l, nxt):
        ents = self.outline.get(l.page, [])
        if not ents:
            return None
        lt = norm(strip_num(l.text))
        lfull = norm(l.text)
        if not lfull:
            return None
        for e in ents:
            if e[3]:
                continue
            d, y, t = e[0], e[1], e[2]
            tn = norm(strip_num(t))
            tf = norm(t)
            if not tn:
                continue
            if y > 0 and abs(y - l.y0) > 60 and abs(y - l.base) > 60:
                # MuPDF's destination y is the top of the heading (or a bit
                # above it); far away means another line with the same words
                if not (lt == tn and (l.bold or l.size > self.doc.body * 1.1)):
                    continue
            lvl = d - self.depth0 + self.outline_base
            if lt == tn or lfull == tf or (lt and lt == tf):
                e[3] = True
                return (lvl, 1)
            if nxt is not None and len(lt) >= 6 and tn.startswith(lt) and \
                    norm(strip_num(l.text + " " + nxt.text)) == tn:
                e[3] = True
                return (lvl, 2)
        return None

    def heuristic_heading(self, l, prev, nxt):
        t = l.text.strip()
        if l.mono or len(t) > 110 or len(t) < 2 or t.endswith((",", "-", ";")):
            return None
        if l.gaps:
            return None                     # a table's header row
        if CAPTION_RE.match(t) or LEADERS.search(t):
            return None
        big = l.size >= self.doc.body * 1.12
        if not (l.bold or big):
            return None
        if not re.search(r"[A-Za-z]{2}", t):
            return None
        pitch = self.pitch_of(l.size)
        gap_above = prev is None or prev.chunk != l.chunk or (l.base - prev.base) > pitch * 1.25 \
            or abs(prev.size - l.size) > 0.8
        if not gap_above:
            return None
        # a bold paragraph runs on in bold across full lines
        if nxt is not None and nxt.chunk == l.chunk and abs(nxt.size - l.size) < 0.3 and nxt.bold == l.bold \
                and (nxt.base - l.base) <= pitch * 1.25 and l.x1 > l.colx1 - 2 * l.size and not big:
            return None
        num = HEADNUM.match(t)
        if num:
            comps = len(re.findall(r"\d+|[A-Z](?=\.)|^[IVX]+", num.group(1)))
            if re.match(r"^\d{3,}", t) or re.match(r"^\d+\.\d+\s*[A-Za-z]{0,3}$", t):
                return None
            # "1990 was" / "2 GB of" are not headings: need a capitalised word
            # after the number and no sentence punctuation at the end
            if t.endswith(".") and len(t.split()) > 6:
                return None
            if not (l.bold or big):
                return None
            lvl = comps + (0 if self.book else 1)
            # a book's "1 Introduction" is a level above its "1.1 ...": both
            # used to come out h2 when the outline did not name them
            return max(1 if self.book else 2, min(6, lvl))
        if UNNUMBERED_HEADS.match(t):
            return 2
        if t.endswith(".") or t.endswith(":") and not big:
            return None
        if len(t.split()) > 12:
            return None
        # unnumbered: rank by size (not when the PDF has a real outline: its
        # headings come from there, and a big bold line is a title page's)
        if len(self.doc.outline) >= 10:
            return None
        self.head_sizes[round(l.size * 2) / 2] += 1
        return ("size", l.size)

    # -- the main pass ---------------------------------------------------------
    def run(self, pages):
        doc = self.doc
        all_lines, page_of = [], {}
        per_page = []
        for p in pages:
            figs = figure_text(doc, p)
            self.figs[p.n] = figs
            lines = page_lines(doc, p)
            lines = self.drop_toc(p, lines)
            lines, notes = split_footnotes(doc, p, lines)
            self.notes[p.n] = notes
            per_page.append((p, lines))
            all_lines.extend(lines)
        self.measure(all_lines)
        cur = None
        for p, lines in per_page:
            start = len(self.blocks)
            cur = self.classify(p, lines, cur)
            self.place_figures(p, start)
        self.finish()
        return self.blocks

    def drop_toc(self, p, lines):
        lead = sum(1 for l in lines if LEADERS.search(l.text))
        head = any(TOC_HEAD.match(l.text.strip()) for l in lines)
        numend = sum(1 for l in lines if re.search(r"\s\d{1,4}\s*$", l.text))
        toc_page = lead >= 3 or (head and numend >= 3) or \
            (getattr(self, "_prev_toc", False) and (numend >= 0.5 * max(1, len(lines)) or len(lines) <= 3))
        if toc_page and not head and not getattr(self, "_prev_toc", False) and self.doc.outline:
            # dot leaders that do not list the document's own sections are a
            # glossary or an acronym list: keep the entries, drop the leaders
            titles = {norm(strip_num(o[3])) for o in self.doc.outline}
            ents = [l for l in lines if LEADERS.search(l.text)]
            hits = sum(1 for l in ents if norm(strip_num(LEADERS.sub("", l.text))) in titles)
            if hits < 0.3 * len(ents):
                self._prev_toc = False
                for l in ents:
                    cut = LEADERS.search(l.text).start()
                    keep, acc = [], 0
                    for t in l.toks:
                        if acc >= cut:
                            break
                        piece = t.t[:cut - acc]
                        acc += len(t.t)
                        t.t = piece
                        keep.append(t)
                    l.toks = [t for t in keep if t.t]
                    if l.toks:
                        l.toks[-1].t = l.toks[-1].t.rstrip()
                    l.text = "".join(t.t for t in l.toks)
                    l.kind = "entry"
                return lines
        self._prev_toc = toc_page
        if not toc_page:
            return lines
        # a contents / list-of-figures page holds nothing else worth keeping:
        # its entries, its own headings, part titles with no page number
        if lead >= 3 or head:
            first = min((l.y0 for l in lines if TOC_HEAD.match(l.text.strip())), default=0)
            # (an entry that wraps leaves a line with no number: everything
            # below the contents heading goes)
            return [l for l in lines if l.y1 < first - 1 and not TOC_HEAD.match(l.text.strip())
                    and not re.search(r"\s\d{1,4}\s*$", l.text)]
        return []                       # a contents page carried over from the last

    def aligns(self, blk, l):
        """Does line l start words on the inner column anchors of table blk?"""
        xs = [x for t in blk.lines for x in t.cells_x[1:] if x is not None]
        if len(xs) < 2:
            return False
        anchors = sorted(set(round(x) for x in xs))
        starts, prev_b, ws = [], None, True
        for ch, a, b, sp in l.chars:
            if ch.isspace():
                ws = True
                continue
            if prev_b is not None and a - prev_b > 0.13 * l.size:
                ws = True
            if ws:
                starts.append(a)
            ws = False
            prev_b = b
        return any(abs(a - x) < 3 for a in starts[1:] for x in anchors) and \
            abs(l.x0 - min(t.x0 for t in blk.lines)) < 4

    def new(self, kind, l, **kw):
        b = Block(kind, l, **kw)
        self.blocks.append(b)
        if kind == "h":
            # under a References / Bibliography heading each "[n] ..." entry
            # is an item of its own
            self.in_refs = bool(REFS_HEAD.match(strip_num(l.text.strip())))
        return b

    def para_break(self, a, b, blk, c=None):
        """Does line b start a new paragraph after line a?  (c: the line
        after b, to tell a first-line indent from a hanging indent)"""
        if a.page != b.page and self.doc.kind == "slides":
            return True                     # a slide never runs on to the next
        if a.chunk != b.chunk:
            # column or page break: carry on only mid-sentence
            if re.search(r"[a-z]-$", a.text) and re.match(r"[a-z]", b.text):
                return False
            if TERMINAL.search(a.text.rstrip()) and not a.text.rstrip().endswith("-"):
                return True
            if b.x0 > b.colx0 + 0.7 * b.size and blk.kind != "li":
                return True
            return False
        pitch = self.pitch_of(a.size)
        if b.base - a.base > pitch * 1.4 or b.base - a.base < -1:
            return True
        if abs(a.size - b.size) > 1.0:
            return True
        if re.search(r"[a-z]-$", a.text) and re.match(r"[a-z]", b.text):
            return False                    # a word hyphenated across the lines
        if blk.kind == "li":
            tx = blk.indent
            if getattr(self, "in_refs", False) and re.match(r"^\[[\w+.-]{1,12}\]\s", b.text) and \
                    re.match(r"^\[[\w+.-]{1,12}\]\s", blk.lines[0].text):
                return True                 # the next bibliography entry
            if abs(b.x0 - tx) <= 3 or b.x0 > tx:
                return False
            return True
        if re.search(r"[a-z]-$", a.text) and re.match(r"[a-z]", b.text):
            return False                    # a word hyphenated across the lines
        if b.x0 > a.x0 + 0.6 * b.size and re.match(r"^\[\w{1,12}\]\s", blk.lines[0].text) and \
                not re.match(r"^\[\w{1,12}\]\s", b.text):
            return False                    # a reference entry's hanging lines
        if b.colx0 + 0.6 * b.size < b.x0 < b.colx0 + 4 * b.size and a.x0 <= b.colx0 + 0.6 * b.size:
            # a hanging indent (a reference list, a definition) keeps the
            # following lines indented too; a paragraph's first line does not
            hanging = c is not None and c.chunk == b.chunk and abs(c.x0 - b.x0) < 2 and \
                c.base - b.base <= self.pitch_of(b.size) * 1.4
            if not hanging:
                return True
        if b.toks and b.toks[0].bold and not b.bold and len(b.toks) > 1 and \
                TERMINAL.search(a.text.rstrip()) and not a.bold:
            return True                     # a run-in bold heading opens a paragraph
        if a.x1 < a.colx1 - 4 * a.size and re.search(r"[.:!?”\"]$", a.text.rstrip()):
            return True
        return False

    def classify(self, p, lines, cur):
        doc = self.doc
        n = len(lines)
        i = 0
        while i < n:
            l = lines[i]
            prev = lines[i - 1] if i else None
            nxt = lines[i + 1] if i + 1 < n else None
            t = l.text.strip()
            # artwork / figure-file ids printed beside a drawing ("OSD1983")
            if re.match(r"^[A-Z]{2,5}\d{3,5}[a-z]?$", t) and not l.mono and l.size <= doc.body * 1.05:
                i += 1
                continue
            # chapter opener line ("Chapter 10") right above an outline heading
            if re.match(r"^(chapter|part|appendix)\s+[\dA-Z]+[.:]?$", t, re.I) and nxt is not None:
                oh = self.outline_heading(nxt, lines[i + 2] if i + 2 < n else None)
                if oh:
                    d, used = oh
                    cur = self.new("h", nxt, level=d)
                    for k in range(1, used):
                        cur.lines.append(lines[i + 1 + k])
                    i += 1 + used
                    cur = None
                    continue
            if t in ("•", "◦", "▪", "■", "●", "–") and nxt is not None and nxt.chunk == l.chunk and \
                    abs(nxt.base - l.base) < self.pitch_of(nxt.size) * 1.2:
                # a bullet set on its own (a dingbat at another size)
                cur = self.new("li", nxt, marker="", indent=nxt.x0)
                cur.x0 = l.x0
                i += 2
                continue
            oh = None if l.mono else self.outline_heading(l, nxt)
            if oh:
                d, used = oh
                cur = self.new("h", l, level=d)
                for k in range(1, used):
                    cur.lines.append(lines[i + k])
                i += used
                cur = None
                continue
            if CAPTION_RE.match(t) and (cur is None or cur.kind not in ("p", "li") or
                                        cur.lines[-1].chunk != l.chunk or
                                        self.para_break(cur.lines[-1], l, cur) or
                                        TERMINAL.search(cur.lines[-1].text.rstrip())):
                cur = self.new("cap", l)
                i += 1
                continue
            hh = self.heuristic_heading(l, prev, nxt)
            if hh is not None:
                cur = self.new("h", l, level=hh)
                # a heading may wrap onto a second line of the same style
                if nxt is not None and nxt.chunk == l.chunk and nxt.bold == l.bold and \
                        abs(nxt.size - l.size) < 0.3 and nxt.base - l.base <= self.pitch_of(l.size) * 1.3 and \
                        len(nxt.text) < 80 and not HEADNUM.match(nxt.text) and \
                        (i + 2 >= n or lines[i + 2].bold != l.bold or abs(lines[i + 2].size - l.size) >= 0.3):
                    cur.lines.append(nxt)
                    i += 1
                cur = None
                i += 1
                continue
            if re.match(r"^(↩→|\ufffd→|↪)", t) and cur is not None and cur.kind == "code":
                cur.lines.append(l)         # a wrapped listing line
                i += 1
                continue
            linkcont = bool(cur is not None and cur.kind in ("p", "li", "cap") and l.toks and l.toks[0].uri and
                            cur.lines[-1].toks and cur.lines[-1].toks[-1].uri == l.toks[0].uri)
            if l.numonly and ((cur is not None and cur.kind == "code" and cur.lines[-1].chunk == l.chunk and
                               l.base - cur.lines[-1].base < self.pitch_of(l.size) * 2.5) or
                              (nxt is not None and nxt.mono and nxt.chunk == l.chunk)):
                l.mono = True                # an empty numbered line of a listing
            linked = sum(len(tk.t.strip()) for tk in l.toks if tk.uri)
            if l.mono and EMAILISH.match(t) and not (prev is not None and prev.mono and prev.chunk == l.chunk) \
                    and not (nxt is not None and nxt.mono and nxt.chunk == l.chunk):
                # an author's address under the title, set in the typewriter
                # font: a line of text, not a one-line listing
                cur = self.new("p", l)
                i += 1
                continue
            if l.mono and not linkcont and linked < 0.6 * max(1, len(l.text.replace(" ", ""))):
                inline = False
                if cur is not None and cur.kind in ("p", "li") and cur.lines[-1].chunk == l.chunk and \
                        l.base - cur.lines[-1].base <= self.pitch_of(l.size) * 1.25 and \
                        not cur.lines[-1].text.rstrip().endswith(":") and \
                        nxt is not None and not nxt.mono and nxt.chunk == l.chunk and \
                        nxt.base - l.base <= self.pitch_of(l.size) * 1.25:
                    inline = True
                if not inline:
                    if cur is not None and cur.kind == "code" and (
                            cur.lines[-1].chunk != l.chunk or
                            l.base - cur.lines[-1].base < self.pitch_of(l.size) * 4.5):
                        cur.lines.append(l)
                    else:
                        cur = self.new("code", l)
                    i += 1
                    continue
            if l.gaps and not l.mono and nxt is not None and nxt.mono and nxt.chunk == l.chunk and \
                    nxt.base - l.base <= self.pitch_of(l.size) * 1.6:
                cur = self.new("code", l)
                i += 1
                continue
            if not l.gaps and not l.mono and cur is not None and cur.kind == "table" and \
                    self.aligns(cur, l) and (l.chunk != cur.lines[-1].chunk or
                                             l.base - cur.lines[-1].base < self.pitch_of(l.size) * 2.6):
                cur.lines.append(l)         # a row whose cells sit closer than 1.2 em
                i += 1
                continue
            if not l.gaps and l.bold and not l.mono and nxt is not None and nxt.gaps and not nxt.mono and \
                    nxt.chunk == l.chunk and nxt.base - l.base <= self.pitch_of(l.size) * 1.6 and \
                    len(l.text.split()) <= 8:
                cur = self.new("table", l)  # a header row over a table
                i += 1
                continue
            if l.gaps and not l.mono:
                if cur is not None and cur.kind == "table" and \
                        (cur.lines[-1].chunk != l.chunk or l.base - cur.lines[-1].base < self.pitch_of(l.size) * 2.6):
                    cur.lines.append(l)
                else:
                    cur = self.new("table", l)
                i += 1
                continue
            if cur is not None and cur.kind == "table" and l.chunk == cur.lines[-1].chunk and \
                    l.x0 > l.colx0 + 2 * l.size and l.base - cur.lines[-1].base <= self.pitch_of(l.size) * 1.3:
                cur.lines.append(l)
                i += 1
                continue
            if getattr(self, "in_refs", False) and not l.mono and re.match(r"^\[[\w+.-]{1,12}\]\s+\S", t):
                # a bibliography entry: "[n]" hangs left of the entry's text
                close = t.index("]")
                tx, acc = l.x0, 0
                for ch, a, b_, sp in l.chars:
                    if ch.isspace():
                        continue
                    if acc > close:
                        tx = a
                        break
                    acc += 1
                cur = self.new("li", l, marker="", indent=tx)
                i += 1
                continue
            m = LIST_MARK.match(t)
            if m and not (cur is not None and cur.kind == "p" and not self.para_break(cur.lines[-1], l, cur)
                          and m.group(1) in ("-", "–", "—", "*", "−")):
                mk = m.group(0)
                # where the item's text starts (continuation lines align there)
                tx = l.x0
                acc = 0
                for ch, a, b_, sp in l.chars:
                    if acc >= len(mk.rstrip()) and not ch.isspace():
                        tx = a
                        break
                    if not ch.isspace():
                        acc += 1
                cur = self.new("li", l, marker=mk.strip(), indent=tx)
                cur.level = max(0, int(round((l.x0 - l.colx0) / (2.2 * l.size))))
                i += 1
                continue
            if cur is not None and cur.kind in ("p", "li", "cap") and not self.para_break(cur.lines[-1], l, cur, nxt):
                cur.lines.append(l)
            else:
                cur = self.new("p", l)
            i += 1
        return cur

    def place_figures(self, p, start):
        figs = self.figs.get(p.n, [])
        if not figs:
            return
        page_blocks = self.blocks[start:]
        for box, segs in sorted(figs, key=lambda f: f[0][1]):
            x0, y0, x1, y1 = box[:4]
            if (x1 - x0) < 30 or (y1 - y0) < 20:
                continue
            fb = Block("fig", None, page=p.n, y=y0, x0=x0, x1=x1, data={"box": box, "segs": segs})
            pos = len(self.blocks)
            for k in range(start, len(self.blocks)):
                b = self.blocks[k]
                if b.page != p.n:
                    continue
                if b.y >= y1 - 4 and (b.x1 > x0 and b.x0 < x1):
                    pos = k
                    break
            self.blocks.insert(pos, fb)

    def finish(self):
        """Second pass: heading levels for size-ranked headings, one-row tables
        back to paragraphs, captions next to their figures."""
        sizes = sorted(self.head_sizes, reverse=True)
        rank = {s: i for i, s in enumerate(sizes)}
        base = 2
        for b in self.blocks:
            if b.kind == "h" and isinstance(b.level, tuple):
                b.level = min(5, base + rank.get(round(b.level[1] * 2) / 2, 0))
        # list nesting: relative to the leftmost marker of each run of items
        k = 0
        while k < len(self.blocks):
            if self.blocks[k].kind != "li":
                k += 1
                continue
            j = k
            while j < len(self.blocks) and self.blocks[j].kind == "li":
                j += 1
            run = self.blocks[k:j]
            # nesting by where the item's text starts (numbers are right
            # aligned: "9." starts further right than "10.")
            offs = [(b.indent or b.x0) - b.lines[0].colx0 for b in run]
            # per column: a page or column change resets the margin
            low = {}
            for b, o in zip(run, offs):
                low[b.chunk] = min(low.get(b.chunk, o), o)
            for b, o in zip(run, offs):
                b.level = max(0, min(3, int(round((o - low[b.chunk]) / (1.8 * b.lines[0].size)))))
            k = j
        # a section number set apart from its heading ("10.3.8.2" above
        # "Set Sched Params"): one heading
        k = 0
        bl = self.blocks
        while k + 1 < len(bl):
            if bl[k].kind == "p" and re.match(r"^\d+(\.\d+)+\.?$", " ".join(l.text for l in bl[k].lines).strip()) \
                    and bl[k + 1].kind == "h":
                bl[k + 1].lines = bl[k].lines + bl[k + 1].lines
                del bl[k]
                continue
            k += 1
        # axis ticks of a chart drawn as text: three or more paragraphs in a
        # row that are a bare number each
        k = 0
        while k < len(bl):
            j = k
            while j < len(bl) and bl[j].kind == "p" and len(bl[j].lines) == 1 and \
                    re.match(r"^[-+]?\d[\d.,]*%?$", bl[j].lines[0].text.strip()):
                j += 1
            if j - k >= 3:
                del bl[k:j]
                continue
            k = max(j, k + 1)
        # a "listing" of nothing but numbers one per line is a chart's ticks
        bl[:] = [b for b in bl if not (b.kind == "code" and len(b.lines) >= 3 and
                                       sum(1 for l in b.lines if re.match(r"^[-+]?\d[\d.,]*%?$", l.text.strip()))
                                       >= 0.8 * len(b.lines))]
        # a paragraph cut by a figure or caption set between the columns
        # continues after it: join the halves, the figure follows
        k = 0
        bl = self.blocks
        while k < len(bl):
            lt = bl[k].lines[-1].text.rstrip() if bl[k].kind == "p" and bl[k].lines else ""
            if bl[k].kind == "p" and (not TERMINAL.search(lt) or lt.endswith(":")):
                j = k + 1
                # (a captioned listing floats like a figure)
                while j < len(bl) and (bl[j].kind in ("fig", "cap") or
                                       bl[j].kind == "code" and (j + 1 < len(bl) and bl[j + 1].kind == "cap" or
                                                                 bl[j - 1].kind == "cap")):
                    j += 1
                # the text resumes after the float: in lower case, or flush
                # with the column where a new paragraph would be indented
                nl = bl[j].lines[0] if j < len(bl) and bl[j].kind == "p" else None
                resumes = nl is not None and (re.match(r"[a-z]", nl.text) and not lt.endswith(":") or (
                    nl.x0 <= nl.colx0 + 0.3 * nl.size and not LIST_MARK.match(nl.text) and
                    any(x.x0 > x.colx0 + 0.7 * x.size for x in bl[k].lines[:1])))
                if j > k + 1 and resumes:
                    bl[k].lines.extend(bl[j].lines)
                    del bl[j]
                    continue
            k += 1
        out = []
        for b in self.blocks:
            if b.kind == "table" and len(b.lines) < 2:
                b.kind = "p"
                if out and out[-1].kind == "p" and out[-1].page == b.page and \
                        not TERMINAL.search(out[-1].lines[-1].text.rstrip()):
                    out[-1].lines.extend(b.lines)
                    continue
            out.append(b)
        self.blocks = out


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
EMAILISH = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
URLISH = re.compile(r"^(?:https?://|ftp://|www\.)\S+$|^[\w.-]+\.(?:com|org|net|io|edu|gov|de|fr|uk|st|me)(?:/\S*)?$")


def esc(t):
    if "&" in t:
        import html as _html
        t = re.sub(r"&(#\d+|#x[0-9a-fA-F]+|amp|lt|gt|quot|apos|nbsp);", lambda m: _html.unescape(m.group(0)), t)
    t = re.sub(r"\\(?=[!-/:-@\[-`{-~])", r"\\\\", t)
    t = re.sub(r"([*`$])", r"\\\1", t)
    t = re.sub(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", r"\\_", t)
    t = re.sub(r"<(?=[A-Za-z/!?])", r"\\<", t)
    t = re.sub(r"\[(?=[^\]]*\]\()", r"\\[", t)
    return t


def code_span(t):
    t = t.strip()
    if not t:
        return ""
    n = 1
    while "`" * n in t:
        n += 1
    pad = " " if t.startswith("`") or t.endswith("`") else ""
    return "`" * n + pad + t + pad + "`" * n


class Ctx:
    """Per output file state: footnote ids, the source url."""

    def __init__(self, builder, url="", pdf_url=""):
        self.b = builder
        self.url = url
        self.pdf_url = pdf_url or url
        self.ids = {}               # id(Note) -> label
        self.used = set()
        self.order = []

    def note_for(self, page, marker):
        for pg in (page, page - 1, page + 1):
            for nt in self.b.notes.get(pg, []):
                if nt.marker == marker:
                    return nt
        return None

    def label(self, nt):
        k = id(nt)
        if k not in self.ids:
            lab = re.sub(r"\W", "", nt.marker) or "n"
            if lab in ("*",) or not lab:
                lab = "n"
            base, i = lab, 2
            while lab in self.used:
                lab = "%s-%d" % (base, i)
                i += 1
            self.used.add(lab)
            self.ids[k] = lab
            self.order.append(nt)
        return self.ids[k]


def join_toks(builder, lines):
    doc = builder.doc
    out = []
    for l in lines:
        toks = [Tok(t.t, t.mono, t.sup, t.uri, t.bold, ital=t.ital) for t in l.toks]
        for t in toks:
            t.__class__ = Tok
        if not toks:
            continue
        if not out:
            out.extend((t, l.page) for t in toks)
            continue
        last, _ = out[-1]
        first = toks[0]
        lt, ft = last.t, first.t
        if last.uri and first.uri == last.uri and (" " not in lt.strip() or URLISH.match(first.t.strip())):
            last.t = lt + ft
            out.extend((t, l.page) for t in toks[1:])
            continue
        m = re.search(r"([A-Za-z]+)-$", lt)
        if m and re.match(r"[a-z]", ft) and not last.mono:
            w1 = m.group(1)
            w2 = re.match(r"[a-z]+", ft).group(0)
            joined, hyph = (w1 + w2).lower(), (w1 + "-" + w2).lower()
            keep = False
            if w1.isupper() and len(w1) >= 2 and doc.vocab.get(joined, 0) == 0 and \
                    doc.vocab.get(w2.lower(), 0) > 0:
                keep = True                 # "SPI-" / "related": an acronym compound
            elif doc.vocab.get(joined, 0) == 0:
                if doc.hvocab.get(hyph, 0) > 0:
                    keep = True
                elif len(w1) >= 3 and len(w2) >= 3 and doc.vocab.get(w1.lower(), 0) >= 3 \
                        and doc.vocab.get(w2.lower(), 0) >= 3:
                    keep = True
            last.t = lt if keep else lt[:-1]
            out.extend((t, l.page) for t in toks)
            continue
        if re.search(r"[A-Za-z]-$", lt) and ft.startswith("/") and not last.mono:
            # "read-" / "/write": the alternative goes on without a space
            last.t = lt + ft
            out.extend((t, l.page) for t in toks[1:])
            continue
        if re.search(r"https?://\S*[/_\-.=?&#]$", lt) and re.match(r"^[\w%~#=&?./-]*[/.][\w%~#=&?./-]*", ft):
            # a bare URL broken at the end of the line
            last.t = lt + ft
            out.extend((t, l.page) for t in toks[1:])
            continue
        if re.search(r"[A-Za-z0-9]-$", lt) and re.match(r"[A-Z0-9]", ft) and not last.mono:
            # "QEMU-" / "PT": a compound broken at its own hyphen; but
            # "Dirty-" / "Cred" is DirtyCred when the text spells it so
            m1 = re.search(r"([A-Za-z0-9]+)-$", lt)
            m2 = re.match(r"[A-Za-z0-9]+", ft)
            whole = (m1.group(1) + m2.group(0)).lower()
            if doc.vocab.get(whole, 0) and not doc.hvocab.get(m1.group(1).lower() + "-" + m2.group(0).lower(), 0):
                lt = lt[:-1]
            last.t = lt + ft
            out.extend((t, l.page) for t in toks[1:])
            continue
        if last.mono and first.mono and lt.endswith("_-"):
            # TeX's discretionary hyphen after an underscore (seL4_-TCB_...)
            last.t = lt[:-1] + ft
            out.extend((t, l.page) for t in toks[1:])
            continue
        if last.mono and first.mono and re.search(r"[/_.\-=?&#%~]$", lt):
            last.t = lt + ft
            out.extend((t, l.page) for t in toks[1:])
            continue
        if not lt.endswith(" "):
            last.t = lt + " "
        out.extend((t, l.page) for t in toks)
    return out


def emphasis(s, ital, bopen, bclose, before, after):
    """Text run s set in italic (`*x*`) and/or inside a bold stretch (`**`
    opened before this run when bopen, closed after it when bclose: adjacent
    bold runs of different slant share one pair, `**a *b* c**`). The run's
    own spaces go outside the delimiters, and punctuation that touches a
    letter outside moves out too (CommonMark would not take `x*'s*` as
    emphasis)."""
    lead = s[:len(s) - len(s.lstrip())]
    trail = s[len(s.rstrip()):]
    core = s.strip()
    if not core or not (ital or bopen or bclose):
        return esc(s)
    pre = post = ""
    p = r"[.,;:!?'\"’‘“”()\[\]]"
    if (ital or bopen) and not lead and before and re.match(r"\w", before[-1]):
        while core and re.match(p, core[0]):
            pre, core = pre + core[0], core[1:]
    if (ital or bclose) and not trail and after and re.match(r"\w", after[0]):
        while core and re.match(p, core[-1]):
            post, core = core[-1] + post, core[:-1]
    if not core:
        core, pre, post = pre + post, "", ""
    # an italic identifier that markdown would need to escape
    # ("qdev_prop_set*()", "__init__") is code, not emphasis (ruling 13: no
    # visible escape backslash)
    if ital and esc(core) != core and " " not in core and re.search(r"[A-Za-z]", core) and \
            re.fullmatch(r"[\w.:*<>\[\]()~-]+", core):
        body = code_span(core)
    else:
        body = ("*" + esc(core) + "*") if ital else esc(core)
    return lead + esc(pre) + ("**" if bopen else "") + body + ("**" if bclose else "") + esc(post) + trail


def render_inline(ctx, ptoks, para_start=True, nobold=False):
    """nobold: a heading or a caption, set in bold as a whole: no `**`."""
    # merge runs
    runs = []
    for t, pg in ptoks:
        if runs and same_style(runs[-1][0], t):
            runs[-1][0].t += t.t
        else:
            runs.append([Tok(t.t, t.mono, t.sup, t.uri, t.bold, ital=t.ital), pg])
    # a link whose text is split over runs of different style: one link
    out = []
    i = 0
    styled = [r[0] for r in runs if r[0].t.strip() and not r[0].mono and not r[0].uri and r[0].sup != 1]
    allbold = nobold or (bool(styled) and all(r.bold for r in styled))
    while i < len(runs):
        t, pg = runs[i]
        s = t.t
        if t.sup == 1 and s.strip():
            mk = s.strip()
            trail = " " if s != s.rstrip() else ""
            nt = ctx.note_for(pg, mk) if re.match(r"^(\d{1,3}|[*†‡§¶])$", mk) else None
            if nt is not None:
                if out:
                    out[-1] = out[-1].rstrip()
                out.append("[^%s]" % ctx.label(nt) + trail)
            elif mk.isdigit() and not trail and out and re.search(r"[A-Za-z]$", out[-1]) and \
                    i + 1 < len(runs) and re.match(r"[A-Za-z]", runs[i + 1][0].t):
                # a superscript inside a word (I²C): ruling 19's x^(k)
                out.append("^(" + mk + ")")
            elif re.match(r"^[\d\-+−]+$", mk):
                out.append("^" + mk.replace("−", "-") + trail)
            elif out and re.search(r"[\d)]$", out[-1]) and re.match(r"^[\w()+\-−*/]{1,12}$", mk) and \
                    mk.lower() not in ("st", "nd", "rd", "th"):
                # an exponent: 2^(p(n))
                out.append("^" + (mk if len(mk) == 1 else "(" + mk.replace("−", "-") + ")") + trail)
            else:
                out.append(esc(mk) + trail)
            i += 1
            continue
        if t.uri:
            # gather the whole link
            txt = s
            j = i + 1
            while j < len(runs) and runs[j][0].uri == t.uri and (runs[j][0].sup == 1) == (t.sup == 1):
                txt += runs[j][0].t
                j += 1
            lead = txt[:len(txt) - len(txt.lstrip())]
            trail = txt[len(txt.rstrip()):]
            core = txt.strip()
            uri = t.uri
            if uri.startswith("jump:"):
                prev = re.findall(r"[A-Za-z]+\.?", "".join(out)[-30:])
                if not core or not ctx.b.book or uri.split(":")[3].startswith("cite."):
                    # (a citation is linked by link_citations, a page has no
                    # anchors to jump to)
                    out.append(esc(txt) if core else txt)
                else:
                    out.append(lead + "[" + re.sub(r"(?<!\\)\]", r"\\]", esc(core)) + "](" + uri + ":" +
                               (prev[-1].rstrip(".") if prev else "") + ")" + trail)
                i = j
                continue
            if not core:
                out.append(txt)
            elif URLISH.match(core) or norm(core) == norm(uri) or core.replace(" ", "") in uri:
                out.append(lead + "<" + uri + ">" + trail)
            elif uri.startswith("mailto:") and "@" in core:
                out.append(lead + "<" + uri[7:] + ">" + trail)
            else:
                out.append(lead + "[" + esc(core).replace("]", "\\]") + "](" + uri.replace(")", "%29") + ")" + trail)
            i = j
            continue
        if t.mono:
            lead = s[:len(s) - len(s.lstrip())]
            trail = s[len(s.rstrip()):]
            core = s.strip()
            if URLISH.match(core) and core.startswith(("http", "ftp")):
                out.append(lead + "<" + core + ">" + trail)
            elif EMAILISH.match(core):
                out.append(lead + "<" + core + ">" + trail)
            else:
                # a closing parenthesis the typesetter caught in the
                # typewriter font ("(in this case, ObjectClass)") is the
                # sentence's, not the identifier's
                while core.endswith(")") and core.count(")") > core.count("(") and len(core) > 1:
                    core, trail = core[:-1], ")" + trail
                while core.startswith("(") and core.count("(") > core.count(")") and len(core) > 1:
                    core, lead = core[1:], lead + "("
                out.append(lead + code_span(core) + trail)
            i += 1
            continue
        if t.ital or (t.bold and not allbold):
            def boldrun(r):
                return r.bold and not allbold and not r.mono and not r.uri and r.sup != 1 and r.t.strip()
            before = runs[i - 1][0].t if i else ""
            after = runs[i + 1][0].t if i + 1 < len(runs) else ""
            bopen = bool(boldrun(t)) and not (i and boldrun(runs[i - 1][0]))
            bclose = bool(boldrun(t)) and not (i + 1 < len(runs) and boldrun(runs[i + 1][0]))
            if boldrun(t) and not bopen and not bclose:
                bopen = bclose = False
            piece = emphasis(s, t.ital, bopen, bclose, before, after)
            # two emphasis spans touching ("*a**b*") would read as strong:
            # one span
            if out and t.ital and piece.startswith("*") and not piece.startswith("**") and \
                    re.search(r"(?<![*\\])\*$", out[-1]):
                out[-1], piece = out[-1][:-1], piece[1:]
            out.append(piece)
            i += 1
            continue
        out.append(esc(s))
        i += 1
    text = "".join(out)
    text = re.sub(r"[ \t]+", " ", text).strip()
    if para_start:
        text = re.sub(r"^(#{1,6}\s|>|[-+]\s|\d{1,9}[.)]\s|\|)", lambda m: "\\" + m.group(0), text)
        text = re.sub(r"^(=+|-{2,})$", r"\\\1", text)
    return text


def code_text(l, X0, cw):
    """One listing line: indentation from the block's left edge on the
    character grid; inside the line, a space wherever the gap after a
    character is wider than half a character (and as many as the gap holds),
    whatever spaces the text layer carries.  That drops the phantom spaces
    MuPDF/pdftotext read into kerned TeX listings (`(declare -fun`) and keeps
    the real ones."""
    chars = [(c, a, b) for c, a, b, sp in l.chars if not c.isspace()]
    if not chars:
        return ""
    if not any(sp.mono for c, a, b, sp in l.chars if not c.isspace()):
        # a header row in the text font over a listing-style table: each
        # word on the block's character grid, so it sits over its column
        out, prev_b, word = "", None, ""
        words = []
        for c, a, b, sp in l.chars:
            if c.isspace() or (prev_b is not None and a - prev_b > 0.25 * l.size):
                if word:
                    words.append((wx, word))
                word = ""
            if not c.isspace():
                if not word:
                    wx = a
                word += c
                prev_b = b
        if word:
            words.append((wx, word))
        for x, w in words:
            col = int(round((x - X0) / cw))
            out = out + " " * max(1 if out else 0, col - len(out)) + w
        return out
    # the advance of this line's own font: neighbours with no space between
    allmono = all(sp.mono for c, a, b, sp in l.chars if not c.isspace())
    adv = []
    for (c1, a1, b1, s1), (c2, a2, b2, s2) in zip(l.chars, l.chars[1:]):
        # (touching glyphs only: letters set three columns apart, the
        # "H  e  l  l  o" of a program's output, are no advance)
        if not c1.isspace() and not c2.isspace() and s1.mono and a2 > a1 and \
                (a2 - b1 < 0.25 * (l.size or 10) or not allmono):
            adv.append(a2 - a1)
    # (a short line has too few neighbours to measure: the listing's own
    # glyph width, not a guess from the line's size, which is the gutter
    # number's when that is the longest run on the line)
    lcw = statistics.median(adv) if len(adv) >= 3 else (cw or l.size * 0.525)
    out = " " * max(0, int(round((chars[0][1] - X0) / lcw)))
    for i, (c, a, b) in enumerate(chars):
        if i:
            pa = chars[i - 1][1]
            gap = a - (pa + lcw)
            if gap > 0.45 * lcw:
                out += " " * max(1, int(round(gap / lcw)))
        out += c
    return out


class CodeRow:
    """A listing line rebuilt from its characters (see strip_gutter)."""
    __slots__ = ("chars", "size", "base", "x0", "num")

    def __init__(self, chars, size, base, x0, num=None):
        self.chars, self.size, self.base, self.x0, self.num = chars, size, base, x0, num


def gutter_num(l):
    """(n, the line's other characters) when line l opens with a listing line
    number in the text font, set apart from the code; else (None, chars)."""
    cs = [c for c in l.chars if not c[0].isspace()]
    k = 0
    while k < len(cs) and k < 4 and cs[k][0].isdigit() and not cs[k][3].mono:
        k += 1
    if k == 0 or (k < len(cs) and cs[k][1] - cs[k - 1][2] <= 0.2 * l.size):
        return None, l.chars
    num = cs[:k]
    return int("".join(c[0] for c in num)), [c for c in l.chars if not any(c is d for d in num)]


def strip_gutter(ls):
    """A listing's line-number gutter is not code: when the lines of one
    listing open with numbers running 1, 2, 3 ... (a TeX `listings` gutter,
    numbers in the text font left of the code), they go, and a number with no
    code after it is a blank line of the listing.  Separately, a glyph MuPDF
    puts on a baseline a point or two off its line (the raised "*" of "*/" in
    a NimbusMono listing) is put back on that line.
    Returns (rows, numbered)."""
    rows = []
    for l in ls:
        if not any(not c[0].isspace() for c in l.chars):
            continue
        rows.append(CodeRow(list(l.chars), l.size, l.base, l.x0))
    # rejoin split rows: same line (within half a character height), no overlap
    merged = []
    for r in rows:
        if merged:
            q = merged[-1]
            qs = [c for c in q.chars if not c[0].isspace()]
            rs = [c for c in r.chars if not c[0].isspace()]
            # (only a fragment: a glyph or two, a bare line number; two
            # labels of a drawing set a point apart stay two lines)
            if abs(r.base - q.base) < 0.45 * max(q.size, r.size) and qs and rs and min(len(qs), len(rs)) <= 3 and \
                    not any(a < d - 0.3 and c > b + 0.3 for _, a, b, _s in rs for _, c, d, _t in qs) and \
                    not any(abs(a - c) < 0.3 for _, a, b, _s in rs for _, c, d, _t in qs):
                q.chars = sorted(q.chars + r.chars, key=lambda c: c[1])
                if r.size > q.size:
                    q.size, q.base = r.size, r.base
                q.x0 = min(q.x0, r.x0)
                continue
        merged.append(r)
    rows = merged
    nums = []
    for r in rows:
        n, rest = gutter_num(r)
        nums.append((n, rest))
    seq = [n for n, _ in nums if n is not None]
    wraps = [r for r, (n, _) in zip(rows, nums) if n is None and
             re.match(r"^\s*(\ufffd|↩|↪)", "".join(c[0] for c in r.chars))]
    if len(seq) == 1 and seq[0] == 1 and nums[0][0] == 1 and len(rows) == 1 + len(wraps):
        # a one-line listing numbered "1" (perhaps wrapped): only when the
        # number is set in a smaller font than the code (a gutter, not a "1"
        # that is code)
        r = rows[0]
        rest = nums[0][1]
        gut = [c for c in r.chars if not c[0].isspace() and not any(c is d for d in rest)]
        code = [c for c in rest if not c[0].isspace() and c[3].mono]
        if not gut or not code or max(c[3].size for c in gut) > 0.8 * min(c[3].size for c in code):
            return rows, False
    elif len(seq) < 2 or seq[0] > 2:
        return rows, False
    steps = sum(1 for a, b in zip(seq, seq[1:]) if b == a + 1 or b == 1)
    if steps < 0.9 * (len(seq) - 1) or len(seq) < 0.6 * (len(rows) - len(wraps)):
        return rows, False
    code_x = [c[1] for n, rest in nums for c in rest if not c[0].isspace()]
    gut_x = [c[2] for r, (n, rest) in zip(rows, nums) if n is not None
             for c in r.chars if not c[0].isspace() and not any(c is d for d in rest)]
    if not code_x or not gut_x or max(gut_x) > min(code_x) + 0.5:
        return rows, False
    out = []
    for r, (n, rest) in zip(rows, nums):
        r.chars, r.num = rest, n
        ms = [c[3].size for c in rest if not c[0].isspace() and c[3].mono]
        if ms:
            r.size = max(ms)
        out.append(r)
    return out, True


def gutter_edge(lines):
    """Right edge of a numbered listing's line numbers."""
    xs = []
    for l in lines:
        n, rest = gutter_num(l)
        if n is not None:
            xs += [c[2] for c in l.chars if not c[0].isspace() and not any(c is d for d in rest)]
    return max(xs) if xs else None


def gutter_sep(builder):
    """The document's distance from a listing's line numbers to its code
    column (TeX `listings`' numbersep), as most numbered listings show it:
    the code column of a listing whose every line is indented (a fragment
    cut from inside a function) is then known, and its indentation kept."""
    if getattr(builder, "_gsep", None) is None:
        seps = collections.Counter()
        for blk in builder.blocks:
            if blk.kind != "code":
                continue
            groups = collections.OrderedDict()
            for l in blk.lines:
                groups.setdefault(l.chunk, []).append(l)
            for ls in groups.values():
                rows, numbered = strip_gutter(ls)
                gx = gutter_edge(ls) if numbered else None
                xs = [c[1] for r in rows for c in r.chars if not c[0].isspace() and c[3].mono]
                if gx is not None and xs:
                    seps[round(min(xs) - gx, 1)] += 1
        builder._gsep = seps.most_common(1)[0][0] if seps and seps.most_common(1)[0][1] >= 3 else 0
    return builder._gsep or None


def code_lines(builder, blk):
    """The block's text on its own character grid."""
    doc = builder.doc
    rows = []
    groups = collections.OrderedDict()
    for l in blk.lines:
        groups.setdefault(l.chunk, []).append(l)
    out, onum = [], []
    for gi, (ch, ls) in enumerate(groups.items()):
        adv = []
        for l in ls:
            for c, a, b, sp in l.chars:
                if sp.mono and not c.isspace() and b > a:
                    adv.append((b - a))
        cw = statistics.median(adv) if adv else ls[0].size * 0.525
        if cw <= 0:
            cw = ls[0].size * 0.525
        gx = gutter_edge(ls)
        ls, numbered = strip_gutter(ls)
        if not ls:
            continue
        X0 = min((a for l in ls for c, a, b, sp in l.chars if not c.isspace()), default=ls[0].x0)
        sep = gutter_sep(builder) if numbered and gx is not None else None
        if sep and gx + sep <= X0 + 0.5 and (X0 - gx - sep) < 12 * cw:
            X0 = gx + sep               # the listing's own code column
            keep_indent = True
        else:
            keep_indent = False
        pitch = None
        # (a raised glyph a point or two off its line, "*/" in a TeX
        # listing, is no line pitch)
        deltas = [b.base - a.base for a, b in zip(ls, ls[1:]) if b.base > a.base + 0.5 * a.size]
        if deltas:
            pitch = min(deltas)
        prev = None
        for l in ls:
            if numbered:
                # the numbers say where the blank lines are
                out.append(code_text(l, X0, cw).rstrip())
                onum.append(l.num)
                continue
            if prev is not None and pitch:
                gap = int(round((l.base - prev.base) / pitch)) - 1
                for _ in range(max(0, min(gap, 2))):
                    out.append("")
                    onum.append(None)
            prev = l
            line = code_text(l, X0, cw)
            out.append(line.rstrip())
            onum.append(None)
    # wrap glyphs: a line ending in ⤦ continues on the next (which may open
    # with a hook)
    res, rnum = [], []
    for ln, num in zip(out, onum):
        if res and re.match(r"^\s*(\ufffd|↩)→", ln):
            # minted's hooked arrow opens a wrapped line
            res[-1] = res[-1].rstrip() + " " + re.sub(r"^\s*(\ufffd|↩)→\s*", "", ln)
            continue
        if res and res[-1].endswith("\x01"):
            cont = re.sub(r"^\s*(?:↩→|[↪Ç↳]|\ufffd→?|→)\s?", "", ln).lstrip()
            head = res[-1][:-1]
            res[-1] = head + (" " if re.search(r"[,;]$", head) else "") + cont
            if re.search(r"\s*[⤦↩↵]$", res[-1]):
                res[-1] = re.sub(r"\s*[⤦↩↵]$", "", res[-1]) + "\x01"
            continue
        if re.search(r"\s*[⤦↩↵]$", ln):
            ln = re.sub(r"\s*[⤦↩↵]$", "", ln) + "\x01"
        res.append(ln)
        rnum.append(num)
    res = [ln.replace("\x01", "") for ln in res]
    # common indentation (not when the listing's code column is known)
    ind = min((len(x) - len(x.lstrip()) for x in res if x.strip()), default=0)
    if keep_indent and len(groups) == 1:
        ind = 0
    res = [x[ind:] for x in res]
    while res and not res[0].strip():
        res.pop(0)
        rnum.pop(0)
    while res and not res[-1].strip():
        res.pop()
        rnum.pop()
    # the gutter's numbers, line for line (None: no number), for a caller
    # that keeps them (see cited_lines)
    blk.gutter = rnum if any(n is not None for n in rnum) else None
    return res


LINE_CITE = re.compile(r"\b[Ll]ines?\s+(\d{1,4})\b")
LISTING_REF = re.compile(r"\b(?:[Ll]isting|[Ll]st\.)s?\s*\[?(\d+)")


def cited_lines(blocks, i, gutter):
    """Does the prose around code block i cite ITS line numbers ("Line 4",
    "Lines 6 and 8")?  Then the numbers are content: the reader needs them
    to follow the text.  Looked for in the listing's own caption and the
    paragraphs up to three blocks either side (not past another listing or
    another listing's caption); a paragraph that names a listing counts only
    when it names this one (Tame the QEMU's "listing 16 ... (line 6)" is about
    the next listing), and only numbers the gutter has count."""
    have = {n for n in gutter if n is not None}

    def text(blk):
        return " ".join("".join(c[0] for c in l.chars) for l in blk.lines)
    own = None
    for j in range(max(0, i - 2), min(len(blocks), i + 3)):
        if blocks[j].kind == "cap":
            m = re.match(r"\s*(?:Listing|Lst\.)\s*(\d+)", text(blocks[j]), re.I)
            if m:
                own = m.group(1)
                break
    for step in (-1, 1):
        j = i + step
        while 0 <= j < len(blocks) and abs(j - i) <= 3 and blocks[j].kind != "code":
            if blocks[j].kind in ("p", "cap", "li"):
                txt = text(blocks[j])
                if blocks[j].kind == "cap":
                    m = re.match(r"\s*(?:Listing|Lst\.)\s*(\d+)", txt, re.I)
                    if m and m.group(1) != own:
                        break           # another listing's caption
                    refs = []
                else:
                    refs = LISTING_REF.findall(txt)
                if (not refs or own in refs) and \
                        any(int(n) in have for n in LINE_CITE.findall(txt)):
                    return True
            j += step
    return False


SHELL_CMD = re.compile(
    r"^\s*(?:sudo\s+)?(?:\.{1,2}/[\w./-]+|mkdir|cd|make|cmake|meson|ninja|git|apt(?:-get)?|pip3?|export|"
    r"echo|cat|ls|cp|mv|rm|tar|wget|curl|chmod|gcc|g\+\+|clang|ld|objdump|readelf|nm|strace|ltrace|"
    r"gdb(?:-multiarch)?|qemu-[\w-]+|python3?|docker|cargo|rustc|ssh|scp|dd|xxd|hexdump)(?:\s|$)")
C_DECL = re.compile(
    r"^\s*(?:#\s*(?:include|define|ifndef|ifdef|endif|undef|pragma)\b|"
    r"(?:typedef|static|struct|enum|union|const|extern|unsigned|signed|void|char|int|long|short|bool|float|"
    r"double|u?int(?:8|16|32|64)_t|size_t)\b.*[;{(,)]\s*$)", re.M)


def sniff_lang(lines):
    t = "\n".join(lines)
    body = [x for x in lines if x.strip()]
    if re.search(r"^#!.*python|^\s*(from \w[\w.]* import|import \w+|def \w+\(.*\):|print\s*\()", t, re.M):
        return "python"
    if re.search(r"^\s*\((declare-fun|declare-const|assert|check-sat|set-logic|define-fun)\b", t, re.M):
        return "lisp"
    if re.search(r"^\(gdb\) \S", t, re.M):
        return "gdb"                    # a debugger session
    if re.search(r"^\s*#include\s*[<\"]|^\s*(int|void|char|unsigned|struct)\s+\w+.*[;{)]\s*$", t, re.M):
        return "c"
    if re.search(r"^\s*\$ \S", t, re.M):
        return "console"
    if re.search(r"^\s*[\w.]+\(when:\s*'|^\s*\w+\s*=\s*(?:files|executable|library|dependency|declare_dependency)\(",
                 t, re.M) and ";" not in t:
        return "meson"                  # a meson.build fragment
    ends = sum(1 for x in body if re.search(r"[;{}]\s*(?:/\*.*\*/|//.*)?$", x))
    if re.search(r"^\s*#(?:include|define|ifndef|ifdef|endif|undef|pragma)\b", t, re.M) or \
            (C_DECL.search(t) and ends):
        return "c"
    if ends and not re.search(r"^\s*(?:%|--|;)", t, re.M) and \
            re.search(r"^\s*(?:/\*|\*/|// )|->\w|\b(?:case \w+:|switch \(|if \(|return\b[^;]*;)", t, re.M):
        return "c"                      # a C fragment: statements, a C comment
    code = [x for x in body if not re.match(r"^\s*(/\*|\*|//)", x)]
    if ends and re.search(r"\b[a-z]+_[a-z0-9_]+\(", t) and re.search(r"\);\s*$", t, re.M) and \
            not re.search(r"^\s*(?:%|--|#)", t, re.M):
        return "c"                      # snake_case calls ending in ");"
    if re.search(r"^\s*(?:/\*.*\*/|// )", t, re.M) and code and \
            sum(1 for x in code if re.search(r"\w\(.*\)[;,]?\s*$", x)) >= 0.5 * len(code):
        return "c"                      # macro calls under a C comment
    if body and SHELL_CMD.match(body[0]):
        if all(SHELL_CMD.match(x) for x in body):
            return "bash"               # a list of commands
        return "console"                # a command and what it printed
    return ""


def render_table(ctx, blk):
    """A pipe table when every row's cells fall on the table's column
    anchors (continuation lines join the cell above), else the rows on a
    text grid."""
    lines = blk.lines
    xs = sorted(x for l in lines if len(l.cells_x) > 1 for x in l.cells_x if x is not None)
    anchors = []
    for x in xs:
        if anchors and x - anchors[-1][-1] < 6:
            anchors[-1].append(x)
        else:
            anchors.append([x])
    anchors = [statistics.median(a) for a in anchors if len(a) >= 2]
    ok = len(anchors) >= 2

    def col_of(x):
        best = None
        for i, a in enumerate(anchors):
            if x >= a - 6:
                best = i
        return best
    table = []
    prev_line = None
    vocab = ctx.b.doc.vocab
    pg = None

    def join_cell(a, b):
        m = re.search(r"([A-Za-z]+)-$", a)
        if m and re.match(r"[a-z]", b):
            w2 = re.match(r"[a-z]+", b).group(0)
            if vocab.get((m.group(1) + w2).lower(), 0):
                return a[:-1] + b
            return a + b
        return (a + " " + b).strip()
    if ok:
        for l in lines:
            pg = PAGE_BY_N.get(l.page)
            cols = cell_toks(l, col_of, pg)
            if not cols:
                continue
            texts = {k: render_inline(ctx, [(t, l.page) for t in ts], False) for k, ts in cols.items()}
            cont = len(cols) == 1 and table and prev_line is not None and \
                l.base - prev_line.base <= ctx.b.pitch_of(l.size) * 1.3
            prev_line = l
            if cont:
                k = list(cols)[0]
                table[-1][k] = join_cell(table[-1][k], texts[k])
                continue
            row = [""] * len(anchors)
            for k, tx in texts.items():
                row[k] = (row[k] + " " + tx).strip()
            table.append(row)
    if ok and len(table) >= 2:
        def cell(s):
            return s.replace("|", "\\|")
        head_bold = all(t.bold for t in lines[0].toks if t.t.strip())
        out = []
        if head_bold:
            hdr, body = table[0], table[1:]
        else:
            hdr, body = [""] * len(anchors), table
        out.append("| " + " | ".join(cell(c) for c in hdr) + " |")
        out.append("|" + "|".join("---" for _ in hdr) + "|")
        for r in body:
            out.append("| " + " | ".join(cell(c) for c in r) + " |")
        return out
    segs = [s for l in lines for s in l.row.segs]
    return ["```text"] + layout_block(segs, lines[0].size) + ["```"]


def cell_toks(l, col_of, p):
    """{column: [Tok]} for one table row: every word goes to the column whose
    anchor it starts at (MuPDF and the 1.5 em gap test can both run two
    cells together when the gap between them is narrow)."""
    cols = collections.OrderedDict()
    cur_col, prev_b, word_start = 0, None, True
    ymid = (l.y0 + l.y1) / 2
    for ch, a, b, sp in l.chars:
        if ch.isspace():
            word_start = True
            continue
        if prev_b is not None and a - prev_b > 0.13 * l.size:
            word_start = True
        if word_start:
            c = col_of(a)
            if c is not None and c > cur_col:
                cur_col = c
            elif c is None and not cols:
                cur_col = 0
        toks = cols.setdefault(cur_col, [])
        uri = link_at(p, (a + b) / 2, ymid) if p is not None else None
        if word_start and toks and not toks[-1].t.endswith(" "):
            toks[-1].t += " "
        if toks and toks[-1].mono == sp.mono and toks[-1].sup == sp.sup and toks[-1].uri == uri \
                and toks[-1].bold == sp.bold and toks[-1].ital == sp.ital:
            toks[-1].t += ch
        else:
            if toks and toks[-1].t.endswith(" ") and (toks[-1].mono != sp.mono or toks[-1].uri != uri):
                toks[-1].t = toks[-1].t[:-1]
                toks.append(Tok(" "))
            toks.append(Tok(ch, sp.mono, sp.sup, uri, sp.bold, ital=sp.ital))
        word_start = False
        prev_b = b
    return cols


PAGE_BY_N = {}


def render_blocks(ctx, blocks, title=None, shift=0):
    b = ctx.b
    out = []

    def emit(lines):
        if out and out[-1] != "":
            out.append("")
        out.extend(lines)
    if title:
        emit(["# " + title])
    i = 0
    while i < len(blocks):
        blk = blocks[i]
        k = blk.kind
        if k == "h":
            ptoks = join_toks(b, blk.lines)
            txt = render_inline(ctx, ptoks, False, nobold=True)
            txt = re.sub(r"\s*(\\\*)+$", "", txt).strip()
            lvl = max(1, min(6, blk.level + shift))
            if title and lvl == 1:
                lvl = 2
            if txt:
                emit(["#" * lvl + " " + txt])
        elif k in ("p", "cap", "li"):
            ptoks = join_toks(b, blk.lines)
            if k == "li":
                mk = blk.marker
                # drop the marker from the text
                rest, cut = [], len(re.sub(r"\s", "", mk))
                for t, pg in ptoks:
                    if cut > 0:
                        s = t.t
                        j = 0
                        while j < len(s) and cut > 0:
                            if not s[j].isspace():
                                cut -= 1
                            j += 1
                        s = s[j:].lstrip()
                        if s:
                            rest.append((Tok(s, t.mono, t.sup, t.uri, t.bold, ital=t.ital), pg))
                    else:
                        rest.append((t, pg))
                txt = render_inline(ctx, rest, False)
                if re.match(r"^\(?\d{1,2}[.)]$", mk):
                    lead = mk.strip("()").rstrip(".)") + ". "
                elif re.match(r"^\(?[a-z]\)$", mk):
                    lead = "- " + mk + " "
                else:
                    lead = "- "
                line = "  " * blk.level + lead + txt
                # consecutive items stay a tight list
                if out and i and blocks[i - 1].kind == "li":
                    out.append(line)
                else:
                    emit([line])
                i += 1
                continue
            txt = render_inline(ctx, ptoks, True, nobold=(k == "cap"))
            if not txt:
                i += 1
                continue
            if k == "cap":
                # the label set off as the PDF sets it (ruling 23): bold when
                # the PDF's label is bold, "**Fig. 5.** Overview", else in
                # italics; the caption's own emphasis kept:
                # "*Fig. 9.* From *SERCOM0* IRQ to handler execution"
                first = next((t for t, _pg in ptoks if t.t.strip()), None)
                mark = "**" if first is not None and first.bold else "*"
                m = CAPTION_RE.match(txt)
                lm = re.match(r"^\*([^*]+)\*(?!\*)\s*(.*)$", txt)
                if m and txt[m.end():].strip():
                    txt = mark + m.group(0).strip() + mark + " " + txt[m.end():].lstrip()
                elif lm and CAPTION_RE.match(lm.group(1)):
                    if mark == "**":    # the label is in italics: bold in the PDF
                        txt = "**" + lm.group(1) + "** " + lm.group(2)
                elif not re.search(r"(?<!\\)\*", txt):
                    txt = "*" + txt + "*"
                near = [blocks[j].kind for j in range(max(0, i - 2), min(len(blocks), i + 3)) if j != i]
                if ctx.b.doc.media is None and ctx.pdf_url and not any(x in ("fig", "code", "table") for x in near):
                    # the figure itself is only in the PDF
                    txt += " ([PDF page %d](%s#page=%d))" % (blk.page, ctx.pdf_url.split("#")[0], blk.page)
            if k == "cap" and i and blocks[i - 1].kind == "fig" and out and out[-1].startswith("!["):
                # the caption right under its image, no blank line: one
                # figure block, as the viewer shows a figure (it merges the
                # two itself only on pages without an anchor file)
                out.append(txt)
                i += 1
                continue
            emit([txt])
        elif k == "code":
            ls = code_lines(b, blk)
            gut = getattr(blk, "gutter", None)
            if ls and gut and len(gut) == len(ls) and cited_lines(blocks, i, gut):
                # the prose cites the listing's line numbers: keep them
                w = max(len(str(n)) for n in gut if n is not None)
                ls = [("%*s   " % (w, "" if n is None else n) + x).rstrip() for n, x in zip(gut, ls)]
            if ls:
                fence = "```"
                while any(fence in x for x in ls):
                    fence += "`"
                emit([fence + sniff_lang(ls)] + ls + [fence])
        elif k == "table":
            emit(render_table(ctx, blk))
        elif k == "fig":
            emit(render_figure(ctx, blk, blocks, i))
        i += 1
    if ctx.order:
        emit([])
        j = 0
        while j < len(ctx.order):
            nt = ctx.order[j]
            ptoks = []
            for row in nt.toks:
                if ptoks and not ptoks[-1][0].t.endswith(" "):
                    ptoks[-1][0].t += " "
                ptoks.extend((Tok(t.t, t.mono, t.sup, t.uri, t.bold, ital=t.ital), nt.page) for t in row)
            out.append("[^%s]: %s" % (ctx.ids[id(nt)], render_inline(ctx, ptoks, False)))
            j += 1
    while out and not out[-1]:
        out.pop()
    while out and not out[0]:
        out.pop(0)
    return "\n".join(out) + "\n"


def render_figure(ctx, blk, blocks, i):
    box = blk.data["box"]
    segs = blk.data["segs"]
    media = ctx.b.doc.media
    if box[4] == "boxes" and segs:
        return ["```text"] + layout_block(segs) + ["```"]
    if media:
        rel = render_png(ctx.b.doc, blk.page, box)
        if rel:
            cap = ""
            for j in (i + 1, i - 1):
                if 0 <= j < len(blocks) and blocks[j].kind == "cap":
                    # the label only: the caption follows as text, and the
                    # viewer shows the alt text, so a full one reads twice
                    m = CAPTION_START.match(blocks[j].lines[0].text.strip())
                    cap = m.group(0) if m else ""
                    break
            return ["![%s](%s)" % (cap or "Figure", rel)]
        return []
    out = []
    if segs and not numeric_soup(segs) and sum(len(s.text) for s in segs) > 3:
        out = ["```text"] + layout_block(segs) + ["```"]
    link = ctx.pdf_url.split("#")[0] + "#page=%d" % blk.page if ctx.pdf_url else ""
    pg = PAGE_BY_N.get(blk.page)
    has_cap = any(0 <= j < len(blocks) and blocks[j].kind == "cap" for j in (i + 1, i - 1))
    if pg is not None and (box[2] - box[0]) * (box[3] - box[1]) < 0.03 * pg.w * pg.h and not out and not has_cap:
        return []                   # a logo, an icon
    # the drawing itself is only in the PDF: always point at its page (a
    # chart's labels laid out as text are not the chart)
    if link:
        out = (out + [""] if out else []) + ["*Figure: [PDF page %d](%s)*" % (blk.page, link)]
    return out


_RASTERS = {}


def _page_rasters(pdf, page):
    """[{width, height, ppi, enc}] of the raster images a page embeds
    (pdfimages -list); [] when there are none or the tool is missing."""
    key = (pdf, page)
    if key not in _RASTERS:
        out = []
        try:
            r = subprocess.run(["pdfimages", "-list", "-f", str(page), "-l", str(page), pdf],
                               capture_output=True, text=True, timeout=60)
            for ln in r.stdout.splitlines()[2:]:
                f = ln.split()
                if len(f) >= 14 and f[2] == "image" and f[12].isdigit():
                    w, h = int(f[3]), int(f[4])
                    if w >= 64 and h >= 32:          # not an icon or a rule
                        out.append(dict(width=w, height=h, ppi=int(f[12]), enc=f[8]))
        except (OSError, subprocess.TimeoutExpired):
            pass
        _RASTERS[key] = out
    return _RASTERS[key]


def render_png(doc, page, box):
    """Render a figure region of the PDF into the book's media/ (named by
    page and position, so a rebuild writes the same file).  A drawing is kept
    as a small palette PNG; a photograph (thousands of colours) as a JPEG."""
    d, prefix = doc.media
    x0, y0, x1, y1 = box[:4]
    pad = 4
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = x1 + pad, y1 + pad
    # A drawing is rendered at 110 dpi. A raster the page embeds is rendered
    # at its own resolution (the largest x-ppi of the page's images), so a
    # screenshot of a listing or a datasheet table keeps every pixel: at 110
    # dpi and 64 colours an 831 px wide screenshot came out 493 px, its small
    # text barely legible ("Tame the (Q)emu" Fig. 7, 10).
    rasters = _page_rasters(doc.pdf, page)
    dpi = 110
    if rasters:
        dpi = int(min(600, max(110, max(r["ppi"] for r in rasters))))
    s = dpi / 72.0
    want_w = int((x1 - x0) * s)
    stem = "%s-p%03d-%d-%d" % (doc.slug, page, int(y0), int(x0))
    for ext in (".png", ".jpg"):
        old = os.path.join(d, stem + ext)
        if os.path.exists(old):
            try:
                from PIL import Image
                ok = Image.open(old).size[0] >= want_w - 2
            except Exception:
                ok = True
            if ok:
                doc.media_files.append(stem + ext)
                return prefix + stem + ext
            os.remove(old)          # rendered by an older, lower-resolution rule
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, stem + ".tmp")
    r = subprocess.run(["pdftocairo", "-png", "-r", str(dpi), "-f", str(page), "-l", str(page),
                        "-x", str(int(x0 * s)), "-y", str(int(y0 * s)),
                        "-W", str(int((x1 - x0) * s)), "-H", str(int((y1 - y0) * s)),
                        "-singlefile", doc.pdf, tmp], capture_output=True)
    if r.returncode != 0 or not os.path.exists(tmp + ".png"):
        return None
    name = stem + ".png"
    try:
        from PIL import Image
        im = Image.open(tmp + ".png").convert("RGB")
        colours = im.getcolors(maxcolors=4096)
        if rasters:
            # full colour: a palette only when it loses nothing; a JPEG only
            # when the page's own image is one (a photograph)
            if colours is not None and len(colours) <= 256:
                im = im.quantize(colors=len(colours), method=Image.Quantize.MEDIANCUT)
                im.save(os.path.join(d, name), optimize=True)
            elif any(r["enc"] == "jpeg" for r in rasters) and colours is None:
                name = stem + ".jpg"
                im.save(os.path.join(d, name), quality=90, optimize=True)
            else:
                im.save(os.path.join(d, name), optimize=True)
        elif colours is None:
            name = stem + ".jpg"
            im.save(os.path.join(d, name), quality=72, optimize=True)
        else:
            if len(colours) > 64:
                im = im.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
            im.save(os.path.join(d, name), optimize=True)
        os.remove(tmp + ".png")
    except ImportError:
        os.rename(tmp + ".png", os.path.join(d, name))
    doc.media_files.append(name)
    return prefix + name


# ---------------------------------------------------------------------------
# Document conversion
# ---------------------------------------------------------------------------
def convert_doc(doc, title=None, shift=0, url="", book=False, chapter=False):
    for p in doc.pages:
        PAGE_BY_N[p.n] = p
    b = Builder(doc, book=book)
    if chapter:
        b.outline_base = 1          # the chapter's own entry is the title
    blocks = b.run(doc.pages)
    ctx = Ctx(b, url)
    if title:
        blocks = drop_title_block(blocks, title)
    if doc.kind == "slides":
        blocks = slide_blocks(b, blocks)
    md = render_blocks(ctx, blocks, title=title, shift=shift)
    md = post(md)
    if title:
        md = nest_headings(md)
    return md


def nest_headings(md):
    """One h1 (the title) and no heading more than one level below the one
    before it (mdrepo_polish.fix_headings)."""
    try:
        import mdrepo_polish
    except Exception:
        return md
    return mdrepo_polish.fix_headings(md)


def drop_title_block(blocks, title):
    """The PDF's own title lines on the first page repeat the page title."""
    tn = norm(title)
    for k, blk in enumerate(blocks[:6]):
        if blk.kind in ("h", "p") and blk.page == blocks[0].page:
            t = norm(" ".join(l.text for l in blk.lines))
            if t and len(t) >= 8 and (t in tn or tn in t or
                                      (len(set(t) & set(tn)) and difflib_ratio(t, tn) > 0.8)):
                return blocks[:k] + blocks[k + 1:]
    return blocks


def difflib_ratio(a, b):
    import difflib
    return difflib.SequenceMatcher(None, a, b).ratio()


def slide_blocks(b, blocks):
    """Slides: the biggest text at the top of each page is the slide title;
    consecutive builds of one slide keep only the last."""
    pages = collections.OrderedDict()
    for blk in blocks:
        pages.setdefault(blk.page, []).append(blk)
    out, prev_title, prev_blocks = [], None, None
    seq = []
    for pg, bl in pages.items():
        texts = [x for x in bl if x.kind in ("p", "h", "li")]
        title = None
        if texts:
            top = [x for x in texts if x.y < PAGE_BY_N[pg].h * 0.3 and x.kind != "li"]
            if top:
                big = max(top, key=lambda x: (round(max(l.size for l in x.lines)), -x.y))
                first = min(top, key=lambda x: x.y)
                if max(l.size for l in big.lines) >= b.doc.body * 1.05 and len(big.lines) <= 3:
                    title = big
                elif first.y < PAGE_BY_N[pg].h * 0.2 and len(first.lines) <= 2:
                    title = first           # a small heading band at the top
            if title is None and len(texts) == 1 and len(texts[0].lines) <= 2:
                title = texts[0]            # a section divider slide
        body = [x for x in bl if x is not title]
        for x in body:
            if x.kind == "h":
                x.kind = "p"
        tt = " ".join(l.text for l in title.lines) if title else ""
        seq.append((pg, title, tt, body))
    i = 0
    while i < len(seq):
        pg, title, tt, body = seq[i]
        # a build: same title, and the next page carries all of this one
        if i + 1 < len(seq) and seq[i + 1][2] == tt and tt:
            mine = collections.Counter(re.findall(r"\w+", " ".join(l.text for x in body for l in x.lines).lower()))
            theirs = collections.Counter(re.findall(r"\w+", " ".join(l.text for x in seq[i + 1][3] for l in x.lines).lower()))
            if not (mine - theirs):
                i += 1                      # a build: the next slide says all of this and more
                continue
        if title is not None:
            h = Block("h", None, page=pg, y=title.y)
            h.lines = title.lines
            h.level = 2
            out.append(h)
        else:
            h = Block("h", None, page=pg, y=0)
            h.lines = []
            out.append(Block("p", None, page=pg)) if False else None
        out.extend(body)
        i += 1
    return out


def squeeze_prose(md):
    """Blank-line runs to one blank line, outside fenced code only: a
    listing's own run of blank lines is part of it."""
    parts = re.split(r"(?m)(^`{3,}[^\n]*\n(?:.*\n)*?`{3,}[ \t]*$)", md)
    return "".join(p if i % 2 else re.sub(r"\n{3,}", "\n\n", p) for i, p in enumerate(parts))


_FIG_LINE = re.compile(r"^!\[[^\]]*\]\([^)]*\)\s*$")
_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+")


def unsplit_floats(md):
    """A figure the PDF floated to the top of a page lands between two items
    of a list that runs on across the page break ("Tame the (Q)emu" Fig. 5:
    item 1, the figure and its caption, item 2 - two lists). The figure and
    its caption paragraph move to just after the list."""
    paras = md.split("\n\n")
    i = 1
    while i < len(paras) - 1:
        blk = paras[i].split("\n")
        prev_last = paras[i - 1].split("\n")[-1] if paras[i - 1] else ""
        nxt_first = paras[i + 1].split("\n")[0]
        pm, nm = _ITEM.match(prev_last), _ITEM.match(nxt_first)
        if _FIG_LINE.match(blk[0]) and pm and nm and pm.group(1) == nm.group(1) and \
                (pm.group(2) in "-*+") == (nm.group(2) in "-*+"):
            fig = paras.pop(i)
            # the end of the list: the last paragraph that is still items
            j = i
            while j + 1 < len(paras) and _ITEM.match(paras[j + 1].split("\n")[0]):
                j += 1
            # (the items were loose only because the figure stood between
            # them: join the two halves back into one tight list)
            paras[i - 1] = paras[i - 1] + "\n" + paras.pop(i)
            j -= 1
            paras.insert(j + 1, fig)
            continue
        i += 1
    return "\n\n".join(paras)


def post(md):
    md = unsplit_floats(md)
    md = squeeze_prose(md)
    md = re.sub(r"⃝\s?(\d{1,2})", r"(\1)", md)
    # a wrap arrow inside running text (an inline listing broken at the
    # margin), then any glyph the PDF gave no character for
    md = re.sub(r"\s*(\ufffd|↩)→\s*", " ", md)
    md = md.replace("\ufffd", "")
    md = re.sub(r"(\d{1,2})\s?⃝", r"(\1)", md)
    try:
        sys.path.insert(0, HERE)
        import mdnorm
        md2, _ = mdnorm.normalise(md)
        md = md2
    except Exception:
        pass
    try:
        import mdrepo_polish
        md = mdrepo_polish.squeeze(md)  # blank-line runs outside code
    except Exception:
        pass
    return md.rstrip("\n") + "\n"


# ---------------------------------------------------------------------------
# Book mode
# ---------------------------------------------------------------------------
def section_bounds(outline, npages, max_pages):
    """Chapter boundaries for a long specification: the outline's top-level
    entries, but an entry spanning more than `max_pages` pages is replaced by
    itself (its lead-in text) and its children, recursively, so a 150-page
    clause ("10 SPDM messages") becomes one file per message section.
    outline rows: (depth, page, y, title). -> [[page, title, ""]]"""
    rows = [o for o in outline if o[1] >= 1]

    def span_end(i):
        d = rows[i][0]
        for j in range(i + 1, len(rows)):
            if rows[j][0] <= d:
                return rows[j][1]
        return npages + 1

    out = []

    def take(i):
        d, pg, _y, title = rows[i]
        out.append([pg, title, ""])
        if span_end(i) - pg <= max_pages:
            return
        j = i + 1
        while j < len(rows) and rows[j][0] > d:
            if rows[j][0] == d + 1:
                take(j)
            j += 1

    top = min((o[0] for o in rows), default=0)
    for i, o in enumerate(rows):
        if o[0] == top:
            take(i)
    return out


def printed_sections(blocks):
    """[[page, title, anchor]] of the top-level printed headings: "1 Title",
    "2 Title", ... in order, and an unnumbered References / Bibliography /
    Appendix / Acknowledgments heading. The numbers must run 1, 2, 3 ...
    (a heading-shaped line out of sequence is not a section)."""
    out, want = [], 1
    for blk in blocks:
        if blk.kind != "h" or not blk.lines:
            continue
        t = re.sub(r"\s+", " ", " ".join(l.text for l in blk.lines)).strip()
        m = re.match(r"^(\d{1,2})\.?\s+(?=\S)", t)
        if m and "." not in t[:m.end()].rstrip(". ") and int(m.group(1)) == want:
            out.append([blk.page, t, t])
            want += 1
        elif not m and want > 1 and re.match(
                r"^(references|bibliography|acknowledge?ments?|appendix(\s+[a-z])?\b.*)$", t, re.I):
            out.append([blk.page, t, t])
    return out


CITE_RE = re.compile(r"(?<![\[\\!])\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\](?![(:\]])")


ANCHOR_KIND = {"listing": "listing", "figure": "fig", "fig.": "fig", "table": "table", "algorithm": "algorithm",
               "algo.": "algorithm", "example": "example", "code": "listing", "program": "listing", "lst.": "listing"}


def block_ids(bl):
    """[(page, y, anchor id, label)] for the blocks of one chapter that a link
    can point at: a captioned listing / figure / table ("listing-42",
    "fig-9", positioned at the block the caption belongs to) and a heading
    ("section-5.2" when numbered, else its slug)."""
    out = []
    for k, x in enumerate(bl):
        t = re.sub(r"\s+", " ", " ".join(l.text for l in x.lines)).strip() if x.lines else ""
        if x.kind == "cap":
            m = CAPTION_START.match(t)
            kind = ANCHOR_KIND.get(m.group(1).lower()) if m else None
            if not kind:
                continue
            num = m.group(2) + (m.group(3) or "")
            tgt = x
            for j in (k - 1, k + 1):
                if 0 <= j < len(bl) and bl[j].kind in ("code", "fig", "table"):
                    tgt = bl[j]
                    break
            out.append((tgt.page, tgt.y, "%s-%s" % (kind, num), m.group(0)))
        elif x.kind == "h" and t:
            m = re.match(r"^((?:\d+|[A-Z])(?:\.\d+)*)\.?\s", t)
            aid = "section-" + m.group(1) if m else re.sub(r"[^\w-]+", "-", t.lower()).strip("-")
            if aid:
                out.append((x.page, x.y, aid, t))
    return out


def resolve_jumps(files, targets):
    """The PDF's internal links (`[2](jump:page:y:name:word)`, written by
    render_inline) become links to the anchor of the listing / figure /
    section at their destination, in whichever chapter file holds it:
    `[2](005%20Step....md#listing-2)`, or `#listing-2` in the same file. The
    link's printed words name it when they can ("listing 42", "Fig 9",
    "Section 8", "see 5.2": the number and the word before it); otherwise
    the destination does: the first anchored block at or below the link's
    target point on its page. What resolves to nothing stays text."""
    import urllib.parse
    byid = {}
    for t in targets:
        byid.setdefault(t[2], t)

    def by_text(text, word, name):
        text = re.sub(r"\\(.)", r"\1", text).strip()
        word = word.lower()
        nm = name.split(".")[0].lower()
        num = re.match(r"^\(?((?:\d+|[A-Z])(?:[.-]\d+)*)\)?$", text)
        if num:
            n = num.group(1)
            if word.startswith("listing") or nm == "listing" or nm == "lstlisting":
                return "listing-" + n
            if word.startswith("fig") or nm == "figure":
                return "fig-" + n
            if word.startswith("table") or nm == "table":
                return "table-" + n
            if word.startswith(("section", "chapter", "appendix", "see")) or nm in ("section", "subsection",
                                                                                   "subsubsection", "chapter"):
                return "section-" + n
            if "." in n:
                return "section-" + n
        m = re.match(r"^(listing|figure|fig\.?|table|section)\s+((?:\d+|[A-Z])(?:\.\d+)*)$", text, re.I)
        if m:
            k = m.group(1).lower().rstrip(".")
            return {"listing": "listing-", "figure": "fig-", "fig": "fig-", "table": "table-",
                    "section": "section-"}[k] + m.group(2)
        return None

    for fi, (name, md) in enumerate(files):
        def sub(m):
            text, pg, y, nm, word = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), m.group(5)
            aid = None
            if pg > 0:
                cand = sorted((t for t in targets if t[0] == pg and t[1] >= y - 8), key=lambda t: t[1])
                if cand:
                    aid = cand[0][2]
            want = by_text(text, word, nm)
            if want and want in byid:
                # the printed number wins over the destination: LaTeX puts a
                # float's anchor where it was declared, so "listing 4" can
                # point at the page of listing 3
                aid = want
            if aid is None or aid not in byid:
                return text
            f = byid[aid][3]
            return "[%s](%s#%s)" % (text, "" if f == name else urllib.parse.quote(f), aid)
        files[fi][1] = re.sub(r"\[((?:[^\]\\]|\\.)*)\]\(jump:(-?\d+):(-?\d+):([^:)]*):([^)]*)\)", sub, md)


def target_lines(md, targets):
    """[(anchor id, line)] of a chapter's anchored blocks in its final text: a
    listing's opening fence, a figure's image, else the caption; a heading's
    own line."""
    lines = md.split("\n")
    out, seen = [], set()
    for pg, y, aid, name, label in targets:
        if aid in seen:
            continue
        hit = None
        if not CAPTION_START.match(label) or aid.split("-")[0] not in set(ANCHOR_KIND.values()):
            for k, l in enumerate(lines):
                h = re.match(r"^#{1,6} (.*)$", l)
                if h and norm(h.group(1)) == norm(label):
                    hit = k
                    break
        else:
            for k, l in enumerate(lines):
                if l.startswith(("*" + label, "**" + label)) or \
                        l.startswith(("*" + label.rstrip(".:") + "*", "**" + label.rstrip(".:") + "**")):
                    hit = k
                    j = k - 1
                    while j >= 0 and not lines[j].strip():
                        j -= 1
                    if j >= 0 and re.match(r"^`{3,}\s*$", lines[j]):
                        j -= 1
                        while j >= 0 and not re.match(r"^`{3,}", lines[j]):
                            j -= 1
                        hit = max(j, 0)
                    elif j >= 0 and lines[j].startswith("!["):
                        hit = j
                    break
        if hit is not None:
            seen.add(aid)
            out.append((aid, hit + 1))
    return out


def link_citations(files):
    """A numbered bibliography ("References": "- [1] ...", "- [2] ...") becomes
    an ordered list whose entries carry anchors (ref-N, in the chapter's .anc
    file), and every "[N]" citation in the book's prose a link to its entry,
    `[[1]](015%20References.md#ref-1)` (ruling 1's literal label; a group
    "[1, 3]" keeps its brackets around one link per number): the viewer
    hides the brackets of a bare "[1]" ("Avatar2[1]" read "Avatar21"), and gd
    now jumps to the entry. files: [[name, md]], changed in place.
    Returns {name: [(anchor, line)]}."""
    import urllib.parse
    for fi, (name, md) in enumerate(files):
        lines = md.split("\n")
        head = None
        for k, ln in enumerate(lines):
            m = re.match(r"^(#{1,6}) (.*)$", ln)
            if m:
                head = k if REFS_HEAD.match(strip_num(m.group(2)).strip()) else None
                if head is not None:
                    break
        if head is None:
            continue
        ents = [(k, re.match(r"^- \[(\d{1,3})\] ", ln)) for k, ln in enumerate(lines) if k > head]
        ents = [(k, int(m.group(1))) for k, m in ents if m]
        if not ents or [n for _, n in ents] != list(range(1, len(ents) + 1)):
            continue
        refs = {n for _, n in ents}
        anc = []
        for k, n in ents:
            lines[k] = "%d. " % n + lines[k][len("- [%d] " % n):]
            anc.append(("ref-%d" % n, k + 1))
        files[fi][1] = "\n".join(lines)
        target = urllib.parse.quote(name)
        for fj, (other, omd) in enumerate(files):
            pre = "" if fj == fi else target
            out, fence = [], False
            for k, ln in enumerate(omd.split("\n")):
                if re.match(r"^\s*`{3,}", ln):
                    fence = not fence
                if fence or re.match(r"^\s*`{3,}", ln) or ln.startswith("#") or (fj == fi and k > head):
                    out.append(ln)
                    continue
                parts = re.split(r"(`+[^`]*`+|<https?://[^>]*>|\]\([^)]*\))", ln)
                for q in range(0, len(parts), 2):
                    def cite(m):
                        ns = [int(x) for x in re.findall(r"\d+", m.group(1))]
                        if not all(x in refs for x in ns):
                            return m.group(0)
                        if len(ns) == 1:
                            return "[[%d]](%s#ref-%d)" % (ns[0], pre, ns[0])
                        body = re.sub(r"\d+", lambda d: "[%s](%s#ref-%s)" % (d.group(0), pre, d.group(0)), m.group(1))
                        return "\\[" + body + "\\]"
                    parts[q] = CITE_RE.sub(cite, parts[q])
                out.append("".join(parts))
            files[fj][1] = "\n".join(out)
        return {name: anc}
    return {}


def book(pdf, out_dir, chapters_tsv=None, url="", split_pages=None):
    slug = os.path.basename(out_dir.rstrip("/"))
    doc = Doc(pdf, url=url)
    doc.slug = slug
    for p in doc.pages:
        PAGE_BY_N[p.n] = p
    tmp_media = os.path.join(out_dir, ".media.new")
    shutil.rmtree(tmp_media, ignore_errors=True)
    doc.media = (tmp_media, "media/")
    # chapter boundaries
    bounds = []
    if chapters_tsv and os.path.exists(chapters_tsv):
        for row in open(chapters_tsv, encoding="utf-8"):
            c = row.rstrip("\n").split("\t")
            if len(c) >= 2 and c[0].strip().isdigit():
                bounds.append([int(c[0]), c[1].strip(), c[2].strip() if len(c) > 2 else ""])
    if not bounds and split_pages:
        npages = max((p.n for p in doc.pages), default=1)
        bounds = section_bounds(doc.outline, npages, split_pages)
    # an article whose outline names nothing but its own title (an LNCS /
    # SSTIC paper: one bookmark) is split at its printed top-level headings
    thin = not bounds and len(doc.outline) <= 1
    if not bounds:
        d0 = [o for o in doc.outline if o[0] == 0]
        bounds = [[o[1], o[3], ""] for o in d0]
    b = Builder(doc, book=True)
    # chapter-level outline entries become the chapters' h1: their depth
    depth0 = min((o[0] for o in doc.outline), default=0)
    blocks = b.run(doc.pages)
    if thin:
        tops = printed_sections(blocks)
        if len(tops) >= 3:
            bounds = bounds[:1] + tops
    # locate each boundary: (page, y).  The chapter's heading block when it
    # can be found on its page (by the map's anchor text, else by the title),
    # else the outline destination, else the top of the page.
    oy = {}
    for d, pg, y, t in doc.outline:
        oy.setdefault((pg, norm(strip_num(t))), y)
    pos = []
    for pg, title, anchor in bounds:
        y = None
        tkey = norm(strip_num(title))
        akey = norm(anchor) if anchor else None
        for blk in blocks:
            if blk.page != pg or not blk.lines or blk.kind not in ("h", "p", "li"):
                continue
            t = " ".join(l.text for l in blk.lines)
            if (akey and (norm(t) == akey or norm(t).startswith(akey))) or \
                    (blk.kind == "h" and norm(strip_num(t)) == tkey):
                y = blk.y - 0.5
                break
        if y is None:
            y = oy.get((pg, tkey), -1.0)
            y = y - 2 if y > 0 else -1.0
        pos.append((pg, y, title))
    chapters = []
    if pos and (pos[0][0] > 1 or pos[0][1] > 0):
        chapters.append(((1, -1.0), "Front Matter", []))
    for pg, y, title in pos:
        chapters.append(((pg, y), title, []))
    for blk in blocks:
        key = (blk.page, blk.y)
        target = chapters[0] if chapters else None
        for ch in chapters:
            if key >= ch[0]:
                target = ch
            else:
                break
        if target is not None:
            target[2].append(blk)
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if re.match(r"^\d{3} .*\.(md|txt|anc)$", f):
            os.remove(os.path.join(out_dir, f))
    written = 0
    files = []
    targets = []                    # (page, y, anchor id, file, caption label / heading text)
    for (start, title, bl) in chapters:
        if not bl:
            continue
        if re.match(r"^(index|general index|subject index)$", title.strip(), re.I):
            # a back-of-book index points at printed page numbers that the
            # chapter files do not have
            continue
        ctx = Ctx(b, url)
        ids = block_ids(bl)
        # the chapter's own heading block becomes its h1
        first_h = next((k for k, x in enumerate(bl[:3]) if x.kind == "h"), None)
        heads = [x for x in bl if x.kind == "h"]
        if first_h is not None and norm(strip_num(" ".join(l.text for l in bl[first_h].lines))) == norm(strip_num(title)):
            del bl[first_h]
        # levels: the chapter is h1; nested outline levels follow
        for x in heads:
            if not isinstance(x.level, int):
                continue
        lv = [x.level for x in bl if x.kind == "h"]
        # the chapter's top headings are h2 whatever depth the outline gave them
        base_shift = 2 - min(lv) if lv else 0
        for x in bl:
            if x.kind == "h":
                x.level = x.level + base_shift
        md = render_blocks(ctx, bl, title=title)
        md = nest_headings(post(md))
        if len(re.sub(r"\s", "", md)) < 3 + len(re.sub(r"\s", "", title)):
            continue
        written += 1
        name = "%03d %s.md" % (written, title.replace("/", "-")[:140])
        files.append([name, md])
        targets += [(pg, y, aid, name, label) for pg, y, aid, label in ids]
    resolve_jumps(files, targets)
    anchors = link_citations(files)
    for name, md in files:
        rows = anchors.get(name, []) + target_lines(md, [t for t in targets if t[3] == name])
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            fh.write(md)
        if rows:
            with open(os.path.join(out_dir, name[:-3] + ".anc"), "w", encoding="utf-8") as fh:
                fh.write("".join("%s\t%d\n" % a for a in rows))
    media = os.path.join(out_dir, "media")
    shutil.rmtree(media, ignore_errors=True)
    if os.path.isdir(tmp_media) and os.listdir(tmp_media):
        os.rename(tmp_media, media)
    else:
        shutil.rmtree(tmp_media, ignore_errors=True)
    open(os.path.join(out_dir, ".complete"), "w").close()
    sys.stderr.write("pdf2md: %s: %d chapters, %d figures\n" % (slug, written, len(set(doc.media_files))))


# ---------------------------------------------------------------------------
# Text mode: repair pdftotext output when the PDF itself cannot be had
# ---------------------------------------------------------------------------
def repair_text(txt, title=None, pdf_url=""):
    """Best effort on plain pdftotext output (no geometry): ligatures, page
    numbers and form feeds, hyphenation, lines joined into paragraphs, URLs
    rejoined, blank-line runs."""
    for k, v in LIGATURES.items():
        txt = txt.replace(k, v)
    txt = txt.replace("\f", "\n")
    txt = re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", "", txt)
    lines = [l.rstrip() for l in txt.split("\n")]
    # running lines: a short line repeated 3+ times verbatim
    cnt = collections.Counter(l.strip() for l in lines if 0 < len(l.strip()) < 80)
    rep = {l for l, n in cnt.items() if n >= 3 and not re.match(r"^[\W\d]*$", l) and len(l.split()) <= 10}
    vocab = collections.Counter(w.lower() for w in re.findall(r"[A-Za-z]+", txt))
    paras, cur = [], []

    def flush():
        if cur:
            paras.append(cur[:])
            cur.clear()
    for l in lines:
        s = l.strip()
        if not s:
            flush()
            continue
        if re.match(r"^(\d{1,4}|[ivxlc]{1,6})$", s) or s in rep:
            continue
        if LEADERS.search(s):
            continue
        cur.append(s)
    flush()
    out = []
    for p in paras:
        text = p[0]
        for s in p[1:]:
            m = re.search(r"([A-Za-z]+)-$", text)
            if m and re.match(r"[a-z]", s):
                w2 = re.match(r"[a-z]+", s).group(0)
                joined = (m.group(1) + w2).lower()
                text = (text[:-1] if vocab.get(joined, 0) or not (vocab.get(m.group(1).lower(), 0) > 2 and vocab.get(w2, 0) > 2) else text) + s
            elif re.search(r"(https?://\S*[/_.\-=?&#%~])$", text) and re.match(r"^[\w/#%.~-]", s):
                text += s
            else:
                text += " " + s
        out.append(text)
    # figure labels read out one per paragraph (no geometry to place them):
    # a run of four or more paragraphs of one to three words goes
    keep, run = [], []
    for t in out + [None]:
        if t is not None and len(t.split()) <= 3 and not CAPTION_RE.match(t) and not HEADNUM.match(t) \
                and not UNNUMBERED_HEADS.match(t):
            run.append(t)
            continue
        if len(run) < 4:
            keep.extend(run)
        run = []
        if t is not None:
            keep.append(t)
    out = keep
    md = []
    for t in out:
        if CAPTION_RE.match(t):
            link = " ([the figure is in the PDF](%s))" % pdf_url if pdf_url else ""
            md.append("*" + esc(t) + "*" + link)
        elif HEADNUM.match(t) and len(t) < 80 and not t.endswith("."):
            m = HEADNUM.match(t)
            comps = len(re.findall(r"\d+", m.group(1))) or 1
            md.append("#" * min(6, comps + 2) + " " + esc(t))
        elif UNNUMBERED_HEADS.match(t):
            md.append("### " + esc(t))
        else:
            t = esc(t)
            t = re.sub(r"(?<![<(])\b(https?://[^\s<>]+[^\s<>.,;:)])", r"<\1>", t)
            t = re.sub(r"^(#{1,6}\s|>|[-+]\s|\d{1,9}[.)]\s|\|)", lambda m: "\\" + m.group(0), t)
            md.append(t)
    body = "\n\n".join(md)
    if title:
        body = "# " + title + "\n\n" + body
    return post(body)


# ---------------------------------------------------------------------------
# Single pages and the library's PDF pages
# ---------------------------------------------------------------------------
def resolve_pdf_url(url):
    """The address that serves the PDF itself."""
    url = url.split("#")[0]
    m = re.match(r"https?://arxiv\.org/abs/(.*)", url)
    if m:
        return "https://arxiv.org/pdf/" + m.group(1)
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/blob/(.*)", url)
    if m:
        return "https://raw.githubusercontent.com/%s/%s" % (m.group(1), m.group(2))
    return url


def fetch_pdf(url):
    """Path of the cached PDF for url (downloaded once)."""
    url = resolve_pdf_url(url)
    os.makedirs(PDFCACHE, exist_ok=True)
    path = os.path.join(PDFCACHE, hashlib.sha256(url.encode()).hexdigest() + ".pdf")
    if os.path.exists(path) and open(path, "rb").read(4) == b"%PDF":
        return path
    part = path + ".part"
    r = subprocess.run(["curl", "-fsSL", "--compressed", "--max-time", "120", "-A",
                        "Mozilla/5.0 (X11; Linux x86_64) " + UA, url, "-o", part], capture_output=True)
    if r.returncode == 0 and os.path.exists(part):
        head = open(part, "rb").read(4)
        if head == b"%PDF":
            os.rename(part, path)
            return path
        if head[:2] == b"\x1f\x8b" and shutil.which("ps2pdf"):
            # a gzipped PostScript paper
            import gzip
            ps = path + ".ps"
            with gzip.open(part) as fi, open(ps, "wb") as fo:
                fo.write(fi.read())
            subprocess.run(["ps2pdf", ps, path], capture_output=True)
            os.remove(ps)
            os.remove(part)
            if os.path.exists(path) and open(path, "rb").read(4) == b"%PDF":
                return path
    if os.path.exists(part):
        os.remove(part)
    return None


def outline_range(doc_outline, title, npages):
    """(first, last) pages of the top-level outline entry called title."""
    tops = sorted((pg, t) for d, pg, y, t in doc_outline if d == 0 and pg > 0)
    for i, (pg, t) in enumerate(tops):
        if norm(t) == norm(title):
            last = tops[i + 1][0] - 1 if i + 1 < len(tops) else npages
            return pg, max(pg, last)
    return None


def page(pdf, title=None, url="", kind="", first=None, last=None, shift=0, chapter=None):
    if chapter:
        full = Doc(pdf, url=url, kind=kind or "paper", first=1, last=1)
        npages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(
            ["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
        rng = outline_range(full.outline, chapter, npages)
        if not rng:
            die("no top-level outline entry %r" % chapter)
        first, last = rng
        # the whole manual is read so its running heads and folios are known
        # from every page; then only the chapter's pages are converted
        doc = Doc(pdf, url=url, kind=kind or "paper")
        doc.pages = [p for p in doc.pages if first <= p.n <= last]
        doc.outline = [o for o in full.outline if first <= o[1] <= last]
        # the chapter's own entry is the page title (h1); sections follow
    else:
        doc = Doc(pdf, url=url, kind=kind, first=first, last=last)
    doc.slug = "page"
    return convert_doc(doc, title=title, shift=shift, url=url, chapter=bool(chapter))


REGISTRY = os.path.join(HERE, "pdf_pages.tsv")


def load_registry():
    rows = []
    for row in open(REGISTRY, encoding="utf-8"):
        if not row.strip() or row.startswith("#"):
            continue
        c = row.rstrip("\n").split("\t")
        c += [""] * (6 - len(c))
        rows.append({"key": c[0], "pdf": c[1], "title": c[2], "kind": c[3], "mode": c[4], "note": c[5]})
    return rows


def type3_unreadable(raw):
    """MuPDF's text of a PDF whose fonts it cannot map (Type 3 bitmaps from
    dvips): U+FFFD or C0 control codes where characters belong, or nearly
    every word on a line of its own (Erosa & Hendren's "Taming control flow"
    scan: 'In / the / Pro / ceedings')."""
    n = max(1, len(raw))
    if raw.count("\ufffd") > 0.01 * n:
        return True
    if len(re.findall(r"[\x01-\x08\x0e-\x1f]", raw)) > 0.002 * n:
        lines = [l for l in raw.split("\n") if l.strip()]
        single = sum(1 for l in lines if len(l.split()) <= 1)
        return bool(lines) and single > 0.5 * len(lines)
    return False


def build_page(r, out=None):
    """Rebuild one registry row into the webcache.  Modes:
         full            # title, then the converted PDF
         stub            the page's citation stub (everything up to its
                         "## Full text" line) is kept, the paper follows
                         with its headings one level down
         chapter:<T>     the pages of top-level outline entry T
         text            no PDF can be fetched: repair the stored
                         pdftotext text in place
    """
    key = r["key"]
    cf = os.path.join(CACHE, hashlib.sha256(key.encode()).hexdigest() + ".txt")
    mode = r["mode"] or "full"
    old = open(cf, encoding="utf-8", errors="replace").read() if os.path.exists(cf) else ""
    head = ""
    if mode in ("stub", "stub-text"):
        m = re.search(r"(?m)^## Full text\s*$", old)
        if not m:
            return "no stub header in %s" % cf
        head = old[:m.end()].rstrip("\n") + "\n\n"
    if mode in ("text", "stub-text"):
        src = os.path.join(PDFCACHE, "text", hashlib.sha256(key.encode()).hexdigest() + ".txt")
        if not os.path.exists(src):
            # keep the original pdftotext output aside, once, so a rebuild
            # repairs the same text again rather than its own output
            body = old[len(head):] if head else re.sub(r"\A# .*\n+", "", old)
            os.makedirs(os.path.dirname(src), exist_ok=True)
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(body)
        body = open(src, encoding="utf-8").read()
        md = repair_text(body, None if head else r["title"], resolve_pdf_url(r["pdf"]))
        if head:
            md = re.sub(r"(?m)^(#{1,5}) ", r"#\1 ", md)
    else:
        pdf = fetch_pdf(r["pdf"])
        if not pdf:
            return "fetch failed: %s" % r["pdf"]
        if mode.startswith("chapter:"):
            md = page(pdf, title=r["title"], url=r["pdf"], kind=r["kind"], chapter=mode[8:])
        elif head:
            md = page(pdf, title=None, url=r["pdf"], kind=r["kind"], shift=1)
        else:
            md = page(pdf, title=r["title"], url=r["pdf"], kind=r["kind"])
        raw = subprocess.run(["mutool", "draw", "-F", "txt", "-o", "-", pdf], capture_output=True).stdout.decode("utf-8", "replace")
        if type3_unreadable(raw):
            # bitmap (Type 3) fonts with no character map: MuPDF has only
            # U+FFFD or control codes to offer (dvips digits come out as
            # \x01..\x09) and places every glyph on its own line, so the
            # geometry is useless too; pdftotext's glyph-name guesses and
            # block order read better
            txt = subprocess.run(["pdftotext", "-nopgbrk", pdf, "-"], capture_output=True).stdout.decode("utf-8", "replace")
            md = repair_text(txt, None if head else r["title"], r["pdf"])
            if head:
                md = re.sub(r"(?m)^(#{1,5}) ", r"#\1 ", md)
    md = head + md
    if head:
        md = nest_headings(md)
    target = out or cf
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(md)
    os.replace(tmp, target)
    return "ok %d lines" % md.count("\n")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd = a[0]

    def opt(name, default=None):
        if name in a:
            i = a.index(name)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return default
    if cmd == "book":
        ch = opt("--chapters")
        url = opt("--url", "")
        sp = opt("--split-pages")
        book(a[1], a[2], ch, url, int(sp) if sp else None)
    elif cmd == "page":
        title = opt("--title")
        url = opt("--url", "")
        kind = opt("--kind", "")
        first = opt("--first")
        last = opt("--last")
        shift = int(opt("--shift", "0"))
        chapter = opt("--chapter")
        sys.stdout.write(page(a[1], title, url, kind, int(first) if first else None,
                              int(last) if last else first and int(first), shift, chapter))
    elif cmd == "text":
        title = opt("--title")
        sys.stdout.write(repair_text(sys.stdin.read(), title))
    elif cmd == "pages":
        only = opt("--only")
        out = opt("--out")
        listing = "--list" in a
        for r in load_registry():
            if only and only not in r["key"] and only not in r["title"]:
                continue
            if listing:
                print("%s\t%s\t%s" % (hashlib.sha256(r["key"].encode()).hexdigest()[:12], r["mode"], r["title"]))
                continue
            dst = None
            if out:
                os.makedirs(out, exist_ok=True)
                dst = os.path.join(out, hashlib.sha256(r["key"].encode()).hexdigest() + ".txt")
            try:
                res = build_page(r, dst)
            except SystemExit as e:
                res = "error: %s" % e
            except Exception as e:      # one bad PDF must not stop the rest
                import traceback
                traceback.print_exc()
                res = "error: %r" % e
            print("%s\t%s\t%s" % (hashlib.sha256(r["key"].encode()).hexdigest()[:12], res, r["title"][:60]),
                  flush=True)
    else:
        die("unknown command %r" % cmd)


if __name__ == "__main__":
    main()
