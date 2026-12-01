"""QEMU site symbols the objects.inv lacks: the members of every QAPI type,
command and event of the QMP / storage-daemon / guest-agent references.

    extra_symbols(built, version, known) -> [(name, kind, page.md, line)]

(the `sitesyms=qemu_sitesyms.py` opt of the qemu site recipe; docsbuild's
site_hook_symbols calls it from `update` and `resymbol`, nothing fetched).

The reference pages render each definition as a heading holding its
signature, then sections of bullets:

    #### `Object BlockDeviceStats (Since: 0.14)`
    **Members:**
    - **wr_latency_histogram** (`BlockLatencyHistogramInfo`, *optional*) - ...

Every bullet of a **Members:**, **Arguments:** (a command's arguments,
an event's data), **Values:** (an enum's values) or **Alternatives:**
section becomes two `qapi:member` rows at that bullet's line:
`BlockDeviceStats.wr_latency_histogram` and the bare `wr_latency_histogram`
(the search ranks a member after the definitions of the same name).
"""
import re

_HEAD = re.compile(r"^#{2,6} `(Object|Command|Event|Enum|Alternate|Union|Struct|Built-in type)\s+([\w-]+)")
_SECTION = re.compile(r"^\*\*([A-Z][A-Za-z ]*):\*\*\s*$")
_ITEM = re.compile(r"^- \*\*([\w-]+)\*\*")
_WANT = {"Members", "Arguments", "Values", "Alternatives"}


def extra_symbols(built, version=None, known=None):
    known = known or {}
    out = []
    for rel, (_anchors, md) in sorted(built.items()):
        if "QMP" not in md and "qapi" not in md.lower():
            continue
        page = rel[:-5] + ".md" if rel.endswith(".html") else rel
        owner, section = None, None
        for no, ln in enumerate(md.split("\n"), 1):
            m = _HEAD.match(ln)
            if m:
                owner, section = m.group(2), None
                continue
            if ln.startswith("#"):
                owner, section = None, None
                continue
            m = _SECTION.match(ln)
            if m:
                section = m.group(1)
                continue
            if not owner or section not in _WANT:
                continue
            m = _ITEM.match(ln)
            if m:
                member = m.group(1)
                out.append(("%s.%s" % (owner, member), "qapi:member", page, no))
                out.append((member, "qapi:member", page, no))
    return out
