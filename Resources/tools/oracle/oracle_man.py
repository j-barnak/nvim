"""Man pages oracle: every manual page installed on this machine, by the
whatis database (`man -k .`: "name (section) - description", one row per
name a page's NAME line declares, links and aliases included), checked in
the :Docs man section it belongs to (man1..man8; 3pm/3ssl/2const/... live
in their base section). The rendered pages are data/man/system/manN.
Each name: its NAME line is found by :DocsGrep manN <name> (need=def), and
the page is the first :DocsFile manN row (file "<name>(<sec>)" / page path).
The default run is man2; VARIANTS: man1 man3 man4 man5 man6 man7 man8
manposix (the POSIX pages, 1posix/3posix/7posix/1p, searched in the "man"
set: they live in the man1/man3/man7 page dirs; the manN runs leave them out).

Besides the whatis names, from the installed roff sources
(/usr/share/man/manN/*):
  * every function / struct / #define / typedef / variable the SYNOPSIS of a
    section 2 or 3 page (and its suffixed and POSIX sections, not the Perl
    3pm/3perl ones) declares (kind man<sec>:synopsis, need=mention: a row
    of the set within the first 5 that shows the name);
  * every NAME-line name whatis left out;
  * every alias page (a `.so` include or a symlink): kind man<sec>:alias,
    need=mention and :DocsFile must list the alias first.
"""
import collections
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

_WHATIS = None


def whatis():
    global _WHATIS
    if _WHATIS is None:
        out = subprocess.run(["man", "-k", "."], capture_output=True, text=True, timeout=300).stdout
        rows = []
        for line in out.splitlines():
            m = re.match(r"^(\S+)\s+\(([^)]+)\)\s+-\s+(.*)$", line)
            if m:
                rows.append(m.groups())
        _WHATIS = rows
    return _WHATIS


