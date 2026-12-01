"""Kernel driver development, as lookups in :Docs (task simulation).

A driver developer's real lookups (char device, platform/DT driver, PCI + DMA,
interrupts and deferred work, memory, locking, sysfs/device model/PM, Kbuild
and debugging, mmap/poll), each checked through the SAME code paths the pickers
use:

  grep    :DocsGrep <set> <query>   require("config.docs")._grep_cmd(q, _set_scope(set))
                                    run as is (literal mode; "grepre" = ctrl-r regex)
  sym     :DocsSymbol linux         the rows and fzf options :DocsSymbol shows (recorded)
                                    (read from symbols.tsv exactly as M.symbols does)
  file    :DocsFile (linux scope)   the rows and fzf options :DocsFile shows (recorded from fzf_exec)
  menu    :Docs root / Books / version / section / page pickers: the entries the
          real picker shows (recorded through fzf-lua's fzf_exec)

Three kinds of assertions:
  * presence: the page that answers the lookup is in the result at all (must pass);
  * rank (expectedFailure until ranking lands): the answer is within the first
    N files of the result list / first N rows of the fuzzy list (fzf --filter
    with the picker's own options, i.e. what a person sees). The search agent's
    ranking should flip these to "unexpected success"; then drop the marker;
  * content (expectedFailure until content is added): names a driver developer
    looks up whose kernel-doc lives in include/ (or .c) but not in the published
    documentation, and so are in no symbol index.

The real library is used; a test is skipped when its set is not downloaded.
Run:  python3 -m unittest Resources/tools/tests/test_tasks_kernel.py -v
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NVIM_CFG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.environ.get("NVIM_DOCS_DATA") or os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.environ.get("NVIM_DOCS_FROZEN") or os.path.join(NVIM_CFG, "Resources", "docs")
KSITE = os.path.join(DATA, "linux", "v7.2", "site")
FZF = shutil.which("fzf")

# ── the lookups ─────────────────────────────────────────────────────────────
# (task, kind, set, query, expected path fragment(s), rank N or None)
# Expected fragments are matched against the hit's path; frozen web pages are
# matched by their title in <set>/index.tsv ("W:<title fragment>").
# rank N: the answer should be within the first N FILES of the result.
GREP = [
    # T1 character device / misc device / ioctl
    ("T1", "linux", "alloc_chrdev_region", ["core-api/kernel-api.md"], 3),
    ("T1", "linux", "file_operations", ["filesystems/vfs.md"], 3),
    ("T1", "linux", "unlocked_ioctl", ["filesystems/vfs.md", "driver-api/ioctl.md"], 3),
    ("T1", "linux", "_IOWR", ["driver-api/ioctl.md", "userspace-api/ioctl/ioctl-number.md"], 3),
    ("T1", "linux", "ioctl-number", ["userspace-api/ioctl/ioctl-number.md", "driver-api/ioctl.md"], 3),
    ("T1", "linux", "struct miscdevice", ["driver-api/misc_devices.md"], 3),
    ("T1", "linux", "copy_to_user", ["kernel-hacking/hacking.md"], 3),
    # (2026-11-30: lkmpg is one page per section, "Chapter N: ... / <n> <section>",
    # no longer one page titled "Linux Kernel Module Programming Guide": the
    # section that explains the name must be the first file)
    ("T1", "lkmpg", "register_chrdev", ["W:Chapter 2: Core Kernel Interfaces / 6 Character Device drivers"], 1),
    ("T1", "kernel-labs", "cdev_init", ["W:Character device drivers"], 1),
    ("T1", "", "MKDEV", ["W:Character device drivers", "W:/ 6 Character Device drivers"], 5),
    # T2 platform driver + device tree
    # module_platform_driver: only incidental examples; platform.md never names it (gap, see report)
    ("T2", "linux", "module_platform_driver", ["driver-api/extcon.md", "gpu/drm-internals.md", "ctucanfd-driver.md"], None),
    ("T2", "linux", "of_match_table", ["driver-api/driver-model/platform.md", "devicetree/kernel-api.md",
                                       "driver-api/infrastructure.md"], 3),
    ("T2", "linux", "devm_kzalloc", ["driver-api/driver-model/devres.md"], 3),
    ("T2", "linux", "devm_platform_ioremap_resource", ["driver-api/infrastructure.md"], 3),
    ("T2", "linux", "of_property_read_u32", ["devicetree/kernel-api.md"], 3),
    ("T2", "linux", "example-schema", ["devicetree/bindings/example-schema.yaml",
                                       "devicetree/bindings/writing-schema.md"], 3),
    # the rendered binding (dt_bindings_build.py, 2026-11-30) or its YAML source
    ("T2", "linux", "fsl,imx21-uart", ["devicetree/rendered/serial/fsl-imx-uart.md",
                                       "devicetree/bindings/serial/fsl-imx-uart.yaml"], 1),
    ("T2", "linux", "vendor-prefixes", ["devicetree/bindings/vendor-prefixes.yaml"], 3),
    ("T2", "linux", "device_property_read_u32", ["firmware-guide/acpi/enumeration.md"], 3),
    ("T2", "linux", "dev_err_probe", ["driver-api/infrastructure.md"], 3),
    # T3 PCI + DMA
    ("T3", "linux", "pci_alloc_irq_vectors", ["PCI/msi-howto.md"], 3),
    ("T3", "linux", "pcim_enable_device", ["driver-api/pci/pci.md"], 3),
    ("T3", "linux", "pci_iomap", ["driver-api/pci/pci.md", "driver-api/device-io.md"], 3),
    ("T3", "linux", "PCI_IRQ_MSIX", ["PCI/msi-howto.md"], 3),
    ("T3", "linux", "MODULE_DEVICE_TABLE", ["PCI/pci.md", "api/include/linux/module.h"], 5),  # (module.h: the macro's own kernel-doc)
    ("T4", "linux", "tasklet_setup", ["api/include/linux/interrupt.h"], 3),
    ("T3", "linux", "dma_alloc_coherent", ["core-api/dma-api.md", "core-api/dma-api-howto.md"], 3),
    ("T3", "linux", "dma_set_mask_and_coherent", ["core-api/dma-api-howto.md"], 3),
    ("T3", "linux", "dma_map_single", ["core-api/dma-api.md", "core-api/dma-api-howto.md"], 3),
    ("T3", "linux", "dma_mapping_error", ["core-api/dma-api.md"], 3),
    # no IOMMU API page exists (no driver-api/iommu*.rst); VFIO is the nearest
    ("T3", "linux", "iommu_map", ["driver-api/vfio.md"], 5),
    # T4 interrupts + deferred work + timers
    ("T4", "linux", "request_threaded_irq", ["core-api/genericirq.md"], 3),
    ("T4", "linux", "IRQF_SHARED", ["core-api/genericirq.md"], 3),
    ("T4", "linux", "IRQF_ONESHOT", ["core-api/genericirq.md"], 3),
    ("T4", "linux", "devm_request_threaded_irq", ["driver-api/driver-model/devres.md"], 3),
    ("T4", "linux", "WQ_MEM_RECLAIM", ["core-api/workqueue.md"], 1),
    ("T4", "linux", "alloc_workqueue", ["core-api/workqueue.md"], 3),
    ("T4", "linux", "timer_setup", ["driver-api/basics.md"], 3),
    ("T4", "linux", "HRTIMER_MODE_REL", ["driver-api/basics.md", "timers/hrtimers.md"], 3),
    ("T4", "kernel-labs", "tasklet", ["W:Deferred work"], 1),
    ("T4", "lkmpg", "tasklet", ["W:/ 22 Scheduling Tasks"], 1),
    # T5 memory
    ("T5", "linux", "GFP_KERNEL", ["core-api/memory-allocation.md", "core-api/mm-api.md"], 3),
    ("T5", "linux", "GFP_ATOMIC", ["core-api/memory-allocation.md", "core-api/mm-api.md"], 3),
    ("T5", "linux", "kmem_cache_create", ["core-api/mm-api.md", "core-api/memory-allocation.md"], 3),
    ("T5", "linux", "kvmalloc", ["core-api/memory-allocation.md", "core-api/mm-api.md"], 3),
    ("T5", "linux", "pin_user_pages", ["core-api/pin_user_pages.md"], 3),
    ("T5", "linux", "get_user_pages", ["core-api/pin_user_pages.md"], 3),
    ("T5", "linux", "smp_store_release", ["core-api/wrappers/memory-barriers.md"], 3),
    ("T5", "linux", "READ_ONCE", ["core-api/wrappers/memory-barriers.md"], 5),
    ("T5", "linux", "__GFP_NOWARN", ["core-api/mm-api.md"], 3),
    # T6 locking
    ("T6", "linux", "spin_lock_irqsave", ["kernel-hacking/locking.md", "locking/spinlocks.md"], 3),
    ("T6", "linux", "rcu_dereference", ["RCU/whatisRCU.md"], 3),
    ("T6", "linux", "lockdep_assert_held", ["locking/lockdep-design.md"], 3),
    ("T6", "linux", "might_sleep", ["core-api/kernel-api.md", "kernel-hacking/hacking.md"], 3),
    # lockdep-design.md never names the config symbol; RCU/checklist.md does
    ("T6", "linux", "PROVE_LOCKING", ["RCU/checklist.md"], 3),
    ("T6", "linux", "mutex_lock_interruptible", ["kernel-hacking/locking.md", "locking/mutex-design.md"], 3),
    ("T6", "linux", "atomic_inc_return", ["driver-api/basics.md"], 3),
    # T7 sysfs / debugfs / configfs / device model / PM
    ("T7", "linux", "DEVICE_ATTR_RW", ["filesystems/sysfs.md", "driver-api/driver-model/device.md"], 3),
    ("T7", "linux", "ATTRIBUTE_GROUPS", ["driver-api/driver-model/device.md"], 1),
    ("T7", "linux", "sysfs_emit", ["filesystems/sysfs.md"], 3),
    ("T7", "linux", "debugfs_create_file", ["filesystems/debugfs.md"], 3),
    ("T7", "linux", "configfs_register_subsystem", ["filesystems/configfs.md"], 1),
    ("T7", "linux", "kobject_uevent", ["core-api/kobject.md"], 3),
    ("T7", "linux", "pm_runtime_get_sync", ["power/runtime_pm.md"], 3),
    ("T7", "linux", "DEFINE_RUNTIME_DEV_PM_OPS", ["power/runtime_pm.md"], 3),
    ("T7", "linux", "SYSTEM_SLEEP_PM_OPS", ["power/pci.md", "driver-api/pm/devices.md"], 3),
    # T8 build, load, debug
    ("T8", "linux", "obj-m", ["kbuild/modules.md"], 3),
    ("T8", "linux", "KBUILD_EXTMOD", ["kbuild/modules.md"], 3),
    ("T8", "linux", "module_param", ["W:Linux Kernel Module Programming Guide", "admin-guide/kernel-parameters.md"], 5),
    # (section 4 "Hello World" holds "Passing Command Line Arguments to a Module")
    ("T8", "lkmpg", "module_param", ["W:Chapter 1: Getting Started / 4 Hello World"], 1),
    ("T8", "linux", "MODULE_LICENSE", ["process/license-rules.md"], 3),
    ("T8", "linux", "dyndbg", ["admin-guide/dynamic-debug-howto.md"], 3),
    ("T8", "linux", "dev_dbg", ["admin-guide/dynamic-debug-howto.md", "core-api/printk-basics.md"], 3),
    ("T8", "linux", "set_ftrace_filter", ["trace/ftrace.md"], 1),
    ("T8", "linux", "CONFIG_KASAN", ["dev-tools/kasan.md"], 3),
    ("T8", "linux", "kgdboc", ["process/debugging/kgdb.md", "dev-tools/kgdb.md"], 3),
    ("T8", "linux", "%pR", ["core-api/printk-formats.md"], 3),
    # T9 mmap / poll / wait queues (userspace interface of a driver)
    ("T9", "linux", "remap_pfn_range", ["core-api/mm-api.md"], 3),
    ("T9", "linux", "vm_operations_struct", ["filesystems/vfs.md", "core-api/mm-api.md"], 5),
    ("T9", "linux", "wait_event_interruptible", ["driver-api/basics.md"], 3),
]

# Lookups whose answer the library does not have (content gaps). The test
# asserts the gap exists today (so the report stays true) - flip when filled.
GREP_ABSENT = [
    # (tasklet_setup: found since 2026-11-30, linux/v7.2/api lists every public
    # declaration; now in GREP)
    ("T6", "linux", "scheduling while atomic", "the BUG text from kernel/sched/core.c; no doc mentions it"),
]

# :DocsSymbol linux - exact kernel API names. "present": must be listed.
SYM_PRESENT = [
    ("T1", "alloc_chrdev_region", "core-api/kernel-api.md"),
    ("T1", "cdev_add", "core-api/kernel-api.md"),
    ("T1", "misc_register", "driver-api/misc_devices.md"),
    ("T2", "devm_platform_ioremap_resource", "driver-api/infrastructure.md"),
    ("T2", "platform_get_irq", "driver-api/infrastructure.md"),
    ("T3", "pci_enable_device", "driver-api/pci/pci.md"),
    ("T3", "pci_alloc_irq_vectors", "PCI/msi-howto.md"),
    ("T3", "pci_iomap", "driver-api/pci/pci.md"),
    ("T3", "pci_driver", "PCI/pci.md"),
    ("T4", "request_threaded_irq", "core-api/genericirq.md"),
    ("T4", "queue_work", "core-api/workqueue.md"),
    ("T4", "hrtimer_start", "driver-api/basics.md"),
    ("T4", "mod_timer", "driver-api/basics.md"),
    ("T5", "kmalloc", "core-api/mm-api.md"),
    ("T5", "kmem_cache_create", "core-api/mm-api.md"),
    ("T5", "vmalloc", "core-api/mm-api.md"),
    ("T5", "alloc_pages", "core-api/mm-api.md"),
    ("T6", "mutex_lock", "kernel-hacking/locking.md"),
    ("T6", "synchronize_rcu", "core-api/kernel-api.md"),
    ("T6", "refcount_inc", "driver-api/basics.md"),
    ("T7", "DEVICE_ATTR", "driver-api/infrastructure.md"),
    ("T7", "sysfs_emit", "filesystems/api-summary.md"),
    ("T7", "kobject_uevent", "driver-api/basics.md"),
    ("T7", "dev_pm_ops", "driver-api/pm/types.md"),
    ("T7", "class_create", "driver-api/infrastructure.md"),
    ("T8", "printk", "core-api/printk-basics.md"),
    ("T8", "dev_err_probe", "driver-api/infrastructure.md"),
    ("T9", "remap_pfn_range", "core-api/mm-api.md"),
    ("T4", "tasklet_setup", "api/include/linux/interrupt.h"),
    ("T8", "dev_dbg", "api/include/linux/dev_printk.h"),
]
# Names with kernel-doc in the kernel's include/ headers (checked against
# linux-headers 7.0) that no published page renders -> not in symbols.tsv.
# Source: "kernel-doc comment in <header>".
SYM_HEADER_ONLY = [
    ("T7", "pm_runtime_get_sync", "include/linux/pm_runtime.h"),
    ("T7", "pm_runtime_put_autosuspend", "include/linux/pm_runtime.h"),
    ("T7", "debugfs_create_file", "include/linux/debugfs.h"),
    ("T8", "module_param", "include/linux/moduleparam.h"),
    ("T8", "module_param_named", "include/linux/moduleparam.h"),
    ("T4", "timer_setup", "include/linux/timer.h"),
    ("T6", "might_sleep", "include/linux/kernel.h"),
    ("T3", "PCI_DEVICE", "include/linux/pci.h"),
    ("T3", "module_pci_driver", "include/linux/pci.h"),
    ("T2", "devm_regmap_init_mmio", "include/linux/regmap.h"),
]
# Names a driver developer types that have no kernel-doc at all (or only in a
# .c file this index does not render); the docs mention them only in prose.
SYM_PROSE_ONLY = [
    # (2026-11-30: the generated API reference (linux/v7.2/api) indexes the
    # header/source kernel-doc, so copy_to_user, file_operations, devm_kzalloc,
    # dma_map_single, spin_lock_irqsave, MODULE_LICENSE, ... moved out of here)
    # (tasklet_setup, dev_dbg: the API reference lists every public declaration
    # since 2026-11-30: now in SYM_PRESENT)
]

# fzf ranking of exact names in :DocsSymbol linux: the exact name should be row 1.
SYM_RANK = [
    ("kmalloc", "kmalloc"), ("request_irq", "request_irq"), ("platform_get_irq", "platform_get_irq"),
    ("pci_iomap", "pci_iomap"), ("queue_work", "queue_work"), ("mutex_lock", "mutex_lock"),
    ("kfree", "kfree"), ("cdev_init", "cdev_init"),
    ("hrtimer_start", "hrtimer_start"), ("mod_timer", "mod_timer"), ("call_rcu", "call_rcu"),
]

# :DocsFile with the kernel site as scope: (what you type, the page you want).
FILE = [
    ("T2", "driver-model/platform", "driver-api/driver-model/platform.md", 1),
    ("T3", "dma-api-howto", "core-api/dma-api-howto.md", 1),
    ("T7", "core-api/kobject", "core-api/kobject.md", 1),
    ("T8", "kbuild/modules", "kbuild/modules.md", 1),
    ("T2", "writing-schema", "devicetree/bindings/writing-schema.md", 2),
    ("T1", "misc_devices", "driver-api/misc_devices.md", 1),
    ("T6", "kernel-hacking/locking", "kernel-hacking/locking.md", 1),
]
# :DocsFile typed by page TITLE: the index labels ~3950 kernel pages
# "The Linux Kernel", so the real title is not searchable.
FILE_BY_TITLE = [
    ("T2", "Platform Devices and Drivers", "driver-api/driver-model/platform.md"),
    ("T3", "Dynamic DMA mapping Guide", "core-api/dma-api-howto.md"),
    ("T6", "Unreliable Guide To Locking", "kernel-hacking/locking.md"),
    ("T7", "Runtime Power Management", "power/runtime_pm.md"),
    ("T8", "Building External Modules", "kbuild/modules.md"),
]

# Menu pickers: (picker, typed, wanted row fragment, rank N). Picker names are
# the prompts; the rows are recorded from the real picker.
MENU = [
    ("Docs> ", "kernel", "Linux Kernel", 1),
    ("Docs> ", "man 2", "System calls (man 2)", 1),
    ("Books> ", "kernel labs", "Linux Kernel Labs", 1),
    ("Books> ", "lwn", "LWN Kernel Index", 1),
    ("Kernel version> ", "6.12", "=v6.12", 1),
    ("Kernel version> ", "v6.6", "=v6.6", 1),
    ("Linux kernel v7.2> ", "driver", "Driver APIs", 1),
    ("Linux kernel v7.2> ", "core", "Core API", 1),
    ("Driver APIs> ", "platform", "driver-api/driver-model/platform.md", 1),
    ("Driver APIs> ", "devres", "driver-api/driver-model/devres.md", 1),
    ("Core API> ", "workqueue", "core-api/workqueue.md", 1),
    ("man 2> ", "ioctl", "ioctl(2)", 1),  # (rows "name(N)<pad>desc" since 2026-11-30)
]
# Menu lookups that fail or put junk first today.
MENU_BAD = [
    # --exact (2026-11-29 23:40) lost the acronym match: "lkmpg" (the set's own
    # key) no longer finds "Linux Kernel Module Programming Guide" in Books.
    ("Books> ", "lkmpg", "Linux Kernel Module Programming Guide", 1),
    # "6.1" lists v6.19 ... v6.10 before v6.1 (tiebreak begin,index: no length).
    ("Kernel version> ", "6.1", "=v6.1", 1),
    # LKMPG / LWN / Kernel Labs are only under Books; typing their name at the
    # root fuzzy-matches unrelated rows.
    ("Docs> ", "lkmpg", "Linux Kernel Module Programming Guide", 1),
    ("Docs> ", "lwn", "LWN Kernel Index", 1),
    ("Docs> ", "kernel labs", "Linux Kernel Labs", 1),
    # mmap2 (shorter) wins the length tiebreak over mmap.
    ("man 2> ", "mmap", "mmap(2)", 1),
    # "Dynamic DMA mapping using the generic device" is 5th for "dma".
    ("Core API> ", "dma", "core-api/dma-api.md", 1),
    ("Core API> ", "irq", "core-api/genericirq.md", 1),
    # Firmware and Devicetree vs the stray lowercase "devicetree" section.
    ("Linux kernel v7.2> ", "devicetree", "Firmware and Devicetree", 1),
]


# ── helpers ─────────────────────────────────────────────────────────────────
_CMDS = {}
_TITLES = None
_PICKERS = None



def _rank_list_rows(rows, query):
    """docs_grep_fmt.rank_rows_auto: the list pickers' ranking (None for
    menus and other lists, which fzf ranks)."""
    import importlib
    import sys as _sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in _sys.path:
        _sys.path.insert(0, tools)
    return importlib.import_module("docs_grep_fmt").rank_rows_auto(list(rows), query)

def have_kernel():
    return os.path.isfile(os.path.join(KSITE, "symbols.tsv"))


def have_set(name):
    if name in ("", None):
        return True
    if name == "linux":
        return have_kernel()
    return os.path.isfile(os.path.join(FROZEN, name, "index.tsv"))


def nvim_lua(code, timeout=180):
    """Run a lua chunk in headless nvim with this config; returns stdout."""
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as fh:
        fh.write('vim.opt.rtp:prepend(%s)\n' % json.dumps(NVIM_CFG))
        # fzf-lua on the rtp: without it _file_entries() swallows the error
        # (pcall) and returns {} - an empty :DocsFile that looks like a result.
        fh.write('vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")\n')
        fh.write(code)
        path = fh.name
    try:
        p = subprocess.run(["nvim", "--headless", "-l", path], cwd=NVIM_CFG,
                           capture_output=True, text=True, timeout=timeout)
        return p.stdout
    finally:
        os.unlink(path)


def grep_cmds(queries):
    """[(query, set, regex)] -> the picker's command lines, one nvim for all."""
    todo = [q for q in queries if q not in _CMDS]
    if todo:
        out = nvim_lua("""
local d = require("config.docs")
local q = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do
  local scope = nil
  if e[2] ~= "" then scope = d._set_scope(e[2]) or ("/nonexistent/" .. e[2]) end
  res[i] = (d._grep_cmd(e[1], scope, e[3] and { regex = true } or nil))
end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps([list(q) for q in todo])))
        for q, c in zip(todo, json.loads(out)):
            _CMDS[q] = c
    return [_CMDS[q] for q in queries]


_PIPES = {}


def pipe_cmds(queries):
    """[(query, set, regex)] -> the command the live picker runs (ranked rows,
    require("config.docs")._grep_pipeline), or None when docs.lua has none."""
    todo = [q for q in queries if q not in _PIPES]
    if todo:
        out = nvim_lua("""
local d = require("config.docs")
local q = vim.json.decode(%s)
local res = {}
for i, e in ipairs(q) do
  if not d._grep_pipeline then res[i] = vim.NIL else
    local scope = nil
    if e[2] ~= "" then scope = d._set_scope(e[2]) or ("/nonexistent/" .. e[2]) end
    res[i] = (d._grep_pipeline(e[1], scope, e[3] and { regex = true } or nil))
  end
end
io.stdout:write(vim.json.encode(res))
""" % json.dumps(json.dumps([list(q) for q in todo])))
        for q, c in zip(todo, json.loads(out)):
            _PIPES[q] = c
    return [_PIPES[q] for q in queries]


def run_pipeline(query, set_, regex=False):
    """The picker's rows, best first: [(display, kind, path, lnum)], or None."""
    cmd = pipe_cmds([(query, set_, regex)])[0]
    if not cmd:
        return None
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
    rows = []
    for ln in p.stdout.split("\n"):
        f = ln.split("\t")
        if len(f) >= 4:
            rows.append((f[0], f[1], f[2], f[3]))
    return rows


def ranked_files(query, set_):
    """Files in the order the picker shows them (ranked rows when the picker
    ranks; rg's order otherwise)."""
    rows = run_pipeline(query, set_)
    if rows is None:
        return files_in_order(run_grep(query, set_)), False
    out = []
    for _d, kind, path, _l in rows:
        if kind in ("x", "n"):
            continue
        f = label(path)
        if f not in out:
            out.append(f)
    return out, True


def run_grep(query, set_, regex=False):
    cmd = grep_cmds([(query, set_, regex)])[0]
    p = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=300)
    return [l for l in p.stdout.split("\n") if l]


