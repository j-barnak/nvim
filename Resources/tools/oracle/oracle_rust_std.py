"""Rust std oracle: every public item of std, core, alloc, proc_macro and test
at 1.100.1 (the version the frozen doc.rust-lang.org/std pages carry:
data-channel="1.100.1"), from the compiler, not from the pages:

  rustdoc JSON  rust-docs-json for the last 1.100.0 nightly (2026-09-25,
                5ceaf6608, the commit beta/1.100 branched from; stable
                releases ship no JSON): every crate's public module tree,
                re-exports followed across crates (std::option::Option is
                core's item), every item's members: struct fields, enum
                variants, inherent methods / associated consts, the methods of
                every trait impl (blanket impls too, as the pages show them),
                the inherent methods reached through Deref (Vec -> [T],
                String -> str), trait items; primitives merge the impls of all
                crates (u8: core + alloc + std)
  source        library/ at tag 1.100.1 (20ddd0171): every JSON item must
                still be in the file its span names (else dropped and
                counted as "nightly-only"); keywords and attribute docs
                (#[doc(keyword = ..)], #[doc(attribute = ..)]) come from it

Stable check: the JSON is a nightly's, so every item must also be on the
stable 1.100.1 HTML that rustup's rust-docs ships (HTML): the item's page,
or for a member an id="method.x" / "tymethod.x" / "structfield.x" /
"variant.x" / "associatedconstant.x" / "associatedtype.x" anchor on its
owner's page. Items the stable pages do not show (slice::median, Deref
targets rustdoc does not list on that page, reference::* impls it does not
render, to_tokens on primitives) become source-only. std::arch::<target>
items have no std pages in the stable docs: they are checked and spelled
as core::arch::<target>::*.

Names are spelled as :DocsSymbol rust-std spells them: std::vec::Vec,
std::vec::Vec::push, str::len, u8::MAX, as (keyword), core::arch::x86_64::
_mm_add_ps, proc_macro::TokenStream.
documented  = every item the stable HTML shows: need=def, api (the exact
      :DocsSymbol row first); members also member (any rank). core / alloc /
      proc_macro / test items std does not re-export are expected the same
      way (:Docs rust-std carries those crates' pages since 2026-12-01).
Not taken: associated types of trait impls (`type Output = ..` per impl),
auto-trait (synthetic) impls, std_detect's internals.
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "rust-std"
SCOPE = "rust-std"
VER = "1.100.1"
COMMIT = "20ddd01716a87c0fcf06ae4752d85a4abc15bcdf"
NIGHTLY = "2026-09-26"   # dist date of rustc 1.100.0-nightly (5ceaf6608 2026-09-25)
JSON_DIR = os.path.join(R.FETCH, "rust-docs-json-1.100.0-nightly-2026-09-25", "rust-docs-json-nightly-x86_64-unknown-linux-gnu",
                        "rust-docs-json-preview", "share", "doc", "rust", "json")
CRATES = ("std", "core", "alloc", "proc_macro", "test", "std_detect")
BACKPORTS = [("never::as_ref", "library/core/src/convert/mod.rs (impl AsRef<T> for !)"),
             ("never::as_mut", "library/core/src/convert/mod.rs (impl AsMut<T> for !)")]
HTML = os.path.expanduser("~/.rustup/toolchains/1.100.1-x86_64-unknown-linux-gnu/share/doc/rust/html")
PAGE_PREFIX = {"struct": "struct", "enum": "enum", "union": "union", "trait": "trait", "macro": "macro",
               "function": "fn", "type": "type", "constant": "constant", "static": "static",
               "traitalias": "traitalias", "derive": "derive", "attribute": "attr", "extern_type": "foreigntype"}
MEMBER_IDS = ("method", "tymethod", "structfield", "variant", "associatedconstant", "associatedtype")
TOP_KIND = {"struct": "struct", "enum": "enum", "union": "union", "trait": "trait", "macro": "macro",
            "function": "function", "type_alias": "type", "trait_alias": "traitalias", "constant": "constant",
            "static": "static", "module": "module", "primitive": "primitive"}


def version():
    return VER


def tree():
    d = os.path.join(R.FETCH, "rust-" + VER)
    if not os.path.isdir(os.path.join(d, "library")):
        R.OC.sparse_tree("rust", "https://github.com/rust-lang/rust", VER, ["/library/"])
    if not os.path.isfile(os.path.join(JSON_DIR, "std.json")):
        import subprocess
        top = os.path.join(R.FETCH, "rust-docs-json-1.100.0-nightly-2026-09-25")
        os.makedirs(top, exist_ok=True)
        tgz = os.path.join(top, "docs-json.tar.gz")
        subprocess.run(["curl", "-fsSL", "-o", tgz, "https://static.rust-lang.org/dist/%s/rust-docs-json-nightly-"
                        "x86_64-unknown-linux-gnu.tar.gz" % NIGHTLY], check=True, timeout=1800)
        subprocess.run(["tar", "xzf", tgz, "-C", top], check=True, timeout=1800)
    return d


def _kind(it):
    inner = it.get("inner")
    return next(iter(inner)) if isinstance(inner, dict) else inner


class Krate:
    def __init__(self, name):
        d = json.load(open(os.path.join(JSON_DIR, name + ".json"), encoding="utf-8"))
        self.name = name
        self.index = d["index"]
        self.paths = d["paths"]
        self.ext = {int(k): v["name"] for k, v in d["external_crates"].items()}
        self.root = str(d["root"])
        self.bypath = {}
        for i, p in self.paths.items():
            if p["crate_id"] == 0:
                self.bypath.setdefault(tuple(p["path"]), i)
                self.bypath.setdefault((tuple(p["path"]), p["kind"]), i)


class Model:
    def __init__(self):
        self.reachable = set()
        self.k = {n: Krate(n) for n in CRATES if os.path.isfile(os.path.join(JSON_DIR, n + ".json"))}
        # impls by target: (crate, id) or ("prim", name)
        self.impls = collections.defaultdict(list)
        for kn, kr in self.k.items():
            for i, it in kr.index.items():
                if _kind(it) != "impl":
                    continue
                tgt = self.type_key(kn, it["inner"]["impl"]["for"])
                if tgt:
                    self.impls[tgt].append((kn, i))
        self.prim_impls = collections.defaultdict(set)
        for kn, kr in self.k.items():
            for i, it in kr.index.items():
                if _kind(it) == "primitive":
                    self.prim_impls[it["name"]] |= {(kn, str(x)) for x in it["inner"]["primitive"].get("impls", [])}

    def resolve(self, kn, i):
        """(crate, id) of an id seen in crate kn -> the item's own crate."""
        i = str(i)
        kr = self.k[kn]
        if i in kr.index:
            return kn, i
        p = kr.paths.get(i)
        if not p:
            return None
        cn = self.k[kn].ext.get(p["crate_id"]) if p["crate_id"] else kn
        cn = {"alloc_crate": "alloc", "core_crate": "core"}.get(cn, cn)
        if cn not in self.k:
            return None
        t = self.k[cn]
        j = t.bypath.get((tuple(p["path"]), p["kind"])) or t.bypath.get(tuple(p["path"]))
        if j is None or j not in t.index:
            return None
        return cn, j

    def type_key(self, kn, ty):
        if not isinstance(ty, dict):
            return None
        if "resolved_path" in ty:
            r = self.resolve(kn, ty["resolved_path"]["id"])
            return r
        for k, prim in (("slice", "slice"), ("array", "array"), ("tuple", "tuple"), ("raw_pointer", "pointer"),
                        ("borrowed_ref", "reference"), ("function_pointer", "fn")):
            if k in ty:
                return ("prim", prim)
        if "primitive" in ty:
            return ("prim", ty["primitive"])
        return None

    def item(self, key):
        kn, i = key
        return self.k[kn].index[i]


