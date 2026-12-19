# -*- coding: utf-8 -*-
"""
core.py — движок ModRevers: полный автоматический разбор jar-мода.

Пайплайн:
  1. анализ jar (загрузчик, метаданные, вложенные jar)
  2. детект защиты/обфускатора (StringFog, Allatori, Zelix, Skidfuscator, анти-отладка…)
  3. ремап intermediary -> yarn
  4. декомпиляция Vineflower
  5. пост-обработка (ключевые слова, records, литералы классов, '@'-строки)
  6. деобфускация строк/имён (deobf.py) + декомпиляция результата
  7. второй шанс: перевод оставшихся intermediary-имён прямо в исходниках
  8. проверки + вердикт: полностью / частично / не расшифровано
  9. отчёт REPORT.md, VERDICT.md, verdict.json
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

# деобфускатор рекурсивно обходит структуры классов — небольшой запас
sys.setrecursionlimit(3000)

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def bundle_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", APP_DIR)
    return APP_DIR


def app_home():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return APP_DIR


ENGINE = os.path.join(bundle_dir(), "engine")
TOOLS = os.path.join(ENGINE, "tools")
LIB = os.path.join(ENGINE, "lib")
MAPPINGS = os.path.join(ENGINE, "mappings")
VINEFLOWER = os.path.join(LIB, "vineflower-1.12.0.jar")
TINY_REMAPPER = os.path.join(LIB, "tiny-remapper-0.15.0-fat.jar")
DEFAULT_MC = "1.21.11"

NET_MARKERS = ["http://", "https://", "t.me/", "discord.gg/", "ws://"]
EXEC_MARKERS = ["java/awt/Desktop", "ProcessBuilder", "rundll32", "xdg-open",
                "Runtime;getRuntime", "java/lang/ProcessBuilder"]

# опасные/чувствительные API: что искать в байткоде класса
DANGER_PATTERNS = [
    ("Запуск процессов", (b"Runtime;exec", b"java/lang/ProcessBuilder")),
    ("Сетевые сокеты", (b"java/net/Socket", b"java/net/DatagramSocket")),
    ("HTTP-запросы", (b"java/net/URL", b"java/net/HttpURLConnection", b"java/net/http")),
    ("Рефлексия", (b"java/lang/reflect",)),
    ("Свои ClassLoader", (b"java/lang/ClassLoader",)),
    ("Unsafe / память", (b"sun/misc/Unsafe", b"jdk/internal/misc/Unsafe")),
    ("JNI / native", (b"native ",)),
    ("JVM Attach", (b"com/sun/tools/attach", b"VirtualMachine")),
    ("Java-агенты", (b"java/lang/instrument",)),
    ("Криптография", (b"javax/crypto",)),
    ("Файловая система", (b"java/nio/file/Files",)),
    ("Буфер обмена/ввод", (b"java/awt/Robot", b"java/awt/datatransfer")),
]

URL_RE = re.compile(r"(?:https?|wss?|ftp)://[^\s\"'<>\\]{4,}")
SOCIAL_RE = re.compile(r"(?:t\.me|discord\.gg|discord\.com/invite)/[^\s\"'<>\\]{2,}")

BYTECODE_JAVA = {45: "1.1", 46: "1.2", 47: "1.3", 48: "1.4", 49: "5", 50: "6",
                 51: "7", 52: "8", 53: "9", 54: "10", 55: "11", 56: "12", 57: "13",
                 58: "14", 59: "15", 60: "16", 61: "17", 62: "18", 63: "19",
                 64: "20", 65: "21", 66: "22", 67: "23"}

# сигнатуры известных протекторов/обфускаторов и анти-анализа
PROTECT_SIGNATURES = [
    ("StringFog", "шифрование строк", "critical"),
    ("Stringer", "шифрование строк", "critical"),
    ("allatori", "Allatori Obfuscator", "critical"),
    ("zelix", "Zelix KlassMaster", "critical"),
    ("skidfuscator", "Skidfuscator", "critical"),
    ("paramorphism", "Paramorphism", "critical"),
    ("branchlock", "Branchlock", "critical"),
    ("qprotect", "qProtect", "critical"),
    ("bozar", "Bozar", "critical"),
    ("radon", "Radon", "critical"),
    ("binsecure", "BinSecure", "critical"),
    ("dasho", "DashO", "warn"),
    # сигнатуры из открытого java-deobfuscator/deobfuscator (Apache-2.0),
    # которого не хватало в нашем детекторе
    ("dexguard", "DexGuard", "critical"),
    ("classguard", "ClassGuard", "critical"),
    ("antireleak", "AntiReleak (indy-обфускация)", "critical"),
    ("superblaubeere", "SuperBlaze/Superblaubeere", "warn"),
    ("bisguard", "BisGuard (шифрование классов)", "critical"),
    ("smoke", "Smoke", "info"),
    ("proguard", "ProGuard", "info"),
    ("yguard", "yGuard", "info"),
    ("java.lang.instrument", "Java Instrument API (агент/анти-отладка)", "warn"),
    ("VirtualMachine", "Attach API (анти-отладка)", "warn"),
    ("Agent_OnAttach", "JVM-агент (native)", "warn"),
    ("vmware", "проверка на VMware (анти-VM)", "warn"),
    ("virtualbox", "проверка на VirtualBox (анти-VM)", "warn"),
    ("sandboxie", "проверка на Sandboxie (анти-VM)", "warn"),
]

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# технический шум инструментов, который не нужен пользователю
NOISE_RE = re.compile(r"^(?:\s*INFO:|\s*\[INFO\])")


# ------------------------------------------------------------------ окружение

def _java_candidates():
    here = Path(APP_DIR)
    cands = []
    env_java = os.environ.get("MODREVERS_JAVA")
    if env_java:
        cands.append(Path(env_java))
    jh = os.environ.get("JAVA_HOME")
    if jh:
        cands.append(Path(jh) / "bin" / "java.exe")
    for base in (here, here.parent, here.parent / "reverse", here.parent / "tools"):
        if base.is_dir():
            for d in sorted(base.glob("jdk*")):
                cands.append(d / "bin" / "java.exe")
    cands += [
        Path(r"C:\Program Files\Java\jdk-21\bin\java.exe"),
        Path(r"C:\Program Files\Eclipse Adoptium\jdk-21.0.5.11-hotspot\bin\java.exe"),
    ]
    return cands


def find_java():
    for c in _java_candidates():
        if c.is_file():
            javac = c.with_name("javac.exe")
            return str(c), (str(javac) if javac.is_file() else None)
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = Path(d.strip('"')) / "java.exe"
        if p.is_file():
            javac = p.with_name("javac.exe")
            return str(p), (str(javac) if javac.is_file() else None)
    return None, None


def _run(cmd, log, cwd=None, max_lines=400, timeout=None):
    if log:
        log("tool", "> " + " ".join(cmd))
    if timeout:
        #жёсткий лимит на отдельный тяжёлый шаг, чтобы один мод не блокировал очередь
        try:
            r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace",
                               timeout=timeout, creationflags=CREATE_NO_WINDOW)
            tail = [l.rstrip("\r\n") for l in r.stdout.splitlines()
                    if l.strip() and not NOISE_RE.match(l)][-max_lines:]
            return r.returncode, "\n".join(tail)
        except subprocess.TimeoutExpired:
            return 124, "TIMEOUT шага"
    try:
        proc = subprocess.Popen(
            cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
    except FileNotFoundError:
        return 127, f"не найден исполняемый файл: {cmd[0]}"

    tail, shown = [], 0
    for raw in proc.stdout:
        line = raw.rstrip("\r\n")
        if "\r" in line:
            line = line.split("\r")[-1]
        if not line.strip() or NOISE_RE.match(line):
            continue
        tail.append(line)
        if len(tail) > 300:
            tail.pop(0)
        if log and shown < max_lines:
            log("tool", line[:400])
            shown += 1
        elif log and shown == max_lines:
            log("muted", "... вывод сокращён ...")
            shown += 1
    proc.wait()
    return proc.returncode, "\n".join(tail)


# ------------------------------------------------------------------ эвристики

STR_RE = re.compile(rb"[ -~]{4,}")

# осмысленные нелатинские тексты: китайский, японский, корейский, кириллица
CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")
CYR_RE = re.compile(r"[\u0400-\u04ff]")


def _looks_encrypted(s):
    if not s or len(s) < 4:
        return False
    bad = [c for c in s if ord(c) < 0x20 or 0x7F <= ord(c) < 0xA0]
    # \x01 — маркер форматирования в клиентских строках (как §), не шифр
    if bad and not all(c == "\x01" for c in bad):
        return True
    # мусорные строки-заполнители yGuard не считаем шифртекстом
    filler = s.replace("\\n", "").replace("\n", "")
    if (len(filler) >= 60 and " " not in filler
            and set(filler.lower()) <= set("&$;:+x.")):
        # yGuard/Fruzz: мусорные строки-заполнители в StringBuilder, не шифр
        return False
    if CJK_RE.search(s) or CYR_RE.search(s):
        return False
    non_ascii = sum(1 for c in s if ord(c) > 0x7F)
    if non_ascii / len(s) > 0.3:
        return True
    if len(s) >= 12 and " " not in s:
        letters = [c.lower() for c in s if c.isalpha()]
        if letters:
            vowels = sum(1 for c in letters if c in "aeiouy")
            if vowels / len(letters) < 0.15:
                return True
    if " " not in s and len(s) >= 8:
        ent = _entropy(s)
        if re.match(r"^(?:[0-9a-fA-F]{2}){4,}$", s) and ent >= 3.0:
            return True
        if (re.match(r"^[A-Za-z0-9+/=]{8,}$", s) and len(s) % 4 == 0
                and ent >= 4.2 and any(c.isdigit() for c in s)
                and any(c.isupper() for c in s)):
            return True
    return False


def _entropy(s):
    counts = {}
    for c in s:
        counts[c] = counts.get(c, 0) + 1
    n = len(s)
    return -sum(v / n * math.log2(v / n) for v in counts.values())


_scramble_chars = set("li1o0o_$")
SCRAMBLE_RE = re.compile(r"^(?=.*[lIi1O0])(?=.*[Ii1l])[lIi1O0o_$]{2,}$")


def _is_scrambled(name):
    if not name:
        return False
    simple = name.split("/")[-1].split(".")[-1]
    if any(ord(c) > 0x7F for c in simple):
        return True
    if len(simple) >= 3 and set(simple.lower()) <= _scramble_chars:
        return True
    if len(simple) >= 3 and re.fullmatch(r"[a-zA-Z]{1,3}\d?", simple) and simple.lower() not in (
            "get", "set", "run", "add", "put", "new", "int", "var", "map", "log", "key", "val"):
        return False
    return False


def _extract_mc_version(text):
    if not text:
        return None
    if isinstance(text, list):
        text = " ".join(str(x) for x in text)
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", str(text))
    return m.group(1) if m else None


def available_mcs():
    try:
        return sorted(d for d in os.listdir(MAPPINGS) if os.path.isdir(os.path.join(MAPPINGS, d)))
    except OSError:
        return []


def ensure_mappings(mc, log):
    """Скачать yarn/intermediary для версии MC с Fabric Maven, если их нет локально.
    версия кэшируется в engine/mappings/<версия> — дальше работает офлайн."""
    if not mc or not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", str(mc)):
        return False
    dest = Path(MAPPINGS) / str(mc)
    if (dest / "yarn.tiny").is_file():
        return True
    import urllib.request

    def fetch(url, timeout=30):
        req = urllib.request.Request(url, headers={"User-Agent": "ModRevers/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    try:
        meta = fetch("https://maven.fabricmc.net/net/fabricmc/yarn/maven-metadata.xml"
                     ).decode("utf-8", "replace")
        versions = [v for v in re.findall(r"<version>([^<]+)</version>", meta)
                    if v.startswith(str(mc) + "+build.")]
        if not versions:
            return False
        yarn_ver = versions[-1]
        jar = fetch(f"https://maven.fabricmc.net/net/fabricmc/yarn/{yarn_ver}/"
                    f"yarn-{yarn_ver}-v2.jar")
        with zipfile.ZipFile(io.BytesIO(jar)) as z:
            name = next(n for n in z.namelist() if n.endswith(".tiny"))
            text = z.read(name).decode("utf-8", "replace")
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "yarn.tiny").write_text(text, encoding="utf-8")
        try:
            ij = fetch(f"https://maven.fabricmc.net/net/fabricmc/intermediary/{mc}/"
                       f"intermediary-{mc}-v2.jar")
            with zipfile.ZipFile(io.BytesIO(ij)) as z:
                n2 = next(n for n in z.namelist() if n.endswith(".tiny"))
                (dest / "intermediary.tiny").write_bytes(z.read(n2))
        except Exception:  # noqa: BLE001 — основной ремап использует yarn.tiny
            pass
        if log:
            log("ok", f"маппинги MC {mc} загружены с Fabric Maven ({yarn_ver})")
        return True
    except Exception as e:  # noqa: BLE001 — без сети работаем с тем, что есть
        if log:
            log("warn", f"не удалось скачать маппинги MC {mc}: {str(e)[:120]}")
        return False


def _plausible_mc(value):
    """Fabric-версия начинается с 1.14; '1.0' у библиотек — мусор."""
    try:
        parts = str(value or "").split(".")
        return len(parts) >= 2 and int(parts[0]) == 1 and int(parts[1]) >= 14
    except (ValueError, AttributeError):
        return False


def pick_mc_mappings(mc, log):
    have = available_mcs()
    if not have:
        return None
    if mc and mc in have:
        return mc
    if mc and mc not in have and ensure_mappings(mc, log):
        have = available_mcs()
        if mc in have:
            return mc
    if not mc and DEFAULT_MC in have:
        if log:
            log("info", f"версия MC неизвестна — беру маппинги {DEFAULT_MC}")
        return DEFAULT_MC
    if log:
        log("warn", f"маппингов для MC {mc} нет (есть: {', '.join(have)}) — "
                    "ремап пропущен, чтобы не портить имена чужой версией")
    return None


# ------------------------------------------------------------------ вход

def _find_7z():
    for c in (os.path.join(ENGINE, "reverse", "7z", "7z.exe"),
              os.path.join(APP_DIR, "reverse", "7z", "7z.exe")):
        if os.path.isfile(c):
            return c
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = os.path.join(d.strip('"'), "7z.exe")
        if os.path.isfile(p):
            return p
    return None


def _pick_payload(root, notes, log):
    jars = sorted(Path(root).rglob("*.jar"), key=lambda x: x.stat().st_size, reverse=True)
    if jars:
        if len(jars) > 1:
            notes.append(f"внутри {len(jars)} jar — беру самый крупный, остальные можно добавить в очередь")
            log("info", notes[-1])
        return jars[0], notes
    classes = list(Path(root).rglob("*.class"))
    if classes:
        jar = Path(root) / "unpacked-classes.jar"
        with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
            for c in classes:
                z.write(c, str(c.relative_to(root)))
        notes.append(f"собрано {len(classes)} .class в {jar.name}")
        log("info", notes[-1])
        return jar, notes
    # Но такой случай стоит поддержать: 7z/tar часто содержит не исходники
    # напрямую, а вложенный sources.zip.
    nested_root = Path(root) / "_nested_sources"
    for z in sorted(Path(root).rglob("*.zip"), key=lambda x: x.stat().st_size, reverse=True):
        try:
            found = _source_zip_check(z, nested_root, notes, log)
        except Exception:  # noqa: BLE001
            continue
        if found:
            notes.append(f"внутри архив исходников: {z.name}")
            log("info", notes[-1])
            return found, notes
    raise RuntimeError("во входном архиве не найдено ни jar, ни class-файлов")


def _pack_source_tree(dest, original, work_root, notes, log):
    """Собрать уже готовые исходники в .sourcejar — маркер режима «не декомпилируем»."""
    work_root.mkdir(parents=True, exist_ok=True)
    marker = work_root / (re.sub(r"[^\w.-]+", "_", Path(original).stem) + ".sourcejar")
    count = 0
    with zipfile.ZipFile(marker, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(Path(dest).rglob("*.java")):
            if f.is_file():
                z.write(f, str(f.relative_to(dest)).replace("\\", "/"))
                count += 1
    notes.append(f"архив исходников: {count} .java, class-файлов нет")
    log("info", notes[-1])
    return marker


def _source_zip_check(path, work_root, notes, log):
    """zip/jar, где только .java (без class), — это уже исходники, а не байткод."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except Exception:  # noqa: BLE001
        return None
    if not any(n.endswith(".java") for n in names) or any(n.endswith(".class") for n in names):
        return None
    work_root.mkdir(parents=True, exist_ok=True)
    dest = Path(work_root) / "source_tree"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(path) as z:
        for n in names:
            if not n.endswith(".java"):
                continue
            target = (dest / n).resolve()
            if not str(target).startswith(str(root)):   # защита от zip-slip
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    return _pack_source_tree(dest, path, work_root, notes, log)


