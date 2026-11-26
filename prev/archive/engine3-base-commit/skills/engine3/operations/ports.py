"""Контракт файловых транзакций принадлежит соседнему пакету filetx."""

if __package__ == "engine3.operations":
    from filetx import (
        FileChange, FileImage, FileSnapshot, FileTransaction, WriteReceipt,
        StorageError, StoragePort, relative_path as file_relative_path,
    )
else:
    from ...filetx import (
        FileChange, FileImage, FileSnapshot, FileTransaction, WriteReceipt,
        StorageError, StoragePort, relative_path as file_relative_path,
    )
