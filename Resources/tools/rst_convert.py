#!/usr/bin/env python3
"""Sphinx RST page -> the Markdown the :Docs viewer shows (fallback for
versions with no published build).

    rst_convert.py FILE.rst [ANC_OUT]

Pipeline: rst_prepass.py -> pandoc -f rst(+smart) -t gfm-raw_html with
rst_sphinx_filter.lua -> webextract.py clean -> mdnorm.normalise. Markdown
on stdout (one final newline); with ANC_OUT, the page's ids as
"id<TAB>line" (the .anc format of the built sites). Exit 0 on success, 1 when
pandoc or the clean pass failed (nothing on stdout then), 2 on bad usage.
"""
import difflib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rst_prepass  # noqa: E402

try:
    import mdnorm  # noqa: E402
except Exception:  # mdnorm is an optional polish; never fail the page for it
    mdnorm = None

FILTER = os.path.join(HERE, "rst_sphinx_filter.lua")
WEBEXTRACT = os.path.join(HERE, "webextract.py")


def remap(before, after, anchors):
    """Anchors numbered against `before`, carried to the same text in `after`
    (as docsbuild._remap_anchors)."""
    a, b = before.split("\n"), after.split("\n")
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    mapping = {}
    for _tag, i1, i2, j1, j2 in sm.get_opcodes():
        for k in range(i2 - i1):
            mapping[i1 + k + 1] = min(j1 + k, max(j2 - 1, j1)) + 1
    return [(i, mapping.get(n, min(n, len(b)))) for i, n in anchors]


def convert(path):
    """-> (markdown, [(id, line)]). Raises RuntimeError on failure."""
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    p = rst_prepass.Pass(path)
    rst = p.run(text)
    conf = {"highlight": p.conf["highlight"], "project": p.conf["project"],
            "default_role": p.conf["default_role"],
            "add_function_parentheses": p.conf["add_function_parentheses"],
            "manpages_url": p.conf["manpages_url"],
            "smartquotes_action": p.conf.get("smartquotes_action"),
            "src": os.path.abspath(path), "root": p.root}
    reader = "rst+smart" if p.conf.get("smartquotes", True) else "rst"
    cmd = ["pandoc", "-f", reader, "-t", "gfm-raw_html", "--wrap=none", "--preserve-tabs",
           "--lua-filter", FILTER, "-M", "rst_conf=" + json.dumps(conf)]
    r = subprocess.run(cmd, input=rst.encode("utf-8"), capture_output=True,
                       cwd=os.path.dirname(os.path.abspath(path)))
    if r.returncode != 0:
        raise RuntimeError("pandoc: " + r.stderr.decode("utf-8", "replace").strip()[:2000])
    md = r.stdout.decode("utf-8")
    fd, tmp = tempfile.mkstemp(suffix=".anc")
    os.close(fd)
    try:
        c = subprocess.run([sys.executable, WEBEXTRACT, "clean", "", "", "anc=" + tmp],
                           input=md.encode("utf-8"), capture_output=True)
        if c.returncode != 0:
            raise RuntimeError("webextract clean: " + c.stderr.decode("utf-8", "replace").strip()[:2000])
        md = c.stdout.decode("utf-8")
        with open(tmp, encoding="utf-8") as fh:
            anchors = [(l.split("\t")[0], int(l.split("\t")[1])) for l in fh if "\t" in l]
    finally:
        os.remove(tmp)
    if mdnorm is not None:
        before = md
        try:
            md, _rep = mdnorm.normalise(md)
        except Exception:
            md = before
        if anchors and md != before:
            anchors = remap(before, md, anchors)
    md = md.rstrip("\n") + "\n"
    return md, anchors


def main():
    if len(sys.argv) not in (2, 3):
        sys.stderr.write(__doc__)
        return 2
    path = sys.argv[1]
    try:
        md, anchors = convert(path)
    except (RuntimeError, OSError) as e:
        sys.stderr.write("rst_convert: %s: %s\n" % (path, e))
        return 1
    if len(sys.argv) == 3:
        with open(sys.argv[2], "w", encoding="utf-8") as fh:
            for i, n in anchors:
                fh.write("%s\t%d\n" % (i, n))
    sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
