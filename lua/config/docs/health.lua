-- :checkhealth config.docs
-- Reports which external tools the :Docs providers can use, and whether the
-- committed (frozen) library is present. Nothing here is required at startup;
-- each provider degrades to a notify when its tool is missing.
local M = {}

local have = require("config.util").have

-- tool -> what it enables (missing = that feature is unavailable, not an error)
local TOOLS = {
	-- Not required: pick_files falls back to fdfind, then to a plain `find`
	-- (slower, no .gitignore handling) when fd is missing.
	{ "fd", "fast file pickers (books, docs, source); find is the fallback" },
	{ "git", "cloning/updating the live doc repos (kernel, QEMU, Ghidra, ...)" },
	{ "pandoc", "rendering .rst/.xml/.html docs and web articles" },
	{ "xmllint", "rustdoc page extraction (:DocsRust)" },
	{ "curl", "web providers and PDF spec downloads" },
	{ "mutool", "splitting PDF specs (C/C++/DWARF/ABI)" },
	{ "pdftotext", "extracting PDF spec text" },
	{ "pdfinfo", "PDF page counts for the spec splitter" },
	{ "man", "man 1-8, ld/as/elf/bash, binutils, NetBSD pages" },
	{ "col", "man page rendering (col -bx)" },
	{ "python3", "web article extraction, kernel-doc (recent trees)" },
	{ "perl", "kernel-doc on older kernel trees" },
	{ "makeinfo", "GCC internals/user/cpp manuals (texinfo)" },
	{ "ctags", ":Src source explorer tag index" },
	{ "sha256sum", "background pre-conversion of browsed .rst/.xml/.html sets (optional)" },
	{ "nice", "background pre-conversion runs at low priority (optional)" },
	{ "setsid", "background pre-conversion is killed cleanly on exit (optional)" },
	{ "timeout", "network fetches and man renders are capped at 60 s (optional)" },
	{ "xdg-open", "opening a figure when snacks.image is unavailable (optional)" },
}

