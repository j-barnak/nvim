#!/usr/bin/env python3
"""Online parity of the :Docs library: every page an upstream site publishes
must exist in :Docs, with complete, matching content.

    python3 docs_parity.py [TARGET ...] [--all] [--re] [--jobs N]
                           [--max-age DAYS] [--no-fetch] [--report-only]

A TARGET is a frozen set (pwntools-docs), a built site version
(site:python/3.13) or a site provider (site:linux = every version on disk).
--re is the reverse-engineering group, --all every target this file knows.

What is checked, per target
---------------------------
1. Inventory. The upstream list of pages, from the most authoritative source
   the generator publishes: Sphinx objects.inv (every page URI), MkDocs
   search/search_index.json, sitemap.xml, a GitHub docs tree, or a crawl of
   the site under the set's URL prefix (doxygen, quarto, jekyll, hand-made
   sites). A set that is a curated selection of articles from many sites has
   no upstream inventory: its own page list is the inventory and only content
   parity applies ("curated").
2. Pages. Missing (upstream lists it, :Docs has no page), extra (a :Docs page
   upstream no longer lists: stale), duplicates (two :Docs rows for one page).
3. Content, for EVERY page: the article is cut out of the upstream HTML with
   the recipe's selector by BeautifulSoup directly (not through webextract,
   so a converter loss cannot hide itself), minus provable chrome only
   (script/style/buttons, headerlink pilcrows, line-number gutters, the
   recipe's explicit drop= selectors). Compared with our markdown (as plain
   text):
     coverage   upstream words found in our page in order (difflib matching
                blocks over casefolded \\w+ tokens, gaps re-matched locally);
                the longest unmatched runs are the evidence
     headings   every upstream h1-h6 is present (as a heading, else flagged)
     code       every upstream <pre> is in a fence byte-exact ("exact"),
                equal up to trailing blanks/indent ("ws"), only inline ("inline")
                or "missing"
     tables     upstream data tables (>= 2x2) vs our tables
     anchors    every upstream dt[id] (API signatures) is an anchor of ours
     images     upstream <img> vs our ![...] (by file name)
     stale      the upstream HTML changed since the copy our page was built from
4. Versions: site targets are per version (site:python/3.11 ... master).

Fetching goes through docsbuild.fetch_ex (the shared cache in
~/.cache/nvim/docs-html, conditional requests, its per-host throttle, generic
User-Agent, Retry-After honoured). A cached copy checked within --max-age days
(default 3) is used without a request. lwn.net is never requested.

Output: <scratch>/parity/<target>.json and <scratch>/reports/PARITY.md, where
<scratch> is $DOCS_PARITY_DIR (default: the session scratchpad). Per-page
results are memoised in <scratch>/parity/.memo/<target>.jsonl keyed by the
hashes of the upstream HTML and our page, so a re-run only redoes what
changed (resumable: an interrupted run keeps every finished page).
"""

import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import argparse
import collections
import concurrent.futures as cf
import difflib
import hashlib
import html as htmlmod
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as DB  # noqa: E402

SCRATCH = os.environ.get("DOCS_PARITY_DIR") or \
    "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad"
OUT = os.path.join(SCRATCH, "parity")
REPORT = os.path.join(SCRATCH, "reports", "PARITY.md")
NEVER_HOSTS = ("lwn.net",)
DELAY = 1.0          # seconds between requests to one host

# ── per-target specs ────────────────────────────────────────────────────────
# inventory: list of ("objects.inv", url) | ("mkdocs", url) | ("sitemap", url,
# prefix) | ("crawl", start, prefix[, max]) | ("curated",) | ("list", [urls]).
# base: how an inventory URI maps to an absolute URL. selector overrides the
# recipe's (for site targets). allow: {url-or-key: reason} for pages that are
# not documents (redirects, search, genindex).
SPECS = {
    "pwntools-docs": dict(inventory=[("objects.inv", "https://docs.pwntools.com/en/stable/")]),
    "angr-docs": dict(inventory=[("objects.inv", "https://docs.angr.io/en/latest/")]),
    "lief-docs": dict(inventory=[("objects.inv", "https://lief.re/doc/latest/")]),
    "drgn-docs": dict(inventory=[("objects.inv", "https://drgn.readthedocs.io/en/latest/")]),
    "qbdi-docs": dict(inventory=[("objects.inv", "https://qbdi.readthedocs.io/en/stable/")]),
    # the Diffing Portal publishes one objects.inv for qbindiff, quokka, ...
    "qbindiff-docs": dict(inventory=[("objects.inv", "https://diffing.quarkslab.com/",
                                      "https://diffing.quarkslab.com/qbindiff/")]),
    "qiling-docs": dict(inventory=[("mkdocs", "https://docs.qiling.io/en/latest/")]),
    # docs.binary.ninja serves two generations at once: the search index of
    # the current build and a sitemap + nav that still list older pages (all
    # answer 200); every page either lists is upstream
    "binja-user-docs": dict(inventory=[("mkdocs", "https://docs.binary.ninja/", "https://docs.binary.ninja/", "https://docs.binary.ninja/dev/"),
                                       ("sitemap", "https://docs.binary.ninja/sitemap.xml", "https://docs.binary.ninja/", "https://docs.binary.ninja/dev/")]),
    "binja-dev-docs": dict(inventory=[("mkdocs", "https://docs.binary.ninja/", "https://docs.binary.ninja/dev/"),
                                      ("sitemap", "https://docs.binary.ninja/sitemap.xml", "https://docs.binary.ninja/dev/")]),
    "rizin-book": dict(inventory=[("sitemap", "https://book.rizin.re/sitemap.xml", "https://book.rizin.re/")]),
    "frida-docs": dict(inventory=[("crawl", "https://frida.re/docs/home/", "https://frida.re/docs/", 400)]),
    "capstone-docs": dict(inventory=[("curated",)]),
    "triton-docs": dict(inventory=[("doxygen", "https://triton-library.github.io/documentation/doxygen/")]),
    "dynamorio-docs": dict(inventory=[("doxygen", "https://dynamorio.org/")]),
    "miasm-docs": dict(inventory=[("curated",)]),
    "unicorn-articles": dict(inventory=[("curated",)]),
}

TEXINFO = {
    "glibc": "https://sourceware.org/glibc/manual/latest/html_node/",
    "gnu-ld": "https://sourceware.org/binutils/docs/ld/",
    "gnu-as": "https://sourceware.org/binutils/docs/as/",
    "gnu-binutils": "https://sourceware.org/binutils/docs/binutils/",
    "gnu-gprof": "https://sourceware.org/binutils/docs/gprof/",
    "gcc-manual": "https://gcc.gnu.org/onlinedocs/gcc-16.2.0/gcc/",
    "gcc-cpp": "https://gcc.gnu.org/onlinedocs/gcc-16.2.0/cpp/",
    "gcc-internals": "https://gcc.gnu.org/onlinedocs/gcc-16.2.0/gccint/",
}
for _n, _b in TEXINFO.items():
    # texinfo's index.html carries the whole Table of Contents
    SPECS[_n] = dict(inventory=[("hop", [_b + "index.html"], _b, r"\.html$")])

