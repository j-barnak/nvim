"""Linux kernel source oracle: every name a driver / kernel developer
touches, from the kernel tree at the version :Docs shows for `linux` (see
oracle_common.py for the module interface and what "found" means).

Extracted (kind):
  export          EXPORT_SYMBOL*(name) anywhere but tools/ samples/ scripts/
  kdoc:<kind>     kernel-doc'd names in include/ (function, struct, union,
                  enum, typedef, define)
  field:<ops>     the fields of the driver ops structs (OPS_STRUCTS below,
                  plus every v4l2_*_ops and snd_soc_*_{ops,driver})
  macro:driver    module_*_driver() helper macros
  abi             Documentation/ABI What: paths (sysfs, debugfs, configfs...)
  kconfig         Kconfig symbols that Documentation/ mentions (CONFIG_X)
  dt:compatible   DT compatible strings: from the bindings (documented) and
                  from drivers' of_device_id tables (the rest)
  syscall         SYSCALL_DEFINEn / COMPAT_SYSCALL_DEFINEn names (documented
                  when Documentation/ writes name(2) or sys_name; Source API
                  name sys_<name>)
  tracepoint      TRACE_EVENT* / DEFINE_EVENT* event names
  ioctl           #define X _IO/_IOR/_IOW/_IOWR/_IOC(...) in any header
  uapi:<k>        every macro/struct/union/enum/enumerator/typedef/function
                  of include/uapi and arch/*/include/uapi (Universal Ctags)
  bootparam       kernel-parameters.txt entries and __setup/early_param names
  module_param    module_param*() names: "mod.param" spellings that
                  kernel-parameters.txt defines, the bare name otherwise
  decl:<k>        every other public declaration in include/ (ctags:
                  macro, function, prototype, struct, union, enum,
                  enumerator, typedef, variable)
The header-wide kinds (uapi, decl) and the other source-only names go
through the runner's fast path (FAST_SOURCE_ONLY): Source API membership and
a batched rg over the set's pages, with real greps on a 1/50 sample.

Classified from the tree at the tag: a kernel-doc comment (anywhere in the
tree) is a definition (need=def); a name Documentation/ only mentions is
need=mention; a binding or ABI entry is a definition; anything else is
source-only.
"""
import os
import re

import oracle_common as C

PROJECT = "linux"
SCOPE = "linux"
URL = "https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git"
OPS_STRUCTS = [
    "file_operations", "platform_driver", "pci_driver", "usb_driver", "i2c_driver", "spi_driver",
    "net_device_ops", "blk_mq_ops", "drm_driver", "iio_info", "regulator_ops", "clk_ops", "pinctrl_ops",
    "pinmux_ops", "pinconf_ops", "gpio_chip", "watchdog_ops", "watchdog_info", "rtc_class_ops", "hwmon_ops",
    "hwmon_chip_info", "thermal_zone_device_ops", "led_classdev", "power_supply_desc", "virtio_driver",
    "vfio_device_ops", "uio_info", "irq_chip", "irq_domain_ops", "dma_device", "ethtool_ops", "phy_driver",
    "uart_ops", "tty_operations", "fb_ops", "block_device_operations", "super_operations",
    "inode_operations", "address_space_operations", "dentry_operations", "proc_ops", "seq_operations",
    "kernel_param_ops", "device_driver", "bus_type", "dev_pm_ops", "miscdevice", "input_dev",
    "mtd_info", "nand_controller_ops", "spi_controller", "i2c_algorithm", "rproc_ops",
    "rpmsg_driver", "drm_crtc_funcs", "drm_crtc_helper_funcs", "drm_plane_funcs", "drm_connector_funcs",
    "drm_encoder_funcs", "drm_mode_config_funcs", "snd_pcm_ops", "security_hook_list", "nf_hook_ops",
    "file_system_type", "configfs_item_operations", "kobj_type", "sysfs_ops", "attribute_group",
    "skcipher_alg", "shash_alg", "ahash_alg", "aead_alg", "dma_buf_ops", "vm_operations_struct",
    "ftrace_ops", "kprobe", "notifier_block", "work_struct", "timer_list", "hrtimer",
]
OPS_GLOBS = [r"v4l2_\w+_ops", r"snd_soc_\w+_(?:ops|driver)"]
FAST_SOURCE_ONLY = 50   # real :DocsGrep for 1 in 50 source-only names (crc32)
EXPORT_RE = r"\bEXPORT_SYMBOL(?:_GPL)?(?:_NS(?:_GPL)?)?(?:_FOR_MODULES|_GPL_FOR_MODULES)?\s*\(\s*([A-Za-z_]\w*)"


