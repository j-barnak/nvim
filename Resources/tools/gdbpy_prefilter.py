#!/usr/bin/env python3
"""Repair pass for the GDB Python API sets (recipe opt `gdbpy=<version>`),
run before the `texinfo` prefilter (docsbuild.convert: stdin HTML -> stdout
HTML, argv[1] = page URL, argv[2] = the version).

  examples      Texinfo has no language on @smallexample, so every example
                is a bare <pre> (an @group example is several adjacent
                <pre>s: separate fences, ruling 7). Each is classified from its text and becomes
                <pre><code class="language-X">, the text untouched:
                  console  a GDB session ("(gdb) ..." prompts, a python
                           block typed at the prompt, MI input)
                  python   Python source (it parses, or it is a class/def/
                           import skeleton with "..." placeholders)
                  c / cpp  C or C++ declarations of the inferior program
                  sh       commands typed at a shell (gdb -help, objcopy ...)
                  xml      target descriptions, memory maps, their DTDs
                  scheme   the Guile API's examples
                  text     program output, backtraces, MI records, the
                           disassembler's output, anything else
  definitions   makeinfo 5/6.0 (the release HTML on sourceware) writes a
                definition as a class-less <dl><dt>Category: <strong>name
                </strong> ...; the texinfo prefilter recognises a category
                that starts with a capital ("Function: "), so the manual's
                "class: gdb.unwinder.Unwinder" definitions (@deftp {class}) and
                "Method on type_printer: instantiate" (@defmethod)
                stayed a bulleted list holding indented headings. Such a <dl>
                is marked as a definition (class "def") and its category is
                wrapped like makeinfo 7 writes it, so it becomes a heading
                ("class: `gdb.unwinder.Unwinder`") with its members below.
  C<tt>++</tt>  "C++" written with @t{++}: a font change of the two plus
                signs, not code; it is the word C++ (makeinfo 7: <code
                class="t">++</code>).
  footnotes     makeinfo 5/6.0's <a name="FOOTn"> notes and <sup> references
                are given the 6.8/7 shape the texinfo prefilter turns into
                GFM footnotes (the note sat outside the article: a dead link)
  index5        makeinfo 5/6.0 index letter rows (<th><a name>) get the id
                on the <th>, so they become the letter headings
  contents      the Top node's Table of Contents is dropped (ruling 5)
  bullets       makeinfo 5/6.0 "no-bullet" lists that type their mark ("- ")
                lose the typed mark (markdown draws the bullet)
  pre anchors   an anchor inside an example moves before it
  extent ids    makeinfo 7 sub-section ids (on nested extent boxes) go onto
                their headings
  identifiers   a link whose text is a dotted name with underscores
                (Command.__init__) gets that text as a code span (ruling 13)
  links         in a set rendered from Texinfo (texi2html=, no page online
                under its base URL) a link to a node outside the set points
                at the published manual instead, so it opens.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import ast
import os
import re
import sys
import textwrap
import urllib.parse

from bs4 import BeautifulSoup, NavigableString

PUBLISHED = "https://sourceware.org/gdb/download/onlinedocs/gdb.html/"

GDB_PROMPT = re.compile(r"^\((?:gdb|top-gdb)\)(?: |$)", re.M)
BACKTRACE = re.compile(r"^#\d+\s+(?:0x[0-9a-f]+ in |\w)", re.M)
C_LINE = re.compile(
    r"^\s*(?:#include\s*[<\"]|typedef\s|struct\s+\w+\s*\{|struct\s+\w+\s*$|union\s|enum\s+\w*\s*\{|"
    r"(?:static\s+|extern\s+|const\s+|unsigned\s+|signed\s+)*(?:void|int|char|long|short|float|double|bool|"
    r"size_t|const_int|intptr|\w+_t)\b[\s*&]*\w+\s*(?:\(|\[|=|;|,)|/\*|template\s*<|class\s+\w+\s*$|"
    r"class\s+\w+\s*:\s*public|\{\s*$|\};?\s*$|\w+\s+\w+\s*\(\s*\d+\s*\)\s*;)")
CPP_HINT = re.compile(r"\btemplate\s*<|\bclass\s+\w+\s*(?:$|:)|::|\bpublic:|\bprivate:|&\s*\w+\s*=|"
                      r"\w+\s+\w+\(\d+\);|\bint\s*&")
PY_HINT = re.compile(r"^\s*(?:def |class \w+\s*(?:\(|:)|import |from \S+ import |@\w|return\b|"
                     r"print\s*\(|for \w+ in |if .*:$|with .*:$|try:|except\b)|\bgdb\.\w|^\s*\w+(?:\.\w+)*\s*=\s*\S",
                     re.M)


def _parses(src):
    try:
        ast.parse(textwrap.dedent(src))
        return True
    except (SyntaxError, ValueError):
        return False


def classify(text):
    """The fence language of one example's text."""
    body = text.strip("\n")
    first = body.lstrip().split("\n", 1)[0]
    if GDB_PROMPT.search(body) or first.startswith(("-echo", "(gdb)")):
        return "console"
    if BACKTRACE.search(body) and BACKTRACE.match(body.lstrip()):
        return "text"
    if re.match(r"^\s*\$ \S", body):
        return "console"     # a shell session: "$ gdb --args ls *.c"
    if re.match(r"^\s*<(?:[!?]|[A-Za-z][\w:-]*[\s>/])", body) and re.search(r"</|/>|<!", body):
        return "xml"         # target descriptions, memory maps, their DTDs
    if re.match(r"^\s*(?:scheme@\(|\((?:define|use-modules|let|lambda|display)\b)", body):
        return "scheme"      # the Guile API's examples
    if re.match(r"^\s*(?:gdb|gdbserver|gcore|gstack|gdb-add-index|objcopy|objdump|readelf|strip|nm|gcc|cc|"
                r"make|cd|\./configure|configure|ld|as|eu-\w+|debuginfod\S*|export|env|ulimit)"
                r"(?: |$)", body) and not GDB_PROMPT.search(body):
        return "sh"          # commands typed at a shell
    lines = [l for l in body.split("\n") if l.strip()]
    clines = [l for l in lines if C_LINE.match(l)]
    if lines and not PY_HINT.search(body) and len(clines) * 2 >= len(lines):
        return "cpp" if CPP_HINT.search(body) else "c"
    if re.match(r"(?m)^\s*(?:class \w+\s*$|template\s*<)", body) and re.search(r"^\s*\{\s*$", body, re.M):
        return "cpp"
    if re.match(r"^\s*#include\s*[<\"]", body) or \
            re.search(r"(?m)^(?:int|void|static\s+\w+)\s*\n\w+\s*\([^)]*\)\s*\n\{", body):
        return "c"     # a GNU-style C function definition
    # "frame: main, args: scalars" parses as a string expression; the output
    # of a call is not source
    if re.fullmatch(r"\s*\"[^\"\n]*\"\s*", body):
        return "text"
    if _parses(body):
        if PY_HINT.search(body) or re.search(r"\w\s*\(.*\)", body):
            return "python"
        return "text"
    # Python 2 print statements of an older manual: print gdb.x (...)
    if re.match(r"^\s*print \S", body) and re.search(r"\bgdb\.\w+\s*\(", body):
        return "python"
    # skeletons: "class X (gdb.Command)" without its colon, "..." bodies
    if re.search(r"^\s*(?:def \w+\s*\(|class \w+\s*\(|import \w|from \w[\w.]* import |"
                 r"(?:with|for|if|while) .*:\s*$)", body, re.M):
        return "python"
    return "text"


