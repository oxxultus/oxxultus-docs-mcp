"""Native HWPX operations. Publication and source checks belong to the caller."""

from io import BytesIO

from hwpx import HwpxDocument
from lxml.etree import iterwalk
from PIL import Image

from core.files import path_of, verify


def _open(path):
    source = verify(path_of(path))
    if source.suffix.lower() != ".hwpx":
        raise ValueError("HWPX 파일을 지정하세요.")
    return HwpxDocument.open(source)


def _save(doc, target, **result):
    if target.suffix.lower() != ".hwpx":
        raise ValueError("출력은 .hwpx 파일이어야 합니다.")
    doc.save(target)
    return result


def _protected(element):
    return any(
        parent.tag.endswith("}tc")
        and parent.get("protect", "").lower() in ("1", "true")
        for parent in element.iterancestors()
    )


def _simple_field(field):
    # Filling a multi-paragraph field can delete enclosed paragraphs and objects.
    if (
        not field.has_end
        or field.location.paragraph_index != field.end_location.paragraph_index
    ):
        return False
    inside = False
    for event, node in iterwalk(field.paragraph.element, events=("start", "end")):
        if event == "end" and node is field.element:
            inside = True
        elif inside and event == "start":
            tag = node.tag.split("}")[-1]
            if tag == "fieldEnd":
                return node.get("beginIDRef") == field.element.get("id")
            if tag not in {"run", "ctrl", "t", "lineBreak", "tab"}:
                return False
    return False


def _fields(doc):
    for index, field in enumerate(doc.fields.all):
        yield {
            "kind": "clickhere",
            "index": index,
            "name": field.name,
            "prompt": field.prompt,
            "value": field.value if field.filled else "",
            "protected": not field.editable or _protected(field.element),
            "simple": _simple_field(field),
        }
    for field in doc.fields.cells:
        cell = field.cell
        yield {
            "kind": "cell",
            "name": field.name,
            "value": field.text,
            "row": cell.address[0],
            "column": cell.address[1],
            "protected": cell.protected or _protected(cell.element),
            "simple": len(cell.paragraphs) == 1
            and all(run.is_plain_text for run in cell.paragraphs[0].runs),
        }


def inspect_fields(a):
    return {"fields": list(_fields(_open(a["path"])))}


def fill_fields(a, target):
    doc = _open(a["path"])
    fields = list(_fields(doc))
    if not a["fields"]:
        raise ValueError("입력할 필드가 없습니다.")
    by_name = {}
    for field in fields:
        by_name.setdefault(field["name"], []).append(field)
    for name, value in a["fields"].items():
        found = by_name.get(name, [])
        if not name.strip() or len(found) != 1:
            raise ValueError(f"필드가 없거나 이름이 중복됩니다. {name}")
        field = found[0]
        if field["protected"] or not field["simple"]:
            raise ValueError(f"보호되거나 복잡한 필드입니다. {name}")
        if field["value"] and not a.get("overwrite_values"):
            raise ValueError(f"기존 값이 있습니다. {name}")
        if field["kind"] == "cell":
            doc.fields.fill_cell(value, name=name)
        else:
            doc.fields.fill(value, index=field["index"])
    return _save(doc, target, filled=list(a["fields"]))


def _match(doc, phrase):
    matches = doc.text.find(phrase, where=("body", "cell"))
    if len(matches) != 1:
        raise ValueError(
            f"본문·표에서 문구가 한 번만 나와야 합니다. 검색 결과 {len(matches)}건"
        )
    return matches[0]


def _anchor(a):
    doc = _open(a["path"])
    match = _match(doc, a["phrase"])
    if _protected(match.paragraph.element):
        raise ValueError("보호된 셀은 변경할 수 없습니다.")
    return doc, match


def memo(a, target):
    doc, match = _anchor(a)
    note = doc.notes.add_memo(
        a["text"], paragraph=match.paragraph, match=match.text, author=a.get("author")
    )
    return _save(doc, target, memo_id=note.field_id, anchor=match.to_dict())


def stamp(a, target):
    if a.get("confirmed") is not True:
        raise ValueError(
            "해당 파일에 지정한 이미지를 삽입한다는 사용자 확인이 필요합니다."
        )
    doc, match = _anchor(a)
    image = verify(path_of(a["image"])).read_bytes()

    with Image.open(BytesIO(image), formats=("PNG", "JPEG")) as im:
        fmt = im.format.lower()
        width, height = im.size
        im.verify()
    units = 7200 / 25.4
    w = round(a["width_mm"] * units)
    h = round(w * height / width)
    if min(w, h) < 1 or max(w, h) > round(200 * units):
        raise ValueError("인장 가로와 세로는 각각 200 mm 이하여야 합니다.")
    item = doc.media.add_image(image, fmt)
    match.paragraph.add_picture(
        item,
        width=w,
        height=h,
        treat_as_char=False,
        text_wrap="IN_FRONT_OF_TEXT",
        pos_overrides={
            "horzRelTo": "PARA",
            "vertRelTo": "PARA",
            "horzAlign": "LEFT",
            "vertAlign": "TOP",
            "horzOffset": round(a.get("x_mm", 0) * units),
            "vertOffset": round(a.get("y_mm", 0) * units),
            "allowOverlap": "1",
        },
    )
    return _save(
        doc, target, anchor=match.to_dict(), width_mm=w / units, height_mm=h / units
    )


def _style(doc, phrase):
    match = _match(doc, phrase)
    paragraph = match.paragraph
    for run in paragraph.runs:
        if phrase in run.text:
            values = dict(
                font=run.font,
                size=run.size,
                color=run.color,
                bold=run.bold,
                italic=run.italic,
            )
            return {
                "character": {k: v for k, v in values.items() if v is not None},
                "alignment": paragraph.alignment,
            }
    raise ValueError("한 글자 모양 안에 있는 예시 문구를 지정하세요.")


def inspect_style(a):
    return _style(_open(a["path"]), a["phrase"])


def apply_style(a, target):
    doc, match = _anchor(a)
    style = _style(_open(a["reference"]), a["sample"])
    match.paragraph.format_range(match.start, match.end, **style["character"])
    if style["alignment"]:
        doc.styles.apply_paragraph_format(
            paragraph=match.paragraph, alignment=style["alignment"]
        )
    return _save(doc, target, style=style)


def lint(a):
    doc = _open(a["path"])
    issues = [
        {"rule": "empty_field", "name": field["name"]}
        for field in _fields(doc)
        if not field["value"]
    ]
    for rule, pattern in (
        ("placeholder", r"\{\{[^{}\n]+\}\}|\$\{[^{}\n]+\}"),
        ("spacing", r"(?<=\S) {2,}(?=\S)"),
        ("spelling", r"되었읍니다|됬|할수있|몇일|왠만"),
    ):
        issues.extend(
            {"rule": rule, **match.to_dict()}
            for match in doc.text.find(pattern, regex=True, where=("body", "cell"))
        )
    return {"count": len(issues), "issues": issues[:200]}
