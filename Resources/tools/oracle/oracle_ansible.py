"""Ansible oracle: every module and plugin of the three collections the
frozen collection reference :Docs ansible shows (Ansible 12's docsite):
ansible.builtin (ansible-core v2.22.0: lib/ansible/modules/*.py,
lib/ansible/plugins/<type>/*.py, filter/test docs as plugins/<type>/*.yml),
community.general 14.0.1 and ansible.posix 2.2.2 (plugins/<type>/*.py and
*.yml), at those tags.
documented = the plugin carries its DOCUMENTATION (a DOCUMENTATION string,
or a <name>.yml doc file for filters/tests) - what ansible-doc and the
docsite render; source-only = none (helpers, deprecated stubs).
api: the "<fqcn>" :DocsSymbol ansible row first; the plugin page must be
found by :DocsGrep ansible "<fqcn>".
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "ansible"
SCOPE = "ansible"
COLLS = [
    ("ansible.builtin", "ansible-core", "https://github.com/ansible/ansible", "v2.22.0",
     ["/lib/ansible/modules/", "/lib/ansible/plugins/"], "lib/ansible/modules", "lib/ansible/plugins"),
    ("community.general", "community.general", "https://github.com/ansible-collections/community.general", "14.0.1",
     ["/plugins/"], "plugins/modules", "plugins"),
    ("ansible.posix", "ansible.posix", "https://github.com/ansible-collections/ansible.posix", "2.2.2",
     ["/plugins/"], "plugins/modules", "plugins"),
]
TYPES = ("become", "cache", "callback", "connection", "filter", "inventory", "lookup", "shell", "strategy",
         "test", "vars")


def version():
    return ", ".join("%s %s" % (c[0], c[3]) for c in COLLS)


def tree():
    for c in COLLS:
        R.tree_at(c[1], c[2], c[3], c[4])
    return R.FETCH


def _documented(path):
    try:
        t = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return False
    return bool(re.search(r"^DOCUMENTATION\s*=", t, re.M))


def extract(tree):
    rows = []
    for fq, name, _url, tag, _p, moddir, plugdir in COLLS:
        base = os.path.join(tree, "%s-%s" % (name, tag))
        for path in sorted(glob.glob(os.path.join(base, moddir, "**", "*.py"), recursive=True)):
            n = os.path.basename(path)[:-3]
            if n.startswith("_") or n == "__init__":
                continue
            doc = _documented(path)
            rows.append({"name": "%s.%s" % (fq, n), "kind": "module", "where": os.path.relpath(path, base),
                         "cls": "documented" if doc else "source-only", "need": "def", "api": doc,
                         "evidence": "DOCUMENTATION in %s" % os.path.relpath(path, base) if doc else ""})
        for t in TYPES:
            d = os.path.join(base, plugdir, t)
            names = {}
            for path in sorted(glob.glob(os.path.join(d, "*.py")) + glob.glob(os.path.join(d, "*.yml")) +
                               glob.glob(os.path.join(d, "*.yaml"))):
                n, ext = os.path.splitext(os.path.basename(path))
                if n.startswith("_") or n == "__init__":
                    continue
                doc = ext != ".py" or _documented(path)
                if n not in names or doc:
                    names[n] = (doc, os.path.relpath(path, base))
            for n, (doc, rel) in names.items():
                if t in ("filter", "test") and rel.endswith(".py") and not doc:
                    continue   # a .py that only hosts the functions the .yml files document
                rows.append({"name": "%s.%s" % (fq, n), "kind": t, "where": rel,
                             "cls": "documented" if doc else "source-only", "need": "def", "api": doc,
                             "evidence": rel if doc else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
