# Прогресс: п.1 и п.2 todo.md

Scope: п.1 «Реестры как данные» и п.2 «Форма дельты». П.3 исключён (решение пользователя).
Ветка `engine2`. Бэзлайн на старте: `sh skills/engine2/tests/run.sh` — зелёный; старый движок
`skills/engine` — golden-расхождения уже есть на бэзлайне (exit=0, «РАСХОЖДЕНИЕ» informational).

## Сделано

### П.1 — рекогносцировка
- Прочитаны: `ident.py`, `paths.py`, `props.py`, `schema.py` (+form/semantics), `verify/rules.py`,
  `verify/facts.py`, `commands.py`, все `formats/*.md`, `syntax.md`, `links.rules.md`, тесты.
- Ключевые факты: старый движок не читает Structure `testrun`/`delta` (нет в его FILES) — ребрендинг
  `When:`→`Ran:` и новая форма delta.md его не ломают; колонки Type/Depends его читатель игнорирует
  (cells по именам). Фикстуры тестов движков общие (`skills/engine/tests/fixture/specs`).

### П.1 — entities.md + компилятор идентификаторов/путей (шаг 1) ✅ тесты зелёные
- Новый файл `skills/formats/entities.md` — таблица `| Entity | Kind | Path | Format |`
  (7 main-сущностей + строка-папка `domain` + spec/plan/testrun + rules без пути).
- Новый модуль `skills/engine2/core/compile.py` (ПЕРЕНЕСЁН из schema/ по требованию слоёв):
  - читает `syntax.md` («Идентификаторы», «Виды ссылок») → idents (regex без захватывающих групп,
    parts для составных), kinds;
  - читает `entities.md` → паттерны путей с named-группами (`adr-id`→`adr_id`, обратный маппинг
    в main_bind), FILES, feature_files, kind→entities, folders;
  - FormatError теперь здесь; импорт `core.syntax` — лениво в `_doc()` (иначе цикл
    paths→compile→syntax→paths при частичной инициализации).
- `core/ident.py`, `core/paths.py` — константы заменены акцессорами (`idents()`, `kinds()`,
  `ident_parts()`, `_main()`, `_feature_files()`); сборка ленивая (при первом вызове, не на импорте).
  Модульный `__getattr__` НЕ сработал (не ловит global-lookup в функциях) — отказ от него.
- Паритет проверен скриптом: все 12 idents совпадают по поведению со старыми regex,
  components/find_refs/paths/locate — ассерты зелёные.
- Обновлены точки вызова: `commands.py` (`idents()`), `schema/form.py` (TASK),
  `schema/schema.py` (`_template`), `core/props.py` (`kinds()`).
- `core/__init__.py`, `schema/__init__.py` — описания слоёв обновлены (зависимости ацикличны).

### П.1 — Type-колонка в Structure форматов (шаг 2) ✅
Отредактированы props-таблицы (колонка `Type`), в contracts — ещё колонка `Depends` в обеих таблицах:
- `requirements.md`, `domain-docs.md`, `plan.md`, `spec.md`, `adr.md`, `project.md`,
  `formats/rules.md` (Severity inline enum, Check → `enum@checks`, From/To → тип `path`,
  When → `enum(missing, wrong-kind)`, Id/Values/Message → `text`).
- `contracts.md`: sections с Depends (`Fields: Type: model`, `Steps: Type: protocol`,
  `Guarantees: Type: operation, event`, `Format: у всех`); props с Depends
  (Input/Output/Errors — `Type: operation`, Content — `Type: event`); таблица «Элемент» ухудшена
  до чистого enum-источника (ключи = значения `Type:`), правая колонка — проза.
- `testrun.md`: Type-колонка + **переименование `When:` → `Ran:`** (коллизия типов с rules.When
  разрешена в пользу rules; старый движок testrun.md не парсит — безопасно). Пример обновлён.
