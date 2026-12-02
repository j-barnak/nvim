"""Selector tests for the multi-site article sets: slub, snapshot-fuzzer,
syzkaller-articles, wtf-articles (one recipe per site inside each set).

    python3 -m unittest discover -s Resources/tools/tests -p 'test_sets_d_d*.py' -v

Fixtures are fixtures/sets_d/<set>__<site>.{html,json,md}; the per-fixture
tests (selector, words, chrome, universal, golden) come from
test_sets_d_base.make_tests. A golden here is the specification, corrected by
hand against the page; where the tool is wrong the golden test FAILS on
purpose (see the json "notes" and the report).

RECIPES below is the verified recipe of every site of every set, in the
recipes.tsv column order plus the chapters it covers; test_recipe_* pins each
fixture to its row, so a fixture cannot drift from the recipe it documents.
"""
import hashlib
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import test_sets_d_base as base  # noqa: E402

SETS = ["slub", "snapshot-fuzzer", "syzkaller-articles", "wtf-articles"]

# (set, fixture cases, chapters, selector, content opts, clean opts, url prefix)
# (recipes.tsv row of xairy.io: the xairy prefilter and the drops of its
# collapsed duplicates and print-only blocks)
XAIRY_COPTS = 'xairy,abs,drop=.block-toc-wrapper|.side-toc-reminder|div.block-note:-soup-contains("Keep an eye out for the side notes")|.no-screen|div[id$=-off]'
RECIPES = [
    ("slub", ["phrack"], "1", "article.framed", "phrack,abs", "",
     "https://phrack.org/issues/"),
    ("slub", ["dangokyo"], "2", "div.entry-content", "brush,jetpack,abs", "",
     "https://dangokyo.wordpress.com/"),
    ("slub", ["argp"], "3", "article.post", "abs", "",
     "https://argp.github.io/"),
    ("slub", ["oracle-1"], "5-8", "div.post-content", "brush,unescape,abs", "nbsp",
     "https://blogs.oracle.com/linux/post/"),
    ("slub", ["lwn-slub"], "9", "div.ArticleText", "lwn,barefence,abs", "",
     "https://lwn.net/Articles/"),
    ("slub", ["ruffell"], "10", "div.post-body", "abs", "",
     "https://ruffell.nz/"),
    ("slub", ["kernel-internals"], "11", "article.md-content__inner", "mkdocs,abs", "",
     "https://kernel-internals.org/"),
    ("slub", ["syst3mfailure"], "12", "div.post-content", "chroma,abs", "",
     "https://syst3mfailure.io/"),
    ("slub", ["hammertux"], "13", "div.content", "abs", "",
     "https://hammertux.github.io/"),
    ("snapshot-fuzzer", ["h0mbre-lucid-1", "h0mbre-caveman-5"], "1-6,8-13",
     "div.post-content", "abs", "", "https://h0mbre.github.io/"),
    ("snapshot-fuzzer", ["doar-e"], "7", "div.entry-content", "doare,abs", "",
     "https://doar-e.github.io/"),
    ("syzkaller-articles", ["collabora-1", "collabora-4"], "1-4",
     "div.newsroom2019PostBodyWrapper", "abs", "", "https://www.collabora.com/"),
    ("syzkaller-articles", ["xairy"], "5", "div.post-content", XAIRY_COPTS, "",
     "https://xairy.io/"),
    ("syzkaller-articles", ["slavamoskvin-1", "slavamoskvin-2"], "6-7",
     "div.post", "chroma,abs", "", "https://slavamoskvin.com/"),
    ("syzkaller-articles", ["willsroot"], "8", "div.post-body", "vscode,abs", "nbsp",
     "https://www.willsroot.io/"),
    ("syzkaller-articles", ["lwn-coverage"], "9", "div.ArticleText",
     "lwn,barefence,abs", "", "https://lwn.net/Articles/"),
    # wtf-articles ch 1 is the doar-e page of snapshot-fuzzer ch 7 (same URL,
    # same cache file): its fixture is snapshot-fuzzer__doar-e.
    ("wtf-articles", [], "1", "div.entry-content", "doare,abs", "",
     "https://doar-e.github.io/"),
    ("wtf-articles", ["ret2"], "2", "article.post", "abs", "",
     "https://blog.ret2.io/"),
    ("wtf-articles", ["thalium"], "3", "article.post", "chroma,abs", "",
     "https://blog.thalium.re/"),
    ("wtf-articles", ["fortinet"], "4", "div.responsivegrid.aem-GridColumn", "courier,abs", "",
     "https://www.fortinet.com/blog/"),
    ("wtf-articles", ["infoguard"], "5", "div.markdown-content", "shiki,abs", "",
     "https://labs.infoguard.ch/"),
]

# A fixture kept only to exercise an opt on markup the live recipe can no
# longer be fetched for; it is deliberately NOT on its site's recipe row.
OFF_RECIPE = {"slub__oracle-2-old"}


