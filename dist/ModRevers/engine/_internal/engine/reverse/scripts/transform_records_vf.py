#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""transform_records_vf.py — чинит VF-records с пустой шапкой и полями в теле.

Vineflower иногда выдаёт record с пустыми компонентами и instance-полями в теле:
    public record BuiltGlass() {
       private final float aLF;
       ...
javac это запрещает: 'field declaration must be static (consider replacing field
with record component)'.

Правка: компоненты из полей переносятся в шапку, декларации полей удаляются.
Порядок полей у VF совпадает с порядком параметров канонического конструктора.

Перед правкой делает бэкап vf_full -> vf_full_backup (однократно).
Запуск: python transform_records_vf.py <корень_vf_full> [--dry]
"""
import re
import shutil
import sys
from pathlib import Path

HEADER_RE = re.compile(r"((?:public|private|protected)?\s*(?:static\s+)?(?:final\s+)?record\s+\w+\s*\()([^)]*)\)\s*((?:(?:implements|extends)\s+[\w,.\s]+?)?\{)")
FIELD_RE = re.compile(r"^\s*private\s+final\s+([\w<>\[\]., ?]+?)\s+(\w+)\s*;\s*$")
# VF печатает .class-литералы как 'X.$class' (примитивы и ссылочные типы)
PRIM_CLASS_RE = re.compile(r"([\w$.]+)\.\$class\b")

def transform(text: str):
    """Возвращает (new_text, n_records_fixed, n_fields_moved)."""
    out = []
    pos = 0
    fixed = 0
    moved = 0
    for m in HEADER_RE.finditer(text):
        start, end = m.span()
        # читаем тело до первой строки, не являющейся 'private final T N;'
        body_start = end
        lines = text[body_start:].splitlines(keepends=True)
        fields = []
        consumed = 0
        for ln in lines:
            fm = FIELD_RE.match(ln)
            if fm:
                fields.append((fm.group(1).strip(), fm.group(2)))
                consumed += len(ln)
            elif ln.strip() == "" and not fields:
                consumed += len(ln)  # пропускаем пустые строки до полей
            else:
                break
        if not fields:
            out.append(text[pos:start])
            out.append(m.group(0))
            pos = end
            continue
        existing = m.group(2).strip()
        comps = ", ".join(f"{t} {n}" for t, n in fields)
        merged = (existing + ", " + comps) if existing else comps
        header = m.group(1) + merged + ") " + m.group(3)
        out.append(text[pos:start])
        out.append(header)
        pos = body_start + consumed
        fixed += 1
        moved += len(fields)
    out.append(text[pos:])
    return "".join(out), fixed, moved

def main():
    root = Path(sys.argv[1])
    dry = "--dry" in sys.argv
    if not root.is_dir():
        print(f"NOT A DIR: {root}")
        return 2
    backup = root.parent / (root.name + "_backup")
    if not dry and not backup.exists():
        print(f"backup: {root} -> {backup}")
        shutil.copytree(root, backup, dirs_exist_ok=True)
    files = sorted(root.rglob("*.java"))
    t_files = 0
    t_rec = 0
    t_fld = 0
    t_prim = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            print(f"READ FAIL: {f}: {e}")
            continue
        new, fx, mv = transform(text)
        new2, np_ = PRIM_CLASS_RE.subn(r"\1.class", new)
        if fx or np_:
            if not dry:
                f.write_text(new2, encoding="utf-8", newline="")
            t_files += 1
            t_rec += fx
            t_fld += mv
            t_prim += np_
            if dry:
                print(f"DRY: {f.name}: records={fx}, fields={mv}, prim.class={np_}")
    print(f"files changed: {t_files}, records fixed: {t_rec}, fields moved: {t_fld}, prim.class fixed: {t_prim} {'(DRY)' if dry else ''}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
