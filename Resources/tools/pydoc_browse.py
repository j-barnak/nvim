#!/usr/bin/env python3
"""pydoc_browse.py: the back end of the :Docs Python package browser
(lua/config/docs/pydoc.lua, :DocsPython).

Two halves, because the packages live in whatever interpreter the reader
uses (the system python3, a venv, conda, ...) while the converter is this
repository's Sphinx RST path (rst_convert.py, run by the system python3):

  run by the TARGET interpreter (stdlib only, Python 3.8+ syntax):
    index                 JSON: the interpreter, every distribution that
                          importlib.metadata lists (name, version, summary,
                          location, project URLs) with its modules, and the
                          standard library's modules. Nothing is imported:
                          modules come from each distribution's RECORD (or
                          top_level.txt) and a walk of the files.
    introspect MOD OUT    import MOD (only here, only when a page is opened)
                          and write its members as JSON to OUT.

  run by the system python3:
    render ...            introspect MOD through --python, write its page
                          as Sphinx reST (py:class / py:function / ...
                          directives, docstrings converted from Google /
                          NumPy style like sphinx.ext.napoleon), convert it
                          with rst_convert.convert (signatures as headings,
                          field lists, callouts, doctests fenced as pycon),
                          link names in other modules (pydoc://module#id),
                          and write the page, its anchors (.anc), its
                          symbols (.sym) and its rendered.tsv row; then
                          rebuild symbols.tsv beside the pages.
    render-all ...        every module of a distribution (for search).
    prune ...             drop the pages of distributions no longer
                          installed at that version in that interpreter.
    symbols DIR           rebuild DIR/symbols.tsv from the pages' .sym files.

A page's key (what the cache file name is the sha256 of) is
  pydoc:<module>@<dist>==<version>@<pyid>
so an upgrade renders anew, and <pyid> (sha256 of the interpreter path, 10
hex) keeps a venv's pwntools apart from the system's.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# ── shared helpers (both halves) ─────────────────────────────────────────

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TESTISH = {"test", "tests", "idle_test", "testing_support"}


def _is_ident(s):
    return bool(_IDENT.match(s))


def py_id(exe):
    import hashlib
    return hashlib.sha256(exe.encode("utf-8")).hexdigest()[:10]


# the renderer's version: part of every page's key, so a page made by an
# older renderer is made again (r2: the ruling-13 unescape pass, mdnorm)
PAGE_V = "r3"


def page_key(module, dist, version, locid):
    """The cache key of a page: the module of a distribution at a version
    in one location (an interpreter's stdlib directory, a site-packages):
    the system python and a venv share their stdlib's pages, and a package
    installed twice gets a page per copy."""
    return "pydoc:%s@%s==%s@%s@%s" % (module, dist, version, locid, PAGE_V)


def _content_id(d):
    """The same installed files wherever they are: the hash of the
    distribution's RECORD (its files with their hashes, paths relative), so
    one wheel installed in two environments of one Python is one page.
    "r" + 9 hex digits (a location id is 10)."""
    import hashlib
    try:
        rec = d.read_text("RECORD")
    except Exception:
        rec = None
    if not rec:
        return None
    return "r" + hashlib.sha256(rec.encode("utf-8", "surrogateescape")).hexdigest()[:9]


def page_title(module, d, idx):
    """The page's title; a distribution of a venv / conda environment says
    which one (the same package in two environments is two pages)."""
    t = "pydoc %s (%s %s" % (module, d["name"], d["version"])
    py = idx["python"]
    # (a page shared by identical installs, keyed by content, names none)
    if not d.get("stdlib") and (py.get("venv") or py.get("conda")) and not str(d.get("locid") or "").startswith("r"):
        t += ", " + ("conda " if py.get("conda") else "venv ") + _short_home(py.get("prefix") or "")
    return t + ")"


def _short_home(p):
    h = os.path.expanduser("~")
    return "~" + p[len(h):] if h and h != "/" and p.startswith(h + "/") else p


# ── target half: the index ───────────────────────────────────────────────

def _module_of_path(rel):
    """'pwnlib/tubes/tube.py' -> ('pwnlib.tubes.tube', False); a package's
    __init__ -> (package, True); None for anything that is not a module."""
    rel = rel.replace(os.sep, "/")
    if rel.startswith("../") or rel.startswith("/"):
        return None
    parts = rel.split("/")
    base = parts[-1]
    if any(p.endswith((".dist-info", ".egg-info", ".data")) or p == "__pycache__" for p in parts[:-1]):
        return None
    if base.endswith(".py"):
        stem = base[:-3]
    elif base.endswith(".pyi"):
        # a stub: the module exists at run time inside an extension
        # (lief.ELF in lief/_lief.so, described by lief/ELF/__init__.pyi)
        stem = base[:-4]
    elif base.endswith((".so", ".pyd")):
        stem = base.split(".")[0]
    else:
        return None
    pkg = stem == "__init__"
    comps = parts[:-1] if pkg else parts[:-1] + [stem]
    if not comps or not all(_is_ident(c) for c in comps) or comps[-1] == "__main__":
        return None
    return ".".join(comps), pkg


def _walk_dir(root, prefix, out, skip_tests=False):
    """Modules under package directory `root` (named `prefix`), by file."""
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        comps = [] if rel == "." else rel.split(os.sep)
        dirnames[:] = sorted(d for d in dirnames if _is_ident(d) and d != "__pycache__"
                             and not (skip_tests and d in _TESTISH))
        for fn in sorted(filenames):
            m = _module_of_path("/".join([prefix] + comps + [fn]))
            if m and (m[0] not in out or out[m[0]][0].endswith(".pyi")):
                out[m[0]] = (os.path.join(dirpath, fn), m[1])


def _dist_modules(dist, location):
    out = {}
    files = None
    try:
        files = dist.files
    except Exception:
        files = None
    for f in files or []:
        m = _module_of_path(str(f))
        if m and (m[0] not in out or out[m[0]][0].endswith(".pyi")):
            out[m[0]] = (os.path.join(location, str(f)), m[1])
    if not out:
        # no RECORD (a Debian package): the files dpkg installed for it
        for f in _dpkg_files(str(getattr(dist, "_path", "")), location):
            m = _module_of_path(os.path.relpath(f, location))
            if m and m[0] not in out:
                out[m[0]] = (f, m[1])
    if not out:
        # else top_level.txt, else the dist name
        tops = []
        try:
            t = dist.read_text("top_level.txt")
            tops = [x.strip() for x in (t or "").splitlines() if x.strip()]
        except Exception:
            pass
        if not tops:
            nm = (dist.metadata.get("Name") or "").replace("-", "_")
            tops = [nm, nm.lower()]
        for top in tops:
            top = top.replace("/", ".")
            d = os.path.join(location, *top.split("."))
            if os.path.isdir(d):
                _walk_dir(d, top.replace(".", "/"), out)
            elif os.path.isfile(d + ".py"):
                out.setdefault(top, (d + ".py", False))
            else:
                for fn in os.listdir(location) if os.path.isdir(location) else []:
                    if fn.split(".")[0] == top and fn.endswith((".so", ".pyd")):
                        out.setdefault(top, (os.path.join(location, fn), False))
    return out


_DPKG = None


def _dpkg_files(distinfo, location):
    """The files of the Debian package that installed `distinfo` (a
    dist-info directory with no RECORD), from /var/lib/dpkg/info/*.list."""
    global _DPKG
    if not distinfo or not os.path.isdir("/var/lib/dpkg/info"):
        return []
    if _DPKG is None:
        _DPKG = {}
        try:
            names = os.listdir("/var/lib/dpkg/info")
        except OSError:
            names = []
        for fn in names:
            if not fn.endswith(".list") or not fn.startswith(("python3-", "python-")):
                continue
            try:
                with open(os.path.join("/var/lib/dpkg/info", fn), encoding="utf-8", errors="replace") as fh:
                    files = [l.rstrip("\n") for l in fh]
            except OSError:
                continue
            for l in files:
                if l.endswith((".dist-info", ".egg-info")):
                    _DPKG[l] = files
    files = _DPKG.get(distinfo) or _DPKG.get(os.path.realpath(distinfo)) or []
    loc = location.rstrip("/") + "/"
    return [f for f in files if f.startswith(loc) and f.endswith((".py", ".so"))]


def _stdlib_modules():
    import sysconfig
    out = {}
    std = sysconfig.get_paths().get("stdlib") or ""
    names = set(getattr(sys, "stdlib_module_names", ()) or ())
    if not names:
        import pkgutil
        names = {m.name for m in pkgutil.iter_modules([std])} | set(sys.builtin_module_names)
        dyn = os.path.join(std, "lib-dynload")
        names |= {m.name for m in pkgutil.iter_modules([dyn])}
    names.discard("__main__")
    dyn = os.path.join(std, "lib-dynload")
    for top in sorted(names):
        if top.startswith("_") and top not in ("__future__",):
            continue  # private implementation modules (_io, _thread, ...)
        d = os.path.join(std, top)
        if os.path.isfile(os.path.join(d, "__init__.py")):
            _walk_dir(d, top, out, skip_tests=True)
        elif os.path.isfile(d + ".py"):
            out[top] = (d + ".py", False)
        elif top in sys.builtin_module_names:
            out[top] = ("", False)
        else:
            so = [fn for fn in (os.listdir(dyn) if os.path.isdir(dyn) else []) if fn.split(".")[0] == top]
            if so:
                out[top] = (os.path.join(dyn, so[0]), False)
    return out


def _urls(md):
    urls = []
    for v in md.get_all("Project-URL") or []:
        if "," in v:
            label, url = v.split(",", 1)
            urls.append([label.strip(), url.strip()])
    hp = md.get("Home-page")
    if hp and hp.strip() and hp.strip() != "UNKNOWN":
        urls.append(["Homepage", hp.strip()])
    du = md.get("Download-URL")
    if du and du.strip() and du.strip() != "UNKNOWN":
        urls.append(["Download", du.strip()])
    return urls


def cmd_index():
    import importlib.metadata as im
    import site
    import sysconfig
    exe = sys.executable
    venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    info = {
        "exe": exe, "pyid": py_id(exe), "version": "%d.%d.%d" % sys.version_info[:3],
        "prefix": sys.prefix, "base_prefix": getattr(sys, "base_prefix", sys.prefix), "venv": venv,
        "conda": os.path.isdir(os.path.join(sys.prefix, "conda-meta")),
        "stdlib": sysconfig.get_paths().get("stdlib"), "purelib": sysconfig.get_paths().get("purelib"),
        "platlib": sysconfig.get_paths().get("platlib"),
        "usersite": site.getusersitepackages() if site.ENABLE_USER_SITE else None,
        # (not this tool's own directory, sys.path[0] here: editing the tool
        # or its __pycache__ must not look like a changed installation)
        "path": [p for p in sys.path if p and os.path.isdir(p) and os.path.realpath(p) != os.path.realpath(HERE)],
        "stdid": py_id(sysconfig.get_paths().get("stdlib") or ""),
    }
    dists = []
    for d in im.distributions():
        try:
            md = d.metadata
            name = md.get("Name")
            ver = md.get("Version") or d.version
        except Exception:
            continue
        if not name:
            continue
        try:
            loc = str(d.locate_file(""))
        except Exception:
            loc = ""
        mods = _dist_modules(d, loc)
        dists.append({
            "name": name, "version": ver, "summary": (md.get("Summary") or "").strip(),
            "location": loc, "locid": _content_id(d) or py_id(loc), "meta": str(getattr(d, "_path", "") or ""), "urls": _urls(md),
            "modules": [[m, p, pkg] for m, (p, pkg) in sorted(mods.items())],
        })
    std = _stdlib_modules()
    json.dump({"python": info, "dists": dists,
               "stdlib": [[m, p, pkg] for m, (p, pkg) in sorted(std.items())]},
              sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


# ── target half: the name index (every module, nothing rendered) ─────────

def _ast_names(args):
    """(module, path) -> [(full name, kind)] of the public names its source
    (or stub) defines: classes with their methods, properties and
    attributes, functions, module-level values. No import."""
    import ast
    import importlib.util
    mod, path = args
    pkg = mod if os.path.basename(path).startswith("__init__.") else mod.rpartition(".")[0]
    out = [(mod, "py:module")]
    try:
        with open(path, "rb") as fh:
            tree = ast.parse(fh.read())
    except Exception:
        return out

    # a name listed in the module's __all__ is public, "_" or not
    # (importlib.__import__, platformdirs.__version__)
    listed = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets) \
                and isinstance(node.value, (ast.List, ast.Tuple)):
            listed.update(e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str))

    def hidden(name, in_class):
        return name.startswith("_") and (in_class or name not in listed)

    def deco(node):
        names = set()
        for d in getattr(node, "decorator_list", []) or []:
            t = d.attr if isinstance(d, ast.Attribute) else (d.id if isinstance(d, ast.Name) else "")
            names.add(t)
        return names

    def walk(body, prefix, in_class, depth):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if hidden(node.name, in_class):
                    continue
                if in_class:
                    ds = deco(node)
                    kind = ("py:property" if ds & {"property", "cached_property", "setter", "getter"}
                            else "py:classmethod" if "classmethod" in ds
                            else "py:staticmethod" if "staticmethod" in ds else "py:method")
                else:
                    kind = "py:function"
                out.append((prefix + node.name, kind))
            elif isinstance(node, ast.ClassDef):
                if hidden(node.name, in_class):
                    continue
                out.append((prefix + node.name, "py:class"))
                if depth < 2:
                    walk(node.body, prefix + node.name + ".", True, depth + 1)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                ts = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in ts:
                    for e in (t.elts if isinstance(t, (ast.Tuple, ast.List)) else [t]):
                        if isinstance(e, ast.Name) and not hidden(e.id, in_class):
                            out.append((prefix + e.id, "py:attribute" if in_class else "py:data"))
            elif not in_class and isinstance(node, ast.ImportFrom):
                # a name the module re-exports from its own package
                # (pexpect.spawn is pexpect.pty_spawn.spawn): an alias row,
                # and "*" for a star import (names_build expands it)
                try:
                    target = (importlib.util.resolve_name("." * node.level + (node.module or ""), pkg)
                              if node.level else node.module)
                except Exception:
                    target = None
                # (names_build keeps those within one distribution: pwn's
                # names come from pwnlib)
                if target and not target.startswith("__future__"):
                    for a in node.names:
                        if a.name == "*":
                            out.append((mod + ".*", "py:alias", target + ".*"))
                        elif not hidden(a.asname or a.name, False):
                            # ("py:alias!": listed in __all__, the module's
                            # public name even from another distribution)
                            out.append((mod + "." + (a.asname or a.name),
                                        "py:alias!" if (a.asname or a.name) in listed else "py:alias",
                                        target + "." + a.name))
            elif not in_class and isinstance(node, (ast.If, ast.Try)):
                walk(node.body, prefix, in_class, depth)
                for h in getattr(node, "handlers", []) or []:
                    walk(h.body, prefix, in_class, depth)
                walk(getattr(node, "orelse", []) or [], prefix, in_class, depth)
    walk(tree.body, mod + ".", False, 0)
    # a name __all__ lists that no statement here binds (calendar's months
    # come from globals().update(...), a loop or exec): still the module's
    # public name, on its page
    have = {r[0] for r in out}
    for n in sorted(listed):
        if n.isidentifier() and mod + "." + n not in have:
            out.append((mod + "." + n, "py:data"))
    # one row per name, a definition before an import of it ("try: from
    # _locale import getencoding / except: def getencoding()"); every import
    # of a name is kept (names_build takes the first it can resolve)
    defined = {r[0] for r in out if len(r) == 2}
    seen, uniq = set(), []
    for r in out:
        if len(r) == 3:
            if r[0] not in defined:
                uniq.append(r)
        elif r[0] not in seen:
            seen.add(r[0])
            uniq.append(r)
    return uniq


def _ext_names(mods):
    """Public names of extension / built-in modules, by importing them (in
    this child process only): classes with their public members."""
    import importlib
    import inspect
    out = []
    devnull = os.open(os.devnull, os.O_RDWR)
    save = [os.dup(1), os.dup(2)]
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    try:
        for mod in mods:
            try:
                m = importlib.import_module(mod)
            except BaseException:
                continue
            out.append((mod, mod, "py:module"))
            names = getattr(m, "__all__", None)
            if not isinstance(names, (list, tuple)):
                names = [n for n in dir(m) if not n.startswith("_")]
            for n in names:
                try:
                    o = getattr(m, n)
                except Exception:
                    continue
                if inspect.ismodule(o):
                    continue
                if inspect.isclass(o):
                    out.append((mod, mod + "." + n, "py:class"))
                    try:
                        for mn, mv in list(vars(o).items()):
                            if not mn.startswith("_"):
                                out.append((mod, "%s.%s.%s" % (mod, n, mn),
                                            "py:method" if callable(mv) else "py:attribute"))
                    except Exception:
                        pass
                elif callable(o):
                    out.append((mod, mod + "." + n, "py:function"))
                else:
                    out.append((mod, mod + "." + n, "py:data"))
    finally:
        os.dup2(save[0], 1)
        os.dup2(save[1], 2)
    return out


def cmd_names_scan(outpath, jobs=8):
    """Every inventoried module's names -> OUT (module, name, kind): source
    and stubs by ast in parallel; extension and built-in modules without a
    stub by importing them in one child process (time-bounded)."""
    import concurrent.futures as cf_
    import subprocess
    import json as _json
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
    mods = {}
    for d in _all_dists():
        for m, (p, _pkg) in d.items():
            mods.setdefault(m, p)
    for m, (p, _pkg) in _stdlib_modules().items():
        mods.setdefault(m, p)
    src, ext = [], []
    rows = []
    for m, p in sorted(mods.items()):
        if p.endswith((".py", ".pyi")):
            src.append((m, p))
        else:
            # every module has its row (a private or failing extension too)
            rows.append((m, m, "py:module"))
            if not any(c.startswith("_") for c in m.split(".")):
                ext.append(m)
    with cf_.ProcessPoolExecutor(max_workers=max(1, jobs)) as ex:
        for (m, _p), names in zip(src, ex.map(_ast_names, src, chunksize=64)):
            rows += [(m,) + tuple(r) for r in names]
    if ext:
        try:
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "names-ext"] + ext,
                               capture_output=True, timeout=180, stdin=subprocess.DEVNULL, cwd="/",
                               env=dict(os.environ, PWNLIB_NOTERM="1", TERM="dumb", MPLBACKEND="Agg",
                                        PYTHONDONTWRITEBYTECODE="1"), start_new_session=True)
            for ln in r.stdout.decode("utf-8", "replace").splitlines():
                p = ln.split("\t")
                if len(p) in (3, 4):
                    rows.append(tuple(p))
        except subprocess.TimeoutExpired:
            pass
    tmp = outpath + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write("\t".join(r) + "\n")
    os.replace(tmp, outpath)
    return 0


def _all_dists():
    import importlib.metadata as im
    for d in im.distributions():
        try:
            loc = str(d.locate_file(""))
        except Exception:
            continue
        yield _dist_modules(d, loc)


# ── target half: introspection ───────────────────────────────────────────

_SKIP_DUNDER = {
    "__dict__", "__weakref__", "__module__", "__doc__", "__init__", "__new__", "__annotations__",
    "__slots__", "__qualname__", "__firstlineno__", "__static_attributes__", "__init_subclass__",
    "__subclasshook__", "__orig_bases__", "__parameters__", "__abstractmethods__", "__match_args__",
    "__dataclass_fields__", "__dataclass_params__", "__hash__", "__annotate__", "__annotate_func__",
    "__annotations_cache__", "__type_params__", "__protocol_attrs__", "__non_callable_proto_members__",
    "__callable_proto_members_only__", "__reduce__", "__reduce_ex__", "__getstate__", "__setstate__",
    "__getnewargs__", "__getnewargs_ex__", "__class_getitem__", "__sizeof__", "__format__",
    "__nb_signature__", "__members__", "_member_map_", "_member_names_", "_value2member_map_",
}
_ADDR0 = re.compile(r" at 0x[0-9A-Fa-f]+")
# reprs of objects that have a name: the name (Sphinx's object_description
# shows `dict` for a default of `<class 'dict'>`, `len` for a built-in)
_NAMED = [(re.compile(r"<class '([\w.]+)'>"), r"\1"),
          (re.compile(r"<(?:function|built-in function|cyfunction) ([\w.<>]+)>"), r"\1"),
          (re.compile(r"<built-in method ([\w]+) of [^<>]*?(?:object|type|module)(?: '[\w.]+')?>"), r"\1"),
          (re.compile(r"<enum '([\w.]+)'>"), r"\1")]


class _Addr(object):
    """_ADDR.sub(): addresses dropped, named objects by name."""
    def sub(self, _repl, text):
        text = _ADDR0.sub("", text)
        for rx, to in _NAMED:
            text = rx.sub(to, text)
        return text


_ADDR = _Addr()


def _short_repr(v, limit=120):
    try:
        r = repr(v)
    except Exception:
        return None
    r = _ADDR.sub("", r)
    r = " ".join(r.split())
    if len(r) > limit:
        r = r[:limit - 1] + "…"
    return r


def _clean_doc(doc):
    import inspect
    if not isinstance(doc, str):
        return ""
    return inspect.cleandoc(doc)


def _doc_of(obj):
    import inspect
    try:
        d = inspect.getdoc(obj)
    except Exception:
        d = getattr(obj, "__doc__", None)
    return d if isinstance(d, str) else ""


def _sig(obj, strip_first=False, name=None):
    """-> (signature text or None, docstring with a leading signature line
    removed when that is where the signature came from)."""
    import inspect
    doc = _doc_of(obj)
    s = None
    try:
        sig = inspect.signature(obj)
        if strip_first:
            ps = list(sig.parameters.values())
            if ps and ps[0].kind in (ps[0].POSITIONAL_ONLY, ps[0].POSITIONAL_OR_KEYWORD) \
                    and ps[0].name in ("self", "cls", "mcs", "klass", "_self"):
                sig = sig.replace(parameters=ps[1:])
        s = str(_unquote(sig))
    except (ValueError, TypeError, RuntimeError, AttributeError, NameError):
        s = None
    except Exception:
        s = None
    # pybind11 / nanobind / C functions: "name(args) -> ret" as the first
    # docstring line (sphinx autodoc_docstring_signature)
    if doc and name:
        # (an overloaded binding lists one signature per line)
        lines = doc.split("\n")
        rx = re.compile(r"^\s*(?:[\w.]+\.)?" + re.escape(name) + r"(\(.*\)(?:\s*->\s*.+)?)\s*$")
        sigs = []
        while len(sigs) < len(lines) and rx.match(lines[len(sigs)]):
            sigs.append(rx.match(lines[len(sigs)]).group(1))
        # (a real signature wins: ctypes.create_string_buffer(init, size=None)
        # keeps its usage lines as text)
        if sigs and (s is None or s in ("(*args, **kwargs)", "(self, /, *args, **kwargs)", "(...)")):
            if strip_first:
                sigs = [re.sub(r"^\(\s*self\s*(?::\s*[^,)]+)?\s*(,\s*|(?=\)))", "(", x) for x in sigs]
            sigs = [_ADDR.sub("", " ".join(x.split())) for x in sigs]
            s = "\n".join(sigs)
            doc = _clean_doc("\n".join(lines[len(sigs):]).strip("\n"))
            if len(sigs) > 1:
                over = _overloads(doc, len(sigs))
                if over is not None:
                    intro, docs = over
                    return s, intro, list(zip(sigs, docs))
    if s is not None:
        s = "\n".join(_ADDR.sub("", " ".join(x.split())) for x in s.split("\n"))
    return s, doc, None


def _overloads(doc, n):
    """pybind11 / nanobind's "Overloaded function.\n\n1. ``sig``\n\ndoc ..."
    -> (text before the list, [doc of each overload]); None when the
    docstring is not that list."""
    lines = doc.split("\n")
    starts = [i for i, l in enumerate(lines) if re.match(r"^\d+\. ``.*``\s*$", l.strip())]
    if len(starts) != n:
        return None
    intro = "\n".join(lines[:starts[0]]).strip()
    if intro.rstrip(".") == "Overloaded function":
        intro = ""
    docs = []
    for k, st in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(lines)
        docs.append(_clean_doc("\n".join(lines[st + 1:end]).strip("\n")))
    return intro, docs


class _Ann(object):
    """A string annotation shown as written (`arch: int`, not `arch: 'int'`:
    `from __future__ import annotations` makes every annotation a string)."""
    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return self.text


def _unquote(sig):
    try:
        ps = [p.replace(annotation=_Ann(p.annotation)) if isinstance(p.annotation, str) else p
              for p in sig.parameters.values()]
        # a default whose repr runs on (a 200-item tuple, a long table):
        # its start, then "…"
        for i, p in enumerate(ps):
            if p.default is not p.empty:
                try:
                    r = repr(p.default)
                except Exception:
                    continue
                if len(r) > 60:
                    ps[i] = p.replace(default=_Ann(_ADDR.sub("", r)[:57] + "\u2026"))
        ret = sig.return_annotation
        return sig.replace(parameters=ps, return_annotation=_Ann(ret) if isinstance(ret, str) else ret)
    except Exception:
        return sig


def _defining(obj):
    m = getattr(obj, "__module__", None)
    return m if isinstance(m, str) else None


def _source_docs(path):
    """Attribute docstrings from the source (a string after an assignment,
    or #: comments before it), as Sphinx reads them: {qualname: doc}, and
    the names assigned at module level."""
    import ast
    out, assigned = {}, set()
    if not path or not path.endswith(".py"):
        return out, None
    try:
        with open(path, "rb") as fh:
            src = fh.read()
        tree = ast.parse(src)
        text = src.decode("utf-8", "replace").split("\n")
    except Exception:
        return out, None

    def targets(node):
        if isinstance(node, ast.Assign):
            ts = node.targets
        elif isinstance(node, ast.AnnAssign):
            ts = [node.target]
        else:
            return []
        names = []
        for t in ts:
            if isinstance(t, ast.Name):
                names.append(t.id)
            elif isinstance(t, (ast.Tuple, ast.List)):
                names += [e.id for e in t.elts if isinstance(e, ast.Name)]
        return names

    def walk(body, prefix, top):
        for i, node in enumerate(body):
            names = targets(node)
            if top:
                assigned.update(names)
            if names:
                doc = None
                nxt = body[i + 1] if i + 1 < len(body) else None
                if isinstance(nxt, ast.Expr) and isinstance(getattr(nxt, "value", None), ast.Constant) \
                        and isinstance(nxt.value.value, str):
                    doc = nxt.value.value
                else:
                    ln = node.lineno - 2
                    com = []
                    while ln >= 0 and text[ln].strip().startswith("#:"):
                        com.insert(0, text[ln].strip()[2:].strip())
                        ln -= 1
                    if com:
                        doc = "\n".join(com)
                if doc:
                    for n in names:
                        out[prefix + n] = _clean_doc(doc)
            elif isinstance(node, ast.ClassDef):
                walk(node.body, prefix + node.name + ".", False)
            elif top and isinstance(node, (ast.If, ast.Try)):
                walk(node.body, prefix, True)
                for h in getattr(node, "handlers", []) or []:
                    walk(h.body, prefix, True)
                walk(getattr(node, "orelse", []) or [], prefix, True)
            elif top and isinstance(node, (ast.Import, ast.ImportFrom)):
                pass
    walk(tree.body, "", True)
    return out, assigned


def _member_kind(raw):
    import inspect
    if isinstance(raw, staticmethod):
        return "staticmethod", raw.__func__
    if isinstance(raw, classmethod):
        return "classmethod", raw.__func__
    if isinstance(raw, property):
        return "property", raw
    try:
        import functools
        if isinstance(raw, functools.cached_property):
            return "property", raw
    except Exception:
        pass
    if inspect.isclass(raw):
        return "class", raw
    if inspect.isroutine(raw) or inspect.ismethoddescriptor(raw) or (
            callable(raw) and type(raw).__name__ in ("nb_func", "nb_method", "cython_function_or_method",
                                                   "fused_cython_function", "method-wrapper")):
        return "method", raw
    if inspect.isdatadescriptor(raw):
        return "property", raw
    return "attribute", raw


def _is_async(f):
    import inspect
    try:
        return inspect.iscoroutinefunction(f) or inspect.isasyncgenfunction(f)
    except Exception:
        return False


def _abstract(f):
    return bool(getattr(f, "__isabstractmethod__", False))


def _class_record(cls, modname, srcdocs, depth=0):
    import inspect
    qual = getattr(cls, "__qualname__", cls.__name__)
    try:
        sig, doc, _ov = _sig(cls, False, cls.__name__)
    except Exception:
        sig, doc = None, _doc_of(cls)
    # a class's own docstring only (inspect.getdoc would hand an Enum
    # subclass Enum's "Create a collection of name/value pairs")
    try:
        own_doc = cls.__dict__.get("__doc__")
        if not isinstance(own_doc, str):
            # a binding's type keeps its doc in the type slot, not in
            # __dict__ (lief's it_sections): its own unless a base has it
            own_doc = cls.__doc__
            if not isinstance(own_doc, str) or any(getattr(b, "__doc__", None) == own_doc for b in cls.__mro__[1:]):
                own_doc = None
            elif not doc:
                doc = _clean_doc(own_doc)
    except Exception:
        own_doc = None
    if not isinstance(own_doc, str):
        doc = ""
    if sig == "(*args, **kwargs)" or (sig == "()" and not inspect.isfunction(getattr(cls, "__init__", None))
                                      and not inspect.isfunction(getattr(cls, "__new__", None))):
        sig = None  # a C type with no text signature (os.DirEntry)
    # a class whose docstring is object's / type's own says nothing
    if doc and doc in (_doc_of(object), _doc_of(type)):
        doc = ""
    if not doc and getattr(cls, "__init__", None) is not None and cls.__init__ is not object.__init__:
        try:
            idoc = _clean_doc(cls.__dict__.get("__init__").__doc__) if "__init__" in cls.__dict__ else ""
        except Exception:
            idoc = ""
        # (never the slot wrapper's "Initialize self.  See help(type(self))")
        doc = "" if not idoc or idoc.startswith("Initialize self.") else idoc
    bases = []
    for b in getattr(cls, "__bases__", ()) or ():
        if b is object:
            continue
        bases.append({"module": _defining(b) or "", "qualname": getattr(b, "__qualname__", b.__name__)})
    members = []
    own = set()
    try:
        items = list(cls.__dict__.items())
    except Exception:
        items = []
    for name, raw in items:
        if not isinstance(name, str):
            continue
        if name.startswith("_") and not (name.startswith("__") and name.endswith("__")):
            continue
        if name in _SKIP_DUNDER:
            continue
        kind, obj = _member_kind(raw)
        # (special names: only methods, never C slots like __vectorcalloffset__)
        if name.startswith("__") and (kind not in ("method", "classmethod", "staticmethod")):
            continue
        own.add(name)
        rec = {"name": name, "kind": kind}
        try:
            if kind == "class":
                if depth < 3 and _defining(obj) == _defining(cls):
                    rec = _class_record(obj, modname, srcdocs, depth + 1)
                    rec["name"] = name
                else:
                    rec = {"name": name, "kind": "attribute",
                           "value": "%s.%s" % (_defining(obj), getattr(obj, "__qualname__", name))}
            elif kind in ("method", "classmethod", "staticmethod"):
                msig, mdoc, mover = _sig(obj, kind != "staticmethod", name)
                # a special method is listed when it is Python code with a
                # docstring of its own (pwntools' tube.__lshift__), never a
                # C slot or binding's generated one
                if name.startswith("__") and not (inspect.isfunction(obj) and isinstance(obj.__doc__, str)):
                    own.discard(name)
                    continue
                rec.update(sig=msig, doc=mdoc, abstract=_abstract(obj), is_async=_is_async(obj), overloads=mover)
            elif kind == "property":
                fget = getattr(obj, "fget", None) or getattr(obj, "func", None)
                mdoc = _doc_of(obj) or (fget is not None and _doc_of(fget)) or ""
                rtype = None
                try:
                    ann = getattr(fget, "__annotations__", {}) or {}
                    r = ann.get("return")
                    if r is not None:
                        rtype = r if isinstance(r, str) else inspect.formatannotation(r)
                except Exception:
                    pass
                rec.update(doc=mdoc, type=rtype, abstract=_abstract(fget) if fget else False)
            else:
                rec.update(value=_short_repr(raw), doc=srcdocs.get(qual + "." + name, ""))
        except Exception as e:
            rec.update(doc="", error=str(e))
        members.append(rec)
    # inherited members, grouped by the class that defines them
    inherited = []
    seen = set(own)
    try:
        mro = inspect.getmro(cls)[1:]
    except Exception:
        mro = ()
    for b in mro:
        if b is object:
            continue
        names = []
        try:
            bitems = list(b.__dict__.items())
        except Exception:
            bitems = []
        for name, raw in bitems:
            if not isinstance(name, str) or name in seen:
                continue
            if name.startswith("_") and not (name.startswith("__") and name.endswith("__")):
                continue
            if name in _SKIP_DUNDER:
                continue
            if name.startswith("__"):
                k, _o = _member_kind(raw)
                if k not in ("method", "classmethod", "staticmethod") or not inspect.isfunction(_o) or \
                        not isinstance(_o.__doc__, str):
                    continue
            seen.add(name)
            names.append(name)
        if names:
            inherited.append({"module": _defining(b) or "", "qualname": getattr(b, "__qualname__", b.__name__),
                              "names": names})
    kind = "exception" if isinstance(cls, type) and issubclass(cls, BaseException) else "class"
    return {"name": cls.__name__, "qualname": qual, "kind": kind, "sig": sig, "doc": doc,
            "bases": bases, "members": members, "inherited": inherited,
            "abstract": bool(getattr(cls, "__abstractmethods__", None)), "line": _line(cls)}


def _line(obj):
    import inspect
    try:
        return inspect.getsourcelines(obj)[1]
    except Exception:
        return None


def cmd_introspect(modname, outpath, tops=""):
    import importlib
    import inspect
    import pkgutil
    # this script's directory is not the reader's: drop it from the path
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
    res = {"module": modname, "ok": False}
    # imports may print, prompt or draw: keep fds 0-2 away from the caller
    devnull = os.open(os.devnull, os.O_RDWR)
    save = [os.dup(1), os.dup(2)]
    os.dup2(devnull, 0)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    try:
        try:
            mod = importlib.import_module(modname)
        except BaseException as e:  # SystemExit from a script module too
            res["error"] = "%s: %s" % (type(e).__name__, e)
            mod = None
        if mod is not None:
            res.update(_introspect(mod, modname, set(t for t in tops.split(",") if t)))
            res["ok"] = True
    finally:
        os.dup2(save[0], 1)
        os.dup2(save[1], 2)
    with open(outpath, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    return 0


def _imported_names(mod, path):
    """{name: module it was imported from} for `from X import *` and
    `from X import NAME` at the top of the module's source (relative
    imports resolved); a star import gives the names that module has."""
    import ast
    import importlib.util
    out = {}
    if not path or not path.endswith(".py"):
        return out
    try:
        with open(path, "rb") as fh:
            tree = ast.parse(fh.read())
    except Exception:
        return out
    pkg = mod.__name__ if hasattr(mod, "__path__") else mod.__name__.rpartition(".")[0]
    stars = []

    def walk(body):
        for node in body:
            if isinstance(node, ast.ImportFrom):
                try:
                    target = importlib.util.resolve_name("." * node.level + (node.module or ""), pkg) \
                        if node.level else node.module
                except Exception:
                    continue
                for a in node.names:
                    if a.name == "*":
                        stars.append(target)
                    else:
                        out.setdefault(a.asname or a.name, target)
            elif isinstance(node, (ast.If, ast.Try)):
                walk(node.body)
                for h in getattr(node, "handlers", []) or []:
                    walk(h.body)
                walk(getattr(node, "orelse", []) or [])
    walk(tree.body)
    for target in stars:
        m = sys.modules.get(target)
        if m is None:
            continue
        names = getattr(m, "__all__", None)
        if not isinstance(names, (list, tuple)):
            names = [n for n in vars(m) if not n.startswith("_")]
        for n in names:
            out.setdefault(n, target)
    return out


def _introspect(mod, modname, tops=()):
    import inspect
    import pkgutil
    real = getattr(mod, "__name__", modname)
    path = getattr(mod, "__file__", None) or ""
    srcdocs, assigned = _source_docs(path)
    all_ = getattr(mod, "__all__", None)
    if not (isinstance(all_, (list, tuple)) and all(isinstance(x, str) for x in all_)):
        all_ = None
    top = modname.split(".")[0]
    ext = not path.endswith(".py")

    def own(obj):
        d = _defining(obj)
        if d in (modname, real):
            return True
        if d and d.split(".")[0] == top and any(c.startswith("_") for c in d.split(".")[1:]):
            return True  # implemented in a private module (lief._lief.ELF)
        return False

    names = list(all_) if all_ is not None else sorted(n for n in dir(mod) if not n.startswith("_"))
    names = list(dict.fromkeys(names))  # (an __all__ extended twice lists a name twice)
    all_set = set(names) if all_ is not None else None
    if all_ is not None:
        # the module's own public names __all__ leaves out (tokenize.endpats):
        # public by the naming rule, and the name index lists them; kept
        # below only if defined or assigned here (not its imports)
        names += sorted(n for n in dir(mod) if not n.startswith("_") and n not in all_set)
    classes, functions, data, submods, reexp = [], [], [], [], []
    tops = set(tops) | {top}

    imported = None

    def reexport(obj, name, kind):
        d = _defining(obj)
        q = getattr(obj, "__qualname__", name)
        if assigned is not None and name in assigned and d and "<" not in q:
            # bound here by an assignment (binop_handler = Engine.binop_handler),
            # not an import: a name of this module, an alias entry
            data.append({"name": name, "kind": "data", "value": None, "type": None,
                         "doc": "Alias of :%s:`%s.%s`." % ("class" if inspect.isclass(obj) else "func", d, q)})
            return
        if d and d.split(".")[0] in tops and "<" not in q:
            reexp.append({"name": name, "kind": kind, "origin": d + "." + q})
    # one object under several names: documented under its own __name__
    # (elftools' TunnelAdapter), the others are alias lines
    first_name = {}  # id of a class / function -> the name it is documented under
    for name in names:
        try:
            o = getattr(mod, name)
        except Exception:
            continue
        if (inspect.isclass(o) or inspect.isroutine(o)) and getattr(o, "__name__", None) == name:
            first_name.setdefault(id(o), name)
    for name in names:
        try:
            obj = getattr(mod, name)
        except Exception:
            continue
        if (inspect.isclass(obj) or inspect.isroutine(obj)) and first_name.get(id(obj), name) != name:
            # a second name of the same object (elftools' Tunnel = TunnelAdapter):
            # an alias line, not the whole documentation again
            data.append({"name": name, "kind": "data", "value": first_name[id(obj)], "type": None,
                         "doc": "Alias of :%s:`%s`." % ("class" if inspect.isclass(obj) else "func",
                                                       first_name[id(obj)])})
            continue
        if inspect.isclass(obj) or inspect.isroutine(obj):
            first_name.setdefault(id(obj), name)
        if inspect.ismodule(obj):
            mn = getattr(obj, "__name__", "") or ""
            private = any(c.startswith("_") for c in mn.split(".")[1:])
            if mn.split(".")[0] == top and private and _is_ident(name) and not name.startswith("_"):
                submods.append(modname + "." + name)  # lief.ELF (lief._lief.ELF)
            elif mn.startswith(modname + ".") and not private:
                submods.append(mn)
            continue
        listed = all_set is not None and name in all_set
        if inspect.isclass(obj):
            if listed or own(obj):
                try:
                    rec = _class_record(obj, modname, srcdocs)
                    rec["name"] = name
                    if _defining(obj) not in (modname, real) and not any(
                            c.startswith("_") for c in (_defining(obj) or "").split(".")[1:]):
                        rec["origin"] = "%s.%s" % (_defining(obj), getattr(obj, "__qualname__", name))
                    classes.append(rec)
                except Exception as e:
                    classes.append({"name": name, "kind": "class", "doc": "", "error": str(e),
                                    "members": [], "inherited": [], "bases": []})
            else:
                reexport(obj, name, "exception" if issubclass(obj, BaseException) else "class")
            continue
        if inspect.isroutine(obj) or (callable(obj) and type(obj).__name__ in ("nb_func", "cython_function_or_method")):
            if listed or own(obj):
                sig, doc, over = _sig(obj, False, name)
                functions.append({"name": name, "kind": "function", "sig": sig, "doc": doc, "overloads": over,
                                  "is_async": _is_async(obj), "line": _line(obj),
                                  "origin": None if (_defining(obj) in (modname, real, None) or any(
                                      c.startswith("_") for c in _defining(obj).split(".")[1:])) else
                                  "%s.%s" % (_defining(obj), getattr(obj, "__qualname__", name))})
            else:
                reexport(obj, name, "function")
            continue
        # data: listed in __all__, assigned in this module's source, or (an
        # extension module, no source) any public value
        if listed or (assigned is not None and name in assigned) or (assigned is None and ext):
            ann = None
            try:
                a = (getattr(mod, "__annotations__", {}) or {}).get(name)
                if a is not None:
                    ann = a if isinstance(a, str) else inspect.formatannotation(a)
            except Exception:
                pass
            data.append({"name": name, "kind": "data", "value": _short_repr(obj), "type": ann,
                         "doc": srcdocs.get(name, "")})
        elif not name.startswith("_"):
            # a value imported from a module of this distribution (unicorn's
            # `from .unicorn_const import *`: UC_ARCH_X86 ...; pwn's PIPE)
            if imported is None:
                imported = _imported_names(mod, path)
            o = imported.get(name)
            if o and o.split(".")[0] in tops:
                reexp.append({"name": name, "kind": "data", "origin": o + "." + name, "value": _short_repr(obj)})
    if hasattr(mod, "__path__"):
        try:
            for m in pkgutil.iter_modules(mod.__path__):
                full = modname + "." + m.name
                if full not in submods and _is_ident(m.name) and m.name != "__main__" \
                        and not m.name.startswith("_"):
                    submods.append(full)
        except Exception:
            pass
    return {"name": real, "doc": _doc_of(mod) if isinstance(getattr(mod, "__doc__", None), str) else "",
            "file": path, "package": hasattr(mod, "__path__"), "all": all_ is not None,
            "classes": classes, "functions": functions, "data": data, "submodules": sorted(set(submods)),
            "reexports": reexp}


# ── system half: docstrings -> Sphinx reST (napoleon, roughly) ───────────

_GOOGLE = {
    "args": "params", "arguments": "params", "parameters": "params", "params": "params",
    "param": "params", "parameter": "params",
    "keyword args": "kwargs", "keyword arguments": "kwargs", "kwargs": "kwargs",
    "other parameters": "other", "other params": "other",
    "returns": "returns", "return": "returns", "yields": "yields", "yield": "yields",
    "raises": "raises", "raise": "raises", "exceptions": "raises", "except": "raises",
    "warns": "warns", "warn": "warns",
    "attributes": "attrs", "attribute": "attrs",
    "example": "rubric", "examples": "rubric", "references": "rubric", "methods": "rubric",
    "usage": "rubric", "notes": "note", "note": "note", "warning": "warning", "warnings": "warning",
    "caution": "caution", "danger": "danger", "tip": "tip", "hint": "hint", "important": "important",
    "attention": "attention", "error": "error", "see also": "seealso", "todo": "todo",
}
_GHEAD = re.compile(r"^(\s*)(%s)\s*:\s*$" % "|".join(sorted((re.escape(k) for k in _GOOGLE), key=len, reverse=True)),
                    re.I | re.M)
_NUNDER = re.compile(r"^\s*-{3,}\s*$")


def _indent(s):
    return len(s) - len(s.lstrip(" "))


def _dedent(lines):
    ind = min((_indent(l) for l in lines if l.strip()), default=0)
    return [l[ind:] if l.strip() else "" for l in lines]


def _field_body(first, rest, keep=False):
    """A field's text: its first line after the marker, the rest indented
    (`keep`: `rest` is already placed relative to `first`, a literal block's
    deeper indent included: not dedented again)."""
    rest = list(rest) if keep else _dedent(rest)
    while rest and not rest[-1].strip():
        rest.pop()
    # (a literal block, or a list (numpy's "* integer_like" alternatives)
    # whose first item would sit on the field's own line: a body of its own)
    if (first.rstrip().endswith("::") or re.match(r"^[*+-] \S", first.strip())) and rest:
        # (a literal block must sit deeper than the paragraph that opens it:
        # that paragraph goes to the body's own line)
        return [""] + ["    " + first.strip()] + [("    " + l) if l.strip() else "" for l in rest]
    out = [first.strip()]
    out += [("    " + l) if l.strip() else "" for l in rest]
    if not out[0] and len(out) > 1:
        # the description starts on the next line: keep it as the body
        pass
    return out


def _entries(lines, numpy):
    """Split a parameter-like section into (head, [desc lines])."""
    lines = _dedent(lines)
    ents = []
    for l in lines:
        if l.strip() and _indent(l) == 0:
            ents.append([l.strip(), []])
        elif ents:
            ents[-1][1].append(l)
        elif l.strip():
            ents.append([l.strip(), []])
    return ents


_GENTRY = re.compile(r"^(\*{0,2}[\w.]+(?:\s*,\s*\*{0,2}[\w.]+)*)\s*(?:\(([^)]*)\))?\s*:(?:\s+(.*))?$|^(\*{0,2}[\w.]+)\s*(?:\(([^)]*)\))\s*$")
# "name - text" / "name -- text" entries (pexpect's Attributes:)
_DENTRY = re.compile(r"^(\*{0,2}[\w.]+)\s+(?:--?|\u2013)\s+(.*)$")
_NENTRY = re.compile(r"^(\*{0,2}[\w.]+(?:\s*,\s*\*{0,2}[\w.]+)*)\s*(?::\s*(.*))?$")


def _esc_star(name):
    # (a field name keeps its stars as written: "\*\*kwargs" came out "\\\kwargs")
    return name


def _section_fields(kind, lines, numpy):
    """A params / raises / returns section -> reST field-list lines, or None
    when its entries do not parse (it is then kept as a rubric + text)."""
    out = []
    ents = _entries(lines, numpy)
    if not ents:
        return []
    if kind in ("returns", "yields"):
        tag = "returns" if kind == "returns" else "Yields"
        if numpy:
            # "type" or "name : type" lines, each with an indented description
            if len(ents) == 1:
                head, desc = ents[0]
                m = _NENTRY.match(head)
                name, typ = (m.group(1), m.group(2)) if (m and m.group(2)) else (None, head)
                d = _dedent(desc)
                text = ((("**%s** -- " % name) if name else "") + (d[0].strip() if d else "")).strip()
                out += [":%s: %s" % (tag, text)] + [("    " + l) if l.strip() else "" for l in d[1:]]
                if kind == "returns" and typ:
                    out.append(":rtype: %s" % typ)
                return out
            items = []
            for head, desc in ents:
                m = _NENTRY.match(head)
                name, typ = (m.group(1), m.group(2)) if m and m.group(2) else (None, head)
                d = " ".join(x.strip() for x in desc if x.strip())
                items.append("* " + ((("**%s** (%s) -- " % (name, typ)) if name else ("*%s* -- " % typ)) + d).rstrip(" -"))
            return [":%s:" % tag] + ["    " + i for i in items]
        # Google: "type: description" or just a description
        allt = _dedent(lines)
        while allt and not allt[-1].strip():
            allt.pop()
        first = allt[0] if allt else ""
        m = re.match(r"^([\w.\[\], |*]+):\s+(.*)$", first)
        if m and not re.search(r"\s{2,}", m.group(1)) and len(m.group(1)) < 60 and " " not in m.group(1).strip().replace(", ", ","):
            typ, text = m.group(1).strip(), m.group(2)
            out = [":%s: %s" % (tag, text)] + [("    " + l) if l.strip() else "" for l in _dedent(allt[1:])]
            if kind == "returns":
                out.append(":rtype: %s" % typ)
            return out
        return [":%s: %s" % (tag, first.strip())] + [("    " + l) if l.strip() else "" for l in allt[1:]]
    for head, desc in ents:
        if numpy:
            m = _NENTRY.match(head)
            if not m:
                return None
            name, typ, first = m.group(1), m.group(2), ""
            dd = _dedent(desc)
            first, rest = (dd[0] if dd else ""), dd[1:]
            keep = True
        else:
            keep = False
            m = _GENTRY.match(head)
            if not m:
                dm = _DENTRY.match(head)
                if not dm:
                    return None
                m = _GENTRY.match(dm.group(1) + ": " + dm.group(2))
                if not m:
                    return None
            if m.group(1):
                name, typ, first = m.group(1), m.group(2), m.group(3) or ""
            else:
                name, typ, first = m.group(4), m.group(5), ""
            rest = desc
            if not first.strip() and desc:
                dd = _dedent(desc)
                first, rest = dd[0], dd[1:]
                keep = True
        body = _field_body(first, rest, keep)
        if kind in ("raises", "warns"):
            # "ValueError: why" (Google) / "ValueError\n    why" (NumPy)
            exc = name if (numpy or m.group(1)) else name
            if numpy and typ:
                body = _field_body(typ, desc)
            out.append(":%s %s: %s" % ("raises" if kind == "raises" else "warns", exc, body[0]))
            out += body[1:]
            continue
        role = {"params": "param", "kwargs": "keyword", "other": "param", "attrs": "ivar"}[kind]
        for nm in [n.strip() for n in name.split(",")]:
            out.append(":%s %s: %s" % (role, _esc_star(nm), body[0]))
            out += body[1:]
            if typ:
                t = typ.strip()
                tfield = {"param": "type", "keyword": "kwtype", "ivar": "vartype"}[role]
                out.append(":%s %s: %s" % (tfield, _esc_star(nm), t))
    return out


_NP_SECTIONS = ("Parameters", "Other Parameters", "Returns", "Yields", "Raises", "Attributes", "Keyword Arguments",
                "Keyword Args", "Receives", "Warns")


def _np_subheads(doc):
    """In a NumPy parameter section, a "Word:" line at the margin with an
    indented block under it (matplotlib's "Properties:" after **kwargs) is
    more of the parameter above, not a parameter named "Word:": indented
    into that parameter's description."""
    lines = doc.split("\n")
    out, sec, i = [], False, 0
    while i < len(lines):
        l = lines[i]
        if i + 1 < len(lines) and re.match(r"^\s*-{3,}\s*$", lines[i + 1]) and l.strip():
            sec = l.strip() in _NP_SECTIONS
        nxt = next((x for x in lines[i + 1:] if x.strip()), "")
        if sec and re.match(r"^[A-Z][\w ]{0,30}:\s*$", l) and _indent(nxt) > 0 and out:
            out.append("    " + l)
            i += 1
            while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > 0):
                out.append(("    " + lines[i]) if lines[i].strip() else lines[i])
                i += 1
            continue
        out.append(l)
        i += 1
    return "\n".join(out)


def napoleon(doc):
    """Google / NumPy docstring sections -> reST field lists, admonitions
    and rubrics (what sphinx.ext.napoleon makes of them); a reST docstring
    passes through unchanged."""
    lines = doc.split("\n")
    out = []
    i, n = 0, len(lines)
    in_code = False
    while i < n:
        l = lines[i]
        # leave literal blocks alone: a "::" paragraph's indented body
        m = _GHEAD.match(l)
        numpy = False
        title = None
        if m and not in_code:
            title = m.group(2)
            base = len(m.group(1))
            j = i + 1
        elif (i + 1 < n and _NUNDER.match(lines[i + 1]) and l.strip()
              and l.strip().lower() in _GOOGLE and _indent(l) == _indent(lines[i + 1])
              and len(lines[i + 1].strip()) >= len(l.strip()) - 1):
            title = l.strip()
            base = _indent(l)
            numpy = True
            j = i + 2
        if title is None:
            out.append(l)
            i += 1
            continue
        # the section's body: more indented than the header (Google), or up
        # to the next NumPy header / dedent (NumPy)
        body = []
        while j < n:
            lj = lines[j]
            if numpy:
                if j + 1 < n and _NUNDER.match(lines[j + 1]) and lj.strip().lower() in _GOOGLE \
                        and _indent(lj) == base:
                    break
                if lj.strip() and _indent(lj) < base:
                    break
                if lj.strip() and _GHEAD.match(lj) and _indent(lj) == base:
                    break
            else:
                if lj.strip() and _indent(lj) <= base:
                    break
            body.append(lj)
            j += 1
        while body and not body[-1].strip():
            body.pop()
        if not body:
            # a header with nothing under it ("Arguments:" then its entries
            # at the same indent): plain text, not a section
            out.append(l)
            i += 1
            continue
        kind = _GOOGLE[title.lower()]
        pad = " " * base
        res = None
        if kind in ("params", "kwargs", "other", "attrs", "raises", "warns", "returns", "yields"):
            try:
                res = _section_fields(kind, body, numpy)
            except Exception:
                res = None
        if res is not None and kind in ("params", "kwargs", "other", "attrs", "raises", "warns",
                                         "returns", "yields"):
            if out and out[-1].strip():
                out.append("")
            if kind == "other":
                out += [pad + _title(title.strip().rstrip(":")), ""]
            out += [pad + x if x else "" for x in res]
            out.append("")
        elif kind in ("note", "warning", "caution", "danger", "tip", "hint", "important", "attention",
                      "error", "seealso"):
            if out and out[-1].strip():
                out.append("")
            out += [pad + ".. %s::" % kind, ""]
            out += [pad + "   " + x if x.strip() else "" for x in _dedent(body)]
            out.append("")
        elif kind == "todo":
            if out and out[-1].strip():
                out.append("")
            out += [pad + ".. admonition:: Todo", ""]
            out += [pad + "   " + x if x.strip() else "" for x in _dedent(body)]
            out.append("")
        else:
            if out and out[-1].strip():
                out.append("")
            out += [pad + _title(title.strip().rstrip(":")), ""]
            out += [pad + x if x.strip() else "" for x in _dedent(body)]
            out.append("")
        i = j
    return "\n".join(out)


_UNDER = re.compile(r"^\s*([=\-~^\"'`#*+<>.:_])\1{2,}\s*$")
# (a pipe table only with its "|---|" rule: a reST grid "| a | b |" is no Markdown)
# (a heading starts its paragraph and is indented at most 3: "    # comment"
# under a code line is no heading)
_MD_HINT = re.compile(r"^\s*(```|~~~)|(?:\A|\n\n) {0,3}#{1,6} \S|\]\([^)]+\)|^\s*\|\s*:?-{3,}:?\s*\|", re.M)
# (`name`\s: a default-role reference with an escaped plural, matplotlib's)
_RST_HINT = re.compile(r"(:\w[\w.+-]*:`|``|^\s*\.\. \w|^\s*:\w[^:]*:|::\s*$|`_\b|`__|`\\|\\[*_`|])", re.M)


def is_markdown(doc):
    # (a doctest's "# comment" line is no heading)
    paras = [p for p in re.split(r"\n\s*\n", doc) if not re.search(r"^\s*>>>", p, re.M)]
    text = "\n\n".join(paras)
    if _RST_HINT.search(text):
        return False
    hints = [m.group(0) for m in _MD_HINT.finditer(text)]
    if not hints:
        return False
    # a "# ..." line alone (a comment in an example, pdb's) is weak: two
    # headings and no underlined (reST / plain) title, or a fence, a link, a table
    strong = [h for h in hints if "#" not in h]
    heads = len(hints) - len(strong)
    underlined = any(_is_under(a, b) for a, b in zip(doc.split("\n"), doc.split("\n")[1:]))
    return bool(strong) or (heads >= 2 and not underlined)


_PLAIN_ESC = re.compile(r"([\\`*|_'\"\[\]<>])")


def is_plain(doc):
    """A docstring with no reST in it (most of the C stdlib's, pydoc's own
    convention): what it shows is its text as written, not markup."""
    return not _RST_HINT.search(doc) and not _GHEAD.search(doc) and not re.search(
        r"^\s*(Parameters|Returns|Raises|Examples?)\s*\n\s*-{3,}", doc, re.M | re.I)


_SUBST = re.compile(r"(?<![|\w\\])\|([A-Za-z_][\w.]*)\|(?![|\w])")


def _is_under(title, under):
    """`under` underlines `title` (a section title in a docstring): one
    punctuation character repeated at least as long as the title, same indent."""
    # (one or two short is still a title: "Example:\n-------"; a "..." under
    # a code line is not)
    return bool(title.strip() and _UNDER.match(under) and not _UNDER.match(title)
                and len(under.strip()) >= max(4, len(title.strip()) - 2) and under.strip()[0] in "=-~^#*+"
                and _indent(under) == _indent(title))


def _listing(lines):
    """A paragraph whose lines are entries of their own (`name -- what`,
    `NAME: what`, or lines of uneven length), not prose wrapped at a width."""
    if len(lines) < 2:
        return False
    defs = sum(1 for l in lines if re.match(r"^\s*\S.{0,40}?(\s--?\s|\s\u2013\s|:\s)", l))
    if defs >= 2:
        return True
    # call forms, one per line ("plain(x) -> str", "<obj>.qsort -> callable")
    calls = sum(1 for l in lines if re.match(r"^\s*[\w.]+\(.*\)\s*(->.*)?$", l)
                or re.match(r"^\s*\S.*\s(?:->|-->|=>|\u2192)\s+\S", l))
    if calls >= 2 and calls * 2 >= len(lines):
        return True
    width = max(len(l.rstrip()) for l in lines)
    # (one line ending a sentence early is still prose; most lines short is not)
    short = sum(1 for l in lines[:-1] if len(l.rstrip()) < 0.7 * width)
    return _drawing(lines) or short * 2 >= len(lines) - 1


def _drawing(lines):
    """A diagram or a column-aligned table drawn in text: lines with two or
    more `|`, box corners (`+--`), box-drawing characters, or columns lined
    up by runs of spaces. Its layout is its meaning: kept as a text block."""
    # (a reST table is a table: simple "===  ===" or grid "+---+---+")
    # (a simple "===  ===" table is a table; a grid table "+---+" is kept as
    # drawn: docstrings' grids are often rows without separators, which
    # no reader takes as the table they look like)
    if re.match(r"^\s*=+( +=+)+\s*$", lines[0]):
        return False
    if len(lines) == 1:
        l = lines[0]
        return l.count("|") >= 2 and bool(re.search(r"[=\-~_]{5,}", l)) or bool(re.search(r"\+[-=]{3,}\+", l))
    bars = sum(1 for l in lines if l.count("|") >= 2 and not re.search(r"\|[A-Za-z_][\w.]*\|", l))
    boxes = sum(1 for l in lines if re.search(r"\+[-=]{2,}|[-=]{2,}\+|[\u2500-\u257f]", l))
    cols = sum(1 for l in lines if re.search(r"\S {3,}\S", l.strip()))
    return bars >= 2 or boxes >= 1 and len(lines) >= 2 or cols >= 2 and cols * 2 >= len(lines)


_PLAIN_MARK = re.compile(r"((?<![\w`\\])`[^`\s][^`\n]*?(?<=\S)`(?![\w`])"
                         r"|(?<![\w*\\])\*{1,2}[^*\s][^*\n]*?(?<=[^\s*\\])\*{1,2}(?![\w*]))")
_URL = re.compile(r"(https?://[^\s<>\"'`]+[^\s<>\"'`.,;:)\]])")


def _plain_text(lines):
    # (an address stays as written: escaping its "_" broke it)
    # (|name|: a parameter name as pyelftools and gyp write it -> code)
    def esc_text(b):
        # `name` is code and *word* emphasis, as plain docstrings mean them
        # (escaped, they showed as \`name\` and \*word\*)
        out = []
        for j, q in enumerate(_PLAIN_MARK.split(b)):
            if j % 2 == 0:
                # (a dunder name is code: escaped, "\_\_name\_\_" showed)
                for k, r in enumerate(re.split(r"(?<![\w`])(__\w+?__)(?!\w)", q)):
                    out.append(("``%s``" % r) if k % 2 else _PLAIN_ESC.sub(r"\\\1", r))
            elif q.startswith("`"):
                out.append("``%s``" % q.strip("`"))
            else:
                out.append(q)
        return "".join(out)

    def esc_part(p):
        bits = _SUBST.split(p)
        return "".join(("``%s``" % b) if i % 2 else esc_text(b) for i, b in enumerate(bits))

    def esc_line(l):
        parts = _URL.split(l)
        return "".join(p if i % 2 else esc_part(p) for i, p in enumerate(parts))
    esc = [esc_line(l) for l in lines]
    # a line that would start a list or an enumerator stays text
    return [re.sub(r"^(\s*)([-+*]|\d+[.)]|#\.)(\s)", r"\1\\\2\3", l) if i == 0 else l
            for i, l in enumerate(esc)]


_BULLET = re.compile(r"^([-*+]) +(\S.*)$")


def _plain_bullets(lines):
    """Plain lines that are a bullet list ("* a\n* b", hanging lines
    indented under an item, a nested list under one) -> reST list lines,
    else None."""
    m = _BULLET.match(lines[0])
    if not m or _indent(lines[0]) > 0:
        return None
    marker = m.group(1)
    items = []
    for l in lines:
        b = _BULLET.match(l)
        if b and b.group(1) == marker:
            items.append([b.group(2)])
        elif l.strip() and _indent(l) > 0:
            items[-1].append(l)
        else:
            return None
    out = []
    for it in items:
        text, rest = [it[0]], it[1:]
        k = next((i for i, l in enumerate(rest) if _BULLET.match(l.lstrip())), len(rest))
        text += [l.strip() for l in rest[:k]]
        nested = _plain_bullets(_dedent(rest[k:])) if k < len(rest) else None
        if k < len(rest) and nested is None:
            text += [l.strip() for l in rest[k:]]
        out.append("- " + " ".join(_plain_text([" ".join(text)])))
        if nested:
            out += [""] + ["  " + l if l else l for l in nested] + [""]
    return out


def plain_to_rst(doc):
    """Plain text -> reST that shows that text as written: prose paragraphs
    as text (every markup character escaped), a title underlined in the
    docstring as a rubric (never a section of the page), a paragraph of
    line-oriented entries or with indented lines (hanging continuations,
    aligned tables, code) as a literal block, and doctests as they are."""
    out = []
    state = {}

    def para_out(lines):
        if not lines or not any(l.strip() for l in lines):
            return
        # a title with its underline (not in a doctest's output)
        first_test = next((i for i, l in enumerate(lines) if l.lstrip().startswith(">>>")), len(lines))
        for i in range(min(len(lines), first_test) - 1):
            if _is_under(lines[i], lines[i + 1]):
                para_out(lines[:i])
                out.extend(["**" + " ".join(_plain_text([lines[i].strip()])) + "**", ""])
                return para_out(lines[i + 2:])
        # a doctest after some text ("Example:\n>>> ...")
        k = next((i for i, l in enumerate(lines) if l.lstrip().startswith(">>>")), None)
        if k is not None:
            if k > 0:
                para_out(lines[:k])
            base = _indent(lines[k])
            out.extend([l[base:] if l[:base].strip() == "" else l for l in lines[k:]] + [""])
            return
        # a bullet list ("* item" lines, after a line of text or not)
        for k in range(len(lines)):
            if _indent(lines[k]) == 0 and _BULLET.match(lines[k]):
                lst = _plain_bullets(lines[k:])
                if lst and all(_indent(l) == 0 and not _BULLET.match(l) for l in lines[:k]):
                    if k:
                        out.extend(_plain_text(lines[:k]) + [""])
                    out.extend(lst + [""])
                    return
                break
        if (any(_indent(l) > _indent(lines[0]) for l in lines[1:] if l.strip()) or _indent(lines[0]) > 0
                or _listing(lines) or _drawing(lines)):
            body = ["   " + l for l in _dedent(lines)]
            if state.get("code") == len(out):
                out.extend(body + [""])  # (one block with the text block just above)
            else:
                out.extend([".. code-block:: text", ""] + body + [""])
            state["code"] = len(out)
            return
        out.extend(_plain_text(lines) + [""])

    # a section's text indented under its title is the section's text
    lines = doc.strip("\n").split("\n")
    flat = []
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith(">>>"):
            while i < len(lines) and lines[i].strip():
                flat.append(lines[i])
                i += 1
            continue
        if i + 1 < len(lines) and _is_under(lines[i], lines[i + 1]):
            flat += lines[i:i + 2]
            i = _section_body(lines, i + 2, _indent(lines[i]), flat)
            continue
        flat.append(lines[i])
        i += 1
    for para in re.split(r"\n\s*\n", "\n".join(flat)):
        para_out(para.split("\n"))
    return "\n".join(out)


def prepare_doc(doc):
    """A docstring -> reST for a directive body."""
    doc = doc.replace("\t", "    ").rstrip()
    # an empty prompt closing a doctest (">>>" alone) shows nothing
    lines = doc.split("\n")
    doc = "\n".join(l for i, l in enumerate(lines)
                    if not (l.strip() == ">>>" and (i + 1 == len(lines) or not lines[i + 1].strip()))).rstrip()
    if not doc:
        return doc
    doc = _tex_math(doc)
    if is_plain(doc):
        return plain_to_rst(doc)
    doc = _balance_literals(doc)
    # Sphinx 9's directive names ("version-deprecated::"): the classic ones
    doc = re.sub(r"(?m)^(\s*\.\. )version-(added|changed|removed)::", r"\1version\2::", doc)
    doc = re.sub(r"(?m)^(\s*\.\. )version-deprecated::", r"\1deprecated::", doc)
    # a Markdown link in reST ("[Google Cloud](https://...)"): a reST link
    doc = re.sub(r"(?<![\\`])\[([^\]\[`]+?)\]\((https?://[^)\s]+)\)",
                 lambda m: "`%s <%s>`__" % (" ".join(m.group(1).split()), m.group(2)), doc)
    # a :math: role wrapped over lines: one line (the TeX unchanged)
    doc = re.sub(r":math:`([^`]*\n[^`]*)`", lambda m: ":math:`%s`" % " ".join(m.group(1).split()), doc)
    # a default-role name right before a colon ("from `.pyplot` or `.Figure`:")
    # was read as a role and shown escaped: a literal
    doc = re.sub(r"(?<![:`\w])`([^`\s][^`\n]*?)`(?=:(?!\w+:`))", r"``\1``", doc)
    doc = _md_fences(doc)
    doc = _orphan_literal_marks(doc)
    doc = _doctest_breaks(doc)
    doc = napoleon(_np_subheads(doc))
    # ":param \*\*kwargs:": the converter shows an unescaped name right
    # (as code), an escaped one as "\\\kwargs"
    doc = re.sub(r"(?m)^(\s*:\w+(?: [^:`]*?)? )([\\*]+)(\w+:)", lambda m: m.group(1) + m.group(2).replace("\\", "") + m.group(3), doc)
    doc = "\n".join(_lazy_items(_hanging_items(_kv_tables(doc.split("\n")))))
    # a role closed with one backtick too many (":class:`X``", an upstream
    # typo): the author's role, without the stray mark
    doc = re.sub(r"(:\w[\w.+-]*:`[^`\n]+`)`(?!`)", r"\1", doc)
    # |name| with no substitution defined: a parameter name, as code
    if not re.search(r"^\s*\.\. \|", doc, re.M):
        # (outside code and roles: ":math:`|Z| > p`" stays math)
        parts = re.split(r"(`[^`]*`)", doc)
        doc = "".join(p if i % 2 else _SUBST.sub(r"``\1``", p) for i, p in enumerate(parts))
    # a section title inside a docstring cannot be a section in a directive
    # body: Sphinx makes it a rubric
    lines = doc.split("\n")
    out = []
    i = 0
    lit = None  # inside a literal block ("::" or a directive): left as it is
    while i < len(lines):
        l = lines[i]
        if lit is not None:
            if not l.strip() or _indent(l) > lit:
                out.append(l)
                i += 1
                continue
            lit = None
        if l.rstrip().endswith("::") or re.match(r"^\s*\.\. [\w:-]+::", l):
            lit = _indent(l)
            out.append(l)
            i += 1
            continue
        if l.lstrip().startswith(">>>"):
            # a doctest, to its blank line (its output may hold "-----" lines)
            while i < len(lines) and lines[i].strip():
                out.append(lines[i])
                i += 1
            continue
        if (i + 1 < len(lines) and _is_under(l, lines[i + 1]) and len(l.strip()) < 80
                and (i == 0 or not lines[i - 1].strip())):
            out += [" " * _indent(l) + _title(l.strip()), ""]
            i = _section_body(lines, i + 2, _indent(l), out)
            continue
        if (_UNDER.match(l) and i + 2 < len(lines) and _is_under(lines[i + 1], lines[i + 2])
                and l.strip() == lines[i + 2].strip()):
            # overlined title
            out += [" " * _indent(lines[i + 1]) + _title(lines[i + 1].strip()), ""]
            i = _section_body(lines, i + 3, _indent(lines[i + 1]), out)
            continue
        out.append(l)
        i += 1
    return "\n".join(keep_entry_lines(out))


def _title(text):
    """A docstring's section title, shown as Sphinx's rubric is: a strong
    line. (Not the rubric directive: a block indented under it became the
    directive's content and was never shown.)"""
    return "**" + re.sub(r"([*`\\])", r"\\\1", text) + "**"


def _section_body(lines, i, ind, out):
    """The text under a docstring's section title, indented deeper than the
    title (pwntools writes "Assembly\n-----\n\n    To assemble ..."): at the
    title's indent, or the rubric made of the title would swallow it as
    directive content (and nothing of it would show). -> next index."""
    j = i
    while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > ind):
        j += 1
    block = lines[i:j]
    while block and not block[-1].strip():
        block.pop()
        j -= 1
    deep = [_indent(x) for x in block if x.strip()]
    if deep:
        cut = min(deep) - ind
        out += [x[cut:] if x.strip() else "" for x in block]
    return j


_DMATH = re.compile(r"^(\s*)\$\$(.+?)\$\$\s*$")
_IMATH = re.compile(r"(?<![\w$\\])\$(?![\s$])((?:[^$\n]|\n(?!\s*\n))*?[^\s$\\])\$(?![\w$])")


def _tex_math(doc):
    """TeX in a docstring ($...$, $$...$$ as sympy writes it): math (ruling
    8), its backslashes kept, not text to escape."""
    if "$" not in doc:
        return doc
    out = []
    for l in doc.split("\n"):
        m = _DMATH.match(l)
        if m:
            out += [m.group(1) + ".. math::", "", m.group(1) + "   " + m.group(2).strip(), ""]
            continue
        out.append(l)
    # inline, within a paragraph (a formula may wrap); never in a doctest
    paras = re.split(r"(\n\s*\n)", "\n".join(out))
    return "".join(p if i % 2 or re.search(r"^\s*>>>", p, re.M) else _IMATH.sub(
        lambda mm: ":math:`%s`" % " ".join(mm.group(1).split()) if (re.search(r"[\\^_{}=]", mm.group(1)) or re.match(r"^(?![\d\s])(?=.*[A-Za-z])(?=.*[(|+*/<>^])[^$]{1,40}$", mm.group(1))
            or re.match(r"^[A-Za-z]$", mm.group(1)) or re.match(r"^[A-Za-z]\w{0,2} ?[<>=+*/-] ?[-\w./]{1,8}$", mm.group(1)))
        else mm.group(0), p)
        for i, p in enumerate(paras))


