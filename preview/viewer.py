"""Local viewer with optional session-owned edits. No file names are accepted over HTTP."""

import base64
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent), str(ROOT.parent / "python")]
from core.files import NODE, path_of, verify
from core.files import ROOT as PROJECT
from core.rendering import office_pdf, run
from formats.hangul.conversion import hangul
from preview.editing import Editor
from preview.browser import Browser

EXTS = {".docx", ".xlsx", ".hwpx", ".hwp", ".pptx", ".pdf"}
BASE = "/" + secrets.token_urlsafe(24) + "/"
LIMIT = 100 * 1024 * 1024
MAX_PAGES = 150
PATHS = []
DOCS = []
lock = threading.Lock()
last_seen = time.monotonic()
revision = 0
OFFICE = {".docx", ".pptx", ".xlsx"}
has_office = (PROJECT / "runtime/native/office").is_dir()
printing = threading.Semaphore(1)
direct_hashes = {}


def signature(path):
    try:
        st = path.lstat()
        return st.st_mtime_ns, st.st_size, st.st_ino, st.st_mode
    except OSError:
        return None


def snapshot(path, work):
    local = work / ("current" + path.suffix.lower())
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or path.is_symlink():
        raise ValueError("일반 파일만 열 수 있습니다.")
    fd = os.open(
        path,
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0),
    )
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        if (
            not os.path.samestat(before, st)
            or not stat.S_ISREG(st.st_mode)
            or st.st_size > LIMIT
        ):
            raise ValueError("일반 파일 100MB 이하만 지원합니다.")
        data = f.read(LIMIT + 1)
    if not data or len(data) > LIMIT:
        raise ValueError("파일 저장을 기다리는 중입니다.")
    local.write_bytes(data)
    return local


def pages(local, work, direct=False):
    verify(local)
    if direct or local.suffix in (".hwp", ".hwpx"):
        if direct:
            run(NODE, ROOT / "office.mjs", local, work)
        else:
            hangul(local, "render", work)
        for path in sorted(work.glob("page-*.png")):
            with Image.open(path) as img:
                size = img.size
            yield *size, "image/png", path.read_bytes()
        return
    import pypdfium2 as pdf

    source = local if local.suffix == ".pdf" else office_pdf(local, work)
    with pdf.PdfDocument(source) as doc:
        if len(doc) > MAX_PAGES:
            raise ValueError("최대 150쪽까지 표시합니다.")
        for page in doc:
            image = page.render(scale=min(2, 1600 / max(page.get_size()))).to_pil()
            data = BytesIO()
            image.save(data, format="PNG")
            yield *image.size, "image/png", data.getvalue()
            page.close()


selection = None


def render(index, stamp, mode):
    global revision
    with tempfile.TemporaryDirectory(prefix="t3-read-") as folder:
        work = Path(folder)
        local = snapshot(PATHS[index], work)
        source_sha = hashlib.sha256(local.read_bytes()).hexdigest()
        parts = []
        size = 0
        for w, h, mime, body in pages(local, work, mode == "direct"):
            size += len(body)
            if size > 200 * 1024 * 1024:
                raise ValueError("미리보기 크기가 200MB를 넘습니다.")
            parts.append((w, h, hashlib.sha256(body).hexdigest()[:20], mime, body))
        if not parts:
            raise RuntimeError("empty")
    with lock:
        if signature(PATHS[index]) != stamp:
            return
        d = DOCS[index]
        if browser and index in browser.enabled and index in editor.owned:
            return
        # Preserve a selected region until the next edit.
        if (
            mode == "print"
            and selection
            and selection[0] == index
            and selection[4] == source_sha
        ):
            return
        previous = [part[2] for part in d["pages"]]
        current = [part[2] for part in parts]
        # Compare consecutive edits in the same layout, never canvas against PDF.
        before = previous
        if mode == "direct":
            before = direct_hashes.get(index, [])
            direct_hashes[index] = current
        changed = [
            i + 1 for i, h in enumerate(current) if i >= len(before) or h != before[i]
        ]
        if previous != current or d.get("source_sha") != source_sha:
            revision += 1
            d.update(
                pages=parts,
                revision=revision,
                changed=changed,
                updated=int(time.time() * 1000),
            )
        d.update(
            state="ready", mode=mode, message="", source_sha=source_sha, stamp=stamp
        )


def print_layout(index, stamp):
    try:
        if signature(PATHS[index]) == stamp:
            render(index, stamp, "print")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        # Keep the direct preview, with an explicit indication that print layout failed.
        with lock:
            if DOCS[index].get("stamp") == stamp:
                DOCS[index]["message"] = (
                    "인쇄 배치를 표시할 수 없어 빠른 보기를 유지합니다."
                )
    finally:
        printing.release()