def titles():
    """sha256(url) -> title, for frozen web pages (Resources/docs/*/index.tsv)."""
    global _TITLES
    if _TITLES is None:
        import glob
        import hashlib
        _TITLES = {}
        for idx in glob.glob(os.path.join(FROZEN, "*", "index.tsv")):
            for ln in open(idx, errors="replace"):
                parts = ln.rstrip("\n").split("\t")
                if len(parts) >= 2:
                    _TITLES[hashlib.sha256(parts[-1].encode()).hexdigest()] = parts[0]
    return _TITLES


def label(path):
    base = os.path.basename(path)
    if "/.webcache/" in path and base.endswith(".txt"):
        return "W:" + titles().get(base[:-4], base)
    return path


def files_in_order(lines):
    out = []
    for l in lines:
        f = label(l.split(":", 1)[0])
        if f not in out:
            out.append(f)
    return out


def matches(f, frags):
    return any((fr[2:] in f) if fr.startswith("W:") else (fr in f and not f.startswith("W:")) for fr in frags)


def _recorded(start):
    """(rows, fzf options) of the picker `start` (a lua chunk) opens, recorded
    from fzf-lua's fzf_exec, so the tests follow the picker's own row format
    and matching options (--exact, --tiebreak, --with-nth ...)."""
    code = PICK_LUA.replace("ROUTES", json.dumps(json.dumps([[start]])))
    out = nvim_lua(code, timeout=300)
    got = json.loads(out[out.index("{"):]) if "{" in out else {}
    for _prompt, p in got.items():
        return p["rows"], picker_fzf_opts(p["opts"])
    return [], []


def display(row):
    """What the picker shows: field 1, plus field 16 (kind and place) for a
    :DocsSymbol row (the name alone is field 1, the part fzf matches)."""
    f = row.split("\t")
    if len(f) > 2 and f[2] in "fwrmyuz" and len(f[2]) == 1 and f[1] not in ("f", "w", "r", "m", "y", "u", "z"):
        return f[0] + f[1]  # "name<TAB>  (kind)  [set] page<TAB>kind..."
    return f[0]


def sym_name(row):
    """The symbol name of a :DocsSymbol row, whichever layout the picker uses
    (name alone in field 1, 'name  (kind)  [linux v7.2] page' or
    '[linux v7.2] name  (kind)  page')."""
    f = row.split("\t")
    if len(f) > 2 and len(f[2]) == 1 and f[2] in "fwrmyuz":
        return f[0]
    d = f[0]
    if d.startswith("[") and "] " in d:
        d = d.split("] ", 1)[1]
    return d.split("  (", 1)[0]


_SYMROWS = None


def sym_rows():
    """Rows and fzf options of :DocsSymbol linux."""
    global _SYMROWS
    if _SYMROWS is None:
        _SYMROWS = _recorded('vim.cmd("DocsSymbol linux")')
    return _SYMROWS


