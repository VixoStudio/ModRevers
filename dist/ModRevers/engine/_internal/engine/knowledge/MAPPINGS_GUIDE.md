# MAPPINGS GUIDE — как устроена обфускация Minecraft и как её снимать

## Три слоя имён

| Слой | Пример | Где встречается |
|---|---|---|
| official (обфусцированный) | `fud`, `a.b.c` | чистый jar Mojang, jar-ы модов под Forge старого типа |
| intermediary | `class_329`, `method_1753`, `field_2056` | **все Fabric-моды в дистрибутиве**, краш-логи |
| named | yarn: `net.minecraft.client.gui.hud.InGameHud`, mojmap: `net.minecraft.client.gui.Gui` | исходники для разработки, декомпиляция |

Ключевой факт: **Fabric-моды всегда собираются против named-имён, но
публикуются перемапленными в intermediary** (стабильные между версиями).
Поэтому в crash report виден `class_329.method_1753`, а в сорцах мода было
`InGameHud.render`.

Мод — это НЕ «зашифрован». Он просто использует стабильные технические имена.
Снимается слоем маппингов, файлы уже лежат в `mappings\1.21.11\`:

- `yarn.tiny` — intermediary → named (yarn). ГЛАВНЫЙ файл для разбора модов.
- `intermediary.tiny` — official → intermediary.
- `client-mojmap.txt` — official → mojmap (официальные имена Mojang).

## Как определить, что перед тобой

Считай классы в jar (`bat\02_INSPECT_JAR.bat`):
- много `class_\d+` → intermediary-обфусцированный мод → нужен ремап;
- много `net/minecraft/...` → уже именованный (dev-jar) → можно сразу декомпилировать;
- классы из 1–4 строчных букв → official-обфусцированный vanilla jar.

## Формат Tiny v2 (чтобы уметь читать руками)

```
tiny	2	0	intermediary	named
c	class_329	net/minecraft/client/gui/hud/InGameHud
	m	(Lnet/minecraft/class_310;)V	(Lnet/minecraft/client/MinecraftClient;)V	method_1753	render
	f	Lclass_310;	Lnet/minecraft/client/MinecraftClient;	field_2056	client
```

- Заголовок: список namespace'ов (колонок).
- `c` — класс: имя в каждом namespace.
- `m`/`f` — метод/поле: дескрипторы в каждом namespace, потом имена.
- Дескрипторы тоже перемапливаются — именно поэтому ремаппер обязателен,
  а простая замена строк по тексту ломает код.

## Стандартные цепочки запросов

1. Есть `class_329` из краш-лога → `04_DEOBF_LOOKUP.bat class_329` → `InGameHud`.
2. Есть yarn-класс, нужен intermediary → тот же скрипт, вставь yarn-имя.
3. Метод без класса-владельца (`method_1753`) → скрипт покажет ВСЕ классы-владельцы.
4. Точный метод: `04_DEOBF_LOOKUP.bat class_329#method_1753`.

## Почему нельзя просто декомпилировать дистрибутивный jar

Можно — но получишь `class_329.method_1753(...)` по всему коду: читать нельзя,
правки портировать нельзя. Поэтому конвейер всегда такой:

```
jar (intermediary) --tiny-remapper+ yarn.tiny--> jar (named) --vineflower--> сорцы
```

ЭТО УЖЕ АВТОМАТИЗИРОВАНО: `bat\03_GET_SOURCES.bat`.

## mojmap vs yarn

Один и тот же класс в named-слоях зовётся по-разному:
- yarn: `net.minecraft.client.MinecraftClient`
- mojmap: `net.minecraft.client.Minecraft`

Разбор модов в этом проекте — по yarn (так собирается VibeVisual).
`deobf_lookup.py` печатает обе колонки.

## Что делать с рефмапами (refmap)

В jar мода лежит `*.refmap.json` — таблица «named → intermediary» для конкретной
сборки. Она нужна только рантайму Fabric. Для анализа игнорируй её; при портировании
миксинов на другую версию refmap пересобирается сам (или собирается без него —
как в VibeVisual, где таргеты пишутся yarn-именами и `No refMap loaded` — норма).
