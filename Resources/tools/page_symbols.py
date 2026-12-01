#!/usr/bin/env python3
"""Symbol rows read from the rendered pages of a frozen set, for the sets
whose site publishes no objects.inv / doxygen tag file / rustdoc index
(docsbuild.py compute_symbols, symbol source "pages:<profile>").

    rows(profile, index, text) -> [(name, kind, url, line)]
      index   [(title, url)] of the set (pages that exist)
      text    url -> the page's markdown

What counts as a definition, in every profile (the converter's rulings make
these shapes uniform across generators):

  heading   a heading holding a signature as one code span (ruling 12):
            "#### `miasm.core.asmblock.AsmCFG.add_block(...)`" -> the dotted
            name before "(".
  item      a list item that opens with a code span or a bold signature and
            then explains it: "- `Interceptor.attach(target, callbacks)`: ..."
            (Frida), "- **void addCallback(CALLBACK kind, function cb)**"
            (Triton's doxygen pages, return type dropped).
  help      a command's help line inside a listing: "| pds [<n_bytes>]  #
            Summarize N bytes" or "Usage: e[?]  # List/get/set ..." (Rizin):
            the command word.

Profile extras:

  x86       the mnemonic of every index row ("[VMX Instruction] VMLAUNCH —
            ..." -> VMLAUNCH, kind insn), at the top of its page.
  apilinks  link texts that name an API and point into the project's doxygen
            reference ("[dr_insert_clean_call()](https://dynamorio.org/
            dr__ir__utils_8h.html#...)"): the first page of the set that
            links it (kind api; DynamoRIO's guide, whose API pages are not in
            the set).
  calls:RE  names the tutorials call in their code (fenced listings), for
            sets that are tutorials with no reference pages (Qiling's
            ql.mem.map, Capstone's cs_disasm / CS_OPT_DETAIL, Binary Ninja's
            bv.get_functions_at): each name once, at the first section
            heading above its first use (kind "used in"), so the row lands
            on the section that explains it.

A profile is a ";"-joined list: "defs", "defs;apilinks",
"defs;calls:<regex>", "x86". Names are deduplicated per page.
"""
import re

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
SIG_HEAD = re.compile(r"^(#{1,6})\s+(?:(?:class|def|function|method|property|exception|struct|enum|"
                      r"macro|type|var|const|attribute|data|module)\s+)?`([^`]+)`")
# a heading that is a signature without the code span: "### class
# SymbolicExecutionEngine(object)", "### ql.hook_address(*callback*: Callable, ...)"
PLAIN_SIG = re.compile(r"^#{1,6}\s+(?:(?:class|def|function|method|property)\s+)?"
                       r"([A-Za-z_][\w]*(?:(?:\.|::)[A-Za-z_]\w*)*)\s*\(.*\)\s*(?:->.*)?$")
ITEM = re.compile(r"^\s*[-*]\s+(?:`([^`]+)`|\*\*(.+?)\*\*)\s*(?::|—|–|-\s|\s*$)")
HELP = re.compile(r"^\|?\s*(?:Usage:\s*)?([A-Za-z.?!=/*~][^\s#|]*)(?:\s+[^#]*?)?\s+#\s+\S")
IDENT = r"[A-Za-z_~][\w$]*(?:(?:\.|::)[A-Za-z_~][\w$]*)*"
APILINK = re.compile(r"\[`?(" + IDENT + r")(?:\(\))?`?\]\((https?://[^)\s]*(?:group__|struct_|class_|_8h\.html|"
                     r"namespace)[^)\s]*)\)")
X86 = re.compile(r"^(?:\[[^\]]*\]\s*)?([A-Z][A-Za-z0-9]*(?:cc)?)\b")
KEYWORDS = {"const", "static", "inline", "virtual", "unsigned", "signed", "struct", "enum", "class",
            "def", "async", "function", "new", "void", "public", "private", "protected", "extern",
            "property", "classmethod", "staticmethod", "abstract", "final", "typedef", "union"}


def sig_name(sig):
    """The defined name in a signature: the identifier before the first "("
    (return types and keywords before it dropped), else the leading dotted
    identifier."""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", sig)    # link texts only
    s = s.strip()
    i = s.find("(")
    head = s[:i] if i > 0 else s
    m = re.findall(IDENT, head)
    m = [x for x in m if x not in KEYWORDS]
    if not m:
        return None
    name = m[-1] if i > 0 else m[0]
    if len(name) < 2 or name.isdigit():
        return None
    return name


