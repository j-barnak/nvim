"""Tame the (Q)emu (SSTIC 2024, Cauquil): the PDF book in Books.

"Tame the (q)emu: debug firmware on custom emulated board" (Damien Cauquil,
SSTIC 2024, 61 pages, LNCS layout, one PDF bookmark) is built by
pdf_build.sh book mode -> pdf2md.py into
Resources/docs/books/books-security/tame-the-qemu-sstic-2024, one file per
printed top-level section (the title page + abstract, 1 .. 13, References).

Checks:
  sections      the 15 files, in order, with the PDF's own section titles
  headings      every printed heading, numbered as printed, at its level
                (section = h1, x.y = h2) and nothing else is a heading
  coverage      >= 99% of the words on every PDF page (pdftotext -layout,
                running head dropped, hyphenation undone) are in the book,
                and no paragraph is written twice
  code          60 fenced blocks (57 numbered listings + 3 inline snippets),
                every one with a language, every listing caption right after
                its block, no line-number gutter left, byte-exact against the
                PDF's own glyph grid (pdftotext -bbox, independent of MuPDF)
  furniture     no running head, author running head, folio, or "Listing N."
                orphan
  notes/refs    footnote 1 is a GFM footnote with its link; the 12
                references are list items, each with a clickable URL
  figures       12 figures, rendered into media/, each with its caption
  viewer        (headless nvim, the real docs.lua) the Books row, the chapter
                picker rows, :DocsFile for the set, scoped :DocsGrep hits

The PDF checks need the source PDF in pdf2md's cache
(~/.cache/nvim/docs-html/pdf/<sha256(url)>.pdf) and skip without it.
"""
import collections
import glob
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
CONFIG = os.path.normpath(os.path.join(TOOLS, "..", ".."))
DOCS = os.path.join(CONFIG, "Resources", "docs")
SLUG = "tame-the-qemu-sstic-2024"
BOOK = os.path.join(DOCS, "books", "books-security", SLUG)
TITLE = "Tame the (Q)emu: debug firmware on custom emulated board (SSTIC 2024)"  # the owner's title (2026-12-01)
PROMPT = "Tame the (Q)emu> "
URL = ("https://www.sstic.org/media/SSTIC2024/SSTIC-actes/tame_the_qemu_debug_firmware_on_custom_emulated_bo/"
       "SSTIC2024-Article-tame_the_qemu_debug_firmware_on_custom_emulated_board-cauquil_gwqDg32.pdf")
PDF = os.path.join(os.path.expanduser("~/.cache/nvim/docs-html/pdf"), hashlib.sha256(URL.encode()).hexdigest() + ".pdf")

SECTIONS = [
    "001 Tame the (q)emu: debug firmware on custom emulated board.md",
    "002 1 Introduction.md",
    "003 2 The QEMU Object Model.md",
    "004 3 Methodology.md",
    "005 4 Step 1: creating a skeleton for our custom board.md",
    "006 5 Step 2: adding a new SAMD21 MCU in QEMU.md",
    "007 6 Step 3: loading a firmware into memory.md",
    "008 7 Step 4: implementing SAMD21 core peripherals.md",
    "009 8 Step 5: implementing SERCOM peripherals.md",
    "010 9 Step 6: implementing SAMD21 GPIO peripheral.md",
    "011 10 Step 7: putting everything together.md",
    "012 11 Debugging our custom board.md",
    "013 12 Discussion.md",
    "014 13 Conclusion.md",
    "015 References.md",
]

