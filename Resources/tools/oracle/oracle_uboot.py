"""U-Boot oracle (v2026.10, the tag :Docs uboot shows), from cmd/ at that tag:
  command  every shell command (U_BOOT_CMD / U_BOOT_CMD_COMPLETE /
           U_BOOT_CMD_WITH_SUBCMDS in cmd/**/*.c); documented = it has its
           page doc/usage/cmd/<name>.rst (the U-Boot manual's command
           reference), which must be the first :DocsFile uboot row and
           define it for :DocsGrep uboot (need=def); source-only = no page
  kconfig  every CMD_* option of cmd/Kconfig; documented = doc/ names it
           (CONFIG_<X> or <X>; need=mention)
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "uboot"
SCOPE = "uboot"
TAG = "v2026.10"
DOCS = os.path.join(R.DATA, "uboot", TAG, "doc")


def version():
    return TAG


def tree():
    return R.tree_at("uboot", "https://github.com/u-boot/u-boot", TAG, ["/cmd/", "/doc/usage/"])


def extract(tree):
    rows, seen = [], set()
    pages = {os.path.basename(p)[:-4] for p in glob.glob(os.path.join(tree, "doc", "usage", "cmd", "*.rst"))}
    for f in sorted(glob.glob(os.path.join(tree, "cmd", "**", "*.c"), recursive=True)):
        t = open(f, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"\bU_BOOT_CMD(?:_COMPLETE|_WITH_SUBCMDS)?\s*\(\s*([A-Za-z0-9_]+)\s*,", t):
            n = m.group(1)
            if n in seen:
                continue
            seen.add(n)
            ln = t[:m.start()].count("\n") + 1
            doc = n in pages
            r = {"name": n, "kind": "command", "where": "%s:%d" % (os.path.relpath(f, tree), ln),
                 "cls": "documented" if doc else "source-only", "need": "def",
                 "evidence": "doc/usage/cmd/%s.rst" % n if doc else ""}
            if doc:
                r["file"] = "usage/cmd/%s.rst" % n
            rows.append(r)
    doctext = ""
    for p in glob.glob(os.path.join(DOCS, "**", "*.rst"), recursive=True):
        if not os.path.isfile(p):
            continue
        doctext += open(p, encoding="utf-8", errors="replace").read() + "\n"
    kc = os.path.join(tree, "cmd", "Kconfig")
    for n, line in enumerate(open(kc, encoding="utf-8", errors="replace"), 1):
        m = re.match(r"^\s*(?:menu)?config\s+(\w+)", line)
        if m:
            k = m.group(1)
            doc = re.search(r"(?<![\w])(CONFIG_)?%s(?![\w])" % re.escape(k), doctext) is not None
            rows.append({"name": k, "kind": "kconfig", "where": "cmd/Kconfig:%d" % n,
                         "cls": "documented" if doc else "source-only", "need": "mention", "member": True,
                         "evidence": "named in doc/" if doc else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"/usage/cmd/%s\.rst" % re.escape(row["name"]) if row.get("file") else None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
