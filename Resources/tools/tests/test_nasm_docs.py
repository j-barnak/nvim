"""NASM in :Docs: the Netwide Assembler manual (https://www.nasm.us/docs/3.02/,
the newest release; nothing newer under /docs/ or /pub/nasm/releasebuilds/)
frozen as the set nasm-docs (recipe `nasm-docs set content div.contents
nasm,anc,abs,fold,symbols=module:nasm_set_idx`, nasm_prefilter.py, index and
symbols from nasm_set_idx.py), opened by the root row "NASM (Netwide Assembler manual)"
(key `nasm`).

What is checked:
  inventory    one page per chapter / appendix of the upstream Table of
               Contents plus the Index (21), and no per-section copies
               (the `fold` opt: a #section row opens its chapter page);
  index        index.tsv is the Table of Contents in the manual's order:
               chapter -> numbered sections, every row's anchor on its
               heading line;
  rendering    every upstream <pre> is a fence with a language, byte-exact
               and in order; known listings carry the right language; every
               upstream heading id is a heading line with the same text;
               chapter titles are h1; every #section link resolves; the
               Index page is a Term | Sections table row for row; no
               navigation chrome; docs_lint MUST_BE_ZERO = 0;
  symbols      named options, directives, pseudo-instructions, preprocessor
               directives, standard macros, formats, warnings and
               mnemonics land on a line that holds them; every row's name
               is text of its page (docs_grep_audit.lua's rule);
  prefilter    language choice, heading shift and the index table, on
               hand-cut fragments;
and through the real code paths of lua/config/docs.lua in one headless nvim
(fzf-lua's fzf_exec replaced by a recorder): the root row, the NASM menu,
the chapter menu and a chapter's section rows, :DocsSymbol nasm, :DocsFile
nasm and :DocsGrep nasm (M._grep_pipeline).

    python3 -m unittest Resources/tools/tests/test_nasm_docs.py
Nothing is fetched when docsbuild's HTML cache holds the pages.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
TOOLS = os.path.join(CONFIG, "Resources", "tools")
sys.path.insert(0, TOOLS)
import docsbuild as DB  # noqa: E402
import nasm_set_idx as NI  # noqa: E402

SET = "nasm-docs"
BASE = "https://www.nasm.us/docs/3.02/"
DOCS = DB.DOCS
ROOT_NAME = "NASM (Netwide Assembler manual)"
PAGES = ["nasm%02d.html" % i for i in range(1, 15)] + \
    ["nasma%s.html" % c for c in "abcdef"] + ["nasmix.html"]


def sha(u):
    return hashlib.sha256(u.encode()).hexdigest()


def page_text(url):
    with open(os.path.join(DOCS, ".webcache", sha(url) + ".txt"), encoding="utf-8") as fh:
        return fh.read()


def anchors(url):
    return DB.read_anc(os.path.join(DOCS, ".webcache", sha(url) + ".anc"))


def upstream(url):
    return DB.decode(DB.fetch(url)[0])


def index_rows():
    with open(os.path.join(DOCS, SET, "index.tsv"), encoding="utf-8") as fh:
        return [l.rstrip("\n").split("\t") for l in fh if l.strip()]


def fences(md):
    """[(lang, body)] of every fenced block, list indentation removed."""
    out, cur, fence, ind = [], None, None, 0
    for line in md.split("\n"):
        m = re.match(r"^( *)(`{3,}|~{3,})\s*(\S*)", line)
        if fence is None and m:
            ind, fence, cur = len(m.group(1)), m.group(2), []
            out.append([m.group(3), cur])
            continue
        if fence is not None and line.strip() == fence:
            fence = None
            continue
        if fence is not None:
            cur.append(line[ind:] if line[:ind].strip() == "" else line)
    return [(l, "\n".join(c)) for l, c in out]


def upstream_pres(html):
    from bs4 import BeautifulSoup
    box = BeautifulSoup(html, "lxml").select_one("div.contents")
    out = []
    for pre in box.find_all("pre"):
        t = pre.get_text()
        t = t[1:] if t.startswith("\n") else t
        t = re.sub(r"\A(?:[ \t]*\n)+", "", t)
        out.append(re.sub(r"(?:\n[ \t]*)*\Z", "", t))
    return box, out


def plain_heading(line):
    parts = re.split(r"(`+[^`]+`+)", line.lstrip("#").strip())
    return "".join(x.strip("`") if x.startswith("`") else re.sub(r"[*\\]", "", x) for x in parts)


def have_set():
    if not os.path.exists(os.path.join(DOCS, SET, "index.tsv")):
        raise unittest.SkipTest("nasm-docs is not built")


class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        have_set()
        cls.rows = index_rows()
        cls.toc = NI.toc_rows(BASE)

    def test_recipe_row(self):
        r = [x for x in DB.load_recipes().get(SET, []) if x["kind"] == "set"]
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["selector"], "div.contents")
        opts = r[0]["copts"].split(",")
        for o in ("nasm", "anc", "abs", "fold", "symbols=module:nasm_set_idx"):
            self.assertIn(o, opts)
        self.assertEqual(r[0]["prefix"], BASE)

    def test_pages_match_upstream_toc(self):
        pages = [u for _c, _t, u in self.toc if "#" not in u]
        self.assertEqual([u.rsplit("/", 1)[1] for u in pages], PAGES)

    def test_exactly_21_page_files_no_section_copies(self):
        pages = [u for _c, _t, u in self.rows if "#" not in u]
        self.assertEqual(len(pages), 21)
        for u in pages:
            self.assertTrue(os.path.exists(os.path.join(DOCS, ".webcache", sha(u) + ".txt")), u)
        for _c, _t, u in self.rows:
            if "#" in u:
                self.assertFalse(os.path.exists(os.path.join(DOCS, ".webcache", sha(u) + ".txt")),
                                 "a per-section copy exists for " + u)
        # what docsbuild builds: one row per page
        folded, _f = DB.collapse_fragments(DB.set_urls(SET), DB.load_recipes()[SET])
        self.assertEqual(len(folded), 21)

    def test_index_is_the_toc_in_order(self):
        self.assertEqual([tuple(r) for r in self.rows], [tuple(r) for r in self.toc])
        self.assertEqual(len(self.rows), 643)
        cats = []
        for c, _t, _u in self.rows:
            if c not in cats:
                cats.append(c)
        self.assertEqual(cats[0], "Chapter 1: Introduction")
        self.assertEqual(cats[13], "Chapter 14: Troubleshooting")
        self.assertEqual(cats[14], "Appendix A: List of Warning Classes")
        self.assertEqual(cats[19], "Appendix F: Instruction List")
        self.assertEqual(cats[20], "Index")

    def test_section_titles_and_order(self):
        ch2 = [t for c, t, _u in self.rows if c == "Chapter 2: Running NASM"]
        self.assertEqual(ch2[0], "Chapter 2: Running NASM")
        self.assertEqual(ch2[1], "2.1 NASM Command-Line Syntax")
        self.assertEqual(ch2[2], "2.1.1 The -o Option: Output File Name")
        self.assertIn("2.1.3 The -l Option: Generating a Listing File", ch2)
        self.assertIn("2.1.36 The NASMENV Environment Variable", ch2)
        self.assertIn("4.6.5 Source Condition Code (Scc) and Default Flags Value (DFV)",
                      [t for _c, t, _u in self.rows])

        def key(t):
            n = t.split(" ", 1)[0]
            return [int(x) if x.isdigit() else x for x in n.split(".")]
        for cat in {c for c, _t, _u in self.rows}:
            secs = [t for c, t, u in self.rows if c == cat and "#" in u]
            self.assertEqual(secs, sorted(secs, key=key), cat)

    def test_every_section_row_lands_on_its_heading(self):
        for _c, title, u in self.rows:
            page, _, frag = u.partition("#")
            if not frag:
                continue
            n = anchors(page).get(frag)
            self.assertTrue(n, u)
            line = page_text(page).split("\n")[n - 1]
            self.assertTrue(line.startswith("#"), (u, line))
            num = title.split(" ", 1)[0]
            self.assertTrue(plain_heading(line).startswith(num + ". "), (u, line))


class Rendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        have_set()
        cls.pages = [u for _c, _t, u in index_rows() if "#" not in u]

    def test_code_blocks_byte_exact_with_language(self):
        total = 0
        for u in self.pages:
            _box, ups = upstream_pres(upstream(u))
            ours = fences(page_text(u))
            self.assertEqual(len(ours), len(ups), u)
            for i, (t, (lang, body)) in enumerate(zip(ups, ours)):
                self.assertEqual(body, t, "%s fence %d" % (u, i))
                self.assertIn(lang, ("nasm", "sh", "c", "pascal", "text"), "%s fence %d" % (u, i))
            total += len(ups)
        self.assertEqual(total, 575)

    def test_known_listings(self):
        def lang_of(page, first_line):
            for lang, body in fences(page_text(BASE + page)):
                if body.split("\n")[0].rstrip() == first_line:
                    return lang, body
            self.fail("%s: no listing starting %r" % (page, first_line))
        cases = [
            ("nasm02.html", "nasm -f <format> <filename> [-o <output>]", "sh"),
            ("nasm02.html", "filename.asm:65: error: specific error message", "text"),
            ("nasm03.html", "message         db      'hello, world'", "nasm"),
            ("nasm05.html", "%macro  prologue 1", "nasm"),
            ("nasm08.html", "DEFAULT REL, FS:ABS, GS:REL", "nasm"),
            ("nasm10.html", "    int myint = 1234;", "c"),
            ("nasm10.html", "procedure SomeFunc(String: PChar; Int: Integer);", "pascal"),
            ("nasm13.html", "     void foo(long a, double b, int c)", "c"),
            ("nasmaa.html", "     ea-absolute", "text"),
            ("nasmab.html", "       ndisasm -o100h filename.com", "sh"),
            ("nasmaf.html", "DB                                        PSEUDO", "text"),
        ]
        for page, first, want in cases:
            lang, _ = lang_of(page, first)
            self.assertEqual(lang, want, (page, first))
        # byte-exact, trailing blanks included
        _l, body = lang_of("nasm02.html", "nasm -f bin program.asm -o program.com")
        self.assertEqual(body, "nasm -f bin program.asm -o program.com \nnasm -f bin driver.asm -odriver.sys")
        _l, body = lang_of("nasm05.html", "%macro  prologue 1")
        self.assertIn("        push    ebp \n        mov     ebp,esp \n        sub     esp,%1 \n", body)

    def test_headings(self):
        n = 0
        for u in self.pages:
            box, _ = upstream_pres(upstream(u))
            lines = page_text(u).split("\n")
            a = anchors(u)
            for h in box.find_all(re.compile(r"^h[1-6]$")):
                if not h.get("id"):
                    continue
                n += 1
                line = lines[a[h["id"]] - 1]
                self.assertTrue(line.startswith("#"), (u, h["id"]))
                want = re.sub(r"[ \t\n]+", " ", h.get_text().replace(" ", " ")).strip()
                self.assertEqual(plain_heading(line), want, (u, h["id"]))
                level = len(line) - len(line.lstrip("#"))
                self.assertEqual(level, int(h.name[1]) - 1, (u, h["id"]))
        self.assertEqual(n, 642)
        self.assertTrue(page_text(BASE + "nasm02.html").startswith("# Chapter 2: Running NASM\n"))
        self.assertTrue(page_text(BASE + "nasmaf.html").startswith("# Appendix F: Instruction List\n"))
        self.assertTrue(page_text(BASE + "nasmix.html").startswith("# Index\n"))

    def test_no_chrome(self):
        for u in self.pages:
            t = page_text(u)
            self.assertNotIn("NASM - The Netwide Assembler", t, u)
            self.assertNotIn("version 3.02\n", t, u)
            self.assertNotIn("Contents](", t, u)
            self.assertNotIn(" ", t.split("\n")[0], u)

    def test_links_resolve(self):
        n = 0
        for u in self.pages:
            for m in re.finditer(r"\]\(((?:https://www\.nasm\.us/docs/3\.02/[^)#\s]*)?#[^)\s]+)\)",
                                 page_text(u)):
                n += 1
                pg, _, frag = m.group(1).partition("#")
                tgt = pg or u
                self.assertIn(tgt, self.pages, m.group(1))
                self.assertIn(frag, anchors(tgt), "%s: %s" % (u, m.group(1)))
        self.assertGreater(n, 1800)

    def test_index_page_table(self):
        from bs4 import BeautifulSoup
        u = BASE + "nasmix.html"
        soup = BeautifulSoup(upstream(u), "lxml")
        terms = soup.select("div.index li")
        rows = [l for l in page_text(u).split("\n") if l.startswith("| ")]
        self.assertEqual(rows[0].replace(" ", ""), "|Term|Sections|")
        self.assertEqual(len(rows) - 1, len(terms))
        self.assertGreater(len(terms), 1000)
        self.assertIn("| `$`, current address | [3.5](https://www.nasm.us/docs/3.02/nasm03.html#section-3.5), "
                      "[4.1.2](https://www.nasm.us/docs/3.02/nasm04.html#section-4.1.2) |", rows)
        self.assertIn("| `$`, prefix | [3.1](https://www.nasm.us/docs/3.02/nasm03.html#section-3.1), "
                      "[3.4.1](https://www.nasm.us/docs/3.02/nasm03.html#section-3.4.1) |", rows)

    def test_lint(self):
        p = subprocess.run(["python3", os.path.join(TOOLS, "docs_lint.py"), "--set", SET, "--no-sites"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout[-1500:])


# name, kind -> (page, text the landing line must hold)
SYMBOLS = {
    ("-o", "nasm:option"): ("nasm02.html", "2.1.1. The `-o` Option"),
    ("-f", "nasm:option"): ("nasm02.html", "2.1.2. The `-f` Option"),
    ("-MD", "nasm:option"): ("nasm02.html", "`-MD` Option"),
    ("-Lb", "nasm:option"): ("nasm02.html", "- `-Lb` show builtin"),
    # expanded from the heading's pattern "`--[gl]prefix`": lands on that heading
    ("--gprefix", "nasm:option"): ("nasm02.html", "2.1.28. The `--[gl]prefix`"),
    ("--lpostfix", "nasm:option"): ("nasm02.html", "`--[gl]postfix`"),
    ("--limit-passes", "nasm:option"): ("nasm02.html", "--limit-passes"),
    ("NASMENV", "nasm:env"): ("nasm02.html", "`NASMENV` Environment Variable"),
    ("DB", "nasm:pseudo"): ("nasm03.html", "`DB`"),
    ("RESB", "nasm:pseudo"): ("nasm03.html", "`RESB`"),
    ("INCBIN", "nasm:pseudo"): ("nasm03.html", "3.2.3. `INCBIN`"),
    ("EQU", "nasm:pseudo"): ("nasm03.html", "3.2.4. `EQU`"),
    ("TIMES", "nasm:pseudo"): ("nasm03.html", "3.2.5. `TIMES`"),
    ("%macro", "nasm:preproc"): ("nasm05.html", "5.6. Multi-Line Macros: `%macro`"),
    ("%define", "nasm:preproc"): ("nasm05.html", "`%define`"),
    ("%rep", "nasm:preproc"): ("nasm05.html", "5.8. Preprocessor Loops: `%rep`"),
    ("%include", "nasm:preproc"): ("nasm05.html", "5.9.1. `%include`"),
    ("%use", "nasm:preproc"): ("nasm05.html", "5.9.4. `%use`"),
    ("%pragma", "nasm:preproc"): ("nasm05.html", "5.13. `%pragma`"),
    ("%ifdef", "nasm:preproc"): ("nasm05.html", "5.7.2. `%ifdef`"),
    ("%strlen", "nasm:preproc"): ("nasm05.html", "`%strlen`"),
    ("__?NASM_VERSION_ID?__", "nasm:macro"): ("nasm06.html", "6.1.1. `__?NASM_VERSION_ID?__`"),
    ("__?BITS?__", "nasm:macro"): ("nasm06.html", "6.3. `__?BITS?__`"),
    ("STRUC", "nasm:macro"): ("nasm06.html", "6.14.1. `STRUC`"),
    ("altreg", "nasm:package"): ("nasm07.html", "7.1. `altreg`"),
    ("BITS", "nasm:directive"): ("nasm08.html", "8.1. `BITS`"),
    ("DEFAULT", "nasm:directive"): ("nasm08.html", "8.2. `DEFAULT`"),
    ("DEFAULT REL", "nasm:directive"): ("nasm08.html", "8.2.1. `REL`"),
    ("SECTION", "nasm:directive"): ("nasm08.html", "8.3. `SECTION`"),
    ("GLOBAL", "nasm:directive"): ("nasm08.html", "8.7. `GLOBAL`"),
    ("CPU", "nasm:directive"): ("nasm08.html", "8.11. `CPU`"),
    ("ORG", "nasm:directive"): ("nasm09.html", "9.1.1. `ORG`"),
    ("elf64", "nasm:format"): ("nasm09.html", "`elf64`"),
    ("win64", "nasm:format"): ("nasm09.html", "9.7. `win64`"),
    ("bin", "nasm:format"): ("nasm09.html", "9.1. `bin`"),
    ("..got", "nasm:special-symbol"): ("nasm09.html", "`..got`"),
    ("progbits", "nasm:section-attr(elf32/elf64/elfx32)"): ("nasm09.html", "progbits"),
    ("orphan-labels", "nasm:warning"): ("nasmaa.html", "- `orphan-labels`"),
    ("label-orphan", "nasm:warning"): ("nasmaa.html", "- `label-orphan`"),
    ("ndisasm -o", "ndisasm:cli-option"): ("nasmab.html", "`-o`"),
    ("MOV", "nasm:insn"): ("nasmaf.html", "MOV "),
    ("VPTERNLOGD", "nasm:insn"): ("nasmaf.html", "VPTERNLOGD "),
    ("SYSCALL", "nasm:insn"): ("nasmaf.html", "SYSCALL"),
}


class Symbols(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        have_set()
        with open(os.path.join(DOCS, SET, "symbols.tsv"), encoding="utf-8") as fh:
            cls.rows = [l.rstrip("\n").split("\t") for l in fh if l.strip()]
        cls.by = {(r[0], r[1]): r for r in cls.rows}

    def test_counts(self):
        kinds = {}
        for r in self.rows:
            kinds[r[1]] = kinds.get(r[1], 0) + 1
        self.assertGreater(len(self.rows), 3000)
        self.assertGreater(kinds.get("nasm:insn", 0), 2000)
        self.assertGreater(kinds.get("nasm:option", 0), 60)
        self.assertGreater(kinds.get("nasm:preproc", 0), 100)
        self.assertGreater(kinds.get("nasm:warning", 0), 90)
        self.assertGreater(kinds.get("nasm:macro", 0), 50)
        self.assertEqual(kinds.get("nasm:format"), 17)

    def test_named_symbols_land(self):
        for (name, kind), (page, text) in SYMBOLS.items():
            r = self.by.get((name, kind))
            self.assertIsNotNone(r, (name, kind))
            self.assertEqual(r[2], BASE + page, (name, kind))
            line = page_text(r[2]).split("\n")[int(r[3]) - 1]
            self.assertIn(text, line, (name, kind, r[3]))

    def test_every_row_is_page_text(self):
        texts = {}
        for name, kind, url, line in self.rows:
            if url not in texts:
                texts[url] = page_text(url)
            lines = texts[url].split("\n")
            self.assertTrue(1 <= int(line) <= len(lines), (name, url, line))
            short = re.sub(r"\(.*$", "", re.split(r"[.:]", name)[-1] or name).lower()
            fam = re.fullmatch(r"nasm:insn-cc\((.+)\)", kind)
            if fam:
                # a concrete form (JNE) is the family the page writes (Jcc),
                # on that family's own table line
                self.assertTrue(lines[int(line) - 1].startswith(fam.group(1) + " "), (name, line))
                self.assertIn(name, NI.cc_forms(fam.group(1)))
                continue
            self.assertTrue(short in texts[url].lower() or len(short) <= 2, (name, kind))

    def test_condition_code_families(self):
        by = {}
        for name, kind, url, line in self.rows:
            by.setdefault(kind, set()).add(name)
        for fam in ("Jcc", "CMOVcc", "SETcc", "SETccZU", "CCMPscc", "CTESTscc", "CFCMOVcc", "CMPccXADD"):
            self.assertIn(fam, by["nasm:insn"])
            forms = by.get("nasm:insn-cc(%s)" % fam, set())
            self.assertEqual(len(forms), 28 if fam.endswith("scc") else 30, fam)
        for name in ("JNE", "JZ", "JNLE", "JPO"):
            self.assertIn(name, by["nasm:insn-cc(Jcc)"])
        self.assertIn("CMOVGE", by["nasm:insn-cc(CMOVcc)"])
        self.assertIn("SETNBEZU", by["nasm:insn-cc(SETccZU)"])
        self.assertIn("CMPLEXADD", by["nasm:insn-cc(CMPccXADD)"])
        self.assertIn("CCMPT", by["nasm:insn-cc(CCMPscc)"])
        self.assertNotIn("CCMPP", by["nasm:insn-cc(CCMPscc)"])     # no parity form in APX
        jne = [r for r in self.rows if r[0] == "JNE"][0]
        self.assertTrue(page_text(jne[2]).split("\n")[int(jne[3]) - 1].startswith("Jcc "))

    def test_regenerates_identically(self):
        rows = NI.rows(DB.set_urls(SET), lambda u: page_text(u), lambda u: anchors(u))
        self.assertEqual([list(map(str, r)) for r in rows], self.rows)

    def test_no_placeholders(self):
        names = {r[0] for r in self.rows}
        for bad in ("-dFOO", "-ifoo", "-felf", "--limit-", "-Wwarning-class", "__?foo?__",
                    "www.delorie.com", "ftp.simtel.net"):
            self.assertNotIn(bad, names)


class Prefilter(unittest.TestCase):
    def run_pf(self, html, url=BASE + "nasm02.html"):
        p = subprocess.run([sys.executable, os.path.join(TOOLS, "nasm_prefilter.py"), url, ""],
                           input=html, stdout=subprocess.PIPE, text=True, check=True)
        from bs4 import BeautifulSoup
        return BeautifulSoup(p.stdout, "lxml")

    def test_headings_move_up_and_lose_the_en_space(self):
        s = self.run_pf('<div class="contents chapter"><h2 id="chapter-2">Chapter 2: Running NASM</h2>'
                        '<h3 id="section-2.1">2.1. Syntax</h3><h4 id="section-2.1.1">2.1.1. The '
                        '<code>-o</code> Option</h4></div>')
        self.assertEqual(s.find(id="chapter-2").name, "h1")
        self.assertEqual(s.find(id="section-2.1").name, "h2")
        self.assertEqual(s.find(id="section-2.1.1").name, "h3")
        self.assertEqual(s.find(id="section-2.1.1").get_text(), "2.1.1. The -o Option")

    def test_languages(self):
        def lang(text, url=BASE + "nasm02.html"):
            s = self.run_pf('<div class="contents chapter"><h2 id="chapter-2">C</h2><pre>\n%s</pre></div>'
                            % text.replace("&", "&amp;").replace("<", "&lt;"), url)
            c = s.find("pre").find("code")
            return (c["class"][0][9:] if c is not None else ""), s.find("pre").get_text()
        self.assertEqual(lang("nasm -f elf myfile.asm\n")[0], "sh")
        self.assertEqual(lang("        mov     ax,[wordvar]\n")[0], "nasm")
        self.assertEqual(lang("%macro foo 1\n%endmacro\n")[0], "nasm")
        self.assertEqual(lang("    printf(\"%d\\n\", x);\n")[0], "c")
        self.assertEqual(lang("filename.asm:65: error: x\n")[0], "text")
        self.assertEqual(lang("     float-denorm \n     float-overflow\n")[0], "text")
        self.assertEqual(lang("make doc\n")[0], "sh")
        # the text is kept byte for byte (trailing blanks too)
        self.assertEqual(lang("nasm -f bin a.asm \nnasm -o b\n")[1], "nasm -f bin a.asm \nnasm -o b\n")
        s = self.run_pf('<div class="contents appendix"><h2 id="appendix-F">Appendix F</h2>'
                        '<pre>\nMOV  reg,reg  8086\n</pre></div>', BASE + "nasmaf.html")
        self.assertEqual(s.find("code")["class"], ["language-text"])

    def test_index_table(self):
        s = self.run_pf('<div class="contents index"><h2>Index</h2><ul><li><div class="term"><code>$</code>, '
                        'prefix</div><div class="ref"><a href="nasm03.html#section-3.1">3.1</a></div></li></ul>'
                        '</div>', BASE + "nasmix.html")
        self.assertIsNone(s.find("ul"))
        self.assertEqual(s.find("h1").get_text(), "Index")
        self.assertEqual([th.get_text() for th in s.select("th")], ["Term", "Sections"])
        tds = s.select("td")
        self.assertEqual(tds[0].get_text(), "$, prefix")
        self.assertEqual(tds[1].find("a")["href"], "nasm03.html#section-3.1")


LUA = textwrap.dedent(r'''
vim.opt.rtp:append(vim.env.HOME .. "/.local/share/nvim/lazy/fzf-lua")
vim.opt.rtp:prepend(vim.env.HOME .. "/.config/nvim")
local fz = require("fzf-lua")
local captured, cap_opts
fz.fzf_exec = function(entries, opts) captured, cap_opts = entries, opts end
local d = require("config.docs")
local req = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local out = {}
local function rows(e)
  if type(e) == "string" then return vim.fn.systemlist({ "sh", "-c", e }) end
  return e or {}
end
local function plain(r) return (r:gsub("\27%[[%d;]*m", "")) end
local function fzf_filter(lines, q, opts)
  -- (symbol / file rows: the list pickers' own ranking, docs_grep_fmt.rank_list)
  local ranked = d._rank_rows and d._rank_rows(lines, q)
  if ranked then return ranked end
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local args = {}
  for k, v in pairs(opts) do
    if v == true then args[#args + 1] = k elseif v ~= false then args[#args + 1] = k .. "=" .. vim.fn.shellescape(tostring(v)) end
  end
  local r = vim.fn.systemlist({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. " " .. table.concat(args, " ") .. " < " .. tmp })
  os.remove(tmp)
  return r
end
captured = nil
d.open()
out.root = vim.tbl_map(plain, rows(captured))
local root_act = cap_opts.actions["default"]
for _, r in ipairs(rows(captured)) do
  if plain(r):match("^NASM ") then
    captured = nil
    root_act({ r })
    break
  end
end
out.menu = vim.tbl_map(plain, rows(captured))
out.menu_prompt = cap_opts and cap_opts.prompt
-- the manual: straight away when there is no man page, else the menu's first row
if out.menu_prompt == "NASM> " then
  local act = cap_opts.actions["default"]
  captured = nil
  act({ out.menu[1] })
end
out.chapters = vim.tbl_map(plain, rows(captured))
out.chapters_prompt = cap_opts and cap_opts.prompt
local ch_act = cap_opts.actions["default"]
captured = nil
ch_act({ "Chapter 2: Running NASM" })
out.ch2 = vim.tbl_map(plain, rows(captured))
out.ch2_prompt = cap_opts and cap_opts.prompt
-- :DocsSymbol nasm
captured = nil
pcall(d.symbols, "nasm")
local sym_rows = rows(captured)
out.docssymbol_n = #sym_rows
out.docssymbol = {}
for _, q in ipairs(req.queries) do
  local r = fzf_filter(sym_rows, q, d._list_fzf_opts({ "a" }, d._SYMBOL_FZF))
  local f = vim.split(r[1] or "", "\t", { plain = true })
  -- the picker's own fields: name, then "  (kind)  [set] page"
  out.docssymbol[q] = { name = vim.trim(f[1] or ""), kind = (f[2] or ""):match("^%s*%((.-)%)%s+%[") }
end
-- :DocsFile nasm
captured = nil
-- as :DocsFile nasm calls it
pcall(d._docs_file, d._set_scope_arg("nasm"))
out.docsfile_n = #rows(captured)
-- :DocsGrep nasm
local scope = d._set_scope("nasm")
out.scope = scope
out.grep = {}
for _, q in ipairs(req.greps) do
  local list = {}
  for _, r in ipairs(vim.fn.systemlist({ "sh", "-c", "timeout 120 " .. d._grep_pipeline(q, scope) })) do
    list[#list + 1] = plain(r)
  end
  out.grep[q] = list
end
vim.fn.writefile({ vim.json.encode(out) }, arg[2])
''')

# :DocsSymbol nasm query -> (name, kind) of the first row
QUERIES = {
    "%macro": ("%macro", "nasm:preproc"),
    "ORG": ("ORG", "nasm:directive"),
    "__?NASM_VERSION_ID?__": ("__?NASM_VERSION_ID?__", "nasm:macro"),
    "RESB": ("RESB", "nasm:pseudo"),
    "DEFAULT REL": ("DEFAULT REL", "nasm:directive"),
    "orphan-labels": ("orphan-labels", "nasm:warning"),
    "elf64": ("elf64", "nasm:format"),
    "VPTERNLOGD": ("VPTERNLOGD", "nasm:insn"),
    "NASMENV": ("NASMENV", "nasm:env"),
    "JNE": ("JNE", "nasm:insn-cc(Jcc)"),
    "Jcc": ("Jcc", "nasm:insn"),
}
# :DocsGrep nasm query -> text expected among the first 5 rows
GREPS = {
    "DEFAULT REL": "Chapter 8: Assembler Directives",
    "%rep": "Chapter 5: The NASM Preprocessor",
    "orphan-labels": "Appendix A: List of Warning Classes",
    "__?NASM_VERSION_ID?__": "Chapter 6: Standard Macros",
}


class Pickers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        have_set()
        with tempfile.TemporaryDirectory() as tmp:
            script, req, res = (os.path.join(tmp, n) for n in ("t.lua", "req.json", "res.json"))
            with open(script, "w") as fh:
                fh.write(LUA)
            with open(req, "w") as fh:
                json.dump({"queries": list(QUERIES), "greps": list(GREPS)}, fh)
            p = subprocess.run(["nvim", "--headless", "-l", script, req, res], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=900)
            if not os.path.exists(res):
                raise AssertionError("nvim run failed: %s %s" % (p.stdout[-800:], p.stderr[-800:]))
            with open(res) as fh:
                cls.r = json.load(fh)

    def test_root_row(self):
        rows = [r for r in self.r["root"] if r.startswith("NASM ")]
        self.assertEqual(len(rows), 1, rows)
        self.assertTrue(rows[0].startswith(ROOT_NAME), rows[0])
        self.assertTrue(rows[0].rstrip().endswith("nasm") or " nasm " in rows[0], rows[0])
        self.assertLessEqual(len(ROOT_NAME), 54)

    def test_menu(self):
        if self.r["menu_prompt"] == "NASM> ":
            self.assertEqual(self.r["menu"], ["Manual 3.02 (nasm.us: chapters, sections, instruction list)",
                                              "nasm(1) man page", "ndisasm(1) man page"])
        self.assertEqual(self.r["chapters_prompt"], "NASM 3.02 manual> ")
        ch = self.r["chapters"]
        self.assertEqual(len(ch), 21)
        self.assertEqual(ch[0], "Chapter 1: Introduction")
        self.assertEqual(ch[-1], "Index")

    def test_chapter_sections(self):
        ch2 = self.r["ch2"]
        self.assertEqual(self.r["ch2_prompt"], "Chapter 2: Running NASM> ")
        self.assertEqual(ch2[0], "Chapter 2: Running NASM")
        self.assertEqual(ch2[1], "2.1 NASM Command-Line Syntax")
        self.assertIn("2.1.24 The -O Option: Multipass Optimization", ch2)
        self.assertEqual(len(ch2), 47)

    def test_docssymbol(self):
        self.assertGreater(self.r["docssymbol_n"], 3000)
        for q, (name, kind) in QUERIES.items():
            g = self.r["docssymbol"][q]
            self.assertEqual((g.get("name"), g.get("kind")), (name, kind), q)

    def test_docsfile(self):
        self.assertEqual(self.r["docsfile_n"], 643)

    def test_scoped_grep(self):
        scope = self.r["scope"]
        scope = scope if isinstance(scope, list) else [scope]
        self.assertTrue(any(str(s).rstrip("/").endswith("/" + SET) for s in scope), scope)
        for q, want in GREPS.items():
            top = self.r["grep"][q][:6]
            self.assertTrue(any(want in r for r in top), "%s: %s" % (q, top))
            self.assertTrue(all("nasm" in r or "[nasm-docs]" in r for r in top if r.strip()), top)


if __name__ == "__main__":
    unittest.main()
