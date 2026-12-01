"""The :Docs module must always load.

A main chunk over Lua's 200-local limit (or any syntax error) makes every
:Docs command fail, and that happened twice during development without any
test noticing. This runs the same require the editor does.
"""
import subprocess
import unittest


class DocsModuleLoads(unittest.TestCase):
    def test_require_config_docs(self):
        p = subprocess.run(
            ["nvim", "--headless", "-c",
             "lua local ok, e = pcall(require, 'config.docs'); io.stdout:write(ok and 'OK' or ('FAIL ' .. tostring(e)))",
             "-c", "qa!"],
            capture_output=True, text=True, timeout=60)
        out = (p.stdout + p.stderr).strip()
        self.assertIn("OK", out, out)


if __name__ == "__main__":
    unittest.main()
