# -*- coding: utf-8 -*-
"""
remap_mod.py — remove Fabric intermediary obfuscation from a mod jar (intermediary -> yarn).

Usage:
  python remap_mod.py <in.jar> <out.jar> [--mc 1.21.11]

This uses tiny-remapper with mappings/<mc>/yarn.tiny (namespaces intermediary -> named).
After this, class_329 becomes net/minecraft/client/gui/hud/InGameHud and the jar can be
decompiled into readable sources.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--mc", default=common.DEFAULT_MC)
    args = ap.parse_args()

    if not os.path.isfile(args.input):
        common.out(f"[ERROR] input jar not found: {args.input}")
        sys.exit(2)
    if not os.path.isfile(common.TINY_REMAPPER_JAR):
        common.out("[ERROR] lib\\tiny-remapper-...-fat.jar missing. Run bat\\01_SETUP.bat")
        sys.exit(2)

    mappings = common.mappings_for(args.mc)
    yarn = mappings["yarn_tiny"]
    if not os.path.isfile(yarn):
        common.out(f"[ERROR] {yarn} not found. Run bat\\01_SETUP.bat {args.mc}")
        sys.exit(2)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    common.out(f"[INFO] remap {args.input}")
    common.out(f"[INFO] mappings: {yarn} (intermediary -> named)")
    code, log = common.run_java(["-jar", common.TINY_REMAPPER_JAR,
                                 args.input, args.output, yarn, "intermediary", "named"])
    if code != 0:
        common.out(f"[ERROR] tiny-remapper failed (exit {code}):")
        common.out(log[-4000:])
        sys.exit(1)
    common.out(f"[OK] remapped jar: {args.output}")
    sys.exit(0)


if __name__ == "__main__":
    main()
