"""Windows entries as lookups in :Docs (task simulation, round 2, 2026-11-30).

A Windows developer builds three things with only :Docs (artefacts and the
live tmux record: scratchpad/reports/tasksim_systems.md):
  WIN32   a Win32 program: processes (CreateProcessW, CREATE_SUSPENDED), threads,
          virtual memory (VirtualAlloc/VirtualProtect), files (CreateFileW,
          ReadFile/WriteFile), registry (RegCreateKeyExW, REG_DWORD)
  KMDF    a KMDF driver skeleton (DriverEntry -> WdfDriverCreate, EvtDeviceAdd ->
          WdfDeviceCreate + device interface + default queue, IOCTL handling)
          from the DDI reference (wdkddi) and the WDK guides (windriver)
  PE      a PE/COFF parser (IMAGE_* structures; the PE format spec, winnt.h pages)
No Windows headers exist on this machine (no mingw-w64, no MSVC/WDK): the code
was checked against the documented parameter lists instead (arity check), and the
PE parser was built and run on real PE32+ images.

Same harness and conventions as the round-2 section of test_tasks_systools.py:
  (id, picker, set, query, expected row fragments, rank bound, landing-line regex, gap)
  picker g = :DocsGrep <set>, s = :DocsSymbol <set>, f = :DocsFile <set>; a
  fragment matches the row text or the page path; gap != None = expectedFailure
  with the owner and where the information really lives.
Run:  python3 -m unittest Resources/tools/tests/test_tasks_windows.py -v
      DOCS_TMUX_TESTS=1 adds the live tmux picker checks.
"""
import os
import re
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_tasks_systools as st  # noqa: E402  (the shared round-2 harness; its TestCases stay in its module)