SPECS.update({
    "abs": dict(inventory=[("crawl", "https://tldp.org/LDP/abs/html/index.html", "https://tldp.org/LDP/abs/html/", 1500)]),
    "bochs-docs": dict(inventory=[("crawl", "https://bochs.sourceforge.io/doc/docbook/index.html",
                                   "https://bochs.sourceforge.io/doc/docbook/", 800)]),
    "nasm-docs": dict(inventory=[("hop", ["https://www.nasm.us/docs/3.02/"], "https://www.nasm.us/docs/3.02/", r"\.html$")]),
    "x86-insns": dict(inventory=[("hop", ["https://www.felixcloutier.com/x86/"], "https://www.felixcloutier.com/x86/")]),
    "kernel-internals": dict(inventory=[("mkdocs", "https://kernel-internals.org/")]),
    "perf-wiki": dict(inventory=[("mkdocs", "https://perfwiki.github.io/main/")]),
    "styx-docs": dict(inventory=[("objects.inv", "https://docs.styx-emulator.org/")]),
    "kafl-docs": dict(inventory=[("objects.inv", "https://intellabs.github.io/kAFL/")]),
    "kernel-labs": dict(inventory=[("objects.inv", "https://linux-kernel-labs.github.io/refs/heads/master/")]),
    "llvm-tutorial": dict(inventory=[("objects.inv", "https://llvm.org/docs/", "https://llvm.org/docs/tutorial/")]),
    "mathematics-in-lean": dict(inventory=[("objects.inv", "https://leanprover-community.github.io/mathematics_in_lean/")]),
    "podman": dict(inventory=[("objects.inv", "https://docs.podman.io/en/latest/"),
                              ("objects.inv", "https://podman-py.readthedocs.io/en/latest/")]),
    "qemu-qmp": dict(inventory=[("objects.inv", "https://qemu.readthedocs.io/projects/python-qemu-qmp/en/latest/")]),
    "uefi-specs": dict(inventory=[("objects.inv", "https://uefi.org/specs/UEFI/2.11/"),
                                  ("objects.inv", "https://uefi.org/specs/PI/1.10/"),
                                  ("objects.inv", "https://uefi.org/specs/ACPI/6.6/")]),
    # the set is the three collections a developer uses, not all 100+
    "ansible-modules": dict(inventory=[("objects.inv", "https://docs.ansible.com/projects/ansible/latest/", [
        "https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/",
        "https://docs.ansible.com/projects/ansible/latest/collections/ansible/posix/",
        "https://docs.ansible.com/projects/ansible/latest/collections/community/general/"])]),
    # the set is the reference a developer looks up: CLI, Compose file, networking
    "docker": dict(inventory=[("sitemap", "https://docs.docker.com/sitemap.xml", [
        "https://docs.docker.com/reference/cli/", "https://docs.docker.com/reference/compose-file/",
        "https://docs.docker.com/engine/network/"])]),
    # the set is the C interface and the SQL language
    "sqlite-docs": dict(inventory=[("hop", ["https://sqlite.org/c3ref/funclist.html", "https://sqlite.org/c3ref/objlist.html",
                                            "https://sqlite.org/c3ref/constlist.html", "https://sqlite.org/lang.html"],
                                    ["https://sqlite.org/c3ref/", "https://sqlite.org/lang_"], r"\.html$")]),
    "systemd": dict(inventory=[("hop", ["https://www.freedesktop.org/software/systemd/man/latest/index.html"],
                                "https://www.freedesktop.org/software/systemd/man/latest/", r"\.html$")]),
    "sfml-docs": dict(inventory=[("doxygen", "https://www.sfml-dev.org/documentation/3.1.0/")]),
    "z3py-api": dict(inventory=[("hop", ["https://z3prover.github.io/api/html/namespacez3py.html"],
                                 ["https://z3prover.github.io/api/html/classz3py_1_1",
                                  "https://z3prover.github.io/api/html/namespacez3py.html"], r"\.html$")]),
    "sel4-docs": dict(inventory=[("sitemap", "https://docs.sel4.systems/sitemap.xml", "https://docs.sel4.systems/")]),
    "gem5": dict(inventory=[("hop", ["https://www.gem5.org/documentation/"],
                             ["https://www.gem5.org/documentation/general_docs/",
                              "https://www.gem5.org/documentation/learning_gem5/"], None, 2)]),
    "javascript-info": dict(inventory=[("hop", ["https://javascript.info/"], "https://javascript.info/")]),
    "learncpp": dict(inventory=[("sitemap", "https://www.learncpp.com/sitemap.xml", "https://www.learncpp.com/cpp-tutorial/")]),
    "testing-handbook": dict(inventory=[("sitemap", "https://appsec.guide/sitemap.xml", "https://appsec.guide/docs/")]),
    "fuzzingbook": dict(inventory=[("hop", ["https://www.fuzzingbook.org/html/00_Table_of_Contents.html"],
                                    "https://www.fuzzingbook.org/html/", r"\.html$")]),
    "valgrind-manual": dict(inventory=[("hop", ["https://valgrind.org/docs/manual/manual.html"],
                                        "https://valgrind.org/docs/manual/", r"\.html$")]),
    # mdBook >= 0.4.41 keeps the sidebar in toc.js; toc.html is its no-script copy
    "rust-books": dict(inventory=[("hop", ["https://doc.rust-lang.org/book/toc.html", "https://doc.rust-lang.org/nomicon/toc.html",
                                           "https://doc.rust-lang.org/cargo/toc.html", "https://rust-lang.github.io/async-book/toc.html"],
                                   ["https://doc.rust-lang.org/book/", "https://doc.rust-lang.org/nomicon/",
                                    "https://doc.rust-lang.org/cargo/", "https://rust-lang.github.io/async-book/"],
                                   r"(\.html|/)$")]),
    "rust-std": dict(inventory=[("hop", ["https://doc.rust-lang.org/std/all.html"], "https://doc.rust-lang.org/std/", r"\.html$")]),
    "dioxus-guide": dict(inventory=[("hop", ["https://dioxuslabs.com/learn/0.7/"], "https://dioxuslabs.com/learn/0.7/")]),
    "serde-guide": dict(inventory=[("hop", ["https://serde.rs/"], "https://serde.rs/", r"(\.html|/)$")]),
    "lazyfoo-sdl3": dict(inventory=[("hop", ["https://lazyfoo.net/tutorials/SDL3/index.php"], "https://lazyfoo.net/tutorials/SDL3/")]),
    "algorithmica-hpc": dict(inventory=[("hop", ["https://en.algorithmica.org/hpc/"], "https://en.algorithmica.org/hpc/")]),
    "software-foundations-lf": dict(inventory=[("hop", ["https://softwarefoundations.cis.upenn.edu/lf-current/toc.html"],
                                                "https://softwarefoundations.cis.upenn.edu/lf-current/", r"\.html$")]),
    "studyplan-dsa": dict(inventory=[("hop", ["https://www.studyplan.dev/dsa"], "https://www.studyplan.dev/dsa/")]),
    "studyplan-pro-cpp": dict(inventory=[("hop", ["https://www.studyplan.dev/pro-cpp"], "https://www.studyplan.dev/pro-cpp/")]),
    "learnopengl": dict(inventory=[("hop", ["https://learnopengl.com/"], "https://learnopengl.com/")]),
    "browser-engineering": dict(inventory=[("hop", ["https://browser.engineering/"], "https://browser.engineering/", r"\.html$")]),
    "cryptopals": dict(inventory=[("hop", ["https://cryptopals.com/"], "https://cryptopals.com/sets/", None, 2)]),
    "hpbn": dict(inventory=[("hop", ["https://hpbn.co/"], "https://hpbn.co/")]),
    "herd7": dict(inventory=[("hop", ["http://diy.inria.fr/doc/index.html"], "http://diy.inria.fr/doc/", r"\.html$")]),
    "osdev": dict(inventory=[("mediawiki", "https://wiki.osdev.org/api.php")]),
    # built from the pinned cppreference-doc html-book archive (v20250209)
    "cppreference": dict(local=(os.path.expanduser("~/.cache/nvim/docs-html/cppreference/reference/en"),
                                "https://en.cppreference.com/w/"),
                         selector=["div#mw-content-text"],
                         inventory=[("archive",)]),
})

RE_GROUP = ["pwntools-docs", "lief-docs", "angr-docs", "drgn-docs", "frida-docs", "capstone-docs",
            "unicorn-articles", "qbdi-docs", "triton-docs", "miasm-docs", "qiling-docs",
            "rizin-book", "binja-dev-docs", "binja-user-docs", "dynamorio-docs", "qbindiff-docs"]

# Chrome every generator puts inside the article; removing it is provably not
# article text (ruling 14).
CHROME = ["script", "style", "noscript", "template", "button", "a.headerlink",
          ".headerlink", "td.linenos", "span.linenos", "div.linenodiv", ".copybtn",
          "div.related", "div.sphinxsidebar", "a.md-content__button", ".md-source-file",
          "span.lineno", "span.ln", "nav.md-tags", ".rst-footer-buttons", "div[role=navigation]",
          "div.headerlink", "a.anchor-link", "a.anchorjs-link", "a.hash-link", "span.mw-editsection",
          "nav[aria-label=breadcrumb]", "nav[aria-label=breadcrumbs]", "ol.breadcrumb",
          "ul.wy-breadcrumbs", "div.md-source-file",
          # line-number gutters (rouge, hljs plugins) and code-block labels
          "td.gutter", "pre.lineno", "td.rouge-gutter", "small.shcb-language",
          "span.code-block-pro-copy-button", "td.hljs-ln-numbers", "div.line-numbers-rows",
          "span.line-numbers-rows",
          # texinfo's Next/Previous/Up panel
          "div.nav-panel", "div.header:has(a[accesskey])", "div.nav-panel + hr",
          # a page's own in-article table of contents (ruling 5)
          "nav.contents", "div.contents.local", "div.topic.contents", "aside.topic.contents",
          "nav#TableOfContents", "nav.table-of-contents", "div.toc-container", "nav#toc",
          # DocBook's Prev/Home/Next tables
          "div.navheader", "div.navfooter", "div.NAVHEADER", "div.NAVFOOTER",
          # LWN's index-entry table and subscription box inside the article
          "table.IndexEntries", "blockquote.ad",
          # "edit this page" links; draw.io diagrams (a figure: its encoded
          # model is not text)
          "div.improve", "a.edit-page", "a.md-content__button", "div.mxgraph",
          # prev/next pagers
          "div.section-nav", "nav.md-footer__inner", "div.rst-footer-buttons", "nav.pagination-nav",
          # MediaWiki: navboxes, the generated TOC, category links, hatnote chrome
          "div.navbox", "div#toc", "div.toc", "div#catlinks", "div.printfooter", "table.navbox",
          "div.mw-jump-link", "a.mw-jump-link", "div.sister-wikipedia",
          # cppreference: the collapsible section navbar
          "div.t-navbar", "div.t-example-live-link",
          # VuePress line-number gutter
          "div.line-numbers-wrapper",
          # kernel.org (alabaster): the translations switcher
          "div.language-selection"]


