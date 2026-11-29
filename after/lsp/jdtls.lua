-- Java (eclipse.jdt.ls). The stock config already gives each project its own
-- workspace directory under stdpath("cache")/jdtls and reads extra JVM flags
-- from $JDTLS_JVM_ARGS (e.g. a -javaagent:/path/to/lombok.jar).
--
-- The server runs on Java 21+ (the next release wants 25); the project it
-- analyses can target anything older through java.configuration.runtimes,
-- best set per project in an .nvim.lua ('exrc' is on) since JDK paths
-- differ per machine.

---@type vim.lsp.Config
return {
	-- Tell the server what nvim-jdtls can do that a plain client cannot (class
	-- files inside jars, the extract refactors, ...). The plugin's own
	-- lsp/jdtls.lua says the same and is normally merged in; setting it as
	-- the server starts makes that independent of load and runtimepath order.
	before_init = function(params)
		params.initializationOptions = vim.tbl_deep_extend("force", params.initializationOptions or {}, {
			extendedClientCapabilities = require("jdtls.capabilities"),
		})
	end,
	settings = {
		java = {
			signatureHelp = { enabled = true, description = { enabled = true } },
			inlayHints = { parameterNames = { enabled = "literals" } },
			-- Never collapse imports into a wildcard.
			sources = { organizeImports = { starThreshold = 9999, staticStarThreshold = 9999 } },
			maven = { downloadSources = true },
			eclipse = { downloadSources = true },
			referencesCodeLens = { enabled = true },
			implementationsCodeLens = { enabled = true },
		},
	},
}
