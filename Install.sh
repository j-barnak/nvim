#!/usr/bin/env bash
# Install.sh - set up this Neovim configuration with everything it needs.
#
# You may not need this. A bare  `git clone <repo> ~/.config/nvim && nvim`
# already works: init.lua self-bootstraps lazy.nvim (clones the plugins on the
# first launch), and the whole :Docs library is frozen INSIDE this repo
# (Resources/docs/), so every book opens offline with no build step. All a
# clone assumes is the pickers' CLI tools (fzf, fd, ripgrep) and one-time
# network for the plugin bootstrap.
#
# This script is the convenience layer around that: it installs those CLI tools
# (and the heavier pandoc/pdftotext/ctags/texinfo toolchain used only to REBUILD
# docs or explore :Src source) across the common package managers, installs the
# three Python libraries the doc builders import, links this checkout to
# ~/.config/nvim, and syncs the plugins headlessly.
#
# What this script does:
#   1. installs the system packages the config uses (Neovim + the :Docs toolchain)
#   2. installs the three Python libraries the doc builders import
#   3. links this checkout to ~/.config/nvim (or $XDG_CONFIG_HOME/nvim)
#   4. bootstraps the plugins (lazy.nvim) headlessly so the first real launch is ready
#   5. installs the code formatters conform.nvim runs on <leader>fk
#      (clang-format, ormolu, ocamlformat, raco fmt, prettier/prettierd, ruff,
#      rustfmt)
#   6. installs the everyday shell tools (zoxide, atuin, bat, eza, delta, tldr,
#      rga, sd, dust/duf/procs/btop, entr, just, direnv, shellcheck/shfmt, glow,
#      yq, miller, mosh, socat, pv, progress, moreutils, git-absorb, ncdu) and
#      the two oh-my-zsh plugins (autosuggestions, syntax-highlighting)
#   7. installs the language servers, and the formatters and linters that came
#      with them, each from its language's own toolchain at user level; the
#      ones that need root or a toolchain this script does not install
#      (clangd, opam for OCaml and Rocq, Nix) are printed as commands instead
#   8. installs the :Docs extras (clangd for :Docs src, the kernel/QEMU source
#      preparation tools, QEMU system emulators and dev headers) and generates
#      the local :Docs data: this machine's rendered man pages and search caches
#
# It is idempotent: re-running it re-checks packages and re-syncs plugins.
# Usage:  ./Install.sh            (interactive: asks before sudo installs)
#         ./Install.sh --yes      (assume yes; for CI / unattended)
set -euo pipefail

ASSUME_YES=0
case "${1:-}" in --yes|-y) ASSUME_YES=1 ;; esac

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/nvim"

log()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[!]\033[0m %s\n' "$*" >&2; }
err()  { printf '\033[1;31m[x]\033[0m %s\n' "$*" >&2; }
have() { command -v "$1" >/dev/null 2>&1; }

ask() { # ask "question" -> 0 for yes
  [ "$ASSUME_YES" = 1 ] && return 0
  printf '%s [Y/n] ' "$1"; read -r a || true
  case "$a" in [nN]*) return 1 ;; *) return 0 ;; esac
}

SUDO=""
if [ "$(id -u)" -ne 0 ]; then have sudo && SUDO="sudo" || warn "not root and no sudo; package installs may fail"; fi

# ── 1. system packages ──────────────────────────────────────────────────────
# The logical tools the config needs (this list mirrors health.lua's TOOLS),
# mapped per package manager below:
#   neovim git curl    - the editor and the fetch/clone machinery
#   ripgrep fd fzf     - fzf-lua pickers, :Docs and :Src search
#   pandoc             - HTML->markdown stage of every frozen web book
#   poppler(pdftotext/pdfinfo/pdftoppm) - PDF book extraction and figures
#   mupdf(mutool)      - PDF spec chapter splitting + the Shared-Memory glyph oracle
#   ctags              - :Src symbol index
#   texinfo(makeinfo)  - info/texi doc rendering (GCC internals, etc.)
#   man(man-db) col    - man-page providers and their rendering (col -bx)
#   perl               - kernel-doc on older kernel trees
#   python3            - runs the doc builders
# Optional (installed if the manager has them, never fatal):
# imagemagick(convert)+xdg-utils (Intel SDM figures), tmux.
# Formatters (conform.nvim, on <leader>fk; see lua/plugins/conform.lua):
#   clang-format ormolu ocamlformat racket nodejs+npm from the package manager
#   where it has them; the rest are user-level in install_formatters below.
detect_pm() {
  for pm in apt-get dnf pacman zypper apk brew; do have "$pm" && { echo "$pm"; return; }; done
  echo ""
}

