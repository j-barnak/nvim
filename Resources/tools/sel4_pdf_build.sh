#!/usr/bin/env bash
# Freeze the seL4 whitepaper, reference manual, and publications list into the
# :Docs frozen cache used by the "seL4" picker:
#   Whitepaper   -> one page,  cache key = the whitepaper PDF url
#   Manual       -> per-chapter subpicker (split by the PDF's top-level
#                   bookmarks): Resources/docs/sel4-manual/index.tsv +
#                   cache key = <manual url>#<chapter-slug>
#   Publications -> one page,  cache key = the publications HTML url
# Whitepaper/manual come from PDFs (pdf2md.py: markdown with the PDF's own
# headings, tables and listings); publications from HTML.
# Usage: sel4_pdf_build.sh   (needs curl, mutool, pandoc, python3)
set -u
CFG="${CFG:-$(cd "$(dirname "$0")/../.." && pwd)}"
WE="$CFG/Resources/tools/webextract.py"
CACHE="$CFG/Resources/docs/.webcache"
MAN_OUT="$CFG/Resources/docs/sel4-manual"
WP_URL="https://sel4.systems/About/seL4-whitepaper.pdf"
MAN_URL="https://sel4.systems/Info/Docs/seL4-manual-latest.pdf"
PUB_URL="https://sel4.systems/Research/publications.html"
mkdir -p "$MAN_OUT" "$CACHE"
sha() { printf '%s' "$1" | sha256sum | awk '{print $1}'; }

echo "==> whitepaper"
# PDF -> markdown through pdf2md.py (the PDF is cached under
# ~/.cache/nvim/docs-html/pdf/, never stored in the repo)
python3 "$CFG/Resources/tools/pdf2md.py" pages --only "$WP_URL"

echo "==> publications"
curl -fsSL --compressed --max-time 60 "$PUB_URL" \
  | python3 "$WE" content 'main#page-top' "$PUB_URL" abs 2>/dev/null \
  | pandoc -f html -t gfm-raw_html --wrap=none --preserve-tabs 2>/dev/null \
  | python3 "$WE" clean "" "" 2>/dev/null > "$CACHE/$(sha "$PUB_URL").txt"
echo "   $(wc -l < "$CACHE/$(sha "$PUB_URL").txt") lines"

echo "==> manual (split by top-level bookmarks)"
# One page per top-level outline entry (the two "List of ..." entries are front
# matter).  pdf2md.py reads the outline itself; this only writes the index.
PDF=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import pdf2md; print(pdf2md.fetch_pdf(sys.argv[2]) or "")' \
  "$CFG/Resources/tools" "$MAN_URL")
[ -n "$PDF" ] || { echo "manual fetch failed" >&2; exit 1; }
: > "$MAN_OUT/index.tsv"; mok=0
while IFS= read -r title; do
  [ -z "$title" ] && continue
  slug=$(printf '%s' "$title" | tr 'A-Z ' 'a-z-' | tr -cd 'a-z0-9-')
  url="$MAN_URL#$slug"
  python3 "$CFG/Resources/tools/pdf2md.py" page "$PDF" --chapter "$title" --title "$title" --url "$MAN_URL" \
    > "$CACHE/$(sha "$url").txt.tmp" && mv "$CACHE/$(sha "$url").txt.tmp" "$CACHE/$(sha "$url").txt"
  printf '%s\t%s\n' "$title" "$url" >> "$MAN_OUT/index.tsv"; mok=$((mok+1))
done <<< "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import pdf2md
d = pdf2md.Doc(sys.argv[2], first=1, last=1)
for depth, pg, y, t in d.outline:
    if depth == 0 and not t.lower().startswith("list of"): print(t)' "$CFG/Resources/tools" "$PDF")"
echo "   manual chapters: $mok, index rows: $(wc -l < "$MAN_OUT/index.tsv")"
