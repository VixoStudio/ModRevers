# -*- coding: utf-8 -*-
"""
postprocess.py — починка типовых дефектов декомпиляции Vineflower.

Собрано из проверенных скриптов VisualVault\\reverse\\scripts:
  * fix_keywords      — идентификаторы вида `obj.do()` / `private int if;` → `$do` / `$if`
  * transform_records — record с полями в теле → компоненты в шапке; `X.$class` → `X.class`

Все правки — только в переданном корне (обычно <out>/sources).
"""
import re
from pathlib import Path

# ------------------------------------------------------------------ keywords

KEYWORDS = [
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const",
    "continue", "default", "do", "double", "else", "enum", "extends", "final", "finally", "float",
    "for", "goto", "if", "implements", "import", "instanceof", "int", "interface", "long", "native",
    "new", "package", "private", "protected", "public", "return", "short", "static", "strictfp",
    "switch", "synchronized", "throw", "throws", "transient", "try", "void",
    "volatile", "while", "_",
]
KW_ALT = "|".join(re.escape(k) for k in KEYWORDS)

DOT_USE_RE = re.compile(r"\.(" + KW_ALT + r")\b")
DECL_RE = re.compile(
    r"(?m)^(\s*(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?[\w<>\[\].]+\s+)"
    r"(" + KW_ALT + r")(\s*[;=(])"
)
RESTORE_RE = re.compile(r"\.\$(this|super)\b")


def fix_keywords(text):
    n_dot = n_decl = 0

    def dot_sub(m):
        nonlocal n_dot
        n_dot += 1
        return ".$" + m.group(1)

    def decl_sub(m):
        nonlocal n_decl
        n_decl += 1
        return m.group(1) + "$" + m.group(2) + m.group(3)

    text, _n_restore = RESTORE_RE.subn(r".\1", text)
    text = DOT_USE_RE.sub(dot_sub, text)
    text = DECL_RE.sub(decl_sub, text)
    return text, n_dot, n_decl


# ------------------------------------------------------------------ records

HEADER_RE = re.compile(
    r"((?:public|private|protected)?\s*(?:static\s+)?(?:final\s+)?record\s+\w+\s*\()"
    r"([^)]*)\)\s*((?:(?:implements|extends)\s+[\w,.\s]+?)?\{)"
)
FIELD_RE = re.compile(r"^\s*private\s+final\s+([\w<>\[\]., ?]+?)\s+(\w+)\s*;\s*$")
PRIM_CLASS_RE = re.compile(r"([\w$.]+)\.\$class\b")


def transform_records(text):
    out, pos, fixed, moved = [], 0, 0, 0
    for m in HEADER_RE.finditer(text):
        start, end = m.span()
        body_start = end
        lines = text[body_start:].splitlines(keepends=True)
        fields, consumed = [], 0
        for ln in lines:
            fm = FIELD_RE.match(ln)
            if fm:
                fields.append((fm.group(1).strip(), fm.group(2)))
                consumed += len(ln)
            elif ln.strip() == "" and not fields:
                consumed += len(ln)
            else:
                break
        if not fields:
            out.append(text[pos:start])
            out.append(m.group(0))
            pos = end
            continue
        existing = m.group(2).strip()
        comps = ", ".join(f"{t} {n}" for t, n in fields)
        merged = (existing + ", " + comps) if existing else comps
        out.append(text[pos:start])
        out.append(m.group(1) + merged + ") " + m.group(3))
        pos = body_start + consumed
        fixed += 1
        moved += len(fields)
    out.append(text[pos:])
    return "".join(out), fixed, moved


UNREP_RE = re.compile(r"<unrepresentable>\s*\.\s*INSTANCE\b")


def fix_unrepresentable(text):
    """VF печатает синтетические Kotlin-классы как <unrepresentable>."""
    text, n1 = UNREP_RE.subn("null /* VF synthetic singleton */", text)
    n2 = text.count("<unrepresentable>")
    if n2:
        text = text.replace("<unrepresentable>", "Unrep")
    return text, n1 + n2


UNREP_STUB = """// Заглушка для синтетических типов, которые Vineflower не смог назвать.
@SuppressWarnings("all")
public final class Unrep {
    public static final Unrep INSTANCE = new Unrep();
    public Object invokeSuspend(Object value) { return value; }
    public Object invoke(Object... args) { return null; }
    public static Object invoke$lambda$3$lambda$1(Object value) { return value; }
}
"""


def strip_at_lines(text):
    """Vineflower оставляет строки из одного '@' — это невалидный Java."""
    if "@" not in text:
        return text, 0
    out, removed = [], 0
    for ln in text.splitlines(keepends=True):
        if ln.strip() == "@":
            removed += 1
            continue
        out.append(ln)
    return "".join(out), removed


# ------------------------------------------------------------------ entry

def postprocess_tree(root, log=None):
    """Правит все .java в root на месте. Возвращает статистику."""
    root = Path(root)
    stats = {"files": 0, "changed": 0, "kw_dot": 0, "kw_decl": 0,
             "records": 0, "fields": 0, "class_literals": 0, "at_lines": 0,
             "unrep": 0, "failed": 0}
    if not root.is_dir():
        return stats

    for path in sorted(root.rglob("*.java")):
        stats["files"] += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            stats["failed"] += 1
            continue

        new, kw_dot, kw_decl = fix_keywords(text)
        new, recs, moved = transform_records(new)
        new, prim = PRIM_CLASS_RE.subn(r"\1.class", new)
        new, at = strip_at_lines(new)
        new, unrep = fix_unrepresentable(new)

        if new != text:
            try:
                path.write_text(new, encoding="utf-8", newline="")
            except OSError:
                stats["failed"] += 1
                continue
            stats["changed"] += 1

        stats["kw_dot"] += kw_dot
        stats["kw_decl"] += kw_decl
        stats["records"] += recs
        stats["fields"] += moved
        stats["class_literals"] += prim
        stats["at_lines"] += at
        stats["unrep"] += unrep

    if stats["unrep"] and not (root / "Unrep.java").exists():
        try:
            (root / "Unrep.java").write_text(UNREP_STUB, encoding="utf-8")
        except OSError:
            pass

    if log:
        log("ok", f"пост-обработка: файлов {stats['files']}, изменено {stats['changed']} "
                 f"(ключевые слова {stats['kw_dot'] + stats['kw_decl']}, "
                 f"records {stats['records']}, литералы .class {stats['class_literals']}, "
                 f"'@' строк {stats['at_lines']}, <unrepresentable> {stats['unrep']})")
    return stats