install_packages() {
  local pm; pm="$(detect_pm)"
  [ -z "$pm" ] && { warn "no known package manager found; install the tools listed above manually"; return; }
  log "using package manager: $pm"
  case "$pm" in
    apt-get)
      $SUDO apt-get update
      # mupdf-tools = mutool (PDF spec splitting + the Shared-Memory glyph oracle);
      # man-db = man; bsdextrautils = col (man rendering); perl = kernel-doc on
      # older trees. poppler-utils covers pdftotext/pdfinfo/pdftoppm.
      $SUDO apt-get install -y neovim git curl ripgrep fd-find fzf pandoc \
        poppler-utils mupdf-tools universal-ctags texinfo man-db bsdextrautils perl \
        python3 python3-pip python3-bs4 python3-lxml python3-yaml || warn "some apt packages failed"
      # Debian names the binary fd-find/fdfind; fzf-lua looks for 'fd'.
      if ! have fd && have fdfind; then
        $SUDO ln -sf "$(command -v fdfind)" /usr/local/bin/fd 2>/dev/null || true
      fi
      # optional: imagemagick+xdg-utils (Intel SDM figures), tmux
      $SUDO apt-get install -y imagemagick xdg-utils tmux 2>/dev/null || true
      # formatters (ruff/prettier are not packaged: install_formatters handles them)
      $SUDO apt-get install -y clang-format ormolu ocamlformat racket nodejs npm 2>/dev/null \
        || warn "some formatter packages failed (clang-format ormolu ocamlformat racket nodejs npm)"
      # everyday shell tools (see install_shell_tools for the zsh side)
      $SUDO apt-get install -y zoxide atuin bat eza git-delta tealdeer ripgrep-all sd \
        du-dust duf procs btop entr just direnv shellcheck shfmt \
        glow yq miller mosh socat pv progress moreutils git-absorb ncdu 2>/dev/null \
        || warn "some shell-tool packages failed"
      # SystemVerilog: simulators (Verilator, Icarus), GTKWave, Yosys synthesis
      $SUDO apt-get install -y verilator iverilog gtkwave yosys 2>/dev/null \
        || warn "some HDL packages failed (verilator iverilog gtkwave yosys)"
      ;;
    dnf)
      $SUDO dnf install -y neovim git curl ripgrep fd-find fzf pandoc \
        poppler-utils mupdf ctags texinfo man-db util-linux perl \
        python3 python3-pip python3-beautifulsoup4 python3-lxml python3-pyyaml || warn "some dnf packages failed"
      $SUDO dnf install -y ImageMagick xdg-utils tmux 2>/dev/null || true
      $SUDO dnf install -y clang-tools-extra ormolu ocamlformat racket nodejs npm ruff 2>/dev/null || true
      $SUDO dnf install -y zoxide atuin bat eza git-delta tealdeer ripgrep-all sd dust duf procs btop entr just direnv \
        ShellCheck shfmt glow yq miller mosh socat pv progress moreutils git-absorb ncdu 2>/dev/null || true
      $SUDO dnf install -y verilator iverilog gtkwave yosys 2>/dev/null || true
      ;;
    pacman)
      $SUDO pacman -Sy --needed --noconfirm neovim git curl ripgrep fd fzf pandoc \
        poppler mupdf-tools ctags texinfo man-db util-linux perl \
        python python-beautifulsoup4 python-lxml python-yaml \
        || warn "some pacman packages failed"
      $SUDO pacman -S --needed --noconfirm imagemagick xdg-utils tmux 2>/dev/null || true
      $SUDO pacman -S --needed --noconfirm clang ormolu ocamlformat racket nodejs npm ruff prettier 2>/dev/null || true
      $SUDO pacman -S --needed --noconfirm zoxide atuin bat eza git-delta tealdeer ripgrep-all sd dust duf procs btop entr just direnv \
        shellcheck shfmt glow yq miller mosh socat pv progress moreutils git-absorb ncdu 2>/dev/null || true
      $SUDO pacman -S --needed --noconfirm verilator iverilog gtkwave yosys 2>/dev/null || true
      ;;
    zypper)
      $SUDO zypper install -y neovim git curl ripgrep fd fzf pandoc \
        poppler-tools mupdf-tools ctags texinfo man util-linux perl \
        python3 python3-pip python3-beautifulsoup4 python3-lxml python3-PyYAML || warn "some zypper packages failed"
      $SUDO zypper install -y ImageMagick xdg-utils tmux 2>/dev/null || true
      $SUDO zypper install -y clang-tools ocamlformat racket nodejs npm 2>/dev/null || true
      ;;
    apk)
      $SUDO apk add neovim git curl ripgrep fd fzf pandoc poppler-utils mupdf-tools \
        ctags texinfo mandoc man-pages util-linux perl \
        python3 py3-pip py3-beautifulsoup4 py3-lxml py3-yaml \
        || warn "some apk packages failed"
      $SUDO apk add imagemagick xdg-utils tmux 2>/dev/null || true
      $SUDO apk add clang-extra-tools ocamlformat racket nodejs npm ruff 2>/dev/null || true
      ;;
    brew)
      # macOS ships man, col and perl; add mutool and imagemagick.
      brew install neovim git curl ripgrep fd fzf pandoc poppler mupdf-tools \
        universal-ctags texinfo python3 || warn "some brew packages failed"
      brew install imagemagick tmux 2>/dev/null || true
      brew install clang-format ormolu ocamlformat minimal-racket node ruff prettier 2>/dev/null || true
      brew install zoxide atuin bat eza git-delta tealdeer ripgrep-all sd dust duf procs btop entr just direnv \
        shellcheck shfmt glow yq miller mosh socat pv progress moreutils git-absorb ncdu 2>/dev/null || true
      brew install verilator icarus-verilog yosys 2>/dev/null || true
      ;;
  esac
}

