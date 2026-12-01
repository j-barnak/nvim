#!/usr/bin/env python3
"""Prefilter for the `nasm` opt (selector `div.contents`): a page of the NASM
manual as nasmdoc (NASM's own Perl generator, doc/rdsrc.pl) writes it, one
page per chapter / appendix (nasm01.html .. nasm14.html, nasmaa.html ..),
plus the index (nasmix.html). The table of contents (nasm00.html, the
index.html of the docs) is the set's index.tsv, not a page (ruling 5).

  chrome     nothing to do inside div.contents: the navigation bar and the
             "NASM - The Netwide Assembler / version N" title block sit
             outside it, and the pages carry no prev/next links.
  headings   the chapter / appendix title is the page's <h2 id="chapter-N">
             ("Chapter 2: Running NASM"); it becomes the <h1>, and the
             numbered sections under it move up one level with it
             (h3 "2.1. ..." -> h2, h4 "2.1.1. ..." -> h3). Their ids
             (section-2.1.1, the targets of every cross-reference) stay;
             the en space after the number becomes a plain space.
  listings   every listing is a bare <pre>. It is fenced with a language:
             sh for command lines (nasm, ndisasm, ld, make, sh ...), c for
             the C / Pascal fragments of the mixed-language chapters, text
             for what is not source at all (diagnostics, listing-file
             output, syntax summaries, escape tables, lists of warning
             names, appendix F's instruction tables), nasm for the rest.
             The text is byte for byte the page's.
  index      nasmix.html's <li><div class=term>..</div><div class=ref>..
             </div></li> rows (term left, section links right) become a
             two-column table, Term | Sections.

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import re

import prefilter_common as P

s = P.read()
url = P.url()
box = s.select_one("div.contents") or s.body or s

# --- headings --------------------------------------------------------------
top = box.find("h2", id=re.compile(r"^(chapter|appendix)-"))
if top is not None or "index" in P.cls(box):
    for h in box.find_all(["h2", "h3", "h4", "h5", "h6"]):
        h.name = "h%d" % (int(h.name[1]) - 1)

# the en space nasmdoc puts after a heading's number ("2.1.3.&ensp;The")
# is typography, not text: a plain space, so the heading reads and searches
# as "2.1.3. The -l Option"
for h in box.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
    for t in h.find_all(string=True):
        if "\u2002" in t:
            t.replace_with(t.replace("\u2002", " "))

# --- listings --------------------------------------------------------------
SHELL = re.compile(r"^\s*(?:\$ |nasm(?:\s|$)|ndisasm\s|ld\s|sh\s|make(?:\s|$)|"
                   r"cc\s|gcc\s|tlink\s|link\s)")
C_HINT = re.compile(r"printf\s*\(|^\s*struct\s*\{|^\s*(?:void|int|char|long|"
                    r"EXCEPTION_DISPOSITION)\s+\w+\s*[(;=]|^\s*procedure\s+\w+\s*\(",
                    re.M)
TEXT_LINE = [
    re.compile(r"^\S+\.asm(?::\d+:|\(\d+\)\s*:)"),       # a diagnostic
    re.compile(r"'\w+' relocation to "),                   # a linker message
    re.compile(r"^\s*[0-9A-F]{8}\s+[0-9A-F]+\s"),          # listing / ndisasm output
    re.compile(r"^\s*\\\S+\s{2,}\S"),                      # escape table
    re.compile(r":=.*\|"),                                 # syntax summary
    re.compile(r"^\s*[a-z][a-z0-9]*(?:-[a-z0-9]+)+\s*$"),  # warning names
    re.compile(r"^\s*-O\d\s"),                             # option summary
    re.compile(r"^\s*\.\w+\s+=\s+__\w+,"),                 # Mach-O section map
    re.compile(r"^\s*[A-Z][a-z]+(?:::[A-Z][a-z]+)+\s*$"),  # Perl modules
    re.compile(r"^[0-9a-zA-Z@_]{40,}$"),                   # a character set
    re.compile(r"\(b != 0\)"),                             # an identity
]


def language(text, appendix_f):
    lines = [l for l in text.split("\n") if l.strip()]
    if not lines:
        return ""
    if appendix_f:
        return "text"           # the instruction tables
    if all(SHELL.match(l) for l in lines):
        return "sh"
    if lines[0].lstrip().startswith("ndisasm "):
        return "text"           # a command with its output
    if any(p.search(l) for l in lines for p in TEXT_LINE):
        return "text"
    if all(re.match(r"\s*(?:[A-Z]{2,3}/[A-Z]{2,3}|[A-Z0-9]{2,4}(?:-[A-Z0-9]+)?)\s*(?:,|$)",
                    l) for l in lines):
        return "text"           # a register list
    if C_HINT.search(text):
        return "pascal" if re.search(r"^\s*procedure\s", text, re.M) else "c"
    return "nasm"


appendix_f = box.find(id="appendix-F") is not None
for pre in box.find_all("pre"):
    text = pre.get_text()
    if text.startswith("\n"):
        text = text[1:]         # the newline HTML drops after <pre>
    pre.replace_with(P.code(s, text, language(text, appendix_f), node=pre))

# --- the index -------------------------------------------------------------
if "index" in P.cls(box):
    for ul in box.find_all("ul", recursive=False):
        table = s.new_tag("table")
        thead = s.new_tag("thead")
        tr = s.new_tag("tr")
        for label in ("Term", "Sections"):
            th = s.new_tag("th")
            th.string = label
            tr.append(th)
        thead.append(tr)
        table.append(thead)
        tbody = s.new_tag("tbody")
        for li in ul.find_all("li", recursive=False):
            term = li.find("div", class_="term")
            ref = li.find("div", class_="ref")
            row = s.new_tag("tr")
            for part in (term, ref):
                td = s.new_tag("td")
                if part is not None:
                    for c in list(part.contents):
                        td.append(c.extract())
                row.append(td)
            tbody.append(row)
        table.append(tbody)
        ul.replace_with(table)

P.write(s)
