"""QEMU site symbols: QAPI members (qemu_sitesyms.py, the qemu recipe's
sitesyms= module). Every bullet of a Members / Arguments / Values /
Alternatives section of the QMP, storage-daemon and guest-agent references
is a `qapi:member` row "Type.member" plus the bare member, at that line.

Run:  python3 -m unittest Resources/tools/tests/test_qemu_sitesyms.py -v
"""
import glob
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import qemu_sitesyms as Q  # noqa: E402

DATA = os.path.abspath(os.path.expanduser(os.environ.get("NVIM_DOCS_DATA") or os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nvim", "docs")))

PAGE = """# QEMU QMP Reference Manual

#### `Object BlockDeviceStats (Since: 0.14)`

Statistics of a virtual block device or a block backing device.

**Members:**

- **rd_bytes** (`int`) – The number of bytes read by the device.
- **wr_latency_histogram** (`BlockLatencyHistogramInfo`, *optional*) – histogram.

**Features:**

- **deprecated** – not a member

### `Command block-commit (Since: 1.3)`

**Arguments:**

- **job-id** (`string`, *optional*) – identifier for the newly-created block job.

### `Event BLOCK_JOB_COMPLETED (Since: 1.1)`

**Arguments:**

- **type** (`JobType`) – job type

### `Enum OnOffAuto (Since: 2.2)`

**Values:**

- **auto** – QEMU selects the value between on and off

## Next section

- **stray** – a bullet after the definitions is nobody's member
"""


class Members(unittest.TestCase):
    def test_rows(self):
        rows = Q.extra_symbols({"interop/qemu-qmp-ref.html": (set(), PAGE)}, "v11.1.4")
        got = {(n, l) for n, k, p, l in rows}
        lines = PAGE.split("\n")
        for name in ("BlockDeviceStats.rd_bytes", "BlockDeviceStats.wr_latency_histogram", "rd_bytes",
                     "block-commit.job-id", "BLOCK_JOB_COMPLETED.type", "OnOffAuto.auto"):
            hit = [l for n, l in got if n == name]
            self.assertTrue(hit, name)
            self.assertIn("**%s**" % name.split(".")[-1], lines[hit[0] - 1])
        names = {n for n, _l in got}
        self.assertNotIn("BlockDeviceStats.deprecated", names)    # Features are not members
        self.assertNotIn("stray", names)
        self.assertTrue(all(k == "qapi:member" and p == "interop/qemu-qmp-ref.md" for _n, k, p, _l in rows))

    def test_live_sets(self):
        sets = glob.glob(os.path.join(DATA, "qemu", "*", "site", "symbols.tsv"))
        if not sets:
            self.skipTest("no QEMU site built")
        for sym in sets:
            with self.subTest(site=sym):
                with open(sym, encoding="utf-8") as fh:
                    rows = [l.rstrip("\n").split("\t") for l in fh]
                members = [r for r in rows if len(r) == 4 and r[1] == "qapi:member"]
                self.assertGreater(len(members), 5000)
                self.assertIn("BlockDeviceStats.wr_latency_histogram", {r[0] for r in members})
                site = os.path.dirname(sym)
                r = next(r for r in members if r[0] == "BlockDeviceStats.wr_latency_histogram")
                with open(os.path.join(site, r[2]), encoding="utf-8") as fh:
                    self.assertIn("**wr_latency_histogram**", fh.read().split("\n")[int(r[3]) - 1])


if __name__ == "__main__":
    unittest.main()