def _balance_literals(doc):
    """An inline literal the author closed wrongly (sympy's "``R```", "``mul`"):
    closed as it was opened, so it does not run on into the next paragraph.
    Line by line, literals scanned left to right (a role's `x` is left alone)."""
    out = []
    for line in doc.split("\n"):
        i, res = 0, []
        while True:
            a = line.find("``", i)
            if a < 0:
                res.append(line[i:])
                break
            res.append(line[i:a])
            b = line.find("``", a + 2)
            single = re.search(r"(?<!`)`(?!`)", line[a + 2:])
            k = a + 2 + single.start() if single else -1
            if b >= 0 and (k < 0 or k > b):
                # well formed; "```" closing one too many
                end = b + 2
                if line[end:end + 1] == "`" and line[end + 1:end + 2] != "`":
                    res.append(line[a:end])
                    i = end + 1
                else:
                    res.append(line[a:end])
                    i = end
                continue
            if k >= 0 and (b < 0 or k < b) and re.match(r"[\s.,;:)!?'\"]|$", line[k + 1:k + 2]):
                res.append(line[a:k] + "``")  # "``mul`" -> "``mul``"
                i = k + 1
                continue
            res.append(line[a:a + 2])
            i = a + 2
        out.append("".join(res))
    return "\n".join(out)


