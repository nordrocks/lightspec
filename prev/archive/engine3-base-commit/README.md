# Сохранённая механика BaseSnapshot / Base-commit / Based-on

Снимок рабочего дерева от 24 ноября 2026 года, после принятого шага 3
и исправления единого индекса, перед отключением механики базы на шаге 4.

Снимок также сохраняет Based-on, вычисление конечных голов, граф исходного
завершённого контекста и его использование при проверке истории. Эти механизмы
будут отключены в активном движке вместе с обязательной базой на шаге 4.

Здесь сохранён запускаемый контекст старой реализации: engine3, filetx,
Registry, профили, тесты и необходимые фикстуры. Копия filetx является
зависимостью снимка. Файлы снимка не подключаются активным движком и не
входят в установку из корневой skills/.

На момент сохранения активный движок ещё использует старую механику.
Её отключение из активного кода выполняется отдельно в рамках шага 4;
этот снимок сохранится после удаления соответствующих файлов и API.

## Где находится механика

| Назначение | Исходник в снимке |
|---|---|
| BaseSnapshot, исходная база и результат применения | [models/delta/state.py](skills/engine3/core/models/delta/state.py) |
| SHA и соответствие Base-commit | [delta/applier.py](skills/engine3/core/delta/applier.py) |
| Сравнение base/current, Previous и поддеревьев | [delta/state.py](skills/engine3/core/delta/state.py) |
| Based-on, граф фич, головы, воспроизведение архива и сверка с main | [history/checker.py](skills/engine3/core/history/checker.py) |
| Обязательные проверки базы и heads перед переходами | [process/checks.py](skills/engine3/core/process/checks.py) |
| Создание с базой и refresh | [operations/authoring.py](skills/engine3/operations/authoring.py) |
| Чтение экспортированного Git-дерева | [adapters/inputs.py](skills/engine3/adapters/inputs.py) |
| Прежний CLI и аргументы базы | [adapters/cli.py](skills/engine3/adapters/cli.py) |

## Проверка и запуск

Из этой папки:

```sh
python3 -m unittest discover -s skills/engine3/tests -v
python3 -m unittest discover -s skills/filetx/tests -v
python3 -m skills.engine3.tests.check_grammar
python3 examples/minimal-sdd/run.py
```

CLI из любого проекта:

```sh
python3 <repo>/archive/engine3-base-commit/skills/engine3 --help
```

Историческая механика требует прежние --base-root и --base-commit;
формат экспорта описан в [сохранённом CLI](skills/engine3/CLI.md).
Для работы файлового слоя нужен POSIX, для синтетического runner — Git.
Python-зависимости отсутствуют.

Проверено 24 ноября 2026 года из папки снимка: 208 тестов engine3,
31 тест filetx, обе грамматики LL(1) без конфликтов и полный синтетический
цикл до CLOSED. Импорт engine3 при проверке указывает на эту папку снимка.

## Точность сохранения

[manifest.json](manifest.json) перечисляет исходные относительные пути
и SHA-256 файлов. Это снимок рабочего дерева, включая ещё не закоммиченные
изменения, поэтому он не привязан к одному Git-коммиту. Кэш Python,
журналы файловых операций и служебные каталоги в снимок не включены.
