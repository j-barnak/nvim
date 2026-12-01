#!/usr/bin/env python3
"""Freeze an mdBook's markdown source for the :Docs viewer.

    mdbook_src_build.py <repo-dir> <out-dir>

<repo-dir> is a checkout of the book (rust-lang/rust-by-example,
rust-unofficial/too-many-lists); <out-dir> is Resources/docs/rust/<name>.  The
book's src/ tree is copied to <out-dir>/src with the same file names (the
viewer browses it in SUMMARY.md order, see pick_mdbook in lua/config/docs.lua),
and every .md file is repaired, because mdBook source is written for mdBook's
renderer and the viewer shows the markdown itself:

  fences      the info string carries mdBook/rustdoc flags ("rust,editable",
              "rust ,ignore", "rust,editable,ignore,mdbook-runnable",
              "ignore"): it becomes the language alone ("ignore",
              "compile_fail", "no_run" and friends alone mean Rust, as in
              rustdoc); "txt" -> text, "shell" -> bash
  hidden      inside a Rust block mdBook hides a line that is "#" or starts
              "# " and shows "##" as "#"; the hidden lines are boilerplate
              (fn main wrappers, use lines) the page never displays, so they go
  anchors     "## Options {#options}" -> "## Options" (the GitHub slug of the
              text is the same anchor the links use)
  links       a relative link to "x.html" whose "x.md" exists -> "x.md"
  html        <sup>th</sup> -> th, <span style=..>x</span> -> x, <details>
              <summary> unwrapped (mdrepo_polish.gitbook_html)
  headings    one h1, no level skips (mdrepo_polish.fix_headings)
  comments    HTML comments (TODOs, REUSE licence markers) dropped; character
              references (&mdash;, &lt;) become the characters
  misc        U+FEFF dropped; runs of blank lines squeezed; mdnorm.py
SUMMARY.md is copied untouched except for its links, since the viewer parses
it for the reading order.
"""
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdrepo_polish as P  # noqa: E402

RUSTDOC_FLAGS = {"ignore", "compile_fail", "compilefail", "no_run", "should_panic",
                 "editable", "mdbook-runnable", "noplayground", "noplaypen"}
ALIAS = {"txt": "text", "shell": "bash", "sh": "bash"}


def fence_lang(info):
    words = [w.strip().lower() for w in re.split(r"[,\s]+", info.strip()) if w.strip()]
    if not words:
        return ""
    lang = words[0]
    if lang in RUSTDOC_FLAGS or lang.startswith("edition"):
        lang = "rust"
    return ALIAS.get(lang, lang)


def fences_and_hidden(text):
    lines = text.split("\n")
    kinds = P.fence_map(lines)
    out, lang = [], ""
    for ln, k in zip(lines, kinds):
        if k == 1:
            m = P.FENCE.match(ln)
            lang = fence_lang(m.group(3))
            out.append(m.group(1) + m.group(2) + lang)
            continue
        if k == 2 and lang == "rust":
            s = ln.lstrip()
            if s == "#" or s.startswith("# "):
                continue
            if s.startswith("##"):
                i = len(ln) - len(s)
                ln = ln[:i] + s[1:]
        out.append(ln)
    return "\n".join(out)


def prose(text, src_dir):
    def chunk(c):
        c = re.sub(r"(?m)^(#{1,6} .*?)[ \t]*\{#[\w-]+\}[ \t]*$", r"\1", c)
        c = re.sub(r"<sup>(\w{1,3})</sup>", r"\1", c)
        c = re.sub(r"<span\b[^>]*>(.*?)</span>", r"\1", c)

        def local_md(target):
            path, _, frag = target.partition("#")
            md = path[:-5] + ".md"
            if os.path.exists(os.path.join(src_dir, md)):
                return md + ("#" + frag if frag else "")
            return target
        c = re.sub(r"(\]\()((?![a-z][\w+.-]*:)[^)\s#]+\.html(?:#[^)\s]*)?)\)",
                   lambda m: m.group(1) + local_md(m.group(2)) + ")", c)
        c = re.sub(r"(?m)^(\[[^\]]+\]:[ \t]*)((?![a-z][\w+.-]*:)[^\s#]+\.html(?:#\S*)?)[ \t]*$",
                   lambda m: m.group(1) + local_md(m.group(2)), c)
        return c
    return P.prose_sub(text, chunk)


def repair(text, src_dir, summary=False):
    text = text.replace("﻿", "")
    text = prose(text, src_dir)
    if summary:
        return "\n".join(ln.rstrip() for ln in text.split("\n"))
    text = fences_and_hidden(text)
    text = P.html_comments(text)
    text = P.gitbook_html(text)
    # a <details> summary that only tells the web reader to click it
    text = re.sub(r"(?m)^\*\*Click to (?:expand|show) (?:for )?(?:the )?(\w+)\*\*$",
                  lambda m: "**" + m.group(1).capitalize() + "**", text)
    text = P.entities(text)
    text = P.unescape_rows(text)
    text = P.setext_to_atx(text)
    text = P.fix_headings(text)
    text = P.fix_fences(text)
    text = P.heading_gaps(text)
    text = P.mdnorm_pass(text)
    return P.squeeze(text)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    repo, out = sys.argv[1], os.path.abspath(sys.argv[2])
    src = os.path.join(repo, "src")
    if not os.path.isfile(os.path.join(src, "SUMMARY.md")):
        sys.exit("no src/SUMMARY.md under %s" % repo)
    if not re.search(r"/docs/rust/[^/]+$", out):
        sys.exit("out-dir must be Resources/docs/rust/<name>")
    dst = os.path.join(out, "src")
    tmp = dst + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    n = 0
    for dp, dn, fn in os.walk(src):
        dn[:] = sorted(d for d in dn if not d.startswith("."))
        rel = os.path.relpath(dp, src)
        os.makedirs(os.path.join(tmp, rel), exist_ok=True)
        for f in sorted(fn):
            s, d = os.path.join(dp, f), os.path.join(tmp, rel, f)
            if f.endswith(".md"):
                with open(s, encoding="utf-8") as fh:
                    t = fh.read()
                t = repair(t, dp, summary=(rel == "." and f == "SUMMARY.md"))
                with open(d, "w", encoding="utf-8") as fh:
                    fh.write(t)
                n += 1
            else:
                shutil.copy2(s, d)
    shutil.rmtree(dst, ignore_errors=True)
    os.rename(tmp, dst)
    print("%s: %d markdown files" % (os.path.basename(out), n))


if __name__ == "__main__":
    main()
