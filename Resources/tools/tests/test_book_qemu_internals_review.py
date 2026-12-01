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


if __name__ == "__main__":
    unittest.main()