def _members(M, key, owner, kname, rows_out, origin, seen_owner):
    """Members of the type/trait at key (spelled under `owner`)."""
    kn, i = key
    it = M.item(key)
    k = _kind(it)
    inner = it["inner"][k]
    ids = []
    if k == "struct":
        sk = inner.get("kind") or {}
        if isinstance(sk, dict):
            if "plain" in sk:
                ids += [(kn, str(f)) for f in sk["plain"].get("fields", [])]
            elif "tuple" in sk:
                ids += [(kn, str(f)) for f in sk["tuple"] if f is not None]
    if k == "union":
        ids += [(kn, str(f)) for f in inner.get("fields", [])]
    if k == "enum":
        ids += [(kn, str(v)) for v in inner.get("variants", [])]
    if k == "trait":
        ids += [(kn, str(x)) for x in inner.get("items", [])]
    for kk, ii in ids:
        m = M.k[kk].index.get(ii)
        if m and m.get("name") and not _hidden(m) and not m["name"].startswith("__") and \
                (_kind(m) != "struct_field" or m.get("visibility") == "public"):
            mk = _kind(m)
            nk = {"struct_field": "structfield", "variant": "variant",
                  "function": "tymethod" if mk == "function" and k == "trait" and
                  not m["inner"]["function"].get("has_body") else "method",
                  "assoc_const": "associatedconstant", "assoc_type": "associatedtype"}.get(mk, mk)
            rows_out.append((owner + "::" + m["name"], "rust:" + nk, m, origin, owner))
    # impls: the type's own list + impls from other crates targeting it
    impl_ids = set()
    if k in ("struct", "enum", "union", "primitive"):
        impl_ids |= {(kn, str(x)) for x in inner.get("impls", [])}
    tk = ("prim", it["name"]) if k == "primitive" else key
    impl_ids |= set(M.impls.get(tk, []))
    if k == "primitive":
        impl_ids |= M.prim_impls.get(it["name"], set())
    deref = []
    for ik in sorted(impl_ids):
        imp = M.k[ik[0]].index.get(ik[1])
        if not imp or _kind(imp) != "impl":
            continue
        d = imp["inner"]["impl"]
        if d.get("is_synthetic") or d.get("is_negative"):
            continue
        trait = d.get("trait")
        if trait and trait.get("id") is not None:
            # an impl of a private / doc(hidden) trait is not on the page
            tr = M.resolve(ik[0], trait["id"])
            if tr is None or _hidden(M.item(tr)) or M.item(tr).get("visibility") not in ("public", None) or \
                    (M.reachable and tr not in M.reachable):
                continue   # a sealed / private-module trait: rustdoc shows no such impl
        for x in d.get("items", []):
            m = M.k[ik[0]].index.get(str(x))
            if not m or not m.get("name") or _hidden(m) or m["name"].startswith("__"):
                continue
            if not trait and m.get("visibility") != "public":
                continue   # a private inherent method
            mk = _kind(m)
            if mk == "assoc_type":
                if trait and trait.get("path", "").split("::")[-1] == "Deref" and m["name"] == "Target":
                    deref.append((ik[0], m["inner"]["assoc_type"].get("type")))
                continue   # per-impl `type Output = ..`
            nk = {"function": "method", "assoc_const": "associatedconstant"}.get(mk)
            if nk:
                rows_out.append((owner + "::" + m["name"], "rust:" + nk, m, origin, owner))
    # Methods from Deref<Target = ..>: the target's inherent methods
    for dkn, ty in deref:
        tk2 = M.type_key(dkn, ty)
        if not tk2 or tk2 in seen_owner:
            continue
        seen_owner.add(tk2)
        if tk2[0] == "prim":
            tgt_impls = set(M.impls.get(tk2, [])) | M.prim_impls.get(tk2[1], set())
        else:
            t_it = M.item(tk2)
            tki = _kind(t_it)
            tgt_impls = {(tk2[0], str(x)) for x in t_it["inner"].get(tki, {}).get("impls", [])} | set(M.impls.get(tk2, []))
        for ik in sorted(tgt_impls):
            imp = M.k[ik[0]].index.get(ik[1])
            if not imp or _kind(imp) != "impl" or imp["inner"]["impl"].get("trait"):
                continue
            for x in imp["inner"]["impl"].get("items", []):
                m = M.k[ik[0]].index.get(str(x))
                if m and m.get("name") and _kind(m) == "function" and m.get("visibility") == "public":
                    rows_out.append((owner + "::" + m["name"], "rust:method", m, origin + " (Deref)", owner))


