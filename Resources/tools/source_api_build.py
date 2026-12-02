#!/usr/bin/env python3
"""Source API reference of a C project from the doc comments in its tree,
one markdown page per file, as a tree beside that version's built site
(QEMU: include/**/*.h + the -d log items; Linux: include/**/*.h + every .c
that exports symbols and carries kernel-doc):

    <data>/<project>/<tag>/api/<path>.md     qemu: api/hw/core/boards.h.md
                                             linux: api/include/linux/pm_runtime.h.md,
                                                    api/drivers/base/devres.c.md
    <data>/qemu/<tag>/api/log-items.md       the -d items (util/log.c)
    <data>/<project>/<tag>/api/index.tsv     section<TAB>title<TAB>path
    <data>/<project>/<tag>/api/symbols.tsv   name<TAB>kind<TAB>path<TAB>line

    source_api_build.py PROJECT TAG [TAG ...] [--dest DIR] [--force]

PROJECT is qemu, linux, or one of the C libraries read in the generic mode
("ext" in PROJECTS): libbpf (src/ installed headers), unicorn
(include/unicorn), capstone (include/capstone), keystone (include/keystone),
uefi (EDK II MdePkg/Include), xen (xen/include/public). That mode also takes
a plain "/* */" or "//" / "///" comment directly above a declaration as its
doc, reads doxygen tags (@brief, @param[in], @retval, @return, @code), Xen's
"` HYPERVISOR_x(...)" hypercall prototypes, lists every undocumented public
declaration (prototypes, typedefs, structs, enums and their enumerators,
macros) and indexes all of them in symbols.tsv.

The source is the :Src tree when it is there (<src>/<project>/<tag>), else a
sparse clone kept in docsbuild's HTML cache (repos/<project>-api/<tag>).

Why not scripts/kernel-doc -rst: QEMU's kernel-doc rejects the QEMU doc
style used by the types a board author needs most ("/** MachineClass: ...
@init: ..." above `struct MachineClass {`: "cannot understand function
prototype"), and both projects' doc blocks are read here the same way
instead. Every `/** ... */` block, kernel-doc style or QEMU style:
  * its name: "name: summary", "struct name - summary", "name() - summary",
    "DOC: title"; else the declaration that follows;
  * its heading (ruling 12): the declaration as ONE code span (a function's
    whole prototype on one line, `struct MachineClass`, `#define
    DEFINE_MACHINE(namestr, machine_initfn)`), then `[source](... #Lnn)`;
  * its body: the comment text, "@field: text" lines as a list, indented
    code as a fenced block; then the declaration itself in a ```c fence.
A header's structs and macros without a doc comment are listed after
("Declarations without a doc comment": TYPE_MACHINE, VMStateDescription,
PCI_DEVICE), so their names are found too. A file with no doc block gets no
page. Pages are written atomically; the index and symbols last.
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _oomguard  # noqa: E401,E402  (kill-first under OOM, TMPDIR on disk)
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docsbuild as d  # noqa: E402

PROJECTS = {
    "qemu": dict(
        label="QEMU", repo="https://gitlab.com/qemu-project/qemu.git",
        blob="https://gitlab.com/qemu-project/qemu/-/blob/%s/%s#L%d",
        sparse=["/include", "/util/log.c"], strip="include/", c_files=False, plain=True,
        # QOM type names some devices define only in their .c file
        # (TYPE_PCI_BRIDGE_DEV, TYPE_PXB_HOST): those trees are checked out
        # too and their "#define TYPE_*" lines indexed on one page
        c_type_dirs=["/hw", "/target", "/accel", "/backends", "/chardev", "/net", "/block",
                     "/system", "/migration", "/ui", "/audio", "/crypto", "/qom"]),
    "linux": dict(
        label="Linux", repo="https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git",
        blob="https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/%s?h=%s#n%d",
        sparse=["/include", "/kernel", "/mm", "/drivers/base", "/fs", "/lib", "/net/core", "/block"],
        strip="", c_files=True, plain=True,
        # arch/*/include/uapi headers get pages too, and linux_extras() adds
        # the names no header declares: tracepoints, syscalls, module
        # parameters, boot parameters, every EXPORT_SYMBOL
        uapi_arch=True, extras="linux", full_trees="~/Scratch/docs/linux-trees"),
    # ext: the generic C-library mode (plain "/*" and "//" / "///" doc
    # comments directly above a declaration, doxygen tags, every top-level
    # public declaration listed, enumerators indexed). qemu/linux keep the
    # kernel-doc behaviour above unchanged.
    "libbpf": dict(
        label="libbpf", repo="https://github.com/libbpf/libbpf.git",
        blob="https://github.com/libbpf/libbpf/blob/{tag}/{path}#L{line}",
        sparse=["/src"], marker="src", inc=["src"], strip="src/", c_files=False, ext=True,
        only="makefile_headers", line_docs=()),
    "unicorn": dict(
        label="Unicorn", repo="https://github.com/unicorn-engine/unicorn.git",
        blob="https://github.com/unicorn-engine/unicorn/blob/{tag}/{path}#L{line}",
        sparse=["/include"], marker="include", inc=["include/unicorn"], strip="include/",
        c_files=False, ext=True, line_docs=("//",)),
    "capstone": dict(
        label="Capstone", repo="https://github.com/capstone-engine/capstone.git",
        blob="https://github.com/capstone-engine/capstone/blob/{tag}/{path}#L{line}",
        sparse=["/include"], marker="include", inc=["include/capstone"], strip="include/",
        c_files=False, ext=True, line_docs=("///", "//")),
    "keystone": dict(
        label="Keystone", repo="https://github.com/keystone-engine/keystone.git",
        blob="https://github.com/keystone-engine/keystone/blob/{tag}/{path}#L{line}",
        sparse=["/include"], marker="include", inc=["include/keystone"], strip="include/",
        c_files=False, ext=True, line_docs=("//",)),
    "uefi": dict(
        label="EDK II MdePkg", repo="https://github.com/tianocore/edk2.git",
        blob="https://github.com/tianocore/edk2/blob/{tag}/{path}#L{line}",
        sparse=["/MdePkg/Include"], marker="MdePkg/Include", inc=["MdePkg/Include"],
        strip="MdePkg/Include/", c_files=False, ext=True, line_docs=("///",)),
    "xen": dict(
        label="Xen public headers", repo="https://github.com/xen-project/xen.git",
        blob="https://github.com/xen-project/xen/blob/{tag}/{path}#L{line}",
        sparse=["/xen/include/public"], marker="xen/include/public", inc=["xen/include/public"],
        strip="xen/include/public/", c_files=False, ext=True, line_docs=(), hypercalls=True),
}
P = PROJECTS["qemu"]
PROJ = "qemu"
# plain=True (qemu, linux): their headers' plain "/* */" comments directly
# above a declaration are docs too (include/qapi/error.h, the plugin API's
# "/* returns how many vcpus ... */"), and every public declaration of a
# header is listed, documented or not. Kernel-doc blocks read as before.
_CONVERTED = set()      # first lines of the blocks normalize() turned into docs


_PARAMS_NAME = re.compile(r"(\w+)\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"
                          r"(?:\s*(?:__\w+|[A-Z][A-Z0-9_]+)(?:\s*\((?:[^()]|\([^()]*\))*\))?)*\s*[;{]?\s*$")


def func_name(text):
    """The function a prototype declares: the name before the parameter
    list that ends it, not an attribute's (static __always_inline
    __alloc_size(1) void *kmalloc(size_t size, gfp_t flags) -> kmalloc)."""
    m = _PARAMS_NAME.search(text.split("{")[0].rstrip())
    return m.group(1) if m else None


def XD():
    """The declaration parsing of the generic mode (#if lines skipped,
    PACKED, export macros, function-pointer variables, long enums)."""
    return bool(P.get("ext") or P.get("plain"))


def BLOBURL(tag, path, line):
    if "{tag}" in P["blob"]:
        return P["blob"].format(tag=tag, path=path, line=line)
    if PROJ == "linux":
        return P["blob"] % (path, tag, line)
    return P["blob"] % (tag, path, line)


def clone(tag):
    # a full source tree the editor already has (:Src) is read in place
    marker = P.get("marker", "include")
    have = os.path.join(d.SRCROOT, PROJ, tag)
    if os.path.isdir(os.path.join(have, marker)):
        return have
    # a full worktree made for these sets (Linux: ~/Scratch/docs/linux-trees,
    # every release beside the :Src tree, sharing its objects) is read in place
    full = P.get("full_trees") and os.path.join(os.path.expanduser(P["full_trees"]), tag)
    if full and os.path.isdir(os.path.join(full, marker)):
        return full
    root = os.path.join(d.HTMLCACHE, "repos", PROJ + "-api")
    dest = os.path.join(root, tag)
    if os.path.isdir(os.path.join(dest, marker)):
        more = [x for x in P.get("c_type_dirs", []) if not os.path.isdir(dest + x)]
        if more:     # a checkout made before these trees were wanted
            subprocess.run(["git", "-C", dest, "sparse-checkout", "add"] + more, check=True)
        return dest
    os.makedirs(root, exist_ok=True)
    tmp = dest + ".tmp"
    subprocess.run(["rm", "-rf", tmp], check=True)
    # the picker lists some projects' tags without their "v" (Unicorn 2.1.4)
    for ref in ([tag, "v" + tag] if P.get("ext") and not tag.startswith("v") else [tag]):
        r = subprocess.run(["git", "-c", "core.autocrlf=false", "clone", "-q", "-n", "--depth=1",
                            "--filter=blob:none", "--branch", ref, P["repo"], tmp])
        if r.returncode == 0:
            break
        subprocess.run(["rm", "-rf", tmp], check=True)
    else:
        raise RuntimeError("could not clone %s at %s" % (P["repo"], tag))
    subprocess.run(["git", "-C", tmp, "sparse-checkout", "set", "--no-cone"] + P["sparse"]
                   + P.get("c_type_dirs", []), check=True)
    subprocess.run(["git", "-C", tmp, "checkout", "-q"], check=True)
    os.replace(tmp, dest)
    return dest


_NAME = re.compile(r"^(?:(struct|union|enum|typedef)\s+)?([A-Za-z_][\w]*)(\(\))?\s*(?::|\s-\s|\s-$)\s*(.*)$")


def comment_lines(block):
    out = []
    for ln in block.split("\n"):
        ln = re.sub(r"^\s*/\*\*+\s?", "", ln)
        ln = re.sub(r"\s*\*+/\s*$", "", ln)
        ln = re.sub(r"^\s*\*(?: |(?=\t)|$)" if P.get("plain") or P.get("ext") else r"^\s*\*(?: |$)", "", ln, count=1)
        out.append(ln.rstrip())
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def declaration(lines, i):
    """(declaration lines, kind, name) of the code after line i."""
    n = len(lines)
    while i < n and not lines[i].strip():
        i += 1
    if i >= n or lines[i].lstrip().startswith("/*"):
        return [], None, None, i
    ext = XD()
    if ext:
        # #pragma pack(1) / #if defined (...) between a comment and its code
        k = 0
        while i < n and k < 4 and re.match(r"^\s*#\s*(if|ifdef|ifndef|else|elif|endif|pragma)\b", lines[i]):
            i, k = i + 1, k + 1
        if i >= n or (lines[i].lstrip().startswith("#") and not lines[i].startswith("#define")) \
                or lines[i].lstrip().startswith(("/*", "//")) or not lines[i].strip():
            return [], None, None, i
    first = lines[i]
    agg = re.sub(r"\b(?:PACKED|__packed|GCC_PACKED)\s+", "", first.strip()) if ext else first.strip()
    if first.startswith("#define"):
        out = [first]
        j = i
        while out[-1].rstrip().endswith("\\") and j + 1 < n:
            j += 1
            out.append(lines[j])
        m = re.match(r"#define\s+(\w+)(\()?", first)
        return out, "c:macro", m.group(1) if m else None, i
    # struct/union/enum with a body: up to the brace that closes it
    head = " ".join(l.strip() for l in lines[i:i + 3])
    if ext:
        head = re.sub(r"\b(?:PACKED|__packed|GCC_PACKED)\s+", "", head)
    if re.match(r"(typedef\s+)?(struct|union|enum)\b[^;(]*\{", head) or \
            (re.match(r"(typedef\s+)?(struct|union|enum)\b[^;(]*$", agg) and i + 1 < n
             and lines[i + 1].strip().startswith("{")):
        depth, out, j = 0, [], i
        cap = 20000 if ext else 200     # capstone's x86_insn enum is 1,500 lines
        while j < n and len(out) < cap:
            out.append(lines[j])
            depth += lines[j].count("{") - lines[j].count("}")
            if depth <= 0 and "}" in lines[j]:
                break
            j += 1
        if len(out) >= cap:
            out.append("    /* ... */")
        kw = re.match(r"(?:typedef\s+)?(struct|union|enum)\s*(\w*)", agg) or \
            re.match(r"(?:typedef\s+)?(struct|union|enum)\s*(\w*)", head)
        tail = re.search(r"\}\s*(\w+)\s*;", out[-1])
        if ext and first.strip().startswith("typedef") and tail and \
                (not kw.group(2) or kw.group(2) != tail.group(1)):
            # typedef struct { ... } EFI_BOOT_SERVICES; / typedef struct _X {...} X;
            return out, "c:" + kw.group(1), tail.group(1), i
        name = (tail.group(1) if tail and kw.group(1) and first.strip().startswith("typedef") else None) \
            or kw.group(2) or (tail.group(1) if tail else None)
        return out, "c:" + kw.group(1), name, i
    # a prototype / typedef / variable: up to ';' or a body's '{'
    out, j = [], i
    while j < n and len(out) < 30:
        if ext and out and (lines[j].lstrip().startswith(("#", "/*", "//")) or not lines[j].strip()):
            return [], None, None, i     # not a declaration (text, a macro block)
        out.append(lines[j])
        if ";" in lines[j] or "{" in lines[j]:
            break
        j += 1
    text = " ".join(l.strip() for l in out)
    if ext:
        if ";" not in text and "{" not in text:
            return [], None, None, i
        # static long (* const bpf_map_update_elem)(...) = (void *) 2;
        if re.match(r"^[A-Za-z_]\w*\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*;?\s*$", text):
            return [], None, None, i     # a macro use (OBJECT_DECLARE_SIMPLE_TYPE(...)), not a definition
        first_paren = text.find("(")
        fp = re.search(r"\(\s*\*\s*(?:const\s+)?(\w+)\s*\)\s*\(", text)
        if fp and fp.start() == first_paren and not text.startswith("typedef"):
            return out, "c:function", fp.group(1), i
        pn = re.search(r"\(\s*(\w+)\s*\)\s*\(", text)     # bool (qemu_cond_timedwait)(...)
        if pn and pn.start() == first_paren and not text.startswith("typedef"):
            return out, "c:function", pn.group(1), i
        fn = func_name(text) if not text.startswith("typedef") and "=" not in text.split("(")[0] else None
        if fn and fn not in ("__attribute__",):
            return out, "c:function", fn, i
        if re.match(r"^(struct|union|enum)\s+\w+\s*;", text):
            return out, "c:" + text.split()[0], re.match(r"^\w+\s+(\w+)", text).group(1), i
    if "{" in out[-1] and ";" not in text.split("{")[0]:
        out[-1] = out[-1].split("{")[0].rstrip()
        text = " ".join(l.strip() for l in out)
    if text.startswith("typedef"):
        m = re.search(r"(\w+)\s*(?:\)\s*\(.*\))?\s*;?\s*$", text.rstrip(";"))
        mm = re.search(r"\(\s*(?:\w+\s+)*\*\s*(\w+)\s*\)" if ext else r"\(\s*\*\s*(\w+)\s*\)", text)
        return out, "c:type", (mm.group(1) if mm else (m.group(1) if m else None)), i
    m = re.search(r"(\w+)\s*\(", text)
    if m and not text.startswith(("extern ", "static const", "const ")) or (m and "(" in text.split("=")[0]):
        return out, "c:function", m.group(1), i
    m = re.search(r"(\w+)\s*(?:\[[^\]]*\])?\s*(?:=.*)?;", text)
    return out, "c:var", m.group(1) if m else None, i


# ── the generic C-library mode (PROJECTS[...]["ext"]) ─────────────────────
# Export / calling-convention macros dropped from a heading's signature (the
# ```c fence keeps the declaration exactly as written).
_EXPORT = re.compile(r"\b(?:LIBBPF_API|LIBBPF_DEPRECATED\w*\s*\((?:[^()]|\([^()]*\))*\)|UNICORN_EXPORT|"
                     r"UNICORN_DEPRECATED|CAPSTONE_EXPORT|CAPSTONE_API|CAPSTONE_DEPRECATED|"
                     r"KEYSTONE_EXPORT|QEMU_PLUGIN_API)\s*")


def clean_sig(sig):
    if not XD():
        return sig
    sig = re.sub(r"\s+", " ", _EXPORT.sub("", sig)).replace("( ", "(").replace(" )", ")").strip()
    return re.sub(r" \* (?=\w)", " *", sig)


def scan_state(lines):
    """Per line: (brace depth, inside a /* comment) at the start of the line.
    `extern "C" {` does not count as a level; depth never goes below 0."""
    depth, incom, out = 0, False, []
    for ln in lines:
        out.append((depth, incom))
        i, n = 0, len(ln)
        skip_brace = bool(re.match(r'\s*extern\s+"C"', ln))
        while i < n:
            c = ln[i]
            if incom:
                if ln.startswith("*/", i):
                    incom, i = False, i + 2
                    continue
                i += 1
                continue
            if ln.startswith("/*", i):
                incom, i = True, i + 2
                continue
            if ln.startswith("//", i):
                break
            if c in "\"'":
                j = i + 1
                while j < n and ln[j] != c:
                    j += 2 if ln[j] == "\\" else 1
                i = j + 1
                continue
            if c == "{" and not skip_brace:
                depth += 1
            elif c == "}":
                depth = max(0, depth - 1)
            i += 1
    return out


_DECL_START = re.compile(r"^(?:#define\s|typedef\b|struct\b|union\b|enum\b|[A-Za-z_])")


def _is_decl_start(ln):
    return bool(_DECL_START.match(ln)) and not re.match(r'^(?:extern\s+"C"|#)', ln) or ln.startswith("#define")


def normalize(lines):
    """A copy of the lines (same count, so source links stay right) where the
    doc comments this project writes become "/** */" blocks header_page
    reads: a column-0 "/* ... */" block directly above a declaration (or, in
    Xen, holding a "` HYPERVISOR_x(...)" prototype), a run of column-0 "//" /
    "///" lines directly above a declaration. "/**" blocks inside a struct or
    enum body (member comments) are left out."""
    st = scan_state(lines)
    out = list(lines)
    n = len(lines)
    line_docs = tuple(sorted(P.get("line_docs") or (), key=len, reverse=True))
    i = 0
    while i < n:
        ln = lines[i]
        depth, incom = st[i]
        if incom:
            i += 1
            continue
        if ln.startswith("/*") and depth == 0:
            j = i
            while j < n and "*/" not in lines[j][(2 if j == i else 0):]:
                j += 1
            if j >= n:
                break
            nxt = lines[j + 1] if j + 1 < n else ""
            hyper = P.get("hypercalls") and any(re.match(r"^\s*\*?\s*`\s.*\bHYPERVISOR_\w+\s*\(", x)
                                                for x in lines[i:j + 1])
            marker = P.get("hypercalls") and not hyper and re.match(r"^/\*+\s*`", ln)   # "/* ` enum x { */"
            if not ln.startswith("/**") and not marker and (hyper or (_is_decl_start(nxt) and not
                                                       re.match(r"^\s*/\*.*\*/\s*\S", ln))):
                out[i] = "/**" + ln[2:] if ln[2:3] in ("", " ", "\t", "\n") else "/** " + ln[2:]
                _CONVERTED.add(i)
            i = j + 1
            continue
        if re.match(r"^\s*/\*\*", ln) and depth > 0:      # a member's doc: part of the struct, not an item
            out[i] = ln.replace("/**", "/* ", 1)
        pre = None
        if depth == 0:
            for p in line_docs:     # longest first: "///" before "//"
                if ln.startswith(p) and (p != "//" or not ln.startswith("///")):
                    pre = p
                    break
        if pre:
            j = i
            while j + 1 < n and lines[j + 1].startswith(pre) and (pre != "//" or not lines[j + 1].startswith("///")):
                j += 1
            nxt = lines[j + 1] if j + 1 < n else ""
            if _is_decl_start(nxt):
                for k in range(i, j + 1):
                    txt = lines[k][len(pre):].replace("*/", "* /")
                    out[k] = (" *" if k > i else "/**") + txt
                _CONVERTED.add(i)
                out[j] = out[j] + " */"
            i = j + 1
            continue
        i += 1
    return out


def doxy(cl):
    """Doxygen tags (@brief, @param[in] x, @retval V, @return, @note, @code)
    -> the "@name: text" items and "Returns:" sections body_md reads; the
    comment's common indentation removed; an EDK II "@file" block loses its
    copyright and licence lines."""
    ind = [len(l) - len(l.lstrip(" ")) for l in cl[1:] if l.strip() and not l.startswith("\t")]
    cut = min(ind) if ind else 0
    first = cl[0].lstrip() if cl else ""
    rows = [first] + [l[cut:] if l[:cut].strip() == "" else l.lstrip(" ") for l in cl[1:]]
    out, in_code, retval = [], False, False
    for ln in rows:
        t = ln.strip()
        if in_code:
            if re.match(r"^[@\\]endcode\b(?!:)", t):
                in_code = False
                out.append("")
            else:
                out.append("    " + ln)
            continue
        if re.match(r"^[@\\]code(?:\{[^}]*\})?\s*$", t):     # not "@code: the buffer" (a parameter)
            in_code = True
            out.append("")
            continue
        if re.match(r"^(Copyright\b|\(C\) Copyright|Portions? [Cc]opyright|SPDX-License-Identifier)", t):
            continue
        if re.match(r"^[@\\](file|ingroup|defgroup|addtogroup|internal)\b(?!:)", t) or t in ("@{", "@}"):
            t = re.sub(r"^[@\\](file|ingroup\s+\S+|defgroup\s+\S+|addtogroup\s+\S+|internal|\{|\})\s*", "", t)
            if not t:
                continue
            ln = t
        m = re.match(r"^[@\\]brief\b(?!:)\s*(.*)$", t)
        if m:
            out.append(m.group(1))
            continue
        m = re.match(r"^[@\\]param\s*(?:\[([^\]]*)\])?\s+(\w+|\.\.\.)\s*:?\s*(.*)$", t)
        if m:
            retval = False
            out.append("@%s: %s%s" % (m.group(2), ("[%s] " % re.sub(r"\s+", "", m.group(1))) if m.group(1) else "", m.group(3)))
            continue
        m = re.match(r"^[@\\]retval\s+(\S+)\s*(.*)$", t)
        if m:
            if not retval:
                out.append("Returns:")
                retval = True
            out.append("@%s: %s" % (m.group(1), m.group(2)))
            continue
        m = re.match(r"^[@\\]returns?\b:?\s*(.*)$", t)
        if m:
            out.append("Returns: " + m.group(1))
            continue
        m = re.match(r"^[@\\](note|warning|deprecated|since|see|sa|todo|attention|remark)\b:?\s*(.*)$", t)
        if m:
            word = {"sa": "See also", "see": "See also"}.get(m.group(1), m.group(1).capitalize())
            out.append("%s: %s" % (word, m.group(2)))
            continue
        m = re.match(r"^[@\\]par\s+(.*)$", t)
        if m:
            out.append(m.group(1).rstrip(":") + ":")
            continue
        if not t:
            retval = False
        out.append(rst_unescape(ln))
    return doxy_html(out)


_CDECL = re.compile(r"^[\w\s]+\(\s*\\?\*\s*\w+\s*\)\s*\(.*\)\s*;?$")


def rst_unescape(ln):
    """Comments generated from reStructuredText (libbpf's bpf_helper_defs.h,
    from the kernel's uapi bpf.h) keep RST's escapes: "\\ " (no-space
    separator) goes, "\\|" is a plain "|" outside a table, and a C prototype
    written with "\\*" in the prose becomes a code span of what it says."""
    if "\\" not in ln or len(ln) - len(ln.lstrip()) >= 4:   # (body_md: 4+ = code)
        return ln
    ind = ln[:len(ln) - len(ln.lstrip())]
    t = ln.strip()
    if "\\*" in t and _CDECL.match(t.replace("\\*", "*")):
        return ind + "`%s`" % t.replace("\\*", "*")
    t = re.sub(r"(?<=\S)\\ ", "", t)
    t = re.sub(r"\*\*(\w+)\*\*\\\*", r"`\1*`", t)      # **BPF_LWT_ENCAP_SEG6**\* -> `BPF_LWT_ENCAP_SEG6*`
    if not t.startswith("|"):
        t = t.replace("\\|", "|")
    return ind + t


def _cells(row):
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip().replace("|", "\\|")
            for c in re.findall(r"<t[hd][^>]*>(.*?)(?=<t[hd]|</tr>|$)", row, re.S | re.I)]


