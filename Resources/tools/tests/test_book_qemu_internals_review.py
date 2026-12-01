"""Independent review checks for the :Docs set "QEMU Internals" (key qemu-internals).

Source: Airbus Seclab, "A deep dive into QEMU" (https://airbus-seclab.github.io/qemu_blog/),
a Jekyll site: a landing page (Introduction, Terminology, QEMU APIs, Disclaimer + the
list of posts) and 15 posts. The ground truth in fixtures/book_qemu_internals/truth.json
was built by the reviewer from the raw upstream HTML (fetched 2026-11-30, the
`div.wrapper > section` element the recipe selects), NOT from the converter's output:

  * series order and titles: the landing page's post list and each page's <title>
    (minus " | QEMU internals");
  * headings: every <h1>-<h6> with its text and id;
  * code: every rouge block (`div.language-X` / `pre > code.language-X`), text
    byte-exact (only the final newline rouge adds is dropped), language from the class;
  * prose: every paragraph and list item, whitespace-normalised;
  * links (an `<a href="">` with no target is skipped), images, inline code, <em>,
    <strong>, <del>.

The frozen pages are Resources/docs/.webcache/<sha256(url)>.txt, the files the
viewer opens (M._web_cf). Every check covers every article and fails listing the
offenders.
"""
import difflib
import hashlib
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))  # nvim config root
DOCS = os.environ.get("QI_REVIEW_DOCS") or os.path.join(ROOT, "Resources", "docs")  # override: a scratch copy
with open(os.path.join(HERE, "fixtures", "book_qemu_internals", "truth.json"), encoding="utf-8") as _f:
    TRUTH = json.load(_f)
SITE = "https://airbus-seclab.github.io/qemu_blog/"
SHOW = 12


def index_rows():
    p = os.path.join(DOCS, "qemu-internals", "index.tsv")
    with open(p, encoding="utf-8") as f:
        return [l.rstrip("\n").split("\t", 1) for l in f if "\t" in l]


def cache_file(url):
    return os.path.join(DOCS, ".webcache", hashlib.sha256(url.encode()).hexdigest() + ".txt")


def page(url):
    p = cache_file(url)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return f.read()


def articles(landing=True):
    return [a for a in TRUTH["articles"] if landing or a["url"] != TRUTH["landing"]]


def split_md(md):
    """(headings [(level, text)], fences [(lang, text)], prose text without fences)."""
    heads, codes, prose = [], [], []
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)(`{3,}|~{3,})\s*([^`\s]*)", lines[i])
        if m:
            ind, fence, lang = len(m.group(1)), m.group(2), m.group(3)
            body = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*" + re.escape(fence[0]) + r"{%d,}\s*$" % len(fence), lines[i]):
                body.append(lines[i][ind:] if lines[i][:ind].strip() == "" else lines[i])
                i += 1
            codes.append((lang, "\n".join(body)))
            i += 1
            prose.append("")
            continue
        h = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", lines[i])
        if h:
            heads.append((len(h.group(1)), h.group(2)))
        prose.append(lines[i])
        i += 1
    return heads, codes, "\n".join(prose)


def plain(s):
    """Markdown inline syntax off: what the reader sees as words."""
    s = re.sub(r"`([^`]*)`", lambda m: m.group(1).replace("_", "\x00").replace("*", "\x01"), s)
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"(?m)^\s*(#{1,6}\s+|[-*+]\s+|\d+\.\s+|>\s?)", "", s)
    s = re.sub(r"\\(.)", r"\1", s)
    s = re.sub(r"[*~]{1,3}(?=\S)|(?<=\S)[*~]{1,3}", "", s)
    s = re.sub(r"(?<!\w)_{1,2}(?=\S)|(?<=\S)_{1,2}(?!\w)", "", s)
    return re.sub(r"\s+", " ", s.replace("\x00", "_").replace("\x01", "*")).strip()


def words(s):
    return re.findall(r"[\w'.-]+", s.replace("\u2019", "'"))


def md_links(md):
    return re.findall(r"(?<!!)\[((?:[^\[\]]|\[[^\]]*\])*)\]\(([^)\s]*)", md)


