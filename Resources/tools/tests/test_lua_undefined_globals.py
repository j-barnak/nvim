"""Every :Docs / :Src Lua module reads no global that is not a Lua/Neovim builtin.

A call to a name defined as a `local` further down the file compiles to a
global read and is nil at run time; it only fails when that code path runs
(the "attempt to call global 'watch_submodules' (a nil value)" crash on
Explore source for QEMU). LuaJIT's bytecode listing shows every global read
(GGET), so this catches the whole class before anyone opens anything.
"""
import glob
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
BUILTINS = set("""vim require pairs ipairs type tostring tonumber pcall xpcall error select
table string math os io next unpack setmetatable getmetatable rawget rawset assert print
coroutine debug package _G jit bit loadstring load dofile collectgarbage rawequal arg
loadfile newproxy setfenv getfenv""".split())


def files():
    pats = ["lua/config/docs.lua", "lua/config/docs/*.lua", "lua/config/docs_ls.lua",
            "lua/config/src.lua", "lua/config/src_lsp.lua", "lua/config/init.lua",
            "Resources/tools/*.lua"]
    out = []
    for p in pats:
        out += sorted(glob.glob(os.path.join(ROOT, p)))
    return out


@unittest.skipUnless(shutil.which("luajit"), "luajit not installed")
class UndefinedGlobals(unittest.TestCase):
    def test_no_undefined_globals(self):
        bad = {}
        for f in files():
            r = subprocess.run(["luajit", "-bl", f], capture_output=True, text=True, errors="replace")
            if r.returncode != 0:
                bad[os.path.relpath(f, ROOT)] = ["(does not compile: %s)" % r.stderr.strip()[:200]]
                continue
            names = set(re.findall(r'GGET .*; "([A-Za-z_][A-Za-z_0-9]*)"', r.stdout))
            # Resources/tools/*.lua are run with `nvim -l`: they may define
            # their own globals; only flag a read with no assignment anywhere.
            sets = set(re.findall(r'GSET .*; "([A-Za-z_][A-Za-z_0-9]*)"', r.stdout))
            extra = set()
            with open(f, encoding="utf-8", errors="replace") as fh:
                if re.search(r"\bpandoc\.", fh.read()):
                    extra = {"pandoc", "utf8", "lpeg", "re", "PANDOC_VERSION", "PANDOC_STATE",
                             "FORMAT", "PANDOC_READER_OPTIONS", "PANDOC_WRITER_OPTIONS"}  # a pandoc filter
            miss = sorted(names - BUILTINS - sets - extra)
            if miss:
                bad[os.path.relpath(f, ROOT)] = miss
        self.assertEqual(bad, {}, "global reads of names nothing defines (call a later local "
                                  "through M._name, or forward-declare it): %r" % bad)


if __name__ == "__main__":
    unittest.main()
