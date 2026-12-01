"""Bash oracle (bash 5.3, the release installed here, 5.3.9, whose bash(1)
:Docs bash renders): from bash's own source at tag bash-5.3
  builtin   every $BUILTIN of builtins/*.def
  set -o    every option of set's o_options[] table (builtins/set.def)
  shopt     every option of shopt's shopt_vars[] table (builtins/shopt.def)
  variable  every shell variable variables.c binds or initialises
documented = named in doc/bash.1 at that tag (the man page); source-only =
not (internal or compatibility names). Found by :DocsGrep bash <name> in
the rendered bash(1): a builtin's synopsis line defines it; options and
variables must be shown (need=mention), looked up like members.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "bash"
SCOPE = "bash"
TAG = "bash-5.3"


def version():
    return TAG


def tree():
    return R.tree_at("bash", "https://git.savannah.gnu.org/git/bash.git", TAG,
                     ["/builtins/", "/variables.c", "/doc/bash.1", "/config-top.h", "/shell.c"])


def extract(tree):
    man = open(os.path.join(tree, "doc", "bash.1"), encoding="utf-8", errors="replace").read()
    mantext = re.sub(r"\\f[BIRP]|\\\(..|\\-|\\&|\\e", lambda m: "-" if m.group(0) == "\\-" else "", man)

    def documented(n):
        return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(n), mantext) is not None

    rows = []
    for f in sorted(glob.glob(os.path.join(tree, "builtins", "*.def"))):
        t = open(f, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"^\$BUILTIN\s+(\S+)", t, re.M):
            n = m.group(1)
            ln = t[:m.start()].count("\n") + 1
            rows.append({"name": n, "kind": "builtin", "where": "builtins/%s:%d" % (os.path.basename(f), ln),
                         "cls": "documented" if documented(n) else "source-only", "need": "def",
                         "evidence": "bash.1 SHELL BUILTIN COMMANDS"})
    sd = open(os.path.join(tree, "builtins", "set.def"), encoding="utf-8", errors="replace").read()
    tbl = re.search(r"o_options\[\]\s*=\s*\{(.*?)\n\};", sd, re.S)
    for n in re.findall(r'\{\s*"([\w-]+)"', tbl.group(1)):
        rows.append({"name": n, "kind": "set-o", "where": "builtins/set.def o_options[]",
                     "cls": "documented" if documented(n) else "source-only", "need": "mention", "member": True,
                     "evidence": "bash.1 set -o"})
    sh = open(os.path.join(tree, "builtins", "shopt.def"), encoding="utf-8", errors="replace").read()
    tbl = re.search(r"shopt_vars\[\]\s*=\s*\{(.*?)\n\};", sh, re.S)
    for n in re.findall(r'\{\s*"([\w-]+)"', tbl.group(1)):
        rows.append({"name": n, "kind": "shopt", "where": "builtins/shopt.def shopt_vars[]",
                     "cls": "documented" if documented(n) else "source-only", "need": "mention", "member": True,
                     "evidence": "bash.1 shopt"})
    vc = open(os.path.join(tree, "variables.c"), encoding="utf-8", errors="replace").read()
    seen = set()
    for m in re.finditer(r'(?:bind_variable|set_if_not|INIT_DYNAMIC_VAR|INIT_DYNAMIC_ARRAY_VAR|'
                         r'INIT_DYNAMIC_ASSOC_VAR|set_auto_export|bind_variable_internal|find_variable|'
                         r'set_var_read_only|init_funcname_var|bind_int_variable|get_string_value|find_variable_last_nameref)'
                         r'\s*\(\s*"([A-Z_][A-Z0-9_]+)"|\{\s*"([A-Z_][A-Z0-9_]+)",\s*sv_\w+', vc):
        n = m.group(1) or m.group(2)
        if n in seen:
            continue
        seen.add(n)
        ln = vc[:m.start()].count("\n") + 1
        rows.append({"name": n, "kind": "variable", "where": "variables.c:%d" % ln,
                     "cls": "documented" if documented(n) else "source-only", "need": "mention", "member": True,
                     "evidence": "bash.1 Shell Variables"})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
