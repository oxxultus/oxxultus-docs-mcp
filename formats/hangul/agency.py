"""Portable style references. Never persist document bodies or filled values."""

import json
from collections import Counter

from core.files import source

from .fields import _fields, _open, _style

SCHEMA = "oxxultus.hwpx.agency/1"


def build(a, target):
    if not a["output"].lower().endswith(".agency.json"):
        raise ValueError("기관 양식은 .agency.json 경로에 저장하세요.")
    samples = []
    field_counts = Counter()
    roles = set()
    for example in a["examples"]:
        doc = _open(example["path"])
        names = {entry["name"] for entry in _fields(doc) if entry["name"]}
        field_counts.update(names)
        for item in example["styles"]:
            role = item["role"]
            if role in roles:
                raise ValueError("스타일 용도가 중복됩니다. " + role)
            roles.add(role)
            samples.append(dict(role=role, **_style(doc, item["phrase"])))
    count = len(a["examples"])
    common = sorted(k for k, v in field_counts.items() if v == count)
    pack = dict(
        schema=SCHEMA,
        agency=a["agency"],
        documents=count,
        common_fields=common,
        styles=samples,
        rules=a.get("rules", []),
    )
    raw = json.dumps(pack, ensure_ascii=False, indent=2).encode("utf8")
    if len(raw) > 1_000_000:
        raise ValueError("기관 양식의 크기는 1MB 이하여야 합니다.")
    target.write_bytes(raw)
    return dict(documents=count, styles=len(samples), common_fields=common)


def info(a):
    path = source(a)
    if (
        not path.name.lower().endswith(".agency.json")
        or path.stat().st_size > 1_000_000
    ):
        raise ValueError("기관 양식 파일을 확인하세요.")
    pack = json.loads(path.read_text(encoding="utf8"))
    if (
        not isinstance(pack, dict)
        or pack.get("schema") != SCHEMA
        or not isinstance(pack.get("agency"), str)
        or type(pack.get("documents")) is not int
        or not isinstance(pack.get("styles"), list)
        or not all(
            isinstance(s, dict)
            and isinstance(s.get("role"), str)
            and isinstance(s.get("character"), dict)
            for s in pack["styles"]
        )
        or any(
            not isinstance(pack.get(k), list)
            or not all(isinstance(v, str) for v in pack[k])
            for k in ["rules", "common_fields"]
        )
    ):
        raise ValueError("지원하지 않는 기관 양식입니다.")
    return pack


def guide(a):
    pack = info(a)
    terms = a.get("role")
    styles = [s for s in pack["styles"] if not terms or s["role"] == terms]
    if terms and not styles:
        raise ValueError("등록되지 않은 스타일 용도입니다.")
    result = dict(
        agency=pack["agency"],
        styles=styles,
        declared_rules=pack["rules"],
        common_fields=pack["common_fields"],
    )
    if a.get("document"):
        fields = list(_fields(_open(a["document"])))
        names = {f["name"] for f in fields}
        result["absent_fields"] = [
            name for name in pack["common_fields"] if name not in names
        ]
        result["empty_fields"] = sorted(
            {f["name"] for f in fields if f["name"] and not f["value"]}
        )
    return result