def walk(M, crate):
    """Public paths of `crate`: [(path, kind, item key)] following re-exports,
    breadth first (each module once, under its shortest path)."""
    out = []
    seen_mod = set()
    queue = collections.deque()

    def visit(key, path):
        it = M.item(key)
        k = _kind(it)
        if k == "module":
            if key in seen_mod:
                return
            seen_mod.add(key)
            out.append((path, "module", key))
            queue.append((key, path))
        elif k != "use":
            out.append((path, k, key))

    def child(kn, x, path):
        it = M.k[kn].index.get(str(x))
        if it is None:
            r = M.resolve(kn, x)
            if r:
                visit(r, path + "::" + M.item(r)["name"])
            return
        k = _kind(it)
        if k == "use":
            u = it["inner"]["use"]
            if u.get("id") is None:
                return
            r = M.resolve(kn, u["id"])
            if not r or _hidden(it) or _hidden(M.item(r)):
                return
            if u.get("is_glob"):
                tgt = M.item(r)
                if _kind(tgt) == "module":
                    for y in tgt["inner"]["module"].get("items", []):
                        yi = M.k[r[0]].index.get(str(y))
                        if yi is not None and (yi.get("visibility") == "public" or _kind(yi) == "use") and not _hidden(yi):
                            child(r[0], y, path)
                return
            visit(r, path + "::" + u["name"])
            return
        if it.get("visibility") != "public" and k != "primitive":
            return   # (a macro_rules! without #[macro_export] is not public either)
        if k == "impl" or not it.get("name") or _hidden(it):
            return
        visit((kn, str(x)), path + "::" + it["name"])

    visit((crate, M.k[crate].root), crate)
    while queue:
        key, path = queue.popleft()
        for x in M.item(key)["inner"]["module"].get("items", []):
            child(key[0], x, path)
    return out


