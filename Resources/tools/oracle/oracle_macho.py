"""Mach-O oracle: every load command (LC_*), constant (MH_*, CPU_*, S_*,
N_*...) and structure the Mach-O headers declare, from the xnu headers
:Docs macho shows (EXTERNAL_HEADERS/mach-o/*.h at xnu-12377.1.9, the tag
of its clone). documented = a comment documents it (the headers are the
format's reference; Apple ships no other); :DocsGrep macho <name> must hit
its #define / struct line (need=def).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "macho"
SCOPE = "macho"
TREE = os.path.join(R.DATA, "macho", "master")


def version():
    return R.git_ref(TREE)


def tree():
    return TREE


def extract(tree):
    rows = R.header_rows(tree, ("EXTERNAL_HEADERS/mach-o/**/*.h", "EXTERNAL_HEADERS/mach-o/*.h"),
                         prefix=r"(LC_|MH_|N_|S_|SECTION_|SEG_|REBASE_|BIND_|EXPORT_|PLATFORM_|TOOL_|"
                                r"INDIRECT_|DICE_|[a-z_]+_command$|mach_header|segment_command|section|nlist|"
                                r"fat_|FAT_|relocation_info|dylib|load_command|reloc|GENERIC_RELOC|X86_64_RELOC|"
                                r"ARM64_RELOC|ARM_RELOC|SELF_|CPU_)",
                         doc_rx=r"^/\*")
    for r in rows:
        r["cls"] = "documented"   # every declaration of these headers is the reference itself
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
