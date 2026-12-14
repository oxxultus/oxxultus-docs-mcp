"""Editable formats and their adapters. Never import a client-supplied module name."""

from importlib import import_module

ADAPTERS = {".docx": "word", ".xlsx": "excel", ".hwpx": "hangul", ".pptx": "powerpoint"}
FORMATS = frozenset(ADAPTERS)


def adapter(extension, component):
    if extension not in ADAPTERS:
        raise ValueError("DOCX, XLSX, PPTX, HWPX 중 하나를 선택하세요.")
    return import_module(f"formats.{ADAPTERS[extension]}.{component}")
