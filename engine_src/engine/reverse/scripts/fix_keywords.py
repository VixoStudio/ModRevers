#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_keywords.py — переименовывает Java-keyword идентификаторы в VF-сурсах.

VF восстанавливает из байткода имена вида 'do', 'if' (обфускатор так обфусцировал),
javac их отвергает. Правила:
  A) KW после точки:  obj.do( / this.do = / x.if;  →  .$do (keyword после '.' не валиден в Java)
  B) декларация с модификатором:  private final T do; / public static int if(...)  →  $do
Меняет файлы IN PLACE. Запуск: python fix_keywords.py <корень> [--dry]
"""
import re
import sys
from pathlib import Path

KEYWORDS = [
    "abstract","assert","boolean","break","byte","case","catch","char","class","const",
    "continue","default","do","double","else","enum","extends","final","finally","float",
    "for","goto","if","implements","import","instanceof","int","interface","long","native",
    "new","package","private","protected","public","return","short","static","strictfp",
    "switch","synchronized","throw","throws","transient","try","void",
    "volatile","while","_",
]
# ВНИМАНИЕ: this/super исключены — qualified this/super (X.this.m()) валиден в Java,
# а как имена идентификаторов они в байткоде не встречаются.
KW_ALT = "|".join(re.escape(k) for k in KEYWORDS)

DOT_USE_RE = re.compile(r"\.(" + KW_ALT + r")\b")
DECL_RE = re.compile(
    r"(?m)^(\s*(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?[\w<>\[\].]+\s+)"
    r"(" + KW_ALT + r")(\s*[;=(])"
)
# откат собственных прошлых повреждений: X.$this -> X.this
RESTORE_RE = re.compile(r"\.\$(this|super)\b")

def fix(text: str):
    n_dot = 0
    n_decl = 0
    def dot_sub(m):
        nonlocal n_dot
        n_dot += 1
        return ".$" + m.group(1)
    def decl_sub(m):
        nonlocal n_decl
        n_decl += 1
        return m.group(1) + "$" + m.group(2) + m.group(3)
    text, n_restore = RESTORE_RE.subn(r".\1", text)
    text = DOT_USE_RE.sub(dot_sub, text)
    text = DECL_RE.sub(decl_sub, text)
    return text, n_dot, n_decl, n_restore

def main():
    root = Path(sys.argv[1])
    dry = "--dry" in sys.argv
    files = sorted(root.rglob("*.java"))
    tf = 0
    td = 0
    tu = 0
    tr = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        new, nd, nu, nr = fix(text)
        if nd or nu or nr:
            if not dry:
                f.write_text(new, encoding="utf-8", newline="")
            tf += 1
            td += nd
            tu += nu
            tr += nr
    print(f"files changed: {tf}, dot-usages renamed: {td}, declarations renamed: {tu}, this/super restored: {tr} {'(DRY)' if dry else ''}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