# the printed headings of the paper, file by file
HEADINGS = {
    "001": ["# Tame the (q)emu: debug firmware on custom emulated board"],
    "002": ["# 1 Introduction", "## 1.1 Why emulating devices with QEMU?", "## 1.2 State of the Art",
            "## 1.3 Contribution"],
    "003": ["# 2 The QEMU Object Model", "## 2.1 QEMU devices lifecycle",
            "## 2.2 Definition of object classes in QEMU", "## 2.3 Communication between objects",
            "## 2.4 Assembling components like Lego bricks", "## 2.5 QEMU source code tree"],
    "004": ["# 3 Methodology", "## 3.1 Introducing Quarkslab’s Lil’Board", "## 3.2 Hardware overview",
            "## 3.3 Determining the missing bricks and their dependencies", "## 3.4 Planning the implementation"],
    "005": ["# 4 Step 1: creating a skeleton for our custom board", "## 4.1 Board state structure",
            "## 4.2 Board type definition", "## 4.3 Modifying the build system", "## 4.4 Building QEMU"],
    "006": ["# 5 Step 2: adding a new SAMD21 MCU in QEMU", "## 5.1 Creating a skeleton for our SAMD21 MCU",
            "## 5.2 Let’s add an ARM Cortex-M0+ CPU", "## 5.3 Defining SAMD21 MCU memory regions",
            "## 5.4 Defining a clock for our CPU", "## 5.5 Using our MCU in our custom board type",
            "## 5.6 Updating QEMU build system"],
    "007": ["# 6 Step 3: loading a firmware into memory"],
    "008": ["# 7 Step 4: implementing SAMD21 core peripherals", "## 7.1 System controller (SYSCTRL)",
            "## 7.2 Generic clock controller (GCLK)", "## 7.3 Power manager"],
    "009": ["# 8 Step 5: implementing SERCOM peripherals", "## 8.1 Adding support for USART protocol",
            "## 8.2 Adding support for SPI master", "## 8.3 Creating our default 6 SERCOM interfaces"],
    "010": ["# 9 Step 6: implementing SAMD21 GPIO peripheral",
            "## 9.1 Creating a new object type and associated source file",
            "## 9.2 Handling read and write operations on MMIO registers",
            "## 9.3 Adding our GPIO peripheral to SAMD21"],
    "011": ["# 10 Step 7: putting everything together",
            "## 10.1 Connecting the QEMU console to our *SERCOM0* interface",
            "## 10.2 Creating and plugging an external SPI Flash"],
    "012": ["# 11 Debugging our custom board", "## 11.1 Testing UART and SPI communication",
            "## 11.2 Debugging a firmware with GDB"],
    "013": ["# 12 Discussion"],
    "014": ["# 13 Conclusion"],
    "015": ["# References"],
}

# fence language of every block, in book order
LANGS = (["c"] * 4                                  # 2: listings 1-4
         + ["c"] * 5 + ["meson", "bash"]            # 4: listings 5-11
         + ["c"] * 15 + ["meson"]                   # 5: listings 12-27
         + ["console", "c"]                         # 6: two snippets
         + ["c"] * 9                                # 7: listings 28-36
         + ["c"] * 12                               # 8: listings 37-48
         + ["c"] * 3 + ["c"] + ["c"]                # 9: listings 49-51, snippet, 52
         + ["c", "c", "console"]                    # 10: listings 53-55
         + ["console", "gdb"])                      # 11: listings 56-57

# lines that only a byte-exact conversion gets right
EXACT_LINES = [
    "  case A_SERCOM_DATA:",                                    # a fragment indented as printed
    "CHR>>> H  e  l  l  o     W  o  r  l  d     !",             # spaced program output
    "static void lilboard_machine_class_init(ObjectClass *oc, void *data)",   # a wrapped line rejoined
    "  /* Private to qdev / bus.  */",                          # two spaces, raised "*/"
    "=> 0x280:        push        {r4, r5, r6, lr}",
    "| | | | '_ \\  | |   | | |/|  _ \\ / _ \\ / _` | '__/ _` |",
    " $ ./qemu-system-arm -M qb-lilboard -serial stdio -kernel ./firmware.bin -s -S",
    "        .read =  samd21_port_read,",
    "warning: No executable has been specified and target does not support",
]
# Listing 49 keeps its two consecutive blank lines (gutter numbers 6 and 7)
EXACT_RUNS = ["  qemu_irq irq;\n\n\n  uint32_t out;"]


def files():
    return sorted(f for f in os.listdir(BOOK) if f.endswith(".md"))


def read(name):
    with open(os.path.join(BOOK, name), encoding="utf-8") as fh:
        return fh.read()


def split(md):
    """(prose lines, [(lang, [code lines])]) of a markdown file."""
    prose, blocks, cur = [], [], None
    for ln in md.split("\n"):
        m = re.match(r"^(`{3,})(\S*)\s*$", ln)
        if m and cur is None:
            cur = (m.group(2), [])
            continue
        if m and cur is not None:
            blocks.append(cur)
            cur = None
            continue
        if cur is not None:
            cur[1].append(ln)
        else:
            prose.append(ln)
    return prose, blocks