def _md_fences(doc):
    """A Markdown code fence in a reST docstring (soupsieve's "```" around a
    doctest): a code block, its lines as they are."""
    lines = doc.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = re.match(r"^(\s*)(`{3,}|~{3,})\s*([\w+-]*)\s*$", lines[i])
        if m:
            ind, mark, lang = m.group(1), m.group(2), m.group(3)
            j = i + 1
            while j < len(lines) and not (lines[j].strip().startswith(mark[0] * len(mark))
                                          and not lines[j].strip().strip(mark[0])):
                j += 1
            if j < len(lines):
                body = lines[i + 1:j]
                first = next((x.strip() for x in body if x.strip()), "")
                lang = lang or ("python" if first.startswith(">>>") else "text")
                if out and out[-1].strip():
                    out.append("")
                out += [ind + ".. code-block:: " + lang, ""]
                cut = min([_indent(x) for x in body if x.strip()] or [len(ind)])
                cut = min(cut, len(ind))
                out += [(ind + "   " + x[cut:]) if x.strip() else "" for x in body] + [""]
                i = j + 1
                continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def _orphan_literal_marks(doc):
    """A "::" with no indented block after it ("examples::" then a doctest at
    the same indent) introduces nothing: it reads ":" (as docutils shows it),
    and the lines after it stay what they are."""
    lines = doc.split("\n")
    lit = None  # inside a literal block (a "::" whose block came): leave it
    for i, l in enumerate(lines):
        s = l.rstrip()
        if lit is not None:
            if not l.strip() or _indent(l) > lit:
                continue
            lit = None
        if not s.endswith("::") or s.lstrip().startswith(".."):
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and _indent(lines[j]) > _indent(l):
            lit = _indent(l)
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines) or _indent(lines[j]) <= _indent(l):
            lines[i] = s[:-1] if s.strip() != "::" else ""
    return "\n".join(lines)


