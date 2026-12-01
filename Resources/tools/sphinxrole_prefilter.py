#!/usr/bin/env python3
"""Prefilter for the `sphinxrole` opt: an RST role the site itself printed
literally. antsibull-docs copies a plugin's short description into the page
title and the collection's plugin list as written in the plugin's source,
so "Sort an iterable using Python's :func:`sorted`." reaches the reader with
the role unrendered (docs.ansible.com shows it that way). Sphinx would have
rendered the role as inline code (a function with its "()"), and that is
what it becomes here: <code>sorted()</code>, <code>defined()</code>;
:class:/:mod:/:data:/:attr:/:meth:/:exc:/:obj:/:const: likewise, without the
parentheses except for :meth:. Only text outside <code>/<pre> is touched.

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import re

import prefilter_common as P
from bs4 import NavigableString

# (a role the site cut off at a sentence end, ":func:`itertools." in a
# short description, is closed at the end of its text)
ROLE = re.compile(r":(?:py:)?(func|meth|class|mod|data|attr|exc|obj|const):`~?([^`<>]+?)(?:`|(?=\.?$))")

s = P.read()
for t in list(s.find_all(string=ROLE)):
    if t.find_parent(["code", "pre", "script", "style", "title"]) is not None:
        continue
    text, pos, parts = str(t), 0, []
    for m in ROLE.finditer(text):
        parts.append(NavigableString(text[pos:m.start()]))
        c = s.new_tag("code")
        name = m.group(2).strip().rstrip(".")
        closed = m.group(0).endswith("`")
        c.string = name + ("()" if closed and m.group(1) in ("func", "meth") and not name.endswith(")") else "")
        parts.append(c)
        pos = m.end()
    parts.append(NavigableString(text[pos:]))
    for p in parts:
        t.insert_before(p)
    t.extract()
P.write(s)