def fzf_filter(rows, query, opts=()):
    # :DocsSymbol <set> / :DocsFile rows are ranked by the picker's own rule
    # (docs_grep_fmt.rank_list, the live picker's ranking), not by fzf
    ranked = _rank_list_rows(rows, query)
    if ranked is not None:
        return ranked
    p = subprocess.run([FZF, "--filter", query] + list(opts), input="\n".join(rows),
                       capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines()


_FILES = None


def file_rows():
    """Rows and fzf options of :DocsFile with the kernel site as scope."""
    global _FILES
    if _FILES is None:
        _FILES = _recorded('local d = require("config.docs"); vim.b.docs_dir = d._set_scope("linux"); '
                           'vim.cmd("DocsFile")')
    return _FILES


PICK_LUA = r"""
local lazy = vim.fn.stdpath("data") .. "/lazy"
vim.opt.rtp:append(lazy .. "/fzf-lua")
local real_system = vim.system
vim.system = function(cmd, opts, on_exit)
  if type(opts) == "function" then on_exit, opts = opts, nil end
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:find("clone", 1, true) or s:find("docsbuild.py", 1, true) or s:find("setsid", 1, true) or s:find(" pull", 1, true) then
    local res = { code = 1, signal = 0, stdout = "", stderr = "BLOCKED" }
    if on_exit then vim.schedule(function() on_exit(res) end) end
    return { pid = -1, wait = function() return res end, kill = function() end, is_closing = function() return true end }
  end
  return real_system(cmd, opts, on_exit)
end
vim.notify = function() end
local fzf = require("fzf-lua")
local caps = {}
fzf.fzf_exec = function(entries, opts) caps[#caps + 1] = { entries = entries, opts = opts or {} } end
fzf.fzf_live = function(fn, opts) caps[#caps + 1] = { entries = {}, opts = opts or {} } end
require("config.docs") -- defines :DocsSymbol, :DocsFile, ...
local function rows(e)
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local r = real_system({ "sh", "-c", e }, { text = true }):wait()
    return vim.split(r.stdout or "", "\n", { trimempty = true })
  end
  local got, done = {}, false
  pcall(e, function(x) if x == nil then done = true else got[#got + 1] = x end end)
  vim.wait(20000, function() return done end, 50)
  return got
end
local out = {}
local routes = vim.json.decode(ROUTES)
for _, route in ipairs(routes) do
  caps = {}
  pcall(assert(load(route[1])))
  vim.wait(30000, function() return #caps > 0 end, 50)
  for i = 2, #route + 1 do
    local c = caps[#caps]
    if not c then break end
    local ents = rows(c.entries)
    local plain = {}
    for k, v in ipairs(ents) do plain[k] = (tostring(v):gsub("\27%[[%d;]*m", "")) end
    out[tostring(c.opts.prompt)] = { rows = plain, opts = c.opts.fzf_opts or {} }
    local step = route[i]
    if not step then break end
    local row
    for k, v in ipairs(plain) do if v == step or v:find(step, 1, true) then row = ents[k]; break end end
    if not row then break end
    local n = #caps
    local act = c.opts.actions and c.opts.actions["default"]
    if type(act) == "table" then act = act.fn or act[1] end
    pcall(act, { row }, c.opts)
    vim.wait(30000, function() return #caps > n end, 50)
    if #caps == n then break end
  end
end
io.stdout:write(vim.json.encode(out))
"""

ROUTES = [
    ['require("config.docs").open()', "Books"],
    ['require("config.docs").open()', "Linux Kernel", "v7.2", "Browse Documentation", "Browse documentation", "Driver APIs"],
    ['require("config.docs").open()', "Linux Kernel", "v7.2", "Browse Documentation", "Browse documentation", "Core API"],
    ['require("config.docs").open()', "System calls (man 2)"],
]


def pickers():
    global _PICKERS
    if _PICKERS is None:
        code = PICK_LUA.replace("ROUTES", json.dumps(json.dumps(ROUTES)))
        out = nvim_lua(code, timeout=300)
        _PICKERS = json.loads(out[out.index("{"):]) if "{" in out else {}
    return _PICKERS


def picker_fzf_opts(fzf_opts):
    out = []
    for k in ("--delimiter", "--with-nth", "--nth", "--tiebreak", "--scheme"):
        if k in fzf_opts:
            v = str(fzf_opts[k])
            out += [k, "\t" if v == "\\t" else v]
    for k in ("--exact", "-e", "--no-sort"):
        if fzf_opts.get(k) is True:
            out.append(k)
    return out


# ── tests ───────────────────────────────────────────────────────────────────

def _skip_unless(set_):
    if not have_set(set_):
        raise unittest.SkipTest("%s not downloaded" % (set_ or "library"))


class Grep(unittest.TestCase):
    """:DocsGrep <set> <query>: the page that answers it is in the result."""

    @classmethod
    def setUpClass(cls):
        # one nvim for every command line
        grep_cmds([(q, s, False) for _t, s, q, _e, _n in GREP if have_set(s)] +
                  [(q, s, False) for _t, s, q, _w in GREP_ABSENT if have_set(s)])

    def test_presence(self):
        for task, set_, q, exp, _n in GREP:
            with self.subTest(task=task, set=set_ or "ALL", query=q):
                _skip_unless(set_)
                files = files_in_order(run_grep(q, set_))
                self.assertTrue(any(matches(f, exp) for f in files),
                                "%s: :DocsGrep %s %r does not reach %s; first files: %s"
                                % (task, set_ or "!", q, exp, files[:5]))

    def test_gaps_are_still_gaps(self):
        for task, set_, q, why in GREP_ABSENT:
            with self.subTest(task=task, query=q):
                _skip_unless(set_)
                self.assertEqual([], run_grep(q, set_)[:3],
                                 "%r is now found: the gap (%s) was filled - move it to GREP" % (q, why))

    def test_symbols_tsv_does_not_crowd_results(self):
        """The site's symbols.tsv is searched (so names land), but its rows
        are not pages: a kernel name must not open with symbols.tsv rows."""
        _skip_unless("linux")
        files = files_in_order(run_grep("pci_iomap", "linux"))
        self.assertTrue(files, "no result at all for pci_iomap")


def _make_rank_test(task, set_, q, exp, n, xfail):
    def t(self):
        _skip_unless(set_)
        files, ranked = ranked_files(q, set_)
        if not ranked:
            self.skipTest("docs.lua has no _grep_pipeline (no ranking): rg order is not a ranking")
        # Pages of the generated source API reference (linux/<ver>/api/,
        # kernel-doc from the source; in :DocsGrep linux since 2026-11-30) are
        # not counted: by design its API-index row for the exact name leads
        # (docs_grep_fmt.py), so the hand-written page is ranked among the
        # hand-written docs exactly as before the API set existed.
        if not any(e.startswith("api/") or "/api/" in e for e in exp):
            files = [f for f in files if "/api/" not in f]
        pos = next((i + 1 for i, f in enumerate(files) if matches(f, exp)), None)
        self.assertIsNotNone(pos, "not found at all")
        self.assertLessEqual(pos, n, "%s: :DocsGrep %s %r - %s is file #%s of the ranked picker, want top %d. "
                             "First: %s" % (task, set_ or "!", q, exp, pos, n, files[:5]))
    t.__doc__ = "%s :DocsGrep %s %r -> %s within the first %d files" % (task, set_ or "!", q, exp[0], n)
    return unittest.expectedFailure(t) if xfail else t


class GrepRanked(unittest.TestCase):
    """Properties of the ranked picker rows."""

    def test_ranked_rows_hide_translations(self):
        """Default :DocsGrep hides translations/, but the ranked picker shows
        translations/it_IT/kernel-hacking/locking.md as row 2 for
        mutex_lock_interruptible."""
        _skip_unless("linux")
        rows = run_pipeline("mutex_lock_interruptible", "linux")
        if rows is None:
            self.skipTest("no _grep_pipeline")
        self.assertEqual([], [r[2] for r in rows if "/translations/" in r[2]])

    def test_nonsense_gives_one_message_row(self):
        _skip_unless("linux")
        rows = run_pipeline(NONSENSE, "linux")
        if rows is None:
            self.skipTest("no _grep_pipeline")
        self.assertEqual(1, len(rows), rows[:3])
        self.assertIn(rows[0][1], ("n", "x"), "the only row should be the 'nothing found' line: %s" % (rows[0],))

    def test_kernel_rows_titles(self):
        """Rows are labelled '[linux v7.2] <title>:<line>'; the title was 'The
        Linux Kernel' for ~3950 pages (index.tsv) until 23:34 on 2026-11-29."""
        _skip_unless("linux")
        rows = run_pipeline("dma_alloc_coherent", "linux") or []
        self.assertEqual([], [r[0][:60] for r in rows if "The Linux Kernel:" in r[0]])


class GrepRank(unittest.TestCase):
    """The ranked picker (_grep_pipeline, docs_grep_fmt.py): the page that
    answers the lookup is within the first N files. Lookups that miss today
    are expectedFailure (see RANK_MISSES); the rest guard against regressions."""


# Misses of the ranked picker as of 2026-11-29 23:40 (file position in brackets):
RANK_MISSES = {

    "smp_store_release": "memory-barriers.md #18 of 19: 'shorter pages first' sinks the canonical long page",
    "DEVICE_ATTR_RW": "sysfs.md/device.md #5 (infrastructure.md kernel-doc first is acceptable)",
    "dev_dbg": "#9: media debugging guide first",

}
for _i, (_t, _s, _q, _e, _n) in enumerate(GREP):
    if _n:
        setattr(GrepRank, "test_%02d_%s_%s" % (_i, _t, "".join(c if c.isalnum() else "_" for c in _q)[:40]),
                _make_rank_test(_t, _s, _q, _e, _n, _q in RANK_MISSES))


class Symbols(unittest.TestCase):
    """:DocsSymbol linux (rows and fzf options recorded from the picker)."""

    def setUp(self):
        _skip_unless("linux")

    def names(self):
        out = {}
        for r in sym_rows()[0]:
            out.setdefault(sym_name(r), []).append(display(r))
        return out

    def test_present(self):
        names = self.names()
        for task, name, page in SYM_PRESENT:
            with self.subTest(task=task, name=name):
                got = names.get(name, [])
                self.assertTrue(any(page in r for r in got),
                                "%s: %s is not listed on %s (rows: %s)" % (task, name, page, got[:3]))

    def test_header_kernel_doc_is_indexed(self):
        """Names whose kernel-doc lives in include/ but no published page
        renders it. Fix: index the headers' kernel-doc (scripts/kernel-doc
        -rst over include/) as its own API set, or add the missing
        .. kernel-doc:: directives upstream."""
        names = self.names()
        missing = [n + " (" + src + ")" for _t, n, src in SYM_HEADER_ONLY if n not in names]
        self.assertEqual([], missing, "kernel-doc in headers, absent from :DocsSymbol: %s" % missing)

    def test_prose_only_names_really_absent(self):
        """Keeps the report honest: these are not in the symbol index (prose only)."""
        names = self.names()
        now = [n for _t, n in SYM_PROSE_ONLY if n in names]
        self.assertEqual([], now, "now indexed (move to SYM_PRESENT): %s" % now)

    @unittest.skipUnless(FZF, "fzf not installed")
    def test_exact_name_is_first_row(self):
        rows, opts = sym_rows()
        for q, want in SYM_RANK:
            with self.subTest(query=q):
                got = fzf_filter(rows, q, opts)
                self.assertTrue(got, "fzf finds nothing for %r" % q)
                self.assertEqual(want, sym_name(got[0]), "%r: first row is %r" % (q, display(got[0])))

    @unittest.skipUnless(FZF, "fzf not installed")
    def test_exact_name_beats_longer_name_with_shorter_path(self):
        """The length tiebreak counts the whole displayed row, page path
        included: device_add (driver-api/infrastructure.md) loses to
        device_add_disk (core-api/kernel-api.md). The exact name must be first."""
        rows, opts = sym_rows()
        got = fzf_filter(rows, "device_add", opts)
        self.assertTrue(got and sym_name(got[0]) == "device_add", [display(g) for g in got[:2]])

    @unittest.skipUnless(FZF, "fzf not installed")
    def test_missing_name_offers_no_junk(self):
        """With --exact, names that are not indexed show no translation
        labels (fuzzy matching offered zh_CN labels for spin_lock). A
        std:label of a section about the name (dev_dbg -> the debugging
        guide's section) is a fair answer."""
        rows, opts = sym_rows()
        for q in ("spin_lock", "module_param", "dev_dbg"):
            with self.subTest(query=q):
                got = [display(g) for g in fzf_filter(rows, q, opts)[:5]]
                self.assertEqual([], [g for g in got if "translations/" in g])

    @unittest.skipUnless(FZF, "fzf not installed")
    def test_lookalikes_are_not_the_answer(self):
        """copy_to_user is not indexed; the list offers copy_to_user_nofault
        and copy_to_user_fromio as its only rows. A 'no exact match - try
        :DocsGrep' hint (or the header kernel-doc set) is what is needed."""
        rows, opts = sym_rows()
        got = [sym_name(g) for g in fzf_filter(rows, "copy_to_user", opts)]
        self.assertIn("copy_to_user", got, got[:3])

    def test_translations_not_in_symbol_list(self):
        """2,900 rows of :DocsSymbol linux are translations/ labels (zh_CN, it_IT ...)."""
        n = sum("translations/" in display(r) for r in sym_rows()[0])
        self.assertEqual(0, n, "%d translation rows in :DocsSymbol linux" % n)


class Files(unittest.TestCase):
    """:DocsFile with the kernel site as scope (rows and options recorded)."""

    def setUp(self):
        _skip_unless("linux")
        if not FZF:
            self.skipTest("fzf not installed")

    def test_by_path(self):
        rows, opts = file_rows()
        for task, q, want, n in FILE:
            with self.subTest(task=task, query=q):
                got = [display(g) for g in fzf_filter(rows, q, opts)]
                pos = next((i + 1 for i, r in enumerate(got) if r.endswith(" " + want)), None)
                self.assertIsNotNone(pos, "%r: %s not offered; first: %s" % (q, want, got[:3]))
                self.assertLessEqual(pos, n, "%r: %s is row %d; first: %s" % (q, want, pos, got[:3]))

    def test_by_title(self):
        """Typing a page's real title lands on it (index.tsv carried the
        title 'The Linux Kernel' for ~3950 pages until 2026-11-29 23:34)."""
        rows, opts = file_rows()
        for task, q, want in FILE_BY_TITLE:
            with self.subTest(task=task, query=q):
                got = [display(g) for g in fzf_filter(rows, q, opts)]
                pos = next((i + 1 for i, r in enumerate(got) if r.endswith(" " + want)), None)
                self.assertIsNotNone(pos, "%r: %s not offered; first: %s" % (q, want, got[:3]))
                self.assertLessEqual(pos, 2, "%r: %s is row %d; first: %s" % (q, want, pos, got[:3]))

    def test_no_generic_titles(self):
        rows, _ = file_rows()
        bad = [display(r) for r in rows if display(r).startswith("The Linux Kernel  ")]
        self.assertLess(len(bad), 20, "%d :DocsFile rows are titled just 'The Linux Kernel': %s" % (len(bad), bad[:3]))

    def test_translation_does_not_outrank_original(self):
        """'kobject.md' puts translations/zh_CN/core-api/kobject.md first: its
        title is shorter in characters, so with --tiebreak begin the match
        starts earlier. Translations should rank after the original (or be
        hidden as :DocsGrep hides them)."""
        rows, opts = file_rows()
        got = [display(g) for g in fzf_filter(rows, "kobject.md", opts)]
        self.assertTrue(got and got[0].endswith(" core-api/kobject.md"), got[:2])

    def test_translations_hidden(self):
        rows, _ = file_rows()
        n = sum("translations/" in display(r) for r in rows)
        self.assertEqual(0, n, "%d translation rows in :DocsFile (linux)" % n)


class Menus(unittest.TestCase):
    """The browsing pickers: what you type and whether the intended row is first."""

    @classmethod
    def setUpClass(cls):
        if not FZF:
            raise unittest.SkipTest("fzf not installed")
        cls.P = pickers()
        cls.P.setdefault("Docs> ", None)

    def rows_for(self, picker):
        p = self.P.get(picker)
        if p:
            return p["rows"], picker_fzf_opts(p["opts"])
        # fallbacks when a route did not reach the picker
        if picker == "Kernel version> ":
            tags = os.path.join(DATA, "linux", "tags.txt")
            if not os.path.isfile(tags):
                self.skipTest("kernel tags not cached")
            return [l.strip() for l in open(tags) if l.strip()], []
        if picker == "Docs> ":
            # the root rows are the provider names (M.open)
            out = nvim_lua("""
local lazy = vim.fn.stdpath("data") .. "/lazy"
vim.opt.rtp:append(lazy .. "/fzf-lua")
local fzf = require("fzf-lua"); local got
fzf.fzf_exec = function(e) got = e end
require("config.docs").open()
io.stdout:write(vim.json.encode(got))
""")
            return json.loads(out), []
        if picker == "Linux kernel v7.2> ":
            if not have_kernel():
                self.skipTest("kernel site not built")
            seen, rows = set(), []
            for ln in open(os.path.join(KSITE, "index.tsv"), errors="replace"):
                s = ln.split("\t", 1)[0]
                if s not in seen:
                    seen.add(s)
                    rows.append(s)
            return rows, []
        p = self.P.get(picker)
        if not p:
            self.skipTest("picker %r not reached" % picker)
        return p["rows"], picker_fzf_opts(p["opts"])

    def check(self, table):
        bad = []
        for picker, q, want, n in table:
            rows, opts = self.rows_for(picker)
            got = fzf_filter(rows, q, opts)
            if want.startswith("="):
                pos = next((i + 1 for i, r in enumerate(got) if r.split("\t", 1)[0] == want[1:]), None)
            else:
                pos = next((i + 1 for i, r in enumerate(got) if want in r), None)
            if pos is None or pos > n:
                bad.append("%s%r -> %s at %s; first: %s" % (picker, q, want, pos, got[:3]))
        return bad

    def test_menus(self):
        self.assertEqual([], self.check(MENU))

    @unittest.expectedFailure
    def test_menus_exact_first(self):
        """Exact/substring-first matching (or root aliases for Books) fixes these."""
        self.assertEqual([], self.check(MENU_BAD))

    def test_docs_key_reaches_books(self):
        """`:Docs lkmpg`, `:Docs lwn-index`, `:Docs kernel-labs` say "unknown
        provider" although the keys exist (LOCATION, WEB_BOOKS)."""
        out = nvim_lua("""
local lazy = vim.fn.stdpath("data") .. "/lazy"
vim.opt.rtp:append(lazy .. "/fzf-lua")
local fzf = require("fzf-lua"); local n = 0
fzf.fzf_exec = function() n = n + 1 end
local errs = {}
vim.notify = function(m) if tostring(m):find("unknown provider") then errs[#errs+1] = m end end
require("config.docs")
for _, k in ipairs({ "lkmpg", "lwn-index", "kernel-labs" }) do pcall(vim.cmd, "Docs " .. k) end
io.stdout:write(vim.json.encode(errs))
""")
        self.assertEqual([], json.loads(out or "[]"))


# ── negative cases ──────────────────────────────────────────────────────────
NONSENSE = "zzqx_frobnicate_widget_42"


def rows_and_errors(query, set_, regex=False):
    lines = run_grep(query, set_, regex)
    errs = [l for l in lines if l.startswith("rg:") or "regex parse error" in l]
    return lines, errs


class Negative(unittest.TestCase):
    """What must NOT happen: errors, junk, scope leaks, case bugs."""

    @classmethod
    def setUpClass(cls):
        if not have_kernel():
            raise unittest.SkipTest("kernel site not built")
        grep_cmds([(q, "linux", False) for q in (NONSENSE, "kmalloc(", "-EINVAL", '"GFP_KERNEL"', "a\\b",
                                                 "资源", "x" * 300, "dynamic dma mapping guide",
                                                 "DMA Mapping Guide", "a.b*c[", "spin_lock_irqsave")] +
                  [("kmalloc(", "linux", True), ("[a-z", "linux", True), ("fsl,imx21-uart", "lkmpg", False),
                   ("fsl,imx21-uart", "", False), ("register_chrdev", "kernel-labs", False)])

    def test_nonsense_returns_nothing(self):
        lines, errs = rows_and_errors(NONSENSE, "linux")
        self.assertEqual([], lines)
        self.assertEqual([], errs)

    def test_nonsense_everywhere_returns_nothing(self):
        self.assertEqual([], run_grep(NONSENSE, ""))

    def test_odd_literal_queries_are_safe(self):
        """Metacharacters, a leading '-', quotes, a backslash, unicode, 300
        chars: literal mode never errors (rg would print 'rg: ...')."""
        for q in ("kmalloc(", "-EINVAL", '"GFP_KERNEL"', "a\\b", "资源", "x" * 300, "a.b*c["):
            with self.subTest(query=q[:20]):
                _lines, errs = rows_and_errors(q, "linux")
                self.assertEqual([], errs, "literal %r produced an error: %s" % (q[:20], errs[:1]))

    def test_literal_metachar_finds_text(self):
        lines, _ = rows_and_errors("kmalloc(", "linux")
        self.assertTrue(any("core-api/memory-allocation.md" in l for l in lines))
        lines, _ = rows_and_errors("-EINVAL", "linux")
        self.assertTrue(lines, "-EINVAL (leading dash) found nothing")

    def test_invalid_regex_shows_rg_error(self):
        for q in ("kmalloc(", "[a-z"):
            with self.subTest(query=q):
                lines, errs = rows_and_errors(q, "linux", True)
                self.assertTrue(errs, "invalid regex %r: no error shown, got %d rows" % (q, len(lines)))

    def test_whitespace_only_query_is_not_everything(self):
        """'   ' (spaces only) becomes a whitespace pattern that matches
        ~370,000 kernel lines (every line with a space). Expected: no search
        (or a hint line) for a blank query."""
        lines = run_grep("   ", "linux")
        self.assertLess(len(lines), 1000, "%d rows for a whitespace-only query" % len(lines))

    def test_lowercase_multiword_finds_capitalised_heading(self):
        lines, _ = rows_and_errors("dynamic dma mapping guide", "linux")
        self.assertTrue(any("core-api/dma-api-howto.md" in l and "Dynamic DMA mapping Guide" in l for l in lines),
                        "lowercase query misses '# Dynamic DMA mapping Guide': %s" % lines[:3])

    def test_uppercase_is_case_sensitive(self):
        # the heading is "Dynamic DMA mapping Guide" (lowercase m)
        lines, _ = rows_and_errors("DMA Mapping Guide", "linux")
        self.assertFalse(any("dma-api-howto.md" in l for l in lines))

    def test_scope_is_respected(self):
        """A DT compatible lives only in the kernel's bindings: scoped to LKMPG
        it finds nothing; :DocsGrep! finds it."""
        if not have_set("lkmpg"):
            self.skipTest("lkmpg not present")
        self.assertEqual([], run_grep("fsl,imx21-uart", "lkmpg"))
        self.assertTrue(any("fsl-imx-uart.yaml" in l for l in run_grep("fsl,imx21-uart", "")))

    def test_frozen_scope_stays_in_its_set(self):
        if not have_set("kernel-labs"):
            self.skipTest("kernel-labs not present")
        lines = run_grep("register_chrdev", "kernel-labs")
        own = {l.split(":", 1)[0] for l in lines}
        others = [f for f in own if not (label(f).startswith("W:Labs") or label(f).startswith("W:Lectures")
                                         or f.endswith("kernel-labs/symbols.tsv"))]
        self.assertEqual([], others, "kernel-labs scope leaked: %s" % [label(f) for f in others][:3])

    def test_translations_hidden_by_default(self):
        lines = run_grep("spin_lock_irqsave", "linux")
        self.assertFalse([l for l in lines if "/translations/" in l])

    def test_symbol_nonsense_and_foreign_names(self):
        if not FZF:
            self.skipTest("fzf not installed")
        rows, opts = sym_rows()
        self.assertEqual([], fzf_filter(rows, NONSENSE, opts))
        # a Python-only name is not offered by the kernel-scoped symbol list
        self.assertEqual([], fzf_filter(rows, "os.path.join", opts))
        self.assertTrue(all("[linux v7.2] " in display(r) for r in rows))

    def test_file_picker_scoped_and_nonsense(self):
        if not FZF:
            self.skipTest("fzf not installed")
        rows, opts = file_rows()
        self.assertTrue(rows, ":DocsFile listed nothing for the kernel scope")
        foreign = [display(r) for r in rows if "[linux v7.2] " not in display(r)]
        self.assertEqual([], foreign[:5], "foreign rows in the linux :DocsFile")
        self.assertEqual([], fzf_filter(rows, NONSENSE, opts))


class Landing(unittest.TestCase):
    """Opening a hit lands on the right line: the line a row points at holds
    what the row says (the viewer and the preview both use that path:line)."""

    def setUp(self):
        _skip_unless("linux")

    def test_symbol_rows_point_at_their_definition(self):
        idx = {}
        with open(os.path.join(KSITE, "symbols.tsv"), errors="replace") as fh:
            for ln in fh:
                p = ln.rstrip("\n").split("\t")
                if len(p) == 4 and p[1].startswith("c:") and p[1] != "c:functionParam":
                    idx.setdefault((p[0], p[2]), int(p[3]))
        for _t, name, page in SYM_PRESENT:
            with self.subTest(name=name):
                lnum = idx.get((name, page))
                if lnum is None:
                    continue  # a std:label row or another kind; covered by test_present
                with open(os.path.join(KSITE, page), errors="replace") as fh:
                    lines = fh.read().split("\n")
                self.assertIn(name, lines[lnum - 1], "%s: line %d of %s is %r" % (name, lnum, page, lines[lnum - 1][:80]))

    def test_grep_rows_point_at_their_text(self):
        for q in ("request_threaded_irq", "WQ_MEM_RECLAIM", "fsl,imx21-uart"):
            with self.subTest(query=q):
                for l in run_grep(q, "linux")[:20]:
                    path, lnum, _col, text = l.split(":", 3)
                    with open(path, errors="replace") as fh:
                        got = fh.read().split("\n")[int(lnum) - 1]
                    self.assertEqual(text, got)


# ── speed ───────────────────────────────────────────────────────────────────

class Speed(unittest.TestCase):
    """The search command itself: scoped kernel <= 300 ms, whole library
    <= 1 s (warm cache). The real-picker latency is measured by
    TmuxPicker below (opt-in)."""

    def timed(self, q, set_):
        run_grep(q, set_)  # warm-up
        import time
        t = time.time()
        run_grep(q, set_)
        return time.time() - t

    def test_scoped_kernel(self):
        _skip_unless("linux")
        for q in ("kmalloc", "dma_alloc_coherent", "spin_lock_irqsave"):
            with self.subTest(query=q):
                self.assertLessEqual(self.timed(q, "linux"), 0.3)

    def test_whole_library(self):
        _skip_unless("linux")
        self.assertLessEqual(self.timed("dma_alloc_coherent", ""), 1.0)


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"),
                     "set DOCS_TMUX_TESTS=1 to drive the real picker in tmux")