def log(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


# ── text normalisation ──────────────────────────────────────────────────────

_TOK = re.compile(r"\w+", re.U)


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    out = []
    for t in _TOK.findall(text):
        t = t.strip("_")
        if t:
            out.append(t)
    return out


_ESC = re.compile(r"\\([!-/:-@\[-`{-~])")


def _prose_plain(t):
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"!\[([^\]]*)\]\((?:[^()\s]|\([^)]*\))*(?:\s+\"[^\"]*\")?\)", r" \1 ", t)
    t = re.sub(r"\]\((?:[^()\s]|\([^)]*\))*(?:\s+\"[^\"]*\")?\)", "] ", t)
    t = re.sub(r"<(https?://[^>\s]+)>", r" \1 ", t)
    t = re.sub(r"(?m)^\s*\[[^\]]+\]:\s+\S+.*$", " ", t)
    t = re.sub(r"</?(?:a|br|span|div|sup|sub|kbd|details|summary|img|p|table|tr|td|th|thead|tbody|"
               r"em|strong|code|pre|b|i|u|s|del|ins|mark|small|dl|dt|dd|ul|ol|li|hr|figure|"
               r"figcaption|video|audio|source|iframe|abbr|cite|q|var|samp|tt|font|center|"
               r"section|article|nav|aside|header|footer|caption|col|colgroup|picture|wbr)\b"
               r"(?:\s+[-\w:]+=(?:\"[^\"]*\"|'[^']*'|[^\s>]+))*\s*/?>", " ", t, flags=re.I)
    t = _ESC.sub(r"\1", t)
    return htmlmod.unescape(t)


def md_plain(md):
    """What a reader sees in a markdown page, as plain text: fenced code and
    code spans verbatim, link destinations, raw tags and escapes removed."""
    out = []
    lines = md.split("\n")
    i = 0
    prose = []

    def flush():
        if prose:
            txt = "\n".join(prose)
            parts = re.split(r"(`+)(.+?)\1", txt, flags=re.S)
            # parts: text, ticks, code, text, ticks, code, ...
            for k, part in enumerate(parts):
                if k % 3 == 0:
                    out.append(_prose_plain(part))
                elif k % 3 == 2:
                    out.append(" " + part + " ")
            del prose[:]
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if m:
            flush()
            fence = m.group(2)
            close = re.compile(r"^(?:\s*>)*\s*" + re.escape(fence[0]) + "{%d,}\\s*$" % len(fence))
            j = i + 1
            while j < len(lines) and not close.match(lines[j]):
                out.append(re.sub(r"^(?:\s*> ?)*", "", lines[j]))
                j += 1
            i = j + 1
            continue
        prose.append(lines[i])
        i += 1
    flush()
    return "\n".join(out)


_FENCE = re.compile(r"^((?:\s*>)*\s*)(`{3,}|~{3,})(.*)$")


def md_blocks(md):
    """Fenced code blocks of a markdown page -> [text] (prefix of quotes and
    list indentation removed)."""
    out = []
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        pre, fence = m.group(1), m.group(2)
        quotes = pre.count(">")
        # indentation after the last quote marker (list nesting)
        ind = len(pre.rsplit(">", 1)[-1]) - (1 if quotes else 0)
        ind = max(ind, 0)
        close = re.compile(r"^\s*" + re.escape(fence[0]) + "{%d,}\\s*$" % len(fence))
        body = []
        j = i + 1
        while j < len(lines):
            raw = lines[j]
            for _ in range(quotes):
                raw = re.sub(r"^\s*> ?", "", raw, count=1)
            if close.match(raw):
                break
            k = 0
            while k < ind and k < len(raw) and raw[k] == " ":
                k += 1
            body.append(raw[k:])
            j += 1
        out.append("\n".join(body))
        i = j + 1
    return out


def md_headings(md):
    out = []
    infence = False
    for ln in md.split("\n"):
        if _FENCE.match(ln):
            infence = not infence
            continue
        if infence:
            continue
        m = re.match(r"^(?:>\s*)*(#{1,6})\s+(.*)$", ln)
        if m:
            out.append(tokens(md_plain(m.group(2))))
    return out


def md_tables(md):
    return len(re.findall(r"(?m)^\s*(?:>\s*)*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$", md)) + \
        len(re.findall(r"<table\b", md))


def md_images(md):
    return re.findall(r"!\[[^\]]*\]\(<?([^)\s>]+)", md)


# ── upstream article extraction ─────────────────────────────────────────────

def soup_of(html):
    from bs4 import BeautifulSoup
    return BeautifulSoup(html, "lxml")


def article(html, selectors, url, drops=()):
    """The article element of an upstream page (first selector that matches
    something non-empty), chrome removed; None when nothing matches."""
    soup = soup_of(html)
    el = None
    for sel in selectors:
        if not sel:
            el = soup.body
        else:
            try:
                el = soup.select_one(sel)
            except Exception:
                el = None
        if el is not None and el.get_text(strip=True):
            break
        el = None
    if el is None:
        return None
    for sel in CHROME + list(drops):
        try:
            for x in el.select(sel):
                x.decompose()
        except Exception:
            pass
    # a hand-written table of contents: a "Contents" heading over a list of
    # links to the page's own anchors (ruling 5)
    for h in el.find_all(re.compile(r"^h[1-6]$")):
        if re.fullmatch(r"\s*(table of )?contents\s*:?\s*", h.get_text(" "), re.I):
            nx = h.find_next_sibling()
            if nx is not None and nx.name in ("ul", "ol") and nx.find("a") is not None and all(
                    (a.get("href") or "").startswith("#") for a in nx.find_all("a")):
                nx.decompose()
                h.decompose()
    # Inline SVG is a picture (a screenshot drawn as <text>, a diagram): it
    # is counted as a figure, its glyphs are not article words.
    n = 0
    for sv in el.find_all("svg"):
        try:
            w = float(re.sub(r"[^\d.]", "", sv.get("width", "") or "0") or 0)
        except ValueError:
            w = 0
        if sv.find_parent("svg") is None and (sv.find("text") is not None or w > 64):
            n += 1
        sv.decompose()
    el["data-parity-svg"] = str(n)
    return el


BLOCK = {"p", "div", "section", "article", "li", "ul", "ol", "dl", "dt", "dd", "pre", "table",
         "tr", "td", "th", "thead", "tbody", "h1", "h2", "h3", "h4", "h5", "h6", "br", "hr",
         "blockquote", "figure", "figcaption", "caption", "details", "summary", "main", "header",
         "footer", "aside", "nav", "img", "math", "center", "form", "fieldset", "legend", "option"}


def el_text(el):
    """Visible text with whitespace only where a block boundary is (an inline
    <span> inside a word -- highlighted code -- does not split the word)."""
    import copy
    el = copy.copy(el)
    for t in el.find_all(True):
        if t.name in BLOCK:
            t.insert_before(" ")
            t.insert_after(" ")
    return el.get_text("")


def pre_blocks(el):
    out = []
    for p in el.find_all("pre"):
        if p.find_parent("pre") is not None:
            continue
        t = p.get_text()
        if t.endswith("\n"):
            t = t[:-1]
        if t.strip():
            out.append(t)
    return out


def headings(el):
    out = []
    for h in el.find_all(re.compile(r"^h[1-6]$")):
        tk = tokens(h.get_text(""))
        if tk:
            out.append((h.name, tk, " ".join(h.get_text("").split())[:120]))
    return out


def data_tables(el):
    n = 0
    for t in el.find_all("table"):
        if t.find_parent("pre") is not None or t.find_parent("table") is not None:
            continue
        cls = " ".join(t.get("class") or [])
        if "highlighttable" in cls or "linenos" in cls:
            continue
        rows = t.find_all("tr")
        if len(rows) < 2:
            continue
        if max(len(r.find_all(["td", "th"], recursive=False)) for r in rows) < 2:
            continue
        n += 1
    return n


def images(el):
    out = []
    for im in el.find_all("img"):
        src = im.get("src") or im.get("data-src") or ""
        if not src or src.startswith("data:"):
            continue
        out.append(src)
    return out


def sig_ids(el):
    return [dt.get("id") for dt in el.find_all("dt") if dt.get("id")]


# ── comparison ──────────────────────────────────────────────────────────────

def in_order(up, ours):
    """Upstream tokens matched in order -> (matched count, unmatched runs)."""
    if not up:
        return 0, []
    sm = difflib.SequenceMatcher(None, up, ours, autojunk=len(ours) > 2000)
    blocks = sm.get_matching_blocks()
    matched = [False] * len(up)
    pi = pj = 0
    for a, b, size in blocks:
        # gap up[pi:a] vs ours[pj:b]: re-match locally without junk heuristics
        if a > pi and b > pj and (a - pi) * (b - pj) < 4_000_000:
            sub = difflib.SequenceMatcher(None, up[pi:a], ours[pj:b], autojunk=False)
            for a2, _b2, s2 in sub.get_matching_blocks():
                for k in range(a2, a2 + s2):
                    matched[pi + k] = True
        for k in range(a, a + size):
            matched[k] = True
        pi, pj = a + size, b + size
    runs, i = [], 0
    while i < len(up):
        if matched[i]:
            i += 1
            continue
        j = i
        while j < len(up) and not matched[j]:
            j += 1
        runs.append((i, j))
        i = j
    return sum(matched), runs


def norm_ws(s):
    return "\n".join(l.rstrip() for l in s.replace("\xa0", " ").strip("\n").split("\n"))


def dedent(s):
    lines = s.split("\n")
    ind = min((len(l) - len(l.lstrip(" ")) for l in lines if l.strip()), default=0)
    return "\n".join(l[ind:] for l in lines)


