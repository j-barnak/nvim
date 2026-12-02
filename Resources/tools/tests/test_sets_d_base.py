"""Shared machinery for the sets_d selector tests (no tests of its own).

Every fixture is fixtures/sets_d/<set>__<case>.{html,json,md}. Beyond the
harness fields (url, mode, selector, copts, clopts, source, notes) the json
may hold:

    "article"  CSS of the element whose words must all survive (default: the
               recipe selector; needed for mediawiki mode, whose selector is "")
    "drop"     {css: reason}  chrome INSIDE the article that the recipe must
               remove; cut from the article before the word check
    "allow"    {word: reason} words of the article the markdown may lack
    "absent"   [str]  chrome strings that must not occur in the markdown
    "present"  [str]  strings that must occur in the markdown
    "pre"      [script]  tools/<script> run as stdin->stdout filters on the
               HTML before webextract (x86-insns: fc_tables.py)
    "post"     [script]  tools/<script> run on the markdown afterwards; a name
               ending ":inplace" is given a temp file path instead of stdin
    "post_re"  [[pattern, replacement]]  re.sub applied before "post" (the sed
               stage of a *_build.sh, which runs before align_tables.py)

make_tests(cls, set_names) generates, per fixture of those sets:
    test_selector_*  test_words_*  test_chrome_*  test_universal_*  test_golden_*
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402

AREA = "sets_d"


def set_cases(set_names):
    return [c for c in util.cases(AREA) if c.split("__")[0] in set_names]


def _filter(script, text):
    p = subprocess.run([sys.executable, os.path.join(util.TOOLS, script)],
                       input=text.encode("utf-8"), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError("%s: %s" % (script, p.stderr.decode()[-300:]))
    return p.stdout.decode("utf-8")


_memo = {}


def run(case):
    """(meta, html-after-pre, markdown, golden) for one fixture, memoised."""
    if case in _memo:
        return _memo[case]
    meta, html, golden, _anc = util.load(AREA, case)
    for s in meta.get("pre", []):
        html = _filter(s, html)
    md, _ = util.convert(html, meta.get("mode", "content"),
                         meta.get("selector", ""), meta.get("url", ""),
                         meta.get("copts", ""), meta.get("clopts", ""))
    for pat, rep in meta.get("post_re", []):
        md = re.sub(pat, rep, md)
    for s in meta.get("post", []):
        if s.endswith(":inplace"):
            fd, tmp = tempfile.mkstemp(suffix=".md")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(md)
            try:
                subprocess.run([sys.executable,
                                os.path.join(util.TOOLS, s[:-8]), tmp],
                               check=True, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
                with open(tmp, encoding="utf-8") as fh:
                    md = fh.read()
            finally:
                os.remove(tmp)
        else:
            md = _filter(s, md)
    md = md.rstrip("\n") + "\n"
    # (ruling 9: a title outside the article, stated as json "title", heads
    # the page as docsbuild.build_set writes it)
    md = util.with_title(md, [], meta.get("title"))[0]
    _memo[case] = (meta, html, md, golden)
    return _memo[case]


def article(meta, html):
    """Outer HTML of what the recipe selects (first alternative that matches),
    with the declared chrome ("drop") cut out; None when nothing matches."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    sel = meta.get("article") or meta.get("selector", "")
    for alt in sel.split(" || "):
        hits = soup.select(alt)
        if hits:
            for css in meta.get("drop", {}):
                for h in hits:
                    for bad in h.select(css):
                        bad.decompose()
            # (chrome that is a bare text node, no element to select: the
            # converter's own opt removes it - LWN's scraper-load notice)
            for rx in meta.get("drop_text", {}):
                for h in hits:
                    for t in h.find_all(string=re.compile(rx)):
                        # (the whole paragraph when the text is one: "<b>Note</b>: ...")
                        par = t.parent
                        if par is not None and par.name == "p" and re.search(rx, par.get_text(" ")):
                            par.decompose()
                        else:
                            t.extract()
            return "".join(str(h) for h in hits)
    return None


def make_tests(cls, set_names):
    for case in set_cases(set_names):
        safe = re.sub(r"\W", "_", case)

        def selector(self, case=case):
            meta, html, _md, _g = run(case)
            self.assertIsNotNone(article(meta, html),
                                 "selector matches nothing: %r" % meta.get("selector"))

        def words(self, case=case):
            meta, html, md, _g = run(case)
            art = article(meta, html)
            self.assertIsNotNone(art)
            lost = util.missing_words(art, md, allow=set(meta.get("allow", {})))
            self.assertEqual([], lost[:40], "%d words lost" % len(lost))

        def chrome(self, case=case):
            meta, _html, md, _g = run(case)
            # (an empty link "[](" is not the image "![](" of a picture without alt text)
            self.assertEqual([], [s for s in meta.get("absent", [])
                                  if re.search(("(?<!!)" if s.startswith("[") else "") + re.escape(s), md)])
            self.assertEqual([], [s for s in meta.get("present", []) if s not in md])

        def universal(self, case=case):
            _meta, _html, md, _g = run(case)
            self.assertEqual([], util.universal_problems(md)[:20])

        def golden(self, case=case):
            _meta, _html, md, gold = run(case)
            self.assertIsNotNone(gold, "no golden .md")
            self.assertEqual(md, gold)

        setattr(cls, "test_selector_" + safe, util.xfail(AREA, case, "selector", selector))
        setattr(cls, "test_words_" + safe, util.xfail(AREA, case, "words", words))
        setattr(cls, "test_chrome_" + safe, util.xfail(AREA, case, "chrome", chrome))
        setattr(cls, "test_universal_" + safe, universal)
        setattr(cls, "test_golden_" + safe, golden)
