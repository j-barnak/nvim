"""Site-generator prefilters: mdbook, mkdocs, docusaurus, gitbooksite, gitbook2,
asciidoctor, antsibull, jekyllnote, man7, dioxus, quarto (Resources/tools/
<opt>_prefilter.py, helpers in prefilter_common.py).

    python3 -m unittest discover -s Resources/tools/tests -p 'test_prefilters_site*.py' -v

Three groups:

  PrefilterSite   real pages in fixtures/prefilters_site/<case>.{html,json,md}
                  (golden, universal, no word of the article lost). The json
                  may carry "chrome" (selectors whose text the converter must
                  drop) and "allow" (words that may be absent, justified in
                  "notes"), as in test_generators.py.
  Shapes          one small hand-written fragment per markup shape that no
                  real-page fixture exercises; the expected markdown is the
                  spec (rulings 3, 5, 7, 12, 14 of the fix brief).
  Contract        every prefilter keeps the element the recipe's selector
                  matches and passes through a page that has none of its
                  generator's markup without losing text.

The generator fixtures for these opts that live in other areas
(fixtures/generators/{mdbook,mkdocs,docusaurus,gitbook,asciidoctor,man7,
jekyll,furo_ansible}_*, and the set fixtures of binja, dioxus-guide,
decompilation-wiki, frida-docs, kernel-internals, perf-wiki, qiling-docs,
rizin-book, serde-guide, styx-docs) are run by their own test modules.
"""
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402

AREA = "prefilters_site"
ALLOW = {"Note", "Tip", "Hint", "Important", "Warning", "Attention", "Caution",
         "Danger", "Error", "Info"}
URL = "https://example.org/docs/page/"

_memo = {}


def run(case):
    if case not in _memo:
        _memo[case] = util.run_case(AREA, case)
    return _memo[case]


def article(html, meta):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for one in meta.get("selector", "").split(" || "):
        el = soup.select_one(one)
        if el is not None:
            return el
    return None


class PrefilterSite(util.GoldenCase):
    AREA = AREA


PrefilterSite.generate()


def _add_words(case):
    def words(self):
        meta, md, _g, _a, _b = run(case)
        _m, html, _g2, _anc = util.load(AREA, case)
        el = article(html, meta)
        self.assertIsNotNone(el, "selector matches nothing")
        for sel in meta.get("chrome", []):
            for t in el.select(sel):
                t.decompose()
        # listings are compared byte for byte by test_pre_ (a highlighter
        # splits "1u32" into two "words"); the prose is compared here
        for t in el.find_all("pre"):
            t.decompose()
        prose = "\n".join(l for _n, l in util.prose_lines(md))
        lost = util.missing_words(str(el), prose,
                                  allow=ALLOW | set(meta.get("allow", [])))
        self.assertEqual([], lost[:40], "%d words lost" % len(lost))

    def pres(self):
        """Every <pre> of the article is a fence, byte for byte (trailing
        blanks per line aside), and keeps a declared language."""
        import test_generators_properties as props
        meta, md, _g, _a, _b = run(case)
        _m, html, _g2, _anc = util.load(AREA, case)
        el = article(html, meta)
        for sel in meta.get("chrome", []):
            for t in el.select(sel):
                t.decompose()
        blocks, unclosed = props.fenced_blocks(md)
        self.assertEqual([], unclosed)
        have = {}
        for _n, info, text in blocks:
            have.setdefault(props.norm_code(text), []).append(info)
        bad = []
        for pre in el.find_all("pre"):
            if pre.find_parent("pre") is not None:
                continue
            for br in pre.find_all("br"):    # prism: one <br> per line
                br.replace_with("\n")
            text = props.norm_code(pre.get_text())
            if text and text not in have:
                bad.append(text[:80])
        self.assertEqual([], bad)
    safe = re.sub(r"\W", "_", case)
    setattr(PrefilterSite, "test_words_" + safe, words)
    setattr(PrefilterSite, "test_pre_" + safe, pres)