def doxy_html(rows):
    """The doxygen HTML EDK II comments use -> markdown: <b>/<i>/<code>,
    <br>, <p>, and <table> rows -> a pipe table."""
    out, i = [], 0
    while i < len(rows):
        ln = rows[i]
        if re.match(r"^\s*<table\b", ln, re.I):
            j, buf = i, []
            while j < len(rows) and not re.search(r"</table>", rows[j], re.I):
                buf.append(rows[j])
                j += 1
            if j < len(rows):
                buf.append(rows[j])
            trs = re.findall(r"<tr[^>]*>(.*?)(?:</tr>|(?=<tr)|$)", " ".join(buf), re.S | re.I)
            table = [_cells(r) for r in trs]
            table = [r for r in table if r]
            if table:
                w = max(len(r) for r in table)
                table = [r + [""] * (w - len(r)) for r in table]
                head = table[0] if re.search(r"<th", " ".join(buf), re.I) else [""] * w
                body = table[1:] if head is table[0] else table
                out += ["", "| " + " | ".join(head) + " |", "|" + "---|" * w]
                out += ["| " + " | ".join(r) + " |" for r in body] + [""]
            i = j + 1
            continue
        ln = re.sub(r"<\s*br\s*/?\s*>\s*$", "", ln, flags=re.I)
        ln = re.sub(r"<\s*br\s*/?\s*>", " ", ln, flags=re.I)
        ln = re.sub(r"</?p\s*/?>", "", ln, flags=re.I)
        ln = re.sub(r"<b>(.*?)</b>", lambda m: "**%s**" % m.group(1).strip() if m.group(1).strip() else "", ln, flags=re.I)
        ln = re.sub(r"<(?:i|em)>(.*?)</(?:i|em)>", r"*\1*", ln, flags=re.I)
        ln = re.sub(r"<(?:code|tt)>(.*?)</(?:code|tt)>", r"`\1`", ln, flags=re.I)
        out.append(ln.rstrip())
        i += 1
    return out