- Инструмент: Edit-приёмник стабильно падал на ряде файлов («old_string not found» при совпадении
  — причина не выяснена); замены делались python-скриптами с assert count==1.

## Не сделано

### П.1 — компилятор схемы: потребители переехали на реестры (шаг 3-4 ✅)

Состояние из предыдущих записей (черновик `_compile_schemas`, удалённые `Registries`)
устарело: компилятор схем дописан и живёт в `registries/schemas.py`. Потребители
читают скомпилированные схемы, ручные копии таблиц из кода удалены:

- `schema/schema.py` удалён: `load()` и Schema/Row/Template — из `registries.schemas`,
  сервис — `SchemasView` (`registries/views.py`); семантика — `schema/semantics.py`
  (класс `Semantics`), проверка значений — по Checker (`registries/props.py`,
  пины только тройки Change/Source/Reason). `ENUMS/REF_PROPS/NAMES/STATUSES`,
  `schema.FILES` удалены — данные из реестров; `LINK_PROPS` в verify/facts —
  производное от `schemas.ref_props`.
- Depends из колонок «Registry» работает: применимость разделов и свойств по
  значению дискриминатора, сторож (дискриминатор невалиден → одна ошибка о нём,
  каскада «лишних» нет), required действует только при применимости.
- ООП/DI по движку: глобальных функций и `@cache`-синглтонов нет. `core` — классы
  (`Lexer`, `Parser`, `Serializer`); реестры — компиляторы с `Tables` в конструкторе
  (`RegistryFactory` собирает `Registries`); сервисы зависят от портов
  (`registries/ports.py`: IdentifiersPort, EntitiesPort, PathsPort, SchemasPort,
  PropsPort) — тесты могут подставлять свои реализации; сборка — `app/engine.py`
  (`Engine`/`Services`). Порядок вывода команд не менялся (golden совпадает).
- Остаток шага 4: синхронизация «Схема сущности»/«Реестр» в syntax.md с реальностью
  (Type/Depends, declarations), docs-деревья в links.md.

### П.2 — форма дельты (не начато)
- `formats/delta.md`: Structure = только props-таблица тройки (вариант Б):
  `Change:` enum(ADDED, MODIFIED, REMOVED) required; `Source:` `ref(feature)` required,
  Depends `Change: MODIFIED, REMOVED`; `Reason:` `text` optional, Depends `Change: REMOVED`.
  ADDED ничего не пишет (отсутствие = сигнал), `None`-плейсхолдеры умирают. Матрица — чистая дока.
- `commands.py delta_form`: переписать на матрицу (остаток кодом: Reason непустой при REMOVED,
  тело пустое + нет разделов при REMOVED, ADR только ADDED); инвариант «первые три свойства» выпадает.
- Миграция: фикстуры (убрать `Source: None`/`Reason: None`) — в т.ч. решить судьбу общей фикстуры
  001 (старый движок на ней ожидает плейсхолдеры — вероятно, отдельная фикстура для engine2 +
  перегенерация golden), `sdd-*/SKILL.md` (инструкции писать дельту + `Ran:` в testrun),
  `links.md`, `syntax.md`.
- Склейка (merge.py) читает Change/Source/Reason — форма чтения без изменений, проверки формы в delta_form.

## Открытые решения (приняты мной, не обсуждены с пользователем)
- Якорь enum = название части-владельца (case-insensitive), лукап: файл формата → rules.md.
- `When:` testrun → `Ran:` (выбор из кандидатов п.7 todo).
- `Values:`/`Id:`/`Message:` rules-формата — тип `text` (list не нужен механике).
- «Элемент» ухудшена до enum-источника — старый движок теряет depends-фильтрацию contracts
  (его golden уже расходился; приемлемо).

## Состояние тестов
- Сейчас: `sh skills/engine2/tests/run.sh` — зелёный (все 6 файлов: roundtrip, merge,
  rules_test, write_test, commands_test с golden-выводом, history_test). Golden-вывод
  команд побайтово совпадает с эталонами старого движка.
