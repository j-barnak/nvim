"""The :Docs module must always load.

A main chunk over Lua's 200-local limit (or any syntax error) makes every
:Docs command fail, and that happened twice during development without any
test noticing. This runs the same require the editor does.
"""
import glob
import os
import re
import subprocess
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DocsModuleLoads(unittest.TestCase):
    def test_require_config_docs(self):
        p = subprocess.run(
            ["nvim", "--headless", "-c",
             "lua local ok, e = pcall(require, 'config.docs'); io.stdout:write(ok and 'OK' or ('FAIL ' .. tostring(e)))",
             "-c", "qa!"],
            capture_output=True, text=True, timeout=60)
        out = (p.stdout + p.stderr).strip()
        self.assertIn("OK", out, out)

    def test_scripts_exit_through_vimleave(self):
        """`nvim -l` scripts that load config.docs end with :cquit, never os.exit:
        os.exit skips VimLeavePre, so the background jobs config.docs started
        (pydoc's names-scan, 15 min) outlived the docsbuild audit's nvim."""
        bad = []
        for f in glob.glob(os.path.join(TOOLS, "*.lua")) + glob.glob(os.path.join(TOOLS, "tests", "*.lua")):
            with open(f, encoding="utf-8") as fh:
                for n, ln in enumerate(fh, 1):
                    if re.search(r"\bos\.exit\s*\(", ln.split("--", 1)[0]):
                        bad.append("%s:%d" % (os.path.relpath(f, TOOLS), n))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
