"""QEMU source oracle: every name a QEMU developer touches, from the QEMU
tree at the version :Docs shows for `qemu` (see oracle_common.py for the
module interface and what "found" means).

Extracted (kind):
  qapi:command / qapi:event / qapi:struct|union|enum|alternate
                    qapi/*.json, qga/qapi-schema.json  (doc block = documented)
  qapi:member       their members and enum values      (member, any rank)
  hmp:command       hmp-commands.hx, hmp-commands-info.hx ("info x")
  option            qemu-options.hx DEF("x") -> "-x"   (SRST block = documented)
  qom:type          #define TYPE_* "..." under include/ hw/ target/ ...
  field:<Struct>    MachineClass, MachineState, DeviceClass, SysBusDevice,
                    PCIDeviceClass fields              (member, any rank)
  macro:vmstate     VMSTATE_* macros
  macro:prop        DEFINE_PROP_* macros
  plugin            include/plugins/qemu-plugin.h functions, types, enums
  c:function        memory_region_*, qdev_*, object_* declared in include/
  trace-event       every */trace-events event name
  log-item          the -d items of util/log.c

Classified from the tree at the tag: a QAPI doc block, an SRST block of the
.hx files and a kernel-doc comment are definitions (need=def); a name the
docs/ tree only mentions is need=mention; anything else is source-only.
"""
import ast
import os
import re

import oracle_common as C

# another version :Docs shows: ORACLE_QEMU_VERSION=v10.2.4
# ORACLE_QEMU_SCOPE=qemu/v10.2.4 ORACLE_QEMU_PROJECT=qemu-v10.2.4
PROJECT = os.environ.get("ORACLE_QEMU_PROJECT") or "qemu"
SCOPE = os.environ.get("ORACLE_QEMU_SCOPE") or "qemu"
URL = "https://gitlab.com/qemu-project/qemu.git"
SPARSE = ["/qapi/", "/qga/", "/docs/", "/include/", "/hw/", "/*.hx", "trace-events", "/util/log.c",
          "/storage-daemon/qapi/", "/migration/", "/qom/", "/system/", "/plugins/", "/target/"]
STRUCTS = ["MachineClass", "MachineState", "DeviceClass", "SysBusDevice", "PCIDeviceClass"]
API_PREFIX = ("memory_region_", "qdev_", "object_")


def version():
    d = os.path.join(C.DATA, "qemu")
    vs = [v for v in os.listdir(d) if re.match(r"^v\d", v) and os.path.isfile(os.path.join(d, v, "site", "symbols.tsv"))]
    vs.sort(key=lambda v: tuple(int(x) for x in re.findall(r"\d+", v)))
    return os.environ.get("ORACLE_QEMU_VERSION") or vs[-1]


def tree():
    return C.sparse_tree("qemu", URL, version(), SPARSE)


# ── extraction ──────────────────────────────────────────────────────────────

