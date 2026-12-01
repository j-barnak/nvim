#!/usr/bin/env python3
"""Prefilter for the `sdman` opt (selector `div.refentry`): a systemd manual
page as freedesktop.org publishes it (systemd's own DocBook XSL build,
www.freedesktop.org/software/systemd/man/latest/<page>.html).

  title      the page's name is only in <title> (the masthead above
             div.refentry is "Index · Directives  systemd NNN"): it becomes
             the article's <h1>, so the page opens with what it is and the
             "Name" / "Synopsis" / "Description" h2s sit under it.
  links      every cross reference is written "systemd.unit.html#" (an
             empty fragment): the bare page address.
  listings   pre.programlisting declares no language. A listing that opens
             with a [Section] header is a unit / .conf / .network file
             (ini); one whose lines are "$ command" / "# command" prompts is
             a terminal session (console); anything else stays a bare
             <pre> (C, D-Bus introspection, output).

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import re

import prefilter_common as P

s = P.read()
art = s.select_one("div.refentry")
t = s.find("title")
if art is not None and t is not None and t.get_text().strip() and art.find("h1") is None:
    h1 = s.new_tag("h1")
    h1.string = t.get_text().strip()
    art.insert(0, h1)

for a in s.find_all("a", href=True):
    if a["href"].endswith("#") and len(a["href"]) > 1:
        a["href"] = a["href"][:-1]

# systemd.directives(7): 7,000 one-line entries "a directive, the pages that
# document it". As a definition list each is a term line plus a paragraph of
# links; as the site reads, it is one line per directive: a bullet holding
# the term (with its id, so the page's own #Restart= links land) and the
# pages, "`Restart=` — systemd.service(5)".
if P.url().rstrip("/").endswith("/systemd.directives.html") and art is not None:
    for dl in art.find_all("dl"):
        ul = s.new_tag("ul")
        for dt in dl.find_all("dt", recursive=False):
            dd = dt.find_next_sibling("dd")
            li = s.new_tag("li")
            if dt.get("id"):
                li["id"] = dt["id"]
            for a in dt.select("a.headerlink"):
                a.decompose()
            for k in list(dt.children):
                li.append(k.extract())
            if dd is not None:
                li.append(" — ")
                for p in dd.find_all("p"):
                    for k in list(p.children):
                        li.append(k.extract())
            ul.append(li)
        dl.replace_with(ul)

# A term that is a whole macro call (sd-bus's "SD_BUS_PARAM(name)") is a term
# of its list, not an API signature: bold, so it does not read as one.
for dt in s.select("div.variablelist dt"):
    txt = dt.get_text(" ", strip=True).replace("¶", "").strip()
    if re.search(r"\w\(.*\)$", txt):
        b = s.new_tag("strong")
        for k in list(dt.children):
            if getattr(k, "name", None) == "a" and "headerlink" in (k.get("class") or []):
                k.decompose()
                continue
            b.append(k.extract())
        dt.append(b)

for pre in s.select("pre.programlisting, pre.screen"):
    if pre.find_parent("pre") is not None:
        continue
    text = pre.get_text()
    lines = [l for l in text.split("\n") if l.strip()]
    lang = ""
    if lines and re.match(r"\s*\[[A-Za-z][A-Za-z0-9 _-]*\]\s*$", lines[0]):
        lang = "ini"
    elif lines and re.match(r"\s*[$#] \S", lines[0]):
        lang = "console"
    pre.replace_with(P.code(s, text, lang))

P.write(s)
