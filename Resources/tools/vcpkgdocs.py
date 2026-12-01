"""Learn (docfx) markdown of microsoft/vcpkg-docs -> plain GFM, before pandoc.

    vcpkgdocs.py FILE [REPO-ROOT]     the pre-pass of one page, on stdout

The vcpkg documentation on learn.microsoft.com is built by docfx from the
markdown in https://github.com/microsoft/vcpkg-docs (vcpkg/**.md, ordered by
vcpkg/TOC.yml). That markdown is GFM plus docfx/Learn extensions which pandoc
would print as stray text. This pass rewrites each of them into what the
published page shows, as plain markdown, so the page then takes the normal
path of every web page (vcpkg_docs_build.py: pandoc -> HTML ->
docsbuild.convert -> webextract clean -> mdnorm):

  front matter      the YAML block (title, description, ms.* metadata) goes;
                    Learn shows none of it in the article
  [!INCLUDE [x](p)] the included file (its own front matter dropped) in place,
                    indented like the include line; its relative links,
                    :::code and :::image sources are rebased onto the page
  :::code ...:::    `language="L" source="S" [range="a-b,c"]`: a fence of
                    language L holding the file's text, byte for byte (only the
                    range's lines when one is given)
  :::image ...:::   `![alt-text](source)`; a type="complex" image's long
                    description (the lines up to :::image-end:::, a visually
                    hidden block on Learn) follows as its own paragraph
  :::zone ...:::    `::: zone pivot="shell-bash"` .. `::: zone-end`: every
                    zone is kept, labelled with its pivots' titles from
                    zone-pivot-groups.json as a bold line above it (the
                    viewer cannot switch pivots)
  :::no-loc ...:::  its text
  [!div class=...]  `> [!div class="checklist"]` / "nextstepaction": the
                    quote around the list or link goes; the list or link stays
  > [!NOTE] ...     left as it is: pandoc's gfm reader makes the callout and
                    the clean pass writes `> [!NOTE]`
  fences            info strings become the language names the viewer
                    highlights (console/sh -> bash, or powershell / bat in
                    a PowerShell-only / CMD-only zone; PowerShell/PS ->
                    powershell, CMake -> cmake, yml -> yaml, C++ -> cpp,
                    no-highlight/txt -> text); a bare fence gets a language
                    only where its text leaves no doubt (mdrepo_polish.sniff)
  links             a relative link to another page of the set stays relative
                    (".md" added when the source left it out); a link to a
                    Learn page of the set (/vcpkg/..., learn.microsoft.com/
                    [en-us/]vcpkg/...) becomes the relative path of that page;
                    every other site-relative link (/cpp/..., /azure/...) and
                    every image or file becomes its absolute Learn URL; index.yml
                    (the landing page) is index.md
Code (fenced or indented under a list item) is never rewritten.
"""
import json
import os
import posixpath
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

LEARN = "https://learn.microsoft.com/en-us/"
LEARN_VCPKG = LEARN + "vcpkg/"

FRONT = re.compile(r"\A﻿?---[ \t]*\n.*?\n---[ \t]*\n", re.S)
FENCE = re.compile(r"^([ \t]*(?:>[ \t]?)*[ \t]*)(`{3,}|~{3,})[ \t]*([^`\s]*)(.*)$")
INCLUDE = re.compile(r"^([ \t]*(?:>[ \t]?)*[ \t]*)\[!INCLUDE\s*\[[^\]]*\]\(([^)]+)\)\][ \t]*$")
CODE = re.compile(r"^([ \t]*(?:>[ \t]?)*[ \t]*):::\s*code\s+(.*?):::\s*$")
IMAGE = re.compile(r"^([ \t]*(?:>[ \t]?)*[ \t]*):::\s*image\s+(.*?):::\s*$")
IMAGE_END = re.compile(r"^[ \t]*(?:>[ \t]?)*[ \t]*:::\s*image-end\s*:::\s*$")
ZONE = re.compile(r"^([ \t]*(?:>[ \t]?)*[ \t]*):::\s*zone\s+(.*?)\s*$")
ZONE_END = re.compile(r"^[ \t]*(?:>[ \t]?)*[ \t]*:::\s*zone-end\s*(?::::)?\s*$")
NOLOC = re.compile(r':::\s*no-loc\s+text="([^"]*)"\s*:::')
DIV = re.compile(r'^([ \t]*)>[ \t]*\[!div\s*class\s*=\s*"[^"]*"\][ \t]*$')
ATTR = re.compile(r'([\w-]+)\s*=\s*"([^"]*)"')