def watch():
    global revision
    seen = [None] * len(PATHS)
    due = [0.0] * len(PATHS)
    refine = [0.0] * len(PATHS)
    attempts = [0] * len(PATHS)
    while time.monotonic() - last_seen < 1200:
        if editor:
            editor.expire()
        for i, path in enumerate(PATHS):
            sig = signature(path)
            owned = editor.owned.get(i) if browser and i in browser.enabled else None
            change = (sig, owned)
            if seen[i] != change:
                chosen = browser.selection if browser else None
                if chosen and chosen[0] == i and chosen[1] != owned:
                    browser.selection = None
                seen[i] = change
                attempts[i] = 0
                refine[i] = 0
                due[i] = time.monotonic() + 0.09
                with lock:
                    DOCS[i]["state"] = "working" if sig else "waiting"
            if sig and due[i] and time.monotonic() >= due[i]:
                due[i] = 0
                office = path.suffix.lower() in OFFICE
                try:
                    if owned:
                        with tempfile.TemporaryDirectory(prefix="oxx-check-") as folder:
                            local = snapshot(path, Path(folder))
                            if hashlib.sha256(local.read_bytes()).hexdigest() != owned:
                                raise ValueError(
                                    "외부 변경이 감지되었습니다. 원본을 다시 확인하세요."
                                )
                        with lock:
                            if signature(path) == sig and editor.owned.get(i) == owned:
                                revision += 1
                                DOCS[i].update(
                                    state="ready",
                                    mode="browser",
                                    stamp=sig,
                                    pages=[],
                                    changed=[],
                                    revision=revision,
                                    source_sha=owned,
                                    message="",
                                    updated=int(time.time() * 1000),
                                )
                    elif office and live:
                        try:
                            render(i, sig, "direct")
                            if has_office:
                                refine[i] = time.monotonic() + 1.6
                        except Exception:
                            if not has_office:
                                raise
                            render(i, sig, "print")
                    else:
                        render(i, sig, "print" if office else "native")
                except Exception as e:
                    if signature(path) != sig:
                        continue
                    with lock:
                        DOCS[i].update(
                            state="error",
                            message=str(e)
                            if type(e) is ValueError
                            else "완전한 파일이 저장되면 다시 표시합니다.",
                        )
                    if attempts[i] < 2:
                        attempts[i] += 1
                        due[i] = time.monotonic() + attempts[i] * 1.25
            if (
                refine[i]
                and time.monotonic() >= refine[i]
                and printing.acquire(blocking=False)
            ):
                refine[i] = 0
                threading.Thread(
                    target=print_layout, args=(i, sig), daemon=True
                ).start()
        time.sleep(0.08 if live else 0.25)
    server.shutdown()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, mime, data):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        policy = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; base-uri 'none'; object-src 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data: blob:; frame-ancestors 'none'"
        self.send_header("Content-Security-Policy", policy)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        global last_seen
        if not self.path.startswith(BASE):
            return self.send_error(404)
        key = self.path[len(BASE) :]
        if key == "events" and editor:
            return editor.events_to(self)
        if browser and key in (
            "docx_parser_bg.wasm",
            "pptx_parser_bg.wasm",
            "xlsx_parser_bg.wasm",
        ):
            return self.send(
                "application/wasm",
                (PROJECT / "node_modules/@silurus/ooxml/dist" / key).read_bytes(),
            )
        if browser and key == "rhwp_bg.wasm":
            return self.send(
                "application/wasm",
                (PROJECT / "node_modules/@rhwp/core/rhwp_bg.wasm").read_bytes(),
            )
        if browser and key in ("hangul.js", "word.js", "powerpoint.js", "excel.js"):
            return self.send(
                "text/javascript; charset=utf-8", (ROOT / "dist" / key).read_bytes()
            )
        if key in ("", "app.js", "editor.js", "workspace.js", "style.css"):
            name = key or "index.html"
            mime = {
                "index.html": "text/html; charset=utf-8",
                "workspace.js": "text/javascript; charset=utf-8",
                "app.js": "text/javascript; charset=utf-8",
                "editor.js": "text/javascript; charset=utf-8",
                "style.css": "text/css",
            }[name]
            return self.send(mime, (ROOT / name).read_bytes())
        if key == "selection":
            if browser and (target := browser.target()):
                return self.send("application/json", json.dumps(target).encode())
            with lock:
                item = selection
                if item is None:
                    return self.send("application/json", b"{}")
                fi, pi, rev, box, selected_sha = item
                d = DOCS[fi]
                if (
                    d["state"] != "ready"
                    or selected_sha != d.get("source_sha")
                    or pi >= len(d["pages"])
                    or d["pages"][pi][2] != rev
                ):
                    return self.send("application/json", b"{}")
                body = d["pages"][pi][4]
                source_sha = d["source_sha"]
                stamp = d["stamp"]
            candidates = []
            if signature(PATHS[fi]) != stamp:
                return self.send("application/json", b"{}")
            if PATHS[fi].suffix.lower() == ".pptx":
                from formats.powerpoint.layout import pick

                try:
                    with tempfile.TemporaryDirectory(prefix="oxx-select-") as folder:
                        local = snapshot(PATHS[fi], Path(folder))
                        candidates = pick(local, pi + 1, box, source_sha)
                except Exception:
                    return self.send("application/json", b"{}")
            with Image.open(BytesIO(body)) as im:
                bounds = [round(n * size) for n, size in zip(box, im.size * 2)]
                crop = im.crop(bounds)
                buf = BytesIO()
                crop.save(buf, format="PNG")
            return self.send(
                "application/json",
                json.dumps(
                    dict(
                        file=fi,
                        source_sha256=source_sha,
                        candidates=candidates,
                        page=pi + 1,
                        box=box,
                        image=base64.b64encode(buf.getvalue()).decode(),
                    )
                ).encode(),
            )
        if key == "state":
            last_seen = time.monotonic()
            with lock:
                docs = [
                    dict(
                        {
                            k: v
                            for k, v in d.items()
                            if k not in ("stamp", "source_sha", "pages")
                        },
                        history=editor.history_state(i) if editor else None,
                        can_draft=bool(
                            editor and i in editor.new_files and i not in editor.owned
                        ),
                        edit_sha=editor.owned.get(i)
                        if editor
                        and d["state"] == "ready"
                        and d.get("source_sha") == editor.owned.get(i)
                        else None,
                        pages=[p[:3] for p in d["pages"]],
                    )
                    for i, d in enumerate(DOCS)
                ]
            return self.send(
                "application/json",
                json.dumps(dict(files=docs, initial=initial)).encode(),
            )
        m = re.fullmatch(r"page/(\d)/(\d{1,3})/([0-9a-f]{20})", key)
        if m:
            try:
                with lock:
                    p = DOCS[int(m[1])]["pages"][int(m[2])]
                if p[2] == m[3]:
                    return self.send(p[3], p[4])
            except IndexError:
                pass
        self.send_error(404)

    def do_POST(self):
        global selection
        if browser and self.path.startswith(BASE):
            action = self.path[len(BASE) :]
            if action in ("source", "fields", "target", "mode", "proof"):
                return browser.post(self, action)
        if editor and self.path in (BASE + "edit", BASE + "writer"):
            return editor.post(self, self.path == BASE + "writer")
        if self.path == BASE + "select" and self.headers.get("X-Preview") == "select":
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n <= 1024:
                    raise ValueError()
                data = json.loads(self.rfile.read(n))
                if data is None:
                    with lock:
                        selection = None
                else:
                    m = re.fullmatch(r"([0-7])/(\d{1,3})/([0-9a-f]{20})", data["key"])
                    if not m:
                        raise ValueError()
                    fi, pi, rev = int(m[1]), int(m[2]), m[3]
                    box = data["box"]
                    x, y, u, v = box
                    if not (0 <= x < u <= 1 and 0 <= y < v <= 1):
                        raise ValueError()
                    with lock:
                        if DOCS[fi]["state"] != "ready" or signature(PATHS[fi]) != DOCS[
                            fi
                        ].get("stamp"):
                            raise ValueError()
                        page = DOCS[fi]["pages"][pi]
                        if (
                            page[2] != rev
                            or (u - x) * page[0] < 2
                            or (v - y) * page[1] < 2
                        ):
                            raise ValueError()
                        selection = (fi, pi, rev, box, DOCS[fi].get("source_sha"))
                return self.send("text/plain", b"ok")
            except (ValueError, IndexError, TypeError, KeyError):
                return self.send_error(400)
        if self.path != BASE + "close" or self.headers.get("X-Preview") != "stop":
            return self.send_error(404)
        self.send("text/plain", b"ok")
        threading.Thread(target=server.shutdown, daemon=True).start()