def _doctest_breaks(doc):
    """A doctest right under a line of text ("Example (for ...):\n>>> x")
    is a doctest, not the paragraph's last line: a blank line goes between
    (outside literal blocks)."""
    lines = doc.split("\n")
    out = []
    lit = None
    for l in lines:
        s = l.lstrip()
        if lit is not None and l.strip() and _indent(l) <= lit:
            lit = None
        if (s.startswith(">>>") and out and out[-1].strip() and lit is None
                and not out[-1].lstrip().startswith((">>>", "..."))):
            # (not inside a doctest: its output runs to a blank line)
            k = len(out) - 1
            in_test = False
            while k >= 0 and out[k].strip():
                if out[k].lstrip().startswith(">>>"):
                    in_test = True
                    break
                k -= 1
            if not in_test:
                out.append("")
        # a "::" paragraph's block right under it: the blank line it needs
        if (out and out[-1].rstrip().endswith("::") and not out[-1].lstrip().startswith("..")
                and l.strip() and _indent(l) > _indent(out[-1])):
            out.append("")
        if s.endswith("::") and not s.startswith(".."):
            lit = _indent(l)
        out.append(l)
    return "\n".join(out)


_ITEM = re.compile(r"^(\s*)([-*+\u2022]|\d+[.)]|#\.)(\s+)\S")


