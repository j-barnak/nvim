"""CMake oracle: every documented entity of the CMake reference at the
release each :Docs cmake version shows (cmake.org/cmake/help/v4.5 = 4.5.1 by
default; VARIANTS: v4.4 = 4.4.5), from CMake's own documentation source at
that tag (Help/<kind>/*.rst: commands, variables, properties of every scope,
modules, policies, environment variables, generators, CPack generators,
diagnostics). The entity's name is the title its .rst file starts with
("CMAKE_<LANG>_FLAGS", "Unix Makefiles", "CMP0168").
All documented (Help/ IS the reference). Each name: a documenting
:DocsGrep cmake row (its page heading or API-index row) within the first 5,
and its exact :DocsSymbol row first (api).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "cmake"
KINDS = ("command", "variable", "prop_cache", "prop_dir", "prop_fs", "prop_gbl", "prop_inst", "prop_rule",
         "prop_sf", "prop_test", "prop_tgt", "module", "policy", "envvar", "generator", "cpack_gen", "diagnostic")
TAGS = {"4.5": "v4.5.1", "4.4": "v4.4.5"}


def _site_tag(v):
    return TAGS.get(v, "v%s.0" % v)


def _versions():
    d = os.path.join(R.DATA, "cmake")
    vs = [v for v in os.listdir(d) if os.path.isfile(os.path.join(d, v, "site", "index.tsv"))] if os.path.isdir(d) else []
    return sorted(vs, key=lambda v: [int(x) for x in v.split(".")], reverse=True)


def _tree(v):
    return R.tree_at("cmake", "https://gitlab.kitware.com/cmake/cmake.git", _site_tag(v), ["/Help/"])


SCOPE = "cmake/%s/site" % (_versions() or ["4.5"])[0]


def version():
    return _site_tag((_versions() or ["4.5"])[0])


def tree():
    return _tree((_versions() or ["4.5"])[0])


def extract(tree):
    rows, seen = [], set()
    for k in KINDS:
        for f in sorted(glob.glob(os.path.join(tree, "Help", k, "*.rst"))):
            lines = open(f, encoding="utf-8", errors="replace").read().split("\n")
            title = None
            for i, l in enumerate(lines[:-1]):
                if re.match(r"^[-=^~*#]{3,}\s*$", l) and i + 2 < len(lines) and lines[i + 2].strip() == l.strip():
                    title = lines[i + 1].strip()       # an overlined title
                    break
                if l.strip() and not l.startswith("..") and re.match(r"^[-=^~*#]{2,}\s*$", lines[i + 1]) and len(lines[i + 1].strip()) >= len(l.strip()):
                    title = l.strip()
                    break
            if not title:
                title = os.path.basename(f)[:-4]
            if (k, title) in seen:
                continue
            seen.add((k, title))
            rows.append({"name": title, "kind": "cmake:" + k, "where": os.path.relpath(f, tree),
                         "cls": "documented", "need": "def", "api": True,
                         "evidence": os.path.relpath(f, tree)})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    k = row["kind"].split(":", 1)[1]
    return r"/%s/" % re.escape(k)


def VARIANTS():
    return [R.variant("cmake-" + v, "cmake/%s/site" % v, _site_tag(v), (lambda v=v: _tree(v)), extract, classify,
                      expected_page) for v in _versions()[1:]]


if __name__ == "__main__":
    import oracle_rest_run
    sys.exit(oracle_rest_run.main(["cmake"] + sys.argv[1:]))
