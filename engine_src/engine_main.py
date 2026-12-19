# -*- coding: utf-8 -*-
"""
ModReversEngine — движок разбора модов для C#-интерфейса.

Протокол: печатает в stdout только JSON-строки (JSON Lines):
  {"type":"log","kind":"info","msg":"..."}
  {"type":"progress","pct":42,"stage":"Декомпиляция"}
  {"type":"inspect","data":{...}}
  {"type":"done","result":{...}}
  {"type":"error","msg":"...","trace":"..."}

Режимы:
  ModReversEngine.exe --inspect mod.jar
  ModReversEngine.exe --run mod.jar --out DIR [--mc 1.21.11] [--no-remap] ...
"""
import argparse
import contextlib
import json
import os
import sys
import traceback
from pathlib import Path

import core


# Настоящий stdout (JSON-канал). Внутри пайплайна stdout временно перенаправлен
# в stderr, поэтому emit должен писать именно в сохранённый поток.
_STDOUT = None


def emit(obj):
    stream = _STDOUT or sys.stdout
    stream.write(json.dumps(obj, ensure_ascii=False) + "\n")
    stream.flush()


def main(argv=None):
    # Windows-консоль по умолчанию пишет в cp866/cp1251 — интерфейс читает UTF-8.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    global _STDOUT
    _STDOUT = sys.stdout

    ap = argparse.ArgumentParser(prog="ModReversEngine")
    ap.add_argument("--inspect", metavar="JAR")
    ap.add_argument("--run", metavar="JAR")
    ap.add_argument("--out")
    ap.add_argument("--mc", default=core.DEFAULT_MC)
    ap.add_argument("--no-remap", action="store_true")
    ap.add_argument("--no-decompile", action="store_true")
    ap.add_argument("--no-deobf", action="store_true")
    ap.add_argument("--no-postprocess", action="store_true")
    ap.add_argument("--no-runtime-decoder", action="store_true")
    ap.add_argument("--deep", action="store_true",
                    help="несколько проходов деобфускации (сложная обфускация)")
    ap.add_argument("--mode", choices=["auto", "mod", "java"], default="auto",
                    help="стратегия: auto (умный выбор), mod (Minecraft-мод), java (обычный jar)")
    ap.add_argument("--java", help="путь к java.exe (встроенная Java)")
    args = ap.parse_args(argv)

    if args.java:
        os.environ["MODREVERS_JAVA"] = args.java
        os.environ["JAVA_HOME"] = str(Path(args.java).parent.parent)

    if args.inspect:
        try:
            work = Path(os.environ.get("TEMP", os.getcwd())) / "modrevers_inspect"
            jar, _notes = core.prepare_input(
                Path(args.inspect), work,
                lambda k, m: emit({"type": "log", "kind": k, "msg": m}))
            with contextlib.redirect_stdout(sys.stderr):
                info = core.analyze_jar(jar,
                                        lambda k, m: emit({"type": "log", "kind": k, "msg": m}))
            emit({"type": "inspect", "data": core.public_info(info)})
            return 0
        except Exception as e:  # noqa: BLE001
            emit({"type": "error", "msg": str(e), "trace": traceback.format_exc()})
            return 1

    if not args.run:
        emit({"type": "error", "msg": "не указан jar: используйте --run или --inspect"})
        return 2
    if not args.out:
        emit({"type": "error", "msg": "не указана папка результата: --out DIR"})
        return 2

    options = {
        "remap": not args.no_remap,
        "decompile": not args.no_decompile,
        "deobf": not args.no_deobf,
        "postprocess": not args.no_postprocess,
        "runtime_decoder": not args.no_runtime_decoder,
        "deep": args.deep,
        "mode": args.mode,
        "mc": args.mc,
    }

    def log(kind, msg):
        emit({"type": "log", "kind": kind, "msg": str(msg)})

    def progress(pct, stage):
        emit({"type": "progress", "pct": int(pct), "stage": stage})

    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = core.run_pipeline(args.run, args.out, options, log, progress)
        emit({"type": "done", "result": result})
        return 0
    except Exception as e:  # noqa: BLE001
        emit({"type": "error", "msg": str(e), "trace": traceback.format_exc()})
        return 1


if __name__ == "__main__":
    sys.exit(main())
