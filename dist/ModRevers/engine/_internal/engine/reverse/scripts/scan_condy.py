#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scan_condy.py — сканирует Vineflower-вывод на condy-синтаксис.

Vineflower печатает invokedynamic-константы (condy) как невалидный Java:
    имя<"bootName",Полное.Имя.Класса::метод>(аргументы)
Пример из журнала прошлой сессии: hhll<"hiij",polaris.dc::hhlz>(99)

Скрипт находит все вхождения, собирает статистику по bootstrap-методам
и печатает первые примеры. Ничего не меняет.

Запуск: python scan_condy.py <корень_сурсов> [--limit N]
"""
import re
import sys
from collections import Counter
from pathlib import Path

# имя<"бутстрап-имя",класс::метод>(аргументы)
CONDY_RE = re.compile(
    r'(?P<recv>[\w$]+)<"(?P<name>[^"]*)",\s*(?P<cls>[\w$.]+)::(?P<meth>[\w$]+)>\((?P<args>[^()]*)\)'
)

def main(root: str, limit: int) -> int:
    base = Path(root)
    files = list(base.rglob("*.java"))
    per_bootstrap = Counter()
    per_file = Counter()
    examples = []
    total = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in CONDY_RE.finditer(text):
            total += 1
            key = f'{m.group("cls")}::{m.group("meth")}'
            per_bootstrap[key] += 1
            per_file[str(f)] += 1
            if len(examples) < limit:
                examples.append((str(f), m.group(0)))
    print(f"files scanned: {len(files)}")
    print(f"total condy sites: {total}")
    print("--- top bootstraps ---")
    for k, v in per_bootstrap.most_common(20):
        print(f"{v:6}  {k}")
    print(f"--- first {limit} examples ---")
    for f, ex in examples:
        print(f"{f}: {ex}")
    return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    lim = 10
    if "--limit" in sys.argv:
        i = sys.argv.index("--limit")
        lim = int(sys.argv[i + 1])
    sys.exit(main(sys.argv[1], lim))
