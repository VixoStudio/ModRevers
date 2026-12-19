# MIXIN GUIDE — как находить и чинить mixin-хуки на 1.21.11 (проект VibeVisual)

## Контекст проекта

- Сборка без refmap: таргеты пишутся yarn-именами напрямую
  (`method = {"render"}`, `target = "Lnet/minecraft/...;"`).
  `No refMap loaded` в логах — НОРМА, не ошибка.
- `defaultRequire = 1`: любой ненайденный таргет = краш запуска. Поэтому
  «мертвые» хуки нельзя оставлять в mixins.json.
- Правка mixins.json: класс удаляется из ОБЕИХ секций — `mixins` (common)
  и `client`. Файл: `D:\All\M.Visual\VibeVisual\mod\src\main\resources\vibevisual.mixins.json`.
- Duck-интерфейсы (типа `ItemPhysicsAccess`) живут в обычных пакетах,
  НЕ в `vibe.visual.mixin.*`.

## Как найти новый таргет

1. Определи vanilla-класс: `04_DEOBF_LOOKUP.bat class_XXX` → yarn-имя.
2. Получи vanilla-сорцы 1.21.11: если есть jar —
   `bat\09_DECOMPILE_ONLY.bat` (можно скачать vanilla jar через лаунчер/loom-кэш:
   `C:\Users\Admin\.gradle\caches\fabric-loom\...` — там уже лежат перемапленные
   `minecraft-*-yarn.jar`, их и декомпилируй).
3. Найди в сорцах целевой метод и ТОЧНУЮ сигнатуру. Проверь:
   - имя метода (yarn),
   - типы аргументов (они же — параметры @Inject),
   - наличие INNER-классов/лямбд (в 1.21.11 много рендер-методов разбито).
4. Перепиши хук. Для `@At("INVOKE")` указывай полный `target` с дескриптором.

## Чек-лист перед сборкой

- [ ] Класс хука есть в исходниках, но отсутствует в mixins.json, если он отключён.
- [ ] Duck-интерфейсы не в mixin-пакете.
- [ ] Нет хуков к методам, которых нет в vanilla-сорцах целевой версии.
- [ ] `gradle clean build` успешен → `08_BUILD_VIBEVISUAL.bat`.
- [ ] Свежий `latest.log` не содержит `InjectionError`.

## Тонкости 1.21.11, уже проверенные на практике

- `TextVisitFactory.visitFormatted` — внутренняя цепочка изменилась; хук
  `ModifyArg` по старой цепочке не находит таргет.
- `ItemEntityRenderState` — рендер-стейт отдельным классом; поля физики
  добавляются @Unique-полями в стейт-миксин.
- `SimpleFramebuffer(width, height, useDepth=false)` → `getDepthAttachmentView()==null`.
- GPU API: `RenderPipeline` вместо ShaderProgram; буферы создаются с явными
  USAGE-флагами; запись через `createCommandEncoder().writeToBuffer` требует
  `USAGE_COPY_DST`.
- Локальные экраны: рендер экрана должен вызывать `beginGuiFrame`/`flushGui`
  ровно раз на кадр.

## Шаблон отключения хука (безопасный)

1. Удалить имя класса из двух секций `vibevisual.mixins.json`.
2. В исходнике класса закомментировать/удалить @Mixin-аннотации и тело хука,
   оставив файл как документацию (комментарий «disabled in 1.21.11, reason...»).
3. Пересобрать, запустить, прочитать лог, записать случай в Errors.md.
