# Сущности и размещение

Это справочник, а не исполняемый реестр путей. Engine3 выбирает схему по type Header. Стабильные ID не выводятся из пути.

| Сущность / type | Размещение от specs/ | Содержание |
|---|---|---|
| requirements | main/<domain>/<topic>-requirements.md | бизнес-правила и Scenario |
| domain-docs | main/<domain>/<topic>.md | устройство поддомена |
| contract | main/_contracts/<interface>.md | внешний интерфейс, Element |
| project-doc | main/_project/<topic>.md | архитектура, конвенции, деплой |
| adr | main/_project/adr/<slug>.md | решение, контекст, последствия |
| spec | new/<slug>/spec.md | идентичность фичи, границы и метаданные |
| plan | new/<slug>/plan.md | техническое решение и Task |
| testrun | new/<slug>/testrun.md | актуальные Check задач |
| delta | new/<slug>/delta/<logical-path>.md | записи операций над main, не отдельный type |

При закрытии весь пакет new/<slug>/ переносится в archive/<slug>/. Code остаётся вне specs. Domain/subdomain — предметные понятия, а не префиксы ID. Приведённые main-пути — соглашение для чтения; формат и существование целей определяются содержимым и ID.
