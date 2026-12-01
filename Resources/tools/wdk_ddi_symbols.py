#!/usr/bin/env python3
"""symbols.tsv for the Windows Driver Kit DDI reference clone
(github.com/MicrosoftDocs/windows-driver-docs-ddi, wdk-ddi-src/content/).

    wdk_ddi_symbols.py CLONE_DIR      writes CLONE_DIR/symbols.tsv (atomically)

Every reference page opens with YAML front matter whose UID names what it
documents, "UID: NF:wdm.IoCreateDevice": a prefix for the kind of item, then
header.Name. Each row is

    name<TAB>kind<TAB>path relative to CLONE_DIR<TAB>line

(line: the page's h1 when it has one, else the first line after the front
matter that writes the name)

(the layout :DocsSymbol reads from a downloaded version directory,
lua/config/docs/search.lua version_symbol_files: <vdir>/symbols.tsv), with
name = the part after the header ("IoCreateDevice"; a member UID such as
"NS:wdm._IRP" gives "_IRP", and its typedef name from api_name / the title
"IRP structure" as a second row when that differs) and kind wdk:<item>:

    NF function   NS structure   NE enumeration   NC callback   NI ioctl
    NN interface  NL class       NA macro         NP property   NM method
    NO object     ND driver      NT  type (other prefixes keep their code)

A header overview page (UID NA:wdm, no ".Name") is the header, kind
wdk:header ("wdm.h"). Pages without front matter or a UID are not names, and
a name the page's text does not contain is left out.
"""
import os
import re
import sys
import tempfile

KINDS = {"NF": "function", "NS": "structure", "NE": "enumeration", "NC": "callback",
         "NI": "ioctl", "NN": "interface", "NL": "class", "NA": "macro", "NP": "property",
         "NM": "method", "NO": "object", "ND": "driver", "NT": "type", "NU": "union"}


def front(text):
    if not text.startswith("---"):
        return None, 0
    end = text.find("\n---", 3)
    if end < 0:
        return None, 0
    fm = {}
    key = None
    for line in text[3:end].split("\n"):
        m = re.match(r"([A-Za-z0-9_.-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            fm[key] = m.group(2).strip()
        elif key and line.strip().startswith("- "):
            fm.setdefault(key + "[]", []).append(line.strip()[2:].strip())
    return fm, text.count("\n", 0, end + 4) + 1


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = os.path.abspath(sys.argv[1])
    content = os.path.join(root, "wdk-ddi-src", "content")
    rows, seen = [], set()
    for dirpath, dirs, files in os.walk(content):
        dirs.sort()
        for fn in sorted(files):
            if not fn.endswith(".md"):
                continue
            path = os.path.join(dirpath, fn)
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            fm, body_line = front(text)
            if not fm or not fm.get("UID"):
                continue
            uid = fm["UID"].strip().strip("'\"")
            m = re.match(r"([A-Z]{2}):([^.]+)(?:\.(.+))?$", uid)
            if not m:
                continue
            code, header, name = m.groups()
            lines = text.split("\n")
            h1 = next((i for i in range(body_line, len(lines)) if lines[i].startswith("# ")), None)
            line = (h1 + 1) if h1 is not None else 1
            rel = os.path.relpath(path, root)
            body = re.sub(r"\\(.)", r"\1", text[len("\n".join(lines[:body_line])):])
            names = []
            if name:
                kind = "wdk:" + KINDS.get(code, code.lower())
                names.append(name)
                for alt in fm.get("api_name[]", []) + fm.get("f1_keywords[]", [])[:1]:
                    alt = alt.split("/")[-1].strip()
                    if alt and re.fullmatch(r"[A-Za-z_]\w*", alt):
                        names.append(alt)
                t = re.match(r"([A-Za-z_]\w*) ", fm.get("title", ""))
                if t:
                    names.append(t.group(1))
            else:
                kind = "wdk:header"
                names.append(header + ".h")
            for nm in names:
                if (nm, rel) in seen or nm not in body:
                    continue
                seen.add((nm, rel))
                # the h1 when the page has one (header overviews), else the
                # first body line that writes the name (the pages open with
                # "## -description" and the summary sentence names the item)
                at = line if h1 is not None and nm in lines[h1] else next(
                    (i + 1 for i in range(body_line, len(lines)) if nm in lines[i].replace("\\", "")), line)
                rows.append("%s\t%s\t%s\t%d\n" % (nm, kind, rel, at))
    fd, tmp = tempfile.mkstemp(dir=root, suffix=".tsv")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.writelines(rows)
    os.replace(tmp, os.path.join(root, "symbols.tsv"))
    print("wdk-ddi: %d symbols" % len(rows))


if __name__ == "__main__":
    main()