def compare(up_html, md, selectors, url, drops=(), anc_ids=None, inv_names=()):
    el = article(up_html, selectors, url, drops)
    if el is None:
        return dict(error="selector matched nothing upstream: %s" % " || ".join(selectors))
    up_text = el_text(el)
    up_tok = tokens(up_text)
    plain = md_plain(md)
    our_tok = tokens(plain)
    matched, runs = in_order(up_tok, our_tok)
    cov = matched / len(up_tok) if up_tok else 1.0
    bag_up = collections.Counter(up_tok)
    bag_our = collections.Counter(our_tok)
    bag = sum(min(c, bag_our[w]) for w, c in bag_up.items()) / len(up_tok) if up_tok else 1.0
    runs.sort(key=lambda r: r[0] - r[1])
    lost = [" ".join(up_tok[a:b])[:300] for a, b in runs[:12] if b - a >= 3]
    lost_words = sum(b - a for a, b in runs)
    res = dict(words=len(up_tok), our_words=len(our_tok), coverage=round(cov, 5),
               bag=round(bag, 5), lost_words=lost_words, lost=lost)
    # headings
    our_heads = md_headings(md)
    our_head_set = {" ".join(h) for h in our_heads}
    joined = " " + " ".join(our_tok) + " "
    hmiss, hdemoted = [], []
    for name, tk, txt in headings(el):
        s = " ".join(tk)
        if s in our_head_set or any(s in h for h in our_head_set):
            continue
        if (" " + s + " ") in joined:
            hdemoted.append(txt)
        else:
            hmiss.append(txt)
    res["headings"] = len(headings(el))
    res["headings_missing"] = hmiss
    res["headings_not_heading"] = hdemoted
    # code
    ups = pre_blocks(el)
    ours = md_blocks(md)
    exact = set(ours)
    wsset = {norm_ws(b) for b in ours}
    wsset2 = {norm_ws(dedent(b)) for b in ours}
    ourcode_tok = " " + " ".join(tokens("\n".join(ours))) + " "
    code = collections.Counter()
    code_bad = []
    for b in ups:
        if b in exact:
            code["exact"] += 1
        elif norm_ws(b) in wsset or norm_ws(dedent(b)) in wsset2:
            code["ws"] += 1
        elif norm_ws(b) and norm_ws(b) in plain.replace("\xa0", " "):
            code["inline"] += 1
        elif any(norm_ws(b) in x for x in wsset):
            code["merged"] += 1     # inside a larger fence
        else:
            tk = " ".join(tokens(b))
            if tk and (" " + tk + " ") in ourcode_tok:
                code["changed"] += 1
                code_bad.append(("changed", b[:160]))
            elif tk and (" " + tk + " ") in joined:
                code["unfenced"] += 1
                code_bad.append(("unfenced", b[:160]))
            elif not tk:
                code["exact"] += 1  # punctuation-only block
            else:
                code["missing"] += 1
                code_bad.append(("missing", b[:160]))
    res["code"] = dict(code)
    res["code_total"] = len(ups)
    res["code_bad"] = code_bad[:10]
    # tables / images
    res["tables_up"] = data_tables(el)
    res["tables_our"] = md_tables(md)
    up_imgs = images(el)
    our_imgs = md_images(md)
    our_base = {urllib.parse.unquote(os.path.basename(urllib.parse.urlsplit(u).path)) for u in our_imgs}
    miss_img = [u for u in up_imgs
                if urllib.parse.unquote(os.path.basename(urllib.parse.urlsplit(u).path)) not in our_base]
    res["images_up"] = len(up_imgs)
    res["svg_up"] = int(el.get("data-parity-svg", "0"))
    res["images_missing"] = miss_img[:20]
    # API anchors
    ids = sig_ids(el)
    if anc_ids is not None:
        res["sigs"] = len(ids)
        res["sigs_missing"] = [i for i in ids if i not in anc_ids][:40]
        res["sigs_missing_n"] = len([i for i in ids if i not in anc_ids])
    if inv_names:
        miss = []
        for n in inv_names:
            short = re.split(r"[.:]", n)[-1]
            tk = tokens(short)
            if tk and not all(t in bag_our for t in tk):
                miss.append(n)
        res["inv_names"] = len(inv_names)
        res["inv_missing"] = miss[:40]
    return res


# ── inventories ─────────────────────────────────────────────────────────────

def ukey(u):
    """Comparable form of a page URL."""
    s = urllib.parse.urlsplit(u.split("#", 1)[0])
    path = urllib.parse.unquote(s.path)
    path = re.sub(r"/index\.html?$", "/", path)
    path = path.rstrip("/")
    return s.netloc.lower() + path


def fetch(url, max_age):
    host = urllib.parse.urlsplit(url).netloc
    if any(host == h or host.endswith("." + h) for h in NEVER_HOSTS):
        f = DB.fetch_ex(url, refresh=False)
        return f
    f = DB.fetch_ex(url, refresh=True, delay=DELAY, fresh=max_age)
    return f


def inv_objects(base, max_age, prefix=None):
    f = fetch(urllib.parse.urljoin(base, "objects.inv"), max_age)
    if not f.ok or not f.data:
        raise RuntimeError("objects.inv: %s" % (f.error or f.status))
    inv = DB.read_inventory(f.data)
    pages = collections.OrderedDict()
    names = collections.defaultdict(list)
    for name, kind, uri, disp in inv:
        page = uri.split("#")[0]
        if not page:
            continue
        if page.endswith("/"):
            page += "index.html"
        u = urllib.parse.urljoin(base, page)
        if prefix and not any(u.startswith(px) for px in ([prefix] if isinstance(prefix, str) else prefix)):
            continue
        if kind == "std:doc":
            pages[u] = disp
        elif u not in pages and (page.endswith(".html") or "." not in os.path.basename(page)):
            pages.setdefault(u, "")
        if kind.startswith(("py:", "c:", "cpp:", "js:")) and kind not in ("py:module",):
            names[ukey(u)].append(name)
    for skip in ("genindex.html", "search.html", "py-modindex.html", "modindex.html"):
        pages.pop(urllib.parse.urljoin(base, skip), None)
    pages = collections.OrderedDict((u, t) for u, t in pages.items()
                                    if "/_modules/" not in u and "/genindex-" not in u)
    return pages, names


def inv_mkdocs(base, max_age, prefix=None, exclude=None):
    f = fetch(urllib.parse.urljoin(base, "search/search_index.json"), max_age)
    if not f.ok or not f.data:
        raise RuntimeError("search_index.json: %s" % (f.error or f.status))
    d = json.loads(f.data.decode("utf-8"))
    pages = collections.OrderedDict()
    for doc in d.get("docs", []):
        loc = doc.get("location", "")
        if "#" in loc:
            continue
        u = urllib.parse.urljoin(base, loc)
        if prefix and not u.startswith(prefix):
            continue
        if exclude and u.startswith(exclude):
            continue
        pages[u] = doc.get("title", "")
    return pages, {}


def inv_sitemap(url, prefix, max_age, exclude=None):
    f = fetch(url, max_age)
    if not f.ok or not f.data:
        raise RuntimeError("sitemap: %s" % (f.error or f.status))
    pages = collections.OrderedDict()
    for loc in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", f.data.decode("utf-8", "replace")):
        loc = htmlmod.unescape(loc)
        if loc.endswith(".xml"):
            sub, _ = inv_sitemap(loc, prefix, max_age)
            pages.update(sub)
        elif any(loc.startswith(px) for px in ([prefix] if isinstance(prefix, str) else prefix)) \
                and not (exclude and loc.startswith(exclude)):
            pages[loc] = ""
    return pages, {}


def inv_crawl(start, prefix, max_age, limit=2000):
    pages = collections.OrderedDict()
    queue = [start]
    seen = {ukey(start)}
    lock = threading.Lock()
    while queue and len(pages) < limit:
        batch, queue = queue[:16], queue[16:]
        with cf.ThreadPoolExecutor(4) as ex:
            got = list(ex.map(lambda u: (u, fetch(u, max_age)), batch))
        for u, f in got:
            if not f.ok or not f.data:
                continue
            ct = ""
            html = DB.decode(f.data)
            if "<html" not in html[:2000].lower() and "<!doctype" not in html[:200].lower():
                continue
            title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
            pages[u] = htmlmod.unescape(" ".join(title.group(1).split())) if title else ""
            for href in re.findall(r"""href\s*=\s*["']([^"'#]+)""", html, re.I):
                v = urllib.parse.urljoin(u, htmlmod.unescape(href)).split("?")[0]
                if not v.startswith(prefix):
                    continue
                if re.search(r"\.(png|jpe?g|gif|svg|pdf|zip|gz|tgz|xz|bz2|css|js|txt|json|xml|ico|woff2?|ttf|map|tar|whl|exe|dmg|deb|rpm)$", v, re.I):
                    continue
                k = ukey(v)
                with lock:
                    if k in seen:
                        continue
                    seen.add(k)
                queue.append(v)
    return pages, {}


