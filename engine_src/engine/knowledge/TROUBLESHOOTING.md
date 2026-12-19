# TROUBLESHOOTING — ошибка команды → что делать

| Сообщение | Причина | Действие |
|---|---|---|
| `'python' is not recognized` | python не в PATH | устанавливать ничего: в этом окружении python есть; проверь `python -X utf8 --version`; если ты другой ИИ без shell — попроси пользователя |
| `'java' is not recognized` | PATH без JDK | батники сами ставят JAVA_HOME; если запускал java напрямую — используй `D:\All\M.Visual\VisualVault\reverse\jdk-21.0.13.1+2\bin\java.exe` |
| `[ERROR] yarn.tiny not found` | нет маппингов этой версии | `bat\01_SETUP.bat <версия>`; проверь `mappings\<версия>\` |
| `[ERROR] ... vineflower failed` | нехватка памяти/битый jar | убедись что это zip (`02_INSPECT_JAR.bat`); перезапусти; если OOM — декомпилируй ремапнутый jar из workspace, он обычно меньше |
| `tiny-remapper failed` | не Fabric-мод (forge/ネоforge) | это нормально; verdict в inspect_report скажет; для forge нужен другой конвейер |
| `URLError / timeout` в setup | сеть | повтори setup; он докачивает только недостающее |
| `Файл занят другим процессом` | jar открыт в архиваторе | закрой программу, повтори |
| Кракозябры в выводе bat | кодовая страница | bat сам ставит `chcp 65001`; если запускаешь python напрямую — всегда `python -X utf8` |
| `AMBIGUOUS` в unobf-отчёте | имя метода неуникально | `04_DEOBF_LOOKUP.bat class_XXX#method_YYYY` |
| Ничего не найдено в lookup | опечатка или другая версия | проверь ввод; попробуй `--mc <другая версия>` после `01_SETUP.bat` |

## Правила безопасности

- Не качай «альтернативные» инструменты из случайных сайтов: setup_download.py
  использует официальный Maven Central, maven.fabricmc.net и piston-meta.mojang.com.
- Не изменяй скачанные jar/tiny-файлы.
- Не запускай батники из подозрительных рабочих папок с относительными путями:
  все пути в наборе абсолютные.
