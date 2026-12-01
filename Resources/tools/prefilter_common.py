"""Helpers shared by the site-generator prefilters (mdbook, mkdocs, docusaurus,
gitbooksite, gitbook2, asciidoctor, antsibull, jekyllnote, man7, dioxus,
quarto: <opt>_prefilter.py beside this file).

A prefilter is run by docsbuild.convert before `webextract.py content`
whenever the recipe's content opts name it: HTML on stdin, argv[1] = page URL,
argv[2] = the opt's value, HTML on stdout. Its whole job is to rewrite one
generator's markup into the plain HTML that webextract + pandoc already
convert correctly, so every helper here builds one of those plain shapes:

    code(s, text, lang)       <pre><code class="language-x">  (a bare <pre>
                              when there is no language: webextract fences it)
    label(s, text)            <p><strong>text</strong></p>: a listing's title,
                              a tab's label
    callout(s, kind, title)   <blockquote><p>KIND title</p>: an admonition,
                              in the token form webextract's clean pass turns
                              into "> [!KIND] title"
    as_admonition(...)        <div class="admonition KIND"><p class=
                              "admonition-title">: the python-markdown box
                              webextract's own admonitions() rule converts
    media(s, kind, name, url) <p><em>Video:</em> <a href=url>name</a></p>:
                              the trace an embedded player leaves (ruling 6)
    footnote shapes           <sup><a class="footnote-ref" href="#fn-N">N</a>
                              </sup> and <div class="footnotes"><ol><li
                              id="fn-N">: what webextract's footnotes() reads
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re
import sys

from bs4 import BeautifulSoup, NavigableString, Tag

CALL_OPEN, CALL_CLOSE = chr(0xE002), chr(0xE003)

# the class a generator puts on a box -> the five GitHub callout kinds
KIND = {"note": "NOTE", "info": "NOTE", "seealso": "NOTE", "abstract": "NOTE",
        "summary": "NOTE", "question": "NOTE", "example": "NOTE",
        "quote": "NOTE", "todo": "NOTE", "secondary": "NOTE", "help": "NOTE",
        "faq": "NOTE", "cite": "NOTE", "tldr": "NOTE", "information": "NOTE",
        "tip": "TIP", "hint": "TIP", "success": "TIP", "check": "TIP",
        "done": "TIP",
        "important": "IMPORTANT",
        "warning": "WARNING", "attention": "WARNING", "warn": "WARNING",
        "caution": "CAUTION", "danger": "CAUTION", "error": "CAUTION",
        "failure": "CAUTION", "fail": "CAUTION", "missing": "CAUTION",
        "bug": "CAUTION"}
# a title that only repeats the kind says nothing the marker does not
DEFAULT_TITLES = {"note", "tip", "hint", "important", "warning", "attention",
                  "caution", "danger", "error", "info"}


def read():
    return BeautifulSoup(sys.stdin.read(), "lxml")


def write(s):
    sys.stdout.write(str(s))


def url():
    return sys.argv[1] if len(sys.argv) > 1 else ""


def value():
    return sys.argv[2] if len(sys.argv) > 2 else ""


def cls(t):
    return t.get("class") or [] if isinstance(t, Tag) else []


def text_of(t):
    return " ".join(t.get_text().split())


def lang_of(*tags, prefixes=("language-", "lang-", "highlight-")):
    """The language a listing declares: the first language-X / lang-X class
    on any of the given elements (the wrapper, the <pre>, the <code>), or a
    data-lang / data-language attribute."""
    for t in tags:
        if t is None:
            continue
        for a in ("data-lang", "data-language"):
            if t.get(a):
                return t[a].strip().lower()
        for c in cls(t):
            for p in prefixes:
                if c.startswith(p) and len(c) > len(p):
                    return c[len(p):].lower()
    return ""


CF_EMAIL = '.__cf_email__[data-cfemail], a[href*="/cdn-cgi/l/email-protection#"]'


def code(s, text, lang="", ident=None, node=None):
    """A listing in the one shape pandoc fences with its language. The text
    is the author's, byte for byte; only blank lines at the two ends (how
    the page's source was laid out) go.

    node: the element the text was read from. When it holds Cloudflare's
    obfuscated addresses (<a class="__cf_email__" data-cfemail=HEX>[email
    protected]</a>) the text would carry the placeholder; instead the
    node's children are moved in as they are, every other element reduced
    to its text, so webextract's undo_cf_email can decode them."""
    keep = node is not None and node.select_one(CF_EMAIL) is not None
    if keep:
        for t in node.find_all(True):
            if t.parent is not None and not t.select_one(CF_EMAIL) \
                    and not t.find_parent(class_="__cf_email__") \
                    and t.select(CF_EMAIL) == [] and not (
                        t.name == "a" and ("__cf_email__" in cls(t) or
                                           "email-protection#" in t.get("href", ""))):
                t.replace_with(NavigableString(t.get_text()))
        for t in node.find_all(True):
            if t.select_one(CF_EMAIL) is not None:
                t.unwrap()
    text = re.sub(r"\A(?:[ \t]*\n)+", "", text)
    text = re.sub(r"(?:\n[ \t]*)*\Z", "", text) + "\n"
    pre = s.new_tag("pre")
    holder = pre
    if lang:
        c = s.new_tag("code")
        c["class"] = "language-" + lang
        pre.append(c)
        holder = c
    if keep:
        kids = list(node.children)
        for k in kids:
            holder.append(k.extract())
        # the same edge trimming as for plain text
        if holder.contents and isinstance(holder.contents[0], NavigableString):
            holder.contents[0].replace_with(NavigableString(
                re.sub(r"\A(?:[ \t]*\n)+", "", str(holder.contents[0]))))
        if holder.contents and isinstance(holder.contents[-1], NavigableString):
            holder.contents[-1].replace_with(NavigableString(
                re.sub(r"(?:\n[ \t]*)*\Z", "", str(holder.contents[-1])) + "\n"))
        else:
            holder.append(NavigableString("\n"))
    else:
        holder.string = text
    if ident:
        # pandoc drops the language of a <pre id> ("``` {#x .lang}" has no
        # gfm form), so the id goes on a wrapper the anc opt records instead
        box = s.new_tag("div", id=ident)
        box.append(pre)
        return box
    return pre