class QemuInternalsReview(unittest.TestCase):
    maxDiff = None

    def pages(self, landing=True):
        out, missing = [], []
        for a in articles(landing):
            md = page(a["url"])
            if md is None:
                missing.append(a["url"])
            else:
                out.append((a, md))
        return out, missing

    # -- the set ---------------------------------------------------------------
    def test_series_order_and_titles(self):
        rows = index_rows()
        posts = [r for r in rows if r[1] != TRUTH["landing"]]
        self.assertEqual([u for _t, u in posts], TRUTH["series_order"], "post order != the landing page's list")
        want = {a["url"]: a["title"] for a in articles(False)}
        bad = [(t, want.get(u)) for t, u in posts if want.get(u) != t]
        self.assertFalse(bad, "picker titles that differ from the page <title>: %s" % bad[:SHOW])

    def test_landing_page_is_in_the_set(self):
        """The series' own introduction (Introduction, Terminology: host/target,
        system/user modes, emulation/JIT/virtualization and the accelerator list,
        QEMU APIs, Disclaimer: QEMU v4.2.0) is article text that exec.html links
        to as "the very first blog post"; it must be the set's first entry."""
        rows = index_rows()
        self.assertTrue(rows and rows[0][1] == TRUTH["landing"],
                        "first index row is %r, not the landing page %s" % (rows[0] if rows else None, TRUTH["landing"]))
        self.assertIsNotNone(page(TRUTH["landing"]), "landing page not frozen")

    def test_every_article_frozen(self):
        _p, missing = self.pages()
        self.assertFalse(missing, "articles with no frozen page: %s" % missing)

    # -- structure ---------------------------------------------------------------
    def test_heading_tree(self):
        bad = []
        for a, md in self.pages()[0]:
            heads, _c, _p = split_md(md)
            ours = [(l, plain(t)) for l, t in heads]
            want = [(l, t) for l, t, _id in a["headings"]]
            if ours != want:
                bad.append((a["slug"], list(difflib.unified_diff(["%d %s" % x for x in want], ["%d %s" % x for x in ours], lineterm="", n=0))[2:8]))
        self.assertFalse(bad, "heading trees differ: %s" % bad[:SHOW])

    def test_code_blocks_byte_exact(self):
        bad = []
        for a, md in self.pages()[0]:
            _h, codes, _p = split_md(md)
            if len(codes) != len(a["code"]):
                bad.append((a["slug"], "count", len(a["code"]), len(codes)))
                continue
            for n, ((_wl, wt), (_ol, ot)) in enumerate(zip(a["code"], codes), 1):
                if wt != ot:
                    d = list(difflib.unified_diff(wt.split("\n"), ot.split("\n"), lineterm="", n=0))[2:6]
                    bad.append((a["slug"], "block %d (%r...)" % (n, wt[:40]), d))
        self.assertFalse(bad, "code blocks not byte-exact: %s" % bad[:SHOW])

    def test_code_languages(self):
        bad = []
        for a, md in self.pages()[0]:
            _h, codes, _p = split_md(md)
            for n, ((wl, _wt), (ol, _ot)) in enumerate(zip(a["code"], codes), 1):
                ok = ol == wl or (wl == "plaintext" and ol in ("", "text"))
                if not ok:
                    bad.append((a["slug"], n, wl, ol))
        self.assertFalse(bad, "fence languages differ: %s" % bad[:SHOW])

    def test_word_coverage_in_order(self):
        low = []
        for a, md in self.pages()[0]:
            _h, _c, prose = split_md(md)
            tw = [w.lower() for w in words(" ".join(a["prose"]))]
            ow = [w.lower() for w in words(plain(prose))]
            sm = difflib.SequenceMatcher(None, tw, ow, autojunk=False)
            cov = sum(m.size for m in sm.get_matching_blocks()) / max(1, len(tw))
            if cov < 0.99:
                low.append((a["slug"], round(cov, 4)))
        self.assertFalse(low, "word coverage < 99%% (in order): %s" % low)

    def test_lists_tight(self):
        bad = []
        for a, md in self.pages()[0]:
            _h, _c, prose = split_md(md)
            if re.search(r"(?m)^- .*\n\n- ", prose):
                bad.append(a["slug"])
        self.assertFalse(bad, "loose lists (every upstream list is tight): %s" % bad)

    # -- inline ------------------------------------------------------------------
    def test_links_kept(self):
        bad = []
        for a, md in self.pages()[0]:
            hrefs = [h for _t, h in md_links(md)]
            # an in-series `X.md` link rewritten to its article `X.html` is the same link
            same = lambda h: re.sub(r"^(%s[\w-]+)\.md(?=#|$)" % re.escape(SITE), r"\1.html", h)
            bad += [(a["slug"], t, h) for t, h in a["links"] if h not in hrefs and same(h) not in hrefs]
        self.assertFalse(bad, "upstream links missing (absolute URL): %s" % bad[:SHOW])

    def test_in_set_links_reach_their_article(self):
        """A link to another post of the series must open the frozen post: gd
        tries the URL, +/-trailing slash, +/-.html (docs.lua follow_link). Upstream
        writes four of them as raw `X.md` (tcg_p2 x2, tcg_p3, snapshot): they must
        reach X.html, and exec's "first blog post" must reach the landing page."""
        bad = []
        for a, md in self.pages()[0]:
            for t, h in md_links(md):
                if not h.startswith(SITE) or "/assets/" in h:
                    continue
                u = h.split("#", 1)[0]
                cands = [u, u + "/", u.rstrip("/"), u + ".html", re.sub(r"\.html$", "", u)]
                if not any(os.path.exists(cache_file(c)) for c in cands):
                    bad.append((a["slug"], t, h))
        self.assertFalse(bad, "in-series links gd cannot open: %s" % bad[:SHOW])

    def test_inline_code(self):
        bad = []
        for a, md in self.pages()[0]:
            flat = re.sub(r"\s+", " ", md)
            for c in a["inline_code"]:
                c = re.sub(r"\s+", " ", c)
                if "`%s`" % c not in flat and "`` %s ``" % c not in flat:
                    bad.append((a["slug"], c))
        self.assertFalse(bad, "inline code spans missing: %s" % bad[:SHOW])

    def test_emphasis_strong_strike(self):
        bad = []
        for a, md in self.pages()[0]:
            flat = re.sub(r"\s+", " ", md)
            bad += [(a["slug"], "em", e) for e in a["em"] if "*%s*" % e not in flat and "_%s_" % e not in flat]
            bad += [(a["slug"], "strong", e) for e in a["strong"] if "**%s**" % e not in flat]
            bad += [(a["slug"], "del", e) for e in a["strike"] if "~~%s~~" % e not in flat]
        self.assertFalse(bad, "emphasis lost: %s" % bad[:SHOW])

    def test_images_leave_a_trace(self):
        bad = []
        for a, md in self.pages()[0]:
            for alt, src in a["images"]:
                if "![%s](%s)" % (alt, src) not in md:
                    bad.append((a["slug"], alt, src))
        self.assertFalse(bad, "figures missing (want ![alt](absolute src)): %s" % bad)

    def test_no_chrome_raw_markup_or_entities(self):
        bad = []
        chrome = ("View the Project on GitHub", "Hosted on GitHub Pages", "This project is maintained by",
                  "orderedlist", "A series of posts about QEMU internals:")
        for a, md in self.pages()[0]:
            _h, _c, prose = split_md(md)
            bad += [(a["slug"], "chrome", c) for c in chrome if c in md]
            bad += [(a["slug"], "html", m) for m in re.findall(r"</?(?:span|div|code|pre|a|em|strong|p|br|del|img|header|footer)\b[^>]*>", prose)]
            bad += [(a["slug"], "entity", m) for m in re.findall(r"&(?:[a-z]+|#\d+);", prose)]
            bad += [(a["slug"], "escape", m) for m in re.findall(r"\\[^\s]", re.sub(r"`[^`]*`", "", prose))]
        self.assertFalse(bad, "chrome / raw markup / escapes in prose: %s" % bad[:SHOW])

    def test_page_starts_with_its_title(self):
        bad = []
        for a, md in self.pages(False)[0]:
            first = md.split("\n", 1)[0]
            if first != "# " + a["title"]:
                bad.append((a["slug"], first))
        self.assertFalse(bad, "page h1 != article title: %s" % bad)