for _case in util.cases(AREA):
    _add_words(_case)


def conv(html, selector, copts):
    md, _ = util.convert(html, selector=selector, url=URL, copts=copts)
    return md


def _cf(addr, key=0x42):
    """Cloudflare's data-cfemail: the key byte, then each byte XORed with it."""
    return "%02x" % key + "".join("%02x" % (ord(c) ^ key) for c in addr)


# (name, selector, copts, html, expected markdown)
SHAPES = [
    # mdbook-spec's div.alert box, the doctest scaffolding mdBook hides
    # (span.boring), the pre-0.4.4x footnote definition with its printed label
    ("mdbook_alert_boring_oldnote", "main", "mdbook,abs",
     '<main><div class="alert alert-warning"><blockquote><p class="alert-title">'
     'Warning</p><p>Do not.</p><p>Really.</p></blockquote></div>'
     '<pre><code class="language-rust"><span class="boring">fn main() {\n</span>'
     'let x = 1;\n<span class="boring">}\n</span></code></pre>'
     '<p>See<sup class="footnote-reference"><a href="#fn1">1</a></sup>.</p>'
     '<div class="footnote-definition" id="fn1"><sup class="footnote-definition-'
     'label">1</sup><p>Note text.</p></div></main>',
     "> [!WARNING]\n> Do not.\n>\n> Really.\n\n``` rust\nlet x = 1;\n```\n\n"
     "See[^1].\n\n[^1]: Note text.\n"),
    # Docusaurus: tabs (a bold label over each panel, the hidden one shown),
    # a titled prism listing written one span per line, the v2 admonition
    ("docusaurus_tabs_title_v2admonition", "div.theme-doc-markdown",
     "docusaurus,abs",
     '<article><div class="theme-doc-markdown markdown"><h2 class="anchor" id="x">'
     'Install<a class="hash-link" href="#x">&#8203;</a></h2><div class="tabs-'
     'container"><ul role="tablist" class="tabs"><li role="tab">npm</li><li '
     'role="tab">Yarn</li></ul><div class="margin-top--md"><div role="tabpanel">'
     '<div class="language-bash codeBlockContainer_x theme-code-block"><div '
     'class="codeBlockTitle_x">install.sh</div><div class="codeBlockContent">'
     '<pre class="prism-code language-bash"><code><span class="token-line"><span '
     'class="token plain">npm i x</span><br></span><span class="token-line"><span'
     ' class="token plain">  ok</span><br></span></code></pre><div class="button'
     'Group_x"><button>Copy</button></div></div></div></div><div role="tabpanel"'
     ' hidden>Run yarn.</div></div></div><div class="admonition admonition-tip '
     'alert alert--success"><div class="admonition-heading"><h5><span class='
     '"admonition-icon"><svg></svg></span>pro tip</h5></div><div class='
     '"admonition-content"><p>Use it.</p></div></div></div></article>',
     "## Install\n\n**npm**\n\n**install.sh**\n\n``` bash\nnpm i x\n  ok\n```\n\n"
     "**Yarn**\n\nRun yarn.\n\n> [!TIP] pro tip\n> Use it.\n"),
    # modern GitBook: a listing streamed after the shell (template B:n ->
    # div S:n), the header button bar, a hint, task items, the footer
    ("gitbooksite_streamed_hint_tasks", "main", "gitbooksite,abs",
     '<body><main><header><div><button>Copy</button><button>On this page'
     '</button></div><h1>Title</h1></header><p>Intro.</p><template id="B:0">'
     '</template><div class="hint" role="note" aria-label="Warning"><div><svg>'
     '</svg></div><div><p>Be careful.</p></div></div><ul><li><div><input type='
     '"checkbox" checked></div><div><p>done item</p></div></li><li><div><input '
     'type="checkbox"></div><div><p>open item</p></div></li></ul><div><p>Last '
     'updated <time>3 days ago</time></p></div></main><div hidden id="S:0"><div'
     ' class="group/codeblock"><div>exploit.py</div><pre><code><span class='
     '"highlight-line">from pwn import *</span><span class="highlight-line">p = '
     'process()</span></code></pre><button>copy</button></div></div></body>',
     "# Title\n\nIntro.\n\n**exploit.py**\n\n```\nfrom pwn import *\np = process()"
     "\n```\n\n> [!WARNING]\n> Be careful.\n\n- [x] done item\n- [ ] open item\n"),
    # GitBook 3: checklist plugin, a code file name, the playground link
    # inside the <pre>, the heading anchor
    ("gitbook2_tasklist_filename", "section.markdown-section", "gitbook2,abs",
     '<section class="normal markdown-section"><h2 id="a"><a class="plugin-anchor"'
     ' href="#a"><i class="fa fa-link"></i></a>Steps</h2><ul class="checklist">'
     '<li><label><div class="checkbox"><input type="checkbox" checked></div> '
     'derive Serialize</label></li><li><label><div class="checkbox"><input type='
     '"checkbox"></div> derive Deserialize</label></li></ul><div><p class="code-'
     'filename">src/main.rs</p></div><pre><code class="lang-rust">fn main() {}\n'
     '<a class="playground-link" href="https://play.rust-lang.org/?code=x">Run'
     '</a></code></pre></section>',
     "## Steps\n\n- [x] derive Serialize\n- [ ] derive Deserialize\n\n"
     "**src/main.rs**\n\n``` rust\nfn main() {}\n```\n"),
    # frida.re note boxes of each kind, "<br><br>" paragraph breaks, the
    # edit link and Back/Next strip
    ("jekyllnote_kinds", "article", "rouge,jekyllnote,abs",
     '<article><h1>Gadget</h1><div class="note"><h5>Frida 12.7</h5><p>First.<br>'
     '<br>Second.</p></div><div class="note warning"><h5>Careful</h5><p>Breaks '
     'things.</p></div><div class="note unreleased"><h5>Coming soon</h5><p>Not '
     'out yet.</p></div><div class="improve right hide-on-mobiles"><a href='
     '"https://github.com/frida/frida-website/edit/x">Improve this page</a></div>'
     '<div class="section-nav"><div class="left"><a href="/a">Back</a></div><div'
     ' class="right"><a href="/b">Next</a></div></div></article>',
     "# Gadget\n\n> [!NOTE] Frida 12.7\n> First.\n>\n> Second.\n\n"
     "> [!WARNING] Careful\n> Breaks things.\n\n> [!IMPORTANT] Coming soon\n"
     "> Not out yet.\n"),
    # man7: the "top" link and NBSP run on a heading, the page rules, the
    # NBSP-padded commas of "Pages that refer to this page"
    ("man7_heading_top", "body", "man7,abs",
     '<body><hr class="nav-end"><h1>pipe(2) &mdash; Linux manual page</h1><h2>'
     '<a id="NAME" href="#NAME"></a>NAME &nbsp; &nbsp; &nbsp; &nbsp; <a href='
     '"#top_of_page"><span class="top-link">top</span></a></h2><pre>       pipe,'
     ' pipe2 - create pipe\n</pre><hr><hr class="start-footer"><p>Pages that '
     'refer to this page:&nbsp;<a href="a.html">a(1)</a>,&nbsp;\n<a href='
     '"b.html">b(2)</a></p><hr class="end-footer"></body>',
     "# pipe(2) — Linux manual page\n\n## NAME\n\n```\n       pipe, pipe2 - "
     "create pipe\n```\n\nPages that refer to this page: [a(1)](https://"
     "example.org/docs/page/a.html), [b(2)](https://example.org/docs/page/"
     "b.html)\n"),
    # pymdownx.details with a kind (a callout) and without (bold summary),
    # the old pymdownx.tabbed layout, a titled listing whose language is on
    # the wrapper, per-line anchors
    ("mkdocs_details_oldtabs_title", "article.md-content__inner", "mkdocs,abs",
     '<article class="md-content__inner md-typeset"><h1 id="t">T</h1><details '
     'class="warning" open><summary>Mind the gap</summary><p>Body <img alt="😄" '
     'class="twemoji" src="x.svg"> here.</p></details><details><summary>More'
     '</summary><p>Hidden text.</p></details><div class="tabbed-set" data-tabs='
     '"1:2"><input checked id="__tabbed_1_1" type="radio"><label for="__tabbed_'
     '1_1">C</label><div class="tabbed-content"><div class="highlight"><pre>'
     '<span></span><code>int x;\n</code></pre></div></div><input id="__tabbed_1_'
     '2" type="radio"><label for="__tabbed_1_2">Python</label><div class="tabbed'
     '-content"><p>x = 1</p></div></div><div class="language-python highlight">'
     '<span class="filename">demo.py</span><pre><span></span><code><a id="__'
     'codelineno-0-1" name="__codelineno-0-1" href="#__codelineno-0-1"></a>'
     'print(1)\n</code></pre></div></article>',
     "# T\n\n> [!WARNING] Mind the gap\n> Body 😄 here.\n\n**More**\n\n"
     "Hidden text.\n\n**C**\n\n```\nint x;\n```\n\n**Python**\n\nx = 1\n\n"
     "**demo.py**\n\n``` python\nprint(1)\n```\n"),
    # dioxus: the header bar's file name, data-language, the copy button,
    # the framework's comments, the live demo (dropped)
    ("dioxus_codeblock_demo", "article.markdown-body", "dioxus,abs",
     '<article class="markdown-body"><h1 id="h">Hello</h1><!--node-id12--><div '
     'data-codeblock=""><div class="flex"><div class="font-mono">src/main.rs'
     '</div><button>Copy</button></div><div class="codeblock"><pre data-language'
     '="rust"><code>fn app() -&gt; Element {\n    rsx! { "hi" }\n}\n</code></pre>'
     '</div></div><div class="dioxus-demo"><h1>High-Five counter: 0</h1><button>'
     'Up high!</button></div><p>After.</p></article>',
     "# Hello\n\nsrc/main.rs\n\n``` rust\nfn app() -> Element {\n    rsx! { "
     "\"hi\" }\n}\n```\n\nAfter.\n"),
    # Asciidoctor: a listing WITH an id keeps its language (pandoc drops the
    # class of a <pre id>), callout markers and the colist, a sidebar, a
    # dlist, a tight ulist
    ("asciidoctor_colist_sidebar_dlist", "article.doc", "asciidoctor,abs",
     '<article class="doc"><h1 class="page">Callouts</h1><div class="listingblock"'
     ' id="ex1"><div class="title">Example</div><div class="content"><pre class='
     '"highlightjs highlight"><code class="language-ruby hljs" data-lang="ruby">'
     'require \'x\' <i class="conum" data-value="1"></i><b>(1)</b>\nputs 1 <i '
     'class="conum" data-value="2"></i><b>(2)</b></code></pre></div></div><div '
     'class="colist arabic"><table><tr><td><i class="conum" data-value="1"></i>'
     '<b>1</b></td><td>Load it.</td></tr><tr><td><i class="conum" data-value="2">'
     '</i><b>2</b></td><td>Print it.</td></tr></table></div><div class="sidebar'
     'block"><div class="content"><div class="title">Aside</div><div class='
     '"paragraph"><p>Side text.</p></div></div></div><div class="dlist"><dl><dt '
     'class="hdlist1">CPU</dt><dd><p>The brain.</p></dd><dt class="hdlist1">RAM'
     '</dt><dd><p>The memory.</p></dd></dl></div><div class="ulist"><ul><li><p>'
     'one</p></li><li><p>two</p></li></ul></div></article>',
     "# Callouts\n\n**Example**\n\n``` ruby\nrequire 'x' (1)\nputs 1 (2)\n```\n\n"
     "1.  Load it.\n2.  Print it.\n\n> **Aside**\n>\n> Side text.\n\n- **CPU**\n\n"
     "  The brain.\n\n- **RAM**\n\n  The memory.\n\n- one\n- two\n"),
    # antsibull-docs: a sub-option nests under its parent; type line in
    # parentheses; the Choices list stays tight
    ("antsibull_nested_option", "div[itemprop=articleBody]",
     "antsibull,sphinx,abs",
     '<div itemprop="articleBody"><table class="colwidths-auto ansible-option-'
     'table docutils align-default"><thead><tr><th><p>Parameter</p></th><th><p>'
     'Comments</p></th></tr></thead><tbody><tr class="row-odd"><td><div class='
     '"ansible-option-cell"><div class="ansibleOptionAnchor" id="parameter-opts">'
     '</div><p class="ansible-option-title" id="ansible-collections-x-parameter-'
     'opts"><strong>opts</strong></p><a class="ansibleOptionLink" href="#'
     'parameter-opts">¶</a><p class="ansible-option-type-line"><span class='
     '"ansible-option-type">dictionary</span></p></div></td><td><div class='
     '"ansible-option-cell"><p>Options.</p></div></td></tr><tr class="row-even">'
     '<td><div class="ansible-option-indent"></div><div class="ansible-option-'
     'cell"><div class="ansibleOptionAnchor" id="parameter-opts/mode"></div><p '
     'class="ansible-option-title" id="ansible-collections-x-parameter-opts-mode"'
     '><strong>mode</strong></p><p class="ansible-option-type-line"><span class='
     '"ansible-option-type">string</span></p></div></td><td><div class="ansible-'
     'option-indent-desc"></div><div class="ansible-option-cell"><p>The mode.'
     '</p><p class="ansible-option-line"><strong class="ansible-option-choices">'
     'Choices:</strong></p><ul class="simple"><li><p><code>"a"</code></p></li>'
     '<li><p><code>"b"</code></p></li></ul></div></td></tr></tbody></table></div>',
     "- **opts** (dictionary)\n\n  Options.\n\n  - **mode** (string)\n\n"
     "    The mode.\n\n    **Choices:**\n\n    - `\"a\"`\n    - `\"b\"`\n"),
    # mkdocs: a task list in sphinx-immaterial's shape (box inside a label,
    # text in its own <p>), arithmatex in both forms (MathJax-2 script and
    # generic), a juxtapose slider's data-label captions, a listing's code
    # annotations (the <ol> inside the annotate box) kept after it
    ("mkdocs_tasks_maths_juxtapose_annotate", "article.md-content__inner",
     "mkdocs,abs",
     '<article class="md-content__inner md-typeset"><h1 id="t">T</h1><ol class='
     '"arabic"><li class="task-list-item"><label class="task-list-control"><input'
     ' type="checkbox" disabled checked><span class="task-list-indicator"></span>'
     '</label><p><code>styx-cpu</code> ISA support</p></li><li class="task-list-'
     'item"><label class="task-list-control"><input type="checkbox" disabled>'
     '<span class="task-list-indicator"></span></label><p>Implement it</p></li>'
     '</ol><p>closure in <span class="arithmatex"><span class="MathJax_Preview">'
     'O(n^3)</span><script type="math/tex">O(n^3)</script></span> time, generic '
     '<span class="arithmatex">\\(y^2\\)</span>.</p><div class="arithmatex"><div '
     'class="MathJax_Preview">x = y_1</div><script type="math/tex; mode=display">'
     'x = y_1</script></div><div class="juxtapose"><a class="glightbox" href='
     '"b.png"><img data-label="Before" src="b.png"></a> <a class="glightbox" '
     'href="a.png"><img data-label="After" src="a.png"></a></div><div class='
     '"language-rust highlight annotate"><pre><span></span><code>let x = 1; // (1)'
     '\n</code></pre><ol><li>The binding.</li></ol></div></article>',
     "# T\n\n1.  [x] `styx-cpu` ISA support\n2.  [ ] Implement it\n\n"
     "closure in $O(n^3)$ time, generic $y^2$.\n\n$$\nx = y_1\n$$\n\n"
     "![Before](https://example.org/docs/page/b.png) ![After](https://example."
     "org/docs/page/a.png)\n\n``` rust\nlet x = 1; // (1)\n```\n\n1.  The "
     "binding.\n"),
    # frida.re: a draw.io diagram (base64 blob drawn by script) leaves a
    # trace (ruling 6)
    ("jekyllnote_drawio", "article", "rouge,jekyllnote,abs",
     '<article><h1>Hacking</h1><h2 id="a">Architecture</h2><div class="mxgraph" '
     'style="width:100%">7RvbkqO49Wu6MnkwBQZfeGz3dG8yNcl2</div><script src='
     '"https://www.draw.io/embed.js"></script><p>After.</p></article>',
     "# Hacking\n\n## Architecture\n\n*Diagram:* [draw.io diagram](https://"
     "example.org/docs/page/)\n\nAfter.\n"),
    # Quarto: the breadcrumb, a code block with a file name, pandoc's
    # sourceCode listing with per-line spans, an unhighlighted listing that
    # keeps its bare class as the language, a titled callout whose
    # screen-reader kind word is not part of the title
    ("quarto_filename_sourcecode_callout", "main#quarto-document-content",
     "quarto,abs",
     '<main class="content" id="quarto-document-content"><header id="title-block-'
     'header" class="quarto-title-block default"><nav class="quarto-page-'
     'breadcrumbs" aria-label="breadcrumb"><ol class="breadcrumb"><li class='
     '"breadcrumb-item"><a href="x.html">Part</a></li></ol></nav><div class='
     '"quarto-title"><h1 class="title"><span class="chapter-number">2</span>  '
     '<span class="chapter-title">Chap</span></h1></div><div class="quarto-title-'
     'meta"></div></header><div class="code-with-filename"><div class="code-with-'
     'filename-file"><pre><strong>hello.py</strong></pre></div><div class='
     '"sourceCode" id="cb1"><pre class="sourceCode python code-with-copy"><code '
     'class="sourceCode python"><span id="cb1-1"><a href="#cb1-1" aria-hidden='
     '"true" tabindex="-1"></a><span class="bu">print</span>(<span class="st">'
     '"hi"</span>)</span>\n<span id="cb1-2"><a href="#cb1-2" aria-hidden="true" '
     'tabindex="-1"></a>x <span class="op">=</span> <span class="dv">1</span>'
     '</span></code></pre></div></div><pre class="shell"><code>$ make</code>'
     '</pre><div class="callout callout-style-default callout-warning callout-'
     'titled"><div class="callout-header d-flex align-content-center"><div class='
     '"callout-icon-container"><i class="callout-icon"></i></div><div class='
     '"callout-title-container flex-fill"><span class="screen-reader-only">'
     'Warning</span>Mind this</div></div><div class="callout-body-container '
     'callout-body"><p>Body.</p></div></div></main>',
     "# 2 Chap\n\n**hello.py**\n\n``` python\nprint(\"hi\")\nx = 1\n```\n\n"
     "``` shell\n$ make\n```\n\n> [!WARNING] Mind this\n> Body.\n"),
    # Cloudflare email obfuscation inside a listing (dioxus configure page:
    # "icons/icon@2x.png"): the prefilter must hand the obfuscated element
    # to webextract (undo_cf_email) instead of flattening it to the
    # "[email protected]" placeholder
    ("dioxus_cf_email_in_listing", "article.markdown-body", "dioxus,abs",
     '<article class="markdown-body"><h1>C</h1><div data-codeblock=""><div '
     'class="flex"><div class="font-mono">Dioxus.toml</div><button>Copy</button>'
     '</div><div class="codeblock"><pre data-language="toml"><code><span class='
     '"k">icon</span> = [\n   "icons/<a href="/cdn-cgi/l/email-protection" class='
     '"__cf_email__" data-cfemail="%s">[email&#160;protected]</a>",\n]\n</code>'
     '</pre></div></div></article>' % _cf("icon@2x.png"),
     '# C\n\nDioxus.toml\n\n``` toml\nicon = [\n   "icons/icon@2x.png",\n]\n'
     '```\n'),
]


