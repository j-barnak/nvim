-- Standard ML (Millet). Built from source with cargo (it needs the nightly
-- toolchain); cargo installs the binary as `millet-ls`, while the stock
-- config expects `millet`, so either name is accepted.
--
-- Millet analyses a project from its root: the directory holding a
-- millet.toml, or a single .cm (SML/NJ) or .mlb (MLton / MLKit) file. The
-- stock config only looks for millet.toml. A file with none of those above
-- it is opened with no root at all (syntax-level help only); handing Millet
-- a root that has no project file, such as a bare .git directory, makes it
-- raise a "no *.cm, *.mlb, or millet.toml" prompt on every file.

---@type vim.lsp.Config
return {
	cmd = { vim.fn.executable("millet") == 1 and "millet" or "millet-ls" },
	root_dir = function(bufnr, on_dir)
		on_dir(vim.fs.root(bufnr, function(name)
			return name == "millet.toml" or name:match("%.cm$") ~= nil or name:match("%.mlb$") ~= nil
		end))
	end,
}
