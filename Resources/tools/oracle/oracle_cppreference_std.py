"""cppreference cross-check against the standards themselves (the
cppreference oracle reads cppreference-doc's index XML, which lags the
site): every library name the newest standards declare, checked against
that index and then against :Docs cppreference.

  C++  the working draft source (github.com/cplusplus/draft) at n5054, the
       draft whose __cplusplus is 202603L (C++26, the newest standard the
       pages mark: "(since C++26)"): its library index entries
       \\indexlibraryglobal / \\libglobal / \\indexlibrary{\\idxcode{..}}
       (global names), \\indexlibrarymember / \\libmember (members, with
       their class) and \\libheader / \\libheaderdef (headers);
       \\indexlibraryzombie names (removed, [zombie.names]) are not taken.
  C    the C23 draft N3220 (ISO/IEC 9899:2024 working draft, the document
       :Docs cstd shows) Annex B "Library summary": every macro, type and
       function of every header.

A name cppreference-doc's index already lists (same last component; a
member under a class of the same name) is the cppreference oracle's and is
only counted here. For the rest, "does cppreference have a page" is asked
of the live site's own indexes (fetched once into LIVE, 1 request/s):
cpp/symbol_index and its 22 namespace sub-indexes, c/index, cpp/header,
c/header - a blue link is a page, a red link (class="new", "page does not
exist") or no link is none - and, for a member, the live page of its class
(a link to <class page>/<member>, or the member named on it).
  documented  = cppreference has a page (or a section of its class page)
                for it: need=mention through :DocsGrep cppreference; members
                at any rank. A miss = :Docs lacks a page upstream has.
  source-only = in the standard, no cppreference page (red link / not in the
                indexes): NOT_UPSTREAM; the runner still records whether any
                :Docs page text mentions it (found=docs)
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cppreference-std"
SCOPE = "cppreference"
CPP_TAG = "n5054"
C_DOC = "n3220"
FROZEN = os.path.join(R.OC.FROZEN, "cppreference")
LIVE = os.path.join(R.FETCH, "cppreference-live-2026-12-01")
SITE = "https://en.cppreference.com"
SUBS = ["chrono", "chrono_literals", "complex_literals", "contracts", "execution", "expos", "filesystem", "linalg",
        "literals", "macro", "meta", "numbers", "placeholders", "pmr", "ranges", "regex_constants", "rel_ops",
        "string_literals", "string_view_literals", "this_thread", "views", "zombie_names"]


def version():
    return "C++ draft %s + C %s" % (CPP_TAG, C_DOC.upper())


def tree():
    t = R.tree_at("cppdraft", "https://github.com/cplusplus/draft", CPP_TAG, ["/source/"])
    c = os.path.join(R.FETCH, "c-" + C_DOC)
    if not os.path.isfile(os.path.join(c, C_DOC + ".txt")):
        import subprocess
        os.makedirs(c, exist_ok=True)
        pdf = os.path.join(c, C_DOC + ".pdf")
        subprocess.run(["curl", "-fsSL", "-o", pdf, "https://www.open-std.org/jtc1/sc22/wg14/www/docs/%s.pdf" % C_DOC],
                       check=True, timeout=600)
        subprocess.run(["pdftotext", "-layout", pdf, os.path.join(c, C_DOC + ".txt")], check=True, timeout=600)
    return t


def _fetch(path):
    """SITE/path -> html, cached under LIVE (a page fetched once)."""
    import subprocess
    import time
    f = os.path.join(LIVE, path.strip("/").replace("/", "__") + ".html")
    if not os.path.isfile(f):
        os.makedirs(LIVE, exist_ok=True)
        time.sleep(1.0)
        p = subprocess.run(["curl", "-sL", "-A", "Mozilla/5.0 (docs oracle)", "-o", f + ".tmp", "-w", "%{http_code}",
                            SITE + "/" + path.strip("/")], capture_output=True, text=True, timeout=120)
        if p.stdout.strip() not in ("200", "404"):
            raise RuntimeError("cppreference fetch %s: HTTP %s" % (path, p.stdout))
        os.replace(f + ".tmp", f)
    return open(f, encoding="utf-8", errors="replace").read()


_LINK_TT = re.compile(r'<a href="([^"]*)"((?: class="new")?)[^>]*>\s*<tt>([^<]*)</tt>')


def _tt_names(html):
    """{name: (has page, href)} of an index page's <tt> entries."""
    import html as H
    out = {}
    linked = set()
    for m in _LINK_TT.finditer(html):
        n = re.sub(r"(&lt;&gt;|<>|\(\))+$", "", H.unescape(m.group(3)).strip()).replace("<>", "")
        n = re.sub(r"\(\)$", "", n)
        ok = not m.group(2) and "redlink=1" not in m.group(1)
        prev = out.get(n)
        if not prev or (ok and not prev[0]):
            out[n] = (ok, m.group(1))
        linked.add(m.start())
    for m in re.finditer(r"<tt>([^<]*)</tt>", html):
        n = re.sub(r"(&lt;&gt;|\(\))+$", "", H.unescape(m.group(1)).strip())
        out.setdefault(n, (False, ""))
    return out


