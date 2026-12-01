#!/usr/bin/env python3
"""Prefilter for the `man7` opt (selector `body`): a man7.org manual page.
webextract's own man7 opt removes the masthead, search box, navigation and
section-index tables and the hit counter; this adds what it leaves:

  headings   every <h2> ends in a "top" link back to the page head
             (<a href="#top_of_page">) behind a run of &nbsp;: both go.
  rules      hr.nav-end above the title and hr.start-footer /
             hr.end-footer around the colophon are page furniture.
  see-also   the "Pages that refer to this page" list pads each comma with
             &nbsp;: plain ", " separators.
The manual text itself stays in its <pre> sections, byte for byte.

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re

import prefilter_common as P
from bs4 import NavigableString

s = P.read()
NB = chr(0xA0)

# the unclassed rule that closes the page sits right above the footer's own
for hr in s.select("hr.start-footer"):
    prev = hr.find_previous_sibling()
    if prev is not None and prev.name == "hr" and not prev.get("class"):
        prev.decompose()
P.drop(s, "hr.nav-end, hr.start-footer, hr.end-footer, a[href='#top_of_page'], "
          "a.top-link")
for h in s.find_all(["h1", "h2", "h3"]):
    for t in list(h.find_all(string=True)):
        new = str(t).replace(NB, " ")
        if new != str(t):
            t.replace_with(NavigableString(new))
    last = h.contents[-1] if h.contents else None
    while isinstance(last, NavigableString) and not str(last).strip():
        last.extract()
        last = h.contents[-1] if h.contents else None
    if isinstance(last, NavigableString):
        last.replace_with(NavigableString(str(last).rstrip()))

for p in s.find_all("p"):
    if p.find_parent("pre") is not None or NB not in p.get_text():
        continue
    if not p.get_text().lstrip().startswith("Pages that refer"):
        continue
    for t in list(p.find_all(string=True)):
        new = re.sub(r"[ " + NB + r"]*" + NB + r"[ " + NB + r"]*", " ", str(t))
        if new != str(t):
            t.replace_with(NavigableString(new))

P.write(s)
