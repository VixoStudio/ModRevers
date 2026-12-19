# -*- coding: utf-8 -*-
"""rewrite loops: for (T v : RAW) -> for (T v : (Iterable<T>) RAW) по ошибкам javac.

Также правит toArray: X = l.toArray(new T[0][]) -> (T[][]) (Object) l.toArray(...)
Запуск: python fix_rawloops.py <vf_full> <compile.log>
"""
import re, sys
from pathlib import Path

def load_errors(log):
    t = open(log, encoding="utf-16", errors="replace").read()
    t2 = t.replace("\r\n", "").replace("\n", "").replace("javac.exe : ", "")
    errs = re.findall(r"(D:\\[^:]*?\.java):(\d+): error: (.*?)(?=D:\\[^:]*?\.java:\d+: error:|Note:|printing javac|Usage:|\d+ error|$)", t2)
    return [(f, int(ln), m.strip()) for f, ln, m in errs]

def main():
    root = Path(sys.argv[1])
    log = sys.argv[2]
    errs = load_errors(log)
    print(f"errors parsed: {len(errs)}")
    per_file = {}
    for f, ln, msg in errs:
        per_file.setdefault(f, []).append((ln, msg))
    fixed = 0
    skipped = 0
    for f, sites in per_file.items():
        p = Path(f)
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        except OSError:
            continue
        changed = False
        for ln, msg in sorted(sites, reverse=True):  # с конца — не сбивать номера
            idx = ln - 1
            if idx < 0 or idx >= len(lines):
                skipped += 1
                continue
            line = lines[idx]
            if not msg.startswith("incompatible types: Object"):
                skipped += 1
                continue
            rest = msg[len("incompatible types: Object"):].strip()
            if ".toArray(" in line and " cannot be converted to " in rest:
                T = rest.split(" cannot be converted to ", 1)[1].strip()
                m4 = re.match(r"(\s*[\w<>\[\], .]+ = )(.*?\.toArray\(.*?\));(.*)", line)
                if m4 and T.endswith("]") :
                    lines[idx] = m4.group(1) + "(" + T + ") (Object) " + m4.group(2) + ";" + m4.group(3)
                    changed = True
                    fixed += 1
                    continue
            if rest.startswith("cannot be converted to ") and "for (" in line and ":" in line:
                T = rest[len("cannot be converted to "):].strip()
                T = T.split(" for (")[0].strip()
                if T in ("Object",) or not T:
                    skipped += 1
                    continue
                m2 = re.match(r"(\s*for \([\w<>\[\], .]+ \w+ : )(.*?)(\)\s*\{.*)", line)
                if m2:
                    lines[idx] = m2.group(1) + "(java.lang.Iterable<" + T + ">) " + m2.group(2) + m2.group(3)
                    changed = True
                    fixed += 1
                    continue
            skipped += 1
        if changed:
            p.write_text("\n".join(lines), encoding="utf-8", newline="")
    print(f"fixed: {fixed}, skipped: {skipped}")

if __name__ == "__main__":
    main()
