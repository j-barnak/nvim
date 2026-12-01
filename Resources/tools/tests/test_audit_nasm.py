"""Independent audit of the NASM :Docs entry (key `nasm`, frozen set nasm-docs).

Ground truth comes from upstream (https://www.nasm.us/docs/3.02/, fetched
2026-11-30), not from our output. Fixtures in fixtures/audit_nasm/:
  toc.json          the manual's own table of contents (nasm00.html): [title, href], in order
  headings.json     h1-h6 trees of nasm02, nasm05, nasm09, nasmaf ([level, text, id])
  code_blocks.json  <pre> blocks (byte-exact, the leading newline HTML drops is kept) [page, n, text]
  word_counts.json  words in each page's div.contents
  instructions.txt  every mnemonic of Appendix F (first column of its listings)
Audit report: scratchpad/audits/nasm.md (defect numbers D1.. used in test names).
"""
import hashlib
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "audit_nasm")
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "docs"))
SET = os.path.join(ROOT, "nasm-docs")
BASE = "https://www.nasm.us/docs/3.02/"
DOCS_LUA = os.path.abspath(os.path.join(HERE, "..", "..", "..", "lua", "config", "docs.lua"))


def fx(name):
    with open(os.path.join(FX, name), encoding="utf-8") as fh:
        return json.load(fh)


def page(url):
    for u in (url, url.split("#")[0]):
        p = os.path.join(ROOT, ".webcache", hashlib.sha256(u.encode()).hexdigest() + ".txt")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                return fh.read()
    return None


def rows():
    with open(os.path.join(SET, "index.tsv"), encoding="utf-8") as fh:
        return [ln.rstrip("\n").split("\t") for ln in fh if ln.strip() and not ln.startswith("#")]


def symbols():
    with open(os.path.join(SET, "symbols.tsv"), encoding="utf-8") as fh:
        return [ln.rstrip("\n").split("\t") for ln in fh if ln.strip()]


def md_headings(md):
    out, fence = [], None
    for ln in md.split("\n"):
        m = re.match(r"^\s*(`{3,}|~{3,})", ln)
        if m:
            if fence is None:
                fence = m.group(1)
            elif ln.strip().startswith(fence[0] * len(fence)) and not ln.strip().strip(fence[0]):
                fence = None
            continue
        if fence is None:
            h = re.match(r"^(#{1,6}) (.*)$", ln)
            if h:
                out.append((len(h.group(1)), h.group(2)))
    return out


def md_codes(md):
    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        m = re.match(r"^(\s*)(`{3,}|~{3,})(.*)$", lines[i])
        if m:
            ind, f = m.group(1), m.group(2)
            body = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*" + re.escape(f[0]) + "{%d,}\\s*$" % len(f), lines[i]):
                body.append(lines[i][len(ind):] if lines[i].startswith(ind) else lines[i])
                i += 1
            out.append("\n".join(body))
        i += 1
    return out


def squash(t):
    return re.sub(r"[\s`*]+", "", t)


