"""Independent audit of the frozen `docker` set against docs.docker.com.

Ground truth (fixtures/audit_docker/, extracted from the upstream HTML with bs4,
2026-11-30, not from the builders' tools):
  inventory.txt      every sitemap URL of the CLI reference (docker, dockerd,
                     sbx), the Compose file reference, Engine networking and
                     the Dockerfile reference (603 pages)
  cli_commands.json  per CLI page: its h1 command and its "Aliases" row
  compose_keys.json  per Compose page: every attribute named by a code heading
                     ("device_read_bps, device_write_bps" counts as two)
  dockerfile.json    the instructions (h2) and parser directives (h3)
  headings.json      the heading tree of 10 key pages
  code_blocks.json   50 <pre> blocks (first/middle/last of each key page),
                     byte-exact, with the upstream language class

Tests named test_dN_* encode a defect from scratchpad/audits/docker.md and
fail until it is fixed. Offline; skipped when the set is not on disk.
"""
import hashlib
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "audit_docker")
DOCS = os.path.abspath(os.path.join(HERE, "..", "..", "docs"))
SET = os.path.join(DOCS, "docker")
BASE = "https://docs.docker.com"


def cache_file(url, ext=".txt"):
    for u in (url, url.split("#")[0]):
        p = os.path.join(DOCS, ".webcache", hashlib.sha256(u.encode()).hexdigest() + ext)
        if os.path.exists(p):
            return p
    return None


_PAGES = {}


def page(url):
    if url not in _PAGES:
        p = cache_file(url)
        _PAGES[url] = open(p, encoding="utf-8").read() if p else None
    return _PAGES[url]


def unquote(md):
    """Lines without their blockquote/callout prefix and list indentation is kept."""
    return "\n".join(re.sub(r"^(?:> ?)+", "", l) for l in md.split("\n"))


FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*(\S*)\s*$")


def fences(md):
    out, lines, i = [], unquote(md).split("\n"), 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if m:
            ind, f, lang = m.groups()
            body = []
            i += 1
            while i < len(lines) and not (lines[i].strip().startswith(f) and lines[i].strip().strip(f[0]) == ""):
                b = lines[i]
                if ind and b.startswith(ind):
                    b = b[len(ind):]
                elif ind:
                    b = b.lstrip(" ") if not b.strip() else b
                body.append(b)
                i += 1
            out.append((lang, "\n".join(body)))
        i += 1
    return out


def headings(md):
    out, inf = [], False
    for l in unquote(md).split("\n"):
        if FENCE.match(l):
            inf = not inf
            continue
        if inf:
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", l)
        if m:
            out.append((len(m.group(1)), m.group(2)))
    return out


def norm_h(t):
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[`*\\]", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def strip_md(s):
    return re.sub(r"[`*\\]", "", s)


def index_rows():
    return [l.rstrip("\n").split("\t") for l in open(os.path.join(SET, "index.tsv"), encoding="utf-8") if l.strip()]


def symbols():
    out = []
    for l in open(os.path.join(SET, "symbols.tsv"), encoding="utf-8"):
        p = l.rstrip("\n").split("\t")
        if len(p) >= 4:
            out.append((p[0], p[1], p[2], int(p[3])))
    return out


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return json.load(fh) if name.endswith(".json") else [l.strip() for l in fh if l.strip()]


