"""AFL++ oracle (v5.03c, the release :Docs shows): from the source at the tag
  * environment variables   include/envs.h afl_environment_variables[]
  * custom mutator API      the afl_custom_* symbols src/afl-fuzz-mutators.c
                            and src/afl-fuzz-python.c look up
  * tool options            every afl-* tool, kind "option:<tool>": the
                            option lines of each src/afl-*.c usage() /
                            maybe_usage() text, its getopt() letters and
                            long_options[] names, afl-cc's --afl-MODE switches;
                            the root scripts (afl-cmin.bash, afl-whatsup,
                            afl-plot, afl-addseeds, afl-cmin.py ...): getopts
                            letters, argparse spellings, `  -x` usage lines
  * compiler aliases        the afl-cc symlink names the GNUmakefiles install
                            (afl-clang-fast, afl-clang-lto++, afl-gcc-fast ...),
                            kind "tool:afl-cc"
documented  = docs/*.md or the mode READMEs (instrumentation/, qemu_mode/,
              frida_mode/, unicorn_mode/, nyx_mode/, custom_mutators/,
              utils/) name it (need=mention: env_variables.md documents
              them in prose bullets, not as headings)
source-only = the rest
Checked against `:DocsGrep aflpp`.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_cutil as U  # noqa: E402

PROJECT = "aflpp"
SCOPE = "aflpp"
TAG = "v5.03c"
DOCS = ("docs", "instrumentation", "qemu_mode", "frida_mode", "unicorn_mode", "nyx_mode", "custom_mutators",
        "utils", "README.md", "coresight_mode")


def version():
    return TAG


def tree():
    t = U.src_tree("aflpp", "https://github.com/AFLplusplus/AFLplusplus", TAG,
                      ["/include/", "/src/", "/docs/", "/custom_mutators/", "/utils/", "/instrumentation/", "/frida_mode/",
                       "/qemu_mode/", "/unicorn_mode/", "/nyx_mode/", "/README.md", "/*.md", "/afl-*", "/GNUmakefile*"])
    # (a checkout made before the root scripts were added: widen it)
    if not os.path.exists(os.path.join(t, "afl-whatsup")):
        import subprocess
        have = subprocess.run(["git", "-C", t, "sparse-checkout", "list"], capture_output=True, text=True).stdout.split()
        subprocess.run(["git", "-C", t, "sparse-checkout", "set", "--no-cone"] + have + ["/afl-*", "/GNUmakefile*"],
                       check=True, timeout=3600)
    return t


def extract(tree):
    rows, seen = [], set()
    envs = open(os.path.join(tree, "include", "envs.h"), errors="replace").read()
    m = re.search(r"afl_environment_variables\[\]\s*=\s*\{(.*?)\};", envs, re.S)
    for e in re.findall(r'"(\w+)"', m.group(1)):
        if e not in seen:
            seen.add(e)
            rows.append({"name": e, "kind": "env", "where": "include/envs.h"})
    for f in ("afl-fuzz-mutators.c", "afl-fuzz-python.c"):
        txt = open(os.path.join(tree, "src", f), errors="replace").read()
        for nm in re.findall(r'"(afl_custom_\w+)"', txt):
            if nm not in seen:
                seen.add(nm)
                rows.append({"name": nm, "kind": "custom-mutator-api", "where": "src/" + f})
    for tool, opts in sorted(tool_options(tree).items()):
        for o, where in sorted(opts.items()):
            rows.append({"name": o, "kind": "option:" + tool, "where": where})
    for a, where in sorted(cc_aliases(tree).items()):
        if a not in seen:
            seen.add(a)
            rows.append({"name": a, "kind": "tool:afl-cc", "where": where})
    return rows


OPT = r"-{1,2}[A-Za-z][\w-]*"


def _literals(code):
    return [m.group(1) for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"', code)]


def _getopt_letters(spec):
    return ["-" + c for c in spec if c.isalnum()]


def tool_options(tree):
    """{tool: {option: where}} for every afl-* tool (see the module doc)."""
    out = {}
    src = os.path.join(tree, "src")
    for f in sorted(os.listdir(src)):
        if not (f.startswith("afl-") and f.endswith(".c")):
            continue
        tool = f[:-2]
        txt = open(os.path.join(src, f), errors="replace").read()
        opts = {}
        for m in re.finditer(r"^static void (?:maybe_)?usage\(.*?^\}", txt, re.S | re.M):
            body = m.group(0)
            for lit in _literals(body):
                # an option line of the help text: "  -i dir  - ...", "\n  --afl-lto"
                for mm in re.finditer(r"(?:^|\\n)\s+(%s)(?=[\s,=\[]|$)" % OPT, lit):
                    opts.setdefault(mm.group(1), "src/%s usage()" % f)
        for m in re.finditer(r"getopt(?:_long)?\s*\(\s*\w+\s*,\s*\w+\s*,\s*((?:\s*\"[^\"]*\")+)", txt):
            spec = "".join(_literals(m.group(1)))
            for o in _getopt_letters(spec.lstrip("+")):
                opts.setdefault(o, "src/%s getopt" % f)
        for m in re.finditer(r"struct option\s+\w+\[\]\s*=\s*\{(.*?)\};", txt, re.S):
            for nm in re.findall(r'\{\s*"([\w-]+)"', m.group(1)):
                opts.setdefault("--" + nm, "src/%s long_options" % f)
        if tool == "afl-cc":
            for o in re.findall(r'"(--afl[-_][\w-]+)"', txt):
                opts.setdefault(o, "src/afl-cc.c argv")
            # --afl-MODE: the mode names compared after strncmp(argv[i], "--afl", 5)
            k = txt.find('strncmp(argv[i], "--afl", 5)')
            if k >= 0:
                blk = txt[k:k + 6000]
                for mode in re.findall(r'str(?:n)?casecmp\(ptr,\s*"([\w-]+)"', blk):
                    opts.setdefault("--afl-" + mode.lower(), "src/afl-cc.c --afl-MODE")
            for o in re.findall(r'strncmp\(argv\[1\],\s*"(-h+)"', txt):
                opts.setdefault(o, "src/afl-cc.c maybe_usage")
        if opts:
            out[tool] = opts
    for f in sorted(os.listdir(tree)):
        p = os.path.join(tree, f)
        if not f.startswith("afl-") or not os.path.isfile(p):
            continue
        txt = open(p, errors="replace").read()
        tool = re.sub(r"\.(bash|py|awk)$", "", f)
        opts = out.setdefault(tool, {})
        for m in re.finditer(r"getopts\s+[\"']([^\"']+)[\"']", txt):
            for o in _getopt_letters(m.group(1).lstrip("+:")):
                opts.setdefault(o, "%s getopts" % f)
        for m in re.finditer(r"add_argument\(([^)]*)\)", txt):
            for o in re.findall(r"[\"'](%s)[\"']" % OPT, m.group(1)):
                opts.setdefault(o, "%s argparse" % f)
        for m in re.finditer(r"^[\w\s]*?(?:echo|printf|print)?\s*[\"']?\s{2,}(%s)(?=[\s,=\[])" % OPT, txt, re.M):
            opts.setdefault(m.group(1), "%s usage" % f)
        if not opts:
            del out[tool]
    return out


def cc_aliases(tree):
    """{alias: where} the afl-cc symlinks the GNUmakefiles install."""
    out = {}
    for f in sorted(os.listdir(tree)):
        if f.startswith("GNUmakefile"):
            for m in re.finditer(r"ln -sf afl-cc \S*?/?(afl-[\w+.-]+)", open(os.path.join(tree, f), errors="replace").read()):
                out.setdefault(m.group(1), f)
    return out


def classify(rows, docs):
    paths = [os.path.join(docs.tree, d) for d in DOCS]
    words = U.doc_words(paths, (".md", ".txt", ".rst"))
    text = U.doc_text(paths, (".md", ".txt", ".rst"))
    for r in rows:
        key = r.get("match") or r["name"]
        if r["kind"].startswith("option"):
            ok = re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(key), text)
            if ok:
                # (not a "member" row: the runner folds member rows of one kind
                # prefix together, and -i of afl-fuzz is not -i of afl-tmin)
                r.update({"cls": "documented", "need": "mention", "evidence": "docs"})
            else:
                r["cls"] = "source-only"
        elif key in words:
            # (docs/env_variables.md documents them in prose bullets: "- Setting
            # AFL_ALLOW_CORES will ..."; a row showing the name is the answer)
            r.update({"cls": "documented", "need": "mention", "evidence": "docs/*.md"})
        else:
            r["cls"] = "source-only"
    return rows


def expected_page(row):
    return r"aflpp/v5\.03c/"