_EMPTY_LINK = re.compile(r"\[[^\]\n]*\]\(\s*#?\s*\)")


def no_empty_links(ln):
    """Comment text like "pr_err[_once/_ratelimited]()" or
    "schedule[_delayed]_work[_on]()" reads in markdown as a link with an
    empty target: the whole token becomes a code span instead (outside the
    code spans the line already has)."""
    if "](" not in ln:
        return ln
    parts = re.split(r"(`+[^`]*`+)", ln)
    for k in range(0, len(parts), 2):
        seg = parts[k]
        if not _EMPTY_LINK.search(seg):
            continue

        def tok(m):
            t = m.group(0)
            core = t.rstrip(".,;:!?")
            return "`%s`%s" % (core.replace("`", "'"), t[len(core):])
        seg = re.sub(r"[^\s`]*\[[^\]\n]*\]\(\s*#?\s*\)[^\s`]*", tok, seg)
        parts[k] = seg
    return "".join(parts)


def unescape_prose(text):
    """md_unescape (ruling 13, the lint's own judge): escapes in prose that
    markdown does not need are dropped, an escaped identifier token
    (`\\*ptr`) becomes a code span. Same line count, so symbol lines hold."""
    try:
        import md_unescape as U
    except ImportError:
        return text
    lines = text.split("\n")
    if "\\" not in text or not any("\\" in ln and not U._code_like(ln) and U._edit_line(ln, aggressive=True) != ln
                                   for ln in lines):
        return text
    try:
        new, k = U.unescape(text)
    except Exception:
        return text
    return new if k and new.count("\n") == text.count("\n") else text


def tidy(md, where=None):
    """Prose lines lose trailing blanks and blank runs become one blank line
    (fenced code is left byte-exact). `where` (a list) receives, for each
    input line, its 1-based line in the output, for remapping symbols."""
    out, fence = [], None
    for ln in md.split("\n"):
        m = re.match(r"^(`{3,})", ln)
        if m and (fence is None or m.group(1) == fence):
            fence = None if fence else m.group(1)
            out.append(ln)
        elif not fence and not ln.strip() and out and not out[-1].strip():
            pass
        else:
            out.append(ln if fence else no_empty_links(ln.rstrip()))
        if where is not None:
            where.append(max(1, len(out)))
    return "\n".join(out)


_EXAMPLE_HEAD = re.compile(r"(example|usage|e\.g\.|for instance|such as|like this|as follows|follows|e\.g)\W*:?:\s*$", re.I)
_CODE_LINE = re.compile(r"(;\s*(/\*.*\*/|//.*)?$|\{\s*$|^\s*\}|^\s*#\s*(define|include|if|endif)\b"
                        r"|^\s*[\w.>*-]+\s*(=|\+=|-=|\|=)\s*\S|^\s*[A-Za-z_][\w.>-]*\s*\(.*\)\s*[;,]?\s*$)")


_STRONG_CODE = re.compile(r";\s*(/\*.*\*/|//.*)?$|\{\s*$|^\s*\}\s*;?\s*$|^\s*#\s*(define|include)\b")


_RST_DIRECTIVE = re.compile(r"^\s*\.\.\s+[\w:-]+::")


def _indent(ln):
    return len(ln.expandtabs(8)) - len(ln.expandtabs(8).lstrip())