def _source_dir_check(dest, path, work_root, notes, log):
    """То же для tar/7z/rar после распаковки."""
    if not any(Path(dest).rglob("*.java")) or any(Path(dest).rglob("*.class")):
        return None
    return _pack_source_tree(dest, path, work_root, notes, log)


def prepare_input(path, work_root, log):
    """Любой вход приводит к jar; архив исходников — к .sourcejar."""
    p = Path(path)
    ext = p.suffix.lower()
    notes = []
    if ext == ".class":
        work_root.mkdir(parents=True, exist_ok=True)
        jar = work_root / (p.stem + "-class.jar")
        with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(p, p.name)
        notes.append(f"одиночный .class упакован в {jar.name}")
        log("info", notes[-1])
        return jar, notes
    if ext in (".zip", ".jar", ".war", ".ear", ".jmod"):
        source = _source_zip_check(p, work_root, notes, log)
        if source:
            return source, notes
    if ext in (".zip", ".war", ".ear", ".jmod"):
        notes.append(f"{ext} обрабатывается как jar-архив")
        log("info", notes[-1])
        with zipfile.ZipFile(p) as zsrc:
            cls_names = [n for n in zsrc.namelist() if n.endswith(".class")]
        if cls_names:
            # исходный zip может быть огромным (ресурсы, исходники); даём
            # декомпилятору чистый jar только с class-файлами
            work_root.mkdir(parents=True, exist_ok=True)
            clean = work_root / (p.stem + "-classes.jar")
            with zipfile.ZipFile(p) as zsrc, zipfile.ZipFile(
                    clean, "w", zipfile.ZIP_DEFLATED) as zout:
                for n in cls_names:
                    zout.writestr(n, zsrc.read(n))
            notes.append(f"в архиве {len(cls_names)} class — извлечены в {clean.name}")
            log("info", notes[-1])
            return clean, notes
        return p, notes
    if ext in (".tar", ".gz", ".tgz", ".bz2", ".xz"):
        work_root.mkdir(parents=True, exist_ok=True)
        dest = work_root / "unpacked"
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        with tarfile.open(p) as tf:
            try:
                tf.extractall(dest, filter="data")
            except TypeError:  # Python < 3.12
                tf.extractall(dest)
        notes.append(f"{ext} распакован")
        log("info", notes[-1])
        source = _source_dir_check(dest, p, work_root, notes, log)
        if source:
            return source, notes
        return _pick_payload(dest, notes, log)
    if ext in (".7z", ".rar"):
        seven = _find_7z()
        if not seven:
            raise RuntimeError(f"для {ext} нужен 7-Zip (engine\\reverse\\7z\\7z.exe)")
        work_root.mkdir(parents=True, exist_ok=True)
        dest = work_root / "unpacked"
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        code, tail = _run([seven, "x", "-y", f"-o{dest}", str(p)], log)
        if code != 0:
            raise RuntimeError(f"7-Zip не смог распаковать {p.name}: {tail[-300:]}")
        notes.append(f"{ext} распакован через 7-Zip")
        log("info", notes[-1])
        source = _source_dir_check(dest, p, work_root, notes, log)
        if source:
            return source, notes
        return _pick_payload(dest, notes, log)
    return p, notes


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_deobf():
    return _load_module("ModRevers_deobf", os.path.join(TOOLS, "deobf.py"))