def label(s, text, ident=None):
    """A bold line of its own: the title of a listing, the label of a tab."""
    p = s.new_tag("p")
    b = s.new_tag("strong")
    b.string = text
    p.append(b)
    if ident:
        p["id"] = ident
    return p


def kind_of(names, default="NOTE"):
    for n in names:
        n = n.lower()
        if n in KIND:
            return KIND[n]
    return default


def callout(s, kind, title="", ident=None):
    """An empty callout box; the caller appends the body blocks."""
    q = s.new_tag("blockquote")
    p = s.new_tag("p")
    if title and title.lower().rstrip(":") in DEFAULT_TITLES:
        title = ""
    p.string = CALL_OPEN + kind + CALL_CLOSE + (" " + title if title else "")
    q.append(p)
    if ident:
        q["id"] = ident
    return q


def fill(box, nodes, s):
    """Move nodes into a box, wrapping loose inline runs in a paragraph so
    they cannot join the marker's line."""
    run = None
    for k in list(nodes):
        nm = getattr(k, "name", None)
        if nm in ("p", "div", "ul", "ol", "pre", "table", "blockquote", "dl",
                  "h1", "h2", "h3", "h4", "h5", "h6", "figure", "hr",
                  "details", "section"):
            run = None
            box.append(k.extract())
            continue
        if run is None:
            if nm is None and not str(k).strip():
                k.extract()
                continue
            run = s.new_tag("p")
            box.append(run)
        run.append(k.extract())


def media(s, kind, name, href):
    """What an embedded player leaves behind (ruling 6)."""
    p = s.new_tag("p")
    em = s.new_tag("em")
    em.string = kind + ":"
    a = s.new_tag("a", href=href)
    a.string = name
    p.append(em)
    p.append(NavigableString(" "))
    p.append(a)
    return p


