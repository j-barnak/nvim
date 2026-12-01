#!/usr/bin/env python3
# Normalise felixcloutier.com/x86 instruction pages BEFORE webextract/pandoc so
# their tables render as readable markdown. The pages embed Intel-manual tables
# that use rowspan/colspan; pandoc leaves the spanned cells EMPTY (collapsed
# columns) and full-width sub-header rows become a cell + a blank column. This
# rewrites every <table> into a rectangular grid with NO empty cells:
#   - drop <header>/<nav>/<footer> (page chrome, no wrapper div on these pages)
#   - expand rowspan/colspan by copying each source cell's INNER HTML into every
#     grid position it spans (inline links/code survive for pandoc)
#   - lift a full-width row (one cell spanning the whole table, i.e. Intel's
#     "Basic CPUID Information" sub-headers) OUT of the table as a paragraph
#     with the cell's own markup, splitting the table into segments, each of
#     which repeats the table's header row
# Runs first in the pipeline; compact_tables.py narrows the widths afterwards.
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import sys
from bs4 import BeautifulSoup


def cell_html(cell):
    return cell.decode_contents().strip()


def normalise(table):
    rows = table.find_all("tr")
    if not rows:
        return None
    grid, occ, ncols = {}, {}, 0
    for r, tr in enumerate(rows):
        c = 0
        for cell in tr.find_all(["td", "th"], recursive=False) or tr.find_all(["td", "th"]):
            while occ.get((r, c)):
                c += 1
            rs = int(cell.get("rowspan", 1) or 1)
            cs = int(cell.get("colspan", 1) or 1)
            html = cell_html(cell)
            for dr in range(rs):
                for dc in range(cs):
                    grid[(r + dr, c + dc)] = html
                    occ[(r + dr, c + dc)] = True
            c += cs
            ncols = max(ncols, c)
    nrows = len(rows)
    if ncols <= 1:
        return None  # single-column table: leave it for pandoc/flatten_tables

    def rowcells(r):
        return [grid.get((r, c), "") for c in range(ncols)]

    def nonempty(cells):
        return [i for i, c in enumerate(cells) if c.strip()]

    # A source row that is one cell spanning the full width is a sub-header
    # ("Basic CPUID Information"); grid-fill would otherwise duplicate its text
    # across every column, so capture its text from the source before that.
    srcfull = {}
    for r, tr in enumerate(rows):
        cells = tr.find_all(["td", "th"])
        if len(cells) == 1 and int(cells[0].get("colspan", 1) or 1) >= ncols:
            srcfull[r] = cell_html(cells[0])

    # Classify each row:
    #   empty - drop (a gap left by a span, or a blank source row)
    #   head  - a full-width sub-header, OR a row where only the first column has
    #           content (a malformed header with blank trailing columns) -> lift
    #           OUT as a bold line, never a table row trailed by empty columns
    #   data  - keep
    def all_th(r):
        src = rows[r].find_all(["td", "th"])
        return bool(src) and all(c.name == "th" for c in src)

    kind, headtext = {}, {}
    for r in range(nrows):
        ne = nonempty(rowcells(r))
        if r in srcfull:
            kind[r] = "head"; headtext[r] = srcfull[r]
        elif not ne:
            kind[r] = "empty"
        elif ne == [0] and ncols > 1 and not all_th(r):
            kind[r] = "head"; headtext[r] = rowcells(r)[0]
        else:
            # (a row of <th> whose later cells are empty is still the table's
            # header: "Initial EAX Value | <blank>" on cpuid was lifted out
            # as a bold line on 35 pages)
            kind[r] = "data"

    # The table's own header row, repeated at the top of every segment a
    # lifted sub-header starts. A table with no header keeps none: pandoc
    # then writes an empty header row, which is what the page shows. This
    # used to promote the segment's first DATA row to <th> instead, so 1,119
    # of 3,116 tables (every exception table) had a data row as their header.
    #
    # One kind of all-<td> first row IS a header: the "Op/En | Operand 1 |
    # Operand 2" row of an operand-encoding table, which the site marks up
    # as data. It is recognised by being nothing but short labels: every
    # cell filled, none a sentence (no closing full stop, at most 40
    # characters) and the first not an exception class ("#UD", "#GP(0)").
    def labels(r):
        cells = [BeautifulSoup(c, "lxml").get_text(" ", strip=True) for c in rowcells(r)]
        return (all(cells) and not cells[0].startswith("#")
                and all(len(c) <= 40 and not c.endswith(".") for c in cells))

    header, header_row = None, None
    data_rows = [r for r in range(nrows) if kind[r] == "data"]
    if data_rows:
        r = data_rows[0]
        if all_th(r) or (len(data_rows) > 1 and labels(r)):
            header = "<tr>" + "".join("<th>%s</th>" % c for c in rowcells(r)) + "</tr>"
            header_row = r

    parts, seg = [], []

    def flush():
        if seg and not (len(seg) == 1 and seg[0] is header):
            parts.append("<table>" + "".join(seg) + "</table>")
        seg.clear()

    for r in range(nrows):
        k = kind[r]
        if k == "empty":
            continue
        if k == "head":
            flush()
            # as written: Intel sets these in italics, and forcing bold on
            # top gave "***Basic CPUID Information***"
            parts.append("<p>" + headtext[r] + "</p>")
            continue
        if not seg and header is not None:
            seg.append(header)
        if r == header_row:
            continue
        tag = "th" if all_th(r) else "td"
        seg.append("<tr>" + "".join("<%s>%s</%s>" % (tag, c, tag) for c in rowcells(r)) + "</tr>")
    flush()
    return BeautifulSoup("".join(parts), "lxml")


def run(html):
    soup = BeautifulSoup(html, "lxml")
    for t in soup.find_all(["header", "nav", "footer"]):
        t.decompose()
    for table in list(soup.find_all("table")):
        frag = normalise(table)
        if frag is not None:
            table.replace_with(frag)
    return str(soup)


if __name__ == "__main__":
    sys.stdout.write(run(sys.stdin.read()))