def code_examples(cl):
    """Code a doc comment shows as plain lines: the lines after an
    "Example:" / "Usage:" / "e.g.:" / "...::" header that are indented
    deeper than it or read as code (end in ; { }, an assignment, a call), and
    any run of two or more code-looking lines -> a ```c fence, byte-exact
    (aml_scope("\\_SB") keeps its backslashes). Lines already in a fence,
    and @param items, are left alone."""
    out, i, n = [], 0, len(cl)
    fence = None
    while i < n:
        ln = cl[i]
        mf = re.match(r"^\s*(`{3,})", ln)
        if mf and (fence is None or mf.group(1) == fence):
            fence = None if fence else mf.group(1)
            out.append(ln)
            i += 1
            continue
        if fence:
            out.append(ln)
            i += 1
            continue
        t = ln.strip()
        # DocBook in QEMU comments: <example> <title>x</title>
        # <programlisting> code </programlisting> </example>
        if t in ("<example>", "</example>"):
            i += 1
            continue
        if re.match(r"^\.\.\s+[\w:-]+::", t):
            # an RST directive (.. code-block:: c): rst_blocks renders it
            # and its indented body, which is left exactly as it is here
            dbase = _indent(ln)
            out.append(ln)
            i += 1
            while i < n and (not cl[i].strip() or _indent(cl[i]) > dbase):
                out.append(cl[i])
                i += 1
            continue
        mt = re.match(r"^<title>(.*)</title>$", t)
        if mt:
            out.append("*%s*" % mt.group(1).strip())
            i += 1
            continue
        mc = re.match(r"^[@\\]code(?:\{\.?(\w+)\})?\s*$", t)
        if mc:
            # doxygen @code{.c} ... @endcode: verbatim, in its language
            j, body = i + 1, []
            while j < n and not re.match(r"^\s*[@\\]endcode\b", cl[j]):
                body.append(cl[j])
                j += 1
            j = min(j + 1, n)
            while body and not body[0].strip():
                body.pop(0)
            while body and not body[-1].strip():
                body.pop()
            cut = min([_indent(b) for b in body if b.strip()] or [0])
            body = [b.expandtabs(8)[cut:] if b.strip() else "" for b in body]
            f = "```"
            while f in "\n".join(body):
                f += "`"
            lang = {"cpp": "cpp", "c++": "cpp", "py": "python", "sh": "sh"}.get((mc.group(1) or "c").lower(),
                                                                              (mc.group(1) or "c").lower())
            if out and out[-1].strip():
                out.append("")
            out += [f + lang] + body + [f, ""]
            i = j
            continue
        if t == "<programlisting>" or t.startswith("<programlisting>"):
            j, body = i + 1, []
            first = t[len("<programlisting>"):]
            if first.strip():
                body.append(first)
            while j < n and "</programlisting>" not in cl[j]:
                body.append(cl[j])
                j += 1
            if j < n:
                last = cl[j].split("</programlisting>")[0]
                if last.strip():
                    body.append(last)
                j += 1
            while body and not body[0].strip():
                body.pop(0)
            while body and not body[-1].strip():
                body.pop()
            cut = min([_indent(b) for b in body if b.strip()] or [0])
            body = [b.expandtabs(8)[cut:] if b.strip() else "" for b in body]
            f = "```"
            while f in "\n".join(body):
                f += "`"
            if out and out[-1].strip():
                out.append("")
            out += [f + "c"] + body + [f, ""]
            i = j
            continue
        head = t and (t.endswith("::") or (t.endswith(":") and _EXAMPLE_HEAD.search(t))) \
            and not re.match(r"^[@#]?[\w.]+\s*:\s*$", t) and not re.match(r"^\.\.\s+[\w:-]+::", t)
        base = _indent(ln)
        j, block = i + 1, []
        if head:
            while j < n:
                x = cl[j]
                if not x.strip():
                    block.append(x)
                    j += 1
                    continue
                if (_indent(x) > base or _CODE_LINE.search(x)) and not re.match(r"^\s*@\w+\s*:", x) \
                        and not x.strip().startswith("```") and not _RST_DIRECTIVE.match(x):
                    block.append(x)
                    j += 1
                    continue
                break
        elif _indent(ln) >= 2 and t and (not out or not out[-1].strip() or out[-1].rstrip().endswith(":")) \
                and not re.match(r"^\s*[@-]", ln) and not (out and re.match(r"^\s*[@#][\w.\[\]-]+\s*:", out[-1])):
            # an indented block (the comment's own indentation is gone):
            # the whole run, blank lines inside it included
            head = True
            j = i
            while j < n and (not cl[j].strip() or _indent(cl[j]) >= 2) and not cl[j].strip().startswith("```") \
                    and not _RST_DIRECTIVE.match(cl[j]):
                block.append(cl[j])
                j += 1
            if not any(_CODE_LINE.search(b) for b in block if b.strip()):
                block = []
            elif block:
                ln = None
        elif _CODE_LINE.search(ln) and re.search(r"[(=;{}]", ln) and not re.match(r"^\s*[@-]", ln) \
                and len(ln.split()) <= 16:
            # unindented code: a run of code-like lines, continuation lines
            # ("int flags," / "{"), and blank lines between two code lines
            j = i
            while j < n:
                x = cl[j]
                if not x.strip():
                    k = j
                    while k < n and not cl[k].strip():
                        k += 1
                    if k < n and (_CODE_LINE.search(cl[k]) or _indent(cl[k]) >= 2 or re.search(r"[,({]\s*$", cl[k])) \
                            and not re.match(r"^\s*[@-]", cl[k]) and len(cl[k].split()) <= 16:
                        block += cl[j:k]
                        j = k
                        continue
                    break
                if re.match(r"^\s*[@-]", x) or x.strip().startswith("```") or len(x.split()) > 16 \
                        or _RST_DIRECTIVE.match(x):
                    break
                if _CODE_LINE.search(x) or _indent(x) >= 2 or (block and re.search(r"[,(|&+]\s*$", block[-1])):
                    block.append(x)
                    j += 1
                    continue
                break
            if len([b_ for b_ in block if b_.strip()]) < 2:
                block = []
            head = bool(block)
            ln = None
        while block and not block[-1].strip():
            block.pop()
            j -= 1
        # code, not an indented list of prose: at least one line that can
        # only be C (ends in ; { }, a #define), most lines code-like
        nb = [b for b in block if b.strip()]
        if nb and (not any(_STRONG_CODE.search(b) for b in nb)
                   or sum(1 for b in nb if _CODE_LINE.search(b)) * 2 < len(nb)):
            block = []
        if not block or not any(b.strip() for b in block):
            out.append(cl[i])
            head = False
            i += 1
            continue
        if head and ln is not None:
            out.append(ln[:len(ln) - len(ln.lstrip())] + t[:-1] if t.endswith("::") else ln)
            body = block
        elif head:
            body = block
        else:
            body = block
        cut = min(_indent(b) for b in body if b.strip())
        body = [b.expandtabs(8)[cut:] if b.strip() else "" for b in body]
        f = "```"
        while f in "\n".join(body):
            f += "`"
        if out and out[-1].strip():
            out.append("")
        out += [f + "c"] + body + [f, ""]
        i = j if head else j
    return out


def rst_blocks(cl):
    """The reStructuredText directives kernel-doc comments carry:
    ".. code-block:: c" (+ ":caption: x" and the indented code) -> a
    caption line and a fenced block; ".. note::" / ".. warning::" -> a bold
    label and their (dedented) text."""
    out, i, n = [], 0, len(cl)
    while i < n:
        ln = cl[i]
        m = re.match(r"^\s*\.\.\s+(code-block|code|sourcecode)::\s*(\w*)\s*$", ln)
        mn = re.match(r"^\s*\.\.\s+(note|warning|important|tip|caution|attention|hint|seealso)::?\s*(.*)$", ln)
        md_ = re.match(r"^\s*\.\.\s+c:(\w+)::\s*(.+)$", ln)     # .. c:macro:: NAME
        fig = re.match(r"^\s*\.\.\s+(?:kernel-figure|figure|image|kernel-render)::\s*(.*)$", ln)
        other = re.match(r"^\s*\.\.\s+[\w:-]+::", ln)
        under = i + 1 < n and ln.strip() and not ln.lstrip().startswith(("@", "-", "*")) and "|" not in ln and \
            re.match(r"^\s*([=~^\"'`#*+-])\1{2,}\s*$", cl[i + 1]) and \
            len(cl[i + 1].strip()) >= len(ln.strip()) - 1
        if under:            # an RST section title: Title / ~~~~~ (a "~~~" line is a fence in markdown)
            if out and out[-1].strip():
                out.append("")
            out += ["**%s**" % ln.strip(), ""]
            i += 2
            continue
        if fig:
            out.append("*Figure:* `%s`" % fig.group(1).strip())
            i += 1
            while i < n and re.match(r"^\s*:[\w-]+:", cl[i]):
                i += 1
            continue
        if other and not (m or mn or md_):
            i += 1       # a directive with no reading of its own (.. kernel-doc::, .. only::)
            while i < n and re.match(r"^\s*:[\w-]+:", cl[i]):
                i += 1
            continue
        if md_:
            if out and out[-1].strip():
                out.append("")
            out.append("`%s`" % md_.group(2).strip().replace("`", "'"))
            i += 1
            continue
        if not (m or mn):
            out.append(ln)
            i += 1
            continue
        base = _indent(ln)      # tabs count as 8 (a tab-indented body under a 3-space directive)
        j, caption = i + 1, None
        while j < n and re.match(r"^\s*:[\w-]+:", cl[j]):
            mc = re.match(r"^\s*:caption:\s*(.*)$", cl[j])
            if mc:
                caption = mc.group(1).strip()
            j += 1
        body = []
        while j < n and (not cl[j].strip() or _indent(cl[j]) > base):
            body.append(cl[j])
            j += 1
        while body and not body[-1].strip():
            j -= 1
            body.pop()
        while body and not body[0].strip():
            body.pop(0)
        ind = min([_indent(b) for b in body if b.strip()] or [0])
        body = [b.expandtabs(8)[ind:] for b in body]
        if m:
            if out and out[-1].strip():
                out.append("")
            if caption:
                out += ["*%s*" % caption, ""]
            fence = "```"
            while fence in "\n".join(body):
                fence += "`"
            out += [fence + (m.group(2) or "c")] + body + [fence, ""]
        else:
            label = {"seealso": "See also"}.get(mn.group(1), mn.group(1).capitalize())
            if out and out[-1].strip():
                out.append("")
            out.append(("**%s:** %s" % (label, mn.group(2).strip())).rstrip())
            out += body + [""]
        i = j
    return [plain_prose(x) for x in out] if not any(x.startswith("```") for x in out) else \
        _prose_outside_fences(out)


def _prose_outside_fences(cl):
    out, fence = [], None
    for x in cl:
        mf = re.match(r"^(`{3,})", x)
        if mf and (fence is None or mf.group(1) == fence) and re.match(r"^`{3,}\w*\s*$", x):
            fence = None if fence else mf.group(1)
            out.append(x)
            continue
        out.append(x if fence else plain_prose(x))
    return out


def plain_prose(ln):
    """A kernel-doc prose line: RST's escapes of characters markdown does
    not need (\\( \\) \\_ \\[ \\] \\. \\# \\-), RST's "\\ " separator and
    ``literal`` -> plain text / a code span; %NAME_\\* -> `%NAME_*`."""
    if "\\" not in ln and "``" not in ln and "|" not in ln:
        return ln
    if len(ln) - len(ln.lstrip()) >= 4 and not ln.lstrip().startswith(("@", "-")):
        return ln     # indented code
    if not re.match(r"^\s*`{3,}\w*\s*$", ln):
        ln = re.sub(r"(?<!`)(`{2,3})([^`\n]+?)\1(?!`)", lambda m: "`%s`" % m.group(2), ln)
    ln = rst_unescape(ln) if "\\" in ln else ln
    ln = re.sub(r"(?<![\w`])([%&@]?[A-Za-z_][\w.]*)\\\*(?![\w*])", r"`\1*`", ln)
    ln = re.sub(r"\\\*`([^`]+)`", r"`*\1`", ln)               # \*``_DRIVE_*`` -> `*_DRIVE_*`
    ln = re.sub(r"(\w+)\\`([^`]+)`", r"`\1\2`", ln)            # DRM_FORMAT\``_*`` -> `DRM_FORMAT_*`
    if ln.count("|") == 2:
        ln = re.sub(r"(?<![|\w])\|(\w+)\|(?![|\w])", r"`\1`", ln)  # RST |substitution|
    ln = re.sub(r"\\([()_\[\].])", r"\1", ln)
    ln = re.sub(r"\\\*([A-Za-z_&][\w.>-]*\w)", r"`*\1`", ln)      # \*src1p -> `*src1p`
    ln = re.sub(r"(?<=\S)\\#|(?<=\s)\\#", "#", ln)
    ln = re.sub(r"\\-(?=\S)", "-", ln)
    return ln


def members(decl):
    """(member name, index into decl) of a struct/union declaration: every
    field at any depth (an anonymous inner struct's fields belong to the
    outer one), a function pointer by its name, "int a, b;" as two."""
    out, depth, buf, start, span_end = [], 0, "", None, None

    def line_of(name, a, b):
        for j in range(a, b + 1):
            if re.search(r"\b%s\b" % re.escape(name), re.sub(r"/\*.*?\*/|//.*$", "", decl[j])):
                return j
        return a
    for k, ln in enumerate(decl):
        code = re.sub(r"//.*$", "", re.sub(r"/\*.*?\*/", "", ln))
        t = code.strip()
        if k == 0 or t.startswith("#") or not t:
            depth += code.count("{") - code.count("}")
            continue
        if depth >= 1 and not t.startswith(("/*", "*")):
            if buf == "":
                start = k
            buf += " " + t
            span_end = k
            if ";" in t:
                stmt = buf.strip()
                buf = ""
                closing = re.search(r"\}\s*([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*;\s*$", stmt)
                macro = re.match(r"^[A-Z][A-Z0-9_]*\s*\(\s*([A-Za-z_]\w*)\s*,.*\)\s*;$", stmt)
                if closing and (stmt.startswith("}") or "{" in stmt):
                    out.append((closing.group(1), k if stmt.startswith("}") else start))  # } named;
                elif macro:
                    out.append((macro.group(1), start))     # DECLARE_BITMAP(categories, N);
                elif not re.match(r"^(struct|union|enum)\b[^;{]*\{", stmt) and not stmt.startswith("}"):
                    fp = re.search(r"\(\s*\*\s*(?:const\s+)?(\w+)\s*\)\s*\(", stmt)
                    if fp:
                        out.append((fp.group(1), start))
                    else:
                        body = re.sub(r"\[[^\]]*\]|:\s*\w+|=[^,;]*|__attribute__\s*\(\(.*?\)\)|\b__\w+(\([^)]*\))?",
                                      "", stmt.rstrip(";"))
                        parts = body.split(",")
                        for j, part in enumerate(parts):
                            m = re.search(r"([A-Za-z_]\w*)\s*$", part.strip())
                            if m and (j > 0 or len(part.split()) > 1 or "*" in part):
                                out.append((m.group(1), line_of(m.group(1), start, span_end)))
            elif "{" in t:
                buf = ""
        depth += code.count("{") - code.count("}")
        if depth <= 0:
            break
    return out


