"""T3-only editor routes. Requests use file slots, never paths from the client."""

import hashlib
import json
import tempfile
import zipfile
from pathlib import Path

from document import invoke
from preview.drafts import compose
from templates.patch import Package


class Browser:
    def __init__(self, editor, snapshot):
        self.editor = editor
        self.snapshot = snapshot
        self.enabled = set()
        self.selection = None

    def target(self):
        current = self.selection
        if not current:
            return None
        file, sha, page, item = current
        try:
            self.editor.check(file, sha)
        except (OSError, ValueError):
            return None
        return dict(file=file, source_sha256=sha, page=page, target=item)

    def post(self, handler, action):
        if handler.headers.get("X-Preview") != "editor":
            return handler.send_error(403)
        try:
            n = int(handler.headers.get("Content-Length", 0))
            if not 0 < n <= 16384:
                return handler.send_error(400)
            data = json.loads(handler.rfile.read(n))
            i = data["file"]
            path = self.editor.current(i)
            if action == "mode":
                if data["enabled"] is True:
                    self.enabled.add(i)
                else:
                    self.enabled.discard(i)
                self.selection = None
                return handler.send("application/json", b"{}")
            if action == "proof":
                with self.editor.lock:
                    d = self.editor.draft
                    if not d or d["file"] != i or d["sha"] is not None:
                        raise ValueError()
                    text = d["text"]
                with tempfile.TemporaryDirectory(prefix="oxx-proof-") as folder:
                    tmp = Path(folder) / ("draft" + path.suffix.lower())
                    invoke("create_document", compose(text, tmp))
                    return handler.send("application/octet-stream", tmp.read_bytes())
            sha = data["sha"]
            self.editor.check(i, sha)
            if action == "source":
                with tempfile.TemporaryDirectory(prefix="oxx-browser-") as folder:
                    raw = self.snapshot(path, Path(folder)).read_bytes()
                if hashlib.sha256(raw).hexdigest() != sha:
                    raise ValueError()
                return handler.send("application/octet-stream", raw)
            if action == "target" and data.get("id") is None:
                self.selection = None
                return handler.send("application/json", b"{}")
            ident = data["id"] if action == "target" else ""
            if not isinstance(ident, str) or len(ident) > 2048:
                raise ValueError()
            # Build the id map once per request. A truncated search result can
            # misidentify a repeated paragraph as unique on a later page.
            with tempfile.TemporaryDirectory(prefix="oxx-items-") as folder:
                local = self.snapshot(path, Path(folder))
                if hashlib.sha256(local.read_bytes()).hexdigest() != sha:
                    raise ValueError()
                with zipfile.ZipFile(local) as archive:
                    targets = Package(local, archive).targets
                    if action == "target":
                        item = {"id": ident, "text": targets[ident][3]}
                        page = data["page"]
                        if type(page) != int or not 1 <= page <= 150:
                            raise ValueError()
                        self.selection = (i, sha, page, item)
                        result = {"target": item}
                    else:
                        items = []
                        if (
                            len(targets) <= 20000
                            and sum(len(x[3]) for x in targets.values()) <= 4000000
                        ):
                            items = [dict(id=k, text=v[3]) for k, v in targets.items()]
                        result = {"items": items}
            return handler.send(
                "application/json", json.dumps(result, ensure_ascii=False).encode()
            )
        except (ValueError, KeyError, IndexError, TypeError, OSError, StopIteration):
            return handler.send_error(409)
