# -*- coding: utf-8 -*-
"""
build_vibevisual.py — build the VibeVisual mod and install the JAR
(the known-good flow from D:\\All\\M.Visual\\VibeVisual\\mod).

Usage:
  python build_vibevisual.py [--no-install]

Steps:
  1. gradle clean build in D:\\All\\M.Visual\\VibeVisual\\mod (JDK 21 from VisualVault)
  2. copy build\\libs\\vibevisual-0.1.0.jar
       -> D:\\All\\M.Visual\\VibeVisual\\vibevisual-0.1.0.jar
       -> <profile>\\mods\\vibevisual-0.1.0.jar
  3. print final size + timestamp for verification
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

MOD_DIR = r"D:\All\M.Visual\VibeVisual\mod"
GRADLE = (r"C:\Users\Admin\.gradle\wrapper\dists\gradle-9.5.0-bin"
          r"\bvnork1r7n8i6kp5cnkibsc9q\gradle-9.5.0\bin\gradle.bat")
JDK = r"D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2"
PROJECT_JAR = r"D:\All\M.Visual\VibeVisual\vibevisual-0.1.0.jar"
PROFILE_MODS = (r"C:\Users\Admin\AppData\Roaming\AstralRinthApp"
                r"\profiles\VanilaSuper+\mods\vibevisual-0.1.0.jar")
JAR_NAME = "vibevisual-0.1.0.jar"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-install", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(MOD_DIR):
        common.out(f"[ERROR] mod dir not found: {MOD_DIR}")
        sys.exit(2)
    if not os.path.isfile(GRADLE):
        common.out(f"[ERROR] gradle.bat not found: {GRADLE}")
        sys.exit(2)

    env = dict(os.environ)
    env["JAVA_HOME"] = JDK
    env["Path"] = os.path.join(JDK, "bin") + os.pathsep + env.get("Path", "")

    common.out("[INFO] gradle clean build ...")
    code, log = common.run([GRADLE, "clean", "build", "--console=plain"], cwd=MOD_DIR)
    tail = log[-1500:]
    common.out(tail)
    if code != 0 or "BUILD SUCCESSFUL" not in log:
        common.out("[ERROR] build FAILED — do NOT install.")
        sys.exit(1)

    built = os.path.join(MOD_DIR, "build", "libs", JAR_NAME)
    if not os.path.isfile(built):
        common.out(f"[ERROR] built jar missing: {built}")
        sys.exit(1)

    if not args.no_install:
        shutil.copyfile(built, PROJECT_JAR)
        os.makedirs(os.path.dirname(PROFILE_MODS), exist_ok=True)
        shutil.copyfile(built, PROFILE_MODS)
        for p in (PROJECT_JAR, PROFILE_MODS):
            st = os.stat(p)
            common.out(f"[OK] installed: {p}  ({st.st_size} bytes)")
    else:
        common.out(f"[OK] built only: {built}")


if __name__ == "__main__":
    main()