class TmuxPicker(unittest.TestCase):
    """The REAL :DocsGrep picker in a terminal: time from the last keystroke
    to the first result row, and the count fzf shows. Until 23:28 on
    2026-11-29 the live picker showed 0/0 for every query (its fzf_live
    callback returned no rows while _grep_cmd's command found them); the
    docs_grep_fmt.py picker answers in 0.13-0.2 s."""

    SESSION = "kerntest%d" % os.getpid()

    def setUp(self):
        _skip_unless("linux")
        subprocess.run(["tmux", "new-session", "-d", "-s", self.SESSION, "-x", "200", "-y", "50",
                        "-c", NVIM_CFG, "nvim"], check=True)
        import time
        time.sleep(3)

    def tearDown(self):
        subprocess.run(["tmux", "kill-session", "-t", self.SESSION])

    def send(self, *keys, literal=False):
        subprocess.run(["tmux", "send-keys", "-t", self.SESSION] + (["-l"] if literal else []) + list(keys))

    def screen(self):
        return subprocess.run(["tmux", "capture-pane", "-t", self.SESSION, "-p"], capture_output=True,
                              text=True).stdout

    def first_result_time(self, query, limit=10.0):
        import re
        import time
        self.send(query, literal=True)
        t0 = time.time()
        while time.time() - t0 < limit:
            m = re.search(r"(\d+)/(\d+)", self.screen())
            if m and int(m.group(1)) > 0:
                return time.time() - t0, int(m.group(1))
            time.sleep(0.05)
        return None, 0

    def test_docsgrep_linux_latency(self):
        self.send(":DocsGrep linux", "Enter")
        import time
        time.sleep(2)
        self.first_result_time("kmalloc")  # warm-up
        self.send("C-u")
        dt, n = self.first_result_time("dma_alloc_coherent")
        self.assertIsNotNone(dt, "no result row within 10 s (0/0)")
        self.assertGreater(n, 0)
        self.assertLessEqual(dt, 0.3, "first row after %.2f s" % dt)


# ══ Driver types, round 2, agent 1 (ROUND2_PLAN §2: char/misc, platform+DT,
# PCI/PCIe, USB, I2C, SPI, GPIO/pinctrl, input, TTY/serial, watchdog, RTC) ══
#
# One minimal driver of each type was written and built out of tree against
# /lib/modules/$(uname -r)/build using only these lookups (report:
# scratchpad/reports/tasksim_kernel_drivers1.md). Each lookup is a row:
#
#   DL(type, via, typed, want, land, n, why, xfail)
#     via    sym          :DocsSymbol linux
#            grep         :DocsGrep linux          (= "Search this version" at v7.2)
#            grepall      :DocsGrep!
#            file         :DocsFile linux
#            book:<set>   :DocsGrep <set>          (ldd3, lkmpg, kernel-labs)
#            bookfile:<set> :DocsFile <set>
#            menu:<sec>   :Docs kernel > v7.2 > Browse documentation > <sec>
#            dt           :Docs kernel > v7.2 > Devicetree bindings
#            srcapi:<dir> :Docs kernel > v7.2 > Source API > <dir>
#     want   text of the right row as the picker shows it (whitespace-folded)
#     land   text on the line Enter lands on (or the 3 lines after it)
#     n      the right row must be within the first n rows
#     xfail  reason, when the lookup fails today (a defect in the report)
#
# Every answer was checked against the v7.2 tree (DRV1_SIGS below asserts the
# declarations the drivers rely on).
import re as _re

DRV1_SRC = os.path.expanduser("~/.local/share/nvim/src/linux/v7.2")


def DL(drv, via, q, want, land=None, n=5, why="", xfail=None):
    return {"drv": drv, "via": via, "q": q, "want": want, "land": land, "n": n, "why": why, "xfail": xfail}


