"""OpenGL oracle: every command and enum of the OpenGL API (api="gl", core
and compatibility, versions 1.0 to 4.6) from the Khronos registry gl.xml
(KhronosGroup/OpenGL-Registry, main), checked against the gl4 reference
pages :Docs opengl shows (KhronosGroup/OpenGL-Refpages gl4, the clone in
data/opengl/master).
documented  = a refpage declares the command (<funcdef>) / names the enum;
source-only = registry only (legacy compatibility-profile commands such as
              glBegin, enums no refpage mentions).
A command with a refpage of its own must be the first :DocsFile row.
"""
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "opengl"
SCOPE = "opengl"
PAGES = os.path.join(R.DATA, "opengl", "master", "gl4")


def tree():
    return R.tree_at("opengl-registry", "https://github.com/KhronosGroup/OpenGL-Registry", "main", ["/xml/"])


def version():
    return "registry@%s refpages@%s" % (R.git_ref(tree()), R.git_ref(PAGES))


def extract(tree):
    reg = os.path.join(tree, "xml", "gl.xml")
    root = ET.parse(reg).getroot()
    cmds, enums = {}, {}
    for feat in root.findall("feature"):
        if feat.get("api") != "gl":
            continue
        for req in feat.findall("require"):
            for c in req.findall("command"):
                cmds.setdefault(c.get("name"), feat.get("number"))
            for e in req.findall("enum"):
                enums.setdefault(e.get("name"), feat.get("number"))
    fpage, texts = {}, {}
    for f in sorted(glob.glob(os.path.join(PAGES, "*.xml"))):
        t = open(f, encoding="utf-8", errors="replace").read()
        texts[os.path.basename(f)] = t
        for fn in re.findall(r"<funcdef>[^<]*<function>([^<]+)</function>", t):
            fpage.setdefault(fn, os.path.basename(f))
    mentioned = {}
    for p, t in texts.items():
        for e in set(re.findall(r"\bGL_[A-Z0-9_]+\b", t)):
            mentioned.setdefault(e, p)
    rows = []
    for n, v in cmds.items():
        page = fpage.get(n)
        r = {"name": n, "kind": "gl:command", "where": "gl.xml feature GL %s" % v,
             "cls": "documented" if page else "source-only", "need": "def", "page": page or "",
             "evidence": ("gl4/%s <funcdef>" % page) if page else ""}
        if page:
            r["file"] = page
            r["file_query"] = page[:-4]
        rows.append(r)
    for n, v in enums.items():
        p = mentioned.get(n)
        rows.append({"name": n, "kind": "gl:enum", "where": "gl.xml feature GL %s" % v,
                     "cls": "documented" if p else "source-only", "need": "mention",
                     "page": p or "", "evidence": ("gl4/%s mentions it" % p) if p else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"/gl4/%s(\t|$)" % re.escape(row["page"]) if row.get("page") else None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