def live_index():
    """{"cpp": {last name: (page?, href)}, "c": {...}, "headers": {name: page?}}"""
    cpp = {}
    for sub in [""] + ["/" + x for x in SUBS]:
        if sub in ("/zombie_names", "/expos"):
            continue   # removed names; exposition-only names (cw, has_parent, is_base ...) are no API
        for n, v in _tt_names(_fetch("cpp/symbol_index" + sub)).items():
            k = n.split("::")[-1]
            if k not in cpp or (v[0] and not cpp[k][0]):
                cpp[k] = v
    c = {}
    for n, v in _tt_names(_fetch("c/index")).items():
        if n not in c or (v[0] and not c[n][0]):
            c[n] = v
    headers = {}
    for path in ("cpp/header", "c/header"):
        h = _fetch(path)
        for m in re.finditer(r'<a href="([^"]*)"((?: class="new")?)[^>]*>(?:<(?:code|tt|span)[^>]*>)*&lt;([\w./]+)&gt;', h):
            ok = not m.group(2) and "redlink=1" not in m.group(1)
            headers[m.group(3)] = headers.get(m.group(3), False) or ok
    return {"cpp": cpp, "c": c, "headers": headers}


def live_member(cls_href, cls, member):
    """Does the live page of the class (its symbol-index link) document member?"""
    if not cls_href or not cls_href.startswith("/"):
        return None
    h = _fetch(cls_href)
    base = cls_href.rstrip("/")
    if re.search(r'href="%s/[^"]*"[^>]*>\s*(?:<span[^>]*>)?\s*%s\b' % (re.escape(base), re.escape(member)), h):
        return True
    return re.search(r"(?<![\w])%s(?![\w])" % re.escape(member), re.sub(r"<[^>]+>", " ", h)) is not None


def _clean(s):
    s = re.sub(r"\\(?:placeholder|exposid|tcode|idxcode|exposidnc|placeholdernc|deflibconcept|libconcept)\{([^{}]*)\}",
               r"\1", s)
    s = s.replace("\\&", "&").replace("\\#", "#").replace("\\_", "_").replace("\\~", "~").replace("\\textasciitilde", "~")
    s = re.sub(r"@.*$", "", s)
    s = re.sub(r"\s*!.*$", "", s)
    return s.strip()


def _base(s):
    """`atomic_ref<integral-type>` -> atomic_ref; `begin(C&)` -> begin;
    `operator""s` stays an operator."""
    s = _clean(s)
    if s.startswith("operator"):
        return re.sub(r"\(.*$", "", s).strip()
    s = re.sub(r"<.*$", "", s)
    s = re.sub(r"\(.*$", "", s)
    s = s.split("::")[-1].strip()
    return s if re.match(r"^[A-Za-z_~][\w]*$", s) else ""


def _arg(t, i):
    """The brace group starting at t[i] == '{' -> (text, end)."""
    d, j = 0, i
    while j < len(t):
        if t[j] == "{":
            d += 1
        elif t[j] == "}":
            d -= 1
            if d == 0:
                return t[i + 1:j], j + 1
        j += 1
    return t[i + 1:], len(t)


