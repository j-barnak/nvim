"""UEFI / PI / ACPI oracle, from edk2's MdePkg at edk2-stable202611 (the tag
:Docs uefi shows):
  type    every EFI_* typedef / struct / function-pointer type the MdePkg
          headers declare (Include/**/*.h); documented = a Doxygen block
          stands before it (edk2's own reference docs)
  guid    every GUID name MdePkg.dec declares ([Guids], [Protocols], [Ppis]);
          documented = the .dec names the header that defines it
  acpi    every ACPI table signature (SIGNATURE_32('F','A','C','P') of the
          *_SIGNATURE macros in Include/IndustryStandard/Acpi*.h): the
          ACPI spec's table names, documented by definition
Found by :DocsGrep uefi (edk2 Source API pages + the UEFI wiki + the
UEFI/PI/ACPI specs): a type/GUID must be defined (the API page heading or
symbol row; need=def), a signature mentioned (need=mention).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle_rest_common as R  # noqa: E402

PROJECT = "uefi"
SCOPE = "uefi"
TAG = "edk2-stable202611"


def version():
    return TAG


def tree():
    return R.tree_at("edk2", "https://github.com/tianocore/edk2", TAG, ["/MdePkg/"])


def extract(tree):
    mde = os.path.join(tree, "MdePkg")
    rows = R.header_rows(mde, ("Include/**/*.h",), prefix=r"_?EFI_[A-Z0-9_]+$",
                         doc_rx=r"^/\*\*|^///|^/\*\*<")
    rows = [r for r in rows if r["kind"] in ("c:type", "c:struct", "c:funcptr", "c:enum")]
    for r in rows:
        r["api"] = False
    sec = None
    dec = open(os.path.join(mde, "MdePkg.dec"), encoding="utf-8", errors="replace").read().split("\n")
    prev = ""
    for n, line in enumerate(dec, 1):
        s = line.strip()
        m = re.match(r"^\[(\w+)", s)
        if m:
            sec = m.group(1)
            continue
        m = re.match(r"^(g\w+Guid)\s*=", s)
        if m and sec in ("Guids", "Protocols", "Ppis"):
            doc = prev.startswith("##") and ".h" in prev
            rows.append({"name": m.group(1), "kind": "guid:" + sec.lower(), "where": "MdePkg.dec:%d" % n,
                         "cls": "documented" if doc else "source-only", "need": "mention",
                         "evidence": prev.lstrip("# ").strip() if doc else ""})
        if s:
            prev = s
    sigs = {}
    for f in sorted(glob.glob(os.path.join(mde, "Include", "IndustryStandard", "*Acpi*.h"))):
        for n, line in enumerate(open(f, encoding="utf-8", errors="replace"), 1):
            m = re.search(r"#define\s+(\w+_SIGNATURE)\s+SIGNATURE_32\s*\(\s*'(.)'\s*,\s*'(.)'\s*,\s*'(.)'\s*,\s*'(.)'", line)
            if m:
                sig = "".join(m.group(2, 3, 4, 5))
                sigs.setdefault(sig, "%s:%d %s" % (os.path.relpath(f, mde), n, m.group(1)))
    for sig, w in sorted(sigs.items()):
        rows.append({"name": sig, "kind": "acpi-signature", "where": w, "cls": "documented", "need": "mention",
                     "member": True, "evidence": w})
    return rows


def classify(rows, docs):
    return rows


def expected_page(row):
    return None


if __name__ == "__main__":
    import oracle_run
    sys.exit(oracle_run.main(["--project", PROJECT] + sys.argv[1:]))