def man_version():
    try:
        v = subprocess.run(["man", "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        v = "man"
    return "installed pages (%s), %d whatis entries" % (v, len(whatis()))


POSIX = re.compile(r"posix$|^\dp$")
SYN_SKIP_SECS = ("3pm", "3perl", "3am", "3readline")
C_WORDS = set("""auto break case char const continue default do double else enum extern float for goto if inline int
long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while
_Bool _Complex _Imaginary _Noreturn _Nullable _Nonnull _Atomic _Alignas _Alignof _Generic _Static_assert _Thread_local
bool __attribute__ __restrict __THROW typeof __typeof__ alignas alignof noreturn nullptr constexpr""".split())
FTM = re.compile(r"^_(?:GNU|DEFAULT|BSD|SVID|XOPEN|POSIX|POSIX_C|ISOC\d+|ISOC99|LARGEFILE64|LARGEFILE|FILE_OFFSET|ATFILE|"
                 r"TIME|REENTRANT|THREAD_SAFE|FORTIFY|DYNAMIC_STACK_SIZE)\w*$")


def roff_source(path):
    """(text, so_target) of a man page source (.gz or plain)."""
    import gzip
    try:
        op = gzip.open if path.endswith(".gz") else open
        with op(path, "rt", encoding="utf-8", errors="replace") as fh:
            t = fh.read()
    except OSError:
        return "", None
    m = re.match(r"^\.so\s+(\S+)\s*$", t.strip())
    return t, (m.group(1) if m else None)


def roff_plain(lines):
    """roff request lines -> plain C text (fonts, quotes, escapes dropped)."""
    out = []
    for ln in lines:
        if ln.startswith(('.\\"', "'\\\"", '.\\" ')):
            continue
        ln = re.sub(r"\\f(?:\[[^\]]*\]|\(..|.)", "", ln)
        ln = re.sub(r"\\\*\(..|\\\*\[[^\]]*\]|\\\*.", "", ln)
        ln = ln.replace("\\-", "-").replace("\\&", "").replace("\\c", "").replace("\\~", " ").replace("\\ ", " ")
        ln = ln.replace("\\(em", "-").replace("\\e", "\\")
        m = re.match(r"^\.\s*([A-Za-z]{1,3})\b\s?(.*)$", ln)
        if m:
            if m.group(1) in ("B", "I", "BI", "IB", "BR", "RB", "IR", "RI", "SM", "SB"):
                ln = m.group(2).replace('"', "")
            else:
                continue
        out.append(ln)
    return "\n".join(out)


def page_sections(text):
    """{SECTION NAME: [lines]} of a roff page."""
    secs, cur = {}, None
    for ln in text.split("\n"):
        m = re.match(r'^\.S[Hh]\s+"?([^"]*)"?\s*$', ln)
        if m:
            cur = m.group(1).strip().upper()
            secs.setdefault(cur, [])
            continue
        if cur is not None:
            secs[cur].append(ln)
    return secs


def synopsis_names(lines):
    """[(name, what)] a SYNOPSIS declares: functions, structs, #defines,
    typedefs, variables (the feature-test-macro part is cut)."""
    cut = []
    for ln in lines:
        if re.search(r"Feature Test Macro", ln):
            break
        cut.append(ln)
    t = roff_plain(cut)
    t = re.sub(r"/\*.*?\*/", " ", t, flags=re.S)
    out = []
    for m in re.finditer(r"^\s*#\s*define\s+([A-Za-z_]\w*)", t, re.M):
        if not FTM.match(m.group(1)):
            out.append((m.group(1), "define"))
    t2 = re.sub(r"^\s*#.*$", " ", t, flags=re.M)
    # a declaration: a type word or "*" before the name, a balanced
    # parameter list, then ";" (prose "an (optional) value" is not one)
    for m in re.finditer(r"(?:\b[A-Za-z_]\w*[\s*]+|\*)\s*([A-Za-z_]\w*)\s*\(", t2):
        n = m.group(1)
        if n in C_WORDS or n.startswith("__"):
            continue
        depth, i = 0, m.end() - 1
        while i < len(t2):
            if t2[i] == "(":
                depth += 1
            elif t2[i] == ")":
                depth -= 1
                if not depth:
                    break
            i += 1
        rest = t2[i + 1:i + 80].lstrip()
        rest = re.sub(r"^(?:__attribute__\s*\(\(.*?\)\)|\w+\s*\([^)]*\)\s*)*", "", rest).lstrip()
        if depth == 0 and rest[:1] in (";", "{"):
            out.append((n, "function"))
    for m in re.finditer(r"\b(struct|union|enum)\s+([A-Za-z_]\w*)(?=\s*[{*;),]|\s+\**\s*[A-Za-z_]\w*\s*[;,)\[])", t2):
        out.append((m.group(2), m.group(1)))
    for m in re.finditer(r"\btypedef\b[^;{]*?\b([A-Za-z_]\w*)\s*;", t2):
        out.append((m.group(1), "typedef"))
    # typedef struct { ... } name;  (the members are not names of the page)
    for m in re.finditer(r"\btypedef\s+(?:struct|union|enum)\b[^{;]*\{", t2):
        depth, i = 0, m.end() - 1
        while i < len(t2):
            depth += {"{": 1, "}": -1}.get(t2[i], 0)
            if depth == 0:
                break
            i += 1
        mm = re.match(r"\}\s*\**\s*([A-Za-z_]\w*)\s*;", t2[i:i + 80])
        if mm:
            out.append((mm.group(1), "typedef"))
    for m in re.finditer(r"^\s*extern\s+[^;(]*?\b([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;", t2, re.M):
        out.append((m.group(1), "variable"))
    seen, res = set(), []
    for n, w in out:
        if n not in seen and n not in C_WORDS and len(n) > 1:
            seen.add(n)
            res.append((n, w))
    return res


def name_line_names(lines):
    t = roff_plain(lines)
    t = " ".join(t.split())
    head = re.split(r"\s+-\s+|\s+\\-\s+|\s+\u2014\s+", t, 1)[0]
    return [n.strip() for n in head.split(",") if re.match(r"^[\w.:+-]+$", n.strip())]


_SRC = {}


def source_pages(base):
    """Every page file of /usr/share/man/man<base>: [(name, sec, kind, path,
    target)] kind page|alias (target: the page an alias shows)."""
    if base in _SRC:
        return _SRC[base]
    d = "/usr/share/man/man" + base
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        m = re.match(r"^(.+)\.(%s\w*)(?:\.gz)?$" % base, f)
        if not m:
            continue
        p = os.path.join(d, f)
        if os.path.islink(p):
            tgt = os.path.basename(os.path.realpath(p))
            out.append((m.group(1), m.group(2), "alias", p, re.sub(r"\.gz$", "", tgt)))
            continue
        text, so = roff_source(p)
        if so:
            out.append((m.group(1), m.group(2), "alias", p, os.path.basename(so)))
        else:
            out.append((m.group(1), m.group(2), "page", p, text))
    _SRC[base] = out
    return out


def make_extract(sec, posix=False):
    def extract(tree):
        rows = []
        seen = set()
        bases = "137" if posix else sec
        for name, s, desc in whatis():
            if s[:1] not in bases or name.endswith("..."):
                continue   # (whatis truncates very long names with "...")
            if bool(POSIX.search(s)) != posix:
                continue
            page = os.path.join(R.DATA, "man", "system", "man" + sec, "%s.%s.txt" % (name, s))
            rows.append({"name": name, "kind": "man" + s, "where": "%s(%s)" % (name, s), "cls": "documented",
                         # the NAME line lists every name a page documents
                         # ("CPU_SET, CPU_CLR, ... - macros for ..."): any
                         # row showing the name there counts
                         "need": "mention", "file": name, "evidence": "whatis: %s (%s) - %s" % (name, s, desc[:60]),
                         "page_exists": os.path.isfile(page)})
            seen.add(name)
        for b in bases:
            for name, s, kind, path, x in source_pages(b):
                if bool(POSIX.search(s)) != posix:
                    continue
                where = "%s(%s)" % (name, s)
                if kind == "alias":
                    if name not in seen:
                        seen.add(name)
                        rows.append({"name": name, "kind": "man%s:alias" % s, "where": where, "cls": "documented",
                                     "need": "mention", "file": name, "evidence": "%s -> %s" % (os.path.basename(path), x)})
                    continue
                secs = page_sections(x)
                for n in name_line_names(secs.get("NAME", [])):
                    if n not in seen:
                        seen.add(n)
                        rows.append({"name": n, "kind": "man%s:name" % s, "where": where, "cls": "documented",
                                     "need": "mention", "evidence": "NAME line of %s" % where})
                if s[:1] in "23" and s not in SYN_SKIP_SECS:
                    for n, what in synopsis_names(secs.get("SYNOPSIS", [])):
                        if n not in seen:
                            seen.add(n)
                            rows.append({"name": n, "kind": "man%s:synopsis" % s, "where": where, "cls": "documented",
                                         "need": "mention", "evidence": "SYNOPSIS of %s: %s" % (where, what)})
        return rows
    return extract


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"/man%s/" % row["kind"][3]


PROJECT = "man2"
SCOPE = "man2"
extract = make_extract("2")


def version():
    return man_version()


def tree():
    return "/usr/share/man"


def VARIANTS():
    return [R.variant("man" + s, "man" + s, man_version, "/usr/share/man", make_extract(s), classify, expected_page)
            for s in "1345678"] + \
        [R.variant("manposix", "man", man_version, "/usr/share/man", make_extract("", posix=True), classify,
                   lambda row: r"/man[137]/[^/]*(?:posix|\.\dp)\.")]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["man"] + sys.argv[1:]))
