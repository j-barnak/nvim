-- rst_sphinx_filter.lua: pandoc Lua filter for Sphinx RST after rst_prepass.py.
--
-- Turns the prepass's sx-* directives and pandoc's leftovers of Sphinx
-- markup into the house Markdown (scratchpad RULINGS):
--   * object descriptions: one heading per signature, the signature as ONE
--     code span, its ids as anchor tokens, level one below the section
--     (deeper when nested), never past h6 (ruling 12);
--   * admonitions: the callout token webextract's clean pass turns into
--     "> [!KIND] title" (ruling 3); version boxes "> **Changed in version X:**";
--   * roles: code / links / text as the built sites show them (`!`, `~`,
--     explicit titles, PEP/RFC links, function parentheses);
--   * section, label and object ids as anchor tokens (U+E000 id U+E001) the
--     clean pass records in the .anc file; internal links rewritten to them;
--   * footnotes and citations in the docutils house form (ruling 1);
--   * tables pandoc's gfm writer cannot write (a block in a cell, spans) made
--     writable (ruling 2, 21); definition lists as "- **term**" items.
-- Project settings arrive as metadata `rst_conf` (JSON from the prepass).

local ANC_OPEN, ANC_CLOSE = "\u{E000}", "\u{E001}"
local CALL_OPEN, CALL_CLOSE = "\u{E002}", "\u{E003}"
local RAW_OPEN, RAW_CLOSE = "\u{E004}", "\u{E005}"
local TIGHT = "\u{E008}"

local conf = {}
local stringify = pandoc.utils.stringify

-- ── ids ──────────────────────────────────────────────────────────────────

local TRANSLIT = {}
do
	local src = "ÀÁÂÃÄÅàáâãäåÇçÈÉÊËèéêëÌÍÎÏìíîïÑñÒÓÔÕÖØòóôõöøÙÚÛÜùúûüÝýÿĀāĂăĄąĆćĈĉĊċČčĎďĒēĔĕĖėĘęĚěĜĝĞğĠġĢģĤĥĨĩĪīĬĭĮįİĴĵĶķĹĺĻļĽľŃńŅņŇňŌōŎŏŐőŔŕŖŗŘřŚśŜŝŞşŠšŢţŤťŨũŪūŬŭŮůŰűŲųŴŵŶŷŸŹźŻżŽž"
	local dst = "AAAAAAaaaaaaCcEEEEeeeeIIIIiiiiNnOOOOOOooooooUUUUuuuuYyyAaAaAaCcCcCcCcDdEeEeEeEeEeGgGgGgGgHhIiIiIiIiIJjKkLlLlLlNnNnNnOoOoOoRrRrRrSsSsSsSsTtTtUuUuUuUuUuUuWwYyYZzZzZz"
	local i = 1
	for _, c in utf8.codes(src) do
		TRANSLIT[c] = dst:sub(i, i)
		i = i + 1
	end
	TRANSLIT[0xDF] = "sz"
	TRANSLIT[0xE6] = "ae"
	TRANSLIT[0x153] = "oe"
	TRANSLIT[0xF8] = "o"
	TRANSLIT[0x111] = "d"
	TRANSLIT[0x142] = "l"
end

local PUNCT_ASCII = {
	[0x2018] = "'", [0x2019] = "'", [0x201C] = '"', [0x201D] = '"', [0x2013] = "--",
	[0x2014] = "---", [0x2026] = "...", [0xA0] = " ",
}

