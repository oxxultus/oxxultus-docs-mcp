"""Check both halves of the MCP registry, including adapters loaded on demand."""

import ast
import inspect
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "python")]
from core.registry import TOOLS, resolve
from formats import FORMATS, adapter

# A format may use shared helpers, but never another format's private adapter.
for path in (root / "formats").glob("*/*.py"):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
        if isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        elif isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        else:
            continue
        for module in modules:
            assert module != "document", path
            if module.startswith("formats."):
                assert module.split(".")[1] == path.parent.name, (path, module)

contracts = {}
for name in TOOLS:
    readonly, fn = resolve(name)
    inspect.signature(fn).bind(*([{}] if readonly else [{}, None]))
    contracts[name] = readonly
for ext in FORMATS:
    writer = adapter(ext, "write")
    inspect.signature(writer.create).bind(*[None] * 4)
    inspect.signature(writer.insert_image).bind(*[None] * 6)
    inspect.signature(adapter(ext, "style").apply_font).bind(*[None] * 5)
    if ext in {".xlsx", ".pptx"}:
        inspect.signature(writer.insert_chart).bind(*[None] * 5)
print(json.dumps(contracts))
