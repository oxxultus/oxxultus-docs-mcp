from formats import adapter

"""Template edits are limited to selected XML nodes. Shared styles are copied on change."""

import zipfile
from collections import Counter

from core.data import rows_of
from core.files import norm, path_of, verify
from templates.patch import Package
from templates.tables import FIELD, blocked, candidates, cell_id, fill_labels, prepare


def fill(d, a):
    fields = {norm(k): v for k, v in a.get("fields", {}).items()}
    occurrences = Counter()
    used = set()
    original = candidates(d) if a.get("labels") else []
    for ident, (_, element, _, value) in list(d.targets.items()):
        if d.ext == ".xlsx" and element.find("{*}f") is not None:
            continue
        hits = [m for m in FIELD.finditer(value) if norm(m[1]) in fields]
        if not hits:
            continue
        if blocked(d, ident):
            raise ValueError("병합 또는 복합 셀을 보존했습니다. " + ident)
        for m in hits:
            occurrences[norm(m[1])] += 1
        if len(hits) == 1 and hits[0].span() == (0, len(value)):
            d.apply(dict(id=ident, value=fields[norm(hits[0][1])]))
        else:
            # Right-to-left edits keep original offsets valid even across styled text runs.
            for hit in reversed(hits):
                key = norm(hit[1])
                d.apply(dict(id=ident, span=hit.span(), value=fields[key]))
        used.add(ident)
    unused = set(fields) - set(occurrences)
    if unused:
        raise ValueError("양식에서 찾지 못한 키: " + ", ".join(sorted(unused)))
    fill_labels(d, a, used, original)
    matrix = a.get("table")
    if matrix:
        values = rows_of(matrix["data"])
        if matrix.get("skip_header"):
            values = values[1:]
        if not values:
            raise ValueError("머리글 이후 입력 행이 없습니다.")
        base, y, x = prepare(
            d, matrix["anchor"], len(values), len(values[0]), matrix.get("grow")
        )
        for i, row in enumerate(values):
            for j, val in enumerate(row):
                if val is None:
                    continue
                ident = cell_id(d, base, y + i, x + j)
                if d.ext != ".xlsx" and ident not in d.targets:
                    raise ValueError("양식의 표 범위를 벗어났습니다. " + ident)
                if blocked(d, ident) or ident in used:
                    raise ValueError("보호되거나 중복 지정된 셀입니다. " + ident)
                if (
                    ident in d.targets
                    and d.targets[ident][3].strip()
                    and not matrix.get("overwrite")
                ):
                    raise ValueError(
                        "기존 값을 보존했습니다. 덮어쓸 셀을 확인하세요. " + ident
                    )
                d.apply(dict(id=ident, value=val))
                used.add(ident)
    if not used:
        raise ValueError("채울 필드 또는 표 데이터를 지정하세요.")
    return dict(matches=dict(occurrences), edited=len(used))


def write(a, target):
    p = verify(path_of(a["path"]))
    if target.suffix != p.suffix.lower():
        raise ValueError("입출력 형식을 일치시키세요.")
    with zipfile.ZipFile(p) as z:
        d = Package(p, z)
        if "styles" in a:
            cache = {}
            style = adapter(d.ext, "style")
            for entry in a["styles"]:
                ident = norm(entry["id"])
                if ident not in d.targets:
                    raise ValueError("대상을 찾지 못했습니다. " + ident)
                part, el, nodes, _ = d.targets[ident]
                if not entry["font"]:
                    raise ValueError("서식 속성을 지정하세요.")
                if "family" in entry["font"] and d.ext != ".hwpx":
                    raise ValueError("글꼴 이름 지정은 HWPX에서만 지원합니다.")
                style.apply_font(d, el, nodes, entry["font"], cache)
                d.dirty.add(part)
            result = {"edited": len(a["styles"])}
        else:
            result = fill(d, a)
        d.save(target)
    return dict(result, changed_parts=sorted(d.dirty))
