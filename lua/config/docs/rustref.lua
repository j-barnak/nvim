-- The Rust Reference's generated pages, made in the viewer. The book is read
-- from its mdBook source (Resources/docs/rust/reference/src, or the cache
-- clone), where two pages hold only a directive that the book's mdBook
-- preprocessor (mdbook-spec) expands when the site is built:
--   grammar.md       "{{ grammar-summary }}": every ```grammar block of the
--                    book, page by page in SUMMARY.md order. Made here the same
--                    way: a heading per page (a link to it), then its blocks.
--   test-summary.md  "{{summary-table}}": counts from rustc's own test suite,
--                    which is not here; a one-line note and the online page.
-- Used by docs.lua's M._shown (the page and its preview alike).
local R = {}

local TEST_SUMMARY_URL = "https://doc.rust-lang.org/nightly/reference/test-summary.html"

-- The pages of SUMMARY.md, in order: { title, rel } (each once).
local function summary_pages(dir)
	local ok, lines = pcall(vim.fn.readfile, dir .. "/SUMMARY.md")
	local out, seen = {}, {}
	for _, l in ipairs(ok and lines or {}) do
		for title, rel in l:gmatch("%[([^%]]+)%]%(([^)%s]+%.md)%)") do
			if not seen[rel] then
				seen[rel] = true
				out[#out + 1] = { title = title, rel = rel }
			end
		end
	end
	return out
end

-- The ```grammar blocks of one page, fences included, in page order (a
-- grammar fence quoted inside another fenced block is not one).
local function grammar_blocks(file)
	local ok, lines = pcall(vim.fn.readfile, file)
	local blocks, cur, state, fence = {}, nil, nil, nil
	for _, l in ipairs(ok and lines or {}) do
		local f, info = l:match("^%s*([`~][`~][`~]+)%s*(%S*)")
		if state == nil then
			if f then
				state, fence = info:match("^grammar") and "g" or "o", f
				cur = state == "g" and { l } or nil
			end
		else
			if state == "g" then
				cur[#cur + 1] = l
			end
			if f and info == "" and f:sub(1, 1) == fence:sub(1, 1) and #f >= #fence then
				if state == "g" then
					blocks[#blocks + 1] = cur
				end
				state, cur, fence = nil, nil, nil
			end
		end
	end
	return blocks
end

-- `lines` of the page `path`, with a generated section made (unchanged for
-- every other page).
function R.expand(path, lines)
	if not (path and lines) or not path:match("/reference/src/[%w-]+%.md$") then
		return lines
	end
	local base = vim.fs.basename(path)
	if base == "grammar.md" then
		for i, l in ipairs(lines) do
			if l:match("^%s*{{%s*grammar%-summary%s*}}%s*$") then
				local dir = vim.fs.dirname(path)
				local out = {}
				for _, p in ipairs(summary_pages(dir)) do
					local blocks = grammar_blocks(dir .. "/" .. p.rel)
					if #blocks > 0 then
						out[#out + 1] = "## [" .. p.title .. "](" .. p.rel .. ")"
						for _, b in ipairs(blocks) do
							out[#out + 1] = ""
							vim.list_extend(out, b)
						end
						out[#out + 1] = ""
					end
				end
				if #out == 0 then
					return lines
				end
				local res = vim.list_slice(lines, 1, i - 1)
				vim.list_extend(res, out)
				vim.list_extend(res, vim.list_slice(lines, i + 1))
				return res
			end
		end
	elseif base == "test-summary.md" then
		for i, l in ipairs(lines) do
			if l:match("^%s*{{%s*summary%-table%s*}}%s*$") then
				local res = vim.deepcopy(lines)
				res[i] = "*The table is generated from rustc's test suite when the book is built; it is online: <"
					.. TEST_SUMMARY_URL .. ">.*"
				return res
			end
		end
	end
	return lines
end

R._summary_pages, R._grammar_blocks = summary_pages, grammar_blocks
return R
