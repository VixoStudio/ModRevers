# -*- coding: utf-8 -*-
"""
pipeline.py — full analysis of one mod jar, end to end:

  1. inspect      -> verdict + metadata
  2. remap        -> intermediary -> yarn (only if obfuscated)
  3. decompile    -> readable .java sources
  4. unobf scan   -> leftover obfuscated names + their meanings

Usage:
  python pipeline.py <mod.jar> [--mc 1.21.11] [--no-decompile]

Everything lands in workspace/<jarname>/:
  remapped/<jarname>-yarn.jar, sources/*.java, SUMMARY.txt
SUMMARY.txt is written for the AI: what was done and what to read first.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import inspect_jar  # noqa: E402
import remap_mod  # noqa: E402
import decompile  # noqa: E402
import unobf_scan  # noqa: E402


def count_intermediary_refs(jar):
    refs, _files = common.intermediary_refs_in_jar(jar)
    return refs


def call(fn, argv):
    """Run another script's main() with fake argv; return its exit code."""
    old = sys.argv
    sys.argv = argv
    try:
        fn.main()
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0
    finally:
        sys.argv = old


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jar")
    ap.add_argument("--mc", default=common.DEFAULT_MC)
    ap.add_argument("--no-decompile", action="store_true")
    args = ap.parse_args()

    if not os.path.isfile(args.jar):
        common.out(f"[ERROR] jar not found: {args.jar}")
        sys.exit(2)

    base = os.path.splitext(os.path.basename(args.jar))[0]
    ws = common.ensure_workspace(base)
    steps = []

    # 1. inspect
    code = call(inspect_jar, ["inspect_jar.py", args.jar])
    steps.append(f"inspect: exit {code} (see inspect_report.txt)")

    work_jar = args.jar
    # 2. remap when needed
    if count_intermediary_refs(work_jar) > 50:
        remapped = os.path.join(ws, "remapped", f"{base}-yarn.jar")
        code = call(remap_mod, ["remap_mod.py", work_jar, remapped, "--mc", args.mc])
        if code == 0 and os.path.isfile(remapped):
            steps.append(f"remap: OK -> {remapped}")
            work_jar = remapped
        else:
            steps.append(f"remap: FAILED (exit {code}) — see output above")
            common.out("[ABORT] fix remap first; sources would be unreadable.")
            common.write_report(os.path.join(ws, "SUMMARY.txt"), "\n".join(steps) + "\n")
            sys.exit(1)
    else:
        steps.append("remap: SKIPPED (no intermediary classes)")

    # 3. decompile
    src = os.path.join(ws, "sources")
    if not args.no_decompile:
        code = call(decompile, ["decompile.py", work_jar, src])
        steps.append(f"decompile: exit {code} -> {src}" + (" (OK)" if code == 0 else " (FAILED)"))
    else:
        steps.append("decompile: SKIPPED (--no-decompile)")

    # 4. unobf scan
    if os.path.isdir(src):
        code = call(unobf_scan, ["unobf_scan.py", src, "--mc", args.mc])
        steps.append(f"unobf scan: exit {code} (see workspace/unobf_scan_report.txt)")

    summary = ["PIPELINE SUMMARY", f"jar: {args.jar}", ""]
    summary += [f"[{i+1}] {s}" for i, s in enumerate(steps)]
    summary += ["", "READ FIRST (if sources exist):",
                f"  1. {os.path.join(ws, 'inspect_report.txt')}",
                "  2. mod main class from fabric.mod.json entrypoints",
                "  3. *.mixins.json — every entry is a candidate crash source",
                "  4. workspace/unobf_scan_report.txt"]
    text = "\n".join(summary) + "\n"
    common.out("")
    common.out(text)
    common.write_report(os.path.join(ws, "SUMMARY.txt"), text)


if __name__ == "__main__":
    main()