# ------------------------------------------------------------------ анализ jar

def analyze_jar(jar, log):
    jar = Path(jar)
    info = {
        "jar": str(jar), "name": jar.name, "size": jar.stat().st_size,
        "sha1": hashlib.sha1(jar.read_bytes()).hexdigest(),
        "loader": "unknown", "meta": None, "meta_file": None,
        "mc": None, "mod_id": None, "mod_name": None, "mod_version": None,
        "classes": [], "resources": [], "mixins": [], "embedded": [],
        "intermediary_refs": 0, "intermediary_files": 0,
        "scrambled": [], "enc_strings": 0, "native_libs": [],
        "protections": [], "suspicious": [], "network_classes": [],
        "signature": [], "signed": False, "duplicates": 0,
        "bytecode": None, "java_version": None, "danger_api": {},
        "urls": [], "socials": [], "manifest": {}, "warnings": [], "error": None,
    }
    try:
        zf = zipfile.ZipFile(jar)
    except zipfile.BadZipFile:
        info["error"] = "это не JAR/ZIP-архив"
        return info

    names = zf.namelist()
    info["classes"] = [n for n in names if n.endswith(".class")]
    info["resources"] = [n for n in names if not n.endswith(".class") and not n.endswith("/")]
    info["embedded"] = [n for n in names if n.endswith(".jar") and n]
    info["native_libs"] = [n for n in names
                           if n.lower().endswith((".dll", ".so", ".dylib", ".jnilib"))]

    # подпись, дубликаты классов, манифест
    info["signature"] = [n for n in names
                         if re.match(r"META-INF/[^/]+\.(?:SF|RSA|DSA|EC)$", n, re.I)]
    info["signed"] = bool(info["signature"])
    lower_classes = [n.lower() for n in info["classes"]]
    info["duplicates"] = len(lower_classes) - len(set(lower_classes))
    if "META-INF/MANIFEST.MF" in names:
        try:
            mf = zf.read("META-INF/MANIFEST.MF").decode("utf-8", "replace")
            for key in ("Main-Class", "Premain-Class", "Agent-Class", "Launcher-Agent-Class",
                        "Implementation-Title", "Implementation-Version", "Created-By"):
                m = re.search(r"^%s:\s*(.+)$" % re.escape(key), mf, re.M)
                if m:
                    info["manifest"][key] = m.group(1).strip()
        except Exception:  # noqa: BLE001
            pass

    for key in ("fabric.mod.json", "quilt.mod.json"):
        if key in names:
            try:
                meta = json.loads(zf.read(key).decode("utf-8", "replace"))
                info["meta"], info["meta_file"] = meta, key
                info["loader"] = "fabric" if key == "fabric.mod.json" else "quilt"
                info["mod_id"] = meta.get("id")
                info["mod_name"] = meta.get("name") or meta.get("id")
                info["mod_version"] = meta.get("version")
                info["mc"] = _extract_mc_version((meta.get("depends") or {}).get("minecraft"))
            except Exception as e:  # noqa: BLE001
                info["warnings"].append(f"не удалось прочитать {key}: {e}")
            break

    for key in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
        if key in names:
            info["loader"] = "neoforge" if "neoforge" in key else "forge"
            try:
                txt = zf.read(key).decode("utf-8", "replace")
                for field, dest in (("modId", "mod_id"), ("displayName", "mod_name"),
                                    ("version", "mod_version")):
                    m = re.search(r'^\s*%s\s*=\s*"([^"]+)"' % field, txt, re.M)
                    if m:
                        info[dest] = m.group(1)
                info["mc"] = info["mc"] or _extract_mc_version(txt)
            except Exception:  # noqa: BLE001
                pass
            info["warnings"].append(
                f"это {info['loader'].upper()}-мод: имена Minecraft официальные (SRG), "
                f"Yarn-ремап не применяется")
            break

    if "META-INF/MANIFEST.MF" in names and not info["mc"]:
        try:
            mf = zf.read("META-INF/MANIFEST.MF").decode("utf-8", "replace")
            info["mc"] = _extract_mc_version(mf)
        except Exception:  # noqa: BLE001
            pass

    for n in info["resources"]:
        base = n.split("/")[-1]
        if base.endswith(".mixins.json") or (base.endswith(".json") and "mixin" in base.lower()):
            info["mixins"].append(n)

    ref_pat = re.compile(rb"\b(?:class|method|field)_\d+\b")
    scrambled = set()
    enc = 0
    marked, prot_hits, prot_where = {}, {}, {}
    total = 0
    sigs = [(s.lower(), name, kind) for s, name, kind in PROTECT_SIGNATURES]
    danger_hits, urls, socials = {}, set(), set()
    max_major = 0

    for n in info["classes"]:
        simple = Path(n).stem
        if _is_scrambled(simple):
            scrambled.add(simple)
        try:
            data = zf.read(n)
        except Exception:  # noqa: BLE001
            continue
        total += len(data)

        # версия байткода (major в заголовке class-файла)
        if len(data) >= 8 and data[:4] == b"\xca\xfe\xba\xbe":
            major = int.from_bytes(data[6:8], "big")
            if major > max_major:
                max_major = major

        hits = ref_pat.findall(data)
        if hits:
            info["intermediary_files"] += 1
            info["intermediary_refs"] += len(hits)

        # опасные API
        for label, pats in DANGER_PATTERNS:
            for pat in pats:
                if pat in data:
                    danger_hits[label] = danger_hits.get(label, 0) + 1
                    break

        strings = []
        for m in STR_RE.finditer(data):
            s = m.group().decode("ascii", "replace")
            if _looks_encrypted(s):
                enc += 1
            low = s.lower()
            for sig, name, kind in sigs:
                if sig in low:
                    prot_hits[name] = prot_hits.get(name, 0) + 1
                    prot_where.setdefault(name, (kind, simple))
            for u in URL_RE.findall(s):
                urls.add(u[:200])
            for u in SOCIAL_RE.findall(s):
                socials.add(u[:200])
            if any(k in s for k in NET_MARKERS) or any(k in s for k in EXEC_MARKERS):
                strings.append(s)
        if strings:
            marked[n] = strings
        if total > 300 * 1024 * 1024:
            info["warnings"].append("jar очень большой — скан классов остановлен на 300 МБ")
            break

    for name, cnt in prot_hits.items():
        kind, where = prot_where[name]
        info["protections"].append({"name": name, "kind": kind, "hits": cnt, "where": where})

    info["scrambled"] = sorted(scrambled)
    info["enc_strings"] = enc
    info["danger_api"] = dict(sorted(danger_hits.items(), key=lambda kv: -kv[1]))
    info["urls"] = sorted(urls)[:80]
    info["socials"] = sorted(socials)[:40]
    info["bytecode"] = max_major or None
    info["java_version"] = BYTECODE_JAVA.get(max_major)
    for n, strings in marked.items():
        has_net = any(any(k in s for k in NET_MARKERS) for s in strings)
        has_exec = any(any(k in s for k in EXEC_MARKERS) for s in strings)
        if has_net and has_exec:
            info["suspicious"].append({"class": n, "strings": strings[:8]})
        elif has_net:
            info["network_classes"].append({"class": n, "strings": strings[:5]})

    if log:
        log("info", f"загрузчик: {info['loader']}, id: {info['mod_id'] or '—'}, "
                    f"MC: {info['mc'] or 'не определена'}")
        log("info", f"классов: {len(info['classes'])}, ресурсов: {len(info['resources'])}, "
                    f"вложенных jar: {len(info['embedded'])}")
        log("info", f"intermediary-ссылок: {info['intermediary_refs']}, "
                    f"скрембл-имён: {len(info['scrambled'])}, "
                    f"строк похожих на шифр: {info['enc_strings']}")
        log("info", f"байткод: Java {info['java_version'] or '—'}, подпись: "
                    f"{'есть' if info['signed'] else 'нет'}, дубликатов классов: {info['duplicates']}")
        if info["danger_api"]:
            log("warn", "чувствительные API: " + ", ".join(
                f"{k} ({v})" for k, v in list(info["danger_api"].items())[:6]))
        if info["urls"]:
            log("info", f"найдено URL/адресов: {len(info['urls'])}")
        if info["protections"]:
            log("warn", "детект защиты: " + ", ".join(
                f"{p['name']} ({p['hits']})" for p in info["protections"][:6]))
        if info["native_libs"]:
            log("warn", f"native-библиотеки: {len(info['native_libs'])}")
        if info["suspicious"]:
            log("warn", f"подозрительные классы (сеть + запуск процессов): {len(info['suspicious'])}")
    return info


