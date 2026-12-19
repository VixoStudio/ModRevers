# -*- coding: utf-8 -*-
r"""rewrite_k_literals.py — заменяет K.d("name",args) на готовые литералы из results.tsv.

results.tsv: id \t escaped-литерал (ASCII \uXXXX). Ключ (name,args) — без порядка.
Неразрешённые (<FAIL>) остаются как есть.
Запуск: python rewrite_k_literals.py <vf_full> <sites.tsv> <results.tsv>
"""
import re, sys
from pathlib import Path

PAT = re.compile(r'\bK\.d\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*([^()]*)\)')

def main():
    root = Path(sys.argv[1])
    sites = {}
    for ln in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines():
        if not ln:
            continue
        i, name, args = ln.split("\t", 2)
        sites[(name, re.sub(r"\s+", " ", args))] = i
    res = {}
    for ln in Path(sys.argv[3]).read_text(encoding="utf-8").splitlines():
        if not ln:
            continue
        i, lit = ln.split("\t", 1)
        res[i] = lit
    files = sorted(root.rglob("*.java"))
    changed = 0
    replaced = 0
    failed = 0
    for f in files:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        cnt = {"r": 0, "f": 0}
        def java_escape(s: str) -> str:
            out = []
            for ch in s:
                o = ord(ch)
                if ch == "\\":
                    out.append("\\\\")
                elif ch == '"':
                    out.append('\\"')
                elif ch == "\n":
                    out.append("\\n")
                elif ch == "\r":
                    out.append("\\r")
                elif ch == "\t":
                    out.append("\\t")
                elif o >= 32 and o <= 126:
                    out.append(ch)
                else:
                    out.append("\\u%04x" % o)
            return "".join(out)

        def sub(m):
            name, args = m.group(1), re.sub(r"\s+", " ", m.group(2).strip())
            i = sites.get((name, args))
            if i is None:
                cnt["f"] += 1
                return m.group(0)
            lit = res.get(i)
            if lit is None or lit == "<FAIL>":
                cnt["f"] += 1
                return m.group(0)
            # lit — ASCII \uXXXX-escapes; декодируем и экранируем ПРАВИЛЬНО для Java
            dec = re.sub(r"\\u([0-9a-fA-F]{4})", lambda mm: chr(int(mm.group(1), 16)), lit)
            cnt["r"] += 1
            return '"' + java_escape(dec) + '"'
        new = PAT.sub(sub, t)
        if cnt["r"] or cnt["f"]:
            if cnt["r"]:
                f.write_text(new, encoding="utf-8", newline="")
                changed += 1
            replaced += cnt["r"]
            failed += cnt["f"]
    print(f"files changed: {changed}, literals inlined: {replaced}, unresolved kept: {failed}")

if __name__ == "__main__":
    main()
