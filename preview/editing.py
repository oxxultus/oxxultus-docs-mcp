"""Only the MCP writer can grant a specific saved revision to a sidebar."""

import json
import secrets
import threading
import time
from zipfile import BadZipFile

from core.files import digest, verify
from document import invoke
from formats import FORMATS
from preview.history import History
from preview.drafts import compose


def text(value):
    if (
        not isinstance(value, str)
        or len(value) > 32767
        or any(ord(c) < 32 and c not in "\t\n\r" for c in value)
    ):
        raise ValueError("문단 또는 셀 하나에 들어갈 텍스트를 입력하세요.")
    value.encode("utf-8")
    return value


class Editor:
    def __init__(self, paths, secret):
        self.paths = paths
        self.secret = secret
        self.owned = {}
        self.history = History()
        self.new_files = {
            i
            for i, p in enumerate(paths)
            if not p.exists() and p.suffix.lower() in FORMATS
        }
        self.lock = threading.RLock()
        self.events = threading.Condition()
        self.draft = None
        self.serial = 0
        self.saved = None

    def publish(self, draft, saved=None):
        with self.events:
            self.draft = draft
            self.saved = saved
            self.serial += 1
            self.events.notify_all()

    def expire(self):
        if self.draft is None:
            return
        with self.lock:
            if self.draft and time.monotonic() - self.draft["updated"] > 300:
                self.publish(None)

    def events_to(self, handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        serial = -1
        try:
            while True:
                with self.events:
                    self.events.wait_for(lambda: serial != self.serial, 10)
                    if serial == self.serial:
                        packet = b": alive\n\n"
                    else:
                        serial = self.serial
                        d = self.draft
                        snapshot = (
                            {k: d[k] for k in ("file", "id", "text")} if d else None
                        )
                        if self.saved is not None:
                            snapshot = {"saved": self.saved}
                        packet = (
                            "data: " + json.dumps(snapshot, ensure_ascii=False) + "\n\n"
                        ).encode()
                handler.wfile.write(packet)
                handler.wfile.flush()
        except (OSError, ValueError):
            return

    def current(self, index):
        if type(index) is not int or not 0 <= index < len(self.paths):
            raise ValueError("작업본 번호가 잘못되었습니다.")
        path = self.paths[index]
        if path.suffix.lower() not in FORMATS or path.is_symlink():
            raise ValueError("이 파일은 읽기 전용입니다.")
        return path

    def check(self, index, sha):
        path = self.current(index)
        if not sha or self.owned.get(index) != sha or digest(verify(path)) != sha:
            raise ValueError(
                "파일이 변경되었습니다. 입력한 내용을 복사하고 최신 작업본을 다시 확인하세요."
            )
        return str(path)

    def history_state(self, index):
        with self.lock:
            if index not in self.owned or (self.draft and self.draft["file"] == index):
                return dict(can_undo=False, can_redo=False)
            return self.history.state(index)

    def record(self, index, sha):
        self.owned[index] = sha
        self.history.record(index, self.paths[index], sha)

    def save(self, index, sha, ident, before, value):
        path = self.check(index, sha)
        if not isinstance(ident, str) or not ident or len(ident) > 2048:
            raise ValueError("수정할 항목을 선택하세요.")
        content = text(value)
        if path.lower().endswith(".xlsx"):
            from formats.excel.cells import edited_value

            content = edited_value(path, ident, content)
        result = invoke(
            "edit_document",
            dict(
                path=path,
                output=path,
                expected_sha256=sha,
                source_sha256=sha,
                changes=[dict(id=ident, before=text(before), value=content)],
            ),
        )
        self.record(index, result["sha256"])
        return {"sha256": result["sha256"], "edited": 1}

    def request(self, data, trusted):
        with self.lock:
            index = data["file"]
            path = self.current(index)
            phase = data["phase"]
            if phase in ("undo", "redo"):
                self.check(index, data["sha"])
                if self.draft and self.draft["file"] == index:
                    raise ValueError("AI 작성이 끝난 뒤 저장 기록을 변경하세요.")
                sha = self.history.restore(index, data["sha"], phase, path)
                self.owned[index] = sha
                return dict(sha256=sha, **self.history.state(index))
            if not trusted:
                source = self.check(index, data["sha"])
                if phase == "fields":
                    offset = data.get("offset", 0)
                    if type(offset) is not int or not 0 <= offset <= 1000000:
                        raise ValueError("목록 범위를 확인하세요.")
                    return invoke(
                        "inspect_document",
                        dict(
                            path=source,
                            query=text(data.get("query", ""))[:200],
                            offset=offset,
                            limit=60,
                            source_sha256=data["sha"],
                        ),
                    )
                if phase == "save":
                    if self.draft and self.draft["file"] == index:
                        raise ValueError(
                            "AI 작성이 끝난 뒤 저장하세요. 입력한 내용은 유지됩니다."
                        )
                    return self.save(
                        index, data["sha"], data["id"], data["before"], data["value"]
                    )
                raise ValueError("잘못된 편집 요청입니다.")
            if phase == "version":
                return {"sha": self.owned.get(index)}
            if phase == "grant":
                if digest(verify(path)) != data["sha"]:
                    raise ValueError("최신 작업본이 아닙니다.")
                self.record(index, data["sha"])
                if (
                    self.draft
                    and self.draft["file"] == index
                    and self.draft["sha"] != data["sha"]
                ):
                    self.publish(
                        None, saved=index if self.draft["sha"] is None else None
                    )
                return {"ok": True}
            draft = self.draft
            if phase == "draft":
                if (
                    draft
                    or index not in self.new_files
                    or index in self.owned
                    or path.exists()
                ):
                    raise ValueError(
                        "처음 여는 새 문서에서만 초안을 시작할 수 있습니다."
                    )
                draft = dict(
                    file=index,
                    id=text(data.get("id", "새 문서 작성")),
                    sha=None,
                    text=text(data.get("text", "")),
                    stream_id=secrets.token_hex(12),
                    sequence=0,
                )
            elif phase == "start":
                if draft:
                    raise ValueError("다른 작성 작업을 먼저 완료하거나 취소하세요.")
                sha = data["expected_sha256"]
                source = self.check(index, sha)
                ident = text(data["id"])
                items = invoke(
                    "inspect_document",
                    dict(path=source, query=ident, limit=500, source_sha256=sha),
                )["items"]
                item = next((item for item in items if item["id"] == ident), None)
                if item is None:
                    raise ValueError("수정할 항목을 찾을 수 없습니다.")
                draft = dict(
                    file=index,
                    id=ident,
                    sha=sha,
                    before=item["text"],
                    text="",
                    stream_id=secrets.token_hex(12),
                    sequence=0,
                )
            elif (
                not draft
                or draft["file"] != index
                or draft["stream_id"] != data.get("stream_id")
            ):
                raise ValueError("활성 작성 작업이 아닙니다.")
            elif phase == "cancel":
                self.publish(None)
                return {"cancelled": True}
            elif (
                type(data.get("sequence")) is not int
                or data["sequence"] != draft["sequence"]
            ):
                raise ValueError(
                    "수신 순서가 다릅니다. 마지막 응답의 sequence를 확인하세요."
                )
            elif phase == "append":
                delta = text(data["text"])
                if draft["sha"] is None:
                    if path.exists() or index in self.owned:
                        raise ValueError(
                            "파일이 생성되었습니다. 작업본을 다시 확인하세요."
                        )
                    draft = dict(draft, id=text(data.get("id", draft["id"])))
                if not delta and (draft["sha"] is not None or "id" not in data):
                    raise ValueError("추가할 텍스트가 없습니다.")
                draft = dict(
                    draft,
                    text=text(draft["text"] + delta),
                    sequence=draft["sequence"] + 1,
                )
            elif phase == "create" and draft["sha"] is None:
                if index in self.owned or path.exists():
                    raise ValueError("새 작업본 경로가 필요합니다.")
                result = invoke("create_document", compose(draft["text"], path))
                self.record(index, result["sha256"])
                self.publish(None, saved=index)
                return result
            elif phase == "commit" and draft["sha"] and draft["sequence"]:
                result = self.save(
                    index, draft["sha"], draft["id"], draft["before"], draft["text"]
                )
                self.publish(None)
                return result
            else:
                raise ValueError("추가할 문구 또는 작업 단계를 확인하세요.")
            draft["updated"] = time.monotonic()
            self.publish(draft)
            return {k: draft[k] for k in ("stream_id", "sequence")}

    def post(self, handler, trusted):
        if trusted:
            if not secrets.compare_digest(
                self.secret, handler.headers.get("X-Doc-Writer", "")
            ):
                return handler.send_error(403)
        elif handler.headers.get("X-Preview") != "edit":
            return handler.send_error(403)
        try:
            n = int(handler.headers.get("Content-Length", 0))
            if not 0 < n <= 512 * 1024:
                raise ValueError("요청 크기를 확인하세요.")
            result = self.request(json.loads(handler.rfile.read(n)), trusted)
        except ValueError as exc:
            result = {"error": str(exc)[:300]}
        except (KeyError, TypeError, IndexError, OSError, BadZipFile):
            result = {"error": "작업본과 입력 항목을 다시 확인하세요."}
        handler.send("application/json", json.dumps(result).encode())