_KV = re.compile(r"^(\s*)([A-Za-z_][\w.]*(?: or [A-Za-z_][\w.]*)*): (\S.*)$")


def _kv_tables(lines):
    """A run of three or more "name: text" lines (matplotlib's "Properties:"
    list of an artist's settable properties) -> a two-column table; read as
    prose, the lines ran together into one paragraph."""
    out = []
    i = 0
    lit = None
    while i < len(lines):
        l = lines[i]
        if lit is not None:
            if l.strip() and _indent(l) <= lit:
                lit = None
            else:
                out.append(l)
                i += 1
                continue
        if l.rstrip().endswith("::") or re.match(r"^\s*\.\. [\w-]+::", l) or l.lstrip().startswith(">>>"):
            lit = _indent(l)
            out.append(l)
            i += 1
            continue
        m = _KV.match(l)
        j = i
        if m:
            while j < len(lines) and _KV.match(lines[j]) and _indent(lines[j]) == len(m.group(1)):
                j += 1
        if m and j - i >= 3 and (i == 0 or not lines[i - 1].strip() or lines[i - 1].rstrip().endswith(":")):
            pad = m.group(1)
            if out and out[-1].strip():
                out.append("")
            out += [pad + ".. list-table::", pad + "   :header-rows: 1", "", pad + "   * - Name", pad + "     - Value"]
            for k in range(i, j):
                mm = _KV.match(lines[k])
                out += [pad + "   * - ``%s``" % mm.group(2), pad + "     - " + mm.group(3)]
            out.append("")
            i = j
            if i < len(lines) and lines[i].strip():
                out.append("")
            continue
        out.append(l)
        i += 1
    return out