def inv_hop(seeds, prefixes, max_age, pattern=None, hops=1):
    """The pages a site's own table of contents lists: every link under one
    of `prefixes` on the seed pages (texinfo's index.html carries the whole
    Table of Contents, a DocBook index.html every chapter, mdBook/MkDocs/
    Jekyll every page in their sidebar), followed `hops` times."""
    if isinstance(prefixes, str):
        prefixes = [prefixes]
    pages = collections.OrderedDict()
    seen = set()
    frontier = list(seeds)
    for s0 in seeds:
        seen.add(ukey(s0))
        if any(s0.startswith(px) for px in prefixes) and (not pattern or re.search(pattern, s0)):
            pages[s0] = ""
    for _h in range(hops):
        nxt = []
        with cf.ThreadPoolExecutor(4) as ex:
            got = list(ex.map(lambda u: (u, fetch(u, max_age)), frontier))
        for u, f in got:
            if not f.ok or not f.data:
                if u in pages and not pages[u]:
                    pages.pop(u, None)
                continue
            html = DB.decode(f.data)
            for href in re.findall(r"""href\s*=\s*["']([^"'#]+)""", html, re.I):
                v = urllib.parse.urljoin(u, htmlmod.unescape(href)).split("?")[0]
                if not any(v.startswith(px) for px in prefixes):
                    continue
                if pattern and not re.search(pattern, v):
                    continue
                if re.search(r"\.(png|jpe?g|gif|svg|pdf|zip|gz|tgz|xz|bz2|css|js|txt|json|xml|ico|"
                             r"woff2?|ttf|map|tar|whl|exe|dmg|deb|rpm|c|h|py|s|asm|mp4|webm)$", v, re.I):
                    continue
                k = ukey(v)
                if k in seen:
                    continue
                seen.add(k)
                pages[v] = ""
                nxt.append(v)
        frontier = nxt
    return pages, {}


def inv_mediawiki(api, max_age, namespace=0):
    """Every article of a MediaWiki (list=allpages, redirects excluded)."""
    pages = collections.OrderedDict()
    cont = ""
    base = api.rsplit("/", 1)[0] + "/"
    while True:
        u = api + "?action=query&list=allpages&apnamespace=%d&apfilterredir=nonredirects" \
            "&aplimit=500&format=json%s" % (namespace, cont)
        f = fetch(u, max_age)
        if not f.ok or not f.data:
            raise RuntimeError("allpages: %s" % (f.error or f.status))
        d = json.loads(f.data.decode("utf-8"))
        for pg in d.get("query", {}).get("allpages", []):
            t = pg["title"]
            pages[base + urllib.parse.quote(t.replace(" ", "_"), safe="/():,_-.~'!*")] = t
        c = d.get("continue", {}).get("apcontinue")
        if not c:
            break
        cont = "&apcontinue=" + urllib.parse.quote(c)
    return pages, {}


def inv_doxygen(base, max_age):
    """Every page of a Doxygen site: navtreedata.js (+ its navtreeindex*.js)
    and the links of the generated listings (pages, annotated, files,
    namespaces, topics/modules, classes) -- one hop, no member crawl."""
    pages = collections.OrderedDict()
    seen = set()

    def add(u, t=""):
        u = u.split("#")[0].split("?")[0]
        if not u.startswith(base) or not u.endswith(".html"):
            return
        k = ukey(u)
        if k not in seen:
            seen.add(k)
            pages[u] = t
    js = []
    f = fetch(base + "navtreedata.js", max_age)
    if f.ok and f.data:
        txt = f.data.decode("utf-8", "replace")
        js.append(txt)
        for idx in sorted(set(re.findall(r"navtreeindex\d+", txt))):
            g = fetch(base + idx + ".js", max_age)
            if g.ok and g.data:
                js.append(g.data.decode("utf-8", "replace"))
    for txt in js:
        for t, h in re.findall(r'\[\s*"((?:[^"\\]|\\.)*)",\s*"([^"#]+\.html)', txt):
            add(urllib.parse.urljoin(base, h), t)
        for h in re.findall(r'"([\w.-]+\.html)(?:#[^"]*)?"', txt):
            add(urllib.parse.urljoin(base, h))
    for lst in ("index.html", "pages.html", "annotated.html", "classes.html", "files.html",
                "namespaces.html", "topics.html", "modules.html", "examples.html"):
        g = fetch(base + lst, max_age)
        if not (g.ok and g.data):
            continue
        add(base + lst)
        html = DB.decode(g.data)
        for h in re.findall(r"""href\s*=\s*["']([^"'#?]+\.html)""", html, re.I):
            add(urllib.parse.urljoin(base + lst, htmlmod.unescape(h)))
    # generated listings and member indexes are navigation, not documents
    for u in list(pages):
        b = os.path.basename(urllib.parse.urlsplit(u).path)
        if re.match(r"(globals|functions|namespacemembers|classes|hierarchy|inherits|"
                    r"annotated|files|pages|topics|modules|namespaces|examples|dir_)[\w_-]*\.html$", b):
            pages.pop(u)
    return pages, {}


def inv_scope(spec):
    """The URL prefixes the inventories of a spec speak for."""
    if spec.get("scope"):
        return spec["scope"]
    out = []
    for x in spec.get("inventory", []):
        k = x[0]
        if k in ("objects.inv", "mkdocs"):
            if len(x) > 2 and x[2]:
                out += [x[2]] if isinstance(x[2], str) else list(x[2])
            else:
                out.append(x[1])
        elif k == "doxygen":
            out.append(x[1])
        elif k in ("sitemap", "crawl"):
            out += [x[2]] if isinstance(x[2], str) else list(x[2])
        elif k == "hop":
            out += [x[2]] if isinstance(x[2], str) else list(x[2])
        elif k == "mediawiki":
            out.append(x[1].rsplit("/", 1)[0] + "/")
    return out


def upstream_inventory(spec, our_urls, max_age):
    pages, names = collections.OrderedDict(), {}
    kinds = []
    for inv in spec.get("inventory", []):
        kind = inv[0]
        kinds.append(kind)
        if kind == "objects.inv":
            p, n = inv_objects(inv[1], max_age, inv[2] if len(inv) > 2 else None)
        elif kind == "mkdocs":
            p, n = inv_mkdocs(inv[1], max_age, inv[2] if len(inv) > 2 else None,
                              inv[3] if len(inv) > 3 else None)
        elif kind == "sitemap":
            p, n = inv_sitemap(inv[1], inv[2], max_age, inv[3] if len(inv) > 3 else None)
        elif kind == "crawl":
            p, n = inv_crawl(inv[1], inv[2], max_age, inv[3] if len(inv) > 3 else 2000)
        elif kind == "hop":
            p, n = inv_hop(inv[1], inv[2], max_age, inv[3] if len(inv) > 3 else None,
                           inv[4] if len(inv) > 4 else 1)
        elif kind == "mediawiki":
            p, n = inv_mediawiki(inv[1], max_age)
        elif kind == "doxygen":
            p, n = inv_doxygen(inv[1], max_age)
        elif kind == "list":
            p, n = collections.OrderedDict((u, "") for u in inv[1]), {}
        elif kind == "curated":
            p, n = collections.OrderedDict((u, t) for t, u in our_urls), {}
        else:
            raise ValueError(kind)
        for u, t in p.items():
            if ukey(u) not in {ukey(x) for x in pages}:
                pages[u] = t
        names.update(n)
    # generated listings that are not documents, on every generator
    for u in list(pages):
        b = os.path.basename(urllib.parse.urlsplit(u).path)
        if re.fullmatch(r"(genindex(-\w+)?|search|py-modindex|modindex|404|toc|print)\.html", b):
            pages.pop(u)
    return pages, names, kinds


# ── targets ─────────────────────────────────────────────────────────────────

