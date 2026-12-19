#!/usr/bin/env python3
# -*- coding utf-8 -*-
"""fix_unrepresentable.py — восстанавливает enum switch-map'ы, выброшенные VF.

VF пишет:  switch (<unrepresentable>.Uo[this.Un.ordinal()]) {
карта живёт в синтетическом классе X$N (javac-паттерн для enum-switch).
Скрипт:
  1) находит оригинальный .class держателя (javac-classpath-extracted),
  2) javap -c -p парсит <clinit>: m[CONST.ordinal()] = <выражение>,
  3) генерирует в исходник поле $sw<ARR> + init-метод (восстановленная карта,
     мусорная арифметика сохраняется через полностью скобочные выражения),
  4) заменяет <unrepresentable>.ARR[ → $sw<ARR>[.

Запуск: python fix_unrepresentable.py <vf_full> <classpath-extracted>
"""
import re
import subprocess
import sys
from pathlib import Path

JAVAP = r"D:\All\M.Visual\tools\jdk-21.0.13.1+2\bin\javap.exe"

UNREP_RE = re.compile(r"<unrepresentable>\.([A-Za-z_$][\w$]*)\[")
CLASS_DECL_RE = re.compile(r"(?m)^\s*(?:public\s+|final\s+|abstract\s+)*(?:class|interface|enum)\s+\w+")

ICONST = {"iconst_m1": -1, "iconst_0": 0, "iconst_1": 1, "iconst_2": 2, "iconst_3": 3,
          "iconst_4": 4, "iconst_5": 5}
BINOPS = {"iadd": "+", "isub": "-", "imul": "*", "idiv": "/", "irem": "%",
          "ixor": "^", "ior": "|", "iand": "&", "ishl": "<<", "ishr": ">>", "iushr": ">>>"}

def javap(cls: Path) -> str:
    r = subprocess.run([JAVAP, "-c", "-p", str(cls)], capture_output=True, text=True)
    return r.stdout or ""

def find_holder(cls_dir: Path, inner: str, arr: str) -> Path | None:
    # держатель — синтетический внутренний класс X$N с полем ARR:[I
    base = cls_dir / (inner + ".class")
    if not base.parent.exists():
        return None
    for n in range(1, 12):
        cand = base.parent / f"{inner}${n}.class"
        if cand.exists():
            out = javap(cand)
            if re.search(r"static\s+final\s+int\[\]\s+" + re.escape(arr) + r"\b", out):
                return cand
    return None

def parse_map(out: str, arr: str):
    """[(enum_fqn, const_name, expr_str), ...] из <clinit> держателя."""
    res = []
    lines = out.splitlines()
    pending = []      # (fqn, const) ждущий ordinal-выражения
    stack = []
    # 12: iconst_1   |  93: ldc #44 // int 295092053  |  6: putstatic #20 // Field Uo:[I
    line_re = re.compile(r"^\s*\d+:\s+(\w+)(?:\s+(#\d+))?(?:\s+//\s*(.*))?\s*$")
    for ln in lines:
        m = line_re.match(ln.rstrip())
        if not m:
            continue
        op = m.group(1)
        comment = (m.group(3) or "").strip()
        if op == "getstatic" and comment.startswith("Field "):
            fld = comment[len("Field "):].strip()
            if fld.startswith(arr + ":[I"):
                pending = []     # начало новой записи
                stack = []
            elif ":" in fld:
                ref, _sig = fld.split(":", 1)
                # javap: package/path/Class.CONST -> package.path.Class.CONST
                pending.append((ref.replace("/", "."), None))
        elif op in ICONST:
            stack.append(str(ICONST[op]))
        elif op == "ldc" and comment.startswith("int "):
            stack.append(comment[len("int "):].strip())
        elif op in BINOPS and len(stack) >= 2:
            b = stack.pop()
            a = stack.pop()
            stack.append(f"({a} {BINOPS[op]} {b})")
        elif op == "ineg" and stack:
            stack.append(f"(-{stack.pop()})")
        elif op == "iastore":
            if pending and stack:
                ref, _ = pending[-1]
                res.append((ref, None, stack[-1]))
            pending = []
            stack = []
    return res

def gen_block(arr_local: str, entries):
    lines = [f"   private static final int[] {arr_local} = ${arr_local}Init();",
             f"   private static int[] ${arr_local}Init() {{",
             f"      int[] m = new int[256];"]
    for ref, _, expr in entries:
        # ref уже полностью квалифицирован: package.path.Class.CONST
        lines.append(f"      try {{ m[{ref}.ordinal()] = {expr}; }} catch (NoSuchFieldError varE) {{}}")
    lines += ["      return m;", "   }"]
    return "\n".join(lines)

def main():
    vf = Path(sys.argv[1])
    cls_root = Path(sys.argv[2])
    files = sorted(vf.rglob("*.java"))
    total_fixed = 0
    files_fixed = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        arrs = {m.group(1) for m in UNREP_RE.finditer(text)}
        if not arrs:
            continue
        inner = f.stem  # имя класса = имя исходника
        cls_dir = cls_root / f.relative_to(vf).with_suffix("").parent
        new_text = text
        inserted = []
        ok_all = True
        for arr in sorted(arrs):
            holder = find_holder(cls_dir, inner, arr)
            if holder is None:
                print(f"HOLDER NOT FOUND: {f.name} arr={arr}")
                ok_all = False
                continue
            entries = parse_map(javap(holder), arr)
            if not entries:
                print(f"MAP PARSE EMPTY: {holder.name} arr={arr}")
                ok_all = False
                continue
            arr_local = "$sw" + re.sub(r"[^A-Za-z0-9]", "_", arr)
            enum_fqn = entries[0][0]
            block = gen_block(arr_local, entries)
            # вставка после открывающей скобки объявления класса
            m = CLASS_DECL_RE.search(new_text)
            if not m:
                print(f"CLASS DECL NOT FOUND: {f.name}")
                ok_all = False
                continue
            brace = new_text.find("{", m.start())
            if brace < 0:
                print(f"BRACE NOT FOUND: {f.name}")
                ok_all = False
                continue
            insert_at = brace + 1
            new_text = new_text[:insert_at] + "\n" + block + new_text[insert_at:]
            new_text = new_text.replace(f"<unrepresentable>.{arr}[", f"{arr_local}[")
            inserted.append(arr_local)
        if inserted and ok_all:
            f.write_text(new_text, encoding="utf-8", newline="")
            total_fixed += len(inserted)
            files_fixed += 1
            print(f"FIXED {f.name}: {inserted}")
    print(f"files fixed: {files_fixed}, maps restored: {total_fixed}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
