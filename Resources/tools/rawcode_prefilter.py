#!/usr/bin/env python3
"""Prefilter for the `rawcode` opt (selector `body`): a page that is not
HTML at all but a raw source file (a technique's .c file on
raw.githubusercontent.com) or a plain-text document (glibc's NEWS). The
fetched text arrives on stdin as is; it leaves as the plain HTML webextract
and pandoc already convert:

  rawcode=LANG   the whole file as one listing, <pre><code class=
                 "language-LANG">, byte for byte (ruling 7)
  rawcode=news   a GNU NEWS file: every "Version X.Y" line (a release's
                 header, flush left, followed by its body) becomes an <h2>
                 with id "version-X.Y", and each release's text a bare
                 <pre> under it (the file is laid out in 80 columns with
                 its own bullets and indentation; reflowing it would lose
                 that); the preamble before the first release stays a <pre>
                 at the top.

stdin text -> stdout HTML; argv[1] page URL, argv[2] the opt's value.
"""
import html
import re
import sys

text = sys.stdin.read().replace("\r\n", "\n")
mode = sys.argv[2] if len(sys.argv) > 2 else ""


def pre(t, lang=""):
    t = re.sub(r"\A(?:[ \t]*\n)+", "", t)
    t = re.sub(r"(?:\n[ \t]*)*\Z", "", t) + "\n"
    body = html.escape(t, quote=False)
    if lang:
        return '<pre><code class="language-%s">%s</code></pre>' % (html.escape(lang), body)
    return "<pre>%s</pre>" % body


out = ["<html><body>"]
if mode == "news":
    parts = re.split(r"(?m)^(Version \d+\.\d+(?:\.\d+)?)[ \t]*\n", text)
    if parts[0].strip():
        out.append(pre(parts[0]))
    for i in range(1, len(parts), 2):
        ver = parts[i].split()[1]
        out.append('<h2 id="version-%s">%s</h2>' % (ver, html.escape(parts[i])))
        if parts[i + 1].strip():
            out.append(pre(parts[i + 1]))
else:
    out.append(pre(text, mode))
out.append("</body></html>")
sys.stdout.write("\n".join(out))