def public_info(info):
    """Краткая версия результатов анализа для интерфейса."""
    meta = info.get("meta") or {}
    return {
        "jar": info["jar"], "name": info["name"], "size": info["size"],
        "sha1": info["sha1"], "loader": info["loader"], "mc": info["mc"],
        "mod_id": info["mod_id"], "mod_name": info["mod_name"],
        "mod_version": info["mod_version"], "meta_file": info["meta_file"],
        "class_count": len(info["classes"]), "resource_count": len(info["resources"]),
        "mixins": info["mixins"][:20], "embedded": info["embedded"][:20],
        "native_libs": info["native_libs"][:20],
        "intermediary_refs": info["intermediary_refs"],
        "intermediary_files": info["intermediary_files"],
        "scrambled": info["scrambled"][:40], "scrambled_count": len(info["scrambled"]),
        "enc_strings": info["enc_strings"], "protections": info["protections"],
        "suspicious": info["suspicious"][:20], "network_classes": info["network_classes"][:20],
        "signed": info["signed"], "signature": info["signature"][:10],
        "duplicates": info["duplicates"], "bytecode": info["bytecode"],
        "java_version": info["java_version"],
        "danger_api": info["danger_api"], "urls": info["urls"][:40],
        "socials": info.get("socials") or [], "manifest": info["manifest"],
        "entrypoints": meta.get("entrypoints") or {},
        "authors": meta.get("authors") or [],
        "description": meta.get("description"),
        "license": meta.get("license"),
        "depends": meta.get("depends") or {},
        "warnings": info["warnings"], "error": info["error"],
    }


# ------------------------------------------------------------------ пост-обработка источников

def _translate_sources(src_dir, mc, log):
    """Второй шанс: перевод оставшихся intermediary-имён прямо в .java."""
    try:
        common = _load_module("ModRevers_common", os.path.join(ENGINE, "scripts", "common.py"))
        yarn_path = os.path.join(MAPPINGS, mc, "yarn.tiny")
        if not os.path.isfile(yarn_path):
            return 0
        maps = common.TinyMappings(yarn_path)
        ns = maps.namespaces
        if "intermediary" not in ns or "named" not in ns:
            return 0
        cls_map, meth_map, fld_map = {}, {}, {}
        for c in maps.classes.values():
            inter, named = c.get("intermediary"), c.get("named")
            if not inter or not named:
                continue
            cls_map[inter.split("/")[-1]] = named.split("/")[-1]
            # внутренние классы после ремапа: внешний уже получил yarn-имя,
            # а хвост $class_NNN остался — переводим и его
            if "$" in inter and "$" in named:
                cls_map[inter.rsplit("$", 1)[-1]] = named.rsplit("$", 1)[-1]
        for m in maps.members:
            inter, named = m["m"].get("intermediary"), m["m"].get("named")
            if not inter or not named:
                continue
            target = meth_map if m["kind"] == "m" else fld_map
            target.setdefault(inter, set()).add(named)
        meth_map = {k: next(iter(v)) for k, v in meth_map.items() if len(v) == 1}
        fld_map = {k: next(iter(v)) for k, v in fld_map.items() if len(v) == 1}

        cls_re = re.compile(r"\bclass_(\d+)\b")
        mem_re = re.compile(r"\b(method|field)_(\d+)\b")
        changed = replaced = 0
        for path in src_dir.rglob("*.java"):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "class_" not in text and "method_" not in text and "field_" not in text:
                continue
            new, n1 = cls_re.subn(
                lambda m: cls_map.get("class_" + m.group(1), m.group(0)), text)
            new, n2 = mem_re.subn(
                lambda m: (meth_map if m.group(1) == "method" else fld_map).get(
                    m.group(0), m.group(0)), new)
            if n1 + n2:
                path.write_text(new, encoding="utf-8", newline="")
                changed += 1
                replaced += n1 + n2
        if replaced and log:
            log("ok", f"переведено оставшихся имён в исходниках: {replaced} (файлов {changed})")
        return replaced
    except Exception as e:  # noqa: BLE001
        if log:
            log("warn", f"перевод остатков не удался: {e}")
        return 0


LITERAL_RE = re.compile(r'"((?:[^"\\\r\n]|\\.){2,})"')


