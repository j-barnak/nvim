"""Extract the article body from a saved web page, for the frozen doc cache.

The build pipeline is not otherwise recorded anywhere in this repository, and
an audit has already been burned once by "rebuild with the current tool" being
ambiguous while this file had uncommitted changes, so the exact commands that
produced Resources/docs/.webcache live here, next to the tool that runs them.
Every book goes through the same three stages,

    curl -fsSL --compressed <url>
      | python3 webextract.py <mode> <selector> <page-url> <opts>
      | pandoc -f html -t gfm-raw_html --wrap=none --preserve-tabs
      | python3 webextract.py clean "" "" <clean-opts>

    cache file = Resources/docs/.webcache/<sha256 of the index.tsv URL>.txt

and differ only in <mode> <selector> <opts>. --preserve-tabs is not optional
(see the note at the end of this docstring).

    osdev            mediawiki "" https://wiki.osdev.org      clean opts: listsep
    browser-eng      content body <url> wbe,abs
    learncpp         content div.entry-content <url> abs
    learnopengl      content div#content <url> abs,logl
    revers-hyper     content div.page-contents <url> reveng,abs
    rayanfam         content div.post-content
    rust-atomics     content article "" guesslang
    herd7            content body
    kernel-labs      content 'div[itemprop=articleBody]' "" sphinx
    glibc            content '[class*=-level-extent]' <url> texinfo,abs
    kernel-internals content article.md-content__inner <url> mkdocs,abs
    packer           content div.page-html-padded <url> ftl,abs
    snapshot-fuzzer  content div.post-content <url> abs                  (ch 1-6, 8-13)
                     content div.entry-content <url> doare,abs           (ch 7)
    astra            content div.post-content <url> chroma,abs           (ch 1)
                     content div.post-body <url> abs                     (ch 4-7)
                     ch 2 and 3 are .txt whitepapers, wrapped in a bare fence,
                     with no HTML stage at all
    kernel-ctf       content section.article-content <url> abs           (ch 1-2)
                     content div.content <url> chroma,abs                (ch 3-5)
                     content article <url> latexml,abs                   (ch 6)
                     content div.post-text <url> duasynt,abs             (ch 7)
                     content div.article-prose <url> chroma,abs          (ch 8)
                     content div.post-content <url> chroma,abs           (ch 9)
                     content div.post-body <url> gist=<dir>,abs          (ch 10)
    slub             content div.framed <url> phrack,abs                 (ch 1)
                     content div.entry-content <url> brush,jetpack,abs   (ch 2)
                     content article.post <url> abs                      (ch 3)
                     content div.post-content <url> brush,unescape,abs   (ch 5-8)
                     content div.ArticleText <url> lwn,abs               (ch 9)
                     content div.post-body <url> abs                     (ch 10)
                     content article.md-content__inner <url> mkdocs,abs  (ch 11)
                     content div.post-content <url> chroma,abs           (ch 12)
                     content div.content <url> abs                       (ch 13)
                     ch 4 and 14 are PDFs and have no HTML stage: both go
                     through pdf_build.sh's byte filters (control bytes,
                     ligatures) into one text file, the slide deck with
                     "pdftotext -layout" and its xairy.io watermark dropped,
                     the two-column paper through a recursive XY-cut of each
                     page (a "pdftotext -layout" per column and per full-width
                     block, in reading order), because plain reading-order mode
                     flattens every listing to the left margin and loses the
                     line-number gutter its captions refer to, while a whole-page
                     -layout interleaves the two columns.
    kernel-exploitation (the dojo) is 77 chapters from many different sites, so
                     the selector/opts vary per chapter; only the ones that
                     needed a repair beyond a plain "content <sel> <url> abs"
                     are recorded here (the rest are ordinary content extracts):
                     content article.post-article <url> ec,starlight,abs
                                                 (r1ru.github.io: ch 1,17/64,21,
                                                  23,26,29,31 - Expressive Code)
                     content div.post-body <url> shiki,abs   (kylebot: ch 52)
                     content div.post-body <url> vscode,abs  (willsroot: ch
                                                  18/32, one shared cache)
                     content div.entry-content <url> abs   clean opts: nbsp
                                                 (exodusintel: ch 7, ch 58)
                     content div.content <url> chroma,lazyimg,abs (itaybel: ch24)
                     content div.bpp-post-content <url> lazyimg,abs (ctfiot: ch77)
                     ch 8 (0xten.gitbook.io) is a React SPA curl cannot render;
                     its cache is GitBook markdown, fixed in place by the gitbook
                     clean opt ({% embed %} -> bare autolink).
    emulator         51 chapters from many different sites (emulator internals:
                     interpreters, JITs, IR/SSA, register allocation, rasterizers).
                     Wikipedia articles go through mediawiki mode with the wiki
                     opt; the rest are ordinary "content <sel> <url> abs" extracts
                     except the ones that needed a repair, recorded here:
                     content article.markdown-body <url> ghcode,abs
                                                 (GitHub README/wiki/blob: ch 8,
                                                  43, 45)
                     content div#article <url> rsh,abs   (gregorygaines: ch 50-51)
                     content body <url> man7,abs         (man7.org: ch 41)
                     content div.entry <url> jetpack,abs (fgiesen: ch 46)
                     content 'div[class="328363900-25082007"]' <url> abs
                                                 (emulators.com, a Word-exported
                                                  page whose only content wrapper
                                                  is a numeric class: ch 5)
                     mediawiki "" http://emulation.gametechwiki.com wiki (ch 2)
                     the 9 .pdf chapters have no HTML stage: pdftotext into one
                     text file the same way the dojo does (reading order for the
                     two-column papers, "-layout" for the single-column book and
                     doc), piped through cat -s.
                     Wayback (live fetch failed/blocked/JS-only): ch 3 (noxa 500),
                     7 (wikiwand 403), 21 (link.springer bot wall), 39 and 47
                     (dolphin-emu 403), 49 (redream 404). The cache key is still
                     the sha256 of the original spec URL, not the snapshot URL.

The <opts> are a comma-separated set. Each one exists because a real source in
this library needs it; each is named after the generator that emits the markup,
and every one is documented at the point it runs:

    abs        resolve relative href/src/srcset/poster against the page URL
               (or against the page's <base href>, when it has one)
    drop=CSS   delete in-article site chrome no selector can leave out;
               several selectors are separated by "|" (the opts string is
               split on commas): drop=div.lwptoc|ul.tags|span.post__read
    drop_tail=RE  cut a promo that closes a paragraph: in each <p>, the first
               direct child (element or text) whose text starts with a
               match of RE goes, with everything after it and the <br>s
               before it (no commas in RE): drop_tail=Go further\b
    toph1      shift every heading so the highest one is the h1: for a page
               that is one section of a longer document (a {fragment} row)
    doxygen    Doxygen: div.title becomes the h1 and the body's headings move
               one level down; div.fragment listings (one div.line per line)
               are rebuilt as fences from the byte stream; div.toc, the
               member jump strip and the div.ttc hover tooltips are dropped;
               MathJax \\( .. \\) becomes $ .. $ (triton, dynamorio, SFML)
    img        (mediawiki mode) keep the article's images, unlinked from
               their File: pages (the Typeclassopedia's class diagram)
    sphinx     Sphinx / sphinx_rtd_theme: lexer on the grandparent div, the
               <span class="pre"> shrapnel inside inline <code>
    chroma     Hugo's <pre class="chroma"><code class="language-c">. Now
               also done for every page by pre_languages(); the opt remains
               for its class-on-<pre> rewrite and old recipes
    rouge      Jekyll's Rouge highlighter (div.language-X.highlighter-rouge):
               recover the wrapper language label and drop the line-number gutter
    interrupt  interrupt.memfault.com's in-article newsletter and submit-PR boxes
    vuepress   VuePress v2 (0xc0ffee): recover the fence language from the outer
               div.language-X and drop its line-number gutter
    barefence  a language-less <pre>/<pre><code> pandoc would INDENT: re-emit it
               as a fenced block (mdBook, ctf-wiki, trustfoundry, ret2rop, ...).
               An attribute-less <pre> is now fenced on every page
               (fence_bare_pre); the opt is still accepted and still covers
               a <pre> whose class is not a language
    ghcode     GitHub rendered-markdown <div class="highlight highlight-source-X">
    gdocs      old Blogger/Google-Docs export: consecutive Courier <div dir=ltr>
               lines regrouped into one fenced block (Project Zero)
    divlines   a React highlighter's <pre><div>line</div>...</pre> (no newlines):
               one line per div, drop the copy button and TOC aside (picoctf)
    nolnt      Hugo chroma lineNos=table: drop the line-number gutter cell
    nolineno   Rouge td.gutter/pre.lineno variant: drop the gutter cell
    nolnw      (clean opt) VuePress div.line-numbers-wrapper and similar: the
               gutter survives as a bare-integer run "1..N" inside a fence
               (interleaved, or a numbers-only block before the code). Drop it.
               Needed by unicorn-articles, capstone-docs, kernel-exploitation,
               perf-ninja. Same algorithm as tools/strip_line_gutters.py.
    cbpro      WordPress Code Block Pro: drop the hidden duplicate copy-source pre
    gitbookmd  a GitBook page fetched as its own .md: strip the llms.txt index
               blockquote and unwrap the Liquid {% code %}/{% hint %}/... shortcodes
    brush      WordPress SyntaxHighlighter's <pre class="brush: cpp; ...">
    latexml    arXiv LaTeXML \\lstlisting, rebuilt from its own base64 payload
    gist=DIR   Blogger's <script src="gist.github.com/...js"> embeds, inlined
               from files fetched into DIR and named after the gist's ?file=
    ftl        fasterthanli.me's <figure class="code-block"> listings, its
               <picture>/<video>, and its two-speaker asides
    mkdocs     mkdocs-material's site nav, sidebars and headerlinks
    texinfo    GNU Texinfo html_node's <div class="nav-panel"> (older makeinfo:
               <div class="header">) Next/Previous/Up "[Contents][Index]" strip,
               the <hr> touching it, and the hover-only copiable-link permalink
    unescape   undo a doubly-escaped entity inside <pre> (blogs.oracle.com)
    phrack     phrack.org's issue index table, and its one 80-column <pre>
    lwn        LWN's reader-comment form and keyword index, and a free-to-read
               article's subscription-nag box (blockquote.ad, "We're bad at
               marketing ... subscribe today") - an advertisement, not article
    jetpack    WordPress.com's "Share this" / "Related" block
    doare      doar-e.github.io's date strip and its language-less Pygments blocks
    duasynt    duasynt.com's section headings, drawn as <div class="post-section">
    guesslang  label an attribute-less <pre> from its own text (rust-atomics)
    hljs       highlight.js <code class="hljs LANG">: keep the real language label
    wbe        browser.engineering's <header> social links, print-edition
               <aside class="ad">, Substack <div id="signup">, and <footer>
               (its custom pandoc template has no article wrapper)
    logl       learnopengl.com's hidden <h1 id="content-url"> URL-path heading
    reveng     revers.engineering's author box, Digiprove seal and license table
    ec         Astro Expressive Code's <div class="ec-line"> per-line code, and
               its "Terminal window" / file-name code-frame <figcaption>
    shiki      Shiki / hexo <span class="line"> per-line code (welded by <br>)
    starlight  Astro Starlight's bare admonition label (<p class="aside-title">)
    vscode     VS Code "Copy With Syntax Highlighting" pasted into a bare <p>
               of hljs / white-space:pre spans, with no <pre> (willsroot)
    lazyimg    promote an <img>'s data-src/data-srcset over a lazy-load
               placeholder (a spinner SVG, a shared 1x1), dropping the leftover
    nbsp       (clean opt) normalise U+00A0 in PROSE too, for a WordPress page
               that sprinkles it as an extraction artifact (exodusintel)
    gitbook    (clean opt) unwrap GitBook's {% embed url="<U>" %} to bare <U>
    ghcode     GitHub's rendered markdown code fence,
               <div class="highlight highlight-source-LANG"><pre> (READMEs,
               wikis, .md blobs viewed on github.com); "assembly" -> asm
    rsh        react-syntax-highlighter's inline line-number spans
               (<span class="react-syntax-highlighter-line-number">), welded
               into the <code> gutter (gregorygaines.com)
    mdlinks    relative links to a sibling page's markdown source ("x.md#y")
               point at the rendered page ("x.html#y"): Jekyll sites
               (qemu_blog) that link .md files the server does not have
    precode    a <pre>\n<code class="language-X"> whose whitespace between the
               tags makes pandoc write an indented, unlabelled block instead of
               a fence (andrewkelley.me, mattkeeter.com)
    man7       man7.org's site chrome around a manual page selected as "body":
               the masthead, search box, top nav table and hit counter
    wiki       (mediawiki mode) Wikipedia furniture the OSDev dump lacks:
               infoboxes, sidebars, hatnotes, amboxes, vertical navboxes and
               the [N] reference superscripts

Recognised by its markup, with no opt: 0pointer.net/blog's article template
(div.article_title > h3 > a + div.article_text), because the systemd set's one
"A || B || C" recipe row serves three sites.

Unconditional since the test suite was written (each documented where it
runs): table cells keep their inline markup and a table with block content or
a single cell is unwrapped (flatten_tables); inline <svg>, <button>, <dialog>
are dropped and an icon alone in a table cell becomes its glyph; a backslash
before punctuation is doubled so pandoc cannot eat the next character; a
heading that links to itself, or sits inside a link, is unlinked; edge
whitespace is moved out of emphasis and links; an edge <br> is dropped;
admonitions of the known generators become "> [!NOTE]" callouts; footnotes
become "[^n]" (docutils notes keep their own "[[n]](#id)" labels); Tufte
sidenotes follow their paragraph; a declared listing language is moved to
where pandoc reads it; <video> leaves "*Video:* [file](url)"; div.mermaid is
fenced; DocBook's qandaset table becomes headings and blocks; a selector
that matches nothing is an error (no <article> fallback).

Some rules are unconditional because the markup they repair is never anything
but damage: Cloudflare's data-cfemail obfuscation (which eats real text such as
`cargo add enumflags2@0.6` and `change_number@got.plt`), the deprecated <xmp>
element (which pandoc reads as prose, running a 10-line SQL listing together),
a permalink glyph anchor (Sphinx's 580 pilcrows), and a header row whose cells
are <td> inside <thead> (which pandoc demotes to a body row and then prints a
blank header above - the ELF relocation tables lost the "Calculation" column
that makes "S + A - P" mean anything). epub_build.sh's flatten_tables already
folds thead the same way; the two are deliberately consistent.

--preserve-tabs is not optional. Without it pandoc expands a tab inside <code>
to the next tab stop computed from the character's ABSOLUTE COLUMN in the input,
and this tool writes the whole document as a single line, so every tab-indented
listing is indented by an amount that depends on how much text happens to
precede it in the file. Deleting one icon-only anchor in a heading re-indented
19 code lines two files away. With --preserve-tabs the tab is written through
unchanged and the indentation is the author's.
"""

import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import base64
import copy
import os
import re
import sys
from urllib.parse import urljoin
from bs4 import BeautifulSoup, NavigableString

# lxml is a hard requirement, deliberately not a preference. html.parser cannot
# recover a table whose tags are not closed - learncpp's 4.11 "Chars" ASCII
# table came out as one 4,000-character line, and other malformed tables were
# re-nested into blobs with cells duplicated - so the parser choice is a
# content-fidelity question, not a performance one. It is imported here rather
# than being tried with a fallback because a fallback would make the output of
# this tool depend on which parser happens to be installed on the machine doing
# the rebuild, and "which tool built this?" is exactly the ambiguity that cost
# this cache an audit round already. Fail loudly instead.
try:
    import lxml  # noqa: F401
except ImportError:
    sys.exit("webextract.py: lxml is required (pip install lxml / apt install "
             "python3-lxml). Refusing to fall back to html.parser: the output "
             "would silently depend on the machine doing the build.")

# a paragraph break inside a block (gdocs opt), turned into one by clean
_PARA_MARK = "\ue021"

mode = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else ""
base = sys.argv[3] if len(sys.argv) > 3 else ""
opts = set(x for x in (sys.argv[4] if len(sys.argv) > 4 else "").split(",") if x)
raw = sys.stdin.read()
# A PDF served under a URL that does not say so (jstage ".../_pdf",
# iopscience ".../pdf", lpc.events attachments) reached this HTML pipeline
# and came out as 2 MB of PDF object syntax with thousands of soft hyphens.
# It is not a page this tool can convert: say so, so the build fails the
# page (or routes it to the PDF converter) instead of shipping the bytes.
if mode in ("content", "mediawiki") and raw.lstrip()[:5] == "%PDF-":
    sys.exit("webextract.py: the input is a PDF document, not HTML")
# A text/plain page (isec.pl's .txt advisories, phrack's raw philes) has no
# markup at all: as HTML its whole text is one paragraph, the exploit's C
# source run into the prose. It is shown as written: one preformatted block.
if mode == "content" and raw.strip() and not re.search(
        r"<(?:html|head|body|div|p|pre|article|table|br|h[1-6])\b", raw[:20000], re.I):
    import html as _html
    raw = "<html><body><article><pre>" + _html.escape(raw) + "</pre></article></body></html>"


def opt(name):
    """A bare "sphinx"-style flag, or the value of a "gist=DIR"-style one."""
    if name in opts:
        return True
    for o in opts:
        if o.startswith(name + "="):
            return o[len(name) + 1:]
    return False


# Real code-fence languages. Whatever else lands on a fence is a CSS class the
# source leaked through pandoc, not a language: "language-cpp" is Prism's raw
# class (learncpp puts it on terminal output as readily as on code), "verbatim"
# is LaTeX2HTML's, "chroma" is Hugo's. Such a label is worse than none, because
# the reader's highlighter believes it, so the fence keeps the block and drops
# the label. Same allow-list idea as epub_build.sh, which already does this for
# the epub path; the tail of the list is the SyntaxHighlight lexers the OSDev
# wiki actually uses, which the epub list did not need.
_LANGS = set("""
c cpp c++ cc cxx h hpp cs csharp objc rust rs python py py3 js javascript jsx mjs ts
typescript tsx json json5 jsonc sh bash zsh shell console shell-session sh-session
shellsession terminal doscon bat batch powershell ps1 java kotlin kt go golang lua ruby
rb perl pl php swift scala r matlab octave html xhtml xml svg css scss sass less styl
yaml yml toml ini cfg conf sql haskell hs ocaml ml sml fsharp fs asm nasm gas x86asm
armasm mips llvm diff patch udiff make makefile cmake meson ninja dockerfile docker text
plaintext plain txt none nohighlight ada d dart nim mermaid wgsl glsl hlsl elixir ex erlang clojure clj lisp elisp
scheme racket vim viml vimscript proto protobuf graphql gql markdown md rst tex latex
bibtex verilog systemverilog vhdl gdb ld linker-script nginx apache groovy gradle tcl
awk sed regex ebnf bnf abnf pseudocode
cobol dts fortran modula2 nix objdump pascal vbnet vbscript winbatch zig
pycon python3 ipython ipython3 pytb py3tb irb rbcon kconfig devicetree qmp hmp
coq gallina isabelle agda lean idris ql asciidoc smt smt2 smtlib properties justfile
hcl terraform tf
""".split())

# A language name that means "no highlighting": Sphinx writes highlight-none
# for a literal block, Hugo and Rouge write "plaintext"/"text" for real plain
# text. The first is the absence of a declaration and must not become a label
# ("``` none" tells the reader nothing and is not a language); the second is a
# declaration and is kept.
_NOLANG = {"none", "default", "nohighlight", "auto"}


# Lexer names that are a real language under another name. Pygments has one
# lexer for a Python file and another for an interpreter session ("pycon",
# ">>> " prompts) and Sphinx's default is "python3"; the viewer highlights by
# tree-sitter parser name, which knows all three only as "python".
_LANG_ALIAS = {"pycon": "python", "python3": "python", "py3": "python",
               "ipython": "python", "ipython3": "python", "c++": "cpp",
               # VS Code grammar names (giallo, Shiki) and Prism's name for HTML
               "shellscript": "bash", "markup": "html",
               "pycon3": "python", "mysql": "sql", "cmd": "bat"}


def fence_lang(info):
    """The language a fence should carry, or "" for a bare fence. Always
    lowercased: Ghost and Hugo leak the author's "language-C", and a reader's
    highlighter is not obliged to know that "C" is "c" (the rest of the library
    writes it lowercase, so an uppercase label would also read as a different
    language to a grep over the cache)."""
    low = info.lower()
    lang = info
    for prefix in ("language-", "lang-"):   # Prism / GitBook's raw class
        if low.startswith(prefix):
            lang = info[len(prefix):]
            break
    lang = _LANG_ALIAS.get(lang.lower(), lang.lower())
    if lang not in _LANGS and "+" in lang:
        # Pygments' template lexers, "yaml+jinja", "html+django": the
        # document is the first language (34 Ansible playbooks on one page
        # came out unlabelled)
        lang = _LANG_ALIAS.get(lang.split("+")[0], lang.split("+")[0])
    return lang if lang in _LANGS else ""


# Block-level content a GFM pipe-table cell cannot hold. A table with any of
# these in a cell is not a data grid in markdown's sense, so it is unwrapped
# to its cells' blocks (see flatten_tables).
_CELL_BLOCK = ["pre", "ul", "ol", "dl", "blockquote", "table", "hr", "figure",
               "h1", "h2", "h3", "h4", "h5", "h6"]

# An icon drawn as an inline <svg>, alone in a table cell, IS the cell's
# value: docs.sel4.systems marks "supported" in its hardware table with a
# Heroicons check mark and nothing else, so all 41 board rows shipped with
# three empty columns. An svg has no text to keep, so the glyph is recovered
# from the icon's own path data; an icon this table does not know falls back
# to its aria-label / <title>, and to nothing when it has neither.
_ICON_PATH = {"m4.5 12.75 6 6 9-13.5": "\u2713",       # heroicons check
              "M6 18 18 6M6 6l12 12": "\u2717"}        # heroicons x-mark


def icon_text(svg):
    for path in svg.find_all("path"):
        g = _ICON_PATH.get(" ".join((path.get("d") or "").split()))
        if g:
            return g
    title = svg.find("title")
    return (svg.get("aria-label") or (title.get_text(strip=True) if title else "")).strip()


def cell_inline(c, into, s):
    """Move a cell's content into `into` (a new <td>/<th>, or a <p>) as ONE
    line of inline markup, which is all a pipe-table cell can hold.

    The cell used to be rebuilt from its bare text runs joined by spaces, which
    kept the links and nothing else: every inline `code`, bold, emphasis and
    sub/superscript in a table was lost and a space appeared before the
    punctuation that followed one ("ignored if NULL ." for "ignored if `NULL`."
    on 150 rows of four docs.sel4.systems API pages, the bold level numbers of
    the Testing Handbook's zeroization table, a KaTeX header written three
    times over as "( n n n )" on studyplan.dev). So the inline children travel
    as they are; only what cannot sit on one line is changed: a <br> or a
    paragraph boundary becomes a space, and a block wrapper (<p>, <div>) is
    unwrapped."""
    for svg in c.find_all("svg"):
        if svg.find_parent("svg") is None:
            svg.replace_with(NavigableString(icon_text(svg)))
    for w in c.find_all("wbr"):
        w.decompose()     # a word-break hint: no character at all
    c.smooth()
    for br in c.find_all("br"):
        # an identifier the source broke after one of its underscores
        # ("IMAGE_DLLCHARACTERISTICS_<br>DYNAMIC_BASE", the PE spec's cells)
        # is one identifier again
        pv, nx = br.previous_sibling, br.next_sibling
        if type(pv) is NavigableString and type(nx) is NavigableString and \
                re.search(r"\w_\s*$", str(pv)) and re.match(r"\s*\w", str(nx)):
            pv.replace_with(NavigableString(str(pv).rstrip()))
            nx.replace_with(NavigableString(str(nx).lstrip()))
            br.decompose()
            continue
        br.replace_with(NavigableString(" "))
    for a in c.find_all("a", href=True):
        # a bare URL in a cell is written as the autolink it reads as,
        # "<https://...>", not "[https://...](https://...)" (pandoc gives the
        # long form to any link with a class); one already between literal
        # angle brackets keeps the long form
        prev = a.previous_sibling
        if a.get("class") and a.get_text() == a["href"] and not (
                type(prev) is NavigableString and str(prev).rstrip().endswith("<")):
            del a["class"]
    if opt("sphinx"):
        # docutils cells hold paragraphs; the site shows each on its own line
        # of the cell, which GFM can only write as "<br>"
        tops = [k for k in c.children if getattr(k, "name", None) or str(k).strip()]
        for a_, b_ in zip(tops, tops[1:]):
            if getattr(a_, "name", None) in ("p", "div") and \
                    getattr(b_, "name", None) in ("p", "div") and \
                    a_.get_text(strip=True) and b_.get_text(strip=True):
                b_.insert_before(raw_md(s, "<br>"))
    for blk in c.find_all(["p", "div", "li", "center", "section", "ul", "ol",
                           "figure", "figcaption"]):
        blk.insert_before(NavigableString(" "))
        blk.insert_after(NavigableString(" "))
        blk.unwrap()
    for k in list(c.children):
        into.append(k.extract())
    # the padding spaces above must not survive as a gap before punctuation
    # or as leading/trailing space inside the cell
    for t in list(into.find_all(string=True)):
        if type(t) is not NavigableString or t.find_parent(["code", "pre"]):
            continue
        # (not \\s: a no-break space is the author's, "(base,&nbsp;to)")
        txt = re.sub(r"[ \t\r\n\f]+", " ", str(t))
        prev, nxt = t.previous_sibling, t.next_sibling
        if prev is None and t.parent is into:
            txt = txt.lstrip()
        if nxt is None and t.parent is into:
            txt = txt.rstrip()
        if txt != str(t):
            if txt:
                t.replace_with(NavigableString(txt))
            else:
                t.extract()
    # ", <br>" and "</p> <p>" leave two adjacent text nodes: "x , y"
    into.smooth()
    for t in list(into.find_all(string=True)):
        if type(t) is NavigableString and not t.find_parent(["code", "pre"]):
            txt = re.sub(r"[ \t\n]{2,}", " ", str(t))
            if txt != str(t):
                t.replace_with(NavigableString(txt))
    # the cell's own edges, after smoothing (pandoc pads the column for a
    # trailing space and then trims it: one column too wide)
    # (a no-break space at the very edge of a cell, or an empty span of
    # them, is padding: MediaWiki's "dom &nbsp; &nbsp;" cell)
    for end in (0, -1):
        while into.contents:
            t = into.contents[end]
            if getattr(t, "name", None) == "span" and t.find(True) is None and \
                    not t.get_text().strip(" \t\n\u00a0"):
                t.extract()
                continue
            if type(t) is not NavigableString:
                break
            txt = str(t).lstrip(" \t\n\u00a0") if end == 0 else str(t).rstrip(" \t\n\u00a0")
            if txt:
                t.replace_with(NavigableString(txt))
                break
            t.extract()


def cell_blocks(c, s):
    """A cell's content as a list of block elements, for a table that is
    being unwrapped: block children as they are, each run of loose inline
    content in a <p> of its own, a header cell's text in bold."""
    out, run = [], None
    block = set(_CELL_BLOCK) | {"p", "div", "section", "center", "details"}
    for k in list(c.children):
        nm = getattr(k, "name", None)
        if nm in block:
            run = None
            out.append(k.extract())
            continue
        if run is None:
            if nm is None and not str(k).strip():
                k.extract()
                continue
            run = s.new_tag("p")
            out.append(run)
        run.append(k.extract())
    if c.name == "th":
        for p in out:
            if p.name == "p" and p.get_text(strip=True) and p.find("strong") is None:
                st = s.new_tag("strong")
                for k in list(p.children):
                    st.append(k.extract())
                p.append(st)
    return [b for b in out if b.name != "p" or b.get_text(strip=True) or b.find(["img", "svg"])]


def table_rows(table):
    """The table's rows as (row-is-a-header-row, cells, row element), in
    document order. A row is normally a <tr>, but a <thead> may hold its cells
    with no <tr> around them at all - which is exactly what fasterthanli.me
    serves, and lxml keeps it that way - and then find_all("tr") never sees the
    header cells and the whole header is DROPPED: all six tables in the packer
    book shipped with a blank header line, so the ELF relocation tables lost
    the "Calculation" column that makes "S + A - P" readable, and a CPU history
    table lost "Year | Model | Pins | Data width | Address width | Address
    space". So a <thead>/<tbody>/<tfoot> holding cells directly is a row too."""
    out = []
    for el in table.find_all(["tr", "thead", "tbody", "tfoot"]):
        if el.find_parent("table") is not table:
            continue
        if el.name == "tr":
            if el.find_parent("tr") is not None:
                continue
            cells = [x for x in el.find_all(["td", "th"]) if x.find_parent("tr") is el]
            out.append((el.find_parent("thead") is not None, cells, el))
        else:
            cells = el.find_all(["td", "th"], recursive=False)
            if cells:
                out.append((el.name == "thead", cells, el))
    return out


def grid(table):
    """The table's cells as a rectangular grid with colspan/rowspan expanded:
    (row-is-in-thead, [(cell, tag name) per column]). Ignoring the spans slid
    every later value one column left (the IDT vector table read "No" under
    Type) and left every row after the first of a rowspan block empty (the SIB
    table in X86-64 Instruction Encoding). A rowspan repeats its cell down the
    rows it covers; a colspan keeps its value in the first column it covers and
    pads the rest, so the columns line up with their headers without the text
    being printed twice. A pad carries the name of the cell it pads, because
    pandoc reads a row that mixes <th> and <td> as a body row and then prints
    an empty header above it, which is precisely what a spanning header cell
    would produce."""
    out = []
    carry = {}  # column -> [rows still to fill, entry to repeat there]
    for hdr, cells, r in table_rows(table):
        row, i, col = [], 0, 0
        while True:
            if col in carry:
                left, entry = carry.pop(col)
                row.append(entry)
                if left > 1:
                    carry[col] = [left - 1, entry]
                col += 1
                continue
            if i >= len(cells):
                break
            c = cells[i]
            i += 1

            def span(name, c=c):
                try:
                    return min(max(int(c.get(name, 1)), 1), 64)
                except (TypeError, ValueError):
                    return 1
            cs, rs = span("colspan"), span("rowspan")
            for k in range(cs):
                entry = (c if k == 0 else None, c.name)
                row.append(entry)
                if rs > 1:
                    carry[col] = [rs - 1, entry]
                col += 1
        # a rowspan started further right than this row's own cells reach
        while col <= max(carry, default=-1):
            if col in carry:
                left, entry = carry.pop(col)
                row.append(entry)
                if left > 1:
                    carry[col] = [left - 1, entry]
            else:
                row.append((None, "td"))
            col += 1
        out.append((hdr, row))
    # A column in which no cell starts is only the far half of colspans
    # (a Google-Docs table drawn on a 6-column grid with every value spanning
    # three of them printed five empty columns): it goes, so each value
    # keeps one column.
    width = max((len(r) for _, r in out), default=0)
    keep = [j for j in range(width)
            if j == 0 or any(j < len(r) and r[j][0] is not None for _, r in out)]
    if len(keep) < width:
        out = [(h, [r[j] for j in keep if j < len(r)]) for h, r in out]
    return out


def table_is_data(table, rows):
    """None for a table that is a layout device and must be unwrapped to its
    blocks; otherwise the list of (row, <pre>) for each full-width row whose
    multi-line listing has to be printed between two halves of the table.

    Layout: one column; or a cell holding something no table row can carry
    in any form - a heading, a quote, another table, a figure, a rule, a
    definition list, a multi-line listing that shares its row with other
    cells, or a list whose items are themselves blocks."""
    # (columns that hold something: a picture column emptied by a mode that
    # drops images, OSDev's book cover beside each book's rows, is none)
    def _filled_cols():
        g_ = grid(table)
        w_ = max((len(r) for _h, r in g_), default=0)
        return sum(1 for j in range(w_) if any(
            j < len(r) and r[j][0] is not None and
            (r[j][0].get_text(strip=True) or r[j][0].find(["img", "svg", "picture"]) is not None)
            for _h, r in g_))
    if max((len(cells) for _h, cells, _r in rows), default=0) <= 1 or _filled_cols() <= 1:
        # ... except a one-column table a markdown author wrote: a <thead>
        # header cell over body rows and no block anywhere (Hugo/goldmark's
        # payload layout tables on rog3rsm1th: a stack of rows is the point)
        if not (len(rows) >= 2 and (any(h for h, _c, _r in rows) or
                                    (rows[0][1] and all(c.name == "th" for c in rows[0][1]))) and
                table.find("img") is None and
                any(not h for h, _c, _r in rows[1:]) and
                table.find(_CELL_BLOCK + ["p", "div"]) is None):
            return None
    # no header, and every filled cell a column of several paragraphs: page
    # layout (the Python index's table.contentstable of "biglink" entries)
    if "contentstable" in (table.get("class") or []):
        return None
    filled = [c for _h, cells, _r in rows for c in cells if c.get_text(strip=True)]
    if filled and table.find("th") is None and all(
            len(c.find_all("p", recursive=False)) >= 2 for c in filled):
        return None
    mine = [b for b in table.find_all(_CELL_BLOCK) if b.find_parent("table") is table]
    splits = []
    for b in mine:
        if b.name in ("ul", "ol"):
            if b.find(["pre", "table", "blockquote", "dl", "h1", "h2", "h3",
                       "h4", "h5", "h6", "figure"]):
                return None
            continue
        if b.name == "figure":
            # a picture and its caption fit a cell (docutils figures in a
            # list-table)
            if b.find(_CELL_BLOCK):
                return None
            continue
        if b.name != "pre" or b.find_parent(["ul", "ol"]) is not None:
            return None
        text = b.get_text().strip("\n")
        if "\n" not in text:
            continue
        row = next(((cells, r) for _h, cells, r in rows
                    if any(b in c.descendants for c in cells)), None)
        if row is None:
            return None
        cells, r = row
        if any(c.get_text(strip=True) for c in cells if b not in c.descendants):
            return None
        splits.append((r, b))
    return splits


def flatten_tables(el, s):
    """Make every table something pandoc's gfm writer can write. It has two
    outputs for a table: a pipe table, whose cells hold one line of inline
    markup, and (with raw HTML off) the bare word "[TABLE]" for anything else,
    which discards the whole table.

    A table with block content in a cell (a listing, a list, a quote, a
    heading, another table), or with only one cell, is not a grid of values
    but a layout device: MediaWiki's boxed "Exercises" (all 17 on the
    Typeclassopedia), DocBook's question/answer table (every valgrind FAQ
    entry), a one-cell note box. It used to be linearised row by row to bare
    text with each <pre> hoisted below, so a numbered list of exercises with
    its code samples became one run-on sentence followed by a pile of
    fences. It is unwrapped instead: each cell's blocks, in reading order,
    exactly as they were, a header cell in bold.

    Any other table is rebuilt as a strict grid (spans expanded, the header
    folded to one row) whose cells keep their inline markup (cell_inline).
    The <caption> is kept as a bold line above.

    A DATA table stays a table even when a cell holds a small block
    (table_is_data): the v4l2 struct tables of the kernel's media pages have
    a three-row listing in a full-width row, and unwrapping the table for it
    printed "__u32", "`version`" and "Version number." as three paragraphs
    per field. There a list in a cell is written inline ("• a • b"), a
    one-line <pre> as a code span, and a full-width row holding a listing
    ends the table, prints the fence, and starts the table again."""
    for table in [t for t in el.select("table") if t.find_parent("table") is None]:
        # A small data table nested in a cell of a data table (OSDev's PS/2
        # command table: the LED-state bits inside the "Data Byte/s" cell)
        # cannot be a table inside a pipe cell: it is written inline, its
        # cells " / ", its rows "; " ("Bit / Use; 0 / ScrollLock; ...").
        for inner in [t for t in table.find_all("table") if t.find_parent("table") is table]:
            if inner.find("table") is not None or inner.find(_CELL_BLOCK + ["p", "div"]) is not None:
                continue
            irows = [[" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["td", "th"])]
                     for tr in inner.find_all("tr")]
            irows = [r for r in irows if any(r)]
            if not irows or max(len(r) for r in irows) < 2:
                continue
            text = "; ".join(" / ".join(r) for r in irows)
            nxt = inner.next_sibling
            while nxt is not None and getattr(nxt, "name", None) is None and not str(nxt).strip():
                nxt = nxt.next_sibling
            if nxt is not None and (getattr(nxt, "name", None) or str(nxt).strip()):
                text += ";"
            inner.replace_with(NavigableString(" " + text + " "))
        div = s.new_tag("div")
        cap = table.find("caption")
        if cap and cap.find_parent("table") is table:
            cap.extract()
            if cap.get_text(strip=True):
                p = s.new_tag("p"); st = s.new_tag("strong")
                cell_inline(cap, st, s); p.append(st); div.append(p)
        rows = table_rows(table)
        ncells = sum(len(cells) for _h, cells, _r in rows)
        data = table_is_data(table, rows)
        if data is None or ncells <= 1:
            for _hdr, cells, _r in rows:
                for c in cells:
                    for b in cell_blocks(c, s):
                        div.append(b)
        else:
            # (data is the list of full-width listing rows that split it)
            for lst in [x for x in table.find_all(["ul", "ol"])]:
                n = 0
                if len(lst.find_all("li")) < 2:
                    continue    # one item (a one-term definition): no marker
                for li in lst.find_all("li"):
                    if li.find_parent(["ul", "ol"]) is not lst:
                        continue
                    n += 1
                    li.insert(0, NavigableString(
                        "\u2022 " if lst.name == "ul" else "%d. " % n))
            for pre in table.find_all("pre"):
                if any(pre is x for _r, x in data):
                    continue
                code = s.new_tag("code")
                code.string = " ".join(pre.get_text().split())
                pre.replace_with(code)
            done = {}

            def cell(c, name):
                # grid() hands the same source cell back once per row a
                # rowspan covers (and a folded header may use one twice), and
                # cell_inline empties it, so render once and copy.
                nc = s.new_tag(name)
                if c is None:
                    return nc
                if id(c) not in done:
                    tmp = s.new_tag("td")
                    cell_inline(c, tmp, s)
                    done[id(c)] = tmp
                for k in done[id(c)].contents:
                    nc.append(copy.copy(k))
                return nc

            splits = {id(r): x for r, x in data}
            g = grid(table)
            if g and not any(h for h, _r in g) and rows:
                # A header of several rows with no <thead> (MediaWiki writes
                # every row into <tbody>): the first row's rowspans say how
                # deep it is; when those rows are all <th> they are folded
                # like a thead (ruling 21) instead of printing the second
                # header row as a body row under the first.
                def _rs(c):
                    try:
                        return max(int(c.get("rowspan", 1)), 1)
                    except (TypeError, ValueError):
                        return 1
                depth = max((_rs(c) for c in rows[0][1]), default=1)
                if (1 < depth <= len(g) and depth < len(rows) and all(
                        cells and all(c.name == "th" for c in cells)
                        for _h, cells, _r in rows[:depth])):
                    g = [(k < depth, r) for k, (_h, r) in enumerate(g)]
            trs = [r for _h, _c, r in rows]
            head = [row for hdr, row in g if hdr]
            body = []
            for k, (hdr, row) in enumerate(g):
                if not hdr:
                    body.append((row, splits.get(id(trs[k])) if k < len(trs) else None))
            nt = s.new_tag("table")
            if head:
                # A header cell may be a <td> that only a thead CSS selector
                # made bold, and pandoc reads a row of <td> as body text and
                # then invents a BLANK header above it: all six tables in the
                # packer book shipped with an empty header row, which is how
                # the ELF relocation tables lost the "Calculation" column that
                # makes "S + A - P" readable, and how a CPU table lost
                # "Year | Model | Pins | Data width | ...". gfm has exactly one
                # header row, so fold a multi-row thead down its columns. Same
                # rule, and for the same reason, as epub_build.sh.
                folded = []
                for j in range(max(len(r) for r in head)):
                    col = [r[j] for r in head if j < len(r)]
                    # the columns a colspan pads carry its label only when a
                    # sub-header sits under them; a colspan with no second
                    # header row leaves them blank rather than repeating itself
                    sub = any(c is not None for c, _ in col)
                    seen = []
                    for r_ in head:
                        if j >= len(r_):
                            continue
                        own = r_[j][0]
                        if own is None and sub:
                            # under a colspan: the spanning cell is the
                            # nearest real cell to the left in its own row
                            # ("Build Profile" over debug | default |
                            # release: only the first column used to get it)
                            k_ = j
                            while k_ > 0 and r_[k_][0] is None:
                                k_ -= 1
                            own = r_[k_][0]
                            if own is not None and own.get("colspan") in (None, "1"):
                                own = None
                        if own is None:
                            continue
                        if not any(own is x for x in seen):
                            seen.append(own)
                    if len(seen) == 1 and not (seen[0] is col[0][0] or sub):
                        seen = []
                    folded.append(seen)
                nr = s.new_tag("tr")
                for seen in folded:
                    nc = s.new_tag("th")
                    for k, c in enumerate(seen):
                        part = cell(c, "th")
                        if k and nc.contents and part.contents:
                            nc.append(NavigableString(" "))
                        for x in list(part.contents):
                            nc.append(x.extract())
                    nr.append(nc)
                if nr.find(True):
                    nt.append(nr)
            head_row = nt.find("tr")
            for row, listing in body:
                if listing is not None:
                    # the table so far, the listing, a fresh table (its
                    # header repeated, as fc_tables does per segment)
                    if nt.find("td") is not None or head_row is None:
                        if nt.find("tr") is not None:
                            div.append(nt)
                    own = next((c for c, _n in row if c is not None), None)
                    for b in (cell_blocks(own, s) if own is not None else [listing]):
                        div.append(b)
                    nt = s.new_tag("table")
                    if head_row is not None:
                        nt.append(copy.copy(head_row))
                    continue
                # Every cell of the row holding the same number of <br>
                # lines, line k of one cell beside line k of the next
                # (learncpp's string-function table: "+<br>substr()" next to
                # "Concatenates two strings<br>Returns a substring"): the
                # row is that many rows the author stacked in one.
                def _parts(c):
                    if c is None or c.find(_CELL_BLOCK + ["p", "div"]) is not None:
                        return None
                    out_ = [[]]
                    for k in c.children:
                        if getattr(k, "name", None) == "br":
                            out_.append([])
                        else:
                            out_[-1].append(k)
                    while out_ and not "".join(str(x) for x in out_[-1]).strip():
                        out_.pop()
                    return out_
                real = [c for c, _n in row if c is not None]
                pts = [_parts(c) for c in real]
                if mode != "mediawiki" and len(real) >= 2 and len({id(c) for c in real}) == len(real) and \
                        all(p is not None for p in pts) and len({len(p) for p in pts}) == 1 and \
                        len(pts[0]) >= 2 and all(
                            BeautifulSoup("".join(str(x) for x in seg), "html.parser").get_text().strip()
                            for p in pts for seg in p):
                    for k in range(len(pts[0])):
                        nr = s.new_tag("tr")
                        for c, name in row:
                            if c is None:
                                nr.append(s.new_tag(name))
                                continue
                            tmp = s.new_tag(name)
                            for x in pts[real.index(c)][k]:
                                tmp.append(copy.copy(x))
                            out = s.new_tag(name)
                            cell_inline(tmp, out, s)
                            nr.append(out)
                        nt.append(nr)
                    continue
                nr = s.new_tag("tr")
                for c, name in row:
                    nr.append(cell(c, name))
                if nr.find(True):
                    nt.append(nr)
            if nt.find("td") is not None or (not data and nt.find("th") is not None):
                div.append(nt)
        table.replace_with(div)


# A permalink glyph: the anchor beside a heading that every static-site
# generator hangs there. Sphinx uses U+00B6 with title="Permalink to this
# headline" (580 of them in the kernel-labs book, shipped as a visible
# "[¶](#x "Permalink to this headline")" on every heading line), mkdocs-material
# and Hugo use a link symbol or a literal "#". drop_empty_links cannot see them
# because the glyph IS text, so match the glyph plus the generator's own class
# or title - never a bare "#" that is part of a sentence.
_PERMA_GLYPH = {"¶", "§", "#", "\U0001f517", "∞", "⚓", "⚭"}
_PERMA_CLASS = {"headerlink", "anchor", "anchor-link", "permalink", "hash-link",
                "header-link", "heading-link", "anchorjs-link", "md-content__button"}


def drop_permalinks(el):
    """Remove the permalink anchor beside a heading. Returns the count."""
    n = 0
    for a in el.find_all("a", href=True):
        txt = a.get_text(strip=True)
        # (an icon-font glyph is a private-use character: Font Awesome's
        # U+F0C1 chain on sphinx_rtd_theme and QEMU's pages)
        if txt not in _PERMA_GLYPH and not (len(txt) == 1 and "\ue000" <= txt <= "\uf8ff"):
            continue
        cls = set(a.get("class") or [])
        title = (a.get("title") or "").lower()
        if (cls & _PERMA_CLASS or title.startswith("permalink")
                or a.get("href", "").startswith("#")
                and a.find_parent(["h1", "h2", "h3", "h4", "h5", "h6"]) is not None):
            a.decompose()
            n += 1
    return n


def undo_cf_email(el):
    """Cloudflare's Email Address Obfuscation replaces anything that looks like
    an address with <a class="__cf_email__" data-cfemail="HEX">[email protected]</a>,
    and it does it inside listings too, so on a technical site it is not a
    privacy feature but silent corruption of the article: `cargo add
    enumflags2@0.6` became `cargo add [email protected]`, a gdb dump's
    `<change_number@got.plt>` was destroyed ten times in one chapter, and a
    hexdump lost the ASCII column of the line holding `.@.8...@`. The attribute
    is the plaintext XORed with its own first byte, so put the author's text
    back. Also covers the "email-protection#HEX" href form and the
    /cdn-cgi/l/email-protection script the page loads to do the same job."""
    n = 0
    for a in el.select(".__cf_email__[data-cfemail]"):
        h = a["data-cfemail"]
        try:
            b = bytes.fromhex(h)
        except ValueError:
            continue
        a.replace_with(NavigableString("".join(chr(c ^ b[0]) for c in b[1:])))
        n += 1
    for a in el.select('a[href*="/cdn-cgi/l/email-protection#"]'):
        h = a["href"].split("#", 1)[1]
        try:
            b = bytes.fromhex(h)
        except ValueError:
            continue
        a.replace_with(NavigableString("".join(chr(c ^ b[0]) for c in b[1:])))
        n += 1
    for sc in el.select('script[src*="/cdn-cgi/scripts/"][src*="email-decode"]'):
        sc.decompose()
    return n


def normalise_verbatim(el, s):
    """<xmp> (and its siblings <listing> and <plaintext>) is the pre-HTML4 way
    of writing a preformatted block. It is deprecated, so pandoc's HTML reader
    has no rule for it and folds the content into the surrounding prose: astra
    chapter 5's ten-line SQL example shipped as one run-on line. The element
    means exactly what <pre> means, so say so."""
    n = 0
    for x in el.find_all(["xmp", "listing", "plaintext"]):
        pre = s.new_tag("pre")
        code = s.new_tag("code")
        code["data-code"] = "1"   # an attribute pandoc cannot write in gfm, so
        code.string = x.get_text()  # the block fences without a bogus label
        pre.append(code)
        x.replace_with(pre)
        n += 1
    return n


def code_block(text, lang, s):
    """<pre><code class="language-X">, the shape pandoc fences. With no
    language, data-code is an attribute pandoc cannot write in gfm, so the
    fence comes out bare instead of the block coming out INDENTED (which is
    what pandoc does with an attribute-less <pre>, losing the "this is
    verbatim" signal and shifting every line four columns)."""
    pre, code = s.new_tag("pre"), s.new_tag("code")
    if lang and lang.lower() not in _NOLANG:
        code["class"] = "language-" + lang.lower()
    else:
        code["data-code"] = "1"
    code.string = text
    pre.append(code)
    return pre


def absolutise(el, page_url):
    """Resolve every relative reference against the page's own URL. Only the
    mediawiki mode used to do this, so a content-mode site that writes its
    images relative shipped "![Fig 1](/wp-content/.../slab-layout.png)": a dead
    link that also READS as an absolute path on the reader's own filesystem."""
    for attr in ("href", "src", "poster", "data"):
        for t in el.find_all(attrs={attr: True}):
            v = t.get(attr) or ""
            if v.startswith(("data:", "mailto:", "javascript:", "#", "tel:")) or not v.strip():
                continue    # (an empty target is no link to this page)
            if re.match(r"[A-Za-z][A-Za-z0-9+.\-]*://", v):
                continue  # already absolute: urljoin would also NORMALISE it,
                          # and it silently dropped the empty fragment off a
                          # link the author wrote as "https://wandbox.org/#"
            t[attr] = urljoin(page_url, v)
    for t in el.find_all(attrs={"srcset": True}):
        parts = []
        for cand in t["srcset"].split(","):
            cand = cand.strip()
            if not cand:
                continue
            bits = cand.split(None, 1)
            parts.append(" ".join([urljoin(page_url, bits[0])] + bits[1:]))
        t["srcset"] = ", ".join(parts)


# Characters typed in Microsoft's Symbol font arrive as private-use code
# points, U+F000 + the font's own code: Intel's manual writes the angle
# brackets of the XRSTOR_INFO tuple that way, and without the font they are
# two blank boxes (xrstor, xrstors, xsaveopt, xsaves on felixcloutier.com).
# Only the pairs actually met are mapped.
_SYMBOL_FONT = {"\uf0e1": "\u27e8", "\uf0f1": "\u27e9"}


def symbol_font(el):
    for t in el.find_all(string=True):
        if type(t) is NavigableString and any(c in t for c in _SYMBOL_FONT):
            new = str(t)
            for a, b in _SYMBOL_FONT.items():
                new = new.replace(a, b)
            t.replace_with(NavigableString(new))


def literal_backticks(el, s):
    """Text the author typed between backticks on a page that is not
    markdown ("just doing `make` should build") is escaped by pandoc to
    "\\`make\\`". The author meant a code span and the escaped form reads as
    noise, so a balanced pair inside one text node becomes one."""
    rx = re.compile(r"`([^`\s](?:[^`\n]*[^`\s])?)`")
    for t in el.find_all(string=True):
        if type(t) is not NavigableString or "`" not in t:
            continue
        if t.find_parent(["pre", "code", "kbd", "samp", "tt", "script", "style"]):
            continue
        parts = rx.split(str(t))
        if len(parts) < 3 or "`" in "".join(parts[0::2]):
            continue
        for i, part in enumerate(parts):
            if i % 2:
                code = s.new_tag("code")
                code.string = part
                t.insert_before(code)
            elif part:
                t.insert_before(NavigableString(part))
        t.extract()


def protect_backslashes(el):
    """Double every backslash that precedes ASCII punctuation in a text node.

    pandoc's gfm writer reads a backslash followed by punctuation in TEXT as a
    pair it has already escaped: it writes "\\\\" for the two characters and
    the second one is gone. `48\\%)` came out as `48\\\\)`, the escaping
    example `\\$` lost its `$` (which is why the docbook opt used to do this
    for the Bash guide alone), and it cost 9 command lines on the
    Typeclassopedia, 39 on a Fortinet write-up and a LaTeX snippet on
    hammertux. Doubling the backslash makes the pair "\\\\" + the character,
    which pandoc writes through and markdown reads as the author's backslash
    followed by the author's character. Verbatim contexts are written without
    escaping and are left alone."""
    esc = re.compile(r'\\(?=[!-/:-@\[-`{-~])')
    for t in el.find_all(string=True):
        if type(t) is not NavigableString or "\\" not in t:
            continue
        if t.find_parent(("pre", "code", "kbd", "samp", "tt", "var", "script",
                          "style", "math", "annotation")):
            continue
        new = esc.sub(r"\\\\", str(t))
        if new != str(t):
            t.replace_with(NavigableString(new))


def cell_icons(el):
    """An icon alone in a table cell becomes the glyph it draws (see
    _ICON_PATH); it has to happen before the generic rule that drops every
    inline <svg>."""
    for svg in el.select("td svg, th svg"):
        cell = svg.find_parent(["td", "th"])
        if svg.find_parent("svg") is None and not cell.get_text(strip=True):
            g = icon_text(svg)
            if g:
                svg.replace_with(NavigableString(g))


def unlink_headings(el, s):
    """A heading that is a link to itself, and a link drawn around a heading.

    mdBook, GitBook and Hugo's anchor themes wrap a heading's whole text in
    <a class="header" href="#its-own-id">, which pandoc writes as
    "# [Title](#title)": a link to the line the reader is already on, on every
    heading of the book. And a blog that makes its post title clickable from
    the outside, <a href><h1>Title</h1></a> (blog.ret2.io), is a block inside
    an inline: pandoc writes the heading and then an EMPTY "[](url)" for the
    link. In both the words are the heading and the link is chrome."""
    for h in el.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        kids = [k for k in h.children
                if getattr(k, "name", None) or str(k).strip()]
        if len(kids) == 1 and getattr(kids[0], "name", None) == "a":
            href = kids[0].get("href") or ""
            # ... or to the page it is on (a blog's clickable post title:
            # nullprogram, Hugo list templates), compared without scheme,
            # fragment or trailing slash
            # (the host case-blind: "Rog3rSm1th.github.io")
            norm = lambda u: re.sub(r"^[^/]+", lambda m: m.group().lower(),
                                    re.sub(r"^https?://", "", u.split("#")[0])).rstrip("/")
            if href.startswith("#") or (base and href and norm(urljoin(base, href)) == norm(base)):
                kids[0].unwrap()
    # The same link around only PART of the heading: old Sphinx links the
    # module name in "28.8. abc - Abstract Base Classes" to #module-abc, the
    # id of the section the heading opens.
    for h in el.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        own = {h.get("id")} | {p_.get("id") for p_ in h.parents} | \
            {t.get("id") for t in h.find_all(id=True)}
        prev = h.find_previous_sibling()
        if prev is not None and prev.name in ("span", "a") and not prev.get_text(strip=True):
            own.add(prev.get("id"))
        for a in h.find_all("a", href=True):
            if a["href"].startswith("#") and a["href"][1:] in own:
                a.unwrap()
    for a in el.find_all("a"):
        kids = [k for k in a.children
                if getattr(k, "name", None) or str(k).strip()]
        if kids and all(getattr(k, "name", None) in ("h1", "h2", "h3", "h4", "h5", "h6")
                        for k in kids):
            a.unwrap()
            continue
        # A card: one link drawn around a block holding a heading and its
        # description (docs.docker.com's div.card > a.card-link). pandoc
        # wrote an empty "[](url)" above a heading that lost its link; the
        # link belongs on the heading's words.
        hs = a.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        if a.get("href") and len(hs) == 1 and hs[0].get_text(strip=True) and \
                hs[0].find("a") is None and a.find_parent(["h1", "h2", "h3", "h4", "h5", "h6"]) is None:
            inner = s.new_tag("a", href=a["href"])
            for k in list(hs[0].children):
                inner.append(k.extract())
            hs[0].append(inner)
            a.unwrap()
            continue
        # A lightbox: <a href=full-size><div><picture><img></picture></div>
        # </a> (Substack, Webflow). The <div> is a block inside the link, so
        # pandoc writes an empty "[](full-size)" and then the image on its
        # own. Without the wrappers it is one linked image.
        if a.find("img") is not None and not a.get_text(strip=True):
            for w in a.find_all(["div", "picture", "figure", "span"]):
                if w.name == "picture":
                    for src_ in w.find_all("source"):
                        src_.decompose()
                w.unwrap()


_INLINE_WRAP = ["a", "strong", "b", "em", "i", "u", "span"]


def kbd_code(el):
    """<kbd> is a key name: a code span (ruling 16). A compound key
    (<kbd><kbd>Ctrl</kbd>-<kbd>D</kbd></kbd>, docutils) keeps one span per key
    and the separators between them as text. A <kbd> inside code stays text
    of that code; an aria-hidden shortcut hint (search boxes) is chrome."""
    for k in el.find_all("kbd"):
        if k.parent is None:
            continue
        if k.get("aria-hidden") == "true":
            k.decompose()
            continue
        if k.find_parent(["code", "pre", "samp"]) is not None:
            continue
        if k.find("kbd") is not None:
            k.unwrap()
            continue
        k.name = "code"
        k.attrs = {}


def tidy_inline(el, s):
    """Inline markup that pandoc can only write wrongly.

    Whitespace at the EDGE of an emphasis or link element. Markdown cannot
    open emphasis before a space or close it after one, so
    <strong>Stack Pivoting:&nbsp;</strong>When is written "**Stack Pivoting: **
    When" with a "**" that never closes (21 on one deepwatch post), and a link
    whose text ends in a space - what is left of "Link to demo <svg/>" once
    the icon is gone - is written "[Link to demo ](url)". The space belongs
    outside the element, where it means the same thing.

    <cite> has no markdown form and pandoc drops the element but keeps the
    text, so a title set in italics by the browser (Sphinx writes every
    :title: role and unresolved reference this way) lost its emphasis.

    <sup> around a trademark sign or an ordinal suffix is typography, not a
    superscript: pandoc's "Intel^(®) 64" (214 pages of the x86 reference) and
    "31^(st)" read as code. A superscript that carries meaning (2<sup>n</sup>)
    keeps pandoc's 2^(n)."""
    for c in el.find_all("cite"):
        c.name = "em"
    # A sentence in italics with links in it, written by the editor as
    # "<em>During the recent </em><a><em>Pwn2Own</em></a><em> competition"
    # (Squarespace, thezdi): pandoc closed and reopened the emphasis around
    # every link ("*During the recent* [*Pwn2Own 2020*](u) *competition"). One
    # emphasis around the run, the links inside it.
    def _emph(n, tag):
        nm = getattr(n, "name", None)
        if nm in tag:
            return True
        if nm == "a":
            kids = [k for k in n.children if getattr(k, "name", None) or str(k).strip()]
            return len(kids) == 1 and getattr(kids[0], "name", None) in tag
        return False
    for tag in (("em", "i"), ("strong", "b")):
        for par in el.find_all(True):
            if par.name in ("pre", "code") or par.find_parent(["pre", "code"]) is not None:
                continue
            kids = list(par.children)
            i = 0
            while i < len(kids):
                if not _emph(kids[i], tag):
                    i += 1
                    continue
                j = i + 1
                while j < len(kids) and _emph(kids[j], tag):
                    j += 1
                run = kids[i:j]
                # (every piece words: Sphinx's "<a><em>dict</em></a><em>[</em>"
                # type annotations are separate emphases by design)
                if len(run) >= 2 and any(getattr(k, "name", None) == "a" for k in run) and \
                        any(getattr(k, "name", None) in tag for k in run) and \
                        all(re.search(r"\w\w", k.get_text()) for k in run):
                    w = s.new_tag(tag[0])
                    run[0].insert_before(w)
                    for k in run:
                        w.append(k.extract())
                        inner = k if k.name in tag else k.find(tag[0]) or k.find(tag[1])
                        inner.unwrap()
                i = j
    # <q>: the browser draws the quotation marks (pandoc's gfm writer loses
    # them: LWN's "<q>hacked this up</q>" lost its inner quotes)
    for q in reversed(el.find_all("q")):
        if q.find_parent(["pre", "code"]) is not None:
            continue
        inner = q.find_parent("q") is not None
        q.insert(0, NavigableString("‘" if inner else "“"))
        q.append(NavigableString("’" if inner else "”"))
        q.unwrap()
    # A link that covers only PART of an inline code element splits the span
    # (Doxygen/SFML "<code>#include &lt;<a>Clock.hpp</a>&gt;</code>" was
    # written `#include <`[`Clock.hpp`](u)`>`). The code stays one span; a
    # single link is lifted around it (generators.md bug 5), several go.
    for c in el.find_all("code"):
        if c.find_parent("pre") is not None:
            continue
        links = c.find_all("a")
        if not links:
            continue
        if len(links) == 1 and links[0].get("href"):
            # one link: it goes around the whole span ("[`From<T> for U`](u)")
            a = links[0]
            a.unwrap()
            c.wrap(s.new_tag("a", href=a["href"]))
            continue
        for a in links:
            a.unwrap()
    # U+00A0 in a heading: DocBook writes "11.&nbsp;Lackey" on every heading
    # of the valgrind manual, which a search for "11. Lackey" then misses.
    for h in el.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        # an empty <a class="anchor" id> and a newline ahead of the text
        # (Doxygen) left "#  Description", two spaces after the marker
        texts = [t for t in h.find_all(string=True) if type(t) is NavigableString]
        if texts and str(texts[0]) != str(texts[0]).lstrip():
            texts[0].replace_with(NavigableString(str(texts[0]).lstrip()))
        for t in h.find_all(string=True):
            if type(t) is NavigableString and "\u00a0" in t and t.find_parent(["code", "pre"]) is None:
                t.replace_with(NavigableString(str(t).replace("\u00a0", " ")))
    # Inline code. Two <code> elements with nothing between them are one
    # literal the source split (collabora: <code>fd</code><code> can then
    # be...</code>), which pandoc writes as two spans welded together,
    # "`fd`` can then`".
    for code in el.find_all("code"):
        if code.find_parent("code") is not None:
            code.unwrap()   # <code>fd<code> can ...</code></code>: one span
    # inline code highlighted token by token (Jekyll/Rouge's
    # <code class="language-c highlighter-rouge"><span class="n">dbgview</span>
    # <span class="p">.</span>...): pandoc wrote one span per token,
    # "`dbgview``.``reg`"; the text is the literal
    for code in el.find_all("code"):
        if code.parent is None or code.find_parent("pre") is not None:
            continue
        tags = code.find_all(True)
        if tags and all(t.name == "span" and not t.get("id") for t in tags):
            code.string = code.get_text()
    # bold inside bold (WordPress "<strong><strong>Root Cause</strong>
    # </strong>") was written "****Root Cause****"
    for b in el.find_all(["strong", "b"]):
        if b.find_parent(["strong", "b"]) is not None and b.find_parent(["pre", "code"]) is None:
            b.unwrap()
    for code in el.find_all("code"):
        if code.parent is None or code.find_parent("pre") is not None:
            continue
        nxt = code.next_sibling
        while getattr(nxt, "name", None) == "code":
            for k in list(nxt.children):
                code.append(k.extract())
            nxt.extract()
            nxt = code.next_sibling
    for sup in el.find_all("sup"):
        if sup.find(True) is None and re.fullmatch(
                r"[\u00ae\u2122\u00a9\u2120]|st|nd|rd|th|TM|\(R\)", sup.get_text().strip()):
            sup.unwrap()
            continue
        # a bracketed note reference that is a plain in-page link, <sup><a
        # href="#Footnote1">[1]</a></sup> (MyST, hand-written notes): the
        # brackets already say what it is, and pandoc's "^([[1]](#F))"
        # is what ruling 1 forbids
        kids = [k for k in sup.contents if getattr(k, "name", None) or str(k).strip()]
        if len(kids) == 1 and getattr(kids[0], "name", None) == "a" and \
                (kids[0].get("href") or "").startswith("#") and \
                re.fullmatch(r"\[[\w.-]{1,8}\]", kids[0].get_text().strip()):
            sup.unwrap()
    # An empty <span> (an icon font's hook, a click target stretched over a
    # card) writes nothing, but it hides the space before it from the edge
    # rule below: "[Link to demo ](url)".
    for sp in el.find_all("span"):
        if not sp.contents and not sp.get("id") and sp.find_parent(["pre", "code"]) is None:
            sp.decompose()
    for w in el.find_all(_INLINE_WRAP):
        if w.find_parent(["pre", "code"]) is not None:
            continue
        if w.name == "span" and w.find_parent(_INLINE_WRAP[:6]) is None:
            # a bare span writes nothing, so its edges are harmless - except
            # a trailing space with more whitespace after the span, which
            # pandoc keeps as two ("Tanguy Dubroca  - 01/09/2023")
            last = w.contents[-1] if w.contents else None
            nxt = w.next_sibling
            if type(last) is NavigableString and str(last)[-1:] == " " and \
                    type(nxt) is NavigableString and str(nxt)[:1] in (" ", "\t", "\n"):
                last.replace_with(NavigableString(str(last).rstrip(" ")))
            continue
        first = w.contents[0] if w.contents else None
        if type(first) is NavigableString:
            txt = str(first)
            cut = txt.lstrip(" \t\r\n\u00a0")
            if cut != txt and (cut or len(w.contents) > 1):
                first.replace_with(NavigableString(cut)) if cut else first.extract()
                # the author's no-break space stays one (deepwatch), moved out
                gone = txt[:len(txt) - len(cut)]
                pv = w.previous_sibling
                if not (type(pv) is NavigableString and str(pv)[-1:] in (" ", "\t", "\n") and
                        not gone.strip(" \t\r\n")):
                    w.insert_before(NavigableString("\u00a0" if gone.strip(" \t\r\n") and not gone.strip("\u00a0") else " "))
        last = w.contents[-1] if w.contents else None
        if type(last) is NavigableString:
            txt = str(last)
            cut = txt.rstrip(" \t\r\n\u00a0")
            if cut != txt and (cut or len(w.contents) > 1):
                last.replace_with(NavigableString(cut)) if cut else last.extract()
                gone = txt[len(cut):]
                sp_ = "\u00a0" if gone.strip(" \t\r\n") and not gone.strip("\u00a0") else " "
                nxt = w.next_sibling
                # (no space where punctuation follows: "[course](u) ." )
                if not (type(nxt) is NavigableString and re.match(r"[.,;:!?)\]]", str(nxt))) and \
                        not (type(nxt) is NavigableString and str(nxt)[:1] in (" ", "\t", "\n") and sp_ == " "):
                    w.insert_after(NavigableString(sp_))


_BLOCKS = ["p", "div", "li", "td", "th", "dd", "dt", "blockquote", "section",
           "article", "h1", "h2", "h3", "h4", "h5", "h6", "figcaption", "center"]


def drop_blank_paragraphs(el):
    """A paragraph of nothing but <br> and no-break spaces (a spacer the
    author typed: "<p><br>&nbsp;<br>&nbsp;...</p>" on a GitHub wiki) prints
    as lines holding only spaces."""
    # an empty paragraph, or one holding only empty named anchors (DocBook's
    # "<P></P><P><A NAME=X></A></P>" at the top of a sidebar), printed an
    # empty quote line; the anchors move to the start of the next block
    for p in el.find_all("p"):
        if p.parent is None or p.get_text().strip(" \t\r\n\u00a0") or p.get("id"):
            continue
        tags = p.find_all(True)
        if any(t.name != "a" or t.get("href") or t.get_text(strip=True) for t in tags):
            continue
        # (an empty <p> between two runs of text is a paragraph break, see
        # para_breaks: lcamtuf)
        sib = [p.previous_sibling, p.next_sibling]
        if any(getattr(x, "name", None) is None and x is not None and str(x).strip() or
               getattr(x, "name", None) in ("a", "span", "em", "i", "b", "strong", "code", "br")
               for x in sib):
            continue
        nxt = p.find_next_sibling()
        if tags:
            if nxt is None or nxt.name not in ("p", "div", "pre", "ul", "ol", "dl", "table", "blockquote",
                                              "h1", "h2", "h3", "h4", "h5", "h6"):
                continue
            tgt = nxt
            if tgt.name in ("ul", "ol", "dl", "table", "div", "blockquote"):
                continue
            for t in reversed(tags):
                tgt.insert(0, t.extract())
        p.decompose()
    # the same anchor loose in a quote or cell before its first paragraph
    for a in el.find_all("a"):
        if a.get("href") or a.get_text(strip=True) or a.find(True) is not None or \
                a.parent is None or a.parent.name not in ("blockquote", "div", "td", "li", "dd", "section"):
            continue
        nxt = a.next_sibling
        while nxt is not None and getattr(nxt, "name", None) is None and not str(nxt).strip():
            nxt = nxt.next_sibling
        if getattr(nxt, "name", None) in ("p", "h1", "h2", "h3", "h4", "h5", "h6"):
            nxt.insert(0, a.extract())
    for p in el.find_all("p"):
        if p.get_text().strip(" \t\r\n\u00a0\u200b\u200c\u200d\u2060\ufeff\u00ad") or \
                p.find(["img", "svg", "video", "iframe",
                                                              "code", "input"]) is not None \
                or p.find(id=True) is not None or p.get("id"):
            continue
        if p.find("br") is not None or "\u00a0" in p.get_text():
            p.decompose()
        elif re.fullmatch(r"[\s\u200b\u200c\u200d\u2060\ufeff\u00ad]+", p.get_text()):
            p.decompose()       # a paragraph of only zero-width characters (a spacer)


def para_breaks(el):
    """"<br><br>" inside a paragraph or list item is a paragraph break the
    author typed (Google Docs exports, Blogger, lazyfoo, learnopengl): pandoc
    wrote a hard break plus a line of two spaces. It becomes a marker that
    the clean pass turns into a real paragraph break, indented to the list
    item or quote it sits in. A pair at the very end of the block is dropped.
    Not in table cells (a pipe-table cell has no paragraphs) or headings."""
    def _next_leaf(n):
        n = n.next_element
        while n is not None:
            if getattr(n, "name", None) is None:
                if str(n).strip(" \t\r\n"):
                    return n
            elif n.name in ("br", "img", "p", "li", "div", "table", "ul", "ol", "pre",
                            "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"):
                return n
            n = n.next_element
        return None
    # A line break typed inside bold or italics ("<strong><br><br></strong>",
    # "<strong>Syscall Wrappers<br></strong>": the editor's bold was on) is
    # a break of the paragraph, not of the emphasis: pandoc wrote the
    # emphasis around a hard break and the "**" landed on the wrong lines.
    for w in el.find_all(["strong", "b", "em", "i"]):
        if w.parent is None or w.find_parent(["pre", "code"]) is not None or w.find("br") is None:
            continue
        while w.contents and (getattr(w.contents[-1], "name", None) == "br" or
                              (getattr(w.contents[-1], "name", None) is None and
                               not str(w.contents[-1]).strip())):
            w.insert_after(w.contents[-1].extract())
        while w.contents and (getattr(w.contents[0], "name", None) == "br" or
                              (getattr(w.contents[0], "name", None) is None and
                               not str(w.contents[0]).strip())):
            w.insert_before(w.contents[0].extract())
        if not w.contents:
            w.decompose()
    # an empty <p></p> between two runs of text in a list item (lcamtuf's
    # hand-written HTML) is the author's paragraph break: the browser starts
    # a new block there with the paragraph's margin
    for p in el.find_all("p"):
        if p.contents and (p.find(True) is not None or p.get_text().strip()):
            continue
        if p.get("id") or p.parent is None or p.parent.name not in ("li", "dd"):
            continue
        prev = p.previous_sibling
        while prev is not None and getattr(prev, "name", None) is None and not str(prev).strip():
            prev = prev.previous_sibling
        nxt = p.next_sibling
        while nxt is not None and getattr(nxt, "name", None) is None and not str(nxt).strip():
            nxt = nxt.next_sibling
        inline = lambda n: n is not None and (getattr(n, "name", None) is None or
                                              n.name not in _EDGE_BLOCKS and n.name not in ("li", "br"))
        if inline(prev) and inline(nxt):
            for n in list(p.next_siblings):
                if getattr(n, "name", None) is not None or str(n).strip():
                    if getattr(n, "name", None) is None:
                        n.replace_with(NavigableString(str(n).lstrip()))
                    break
                n.extract()
            for n in list(p.previous_siblings):
                if getattr(n, "name", None) is not None or str(n).strip():
                    if getattr(n, "name", None) is None:
                        n.replace_with(NavigableString(str(n).rstrip()))
                    break
                n.extract()
            p.replace_with(NavigableString(_PARA_MARK))
    # a picture centred on its own line under the item's words (a13xp0p0v:
    # "<li>text <center><img></center></li>"): pandoc wrote it as a soft
    # break, which shows the picture inside the sentence; it is a
    # paragraph of the item
    for c in el.find_all(["center", "div"]):
        if c.parent is None or c.parent.name != "li" or c.find("img") is None or \
                c.get_text(strip=True) or c.find(True, recursive=True) is None or \
                any(k.name not in ("img", "br", "a", "span", "picture", "source") for k in c.find_all(True)):
            continue
        prev = c.previous_sibling
        while prev is not None and getattr(prev, "name", None) is None and not str(prev).strip():
            prev = prev.previous_sibling
        if prev is None or (getattr(prev, "name", None) in _EDGE_BLOCKS):
            continue
        nxt = c.next_sibling
        while nxt is not None and getattr(nxt, "name", None) is None and not str(nxt).strip():
            nxt = nxt.next_sibling
        if nxt is not None and not (getattr(nxt, "name", None) == "br" and nxt.next_sibling is None):
            continue    # (words after it: the item reads on, herd7)
        for br in c.find_all("br"):
            br.decompose()
        c.insert_before(NavigableString(_PARA_MARK))
        c.unwrap()
    lined = {}
    for br in el.find_all("br"):
        if br.parent is None or br.find_parent(["pre", "td", "th", "h1", "h2", "h3", "h4",
                                                  "h5", "h6", "code", "table"]) is not None:
            continue
        blk = br.find_parent(["p", "li", "dd", "blockquote", "div"])
        if blk is None:
            continue
        if id(blk) not in lined:
            # a block laid out line by line with <br> (a listing or an
            # address typed as a paragraph, emulators.com) keeps its lines
            # (a post written straight into Blogger's editor, david942j, is
            # one block too, but there the paragraph breaks "<br><br>" are as
            # common as the line breaks: prose, not a listing)
            singles = pairs = 0
            for b in blk.find_all("br"):
                if b.find_parent(["p", "li", "dd", "blockquote", "div"]) is not blk:
                    continue    # (a nested block's lines are its own)
                p_, n_ = b.find_previous(["br"]), _next_leaf(b)
                if getattr(n_, "name", None) != "br" and not (p_ is not None and _next_leaf(p_) is b):
                    singles += 1
                elif getattr(n_, "name", None) == "br":
                    pairs += 1
            lined[id(blk)] = singles >= 3 and singles > 3 * pairs
        if lined[id(blk)]:
            continue
        nx = _next_leaf(br)
        if getattr(nx, "name", None) != "br" or nx.find_parent(["p", "li", "dd", "blockquote", "div"]) is not blk:
            continue
        after = _next_leaf(nx)
        while getattr(after, "name", None) == "br" and \
                after.find_parent(["p", "li", "dd", "blockquote", "div"]) is blk:
            nxt = _next_leaf(after)
            after.decompose()
            after = nxt
        nx.decompose()
        if after is None or blk not in getattr(after, "parents", []) or \
                getattr(after, "name", None) in _EDGE_BLOCKS or getattr(after, "name", None) == "li":
            br.decompose()
        else:
            br.replace_with(NavigableString(_PARA_MARK))


def drop_edge_rules(el):
    """A horizontal rule at the very start or end of the article separates it
    from chrome that is no longer there (the wiki's navigation template, a
    comment box, a footer): it divides nothing."""
    for first in (True, False):
        while True:
            node = el
            while True:
                kids = [k for k in node.children
                        if (getattr(k, "name", None) is not None and (
                            k.name == "hr" or k.get_text(strip=True)
                            or k.find(["img", "hr", "pre", "table", "video", "iframe", "svg"]) is not None))
                        or (type(k) is NavigableString and str(k).strip())]
                if not kids:
                    break
                k = kids[0] if first else kids[-1]
                if getattr(k, "name", None) in ("div", "section", "article", "main") and \
                        k.get_text(strip=True) or (getattr(k, "name", None) in ("div", "section")
                                                   and k.find("hr") is not None):
                    node = k
                    continue
                break
            if kids and getattr(k, "name", None) == "hr":
                k.decompose()
                continue
            break


def trim_block_starts(el):
    """Whitespace at the very start of a list item or cell, inside inline
    wrappers (Elementor's <li>\n<span>\n<span>\n<a>, sploitfun's
    <li>&nbsp;Reuse:) reaches pandoc as a leading space inside a span, so
    the item came out "-  text" with two spaces. A block cannot start with
    a space; the leading blank text nodes (and a no-break space in an item
    or cell) are removed. Code is not touched."""
    for blk in el.find_all(["li", "dt", "dd", "td", "th", "p",
                            "h1", "h2", "h3", "h4", "h5", "h6"]):
        nbsp = blk.name != "p"
        for t in list(blk.descendants):
            if getattr(t, "name", None) is not None:
                if t.name in ("pre", "code", "kbd", "samp", "tt", "img", "br", "hr",
                              "input", "svg", "math", "video", "iframe", "table"):
                    break
                continue
            if type(t) is not NavigableString:
                continue
            txt = str(t)
            cut = txt.lstrip(" \t\r\n\u00a0" if nbsp else " \t\r\n")
            if cut == txt:
                break
            t.replace_with(NavigableString(cut))
            if cut:
                break


_EDGE_BLOCKS = {"p", "div", "pre", "table", "ul", "ol", "dl", "blockquote", "figure",
                "h1", "h2", "h3", "h4", "h5", "h6", "hr", "section", "article", "aside",
                "center"}


def drop_edge_breaks(el):
    """A <br> that is the first or last thing in its block breaks nothing: the
    block boundary is already a line break. pandoc writes it anyway, as a hard
    break ("two trailing spaces") on the paragraph's last line or as a
    whitespace-only line where <p><br></p> stood - every last entry of each
    letter group on the systemd man index, the spacer paragraphs of the
    Typeclassopedia, about 70 lines on the 12 capstone pages."""
    def edge(node, step):
        while node is not None:
            if getattr(node, "name", None) is None:
                if str(node).strip(" \t\r\n"):
                    return False
            elif node.name in _EDGE_BLOCKS:
                return True     # a block sibling is a boundary too
            elif node.name != "br":
                return False
            node = getattr(node, step)
        return True
    _INL = ("span", "b", "strong", "i", "em", "u", "font", "small", "mark")
    for br in el.find_all("br"):
        par = br.parent
        if br.find_parent("pre") is not None:
            continue
        # inside inline wrappers (Docs: "<p><span>text<br></span></p>"): the
        # edge of the wrapper counts when the wrapper is at its block's edge
        node, ok_next, ok_prev = br, True, True
        while par is not None and par.name in _INL and par is not el:
            ok_next = ok_next and edge(node.next_sibling, "next_sibling")
            ok_prev = ok_prev and edge(node.previous_sibling, "previous_sibling")
            node, par = par, par.parent
        if par is None or (par.name not in _BLOCKS and par is not el):
            continue
        if (ok_next and edge(node.next_sibling, "next_sibling")) or \
                (ok_prev and edge(node.previous_sibling, "previous_sibling")):
            br["data-edge"] = "1"
    for br in el.find_all("br", attrs={"data-edge": "1"}):
        br.decompose()
    # The same for a no-break space left at the end of a block once the icon
    # after it is gone ("See the code&nbsp;<svg/>" on docs.sel4.systems):
    # trailing whitespace the reader cannot see.
    for blk in el.find_all(_BLOCKS):
        last = None
        for t in blk.find_all(string=True):
            if type(t) is NavigableString and str(t).strip(" \t\r\n"):
                last = t
        if last is None or "\u00a0" not in last or last.find_parent(["pre", "code"]):
            continue
        cut = str(last).rstrip(" \t\r\n\u00a0")
        if cut != str(last).rstrip(" \t\r\n"):
            last.replace_with(NavigableString(cut)) if cut else last.extract()


def drop_line_numbers(el):
    """Pygments line numbers, in the two shapes it writes them.

    linenos=table: <table class="highlighttable"><td class="linenos"><pre>1
    2 3..</pre></td><td class="code"><pre>CODE</pre></td></table>. Every rule
    that looks for "the <pre>" of a block finds the gutter first, so the
    output was a fence holding 1..35 and the listing was GONE (Sphinx 1.x,
    mkdocs-material). The table is replaced by its code cell.

    linenos=inline (and Sphinx's :linenos:, myst-nb): <span class="linenos">
    5</span> at the start of each line, welded onto the code as "1import
    abc", " 5    @staticmethod". Hugo's chroma writes the same thing as
    <span class="ln"> (inline) or <span class="lnt"> (table gutter)."""
    for t in el.select("table.highlighttable"):
        code = t.select_one("td.code")
        if code is None:
            continue
        box = code.find("div") or code.find("pre")
        if box is not None:
            t.replace_with(box.extract())
    for sp in el.select("pre span.linenos, pre span.lineno, .chroma span.ln, "
                        ".chroma span.lnt, .highlight pre span.ln"):
        sp.decompose()
    # chroma with noClasses: the number is a span styled user-select:none
    # (sets_a O11, appsec.guide: "1void check_buf(")
    for sp in el.select("pre span[style*=user-select]"):
        st = (sp.get("style") or "").replace(" ", "")
        if "user-select:none" in st and re.fullmatch(r"\s*\d+\s*", sp.get_text() or ""):
            sp.decompose()


def trim_pre(el):
    """Whitespace-only lines at the top and bottom of a <pre> are how the
    page's source was laid out (the closing tag on its own indented line),
    not part of the listing; pandoc keeps them as a line of spaces inside
    the fence. Lines between the first and last real one are untouched."""
    for pre in el.find_all("pre"):
        texts = [t for t in pre.find_all(string=True) if type(t) is NavigableString]
        if not texts or not pre.get_text().strip():
            continue
        first, last = texts[0], texts[-1]
        new = re.sub(r"^(?:[ \t]*\r?\n)+", "", str(first))
        if new != str(first):
            first.replace_with(NavigableString(new))
            if last is first:
                last = pre.find_all(string=True)[0] if new else None
        if last is not None:
            # (a line of only spaces/tabs at the end is the closing tag's
            # indentation; an EMPTY last line is the author's blank line,
            # kept byte-exact, ruling 7: qemu_blog regions "bios\n\n")
            new = re.sub(r"(?:\r?\n[ \t]*[ \t])+(\r?\n)?$", "\n", str(last))
            if new != str(last) and (new.strip() or len(texts) > 1):
                last.replace_with(NavigableString(new))


_KEEP_BLANK = "\ue031"

# media=SET (clean opt): the page's remote pictures are downloaded into the
# set's own media directory and the markdown points at the local copy, so a
# frozen set shows its figures offline (QEMU Internals' CPIOM diagrams were
# remote URLs the viewer could not open). Names are content hashes (the same
# picture on many pages is stored once); the alt text stays. Not kept: SVG
# (an icon or a badge drawn as text), anything under 2 KB or 48 px (tracking
# pixels, spacers, badges), badge hosts.
_DOCS_ROOT = os.environ.get("DOCS_MEDIA_ROOT") or \
    os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs"))
_IMG_CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                          "nvim", "docs-html", "img")
_BADGE_HOST = re.compile(r"(shields\.io|badge|travis-ci|circleci|codecov|coveralls|"
                         r"gravatar|googletagmanager|doubleclick|pixel)", re.I)


def _fetch_image(url):
    """bytes of url (cached by URL), or None."""
    import hashlib
    import urllib.request
    os.makedirs(_IMG_CACHE, exist_ok=True)
    cp = os.path.join(_IMG_CACHE, hashlib.sha256(url.encode()).hexdigest())
    if os.path.exists(cp):
        data = open(cp, "rb").read()
        return data or None
    data = b""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) docs-viewer"})
        with urllib.request.urlopen(req, timeout=30) as r:
            if (r.headers.get("Content-Type") or "").split(";")[0].strip().startswith("image/"):
                data = r.read(20 * 1024 * 1024)
    except Exception:
        data = b""
    open(cp, "wb").write(data)          # (a miss is cached too: no refetch storm)
    return data or None


def _image_kind(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None                          # SVG, HTML error pages, anything else


def localise_images(lines, setname):
    import hashlib
    if not re.fullmatch(r"[\w.+-]+", setname or ""):
        return lines
    media = os.path.join(_DOCS_ROOT, setname, "media")
    out, fence = [], None
    rx = re.compile(r"(!\[[^\]]*\]\()(https?://[^)\s]+)(\))")
    for ln in lines:
        m = re.match(r"^[ \t>]*(`{3,}|~{3,})", ln)
        if m:
            if fence is None:
                fence = m.group(1)[0]
            elif m.group(1)[0] == fence:
                fence = None
            out.append(ln)
            continue
        if fence or "](http" not in ln:
            out.append(ln)
            continue

        def sub(mm):
            url = mm.group(2)
            if _BADGE_HOST.search(url) or url.lower().split("?")[0].endswith(".svg"):
                return mm.group(0)
            data = _fetch_image(url)
            if not data or len(data) < 2048:
                return mm.group(0)
            ext = _image_kind(data)
            if ext is None:
                return mm.group(0)
            try:
                from PIL import Image
                import io
                w, h = Image.open(io.BytesIO(data)).size
                if w < 48 or h < 48:
                    return mm.group(0)
            except Exception:
                pass
            name = hashlib.sha256(data).hexdigest()[:20] + ext
            os.makedirs(media, exist_ok=True)
            path = os.path.join(media, name)
            if not os.path.exists(path):
                tmp = path + ".part"
                open(tmp, "wb").write(data)
                os.replace(tmp, path)
            return mm.group(1) + "media/" + name + mm.group(3)
        out.append(rx.sub(sub, ln))
    return out


def keep_trailing_blanks(el):
    """pandoc ends a code block at its last non-empty line, so a listing whose
    <pre> ends in an empty line ("bios\n\n": qemu_blog's regions, interrupts
    and runstate blocks) lost it. Each trailing empty line travels as a
    private-use marker line the clean pass empties again (ruling 7: code is
    byte-exact; nothing is added that the page does not have)."""
    for pre in el.find_all("pre"):
        texts = [t for t in pre.find_all(string=True) if type(t) is NavigableString]
        if not texts or not pre.get_text().strip():
            continue
        last = texts[-1]
        m = re.search(r"\n(\n+)$", str(last))
        if not m or not pre.get_text().rstrip("\n"):
            continue
        k = len(m.group(1))
        last.replace_with(NavigableString(str(last)[:m.start()] + "\n" + (_KEEP_BLANK + "\n") * k))


def fence_bare_pre(el, s):
    """A <pre> with no attribute at all (and a <pre><code> with none on
    either) is written by pandoc as an INDENTED block: four columns to the
    right, no "this is code" marker for the highlighter, and - because two
    indented blocks separated only by a blank line are one block - adjacent
    listings welded together (a notebook's input and its output on 30
    fuzzingbook pages, 11,181 lines; about 493 pages of the x86 reference;
    429 of 482 kernel-internals pages), while one that follows a list is
    read as part of the list. This was the barefence opt, for the sites
    where someone had noticed; nothing is ever gained by the indented form,
    so every such block is now re-emitted as a bare fence. A <pre> with any
    class is left to pandoc, which fences it and keeps a real language
    (<pre class="cpp"> on learnopengl)."""
    for pre in el.find_all("pre"):
        if pre.get("class") or pre.get("data-code") or pre.find_parent("pre"):
            continue
        # (the <code> that wraps the listing, not one inside it: a Sphinx
        # production list is a bare <pre> whose tokens are <code class=
        # "xref"> links, and it came out indented, not fenced)
        kids = [k for k in pre.children if getattr(k, "name", None) or str(k).strip()]
        code = kids[0] if len(kids) == 1 and getattr(kids[0], "name", None) == "code" else None
        if code is not None and (code.get("class") or code.get("data-code")):
            continue
        text = pre.get_text()
        if not text.strip():
            continue
        # (trailing empty lines are the author's: kept, ruling 7)
        new = code_block(text if text.endswith("\n") else text + "\n", "", s)
        if pre.get("id"):
            new["id"] = pre["id"]
        pre.replace_with(new)


def pre_languages(el):
    """Put a listing's declared language where pandoc reads it.

    pandoc builds a code block from the <pre>'s OWN attributes when it has
    any and only otherwise looks at the <code> inside, and it knows the
    language only as a class. So the declaration is lost whenever the <pre>
    carries any attribute at all (Hugo's <pre tabindex="0" style=...><code
    class="language-bash" data-lang="bash">, with or without class="chroma":
    all 463 fences of the Testing Handbook; WordPress's <pre
    class="wp-block-code"><code class="language-c">: 19 blocks on one iij
    post), or when it is written as an attribute (<pre data-language="rust">
    on dioxuslabs.com, <code data-lang="c"> on maskray.me). Every one of
    those is a language the author stated and the reader lost, so this is
    unconditional; it used to be the chroma opt, for the sites someone had
    noticed. A <pre> whose own class already names a real language is left
    alone, and so is a label that is not a language."""
    for pre in el.find_all("pre"):
        own = [fence_lang(c) for c in (pre.get("class") or []) if fence_lang(c)]
        if own:
            # pandoc takes the FIRST class as the label: "line-numbers
            # language-javascript" (Prism, javascript.info) fenced bare
            if fence_lang((pre.get("class") or [""])[0]) != own[0]:
                pre["class"] = [own[0]]
            continue
        lang = pre.get("data-language") or pre.get("data-lang") or \
            pre.get("data-enlighter-language") or ""
        codes = pre.find_all("code")
        if not lang and pre.parent is not None:
            # nbconvert: <div class="highlight hl-ipython3"><pre>
            lang = next((c[3:] for c in (pre.parent.get("class") or [])
                         if c.startswith("hl-")), "")
        if not lang and len(codes) == 1:
            code = codes[0]
            lang = next((c for c in (code.get("class") or [])
                         if c.lower().startswith(("language-", "lang-"))), "") or \
                code.get("data-lang") or code.get("data-language") or ""
            # pandoc's own HTML: <code class="sourceCode cpp">
            cls_ = code.get("class") or []
            if not lang and cls_ and cls_[0] == "sourceCode":
                lang = next((c for c in cls_[1:] if fence_lang(c)), "")
        lang = fence_lang(lang.strip())
        # highlight.js calls its "do not highlight" mode plaintext, and the
        # WordPress block that wraps it prints that as a label on every
        # untyped listing; it is the absence of a language.
        if lang in ("plaintext", "text") and len(codes) == 1 and \
                "hljs" in (codes[0].get("class") or []):
            codes[0]["data-code"] = "1"
            del codes[0]["class"]
            pre.attrs = {"id": pre["id"]} if pre.get("id") else {}
            continue
        if not lang:
            continue
        keep = {"id": pre["id"]} if pre.get("id") else {}
        pre.attrs = dict(keep, **{"class": [lang]})
        for code in codes:
            if code.get("class"):
                del code["class"]


def videos(el, s):
    """A <video> has no markdown form and pandoc writes nothing for it, so a
    screencast vanished without a trace (every tutorial step on
    dioxuslabs.com). Name the file and link it, as the ftl opt always did
    for fasterthanli.me."""
    for vid in el.find_all("video"):
        src = vid.find("source")
        href = vid.get("src") or (src.get("src") if src else None) or vid.get("poster")
        p = s.new_tag("p")
        name = None
        # GitHub: <details><summary>icon + "flat-to-smooth.mp4"</summary>
        # <video>: the summary is the video's own name, and the box goes
        det = vid.find_parent("details")
        summ = det.find("summary") if det is not None else None
        if summ is not None and det.find_all("video") == [vid] and summ.get_text(strip=True) and \
                not (det.get_text().replace(summ.get_text(), "", 1).strip()):
            name = " ".join(summ.get_text().split())
        if href:
            # a signed, expiring URL (GitHub's private-user-images ?jwt=,
            # S3 X-Amz-Signature) is the file's address plus a token that
            # is dead within minutes
            if re.search(r"[?&](?:jwt|X-Amz-Signature)=", href):
                href = href.split("?")[0]
            em = s.new_tag("em"); em.string = "Video:"
            a = s.new_tag("a", href=href); a.string = name or href.split("?")[0].rsplit("/", 1)[-1]
            p.append(em); p.append(NavigableString(" ")); p.append(a)
        if name is not None:
            det.replace_with(p)
        else:
            vid.replace_with(p)


_PLAYERS = re.compile(r"(?:^|\.|//)(?:youtube(?:-nocookie)?\.com|youtu\.be|player\.vimeo\.com|"
                      r"player\.bilibili\.com|dailymotion\.com|player\.twitch\.tv|"
                      r"peertube|streamable\.com|loom\.com)/", re.I)
_GENERIC_TITLE = re.compile(r"^(?:youtube|vimeo|bilibili|video)(?: video)?(?: player)?$", re.I)


def embeds(el, s, page):
    """Content that the page shows in an element pandoc cannot write.
    - A video player <iframe> (YouTube, Vimeo, Bilibili...) leaves the trace
      every dropped medium leaves, "*Video:* [name](url)" (ruling 6); name is
      the iframe's own title, or the video id.
    - A same-site <iframe> with a title is a document of the article
      (nathanotterness.com shows each nasm listing as ./hello_world_*.html):
      a link to it, named by that title. Other iframes (like buttons,
      trackers, comment editors, cross-site widgets) are chrome and go with
      the generic drop list.
    - A <textarea> holding text outside a form is a listing in an editor
      widget (mattkeeter's interactive demo): its text, fenced.
    - A <pre> with no text (an overlay a script fills in) gives an empty
      fence; it goes, unless it carries an id that something links to."""
    # A <button> is chrome and goes in the generic drop list, but an
    # accordion's toggle holds the section's own heading (pwn.college:
    # <h2><button><h4>Shellcode Injection: Introduction</h4></button></h2>):
    # the heading stays, at its own level.
    for b in el.find_all("button"):
        if b.find(re.compile(r"^h[1-6]$")) is None and b.find("img") is not None:
            # (its screen-reader label, "View fullsize" on Squarespace, is
            # the button's, not the article's)
            for sr in b.select(".v6-visually-hidden, .visually-hidden, .sr-only, .screen-reader-text"):
                sr.decompose()
            b.unwrap()    # a "view full screen" button around a picture
            continue
        h = b.find(re.compile(r"^h[1-6]$"))
        if h is None:
            continue
        outer = b.parent
        if outer is not None and re.fullmatch(r"h[1-6]", outer.name or "") and \
                not outer.get_text(strip=True).replace(b.get_text(strip=True), "", 1):
            outer.replace_with(h.extract())
        else:
            b.replace_with(h.extract())
    # A "javascript:" link opens a lightbox or runs a script: not a link
    # (akamai's <a href="javascript:void(0);"> around every figure)
    for a in el.select('a[href^="javascript:"]'):
        # (a show/hide toggle - learncpp's "Show Solution" over the hidden
        # solution - is a control: the words go with it; the solution stays)
        if a.get("onclick") and re.match(r"(?:show|hide|toggle|expand|collapse)\b",
                                          a.get_text(strip=True), re.I):
            a.decompose()
            continue
        a.unwrap()
    # An alt text that repeats the paragraph before the picture word for
    # word is not a description (akamai copies the paragraph into it)
    for img in el.find_all("img", alt=True):
        alt = " ".join(img["alt"].split())
        if not alt or len(alt) <= 40:
            continue
        # (not the picture's own paragraph: a caption under the picture in
        # the same <p> that matches its alt is the normal figure, nsg650)
        own = set(id(a) for a in img.parents)
        near = [n for n in img.find_all_previous(["p", "li"], limit=6) if id(n) not in own][:3] + \
            img.find_all_next(["p", "li"], limit=3)
        if any(n is not None and alt in " ".join(n.get_text().split()) for n in near):
            img["alt"] = ""
    # a schema.org caption set inline beside its picture is a line of its own
    for sp in el.select("span[itemprop=caption]"):
        if sp.find_parent(["p", "li", "td", "figcaption"]) is None:
            sp.name = "p"
    # A page that IS one source file (xen's public headers: <title>
    # "include/public/grant_table.h - ...", body = one <pre>): the listing
    # is in the file's language
    _pres = el.find_all("pre")
    if len(_pres) == 1 and not _pres[0].get("class") and _pres[0].find("code") is None:
        _rest = el.get_text().replace(_pres[0].get_text(), "", 1)
        _t = s.find("title")
        _m = re.search(r"\.(h|c|hpp|cpp|cc|py|rs|go|S|s)\b", _t.get_text() if _t else "")
        if _m and not _rest.strip():
            _pres[0]["class"] = [{"h": "c", "S": "asm", "s": "asm", "hpp": "cpp", "cc": "cpp",
                                  "py": "python", "rs": "rust"}.get(_m.group(1), _m.group(1))]
    # A heading that is only a date and is marked as one (easyperf's
    # h2.date around <info datetime>) is the post's dateline, not a section
    # (an unmarked date heading the author wrote, nathanotterness's h4,
    # stays)
    _MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
    for h in el.find_all(re.compile(r"^h[1-6]$")):
        t = " ".join(h.get_text().split()).strip(",")
        marked = any("date" in c for c in (h.get("class") or [])) or \
            h.find(["time", "info"]) is not None
        if marked and t and (re.fullmatch(r"\d{1,2} " + _MON + r",? \d{4}", t, re.I) or
                  re.fullmatch(_MON + r" \d{1,2},? \d{4}", t, re.I) or
                  re.fullmatch(r"\d{4}-\d{2}-\d{2}", t)):
            h.name = "p"
    # learncpp marks its section titles as <p class="cpp-section"> (sets_b 17)
    for p_ in el.select("p.cpp-section"):
        p_.name = "h2"
    # A heading that holds nothing but a picture is a picture, not a section
    # (revers.engineering's <h2><img></h2>): "## ![](x)" in the outline.
    for h in el.find_all(re.compile(r"^h[1-6]$")):
        if not h.get_text(strip=True) and h.find("img") is not None and not h.get("id"):
            h.name = "p"
    # pandoc writes a <figure>'s caption after its content wherever the
    # <figcaption> stood; a caption the author put FIRST (a title over a
    # diagram, stackbits/bitdefender) is kept first by making it a paragraph.
    for fig in el.find_all("figure"):
        kids = [k for k in fig.children if getattr(k, "name", None)]
        if len(kids) > 1 and kids[0].name == "figcaption":
            kids[0].name = "p"
            fig.name = "div"
    host = re.sub(r"^www\.", "", re.sub(r"^\w+://([^/]+).*", r"\1", page or "")).lower()
    for f in el.find_all("iframe"):
        src = (f.get("src") or f.get("data-src") or "").strip()
        if not src or src.startswith(("about:", "javascript:", "data:")):
            continue
        url = urljoin(page, src) if page else src
        title = " ".join((f.get("title") or "").split())
        p = s.new_tag("p")
        if _PLAYERS.search(url):
            # the video id: the last path part, or the player's id parameter
            # when the path is the player itself (bilibili player.html?bvid=)
            vid = re.search(r"[?&](?:bvid|aid|v|vid|video_id|id)=([\w-]+)", url)
            last = url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
            if vid and re.search(r"\.\w+$|^(?:player|embed|watch)$", last):
                last = vid.group(1)
            name = title if title and not _GENERIC_TITLE.match(title) else last
            em = s.new_tag("em"); em.string = "Video:"
            a = s.new_tag("a", href=url); a.string = name
            p.append(em); p.append(NavigableString(" ")); p.append(a)
            f.replace_with(p)
            continue
        fh = re.sub(r"^www\.", "", re.sub(r"^\w+://([^/]+).*", r"\1", url)).lower()
        if title and host and fh == host:
            a = s.new_tag("a", href=url); a.string = title
            p.append(a)
            f.replace_with(p)
    for t in el.find_all("textarea"):
        if t.find_parent("form") is None and t.get_text().strip():
            pre = s.new_tag("pre")
            pre.string = t.get_text().strip("\n") + "\n"
            t.replace_with(pre)
    for pre in el.find_all("pre"):
        if not pre.get_text().strip() and pre.find(["img", "svg"]) is None \
                and not pre.get("id") and pre.find(id=True) is None \
                and pre.find_parent(class_=re.compile(r"^(?:highlight|nbinput)")) is None:
            # (an empty notebook input cell, nbsphinx div.highlight-ipython3,
            # is a cell the page shows: kept)
            pre.decompose()


# Admonition kinds, by the class the generator puts on the box, mapped to
# the five GitHub callout types the viewer draws.
_KIND = {"note": "NOTE", "info": "NOTE", "seealso": "NOTE", "abstract": "NOTE",
         "summary": "NOTE", "question": "NOTE", "example": "NOTE",
         "quote": "NOTE", "todo": "NOTE",
         "tip": "TIP", "hint": "TIP", "success": "TIP",
         "important": "IMPORTANT",
         "warning": "WARNING", "attention": "WARNING",
         "caution": "CAUTION", "danger": "CAUTION", "error": "CAUTION",
         "failure": "CAUTION", "bug": "CAUTION"}
_KIND_DEFAULT_TITLE = {"note", "tip", "hint", "important", "warning",
                       "attention", "caution", "danger", "error", "info"}


def admonitions(el, s):
    """Admonitions (note, warning, see also, ...) become GitHub callouts,
    "> [!NOTE]", which the viewer draws as a titled box. pandoc would escape
    the brackets, so the marker travels as a private-use token that the clean
    pass turns into the real thing.

    This began as part of the sphinx opt, but the box is the same element
    wherever docutils or python-markdown wrote it - <div class="admonition
    note"><p class="admonition-title">Note</p>...</div> - and without the
    rule a mkdocs-material page (docs.binary.ninja) prints a bare "Note"
    paragraph followed by text nothing marks as belonging to it. The other
    generators' boxes differ only in the class names:

      Hugo Book    <blockquote class="book-hint info|warning|danger">, no
                   title (162 unlabelled quote lines on 30 Testing Handbook
                   pages)
      VuePress 2   <div class="hint-container tip"><p class="hint-container-
                   title">
      VuePress 1   <div class="custom-block tip"><p class="custom-block-title">
      Starlight    <aside class="starlight-aside starlight-aside--caution">
                   <p class="starlight-aside__title">
      Docusaurus   <div class="theme-admonition theme-admonition-note">, the
                   title in a div whose class starts admonitionHeading
      Starlight (older)  <aside class="aside aside-caution"><p class="aside-
                   title">
      Hugo LoveIt  <div class="admonition note"><div class="admonition-title">
      Chirpy       <blockquote class="prompt-tip">
      learncpp     <div class="cpp-note"><p class="cpp-note-title"> (about
                   1,130 boxes on 356 pages)
      javascript.info  <div class="important"><div class="important__header">
      learnopengl  its own <note> and <warning> elements

    The default title of a kind ("Note" for note) adds nothing and is
    dropped; any other one ("See also", "Todo", an author's own) is kept."""
    boxes = el.select("div.admonition, aside.admonition, blockquote.admonition, "
                      "details.admonition, blockquote.book-hint, "
                      "div.hint-container, div.custom-block, "
                      "aside.starlight-aside, aside.aside, div.theme-admonition, "
                      "blockquote[class*=prompt-], div.cpp-note, "
                      "div.important, note, warning")
    for box in boxes:
        cls = box.get("class") or []
        kind = None
        if box.name in ("note", "warning"):       # learnopengl's own elements
            kind = _KIND[box.name]
        for c in cls:
            for pre in ("", "starlight-aside--", "theme-admonition-", "alert-",
                        "prompt-", "aside-", "admonition-"):
                if c.startswith(pre) and c[len(pre):] in _KIND and (pre or kind is None):
                    kind = _KIND[c[len(pre):]]
        kind = kind or "NOTE"
        title_el = box.select_one(
            "p.admonition-title, summary.admonition-title, p.hint-container-title, "
            "p.custom-block-title, p.starlight-aside__title, "
            "div[class^=admonitionHeading], p.aside-title, "
            "div.admonition-title, p.cpp-note-title, div.important__header, "
            "span.admonition-title")
        if title_el is not None and title_el.find_parent(
                ["div", "aside", "blockquote", "details"]) is not box:
            hdr = title_el.find_parent("div")
            if hdr is not None and hdr.parent is box and any(
                    "header" in c or "heading" in c for c in (hdr.get("class") or [])):
                title_el.extract(); hdr.decompose()   # docker's div.admonition-header
                box.insert(0, title_el)
            else:
                title_el = None  # a nested box's title
        if title_el is None:
            # a first paragraph that is only a bold label ("<p><strong>NOTE
            # </strong></p>", Hugo book-hint on biriukov.dev)
            first = next((k for k in box.children if getattr(k, "name", None)), None)
            if first is not None and first.name == "p" and first.find(["strong", "b"]) is not None \
                    and first.get_text(strip=True) == first.find(["strong", "b"]).get_text(strip=True) \
                    and len(first.get_text(strip=True)) < 40:
                title_el = first
        title = " ".join(title_el.get_text().split()) if title_el else ""
        title_kids = None    # (titles are plain text, as the prefilter goldens want)
        if title_el:
            title_el.decompose()
        for c in cls:
            if c in ("important_smart", "important_ok"):
                kind = "NOTE"
            elif c == "important_warn":
                kind = "WARNING"
        # a box whose class names no kind says it in its title ("Tip" on
        # docs.docker.com; learncpp's "Best practice" is a tip)
        if not any(c in _KIND or any(c == pre + k for pre in ("starlight-aside--", "theme-admonition-",
                                                             "alert-", "prompt-", "aside-") for k in _KIND)
                   for c in cls) and box.name not in ("note", "warning"):
            tl = title.lower().rstrip(":")
            if tl in _KIND:
                kind = _KIND[tl]
            elif tl in ("best practice", "best practices"):
                kind = "TIP"
        if title.lower().rstrip(":") in _KIND_DEFAULT_TITLE:
            title = ""
        p = s.new_tag("p")
        p.string = _CALL_OPEN + kind + _CALL_CLOSE + (" " + title if title and not title_kids else "")
        if title and title_kids:
            p.append(NavigableString(" "))
            for k in title_kids:
                p.append(k)
        if box.get("id"):
            # a label on the box (".. _shlex-quote-warning:") lands on its
            # marker line
            p["id"] = box["id"]
        box.insert(0, p)
        # loose text straight inside the box (Hugo Book) would otherwise join
        # the marker's paragraph
        box.name = "blockquote"
        box.attrs = {}
        run = None
        for k in list(box.children)[1:]:
            nm = getattr(k, "name", None)
            if nm in ("p", "div", "ul", "ol", "pre", "table", "blockquote", "dl",
                      "h1", "h2", "h3", "h4", "h5", "h6", "figure", "hr", "details"):
                run = None
                continue
            if run is None:
                if nm is None and not str(k).strip():
                    continue
                run = s.new_tag("p")
                k.insert_before(run)
            run.append(k.extract())


def mermaid(el, s):
    """<div class="mermaid"> (or <pre class="mermaid">) holds the SOURCE of a
    diagram that a script draws in the browser. As a div its newlines mean
    nothing to pandoc and the whole graph became one paragraph (a 30-line
    flowchart on the styx concepts page). The source is what a text viewer
    can show, so fence it under its own name."""
    for d in el.select("div.mermaid, pre.mermaid, p.mermaid"):   # (p: Hugo book)
        if d.find(["svg"]) is not None:
            continue  # already rendered server-side: nothing textual to keep
        lines = [l.rstrip() for l in d.get_text().split("\n")]
        # (the template's indentation before the closing tag is a line of
        # spaces, not a blank line of the graph)
        while lines and not lines[-1]:
            lines.pop()
        while lines and not lines[0]:
            lines.pop(0)
        if not lines:
            continue
        # The first line carries the template's indentation; the rest lose
        # as much only when all of them have it (when the template indented
        # the opening line alone, their own indentation is the graph's).
        ind = len(lines[0]) - len(lines[0].lstrip())
        lines[0] = lines[0].lstrip()
        if all(not l.strip() or len(l) - len(l.lstrip()) >= ind for l in lines[1:]):
            lines[1:] = [l[ind:] for l in lines[1:]]
        d.replace_with(code_block("\n".join(lines) + "\n", "mermaid", s))


_BACKREF = re.compile(r"[\u21a9\u21b5\u2191\u2934^\ufe0e\ufe0f\s]+|\[?return\]?", re.I)


def footnotes(el, s):
    """Footnotes become GFM footnotes: "[^1]" at the reference and
    "[^1]: text" where the page prints the note.

    Every generator draws a footnote as a superscript link to a list item
    that links back, and pandoc writes exactly that: "program^([1](#fn:1))"
    (python-markdown, kramdown, goldmark: 73 pages of the cache), two
    adjacent ones as "^([2](#fn:2)[3](#fn:3))", WordPress's block as
    "^([1](#6c83cc73-f190-...))", and the notes as a numbered list each
    ending in "[↩︎](#...-link)". None of the anchors works in the viewer,
    so the reader got the noise without the link. The footnote syntax keeps
    the number at the reference, keeps the note findable by it, and has no
    dead link.

    A reference is an <a href="#ID"> that the generator marks as one (class
    footnote-ref / footnote-reference, role=doc-noteref, or a number alone
    in a <sup>) AND whose target is a note inside the extract: an <li>, an
    <aside class="footnote">, a docutils footnote row. The back-link in the
    note ("↩", "^", "↑") and the note's own printed label are dropped."""
    ids = {}
    for t in el.find_all(id=True):
        ids.setdefault(t["id"], t)
    notes = {}     # id of the note element -> label
    order = []
    for a in el.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("#") or len(href) < 2 or a.find_parent(["pre", "code"]):
            continue
        tgt = ids.get(href[1:])
        if tgt is None or a in tgt.descendants:
            continue
        # docutils numbers nothing itself: its labels are the author's
        # ("[1]", "[#]", "[friis]") and are kept as links (docutils_notes).
        if set(a.get("class") or []) & {"footnote-reference", "brackets", "citation-reference"} \
                or set(tgt.get("class") or []) & {"footnote", "citation", "docutils"} and tgt.name != "li" \
                or tgt.find_parent("table", class_="docutils") is not None:
            continue
        txt = a.get_text(strip=True)
        label = txt.strip("[]()")
        cls = set(a.get("class") or [])
        sup = a.find_parent("sup")
        marked = bool(cls & {"footnote-ref", "footnote-reference", "footnote",
                             "footnoteRef", "fn"}) \
            or a.get("role") == "doc-noteref" \
            or (sup is not None and sup.get_text(strip=True).strip("[]") == label)
        if not marked or not re.fullmatch(r"[\w*\u2020\u2021]{1,4}", label):
            continue
        if tgt.name == "li":
            note = tgt
        elif tgt.name in ("aside", "div", "p") and (
                set(tgt.get("class") or []) & {"footnote", "footnote-definition", "sidenote"}):
            note = tgt
        elif tgt.name in ("a", "span", "sup") and tgt.find_parent("li") is not None \
                and not tgt.find_parent("li").find_parent("li"):
            note = tgt.find_parent("li")
        else:
            continue
        if id(note) not in notes:
            notes[id(note)] = (note, notes.get(id(note), (None, label))[1])
            order.append(note)
        label = notes[id(note)][1]
        ref = raw_md(s, "[^" + label + "]")
        outer = a
        if sup is not None and sup.get_text(strip=True) == txt:
            outer = sup
        outer.replace_with(ref)
    # A note nobody refers to (the reference sat in a part of the page the
    # selector leaves out) is still a note: in a list where the referenced
    # items carry their own position as label, the rest do too.
    for note in list(order):
        lst = note.parent
        if note.name != "li" or lst is None or lst.name != "ol":
            continue
        items = lst.find_all("li", recursive=False)
        start = int(lst.get("start", 1)) if str(lst.get("start", "1")).isdigit() else 1
        if not all(notes[id(i)][1] == str(n + start) for n, i in enumerate(items)
                   if id(i) in notes):
            continue
        for n, i in enumerate(items):
            if id(i) not in notes:
                notes[id(i)] = (i, str(n + start))
                order.append(i)
    for note in order:
        label = notes[id(note)][1]
        for a in note.find_all("a", href=True):
            acls = set(a.get("class") or [])
            if acls & {"footnote-backref", "reversefootnote", "fn-backref",
                       "footnote-return"} or a.get("role") == "doc-backlink" or (
                    a["href"].startswith("#") and _BACKREF.fullmatch(a.get_text())):
                a.decompose()
        for lab in note.select("span.label, span.mw-cite-backlink, sup.footnote-label"):
            if lab.find_parent(["li", "aside", "div"]) is note or lab.parent is note:
                lab.decompose()
        box = s.new_tag("div")
        for k in list(note.children):
            box.append(k.extract())
        blocks = cell_blocks(box, s)
        # the back-link took the note's last words with it: trailing space
        for b in blocks:
            last = b.contents[-1] if b.contents else None
            if type(last) is NavigableString and str(last) != str(last).rstrip(" \u00a0\t\n"):
                cut = str(last).rstrip(" \u00a0\t\n")
                last.replace_with(NavigableString(cut)) if cut else last.extract()
        blocks = [b for b in blocks if b.name != "p" or b.get_text(strip=True) or b.find("img")]
        out = s.new_tag("div")
        head = s.new_tag("p")
        first = blocks[0] if blocks and blocks[0].name == "p" else None
        if first is not None:
            blocks = blocks[1:]
        # _FN_BEGIN/_FN_END bracket a note of several blocks for the clean
        # pass, which indents the later ones; _FN_BEGIN alone marks a note
        # whose one paragraph may still wrap at a hard break.
        head.append(raw_md(s, _FN_BEGIN + "[^" + label + "]:"))
        if first is not None:
            head.append(NavigableString(" "))
            for k in list(first.children):
                head.append(k.extract())
        out.append(head)
        for b in blocks:
            out.append(b)
        if blocks:
            end = s.new_tag("p")
            end.string = _FN_END
            out.append(end)
        note["data-fn"] = "1"
        note.clear()
        note.append(out)
    # a list all of whose items are notes is no longer a list
    for note in order:
        lst = note.parent
        if note.name != "li" or lst is None or lst.name not in ("ol", "ul") \
                or lst.parent is None:
            continue
        items = lst.find_all("li", recursive=False)
        if all(i.get("data-fn") for i in items):
            box = s.new_tag("div")
            for i in items:
                for k in list(i.children):
                    box.append(k.extract())
            prev = lst.find_previous_sibling()
            if prev is not None and prev.name == "hr" and lst.parent is not None and (
                    set(lst.parent.get("class") or []) & {"footnote", "footnotes"}):
                prev.decompose()   # the rule python-markdown draws above them
            lst.replace_with(box)
    for note in order:
        if note.parent is not None and note.name != "li":
            note.unwrap() if note.name in ("aside", "div") else None


def docutils_notes(el, s):
    """docutils / Sphinx footnotes and citations keep the site's own label.

    The reference is already a link, "[1]" to the note. The note is
    <aside class="footnote"><span class="label">[<a href="#backref">1</a>]
    </span><p>text</p></aside> (old writers: a two-cell <table class=
    "docutils footnote">), which pandoc wrote as the label alone in one
    paragraph, with a leading space, and the text in the next - or as a
    table. Label and text belong on one line: "[[1](#backref)] text". Of
    several back-references ("(1,2)") the first is kept."""
    # The reference goes through as literal markdown: left to pandoc it is
    # "[\\[1\\]](#id4)", which mdnorm's "[\\[source\\]] -> [source]" rule then
    # strips to "[1](#id4)".
    for a in el.select("a.footnote-reference, a.citation-reference"):
        if a.get("href", "").startswith("#") and a.find_parent(["pre", "code"]) is None:
            name = a.get_text(strip=True).strip("[]")
            outer = a.parent if a.parent.name == "sup" and \
                a.parent.get_text(strip=True) == a.get_text(strip=True) else a
            if a.get("id") and outer is a:
                outer.insert_before(s.new_tag("span", id=a["id"]))
            outer.replace_with(raw_md(s, "[[" + name + "]](" + a["href"] + ")"))
    # docutils 0.17 (Sphinx 3 and 4): one <dl class="citation"> (or
    # "footnote brackets") for all the notes, <dt class="label" id="friis">
    # <span class="brackets"><a class="fn-backref" href="#id2">friis</a>
    # </span></dt><dd><p>text</p></dd>. Left to the generic dl rule each was
    # a bullet with the label as a bold link and the text below it.
    for dl in el.select("dl.citation, dl.footnote"):
        box = s.new_tag("div")
        for dt in dl.find_all("dt", recursive=False):
            dd = dt.find_next_sibling(["dt", "dd"])
            if dd is None or dd.name != "dd":
                continue
            note = s.new_tag("aside")
            note["class"] = ["footnote"]
            if dt.get("id"):
                note["id"] = dt["id"]
            lab = s.new_tag("span")
            lab["class"] = ["label"]
            for extra in dt.select("span.fn-backref"):
                # "(1,2,3)": the numbered back-references of a note cited
                # several times
                first = extra.find("a", href=True)
                if first is not None and dt.find("a", href=True) is first:
                    name_ = dt.get_text(" ", strip=True).split("(")[0].strip().strip("[]")
                    a_ = s.new_tag("a", href=first["href"])
                    a_.string = name_
                    dt.clear()
                    dt.append(a_)
                    break
                extra.decompose()
            for k in list(dt.children):
                lab.append(k.extract())
            note.append(lab)
            for k in list(dd.children):
                note.append(k.extract())
            box.append(note)
        if box.find("aside") is not None:
            dl.replace_with(box)
    notes = el.select("aside.footnote, aside.citation, div.citation, "
                      "table.docutils.footnote, table.docutils.citation")
    for note in notes:
        if note.name == "table":
            lab = note.find("td", class_="label")
            body = lab.find_next_sibling("td") if lab is not None else None
        else:
            lab = note.find("span", class_="label")
            body = note
        if lab is None or body is None:
            continue
        back = lab.find("a", href=True)
        back = back["href"] if back is not None else None
        name = lab.get_text(strip=True).strip("[]")
        extra = [b for b in note.select("span.backrefs")] if note.name != "table" else []
        for b in extra:
            if back is None and b.find("a", href=True) is not None:
                back = b.find("a", href=True)["href"]
            b.decompose()
        lab.extract()
        if note.name == "table":
            # old writer: the back-references open the text cell, "(1, 2)"
            first = body.find(["em", "i"], class_=False)
            if first is not None and first.find("a", class_="fn-backref"):
                back = back or first.find("a", href=True)["href"]
                first.decompose()
        blocks = cell_blocks(body, s)
        head = blocks[0] if blocks and blocks[0].name == "p" else None
        if head is None:
            head = s.new_tag("p")
            blocks.insert(0, head)
        head.insert(0, NavigableString("] "))
        if back is not None:
            a = s.new_tag("a", href=back)
            a.string = name
            head.insert(0, a)
        else:
            head.insert(0, NavigableString(name))
        head.insert(0, NavigableString("["))
        if note.get("id"):
            head["id"] = note["id"]
        box = s.new_tag("div")
        for b in blocks:
            box.append(b)
        note.replace_with(box)


def sidenotes(el, s):
    """Tufte-style sidenotes: <label class="sidenote-number"><sup>1</sup>
    </label><span class="sidenote">...<span class="sidenote-mark">1</span>
    text</span>, written INSIDE the sentence and moved to the margin by CSS.
    In document order the note splits its own sentence: "chunks¹1 What's in
    a name? ... of all the same size." (every note on gingerbill.org's six
    allocator chapters). The number stays where it was, as a footnote
    reference, and the note follows the paragraph it belongs to."""
    n = 0
    for note in el.select("span.sidenote, span.marginnote"):
        mark = note.select_one(".sidenote-mark")
        label = note.find_previous_sibling("label")
        n += 1
        num = (mark.get_text(strip=True) if mark else "") or \
            (label.get_text(strip=True) if label else "") or str(n)
        if mark:
            mark.decompose()
        if label is not None:
            label.replace_with(raw_md(s, "[^" + num + "]"))
        else:
            note.insert_before(raw_md(s, "[^" + num + "]"))
        for inp in note.find_previous_siblings("input", class_="margin-toggle"):
            inp.decompose()
        block = note.find_parent(["p", "li", "div", "blockquote", "td"])
        p = s.new_tag("p")
        p.append(raw_md(s, "[^" + num + "]:"))
        p.append(NavigableString(" "))
        note.extract()
        first = True
        for t in list(note.descendants):
            pass
        for k in list(note.children):
            p.append(k.extract())
        # unwrap the entry wrapper and trim the gap the mark left
        for w in p.select("span.sidenote-entry"):
            w.unwrap()
        p.smooth()
        for t in p.find_all(string=True):
            if type(t) is NavigableString and t.previous_sibling is not None \
                    and t.previous_sibling.name == "code" and t.previous_sibling is p.contents[0]:
                t.replace_with(NavigableString(" " + str(t).lstrip()))
                break
        if block is not None and block.name == "p":
            anchor = block
            while anchor.next_sibling is not None and getattr(
                    anchor.next_sibling, "get", lambda *_: None)("data-sidenote"):
                anchor = anchor.next_sibling
            p["data-sidenote"] = "1"
            anchor.insert_after(p)
        elif block is not None:
            block.append(p)
        else:
            el.append(p)


def qandaset(el, s):
    """DocBook's question-and-answer set (the valgrind FAQ): a two-column
    layout table, <tr class="question"> with the number in the first cell
    and the question in bold in the second, <tr class="answer"> with an
    empty first cell. As a table it was flattened to "3.2. My program dies
    like this: or like this: ..." on one line with the question's listings
    hoisted below the answer. Each question is a heading (number and first
    line, one level below the heading above it); what follows in the
    question cell and the whole answer cell are ordinary blocks."""
    for table in el.select("div.qandaset table"):
        rows = [r for r in table.find_all("tr") if r.find_parent("table") is table]
        if not any("question" in (r.get("class") or []) for r in rows):
            continue
        level = 1
        for prev in table.find_all_previous(["h1", "h2", "h3", "h4", "h5"]):
            if el in prev.parents:
                level = int(prev.name[1]) + 1
            break
        box = s.new_tag("div")
        for r in rows:
            cells = r.find_all(["td", "th"], recursive=False)
            if not cells:
                continue
            kind = r.get("class") or []
            if "question" in kind and len(cells) > 1:
                h = s.new_tag("h%d" % min(level, 6))
                for a in cells[0].find_all("a"):
                    if a.get("name") or a.get("id"):
                        h.append(a.extract())
                num = cells[0].get_text(" ", strip=True)
                if num:
                    h.append(NavigableString(num + " "))
                first = next((k for k in cells[1].children
                              if getattr(k, "name", None) or str(k).strip()), None)
                if getattr(first, "name", None) in ("b", "strong", "p"):
                    inner = first.extract()
                    for b in inner.find_all(["b", "strong"]):
                        b.unwrap()
                    for k in list(inner.children):
                        h.append(k.extract())
                box.append(h)
                for b in cell_blocks(cells[1], s):
                    box.append(b)
            else:
                for c in cells:
                    for b in cell_blocks(c, s):
                        box.append(b)
        table.replace_with(box)


def raw_block(s, text):
    """Literal markdown of several lines (display maths): a listing whose
    text is wrapped in the raw_md markers; the clean pass drops the fence
    around it."""
    pre, code = s.new_tag("pre"), s.new_tag("code")
    code["data-code"] = "1"
    code.string = _RAW_OPEN + text + _RAW_CLOSE + "\n"
    pre.append(code)
    return pre


def _tex(text, keep_lines=False):
    text = text.strip()
    if keep_lines:
        return "\n".join(l.rstrip() for l in text.split("\n"))
    return " ".join(text.split())


def mathjax(el, s, page):
    """TeX the browser would have typeset. Sphinx (and every MathJax page)
    ships the source between \\( \\) and \\[ \\]; pandoc reads the backslash
    as an escape, so "\\(X_0\\)" came out "\\\\X_0\\\\" with the parentheses
    eaten (113 formulas of Mathematics in Lean, the kitchen-sink page).
    The library's convention: inline $tex$, display $$ on its own lines
    above and below, an equation number after the closing $$.

    sphinx.ext.imgmath pages have a PNG per formula instead, which is not in
    the cache, with the TeX as its alt text (114 on one ns-3 page, where
    pandoc also altered "\\;" and "\\{" inside the alt)."""
    for sp in el.select("span.math, div.math"):
        if sp.find_parent("pre") is not None:
            continue
        img = sp.find("img")
        eq = sp.select_one("span.eqno")
        num = ""
        if eq is not None:
            for a in eq.find_all("a"):
                a.decompose()
            num = " ".join(eq.get_text().split())
            eq.decompose()
        if img is not None and sp.name == "div":
            tex = _tex(img.get("alt") or "", True)
            if not tex:
                continue
            new = raw_block(s, "$$\n" + tex + "\n$$" + (" " + num if num else ""))
        else:
            txt = sp.get_text()
            m = re.fullmatch(r"\s*\\\[(.*)\\\]\s*", txt, re.S)
            m2 = re.fullmatch(r"\s*\\\((.*)\\\)\s*", txt, re.S)
            if m:
                new = raw_block(s, "$$\n" + _tex(m.group(1)) + "\n$$" + (" " + num if num else ""))
            elif m2:
                new = raw_md(s, "$" + _tex(m2.group(1)) + "$")
            else:
                continue
        if sp.get("id"):
            holder = s.new_tag("span", id=sp["id"])
            sp.insert_before(holder)
        sp.replace_with(new)
    for img in el.select('img.math, img[src*="_images/math/"]'):
        tex = img.get("alt") or ""
        if not tex.strip():
            continue
        par = img.parent
        if par is not None and par.name == "p" and not par.get_text(strip=True) \
                and len(par.find_all("img")) == 1:
            par.replace_with(raw_block(s, "$$\n" + _tex(tex, True) + "\n$$"))
        else:
            img.replace_with(raw_md(s, "$" + _tex(tex) + "$"))
    if not page:
        return
    # Loose text straight inside a block container holding "$$...$$" (Hugo
    # pages whose markdown renderer gave up on a display formula and left it,
    # with the paragraph after it, as bare text for KaTeX's auto-render: the
    # formula was welded into the next paragraph). Display maths becomes its
    # own block, the text around it paragraphs.
    for node in list(el.find_all(string=True)):
        if type(node) is not NavigableString or "$$" not in node:
            continue
        par = node.parent
        if par is None or par.name not in ("div", "article", "section", "main", "body"):
            continue
        parts = re.split(r"\$\$(.+?)\$\$", str(node), flags=re.S)
        if len(parts) < 3:
            continue
        for k, part in enumerate(parts):
            if k % 2:
                node.insert_before(raw_block(s, "$$\n" + _tex(part, True).strip("\n") + "\n$$"))
            elif part.strip():
                p_ = s.new_tag("p")
                p_.string = " ".join(part.split())
                node.insert_before(p_)
        node.extract()
    # Any other MathJax page: the delimiters are in the text itself.
    for node in list(el.find_all(string=True)):
        if type(node) is not NavigableString or "\\" not in node:
            continue
        if node.find_parent(["pre", "code", "script", "style", "textarea"]):
            continue
        txt = str(node)
        par = node.parent
        m = re.fullmatch(r"\s*\\\[(.+?)\\\]\s*", txt, re.S)
        if m and par is not None and par.name in ("p", "div") and \
                not [k for k in par.children if k is not node and
                     (getattr(k, "name", None) or str(k).strip())]:
            par.replace_with(raw_block(s, "$$\n" + _tex(m.group(1)) + "\n$$"))
            continue
        parts = re.split(r"(\\\(.+?\\\)|\\\[.+?\\\])", txt, flags=re.S)
        if len(parts) < 3:
            continue
        new = []
        for k, part in enumerate(parts):
            if k % 2 == 0:
                if part:
                    new.append(NavigableString(part))
            elif part.startswith("\\("):
                new.append(raw_md(s, "$" + _tex(part[2:-2]) + "$"))
            else:
                new.append(raw_md(s, "$$" + _tex(part[2:-2]) + "$$"))
        for n in new:
            node.insert_before(n)
        node.extract()


def unlink_self_images(el):
    """An image wrapped in a link to itself - the full-size file a browser
    opens on click (Sphinx's scaled figures, WordPress and Blogger
    thumbnails, Substack's lightbox) - is written "[![alt](x)](x)": the
    same URL twice and nothing gained, since the viewer cannot open either.
    The link goes when it points at the picture or at its full-size
    original; a picture that links somewhere else keeps its link."""
    def stem(u):
        if "substackcdn.com/image/fetch/" in u and "/http" in u:
            # Substack's resizer: ".../fetch/<options>/<encoded original>"
            u = u[u.index("/http", u.index("/image/fetch/")) + 1:]
        if base and u and not u.startswith(("data:", "#")):
            u = urljoin(base, u)     # "/img/x.png" vs "https://site/img/x.png"
        u = u.split("#")[0].split("?")[0]
        u = re.sub(r"^https?:", "", u)
        # thumbnail suffixes: -300x200.png (WordPress), /s320/ (Blogger),
        # _thumb, .thumbnail
        u = re.sub(r"-\d+x\d+(?=\.\w+$)", "", u)
        u = re.sub(r"/(?:s\d+(?:-[a-z0-9-]+)?|w\d+(?:-h\d+)?(?:-[a-z0-9-]+)?)/", "/", u)
        return u
    for a in el.find_all("a", href=True):
        imgs = a.find_all("img")
        if len(imgs) != 1 or a.get_text(strip=True):
            continue
        img = imgs[0]
        src = img.get("src") or ""
        cands = [src, img.get("data-src") or "", img.get("data-orig-file") or ""]
        cands += [c.strip().split(" ")[0] for c in (img.get("srcset") or "").split(",")]
        href = a["href"]
        if href.startswith("#"):
            continue
        if any(c and stem(c) == stem(href) for c in cands):
            a.unwrap()


def drop_toc(el):
    """The page's own table of contents, when the markup says that is what
    it is: pod2html's <ul id="index">, kramdown's #markdown-toc, pandoc's
    #TOC, a .toc / .table-of-contents / #toc box (Hugo, mkdocs, Jekyll
    themes, WordPress plugins). The viewer has its own outline, and at the
    top of a page the list is a screenful of links to the lines below it.
    Only a box whose every link is an in-page fragment goes, so an article
    that merely has a class named "toc" on something else is not touched."""
    for box in el.select("ul#index, #markdown-toc, #TOC, #toc, .toc, "
                         "#table-of-contents, .table-of-contents, "
                         "div.toc-container, details.toc, #TableOfContents"):
        if box.parent is None or box is el:
            continue
        links = box.find_all("a", href=True)
        if len(links) < 2 or not all(a["href"].startswith("#") or
                                     "#" in a["href"] for a in links):
            continue
        if not all(a["href"].startswith("#") for a in links):
            continue
        # prose inside the box beyond the links and a short title
        rest = box.get_text(" ", strip=True)
        for a in links:
            rest = rest.replace(a.get_text(" ", strip=True), "", 1)
        if len(rest.split()) > 6:
            continue
        prev = box.find_previous_sibling()
        if prev is not None and prev.find("a") is None and re.fullmatch(
                r"(?:table of contents|contents|on this page|in this (?:article|post))\s*:?",
                " ".join(prev.get_text().split()), re.I):
            prev.decompose()
        box.decompose()
    # A list of in-page links under a "Table of contents" title, with no
    # class to say so (interrupt.memfault.com, doar.e), and a title left
    # alone once its <nav> went with the generic drop list (bitdefender's
    # aside, gregorygaines): the title goes too (ruling 5).
    _title = re.compile(r"(?:table of contents|contents|on this page|in this (?:article|post))\s*:?",
                        re.I)
    for h in el.find_all(re.compile(r"^(?:h[1-6]|p|div)$")):
        if h.parent is None or h is el or h.find("a") is not None \
                or not _title.fullmatch(" ".join(h.get_text().split())):
            continue
        nxt = h.find_next_sibling()
        between = h.next_sibling
        while between is not None and between is not nxt:
            if getattr(between, "name", None) is None and str(between).strip():
                nxt = h   # prose follows: a real section, leave it
                break
            between = between.next_sibling
        if nxt is h:
            continue
        if nxt is not None and nxt.name in ("ul", "ol", "nav"):
            links = nxt.find_all("a", href=True)
            rest = nxt.get_text(" ", strip=True)
            for a in links:
                rest = rest.replace(a.get_text(" ", strip=True), "", 1)
            if len(links) >= 2 and all(a["href"].startswith("#") for a in links) \
                    and not rest.strip(" •-·|"):
                nxt.decompose()
                h.decompose()
            continue
        if nxt is None or re.fullmatch(r"h[1-6]", nxt.name or ""):
            par = h.parent
            h.decompose()
            while par is not None and par is not el and not par.get_text(strip=True) \
                    and par.find(["img", "pre", "table", "video", "iframe"]) is None:
                up = par.parent
                par.decompose()
                par = up


def drop_empty_quotes(el):
    """A <blockquote> with nothing in it (docutils writes one for an
    indented comment, a theme for an empty epigraph) is printed as a lone
    ">" line."""
    for bq in el.find_all("blockquote"):
        if not bq.get_text(strip=True) and bq.find(
                ["img", "pre", "table", "hr", "video", "audio", "iframe"]) is None:
            if bq.find(id=True) is None and not bq.get("id"):
                bq.decompose()


def drop_icon_fonts(el):
    """An icon drawn by a font class on an empty element, <em class="fa
    fa-file-code"></em> or <i class="fa-solid fa-code">&nbsp;</i> (every
    LIEF page title and menu entry), shows nothing in text and leaves its
    padding behind: "#  C++", "[ C++](url)", "* *API"."""
    for t in el.find_all(["i", "em", "span"]):
        # (an icon inside an icon already removed: docs.docker.com's
        # span.ui-icon wrappers crashed the whole page)
        if t.decomposed or t.parent is None:
            continue
        cls = t.get("class") or []
        if not any(re.match(r"(fa[srlbd]?|fa-[\w-]+|glyphicon(-[\w-]+)?|"
                            r"icon(-[\w-]+)?|bi(-[\w-]+)?|octicon(-[\w-]+)?|"
                            r"material-icons)$", c) for c in cls):
            continue
        if t.get_text().replace("\u00a0", " ").strip() or t.find(["img", "svg"]):
            continue
        nxt = t.next_sibling
        if type(nxt) is NavigableString and str(nxt)[:1] in (" ", "\u00a0") \
                and t.previous_sibling is None:
            nxt.replace_with(NavigableString(str(nxt).lstrip(" \u00a0")))
        t.decompose()


_PRE_IDS = set()


def anchors_in_pre(el):
    """An id INSIDE a listing: the tokens of a Sphinx production list
    (<pre><strong id="grammar-token-ualpha">ualpha</strong> ::= ...), the
    <a name> targets of Xen's one-<pre> header pages. Links jump to that
    line, so the marker is written where the id is and travels through the
    listing's text; recorded before the block instead, all of a grammar's
    tokens landed on the fence line."""
    for pre in el.find_all("pre"):
        for node in pre.find_all(True):
            i = node.get("id") or (node.get("name") if node.name == "a" else None)
            if not i or i in _PRE_IDS:
                continue
            _PRE_IDS.add(i)
            node.insert_before(NavigableString(_ANC_OPEN + i + _ANC_CLOSE))
            if node.get("id"):
                del node["id"]
            if node.name == "a" and node.get("name"):
                del node["name"]


def flatten_nested_links(el):
    """An <a> inside an <a> (a cross-reference inside a linked signature or
    caption) is invalid HTML that pandoc writes as a link inside a link's
    text, "[a [b](u2) c](u1)", which no markdown reader resolves. The outer
    link is the one the author put around the whole phrase."""
    for a in el.find_all("a", href=True):
        for inner in a.find_all("a"):
            inner.unwrap()


def drop_empty_links(el):
    """Remove every <a href> that shows the reader nothing, because pandoc
    writes it as a bare "[](url)". Every case in the frozen library is an icon
    the cache cannot carry: MediaWiki's thumbnail "Enlarge" button is an empty
    <a> inside div.magnify drawn with a CSS background (24 on the OSDev wiki),
    and learncpp (57) and rayanfam (220) hang a font-awesome permalink icon off
    every heading. An <a> around a picture is not empty, so it stays."""
    for a in el.find_all("a", href=True):
        if a.get_text(strip=True):
            continue
        if a.find(["img", "svg", "picture", "video", "audio", "object",
                   "embed", "iframe", "canvas"]):
            continue
        a.decompose()


def lift_stray_list_children(el):
    """A <p>, <i> or nested <ol> written as a direct child of a list, rather
    than inside an <li>, is invalid HTML and pandoc silently discards it: the
    RS-232 handshake on OSDev's Serial Port lost the two paragraphs that mark
    where link establishment ends and transmission begins, and the EITHER / OR
    that separate its two alternatives. Move each stray into the <li> before it
    (or ahead of the list, if it comes first), which is where it reads, and the
    numbering of the real items is left alone. An inline stray gets a space in
    front of it, or it welds onto the last word of the item it joins
    ("Link establishment:EITHER")."""
    block = {"p", "div", "ol", "ul", "dl", "table", "pre", "blockquote",
             "figure", "h1", "h2", "h3", "h4", "h5", "h6", "hr"}
    for lst in el.find_all(["ol", "ul"]):
        prev = None
        for child in list(lst.children):
            if getattr(child, "name", None) is None:
                continue
            if child.name == "li":
                prev = child
                continue
            child.extract()
            if prev is None:
                lst.insert_before(child)
            else:
                if child.name not in block and prev.get_text(strip=True):
                    prev.append(NavigableString(" "))
                prev.append(child)


def drop_note_roles(el):
    """pandoc's HTML reader turns <a role="doc-noteref"> and the element it
    points at into a footnote of its own, renumbered from 1 in document
    order and silently DROPPED when the target is not shaped as it expects
    (kramdown's and docutils' notes, a reference inside a table cell). The
    notes have been written out by footnotes() / docutils_notes() by now,
    under the page's own numbers, so the roles must not reach pandoc."""
    for t in el.find_all(attrs={"role": re.compile(r"^doc-")}):
        del t["role"]
    for t in el.find_all(attrs={"epub:type": True}):
        del t["epub:type"]


def drop_link_titles(el):
    """Delete every link's title attribute.

    A title is hover text. pandoc keeps it as a markdown link title, and a text
    viewer has no hover, so it prints: Sphinx sets one on every cross-reference
    (`[ELF](#pwnlib.elf.elf.ELF "pwnlib.elf.elf.ELF")`) and intersphinx adds
    `"(in Python v3.14)"` to every link into another project - 3,606 pages of
    the cache carried them. Nothing a title says is missing from the link text
    or the destination."""
    for a in el.find_all(["a", "img", "abbr"]):
        if a.get("title") is not None:
            del a["title"]
    # a link with no target ("<a href="">Cilium Slack</a>", a "#" that goes
    # nowhere): the words stay, the "[x]()" goes
    for a in el.find_all("a", href=True):
        # (and a bare "#": Sphinx writes a :doc: reference to the page it
        # sits on as href="#" - 272 on the kernel site, "refer to
        # [Workqueue](#)" - a link that goes nowhere: the words stay)
        if a["href"].strip() in ("", "#") and not a.get("id") and not a.get("name"):
            a.unwrap()


# Anchor markers. A page's ids are what `#fragment` links and the symbol index
# point at, and markdown has nowhere to keep them, so following such a link in
# the viewer used to do nothing. With the "anc" opt every id travels through
# pandoc as a private-use-delimited token in the text; the clean pass removes
# the tokens again and writes "id<TAB>line" to a sidecar file (clean opt
# anc=PATH), so the viewer can jump to the line. Private-use characters are
# used because pandoc passes them through untouched and no page contains them.
_ANC_OPEN, _ANC_CLOSE = "", ""
_CALL_OPEN, _CALL_CLOSE = "", ""

# Literal markdown. Some things this tool writes are markdown syntax that
# pandoc must not escape: a footnote reference "[^1]", TeX between dollars.
# pandoc writes a code span's content byte for byte, so the text travels as
# <code> wrapped in two more private-use characters and the clean pass removes
# the wrapping together with the backticks pandoc put around it.
_RAW_OPEN, _RAW_CLOSE = "\ue004", "\ue005"


_FN_BEGIN, _FN_END = "\ue006", "\ue007"

# A quoted box's title paragraph that starts with this is followed by the
# body on the very next line, as a callout marker is (ruling 3): a docutils
# sidebar "> **Tutorial**" / "> body".
_TIGHT = "\ue008"


def raw_md(s, text):
    code = s.new_tag("code")
    code.string = _RAW_OPEN + text + _RAW_CLOSE
    return code



def mark_anchors(el):
    done = set()

    def token(i):
        return NavigableString(_ANC_OPEN + i + _ANC_CLOSE)

    for node in el.find_all(True):
        i = node.get("id") or (node.get("name") if node.name == "a" else None)
        if not i or i in done or i in _PRE_IDS:
            continue
        done.add(i)
        # A label written between the rows of a table, not in a cell (old
        # docutils: <table><span id="v4l2-capability"></span><caption>): the
        # rebuilt table has no place for it and the label was lost.
        tbl = node.find_parent("table")
        if tbl is not None and node.name not in ("td", "th", "caption") and \
                node.find_parent(["td", "th", "caption"]) is None:
            (tbl.find_parent("table") or tbl).insert_before(token(i))
            continue
        # Nothing may be written into a listing (a grammar production's
        # tokens carry ids inside the <pre>); the block's first line is as
        # close as a marker can get.
        pre = node if node.name == "pre" else node.find_parent("pre")
        if pre is not None:
            pre.insert_before(token(i))
            continue
        if re.fullmatch(r"h[1-6]", node.name):
            node.insert(0, token(i))
            continue
        # A section's id belongs on its heading, where the reader should land.
        head = None
        if node.name in ("section", "div", "article"):
            for ch in node.children:
                nm = getattr(ch, "name", None)
                if nm is None and not str(ch).strip():
                    continue
                if nm and re.fullmatch(r"h[1-6]", nm):
                    head = ch
                break
        if head is not None:
            head.insert(0, token(i))
        elif node.name in ("table", "tr", "td", "th", "thead", "tbody",
                           "ul", "ol", "dl", "figure", "blockquote", "div",
                           "section", "article", "img"):
            # Text inside a table would change the column widths pandoc pads
            # to, and loose text inside a list is not valid; a marker before
            # the block lands on the block's first line instead.
            cell_ = node.find_parent(["td", "th"]) if node.name not in (
                "table", "tr", "td", "th", "thead", "tbody") else None
            if cell_ is not None and cell_.find_parent("table") is node.find_parent("table"):
                # a block inside a cell (a figure in a list-table): its row
                # is where the reader should land; the clean pass re-pads
                # the table the token widened
                cell_.insert(0, token(i))
                continue
            tgt = node.find_parent("table") or node
            tgt.insert_before(token(i))
        else:
            # an <li id> whose text is in a <p>: the marker goes into the
            # paragraph, or the item opened with an empty "- " line
            if node.name in ("li", "dd", "dt"):
                first = next((k for k in node.children
                              if getattr(k, "name", None) or str(k).strip()), None)
                if getattr(first, "name", None) == "p":
                    first.insert(0, token(i))
                    continue
            node.insert(0, token(i))


def _cells(line):
    """A pipe-table row's cells: split on "|" outside code spans, "\\|" kept."""
    out, cur, tick, i = [], "", 0, 0
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body) and not tick:
            cur += body[i:i + 2]
            i += 2
            continue
        if ch == "`":
            j = i
            while j < len(body) and body[j] == "`":
                j += 1
            run = j - i
            tick = run if not tick else (0 if tick == run else tick)
            cur += body[i:j]
            i = j
            continue
        if ch == "|" and not tick:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    if cur.strip():
        out.append(cur)
    return [c.strip() for c in out]


def realign_table(rows):
    """Re-pad a pipe table pandoc wrote with aligned columns after the clean
    pass shortened a cell (a literal-markdown wrapper removed), so the
    columns line up again. pandoc's unpadded form ("|----|----|", used when
    the table is too wide to align) has nothing to keep and is returned as
    it is."""
    if len(rows) < 2 or not re.fullmatch(r"[ \t>]*\|[-:| ]+\|[ \t]*", rows[1]):
        return rows
    prefix = re.match(r"[ \t>]*", rows[0]).group(0)
    grid_ = [_cells(r[len(prefix):]) for r in rows]
    n = len(grid_[1])
    if any(len(g) != n for g in grid_):
        return rows
    seps = grid_[1]
    if all(re.fullmatch(r":?-{1,4}:?", c) for c in seps) and len(set(seps)) == 1 \
            and len(rows[0]) != len(rows[1]):
        return rows   # the unpadded form
    import unicodedata

    def dw(t):
        # display width, as pandoc pads: wide and full-width characters
        # (✅, CJK) take two columns
        return sum(2 if unicodedata.east_asian_width(ch) in "WF" else
                   0 if unicodedata.combining(ch) else 1 for ch in t)

    width = [max(3, max(dw(g[j]) for k, g in enumerate(grid_) if k != 1))
             for j in range(n)]
    out = []
    for k, g in enumerate(grid_):
        cells = []
        for j, c in enumerate(g):
            if k == 1:
                left, right = c.startswith(":"), c.endswith(":")
                # pandoc's delimiter cell spans the padding: width + 2
                cells.append((":" if left else "-") + "-" * width[j] + (":" if right else "-"))
            else:
                pad = width[j] - dw(c)
                if seps[j].endswith(":") and not seps[j].startswith(":"):
                    cells.append(" " + " " * pad + c + " ")
                elif seps[j].endswith(":") and seps[j].startswith(":"):
                    cells.append(" " + " " * (pad // 2) + c + " " * (pad - pad // 2) + " ")
                else:
                    cells.append(" " + c + " " * pad + " ")
        out.append(prefix + "|" + "|".join(cells) + "|")
    return out


if mode == "clean":
    # trailing empty lines of a listing (keep_trailing_blanks)
    if _KEEP_BLANK in raw:
        raw = re.sub(r"^([ \t>]*)" + _KEEP_BLANK + r"[ \t]*$", lambda m: m.group(1).rstrip(), raw, flags=re.M)
        raw = raw.replace(_KEEP_BLANK, "")
    # Post-pandoc pass over the markdown. Three jobs, all of which have to know
    # where the code blocks are, so they share one walk:
    #
    # 1. Rewrite each fence's info string to a real language or to nothing (see
    #    _LANGS). It runs here rather than in the HTML because pandoc writes an
    #    indented block, not a bare fence, for a <pre> carrying no attribute at
    #    all, so the label cannot simply be dropped upstream.
    # 2. Normalise U+00A0 to a plain space INSIDE a fence. A wiki author who
    #    types a non-breaking space in a listing (the OSDev wiki's HTML carries
    #    1,088 &#160; entities, 551 of them landing inside a fence on 92
    #    articles) hands the reader code that does not compile: gcc reads
    #    `asm ("movl %1,<U+00A0>%%eax;` as a stray byte, not as whitespace. In
    #    prose a non-breaking space is deliberate typography, so this only ever
    #    touches the interior of a code block, never a fence marker and never a
    #    line outside a fence.
    # 3. With "listsep": drop the lone "&nbsp;" paragraph pandoc writes between
    #    two adjacent lists to stop them merging when the markdown is
    #    re-parsed. We show the markdown as text, so the reader just sees the
    #    raw entity; the blank line on either side of it already separates the
    #    two lists on screen. It is opt-in because it rewrites a page that has
    #    no other reason to change, and only the OSDev wiki (whose source makes
    #    a fresh <ul> at every blank line in a list) has it in quantity.
    #
    # The fence tracker follows CommonMark: a block ends only on a fence of the
    # same character, at least as long as the one that opened it, and with no
    # info string. Matching on the character alone closed an outer ```` block
    # at the first ``` line inside it, and then read the rest of the code as
    # prose with fences of its own. The prefix allows blockquote markers,
    # because pandoc indents a quoted listing behind "> " and the two herd7
    # pages that quote a session that way kept their bogus label without it.
    if "gitbookmd" in opts:
        # A GitBook page fetched as its own Markdown (append ".md" to the page
        # URL), used when the served HTML renders code as nested styled <div>s
        # with no <pre>, so an HTML extract would mangle every listing - the
        # same reason the 0xten dojo chapter froze GitBook markdown. The .md is
        # already clean GFM (fenced blocks, tabs intact); this strips only the
        # GitBook furniture around it: the leading "available as Markdown /
        # llms.txt" doc-index blockquote, and the Liquid shortcodes GitBook
        # wraps blocks in. Shortcode markers never sit inside a code fence (they
        # frame it), so a whole-text pass is safe and runs before the fence
        # loop. {% code title="X" %} keeps its filename as a bold caption; the
        # {% hint %}/{% file %} wrappers are dropped to leave their inner text;
        # {% embed url="<U>" %} becomes the bare autolink (as the gitbook opt
        # does) and its {% endembed %} is dropped.
        lines = raw.split("\n")
        i = 0
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i < len(lines) and lines[i].lstrip().startswith(">") and "llms.txt" in lines[i]:
            del lines[i]
            if i < len(lines) and not lines[i].strip():
                del lines[i]
        kept = []
        for line in lines:
            st = line.strip()
            m = re.match(r'\{%\s*code\s+title="([^"]*)"\s*%\}', st)
            if m:
                kept.append("**" + m.group(1) + "**")
                continue
            line = re.sub(r'\{%\s*embed\s+url="<?([^"<>]+)>?"\s*%\}', r"<\1>", line)
            if re.match(r"\{%\s*(endcode|hint\b[^%]*|endhint|file\b[^%]*|"
                        r"endfile|endembed)\s*%\}$", st):
                continue
            kept.append(line)
        raw = "\n".join(kept)

    if "$`" in raw:
        # A formula pandoc writes in GitLab's form over several lines
        # ($`\begin{matrix} ... \end{matrix}`$, a MediaWiki <math> holding
        # line breaks): the line-by-line rewrite below cannot see both ends.
        # Alone in its paragraph it is display maths, "$$" on lines of their
        # own (ruling 8); inside a sentence it is inline "$...$".
        # (only a "$`" / "`$" whose backtick is not part of a code span on
        # its line: NASM's "| `$`, current address |" ends a span in "$`")
        def _free(line, pos):
            return not any(m.start() <= pos < m.end() for m in
                           re.finditer(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", line))

        def _opener(line, start=0):
            k = line.find("$`", start)
            while k >= 0 and not _free(line, k + 1):
                k = line.find("$`", k + 1)
            return k

        def _closer(line, start=0):
            k = line.find("`$", start)
            while k >= 0 and not _free(line, k):
                k = line.find("`$", k + 1)
            return k
        _src, _dst, _i, _fence = raw.split("\n"), [], 0, None
        while _i < len(_src):
            _line = _src[_i]
            _fm = re.match(r"^[ \t>]*(`{3,}|~{3,})", _line)
            if _fm:
                if _fence is None:
                    _fence = _fm.group(1)
                elif _line.strip(" \t>").startswith(_fence[0] * len(_fence)):
                    _fence = None
                _dst.append(_line); _i += 1
                continue
            _k = _opener(_line)
            if _fence is None and _k >= 0 and _closer(_line, _k + 2) < 0:
                _j = _i + 1
                while _j < len(_src) and _j < _i + 60 and _closer(_src[_j]) < 0 \
                        and _src[_j].strip(" \t>"):
                    _j += 1
                if _j < len(_src) and _closer(_src[_j]) >= 0:
                    _pre = re.match(r"^([ \t>]*)", _line).group(1)
                    _end = _closer(_src[_j])
                    _tail = _src[_j][_end + 2:]
                    _body = [_line[_k + 2:]] + [l[len(_pre):] if l.startswith(_pre) else l.lstrip(" \t>")
                                                for l in _src[_i + 1:_j]] + \
                        [(_src[_j][len(_pre):] if _src[_j].startswith(_pre) else _src[_j].lstrip(" \t>"))[:_end - (len(_pre) if _src[_j].startswith(_pre) else len(_src[_j]) - len(_src[_j].lstrip(" \t>")))]]
                    if not _line[len(_pre):_k].strip() and not _tail.strip():
                        _q = _pre.rstrip()
                        _dst.append(_pre + "$$")
                        _dst.extend(_pre + b if b.strip() else _q for b in _body)
                        _dst.append(_pre + "$$")
                    else:
                        _dst.append(_line[:_k] + "$" + _body[0])
                        _dst.extend(_pre + b for b in _body[1:-1])
                        _dst.append(_pre + _body[-1] + "$" + _tail)
                    _i = _j + 1
                    continue
            _dst.append(_line); _i += 1
        raw = "\n".join(_dst)

    if _PARA_MARK in raw:
        # a paragraph break written inside a block by the gdocs opt: a new
        # paragraph at the block's indentation (a list item's text column,
        # a quote's ">")
        _out = []
        for _line in raw.split("\n"):
            if _PARA_MARK not in _line:
                _out.append(_line)
                continue
            _m = re.match(r"^((?:[ \t]*>)*[ \t]*)((?:[-*+]|\d+[.)])[ \t]+)?", _line)
            _q = re.match(r"^((?:[ \t]*>)*)", _line).group(1)
            _ind = _q + " " * (len(_m.group(0)) - len(_q))
            _parts = [x.lstrip(" \t") for x in _line.split(_PARA_MARK)]
            _out.append(_line.split(_PARA_MARK)[0].rstrip(" \t"))
            for _x in _parts[1:]:
                _out.append(_q.rstrip())
                _out.append(_ind + _x if _x else _q.rstrip())
        raw = "\n".join(_out)

    if "nolnw" in opts:
        # VuePress-style line-number gutters (div.line-numbers-wrapper, and
        # similar) survive a naive extraction as a run of bare-integer lines
        # "1, 2, 3, ..., N" inside a code fence: either interleaved before the
        # code in one fence, or as a whole numbers-only fenced block preceding
        # the real listing. Drop them (same algorithm as, and kept in sync with,
        # Resources/tools/strip_line_gutters.py). Only a run of >= 3 lines equal
        # to 1..N is touched, so a listing that legitimately starts with a
        # non-1 number, or a 1-2 line run, is never altered. pandoc's gfm output
        # always uses backtick fences, so matching backticks is sufficient.
        _ln_fence = re.compile(r"^\s*```")
        _ln_int = re.compile(r"^\s*\d+\s*$")
        _src, _dst, _i = raw.split("\n"), [], 0
        while _i < len(_src):
            _line = _src[_i]
            if _ln_fence.match(_line):
                _j, _run = _i + 1, []
                while _j < len(_src) and _ln_int.match(_src[_j]):
                    _run.append(int(_src[_j].strip()))
                    _j += 1
                if len(_run) >= 3 and _run == list(range(1, len(_run) + 1)):
                    if _j < len(_src) and _ln_fence.match(_src[_j]):
                        _i = _j + 1  # Shape B: drop whole numbers-only block
                        if _i < len(_src) and not _src[_i].strip():
                            _i += 1  # and one trailing blank line
                        continue
                    _dst.append(_line)  # Shape A: keep fence, drop the run
                    _i = _j
                    continue
            _dst.append(_line)
            _i += 1
        raw = "\n".join(_dst)

    # A footnote definition of several blocks (see footnotes()): everything
    # after its first line belongs to the note only if indented four columns.
    # A paragraph that continues after a hard break is indented the same way.
    if _FN_BEGIN in raw:
        _src, _dst, _in = raw.split("\n"), [], 0
        _multi = _FN_END in raw
        for _n, _line in enumerate(_src):
            if _FN_END in _line and not _line.replace(_FN_END, "").strip(" \t>"):
                _in = 0
                while _dst and not _dst[-1].strip():
                    _dst.pop()
                continue
            if _FN_BEGIN in _line:
                # multi-block if an end marker comes before the next note
                _in = 1
                for _l in _src[_n + 1:]:
                    if _FN_BEGIN in _l:
                        break
                    if _FN_END in _l:
                        _in = 2
                        break
                _dst.append(_line.replace(_FN_BEGIN, ""))
                continue
            if _in == 1 and not (_dst and _dst[-1].endswith("  ")):
                _in = 0
            _dst.append(("    " + _line) if (_in and _line.strip()) else _line)
        raw = "\n".join(_dst)

    # Literal markdown of several lines (see raw_block): the fence pandoc
    # put around it goes, the lines stay as they are.
    if _RAW_OPEN in raw:
        _src, _dst, _i = raw.split("\n"), [], 0
        while _i < len(_src):
            _m = re.match(r"^([ \t>]*)(`{3,})[ \t]*$", _src[_i])
            if _m and _i + 1 < len(_src) and \
                    _src[_i + 1][len(_m.group(1)):].startswith(_RAW_OPEN):
                _j = _i + 1
                while _j < len(_src) and _RAW_CLOSE not in _src[_j]:
                    _j += 1
                if _j + 1 < len(_src) and _src[_j + 1].strip(" \t>") == _m.group(2):
                    for _l in _src[_i + 1:_j + 1]:
                        _dst.append(_l.replace(_RAW_OPEN, "").replace(_RAW_CLOSE, ""))
                    _i = _j + 2
                    continue
            _dst.append(_src[_i])
            _i += 1
        raw = "\n".join(_dst)

    out, fence, width = [], "", 0
    retable = set()    # indexes into out of table rows a rewrite shortened
    for line in raw.split("\n"):
        # (a list marker may precede the fence too: "- ``` haskell" is how
        # pandoc opens an item that starts with a listing, and the lines of
        # such a block kept their U+00A0)
        m = re.match(r"^([ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d+[.)])[ \t]+)?)([`~]{3,})[ \t]*(\S*)[ \t]*$", line)
        if m and not fence:
            fence, width = m.group(2)[0], len(m.group(2))
            lang = fence_lang(m.group(3))
            line = m.group(1) + m.group(2) + (" " + lang if lang else "")
        elif m and fence == m.group(2)[0] and len(m.group(2)) >= width and not m.group(3):
            fence, width = "", 0
        elif fence:
            # (code is byte-exact, ruling 7: a U+00A0 in a listing - a `tree`
            # drawing, a Cloudflare "[email&#160;protected]" - is the page's.
            # The OSDev reason for folding it, copy-paste compilability, lost
            # to the ruling.)
            pass
        elif line.strip(" \t>") == "&nbsp;":
            # Unconditional since the viewer started rendering markdown: the
            # entity is pandoc's separator between two adjacent lists (or a
            # list and an indented block), never the page's own text, and it
            # showed as a literal "&nbsp;" line 12,000 times across the cache.
            # "listsep" used to gate this to the OSDev wiki; the opt is still
            # accepted and now means nothing.
            if out and not out[-1].strip():
                out.pop()  # it sits in its own paragraph: drop one of the two
            continue       # blank lines with it, and leave the lists one apart
        elif "nbsp" in opts:
            # Some WordPress sites (exodusintel) sprinkle U+00A0 through PROSE,
            # not typography but an extraction artifact left around links and
            # inline code (342 on 78 lines in one post), which breaks a word
            # search over the cache. In-fence NBSP is already normalised above;
            # this opt extends that to the prose of a page known to carry it, so
            # it is never on by default (a deliberate NBSP elsewhere is kept).
            line = line.replace("\u00a0", " ")
        if "gitbook" in opts:
            # GitBook's liquid {% embed url="<U>" %} shortcode survives to the
            # markdown as literal text that GFM does not interpret, burying a
            # clickable link. Unwrap it to the bare autolink the URL already is
            # (angle brackets added if the shortcode lacked them). Runs on fence
            # and prose lines alike; the shortcode never appears inside code.
            line = re.sub(r'\{%\s*embed\s+url="<?([^"<>]+)>?"\s*%\}',
                          r"<\1>", line)
        if not fence:
            # Sphinx/RTD/MkDocs headerlink permalinks survive pandoc as a link
            # to a #fragment whose text is empty or just a permalink glyph - a
            # pilcrow, a "#", or (Font Awesome) a Private-Use-Area icon such as
            # U+F0C1 - hung off every heading: `[<glyph>](#anchor "Link to this
            # heading")`. drop_permalinks/drop_empty_links miss it at the HTML
            # stage (the glyph is real link text, or is drawn by CSS). Strip any
            # fragment link whose TITLE marks it a permalink, then the remaining
            # empty/glyph-only forms. A real cross-ref like `[name](#x "name")`
            # keeps a non-glyph title/text and is untouched. Never in a fence.
            line = re.sub(r'\[[^\]]*\]\(#[^)]*"(?:Link to this heading|'
                          r'Permalink[^"]*)"\)', "", line)
            # (not "[\[](#a)", a link whose text is an escaped bracket: the
            # letters of a Texinfo printindex)
            line = re.sub(r'(?<!\\)\[[-¶§#⚓\s]*\]\(#[^)]*\)', "", line)
            # A "|" inside a code span in a pipe-table row splits the row in GFM
            # (pandoc writes `|` bare: bashguide's Pipe row lost a column); in a
            # table it is escaped even in code.
            if line.lstrip(" >").startswith("|") and "`" in line:
                line = re.sub(r"(`+)(.+?)\1", lambda m: m.group(1) + re.sub(r"(?<!\\)\|", r"\\|", m.group(2)) + m.group(1), line)
            # The admonition token written by the sphinx opt (see _KIND): the
            # first line of a quoted block, "> <token> optional title".
            line = re.sub(_CALL_OPEN + r"([A-Z]+)" + _CALL_CLOSE,
                          lambda m: "[!" + m.group(1) + "]", line)
            # Inline math. pandoc writes a formula it parsed (MathML with a
            # TeX annotation: KaTeX, MediaWiki) in GitLab's form, $`x^2`$;
            # the library's convention is the plain $x^2$ every other page
            # already has.
            if "$`" in line:
                was = line
                # (scanned together with ordinary code spans, so that
                # "`$A$` needs `$B$`" is not read as one formula)
                line = re.sub(r"\$`([^`\n]+)`\$|(`+)(?:(?!\2).)+?\2(?!`)",
                              lambda m: "$" + m.group(1) + "$" if m.group(1) else m.group(0),
                              line)
                if line != was and line.lstrip(" \t>").startswith("|"):
                    retable.add(len(out))
            # Literal markdown (see raw_md): drop the code span around it.
            if _RAW_OPEN in line:
                # two adjacent literal pieces ("[^2][^3]") are one code span
                # once pandoc has merged them
                line = line.replace(_RAW_CLOSE + _RAW_OPEN, "")
                line = re.sub(r"`+ ?" + _RAW_OPEN + "(.*?)" + _RAW_CLOSE + r" ?`+",
                              lambda m: m.group(1), line)
                if line.lstrip(" \t>").startswith("|"):
                    line = re.sub(r" *<br> *", "<br>", line)
                    retable.add(len(out))
        out.append(line)

    def _retable(lines_, marked):
        for n in sorted(marked):
            a = n
            while a > 0 and lines_[a - 1].lstrip(" \t>").startswith("|"):
                a -= 1
            b = n
            while b + 1 < len(lines_) and lines_[b + 1].lstrip(" \t>").startswith("|"):
                b += 1
            lines_[a:b + 1] = realign_table(lines_[a:b + 1])

    # pandoc pads an East-Asian "ambiguous" character (the "•" of a list
    # written into a cell) as two columns, so such a table comes out one
    # column too wide per bullet: re-pad it at its real width
    import unicodedata as _ud
    for _n, _l in enumerate(out):
        if _l.lstrip(" \t>").startswith("|") and any(
                ord(ch) > 127 and _ud.east_asian_width(ch) == "A" for ch in _l):
            retable.add(_n)
    _retable(out, retable)

    # A callout is written the way GitHub writes it: the marker line, then
    # the body on the very next line. pandoc sees marker and body as two
    # paragraphs and puts an empty quote line between them, which the viewer
    # draws as a box with a blank first row (every admonition of every
    # Sphinx, mkdocs and Hugo page). Blank quote lines stay only between the
    # body's own paragraphs.
    _call_re = re.compile(r"^([ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?(?:>[ \t]*)+)(?:" + _ANC_OPEN + ".*?" + _ANC_CLOSE
                          + r")*(?:\[![A-Z]+\]|" + _TIGHT + ")")
    tight, fence_ = [], ""
    for line in out:
        mf = re.match(r"^[ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d+[.)])[ \t]+)?([`~]{3,})", line)
        if mf:
            if not fence_:
                fence_ = mf.group(1)
            elif mf.group(1)[0] == fence_[0] and len(mf.group(1)) >= len(fence_):
                fence_ = ""
        elif not fence_ and len(tight) >= 1 and line.strip() and \
                not line.strip(" \t>") and _call_re.match(tight[-1]) and \
                line.count(">") == _call_re.match(tight[-1]).group(1).count(">"):
            continue
        tight.append(line)
    out = [l.replace(_TIGHT, "") for l in tight]
    # two empty quote lines in a row (a version note closing a list item in
    # a quote) are one
    _dd, fence_ = [], ""
    for line in out:
        mf = re.match(r"^[ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d+[.)])[ \t]+)?([`~]{3,})", line)
        if mf:
            fence_ = "" if fence_ and mf.group(1)[0] == fence_[0] else (fence_ or mf.group(1))
        elif not fence_ and _dd and ">" in line and not line.strip(" \t>") and \
                line.rstrip() == _dd[-1].rstrip():
            continue
        _dd.append(line)
    out = _dd

    # Anchor tokens (see mark_anchors). Each is removed and its id recorded
    # against the line it ends up on. A token that was the only thing on its
    # line (an id on a block, written before it) takes the line with it and
    # belongs to the next line that has text. This runs last, so the numbers
    # are the numbers of the file as written.
    _anc_re = re.compile(_ANC_OPEN + "(.*?)" + _ANC_CLOSE)
    final, anchors, pending = [], [], []
    retable, skip_quote = set(), None
    for line in out:
        if skip_quote is not None:
            # the empty quote line that followed an id-only quoted paragraph
            was, skip_quote = skip_quote, None
            if line.strip() and not line.strip(" \t>") and line.count(">") == was:
                continue
        # A page must not open with blank lines: an empty label span ahead of
        # the title (every Sphinx autodoc module page: <span id="x-y"></span>
        # <h1>) left one, and every anchor on the page was then one line off
        # against the file the viewer loads.
        if not final and not _anc_re.sub("", line).strip() and not _anc_re.search(line):
            continue
        ids = _anc_re.findall(line)
        if ids:
            # pandoc escapes "_" and friends in the id like any other text.
            ids = [re.sub(r"\\(.)", r"\1", i) for i in ids]
            if line.lstrip(" \t>").startswith("|"):
                # a token that opened a cell: the cell's own leading space
                # after it would double the gap
                line = re.sub(r"(\| )((?:" + _ANC_OPEN + ".*?" + _ANC_CLOSE + r")+) +",
                              r"\1\2", line)
            line = _anc_re.sub("", line)
            if not line.strip(" \t>"):
                pending.extend(ids)
                if ">" in line:
                    # An id-only paragraph INSIDE a quote (a labelled table
                    # in an indented block): the separator that goes with
                    # it is the empty quote line after it. Popping the blank
                    # line before it instead glued a bare ">" under the
                    # paragraph above the quote (v4.8 kernel-documentation).
                    skip_quote = line.count(">")
                    if final and final[-1].strip() and not final[-1].strip(" \t>") \
                            and final[-1].count(">") == skip_quote:
                        final.pop()
                        skip_quote = None
                elif final and not final[-1].strip():
                    final.pop()
                continue
            if line.lstrip(" \t>").startswith("|"):
                # an id inside a cell widened its column while pandoc padded
                retable.add(len(final))
        if line.strip() and (pending or ids):
            for i in pending + ids:
                anchors.append((i, len(final) + 1))
            pending = []
        final.append(line)
    for i in pending:
        anchors.append((i, max(1, len(final))))
    _retable(final, retable)
    anc_path = opt("anc")
    if isinstance(anc_path, str) and anc_path:
        with open(anc_path, "w", encoding="utf-8") as fh:
            for i, n in anchors:
                fh.write("%s\t%d\n" % (i, n))
    if opt("media"):
        final = localise_images(final, opt("media"))
    sys.stdout.write("\n".join(final))
    sys.exit(0)

# fasterthanli.me writes its listings as <code class="scroll-wrapper"> inside a
# <figure>, NOT inside a <pre>. libxml2's HTML parser drops whitespace-only
# text nodes it considers ignorable and makes an exception only for <pre> (and
# friends), so parsing the page as served silently DELETES the leading
# indentation and the blank lines of every listing whose line begins with one
# of the author's <a-c>/<a-f> highlight tags: the packer book's first assembly
# block lost 8 spaces on 9 of its 14 lines. html.parser collapses it too; only
# html5lib preserves it, and this tool requires lxml on purpose (see above), so
# the repair is to rename the element in the BYTE STREAM, before any parser
# sees it. Verified on all 18 chapters: 1,584 of 1,584 code blocks then match
# html5lib's reading of the untouched source exactly. Both counts are asserted,
# because the rewrite is only safe while every code figure closes the same way.
if opt("ftl"):
    _o = raw.count('<code class="scroll-wrapper">')
    _c = raw.count("</code></figure>")
    if _o != _c:
        sys.exit("webextract.py: %d code figures open but %d close as expected"
                 % (_o, _c))
    raw = (raw.replace('<code class="scroll-wrapper">', '<pre class="scroll-wrapper">')
              .replace("</code></figure>", "</pre></figure>"))

# Doxygen writes a code listing as <div class="fragment"> holding one
# <div class="line"> per source line, the indentation as plain leading spaces
# in the div. Outside <pre>, libxml2 drops a whitespace-only text node and
# pandoc collapses the rest, so every listing came out as one paragraph per
# line with its indentation gone and ">>>" escaped (18 of triton's 40 pages,
# all of dynamorio's samples). As with ftl above, the only place the spaces
# still exist is the byte stream, so each fragment is rewritten there into a
# <pre> with one text line per div.line. Dropped on the way: the hover
# tooltips Doxygen appends to the fragment (<div class="ttc">, a name, a
# brief and a "Definition file:line" for every linked identifier - hidden
# until hovered, dumped as prose by pandoc) and the line-number gutter of a
# source listing (<span class="lineno">).
if opt("doxygen"):
    def _dox_fragment(m):
        body = re.sub(r'<div class="ttc"[^>]*>(?:\s*<div class="tt\w+">.*?</div>)*\s*</div>',
                      "", m.group(1), flags=re.S)
        lines = re.findall(r'<div class="line">(.*?)</div>', body, flags=re.S)
        lines = [re.sub(r'<span class="lineno">.*?</span>', "", l, flags=re.S) for l in lines]
        lines = ["" if not l.strip() else l for l in lines]   # <div class="line"> </div>
        return '<pre class="doxfragment">' + "\n".join(lines) + "\n</pre>"
    raw = re.sub(r'<div class="fragment">(.*?)</div>\s*<!--\s*fragment\s*-->',
                 _dox_fragment, raw, flags=re.S)

# libxml2 shrinks a whitespace-only text node outside <pre> to one character:
# "<span style='white-space:pre'>\n    </span>" comes back as "\n", so code
# pasted from an editor as styled spans (VS Code's "Copy with syntax
# highlighting" on willsroot's Blogger posts) lost the indentation of every
# line that begins with a span, and blank lines vanished. The text is marked
# in the byte stream with a private-use character, which makes it non-blank
# so the parser keeps it whole, and the mark is taken out right after parsing.
# Only between span tags: an inline context, where an extra text node cannot
# move anything (between <tr>s it would be hoisted out of the table).
# A C header named in a listing with its angle brackets left unescaped
# (revers.engineering's EnlighterJS <pre>: "#include <ntddk.h>") is read
# as an unknown element and the name vanishes. No HTML element is called
# "ntddk.h" or "sys/types.h": inside a <pre>, such a "tag" is text.
if "<pre" in raw:
    raw = re.sub(r"(<pre\b[^>]*>)(.*?)(</pre>)",
                 lambda m: m.group(1) + re.sub(r"<([A-Za-z_][\w+-]*(?:/[\w+.-]+)*\.(?:h|hh|hpp|hxx|inc))>",
                                               r"&lt;\1&gt;", m.group(2)) + m.group(3),
                 raw, flags=re.S | re.I)

_WS_MARK = ""
if "<span" in raw:
    raw = re.sub(r"(<span\b[^>]*>|</span>)([ \t\r\n]{2,}|[\r\n])(?=</span>|<span\b)",
                 lambda m: m.group(1) + _WS_MARK + m.group(2), raw)

s = BeautifulSoup(raw, "lxml")

if _WS_MARK in raw:
    for _t in s.find_all(string=lambda t: _WS_MARK in t):
        _t.replace_with(NavigableString(str(_t).replace(_WS_MARK, "")))

# A page minified with its optional end tags left out (LIEF: "<dt id=a>sig
# one<dt>sig two<dd>...") is parsed by libxml2 with the second <dt> INSIDE the
# first, so every overloaded signature was welded into one heading: "lief.dump
# (*args) -> strlief.dump(buffer: bytes, ...)" (34 and 50 on two pages). A
# <dt> cannot hold a <dt> or <dd>: each nested one goes back after its host.
for _dt in reversed(s.find_all("dt")):
    _inner = [k for k in _dt.find_all(["dt", "dd"])
              if k.find_parent(["dt", "dd"]) is _dt]
    _at = _dt
    for _k in _inner:
        _at.insert_after(_k.extract())
        _at = _k

if mode == "links":
    seen = set()
    for a in s.find_all("a", href=True):
        h = a["href"]
        if arg not in h:
            continue
        h = h.split("#")[0].split("?")[0].rstrip("/")
        if h.startswith("/"):
            h = base.rstrip("/") + h
        if h in seen:
            continue
        t = " ".join(a.get_text(" ", strip=True).split())
        if not t or len(t) > 130:
            continue
        seen.add(h)
        sys.stdout.write(t + "\t" + h + "\n")
    sys.exit(0)
elif mode == "lessontable":
    # learncpp TOC: each div.lessontable-row has the lesson number and the link,
    # so emit "N.M Title\tURL" in document (chapter) order.
    for r in s.select("div.lessontable-row"):
        num = r.select_one(".lessontable-row-number")
        a = r.select_one(".lessontable-row-title a[href]")
        if not (num and a):
            continue
        n = " ".join(num.get_text(" ", strip=True).split())
        t = " ".join(a.get_text(" ", strip=True).split())
        href = a["href"].split("#")[0].split("?")[0].rstrip("/")
        sys.stdout.write(f"{n} {t}\t{href}\n")
    sys.exit(0)

# ---------------------------------------------------------------- page repair
# Everything from here to the mode switch runs on every extracted page, in both
# modes, because the markup it repairs is damage wherever it appears.
undo_cf_email(s)

if mode == "content":
    # A selector that matches nothing is an error, never a guess. This used
    # to fall back to the page's first <article>, which hid a stale recipe:
    # phrack.org renamed div.framed to article.framed and the slub book's
    # chapter 1 kept "working" through the fallback, with whatever <article>
    # came first. Only an EMPTY selector means "the page's article".
    el = s.select_one(arg) if arg else s.find("article")
    if not el:
        sys.exit("webextract.py: selector %r matches nothing" % arg)

    # --- opt-in, per-generator rules, run before the generic ones so the
    # generic ones see the shapes they know.

    drop_line_numbers(el)

    drop = opt("drop")
    if isinstance(drop, str):
        # drop=<css>|<css>...: site chrome that sits INSIDE the article
        # element, so no selector can leave it out, on a site that does not
        # deserve an opt of its own: a table-of-contents plugin (4xura
        # div.lwptoc), a Mailchimp signup (coding-for-ssds), a reading-time
        # strip and tag list (hackndo span.post__read, ul.tags), a call-to-
        # action box (redhat .rc-cta-secondary). "|" separates selectors
        # because the opts string is split on commas; a selector that needs a
        # comma or a "|" itself cannot be written here and wants a real opt.
        for css in drop.split("|"):
            if css.strip():
                for t in el.select(css.strip()):
                    t.decompose()

    tail = opt("drop_tail")
    if isinstance(tail, str) and tail:
        # drop_tail=<regex>: a promo run on at the END of a paragraph, after
        # a <br>, with the article's own last sentences before it in the same
        # <p> (mobilehackinglab's "Go further - full chain, hands-on" course
        # pitch in the Conclusion), so no CSS selector can take it alone.
        _tail = re.compile(tail)
        for para in el.find_all("p"):
            kids = list(para.children)
            for i, k in enumerate(kids):
                txt = k if isinstance(k, str) else k.get_text()
                if not _tail.match(str(txt).strip()):
                    continue
                for t in kids[i:]:
                    t.extract()
                for t in reversed(kids[:i]):
                    if getattr(t, "name", None) == "br" or (isinstance(t, str) and not t.strip()):
                        t.extract()
                    else:
                        break
                break

    if opt("man7"):
        # man7.org serves each manual page as a flat run of <h2>/<pre> section
        # blocks directly under <body>, with no article container, framed by
        # the site's own chrome. Selecting "body" is the only way to reach the
        # page, so drop the masthead, the search box, the top navigation table
        # and the hit counter; the section index and the colophon table are the
        # page and stay.
        for t in el.select("div.page-top, div.nav-bar, div.man-search-box, "
                           "div.footer, div.statcounter, table.nav-table, "
                           "table.sec-table"):
            t.decompose()

    if opt("lkmpg"):
        # Linux Kernel Module Programming Guide (sysprog21, tex4ht/fancyvrb):
        # each line of a <pre class="fancyvrb"> listing is a roman-font
        # line-number span (class ecrm-*) immediately followed by the typewriter
        # code span (class ectt-*). Left alone the number fuses onto the code
        # ("5#include", "20MODULE_LICENSE"). Drop the ecrm-* line-number spans
        # inside the code blocks; the code (ectt) and its &nbsp; indentation stay.
        # Each listing line is rebuilt from its typewriter (ectt) spans alone:
        # the whitespace BETWEEN the spans is tex4ht's page layout (runs of
        # 60+ spaces that fused the last two lines of every listing), and
        # tex4ht spells a code space as &nbsp;.
        for pre in el.select("pre.fancyvrb"):
            lines, cur, started = [], None, False
            for sp in pre.find_all("span", recursive=False):
                cls = " ".join(sp.get("class") or [])
                if cls.startswith("ecrm"):
                    if started:
                        lines.append(cur or "")
                    cur, started = "", True
                elif cls.startswith("ectt") or cls.startswith("ecti") or cls.startswith("ecbx"):
                    cur = (cur or "") + sp.get_text()
            if started:
                lines.append(cur or "")
            if not lines:
                for sp in pre.find_all("span"):
                    if " ".join(sp.get("class") or []).startswith("ecrm"):
                        sp.decompose()
                continue
            import textwrap
            # (dedented: a listing inside a list item carries the .tex
            # source's own indentation as &nbsp;)
            text = textwrap.dedent("\n".join(l.replace("\u00a0", " ").rstrip("\n").rstrip()
                                             for l in lines))
            pre.replace_with(code_block(text.strip("\n") + "\n", "", s))
        for pre in el.select("pre.verbatim"):
            if pre.find(True) is None:
                txt = textwrap.dedent(pre.get_text().replace("\u00a0", " "))
                pre.replace_with(code_block(txt.strip("\n").rstrip() + "\n", "", s))
        # inline typewriter (\verb, \texttt): code
        for sp in el.select("span.verb, span[class^=ectt]"):
            if sp.find_parent(["pre", "code"]) is None and sp.get_text(strip=True):
                inner = sp.get_text().replace("\u00a0", " ")
                c = s.new_tag("code"); c.string = inner.strip()
                lead = inner[:len(inner) - len(inner.lstrip())]
                trail = inner[len(inner.rstrip()):]
                if lead:
                    sp.insert_before(NavigableString(" "))
                if trail:
                    sp.insert_after(NavigableString(" "))
                sp.replace_with(c)
        # footnotes (tex4ht numbers them itself: GFM notes, ruling 1)
        for mk in el.select("span.footnote-mark"):
            a = mk.find("a", href=True)
            if a is None:
                continue
            label = a.get_text(strip=True)
            if mk.find_parent("div", class_="footnotes") is not None:
                mk.replace_with(raw_md(s, "[^%s]: " % label))
            else:
                prev = mk.previous_sibling
                if type(prev) is NavigableString:
                    prev.replace_with(NavigableString(str(prev).rstrip()))
                mk.replace_with(raw_md(s, "[^%s]" % label))
        # tabular: the \hline rows are empty rows; a rule under the first
        # row marks it as the header
        for tab in el.select("table.tabular"):
            rows = tab.find_all("tr")
            real = [r for r in rows if "hline" not in (r.get("class") or [])
                    and r.get_text(strip=True)]
            if real:
                nxt = real[0].find_next_sibling("tr")
                if nxt is not None and "hline" in (nxt.get("class") or []):
                    for td in real[0].find_all("td"):
                        td.name = "th"
            for r in rows:
                if r not in real:
                    r.decompose()
        # headings: "6.6&nbsp;&nbsp; Title" -> one space
        for t in el.select("span.titlemark"):
            t.string = " ".join(t.get_text().replace("\u00a0", " ").split())
        for h in el.find_all(re.compile(r"^h[1-6]$")):
            for t in h.find_all(string=True):
                if type(t) is NavigableString and "\u00a0" in t:
                    t.replace_with(NavigableString(re.sub(r"[ \u00a0]+", " ", str(t))))
        # figures: the SVG's text is not an alt; the caption is
        for fig in el.select("figure.figure"):
            cap = fig.select_one("figcaption")
            img = fig.find("img")
            if cap is None or img is None:
                continue
            content = cap.select_one("span.content")
            if content is not None:
                img["alt"] = " ".join(content.get_text().split())
            ident = cap.select_one("span.id")
            if ident is not None:
                ident.string = " ".join(ident.get_text().split()) + " "
        for sp in el.select("span.obeylines-h"):
            sp.unwrap()
        # the book's own table of contents (printed twice: tex4ht's and the
        # front-matter copy) goes (ruling 5); the title is the page's h1
        for t in el.select("div.tableofcontents"):
            prev = t.find_previous_sibling()
            if prev is not None and re.fullmatch(r"h[1-6]", prev.name or "") and \
                    prev.get_text(strip=True).lower() == "contents":
                prev.decompose()
            t.decompose()
        for h in el.select("h2.titleHead"):
            h.name = "h1"

    if opt("wyah"):
        # Write You a Haskell (Stephen Diehl, smunix mirror): the chapter body
        # opens with a hidden <div style="display:none"> holding a MathJax
        # \newcommand macro preamble, which otherwise renders as a wall of LaTeX
        # at the top of the text. Drop every display:none block. Code is
        # <pre class="sourceCode haskell"> (or bash); reduce the class to the
        # bare language so it fences as haskell/bash instead of "sourceCode".
        for d in el.select('div[style*="display:none"], div[style*="display: none"]'):
            d.decompose()
        for p in el.select("pre.sourceCode"):
            lang = next((c for c in (p.get("class") or []) if c in ("haskell", "bash")), None)
            if lang:
                p["class"] = [lang]

    if opt("coqdoc"):
        # Software Foundations (coqdoc HTML): #main is alternating
        # <div class="doc"> prose and <div class="code"> Coq listings. Each code
        # div is one Coq block rendered with <br/> line breaks, &nbsp; for
        # indentation and per-token <span class="id"> highlighting, plus <a>
        # cross-reference anchors. Left to pandoc it becomes a wall of inline
        # spans; rebuild each as a plain <pre> (coq) so it emits one fenced
        # block. get_text() over the spans/anchors reproduces the source
        # verbatim once <br/> is a newline and &nbsp; a space.
        #
        # Around that: the chapter title is <h1 class="libtitle">Induction
        # <span class="subtitle">Proof by Induction</span></h1>, two lines
        # by CSS and "InductionProof by Induction" as text (19 pages). Coq
        # text quoted in the prose is <span class="inlinecode">, one span
        # per token run, which pandoc writes as plain words - every
        # identifier in every explanation (158 on Induction alone). A [[ ]]
        # display inside a comment is the same span holding several lines
        # (white-space: pre in the stylesheet), which came out as hard-broken
        # prose with its alignment collapsed (313 lines on 15 pages). Inside
        # a listing, <hr class="doublespaceincode"> is a blank line, and the
        # end-of-exercise box <font size=-2>&#9744;</font> is not code.
        for h in el.select("h1.libtitle"):
            sub = h.select_one("span.subtitle")
            if sub is not None and sub.get_text(strip=True):
                sub.insert_before(NavigableString(": "))
                sub.unwrap()
        for sp in el.select("div.doc span.comment"):
            # a Coq comment quoted in the prose: "Proof: (* FILL IN HERE *)"
            code = s.new_tag("code")
            code.string = sp.get_text().replace("\xa0", " ")
            sp.replace_with(code)
        for sp in el.select("div.doc span.inlinecode"):
            if sp.parent is None:
                continue
            for br in sp.select("br"):
                br.replace_with("")
            for sub in sp.find_all("sub"):
                # pandoc writes <sub>1</sub> as a subscript digit in prose;
                # keep the same character in a listing
                sub.replace_with(sub.get_text().translate(
                    str.maketrans("0123456789", "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089")))
            text = sp.get_text().replace("\xa0", " ")
            lead = sp.previous_sibling
            while lead is not None and getattr(lead, "name", None) is None and not str(lead).strip():
                lead = lead.previous_sibling
            display = getattr(lead, "name", None) == "br" and (
                text.startswith((" ", "\n")) or text.endswith("\n"))
            if "\n" in text.strip("\n") or display:
                lines = [l.rstrip() for l in text.strip("\n").split("\n")]
                ind = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
                pre = code_block("\n".join(l[ind:] for l in lines) + "\n", "", s)
                prev = sp.previous_sibling
                while prev is not None and (getattr(prev, "name", None) == "br" or (
                        getattr(prev, "name", None) is None and not str(prev).strip())):
                    nxt = prev.previous_sibling
                    prev.extract()
                    prev = nxt
                sp.replace_with(pre)
                continue
            # one literal per run of spans: "(n" " " "=?" " " "n)" is `(n =? n)`
            nxt = sp.next_sibling
            while True:
                gap = ""
                if getattr(nxt, "name", None) is None and nxt is not None and not str(nxt).strip():
                    gap, after = str(nxt), nxt.next_sibling
                else:
                    after = nxt
                if getattr(after, "name", None) == "span" and "inlinecode" in (after.get("class") or []) \
                        and "\n" not in after.get_text().strip("\n"):
                    text += (" " if gap else "") + after.get_text().replace("\xa0", " ")
                    if gap:
                        nxt.extract()
                    nxt = after.next_sibling
                    after.extract()
                else:
                    break
            code = s.new_tag("code")
            code.string = text.strip("\n")
            sp.replace_with(code)
        for d in el.select("div.code"):
            boxes = []
            for f in d.find_all("font"):
                if f.get_text(strip=True) in ("\u2610", "\u2611"):
                    boxes.append(f.get_text(strip=True))
                    f.decompose()
            for hr in d.select("hr.doublespaceincode"):
                hr.replace_with("\ue0fe")
            for br in d.select("br"):
                br.replace_with("\n")
            txt = d.get_text().replace("\xa0", " ")
            # each source line is "<text><br/>" then a newline in the HTML
            # source, so <br/>->"\n" doubles every line break; collapse a blank
            # line (newline + optional spaces + newline) back to a single break.
            txt = re.sub(r"\n[ \t]*\n+", "\n", txt).strip("\n")
            txt = re.sub(r"\n?\ue0fe\n?", "\n\n", txt).strip("\n")
            if not txt.strip():
                d.decompose() if not boxes else None
                if not boxes:
                    continue
            d.clear()
            d.name = "pre"
            d.attrs = {"class": ["coq"]}
            d.string = txt
            for bx in boxes:
                p = s.new_tag("p")
                p.string = bx
                d.insert_after(p)
            if not txt.strip():
                d.decompose()

    if opt("ghcode"):
        # GitHub's rendered markdown (a repo README, a wiki page, or a .md blob
        # viewed on github.com) highlights every fenced block as
        # <div class="highlight highlight-source-LANG"><pre>...</pre></div>, with
        # the language ONLY in the "highlight-source-LANG" class and none on the
        # <pre> or <code>, so pandoc writes an INDENTED block and the label is
        # lost. Rebuild each as a fenced block. GitHub spells x86 assembly
        # "assembly", which the fence allow-list does not know; map it to "asm".
        _GH = {"assembly": "asm"}
        for div in el.select("div.highlight[class*=highlight-source-]"):
            lang = next((c[len("highlight-source-"):] for c in (div.get("class") or [])
                         if c.startswith("highlight-source-")), "")
            pre_in = div.select_one("pre")
            if pre_in is None:
                continue
            div.replace_with(code_block(pre_in.get_text(), _GH.get(lang, lang), s))

    if opt("rsh"):
        # gregorygaines.com renders each listing with react-syntax-highlighter
        # inside a badge/file-name card: <pre><div><span>Java</span><span>
        # Customer.java</span><code class="language-java"><span class="...line-
        # number">1</span>...</code></div></pre>. pandoc sees a <pre> whose only
        # child is a <div> (mixed content, not a bare <code>), so it writes an
        # INDENTED block, drops the language, and welds the "Java" badge and the
        # file name onto the first code line ("JavaCustomer.javapublic class").
        # Rebuild each listing from its inner <code>, dropping the line-number
        # gutter and the badge/file-name chrome, so it fences with the language
        # the <code> declares.
        for pre in el.find_all("pre"):
            code = pre.find("code")
            if code is None:
                continue
            for sp in code.select("span.react-syntax-highlighter-line-number"):
                sp.decompose()
            lang = next((c[len("language-"):] for c in (code.get("class") or [])
                         if c.startswith("language-")), "")
            # the card's file-name bar, after the language badge, becomes the
            # listing's bold caption
            # (inside the outer <pre> that wraps the whole card)
            title = pre.find(lambda t: t.name == "div" and any(
                c.startswith("CodeBlock-module--title--") for c in t.get("class") or []))
            block = code_block(code.get_text().rstrip("\n") + "\n", lang, s)
            if title is not None and title.get_text(strip=True):
                cap = s.new_tag("p"); b = s.new_tag("strong")
                b.string = title.get_text(strip=True); cap.append(b)
                title.decompose()
                pre.insert_before(cap)
            pre.replace_with(block)

    if opt("precode"):
        # Some blogs write a listing as <pre>\n<code class="language-X">...
        # </code>\n</pre>, with whitespace-only text nodes between the <pre> and
        # the <code>. pandoc reads that <pre> as mixed content and writes an
        # INDENTED block, dropping BOTH the fence and the declared language
        # (andrewkelley.me's 6502/llvm listings, mattkeeter.com's armasm). When
        # a <pre>'s only element child is a single <code>, rebuild it as the
        # tight <pre><code class="language-X"> that pandoc fences.
        for pre in el.find_all("pre"):
            kids = [c for c in pre.children if getattr(c, "name", None)]
            if len(kids) == 1 and kids[0].name == "code":
                code = kids[0]
                lang = next((c[len("language-"):] for c in (code.get("class") or [])
                             if c.lower().startswith("language-")), "")
                cls_ = code.get("class") or []
                if not lang and cls_ and cls_[0] == "sourceCode":
                    # pandoc's own HTML: <code class="sourceCode cpp">
                    lang = next((c for c in cls_[1:] if fence_lang(c)), "")
                pre.replace_with(code_block(code.get_text(), lang, s))

    if opt("phrack"):
        # phrack.org renders the whole issue's article index as a table INSIDE
        # div.framed, above the phile: navigation, not content.
        for t in el.select("table.tissue"):
            t.decompose()
        # The phile itself is one attribute-less <pre> of 80-column ASCII.
        # pandoc would write that as an INDENTED block, shifting every line
        # four columns and dropping the "this is verbatim" signal from a
        # document that is nothing but verbatim.
        for pre in el.select("pre"):
            pre.replace_with(code_block(pre.get_text(), "text", s))

    if opt("lwn"):
        # LWN keeps the whole reader-comment thread inside div.ArticleText, in
        # the <form> that carries the "post comments" button, and closes the
        # article with its keyword-index table. Neither is the article.
        # Since 2025 an anonymous fetch gets, in place of the comment thread,
        # a rule and "The LWN site is currently under high scraper load, so
        # comment display has been suppressed ..." around a "See the comments"
        # button, then "Note: you can avoid this step in the future by logging
        # into your LWN account." All of it is loose text and <p>s at the end
        # of the article, so it goes from the notice to the end.
        for t in el.find_all(string=re.compile(r"LWN site is currently under high scraper load")):
            for sib in list(t.next_siblings):
                sib.extract()
            prev = t.previous_sibling
            while prev is not None and (getattr(prev, "name", None) in ("hr", "br")
                                        or (getattr(prev, "name", None) is None
                                            and not str(prev).strip())):
                nxt = prev.previous_sibling
                prev.extract()
                prev = nxt
            t.extract()
        for t in el.select("form, table.IndexEntries, blockquote.ad"):
            t.decompose()
        # The author writes the quote marks around every <q> himself
        # ("<q>...</q>" between literal curly quotes); the element's own CSS
        # quotes doubled them: "“…”".
        for q in el.find_all("q"):
            q.unwrap()
        # A mailing-list post's header is a table with a spacer column of
        # "&nbsp;" cells between label and value: the column goes.
        for tb in el.find_all("table"):
            rows = [r.find_all(["td", "th"], recursive=False) for r in tb.find_all("tr")]
            if not rows or len(set(len(r) for r in rows)) != 1:
                continue
            for j in reversed(range(len(rows[0]))):
                if all(r[j].get_text().strip(" \t\n\u00a0") == "" and "\u00a0" in r[j].get_text()
                       and r[j].find(["img", "svg"]) is None for r in rows):
                    for r in rows:
                        r[j].decompose()
        # A quotation from a mailing-list post is <div class="BigQuote">,
        # which is a quote only by its CSS; unmarked, the quoted developer's
        # words read as the article's own.
        for t in el.select("div.BigQuote"):
            t.name = "blockquote"
            t.attrs = {}
        main = el.select_one("main") or el
        kids = [c for c in main.children if getattr(c, "name", None)]
        while kids and kids[-1].name in ("hr", "br"):
            kids.pop().decompose()

    if el.select_one("div.article_title > h3 > a") and el.select_one("div.article_text"):
        # 0pointer.net/blog (Lennart Poettering's "systemd for
        # Administrators", a Pelican site with its own theme): <article>
        # holds div.article_title with the post title as an <h3> that links
        # to the post itself, div.article_text with its sections as <h4> (or,
        # on the later posts, <h1>), and div.article_meta with a "Category:
        # projects" link. So every page opened "### [title](its own url)",
        # its sections were "####" - or outranked the title - and it closed
        # with the category line. The title is the page's h1 and the sections
        # follow from it. Recognised by its markup rather than an opt because
        # the systemd set's one recipe row ("A || B || C") serves three sites.
        for t in el.select("div.article_meta"):
            t.decompose()
        for h in el.select("div.article_title > h3"):
            for a in h.find_all("a"):
                a.unwrap()
            h.name = "h1"
        body = el.select_one("div.article_text")
        heads = body.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        if heads:
            shift = min(int(h.name[1]) for h in heads) - 2
            for h in heads:
                h.name = "h%d" % max(2, min(6, int(h.name[1]) - shift))

    if opt("doxygen"):
        # Doxygen (triton, dynamorio, SFML; generators.md section 3). The
        # recipe selects div.contents; the page title is <div class="title">
        # in the <div class="header"> before it, not a heading element at all.
        dox_lang = opt("doxygen") if isinstance(opt("doxygen"), str) else ""

        def dox_sig(text, define=False):
            """One line, the way the declaration reads: whitespace (and
            no-break spaces) collapsed, no space inside the parentheses or
            before a comma, the name against its "(" (not a #define's value)."""
            t = " ".join(text.replace("\u00a0", " ").split())
            if not define:
                t = re.sub(r"(operator\S*|\w|>|\])\s+\(", r"\1(", t)
            t = re.sub(r"\(\s+", "(", t)
            t = re.sub(r"\s+\)", ")", t)
            t = re.sub(r"\s+,", ",", t)
            if not define and "(" in t:
                # "drvector_t * vec" in the parameter list: "drvector_t *vec"
                i = t.index("(")
                t = t[:i] + re.sub(r"([*&]) (?=\w)", r"\1", t[i:])
            return t

        def dox_code(text):
            c = s.new_tag("code"); c.string = text
            return c

        # (with the selector "body" the header is inside the selection: it
        # still becomes the title heading, in place)
        hdr = el.select_one("div.header")
        if hdr is None and el.name != "body":
            hdr = el.find_previous("div", class_="header")
        title_el = hdr.select_one("div.title") if hdr is not None else None
        if title_el is not None:
            for sub in title_el.select("div.ingroups, span.mlabels"):
                sub.extract()
            h1 = s.new_tag("h1"); h1.string = " ".join(title_el.get_text().split())
            if el.select_one("div.header") is not None:
                el.select_one("div.header").replace_with(h1)
            else:
                el.insert(0, h1)
        # An identifier as link text that markdown must escape (z3py's
        # "Referenced by AstRef.__nonzero__()": 21,000 "\\_" on the z3py
        # pages, bold if unescaped) is a code span (ruling 13)
        for a in el.find_all("a", href=True):
            if a.find(True) is not None or a.find_parent(["code", "pre", "h1", "h2", "h3",
                                                          "h4", "h5", "h6"]) is not None:
                continue
            t_ = a.get_text()
            if re.fullmatch(r"[A-Za-z_~][\w:.~]*(\(\))?", t_) and re.search(r"(?:^|\W)_|_(?:$|\W)|\*", t_):
                c = s.new_tag("code"); c.string = t_
                a.clear(); a.append(c)
        # (a page of prose starts its own sections at <h1>; they stay h1,
        # ruling 18)
        # the class template's declaration, an <h3> in the detailed
        # description: one code span
        for h in el.select("div.textblock > h3"):
            txt = h.get_text(" ")
            if re.match(r"\s*(template\s*<|class |struct |union )", txt):
                h.clear(); h.append(dox_code(dox_sig(txt, True)))
        # chrome: the jump links, the in-page TOC, the member-kind strip,
        # the graphs and their toggles, the permalink glyphs, the footer
        for t in el.select('a[href="#details"], div.toc, div.summary, div.dynheader, '
                           'div.dyncontent, span.permalink, #top, div.navpath, '
                           'hr.footer, address.footer, div.ttc, tr[class^="separator"], '
                           'tr.inherit_header, tr[class^="inherit"], div.directory'):
            t.decompose()
        # #include <a>X.hpp</a>: one code span, no link (the source listing
        # is not in the set)
        for c in el.find_all("code"):
            if c.find_parent("pre") is None and c.get_text().lstrip().startswith("#include"):
                for a in c.find_all("a"):
                    a.unwrap()
        # member tables: "## Group" + one item per declaration
        for tab in el.select("table.memberdecls"):
            out = []
            ul = None
            templ = ""
            for tr in tab.find_all("tr", recursive=False) or tab.select("tr"):
                cls = " ".join(tr.get("class") or [])
                if "heading" in cls.split():
                    gh = tr.find(re.compile(r"^h[1-6]$"))
                    if gh is not None:
                        h = s.new_tag("h2")
                        h.string = " ".join(gh.get_text().split())
                        if gh.get("id"):
                            h["id"] = gh["id"]
                        out.append(h)
                        ul = None
                    continue
                if cls.startswith("memTemplParams"):
                    templ = " ".join(tr.get_text().split()) + " "
                    continue
                if cls.startswith("memitem"):
                    left = tr.find("td", class_=re.compile("memItemLeft|memTemplItemLeft"))
                    right = tr.find("td", class_=re.compile("memItemRight|memTemplItemRight"))
                    if right is None:
                        continue
                    ltxt = left.get_text() if left is not None else ""
                    define = ltxt.strip().startswith("#define")
                    sig = dox_sig(templ + ltxt + " " + right.get_text(), define)
                    templ = ""
                    a_el = right.find("a", class_="el", href=True) or right.find("a", href=True)
                    li = s.new_tag("li")
                    if a_el is not None:
                        a = s.new_tag("a", href=a_el["href"]); a.append(dox_code(sig)); li.append(a)
                    else:
                        li.append(dox_code(sig))
                    if ul is None:
                        ul = s.new_tag("ul"); out.append(ul)
                    ul.append(li)
                    continue
                if cls.startswith("memdesc") and ul is not None and ul.contents:
                    d = tr.find("td", class_="mdescRight")
                    if d is not None:
                        for x in d.select('a[href="#details"], a:-soup-contains("More...")'):
                            x.decompose()
                        for br in d.find_all("br"):
                            br.decompose()
                        li = ul.contents[-1]
                        brief = " ".join(d.get_text().split())
                        if brief:
                            li.append(NavigableString(" \u2014 " + brief))
            for node in out:
                tab.insert_before(node)
            tab.decompose()
        # member documentation: the memtitle goes, the prototype becomes the
        # heading (ruling 12), one below the group header
        level = 3
        for node in list(el.find_all(["h2", "div"])):
            if node.parent is None:
                continue
            if node.name == "h2" and "groupheader" in (node.get("class") or []):
                level = 3
                continue
            if node.name != "div" or "memitem" not in (node.get("class") or []):
                continue
            item = node
            mt = item.find_previous_sibling(lambda t: getattr(t, "name", None) is not None)
            anchor_id = None
            if mt is not None and mt.name == "h2" and "memtitle" in (mt.get("class") or []):
                prev = mt.find_previous_sibling(lambda t: getattr(t, "name", None) is not None)
                if prev is not None and prev.name == "a" and prev.get("id") and not prev.get_text(strip=True):
                    anchor_id = prev["id"]; prev.decompose()
                mt.decompose()
            proto = item.select_one("div.memproto")
            sig = ""
            labels = []
            if proto is not None:
                for lab in proto.select("span.mlabel"):
                    labels.append(" ".join(lab.get_text().split()))
                    lab.decompose()
                for t in proto.select("td.mlabels-right, td.mlabels-left"):
                    t.unwrap()
                tmpl = proto.select_one("div.memtemplate")
                ttxt = tmpl.get_text() + " " if tmpl is not None else ""
                if tmpl is not None:
                    tmpl.decompose()
                name = proto.select_one("table.memname") or proto
                txt = ttxt + " ".join(td.get_text() for td in name.find_all("td")) \
                    if name.find("td") else ttxt + name.get_text()
                sig = dox_sig(txt, txt.strip().startswith("#define"))
            h = s.new_tag("h%d" % min(level, 6))
            if anchor_id:
                h["id"] = anchor_id
            h.append(dox_code(sig))
            if labels:
                h.append(NavigableString(" " + " ".join(labels)))
            doc = item.select_one("div.memdoc")
            item.insert_before(h)
            if doc is not None:
                for k in list(doc.children):
                    item.insert_before(k.extract())
            item.decompose()
        # parameter tables and their kin: a bold label and a list
        for dl in el.select("dl.params, dl.retval, dl.exception, dl.tparams"):
            dt = dl.find("dt")
            label = " ".join(dt.get_text().split()) if dt is not None else "Parameters"
            p = s.new_tag("p"); b = s.new_tag("strong"); b.string = label.rstrip(":") + ":"; p.append(b)
            ul = s.new_tag("ul")
            for tr in dl.select("tr"):
                tds = tr.find_all("td")
                if not tds:
                    continue
                li = s.new_tag("li")
                dirc = tr.find("td", class_="paramdir")
                namec = tr.find("td", class_="paramname")
                if dirc is not None and dirc.get_text(strip=True):
                    li.append(NavigableString(dirc.get_text(strip=True) + " "))
                if namec is not None:
                    li.append(dox_code(" ".join(namec.get_text().split())))
                    li.append(NavigableString(": "))
                desc = tds[-1] if tds[-1] is not namec else None
                if desc is not None:
                    for pp in desc.find_all("p"):
                        pp.unwrap()
                    for k in list(desc.children):
                        li.append(k.extract())
                ul.append(li)
            dl.insert_before(p)
            dl.replace_with(ul)
        # enumerators and struct fields
        for tab in el.select("table.fieldtable"):
            th = tab.find("th")
            label = " ".join(th.get_text().split()) if th is not None else "Enumerator"
            p = s.new_tag("p"); b = s.new_tag("strong"); b.string = label.rstrip(":") + ":"; p.append(b)
            ul = s.new_tag("ul")
            for tr in tab.find_all("tr"):
                namec = tr.find("td", class_="fieldname")
                docc = tr.find("td", class_="fielddoc")
                if namec is None:
                    continue
                li = s.new_tag("li")
                for a in namec.find_all("a", id=True):
                    if not a.get_text(strip=True):
                        li["id"] = a["id"]
                li.append(dox_code(" ".join(namec.get_text().split())))
                if docc is not None and docc.get_text(strip=True):
                    li.append(NavigableString(": "))
                    for pp in docc.find_all("p"):
                        pp.unwrap()
                    for k in list(docc.children):
                        li.append(k.extract())
                ul.append(li)
            tab.insert_before(p)
            tab.replace_with(ul)
        # \note & co: callouts; \return & co: a bold label line
        _DOX_KIND = {"note": "NOTE", "remark": "NOTE", "attention": "WARNING",
                     "warning": "WARNING", "bug": "CAUTION", "deprecated": "WARNING",
                     "todo": "NOTE", "important": "IMPORTANT"}
        for dl in el.select("dl.section, dl.note, dl.warning, dl.bug, dl.deprecated, dl.todo"):
            cls = [c for c in (dl.get("class") or []) if c != "section"]
            kind = next((_DOX_KIND[c] for c in cls if c in _DOX_KIND), None)
            dt = dl.find("dt"); dd = dl.find("dd")
            label = " ".join(dt.get_text().split()) if dt is not None else ""
            if kind:
                bq = s.new_tag("blockquote")
                mk = s.new_tag("p")
                title = "" if label.lower().rstrip(":") in ("note", "warning", "attention", "remark", "remarks", "bug", "todo") else label
                mk.string = _CALL_OPEN + kind + _CALL_CLOSE + (" " + title if title else "")
                bq.append(mk)
                if dd is not None:
                    if not dd.find(["p", "ul", "ol", "pre", "table", "div"]):
                        pp = s.new_tag("p")
                        for k in list(dd.children):
                            pp.append(k.extract())
                        bq.append(pp)
                    else:
                        for k in list(dd.children):
                            bq.append(k.extract())
                dl.replace_with(bq)
                continue
            p = s.new_tag("p"); b = s.new_tag("strong"); b.string = label.rstrip(":") + ":"
            p.append(b)
            if dd is not None and not dd.find(["p", "ul", "ol", "pre", "table", "div"]) or \
                    (dd is not None and len(dd.find_all("p")) == 1 and not dd.find(["ul", "ol", "pre", "table"])):
                for pp in dd.find_all("p"):
                    pp.unwrap()
                p.append(NavigableString(" "))
                for k in list(dd.children):
                    p.append(k.extract())
                last = p.contents[-1]
                if type(last) is NavigableString:
                    last.replace_with(NavigableString(str(last).rstrip()))
                dl.replace_with(p)
            else:
                dl.insert_before(p)
                if dd is not None:
                    for k in list(dd.children):
                        dl.insert_before(k.extract())
                dl.decompose()
        for pre in el.select("pre.doxfragment"):
            text = pre.get_text()
            # the page's language (doxygen=LANG) or none: a ">>>" prompt is
            # no language the page states (ruling: never guessed)
            pre.replace_with(code_block(text, dox_lang, s))
        # MathJax: Doxygen passes \\( ... \\) and \\[ ... \\] through for the
        # browser to typeset. As text, pandoc eats the backslashes, so the
        # TeX source goes through as literal markdown between dollars.
        for t in el.find_all(string=re.compile(r"\\\(.*?\\\)", re.S)):
            if type(t) is not NavigableString or t.find_parent(["pre", "code"]):
                continue
            parts = re.split(r"\\\((.*?)\\\)", str(t), flags=re.S)
            new = []
            for i, part in enumerate(parts):
                if i % 2:
                    new.append(raw_md(s, "$" + " ".join(part.split()) + "$"))
                elif part:
                    new.append(NavigableString(part))
            for n in new:
                t.insert_before(n)
            t.extract()

    if opt("jetpack"):
        # WordPress.com hangs Jetpack's sharing block ("Share this:", the X and
        # Facebook links, "Like Loading...", "Related") and its ad markers
        # INSIDE div.entry-content, after the article's own last paragraph.
        for t in el.select("div.sharedaddy, #jp-post-flair, div.jp-relatedposts, "
                           ".sd-block, span.wordads-inline-marker, div[id^=atatags-]"):
            t.decompose()

    if opt("duasynt"):
        # duasynt.com draws its section headings as divs, so they otherwise
        # land as a bare word in a paragraph.
        for d in el.select("div.post-section"):
            d.name = "h2"

    if opt("hljs"):
        # highlight.js tags a listing <code class="hljs makefile"> (or on the <pre>),
        # so pandoc's gfm writer takes the FIRST class ("hljs") as the fence info
        # string, which clean() then strips - the real language (makefile, c, sh,
        # ...) is the SECOND class. Drop "hljs" so the language is what pandoc emits
        # and keeps. The code text already carries real newlines (and tabs, kept by
        # --preserve-tabs), so only the label is repaired.
        for c in el.select("code.hljs, pre.hljs"):
            kept = [x for x in (c.get("class") or []) if x != "hljs"]
            # highlight.js's "plaintext" is its no-highlighting mode, which
            # the WordPress block around it prints on every untyped listing
            # (iij): the absence of a language, not a label.
            if kept and all(x.lower() in ("plaintext", "language-plaintext",
                                          "nohighlight") for x in kept):
                del c["class"]
                c["data-code"] = "1"
                if c.name == "code" and c.parent is not None and c.find_parent("pre"):
                    c.find_parent("pre").attrs = {}
            elif kept:
                c["class"] = kept
            else:
                del c["class"]

    if opt("docbook"):
        # TLDP DocBook HTML (Advanced Bash-Scripting Guide): each page is
        # NAVHEADER + one content container (CHAPTER/SECT1/APPENDIX/PART/INDEX/
        # BIBLIOENTRY) + NAVFOOTER, all flat under <body>, so the selector is
        # "body" and the Prev/Next/Home/Up nav comes with it. Drop both nav
        # bars. The listings are <pre class="PROGRAMLISTING"> (shell scripts)
        # and <pre class="SCREEN"> (terminal sessions); neither class is a
        # language, so clean() would strip both to bare fences. This is a bash
        # book: relabel PROGRAMLISTING as bash so its 861 scripts highlight,
        # and leave SCREEN as a bare fence (it is mixed command+output). Tabs in
        # the listings are kept by --preserve-tabs.
        for t in el.select("div.NAVHEADER, div.NAVFOOTER"):
            t.decompose()
        # (the ABS only: other DocBook books - the bochs manual - list C,
        # config files and shell alike, and declare no language)
        if "tldp.org/LDP/abs" in (base or ""):
            for pre in el.select("pre.PROGRAMLISTING"):
                pre["class"] = ["bash"]
        # Per-page footnotes are a <table class="FOOTNOTES"> (each note in a <td>).
        # The generic table pass get_text(" ")s the cells, which inserts a space
        # at every inline boundary and breaks a bolded-initial mnemonic like
        # <b>A</b>merican into "A merican". Unwrap the table into its cell
        # contents so the notes stay real paragraphs with their markup intact.
        for tbl in el.select("table.FOOTNOTES"):
            div = s.new_tag("div")
            # (only the table's own cells: a note can hold a listing that is
            # itself a table, whose cells must stay where they are)
            for td in [c for c in tbl.find_all("td") if c.find_parent("table") is tbl]:
                for child in list(td.children):
                    div.append(child.extract())
            tbl.replace_with(div)
        # Admonitions (Note/Tip/Caution/Important/Warning): a two-cell layout
        # table (icon gif + text) in the ABS, a <blockquote class="NOTE"> led
        # by "<b>Note: </b>" in the bochs manual (whose text the old rule
        # lost: it looked only for the table). Both become callouts (ruling
        # 3), the default label dropped.
        _DB = {"NOTE": "NOTE", "TIP": "TIP", "CAUTION": "CAUTION",
               "IMPORTANT": "IMPORTANT", "WARNING": "WARNING"}
        for div in el.select("div.NOTE, div.TIP, div.CAUTION, div.IMPORTANT, div.WARNING"):
            kind = _DB.get(((div.get("class") or ["NOTE"])[0]).upper(), "NOTE")
            tbl = div.find("table")
            tr = tbl.find("tr") if tbl else None
            tds = tr.find_all("td", recursive=False) if tr else []
            src = tds[-1] if tds else (div.find("blockquote") or div)
            bq = s.new_tag("blockquote")
            mk = s.new_tag("p"); mk.string = _CALL_OPEN + kind + _CALL_CLOSE
            bq.append(mk)
            for child in list(src.children):
                bq.append(child.extract())
            # the label the stylesheet prints: a "Note"/"Tip" title paragraph,
            # or "<b>Note: </b>" opening the first paragraph
            for x in bq.find_all(["p", "b", "th"], limit=4)[1:]:
                t = " ".join(x.get_text().split()).rstrip(":").lower()
                if t in ("note", "tip", "caution", "important", "warning"):
                    x.decompose()
                    break
            div.replace_with(bq)
        # Epigraphs (chapter-opening quotes) are a 2-cell table (spacer + quote);
        # sidebars are a 1-cell bordered table wrapping a div.SIDEBAR. Both would
        # otherwise render as GFM tables with an empty cell. Rebuild as
        # blockquotes, keeping the content cell (prose or a bulleted list).
        # A BLOCKQUOTE with an attribution: a 3-column layout table (spacer,
        # quote, spacer; "--author" in a second row)
        for tbl in el.select("table.BLOCKQUOTE"):
            bq = s.new_tag("blockquote")
            rows = tbl.find_all("tr")
            if rows:
                cells = [c for c in rows[0].find_all("td", recursive=False) if c.get_text(strip=True)]
                for c in cells:
                    for child in list(c.children):
                        bq.append(child.extract())
            for r in rows[1:]:
                txt = " ".join(r.get_text().split())
                if txt:
                    p_ = s.new_tag("p"); p_.string = txt; bq.append(p_)
            tbl.replace_with(bq)
        for tbl in el.select("table.EPIGRAPH, table.SIDEBAR"):
            tr = tbl.find("tr")
            tds = tr.find_all("td", recursive=False) if tr else []
            if not tds:
                continue
            bq = s.new_tag("blockquote")
            for child in list(tds[-1].children):
                bq.append(child.extract())
            # <i><p><i>quote</i></p><p>--author</p></i>: an inline element
            # around blocks gave the quote an empty first line
            for x in bq.find_all(["i", "em", "b"]):
                if x.find(["p", "div", "ul", "ol"]) is not None:
                    x.unwrap()
            for x in bq.select("div.SIDEBAR"):
                x.unwrap()
            for x in list(bq.children):     # empty leftovers first
                if getattr(x, "name", None) in ("i", "em", "b", "span", "p") and not x.get_text(strip=True) \
                        and x.find("img") is None:
                    x.decompose()
                elif getattr(x, "name", None) == "a" and not x.get_text(strip=True):
                    continue
                elif getattr(x, "name", None) is None and not str(x).strip():
                    continue
                else:
                    break
            tbl.replace_with(bq)
        # P.LITERALLAYOUT: line breaks as written, the indentation as &nbsp;
        # (inside a quote pandoc read 4 of them as an indented code block)
        for p_ in el.select("p.LITERALLAYOUT"):
            # an empty line between two runs of lines is a paragraph break
            for br in p_.find_all("br"):
                nx = br.next_sibling
                while nx is not None and getattr(nx, "name", None) is None and not str(nx).strip():
                    nx = nx.next_sibling
                if getattr(nx, "name", None) == "br" and br.parent is not None:
                    after = nx.next_sibling
                    nx.decompose()
                    br.replace_with(NavigableString(_PARA_MARK))
            # (a break at the very start or end of the block breaks nothing:
            # recess-time's letter opened with an empty quote line)
            for idx in (0, -1):
                while p_.contents:
                    k = p_.contents[idx]
                    if getattr(k, "name", None) == "br" or (
                            getattr(k, "name", None) is None and
                            not str(k).replace(_PARA_MARK, "").strip(" \t\r\n\u00a0")):
                        k.extract()
                        continue
                    break
            for t in p_.find_all(string=True):
                if type(t) is NavigableString:
                    prev = t.previous_sibling
                    if prev is None or getattr(prev, "name", None) == "br":
                        new = re.sub(r"^[\s\u00a0]+", "", str(t))
                        t.replace_with(NavigableString(new.replace("\u00a0", " ")))
                    else:
                        t.replace_with(NavigableString(str(t).replace("\u00a0", " ")))
        # (The backslash doubling that used to live here - "\\$" lost its "$" -
        # is protect_backslashes(), now run on every page.)

    if opt("decompwiki"):
        # decompilation.wiki (mkdocs-material): drop the heading pilcrow anchors
        # (a.headerlink) and the footnote back-references (a.footnote-backref, the
        # "↩" jump-back arrows). The footnote list itself stays - each note is a
        # citation the book keeps.
        for a in el.select("a.headerlink, a.footnote-backref"):
            a.decompose()

    if opt("studyplan"):
        # studyplan.dev embeds a <CoursePromo> upsell card inside the lesson body
        # (an <a> "View Recommended Course" pointing at a broken /undefined path,
        # in a div.bg-card box) and decorative lucide link-icons as data:image
        # SVG blobs inside external links. Neither is lesson content.
        for a in el.select("a"):
            href = a.get("href") or ""
            if "Recommended Course" in a.get_text() or href.endswith("/undefined"):
                (a.find_parent("div", class_="bg-card") or a).decompose()
        for img in el.select('img[src^="data:"]'):
            img.decompose()
        # The react-syntax-highlighter code blocks carry a line-number gutter as
        # a <span class="linenumber ..."> per line, styled display:none so it is
        # invisible on the page but still in the DOM; pandoc would otherwise fuse
        # each hidden digit onto the start of its line ("1// comment", "2", ...).
        for ln in el.select("span.linenumber, span.react-syntax-highlighter-line-number"):
            ln.decompose()
        # The lesson title and its one-line summary are siblings of div.prose,
        # not inside it, so all 197 pages started mid-lesson.
        if el.find("h1") is None:
            h1 = s.find("h1")
            if h1 is not None and el not in h1.parents:
                lead = h1.find_next_sibling()
                if getattr(lead, "name", None) == "p" and el not in lead.descendants:
                    el.insert(0, lead.extract())
                el.insert(0, h1.extract())
        # <CodeFile path="x.cpp">: the file name is drawn as a title bar, an
        # <h3> in a card above the editor, and became a "### x.cpp" section
        # heading in the outline (268 on 49 dsa pages). It is a caption.
        for h in el.find_all("h3"):
            bar = h.parent
            nxt = bar.find_next_sibling() if bar is not None and bar.name == "div" else None
            if nxt is not None and len(bar.find_all(True)) == 1 and (
                    nxt.select_one('[data-testid="code-editor-outer"]') is not None
                    or nxt.get("data-testid") == "code-editor-outer"):
                h.name = "p"
                h.attrs = {}
                st = s.new_tag("strong")
                for k in list(h.children):
                    st.append(k.extract())
                h.append(st)
        # <LessonPromo>: a boxed pointer to a related lesson, its title an
        # <h3> (a stray "###" on 81 pro-cpp pages). A quote with the title in
        # bold is the box.
        for card in el.select("div.bg-card"):
            h = card.find("h3")
            if h is None or card.find("a") is None:
                continue
            h.name = "p"
            h.attrs = {}
            st = s.new_tag("strong")
            for k in list(h.children):
                st.append(k.extract())
            h.append(st)
            bq = s.new_tag("blockquote")
            for blk in card.find_all(["p", "a"]):
                if blk.find_parent(["p", "a"]) is not None and blk.find_parent(["p", "a"]) in card.descendants:
                    continue
                if blk.name == "a":
                    p_ = s.new_tag("p")
                    p_.append(blk.extract())
                    blk = p_
                else:
                    blk.extract()
                bq.append(blk)
            card.replace_with(bq)
        # Code. The rendered DOM is a poor copy of the lesson's listings:
        # it carries no language (3,878 bare blocks in pro-cpp, 753 in dsa);
        # a region the author folded shows only its toggle and placeholder,
        # "Player Class|Show class Player {/*...*/}", the code itself absent
        # (321 lines on 56 pages); a <CodeViewer> of several files is an
        # empty "Files / Select a file to view its content" widget (32 on 27
        # pages); and each stripped marker comment leaves a trailing space.
        # The lesson's MDX source is embedded whole in script#__NEXT_DATA__
        # (props.pageProps.lesson.content), so the listings are taken from
        # there: every fence in order, the ones inside <CodeViewer> rebuilt
        # under their <CodeFile path>, the rest replacing the rendered <pre>
        # they correspond to. Author markers are removed: a first line
        # //<o>, //<oe>, //<nh> (program output: language "text"), //<ti> (a
        # terminal: "sh") or #<cmake>; fold markers //<c name=..>, //</c> and
        # the //<l> placeholder line; trailing //<h>, //<e>, //<w> highlights.
        # "c++" is cpp, "plain text" is text. Only when the two sides agree
        # in number is the source used; otherwise the rendered text stays and
        # only the language is taken, matched on each block's first line.
        def _sp_fence(info, body):
            lines = body.split("\n")
            first = lines[0].strip() if lines else ""
            lang = info.strip()
            if first in ("//<o>", "//<oe>", "//<nh>"):
                lang, lines = "text", lines[1:]
            elif first == "//<ti>":
                lang, lines = "sh", lines[1:]
            elif first == "#<cmake>":
                lang, lines = "cmake", lines[1:]
            elif lang == "plain text":
                lang = "text"
            out_ = []
            for l in lines:
                st = l.strip()
                if re.fullmatch(r"//<c(\s[^>]*)?>|//</c>|//<l>.*", st):
                    continue
                cut = re.sub(r"\s*(?://|#)<\w+>\s*$", "", l)
                out_.append(cut if cut != l else l)
            return lang, "\n".join(out_).rstrip("\n") + "\n"

        mdx = ""
        nd = s.find("script", id="__NEXT_DATA__")
        if nd is not None and nd.string:
            try:
                import json
                mdx = json.loads(nd.string)["props"]["pageProps"]["lesson"]["content"]
            except (ValueError, KeyError, TypeError):
                mdx = ""
        fence_rx = re.compile(r"^```([^\n]*)\n(.*?)^```[ \t]*$", re.S | re.M)
        viewers, plain = [], []
        pos = 0
        for m in re.finditer(r"<CodeViewer[^>]*>(.*?)</CodeViewer>", mdx, re.S):
            plain += [_sp_fence(f.group(1), f.group(2)) for f in fence_rx.finditer(mdx[pos:m.start()])]
            files = []
            for cf in re.finditer(r'<CodeFile[^>]*\bpath="([^"]*)"[^>]*>(.*?)</CodeFile>',
                                  m.group(1), re.S):
                f = fence_rx.search(cf.group(2))
                if f:
                    files.append((cf.group(1),) + _sp_fence(f.group(1), f.group(2)))
            viewers.append(files)
            pos = m.end()
        plain += [_sp_fence(f.group(1), f.group(2)) for f in fence_rx.finditer(mdx[pos:])]
        widgets = [t.find_parent("div").find_parent("div") for t in el.find_all(
            string=re.compile(r"Select a file to view its content"))]
        widgets = [w.parent if w is not None and w.parent is not None and w.parent is not el
                   and w.parent.find("h3") is not None and w.find("h3") is None else w
                   for w in widgets]
        if len(widgets) == len(viewers):
            for w, files in zip(widgets, viewers):
                if w is None:
                    continue
                box = s.new_tag("div")
                for path, lang, body in files:
                    p_ = s.new_tag("p")
                    st = s.new_tag("strong")
                    st.string = path
                    p_.append(st)
                    box.append(p_)
                    blk = code_block(body, lang, s)
                    blk["data-sp"] = "1"     # not one of the rendered blocks
                    box.append(blk)
                w.replace_with(box)
        pres = [p_ for p_ in el.find_all("pre") if p_.get("data-sp") is None]
        for p_ in el.find_all("pre"):
            if p_.get("data-sp") is not None:
                del p_["data-sp"]
        if len(pres) == len(plain):
            for pre, (lang, body) in zip(pres, plain):
                pre.replace_with(code_block(body, lang, s))
        else:
            at = 0
            for pre in pres:
                for b_ in pre.find_all("button"):
                    b_.decompose()
                lines = [l.rstrip() if l.strip() else l for l in pre.get_text().split("\n")]
                first = next((l.strip() for l in lines if l.strip()), "")
                lang = ""
                for k in range(at, len(plain)):
                    if plain[k][1].lstrip("\n").split("\n")[0].strip() == first:
                        lang, at = plain[k][0], k + 1
                        break
                pre.replace_with(code_block("\n".join(lines).rstrip("\n") + "\n", lang, s))

    if opt("philopp"):
        # os.phil-opp.com "Writing an OS in Rust": the post body is inside <main>,
        # but so are the right-hand table-of-contents aside, the support/sponsor
        # footer, the prev/next PageNavigation, and the giscus comments section.
        # Drop the chrome, including the collapsed copy of the table of
        # contents the template inlines into the text (<details
        # id="toc-inline">) and the floating one (aside#toc-aside). The code
        # listings are <pre class="giallo"><code data-lang="rust">, labelled
        # by the generic pre_languages rule.
        for t in el.select("aside.page-aside-right, div.post-footer-support, "
                           "div.PageNavigation, div.giscus, section, "
                           "aside#toc-aside, details#toc-inline"):
            t.decompose()
        # The support box and the pager were each followed by an <hr>; with
        # them gone the page ended in two rules and nothing between them.
        kids = [c for c in el.find_all(True, recursive=False)]
        while kids and kids[-1].name == "hr":
            kids.pop().decompose()
        # Zola's giallo highlighter marks an untyped block data-lang="plain"
        # (12 posts, every shell transcript and compiler error): no language.
        for code in el.select('pre.giallo > code[data-lang="plain"]'):
            del code["data-lang"]
            code["data-code"] = "1"
            code.parent.attrs = {}

    if opt("xairy"):
        # xairy.io (Jekyll): side notes (div.side-note, a margin box), note
        # boxes (div.block-note) and quotations drawn as a two-row table
        # (« bracket + text, then the source) are asides in the text:
        # quotes, the quotation with its source on a line of its own.
        for d in el.select("div.side-note-wrapper"):
            d.unwrap()
        for d in el.select("div.side-note, div.block-note"):
            d.name = "blockquote"; d.attrs = {}
        for tab in el.select("table.quote"):
            bq = s.new_tag("blockquote")
            for cell in tab.select("th.quote_text, td.quote_text, th.quote_source, td.quote_source"):
                p_ = s.new_tag("p")
                for k in list(cell.children):
                    p_.append(k.extract())
                bq.append(p_)
            tab.replace_with(bq)

    if opt("lyah"):
        # Learn You a Haskell (learnyouahaskell.github.io): the chapter body is
        # #content, framed top and bottom by a div.footdiv nav bar (Previous /
        # Table of contents / Next). Drop the nav. Code is <pre class="haskell:
        # ghci"> (interactive GHCi sessions) or <pre class="haskell:hs"> (source
        # files); normalise either to a plain "haskell" fence label.
        for d in el.select("div.footdiv"):
            d.decompose()
        for p in el.select("pre"):
            if any(c.startswith("haskell") for c in (p.get("class") or [])):
                p["class"] = ["haskell"]

    if opt("lazyfoo"):
        # LazyFoo SDL tutorials (lazyfoo.net): the lesson body is <main>, mostly
        # clean, but carries Google ads, the CSE search box, a "Last Updated"
        # date line, and social/donate chrome. Drop those; the C++ listings are
        # <pre class="border ..."> with no language class, so label them cpp.
        # (Bare numeric entities like &#060 - a "<" with no trailing ";" - are
        # repaired before the parse, in the freeze pipeline.)
        for t in el.select("ins.adsbygoogle, .adsbygoogle, div.gcse-search, "
                           "div.gcse-searchbox, script, style, iframe, "
                           "[id*=donate], [class*=donate], [class*=social]"):
            t.decompose()
        for t in el.find_all(string=re.compile(r"^\s*Last Updated:")):
            t.extract()
        for p in el.select("pre"):
            p["class"] = ["cpp"]

    if opt("wbe"):
        # browser.engineering ships a custom pandoc template with NO article
        # wrapper: every chapter is flat siblings under <body>, so the selector
        # has to be "body" and the site chrome comes with it. The prev/next and
        # chapter-contents <nav>s go with the generic nav rule; these are what
        # it does not name - the print-edition ad, the Substack signup iframe,
        # and the copyright footer. The <header> holds the chapter's own <h1>
        # title beside three social links (Twitter/Blog/Discussions), so lift
        # the title out and drop the rest of the header with it.
        for t in el.select("aside.ad, #signup, footer"):
            t.decompose()
        head = el.find("header")
        if head is not None:
            h1 = head.find("h1")
            head.replace_with(h1.extract() if h1 is not None else s.new_tag("span"))
        # The book is itself built by pandoc, so a Python listing is
        # <pre class="sourceCode python"><code class="sourceCode python">.
        # pandoc's gfm writer takes the FIRST class as the fence's info string,
        # which is "sourceCode", not "python", so every one of the book's code
        # listings would fence as "``` sourceCode" and clean() (which does not
        # know that word) would then strip it to a bare fence - the language
        # label the reader wants is the SECOND class. Drop the "sourceCode"
        # token so the real language ("python", "javascript", "html", ...) is
        # what pandoc emits and clean() keeps.
        for c in el.select("pre.sourceCode, code.sourceCode"):
            kept = [x for x in (c.get("class") or []) if x != "sourceCode"]
            if kept:
                c["class"] = kept
            else:
                del c["class"]
        # Margin notes (<span class="note-container"><span class="note">)
        # sit in the sentence they annotate and were welded into it ("Your
        # browserThis book assumes..."): written in place as "[Note: ...]".
        for n in el.select("span.note"):
            n.insert_before(NavigableString(" [Note: "))
            n.insert_after(NavigableString("]"))
            n.unwrap()
        for n in el.select("span.note-container"):
            n.unwrap()
        # An annotated example (<pre class="highlight-region"> whose parts are
        # <mark>http<label>Scheme</label></mark>): the example as written,
        # then each part with its label.
        for pre in el.select("pre.highlight-region"):
            items = []
            for m in pre.find_all("mark"):
                lab = m.find("label")
                ltxt = " ".join(lab.get_text().split()) if lab is not None else ""
                if lab is not None:
                    lab.decompose()
                items.append((m.get_text(), ltxt))
            block = code_block(pre.get_text().strip("\n") + "\n", "", s)
            ul = s.new_tag("ul")
            for part, ltxt in items:
                if not ltxt:
                    continue
                li = s.new_tag("li"); c = s.new_tag("code"); c.string = part
                li.append(c); li.append(NavigableString(": " + ltxt)); ul.append(li)
            pre.replace_with(block)
            if ul.contents:
                block.insert_after(ul)
        # The chapter outline: nested <code class="line"> elements, one per
        # declaration, the nesting being the indentation.
        for box in el.select("div.outline"):
            lang = next((c for c in (box.get("class") or [])
                         if c not in ("cmd", "outline") and fence_lang(c)), "")
            lines = []

            def walk(node, depth):
                for c in node.find_all("code", class_="line", recursive=False):
                    own = "".join(str(t) if getattr(t, "name", None) is None else
                                  (t.get_text() if t.name != "code" else "")
                                  for t in c.children)
                    lines.append("    " * depth + " ".join(own.split()))
                    walk(c, depth + 1)
            walk(box, 0)
            if lines:
                box.replace_with(code_block("\n".join(lines) + "\n", lang, s))
        # A <div class="cmd"> listing is a <pre> already, or bare lines
        # pandoc would join: a fence.
        for box in el.select("div.cmd"):
            if box.find("pre") is None and box.get_text(strip=True):
                box.replace_with(code_block(box.get_text().strip("\n") + "\n", "", s))
        # A figure's aria-hidden caption repeats the image's alt word for word
        for fc in el.select("figcaption[aria-hidden=true]"):
            img = fc.find_previous_sibling("img") or (fc.parent.find("img") if fc.parent else None)
            if img is not None and " ".join((img.get("alt") or "").split()) == " ".join(fc.get_text().split()):
                fc.decompose()

    if opt("mkdocs"):
        # mkdocs-material renders the WHOLE site nav plus the page's own table
        # of contents into every article, and hangs a permalink anchor off
        # every heading. Only the article body is the article.
        for t in el.select(".md-nav, .md-sidebar, .md-source-file, "
                           ".md-content__button, .md-footer, .md-header, "
                           ".md-top, .md-dialog, .md-feedback, .md-skip, "
                           "blockquote.page-copyright, h2#__comments"):
            t.decompose()   # (the last two: ctf-wiki's licence footer and
                            # its empty "Comments" heading)

    if opt("texinfo"):
        # GNU Texinfo's makeinfo "html_node" split (the glibc manual): each node
        # is one page wrapped in <div class="...-level-extent">, opening with a
        # <div class="nav-panel"> (older makeinfo: <div class="header">) that
        # holds the "Next:/Previous:/Up: ... [Contents][Index]" link strip, and a
        # matching <hr> rule between that panel and the node's heading. The BOTTOM
        # nav panel is a sibling of the extent div, so the selector already
        # excludes it; here we drop the top panel and ONLY the <hr> touching it
        # (the index pages draw an <hr> inside their tables as real letter-group
        # separators - 35 on the Concept Index - so a blanket hr removal guts
        # them). Every heading and every @deftypefun prototype also carries a
        # hover-only <a class="copiable-link"> permalink glyph (U+00B6 ¶) that CSS
        # hides but pandoc would print into the middle of a function signature.
        for panel in el.select("div.header, div.nav-panel"):
            for sib in (panel.find_previous_sibling(), panel.find_next_sibling()):
                if getattr(sib, "name", None) == "hr":
                    sib.decompose()
            panel.decompose()
        for a in el.select("a.copiable-link"):
            a.decompose()

    if opt("logl"):
        # learnopengl.com's theme prints TWO <h1> at the top of div#content: the
        # real title in <h1 id="content-title"> and, right after it, the URL
        # path in <h1 id="content-url" style="display:none;"> - hidden in the
        # browser but read by pandoc, so every page otherwise opens with a
        # second, duplicate heading ("Getting-started/Hello-Triangle"). It is
        # metadata the theme's script reads, never shown to a reader.
        for t in el.select("#content-url"):
            t.decompose()

    if opt("reveng"):
        # revers.engineering (WordPress) hangs three plugin blocks at the tail
        # of div.page-contents: the PublishPress multiple-authors box (an
        # "Author" widget heading plus avatar and bio), and the Digiprove
        # plugin's copyright seal and its "license terms" table (table.dprv).
        # None are the article; the author's own "Recommended Reading" list is
        # ordinary body content and stays.
        for t in el.select("div.pp-multiple-authors-boxes-wrapper, "
                           "h2.box-header-title, table.dprv, img[src*=dp_seal]"):
            t.decompose()
        for a in el.select('a[href*="digiprove.com"], a[href^="javascript:dprv"]'):
            tgt = a.find_parent("p") or a
            if tgt.parent is not None:
                tgt.decompose()
        # The theme's trailing "Tags:" strip, and the <p>&nbsp;</p> spacers
        for t in el.select("div.m-top-50"):
            if t.find("a", rel="tag") is not None:
                t.decompose()
        for p_ in el.find_all("p"):
            if not p_.get_text().strip(" \t\r\n\u00a0") and p_.find(["img", "iframe", "video"]) is None:
                p_.decompose()

    if opt("gdocs") or opt("courier"):
        # ("courier": the same reading for a page that sets listings as
        # paragraphs in a Courier face without being a Docs export:
        # fortinet.com's blog, sets_d O fortinet.)
        # Typography of a Google-Docs export, as Blogger serves it. The older
        # posts carry it in inline style attributes (font-family:'Courier
        # New', font-weight:700); the current Project Zero pages
        # (projectzero.google, every blogspot URL redirects there) put it in
        # per-page CSS classes defined by a <style> inside the post
        # (.EakHiGVfAD-c7{font-family:Consolas,"Courier New"}), so a reader
        # of the HTML alone saw neither code, bold, italics nor the
        # superscript of "2³²" ("232"). Both are read here: the stylesheet
        # rules are resolved per class and a run of spans with the same
        # look becomes one <code>/<strong>/<em>/<sup>/<sub>.
        _css = {}
        for st in s.find_all("style"):
            for m in re.finditer(r"\.([\w-]+)\{([^{}]*)\}", st.get_text()):
                _css[m.group(1)] = _css.get(m.group(1), "") + ";" + m.group(2)

        def _look(t):
            d = ";".join(_css.get(c, "") for c in (t.get("class") or []))
            d = (d + ";" + (t.get("style") or "")).lower()
            # (a GitHub "prettylights" token span, class pl-k/pl-v/..., pasted
            # with its colour but not always its font, is code: david942j)
            return (bool(re.search(r"font-family:[^;]*(courier|consolas|monospace|menlo)", d)) or
                    any(re.fullmatch(r"pl-[a-z0-9]+", c) for c in (t.get("class") or [])),
                    bool(re.search(r"font-weight:\s*(700|800|900|bold)", d)),
                    "font-style:italic" in d.replace(" ", ""),
                    "super" if "vertical-align:super" in d.replace(" ", "") else
                    ("sub" if "vertical-align:sub" in d.replace(" ", "") else ""))

        # A listing typed into a one-cell table, one <p> per line, every
        # run in a monospace face: a fenced block (the cell's own line
        # breaks, the indentation the author typed).
        for tab in el.find_all("table"):
            tds = tab.find_all(["td", "th"])
            if len(tds) != 1:
                continue
            spans = [sp for sp in tds[0].find_all("span") if sp.get_text(strip=True)]
            if not spans or not all(_look(sp)[0] for sp in spans):
                continue
            lines = []
            for p in tds[0].find_all("p") or [tds[0]]:
                for br in p.find_all("br"):
                    br.replace_with("\n")
                lines.append(p.get_text())
            # (the export writes every other space as &nbsp;: an artifact of
            # Docs, not the author's code)
            text = "\n".join(lines).replace("\u00a0", " ").strip("\n") + "\n"
            prev = tab.find_previous_sibling()
            while prev is not None and prev.name == "a" and not prev.get_text(strip=True):
                nxt = prev.find_previous_sibling()
                prev.decompose()
                prev = nxt
            tab.replace_with(code_block(text, "", s))

        # <b><br></b> spacer lines Docs writes between paragraphs
        # (one standing between two line blocks is a blank line: kept as an
        # empty block, so a listing keeps its blank lines)
        for b in el.find_all(["b", "strong"]):
            if not b.get_text(strip=True) and b.find("img") is None:
                if b.parent is el and b.find("br") is not None:
                    b.clear(); b.name = "div"; b.attrs = {}
                else:
                    b.decompose()

        _SUPER = dict(zip("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ"))

        def _wrap_runs(par):
            kids = list(par.children)
            i = 0
            while i < len(kids):
                k = kids[i]
                if getattr(k, "name", None) != "span" or k.find_parent(["pre", "code"]) is not None:
                    i += 1
                    continue
                look = _look(k)
                if look == (False, False, False, ""):
                    i += 1
                    continue
                if look[0]:
                    look = (True, False, False, "")   # code: one span, plain
                j = i + 1
                while j < len(kids) and getattr(kids[j], "name", None) == "span" and \
                        ((_look(kids[j])[0] and look[0]) or _look(kids[j]) == look or
                         # a plain span between two code spans is inside the
                         # literal ("[[" <eax> "] + 4]", david942j)
                         (look[0] and j + 1 < len(kids) and
                          getattr(kids[j + 1], "name", None) == "span" and
                          _look(kids[j + 1])[0] and kids[j].find(True) is None and
                          kids[j].get_text().strip() and
                          not re.search(r"\s", kids[j].get_text()))):
                    j += 1
                run = kids[i:j]
                mono, bold, ital, va = look
                if mono:
                    for r in run:
                        for br in r.find_all("br"):
                            br.replace_with("\ue020")
                text = "".join(r.get_text() for r in run)
                if mono:
                    # (the source's own newlines after a <br> are layout)
                    # (the marker stays until the listing is assembled below)
                    text = re.sub(r"[ \t\r\n]+", " ", text)
                    text = re.sub(r" ?\ue020 ?", "\ue020", text)
                if not text.strip():
                    i = j
                    continue
                inner = None
                links = [a for r in run for a in r.find_all("a")]
                if mono and links and "\ue020" in text:
                    # a listing of several lines: links inside it are text
                    for a in links:
                        a.unwrap()
                    links = []
                if mono and len(links) == 1 and links[0].get_text().strip() == text.strip() \
                        and not any(r.find("img") for r in run):
                    # a link set in the code face: [`TCR_ELx.TCMA1`](u)
                    a = links[0]
                    c = s.new_tag("code"); c.string = a.get_text().strip(" \u00a0")
                    a.clear(); a.append(c)
                    run[0].insert_before(a.extract())
                    for r in run:
                        r.decompose()
                    i = j
                    continue
                if mono and not any(r.find(["a", "img"]) for r in run):
                    lead = text[:len(text) - len(text.lstrip("  "))]
                    trail = text[len(text.rstrip("  ")):]
                    inner = s.new_tag("code")
                    inner.string = text.strip("  ")
                    node = inner
                    for tag, on in (("strong", bold), ("em", ital)):
                        if on:
                            w = s.new_tag(tag); w.append(node); node = w
                    if va:
                        w = s.new_tag(va); w.append(node); node = w
                    run[0].insert_before(NavigableString(lead))
                    run[0].insert_before(node)
                    run[0].insert_before(NavigableString(trail))
                    for r in run:
                        r.decompose()
                else:
                    node = None
                    if va and any(r.find("a") for r in run):
                        va = ""     # a raised note reference: the link alone
                    if va == "super" and all(ch in _SUPER for ch in text.strip()):
                        # 2<sup>32</sup> -> 2³², as the page shows it
                        run[0].insert_before(NavigableString(
                            "".join(_SUPER[ch] for ch in text.strip())))
                        for r in run:
                            r.decompose()
                        i = j
                        continue
                    for tag, on in (("sup" if va == "super" else "sub", bool(va)),
                                    ("em", ital), ("strong", bold)):
                        if on:
                            w = s.new_tag(tag)
                            if node is None:
                                run[0].insert_before(w)
                                for r in run:
                                    w.append(r.extract())
                            else:
                                node.wrap(w)
                            node = w
                i = j

        for par in [el] + el.find_all(["p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "div", "span", "a"]):
            if par.find("span", recursive=False) is not None:
                _wrap_runs(par)

        # A Blogger post pasted straight out of Google Docs (the older Project
        # Zero write-ups): every visual line is its own block, a
        # <div dir="ltr" style="line-height:1.38">, and there is NO <pre>
        # anywhere - a code line is a block whose text comes from
        # <code> (formerly <span style="font-family:'Courier New'">), a prose
        # line from font-family:Arial. pandoc reads each code line as its own
        # prose paragraph and backslash-escapes it, so a 50-line assembly
        # listing ships as 50 escaped one-line paragraphs with the
        # indentation gone. Group each maximal run of consecutive code-only
        # line blocks (blank spacer blocks between them do not break the
        # run) into one fenced block.
        def _line_kind(b):
            if b.name in ("pre", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6") \
                    or b.find(["p", "div", "table", "pre", "ul", "ol"]) is not None:
                return "prose"   # (a container: its own lines are grouped in turn)
            codes = [c for c in b.find_all("code") if c.get_text(strip=True)]
            if not codes and re.fullmatch(r"[\s{}\[\]();,]{1,4}", b.get_text()) and b.get_text().strip():
                return "code"    # a lone "{" set in the text face opening a listing
            rest = b.get_text()
            for c in codes:
                rest = rest.replace(c.get_text(), "", 1)
            if codes and not rest.strip(" \t\r\n "):
                return "code"
            if b.get_text(strip=True) or b.find("img") is not None:
                return "prose"
            return "blank"
        for cont in [el] + el.find_all(["div", "section", "article", "blockquote", "td"]):
          blocks = [b for b in cont.find_all(["div", "p"], recursive=False)]
          i = 0
          while i < len(blocks):
              if _line_kind(blocks[i]) != "code":
                  i += 1
                  continue
              j = i
              last_code = i
              while j < len(blocks):
                  k = _line_kind(blocks[j])
                  if k == "code":
                      last_code = j
                      j += 1
                  elif k == "blank":
                      j += 1
                  else:
                      break
              run = blocks[i:last_code + 1]
              if last_code == i and len(blocks[i].find_all("code")) <= 1 and \
                      "\ue020" not in blocks[i].get_text():
                  # one inline code line alone: a code span in its paragraph
                  i = last_code + 1
                  continue
              lines = []
              for b in run:
                  if _line_kind(b) == "blank":
                      lines.append("")
                      continue
                  # the block is code only: its whole text, the leading
                  # spaces (moved out of the code element) included, without
                  # the markup's own newlines; a <br> is a line break
                  for br in b.find_all("br"):
                      br.replace_with("\ue020")
                  lines.append(b.get_text().replace("\n", "").replace("\ue020", "\n"))
              run[0].replace_with(code_block("\n".join(lines).replace("\u00a0", " ").strip("\n")
                                             + "\n", "", s))
              for b in run[1:]:
                  b.decompose()
              i = last_code + 1
        for c in el.find_all("code"):
            if "\ue020" in c.get_text():
                c.string = c.get_text().replace("\ue020", " ")

    if opt("barefence"):
        # A listing written as a plain <pre><code> (or a bare <pre>) with NO
        # language class anywhere: pandoc renders an attribute-less code element
        # as an INDENTED block, not a fence, so every line is shifted four
        # columns and the "this is verbatim" signal is lost (mdBook's unlabelled
        # blocks on guyinatuxedo's Nightmare, and the plain <pre><code> that
        # ctf-wiki, trustfoundry, ret2rop, redhat and the one-gadget Blogger
        # post all use for shell/gdb transcripts). Re-emit each such block
        # through code_block(), whose data-code attribute forces a BARE fence
        # with the author's text and indentation intact. A <pre> that already
        # declares a language, or one inside a highlight/rouge container handled
        # above, is left alone so its label survives.
        _lang_cls = lambda t: t is not None and any(
            c.lower().startswith("language-") for c in (t.get("class") or []))
        def _in_handled(pre):
            # a container the rouge/chroma/figure rules above already fence
            for anc in pre.parents:
                cls = " ".join(anc.get("class") or [])
                if "highlighter-rouge" in cls or "chroma" in cls:
                    return True
                if anc.name == "figure" and "highlight" in cls:
                    return True
            return False
        for pre in el.find_all("pre"):
            if _in_handled(pre):
                continue
            code = pre.find("code")
            if _lang_cls(pre) or _lang_cls(code):
                continue
            if pre.get("data-code") or (code is not None and code.get("data-code")):
                continue  # already a code_block() fence from an earlier opt
            text = (code or pre).get_text()
            if not text.strip():
                continue
            pre.replace_with(code_block(text.rstrip("\n") + "\n", "", s))

    if opt("nolnt"):
        # Hugo chroma with lineNos=table (roderickchan) renders a listing as
        # <table class="lntable"><td class="lntd"><pre class="chroma"><code>
        # <span class="lnt"> 1\n</span>...</code></pre></td><td class="lntd">
        # <pre class="chroma">CODE</pre></td></table>: a line-number gutter cell
        # beside the code cell, each in its own <pre class="chroma">. The chroma
        # rule fences every <pre> it finds, so the gutter <pre> becomes a bogus
        # fence of bare line numbers (" 1\n 2\n 3...") before every listing.
        # Drop the gutter cell of each lntable, and any stray line-number spans,
        # before chroma runs; the code cell keeps its own newlines.
        for tbl in el.select("table.lntable, div.lntable"):
            cell = tbl.select_one("td.lntd, .lntd")
            if cell is not None:
                cell.decompose()
        for sp in el.select("span.lnt, span.ln"):
            sp.decompose()

    if opt("nolineno"):
        # A Rouge highlight table whose gutter cell is <td class="gutter">
        # holding <pre class="lineno">1\n2\n3...</pre>, with the code in a
        # sibling <td class="code"> (m101.github.io's Jekyll theme). The generic
        # rouge rule only knows the td.rouge-code variant, so its "or
        # select_one('pre')" fallback grabs the OUTER <pre> that wraps the whole
        # table and welds the line-number column onto the top of the listing
        # ("1 2 3 4 5 void exit..."). Drop the gutter here, before that rule
        # runs; the code cell keeps its own newlines and the <code
        # class="language-X"> the rule reads the language from.
        for t in el.select("td.gutter, pre.lineno"):
            t.decompose()

    if opt("divlines"):
        # picoctfsolutions.com renders every listing with a React highlighter as
        # <pre><div>line</div><div>line</div>...</pre> - one block-level <div>
        # per source line, a <div class="min-h-..."> for a blank line, and NO
        # <pre><code> and NO newlines between the divs, so pandoc reads them as
        # separate paragraphs and welds the whole listing onto one line. Each
        # <pre> also sits in a <div class="group relative"> beside a hover copy
        # <button> (a "Copied!" label and a base64 clipboard-icon SVG) that
        # would otherwise land in the text. Drop the buttons and rebuild each
        # such <pre> from its line divs, one newline per div. No language: the
        # markup declares none.
        for btn in el.select("button, aside"):
            btn.decompose()
        for pre in el.find_all("pre"):
            if pre.find("code") is not None:
                continue
            kids = [c for c in pre.children if getattr(c, "name", None)]
            if len(kids) < 2 or any(k.name != "div" for k in kids):
                continue
            lines = [d.get_text() for d in kids]
            pre.replace_with(code_block("\n".join(lines).rstrip("\n") + "\n", "", s))

    if opt("cbpro"):
        # The "Code Block Pro" WordPress block (4xura) renders each Shiki
        # listing TWICE: the visible <pre class="shiki"> of per-line spans, and
        # a hidden <pre class="code-block-pro-copy-button-pre"> holding the same
        # code as the clipboard source. Both carry real newlines, so pandoc
        # fences both and every listing ships duplicated. Drop the copy source;
        # the visible Shiki block stays.
        for t in el.select("pre.code-block-pro-copy-button-pre, "
                           "pre[class*=copy-button-pre]"):
            t.decompose()
        # The block's header is the language name in a styled <span> (no
        # class) and the copy button: the name becomes the fence label
        # (sets_a O9: "C" printed above an unlabelled fence).
        for blk in el.select("div.wp-block-kevinbatdorf-code-block-pro"):
            pre = blk.find("pre", class_="shiki") or blk.find("pre")
            if pre is None:
                continue
            lang = ""
            for sp in blk.find_all("span", recursive=False):
                if sp.find("pre") is None and "copy" not in " ".join(sp.get("class") or []):
                    lab = " ".join(sp.get_text().split())
                    if lab and len(lab) < 20:
                        lang = fence_lang(lab.lower().replace("c++", "cpp").replace("shell", "bash"))
                    sp.decompose()
            for sp in blk.select("span.code-block-pro-copy-button, span[data-code]"):
                sp.decompose()
            text = pre.get_text()
            blk.replace_with(code_block(text.rstrip("\n") + "\n", lang, s))

    if opt("unescape"):
        # blogs.oracle.com's KFENCE post is double-escaped at the source: its
        # HTML holds "&amp;lt;type of error&amp;gt;", so a BROWSER also shows
        # the reader a literal "&lt;". The intended text is the kernel's own
        # report format from Documentation/dev-tools/kfence.rst. Undo the
        # second escaping inside listings only: in prose a literal "&lt;" can
        # be deliberate.
        _ENT = re.compile(r"&(lt|gt|amp|quot|#39|apos);")
        _SUB = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "#39": "'", "apos": "'"}
        for pre in el.find_all("pre"):
            for t in pre.find_all(string=True):
                if type(t) is not NavigableString or not _ENT.search(t):
                    continue
                t.replace_with(NavigableString(_ENT.sub(lambda m: _SUB[m.group(1)], str(t))))

    if opt("doare"):
        # doar-e.github.io. The date/author/category strip is inside the
        # article container, and its Pygments blocks are
        # <div class="highlight"><pre><span></span><code> with no language
        # anywhere in the HTML (the author's source declared none) and no
        # attribute on the <pre>, so pandoc would write an INDENTED block and
        # add four spaces to every line of every listing.
        for t in el.select("div.well"):
            t.decompose()
        for div in el.select("div.highlight"):
            code = div.select_one("code") or div.select_one("pre")
            if code is None:
                continue
            div.replace_with(code_block(code.get_text(), "", s))

    if opt("brush"):
        # WordPress SyntaxHighlighter writes <pre class="brush: cpp; title: ;
        # notranslate">. pandoc reads the FIRST class as the language, so the
        # fence comes out labelled "brush:" - which the allow-list then
        # (correctly) throws away, losing a language the author DID declare.
        for pre in el.select("pre[class*=brush]"):
            cls = " ".join(pre.get("class") or [])
            lang = cls.split("brush:", 1)[1].split(";")[0].strip() if "brush:" in cls else ""
            pre["class"] = ["language-" + lang.lower()] if lang else []

    if opt("chroma"):
        # Hugo emits <pre tabindex="0" class="chroma"><code class="language-c"
        # data-lang="c">. pandoc builds the block from the <pre>'s own
        # attributes when it has any, so the language on the <code> is dropped
        # and the fence comes out labelled "chroma" (which clean then strips to
        # nothing) or bare. Move the declared language onto the <pre>.
        for pre in el.find_all("pre"):
            code = pre.find("code")
            if code is None:
                continue
            # The bare language, WITHOUT the "language-" prefix: pandoc does not
            # strip that prefix off a <pre>'s class (it writes the fence as
            # "language-c++", which clean() then drops), so hand it the plain
            # label ("c++", "c", ...) that the fence allow-list knows.
            lang = next((c[len("language-"):] for c in (code.get("class") or [])
                         if c.lower().startswith("language-")), "") or \
                (code.get("data-lang") or "")
            if not lang:
                continue
            # The frozen library labels C as lowercase "c" (never "C"); Ghost
            # and Hugo both leak the source's "language-C".
            pre.attrs = {"class": [lang.lower()]}

    if opt("rouge"):
        # Jekyll's Rouge highlighter (Minimal Mistakes: jhalon.github.io; Chirpy:
        # madstacks.dev). The declared language is ONLY on the wrapper
        # <div class="language-X highlighter-rouge">, never on the <pre>/<code>,
        # so pandoc fences the block from <pre class="highlight"> ("highlight"),
        # which clean() then strips - the author's language label is lost. Chirpy
        # also wraps each listing in a line-number gutter (table.rouge-table with
        # a td.rouge-gutter <pre class="lineno">1 2 3...</pre> beside the
        # td.rouge-code <pre>) and a copy-button div.code-header, all of which
        # pandoc would fold into the code (the whole 1..N gutter welded on). Rebuild
        # each block from its code cell (td.rouge-code's <pre> when the gutter table
        # is present, else the inner <pre>), dropping the gutter and header, and
        # label it from the wrapper's "language-X" class. Inline code is a bare
        # <code class="...highlighter-rouge"> with no wrapping div, so keying on the
        # div never touches it.
        for div in el.select("div.highlighter-rouge"):
            lang = next((c[len("language-"):] for c in (div.get("class") or [])
                         if c.startswith("language-")), "")
            code_td = div.select_one("td.rouge-code")
            src = code_td.select_one("pre") if code_td else None
            if src is None:
                hi = div.select_one("div.highlight")
                src = hi.select_one("pre") if hi else div.select_one("pre")
            if src is None:
                continue
            div.replace_with(code_block(src.get_text().rstrip("\n") + "\n", lang, s))

    if opt("interrupt"):
        # interrupt.memfault.com (Jekyll) closes every post, INSIDE div.content
        # (the article's own container, so the selector cannot exclude it), with a
        # newsletter-subscribe box and, on the docs-style posts, a "found a
        # mistake? submit a PR" box. Neither is the article. Its Jekyll/Rouge code
        # blocks are handled by the generic div.highlighter-rouge rule (rouge).
        for t in el.select("div.newsletter, div.submit-pr"):
            t.decompose()

    if opt("vuepress"):
        # VuePress v2 (0xc0ffee.netlify.app) renders each fenced block as
        # <div class="language-c line-numbers-mode"><pre><code> ...prismjs token
        # spans, one <span class="line"> per source line, separated by real
        # newlines... </code></pre><div class="line-numbers">...</div></div>. The
        # language sits ONLY on the outer div; the <code> carries no class, so
        # pandoc writes an INDENTED block and drops the label, and the empty
        # line-number gutter divs would leak in. Rebuild each from the inner <pre>
        # (whose get_text already holds the newlines and indentation) and label it
        # from the div's language- class.
        for div in el.select("div[class*=language-]"):
            lang = next((c[len("language-"):] for c in (div.get("class") or [])
                         if c.startswith("language-")), "")
            pre_in = div.select_one("pre")
            if pre_in is None:
                continue
            div.replace_with(code_block(pre_in.get_text(), lang, s))

    if opt("ec"):
        # Astro Expressive Code renders every source line as a BLOCK-level
        # <div class="ec-line"><div class="code">...styled spans...</div></div>
        # inside <pre data-language="X"><code>, with NO newline anywhere between
        # the lines, so get_text() welds the whole listing onto one physical
        # line (a "//" comment then silently swallows the next statement). The
        # language is on the <pre>; the whole block sits in a
        # <figure class="frame ..."> whose <figcaption> is a code-frame header
        # ("Terminal window", or a file-name tab) - UI chrome, not code. Rebuild
        # each block from its ec-line divs, one newline per line, taking the
        # inner .code text (never the .gutter line numbers), and replace the
        # frame (dropping its caption) so nothing leaks.
        for pre in el.find_all("pre"):
            lines = pre.select("div.ec-line")
            if not lines:
                continue
            lang = (pre.get("data-language") or "").strip()
            # (an empty line's div holds a lone newline, not nothing)
            body = "\n".join(((ln.select_one("div.code") or ln).get_text().strip("\r\n"))
                             for ln in lines)
            target = (pre.find_parent("div", class_="expressive-code")
                      or pre.find_parent("figure") or pre)
            target.replace_with(code_block(body.rstrip("\n") + "\n", lang, s))

    if opt("shiki"):
        # Shiki / hexo highlight: each source line is a <span class="line">,
        # and the lines are separated ONLY by <br> (which get_text drops) or by
        # nothing at all, so get_text() welds the whole function onto one line.
        # hexo also puts a line-number gutter in a sibling <td class="gutter">
        # (or a first <pre> of <span class="line">N</span> integers) and the
        # language on <figure class="highlight LANG"> ("plaintext" = none).
        # Rebuild each block from the code cell's line spans, one newline each.
        # Astro's built-in Shiki writes the <pre> itself, <pre class="astro-code
        # github-dark" data-language="rust">: the language is the attribute
        # (the first class is the theme hook "astro-code", which is how all
        # 25 8ksec pages and infoguard came out bare), and there is no
        # wrapper to look for a <pre> inside.
        for fig in el.select("figure.highlight, div.highlight, pre.astro-code, pre.shiki"):
            cls = [c for c in (fig.get("class") or []) if c != "highlight"]
            lang = cls[0] if cls else ""
            if fig.name == "pre":
                lang = fig.get("data-language") or fig.get("data-lang") or ""
                pre_in = fig
            else:
                codecell = fig.select_one("td.code") or fig
                pre_in = codecell.select_one("pre") or fig.select_one("pre")
            if pre_in is None or not pre_in.select("span.line"):
                continue
            body = "\n".join(ln.get_text() for ln in pre_in.select("span.line"))
            # ("plaintext" is kept as the declaration it is, as everywhere
            # else: _NOLANG; the 8ksec and kylebot goldens keep it)
            fig.replace_with(code_block(body.rstrip("\n") + "\n", lang, s))

    if opt("starlight"):
        # Astro Starlight renders an admonition as <aside class="aside ...">
        # opening with <p class="aside-title" aria-hidden="true">note</p> - a
        # label the theme draws next to an icon, hidden from the browser but read
        # by pandoc, so every note/tip/caution block otherwise opens with a bare
        # "note" word on its own line. Drop the label; the aside body stays.
        for t in el.select("p.aside-title[aria-hidden=true]"):
            t.decompose()

    if opt("lazyimg"):
        # Lazy-loading themes put a placeholder in src (a spinner SVG, a 1x1
        # gif) and the real asset in data-src / data-srcset, so the frozen cache
        # would keep only the placeholder. Promote the real source before
        # absolutise resolves it. A placeholder with no data-* to replace it
        # (a shared 1x1 the theme swaps in by other means) carries no figure, so
        # drop it rather than freeze a spinner.
        _PLACEHOLDER = ("loading.min.svg", "/images/t.png", "lazy.png",
                        "spinner.gif", "blank.gif")
        for img in el.find_all("img"):
            for a, b in (("data-src", "src"), ("data-srcset", "srcset"),
                         ("data-original", "src")):
                if img.get(a):
                    img[b] = img[a]
                    del img[a]
            src = img.get("src") or ""
            if any(p in src for p in _PLACEHOLDER):
                img.decompose()

    if opt("vscode"):
        # Some Blogger posts (willsroot) paste code straight out of VS Code's
        # "Copy With Syntax Highlighting": a run of <span class="hljs-..."> and
        # <span style="...white-space:pre;">, wrapped in a bare <p> with NO
        # <pre> around it. lxml keeps the per-line "\n" text nodes, but with no
        # block element pandoc reads the whole listing as PROSE and
        # backslash-escapes it onto ONE line (\#include \<linux/kernel.h\> ...),
        # destroying every code block on the page. A leaf <p> that carries a
        # preformatted (white-space:pre) or hljs span and spans more than one
        # physical line is such a listing: fence it, keeping the newlines the
        # spans already hold. The multi-line test keeps inline code in prose
        # (single line, no "\n") out of it, and only leaf <p> qualify so the
        # post-body container that wraps everything is never swallowed whole.
        for p in el.find_all("p"):
            if p.find(["p", "div", "ul", "ol", "pre", "table", "blockquote"]):
                continue
            code_span = any(
                "white-space: pre" in (sp.get("style") or "")
                or any(c.startswith("hljs") for c in (sp.get("class") or []))
                for sp in p.find_all("span"))
            text = p.get_text()
            if code_span and "\n" in text:
                p.replace_with(code_block(text.rstrip("\n") + "\n", "", s))
        # The same listing pasted without a <p>: the editor's own outer
        # <span style="display: block; white-space: pre"> sits between the
        # paragraphs (willsroot's alloc_pg_vec listing came out as one line
        # of prose).
        for sp in el.find_all("span"):
            st = (sp.get("style") or "").replace(" ", "")
            if "display:block" in st and "white-space:pre" in st \
                    and sp.find_parent(["span", "p", "pre", "code"]) is None:
                for p in sp.find_all(["p", "div"]):   # a block inside = a new line
                    prev = p.find_previous(string=True)
                    if prev is not None and sp in prev.parents and not prev.endswith("\n"):
                        p.insert_before("\n")
                text = sp.get_text()
                if "\n" in text:
                    sp.replace_with(code_block(text.rstrip("\n") + "\n", "", s))

    if opt("latexml"):
        # arXiv's LaTeXML writes a \lstlisting as a stack of
        # <div class="ltx_listingline">, one per line, which pandoc writes as
        # prose: line numbers inline, "buf-\>page", a blank line between every
        # source line. LaTeXML also embeds the listing's exact source as a
        # base64 "download" link, so rebuild each listing from that payload -
        # byte exact, tabs included - and drop the download link.
        for lst in el.select("div.ltx_listing"):
            lang = ""
            for c in lst.get("class") or []:
                m = re.match(r"ltx_lst_language_(.+)", c)
                if m:
                    lang = m.group(1).lower()
            data = lst.select_one("div.ltx_listing_data a[href^='data:']")
            text = None
            if data is not None:
                payload = data["href"].split("base64,", 1)
                if len(payload) == 2:
                    text = base64.b64decode(payload[1]).decode("utf-8", "replace")
            if text is None:  # no embedded source: rebuild from the numbered lines
                lines = []
                for line in lst.select("div.ltx_listingline"):
                    for num in line.select(".ltx_lst_numbers, .ltx_lst_number"):
                        num.decompose()
                    lines.append(line.get_text())
                text = "\n".join(lines)
            lst.replace_with(code_block(text.rstrip("\n") + "\n", lang, s))
        # Every figure carries the placeholder alt "Refer to caption"; the real
        # caption is the figure's own <figcaption>, kept alongside, so the alt
        # is just noise in the rendered "![Refer to caption](url)".
        for img in el.find_all("img", alt="Refer to caption"):
            img["alt"] = ""
        # A citation "<cite class=ltx_cite>[<a>45</a>]</cite>" is a
        # reference, not a title: no emphasis
        for c in el.select("cite.ltx_cite"):
            c.unwrap()
        # Author block: the affiliation marks (*, †) are plain symbols, and
        # each contact line (Affiliation:, Email:) is a line of its own
        for sup in el.select(".ltx_authors sup.ltx_sup"):
            if re.fullmatch(r"[*†‡§¶]+", sup.get_text(strip=True)):
                sup.replace_with(NavigableString(sup.get_text(strip=True)))
        for c in el.select(".ltx_authors .ltx_personname, .ltx_authors .ltx_contact"):
            c.name = "p"
        for c in el.select(".ltx_authors .ltx_contact_name"):
            c.string = " ".join(c.get_text().split()) + " "
            c.unwrap()
        for m_ in el.select(".ltx_authors math"):
            sym = {"\\dagger": "†", "\\ddagger": "‡", "\\ast": "*", "*": "*"}.get(
                (m_.get("alttext") or "").strip())
            if sym:
                m_.replace_with(NavigableString(sym))
        # LaTeXML's broken mailto targets ("mailto:" / "mailto:%7B" for a
        # brace-grouped address): the address is the text
        for a in el.select('a[href^="mailto:"]'):
            if "@" not in a["href"]:
                a.unwrap()
        # a tabular whose first row sits between the top rule and a rule
        # under it (booktabs \toprule ... \midrule) has that row as header
        for tab in el.select("table.ltx_tabular"):
            trs = tab.find_all("tr", recursive=False) or tab.select("tbody > tr")
            if len(trs) >= 2 and all("ltx_border_t" in (c.get("class") or []) or
                                     "ltx_border_tt" in (c.get("class") or [])
                                     for c in trs[1].find_all(["td", "th"], recursive=False)) and \
                    trs[0].find("th") is None:
                for c in trs[0].find_all("td", recursive=False):
                    c.name = "th"
        # an itemize item holding one paragraph is a tight item
        for li in el.select("li.ltx_item"):
            paras = li.find_all("div", class_="ltx_para", recursive=False)
            if len(paras) == 1 and len(paras[0].find_all("p", recursive=False)) == 1 and \
                    len(paras[0].find_all(True, recursive=False)) == 1:
                paras[0].p.unwrap()
                paras[0].unwrap()
        for c in el.select(".ltx_authors, .ltx_authors .ltx_creator, .ltx_authors .ltx_author_notes, "
                           ".ltx_authors .ltx_author_notes_content"):
            c.name = "div"
        # an itemize's "•" tag (and an enumerate's "1.") is the list marker
        for t in el.select("li > span.ltx_tag_item, li > span.ltx_tag_itemize, li > span.ltx_tag_enumerate"):
            t.decompose()
        # Footnotes: LaTeXML numbers them (ruling 1: GFM footnotes, the
        # paper's numbers); the definitions go to the end of the article
        defs = []
        for note in el.select("span.ltx_note.ltx_role_footnote"):
            mark = note.find("sup", class_="ltx_note_mark")
            num = mark.get_text(strip=True) if mark else str(len(defs) + 1)
            body = note.select_one(".ltx_note_content")
            if body is not None:
                for t in body.select("sup.ltx_note_mark, span.ltx_tag_note"):
                    t.decompose()
                p_ = s.new_tag("p")
                p_.append(raw_md(s, "[^" + num + "]:"))
                p_.append(NavigableString(" "))
                for k in list(body.children):
                    p_.append(k.extract())
                defs.append(p_)
            note.replace_with(raw_md(s, "[^" + num + "]"))
        for p_ in defs:
            el.append(p_)

    gist = opt("gist")
    if gist:
        # Blogger loads every code block through
        # <script src="https://gist.github.com/<id>.js?file=<name>">. A <script>
        # is chrome everywhere else, and dropping it silently emptied ten C
        # listings out of one writeup, so inline each embed from the gist file
        # fetched into DIR (curl -fsSL
        # https://gist.githubusercontent.com/<user>/<id>/raw/<name> -o DIR/<name>).
        for sc in list(el.find_all("script", src=True)):
            m = re.match(r"https?://gist\.github\.com/([^/]+)/([0-9a-f]+)\.js"
                         r"(?:\?file=(.+))?$", sc["src"])
            if not m:
                continue
            user, gid, fname = m.groups()
            # the gist directory may be given relative to the repository
            gdir = gist if os.path.isabs(gist) or os.path.isdir(gist) else \
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", gist)
            path = os.path.join(gdir, fname or gid)
            body = None
            if os.path.exists(path):
                body = open(path, encoding="utf-8", errors="replace").read()
            else:
                # not in the directory: the gist itself, fetched once and kept
                # in the HTML cache (a build of the whole post needs every one)
                import hashlib
                import urllib.request
                raw_url = "https://gist.githubusercontent.com/%s/%s/raw/%s" % (user, gid, fname or "")
                cdir = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                                    "nvim", "docs-html", "gist")
                cp = os.path.join(cdir, hashlib.sha256(raw_url.encode()).hexdigest())
                if os.path.exists(cp):
                    body = open(cp, encoding="utf-8", errors="replace").read()
                else:
                    try:
                        req = urllib.request.Request(raw_url, headers={"User-Agent": "Mozilla/5.0 docs-viewer"})
                        with urllib.request.urlopen(req, timeout=30) as r:
                            body = r.read().decode("utf-8", "replace")
                        os.makedirs(cdir, exist_ok=True)
                        open(cp, "w", encoding="utf-8").write(body)
                    except Exception:
                        body = None
            if body is None:
                sys.exit("webextract.py: gist file not fetched: " + path)
            lang = "c" if (fname or "").endswith((".c", ".h")) else ""
            sc.replace_with(code_block(body.rstrip("\n") + "\n", lang, s))

    if opt("sphinx"):
        # A MyST link written inside a literal ("`kafl fuzz [--trace](../
        # reference/fuzzer_configuration.md#trace)`", kAFL): the source's
        # markdown printed raw in the code. The author meant the link: the
        # literal around it stays code, the link is a link (its .md target
        # the rendered .html page).
        _mdlink = re.compile(r"\[([^\]\n]+)\]\(([^()\s]+)\)")
        for c in el.find_all("code"):
            if c.find_parent(["pre", "a"]) is not None or c.find("a") is not None:
                continue
            txt = c.get_text()
            ml = _mdlink.search(txt)
            # (a literal that IS a markdown link, or one to an absolute URL,
            # is an example of the syntax: furo's "`[alt text](https://...)`")
            if not ml or ml.group(0) == txt.strip() or \
                    re.match(r"[a-z][a-z0-9+.-]*:", ml.group(2)):
                continue
            parts, pos = [], 0
            for m in _mdlink.finditer(txt):
                if m.start() > pos:
                    parts.append(("code", txt[pos:m.start()]))
                href = m.group(2)
                if not re.match(r"[a-z][a-z0-9+.-]*:|/|#", href):
                    href = re.sub(r"\.md(?=#|$)", ".html", href)
                parts.append(("link", (m.group(1), href)))
                pos = m.end()
            if pos < len(txt):
                parts.append(("code", txt[pos:]))
            for kind, val in parts:
                if kind == "code":
                    lead, core, trail = re.match(r"(\s*)(.*?)(\s*)$", val, re.S).groups()
                    if lead:
                        c.insert_before(NavigableString(lead))
                    if core:
                        nc = s.new_tag("code"); nc.string = core
                        c.insert_before(nc)
                    if trail:
                        c.insert_before(NavigableString(trail))
                else:
                    a = s.new_tag("a", href=urljoin(base, val[1]) if base else val[1])
                    nc = s.new_tag("code"); nc.string = val[0]
                    a.append(nc)
                    c.insert_before(a)
            c.decompose()
        # Sphinx's smartquotes turn "--accel" written in prose into
        # "–accel" (QEMU: multi-thread-tcg, build-system, ebpf_rss,
        # zoned-storage): copied, it is a broken option. An en dash that
        # starts an option-shaped word, after a space, "(" or the start of
        # the text, is the "--" the author typed; in a literal always.
        for t in el.find_all(string=re.compile("\u2013")):
            if type(t) is not NavigableString or t.find_parent("pre") is not None:
                continue
            txt = str(t)
            if t.find_parent(["code", "kbd", "samp", "tt"]) is not None:
                new = txt.replace("\u2013", "--")
            else:
                new = re.sub(r"(^|[\s(\[/\"'\u201c\u2018])\u2013(?=[a-z][a-z0-9]*(?:-[a-z0-9]+)*\b)",
                             r"\1--", txt)
            if new != txt:
                t.replace_with(NavigableString(new))
        # A docutils markup error ("problematic") is printed by Sphinx as
        # the author's raw text, linked to a system message that the build
        # drops: "[*](#id1)nix-like", "[``](#id1)Arc``ed" (styx; the anchors
        # gate saw the dead #id1). The text stays, the link goes; an inline
        # literal whose closing "``" was glued to a suffix ("``Arc``ed") is
        # the code span the author meant.
        for sp in el.select("span.problematic"):
            a = sp.parent if sp.parent is not None and sp.parent.name == "a" else None
            if a is not None and (a.get("href") or "").startswith("#") and \
                    len([k for k in a.children if getattr(k, "name", None) or str(k).strip()]) == 1:
                a.unwrap()
            raw = sp.get_text()
            nxt = sp.next_sibling
            new = NavigableString(raw)
            if raw == "``" and type(nxt) is NavigableString:
                m = re.match(r"([^`\s][^`]*?)``(.*)$", str(nxt), re.S)
                if m:
                    new = s.new_tag("code"); new.string = m.group(1)
                    nxt.replace_with(NavigableString(m.group(2)))
            if sp.get("id"):
                # (its id is an anchor the anc opt records: kept on an
                # empty span in place)
                sp.clear(); sp.insert_after(new)
            else:
                sp.replace_with(new)
        # A role the docstring's author got wrong is printed by Sphinx as
        # literal text (lldb SBAddress: "`SBAddress.SetLoadAddress' or
        # :py:class:`SBTarget.ResolveLoadAddress"): the role name is markup,
        # not text; the target stays.
        _role = re.compile(r"(?<![\w:`]):(?:(?:py|c|cpp|js|rst|std):)?(?:func|meth|class|mod|attr|"
                           r"data|exc|obj|const|ref|doc|term|envvar|option|type|member|macro|"
                           r"struct|enum|var|param|any|code|samp|file|program|command):`")
        for t in el.find_all(string=_role):
            # (not in a signature: there it is the value of a string the
            # object holds, qbindiff's help_msg, and code is byte-exact)
            if type(t) is NavigableString and t.find_parent("pre") is None and \
                    t.find_parent("dt") is None:
                # (only a role whose closing backtick never comes: a role
                # written correctly inside a literal is an example of rST
                # markup, the kernel's doc-guide quoting ":ref:`last row`")
                parts = str(t)
                lit = t.find_parent("code")
                if lit is not None and re.search(_role.pattern + r"[^`]*`", lit.get_text()):
                    continue    # (closed within the literal's whole text)
                new = re.sub(_role.pattern + r"(?=[^`]*$)", "", parts)
                if new != parts:
                    t.replace_with(NavigableString(new))
        # The kernel's alabaster pages open the article with <div
        # class="language-selection"> (the translations picker): 352 pages
        # began with a language list and every anchor was shifted by it.
        for t in el.select("div.language-selection"):
            t.decompose()
        # A heading the contents directive links back to its own entry,
        # <h2><a class="toc-backref" href="#id2">Introduction</a></h2>,
        # reads "## [Introduction](#id2)" (970 in a kernel build, 426 in
        # QEMU); the contents list it points at is navigation.
        for a in el.select("a.toc-backref"):
            a.unwrap()
        # The page's own contents list (".. contents::"): <nav class=
        # "contents"> on docutils >= 0.18, which the generic <nav> rule
        # already drops, and <div class="contents topic"> before that, which
        # was printed - about 900 links at the top of LangRef 7.0, a list on
        # every Ansible 2.9 module page. The viewer has its own outline.
        for t in el.select("div.contents.topic, nav.contents, aside.contents.topic"):
            t.decompose()
        # sphinx-doc.org's own theme puts its previous/next pager inside
        # div.body: two empty links and "Previous" / "Next" paragraphs.
        for t in el.select("div.related-pages"):
            t.decompose()

        def _bold_p(text_or_nodes, ident=None):
            p_ = s.new_tag("p")
            st_ = s.new_tag("strong")
            if isinstance(text_or_nodes, str):
                st_.string = text_or_nodes
            else:
                for k_ in text_or_nodes:
                    st_.append(k_.extract())
            p_.append(st_)
            if ident:
                p_["id"] = ident
            return p_

        # An inline Bootstrap dropdown of cross-references (LIEF: "parsed
        # with <div class="dropdown" style="display:inline"><a data-toggle=
        # "dropdown" href="#"><code>lief.ELF.parse()</code></a><div class=
        # "dropdown-menu"><a class="dropdown-item" ...>"): as divs it broke
        # the sentence into five paragraphs. The site's text is the toggle;
        # the menu's links follow it in parentheses.
        for dd_ in el.select("div.dropdown"):
            tog = dd_.find("a", attrs={"data-toggle": "dropdown"}) or \
                dd_.find(attrs={"data-bs-toggle": "dropdown"})
            menu = dd_.select_one("div.dropdown-menu")
            if tog is None or menu is None:
                continue
            sp_ = s.new_tag("span")
            if tog.get("id"):
                sp_["id"] = tog["id"]
            for k_ in list(tog.children):
                sp_.append(k_.extract())
            while sp_.contents and type(sp_.contents[0]) is NavigableString \
                    and not str(sp_.contents[0]).strip():
                sp_.contents[0].extract()
            items = [a for a in menu.find_all("a", href=True)]
            if items:
                sp_.append(NavigableString(" ("))
                for n_, a in enumerate(items):
                    if n_:
                        sp_.append(NavigableString(", "))
                    a.attrs = {"href": a["href"]}
                    for t_ in (a.find(string=True), ):
                        if t_ is not None and str(t_).strip() == "":
                            t_.extract()
                    _edge = [t_ for t_ in a.find_all(string=True)]
                    if _edge:
                        _edge[0].replace_with(NavigableString(str(_edge[0]).lstrip()))
                        _edge = a.find_all(string=True)
                        _edge[-1].replace_with(NavigableString(str(_edge[-1]).rstrip()))
                    sp_.append(a.extract())
                sp_.append(NavigableString(")"))
            dd_.replace_with(sp_)
            par = sp_.parent
            if par is not None and par.name == "div" and not par.find(
                    ["div", "p", "pre", "ul", "ol", "table", "blockquote", "dl"]):
                par.name = "p"

        # --- tabs. Every tab extension prints all the labels first (as
        # buttons or radio labels) and then all the panels, so in text no
        # panel says what it is: three listings in a row with nothing
        # naming the language (LIEF), the install commands for Helm and for
        # the OCI registry indistinguishable (cilium). Each label becomes a
        # bold line directly above its own panel.
        #   sphinx-tabs    div.sphinx-tabs > div[role=tablist] > button.
        #                  sphinx-tabs-tab[aria-controls=ID] ... div.sphinx-
        #                  tabs-panel#ID
        #   sphinx-design  div.sd-tab-set > (input, label.sd-tab-label,
        #                  div.sd-tab-content)*
        #   sphinx-inline-tabs (furo)  div.tab-set > (input, label.tab-label,
        #                  div.tab-content)*
        for tabs in el.select("div.sphinx-tabs"):
            labels = {}
            bars = [b for b in tabs.find_all(attrs={"role": "tablist"})
                    if b.find_parent("div", class_="sphinx-tabs") is tabs]
            for bar in bars:
                for b in bar.find_all(["button", "a", "div"], attrs={"aria-controls": True}):
                    labels[b["aria-controls"]] = (" ".join(b.get_text().split()), b.get("id"))
                bar.decompose()
            for panel in tabs.find_all("div", class_="sphinx-tabs-panel"):
                if panel.find_parent("div", class_="sphinx-tabs") is not tabs:
                    continue
                lab = labels.get(panel.get("id"))
                if lab and lab[0]:
                    bp_ = _bold_p(lab[0], lab[1])
                    if panel.get("id"):
                        # the panel's id lands on its label line too
                        bp_.append(s.new_tag("span", id=panel["id"]))
                        del panel["id"]
                    panel.insert_before(bp_)
        for lab in el.select("label.sd-tab-label, label.tab-label"):
            text = " ".join(lab.get_text().split())
            if text:
                # the tab's ids (its radio input, its panel) are what a
                # "?tab=" style link targets; they land on the label line
                new_p = _bold_p(text, lab.get("for") or lab.get("id"))
                panel = lab.find_next_sibling("div")
                if panel is not None and panel.get("id") and \
                        set(panel.get("class") or []) & {"sd-tab-content", "tab-content"}:
                    new_p.insert(0, s.new_tag("span", id=panel["id"]))
                    del panel["id"]
                lab.replace_with(new_p)
            else:
                lab.decompose()
        for t in el.select("div.sd-tab-set > input, div.tab-set > input"):
            t.decompose()

        # --- sphinx-design. A card or a dropdown is a box; flattened, its
        # title, text and footer were loose paragraphs with nothing marking
        # where the box starts or ends, and a clickable card's hidden link
        # text was a paragraph of its own. A quote with the title in bold
        # (linked, when the whole card is a link) is the box.
        for dd_ in el.select("details.sd-dropdown"):
            sm = dd_.find("summary")
            title = None
            if sm is not None:
                for junk in sm.select(".sd-summary-icon, .sd-summary-state-marker, "
                                      ".sd-summary-up, .sd-summary-down, svg"):
                    junk.decompose()
                if sm.get_text(strip=True):
                    inner_ = sm.select_one(".sd-summary-text") or sm
                    title = _bold_p(list(inner_.children))
                sm.decompose()
            for body in dd_.select("div.sd-summary-content"):
                body.unwrap()
            if title is not None:
                dd_.insert(0, title)
            dd_.name = "blockquote"
            dd_.attrs = {"id": dd_["id"]} if dd_.get("id") else {}
        for card in el.select("div.sd-card"):
            link = None
            for a in card.select("a.sd-stretched-link"):
                if a.find_parent("div", class_="sd-card") is card:
                    link = a.get("href")
                    a.decompose()
            for tt in card.select("div.sd-card-title, .sd-card-title"):
                if tt.find_parent("div", class_="sd-card") is not card:
                    continue
                p_ = s.new_tag("p")
                st_ = s.new_tag("strong")
                holder = st_
                if link:
                    holder = s.new_tag("a", href=link)
                    st_.append(holder)
                for k_ in list(tt.children):
                    holder.append(k_.extract())
                p_.append(st_)
                tt.replace_with(p_)
            for part in card.select("div.sd-card-header, div.sd-card-body, "
                                    "div.sd-card-footer"):
                if part.find_parent("div", class_="sd-card") is card:
                    # loose text in a header/footer must stay a paragraph
                    if not part.find(["p", "div", "ul", "ol", "pre", "table"]) \
                            and part.get_text(strip=True):
                        part.name = "p"
                        part.attrs = {}
                    else:
                        part.unwrap()
            card.name = "blockquote"
            card.attrs = {"id": card["id"]} if card.get("id") else {}
        for w in el.select("div.sd-container-fluid, div.sd-row, div.sd-col"):
            w.unwrap()

        # --- nbsphinx. A notebook cell's prompt is its own little listing,
        # <div class="prompt highlight-none"><pre>[2]:</pre>, which came out
        # as a fence holding "[2]:" before every cell; an output's empty
        # prompt is an empty div. The site prints "In [2]:" / "Out[2]:".
        for pr in el.select("div.nbinput > div.prompt, div.nboutput > div.prompt"):
            text = " ".join(pr.get_text().split())
            if not text:
                pr.decompose()
                continue
            inp = "nbinput" in (pr.parent.get("class") or [])
            p_ = s.new_tag("p")
            p_.string = ("In " if inp else "Out") + text
            pr.replace_with(p_)

        # --- line blocks: an address, a poem, a man page synopsis. One
        # <div class="line"> per line, a nested div.line-block for each level
        # of indentation. As divs every line was a paragraph of its own and
        # the indentation was gone; it is one paragraph of hard-broken lines,
        # an indented line led by four no-break spaces per level.
        # A table row whose every cell is a line block (the built-in
        # functions index: four columns of "A / abs() / aiter() ..." in ONE
        # row) shows its lines side by side: line k of each cell is row k.
        for tr in el.select("tr"):
            tds = tr.find_all(["td", "th"], recursive=False)
            if len(tds) < 2:
                continue
            blocks = []
            for td in tds:
                kids = [k for k in td.children if getattr(k, "name", None) or str(k).strip()]
                if len(kids) != 1 or getattr(kids[0], "name", None) != "div" or \
                        "line-block" not in (kids[0].get("class") or []) \
                        or kids[0].find("div", class_="line-block") is not None:
                    blocks = None
                    break
                blocks.append(kids[0].find_all("div", class_="line", recursive=False))
            if not blocks:
                continue
            new_rows = []
            for k in range(max(len(b) for b in blocks)):
                nr = s.new_tag("tr")
                for b in blocks:
                    nc = s.new_tag("td")
                    if k < len(b):
                        for ch in list(b[k].children):
                            if getattr(ch, "name", None) == "br":
                                continue
                            nc.append(ch.extract())
                    nr.append(nc)
                new_rows.append(nr)
            for nr in new_rows:
                tr.insert_before(nr)
            tr.decompose()

        for lb in el.select("div.line-block"):
            if lb.find_parent("div", class_="line-block") is not None:
                continue
            box = s.new_tag("div")
            if lb.get("id"):
                box["id"] = lb["id"]
            p_ = None
            for ln in lb.select("div.line"):
                if not ln.get_text(strip=True) and ln.find("img") is None:
                    p_ = None       # an empty line ("|" alone) is a blank line
                    continue
                if p_ is None:
                    p_ = s.new_tag("p")
                    box.append(p_)
                else:
                    p_.append(s.new_tag("br"))
                depth = sum(1 for a_ in ln.parents
                            if getattr(a_, "get", None) and
                            "line-block" in (a_.get("class") or [])) - 1
                if depth > 0 and lb.find_parent(["td", "th"]) is None:
                    # (in a table cell the lines become one line and the
                    # indentation would be padding inside it)
                    p_.append(NavigableString("\u00a0" * (4 * depth)))
                for k_ in list(ln.children):
                    p_.append(k_.extract())
            lb.replace_with(box)

        # A figure that is a list item (an hlist of pictures): pandoc opens
        # the item with an empty line, "- \n  ![](x)\n  caption". The
        # picture and its caption are two paragraphs of the item.
        for fig in el.select("li > figure"):
            box = s.new_tag("div")
            for k_ in list(fig.children):
                nm_ = getattr(k_, "name", None)
                if nm_ == "figcaption":
                    for kk in list(k_.children):
                        box.append(kk.extract())
                elif nm_ in ("img", "a"):
                    p_ = s.new_tag("p")
                    p_.append(k_.extract())
                    box.append(p_)
                elif nm_:
                    box.append(k_.extract())
            first_ = box.find(True)
            if fig.get("id") and first_ is not None:
                first_.insert(0, s.new_tag("span", id=fig["id"]))
            fig.replace_with(box)
            box.unwrap()

        # A horizontal list is a layout table with one <ul> per column
        # (table.hlist): it is its lists.
        for tbl in el.select("table.hlist"):
            box = s.new_tag("div")
            for td in tbl.find_all("td"):
                for k_ in list(td.children):
                    box.append(k_.extract())
            tbl.replace_with(box)

        # A docutils error left in the page (an unresolved RST reference,
        # "`Debugging`_"): <a href="#system-message-1"><span class=
        # "problematic">; the system message it links to is not printed, so
        # the source text stays and the link goes.
        for a in el.select('a[href^="#system-message"]'):
            a.unwrap()
        for sp in el.select("span.problematic"):
            if sp.get("id"):
                sp.insert_before(s.new_tag("span", id=sp["id"]))
            sp.unwrap()

        # A docutils sidebar (".. sidebar:: Tutorial": <aside class=
        # "sidebar"> on docutils >= 0.18, <div class="sidebar"> before) is a
        # box beside the text: a quote whose first line is its bold title.
        for sb in el.select("aside.sidebar, div.sidebar, aside.topic, div.topic"):
            if "contents" in (sb.get("class") or []) or sb.parent is None:
                continue
            if sb.find_parent(["aside", "div"], class_=["sidebar", "topic"]) is not None:
                continue
            tt = sb.find("p", class_=["sidebar-title", "topic-title"])
            if tt is not None:
                for a in tt.select("a.headerlink"):
                    a.decompose()
                st_ = s.new_tag("strong")
                for k_ in list(tt.children):
                    st_.append(k_.extract())
                tt.append(NavigableString(_TIGHT))
                tt.append(st_)
                tt["class"] = []
            sb.name = "blockquote"
            sb.attrs = {"id": sb["id"]} if sb.get("id") else {}

        # Titles the theme draws bold and docutils writes as a classed <p>
        # or <div>: a topic's, a sidebar's, a toctree's caption ("Using
        # drgn" over the list of pages), a code block's caption. Printed
        # bare they read as a stray one-line paragraph. (A table caption is
        # already bold, see flatten_tables.)
        for p_ in el.select("p.topic-title, p.sidebar-title, "
                            "div.toctree-wrapper > p.caption, p.caption[role=heading], "
                            "div.code-block-caption"):
            for a in p_.select("a.headerlink"):
                a.decompose()
            if p_.find("strong") is None and p_.get_text(strip=True):
                st_ = s.new_tag("strong")
                for k_ in list(p_.children):
                    st_.append(k_.extract())
                p_.append(st_)
                p_.name = "p"

        # A glossary term's classifier, "Term : classifier" on the site (the
        # " : " is CSS), was welded on: "Termclassifier".
        for sp in el.select("dt > span.classifier, dt span.classifier"):
            sp.insert_before(NavigableString(" : "))
            sp.unwrap()

        # docutils indents with <blockquote><div>...</div></blockquote>.
        # When all it holds is an object description, the indentation is
        # an accident of the RST source, not a quotation: four kernel
        # functions (driver-api/connector) were documented under
        # "> ### sig", a heading the outline cannot reach. (An indented
        # list, listing or table keeps its quote: that is how the site
        # shows the indentation.)
        for bq in el.find_all("blockquote"):
            kids = [k for k in bq.children if getattr(k, "name", None) or str(k).strip()]
            if len(kids) != 1 or getattr(kids[0], "name", None) != "div" or kids[0].get("class"):
                continue
            inner = [k for k in kids[0].children
                     if getattr(k, "name", None) or str(k).strip()]
            if inner and all(
                    getattr(k, "name", None) == "dl" and
                    (set(k.get("class") or []) & {"function", "macro", "type", "struct",
                                                   "c", "cpp", "py", "member", "var"})
                    for k in inner):
                kids[0].unwrap()
                bq.unwrap()

        # sphinx's C++ domain writes an expression role as <span class=
        # "cpp-expr sig sig-inline cpp"> of token spans and links: "*r" came
        # out as "*[r](url)", an unclosed emphasis and a link.
        for sp in el.select("span.cpp-expr, span.c-expr"):
            code = s.new_tag("code")
            code.string = sp.get_text()
            links = sp.find_all("a", href=True)
            if len(links) == 1 and "c-expr" in (sp.get("class") or []):
                # ":c:expr:`PyObject*`" links its one type: the whole span is
                # the link text
                a = s.new_tag("a", href=links[0]["href"])
                a.append(code)
                sp.replace_with(a)
            else:
                sp.replace_with(code)

        # docutils option lists, <dl class="option-list"><dt><kbd><span
        # class="option">--fd=<var>FDNUM</var></span></kbd>, <kbd>...: the
        # option was plain text and only its metavariable code, "--fd=`FDNUM`"
        # (19 options of volatility's CLI page, QEMU's vhost-user tools).
        # The whole term is what one types.
        for dt in el.select("dl.option-list > dt"):
            text = " ".join(dt.get_text().split())
            if text:
                code = s.new_tag("code")
                code.string = text
                dt.clear()
                dt.append(code)

        # An image with no :alt: gets its own path as alt text,
        # "![../../_images/cluster_pool.png](https://...)": the file name
        # says as much, and a URL says nothing the link does not.
        for img in el.find_all("img"):
            alt, src = img.get("alt") or "", img.get("src") or ""
            if alt and alt == src:
                img["alt"] = "" if re.match(r"https?://", alt) else alt.rsplit("/", 1)[-1]
        # Old docutils writes a docinfo / field list as <table class=
        # "docutils field-list"> of <th class="field-name">Date:</th><td
        # class="field-body">...</td> rows, which is a table with an empty
        # header in markdown. Same form as dl.field-list below: a bold
        # label and the value on one line.
        for tbl in el.select("table.docutils.field-list"):
            if tbl.find_parent("table") is not None:
                continue
            box = s.new_tag("div")
            for tr in tbl.find_all("tr"):
                th = tr.find("th", class_="field-name")
                td = tr.find("td", class_="field-body")
                if th is None or td is None:
                    continue
                label = " ".join(th.get_text().split())
                blocks = cell_blocks(td, s)
                strong = s.new_tag("strong")
                strong.string = label if label.endswith(":") else label + ":"
                if blocks and blocks[0].name == "p":
                    blocks[0].insert(0, NavigableString(" "))
                    blocks[0].insert(0, strong)
                else:
                    p_ = s.new_tag("p")
                    p_.append(strong)
                    blocks.insert(0, p_)
                for b in blocks:
                    box.append(b)
            if tbl.get("id"):
                box.insert(0, s.new_tag("span", id=tbl["id"]))
            tbl.replace_with(box)
        # Sphinx (sphinx_rtd_theme, writer-html4) puts the lexer NOWHERE the
        # code block can be read from: the <pre> and the <code> carry no class
        # at all and the language sits on the GRANDPARENT,
        # <div class="highlight-c"><div class="highlight"><pre>. 460 of the
        # kernel-labs book's 492 listings shipped with no language because of
        # it. "highlight-none" is Sphinx for "a literal block", which is the
        # absence of a language, not a language called none.
        for cont in el.select("div[class*=highlight-]"):
            lang = next((c[len("highlight-"):] for c in (cont.get("class") or [])
                         if c.startswith("highlight-")), "")
            pre_in = cont.select_one("pre")
            if pre_in is None:
                continue
            body = pre_in.get_text()
            # "highlight-default" is Sphinx's own guess-the-language mode, and
            # what it guesses for an interpreter session is Python. Nothing
            # else is inferred: a default block without a prompt stays bare.
            if lang in ("default", "", "none") and body.lstrip().startswith(">>> "):
                lang = "pycon"
            # sphinx=LANG: the project's own default lexer, for a site whose
            # "highlight-default" blocks are all one language (Python 2.7's
            # docs: every Pygments-lexed default block is Python). Only a
            # block Pygments actually tokenised; a failed lex has no spans.
            elif lang == "default" and isinstance(opt("sphinx"), str) and \
                    opt("sphinx") and pre_in.find("span", class_=True) is not None:
                lang = opt("sphinx")
            # Sphinx 1.x marks a literal block it could not lex with the
            # project's default lexer all the same, <div class="highlight-
            # python"><pre>&lt;result&gt; = select ...</pre></div>: the <pre>
            # is a direct child with no token spans (LangRef 3.4's IR
            # syntax blocks were labelled python).
            elif cont.select_one("div.highlight") is None and pre_in.find("span") is None \
                    and pre_in.parent is cont:
                lang = ""
            new_pre = code_block(body, lang, s)
            # a labelled literal block (".. _cdrom-drive-status:" above it)
            # keeps its label; four kernel labels pointed at nothing
            ident = cont.get("id") or pre_in.get("id")
            if ident:
                # on a wrapper: pandoc drops the language of a <pre id>
                wrap_ = s.new_tag("div", id=ident)
                wrap_.append(new_pre)
                new_pre = wrap_
            cont.replace_with(new_pre)
        # Sphinx also breaks every inline literal into one <span class="pre">
        # per whitespace-separated token, which pandoc writes as one backtick
        # run per span welded together: `struct`` ``file_operations`. 571 of
        # the book's inline literals came out that way, and a reader cannot
        # tell the stray backticks from the code. The spans are a line-breaking
        # hint, and the whitespace between them is a real space.
        for code in el.find_all("code"):
            if len(code.select("span.pre")) < 1:
                continue
            code.string = " ".join(code.get_text().split())

        # --- object descriptions: the API reference itself.
        #
        # Sphinx writes every documented function, class, method, C macro and
        # command-line option as <dl class="py method"><dt class="sig">
        # signature</dt><dd>body</dd></dl>. GFM has no definition list, so
        # pandoc used to print the <dt> as an ordinary line ending in a hard
        # break, with every piece of signature markup turned into inline
        # markdown: `*static *\_decompress_dwarf_section(*section*)[\[source\]]
        # (https://...)`. That is the line a reader looks for, and it was the
        # least readable one on the page and impossible to search for (the
        # name is split by `*` and `\`).
        #
        # The signature becomes a HEADING holding one code span, which is how
        # the built site draws it (a monospace bar). A code span needs no
        # escaping, so `__init__(self, *args, **kwargs)` is stored verbatim; a
        # heading puts it in the viewer's table of contents. The level follows
        # the enclosing section and the nesting of the description (a method
        # sits one below its class). Old Sphinx (< 3.5) has no "sig" class and
        # names the <dl> after the object type alone, hence _OBJ.
        _OBJ = {"function", "class", "method", "attribute", "data", "exception",
                "classmethod", "staticmethod", "property", "module", "macro",
                "type", "member", "var", "struct", "union", "enum",
                "enumerator", "describe", "option", "cmdoption", "envvar",
                "directive", "role", "decorator", "decoratormethod", "object",
                "pdbcommand", "opcode"}
        _NOT_OBJ = {"field-list", "simple", "glossary", "footnote",
                    "option-list", "citation"}

        def _is_obj(dl):
            cls = set(dl.get("class") or [])
            if cls & _NOT_OBJ:
                return False
            for dt in dl.find_all("dt", recursive=False):
                if "sig" in (dt.get("class") or []):
                    return True
                if (cls & _OBJ) and dt.get("id"):
                    return True
            return bool(cls & _OBJ) and dl.find("dt", recursive=False) is not None

        def _section_level(node):
            # The heading level of the section a node sits in: Sphinx wraps
            # each section in <section> (older: <div class="section">) whose
            # first child is its <hN>.
            for anc in node.parents:
                if anc.name == "section" or "section" in (anc.get("class") or []):
                    for ch in anc.children:
                        nm = getattr(ch, "name", None)
                        if nm and re.fullmatch(r"h[1-6]", nm):
                            return int(nm[1])
            return 1

        # An object documented inside a table cell (the datamodel page's
        # "Attribute | Meaning" tables): a heading cannot sit in a cell, and
        # one there made the whole table a layout table. In a cell the
        # signature is one code span on its own line of the cell; the id
        # stays on it.
        for dl in [d for d in el.find_all("dl") if _is_obj(d) and
                   d.find_parent(["td", "th"]) is not None]:
            box = s.new_tag("div")
            for ch in list(dl.children):
                nm = getattr(ch, "name", None)
                if nm == "dt":
                    for a in ch.select("a.headerlink"):
                        a.decompose()
                    p_ = s.new_tag("p")
                    if ch.get("id"):
                        p_["id"] = ch["id"]
                    code = s.new_tag("code")
                    code.string = " ".join(ch.get_text().split())
                    p_.append(code)
                    box.append(p_)
                elif nm == "dd":
                    for k_ in list(ch.children):
                        box.append(k_.extract())
            if dl.get("id"):
                box["id"] = dl["id"]
            dl.replace_with(box)
            box.unwrap() if not box.get("id") else None

        _objs = []
        for dl in el.find_all("dl"):
            if not _is_obj(dl):
                continue
            depth = sum(1 for anc in dl.parents
                        if anc.name == "dl" and _is_obj(anc))
            _objs.append((dl, min(6, _section_level(dl) + 1 + depth)))
        for dl, level in _objs:
            box = s.new_tag("div")
            # An object can be reachable under several ids: a label on the
            # <dl> (".. _auditing:" above sys.audit), an alias written as an
            # empty <span id> beside or inside the <dt> (bytearray.append is
            # documented once, as sequence.append). All of them must land on
            # the heading, or the symbol index points at nothing.
            extra = [dl["id"]] if dl.get("id") else []
            for ch in list(dl.children):
                nm = getattr(ch, "name", None)
                if nm == "span" and ch.get("id") and not ch.get_text(strip=True):
                    extra.append(ch["id"])
                    ch.decompose()
                    continue
                if nm == "dt":
                    for sp in ch.find_all(id=True):
                        extra.append(sp["id"])
                    src = None
                    for a in ch.find_all("a"):
                        acls = a.get("class") or []
                        txt = a.get_text(strip=True)
                        if "headerlink" in acls:
                            a.decompose()
                        elif txt in ("[source]", "[docs]", "[view source]") or \
                                a.select_one(".viewcode-link, .linkcode-link"):
                            src = a.get("href")
                            a.decompose()
                    # Breathe ends a template header with <br>, "template
                    # <typename T><br>class Range": without a space the
                    # heading read "template<typename T>class Range".
                    for br in ch.find_all("br"):
                        br.replace_with(NavigableString(" "))
                    sig = " ".join(ch.get_text().split())
                    # "name ( args )" is how the spans read once whitespace
                    # nodes are collapsed; the site shows no such gaps.
                    sig = re.sub(r"\s+([,)\]])", r"\1", sig)
                    sig = re.sub(r"([(\[])\s+", r"\1", sig)
                    if not sig:
                        continue
                    h = s.new_tag("h%d" % level)
                    if ch.get("id"):
                        h["id"] = ch["id"]
                    for i in extra:
                        if i != ch.get("id"):
                            h.append(s.new_tag("span", id=i))
                    extra = []
                    code = s.new_tag("code")
                    code.string = sig
                    h.append(code)
                    if src:
                        h.append(NavigableString(" "))
                        a = s.new_tag("a", href=src)
                        a.string = "source"
                        h.append(a)
                    box.append(h)
                elif nm == "dd":
                    for sub in list(ch.children):
                        box.append(sub.extract())
            dl.replace_with(box)

        # A field list (Parameters / Returns / Raises / Return type) is the
        # same <dl> shape and lost its structure the same way: the label ran
        # into the first item. A bold label over the list is what the site
        # draws; a one-paragraph field (Return type: int) stays on one line.
        for dl in el.select("dl.field-list"):
            box = s.new_tag("div")
            label = None
            for ch in list(dl.children):
                nm = getattr(ch, "name", None)
                if nm == "dt":
                    label = " ".join(ch.get_text().split())
                elif nm == "dd" and label is not None:
                    kids = [k for k in ch.children
                            if getattr(k, "name", None) or str(k).strip()]
                    strong = s.new_tag("strong")
                    strong.string = label if label.endswith(":") else label + ":"
                    if len(kids) == 1 and getattr(kids[0], "name", None) == "p":
                        p = kids[0].extract()
                        p.insert(0, NavigableString(" "))
                        p.insert(0, strong)
                        box.append(p)
                    else:
                        p = s.new_tag("p")
                        p.append(strong)
                        box.append(p)
                        for k in list(ch.children):
                            box.append(k.extract())
                    label = None
            if dl.get("id"):
                box.insert(0, s.new_tag("span", id=dl["id"]))
            dl.replace_with(box)

        # Command-line options written as a plain definition list straight
        # under a section, every term starting with a dash: QEMU's
        # invocation page documents all 211 of its options that way, with no
        # object markup and no ids. They are the page's signatures, so each
        # is a heading holding the whole option in one code span ("-g
        # widthxheight[xdepth]" is six inline pieces on the site), like a
        # cmdoption object description.
        for dl in el.find_all("dl"):
            if set(dl.get("class") or []) - {"simple"} or dl.parent is None:
                continue
            par = dl.parent
            if not (par.name == "section" or "section" in (par.get("class") or [])):
                continue
            dts = dl.find_all("dt", recursive=False)
            dash = [d for d in dts if d.get_text().lstrip().startswith("-")]
            # (QEMU's Debug/Expert list has one broken term, "\ton stderr",
            # among 37 options: a stray term does not make it prose)
            if not dts or dl.find("dd", recursive=False) is None or \
                    len(dash) < max(1, 0.8 * len(dts)):
                continue
            level = min(6, _section_level(dl) + 1)
            box = s.new_tag("div")
            if dl.get("id"):
                box["id"] = dl["id"]
            for ch in list(dl.children):
                nm = getattr(ch, "name", None)
                if nm == "dt" and not ch.get_text().lstrip().startswith("-"):
                    p_ = s.new_tag("p")
                    st_ = s.new_tag("strong")
                    st_.string = " ".join(ch.get_text().split())
                    p_.append(st_)
                    box.append(p_)
                elif nm == "dt":
                    h = s.new_tag("h%d" % level)
                    if ch.get("id"):
                        h["id"] = ch["id"]
                    for sp in ch.find_all(id=True):
                        h.append(s.new_tag("span", id=sp["id"]))
                    code = s.new_tag("code")
                    code.string = " ".join(ch.get_text().split())
                    h.append(code)
                    box.append(h)
                elif nm == "dd":
                    for sub in list(ch.children):
                        box.append(sub.extract())
            dl.replace_with(box)

        # Any other definition list (a glossary, an option table written by
        # hand) becomes a list whose items open with the term in bold. pandoc's
        # own rendering is "term<hard break>definition" at the left margin,
        # which loses where one entry ends once a definition has two
        # paragraphs or a code block.
        for dl in el.find_all("dl"):
            if dl.find_parent("pre") is not None:
                continue
            if set(dl.get("class") or []) & {"citation", "footnote"}:
                continue    # docutils_notes()
            if dl.find("dd", recursive=False) is None or "toc" in (dl.get("class") or []):
                # Terms with no definitions are a plain list, and so is a
                # table of contents: DocBook writes each chapter's as
                # <dl class="toc">, an entry per <dt> and its sub-entries as a
                # nested <dl> in the <dd> after it. As "terms" the entries were
                # folded into one item and set in bold, on all 13 valgrind
                # manual pages.
                ul = s.new_tag("ul")
                li = None
                for ch in list(dl.children):
                    nm = getattr(ch, "name", None)
                    if nm == "dt":
                        ch.name = "li"
                        li = ch.extract()
                        ul.append(li)
                    elif nm == "dd" and li is not None:
                        for k in list(ch.children):
                            li.append(k.extract())
                if ul.find("li") is not None:
                    dl.replace_with(ul)
                continue
            ul = s.new_tag("ul")
            li = None
            for ch in list(dl.children):
                nm = getattr(ch, "name", None)
                if nm == "dt":
                    if li is None or li.get("data-has-dd"):
                        li = s.new_tag("li")
                        ul.append(li)
                    p = s.new_tag("p")
                    if ch.get("id"):
                        p["id"] = ch["id"]
                    for a in ch.select("a.headerlink"):
                        a.decompose()
                    # An empty anchor ahead of the term (DocBook's <a name>)
                    # goes in front of the bold, not inside it, and so does
                    # the padding around the term: "-  **`--x=<y> `**" had
                    # both a second space after the dash and a space inside
                    # the code span.
                    for a in ch.find_all("a"):
                        if not a.get("href") and not a.get_text(strip=True):
                            p.append(a.extract())
                    for code in ch.find_all("code"):
                        if code.find(True) is None and code.string is not None:
                            code.string = code.get_text().strip()
                    # A term the source already set in bold (DocBook's
                    # <b><code>X</code></b>:) must not be bolded twice,
                    # "****`X`**:**"; several bold terms in one <dt>
                    # ("<b>A</b>, <b>B</b>") are left exactly as written.
                    bolds = ch.find_all(["strong", "b"])
                    if len(bolds) == 1:
                        bolds[0].unwrap()
                    kids = [k for k in ch.children
                            if getattr(k, "name", None) or str(k).strip()]
                    while len(kids) == 1 and getattr(kids[0], "name", None) == "span":
                        kids = [k for k in kids[0].children
                                if getattr(k, "name", None) or str(k).strip()]
                    strong = s.new_tag("span" if len(bolds) > 1 else "strong")
                    for k in kids:
                        strong.append(k.extract())
                    if len(bolds) > 1 and type(strong.contents[-1]) is NavigableString \
                            and len(strong.contents) > 1 \
                            and (strong.contents[-2] is bolds[-1] or bolds[-1] in
                                 getattr(strong.contents[-2], "descendants", ())) \
                            and re.fullmatch(r"\s*[:;,.]\s*", str(strong.contents[-1])):
                        # the colon that closes the term list belongs to it
                        bolds[-1].append(strong.contents[-1].extract().strip())
                    if strong.contents and type(strong.contents[0]) is NavigableString:
                        strong.contents[0].replace_with(
                            NavigableString(str(strong.contents[0]).lstrip()))
                    if strong.contents and type(strong.contents[-1]) is NavigableString:
                        strong.contents[-1].replace_with(
                            NavigableString(str(strong.contents[-1]).rstrip()))
                    p.append(strong)
                    li.append(p)
                elif nm == "dd":
                    if li is None:
                        li = s.new_tag("li")
                        ul.append(li)
                    li["data-has-dd"] = "1"
                    for k in list(ch.children):
                        li.append(k.extract())
            for li in ul.find_all("li", recursive=False):
                del li["data-has-dd"]
            if ul.find("li") is not None:
                first = ul.find("p")
                if dl.get("id") and first is not None:
                    first.insert(0, s.new_tag("span", id=dl["id"]))
                # A one-entry definition list that is all an <li> holds
                # ("* KVM_ARM_IRQ_TYPE_CPU:\n    out-of-kernel GIC ...") would
                # be a bullet inside a bullet, "- - **term**"; the item it
                # sits in already is the bullet.
                host = dl.parent
                items = ul.find_all("li", recursive=False)
                if host is not None and host.name == "li" and len(items) == 1 and \
                        not [k for k in host.children if k is not dl and
                             (getattr(k, "name", None) or str(k).strip())]:
                    for k in list(items[0].children):
                        dl.insert_before(k.extract())
                    dl.decompose()
                else:
                    dl.replace_with(ul)

        # docutils marks a list whose every item is one short paragraph
        # class="simple" and its stylesheet removes the paragraph spacing, so
        # the site shows a tight list; the <p> inside each <li> makes pandoc
        # write a loose one, a blank line between every two bullets (101
        # extra gaps on 12 styx pages).
        for li in el.select("ul.simple > li, ol.simple > li"):
            kids = [k for k in li.children
                    if getattr(k, "name", None) or str(k).strip()]
            if kids and getattr(kids[0], "name", None) == "p" and all(
                    getattr(k, "name", None) in ("ul", "ol") for k in kids[1:]):
                # (a label on the paragraph, ".. _yuv-chroma-centered:",
                # must outlive it)
                if kids[0].get("id"):
                    kids[0].insert(0, s.new_tag("span", id=kids[0]["id"]))
                kids[0].unwrap()

        # "Changed in version 3.3: ..." / "Added in ..." / "Deprecated since
        # ...". The label is a <span class="versionmodified">; from raw RST it
        # used to survive as a bare "3.3" in front of the sentence. A quoted
        # paragraph with the label in bold is the site's own box.
        for box in el.select("div.versionadded, div.versionchanged, "
                             "div.deprecated, div.versionremoved, "
                             "div.deprecated-removed"):
            for span in box.select("span.versionmodified"):
                txt = span.get_text()
                strong = s.new_tag("strong")
                strong.string = txt.rstrip()
                span.replace_with(strong)
                if txt != txt.rstrip():
                    strong.insert_after(NavigableString(" "))
            # (in a table cell a quote cannot be written: the note stays a
            # paragraph of the cell)
            box.name = "div" if box.find_parent(["td", "th"]) is not None else "blockquote"
            box.attrs = {"id": box["id"]} if box.get("id") else {}

        # (Admonitions are admonitions(), run on every page: python-markdown
        # and mkdocs-material write the same <div class="admonition note">.)

        # "Example", "Notes", "Methods": a rubric is a heading that is kept
        # out of the table of contents. Printed as a bare word it reads as a
        # stray paragraph; bold says what it is.
        for p in el.select("p.rubric"):
            if p.find("strong") is None and p.get_text(strip=True):
                strong = s.new_tag("strong")
                for k in list(p.children):
                    strong.append(k.extract())
                p.append(strong)

        # sphinx.ext.graphviz and inheritance_diagram put the whole DOT source
        # (or every class in the diagram) in the image's alt text, which is
        # what a text viewer shows: 40 lines of "digraph { start [ label = ...".
        for img in el.select("img.graphviz, img.inheritance, "
                             "div.graphviz img, object.graphviz"):
            if img.name == "img":
                img["alt"] = "Inheritance diagram" if "inheritance" in \
                    (img.get("class") or []) else "Diagram"

    if opt("ftl"):
        # fasterthanli.me. Chrome that the fixed list below does not name: the
        # series pager (top and bottom), the reading-time/tag strip, the
        # sponsor roll, the "this page is N years old" banner, the newsletter
        # nudge and the bottom "random post" block. The <h1> page title stays:
        # it is the article's own title.
        for t in el.select("div.series-nav, div.page-metadata, p.sponsor-list, "
                           "#sponsor-list, div.after-page-metadata-spacer, "
                           "div.disclosure, div.gentle-nudge-island, "
                           "div.bottom-nav, aside, div.byline, p.old-page-note, "
                           "details.inline-toc"):
            t.decompose()
        # Every heading is wrapped in <a class="anchor"> (a self-link); pandoc
        # would write the heading text as a link to a fragment that means
        # nothing offline.
        for a in el.select("a.anchor"):
            a.unwrap()
        # <figure class="code-block" data-lang="rust"> holding the
        # scroll-wrapper renamed above, plus, when the language is named, a
        # <span class="language-tag"> whose only content is a private-use-area
        # icon glyph (U+E6AB and friends) that must not land in the listing.
        # data-lang="raw"/"" means the author declared no language.
        for fig in el.select("figure.code-block"):
            for tag in fig.select("span.language-tag"):
                tag.decompose()
            code = fig.select_one("pre.scroll-wrapper") or fig.select_one("code")
            if code is None:
                continue
            lang = (fig.get("data-lang") or "").strip()
            fig.replace_with(code_block(code.get_text(),
                                        "" if lang == "raw" else lang, s))
        # "Cool bear" asides and the two-character dialogues are article
        # content, not chrome: keep the words and the speaker, drop the avatar.
        # A blockquote is how they read.
        for d in el.select("div.tip, div.dialog"):
            head = d.select_one("div.tip-header, div.dialog-head")
            who = ""
            if head is not None:
                who = " ".join(head.get_text(" ", strip=True).split()) or \
                    (head.get("title") or "")
                head.decompose()
            bq = s.new_tag("blockquote")
            if who:
                p = s.new_tag("p"); st = s.new_tag("strong"); st.string = who
                p.append(st); bq.append(p)
            for c in list(d.children):
                bq.append(c.extract())
            d.replace_with(bq)
        # <picture> -> a plain <img> pandoc can write. The <img> inside points
        # at a .jxl, which almost nothing renders; the same asset is offered as
        # webp and avif in the <source> list, so prefer webp 1x, then avif.
        for pic in el.find_all("picture"):
            src = None
            for want in ("image/webp", "image/avif"):
                for cand in pic.find_all("source"):
                    if cand.get("type") != want or cand.get("media"):
                        continue
                    first = (cand.get("srcset") or "").split(",")[0].strip().split(" ")[0]
                    if first:
                        src = first
                        break
                if src:
                    break
            img = pic.find("img")
            src = src or (img.get("src") if img else None)
            if not src:
                pic.decompose()
                continue
            new = s.new_tag("img", src=src)
            new["alt"] = img.get("alt", "") if img else ""
            pic.replace_with(new)
        for vid in el.find_all("video"):
            src = vid.find("source")
            href = (src.get("src") if src else None) or vid.get("poster")
            p = s.new_tag("p")
            if href:
                em = s.new_tag("em"); em.string = "Video: "
                a = s.new_tag("a", href=href); a.string = href.rsplit("/", 1)[-1]
                p.append(em); p.append(a)
            vid.replace_with(p)
        for w in el.select("div.responsive-table, div.paragraph-like"):
            w.unwrap()
        # None of the diagrams carries an alt, so pandoc writes a bare
        # "![](url)" and the reader gets a line of URL with nothing saying what
        # it shows. The author's own file name does say: data-input-path is the
        # source asset ("assets/elf64-file-header.drawio") and the CDN name is
        # the same word with a content hash after a "~".
        for img in el.find_all("img"):
            if img.get("alt"):
                continue
            name = img.get("data-input-path") or img.get("src") or ""
            name = name.rsplit("/", 1)[-1].split("~")[0]
            name = re.sub(r"\.(drawio|svg|webp|avif|jxl|png|jpe?g|gif)$", "", name)
            if name:
                img["alt"] = name

    if opt("toph1"):
        # A page that is one SECTION of a longer document (an index row that
        # names "quick-start.html#intro", selected with {fragment}) starts at
        # whatever level the section had there, "## 1. Introduction". In the
        # viewer it is a page of its own, so its first heading is the title
        # and the rest keep their distance from it.
        heads = el.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        if heads:
            shift = min(int(h.name[1]) for h in heads) - 1
            for h in heads:
                h.name = "h%d" % (int(h.name[1]) - shift)

    # --- generic content rules
    # (".code-header" is Chirpy's copy-button bar, a <div>. As a bare class
    # it also matched rustdoc's <h4 class="code-header">, which is every
    # method signature on a docs.rs page.)
    cell_icons(el)
    # Items of a CSS flex/grid row are laid out apart by the stylesheet, not
    # by text: picoctf's "<span>Format string leak</span><span>Medium</span>"
    # came out "Format string leakMedium". A space between two adjacent
    # inline children of such a box (and only where none is written).
    for box in el.find_all(class_=True):
        cls = box.get("class") or []
        if not any(c == "flex" or c == "inline-flex" or c == "grid" or c.startswith(("gap-", "justify-", "space-x-"))
                   for c in cls):
            continue
        kids = list(box.children)
        for a, b in zip(kids, kids[1:]):
            if getattr(a, "name", None) in ("span", "a", "strong", "b", "em", "code", "small") and \
                    getattr(b, "name", None) in ("span", "a", "strong", "b", "em", "code", "small") and \
                    a.get_text(strip=True) and b.get_text(strip=True) and \
                    box.find_parent(["pre", "code"]) is None:
                a.insert_after(NavigableString(" "))
    # An emoticon drawn as a picture (WordPress img.wp-smiley, twemoji
    # img.emoji) is the characters of its alt text
    for img in el.select("img.wp-smiley, img.emoji"):
        if (img.get("alt") or "").strip():
            img.replace_with(NavigableString(img["alt"].strip()))
    # pandoc's own HTML writes a figure's alt again as an aria-hidden
    # <figcaption> (gambetta.com, browser.engineering): the caption is the
    # alt text, already on the picture
    for fc in el.select('figure > figcaption[aria-hidden="true"]'):
        img = fc.parent.find("img")
        if img is not None and " ".join((img.get("alt") or "").split()) == " ".join(fc.get_text().split()):
            fc.decompose()
    # A WordPress theme's "divider with title" element is the section
    # heading (azeria-labs: every section opens with one)
    for d in el.select("div.divider-title"):
        if d.get_text(strip=True) and d.find(["p", "div", "ul", "ol", "table", "pre"]) is None:
            d.name = "h3"
            d.attrs = {k: v for k, v in d.attrs.items() if k == "id"}
    # A picture floated beside a paragraph (WordPress img.alignright /
    # alignleft at the start of the <p>): pandoc glued the text to it,
    # "![](x)This allocation ..."; it is a paragraph of its own above
    for img in el.select("p img.alignright, p img.alignleft"):
        top = img
        while top.parent is not None and top.parent.name in ("a", "span", "strong", "em") and \
                not top.parent.get_text(strip=True):
            top = top.parent
        p_ = top.find_parent("p")
        if p_ is None or not p_.get_text(strip=True):
            continue
        first = next((t for t in p_.descendants if (getattr(t, "name", None) == "img") or
                      (getattr(t, "name", None) is None and str(t).strip())), None)
        if first is not img:
            continue
        np_ = s.new_tag("p")
        np_.append(top.extract())
        p_.insert_before(np_)
    # a language badge inside the <pre> before its <code> (mobilehackinglab:
    # <pre data-lang="c"><span class="lang">c</span><code>): the fence label,
    # not the first characters of the listing
    for pre in el.select("pre[data-lang]"):
        for sp in pre.find_all("span", class_="lang", recursive=False):
            if sp.get_text(strip=True).lower() == (pre.get("data-lang") or "").strip().lower():
                sp.decompose()
        code = pre.find("code")
        if code is not None and not code.get("class") and fence_lang(pre["data-lang"].strip()):
            code["class"] = "language-" + fence_lang(pre["data-lang"].strip())
    # A picture standing between blocks, outside any paragraph (Drupal's
    # inline-images between <p>&nbsp;</p> spacers, synacktiv): its own
    # paragraph; pandoc ran two such pictures together on one line
    def _inline_nb(n):
        return n is not None and (getattr(n, "name", None) is None and str(n).strip() or
                                  getattr(n, "name", None) in ("a", "span", "em", "strong", "b",
                                                               "i", "code", "img", "br"))
    for img in el.find_all("img"):
        par = img.parent
        if par is None or par.name not in ("div", "section", "article", "main", "body") and par is not el:
            continue
        prev, nxt = img.previous_sibling, img.next_sibling
        while prev is not None and getattr(prev, "name", None) is None and not str(prev).strip():
            prev = prev.previous_sibling
        while nxt is not None and getattr(nxt, "name", None) is None and not str(nxt).strip():
            nxt = nxt.next_sibling
        if _inline_nb(prev) or _inline_nb(nxt):
            continue
        img.wrap(s.new_tag("p"))
    # a heading holding only a line break (an editor's empty "<h3><br></h3>")
    # printed a bare "### "
    for h in el.find_all(re.compile(r"^h[1-6]$")):
        if not h.get_text(strip=True) and h.find(["img", "svg", "picture"]) is None and \
                not h.get("id") and h.find(id=True) is None:
            h.decompose()
    # an asciinema player embed (<script id="asciicast-ID" src=".../a/ID.js">)
    # is a terminal recording: it leaves a trace (ruling 6)
    for sc in el.select('script[id^="asciicast-"]'):
        m_ = re.search(r"asciinema\.org/a/([\w-]+)", sc.get("src") or "")
        if not m_:
            continue
        p_ = s.new_tag("p"); em = s.new_tag("em"); em.string = "Video:"
        a = s.new_tag("a", href="https://asciinema.org/a/" + m_.group(1)); a.string = "asciicast"
        p_.append(em); p_.append(NavigableString(" ")); p_.append(a)
        sc.replace_with(p_)
    # pre-level callout markers drawn by CSS counters (hpbn.co / O'Reilly
    # HTMLBook: an empty <a class="counter"> after a code line, numbered by
    # the stylesheet, and the explanation list under the listing)
    for pre in el.find_all("pre"):
        cs = [a for a in pre.find_all("a", class_="counter") if not a.get_text(strip=True)]
        for n_, a in enumerate(cs, 1):
            a.replace_with(NavigableString("(%d)" % n_))
    # <template> content is inert: the browser never shows it (GitHub's
    # hidden-Unicode warning inside every gist embed)
    for t in el.find_all("template"):
        t.decompose()
    # A GitHub gist embed is a table of line-number cells and line cells
    # (table.js-file-line-container); it was printed as a two-column table
    # with an empty gutter. It is one listing in the file's language
    # (".type-python" on the blob wrapper, else the file name's extension).
    for tab in el.select("table.js-file-line-container, table.highlight:has(td.blob-code)"):
        lines = []
        for tr in tab.find_all("tr"):
            c = tr.find("td", class_="blob-code")
            if c is None:
                continue
            # (an empty line's cell holds a lone newline)
            lines.append(c.get_text().strip("\r\n"))
        if not lines:
            continue
        wrap = tab.find_parent(class_=re.compile(r"^type-"))
        lang = ""
        if wrap is not None:
            lang = next((c_[5:] for c_ in wrap.get("class") or [] if c_.startswith("type-")), "")
        if not fence_lang(lang):
            ext = (tab.get("data-tagsearch-path") or "").rsplit(".", 1)
            lang = {"py": "python", "rs": "rust", "js": "javascript", "sh": "bash",
                    "h": "c", "hpp": "cpp", "cc": "cpp", "s": "asm"}.get(
                        ext[-1].lower(), ext[-1].lower()) if len(ext) == 2 else ""
        pre = s.new_tag("pre"); code = s.new_tag("code")
        if fence_lang(lang):
            code["class"] = "language-" + fence_lang(lang)
        code.string = "\n".join(lines) + "\n"
        pre.append(code)
        tab.replace_with(pre)
    # A <small> label glued to the element after it ("<small>Guide</small>
    # <a>What is a sandbox?</a>": a stylesheet sets them apart) gets a space.
    for sm in el.find_all("small"):
        nx = sm.next_sibling
        if getattr(nx, "name", None) in ("a", "span", "strong", "b", "em", "code") and \
                sm.get_text(strip=True) and nx.get_text(strip=True) and \
                sm.find_parent(["pre", "code"]) is None:
            sm.insert_after(NavigableString(" "))
    # A step number drawn by the page inside each item of an <ol> (docker's
    # span.hero-journey__node "1", "2", ...) repeats the list's own numbers.
    for ol in el.find_all("ol"):
        lis = ol.find_all("li", recursive=False)
        if len(lis) < 2:
            continue
        firsts = []
        for li in lis:
            f = next((k for k in li.children if getattr(k, "name", None) or str(k).strip()), None)
            firsts.append(f if getattr(f, "name", None) in ("span", "div", "b", "strong") else None)
        try:
            start = int(ol.get("start", 1))
        except (TypeError, ValueError):
            start = 1
        if all(f is not None and f.find(True) is None and
               f.get_text(strip=True).rstrip(".") == str(start + k) for k, f in enumerate(firsts)):
            for f in firsts:
                f.decompose()
    # An item that holds nothing but another list of the same kind (the
    # WordPress editor's indent button: azeria-labs' "<ol><li><ol><li>If the
    # size ...") is no item: pandoc printed "1.  1.  If the size", and
    # "2.  1.  2." deeper down. Its items take its place.
    # (two passes: a resumed "<ol start>" finds the list it continues only
    # once the wrappers around it are gone)
    for _pass in range(2):
        for li in reversed(el.find_all("li")):
            if li.parent is None or li.decomposed or li.parent.name not in ("ol", "ul"):
                continue
            kids = [k for k in li.children if getattr(k, "name", None) or str(k).strip()]
            if len(kids) == 1 and getattr(kids[0], "name", None) == li.parent.name and \
                    not li.get("id") and not kids[0].get("id"):
                st = kids[0].get("start")
                if st and st.isdigit():
                    # "<ol start=2>" resumes the sub-list the item before ended
                    # with (the editor's way to continue a numbered sub-list)
                    prev = li.find_previous_sibling("li")
                    last = None
                    while prev is not None:
                        subs = prev.find_all(kids[0].name, recursive=False)
                        if not subs:
                            break
                        last = subs[-1]
                        if len(last.find_all("li", recursive=False)) == int(st) - 1:
                            break
                        tail = last.find_all("li", recursive=False)
                        prev = tail[-1] if tail else None
                        last = None
                    if last is not None:
                        for sub in list(kids[0].children):
                            last.append(sub.extract())
                        li.decompose()
                    continue
                for sub in list(kids[0].children):
                    li.insert_before(sub.extract())
                li.decompose()
    # an item whose only content is one <div> of inline text: pandoc reads
    # the div as a block and makes the whole list loose (ruling 4)
    for li in el.find_all("li"):
        kids = [k for k in li.children if getattr(k, "name", None) or str(k).strip()]
        if len(kids) == 1 and getattr(kids[0], "name", None) == "div" and \
                set(kids[0].attrs) <= {"dir", "style"} and "font" not in kids[0].get("style", "") \
                and kids[0].find(_EDGE_BLOCKS | {"li", "br", "h1", "h2", "h3", "h4", "h5", "h6"}) is None:
            kids[0].unwrap()
    # Lazy-loaded pictures (Gatsby, WordPress lazy plugins): the real file is
    # in data-src while src holds a data: placeholder, and the theme adds
    # decorative placeholders of its own (a blurred base64 preview and an
    # empty sizing <svg>, both aria-hidden / role=presentation). pandoc wrote
    # each as kilobytes of base64; the picture itself was lost.
    for img in el.find_all("img"):
        # a site script that wraps every function name in <function id=..>
        # also rewrote the alt attributes (learnopengl): the alt is text
        alt = img.get("alt") or ""
        if re.search(r"</?[A-Za-z][^<>]*>", alt):
            img["alt"] = " ".join(re.sub(r"</?[A-Za-z][^<>]*>", "", alt).split())
        src = img.get("src") or ""
        if src and not src.startswith("data:"):
            continue
        real = img.get("data-src") or img.get("data-lazy-src") or img.get("data-original")
        if not real and not src and img.parent is not None and img.parent.name == "picture":
            # Gatsby's <picture><source data-srcset="u 182w, u 728w, ..."><img>
            # with no src at all: the candidate drawn at the wrapper's width
            cands = []
            for so in img.parent.find_all("source"):
                # (a URL may hold commas: "resize=width:728,height:486,fit:clip")
                for u, w in re.findall(r"(\S+)\s+(\d+)w(?:,|$)",
                                       so.get("srcset") or so.get("data-srcset") or ""):
                    u = u.lstrip(",")
                    if not u.startswith("data:"):
                        cands.append((int(w), u))
            if cands:
                want = None
                for anc in img.parents:
                    m = re.search(r"max-width:\s*(\d+)px", anc.get("style") or "") if anc.name else None
                    if not m:
                        for d in (anc.find_all("div", style=True) if anc.name else []):
                            m = re.search(r"max-width:\s*(\d+)px", d["style"])
                            if m:
                                break
                    if m:
                        want = int(m.group(1)); break
                    if anc.name in ("figure", "article", "body") or anc is el:
                        break
                hit = [u for w, u in cands if w == want]
                real = hit[0] if hit else max(cands)[1]
        if real and not real.startswith("data:"):
            img["src"] = real
        elif src.startswith("data:") and (
                img.get("aria-hidden") == "true" or img.get("role") == "presentation"
                or re.match(r"data:image/svg\+xml[^,]*,(?:%3C|<)svg[^>]*?(?:%3E|>)\s*(?:%3C|<)/svg", src)):
            img.decompose()
    # An inline <svg> is an icon (an external-link arrow, a copy glyph, an
    # anchor chain) and pandoc writes it as an image whose source is the whole
    # drawing in base64: "![](data:image/svg+xml;base64,PHN2Zy...)", several
    # hundred characters of noise in the middle of a sentence - 76 on 31
    # studyplan pro-cpp pages, 243 on 49 dsa pages, 23 on a Substack post. The
    # old per-set build scripts each removed them with sed afterwards; nothing
    # of an svg can be shown in a text buffer, so it goes here. A <button> is
    # a control ("Copy", "Show more", a tab) with nothing to press offline.
    # (A <button> that wraps a link is a tooltip trigger around real text -
    # studyplan's inline lesson links - and is unwrapped, not dropped.)
    for t in el.select("button:has(a[href])"):
        t.unwrap()
    # A Graphviz diagram drawn inline (<svg><g class="graph"><title>Life
    # Events</title>... <text>tp_new</text>): the svg goes, its words stay -
    # the diagram's name in italics and its labels in drawing order, so a
    # reader (and a search) knows a figure stood here and what it named.
    # A drawing (not an icon) leaves a trace (ruling 6): a Graphviz diagram
    # (<g class="graph"><title>Name</title>) as "*[diagram: Name]*", another
    # large inline <svg> (codeplea's 300px triangle figures) as
    # "*[diagram]*". Its text labels are not kept: out of the drawing they
    # are a word list in no reading order (fuzzingbook class diagrams).
    def _px(v):
        m_ = re.match(r"\s*([\d.]+)\s*(px)?\s*$", v or "")
        return float(m_.group(1)) if m_ else 0.0
    for svg in el.select("svg"):
        if svg.find_parent(["a", "button", "svg"]) is not None or svg.get("aria-hidden") == "true":
            continue
        g = svg.find("g", class_="graph")
        if g is None and max(_px(svg.get("width")), _px(svg.get("height"))) < 100:
            continue
        name = g.find("title") if g is not None else None
        label = " ".join(name.get_text().split()) if name is not None else ""
        p_ = s.new_tag("p")
        em = s.new_tag("em")
        em.string = "[diagram: %s]" % label if label else "[diagram]"
        p_.append(em)
        svg.replace_with(p_)
    embeds(el, s, base)
    for t in el.select("script, style, ins, iframe, nav, svg, button, dialog, small.shcb-language, .code-block-buttons, .prevnext, .share-buttons, .page__share, .pagination, div.code-header, .breadcrumbs, .paginav, .post-tags, .entry-footer, .post-footer"):
        t.decompose()
    # The reader-comment thread of a blog (WordPress div#comments, Jekyll
    # .comments). Not the SECTION of an article that is called "Comments":
    # studyplan.dev wraps every <h2> in <div id="<slug>">, so the C++ lesson
    # on comments lost its "Comments" heading to the bare #comments selector,
    # and a markdown heading "## Comments" is <h2 id="comments"> everywhere.
    # A thread is never a heading or a wrapper holding only a heading.
    # pandoc's HTML reader, handed a fragment that CONTAINS a <main>, keeps
    # the <main> and discards everything around it: <div><h1>T</h1><main>
    # body</main></div> is written as "body" alone. It cost LWN's
    # div.middlecolumn its title and byline. The selector has already chosen
    # the article, so a <main> inside it is only a wrapper.
    for t in el.find_all("main"):
        t.name = "div"
    # Nor a whole <section id="comments"> of prose (the Python reference's
    # "Comments" section under Lexical analysis, in every version). So the
    # element goes only when it IS a thread: it holds a comment form, a
    # comment list, a Disqus/giscus/utterances mount, or no text at all.
    for t in el.select("#comments, .comments"):
        kids = [k for k in t.children if getattr(k, "name", None)]
        if re.fullmatch(r"h[1-6]", t.name) or (
                len(kids) == 1 and re.fullmatch(r"h[1-6]", kids[0].name)):
            continue
        if t.get_text(strip=True) and not t.select_one(
                "form, textarea, .comment, .comment-list, .commentlist, .comment-body, "
                "[id^=comment-], #disqus_thread, .giscus, .utterances, #respond, "
                "script[src*=disqus], script[src*=giscus], script[src*=utteranc]"):
            continue
        t.decompose()
    # hevea (the diy.inria.fr manuals) prints a Previous/Up/Next bar of linked
    # images at the top and bottom of every page. The images are not carried
    # into the frozen cache, so the bar is only dead links; the rule that
    # separates it from the article goes with it.
    nav = el.select('a:has(> img[src*="_motif.svg"])')
    if nav:
        for a in nav:
            a.decompose()
        kids = [c for c in el.children if getattr(c, "name", None)]
        for edge in kids[:1] + kids[-1:]:
            if edge.name == "hr":
                edge.decompose()
    # Jekyll/Rouge highlight blocks put line numbers in a gutter (pre.lineno)
    # that pandoc turns into a bogus ```lineno block of bare numbers. Rebuild
    # each as a clean <pre><code class="language-X"> with only the code column.
    # The language is on the container for Rouge, but Hugo and Jekyll's own
    # kramdown put it on the inner <code class="language-c"> and leave the
    # <figure> classed only "highlight": reading the container alone dropped
    # EVERY label on the two Hugo sites in the slub book (chapter 3 lost all 8,
    # chapter 12 all 21), so fall back to the inner element.
    for cont in el.select("div.highlighter-rouge, figure.highlight"):
        lang = next((c for c in (cont.get("class") or []) if c.startswith("language-")), "")
        if not lang and cont.name == "figure":
            # Hexo: <figure class="highlight plaintext|c|bash">
            lang = next(("language-" + c for c in (cont.get("class") or [])
                         if c != "highlight" and fence_lang(c)), "")
        codeel = cont.select_one("td.rouge-code") or cont.select_one("pre")
        if not codeel:
            continue
        if not lang:
            inner = cont.find("code")
            if inner is not None:
                lang = next((c for c in (inner.get("class") or [])
                             if c.lower().startswith("language-")), "") or \
                    (("language-" + inner["data-lang"]) if inner.get("data-lang") else "")
                lang = lang.lower()
        pre = s.new_tag("pre")
        code = s.new_tag("code")
        if lang:
            code["class"] = lang
        code.string = codeel.get_text()
        pre.append(code)
        cont.replace_with(pre)
    # An attribute-less <pre> becomes an INDENTED block in pandoc's gfm output,
    # not a fenced one, so the reader gets no language label and no syntax
    # highlighting (marabos.nl/atomics marks every listing this way). Give each
    # bare <pre> a language class, guessed from its own text, so it fences.
    # Only on request: the vote below reads "let " and "->" as Rust, which are
    # just as common in C++ and in MSVC build output, so on a C++ site it would
    # label compiler output and a lambda skeleton "rust".
    _RUST = ("fn ", "let ", "impl ", "pub fn", "use std", "->", "unsafe", "&self", "static ", "match ")
    _ASM = ("mov ", "ldr ", "str ", "ldxr", "stxr", "dmb ", "lock ", "cmpxchg", "xchg", "%rax", "x0,")
    if "guesslang" in opts:
        for pre in el.find_all("pre"):
            if pre.find("code") is not None or pre.get("class"):
                continue  # already labelled, or pandoc can read the label itself
            body = pre.get_text()
            low = body.lower()
            asm = sum(k in low for k in _ASM)
            rust = sum(k in body for k in _RUST)
            lang = "asm" if asm > rust else ("rust" if rust else None)
            if lang:
                code = s.new_tag("code")
                code["class"] = "language-" + lang
                code.string = body
                pre.clear()
                pre.append(code)

    normalise_verbatim(el, s)
    if opt("anc"):
        anchors_in_pre(el)
    mathjax(el, s, s.find("script", src=re.compile("mathjax|katex", re.I)) is not None
            or s.find("script", string=re.compile("MathJax|renderMathInElement")) is not None
            or s.find("script", onload=re.compile("renderMathInElement")) is not None)
    drop_icon_fonts(el)
    drop_toc(el)
    unlink_self_images(el)
    drop_empty_quotes(el)
    qandaset(el, s)
    docutils_notes(el, s)
    sidenotes(el, s)
    footnotes(el, s)
    trim_pre(el)
    mermaid(el, s)
    admonitions(el, s)
    pre_languages(el)
    fence_bare_pre(el, s)
    videos(el, s)
    drop_permalinks(el)
    unlink_headings(el, s)
    flatten_nested_links(el)
    drop_empty_links(el)
    kbd_code(el)
    tidy_inline(el, s)
    drop_blank_paragraphs(el)
    para_breaks(el)
    drop_edge_rules(el)
    trim_block_starts(el)
    drop_edge_breaks(el)
    lift_stray_list_children(el)
    drop_link_titles(el)
    drop_note_roles(el)
    if opt("anc"):
        mark_anchors(el)
    if opt("mdlinks"):
        # mdlinks: a GitHub-Pages/Jekyll site whose posts link the markdown
        # SOURCE of a sibling page ("exec.md#translation" on qemu_blog):
        # the .md is not served, the rendered .html is. Opt-in per recipe,
        # because only the recipe knows the site works this way.
        for a in el.find_all("a", href=True):
            h_ = a["href"]
            if re.match(r"^(?![a-z][a-z0-9+.-]*:|/|#)[^?#]*\.md(#.*)?$", h_, re.I):
                a["href"] = re.sub(r"\.md(?=#|$)", ".html", h_, count=1, flags=re.I)
    if base:
        # <base href> is what a browser resolves against, not the address
        # bar: collabora.com serves every post with <base href="/">, so each
        # relative link and image on the four syzkaller chapters resolved
        # against the post's own directory and was dead.
        b = s.find("base", href=True)
        absolutise(el, urljoin(base, b["href"]) if b is not None else base)
    symbol_font(el)
    literal_backticks(el, s)
    protect_backslashes(el)
    flatten_tables(el, s)
    keep_trailing_blanks(el)
    sys.stdout.write(str(el))
elif mode == "mediawiki":
    # A rendered MediaWiki page (used for the offline OSDev wiki dump). The
    # article body is div.mw-parser-output, which sits inside #mw-content-text
    # and holds no site chrome except the table of contents; the category
    # links, "printfooter" and the site nav are all outside it. Pass a selector
    # as arg to override, and the site root as base to absolutise wiki links.
    el = s.select_one(arg or ".mw-parser-output") or s.select_one("#mw-content-text")
    if not el:
        sys.exit(1)
    for t in el.select("script, style, .toc, #toc, .toctitle, .mw-editsection, .mw-jump-link, .printfooter, .noprint, .navbox, #catlinks, .mw-empty-elt, .metadata"):
        t.decompose()
    # drop=<css>|<css>: the same per-site chrome list as content mode
    # (bashguide's navigation template sits inside .mw-parser-output)
    _drop = opt("drop")
    if isinstance(_drop, str):
        for css in _drop.split("|"):
            if css.strip():
                for t in el.select(css.strip()):
                    t.decompose()
    if opt("wiki"):
        # Wikipedia and other public MediaWiki wikis (not the OSDev dump) hang a
        # ring of furniture around the prose that the OSDev pages do not carry:
        # infoboxes and sidebars, the "not to be confused with" hatnotes, the
        # maintenance amboxes, the vertical navboxes and the short-description /
        # thumbnail-caption chrome. Drop those; the body prose and the reference
        # list are the article and stay. Opt-in so the OSDev rebuild, whose
        # markup has none of these, is untouched.
        for t in el.select(".infobox, .sidebar, .hatnote, .ambox, .vertical-navbox, "
                           ".navigation-not-searchable, .mbox-small, .side-box, "
                           ".shortdescription"):
            t.decompose()
    # OSDev renders its maintenance templates (Stub, In Progress, Disputed,
    # BadPractice, Beginner, Tutorial, Tone, ...) as a message box carrying no
    # class at all, only the inline style below, so none of the class-based
    # removals above sees them; flatten_tables then prints each as a one-row
    # table with an empty second column, usually the first thing on the page.
    # Only a box that talks about the page itself goes: an editor who borrows
    # the same styling for a note to the reader (the BIOS warning on Parallel
    # port) is writing article content, not a maintenance banner.
    _AMBOX = re.compile(r"this (page|article|tutorial)\b|the factual accuracy\b")
    for box in el.select('table[style*="#cfcfbf"][style*="#f0f0ff"], '
                         'center[style*="#cfcfbf"][style*="#f0f0ff"]'):
        if box.decomposed:
            continue
        if _AMBOX.match(" ".join(box.get_text(" ", strip=True).split()).lower()):
            box.decompose()
        elif box.name == "table" and len(box.find_all(["td", "th"])) == 1:
            # the same box holding a note to the reader ("WAIT! Have you
            # read Getting Started ...") is a boxed note: a quote
            bq = s.new_tag("blockquote")
            for k in list(box.find(["td", "th"]).children):
                bq.append(k.extract())
            box.replace_with(bq)
    # A floating sidebar of links under a coloured title (OSDev's "Kernel
    # Designs" navigation template, float:right, every cell a list of wiki
    # links) is navigation, not article.
    for tab in el.find_all("table", style=re.compile(r"float:\s*(right|left)")):
        if tab.decomposed:
            continue
        tds = tab.find_all("td")
        txt = " ".join(" ".join(td.get_text(" ", strip=True).split()) for td in tds)
        links = " ".join(" ".join(a.get_text(" ", strip=True).split()) for td in tds for a in td.find_all("a"))
        if len(tab.find_all("a")) >= 4 and tds and txt and \
                len(re.sub(r"\W", "", txt)) == len(re.sub(r"\W", "", links)):
            tab.decompose()
    # SyntaxHighlight blocks are <div class="mw-highlight mw-highlight-lang-c">
    # wrapping a <pre> of pygments <span>s. The language lives on the div, so
    # rebuild each as <pre><code class="language-c"> to keep it in the fence.
    for cont in el.select("div.mw-highlight"):
        lang = next((c[len("mw-highlight-lang-"):] for c in (cont.get("class") or []) if c.startswith("mw-highlight-lang-")), "")
        pre_in = cont.select_one("pre")
        if not pre_in:
            continue
        pre = s.new_tag("pre")
        code = s.new_tag("code")
        if lang:
            code["class"] = "language-" + lang
        else:
            # <syntaxhighlight> with no lang= at all. pandoc indents a code
            # element with no attribute instead of fencing it, and an attribute
            # it cannot write in gfm (this one) leaves the fence unlabelled,
            # which is what an unlabelled listing wants.
            code["data-code"] = "1"
        code.string = pre_in.get_text()
        pre.append(code)
        cont.replace_with(pre)
    normalise_verbatim(el, s)
    # The remaining bare <pre> blocks are mostly not source (memory maps, port
    # tables, directory trees, config files), so label them "text" rather than
    # guess a language: an attribute-less <pre> would otherwise come out as a
    # pandoc indented block instead of a fence.
    for pre in el.find_all("pre"):
        if pre.find("code") is not None or pre.get("class"):
            continue
        code = s.new_tag("code")
        code["class"] = "language-text"
        code.string = pre.get_text()
        pre.clear()
        pre.append(code)
    # Images are not carried into the frozen cache, so drop them and let the
    # caption (div.thumbcaption) carry the figure. An <a class="image"> left
    # behind would otherwise become an empty markdown link.
    # With the "img" opt they are kept (a wiki page whose one figure is the
    # point, the Typeclassopedia's class diagram), as the image alone, not
    # as a link to its File: description page.
    if opt("img"):
        for a in el.select("a.image, a.mw-file-description"):
            a.unwrap()
        for img in el.find_all("img"):
            for attr in ("srcset", "width", "height", "decoding", "class"):
                if img.get(attr) is not None:
                    del img[attr]
            if base and img.get("src"):
                img["src"] = urljoin(base, img["src"])
    else:
        for img in el.find_all("img"):
            img.decompose()
    for a in el.select("a.image"):
        a.unwrap()
    # A wikilink whose target does not exist is rendered as a "red link" to the
    # editor rather than to an article: index.php?title=X&action=edit&redlink=1.
    # Offline it is a dead end twice over, because the article was never
    # written and every osdev host answers an automated client with 403, so
    # keep the words the author wrote and drop the link around them. Matching
    # on the query rather than on class="new" also catches the handful the skin
    # styles differently, and an ordinary article link never carries it.
    for a in el.select('a[href*="redlink=1"]'):
        a.unwrap()
    # Wiki links are relative to the site root in the dump ("X86_Paging",
    # "./Category:X"), so absolutise them against base to keep them clickable.
    if base:
        for a in el.find_all("a", href=True):
            h = a["href"]
            if "://" in h or h.startswith(("#", "mailto:")):
                continue
            # urljoin, not string concatenation: the base may be the page's
            # own URL (wiki.haskell.org/Typeclassopedia), and "/index.php?
            # title=X" glued onto that gave 24 dead links on one page. The
            # OSDev dump's "X86_Paging" and "./Category:X" resolve against
            # its site root the same as before.
            # A relative title may hold a colon ("Category:X"), which
            # urljoin would read as a URL scheme, so anchor it with "./".
            if not h.startswith(("/", ".", "?")):
                h = "./" + h
            a["href"] = urljoin(base, h)
    # References are GFM footnotes (ruling 1: MediaWiki numbers its notes):
    # the "^" / "a b" back-links in front of each note go, and so does the
    # hidden CS1 maintenance text (display:none on the site).
    for t in el.select(".mw-cite-backlink, .cs1-maint, span.cs1-hidden-error, .reference-accessdate:empty"):
        t.decompose()
    # a CS1 citation is a <cite> around the whole reference, not a title:
    # as emphasis it wrapped the note and broke the italics inside it
    for c in el.select("cite.citation"):
        c.unwrap()
    # the heading keeps the space that stood before the removed [edit] link
    for h in el.find_all(re.compile(r"^h[1-6]$")):
        last = h.find_all(string=True)
        if last and type(last[-1]) is NavigableString:
            last[-1].replace_with(NavigableString(str(last[-1]).rstrip()))
    # {{sfrac}}: numerator over denominator, drawn by CSS; as text "a/b",
    # a side in parentheses when it is more than one term
    for fr in el.select("span.sfrac"):
        num, den = fr.select_one("span.num"), fr.select_one("span.den")
        if num is None or den is None:
            continue
        def side(x):
            t = " ".join(x.get_text().replace("\u2060", "").split())
            return "(" + t + ")" if re.search(r"[\s+\-*/]", t) else t
        whole = fr.find_previous_sibling() if False else None
        fr.replace_with(NavigableString(side(num) + "/" + side(den)))
    # a reference whose note is not in the extract is a dead "[2]" link
    _ids = {t["id"] for t in el.find_all(id=True)}
    for sup in el.select("sup.reference"):
        a = sup.find("a", href=True)
        if a is None or not a["href"].startswith("#") or a["href"][1:] not in _ids:
            sup.decompose()
    # a one-row box whose other cells are empty (the sister-project
    # "Wikipedia has related information" box, its icon dropped) is layout
    for tab in el.find_all("table"):
        trs = tab.find_all("tr")
        if len(trs) == 1 and tab.find("table") is None:
            full = [c for c in trs[0].find_all(["td", "th"]) if c.get_text(strip=True)]
            if len(full) == 1:
                div = s.new_tag("div")
                for k in list(full[0].children):
                    div.append(k.extract())
                tab.replace_with(div)
    # no-break spaces typed to space out a table cell ("31&nbsp;&nbsp;&nbsp;24"
    # in the OSDev bit-layout tables) are layout: one space in a pipe cell
    for c in el.find_all(["td", "th"]):
        for t in c.find_all(string=True):
            if type(t) is NavigableString and "\u00a0" in t and t.find_parent(["pre", "code"]) is None:
                t.replace_with(NavigableString(re.sub(r"[ \u00a0]*\u00a0[ \u00a0]+|[ \u00a0]+\u00a0[ \u00a0]*", " ", str(t))))
    # ";Notes" with no definition after it is MediaWiki's bold pseudo-heading
    # (a <dl> of one bare <dt>); as a list it lost the bold the page shows.
    for dl in el.find_all("dl"):
        kids = [k for k in dl.children if getattr(k, "name", None)]
        if kids and all(k.name == "dt" for k in kids) and not any(
                str(t).strip() for t in dl.find_all(string=True, recursive=False)):
            for dt in kids:
                p = s.new_tag("p"); b = s.new_tag("strong")
                for k in list(dt.children):
                    b.append(k.extract())
                p.append(b)
                dl.insert_before(p)
            dl.decompose()
    # a definition term is bold on every MediaWiki skin (";term : text")
    for dt in el.find_all("dt"):
        if dt.decomposed or not dt.get_text(strip=True):
            continue
        kids = [k for k in dt.children if getattr(k, "name", None) or str(k).strip()]
        if len(kids) == 1 and getattr(kids[0], "name", None) in ("b", "strong"):
            continue
        b = s.new_tag("strong")
        for k in list(dt.children):
            b.append(k.extract())
        dt.append(b)
    footnotes(el, s)
    drop_permalinks(el)
    drop_empty_links(el)
    drop_link_titles(el)
    kbd_code(el)
    tidy_inline(el, s)
    # U+00A0 inside inline code: MediaWiki writes "f&#160;()" to stop a
    # literal wrapping (187 on the Typeclassopedia), a space the reader
    # cannot type into a search; the clean pass does the same for fences.
    # Only here: content-mode pages that put one in a literal mean it.
    for code in el.find_all(["code", "tt", "kbd", "samp"]):
        for t in code.find_all(string=True):
            if type(t) is NavigableString and "\u00a0" in t:
                t.replace_with(NavigableString(str(t).replace("\u00a0", " ")))
    drop_blank_paragraphs(el)
    para_breaks(el)
    drop_edge_rules(el)
    trim_block_starts(el)
    drop_edge_breaks(el)
    lift_stray_list_children(el)
    protect_backslashes(el)
    flatten_tables(el, s)
    sys.stdout.write(str(el))
