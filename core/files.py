import hashlib
import os
import sys
import tempfile
import unicodedata
import zipfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
NODE = ROOT / "runtime/bin" / ("node.exe" if WINDOWS else "node")
PYTHON = Path(sys.executable)
from formats import FORMATS


def path_of(value):
    p = Path(value)
    if WINDOWS and (len(p.drive) != 2 or ":" in str(p)[2:] or p.is_reserved()):
        raise ValueError("로컬 드라이브의 파일을 지정하세요.")
    if not p.is_absolute() or p.is_symlink() or not p.parent.is_dir():
        raise ValueError(
            "기존 폴더 안의 절대 경로를 사용하세요. 심볼릭 링크는 지원하지 않습니다."
        )
    return p.parent.resolve() / p.name


def verify(p):
    if not p.is_file() or p.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("100 MB 이하 일반 파일을 지정하세요.")
    if p.suffix.lower() in FORMATS:
        with zipfile.ZipFile(p) as z:
            if (
                len(z.infolist()) > 10000
                or sum(i.file_size for i in z.infolist()) > 400 * 1024 * 1024
            ):
                raise ValueError("압축 해제 한도 초과")
    return p


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def norm(s):
    return unicodedata.normalize("NFC", str(s))


def input_file(value):
    return verify(path_of(value))


def source(a):
    return input_file(a["path"])


def expect(target, suffix):
    if target.suffix != suffix:
        raise ValueError(f"{suffix} 출력 경로가 필요합니다.")


def check_input(a, target, extensions):
    p = verify(path_of(a["path"]))
    if p.suffix.lower() not in extensions or target.suffix != p.suffix.lower():
        raise ValueError("지원되는 원본과 같은 형식으로 저장하세요.")
    return p


@contextmanager
def write_lock():
    cache = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        if WINDOWS
        else Path.home() / "Library/Caches"
    ) / "oxxultus-docs"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (cache / ".write.lock").open("a+b") as lock:
        if WINDOWS:
            import msvcrt

            if not lock.tell():
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if WINDOWS:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


@contextmanager
def output(args):

    out = path_of(args["output"])
    expected = args.get("expected_sha256")
    if out.suffix.lower() not in FORMATS | {
        ".pdf",
        ".hwp",
        ".md",
        ".json",
        ".csv",
        ".zip",
    }:
        raise ValueError("지원하지 않는 출력 형식입니다.")

    def check():
        if out.is_symlink():
            raise ValueError("링크 대상에 저장할 수 없습니다.")
        if out.exists():
            if not expected or digest(out) != expected:
                raise ValueError(
                    "기존 파일 또는 변경된 작업본입니다. 새 경로를 쓰거나 최신 상태를 확인하세요."
                )
        elif expected:
            raise ValueError("작업본이 삭제되었습니다.")

    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".oxx-write-") as folder:
        tmp = Path(folder) / ("document" + out.suffix.lower())
        check()
        yield tmp
        verify(tmp)
        if tmp.stat().st_size == 0:
            raise ValueError("빈 파일은 저장하지 않습니다.")
        if tmp.suffix in FORMATS:
            with zipfile.ZipFile(tmp) as z:
                if z.testzip():
                    raise ValueError("문서 무결성 검사 실패")
        with write_lock():
            check()
            try:
                if expected:
                    os.replace(tmp, out)
                elif WINDOWS:
                    # Windows rename fails if another app created the destination first.
                    os.rename(tmp, out)
                else:
                    os.link(tmp, out)
            except PermissionError as e:
                raise ValueError(
                    "저장할 수 없습니다. 파일을 사용 중인 앱을 닫거나 새 경로를 지정하세요."
                ) from e