def cpp_names(tree):
    """-> {globals: {name: file:line}, members: {(class, member): file:line},
    headers: {name: file:line}, zombies: set}"""
    src = os.path.join(tree, "source")
    g, m, h, z = {}, {}, {}, set()
    rx = re.compile(r"\\(indexlibraryglobal|libglobal|indexlibrary|indexlibrarymember|indexlibrarymemberx|libmember|"
                    r"indexlibraryzombie|libheader|libheaderdef|indexheader|libheaderx|indexlibraryboth)\{")
    for f in sorted(os.listdir(src)):
        if not f.endswith(".tex") or f in ("macros.tex", "config.tex", "back.tex", "front.tex"):
            continue
        t = open(os.path.join(src, f), encoding="utf-8", errors="replace").read()
        for mm in rx.finditer(t):
            cmd = mm.group(1)
            a1, e = _arg(t, mm.end() - 1)
            line = t.count("\n", 0, mm.start()) + 1
            where = "source/%s:%d" % (f, line)
            if cmd in ("indexlibrarymember", "indexlibrarymemberx", "libmember", "indexlibraryboth"):
                a2, _e = _arg(t, e) if e < len(t) and t[e] == "{" else ("", e)
                mem, cls = _base(a1), _base(a2)
                if mem and cls:
                    m.setdefault((cls, mem), where)
            elif cmd == "indexlibraryzombie":
                z.add(_base(a1))
            elif cmd in ("libheader", "libheaderdef", "indexheader", "libheaderx"):
                n = _clean(a1)
                if re.match(r"^[\w./]+$", n):
                    h.setdefault(n, where)
            else:
                if cmd == "indexlibrary":
                    mm2 = re.match(r"\s*\\idxcode\{", a1)
                    if not mm2:
                        continue
                    inner, _e = _arg(a1, mm2.end() - 1)
                    rest = a1[_e:]
                    n = _base(inner)
                    # \indexlibrary{\idxcode{X}!\idxcode{y}}: member y of X
                    sub = re.match(r"\s*!\s*\\idxcode\{", rest)
                    if sub:
                        inner2, _e2 = _arg(rest, sub.end() - 1)
                        mem = _base(inner2)
                        if n and mem:
                            m.setdefault((n, mem), where)
                        continue
                else:
                    n = _base(a1)
                if n:
                    g.setdefault(n, where)
    for n in z:
        g.pop(n, None)
    for n in [n for n in g if PLACEHOLDER.search(n)]:
        g.pop(n)   # PRIdLEASTN, intN_t: families the draft writes with a placeholder
    return {"globals": g, "members": m, "headers": h, "zombies": z}


C_SKIP = set("""void char short int long float double signed unsigned const volatile restrict struct union enum
complex imaginary _Complex _Imaginary _Bool bool typedef static inline extern register auto sizeof _Noreturn
noreturn on off switch pragma STDC default define if else size errno_t rsize_t""".split())


PROSE = set("""the a an are is be of and or to in for with that this these those as by on following
before after when which not if may shall each all any its it their than other""".split())
PLACEHOLDER = re.compile(r"(?:^|[a-z_])N(?:x)?(?:_|$)|N(?:x)?_[A-Z]|_FloatN|_DecimalN|fN|dN|LEASTN$|FASTN$|^(?:N|M|K|X|Y|T|D|F)$")


def c_names(cdir):
    """N3220 Annex B -> {name: (header, line)}"""
    lines = open(os.path.join(cdir, C_DOC + ".txt"), encoding="utf-8", errors="replace").read().split("\n")
    start = next(i for i, l in enumerate(lines) if re.match(r"^\s{20,}Annex B\s*$", l))
    end = next(i for i, l in enumerate(lines) if i > start and re.match(r"^\s{20,}Annex C\s*$", l))
    out, hdr = {}, None
    for i in range(start, end):
        l = lines[i]
        hm = re.match(r"^B\.\d+\s+.*<([\w/]+\.h)>", l)
        if hm:
            hdr = hm.group(1)
            continue
        if not hdr or re.search(r"©|§ B\.|ISO/IEC 9899|N3220", l) or not l.strip():
            continue
        if l.lstrip().startswith("#pragma"):
            continue
        if "(" in l or ";" in l:
            # a declaration: the name before the parameter list (function
            # pointers: (*name)), typedef'd names before ';'
            for fm in re.finditer(r"([A-Za-z_]\w*)\s*\(", l):
                n = fm.group(1)
                if n not in C_SKIP:
                    out.setdefault(n, (hdr, i + 1))
                break
        else:
            words = re.findall(r"[A-Za-z_]\w*", l)
            if len(words) >= 4 and sum(w.lower() in PROSE for w in words) >= 2:
                continue   # a sentence of the Annex, not a list of names
            for n in words:
                if n not in C_SKIP:
                    out.setdefault(n, (hdr, i + 1))
    # placeholders (strtofN, _DecimalN, DECN_MAX, FLTN_...) are families, not names
    # "Characteristics", "Macros": heading words of the Annex, not names
    return {n: v for n, v in out.items() if not PLACEHOLDER.search(n) and not re.match(r"^[A-Z][a-z]+$", n)
            and n not in ("filename",)}


