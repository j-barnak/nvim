#!/usr/bin/env python3
"""Man pickers check (part of the man oracle): every installed page name
(`man -k .`) must be a row of its section's :Docs picker (:Docs man1 ...
man8, rows captured at fzf_exec from the real docs.lua) (the combined "Man pages (sections 1-8)" entry is a menu of the
sections, so in_all_picker is informational). Writes $ORACLE_SCRATCH/oracle/man-pickers.tsv
(name, section, in_section_picker, in_all_picker) and prints the misses.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle_common as C  # noqa: E402
import oracle_man  # noqa: E402

LUA = r"""
vim.notify = function() end
local fzf = require("fzf-lua")
local got
fzf.fzf_exec = function(e, o) got = { e, o or {} } end
require("config.docs")
local function rows(e)
  if type(e) == "table" then return e end
  if type(e) == "string" then
    local r = vim.system({ "sh", "-c", e }, { text = true }):wait()
    return vim.split(r.stdout or "", "\n", { trimempty = true })
  end
  local acc, done = {}, false
  pcall(e, function(x) if x == nil then done = true else acc[#acc + 1] = x end end)
  vim.wait(60000, function() return done end, 20)
  return acc
end
local out = {}
for _, k in ipairs({ "man1", "man2", "man3", "man4", "man5", "man6", "man7", "man8", "manpages" }) do
  got = nil
  pcall(vim.cmd, "Docs " .. k)
  vim.wait(30000, function() return got ~= nil end, 20)
  local r = got and rows(got[1]) or {}
  for i, v in ipairs(r) do r[i] = (tostring(v):gsub("\27%[[%d;]*m", "")) end
  out[k] = r
end
io.stdout:write(vim.json.encode(out))
"""


def main():
    out, err = C.nvim_lua(LUA)
    pk = json.loads(out[out.index("{"):])
    def names(rows):
        s = set()
        for r in rows:
            d = r.split("\t")[0]
            for m in re.finditer(r"([^\s,()]+)\s*\((\w+)\)", d):
                s.add((m.group(1), m.group(2)))
            m = re.match(r"^\s*([^\s(]+)", d)
            if m:
                s.add((m.group(1), "?"))
        return s
    sets = {k: names(v) for k, v in pk.items()}
    res, miss = [], 0
    for name, sec, _d in oracle_man.whatis():
        k = "man" + sec[0]
        ins = (name, sec) in sets.get(k, ()) or (name, "?") in sets.get(k, ())
        ina = (name, sec) in sets.get("manpages", ()) or (name, "?") in sets.get("manpages", ())
        res.append((name, sec, "yes" if ins else "no", "yes" if ina else "no"))
        miss += not ins
    path = os.path.join(C.OUT, "man-pickers.tsv")
    with open(path, "w") as fh:
        fh.write("name\tsection\tin_section_picker\tin_all_picker\n")
        for r in res:
            fh.write("\t".join(r) + "\n")
    print("rows per picker:", {k: len(v) for k, v in pk.items()})
    print("%d whatis names, %d not in their pickers -> %s" % (len(res), miss, path))
    for r in [r for r in res if r[2] == "no"][:40]:
        print("  ", *r)


if __name__ == "__main__":
    main()
