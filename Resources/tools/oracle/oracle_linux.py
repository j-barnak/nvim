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
    return rows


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
    words = docs.tokens(["Documentation"], exclude=("translations/**",))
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
        elif n in words:
            r["cls"], r["need"], r["evidence"] = "documented", "mention", "Documentation/ mentions it"
        else:
            r["cls"] = "source-only"
    # Kconfig: only the symbols Documentation/ mentions (the spec's list)
    rows = [r for r in rows if r["kind"] != "kconfig" or r["cls"] == "documented"]
    return rows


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
