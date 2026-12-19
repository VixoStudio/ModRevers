# START HERE — прочитай это первым (инструкция для ИИ)

Ты (ИИ, возможно небольшая модель 27B–35B) находишься в наборе инструментов
**AI Mod Toolkit** для разбора Minecraft-модов на Windows. Твоя работа —
выполнять команды из `bat\` и читать результаты. НЕ нужно ничего «придумывать»:
всё уже автоматизировано.

## Правила работы (обязательные)

1. Выполняй ОДНУ команду за раз и проверяй её вывод и код возврата.
2. Все пути бери отсюда, не придумывай: корень набора —
   `D:\All\M.Visual\VisualVault\tools\ai-mod-toolkit` (дальше `<TOOL>`).
3. Результаты всегда появляются в `<TOOL>\workspace\`. Никогда не пиши вне workspace.
4. Java 21 уже стоит: `D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2` —
   батники настраивают её сами.
5. Если команда упала — открой `knowledge\TROUBLESHOOTING.md` и найди ошибку там.
6. Все команды запускай так: `cmd /c "<TOOL>\bat\XX_ИМЯ.bat" "аргументы"`.

## Типовая задача A: «вот jar, достань сорцы»

```bat
"<TOOL>\bat\02_INSPECT_JAR.bat" "C:\путь\мод.jar"
"<TOOL>\bat\03_GET_SOURCES.bat" "C:\путь\мод.jar"
```

Результат:
- `workspace\<имя>\inspect_report.txt` — что внутри;
- `workspace\<имя>\sources\**\*.java` — читаемые исходники;
- `workspace\<имя>\SUMMARY.txt` — что сделано и что читать первым;
- `workspace\unobf_scan_report.txt` — остались ли обфусцированные имена и их значения.

## Типовая задача B: «что значит class_329 / method_1753?»

```bat
"<TOOL>\bat\04_DEOBF_LOOKUP.bat" class_329
"<TOOL>\bat\04_DEOBF_LOOKUP.bat" method_1753
"<TOOL>\bat\04_DEOBF_LOOKUP.bat" class_329#method_1753
```

Теория: `knowledge\MAPPINGS_GUIDE.md`. Скилл целиком: `skills\DEOBF_SKILL.md`.

## Типовая задача C: «игра крашится с этим модом»

```bat
"<TOOL>\bat\07_CRASH_DIGEST.bat"
```

Получишь `workspace\crash_digest.txt`: описание краша, стек, подсказки.
Дальше сверяй с `knowledge\KNOWN_CRASHES.md` (12 реальных случаев) и, если надо
править миксин, — с `knowledge\MIXIN_GUIDE.md`.

## Типовая задача D: «собери VibeVisual и установи»

```bat
"<TOOL>\bat\08_BUILD_VIBEVISUAL.bat"
```

В конце печатает размер и время JAR — сравни их перед ответом пользователю.

## Что запрещено

- Запускать `gradle`/`java` напрямую мимо батников (пути уже прописаны внутри).
- Редактировать исходники мода без явной задачи.
- Писать отчёты вне `workspace\`.
- Заявлять успех без проверки вывода команды.

Дальше читай `knowledge\AI_RULES.md` (чек-лист) и профильный скилл из `skills\`.