def _defs(lines):
    fence = None
    for n, l in enumerate(lines, 1):
        m = FENCE.match(l)
        if m:
            fence = None if fence and l.strip().startswith(fence) else (fence or m.group(1)[:3])
            continue
        if fence:
            st = l.strip()
            h = HELP.match(st) if st.startswith(("|", "Usage:")) else None
            if h is None and st.startswith("|"):
                # the older help layout: "| aa       analyze all (fcns + bbs)"
                h = re.match(r"^\|\s*([A-Za-z.?!=/*~][^\s#|]*)\s{2,}\S", st)
            if h:
                w = h.group(1).rstrip("[?")
                w = re.sub(r"\[.*$", "", w)
                if w and len(w) <= 24 and not w.startswith(("http", "/")):
                    yield w, "command", n
            continue
        m = SIG_HEAD.match(l)
        if m:
            nm = sig_name(m.group(2))
            if nm:
                yield nm, "definition", n
            continue
        m = PLAIN_SIG.match(l)
        if m:
            yield m.group(1), "definition", n
            continue
        m = ITEM.match(l)
        if m:
            raw = m.group(1) or m.group(2)
            nm = sig_name(raw)
            # code, not a word set in code type: a call, a member, a
            # snake_case or camelCase name
            if nm and (m.group(1) or "(" in (m.group(2) or "")) and \
                    re.search(r"[(._:]|[a-z][A-Z]|\d", raw):
                yield nm, "definition", n


def _sections(lines):
    """line number -> line of the nearest heading above (1 when none)."""
    out, cur, fence = [], 1, None
    for n, l in enumerate(lines, 1):
        m = FENCE.match(l)
        if m:
            fence = None if fence and l.strip().startswith(fence) else (fence or m.group(1)[:3])
        elif not fence and re.match(r"#{1,6}\s", l):
            cur = n
        out.append(cur)
    return out


def rows(profile, index, text):
    parts = profile.split(";")
    out = []
    if "x86" in parts:
        for title, url in index:
            m = X86.match(title.strip())
            if m:
                out.append((m.group(1), "insn", url, 1))
            # a shared page's rows end with all its mnemonics (x86_insns_titles.py)
            g = re.search(r"\(([A-Za-z0-9]+(?:/[A-Za-z0-9]+)+)\)\s*$", title)
            if g:
                for mn in g.group(1).split("/"):
                    out.append((mn, "insn", url, 1))
    calls = [re.compile(p[6:]) for p in parts if p.startswith("calls:")]
    pages = []
    for title, url in index:
        md = text(url) or ""
        if md:
            pages.append((url, md.split("\n")))
    defined = set()
    if "defs" in parts:
        found = []
        for url, lines in pages:
            for nm, k, n in _defs(lines):
                head = lines[n - 1].lstrip().startswith("#")
                found.append((nm, k, url, n, head))
        # a name some page defines in a heading (its reference entry) is not
        # also listed where another page merely describes it in a list
        headed = {f[0] for f in found if f[4]}
        for nm, k, url, n, head in found:
            if head or k == "command" or nm not in headed:
                out.append((nm, k, url, n))
                defined.add(nm)
    if "apilinks" in parts:
        seen = set()
        for url, lines in pages:
            for n, l in enumerate(lines, 1):
                for m in APILINK.finditer(l):
                    if m.group(1) not in seen and m.group(1) not in defined:
                        seen.add(m.group(1))
                        out.append((m.group(1), "api", url, n))
    if calls:
        # names the code uses that no page defines: once each, on the page
        # that uses it most, at the section above its first use there
        uses = {}
        for pi, (url, lines) in enumerate(pages):
            fence, cnt, first = None, {}, {}
            for n, l in enumerate(lines, 1):
                m = FENCE.match(l)
                if m:
                    fence = None if fence and l.strip().startswith(fence) else (fence or m.group(1)[:3])
                for rx in calls:
                    for mm in rx.finditer(l):
                        # an attribute chain is filed under its object:
                        # ql.arch.regs.esp -> ql.arch.regs
                        nm = ".".join(mm.group(0).split(".")[:3])
                        cnt[nm] = cnt.get(nm, 0) + 1
                        if fence and nm not in first:
                            first[nm] = n
            for nm, c in cnt.items():
                if nm in first and nm not in defined:
                    best = uses.get(nm)
                    if best is None or c > best[0]:
                        uses[nm] = (c, pi, first[nm])
        for nm, (c, pi, n) in sorted(uses.items(), key=lambda x: (x[1][1], x[1][2])):
            url, lines = pages[pi]
            out.append((nm, "used in", url, _sections(lines)[n - 1]))
    return out