def mark_definitions(soup):
    """makeinfo 5/6.0 definitions whose category starts in lower case."""
    for dl in soup.find_all("dl"):
        if dl.get("class") or dl.get("compact") is not None:
            continue
        dts = dl.find_all("dt", recursive=False)
        if not dts:
            continue
        ok = True
        for dt in dts:
            strong = dt.find("strong", recursive=False)
            first = None
            for c in dt.children:
                if isinstance(c, NavigableString) and c.strip():
                    first = c
                    break
                if getattr(c, "name", None) in ("strong",):
                    break
            # "class: ", "Method on type_printer: ", "Instance Variable of
            # type_printer: " (an underscore the capital-letter rule misses)
            if strong is None or first is None or not re.match(r"^\s*[A-Za-z][\w ]*:\s+$", str(first)) \
                    or re.match(r"^\s*[A-Z][A-Za-z]*(?: [A-Za-z]+){0,3}:\s+$", str(first)):
                ok = False
                break
        if not ok:
            continue
        dl["class"] = ["def"]
        for dt in dts:
            for c in dt.children:
                if isinstance(c, NavigableString) and c.strip():
                    span = soup.new_tag("span")
                    span["class"] = ["category-def"]
                    span.string = str(c).strip() + " "
                    c.replace_with(span)
                    break


