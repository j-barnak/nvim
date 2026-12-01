"""SDL3 oracle: every public name of the SDL3 headers at the release the
sdlwiki on disk documents (the newest SDL3 tag: see TAG). The wiki is
generated from the headers' doc comments; documented = the wiki has a page
named after it (need=def) or names it (need=mention); source-only = only the
header has it (header:line).
A name with its own wiki page must also be the first :DocsFile row
(row["file"] = "<name>.md").
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "sdl3"
SCOPE = "sdl3"
TAG = "release-3.4.20"
HEADERS = ("include/SDL3/*.h",)
SKIP = r"SDL_(test|oldnames|begin_code|close_code|egl|opengl|opengles|opengles2|vulkan|revision|copying|name|config|main_impl|intrin|platform_defines)"
WIKI = os.path.join(R.DATA, "sdl3", "master", "SDL3")


def version():
    return TAG


def tree():
    return R.tree_at("sdl3", "https://github.com/libsdl-org/SDL", TAG, ["/include/"])


def extract(tree):
    rows = R.header_rows(tree, HEADERS, prefix=r"(SDL_|SDLK_|KMOD_|AUDIO_|SDL[A-Z])", skip=SKIP)
    pages = {f[:-3] for f in os.listdir(WIKI)} if os.path.isdir(WIKI) else set()
    words = set()
    for f in os.listdir(WIKI) if os.path.isdir(WIKI) else ():
        if f.endswith(".md"):
            words.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", open(os.path.join(WIKI, f), encoding="utf-8",
                                                                     errors="replace").read()))
    # The wiki IS the SDL documentation (generated from the header doc
    # comments by SDL's wikiheaders bridge, which gives functions, types and
    # documented macros pages and lists enum values on their enum's page):
    # documented = a page of its own (need=def, the first :DocsFile row) or
    # named by the wiki (need=mention); a header doc comment the wiki never
    # picked up is source-only (where = header:line).
    for r in rows:
        hdr = r["cls"] == "documented"
        if r["name"] in pages:
            r.update(cls="documented", need="def", file=r["name"] + ".md", evidence="wiki page %s.md" % r["name"])
        elif r["name"] in words:
            r.update(cls="documented", need="mention", evidence="named by the wiki")
        else:
            r.update(cls="source-only", evidence="header doc comment only" if hdr else "")
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return r"/%s\.md(\t|$)" % re.escape(row["name"]) if row.get("file") else None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
