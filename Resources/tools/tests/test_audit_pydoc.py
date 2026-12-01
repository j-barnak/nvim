"""Independent audit of the pydoc package browser (:DocsPython / root key pydoc).

Ground truth was taken from the packages themselves (importlib.metadata file
lists, inspect.signature, __doc__), not from pydoc_browse.py; see
scratchpad audits/pydoc.md. Fixtures in fixtures/audit_pydoc/:
  inventory.json   modules per distribution (pwntools, lief, capstone, unicorn, angr)
  members.json     public classes/functions (+ methods) per module, from inspect
  code_blocks.json every doctest block and :: literal block of 8 modules' docstrings

The pages are rendered through the browser's own backend
(Resources/tools/pydoc_browse.py render) for the interpreter whose index lists
the distribution; a test skips when no indexed interpreter has the package.
Tests named test_d<N>_ encode defects found in round 3 and fail until fixed.
"""
import glob
import json
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
FX = os.path.join(HERE, "fixtures", "audit_pydoc")
BROWSE = os.path.join(TOOLS, "pydoc_browse.py")
IDX_DIR = os.path.expanduser("~/.cache/nvim/docs-pydoc")


def _load(name):
    with open(os.path.join(FX, name), encoding="utf-8") as fh:
        return json.load(fh)


