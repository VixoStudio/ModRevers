# -*- coding: utf-8 -*-
"""
unobf_scan.py — scan decompiled sources for leftover obfuscated names
(class_NNN / method_NNN / field_NNN) and print what they mean in yarn.

Usage:
  python unobf_scan.py <sources-dir> [--mc 1.21.11]

Writes workspace/unobf_scan_report.txt. A clean remapped mod should report 0 hits;
if hits remain, the file tells you the readable name for each id.
"""
import argparse
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

PATTERN = re.compile(r"\b(class|method|field)_\d+\b")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sources_dir")
    ap.add_argument("--mc", default=common.DEFAULT_MC)
    args = ap.parse_args()

    if not os.path.isdir(args.sources_dir):
        common.out(f"[ERROR] directory not found: {args.sources_dir}")
        sys.exit(2)

    file_hits = Counter()
    id_hits = Counter()
    total = 0
    for root, _dirs, files in os.walk(args.sources_dir):
        for f in files:
            if not f.endswith((".java", ".json")):
                continue
            p = os.path.join(root, f)
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            found = PATTERN.findall(text)
            if found:
                hits = PATTERN.findall(text)
                ids = [f"{kind}_{num}" for kind, num in
                       re.findall(r"\b(class|method|field)_(\d+)\b", text)]
                file_hits[os.path.relpath(p, args.sources_dir)] = len(ids)
                for i in ids:
                    id_hits[i] += 1
                total += len(ids)

    lines = [f"UNOBF SCAN: {args.sources_dir}"]
    lines.append(f"files with obfuscated names: {len(file_hits)}")
    lines.append(f"total occurrences: {total}")
    if file_hits:
        lines.append("--- top files ---")
        for path, n in file_hits.most_common(20):
            lines.append(f"  {n:5d}  {path}")

    if id_hits and total:
        yarn = common.load_yarn(args.mc)
        lines.append("--- resolution (unique ids) ---")
        shown = 0
        for obf_id in list(id_hits)[:80]:
            kind = obf_id.split("_")[0]
            if kind == "class":
                named = yarn.cls("intermediary", "named", obf_id)
                res = named or "?"
            else:
                ms = yarn.members_by_name("intermediary", obf_id)
                if not ms:
                    res = "?"
                elif len(ms) == 1:
                    res = f"{ms[0]['owner'].get('named')}#{ms[0]['m'].get('named')}"
                else:
                    res = f"AMBIGUOUS ({len(ms)} owners), first: {ms[0]['owner'].get('named')}#{ms[0]['m'].get('named')}"
            lines.append(f"  {obf_id} -> {res}")
            shown += 1
        lines.append(f"(resolved {shown} of {len(id_hits)} unique ids; "
                     f"more: bat\\04_DEOBF_LOOKUP.bat <id>)")

    if total == 0:
        lines.append("CLEAN: no obfuscated names left. Sources are fully readable.")

    report = "\n".join(lines) + "\n"
    common.out(report)
    common.write_report(os.path.join(common.WORKSPACE, "unobf_scan_report.txt"), report)


if __name__ == "__main__":
    main()
