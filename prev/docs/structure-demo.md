# Демо-формат

Формат `demo`: сущность для проверки конвенций Structure — нейминга идентификаторов,
меток частей и машинных якорей. Пишется разработчиком фреймворка, агентами скилов
не пишется.

## Structure

| Part | Heading | Required | Depends | Note |
|---|---|---|---|---|
| Header | `# <text>` | yes | — | название — свободный текст, литералов нет |
| Group | `## <demo-id>: <text>` | yes | — | only sections — тела нет, сразу `###` |
| Note | `### Note: <text>` | yes | — | заметка; `Note:` — литерал шаблона |
| Diagram | `### Diagram` | no | Kind:complex | mermaid, тело обязательно |
| Member | `### <member-id>: <text>` | yes | — | состояние — в свойстве `Done:`, не в заголовке |

| Part | Property | Type | Required | Depends | Note |
|---|---|---|---|---|---|
| Header | `Source:` | ref(feature) | yes | — | в main — чья версия части |
| Group | `Source:` | ref(feature) | yes | — | — |
| Group | `Kind:` | enum(simple, complex) | yes | — | дискриминатор — значения в enum'е |
| Group | `Tags:` | list(text) | no | — | метки через `, ` |
| Group | `Review:` | text | no | Kind:complex | согласование только у complex |
| Note | `Author:` | ref(feature) | no | — | кто написал заметку |
| Member | `Done:` | enum(yes, no) | yes | — | yes — сделано; отсутствие не значит «нет» |

Зависимость формы от значения — колонка Depends у обеих таблиц: часть или свойство
объявляет, при каких значениях дискриминатора оно разрешено. Пусто — всегда.
Несколько значений одного свойства — через `, ` (OR); разные свойства — AND.

## Kind

Смысл значений дискриминатора — проза, машинных данных здесь нет.

- `simple` — без согласования и без диаграмм
- `complex` — требует `Review:` и диаграмму взаимодействия

## Пример

````markdown
# Оплата
Source: feature:000-base

## pay-001: Списания
Source: feature:000-base
Kind: complex
Tags: реккурент, pci
Review: схему согласовать с безопасностью

### Note: Почему так
Author: feature:000-base

Раз в сутки, ночью.

### Diagram

```mermaid
flowchart LR
    планировщик --> списание
```

### web-001: Реестр
Done: yes

## pay-002: Возвраты
Source: feature:000-base
Kind: simple
Tags: ручные

### Note: Граница

До 30 дней.

### web-002: Уведомление
Done: no
````

Зависимость набора Part от Kind на примере: у `pay-001` (`Kind: complex`) разрешены
Diagram и `Review:` (у их строк Depends: `Kind:complex`), у `pay-002` (`Kind: simple`) —
нет: раздел `### Diagram` отклонился бы как «Depends: Kind:complex», а `Review:` — как
свойство с невыполненным условием. Полный набор Part декларирован один раз в Structure,
колонка Depends лишь ограничивает применимость каждой строки.

Состояние — в свойстве, не в заголовке: `### web-001: Реестр` + `Done: yes`
читается правилами общим механизмом (фильтр `[Done: no]`), а шаблон остаётся одним.