def read_anc_ids(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return {l.split("\t", 1)[0] for l in fh if "\t" in l}
    except OSError:
        return None


def frozen_pages(name):
    """(title, url, md_path, anc_path) for every page of a frozen set:
    index rows (sphinx #anchor rows folded onto their page) + crawl reach."""
    rows = DB.load_recipes().get(name, [])
    index, _folded = DB.collapse_fragments(DB.set_urls(name), rows)
    out, seen = [], set()
    for title, url in index:
        if url in seen:
            continue
        seen.add(url)
        k = DB.sha(url)
        out.append((title, url, os.path.join(DB.WEBCACHE, k + ".txt"),
                    os.path.join(DB.WEBCACHE, k + ".anc")))
    titles = DB.read_titles()
    for url in DB.crawl_reach(name, rows):
        if url in seen:
            continue
        seen.add(url)
        k = DB.sha(url)
        out.append((titles.get(k, ("", ""))[1], url, os.path.join(DB.WEBCACHE, k + ".txt"),
                    os.path.join(DB.WEBCACHE, k + ".anc")))
    return out, rows


def load_memo(target):
    p = os.path.join(OUT, ".memo", target.replace("/", "__") + ".jsonl")
    memo = {}
    try:
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                    memo[d["key"]] = d["res"]
                except Exception:
                    pass
    except OSError:
        pass
    return memo, p


_memo_lock = threading.Lock()


def _compare_job(args):
    html, md, selectors, url, drops, anc_ids, inv_names = args
    try:
        return compare(html, md, selectors, url, drops, anc_ids, inv_names)
    except Exception as e:  # a page the comparer cannot read is a defect
        return dict(error="compare failed: %r" % e)


def run_frozen(name, args, pool):
    spec = SPECS.get(name, {})
    pages, rows = frozen_pages(name)
    our_urls = [(t, u) for t, u, _m, _a in pages]
    if spec.get("local"):
        # a set built from a pinned offline archive: the archive is upstream
        root, prefix = spec["local"]
        up = collections.OrderedDict()
        for dp, _dn, fns in os.walk(root):
            for fn in sorted(fns):
                if fn.endswith(".html"):
                    rel = os.path.relpath(os.path.join(dp, fn), root)
                    up[prefix + rel] = ""

        def local(u, m):
            return os.path.join(root, u[len(prefix):].split("#")[0])
        return run_common(name, "set", pages, None, up, {}, ["archive " + root], None, args, pool, spec,
                          site_selectors=spec["selector"], local=local)
    try:
        up, names, kinds = upstream_inventory(spec or dict(inventory=[("curated",)]), our_urls,
                                              args.max_age)
        inv_err = None
    except Exception as e:
        up, names, kinds, inv_err = collections.OrderedDict(), {}, [], str(e)
    return run_common(name, "set", pages, rows, up, names, kinds, inv_err, args, pool, spec)


def run_common(target, kind, pages, rows, up, names, kinds, inv_err, args, pool, spec,
               site_selectors=None, site_copts=None, local=None, base=None):
    ourkeys = collections.defaultdict(list)
    fullkeys = collections.defaultdict(list)
    for t, u, m, a in pages:
        ourkeys[ukey(u)].append(u)
        fullkeys[ukey(u) + "#" + u.partition("#")[2]].append(u)
    # rows that are #fragments of one page without a slice recipe (a README
    # cut into its sections by hand, a page split per heading) are compared
    # together against the whole upstream page: split, not truncated
    cmp_pages = pages
    if rows is not None:
        groups = collections.OrderedDict()
        for item in pages:
            groups.setdefault(item[1].partition("#")[0], []).append(item)
        cmp_pages = []
        for basepg, items in groups.items():
            if len(items) > 1:
                recipe, _w = DB.plan_row(rows, basepg)
                if recipe is not None and not DB.split_opts(recipe["copts"])[0].get("slice") and \
                        "{fragment}" not in recipe["selector"]:
                    cmp_pages.append((items[0][0], basepg, [x[2] for x in items], [x[3] for x in items]))
                    continue
            cmp_pages.extend(items)
    upkeys = collections.OrderedDict((ukey(u), (u, t)) for u, t in up.items())
    allow = spec.get("allow", {})
    missing = [dict(url=u, title=t) for k, (u, t) in upkeys.items()
               if k not in ourkeys and u not in allow and k not in allow]
    # a page outside every inventory's scope (a curated chapter from another
    # site) is not judged "extra"
    scope = inv_scope(spec)
    extra = [] if "curated" in kinds or inv_err else \
        [u for t, u, m, a in pages if ukey(u) not in upkeys and u not in allow and
         (not scope or any(ukey(u).startswith(ukey(px)) for px in scope))]
    dups = {k: v for k, v in fullkeys.items() if len(v) > 1}
    allowed = [dict(url=u, reason=allow.get(u) or allow.get(ukey(u))) for k, (u, t) in upkeys.items()
               if k not in ourkeys and (u in allow or k in allow)]
    memo, memo_path = load_memo(target)
    os.makedirs(os.path.dirname(memo_path), exist_ok=True)
    memo_fh = open(memo_path, "a", encoding="utf-8")

    # fetch every page (threads; docsbuild throttles per host)
    def get(item):
        t, u, m, a = item
        if local:
            if callable(local):
                p = local(u, m)
            else:
                rel = os.path.relpath(m, local[1])[:-3] + ".html"
                p = os.path.join(local[0], rel)
            try:
                with open(p, "rb") as fh:
                    return item, fh.read(), "archive", False
            except OSError:
                pass
        recipe = None
        if rows is not None:
            recipe, why = DB.plan_row(rows, u)
            if recipe is None:
                return item, None, "SKIP " + (why or ""), False
            src = DB.fetch_source(recipe, u)
        else:
            src = u
        f = fetch(src, args.max_age) if not args.no_fetch else DB.fetch_ex(src)
        # stale: the cached upstream HTML was (re)written after our page was
        # built from it -- upstream changed since our copy
        changed = bool(f.changed)
        k = DB.sha(src.split("#", 1)[0])
        body = os.path.join(DB.HTMLCACHE, k[:2], k)
        try:
            if os.path.getmtime(body) > max(os.path.getmtime(x) for x in (m if isinstance(m, list) else [m])) + 60:
                changed = True
        except OSError:
            pass
        return item, f.data, f.status, changed

    results = []
    todo = []
    with cf.ThreadPoolExecutor(max_workers=args.fetch_jobs) as ex:
        for item, data, status, changed in ex.map(get, cmp_pages):
            t, u, m, a = item
            md = "\n\n".join(DB.read_text(x) or "" for x in m) if isinstance(m, list) else DB.read_text(m)
            r = dict(url=u, title=t)
            if md is None:
                r["error"] = "our page file is missing: %s" % m
                results.append(r)
                continue
            if data is None and isinstance(status, str) and status.startswith("SKIP SKIPPED"):
                # a PDF / paper with no HTML stage: shown as its text, nothing
                # to compare against an HTML article
                r["skipped"] = status[5:]
                results.append(r)
                continue
            if data is None:
                r["error"] = "upstream not available: %s" % status
                results.append(r)
                continue
            if rows is not None:
                recipe, _w = DB.plan_row(rows, u)
                mine, copts = DB.split_opts(recipe["copts"])
                sel = recipe["selector"]
                frag = u.partition("#")[2]
                if "{fragment}" in sel:
                    sel = sel.replace("{fragment}", frag)
                selectors = sel.split(" || ") if sel else (
                    DB.SPHINX_SELECTORS if recipe["mode"] == "content" else
                    ["div.mw-parser-output", "div#mw-content-text"] if recipe["mode"] == "mediawiki" else [""])
                drops = []
                for o in copts.split(","):
                    if o.startswith("drop="):
                        drops += o[5:].split("|")
                html = DB.decode(data)
                if recipe["mode"] in ("markdown", "text"):
                    r["mode"] = recipe["mode"]
                    html = "<html><body><pre>" + htmlmod.escape(html) + "</pre></body></html>" \
                        if recipe["mode"] == "text" else None
                    if html is None:
                        # a page published as markdown: compare words only
                        up_tok = tokens(DB.decode(data))
                        our_tok = tokens(md_plain(md))
                        mt, runs = in_order(up_tok, our_tok)
                        r.update(words=len(up_tok), coverage=round(mt / len(up_tok), 5) if up_tok else 1,
                                 lost=[" ".join(up_tok[a:b])[:300] for a, b in sorted(runs, key=lambda x: x[0] - x[1])[:12] if b - a >= 3])
                        results.append(r)
                        continue
                    selectors = ["pre"]
                if mine.get("slice") and frag:
                    sl = DB.slice_html(html, frag, mine["slice"], {})
                    if sl:
                        html, selectors = sl, ["div.docs-slice"]
            else:
                selectors, drops = site_selectors, []
                html = DB.decode(data)
            r["stale"] = changed
            key = hashlib.sha256((u + "\0" + DB.html_hash(data) + "\0" +
                                  hashlib.sha256(md.encode()).hexdigest() + "\0" +
                                  "|".join(selectors) + "\0" + str(VERSION)).encode()).hexdigest()
            r["key"] = key
            if key in memo and not args.recompute:
                r.update(memo[key])
                results.append(r)
                continue
            if isinstance(a, list):
                anc_ids = set()
                for x in a:
                    anc_ids |= read_anc_ids(x) or set()
            else:
                anc_ids = read_anc_ids(a) if a else None
            todo.append((r, (html, md, selectors, u, drops, anc_ids, tuple(names.get(ukey(u), ())))))
    futs = {pool.submit(_compare_job, job): r for r, job in todo}
    for fu in cf.as_completed(futs):
        r = futs[fu]
        res = fu.result()
        r.update(res)
        with _memo_lock:
            memo_fh.write(json.dumps(dict(key=r["key"], res=res)) + "\n")
            memo_fh.flush()
        results.append(r)
    memo_fh.close()
    order = {u: i for i, (t, u, m, a) in enumerate(cmp_pages)}
    results.sort(key=lambda r: order.get(r["url"], 0))
    out = dict(target=target, kind=kind, inventory=kinds, inventory_error=inv_err,
               upstream_pages=len(up), our_pages=len(pages), missing=missing,
               extra=extra, duplicates=dups, allowed=allowed, pages=results,
               checked=time.strftime("%Y-%m-%d %H:%M:%S"))
    out["summary"] = summarise(out)
    path = os.path.join(OUT, target.replace("/", "__") + ".json")
    DB.write_atomic(path, json.dumps(out, indent=1, ensure_ascii=False))
    return out


VERSION = 7
THRESH = 0.99
BAG_OK = 0.995


def page_defects(r):
    d = []
    if r.get("error"):
        d.append("error")
        return d
    if r.get("coverage", 1) < THRESH:
        # every word is there but some moved (a prefilter put a revision
        # marker before its text, a table became labelled lists): reordered,
        # not lost
        d.append("reordered" if r.get("bag", 0) >= BAG_OK else "coverage")
    if r.get("headings_missing"):
        d.append("headings")
    c = r.get("code", {})
    if c.get("missing") or c.get("changed") or c.get("unfenced"):
        d.append("code")
    if r.get("tables_our", 0) < r.get("tables_up", 0):
        d.append("tables")
    if r.get("images_missing"):
        d.append("images")
    if r.get("sigs_missing_n"):
        d.append("anchors")
    if r.get("inv_missing"):
        d.append("api-names")
    # an upstream change since our copy matters when the content differs
    if r.get("stale") and d:
        d.append("stale")
    return d


def summarise(out):
    pages = out["pages"]
    covs = [p["coverage"] for p in pages if "coverage" in p]
    words = sum(p.get("words", 0) for p in pages)
    lost = sum(p.get("lost_words", 0) for p in pages)
    by = collections.Counter()
    for p in pages:
        for x in page_defects(p):
            by[x] += 1
    code = collections.Counter()
    for p in pages:
        code.update(p.get("code", {}))
    return dict(upstream=out["upstream_pages"], ours=out["our_pages"], missing=len(out["missing"]),
                extra=len(out["extra"]), duplicates=len(out["duplicates"]),
                compared=len(covs), min_coverage=min(covs) if covs else None,
                mean_coverage=round(sum(covs) / len(covs), 5) if covs else None,
                words=words, word_coverage=round(1 - lost / words, 5) if words else None,
                below_99=sum(1 for p in pages if "coverage" in page_defects(p)),
                reordered=sum(1 for p in pages if "reordered" in page_defects(p)), defects=dict(by), code=dict(code))


# ── site targets ────────────────────────────────────────────────────────────

def site_targets(provider):
    d = os.path.join(DB.DATA, provider)
    out = []
    for v in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if os.path.isfile(os.path.join(d, v, "site", "source.txt")):
            out.append("site:%s/%s" % (provider, v))
    return out


def run_site(target, args, pool):
    provider, version = target[5:].split("/", 1)
    site = os.path.join(DB.DATA, provider, version, "site")
    src = open(os.path.join(site, "source.txt"), encoding="utf-8").read().split("\n")
    base = src[0].strip()
    archive = next((l.strip() for l in src[1:] if l.startswith("http")), None)
    local = None
    if archive:
        root = os.path.join(DB.HTMLCACHE, "archives", DB.sha(archive))
        try:
            local = (DB._archive_root(root, archive), site)
        except Exception:
            local = None
    recipe, selectors, copts, clopts = DB.site_recipe(provider)
    pages = []
    with open(os.path.join(site, "index.tsv"), encoding="utf-8") as fh:
        for line in fh:
            f = line.rstrip("\n").split("\t")
            if len(f) < 3:
                continue
            rel = f[2]
            md = os.path.join(site, rel)
            # (a site page's path is the decoded one: DB.site_url quotes it)
            url = DB.site_url(base, rel[:-3] + ".html")
            pages.append((f[1], url, md, md[:-3] + ".anc"))
    # inventory: objects.inv of the published version (the archive's own copy
    # when the site was built from one)
    spec = SPECS.get(target, {})
    try:
        if local:
            with open(os.path.join(local[0], "objects.inv"), "rb") as fh:
                data = fh.read()
            inv = DB.read_inventory(data)
            up = collections.OrderedDict()
            names = collections.defaultdict(list)
            for p in sorted(DB.inventory_pages(inv, local[0])):
                up[urllib.parse.urljoin(base, p)] = ""
            for n, k, uri, d in inv:
                if k.startswith(("py:", "c:", "cpp:")) and k != "py:module":
                    names[ukey(urllib.parse.urljoin(base, uri))].append(n)
            kinds = ["objects.inv (archive)"]
        else:
            up, names, kinds = upstream_inventory(dict(inventory=[("objects.inv", base)]), [], args.max_age)
        inv_err = None
    except Exception as e:
        up, names, kinds, inv_err = collections.OrderedDict(), {}, [], str(e)
    return run_common(target, "site", pages, None, up, names, kinds, inv_err, args, pool, spec,
                      site_selectors=selectors, local=local, base=base)


# ── in-tree docs (git checkouts at a tag or branch) ─────────────────────────
# A provider whose docs :Docs shows straight from a sparse checkout of the
# project's repository. The online source IS the repository at that ref; what
# can go wrong is a ref that moved upstream (stale), a sparse pattern that
# leaves documentation files out, and -- for a project that also publishes a
# Sphinx site of that version -- published pages that have no source file in
# the checkout (sphinx-apidoc / autodoc pages generated at build time).
TREE_SITES = {
    # provider: (published site of that version, docs root in the checkout,
    #            compare content too -- else page presence only)
    "volatility": ("https://volatility3.readthedocs.io/en/{ver}/", "doc/source", True),
    "linux": ("https://www.kernel.org/doc/html/{ver}/", "Documentation", False),
    "python": ("https://docs.python.org/3.16/", "Doc", False),
    "uboot": ("https://docs.u-boot.org/en/{ver}/", "doc", False),
    "lld": ("https://lld.llvm.org/", "lld/docs", False),
    "libbpf": ("https://libbpf.readthedocs.io/en/{ver}/", "docs", False),
}
DOC_EXT = re.compile(r"\.(md|rst|txt|adoc|org|texi|html?|markdown|mdx)$", re.I)


def simple_specs():
    """name -> {url, sparse, exts} from lua/config/docs.lua's `simple` table."""
    path = os.path.join(os.path.dirname(os.path.dirname(HERE)), "lua", "config", "docs.lua")
    src = open(path, encoding="utf-8").read()
    start = src.index("local simple = {")
    out = {}
    for m in re.finditer(r"\n\t([\w]+|\[\"[^\"]+\"\]) = \{(.*?)\n\t\},", src[start:start + 200000], re.S):
        name = m.group(1).strip('[]"')
        body = m.group(2)
        d = {}
        for k in ("url", "sparse", "exts", "browse", "marker"):
            mm = re.search(r"\b%s = \"([^\"]*)\"" % k, body)
            if mm:
                d[k] = mm.group(1)
        out[name] = d
    return out


def tree_targets():
    out = []
    for p in sorted(os.listdir(DB.DATA)):
        d = os.path.join(DB.DATA, p)
        if not os.path.isdir(d):
            continue
        for v in sorted(os.listdir(d)):
            vd = os.path.join(d, v)
            if os.path.isdir(os.path.join(vd, ".git")):
                out.append("tree:%s/%s" % (p, v))
    return out


def _git(d, *a, timeout=120):
    import subprocess
    p = subprocess.run(["git", "-C", d] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def _sparse_match(path, pats):
    for pat in pats:
        pat = pat.lstrip("/").rstrip("/")
        if not pat:
            return True
        if path == pat or path.startswith(pat + "/"):
            return True
    return False


def run_tree(target, args, pool):
    provider, ver = target[5:].split("/", 1)
    d = os.path.join(DB.DATA, provider, ver)
    out = dict(target=target, kind="tree", inventory=["git"], inventory_error=None,
               missing=[], extra=[], duplicates={}, allowed=[], pages=[],
               checked=time.strftime("%Y-%m-%d %H:%M:%S"))
    rc, head, _ = _git(d, "rev-parse", "HEAD")
    head = head.strip()
    rc, url, _ = _git(d, "config", "--get", "remote.origin.url")
    url = url.strip()
    rc, sp, _ = _git(d, "sparse-checkout", "list")
    pats = [x for x in sp.split() if x] if rc == 0 and sp.strip() else [""]
    # the ref upstream now
    remote = None
    rc, branch, _ = _git(d, "branch", "--show-current")
    branch = branch.strip()
    if url and not args.no_fetch:
        q = ["refs/heads/%s" % branch] if branch else \
            ["refs/tags/%s" % ver, "refs/tags/%s^{}" % ver, "refs/heads/%s" % ver]
        rc, ls, err = _git(d, "ls-remote", url, *q, timeout=60)
        refs = dict((l.split("\t")[1], l.split("\t")[0]) for l in ls.splitlines() if "\t" in l)
        remote = refs.get("refs/heads/%s" % branch) if branch else (
            refs.get("refs/tags/%s^{}" % ver) or refs.get("refs/tags/%s" % ver) or
            refs.get("refs/heads/%s" % ver))
        out["ref"] = ("branch " + branch) if branch else ("tag " + ver)
        if rc != 0:
            out["inventory_error"] = "ls-remote: %s" % err.strip()[:200]
    out["head"], out["remote"], out["origin"], out["sparse"] = head, remote, url, pats
    if remote and remote != head:
        out["stale_ref"] = "checkout %s, upstream %s at %s" % (head[:12], ver, remote[:12])
    # sparse completeness: documentation files of the tree inside the sparse
    # patterns that are not on disk
    rc, files, _ = _git(d, "ls-tree", "-r", "--name-only", "HEAD")
    tree = [f for f in files.splitlines() if f]
    want = [f for f in tree if _sparse_match(f, pats) and DOC_EXT.search(f)]
    miss = [f for f in want if not os.path.exists(os.path.join(d, f))]
    # documentation the sparse patterns leave out (doc dirs / top-level docs)
    outside = [f for f in tree if not _sparse_match(f, pats) and DOC_EXT.search(f) and
               re.match(r"(?i)(docs?|documentation|manual|book|guide)/", f)]
    out["upstream_pages"] = len(want)
    out["our_pages"] = len(want) - len(miss)
    out["missing"] = [dict(url="%s/blob/%s/%s" % (url.removesuffix(".git"), ver, f), title=f) for f in miss]
    out["outside_sparse"] = outside[:200]
    out["outside_sparse_n"] = len(outside)
    # a published Sphinx site of this version: its pages vs the source files
    site = TREE_SITES.get(provider)
    if site:
        base = site[0].format(ver=ver)
        root = os.path.join(d, site[1])
        try:
            up, names = inv_objects(base, args.max_age)
            pages = []
            for u, t in up.items():
                rel = urllib.parse.urlsplit(u).path[len(urllib.parse.urlsplit(base).path):]
                doc = re.sub(r"\.html$", "", rel)
                src = next((os.path.join(root, doc + e) for e in (".rst", ".md", ".txt")
                            if os.path.exists(os.path.join(root, doc + e))), None)
                if src is None:
                    out["missing"].append(dict(url=u, title=(t or doc) + " (published page, no source file in the checkout: generated at build time)"))
                    continue
                pages.append((t, u, src))
            out["inventory"].append("objects.inv " + base)
            out["upstream_pages"] += len(up)
            out["our_pages"] += len(pages)
            if not site[2]:
                pages = []

            def get(item):
                t, u, src = item
                f = fetch(u, args.max_age)
                return item, f.data
            with cf.ThreadPoolExecutor(4) as ex:
                got = list(ex.map(get, pages))
            for (t, u, src), data in got:
                r = dict(url=u, title=t, file=src)
                if data is None:
                    r["error"] = "upstream not available"
                else:
                    # toctrees and local contents lists are generated
                    # navigation: their targets are compared as pages
                    el = article(DB.decode(data), DB.SPHINX_SELECTORS, u,
                                 ("div.toctree-wrapper", "div.contents", "nav.contents",
                                  "div.topic.contents"))
                    up_tok = tokens(el_text(el)) if el is not None else []
                    our = open(src, encoding="utf-8", errors="replace").read()
                    mt, runs = in_order(up_tok, tokens(our))
                    r.update(words=len(up_tok), coverage=round(mt / len(up_tok), 5) if up_tok else 1.0,
                             lost_words=sum(b - a for a, b in runs),
                             lost=[" ".join(up_tok[a:b])[:300] for a, b in
                                   sorted(runs, key=lambda x: x[0] - x[1])[:12] if b - a >= 3])
                out["pages"].append(r)
        except Exception as e:
            out["inventory_error"] = "site %s: %s" % (base, e)
    out["summary"] = summarise(out)
    if out.get("stale_ref"):
        out["summary"]["defects"]["stale-ref"] = 1
    if outside:
        out["summary"]["outside_sparse"] = len(outside)
    path = os.path.join(OUT, target.replace("/", "__") + ".json")
    DB.write_atomic(path, json.dumps(out, indent=1, ensure_ascii=False))
    return out


# ── report ──────────────────────────────────────────────────────────────────

def write_report():
    outs = []
    for fn in sorted(os.listdir(OUT)):
        if fn.endswith(".json"):
            try:
                with open(os.path.join(OUT, fn), encoding="utf-8") as fh:
                    outs.append(json.load(fh))
            except Exception:
                pass
    L = ["# :Docs online parity", "",
         "Generated by Resources/tools/docs_parity.py on %s. Coverage = share of the upstream"
         " article's words present in our page in order; a page fails below %.0f%%." % (
             time.strftime("%Y-%m-%d %H:%M"), THRESH * 100), "",
         "| target | inventory | upstream | ours | missing | extra | dup | <99% | min cov | word cov | code exact/ws/inline/changed/missing | defects |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for o in outs:
        s = o["summary"]
        c = s.get("code", {})
        L.append("| %s | %s | %d | %d | %d | %d | %d | %d | %s | %s | %d/%d/%d/%d/%d | %s |" % (
            o["target"], ",".join(o["inventory"]) or ("ERROR" if o.get("inventory_error") else "-"),
            s["upstream"], s["ours"], s["missing"], s["extra"], s["duplicates"], s["below_99"],
            "%.4f" % s["min_coverage"] if s["min_coverage"] is not None else "-",
            "%.4f" % s["word_coverage"] if s["word_coverage"] is not None else "-",
            c.get("exact", 0), c.get("ws", 0), c.get("inline", 0) + c.get("merged", 0),
            c.get("changed", 0) + c.get("unfenced", 0), c.get("missing", 0),
            ", ".join("%s %d" % kv for kv in sorted(s["defects"].items())) or "clean"))
    L.append("")
    for o in outs:
        s = o["summary"]
        L.append("## %s" % o["target"])
        L.append("")
        if o.get("inventory_error"):
            L.append("- inventory ERROR: %s" % o["inventory_error"])
        L.append("- upstream %d pages (%s), ours %d; missing %d, extra %d, duplicates %d; word coverage %s" % (
            s["upstream"], ",".join(o["inventory"]), s["ours"], s["missing"], s["extra"], s["duplicates"],
            s["word_coverage"]))
        if o.get("stale_ref"):
            L.append("- STALE checkout (%s): %s" % (o.get("ref", ""), o["stale_ref"]))
        if o.get("outside_sparse_n"):
            L.append("- %d documentation files outside the sparse checkout, e.g. %s" % (
                o["outside_sparse_n"], ", ".join(o.get("outside_sparse", [])[:6])))
        for m in o["missing"]:
            L.append("  - MISSING %s  %s" % (m["url"], m.get("title", "")))
        for u in o["extra"]:
            L.append("  - EXTRA (not in upstream inventory) %s" % u)
        for k, v in o["duplicates"].items():
            L.append("  - DUPLICATE %s" % " = ".join(v))
        for a in o.get("allowed", []):
            L.append("  - allowed: %s (%s)" % (a["url"], a["reason"]))
        for p in o["pages"]:
            d = page_defects(p)
            if not d:
                continue
            L.append("- `%s` %s: %s" % (p["url"], ", ".join(d),
                                         p.get("error") or "coverage %.4f of %d words" % (
                                             p.get("coverage", 0), p.get("words", 0))))
            if "coverage" in d:
                for x in p.get("lost", [])[:5]:
                    L.append("    - lost: \"%s\"" % x[:200])
            for h in p.get("headings_missing", [])[:5]:
                L.append("    - heading missing: %s" % h)
            for kind, b in p.get("code_bad", [])[:5]:
                L.append("    - code %s: `%s`" % (kind, b.replace("\n", "⏎")[:120].replace("`", "'")))
            if "tables" in d:
                L.append("    - tables: upstream %d, ours %d" % (p["tables_up"], p["tables_our"]))
            for i in p.get("images_missing", [])[:5]:
                L.append("    - image missing: %s" % i)
            if p.get("sigs_missing"):
                L.append("    - %d signature anchors missing: %s" % (p["sigs_missing_n"], ", ".join(p["sigs_missing"][:8])))
            if p.get("inv_missing"):
                L.append("    - objects.inv names absent: %s" % ", ".join(p["inv_missing"][:8]))
            if p.get("stale"):
                L.append("    - stale: upstream HTML changed since our copy")
        L.append("")
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    DB.write_atomic(REPORT, "\n".join(L) + "\n")
    return REPORT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--re", action="store_true")
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) - 4))
    ap.add_argument("--fetch-jobs", type=int, default=8)
    ap.add_argument("--max-age", type=float, default=3.0, help="days a cached page stays fresh")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--recompute", action="store_true")
    ap.add_argument("--report-only", action="store_true")
    args = ap.parse_args()
    args.max_age = args.max_age * 86400
    os.makedirs(OUT, exist_ok=True)
    if args.report_only:
        print(write_report())
        return 0
    targets = list(args.targets)
    if args.re:
        targets += RE_GROUP
    if args.all:
        targets += all_targets()
    expanded = []
    for t in targets:
        if t.startswith("site:") and "/" not in t:
            expanded += site_targets(t[5:])
        elif t.startswith("tree:") and "/" not in t:
            expanded += [x for x in tree_targets() if x.startswith(t + "/")]
        else:
            expanded.append(t)
    DB._RUN["memo"] = None
    with cf.ProcessPoolExecutor(max_workers=args.jobs) as pool:
        def one(t):
            t0 = time.time()
            try:
                o = run_site(t, args, pool) if t.startswith("site:") else \
                    run_tree(t, args, pool) if t.startswith("tree:") else run_frozen(t, args, pool)
                s = o["summary"]
                log("%s: upstream %d ours %d missing %d extra %d dup %d below99 %d wordcov %s (%.0fs)" % (
                    t, s["upstream"], s["ours"], s["missing"], s["extra"], s["duplicates"],
                    s["below_99"], s["word_coverage"], time.time() - t0))
            except Exception as e:
                import traceback
                traceback.print_exc()
                log("%s: FAILED %r" % (t, e))
        # targets on different hosts run side by side; one host's pages are
        # throttled by docsbuild regardless
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(one, expanded))
    print(write_report())
    return 0


def all_targets():
    names = sorted(n for n in DB.load_recipes() if os.path.isdir(os.path.join(DB.DOCS, n)))
    sites = []
    for p in sorted(os.listdir(DB.DATA)):
        sites += site_targets(p)
    return names + sites + tree_targets()


if __name__ == "__main__":
    sys.exit(main())