def qom_types_page(root, tag):
    """QEMU: "#define TYPE_X ..." lines of the .c files (QOM type names
    some devices define only there) -> (page, symbols)."""
    rows = []
    for top in P.get("c_type_dirs", []):
        for dp, dn, fns in os.walk(root + top):
            dn.sort()
            for f in sorted(fns):
                if not f.endswith((".c", ".h")):
                    continue
                path = os.path.join(dp, f)
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        for no, ln in enumerate(fh, 1):
                            m = re.match(r"^#define\s+((?:TYPE|DEFINE_PROP|VMSTATE)_\w+)(\([^)]*\))?\s*(.*?)\s*\\?\s*$", ln)
                            if m:
                                rows.append((m.group(1) + (m.group(2) or ""), m.group(3) if m.group(1).startswith("TYPE_") else "",
                                             os.path.relpath(path, root), no))
                except OSError:
                    continue
    if not rows:
        return None
    md = ["# QOM types and macros outside include/", "",
          "QEMU %s · `#define TYPE_*`, `DEFINE_PROP_*` and `VMSTATE_*` in the .c and private .h "
          "files of hw/, target/, accel/, ...: device and machine types and per-target macros with "
          "no public header." % tag, ""]
    syms = []
    for name, val, rel, no in rows:
        md.append("## `#define %s %s`" % (name, val.replace("`", "'")) if val else "## `#define %s`" % name)
        syms.append((name.split("(")[0], "c:macro", len(md)))
        md += ["", "[source](%s) · `%s`" % (BLOBURL(tag, rel, no), rel), ""]
    return "\n".join(md).rstrip() + "\n", syms


_ENUMERATOR = re.compile(r"^\s*([A-Za-z_]\w*)\s*(?:=|,|$|//|/\*)")


def enumerators(decl):
    """(name, index into decl) of each enumerator of an enum declaration."""
    out, depth = [], 0
    for k, ln in enumerate(decl):
        first = depth == 0 and "{" in ln and (P.get("ext") or P.get("plain"))   # "enum x { A, B,"
        if (depth == 1 or first) and (P.get("ext") or P.get("plain")) and not ln.lstrip().startswith("#"):
            if True:
                # every NAME[ = value] of a comma list on the line
                # ("UC_X86_REG_FPSW, UC_X86_REG_FS, UC_X86_REG_GS,")
                code = re.sub(r"/\*.*?\*/|//.*$", "", ln).split("{")[-1].split("}")[0]
                parts, cur, par = [], "", 0
                for ch in code:
                    if ch in "([":
                        par += 1
                    elif ch in ")]":
                        par -= 1
                    if ch == "," and par == 0:
                        parts.append(cur)
                        cur = ""
                    else:
                        cur += ch
                parts.append(cur)
                for part in parts:
                    m = re.match(r"^\s*([A-Za-z_]\w*)\s*(?:=.*)?$", part)
                    if m and part.strip():
                        out.append((m.group(1), k))
        elif depth == 1 and not ln.lstrip().startswith(("#", "//", "/*", "*")):
            m = _ENUMERATOR.match(ln)
            if m:
                out.append((m.group(1), k))
        depth += ln.count("{") - ln.count("}")
    return out


def hypercall(cl):
    """Xen: ([("enum neg_errnoval HYPERVISOR_x(args)", "HYPERVISOR_x"), ...],
    other lines) from a comment that states hypercall prototypes on "` "
    lines (a group of them ends at a bare "`" or a line without one)."""
    protos, rest, cur = [], [], []

    def flush():
        if cur:
            text = re.sub(r"\s+", " ", " ".join(cur)).rstrip(";").strip()
            mm = re.search(r"\b(HYPERVISOR_\w+)\s*\(", text)
            if mm:
                protos.append((text, mm.group(1)))
            else:
                rest.extend(cur)
            cur.clear()

    for ln in cl:
        m = re.match(r"^\s*`\s?(.*)$", ln)
        if not m or not m.group(1).strip():
            flush()
            if not m:
                rest.append(ln)
            continue
        t = m.group(1).strip()
        if t.startswith("@"):
            flush()
            rest.append(t)
            continue
        cur.append(t)
        joined = " ".join(cur)
        if "HYPERVISOR_" in joined and joined.count("(") <= joined.count(")"):
            flush()
    flush()
    if not protos:
        return None
    return protos, rest


def toplevel(lines, i, st):
    """A top-level declaration starting at line i that is not a struct body,
    a macro or a static inline (those are handled already): a prototype, a
    typedef, an extern variable. (decl, kind, name) or None."""
    ln = lines[i]
    if st[i] != (0, False) or not re.match(r"^[A-Za-z_]", ln) or \
            re.match(r'^(?:extern\s+"C"|static\b|inline\b|__attribute__|#)', ln):
        return None
    if re.match(r"^(?:typedef\s+)?(?:(?:PACKED|__packed|GCC_PACKED)\s+)?(?:struct|union|enum)\b[^;(]*(?:\{|$)", ln) \
            and ";" not in ln:
        return None
    if re.match(r"^[A-Z_][A-Z0-9_]*\s*\(.*\)\s*;?\s*$", ln) or re.match(r"^[A-Z_][A-Z0-9_]*\s*$", ln) \
            and not re.match(r"^\w+_(?:EXPORT|API)\s*$", ln):
        return None     # a macro invocation (DEFINE_XEN_GUEST_HANDLE(x);), a lone attribute
    decl, kind, name, _ = declaration(lines, i)
    if not name or kind not in ("c:function", "c:type", "c:var", "c:struct", "c:union", "c:enum"):
        return None
    text = " ".join(l.strip() for l in decl)
    if ";" not in text:
        # a function defined in a header whose "static inline" sits on an
        # earlier line, behind #if/#else (div64.h's __arch_xprod_64)
        if kind == "c:function" and "{" in text and (P.get("plain") or P.get("ext")):
            k = i - 1
            while k >= 0 and re.match(r"^\s*#\s*(if|ifdef|ifndef|else|elif|endif)\b", lines[k]):
                k -= 1
            if k >= 0 and re.match(r"^(static|inline|__always_inline|static\s+inline)\b", lines[k]):
                return decl, kind, name
        return None     # a function definition in a header (its body follows)
    return decl, kind, name


_ITEM = re.compile(r"^\s*[@#]([\w.\[\]-]+(?:\.\.\.)?)\s*(?::|\s-\s|-)\s*(.*)$")
_SECTION = re.compile(r"^(Returns?|Return value|Context|Note|Notes|Description|Example|Examples|Usage)\s*:\s*(.*)$")


def body_md(cl):
    """Comment lines (after the name line) -> markdown. "@name: text" is a
    list item; a line that continues it (no blank line between) joins it,
    however deep it is indented; indented text after a blank line (or after
    prose) is code."""
    out, in_code, in_item = [], False, False

    def close_code():
        nonlocal in_code
        while out and not out[-1].strip():
            out.pop()
        out.append("```")
        out.append("")
        in_code = False

    fence = None
    for ln in cl:
        # a fenced block already made (rst_blocks) passes through as it is
        mf = re.match(r"^(`{3,})", ln)
        if mf and in_code and not fence:
            close_code()        # an indented block ends where a made fence starts
        if fence or mf:
            if mf and (fence is None or mf.group(1) == fence):
                fence = None if fence else mf.group(1)
                in_item = False
            out.append(ln)
            continue
        indented = ln.startswith(("  ", "\t")) and bool(ln.strip())
        if in_code:
            if not ln.strip():
                out.append("")
                continue
            if indented:
                out.append(ln[4:] if ln.startswith("    ") else ln.lstrip(" \t") if len(ln) - len(ln.lstrip()) < 4 else ln[4:])
                continue
            close_code()
        m = _ITEM.match(ln)
        if m:
            if out and out[-1].strip() and not in_item:
                out.append("")
            out.append("- **`%s`**: %s" % (m.group(1), m.group(2)))
            in_item = True
            continue
        if in_item and ln.strip() and (indented or not _SECTION.match(ln)):
            out[-1] += " " + ln.strip()
            continue
        if not ln.strip():
            in_item = False
            out.append("")
            continue
        if indented and len(ln) - len(ln.lstrip()) >= 4 and (not out or not out[-1].strip()
                                                            or out[-1].rstrip().endswith(":")):
            if out and out[-1].strip():
                out.append("")
            out.append("```c")
            out.append(ln[4:])
            in_code = True
            continue
        in_item = False
        ms = _SECTION.match(ln)
        if ms:
            if out and out[-1].strip():
                out.append("")
            out.append("**%s:**%s" % (ms.group(1), (" " + ms.group(2).strip()) if ms.group(2).strip() else ""))
            continue
        out.append(ln.strip() if indented else ln)
    if in_code:
        close_code()
    md = "\n".join(out)
    md = unrole(md)
    return re.sub(r"\n{3,}", "\n\n", md).strip()


_ROLE = re.compile(r"(?<![\w`]):(?:[a-z]+:)*[a-z]+:`([^`]+)`")


def unrole(text):
    """Sphinx roles kernel-doc comments write (:c:func:`kmalloc`,
    :ref:`text <target>`, :c:type:`struct device <device>`) -> a code span of
    what the reader sees (the doc is not run through Sphinx here)."""
    def one(m):
        t = m.group(1)
        mm = re.match(r"^(.*?)\s*<[^>]+>$", t)
        return "`%s`" % (mm.group(1) if mm and mm.group(1) else t).lstrip("~!")
    return _ROLE.sub(one, text)


