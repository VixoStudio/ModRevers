# -*- coding: utf-8 -*-
"""
crash_digest.py — extract the important parts of the newest Minecraft crash
report + latest.log and attach fix hints from this project's experience.

Usage:
  python crash_digest.py [profile_dir]

Default profile: C:\\Users\\Admin\\AppData\\Roaming\\AstralRinthApp\\profiles\\VanilaSuper+
Writes workspace/crash_digest.txt and prints the same text.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

DEFAULT_PROFILE = r"C:\Users\Admin\AppData\Roaming\AstralRinthApp\profiles\VanilaSuper+"

# keyword -> (what it usually means, what to do). Real cases are in knowledge/KNOWN_CRASHES.md
ADVICE = [
    (("InjectionError", "failed injection check"),
     "Mixin injection target missing (game method changed in this MC version). "
     "Find the mixin class, decide: port the injection point or disable it "
     "(remove from BOTH arrays of vibevisual.mixins.json). See knowledge/MIXIN_GUIDE.md."),
    (("Scanned 0 target",),
     "Same as InjectionError: the @Inject/@ModifyArg target method was not found. "
     "Decompile vanilla sources and check the real method name/signature."),
    (("is in a defined mixin package", "cannot be referenced directly"),
     "A plain class/interface lives inside the mixin package and is loaded directly. "
     "Move it OUT of vibe.visual.mixin.* into a normal package (duck interfaces too)."),
    (("Not a JSON Object: null",),
     "A resource descriptor was read from a missing file (often shaders/*.json). "
     "Cross-check every static registration against files in resources; disable the missing one."),
    (("USAGE_COPY_DST",),
     "GPU buffer written via command encoder was created without USAGE_COPY_DST. "
     "Add the flag where the buffer is created (see UiBatch.ensureGpuBuffer)."),
    (("ArrayDeque", "pushTarget"),
     "null pushed into ArrayDeque (depth attachment may legally be null). "
     "Use a LinkedList for nullable stacks (see VVState.DEPTH_TARGETS)."),
    (("NoSuchMethodException", "<init>"),
     "Entrypoint class cannot be constructed: must be a plain class with public "
     "no-arg constructor implementing ClientModInitializer (not an enum)."),
    (("Rendering overlay",),
     "Crash during resource reload — usually a mod renderer touching class init too early."),
    (("Rendering screen",),
     "Crash while drawing a Screen — look at the vibe.* frames: which screen and which draw call."),
    (("Resizing VibeVisual", "capacity limit"),
     "Batch layer grows every frame — shapes are enqueued each frame without reset. "
     "Check beginGuiFrame/flushGui pairing for the active screen."),
    (("401",),
     "Auth/Realms offline error. NOT related to mods. Ignore unless the task is auth."),
]


def newest(pattern):
    files = glob.glob(pattern)
    return max(files, key=os.path.getmtime) if files else None


def main():
    profile = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PROFILE
    if not os.path.isdir(profile):
        common.out(f"[ERROR] profile dir not found: {profile}")
        sys.exit(2)

    crash = newest(os.path.join(profile, "crash-reports", "crash-*.txt"))
    latest = os.path.join(profile, "logs", "latest.log")

    lines = ["CRASH DIGEST", f"profile: {profile}"]
    if crash:
        lines.append(f"crash report: {crash}")
        text = open(crash, "r", encoding="utf-8", errors="replace").read()
        m = re.search(r"Description:\s*(.+)", text)
        if m:
            lines.append(f"description: {m.group(1).strip()}")
        lines.append("--- caused by / stack head ---")
        for line in text.splitlines():
            s = line.strip()
            if s.startswith(("Caused by:", "Description:", "at knot//")) or "Exception" in s or "Error" in s:
                lines.append("  " + s[:180])
            if len(lines) > 90:
                break
    else:
        lines.append("crash report: NONE (client may still be running)")

    if os.path.isfile(latest):
        with open(latest, "r", encoding="utf-8", errors="replace") as fh:
            log_lines = fh.readlines()
        lines.append(f"latest.log: {len(log_lines)} lines")
        lines.append("--- recent ERROR/Exception lines ---")
        for line in log_lines[-400:]:
            if any(k in line for k in ("ERROR", "Exception", "Caused by", "VibeVisual", "Stopping")):
                lines.append("  " + line.rstrip()[:200])

    joined = "\n".join(lines)
    hints = []
    for keys, advice in ADVICE:
        if any(k in joined for k in keys):
            hints.append(f"- [{keys[0]}] {advice}")
    if hints:
        lines.append("--- HINTS (from KNOWN_CRASHES.md) ---")
        lines.extend(hints)
    else:
        lines.append("--- HINTS ---")
        lines.append("No known pattern matched. Read the full crash report yourself.")

    report = "\n".join(lines) + "\n"
    common.out(report)
    common.write_report(os.path.join(common.WORKSPACE, "crash_digest.txt"), report)


if __name__ == "__main__":
    main()
