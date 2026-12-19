# -*- coding: utf-8 -*-
"""port_gui.py — портирует ClickGUI Toshiba -> VibeVisual (пакет, namespace, градиент).

1) Копирует client-ядро (без mixin/protect/neuro/discord/commands/hud) в vibe.visual
2) Заменяет package/import brova.toshiba -> vibe.visual
3) Ресурсы assets/toshiba -> assets/vibevisual (+ правка строк в коде)
4) НОВЫЙ ГРАДИЕНТ: дефолт-тема Lavender -> Ice-Cyan (акцент rgba(0,210,255))
Запуск: python port_gui.py
"""
import re, shutil
from pathlib import Path

SRC = Path(r"D:\All\M.Visual\Razbor\out\_src\govnopasta\src\main\java\brova\toshiba")
DST = Path(r"D:\All\M.Visual\VibeVisual\mod\src\main\java\vibe\visual")
RES_SRC = Path(r"D:\All\M.Visual\Razbor\out\_src\govnopasta\src\main\resources\assets\toshiba")
RES_DST = Path(r"D:\All\M.Visual\VibeVisual\mod\src\main\resources\assets\vibevisual")
SKIP = {"mixin", "protect", "neuro", "discord", "commands", "hud"}

def map_path(p: Path) -> Path | None:
    rel = p.relative_to(SRC)
    parts = rel.parts
    if parts and parts[0] == "client" and len(parts) > 1 and parts[1] in SKIP:
        return None
    return DST / rel

def fix_text(t: str) -> str:
    t = t.replace("package brova.toshiba", "package vibe.visual")
    t = t.replace("import brova.toshiba", "import vibe.visual")
    t = t.replace("brova.toshiba", "vibe.visual")
    t = t.replace("assets/toshiba/", "assets/vibevisual/")
    t = t.replace("assets/toshiba\\", "assets/vibevisual\\")
    t = t.replace('"toshiba"', '"vibevisual"')
    t = t.replace("Toshiba.INSTANCE", "VibeVisualMod.INSTANCE")
    t = t.replace("Toshiba.VERSION", "VibeVisualMod.VERSION")
    t = t.replace("import vibe.visual.Toshiba;", "import vibe.visual.VibeVisualMod;")
    return t

copied = 0
for p in SRC.rglob("*"):
    if not p.is_file() or p.suffix != ".java":
        continue
    dst = map_path(p)
    if dst is None:
        continue
    dst.parent.mkdir(parents=True, exist_ok=True)
    t = p.read_text(encoding="utf-8", errors="replace")
    (dst).write_text(fix_text(t), encoding="utf-8", newline="")
    copied += 1
# главный класс -> VibeVisualMod
tj = SRC / "Toshiba.java"
if tj.exists():
    t = tj.read_text(encoding="utf-8", errors="replace")
    t = fix_text(t)
    t = t.replace("public class Toshiba", "public class VibeVisualMod")
    (DST / "VibeVisualMod.java").write_text(t, encoding="utf-8", newline="")
    copied += 1
print(f"java copied: {copied}")

# ресурсы
if RES_SRC.exists():
    if RES_DST.exists():
        shutil.rmtree(RES_DST)
    shutil.copytree(RES_SRC, RES_DST)
    print("resources copied ->", RES_DST)

# НОВЫЙ ГРАДИЕНТ: Ice-Cyan
ts = DST / "client" / "storage" / "ThemeStorage.java"
if ts.exists():
    t = ts.read_text(encoding="utf-8", errors="replace")
    t = t.replace("new CustomColor(190, 143, 255)", "new CustomColor(0, 210, 255)")  # Lavender -> Ice-Cyan
    t = re.sub(r"this\.themes = this\.themeList\.get\(\d+\)", "this.themes = this.themeList.get(0)", t)
    ts.write_text(t, encoding="utf-8", newline="")
    print("gradient: Lavender -> Ice-Cyan (0,210,255)")
else:
    print("ThemeStorage not found at", ts)
