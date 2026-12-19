# -*- coding: utf-8 -*-
"""
deobf_lookup.py — translate obfuscated Minecraft names to readable ones (and back).

The mini-skill behind knowledge/MAPPINGS_GUIDE.md. Works fully offline.

Usage:
  python deobf_lookup.py <query> [--mc 1.21.11]

Query forms:
  class_329                                  intermediary class
  net/minecraft/class_329                    intermediary class (full path)
  net.minecraft.client.gui.hud.InGameHud     yarn class (dots or slashes)
  method_1753                                intermediary method (all owners)
  field_2056                                 intermediary field (all owners)
  render                                     yarn member name (all owners)
  class_329#method_1753                      member inside a class

Printed for classes: intermediary -> yarn -> official(mojmap, best effort).
Exit codes: 0 = found, 1 = not found, 2 = mappings missing.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


class MappingsBundle:
    """yarn.tiny (intermediary<->named) + intermediary.tiny (official<->intermediary)."""

    def __init__(self, mc):
        paths = common.mappings_for(mc)
        self.yarn = common.TinyMappings(paths["yarn_tiny"]) if os.path.isfile(paths["yarn_tiny"]) else None
        self.inter = common.TinyMappings(paths["intermediary_tiny"]) if os.path.isfile(paths["intermediary_tiny"]) else None
        self.mojmap = self._load_mojmap(paths["mojmap_txt"]) if os.path.isfile(paths["mojmap_txt"]) else {}

    @staticmethod
    def _load_mojmap(path):
        """ProGuard txt: '<deobf> -> <obf>:' — build obf -> deobf dict (classes only)."""
        out = {}
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if "->" in line and line.rstrip().endswith(":") and not line.startswith("    ") and not line.startswith("\t"):
                        left, right = line.split("->", 1)
                        deobf = left.strip().replace(".", "/")
                        obf = right.strip().rstrip(":")
                        out[obf] = deobf
        except OSError:
            pass
        return out

    def class_official(self, intermediary):
        """official-obfuscated -> mojmap name, via official->intermediary reverse."""
        if self.inter is None:
            return None
        for names in self.inter.classes.values():
            if names.get("intermediary") == intermediary:
                off = names.get("official")
                return self.mojmap.get(off, off)
        return None


def normalize(q):
    q = q.strip()
    if "#" in q:
        cls, member = q.split("#", 1)
        return cls, member
    return q, None


def lookup_class(b, name):
    """Find class across all known namespaces; print the full picture.
    Accepts full path or simple name (class_329, InGameHud, ...)."""
    name_slash = name.replace(".", "/")
    rows = []

    def find_in(tiny, ns):
        c = tiny._find_class(ns, name_slash)
        if c is not None:
            return c
        # suffix match by simple name
        for cand in tiny.classes.values():
            cn = cand.get(ns) or ""
            if cn.endswith("/" + name_slash) or cn == name_slash:
                return cand
        return None

    y = b.yarn
    if y is not None:
        c = find_in(y, "intermediary") or find_in(y, "named")
        if c is not None:
            rows.append(("yarn.tiny", c.get("intermediary"), c.get("named")))
    if b.inter is not None:
        c = find_in(b.inter, "intermediary") or find_in(b.inter, "official")
        if c is not None:
            rows.append(("intermediary.tiny", c.get("official"), c.get("intermediary")))

    if not rows:
        return False

    common.out("=== CLASS ===")
    inter = rows[0][1]
    named = rows[0][2] if rows[0][0] == "yarn.tiny" else None
    if named is None and b.yarn is not None and inter:
        named = b.yarn.cls("intermediary", "named", inter)
    official = b.class_official(inter) if inter else None
    common.out(f"intermediary : {inter}")
    common.out(f"yarn (named) : {named}")
    common.out(f"official     : {official or '?'}")

    if b.yarn is not None and inter:
        members = b.yarn.members_of_class("intermediary", inter)
        if members:
            common.out(f"--- members ({len(members)}, first 30) ---")
            for m in members[:30]:
                d = m["d"].get("named", "")
                short = d[d.rfind("(") + 1:] if m["kind"] == "m" else d
                common.out(f"  {m['kind']}  {m['m'].get('intermediary')}  ->  {m['m'].get('named')}   {d}")
    return True


def lookup_member(b, member):
    """Find member by intermediary OR yarn name across all classes."""
    hits = []
    if b.yarn is not None:
        hits = b.yarn.members_by_name("intermediary", member) or b.yarn.members_by_name("named", member)
    if not hits:
        return False
    common.out(f"=== MEMBER '{member}' : {len(hits)} match(es), first 40 ===")
    for m in hits[:40]:
        owner = m["owner"]
        common.out(
            f"  {m['kind']}  {owner.get('intermediary')}#{m['m'].get('intermediary')}"
            f"  ->  {owner.get('named')}#{m['m'].get('named')}"
        )
        common.out(f"      desc: {m['d'].get('intermediary')}")
    return True


def lookup_member_in_class(b, cls, member):
    name_slash = cls.replace(".", "/")
    if b.yarn is None:
        return False

    def find(tiny, ns):
        c = tiny._find_class(ns, name_slash)
        if c is not None:
            return c
        for cand in tiny.classes.values():
            cn = cand.get(ns) or ""
            if cn.endswith("/" + name_slash):
                return cand
        return None

    c = find(b.yarn, "intermediary") or find(b.yarn, "named")
    if c is None:
        return False
    m = (b.yarn.member_in_class("intermediary", c.get("intermediary"), member)
         or b.yarn.member_in_class("named", c.get("named"), member))
    if m is None:
        return False
    o = m["owner"]
    common.out("=== MEMBER IN CLASS ===")
    common.out(f"{o.get('intermediary')}#{m['m'].get('intermediary')} -> {o.get('named')}#{m['m'].get('named')}")
    desc_i = m["d"].get("intermediary")
    desc_n = m["d"].get("named")
    if desc_n:
        common.out(f"descriptor: {desc_i}  ->  {desc_n}")
    else:
        common.out(f"descriptor (intermediary): {desc_i}")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", help="class_329 | method_1753 | InGameHud | class_329#method_1753 ...")
    ap.add_argument("--mc", default=common.DEFAULT_MC)
    args = ap.parse_args()

    if not os.path.isfile(common.mappings_for(args.mc)["yarn_tiny"]):
        common.out(f"[ERROR] mappings for {args.mc} not found. Run bat\\01_SETUP.bat {args.mc}")
        sys.exit(2)

    b = MappingsBundle(args.mc)
    cls, member = normalize(args.query)

    if member is not None:
        ok = lookup_member_in_class(b, cls, member)
    elif cls.startswith(("method_", "field_")):
        ok = lookup_member(b, cls)
    elif cls.startswith("class_") or "/class_" in cls or "class_" in cls:
        ok = lookup_class(b, cls)
    elif cls.startswith(("net/", "net.", "com.", "com/")):
        ok = lookup_class(b, cls)
    else:
        # bare word: try member name first, then class simple name
        ok = lookup_member(b, cls)
        if not ok:
            ok = lookup_class(b, cls)
    if not ok:
        common.out(f"[NOT FOUND] '{args.query}'. Check spelling or mappings version (--mc).")
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
