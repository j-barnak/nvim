"""coreboot oracle (26.09, the release :Docs coreboot shows), from the
coreboot tree at that tag:
  kconfig     every Kconfig symbol (config/menuconfig in any Kconfig file);
              documented = coreboot's Documentation/ names it (CONFIG_<X> or
              <X>): found by :DocsGrep coreboot (need=mention, member);
              source-only = only the Kconfig help text describes it
  devicetree  every keyword of the devicetree language (util/sconfig/
              sconfig.l: chip, device, register, ops, fw_config, ...);
              documented = Documentation/ uses it in a devicetree example
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "coreboot"
SCOPE = "coreboot"
TAG = "26.09"
DOCS = os.path.join(R.DATA, "coreboot", TAG, "Documentation")


def version():
    return TAG


def tree():
    return R.tree_at("coreboot", "https://github.com/coreboot/coreboot", TAG, ["Kconfig", "/util/sconfig/"])


def extract(tree):
    doctext = ""
    for p in glob.glob(os.path.join(DOCS, "**", "*"), recursive=True):
        if os.path.isfile(p) and p.endswith((".md", ".txt", ".rst")):
            doctext += open(p, encoding="utf-8", errors="replace").read() + "\n"
    words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", doctext))
    rows, seen = [], set()
    for f in sorted(glob.glob(os.path.join(tree, "**", "Kconfig"), recursive=True)):
        rel = os.path.relpath(f, tree)
        for n, line in enumerate(open(f, encoding="utf-8", errors="replace"), 1):
            m = re.match(r"^\s*(?:menu)?config\s+(\w+)", line)
            if not m or m.group(1) in seen:
                continue
            k = m.group(1)
            seen.add(k)
            doc = k in words or ("CONFIG_" + k) in words
            rows.append({"name": k, "kind": "kconfig", "where": "%s:%d" % (rel, n),
                         "cls": "documented" if doc else "source-only", "need": "mention", "member": True,
                         "evidence": "named in Documentation/" if doc else ""})
    lex = open(os.path.join(tree, "util", "sconfig", "sconfig.l"), encoding="utf-8").read()
    body = lex.split("%%")[1]
    for m in re.finditer(r"^([a-z_0-9]+)\s+\{", body, re.M):
        k = m.group(1)
        doc = re.search(r"(?m)^\s*%s\b" % re.escape(k), doctext) is not None
        rows.append({"name": k, "kind": "devicetree-keyword", "where": "util/sconfig/sconfig.l",
                     "cls": "documented" if doc else "source-only", "need": "mention", "member": True,
                     "evidence": "devicetree example in Documentation/" if doc else ""})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
