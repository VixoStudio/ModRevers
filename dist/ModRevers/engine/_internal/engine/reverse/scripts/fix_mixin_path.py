# -*- coding: utf-8 -*-
"""fix_mixin_path.py — 2 категории остаточных ошибок SuwClient:
1) mixin: (class_X) this -> (class_X)(Object) this   (миксин не наследует таргет на этапе компиляции)
2) Files.*(varN) -> Files.*((java.nio.file.Path) varN)   (потерянный тип Path)
Запуск: python fix_mixin_path.py <vf_full> <compile.log>
"""
import re, sys
from pathlib import Path

def load_errors(log):
    t = open(log, encoding="utf-16", errors="replace").read()
    t2 = t.replace("\r\n", "").replace("\n", "").replace("javac.exe : ", "")
    return [(f, int(ln), m.strip()) for f, ln, m in re.findall(
        r"(D:\\[^:]*?\.java):(\d+): error: (.*?)(?=D:\\[^:]*?\.java:\d+: error:|Note:|printing javac|\d+ error|$)", t2)]

def main():
    root = Path(sys.argv[1])
    errs = load_errors(sys.argv[2])
    print(f"errors parsed: {len(errs)}")
    per_file = {}
    for f, ln, msg in errs:
        per_file.setdefault(f, []).append((ln, msg))
    fixed = 0
    for f, sites in per_file.items():
        p = Path(f)
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        except OSError:
            continue
        changed = False
        for ln, msg in sorted(sites, reverse=True):
            idx = ln - 1
            if idx < 0 or idx >= len(lines):
                continue
            line = lines[idx]
            new = None
            if "cannot be converted to class_" in msg or "incompatible types" in msg:
                # (class_X) this  ->  (class_X)(Object) this   (только если ещё нет (Object))
                cand = re.sub(r"\((class_[\w]+)\)\s*this\b(?!\(Object\))", r"(\1)(Object) this", line)
                # также this instanceof уже ок; вариант: (class_X) varX в миксинах -> (class_X)(Object) varX
                if cand == line and "\\mixin\\" in str(p):
                    cand = re.sub(r"\((class_[\w]+)\)\s*(var\d+)\b", r"(\1)(Object) \2", line)
                if cand != line:
                    new = cand
            elif "cannot find symbol" in msg and "Files." in line:
                cand = re.sub(r"(Files\.\w+\()\s*(var\d+)\s*\)", r"\1(java.nio.file.Path) \2)", line)
                cand = re.sub(r"(Files\.\w+\([^,()]+),\s*(var\d+)\)", r"\1, (java.nio.file.Path) \2)", cand)
                if cand != line:
                    new = cand
            if new is not None:
                lines[idx] = new
                changed = True
                fixed += 1
        if changed:
            p.write_text("\n".join(lines), encoding="utf-8", newline="")
    print(f"lines fixed: {fixed}")

if __name__ == "__main__":
    main()
