#!/usr/bin/env python3
"""Build the frozen book books/books-security/linternals-sam4k.

    python3 sam4k_build.py [<out-dir>] [--max-asset 512k] [--refresh]

Replaces the old two-step recipe (a browser capture run by hand through
webextract.py + pandoc, then `mdrepo_build.py linternals-sam4k` in attach
mode), which could not be reproduced because the capture was never kept.

Sources, all cached by docsbuild.fetch under ~/.cache/nvim/docs-html:

  posts    the Ghost-era HTML of each post, from the Wayback Machine's
           unmodified (`id_`) capture.  The live site moved to Hugo and the
           move flattened the markup: no <sup> ("2^64 bytes" reads "264
           bytes"), no <figcaption>, chroma's guessed languages.  The Ghost
           markup is what the author wrote, so it is the source of record.
  index    the live "Linternals" page (a plain list under Hugo; a wall of
           bookmark cards under Ghost).
  images   sam4k.com/content/images/... (same paths on the live site).
  slides   the two talk decks (PDF), cached under docs-html/pdf/.

Pipeline per post: docsbuild.convert with the `sam4k` opt, i.e.
sam4k_prefilter.py -> webextract content -> pandoc -> webextract clean ->
mdnorm; then, here:

  footnotes  the site numbers its notes per section and prints the marker as
             "[1]", often as a link to the source.  That form is kept:
             "[[1]](url)" when linked, "[1]" otherwise (never "\\[1\\]").
  images     copied to media/<sha1>.<ext> when no larger than --max-asset
             (default 512k: the diagrams and screenshots, plus the few small
             GIFs).  A larger one (the animated reaction GIFs: 96 MiB in all)
             leaves a trace instead, "*Image:* [name](url)" (ruling 6).
  links      a link to another post that is a chapter of this book points at
             the chapter file.

Slide decks: one "## title" section per slide (consecutive builds of one
slide folded into the last), bullets as lists, diagram slides as a text block
with the page layout preserved.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild  # noqa: E402
import mdrepo_polish  # noqa: E402

try:
    import mdnorm  # noqa: E402
except Exception:  # pragma: no cover
    mdnorm = None

SITE = "https://sam4k.com/"
WAYBACK = "https://web.archive.org/web/2024id_/"
DEFAULT_OUT = os.path.normpath(os.path.join(
    HERE, "..", "docs", "books", "books-security", "linternals-sam4k"))
PDFCACHE = os.path.join(docsbuild.HTMLCACHE, "pdf")

# (file name, kind, source)
CHAPTERS = [
    ("001 Linternals - Series Index.md", "live", "linternals"),
    ("002 The (Modern) Boot Process [0x01].md", "post", "linternals-the-modern-boot-process-part-1"),
    ("003 The (Modern) Boot Process [0x02].md", "post", "linternals-the-modern-boot-process-part-2"),
    ("004 Introducing Virtual Memory.md", "post", "linternals-virtual-memory-part-1"),
    ("005 The User Virtual Address Space.md", "post", "linternals-virtual-memory-0x02"),
    ("006 Exploring The mm Subsystem via mmap [0x01].md", "post", "linternals-exploring-the-mm-subsystem-part-1"),
    ("007 Exploring The mm Subsystem via mmap [0x02].md", "post", "linternals-exploring-the-mm-subsystem-part-2"),
    ("008 Exploring Linux's New Random Kmalloc Caches.md", "post", "exploring-linux-random-kmalloc-caches"),
    ("009 Kernel Exploitation Techniques - modprobe_path.md", "post", "like-techniques-modprobe_path"),
    ("010 Kernel Exploitation Techniques - Turning The (Page) Tables.md", "post", "page-table-kernel-exploitation"),
    ("011 No Tux Given (slides).md", "slides",
     ("sam4k-no_tux_given.pdf", "https://sam4k.com/content/files/2024/01/no_tux_given.pdf",
      "No Tux Given: Diving Into Contemporary Linux Kernel Exploitation (slides)")),
    ("012 So You Wanna Find Bugs In The Kernel (slides).md", "slides",
     ("sam4k-so_you_wanna_find_bugs.pdf",
      "https://github.com/sam4k/talk-slides/raw/main/so_you_wanna_find_bugs_in_the_linux_kernel.pdf",
      "So You Wanna Find Bugs In The Linux Kernel? (slides)")),
]


def quote(name):
    return urllib.parse.quote(name, safe="")


# ── posts ───────────────────────────────────────────────────────────────

FN_LINK = re.compile(r"(?<![\[!\\])\[(\d+)\]\(((?:https?:|#)[^)\s]*)\)")
FN_ESC = re.compile(r"\\\[(\d+)\\\]")
IMAGE = re.compile(r"!\[([^\]]*)\]\((https?://[^)\s]+)\)")


def outside_code(text, fn):
    """Apply fn to the prose of `text`: not fenced blocks, not code spans."""
    out, fence = [], None
    for line in text.split("\n"):
        s = line.lstrip()
        m = re.match(r"(`{3,}|~{3,})", s)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not s[len(m.group(1)):].strip():
                fence = None
            out.append(line)
            continue
        if m:
            fence = m.group(1)
            out.append(line)
            continue
        parts = re.split(r"(`+[^`\n]*`+)", line)
        out.append("".join(p if i % 2 else fn(p) for i, p in enumerate(parts)))
    return "\n".join(out)


def footnote_form(md):
    def fix(seg):
        seg = FN_LINK.sub(r"[[\1]](\2)", seg)
        return FN_ESC.sub(r"[\1]", seg)
    return outside_code(md, fix)


def image_size(url, sizes):
    if url not in sizes:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": docsbuild.UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                sizes[url] = int(r.headers.get("Content-Length") or -1)
        except Exception as e:  # dead upstream image
            docsbuild.log("  ! HEAD %s: %s" % (url, e))
            sizes[url] = -2
    return sizes[url]


def images(md, out_dir, cap, sizes, stats):
    media = os.path.join(out_dir, "media")

    def one(m):
        alt, url = m.group(1), m.group(2)
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
        n = image_size(url, sizes)
        if n == -2:
            stats["dead"] += 1
            return "*Image:* [%s](%s)" % (name, url)
        if n > cap:
            stats["traced"] += 1
            return "*Image:* [%s](%s)" % (name, url)
        data, _ = docsbuild.fetch(url, binary=True)
        if len(data) > cap:
            stats["traced"] += 1
            return "*Image:* [%s](%s)" % (name, url)
        ext = os.path.splitext(name)[1].lower() or ".png"
        fn = hashlib.sha1(data).hexdigest() + ext
        os.makedirs(media, exist_ok=True)
        dst = os.path.join(media, fn)
        if not os.path.exists(dst):
            with open(dst, "wb") as fh:
                fh.write(data)
        stats["media"].add(fn)
        return "![%s](media/%s)" % (alt, fn)
    return outside_code(md, lambda seg: IMAGE.sub(one, seg))


def local_links(md, chapter_of):
    def one(m):
        slug, frag = m.group(1), m.group(2) or ""
        if slug in chapter_of:
            # heading anchors do not survive the conversion: land on the chapter
            return "](" + quote(chapter_of[slug]) + ")"
        return m.group(0)
    pat = re.compile(r"\]\(https?://sam4k\.com/([A-Za-z0-9_-]+)/?(#[^)\s]*)?\)")
    return outside_code(md, lambda seg: pat.sub(one, seg))


def build_post(kind, slug, refresh):
    url = SITE + slug + "/"
    if kind == "live":
        data, _ = docsbuild.fetch(url, refresh=refresh)
        sel = "div.single-header"
    else:
        data, _ = docsbuild.fetch(WAYBACK + url, refresh=refresh, delay=3)
        sel = "section.post-content"
    md, _ = docsbuild.convert(docsbuild.decode(data), "content", sel, url, "sam4k,abs", "")
    return footnote_form(md)


# ── slide decks ─────────────────────────────────────────────────────────

BULLET = "●○■▪•◦‣–"


def get_pdf(name, url):
    os.makedirs(PDFCACHE, exist_ok=True)
    path = os.path.join(PDFCACHE, name)
    if not os.path.exists(path) or os.path.getsize(path) < 1024:
        req = urllib.request.Request(url, headers={"User-Agent": docsbuild.UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if not data.startswith(b"%PDF"):
            raise SystemExit("not a PDF: " + url)
        with open(path, "wb") as fh:
            fh.write(data)
    return path


LIG = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
       "ﬅ": "st", "ﬆ": "st"}


def slide_pages(pdf):
    txt = subprocess.run(["pdftotext", "-layout", pdf, "-"], check=True,
                         capture_output=True).stdout.decode("utf-8", "replace")
    for k, v in LIG.items():
        txt = txt.replace(k, v)
    pages = []
    for page in txt.split("\f"):
        lines = [re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", "", l.rstrip()) for l in page.split("\n")]
        # a bullet set in a symbol font arrives as a private-use code point
        lines = [re.sub(r"^(\s*)[\ue000-\uf8ff]", "\\1\u25cf", l) for l in lines]
        lines = [re.sub(r"[\ue000-\uf8ff]", "", l).rstrip() for l in lines]
        if any(l.strip() for l in lines):
            pages.append(lines)
    return pages


def words(lines):
    return re.findall(r"\w+", " ".join(lines))


def is_diagram(body):
    """A slide whose text sits in columns (boxes, arrows, a table): two or more
    lines carry gaps of 3+ spaces between words."""
    gap = sum(1 for l in body if re.search(r"\S {3,}\S", l.strip()))
    return gap >= 2 or (gap == 1 and len([l for l in body if l.strip()]) <= 3)


def slide_body(body):
    """Markdown for one slide's lines (title already removed)."""
    body = [l for l in body]
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    if not body:
        return []
    has_glyph = any(l.strip() and l.strip()[0] in BULLET for l in body)
    if not has_glyph and is_diagram(body):
        ind = min(len(l) - len(l.lstrip()) for l in body if l.strip())
        out, blank = ["```text"], False
        for l in body:
            if not l.strip():
                blank = True
                continue
            if blank and len(out) > 1:
                out.append("")
            blank = False
            out.append(l[ind:])
        return out + ["```"]
    if has_glyph:
        return glyph_slide(body)
    # no glyphs (the deck's bullet font has no Unicode map): indentation is
    # the structure.  Flush-left lines are paragraphs, indented ones items.
    items = [(len(l) - len(l.lstrip()), l.strip()) for l in body if l.strip()]
    out = []
    base = min(i for i, _ in items)
    levels = sorted({i for i, _ in items if i > base})
    for ind, s in items:
        if ind == base:
            if out and out[-1] != "":
                out.append("")
            out += [s, ""]
        else:
            out.append("  " * levels.index(ind) + "- " + s)
    while out and out[-1] == "":
        out.pop()
    return out


