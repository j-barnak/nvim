-- One-row, never-blocking messages for :Docs.
local Msg = {}

-- Every :Docs message (docs.lua and lua/config/docs/*.lua as M.notify, the
-- source explorer and the docs language server) goes through notify, never
-- vim.notify directly: with cmdheight=0 a message of more than one screen row (several lines, or one
-- line wider than the screen), or any message given while a typed command
-- still holds the command line (state() has "s": ":DocsSymbol x" then
-- "Docs: no symbol index for x"), stopped everything at "Press ENTER or type
-- command to continue". So the text is made one row (newlines become " · ",
-- runs of blanks one space, cut to the screen width with "…") and, while the
-- command line is still up, given once it has gone (vim.schedule). Reports
-- longer than a row belong in a page (:DocsReport), not in a message.
Msg.notify = function(msg, level, opts)
	msg = tostring(msg or ""):gsub("%s*\n[%s\n]*", " · "):gsub("%s+", " ")
	msg = vim.trim(msg):gsub(" ·$", "")
	local w = math.max(20, vim.o.columns - 2)
	if vim.fn.strdisplaywidth(msg) > w then
		local cut = msg
		while vim.fn.strdisplaywidth(cut) > w - 1 do
			cut = vim.fn.strcharpart(cut, 0, vim.fn.strchars(cut) - math.max(1, vim.fn.strdisplaywidth(cut) - w + 1))
		end
		msg = vim.trim(cut) .. "…"
	end
	if vim.fn.state():find("s", 1, true) then
		return vim.schedule(function() Msg.give(msg, level, opts) end)
	end
	Msg.give(msg, level, opts)
end
-- Neovim's own vim.notify gives an ERROR as an error message (err=true),
-- which always waits for ENTER: given as an ordinary message in ErrorMsg
-- instead (kept in :messages). A replaced vim.notify (a notifier plugin, a
-- test's capture) gets every level as it is.
Msg.give = function(msg, level, opts)
	local src = debug.getinfo(vim.notify, "S").source or ""
	if level == vim.log.levels.ERROR and (src:find("vim/_core/editor", 1, true) or src:find("vim/_editor", 1, true)) then
		return vim.api.nvim_echo({ { msg, "ErrorMsg" } }, true, {})
	end
	vim.notify(msg, level, opts)
end

-- A status report several rows long (:DocsLsp status, :SrcPrepare status), asked
-- for and read on the spot: shown in a small float (q or <Esc> closes it, as
-- does leaving it) instead of a multi-line message that waits for ENTER.
Msg.report = function(lines, title)
	local w = 20
	for _, l in ipairs(lines) do
		w = math.max(w, vim.fn.strdisplaywidth(l))
	end
	w = math.min(w, math.max(20, vim.o.columns - 6))
	local h = math.min(#lines, math.max(1, vim.o.lines - 6))
	local buf = vim.api.nvim_create_buf(false, true)
	vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
	vim.bo[buf].modifiable = false
	vim.bo[buf].bufhidden = "wipe"
	local win = vim.api.nvim_open_win(buf, true, {
		relative = "editor", style = "minimal", border = "rounded",
		width = w, height = h, row = math.max(0, math.floor((vim.o.lines - h) / 2) - 1),
		col = math.floor((vim.o.columns - w) / 2),
		title = title and (" " .. title .. "  (q closes) ") or " q closes ", title_pos = "center",
	})
	local function close()
		pcall(vim.api.nvim_win_close, win, true)
	end
	for _, k in ipairs({ "q", "<Esc>" }) do
		vim.keymap.set("n", k, close, { buffer = buf, nowait = true, silent = true })
	end
	vim.api.nvim_create_autocmd("WinLeave", { buffer = buf, once = true, callback = close })
	return win
end

return Msg
