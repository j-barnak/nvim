"""Task-simulation regression tests: emulators, hypervisors, firmware, OS
development and memory models.

The lookups a developer makes while writing a Multiboot2 kernel, setting up
long mode / paging / GDT / IDT, writing a UEFI application with edk2, porting
coreboot, using U-Boot, configuring Xen, programming seL4, scripting gem5,
debugging under Bochs, emulating with Styx, writing herd7 litmus tests,
writing a NetBSD driver, a Win32 program or a KMDF driver, and reading the
SPDM spec (report: scratchpad/reports/tasksim_osdev.md).

Every lookup goes through the REAL code paths of lua/config/docs.lua:

  * :DocsGrep   -> _grep_cmd(query, scope[, state]) (rg order: "is it found
                   at all") and, when present, _grep_pipeline (the ranked rows
                   the live picker shows: "where does it land");
  * scope       -> _set_scope("<name as typed>");
  * :DocsFile   -> _file_entries(scope), filtered with `fzf --filter` the
                   way the picker filters what is typed;
  * :DocsSymbol -> symbols(set) with fzf stubbed, filtered the same way;
  * :Docs <key> -> the provider's own pickers, driven with fzf stubbed
                   (clones of big trees and site builds are refused).

One headless nvim evaluates everything once (setUpModule). A test whose doc
set is not downloaded is skipped.

  test_ok_*    works today and must keep working;
  test_gap_*   expectedFailure: content, scoping or listing the library
               lacks today (turns green when the fix lands; see the report);
  test_rank_*  expectedFailure: found, but not in the top N rows of the
               ranked picker yet;
  test_neg_*   negative cases: nothing found cleanly, scope never leaks,
               odd input is safe, invalid regex shows rg's error;
  test_speed_* latency bounds for the ranked pipeline.

Run:  cd ~/.config/nvim && python3 -m unittest Resources/tools/tests/test_tasks_osdev.py -v
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest

CONFIG = os.path.expanduser("~/.config/nvim")
DATA = os.path.expanduser("~/.local/share/nvim/docs")
FROZEN = os.path.join(CONFIG, "Resources/docs")
STD = os.path.join(DATA, "std")


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def page(setname, title):
    """sha prefix of a frozen web page by its exact index title (None if absent)."""
    p = os.path.join(FROZEN, setname, "index.tsv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        for ln in fh:
            f = ln.rstrip("\n").split("\t")
            if len(f) >= 2 and f[0] == title:
                return sha(f[1])[:16]
    return None


def newest(prov, pred=lambda d: True):
    d = os.path.join(DATA, prov)
    if not os.path.isdir(d):
        return None
    vs = [v for v in os.listdir(d) if os.path.isdir(os.path.join(d, v)) and not v.startswith(".") and pred(v)]
    if not vs:
        return None

    def key(s):
        return [int(x) for x in "".join(c if c.isdigit() else " " for c in s).split()]
    return os.path.join(d, sorted(vs, key=key)[-1])


XEN = newest("xen", lambda v: v.startswith("RELEASE-"))
COREBOOT = newest("coreboot", lambda v: v[:1].isdigit())
UBOOT = newest("uboot", lambda v: v.startswith("v"))
NETBSD = os.path.join(DATA, "netbsd/share")
UEFIWIKI = os.path.join(DATA, "uefi-wiki/wiki")
WINSDK = os.path.join(DATA, "winsdk/master")
WINDRV = os.path.join(DATA, "windriver/master")
ANDROID = os.path.join(DATA, "android/master")
HERDTOOLS = os.path.join(DATA, "herdtools7/master")
SPDM = os.path.join(STD, "spdm")
F = lambda s: os.path.join(FROZEN, s)  # noqa: E731
LINSIDES = F("books/books-linux/linux-insides")
CMU = F("books/books-os/writing-a-bootloader-from-scratch-cmu-15-410")
MB2_KEY = sha("https://www.gnu.org/software/grub/manual/multiboot2/multiboot.html#r2")[:16]

OSDEV = lambda t: page("osdev", t)  # noqa: E731

# ── :DocsGrep lookups ────────────────────────────────────────────────────
# id, scope as typed (or abs path, "" = everything), query, expected path
# fragments (any), needs (paths that must exist), regex
LOOKUPS = []


def L(i, scope, query, expect, needs=(), regex=False):
    LOOKUPS.append({"id": i, "scope": scope or "", "query": query, "regex": regex,
                    "expect": [e for e in expect if e], "needs": [n for n in needs if n is not None] if all(n is not None for n in needs) else ["/nonexistent"]})


# T1 Multiboot2 kernel
L("T1.01", "", "multiboot_tag_mmap", [".webcache/"], [F("osdev")])  # the rendered Multiboot2 spec
L("T1.02", "", "MULTIBOOT2_HEADER_MAGIC", [".webcache/"], [F("osdev")])
L("T1.05", "osdev", "multiboot2", [OSDEV("Other / Multiboot"), OSDEV("Tools / GRUB")], [F("osdev")])
L("T1.09", "osdev", "0x36d76289", [OSDEV("Other / Multiboot")], [F("osdev")])
# T2 long mode / paging / GDT / IDT
L("T2.06", "osdev", "EFER", [OSDEV("Other / Setting Up Long Mode")], [F("osdev")])
L("T2.07", "osdev", "lgdt", [OSDEV("Introduction / GDT Tutorial"), OSDEV("Introduction / Global Descriptor Table")], [F("osdev")])
L("T2.08", "x86-insns", "LGDT", [".webcache/"], [F("x86-insns")])
L("T2.10", "writing-an-os-in-rust", "Interrupt Stack Table", [page("writing-an-os-in-rust", "Double Faults")], [F("writing-an-os-in-rust")])
L("T2.11", "linux-insides", "startup_64", ["Transition to 64-bit mode"], [LINSIDES])
L("T2.13", "osdev", "interrupt gate", [OSDEV("Hardware / Interrupt Descriptor Table")], [F("osdev")])
L("T2.15", "osdev", "Interrupt Gate", [OSDEV("Hardware / Interrupt Descriptor Table")], [F("osdev")])
# T3 UEFI / edk2
L("T3.01", "uefi-wiki", "EFI_SYSTEM_TABLE", ["MyHelloWorld", "Shell Application"], [UEFIWIKI])
L("T3.02", "uefi-wiki", "UefiMain", ["MyHelloWorld", "Simple-Application"], [UEFIWIKI])
L("T3.07", "osdev", "GetMemoryMap", [OSDEV("Introduction / UEFI"), OSDEV("Other / Uefi.inc"), OSDEV("Hardware / Detecting Memory (x86)")], [F("osdev")])
L("T3.11", "", "EFI_BOOT_SERVICES", ["MdePkg/Include/Uefi/UefiSpec.h", "uefi-spec", "/uefi/"], [F("osdev")])
L("T3.13", "uefi", "EFI_BOOT_SERVICES", ["MdePkg/Include", "uefi-spec"], [F("osdev")])
L("T3.14", "", "EFI_LOADED_IMAGE_PROTOCOL", ["MdePkg/Include", "uefi-spec"], [F("osdev")])
# T4 coreboot
L("T4.02", "coreboot", "devicetree.cb", ["getting_started/devicetree.md"], [COREBOOT])
L("T4.03", "coreboot", "CONFIG_PAYLOAD_FILE", ["Documentation/"], [COREBOOT])
L("T4.05", "coreboot", "cbfstool", ["Documentation/"], [COREBOOT])
L("T4.10", "coreboot", "chip soc", ["getting_started/devicetree.md"], [COREBOOT])
# T5 U-Boot
L("T5.01", "uboot", "U_BOOT_CMD", ["develop/commands"], [UBOOT])
L("T5.05", "uboot", "OF_CONTROL", ["develop/devicetree/control"], [UBOOT])
L("T5.07", "uboot", "U_BOOT_DRIVER", ["driver-model"], [UBOOT])
L("T5.10", "uboot", "uclass_get_device", ["driver-model"], [UBOOT])
# T6 Xen
L("T6.02", "xen", "maxmem", ["man/xl.cfg.5"], [XEN])
L("T6.05", "xen", "hypercall", ["hypercall"], [XEN])
L("T6.07", "xen", "xl create", ["man/xl.1"], [XEN])
L("T6.04", "xen", "HYPERVISOR_event_channel_op", ["include/public", "hypercall"], [XEN])
L("T6.09", "xen", "XENMEM_populate_physmap", ["include/public/memory.h", "hypercall"], [XEN])
# T7 seL4
L("T7.01", "sel4-docs", "seL4_Call", [page("sel4-docs", "[The seL4 Kernel / Tutorial] IPC")], [F("sel4-docs")])
L("T7.02", "sel4-manual", "seL4_Call", [page("sel4-manual", "Message Passing (IPC)"), page("sel4-manual", "seL4 API Reference")], [F("sel4-manual")])
L("T7.03", "sel4-docs", "seL4_CNode_Mint", [page("sel4-docs", "[The seL4 Kernel / Tutorial] Capabilities"), page("sel4-docs", "[The seL4 Kernel / Tutorial] Fault handling")], [F("sel4-docs")])
L("T7.04", "sel4-docs", "seL4_Untyped_Retype", [page("sel4-docs", "[The seL4 Kernel / Tutorial] Untyped"), page("sel4-docs", "[The seL4 Kernel] API docs")], [F("sel4-docs")])
L("T7.05", "sel4-docs", "seL4_ReplyRecv", [page("sel4-docs", "[The seL4 Kernel / Tutorial] IPC")], [F("sel4-docs")])
L("T7.08", "sel4-docs", "dataport", [page("sel4-docs", "[CAmkES] Manual")], [F("sel4-docs")])
# T8 gem5
L("T8.02", "gem5", "m5.instantiate", [page("gem5", "Learning gem5 / Part 1 / Simple Config")], [F("gem5")])
L("T8.03", "gem5", "X86TimingSimpleCPU", [page("gem5", "Learning gem5 / Part 1 / Simple Config")], [F("gem5")])
L("T8.05", "gem5", "MemCtrl", [page("gem5", "Learning gem5 / Part 1 / Simple Config")], [F("gem5")])
L("T8.10", "gem5", "L1ICache", [page("gem5", "Learning gem5 / Part 1 / Cache Config")], [F("gem5")])
L("T8.11", "gem5", "O3CPU", [page("gem5", "Documentation / Cpu Models / O3Cpu")], [F("gem5")])
# T9 Bochs
L("T9.02", "bochs-docs", "magic_break", [page("bochs-docs", "[User] The configuration file bochsrc")], [F("bochs-docs")])
L("T9.03", "bochs-docs", "vbreak", [page("bochs-docs", "[User] The Bochs internal debugger")], [F("bochs-docs")])
L("T9.04", "bochs-docs", "info gdt", [page("bochs-docs", "[User] The Bochs internal debugger")], [F("bochs-docs")])
L("T9.05", "bochs-docs", "xp /", [page("bochs-docs", "[User] The Bochs internal debugger")], [F("bochs-docs")])
L("T9.07", "bochs-docs", "gdbstub", [page("bochs-docs", "[User] The configuration file bochsrc")], [F("bochs-docs")])
L("T9.09", "bochs", "vbreak", [page("bochs-docs", "[User] The Bochs internal debugger")], [F("bochs-docs")])
# T10 Styx
L("T10.02", "styx-docs", "ProcessorBuilder", [page("styx-docs", "About / Quickstart"), page("styx-docs", "User Documentation / Using a Processor"), page("styx-docs", "Supported Workflows / Debuggable Emulation")], [F("styx-docs")])
L("T10.03", "styx-docs", "add_hook", [page("styx-docs", "About / Quickstart")], [F("styx-docs")])
L("T10.05", "styx-docs", "styx-uconf", [page("styx-docs", "User Documentation / Unified Configuration (styx-uconf)")], [F("styx-docs")])
L("T10.06", "styx", "ProcessorBuilder", [page("styx-docs", "About / Quickstart"), page("styx-docs", "User Documentation / Using a Processor"), page("styx-docs", "Supported Workflows / Debuggable Emulation")], [F("styx-docs")])
# T11 herd7 / cat
L("T11.02", "herd7", "acyclic", [page("herd7", "herd7: simulating memory models")], [F("herd7")])
L("T11.03", "herd7", "-cat", [page("herd7", "herd7: simulating memory models")], [F("herd7")])
L("T11.04", "herdtools7", "let com", ["doc/"], [HERDTOOLS])
L("T11.08", "herdtools7", "MP+dmb.sy", [".litmus"], [HERDTOOLS])
L("T11.09", "herd7", "exists", [page("herd7", "litmus7: running litmus tests on hardware"), page("herd7", "herd7: simulating memory models")], [F("herd7")])
# T12 NetBSD
L("T12.01", "netbsd", "bus_space_map", ["man9/bus_space.9"], [NETBSD])
L("T12.02", "netbsd", "bus_dmamap_load", ["man9/bus_dma.9"], [NETBSD])
L("T12.03", "netbsd", "config_found", ["man9/autoconf.9"], [NETBSD])
L("T12.04", "netbsd", "CFATTACH_DECL_NEW", ["man9/driver.9", "man9/autoconf.9"], [NETBSD])
L("T12.08", "netbsd", "pci_intr_establish", ["man9/pci_intr.9"], [NETBSD])
# T13 Win32 / WDK
L("T13.03", "winsdk", "MEM_COMMIT", ["nf-memoryapi-virtualalloc.md"], [WINSDK])
L("T13.06", "windriver", "WdfDriverCreate", ["writing-a-very-small-kmdf--driver.md", "driverentry-for-kmdf-drivers.md"], [WINDRV])
L("T13.07", "windriver", "EvtDriverDeviceAdd", ["writing-a-very-small-kmdf--driver.md", "components-of-a-simple-kmdf-driver.md"], [WINDRV])
L("T13.11", "winsdk", "CreateFileW", ["nf-fileapi-createfilew.md"], [WINSDK])
L("T13.12", "windriver", "WDF_DRIVER_CONFIG", ["wdfdriver/ns-wdfdriver-_wdf_driver_config", "wdk-ddi-src"], [WINDRV])
# T14 SPDM
L("T14.01", "spdm", "GET_MEASUREMENTS", ["std/spdm/"], [SPDM])
L("T14.02", "", "KEY_EXCHANGE_RSP", ["std/spdm/"], [SPDM])
# std/spdm is split by section since 2026-11-30 (pdf_build.sh sections mode)
L("T14.05", SPDM, "KEY_EXCHANGE_RSP", ["10.17 KEY_EXCHANGE request and KEY_EXCHANGE_RSP response messages"], [SPDM])
# T15 Android bionic
L("T15.02", "android", "android_dlopen_ext", ["android/master/"], [ANDROID])
L("T15.03", "android", "fdsan", ["docs/fdsan.md", "docs/status.md"], [ANDROID])
L("T15.04", "android", "DT_RUNPATH", ["android-changes-for-ndk-developers.md"], [ANDROID])
# T16 hypervisor books
L("T16.01", "rayanfam", "VMXON", [page("rayanfam", "Hypervisor From Scratch – Part 2: Entering VMX Operation")], [F("rayanfam")])
L("T16.02", "rayanfam", "VMLAUNCH", [page("rayanfam", "Hypervisor From Scratch – Part 3: Setting up Our First Virtual Machine"), page("rayanfam", "Hypervisor From Scratch – Part 5: Setting up VMCS & Running Guest Code")], [F("rayanfam")])
L("T16.03", "rayanfam", "EPTP", [page("rayanfam", "Hypervisor From Scratch – Part 4: Address Translation Using Extended Page Table (EPT)")], [F("rayanfam")])
L("T16.04", "revers-hypervisor", "VMXON region", [page("revers-hypervisor", "7 Days to Virtualization / Day 2: Entering VMX Operation")], [F("revers-hypervisor")])
# T17 bootloaders
L("T17.01", "writing-a-bootloader-from-scratch-cmu-15-410", "0x7c00", ["009 8 Bootloader Memory Map"], [CMU])
L("T17.02", "writing-a-bootloader-from-scratch-cmu-15-410", "int 0x13", ["007 6 Bootloader: Details"], [CMU])
L("T17.03", "bootloader-articles", "0x7c00", [page("bootloader-articles", "Writing a Tiny x86 Bootloader (Joe Bergeron)")], [F("bootloader-articles")])
L("T17.04", "osdev", "A20", [OSDEV("Hardware / A20 Line")], [F("osdev")])

# negatives / odd input (results checked by the TestNegative class)
NEG_Q = {
    "N.none": ("osdev", "zzqxv_no_such_identifier_osdev"),
    "N.leak_gem5": ("gem5", "VMXON"),
    "N.leak_osdev": ("osdev", "bus_space_map"),
    "N.leak_all": ("", "VMXON"),
    "N.upper": ("osdev", "EXITBOOTSERVICES"),
    "N.meta": ("sel4-docs", "seL4_Call("),
    "N.meta2": ("osdev", "a.b*c[x]+?{2}"),
    "N.dash": ("herd7", "-through"),
    "N.quote": ("osdev", "\"Long Mode\""),
    "N.bslash": ("osdev", "C:\\boot\\"),
    "N.unicode": ("osdev", "Gerät – ü"),
    "N.long": ("osdev", "long mode " * 30),
    "N.space": ("osdev", "   "),
}
for _k, (_s, _q) in NEG_Q.items():
    L(_k, _s, _q, [], [F("osdev")])
L("N.badregex", "sel4-docs", "seL4_Call(", [], [F("sel4-docs")], regex=True)

# ── :DocsFile lookups: id, scope ("" = everything), typed text, expected row fragment, needs
FILES = [
    ("F.osdev_lm", "", "setting up long mode", ("Other / Setting Up Long Mode", "osdev"), [F("osdev")]),
    ("F.mb2", "", "multiboot2", ("Multiboot2", "[Multiboot]"), [F("osdev")]),
    ("F.xlcfg", "", "xl.cfg", "docs/man/xl.cfg.5", [XEN]),
    ("F.busspace", "", "bus_space", "man/man9/bus_space.9", [NETBSD]),
    ("F.simpleapp", "", "simple application", "Getting-Started-Writing-Simple-Application", [UEFIWIKI]),
    ("F.createfilew_lc", "", "createfilew", "nf-fileapi-createfilew.md", [WINSDK]),
    ("F.createfilew", "", "CreateFileW", "nf-fileapi-createfilew.md", [WINSDK]),
    ("F.virtualalloc", "", "VirtualAlloc", "nf-memoryapi-virtualalloc.md", [WINSDK]),
    ("F.wdfdrivercreate", "", "WdfDriverCreate", "wdfdrivercreate", [WINDRV]),
    ("F.spdm_msgs", "", "spdm messages", "10 SPDM messages", [SPDM]),
    ("F.hfs5", "", "hypervisor from scratch part 5", "Part 5", [F("rayanfam")]),
    ("F.none", "", "zzqxvnosuchpage", None, [F("osdev")]),
    ("F.scoped_leak", "osdev", "bus_space", None, [F("osdev")]),
]

# ── :DocsSymbol lookups: id, set ("" = all), typed, expected row fragment
SYMS = [  # expected: every fragment in one row (the set marker keeps angr's win32 stubs out)
    ("S.efi_bs", "", "EFI_BOOT_SERVICES", ("EFI_BOOT_SERVICES", "uefi")),
    ("S.sel4call", "", "seL4_Call", ("seL4_Call", "sel4")),
    ("S.virtualalloc", "", "VirtualAlloc", ("VirtualAlloc", "winsdk")),
    ("S.busspacemap", "", "bus_space_map", ("bus_space_map", "netbsd")),
    ("S.wdfdrivercreate", "", "WdfDriverCreate", ("WdfDriverCreate", "windriver")),
    # a name every library has (guard for the live :DocsSymbol: it answers at all)
    ("S.sanity", "", "printf", ("printf",)),
]

# ── :Docs <key> pickers: id, key, selections (fzf query whose FIRST match is chosen,
#    or "=text" for an exact row) for each level before the last, last-level query, expected row
PICKS = [
    ("P.mb2", "multiboot", [], "multiboot2", "Multiboot2"),
    ("P.osdev_lm", "osdev", [], "long mode", "Setting Up Long Mode"),
    ("P.osdev_idt", "osdev", [], "idt", "Interrupt Descriptor Table"),
    ("P.osdev_paging", "osdev", [], "paging", "X86 Paging"),
    # (2026-11-30: :Docs uefi opens "UEFI> ": the specifications, or edk2 per release)
    ("P.uefi_simple", "uefi", ["edk2", "", "browse"], "simple application", "Simple-Application"),
    ("P.uefi_hello", "uefi", ["edk2", "", "browse"], "hello", "MyHelloWorld"),
    ("P.xen_xlcfg", "xen", ["", "browse"], "xl.cfg", "xl.cfg.5"),
    ("P.xen_hcall", "xen", ["", "browse"], "hypercall", "hypercall-abi"),
    ("P.cb_tut", "coreboot", ["", "browse"], "tutorial", "tutorial/part1"),
    ("P.sel4_ipc", "sel4-docs", ["manual"], "ipc", "Message Passing"),
    ("P.gem5", "gem5", [], "simple config", "Simple Config"),
    ("P.bochs_dbg", "bochs", ["doc"], "debugger", "The Bochs internal debugger"),
    ("P.styx_qs", "styx", ["", "browse"], "quickstart", "Quickstart"),
    ("P.herd_x86tso", "herdtools7", [], "x86tso", "x86tso.cat"),
    ("P.nbsd_busspace", "nbsd9", [], "bus_space", "bus_space.9"),
    ("P.nbsd_config_found", "nbsd9", [], "config_found", "config_found"),
    ("P.android_tls", "android", [], "elf-tls", "elf-tls"),
    ("P.winsdk_lc", "winsdk", [], "virtualalloc", "nf-memoryapi-virtualalloc.md"),
    ("P.winsdk_cc", "winsdk", [], "VirtualAlloc", "virtualalloc"),
    # (2026-11-30: :Docs windriver opens "Windows Driver> ": DDI reference or the guides)
    ("P.wdk_small", "windriver", ["guides"], "very small kmdf", "writing-a-very-small-kmdf"),
    ("P.wdk_kmdf", "windriver", ["guides"], "kmdf", "writing-a-very-small-kmdf"),
    ("P.spdm_getver", "spdm", [], "GET_VERSION", "GET_VERSION"),
    ("P.books_hfs", "books", ["hypervisor"], "part 2", "Part 2"),
    ("P.books_os_rust", "books", ["os in rust"], "paging", "Introduction to Paging"),
    # (2026-11-30: the root has no "Books / ..." rows; Books is its first row
    # and opens the Books menu, where the book is found)
    ("P.root_hv", "ROOT", ["books"], "hypervisor", "Hypervisor"),
    ("P.root_bootloader", "ROOT", ["books"], "bootloader", "Bootloader"),
    ("P.root_netbsd", "ROOT", [], "netbsd", "NetBSD kernel internals"),
    ("P.root_uboot", "ROOT", [], "uboot", "U-Boot"),
    ("P.root_sel4", "ROOT", [], "sel4", "seL4"),
    ("P.root_spdm", "ROOT", [], "spdm", "SPDM"),
]

SCOPE_NAMES = ["bionic", "bochs", "bochs-docs", "styx", "styx-docs", "gem5", "xen", "uefi", "uefi-wiki", "edk2",
               "coreboot", "uboot", "u-boot", "sel4", "sel4-docs", "sel4-manual", "osdev", "multiboot",
               "herd7", "herdtools7", "nbsd9", "nbsd4", "netbsd", "android", "winsdk", "windriver", "spdm",
               "rayanfam", "revers-hypervisor", "bootloader-articles", "writing-an-os-in-rust", "linux-insides"]

LUA = r"""
local config = vim.fn.stdpath("config")
vim.opt.rtp:prepend(config)
vim.opt.rtp:append(vim.fn.stdpath("data") .. "/lazy/fzf-lua")
vim.notify = function() end
local fzf = require("fzf-lua")
local cap = {}
fzf.fzf_exec = function(e, o) cap[#cap + 1] = { entries = e, opts = o or {} } end
fzf.fzf_live = function(fn, o) cap[#cap + 1] = { live = fn, opts = o or {} } end
-- never clone a big tree or build a site from a test
local real_system = vim.system
vim.system = function(cmd, o, cb)
  local s = type(cmd) == "table" and table.concat(cmd, " ") or tostring(cmd)
  if s:match("docsbuild%.py['\"]? site") or s:match("clone") then
    if cb then vim.schedule(function() cb({ code = 1, stdout = "", stderr = "refused by test" }) end) end
    return { wait = function() return { code = 1, stdout = "", stderr = "" } end, kill = function() end, pid = 0 }
  end
  return real_system(cmd, o, cb)
end
pcall(function() require("config.src").open = function() end end)
local D = require("config.docs")
local inp = vim.json.decode(table.concat(vim.fn.readfile(arg[1]), "\n"))
local out = { lookups = {}, scopes = {}, files = {}, symbols = {}, picks = {}, speed = {} }
local function now() return vim.uv.hrtime() / 1e6 end
local function scope_of(s)
  if s:sub(1, 1) == "/" then return s elseif s ~= "" then return D._set_scope(s) end
end
local function path_of(l)
  local p = l:match("^([^%z]+)%z") or l:match("^(.-):%d+:%d+:")
  return p
end
for _, lk in ipairs(inp.lookups) do
  local scope = scope_of(lk.scope)
  local cmd = D._grep_cmd(lk.query, scope, { regex = lk.regex })
  local r = vim.system({ "sh", "-c", cmd }, { text = true, timeout = 120000 }):wait()
  local files, seen, n = {}, {}, 0
  for l in (r.stdout or ""):gmatch("[^\n]+") do
    local p = path_of(l)
    if p then
      n = n + 1
      if not seen[p] then seen[p] = true; files[#files + 1] = p end
    end
  end
  local res = { files = files, nlines = n, scope = scope or vim.NIL, code = r.code,
                raw = (r.stdout or ""):sub(1, 600) }
  if D._grep_pipeline then
    local pc = D._grep_pipeline(lk.query, scope, { regex = lk.regex })
    local t0 = now()
    local pr = vim.system({ "sh", "-c", pc }, { text = true, timeout = 120000 }):wait()
    res.ms = now() - t0
    local rows = {}
    for l in (pr.stdout or ""):gmatch("[^\n]+") do
      local f = vim.split(l, "\t", { plain = true })
      rows[#rows + 1] = { kind = f[2] or "", path = f[3] or "", lnum = tonumber(f[4] or "") or 0,
                          display = (f[1] or ""):gsub("\27%[[%d;]*m", ""):sub(1, 200) }
    end
    res.rows = rows
  end
  out.lookups[lk.id] = res
end
for _, s in ipairs(inp.scopes) do out.scopes[s] = D._set_scope(s) or vim.NIL end
local function filter(lines, q)
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local r = vim.system({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. " < " .. vim.fn.shellescape(tmp) }, { text = true }):wait()
  os.remove(tmp)
  return vim.split(r.stdout or "", "\n", { trimempty = true })
end
local fe_cache = {}
for _, f in ipairs(inp.files) do
  local key = f[2]
  if not fe_cache[key] then
    local ok, e = pcall(D._file_entries, scope_of(key))
    fe_cache[key] = ok and e or {}
  end
  local m = filter(fe_cache[key], f[3])
  out.files[f[1]] = { n = #fe_cache[key], top = vim.list_slice(m, 1, 40), total = #m }
end
local function entries_of(c)
  local e = c.entries
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local cwd = c.opts.cwd
    return vim.fn.systemlist({ "sh", "-c", (cwd and ("cd " .. vim.fn.shellescape(cwd) .. " && ") or "") .. e })
  end
  if type(e) == "function" then
    local t, done = {}, false
    e(function(x) if x == nil then done = true else t[#t + 1] = x end end, function() end)
    vim.wait(10000, function() return done end, 20)
    return t
  end
  return {}
end
local function popts(c)
  local fo, q = c.opts.fzf_opts or {}, ""
  for _, k in ipairs({ "--delimiter", "--with-nth", "--nth" }) do
    if fo[k] then q = q .. " " .. k .. "=" .. vim.fn.shellescape((tostring(fo[k]):gsub("\\t", "\t"))) end
  end
  return q
end
local function pfilter(c, lines, q)
  if q == "" then return lines end
  local tmp = vim.fn.tempname()
  vim.fn.writefile(lines, tmp)
  local r = vim.system({ "sh", "-c", "fzf --filter " .. vim.fn.shellescape(q) .. popts(c) .. " < " .. vim.fn.shellescape(tmp) }, { text = true }):wait()
  os.remove(tmp)
  return vim.split(r.stdout or "", "\n", { trimempty = true })
end
for _, s in ipairs(inp.symbols) do
  cap = {}
  pcall(D.symbols, s[2] ~= "" and s[2] or nil)
  if cap[1] and type(cap[1].live) == "string" then
    -- :DocsSymbol (all) is a live picker since 2026-11-30: the command runs
    -- per query (<query> = the typed text) and prints rows already ranked
    -- (--no-sort), after --header-lines header rows
    local c = cap[1]
    local cmd = c.live:gsub("<query>", function() return vim.fn.shellescape(s[3]) end)
    local lines = vim.fn.systemlist({ "sh", "-c", cmd })
    for _ = 1, tonumber((c.opts.fzf_opts or {})["--header-lines"] or 0) or 0 do table.remove(lines, 1) end
    for i, l in ipairs(lines) do lines[i] = (l:gsub("\27%[[%d;]*m", "")) end
    out.symbols[s[1]] = { n = #lines, top = vim.list_slice(lines, 1, 20), live = true }
  else
    local lines = cap[1] and entries_of(cap[1]) or {}
    local m = cap[1] and pfilter(cap[1], lines, s[3]) or {}
    out.symbols[s[1]] = { n = #lines, top = vim.list_slice(m, 1, 20) }
  end
end
for _, p in ipairs(inp.picks) do
  cap = {}
  local res = { levels = {} }
  local ok = pcall(vim.cmd, p[2] == "ROOT" and "Docs" or ("Docs " .. p[2]))
  local steps = vim.deepcopy(p[3]); steps[#steps + 1] = p[4]
  local n = 0
  for si, q in ipairs(steps) do
    vim.wait(30000, function() return #cap > n end, 20)
    if #cap <= n then res.error = "no picker at level " .. si; break end
    local c = cap[#cap]; n = #cap
    local E = entries_of(c)
    local M = q:sub(1, 1) == "=" and { q:sub(2) } or pfilter(c, E, q)
    res.levels[si] = { prompt = c.opts.prompt or "", n = #E, top = vim.list_slice(M, 1, 30), total = #M }
    if si < #steps then
      local act = c.opts.actions and c.opts.actions["default"]
      if type(act) == "table" then act = act.fn or act[1] end
      if not (act and M[1]) then res.error = "cannot select at level " .. si; break end
      pcall(act, { M[1] }, c.opts)
    end
  end
  out.picks[p[1]] = res
end
local fh = io.open(arg[2], "w"); fh:write(vim.json.encode(out)); fh:close()
"""

R = None


def setUpModule():
    global R
    for t in ("nvim", "rg", "fzf"):
        if not shutil.which(t):
            raise unittest.SkipTest(t + " needed")
    d = tempfile.mkdtemp(prefix="tasks-osdev-")
    lua, inp, outp = (os.path.join(d, n) for n in ("t.lua", "in.json", "out.json"))
    with open(lua, "w") as fh:
        fh.write(LUA)
    with open(inp, "w") as fh:
        json.dump({"lookups": LOOKUPS, "scopes": SCOPE_NAMES,
                   "files": [list(f[:4]) for f in FILES], "symbols": [list(s) for s in SYMS],
                   "picks": [list(p) for p in PICKS]}, fh)
    subprocess.run(["nvim", "--headless", "-l", lua, inp, outp], cwd=CONFIG,
                   capture_output=True, timeout=1500)
    with open(outp, "rb") as fh:
        R = json.loads(fh.read().decode("utf-8", "replace"))
    if os.environ.get("TASKS_OSDEV_DUMP"):
        shutil.copy(outp, os.environ["TASKS_OSDEV_DUMP"])
    shutil.rmtree(d, ignore_errors=True)


def _lk(i):
    return next(x for x in LOOKUPS if x["id"] == i)


def _need(tc, paths):
    for n in paths:
        if n is None or not os.path.exists(n):
            tc.skipTest("not downloaded: %s" % n)


class Base(unittest.TestCase):
    def found(self, i, top=None):
        lk = _lk(i)
        _need(self, lk["needs"])
        res = R["lookups"][i]
        files = res["files"]
        k = next((n for n, p in enumerate(files, 1) if any(e in p for e in lk["expect"])), None)
        self.assertIsNotNone(k, "%s %r (scope %r -> %r): expected %s not among %d pages; first: %s"
                             % (i, lk["query"], lk["scope"], res["scope"], lk["expect"], len(files), files[:5]))
        if top:
            rows = res.get("rows")
            if rows is None:
                self.fail("no ranked pipeline (_grep_pipeline) yet")
            pk = next((n for n, r in enumerate(rows, 1) if any(e in r["path"] for e in lk["expect"])), None)
            self.assertIsNotNone(pk, "%s: expected page missing from the ranked rows" % i)
            self.assertLessEqual(pk, top, "%s %r: ranked row %d, want top %d; ahead: %s"
                                 % (i, lk["query"], pk, top, [r["display"][:80] for r in rows[:pk - 1][:5]]))


OK = ["T1.01", "T1.02", "T1.05", "T1.09", "T2.06", "T2.07", "T2.08", "T2.10", "T2.11", "T2.15",
      "T3.01", "T3.02", "T3.07", "T4.02", "T4.03", "T4.05", "T4.10", "T5.01", "T5.05", "T5.07", "T5.10",
      "T6.02", "T6.05", "T6.07", "T7.01", "T7.02", "T7.03", "T7.04", "T7.05", "T7.08", "T8.02", "T8.03",
      "T8.05", "T8.10", "T8.11", "T9.02", "T9.03", "T9.04", "T9.05", "T9.07", "T10.02", "T10.03",
      "T10.05", "T11.02", "T11.03", "T11.04", "T11.08", "T11.09", "T12.01", "T12.02", "T12.03",
      "T12.04", "T12.08", "T13.03", "T13.06", "T13.07", "T13.11", "T14.05", "T15.02", "T15.03",
      "T15.04", "T16.01", "T16.02", "T16.03", "T16.04", "T17.01", "T17.03", "T17.04",
      # fixed on 2026-11-29 during this simulation (keep them fixed):
      "T2.13", "T17.02",          # lowercase multi-word query matches capitalised text
      "T9.09", "T10.06", "T14.01",
      "T14.02",
      "T3.13"]  # (2026-11-30) :DocsGrep uefi finds EFI_BOOT_SERVICES (MdePkg/Include, uefi-specs)  # :DocsGrep! now searches std/spdm  # :DocsGrep bochs / styx / spdm scope to bochs-docs / styx-docs / std/spdm

GAPS = {
    # (2026-11-30: T3.11 passes: uefi is a header-documented set, MdePkg headers are searched;
    # T3.13 passes too: :DocsGrep uefi covers edk2 + uefi-wiki + uefi-specs - moved to OK)

    "T6.04": "Xen public headers (xen/include/public, the hypercall reference) are not in the sparse docs clone",
    "T6.09": "XENMEM_* hypercall sub-ops: xen/include/public/memory.h not in the library",
    "T13.12": "WDK DDI reference (MicrosoftDocs/windows-driver-docs-ddi, wdk-ddi-src) not in the library",
}


def _mk_ok(i):
    return lambda self: self.found(i)


def _mk_gap(i, why):
    @unittest.expectedFailure
    def t(self):
        self.found(i)
    t.__doc__ = why
    return t


def _mk_rank(i, top):
    @unittest.expectedFailure
    def t(self):
        self.found(i, top)
    return t


class TestGrep(Base):
    """:DocsGrep lookups of the simulated tasks."""


for _i in OK:
    setattr(TestGrep, "test_ok_" + _i.replace(".", "_"), _mk_ok(_i))
for _i, _w in GAPS.items():
    setattr(TestGrep, "test_gap_" + _i.replace(".", "_"), _mk_gap(_i, _w))

# Found, but buried in the current order: the ranked picker should put them in the top N.
RANKS = {  # buried today (ranked row 2026-11-29 in brackets)
    "T16.01": 3,   # VMXON -> Part 2: Entering VMX Operation [4]
    "T13.06": 3,   # WdfDriverCreate -> the KMDF hello-world tutorial [10]
    "T13.07": 3,   # EvtDriverDeviceAdd -> tutorial / simple KMDF driver [13]
    "T13.03": 3,   # MEM_COMMIT -> VirtualAlloc [8]
    "T12.01": 1,   # bus_space_map -> bus_space.9 (.Nm line) [2, behind pci.9]
    "T12.03": 1,   # config_found -> autoconf.9 [4]
    "T6.02": 1,    # maxmem -> xl.cfg(5) =item [3, behind misc/xen_config.html]
    "T6.07": 1,    # xl create -> xl(1) [3]
    "T2.07": 3,    # lgdt -> GDT Tutorial / Global Descriptor Table [9]
    "T2.11": 3,    # startup_64 -> Booting: Transition to 64-bit mode [7]
    "T4.02": 3,    # devicetree.cb -> getting_started/devicetree.md [8]
    "T14.05": 3,   # KEY_EXCHANGE_RSP -> 10.17 KEY_EXCHANGE request and KEY_EXCHANGE_RSP response messages
    "T1.05": 3,    # multiboot2 -> Other / Multiboot or GRUB [5]
    "T8.02": 3,    # m5.instantiate -> Simple Config [5]
}
RANKS_OK = {"T17.04": 3, "T3.07": 3, "T4.05": 5, "T7.01": 3, "T7.03": 3, "T9.03": 1,
            "T2.13": 1, "T13.11": 1, "T16.03": 1, "T11.03": 1}


class TestScopes(unittest.TestCase):
    def test_ok_set_names_scope(self):
        for s in ("bochs-docs", "styx-docs", "gem5", "osdev", "herd7", "sel4-docs", "sel4-manual",
                  "rayanfam", "revers-hypervisor", "bootloader-articles", "writing-an-os-in-rust"):
            if os.path.isdir(F(s)):
                self.assertTrue(R["scopes"][s], s)

    def test_ok_downloaded_scopes(self):
        for s, d in (("xen", XEN), ("coreboot", COREBOOT), ("uboot", UBOOT), ("netbsd", NETBSD),
                     ("winsdk", WINSDK), ("windriver", WINDRV), ("android", ANDROID),
                     ("herdtools7", HERDTOOLS), ("uefi-wiki", UEFIWIKI)):
            if d and os.path.isdir(d):
                # (a name covering several directories gives the list; its own comes first)
                got = R["scopes"][s]
                got = got[0] if isinstance(got, list) else got
                self.assertTrue(got and got.startswith(os.path.dirname(d)), (s, R["scopes"][s]))

    def test_ok_root_keys_scope_to_their_set(self):
        """Fixed 2026-11-29: the :Docs keys bochs / styx / spdm scope to their sets
        (styx used to resolve to a dir holding only tags.txt)."""
        for s, want in (("bochs", F("bochs-docs")), ("styx", F("styx-docs")), ("spdm", SPDM)):
            if os.path.isdir(want):
                self.assertEqual(R["scopes"][s], want, s)

    def test_gap_root_keys_scope(self):
        """Every :Docs root key / natural name in this area should work as a :DocsGrep set
        name. These are rejected ("no doc set called ..."): sel4 (sel4-docs + sel4-manual),
        multiboot (the Multiboot render cache), nbsd9 / nbsd4 (netbsd man9 / man4),
        uefi (uefi-wiki + MdePkg headers), u-boot, edk2, bionic."""
        bad = [s for s in ("sel4", "multiboot", "nbsd9", "nbsd4", "uefi", "u-boot", "edk2", "bionic")
               if not R["scopes"][s]]
        self.assertFalse(bad, bad)


class TestFiles(unittest.TestCase):
    def pos(self, i):
        f = next(x for x in FILES if x[0] == i)
        _need(self, f[4])
        r = R["files"][i]
        want = (f[3],) if isinstance(f[3], str) else f[3]
        return next((n for n, row in enumerate(r["top"], 1) if want and all(w in row for w in want)), None), r

    def test_ok_file_lookups(self):
        for i in ("F.osdev_lm", "F.mb2", "F.xlcfg", "F.busspace", "F.simpleapp", "F.createfilew_lc", "F.hfs5"):
            with self.subTest(i):
                k, r = self.pos(i)
                self.assertIsNotNone(k, (i, r["top"][:5]))

    def test_ok_osdev_long_mode_first(self):
        k, r = self.pos("F.osdev_lm")
        self.assertEqual(k, 1, r["top"][:3])

    @unittest.expectedFailure
    def test_gap_camelcase_api_name_finds_lowercase_file(self):
        """Win32/WDK pages are listed by lowercased file name, so typing the API name as
        written (CreateFileW, VirtualAlloc) matches nothing under smart-case. List them by
        their front-matter title ("CreateFileW function (fileapi.h)") instead."""
        for i in ("F.createfilew", "F.virtualalloc"):
            k, r = self.pos(i)
            self.assertIsNotNone(k, (i, r["top"][:3]))

    @unittest.expectedFailure
    def test_gap_wdk_ddi_pages(self):
        k, r = self.pos("F.wdfdrivercreate")
        self.assertIsNotNone(k, r["top"][:3])

    def test_ok_spdm_listed(self):
        """std/spdm chapters are :DocsFile rows (fixed 2026-11-29)."""
        k, r = self.pos("F.spdm_msgs")
        self.assertIsNotNone(k, r["top"][:3])

    def test_neg_nonmatching_query_lists_nothing(self):
        _need(self, [F("osdev")])
        self.assertEqual(R["files"]["F.none"]["total"], 0, R["files"]["F.none"]["top"][:3])

    def test_neg_scoped_list_stays_in_scope(self):
        _need(self, [F("osdev")])
        r = R["files"]["F.scoped_leak"]
        self.assertFalse([x for x in r["top"] if "[osdev]" not in x], r["top"][:5])


class TestSymbols(unittest.TestCase):
    def test_ok_symbol_list_not_empty(self):
        """Guard: the gap tests below mean nothing if :DocsSymbol listed nothing at all."""
        r = R["symbols"]["S.efi_bs"]
        if r.get("live"):
            # the live picker lists only the rows of the typed name: it must answer one
            self.assertTrue(R["symbols"]["S.sanity"]["top"], R["symbols"]["S.sanity"])
        else:
            self.assertGreater(r["n"], 1000)

    def has(self, i):
        f = next(x for x in SYMS if x[0] == i)
        return any(all(w.lower() in row.lower() for w in f[3]) for row in R["symbols"][i]["top"])

    def test_gap_uefi_symbols(self):
        """EFI_BOOT_SERVICES etc. should be :DocsSymbol names (UEFI spec / MdePkg headers)."""
        self.assertTrue(self.has("S.efi_bs"))

    @unittest.expectedFailure
    def test_gap_sel4_api_symbols(self):
        """The seL4 manual's API reference chapter (seL4_Call, seL4_CNode_Mint ...) has no symbol index."""
        self.assertTrue(self.has("S.sel4call"))

    def test_gap_win32_symbols(self):
        """sdk-api front matter (UID: NF:memoryapi.VirtualAlloc) is an index waiting to be built."""
        self.assertTrue(self.has("S.virtualalloc"))

    def test_gap_netbsd_symbols(self):
        """NetBSD man9 .Nm / MLINKS names (bus_space_map, config_found) as symbols."""
        self.assertTrue(self.has("S.busspacemap"))

    def test_neg_unknown_name_no_rows(self):
        """A name no index has (EFI_BOOT_SERVICES today) shows no row claiming to be it."""
        top = R["symbols"]["S.efi_bs"]["top"]
        self.assertFalse([r for r in top if "EFI_BOOT_SERVICES" in r and "uefi" not in r.lower()], top[:3])


class TestPickers(unittest.TestCase):
    def pos(self, i):
        p = next(x for x in PICKS if x[0] == i)
        r = R["picks"][i]
        if r.get("error"):
            return None, r
        last = r["levels"][-1]
        return next((n for n, row in enumerate(last["top"], 1) if p[4] in row), None), r

    def check(self, i, top=None, need=None):
        if need:
            _need(self, need)
        k, r = self.pos(i)
        self.assertIsNotNone(k, (i, r.get("error"), r["levels"][-1]["top"][:5] if r.get("levels") else None))
        if top:
            self.assertLessEqual(k, top, (i, r["levels"][-1]["top"][:k]))

    def test_ok_pickers(self):
        for i, need in (("P.mb2", None), ("P.osdev_lm", [F("osdev")]), ("P.xen_hcall", [XEN]),
                        ("P.cb_tut", [COREBOOT]), ("P.sel4_ipc", [F("sel4-manual")]), ("P.gem5", [F("gem5")]),
                        ("P.bochs_dbg", [F("bochs-docs")]), ("P.styx_qs", [F("styx-docs")]),
                        ("P.herd_x86tso", [HERDTOOLS]), ("P.nbsd_busspace", [NETBSD]),
                        ("P.android_tls", [ANDROID]), ("P.winsdk_lc", [WINSDK]), ("P.wdk_small", [WINDRV]),
                        ("P.books_hfs", [F("rayanfam")]), ("P.books_os_rust", [F("writing-an-os-in-rust")]),
                        ("P.root_netbsd", None), ("P.root_uboot", None), ("P.root_sel4", None), ("P.root_spdm", None)):
            with self.subTest(i):
                self.check(i, need=need)

    def test_gap_xen_picker_lists_xl_cfg(self):
        """The Xen picker's exts drop *.pod.in, so xl.cfg(5), xl(1), xl.conf(5) are not listed."""
        self.check("P.xen_xlcfg", need=[XEN])

    def test_gap_uefi_wiki_lists_mediawiki(self):
        """The EDK II wiki picker lists md/rst/org/txt only; ~190 .mediawiki pages (Getting Started
        Writing Simple Application, MyHelloWorld ...) are missing."""
        self.check("P.uefi_simple", need=[UEFIWIKI])
        self.check("P.uefi_hello", need=[UEFIWIKI])

    def test_gap_netbsd_mlinks(self):
        """config_found is documented in autoconf.9 but only file names are listed (no MLINKS)."""
        self.check("P.nbsd_config_found", need=[NETBSD])

    def test_gap_winsdk_camelcase(self):
        self.check("P.winsdk_cc", need=[WINSDK])

    def test_gap_spdm_sections(self):
        """SPDM is split by chapter only (chapter 10 is 9966 lines); GET_VERSION etc. need section rows."""
        self.check("P.spdm_getver", need=[SPDM])

    def test_gap_root_reaches_books(self):
        """'hypervisor' / 'bootloader' at the root menu find nothing: the books are one level down."""
        self.check("P.root_hv")
        self.check("P.root_bootloader")

    @unittest.expectedFailure
    def test_rank_picker_exact_first(self):
        """Fuzzy junk above the intended page: osdev 'idt' (#5 behind PCI IDE Controller...),
        'paging' (#4), windriver 'kmdf' (#162 behind devtest/kmdf-* rules)."""
        self.check("P.osdev_idt", 1, [F("osdev")])
        self.check("P.osdev_paging", 1, [F("osdev")])
        self.check("P.bochs_dbg", 1, [F("bochs-docs")])
        self.check("P.wdk_kmdf", 20, [WINDRV])


class TestNegative(unittest.TestCase):
    def res(self, i):
        _need(self, _lk(i)["needs"])
        return R["lookups"][i]

    def test_neg_unknown_identifier_no_rows(self):
        r = self.res("N.none")
        self.assertEqual(r["files"], [], r["files"][:3])
        if r.get("rows") is not None:
            self.assertLessEqual(len(r["rows"]), 1, r["rows"][:3])
            for row in r["rows"]:
                self.assertIn(row["kind"], ("n", "x"), row)

    def _in_set(self, files, setname):
        shas = set()
        with open(F(setname + "/index.tsv"), encoding="utf-8") as fh:
            for ln in fh:
                f = ln.rstrip("\n").split("\t")
                if len(f) >= 2:
                    shas.add(sha(f[1]))
        return [p for p in files if os.path.basename(p)[:-4] not in shas]

    def test_neg_scope_does_not_leak(self):
        r = self.res("N.leak_gem5")
        self.assertFalse(self._in_set(r["files"], "gem5"), r["files"][:3])
        if r.get("rows"):
            self.assertFalse(self._in_set([x["path"] for x in r["rows"] if x["kind"] == "w"], "gem5"))

    def test_neg_scope_does_not_leak_osdev(self):
        r = self.res("N.leak_osdev")
        leaked = [p for p in r["files"] if "/netbsd/" in p]
        self.assertFalse(leaked, leaked[:3])
        if r.get("rows"):
            self.assertFalse([x for x in r["rows"] if "/netbsd/" in x["path"]])

    def test_neg_unscoped_finds_what_scope_hid(self):
        _need(self, [F("rayanfam")])
        r = R["lookups"]["N.leak_all"]
        self.assertTrue(any(page("rayanfam", "Hypervisor From Scratch – Part 2: Entering VMX Operation") in p
                            for p in r["files"]), r["files"][:5])

    def test_neg_whitespace_query_shows_nothing(self):
        r = self.res("N.space")
        if r.get("rows") is None:
            self.skipTest("no ranked pipeline yet")
        self.assertLessEqual(len(r["rows"]), 1, r["rows"][:3])

    def test_neg_uppercase_is_case_sensitive(self):
        self.assertEqual(self.res("N.upper")["files"], [])

    def test_neg_odd_literal_input_is_safe(self):
        for i in ("N.meta", "N.meta2", "N.dash", "N.quote", "N.bslash", "N.unicode", "N.long", "N.space"):
            with self.subTest(i):
                r = self.res(i)
                self.assertNotEqual(r["code"], 2, (i, r["raw"][:300]))
                self.assertNotIn("regex parse error", r["raw"], i)
                self.assertNotIn("error:", r["raw"][:200].lower(), i)

    def test_neg_literal_metachar_finds_the_text(self):
        r = self.res("N.meta")  # seL4_Call( occurs in the IPC tutorial code
        self.assertTrue(r["files"], r["raw"][:200])

    def test_neg_dash_query_is_a_pattern(self):
        r = self.res("N.dash")  # herd7 -through option
        self.assertTrue(r["files"], r["raw"][:200])

    def test_neg_invalid_regex_shows_rg_error(self):
        r = self.res("N.badregex")
        self.assertIn("regex parse error", r["raw"], r["raw"][:300])
        if r.get("rows") is not None:
            self.assertTrue(r["rows"] and r["rows"][0]["kind"] == "x", r["rows"][:2])

    def test_ok_ranked_rows_open_on_matching_line(self):
        """The line a ranked row opens at contains the query (open and preview use it)."""
        checked = 0
        for i in ("T6.02", "T9.03", "T12.02", "T8.05", "T16.04"):
            lk = _lk(i)
            if any(not os.path.exists(n) for n in lk["needs"]):
                continue
            rows = R["lookups"][i].get("rows")
            if rows is None:
                self.skipTest("no ranked pipeline yet")
            for row in rows[:3]:
                if row["kind"] in ("f", "w") and row["lnum"] > 0 and os.path.exists(row["path"]):
                    with open(row["path"], encoding="utf-8", errors="replace") as fh:
                        lines = fh.read().split("\n")
                    near = "\n".join(lines[max(0, row["lnum"] - 1):row["lnum"] + 1]).lower()
                    self.assertIn(lk["query"].lower().split()[0], near, (i, row))
                    checked += 1
        if not checked:
            self.skipTest("nothing downloaded")


class TestSpeed(unittest.TestCase):
    """Ranked pipeline wall time, run headless (no picker overhead). Live-picker
    first-row latencies are recorded in the report."""

    def ms(self, i):
        _need(self, _lk(i)["needs"])
        r = R["lookups"][i]
        if r.get("ms") is None:
            self.skipTest("no ranked pipeline yet")
        return r["ms"]

    def test_speed_scoped_set(self):
        worst = max(self.ms(i) for i in ("T9.03", "T7.01", "T8.02", "T16.01"))
        self.assertLessEqual(worst, 300, "scoped frozen-set search took %d ms" % worst)

    def test_speed_scoped_clone(self):
        worst = max(self.ms(i) for i in ("T6.02", "T12.02", "T4.02"))
        self.assertLessEqual(worst, 300, "scoped clone search took %d ms" % worst)

    def test_speed_whole_library(self):
        worst = max(self.ms(i) for i in ("T1.01", "T1.02", "N.leak_all"))
        self.assertLessEqual(worst, 1000, "whole-library search took %d ms" % worst)


if __name__ == "__main__":
    unittest.main()