def glyph_slide(body):
    """A slide with bullet glyphs.  Bullets become a list (a glyph alone on a
    line belongs to the text line under it; a line at the bullet text's own
    indent continues it).  Whatever else is on the slide - labels beside the
    bullets, a diagram under them - cannot be read as prose, so it is kept
    after the list as a text block in its page layout."""
    pre, bullets, other = [], [], []
    pend = None
    cur = None                    # text indent of the current bullet
    for l in body:
        s = l.strip()
        if not s:
            continue
        ind = len(l) - len(l.lstrip())
        side = None
        m = re.search(r"\S( {6,})\S", l[ind:])
        if m and (s[0] in BULLET or pend is not None or (cur is not None and abs(ind - cur) <= 1)):
            cut = ind + m.start(1)
            side = " " * (cut + len(m.group(1))) + l[cut + len(m.group(1)):]
            l = l[:cut]
            s = l.strip()
        if s[0] in BULLET:
            rest = s[1:].strip()
            if not rest:
                pend = ind
            else:
                bullets.append([ind, rest])
                cur = l.index(rest, ind + 1)
                pend = None
        elif pend is not None:
            bullets.append([pend, s])
            cur, pend = ind, None
        elif cur is not None and abs(ind - cur) <= 1:
            bullets[-1][1] += " " + s
        elif not bullets:
            pre.append(s)
        else:
            other.append(l)
        if side is not None:
            other.append(side)
    out = []
    for s in pre:
        out += [s, ""]
    levels = sorted({i for i, _ in bullets})
    for ind, s in bullets:
        out.append("  " * levels.index(ind) + "- " + s)
    if other:
        if len(other) == 1 and not re.search(r"\S {3,}\S", other[0].strip()):
            out += ["", other[0].strip()]
        else:
            ind = min(len(l) - len(l.lstrip()) for l in other)
            out += ["", "```text"] + [l[ind:] for l in other] + ["```"]
    while out and out[-1] == "":
        out.pop()
    return out