class Shapes(unittest.TestCase):
    maxDiff = None


def _add_shape(name, sel, copts, html, want):
    def test(self):
        self.assertEqual(conv(html, sel, copts), want)
    setattr(Shapes, "test_" + name, test)


for _s in SHAPES:
    _add_shape(*_s)


# ── contract ──────────────────────────────────────────────────────────────
TOOLS = util.TOOLS
OPTS = {"mdbook": "main", "mkdocs": "article.md-content__inner",
        "docusaurus": "div.theme-doc-markdown", "gitbooksite": "main",
        "gitbook2": "section.markdown-section", "asciidoctor": "article.doc",
        "antsibull": "div[itemprop=articleBody]", "jekyllnote": "article",
        "man7": "body", "dioxus": "article.markdown-body",
        "quarto": "main#quarto-document-content"}
PLAIN = ('<h2 id="s">Section</h2><p>Plain <em>text</em> with <code>code</code>'
         ' and a <a href="x.html">link</a>.</p><ul><li>one</li><li>two</li></ul>'
         '<pre><code class="language-c">int main(void)\n{\n\treturn 0;\n}\n'
         '</code></pre><table><thead><tr><th>A</th><th>B</th></tr></thead><tbody>'
         '<tr><td>1</td><td>2</td></tr></tbody></table>')


