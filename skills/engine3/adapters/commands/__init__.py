"""Контракт модулей команд плоского CLI.

Каждый модуль register(group) объявляет аргументы и назначает обработчик
с сигнатурой handler(args, stdin, context). args — Namespace argparse,
stdin — поток для --input -, context — зависимости одного запуска.
Имена групп организуют код и справку; префиксы групп в командной строке
не вводятся. Например, вызывается validate --workspace, а не process validate.

Formats получает validator
Recovery — только storage; остальные группы —
WorkspaceOperations. Неиспользуемые зависимости CliCommandContext равны None.
Обработчик возвращает JSON-совместимые данные, а get --text — Markdown.
Печать, код завершения и преобразование исключений принадлежат cli.main.
Читающие команды не записывают документы и не синхронизируют подписи.
Записывающие команды передают изменения AuthoringOperations/WorkspaceOperations и filetx.
"""
