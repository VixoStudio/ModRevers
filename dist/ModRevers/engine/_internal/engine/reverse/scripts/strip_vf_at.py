#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""strip_vf_at.py — удаляет пустые строки-'@' из Vineflower-вывода.

Vineflower 1.12.0 оставляет строки из одиночного '@' там, где сорвалась
обработка аннотаций (~45 на файл по опыту прошлой сессии). Это не валидный Java.
Скрипт проходит по всем .java в корне (рекурсивно), удаляет такие строки
и печатает суммарную статистику. Изменяет файлы IN PLACE.

Запуск: python strip_vf_at.py <корень_сурсов>
"""
import sys
from pathlib import Path

def main(root: str) -> int:
    base = Path(root)
    if not base.is_dir():
        print(f"NOT A DIR: {base}")
        return 2
    files = list(base.rglob("*.java"))
    touched = 0
    removed = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            print(f"READ FAIL: {f}: {e}")
            continue
        lines = text.splitlines(keepends=True)
        kept = []
        dropped = 0
        for ln in lines:
            # строка из одного '@' и незначащих хвостов
            if ln.strip().rstrip("\r\n") == "@" or ln.strip() == "@":
                dropped += 1
                continue
            kept.append(ln)
        if dropped:
            try:
                f.write_text("".join(kept), encoding="utf-8", newline="")
                touched += 1
                removed += dropped
            except OSError as e:
                print(f"WRITE FAIL: {f}: {e}")
    print(f"files scanned: {len(files)}, files fixed: {touched}, '@'-lines removed: {removed}")
    return 0

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
