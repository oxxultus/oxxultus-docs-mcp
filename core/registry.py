"""Only registered handlers can be called. Load heavy libraries on first use."""

from importlib import import_module

import core
import templates
from formats import excel, hangul, pdf, powerpoint, word


def registry():
    tools = {}
    for package in (core, templates, word, excel, powerpoint, hangul, pdf):
        for readonly, group in ((True, package.READERS), (False, package.WRITERS)):
            for name, handler in group.items():
                if name in tools:
                    raise RuntimeError(f"Duplicate tool: {name}")
                tools[name] = (readonly, package.__name__ + "." + handler)
    return tools


TOOLS = registry()


def resolve(name):
    readonly, handler = TOOLS[name]
    module, attr = handler.rsplit(".", 1)
    return readonly, getattr(import_module(module), attr)