def cplusplus(soup):
    for t in soup.find_all(["tt", "code"]):
        if t.get_text() != "++" or t.find_parent("pre") is not None:
            continue
        if t.name == "code" and "t" not in (t.get("class") or []):
            continue
        prev = t.previous_sibling
        if isinstance(prev, NavigableString) and str(prev).endswith("C"):
            t.replace_with(NavigableString("++"))
    soup.smooth()


def _shown(pre):
    """A <pre>'s text as a browser shows it: a newline right after the start
    tag is not part of it."""
    t = pre.get_text()
    return t[1:] if t.startswith("\n") else t


EXAMPLE_BOX = re.compile(r"^(?:small)?(?:example|lisp|display|format)$")


def merge_groups(soup):
    """One @example is one block. makeinfo splits an example holding @group
    sections into a <pre> per group, with a <pre> of blank lines between
    them (5/6: all inside div.smallexample; 7: div.group boxes inside
    div.example); they become one <pre> with the text a reader sees."""
    for box in soup.find_all("div"):
        if box.attrs is None or box.parent is None:
            continue     # removed with an earlier example's empty group box
        if not any(EXAMPLE_BOX.match(c) for c in (box.get("class") or [])):
            continue
        if box.find_parent("div", class_=lambda c: c and any(EXAMPLE_BOX.match(x) for x in
                                                              (c if isinstance(c, list) else [c]))):
            continue
        pres = box.find_all("pre")
        if len(pres) < 2:
            continue
        text = "".join(_shown(p) for p in pres)
        first = pres[0]
        first.clear()
        first.append(NavigableString(text))
        for p in pres[1:]:
            parent = p.parent
            p.decompose()
            if parent is not None and parent is not box and parent.name == "div" and \
                    not parent.get_text(strip=True) and parent.find("pre") is None:
                parent.decompose()


def examples(soup):
    # (ruling 7: the <pre>s makeinfo splits an @group example into stay
    # separate fences; merge_groups is kept for reference, not called)
    for pre in soup.find_all("pre"):
        kids = [k for k in pre.children if not (isinstance(k, NavigableString) and not k.strip())]
        if len(kids) == 1 and getattr(kids[0], "name", None) == "code" and \
                any(c.startswith("language-") for c in (kids[0].get("class") or [])):
            continue
        # (a <pre> holding <code>/<var> pieces, "$<var>packet-data</var>#...",
        # is one block of its text all the same)
        text = _shown(pre)
        lang = classify(text)
        code = soup.new_tag("code")
        code["class"] = ["language-" + lang]
        code.string = text
        pre.clear()
        pre.append(code)


def set_pages(version):
    """The node files of the release's sets (gdb-python-<v>, gdb-manual-<v>
    index.tsv), or None."""
    root = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    out = set()
    # the Python API set and the whole manual of the same release (they
    # share these pages): a node of either is a page of the library
    for name in ("gdb-python-", "gdb-manual-"):
        try:
            with open(os.path.join(root, name + version, "index.tsv"), encoding="utf-8") as fh:
                out |= {l.rstrip("\n").split("\t")[-1].rsplit("/", 1)[-1] for l in fh if "\t" in l}
        except OSError:
            pass
    return out or None


def outside_links(soup, url, version):
    if url.startswith(PUBLISHED):
        return
    pages = set_pages(version)
    if not pages:
        return
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if re.match(r"^[a-z]+:", href) or href.startswith("#"):
            continue
        page, _, frag = href.partition("#")
        if page and "/" not in page and page.endswith(".html") and page not in pages:
            a["href"] = PUBLISHED + page + ("#" + frag if frag else "")


def footnotes5(soup):
    """makeinfo 5/6.0 footnotes in the shape the texinfo prefilter reads
    (6.8/7): the note's <a name="FOOTn"> gets id="FOOTn", the reference
    <a name="DOCFn" href="#FOOTn"><sup>n</sup></a> becomes
    <a class="footnote" id="DOCFn" href="#FOOTn">(n)</a>."""
    for a in soup.find_all("a", attrs={"name": re.compile(r"^FOOT\d+$")}):
        if not a.get("id"):
            a["id"] = a["name"]
            del a["name"]
    for a in soup.find_all("a", href=re.compile(r"^#FOOT\d+$")):
        if "footnote" in (a.get("class") or []):
            continue
        sup = a.find("sup")
        if sup is None:
            continue
        if a.get("name") and not a.get("id"):
            a["id"] = a["name"]
            del a["name"]
        a["class"] = ["footnote"]
        a.string = "(%s)" % sup.get_text(strip=True)