# ── 2. Python libraries the doc builders import (bs4, lxml, pyyaml) ──────────
# Distro packages above usually cover these; this is the fallback for when they
# do not, or on macOS/brew. Never touches system site-packages destructively.
install_python_libs() {
  python3 - <<'PY' && return 0 || true
import importlib.util as u, sys
missing=[m for m in ("bs4","lxml","yaml") if u.find_spec(m) is None]
sys.exit(1 if missing else 0)
PY
  log "installing Python libs (beautifulsoup4, lxml, pyyaml)"
  if python3 -m pip install --user --upgrade beautifulsoup4 lxml pyyaml 2>/dev/null; then
    :
  elif have pipx; then
    warn "pip --user blocked; the builders need bs4/lxml/pyyaml in python3 — install them via your distro"
  else
    # PEP 668 externally-managed environments: try a venv the builders can use.
    python3 -m pip install --user --break-system-packages beautifulsoup4 lxml pyyaml 2>/dev/null \
      || warn "could not pip install bs4/lxml/pyyaml; install them with your package manager"
  fi
}

# ── 5. formatters conform.nvim runs on demand (user-level, no sudo) ─────────
# The package manager above supplies what it packages; this step covers the
# rest the same way on every distro, into ~/.local/bin (already on PATH on
# Debian/Ubuntu via ~/.profile) or the tool's own user scope. Each part is
# skipped when the tool is already there, so re-runs are no-ops.
install_formatters() {
  local bin="$HOME/.local/bin"
  mkdir -p "$bin"
  case ":$PATH:" in *":$bin:"*) ;; *) warn "$bin is not on PATH; add it (Ubuntu's ~/.profile does after a re-login)" ;; esac

  # ruff (Python): no Debian package and pip is PEP-668-blocked, so the static
  # release binary. Arch/brew/dnf/apk install it above and skip this.
  if have ruff; then
    log "ruff already installed"
  elif have curl && have python3; then
    local arch os asset tag tmp
    arch="$(uname -m)"; os="$(uname -s)"
    case "$arch" in x86_64|amd64) arch=x86_64 ;; aarch64|arm64) arch=aarch64 ;; esac
    case "$os" in Linux) asset="ruff-$arch-unknown-linux-gnu.tar.gz" ;; Darwin) asset="ruff-$arch-apple-darwin.tar.gz" ;; *) asset="" ;; esac
    tag="$(curl -fsSL https://api.github.com/repos/astral-sh/ruff/releases/latest 2>/dev/null \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])' 2>/dev/null || true)"
    if [ -n "$asset" ] && [ -n "$tag" ]; then
      log "installing ruff $tag into $bin"
      tmp="$(mktemp -d)"
      if curl -fsSL -o "$tmp/ruff.tgz" "https://github.com/astral-sh/ruff/releases/download/$tag/$asset" \
        && tar -xzf "$tmp/ruff.tgz" -C "$tmp" && install -m755 "$tmp"/ruff-*/ruff "$bin/ruff"; then
        :
      else
        warn "could not install ruff; see https://docs.astral.sh/ruff/installation/"
      fi
      rm -rf "$tmp"
    else
      warn "could not resolve a ruff release for $os/$arch; install it manually"
    fi
  else
    warn "curl and python3 are needed to fetch ruff"
  fi

  # rustfmt (Rust): part of the rustup toolchain.
  if have rustfmt; then
    log "rustfmt already installed"
  elif have rustup; then
    rustup component add rustfmt || warn "rustup could not add rustfmt"
  else
    warn "rustfmt missing: install rustup (https://rustup.rs), it ships rustfmt"
  fi

  # raco fmt (Racket): the `fmt` package in the user's Racket scope.
  if have raco; then
    if raco pkg show fmt 2>/dev/null | grep -q '^ *fmt '; then
      log "racket fmt package already installed"
    else
      log "installing the Racket fmt package (raco fmt)"
      raco pkg install --auto --skip-installed fmt || warn "raco pkg install fmt failed"
    fi
  else
    warn "racket missing: raco fmt unavailable until it is installed"
  fi

  # prettier + prettierd (JavaScript/TypeScript/JSON): npm into ~/.local so the
  # binaries land in ~/.local/bin without sudo.
  if have prettier && have prettierd; then
    log "prettier and prettierd already installed"
  elif have npm; then
    log "installing prettier + prettierd into $HOME/.local"
    npm install -g --prefix "$HOME/.local" prettier @fsouza/prettierd || warn "npm install of prettier/prettierd failed"
  else
    warn "npm missing: prettier/prettierd unavailable until nodejs+npm are installed"
  fi
}