def media_name(href):
    return href.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1] or href


def iframes(s, root=None):
    """A player in an <iframe> (YouTube, Vimeo, asciinema) leaves the same
    trace as a <video>; any other iframe is left to webextract."""
    n = 0
    for f in (root or s).find_all("iframe"):
        src = f.get("src") or f.get("data-src") or ""
        if not re.search(r"youtube|youtu\.be|vimeo|asciinema|player|video", src, re.I):
            continue
        name = (f.get("title") or "").strip() or media_name(src)
        f.replace_with(media(s, "Video", name, src))
        n += 1
    return n


def drop(root, css):
    n = 0
    for t in root.select(css):
        if t.parent is not None:
            t.decompose()
            n += 1
    return n


def unwrap_details(s, root=None, bold=True):
    """A collapsible <details> has no markdown form: its summary becomes a
    bold line and its body follows, always open."""
    for d in reversed((root or s).find_all("details")):
        sm = d.find("summary", recursive=False)
        if sm is not None:
            t = text_of(sm)
            if t and bold:
                sm.replace_with(label(s, t))
            else:
                sm.decompose()
        d.name = "div"
        d.attrs = {k: v for k, v in d.attrs.items() if k == "id"}


def tabs(s, pairs, box):
    """Replace a tab widget by label/panel pairs, every panel shown: a bold
    label directly above its own panel."""
    out = s.new_tag("div")
    for name, panel in pairs:
        if name:
            out.append(label(s, name))
        if panel is not None:
            panel = panel.extract()
            panel.name = "div"
            panel.attrs = {k: v for k, v in panel.attrs.items() if k == "id"}
            out.append(panel)
    box.replace_with(out)
    return out


def footnote_ref(s, n, target):
    sup = s.new_tag("sup")
    a = s.new_tag("a", href="#" + target)
    a["class"] = "footnote-ref"
    a.string = str(n)
    sup.append(a)
    return sup


def dl_to_list(s, dl):
    """A definition list in the house form the sphinx opt gives one: a
    bullet per entry, the term(s) in bold, the definition's blocks under
    it. Consecutive <dt> share one item."""
    ul = s.new_tag("ul")
    li = None
    has_dd = False
    for ch in list(dl.children):
        nm = getattr(ch, "name", None)
        if nm == "dt":
            if li is None or has_dd:
                li = s.new_tag("li")
                ul.append(li)
                has_dd = False
            p = s.new_tag("p")
            if ch.get("id"):
                p["id"] = ch["id"]
            b = s.new_tag("strong")
            for k in list(ch.children):
                b.append(k.extract())
            for inner in b.find_all(["strong", "b"]):
                inner.unwrap()
            if b.contents and isinstance(b.contents[0], NavigableString):
                b.contents[0].replace_with(NavigableString(str(b.contents[0]).lstrip()))
            if b.contents and isinstance(b.contents[-1], NavigableString):
                b.contents[-1].replace_with(NavigableString(str(b.contents[-1]).rstrip()))
            p.append(b)
            li.append(p)
        elif nm == "dd" and li is not None:
            has_dd = True
            fill(li, list(ch.children), s)
    if ul.find("li") is not None:
        dl.replace_with(ul)
    return ul


def tighten(root):
    """A list whose every item is a single paragraph is tight on the site
    (the generator wraps each item's text in <p> regardless)."""
    for lst in root.find_all(["ul", "ol"]):
        items = lst.find_all("li", recursive=False)
        if not items:
            continue

        def simple(li):
            blocks = [k for k in li.children if getattr(k, "name", None) in (
                "p", "div", "pre", "table", "blockquote", "dl", "ul", "ol")]
            loose = [k for k in li.children if getattr(k, "name", None) is None
                     and str(k).strip()]
            return (not loose and blocks and blocks[0].name == "p"
                    and all(b.name in ("ul", "ol") for b in blocks[1:]))
        if all(simple(li) for li in items):
            for li in items:
                li.find("p", recursive=False).unwrap()
