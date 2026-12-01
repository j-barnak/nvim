#!/usr/bin/env python3
"""Render a kernel tree's devicetree binding schemas (YAML) as readable pages.

    dt_bindings_build.py VDIR       VDIR = a kernel version directory with
                                    Documentation/devicetree/bindings/ (the
                                    :Docs kernel clone, e.g. ~/.local/share/
                                    nvim/docs/linux/v7.2)

Writes, atomically (built in a sibling .new directory, then swapped in):

  VDIR/Documentation/devicetree/rendered/<rel>.md   one page per <rel>.yaml
  VDIR/Documentation/devicetree/rendered/index.tsv  section<TAB>title<TAB>path
  VDIR/Documentation/devicetree/symbols.tsv         name<TAB>kind<TAB>path<TAB>line

symbols.tsv sits in Documentation/devicetree because that directory is the
kernel's raw-docs extra that :DocsSymbol already reads for a version
(search.lua SITE_EXTRAS.linux), so `:DocsSymbol fsl,imx21-uart` lands on the
binding. Its rows: every compatible string a schema matches (kind
dt:compatible, at the Compatible section) and every property the schema
defines that is not one of the generic core properties every binding repeats
(reg, interrupts, clocks ... ; kind dt:property, at its row of the
properties table). A property name is shown as "fsl,dte-mode" when it is
vendor-prefixed (unique) and as "<binding>: <name>" otherwise.

A page: the schema's title; the source path and maintainers; the
description; Compatible (each string as code); Properties (a table: name,
type or constraint, description); Pattern properties; Required; what it
inherits (allOf $ref, linked to the rendered page); Examples (each a dts
fence). Schemas that fail to parse are listed in the report and skipped.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import os
import re
import shutil
import sys

import yaml

GENERIC = {
    "compatible", "reg", "reg-names", "interrupts", "interrupt-names", "interrupts-extended",
    "clocks", "clock-names", "resets", "reset-names", "power-domains", "power-domain-names",
    "dmas", "dma-names", "status", "pinctrl-names", "pinctrl-0", "pinctrl-1", "pinctrl-2",
    "pinctrl-3", "#address-cells", "#size-cells", "#interrupt-cells", "#clock-cells",
    "#reset-cells", "#phy-cells", "#dma-cells", "#gpio-cells", "#pwm-cells",
    "#power-domain-cells", "#sound-dai-cells", "#io-channel-cells", "#thermal-sensor-cells",
    "#mbox-cells", "#iommu-cells", "#nvmem-cell-cells", "#cooling-cells", "$nodename",
    "label", "iommus", "phys", "phy-names", "interconnects", "interconnect-names",
    "wakeup-source", "memory-region", "assigned-clocks", "assigned-clock-parents",
    "assigned-clock-rates", "operating-points-v2", "ranges", "dma-ranges", "gpio-controller",
    "interrupt-controller", "interrupt-parent", "clock-output-names", "port", "ports",
    "vdd-supply", "vcc-supply", "reset-gpios", "power-domains-names",
}

Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def strings_in(node, out):
    """Every const / enum string under a compatible schema."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "const" and isinstance(v, str):
                out.append(v)
            elif k == "enum" and isinstance(v, list):
                out.extend(x for x in v if isinstance(x, str))
            elif k not in ("description", "deprecated"):
                strings_in(v, out)
    elif isinstance(node, list):
        for x in node:
            strings_in(x, out)
    return out


def one_line(s, n=None):
    """Text on one line (a table cell); cut only when `n` asks for it."""
    if not isinstance(s, str):
        return ""
    s = re.sub(r"\s+", " ", s).strip()
    return s if n is None or len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + " …"


def cell(s):
    return s.replace("|", "\\|")


def constraint(p):
    """A short type / constraint text for a property schema."""
    if p is True:
        return "any"
    if not isinstance(p, dict):
        return ""
    bits = []
    ref = p.get("$ref")
    if isinstance(ref, str):
        m = re.search(r"definitions/([\w-]+)$", ref)
        bits.append(m.group(1) if m else re.sub(r"#.*$", "", ref.rsplit("/", 1)[-1]))
    if "const" in p:
        bits.append("const `%s`" % p["const"])
    if isinstance(p.get("enum"), list):
        vals = ", ".join("`%s`" % v for v in p["enum"][:12])
        bits.append("one of " + vals + (" …" if len(p["enum"]) > 12 else ""))
    for k in ("minimum", "maximum", "minItems", "maxItems", "default"):
        if k in p:
            bits.append("%s %s" % (k, p[k]))
    items = p.get("items")
    if isinstance(items, list):
        names = [i.get("const") for i in items if isinstance(i, dict) and "const" in i]
        if names and len(names) == len(items):
            bits.append("items: " + ", ".join("`%s`" % x for x in names))
        else:
            descs = [one_line(i.get("description"), 60) for i in items if isinstance(i, dict) and i.get("description")]
            if descs:
                bits.append("items: " + "; ".join(descs))
    if p.get("deprecated"):
        bits.append("deprecated")
    if not bits and isinstance(p.get("type"), str):
        bits.append(p["type"])
    return ", ".join(str(b) for b in bits)


def text_block(s):
    """A schema description as markdown: kept as written (paragraphs, the
    authors' own lists); indented runs become a text fence."""
    if not isinstance(s, str):
        return []
    out, block = [], []
    for l in s.rstrip().split("\n"):
        if l.startswith(("  ", "\t")) and l.strip():
            block.append(l)
            continue
        if block:
            if out and out[-1] != "":
                out.append("")
            out += ["```text"] + block + ["```", ""]
            block = []
        out.append(l.rstrip())
    if block:
        out += ["", "```text"] + block + ["```"]
    return out


