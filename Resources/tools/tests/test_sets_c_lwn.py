"""LWN responses that are NOT an article and must never be stored as a page.

A subscriber-only article (younger than about two weeks) answers HTTP 403 with
an ordinary-looking LWN page: div.PageHeadline + div.ArticleText both exist,
and the "article" is 90 words of login form, so neither "selector matched" nor
"body is longer than 120 bytes" (the test lua/config/docs.lua's lwn_fetch
uses) tells it from a real one. docsbuild.fetch() raises on a 403, but a
bulk fetcher that keeps the body of an error response (curl without -f, a
proxy, a retry wrapper) would store it. `lwn_not_article` below is the check
to promote into the build (fixture: fixtures/sets_c/lwn__paywall_403.html,
served 2026-11-29 for https://lwn.net/Articles/1106537/).

The same helper flags LWN's "comments suppressed, high scraper load" variant as
still being an article (it is: only the comment thread is withheld).
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402

AREA = "sets_c"


def lwn_not_article(html):
    """Why an lwn.net response is not an article ("" when it is one)."""
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    title = " ".join(m.group(1).split()) if m else ""
    if title.startswith("Subscription required"):
        return "subscriber-only"
    if re.search(r"is currently available to LWN\s+subscribers only", html):
        return "subscriber-only"
    if 'class="ArticleText"' not in html:
        return "no ArticleText (rate-limit / error page)"
    return ""


class LwnPaywall(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(util.FIXTURES, AREA, name), encoding="utf-8") as fh:
            return fh.read()

    def test_paywall_is_recognised(self):
        self.assertEqual("subscriber-only",
                         lwn_not_article(self.read("lwn__paywall_403.html")))

    def test_paywall_states_release_date(self):
        # the page says when it becomes free: a bulk build can schedule a retry
        html = self.read("lwn__paywall_403.html")
        m = re.search(r"this item will become freely\s+available on (\w+ \d+, \d{4})", html)
        self.assertIsNotNone(m)
        self.assertEqual("December 10, 2026", m.group(1))

    def test_paywall_would_convert_to_a_plausible_page(self):
        # documents WHY status/marker detection is needed: the recipe happily
        # converts the paywall page into > 120 bytes of markdown.
        md, _ = util.convert(self.read("lwn__paywall_403.html"), "content",
                             "div.ArticleText", "https://lwn.net/Articles/1106537/",
                             "lwn,abs", "")
        self.assertGreater(len(md), 120)
        self.assertIn("subscribers only", md)

    def test_real_articles_are_not_flagged(self):
        for case in util.cases(AREA):
            if "lwn" not in case:
                continue
            _meta, html, _g, _a = util.load(AREA, case)
            self.assertEqual("", lwn_not_article(html), case)


if __name__ == "__main__":
    unittest.main()
