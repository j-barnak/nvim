"""Artifact detectors for rendered pydoc pages (Resources/tools/pydoc_browse.py):
one class of defect each, shared by test_pydoc_browser.py and the audit sweep
(render every module, then `artifacts(md, data)` per page).

`data` is the introspection the page was made from (pydoc_browse.py render
with PYDOC_KEEP_JSON); the docstrings in it are the ground truth for code
lines and line-oriented entries.
"""
import collections
import re

ENTRY = re.compile(r"^\s*[\w.()\[\]*,/<>]+(?:\s+(?:--?|\u2013)\s+\S|:\s{2,}\S)")


def docs_of(data):
    out = []
    if data.get("doc"):
        out.append(("module", data["doc"]))

    def cls_docs(c, pre):
        if c.get("doc"):
            out.append((pre + c["name"], c["doc"]))
        for m in c.get("members") or []:
            if m.get("kind") in ("class", "exception"):
                cls_docs(m, pre + c["name"] + ".")
            else:
                if m.get("doc"):
                    out.append((pre + c["name"] + "." + m["name"], m["doc"]))
                for _s, od in m.get("overloads") or []:
                    if od:
                        out.append((pre + c["name"] + "." + m["name"], od))
    for c in data.get("classes") or []:
        cls_docs(c, "")
    for f in data.get("functions") or []:
        if f.get("doc"):
            out.append((f["name"], f["doc"]))
        for _s, od in f.get("overloads") or []:
            if od:
                out.append((f["name"], od))
    for v in data.get("data") or []:
        if v.get("doc"):
            out.append((v["name"], v["doc"]))
    return out


def ind(l):
    return len(l) - len(l.lstrip(" "))


def code_lines(doc):
    """doctest and :: literal block lines of a docstring."""
    lines = doc.replace("\t", "    ").split("\n")
    out = []
    i = 0
    while i < len(lines):
        l = lines[i]
        s = l.strip()
        if s.startswith(">>>"):
            base = ind(l)
            while i < len(lines) and lines[i].strip():
                x = lines[i][base:] if lines[i][:base].strip() == "" else lines[i].strip()
                x = re.sub(r"\s*#\s*doctest:.+$", "", x)
                if x.strip() == "<BLANKLINE>":
                    x = ""
                out.append(x.rstrip())
                i += 1
            continue
        if s.endswith("::") and not s.startswith(".."):
            base = ind(l)
            mi = re.match(r"^(\s*)([-*+]|\d+[.)])(\s+)", l)
            if mi:
                base = len(mi.group(0)) - 1  # (a list item's text column)
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and ind(lines[j]) > base:
                bi = ind(lines[j])
                k = j
                while k < len(lines) and (not lines[k].strip() or ind(lines[k]) >= bi):
                    if lines[k].strip():
                        out.append(lines[k][bi:].rstrip() if ind(lines[k]) >= bi else lines[k].strip())
                    k += 1
                i = k
                continue
        i += 1
    # (an empty prompt closing a doctest shows nothing; doctest flags are
    # trimmed, as Sphinx does)
    out = [re.sub(r"\s*#\s*doctest:.+$", "", x) if x.lstrip().startswith((">>>", "...")) else x for x in out]
    out = ["" if x.strip() == "<BLANKLINE>" else x for x in out]
    # (a Markdown fence's own marker lines are no code)
    return [x for x in out if x.strip() and x.strip() != ">>>" and not re.match(r"^\s*(`{3,}|~{3,})", x)]


def entry_runs(doc):
    lines = doc.replace("\t", "    ").split("\n")
    runs, cur = [], []
    for l in lines:
        if ENTRY.match(l) and not l.lstrip().startswith((">>>", "...", ":", "-", "*")):
            cur.append(l)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def norm(t):
    """Words only (markup, quotes and escapes dropped), for comparing text."""
    return " ".join(re.sub(r"[^\w]+", " ", t.replace("\u2019", "'")).split())


def fences(md):
    """Every line inside a code fence (a fence inside a "> " quote too, its
    quote markers taken off), as written and stripped."""
    out, inf, mark, pre = set(), False, None, ""
    for l in md.split("\n"):
        m = re.match(r"^((?:\s*> ?)*)\s*(`{3,}|~{3,})(.*)$", l)
        if m and not inf:
            inf, mark, pre = True, m.group(2), m.group(1)
            continue
        if inf:
            body = l[len(pre):] if l.startswith(pre) else l
            if re.match(r"^\s*" + re.escape(mark[0]) + r"{%d,}\s*$" % len(mark), body):
                inf = False
                continue
            out.add(body.rstrip())
            out.add(body.strip())
    return out


