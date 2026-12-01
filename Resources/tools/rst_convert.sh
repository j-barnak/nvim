#!/bin/sh
# Sphinx RST -> viewer Markdown (the fallback converter for versions with no
# published build).  usage: rst_convert.sh FILE.rst [ANC_OUT]
# Markdown on stdout; ids as "id<TAB>line" in ANC_OUT when given.
# Exit 0 ok, 1 conversion failed (stdout empty), 2 usage.
exec python3 "$(dirname "$0")/rst_convert.py" "$@"
