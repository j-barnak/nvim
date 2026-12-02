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
                # a module not rendered yet has no page: its name-index row
                # ("API index, not rendered yet"), which opens the page, is
                # where :DocsGrep / :DocsSymbol pydoc show the name
                rows.append({"name": "%s.%s" % (m, n), "kind": "name", "where": "%s (%s)" % (src, d["name"]),
                             "cls": "documented", "need": "def" if rendered else "mention", "api": True, "member": True,
                             "evidence": "page rendered" if rendered else "page NOT rendered"})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


# ── every interpreter pydoc lists ─────────────────────────────────────────
#
# The owner works in a venv: the same coverage for every interpreter the
# browser lists (system, the active venv / conda, the configured list),
# with the names known BEFORE a module is opened (its name index), checked
# against ground truth taken here, independently of pydoc_browse.py:
#   module  every module of every distribution of the interpreter (and its
#           stdlib) -> a :DocsFile pydoc row (the module index)
#   name    every public name: a module's __all__, else its public top-level
#           definitions, and the public members of its public classes (ast
#           of the source or the .pyi stub; an extension module without a
#           stub imported in a child of that interpreter) -> a row of the name
#           index (what :DocsSymbol pydoc and :DocsGrep pydoc search), and
#           for a sample: the live :DocsSymbol pydoc search lists it first,
#           and opening it lands on its heading.
# A name in __all__ imported from another distribution (typing.Any in a
# package's __all__) is "foreign": its own distribution documents it.

STATE_LUA = r"""
vim.notify = function() end
local d = require("config.docs")
d._pydoc_names_refresh()
vim.wait(7200000, function() return not d._pydoc_names_busy end, 1000)
local out = { pythons = {}, names = d._pydoc_names_index(), names_dir = d._pydoc_names_dir,
  fly = d._fly_dir .. "/pydoc.tsv", live = d._symbols_live_cmd(d._fly_symbol_paths({ "fly:pydoc" }), "pydoc") }
for _, p in ipairs(d._pydoc_pythons()) do
  out.pythons[#out.pythons + 1] = { exe = p.exe, label = p.label, index = d._pydoc_index_file(p.exe) }
end
io.stdout:write("JSON:" .. vim.json.encode(out) .. "\n")
"""


def lua_env():
    """The environment the owner's Neovim runs in: their inventory as it is
    (no test venv: this runs against the owner's real index, and a test's
    interpreter must never enter it); ORACLE_PYDOC_VENV names a venv of the
    owner's to check as the active one."""
    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)
    env.pop("CONDA_PREFIX", None)
    venv = os.environ.get("ORACLE_PYDOC_VENV") or ""
    if venv and os.path.isfile(os.path.join(venv, "bin", "python")):
        env["VIRTUAL_ENV"] = venv
        env["PATH"] = os.path.join(venv, "bin") + os.pathsep + env.get("PATH", "")
    return env


def _nvim(code, env, timeout=7200):
    import tempfile
    os.makedirs(R.OC.WORK, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False, dir=R.OC.WORK) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(R.OC.NVIM_CFG))
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=R.OC.NVIM_CFG, capture_output=True, text=True,
                           timeout=timeout, env=env)
        out = p.stdout + p.stderr
        return json.loads(out[out.index("JSON:") + 5:].splitlines()[0])
    finally:
        os.unlink(path)