LANGS = {
    "console": "bash", "sh": "bash", "shell": "bash", "bash": "bash", "zsh": "bash",
    "powershell": "powershell", "ps": "powershell", "pwsh": "powershell", "ps1": "powershell",
    "cmake": "cmake", "json": "json", "jsonc": "json", "yml": "yaml", "yaml": "yaml",
    "xml": "xml", "c++": "cpp", "cpp": "cpp", "cxx": "cpp", "c": "c", "text": "text", "txt": "text",
    "no-highlight": "text", "output": "text", "plaintext": "text", "cmd": "bat", "bat": "bat",
    "batch": "bat", "dockerfile": "dockerfile", "diff": "diff", "ini": "ini", "groovy": "groovy",
    "mermaid": "mermaid", "python": "python", "py": "python", "csharp": "csharp", "cs": "csharp",
    "makefile": "make", "make": "make", "toml": "toml", "html": "html", "js": "javascript",
    "javascript": "javascript",
}


def lang_name(info):
    """A fence's info string -> the language the viewer highlights."""
    if not info:
        return ""
    low = info.strip().lower()
    return LANGS.get(low, low)


def split_front(md):
    """(meta dict of the simple `key: value` lines, body without the front matter)."""
    m = FRONT.match(md)
    if not m:
        return {}, md.lstrip("﻿")
    meta = {}
    for line in m.group(0).split("\n")[1:-2]:
        k, sep, v = line.partition(":")
        if sep and not line.startswith((" ", "\t", "-")):
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            meta[k.strip()] = v
    return meta, md[m.end():]


def attrs(s):
    return {k.lower(): v for k, v in ATTR.findall(s)}


def fence_kinds(lines):
    """Per line: 0 prose, 1 fence opener/closer, 2 inside a fence."""
    kinds, fence = [], None
    for ln in lines:
        m = FENCE.match(ln)
        if fence:
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) and not m.group(3) \
                    and not m.group(4).strip():
                kinds.append(1)
                fence = None
            else:
                kinds.append(2)
            continue
        if m and not (m.group(2)[0] == "`" and "`" in m.group(4)):
            fence = m.group(2)
            kinds.append(1)
        else:
            kinds.append(0)
    return kinds


# ── links ─────────────────────────────────────────────────────────────────

LINK_DEST = re.compile(r"(\]\(\s*)(<[^>\n]*>|[^)\s]+)((?:\s+\"[^\"]*\")?\s*\))")
REF_DEF = re.compile(r"^([ \t]*\[[^\]]+\]:[ \t]*)(<[^>\n]*>|\S+)(.*)$")
HREF = re.compile(r"""(<a\s[^>]*?href\s*=\s*")([^"]*)(")""", re.I)
IMG_SRC = re.compile(r"""(<img\s[^>]*?src\s*=\s*")([^"]*)(")""", re.I)


class Site(object):
    """The set: where the markdown lives and which pages exist."""

    def __init__(self, repo):
        self.repo = os.path.abspath(repo)
        self.root = os.path.join(self.repo, "vcpkg")
        self.pages = set()
        for d, dirs, files in os.walk(self.root):
            dirs[:] = sorted(x for x in dirs if x != "includes" and not x.startswith("."))
            for f in files:
                if f.endswith(".md"):
                    self.pages.add(os.path.relpath(os.path.join(d, f), self.root).replace(os.sep, "/"))
        self.pivots = {}
        try:
            with open(os.path.join(self.root, "zone-pivot-groups.json"), encoding="utf-8") as fh:
                for g in json.load(fh).get("groups", []):
                    for p in g.get("pivots", []):
                        self.pivots[p["id"]] = p.get("title") or p["id"]
        except (OSError, ValueError, KeyError):
            pass

    def page_of(self, abspath):
        """vcpkg/-relative path of a markdown page, or None."""
        rel = os.path.relpath(abspath, self.root).replace(os.sep, "/")
        if rel.startswith("../"):
            return None
        if rel in self.pages:
            return rel
        if rel + ".md" in self.pages:
            return rel + ".md"
        if rel in ("index.yml", "index", "", "."):
            return "index.md"
        if rel.endswith("/index.yml") or rel.endswith("/"):
            cand = rel.rstrip("/").rsplit("/index.yml", 1)[0] + "/index.md"
            if cand in self.pages:
                return cand
        return None

    def learn_url(self, abspath):
        rel = os.path.relpath(abspath, self.repo).replace(os.sep, "/")
        if rel.startswith("vcpkg/"):
            rel = rel[len("vcpkg/"):]
            if rel.endswith(".md"):
                rel = rel[:-3]
            return LEARN_VCPKG + rel
        return None


