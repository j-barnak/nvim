#!/usr/bin/env python3
"""Rewrite a rustdoc page (doc.rust-lang.org, docs.rs, any `cargo doc` output)
into plain HTML BEFORE the webextract/pandoc pipeline, HTML to HTML.

    rustdoc_prefilter.py <page-url> [opt-value] < page.html > repaired.html

docsbuild.convert runs this whenever the content opts name `rustdoc`; the
recipe is

    <set>  set  content  section#main-content  rustdoc,anc,abs

and the element the selector matches (section#main-content; the pre-2022
section#main is renamed to it) is preserved. Everything rustdoc draws with
its own markup is rewritten into what webextract + pandoc already convert:

    title           div.main-heading (breadcrumbs, h1, copy button, toolbar,
                    since, Source) becomes
                        <h1>Struct std::vec::Vec</h1>
                        <p>[std]::[vec] · 1.0.0 · [Source]</p>
                    the full path is IN the title (there are 14 "Struct Iter"
                    in std), the parent-module links follow on the next line.
                    The old h1.fqn, which already holds the path, likewise.
    declaration     pre.rust.item-decl -> <pre><code class="language-rust">,
                    a `where` block on its own lines as on the site
    signatures      every section/div/h3/h4/span that carries a .code-header
                    (impl, method, tymethod, associated type/constant,
                    variant) or is a struct field / variant field becomes a
                    HEADING holding the whole signature as ONE <code>, with
                    the element's id on the heading. Links inside are dropped
                    (a link would split the code span), a `where` clause is
                    joined with single spaces, a parameter list rustdoc broke
                    over lines is joined the way rustfmt writes it on one
                    line: "(a: A, b: B) -> C", not "( a: A, b: B, ) -> C".
                    Level: the .code-header's own (h3 impl, h4 member); a
                    field / variant is h3, a variant's field h5.
    since / source  the .rightside of an item is the paragraph after its
                    heading: "1.26.0 (const: [unstable](url)) · [Source](url)"
    stability       .item-info > .stab becomes a callout after that line:
                    unstable / deprecated -> WARNING, portability ("Available
                    on Unix only") -> NOTE; the emoji is dropped
    toggles         details.toggle / summary are unwrapped (everything shows)
    item tables     dl.item-table, ul.item-table, div.item-table, and the
                    2021 <table> shape become a tight list
                        - [name](url) (Experimental): summary
                    a re-export row is ONE linked code span
                        - [`pub use queue::Queue;`](url)
    examples        div.example-wrap -> <pre><code class="language-rust">;
                    the Run button and the tooltip go, but a compile_fail /
                    should_panic block keeps the tooltip's sentence above it
                    ("This example deliberately fails to compile")
    chrome          copy-path button, rustdoc-toolbar, "Expand description",
                    § anchors, [−] toggles, notable-trait popups and their
                    JSON, <wbr>, every title= attribute

Nothing else is touched: a docblock is ordinary rendered markdown and goes
through the generic rules (links, tables, footnotes, headings).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re
import sys

from bs4 import BeautifulSoup, NavigableString, Tag

CALL_OPEN, CALL_CLOSE = "", ""

# Elements that are never page text.
CHROME = (
    "script, style, button, rustdoc-toolbar, rustdoc-topbar, summary.hideme, "
    "a.anchor, a.doc-anchor, a.test-arrow, a.tooltip, span.tooltip, "
    ".notable-traits, .notable-traits-tooltip, .notable-trait-badge-container, "
    "div.negative-marker, wbr, #toggle-all-docs, a.collapse-toggle, "
    ".collapse-toggle, .toggle-wrapper > a, span.loading-content, "
    "#implementors-list > script, .example-wrap > .button-holder, "
    "div.src-line-numbers, pre.line-numbers, pre.line-number, .more-examples-toggle > summary, "
    ".scraped-example .prev, .scraped-example .next, .scraped-example .expand, "
    "div.hide-more, a.scrape-help, div.sidebar-elems, nav.sub"
)

BLOCK = {"p", "div", "ul", "ol", "dl", "pre", "table", "blockquote", "h1", "h2",
         "h3", "h4", "h5", "h6", "section", "details", "hr", "figure"}

# What a tooltip on an example says; only these two change how the code is
# read (an ignored / edition-tagged example reads the same as any other).
EXAMPLE_NOTES = (
    ("compile_fail", "This example deliberately fails to compile"),
    ("should_panic", "This example panics"),
)


# The real languages of a non-Rust block; any other label is plain text.
LANGS = set("""asm bash c console cpp css diff html ini java javascript js json
llvm make makefile markdown md nasm powershell python sh shell sql toml xml yaml
""".split())


def squash(text):
    return " ".join(text.replace(" ", " ").split())


def one_line(text):
    """A signature rustdoc laid out over several lines, as rustfmt would write
    it on one: no space after "(", no trailing comma before ")", single spaces
    elsewhere. A one-element tuple "(T,)" is never written across lines, so
    only a comma that ENDS a line before the bracket goes."""
    text = text.replace(" ", " ")
    text = re.sub(r"([(\[<])[ \t]*\n\s*", r"\1", text)
    text = re.sub(r",[ \t]*\n\s*([)\]>])", r"\1", text)
    return " ".join(text.split())


def signature(node):
    """The text of a .code-header as one line."""
    node = BeautifulSoup(str(node), "lxml")
    for bad in node.select(CHROME):
        bad.decompose()
    for br in node.find_all("br"):
        br.replace_with("\n")
    for w in node.select("div.where, span.where"):
        w.insert_before(" ")
    for a in node.select("div.code-attribute, span.code-attribute"):
        a.insert_after(" ")
    return one_line(node.get_text())


def new(soup, name, text=None, **attrs):
    t = soup.new_tag(name, **attrs)
    if text is not None:
        t.string = text
    return t


def heading(soup, level, sig, ident=None):
    h = new(soup, "h%d" % max(1, min(6, level)))
    if ident:
        h["id"] = ident
    h.append(new(soup, "code", sig))
    return h


def level_of(tag, default):
    m = re.fullmatch(r"h([1-6])", tag.name or "")
    return int(m.group(1)) if m else default


def meta_line(soup, parts):
    """<p>a · b · c</p> from lists of nodes; None when there is nothing. A
    version with nothing after it (an enum variant: "1.65.0") says what it is,
    "Since 1.65.0": a number alone on a line reads as debris."""
    parts = [p for p in parts if p]
    if not parts:
        return None
    if len(parts) == 1 and len(parts[0]) == 1 and isinstance(parts[0][0], NavigableString) \
            and re.fullmatch(r"\d+\.\d+(\.\d+)?", str(parts[0][0]).strip()):
        return new(soup, "p", "Since " + str(parts[0][0]).strip())
    p = new(soup, "p")
    for i, nodes in enumerate(parts):
        if i:
            p.append(" · ")
        for n in nodes:
            p.append(n)
    return p


def since_and_source(soup, scope):
    """([since nodes], [source nodes]) from the .rightside / .out-of-band /
    .sub-heading of `scope` (direct descendants only as far as the item goes:
    the caller passes the item's own header element). The nodes are removed
    from the tree."""
    since, source = [], []
    s = scope.select_one(".since")
    if s is not None:
        for n in list(s.contents):
            since.append(n.extract())
        while since and isinstance(since[-1], NavigableString) and not str(since[-1]).strip():
            since.pop()
        if since and isinstance(since[-1], NavigableString):
            since[-1] = NavigableString(str(since[-1]).rstrip())
        if since and isinstance(since[0], NavigableString):
            since[0] = NavigableString(str(since[0]).lstrip())
        s.decompose()
    a = scope.select_one("a.src, a.srclink")
    if a is not None and a.get("href"):
        source.append(new(soup, "a", "Source", href=a["href"]))
        a.decompose()
    # what is left of the holder is the "·" between the two
    for r in scope.select(".rightside, .out-of-band, .sub-heading"):
        if not r.get_text().replace("\u00b7", "").strip() and r.find("a") is None:
            r.decompose()
    return since, source


def callout(soup, kind, nodes):
    bq = new(soup, "blockquote")
    bq.append(new(soup, "p", CALL_OPEN + kind + CALL_CLOSE))
    p = new(soup, "p")
    for n in nodes:
        p.append(n)
    bq.append(p)
    return bq


def stab_callouts(soup, info):
    """.item-info -> a list of callouts, one per .stab box."""
    out = []
    for stab in info.select(".stab"):
        for e in stab.select(".emoji"):
            e.decompose()
        cls = stab.get("class", [])
        kind = "WARNING" if ("unstable" in cls or "deprecated" in cls) else "NOTE"
        # <details> inside an unstable box (old rustdoc: the tracking note)
        for d in stab.find_all(["details", "summary"]):
            d.unwrap()
        # the note of a deprecation is rendered markdown: "<span>Deprecated
        # since 1.39.0: <p>use X instead</p></span>" is one sentence
        for w in stab.find_all(["span", "div", "p"]):
            if not w.get("class"):
                if w.name == "p" and w.find_previous_sibling("p") is not None:
                    w.insert_before(" ")
                w.unwrap()
        flat = [n.extract() for n in list(stab.contents)]
        while flat and isinstance(flat[-1], NavigableString) and not str(flat[-1]).strip():
            flat.pop()
        if flat and isinstance(flat[-1], NavigableString):
            flat[-1] = NavigableString(str(flat[-1]).rstrip())
        if any(str(n).strip() for n in flat):
            out.append(callout(soup, kind, flat))
    return out


def fence(soup, text, lang="rust"):
    pre = new(soup, "pre")
    code = new(soup, "code", text.strip("\n") + "\n")
    if lang:
        code["class"] = ["language-" + lang]
    pre.append(code)
    return pre


def decl_text(pre):
    for bad in pre.select(CHROME):
        bad.decompose()
    for d in pre.find_all(["details", "summary"]):
        d.unwrap()
    for br in pre.find_all("br"):
        br.replace_with("\n")
    for w in pre.select("div.where"):
        w.insert_before("\n")
        w.insert_after("\n")
    for a in pre.select(".code-attribute, .attributes, .top-attr"):
        nxt = a.next_sibling
        if not (isinstance(nxt, NavigableString) and str(nxt).startswith("\n")):
            a.insert_after("\n")
    text = pre.get_text().replace(" ", " ")
    text = re.sub(r"\n[ \t]*\n+", "\n", text) if "div" in [t.name for t in pre.find_all(True)] else text
    return "\n".join(l.rstrip() for l in text.split("\n")).strip("\n")


ITEM_CLASSES = {"impl", "method", "tymethod", "associatedtype",
                "associatedconstant", "variant", "structfield", "type",
                "associatedconst", "trait-impl", "foreigntype"}


def rewrite_title(soup, main, url):
    mh = main.select_one("div.main-heading")
    h1 = (mh.find("h1") if mh is not None else None) or main.find("h1", class_="fqn") \
        or main.find("h1")
    if h1 is None:
        return
    box = mh if mh is not None else h1
    crumbs_el = box.select_one(".rustdoc-breadcrumbs")
    since, source = since_and_source(soup, box)
    for bad in box.select(".out-of-band, .sub-heading, " + CHROME):
        bad.decompose()
    crumbs = []
    if crumbs_el is not None:
        path = "".join(crumbs_el.get_text().split())
        crumbs = [n.extract() for n in list(crumbs_el.contents)]
        crumbs_el.decompose()
        kids = [k for k in h1.children if isinstance(k, Tag)]
        name = squash(kids[-1].get_text()) if kids else ""
        whole = squash(h1.get_text())
        if name and whole.endswith(name) and path:
            title = (whole[:-len(name)].rstrip() + " " + path + "::" + name).strip()
        else:
            title = whole
    else:
        # old shape: "Struct <a>std</a>::<a>vec</a>::<a class=struct>Vec</a>"
        links = h1.find_all("a")
        title = squash(h1.get_text())
        title = re.sub(r"\s*::\s*", "::", title)
        for a in links[:-1]:
            if crumbs:
                crumbs.append(NavigableString("::"))
            crumbs.append(new(soup, "a", squash(a.get_text()), href=a.get("href", "")))
    while crumbs and isinstance(crumbs[-1], NavigableString) and \
            str(crumbs[-1]).strip() in ("", "::"):
        crumbs.pop()
    crumbs = [NavigableString(str(c).strip()) if isinstance(c, NavigableString) else c
              for c in crumbs]
    m = re.match(r"https?://doc\.rust-lang\.org/(alloc|core|proc_macro|test)/"
                 r"(?:primitive|keyword|attribute)\.[^/]+\.html", url or "")
    if m:
        # a primitive, keyword or attribute page of core (alloc ...) has the
        # bare name std's own page has ("Keyword as"): its title names the
        # crate, so each page is found by its own title (rust_std_index.py)
        title += " (%s)" % m.group(1)
    nh = new(soup, "h1", title)
    out = [nh]
    m = meta_line(soup, [crumbs, since, source])
    if m is not None:
        out.append(m)
    # anything else the heading box held (a page-level stability box in old
    # layouts) stays, after the title
    rest = []
    if mh is not None:
        h1.decompose()
        rest = [c.extract() for c in list(mh.contents)
                if not (isinstance(c, NavigableString) and not str(c).strip())]
    anchor = mh if mh is not None else h1
    for n in out + rest:
        anchor.insert_before(n)
    anchor.decompose()


def rewrite_examples(soup, main):
    for wrap in main.select("div.example-wrap"):
        if wrap.find_parent(class_="scraped-example") is not None and \
                wrap.find("pre", class_="rust") is None:
            continue
        pre = wrap.find("pre", class_="rust") or wrap.find("pre")
        if pre is None:
            continue
        cls = wrap.get("class", []) + pre.get("class", [])
        note = next((t for c, t in EXAMPLE_NOTES if c in cls), None)
        lang = "rust"
        if "rust" not in pre.get("class", []):
            lang = next((c[9:] for c in pre.get("class", []) + (
                pre.code.get("class", []) if pre.code else [])
                if c.startswith("language-")), "")
            # ```text, and the words authors use to mean "not Rust" (```error,
            # ```no_rust, a mistyped attribute such as ```no): plain text.
            if lang not in LANGS:
                lang = "text"
        for bad in pre.select(CHROME + ", span[data-nosnippet]"):
            bad.decompose()
        block = fence(soup, pre.get_text(), lang)
        wrap.replace_with(block)
        if note:
            p = new(soup, "p")
            p.append(new(soup, "em", note + ":"))
            block.insert_before(p)
    for pre in main.select("pre.rust"):
        if "item-decl" in pre.get("class", []) or pre.find_parent(class_="item-decl"):
            continue
        for bad in pre.select(CHROME):
            bad.decompose()
        pre.replace_with(fence(soup, pre.get_text(), "rust"))


def rewrite_decl(soup, main):
    done = set()
    for pre in main.select("pre.item-decl, .item-decl pre, pre.rust.struct, "
                           "pre.rust.enum, pre.rust.trait, pre.rust.fn, "
                           "pre.rust.typedef, pre.rust.union, pre.rust.macro, "
                           "pre.rust.const, pre.rust.static, .type-decl pre"):
        if id(pre) in done or pre.parent is None:
            continue
        done.add(id(pre))
        block = fence(soup, decl_text(pre), "rust")
        box = pre.find_parent(class_="item-decl") or pre.find_parent(class_="type-decl")
        (box if box is not None and box is not main else pre).replace_with(block)


def item_header(el):
    """(.code-header element, container) for an item element, or None."""
    return None


def rewrite_items(soup, main):
    """impl / method / associated item / variant headers -> headings."""
    seen = set()
    heads = list(main.select(".code-header"))
    # pre-2022: <h3 id=impl-X class="impl"><code class="in-band">..</code></h3>,
    # <h4 id=method.x class="method"><code>..</code></h4>
    for h in main.find_all(re.compile(r"^h[2-6]$")):
        cls = set(h.get("class", []))
        if cls & ITEM_CLASSES and "code-header" not in cls and h.find("code") is not None \
                and not h.select(".code-header"):
            heads.append(h.find("code"))
    for ch in heads:
        if id(ch) in seen or ch.parent is None:
            continue
        seen.add(id(ch))
        box = ch.parent
        own = level_of(ch, 0)
        if not own:
            own = level_of(box, 4)
        # the item element: the nearest ancestor that carries the id
        item = box if box is not main and (box.get("id") or set(box.get("class", [])) & ITEM_CLASSES) else None
        if item is None and ch.get("id"):
            item = None
        ident = (item.get("id") if item is not None else None) or ch.get("id")
        scope = item if item is not None else ch
        since, source = since_and_source(soup, scope)
        sig = signature(ch)
        if not sig:
            continue
        h = heading(soup, own, sig, ident)
        out = [h]
        m = meta_line(soup, [since, source])
        if m is not None:
            out.append(m)
        target = item if item is not None else ch
        # What else the item element holds comes after its heading, in order:
        # a stability box, and - for an impl - the impl's own documentation
        # (<section class="impl">..<h3>..</h3><span class="item-info">..
        # <div class="docblock">). Only the header parts are consumed.
        rest = []
        if item is not None:
            ch.extract()
            for c in list(item.contents):
                c.extract()
                if isinstance(c, NavigableString):
                    if str(c).strip():
                        rest.append(new(soup, "p", str(c).strip()))
                    continue
                cls = c.get("class", [])
                if "item-info" in cls or "stability" in cls:
                    rest.extend(stab_callouts(soup, c))
                elif c.name == "a" and ("anchor" in cls or not c.get_text(strip=True)):
                    continue
                elif "rightside" in cls and not c.get_text(strip=True):
                    continue
                else:
                    rest.append(c)
        for n in out + rest:
            target.insert_before(n)
        target.decompose()


def rewrite_fields(soup, main):
    """Struct / union fields and enum-variant fields: span.structfield[id] or
    span.section-header[id] holding <code>name: Type</code>."""
    for sp in main.select("span.structfield, .sub-variant-field > span[id], "
                          "span.section-header[id], div.structfield, "
                          "div.variant.small-section-header, span.variant[id]"):
        if sp.parent is None or re.fullmatch(r"h[1-6]", sp.name):
            continue
        code = sp.find("code")
        if code is None:
            continue
        since, source = since_and_source(soup, sp)
        sig = signature(code)
        if not sig:
            continue
        nested = sp.find_parent(class_=re.compile(r"sub-variant")) is not None
        out = [heading(soup, 5 if nested else 3, sig, sp.get("id"))]
        m = meta_line(soup, [since, source])
        if m is not None:
            out.append(m)
        for info in sp.select(".item-info, .stability"):
            out.extend(stab_callouts(soup, info))
        for n in out:
            sp.insert_before(n)
        sp.decompose()


def rewrite_stabs(soup, main):
    for info in main.select("span.item-info, div.item-info, div.stability"):
        if info.parent is None:
            continue
        if info.find_parent(["dt", "li", "td"]) is not None:
            continue
        boxes = stab_callouts(soup, info)
        for b in boxes:
            info.insert_before(b)
        info.decompose()
    # "ⓘ This trait cannot be implemented outside `core`." (sealed traits)
    for box in main.select("div.impl-restriction"):
        for i in box.find_all(["i", "em"], recursive=False):
            i.unwrap()
        nodes = [n.extract() for n in list(box.contents)]
        if nodes and isinstance(nodes[0], NavigableString):
            nodes[0] = NavigableString(str(nodes[0]).lstrip("\u24d8 \u00a0"))
        box.replace_with(callout(soup, "NOTE", nodes))
    # rustdoc's own admonition: <div class="warning"> in a doc comment
    for box in main.select("div.docblock div.warning"):
        bq = new(soup, "blockquote")
        bq.append(new(soup, "p", CALL_OPEN + "WARNING" + CALL_CLOSE))
        kids = [n.extract() for n in list(box.contents)]
        if not any(isinstance(k, Tag) and k.name in BLOCK for k in kids):
            p = new(soup, "p")
            for k in kids:
                p.append(k)
            kids = [p]
        for k in kids:
            bq.append(k)
        box.replace_with(bq)
    # a box outside any .item-info ("At least one of the `read` or `read_buf`
    # methods must be implemented", under a trait's Required Methods)
    for stab in main.select("div.stab"):
        if stab.parent is None or stab.find_parent(["dt", "li", "td", "blockquote"]) is not None:
            continue
        holder = new(soup, "div")
        stab.insert_before(holder)
        holder.append(stab.extract())
        for b in stab_callouts(soup, holder):
            holder.insert_before(b)
        holder.decompose()


def unwrap_toggles(soup, main):
    for d in main.select("details.toggle, details.rustdoc-toggle, "
                         "details.implementors-toggle, details.method-toggle"):
        for sm in d.find_all("summary", recursive=False):
            if not sm.get_text(strip=True) and not sm.find(True):
                sm.decompose()
            else:
                sm.unwrap()
        d.unwrap()
    for w in main.select("div.impl-items, div.methods, div.toggle-wrapper"):
        w.unwrap()


def stab_suffix(soup, holder):
    """The badges of an item-table row, as text nodes to append after the
    name: " (Experimental)", " (unsafe)", " (`feature`)"."""
    out = []
    for b in holder.select("span.stab, sup, span.unsafe-function, .unstable, .deprecated"):
        if b.parent is None:
            continue
        if b.name == "sup":
            t = (b.get("data-title") or "")
            word = "unsafe" if "unsafe" in t or "⚠" in b.get_text() else squash(b.get_text())
            b.decompose()
            if word:
                out.append((word, False))
            continue
        code = b.find("code")
        word = squash(b.get_text())
        is_code = code is not None and squash(code.get_text()) == word
        b.decompose()
        if word:
            out.append((word, is_code))
    return out


def table_row(soup, name_el, desc_el):
    """One <li> for an item-table row."""
    li = new(soup, "li")
    if name_el is None:
        return None
    badges = stab_suffix(soup, name_el)
    code = name_el.find("code")
    links = name_el.find_all("a")
    if code is not None and re.match(r"\s*(pub\b|use\b|extern\b)", code.get_text()):
        # a re-export / extern crate row: the statement is the entry
        text = squash(code.get_text())
        href = next((a.get("href") for a in links if a.get("href")
                     and not a["href"].startswith("#")), None) \
            if len([a for a in links if a.get("href")]) == 1 else None
        c = new(soup, "code", text)
        if href:
            a = new(soup, "a", href=href)
            a.append(c)
            li.append(a)
        else:
            li.append(c)
    else:
        a = links[0] if links else None
        text = squash(name_el.get_text())
        if a is not None and a.get("href"):
            li.append(new(soup, "a", squash(a.get_text()) or text, href=a["href"]))
            rest = text[len(squash(a.get_text())):].strip() if text.startswith(squash(a.get_text())) else ""
            if rest:
                li.append(" " + rest)
        elif text:
            li.append(text)
        else:
            return None
    for word, is_code in badges:
        li.append(" (")
        li.append(new(soup, "code", word) if is_code else word)
        li.append(")")
    if desc_el is not None:
        for bad in desc_el.select(CHROME):
            bad.decompose()
        nodes = [n.extract() for n in list(desc_el.contents)]
        # a description is inline; a stray <p> is unwrapped
        flat = []
        for n in nodes:
            if isinstance(n, Tag) and n.name in ("p", "div", "span") and not n.get("class"):
                flat.extend(c.extract() for c in list(n.contents))
            else:
                flat.append(n)
        while flat and isinstance(flat[0], NavigableString) and not str(flat[0]).strip():
            flat.pop(0)
        if flat:
            if isinstance(flat[0], NavigableString):
                flat[0] = NavigableString(str(flat[0]).lstrip())
            li.append(": ")
            for n in flat:
                li.append(n)
    return li


def rewrite_tables(soup, main):
    for t in main.select("dl.item-table"):
        ul = new(soup, "ul")
        for dt in t.find_all("dt", recursive=False):
            dd = dt.find_next_sibling()
            if dd is not None and dd.name != "dd":
                dd = None
            li = table_row(soup, dt, dd)
            if li is not None:
                if dt.get("id"):
                    li["id"] = dt["id"]
                ul.append(li)
        t.replace_with(ul)
    for t in main.select("ul.item-table"):
        ul = new(soup, "ul")
        for row in t.find_all("li", recursive=False):
            name = row.select_one(".item-name") or row.find("div")
            desc = row.select_one(".desc, .docblock-short")
            li = table_row(soup, name, desc)
            if li is not None:
                ul.append(li)
        t.replace_with(ul)
    for t in main.select("div.item-table"):
        ul = new(soup, "ul")
        rows = t.select(":scope > div.item-row")
        if rows:
            for row in rows:
                li = table_row(soup, row.select_one(".item-left"),
                               row.select_one(".item-right"))
                if li is not None:
                    ul.append(li)
        else:
            # 2021: a flat run of div.item-left / div.item-right
            for left in t.select(":scope > .item-left"):
                right = left.find_next_sibling()
                if right is not None and "item-right" not in right.get("class", []):
                    right = None
                li = table_row(soup, left, right)
                if li is not None:
                    ul.append(li)
        t.replace_with(ul)
    # <= 2020: <table><tr class="module-item"><td><a>name</a></td>
    #          <td class="docblock-short">summary</td></tr></table>
    for t in main.find_all("table"):
        rows = t.find_all("tr")
        if not rows or t.find_parent(class_="docblock") is not None:
            continue
        if not all("module-item" in r.get("class", []) or r.select_one("td.docblock-short")
                   or r.select_one("td > code") for r in rows):
            continue
        ul = new(soup, "ul")
        for r in rows:
            tds = r.find_all("td", recursive=False)
            if not tds:
                continue
            li = table_row(soup, tds[0], tds[1] if len(tds) > 1 else None)
            if li is not None:
                ul.append(li)
        t.replace_with(ul)


def rewrite_headings(soup, main):
    # all.html: "List of all items" (h1) then <h3 id=structs>Structs</h3>...;
    # with no h2 on the page the sections are the h1's direct children: h2
    if main.find("h2") is None:
        for h in main.find_all("h3", recursive=False):
            h.name = "h2"
    for h in main.find_all(re.compile(r"^h[1-6]$")):
        # a heading that links to itself (old docblock headings, old
        # h2.small-section-header)
        for a in h.find_all("a"):
            href = a.get("href", "")
            if href.startswith("#") and (href[1:] == h.get("id") or not a.get("class")):
                a.unwrap()
        hid = h.get("id", "")
        if hid.startswith("deref-methods"):
            # "Methods from Deref<Target = [T]>": the type is code
            text = squash(h.get_text())
            m = re.match(r"(Methods from )(.+)$", text)
            if m:
                h.clear()
                h.append(m.group(1))
                h.append(new(soup, "code", m.group(2)))
        for sp in h.find_all("span"):
            if not sp.get("class") and not sp.get("id"):
                sp.unwrap()


def rewrite_docblocks(soup, main):
    """A docblock holding bare inline content is a paragraph. Two repairs for
    what authors and old rustdoc put in one: a <br> BETWEEN blocks is vertical
    space (it would print as a line of two spaces), and before 2021 a "# T"
    in a doc comment was a real <h1>, which the page title already is - the
    block's headings all move down one level, as rustdoc itself now does."""
    for d in main.select("div.docblock, div.docblock-short"):
        if d.parent is None:
            continue
        for br in d.find_all("br", recursive=False):
            br.decompose()
        heads = d.find_all(re.compile(r"^h[1-6]$"))
        if any(h.name == "h1" for h in heads):
            for h in heads:
                h.name = "h%d" % min(6, int(h.name[1]) + 1)
        if not any(isinstance(c, Tag) and c.name in BLOCK for c in d.children):
            if d.get_text(strip=True) or d.find("img"):
                d.name = "p"
                del d["class"]
            else:
                d.decompose()


def rewrite_footnotes(soup, main):
    """rustdoc's notes are <sup id="fnref1"><a href="#fn1">1</a></sup> and
    <div class="footnotes"><hr><ol><li id="fn1"><p>text&nbsp;<a
    href="#fnref1">↩</a></p>; a note cited several times ends in a row of
    back-links, "↩ ¹ ² ³". The back-links go (all of them, with the padding
    in front), which leaves the plain reference/note pair that webextract
    writes as "[^1]" and "[^1]: text"."""
    for box in main.select("div.footnotes"):
        for a in box.select('a[href^="#fnref"]'):
            sup = a.parent if a.parent.name == "sup" else None
            (sup or a).decompose()
        for li in box.find_all("li"):
            last = li
            # trailing padding of the last paragraph
            ps = li.find_all("p")
            tail = ps[-1] if ps else li
            while tail.contents and isinstance(tail.contents[-1], NavigableString) \
                    and not str(tail.contents[-1]).replace("\u00a0", " ").strip():
                tail.contents[-1].extract()
            if tail.contents and isinstance(tail.contents[-1], NavigableString):
                tail.contents[-1].replace_with(
                    str(tail.contents[-1]).replace("\u00a0", " ").rstrip())
        for hr in box.find_all("hr", recursive=False):
            hr.decompose()


def rewrite_scraped(soup, main):
    """docs.rs "Examples found in repository": a link to the file and the
    snippet; the line-number gutter and the prev/next/expand controls go."""
    for ex in main.select("div.scraped-example"):
        title = ex.select_one(".scraped-example-title")
        pre = ex.select_one("pre.rust") or ex.select_one(".example-wrap pre:not(.src-line-numbers)")
        out = []
        if title is not None:
            for bad in title.select(CHROME):
                bad.decompose()
            p = new(soup, "p")
            for n in list(title.contents):
                p.append(n.extract())
            out.append(p)
        if pre is not None:
            for bad in pre.select(CHROME + ", span[data-nosnippet]"):
                bad.decompose()
            out.append(fence(soup, pre.get_text(), "rust"))
        for n in out:
            ex.insert_before(n)
        ex.decompose()


def prefilter(html, url="", value=""):
    soup = BeautifulSoup(html, "lxml")
    main = soup.select_one("section#main-content") or soup.select_one("#main-content")
    if main is None:
        old = soup.select_one("section#main, div#main")
        if old is None or soup.select_one('meta[name="generator"][content="rustdoc"]') is None:
            return html
        old["id"] = "main-content"
        old.name = "section"
        main = old
    # "This struct is marked as non-exhaustive" is the summary of a toggle
    # like "Expand description", but it is the sentence the box is about
    # (the site folds the explanation under it): a NOTE callout titled with it
    for d in main.select("details.non-exhaustive"):
        sm = d.find("summary")
        title = squash(sm.get_text()) if sm is not None else ""
        if sm is not None:
            sm.decompose()
        bq = new(soup, "blockquote")
        bq.append(new(soup, "p", CALL_OPEN + "NOTE" + CALL_CLOSE + " " + title))
        for c in list(d.contents):
            c = c.extract()
            if isinstance(c, Tag) and "docblock" in c.get("class", []) and \
                    not any(isinstance(k, Tag) and k.name in BLOCK for k in c.children):
                c.name = "p"
                del c["class"]
            bq.append(c)
        d.replace_with(bq)
    rewrite_scraped(soup, main)
    rewrite_title(soup, main, url)
    rewrite_decl(soup, main)
    rewrite_examples(soup, main)
    for bad in main.select(CHROME):
        bad.decompose()
    for t in main.find_all(True):
        if t.has_attr("title"):
            del t["title"]
    for a in main.find_all("a", href=True):
        if a["href"] in ("#", "", "javascript:void(0)"):
            a.unwrap()
    rewrite_footnotes(soup, main)
    rewrite_tables(soup, main)
    rewrite_items(soup, main)
    rewrite_fields(soup, main)
    rewrite_stabs(soup, main)
    unwrap_toggles(soup, main)
    rewrite_headings(soup, main)
    rewrite_docblocks(soup, main)
    return str(soup)


if __name__ == "__main__":
    sys.stdout.write(prefilter(sys.stdin.read(),
                               sys.argv[1] if len(sys.argv) > 1 else "",
                               sys.argv[2] if len(sys.argv) > 2 else ""))
