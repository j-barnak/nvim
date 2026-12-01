"""Books oracle: every book of the :Docs Books menu (the frozen web books
and the chapter books under Resources/docs/books/<shelf>/<book>), plus the
book-like entries MaskRay Linker and the Typeclassopedia.
Ground truth per book: its table of contents as captured from the book's
own site/repo when it was frozen (index.tsv titles / the numbered chapter
files: each upstream ToC entry), and its key terms: every h2/h3 heading of
every chapter as the upstream page has it (the frozen page's headings;
pages are byte-checked against upstream by the walker, so the terms are the
upstream's). There is no other machine-readable list for these books.
  chapter  first :DocsFile <book> row (file) + its title found by
           :DocsGrep <book> (need=mention: a page/heading shows it)
  term     found by :DocsGrep <book> (need=def: the heading; member)
Default: lkmpg; VARIANTS: every other book (PROJECT book-<key>).
"""
import collections
import glob
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

WC = os.path.join(R.FROZEN, ".webcache")
EXTRA = ["maskray-linker", "typeclassopedia"]


def _books():
    keys = []
    sj = os.path.join(R.OC.WORK, "books-keys.json")
    try:
        keys = json.load(open(sj))
    except Exception:
        out, _e = R.OC.nvim_lua('local _, b = require("config.docs")._search_providers(); local k = {}; '
                                'for _, w in ipairs(b) do k[#k + 1] = w.key end; io.stdout:write(vim.json.encode(k))')
        keys = json.loads(out[out.index("["):]) if "[" in out else []
        json.dump(keys, open(sj, "w"))
    keys = [k for k in keys if os.path.isfile(os.path.join(R.FROZEN, k, "index.tsv"))]
    for d in sorted(glob.glob(os.path.join(R.FROZEN, "books", "*", "*"))):
        keys.append(os.path.basename(d))
    return list(dict.fromkeys(keys + EXTRA))


def _page_file(url):
    for u in (url, url.split("#")[0]):
        f = os.path.join(WC, hashlib.sha256(u.encode()).hexdigest() + ".txt")
        if os.path.isfile(f):
            return f
    return None


def _headings(path):
    out, fence = [], False
    for n, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            continue
        m = None if fence else re.match(r"^(##|###)\s+(.+?)\s*#*\s*$", line)
        if m:
            t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(2))
            t = re.sub(r"[`*_]{1,2}", "", t).strip()
            if 3 <= len(t) <= 90:
                out.append((t, n))
    return out


def make_extract(key):
    def extract(tree):
        rows, seen = [], set()
        d = os.path.join(R.FROZEN, key)
        chapters = []   # (title, file)
        if os.path.isfile(os.path.join(d, "index.tsv")):
            for line in open(os.path.join(d, "index.tsv"), encoding="utf-8"):
                f = line.rstrip("\n").split("\t")
                if len(f) < 2 or not f[-1].startswith("http"):
                    continue
                title = f[-2].split(" / ")[-1].strip()
                title = re.sub(r"^\s+", "", title)
                chapters.append((title, _page_file(f[-1]), f[-1]))
        else:
            g = glob.glob(os.path.join(R.FROZEN, "books", "*", key))
            if g:
                for p in sorted(glob.glob(os.path.join(g[0], "*.md"))):
                    t = re.sub(r"^\d+\s+", "", os.path.basename(p)[:-3])
                    chapters.append((t, p, os.path.relpath(p, R.FROZEN)))
        terms = collections.Counter()
        for title, pf, src in chapters:
            if title and title not in seen:
                seen.add(title)
                rows.append({"name": title, "kind": "chapter", "where": src, "cls": "documented",
                             "need": "mention", "file": title, "evidence": "book ToC"})
            if pf:
                for t, n in _headings(pf):
                    terms[t] += 1
                    if ("t", t) in seen or t in seen:
                        continue
                    seen.add(("t", t))
                    rows.append({"name": t, "kind": "term", "where": "%s:%d" % (os.path.basename(pf), n),
                                 "cls": "documented", "need": "def", "member": True, "evidence": title})
        # a heading used by many chapters ("Introduction", "Summary") is not
        # a key term anybody searches for
        return [r for r in rows if r["kind"] != "term" or terms[r["name"]] <= 2]
    return extract


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


PROJECT = "book-lkmpg"
SCOPE = "lkmpg"
extract = make_extract("lkmpg")


def version():
    return "frozen book (Resources/docs)"


def tree():
    return R.FROZEN


def VARIANTS():
    return [R.variant("book-" + k, k, "frozen book (Resources/docs)", R.FROZEN, make_extract(k), classify, expected_page)
            for k in _books() if k != "lkmpg"]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["books"] + sys.argv[1:]))
