#!/usr/bin/env python3
"""Prefilter for the `antsibull` opt: the option / attribute / return-value
tables antsibull-docs writes into Ansible's Sphinx pages (use it with the
sphinx opt: `antsibull,sphinx,anc,abs`).

A row of those tables is not a table row in markdown's sense: the comment
cell holds several paragraphs, a nested "Choices:" list, a sample block. As
a pipe table every row is one run-on line. Each row becomes a list item

    - **name** (aliases: attr, string, added in 2.5)

      the cells' blocks, in column order

and a sub-option (div.ansible-option-indent; td.elbow-placeholder in the old
layout) a nested item under its parent. The option's ids (div.
ansibleOptionAnchor, the title <p>, inner <span id>), which other pages link
to, all land on the item's first line.

  table.ansible-option-table      antsibull-docs 1.x/2.x (Ansible >= 2.10)
  table.documentation-table       Ansible <= 2.9; a middle column with no
                                  bold label of its own ("Returned") gets
                                  its column title as the label
  chrome                          the permalink anchors, the header row, the
                                  2.9 "edit this document" hint box and the
                                  old-docutils local contents list

stdin HTML -> stdout HTML; argv[1] page URL, argv[2] opt value (unused).
"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import _toolpy  # noqa: E401,E402  (re-exec under a python with bs4/lxml/yaml)
import prefilter_common as P
from bs4 import NavigableString

s = P.read()


def item(name_nodes, quals, ids):
    li = s.new_tag("li")
    p = s.new_tag("p")
    ids = [i for n, i in enumerate(ids) if i and i not in ids[:n]]
    if ids:
        p["id"] = ids[0]
        for i in ids[1:]:
            p.append(s.new_tag("span", id=i))
    b = s.new_tag("strong")
    for n in name_nodes:
        b.append(n)
    p.append(b)
    quals = [q for q in quals if q]
    if quals:
        p.append(NavigableString(" (" + ", ".join(quals) + ")"))
    li.append(p)
    return li


def nest(root, stack, depth, li):
    """Append li under the list for `depth` (0 = the table's own list)."""
    depth = min(depth, len(stack))
    del stack[depth + 1:]
    if depth == len(stack):
        # deeper than the last item: open a list inside it
        parent = stack[-1].find_all("li", recursive=False)
        if not parent:
            depth = len(stack) - 1
        else:
            ul = s.new_tag("ul")
            parent[-1].append(ul)
            stack.append(ul)
    stack[depth].append(li)


# ── antsibull-docs >= 1.0 ─────────────────────────────────────────────────
for table in s.select("table.ansible-option-table"):
    ul = s.new_tag("ul")
    stack = [ul]
    for tr in table.select("tbody > tr") or table.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if not tds:
            continue
        first = tds[0]
        depth = len(first.select("div.ansible-option-indent"))
        ids = [d.get("id") for d in first.select("div.ansibleOptionAnchor")]
        title = first.select_one("p.ansible-option-title")
        if title is None:
            continue
        ids.append(title.get("id"))
        ids += [sp.get("id") for sp in title.select("[id]")]
        strong = title.find("strong")
        name = [NavigableString(P.text_of(strong or title))]
        quals = [P.text_of(p) for p in first.select("p.ansible-option-type-line")]
        li = item(name, quals, ids)
        for td in tds[1:]:
            for d in td.select("div.ansible-option-indent-desc"):
                d.decompose()
            cell = td.find("div", class_="ansible-option-cell") or td
            P.fill(li, list(cell.children), s)
        nest(ul, stack, depth, li)
    if ul.find("li") is not None:
        table.replace_with(ul)

# ── Ansible <= 2.9 ────────────────────────────────────────────────────────
for table in s.select("table.documentation-table"):
    rows = table.find_all("tr")
    heads = [P.text_of(th) for th in rows[0].find_all("th")] if rows else []
    ul = s.new_tag("ul")
    stack = [ul]
    for tr in rows:
        tds = tr.find_all("td", recursive=False)
        if not tds:
            continue
        depth = len([t for t in tds if "elbow-placeholder" in P.cls(t)])
        tds = [t for t in tds if "elbow-placeholder" not in P.cls(t)]
        first = tds[0]
        ids = [d.get("id") for d in first.select("div.ansibleOptionAnchor")]
        b = first.find("b")
        if b is None:
            continue
        quals = [P.text_of(d) for d in first.find_all("div")
                 if "ansibleOptionAnchor" not in P.cls(d) and d.get_text(strip=True)]
        li = item([NavigableString(P.text_of(b))], quals, ids)
        for n, td in enumerate(tds[1:], 1):
            if not td.get_text(strip=True):
                continue
            for x in td.find_all(string=True):
                if "\u00a0" in x:
                    x.replace_with(NavigableString(str(x).replace("\u00a0", " ")))
            for br in td.find_all("br"):
                if br.parent is td:
                    br.decompose()
                else:
                    br.replace_with(" ")
            # a list's caption written as a stray child of the <ul>
            for lst in td.find_all("ul"):
                for k in list(lst.children):
                    if getattr(k, "name", None) == "b":
                        lst.insert_before(P.label(s, P.text_of(k)))
                        k.decompose()
                for x in lst.find_all("li"):
                    for d in x.find_all("div", recursive=False):
                        d.unwrap()
            for d in td.find_all("div", recursive=False):
                d.name = "p"
                d.attrs = {}
            last = n == len(tds) - 1
            if not last and td.find(["b", "strong"]) is None and n < len(heads) and heads[n]:
                p = s.new_tag("p")
                lab = s.new_tag("strong")
                lab.string = heads[n] + ":"
                p.append(lab)
                p.append(NavigableString(" " + P.text_of(td)))
                li.append(p)
                continue
            P.fill(li, list(td.children), s)
        nest(ul, stack, depth, li)
    if ul.find("li") is not None:
        table.replace_with(ul)

# ── chrome ────────────────────────────────────────────────────────────────
P.drop(s, "a.ansibleOptionLink, div.contents.local, nav.contents.local")
for box in s.select("div.admonition.hint"):
    a = box.find("a", href=True)
    if a is not None and "/edit/" in a["href"] and "github.com" in a["href"]:
        box.decompose()

P.write(s)
