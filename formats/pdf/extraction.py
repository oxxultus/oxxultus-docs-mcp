"""Portable, revision-bound PDF evidence. Never open paths embedded in JSON."""

import json
from functools import lru_cache

from core.files import digest, input_file

from .operations import as_pdf

SCHEMA = "oxxultus.pdf.extraction/1"


def save(a, target, data):
    if not a["output"].lower().endswith(".extraction.json"):
        raise ValueError("출력은 .extraction.json 파일을 사용하세요.")
    raw = json.dumps(data, ensure_ascii=False).encode("utf8")
    if len(raw) > 12_000_000:
        raise ValueError("작업 파일이 12MB를 초과합니다.")
    target.write_bytes(raw)
    return summary(data)


def summary(data):
    return dict(
        source_sha256=data["source_sha256"],
        pages=data["pages"],
        total=len(data["fields"]),
        submitted=len(data["proposals"]),
        missing=[k for k in data["fields"] if k not in data["proposals"]],
    )


def check_fields(fields):
    if (
        not isinstance(fields, list)
        or not 0 < len(fields) <= 500
        or not all(isinstance(k, str) and 0 < len(k.strip()) <= 128 for k in fields)
        or len(set(fields)) != len(fields)
    ):
        raise ValueError("서로 다른 필드 이름을 지정하세요.")


def create(a, target):
    check_fields(a["fields"])
    path = input_file(a["path"])
    pdf = as_pdf(path)
    return save(
        a,
        target,
        dict(
            schema=SCHEMA,
            fields=a["fields"],
            proposals={},
            source_sha256=digest(path),
            pages=len(pdf.pages),
        ),
    )


def check_proposal(v, pages):
    if (
        not isinstance(v, dict)
        or set(v) != {"page", "value", "quote"}
        or type(v["page"]) is not int
        or not 1 <= v["page"] <= pages
        or not all(
            isinstance(v[k], str) and v[k].strip() and len(v[k]) <= limit
            for k, limit in [("quote", 4000), ("value", 2000)]
        )
    ):
        raise ValueError("쪽 번호, 인용문, 추출값을 확인하세요.")


def load(a):
    workspace = input_file(a["workspace"])
    if (
        not workspace.name.lower().endswith(".extraction.json")
        or workspace.stat().st_size > 12_000_000
    ):
        raise ValueError("작업 파일을 확인하세요.")
    data = json.loads(workspace.read_text(encoding="utf8"))
    if (
        not isinstance(data, dict)
        or data.get("schema") != SCHEMA
        or not isinstance(data.get("proposals"), dict)
    ):
        raise ValueError("지원하지 않는 작업 파일입니다.")
    check_fields(data.get("fields"))
    path = input_file(a["path"])
    if data.get("source_sha256") != digest(path):
        raise ValueError("등록한 PDF와 원본이 다릅니다.")
    pdf = as_pdf(path)
    if data.get("pages") != len(pdf.pages) or not data["proposals"].keys() <= set(
        data["fields"]
    ):
        raise ValueError("작업 파일의 필드 또는 쪽이 맞지 않습니다.")
    for v in data["proposals"].values():
        check_proposal(v, len(pdf.pages))
    return data, pdf


def state(a):
    data, _ = load(a)
    return dict(summary(data), sha256=digest(input_file(a["workspace"])))


def read(a):
    data, _ = load(a)
    start = a.get("offset", 0)
    fields = data["fields"][start : start + a.get("limit", 50)]
    return dict(
        summary(data),
        items=[{"field": k, "proposal": data["proposals"].get(k)} for k in fields],
    )


def chunk(a):
    data, pdf = load(a)
    if a["page"] > len(pdf.pages):
        raise ValueError("쪽 번호를 확인하세요.")
    text = pdf.pages[a["page"] - 1].extract_text() or ""
    start = a.get("start", 0)
    return dict(
        source_sha256=data["source_sha256"],
        page=a["page"],
        start=start,
        total=len(text),
        text=text[start : start + a.get("length", 8000)],
    )


def submit(a, target):
    data, _ = load(a)
    entry = a["proposal"].copy()
    name = entry.pop("field")
    if name not in data["fields"] or (
        name in data["proposals"] and not a.get("replace")
    ):
        raise ValueError("필드 이름 또는 기존 추출값 교체 여부를 확인하세요.")
    check_proposal(entry, data["pages"])
    data["proposals"][name] = entry
    return save(a, target, data)


def evaluate(a, review=False):
    data, pdf = load(a)
    selected = a.get("fields", data["fields"])
    if set(selected) - set(data["fields"]):
        raise ValueError("등록되지 않은 필드입니다.")
    if review:
        start = a.get("offset", 0)
        selected = selected[start : start + a.get("limit", 50)]

    @lru_cache(maxsize=8)
    def text(page):
        return pdf.pages[page - 1].extract_text() or ""

    results = []
    for name in selected:
        entry = data["proposals"].get(name)
        if not entry:
            results.append(dict(field=name, verified=False, reason="missing"))
            continue
        body = text(entry["page"])
        quote = entry["quote"]
        pos = body.find(quote)
        result = dict(
            field=name,
            page=entry["page"],
            verified=pos >= 0 and entry["value"] in quote,
            offset=pos if pos >= 0 else None,
        )
        if review:
            result.update(
                entry,
                context=body[max(0, pos - 80) : pos + len(quote) + 80]
                if pos >= 0
                else None,
            )
        results.append(result)
    return dict(
        source_sha256=data["source_sha256"],
        total=len(data["fields"]),
        verified=bool(results) and all(r["verified"] for r in results),
        items=results,
    )


def verify_one(a):
    return evaluate(dict(a, fields=[a["field"]]))["items"][0]


def verify_batch(a):
    return evaluate(a)


def review(a):
    return evaluate(a, review=True)