def _truth_names(path, mod):
    """-> (names, foreign) from the source / stub at `path`, or None."""
    try:
        tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
    except (SyntaxError, OSError, ValueError):
        return None
    imported = set()
    all_ = None
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                imported.add((a.asname or a.name).split(".")[0])
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                all_ = [e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    names = []
    defined = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                if isinstance(t, ast.Name):
                    defined.setdefault(t.id, node)
    tops = all_ if all_ is not None else [n for n in defined if not n.startswith("_")]
    foreign = []
    for n in tops:
        if n in defined or all_ is None:
            names.append(mod + "." + n)
        elif n in imported:
            names.append(mod + "." + n)  # (re-export: its own module's name, or foreign; decided below)
        else:
            names.append(mod + "." + n)
        node = defined.get(n)
        if isinstance(node, ast.ClassDef) and not n.startswith("_"):
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("_"):
                    names.append("%s.%s.%s" % (mod, n, m.name))
    return names, foreign


EXT_PY = r"""
import importlib, inspect, json, os, sys
out = {}
dn = os.open(os.devnull, os.O_RDWR); so = os.dup(1); os.dup2(dn, 1); os.dup2(dn, 2)
for mod in sys.argv[1:]:
    try:
        m = importlib.import_module(mod)
    except BaseException:
        continue
    names = getattr(m, "__all__", None)
    if not isinstance(names, (list, tuple)):
        names = [n for n in dir(m) if not n.startswith("_")]
    res = []
    for n in names:
        o = getattr(m, n, None)
        if inspect.ismodule(o):
            continue
        res.append(mod + "." + n)
        if inspect.isclass(o) and getattr(o, "__module__", "") in (mod, getattr(m, "__name__", mod)):
            res += ["%s.%s.%s" % (mod, n, k) for k in vars(o) if not k.startswith("_")]
    out[mod] = res
os.dup2(so, 1)
print(json.dumps(out))
"""


def coverage(sample=60, land=12, seed=7):
    """Per interpreter: modules in :DocsFile pydoc, public names in the name
    index (before opening), a sample through the live :DocsSymbol pydoc
    search, and a sample opened (landing on the heading). -> report dict."""
    import random
    env = lua_env()
    st = _nvim(STATE_LUA, env)
    fly_keys = set()
    with open(st["fly"], encoding="utf-8", errors="replace") as fh:
        for l in fh:
            p = l.split("\t")
            if len(p) > 1:
                fly_keys.add(p[1].split("@")[0][6:])  # "pydoc:<module>@..."
    index_names = {}
    with open(st["names"], encoding="utf-8", errors="replace") as fh:
        for l in fh:
            p = l.split("\t")
            if len(p) >= 3:
                # the row's opener key, as :DocsSymbol's formatter makes it:
                # the page at the row's anchor (a re-export's fifth column)
                anchor = p[4].strip() if len(p) >= 5 and p[4].strip() else p[0]
                index_names[p[0]] = "pydoc:" + (p[2] if "#" in p[2] else p[2] + "#" + anchor)
    mods_tsv = {}
    with open(os.path.join(st["names_dir"], "modules.tsv"), encoding="utf-8", errors="replace") as fh:
        for l in fh:
            p = l.rstrip("\n").split("\t")
            mods_tsv[p[1]] = p
    report = {}
    rnd = random.Random(seed)
    for py in st["pythons"]:
        idx = json.load(open(py["index"], encoding="utf-8"))
        mods = {}
        owner = {}
        for d in idx["dists"]:
            for m in d["modules"]:
                mods.setdefault(m[0], m[1])
                owner.setdefault(m[0], d["name"])
        for m in idx["stdlib"]:
            mods.setdefault(m[0], m[1])
            owner.setdefault(m[0], "Python")
        r = {"modules": len(mods), "modules_missed": [], "names": 0, "names_missed": [], "foreign": 0}
        for m in mods:
            if m not in fly_keys:
                r["modules_missed"].append(m)
        ext = []
        truth = []
        for m, path in sorted(mods.items()):
            if any(c.startswith("_") for c in m.split(".")):
                continue
            if path.endswith((".py", ".pyi")):
                t = _truth_names(path, m)
                if t:
                    truth += [(n, m) for n in t[0]]
            elif path.endswith((".so", ".pyd")) or path == "":
                ext.append(m)
        if ext:
            try:
                p = subprocess.run([py["exe"], "-c", EXT_PY] + ext, capture_output=True, text=True, timeout=1800,
                                   cwd="/", stdin=subprocess.DEVNULL,
                                   env=dict(os.environ, PWNLIB_NOTERM="1", TERM="dumb", BROWSER="true"))
                for m, ns in json.loads(p.stdout.strip().splitlines()[-1]).items():
                    truth += [(n, m) for n in ns]
            except Exception:
                pass
        # a name its module imports from another distribution is foreign
        for n, m in truth:
            # (a submodule named in __all__ is a module: :DocsFile pydoc's row)
            if n in index_names or (n in mods and n in fly_keys):
                r["names"] += 1
                continue
            r["names_missed"].append(n)
        r["names"] += len(r["names_missed"])
        # sample: the live search (what :DocsSymbol pydoc runs), and a landing
        found_sample = [n for n, _m in truth if n in index_names]
        smp = rnd.sample(found_sample, min(sample, len(found_sample)))
        r["live_missed"] = []
        for n in smp:
            out = subprocess.run(["sh", "-c", st["live"].replace("<query>", "'" + n + "'")], capture_output=True,
                                 text=True, timeout=300).stdout
            rows = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in out.splitlines()[1:]]
            if not (rows and rows[0].split()[0] == n):
                r["live_missed"].append(n)
        r["live_checked"] = len(smp)
        r["landing"] = land_check([(n, index_names[n]) for n in rnd.sample(found_sample, min(land, len(found_sample)))],
                                  env)
        report[py["label"] + " " + py["exe"]] = r
    return report


LAND_LUA = r"""
vim.notify = function() end
local d = require("config.docs")
local res = {}
for _, nk in ipairs(vim.json.decode(NAMES)) do
  d._pydoc_last = nil
  d._fly_open({ key = nk[2], title = "", ft = "", cmd = "" })
  vim.wait(300000, function() return d._pydoc_last ~= nil end, 100)
  vim.wait(400)
  res[#res + 1] = { name = nk[1], line = vim.api.nvim_get_current_line() }
end
io.stdout:write("JSON:" .. vim.json.encode(res) .. "\n")
"""


def land_check(names, env):
    """Open each name (its name-index row, as :DocsSymbol pydoc / the docs
    language server do) -> the names whose page did not land on a heading
    holding it."""
    if not names:
        return {"checked": 0, "missed": []}
    st = _nvim(LAND_LUA.replace("NAMES", json.dumps(json.dumps(names))), env)
    missed = []
    for r in st:
        last = r["name"].split(".")[-1]
        if not (r["line"].startswith("#") and last in r["line"]):
            missed.append("%s -> %r" % (r["name"], r["line"][:80]))
    return {"checked": len(names), "missed": missed}


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
