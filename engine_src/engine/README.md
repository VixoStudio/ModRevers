# AI MOD TOOLKIT — набор для разбора Minecraft-модов силами ИИ

Собран для проекта VibeVisual (Fabric 1.21.11), но подходит для любого Fabric-мода.
Целевые «пользователи»: локальные модели ~27B–35B и бесплатные API.

## Быстрый старт

- Ты ИИ → открой `START_HERE.md` (это главный вход).
- Просто нужны сорцы из jar → `bat\03_GET_SOURCES.bat <jar>`.
- В логе `class_329` непонятно что → `bat\04_DEOBF_LOOKUP.bat class_329`.
- Игра крашится → `bat\07_CRASH_DIGEST.bat`.

## Структура

```
ai-mod-toolkit\
├── START_HERE.md            главный вход для ИИ (протокол работы)
├── README.md                этот файл
├── bat\                     команды (двойной клик или cmd /c)
│   ├── 00_CHECK_ENV.bat        проверка окружения
│   ├── 01_SETUP.bat [версия]   скачать инструменты+маппинги
│   ├── 02_INSPECT_JAR.bat jar  что внутри jar
│   ├── 03_GET_SOURCES.bat jar  ★ сорцы: inspect→remap→decompile→scan
│   ├── 04_DEOBF_LOOKUP.bat имя ★ class_329/method_1753 → yarn-имена (и обратно)
│   ├── 05_SCAN_OBFUSCATED.bat  папка  найти и расшифровать остатки обфускации
│   ├── 06_REMAP_ONLY.bat in out  только ремап (без декомпиляции)
│   ├── 07_CRASH_DIGEST.bat     разбор свежего краша + подсказки
│   ├── 08_BUILD_VIBEVISUAL.bat сборка+установка VibeVisual
│   └── 09_DECOMPILE_ONLY.bat jar out  сырая декомпиляция
├── scripts\                 python-начинка команд
├── lib\                     vineflower 1.12.0, tiny-remapper 0.15.0 (скачаны)
├── mappings\1.21.11\        yarn.tiny, intermediary.tiny, client-mojmap.txt
├── knowledge\               гайды: обфускация, миксины, известные краши, ошибки команд
├── skills\                  DEOBF_SKILL.md, MOD_ANALYSIS_SKILL.md (мини-скиллы для ИИ)
└── workspace\               ВСЕ результаты кладутся сюда
```

## Инструменты и версии

| Инструмент | Версия | Назначение |
|---|---|---|
| Vineflower | 1.12.0 | декомпилятор jar → java |
| TinyRemapper | 0.15.0 | ремап intermediary → yarn |
| yarn mappings | 1.21.11+build.6 | читаемые имена |
| intermediary | 1.21.11 | технические имена Fabric |
| Mojang mappings | 1.21.11 | official → mojmap (справочно) |

Обновление под другую версию: `bat\01_SETUP.bat <версия>`.
JDK 21 (не входит в набор): `D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2`.

## Принцип конвейера

```
мод.jar (class_329 ...) --tiny-remapper+yarn--> читаемый jar --vineflower--> сорцы
```

Подробно — `knowledge\MAPPINGS_GUIDE.md`.
