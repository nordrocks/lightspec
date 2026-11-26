# 12. Строковые литералы и обратная сборка

Обратная запись должна сохранять значение данных и буквальный Markdown тела. Engine3 канонически оформляет структурные строки — заголовки, аннотации и свойства — и сохраняет raw-фрагменты тела. Сохранение исходного количества пробелов во всех служебных строках не является контрактом Serializer.

Строковый кодек вынесен в `syntax/strings.py` и используется в двух направлениях. Lexer вызывает read_string, Serializer — quote_string. Сам syntax не импортирует json: кодек обрабатывает один литерал, а не JSON-документ.

## read_string

Функция получает text/start/end и возвращает декодированную строку и абсолютную позицию после закрывающей кавычки. End ограничивает текущую служебную строку, поэтому незакрытый литерал не поглотит следующий заголовок.

Обычные участки текста читаются фрагментами. Специальная обработка включается на кавычках, обратной черте и управляющих символах. Поддерживаются стандартные строковые escape-последовательности и `\uXXXX`; пара UTF-16-суррогатов объединяется в Unicode-символ. Непарный суррогат сохраняется в Python-значении.

StringLiteralError несёт offset для точной лексической диагностики. Неправильно переданная граница вызова даёт обычный ValueError, а ошибка внутри начатого литерала — StringLiteralError. Это различает неправильное использование API и неверный текст пользователя.

## quote_string

Функция заключает значение в кавычки. Читаемый Unicode сохраняется, кавычки/обратная черта/управляющие символы экранируются. Непарные суррогаты также экранируются, поэтому результат литерала можно кодировать в UTF-8. Это свойство строкового литерала, а не обещание исправлять произвольное программно созданное тело Markdown.

```python
from skills.engine3.core.syntax.strings import read_string, quote_string
text = 'Он сказал: "да"'
encoded = quote_string(text)
decoded, end = read_string(encoded)
assert decoded == text
assert end == len(encoded)
```

## Serializer

Document обходит физические корни и части. Heading экранирует буквальные фигурные скобки и обратную черту; annotation задаёт устойчивый приоритет ключей type/id или label/identifiable/count/body/when. Property пишет значения через `_atom`. Публичный reference возвращает готовую ref-ссылку с тем же экранированием подписи.

Schema записывает объявление формата, enum и дерево типов. Названия type/ref/list сериализуются по синтаксическим узлам. Семантической проверки при этом нет: неизвестный enum можно сериализовать как AST, а отклонить его должен SchemaCompiler.

TextSyntax тела записывается буквально, CodeBlockSyntax — через raw. Для структурных строк выбирается первый стиль перевода в диапазоне либо Source. `_finish` восстанавливает политику финального EOL и BOM. В исходнике могут сохраниться отличающиеся переводы внутри raw-body.

## Сериализация и main-проекция

Служебные поля delta не удаляются самим Serializer по произвольному режиму вывода. DeltaApplier строит отдельную main-проекцию без Change/Parent/Previous, сохраняя raw DeltaRecord.part. Serializer затем пишет то дерево, которое ему передали. Архивная delta поэтому не теряет служебную информацию.

Operations._render сравнивает канонический предполагаемый текст с каноническим исходным. При совпадении сохраняются исходные bytes, а не переписывается файл ради форматирования. При изменении формируется новый UTF-8 FileImage с сохранением подходящего режима доступа.

| Контракт | Реализация | Проверка |
|---|---|---|
| Unicode/escape-совместимость | read_string, quote_string | [test_supported_escapes_unicode_and_surrogates_match_reference](../skills/engine3/tests/test_strings.py#L14) |
| Границы и ошибочные литералы | StringLiteralError | [test_invalid_escapes_controls_and_truncation](../skills/engine3/tests/test_strings.py#L39) |
| Нет json-импорта внутри syntax | Модуль strings.py | [test_syntax_has_no_json_import](../skills/engine3/tests/test_strings.py#L106) |
| BOM/переводы/последняя строка | Serializer._newline/_finish | [test_line_endings_bom_and_virtual_final_eol](../skills/engine3/tests/test_syntax.py#L187) |
| Подпись с квадратными скобками пригодна для вставки | Serializer.reference и CLI search | [test_full_cycle_creates_ids_metadata_checks_queries_and_closes](../skills/engine3/tests/test_cli.py#L89) |

Код: [strings.py](../skills/engine3/core/syntax/strings.py), [serializer.py](../skills/engine3/core/syntax/serializer.py). Тесты: [test_strings.py](../skills/engine3/tests/test_strings.py), [test_syntax.py](../skills/engine3/tests/test_syntax.py), [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 11](11-parser.md) · [13 →](13-schema-compiler.md)