# ── 7. language servers (user-level, no sudo) ───────────────────────────────
# lua/config/lsp.lua enables a server only when its binary is on PATH, so
# every part here is optional: a language you skip simply has no server. Each
# comes from its own toolchain (the config never downloads one itself), into
# ~/.local/bin or the toolchain's user scope, and is skipped when present.
# gh_latest prints the newest release tag of a GitHub repo without the API
# (which rate-limits unauthenticated callers).
gh_latest() {
  curl -fsSI "https://github.com/$1/releases/latest" 2>/dev/null | tr -d '\r' \
    | awk -F/ 'tolower($1) ~ /^location/ {print $NF}'
}

install_language_servers() {
  local bin="$HOME/.local/bin" arch tag tmp
  mkdir -p "$bin"
  case "$(uname -m)" in x86_64|amd64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; *) arch="" ;; esac

  # Rust: rust-analyzer as a rustup component, so it matches the toolchain
  # (rustaceanvim starts it). ~/.cargo/bin/rust-analyzer exists as a rustup
  # proxy even when the component is missing, hence the --version test.
  if have rustup; then
    if rust-analyzer --version >/dev/null 2>&1; then log "rust-analyzer already installed"
    else rustup component add rust-analyzer rust-src clippy || warn "rustup could not add rust-analyzer"; fi
  else
    warn "rustup missing: no Rust language server (https://rustup.rs)"
  fi

  # JavaScript / TypeScript: vtsls for projects on TypeScript 6 or older, and
  # the ESLint server. TypeScript 7+ projects use their own `tsc --lsp`, and
  # Biome its project-local binary; neither is installed globally.
  if have vtsls && have vscode-eslint-language-server; then
    log "vtsls and the ESLint language server already installed"
  elif have npm; then
    npm install -g --prefix "$HOME/.local" @vtsls/language-server vscode-langservers-extracted \
      || warn "npm install of vtsls / vscode-langservers-extracted failed"
  else
    warn "npm missing: no JavaScript/TypeScript language servers"
  fi
  # moxygen turns doxygen XML into Markdown for the :Docs libdrgn and SFML
  # header references (the doxygen binary itself is fetched on first use).
  if ! have moxygen && have npm; then
    npm install -g --prefix "$HOME/.local" moxygen || warn "npm install of moxygen failed (:Docs libdrgn/SFML)"
  fi

  # Python: ty (types, navigation, completion; ruff from step 5 lints beside
  # it), and mbake, the Makefile formatter. ty is 0.0.x and moves fast:
  # `pipx upgrade ty` now and then.
  if have pipx; then
    have ty || pipx install ty || warn "pipx could not install ty"
    have mbake || pipx install mbake || warn "pipx could not install mbake"
  else
    have ty && have mbake || warn "pipx missing: ty (Python) and mbake (Makefile formatter) not installed"
  fi

  # Racket: the language server package, next to fmt from step 5.
  if have raco; then
    if raco pkg show racket-langserver 2>/dev/null | grep -q '^ *racket-langserver '; then
      log "racket-langserver already installed"
    else
      raco pkg install --auto --skip-installed racket-langserver || warn "raco pkg install racket-langserver failed"
    fi
  fi

  # Haskell: HLS from ghcup (built for the GHC in use; haskell-tools.nvim
  # starts it), plus fourmolu and cabal-gild, which are long source builds.
  if have ghcup; then
    have haskell-language-server-wrapper || ghcup install hls --set || warn "ghcup could not install hls"
  else
    warn "ghcup missing: no Haskell language server (https://www.haskell.org/ghcup/)"
  fi
  if have cabal; then
    if have fourmolu && have cabal-gild; then log "fourmolu and cabal-gild already installed"
    else
      log "building fourmolu and cabal-gild (takes a while)"
      { cabal update && cabal install fourmolu cabal-gild --overwrite-policy=always; } \
        || warn "cabal could not build fourmolu / cabal-gild"
    fi
  fi

  # CMake (neocmakelsp) and Standard ML (Millet) are cargo builds. Millet
  # needs the nightly toolchain and installs as millet-ls, a name
  # after/lsp/millet.lua accepts.
  if have cargo; then
    have neocmakelsp || cargo install neocmakelsp || warn "cargo could not build neocmakelsp"
    if have millet || have millet-ls; then log "millet already installed"
    elif rustup toolchain list 2>/dev/null | grep -q '^nightly'; then
      cargo +nightly install --git https://github.com/azdavis/millet millet-ls || warn "cargo could not build millet-ls"
    else
      warn "millet (Standard ML) needs the nightly toolchain: rustup toolchain install nightly"
    fi
  fi

  # Java: eclipse.jdt.ls unpacked into ~/.local/share/jdtls with its launcher
  # linked onto PATH (it needs python3, and Java 21+ to run), and
  # google-java-format as its native binary.
  if have jdtls; then
    log "jdtls already installed"
  elif have curl && have python3; then
    local jd="$HOME/.local/share/jdtls"
    tmp="$(mktemp -d)"
    if curl -fsSL -o "$tmp/jdtls.tgz" https://download.eclipse.org/jdtls/snapshots/jdt-language-server-latest.tar.gz \
      && rm -rf "$jd" && mkdir -p "$jd" && tar -xzf "$tmp/jdtls.tgz" -C "$jd"; then
      ln -sf "$jd/bin/jdtls" "$bin/jdtls"
    else
      warn "could not install jdtls; see https://github.com/eclipse-jdtls/eclipse.jdt.ls"
    fi
    rm -rf "$tmp"
  fi
  if have google-java-format; then
    log "google-java-format already installed"
  elif [ "$(uname -s)" = Linux ] && [ -n "$arch" ] && tag="$(gh_latest google/google-java-format)" && [ -n "$tag" ]; then
    local gjf_arch="x86-64"; [ "$arch" = arm64 ] && gjf_arch="arm64"
    tmp="$(mktemp -d)"
    if curl -fsSL -o "$tmp/gjf" "https://github.com/google/google-java-format/releases/download/$tag/google-java-format_linux-$gjf_arch"; then
      install -m755 "$tmp/gjf" "$bin/google-java-format"
    else
      warn "could not download google-java-format $tag"
    fi
    rm -rf "$tmp"
  fi

  # SystemVerilog: Verible (language server + formatter + linter) as the
  # static release build; only the four tools the config uses are installed.
  if have verible-verilog-ls; then
    log "verible already installed"
  elif [ "$(uname -s)" = Linux ] && [ -n "$arch" ] && tag="$(gh_latest chipsalliance/verible)" && [ -n "$tag" ]; then
    local vb_arch="x86_64"; [ "$arch" = arm64 ] && vb_arch="arm64"
    tmp="$(mktemp -d)"
    if curl -fsSL -o "$tmp/v.tgz" "https://github.com/chipsalliance/verible/releases/download/$tag/verible-$tag-linux-static-$vb_arch.tar.gz" \
      && tar -xzf "$tmp/v.tgz" -C "$tmp"; then
      for t in verible-verilog-ls verible-verilog-format verible-verilog-lint verible-verilog-syntax; do
        install -m755 "$tmp"/verible-*/bin/"$t" "$bin/$t"
      done
    else
      warn "could not download verible $tag"
    fi
    rm -rf "$tmp"
  fi
  # sv2v (SystemVerilog -> Verilog, so Yosys can read SV) and Surfer (a fast
  # waveform viewer beside GTKWave): release binaries, Linux x86_64 only.
  if [ "$(uname -s)" = Linux ] && [ "$arch" = amd64 ] && have unzip; then
    if have sv2v; then
      log "sv2v already installed"
    elif tag="$(gh_latest zachjs/sv2v)" && [ -n "$tag" ]; then
      tmp="$(mktemp -d)"
      if curl -fsSL -o "$tmp/s.zip" "https://github.com/zachjs/sv2v/releases/download/$tag/sv2v-Linux.zip" \
        && unzip -oq "$tmp/s.zip" -d "$tmp"; then
        install -m755 "$tmp/sv2v-Linux/sv2v" "$bin/sv2v"
      else
        warn "could not download sv2v $tag"
      fi
      rm -rf "$tmp"
    fi
    if have surfer; then
      log "surfer already installed"
    elif tag="$(curl -fsS 'https://gitlab.com/api/v4/projects/42073614/releases?per_page=1' 2>/dev/null \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["tag_name"])' 2>/dev/null)" && [ -n "$tag" ]; then
      tmp="$(mktemp -d)"
      if curl -fsSL -o "$tmp/s.zip" "https://gitlab.com/api/v4/projects/42073614/packages/generic/surfer/$tag/surfer_linux_$tag.zip" \
        && unzip -oq "$tmp/s.zip" -d "$tmp"; then
        install -m755 "$tmp/surfer" "$bin/surfer"
      else
        warn "could not download surfer $tag"
      fi
      rm -rf "$tmp"
    fi
  fi

  # Makefiles have no language server worth running; checkmake lints them
  # (nvim-lint) and mbake above formats them.
  if have checkmake; then
    log "checkmake already installed"
  elif [ -n "$arch" ] && tag="$(gh_latest checkmake/checkmake)" && [ -n "$tag" ]; then
    local os; os="$(uname -s | tr '[:upper:]' '[:lower:]')"
    tmp="$(mktemp -d)"
    if curl -fsSL -o "$tmp/checkmake" "https://github.com/checkmake/checkmake/releases/download/$tag/checkmake-$tag.$os.$arch"; then
      install -m755 "$tmp/checkmake" "$bin/checkmake"
    else
      warn "could not download checkmake $tag"
    fi
    rm -rf "$tmp"
  fi

  # What this step leaves alone, because it needs root or a whole toolchain:
  have clangd || compgen -c clangd- >/dev/null 2>&1 || warn "clangd (C/C++): wget https://apt.llvm.org/llvm.sh && chmod +x llvm.sh && sudo ./llvm.sh 23   (installs clangd-23, which the config finds by itself)"
  have ocamllsp || warn "OCaml: install opam, then  opam install ocaml-lsp-server ocamlformat"
  have vsrocqtop || have coqidetop || warn "Rocq: with opam,  opam install rocq-core vsrocq-language-server rocqide-server"
  have nixd || warn "Nix: nixd and nixfmt come from Nix itself (nix profile install nixpkgs#nixd nixpkgs#nixfmt)"
}

