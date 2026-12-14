"""One JSON request on stdin. Document handlers do not import this entry point."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "python")]
from core.files import digest, input_file, output, path_of
from core.registry import resolve


def invoke(name, a):
    readonly, handler = resolve(name)
    if a.get("source_sha256") and digest(input_file(a["path"])) != a["source_sha256"]:
        raise ValueError("원본이 변경되었습니다. 위치와 값을 다시 확인하세요.")
    if readonly:
        return handler(a)
    out = path_of(a["output"])
    with output(a) as tmp:
        result = handler(a, tmp)
    return dict(result, path=str(out), sha256=digest(out), bytes=out.stat().st_size)


if __name__ == "__main__":
    try:
        a = json.load(sys.stdin)
        result = invoke(sys.argv[1], a)
        print(json.dumps(result, default=str, ensure_ascii=False, allow_nan=False))
    except Exception as e:
        print(str(e)[:600] or type(e).__name__, file=sys.stderr)
        sys.exit(1)
