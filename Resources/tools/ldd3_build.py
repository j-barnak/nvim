#!/usr/bin/env python3
"""Build Linux Device Drivers, 3rd Edition (Corbet, Rubini, Kroah-Hartman;
O'Reilly 2005, CC BY-SA 2.0) as a :Docs chapter book.

    ldd3_build.py OUT_DIR [--index URL]

The book is published as one PDF per chapter. lwn.net/Kernel/LDD3/ links the
same files, but rate-limits automated downloads; the publisher's own open
book page (https://www.oreilly.com/openbook/linuxdrive3/book/) serves them
from www.oreilly.com/catalog/linuxdrive3/book/<file>.pdf. The index page is
read for the chapter list and titles ("Chapter 1: An Introduction to Device
Drivers"); each PDF is fetched once into ~/.cache/nvim/docs-html/pdf (pdf2md's
cache, generic User-Agent, one request a second) and converted by pdf2md.py
(geometry-aware: running heads, folios, listings, footnotes) into
OUT_DIR/NNN <title>.md, then OUT_DIR/.complete is written.

Left out on purpose: the title pages, the printed table of contents and the
index (they point at printed page numbers the chapter files do not have).
The license page is kept, first, because the CC BY-SA terms travel with the
copy.

docsbuild.py builds it into staging and promotes it like every book
(BOOK_BUILDERS["ldd3"]); run it by hand only with a scratch OUT_DIR.
"""
import html
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pdf2md  # noqa: E402

INDEX = "https://www.oreilly.com/openbook/linuxdrive3/book/"
UA = "Mozilla/5.0 (X11; Linux x86_64) docs-mirror/1.0"
SKIP = {"TITLE.pdf", "ldr3TOC.fm.pdf", "ldr3IX.fm.pdf"}


def chapters(index_url):
    r = subprocess.run(["curl", "-fsSL", "--compressed", "--max-time", "60", "-A", UA, index_url],
                       capture_output=True)
    if r.returncode != 0:
        raise SystemExit("ldd3_build: index fetch failed: %s" % r.stderr.decode("utf-8", "replace")[:200])
    page = r.stdout.decode("utf-8", "replace")
    out = []
    for href, label in re.findall(r'<a [^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', page, re.I | re.S):
        fn = href.rsplit("/", 1)[-1]
        if fn in SKIP:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", label))
        title = re.sub(r"\s+", " ", title).strip()
        url = href if href.startswith("http") else "https://www.oreilly.com" + href
        out.append((title, url))
    # the license first, then the book in order
    out.sort(key=lambda t: 0 if "COPYRIGHT" in t[1] else 1)
    return out


def main():
    a = sys.argv[1:]
    if not a:
        sys.stderr.write(__doc__)
        return 2
    out_dir = a[0]
    index = a[a.index("--index") + 1] if "--index" in a else INDEX
    chs = chapters(index)
    if len(chs) < 18:
        sys.stderr.write("ldd3_build: only %d chapters listed on %s\n" % (len(chs), index))
        return 1
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if re.match(r"^\d{3} .*\.md$", f):
            os.remove(os.path.join(out_dir, f))
    n = 0
    for title, url in chs:
        cached = os.path.join(pdf2md.PDFCACHE, __import__("hashlib").sha256(url.encode()).hexdigest() + ".pdf")
        fresh = not os.path.exists(cached)
        pdf = pdf2md.fetch_pdf(url)
        if fresh:
            time.sleep(1.0)
        if not pdf:
            sys.stderr.write("ldd3_build: fetch failed: %s\n" % url)
            return 1
        name = title.replace("/", "-")
        if "COPYRIGHT" in url:
            name = "License and Copyright"
        md = pdf2md.page(pdf, title=name, url=url)
        n += 1
        with open(os.path.join(out_dir, "%03d %s.md" % (n, name[:140])), "w", encoding="utf-8") as fh:
            fh.write(md.rstrip("\n") + "\n")
        sys.stderr.write("ldd3_build: %03d %s (%d lines)\n" % (n, name, md.count("\n")))
    open(os.path.join(out_dir, ".complete"), "w").close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