function M.check()
	local health = vim.health
	health.start("External tools")
	for _, t in ipairs(TOOLS) do
		local bin, what, required = t[1], t[2], t[3]
		-- Debian/Ubuntu ship fd as fdfind; the pickers accept either.
		if have(bin) or (bin == "fd" and have("fdfind")) then
			health.ok(bin .. ": " .. what)
		elseif required then
			health.error(bin .. " missing: " .. what, { "Install " .. bin })
		else
			health.warn(bin .. " missing: " .. what)
		end
	end

	-- webextract.py (every live web fetch: LWN, the kernel-security and V8
	-- indexes, the ns-3 Doxygen pages) imports bs4; python3 alone is not enough.
	if have("python3") then
		vim.fn.system({ "python3", "-c", "import bs4" })
		if vim.v.shell_error == 0 then
			health.ok("python3 bs4: live web page extraction (webextract.py)")
		else
			health.warn("python3 bs4 missing: live web pages open in the browser instead", { "Install python3-bs4 (apt) or beautifulsoup4 (pip)" })
		end
	end

	health.start("Frozen library (Resources/docs, committed)")
	local fr = vim.fn.stdpath("config") .. "/Resources/docs"
	if vim.fn.isdirectory(fr) ~= 1 then
		health.error("Resources/docs not found at " .. fr, { "git checkout the repo's Resources/ tree" })
		return
	end
	local books = vim.fn.glob(fr .. "/books/*/*/.complete", false, true)
	health.ok(("%d books frozen (epub/pdf chapters)"):format(#books))
	local mdbooks = vim.fn.glob(fr .. "/rust/*/src", false, true)
	health.ok(("%d rust mdBooks frozen"):format(#mdbooks))
	-- Every frozen web provider, so a truncated or missing index is reported
	-- rather than passing silently.
	for _, w in ipairs({ { "learncpp", 356 }, { "osdev", 778 }, { "rayanfam", 8 }, { "herd7", 3 },
		{ "astra", 7 }, { "kernel-ctf", 10 },
		{ "packer", 18 }, { "snapshot-fuzzer", 13 }, { "kernel-labs", 27 },
		{ "slub", 14 }, { "kernel-internals", 482 }, { "kernel-exploitation", 77 },
		{ "llvm-tutorial", 15 }, { "browser-engineering", 24 }, { "learnopengl", 72 },
		{ "revers-hypervisor", 8 }, { "glibc", 775 },
		{ "elf-series", 6 }, { "glibc-malloc", 3 }, { "javascript-exploitation", 12 }, { "bootloader-articles", 9 }, { "binary-exploitation-dojo", 49 }, { "makefile-tutorial", 19 }, { "abs", 140 }, { "studyplan-pro-cpp", 128 }, { "studyplan-dsa", 69 }, { "qiling-docs", 23 }, { "capstone-docs", 12 }, { "rizin-book", 138 }, { "pwntools-docs", 77 }, { "lief-docs", 126 }, { "qbdi-docs", 32 }, { "qbindiff-docs", 24 }, { "drgn-docs", 30 }, { "triton-docs", 40 }, { "angr-docs", 44 }, { "frida-docs", 32 }, { "dynamorio-docs", 123 }, { "binja-user-docs", 49 }, { "binja-dev-docs", 24 }, { "rust-std", 2010 }, { "serde-guide", 38 }, { "dioxus-guide", 91 }, { "sel4-docs", 80 }, { "sel4-manual", 12 }, { "lazyfoo-sdl3", 21 }, { "qemu-internals", 15 }, { "jit-series", 4 }, { "bochs-docs", 99 }, { "emudev", 43 }, { "c10k", 1 }, { "systemd", 83 }, { "lkl", 10 }, { "bashguide", 13 }, { "fuzzingbook", 30 }, { "fuzzing-made-easy", 7 }, { "fuzzing-bitdefender", 2 }, { "afl-under-the-hood", 17 }, { "syzkaller-articles", 9 }, { "namespaces-lwn", 9 }, { "cgroups-lwn", 7 }, { "lwn-index", 5988 }, { "javascript-info", 175 }, { "testing-handbook", 70 }, { "fuzzing-101-libafl", 12 }, { "aflpp-articles", 20 }, { "wtf-articles", 5 }, { "docker", 9 }, { "podman", 214 }, { "ptrace-injection", 2 }, { "pcie-articles", 3 }, { "perf-wiki", 13 }, { "intel-pt-articles", 2 }, { "perf-ninja", 58 }, { "game-networking", 6 }, { "android-8ksec", 5 }, { "mie-8ksec", 2 }, { "advanced-frida-8ksec", 10 }, { "arm64-exploitation-8ksec", 10 }, { "page-cache", 10 }, { "write-your-own-allocators", 9 }, { "exploit-dev-mcgarr", 16 }, { "gem5", 94 }, { "linux-kernel-security", 1083 }, { "valgrind-quickstart", 6 }, { "valgrind-faq", 21 }, { "valgrind-manual", 13 }, { "styx-docs", 45 }, { "unicorn-articles", 4 }, { "decompilation-wiki", 73 }, { "writing-an-os-in-rust", 12 }, { "algorithmica-hpc", 82 }, { "software-foundations-lf", 21 }, { "lkmpg", 1 }, { "typeclassopedia", 1 }, { "hpbn", 18 }, { "cryptopals", 57 }, { "x86-insns", 1222 }, { "kafl-docs", 42 }, { "rbil", 214 }, { "mathematics-in-lean", 56 }, { "programming-z3", 68 }, { "coding-for-ssds", 6 }, { "miasm-docs", 150 }, { "maskray-linker", 55 }, { "cryptocoding", 12 } }) do
		local idx = fr .. "/" .. w[1] .. "/index.tsv"
		if vim.fn.filereadable(idx) == 1 then
			local n = #vim.fn.readfile(idx)
			health.ok(("%s: %d articles indexed"):format(w[1], n))
		else
			health.warn(w[1] .. " index missing: " .. idx)
		end
	end
	local cache = vim.fn.glob(fr .. "/.webcache/*.txt", false, true)
	health.ok(("%d frozen web articles cached"):format(#cache))
	local tools = vim.fn.isdirectory(vim.fn.stdpath("config") .. "/Resources/tools") == 1
	if tools then
		health.ok("Resources/tools present (builders for regenerating the library)")
	else
		health.warn("Resources/tools missing: PDF spec / doxygen builds need it")
	end

	-- The last :DocsUpdate and :DocsCheck (their JSON reports).
	health.start("Updates and checks (:DocsUpdate, :DocsCheck)")
	local st = vim.env.NVIM_DOCS_STATE
	local rdir = (st and st ~= "") and (vim.fs.normalize(st) .. "/docs-reports") or (vim.fn.stdpath("state") .. "/docs-reports")
	local function last(file, what, cmd)
		local f = rdir .. "/" .. file
		if vim.fn.filereadable(f) ~= 1 then
			return health.warn("no " .. what .. " has run yet", { "Run " .. cmd })
		end
		local ok, r = pcall(vim.json.decode, table.concat(vim.fn.readfile(f), "\n"))
		if not ok or type(r) ~= "table" then
			return health.warn(what .. ": unreadable report " .. f)
		end
		local when = os.date("%Y-%m-%d %H:%M", math.floor(tonumber(r.time) or 0))
		local age = math.floor((os.time() - (tonumber(r.time) or 0)) / 86400)
		if file == "latest.json" then
			local by, bad = {}, {}
			for _, t in ipairs(r.targets or {}) do
				local k = (t.status or "?"):match("^([^:]+)")
				by[k] = (by[k] or 0) + 1
				if k == "kept-old" then
					bad[#bad + 1] = t.target .. " (" .. t.status .. ")"
				end
			end
			local msg = string.format("last update %s%s (%d days ago): %d updated, %d unchanged, %d kept-old, %d skipped",
				when, r.dry_run and " (dry run)" or "", age, by.updated or 0, by.unchanged or 0, by["kept-old"] or 0, by.skipped or 0)
			if #bad > 0 then
				health.warn(msg, { "Kept their old copy: " .. table.concat(vim.list_slice(bad, 1, 8), ", ") .. (#bad > 8 and ", ..." or ""), ":DocsReport for the gates that failed" })
			elseif age > 60 then
				health.warn(msg, { "Run :DocsUpdate" })
			else
				health.ok(msg)
			end
		else
			local steps = {}
			for _, s in ipairs(r.steps or {}) do
				steps[#steps + 1] = s.name .. " " .. s.status
			end
			local msg = string.format("last check %s (%d days ago)%s: %s; %s", when, age, r.fast and " (fast)" or "",
				r.ok and "PASS" or "FAIL", table.concat(steps, ", "))
			if r.ok then health.ok(msg) else health.warn(msg, { ":DocsReport check" }) end
		end
	end
	last("latest.json", ":DocsUpdate", ":DocsUpdate")
	last("latest-check.json", ":DocsCheck", ":DocsCheck")

	health.start("Plugins")
	local ok_fzf = pcall(require, "fzf-lua")
	if ok_fzf then
		health.ok("fzf-lua available (all pickers)")
	else
		health.error("fzf-lua not available: :Docs pickers cannot open", { "Install ibhagwan/fzf-lua" })
	end
	local ok_snacks, snacks = pcall(require, "snacks")
	if ok_snacks and snacks.image then
		health.ok("snacks.image available (inline figures)")
	else
		health.warn("snacks.image not available: figures open externally (xdg-open)")
	end
end

return M