def _qapi_exprs(path):
    """(expr dict, doc lines, line) for each top-level QAPI expression."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().split("\n")
    out = []
    doc = None
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.strip() == "##":
            j = i + 1
            block = []
            while j < len(lines) and lines[j].strip() != "##":
                block.append(lines[j])
                j += 1
            doc = block
            i = j + 1
            continue
        if ln.lstrip().startswith("{"):
            start = i
            buf = []
            depth = 0
            while i < len(lines):
                s = re.sub(r"\s#.*$|^#.*$", "", lines[i])
                buf.append(s)
                depth += s.count("{") + s.count("[") - s.count("}") - s.count("]")
                i += 1
                if depth <= 0:
                    break
            src = "\n".join(buf)
            src = re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", src))
            try:
                e = ast.literal_eval(src)
            except Exception:
                e = None
            if isinstance(e, dict):
                out.append((e, doc or [], start + 1))
            doc = None
            continue
        if ln.strip() and not ln.startswith("#"):
            doc = None
        i += 1
    return out


def _doc_names(doc):
    """(definition name documented, {member names documented})."""
    head = None
    members = set()
    for ln in doc:
        m = re.match(r"^#\s*@([\w-]+)\s*:", ln)
        if m:
            if head is None:
                head = m.group(1)
            else:
                members.add(m.group(1))
        elif head is None:
            m2 = re.match(r"^#\s*@?([\w-]+):?\s*$", ln)
            if m2:
                head = m2.group(1)
    return head, members


def _qapi(tree):
    rows = []
    files = sorted(os.path.join("qapi", f) for f in os.listdir(os.path.join(tree, "qapi")) if f.endswith(".json"))
    files.append("qga/qapi-schema.json")
    for rel in files:
        p = os.path.join(tree, rel)
        if not os.path.exists(p):
            continue
        for e, doc, line in _qapi_exprs(p):
            meta = next((k for k in ("command", "event", "struct", "union", "enum", "alternate") if k in e), None)
            if not meta:
                continue
            name = e[meta]
            head, mdoc = _doc_names(doc)
            where = "%s:%d" % (rel, line)
            documented = head == name
            ref = "interop/qemu-ga-ref.md" if rel.startswith("qga/") else "interop/qemu-qmp-ref.md"
            rows.append(dict(name=name, kind="qapi:" + meta, where=where, doc=documented, ref=ref,
                             evidence=where + " doc block" if documented else ""))
            members = []
            data = e.get("data")
            if meta == "enum" and isinstance(data, list):
                for v in data:
                    members.append(v["name"] if isinstance(v, dict) else v)
            elif isinstance(data, dict) and meta != "union":
                members += [k.lstrip("*") for k in data]
            elif meta == "alternate" and isinstance(data, dict):
                members += list(data)
            if meta == "union" and isinstance(e.get("base"), dict):
                members += [k.lstrip("*") for k in e["base"]]
            for mname in members:
                if not isinstance(mname, str):
                    continue
                rows.append(dict(name=mname, kind="qapi:member", parent=name, where=where,
                                 doc=mname in mdoc, ref=ref,
                                 evidence=("%s @%s" % (where, mname)) if mname in mdoc else ""))
    return rows


def _hx(tree):
    rows = []
    for rel, prefix in (("hmp-commands.hx", ""), ("hmp-commands-info.hx", "info ")):
        with open(os.path.join(tree, rel), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        lines = text.split("\n")
        srst = set()
        for blk in re.findall(r"^SRST\n(.*?)^ERST", text, re.S | re.M):
            for m in re.finditer(r"``([^`]+)``", blk):
                srst.add(m.group(1).split()[0] if not prefix else " ".join(m.group(1).split()[:2]))
        for i, ln in enumerate(lines):
            m = re.match(r'^\s*\.name\s*=\s*"([^"]+)"', ln)
            if not m:
                continue
            for nm in m.group(1).split("|"):
                full = prefix + nm
                rows.append(dict(name=full, kind="hmp:command", where="%s:%d" % (rel, i + 1),
                                 doc=full in srst, ref="system/monitor.md",
                                 evidence=("%s SRST" % rel) if full in srst else ""))
    with open(os.path.join(tree, "qemu-options.hx"), encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    srst = set()
    for blk in re.findall(r"^SRST\n(.*?)^ERST", text, re.S | re.M):
        for m in re.finditer(r"^\s*``(-[\w-]+)", blk, re.M):
            srst.add(m.group(1))
    for i, ln in enumerate(text.split("\n")):
        m = re.match(r'^DEF\("([^"]+)"', ln)
        if m:
            nm = "-" + m.group(1)
            rows.append(dict(name=nm, kind="option", where="qemu-options.hx:%d" % (i + 1), doc=nm in srst,
                             ref="system/invocation.md", evidence="qemu-options.hx SRST" if nm in srst else ""))
    return rows


def _defines(tree, pattern, paths, kind):
    rows = []
    seen = set()
    for ln in C.rg(["-n", "--no-heading", "-g", "*.h", "-g", "*.c", "-e", pattern] + paths, cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.search(pattern, text)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            rows.append(dict(name=m.group(1), kind=kind, where="%s:%s" % (rel, lnum)))
    return rows


def _plugin(tree):
    rel = "include/plugins/qemu-plugin.h"
    if not os.path.exists(os.path.join(tree, rel)):
        rel = "include/qemu/qemu-plugin.h"   # (before v11: include/qemu/)
    rows, seen = [], set()
    with open(os.path.join(tree, rel), encoding="utf-8", errors="replace") as fh:
        lines = fh.read().split("\n")
    pats = [r"\b(qemu_plugin_\w+)\s*\(", r"\(\s*\*\s*(qemu_plugin_\w+)\s*\)", r"^\s*(?:typedef\s+)?(?:struct|enum|union)\s+(qemu_plugin_\w+)",
            r"^\s*(QEMU_PLUGIN_[A-Z0-9_]+)\b", r"^}\s*(qemu_plugin_\w+)\s*;", r"^#define\s+(QEMU_PLUGIN_\w+)", r"^typedef\s+[\w\s\*]+\b(qemu_plugin_\w+)\s*;"]
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith(("*", "/*", "//")):
            continue
        for p in pats:
            for m in re.finditer(p, ln):
                nm = m.group(1)
                if nm not in seen:
                    seen.add(nm)
                    rows.append(dict(name=nm, kind="plugin", where="%s:%d" % (rel, i + 1)))
    return rows


def _api_functions(tree):
    rows, seen = [], set()
    pat = r"^(?:static\s+inline\s+|extern\s+|G_NORETURN\s+)?(?:const\s+)?[A-Za-z_][\w]*(?:\s+[A-Za-z_]\w*)*[\s\*]+((?:%s)\w+)\s*\(" % "|".join(API_PREFIX)
    for ln in C.rg(["-n", "--no-heading", "-g", "*.h", "-e", pat, "include"], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.match(pat, text)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            rows.append(dict(name=m.group(1), kind="c:function", where="%s:%s" % (rel, lnum)))
    return rows


def _trace_events(tree):
    rows, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-g", "trace-events", "-e", r"^(?:(?:disable|tcg|vcpu)\s+)*[a-z_][\w]*\(", "."], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.match(r"^(?:(?:disable|tcg|vcpu)\s+)*([a-z_]\w*)\(", text)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            rows.append(dict(name=m.group(1), kind="trace-event", where="%s:%s" % (rel.lstrip("./"), lnum)))
    return rows


def _log_items(tree):
    rows = []
    with open(os.path.join(tree, "util/log.c"), encoding="utf-8", errors="replace") as fh:
        for i, ln in enumerate(fh):
            m = re.match(r'^\s*\{\s*[A-Z_|\s]+,\s*"([\w-]+)"', ln)
            if m:
                rows.append(dict(name=m.group(1), kind="log-item", where="util/log.c:%d" % (i + 1)))
    return rows


def extract(tree):
    rows = []
    rows += _qapi(tree)
    rows += _hx(tree)
    rows += _defines(tree, r"#\s*define\s+(TYPE_[A-Z0-9_]+)\s+\"", ["include", "hw", "target", "qom", "system", "migration"], "qom:type")
    structs = C.find_structs(tree, STRUCTS, ["include"])
    for s in STRUCTS:
        if s in structs:
            rel, line, fields = structs[s]
            for f in dict.fromkeys(fields):
                rows.append(dict(name=f, kind="field:" + s, parent=s, where="%s:%d" % (rel, line)))
    rows += _defines(tree, r"#\s*define\s+(VMSTATE_[A-Z0-9_]+)\b", ["include", "migration"], "macro:vmstate")
    rows += _defines(tree, r"#\s*define\s+(DEFINE_PROP_[A-Z0-9_]+)\b", ["include", "hw"], "macro:prop")
    rows += _plugin(tree)
    rows += _api_functions(tree)
    rows += _trace_events(tree)
    rows += _log_items(tree)
    return rows


# ── classification ─────────────────────────────────────────────────────────

def classify(rows, docs):
    tree = docs.tree
    # doc comments the docs build renders: the public headers (and the
    # .c files a `.. kernel-doc::` directive in docs/ names)
    kd_files = ["include"] + sorted(set(
        f for f in re.findall(r"^\.\.\s+kernel-doc::\s+(\S+)", "\n".join(
            open(os.path.join(dp, fn), encoding="utf-8", errors="replace").read()
            for dp, _d, fns in os.walk(os.path.join(tree, "docs")) for fn in fns if fn.endswith(".rst")), re.M)
        if not f.startswith("include/")))
    kdoc = C.kerneldoc(tree, kd_files)
    # the docs/ tree itself (rST), as tokens: identifiers and option names
    words = docs.tokens(["docs"], pattern=r"[A-Za-z_][A-Za-z0-9_]*")
    opts = docs.tokens(["docs"], pattern=r"-{1,2}[a-z][\w-]*")
    for r in rows:
        k, n = r["kind"], r["name"]
        r["need"] = "def"
        if k.startswith("qapi:") or k in ("hmp:command", "option"):
            documented = r.pop("doc")
            r["cls"] = "documented" if documented else "source-only"
            r["member"] = k == "qapi:member"
            r["api"] = documented and k != "qapi:member" and k.startswith("qapi:")
            if not documented and len(n) > 2 and ((n in words) or (n in opts)):
                r["cls"], r["need"], r["evidence"] = "documented", "mention", "docs/ mentions it"
            continue
        if k.startswith("field:"):
            r["member"] = True
            st = r["parent"]
            kd = [e for e in kdoc.get(st, []) if n in e[3]]
            if kd:
                r["cls"], r["evidence"] = "documented", "%s:%d kernel-doc @%s" % (kd[0][0], kd[0][1], n)
            elif n in words and len(n) > 2:
                r["cls"], r["need"], r["evidence"] = "documented", "mention", "docs/ mentions it"
            else:
                r["cls"] = "source-only"
            continue
        kd = kdoc.get(n) if k not in ("trace-event", "log-item") else None
        if kd:
            r["cls"], r["evidence"], r["api"] = "documented", "%s:%d kernel-doc" % (kd[0][0], kd[0][1]), True
        elif n in words or (k == "log-item" and n in words):
            r["cls"], r["need"], r["evidence"] = "documented", "mention", "docs/ mentions it"
        else:
            r["cls"] = "source-only"
    return rows


REF = {
    "hmp:command": r"system/monitor\.md",
    "option": r"system/invocation\.md",
    "plugin": r"devel/tcg-plugins\.md|api/include/plugins/qemu-plugin\.h",
    "log-item": r"log-items\.md|system/invocation\.md",
    "trace-event": r"devel/tracing\.md",
}


def expected_page(row):
    k = row["kind"]
    if k.startswith("qapi:"):
        return re.escape(row.get("ref", "interop/qemu-qmp-ref.md"))
    if k in REF:
        return REF[k]
    ev = row.get("evidence", "")
    m = re.match(r"^(\S+?):\d+ kernel-doc", ev)
    if m:
        return r"api/%s\.md|devel/" % re.escape(m.group(1))
    return None