# ── 6. everyday shell tools: the oh-my-zsh side ─────────────────────────────
# The packages come from the manager above. What no manager ships are the two
# oh-my-zsh plugins, cloned into $ZSH_CUSTOM/plugins when oh-my-zsh is there.
# Enabling them (plugins=(... zsh-autosuggestions zsh-syntax-highlighting), the
# fzf plugin, zoxide/atuin/direnv init guarded on the binaries, bat/eza aliases) is a ~/.zshrc
# edit this script does not make for you; the report prints the lines.
install_shell_tools() {
  local zsh_custom="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
  if [ ! -d "$HOME/.oh-my-zsh" ]; then
    warn "oh-my-zsh not found: skipping the zsh plugin clones"
    return
  fi
  have git || { warn "git missing: cannot clone the zsh plugins"; return; }
  local name url
  for name in zsh-autosuggestions zsh-syntax-highlighting; do
    url="https://github.com/zsh-users/$name"
    if [ -d "$zsh_custom/plugins/$name" ]; then
      log "$name already cloned"
    else
      log "cloning $name into $zsh_custom/plugins"
      git clone -q --depth=1 "$url" "$zsh_custom/plugins/$name" || warn "clone of $name failed"
    fi
  done
  if have tldr && [ ! -d "${XDG_CACHE_HOME:-$HOME/.cache}/tealdeer" ]; then
    tldr --update >/dev/null 2>&1 || true
  fi
}