local function ascii(s)
	local out = {}
	local ok = pcall(function()
		for _, c in utf8.codes(s) do
			if PUNCT_ASCII[c] then
				-- what smartquotes made of the source's ASCII
				out[#out + 1] = PUNCT_ASCII[c]
			elseif c < 128 then
				out[#out + 1] = string.char(c)
			elseif TRANSLIT[c] then
				out[#out + 1] = TRANSLIT[c]
			end
		end
	end)
	if not ok then
		return (s:gsub("[\128-\255]", ""))
	end
	return table.concat(out)
end

-- docutils make_id (sections, labels): lowercase, runs of other characters
-- become "-", no leading digits/hyphens
local function du_make_id(text)
	local s = ascii(text):lower()
	s = s:gsub("%s+", " "):gsub("^ ", ""):gsub(" $", "")
	s = s:gsub("[^a-z0-9]+", "-")
	s = s:gsub("^[-0-9]+", ""):gsub("-+$", "")
	return s
end

-- sphinx _make_id (objects, terms): case and dots kept
local function sx_make_id(text)
	local s = ascii(text)
	s = s:gsub("%s+", " "):gsub("^ ", ""):gsub(" $", "")
	s = s:gsub("[^a-zA-Z0-9._]+", "-")
	s = s:gsub("^[-0-9._]+", ""):gsub("-+$", "")
	return s
end

local known = {} -- id -> true
local known_list = {}
local id_text = {} -- id -> the heading text it names (for :ref:)
local alias = {} -- a name pandoc used in a link -> our id
local idcount = 0

local function new_auto_id()
	repeat
		idcount = idcount + 1
	until not known["id" .. idcount]
	return "id" .. idcount
end

local function register(id, text)
	if id and id ~= "" and not known[id] then
		known[id] = true
		known_list[#known_list + 1] = id
		if text and not id_text[id] then
			id_text[id] = text
		end
	end
end

local function anc(id)
	return pandoc.Str(ANC_OPEN .. id .. ANC_CLOSE)
end

local function anc_para(ids)
	local inl = {}
	for _, i in ipairs(ids) do
		inl[#inl + 1] = anc(i)
	end
	return pandoc.Para(inl)
end

-- ── helpers ──────────────────────────────────────────────────────────────

local function unhex(h)
	return (h:gsub("..", function(cc)
		return string.char(tonumber(cc, 16))
	end))
end

local function sxdata(attr)
	local h = attr.attributes["sx"]
	if not h then
		return {}
	end
	local ok, v = pcall(pandoc.json.decode, unhex(h), false)
	return ok and v or {}
end

local function has_class(el, c)
	for _, x in ipairs(el.classes or {}) do
		if x == c then
			return true
		end
	end
	return false
end

local function text_inlines(s)
	-- plain text as Str/Space inlines
	local out = {}
	local first = true
	for w in s:gmatch("%S+") do
		if not first then
			out[#out + 1] = pandoc.Space()
		end
		out[#out + 1] = pandoc.Str(w)
		first = false
	end
	return out
end

local function raw_md(s)
	return pandoc.Code(RAW_OPEN .. s .. RAW_CLOSE)
end

-- ── code languages ───────────────────────────────────────────────────────

local LANG_MAP = {
	python3 = "python", py3 = "python", py = "python", pycon = "python", pycon3 = "python",
	ipython = "python", ipython3 = "python", ["python-console"] = "python", default = "python",
	["c++"] = "cpp", ["yaml+jinja"] = "yaml", ["jinja"] = "jinja", ["shell-session"] = "console",
	["sh-session"] = "console", ["bash-session"] = "console", none = "", text = "", rst = "rst",
	restructuredtext = "rst", ["llvm-ir"] = "llvm", gdb = "", ["c-objdump"] = "",
}

local function fix_lang(lang)
	if not lang or lang == "" then
		return ""
	end
	local l = lang:lower()
	if LANG_MAP[l] ~= nil then
		l = LANG_MAP[l]
	end
	if l == "python" and conf.project ~= "Python" and lang:lower() == "default" then
		return ""
	end
	return l
end

local function default_lang()
	local h = conf.highlight
	if h == nil or h == pandoc.null then
		-- Sphinx's own default ("default": Python, with a fallback) is only
		-- labelled for the Python docs (ruling 15)
		return conf.project == "Python" and "python" or ""
	end
	return fix_lang(h)
end

-- ── footnotes (collected first: numbers follow the definitions) ─────────

local fn_defs = {} -- label key -> {num=, id=, backref=, text=}
local fn_order = {}
local anon_defs, sym_defs = {}, {}
local SYMBOLS = { "*", "\u{2020}", "\u{2021}", "\u{A7}", "\u{B6}", "#", "\u{2660}", "\u{2665}", "\u{2666}", "\u{2663}" }

local function fn_kind(label)
	if label == "#" then
		return "anon"
	elseif label == "*" then
		return "sym"
	elseif label:match("^#") then
		return "auto"
	elseif label:match("^%d+$") then
		return "num"
	end
	return "cite"
end

local function collect_footnotes(blocks)
	local manual = {}
	local defs = {}
	local function scan(bl)
		for _, b in ipairs(bl) do
			if b.t == "Div" and has_class(b, "sx-footnote") then
				local d = sxdata(b.attr)
				defs[#defs + 1] = d.label or ""
				if (d.label or ""):match("^%d+$") then
					manual[tonumber(d.label)] = true
				end
			end
			if b.content and type(b.content) == "table" and b.t ~= "Para" and b.t ~= "Plain" and b.t ~= "Header" then
				if b.t == "BulletList" or b.t == "OrderedList" then
					for _, item in ipairs(b.content) do
						scan(item)
					end
				elseif b.t == "DefinitionList" then
					for _, item in ipairs(b.content) do
						for _, d in ipairs(item[2]) do
							scan(d)
						end
					end
				elseif b.t ~= "Table" and b.t ~= "LineBlock" then
					scan(b.content)
				end
			end
		end
	end
	scan(blocks)
	local n = 0
	local symn = 0
	for _, label in ipairs(defs) do
		local k = fn_kind(label)
		local rec = {}
		if k == "num" then
			rec.num = label
			rec.id = "footnote-" .. label
		elseif k == "auto" or k == "anon" then
			repeat
				n = n + 1
			until not manual[n]
			rec.num = tostring(n)
			if k == "auto" then
				local i = du_make_id(label:sub(2))
				rec.id = (i ~= "" and not known[i]) and i or ("footnote-" .. n)
			else
				rec.id = "footnote-" .. n
			end
		elseif k == "sym" then
			symn = symn + 1
			local s = SYMBOLS[((symn - 1) % #SYMBOLS) + 1]
			rec.num = s:rep(math.floor((symn - 1) / #SYMBOLS) + 1)
			rec.id = "footnote-sym-" .. symn
		else
			rec.num = label
			local i = du_make_id(label)
			rec.id = i ~= "" and i or ("citation-" .. #fn_order + 1)
		end
		register(rec.id)
		rec.refs = {}
		fn_order[#fn_order + 1] = rec
		rec.n = #fn_order
		if k == "anon" then
			anon_defs[#anon_defs + 1] = rec
		elseif k == "sym" then
			sym_defs[#sym_defs + 1] = rec
		else
			fn_defs[label:lower()] = rec
		end
	end
end

local anon_ref_n, sym_ref_n, anon_def_n, sym_def_n = 0, 0, 0, 0

local function fn_reference(label)
	local rec
	local k = fn_kind(label)
	if k == "anon" then
		anon_ref_n = anon_ref_n + 1
		rec = anon_defs[anon_ref_n]
	elseif k == "sym" then
		sym_ref_n = sym_ref_n + 1
		rec = sym_defs[sym_ref_n]
	else
		rec = fn_defs[label:lower()]
	end
	if not rec then
		return { pandoc.Str("[" .. label:gsub("^#", "") .. "]") }
	end
	local rid = new_auto_id()
	register(rid)
	rec.refs[#rec.refs + 1] = rid
	return { anc(rid), pandoc.Link({ pandoc.Str("[" .. rec.num .. "]") }, "#" .. rec.id) }
end

local function fn_definition_rec(label)
	local k = fn_kind(label)
	if k == "anon" then
		anon_def_n = anon_def_n + 1
		return anon_defs[anon_def_n]
	elseif k == "sym" then
		sym_def_n = sym_def_n + 1
		return sym_defs[sym_def_n]
	end
	return fn_defs[label:lower()]
end

local walk_blocks

-- ── tables: make every table writable as a pipe table ───────────────────

local function cell_inlines(blocks)
	-- a cell's blocks as one run of inlines (ruling 2 / 21)
	local parts = {}
	local held = {}
	local function add(inl)
		if #inl == 0 then
			return
		end
		-- an id-only paragraph belongs to what follows it
		local only_anchor = true
		for _, x in ipairs(inl) do
			if not (x.t == "Str" and x.text:gsub(ANC_OPEN .. ".-" .. ANC_CLOSE, "") == "") then
				only_anchor = false
				break
			end
		end
		if only_anchor then
			for _, x in ipairs(inl) do
				held[#held + 1] = x
			end
			return
		end
		if #held > 0 then
			local merged = {}
			for _, x in ipairs(held) do
				merged[#merged + 1] = x
			end
			for _, x in ipairs(inl) do
				merged[#merged + 1] = x
			end
			inl, held = merged, {}
		end
		parts[#parts + 1] = inl
	end
	local function walkb(bl)
		for _, b in ipairs(bl) do
			if b.t == "Para" or b.t == "Plain" then
				add(b.content)
			elseif b.t == "LineBlock" then
				for _, l in ipairs(b.content) do
					add(l)
				end
			elseif b.t == "CodeBlock" then
				local lines = {}
				for l in (b.text .. "\n"):gmatch("(.-)\n") do
					lines[#lines + 1] = l
				end
				local inl = {}
				for i, l in ipairs(lines) do
					if i > 1 then
						inl[#inl + 1] = raw_md("<br>")
					end
					if l:match("%S") then
						inl[#inl + 1] = pandoc.Code(l)
					end
				end
				add(inl)
			elseif b.t == "BulletList" or b.t == "OrderedList" then
				local inl = {}
				for n, item in ipairs(b.content) do
					local sub = {}
					local function collect(x)
						for _, y in ipairs(x) do
							if y.t == "Para" or y.t == "Plain" then
								if #sub > 0 then
									sub[#sub + 1] = pandoc.Space()
								end
								for _, z in ipairs(y.content) do
									sub[#sub + 1] = z
								end
							elseif y.t == "BulletList" or y.t == "OrderedList" then
								for _, it in ipairs(y.content) do
									sub[#sub + 1] = pandoc.Space()
									sub[#sub + 1] = pandoc.Str("\u{2022}")
									sub[#sub + 1] = pandoc.Space()
									collect(it)
								end
							elseif y.t == "CodeBlock" then
								sub[#sub + 1] = pandoc.Code((y.text:gsub("\n", " ")))
							else
								local s = stringify(y)
								if s ~= "" then
									sub[#sub + 1] = pandoc.Space()
									sub[#sub + 1] = pandoc.Str(s)
								end
							end
						end
					end
					collect(item)
					if #inl > 0 then
						inl[#inl + 1] = pandoc.Space()
					end
					inl[#inl + 1] = pandoc.Str(b.t == "OrderedList" and (tostring(n) .. ".") or "\u{2022}")
					inl[#inl + 1] = pandoc.Space()
					for _, z in ipairs(sub) do
						inl[#inl + 1] = z
					end
				end
				add(inl)
			elseif b.t == "DefinitionList" then
				for _, item in ipairs(b.content) do
					local inl = { pandoc.Strong(item[1]) }
					for _, d in ipairs(item[2]) do
						for _, x in ipairs(d) do
							if x.t == "Para" or x.t == "Plain" then
								inl[#inl + 1] = pandoc.Space()
								for _, z in ipairs(x.content) do
									inl[#inl + 1] = z
								end
							end
						end
					end
					add(inl)
				end
			elseif b.t == "BlockQuote" or b.t == "Div" or b.t == "Figure" then
				walkb(b.content)
			elseif b.t == "Header" then
				add({ pandoc.Strong(b.content) })
			elseif b.t == "Table" then
				add(text_inlines(stringify(b)))
			elseif b.t ~= "HorizontalRule" and b.t ~= "RawBlock" then
				add(text_inlines(stringify(b)))
			end
		end
	end
	walkb(blocks)
	if #held > 0 then
		parts[#parts + 1] = held
	end
	local out = {}
	for i, p in ipairs(parts) do
		if i > 1 then
			out[#out + 1] = raw_md("<br>")
		end
		for _, x in ipairs(p) do
			if x.t == "SoftBreak" or x.t == "LineBreak" then
				out[#out + 1] = x.t == "LineBreak" and raw_md("<br>") or pandoc.Space()
			else
				out[#out + 1] = x
			end
		end
	end
	return out
end

local function span_role(cell)
	-- a flat-table cell opened by :cspan:`N` / :rspan:`N`
	local blocks = cell.contents
	local cs, rs = 0, 0
	local function strip(inl)
		while #inl > 0 do
			local x = inl[1]
			if x.t == "Code" and x.attributes and (x.attributes.role == "cspan" or x.attributes.role == "rspan") then
				local v = tonumber(x.text) or 0
				if x.attributes.role == "cspan" then
					cs = v
				else
					rs = v
				end
				table.remove(inl, 1)
			elseif x.t == "Space" or x.t == "SoftBreak" then
				table.remove(inl, 1)
			else
				break
			end
		end
	end
	if #blocks > 0 and (blocks[1].t == "Para" or blocks[1].t == "Plain") then
		strip(blocks[1].content)
		if #blocks[1].content == 0 then
			table.remove(blocks, 1)
		end
	end
	return cs, rs
end

local function fix_table(tbl, flat)
	-- a one-cell table is unwrapped to its blocks (ruling 2)
	do
		local cells = {}
		for _, r in ipairs(tbl.head.rows) do
			for _, c in ipairs(r.cells) do
				cells[#cells + 1] = c
			end
		end
		for _, body in ipairs(tbl.bodies) do
			for _, r in ipairs(body.head) do
				for _, c in ipairs(r.cells) do
					cells[#cells + 1] = c
				end
			end
			for _, r in ipairs(body.body) do
				for _, c in ipairs(r.cells) do
					cells[#cells + 1] = c
				end
			end
		end
		if #cells == 1 and #tbl.colspecs == 1 then
			return walk_blocks(cells[1].contents)
		end
	end
	-- collect all rows: head rows then body rows (in each body: head rows then body)
	local rows = {}
	local nhead = #tbl.head.rows
	for _, r in ipairs(tbl.head.rows) do
		rows[#rows + 1] = r
	end
	for _, body in ipairs(tbl.bodies) do
		for _, r in ipairs(body.head) do
			rows[#rows + 1] = r
		end
		for _, r in ipairs(body.body) do
			rows[#rows + 1] = r
		end
	end
	for _, r in ipairs(tbl.foot.rows) do
		rows[#rows + 1] = r
	end
	local ncols = #tbl.colspecs
	-- place cells on a grid, honouring spans
	local grid = {}
	local occupied = {}
	local maxc = 0
	for ri, r in ipairs(rows) do
		grid[ri] = grid[ri] or {}
		occupied[ri] = occupied[ri] or {}
		local cells = {}
		for _, c in ipairs(r.cells) do
			cells[#cells + 1] = c
		end
		-- pandoc pads a ragged list-table row with empty cells at its end;
		-- spans decide where the cells go, the row is padded again below
		while #cells > 0 and #cells[#cells].contents == 0 do
			table.remove(cells)
		end
		local col = 1
		for _, c in ipairs(cells) do
			while occupied[ri][col] do
				col = col + 1
			end
			local cs, rs = c.col_span or 1, c.row_span or 1
			-- flat-table spans (pandoc does not carry the table's class)
			local ec, er = span_role(c)
			cs, rs = cs + ec, rs + er
			local inl = cell_inlines(walk_blocks(c.contents))
			for dr = 0, rs - 1 do
				for dc = 0, cs - 1 do
					local rr, cc = ri + dr, col + dc
					grid[rr] = grid[rr] or {}
					occupied[rr] = occupied[rr] or {}
					occupied[rr][cc] = true
					if dr == 0 and dc == 0 then
						grid[rr][cc] = inl
					elseif dr == 0 and ri <= nhead then
						-- a colspan header label is repeated over each column
						grid[rr][cc] = inl
					else
						grid[rr][cc] = {}
					end
					if cc > maxc then
						maxc = cc
					end
				end
			end
			col = col + cs
		end
	end
	if ncols < maxc then
		ncols = maxc
	end
	local function mkrow(ri)
		local cells = {}
		for c = 1, ncols do
			cells[c] = pandoc.Cell({ pandoc.Plain((grid[ri] or {})[c] or {}) })
		end
		return pandoc.Row(cells)
	end
	local head, body = {}, {}
	for ri = 1, #rows do
		if ri <= nhead then
			head[#head + 1] = mkrow(ri)
		else
			body[#body + 1] = mkrow(ri)
		end
	end
	-- a header must be one row; extra header rows go to the body
	while #head > 1 do
		table.insert(body, 1, table.remove(head))
	end
	local colspecs = {}
	for c = 1, ncols do
		local cs = tbl.colspecs[c]
		colspecs[c] = { cs and cs[1] or pandoc.AlignDefault, pandoc.ColWidthDefault }
	end
	local t = pandoc.Table(
		{ long = {}, short = nil },
		colspecs,
		pandoc.TableHead(head),
		{ { attr = pandoc.Attr(), body = body, head = {}, row_head_columns = 0 } },
		pandoc.TableFoot()
	)
	local out = {}
	local cap = tbl.caption and tbl.caption.long and stringify(tbl.caption.long) or ""
	if cap ~= "" then
		local inl = {}
		for _, b in ipairs(tbl.caption.long) do
			if b.content then
				for _, x in ipairs(b.content) do
					inl[#inl + 1] = x
				end
			end
		end
		out[#out + 1] = pandoc.Para({ pandoc.Strong(inl) })
	end
	if tbl.identifier and tbl.identifier ~= "" then
		local i = du_make_id(tbl.identifier)
		register(i)
		out[#out + 1] = anc_para({ i })
	end
	out[#out + 1] = t
	return out
end

-- ── the block walk (pass 1) ──────────────────────────────────────────────

local cur_level = 0

local function header_ids(h)
	-- docutils: the section's own id plus every label in front of it
	local ids = {}
	local seen = {}
	local function add(i)
		if i and i ~= "" and not seen[i] then
			seen[i] = true
			ids[#ids + 1] = i
		end
	end
	local text = stringify(h.content)
	local own = du_make_id(text)
	if own == "" or known[own] then
		own = new_auto_id()
	end
	add(own)
	local hid = h.identifier or ""
	local labelled = hid ~= "" and du_make_id(hid) ~= own and hid ~= pandoc.utils.stringify(h.content)
	if hid ~= "" then
		local l = du_make_id(hid)
		if l ~= "" and l ~= du_make_id(text) then
			add(l)
		end
		alias[hid] = own
	end
	-- labels pandoc parked as empty spans inside the header
	local keep = {}
	for _, x in ipairs(h.content) do
		if x.t == "Span" and x.identifier ~= "" and #x.content == 0 then
			local l = du_make_id(x.identifier)
			add(l)
			alias[x.identifier] = l
		else
			keep[#keep + 1] = x
		end
	end
	h.content = keep
	alias[text] = own
	alias[du_make_id(text)] = own
	local _ = labelled
	return ids, text
end

local function convert_deflist(dl, glossary)
	local items = {}
	for _, item in ipairs(dl.content) do
		local term, defs = item[1], item[2]
		local lead = {}
		if glossary then
			local t = stringify(term)
			local i = sx_make_id("term-" .. t)
			if i == "term" or i == "" or known[i] then
				local n = 0
				repeat
					i = "term-" .. n
					n = n + 1
				until not known[i]
			end
			register(i, t)
			alias["term-" .. t] = i
			lead[#lead + 1] = anc(i)
		end
		lead[#lead + 1] = pandoc.Strong(term)
		local blocks = { pandoc.Para(lead) }
		for _, d in ipairs(defs) do
			-- an option list's description after a blank line comes back
			-- from pandoc as a quote; docutils has none
			if #d == 1 and d[1].t == "BlockQuote" and #term == 1 and term[1].t == "Code" then
				d = d[1].content
			end
			for _, b in ipairs(walk_blocks(d)) do
				blocks[#blocks + 1] = b
			end
		end
		items[#items + 1] = blocks
	end
	return pandoc.BulletList(items)
end

local function prepend_inlines(blocks, inl)
	if #blocks > 0 and (blocks[1].t == "Para" or blocks[1].t == "Plain") then
		local c = blocks[1].content
		for k = #inl, 1, -1 do
			table.insert(c, 1, inl[k])
		end
		blocks[1].content = c
		return blocks
	end
	table.insert(blocks, 1, pandoc.Para(inl))
	return blocks
end

local function is_doctest_quote(b)
	if b.t ~= "BlockQuote" or #b.content == 0 then
		return false
	end
	for _, x in ipairs(b.content) do
		if not (x.t == "CodeBlock" and has_class(x, "doctest")) then
			return false
		end
	end
	return true
end

local CALLOUT_NATIVE = {
	note = "NOTE", tip = "TIP", hint = "TIP", important = "IMPORTANT", warning = "WARNING",
	attention = "WARNING", caution = "CAUTION", danger = "CAUTION", error = "CAUTION",
}

walk_blocks = function(blocks)
	local out = {}
	local function push(b)
		if b then
			out[#out + 1] = b
		end
	end
	local function push_all(bl)
		for _, b in ipairs(bl) do
			out[#out + 1] = b
		end
	end
	for _, b in ipairs(blocks) do
		local t = b.t
		if t == "Header" then
			local ids, text = header_ids(b)
			for _, i in ipairs(ids) do
				register(i, text)
			end
			cur_level = b.level
			local inl = {}
			for _, i in ipairs(ids) do
				inl[#inl + 1] = anc(i)
			end
			for _, x in ipairs(b.content) do
				inl[#inl + 1] = x
			end
			push(pandoc.Header(b.level, inl))
		elseif t == "Div" then
			local cls = b.classes[1] or ""
			local lcls = cls:lower()
			if cls == "sx-obj" then
				local d = sxdata(b.attr)
				local depth = tonumber(d.depth) or 0
				local level = math.min(6, cur_level + 1 + depth)
				for _, h in ipairs(d.heads or {}) do
					local inl = {}
					for _, i in ipairs(h.ids or {}) do
						register(i, h.text)
						inl[#inl + 1] = anc(i)
					end
					if d.anchor_only then
						if #inl > 0 then
							push(pandoc.Para(inl))
						end
					elseif (h.text or "") ~= "" then
						inl[#inl + 1] = pandoc.Code(h.text)
						push(pandoc.Header(level, inl))
					elseif #inl > 0 then
						push(pandoc.Para(inl))
					end
				end
				push_all(walk_blocks(b.content))
			elseif cls == "sx-version" then
				local d = sxdata(b.attr)
				local body = walk_blocks(b.content)
				local label = d.label or ""
				if #body == 0 then
					body = { pandoc.Para({ pandoc.Strong(text_inlines(label .. ".")) }) }
				else
					body = prepend_inlines(body, { pandoc.Strong(text_inlines(label .. ":")), pandoc.Space() })
				end
				push(pandoc.BlockQuote(body))
			elseif cls == "sx-callout" or (CALLOUT_NATIVE[lcls] and true) then
				local kind, title
				local content = b.content
				if cls == "sx-callout" then
					local d = sxdata(b.attr)
					kind, title = d.kind or "NOTE", d.title or ""
				else
					kind, title = CALLOUT_NATIVE[lcls], ""
					if #content > 0 and content[1].t == "Div" and has_class(content[1], "title") then
						content = { table.unpack(content, 2) }
					end
				end
				local lead = { pandoc.Str(CALL_OPEN .. kind .. CALL_CLOSE) }
				if title ~= "" then
					lead[#lead + 1] = pandoc.Space()
					for _, x in ipairs(text_inlines(title)) do
						lead[#lead + 1] = x
					end
				end
				local body = { pandoc.Para(lead) }
				for _, x in ipairs(walk_blocks(content)) do
					body[#body + 1] = x
				end
				push(pandoc.BlockQuote(body))
			elseif cls == "sx-box" then
				local d = sxdata(b.attr)
				local body = {}
				if (d.title or "") ~= "" then
					body[1] = pandoc.Para({ pandoc.Str(TIGHT), pandoc.Strong(text_inlines(d.title)) })
				end
				for _, x in ipairs(walk_blocks(b.content)) do
					body[#body + 1] = x
				end
				push(pandoc.BlockQuote(body))
			elseif cls == "sx-footnote" then
				local d = sxdata(b.attr)
				local rec = fn_definition_rec(d.label or "")
				local body = walk_blocks(b.content)
				if rec then
					rec.idx = rec.idx or (#fn_order + 1)
					local lead = {
						anc(rec.id),
						pandoc.Code(tostring(rec.n), pandoc.Attr("", {}, { role = "sx-fnback" })),
						pandoc.Space(),
					}
					body = prepend_inlines(body, lead)
				end
				push_all(body)
			elseif cls == "sx-glossary" then
				for _, x in ipairs(b.content) do
					if x.t == "DefinitionList" then
						push(convert_deflist(x, true))
					else
						push_all(walk_blocks({ x }))
					end
				end
			elseif cls == "sx-drop" or lcls == "todo" or lcls == "only" and false then
				-- nothing
			else
				-- a label in front of a block, or an unknown directive: keep
				-- its content
				if b.identifier ~= "" then
					local i = du_make_id(b.identifier)
					if i ~= "" then
						register(i)
						alias[b.identifier] = i
						push(anc_para({ i }))
					end
				end
				push_all(walk_blocks(b.content))
			end
		elseif t == "CodeBlock" then
			local lang = b.classes[1]
			local orig = (lang or ""):lower()
			local pyish = ({ py = 1, python = 1, py3 = 1, python3 = 1, default = 1 })[orig]
				or (orig == "" and default_lang() == "python")
			if has_class(b, "doctest") or orig == "pycon" or orig == "pycon3" or orig == "doctest"
				or (pyish and b.text:match("^>>>")) then
				-- Sphinx's trim_doctest_flags
				local lines = {}
				for l in (b.text .. "\n"):gmatch("(.-)\n") do
					if l:match("^%s*<BLANKLINE>") then
						l = ""
					end
					l = l:gsub("%s*#%s*doctest:.+$", "")
					lines[#lines + 1] = l
				end
				b.text = table.concat(lines, "\n")
			end
			if lang == "doctest" then
				lang = "python"
			end
			if lang == nil then
				lang = default_lang()
			else
				lang = fix_lang(lang)
			end
			local attrs = b.attributes
			if attrs.caption and attrs.caption ~= "" then
				push(pandoc.Para(text_inlines(attrs.caption)))
			end
			if attrs.name and attrs.name ~= "" then
				local i = du_make_id(attrs.name)
				register(i)
				alias[attrs.name] = i
				push(anc_para({ i }))
			end
			if b.identifier ~= "" then
				local i = du_make_id(b.identifier)
				register(i)
				alias[b.identifier] = i
				push(anc_para({ i }))
			end
			-- without a class pandoc writes an indented block, which a list
			-- right above swallows; an unknown label makes it fence, and the
			-- clean pass drops the label (a bare fence)
			local classes = { lang ~= "" and lang or "sx-plain" }
			if has_class(b, "doctest") then
				classes[#classes + 1] = "doctest"
			end
			push(pandoc.CodeBlock(b.text, pandoc.Attr("", classes, {})))
		elseif t == "BlockQuote" then
			local inner = walk_blocks(b.content)
			local q = pandoc.BlockQuote(inner)
			if is_doctest_quote(q) then
				push_all(inner)
			else
				push(q)
			end
		elseif t == "BulletList" or t == "OrderedList" then
			if t == "OrderedList" then
				-- "1)" and "(1)" lists are written "1." like the sites
				b.listAttributes = pandoc.ListAttributes(b.listAttributes.start, b.listAttributes.style, "Period")
			end
			local items = {}
			for _, item in ipairs(b.content) do
				items[#items + 1] = walk_blocks(item)
			end
			b.content = items
			push(b)
		elseif t == "DefinitionList" then
			push(convert_deflist(b, false))
		elseif t == "Table" then
			push_all(fix_table(b, has_class(b, "flat-table")))
		elseif t == "Figure" then
			b.content = walk_blocks(b.content)
			push(b)
		elseif t == "Para" and #b.content == 1 and b.content[1].t == "Math" and b.content[1].mathtype == "DisplayMath" then
			-- display math: "$$" on its own lines above and below (ruling 8)
			local tex = b.content[1].text:gsub("^%s+", ""):gsub("%s+$", "")
			push(pandoc.RawBlock("markdown", "$$\n" .. tex .. "\n$$"))
		elseif t == "RawBlock" then
			-- html / latex: nothing a text viewer can show
		elseif t == "Para" and #b.content == 1 and b.content[1].t == "Str"
			and b.content[1].text:match("^" .. ANC_OPEN) then
			-- an anchor-only paragraph from the prepass
			for i in b.content[1].text:gmatch(ANC_OPEN .. "(.-)" .. ANC_CLOSE) do
				register(i)
			end
			push(b)
		else
			push(b)
		end
	end
	-- a module's target belongs to the title line above it
	local merged = {}
	for _, x in ipairs(out) do
		local prev = merged[#merged]
		if prev and prev.t == "Header" and x.t == "Para" and #x.content == 1 and x.content[1].t == "Str"
			and x.content[1].text:match("^" .. ANC_OPEN .. "module%-") then
			local c = prev.content
			c[#c + 1] = x.content[1]
			prev.content = c
		else
			merged[#merged + 1] = x
		end
	end
	out = merged
	return out
end

-- ── roles (pass 2) ───────────────────────────────────────────────────────

local function split_title(s)
	local title, target = s:match("^(.-)%s*<([^<>]+)>$")
	if title and title ~= "" then
		return title, target, true
	end
	return nil, s, false
end

local PAREN_ROLES = {
	func = true, meth = true, ["py:func"] = true, ["py:meth"] = true, ["c:func"] = true,
	["cpp:func"] = true, ["js:func"] = true, ["js:meth"] = true,
}
local PY_ROLES = {
	func = 1, meth = 1, class = 1, exc = 1, data = 1, const = 1, attr = 1, obj = 1, type = 1,
	mod = 1, ["py:func"] = 1, ["py:meth"] = 1, ["py:class"] = 1, ["py:exc"] = 1, ["py:data"] = 1,
	["py:const"] = 1, ["py:attr"] = 1, ["py:obj"] = 1, ["py:mod"] = 1, ["py:type"] = 1,
	any = 1, ["py:deco"] = 1, deco = 1,
}
local C_ROLES = {
	["c:func"] = 1, ["c:macro"] = 1, ["c:type"] = 1, ["c:data"] = 1, ["c:member"] = 1,
	["c:struct"] = 1, ["c:union"] = 1, ["c:enum"] = 1, ["c:enumerator"] = 1, ["c:var"] = 1,
	["c:expr"] = 1, ["c:texpr"] = 1, ["c:id"] = 1, ["cpp:func"] = 1, ["cpp:class"] = 1,
	["cpp:type"] = 1, ["cpp:member"] = 1, ["cpp:var"] = 1, ["cpp:enum"] = 1, ["cpp:expr"] = 1,
	["cpp:any"] = 1, ["cpp:struct"] = 1, ["cpp:concept"] = 1, ["cpp:texpr"] = 1,
	["cpp:enumerator"] = 1, ["js:func"] = 1, ["js:meth"] = 1, ["js:class"] = 1,
	["js:data"] = 1, ["js:attr"] = 1, ["js:mod"] = 1,
}
local CODE_ROLES = {
	kbd = 1, file = 1, samp = 1, literal = 1, code = 1, regexp = 1, token = 1, keyword = 1,
	makevar = 0, option = 1, envvar = 1, program = 0, command = 0, ["std:option"] = 1,
	["std:envvar"] = 1, confval = 1, ["rst:dir"] = 1, ["rst:role"] = 1, qapi = 1,
	["c:texpr"] = 1, opcode = 1, pdbcmd = 1, monitoring = 1, ["sx-code"] = 1,
	["std:token"] = 1, ["2to3fixer"] = 1, ["cmake:command"] = 1, ["cmake:variable"] = 1,
}
local STRONG_ROLES = { program = 1, command = 1, makevar = 1 }
local EMPH_ROLES = {
	dfn = 1, mailheader = 1, mimetype = 1, newsgroup = 1, ["title-reference"] = 1, emphasis = 1,
	t = 1, title = 1, i = 1,
}
local TEXT_ROLES = { guilabel = 1, menuselection = 1, abbr = 1, sub = 1, sup = 1, ["sx-text"] = 1 }

-- dotted suffix -> ids ending in "." .. suffix (built once, after pass 1)
local suffix_index = nil
local function build_suffix_index()
	suffix_index = {}
	for _, id in ipairs(known_list) do
		local pos = 1
		while true do
			local d = id:find(".", pos, true)
			if not d then
				break
			end
			local suf = id:sub(d + 1)
			local t = suffix_index[suf]
			if not t then
				t = {}
				suffix_index[suf] = t
			end
			t[#t + 1] = id
			pos = d + 1
		end
	end
end

local function resolve_py(target)
	target = target:gsub("%(%)$", "")
	if known[target] then
		return target
	end
	if not suffix_index then
		build_suffix_index()
	end
	local hits = suffix_index[target]
	if hits and #hits == 1 then
		return hits[1]
	end
	return nil
end

local function resolve_c(target)
	target = target:gsub("%(%)$", ""):gsub("^struct%s+", ""):gsub("^union%s+", ""):gsub("^enum%s+", "")
	local i = "c." .. target
	if known[i] then
		return i
	end
	if not suffix_index then
		build_suffix_index()
	end
	for _, id in ipairs(suffix_index[target] or {}) do
		if id:sub(1, 2) == "c." then
			return id
		end
	end
	return nil
end

local function role_inlines(role, text)
	local r = role:lower()
	if r:match("^py:") and not PY_ROLES[r] then
		r = r:sub(4)
	end
	local title, target, has_title = split_title(text)
	if r == "sx-fnref" then
		return fn_reference(text)
	end
	if r == "pep" or r == "rfc" or r == "pep-reference" or r == "rfc-reference" then
		local num, frag = target:match("^(%d+)(#?.*)$")
		if not num then
			return { pandoc.Str(text) }
		end
		local url, label
		if r:sub(1, 3) == "pep" then
			url = string.format("https://peps.python.org/pep-%04d/", tonumber(num))
			label = "PEP " .. num
		else
			url = string.format("https://datatracker.ietf.org/doc/html/rfc%d.html", tonumber(num))
			label = "RFC " .. num
		end
		if frag ~= "" then
			url = url .. frag
			if not has_title then
				label = label .. frag
			end
		end
		-- Sphinx gives the PEP/RFC role an index entry (an index-N target)
		return { anc("index-?"), pandoc.Link({ pandoc.Strong(text_inlines(has_title and title or label)) }, url) }
	end
	if r == "ref" or r == "std:ref" or r == "numref" or r == "keyword" and false then
		local label = target:gsub("^!", ""):gsub("^~", "")
		local i = du_make_id(label)
		local id = known[i] and i or alias[label]
		local disp = has_title and title or (id and id_text[id]) or label
		if r == "numref" then
			disp = disp:gsub("%%s", ""):gsub("{number}", ""):gsub("{name}", "")
		end
		if id and known[id] then
			return { pandoc.Link(text_inlines(disp), "#" .. id) }
		end
		return text_inlines(disp)
	end
	if r == "term" then
		local i = sx_make_id("term-" .. target)
		local id = known[i] and i or alias["term-" .. target]
		local disp = has_title and title or target
		if id then
			return { pandoc.Link(text_inlines(disp), "#" .. id) }
		end
		return text_inlines(disp)
	end
	if r == "math" then
		return { pandoc.Math("InlineMath", text) }
	end
	if r == "manpage" then
		local disp = has_title and title or target
		local url = conf.manpages_url
		if url and url ~= pandoc.null and url ~= "" then
			local page, sec = target:match("^(.-)%((%w+)%)$")
			local u = url:gsub("{path}", target):gsub("{page}", page or target):gsub("{section}", sec or "")
			return { pandoc.Link({ pandoc.Emph(text_inlines(disp)) }, u) }
		end
		return { pandoc.Emph(text_inlines(disp)) }
	end
	if r == "abbr" then
		local a, expl = text:match("^(.-)%s*%((.*)%)%s*$")
		if a and a ~= "" then
			local inl = text_inlines(a)
			inl[#inl + 1] = pandoc.Space()
			for _, x in ipairs(text_inlines("(" .. expl .. ")")) do
				inl[#inl + 1] = x
			end
			return inl
		end
		return text_inlines(text)
	end
	if r == "menuselection" then
		local s = text:gsub("%s*%-%->%s*", " \u{2023} "):gsub("&(%w)", "%1"):gsub("&&", "&")
		return text_inlines(s)
	end
	if r == "guilabel" then
		return text_inlines((text:gsub("&(%w)", "%1"):gsub("&&", "&")))
	end
	if r == "kbd" then
		-- Sphinx's kbd role: one key per <kbd>, the separators between
		local parts = {}
		local rest = text
		local out = {}
		local pos = 1
		while true do
			local s, e = rest:find("[%-+^%s]+", pos)
			while s and (s == 1 or e == #rest) do
				s, e = rest:find("[%-+^%s]+", e + 1)
			end
			if not s then
				break
			end
			out[#out + 1] = pandoc.Code(rest:sub(pos, s - 1))
			local sep = rest:sub(s, e)
			out[#out + 1] = sep:match("^%s+$") and pandoc.Space() or pandoc.Str(sep)
			pos = e + 1
		end
		out[#out + 1] = pandoc.Code(rest:sub(pos))
		local _ = parts
		return out
	end
	if r == "samp" or r == "file" then
		return { pandoc.Code((text:gsub("\\{", "\0"):gsub("[{}]", ""):gsub("%z", "{"))) }
	end
	if r == "source" then
		local url = "https://github.com/python/cpython/tree/main/" .. target
		return { pandoc.Link(text_inlines(has_title and title or target), url) }
	end
	if r == "gh" or r == "issue" or r == "pypi" or r == "cve" or r == "cwe" or r == "commit" then
		local urls = {
			gh = { "https://github.com/python/cpython/issues/%s", "gh-%s" },
			issue = { "https://bugs.python.org/issue?@action=redirect&bpo=%s", "bpo-%s" },
			pypi = { "https://pypi.org/project/%s/", "%s" },
			cve = { "https://www.cve.org/CVERecord?id=CVE-%s", "CVE %s" },
			cwe = { "https://cwe.mitre.org/data/definitions/%s.html", "CWE %s" },
			commit = { "https://github.com/python/cpython/commit/%s", "%s" },
		}
		local u = urls[r]
		return { pandoc.Link(text_inlines(has_title and title or u[2]:format(target)), u[1]:format(target)) }
	end
	if r == "index" then
		local inl = has_title and text_inlines(title) or text_inlines(target)
		table.insert(inl, 1, anc("index-?"))
		return inl
	end
	if TEXT_ROLES[r] then
		return text_inlines(has_title and title or target)
	end
	if EMPH_ROLES[r] then
		return { pandoc.Emph(text_inlines(has_title and title or target)) }
	end
	if STRONG_ROLES[r] then
		return { pandoc.Strong(text_inlines(has_title and title or target)) }
	end
	if r == "strong" then
		return { pandoc.Strong(text_inlines(text)) }
	end
	if r == "doc" then
		return text_inlines(has_title and title or target)
	end
	-- cross-references: code, linked when the target is on this page
	local plain = target
	local nolink = false
	if plain:sub(1, 1) == "!" then
		plain = plain:sub(2)
		nolink = true
	end
	-- a leading "." only widens Sphinx's search
	if plain:sub(1, 1) == "." then
		plain = plain:sub(2)
	elseif plain:sub(1, 2) == "~." then
		plain = "~" .. plain:sub(3)
	end
	local disp = plain
	if plain:sub(1, 1) == "~" then
		plain = plain:sub(2)
		disp = plain:match("([^.:]+)$") or plain
		if plain:match("::") then
			disp = plain:match("([^:]+)$") or plain
		end
		-- keep a trailing call
		if plain:match("%(%)$") then
			disp = (plain:gsub("%(%)$", "")):match("([^.:]+)$") .. "()"
		end
	end
	if has_title then
		disp = title
	elseif PAREN_ROLES[r] and conf.add_function_parentheses ~= false and not disp:match("%)$") then
		disp = disp .. "()"
	end
	local id
	if not nolink then
		if r == "mod" then
			id = known["module-" .. plain] and ("module-" .. plain) or nil
		elseif PY_ROLES[r] then
			id = resolve_py(plain)
		elseif C_ROLES[r] then
			id = resolve_c(plain)
		elseif r == "option" or r == "std:option" then
			local opt = plain
			local cands = { sx_make_id("cmdoption-" .. opt:gsub("%s+", "-")) }
			local o = opt:match("(%S+)$")
			if o then
				local suffix = sx_make_id("cmdoption-" .. o):gsub("^cmdoption%-", "")
				for _, k in ipairs(known_list) do
					if k:match("^cmdoption%-") and (k == "cmdoption-" .. suffix or k:sub(-(#suffix + 1)) == "-" .. suffix) then
						cands[#cands + 1] = k
					end
				end
			end
			for _, c in ipairs(cands) do
				if known[c] then
					id = c
					break
				end
			end
		elseif r == "envvar" or r == "std:envvar" then
			id = known["envvar-" .. plain] and ("envvar-" .. plain) or nil
		end
	end
	local inl
	if r == "envvar" or r == "std:envvar" then
		-- an index entry too
		local c = { pandoc.Code(disp) }
		if id then
			return { anc("index-?"), pandoc.Link(c, "#" .. id) }
		end
		return { anc("index-?"), c[1] }
	end
	if r == "c:expr" or r == "cpp:expr" or r == "c:texpr" or r == "cpp:texpr" then
		disp = has_title and title or target
	end
	if STRONG_ROLES[r] then
		inl = { pandoc.Strong(text_inlines(disp)) }
	else
		inl = { pandoc.Code(disp) }
	end
	if id then
		return { pandoc.Link(inl, "#" .. id) }
	end
	return inl
end

local function default_role_inlines(span)
	local dr = conf.default_role
	local text = stringify(span.content)
	if dr and dr ~= pandoc.null and dr ~= "" then
		if dr == "any" or dr == "py:obj" or dr == "obj" then
			-- "any": a cross-reference to whatever the name is; code
			local title, target, has = split_title(text)
			local disp = has and title or target:gsub("^[!~]", "")
			local id = resolve_py(target:gsub("^[!~]", "")) or resolve_c(target:gsub("^[!~]", ""))
			local c = { pandoc.Code(disp) }
			if id then
				return { pandoc.Link(c, "#" .. id) }
			end
			return c
		end
		return role_inlines(dr, text)
	end
	return { pandoc.Emph(span.content) }
end

local SMART_Q = false

local BAR_PH, UNDERSCORE_PH = "\u{E009}", "\u{E00A}"

local function unplace(t)
	if t:find(BAR_PH, 1, true) or t:find(UNDERSCORE_PH, 1, true) then
		return (t:gsub(BAR_PH, "|"):gsub(UNDERSCORE_PH, "_"))
	end
	return t
end

local function fix_inlines(inl)
	for _, x in ipairs(inl) do
		if x.t == "Str" or x.t == "Code" then
			x.text = unplace(x.text)
		end
	end
	-- "<https://x>" / "<a@b>" in the source: docutils links the address and
	-- keeps the brackets, which the sites write as an autolink
	local k = 1
	while k <= #inl - 2 do
		local a, l, c = inl[k], inl[k + 1], inl[k + 2]
		if a.t == "Str" and a.text:sub(-1) == "<" and l.t == "Link" and c.t == "Str" and c.text:sub(1, 1) == ">"
			and #l.content == 1 and l.content[1].t == "Str"
			and (l.target == l.content[1].text or l.target == "mailto:" .. l.content[1].text) then
			l.classes = { "autolink" }
			a.text = a.text:sub(1, -2)
			c.text = c.text:sub(2)
			if a.text == "" then
				table.remove(inl, k)
				k = k - 1
			end
			if c.text == "" then
				table.remove(inl, k + 2)
			end
		end
		k = k + 1
	end
	local out = {}
	for _, x in ipairs(inl) do
		if x.t == "Code" and x.attributes and x.attributes.role and x.attributes.role ~= "sx-fnback" then
			for _, y in ipairs(role_inlines(x.attributes.role, x.text)) do
				out[#out + 1] = y
			end
		elseif x.t == "Code" and has_class(x, "interpreted-text") then
			out[#out + 1] = pandoc.Code(x.text)
		elseif x.t == "Span" and has_class(x, "title-ref") then
			for _, y in ipairs(default_role_inlines(x)) do
				out[#out + 1] = y
			end
		elseif x.t == "Span" and x.identifier ~= "" then
			local i = du_make_id(x.identifier)
			if i ~= "" then
				register(i)
				alias[x.identifier] = i
				out[#out + 1] = anc(i)
			end
			for _, y in ipairs(x.content) do
				out[#out + 1] = y
			end
		elseif x.t == "Link" and x.target:match("^##SUBST##") then
			for _, y in ipairs(text_inlines((x.target:gsub("^##SUBST##", ""):gsub("|", "")))) do
				out[#out + 1] = y
			end
		elseif x.t == "Link" and x.target:match("^##NOTE##") then
			-- pandoc drops the space before a footnote reference; Sphinx
			-- keeps it ("word [1]")
			local prev = out[#out]
			if prev and prev.t == "Str" and not prev.text:match("[%(%[{'\"\u{201C}\u{2018}/]$") then
				out[#out + 1] = pandoc.Space()
			end
			for _, y in ipairs(fn_reference(x.target:sub(9))) do
				out[#out + 1] = y
			end
		elseif x.t == "Link" and x.target == "" and #x.content == 1 and x.content[1].t == "Str"
			and x.content[1].text:match("^%[[^%]]+%]$") then
			-- a citation reference ([Frie09]_)
			local label = x.content[1].text:sub(2, -2)
			for _, y in ipairs(fn_reference(label)) do
				out[#out + 1] = y
			end
		elseif x.t == "Link" and has_class(x, "citation") then
			local label = stringify(x.content):gsub("^%[", ""):gsub("%]$", "")
			for _, y in ipairs(fn_reference(label)) do
				out[#out + 1] = y
			end
		elseif x.t == "RawInline" then
			-- html / latex inline: dropped like the writer would
		elseif x.t == "Note" then
			-- a note pandoc made itself (should not happen): keep the text
			out[#out + 1] = pandoc.Str(" (")
			for _, y in ipairs(text_inlines(stringify(x.content))) do
				out[#out + 1] = y
			end
			out[#out + 1] = pandoc.Str(")")
		elseif x.t == "Str" and x.text:find("<", 1, true) and (x.text:match("<%a[%w+.-]*://[^<>%s]+>")
			or x.text:match("<[%w._%%+-]+@[%w.-]+%.%a+>")) then
			-- "<https://x>" / "<a@b>": docutils links the address and keeps
			-- the brackets; the sites write that as an autolink
			local rest = x.text
			while true do
				local a, b, inner = rest:find("<(%a[%w+.-]*://[^<>%s]+)>")
				local a2, b2, mail = rest:find("<([%w._%%+-]+@[%w.-]+%.%a+)>")
				if a2 and (not a or a2 < a) then
					a, b, inner = a2, b2, mail
				end
				if not a then
					break
				end
				if a > 1 then
					out[#out + 1] = pandoc.Str(rest:sub(1, a - 1))
				end
				local target = inner:match("://") and inner or ("mailto:" .. inner)
				out[#out + 1] = pandoc.Link({ pandoc.Str(inner) }, target, "", pandoc.Attr("", { "autolink" }))
				rest = rest:sub(b + 1)
			end
			if rest ~= "" then
				out[#out + 1] = pandoc.Str(rest)
			end
		elseif SMART_Q and x.t == "Str" then
			out[#out + 1] = pandoc.Str((x.text:gsub("\u{2014}", "---"):gsub("\u{2013}", "--"):gsub("\u{2026}", "...")))
		else
			out[#out + 1] = x
		end
	end
	return out
end

-- ── the kernel's automarkup extension ────────────────────────────────────
-- Documentation/sphinx/automarkup.py turns "name()" into a code span (a C
-- function cross-reference), "struct foo" likewise, and a path to another
-- document into a link with that document's title.

local SKIPFUNCS = { open = 1, close = 1, read = 1, write = 1, fcntl = 1, mmap = 1, select = 1,
	poll = 1, fork = 1, execve = 1, clone = 1, ioctl = 1, socket = 1 }
local SKIPNAMES = { ["for"] = 1, ["if"] = 1, register = 1, sizeof = 1, struct = 1, unsigned = 1 }
local SKIPIDENT = { that = 1, which = 1, where = 1, whose = 1 }

local function is_adorn(l)
	local c = l:sub(1, 1)
	if c == "" or not c:match("%p") then
		return false
	end
	return l:match("^" .. c:gsub("%p", "%%%0") .. "+%s*$") ~= nil and #l:gsub("%s+$", "") >= 2
end

local function file_title(path)
	local fh = io.open(path, "r")
	if not fh then
		return nil
	end
	local lines = {}
	for l in fh:lines() do
		lines[#lines + 1] = l
		if #lines > 400 then
			break
		end
	end
	fh:close()
	local function clean(t)
		t = t:gsub("^%s+", ""):gsub("%s+$", "")
		t = t:gsub(":[%w:+.-]+:`([^`]*)`", "%1"):gsub("``", "")
		return t
	end
	for k = 1, #lines - 1 do
		local a, b = lines[k], lines[k + 1]
		if is_adorn(a) and k + 2 <= #lines and is_adorn(lines[k + 2]) and b:match("%S") then
			return clean(b)
		end
		if a:match("%S") and not a:match("^%s") and not a:match("^%.%.") and not is_adorn(a)
			and is_adorn(b) then
			local tl = utf8.len((a:gsub("%s+$", ""))) or #a
			if #(b:gsub("%s+$", "")) >= tl then
				return clean(a)
			end
		end
	end
	return nil
end

local function dirname(p)
	return p:match("^(.*)/[^/]*$") or "."
end

local function normpath(p)
	local parts = {}
	for seg in p:gmatch("[^/]+") do
		if seg == ".." then
			if #parts > 0 then
				table.remove(parts)
			end
		elseif seg ~= "." then
			parts[#parts + 1] = seg
		end
	end
	return (p:sub(1, 1) == "/" and "/" or "") .. table.concat(parts, "/")
end

local function relpath(target, fromdir)
	local a, b = {}, {}
	for s in target:gmatch("[^/]+") do
		a[#a + 1] = s
	end
	for s in fromdir:gmatch("[^/]+") do
		b[#b + 1] = s
	end
	local i = 1
	while i <= #a and i <= #b and a[i] == b[i] do
		i = i + 1
	end
	local out = {}
	for _ = i, #b do
		out[#out + 1] = ".."
	end
	for k = i, #a do
		out[#out + 1] = a[k]
	end
	return table.concat(out, "/")
end

local function automarkup_text(text)
	-- -> list of {kind, text[, url]} pieces
	local found = {}
	local function add(s, e, kind, t, url)
		found[#found + 1] = { s = s, e = e, kind = kind, t = t, url = url }
	end
	local pos = 1
	while true do
		local s, e, name = text:find("%f[%w_]([%a_][%w_]+)%(%)", pos)
		if not s then
			break
		end
		if not SKIPFUNCS[name] then
			add(s, e, "code", text:sub(s, e))
		end
		pos = e + 1
	end
	for _, kw in ipairs({ "struct", "union", "enum", "typedef" }) do
		pos = 1
		while true do
			local s, e, name = text:find("%f[%w_]" .. kw .. "%s+([%a_][%w_]*)", pos)
			if not s then
				break
			end
			if not SKIPNAMES[name] and not SKIPIDENT[name] then
				add(s, e, "code", text:sub(s, e))
			end
			pos = e + 1
		end
	end
	pos = 1
	while true do
		local s, e, rev = text:find("%f[%w]commit%s+(%x%x%x%x%x%x%x%x%x%x%x%x%x*)%f[^%x]", pos)
		if not s then
			break
		end
		if #rev <= 40 then
			add(s, e, "link", text:sub(s, e), "https://git.kernel.org/torvalds/c/" .. rev)
		end
		pos = e + 1
	end
	if conf.src and conf.root then
		pos = 1
		while true do
			local s, e, path, ext = text:find("([%w_%-/]+)%.([rt][sx]t)%f[^%w_]", pos)
			if not s then
				break
			end
			-- "../" segments in front (the kernel's ((\.\./)*[\w\-/]+))
			while s > 3 and text:sub(s - 3, s - 1) == "../" do
				s = s - 3
				path = "../" .. path
			end
			if ext == "rst" or ext == "txt" then
				local file
				if path:match("^Documentation/") then
					file = normpath(dirname(conf.root) .. "/" .. path .. "." .. ext)
				elseif not path:match("^%.?/") or path:match("^%.%./") then
					file = normpath(dirname(conf.src) .. "/" .. path .. "." .. ext)
				end
				if file and file ~= conf.src then
					local title = file_title(file)
					if title then
						add(s, e, "link", title, relpath(file, dirname(conf.src)))
					end
				end
			end
			pos = e + 1
		end
	end
	table.sort(found, function(x, y)
		return x.s < y.s or (x.s == y.s and x.e > y.e)
	end)
	local pieces, last = {}, 1
	for _, f in ipairs(found) do
		if f.s >= last then
			if f.s > last then
				pieces[#pieces + 1] = { "text", text:sub(last, f.s - 1) }
			end
			pieces[#pieces + 1] = { f.kind, f.t, f.url }
			last = f.e + 1
		end
	end
	if last <= #text then
		pieces[#pieces + 1] = { "text", text:sub(last) }
	end
	return pieces, #found > 0
end

local function automarkup_inlines(inl)
	local out = {}
	local run = {}
	local function flush()
		if #run == 0 then
			return
		end
		local buf = {}
		for _, x in ipairs(run) do
			buf[#buf + 1] = x.t == "Str" and x.text or " "
		end
		local text = table.concat(buf)
		local pieces, any = automarkup_text(text)
		if not any then
			for _, x in ipairs(run) do
				out[#out + 1] = x
			end
		else
			for _, pc in ipairs(pieces) do
				if pc[1] == "text" then
					local t = pc[2]
					local first = true
					for chunk in (t .. " "):gmatch("([^ ]*) ") do
						if not first then
							out[#out + 1] = pandoc.Space()
						end
						if chunk ~= "" then
							out[#out + 1] = pandoc.Str(chunk)
						end
						first = false
					end
				elseif pc[1] == "code" then
					out[#out + 1] = pandoc.Code(pc[2])
				else
					out[#out + 1] = pandoc.Link(text_inlines(pc[2]), pc[3])
				end
			end
		end
		run = {}
	end
	for _, x in ipairs(inl) do
		if x.t == "Str" or x.t == "Space" or x.t == "SoftBreak" then
			run[#run + 1] = x
		else
			flush()
			if x.t == "Emph" or x.t == "Strong" or x.t == "Span" or x.t == "Quoted" then
				x.content = automarkup_inlines(x.content)
			end
			out[#out + 1] = x
		end
	end
	flush()
	return out
end

local function fix_link(l)
	local t = l.target
	-- a bare URL in the source: plain text, as the built sites show it
	if has_class(l, "autolink") then
		l.classes = {}
		return l
	end
	if (t:match("^%a[%w+.-]*:") and stringify(l.content) == t or t == "mailto:" .. stringify(l.content))
		and #l.content == 1 and l.content[1].t == "Str" then
		return pandoc.Str(l.content[1].text)
	end
	if t:sub(1, 1) ~= "#" then
		return l
	end
	local frag = t:sub(2)
	if known[frag] then
		return l
	end
	local i = alias[frag] or du_make_id(frag)
	if known[i] then
		l.target = "#" .. i
	elseif alias[frag] then
		l.target = "#" .. alias[frag]
	end
	return l
end

function Pandoc(doc)
	local c = doc.meta.rst_conf and stringify(doc.meta.rst_conf) or "{}"
	local ok, v = pcall(pandoc.json.decode, c, false)
	conf = ok and type(v) == "table" and v or {}
	for k, val in pairs(conf) do
		if type(val) ~= "string" and type(val) ~= "boolean" and type(val) ~= "number" then
			conf[k] = nil -- JSON null
		end
	end
	SMART_Q = type(conf.smartquotes_action) == "string" and not conf.smartquotes_action:match("D")
	collect_footnotes(doc.blocks)
	local blocks = walk_blocks(doc.blocks)
	local d = pandoc.Pandoc(blocks, pandoc.Meta({}))
	-- pass 2: inlines (roles need every id of the page)
	build_suffix_index()
	d = d:walk({
		Inlines = fix_inlines,
	})
	if conf.project == "The Linux Kernel" then
		local function am(b)
			b.content = automarkup_inlines(b.content)
			return b
		end
		d = d:walk({ Para = am, Plain = am })
	end
	-- one last walk: internal links onto our ids, the doctest marker class
	-- off, index-N targets numbered in document order (index directives,
	-- :index:, :pep:, :rfc:, :envvar:), footnote definitions given the id of
	-- their first reference
	local index_n = 0
	local placeholder = ANC_OPEN .. "index-?" .. ANC_CLOSE
	d = d:walk({
		Link = fix_link,
		CodeBlock = function(x)
			x.text = unplace(x.text)
			if has_class(x, "doctest") then
				local cl = {}
				for _, c in ipairs(x.classes) do
					if c ~= "doctest" then
						cl[#cl + 1] = c
					end
				end
				x.classes = cl
			end
			return x
		end,
		Str = function(x)
			if x.text:find(placeholder, 1, true) then
				x.text = x.text:gsub(ANC_OPEN .. "index%-%?" .. ANC_CLOSE, function()
					local i = "index-" .. index_n
					index_n = index_n + 1
					return ANC_OPEN .. i .. ANC_CLOSE
				end)
				return x
			end
		end,
		Code = function(x)
			if x.attributes.role == "sx-fnback" then
				local rec = fn_order[tonumber(x.text)]
				if rec and rec.refs[1] then
					return { pandoc.Str("["), pandoc.Link({ pandoc.Str(rec.num) }, "#" .. rec.refs[1]), pandoc.Str("]") }
				end
				return pandoc.Str("[" .. (rec and rec.num or "?") .. "]")
			end
		end,
	})
	return d
end
