# -*- coding: utf-8 -*-
"""
decompile.py — turn a (remapped) jar into .java sources with Vineflower.

Usage:
  python decompile.py <in.jar> <out-dir> [--extra "..."]

Vineflower needs ~1-4 GB RAM and a few minutes for a big mod.
The output is plain .java files: <out-dir>/<package path>/<Class>.java
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jar")
    ap.add_argument("outdir")
    ap.add_argument("--extra", default="", help="extra vineflower options, e.g. '-ind=\"    \"'")
    args = ap.parse_args()

    if not os.path.isfile(args.jar):
        common.out(f"[ERROR] jar not found: {args.jar}")
        sys.exit(2)
    if not os.path.isfile(common.VINEFLOWER_JAR):
        common.out("[ERROR] lib\\vineflower jar missing. Run bat\\01_SETUP.bat")
        sys.exit(2)

    os.makedirs(args.outdir, exist_ok=True)
    common.out(f"[INFO] decompiling {args.jar} -> {args.outdir}")
    common.out("[INFO] this can take minutes; do NOT interrupt.")
    java_args = ["-Xmx4G", "-jar", common.VINEFLOWER_JAR]
    if args.extra:
        java_args += args.extra.split()
    java_args += [args.jar, args.outdir]
    code, log = common.run_java(java_args)
    tail = log[-2500:] if log else ""
    if code != 0:
        common.out(f"[ERROR] vineflower failed (exit {code}):")
        common.out(tail)
        sys.exit(1)
    count = 0
    for root, _dirs, files in os.walk(args.outdir):
        count += sum(1 for f in files if f.endswith(".java"))
    common.out(f"[OK] decompiled .java files: {count}")
    if count == 0:
        common.out(tail)
    sys.exit(0)


if __name__ == "__main__":
    main()