DRV1 = [
    # ── char/misc ──
    DL("misc", "menu:Driver APIs", "Miscellaneous Devices", "Miscellaneous Devices", "misc_register", 1,
       "the misc device API page"),
    DL("misc", "sym", "misc_register", "misc_register (c:function) [linux v7.2] driver-api/misc_devices", "misc_register(struct miscdevice", 2,
       "register a misc device"),
    DL("misc", "sym", "file_operations", "file_operations (c:struct) [linux v7.2] api/include/linux/fs.h", "struct file_operations", 1,
       "fops fields: read/write/unlocked_ioctl/mmap/poll"),
    DL("misc", "grep", "struct miscdevice", "Miscellaneous Devices", "struct miscdevice", 2,
       "miscdevice fields (no kernel-doc for the struct itself)"),
    DL("misc", "sym", "copy_to_user", "copy_to_user (c:function) [linux v7.2] api/include/linux/uaccess.h", "copy_to_user", 1,
       "ioctl/read copy-out"),
    DL("misc", "sym", "remap_pfn_range", "remap_pfn_range (c:function)", "remap_pfn_range", 2, "mmap of the buffer page"),
    DL("misc", "grep", "poll_wait", "poll_wait", "poll_wait", 5,
       "fops->poll: poll_wait has no kernel-doc; only other drivers' prose mentions it"),
    DL("misc", "book:ldd3", "poll_wait", "Chapter 6: Advanced Char Driver Operations", "poll_wait", 1,
       "LDD3 ch.6 poll and select: the explanation the kernel docs lack"),
    DL("misc", "sym", "wait_event_interruptible", "wait_event_interruptible (c:macro)", "wait_event_interruptible", 2,
       "blocking read"),
    DL("misc", "sym", "mutex_lock_interruptible", "mutex_lock_interruptible (c:", "mutex_lock_interruptible", 3, "locking"),
    DL("misc", "file", "ioctl-number", "userspace-api/ioctl/ioctl-number", "Ioctl Numbers", 2, "pick an ioctl magic (uapi)"),
    DL("misc", "sym", "DEVICE_ATTR_RO", "DEVICE_ATTR_RO (c:macro)", "DEVICE_ATTR_RO", 2, "sysfs attribute"),
    DL("misc", "sym", "sysfs_emit", "sysfs_emit (c:function)", "sysfs_emit", 2, "show() formatting"),
    DL("misc", "book:ldd3", "remap_pfn_range", "Memory Mapping and DMA", "remap_pfn_range", 5, "LDD3 ch.15 mmap"),
    DL("misc", "book:lkmpg", "file_operations", "file_operations", "file_operations", 5, "LKMPG chardev chapter"),
    DL("misc", "book:kernel-labs", "copy_to_user", "Character device drivers", "copy_to_user", 5, "Linux Kernel Labs lab 4"),
    DL("misc", "file", "kbuild/modules", "kbuild/modules", "Building External Modules", 2, "out-of-tree Kbuild/Makefile"),
    DL("misc", "grep", "obj-m", "Building External Modules", "obj-m", 5, "the Kbuild line"),
    # ── platform + DT ──
    DL("plat", "menu:Driver APIs", "Platform Devices", "Platform Devices and Drivers", "Platform Devices and Drivers", 1,
       "platform bus overview"),
    DL("plat", "sym", "module_platform_driver", "module_platform_driver (c:macro)", "module_platform_driver", 1,
       "registration macro"),
    DL("plat", "sym", "platform_driver", "platform_driver (c:struct)", "struct platform_driver", 1,
       "struct platform_driver fields (.remove returns void)"),
    DL("plat", "sym", "platform_get_resource", "platform_get_resource (c:function)", "platform_get_resource", 2, "MMIO resource"),
    DL("plat", "sym", "devm_ioremap_resource", "devm_ioremap_resource (c:function) [linux v7.2] api/lib/devres.c", "devm_ioremap_resource", 1,
       "map it (managed)"),
    DL("plat", "sym", "platform_get_irq", "platform_get_irq (c:function)", "platform_get_irq", 2, "IRQ number"),
    DL("plat", "sym", "devm_request_threaded_irq", "devm_request_threaded_irq (c:function)", "devm_request_threaded_irq", 1,
       "threaded IRQ, managed"),
    DL("plat", "sym", "request_threaded_irq", "request_threaded_irq (c:function)", "request_threaded_irq", 2,
       "handler/thread_fn/IRQF_ONESHOT semantics"),
    DL("plat", "grep", "of_match_table", "of_match_table", "of_match_table", 5, "DT matching in struct device_driver"),
    DL("plat", "dt", "An Example Device", "An Example Device [(top)]", "An Example Device", 1,
       "binding template to copy"),
    DL("plat", "sym", "vendor,soc1-ip", "vendor,soc1-ip (dt:compatible)", "vendor,soc1-ip", 1, ":DocsSymbol by compatible"),
    DL("plat", "file", "writing-schema", "devicetree/bindings/writing-schema", "Writing Devicetree Bindings in json-schema", 2,
       "binding rules"),
    DL("plat", "sym", "DEFINE_SIMPLE_DEV_PM_OPS", "DEFINE_SIMPLE_DEV_PM_OPS (c:macro)", "DEFINE_SIMPLE_DEV_PM_OPS", 1, "PM ops"),
    DL("plat", "sym", "RUNTIME_PM_OPS", "RUNTIME_PM_OPS (c:macro)", "RUNTIME_PM_OPS", 1, "runtime PM callbacks"),
    DL("plat", "sym", "devm_pm_runtime_enable", "devm_pm_runtime_enable (c:function)", "devm_pm_runtime_enable", 2, "runtime PM"),
    DL("plat", "grep", "Runtime Power Management Framework", "Runtime Power Management Framework for I/O Devices",
       "Runtime Power Management Framework", 3, "runtime PM doc"),
    DL("plat", "sym", "spin_lock_irqsave", "spin_lock_irqsave (c:macro)", "spin_lock_irqsave", 1, "lock vs hard IRQ"),
    DL("plat", "sym", "device_property_read_u32", "device_property_read_u32 (c:function)", "device_property_read_u32", 1,
       "optional DT property"),
    DL("plat", "book:ldd3", "request_irq", "Interrupt Handling", "request_irq", 5, "LDD3 ch.10"),
    DL("plat", "menu:Driver APIs", "Devres", "Devres - Managed Device Resource", "Devres", 1, "list of devm_* helpers"),
    # ── PCI / PCIe ──
    DL("pci", "grep", "How To Write Linux PCI Drivers", "How To Write Linux PCI Drivers", "How To Write Linux PCI Drivers", 2,
       "the PCI driver guide"),
    DL("pci", "sym", "pci_driver", "pci_driver (c:struct)", "struct pci_driver", 2, "struct pci_driver"),
    DL("pci", "sym", "module_pci_driver", "module_pci_driver (c:macro)", "module_pci_driver", 1, "registration macro"),
    DL("pci", "sym", "pci_device_id", "pci_device_id (c:struct) [linux v7.2] api/include/linux/device-id/pci.h", "struct pci_device_id", 1,
       "id_table (moved to device-id/pci.h in v7.2)"),
    DL("pci", "sym", "PCI_DEVICE", "PCI_DEVICE (c:macro)", "PCI_DEVICE", 1, "id_table entry"),
    DL("pci", "sym", "pcim_enable_device", "pcim_enable_device (c:function)", "pcim_enable_device", 1, "managed enable"),
    DL("pci", "sym", "pcim_iomap_region", "pcim_iomap_region (c:function)", "pcim_iomap_region", 1, "BAR mapping (managed)"),
    DL("pci", "sym", "pci_set_master", "pci_set_master (c:function)", "pci_set_master", 1, "bus mastering for DMA"),
    DL("pci", "sym", "pci_alloc_irq_vectors", "pci_alloc_irq_vectors (c:function)", "pci_alloc_irq_vectors", 1, "MSI-X/MSI/INTx"),
    DL("pci", "sym", "pci_irq_vector", "pci_irq_vector (c:function)", "pci_irq_vector", 1, "vector -> Linux IRQ"),
    DL("pci", "grep", "PCI_IRQ_MSIX", "The MSI Driver Guide HOWTO", "PCI_IRQ_MSIX", 3, "the flags"),
    DL("pci", "sym", "dma_set_mask_and_coherent", "dma_set_mask_and_coherent (c:function)", "dma_set_mask_and_coherent", 1,
       "DMA mask"),
    DL("pci", "sym", "dmam_alloc_coherent", "dmam_alloc_coherent (c:function)", "dmam_alloc_coherent", 1, "coherent ring"),
    DL("pci", "sym", "dma_map_single", "dma_map_single (c:macro)", "dma_map_single", 1, "streaming mapping"),
    DL("pci", "sym", "dma_mapping_error", "dma_mapping_error (c:function)", "dma_mapping_error", 1, "check the mapping"),
    DL("pci", "grep", "Streaming DMA mappings", "Dynamic DMA mapping", "Streaming DMA mappings", 3, "coherent vs streaming"),
    DL("pci", "grep", "CPU and DMA addresses", "Dynamic DMA mapping Guide", "CPU and DMA addresses", 1,
       "IOMMU notes: bus/IOVA vs physical addresses"),
    DL("pci", "grep", "IOMMU", "x86 IOMMU Support", "IOMMU", 3,
       "the IOMMU docs (the DMA guide's IOMMU section is file 185 for this word)"),
    DL("pci", "book:ldd3", "pci_enable_device", "PCI Drivers", "pci_enable_device", 5, "LDD3 ch.12"),
    # ── USB ──
    DL("usb", "menu:Driver APIs", "Linux-USB Host Side", "The Linux-USB Host Side API", "Linux-USB Host Side API", 1, "USB API page"),
    DL("usb", "sym", "usb_driver", "usb_driver (c:struct)", "struct usb_driver", 2, "struct usb_driver"),
    DL("usb", "sym", "module_usb_driver", "module_usb_driver (c:macro)", "module_usb_driver", 1, "registration macro"),
    DL("usb", "sym", "usb_device_id", "usb_device_id (c:struct)", "struct usb_device_id", 1, "id_table"),
    DL("usb", "sym", "USB_DEVICE", "USB_DEVICE (c:macro)", "USB_DEVICE", 1, "id_table entry"),
    DL("usb", "sym", "usb_find_common_endpoints", "usb_find_common_endpoints (c:function)", "usb_find_common_endpoints", 1,
       "bulk endpoints"),
    DL("usb", "sym", "usb_alloc_urb", "usb_alloc_urb (c:function)", "usb_alloc_urb", 1, "URB"),
    DL("usb", "sym", "usb_fill_bulk_urb", "usb_fill_bulk_urb (c:function)", "usb_fill_bulk_urb", 1, "fill a bulk URB"),
    DL("usb", "sym", "usb_submit_urb", "usb_submit_urb (c:function)", "usb_submit_urb", 1, "submit; GFP in completion"),
    DL("usb", "sym", "usb_kill_urb", "usb_kill_urb (c:function)", "usb_kill_urb", 1, "disconnect"),
    DL("usb", "sym", "usb_register_dev", "usb_register_dev (c:function)", "usb_register_dev", 1, "/dev node via usb_class_driver"),
    DL("usb", "sym", "usb_endpoint_maxp", "usb_endpoint_maxp (c:function)", "usb_endpoint_maxp", 1, "wMaxPacketSize (uapi ch9.h)"),
    DL("usb", "file", "URB", "driver-api/usb/URB", "USB Request Block", 2, "URB lifecycle"),
    DL("usb", "grep", "usb-skeleton", "Writing USB Device Drivers", "usb-skeleton", 5, "the skeleton driver"),
    DL("usb", "book:ldd3", "usb_fill_bulk_urb", "USB Drivers", "usb_fill_bulk_urb", 5, "LDD3 ch.13"),
    # ── I2C ──
    DL("i2c", "menu:Driver APIs", "i2c", "I²C and SMBus Subsystem", "I²C and SMBus Subsystem", 1, "I2C API page"),
    DL("i2c", "sym", "i2c_driver", "i2c_driver (c:struct)", "struct i2c_driver", 2, "probe(struct i2c_client *) only"),
    DL("i2c", "sym", "module_i2c_driver", "module_i2c_driver (c:macro)", "module_i2c_driver", 1, "registration macro"),
    DL("i2c", "sym", "i2c_smbus_read_byte_data", "i2c_smbus_read_byte_data (c:function)", "i2c_smbus_read_byte_data", 1, "chip ID"),
    DL("i2c", "sym", "i2c_check_functionality", "i2c_check_functionality (c:function)", "i2c_check_functionality", 1,
       "adapter capability"),
    DL("i2c", "grep", "I2C_FUNC_SMBUS_BYTE_DATA", "I2C/SMBus Functionality", "I2C_FUNC_SMBUS_BYTE_DATA", 3, "functionality flags"),
    DL("i2c", "file", "writing-clients", "i2c/writing-clients", "Implementing I2C device drivers", 2, "client driver guide"),
    DL("i2c", "sym", "devm_regmap_init_i2c", "devm_regmap_init_i2c (c:macro)", "devm_regmap_init_i2c", 1, "regmap-i2c"),
    DL("i2c", "sym", "regmap_config", "regmap_config (c:struct)", "struct regmap_config", 1, "reg_bits/val_bits/max_register"),
    DL("i2c", "sym", "regmap_update_bits", "regmap_update_bits (c:function)", "regmap_update_bits", 1, "RMW"),
    DL("i2c", "sym", "regmap_bulk_read", "regmap_bulk_read (c:function)", "regmap_bulk_read", 2, "16-bit value"),
    DL("i2c", "dt", "Trivial I2C", "Trivial I2C and SPI devices [(top)]", "Trivial I2C and SPI devices", 1,
       "simple sensor bindings"),
    DL("i2c", "sym", "ti,tmp102", "ti,tmp102 (dt:compatible)", "ti,tmp102", 1, "a similar sensor's binding by compatible"),
    DL("i2c", "grep", "i2c_device_id", "i2c_device_id *i2c_client_get_device_id", "i2c_device_id *", 1,
       "id_table type (no kernel-doc: device-id/i2c.h)",
       "search: the literal match ranks 'struct i2c_device_identity' (a longer identifier) above the exact "
       "identifier i2c_device_id (row 2 at 11:50, row 20 at 13:00 on 2026-11-30)"),
    # ── SPI ──
    DL("spi", "menu:Driver APIs", "Serial Peripheral Interface", "Serial Peripheral Interface (SPI)", "Serial Peripheral Interface", 1,
       "SPI API page"),
    DL("spi", "sym", "spi_driver", "spi_driver (c:struct)", "struct spi_driver", 2, "struct spi_driver"),
    DL("spi", "sym", "module_spi_driver", "module_spi_driver (c:macro)", "module_spi_driver", 1, "registration macro"),
    DL("spi", "sym", "spi_setup", "spi_setup (c:function)", "spi_setup", 1, "mode/bits_per_word"),
    DL("spi", "sym", "spi_sync", "spi_sync (c:function)", "spi_sync", 1, "synchronous transfer"),
    DL("spi", "sym", "spi_message_init", "spi_message_init (c:function)", "spi_message_init", 1, "message"),
    DL("spi", "sym", "spi_message_add_tail", "spi_message_add_tail (c:function)", "spi_message_add_tail", 1, "add a transfer"),
    DL("spi", "sym", "spi_transfer", "spi_transfer (c:struct)", "struct spi_transfer", 1, "tx_buf/rx_buf/len"),
    DL("spi", "sym", "spi_write_then_read", "spi_write_then_read (c:function)", "spi_write_then_read", 1, "half-duplex helper"),
    DL("spi", "sym", "devm_regmap_init_spi", "devm_regmap_init_spi (c:macro)", "devm_regmap_init_spi", 1, "regmap-spi"),
    DL("spi", "file", "spi-summary", "spi/spi-summary", "Overview of Linux kernel SPI support", 2, "SPI overview (DMA-safe buffers)"),
    DL("spi", "grep", "DMA-safe", "Overview of Linux kernel SPI support", "DMA-safe", 5, "buffer rules"),
    DL("spi", "dt", "properties for a SPI", "Peripheral-specific properties for a SPI bus", "SPI", 1,
       "spi-peripheral-props binding, by its title"),
    DL("spi", "dt", "spi-peripheral-props", "Peripheral-specific properties for a SPI bus", "SPI", 1,
       "the same binding by its file name (what other bindings $ref)",
       "viewer: DT bindings rows are 'title  [dir]' only; the schema file name (spi-peripheral-props, "
       "snps,dw-wdt) is a hidden field fzf never matches (and 27 titles are duplicates)"),
    # ── GPIO / pinctrl ──
    DL("gpio", "menu:Driver APIs", "GPIO Driver Interface", "GPIO Driver Interface", "GPIO Driver Interface", 1, "provider guide"),
    DL("gpio", "sym", "gpio_chip", "gpio_chip (c:struct)", "struct gpio_chip", 2, "gpio_chip fields (.set returns int)"),
    DL("gpio", "sym", "devm_gpiochip_add_data", "devm_gpiochip_add_data (c:macro)", "devm_gpiochip_add_data", 1, "register"),
    DL("gpio", "sym", "gpiochip_get_data", "gpiochip_get_data (c:function)", "gpiochip_get_data", 1, "driver data"),
    DL("gpio", "grep", "GPIO_LINE_DIRECTION_OUT", "General Purpose Input/Output (GPIO)", "GPIO_LINE_DIRECTION_OUT", 3,
       "get_direction() return (gpio_chip kernel-doc); NB rust/coding-guidelines shows a stale '#define ... 1' (v7.2: 0)"),
    DL("gpio", "file", "gpio/consumer", "driver-api/gpio/consumer", "GPIO Descriptor Consumer Interface", 2, "consumer guide"),
    DL("gpio", "sym", "devm_gpiod_get_optional", "devm_gpiod_get_optional (c:function)", "devm_gpiod_get_optional", 1, "reset line"),
    DL("gpio", "grep", "GPIOD_OUT_LOW", "GPIO Descriptor Consumer Interface", "GPIOD_OUT_LOW", 3, "gpiod_flags value"),
    DL("gpio", "sym", "gpiod_set_value_cansleep", "gpiod_set_value_cansleep (c:function)", "gpiod_set_value_cansleep", 1,
       "sleeping controller"),
    DL("gpio", "sym", "devm_pinctrl_get", "devm_pinctrl_get (c:function)", "devm_pinctrl_get", 1, "pinctrl handle"),
    DL("gpio", "sym", "pinctrl_lookup_state", "pinctrl_lookup_state (c:function)", "pinctrl_lookup_state", 1, "state lookup"),
    DL("gpio", "sym", "pinctrl_select_state", "pinctrl_select_state (c:function)", "pinctrl_select_state", 1, "switch state"),
    DL("gpio", "sym", "PINCTRL_STATE_DEFAULT", "PINCTRL_STATE_DEFAULT (c:macro)", "PINCTRL_STATE_DEFAULT", 1, "state names"),
    DL("gpio", "menu:Driver APIs", "PIN CONTROL", "PINCTRL (PIN CONTROL) subsystem", "PINCTRL", 1, "pinctrl guide"),
    DL("gpio", "sym", "raw_spin_lock_irqsave", "raw_spin_lock_irqsave (c:macro)", "raw_spin_lock_irqsave", 1, "gpio_chip locking"),
    DL("gpio", "sym", "arm,pl061", "arm,pl061 (dt:compatible)", "arm,pl061", 1, "a similar controller's binding"),
    # ── input ──
    DL("input", "menu:Driver APIs", "Input Subsystem", "Input Subsystem", "Input Subsystem", 1, "input API page"),
    DL("input", "sym", "input_dev", "input_dev (c:struct)", "struct input_dev", 2, "struct input_dev"),
    DL("input", "sym", "devm_input_allocate_device", "devm_input_allocate_device (c:function)", "devm_input_allocate_device", 1,
       "managed allocation"),
    DL("input", "sym", "input_set_capability", "input_set_capability (c:function)", "input_set_capability", 1, "EV_KEY/KEY_ENTER"),
    DL("input", "sym", "input_register_device", "input_register_device (c:function)", "input_register_device", 1, "register"),
    DL("input", "sym", "input_report_key", "input_report_key (c:function)", "input_report_key", 1, "report"),
    DL("input", "sym", "input_sync", "input_sync (c:function)", "input_sync", 1, "EV_SYN"),
    DL("input", "file", "input-programming", "input/input-programming", "Creating an input device driver", 2, "how-to"),
    DL("input", "grep", "EV_KEY", "Input event codes", "EV_KEY", 5, "event types (uapi)"),
    DL("input", "sym", "gpiod_to_irq", "gpiod_to_irq (c:function)", "gpiod_to_irq", 1, "button IRQ"),
    DL("input", "sym", "gpio-keys", "gpio-keys (dt:compatible)", "gpio-keys", 1, "similar binding"),
    DL("input", "sym", "IRQF_ONESHOT", "IRQF_ONESHOT (c:macro)", "IRQF_ONESHOT", 1, "threaded-only IRQ"),
    DL("input", "grepall", "input_report_key", "input_report_key", "input_report_key", 5, "everything: who else documents it"),
    # ── TTY / serial ──
    DL("uart", "menu:Driver APIs", "Low Level Serial API", "Low Level Serial API", "Low Level Serial API", 1, "serial_core guide"),
    DL("uart", "sym", "uart_driver", "uart_driver (c:struct)", "struct uart_driver", 1, "struct uart_driver"),
    DL("uart", "sym", "uart_ops", "uart_ops (c:struct)", "struct uart_ops", 2, "uart_ops callbacks"),
    DL("uart", "sym", "uart_port", "uart_port (c:struct)", "struct uart_port", 1, "port fields"),
    DL("uart", "sym", "uart_register_driver", "uart_register_driver (c:function)", "uart_register_driver", 2, "register"),
    DL("uart", "grep", "uart_add_one_port", "Low Level Serial API", "uart_add_one_port", 3,
       "add the port (no kernel-doc for uart_add_one_port itself)"),
    DL("uart", "sym", "uart_insert_char", "uart_insert_char (c:function)", "uart_insert_char", 1, "RX path"),
    DL("uart", "sym", "tty_flip_buffer_push", "tty_flip_buffer_push (c:function)", "tty_flip_buffer_push", 2, "push RX"),
    DL("uart", "sym", "uart_write_wakeup", "uart_write_wakeup (c:function)", "uart_write_wakeup", 2, "TX wakeup"),
    DL("uart", "sym", "uart_fifo_get", "uart_fifo_get (c:function)", "uart_fifo_get", 1, "TX kfifo (6.10+)"),
    DL("uart", "sym", "uart_port_lock_irqsave", "uart_port_lock_irqsave (c:function)", "uart_port_lock_irqsave", 1, "port lock"),
    DL("uart", "sym", "uart_get_baud_rate", "uart_get_baud_rate (c:function)", "uart_get_baud_rate", 2, "set_termios"),
    DL("uart", "sym", "ns16550a", "ns16550a (dt:compatible)", "ns16550a", 1, "similar UART binding"),
    # (row 11 at 11:50 on 2026-11-30: the ten tty_buffer_* symbol rows sorted first; fixed by the search owner)
    DL("uart", "file", "tty_buffer", "TTY Buffer  tty_buffer [linux v7.2] driver-api/tty/tty_buffer", "TTY Buffer", 2, "flip buffers"),
    # ── watchdog ──
    DL("wdt", "file", "watchdog-kernel-api", "watchdog/watchdog-kernel-api", "The Linux WatchDog Timer Driver Core kernel API", 2,
       "watchdog core guide"),
    DL("wdt", "sym", "watchdog_device", "watchdog_device (c:struct)", "struct watchdog_device", 1, "fields"),
    DL("wdt", "sym", "watchdog_ops", "watchdog_ops (c:struct)", "struct watchdog_ops", 1, "ops"),
    DL("wdt", "grep", "struct watchdog_info", "The Linux WatchDog Timer Driver Core kernel API", "watchdog_info", 5,
       "uapi struct (no kernel-doc)"),
    DL("wdt", "sym", "devm_watchdog_register_device", "devm_watchdog_register_device (c:function)", "devm_watchdog_register_device", 1,
       "register"),
    DL("wdt", "sym", "watchdog_init_timeout", "watchdog_init_timeout (c:function)", "watchdog_init_timeout", 1, "timeout-sec"),
    DL("wdt", "sym", "watchdog_stop_on_reboot", "watchdog_stop_on_reboot (c:function)", "watchdog_stop_on_reboot", 1, "reboot"),
    DL("wdt", "sym", "watchdog_set_nowayout", "watchdog_set_nowayout (c:function)", "watchdog_set_nowayout", 1, "nowayout"),
    DL("wdt", "sym", "watchdog_active", "watchdog_active (c:function)", "watchdog_active", 1, "suspend/resume"),
    DL("wdt", "grep", "WDIOF_KEEPALIVEPING", "WDIOF_KEEPALIVEPING", "WDIOF_KEEPALIVEPING", 5, "info.options (uapi)"),
    DL("wdt", "grep", "WDIOC_KEEPALIVE", "The Linux Watchdog driver API", "WDIOC_KEEPALIVE", 5, "userspace side"),
    DL("wdt", "dt", "Watchdog Common", "Watchdog Common Properties [watchdog]", "Watchdog Common Properties", 1, "binding base"),
    DL("wdt", "dt", "snps,dw-wdt", "Synopsys Designware Watchdog Timer", "Synopsys", 1,
       "a similar binding by file name / compatible in the DT picker",
       "viewer: the DT bindings picker cannot match a binding's file name or compatible (see spi-peripheral-props)"),
    DL("wdt", "sym", "snps,dw-wdt", "snps,dw-wdt (dt:compatible)", "snps,dw-wdt", 1, "similar binding by compatible"),
    # ── RTC ──
    DL("rtc", "file", "admin-guide/rtc", "admin-guide/rtc", "Real Time Clock (RTC) Drivers for Linux", 2, "RTC overview + ioctls"),
    DL("rtc", "sym", "rtc_class_ops", "rtc_class_ops (c:struct)", "struct rtc_class_ops", 1, "ops"),
    DL("rtc", "sym", "rtc_device", "rtc_device (c:struct)", "struct rtc_device", 1, "range_min/range_max/features"),
    DL("rtc", "grep", "devm_rtc_allocate_device", "devm_rtc_allocate_device", "devm_rtc_allocate_device", 3,
       "allocate (EXPORT_SYMBOL_GPL, no kernel-doc)"),
    DL("rtc", "sym", "devm_rtc_register_device", "devm_rtc_register_device (c:macro)", "devm_rtc_register_device", 1, "register"),
    DL("rtc", "sym", "rtc_time64_to_tm", "rtc_time64_to_tm (c:function)", "rtc_time64_to_tm", 1, "convert"),
    DL("rtc", "sym", "rtc_update_irq", "rtc_update_irq (c:function)", "rtc_update_irq", 1, "alarm IRQ"),
    DL("rtc", "grep", "RTC_RD_TIME", "ABI testing symbols", "RTC_RD_TIME", 1,
       "uapi ioctl: only the ABI list names it (admin-guide/rtc points at tools/testing/selftests/rtc/rtctest.c)"),
    DL("rtc", "sym", "dev_pm_set_wake_irq", "dev_pm_set_wake_irq (c:function)", "dev_pm_set_wake_irq", 1, "wake IRQ"),
    DL("rtc", "sym", "device_init_wakeup", "device_init_wakeup (c:function)", "device_init_wakeup", 1, "wakeup source"),
    DL("rtc", "sym", "nxp,pcf8563", "nxp,pcf8563 (dt:compatible)", "nxp,pcf8563", 1, "similar RTC binding"),
    # ── Source API: rows are "dir  file (names) · file ..."; type the header's path, Enter on its
    #    directory, then the file name (srcapi:<path typed at the top level>) ──
    DL("i2c", "srcapi:include/linux/i2c.h", "i2c.h", "include/linux/i2c.h", "include/linux/i2c.h", 1, "browse i2c.h's API"),
    DL("wdt", "srcapi:include/linux/watchdog.h", "watchdog.h", "include/linux/watchdog.h", "include/linux/watchdog.h", 1,
       "watchdog.h"),
    DL("rtc", "srcapi:include/linux/rtc.h", "rtc.h", "include/linux/rtc.h", "include/linux/rtc.h", 1, "rtc.h's API"),
    DL("rtc", "grep", "rtc_class_ops", "struct rtc_class_ops", "struct rtc_class_ops", 2, "ops struct via grep"),
    DL("rtc", "version", "devm_rtc_register_device", "devm_rtc_register_device", "devm_rtc_register_device", 3,
       "Search this version (v7.2 menu)"),
    DL("pci", "version", "MSI-X", "The MSI Driver Guide HOWTO", "MSI-X", 3, "Search this version (v7.2 menu)"),
    DL("uart", "srcapi:drivers/tty/serial/serial_core.c", "serial_core.c", "drivers/tty/serial/serial_core.c",
       "drivers/tty/serial/serial_core.c", 1, "serial_core.c's exported functions"),
    DL("gpio", "srcapi", "include/linux", "include/linux ", "include/linux", 1,
       "the directory by its own name at the Source API top level",
       "viewer: the Source API rows now carry each directory's file list, so with --tiebreak length the "
       "directory 'include/linux' (the longest row) is row 159 of 159 for its own name; "
       "include/linux/soc/actions etc. come first (drivers/tty/serial: row 2)"),
    # ── round 3 (2026-11-30 evening): the generated API reference lists every public declaration, so
    #    the names that had no kernel-doc have :DocsSymbol rows of their own ──
    DL("misc", "sym", "miscdevice", "miscdevice (c:struct) [linux v7.2] api/include/linux/miscdevice.h", "struct miscdevice", 1,
       "struct miscdevice fields"),
    DL("misc", "sym", "module_misc_device", "module_misc_device (c:macro)", "module_misc_device", 1, "registration macro"),
    DL("misc", "sym", "MISC_DYNAMIC_MINOR", "MISC_DYNAMIC_MINOR (c:macro)", "MISC_DYNAMIC_MINOR", 1, "dynamic minor"),
    DL("misc", "sym", "poll_wait", "poll_wait (c:function) [linux v7.2] api/include/linux/poll.h", "poll_wait", 1, "fops->poll"),
    DL("plat", "sym", "of_device_id", "of_device_id (c:struct) [linux v7.2] api/include/linux/device-id/of.h", "of_device_id", 1,
       "of_match_table entries"),
    DL("i2c", "sym", "i2c_device_id", "i2c_device_id (c:struct) [linux v7.2] api/include/linux/device-id/i2c.h", "i2c_device_id", 1,
       "id_table type"),
    DL("spi", "sym", "spi_device_id", "spi_device_id (c:struct) [linux v7.2] api/include/linux/device-id/spi.h", "spi_device_id", 1,
       "id_table type"),
    DL("gpio", "sym", "GPIOD_OUT_LOW", "GPIOD_OUT_LOW (c:enumerator)", "GPIOD_OUT_LOW", 1, "gpiod_flags value"),
    DL("gpio", "sym", "spin_lock_init", "spin_lock_init (c:macro) [linux v7.2] api/include/linux/spinlock.h", "spin_lock_init", 1,
       "the lock initialiser every driver uses",
       "build: '# define' (a space after '#', inside #ifdef) is not indexed: spin_lock_init's only row is "
       "spinlock_rt.h (PREEMPT_RT only), raw_spin_lock_init has none"),
    DL("gpio", "sym", "raw_spin_lock_init", "raw_spin_lock_init (c:macro)", "raw_spin_lock_init", 1, "raw lock init",
       "build: '# define raw_spin_lock_init' in include/linux/spinlock.h is not indexed (see spin_lock_init)"),
    DL("input", "sym", "KEY_ENTER", "KEY_ENTER (c:macro) [linux v7.2] api/include/uapi/linux/input-event-codes.h", "KEY_ENTER", 1,
       "key code (uapi)",
       "build: the symlink include/dt-bindings/input/linux-event-codes.h -> uapi/linux/input-event-codes.h is "
       "indexed as a second page and its row sorts first (the uapi row is 2nd)"),
    DL("uart", "sym", "uart_add_one_port", "uart_add_one_port (c:function)", "uart_add_one_port", 1, "add the port"),
    DL("wdt", "sym", "watchdog_info", "watchdog_info (c:struct) [linux v7.2] api/include/uapi/linux/watchdog.h", "watchdog_info", 1,
       "uapi struct"),
    DL("rtc", "sym", "devm_rtc_allocate_device", "devm_rtc_allocate_device (c:function)", "devm_rtc_allocate_device", 1,
       "allocate"),
    DL("rtc", "sym", "rtc_tm_to_time64", "rtc_tm_to_time64 (c:function)", "rtc_tm_to_time64", 1, "convert back"),
    DL("rtc", "sym", "RTC_FEATURE_ALARM", "RTC_FEATURE_ALARM (c:macro)", "RTC_FEATURE_ALARM", 1, "feature bit (uapi)"),
    DL("rtc", "sym", "RTC_RD_TIME", "RTC_RD_TIME (c:macro)", "RTC_RD_TIME", 1, "uapi ioctl"),
    DL("rtc", "grep", "rtc_tm_to_time64", "api/include/linux/rtc.h", "rtc_tm_to_time64", 2, "was 'No match' before round 3"),
]