def undocumented(lines, documented, rel, tag):
    """Top-level struct definitions and macros with no doc comment: listed so
    their name is still found (TYPE_MACHINE, DEFINE_MACHINE,
    VMStateDescription), each with its declaration."""
    md, syms = [], []
    guard = re.compile(r"^[A-Z0-9_]+_H(?:_|$)")
    i, n, count = 0, len(lines), 0
    while i < n and count < 400:
        ln = lines[i]
        m = re.match(r"^(?:typedef\s+)?(struct|union|enum)\s+(\w+)\s*\{?\s*$", ln)
        mm = re.match(r"^#define\s+(\w+)(\([^)]*\))?", ln)
        if m and m.group(2) not in documented and (ln.rstrip().endswith("{") or
                                                    (i + 1 < n and lines[i + 1].startswith("{"))):
            decl, _k, _nm, _ = declaration(lines, i)
            md += ["### `%s %s`" % (m.group(1), m.group(2))]
            syms.append((m.group(2), "c:" + m.group(1), len(md)))
            md += ["", "[source](%s)" % (BLOBURL(tag, rel, i + 1)), "", "```c"] + decl + ["```", ""]
            documented.add(m.group(2))
            count += 1
            i += len(decl)
            continue
        if ln.startswith("static ") and "inline" in ln and "(" not in ln and ";" not in ln \
                and i + 1 < n and re.match(r"^\*?\w+\s*\(", lines[i + 1]):
            ln = ln.rstrip() + " " + lines[i + 1]   # return type, then name( on the next line
            i += 1
        mf = re.match(r"^(?:static\s+)?(?:__always_inline|inline|static inline|__attribute__\S*)\b[^;=()]*?\b(\w+)\s*\(", ln) \
            if ln.startswith(("static ", "__always_inline", "inline ")) else None
        if mf and mf.group(1) not in documented:
            sig, j = [ln.strip()], i
            while ")" not in " ".join(sig) or not re.search(r"\)\s*(\{|$|__\w+|$)", sig[-1]):
                if j + 1 >= n or len(sig) > 8:
                    break
                j += 1
                sig.append(lines[j].strip())
            text = re.sub(r"\s+", " ", " ".join(sig)).split("{")[0].strip()
            md += ["### `%s`" % text.replace("`", "'")]
            syms.append((mf.group(1), "c:function", len(md)))
            md += ["", "[source](%s)" % BLOBURL(tag, rel, i + 1), ""]
            documented.add(mf.group(1))
            count += 1
            i = j + 1
            continue
        if mm and mm.group(1) not in documented and not guard.match(mm.group(1)):
            decl = [ln]
            j = i
            while decl[-1].rstrip().endswith("\\") and j + 1 < n and len(decl) < 40:
                j += 1
                decl.append(lines[j])
            md += ["### `#define %s%s`" % (mm.group(1), mm.group(2) or "")]
            syms.append((mm.group(1), "c:macro", len(md)))
            md += ["", "[source](%s)" % (BLOBURL(tag, rel, i + 1)), "", "```c"] + decl + ["```", ""]
            documented.add(mm.group(1))
            count += 1
            i = j + 1
            continue
        i += 1
    if md:
        md = ["## Declarations without a doc comment", ""] + md
        syms = [(a, k, ln + 2) for a, k, ln in syms]
    return md, syms


def _fence(decl):
    fence = "```"
    while fence in "\n".join(decl):
        fence += "`"
    return fence


def _agg_sig(decl, kind, name):
    """Heading of a struct/union/enum: `struct cs_insn`, `typedef struct
    _EFI_X EFI_X`, `typedef struct EFI_BOOT_SERVICES` (anonymous)."""
    kw = kind[2:]
    first = decl[0].strip() if decl else ""
    m = re.match(r"typedef\s+(?:(?:PACKED|__packed|GCC_PACKED)\s+)?(?:struct|union|enum)\s*(\w*)", first)
    if m:
        tag = m.group(1)
        return "typedef %s %s%s" % (kw, (tag + " ") if tag and tag != name else "", name)
    return "%s %s" % (kw, name)


def undocumented_ext(lines, st, documented, rel, tag, doc_aggs=()):
    """undocumented() for the generic C-library mode: every public name of
    the header without a doc comment: macros, structs/unions/enums (named,
    anonymous typedefs, their enumerators), top-level prototypes, typedefs
    and extern variables, static inline functions; each with its
    declaration."""
    md, syms, aliases = [], [], []
    agg_seen = set()
    guard = re.compile(r"^_*[A-Z0-9_]+_H(?:_|$)")
    i, n = 0, len(lines)

    def add(sig, name, kind, line, decl, fence=True, aliases=()):
        nonlocal md
        md += ["### `%s`" % sig.replace("`", "'")]
        syms.append((name, kind, len(md)))
        for a in aliases:
            if a and a != name and a not in documented:
                syms.append((a, "c:type", len(md)))
                documented.add(a)
        md += ["", "[source](%s)" % BLOBURL(tag, rel, line + 1), ""]
        documented.add(name)
        if fence and decl:
            f = _fence(decl)
            base = len(md) + 1
            md += [f + "c"] + decl + [f, ""]
            if kind in ("c:struct", "c:union") and P.get("plain"):
                syms.extend(("%s.%s" % (name, mb), "c:member", base + 1 + k) for mb, k in members(decl))
            if kind == "c:enum":
                for en, k in enumerators(decl):
                    if en not in documented:
                        syms.append((en, "c:enumerator", base + 1 + k))
                        documented.add(en)

    while i < n:
        ln = lines[i]
        if st[i][1] or st[i][0] > 0:
            i += 1
            continue
        if re.match(r"^(?:typedef\s+)?(?:(?:PACKED|__packed|GCC_PACKED)\s+)?(?:struct|union|enum)\b[^;(]*(?:\{.*)?$", ln) and \
                ("{" in ln and not re.search(r"\}\s*\w*\s*;", ln) or (i + 1 < n and lines[i + 1].startswith("{"))):
            decl, kind, name, _ = declaration(lines, i)
            if name and kind in ("c:struct", "c:union", "c:enum"):
                kwname = re.match(r"(?:typedef\s+)?(?:(?:PACKED|__packed|GCC_PACKED)\s+)?(?:struct|union|enum)\s*(\w*)",
                                  ln.strip()).group(1)
                # a "typedef struct X X;" row (typedefs.h, or earlier in this
                # header) does not stand for the definition: list it
                if name not in doc_aggs and (name not in documented or P.get("plain")) and name not in agg_seen:
                    agg_seen.add(name)
                    add(_agg_sig(decl, kind, name), name, kind, i, decl, aliases=(kwname,))
                i += max(1, len(decl))
                continue
            if not name and kind == "c:enum" and decl:
                # an anonymous enum { DEV_NVECTORS_UNSPECIFIED = -1, }: its
                # enumerators are the public names, listed under the first
                ens = [e for e, _k in enumerators(decl) if e not in documented]
                if ens:
                    add("enum { %s%s }" % (ens[0], ", ..." if len(ens) > 1 else ""), ens[0], "c:enumerator", i, decl)
                    base = len(md) - len(decl) - 2     # the opening fence (add() appended fence, decl, fence, "")
                    for e, k in enumerators(decl):
                        if e not in documented:
                            syms.append((e, "c:enumerator", base + 1 + k))
                            documented.add(e)
                i += max(1, len(decl))
                continue
        mm = re.match(r"^#define\s+(\w+)(\([^)]*\))?", ln)
        if mm:
            decl, j = [ln], i
            while decl[-1].rstrip().endswith("\\") and j + 1 < n and len(decl) < 40:
                j += 1
                decl.append(lines[j])
            is_guard = re.match(r"^_*[A-Z0-9_]+_H_*$", mm.group(1)) and not ln[mm.end():].strip() \
                if (P.get("plain") or P.get("ext")) else guard.match(mm.group(1))
            if mm.group(1) not in documented and not is_guard:
                add("#define %s%s" % (mm.group(1), mm.group(2) or ""), mm.group(1), "c:macro", i, decl)
            i = j + 1
            continue
        if ln.startswith(("static ", "__always_inline", "inline ")):
            sig, j = [ln.strip()], i
            if "(" not in ln and ";" not in ln and i + 1 < n and re.match(r"^\*?\w+\s*\(", lines[i + 1]):
                j += 1
                sig.append(lines[j].strip())
            mf = re.match(r"^(?:static\s+)?(?:__always_inline|inline|static inline|__attribute__\S*)\b[^;=()]*?\b(\w+)\s*\(",
                          " ".join(sig))
            if mf:
                while ")" not in " ".join(sig) or not re.search(r"\)\s*(\{|$|__\w+)", sig[-1]):
                    if j + 1 >= n or len(sig) > 8:
                        break
                    j += 1
                    sig.append(lines[j].strip())
                text = re.sub(r"\s+", " ", " ".join(sig)).split("{")[0].strip()
                fname = func_name(text) or mf.group(1)
                pn = re.search(r"\(\s*(\w+)\s*\)\s*\(", text)       # static inline bool (name)(...)
                if pn and pn.start() == text.find("("):
                    fname = pn.group(1)
                if fname not in documented:
                    add(clean_sig(text), fname, "c:function", i, [], fence=False)
                i = j + 1
                continue
        tl = toplevel(lines, i, st)
        if tl:
            decl, kind, name = tl
            fw = re.match(r"typedef\s+(?:struct|union|enum)\s+(\w+)\s+(\w+)\s*;", " ".join(l.strip() for l in decl))
            if fw and fw.group(2) == name:
                aliases.append((name, fw.group(1)))     # EFI_X also lands on struct _EFI_X's definition
            if name not in documented:
                text = clean_sig(re.sub(r"\s+", " ", " ".join(l.strip() for l in decl)).rstrip(";").strip())
                add(text, name, kind, i, decl, fence=len(decl) > 1 and kind != "c:function")
            i += max(1, len(decl))
            continue
        i += 1
    if md:
        md = ["## Declarations without a doc comment", ""] + md
        syms = [(a, k, ln + 2) for a, k, ln in syms]
    return md, syms, aliases


