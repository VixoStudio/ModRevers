# KNOWN CRASHES — реальный опыт проекта VibeVisual на MC 1.21.11 (Fabric)

Каждая запись: как узнать в логе → причина → проверенное исправление.
Пользуйся `bat\07_CRASH_DIGEST.bat` — он матчит свежий краш по ключевым словам
из этого файла.

## 1. InjectionError: failed injection check (0/1) succeeded
- Симптом: `org.spongepowered.asm.mixin.injection.InjectionError`,
  часто вместе с `Scanned 0 target(s)` и `No refMap loaded`.
- Причина: метод-таргет изменился/исчез в 1.21.11 (например `Entity.fallDistance`,
  `CobwebBlock`, `TextVisitFactory.visitFormatted`).
- Исправление: если хук пустой/необязательный — удалить класс из ОБЕИХ секций
  (`mixins` и `client`) `vibevisual.mixins.json`. Если логика нужна — найти новый
  таргет в декомпилированных vanilla-сорцах и переписать `@Inject`/`@ModifyArg`.

## 2. IllegalClassLoadError: ... is in a defined mixin package
- Симптом: падение при resource reload, текст
  `vibe.visual.mixin.ItemPhysicsAccess ... cannot be referenced directly`.
- Причина: обычный класс/интерфейс лежит в mixin-пакете, а его грузят напрямую.
- Исправление: перенести в обычный пакет (`client.utils.render.*`),
  обновить импорты.

## 3. IllegalStateException: Not a JSON Object: null
- Симптом: краш в `VVShader.createFromJson` / `Shaders.<clinit>`, часто
  `Rendering overlay` при первом рендере меню.
- Причина: статическая регистрация шейдера указывает на несуществующий
  `*.json` дескриптор в ресурсах.
- Исправление: сверить ВСЕ `create("путь", ...)` в `Shaders.java` с файлами
  `assets/vibevisual/shaders/core/**/*.json`; отсутствующий — отключить (`null`).

## 4. NullPointerException в ArrayDeque.addFirst (pushTarget)
- Симптом: краш при входе в мир, стек `KawaseBlur.down → VVState.pushTarget`.
- Причина: blur framebuffer создаётся без depth attachment (`null`), а
  `ArrayDeque` не принимает null.
- Исправление: стек depth-target'ов на `LinkedList` (null допускается).

## 5. IllegalStateException: Buffer needs USAGE_COPY_DST
- Симптом: `Rendering screen` при открытии Click GUI; стек
  `UiBatch.flush → writeToBuffer`.
- Причина: GPU-буфер создан без `GpuBuffer.USAGE_COPY_DST`, а в него пишут через
  command encoder.
- Исправление: добавить флаг при создании буфера (`UiBatch.ensureGpuBuffer`).

## 6. Чёрный экран + лавинообразный рост буферов, потом закрытие игры
- Симптом: лог растёт строками `Resizing VibeVisual rect/..., capacity limit 32→64→...→16384`,
  затем `Stopping!`; crash report НЕ создаётся.
- Причина: кастомный экран (`MainMenuScreen`) энквестит геометрию каждый кадр без
  сброса/лимита.
- Исправление: временно отключить источник (`TitleScreenMixin` из mixins.json),
  вести отдельную отладку рендера экрана.

## 7. NoSuchMethodException: VibeVisualMod.<init>
- Симптом: entrypoint не создаётся.
- Причина: entrypoint сделан enum'ом или без публичного конструктора.
- Исправление: обычный класс + `public VibeVisualMod()` +
  `ClientModInitializer`, совместимый `public static final INSTANCE`.

## 8. client entrypoint падает как server (ModInitializer vs ClientModInitializer)
- Симптом: ClassCastException / инициализация не на том стеке.
- Исправление: `implements ClientModInitializer`, метод `onInitializeClient()`.

## 9. Ошибки 401 (user properties / Realms / profile key pair)
- Симптом: `InvalidCredentialsException: Status: 401`, Realms HTTP 401.
- Причина: неавторизованный запуск/оффлайн-аккаунт. К модам отношения не имеет.
- Действие: ИГНОРИРОВАТЬ в разборах крашей мода.

## 10. Mixin overwrite conflict (method_21740 и т.п.)
- Симптом: `Method overwrite conflict ... Skipping method` от modernfix/lithium.
- Причина: другие моды пишут один и тот же метод.
- Действие: не крашит. Не «чинить».

## 11. ClassNotFoundException у sodium-классов
- Симптом: `Error loading class: net/caffeinemc/...` (WARN).
- Действие: не крашит; это чужие попытки совместимости. Игнорировать.

## 12. «Resizing a dynamic immediate buffer» / лимиты батчей
- Симптом: рост `capacity limit` за один кадр.
- Действие: проверить пары begin/flush у активного экрана
  (см. пункт 6), `VibeBatches.beginGuiFrame/flushGui`.

## Общий алгоритм по любому крашу

1. `07_CRASH_DIGEST.bat` → описание+стек+подсказки.
2. Найди в стеке первый `vibe.*` фрейм — это наш код.
3. Сверь с этим файлом; нет совпадения → декомпилируй vanilla jar целевой версии
   и проверь сигнатуру метода-таргета.
4. Правка → `08_BUILD_VIBEVISUAL.bat` → запуск → новый лог.
5. Запиши случай в `Errors.md` проекта по шаблону из `error-learning`.
