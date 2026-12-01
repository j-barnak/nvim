"""Docker oracle: every docker CLI command and each command's options, from
docker/cli at v29.10.1 (the release docs.docker.com's CLI reference shows):
docs/reference/commandline/*.md, the generated reference those pages are
rendered from ("docker container run", its aliases, its options table).
All of it is documentation source, so every name is documented.
command: :DocsFile docker lists "docker <cmd>" first; the "docker <cmd>"
         :DocsSymbol row first (api); :DocsGrep defines it.
option:  :DocsGrep docker "--opt": a row that documents it (any rank: an
         option is looked up through its command, like a struct member).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "docker"
SCOPE = "docker"
TAG = "v29.10.1"


def version():
    return TAG


def tree():
    return R.tree_at("docker-cli", "https://github.com/docker/cli", TAG, ["/docs/reference/"])


def extract(tree):
    rows = []
    for path in sorted(glob.glob(os.path.join(tree, "docs", "reference", "commandline", "*.md"))):
        base = os.path.basename(path)[:-3]
        if base in ("index", "cli", "docker"):
            continue
        cmd = "docker " + base.replace("_", " ")
        rel = os.path.relpath(path, tree)
        text = open(path, encoding="utf-8").read()
        aliases = [cmd]
        m = re.search(r"### Aliases\s+(.*?)\n\n", text, re.S)
        if m:
            aliases += re.findall(r"`(docker[^`]*)`", m.group(1))
        aliases = list(dict.fromkeys(aliases))
        rows.append({"name": cmd, "kind": "command", "where": rel, "cls": "documented", "need": "def",
                     "api": True, "file": cmd, "aliases": aliases, "evidence": rel})
        m = re.search(r"### Options\s+(.*?)(\n\n|\Z)", text, re.S)
        if not m:
            continue
        for line in m.group(1).split("\n"):
            if not line.startswith("|") or line.startswith("|:") or "Name" in line[:12]:
                continue
            for o in re.findall(r"`(--[\w-]+)`", line.split("|")[1]):
                rows.append({"name": o, "query": o, "kind": "option:" + cmd, "where": rel,
                             "cls": "documented", "need": "def", "member": True, "aliases": aliases,
                             "evidence": "%s options table" % rel})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"\t(%s)$" % "|".join(re.escape(a) for a in row["aliases"])


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
