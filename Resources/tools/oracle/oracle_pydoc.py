"""pydoc oracle: the :Docs pydoc browser (lua/config/docs/pydoc.lua) over the
installed distributions of the system interpreter. Ground truth is each
distribution's installed source at its installed version:
  module  every module of the distribution (pkgutil-style walk of its
          files, tests and private modules left out) -> its rendered page
          must be the first :DocsFile pydoc row (by its dotted name) and
          define it for :DocsGrep pydoc
  name    every public name a module exports: its __all__, else its
          public top-level classes / functions (ast, no import) ->
          "module.name" must be a documenting :DocsGrep pydoc row and its
          :DocsSymbol pydoc row first (api)
The packages checked are DISTS below (installed here: numpy, requests,
Jinja2, PyYAML, click); pwntools / lief / capstone / unicorn / angr / frida
are not installed for this interpreter, so they cannot be checked.
tree() renders every module of those distributions through the browser's
own "Render every module" action (M._pydoc_render_all) when pages are
missing; a page that fails to render is a miss of its names.
"""
import ast
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "pydoc"
SCOPE = "pydoc"
PY = "/usr/bin/python3"
DISTS = ["numpy", "requests", "Jinja2", "PyYAML", "click"]

RENDER_LUA = r"""
vim.notify = function() end
local d = require("config.docs")
local idx = assert(d._pydoc_index(PY))
local want, done, res = vim.json.decode(DISTS), 0, {}
local total = 0
for _, dist in ipairs(idx.dists) do
  if vim.tbl_contains(want, dist.name) then
    total = total + 1
    d._pydoc_render_all(PY, dist, function(ok) res[dist.name] = ok; done = done + 1 end)
  end
end
vim.wait(3600000, function() return done >= total end, 200)
local out = { dists = {} }
for _, dist in ipairs(idx.dists) do
  if vim.tbl_contains(want, dist.name) then
    local mods = {}
    for _, m in ipairs(dist.modules or {}) do
      local key = d._pydoc_key(idx, m[1])
      mods[#mods + 1] = { m[1], m[2], d._render_cache(key) }
    end
    out.dists[#out.dists + 1] = { name = dist.name, version = dist.version, location = dist.location,
      ok = res[dist.name], modules = mods }
  end
end
io.stdout:write(vim.json.encode(out))
"""


def _state():
    f = os.path.join(R.OC.WORK, "pydoc-state.json")
    if os.path.exists(f) and not os.environ.get("ORACLE_PYDOC_RERENDER"):
        try:
            return json.load(open(f))
        except Exception:
            pass
    out, err = R.OC.nvim_lua(RENDER_LUA.replace("PY", json.dumps(PY)).replace("DISTS", json.dumps(json.dumps(DISTS))),
                             timeout=4 * 3600)
    st = json.loads(out[out.index("{"):])
    json.dump(st, open(f, "w"))
    return st


def version():
    st = _state()
    return ", ".join("%s %s" % (d["name"], d["version"]) for d in st["dists"])


def tree():
    _state()
    return PY


def _public(path):
    try:
        mod = ast.parse(open(path, encoding="utf-8", errors="replace").read())
    except (SyntaxError, OSError, ValueError):
        return None
    for node in mod.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                return [e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return [n.name for n in mod.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not n.name.startswith("_")]


def extract(tree):
    st = _state()
    rows = []
    for d in st["dists"]:
        for m, path, cf in d["modules"]:
            parts = m.split(".")
            if any(p.startswith("_") for p in parts) or any(p in ("tests", "test", "testing", "conftest") for p in parts):
                continue
            rendered = bool(cf) and os.path.isfile(cf) and os.path.getsize(cf) > 0
            rows.append({"name": m, "kind": "module", "where": "%s %s: %s" % (d["name"], d["version"], path or ""),
                         "cls": "documented", "need": "mention", "file": m,
                         "evidence": "page rendered" if rendered else "page NOT rendered"})
            src = path if path and path.endswith(".py") else None
            names = _public(src) if src and os.path.isfile(src) else None
            for n in names or []:
                rows.append({"name": "%s.%s" % (m, n), "kind": "name", "where": "%s (%s)" % (src, d["name"]),
                             "cls": "documented", "need": "def", "api": True, "member": True,
                             "evidence": "page rendered" if rendered else "page NOT rendered"})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
