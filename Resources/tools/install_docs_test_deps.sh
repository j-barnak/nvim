#!/usr/bin/env bash
# Packages the :Docs source navigation and the project simulations need
# (Ubuntu/Debian, apt). Run once: bash Resources/tools/install_docs_test_deps.sh
#
#   source trees  - kernel all-configs compile database and QEMU generated
#                   headers for clangd (Resources/tools/src_prepare.py)
#   run/boot      - QEMU system emulators, boot images, ACPI tables, lldb,
#                   z3, AFL++, Ansible, Podman: so simulated projects run
#                   instead of only compile-checking
#   dev headers   - SDL2/SDL3/SFML/GLFW/libbpf, the GCC plugin and libclang
#                   headers, for compiling the language/graphics projects
#   windows       - MinGW-w64, to compile-check the Win32/KMDF/PE projects
set -euo pipefail

source_trees=(bison flex bc libelf-dev libssl-dev dwarves bear meson ninja-build pkg-config)
run_boot=(qemu-system-x86 qemu-system-arm xorriso mtools nasm acpica-tools
	lldb-23 z3 python3-z3 afl++ ansible podman)
dev_headers=(libsdl2-dev libsdl3-dev libsfml-dev libglfw3-dev libbpf-dev
	gcc-15-plugin-dev libclang-23-dev libsqlite3-dev)

# Windows: MinGW-w64 cross compilers and headers, to compile-check the
# Win32 / KMDF / PE projects against windows.h and friends.
windows=(mingw-w64)

all=("${source_trees[@]}" "${run_boot[@]}" "${dev_headers[@]}" "${windows[@]}")

# Only what is missing, and only what this release's apt actually offers,
# so one unavailable name never aborts the whole install.
want=()
for p in "${all[@]}"; do
	if dpkg -s "$p" >/dev/null 2>&1; then
		continue
	fi
	if [ -n "$(apt-cache policy "$p" 2>/dev/null | awk '/Candidate:/ && $2 != "(none)" {print $2}')" ]; then
		want+=("$p")
	else
		echo "skipping $p: not available from apt here" >&2
	fi
done

if [ ${#want[@]} -eq 0 ]; then
	echo "everything is already installed"
	exit 0
fi

echo "installing: ${want[*]}"
sudo apt-get update
sudo apt-get install -y "${want[@]}"
echo "done"