# (id, picker, set, query, expected row fragments (row text or page path), rank bound, landing-line regex, gap)
WIN32 = [
    ("WS02", "g", "winsdk", "CREATE_SUSPENDED", ["nf-processthreadsapi-createprocess", "process-creation-flags"], 5, r"CREATE_SUSPENDED", None),
    ("WS03", "g", "winsdk", "VirtualAlloc", ["nf-memoryapi-virtualalloc.md"], 3, r"VirtualAlloc", None),
    ("WS04", "g", "winsdk", "MEM_COMMIT", ["nf-memoryapi-virtualalloc"], 5, r"MEM_COMMIT", None),
    ("WS05", "g", "winsdk", "PAGE_EXECUTE_READ", ["memory-protection", "nf-memoryapi-virtualprotect", "nf-memoryapi-virtualalloc"], 5, r"PAGE_EXECUTE_READ", None),
    ("WS06", "f", "winsdk", "createthread", ["nf-processthreadsapi-createthread.md"], 3, None, None),
    ("WS07", "g", "winsdk", "WaitForSingleObject", ["nf-synchapi-waitforsingleobject.md"], 3, r"WaitForSingleObject", None),
    ("WS08", "g", "winsdk", "RegCreateKeyExW", ["nf-winreg-regcreatekeyexw.md"], 3, r"RegCreateKeyExW", None),
    ("WS10", "g", "winsdk", "OPEN_EXISTING", ["nf-fileapi-createfile"], 5, r"OPEN_EXISTING", None),
    ("WS11", "g", "winsdk", "FILE_FLAG_OVERLAPPED", ["nf-fileapi-createfile"], 5, r"FILE_FLAG_OVERLAPPED", None),
    ("WS12", "s", "winsdk", "CreateProcessW", ["CreateProcessW"], 1, None,
     ("build", "no symbols.tsv for winsdk (65,914 sdk-api pages): :DocsSymbol winsdk lists nothing; the "
               "name is in each page's front matter (api_name:/title:) - index nf-/ns-/ne-/nc- pages")),
    ("WS13", "g", "winsdk", "STARTUPINFOW", ["ns-processthreadsapi-startupinfow.md"], 3, r"STARTUPINFOW", None),
    ("WS15", "g", "winsdk", "VirtualProtect", ["nf-memoryapi-virtualprotect.md"], 3, r"VirtualProtect", None),
    ("WS16", "g", "winsdk", "REG_DWORD", ["registry-value-types", "nf-winreg-regsetvalueex"], 5, r"REG_DWORD", None),
    ("WS17", "f", "winsdk", "readfile", ["nf-fileapi-readfile.md"], 3, None, None),
    ("WS19", "g", "winsdk", "GetSystemInfo", ["nf-sysinfoapi-getsysteminfo.md"], 3, r"GetSystemInfo", None),
    ("WS20", "f", "winsdk", "closehandle", ["nf-handleapi-closehandle.md"], 3, None, None),
]
KMDF = [
    ("WK01", "s", "wdkddi", "WdfDriverCreate", ["WdfDriverCreate"], 1, None, None),
    ("WK02", "s", "wdkddi", "WDF_DRIVER_CONFIG_INIT", ["WDF_DRIVER_CONFIG_INIT"], 1, None, None),
    ("WK03", "s", "wdkddi", "EVT_WDF_DRIVER_DEVICE_ADD", ["EVT_WDF_DRIVER_DEVICE_ADD"], 1, None, None),
    ("WK04", "g", "wdkddi", "WdfDeviceCreate", ["nf-wdfdevice-wdfdevicecreate.md"], 3, r"WdfDeviceCreate", None),
    ("WK05", "s", "wdkddi", "WdfIoQueueCreate", ["WdfIoQueueCreate"], 1, None, None),
    ("WK06", "s", "wdkddi", "WDF_IO_QUEUE_CONFIG_INIT_DEFAULT_QUEUE", ["WDF_IO_QUEUE_CONFIG_INIT_DEFAULT_QUEUE"], 1, None, None),
    ("WK07", "s", "wdkddi", "EVT_WDF_IO_QUEUE_IO_DEVICE_CONTROL", ["EVT_WDF_IO_QUEUE_IO_DEVICE_CONTROL"], 1, None, None),
    ("WK08", "s", "wdkddi", "WdfRequestCompleteWithInformation", ["WdfRequestCompleteWithInformation"], 1, None, None),
    ("WK09", "g", "windriver", "WdfDriverCreate", ["writing-a-very-small-kmdf", "kmdf-driver-based-on-a-template"], 5, r"WdfDriverCreate", None),
    ("WK10", "s", "wdkddi", "WdfDeviceCreateDeviceInterface", ["WdfDeviceCreateDeviceInterface"], 1, None, None),
    ("WK11", "s", "wdkddi", "CTL_CODE", ["CTL_CODE"], 1, None, None),
    ("WK12", "s", "wdkddi", "WdfRequestRetrieveInputBuffer", ["WdfRequestRetrieveInputBuffer"], 1, None, None),
    ("WK13", "s", "wdkddi", "DbgPrintEx", ["DbgPrintEx"], 1, None, None),
    ("WK14", "s", "wdkddi", "WDF_DECLARE_CONTEXT_TYPE_WITH_NAME", ["WDF_DECLARE_CONTEXT_TYPE_WITH_NAME"], 1, None, None),
    ("WK16", "g", "windriver", "EvtDeviceAdd", ["kmdf", "wdf", "KMDF"], 5, r"EvtDeviceAdd", None),
    ("WK17", "s", "wdkddi", "WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE", ["WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE"], 1, None, None),
    ("WK20", "s", "wdkddi", "DRIVER_INITIALIZE", ["DRIVER_INITIALIZE"], 1, None, None),
]
PE = [
    ("WP02", "g", "pe", "IMAGE_FILE_MACHINE_AMD64", ["pe-format.md"], 1, r"AMD64", None),
    ("WP03", "g", "pe", "IMAGE_SCN_MEM_EXECUTE", ["pe-format.md"], 1, r"MEM.{0,2}EXECUTE", None),
    ("WP04", "g", "pe", "Optional Header Data Directories", ["pe-format.md"], 1, r"Data Directories", None),
    ("WP05", "g", "pe", "IMAGE_REL_BASED_DIR64", ["pe-format.md"], 1, r"DIR64", None),
    ("WP06", "g", "pe", "Import Directory Table", ["pe-format.md"], 1, r"Import Directory Table", None),
    ("WP07", "g", "pe", "Export Address Table", ["pe-format.md"], 1, r"Export Address Table", None),
    ("WP08", "g", "winsdk", "IMAGE_NT_HEADERS64", ["ns-winnt-image_nt_headers64.md"], 3, r"IMAGE_NT_HEADERS64", None),
    ("WP09", "g", "winsdk", "IMAGE_SECTION_HEADER", ["ns-winnt-image_section_header.md"], 3, r"IMAGE_SECTION_HEADER", None),
    ("WP10", "g", "pe", "PE32+", ["pe-format.md"], 1, r"PE32\+", None),
    ("WP11", "g", "pe", "0x3c", ["pe-format.md"], 1, r"0x3c", None),
    ("WP13", "g", "winsdk", "IMAGE_DATA_DIRECTORY", ["ns-winnt-image_data_directory.md"], 3, r"IMAGE_DATA_DIRECTORY", None),
    ("WP14", "f", "pe", "pe-format", ["pe-format"], 1, None, None),
    ("WP15", "g", "winsdk", "IMAGE_FILE_HEADER", ["ns-winnt-image_file_header.md"], 3, r"IMAGE_FILE_HEADER", None),
]
CODEQL = []
# CodeQL: `:Docs codeql` lists 22 versions (v1.18.0 .. v1.27.0), none on disk; :DocsGrep codeql
# and :DocsFile codeql are "no doc set" until a version is opened (first open clones github/codeql
# sparse /docs). The project's lookups are in the report; asserted here: the state stays true.