def wrap(sel):
    tag, _, rest = sel.partition(".")
    tag = re.sub(r"\[.*", "", tag)
    attrs = ""
    if "#" in tag:
        tag, ident = tag.split("#", 1)
        attrs = ' id="%s"' % ident
    if rest:
        attrs = ' class="%s"' % rest.replace(".", " ")
    if "[" in sel:
        k, v = re.search(r"\[(\w+)=([^\]]+)\]", sel).groups()
        attrs += ' %s="%s"' % (k, v)
    if tag == "body":
        return "<html><body>%s</body></html>" % PLAIN
    return "<html><body><div class=\"page\"><%s%s>%s</%s></div></body></html>" % (
        tag, attrs, PLAIN, tag)


class Contract(unittest.TestCase):
    maxDiff = None


def _add_contract(opt, sel):
    def test(self):
        from bs4 import BeautifulSoup
        html = wrap(sel)
        p = subprocess.run([sys.executable, os.path.join(TOOLS, opt + "_prefilter.py"),
                            URL, ""], input=html.encode(), capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr.decode()[-500:])
        out = BeautifulSoup(p.stdout.decode(), "lxml")
        el = out.select_one(sel)
        self.assertIsNotNone(el, "selector %r lost" % sel)
        self.assertEqual(el.get_text(" ", strip=True).split(),
                         BeautifulSoup(html, "lxml").select_one(sel)
                         .get_text(" ", strip=True).split())
        self.assertIn("int main(void)\n{\n\treturn 0;\n}\n", el.find("pre").get_text())
    setattr(Contract, "test_passthrough_" + opt, test)


for _o, _sel in OPTS.items():
    _add_contract(_o, _sel)


if __name__ == "__main__":
    unittest.main()