def words(t):
    for k, v in {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}.items():
        t = t.replace(k, v)
    return [w.lower() for w in re.findall(r"[A-Za-z0-9]+", t) if not w.isdigit()]


def need_pdf(tc):
    if not os.path.exists(PDF):
        tc.skipTest("source PDF not cached: %s" % PDF)
    for tool in ("pdftotext", "pdfinfo"):
        if not shutil.which(tool):
            tc.skipTest(tool + " missing")


@unittest.skipUnless(os.path.isdir(BOOK), "book not built")
class Structure(unittest.TestCase):
    def test_sections_in_order(self):
        self.assertEqual(SECTIONS, files())
        self.assertTrue(os.path.exists(os.path.join(BOOK, ".complete")))

    def test_headings(self):
        for f in files():
            prose, _ = split(read(f))
            got = [l for l in prose if l.startswith("#")]
            self.assertEqual(HEADINGS[f[:3]], got, f)

    def test_one_h1_named_like_the_file(self):
        for f in files():
            first = read(f).split("\n", 1)[0]
            self.assertEqual("# " + f[4:-3], first, f)

    def test_abstract_and_author_block(self):
        md = read(SECTIONS[0])
        self.assertIn("Damien «virtualabs» Cauquil", md)
        self.assertIn("<dcauquil@quarkslab.com>", md)
        self.assertIn("**Abstract.** QEMU is one of the most used software", md)
        self.assertNotIn("```", md, "the e-mail address is not a listing")


