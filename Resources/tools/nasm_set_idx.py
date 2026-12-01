#!/usr/bin/env python3
"""Index and symbol index of the frozen NASM manual (set nasm-docs, recipe
`nasm,anc,abs,fold,symbols=module:nasm_set_idx`: nasmdoc HTML, one page per chapter / appendix, plus the
manual's own Index page).

    nasm_set_idx.py index [SET [BASE_URL]]
        Resources/docs/SET/index.tsv (category<TAB>title<TAB>url) from the
        manual's Table of Contents (BASE_URL, the docs' index.html =
        nasm00.html), in the manual's order. Each chapter / appendix is a
        category ("Chapter 2: Running NASM", "Appendix F: Instruction
        List"); its rows are the whole page, then every numbered section
        and subsection with its number ("2.1.3 The -l Option: Generating a
        Listing File"), each the page URL #section-x.y. The `fold` opt
        makes docsbuild build each page once; a section row opens its page
        at its anchor. The Index page is its own one-row category.
        Defaults: SET nasm-docs, BASE_URL https://www.nasm.us/docs/3.02/.

    nasm_set_idx.py symbols [SET]
        Resources/docs/SET/symbols.tsv (name<TAB>kind<TAB>url<TAB>line) read
        from the built pages (docsbuild's .webcache, no request). The same
        rows come from rows(index, text, anc), which docsbuild calls for the
        recipe's `symbols=module:nasm_set_idx` (`docsbuild.py symbols
        nasm-docs`, and :DocsUpdate on the staged pages). Kinds:
          nasm:option          every nasm command-line option (-o, -f, -Lb,
                               -MG, --gprefix, --limit-passes, ...) and
                               "-f FORMAT" for each output format
          nasm:env             NASMENV
          nasm:pseudo          DB..DZ, RESB..RESZ, INCBIN, EQU, TIMES, SEG,
                               WRT, STRICT
          nasm:preproc         every %directive, %function() and %token
          nasm:macro           every standard macro, both spellings
                               where the page writes both (the
                               __NASM_VER__ alias spellings are left out
                               otherwise: see the page-text rule below),
                               STRUC, ISTRUC, ALIGN...
          nasm:package         the %use packages (altreg, smartalign, ...)
          nasm:directive       BITS, DEFAULT (and DEFAULT REL / ABS / BND /
                               NOBND), SECTION, SEGMENT, ORG, GLOBAL, ...
          nasm:format          the output formats (bin, elf64, win64, ...)
          nasm:format-directive  a format's own directives / pragmas
                               (GROUP, IMPORT, osabi, build_version, ...)
          nasm:section-attr(FORMATS)  a format's SECTION attributes
                               (progbits, align=, vstart=, comdat=, ...)
          nasm:special-symbol  ..start, ..got, ..plt, ..tlsie, ..imagebase
          nasm:warning         every warning class, group and alias
          ndisasm:cli-option   ndisasm's -b, -o, -s, ...
          nasm:insn            every mnemonic of Appendix F's instruction
                               list, at its first table line (the
                               families too: Jcc, CMOVcc, CCMPscc ...)
          nasm:insn-cc(FAMILY) every concrete form of a condition-code
                               family (JNE, JZ, CMOVGE, SETNBEZU, CCMPT,
                               CMPLEXADD ...), on the family's line
          nasm:index           the remaining code terms of the manual's
                               Index, at the first section it names
        The line is where the name is defined (its heading, its list item,
        its table line), else its first mention in its section.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

SET = "nasm-docs"
BASE = "https://www.nasm.us/docs/3.02/"


def _ws(t):
    return re.sub(r"\s+", " ", t.replace(" ", " ").replace(" ", " ")).strip()


def toc_rows(base, refresh=False):
    """[(category, title, url)] from the Table of Contents page."""
    from bs4 import BeautifulSoup
    if not base.endswith("/"):
        base += "/"
    soup = BeautifulSoup(d.decode(d.fetch(base, refresh=refresh, delay=1.0)[0]), "lxml")
    box = soup.select_one("div.contents.toc")
    if box is None:
        raise SystemExit("no Table of Contents on " + base)
    rows = []
    for top in box.select("ol.toc1 > li[data-name]"):
        a = top.find("a", href=True)
        cat = _ws(a.get_text())
        page = urllib.parse.urljoin(base, a["href"])
        rows.append((cat, cat, page))
        for li in top.select("li[data-name]"):
            if li is top:
                continue
            la = li.find("a", href=True)
            node = la.find("span", class_="node")
            if node is not None:
                node.extract()
            rows.append((cat, li["data-name"] + " " + _ws(la.get_text()),
                         urllib.parse.urljoin(base, la["href"])))
    # the manual's Index: linked from every page's navigation bar
    nav = soup.select_one("nav li.navindex a[href]")
    if nav is not None:
        rows.append(("Index", "Index", urllib.parse.urljoin(base, nav["href"])))
    return rows


def write_index(name, base):
    rows = toc_rows(base)
    path = os.path.join(d.DOCS, name, "index.tsv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d.write_atomic(path, "".join("%s\t%s\t%s\n" % r for r in rows))
    pages = len({u.split("#")[0] for _c, _t, u in rows})
    print("%s: %d rows, %d pages" % (path, len(rows), pages))


# ── symbols ────────────────────────────────────────────────────────────────

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
HEAD = re.compile(r"^(#{1,6})\s+(.*)$")
CODE = re.compile(r"(`+)(.+?)\1")
NUM = re.compile(r"^([0-9A-F]+(?:\.[0-9]+)*)\.\s")
FORMATS_RE = re.compile(r"^(?:bin|ith|srec|obj2?|win32|win64|coff|macho32|macho64|macho|"
                        r"elf32|elf64|elfx32|elf|aout|aoutb|as86|dbg|ieee|rdf)$")


# an option written with its argument attached ("-dFOO", "-ifoo", "-felf"),
# a combination of listing flags ("-LbdefFmps"), a placeholder
# ("-Wwarning-class"), or a family prefix ("--limit-") is not an option name
ARG_OPTS = "dDuUiIpPfoZlF"


def good_option(opt):
    if re.fullmatch(r"-[%s]\S+" % ARG_OPTS, opt):
        return False
    if re.fullmatch(r"-L[A-Za-z!]{2,}", opt) or re.fullmatch(r"-O[0-9a-z]{2,}", opt):
        return False
    return "warning-class" not in opt and not opt.endswith("-")


# The condition codes of the families Appendix F lists as Jcc, CMOVcc,
# SETcc, SETccZU, CFCMOVcc, CMPccXADD (cc) and CCMPscc, CTESTscc (scc, the
# APX source condition: no parity forms, plus T and F). The manual has no
# table of them; these are exactly the forms NASM itself accepts (checked
# by assembling every candidate with nasm 3.01, e.g. `jnle l`, `setnbezu al`,
# `ccmpt {dfv=of} rax, rbx`; `ccmpp` and `ccmpse` are rejected).
CC = ["O", "NO", "B", "C", "NAE", "AE", "NB", "NC", "E", "Z", "NE", "NZ", "BE", "NA", "A",
      "NBE", "S", "NS", "P", "PE", "NP", "PO", "L", "NGE", "GE", "NL", "LE", "NG", "G", "NLE"]
SCC = [c for c in CC if c not in ("P", "PE", "NP", "PO")] + ["T", "F"]


def cc_forms(family):
    """JNE, JZ, ... for "Jcc"; CCMPT, ... for "CCMPscc"; [] for a plain mnemonic."""
    m = re.fullmatch(r"([A-Z0-9]*)(scc|cc)([A-Z0-9]*)", family)
    if not m:
        return []
    return [m.group(1) + c + m.group(3) for c in (SCC if m.group(2) == "scc" else CC)]


def codes(text):
    return [m.group(2).strip() for m in CODE.finditer(text)]


class Page:
    def __init__(self, url, text, anchors):
        self.url = url
        self.lines = text.split("\n")
        by_line = {n: i for i, n in anchors.items()}
        self.section = []          # per line: (section number, heading line)
        self.heads = []            # (line, level, number, text)
        cur, fence = ("", 1), None
        self.in_code = []
        for n, line in enumerate(self.lines, 1):
            fm = FENCE.match(line)
            if fm:
                fence = None if fence else fm.group(1)
                self.in_code.append(True)
                self.section.append(cur)
                continue
            self.in_code.append(fence is not None)
            hm = HEAD.match(line) if fence is None else None
            if hm:
                ident = by_line.get(n, "")
                m = re.match(r"(?:section|chapter|appendix)-(.+)$", ident)
                num = m.group(1) if m else ""
                cur = (num, n)
                self.heads.append((n, len(hm.group(1)), num, hm.group(2)))
            self.section.append(cur)

    def sec(self, n):
        return self.section[n - 1][0]


class Out:
    def __init__(self):
        self.rows, self.seen = [], set()

    def add(self, name, kind, url, line):
        name = name.strip()
        if not name or (name, kind) in self.seen:
            return
        self.seen.add((name, kind))
        self.rows.append((name, kind, url, line))

    def has(self, name):
        return any(n == name for n, _k in self.seen)


def first_mention(page, name, lo=1, hi=None, sec=None):
    """The first prose line (or listing line) naming `name` as a code span."""
    hi = hi or len(page.lines)
    for n in range(lo, hi + 1):
        if sec is not None and not page.sec(n).startswith(sec):
            continue
        if "`" in page.lines[n - 1] and name in codes(page.lines[n - 1]):
            return n
    return None


def page_symbols(pages, index_page, out):
    chap = {}
    for p in pages:
        for n, lvl, num, text in p.heads:
            if lvl == 1 and num:
                chap[num] = p
    get = chap.get

    # nasm command-line options (chapter 2.1) and NASMENV
    p = get("2")
    if p:
        for n, lvl, num, text in p.heads:
            if not num.startswith("2.1."):
                continue
            for c in codes(text):
                if c.startswith("-"):
                    m = re.match(r"^--\[gl\](prefix|postfix)$", c)
                    if m:
                        for g in ("g", "l"):
                            out.add("--" + g + m.group(1), "nasm:option", p.url, n)
                        continue
                    if c.endswith("-"):
                        continue        # --limit-: its family is in the body
                    out.add(c, "nasm:option", p.url, n)
                elif re.fullmatch(r"[A-Z][A-Z0-9_]+", c):
                    out.add(c, "nasm:env", p.url, n)
        # every other option the section names: list items first, then prose
        for prefer_items in (True, False):
            for n, line in enumerate(p.lines, 1):
                if p.in_code[n - 1] or not p.sec(n).startswith("2.1"):
                    continue
                if prefer_items and not re.match(r"^\s*[-*]\s+`", line):
                    continue
                cs = codes(line)
                if prefer_items:
                    cs = cs[:1]
                for c in cs:
                    for opt in re.findall(r"^(--?[A-Za-z][\w+!-]*)(?:=|\s|$)", c):
                        if opt in ("-", "--") or re.fullmatch(r"-\d+", opt) or not good_option(opt):
                            continue
                        out.add(opt, "nasm:option", p.url, n)

    # pseudo-instructions (3.2.x), SEG / WRT / STRICT
    p = get("3")
    if p:
        for n, lvl, num, text in p.heads:
            if num in ("3.2.1", "3.2.2"):
                pat = r"D[A-Z]" if num == "3.2.1" else r"RES[A-Z]"
                for k in range(n, len(p.lines) + 1):
                    if p.sec(k) != num:
                        if k > n:
                            break
                        continue
                    for c in codes(p.lines[k - 1]) if not p.in_code[k - 1] else []:
                        if re.fullmatch(pat, c) and c != "DUP":
                            out.add(c, "nasm:pseudo", p.url, k)
            elif num.startswith("3.2.") or num in ("3.6", "3.7"):
                for c in codes(text):
                    if re.fullmatch(r"[A-Z]{2,}", c):
                        out.add(c, "nasm:pseudo", p.url, n)
        for c in ("DUP",):
            n = first_mention(p, c, sec="3.2")
            if n:
                out.add(c, "nasm:pseudo", p.url, n)

    # preprocessor: every %directive / %function() in chapter 5's headings,
    # then every other % code token chapter 5 names
    p = get("5")
    if p:
        for n, lvl, num, text in p.heads:
            for c in codes(text):
                for tok in re.findall(r"%[A-Za-z!$+?*,\[\]0-9]*(?:\(\))?", c):
                    tok = tok.rstrip("(").rstrip()
                    if tok.endswith("()"):
                        out.add(tok[:-2], "nasm:preproc", p.url, n)
                    if len(tok) > 1:
                        out.add(tok, "nasm:preproc", p.url, n)
        for n, line in enumerate(p.lines, 1):
            if p.in_code[n - 1] or "`" not in line:
                continue
            for c in codes(line):
                m = re.fullmatch(r"(%[a-z][a-z0-9]*)(\(\))?", c)
                if m:
                    out.add(m.group(1), "nasm:preproc", p.url, n)
        for c in (".nolist",):
            n = first_mention(p, c)
            if n:
                out.add(c, "nasm:preproc", p.url, n)

    # standard macros (chapter 6), both spellings
    def std_macro(name, url, n):
        out.add(name, "nasm:macro", url, n)
        if name.startswith("__?") and name.endswith("?__"):
            out.add("__" + name[3:-3] + "__", "nasm:macro", url, n)

    for key in ("6", "8", "9", "3", "5", "7"):
        p = get(key)
        if not p:
            continue
        for n, line in enumerate(p.lines, 1):
            if "__?" not in line:
                continue
            if p.in_code[n - 1] and key != "6":
                continue
            for c in (codes(line) if not p.in_code[n - 1] else
                      re.findall(r"__\?[A-Za-z_]+\?__", line)):
                if re.fullmatch(r"__\?[A-Za-z0-9_]+\?__", c) and c != "__?foo?__":
                    std_macro(c, p.url, n)
                elif re.fullmatch(r"__\?USE_ package \?__|__\?USE_\*\?__", c):
                    std_macro("__?USE_package?__", p.url, n)
    p = get("6")
    if p:
        for n, lvl, num, text in p.heads:
            if not (num.startswith("6.14.") or num.startswith("6.15.")):
                continue
            for c in codes(text):
                if re.fullmatch(r"[A-Z][A-Z0-9]+", c):
                    out.add(c, "nasm:macro", p.url, n)
        for n, lvl, num, text in p.heads:
            if "`__?USE_`" in text:      # 6.10 __?USE_*package*?__
                std_macro("__?USE_package?__", p.url, n)
        n = first_mention(p, "ENDSTRUC")
        if n:
            out.add("ENDSTRUC", "nasm:macro", p.url, n)

    # standard macro packages
    p = get("7")
    if p:
        for n, lvl, num, text in p.heads:
            cs = codes(text)
            if lvl == 2 and cs:
                out.add(cs[0], "nasm:package", p.url, n)
                out.add("%use " + cs[0], "nasm:package", p.url, n)

    # assembler directives
    p = get("8")
    if p:
        for n, lvl, num, text in p.heads:
            for c in codes(text):
                if c.startswith("__?"):
                    continue
                c = c.strip("[]")
                m = re.fullmatch(r"\[GL\](PREFIX|SUFFIX|POSTFIX)", c)
                if m:
                    for g in ("G", "L"):
                        out.add(g + m.group(1), "nasm:directive", p.url, n)
                    out.add(m.group(1), "nasm:directive", p.url, n)
                    continue
                if re.fullmatch(r"[A-Z][A-Z0-9]+", c):
                    out.add(c, "nasm:directive", p.url, n)
                    if num.startswith("8.2.") and c != "DEFAULT":
                        out.add("DEFAULT " + c, "nasm:directive", p.url, n)
    p1 = get("9")
    if p1:
        for n, lvl, num, text in p1.heads:
            if num == "9.1.1":
                out.add("ORG", "nasm:directive", p1.url, n)

    # output formats and their extensions
    p = get("9")
    if p:
        fmt_of = {}
        for n, lvl, num, text in p.heads:
            cs = codes(text)
            if lvl == 2:
                fm = [c for c in cs if FORMATS_RE.match(c)]
                fmt_of[num] = fm
                for c in fm:
                    out.add(c, "nasm:format", p.url, n)
                    out.add("-f " + c, "nasm:option", p.url, n)
                continue
            top = num.rsplit(".", 1)[0]
            fms = fmt_of.get(top, [])
            for c in cs:
                if FORMATS_RE.match(c) or c in ("SECTION", "SEGMENT", "GLOBAL", "EXTERN",
                                                  "COMMON", "STATIC", "WRT"):
                    continue
                if c.startswith(".."):
                    out.add(c, "nasm:special-symbol", p.url, n)
                elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c) and not out.has(c):
                    out.add(c, "nasm:format-directive", p.url, n)
        # SECTION attributes and special symbols, per format
        for n, lvl, num, text in p.heads:
            if not re.search(r"Extensions to the `?(?:SECTION|SEGMENT)`? Directive", text, re.I):
                continue
            top = num.rsplit(".", 1)[0]
            fms = fmt_of.get(top) or []
            fname = "/".join(fms) or top
            for k in range(n + 1, len(p.lines) + 1):
                if not p.sec(k).startswith(num):
                    break
                if p.in_code[k - 1]:
                    continue
                for c in codes(p.lines[k - 1]):
                    a = re.fullmatch(r"([a-z][a-z0-9_]*)(=)?(?:[^=\s]*)?", c)
                    if not a or FORMATS_RE.match(c) or c in ("section", "segment"):
                        continue
                    attr = a.group(1) + ("=" if a.group(2) else "")
                    out.add(attr, "nasm:section-attr(%s)" % fname, p.url, k)
        for n, line in enumerate(p.lines, 1):
            if p.in_code[n - 1] or ".." not in line:
                continue
            for c in codes(line):
                if re.fullmatch(r"\.\.[a-z][a-z0-9_]*", c):
                    out.add(c, "nasm:special-symbol", p.url, n)

    # warnings: every class, group and alias (Appendix A's list items)
    p = get("A")
    if p:
        for n, line in enumerate(p.lines, 1):
            m = re.match(r"^\s*[-*]\s+`([a-z][a-z0-9-]*)`\s*:", line)
            if m and not p.in_code[n - 1]:
                out.add(m.group(1), "nasm:warning", p.url, n)
                out.add("-w+" + m.group(1), "nasm:warning", p.url, n)

    # ndisasm options
    p = get("B")
    if p:
        for n, line in enumerate(p.lines, 1):
            if p.in_code[n - 1]:
                continue
            for c in codes(line):
                m = re.fullmatch(r"(-[A-Za-z])(?:\s.*)?", c)
                if m:
                    # "ndisasm -o" where the page writes the command so
                    # (it then cannot be taken for nasm's own -o)
                    whole = "ndisasm " + m.group(1)
                    named = whole if whole.lower() in "\n".join(p.lines).lower() else m.group(1)
                    out.add(named, "ndisasm:cli-option", p.url, n)

    # Appendix F: every mnemonic at its first table line
    p = get("F")
    if p:
        for n, line in enumerate(p.lines, 1):
            if not p.in_code[n - 1] or p.sec(n) == "F.1.1":
                continue
            m = re.match(r"^([A-Z][A-Za-z0-9_]*)(?:\s|$)", line)
            if m and len(m.group(1)) > 1:
                name = m.group(1)
                out.add(name, "nasm:insn", p.url, n)
                # a condition-code family (Jcc, CMOVcc, SETccZU, CCMPscc,
                # CMPccXADD ...): every concrete form, on the family's line
                for form in cc_forms(name):
                    out.add(form, "nasm:insn-cc(%s)" % name, p.url, n)

    # the manual's Index: every remaining code term
    if index_page is not None:
        by_url = {pg.url: pg for pg in pages}
        for line in index_page.lines:
            if not line.startswith("| `"):
                continue
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if len(cells) < 2:
                continue
            term, refs = cells[0], cells[1]
            link = re.search(r"\]\((https?://[^)\s#]+)(?:#([^)\s]+))?\)", refs)
            if not link:
                continue
            cs = codes(term)
            if not cs:
                continue
            name = cs[0].replace("\\|", "|")
            if out.has(name) or out.has(name.rstrip("()")) or len(name) < 1:
                continue
            # an option family ("--limit-": its members --limit-passes ...
            # come from section 2.1.32) or an option with its argument
            if name.startswith("-") and not good_option(name):
                continue
            # a host or a mailing list the Index names is not a symbol;
            # nor is a fragment of a placeholder ("__?USE_")
            if re.search(r"^(?:www|ftp)\.|\.(?:net|com|org|fi|edu)$|^comp\.", name) or \
                    (name.startswith("__?") and not name.endswith("?__")):
                continue
            pg = by_url.get(link.group(1))
            if pg is None:
                continue
            frag = link.group(2) or ""
            num = frag.split("-", 1)[1] if "-" in frag else ""
            n = None
            if num:
                n = first_mention(pg, cs[0], sec=num)
                if n is None:
                    for hl, _lv, hnum, _t in pg.heads:
                        if hnum == num:
                            n = hl
                            break
            out.add(name, "nasm:index", pg.url, n or 1)


def rows(index, text, anc, log=None):
    """The symbol rows (name, kind, url, line) of the set whose index is
    `index` [(title, url)], reading each page through text(url) / anc(url)
    (the live library, or docsbuild's staged view during an update: the
    same signature as page_symbols.rows plus the anchors)."""
    pages, index_page = [], None
    seen = set()
    for _t, u in index:
        page = u.split("#")[0]
        if page in seen:
            continue
        seen.add(page)
        txt = text(page)
        if not txt:
            continue
        pg = Page(page, txt, anc(page))
        if page.endswith("nasmix.html"):
            index_page = pg
        else:
            pages.append(pg)
    out = Out()
    page_symbols(pages, index_page, out)
    # A row's name must be text of the page it opens (what :DocsGrep finds
    # and docs_grep_audit.lua checks): a spelling the page never writes
    # (the __NASM_VER__ alias of __?NASM_VER?__, "-w+NAME" of a warning the
    # page lists as NAME) is left out rather than invented.
    texts = {pg.url: "\n".join(pg.lines).lower() for pg in pages}
    if index_page is not None:
        texts[index_page.url] = "\n".join(index_page.lines).lower()
    keep, dropped = [], []
    for r in out.rows:
        short = re.sub(r"\(.*$", "", re.split(r"[.:]", r[0])[-1] or r[0]).lower()
        fam = re.fullmatch(r"nasm:insn-cc\((.+)\)", r[1])
        if short in texts.get(r[2], "") or (len(short) <= 2 and r[3] > 1) or \
                (fam and fam.group(1).lower() in texts.get(r[2], "")):
            keep.append(r)
        else:
            dropped.append(r[0])
    if dropped and log:
        log("not page text, left out: %d (%s)" % (len(dropped), " ".join(dropped)))
    return keep


def build_symbols(name):
    out = rows(d.set_urls(name),
               lambda u: d.read_text(os.path.join(d.WEBCACHE, d.sha(u) + ".txt"), None),
               d._anc, log=print)
    path = os.path.join(d.DOCS, name, "symbols.tsv")
    d.write_atomic(path, "".join("%s\t%s\t%s\t%d\n" % r for r in out))
    kinds = {}
    for r in out:
        kinds[r[1]] = kinds.get(r[1], 0) + 1
    print("%s: %d symbols %s" % (path, len(out), kinds))


def main(argv):
    if len(argv) < 2 or argv[1] not in ("index", "symbols"):
        raise SystemExit(__doc__)
    name = argv[2] if len(argv) > 2 else SET
    if argv[1] == "index":
        write_index(name, argv[3] if len(argv) > 3 else BASE)
    else:
        build_symbols(name)


if __name__ == "__main__":
    main(sys.argv)