DERIVED = {"clone", "clone_from", "eq", "ne", "fmt", "hash", "cmp", "partial_cmp", "lt", "le", "gt", "ge",
           "default", "max", "min", "clamp", "hash_slice"}


def _hidden(it):
    return any("doc(hidden)" in json.dumps(a) for a in it.get("attrs") or [])


def _canonical(items):
    """One path per item: an item re-exported in several places
    (std::os::unix::prelude::AsFd, std::simd::prelude::f32x4) keeps the path
    rustdoc gives its page: not through a prelude / private-looking module,
    then the shortest."""
    best = {}
    for path, k, key in items:
        score = ("prelude" in path.split("::"), any(p.startswith("_") for p in path.split("::")),
                 path.count("::"), len(path))
        if key not in best or score < best[key][0]:
            best[key] = (score, path, k)
    return sorted(((p, k, key) for key, (_s, p, k) in best.items()), key=lambda t: t[0])


def _confirm(src_root, it, name, cache):
    """Is `name` still in the 1.100.1 file the JSON span names? (a module:
    the file exists; a #[derive]d method or a tuple field `0`: the file
    exists, the derive is on the type)"""
    if name is not None and (name.isdigit() or name in DERIVED):
        name = None
    sp = it.get("span") or {}
    f = sp.get("filename") or ""
    if not f:
        return True   # macro-generated without a span
    f = os.path.normpath(f)
    if f.startswith("library" + os.sep):
        path = os.path.join(src_root, f)
    else:
        return True   # generated (OUT_DIR) or out-of-tree: nothing to compare
    if path not in cache:
        try:
            t = open(path, encoding="utf-8", errors="replace").read()
            # every identifier of the file; macro-generated items (impl_int!,
            # $name) are confirmed by the file still holding the macro
            cache[path] = (set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", t)), "macro_rules!" in t or "$" in t)
        except OSError:
            cache[path] = None
    t = cache[path]
    if t is None:
        return False
    if name is None or name in t[0] or t[1]:
        return True
    # macro-expanded elsewhere in the crate (slice iterators' iterator! macro)
    crate_dir = os.path.join(src_root, *f.split(os.sep)[:2])
    key = ("crate", crate_dir)
    if key not in cache:
        ids = set()
        for dp, _dn, fn in os.walk(crate_dir):
            for x in fn:
                if x.endswith(".rs"):
                    try:
                        ids |= set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", open(os.path.join(dp, x), encoding="utf-8",
                                                                             errors="replace").read()))
                    except OSError:
                        pass
        cache[key] = ids
    return name in cache[key]


_ALL = {}


def _is_arch(r):
    return re.match(r"^(?:std|core)::arch::", r["name"]) is not None or \
        re.match(r"^(?:std|core)::arch::", r.get("parent") or "") is not None


_IDS = {}


def _page_ids(path):
    if path not in _IDS:
        try:
            t = open(path, encoding="utf-8", errors="replace").read()
            _IDS[path] = set(re.findall(r'id="([a-z]+\.[^"]+?)(?:-\d+)?"', t))
        except OSError:
            _IDS[path] = None
    return _IDS[path]