@unittest.skipUnless(os.path.isdir(BOOK), "book not built")
class Prose(unittest.TestCase):
    def all_prose(self):
        out = []
        for f in files():
            prose, _ = split(read(f))
            out += [(f, i, l) for i, l in enumerate(prose, 1)]
        return out

    def test_no_page_furniture(self):
        bad = []
        for f, i, l in self.all_prose():
            s = l.strip()
            if re.match(r"^\d{1,3}$", s):
                bad.append((f, i, "folio " + s))
            if s == "Tame the (q)emu: debug firmware on custom emulated board" or \
                    (s == "Damien «virtualabs» Cauquil" and f != SECTIONS[0]):
                bad.append((f, i, "running head"))
            if re.match(r"^(Listing|Fig\.) \d+\.", s):
                bad.append((f, i, "caption outside emphasis: " + s[:40]))
        self.assertEqual([], bad)

    def test_reflowed_paragraphs(self):
        bad = []
        for f, i, l in self.all_prose():
            if re.search(r"[a-z]-$", l) or re.search(r"\b[a-z]{2,}- [a-z]{2,}\b", l):
                bad.append((f, i, l[-60:]))
            if re.search(r"[ﬀ-ﬆ�→]", l):
                bad.append((f, i, "glyph"))
        self.assertEqual([], bad)
        md = "".join(read(f) for f in files())
        # hyphenation undone, compounds kept, a paragraph cut by a float joined
        for s in ("executable files", "SPI-related peripherals", "every read-/write operation",
                  "I^(2)C Flash memory", "(in this case, `ObjectClass`)",
                  "configuring the device for its use in the emulated machine",
                  "it will allocate the corresponding structure, initialize it by calling",
                  "in the build process: `/hw/arm/meson.build`. We add a line",
                  "as we want the SERCOM0 USART interface to be available",
                  # a sentence the listings 42/43 float interrupted
                  "line (usually called *CS*). We will cover how *CS* lines",
                  # italics and bold where the PDF sets them
                  "tools like *Avatar2*[[1]](015%20References.md#ref-1), *Panda*[[12]](",
                  "(stands for *SER*ial *COM*munication)",
                  "(for *G*eneral *P*urpose *I*nput/*O*utput)",
                  "**to understand why it has been implemented this way**",
                  # ruling 13: an identifier with a literal * is a code span, no escape
                  "various `qdev_prop_set*()` functions"):
            self.assertIn(s, md)
        # two paragraphs a listing's gutter numbers used to run together
        self.assertRegex(md, r"after creation\.\n\n")
        self.assertRegex(md, r"\n\nQEMU’s official documentation details")
        self.assertRegex(md, r"\(see \[5\.2\]\([^)]*#section-5\.2\)\)\.\n\nUsing nested structures")

    def test_internal_links(self):
        """The PDF's own cross-references ("listing 42", "Fig 9", "Section 8",
        "see 5.2") are links to anchors recorded in each chapter's .anc file:
        a listing's opening fence, a figure's image, a heading."""
        import urllib.parse
        n = 0
        for f in files():
            md = read(f)
            for m in re.finditer(r"\[([^\]]+)\]\(([^)#]*)#((listing|fig|section)-[\w.]+)\)", md):
                n += 1
                target = urllib.parse.unquote(m.group(2)) or f
                self.assertEqual(m.group(3).split("-", 1)[1], m.group(1), m.group(0))
                with open(os.path.join(BOOK, target[:-3] + ".anc"), encoding="utf-8") as fh:
                    anc = dict(r.rstrip("\n").split("\t") for r in fh if r.strip())
                line = read(target).split("\n")[int(anc[m.group(3)]) - 1]
                want = {"listing": "```", "fig": "![", "section": "#"}[m.group(4)]
                self.assertTrue(line.startswith(want), (m.group(0), line))
        self.assertEqual(66, n)
        md = "\n".join(read(f) for f in files())
        for s_ in ("(listing [42](#listing-42))", "as shown in figure [9](#fig-9)",
                   "Section [8](009%208%20Step%205%3A%20implementing%20SERCOM%20peripherals.md#section-8)"):
            self.assertIn(s_, md)

    def test_no_paragraph_twice(self):
        seen = collections.Counter(l for _, _, l in self.all_prose() if len(l) > 40)
        self.assertEqual([], [l[:60] for l, n in seen.items() if n > 1])

    def test_footnote(self):
        md = read(SECTIONS[1])
        self.assertIn("available on Github[^1] with test firmware", md)
        self.assertIn("[^1]: <https://github.com/quarkslab/sstic-tame-the-qemu>", md)

    def test_references_are_a_linked_list(self):
        """An ordered list 1..12 (its numbers stay visible: the viewer hides the
        brackets of a bare "[1]"), each entry anchored (ref-N in the .anc file)
        with a clickable URL, and every citation in the book a link to it."""
        md = read(SECTIONS[-1])
        lines = md.split("\n")
        items = [l for l in lines if re.match(r"^\d+\. ", l)]
        self.assertEqual(12, len(items))
        with open(os.path.join(BOOK, SECTIONS[-1][:-3] + ".anc"), encoding="utf-8") as fh:
            anc = dict(r.rstrip("\n").split("\t") for r in fh if r.strip())
        for n, it in enumerate(items, 1):
            self.assertTrue(it.startswith("%d. " % n), it)
            self.assertRegex(it, r"<https?://[^ >]+>")
            self.assertTrue(lines[int(anc["ref-%d" % n]) - 1].startswith("%d. " % n), n)
        book = "\n".join(read(f) for f in files())
        # no bare "[N]" citation left (the viewer would show "Avatar21")
        self.assertEqual([], re.findall(r"\w\[\d{1,2}\](?!\()", "\n".join(split(book)[0])))
        cites = re.findall(r"\[\[(\d+)\]\]\(015%20References\.md#ref-(\d+)\)", book)
        self.assertEqual(15, len(cites))
        self.assertTrue(all(a == b for a, b in cites))
        self.assertIn("<https://ww1.microchip.com/downloads/en/DeviceDoc/SAM_D21_DA1_Family_DataSheet_DS40001882F.pdf>",
                      read(SECTIONS[-1]))

    def test_figures(self):
        md = "\n".join(read(f) for f in files())
        # alt text = the label only (the viewer shows it; the caption follows)
        # (the caption on the line right under its image: one figure block)
        # (ruling 23: the label is bold, as the PDF sets it)
        imgs = re.findall(r"^!\[([^\]]*)\]\((media/[^)]+)\)\n\*\*Fig\. (\d+)\.\*\* \S", md, re.M)
        self.assertEqual(list(range(1, 13)), [int(i[2]) for i in imgs])
        for alt, path, n in imgs:
            self.assertTrue(os.path.getsize(os.path.join(BOOK, path)) > 500, path)
            self.assertEqual("Fig. %s" % n, alt)
        # ruling 23: the label bold as in the PDF
        self.assertIn("**Fig. 9.** From *SERCOM0* IRQ to handler execution", md)
        self.assertEqual(12, len(re.findall(r"^!\[", md, re.M)), "no stray figure without its caption")