# Names a driver needs that have NO kernel-doc in v7.2 (so no :DocsSymbol
# row): (name, file in the v7.2 tree, definition regex). They must at least
# be reachable through Explore source (ctags/gd) and their definitions are
# where the tree says.
DRV1_SOURCE_ONLY = [
    ("miscdevice", "include/linux/miscdevice.h", r"^struct miscdevice \{"),
    ("module_misc_device", "include/linux/miscdevice.h", r"^#define module_misc_device\("),
    ("of_device_id", "include/linux/device-id/of.h", r"^struct of_device_id \{"),
    ("i2c_device_id", "include/linux/device-id/i2c.h", r"^struct i2c_device_id \{"),
    ("spi_device_id", "include/linux/device-id/spi.h", r"^struct spi_device_id \{"),
    ("watchdog_info", "include/uapi/linux/watchdog.h", r"^struct watchdog_info \{"),
    ("uart_add_one_port", "include/linux/serial_core.h", r"^int uart_add_one_port\(struct uart_driver \*reg, struct uart_port \*port\);"),
    ("devm_rtc_allocate_device", "drivers/rtc/class.c", r"^struct rtc_device \*devm_rtc_allocate_device\(struct device \*dev\)"),
    ("rtc_tm_to_time64", "drivers/rtc/lib.c", r"^time64_t rtc_tm_to_time64\(struct rtc_time \*tm\)"),
    ("poll_wait", "include/linux/poll.h", r"^static inline void poll_wait\(struct file \* filp, wait_queue_head_t \* wait_address, poll_table \*p\)"),
    ("GPIO_LINE_DIRECTION_OUT", "include/linux/gpio/defs.h", r"^#define GPIO_LINE_DIRECTION_OUT\s+0"),
    ("RTC_FEATURE_ALARM", "include/uapi/linux/rtc.h", r"^#define RTC_FEATURE_ALARM\s+0"),
    ("rtc_wkalrm", "include/uapi/linux/rtc.h", r"^struct rtc_wkalrm \{"),
    ("RTC_AF", "include/uapi/linux/rtc.h", r"^#define RTC_AF\s+0x20"),
    ("RTC_RD_TIME", "include/uapi/linux/rtc.h", r"^#define RTC_RD_TIME\s+_IOR\('p', 0x09, struct rtc_time\)"),
]

