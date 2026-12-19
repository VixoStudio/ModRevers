# -*- coding: utf-8 -*-
"""
Shared helpers for AI Mod Toolkit.

Every script imports this module. It resolves:
  - toolkit folders (lib, mappings, workspace)
  - java.exe (known JDK path first, then PATH)
  - MC version -> mappings files
  - Tiny v2 mappings parser (classes + members, any namespace pair)
"""
import os
import re
import subprocess
import sys

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB_DIR = os.path.join(TOOLKIT, "lib")
MAPPINGS_DIR = os.path.join(TOOLKIT, "mappings")
WORKSPACE = os.path.join(TOOLKIT, "workspace")
KNOWLEDGE_DIR = os.path.join(TOOLKIT, "knowledge")

VINEFLOWER_JAR = os.path.join(LIB_DIR, "vineflower-1.12.0.jar")
TINY_REMAPPER_JAR = os.path.join(LIB_DIR, "tiny-remapper-0.15.0-fat.jar")

DEFAULT_MC = "1.21.11"

JAVA_CANDIDATES = [
    r"D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2\bin\java.exe",
    r"C:\Program Files\Java\jdk-21\bin\java.exe",
]

INTERMEDIARY_CLASS_RE = re.compile(r"(?:^|[/\s])(class_\d+)")
INTERMEDIARY_MEMBER_RE = re.compile(r"\b(method|field)_\d+\b")
OFFICIAL_OBF_CLASS_RE = re.compile(r"(?:^|/)[a-z]{1,3}/[a-z]{1,4}$")


def find_java():
    """Return path to java.exe, or None."""
    for c in JAVA_CANDIDATES:
        if os.path.isfile(c):
            return c
    found = _which("java.exe") or _which("java")
    return found


def _which(name):
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = os.path.join(d.strip('"'), name)
        if os.path.isfile(p):
            return p
    return None


def mappings_for(mc=DEFAULT_MC):
    """Return dict of mapping file paths for a MC version (may contain missing ones)."""
    d = os.path.join(MAPPINGS_DIR, mc)
    return {
        "dir": d,
        "yarn_tiny": os.path.join(d, "yarn.tiny"),
        "intermediary_tiny": os.path.join(d, "intermediary.tiny"),
        "mojmap_txt": os.path.join(d, "client-mojmap.txt"),
    }


def ensure_workspace(name=None):
    d = WORKSPACE if name is None else os.path.join(WORKSPACE, name)
    os.makedirs(d, exist_ok=True)
    return d


def run(cmd, capture=True, cwd=None):
    """Run a command; return (exit_code, combined_output)."""
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
    )
    return proc.returncode, proc.stdout or ""


def run_java(java_args, capture=True):
    """Run java with the toolkit JVM (adds -Xmx4G for heavy tools)."""
    java = find_java()
    if java is None:
        print("[ERROR] java.exe not found. Install JDK 21 or fix JAVA_CANDIDATES in scripts/common.py")
        return 1, ""
    cmd = [java] + java_args
    return run(cmd, capture=capture)


class TinyMappings:
    """
    Parser for Tiny v2 mappings files.

    Load once, then query:
      cls(from_ns, to_ns, name) -> mapped class or None
      members_by_name(ns, name) -> list of member dicts
      members_of_class(class_in_some_ns) -> list of member dicts

    Member dict keys: kind ('m'|'f'), per-namespace descs and names:
      {'m': {ns: name}, 'd': {ns: descriptor}, 'owner': {ns: class name}}
    """

    def __init__(self, path):
        self.path = path
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        header = lines[0].split("\t")
        # header: ['tiny','2','0', ns0, ns1, ...]
        self.namespaces = header[3:]
        self.index = {ns: i for i, ns in enumerate(self.namespaces)}
        self.classes = {}  # tuple: (name_ns0, name_ns1...) -> {ns: name}
        self.members = []  # flat list of member dicts
        self._by_name = {}  # ns -> name -> [member]
        n = len(self.namespaces)
        current = None
        for line in lines[1:]:
            if not line or line.startswith("#"):
                continue
            stripped = line.lstrip("\t")
            indent = len(line) - len(stripped)
            parts = stripped.split("\t")
            tag = parts[0]
            if indent == 0 and tag == "c":
                names = parts[1:1 + n]
                current = dict(zip(self.namespaces, names))
                self.classes[tuple(names)] = current
            elif indent >= 1 and tag in ("m", "f") and current is not None:
                # Tiny v2 allows omitting descriptors that repeat the previous
                # namespace's descriptor: last n tokens are ALWAYS names,
                # everything between tag and names are prefix-aligned descriptors.
                tokens = parts[1:]
                if len(tokens) < n:
                    continue
                names = tokens[-n:]
                descs = tokens[:-n]
                member = {
                    "kind": tag,
                    "d": {ns: descs[i] for i, ns in enumerate(self.namespaces[:len(descs)])},
                    "m": dict(zip(self.namespaces, names)),
                    "owner": current,
                }
                self.members.append(member)
            # p/a sub-lines are ignored on purpose

    def cls(self, from_ns, to_ns, name):
        """Map a single class name from_ns -> to_ns; returns str or None."""
        c = self._find_class(from_ns, name)
        if c is None:
            return None
        return c.get(to_ns)

    def _find_class(self, ns, name):
        name = name.replace(".", "/")
        for c in self.classes.values():
            if c.get(ns) == name:
                return c
        return None

    def members_by_name(self, ns, name):
        """All members whose name in ns equals `name`."""
        out = []
        for m in self.members:
            if m["m"].get(ns) == name:
                out.append(m)
        return out

    def members_of_class(self, ns, class_name):
        c = self._find_class(ns, class_name)
        if c is None:
            return []
        return [m for m in self.members if m["owner"] is c]

    def member_in_class(self, ns, class_name, member_name):
        for m in self.members_of_class(ns, class_name):
            if m["m"].get(ns) == member_name:
                return m
        return None


def intermediary_refs_in_jar(jar_path):
    """Count intermediary name references (class_NNN/method_NNN/field_NNN)
    found in the *bytecode content* of class files. Fabric distribution jars
    have readable own class names but intermediary references inside."""
    refs = 0
    files_with_refs = 0
    pat = re.compile(rb"\b(class|method|field)_\d+\b")
    import zipfile
    with zipfile.ZipFile(jar_path) as z:
        for name in z.namelist():
            if not name.endswith(".class"):
                continue
            data = z.read(name)
            hits = len(pat.findall(data))
            if hits:
                files_with_refs += 1
                refs += hits
    return refs, files_with_refs


def load_yarn(mc=DEFAULT_MC):
    p = mappings_for(mc)["yarn_tiny"]
    if not os.path.isfile(p):
        print(f"[ERROR] yarn.tiny not found: {p}")
        print("Run bat\\01_SETUP.bat %MC_VERSION% first.")
        sys.exit(2)
    return TinyMappings(p)


def out(msg=""):
    print(msg, flush=True)


def write_report(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    out(f"[OK] report written: {path}")