def _lazy_items(lines):
    """A "* item" whose wrapped lines start at the bullet's own column
    (distro's "* Key: Value as derived ...\ntranslated to lower case") ends
    the list in reST and shows "\\* Key"; its lines are indented under the
    item's text."""
    out = []
    col = None
    for l in lines:
        m = re.match(r"^(\s*)\* (?=\S)", l)
        if m:
            col = (len(m.group(1)), len(m.group(0)))
            out.append(l)
            continue
        if col and l.strip() and _indent(l) == col[0] and not re.match(r"^\s*([-*+] |\.\. |:\w|>>>|\d+[.)] )", l):
            out.append(" " * col[1] + l.strip())
            continue
        if col and (not l.strip() or _indent(l) < col[0]):
            col = None  # (a blank line or a line left of the bullet ends the item)
        out.append(l)
    return out


def _hanging_items(lines):
    """A list item whose wrapped lines hang deeper than its text ("- Name --
    text\n      more text") would be read as a definition list inside the
    item; its continuation lines are put at the item's text column."""
    out = []
    col = None
    base = None
    lit = None  # the indent of a "::" paragraph: its literal block is left alone
    for l in lines:
        if lit is not None:
            if not l.strip() or _indent(l) > lit:
                out.append(l)
                continue
            lit = None
        if l.rstrip().endswith("::") or re.match(r"^\s*\.\. [\w:-]+::", l) or l.lstrip().startswith(">>>"):
            lit = _indent(l) if not l.lstrip().startswith(">>>") else _indent(l) - 1
            col = None
            out.append(l)
            continue
        m = _ITEM.match(l)
        if m:
            base = len(m.group(1))
            col = base + len(m.group(2)) + len(m.group(3))
            out.append(l)
            continue
        if col is not None and l.strip() and _indent(l) > col:
            out.append(" " * col + l.strip())
            continue
        if not l.strip() or (col is not None and _indent(l) <= base):
            col = None if not l.strip() else col
        if l.strip() and col is not None and _indent(l) < col:
            col = None
        out.append(l)
    return out


# one entry per line: "name - text", "name -- text", "NAME:   text" (aligned)
_ENTRY_LINE = re.compile(r"^\s*[\w.()\[\]*,/<>]+(?:\s+(?:--?|\u2013)\s+\S|:\s{2,}\S)"
                         r"|^\s*\S.*\s(?:->|-->|=>|\u2192)\s+\S")


def keep_entry_lines(lines):
    """A paragraph (or an indented block) of line-oriented entries keeps
    one entry per line: as reST its lines would be joined into one ("eof_index
    - index of EOF, or -1 timeout_index - ..."), so it becomes a text block.
    Never inside a literal block (after "::" or a directive)."""
    out, i, n = [], 0, len(lines)
    literal_at = None  # indent of the block a "::" / directive opened
    while i < n:
        l = lines[i]
        if not l.strip():
            out.append(l)
            i += 1
            continue
        ind = _indent(l)
        if literal_at is not None:
            if ind > literal_at:
                out.append(l)
                i += 1
                continue
            literal_at = None
        # the paragraph starting here
        j = i
        while j < n and lines[j].strip():
            j += 1
        para = lines[i:j]
        if para[-1].rstrip().endswith("::") or re.match(r"^\s*\.\. [\w:-]+::", para[0]):
            literal_at = _indent(para[0]) if not para[-1].rstrip().endswith("::") or len(para) == 1 \
                else _indent(para[-1])
            out += para
            i = j
            continue
        # ("Optional arguments:" over its entries: a lead-in, kept as text)
        lead = []
        if len(para) > 2 and para[0].rstrip().endswith(":") and not _ENTRY_LINE.match(para[0]) \
                and _indent(para[0]) == _indent(para[1]):
            lead, para = [para[0], ""], para[1:]
        hits = sum(1 for x in para if _ENTRY_LINE.match(x))
        # (an entry's wrapped lines, deeper than the entries, belong to it)
        top = min(_indent(x) for x in para)
        heads = [x for x in para if _indent(x) == top]
        listed = any(x.lstrip().startswith((">>>", ":", "..", "* ", "- ", "+ ")) for x in para)
        if not listed and ((hits >= 2 and hits * 2 >= len(heads)) or _drawing(para)):
            base = min(_indent(x) for x in para)
            prev = next((_indent(x) for x in reversed(out) if x.strip()), base)
            at = min(prev, base)
            out += lead + [" " * at + ".. code-block:: text", ""] + [" " * (at + 3) + x[base:] for x in para]
        else:
            out += (lead[:1] if lead else []) + para
        i = j
    return out


# ── system half: the page ────────────────────────────────────────────────

class Page:
    def __init__(self, data, dist, version, known, fmtmods):
        self.d = data
        self.mod = data["module"]
        self.dist = dist
        self.version = version
        self.known = known            # importable module names (for links)
        self.raw = {}                 # placeholder -> markdown kept as written
        self.kinds = {}               # full id -> py:kind
        self.roles = {}               # role target text -> link
        self.lines = []
        self.fmtmods = fmtmods
        self.shifts = []              # (line, added lines) where raw text went in
        self.tokens = {}              # inline token -> Markdown link
        self.tops = {m.split(".")[0] for m in known} | {self.mod.split(".")[0]}

    def w(self, s=""):
        self.lines.append(s)

    def body(self, doc, ind):
        pad = " " * ind
        if not doc:
            return
        if is_markdown(doc):
            k = "PYDOCRAW%04dX" % len(self.raw)
            self.raw[k] = doc
            self.w(pad + k)
            self.w()
            return
        txt = prepare_doc(self.public(doc))
        self.collect_roles(txt)
        for l in txt.split("\n"):
            self.w((pad + l) if l.strip() else "")
        self.w()

    _ROLE = re.compile(r":(?:py:)?(func|meth|class|mod|exc|data|attr|obj|const|any|ref)?:`([^`]+)`")

    def collect_roles(self, txt):
        for m in self._ROLE.finditer(txt):
            t = m.group(2)
            tm = re.match(r"^(.*?)\s*<([^>]+)>$", t)
            target = (tm.group(2) if tm else t).lstrip("~!.")
            url = self.resolve(target)
            if url:
                self.roles[target] = url

    def resolve(self, name):
        """A dotted name -> pydoc://module#id when it lives in another module
        this interpreter has (never this page: the converter links those)."""
        name = name.strip().rstrip("()")
        if not re.match(r"^[A-Za-z_][\w.]*$", name):
            return None
        parts = name.split(".")
        for k in range(len(parts), 0, -1):
            m = ".".join(parts[:k])
            if m in self.known:
                if m == self.mod and k < len(parts):
                    return None
                if k == len(parts):
                    return "pydoc://" + m
                return "pydoc://%s#%s" % (m, name)
        if len(parts) == 1 and name in _BUILTIN_NAMES:
            return "pydoc://builtins#builtins." + name
        return None

    def link(self, text, url):
        """A code-span link written by this page (bases, inherited names,
        submodules): a token the RST reader leaves alone, replaced in the
        Markdown (no reST escaping of names like __dir__)."""
        text = text.replace("`", "")
        if not url or not re.match(r"^(pydoc://[\w.]+|)(#[\w.]+)?$", url):
            return "``%s``" % text
        if url.startswith("pydoc://%s#" % self.mod):
            url = url[len("pydoc://" + self.mod):]
        k = "PYDOCLNK%05dX" % len(self.tokens)
        self.tokens[k] = "[`%s`](%s)" % (text, url)
        return k

    def class_ref(self, module, qualname):
        module = module or ""
        if module == self.d.get("name"):
            module = self.mod  # os.path's posixpath, lief.ELF's lief._lief.ELF
        elif any(c.startswith("_") for c in module.split(".")[1:]):
            # a private implementation module: the public module re-exporting it
            pub = ".".join(c for c in module.split(".") if not c.startswith("_"))
            if pub == self.mod or pub in self.known:
                module = pub
        full = (module + "." + qualname) if module else qualname
        if "<" in qualname:
            url = None
        elif module == "builtins":
            url = "pydoc://builtins#builtins." + qualname
        elif module == self.mod:
            url = "#" + full
        elif module in self.known:
            url = "pydoc://%s#%s" % (module, full)
        else:
            url = None
        shown = qualname if module in (self.mod, "builtins") else full
        return self.link(shown, url) if url else "``%s``" % shown

    def public(self, text):
        """lief._lief.ELF.Section -> lief.ELF.Section: a binding's private
        implementation module, written as the public module it is used by."""
        if not text or "._" not in text:
            return text
        return self._PRIV.sub(lambda m: m.group(1) + "." if m.group(1) in self.tops else m.group(0), text)

    _PRIV = re.compile(r"\b([A-Za-z]\w*)\._[A-Za-z]\w*\.(?=[A-Za-z])")

    def directive(self, kind, sig, ind, opts=()):
        pad = " " * ind
        # one heading per signature (overloads: one per line, aligned)
        sigs = [self.public(" ".join(x.split())).rstrip("\\") for x in (sig or "").split("\n")]
        opts = [self.public(o) for o in opts]
        head = ".. py:%s:: " % kind
        self.w(pad + head + sigs[0])
        for x in sigs[1:]:
            self.w(pad + " " * len(head) + x)
        for o in opts:
            self.w(pad + "   " + o)
        self.w()

    def member(self, rec, prefix, ind, clsfull):
        kind = rec.get("kind")
        name = rec["name"]
        full = clsfull + "." + name
        if kind == "class" or kind == "exception":
            return self.klass(rec, ind, clsfull)
        opts = []
        if kind in ("method", "classmethod", "staticmethod"):
            if rec.get("abstract"):
                opts.append(":abstractmethod:")
            if rec.get("is_async"):
                opts.append(":async:")
            if rec.get("overloads"):
                # one heading per overload, each followed by its own text
                self.kinds[full] = "py:" + kind
                for k, (osig, odoc) in enumerate(rec["overloads"]):
                    self.directive(kind, name + osig, ind, opts)
                    if k == 0 and rec.get("doc"):
                        odoc = rec["doc"] + ("\n\n" + odoc if odoc else "")
                    self.body(odoc or "", ind + 3)
                return
            self.directive(kind, _named(name, rec.get("sig") or "(...)"), ind, opts)
            self.kinds[full] = "py:" + kind
        elif kind == "property":
            if rec.get("type"):
                opts.append(":type: " + rec["type"])
            if rec.get("abstract"):
                opts.append(":abstractmethod:")
            self.directive("property", name, ind, opts)
            self.kinds[full] = "py:property"
        else:
            v = rec.get("value")
            if v is not None:
                opts.append(":value: " + v)
            self.directive("attribute", name, ind, opts)
            self.kinds[full] = "py:attribute"
        self.body(rec.get("doc") or "", ind + 3)

    def klass(self, rec, ind, outer=None):
        name = rec["name"]
        full = (outer + "." + name) if outer else (self.mod + "." + name)
        kind = rec.get("kind") or "class"
        opts = []
        if not outer:
            opts.append(":module: " + self.mod)
        sig = rec.get("sig") or ""
        self.directive("exception" if kind == "exception" else "class", _named(name, sig), ind, opts)
        self.kinds[full] = "py:" + kind
        pad = " " * (ind + 3)
        if rec.get("origin"):
            o = rec["origin"]
            self.w(pad + "*Defined in* " + self.class_ref(_mod_of(o, self.known), _qual_of(o, self.known)))
            self.w()
        if rec.get("bases"):
            self.w(pad + "Bases: " + ", ".join(self.class_ref(b["module"], b["qualname"]) for b in rec["bases"]))
            self.w()
        if rec.get("error"):
            self.w(pad + "*(could not be inspected: %s)*" % rec["error"].replace("*", "\\*"))
            self.w()
        self.body(rec.get("doc") or "", ind + 3)
        for m in rec.get("members") or []:
            self.member(m, name, ind + 3, full)
        for inh in rec.get("inherited") or []:
            bref = self.class_ref(inh["module"], inh["qualname"])
            names = []
            for nm in inh["names"]:
                bfull = (inh["module"] + "." + inh["qualname"] + "." + nm) if inh["module"] else nm
                if inh["module"] in (self.mod, self.d.get("name")):
                    names.append(self.link(nm, "#" + self.mod + "." + inh["qualname"] + "." + nm))
                elif inh["module"] == "builtins":
                    names.append(self.link(nm, "pydoc://builtins#builtins.%s.%s" % (inh["qualname"], nm)))
                elif inh["module"] in self.known:
                    names.append(self.link(nm, "pydoc://%s#%s" % (inh["module"], bfull)))
                else:
                    names.append("``%s``" % nm)
            self.w(pad + "*Inherited from* %s: %s" % (bref, ", ".join(names)))
            self.w()

    def build(self):
        d = self.d
        mod = self.mod
        title = "``%s``" % mod
        self.w(title)
        self.w("=" * (len(title) + 2))
        self.w()
        self.w(".. py:module:: " + mod)
        self.w()
        self.kinds[mod] = "py:module"
        where = d.get("file") or "(built in)"
        self.w("*%s* · ``%s``" % (("%s %s" % (self.dist, self.version)) if self.dist else "Python",
                                  where.replace("`", "")))
        self.w()
        if d.get("error"):
            self.w(".. warning::")
            self.w()
            self.w("   This module could not be imported: ``%s``" % d["error"].replace("`", "'")[:400])
            self.w()
        if d.get("doc"):
            # inside an (unshown) object description, so its field lists
            # are grouped like a member's (**Variables:**, **Parameters:**)
            self.directive("data", "__doc__", 0, [":module: " + mod, ":no-typesetting:"])
            self.body(d["doc"], 3)
        if d.get("submodules"):
            self.w("Submodules")
            self.w("----------")
            self.w()
            for s in d["submodules"]:
                self.w("- " + self.link(s, "pydoc://" + s))
            self.w()
        cls = [c for c in d.get("classes") or [] if c.get("kind") != "exception"]
        exc = [c for c in d.get("classes") or [] if c.get("kind") == "exception"]
        for title, items in (("Classes", cls), ("Exceptions", exc)):
            if items:
                self.w(title)
                self.w("-" * len(title))
                self.w()
                for c in items:
                    self.klass(c, 0)
        if d.get("functions"):
            self.w("Functions")
            self.w("---------")
            self.w()
            for f in d["functions"]:
                opts = [":module: " + mod]
                if f.get("is_async"):
                    opts.append(":async:")
                self.kinds[mod + "." + f["name"]] = "py:function"
                if f.get("overloads"):
                    for k, (osig, odoc) in enumerate(f["overloads"]):
                        self.directive("function", f["name"] + osig, 0, opts)
                        if k == 0 and f.get("doc"):
                            odoc = f["doc"] + ("\n\n" + odoc if odoc else "")
                        self.body(odoc or "", 3)
                    continue
                self.directive("function", _named(f["name"], f.get("sig") or "(...)"), 0, opts)
                if f.get("origin"):
                    self.w("   *Defined in* " + self.class_ref(_mod_of(f["origin"], self.known), _qual_of(f["origin"], self.known)))
                    self.w()
                self.body(f.get("doc") or "", 3)
        if d.get("reexports"):
            self.w("Imported names")
            self.w("--------------")
            self.w()
            self.w("Documented in the module that defines them:")
            self.w()
            for r in d["reexports"]:
                o = r["origin"]
                val = (" = ``%s``" % r["value"].replace("`", "'")) if r.get("value") else ""
                self.w("- ``%s`` (%s)%s: %s" % (r["name"], r["kind"], val,
                                              self.class_ref(_mod_of(o, self.known), _qual_of(o, self.known))))
            self.w()
        if d.get("data"):
            self.w("Data")
            self.w("----")
            self.w()
            for v in d["data"]:
                opts = [":module: " + mod]
                if v.get("type"):
                    opts.append(":type: " + " ".join(v["type"].split()))
                if v.get("value") is not None:
                    opts.append(":value: " + v["value"])
                self.directive("data", v["name"], 0, opts)
                self.kinds[mod + "." + v["name"]] = "py:data"
                self.body(v.get("doc") or "", 3)
        return "\n".join(self.lines) + "\n"