@unittest.skipUnless(os.path.isdir(SET), "nasm-docs not on disk")
class TestNasmAudit(unittest.TestCase):
    def test_root_entry(self):
        with open(DOCS_LUA, encoding="utf-8") as fh:
            self.assertIn('key = "nasm"', fh.read())

    def test_inventory_every_toc_row_in_order(self):
        toc = fx("toc.json")
        ours = [r[2][len(BASE):] for r in rows()]
        missing = [h for _, h in toc if h not in ours]
        self.assertEqual(missing, [])
        self.assertEqual([u for u in ours if u in {h for _, h in toc}], [h for _, h in toc])

    def test_titles_match_toc(self):
        toc = dict((h, t) for t, h in fx("toc.json"))

        def canon(t):
            t = re.sub(r"^(Section|Appendix|Chapter) ([\w.]+): ", r"\2 ", t)
            return re.sub(r"\s+", "", t.lower())
        bad = [(r[1], toc[r[2][len(BASE):]]) for r in rows()
               if r[2][len(BASE):] in toc and canon(r[1]) != canon(toc[r[2][len(BASE):]])]
        self.assertEqual(bad, [])

    def test_every_page_present(self):
        pages = sorted({h.split("#")[0] for _, h in fx("toc.json")})
        self.assertEqual([p for p in pages if page(BASE + p) is None], [])

    def test_heading_trees(self):
        for p, heads in fx("headings.json").items():
            md = page(BASE + p + ".html")
            ours = [(lv, squash(t)) for lv, t in md_headings(md)]
            want = [(lv - 1, squash(t)) for lv, t, _ in heads]
            self.assertEqual(ours, want, p)

    def test_code_blocks_byte_exact(self):
        for p, n, code in fx("code_blocks.json"):
            want = code[1:] if code.startswith("\n") else code
            want = want[:-1] if want.endswith("\n") else want
            self.assertIn(want, md_codes(page(BASE + p + ".html")), "%s block %d" % (p, n))

    def test_word_counts(self):
        for p, n in fx("word_counts.json").items():
            md = page(BASE + p + ".html")
            md = re.sub(r"\]\((?:[^()\s]|\([^)]*\))*\)", "]", md)
            ours = len(re.findall(r"[A-Za-z0-9_]+(?:['’][A-Za-z]+)?", md))
            self.assertGreaterEqual(ours, 0.99 * n, p)

    def test_d1_every_instruction_in_symbols(self):
        names = {r[0] for r in symbols()}
        with open(os.path.join(FX, "instructions.txt"), encoding="utf-8") as fh:
            ins = [ln.strip() for ln in fh if ln.strip()]
        self.assertGreaterEqual(len(ins), 2400)
        self.assertEqual([i for i in ins if i not in names], [])

    def test_d1_condition_code_forms_are_symbols(self):
        """D1 follow-up: the concrete forms a reader types (JNE, JZ, CMOVNE,
        SETE...) find the cc row of Appendix F (the condition codes of
        section B.1.2 / Appendix F's 'cc' note)."""
        rows_ = symbols()
        names = {r[0]: r for r in rows_}
        for cc_row, forms in (("Jcc", ("JE", "JNE", "JZ", "JNZ", "JA", "JL", "JGE")),
                              ("CMOVcc", ("CMOVE", "CMOVNE", "CMOVZ")),
                              ("SETcc", ("SETE", "SETNE", "SETZ"))):
            base = names.get(cc_row)
            self.assertIsNotNone(base, cc_row)
            for f in forms:
                with self.subTest(form=f):
                    self.assertIn(f, names)
                    self.assertEqual(names[f][3], base[3], "lands on the %s row" % cc_row)

    def test_instruction_symbols_land_on_their_row(self):
        cache, bad = {}, []
        for name, kind, url, line in (r[:4] for r in symbols() if len(r) >= 4):
            if kind != "nasm:insn":
                continue
            if url not in cache:
                cache[url] = (page(url) or "").split("\n")
            L = cache[url]
            i = int(line) - 1
            if not (0 <= i < len(L)) or not re.match(r"^\s*" + re.escape(name) + r"\b", L[i]):
                bad.append((name, line))
        self.assertEqual(bad[:20], [])

    def test_anchor_links_resolve(self):
        idx = {r[2].split("#")[0] for r in rows()}
        bad = []
        for u in sorted(idx):
            md = page(u)
            anc_p = os.path.join(ROOT, ".webcache", hashlib.sha256(u.encode()).hexdigest() + ".anc")
            for m in re.finditer(r"\]\((https://www\.nasm\.us/docs/3\.02/[^)#\s]+)#([^)\s]+)\)", md):
                tgt, frag = m.group(1), m.group(2)
                ap = os.path.join(ROOT, ".webcache", hashlib.sha256(tgt.encode()).hexdigest() + ".anc")
                if not os.path.exists(ap):
                    bad.append((u, tgt, "no .anc"))
                    continue
                with open(ap, encoding="utf-8") as fh:
                    ids = {ln.split("\t")[0] for ln in fh}
                if frag not in ids:
                    bad.append((u, tgt, frag))
        self.assertEqual(bad[:10], [])


if __name__ == "__main__":
    unittest.main()