R2_WIN = WIN32 + KMDF + PE
_DATA = None


def data():
    global _DATA
    if _DATA is None:
        _DATA = st.R2Data(R2_WIN)
    return _DATA


class Lookups(unittest.TestCase):
    """Every Windows lookup through the picker's own code path."""


_need = st.r2_need_factory(st.r2_have)
for _row in R2_WIN:
    _lid, _k, _s, _q, _e, _n, _ln, _gap = _row
    setattr(Lookups, "test_%s_%s" % (_lid, re.sub(r"\W+", "_", _q)[:40]),
            st.r2_make(_lid, _k, _s, _q, _e, _n, _ln, _gap, data, _need))


R2_WIN_MENU = [
    (['vim.cmd("Docs winsdk")'], "Win32 API> ", "createprocessw", "content/processthreadsapi/nf-processthreadsapi-createprocessw.md", 1, None),
    (['vim.cmd("Docs winsdk")'], "Win32 API> ", "virtualalloc", "content/memoryapi/nf-memoryapi-virtualalloc.md", 1, None),
    (['vim.cmd("Docs pe")'], "PE format> ", "pe-format", "pe-format.md", 1, None),
    (['vim.cmd("Docs windriver")', "DDI reference"], "WDK DDI> ", "wdfdrivercreate", "wdfdriver/nf-wdfdriver-wdfdrivercreate.md", 1, None),
    (['vim.cmd("Docs windriver")', "Guides"], "Windows Driver> ", "writing-a-very-small-kmdf", "gettingstarted/writing-a-very-small-kmdf--driver.md", 1, None),
    (['vim.cmd("Docs codeql")'], "CodeQL version> ", "1.27", "v1.27.0", 1, None),
]
_MENUS = None


def menus():
    global _MENUS
    if _MENUS is None:
        routes = []
        for m in R2_WIN_MENU:
            if m[0] not in routes:
                routes.append(m[0])
        out = st.nvim_lua(st.PICK_LUA.replace("ROUTES", st.json.dumps(st.json.dumps(routes))), timeout=1800)
        _MENUS = st.json.loads(out[out.index("{"):]) if "{" in out else {}
    return _MENUS


def _menu_test(route, prompt, typed, want, n, gap):
    def t(self):
        if not st.FZF:
            self.skipTest("fzf not installed")
        pk = menus().get(prompt)
        self.assertIsNotNone(pk, "picker %r not reached by %s; reached: %s" % (prompt, route, sorted(menus())[:12]))
        got = st.r2_fzf(pk["rows"], typed, pk.get("opts") or {})
        r = next((k for k, row in enumerate(got, 1) if row.startswith(want)), 0)
        self.assertTrue(0 < r <= n, "%s%s: %r is row %d of %d (want <= %d)%s; first: %s"
                        % (prompt, typed, want, r, len(got), n, (" - %s: %s" % gap) if gap else "", got[:4]))
    return st.expectedFailure_if(gap)(t)


class Menus(unittest.TestCase):
    """The Windows menus: a flat file list per set; typing the API name finds its page."""


for _i, _m in enumerate(R2_WIN_MENU):
    setattr(Menus, "test_%02d_%s" % (_i, re.sub(r"\W+", "_", _m[1] + _m[2])[:50]), _menu_test(*_m))