def _item_page(name, kind):
    """The stable 1.100.1 HTML page of a top-level item, or None."""
    parts = name.split("::")
    if len(parts) == 1:
        sub = {"primitive": "primitive", "keyword": "keyword", "attribute": "attribute"}.get(kind)
        for crate in ("std", "core"):
            f = os.path.join(HTML, crate, "%s.%s.html" % (sub, name)) if sub else None
            if f and os.path.isfile(f):
                return f
        return None
    if kind == "module":
        f = os.path.join(HTML, *parts, "index.html")
        return f if os.path.isfile(f) else None
    d = os.path.join(HTML, *parts[:-1])
    pre = PAGE_PREFIX.get(kind)
    if pre:
        f = os.path.join(d, "%s.%s.html" % (pre, parts[-1]))
        if os.path.isfile(f):
            return f
    # a macro attribute / derive spelled differently: any page of that name
    import glob
    hits = glob.glob(os.path.join(glob.escape(d), "*.%s.html" % glob.escape(parts[-1])))
    return hits[0] if hits else None


def on_stable_html(row):
    """Does the stable 1.100.1 HTML (rustup's rust-docs) show this item?"""
    if not os.path.isdir(HTML):
        return True   # no local copy: keep the JSON's word
    k = row["kind"].split(":", 1)[1]
    if row.get("parent"):
        par = row["parent"]
        page = _item_page(par, "primitive") if "::" not in par else None
        if page is None and "::" in par:
            for pk in ("struct", "enum", "union", "trait", "type", "extern_type", "traitalias"):
                page = _item_page(par, pk)
                if page:
                    break
        if page is None:
            return False
        ids = _page_ids(page) or set()
        mem = row["name"].rsplit("::", 1)[1]
        return any("%s.%s" % (p, mem) in ids for p in MEMBER_IDS)
    return _item_page(row["name"], k) is not None


def _stable(rows):
    """Rows the stable HTML does not show -> source-only (nightly JSON only:
    slice::median, Deref targets rustdoc does not list on that page, impls
    the stable pages do not render)."""
    for r in rows:
        if r.get("cls") == "documented" and not on_stable_html(r):
            # std::arch's per-target modules have no pages of their own in
            # the stable docs: the pages are core::arch::<target>::*
            alt = None
            if r["name"].startswith("std::arch::") or (r.get("parent") or "").startswith("std::arch::"):
                alt = dict(r, name="core" + r["name"][3:] if r["name"].startswith("std::") else r["name"],
                           parent=("core" + r["parent"][3:]) if r.get("parent") else None)
                if not alt["parent"]:
                    alt.pop("parent")
            if alt and on_stable_html(alt):
                r.update(alt, note="std::arch re-export; the stable page is core::arch's")
                continue
            r.update(cls="source-only", need="", api=False,
                     note="in the 1.100.0-nightly rustdoc JSON, not on the stable 1.100.1 HTML page")
    return rows


def extract(tree):
    """Everything but the SIMD intrinsics of std::arch / core::arch (the
    rust-std-arch variant's)."""
    if tree not in _ALL:
        _ALL[tree] = _stable(extract_all(tree))
    return [r for r in _ALL[tree] if not _is_arch(r)]


def extract_arch(tree):
    if tree not in _ALL:
        _ALL[tree] = _stable(extract_all(tree))
    return [r for r in _ALL[tree] if _is_arch(r)]


def VARIANTS():
    """std::arch: ~30k intrinsics (every target's), a project of their own."""
    return [R.variant("rust-std-arch", SCOPE, VER, tree, extract_arch, classify, expected_page,
                      doc="std::arch / core::arch intrinsics at 1.100.1")]


