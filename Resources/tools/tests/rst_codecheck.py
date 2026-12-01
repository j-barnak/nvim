"""Code blocks of an RST page, byte for byte, before and after conversion.

The reference is pandoc's own reading of the raw source (pandoc knows
literal blocks and code-block directives well; what it lacks is Sphinx),
with what Sphinx itself does to a listing applied: tabs at 8 columns
(docutils), `:dedent:`, and trim_doctest_flags on Python console blocks.
Blocks inside tables (written as code spans, ruling 2) and inside an
`only` branch the html builder drops are not expected as fences."""
import json
import os
import re
import subprocess
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
import rst_prepass  # noqa: E402

PYISH = {"py", "python", "py3", "python3", "default", "pycon", "pycon3"}


def _stringify(inl):
    out = []
    for x in inl:
        t = x.get("t")
        if t == "Str":
            out.append(x["c"])
        elif t in ("Space", "SoftBreak", "LineBreak"):
            out.append(" ")
        elif isinstance(x.get("c"), list):
            out.append(_stringify([y for y in x["c"] if isinstance(y, dict)]))
    return "".join(out)


def _trim(text):
    text = re.sub(r"^\s*<BLANKLINE>", "", text, flags=re.M)
    return re.sub(r"\s*#\s*doctest:.+$", "", text, flags=re.M)


def reference_blocks(path, python_default=False):
    d, b = os.path.split(os.path.abspath(path))
    p = subprocess.run(["pandoc", "-f", "rst", "-t", "json", "--tab-stop=8", b],
                       cwd=d, capture_output=True, text=True)
    if p.returncode != 0:
        # pandoc cannot read the raw page at all (its reader trips on some
        # docutils text): the prepass output is the reference then, which
        # still checks every later stage
        with open(path, "rb") as fh:
            raw = fh.read().decode("utf-8", "replace")
        pre = rst_prepass.Pass(path).run(raw)
        p = subprocess.run(["pandoc", "-f", "rst", "-t", "json", "--tab-stop=8",
                            "--preserve-tabs"], input=pre, cwd=d, capture_output=True, text=True)
        if p.returncode != 0:
            return None
    doc = json.loads(p.stdout)
    out = []

    def walk(blocks, skip):
        for blk in blocks:
            t = blk.get("t")
            c = blk.get("c")
            if t == "CodeBlock":
                (_id, classes, attrs), text = c
                if skip:
                    continue
                a = dict(attrs)
                if "dedent" in a:
                    body = rst_prepass.dedent_code(text.split("\n"), a["dedent"])
                    text = "\n".join(body)
                lang = (classes[0] if classes else "").lower()
                if lang in ("pycon", "pycon3") or (
                        (lang in PYISH or (not lang and python_default)) and text.startswith(">>>")):
                    text = _trim(text)
                # docutils expands tabs at 8 everywhere (pandoc leaves them in
                # an included literal file); blank lines at either end cannot
                # survive any fence
                out.append(text.expandtabs(8).strip("\n"))
            elif t == "Table":
                walk_table(c)
            elif t == "Div":
                (_id, classes, _a), content = c
                sk = skip
                if classes and classes[0] == "only" and content and content[0].get("t") == "Para":
                    sk = skip or not rst_prepass.eval_only(_stringify(content[0]["c"]))
                    content = content[1:]
                if classes and classes[0] in ("testsetup", "testcleanup", "todo", "flat-table"):
                    # (a flat-table is a table: code in a cell is a code span)
                    sk = True
                walk(content, sk)
            elif t in ("BlockQuote",):
                walk(c, skip)
            elif t in ("BulletList",):
                for item in c:
                    walk(item, skip)
            elif t == "OrderedList":
                for item in c[1]:
                    walk(item, skip)
            elif t == "DefinitionList":
                for _term, defs in c:
                    for dd in defs:
                        walk(dd, skip)
            elif t == "Figure":
                walk(c[2], skip)

    def walk_table(c):
        pass  # code in a cell is a code span in the output (ruling 2)

    walk(doc.get("blocks", []), False)
    return out


def output_blocks(md):
    p = subprocess.run(["pandoc", "-f", "gfm", "-t", "json"], input=md,
                       capture_output=True, text=True)
    if p.returncode != 0:
        return None
    out = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("t") == "CodeBlock":
                out.append(x["c"][1].strip("\n"))
                return
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(json.loads(p.stdout).get("blocks", []))
    return out


def missing_blocks(path, md, python_default=False):
    """Reference code blocks with no byte-identical fence in `md` (None when
    the reference cannot be read)."""
    ref = reference_blocks(path, python_default)
    got = output_blocks(md)
    if ref is None or got is None:
        return None
    with open(path, "rb") as fh:
        tabbed = b"\t" in fh.read()
    pool = {}
    for g in got:
        pool[g] = pool.get(g, 0) + 1
    miss = []
    for r in ref:
        if pool.get(r, 0) > 0:
            pool[r] -= 1
        elif not r.strip():
            continue
        elif tabbed and any(re.sub(r"[ \t]+", " ", g) == re.sub(r"[ \t]+", " ", r) for g in got):
            # tabs after the indentation: docutils expands them at 8-column
            # stops of the source line, pandoc's plain reading does not
            continue
        elif any(g.startswith(r + "\n") for g in got):
            # pandoc's plain reading cut the block short (a literal block
            # opened in a directive's header text); ours is longer, never
            # shorter
            continue
        else:
            miss.append(r)
    return miss
