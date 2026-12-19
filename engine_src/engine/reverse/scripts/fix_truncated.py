# -*- coding: utf-8 -*-
"""fix_truncated.py — чинит усечённые литералы вида "...\", (хвост потерян при инлайне).

Ищет строки-литералы, заканчивающиеся одиночным бэкслешем перед кавычкой,
декодирует префикс и подбирает полное значение из k_results.tsv по префиксу.
Запуск: python fix_truncated.py <vf_full> <compile.log>
"""
import re, sys, io
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# литерал: открывающая кавычка, затем эксейпы/обычные символы, затем ОДИН бэкслеш + кавычка
BROKEN_RE = re.compile(r'"((?:\\u[0-9a-fA-F]{4}|[^"\\])+)\\"')

def load_results(path):
    res = {}
    for ln in open(path, encoding="utf-8"):
        if not ln.strip():
            continue
        i, lit = ln.rstrip("\n").split("\t", 1)
        res[i] = lit
    return res

def dec(lit):
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), lit)

def java_escape(s):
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
        elif 32 <= o <= 126:
            out.append(ch)
        else:
            out.append("\\u%04x" % o)
    return "".join(out)

def main():
    root = Path(sys.argv[1])
    log = sys.argv[2]
    t = open(log, encoding="utf-16", errors="replace").read()
    t2 = t.replace("\r\n", "").replace("\n", "")
    bad_files = set(m.group(1) for m in re.finditer(r"(D:\\[^:]*?\.java):\d+: error: unclosed string literal", t2))
    print(f"files with unclosed strings: {len(bad_files)}")
    values = [dec(l) for l in load_results(sys.argv[3]).values()]
    fixed = 0
    for bf in bad_files:
        p = Path(bf)
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        cnt = 0
        def sub(m):
            nonlocal cnt
            prefix = dec(m.group(1))
            if prefix.endswith("\\"):
                prefix = prefix[:-1]
            cands = [v for v in values if v.startswith(prefix) and len(v) > len(prefix)]
            if not cands:
                return m.group(0)
            cnt += 1
            return '"' + java_escape(cands[0]) + '"'
        new = BROKEN_RE.sub(sub, text)
        if cnt:
            p.write_text(new, encoding="utf-8", newline="")
            fixed += cnt
            print(f"{p.name}: repaired {cnt}")
    print(f"total repaired: {fixed}")

if __name__ == "__main__":
    main()