# ── 3. link this checkout into place ────────────────────────────────────────
link_config() {
  if [ "$REPO_DIR" = "$CONFIG_DIR" ]; then
    log "config already at $CONFIG_DIR"
    return
  fi
  if [ -e "$CONFIG_DIR" ] || [ -L "$CONFIG_DIR" ]; then
    warn "$CONFIG_DIR already exists; not touching it."
    warn "This checkout is at $REPO_DIR. Point Neovim at it with NVIM_APPNAME or move it into place yourself."
    return
  fi
  mkdir -p "$(dirname "$CONFIG_DIR")"
  if ask "Symlink $CONFIG_DIR -> $REPO_DIR?"; then
    ln -s "$REPO_DIR" "$CONFIG_DIR"
    log "symlinked $CONFIG_DIR -> $REPO_DIR"
  fi
}

# ── 4. plugins ──────────────────────────────────────────────────────────────
bootstrap_plugins() {
  have nvim || { err "neovim not installed; skipping plugin bootstrap"; return; }
  log "bootstrapping plugins (lazy.nvim) — first run clones them, needs network"
  # Lazy auto-clones itself from init.lua; +Lazy! restore installs every plugin
  # at the commit pinned in lazy-lock.json. (Not `sync`: that would also UPDATE
  # every pinned plugin and rewrite the lockfile.)
  nvim --headless "+Lazy! restore" +qa 2>&1 | tail -20 || warn "plugin restore reported an issue; open nvim and run :Lazy"
}

