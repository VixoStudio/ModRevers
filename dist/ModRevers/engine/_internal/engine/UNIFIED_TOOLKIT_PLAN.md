# План объединения AI Mod Toolkit + Reverse Toolkit + Новые инструменты

## 🎯 **Цель**
Создать единый, мощный toolkit для полного цикла работы с Minecraft-модами:
1. Анализ исходного мода
2. Декомпиляция и ремаппинг
3. Снятие обфускации
4. Пост-обработка декомпилированного кода
5. Портирование между версиями
6. Интеграция с целевыми проектами

## 📁 **Новая структура папок**

```
ai-mod-toolkit/
├── 📋 README.md (обновленный)
├── 🚪 START_HERE.md (обновленный)
├── 📂 bat/ (расширенный набор BAT-скриптов)
├── 📂 scripts/ (новая папка с Python-инструментами)
├── 📂 lib/ (объединенные библиотеки)
├── 📂 knowledge/ (документация и гайды)
├── 📂 skills/ (скиллы для ИИ)
├── 📂 workspace/ (результаты работы)
├── 📂 reverse/ (интегрированные инструменты из reverse)
├── 📂 tools/ (новая папка для внешних инструментов)
└── 📂 mappings/ (маппинги разных версий)
```

## 🔧 **Новые BAT-скрипты для добавления**

### 10_DEOBF_FULL.bat - Полное снятие обфускации
```bat
@echo off
rem Полный цикл: декомпиляция → сканирование → расшифровка → пост-обработка
setlocal
set SCRIPT_DIR=%~dp0
set JAR=%1
set OUT_DIR=%2

if "%JAR%"=="" (
    echo [deobf_full] Укажите путь к jar: 10_DEOBF_FULL.bat mod.jar [out_dir]
    exit /b 1
)

if "%OUT_DIR%"=="" set OUT_DIR=deobf_full_out

echo [deobf_full] Шаг 1: Декомпиляция через Vineflower
cmd /c "%SCRIPT_DIR%\bat\03_GET_SOURCES.bat" "%JAR%"

echo [deobf_full] Шаг 2: Сканирование на обфускацию
cmd /c "%SCRIPT_DIR%\bat\05_SCAN_OBFUSCATED.bat" "%JAR%"

echo [deobf_full] Шаг 3: Запуск deobf.py для расшифровки
python "%SCRIPT_DIR%\scripts\deobf.py" "%JAR%" --out "%OUT_DIR%" --apply --decompile

echo [deobf_full] Шаг 4: Пост-обработка Vineflower-результатов
python "%SCRIPT_DIR%\reverse\scripts\fix_keywords.py" "%OUT_DIR%\decompiled" --dry
python "%SCRIPT_DIR%\reverse\scripts\transform_records_vf.py" "%OUT_DIR%\decompiled" --dry

echo [deobf_full] Готово! Результаты в %OUT_DIR%
```

### 11_MODPORT_VERSION.bat - Портирование между версиями
```bat
@echo off
rem Портирование Fabric-мода на другую версию Minecraft
setlocal
set SCRIPT_DIR=%~dp0
set JAR=%1
set MC_VERSION=%2

if "%JAR%"=="" (
    echo [modport] Укажите jar и версию: 11_MODPORT_VERSION.bat mod.jar 1.20.6
    exit /b 1
)

if "%MC_VERSION%"=="" (
    echo [modport] Укажите целевую версию: 11_MODPORT_VERSION.bat mod.jar 1.20.6
    exit /b 1
)

echo [modport] Запуск modport для %JAR% → Minecraft %MC_VERSION%
python "%SCRIPT_DIR%\tools\modport.py" "%JAR%" --mc %MC_VERSION% --build

echo [modport] Готово! Результаты в modport_out/
```

### 12_VINEFLOWER_POSTPROCESS.bat - Пост-обработка Vineflower
```bat
@echo off
rem Автоматическая пост-обработка декомпилированного кода
setlocal
set SCRIPT_DIR=%~dp0
set SRC_DIR=%1

if "%SRC_DIR%"=="" (
    echo [vf_post] Укажите путь к декомпилированным исходникам: 12_VINEFLOWER_POSTPROCESS.bat workspace\mod\decompiled
    exit /b 1
)

echo [vf_post] Исправление Java-keyword идентификаторов
python "%SCRIPT_DIR%\reverse\scripts\fix_keywords.py" "%SRC_DIR%"

echo [vf_post] Трансформация records
python "%SCRIPT_DIR%\reverse\scripts\transform_records_vf.py" "%SRC_DIR%"

echo [vf_post] Исправление путей миксинов
python "%SCRIPT_DIR%\reverse\scripts\fix_mixin_path.py" "%SRC_DIR%"

echo [vf_post] Готово!
```

## 🐍 **Новые Python-инструменты**

### scripts/analyze_mod_structure.py
- Анализ структуры мода (entrypoints, mixins, зависимости)
- Генерация схемы мода для портирования
- Поиск критических компонентов

### scripts/migration_assistant.py
- Помощник в миграции между версиями Minecraft
- Автоматическая замена API-вызовов
- Генерация отчета по необходимым правкам

### scripts/security_scanner.py
- Сканирование на подозрительный код (сетевые вызовы, exec)
- Проверка безопасности мода
- Генерация отчета по рискам

## 📚 **Обновленная документация**

### Обновленный README.md
- Добавлено описание нового функционала
- Инструкции по использованию объединенного toolkit
- Примеры сложных сценариев

### Новые гайды в knowledge/
- `MIGRATION_GUIDE.md` - Портирование модов между версиями
- `SECURITY_GUIDE.md` - Работа с безопасностью модов
- `PERFORMANCE_GUIDE.md` - Оптимизация декомпиляции
- `ADVANCED_DEOBF.md` - Продвинутое снятие обфускации

## 🎯 **Критерии успеха**

1. **Единый вход**: START_HERE.md покрывает все сценарии
2. **Автоматизация**: BAT-скрипты для типовых задач
3. **Масштабируемость**: Поддержка разных версий Minecraft
4. **Безопасность**: Инструменты проверки кода
5. **Интеграция**: Легкое подключение к проектам типа VibeVisual

## 🚀 **Следующие шаги**

1. Объединить существующие инструменты
2. Добавить новые BAT-скрипты
3. Перенести Python-инструменты из reverse
4. Обновить документацию
5. Создать тестовые сценарии