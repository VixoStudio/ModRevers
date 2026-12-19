# -*- coding: utf-8 -*-
"""scan_k_sites.py — собирает все вызовы K.d("<имя>",<args>) в TSV для резолвера.

TSV: id \t name(verbatim из исходника, Java-escaped) \t args(verbatim int-выражения)
Запуск: python scan_k_sites.py <vf_full> <out.tsv>
"""
import re, sys
from pathlib import Path

PAT = re.compile(r'\bK\.d\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*([^()]*)\)')

def main():
    root = Path(sys.argv[1])
    out_tsv = Path(sys.argv[2])
    lines = []
    occ = []  # (file_rel, name, args)
    files = sorted(root.rglob("*.java"))
    for f in files:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(f.relative_to(root))
        for m in PAT.finditer(t):
            name, args = m.group(1), re.sub(r"\s+", " ", m.group(2).strip())
            occ.append((rel, name, args))
    # уникальные (name,args) -> id
    uniq = {}
    rows = []
    for rel, name, args in occ:
        key = (name, args)
        if key not in uniq:
            uniq[key] = len(uniq)
            rows.append(f"{uniq[key]}\t{name}\t{args}")
        lines.append((rel, uniq[key]))
    out_tsv.write_text("\n".join(rows), encoding="utf-8", newline="")
    Path(str(out_tsv) + ".occ").write_text(
        "\n".join(f"{rel}\t{i}" for rel, i in lines), encoding="utf-8", newline="")
    print(f"sites: {len(occ)}, unique: {len(uniq)}")

if __name__ == "__main__":
    main()