def settle(dest, page_dir, site, page_rel):
    """One link destination of the page at vcpkg/<page_rel> (its directory
    `page_dir`, absolute) -> what the built tree links to."""
    angle = dest.startswith("<") and dest.endswith(">")
    d = dest[1:-1] if angle else dest
    if not d or d.startswith("#"):
        return dest
    here = posixpath.dirname(page_rel)

    def local(rel, frag):
        r = posixpath.relpath(rel, here or ".")
        return r + frag
    path, hsh, frag = d.partition("#")
    frag = hsh + frag
    m = re.match(r"(?i)https?://learn\.microsoft\.com(/[a-z]{2}-[a-z]{2})?(/vcpkg(?:/[^?#]*)?)(\?[^#]*)?$", path)
    if m:
        path = m.group(2)
    if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", path):
        return dest
    if path.startswith("/"):
        q = ""
        if "?" in path:
            path, q = path.split("?", 1)
            q = "?" + q
        if re.match(r"/vcpkg(/|$)", path):
            p = site.page_of(os.path.join(site.root, path[len("/vcpkg"):].lstrip("/")))
            if p:
                return local(p, frag)
        return LEARN.rstrip("/") + path + q + frag
    q = ""
    if "?" in path:
        path, q = path.split("?", 1)
        q = "?" + q
    target = os.path.normpath(os.path.join(page_dir, path))
    p = site.page_of(target)
    if p:
        return local(p, frag)
    url = site.learn_url(target)
    if url:
        return url + q + frag
    # outside the published tree (a repo file): the file on GitHub
    rel = os.path.relpath(target, site.repo).replace(os.sep, "/")
    if not rel.startswith("../"):
        return "https://github.com/MicrosoftDocs/vcpkg-docs/blob/main/" + rel + q + frag
    return dest


CODE_SPANS = re.compile(r"(`+)(?:(?!\1).)+?\1")


def settle_links(line, page_dir, site, page_rel):
    """settle() every destination of a prose line, never inside a code span
    (`curl[http2](!windows)` is a port spec, not a link)."""
    parts, last = [], 0
    for m in CODE_SPANS.finditer(line):
        parts.append(_settle_prose(line[last:m.start()], page_dir, site, page_rel))
        parts.append(m.group(0))
        last = m.end()
    parts.append(_settle_prose(line[last:], page_dir, site, page_rel))
    return "".join(parts)


def _settle_prose(line, page_dir, site, page_rel):
    def sub(m):
        return m.group(1) + settle(m.group(2), page_dir, site, page_rel) + m.group(3)
    line = LINK_DEST.sub(sub, line)
    line = REF_DEF.sub(lambda m: m.group(1) + settle(m.group(2), page_dir, site, page_rel) + m.group(3)
                       if not m.group(1).lstrip().startswith("[!") else m.group(0), line)
    line = HREF.sub(sub, line)
    line = IMG_SRC.sub(sub, line)
    return line


def rebase(text, src_dir, dst_dir):
    """Relative link targets / sources of included text, from the include
    file's directory onto the including page's."""
    def fix(target):
        angle = target.startswith("<") and target.endswith(">")
        t = target[1:-1] if angle else target
        if not t or t.startswith(("#", "/")) or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", t):
            return target
        new = os.path.relpath(os.path.normpath(os.path.join(src_dir, t)), dst_dir).replace(os.sep, "/")
        return "<%s>" % new if angle else new
    text = LINK_DEST.sub(lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)
    text = REF_DEF.sub(lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)
    text = re.sub(r'(source\s*=\s*")([^"]*)(")', lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)
    return text


# ── the pass ──────────────────────────────────────────────────────────────

def strip_prefix(line, prefix):
    if line.startswith(prefix):
        return line[len(prefix):]
    return line.lstrip(" \t") if not line.strip() else line


def code_block(prefix, a, page_dir):
    src = a.get("source", "")
    path = os.path.normpath(os.path.join(page_dir, src))
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    rng = a.get("range")
    if rng:
        keep = []
        for part in rng.split(","):
            lo, _, hi = part.strip().partition("-")
            lo = int(lo)
            hi = int(hi) if hi else lo
            keep += lines[lo - 1:hi]
        lines = keep
    lang = lang_name(a.get("language", ""))
    longest = max([len(m) for ln in lines for m in re.findall(r"`{3,}", ln)] + [0])
    fence = "`" * max(3, longest + 1)
    out = [prefix + fence + lang]
    out += [(prefix + ln) if ln else prefix.rstrip() for ln in lines]
    out.append(prefix + fence)
    return out


