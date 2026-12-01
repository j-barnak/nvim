"""Page navigation in the :Docs viewer (lua/config/docs.lua), headless:

  * footnotes both ways: gd on a GFM `[^1]` goes to `[^1]:`, gd on the
    definition's marker to the first reference; the same for ruling 1's
    citations `[[N]](#id)` / `[[N](#back)] text` when the page has no anchor;
  * M._delink shows ruling 1's `[[N]](#id)` as `[N]` (target hidden, gd
    follows it), the definition `[[N](#back)] text` as `[N] text`;
  * <C-o> / <C-i> walk pages: gd into another page, <C-o> returns to the
    first page at the line the link was on, <C-i> goes forward again; an
    in-page #anchor jump is a jumplist step too.
"""
import json
import os
import subprocess
import tempfile
import unittest

CFG = os.path.expanduser("~/.config/nvim")


def run(code, root, timeout=120):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write("vim.env.NVIM_DOCS_DATA = %s\n" % json.dumps(root))
        fh.write("vim.opt.rtp:prepend(%s)\n" % json.dumps(CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write("vim.notify = function() end\n")
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=CFG, capture_output=True, text=True, timeout=timeout)
        try:
            return json.loads(p.stdout)
        except ValueError:
            raise AssertionError("no result: %s %s" % (p.stdout[-500:], p.stderr[-1500:]))
    finally:
        os.unlink(path)


LUA = r"""
local d = require("config.docs")
-- a page's lines with each image token (M._delink: "![alt](i:3)") put back
-- as the destination it stands for
local function real(lines)
  return vim.tbl_map(function(l)
    return (l:gsub("%]%((i:%d+)%)", function(t) return "](" .. (d._img_real(t) or t) .. ")" end))
  end, lines)
end
local function wait_page(src)
  vim.wait(5000, function() return vim.b.docs_src == src end, 20)
end
local function key(lhs)
  for _, m in ipairs(vim.api.nvim_buf_get_keymap(0, "n")) do
    local l = m.lhs:upper():gsub("<TAB>", "<C-I>")
    if l == lhs:upper() then return m.callback() end
  end
  error("no mapping " .. lhs)
end
-- the page writes plain brackets escaped (\[1\]: shown as [1]); match the
-- text as the reader sees it and map the column back to the buffer's
local function seen(l)
  local map, out = {}, {}
  local i = 1
  while i <= #l do
    local c = l:sub(i, i)
    if c == "\\" and l:sub(i + 1, i + 1):match("[%[%]]") then i = i + 1 c = l:sub(i, i) end
    out[#out + 1] = c
    map[#out] = i
    i = i + 1
  end
  return table.concat(out), map
end
local function put(lnum, pat)
  local l = vim.api.nvim_buf_get_lines(0, lnum - 1, lnum, false)[1]
  local v, map = seen(l)
  local at = v:find(pat, 1, true)
  vim.api.nvim_win_set_cursor(0, { lnum, at and (map[at] - 1) or 0 })
end
local function find(pat)
  for i, l in ipairs(vim.api.nvim_buf_get_lines(0, 0, -1, false)) do
    if seen(l):find(pat, 1, true) then return i end
  end
end
"""


class PageNav(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.dir = os.path.join(self.root, "navtest", "v1")
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "a.md"), "w") as fh:
            fh.write("# Page A\n\nIntro line.\n\nSee [the other page](b.md) for more.\n\n"
                     "Jump [down](#far-section).\n\n" + "filler\n\n" * 30 + "## Far section\n\nHere.\n\n"
                     "A claim[^1] and a cite [[2]](#cite-2) and platforms[3](#FTN.AEN3).\n\n" + "more\n\n" * 10 +
                     "[^1]: The footnote text.\n\n[[2](#ref-2)] The cited work.\n\n"
                     "[3](https://example.org/intro.html#AEN3)\n\nThe DocBook footnote.\n")
        with open(os.path.join(self.dir, "b.md"), "w") as fh:
            fh.write("# Page B\n\nOther page.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_delink_citation_forms(self):
        r = run(LUA + r"""
local o, t = d._delink({ "a cite [[2]](#cite-2) here", "[[2](#ref-2)] The cited work." })
io.stdout:write(vim.json.encode({ o = o, t = t }))
""", self.root)
        # escaped in the buffer, so the markdown parser does not take "[2]" for
        # a shortcut link and conceal its brackets; the reader sees "[2]"
        self.assertEqual("a cite \\[2\\] here", r["o"][0])
        self.assertEqual("#cite-2", r["t"]["1"][0][2] if isinstance(r["t"], dict) else r["t"][0][0][2])
        self.assertEqual("\\[2\\] The cited work.", r["o"][1])

    def test_footnotes_both_ways(self):
        a = os.path.join(self.dir, "a.md")
        r = run(LUA + r"""
local a = %s
d._open(a) wait_page(a)
local ref = find("A claim")
put(ref, "[^1]") key("gd")
local to_def = vim.api.nvim_win_get_cursor(0)[1]
local def = find("[^1]:")
put(def, "[^1]") key("gd")
local back = vim.api.nvim_win_get_cursor(0)[1]
put(ref, "[2]") key("gd")
local to_cite = vim.api.nvim_win_get_cursor(0)[1]
local cdef = find("The cited work")
put(cdef, "2") key("gd")
local cite_back = vim.api.nvim_win_get_cursor(0)[1]
put(ref, "platforms3") vim.api.nvim_win_set_cursor(0, { ref, vim.api.nvim_win_get_cursor(0)[2] + 9 }) key("gd")
local to_dbk = vim.api.nvim_win_get_cursor(0)[1]
local dbk = find("example.org") or (find("The DocBook footnote") - 2)
io.stdout:write(vim.json.encode({ ref = ref, def = def, to_def = to_def, back = back, to_cite = to_cite, cdef = cdef, cite_back = cite_back, to_dbk = to_dbk, dbk = dbk }))
""" % json.dumps(a), self.root)
        self.assertEqual(r["def"], r["to_def"], r)
        self.assertEqual(r["ref"], r["back"], r)
        self.assertEqual(r["cdef"], r["to_cite"], r)
        self.assertEqual(r["ref"], r["cite_back"], r)
        self.assertEqual(r["dbk"], r["to_dbk"], "a DocBook numbered footnote with no anchor row: %s" % r)

    def test_ctrl_o_ctrl_i_walk_pages_and_anchors(self):
        a = os.path.join(self.dir, "a.md")
        b = os.path.join(self.dir, "b.md")
        r = run(LUA + r"""
local a, b = %s, %s
d._open(a) wait_page(a)
-- an in-page anchor jump, then <C-o> back to the link
local jl = find("Jump down")
put(jl, "down") key("gd")
vim.wait(200)
local at_far = vim.api.nvim_win_get_cursor(0)[1]
key("<C-o>") vim.wait(200)
local after_co_anchor = vim.api.nvim_win_get_cursor(0)[1]
-- a cross-page link, <C-o> back to page A at the link, <C-i> forward
local ll = find("the other page")
put(ll, "other") key("gd") wait_page(b)
local on_b = vim.b.docs_src
key("<C-o>") wait_page(a) vim.wait(300)
local back_src, back_line = vim.b.docs_src, vim.api.nvim_win_get_cursor(0)[1]
key("<C-i>") wait_page(b)
local fwd_src = vim.b.docs_src
io.stdout:write(vim.json.encode({ jl = jl, at_far = at_far, after = after_co_anchor, ll = ll,
  on_b = on_b, back_src = back_src, back_line = back_line, fwd_src = fwd_src }))
""" % (json.dumps(a), json.dumps(b)), self.root)
        self.assertNotEqual(r["jl"], r["at_far"], r)
        self.assertEqual(r["jl"], r["after"], "<C-o> after an in-page jump: %s" % r)
        self.assertEqual(b, r["on_b"], r)
        self.assertEqual(a, r["back_src"], "<C-o> after gd into another page: %s" % r)
        self.assertEqual(r["ll"], r["back_line"], r)
        self.assertEqual(b, r["fwd_src"], "<C-i> after <C-o>: %s" % r)

    def test_citation_link_to_a_references_page(self):
        # the PDF converter's form: [[1]](015%20References.md#ref-1)
        with open(os.path.join(self.dir, "c.md"), "w") as fh:
            fh.write("# Paper\n\nAs shown in Avatar2[[1]](015%20References.md#ref-1) before.\n")
        with open(os.path.join(self.dir, "015 References.md"), "w") as fh:
            fh.write("# References\n\nSome intro.\n\n[1] Avatar2, a framework.\n")
        with open(os.path.join(self.dir, "015 References.anc"), "w") as fh:
            fh.write("ref-1\t5\n")
        c = os.path.join(self.dir, "c.md")
        refs = os.path.join(self.dir, "015 References.md")
        r = run(LUA + r"""
local c = %s
d._open(c) wait_page(c)
local ln = find("Avatar2[1]")
local shown = seen(vim.api.nvim_buf_get_lines(0, ln - 1, ln, false)[1])
put(ln, "[1]") key("gd")
wait_page(%s) vim.wait(300)
io.stdout:write(vim.json.encode({ shown = shown, src = vim.b.docs_src, line = vim.api.nvim_win_get_cursor(0)[1] }))
""" % (json.dumps(c), json.dumps(refs)), self.root)
        self.assertEqual("As shown in Avatar2[1] before.", r["shown"])
        self.assertEqual(refs, r["src"], r)
        self.assertEqual(5, r["line"], r)

    def test_figure_is_one_block(self):
        f = os.path.join(self.dir, "fig.md")
        with open(f, "w") as fh:
            fh.write("# Fig\n\nText.\n\n![Figure 8.1](media/x.png)\n\n*Figure 8.1*\n\nAfter.\n\n"
                     "![Figure 2](m/y.png)\n\nFigure 2: The board layout\n\n![logo](z.png)\n\nA paragraph.\n")
        r = run(LUA + r"""
local f = %s
d._open(f) wait_page(f)
local pv = d._view_lines(f)
io.stdout:write(vim.json.encode({ page = real(vim.api.nvim_buf_get_lines(0, 0, -1, false)), preview = real(pv),
  raw = vim.api.nvim_buf_get_lines(0, 0, -1, false) }))
""" % json.dumps(f), self.root)
        page = r["page"]
        self.assertEqual(page, r["preview"])
        # (an image's destination is out of the text: a short token stands in)
        self.assertFalse([x for x in r["raw"] if x.startswith("![") and "](i:" not in x], r["raw"])
        # (clean_markdown makes the image path absolute)
        i = next(k for k, x in enumerate(page) if x.startswith("![Figure 8.1](") and x.endswith("media/x.png)"))
        self.assertEqual(["", "After."], page[i + 1:i + 3], page)
        self.assertTrue(any(x.startswith("![Figure 2: The board layout](") for x in page), page)
        self.assertNotIn("Figure 2: The board layout", [x for x in page if not x.startswith("![")])
        j = next(k for k, x in enumerate(page) if x.startswith("![logo]("))
        self.assertEqual(["", "A paragraph."], page[j + 1:j + 3], "an image with no caption is left alone")

    def test_md_link_falls_back_to_the_sites_html_page(self):
        # a web page linking `https://site/blog/exec.md#back-to-events` where
        # the set caches https://site/blog/exec.html (the QEMU Internals blog)
        import hashlib
        wc = os.path.join(self.root, ".webcache")
        os.makedirs(wc, exist_ok=True)
        def cache(url, text):
            p = os.path.join(wc, hashlib.sha256(url.encode()).hexdigest() + ".txt")
            with open(p, "w") as fh:
                fh.write(text)
            return p
        a = cache("https://site.example/blog/tcg.html",
                  "# TCG\n\nSee the [main loop](https://site.example/blog/exec.md#back-to-events) first.\n")
        b = cache("https://site.example/blog/exec.html", "# Exec\n\nIntro.\n\n## Back to events\n\nHere.\n")
        r = run(LUA + r"""
local a, b = %s, %s
d._page(a, nil, "TCG")
wait_page(a)
local ln = find("main loop")
put(ln, "main") key("gd")
wait_page(b) vim.wait(300)
io.stdout:write(vim.json.encode({ src = vim.b.docs_src, line = vim.api.nvim_get_current_line() }))
""" % (json.dumps(a), json.dumps(b)), self.root)
        self.assertEqual(b, r["src"], r)
        self.assertIn("Back to events", r["line"], r)

    def test_anchored_page_resolves_images_without_shifting_lines(self):
        # a page with a .anc file is shown as stored (no clean_markdown), but
        # its relative image paths must still resolve against its directory
        f = os.path.join(self.dir, "ch.md")
        with open(f, "w") as fh:
            fh.write("# Chapter\n\nText.\n\n![Fig. 1](media/fig1.png)\n\n*Fig. 1*\n\nEnd.\n")
        with open(os.path.join(self.dir, "ch.anc"), "w") as fh:
            fh.write("chapter\t1\n")
        r = run(LUA + r"""
local f = %s
d._open(f) wait_page(f)
io.stdout:write(vim.json.encode({ page = real(vim.api.nvim_buf_get_lines(0, 0, -1, false)), preview = real(d._view_lines(f)) }))
""" % json.dumps(f), self.root)
        page = r["page"]
        self.assertEqual(9, len(page), "line count changed on an anchored page: %s" % page)
        self.assertEqual("![Fig. 1](%s)" % os.path.join(self.dir, "media", "fig1.png"), page[4])
        self.assertEqual(page, r["preview"])

    def test_tame_the_qemu_chapter_003_figure(self):
        cfg = os.path.expanduser("~/.config/nvim/Resources/docs/books/books-security/tame-the-qemu-sstic-2024")
        f = os.path.join(cfg, "003 2 The QEMU Object Model.md")
        if not (os.path.isfile(f) and os.path.isfile(f[:-3] + ".anc")):
            self.skipTest("Tame The QEMU chapter 003 (anchored) not present")
        with open(f, encoding="utf-8") as fh:
            src = fh.read().split("\n")
        r = run(LUA + r"""
local f = %s
d._open(f) wait_page(f)
io.stdout:write(vim.json.encode({ n = vim.api.nvim_buf_line_count(0), l117 = real({ vim.api.nvim_buf_get_lines(0, 116, 117, false)[1] })[1] }))
""" % json.dumps(f), self.root)
        self.assertEqual(len(src) - (1 if src[-1] == "" else 0), r["n"], "anchored page changed its line count")
        m = r["l117"]
        self.assertTrue(m.startswith("![Fig. 1](" + cfg + "/media/"), m)
        path = m[m.index("](") + 2:-1]
        self.assertTrue(os.path.isfile(path), path)

    def test_tame_the_qemu_footnote_both_ways(self):
        # the form pdf2md writes in that book: "Github[^1] with" and
        # "[^1]: <https://...>", shown escaped (\[^1\]) so it keeps its brackets
        cfg = os.path.expanduser("~/.config/nvim/Resources/docs/books/books-security/tame-the-qemu-sstic-2024")
        f = os.path.join(cfg, "002 1 Introduction.md")
        if not os.path.isfile(f):
            self.skipTest("Tame The QEMU chapter 002 not present")
        r = run(LUA + r"""
local f = %s
d._open(f) wait_page(f)
local ref = find("Github[^1]")
put(ref, "^1") key("gd")
local to_def = vim.api.nvim_win_get_cursor(0)[1]
local def = find("[^1]: <https")
put(def, "^1") key("gd")
io.stdout:write(vim.json.encode({ ref = ref, def = def, to_def = to_def, back = vim.api.nvim_win_get_cursor(0)[1] }))
""" % json.dumps(f), self.root)
        self.assertEqual(r["def"], r["to_def"], r)
        self.assertEqual(r["ref"], r["back"], r)

    def test_toc_plain_title(self):
        r = run(LUA + r"""
local t = {}
for _, x in ipairs({ "`recvuntilS(*a, **kw)` [source](https://x/t.py#L1)", "`recv(*a)` source",
  "The first launcher &mdash; `local-drgn.sh`", "\\_\\_init\\_\\_ and \\*literal\\*", "**Bold** _em_ `a*b*c`", "2.1.1. The `-o` Option: Output File Name" }) do
  t[#t + 1] = d._plain_title(x)
end
io.stdout:write(vim.json.encode(t))
""", self.root)
        self.assertEqual(["recvuntilS(*a, **kw)", "recv(*a)", "The first launcher — local-drgn.sh",
                          "__init__ and *literal*", "Bold em a*b*c", "2.1.1. The -o Option: Output File Name"], r)

    def test_code_span_link_and_its_argument_span_merge(self):
        import glob
        hits = sorted(glob.glob(os.path.expanduser(
            "~/.local/share/nvim/docs/ghidra/*/api/ghidra/app/util/headless/AnalyzeHeadless.md")))
        lines = ["- `void` [`launch`](#launch(ghidra.GhidraApplicationLayout,java.lang.String%5B%5D))`(GhidraApplicationLayout layout, String[] args)` — The entry point."]
        if hits:
            with open(hits[-1], encoding="utf-8") as fh:
                lines.append(fh.read().split("\n")[16])  # AnalyzeHeadless.md:17
        r = run(LUA + r"""
local out = {}
for _, l in ipairs(vim.json.decode(%s)) do
  local o, t = d._delink({ l })
  local sp = t[1] and t[1][1]
  out[#out + 1] = { line = o[1], name = sp and o[1]:sub(sp[1], sp[2]), dest = sp and sp[3] }
end
io.stdout:write(vim.json.encode(out))
""" % json.dumps(json.dumps(lines)), self.root)
        for x in r:
            self.assertIn("`launch(GhidraApplicationLayout layout, String[] args)`", x["line"], x)
            self.assertNotIn("``", x["line"], x)
            self.assertEqual("`launch", x["name"], x)
            self.assertTrue(x["dest"].startswith("#launch("), x)


if __name__ == "__main__":
    unittest.main()