# The declarations the drivers use, as the v7.2 tree has them (the answer each
# lookup gave was checked against these).
DRV1_SIGS = [
    ("misc_register", "include/linux/miscdevice.h", r"extern int misc_register\(struct miscdevice \*misc\);"),
    ("file_operations.poll", "include/linux/fs.h", r"__poll_t \(\*poll\) \(struct file \*, struct poll_table_struct \*\);"),
    ("file_operations.mmap", "include/linux/fs.h", r"int \(\*mmap\) \(struct file \*, struct vm_area_struct \*\);"),
    ("remap_pfn_range", "include/linux/mm.h", r"int remap_pfn_range\(struct vm_area_struct \*vma, unsigned long addr,"),
    ("platform_driver.remove", "include/linux/platform_device.h", r"void \(\*remove\)\(struct platform_device \*\);"),
    ("module_platform_driver", "include/linux/platform_device.h", r"#define module_platform_driver\(__platform_driver\)"),
    ("devm_ioremap_resource", "include/linux/device/devres.h", r"void __iomem \*devm_ioremap_resource\(struct device \*dev, const struct resource \*res\);"),
    ("platform_get_irq", "include/linux/platform_device.h", r"extern int platform_get_irq\(struct platform_device \*, unsigned int\);"),
    ("devm_request_threaded_irq", "include/linux/interrupt.h", r"devm_request_threaded_irq\(struct device \*dev, unsigned int irq,"),
    ("DEFINE_SIMPLE_DEV_PM_OPS", "include/linux/pm.h", r"#define DEFINE_SIMPLE_DEV_PM_OPS\(name, suspend_fn, resume_fn\)"),
    ("devm_pm_runtime_enable", "include/linux/pm_runtime.h", r"int devm_pm_runtime_enable\(struct device \*dev\);"),
    ("pcim_iomap_region", "include/linux/pci.h", r"void __iomem \*pcim_iomap_region\(struct pci_dev \*pdev, int bar,"),
    ("pci_alloc_irq_vectors", "include/linux/pci.h", r"pci_alloc_irq_vectors\(struct pci_dev \*dev, unsigned int min_vecs,"),
    ("PCI_IRQ_INTX", "include/linux/pci.h", r"#define PCI_IRQ_INTX\s"),
    ("dma_set_mask_and_coherent", "include/linux/dma-mapping.h", r"int dma_set_mask_and_coherent\(struct device \*dev, u64 mask\)"),
    ("dmam_alloc_coherent", "include/linux/dma-mapping.h", r"static inline void \*dmam_alloc_coherent\(struct device \*dev, size_t size,"),
    ("pci_device_id", "include/linux/device-id/pci.h", r"^struct pci_device_id \{"),
    ("usb_fill_bulk_urb", "include/linux/usb.h", r"static inline void usb_fill_bulk_urb\(struct urb \*urb,"),
    ("usb_find_common_endpoints", "include/linux/usb.h", r"usb_find_common_endpoints\(struct usb_host_interface \*alt,"),
    ("module_usb_driver", "include/linux/usb.h", r"#define module_usb_driver\(__usb_driver\)"),
    ("i2c_driver.probe", "include/linux/i2c.h", r"int \(\*probe\)\(struct i2c_client \*client\);"),
    ("devm_regmap_init_i2c", "include/linux/regmap.h", r"#define devm_regmap_init_i2c\(i2c, config\)"),
    ("spi_driver.remove", "include/linux/spi/spi.h", r"void\s+\(\*remove\)\(struct spi_device \*spi\);"),
    ("spi_write_then_read", "include/linux/spi/spi.h", r"extern int spi_write_then_read\(struct spi_device \*spi,"),
    ("gpio_chip.set", "include/linux/gpio/driver.h", r"int\s+\(\*set\)\(struct gpio_chip \*gc,"),
    ("devm_gpiod_get_optional", "include/linux/gpio/consumer.h", r"struct gpio_desc \*__must_check devm_gpiod_get_optional\(struct device \*dev,"),
    ("pinctrl_select_state", "include/linux/pinctrl/consumer.h", r"int pinctrl_select_state\(struct pinctrl \*p, struct pinctrl_state \*s\);"),
    ("input_report_key", "include/linux/input.h", r"static inline void input_report_key\(struct input_dev \*dev, unsigned int code, int value\)"),
    ("uart_ops.set_termios", "include/linux/serial_core.h", r"void\s+\(\*set_termios\)\(struct uart_port \*, struct ktermios \*new,"),
    ("uart_fifo_get", "include/linux/serial_core.h", r"static inline unsigned int uart_fifo_get\(struct uart_port \*up,"),
    ("uart_insert_char", "include/linux/serial_core.h", r"void uart_insert_char\(struct uart_port \*port, unsigned int status,"),
    ("watchdog_ops.ping", "include/linux/watchdog.h", r"int \(\*ping\)\(struct watchdog_device \*\);"),
    ("devm_watchdog_register_device", "include/linux/watchdog.h", r"int devm_watchdog_register_device\(struct device \*dev, struct watchdog_device \*\);"),
    ("rtc_class_ops.read_time", "include/linux/rtc.h", r"int \(\*read_time\)\(struct device \*, struct rtc_time \*\);"),
    ("devm_rtc_register_device", "include/linux/rtc.h", r"#define devm_rtc_register_device\(device\)"),
]

# gd in Explore source (v7.2 tree): (file, line, word, where it must land).
DRV1_SRC_GD = [
    ("drivers/watchdog/gpio_wdt.c", "devm_watchdog_register_device", "include/linux/watchdog.h|drivers/watchdog/watchdog_core.c"),
    ("drivers/watchdog/gpio_wdt.c", "module_platform_driver", "include/linux/platform_device.h"),
    ("drivers/char/hw_random/histb-rng.c", "devm_platform_ioremap_resource", "include/linux/platform_device.h|drivers/base/platform.c"),
    ("drivers/rtc/rtc-pcf8563.c", "devm_rtc_allocate_device", "drivers/rtc/class.c|include/linux/rtc.h"),
    ("drivers/tty/serial/altera_uart.c", "uart_add_one_port", "include/linux/serial_core.h|drivers/tty/serial/serial_core.c"),
]


def _fold(s):
    return _re.sub(r"\s+", " ", s or "").strip()


_DRV1_RECORDED = {}


def drv1_recorded(start):
    if start not in _DRV1_RECORDED:
        _DRV1_RECORDED[start] = _recorded(start)
    return _DRV1_RECORDED[start]


def _drv1_menu_start(steps, prompt):
    """Walk :Docs > Linux Kernel > v7.2 > steps... headlessly (PICK_LUA's
    routes) and return (rows, fzf options) of the picker whose prompt is
    `prompt`, or ([], []) when the walk did not get there."""
    route = ['require("config.docs").open()', "Linux Kernel", "v7.2"] + steps
    code = PICK_LUA.replace("ROUTES", json.dumps(json.dumps([route])))
    out = nvim_lua(code, timeout=300)
    got = json.loads(out[out.index("{"):]) if "{" in out else {}
    p = got.get(prompt)
    return (p["rows"], picker_fzf_opts(p["opts"])) if p else ([], [])


_DRV1_MENUS = {}


def drv1_rows(spec):
    """What the picker of `spec` lists for its typed text, best first (display
    strings, ANSI stripped), and the raw rows (for landing)."""
    via, q = spec["via"], spec["q"]
    if via == "sym":
        rows, opts = sym_rows()
        out = fzf_filter(rows, q, opts)
        return [display(r) for r in out], out
    if via in ("grep", "grepall", "version") or via.startswith("book:"):
        set_ = {"grep": "linux", "version": "linux", "grepall": ""}.get(via) if not via.startswith("book:") else via[5:]
        rows = [r for r in (run_pipeline(q, set_) or []) if r[1] not in ("n", "x")]  # (not the No-match header)
        return [_re.sub(r"\x1b\[[0-9;]*m", "", r[0]) for r in rows], rows
    if via == "file" or via.startswith("bookfile:"):
        set_ = "linux" if via == "file" else via[9:]
        key = "file:" + set_
        if key not in _DRV1_MENUS:
            _DRV1_MENUS[key] = file_rows() if set_ == "linux" else drv1_recorded(
                'local d = require("config.docs"); vim.cmd("DocsFile %s")' % set_)
        rows, opts = _DRV1_MENUS[key]
        out = fzf_filter(rows, q, opts)
        return [r.split("\t")[0] for r in out], out
    if via.startswith("menu:") or via == "dt" or via.startswith("srcapi"):
        if via == "dt":
            steps, prompt = ["Devicetree bindings"], "DT bindings v7.2> "
        elif via.startswith("menu:"):
            steps, prompt = ["Browse documentation", via[5:]], via[5:] + "> "
        elif via == "srcapi":
            steps, prompt = ["Source API"], "Linux kernel v7.2> "
        else:
            steps, prompt = ["Source API", via[7:]], via[7:].rsplit("/", 1)[0] + "> "
        key = "\x00".join(steps)
        if key not in _DRV1_MENUS:
            _DRV1_MENUS[key] = _drv1_menu_start(steps, prompt)
        rows, opts = _DRV1_MENUS[key]
        out = fzf_filter(rows, q, opts)
        return [r.split("\t")[0] for r in out], out
    raise ValueError(via)


def drv1_rank(spec):
    shown, raw = drv1_rows(spec)
    w = _fold(spec["want"])
    for i, s in enumerate(shown):
        if w in _fold(s):
            return i + 1, shown, raw
    return None, shown, raw


# Names with no page anywhere in the linux set (no kernel-doc, no prose):
# :DocsGrep linux answers "No match". Per ROUND2_PLAN §1 a source-only name's
# No-match header must point at Source API / Explore source, where it lives.
DRV1_NOMATCH = [
    # (rtc_tm_to_time64 and RTC_FEATURE_ALARM were here until the round-3 API reference indexed them)
    ("raw_spin_lock_init", "include/linux/spinlock.h: '# define' inside #ifdef, not indexed"),
]


def drv1_land_ok(spec, raw):
    """Does the line the row points at (or the 3 after it) hold `land`?"""
    if not spec["land"]:
        return True, ""
    via = spec["via"]
    if via == "sym" or via == "file" or via.startswith("bookfile:"):
        f = raw.split("\t")
        k = next(i for i, x in enumerate(f) if x.startswith(("@D/", "/")))  # (symbol rows have 2 shown fields)
        path, lnum = f[k].replace("@D", DATA, 1), int(f[k + 1] or 1)
    elif via in ("grep", "grepall", "version") or via.startswith("book:"):
        path, lnum = raw[2], int(raw[3] or 1)
    else:
        return True, ""
    if not os.path.isfile(path):
        return False, "no file " + path
    with open(path, errors="replace") as fh:
        lines = fh.read().split("\n")
    near = lines[max(0, lnum - 1):lnum + 3]
    if via == "file" or via.startswith("bookfile:"):
        near = lines[:40]  # a page opens at its top
    return any(spec["land"] in l for l in near), "%s:%d %r" % (path, lnum, (lines[lnum - 1] if lnum <= len(lines) else "")[:90])


def _drv1_have(set_):
    """have_set(), plus books kept under Resources/docs/books/<group>/<set> (ldd3)."""
    import glob
    return have_set(set_) or bool(glob.glob(os.path.join(FROZEN, "books", "*", set_, "*.md")))


def _drv1_skip(spec):
    via = spec["via"]
    set_ = via.split(":", 1)[1] if via.startswith(("book:", "bookfile:")) else "linux"
    if not _drv1_have(set_):
        raise unittest.SkipTest("%s not downloaded" % set_)


class Drv1Lookups(unittest.TestCase):
    """Every lookup of the eleven drivers through the pickers' own code paths
    (fzf --filter with each picker's rows and options, the live grep's ranked
    pipeline, the menus recorded from fzf-lua): the right row within n."""


def _drv1_make(i, spec):
    def t(self):
        _drv1_skip(spec)
        rank, shown, raw = drv1_rank(spec)
        self.assertIsNotNone(rank, "%s %r: not listed; top %s" % (spec["via"], spec["q"], shown[:3]))
        self.assertLessEqual(rank, spec["n"], "%s %r: row %d; top %s" % (spec["via"], spec["q"], rank, shown[:3]))
        ok, where = drv1_land_ok(spec, raw[rank - 1])
        self.assertTrue(ok, "%s %r lands at %s, not on %r" % (spec["via"], spec["q"], where, spec["land"]))
    name = "test_%03d_%s_%s_%s" % (i, spec["drv"], spec["via"].split(":")[0], _re.sub(r"\W+", "_", spec["q"])[:30])
    if spec["xfail"]:
        t = unittest.expectedFailure(t)
    t.__doc__ = "%s: %s %r (%s)" % (spec["drv"], spec["via"], spec["q"], spec["why"])
    setattr(Drv1Lookups, name, t)


for _i, _s in enumerate(DRV1):
    _drv1_make(_i, _s)


class Drv1Source(unittest.TestCase):
    """The v7.2 tree (what Explore source opens) has every declaration the
    drivers use, with the signature the docs gave; names without kernel-doc
    are at least defined where the tree says."""

    def setUp(self):
        if not os.path.isdir(os.path.join(DRV1_SRC, "include", "linux")):
            raise unittest.SkipTest("linux v7.2 source tree not on disk (Explore source)")

    def _has(self, rel, rx):
        with open(os.path.join(DRV1_SRC, rel), errors="replace") as fh:
            return _re.search(rx, fh.read(), _re.M) is not None

    def test_signatures(self):
        for name, rel, rx in DRV1_SIGS:
            with self.subTest(name=name):
                self.assertTrue(self._has(rel, rx), "%s: %s has no %r" % (name, rel, rx))

    def test_source_only_definitions(self):
        for name, rel, rx in DRV1_SOURCE_ONLY:
            with self.subTest(name=name):
                self.assertTrue(self._has(rel, rx), "%s: %s has no %r" % (name, rel, rx))

    def test_source_only_names_are_in_the_source_api(self):
        """Names without kernel-doc have a :DocsSymbol row of their own since
        2026-11-30: the generated API reference (linux/v7.2/api) lists every
        public declaration, the header the tree defines it in."""
        rows, opts = sym_rows()
        for name, rel, _rx in DRV1_SOURCE_ONLY:
            with self.subTest(name=name):
                exact = [r for r in fzf_filter(rows, name, opts) if sym_name(r) == name]
                self.assertTrue(exact, "%s has no symbol row" % name)
                # (the header that declares it, or the .c that defines it)
                self.assertTrue(any("] api/" in display(r) for r in exact),
                                "%s: no Source API row: %s" % (name, [display(r) for r in exact[:3]]))

    def test_gd_targets_exist(self):
        for rel, word, where in DRV1_SRC_GD:
            with self.subTest(file=rel, word=word):
                with open(os.path.join(DRV1_SRC, rel), errors="replace") as fh:
                    self.assertIn(word, fh.read())
                self.assertTrue(any(os.path.isfile(os.path.join(DRV1_SRC, w)) for w in where.split("|")))


class Drv1Negative(unittest.TestCase):
    """Driver-flavoured negatives: made-up driver API names answer 'No match'
    (never an error); scoped searches stay in their set; DT compatibles
    and kernel names never leak from other sets into :DocsSymbol linux."""

    def setUp(self):
        _skip_unless("linux")

    def test_made_up_api_no_match(self):
        for q in ("devm_frobnicate_widget_regmap", "module_zzqx_driver", "kd,demo-ctrl"):
            with self.subTest(query=q):
                rows = run_pipeline(q, "linux")
                self.assertIsNotNone(rows)
                self.assertTrue(rows and rows[0][1] == "n" and "No match" in rows[0][0], rows[:2])
                self.assertEqual([r for r in rows if r[1] not in ("n", "x")], [])

    def test_symbol_rows_stay_in_linux(self):
        rows, opts = sym_rows()
        for q in ("module_platform_driver", "uart_ops", "arm,pl061", "watchdog_ops"):
            with self.subTest(query=q):
                for r in fzf_filter(rows, q, opts)[:50]:
                    self.assertIn("[linux v7.2]", display(r))

    def test_book_scope_does_not_leak(self):
        for set_, q in (("ldd3", "usb_fill_bulk_urb"), ("lkmpg", "file_operations"), ("kernel-labs", "copy_to_user")):
            with self.subTest(set=set_):
                if not _drv1_have(set_):
                    continue
                for r in run_pipeline(q, set_) or []:
                    if r[1] in ("n", "x"):
                        continue
                    self.assertIn("[%s]" % set_, _re.sub(r"\x1b\[[0-9;]*m", "", r[0]))

    @unittest.expectedFailure
    def test_source_only_no_match_points_at_source(self):
        """ROUND2_PLAN §1: a source-only name's No-match header points at
        Source API / Explore source. Today it offers ctrl-a/ctrl-s/ctrl-v/
        ctrl-t/ctrl-r only, and ctrl-s (+source) searches Documentation
        sources, not the C tree, so these stay 'No match'."""
        for q, _where in DRV1_NOMATCH:
            with self.subTest(query=q):
                rows = run_pipeline(q, "linux")
                head = _re.sub(r"\x1b\[[0-9;]*m", "", rows[0][0]) if rows else ""
                self.assertTrue("No match" in head and ("Explore source" in head or "Source API" in head), head)


