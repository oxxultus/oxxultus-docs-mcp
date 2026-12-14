import re
from io import BytesIO
from math import isfinite

from PIL import Image, ImageOps

from core.data import rows_of
from core.files import check_input, path_of, verify
from formats import FORMATS, adapter


def create(a, path):
    title = a["title"]
    accent = a.get("accent", "174C70").lstrip("#")
    if not re.fullmatch("[a-fA-F0-9]{6}", accent):
        raise ValueError("색상은 6자리 HEX를 사용하세요.")
    sections = []
    for section in a.get("sections") or [{}]:
        raw = section.get("data", a.get("data") if not a.get("sections") else None)
        rows = rows_of(raw) if raw is not None else []
        if (
            rows
            and path.suffix != ".xlsx"
            and (len(rows) * len(rows[0]) > 5000 or len(rows[0]) > 20)
        ):
            raise ValueError("보고서용으로 열과 행을 추리거나 Excel을 선택하세요.")
        sections.append(
            (section.get("heading", ""), section.get("paragraphs", []), rows)
        )
    writer = adapter(path.suffix, "write")
    pages = writer.create(path, title, sections, accent)
    return dict(
        sections=len(sections), rows=[len(s[2]) for s in sections], slides=pages
    )


def insert_chart(a, target):
    p = check_input(a, target, {".xlsx", ".pptx"})
    kind = a["kind"]
    title = a["title"]
    data = rows_of(a["source"])
    if not 2 <= len(data) <= 1001 or not 2 <= len(data[0]) <= 10:
        raise ValueError("첫 행은 열 제목, 첫 열은 범주인 표를 지정하세요.")
    if any(
        not isinstance(v, (int, float)) or isinstance(v, bool) or not isfinite(v)
        for r in data[1:]
        for v in r[1:]
    ):
        raise ValueError(
            "두 번째 열부터 숫자만 사용하세요. 수식의 계산값이 비었는지 확인하세요."
        )
    return adapter(target.suffix, "write").insert_chart(p, target, kind, title, data)


def insert_image(a, target):
    p = check_input(a, target, FORMATS)
    pic = verify(path_of(a["image"]))
    if pic.suffix.lower() not in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}:
        raise ValueError("PNG, JPEG, TIFF, WebP 이미지를 지정하세요.")
    buf = BytesIO()
    with Image.open(pic) as src:
        if src.width * src.height > 40000000:
            raise ValueError("이미지가 너무 큽니다.")
        im = ImageOps.exif_transpose(src)
        im.thumbnail((2500, 2500))
        im.save(buf, "PNG")
        ratio = im.height / im.width
    buf.seek(0)
    mm = min(a.get("width_mm", 110), 180 / ratio)
    adapter(target.suffix, "write").insert_image(a, p, target, buf, mm, ratio)
    return {"image": pic.name}


def copy_template(a, path):
    """Copy the original package byte-for-byte before the first edit."""
    from shutil import copyfile
    from core.files import digest

    original = check_input(a, path, FORMATS)
    copyfile(original, path)
    if a.get("source_sha256") and digest(path) != a["source_sha256"]:
        raise ValueError("복사 중 원본이 바뀌었습니다.")
    return {"format": path.suffix[1:]}