def version():
    d = os.path.join(C.DATA, "linux")
    vs = [v for v in os.listdir(d) if re.match(r"^v\d", v) and os.path.isfile(os.path.join(d, v, "site", "symbols.tsv"))]
    vs.sort(key=lambda v: tuple(int(x) for x in re.findall(r"\d+", v)))
    return os.environ.get("ORACLE_LINUX_VERSION") or vs[-1]


def tree():
    v = version()
    full = os.path.join(C.SRC, "linux", v)
    if os.path.isdir(os.path.join(full, "include")) and C.tree_tag(full) == v:
        return full
    return C.sparse_tree("linux", URL, v, ["/include/", "/Documentation/", "/drivers/", "/sound/", "/net/",
                                           "/fs/", "/kernel/", "/mm/", "/lib/", "/block/", "/crypto/", "/security/",
                                           "/virt/", "/arch/", "Kconfig*"])


# ── extraction ──────────────────────────────────────────────────────────────

SKIP_DIRS = ["!tools/**", "!samples/**", "!scripts/**", "!Documentation/**"]


def _exports(tree):
    rows, seen = [], set()
    args = ["-n", "--no-heading", "-g", "*.c", "-g", "*.h", "-g", "*.S", "-g", "*.rs"]
    for g in SKIP_DIRS:
        args += ["-g", g]
    for ln in C.rg(args + ["-e", EXPORT_RE, "."], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        for m in re.finditer(EXPORT_RE, text):
            nm = m.group(1)
            if nm not in seen and not nm.startswith("__ksym"):
                seen.add(nm)
                rows.append(dict(name=nm, kind="export", where="%s:%s" % (rel.lstrip("./"), lnum)))
    return rows


def _ops_names(tree):
    names = set(OPS_STRUCTS)
    pat = r"^\s*struct\s+(%s)\s*\{" % "|".join(OPS_GLOBS)
    for ln in C.rg(["-o", "--no-filename", "--no-line-number", "-g", "*.h", "-e", pat, "include"], cwd=tree):
        m = re.match(pat, ln)
        if m:
            names.add(m.group(1))
    return sorted(names)


def _abi(tree):
    rows, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-e", r"^What:\s*\S", "Documentation/ABI"], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        p = text.split(":", 1)[1].strip()
        if p and p not in seen and len(p) < 200:
            seen.add(p)
            rows.append(dict(name=p, kind="abi", where="%s:%s" % (rel, lnum), cls="documented", need="def",
                             evidence="%s:%s What:" % (rel, lnum)))
    return rows


def _kconfig(tree):
    rows, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-g", "Kconfig*", "-g", "!Documentation/**", "-g", "!tools/**",
                    "-e", r"^\s*(?:menu)?config\s+[A-Z0-9_]+\s*$", "."], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        nm = "CONFIG_" + text.split()[-1]
        if nm not in seen:
            seen.add(nm)
            rows.append(dict(name=nm, kind="kconfig", where="%s:%s" % (rel.lstrip("./"), lnum)))
    return rows


COMPAT = r"[a-z0-9][a-z0-9-]*,[A-Za-z0-9][\w.+-]*"


def _dt(tree):
    bind = "Documentation/devicetree/bindings"
    doc = {}
    for ln in C.rg(["-n", "--no-heading", "-e", r"(?:^\s*(?:-\s+)?(?:const:\s*)?['\"]?(%s)['\"]?\s*(?:#.*)?$)|(?:compatible\s*=\s*\"(%s)\")" % (COMPAT, COMPAT), bind], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        for m in re.finditer(r"['\"]?(%s)['\"]?" % COMPAT, text):
            c = m.group(1)
            if c.count(",") == 1 and c not in doc and not c.startswith(("http", "linux,")) or (c.startswith("linux,") and c not in doc):
                doc[c] = "%s:%s" % (rel, lnum)
    files = {}
    for dp, _dn, fns in os.walk(os.path.join(tree, bind)):
        for f in fns:
            if f.endswith(".yaml"):
                files[f[:-5]] = os.path.relpath(os.path.join(dp, f), tree)
    rows = []
    for c, w in sorted(doc.items()):
        r = dict(name=c, kind="dt:compatible", where=w, cls="documented", need="def", evidence=w + " binding")
        if c in files:
            r["file"] = "/%s." % c   # its binding page (rendered/ .md or bindings/ .yaml)
            r["file_query"] = c
        rows.append(r)
    seen = set(doc)
    for ln in C.rg(["-n", "--no-heading", "-g", "*.c", "-g", "*.h", "-e", r"\.compatible\s*=\s*\"(%s)\"" % COMPAT,
                    "drivers", "sound", "arch", "net", "fs", "kernel"], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.search(r"\.compatible\s*=\s*\"(%s)\"" % COMPAT, text)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            rows.append(dict(name=m.group(1), kind="dt:compatible", where="%s:%s" % (rel, lnum), cls="source-only", need="def"))
    return rows


def extract(tree):
    rows = []
    kd = C.kerneldoc(tree, ["include"], globs=("*.h",))
    code = {}

    def declared(rel, nm):
        """Is `nm` in the header's code (not only in its comments)? The
        kernel-doc head parser also takes "Inputs:" / "add_dev: ..." lines
        of a comment's prose for a name."""
        if rel not in code:
            try:
                with open(os.path.join(tree, rel), encoding="utf-8", errors="replace") as fh:
                    t = fh.read()
            except OSError:
                t = ""
            code[rel] = re.sub(r"/\*.*?\*/|//[^\n]*", " ", t, flags=re.S)
        return re.search(r"(?<!\w)%s(?!\w)" % re.escape(nm), code[rel]) is not None
    for nm, ents in list(kd.items()):
        if not any(declared(e[0], nm) for e in ents):
            del kd[nm]
    for nm, ents in kd.items():
        rel, line, kind, _m = ents[0]
        rows.append(dict(name=nm, kind="kdoc:" + kind, where="%s:%d" % (rel, line), cls="documented", need="def",
                         api=True, evidence="%s:%d kernel-doc" % (rel, line)))
    have = set(kd)
    rows += [r for r in _exports(tree) if r["name"] not in have]
    structs = C.find_structs(tree, _ops_names(tree), ["include"])
    for s, (rel, line, fields) in sorted(structs.items()):
        for f in dict.fromkeys(fields):
            rows.append(dict(name=f, kind="field:" + s, parent=s, member=True, where="%s:%d" % (rel, line)))
    rows += [dict(name=n, kind="macro:driver", where=w) for n, w in _module_driver_macros(tree)]
    rows += _abi(tree)
    rows += _kconfig(tree)
    rows += _dt(tree)
    have = {r["name"] for r in rows}
    for extra in (_syscalls, _tracepoints, _bootparams, _module_params, _headers):
        for r in extra(tree):
            if r["name"] not in have:
                have.add(r["name"])
                rows.append(r)
    return rows


NOT_KERNEL = ["-g", "!tools/**", "-g", "!samples/**", "-g", "!Documentation/**", "-g", "!scripts/**"]


def _doc_text(tree, rel):
    try:
        with open(os.path.join(tree, rel), encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


_DOCREFS = {}


def _doc_refs(tree):
    """Names Documentation/ writes as name(2) and as sys_name."""
    if tree not in _DOCREFS:
        man2, sysn = set(), set()
        for ln in C.rg(["-o", "-I", "--no-filename", "--no-line-number", "-g", "!translations/**",
                        "-e", r"\b[a-z_][a-z0-9_]*\(2\)|\bsys_[a-z0-9_]+", "Documentation"], cwd=tree):
            if ln.endswith("(2)"):
                man2.add(ln[:-3])
            else:
                sysn.add(ln[4:])
        _DOCREFS[tree] = (man2, sysn)
    return _DOCREFS[tree]


def _syscalls(tree):
    man2, sysn = _doc_refs(tree)
    rx = r"\b(?:COMPAT_)?SYSCALL_DEFINE\d\(\s*(\w+)"
    out, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-g", "*.c", "-g", "*.h"] + NOT_KERNEL + ["-e", rx, "."], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.search(rx, text)
        if not m or m.group(1) in seen:
            continue
        n = m.group(1)
        seen.add(n)
        w = "%s:%s" % (rel.lstrip("./"), lnum)
        if n in man2:
            out.append(dict(name=n, kind="syscall", where=w, cls="documented", need="mention",
                            evidence="Documentation/ writes %s(2)" % n, api_name="sys_" + n))
        elif n in sysn:
            out.append(dict(name="sys_" + n, kind="syscall", where=w, cls="documented", need="mention",
                            evidence="Documentation/ writes sys_%s" % n))
        else:
            out.append(dict(name=n, kind="syscall", where=w, cls="source-only", need="def", api_name="sys_" + n))
    return out


def _tracepoints(tree):
    rx = r"^\s*(?:TRACE_EVENT\w*|DEFINE_EVENT\w*)\(\s*(\w+)(?:\s*,\s*(\w+))?"
    out, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-g", "*.h", "-g", "*.c"] + NOT_KERNEL + ["-e", rx, "."], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.search(rx, text)
        if not m:
            continue
        # DEFINE_EVENT(template, name, ...): the second argument is the event
        n = m.group(2) if text.lstrip().startswith("DEFINE_EVENT") and m.group(2) else m.group(1)
        if n in seen or n in ("name", "call", "template", "system"):
            continue
        seen.add(n)
        out.append(dict(name=n, kind="tracepoint", where="%s:%s" % (rel.lstrip("./"), lnum)))
    return out


def _kparams(tree):
    """{entry: line} of Documentation/admin-guide/kernel-parameters.txt."""
    rel = "Documentation/admin-guide/kernel-parameters.txt"
    out = {}
    for i, ln in enumerate(_doc_text(tree, rel).split("\n"), 1):
        # "\tname=\t[KNL] ..." / "\tnokaslr\t\t[KNL,EARLY]" (the restriction
        # legend at the top, "\tAPPARMOR AppArmor support is enabled.", has no [...])
        m = re.match(r"^\t([A-Za-z0-9_][\w.\-/]*[\w])(?:=\S*)?\s*(?:\[|$)", ln) or \
            re.match(r"^\t([A-Za-z0-9_][\w.\-/]*[\w])=", ln)
        if m:
            out.setdefault(m.group(1), i)
    return out


def _bootparams(tree):
    kp = _kparams(tree)
    rel = "Documentation/admin-guide/kernel-parameters.txt"
    out = []
    for n, i in sorted(kp.items()):
        out.append(dict(name=n, kind="bootparam", where="%s:%d" % (rel, i), cls="documented", need="def",
                        evidence="%s:%d" % (rel, i)))
    rx = r"\b(?:__setup|early_param|__setup_param)\(\s*\"([^\"=]+)=?\""
    seen = set(kp)
    for ln in C.rg(["-n", "--no-heading", "-g", "*.c"] + NOT_KERNEL + ["-e", rx, "."], cwd=tree):
        rel2, lnum, text = ln.split(":", 2)
        for m in re.finditer(rx, text):
            n = m.group(1)
            if n not in seen:
                seen.add(n)
                out.append(dict(name=n, kind="bootparam", where="%s:%s" % (rel2.lstrip("./"), lnum)))
    return out


def _module_params(tree):
    kp = _kparams(tree)
    full = {}
    for e in kp:
        if "." in e:
            full.setdefault(e.rsplit(".", 1)[1], []).append(e)
    rx = r"\b(?:module_param\w*|core_param\w*)\(\s*(\w+)"
    out, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-g", "*.c", "-g", "*.h"] + NOT_KERNEL + ["-e", rx, "."], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.search(rx, text)
        if not m or m.group(1) in ("name", "value", "var"):
            continue
        p = m.group(1)
        w = "%s:%s" % (rel.lstrip("./"), lnum)
        for e in full.get(p, []):
            if e not in seen:
                seen.add(e)
                out.append(dict(name=e, kind="module_param", where=w, cls="documented", need="def",
                                evidence="kernel-parameters.txt:%d" % kp[e]))
        if p not in seen:
            seen.add(p)
            out.append(dict(name=p, kind="module_param", where=w))
    return out


CTAGS_KINDS = {"macro": "macro", "function": "function", "prototype": "function", "struct": "struct",
               "union": "union", "enum": "enum", "enumerator": "enumerator", "typedef": "typedef",
               "variable": "variable", "externvar": "variable"}


def _ctags(tree, paths):
    import subprocess
    import tempfile
    paths = [p for p in paths if os.path.isdir(os.path.join(tree, p))]
    with tempfile.NamedTemporaryFile("r", suffix=".tags", dir=C.WORK, delete=False) as fh:
        tags = fh.name
    try:
        subprocess.run(["nice", "ctags", "-R", "-f", tags, "--languages=C", "--langmap=C:.h", "--kinds-C=defgpstuvx",
                        "--fields=+nK", "--extras=-F"] + paths, cwd=tree, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3600)
        out = []
        with open(tags, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                if ln.startswith("!"):
                    continue
                # name<TAB>file<TAB>/pattern/;"<TAB>kind<TAB>line:N (the
                # pattern itself may hold tabs)
                head, sep, tail = ln.rstrip("\n").rpartition(';"\t')
                if not sep:
                    continue
                f = head.split("\t", 2) + tail.split("\t")
                if len(f) < 4 or not re.match(r"^[A-Za-z_]\w*$", f[0]) or f[0].startswith(("__UAPI_DEF", "__anon")) \
                        or re.match(r"^_*[A-Z0-9_]*_H_*$", f[0]):
                    continue   # (include guards, ctags' names for anonymous types)
                k = CTAGS_KINDS.get(f[3])
                ln_ = next((x[5:] for x in f[4:] if x.startswith("line:")), "")
                if k:
                    out.append((f[0], k, f[1], ln_, f[2]))
        return out
    finally:
        os.unlink(tags)


IOCTL_RX = r"^\s*#\s*define\s+(\w+)\s+_IO(?:R|W|WR|C)?\s*\("


def _headers(tree):
    """ioctl numbers, uapi:<k> and decl:<k> rows (first spelling of each name)."""
    uapi = ["include/uapi"] + sorted(os.path.join("arch", a, "include", "uapi") for a in os.listdir(os.path.join(tree, "arch"))
                                     if os.path.isdir(os.path.join(tree, "arch", a, "include", "uapi")))
    ioctls = set()
    for ln in C.rg(["-o", "-I", "--no-filename", "--no-line-number", "-g", "*.h", "-e", IOCTL_RX, "include"]
                   + [os.path.dirname(u) for u in uapi[1:]], cwd=tree):
        m = re.match(IOCTL_RX, ln)
        if m:
            ioctls.add(m.group(1))
    out, seen = [], set()
    for group, paths in (("uapi", uapi), ("decl", ["include"])):
        for n, k, rel, lnum, pat in _ctags(tree, paths):
            if n in seen or (group == "decl" and rel.startswith("include/uapi/")):
                continue
            seen.add(n)
            w = "%s:%s" % (rel, lnum)
            if k == "macro" and n in ioctls:
                out.append(dict(name=n, kind="ioctl", where=w))
            elif group == "decl" and rel.startswith("include/dt-bindings/"):
                out.append(dict(name=n, kind="decl:dt-binding", where=w))
            else:
                out.append(dict(name=n, kind="%s:%s" % (group, k), where=w))
    return out


def _module_driver_macros(tree):
    out, seen = [], set()
    for ln in C.rg(["-n", "--no-heading", "-g", "*.h", "-g", "*.c", "-e", r"#\s*define\s+(module_\w*driver)\s*\(",
                    "include", "drivers", "sound", "net"], cwd=tree):
        rel, lnum, text = ln.split(":", 2)
        m = re.search(r"#\s*define\s+(module_\w*driver)\s*\(", text)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            out.append((m.group(1), "%s:%s" % (rel, lnum)))
    return out


# ── classification ─────────────────────────────────────────────────────────

_KDOC_ALL = {}


def classify(rows, docs):
    tree = docs.tree
    if tree not in _KDOC_ALL:
        dirs = [d for d in sorted(os.listdir(tree)) if os.path.isdir(os.path.join(tree, d))
                and d not in ("Documentation", "tools", "samples", "scripts", "LICENSES", "usr", ".git")]
        _KDOC_ALL[tree] = C.kerneldoc(tree, dirs)
    kdoc = _KDOC_ALL[tree]
    # (only what kernel.org renders: not conf.py, *.pl scripts, the
    # *.exceptions files of the uapi parsers, xdr specs ...)
    words = docs.tokens(["Documentation"], exclude=("translations/**", "*.py", "*.pl", "*.sh", "*.exceptions", "*.x",
                                                    "*.awk", "*.c", "Makefile", "*.svg", "*.dot"))
    struct_words = {}
    for r in rows:
        k, n = r["kind"], r["name"]
        if r.get("cls"):
            continue
        r["need"] = "def"
        if k.startswith("field:"):
            st = r["parent"]
            kd = [e for e in kdoc.get(st, []) if n in e[3]]
            if kd:
                r["cls"], r["evidence"] = "documented", "%s:%d kernel-doc @%s" % (kd[0][0], kd[0][1], n)
                continue
            if st not in struct_words:
                files = C.rg(["-l", "-g", "!translations/**", "-w", "-e", st, "Documentation"], cwd=tree)
                ws = set()
                for f in files:
                    try:
                        with open(os.path.join(tree, f), encoding="utf-8", errors="replace") as fh:
                            ws.update(re.findall(r"(?:->|\.)\s*([A-Za-z_]\w*)", fh.read()))
                    except OSError:
                        pass
                struct_words[st] = ws
            if n in struct_words[st]:
                r["cls"], r["need"], r["evidence"] = "documented", "mention", "Documentation/ mentions %s with .%s" % (st, n)
            else:
                r["cls"] = "source-only"
            continue
        kd = kdoc.get(n)
        if kd and k != "kconfig":
            r["cls"], r["api"], r["evidence"] = "documented", True, "%s:%d kernel-doc" % (kd[0][0], kd[0][1])
        elif n in words and (k == "kconfig" or (_identifier_like(n) and
                                                 (k != "module_param" or n in _param_refs(tree)))):
            r["cls"], r["need"], r["evidence"] = "documented", "mention", "Documentation/ mentions it"
        else:
            r["cls"] = "source-only"
    # Kconfig: only the symbols Documentation/ mentions (the spec's list)
    rows = [r for r in rows if r["kind"] != "kconfig" or r["cls"] == "documented"]
    return rows


def _identifier_like(n):
    """A name Documentation/ can mention as itself, not as a prose word:
    "down", "drain", "WC", "s1" are words; kmalloc_array, FS_IOC_GETFLAGS,
    sched_switch are names."""
    return len(n) >= 4 and (bool(re.search(r"[_0-9]", n)) or (n.isupper() and len(n) >= 5) or
                            bool(re.search(r"[a-z][A-Z]", n)))


_PREFS = {}


def _param_refs(tree):
    """Parameter spellings Documentation/ uses: "name=" and "<mod>.name"."""
    if tree not in _PREFS:
        s = set()
        for ln in C.rg(["-o", "-I", "--no-filename", "--no-line-number", "-g", "!translations/**",
                        "-e", r"\b\w+=|\b[\w-]+\.\w+\b", "Documentation"], cwd=tree):
            s.add(ln.rstrip("=").rsplit(".", 1)[-1])
        _PREFS[tree] = s
    return _PREFS[tree]


def expected_page(row):
    k = row["kind"]
    if k == "abi":
        return r"admin-guide/abi"
    if k == "dt:compatible":
        return r"devicetree/"
    ev = row.get("evidence", "")
    m = re.match(r"^(\S+?):\d+ kernel-doc", ev)
    if m:
        return r"api/%s\.md|site/" % re.escape(m.group(1))
    return None