IDENT_LINK = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$")


def identifier_links(soup):
    """Ruling 13: a link whose whole text is a dotted Python name that
    markdown would have to escape (Command.__init__) shows it as code, so
    the page and :DocsGrep read `Command.__init__`, not Command.\\_\\_init..."""
    for a in soup.find_all("a", href=True):
        if a.find(True) is not None or a.find_parent(["code", "pre", "h1", "h2", "h3", "h4", "h5", "h6"]):
            continue
        t = a.get_text()
        if "_" in t and IDENT_LINK.match(t):
            code = soup.new_tag("code")
            code.string = t
            a.clear()
            a.append(code)


def index5(soup):
    """makeinfo 5/6.0 index tables name each letter row with
    <th><a name="Concept-Index_cp_letter-A">A</a></th>; the texinfo
    prefilter turns a letter row into a heading when the <th> carries the id
    (6.8/7), so the "Jump to:" strip's links had nothing to land on."""
    for th in soup.find_all("th"):
        a = th.find("a", attrs={"name": re.compile(r"_(?:letter|symbol)-")})
        if a is not None and not th.get("id"):
            th["id"] = a["name"]
            a.unwrap()


def pre_anchors(soup):
    """An anchor inside an example (@anchor{A code overlay} in the overlay
    diagram) cannot be recorded inside a fence: it moves to just before the
    <pre>, so a link to it lands on the example."""
    for pre in soup.find_all("pre"):
        for a in pre.find_all("a"):
            ident = a.get("id") or a.get("name")
            if ident and not a.get("href") and not a.get_text(strip=True):
                a.extract()
                mark = soup.new_tag("a")
                mark["id"] = ident
                pre.insert_before(mark)


def extent_ids(soup):
    """makeinfo 7 gives a node's sub-sections (a @subsubsection with no
    node of its own) their ids on further <div class="...-level-extent"
    id=...> boxes, siblings of the node's own; the id goes onto the box's
    heading (the Table of Contents links to them: DLL-Name-Prefixes)."""
    boxes = soup.select("div[id][class*=-level-extent]")
    for box in boxes[1:]:
        h = box.find(re.compile(r"^h[1-6]$"))
        if h is None:
            continue
        if not h.get("id"):
            h["id"] = box["id"]
        elif h["id"] != box["id"]:
            mark = soup.new_tag("a")
            mark["id"] = box["id"]
            h.insert(0, mark)
        del box["id"]


def no_bullet_marks(soup):
    """makeinfo 5/6.0 writes @itemize @minus (or @bullet) as
    <ul class="no-bullet"> with the mark as text ("<li>- x0 through x30");
    a markdown list draws its own bullet, so the typed mark goes (else the
    page read "- \\- x0")."""
    for ul in soup.find_all("ul", class_="no-bullet"):
        for li in ul.find_all("li", recursive=False):
            first = li.contents[0] if li.contents else None
            if isinstance(first, NavigableString):
                m = re.match(r"^(\s*)(?:-|\u2022|\*)\s", str(first))
                if m:
                    first.replace_with(NavigableString(str(first)[m.end():]))


def top_contents(soup):
    """The Top node's Table of Contents (and short contents) is the
    manual's own in-article table of contents (ruling 5): the set's chapter
    and node pickers and <leader>fs are that."""
    for box in soup.select("div.contents, div.region-contents, div.shortcontents, div.region-shortcontents, "
                           "div.shortcontents-heading"):
        box.decompose()
    for h in soup.select("h2.contents-heading, h2.shortcontents-heading"):
        h.decompose()


def name_ids(soup):
    """makeinfo 5/6.0 names its anchors <a name="..."> (no id); the
    converter records ids, and an <a name> standing before a <dl compact>
    (the readline variables table) was dropped: every empty <a name> gets
    its name as its id too."""
    for a in soup.find_all("a", attrs={"name": True}):
        if not a.get("id") and not a.get("href"):
            a["id"] = a["name"]


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else ""
    version = sys.argv[2] if len(sys.argv) > 2 else ""
    soup = BeautifulSoup(sys.stdin.read(), "lxml")
    mark_definitions(soup)
    footnotes5(soup)
    name_ids(soup)
    index5(soup)
    no_bullet_marks(soup)
    top_contents(soup)
    pre_anchors(soup)
    extent_ids(soup)
    cplusplus(soup)
    identifier_links(soup)
    examples(soup)
    if version:
        outside_links(soup, url, version)
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