@unittest.skipUnless(os.path.exists(os.path.join(SET, "index.tsv")), "docker set not on disk")
class DockerAudit(unittest.TestCase):

    # ── inventory ─────────────────────────────────────────────────────────
    def test_inventory_every_upstream_page(self):
        urls = {r[2] for r in index_rows()}
        missing = [u for u in load("inventory.txt") if u not in urls]
        self.assertEqual(missing, [], "%d upstream pages missing" % len(missing))

    def test_inventory_no_duplicates_and_every_row_has_a_page(self):
        rows = index_rows()
        urls = [r[2] for r in rows]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertEqual([u for u in urls if not cache_file(u)], [])

    def test_categories(self):
        cats = []
        for r in index_rows():
            if r[0] not in cats:
                cats.append(r[0])
        for c in ("Dockerfile reference", "CLI reference", "Compose file reference", "Networking"):
            self.assertIn(c, cats)
        cli = sum(1 for r in index_rows() if r[0] == "CLI reference")
        self.assertGreaterEqual(cli, 567)

    # ── content ───────────────────────────────────────────────────────────
    def test_code_blocks_byte_exact(self):
        bad = []
        for c in load("code_blocks.json"):
            md = page(c["url"])
            self.assertIsNotNone(md, c["url"])
            got = [b.strip("\n") for _, b in fences(md)]
            want = c["code"]
            if want not in got and [x.rstrip() for x in want.split("\n")] not in [[x.rstrip() for x in g.split("\n")] for g in got]:
                bad.append("%s #%d: %r" % (c["url"][len(BASE):], c["i"], want[:60]))
        self.assertEqual(bad, [])

    def test_code_block_languages_known_ones(self):
        """Upstream language-X blocks keep a language (hcl excepted: d4)."""
        bad = []
        for c in load("code_blocks.json"):
            if not c["lang"] or c["lang"] == "hcl":
                continue
            for lang, body in fences(page(c["url"])):
                if body.strip("\n") == c["code"] and lang == "":
                    bad.append((c["url"][len(BASE):], c["i"], c["lang"]))
        self.assertEqual(bad, [])

    def test_d4_hcl_blocks_keep_their_language(self):
        bad = []
        for c in load("code_blocks.json"):
            if c["lang"] != "hcl":
                continue
            for lang, body in fences(page(c["url"])):
                if body.strip("\n") == c["code"] and lang not in ("hcl", "terraform"):
                    bad.append((c["url"][len(BASE):], c["i"], lang))
        self.assertEqual(bad, [], "upstream language-hcl blocks are bare fences")

    def test_headings_key_pages(self):
        for url, want in load("headings.json").items():
            got = headings(page(url))
            gi = 0
            missing = []
            for lvl, text in want:
                k = norm_h(text)
                j = gi
                while j < len(got) and not (norm_h(got[j][1]) == k and got[j][0] == lvl):
                    j += 1
                if j == len(got):
                    missing.append((lvl, text))
                else:
                    gi = j + 1
            self.assertEqual(missing, [], url)

    def test_no_raw_html_or_entities_outside_code(self):
        bad = []
        for r in index_rows():
            inf = False
            for l in unquote(page(r[2])).split("\n"):
                if FENCE.match(l):
                    inf = not inf
                    continue
                if inf:
                    continue
                s = re.sub(r"`[^`]*`", "", l)
                if re.search(r"</?(div|span|p|br|img|table|td|tr|pre|code|svg|button)\b[^>]*>|&(?:[a-z]+|#\d+);|�", s):
                    bad.append((r[2], s[:80]))
        self.assertEqual(bad, [])

    def test_anchor_links_resolve(self):
        rows = index_rows()
        inset = {r[2] for r in rows}
        bad = []
        anc = {}
        for r in rows:
            for m in re.finditer(r"\]\((https?://[^)\s]+|#[^)\s]+)\)", page(r[2])):
                t = m.group(1)
                if t.startswith("#"):
                    t = r[2] + t
                b, _, frag = t.partition("#")
                if b not in inset or not frag:
                    continue
                if b not in anc:
                    p = cache_file(b, ".anc")
                    anc[b] = {l.split("\t")[0] for l in open(p, encoding="utf-8")} if p else set()
                if frag not in anc[b]:
                    bad.append((r[2], t))
        self.assertEqual(bad, [])

    def test_d3_every_page_starts_with_its_title(self):
        """Ruling 9: the h1 sits outside article.prose; every page must open with `# title`."""
        bad = [r[2][len(BASE):] if r[2].startswith(BASE) else r[2]
               for r in index_rows() if not page(r[2]).startswith("# ")]
        self.assertEqual(bad, [], "%d pages without a title heading" % len(bad))

    # ── API / symbol index ────────────────────────────────────────────────
    def test_cli_commands_and_aliases_are_symbols(self):
        have = {}
        for n, k, u, ln in symbols():
            have.setdefault(n, set()).add(u)
        miss = []
        for u, v in load("cli_commands.json").items():
            for n in [v["h1"]] + v["aliases"]:
                if n not in have:
                    miss.append((n, u))
        self.assertEqual(miss, [])

    def test_d2_cli_symbol_lands_on_a_line_showing_the_command(self):
        bad = []
        cli = load("cli_commands.json")
        for n, k, u, ln in symbols():
            if k != "docker:command" or u not in cli or n != cli[u]["h1"]:
                continue
            lines = page(u).split("\n")
            if not (0 < ln <= len(lines) and n in strip_md(lines[ln - 1])):
                bad.append((n, ln))
        self.assertEqual(bad, [], "%d commands land on a line without the command" % len(bad))

    def test_every_symbol_landing_line(self):
        """Non-CLI symbols (instructions, Compose keys) land on a line naming them."""
        bad = []
        for n, k, u, ln in symbols():
            if k == "docker:command":
                continue
            lines = page(u).split("\n")
            if not (0 < ln <= len(lines) and n in strip_md(lines[ln - 1])):
                bad.append((n, k, u, ln))
        self.assertEqual(bad, [])

    def test_d1_compose_keys_all_symbols(self):
        have = {(n, u) for n, k, u, ln in symbols() if k == "compose:key"}
        miss = [(n, u[len(BASE):]) for u, ks in load("compose_keys.json").items() for n in ks if (n, u) not in have]
        self.assertEqual(miss, [], "Compose attributes without a symbol (comma-joined headings)")

    def test_compose_symbol_count(self):
        n = sum(1 for s in symbols() if s[1] == "compose:key")
        self.assertGreaterEqual(n, 184)

    def test_d5_dockerfile_instructions_all_symbols(self):
        want = load("dockerfile.json")["instructions"]
        have = {n for n, k, u, ln in symbols() if k == "docker:instruction"}
        self.assertEqual(sorted(set(want) - have), [], "MAINTAINER (deprecated) has an h2 upstream")

    def test_d6_dockerfile_parser_directives_are_symbols(self):
        want = load("dockerfile.json")["parser_directives"]
        have = {n.lower() for n, k, u, ln in symbols() if u == BASE + "/reference/dockerfile/"}
        self.assertEqual(sorted(set(want) - have), [])

    # ── scope ─────────────────────────────────────────────────────────────
    def test_d7_scope_compose_howtos_and_build_guides(self):
        """The Compose how-tos and Build 'Building' guides are what a developer
        writing a Dockerfile/compose.yaml needs next to the reference."""
        urls = {r[2] for r in index_rows()}
        want = [BASE + p for p in (
            "/build/building/multi-stage/", "/build/building/secrets/", "/build/building/variables/",
            "/build/building/multi-platform/", "/compose/how-tos/environment-variables/variable-interpolation/",
            "/compose/how-tos/multiple-compose-files/merge/", "/compose/how-tos/startup-order/",
            "/compose/how-tos/profiles/", "/compose/how-tos/networking/", "/engine/storage/volumes/",
            "/engine/storage/bind-mounts/")]
        self.assertEqual([u for u in want if u not in urls], [])


if __name__ == "__main__":
    unittest.main()