def header_page(path, rel, tag):
    with open(path, encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    lines = src.split("\n")
    ext = P.get("ext")
    plain = bool(P.get("plain")) and rel.endswith(".h")
    _CONVERTED.clear()
    if ext or plain:
        lines = normalize(lines)
    starts = [i for i, l in enumerate(lines) if re.match(r"^\s*/\*\*(\s|$)", l)
              and not re.match(r"^\s*/\*\*+\s*$", l.strip()[3:] if False else "x")]
    blocks = []
    i = 0
    while i < len(lines):
        if re.match(r"^\s*/\*\*(?!\*)", lines[i]) and not re.match(r"^\s*/\*\*.*\*/\s*\S", lines[i]):
            j = i
            while j < len(lines) and "*/" not in lines[j][(3 if j == i else 0):]:
                j += 1
            blocks.append((i, j))
            i = j + 1
        else:
            i += 1
    del starts
    if not blocks and not (ext or plain):
        return None, []
    md = ["# %s" % rel, "",
          "%s %s · [Source](%s)" % (P["label"], tag, BLOBURL(tag, rel, 1).rsplit("#", 1)[0]), ""]
    syms = []
    for (a, b) in blocks:
        cl = comment_lines("\n".join(lines[a:b + 1]))
        if (P.get("plain") or ext) and cl:
            cl = code_examples(cl)
        if P.get("plain") and cl:
            cl = rst_blocks(cl)
        if ext and cl:
            cl = doxy(cl)
            while cl and not cl[0].strip():
                cl.pop(0)
        if not cl:
            continue
        decl, dkind, dname, dline = declaration(lines, b + 1)
        hc = hypercall(cl) if ext and P.get("hypercalls") else None
        if hc:
            for sig_, name_ in hc[0]:
                md.append("## `%s`" % sig_.replace("`", "'"))
                syms.append((name_, "xen:hypercall", len(md)))
                md += ["", "[source](%s)" % BLOBURL(tag, rel, a + 1), ""]
            body = body_md(hc[1])
            if body:
                md += [body, ""]
            continue
        if ext or a in _CONVERTED:
            # the comment's own "name: summary" line counts only when it names
            # the declaration (Xen's "EVTCHNOP_x: ..." above struct evtchn_x
            # is text about the struct)
            m = _NAME.match(cl[0].strip())
            doc_title = None
            if cl[0].strip().startswith("DOC:"):
                doc_title = cl[0].strip()[4:].strip() or "Overview"
            name, summary, rest = dname, "", cl
            if dname and m and m.group(2) == dname and m.group(4):
                summary, rest = m.group(4), cl[1:]
        else:
            m = _NAME.match(cl[0].strip())
            doc_title = None
            if cl[0].strip().startswith("DOC:"):
                doc_title = cl[0].strip()[4:].strip() or "Overview"
                m = None
            name, summary, rest = None, "", cl[1:]
            if m and (m.group(2) == dname or not dname or m.group(3) or m.group(1)
                      or (dkind in ("c:struct", "c:union", "c:enum", "c:macro") and m.group(2))):
                name, summary = m.group(2), m.group(4)
                if m.group(1) and dkind is None:
                    dkind = "c:" + ("type" if m.group(1) == "typedef" else m.group(1))
            elif m and not dname:
                name, summary = m.group(2), m.group(4)
            else:
                rest = cl
                name = dname
        # continuation of a summary that wraps onto the next comment line
        while rest and rest[0].strip() and not re.match(r"^\s*[@#][\w.]", rest[0]) and summary \
                and not rest[0].startswith(" "):
            summary += " " + rest[0].strip()
            rest = rest[1:]
        if doc_title:
            md += ["## " + doc_title, "", body_md(cl[1:]), ""]
            continue
        if not name:
            if not md or a == blocks[0][0]:
                md += [body_md(cl), ""]
            continue
        # kernel-doc that names something other than the declaration under it
        # (an upstream typo: "ecc_aloc_point" above ecc_alloc_point, a stale
        # name, prose read as a name): the row is the declaration's; a stated
        # identifier is kept as an alias on a line that shows it
        doc_alias = None
        if P.get("plain") and not ext and dname and decl and name != dname:
            if re.fullmatch(r"[A-Za-z_]\w*", name) and (
                    "_" in name or (m is not None and (m.group(1) or m.group(3)))):
                doc_alias = name
            name = dname
        sig = " ".join(l.strip() for l in decl) if decl else name
        if (ext or P.get("plain")) and dkind in ("c:struct", "c:union", "c:enum") and decl:
            sig = _agg_sig(decl, dkind, name)
        elif dkind in ("c:struct", "c:union", "c:enum"):
            kw = dkind[2:]
            sig = "%s %s" % (kw, name)
        elif dkind == "c:macro":
            sig = re.sub(r"\s*\\\s*$", "", decl[0]).strip() if decl else name
            mm = re.match(r"#define\s+\w+(\([^)]*\))?", sig)
            sig = mm.group(0) if mm else sig
        else:
            sig = re.sub(r"\s+", " ", sig).rstrip(";").strip()
        if dname and name != dname and dkind not in ("c:struct", "c:union", "c:enum", "c:type"):
            sig = name if not decl else sig
        kind = dkind or "c:item"
        if (ext or plain) and dkind not in ("c:macro",):
            sig = clean_sig(sig)
        if sig.count("`"):
            sig = sig.replace("`", "'")
        md.append("## `%s`" % sig)
        syms.append((name, kind, len(md)))
        if ext and dkind in ("c:struct", "c:union", "c:enum") and decl:
            kwm = re.match(r"(?:typedef\s+)?(?:(?:PACKED|__packed|GCC_PACKED)\s+)?(?:struct|union|enum)\s*(\w+)",
                           decl[0].strip())
            if kwm and kwm.group(1) != name:
                syms.append((kwm.group(1), kind, len(md)))
        md += ["", "[source](%s)" % (BLOBURL(tag, rel, dline + 1 if decl else a + 1)), ""]
        if doc_alias:
            md.append("*Documented as* `%s`" % doc_alias)
            syms.append((doc_alias, kind, len(md)))
            md.append("")
        if summary:
            md += [unrole(summary.strip()), ""]
        body = body_md(rest)
        if body:
            md += [body, ""]
        if decl and (dkind in ("c:struct", "c:union", "c:enum", "c:macro", "c:type") or len(decl) > 1):
            fence = "```"
            while fence in "\n".join(decl):
                fence += "`"
            base = len(md) + 1
            md += [fence + "c"] + decl + [fence, ""]
            if P.get("plain") and dkind in ("c:struct", "c:union") and name:
                syms += [("%s.%s" % (name, mb), "c:member", base + 1 + k) for mb, k in members(decl)]
            if (ext or plain) and dkind == "c:enum":
                have = {x[0] for x in syms}
                syms += [(en, "c:enumerator", base + 1 + k) for en, k in enumerators(decl) if en not in have]
    if ext or plain:
        umd, usyms, aliases = undocumented_ext(lines, scan_state(lines), {x[0] for x in syms}, rel, tag,
                                               {x[0] for x in syms if x[1] in ("c:struct", "c:union", "c:enum")})
        if not syms and not usyms:
            return None, []
    else:
        umd, usyms = undocumented(lines, {x[0] for x in syms}, rel, tag) if rel.endswith(".h") else ([], [])
    if umd:
        base = len(md)
        md += umd
        syms += [(a, k, base + ln) for a, k, ln in usyms]
    while md and not md[-1].strip():
        md.pop()
    # A symbol was recorded as the 1-based position of its heading in `md`;
    # an element may hold several lines (a body), so map it to a page line.
    first, at = [], 1
    for el in md:
        first.append(at)
        at += el.count("\n") + 1
    syms = [(a, k, first[ln - 1]) for a, k, ln in syms]
    if ext or plain:
        where = {}
        for a_, k_, l_ in syms:
            if k_ in ("c:struct", "c:union", "c:enum"):
                where.setdefault(a_, (k_, l_))
        syms += [(y, where[x][0], where[x][1]) for y, x in aliases if x in where]
        # an alias row (uc_engine -> `struct uc_struct`) is kept only where
        # the line names it, or where it is the name's only row
        page = "\n".join(md).split("\n")
        count = {}
        for a_, _k, _l in syms:
            count[a_] = count.get(a_, 0) + 1
        syms = [r for r in syms if count[r[0]] == 1 or r[0].lower() in page[r[2] - 1].lower()]
    text = "\n".join(md) + "\n"
    if ext or P.get("plain"):
        where = []
        text = tidy(text, where)
        text = unescape_prose(text)
        syms = [(a_, k_, where[l_ - 1] if 0 < l_ <= len(where) else l_) for a_, k_, l_ in syms]
        # every row's line shows its name (docscheck's rule), and a name is an
        # identifier: anything else is prose a doc comment was misread from
        page = text.split("\n")
        syms = [(a_, k_, l_) for a_, k_, l_ in syms
                if re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?", a_) and 0 < l_ <= len(page)
                and d._short(a_).lower() in d._plain(page[l_ - 1])]
    return text, syms


def log_items_page(root, tag):
    path = os.path.join(root, "util", "log.c")
    if not os.path.exists(path):
        return None
    src = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"qemu_log_items\[\]\s*=\s*\{(.*?)\n\};", src, re.S)
    if not m:
        return None
    rows = []
    for mm in re.finditer(r"\{\s*([\w|\s]+?)\s*,\s*\"([^\"]+)\"\s*,\s*((?:\"(?:[^\"\\]|\\.)*\"\s*)+)\}", m.group(1)):
        helptext = "".join(re.findall(r"\"((?:[^\"\\]|\\.)*)\"", mm.group(3)))
        helptext = helptext.replace("\\n", " ").replace('\\"', '"').strip()
        rows.append((mm.group(2), helptext, re.sub(r"\s+", " ", mm.group(1))))
    if not rows:
        return None
    start = src[:m.start()].count("\n") + 1
    out = ["# QEMU -d log items", "",
           "QEMU %s · [Source: util/log.c](%s)" % (tag, BLOBURL(tag, "util/log.c", start)), "",
           "`-d item1[,...]` (or the monitor's `log item1[,...]`) enables these log items; "
           "`-D logfile` writes them to a file, `-d help` lists them. `-d trace:PATTERN` enables "
           "trace events (see the tracing docs). Targets may add items of their own.", "",
           "| Item | Description | Mask |", "|---|---|---|"]
    for name, h, mask in rows:
        out.append("| `-d %s` | %s | `%s` |" % (name, h.replace("|", "\\|"), mask))   # as typed
    return "\n".join(out) + "\n", [(r[0], "qemu:log-item", 9 + i) for i, r in enumerate(rows)]


def _hidden(name):
    """A dot directory of the tree is no source: .git, and the build outputs
    the source navigation writes into it (kernel_cdb.py's O=<tree>/.cdb/<arch>
    with its generated .c files, .build) - their EXPORT_SYMBOLs came out as
    "exports/.cdb_x86_64.md" pages."""
    return name.startswith(".")


_C_SKIP = {"tools", "samples", "scripts", "Documentation", "arch", "usr", ".git", "rust"}


def source_files(root):
    """Files to document, relative to the tree: every include/**/*.h, and for
    a project with c_files (Linux) every .c that exports symbols and carries
    kernel-doc (the API of drivers/base, mm, kernel/, fs/, lib/ ...)."""
    out = []
    only = None
    if P.get("only") == "makefile_headers":
        # libbpf: the headers `make install` installs (HEADERS := in src/Makefile)
        mk = d.read_text(os.path.join(root, "src", "Makefile")) or ""
        m = re.search(r"^HEADERS\s*:=\s*((?:.*\\\n)*.*)$", mk, re.M)
        if m:
            only = set(re.findall(r"[\w.]+\.h", m.group(1)))
    for inc in P.get("inc", ["include"]):
        for dp, dn, fns in os.walk(os.path.join(root, inc)):
            dn.sort()
            out += [os.path.relpath(os.path.join(dp, f), root) for f in fns
                    if f.endswith(".h") and (only is None or f in only)]
    if P.get("uapi_arch") and os.path.isdir(os.path.join(root, "arch")):
        for a in sorted(os.listdir(os.path.join(root, "arch"))):
            for dp, dn, fns in os.walk(os.path.join(root, "arch", a, "include", "uapi")):
                dn.sort()
                out += [os.path.relpath(os.path.join(dp, f), root) for f in fns if f.endswith(".h")]
    if P["c_files"]:
        for top in sorted(os.listdir(root)):
            if top in _C_SKIP or _hidden(top) or top == "include" or not os.path.isdir(os.path.join(root, top)):
                continue
            for dp, dn, fns in os.walk(os.path.join(root, top)):
                dn[:] = [x for x in dn if not _hidden(x)]
                for f in fns:
                    if not f.endswith(".c"):
                        continue
                    path = os.path.join(dp, f)
                    try:
                        with open(path, encoding="utf-8", errors="replace") as fh:
                            txt = fh.read()
                    except OSError:
                        continue
                    if "EXPORT_SYMBOL" in txt and "\n/**" in txt:
                        out.append(os.path.relpath(path, root))
    return sorted(out)


_EXTRA_SKIP = {".git", "tools", "Documentation", "scripts", "usr", "LICENSES"}
_TP = re.compile(r"^\s*(TRACE_EVENT|TRACE_EVENT_CONDITION|TRACE_EVENT_FN|TRACE_EVENT_FN_COND|TRACE_EVENT_NOP"
                 r"|DECLARE_EVENT_CLASS|DECLARE_EVENT_CLASS_NOP|DEFINE_EVENT|DEFINE_EVENT_FN|DEFINE_EVENT_CONDITION"
                 r"|DEFINE_EVENT_PRINT|DEFINE_EVENT_NOP|TRACE_EVENT_PERF_PERM)\(\s*(\w+)\s*(?:,\s*(\w+))?")
