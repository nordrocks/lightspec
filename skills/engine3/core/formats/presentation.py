"""Авторский Markdown расширений добавляется в конец основного описания."""

from ..models.formats.descriptions import FormatDescription


def present_format(base: FormatDescription, extensions: list[FormatDescription]) -> str:
    blocks = [f"# {base.title}",
              f"Назначение: {base.purpose}\n\nРазмещение: `{base.placement}`",
              base.body, *(extension.body for extension in extensions)]
    return "\n\n".join(block for block in blocks if block).rstrip("\r\n") + "\n"