def mappable_ids(mc):
    """ID, у которых в доступных yarn-маппингах есть настоящее имя.
    Остальные не являются ошибкой: сообщество их ещё не назвало."""
    ids, base = set(), Path(MAPPINGS)
    # только маппинг выбранной версии: имя из другой версии MC может быть не тем же
    dirs = [base / str(mc)] if mc and (base / str(mc)).is_dir() else []
    for d in dirs:
        f = d / "yarn.tiny"
        if not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            p = line.split("\t")
            if len(p) < 3 or p[0] not in ("c", "m", "f"):
                continue
            inter, named = (p[1], p[2]) if p[0] == "c" else (p[-2], p[-1])
            if inter and named and inter != named:
                ids.add(inter.rsplit("/", 1)[-1].rsplit("$", 1)[-1])
    return ids


def scan_sources(src_dir, mappable=None):
    """Метрики читаемости исходников."""
    files = list(Path(src_dir).rglob("*.java"))
    metrics = {"files": len(files), "intermediary": 0, "scrambled_classes": 0,
               "literals": 0, "enc_literals": 0, "bytes": 0, "unrepresentable": 0}
    inter_re = re.compile(r"\b(?:class|method|field)_\d+\b")
    for path in files:
        if _is_scrambled(path.stem):
            metrics["scrambled_classes"] += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        metrics["bytes"] += len(text)
        for m in inter_re.finditer(text):
            if mappable is None or m.group() in mappable:
                metrics["intermediary"] += 1
        metrics["unrepresentable"] += text.count("<unrepresentable>")
        for m in LITERAL_RE.finditer(text):
            metrics["literals"] += 1
            lit = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
            if _looks_encrypted(lit):
                metrics["enc_literals"] += 1
    return metrics


def build_verdict(info, metrics, deobf_stats, jar_classes):
    checks = []

    # пустой артефакт (только метаданные dev.jar) — нечего декомпилировать,
    # это не провал: 0 из 0 ожидаемых классов получено полностью
    coverage = (100.0 if not jar_classes else
                min(100.0, metrics["files"] / jar_classes * 100))
    cov_ok = coverage >= 85
    checks.append({
        "name": "Декомпиляция классов",
        "value": f"{metrics['files']} .java / {jar_classes} классов ({coverage:.0f}%)",
        "status": "ok" if cov_ok else ("warn" if coverage >= 65 else "fail"),
        "weight": 0.35,
        "score": min(1.0, coverage / 85),
    })

    inter = metrics["intermediary"]
    checks.append({
        "name": "Остались intermediary-имена",
        "value": f"{inter} вхождений",
        "status": "ok" if inter == 0 else ("warn" if inter < 200 else "fail"),
        "weight": 0.25,
        "score": 1.0 if inter == 0 else (0.85 if inter < 200 else 0.15),
    })

    scr = metrics["scrambled_classes"]
    checks.append({
        "name": "Скремблированные имена классов",
        "value": f"{scr} классов",
        "status": "ok" if scr == 0 else ("warn" if scr < 30 else "fail"),
        "weight": 0.2,
        "score": 1.0 if scr == 0 else max(0.0, 1 - scr / 60),
    })

    literals = metrics["literals"] or 1
    decoded = deobf_stats.get("decoded", 0)
    encrypted = deobf_stats.get("encrypted", 0)
    # главный показатель — что реально осталось в исходниках
    enc_ratio = metrics["enc_literals"] / literals
    enc_value = f"в исходниках {metrics['enc_literals']} из {metrics['literals']} ({enc_ratio*100:.1f}%)"
    if encrypted:
        enc_value += f"; деобфускатор: {decoded}/{encrypted}"
        status = "ok" if enc_ratio < 0.02 else ("warn" if enc_ratio < 0.15 else "fail")
        checks.append({
            "name": "Зашифрованные строки",
            "value": enc_value,
            "status": status,
            "weight": 0.15,
            # все проверки OK обязаны давать ровно 100: раньше непрерывное
            # вычитание давало 97 при 1.1% и вердикт «НЕ ПОЛНОСТЬЮ»
            "score": 1.0 if status == "ok" else (0.8 if status == "warn" else 0.2),
        })

    if metrics["unrepresentable"]:
        checks.append({
            "name": "<unrepresentable> в коде",
            "value": f"{metrics['unrepresentable']} — требуют ручной правки",
            "status": "warn", "weight": 0.05, "score": 0.5,
        })
    else:
        checks.append({
            "name": "<unrepresentable> в коде",
            "value": "нет",
            "status": "ok", "weight": 0.05, "score": 1.0,
        })

    # ---- отдельный блок «безопасность/архив» (не влияет на читаемость)
    security = []
    security.append({
        "name": "Подпись jar",
        "value": ("подписан: " + ", ".join(info["signature"][:3])) if info["signed"]
                  else "не подписан",
        "status": "ok" if info["signed"] else "warn",
    })
    danger = info.get("danger_api") or {}
    risky = [k for k in danger if k in ("Запуск процессов", "JVM Attach", "Java-агенты",
                                        "Unsafe / память", "JNI / native")]
    security.append({
        "name": "Чувствительные API",
        "value": ", ".join(f"{k} ({v})" for k, v in list(danger.items())[:6]) or "не найдены",
        "status": "warn" if risky else "ok",
    })
    security.append({
        "name": "Целостность архива",
        "value": f"дубликатов классов: {info['duplicates']}; вложенных jar: {len(info['embedded'])}",
        "status": "ok" if not info["duplicates"] else "warn",
    })
    security.append({
        "name": "Версия байткода",
        "value": f"Java {info['java_version']}" if info.get("java_version") else "не определена",
        "status": "warn" if info.get("java_version") == "22" else "ok",
    })
    security.append({
        "name": "Сетевые адреса",
        "value": f"{len(info.get('urls') or [])} URL, {len(info.get('socials') or [])} соцсети",
        "status": "ok",
    })
    security.append({
        "name": "Native-библиотеки",
        "value": f"{len(info['native_libs'])} шт." if info["native_libs"] else "нет",
        "status": "warn" if info["native_libs"] else "ok",
    })

    total_w = sum(c["weight"] for c in checks)
    score = round(sum(c["weight"] * c["score"] for c in checks) / total_w * 100)
    # «Полностью расшифровано» — только при 100 и без единого предупреждения
    # в проверках читаемости. Раньше хватало 88 баллов, из-за чего 91/97
    # красиво назывались полной расшифровкой — это нечестно.
    clean = all(c["status"] == "ok" for c in checks)
    if score >= 100 and clean:
        verdict, ru = "FULL", "ИСХОДНИКИ ПОЛНОСТЬЮ РАСШИФРОВАНЫ"
    elif score >= 50:
        verdict, ru = "PARTIAL", "НЕ ПОЛНОСТЬЮ РАСШИФРОВАНО"
    else:
        verdict, ru = "NONE", "НЕ РАСШИФРОВАНО"
    return {"verdict": verdict, "verdict_ru": ru, "score": score, "checks": checks,
            "security": security, "metrics": metrics, "deobf": deobf_stats}


def write_verdict(out_dir, verdict, info):
    lines = [f"# Проверка результата — {info['mod_name'] or info['name']}\n",
             f"## {verdict['verdict_ru']}  ·  {verdict['score']}/100\n"]
    lines.append("| Проверка | Результат | Статус |")
    lines.append("|---|---|---|")
    mark = {"ok": "OK", "warn": "ВНИМАНИЕ", "fail": "ПРОБЛЕМА"}
    for c in verdict["checks"]:
        lines.append(f"| {c['name']} | {c['value']} | {mark[c['status']]} |")
    lines.append("")
    if verdict.get("security"):
        lines.append("## Безопасность и архив\n")
        lines.append("| Проверка | Результат | Статус |")
        lines.append("|---|---|---|")
        for c in verdict["security"]:
            lines.append(f"| {c['name']} | {c['value']} | {mark[c['status']]} |")
        lines.append("")
    if verdict["verdict"] == "FULL":
        lines.append("Все основные проверки пройдены: имена читаемые, шифрованных "
                     "строк практически нет. Можно работать с исходниками.")
    elif verdict["verdict"] == "PARTIAL":
        lines.append("Часть кода читается, но остались проблемы (см. таблицу). "
                     "Смотрите `report\\DEOBF_REPORT.md` и раздел «Что осталось».")
    else:
        lines.append("Код остался нечитаемым. Скорее всего, это кастомный протектор "
                     "или нативный код — см. раздел «Защита» в REPORT.md.")
    lines.append("\nМашиночитаемый результат: `verdict.json`.")
    p = Path(out_dir) / "VERDICT.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (Path(out_dir) / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(p)