DOCS = os.path.expanduser("~/.local/share/nvim/docs")
SDK = os.path.join(DOCS, "winsdk", "master", "sdk-api-src", "content")
DDI = os.path.join(DOCS, "wdkddi", "master", "wdk-ddi-src", "content")


class Content(unittest.TestCase):
    """What the pages carry for a developer who cannot see the headers."""

    def setUp(self):
        if not os.path.isdir(SDK):
            self.skipTest("winsdk not on disk")

    @unittest.expectedFailure
    def test_function_pages_show_the_c_prototype(self):
        """content: sdk-api / wdk-ddi pages list '### -param lpApplicationName [in, optional]'
        with no type and no syntax block: learn.microsoft.com generates the 'Syntax'
        section (the C prototype) at publish time from win32metadata/the headers.
        Without it a developer cannot see BOOL CreateProcessW(LPCWSTR, LPWSTR, ...)."""
        for f in (os.path.join(SDK, "processthreadsapi", "nf-processthreadsapi-createprocessw.md"),
                  os.path.join(DDI, "wdfdriver", "nf-wdfdriver-wdfdrivercreate.md")):
            text = open(f, errors="replace").read()
            self.assertRegex(text, r"(?s)```(cpp|c|C\+\+)\s*\n\s*\w[\w\s\*]*\b(CreateProcessW|WdfDriverCreate)\s*\(",
                             "%s has no C prototype" % os.path.basename(f))

    def test_pe_spec_names_are_markdown_escaped_in_the_source(self):
        """pe-format.md writes IMAGE\\_FILE\\_MACHINE\\_AMD64: the viewer and
        :DocsGrep must search/show the unescaped name (see Lookups WP02/WP03/WP05)."""
        f = os.path.join(DOCS, "pe", "master", "desktop-src", "Debug", "pe-format.md")
        if not os.path.exists(f):
            self.skipTest("pe not on disk")
        self.assertIn("IMAGE\\_FILE\\_MACHINE\\_AMD64", open(f, errors="replace").read())

    def test_not_upstream_pe_structs(self):
        """IMAGE_IMPORT_DESCRIPTOR, IMAGE_EXPORT_DIRECTORY and IMAGE_BASE_RELOCATION have
        no sdk-api page and the PE spec never names them (it describes the same layouts as
        'Import Directory Table', 'Export Directory Table', 'Base Relocation Block'): they
        live only in winnt.h. Asserted absent so the note stays true."""
        import subprocess
        for name in ("IMAGE_IMPORT_DESCRIPTOR", "IMAGE_EXPORT_DIRECTORY", "IMAGE_BASE_RELOCATION"):
            with self.subTest(name=name):
                p = subprocess.run(["rg", "-l", "-F", name, SDK, os.path.join(DOCS, "pe")], capture_output=True, text=True)
                self.assertEqual("", p.stdout.strip(), "%s is documented now: add a lookup" % name)


class Live(unittest.TestCase):
    """The real Windows pickers in tmux (DOCS_TMUX_TESTS=1): rows, Enter lands on
    the line, ctrl-g resumes the picker with its query. Latency recorded only."""

    CASES = [
        ("DocsGrep winsdk", "VirtualAlloc", r"nf-memoryapi-virtualalloc|VirtualAlloc function", r"VirtualAlloc"),
        ("DocsSymbol wdkddi", "WdfDriverCreate", r"^WdfDriverCreate\b", r"WdfDriverCreate"),
        ("DocsFile winsdk", "createthread", r"nf-processthreadsapi-createthread", None),
        ("DocsGrep pe", "Import Directory Table", r"pe-format", r"Import Directory Table"),
    ]

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("DOCS_TMUX_TESTS") or not shutil.which("tmux"):
            raise unittest.SkipTest("DOCS_TMUX_TESTS=1 runs the live pickers")
        import test_navigation as nav
        cls.tmp = tempfile.mkdtemp(prefix="r2w", dir="/tmp")
        cls.p = nav.Pane("r2win", cls.tmp)
        cls.lat = []
        cls.p.wait(lambda: cls.p.state(), 90, 0.5)

    @classmethod
    def tearDownClass(cls):
        cls.p.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    test_cases = st.R2Live.test_cases


if __name__ == "__main__":
    unittest.main()