class TestSetsDD(unittest.TestCase):
    """Per-fixture selector / words / chrome / universal / golden tests."""
    maxDiff = None


base.make_tests(TestSetsDD, SETS)


class TestRecipes(unittest.TestCase):
    """Every fixture uses exactly the recipe row recorded for its site, and
    every index.tsv URL of the four sets is covered by exactly one row."""

    def test_fixture_matches_recipe_row(self):
        seen = set()
        for st, cases, _ch, sel, co, cl, prefix in RECIPES:
            for c in cases:
                name = "%s__%s" % (st, c)
                seen.add(name)
                meta, _html, _gold, _anc = util.load(base.AREA, name)
                self.assertEqual((sel, co, cl),
                                 (meta["selector"], meta["copts"], meta["clopts"]), name)
                self.assertTrue(meta["url"].startswith(prefix), name)
        have = set(base.set_cases(SETS)) - OFF_RECIPE
        self.assertEqual(have, seen)

    def test_every_index_url_has_one_recipe(self):
        docs = os.path.join(util.TOOLS, "..", "docs")
        for st in SETS:
            with open(os.path.join(docs, st, "index.tsv"), encoding="utf-8") as fh:
                urls = [l.rstrip("\n").split("\t")[-1] for l in fh if l.strip()]
            for u in urls:
                if u.lower().endswith(".pdf"):
                    continue  # slub ch 4 and 14: pdf_build.sh, no HTML stage
                rows = [r for r in RECIPES if r[0] == st and u.startswith(r[6])]
                self.assertEqual(1, len(rows), "%s: %s" % (st, u))


class TestPdfChapters(unittest.TestCase):
    """slub ch 4 (LSS EU 2024 slides) and ch 14 (SLUBStick paper) are PDFs:
    there is no selector, so only the committed cache pages can be checked."""
    URLS = [
        "https://static.sched.com/hosted_files/lsseu2024/37/2024%2C%20LSS%20EU_%20SLUB%20Internals%20for%20Exploit%20Developers.pdf",
        "https://lukasmaar.github.io/publications/usenix24-slubstick.pdf",
    ]

    def page(self, url):
        p = os.path.join(util.TOOLS, "..", "docs", ".webcache",
                         hashlib.sha256(url.encode()).hexdigest() + ".txt")
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    def test_universal(self):
        for u in self.URLS:
            md = self.page(u)
            self.assertGreater(len(md), 20000, u)
            self.assertEqual([], util.universal_problems(md)[:10], u)

    def test_no_pdf_artifacts(self):
        for u in self.URLS:
            md = self.page(u)
            self.assertNotIn("\f", md, u)
            self.assertNotRegex(md, "[ﬀ-ﬄ]", u)        # ligatures
            self.assertNotRegex(md, "[\x00-\x08\x0b\x0e-\x1f]", u)

    def test_paper_listings_keep_their_line_numbers(self):
        # the prose cites "Line 4", "Lines 6 and 8": the gutter numbers are
        # content and stay; the caption label is regular NimbusRomNo9L in the
        # PDF, so italics (ruling 23). Golden: Listings 1 and 2 with their
        # captions, checked against the PDF (mutool stext, 2026-12-01).
        md = self.page(self.URLS[1])
        gold = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "fixtures", "pdf_listings", "slubstick_listings.md")
        with open(gold, encoding="utf-8") as fh:
            want = fh.read()
        self.assertIn(want.strip("\n"), md)
        self.assertIn(" 4     char *desc = kmalloc(len, GFP_KERNEL);", md)
        self.assertIn("*Listing 1:* The `add_key` syscall", md)


def conv(html, selector="div.c", copts="abs", clopts="", url="https://ex.org/blog/post/"):
    return util.convert(html, "content", selector, url, copts, clopts)[0]


