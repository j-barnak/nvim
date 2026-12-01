"""Repair pass for CMake's Sphinx site (cmake.org/cmake/help/vX.Y/), run by
docsbuild.convert before webextract when the recipe's content opts name
`cmake` (recipe row `cmake site`). HTML on stdin, page URL in argv[1];
HTML on stdout.

Two things the generic Sphinx path gets wrong here:

  1. A `:linenos:` code block (the Importing and Exporting guide) is written by
  CMake's Pygments as `<span class="linenos">1</span><span class="w"> </span>
  include(...)`: the gutter number AND a one-space separator, the separator
  merged into the line's own indentation when it has one
  (`<span class="w">     </span>`). webextract drops the number but cannot
  know the space is gutter, so every line kept a one-space indent. When EVERY
  numbered line of a <pre> starts with such a space, that one space is
  removed; a <pre> where any numbered line does not is left alone.

  2. A labelled code block (`.. _path-compare:` above `.. code-block::
     :name: compare`) is `<div class="highlight-cmake" id="compare"><span
     id="path-compare"></span>...`: webextract records the div's id but not
     the empty span's inside it, so links to #path-compare (from
     cmake-generator-expressions(7)) led nowhere. The spans are moved in
     front of the div, where they are recorded at the same line.
"""
import re
import sys

_PRE = re.compile(r"(<pre\b[^>]*>)(.*?)(</pre>)", re.S)
_NUM = re.compile(r'<span class="linenos">[^<]*</span>')
_SEP = re.compile(r'(<span class="linenos">[^<]*</span>)<span class="w"> ([^<]*)</span>')


def fix_pre(m):
    body = m.group(2)
    n = len(_NUM.findall(body))
    if n == 0 or len(_SEP.findall(body)) != n:
        return m.group(0)
    body = _SEP.sub(lambda s: s.group(1) + ('<span class="w">%s</span>' % s.group(2) if s.group(2) else ""), body)
    return m.group(1) + body + m.group(3)


_LABELLED = re.compile(r'(<div class="highlight-[^"]*" id="[^"]+">)((?:<span id="[^"]+"></span>)+)')


def main():
    html = sys.stdin.read()
    html = _LABELLED.sub(r"\2\1", html)
    sys.stdout.write(_PRE.sub(fix_pre, html))


if __name__ == "__main__":
    main()