# Text pdftotext cannot express (a superscript loses its position).  Recorded
# here so a rebuild reproduces the repair.
SLIDE_PATCHES = [
    ("chunk size = 2order * PAGE_SIZE", "chunk size = 2^order * PAGE_SIZE"),
]


def build_slides(name, url, title):
    pages = slide_pages(get_pdf(name, url))
    slides = []
    for lines in pages:
        nz = [i for i, l in enumerate(lines) if l.strip()]
        slides.append((re.sub(r"\s+", " ", lines[nz[0]].strip()), lines[nz[0] + 1:]))
    # consecutive builds of one slide: keep the fullest (the later one when it
    # contains everything the earlier one says)
    def within(a, b):
        rest = list(b)
        for w in a:
            if w not in rest:
                return False
            rest.remove(w)
        return True
    keep = []
    for i, (t, body) in enumerate(slides):
        j, dup = i + 1, False
        while j < len(slides) and slides[j][0] == t:
            if within(words(body), words(slides[j][1])):
                dup = True
                break
            j += 1
        if not dup:
            keep.append((t, body))
    out = ["# " + title, "", "*Source:* [%s](%s)" % (url.rsplit("/", 1)[-1], url), ""]
    for i, (t, body) in enumerate(keep):
        if i == 0:
            # the title slide: its lines are the deck's name, author and venue
            rest = [re.sub(r"\s+", " ", l.strip()) for l in body if l.strip()]
            if rest:
                out += [rest[-1], ""]
            continue
        out += ["## " + t, ""]
        b = slide_body(body)
        if b:
            out += b + [""]
        elif i + 1 < len(keep) and not any(l.strip() for l in keep[i + 1][1]) or i + 1 == len(keep) \
                or keep[i + 1][0] == t or (i and keep[i - 1][0] == t):
            # a slide that is only a picture (chart, screenshot)
            out += ["*(figure-only slide)*", ""]
    md = "\n".join(out).rstrip("\n") + "\n"
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = re.sub(r"(?m)^(\d+)[.)][ \t]*(?=\S)", r"\1. ", md)
    md = re.sub(r"(?m)^(\d+\. .*)\n\n(?=\d+\. )", r"\1\n", md)
    for old, new in SLIDE_PATCHES:
        md = md.replace(old, new)
    return md