def _xml():
    t = R.tree_at("cppreference-doc", "https://github.com/p12tic/cppreference-doc", "master",
                  ["/index-functions-cpp.xml", "/index-functions-c.xml"])
    last, members, cnames = set(), set(), set()
    for fname, lang in (("index-functions-cpp.xml", "c++"), ("index-functions-c.xml", "c")):
        root = ET.parse(os.path.join(t, fname)).getroot()
        for el in root:
            name = re.sub(r"\s*\([^)]*\)\s*$", "", el.get("name") or "")
            if not name:
                continue
            if lang == "c":
                cnames.add(name)
            ln = name.split("::")[-1]
            last.add(ln)
            for m in el:
                if m.get("name"):
                    members.add((ln, m.get("name")))
    return last, members, cnames


def _docs_names():
    """Names :Docs cppreference shows: :DocsSymbol rows (last component) and
    :DocsFile titles' names."""
    names, titles = set(), set()
    try:
        for ln in open(os.path.join(FROZEN, "symbols.tsv"), encoding="utf-8", errors="replace"):
            n = ln.split("\t")[0]
            names.add(re.sub(r"<.*$", "", n).split("::")[-1])
            names.add(n)
        for ln in open(os.path.join(FROZEN, "index.tsv"), encoding="utf-8", errors="replace"):
            f = ln.split("\t")
            title = f[1] if len(f) > 2 else f[0]
            for part in re.split(r",\s*", title):
                part = re.sub(r"\(.*?\)|<[^<>]*>", "", part).strip()
                titles.add(part.split("::")[-1].strip())
                titles.add(part)
    except OSError:
        pass
    return names | titles


def _header_titles():
    out = set()
    try:
        for ln in open(os.path.join(FROZEN, "index.tsv"), encoding="utf-8", errors="replace"):
            for h in re.findall(r"header <([\w./]+)>", ln):
                out.add(h)
    except OSError:
        pass
    return out


def extract(tree):
    last, xmembers, xc = _xml()
    shown = _docs_names()
    live = live_index()
    rows = []
    cn = cpp_names(tree)
    stats = {"cpp-global": [0, 0], "cpp-member": [0, 0], "header": [0, 0], "c": [0, 0]}

    def row(name, kind, where, page, url, member=False, parent=None):
        r = {"name": name, "kind": kind, "where": where}
        if member:
            r["member"] = True
            r["parent"] = parent
        on_docs = name in shown or bool(parent and ("%s::%s" % (parent, name)) in shown)
        if page:
            r.update(cls="documented", need="mention", evidence="live cppreference: %s%s" % (SITE, url or ""),
                     note="" if on_docs else "no :DocsSymbol/:DocsFile row names it")
        else:
            r.update(cls="source-only", note="in the standard (%s); %s" % (
                where, "red link on the live symbol index (page does not exist)" if url else
                "not on the live cppreference indexes"))
        rows.append(r)

    for n, where in sorted(cn["globals"].items()):
        stats["cpp-global"][0] += 1
        if n in last:
            stats["cpp-global"][1] += 1
            continue
        ok, href = live["cpp"].get(n, (False, ""))
        row(n, "c++std:global", where, ok, href)
    by_member = {}
    for (c, mname), where in sorted(cn["members"].items()):
        stats["cpp-member"][0] += 1
        if (c, mname) in xmembers:
            stats["cpp-member"][1] += 1
            continue
        by_member.setdefault(mname, []).append((c, where))
    for mname, cl in sorted(by_member.items()):
        page, url = False, ""
        for c, _w in cl:
            ok, href = live["cpp"].get(c, (False, ""))
            if ok and live_member(href, c, mname):
                page, url = True, href
                break
        c, where = cl[0]
        row(mname, "c++std:member", "%s (of %s)" % (where, ", ".join(sorted({x for x, _w in cl}))[:200]), page, url,
            member=True, parent=c)
    hdrs = _header_titles()
    for n, where in sorted(cn["headers"].items()):
        stats["header"][0] += 1
        if n in hdrs:
            stats["header"][1] += 1
            continue
        ok = live["headers"].get(n, False)
        r = {"name": "<%s>" % n, "kind": "c++std:header", "where": where}
        if ok:
            r.update(cls="documented", need="mention", query="Standard library header <%s>" % n,
                     evidence="live cppreference header page", note="no 'Standard library header <%s>' page in :Docs" % n)
        else:
            r.update(cls="source-only", note="no cppreference header page")
        rows.append(r)
    cdir = os.path.join(R.FETCH, "c-" + C_DOC)
    for n, (hdr, ln) in sorted(c_names(cdir).items()):
        stats["c"][0] += 1
        if n in xc or n in last:
            stats["c"][1] += 1
            continue
        ok, href = live["c"].get(n, (False, ""))
        row(n, "c23:" + ("macro" if n.isupper() or n.startswith("__") else "name"), "N3220 Annex B <%s> line %d" % (hdr, ln),
            ok, href)
    extract.stats = stats
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