def render(rel, doc, rendered_rel):
    lines = []
    sym = []
    title = doc.get("title") or rel
    lines.append("# " + one_line(str(title), 300))
    lines.append("")
    lines.append("`Documentation/devicetree/bindings/%s`" % rel)
    lines.append("")
    mt = doc.get("maintainers") or []
    if mt:
        lines.append("**Maintainers:** " + ", ".join(str(m) for m in mt))
        lines.append("")
    desc = text_block(doc.get("description"))
    if desc:
        lines += ["## Description", ""] + desc + [""]
    props = doc.get("properties") or {}
    if not isinstance(props, dict):
        props = {}
    comp = props.get("compatible")
    if isinstance(doc.get("select"), dict) and not comp:
        comp = None
    if comp is not None:
        names = list(dict.fromkeys(strings_in(comp, [])))
        if names:
            lines += ["## Compatible", ""]
            ln = len(lines) + 1
            for c in names:
                lines.append("- `%s`" % c)
                sym.append((c, "dt:compatible", ln))
                ln += 1
            lines.append("")
    base = os.path.splitext(os.path.basename(rel))[0]
    rows = [(k, v) for k, v in props.items() if k != "compatible"]
    if rows:
        lines += ["## Properties", "", "| Property | Type / constraint | Description |", "|---|---|---|"]
        for k, v in rows:
            d = one_line(v.get("description")) if isinstance(v, dict) else ""
            lines.append("| `%s` | %s | %s |" % (cell(str(k)), cell(constraint(v)), cell(d)))
            if str(k) not in GENERIC:
                name = str(k) if "," in str(k) else "%s: %s" % (base, k)
                sym.append((name, "dt:property", len(lines)))
        lines.append("")
    pats = doc.get("patternProperties") or {}
    if isinstance(pats, dict) and pats:
        lines += ["## Pattern properties", "", "| Pattern | Type / constraint | Description |", "|---|---|---|"]
        for k, v in pats.items():
            d = one_line(v.get("description")) if isinstance(v, dict) else ""
            lines.append("| `%s` | %s | %s |" % (cell(str(k)), cell(constraint(v)), cell(d)))
        lines.append("")
    req = doc.get("required") or []
    if req:
        lines += ["## Required", ""] + ["- `%s`" % r for r in req] + [""]
    refs = []
    for a in doc.get("allOf") or []:
        if isinstance(a, dict) and isinstance(a.get("$ref"), str):
            refs.append(a["$ref"])
    if isinstance(doc.get("$ref"), str):
        refs.insert(0, doc["$ref"])
    if refs:
        lines += ["## Inherits", ""]
        here = os.path.dirname(rel)
        for r in refs:
            path = re.sub(r"#.*$", "", r)
            if path.startswith("/schemas/"):
                target = path[len("/schemas/"):]
            elif path.startswith("http"):
                lines.append("- `%s`" % r)
                continue
            else:
                target = os.path.normpath(os.path.join(here, path))
            md = os.path.relpath(re.sub(r"\.yaml$", ".md", target), here or ".")
            lines.append("- [%s](%s)" % (target, md))
        lines.append("")
    ex = doc.get("examples") or []
    if ex:
        lines += ["## Examples", ""]
        for e in ex:
            body = str(e).rstrip("\n")
            fence = "```"
            while fence in body:
                fence += "`"
            lines += [fence + "dts"] + body.split("\n") + [fence, ""]
    return "\n".join(lines).rstrip("\n") + "\n", one_line(str(title), 300), sym


def main(vdir):
    dt = os.path.join(vdir, "Documentation", "devicetree")
    src = os.path.join(dt, "bindings")
    if not os.path.isdir(src):
        sys.stderr.write("dt_bindings_build: no %s\n" % src)
        return 1
    out = os.path.join(dt, "rendered")
    new = out + ".new"
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    index, syms, bad = [], [], []
    for root, dirs, files in os.walk(src):
        dirs.sort()
        for fn in sorted(files):
            if not fn.endswith(".yaml"):
                continue
            rel = os.path.relpath(os.path.join(root, fn), src).replace(os.sep, "/")
            try:
                with open(os.path.join(root, fn), encoding="utf-8", errors="replace") as fh:
                    doc = yaml.load(fh, Loader=Loader)
            except Exception as e:
                bad.append("%s: %s" % (rel, str(e).split("\n")[0]))
                continue
            if not isinstance(doc, dict):
                bad.append("%s: not a mapping" % rel)
                continue
            mdrel = re.sub(r"\.yaml$", ".md", rel)
            text, title, sym = render(rel, doc, mdrel)
            dst = os.path.join(new, mdrel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(text)
            section = rel.split("/", 1)[0] if "/" in rel else "(top)"
            index.append("%s\t%s\t%s\n" % (section, title.replace("\t", " "), mdrel))
            for name, kind, line in sym:
                syms.append("%s\t%s\trendered/%s\t%d\n" % (name, kind, mdrel, line))
    with open(os.path.join(new, "index.tsv"), "w", encoding="utf-8") as fh:
        fh.writelines(index)
    old = out + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(out):
        os.rename(out, old)
    os.rename(new, out)
    shutil.rmtree(old, ignore_errors=True)
    tmp = os.path.join(dt, ".symbols.tsv.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.writelines(syms)
    os.replace(tmp, os.path.join(dt, "symbols.tsv"))
    sys.stderr.write("dt_bindings_build: %d pages, %d symbols, %d skipped\n" % (len(index), len(syms), len(bad)))
    for b in bad[:20]:
        sys.stderr.write("  skipped %s\n" % b)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.stderr.write(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