# -- second review (2026-12-01): defects found in the real viewer ----------------
import subprocess
import tempfile

LUA = os.path.join(ROOT, "lua", "config", "docs.lua")


def run_nvim_lua(body, timeout=180):
    """Run `body` (Lua) in a headless nvim with the owner's config; it writes its
    result with io.stdout:write. Nothing may open on the desktop."""
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as f:
        f.write("vim.ui.open = function() return { wait = function() return { code = 0 } end }, nil end\n")
        f.write(body)
        f.write("\nvim.cmd('qa!')\n")
        path = f.name
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env["BROWSER"] = "true"
    try:
        p = subprocess.run(["nice", "-n", "10", "nvim", "--headless", "-c", "luafile " + path],
                           capture_output=True, text=True, timeout=timeout, env=env, cwd=os.path.expanduser("~"))
    finally:
        os.unlink(path)
    return p.stdout + p.stderr


class QemuInternalsReview2(unittest.TestCase):
    maxDiff = None

    def test_review2_ctrl_o_after_cross_page_anchor_returns_to_origin(self):
        """tcg_p2.html (frozen .webcache/2103d039...txt) line 140 links
        "main cpu loop events handling" -> exec.html#back-to-events-handling.
        gd lands on exec line 115 (## Back to events handling). ONE <C-o> must
        return to tcg_p2 line 140, as a browser's Back does. Actual: the first
        <C-o> lands on exec line 1 (the page-open position M._goto_anchor,
        lua/config/docs.lua:1478, leaves in the native jumplist, which
        M._page_jump, docs.lua:817, walks first); a second <C-o> is needed.
        Same for tcg_p2 -> tcg_p1#translating-instructions,
        tcg_p1#example-powerpc-basic-block-translation, tcg_p3 -> tcg_p2#tcg-helpers."""
        out = run_nvim_lua(r"""
local M = require("config.docs")
local root = vim.fn.expand("~/.config/nvim/Resources/docs")
M._page(M._web_cf("https://airbus-seclab.github.io/qemu_blog/tcg_p2.html"), root .. "/qemu-internals",
  "A deep dive into QEMU: The Tiny Code Generator (TCG), part 2")
local row, col
for i, l in ipairs(vim.api.nvim_buf_get_lines(0, 0, -1, false)) do
  local c = l:find("main cpu loop events handling", 1, true)
  if c then row, col = i, c end
end
vim.api.nvim_win_set_cursor(0, { row, col })
vim.api.nvim_feedkeys(vim.api.nvim_replace_termcodes("gd", true, false, true), "x", false)
vim.wait(5000, function() return vim.api.nvim_buf_get_name(0):find("execution loop", 1, true) ~= nil and vim.fn.line(".") > 1 end)
local at = vim.fn.line(".")
vim.api.nvim_feedkeys(vim.api.nvim_replace_termcodes("<C-o>", true, false, true), "x", false)
vim.wait(1500, function() return false end)
io.stdout:write(string.format("RESULT origin=%d anchor=%d back=%s:%d\n", row, at,
  (vim.api.nvim_buf_get_name(0):gsub("^docs://%d+/", "")), vim.fn.line(".")))
""")
        m = re.search(r"RESULT origin=(\d+) anchor=(\d+) back=(.*):(\d+)", out)
        self.assertTrue(m, "headless run failed: %s" % out[-800:])
        self.assertEqual(m.group(2), "115", "gd did not land on ## Back to events handling")
        self.assertEqual((m.group(3), m.group(4)),
                         ("A deep dive into QEMU: The Tiny Code Generator (TCG), part 2", m.group(1)),
                         "one <C-o> after a cross-page #anchor link should return to tcg_p2:%s; it went to %s:%s"
                         % (m.group(1), m.group(3), m.group(4)))

    def test_review2_docs_symbol_has_an_index_for_the_book(self):
        """:DocsSymbol qemu-internals shows `Docs: no symbol index for
        qemu-internals` and a "Press ENTER" prompt (lua/config/docs/search.lua:2890):
        Resources/docs/qemu-internals/symbols.tsv does not exist. Expected: an
        index (recipe opt symbols=..., Resources/tools/recipes.tsv:382) holding
        the headings and the QEMU functions/types the posts document, each at the
        line that holds it, e.g. tb_gen_code (tcg_p1 :11/:14), cpu_exec (exec),
        MemoryRegion (regions :79), qemu_set_irq (interrupts), vm_stop (runstate)."""
        symf = os.path.join(DOCS, "qemu-internals", "symbols.tsv")
        self.assertTrue(os.path.exists(symf), "no %s: :DocsSymbol qemu-internals errors" % symf)
        rows = [l.rstrip("\n").split("\t") for l in open(symf, encoding="utf-8") if l.strip()]
        names = {r[0] for r in rows}
        want = ["tb_gen_code", "cpu_exec", "MemoryRegion", "qemu_set_irq", "vm_stop", "tcg_gen_code",
                "Back to events handling", "Translating instructions", "TCG Helpers"]
        self.assertFalse([w for w in want if w not in names], "symbols missing from the index")
        bad = []
        for r in rows:
            md = page(r[2].split("#", 1)[0])
            if md is None or not (0 < int(r[3]) <= md.count("\n") + 1) or r[0].lower() not in md.split("\n")[int(r[3]) - 1].lower():
                bad.append(r)
        self.assertFalse(bad, "symbol rows not at a line holding the name: %s" % bad[:SHOW])

    def test_review2_figures_viewable_in_the_viewer(self):
        """The three figures (machine.html "CPIOM architecture", pci.html and
        pci_slave.html "CPIOM PCI subsystem") stay remote URLs
        (https://airbus-seclab.github.io/qemu_blog/docs/assets/images/*.png).
        In the viewer only the alt text shows; <CR>/gd on the line only echoes
        `External link: ...png` (docs.lua:1102 shows a figure only for a readable
        local file, docs.lua:2305). Expected: the frozen set holds a local copy
        each image line points at, so <CR> opens it (show_figure, snacks.image)."""
        bad = []
        for a, md in QemuInternalsReview.pages(self)[0]:
            for alt, src in re.findall(r"!\[([^\]]*)\]\(([^)\s]+)", md):
                local = src if src.startswith("/") else os.path.join(DOCS, "qemu-internals", src)
                if not os.path.isfile(local):
                    bad.append((a["slug"], alt, src))
        self.assertFalse(bad, "figures with no local file the viewer can show: %s" % bad)

    def test_review2_no_url_left_in_rendered_text(self):
        """Links are moved out of the buffer (M._delink) but image lines keep
        `![alt](https://...png)` as buffer text: conceal hides the URL, yet the
        line still takes its full wrapped height, so a blank screen row follows
        "CPIOM architecture" (machine line 47; pci 21; pci_slave 7), seen with
        tmux capture-pane at 160x50. Expected: no destination URL left in the
        rendered page text."""
        out = run_nvim_lua(r"""
local M = require("config.docs")
local root = vim.fn.expand("~/.config/nvim/Resources/docs")
for _, row in ipairs(vim.fn.readfile(root .. "/qemu-internals/index.tsv")) do
  local u = row:match("\t(.+)$")
  local lines = M._page_shown(M._web_cf(u), root .. "/qemu-internals")
  lines = M._delink(lines)
  local fence = false
  for i, l in ipairs(lines) do
    if l:match("^%s*```") then fence = not fence
    elseif not fence and l:find("%]%(https?://") then io.stdout:write(string.format("URL %s:%d %s\n", u, i, l:sub(1, 90))) end
  end
end
io.stdout:write("DONE\n")
""")
        self.assertIn("DONE", out, "headless run failed: %s" % out[-800:])
        self.assertFalse(re.findall(r"^URL .*$", out, re.M), "URLs left in the rendered text")

    def test_review2_picker_rows_tell_the_posts_apart(self):
        """:DocsFile qemu-internals and :DocsGrep qemu-internals (160-column
        terminal, preview on) cut each row at 58 title columns + "··": both
        "A deep dive into QEMU: The Tiny Code Generator (TCG), part 1" and
        "... part 2" read "A deep dive into QEMU: The Tiny Code Generator (TCG), part··"
        and grep rows lose the line number and the matched text. Expected: rows
        whose visible part identifies the post, and grep rows that keep :lnum
        and the match.  Checked on the DISPLAYED rows: the real formatter
        (docs_grep_fmt.py, list and run modes) at the list width a 160-column
        terminal gives (FZF_COLUMNS), each row cut where fzf cuts it."""
        import subprocess
        import tempfile
        fmt = os.path.join(os.path.dirname(HERE), "docs_grep_fmt.py")
        lw = (int(160 * 0.8) - 2) // 2  # the list half of the picker at 160 columns
        env = dict(os.environ, FZF_COLUMNS=str(lw), DOCS_ROW_COLUMNS=str(lw))
        width = lw - 3  # fzf's pointer / marker gutter

        def shown(row):
            return re.sub(r"\x1b\[[0-9;]*m", "", row).split("\t")[0][:width]

        q = "translation block"
        out = run_nvim_lua(r"""
local d = require("config.docs")
local s = d._set_scope("qemu-internals")
io.stdout:write("SCOPE\t" .. tostring(s) .. "\n")
for _, e in ipairs(d._file_entries(s) or {}) do io.stdout:write("FILE\t" .. e .. "\n") end
-- the pipeline the live picker runs: ripgrep, then the formatter's ranked rows
io.stdout:write("GREP\t" .. (d._grep_pipeline(%s, s, { header = true }):gsub("\n", " ")) .. "\n")
""" % json.dumps(q))
        files = [l.split("\t", 1)[1] for l in out.splitlines() if l.startswith("FILE\t")]
        grep = [l.split("\t", 1)[1] for l in out.splitlines() if l.startswith("GREP\t")]
        self.assertTrue(files and grep, "headless run failed: %s" % out[-800:])
        tcg = ("The Tiny Code Generator (TCG), part 1", "The Tiny Code Generator (TCG), part 2")
        # :DocsFile
        with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as fh:
            fh.write("\n".join(files) + "\n")
            lf = fh.name
        try:
            rows = subprocess.run(["python3", "-I", fmt, "list", lf, "file", ""], env=env,
                                  capture_output=True, text=True, timeout=120).stdout.splitlines()
        finally:
            os.unlink(lf)
        vis = [shown(r) for r in rows if any(t in r.replace("\u2026", "") or t[-6:] in r for t in tcg)]
        vis = [v for v in vis if "part 1" in v or "part 2" in v]
        self.assertEqual(2, len(vis), "the two TCG rows of :DocsFile, as shown: %s" % vis)
        self.assertNotEqual(vis[0], vis[1], ":DocsFile rows read the same: %s" % vis)
        # :DocsGrep
        rows = subprocess.run(["sh", "-c", grep[0]], env=env, capture_output=True, text=True,
                              timeout=300, cwd=os.path.expanduser("~")).stdout.splitlines()
        hits = {}
        for r in rows:
            f = r.split("\t")
            if len(f) > 3 and f[1] not in ("x", "n"):
                v = shown(r)
                for t in tcg:
                    if t[-6:] in v:
                        hits.setdefault(t, []).append((v, f[3]))
        self.assertEqual(set(tcg), set(hits), "grep rows of both TCG posts, as shown: %s" % hits)
        # every row shows the match after its label; a text-line row (not a
        # name row, "label  name") shows its :lnum too
        bad = [(v, n) for t in tcg for v, n in hits[t]
               if not re.search(r"(?i)translat", re.split(r"part [12]", v, maxsplit=1)[-1])]
        self.assertFalse(bad, "grep rows without the matched text in view: %s" % bad)
        for t in tcg:
            lines = [(v, n) for v, n in hits[t] if re.search(r"part [12]:\d", v)]
            self.assertTrue(lines, "no text-line row of %s: %s" % (t, hits[t]))
            self.assertFalse([(v, n) for v, n in lines if ":%s " % n not in v],
                             "text-line rows without their :lnum in view: %s" % lines)
        self.assertNotEqual([v for v, _ in hits[tcg[0]]], [v for v, _ in hits[tcg[1]]])

    def test_review2_root_hidden_comment_matches_the_menus(self):
        """lua/config/docs.lua:9383-9384 says "QEMU Internals and the QMP library
        are rows of the QEMU menu"; QEMU Internals is a Books row only (the QEMU
        menu's own comment at docs.lua:8626 says so, and the menu has no such row)."""
        src = open(LUA, encoding="utf-8").read()
        n = src.count("(QEMU Internals and the QMP library\n-- are rows of the QEMU menu")
        self.assertEqual(n, 0, "stale comment (docs.lua:9383): QEMU Internals is not a QEMU menu row")


if __name__ == "__main__":
    unittest.main()