# ── 8. :Docs extras: source navigation, builds, and local data ──────────────
# What :Docs src (Explore source / :Src) and the doc builders use beyond step 1:
# clangd (C/C++ navigation in source trees), the kernel/QEMU tree preparation
# tools (bison, flex, libelf, bear, meson, ninja), the run/boot tools (QEMU
# system emulators, nasm, iasl, xorriso, mtools), and dev headers
# (Resources/tools/install_docs_test_deps.sh lists them, apt only). Then the
# local data that is generated rather than frozen in the repo: the rendered man
# pages of THIS machine (searchable by :DocsGrep/:DocsFile/:DocsSymbol) and the
# search caches, so the first :DocsGrep is fast.
install_docs_extras() {
  local pm; pm="$(detect_pm)"
  if [ "$pm" = apt-get ]; then
    if ask "Install the :Docs source-navigation and build packages (clangd, bison/flex, qemu-system, dev headers; needs sudo, ~3 GB)?"; then
      $SUDO apt-get install -y clangd 2>/dev/null || warn "clangd not packaged here: see the apt.llvm.org note above"
      bash "$REPO_DIR/Resources/tools/install_docs_test_deps.sh" || warn ":Docs extra packages reported an issue"
    fi
  else
    warn ":Docs extra packages are listed for apt only (Resources/tools/install_docs_test_deps.sh); install their equivalents for $pm by hand"
  fi
  have nvim && have python3 || { warn "nvim/python3 missing: skipping the :Docs local data"; return; }
  log "rendering this machine's man pages for :Docs (once; :DocsUpdate keeps them current)"
  ( cd "$REPO_DIR/Resources/tools" && nice python3 docsbuild.py update man ) 2>&1 | tail -3 \
    || warn "man page render reported an issue; run :DocsUpdate man later"
  log "warming the :Docs search caches"
  nice nvim --headless -l "$REPO_DIR/Resources/tools/docs_file_cache.lua" 2>&1 | tail -3 \
    || warn "search cache build reported an issue; it is rebuilt on first use"
  log ":Docs is ready. :DocsCheck fast verifies the library; :DocsUpdate refreshes it."
}

# ── run ─────────────────────────────────────────────────────────────────────
log "Neovim config installer  (repo: $REPO_DIR)"
if ask "Install system packages (needs sudo)?"; then install_packages; else warn "skipping system packages"; fi
install_python_libs
install_formatters
install_language_servers
install_shell_tools
link_config
bootstrap_plugins
install_docs_extras