def artifacts(md, data, mod=""):
    """-> [(class, detail)] of the defects on page `md`."""
    found = collections.defaultdict(list)

    def hit(cls, _mod, what):
        found[cls].append(what)
    lines = md.split("\n")
    fl = fences(md)
    flat = set(x.strip() for x in fl)
    inf = False
    for i, l in enumerate(lines):
        if l.lstrip().startswith("```"):
            inf = not inf
            continue
        if inf:
            continue
        if l.startswith("#"):
            spans = re.match(r"^#{1,6} (.*)$", l)
            if spans:
                t = spans.group(1)
                tt = re.sub(r"``.*?``", "", t)
                if t.startswith("`") and (tt.count("`") % 2 or not t.endswith("`") and "`](" not in t):
                    hit("heading_backticks", mod, l[:150])
            if re.match(r"^#{2} ", l):
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j >= len(lines) or re.match(r"^#{1,2} ", lines[j]):
                    hit("empty_section", mod, l)
    # text-level artifacts (outside fences, outside code spans)
    inf = False
    inmath = False
    heads_seen = collections.Counter()
    parents = []
    tbl = []
    in_math = False
    for i, l in enumerate(lines + [""]):
        if l.lstrip().startswith("```"):
            inf = not inf
            continue
        if inf:
            continue
        if l.strip() == "$$":
            inmath = not inmath
            continue
        if inmath:
            continue  # (display math is TeX)
        if l.startswith("|"):
            tbl.append(l)
        else:
            if tbl:
                cols = {x.count("|") - x.count("\\|") for x in tbl}
                if len(cols) > 1:
                    hit("broken_table", mod, tbl[0][:120])
            tbl = []
        if l.startswith("Traceback (most recent call last)"):
            hit("traceback_on_page", mod, l)
        if re.match(r"^\s*(>\s*)*\$\$\s*$", l):
            in_math = not in_math
            continue
        if in_math:
            continue  # (TeX in a display formula: its backslashes are TeX)
        t = re.sub(r"``.*?``|`[^`]*`", "", l)
        t = re.sub(r"\]\([^)]*\)", "]", t)
        t = re.sub(r"\$\$.*?\$\$|\$[^$\n]+\$", "", t)  # (math)
        # ruling 13 (md_unescape): no escape outside code but "\|" in a table
        # and a "*" / "_" that would open emphasis
        te = t if not re.match(r"^\s*(>\s*)*\|", l) else t.replace("\\|", "")
        te = re.sub(r"\$\$.*?\$\$|\$[^$\n]+\$", "", te)
        for me in re.finditer(r"\\(.)", te.replace("\\\\", "")):
            ch = me.group(1)
            nxt = te[me.end():me.end() + 1]
            if ch in "*_" and nxt and not nxt.isspace():
                continue  # (it would open emphasis)
            if not re.sub(r"^\s*(>\s*)*", "", te[:me.start()]) and ch in "#->+=":
                continue  # (a line that would be a heading / list / quote: needed)
            if ch in ".)" and re.fullmatch(r"\s*(>\s*)*\d+", te[:me.start()]):
                continue  # ("1\." would start a numbered list)
            # (an escape is "\\" before ASCII punctuation: "‘\\’" is the
            # character "\\" quoted, as written)
            if ch.isascii() and not ch.isalnum() and not ch.isspace():
                hit("stray_escape", mod, l[:150])
                break
        if re.search(r"\\\\\\", t):  # (three backslashes: an escape escaped again)
            hit("double_escape", mod, l[:150])
        if re.search(r"(?<![\w`]):(?:py:)?(?:class|meth|func|mod|attr|data|exc|obj|const|ref|doc|term|any|samp|file|envvar|option|program|kbd|abbr|pep|rfc|math|sub|sup|c:\w+|cpp:\w+):`", l):
            hit("rest_role", mod, l[:150])
        if re.search(r"(?<![|\w\\])\|[A-Za-z_][\w.]*\|(?![|\w])", t) and not l.startswith("|"):
            hit("rest_subst", mod, l[:150])
        if re.match(r"^\s*\.\. [\w:-]+::", l) or re.match(r"^\s*\.\. _[\w-]+:", l) or re.match(r"^\s*\.\. \|", l):
            hit("rest_directive", mod, l[:150])
        if re.match(r"^\s*\+[-=+]{3,}\+\s*$", l) or re.match(r"^\s*={3,}( +={3,})+\s*$", l):
            hit("grid_table_residue", mod, l[:150])
        if re.match(r"^#{1,6}\s*$", l) or re.match(r"^#{1,6} ``\s*$", l):
            hit("empty_heading", mod, l)
        mh = re.match(r"^(#{1,6}) ", l)
        if mh:
            lvl = len(mh.group(1))
            parents = [p for p in parents if p[0] < lvl] + [(lvl, l)]
        if re.match(r"^#{2,6} `", l):
            # (the same heading twice under one parent: format_usage() of
            # two classes is two members)
            heads_seen[(tuple(p[1] for p in parents[:-1]), l)] += 1
            if re.search(r"`[^`]*\w\(self\b", l) and "staticmethod" not in l and not l.startswith("### `" ):
                hit("self_in_signature", mod, l[:150])
            if " at 0x" in l:
                hit("address_in_signature", mod, l[:150])
        if re.search(r"\\\\[A-Za-z0-9]", t) and not l.startswith("#"):
            hit("stray_backslash", mod, l[:150])
    for (_p, h), n in heads_seen.items():
        if n > 1:
            hit("duplicate_heading", mod, "%dx %s" % (n, h[:120]))
    # (prose lines only: lines inside code blocks are lines of their own)
    normed, _inf = [], False
    for x in lines:
        if re.match(r"^((?:\s*> ?)*)\s*(`{3,}|~{3,})", x):
            _inf = not _inf
            continue
        if not _inf and not x.startswith("#"):  # (a heading shows a value, not entries)
            normed.append(norm(x))
    for who, doc in docs_of(data):
        for c in code_lines(doc):
            if c not in fl and c.strip() not in flat:
                hit("code_line_lost", mod, "%s: %r" % (who, c[:100]))
                break
        for run in entry_runs(doc):
            for a, b in zip(run, run[1:]):
                na = norm(a)
                nb = " ".join(norm(b).split()[:3])
                if na and nb and any((na + " " + nb) in nl for nl in normed):
                    hit("entries_joined", mod, "%s: %r + %r" % (who, a.strip()[:50], b.strip()[:30]))
                    break
    return found
