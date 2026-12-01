#!/usr/bin/env python3
"""Repair pass for the GDB Python API sets (recipe opt `gdbpy=<version>`),
run before the `texinfo` prefilter (docsbuild.convert: stdin HTML -> stdout
HTML, argv[1] = page URL, argv[2] = the version).

  examples      Texinfo has no language on @smallexample, so every example
                is a bare <pre>. Each is classified from its text and becomes
                <pre><code class="language-X">, the text untouched:
                  console  a GDB session ("(gdb) ..." prompts, a python
                           block typed at the prompt, MI input)
                  python   Python source (it parses, or it is a class/def/
                           import skeleton with "..." placeholders)
                  c / cpp  C or C++ declarations of the inferior program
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
  links         in a set rendered from Texinfo (texi2html=, no page online
                under its base URL) a link to a node outside the set points
                at the published manual instead, so it opens.
"""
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
    merge_groups(soup)
    for pre in soup.find_all("pre"):
        if pre.find("code") is not None:
            continue
        text = _shown(pre)
        lang = classify(text)
        code = soup.new_tag("code")
        code["class"] = ["language-" + lang]
        code.string = text
        pre.clear()
        pre.append(code)


def set_pages(version):
    """The node files of the set (its index.tsv), or None."""
    root = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    idx = os.path.join(root, "gdb-python-" + version, "index.tsv")
    try:
        with open(idx, encoding="utf-8") as fh:
            return {l.rstrip("\n").split("\t")[-1].rsplit("/", 1)[-1] for l in fh if "\t" in l}
    except OSError:
        return None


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


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else ""
    version = sys.argv[2] if len(sys.argv) > 2 else ""
    soup = BeautifulSoup(sys.stdin.read(), "lxml")
    mark_definitions(soup)
    footnotes5(soup)
    cplusplus(soup)
    examples(soup)
    if version:
        outside_links(soup, url, version)
    sys.stdout.write(str(soup))


if __name__ == "__main__":
    main()