# ------------------------------------------------------------------ отчёт

def _fmt_size(n):
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024 or unit == "ГБ":
            return f"{n:.0f} {unit}" if unit == "Б" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} ГБ"


def write_report(out_dir, info, steps, extra, warnings, started, verdict):
    L = []
    L.append(f"# Отчёт ModRevers — {info['name']}\n")
    L.append(f"**Дата:** {started:%d.%m.%Y %H:%M}  ")
    L.append(f"**Файл:** `{info['jar']}`  ")
    L.append(f"**Размер:** {_fmt_size(info['size'])}  ")
    L.append(f"**SHA-1:** `{info['sha1']}`  ")
    L.append(f"**Время работы:** {extra.get('elapsed', 0):.0f} сек\n")

    L.append(f"## Итог: {verdict['verdict_ru']} · {verdict['score']}/100\n")
    L.append("| Проверка | Результат | Статус |")
    L.append("|---|---|---|")
    mark = {"ok": "OK", "warn": "ВНИМАНИЕ", "fail": "ПРОБЛЕМА"}
    for c in verdict["checks"]:
        L.append(f"| {c['name']} | {c['value']} | {mark[c['status']]} |")
    L.append("")

    L.append("## Что это за мод\n")
    L.append(f"- Загрузчик: **{info['loader']}**")
    L.append(f"- ID: `{info['mod_id'] or '—'}`")
    L.append(f"- Название: **{info['mod_name'] or '—'}**")
    L.append(f"- Версия мода: `{info['mod_version'] or '—'}`")
    L.append(f"- Целевая версия Minecraft: `{info['mc'] or '—'}`")
    if info.get("meta") and info["meta"].get("entrypoints"):
        flat = []
        for kind, items in info["meta"]["entrypoints"].items():
            for it in items:
                val = it.get("value") if isinstance(it, dict) else it
                flat.append(f"{kind}: `{val}`")
        if flat:
            L.append("- Точки входа: " + "; ".join(flat[:8]))
    if info["mixins"]:
        L.append("- Конфиги миксинов: " + ", ".join(f"`{m}`" for m in info["mixins"][:10]))
    if info["embedded"]:
        L.append("- Вложенные jar: " + ", ".join(f"`{e}`" for e in info["embedded"][:10]))
    L.append("")

    L.append("## Защита и обфускация\n")
    if info["protections"]:
        L.append("Найденные признаки защиты:\n")
        for p in info["protections"]:
            L.append(f"- **{p['name']}** ({p['kind']}) — {p['hits']} совпадений, "
                     f"например в `{p['where']}`")
        L.append("\nModRevers работает статически: мод не запускается целиком. "
                 "Строковые декрипторы вызываются только изолированно, для расшифровки "
                 "констант. Анти-отладка и анти-VM на такой разбор не влияют.")
    else:
        L.append("- Явных сигнатур протекторов не найдено.")
    if info["native_libs"]:
        L.append(f"\n- **Native-библиотеки:** {len(info['native_libs'])} — "
                 "машинный код декомпилятору недоступен.")
        for n in info["native_libs"][:6]:
            L.append(f"  - `{n}`")
    L.append(f"\n- Intermediary-ссылок: **{info['intermediary_refs']}** "
             f"в {info['intermediary_files']} классах")
    L.append(f"- Скремблированных имён классов: **{len(info['scrambled'])}**")
    if info["scrambled"]:
        L.append("  - примеры: " + ", ".join(f"`{s}`" for s in info["scrambled"][:12]))
    L.append(f"- Строк, похожих на шифртекст: **{info['enc_strings']}**")
    L.append(f"- Подпись jar: **{'есть' if info['signed'] else 'нет'}**")
    if info.get("bytecode"):
        L.append(f"- Байткод: **major {info['bytecode']} (Java {info['java_version']})**")
    if info.get("danger_api"):
        L.append("- Чувствительные API: " + ", ".join(
            f"{k} ({v} классов)" for k, v in list(info["danger_api"].items())[:10]))
    if info.get("urls"):
        L.append("\n**Найденные адреса:**\n")
        for u in info["urls"][:20]:
            L.append(f"- `{u}`")
    L.append("")

    L.append("## Безопасность\n")
    if info["suspicious"]:
        L.append("Классы одновременно с сетевыми вызовами и запуском процессов:\n")
        for s in info["suspicious"][:20]:
            L.append(f"- `{s['class']}` — " + ", ".join(f"`{h}`" for h in s["strings"][:4]))
    else:
        L.append("- Связка «сеть + запуск процессов» не найдена.")
    if info["network_classes"]:
        L.append(f"\nКлассы с сетевыми маркерами: {len(info['network_classes'])}")
        for s in info["network_classes"][:10]:
            L.append(f"- `{s['class']}` — " + ", ".join(f"`{h}`" for h in s["strings"][:3]))
    L.append("\n> Проверка эвристическая: ищутся строковые маркеры, а не логика.")
    L.append("")

    L.append("## Выполненные шаги\n")
    for i, (title, status, note) in enumerate(steps, 1):
        L.append(f"{i}. **{title}** — {status}" + (f"  \n   {note}" if note else ""))
    L.append("")

    L.append("## Файлы результата\n")
    for key, val in extra.get("results", {}).items():
        L.append(f"- {key}: `{val}`")
    L.append("")

    if warnings:
        L.append("## Предупреждения\n")
        for w in warnings:
            L.append(f"- {w}")
        L.append("")

    L.append("## Что дальше\n")
    L.append("- Откройте `java\\` — это основные исходники.")
    L.append("- Если есть `java_deobf\\` — там вариант с расшифрованными строками.")
    L.append("- Начните с главного класса из `entrypoints` в fabric.mod.json.")
    L.append("- Миксины — первые кандидаты на причины крашей.")
    L.append("")

    path = Path(out_dir) / "REPORT.md"
    path.write_text("\n".join(L), encoding="utf-8", newline="\n")
    return str(path)


# ------------------------------------------------------------------ пайплайн

class _LogWriter(io.TextIOBase):
    """Буферизует вывод инструмента, чтобы отдать его в лог ПОСЛЕ перехвата.

    Важно: нельзя писать в лог прямо во время redirect_stdout — лог в CLI
    печатает в stdout, который перехвачен, и получается бесконечная рекурсия.
    """

    def __init__(self, limit=600):
        self._buf = ""
        self.lines = []
        self.limit = limit

    def write(self, s):
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            line = line.strip()
            if line and not NOISE_RE.match(line) and len(self.lines) < self.limit:
                self.lines.append(line[:400])
        return len(s)

    def flush(self):
        line = self._buf.strip()
        if line and not NOISE_RE.match(line) and len(self.lines) < self.limit:
            self.lines.append(line[:400])
        self._buf = ""


@contextlib.contextmanager
def _capture_stdout(log):
    writer = _LogWriter()
    with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
        yield
    writer.flush()
    for line in writer.lines:
        log("tool", line)


def _parse_deobf_report(path):
    stats = {"encrypted": 0, "decoded": 0, "scrambled": 0, "decoys": 0}
    try:
        txt = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return stats
    m = re.search(r"похожи на шифртекст:\s*(\d+),\s*расшифровано:\s*(\d+)", txt)
    if m:
        stats["encrypted"], stats["decoded"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"Скрамбл-имён \(классы\):\s*(\d+)", txt)
    if m:
        stats["scrambled"] = int(m.group(1))
    m = re.search(r"Decoy-двойников:\s*(\d+)", txt)
    if m:
        stats["decoys"] = int(m.group(1))
    return stats


def _safe_name(name):
    name = re.sub(r"[^\w\-. ]+", "_", name or "mod", flags=re.UNICODE).strip(" ._")
    return name or "mod"


def _unique_dir(root, base):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / base
    n = 2
    while target.exists() and any(target.iterdir()):
        target = root / f"{base}_{n}"
        n += 1
    return target


