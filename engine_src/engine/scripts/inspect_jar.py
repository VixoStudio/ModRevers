# -*- coding: utf-8 -*-
"""
inspect_jar.py — "what is inside this mod jar?" for small AI models.

Usage:
  python inspect_jar.py <file.jar> [--extract-libs]

Prints + writes workspace/<jarname>/inspect_report.txt:
  - mod metadata (fabric.mod.json / mods.toml)
  - mixin configs and refmaps
  - obfuscation verdict (intermediary / dev-remapped / official-obf)
  - top packages, embedded jars, access widener
  - exact next-step command for the AI
"""
import argparse
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def classify(names):
    total = 0
    intermediary = 0
    dev_named = 0
    obf_short = 0
    embedded = []
    for n in names:
        if n.endswith(".class"):
            total += 1
            if re.search(r"(?:^|/)class_\d+\.class", n) or "/class_" in n:
                intermediary += 1
            if n.startswith("net/minecraft/") and "class_" not in n:
                dev_named += 1
            last = n.rsplit("/", 1)[-1][:-6]
            if len(last) <= 4 and "$" not in last and re.match(r"^[a-z]+$", last):
                obf_short += 1
        elif n.startswith("META-INF/jars/") and n.endswith(".jar"):
            embedded.append(n)
    return total, intermediary, dev_named, obf_short, embedded


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jar")
    ap.add_argument("--extract-libs", action="store_true", help="unpack META-INF/jars into workspace")
    args = ap.parse_args()

    if not os.path.isfile(args.jar):
        common.out(f"[ERROR] file not found: {args.jar}")
        sys.exit(2)

    base = os.path.splitext(os.path.basename(args.jar))[0]
    ws = common.ensure_workspace(base)
    lines = [f"INSPECT REPORT: {args.jar}"]

    with zipfile.ZipFile(args.jar) as z:
        names = z.namelist()

        total, intermediary, dev_named, obf_short, embedded = classify(names)
        ref_count, ref_files = common.intermediary_refs_in_jar(args.jar)
        lines.append(f"entries: {len(names)}, classes: {total}")
        lines.append(f"intermediary class files (class_NNN.class): {intermediary}")
        lines.append(f"intermediary refs in bytecode: {ref_count} (in {ref_files} class files)")
        lines.append(f"readable net/minecraft class files: {dev_named}")

        fmj = None
        for cand in ("fabric.mod.json",):
            if cand in names:
                fmj = json.loads(z.read(cand).decode("utf-8", "replace"))
        if fmj:
            lines.append("--- fabric.mod.json ---")
            lines.append(f"id: {fmj.get('id')}  version: {fmj.get('version')}  name: {fmj.get('name')}")
            dep_mc = fmj.get("depends", {}).get("minecraft")
            lines.append(f"depends.minecraft: {dep_mc}")
            lines.append(f"entrypoints: {list(fmj.get('entrypoints', {}).keys())}")
            lines.append(f"mixins: {fmj.get('mixins')}")
            lines.append(f"accessWidener: {fmj.get('accessWidener')}")
        else:
            lines.append("fabric.mod.json: NOT FOUND (forge/neoforge or plain jar)")

        mixin_configs = [n for n in names if n.endswith(".mixins.json")]
        refmaps = [n for n in names if n.endswith(".refmap.json")]
        lines.append(f"mixin configs: {mixin_configs}")
        lines.append(f"refmaps: {refmaps}")

        if embedded:
            lines.append(f"EMBEDDED JARS: {embedded}")
            if args.extract_libs:
                libs_dir = os.path.join(ws, "libs")
                os.makedirs(libs_dir, exist_ok=True)
                for e in embedded:
                    target = os.path.join(libs_dir, os.path.basename(e))
                    with open(target, "wb") as fh:
                        fh.write(z.read(e))
                lines.append(f"extracted to: {libs_dir}")

    # verdict
    lines.append("--- VERDICT ---")
    if ref_count > 50:
        lines.append("MOD REFERENCES INTERMEDIARY NAMES (normal Fabric distribution).")
        lines.append("NEXT STEP: bat\\03_GET_SOURCES.bat <this jar>  — it remaps to yarn and decompiles automatically.")
    elif dev_named > 20:
        lines.append("MOD CONTAINS READABLE net/minecraft CLASSES (dev jar). Decompile directly:")
        lines.append("NEXT STEP: java -jar lib\\vineflower-1.12.0.jar <jar> <out-dir>")
    elif obf_short > total * 0.5 and total > 0:
        lines.append("MOD LOOKS OFFICIALLY OBFUSCATED (short a/b/c names). It is likely a vanilla jar, not a mod.")
    else:
        lines.append("MOD-ONLY JAR: own readable classes, no Minecraft references detected.")
        lines.append("NEXT STEP: bat\\09_DECOMPILE_ONLY.bat <jar> <out-dir>")

    report = "\n".join(lines) + "\n"
    common.out(report)
    common.write_report(os.path.join(ws, "inspect_report.txt"), report)


if __name__ == "__main__":
    main()
