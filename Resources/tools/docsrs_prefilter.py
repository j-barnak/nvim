#!/usr/bin/env python3
"""Prefilter for the `docsrs` content opt (rustdoc pages served by docs.rs).

docs.rs writes a link into ANOTHER crate with the build target spelled out:
    https://docs.rs/libafl_core/0.16.1/x86_64-unknown-linux-gnu/libafl_core/trait.Named.html
while the same page of the default target is also, and canonically, served
without it:
    https://docs.rs/libafl_core/0.16.1/libafl_core/trait.Named.html
A frozen set lists its pages by the canonical address (the one all.html
links), so a cross-crate link kept the triple and never resolved to the
cached copy (gd went to the network). Only the default target
(x86_64-unknown-linux-gnu) is rewritten: a page built for another target is a
different page.

stdin: HTML; argv[1]: page URL; argv[2]: the opt's value (unused). stdout: HTML.
"""
import re
import sys

_TRIPLE = re.compile(
    r'(href="https://docs\.rs/[A-Za-z0-9_-]+/[^/"]+/)x86_64-unknown-linux-gnu/')


def rewrite(html):
    return _TRIPLE.sub(r"\1", html)


if __name__ == "__main__":
    sys.stdout.write(rewrite(sys.stdin.read()))
