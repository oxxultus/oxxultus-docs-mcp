"""In-memory saved revisions shared across files in one viewer session."""

import hashlib
from collections import OrderedDict

from core.files import output

MAX_BYTES = 60 * 1024 * 1024
MAX_REVISIONS = 40


class History:
    # All operations run under Editor.lock. Revisions include the current file.
    def __init__(self):
        self.files = OrderedDict()

    def state(self, index):
        revisions, cursor = self.files.get(index, ([], 0))
        return dict(can_undo=cursor > 0, can_redo=cursor + 1 < len(revisions))

    def record(self, index, path, sha):
        revisions, cursor = self.files.get(index, ([], 0))
        if revisions and revisions[cursor][0] == sha:
            return
        try:
            size = path.stat().st_size
            if not 0 < size <= MAX_BYTES or path.is_symlink():
                self.files.pop(index, None)
                return

            del revisions[cursor + 1 :]
            self.files[index] = revisions, cursor
            self.files.move_to_end(index)
            # Reserve space before reading. Drop inactive files first, then
            # the oldest revisions of this file. Never bridge a missing save.
            count = sum(len(rows) for rows, _ in self.files.values())
            used = sum(len(blob) for rows, _ in self.files.values() for _, blob in rows)
            while count >= MAX_REVISIONS or used + size > MAX_BYTES:
                if len(self.files) > 1:
                    _, (removed, _) = self.files.popitem(last=False)
                    count -= len(removed)
                    used -= sum(len(blob) for _, blob in removed)
                    del removed
                else:
                    used -= len(revisions.pop(0)[1])
                    count -= 1
            with path.open("rb") as source:
                content = source.read(size)
            if len(content) != size or hashlib.sha256(content).hexdigest() != sha:
                self.files.pop(index, None)
                return
        except OSError:
            # Losing history must not turn an already committed save into a failure.
            self.files.pop(index, None)
            return
        revisions.append((sha, content))
        self.files[index] = revisions, len(revisions) - 1

    def restore(self, index, sha, phase, path):
        revisions, cursor = self.files.get(index, ([], 0))
        target = cursor + (-1 if phase == "undo" else 1)
        if not 0 <= target < len(revisions) or revisions[cursor][0] != sha:
            raise ValueError("이동할 저장 기록이 없습니다.")
        restored, content = revisions[target]
        with output(dict(output=str(path), expected_sha256=sha)) as tmp:
            tmp.write_bytes(content)
        self.files[index] = revisions, target
        self.files.move_to_end(index)
        return restored
