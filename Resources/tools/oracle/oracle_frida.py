"""Frida oracle (frida-gum 17.28.1, the release :Docs lists): the GumJS
JavaScript API from the QuickJS bindings at the tag (bindings/gumjs/
gumquick*.c): every namespace object (Interceptor, Memory, Stalker, Process,
Module ...) and its functions (`Interceptor.attach`), every class
(.class_name) and its methods/getters, the JS wrappers runtime/core.js adds
(a leading `_` native is exposed through its wrapper without it).

documented  = named by the frozen frida.re JavaScript API page set
              (frida-docs) - the upstream reference (need=mention: the
              API page lists `Interceptor.attach(target, callbacks)`)
source-only = bound but never named by the reference
Names are looked up as `Object.member`; the class/namespace rows by name.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "frida"
SCOPE = "frida"
TAG = "17.28.1"
FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")


def version():
    return TAG


def tree():
    return U.src_tree("frida-gum", "https://github.com/frida/frida-gum", TAG, ["/bindings/gumjs/", "/gum/gum.h"])


def extract(tree):
    rows, seen = [], set()

    def add(nm, kind, where):
        if nm not in seen:
            seen.add(nm)
            rows.append({"name": nm, "kind": kind, "where": where})

    for f in sorted(glob.glob(os.path.join(tree, "bindings", "gumjs", "gumquick*.c"))):
        txt = open(f, errors="replace").read()
        rel = os.path.relpath(f, tree)
        tables = {}
        for m in re.finditer(r"JSCFunctionListEntry\s+(\w+)\[\]\s*=\s*\{(.*?)\n\};", txt, re.S):
            tables[m.group(1)] = re.findall(r'JS_(?:CFUNC_DEF|CGETSET_DEF|CFUNC_MAGIC_DEF|PROP_\w+_DEF)\s*\(\s*"(\w+)"', m.group(2))
        defs = dict(re.findall(r"JSClassDef\s+(\w+)\s*=\s*\{\s*\.class_name\s*=\s*\"(\w+)\"", txt))
        # namespace objects: SetPropertyFunctionList(obj, entries) ... DefinePropertyValueStr(ns, "Name", obj)
        for m in re.finditer(r"JS_SetPropertyFunctionList\s*\(\s*ctx,\s*obj,\s*(\w+),.*?JS_DefinePropertyValueStr\s*\(\s*ctx,\s*ns,\s*\"(\w+)\"",
                             txt, re.S):
            ent, obj = m.group(1), m.group(2)
            add(obj, "namespace", rel)
            for fn in tables.get(ent, []):
                add("%s.%s" % (obj, fn.lstrip("_")), "function", rel)
        for m in re.finditer(r"_gum_quick_create_class\s*\(\s*ctx,\s*&(\w+),[^;]*;\s*(?:[^;]*;\s*){0,3}?"
                             r"JS_SetPropertyFunctionList\s*\(\s*ctx,\s*proto,\s*(\w+)", txt, re.S):
            cls = defs.get(m.group(1))
            if not cls:
                continue
            add(cls, "class", rel)
            for fn in tables.get(m.group(2), []):
                add("%s.%s" % (cls, fn.lstrip("_")), "method", rel)
    # JS wrappers / additions in runtime/core.js: Object.defineProperties(Name, { key: {...}, ... })
    core = os.path.join(tree, "bindings", "gumjs", "runtime", "core.js")
    if os.path.exists(core):
        js = open(core, errors="replace").read()
        for m in re.finditer(r"Object\.defineProperties\((\w+)(?:\.prototype)?,\s*\{", js):
            obj = m.group(1)
            if obj in ("globalThis", "mod", "moduleProto"):
                obj = {"moduleProto": "Module"}.get(obj, None)
            i, depth, keys = m.end(), 1, []
            start = i
            while i < len(js) and depth:
                c = js[i]
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                elif depth == 1:
                    km = re.match(r"\s*(\w+)\s*:\s*\{", js[i:i + 80]) if js[i - 1] in "{,\n " else None
                    if km and (i == start or js[i - 1] in ",\n "):
                        keys.append(km.group(1))
                i += 1
            for k in keys:
                if obj:
                    add("%s.%s" % (obj, k.lstrip("_")), "function", "bindings/gumjs/runtime/core.js")
                else:
                    add(k, "global", "bindings/gumjs/runtime/core.js")
    return rows


def classify(rows, docs):
    # upstream reference = frida.re's JavaScript API pages (frozen frida-docs)
    text = ""
    import hashlib
    lines = []
    for f in ("index.tsv", "api.tsv"):
        lines += open(os.path.join(FROZEN, "frida-docs", f), errors="replace").read().split("\n")
    for ln in lines:
        p = ln.rstrip("\n").split("\t")
        if len(p) >= 2 and p[1].startswith("http"):
            cf = os.path.join(FROZEN, ".webcache", hashlib.sha256(p[1].encode()).hexdigest() + ".txt")
            if os.path.exists(cf):
                text += open(cf, errors="replace").read()
    for r in rows:
        nm = r["name"]
        short = nm.split(".")[-1]
        if re.search(r"(?<![\w.])%s(?!\w)" % re.escape(nm), text):
            r.update({"cls": "documented", "need": "mention", "evidence": "frida.re JavaScript API"})
        else:
            r["cls"] = "source-only"
        r["match"] = nm
    return rows


def expected_page(row):
    return None
