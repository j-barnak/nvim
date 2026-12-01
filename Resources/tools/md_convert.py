#!/usr/bin/env python3
"""Convert a stored POD or MediaWiki page to the viewer's markdown.

    md_convert.py pod|mediawiki|mkdocs FILE
                                          markdown on stdout (exit 1, nothing
                                          on stdout, when a stage failed)

The viewer (lua/config/docs.lua M._conv_argv) runs this for files of a git
clone whose format pandoc alone cannot give it the way every other page
looks:

  pod        Xen's man pages (docs/man/*.pod, and the xl ones that are
             *.pod.in templates with @XEN_CONFIG_DIR@ style placeholders).
             perl's core Pod::Simple::XHTML -> pandoc -f html (no
             pod2markdown needed);
  mediawiki  GitHub wikis that keep pages in MediaWiki syntax (EDK II: 190
             of its 370 pages) -> pandoc -f mediawiki;
  mkdocs     markdown written for MkDocs (ebpf-docs): mkdocs_md.py's
             pre-pass only (comments, icon shortcodes, admonitions, tabs);
             it stays markdown and skips the HTML clean pass below.

Then the same clean pass and normaliser as every web page (webextract.py
clean, mdnorm.normalise): link titles go, escapes are tidied, code is fenced.
Run with cwd = the file's directory (relative links resolve there).
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEBEXTRACT = os.path.join(HERE, "webextract.py")
sys.path.insert(0, HERE)
try:
    import mdnorm  # noqa: E402
except Exception:  # optional polish; never fail the page for it
    mdnorm = None

POD = ("my $p = Pod::Simple::XHTML->new; $p->html_header(''); $p->html_footer('');"
       " $p->output_fh(*STDOUT); $p->parse_file($ARGV[0])")
PANDOC = ["pandoc", "-t", "gfm-raw_html", "--wrap=none"]


def run(argv, data=None):
    r = subprocess.run(argv, input=data, capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("%s: %s" % (argv[0], r.stderr.decode("utf-8", "replace")[:500]))
    return r.stdout


def convert(fmt, path):
    if fmt == "mkdocs":
        # markdown already: the mkdocs pre-pass alone; the viewer's own
        # markdown clean pass runs on the result like on any .md page
        import mkdocs_md
        with open(path, encoding="utf-8", errors="replace") as fh:
            return mkdocs_md.convert(fh.read())
    if fmt == "pod":
        html = run(["perl", "-MPod::Simple::XHTML", "-e", POD, path])
        md = run(PANDOC + ["-f", "html"], html)
    elif fmt == "mediawiki":
        md = run(PANDOC + ["-f", "mediawiki", path])
    else:
        raise RuntimeError("unknown format %r" % fmt)
    md = run([sys.executable, WEBEXTRACT, "clean", "", ""], md).decode("utf-8", "replace")
    if mdnorm is not None:
        try:
            md, _rep = mdnorm.normalise(md)
        except Exception:
            pass
    return md


def main():
    if len(sys.argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    try:
        md = convert(sys.argv[1], sys.argv[2])
    except Exception as e:
        sys.stderr.write("md_convert: %s\n" % e)
        return 1
    if not md.strip():
        return 1
    sys.stdout.write(md.rstrip("\n") + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
