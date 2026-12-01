"""Run this tool under a Python that has the doc builders' libraries.

The :Docs tools are started as plain `python3` (or `sys.executable` of a parent
tool). In a shell or Neovim started inside a venv / conda / pyenv / uv
environment, that is the environment's interpreter, which usually lacks bs4,
lxml and pyyaml (Install.sh installs them for the system python3). Importing
this module first checks the running interpreter and, if it cannot import them,
re-executes the same script with the same arguments under one that can:
$DOCS_PYTHON if set, then /usr/bin/python3, /usr/local/bin/python3, then any
python3 on PATH. Nothing happens when the running interpreter already works,
and nothing loops: the re-exec is marked in the environment.
"""
import os
import sys

try:  # kill-first priority + TMPDIR off the RAM-backed /tmp
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _oomguard  # noqa: F401
except Exception:
    pass

_NEED = ("bs4", "lxml", "yaml")


def _has_libs():
    import importlib.util
    return all(importlib.util.find_spec(m) is not None for m in _NEED)


def _candidates():
    env = os.environ.get("DOCS_PYTHON")
    if env:
        yield env
    for p in ("/usr/bin/python3", "/usr/local/bin/python3"):
        yield p
    for d in os.environ.get("PATH", "").split(os.pathsep):
        yield os.path.join(d, "python3")


def _works(exe):
    import subprocess
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
        r = subprocess.run([exe, "-c", "import bs4, lxml, yaml"], capture_output=True, timeout=20, env=env)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def ensure():
    if _has_libs() or os.environ.get("_DOCS_TOOLPY_REEXEC"):
        return
    # Not compared by binary: a venv's python3 is a symlink to the system one,
    # yet the system one, started by its own path, has the system site-packages.
    tried = set()
    for exe in _candidates():
        if not (exe and os.path.isfile(exe) and os.access(exe, os.X_OK)) or exe in tried:
            continue
        tried.add(exe)
        if not _works(exe):
            continue
        os.environ["_DOCS_TOOLPY_REEXEC"] = "1"
        for k in ("PYTHONHOME", "PYTHONPATH"):
            os.environ.pop(k, None)
        script = os.path.abspath(sys.argv[0])
        os.execv(exe, [exe, script] + sys.argv[1:])
    sys.stderr.write(
        "docs tools: this python (%s) has no bs4/lxml/pyyaml and no python3 that has them was found; "
        "install them (Install.sh step 2) or set DOCS_PYTHON\n" % sys.executable)


# Only when run as a program: a module imported by another tool has nothing to
# re-exec into (its importer already did this check).
if sys.argv and sys.argv[0] and os.path.basename(sys.argv[0]) != "-c":
    ensure()
