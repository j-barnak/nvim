-- Nix (nixd). With channels the defaults already work (packages and NixOS
-- options from <nixpkgs>). A flake project wants its own expressions for
-- option completion; put those in the project's .nvim.lua, e.g.
--   vim.lsp.config("nixd", { settings = { nixd = { options = { nixos = {
--     expr = '(builtins.getFlake (toString ./.)).nixosConfigurations.HOST.options' } } } } })

---@type vim.lsp.Config
return {
	settings = {
		nixd = {
			formatting = { command = { "nixfmt" } },
		},
	},
}
