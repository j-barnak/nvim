#!/usr/bin/env python3
"""Per-entry audit of the :Docs viewer: every root entry, through the real code.

    docs_entries_audit.py [--fast] [--entry KEY ...] [--json OUT] [--md OUT]
                          [--jobs N] [--clone] [--reuse DIR] [--work DIR]

Interface (stable; used by Resources/tools/docscheck.py for :DocsCheck):
  --entry KEY   audit only these entries (repeatable). KEY is a :Docs provider
                key (`kernel`, `bcc`, `man2`, ...) or `books/<title>` for one
                book of the Books menu. Default: every root entry plus every
                book (the `books` launcher itself is replaced by its books;
                `update` is never run: it would pull and rebuild everything).
  --fast        one page per page list, search probes on one page per scope,
                at most 6 pages per entry.
  --json OUT    one record per entry: {key, name, kind, status, pages,
                counts: {formatting, search, preview, links, toc}, examples:
                {class: [str, ...]}, versions: [{version, status, pages}],
                not_downloaded: [str], notes: [str]}; plus "totals" and
                "root_causes".
  --md OUT      the human report (default: scratchpad reports/ENTRIES.md when
                run by hand; nothing when --json is given without --md).
  --jobs N      parallel nvim processes (default 4; keep the load moderate).
  --clone       let a provider do its first-open git clone of a SMALL repo
                (newest version only; kernel/LLVM-size trees are always
                refused). Without it nothing is downloaded at all.
  --reuse DIR   analyse an earlier run's dumps in DIR instead of running nvim.
  --work DIR    where the dumps go (default: a temporary directory).
Exit status: 0 when every checked entry is OK or NOT DOWNLOADED, 1 otherwise,
2 on a usage error.
Environment: NVIM_DOCS_FROZEN / NVIM_DOCS_DATA, when set, are passed to the
dump tool (Resources/tools/docs_dump.lua), which reads its own paths from
them. NOTE: lua/config/docs.lua itself still takes its roots from
stdpath("config")/Resources/docs and stdpath("data")/docs; a test library is
only fully honoured once docs.lua reads the same variables.

How it works: Resources/tools/docs_dump.lua (nvim --headless -l) walks each
entry's pickers non-interactively (fzf-lua's launchers replaced by a
recorder), opens sample pages through the provider's own actions, and dumps
what the viewer shows plus the results of gd / <leader>fs / preview / search
probes. This script lints the dumped pages (docs_lint.lint_text,
tests/util.universal_problems, page-level checks) and classifies every
result into defects.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
import docs_lint  # noqa: E402

try:
    import util as tutil  # noqa: E402  (tests/util.py: universal_problems)
except Exception:  # pragma: no cover - util imports docsbuild
    tutil = None

DUMP = os.path.join(HERE, "docs_dump.lua")
SCRATCH_REPORT = "/tmp/claude-1000/-home-jared--config-nvim/d8d8ee9e-3384-44e1-9293-0c6e8c88c297/scratchpad/reports/ENTRIES.md"

# docs_lint categories a reader SEES (escapes are concealed by the viewer,
# ruling 13; layout categories such as blank runs are not visible defects).
VISIBLE = ["link_title", "bracket_link", "permalink", "entity", "lone_nbsp", "raw_html", "pandoc_attr",
           "rst_role", "rst_other", "bare_version", "sig_not_heading", "chrome", "zero_width", "nul",
           "data_image", "sup_residue", "liquid", "mustache", "raw_block_html", "code_link", "ligature",
           "missing_image"]
ERROR_RX = re.compile(r"^(No manual entry|curl: \(\d+\)|Traceback \(most recent|pandoc: |.*404 Not Found|Just a moment"
                      r"|Access Denied|BLOCKED by docs_dump|error: |fatal: |No Python documentation found)", re.I)
RST_RX = [
    ("rst interpreted-text residue", re.compile(r"\{\.interpreted-text|role=\"\w+\"")),
    ("rst role", re.compile(r"(?<![\w`]):(?:ref|doc|term|func|class|meth|mod|attr|data|c:\w+|cpp:\w+|option|envvar|samp|kbd|file|program|command|manpage|abbr|menuselection|guilabel|py:\w+):`")),
    ("rst directive", re.compile(r"^\s*\.\. [\w:-]+::")),
    ("rst substitution", re.compile(r"(?<![\w|])\|[a-z][\w-]{2,}\|(?!\w)")),
    ("rst ~/! role target", re.compile(r"`[~!][A-Za-z_][\w.]*`")),
    ("rst field list", re.compile(r"^:(?:param|type|returns?|rtype|raises)\b[^:]*:")),
]
PDF_RX = [
    ("form feed", re.compile("\f")),
    ("(cid:N) glyph", re.compile(r"\(cid:\d+\)")),
    ("replacement char", re.compile("\ufffd")),
    ("ligature", re.compile("[\ufb00-\ufb06]")),
]
BAD_GD = {"NOT_FOUND", "OPENED_ANCHOR_NOT_FOUND", "OPENED_ANCHOR_WRONG_LINE", "ANCHOR_NOT_FOUND", "CACHED_NOT_OPENED",
          "NO_GD", "NOTHING", "ERROR", "LANDED_BLANK", "NO_MOVE", "OPENED_UNEXPECTED", "ESCAPES"}


def env():
    e = dict(os.environ)
    return e


def run_nvim(args, timeout):
    try:
        p = subprocess.run(["nvim", "--headless", "-l", DUMP] + args, cwd=CONFIG, env=env(),
                           capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def slug(s):
    return re.sub(r"[^\w\-.]+", "_", s)[:80]


def roots(work):
    out = os.path.join(work, "roots.json")
    if not os.path.exists(out):
        run_nvim(["roots", out], 300)
    d = json.load(open(out))
    entries = []
    for r in d["roots"]:
        if r["key"] == "books":
            entries += [("books/" + t, t) for t in d["books"]]
        else:
            entries.append((r["key"], r["name"]))
    return entries


def walk(key, work, fast, clone):
    args = ["walk", key, work]
    if fast:
        args += ["--pages", "1", "--probe-pages", "1", "--max-pages", "6", "--budget", "240"]
    if clone:
        args.append("--clone")
    code, out, err = run_nvim(args, 2400)
    f = os.path.join(work, slug(key) + ".json")
    if os.path.exists(f):
        try:
            return json.load(open(f, encoding="utf-8", errors="replace"))
        except ValueError:
            pass
    return {"entry": key, "errors": [{"err": "dump failed (exit %s): %s" % (code, err.strip()[-400:])}], "pages": [], "pickers": []}


# ── analysis ────────────────────────────────────────────────────────────────
def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def page_kind(pg):
    src, ft = pg.get("src") or "", pg.get("ft")
    if ft == "man":
        return "man page"
    if "/.webcache/" in src:
        return "frozen web" if "/Resources/docs/" in src else "on-demand web"
    if "/site/" in src:
        return "built site"
    if "/books/" in src or "/Resources/docs/rust/" in src:
        return "chapter book"
    if "/docs/std/" in src:
        return "PDF spec"
    if src.endswith(".rst"):
        return "git clone (RST)"
    if src:
        return "git clone (%s)" % (os.path.splitext(src)[1].lstrip(".") or "file")
    return "live render (%s)" % ft


def line_of(text, n):
    lines = text.split("\n")
    return lines[n - 1][:140] if 0 < n <= len(lines) else ""


def analyse_page(pg, work):
    """-> {class: [example strings]} for one dumped page."""
    d = collections.defaultdict(list)
    shown = read(os.path.join(work, "pages", pg["id"] + ".md"))
    src = read(os.path.join(work, "pages", pg["id"] + ".src.md"))
    name = (pg.get("title") or pg["id"])[:50]
    ft = pg.get("ft")
    nonblank = [l for l in shown.split("\n") if l.strip()]

    def ex(cls, line, text, what):
        d[cls].append("%s:%s %s: %s" % (name, line, what, text.strip()[:110]))

    if len(nonblank) < 3:
        ex("formatting", 1, shown[:100], "empty/near-empty page")
    for i, l in enumerate(nonblank[:6], 1):
        if ERROR_RX.match(l.strip()):
            ex("formatting", i, l, "error message instead of content")
    if ft == "markdown":
        if pg.get("conceallevel") not in (2, 3):
            ex("formatting", 0, "conceallevel=%s" % pg.get("conceallevel"), "markup not concealed")
        # (no render-markdown check: the owner removed the plugin; a docs
        # buffer is plain markdown with treesitter and conceallevel=2)
        counts, _esc, where = docs_lint.lint_text(src, os.path.join(work, "pages", pg["id"] + ".src.md"))
        for cat in VISIBLE:
            if counts.get(cat):
                for ln in where.get(cat, [])[:2]:
                    ex("formatting", ln, line_of(src, ln), "lint " + cat + " (x%d)" % counts[cat])
        if tutil:
            seen = set()
            for n, what, line in tutil.universal_problems(src):
                if what not in seen:
                    seen.add(what)
                    ex("formatting", n, line, "universal: " + what)
        if (pg.get("src") or "").endswith(".rst") or "git clone" in page_kind(pg):
            in_fence = False
            hits = collections.Counter()
            for n, l in enumerate(shown.split("\n"), 1):
                if l.lstrip().startswith(("```", "~~~")):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for what, rx in RST_RX:
                    if rx.search(l):
                        hits[what] += 1
                        if hits[what] <= 2:
                            ex("formatting", n, l, what)
    elif ft == "man":
        if "\b" in shown or "\x1b[" in shown:
            ex("formatting", 0, repr(shown[:60]), "overstrike/escape sequences in man page")
        if pg.get("conceallevel") not in (0, None):
            ex("formatting", 0, str(pg.get("conceallevel")), "man page concealed")
    else:
        if (pg.get("src") or "").endswith(".txt") or ft == "text":
            for what, rx in PDF_RX:
                m = rx.search(shown)
                if m:
                    n = shown[:m.start()].count("\n") + 1
                    ex("formatting", n, line_of(shown, n), "pdf text: " + what)
            hy = re.findall(r"[a-z]{3,}-\n\s*[a-z]{3,}", shown)
            if len(hy) > 5:
                ex("formatting", 0, hy[0].replace("\n", "⏎"), "pdf text: %d words hyphen-split across lines" % len(hy))
    # toc
    toc = pg.get("toc") or {}
    r = toc.get("result")
    if r == "ERROR":
        ex("toc", 0, toc.get("err", ""), "<leader>fs fails")
    elif r == "NONE" and (ft == "markdown" and re.search(r"(?m)^#{1,6} ", shown)):
        ex("toc", 0, toc.get("notes", ""), "<leader>fs lists nothing on a page with headings")
    elif r in ("JUMP_WRONG", "CODE_AS_HEADING"):
        ex("toc", toc.get("jump_line", 0), toc.get("jump_text", ""), "<leader>fs " + r.lower())
    elif r == "NO_MAP":
        ex("toc", 0, "", "<leader>fs not mapped")
    # links
    for g in pg.get("gd") or []:
        if g.get("result") == "NOTHING" and "no local copy" in (g.get("notes") or ""):
            continue  # a relative link on a page rendered without a directory (after the gd patch)
        if g.get("result") == "NO_MOVE" and (g.get("cursor_text") or "").startswith("#"):
            continue  # a heading's link to itself: already there
        if g.get("result") in BAD_GD:
            ex("links", g.get("line", 0), "%s -> %s %s" % (g.get("text", ""), g.get("dest", ""), g.get("notes") or g.get("cursor_text") or g.get("detail") or ""),
               "gd %s (%s)" % (g.get("result"), g.get("kind")))
    mg = pg.get("man_gd")
    if mg and "No man page for" in (mg.get("notes") or ""):
        mg = None  # the word has no page on this machine: the right answer
    if mg and (mg.get("result") not in ("OPENED", "NO_XREF") or (mg.get("result") == "OPENED" and mg.get("ft") != "man")):
        ex("links", mg.get("line", 0), "%s %s" % (mg.get("word", ""), mg.get("notes", "")), "man gd " + str(mg.get("result")) + " ft=" + str(mg.get("ft")))
    # preview
    pv = pg.get("preview") or {}
    if pv.get("result") in ("DIFFERS", "ERROR", "NOT_IN_DOCSFILE", "NO_PREVIEWER"):
        df = pv.get("diff") or {}
        ex("preview", df.get("line", 0), "preview=%r page=%r" % ((df.get("preview") or "")[:60], (df.get("page") or "")[:60]) if df else (pv.get("err") or ""),
           ":DocsFile preview %s (%s)" % (pv["result"], pv.get("kind", "")))
    ppv = pg.get("picker_preview") or {}
    if ppv.get("result") == "DIFFERS":
        df = ppv.get("diff") or {}
        ex("preview", df.get("line", 0), "preview=%r page=%r" % ((df.get("preview") or "")[:60], (df.get("page") or "")[:60]),
           "picker preview shows the raw file" if ppv.get("kind") == "raw-file" else "picker preview differs from the page (%s)" % ppv.get("kind"))
    # search
    if not pg.get("src") and ft in ("man", "markdown", "text"):
        ex("search", 0, "rendered on the fly (%s)" % ft, ":DocsFile cannot list this page (no stored file)")
    for p in pg.get("probes") or []:
        res = p.get("result")
        if res in ("MISS", "RG_ERROR", "NO_PICKER"):
            ex("search", p.get("line") or 0, "%r (%d hits%s)" % (p.get("q"), p.get("hits", 0), "; " + p["err"] if p.get("err") else ""),
               "probe %s %s" % (p.get("kind"), res))
        elif res == "FOUND":
            if p.get("open"):
                ex("search", 0, "%r %s" % (p.get("q"), p["open"]), "hit does not open")
            elif p.get("landed_near") is False and p.get("kind") in ("heading", "identifier", "phrase-mid-paragraph", "phrase-over-break") \
                    and p.get("q", "").lower() not in (p.get("open_text") or "").replace("\\", "").lower() \
                    and " ".join(p.get("q", "").split()[:2]).lower() not in (p.get("open_text") or "").replace("\\", "").lower():
                ex("search", p.get("open_line", 0), "%r landed on %r" % (p.get("q"), p.get("open_text", "")[:80]), "hit opens on the wrong line")
            if p.get("preview_same") is False:
                ex("preview", p.get("open_line", 0), "preview=%r page=%r" % ((p.get("preview_ctx") or [""] * 3)[2][:60], (p.get("page_ctx") or [""] * 3)[2][:60]),
                   ":DocsGrep preview differs from the page around the hit")
            if p.get("open_ft_differs"):
                ex("search", p.get("open_line", 0), "%r: %s, entry %r" % (p.get("q"), p["open_ft_differs"], (p.get("entry") or "")[:70]),
                   "hit opens the page as another filetype")
            if p.get("cmd_same") is False:
                ex("search", 0, p.get("q", ""), "picker command differs from _grep_cmd")
    return d


def picker_scopes(rec):
    """[(scope, [paths])]: each page list's rows, with the docs_dir of the
    pages opened from it (that is the scope :DocsFile uses there)."""
    out = collections.defaultdict(set)
    pages = rec.get("pages") or []
    for p in rec.get("pickers") or []:
        if not p.get("paths"):
            continue
        r = p.get("route") or []
        scope = None
        for pg in pages:
            pr = pg.get("route") or []
            if pr[:len(r)] == r and len(pr) == len(r) + 1 and pg.get("dir"):
                scope = pg["dir"]
                break
        if scope:
            out[scope].update(p["paths"])
    return out


def docsfile_checks(recs, work, jobs):
    tasks = []
    for k, rec in recs.items():
        for scope, paths in picker_scopes(rec).items():
            # :DocsFile lists documents; images and binaries a raw-tree
            # picker also shows are excluded from it on purpose (FILE_SKIP)
            paths = [x for x in paths if not re.search(r"\.(png|jpe?g|gif|svg|ico|bmp|webp|pdf|ps|eps|dia|odg|xcf|zip|gz|xz|bz2|tar|tgz|woff2?|ttf|otf|so|o|a|bin|pyc|db|lock|anc|tsv|inv)$", x, re.I)]
            if paths:
                tasks.append((k, scope, sorted(paths)))

    def one(t):
        k, scope, paths = t
        tag = slug(k) + "__" + str(abs(hash(scope)) % 10**8)
        pf = os.path.join(work, "df_" + tag + ".txt")
        of = os.path.join(work, "df_" + tag + ".json")
        with open(pf, "w") as fh:
            fh.write("\n".join(paths) + "\n")
        run_nvim(["docsfile", scope, pf, of], 600)
        try:
            d = json.load(open(of, encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            return k, None
        return k, {"scope": scope, "checked": len(paths), "entries": d.get("entries"), "missing_n": len(d.get("missing") or []),
                   "missing": (d.get("missing") or [])[:8]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(jobs, 4))) as ex:
        for k, r in ex.map(one, tasks):
            if r:
                recs[k].setdefault("docsfile2", []).append(r)


def version_of(pg, vrows):
    for i, r in enumerate(pg.get("route") or []):
        if (i, r) in vrows:
            return r
    return None


def analyse(rec, work):
    pages = rec.get("pages") or []
    pickers = rec.get("pickers") or []
    vrows = set()
    not_dl = []
    silent = []
    for p in pickers:
        if p.get("version"):
            depth = len(p.get("route") or [])
            for c in p.get("chosen") or []:
                vrows.add((depth, c["row"]))
        for c in p.get("chosen") or []:
            o = c.get("outcome", "")
            if o.startswith("BLOCKED"):
                not_dl.append("%s: %s" % (" > ".join((p.get("route") or [])[1:] + [c["row"]]), o[8:]))
            elif o.startswith("nothing") and "no published" in o:
                not_dl.append("%s: %s" % (c["row"], o[9:]))
            elif (o == "nothing" or o.startswith("ERROR")) and not (p.get("previewer") == "docs" and c is not (p.get("chosen") or [None])[0]):
                # (rows after the first of a :DocsSymbol/:DocsFile picker are
                # not judged: the dump's own searches in between replace the
                # shared grep_entry_map those rows are looked up in)
                silent.append("%s > %s: %s" % (p.get("prompt"), c["row"], "opens nothing (no page, no message)" if o == "nothing" else o))
    examples = collections.defaultdict(list)
    counts = collections.Counter()
    per_version = collections.OrderedDict()
    for pg in pages:
        res = analyse_page(pg, work)
        v = version_of(pg, vrows)
        pv = per_version.setdefault(v, {"pages": 0, "defects": 0})
        pv["pages"] += 1
        for cls, exs in res.items():
            counts[cls] += len(exs)
            pv["defects"] += len(exs)
            examples[cls].extend(exs)
    # :DocsFile coverage (per picker scope, computed by docsfile_checks)
    for dfr in rec.get("docsfile2") or []:
        if dfr.get("missing_n"):
            counts["search"] += dfr["missing_n"]
            examples["search"].append(":DocsFile (%s) lacks %d of %d pages, e.g. %s" % (
                dfr["scope"].replace(os.path.expanduser("~"), "~"), dfr["missing_n"], dfr["checked"],
                ", ".join(m.replace(os.path.expanduser("~"), "~") for m in dfr["missing"][:2])))
    for x in silent:
        counts["broken"] += 1
        examples["broken"].append(x)
    errors = rec.get("errors") or []
    for e in errors:
        counts["broken"] += 1
        examples["broken"].append("%s: %s" % (" > ".join(e.get("route") or []), e.get("err", "")[:200]))
    # pickers whose rows are not cached / cannot be told apart
    for p in pickers:
        if p.get("dups") and p["dups"] >= 2 and p.get("kind") == "exec" and not p.get("repeat_of") \
                and (p.get("first") or "").count("\t") < 2:  # rows of 3+ columns show another column (--with-nth)
            counts["formatting"] += 1
            examples["formatting"].append("picker %r: %d of %d rows repeat another row's label, e.g. %s" % (
                p.get("prompt"), p["dups"], p["n"], (p.get("dup_examples") or "")[:100]))
        if p.get("not_cached"):
            examples["notes"].append("%s: %d index rows have no cached page" % (p.get("prompt"), p["not_cached"]))
    kinds = collections.Counter(page_kind(p) for p in pages)
    kind = ", ".join(k for k, _ in kinds.most_common(2)) if kinds else ""
    warn = [n["msg"] for n in rec.get("notes") or [] if n.get("level", 0) >= 3]
    if rec.get("skipped"):
        status = "NOT RUN"
    elif rec.get("entry") == "list" and pickers and pickers[0].get("n"):
        status = "OK"  # the source list itself; every row is audited as its own entry
    elif not pages and rec.get("src_opens") is not None and all(
            c.get("outcome", "").startswith("skipped") for p in pickers for c in (p.get("chosen") or [])
            if not p.get("version")) and any(c.get("outcome", "").startswith("skipped") for p in pickers for c in (p.get("chosen") or [])):
        status = "SOURCE ONLY"
    elif not pages:
        blocked = rec.get("blocked") or []
        if counts["broken"]:
            status = "BROKEN"
        elif not_dl or blocked:
            status = "NOT DOWNLOADED"
        else:
            status = "BROKEN"
            if not errors:
                examples["broken"].append("no page reachable; notes: " + " | ".join(warn[:3] or [n["msg"] for n in rec.get("notes", [])][:3]))
                counts["broken"] += 1
    else:
        status = "DEFECTS" if any(counts[c] for c in ("formatting", "search", "preview", "links", "toc", "broken")) else "OK"
    if not kind:
        kind = "launcher" if rec.get("pickers") else "?"
        bl = " ".join(b.get("why", "") for b in rec.get("blocked") or [])
        if "clone" in bl or "version not downloaded" in bl:
            kind = "git clone (not on disk)"
        elif "site" in bl:
            kind = "built site (not on disk)"
    versions = [{"version": v or "-", "pages": x["pages"], "defects": x["defects"]} for v, x in per_version.items()]
    prev_kinds = collections.Counter(p.get("previewer") for p in pickers if p.get("kind") == "exec")
    return {
        "key": rec.get("entry"), "name": rec.get("name"), "kind": kind, "status": status, "pages": len(pages),
        "counts": {c: counts[c] for c in ("formatting", "search", "preview", "links", "toc", "broken")},
        "examples": {c: v for c, v in examples.items()}, "versions": versions, "not_downloaded": not_dl[:12],
        "notes": warn[:8], "picker_previews": dict(prev_kinds), "seconds": rec.get("seconds"),
    }


# Every defect class -> its root cause and the code responsible.
CAUSES = [
    (r"<leader>fs fails", "docs_toc (docs.lua:145) calls docs_fzf_exec before that local is declared (docs.lua:248), so it resolves to a nil global: every TOC with at least one heading throws"),
    (r"probe phrase-over-(link|emphasis) MISS", "literal_pattern (docs.lua ~1707): a query typed as displayed does not match text whose source carries link markup [text](url) or **emphasis** between the words"),
    (r":DocsFile preview DIFFERS \(raw-file\)", "DocsGrepPreviewer:parse_entry (docs.lua ~1866) renders only webcache/.md entries; .rst/.html/.xml (pandoc-converted on open) preview as raw source"),
    (r"picker preview shows the raw file", "pick_files (docs.lua ~2577) uses fzf-lua's previewer=\"builtin\" (the raw file), not the docs previewer"),
    (r":DocsFile preview DIFFERS \(docs\)", "M._preview_lines (docs.lua ~765) skips strip_frontmatter / uses another dir than open_file / M._page"),
    (r"gd NO_GD", "render_lines (docs.lua ~704) maps gd/<CR> only when `dir` is given: render_shell / Hoogle markdown pages show underlined links that cannot be followed"),
    (r"gd OPENED_ANCHOR_WRONG_LINE|gd OPENED_ANCHOR_NOT_FOUND|gd ANCHOR_NOT_FOUND", "anchors: the page's .anc lacks the id (build tool) or M._goto_anchor's heading-slug fallback differs from the generator's slugs"),
    (r"gd NOT_FOUND", "link destinations the converter wrote without a page/fragment shape (build tool), or follow_link's resolution (docs.lua ~1143)"),
    (r"render-markdown not drawing", "render_lines: render-markdown not attached/enabled for the viewer buffer"),
    (r"lint |universal:", "page content: converter (webextract.py / mdnorm.py / docsbuild.py recipes) for frozen sets and sites"),
    (r"rst ", "open_file (docs.lua ~1110) runs plain `pandoc -f rst` on Sphinx sources: roles/directives Sphinx defines are not RST pandoc knows"),
    (r":DocsFile .* lacks", "docs_file / grep_search_paths scope resolution (docs.lua ~1594/2136)"),
    (r"hit opens on the wrong line", "jump_to_match (docs.lua ~428) / grep_transform: hit line vs rendered line"),
    (r"hit opens the page as another filetype", "grep_transform / docs_grep_open (docs.lua ~1921/1810): a hit in a render_shell cache file (data_root/.webcache[/local]/<sha>.txt: man, OCaml, crate docs, Multiboot, GNU Make) has no title (raw path shown) and opens through open_file as plain text"),
    (r":DocsFile cannot list this page", "docs_file (docs.lua ~2136): pages rendered by render_shell / render_lines (man, pydoc, binutils, OCaml, crates, Hoogle, GCC, Multiboot, Make) are cached under data_root/.webcache or not at all; :DocsFile lists neither"),
    (r"man gd", "render_lines man gd (docs.lua ~675)"),
    (r"pdf text", "PDF splitter (Resources/tools/pdf_build.sh / pdf2md.py)"),
    (r"rows repeat another row's label", "index titles: the set's index.tsv (or site index) gives several pages the same title, so the picker rows are indistinguishable (build tool: docsbuild.py index/site title extraction)"),
    (r"opens nothing", "picker action that silently does nothing (see the example: LKL articles' row pattern, symbol rows whose page is missing)"),
    (r"empty|error message", "provider render path (render_shell / provider)"),
]


def root_causes(results):
    agg = collections.OrderedDict()
    for rx, cause in CAUSES:
        agg[cause] = {"rx": re.compile(rx), "entries": set(), "n": 0, "example": None}
    other = collections.defaultdict(set)
    for r in results:
        for cls, exs in r["examples"].items():
            if cls == "notes":
                continue
            for e in exs:
                for cause, a in agg.items():
                    if a["rx"].search(e):
                        a["entries"].add(r["key"])
                        a["n"] += 1
                        a["example"] = a["example"] or "%s: %s" % (r["key"], e)
                        break
                else:
                    other[cls + ": " + re.sub(r"^.*?:\d+ ", "", e)[:60]].add(r["key"])
    out = [{"cause": c, "entries": sorted(a["entries"]), "n_entries": len(a["entries"]), "n": a["n"], "example": a["example"]}
           for c, a in agg.items() if a["entries"]]
    out.sort(key=lambda x: -x["n_entries"])
    return out, {k: sorted(v) for k, v in other.items()}


def esc(s):
    return (s or "").replace("|", "\\|").replace("\n", " ")


def write_md(results, causes, other, path):
    tot = collections.Counter(r["status"] for r in results)
    L = ["# :Docs entry audit", "",
         "Generated by Resources/tools/docs_entries_audit.py (dumps by Resources/tools/docs_dump.lua). "
         "Every entry is opened through the real pickers and viewer; see the tool docstrings for what each check does.", "",
         "Totals: " + ", ".join("%s %d" % (k, v) for k, v in sorted(tot.items())), "",
         "| entry | kind | pages | formatting | search | preview | links/toc | status |",
         "|---|---|---|---|---|---|---|---|"]
    for r in results:
        c = r["counts"]

        def cell(cls, n=3):
            exs = r["examples"].get(cls, [])
            if not exs:
                return "0"
            return "%d: %s" % (len(exs), "<br>".join(esc(e) for e in exs[:n]))
        lt = cell("links")
        if r["examples"].get("toc"):
            lt += "<br>toc %s" % cell("toc", 1)
        st = r["status"]
        if r["not_downloaded"]:
            st += "<br>not downloaded: " + esc("; ".join(r["not_downloaded"][:4]))
        if r["examples"].get("broken"):
            st += "<br>" + esc("; ".join(r["examples"]["broken"][:2]))
        vers = ""
        if len(r["versions"]) > 1 or (r["versions"] and r["versions"][0]["version"] != "-"):
            vers = "<br>versions: " + ", ".join("%s (%d pages, %d defects)" % (v["version"], v["pages"], v["defects"]) for v in r["versions"])
        L.append("| %s %s | %s | %d%s | %s | %s | %s | %s | %s |" % (
            esc(r["key"]), "(%s)" % esc(r["name"]) if r["name"] and r["name"] != r["key"] else "", esc(r["kind"]), r["pages"], vers,
            cell("formatting"), cell("search"), cell("preview"), lt, st))
    L += ["", "## Root causes (by number of entries affected)", ""]
    for c in causes:
        L.append("- **%d entries** (%d findings): %s  \n  e.g. %s  \n  entries: %s" % (
            c["n_entries"], c["n"], c["cause"], esc(c["example"]), ", ".join(c["entries"][:40]) + (" ..." if len(c["entries"]) > 40 else "")))
    if other:
        L += ["", "## Unclassified findings", ""]
        for k, v in sorted(other.items(), key=lambda kv: -len(kv[1]))[:60]:
            L.append("- %s (%d entries: %s)" % (esc(k), len(v), ", ".join(v[:10])))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--entry", action="append", default=[])
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--clone", action="store_true")
    ap.add_argument("--reuse")
    ap.add_argument("--work")
    a = ap.parse_args()
    work = a.reuse or a.work or tempfile.mkdtemp(prefix="docs-entries-")
    os.makedirs(os.path.join(work, "pages"), exist_ok=True)
    allent = roots(work)
    names = dict(allent)
    keys = a.entry or [k for k, _ in allent]
    for k in keys:
        if k not in names and not k.startswith("books/"):
            print("unknown entry: " + k, file=sys.stderr)
            return 2
    recs = {}
    if a.reuse:
        for k in keys:
            if k == "update":
                recs[k] = {"entry": k, "name": names.get(k), "skipped": "never run", "pages": [], "pickers": []}
                continue
            f = os.path.join(work, slug(k) + ".json")
            if os.path.exists(f):
                recs[k] = json.load(open(f, encoding="utf-8", errors="replace"))
    else:
        todo = [k for k in keys if k != "update"]
        for k in keys:
            if k == "update":
                recs[k] = {"entry": k, "name": names.get(k), "skipped": "never run", "pages": [], "pickers": []}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(a.jobs, 4))) as ex:
            futs = {ex.submit(walk, k, work, a.fast, a.clone): k for k in todo}
            for f in concurrent.futures.as_completed(futs):
                k = futs[f]
                recs[k] = f.result()
                print("%-28s %3d pages" % (k, len(recs[k].get("pages") or [])), file=sys.stderr, flush=True)
    docsfile_checks(recs, work, a.jobs)
    results = []
    for k in keys:
        rec = recs.get(k) or {"entry": k, "errors": [{"err": "no dump"}], "pages": [], "pickers": []}
        rec.setdefault("name", names.get(k))
        rec["entry"] = k
        results.append(analyse(rec, work))
    causes, other = root_causes(results)
    tot = collections.Counter(r["status"] for r in results)
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"entries": results, "totals": dict(tot), "root_causes": causes, "work": work}, fh, indent=1)
    md = a.md or (None if a.json else SCRATCH_REPORT)
    if md:
        write_md(results, causes, other, md)
    print("totals: " + ", ".join("%s %d" % kv for kv in sorted(tot.items())), file=sys.stderr)
    bad = [r for r in results if r["status"] not in ("OK", "NOT DOWNLOADED", "NOT RUN", "SOURCE ONLY")]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
