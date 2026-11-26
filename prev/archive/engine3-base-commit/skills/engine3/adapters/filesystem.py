"""Подключение независимого filetx с прежним каталогом журнала engine3."""

if __package__ == "engine3.adapters":
    from filetx import FileStorage as TransactionStorage
else:
    from ...filetx import FileStorage as TransactionStorage


class FileStorage(TransactionStorage):
    """Файловый адаптер engine3; формат и расположение старых журналов сохранены."""

    def __init__(self, root):
        super().__init__(root, journal_dir=".lightspec")