@unittest.skipUnless(os.path.isdir(BOOK), "book not built")
class Code(unittest.TestCase):
    def blocks(self):
        out = []
        for f in files():
            _, b = split(read(f))
            out += [(f, lang, lines) for lang, lines in b]
        return out

    def test_every_block_fenced_with_its_language(self):
        self.assertEqual(LANGS, [lang for _, lang, _ in self.blocks()])

    def test_listing_captions_follow_their_blocks(self):
        md = "\n".join(read(f) for f in files())
        caps = re.findall(r"^```\n\n\*\*Listing (\d+)\.\*\* ", md, re.M)
        self.assertEqual([str(i) for i in range(1, 58)], caps)

    def test_no_gutter_or_wrap_marks(self):
        bad = []
        for f, lang, lines in self.blocks():
            for l in lines:
                if re.match(r"^\s*\d{1,2}  ", l) or re.search(r"[�→↪⤦]|,→", l) or l != l.rstrip():
                    bad.append((f, l))
        self.assertEqual([], bad)

    def test_exact_lines(self):
        code = {l for _, _, lines in self.blocks() for l in lines}
        self.assertEqual([], [l for l in EXACT_LINES if l not in code])
        bodies = "\n\n".join("\n".join(lines) for _, _, lines in self.blocks())
        self.assertEqual([], [r for r in EXACT_RUNS if r not in bodies])

    def test_byte_exact_against_the_pdf_grid(self):
        """Every code line, rebuilt independently from poppler's word boxes
        on the listings' 5.38pt character grid (code column x=82)."""
        need_pdf(self)
        out_lines = [l for _, _, lines in self.blocks() for l in lines if l.strip()]
        pdf_lines = pdf_code_lines()
        import difflib
        ka = [re.sub(r"\s+", " ", l.strip()) for l in out_lines]
        kb = [re.sub(r"\s+", " ", l.strip()) for l in pdf_lines]
        sm = difflib.SequenceMatcher(None, ka, kb, autojunk=False)
        aligned = {a + i: b + i for a, b, n in sm.get_matching_blocks() for i in range(n)}
        bad = [(out_lines[i], pdf_lines[j]) for i, j in aligned.items() if out_lines[i] != pdf_lines[j]]
        self.assertEqual([], bad[:20])
        # (lines holding a backquote from the LM mono font are not rebuilt by
        # the grid reader: its word boxes have another width)
        self.assertGreaterEqual(len(aligned), len(out_lines) - 8)


def pdf_code_lines():
    x = subprocess.run(["pdftotext", "-bbox", PDF, "-"], capture_output=True, text=True).stdout
    cw, x0 = 5.3798, 82.0
    out = []
    for pg in re.split(r"<page ", x)[1:]:
        ws = [(float(a), float(b), float(c), float(d), html.unescape(t)) for a, b, c, d, t in
              re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', pg)]
        arrows = [(w[1] + w[3]) / 2 for w in ws if "→" in w[4]]
        rows = {}
        for w in ws:
            if w[1] < 80 or not (6.5 < w[3] - w[1] < 11.5) or abs((w[2] - w[0]) - len(w[4]) * cw) > 0.6:
                continue
            ym = (w[1] + w[3]) / 2
            key = next((k for k in rows if abs(k - ym) < 2.5), ym)
            rows.setdefault(key, []).append(w)
        for k in sorted(rows):
            r = sorted(rows[k])
            if r[0][0] < x0 - 1:
                continue
            if any(abs(a - k) < 3 for a in arrows) and out:
                out[-1] += " " + " ".join(w[4] for w in r)      # a wrapped line
                continue
            line, end = "", x0
            for w in r:
                gap = int(round((w[0] - end) / cw))
                line += " " * max(1 if line else 0, gap) + w[4]
                end = w[2]
            out.append(line.rstrip())
    return out


@unittest.skipUnless(os.path.isdir(BOOK), "book not built")
class Coverage(unittest.TestCase):
    def test_word_coverage_page_by_page(self):
        need_pdf(self)
        md = "\n".join(read(f) for f in files())
        md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
        outw = collections.Counter(words(md.replace("\\", "")))
        n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", PDF], capture_output=True,
                                                             text=True).stdout).group(1))
        self.assertEqual(61, n)
        tot = miss = 0
        low = []
        for p in range(1, n + 1):
            t = subprocess.run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), PDF, "-"],
                               capture_output=True, text=True).stdout
            lines = t.split("\n")
            k = next(i for i, l in enumerate(lines) if l.strip())
            if p > 1:
                lines = lines[k + 1:]                   # the running head and folio
            t = re.sub(r"([a-z])-\n\s*([a-z])", r"\1\2", "\n".join(lines))
            w = words(t)
            m = sum(1 for x in w if outw[x] == 0)
            tot, miss = tot + len(w), miss + m
            if w and m / len(w) > 0.03:
                low.append((p, round(1 - m / len(w), 3), sorted({x for x in w if outw[x] == 0})[:10]))
        self.assertGreaterEqual(1 - miss / tot, 0.99)
        self.assertEqual([], low)


LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local cap
fz.fzf_exec = function(entries, opts) cap = { entries = entries, opts = opts } end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local res = { rows = {}, grep = {} }
for _, r in ipairs(d._book_rows()) do res.rows[#res.rows + 1] = r.title end
-- the Books menu itself, then this book's chapter picker (a raw fd/find command)
local book_row
for _, r in ipairs(d._book_rows()) do if r.title == req.title then book_row = r end end
if book_row then
  cap = nil
  book_row.open()
  vim.wait(3000, function() return cap ~= nil end)
  if cap and type(cap.entries) == "string" then
    res.chapters = vim.fn.systemlist({ "sh", "-c", "cd " .. vim.fn.shellescape(cap.opts.cwd or ".") .. " && " .. cap.entries })
    res.prompt = cap.opts.prompt
  end
end
local scope = d._set_scope(req.slug)
res.scope = scope
res.files = scope and d._file_entries(scope) or {}
for _, q in ipairs(req.grep) do
  local cmd = d._grep_cmd(q, scope)
  res.grep[q] = vim.fn.systemlist({ "sh", "-c", cmd })
end
vim.fn.writefile({ vim.json.encode(res) }, arg[2])
''')

GREP = ["qemu-system-arm", "gdb-multiarch", "qb-lilboard", "SAMD21", "SERCOM", "sst25vf016b",
        "object_initialize_child", "Lil’Board", "QEMU Object Model", "MemoryRegionOps"]
RES = None


def viewer():
    global RES
    if RES is None:
        if not (shutil.which("nvim") and shutil.which("rg")):
            raise unittest.SkipTest("nvim / rg missing")
        tmp = tempfile.mkdtemp(prefix="tame-qemu-")
        try:
            lua, inp, out = (os.path.join(tmp, n) for n in ("q.lua", "in.json", "out.json"))
            with open(lua, "w") as fh:
                fh.write(LUA)
            with open(inp, "w") as fh:
                json.dump({"title": TITLE, "slug": SLUG, "grep": GREP}, fh)
            subprocess.run(["nvim", "--headless", "-l", lua, inp, out], cwd=CONFIG, capture_output=True, timeout=300)
            with open(out, encoding="utf-8") as fh:
                RES = json.load(fh)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return RES


@unittest.skipUnless(os.path.isdir(BOOK), "book not built")
class Viewer(unittest.TestCase):
    def test_books_menu_row(self):
        rows = viewer()["rows"]
        self.assertIn(TITLE, rows)
        # found by typing "tame qemu" in the Books menu (a short list: fuzzy)
        if shutil.which("fzf"):
            got = subprocess.run(["fzf", "--filter", "tame qemu"], input="\n".join(rows), capture_output=True, text=True).stdout.split("\n")
            self.assertEqual(TITLE, got[0])

    def test_chapter_picker_lists_the_sections_in_order(self):
        r = viewer()
        self.assertEqual(SECTIONS, r.get("chapters"))
        self.assertEqual(PROMPT, r.get("prompt"))

    def test_docsfile_lists_every_section(self):
        r = viewer()
        self.assertEqual(BOOK, r["scope"])
        got = [e.split("  ")[0] for e in r["files"]]
        self.assertEqual(SECTIONS, sorted(got))

    def test_scoped_docsgrep_finds_the_terms(self):
        r = viewer()
        for q in GREP:
            hits = [h for h in r["grep"][q] if h.startswith(BOOK + "/")]
            self.assertTrue(hits, q)
            self.assertEqual([], [h for h in r["grep"][q] if not h.startswith(BOOK + "/")], q)


if __name__ == "__main__":
    unittest.main()
