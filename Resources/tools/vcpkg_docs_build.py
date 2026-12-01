"""Build the vcpkg documentation tree for :Docs from microsoft/vcpkg-docs.

    vcpkg_docs_build.py REPO OUT [--jobs N] [--only REL,...]

REPO is a checkout of https://github.com/microsoft/vcpkg-docs (its default
branch, main); OUT is the site tree to write, the shape of every built site
(docsbuild.py `site`):

    OUT/<path>.md     one page per vcpkg/<path>.md of the repo (same tree, so
                      the pages' relative links stay valid), plus index.md for
                      the landing page vcpkg/index.yml
    OUT/<path>.anc    the page's ids (id<TAB>line)
    OUT/index.tsv     section<TAB>title<TAB>path, in vcpkg/TOC.yml order: the
                      section of a page is its top-level TOC entry, or
                      "Top / Group" under a TOC group ("Reference / Command-
                      Line", "Reference / Portfile functions"; deeper groups
                      fold into theirs); pages the TOC does not list go last
                      under "Other pages"
    OUT/symbols.tsv   name<TAB>kind<TAB>path<TAB>line (see SYMBOLS below)

Each page: vcpkgdocs.prepass (Learn's docfx extensions -> plain GFM) ->
pandoc gfm -> HTML -> docsbuild.convert (webextract content, pandoc,
webextract clean, mdnorm), the same path as every web page, so callouts,
tables, fences and anchors come out as everywhere else. Exit status 0 when
every page was built, 1 when any failed (each failure on stderr), 2 on bad
arguments or an unreadable TOC.

docsbuild.py runs this (recipe row `vcpkg site mdrepo ... builder=
vcpkg_docs_build.py`) for :DocsUpdate: it pulls the clone in
<HTMLCACHE>/repos/vcpkg-docs, builds into staging, applies the gates and
promotes; the version is "current" (vcpkg-docs main), the docs are not
versioned.

SYMBOLS
  cli:command      vcpkg install, vcpkg x-add-version ... (commands/*.md h1)
  cli:option       "vcpkg install --allow-unsupported" for every option
                   heading of a command page; the common options
                   (--triplet, --x-install-root ...) by themselves
  cmake:function   every portfile helper (maintainers/functions/**: the h1)
  cmake:param      "vcpkg_cmake_configure SOURCE_PATH": the parameter
                   headings of a helper's page
  json:field       vcpkg.json / vcpkg-configuration.json fields
                   ("builtin-baseline", "Dependency.default-features",
                   "Registry.baseline")
  env:var          users/config-environment.md (VCPKG_ROOT, VCPKG_BINARY_SOURCES ...)
  triplet:var      users/triplets.md (VCPKG_TARGET_ARCHITECTURE ...)
  portfile:var     maintainers/variables.md (VCPKG_TARGET_IS_<system> ...)
  cmake:var        the CMake integration's variables (VCPKG_TARGET_TRIPLET,
                   VCPKG_MANIFEST_MODE ...) and any other variable heading
  port:policy      reference/policies.md (VCPKG_POLICY_EMPTY_PACKAGE ...)
  binarysource     the binary caching providers (x-aws, nuget, files ...)
  assetsource      the asset caching sources (x-azurl, x-script ...)
  heading:code     any other heading that is one code span
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import argparse
import collections
import concurrent.futures as cf
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild  # noqa: E402
import vcpkgdocs  # noqa: E402

try:
    import yaml
except ImportError:          # pragma: no cover - PyYAML is part of the base install
    yaml = None


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


# ── reading order ─────────────────────────────────────────────────────────

def toc_rows(site):
    """[(section, toc title, page rel)] in TOC.yml order (pages once)."""
    data = yaml.safe_load(read(os.path.join(site.root, "TOC.yml")))
    rows, seen = [], set()

    def walk(items, groups):
        for it in items or []:
            name = " ".join(str(it.get("name", "")).split())
            href = it.get("href")
            if href and not re.match(r"[a-z]+:", href):
                rel = site.page_of(os.path.join(site.root, href))
                if rel and rel not in seen:
                    seen.add(rel)
                    if not groups:
                        sec = "(top)" if rel == "index.md" else name
                    else:
                        sec = " / ".join(groups[:2])
                    rows.append((sec, name, rel))
            if it.get("items"):
                walk(it["items"], groups + [name])
    walk(data, [])
    return rows


def landing_md(site):
    """vcpkg/index.yml (a Learn landing page: title, summary, link cards) as
    a page: the title, the summary, a section per card with its links."""
    data = yaml.safe_load(read(os.path.join(site.root, "index.yml")))
    out = ["# " + str(data.get("title", "vcpkg documentation")).strip(), ""]
    if data.get("summary"):
        out += [str(data["summary"]).strip(), ""]
    for card in data.get("landingContent") or []:
        out += ["## " + str(card.get("title", "")).strip(), ""]
        for ll in card.get("linkLists") or []:
            kind = str(ll.get("linkListType", "")).strip()
            if kind:
                out += ["**%s**" % kind.replace("-", " ").capitalize(), ""]
            for ln in ll.get("links") or []:
                out.append("- [%s](%s)" % (str(ln.get("text", "")).strip(), ln.get("url", "")))
            out.append("")
    return "\n".join(out) + "\n"


# ── one page ──────────────────────────────────────────────────────────────

def pandoc_html(md):
    p = subprocess.run(["pandoc", "-f", "gfm", "-t", "html5", "--wrap=none"], input=md,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError("pandoc: " + p.stderr[-300:])
    return p.stdout


def build_page(site, rel, out):
    src = os.path.join(site.root, rel)
    if rel == "index.md" and not os.path.exists(src):
        md = landing_md(site)
        src = os.path.join(site.root, "index.yml")
        md = vcpkgdocs.prepass(md, os.path.join(site.root, "index.md"), site)
    else:
        md = vcpkgdocs.prepass(read(src), src, site)
    html = "<html><body><article>\n" + pandoc_html(md) + "\n</article></body></html>"
    dest = os.path.join(out, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    text, anchors = docsbuild.convert(html, "content", ["article"], "", "anc", "", dest[:-3] + ".anc")
    docsbuild.write_page(dest, text, anchors, dest[:-3] + ".anc")
    return text


# ── symbols ───────────────────────────────────────────────────────────────

HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
CODE_SPAN = re.compile(r"`([^`]+)`")
VAR = re.compile(r"^[A-Z][A-Z0-9_]*[A-Z0-9](?:_<[a-z-]+>)?$")
VAR_PAGES = {
    "users/config-environment.md": "env:var",
    "users/triplets.md": "triplet:var",
    "maintainers/variables.md": "portfile:var",
    "reference/policies.md": "port:policy",
}


def plain(s):
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return re.sub(r"\\(.)", r"\1", s)


def page_symbols(rel, text):
    """[(name, kind, line)] of one built page."""
    out = []
    lines = text.split("\n")
    fence = None
    cmd = None
    if rel.startswith("commands/") and rel != "commands/common-options.md":
        for ln in lines:
            m = HEAD.match(ln)
            if m and len(m.group(1)) == 1:
                t = plain(m.group(2)).replace("`", "").strip()
                if t.startswith("vcpkg "):
                    cmd = t
                break
    func = None
    if rel.startswith("maintainers/functions/"):
        for ln in lines:
            m = HEAD.match(ln)
            if m and len(m.group(1)) == 1:
                func = plain(m.group(2)).replace("`", "").strip()
                break
    in_params = False
    for no, ln in enumerate(lines, 1):
        f = re.match(r" {0,3}(`{3,}|~{3,})", ln)
        if fence:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence):
                fence = None
            continue
        if f:
            fence = f.group(1)
            continue
        if rel == "reference/binarycaching.md" and ln.startswith("|"):
            cell = ln.split("|")[1] if ln.count("|") >= 2 else ""
            m = CODE_SPAN.search(cell)
            if m:
                name = re.split(r"[,\[]", m.group(1))[0].strip()
                if name and not name.startswith("-"):
                    out.append((name, "binarysource", no))
            continue
        m = HEAD.match(ln)
        if not m:
            continue
        level, raw = len(m.group(1)), m.group(2)
        txt = plain(raw)
        spans = CODE_SPAN.findall(txt)
        bare = txt.replace("`", "").strip()
        if level == 1:
            if cmd:
                out.append((cmd, "cli:command", no))
            elif func:
                out.append((func, "cmake:function", no))
            continue
        if func and level == 2:
            in_params = bare.lower() in ("parameters", "arguments", "options")
            continue
        if func and in_params and level >= 3:
            for p in re.split(r"[,\s]+(?:and\s+)?", bare):
                p = p.strip()
                if re.match(r"^[A-Z][A-Z0-9_]+$", p):
                    out.append(("%s %s" % (func, p), "cmake:param", no))
            continue
        if rel.startswith("commands/"):
            for s in spans:
                if s.startswith("-"):
                    opt = re.split(r"[=\s<\[]", s, maxsplit=1)[0]
                    out.append(((cmd + " " + opt) if cmd else opt, "cli:option", no))
            continue
        if rel in ("reference/vcpkg-json.md", "reference/vcpkg-configuration-json.md"):
            qual = None
            mq = re.match(r"^([A-Z][\w ]*?)\s*:\s*`", txt)
            if mq:
                qual = mq.group(1).strip().replace(" ", "")
            for s in spans:
                if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
                    field = s[1:-1]
                    out.append(((qual + "." + field) if qual else field, "json:field", no))
            continue
        if rel == "users/assetcaching.md":
            for s in spans:
                if re.match(r"^[a-z][\w-]*$", s):
                    out.append((s, "assetsource", no))
            continue
        cand = spans if spans else [bare]
        hit = False
        for s in cand:
            s = s.strip()
            if VAR.match(s):
                kind = VAR_PAGES.get(rel, "cmake:var")
                out.append((s, kind, no))
                hit = True
        if not hit and len(spans) == 1 and re.fullmatch(r"`[^`]+`", raw.strip()):
            name = re.split(r"[\s(=<\[]", spans[0].strip(), maxsplit=1)[0]
            if name:
                out.append((name, "heading:code", no))
    return out


def symbol_rows(built):
    rows, seen = [], set()
    for rel, text in built:
        for name, kind, line in page_symbols(rel, text):
            key = (name, rel)
            if key in seen:
                continue
            seen.add(key)
            rows.append("%s\t%s\t%s\t%d\n" % (name, kind, rel, line))
    return rows


# ── main ──────────────────────────────────────────────────────────────────

def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("repo")
    ap.add_argument("out")
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) // 2))
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv[1:])
    if yaml is None:
        sys.stderr.write("PyYAML is needed to read TOC.yml\n")
        return 2
    site = vcpkgdocs.Site(a.repo)
    try:
        toc = toc_rows(site)
    except Exception as e:
        sys.stderr.write("cannot read %s: %s\n" % (os.path.join(site.root, "TOC.yml"), e))
        return 2
    listed = {r for _s, _t, r in toc}
    other = sorted(p for p in site.pages if p not in listed)
    order = toc + [("Other pages", None, p) for p in other]
    if a.only:
        want = set(a.only.split(","))
        order = [o for o in order if o[2] in want]
    os.makedirs(a.out, exist_ok=True)
    built, failed = {}, []

    def one(row):
        try:
            return row, build_page(site, row[2], a.out), None
        except Exception as e:
            return row, None, "%s: %s" % (type(e).__name__, e)
    n = 0
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for row, text, err in ex.map(one, order):
            n += 1
            if err:
                failed.append((row[2], err))
                sys.stderr.write("FAILED %s: %s\n" % (row[2], err[:400]))
            else:
                built[row[2]] = text
            if n % 50 == 0:
                sys.stderr.write("  %d / %d\n" % (n, len(order)))
    items = []
    for sec, toc_title, rel in order:
        if rel in built:
            items.append([sec, docsbuild.md_title(built[rel]) or toc_title or rel[:-3], rel])
    if not a.only:
        docsbuild.write_atomic(os.path.join(a.out, "index.tsv"), "".join(docsbuild.unique_titles(items)))
        docsbuild.write_atomic(os.path.join(a.out, "symbols.tsv"),
                               "".join(symbol_rows([(r, built[r]) for _s, _t, r in order if r in built])))
    sys.stderr.write("vcpkg: %d pages built, %d failed\n" % (len(built), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