def run_pipeline(jar_path, out_parent, options, log, progress):
    """
    options:
      remap, decompile, deobf, postprocess, runtime_decoder, mc, open_after
    Возвращает dict с путями и вердиктом.
    """
    started = datetime.now()
    t0 = time.time()
    jar_path = Path(jar_path)
    steps, warnings, extra = [], [], {}
    results = {}

    if not jar_path.is_file():
        raise FileNotFoundError(f"файл не найден: {jar_path}")

    original_input = jar_path
    jar_path, input_notes = prepare_input(
        jar_path, Path(out_parent) / "_tmp_input", log or (lambda *a: None))
    source_mode = str(jar_path).lower().endswith(".sourcejar")

    progress(3, "Анализ")
    log("stage", "Шаг 1/7 · анализ jar")
    info = analyze_jar(jar_path, log)
    if info["error"]:
        raise RuntimeError(info["error"])
    warnings += info["warnings"]
    steps.append(("Анализ", "готово",
                  f"{len(info['classes'])} классов, загрузчик {info['loader']}"))
    if input_notes:
        steps.append(("Вход", "нормализован", "; ".join(input_notes)))
        extra["input"] = str(original_input)
        extra["input_normalized"] = str(jar_path)

    proc_jar = jar_path
    if info["meta"] is None and info["embedded"] and info["loader"] == "unknown":
        biggest = max(info["embedded"], key=lambda n: len(n))
        tmp = Path(out_parent) / "_tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        inner = tmp / Path(biggest).name
        with zipfile.ZipFile(jar_path) as zf, open(inner, "wb") as fh:
            fh.write(zf.read(biggest))
        log("warn", f"метаданных нет, но внутри найден jar: {biggest} — разбираю его")
        steps.append(("Вложенный jar", "извлечён", str(inner)))
        proc_jar = inner
        inner_info = analyze_jar(inner, log)
        if inner_info["meta"] is not None:
            info.update({k: inner_info[k] for k in (
                "meta", "loader", "mod_id", "mod_name", "mod_version", "mc",
                "mixins", "suspicious", "network_classes", "enc_strings",
                "scrambled", "protections", "native_libs",
                "intermediary_refs", "intermediary_files")})

    display_name = _safe_name(info["mod_name"] or info["mod_id"] or
                              re.sub(r"\.jar$", "", info["name"], flags=re.I))
    out = _unique_dir(out_parent, f"src_{display_name}")
    (out / "report").mkdir(parents=True, exist_ok=True)
    (out / "analysis").mkdir(parents=True, exist_ok=True)
    (out / "jars").mkdir(parents=True, exist_ok=True)
    (out / "report" / "inspect.json").write_text(
        json.dumps({k: v for k, v in info.items() if k != "meta"},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    java, javac = find_java()
    if not java:
        raise RuntimeError("не найден java.exe. Положите JDK рядом с приложением "
                           "или установите Java 21")

    # ---------------- ремап
    progress(12, "Ремап")
    remapped = None
    mode = (options.get("mode") or "auto").lower()
    mc_raw = info["mc"]
    plausible_mc = _plausible_mc(mc_raw)
    if (not plausible_mc and info["intermediary_refs"] >= 20
            and DEFAULT_MC in available_mcs()):
        # версия в метаданных отсутствует/мусорная (например '1.0' у библиотек),
        # но intermediary-ссылки есть — ремап по последним маппингам с предупреждением
        warnings.append(f"версия MC не определена ({mc_raw or 'нет'}) — "
                        f"ремап по маппингам {DEFAULT_MC}")
        if log:
            log("warn", warnings[-1])
        mc_raw = DEFAULT_MC
    # версия в имени файла часто точнее, чем в fabric.mod.json (например,
    # BadOptimizations-...-1.21.11.jar имеет в метаданных 1.21.10)
    name_versions = []
    for m in re.finditer(r"(?<!\d)1\.\d+(?:\.\d+)?", Path(original_input).name):
        v = m.group(0)
        parts = v.split(".")
        # 1.38 — это версия мода, не Minecraft: принимаем только 1.14..1.25
        if len(parts) >= 2 and parts[0] == "1" and 14 <= int(parts[1]) <= 25:
            name_versions.append(v)
    for m in re.finditer(r"(?<!\d)(2[0-5])\.(\d{1,2})(?:\.\d+)?", Path(original_input).name):
        name_versions.append("1." + m.group(1) + "." + m.group(2))  # 21.11.153 -> 1.21.11
    if name_versions:
        best = max(name_versions, key=lambda v: tuple(int(x) for x in v.split(".")))
        if best != mc_raw and (best in available_mcs() or ensure_mappings(best, log)):
            warnings.append(f"версия MC уточнена по имени файла: {best} "
                            f"(в метаданных {mc_raw or 'нет'})")
            if log:
                log("info", warnings[-1])
            mc_raw = best
    mc = pick_mc_mappings(mc_raw, log)
    need_remap = (info["loader"] in ("fabric", "quilt") and info["intermediary_refs"] >= 20)
    if not need_remap and info["intermediary_refs"] > 200:
        need_remap = True
        warnings.append("метаданных Fabric нет, но intermediary-ссылок много — пробую ремап")
    if mode == "mod":
        need_remap = True
        log("info", "режим «Minecraft-мод»: ремап форсируется")
    elif mode == "java":
        need_remap = False
        log("info", "режим «Обычный Java»: ремап Minecraft не нужен")

    if source_mode:
        need_remap = False                       # исходники уже читаемые, ремап не нужен
    if options.get("remap", True) and need_remap and mc:
        log("stage", f"Шаг 2/7 · ремап intermediary → yarn ({mc})")
        yarm = os.path.join(MAPPINGS, mc, "yarn.tiny")
        dst = out / "jars" / f"{display_name}-yarn.jar"
        code, tail = _run([java, "-Xmx2G", "-jar", TINY_REMAPPER,
                           str(proc_jar), str(dst), yarm, "intermediary", "named"], log)
        if code == 0 and dst.exists():
            remapped = dst
            steps.append(("Ремап", "OK", f"yarn {mc} → {dst.name}"))
            log("ok", "ремап завершён")
        else:
            steps.append(("Ремап", "ОШИБКА", tail[-400:]))
            warnings.append("ремап не удался — остатки имён переведу в исходниках")
            log("err", "ремап не удался, продолжаю")
    else:
        reason = "не требуется" if not need_remap else "нет маппингов"
        steps.append(("Ремап", f"пропущен ({reason})", ""))
        log("info", f"ремап не нужен: {reason}")

    # ---------------- декомпиляция
    src_dir = out / "java"
    src_jar = remapped or proc_jar
    count = 0
    if options.get("decompile", True):
        if source_mode:
            log("stage", "Шаг 3/7 · исходники из архива")
            progress(30, "Исходники")
            src_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(jar_path) as zs:
                for n in zs.namelist():
                    if not n.endswith(".java"):
                        continue
                    target = (src_dir / n).resolve()
                    if not str(target).startswith(str(src_dir.resolve())):
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zs.open(n) as srcf, open(target, "wb") as outf:
                        shutil.copyfileobj(srcf, outf)
            count = sum(1 for _ in src_dir.rglob("*.java"))
            steps.append(("Исходники из архива", "OK", f"{count} .java"))
            log("ok", f"в архиве исходников: {count} .java")
        else:
            log("stage", "Шаг 3/7 · декомпиляция Vineflower")
            progress(30, "Декомпиляция")
            dec_timeout = int(os.environ.get("MR_DECOMP_TIMEOUT", "600"))
            code, tail = _run([java, "-Xmx4G", "-jar", VINEFLOWER, str(src_jar), str(src_dir)],
                              log, timeout=dec_timeout)
            count = sum(1 for _ in src_dir.rglob("*.java")) if src_dir.is_dir() else 0
            if not count:
                cfr = os.path.join(ENGINE, "lib", "cfr", "cfr.jar")
                if os.path.isfile(cfr):
                    log("info", "Vineflower не дал .java — пробую CFR")
                    _run([java, "-jar", cfr, str(src_jar), "--outputdir", str(src_dir)],
                         log, timeout=dec_timeout)
                    count = sum(1 for _ in src_dir.rglob("*.java")) if src_dir.is_dir() else 0
                    if count:
                        log("ok", f"CFR декомпилировал: {count} .java")
            if count:
                steps.append(("Декомпиляция", "OK", f"{count} .java"))
                log("ok", f"декомпилировано файлов: {count}")
            else:
                steps.append(("Декомпиляция", "ОШИБКА", tail[-500:]))
                warnings.append("Vineflower не выдал .java — см. лог")
                log("err", "декомпиляция не дала результата")
    else:
        steps.append(("Декомпиляция", "пропущена", ""))

    # ---------------- пост-обработка + перевод остатков
    if options.get("postprocess", True) and src_dir.is_dir() and not source_mode:
        progress(52, "Очистка")
        log("stage", "Шаг 4/7 · пост-обработка исходников")
        from postprocess import postprocess_tree
        st = postprocess_tree(src_dir, log)
        steps.append(("Пост-обработка", "OK",
                      f"файлов {st['files']}, изменено {st['changed']}, "
                      f"records {st['records']}, ключевых слов {st['kw_dot'] + st['kw_decl']}, "
                      f"'@' строк {st['at_lines']}"))
        if mc:
            moved = _translate_sources(src_dir, mc, log)
            if moved:
                steps.append(("Перевод остатков", "OK", f"{moved} имён в исходниках"))

    # ---------------- деобфускация
    deobf_stats = {"encrypted": 0, "decoded": 0, "scrambled": 0, "decoys": 0}
    deobf_needed = (not source_mode and (
        info["enc_strings"] >= 3 or len(info["scrambled"]) >= 1
        or any(p["kind"] == "critical" for p in info["protections"])))
    dsrc = out / "java_deobf"
    if options.get("deobf", True) and deobf_needed:
        log("stage", "Шаг 5/7 · снятие обфускации")
        progress(62, "Деобфускация")
        try:
            deobf = _load_deobf()
            work = out / "jars" / "deobf"
            work.mkdir(parents=True, exist_ok=True)
            jar_copy = work / info["name"]
            shutil.copy2(src_jar, jar_copy)
            if not options.get("runtime_decoder", True):
                javac = ""
            max_passes = 3 if options.get("deep") else 1
            current = jar_copy
            agg = {"encrypted": 0, "decoded": 0, "scrambled": 0, "decoys": 0}
            pass_notes = []
            deobf_jar = None
            for pnum in range(1, max_passes + 1):
                wp = work / f"pass{pnum}"
                wp.mkdir(parents=True, exist_ok=True)
                with _capture_stdout(log):
                    deobf.analyze(str(current), str(wp), java, javac or "",
                                  [], None, True, False, True, False)
                st = _parse_deobf_report(wp / "DEOBF_REPORT.md")
                effective_p = (st["decoded"] > 0 or st["scrambled"] > 0
                               or st["decoys"] > 0)
                agg["encrypted"] = max(agg["encrypted"], st["encrypted"])
                agg["decoded"] += st["decoded"]
                agg["scrambled"] += st["scrambled"]
                agg["decoys"] += st["decoys"]
                pass_notes.append(f"проход {pnum}: строк {st['decoded']}/{st['encrypted']}, "
                                  f"классов {st['scrambled']}, decoy {st['decoys']}")
                log("info", pass_notes[-1])
                next_jar = current.with_name(current.stem + "-deobf" + current.suffix)
                if not effective_p or not next_jar.exists():
                    break
                current = next_jar
                deobf_jar = next_jar
                progress(min(70, 62 + 3 * pnum), "Деобфускация")
                if pnum == max_passes:
                    break
            deobf_stats = agg
            effective = deobf_jar is not None
            note = (f"строк {agg['decoded']}/{agg['encrypted']}, "
                    f"классов переименовано {agg['scrambled']}, "
                    f"decoy {agg['decoys']}, проходов {len(pass_notes)}")
            if effective and deobf_jar.exists():
                progress(70, "Декомпиляция после обфускации")
                _run([java, "-Xmx4G", "-jar", VINEFLOWER, str(deobf_jar), str(dsrc)],
                     log, timeout=dec_timeout)
                dcount = sum(1 for _ in dsrc.rglob("*.java")) if dsrc.is_dir() else 0
                if options.get("postprocess", True) and dcount:
                    from postprocess import postprocess_tree
                    postprocess_tree(dsrc, None)
                if mc and dcount:
                    _translate_sources(dsrc, mc, log)
                steps.append(("Деобфускация", "OK", f"{note}; {dcount} .java"))
                results["Исходники со снятой обфускацией"] = str(dsrc)
                log("ok", f"деобфускация: {note}")
            else:
                shutil.rmtree(dsrc, ignore_errors=True)
                steps.append(("Деобфускация", "изменений нет", note))
                log("info", f"обфускация не подтвердилась: {note}")
        except Exception as e:  # noqa: BLE001
            steps.append(("Деобфускация", "ОШИБКА", str(e)[:300]))
            warnings.append(f"деобфускация не удалась: {e}")
            log("err", f"деобфускация не удалась: {e}")
    else:
        reason = "признаков нет" if not deobf_needed else "выключено"
        steps.append(("Деобфускация", f"пропущена ({reason})", ""))

    # ---------------- проверки и вердикт
    log("stage", "Шаг 6/7 · проверка читаемости")
    progress(82, "Проверки")
    best_dir = dsrc if dsrc.is_dir() and any(dsrc.rglob("*.java")) else src_dir
    # финальный перевод уже по итоговой папке: часть имён появляется после
    # декомпиляции/deobf-проходов и пропускается ранним проходом
    if mc and best_dir and best_dir.is_dir():
        moved_last = _translate_sources(best_dir, mc, log)
        if moved_last:
            steps.append(("Перевод остатков (финал)", "OK", f"{moved_last} имён"))
    mappable = mappable_ids(mc) if mc else None
    metrics = scan_sources(best_dir, mappable) if best_dir.is_dir() else {
        "files": 0, "intermediary": 0, "scrambled_classes": 0,
        "literals": 0, "enc_literals": 0, "bytes": 0, "unrepresentable": 0}
    # внутренние классы Foo$Bar не дают отдельного .java — считаем только верхний уровень
    top_classes = sum(1 for c in info["classes"] if "$" not in str(c)) or len(info["classes"])
    verdict = build_verdict(info, metrics, deobf_stats, top_classes)
    if source_mode and count >= 1:
        # Заглушек/decompile нет: на входе уже готовые исходники. 100 здесь
        # честное — всё, что было в архиве, извлечено без потерь.
        verdict["score"] = 100
        verdict["verdict_ru"] = "ИСХОДНИКИ ПОЛНОСТЬЮ ДОСТУПНЫ"
        verdict["checks"] = [
            {"name": "Архив исходников",
             "value": f"{count} .java извлечено без потерь", "status": "ok"},
            {"name": "Остатки имён",
             "value": "не проверяются: на входе уже были исходники", "status": "ok"},
        ]
    steps.append(("Проверки", "OK",
                  f"{verdict['verdict_ru']} · {verdict['score']}/100"))
    log("verdict", verdict["verdict_ru"])
    log("info", f"проверки: файлов {metrics['files']}, intermediary {metrics['intermediary']}, "
                f"скрембл {metrics['scrambled_classes']}, "
                f"шифрованных строк {metrics['enc_literals']}/{metrics['literals']}")

    # ---------------- отчёт
    progress(92, "Отчёт")
    if src_dir.is_dir() and count:
        results["Основные исходники"] = str(src_dir)
    if source_mode:
        results["Архив исходников"] = str(original_input)
    if remapped:
        results["Ремапнутый jar"] = str(remapped)
    if (out / "jars" / "deobf" / "DEOBF_REPORT.md").exists():
        results["Отчёт деобфускации"] = str(out / "jars" / "deobf" / "DEOBF_REPORT.md")
    extra["results"] = results
    extra["elapsed"] = time.time() - t0
    report = write_report(out, info, steps, extra, warnings, started, verdict)
    verdict_path = write_verdict(out, verdict, info)
    progress(100, "Готово")
    log("ok", f"отчёт: {report}")

    return {
        "out": str(out),
        "report": report,
        "verdict_file": verdict_path,
        "verdict": verdict,
        "info": public_info(info),
        "sources": str(src_dir) if src_dir.is_dir() else None,
        "sources_deobf": str(dsrc) if dsrc.is_dir() and any(dsrc.rglob("*.java")) else None,
        "score": verdict["score"],
    }