def include(lines, page_dir, site, depth=0):
    """[!INCLUDE] lines replaced by the included files, recursively."""
    out = []
    kinds = fence_kinds(lines)
    for ln, k in zip(lines, kinds):
        m = INCLUDE.match(ln) if k == 0 else None
        if not m or depth > 8:
            out.append(ln)
            continue
        prefix, target = m.group(1), m.group(2).strip().strip("<>")
        path = os.path.normpath(os.path.join(page_dir, target))
        try:
            with open(path, encoding="utf-8") as fh:
                inc = fh.read()
        except OSError:
            out.append(ln)
            continue
        _meta, inc = split_front(inc)
        inc = rebase(inc, os.path.dirname(path), page_dir)
        inc_lines = include(inc.strip("\n").split("\n"), page_dir, site, depth + 1)
        for il in inc_lines:
            out.append((prefix + il) if il.strip() else prefix.rstrip())
    return out


def prepass(md, path, repo):
    """The markdown of the page at `path` (absolute, under <repo>/vcpkg) with
    every Learn construct resolved and its links settled."""
    site = repo if isinstance(repo, Site) else Site(repo)
    page_dir = os.path.dirname(os.path.abspath(path))
    page_rel = os.path.relpath(os.path.abspath(path), site.root).replace(os.sep, "/")
    _meta, body = split_front(md)
    lines = include(body.replace("\r\n", "\n").split("\n"), page_dir, site)
    kinds = fence_kinds(lines)
    out = []
    i = 0
    unquote = None          # the prefix of a [!div] quote whose ">" goes
    zone_lang = None        # a console fence in a CMD-only / PowerShell-only zone
    while i < len(lines):
        ln, k = lines[i], kinds[i]
        if unquote is not None:
            if k == 0 and not re.match(r"^" + re.escape(unquote) + r"[ \t]*>", ln):
                unquote = None
            else:
                ln = re.sub(r"^(" + re.escape(unquote) + r")[ \t]*>[ \t]?", r"\1", ln)
        if k == 1:
            m = FENCE.match(ln)
            if m and m.group(3):
                # an opener carries the info string; a closer has none
                lang = lang_name(m.group(3))
                if zone_lang and m.group(3).lower() == "console":
                    lang = zone_lang
                ln = m.group(1) + m.group(2) + lang + m.group(4)
            out.append(ln)
            i += 1
            continue
        if k == 2:
            out.append(ln)
            i += 1
            continue
        m = DIV.match(ln)
        if m:
            unquote = m.group(1)
            i += 1
            continue
        m = CODE.match(ln)
        if m:
            out += code_block(m.group(1), attrs(m.group(2)), page_dir)
            i += 1
            continue
        m = IMAGE.match(ln)
        if m:
            a = attrs(m.group(2))
            prefix = m.group(1)
            alt = a.get("alt-text", "").replace("[", "\\[").replace("]", "\\]")
            out.append(prefix + "![%s](%s)" % (alt, settle(a.get("source", ""), page_dir, site, page_rel)))
            if a.get("type", "").lower() == "complex":
                j = i + 1
                desc = []
                while j < len(lines) and not IMAGE_END.match(lines[j]):
                    desc.append(strip_prefix(lines[j], prefix))
                    j += 1
                if j < len(lines):
                    text = "\n".join(d for d in desc).strip()
                    if text:
                        out.append(prefix.rstrip())
                        for d in text.split("\n"):
                            out.append(prefix + settle_links(d, page_dir, site, page_rel))
                    i = j + 1
                    continue
            i += 1
            continue
        if IMAGE_END.match(ln) or ZONE_END.match(ln):
            if ZONE_END.match(ln):
                zone_lang = None
            i += 1
            continue
        m = ZONE.match(ln)
        if m:
            a = attrs(m.group(2))
            ids = [x.strip() for x in (a.get("pivot") or a.get("target") or "").split(",") if x.strip()]
            label = ", ".join(site.pivots.get(x, x) for x in ids) or a.get("target", "")
            zone_lang = {"shell-powershell": "powershell", "shell-cmd": "bat"}.get(ids[0]) \
                if len(ids) == 1 else None
            if label:
                out.append(m.group(1) + "**%s**" % label)
                if i + 1 < len(lines) and lines[i + 1].strip():
                    out.append(m.group(1).rstrip())
            i += 1
            continue
        ln = NOLOC.sub(lambda mm: mm.group(1), ln)
        out.append(settle_links(ln, page_dir, site, page_rel))
        i += 1
    text = "\n".join(out)
    try:
        import mdrepo_polish
        text = mdrepo_polish.label_fences(text)
    except Exception:
        pass
    return text.strip("\n") + "\n"


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(__doc__)
        return 2
    path = os.path.abspath(argv[1])
    repo = argv[2] if len(argv) > 2 else os.path.dirname(os.path.dirname(path))
    with open(path, encoding="utf-8") as fh:
        sys.stdout.write(prepass(fh.read(), path, repo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