def extract_all(tree):
    M = Model()
    M.reachable = set()
    for crate in ("std", "core", "alloc", "proc_macro", "test"):
        if crate in M.k:
            M.reachable |= {key for _p, _k, key in walk(M, crate)}
    cache = {}
    rows, dropped = [], []
    std_seen = set()
    member_rows = []

    def add_top(path, k, key, crate):
        it = M.item(key)
        kind = TOP_KIND.get(k, k)
        if kind == "module" and path == crate:
            return
        if k == "primitive":
            name = it["name"]
        else:
            name = path
        if kind == "macro":
            m = re.search(r"#\[(?:proc_macro|rustc_builtin_macro|proc_macro_derive|proc_macro_attribute)", json.dumps(it.get("attrs")))
            kind = "macro"
        if k == "proc_macro":
            pk = it["inner"]["proc_macro"].get("kind")
            kind = {"derive": "derive", "attr": "attribute"}.get(pk, "macro")
        if not _confirm(tree, it, it["name"] if k != "module" else None, cache):
            dropped.append(name)
            return
        r = {"name": name, "kind": "rust:" + kind, "where": "%s (%s %s)" % (_span(it), key[0], crate),
             "cls": "documented"}
        if crate == "std" or k == "primitive":
            r.update(need="def", api=True, evidence="rustdoc page (%s item)" % key[0])
        else:
            r.update(need="def", api=True, evidence="rustdoc page %s/ (not re-exported by std)" % crate)
        rows.append(r)
        if k in ("struct", "enum", "union", "trait", "primitive"):
            owner = it["name"] if k == "primitive" else path
            _members(M, key, owner, k, member_rows, crate, {key})

    for path, k, key in _canonical(walk(M, "std")):
        std_seen.add(key)
        add_top(path, k, key, "std")
    for crate in ("core", "alloc", "proc_macro", "test"):
        if crate not in M.k:
            continue
        for path, k, key in _canonical(walk(M, crate)):
            if key in std_seen:
                continue
            std_seen.add(key)
            add_top(path, k, key, crate)
    for name, kind, it, origin, owner in member_rows:
        if not _confirm(tree, it, it["name"], cache):
            dropped.append(name)
            continue
        r = {"name": name, "kind": kind, "where": "%s (%s)" % (_span(it), origin), "cls": "documented",
             "parent": owner}
        if origin == "std" or origin.startswith("std ") or not ("::" in owner):
            r.update(need="def", member=True, api=True, evidence="rustdoc section of %s" % owner)
        else:
            r.update(need="def", member=True, api=True, evidence="rustdoc section of %s (%s)" % (owner, origin))
        rows.append(r)
    # beta backports between the JSON's nightly (5ceaf6608) and 1.100.1
    # (git diff 5ceaf6608..1.100.1 -- library/: the only new public items)
    have = {r["name"] for r in rows}
    for name, where in BACKPORTS:
        if name not in have:
            rows.append({"name": name, "kind": "rust:method", "where": where, "cls": "documented", "need": "def",
                         "member": True, "api": True, "parent": name.split("::")[0],
                         "evidence": "1.100.1 source (beta backport)"})
    # keywords and attribute docs: straight from the 1.100.1 source
    for sub in ("core/src", "std/src"):
        base = os.path.join(tree, "library", sub)
        for dp, _dn, fn in os.walk(base):
            for f in fn:
                if not f.endswith(".rs"):
                    continue
                p = os.path.join(dp, f)
                t = open(p, encoding="utf-8", errors="replace").read()
                for m in re.finditer(r'#\[doc\((keyword|attribute)\s*=\s*"([^"]+)"\)\]', t):
                    ln = t.count("\n", 0, m.start()) + 1
                    rows.append({"name": m.group(2), "kind": "rust:" + m.group(1), "need": "def", "api": True,
                                 "cls": "documented", "where": "%s:%d" % (os.path.relpath(p, tree), ln),
                                 "evidence": "library/%s/%s #[doc(%s)]" % (sub, os.path.relpath(p, base), m.group(1))})
    extract.dropped = dropped
    extract_all.dropped = dropped
    return rows


def _span(it):
    sp = it.get("span") or {}
    f = os.path.normpath(sp.get("filename") or "?")
    return "%s:%s" % (f, (sp.get("begin") or ["?"])[0])


def classify(rows, docs):
    return rows


def expected_page(row):
    k = row["kind"]
    if k == "rust:primitive":
        return r"\tPrimitive Type %s$" % re.escape(row["name"])
    if k in ("rust:keyword",):
        return r"\tKeyword %s$" % re.escape(row["name"])
    if row.get("parent"):
        p = row["parent"]
        return (r"\tPrimitive Type %s$" % re.escape(p)) if "::" not in p else (r"\t\w+(?: \w+)? %s$" % re.escape(p))
    return r"\t\w+(?: \w+)? %s$" % re.escape(row["name"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
