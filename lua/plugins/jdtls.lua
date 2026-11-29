-- Java (nvim-jdtls): the extras eclipse.jdt.ls needs a client for (extract
-- variable / constant / method, organize imports, opening classes inside
-- jars, the :Jdt* commands). The server itself is started the native way,
-- through `jdtls` in the enable list of lua/config/lsp.lua with the settings
-- in after/lsp/jdtls.lua; this plugin is never told to start one.
-- Java-only keys are under EXTRA.jdtls in lua/config/lsp.lua.
return {
	"mfussenegger/nvim-jdtls",
	ft = "java",
}