def _indexes():
    out = []
    for f in sorted(glob.glob(os.path.join(IDX_DIR, "index-*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        py = d.get("python")
        py = py.get("exe") if isinstance(py, dict) else py
        if py and os.path.exists(py):
            out.append((f, py, d))
    return out


def _index_with(dist=None):
    """(index file, python, index) of an interpreter that has `dist` (None: stdlib)."""
    for f, py, d in _indexes():
        if dist is None:
            if d.get("stdlib"):
                return f, py, d
            continue
        for x in d.get("dists", []):
            if x.get("name", "").lower() == dist:
                return f, py, d
    return None


_PAGES = {}
_OUT = tempfile.mkdtemp(prefix="audit-pydoc-")


def page(mod, dist=None):
    key = (mod, dist)
    if key in _PAGES:
        return _PAGES[key]
    hit = _index_with(dist)
    if not hit:
        raise unittest.SkipTest("no indexed interpreter has %s" % (dist or "a stdlib"))
    f, py, _ = hit
    r = subprocess.run(["python3", "-I", BROWSE, "render", "--python", py, "--index", f,
                        "--outdir", _OUT, "--stdout", mod],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not r.stdout.strip():
        raise AssertionError("render %s failed: %s" % (mod, r.stderr[-400:]))
    _PAGES[key] = r.stdout
    return r.stdout


def fences(text):
    out, cur = [], None
    for line in text.split("\n"):
        if line.startswith("```"):
            if cur is None:
                cur = []
            else:
                out.append("\n".join(cur))
                cur = None
            continue
        if cur is not None:
            cur.append(line)
    return out


def headings(text):
    out, inf = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            inf = not inf
            continue
        if not inf:
            m = re.match(r"^(#{1,6}) (.*)$", line)
            if m:
                out.append((len(m.group(1)), m.group(2)))
    return out


def member_section(text, name):
    """The section of the heading that DEFINES `name` (`class x.Name(`, `x.name(`, `name =`)."""
    pat = re.compile(r"^#{1,6} `(?:class |exception |async |property |static |classmethod )*"
                     r"(?:[\w.]*\.)?%s(?:[(` =\[]|$)" % re.escape(name))
    for line in text.split("\n"):
        if pat.match(line):
            return section(text, line.split(" ", 1)[1])
    return ""


def section(text, needle):
    """Text from the first heading containing `needle` to the next heading of <= level."""
    lines = text.split("\n")
    inf, start, lvl = False, None, 0
    for i, line in enumerate(lines):
        if line.startswith("```"):
            inf = not inf
            continue
        if inf:
            continue
        m = re.match(r"^(#{1,6}) (.*)$", line)
        if not m:
            continue
        if start is None and needle in m.group(2):
            start, lvl = i, len(m.group(1))
        elif start is not None and len(m.group(1)) <= lvl:
            return "\n".join(lines[start:i])
    return "\n".join(lines[start:]) if start is not None else ""


DISTS = {"pwntools": "pwntools", "lief": "lief", "capstone": "capstone", "unicorn": "unicorn", "angr": "angr"}


class Inventory(unittest.TestCase):
    def test_modules_per_distribution(self):
        want = _load("inventory.json")
        for dist, mods in want.items():
            with self.subTest(dist=dist):
                hit = _index_with(dist)
                if not hit:
                    self.skipTest("no interpreter with %s" % dist)
                x = [d for d in hit[2]["dists"] if d["name"].lower() == dist][0]
                have = {m[0] for m in x["modules"]}
                self.assertEqual(sorted(set(mods) - have), [], "modules missing from the picker")
                self.assertEqual(sorted(have - set(mods) - {m for m in have if m.endswith("__main__")}), [],
                                 "modules listed that the distribution does not ship")

    def test_public_stdlib_modules_listed(self):
        hit = _index_with(None)
        if not hit:
            self.skipTest("no stdlib index")
        have = {m[0] for m in hit[2]["stdlib"]}
        for m in ("asyncio", "asyncio.tasks", "typing", "subprocess", "struct", "ctypes", "pathlib",
                  "dataclasses", "os", "re", "socket", "concurrent.futures", "xml.etree.ElementTree"):
            self.assertIn(m, have)


class Members(unittest.TestCase):
    """Every public class/function (and method) has a heading holding its name."""

    def test_every_member_has_a_heading(self):
        want = _load("members.json")
        for mod, spec in want.items():
            dist = None
            for d in DISTS:
                if mod.split(".")[0] in ("pwnlib", "pwn") and d == "pwntools" or mod.split(".")[0] == d:
                    dist = d
            with self.subTest(module=mod):
                try:
                    text = page(mod, dist)
                except unittest.SkipTest:
                    continue
                heads = " \n".join(h for _, h in headings(text))
                for name, kind, subs in spec["members"]:
                    self.assertRegex(heads, r"`[^`\n]*\b%s\b" % re.escape(name), "%s.%s has no heading" % (mod, name))
                    sec = member_section(text, name)
                    for s in subs:
                        self.assertRegex(sec, r"(?m)^#{2,6} `[^`\n]*\b%s\b" % re.escape(s),
                                         "%s.%s.%s has no heading" % (mod, name, s))

    def test_struct_signatures_exact(self):
        text = page("struct")
        for sig in ("struct.pack(format, v1, v2, ...)", "struct.unpack_from(format, /, buffer, offset=0)",
                    "struct.calcsize(format, /)", "struct.iter_unpack(format, buffer, /)"):
            self.assertIn(sig, text.replace("`", ""))


class CodeBlocks(unittest.TestCase):
    """Doctest and literal blocks appear byte-exact inside fences."""

    def _check(self, want_bad):
        blocks = _load("code_blocks.json")
        known_bad = {("typing", "final"), ("unicorn.unicorn_py3.unicorn", "ucsubclass"),
                     ("pwnlib.rop.rop", "ROP.ret2csu")}
        for b in blocks:
            bad = (b["module"], b["member"]) in known_bad
            if bad != want_bad:
                continue
            dist = "pwntools" if b["module"].startswith("pwnlib") else (
                "unicorn" if b["module"].startswith("unicorn") else None)
            with self.subTest(module=b["module"], member=b["member"]):
                try:
                    text = page(b["module"], dist)
                except unittest.SkipTest:
                    continue
                self.assertIn(b["block"], "\n\x00\n".join(fences(text)))

    def test_code_blocks_byte_exact(self):
        self._check(want_bad=False)

    def test_d6_code_blocks_garbled(self):
        """D6: typing.final's literal block gets a '.. rubric::' line; ucsubclass's
        doctest is flattened into prose with '...' turned into '…'; ret2csu's
        doctest is indented inside a plain fence."""
        self._check(want_bad=True)


class Defects(unittest.TestCase):
    def test_d1_imported_constants_shown(self):
        """D1: `from x_const import *` names (UC_ARCH_X86, X86_REG_EAX, pwn.PIPE) are absent from the page."""
        self.assertRegex(page("unicorn", "unicorn"), r"\bUC_ARCH_X86\b")
        self.assertRegex(page("capstone.x86", "capstone"), r"\bX86_REG_EAX\b")
        self.assertRegex(page("pwn", "pwntools"), r"\bPIPE\b")

    def test_d2_nested_class_docstring(self):
        """D2: lief.Binary.it_sections shows 'Initialize self. See help(type(self))…' instead of its doc."""
        sec = section(page("lief", "lief"), "class it_sections")
        self.assertIn("Iterator over", sec)
        self.assertNotIn("Initialize self. See help(type(self))", sec)

    def test_d3_real_signature_kept(self):
        """D3: a docstring's text signature replaces the real inspect signature."""
        text = page("ctypes").replace("`", "")
        self.assertIn("create_string_buffer(init, size=None)", text)

    def test_d4_plain_docstring_structure(self):
        """D4: plain-text module docs: 'Constants\\n---------' becomes a page-level h2 and
        line-oriented listings are joined into one paragraph."""
        text = page("subprocess")
        top = text.split("## Classes")[0]
        self.assertNotRegex(top, r"(?m)^## Constants$")
        self.assertNotRegex(top, r"DEVNULL: .*PIPE: ")
        self.assertNotRegex(page("socket"), r"SocketType – type object for socket objects error –")

    def test_d5_google_sections_parsed(self):
        """D5: Google-style 'Arguments:/Returns:' without other reST markers are left in a plain fence."""
        sec = section(page("pwnlib.rop.rop", "pwntools"), "resolve(resolvable)")
        self.assertNotIn("```\nArguments:", sec)
        self.assertIn("**Returns:**", sec)

    def test_d7_rest_residue(self):
        """D7: reST substitutions/directives leak (|type|)."""
        self.assertNotIn("|type|", page("pwnlib.elf.elf", "pwntools"))

    def test_d8_overload_headings_have_bodies(self):
        """D8: overloaded nanobind methods: N empty signature headings, then the body repeats the signatures with self."""
        sec = section(page("lief.ELF", "lief"), "get(tag: lief.ELF.DynamicEntry.TAG)")
        self.assertIn("Return the first binary", sec)


if __name__ == "__main__":
    unittest.main()