def _named(name, sig):
    return "\n".join(name + x for x in (sig or "").split("\n"))


def _mod_of(dotted, known):
    parts = dotted.split(".")
    for k in range(len(parts) - 1, 0, -1):
        m = ".".join(parts[:k])
        if m in known:
            return m
    return ".".join(parts[:-1])


def _qual_of(dotted, known):
    m = _mod_of(dotted, known)
    return dotted[len(m) + 1:]


_BUILTIN_NAMES = set(n for n in dir(__builtins__) if not n.startswith("_")) if not isinstance(__builtins__, dict) \
    else set(n for n in __builtins__ if not n.startswith("_"))

_FENCE = re.compile(r"^(\s*(?:>\s*)*)(`{3,}|~{3,})\s*(\S*)\s*$")
_CODESPAN = re.compile(r"(?<![\[`\\])`(~?[A-Za-z_][\w.]*(?:\(\))?)`(?![`\]])")


_ANYSPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")


def _tidy_escapes(l):
    """Escapes the Markdown writer kept in prose that show as backslashes:
    a placeholder ("\\<instance\\>") is code, a bracketed word ("\\[data\\]")
    plain brackets (no reference definitions on a page), a reference-style
    "[1]: url" line code, and a stray escaped backtick (an upstream typo's
    unbalanced mark) is dropped."""
    def prose(t):
        t = re.sub(r"\\<([^<>\n`]{1,60}?)\\>", lambda m: "`<%s>`" % re.sub(r"\\(.)", r"\1", m.group(1)), t)
        t = re.sub(r"^(\s*)\\\[([^\[\]\n]{1,40})\\\]:", r"\1`[\2]`:", t)
        t = re.sub(r"\\\[([^\[\]\n]*?)\\\](?![(\[:])", r"[\1]", t)
        # a "<" that cannot open a tag; one quoted character ("\\_") as code
        t = re.sub(r"\\<(?![A-Za-z/!?])", "<", t)
        t = re.sub(r"([\"'])\\([^\w\s]|_)\1", lambda m: "`%s%s%s`" % (m.group(1), m.group(2), m.group(1)), t)
        # an address as written ("...#object.\_\_hash\_\_")
        t = re.sub(r"(?<![(<])https?://[^\s<>()]+", lambda m: re.sub(r"\\([_*~$\\])", r"\1", m.group(0)), t)
        return t
    # escaped backticks: a pair is the author's code span; an odd one out
    # (the stray mark of an unbalanced pair) is dropped
    n = l.count("\\`")
    if n % 2:
        k = l.rfind("\\`")
        l = l[:k] + l[k + 2:]
    if n > 1:
        l = l.replace("\\`", "`")
    # a line of stars only (a banner's rule): a rule
    if re.match(r"^\s*(\\\*){3,}\s*$", l):
        return "---"
    # "\$" with no math on the line (an address's "$1208")
    if l.count("$") == l.count("\\$"):
        l = l.replace("\\$", "$")
    out, pos = [], 0
    for m in _ANYSPAN.finditer(l):
        out.append(prose(l[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(prose(l[pos:]))
    return "".join(out)


def postprocess(md, page):
    """pycon fences for doctests, raw (markdown) docstrings put back, and
    names of other modules linked."""
    lines = md.split("\n")
    out = []
    i = 0
    fence = None
    while i < len(lines):
        l = lines[i]
        m = _FENCE.match(l)
        if fence is None and m:
            fence = m.group(2)
            lang = m.group(3)
            # first code line
            j = i + 1
            while j < len(lines) and not lines[j][len(m.group(1)):].strip():
                j += 1
            first = lines[j][len(m.group(1)):].lstrip() if j < len(lines) else ""
            if first.startswith(">>>") and lang in ("python", "py", "", "pycon", "default"):
                l = "%s%s pycon" % (m.group(1), fence)
            out.append(l)
            i += 1
            continue
        if fence is not None:
            if m and m.group(2).startswith(fence[0]) and len(m.group(2)) >= len(fence) and not m.group(3):
                fence = None
            out.append(l)
            i += 1
            continue
        s = l.strip()
        if s in page.raw:
            pad = l[:len(l) - len(l.lstrip())]
            add = [(pad + x) if x else "" for x in page.raw[s].split("\n")]
            page.shifts.append((i + 1, len(add) - 1))
            out += add
            i += 1
            continue
        if "\\" in l and not l.lstrip().startswith("#"):
            l = _tidy_escapes(l)
        if "PYDOCLNK" in l:
            l = re.sub(r"PYDOCLNK\d{5}X", lambda mm: page.tokens.get(mm.group(0), mm.group(0)), l)
        if "`" in l and not l.lstrip().startswith("#"):
            def sub(mm):
                t = mm.group(1)
                bare = t.lstrip("~").rstrip("()")
                url = page.roles.get(bare)
                if not url and "." in bare:
                    url = page.roles.get(bare) or (page.resolve(bare) if bare.split(".")[0] in page.known else None)
                if url:
                    return "[`%s`](%s)" % (t.lstrip("~"), url)
                return mm.group(0)
            l = _link_spans(l, sub)
        out.append(l)
        i += 1
    return "\n".join(out)


def _link_spans(line, sub):
    # not inside an existing link's text: [`x`](...) is skipped by the
    # lookbehind on "[", and a span inside link text by the bracket depth
    res, depth, k = [], 0, 0
    while k < len(line):
        c = line[k]
        if c == "`":
            m = _CODESPAN.match(line, k) if (k == 0 or line[k - 1] not in "[`\\") else None
            if m and depth == 0 and (m.end() >= len(line) or line[m.end()] not in "]`"):
                res.append(sub(m))
                k = m.end()
                continue
            # skip a whole code span
            e = line.find("`", k + 1)
            if e < 0:
                res.append(line[k:])
                break
            res.append(line[k:e + 1])
            k = e + 1
            continue
        if c == "[":
            depth += 1
        elif c == "]":
            depth = max(0, depth - 1)
        res.append(c)
        k += 1
    return "".join(res)


# ── system half: commands ────────────────────────────────────────────────

def _lock(path):
    import fcntl
    fh = open(path, "a")
    fcntl.flock(fh, fcntl.LOCK_EX)
    return fh


def run_introspect(python, module, timeout=180, tops=()):
    data = _run_introspect(python, module, timeout, tops)
    # (a source read while another process rewrites its cache can fail
    # once with a SyntaxError that the module does not have: try again)
    if not data.get("ok") and re.match(r"(SyntaxError|IndentationError|TabError|EOFError)", data.get("error") or ""):
        data = _run_introspect(python, module, timeout, tops)
    return data


def _run_introspect(python, module, timeout=180, tops=()):
    import subprocess
    import tempfile
    tmpd = tempfile.mkdtemp(prefix="pydoc-")
    out = os.path.join(tmpd, "out.json")
    env = dict(os.environ)
    # (BROWSER: `import antigravity` opens a web browser)
    env.update({"BROWSER": "true", "PWNLIB_NOTERM": "1", "TERM": "dumb", "MPLBACKEND": "Agg", "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONWARNINGS": "ignore", "PAGER": "cat", "QT_QPA_PLATFORM": "offscreen"})
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    try:
        r = subprocess.run([python, os.path.abspath(__file__), "introspect", module, out, ",".join(sorted(tops))],
                           cwd=tmpd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=timeout, start_new_session=True)
        if os.path.exists(out):
            with open(out, encoding="utf-8") as fh:
                return json.load(fh)
        return {"module": module, "ok": False,
                "error": (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["exit %d" % r.returncode])[-1]}
    except subprocess.TimeoutExpired:
        return {"module": module, "ok": False, "error": "timed out importing it (%d s)" % timeout}
    finally:
        import shutil
        shutil.rmtree(tmpd, True)


def render_page(data, dist, version, known):
    sys.path.insert(0, HERE)
    import rst_convert
    import tempfile
    page = Page(data, dist, version, known, None)
    rst = page.build() + "\n..\n   (end of page)\n"
    tmpd = tempfile.mkdtemp(prefix="pydoc-rst-")
    try:
        src = os.path.join(tmpd, "page.rst")
        # the converter's project settings: Python code blocks (ruling 15)
        with open(os.path.join(tmpd, "conf.py"), "w", encoding="utf-8") as fh:
            fh.write("project = %r\nhighlight_language = 'python'\ndefault_role = 'obj'\n" % (dist or "Python"))
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(rst)
        if os.environ.get("PYDOC_KEEP_RST"):
            with open(os.environ["PYDOC_KEEP_RST"], "w", encoding="utf-8") as fh:
                fh.write(rst)
        try:
            md, anchors = rst_convert.convert(src)
        except Exception:
            # a docstring the RST reader cannot take: every docstring as a
            # literal block instead, so the page still shows (rare)
            page2 = Page(data, dist, version, known, None)
            page2.body = lambda doc, ind, p=page2: _literal_body(p, doc, ind)
            rst = page2.build()
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(rst)
            md, anchors = rst_convert.convert(src)
            page = page2
    finally:
        import shutil
        shutil.rmtree(tmpd, True)
    md = postprocess(md, page)
    if page.raw:
        # raw docstrings change the line count: anchors follow their text
        anchors = _reanchor(md, anchors, page)
    return md, anchors, page


def _literal_body(page, doc, ind):
    if not doc:
        return
    pad = " " * ind
    page.w(pad + "::")
    page.w()
    for l in doc.split("\n"):
        page.w((pad + "   " + l) if l.strip() else "")
    page.w()


def _reanchor(md, anchors, page):
    """Anchor lines after raw docstrings were spliced in (each placeholder
    line became n lines: every later line moves down by n - 1)."""
    out = []
    for aid, ln in anchors:
        add = sum(n for at, n in page.shifts if at < ln)
        out.append((aid, ln + add))
    return out


def symbols_of(anchors, kinds, rel):
    rows, seen = [], set()
    for aid, ln in anchors:
        k = kinds.get(aid)
        if not k:
            if aid.startswith("module-") and kinds.get(aid[7:]) == "py:module":
                aid, k = aid[7:], "py:module"
            else:
                continue
        if aid in seen:
            continue
        seen.add(aid)
        rows.append("%s\t%s\t%s\t%d" % (aid, k, rel, ln))
    return rows


def rebuild_symbols(d):
    import glob
    rows = []
    for f in sorted(glob.glob(os.path.join(d, "*.sym"))):
        base = os.path.basename(f)[:-4]
        if not os.path.exists(os.path.join(d, base + ".txt")):
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                for l in fh:
                    if l.startswith("#"):
                        continue
                    if l.strip():
                        rows.append(l if l.endswith("\n") else l + "\n")
        except OSError:
            pass
    tmp = os.path.join(d, ".symbols.tsv.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.writelines(rows)
    os.replace(tmp, os.path.join(d, "symbols.tsv"))
    return len(rows)


def known_modules(index):
    known = set(m[0] for m in index.get("stdlib") or [])
    for d in index.get("dists") or []:
        known.update(m[0] for m in d.get("modules") or [])
    known.add("builtins")
    return known


def stdlib_dist(index):
    py = index["python"]
    return {"name": "Python", "version": py["version"], "locid": py.get("stdid") or py_id(py.get("stdlib") or ""),
            "stdlib": True, "modules": index.get("stdlib") or [], "location": py.get("stdlib")}


def find_dist(index, module):
    """The distribution record owning `module` (the stdlib's pseudo record
    for a stdlib module); mirrored by M._pydoc_dist_of in pydoc.lua."""
    best = None
    for d in index.get("dists") or []:
        for m in d.get("modules") or []:
            if m[0] == module:
                return d
    top = module.split(".")[0]
    std = {m[0] for m in index.get("stdlib") or []}
    if module in std or top in std:
        return stdlib_dist(index)
    for d in index.get("dists") or []:
        for m in d.get("modules") or []:
            if module.startswith(m[0] + ".") and (best is None or len(m[0]) > best[1]):
                best = (d, len(m[0]))
    if best:
        return best[0]
    return stdlib_dist(index)


def load_index(python, cache=None):
    """The target interpreter's index, from `cache` (a JSON file) when it
    is newer than every site directory, else run anew."""
    import subprocess
    if cache and os.path.exists(cache):
        try:
            with open(cache, encoding="utf-8") as fh:
                idx = json.load(fh)
            return idx
        except Exception:
            pass
    r = subprocess.run([python, os.path.abspath(__file__), "index"], capture_output=True, cwd="/",
                       stdin=subprocess.DEVNULL, timeout=180)
    idx = json.loads(r.stdout.decode("utf-8"))
    if cache:
        tmp = cache + ".tmp%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(idx, fh)
        os.replace(tmp, cache)
    return idx


_BATCH = False


def write_page(outdir, key, title, md, anchors, page, meta, also_stdout=False):
    import hashlib
    sha = hashlib.sha256(key.encode("utf-8")).hexdigest()
    os.makedirs(outdir, exist_ok=True)
    cf = os.path.join(outdir, sha + ".txt")
    tmp = cf + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(md if md.endswith("\n") else md + "\n")
    with open(cf[:-4] + ".anc", "w", encoding="utf-8") as fh:
        for i, n in anchors:
            fh.write("%s\t%d\n" % (i, n))
    syms = symbols_of(anchors, page.kinds, sha + ".txt")
    with open(cf[:-4] + ".sym", "w", encoding="utf-8") as fh:
        fh.write("#\t" + "\t".join(str(x) for x in meta) + "\n")
        fh.write("\n".join(syms) + ("\n" if syms else ""))
    os.replace(tmp, cf)
    lk = _lock(os.path.join(outdir, ".pydoc.lock"))
    try:
        reg = os.path.join(outdir, "rendered.tsv")
        row = "\t".join(x.replace("\t", " ").replace("\n", " ")
                        for x in (sha, "markdown", title, key, "pydoc")) + "\n"
        have = False
        if os.path.exists(reg):
            with open(reg, encoding="utf-8", errors="replace") as fh:
                for l in fh:
                    if l == row:
                        have = True
        if not have:
            with open(reg, "a", encoding="utf-8") as fh:
                fh.write(row)
        if not _BATCH:
            rebuild_symbols(outdir)  # (render-all: once, at the end)
    finally:
        lk.close()
    if also_stdout:
        sys.stdout.write(md if md.endswith("\n") else md + "\n")
    return cf, len(syms)


def names_build(outdir, pairs):
    """The name index of every inventoried module of every interpreter
    (`pairs`: (python, index file, names-scan file)), one row per page key
    (the stdlib shared by a venv and its base is listed once):
      <outdir>/pydoc-names/modules.tsv  n, module, key, title, sha, python
      <outdir>/pydoc-names/symbols.tsv  name, kind, ../<sha>.txt, 0[, anchor]
      <outdir>/pydoc-names/list.tsv     the :DocsSymbol pydoc rows (kind z:
                                        opening one renders its page and
                                        lands on the name)."""
    import hashlib
    nd = os.path.join(outdir, "pydoc-names")
    os.makedirs(nd, exist_ok=True)
    mods, modix, syms = [], {}, []
    inventory = set()  # (every installed place the interpreters list)
    for python, idxf, raw in pairs:
        with open(idxf, encoding="utf-8") as fh:
            idx = json.load(fh)
        try:
            fh = open(raw, encoding="utf-8")
        except OSError:
            continue
        cache = {}
        exact = {}
        for d in idx.get("dists") or []:
            for m in d.get("modules") or []:
                exact.setdefault(m[0], d)
        std = {m[0] for m in idx.get("stdlib") or []}
        sd = stdlib_dist(idx)
        inventory.add(sd["locid"])
        for d in idx.get("dists") or []:
            inventory.add(d.get("locid") or py_id(d.get("location") or ""))

        def owner(mod):
            if mod in exact:
                return exact[mod]
            if mod in std or mod.split(".")[0] in std:
                return sd
            p = mod
            while "." in p:
                p = p.rsplit(".", 1)[0]
                if p in exact:
                    return exact[p]
            return sd
        defs, aliases, pub, modrows, listed_alias = {}, [], {}, [], set()
        with fh:
            for ln in fh:
                p = ln.rstrip("\n").split("\t")
                if len(p) == 3 and p[2] == "py:module":
                    modrows.append(p[0])  # (a module is a row of its own, whatever shares its name)
                elif len(p) == 3:
                    defs.setdefault(p[1], (p[0], p[2]))
                    if p[1].rpartition(".")[0] == p[0]:
                        pub.setdefault(p[0], []).append(p[1].rpartition(".")[2])
                elif len(p) == 4:
                    aliases.append((p[0], p[1], p[3]))
                    if p[2] == "py:alias!":
                        listed_alias.add(p[1])
        # re-exports: pexpect.spawn -> pexpect.pty_spawn.spawn, and the
        # names of `from .x_const import *` (unicorn.UC_ARCH_X86)
        alias_of = {}

        def same_dist(a, b):
            return owner(a) is owner(b)
        stars = []
        for mod, shown, target in aliases:
            tm = target[:-2] if target.endswith(".*") else target.rpartition(".")[0]
            if not same_dist(mod, tm):
                if shown in listed_alias:
                    alias_of.setdefault(shown, [])  # (its page: the importing module's)
                continue
            if target.endswith(".*"):
                stars.append((mod, tm))
            else:
                alias_of.setdefault(shown, [])
                if target not in alias_of[shown]:
                    alias_of[shown].append(target)
        # star imports, through chains (pwn: * of pwn.toplevel: * of pwnlib ...)
        by_mod = {}
        for shown in alias_of:
            by_mod.setdefault(shown.rpartition(".")[0], set()).add(shown.rpartition(".")[2])
        for _round in range(4):
            grew = False
            for mod, tm in stars:
                for nm in list(pub.get(tm, [])) + list(by_mod.get(tm, ())):
                    full = mod + "." + nm
                    if full not in alias_of and full not in defs and not nm.startswith("_"):
                        alias_of[full] = [tm + "." + nm]
                        by_mod.setdefault(mod, set()).add(nm)
                        grew = True
            if not grew:
                break

        def resolve(full, depth=0):
            if full in defs:
                return full
            if depth >= 8:
                return None
            for t in alias_of.get(full) or ():
                r = resolve(t, depth + 1)
                if r:
                    return r
            return None
        rows = [(m, m, "py:module", m) for m in modrows] + [(defs[n][0], n, defs[n][1], n) for n in defs]
        for shown in alias_of:
            if shown in defs:
                continue
            a = resolve(shown)
            if a:
                rows.append((defs[a][0], shown, defs[a][1], a))
            else:
                # (defined where the index does not reach, a private name of a
                # private module: the importing module's page, which lists it)
                rows.append((shown.rpartition(".")[0], shown, "py:data", shown))
        for mod, name, kind, anchor in rows:
                if mod not in cache:
                    d = owner(mod)
                    key = page_key(mod, d["name"], d["version"], d.get("locid") or py_id(d.get("location") or ""))
                    if key in modix:
                        cache[mod] = None  # (listed by another interpreter already)
                    else:
                        modix[key] = len(mods)
                        mods.append((mod, key, page_title(mod, d, idx), hashlib.sha256(key.encode("utf-8")).hexdigest(),
                                     idx["python"]["exe"]))
                        cache[mod] = modix[key]
                n = cache[mod]
                if n is not None:
                    syms.append((name, kind, n, anchor))
    def wr(name, lines):
        tmp = os.path.join(nd, "." + name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.writelines(lines)
        os.replace(tmp, os.path.join(nd, name))
    wr("modules.tsv", ["%d\t%s\t%s\t%s\t%s\t%s\n" % ((i,) + m) for i, m in enumerate(mods)])
    # (modules themselves are rows of the module index, .flyidx/pydoc)
    # (the row names its page as every symbols.tsv does, by its path beside
    # the index: "../<sha>.txt", the page made when it is first opened; a
    # re-export's own place is a fifth column)
    wr("symbols.tsv", ["%s\t%s\t../%s.txt\t0%s\n" % (nm, k, mods[n][3], "" if a == nm else "\t" + a)
                       for nm, k, n, a in syms if k != "py:module" or a != nm])
    syms.sort(key=lambda r: (len(r[0]), r[0].lower(), r[0]))
    wr("list.tsv", [_list_row(name, kind, mods[n][0], "pydoc:@%d#%s" % (n, a)) for name, kind, n, a in syms])
    if inventory:
        _prune_foreign(outdir, inventory)
    return len(mods), len(syms)


def _prune_foreign(outdir, inventory):
    """Pages of an installation no interpreter of the inventory has (a test
    venv, an environment since removed): deleted with their registry rows,
    so :DocsFile and the search never show a page nothing can render."""
    reg = os.path.join(outdir, "rendered.tsv")
    try:
        with open(reg, encoding="utf-8", errors="surrogateescape") as fh:
            rows = fh.readlines()
    except OSError:
        return 0
    n = 0
    for r in rows:
        p = r.rstrip("\n").split("\t")
        if len(p) < 5 or p[4] != "pydoc":
            continue
        m = re.match(r"^pydoc:[^@]+@[^@]+@(\w+)@", p[3])
        if m and m.group(1) not in inventory:
            for ext in (".txt", ".anc", ".sym"):
                try:
                    os.remove(os.path.join(outdir, p[0] + ext))
                except OSError:
                    pass
            n += 1
    if n:
        lk = _lock(os.path.join(outdir, ".pydoc.lock"))
        try:
            rebuild_symbols(outdir)
            _prune_registry(outdir)
        finally:
            lk.close()
    return n


def _list_row(name, kind, title, key, path="", lnum=0):
    """A :DocsSymbol row (search.lua's file_row form, with the name and its
    shown kind/place first): kind z opens through the fly opener."""
    clean = lambda x: x.replace("\t", " ").replace("\n", " ")
    if path:
        return "\t".join([clean(name), "  (%s)  [pydoc] %s" % (kind, clean(title)), "r", path, str(lnum), "1",
                          "pydoc", clean(title), clean(name), "1", "l", "", "", "", "markdown", ""]) + "\n"
    # (kept short: half a million rows; `title` is the module here and
    # the key "pydoc:@<n>#<name>" names its row of modules.tsv)
    return "\t".join([clean(name), "  (%s)  [pydoc] %s" % (kind, clean(title)), "z", "", "1", "1", "pydoc",
                      "", clean(key), "1", "l", "", "", "", "", ""]) + "\n"


def _prune_registry(outdir):
    """Drop the registry rows (rendered.tsv) of pydoc pages no longer on disk:
    :DocsFile lists every row, and a row of a removed page (an older
    renderer's key, an uninstalled version) could not be opened."""
    reg = os.path.join(outdir, "rendered.tsv")
    try:
        with open(reg, encoding="utf-8", errors="surrogateescape") as fh:
            rows = fh.readlines()
    except OSError:
        return 0
    keep = []
    for r in rows:
        p = r.rstrip("\n").split("\t")
        if len(p) >= 5 and p[4] == "pydoc" and not os.path.exists(os.path.join(outdir, p[0] + ".txt")):
            continue
        keep.append(r)
    if len(keep) == len(rows):
        return 0
    tmp = reg + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as fh:
        fh.writelines(keep)
    os.replace(tmp, reg)
    return len(rows) - len(keep)


def _args(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="pydoc_browse.py")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("index")
    s = sub.add_parser("introspect")
    s.add_argument("module")
    s.add_argument("out")
    s.add_argument("tops", nargs="?", default="")
    for name in ("render", "render-all"):
        s = sub.add_parser(name)
        s.add_argument("--python", required=True)
        s.add_argument("--index", help="cached index JSON of that interpreter")
        s.add_argument("--outdir", required=True, help="the local page cache (.webcache/local)")
        s.add_argument("--stdout", action="store_true")
        s.add_argument("--jobs", type=int, default=4)
        s.add_argument("--stdlib", action="store_true", help="SAMPLE: include the stdlib")
        s.add_argument("target", help="module (render) or distribution (render-all)")
    s = sub.add_parser("prune")
    s.add_argument("--python", required=True)
    s.add_argument("--index")
    s.add_argument("--outdir", required=True)
    s = sub.add_parser("symbols")
    s.add_argument("dir")
    s = sub.add_parser("names-scan")
    s.add_argument("out")
    s.add_argument("--jobs", type=int, default=8)
    s = sub.add_parser("names-ext")
    s.add_argument("mods", nargs="*")
    s = sub.add_parser("names-build")
    s.add_argument("--outdir", required=True)
    s.add_argument("--pair", nargs=3, action="append", default=[], metavar=("PYTHON", "INDEX", "NAMES"))
    return ap.parse_args(argv)


def render_one(python, idx, module, outdir, stdout=False):
    pyid = idx["python"]["pyid"]
    d = find_dist(idx, module)
    dist, ver = d["name"], d["version"]
    tops = {m[0].split(".")[0] for m in d.get("modules") or []}
    data = run_introspect(python, module, tops=tops)
    if os.environ.get("PYDOC_KEEP_JSON"):
        # (the audit sweep: what the page was made from)
        with open(os.path.join(os.environ["PYDOC_KEEP_JSON"], module + ".json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    if not data.get("ok") and not data.get("classes"):
        data.setdefault("classes", [])
    md, anchors, page = render_page(data, dist, ver, known_modules(idx))
    key = page_key(module, dist, ver, d.get("locid") or py_id(d.get("location") or ""))
    title = page_title(module, d, idx)
    cf, n = write_page(outdir, key, title, md, anchors, page,
                       ("page", idx["python"]["exe"], pyid, dist, ver, module, d.get("meta") or d.get("location") or "",
                        PAGE_V),
                       stdout)
    return cf, n, data.get("ok"), data.get("error")


def _die_with_group():
    """A SIGTERM (the editor's VimLeavePre, or setpriv --pdeathsig when the
    editor that started this background job dies) ends its worker processes
    too: they share this job's own session (setsid), never the editor's."""
    import signal

    def term(_sig, _frm):
        try:
            if os.getpgid(0) == os.getpid():
                signal.signal(signal.SIGTERM, signal.SIG_DFL)
                os.killpg(0, signal.SIGTERM)
        except OSError:
            pass
        os._exit(143)
    signal.signal(signal.SIGTERM, term)


def main(argv=None):
    a = _args(sys.argv[1:] if argv is None else argv)
    if a.cmd == "index":
        return cmd_index()
    if a.cmd == "introspect":
        return cmd_introspect(a.module, a.out, a.tops)
    if a.cmd == "symbols":
        print(rebuild_symbols(a.dir))
        return 0
    if a.cmd in ("names-scan", "names-build"):
        _die_with_group()
    if a.cmd == "names-scan":
        return cmd_names_scan(a.out, a.jobs)
    if a.cmd == "names-ext":
        sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
        rows = _ext_names(a.mods)
        sys.stdout.write("".join("%s\t%s\t%s\n" % r for r in rows))
        return 0
    if a.cmd == "names-build":
        print("%d modules, %d names" % names_build(a.outdir, a.pair))
        return 0
    idx = load_index(a.python, a.index)
    if a.cmd == "render":
        cf, n, ok, err = render_one(a.python, idx, a.target, a.outdir, a.stdout)
        sys.stderr.write("%s\t%d symbols%s\n" % (cf, n, "" if ok else ("\tnot importable: %s" % err)))
        return 0
    if a.cmd == "render-all":
        import concurrent.futures as cf_
        if a.target.startswith("SAMPLE:"):
            # the audit sweep's sample: every public stdlib module, and the
            # first N public modules of every distribution
            n = int(a.target.split(":", 1)[1])
            seen = set()
            mods = []
            pub = lambda m: not any(c.startswith("_") for c in m.split("."))
            cand = [m[0] for m in idx.get("stdlib") or [] if pub(m[0])] if a.stdlib else []
            for d in idx.get("dists") or []:
                cand += [m[0] for m in d.get("modules") or [] if pub(m[0])][:n]
            for m in cand:
                if m not in seen:
                    seen.add(m)
                    mods.append(m)
        elif a.target == "ALL":
            # every module of every distribution and the stdlib, once
            seen = set()
            mods = []
            for m in [m[0] for m in idx.get("stdlib") or []] + [m[0] for d in idx.get("dists") or []
                                                                 for m in d.get("modules") or []]:
                if m not in seen:
                    seen.add(m)
                    mods.append(m)
        elif a.target in ("Python", "python", "stdlib"):
            mods = [m[0] for m in idx.get("stdlib") or []]
        else:
            want = a.target.lower().replace("_", "-")
            mods = []
            for d in idx.get("dists") or []:
                if d["name"].lower().replace("_", "-") == want:
                    mods = [m[0] for m in d["modules"]]
                    break
        done = 0
        global _BATCH
        _BATCH = True
        with cf_.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
            futs = {ex.submit(render_one, a.python, idx, m, a.outdir): m for m in mods}
            for f in cf_.as_completed(futs):
                done += 1
                try:
                    f.result()
                except Exception as e:  # one page must not stop the rest
                    import traceback
                    sys.stderr.write("failed: %s: %s\n" % (futs[f], " | ".join(
                        traceback.format_exception_only(type(e), e)).strip().replace("\n", " | ")))
                sys.stderr.write("%d / %d\n" % (done, len(mods)))
                sys.stderr.flush()
        lk = _lock(os.path.join(a.outdir, ".pydoc.lock"))
        try:
            rebuild_symbols(a.outdir)
        finally:
            lk.close()
        return 0
    if a.cmd == "prune":
        import glob
        std = idx["python"].get("stdlib") or ""
        n = 0
        for f in glob.glob(os.path.join(a.outdir, "*.sym")):
            try:
                with open(f, encoding="utf-8") as fh:
                    head = fh.readline().rstrip("\n").split("\t")
            except OSError:
                continue
            # a page of a distribution that is no longer installed at that
            # version there (its dist-info is gone), of a stdlib whose
            # interpreter moved on, or keyed the old way (per interpreter)
            gone = len(head) >= 2 and head[1] == "page" and (
                len(head) < 9 or head[8] != PAGE_V  # (an older renderer's page)
                or (head[7] and not os.path.exists(head[7]))
                or (head[4] == "Python" and head[7] == std and head[5] != idx["python"]["version"]))
            if gone:
                for ext in (".txt", ".anc", ".sym"):
                    try:
                        os.remove(f[:-4] + ext)
                    except OSError:
                        pass
                n += 1
        lk = _lock(os.path.join(a.outdir, ".pydoc.lock"))
        try:
            rebuild_symbols(a.outdir)
            _prune_registry(a.outdir)
        finally:
            lk.close()
        print(n)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
