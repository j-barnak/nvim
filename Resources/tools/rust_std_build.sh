#!/usr/bin/env bash
# Freeze (or update) the Rust standard library reference into :Docs rust-std:
# every page of std, alloc, core, proc_macro and test (modules, items,
# primitives, keywords, attributes) and core::arch per architecture, at the
# toolchain version the set carries.
#
# The pages are read offline from that toolchain's rust-docs component (the
# rustdoc output doc.rust-lang.org serves), through the recipe's localhtml=
# opt; rows stay keyed by their https://doc.rust-lang.org/ URLs.
#   1. rustup toolchain install $VER --profile minimal --component rust-docs
#   2. rust_std_index.py     -> Resources/docs/rust-std/index.tsv
#   3. docsbuild.py update rust-std   (verified, staged, atomic)
# To move to a newer release: change VER here, VERSION in rust_std_index.py
# and the localhtml= path of the rust-std row in recipes.tsv.
# Usage: rust_std_build.sh [--index-only]
set -eu
VER=1.100.1
CFG="${CFG:-$(cd "$(dirname "$0")/../.." && pwd)}"
T="$CFG/Resources/tools"
export TMPDIR="${TMPDIR:-$HOME/Scratch/tmp}"
mkdir -p "$TMPDIR"
if ! ls -d "$HOME"/.rustup/toolchains/$VER-*/share/doc/rust/html >/dev/null 2>&1; then
  rustup toolchain install "$VER" --profile minimal --component rust-docs
fi
python3 "$T/rust_std_index.py"
[ "${1:-}" = "--index-only" ] && exit 0
exec nice python3 "$T/docsbuild.py" update rust-std