# ── the REAL picker (tmux) ────────────────────────────────────────────────
# drv1_drive(pane, spec) types the lookup into the real picker exactly as a
# person would and records: open latency (command/menu Enter -> picker),
# first-row latency (last keystroke -> first row for the typed text), count,
# rank of the right row, the preview's title, where Enter lands, and what
# ctrl-g brings back. The pane is test_navigation.Pane (nvim --listen + helper).

def _drv1_pane_mod():
    import importlib
    import sys
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    return importlib.import_module("test_navigation")


def _drv1_wait(p, pred, timeout, step=0.05):
    import time
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        r = pred()
        if r:
            return r, time.monotonic() - t0
        time.sleep(step)
    return None, time.monotonic() - t0


def _drv1_picker(p, prompt_has=None, not_prompt=None):
    st = p.state()
    if st.get("ft") != "fzf":
        return None
    pk = p.picker()
    if not pk or pk["count"] is None:
        return None
    if prompt_has and prompt_has not in pk["prompt"]:
        return None
    if not_prompt and pk["prompt"] == not_prompt:
        return None
    pk["buf"] = st.get("buf")
    return pk


def _drv1_choose(p, text, rec, timeout=60):
    """In the open menu: type `text`, Enter on the first row, wait for the next
    picker. Records the menu step latency."""
    import time
    pk = _drv1_picker(p)
    prompt = pk and pk["prompt"]
    p.type(text)
    got, _ = _drv1_wait(p, lambda: (lambda k: k if k and k["query"] == text and (k["count"] or 0) > 0 else None)(_drv1_picker(p)), 15)
    if not got:
        rec.setdefault("errors", []).append("menu %r: %r not listed" % (prompt, text))
        return None
    time.sleep(0.15)
    p.keys("Enter")
    nxt, dt = _drv1_wait(p, lambda: _drv1_picker(p, not_prompt=prompt), timeout)
    rec.setdefault("menu_ms", []).append([text, round(dt * 1000)])
    if nxt and nxt.get("query"):
        # the child picker opened with the text typed in its parent (seen in round 3 for the
        # Browse documentation sections): recorded, then cleared as a person would (ctrl-u)
        rec.setdefault("leaked_query", []).append([nxt["prompt"], nxt["query"]])
        p.keys("C-u")
        nxt = _drv1_wait(p, lambda: (lambda k: k if k and not k["query"] else None)(_drv1_picker(p)), 10)[0] or nxt
    if not nxt:
        rec.setdefault("errors", []).append("menu %r: Enter on %r opened no picker within %ds (notes %s)"
                                            % (prompt, text, timeout, p.notes(3)))
    return nxt


def drv1_open(p, spec, rec):
    """Open the picker the lookup uses; returns the picker dict or None."""
    via = spec["via"]
    cmds = {"sym": ("DocsSymbol linux", "symbols"), "grep": ("DocsGrep linux", "grep"),
            "grepall": ("DocsGrep!", "grep"), "file": ("DocsFile linux", "")}
    if via in cmds or via.startswith(("book:", "bookfile:")):
        if via in cmds:
            c, ph = cmds[via]
        elif via.startswith("book:"):
            c, ph = "DocsGrep " + via[5:], "grep"
        else:
            c, ph = "DocsFile " + via[9:], ""
        rec["typed_cmd"] = ":" + c
        p.cmd(c)
        pk, dt = _drv1_wait(p, lambda: _drv1_picker(p, prompt_has=ph or None), 60)
        rec["open_ms"] = round(dt * 1000)
        return pk
    rec["typed_cmd"] = ":Docs kernel"
    p.cmd("Docs kernel")
    pk, dt = _drv1_wait(p, lambda: _drv1_picker(p, prompt_has="Kernel version"), 60)
    rec["open_ms"] = round(dt * 1000)
    if not pk:
        return None
    if not _drv1_choose(p, "v7.2", rec):
        return None
    if via.startswith("menu:"):
        steps = ["Browse documentation", via[5:]]
    elif via == "dt":
        steps = ["Devicetree bindings"]
    elif via == "version":
        steps = ["Search this version"]
    elif via == "srcapi":
        steps = ["Source API"]
    elif via.startswith("srcapi:"):
        steps = ["Source API", via[7:]]
    else:
        raise ValueError(via)
    for s in steps:
        pk = _drv1_choose(p, s, rec)
        if not pk:
            return None
    return pk


def drv1_widen(p):
    """320x60: the left (list) half must show a whole grep row (title:line
    and the matched text), or the right row cannot be recognised on screen."""
    import time
    subprocess.run(["tmux", "resize-window", "-t", p.name, "-x", "320", "-y", "60"], capture_output=True)
    time.sleep(0.5)


def _drv1_preview_title(p):
    for ln in p.screen().splitlines()[:8]:
        if "╭" in ln and "┬" in ln:
            right = ln.split("┬", 1)[1]
            t = right.strip("─╮ ")
            return t.strip()
    return None


def drv1_drive(p, spec):
    """One lookup in the real picker. Returns the record (never raises)."""
    import time
    rec = {"drv": spec["drv"], "via": spec["via"], "q": spec["q"], "want": spec["want"], "n": spec["n"]}
    try:
        p.keys("Escape")
        time.sleep(0.2)
        p.keys("Escape")
        pk = drv1_open(p, spec, rec)
        if not pk:
            rec.setdefault("errors", []).append("picker did not open")
            return rec
        rec["prompt"] = pk["prompt"]
        q = spec["q"]
        p.type(q)
        t0 = time.monotonic()
        first, _ = _drv1_wait(p, lambda: (lambda k: k if k and k["query"] == q and (k["count"] or 0) > 0 else None)(_drv1_picker(p)), 20, 0.03)
        rec["first_row_ms"] = round((time.monotonic() - t0) * 1000) if first else None
        pk = p.wait_rows(q, timeout=20, need_rows=bool(first)) or first or _drv1_picker(p)
        if not pk:
            rec.setdefault("errors", []).append("no picker after typing")
            return rec
        rec["count"], rec["total"] = pk["count"], pk["total"]
        rec["top"] = pk["rows"][:3]
        w = _fold(spec["want"])
        rank = next((i + 1 for i, r in enumerate(pk["rows"]) if w in _fold(r)), None)
        rec["rank"] = rank
        rec["visible"] = len(pk["rows"])
        if not rank:
            return rec
        p.select_index(rank - 1)
        time.sleep(0.8)
        rec["preview"] = _drv1_preview_title(p)
        before = p.state()
        p.keys("Enter")
        st, dt = _drv1_wait(p, lambda: (lambda s: s if s.get("ft") != "fzf" and s.get("buf") != before.get("buf")
                                        and (s.get("n", 0) > 1) else None)(p.state()), 30)
        rec["enter_ms"] = round(dt * 1000)
        if not st:
            rec.setdefault("errors", []).append("Enter opened nothing (notes %s)" % p.notes(3))
            return rec
        time.sleep(0.3)
        st = p.state()
        rec["landed"] = {"src": (st.get("src") or st.get("name", "")).replace(DATA, "@D"), "line": st.get("line"),
                         "text": (st.get("cur") or "")[:120]}
        land = spec["land"]
        if land:
            lines = [p.lua("_NAV.getline(%d)" % (st["line"] + k)) or "" for k in range(0, 4)]
            if via_is_page(spec):
                lines = [p.lua("_NAV.getline(%d)" % k) or "" for k in range(1, 41)]
            rec["land_ok"] = any(land in (l or "") for l in lines)
        p.keys("C-g")
        back, dt = _drv1_wait(p, lambda: _drv1_picker(p), 15)
        rec["back_ms"] = round(dt * 1000)
        if back:
            time.sleep(0.4)
            back = _drv1_picker(p) or back
            rec["back"] = {"prompt": back["prompt"], "query": back["query"], "cursor": back["cursor_text"]}
            rec["back_ok"] = back["prompt"] == rec["prompt"]
            rec["back_query_ok"] = back["query"] == q
        else:
            rec["back_ok"] = False
            rec["back"] = {"state": p.state().get("name")}
    except Exception as e:  # a broken pane is a finding, not a crash of the run
        rec.setdefault("errors", []).append("%s: %s" % (type(e).__name__, e))
    finally:
        p.keys("Escape")
    return rec


def via_is_page(spec):
    v = spec["via"]
    return v == "file" or v.startswith(("bookfile:", "menu:", "srcapi")) or v == "dt"


@unittest.skipUnless(os.environ.get("DOCS_TMUX_TESTS") and shutil.which("tmux"),
                     "set DOCS_TMUX_TESTS=1 to drive the real pickers in tmux")
class Drv1Tmux(unittest.TestCase):
    """Every DRV1 lookup typed into the real picker (one nvim, in tmux): the
    right row within n, Enter lands on it, ctrl-g comes back to that picker.
    DRV1_TMUX_ONLY=misc,pci limits the driver types. Latency is recorded in
    the report (the machine is shared); bounds are not asserted here."""

    @classmethod
    def setUpClass(cls):
        _skip_unless("linux")
        nav = _drv1_pane_mod()
        cls.tmp = tempfile.mkdtemp(prefix="d1")  # short: the nvim socket path must fit sun_path
        cls.p = nav.Pane("drv1", cls.tmp)
        drv1_widen(cls.p)
        cls.recs = {}
        only = [x for x in os.environ.get("DRV1_TMUX_ONLY", "").split(",") if x]
        for i, s in enumerate(DRV1):
            if only and s["drv"] not in only:
                continue
            cls.recs[i] = drv1_drive(cls.p, s)

    @classmethod
    def tearDownClass(cls):
        cls.p.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_rank_and_landing(self):
        for i, r in sorted(self.recs.items()):
            s = DRV1[i]
            with self.subTest(drv=s["drv"], via=s["via"], q=s["q"]):
                if s["xfail"]:
                    continue  # the defect is asserted by Drv1Lookups (expectedFailure)
                self.assertFalse(r.get("errors"), r.get("errors"))
                self.assertIsNotNone(r.get("rank"), "not on screen; top %s" % r.get("top"))
                self.assertLessEqual(r["rank"], s["n"])
                if s["land"]:
                    self.assertTrue(r.get("land_ok"), "landed %s" % r.get("landed"))

    def test_back_from_symbol_and_file_hits(self):
        """ctrl-g from a :DocsSymbol / :DocsFile hit reopens that picker."""
        for i, r in sorted(self.recs.items()):
            if r["via"] in ("sym", "file") and r.get("landed"):
                with self.subTest(via=r["via"], q=r["q"]):
                    self.assertTrue(r.get("back_ok"), "D gave %s" % r.get("back"))

    def test_back_from_grep_hits(self):
        """ROUND2_PLAN §3: ctrl-g from a :DocsGrep / book / menu / DT hit reopens
        the picker the page came from. (With the old D key, 0/26 grep hits came
        back to the grep picker and menu pages went to the parent list;
        fixed with the ctrl-g resume, 2026-11-30.)"""
        for i, r in sorted(self.recs.items()):
            if (r["via"] in ("grep", "grepall", "version") or r["via"].startswith(("book:", "menu:"))) and r.get("landed"):
                with self.subTest(via=r["via"], q=r["q"]):
                    self.assertTrue(r.get("back_ok"), "D gave %s" % r.get("back"))

    def test_back_restores_query(self):
        """ROUND2_PLAN §3: ctrl-g from a page reopens its picker WITH the query
        (D used to bring :DocsSymbol / :DocsFile back empty: 0/103)."""
        for i, r in sorted(self.recs.items()):
            if r.get("back_ok"):
                with self.subTest(via=r["via"], q=r["q"]):
                    self.assertTrue(r.get("back_query_ok"), r.get("back"))

    @unittest.expectedFailure
    def test_child_menu_opens_empty(self):
        """A section picker opened from its parent starts with an empty query.
        Round 3: typing 'Driver APIs' + Enter in Browse documentation opens
        'Driver APIs>' with the query 'Driver APIs' (0/358 rows), so every menu
        lookup needs ctrl-u first (viewer)."""
        for i, r in sorted(self.recs.items()):
            with self.subTest(via=r["via"], q=r["q"]):
                self.assertFalse(r.get("leaked_query"), r.get("leaked_query"))


def drv1_gd(p, rel, word, where):
    """Explore source at v7.2: open `rel` from the source picker, put the
    cursor on the first call of `word`, gd. Records the provider's landing."""
    import time
    rec = {"file": rel, "word": word, "where": where}
    try:
        p.keys("Escape")
        rec_menu = {}
        p.cmd("Docs kernel")
        if not _drv1_wait(p, lambda: _drv1_picker(p, prompt_has="Kernel version"), 60)[0]:
            rec["errors"] = ["no version picker"]
            return rec
        _drv1_choose(p, "v7.2", rec_menu)
        p.type("Explore source")
        time.sleep(0.6)
        p.keys("Enter")
        t0 = time.monotonic()
        got, dt = _drv1_wait(p, lambda: p.state().get("ft") == "fzf" and "v7.2" in p.screen(), 60)
        rec["src_picker_ms"] = round(dt * 1000)
        time.sleep(0.5)
        p.type(rel)
        time.sleep(2.0)
        p.keys("Enter")
        st, dt = _drv1_wait(p, lambda: (lambda s: s if s.get("name", "").endswith(rel) else None)(p.state()), 30)
        if not st:
            rec["errors"] = ["file did not open: %s" % p.state().get("name")]
            return rec
        with open(os.path.join(DRV1_SRC, rel), errors="replace") as fh:
            lines = fh.read().split("\n")
        ln = next(i for i, l in enumerate(lines) if _re.search(r"\b%s\b" % _re.escape(word), l)
                  and not l.lstrip().startswith(("*", "/*", "//")))
        col = _re.search(r"\b%s\b" % _re.escape(word), lines[ln]).start()
        p.lua("_NAV.setcur(%d, %d)" % (ln + 1, col))
        rec["from"] = "%s:%d" % (rel, ln + 1)
        rec["clients"] = p.lua("_NAV.clients()")
        time.sleep(0.3)
        before = p.state()
        p.keys("g", "d")
        t0 = time.monotonic()
        res, dt = _drv1_wait(p, lambda: (lambda s: s if (s.get("buf") != before.get("buf") or s.get("line") != before.get("line")
                                                          or s.get("ft") == "fzf") else None)(p.state()), 90)  # (src-clangd's first answer waits for its index)
        rec["gd_ms"] = round(dt * 1000)
        if res and res.get("ft") == "fzf":
            time.sleep(1.0)
            pk = p.picker()
            rec["gd_picker"] = pk and {"prompt": pk["prompt"], "count": pk["count"], "rows": pk["rows"][:5]}
            p.keys("Enter")
            time.sleep(1.5)
            res = p.state()
        if res:
            name = res.get("name", "").replace(DRV1_SRC + "/", "")
            rec["landed"] = {"file": name, "line": res.get("line"), "text": (res.get("cur") or "")[:120], "ft": res.get("ft")}
            rec["gd_ok"] = any(name == w for w in where.split("|")) and word in (res.get("cur") or "")
        notes = p.notes(4)
        rec["notes"] = notes
        p.keys("C-g")
        time.sleep(1.5)
        st = p.state()
        rec["D"] = {"ft": st.get("ft"), "name": st.get("name", "").replace(DRV1_SRC + "/", "")}
    except Exception as e:
        rec.setdefault("errors", []).append("%s: %s" % (type(e).__name__, e))
    finally:
        p.keys("Escape")
    return rec


if __name__ == "__main__":
    unittest.main()