_SYSC = re.compile(r"^\s*((?:COMPAT_)?SYSCALL(?:32)?_DEFINE\d|SYSCALL_DEFINE_MAXARGS|SYSCALL_DEFINE)\(\s*(\w+)")
_MODP = re.compile(r"^\s*(module_param(?:_named|_array|_array_named|_string|_cb|_unsafe|_named_unsafe|_hw|_hw_named"
                   r"|_hw_array|_cb_unsafe)?)\(\s*(\w+)")
_BOOT = re.compile(r"^\s*(__setup|early_param|__setup_param|core_param)\(\s*\"([^\"]+?)=?\"")
_EXP = re.compile(r"^\s*(EXPORT_SYMBOL(?:_GPL|_NS|_NS_GPL|_FOR_TESTS_ONLY|_IF_KUNIT)?|EXPORT_INDIRECT_CALLABLE"
                  r"|EXPORT_SYMBOL_GPL_FOR_MODULES)\(\s*(\w+)")


def linux_extras(root, tag):
    """The Linux names no header page declares, scanned from the whole tree
    (as much of it as the checkout holds) -> extra pages:
      tracepoints.md   TRACE_EVENT / DEFINE_EVENT(class, name) / ... event names
      syscalls.md      SYSCALL_DEFINEn(name): rows name and sys_name
      module-params.md module_param*(name, ...): rows name and <file>.name
      boot-params.md   __setup("name=") / early_param("name")
      exports/<dir>.md EXPORT_SYMBOL*(name) of every .c file, by top-level dir
    One heading per item (its source line as ONE code span), then a
    [source] link; every row on a line that shows its name."""
    found = {"tp": [], "sys": [], "mod": [], "boot": [], "exp": []}
    for top in sorted(os.listdir(root)):
        if top in _EXTRA_SKIP or _hidden(top) or not os.path.isdir(os.path.join(root, top)):
            continue
        for dp, dn, fns in os.walk(os.path.join(root, top)):
            dn[:] = sorted(x for x in dn if not _hidden(x))
            for f in sorted(fns):
                if not f.endswith((".c", ".h")):
                    continue
                path = os.path.join(dp, f)
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        txt = fh.read()
                except OSError:
                    continue
                if not any(k in txt for k in ("EVENT", "SYSCALL", "module_param", "__setup", "early_param",
                                              "core_param", "EXPORT_")):
                    continue
                rel = os.path.relpath(path, root)
                for no, ln in enumerate(txt.split("\n"), 1):
                    if "(" not in ln:
                        continue
                    m = _TP.match(ln)
                    if m:
                        name = m.group(3) if m.group(1).startswith("DEFINE_EVENT") and m.group(3) else m.group(2)
                        found["tp"].append((name, m.group(1), ln.strip(), rel, no))
                        continue
                    m = _SYSC.match(ln)
                    if m and f.endswith(".c"):
                        found["sys"].append((m.group(2), m.group(1), ln.strip(), rel, no))
                        continue
                    m = _MODP.match(ln)
                    if m and f.endswith(".c"):
                        found["mod"].append((m.group(2), m.group(1), ln.strip(), rel, no))
                        continue
                    m = _BOOT.match(ln)
                    if m:
                        found["boot"].append((m.group(2), m.group(1), ln.strip(), rel, no))
                        continue
                    m = _EXP.match(ln)
                    if m and f.endswith(".c"):
                        found["exp"].append((m.group(2), m.group(1), ln.strip(), rel, no))

    def page(title, intro, items, extra_rows):
        md, syms = ["# " + title, "", intro, ""], []
        cur = None
        for name, how, line, rel, no in items:
            if rel != cur:
                md += ["## %s" % rel, ""]
                cur = rel
            sig = re.sub(r"\s+", " ", line.rstrip("\\").strip()).replace("`", "'")
            if len(sig) > 160:
                sig = sig[:157].rstrip() + "..."
            md.append("### `%s`" % sig)
            syms.append((name, kind_of[title], len(md)))
            extra = extra_rows(name, rel, how)
            md += ["", "[source](%s)%s" % (BLOBURL(tag, rel, no),
                                            (" · " + " · ".join("`%s`" % x for x in extra)) if extra else ""), ""]
            for x in extra:
                syms.append((x, kind_of[title], len(md) - 1))
        text = tidy("\n".join(md).rstrip() + "\n")
        lines = text.split("\n")
        # 1-based md positions == page lines (no element holds a newline)
        syms = [(n, k, l) for n, k, l in syms if 0 < l <= len(lines) and d._short(n) in d._plain(lines[l - 1])]
        return text, syms

    kind_of = {"Tracepoints": "linux:tracepoint", "System calls": "linux:syscall",
               "Module parameters": "linux:module_param", "Boot parameters": "linux:bootparam"}
    out = []
    if found["tp"]:
        t, sy = page("Tracepoints", "Linux %s · every TRACE_EVENT / DEFINE_EVENT / DECLARE_EVENT_CLASS: the event "
                     "name is what `perf list`, tracefs (`events/<system>/<name>`) and `trace-cmd` take." % tag,
                     found["tp"], lambda n, r, h: [])
        out.append(("tracepoints.md", t, "Overview", "Tracepoints (TRACE_EVENT / DEFINE_EVENT)", sy))
    if found["sys"]:
        t, sy = page("System calls", "Linux %s · every SYSCALL_DEFINEn: the syscall `name` and its entry point "
                     "`sys_name` (`compat_sys_name` for COMPAT_)." % tag, found["sys"],
                     lambda n, r, h: [("compat_sys_" if h.startswith("COMPAT") else "sys_") + n])
        out.append(("syscalls.md", t, "Overview", "System calls (SYSCALL_DEFINE)", sy))
    if found["mod"]:
        t, sy = page("Module parameters", "Linux %s · every module_param*(name, ...): set as `module.name=value` "
                     "on the kernel command line or under /sys/module/<module>/parameters/name. The prefix shown "
                     "is the source file's name (the module name may differ)." % tag, found["mod"],
                     lambda n, r, h: ["%s.%s" % (os.path.basename(r)[:-2].replace("-", "_"), n)])
        out.append(("module-params.md", t, "Overview", "Module parameters (module_param)", sy))
    if found["boot"]:
        t, sy = page("Boot parameters", "Linux %s · every __setup(\"name=\") / early_param(\"name\"): a kernel "
                     "command-line parameter and the code that parses it." % tag, found["boot"], lambda n, r, h: [])
        out.append(("boot-params.md", t, "Overview", "Boot parameters (__setup / early_param)", sy))
    byd = {}
    for it in found["exp"]:
        byd.setdefault("/".join(it[3].split("/")[:2]) if it[3].count("/") >= 2 else it[3].split("/")[0], []).append(it)
    for dkey, items in sorted(byd.items()):
        kind_of["Exported symbols: " + dkey] = "linux:export"
        t, sy = page("Exported symbols: " + dkey, "Linux %s · EXPORT_SYMBOL* in %s/: the names modules may use." % (
            tag, dkey), items, lambda n, r, h: [])
        rel = "exports/%s.md" % dkey.replace("/", "_")
        out.append((rel, t, "Exported symbols", "EXPORT_SYMBOL in %s/" % dkey, sy))
    return out


def build(tag, dest_root, force=False):
    root = clone(tag)
    api = os.path.join(dest_root, tag, "api") if dest_root else \
        os.path.join(d.DATA, PROJ, tag, "api")
    os.makedirs(api, exist_ok=True)
    index, symbols, built, failed = [], [], 0, 0
    lp = log_items_page(root, tag) if PROJ == "qemu" else None
    if lp:
        d.write_atomic(os.path.join(api, "log-items.md"), lp[0])
        index.append(("Overview", "-d log items (util/log.c)", "log-items.md"))
        symbols += [(n, k, "log-items.md", ln) for n, k, ln in lp[1]]
        # the item names also as "-d in_asm", the way they are typed
        symbols += [("-d " + n, k, "log-items.md", ln) for n, k, ln in lp[1]]
    qt = qom_types_page(root, tag) if P.get("c_type_dirs") else None
    if qt:
        d.write_atomic(os.path.join(api, "qom-types-in-c.md"), qt[0])
        index.append(("Overview", "QOM types and macros outside include/ (TYPE_*, DEFINE_PROP_*, VMSTATE_*)", "qom-types-in-c.md"))
        first, at = [], 1
        for el in qt[0].split("\n"):
            first.append(at)
            at += 1
        symbols += [(n, k, "qom-types-in-c.md", ln) for n, k, ln in qt[1]]
    files = source_files(root)
    total = len(files)
    for k, rel in enumerate(files, 1):
        try:
            md, syms = header_page(os.path.join(root, rel), rel, tag)
        except Exception as e:  # one bad file must not stop the rest
            failed += 1
            print("FAIL %s: %s" % (rel, e), file=sys.stderr)
            continue
        if md is None:
            continue
        name = rel[len(P["strip"]):] if rel.startswith(P["strip"]) else rel
        out = os.path.join(api, name + ".md")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if force or d.read_text(out) != md:
            d.write_atomic(out, md)
        built += 1
        sec = os.path.dirname(name) or "include"
        uniq = list(dict.fromkeys(x[0] for x in syms))    # the declared names, each once
        names = uniq[:4]
        title = name + ("  (" + ", ".join(names) + (", ..." if len(uniq) > 4 else "") + ")" if names else "")
        index.append((sec, title, name + ".md"))
        symbols += [(n, kd, name + ".md", ln) for n, kd, ln in syms]
        if k % 500 == 0:
            print("  [%d/%d]" % (k, total), file=sys.stderr)
    # P["extra_pages"](root, tag) -> [(rel, md, section, title, syms)]: pages
    # another builder adds to this set (source_api_extra.py: Unicorn's
    # Python binding); syms are (name, kind, line) on that page
    extra = P.get("extra_pages") or (linux_extras if P.get("extras") == "linux" else None)
    if extra:
        for rel_, md_, sec_, title_, syms_ in extra(root, tag):
            out_ = os.path.join(api, rel_)
            os.makedirs(os.path.dirname(out_), exist_ok=True)
            if force or d.read_text(out_) != md_:
                d.write_atomic(out_, md_)
            index.append((sec_, title_, rel_))
            symbols += [(n, k, rel_, ln) for n, k, ln in syms_]
    keep = {r[2] for r in index}
    for dp, _dn, fns in os.walk(api):
        for fn in fns:
            p = os.path.relpath(os.path.join(dp, fn), api)
            if p.endswith(".md") and p not in keep:
                os.remove(os.path.join(dp, fn))      # a file that lost its docs
    order = {"Overview": 0}
    index.sort(key=lambda r: (order.get(r[0], 1), r[0], r[1]))
    d.write_atomic(os.path.join(api, "symbols.tsv"),
                   "".join("%s\t%s\t%s\t%d\n" % x for x in symbols))
    d.write_atomic(os.path.join(api, "index.tsv"), "".join("%s\t%s\t%s\n" % r for r in index))
    d.write_atomic(os.path.join(api, "source.txt"), "%s at %s\n" % (P["repo"], tag))
    print("%s %s api: %d pages built, 0 up to date, %d failed; %d symbols"
          % (PROJ, tag, built, failed, len(symbols)), file=sys.stderr)
    return failed == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", choices=sorted(PROJECTS))
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--dest")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--jobs", type=int, default=1)  # (docsbuild passes it)
    a = ap.parse_args()
    global P, PROJ
    PROJ, P = a.project, PROJECTS[a.project]
    ok = True
    for t in a.tags:
        ok = build(t, a.dest, a.force) and ok
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
