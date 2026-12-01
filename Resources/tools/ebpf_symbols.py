#!/usr/bin/env python3
"""symbols.tsv for the eBPF ABI reference clone (github.com/isovalent/ebpf-docs).

    ebpf_symbols.py CLONE_DIR      writes CLONE_DIR/symbols.tsv (atomically)

The reference is one markdown page per name, named after it, so the page
paths ARE the index: docs/linux/helper-function/bpf_ringbuf_reserve.md is the
helper bpf_ringbuf_reserve. Each row is

    name<TAB>kind<TAB>path relative to CLONE_DIR<TAB>line of the page's h1 as shown

which is the layout :DocsSymbol reads from a downloaded version directory
(lua/config/docs/search.lua, version_symbol_files: <vdir>/symbols.tsv).
Kinds, by directory:

  linux/helper-function/      helper            bpf_ringbuf_reserve
  linux/kfuncs/               kfunc             bpf_obj_new_impl
  linux/map-type/             map type          BPF_MAP_TYPE_RINGBUF
  linux/program-type/         program type      BPF_PROG_TYPE_XDP
  linux/program-type/*/       struct_ops        tcp_congestion_ops
  linux/syscall/              syscall command   BPF_MAP_CREATE
  ebpf-library/libbpf/userspace/  libbpf function   bpf_object__open_file
  ebpf-library/libbpf/ebpf/   libbpf eBPF-side  BPF_CORE_READ
  ebpf-library/libxdp/functions/  libxdp function   xdp_program__attach
  ebpf-library/scx/           scx               scx_bpf_dsq_insert

A page whose front matter or h1 names a different identifier keeps the file
name (the URL the site uses). index.md files and directories not listed above
are not names.
"""
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import mkdocs_md  # noqa: E402
except Exception:
    mkdocs_md = None

KINDS = [
    ("docs/linux/helper-function/", "helper"),
    ("docs/linux/kfuncs/", "kfunc"),
    ("docs/linux/map-type/", "map type"),
    ("docs/linux/program-type/", "program type"),
    ("docs/linux/syscall/", "syscall command"),
    ("docs/ebpf-library/libbpf/userspace/", "libbpf function"),
    ("docs/ebpf-library/libbpf/ebpf/", "libbpf eBPF-side"),
    ("docs/ebpf-library/libxdp/functions/", "libxdp function"),
    ("docs/ebpf-library/scx/", "scx"),
]


def h1_line(path):
    """The h1's line as the viewer shows the page: after the mkdocs pre-pass
    (mkdocs_md.py) and with the front matter dropped."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return 1
    if mkdocs_md is not None:
        text = mkdocs_md.convert(text)
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for j in range(1, min(len(lines), 80)):
            if lines[j].strip() == "---":
                lines = lines[j + 1:]
                break
    for k in range(len(lines)):
        if re.match(r"#\s", lines[k]):
            return k + 1
    return 1


def rows(clone):
    out = []
    for prefix, kind in KINDS:
        top = os.path.join(clone, prefix)
        if not os.path.isdir(top):
            continue
        for root, dirs, files in os.walk(top):
            dirs.sort()
            rel_dir = os.path.relpath(root, clone).replace(os.sep, "/") + "/"
            k = kind
            if kind == "program type" and rel_dir != prefix:
                k = "struct_ops"       # program-type/BPF_PROG_TYPE_STRUCT_OPS/<ops>.md
            for fn in sorted(files):
                if not fn.endswith(".md") or fn == "index.md":
                    continue
                name = fn[:-3]
                rel = rel_dir + fn
                out.append((name, k, rel, h1_line(os.path.join(root, fn))))
    return out


def main(clone):
    clone = os.path.abspath(clone)
    rs = rows(clone)
    if not rs:
        sys.stderr.write("ebpf_symbols: no reference pages under %s/docs\n" % clone)
        return 1
    fd, tmp = tempfile.mkstemp(dir=clone, prefix=".symbols")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        for r in rs:
            fh.write("%s\t%s\t%s\t%d\n" % r)
    os.chmod(tmp, 0o644)
    os.replace(tmp, os.path.join(clone, "symbols.tsv"))
    sys.stderr.write("ebpf_symbols: %d symbols\n" % len(rs))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.stderr.write(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
