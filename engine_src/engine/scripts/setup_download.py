# -*- coding: utf-8 -*-
"""
setup_download.py — download decompiler, remapper and mappings for a MC version.

Usage:
  python setup_download.py [mc_version]        (default 1.21.11)

Downloads into lib/ and mappings/<mc>/:
  vineflower (decompiler), tiny-remapper fat jar (remapper),
  yarn.tiny (intermediary->named), intermediary.tiny (official->intermediary),
  client-mojmap.txt (Mojang official ProGuard mappings).
Skips what already exists, so it is safe to run twice.
"""
import io
import json
import os
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

MAVEN_FABRIC = "https://maven.fabricmc.net"
MAVEN_CENTRAL = "https://repo1.maven.org/maven2"
META = "https://meta.fabricmc.net/v2/versions"


def fetch(url):
    common.out(f"[GET] {url}")
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def fetch_json(url):
    return json.loads(fetch(url).decode("utf-8"))


def main():
    mc = sys.argv[1] if len(sys.argv) > 1 else common.DEFAULT_MC
    os.makedirs(common.LIB_DIR, exist_ok=True)
    mdir = os.path.join(common.MAPPINGS_DIR, mc)
    os.makedirs(mdir, exist_ok=True)

    # 1) tools
    if not os.path.isfile(common.VINEFLOWER_JAR):
        meta = fetch_json(f"{MAVEN_CENTRAL}/org/vineflower/vineflower/maven-metadata.xml")
        ver = meta["versioning"]["release"]
        url = f"{MAVEN_CENTRAL}/org/vineflower/vineflower/{ver}/vineflower-{ver}.jar"
        with open(common.VINEFLOWER_JAR, "wb") as fh:
            fh.write(fetch(url))
    else:
        common.out("[SKIP] vineflower present")

    if not os.path.isfile(common.TINY_REMAPPER_JAR):
        meta = fetch_json(f"{MAVEN_FABRIC}/net/fabricmc/tiny-remapper/maven-metadata.xml")
        ver = meta["versioning"]["release"]
        url = f"{MAVEN_FABRIC}/net/fabricmc/tiny-remapper/{ver}/tiny-remapper-{ver}-fat.jar"
        with open(common.TINY_REMAPPER_JAR, "wb") as fh:
            fh.write(fetch(url))
    else:
        common.out("[SKIP] tiny-remapper present")

    # 2) yarn
    yarn_tiny = os.path.join(mdir, "yarn.tiny")
    if not os.path.isfile(yarn_tiny):
        builds = fetch_json(f"{META}/yarn/{mc}?limit=1")
        if not builds:
            common.out(f"[ERROR] no yarn builds for {mc}")
            sys.exit(1)
        ver = builds[0]["version"]  # e.g. 1.21.11+build.6
        quoted = ver.replace("+", "%2B")
        jar_bytes = fetch(f"{MAVEN_FABRIC}/net/fabricmc/yarn/{quoted}/yarn-{quoted}-v2.jar")
        with zipfile.ZipFile(io.BytesIO(jar_bytes)) as z:
            with open(yarn_tiny, "wb") as fh:
                fh.write(z.read("mappings/mappings.tiny"))
    else:
        common.out("[SKIP] yarn.tiny present")

    # 3) intermediary
    inter_tiny = os.path.join(mdir, "intermediary.tiny")
    if not os.path.isfile(inter_tiny):
        jar_bytes = fetch(f"{MAVEN_FABRIC}/net/fabricmc/intermediary/{mc}/intermediary-{mc}-v2.jar")
        with zipfile.ZipFile(io.BytesIO(jar_bytes)) as z:
            with open(inter_tiny, "wb") as fh:
                fh.write(z.read("mappings/mappings.tiny"))
    else:
        common.out("[SKIP] intermediary.tiny present")

    # 4) mojang official
    mojmap = os.path.join(mdir, "client-mojmap.txt")
    if not os.path.isfile(mojmap):
        manifest = fetch_json("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
        vurl = next((v["url"] for v in manifest["versions"] if v["id"] == mc), None)
        if vurl:
            vj = fetch_json(vurl)
            murl = vj.get("downloads", {}).get("client_mappings", {}).get("url")
            if murl:
                with open(mojmap, "wb") as fh:
                    fh.write(fetch(murl))
        else:
            common.out(f"[WARN] version {mc} not in Mojang manifest; mojmap skipped")
    else:
        common.out("[SKIP] client-mojmap.txt present")

    common.out("[OK] setup complete for " + mc)
    common.out(f"     lib:      {common.LIB_DIR}")
    common.out(f"     mappings: {mdir}")


if __name__ == "__main__":
    main()