# ── report ──────────────────────────────────────────────────────────────────
echo
log "checking the toolchain:"
ok=1
for t in nvim git curl rg fd fzf pandoc pdftotext pdfinfo mutool ctags makeinfo man col perl python3; do
  if have "$t" || { [ "$t" = fd ] && have fdfind; }; then
    printf '  \033[1;32m✓\033[0m %s\n' "$t"
  else
    printf '  \033[1;31m✗\033[0m %s (missing)\n' "$t"; ok=0
  fi
done
python3 - <<'PY' || true
import importlib.util as u
ok="\033[1;32m✓\033[0m"; no="\033[1;31m✗\033[0m"
for m,label in (("bs4","beautifulsoup4"),("lxml","lxml"),("yaml","pyyaml")):
    mark = ok if u.find_spec(m) else no
    print("  %s python:%s" % (mark, label))
PY
# Formatters are per-language: a missing one only affects that filetype, so
# they are listed but do not decide the final message.
log "formatters (conform.nvim, <leader>fk):"
for t in clang-format ormolu ocamlformat raco prettier prettierd ruff rustfmt; do
  if have "$t"; then
    printf '  \033[1;32m✓\033[0m %s\n' "$t"
  else
    printf '  \033[1;31m✗\033[0m %s (missing)\n' "$t"
  fi
done
if have raco; then
  if raco pkg show fmt 2>/dev/null | grep -q '^ *fmt '; then
    printf '  \033[1;32m✓\033[0m raco fmt (fmt package)\n'
  else
    printf '  \033[1;31m✗\033[0m raco fmt (fmt package missing)\n'
  fi
fi
# Same for language servers and the tools that came with them: each one only
# affects its own language (lua/config/lsp.lua skips a missing server).
log "language servers, formatters and linters (per language):"
for t in rust-analyzer vtsls vscode-eslint-language-server ty jdtls haskell-language-server-wrapper \
         neocmakelsp ocamllsp nixd vsrocqtop \
         fourmolu cabal-gild google-java-format mbake checkmake nixfmt \
         verible-verilog-ls verible-verilog-format \
         verilator iverilog gtkwave yosys sv2v surfer; do
  if [ "$t" = rust-analyzer ]; then
    # A rustup proxy of that name exists even without the component.
    if rust-analyzer --version >/dev/null 2>&1; then printf '  \033[1;32m✓\033[0m %s\n' "$t"; else printf '  \033[1;31m✗\033[0m %s (missing)\n' "$t"; fi
  elif have "$t"; then
    printf '  \033[1;32m✓\033[0m %s\n' "$t"
  else
    printf '  \033[1;31m✗\033[0m %s (missing)\n' "$t"
  fi
done
if have clangd || compgen -c clangd- >/dev/null 2>&1; then printf '  \033[1;32m✓\033[0m clangd\n'; else printf '  \033[1;31m✗\033[0m clangd (missing)\n'; fi
if have millet || have millet-ls; then printf '  \033[1;32m✓\033[0m millet\n'; else printf '  \033[1;31m✗\033[0m millet (missing)\n'; fi
if have raco; then
  if raco pkg show racket-langserver 2>/dev/null | grep -q '^ *racket-langserver '; then
    printf '  \033[1;32m✓\033[0m racket-langserver\n'
  else
    printf '  \033[1;31m✗\033[0m racket-langserver (package missing)\n'
  fi
fi
log "shell tools:"
for t in zoxide atuin bat eza delta tldr rga sd dust duf procs btop entr just direnv shellcheck shfmt \
         glow yq mlr mosh socat pv progress git-absorb ncdu; do
  if have "$t" || { [ "$t" = bat ] && have batcat; }; then
    printf '  \033[1;32m✓\033[0m %s\n' "$t"
  else
    printf '  \033[1;31m✗\033[0m %s (missing)\n' "$t"
  fi
done
zc="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}/plugins"
for p in zsh-autosuggestions zsh-syntax-highlighting; do
  if [ -d "$zc/$p" ]; then printf '  \033[1;32m✓\033[0m %s\n' "$p"; else printf '  \033[1;31m✗\033[0m %s (not cloned)\n' "$p"; fi
done
echo
if [ "$ok" = 1 ]; then
  log "Done. The frozen :Docs library works offline; :Src clones sources on demand."
  log "Launch:  nvim   then try  :Docs   and  :Src"
else
  warn "Some tools are missing above; :Docs mostly works but install them for full function."
fi
