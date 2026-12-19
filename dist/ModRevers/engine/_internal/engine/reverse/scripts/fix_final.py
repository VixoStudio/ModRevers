# -*- coding: utf-8 -*-
"""fix_final.py — последние правки SuwClient:
1) suw.rt."literal" -> "literal" (остатки квалификатора после инлайна литералов)
2) int.$class -> int.class (остатки)
Запуск: python fix_final.py <vf_full>
"""
import re, sys
from pathlib import Path

# ПРИЦЕЛЬНЫЙ: только квалификатор suw.rt перед строкой (наш случай), содержимое строк не трогаем
QUAL_RE = re.compile(r"\bsuw\s*\.\s*rt\s*\.\s*(?=\")")
PRIM_RE = re.compile(r"([\w$.]+)\.\$class\b")

def main():
    root = Path(sys.argv[1])
    files = sorted(root.rglob("*.java"))
    fixed = 0
    n_qual = 0
    n_prim = 0
    for f in files:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        t2, a = QUAL_RE.subn("", t)
        t2, b = PRIM_RE.subn(r"\1.class", t2)
        if a or b:
            f.write_text(t2, encoding="utf-8", newline="")
            fixed += 1
            n_qual += a
            n_prim += b
    print(f"files fixed: {fixed}, qual-literals: {n_qual}, prim.$class: {n_prim}")

if __name__ == "__main__":
    main()