def start():
    global server, initial, live, editor, browser
    args = json.load(sys.stdin)
    live = args.get("live") is True
    files = args.get("files", [])
    if not isinstance(files, list) or not 1 <= len(files) <= 8:
        raise ValueError("문서 1~8개를 지정하세요.")
    initial = max(1, int(args.get("page", 1)))
    for f in files:
        path = path_of(f)
        if (
            not path.is_absolute()
            or path.suffix.lower() not in EXTS
            or path.is_symlink()
            or not path.parent.is_dir()
        ):
            raise ValueError(
                "기존 폴더의 DOCX, XLSX, PPTX, HWPX, HWP, PDF 절대 경로를 지정하세요."
            )
        PATHS.append(path)
        DOCS.append(
            dict(
                name=path.name,
                kind=path.suffix[1:].lower(),
                newFile=not path.exists(),
                pages=[],
                state="waiting",
                updated=0,
                revision=0,
                changed=[],
                message="",
            )
        )
    editor = Editor(PATHS, args["secret"]) if live and args.get("secret") else None
    browser = Browser(editor, snapshot) if editor else None
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    print(
        json.dumps(dict(kind="environment-port", port=server.server_port, path=BASE)),
        flush=True,
    )
    sys.stdout.close()
    threading.Thread(target=watch, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    try:
        start()
    except Exception as e:
        if not sys.stdout.closed:
            print(json.dumps({"error": str(e)}), flush=True)