class TestRepros(unittest.TestCase):
    """The smallest HTML that reproduces each converter bug the fixtures of
    these four sets ran into (numbered as in the report)."""

    def test_base_href_is_honoured_by_abs(self):
        # collabora.com: <base href="https://www.collabora.com/"> and links
        # written "news-and-blog/...". abs resolves them against the page URL.
        md = conv('<html><head><base href="https://ex.org/"></head><body><div class="c">'
                  '<p><a href="news/x/">l</a> <img src="assets/i.png" alt="i"></p>'
                  '</div></body></html>')
        self.assertIn("(https://ex.org/news/x/)", md)
        self.assertIn("(https://ex.org/assets/i.png)", md)

    def test_table_cell_keeps_inline_markup(self):
        # thalium: <td><strong>t</strong></td>; flatten_tables rebuilds a cell
        # from text runs + links only.
        md = conv('<div class="c"><table><tr><th>A</th><th>B</th></tr><tr>'
                  '<td>see <code>x_y</code>, <b>ok</b></td>'
                  '<td><a href="http://a/">l</a>, <em>done</em></td></tr></table></div>')
        self.assertIn("see `x_y`, **ok**", md)
        self.assertIn("[l](http://a/), *done*", md)

    def test_backslash_before_punctuation_keeps_the_character(self):
        # hammertux: "= 48\%)" comes out "= 48\\)" - the % is gone. Only the
        # docbook opt doubles the backslash before pandoc sees it.
        md = conv('<div class="c"><p>overhead of 31/64 * 100 = 48\\%). Flags (\\*) ok</p></div>')
        self.assertIn("%", md)
        self.assertIn("48\\\\%)", md)
        self.assertIn("(\\\\*)", md)   # ruling 13: "(\\*)" shows "(\*)"; a third escape is not needed

    def test_code_language_survives_a_styled_pre(self):
        # Hugo without the chroma class (slavamoskvin, thalium):
        # <pre style tabindex><code class="language-bash" data-lang="bash">
        md = conv('<div class="c"><div class="highlight"><pre tabindex="0" '
                  'style="color:#f8f8f2"><code class="language-bash" data-lang="bash">'
                  'git clone x\n</code></pre></div></div>')
        self.assertIn("``` bash\ngit clone x\n```", md)

    def test_shiki_reads_astro_data_language(self):
        # infoguard: <pre class="astro-code github-dark" data-language="cpp">
        md = conv('<div class="c"><pre class="astro-code github-dark" data-language="cpp" '
                  'tabindex="0"><code><span class="line"><span>int a;</span></span>\n'
                  '<span class="line"><span>int b;</span></span></code></pre></div>',
                  copts="shiki,abs")
        self.assertIn("``` cpp\nint a;\nint b;\n```", md)

    def test_heading_inside_a_link_leaves_no_empty_link(self):
        # ret2: <a href="/post/"><h1>Title</h1></a>
        md = conv('<div class="c"><a href="/2021/p/"><h1>Title</h1></a><p>x</p></div>')
        self.assertNotIn("[](", md)
        self.assertIn("# Title", md)

    def test_lwn_bigquote_is_a_blockquote(self):
        md = conv('<div class="ArticleText"><main><p>He says:</p>'
                  '<div class="BigQuote">Queues exist per node.</div><p>After.</p></main></div>',
                  selector="div.ArticleText", copts="lwn,barefence,abs")
        self.assertIn("> Queues exist per node.", md)

    def test_lwn_comment_gate_is_dropped(self):
        md = conv('<div class="ArticleText"><main><p>Last paragraph.</p><br clear="all">'
                  '<table class="IndexEntries"><tr><th>Index entries for this article</th></tr></table>'
                  '<br clear="all"><hr>The LWN site is currently under high scraper load, so comment '
                  'display has been suppressed for anonymous users.<p><blockquote>'
                  '<form action="/Articles/1/#Comments" method="POST"><input type="submit" '
                  'value="See the comments"></form></blockquote><p><b>Note</b>: you can avoid this '
                  'step in the future by logging into your LWN account.</main></div>',
                  selector="div.ArticleText", copts="lwn,barefence,abs")
        self.assertEqual("Last paragraph.\n", md)

    def test_lwn_pre_is_fenced_without_barefence(self):
        # the recorded recipe was "lwn,abs": before mdnorm.py existed both
        # bare <pre> listings of the real page (ch 9 of syzkaller-articles)
        # came out as INDENTED blocks, four columns to the right, with no
        # fence. mdnorm now fences them; this pins that.
        meta, html, _gold, _anc = util.load(base.AREA, "syzkaller-articles__lwn-coverage")
        md = util.convert(html, "content", meta["selector"], meta["url"], "lwn,abs", "")[0]
        self.assertNotIn("\n        mmap(&(0x7f0000000000)=nil", md)
        self.assertIn("```\n    mmap(&(0x7f0000000000)=nil", md)

    def test_hidden_inline_duplicate_is_dropped(self):
        # xairy: <div id="x-off">short</div><div id="x-on" style="display:none">full</div>
        # both variants are emitted. The expanded one is the content.
        md = conv('<div class="c"><div id="x-off"><p>short version</p></div>'
                  '<div id="x-on" style="display:none"><p>full version</p></div>'
                  '<div class="no-screen"><p>print only</p></div></div>', copts=XAIRY_COPTS)
        self.assertEqual(1, md.count("version"))
        self.assertNotIn("print only", md)

    def test_unmatched_selector_does_not_fall_back_to_article(self):
        # webextract content mode: s.select_one(arg) or s.find("article").
        # A recipe whose selector stops matching silently builds some other
        # element instead of failing the page.
        import docsbuild
        with self.assertRaises(docsbuild.ConvertError):
            conv('<html><body><article><p>wrong element</p></article></body></html>',
                 selector="div.does-not-exist")


if __name__ == "__main__":
    unittest.main()