# ── driver ──────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=DEFAULT_OUT)
    ap.add_argument("--max-asset", default="512k")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    m = re.match(r"^(\d+)\s*([kKmM]?)$", a.max_asset)
    cap = int(m.group(1)) * {"": 1, "k": 1 << 10, "m": 1 << 20}[m.group(2).lower()]
    out = a.out.rstrip("/")
    if os.path.basename(out) != "linternals-sam4k":
        sys.exit("the out-dir basename must be linternals-sam4k")

    sizes_path = os.path.join(docsbuild.HTMLCACHE, "sam4k-image-sizes.json")
    try:
        sizes = json.load(open(sizes_path))
    except Exception:
        sizes = {}

    chapter_of = {src: name for name, kind, src in CHAPTERS if kind != "slides"}
    stats = {"traced": 0, "dead": 0, "media": set()}
    books = []
    tmp_media = out + "/.media.new"
    shutil.rmtree(tmp_media, ignore_errors=True)
    work = out + "/.build"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    try:
        for name, kind, src in CHAPTERS:
            if kind == "slides":
                md = build_slides(*src)
            else:
                md = build_post(kind, src, a.refresh)
                md = images(md, work, cap, sizes, stats)
                md = local_links(md, chapter_of)
            if mdnorm is not None:
                md, _ = mdnorm.normalise(md)
                md = footnote_form(md)
            # the posts skip levels (an h4 "Fancy a deeper dive?" straight
            # under an h2); nest every heading under the one before it
            if kind != "slides":
                md = mdrepo_polish.fix_headings(md)
            books.append((name, md.rstrip("\n") + "\n"))
            docsbuild.log("%s: %d lines" % (name, md.count("\n")))
        json.dump(sizes, open(sizes_path, "w"), indent=0, sort_keys=True)
        os.makedirs(out, exist_ok=True)
        for f in os.listdir(out):
            if f.endswith(".md"):
                os.remove(os.path.join(out, f))
        shutil.rmtree(os.path.join(out, "media"), ignore_errors=True)
        if os.path.isdir(os.path.join(work, "media")):
            os.rename(os.path.join(work, "media"), os.path.join(out, "media"))
        for name, md in books:
            with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
                fh.write(md)
        open(os.path.join(out, ".complete"), "w").close()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("linternals-sam4k: %d chapters, %d media files, %d oversized images left as links, %d dead"
          % (len(books), len(stats["media"]), stats["traced"], stats["dead"]))


if __name__ == "__main__":
    main()
