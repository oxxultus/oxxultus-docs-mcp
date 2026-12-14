from .operations import public_field

"""Local PDF form operations. All writes go through document.output."""

import csv
import re
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    NullObject,
    NumberObject,
    RectangleObject,
    TextStringObject,
)
from pypdf.generic import NameObject as N
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas

from core.files import ROOT, path_of, verify

from .operations import as_pdf, page_numbers, pdf_write, unsigned


def source(a, target, suffix, mutate=True):
    if target.suffix != suffix:
        raise ValueError(f"{suffix} 출력 경로가 필요합니다.")
    path = verify(path_of(a["path"]))
    for key in ("path", "csv_path", "signature_path"):
        if key in a:
            original = verify(path_of(a[key]))
            for dest in (target, path_of(a["output"]) if "output" in a else target):
                if dest.exists() and dest.samefile(original):
                    raise ValueError("원본과 다른 출력 경로를 지정하세요.")
    doc = as_pdf(path)
    if mutate:
        unsigned(doc)
    return doc


def geometry(page):
    # Displayed lower-left coordinates -> original PDF user space.
    l, b, r, t = map(float, page.cropbox)
    w, h = r - l, t - b
    rotation = page.rotation % 360
    matrices = {
        0: (1, 0, 0, 1, l, b),
        90: (0, 1, -1, 0, r, b),
        180: (-1, 0, 0, -1, r, t),
        270: (0, -1, 1, 0, l, t),
    }
    if w <= 0 or h <= 0 or rotation not in matrices:
        raise ValueError("페이지 크기 또는 회전각이 잘못되었습니다.")
    if rotation in (90, 270):
        w, h = h, w
    return w, h, Transformation(matrices[rotation])


def placement(page, entry):
    w, h, _ = geometry(page)
    x, y, right, bottom = entry["box"]
    if not (0 <= x < right <= 1 and 0 <= y < bottom <= 1):
        raise ValueError("좌표 순서와 범위를 확인하세요.")
    return x * w, (1 - bottom) * h, (right - x) * w, (bottom - y) * h


def bounds(points):
    xs, ys = zip(*points)
    return [min(xs), min(ys), max(xs), max(ys)]


def normalized(page, rect):
    w, h, transform = geometry(page)
    a, b, c, d, e, f = transform.ctm

    def inverse(x, y):
        return ((a * (x - e) + b * (y - f)) / w, 1 - (c * (x - e) + d * (y - f)) / h)

    return bounds([inverse(*rect[:2]), inverse(*rect[2:])])


LABEL = re.compile(r"서명|날인|사인|\(인\)|\bsign(?:ature|\s+here)?\b", re.I)


def detect(a, signatures=False):
    import pdfplumber

    doc = as_pdf(a["path"])
    ids = page_numbers(a, len(doc.pages))
    if len(ids) > 50:
        raise ValueError("한 번에 50쪽까지 지정하세요.")
    result = []
    with pdfplumber.open(verify(path_of(a["path"]))) as pdf:
        for index in ids:
            page, layout = doc.pages[index], pdf.pages[index]
            w, h, _ = geometry(page)
            # pdfplumber coordinates are relative to the rotated MediaBox.
            mx, my = layout.bbox[:2]
            ox, oy = normalized(page, list(map(float, page.mediabox)))[:2]

            def box(obj):
                return [
                    (obj["x0"] - mx) / w + ox,
                    (obj["top"] - my) / h + oy,
                    (obj["x1"] - mx) / w + ox,
                    (obj["bottom"] - my) / h + oy,
                ]

            seen = set()

            def add(rect, kind, origin, name=None):
                if signatures and kind != "signature":
                    return
                key = tuple(round(max(0, min(1, v)), 6) for v in rect)
                if key[2] <= key[0] or key[3] <= key[1] or key in seen:
                    return
                if len(result) >= 2000:
                    raise ValueError("후보가 너무 많습니다. 쪽 범위를 줄이세요.")
                seen.add(key)
                result.append(
                    dict(
                        page=index + 1,
                        box=list(key),
                        kind=kind,
                        source=origin,
                        name=name,
                    )
                )

            for ref in page.get("/Annots", ArrayObject()).get_object():
                field = ref.get_object()
                if field.get("/Subtype") == "/Widget" and "/Rect" in field:
                    name = str(field.get_inherited("/T", ""))
                    ft = field.get_inherited("/FT")
                    kind = (
                        "signature"
                        if ft == "/Sig" or LABEL.search(name)
                        else "checkbox"
                        if ft == "/Btn"
                        else "text"
                    )
                    add(
                        normalized(page, list(map(float, field["/Rect"]))),
                        kind,
                        "widget",
                        name,
                    )
            labels = [
                box(word)
                for word in layout.extract_words()
                if LABEL.search(word["text"])
            ]
            for obj in layout.rects + layout.lines:
                x, y, r, b = box(obj)
                if (r - x) * w < 5 or (b - y) * h > 150:
                    continue
                line = (b - y) * h < 2
                if line:
                    y = b - 18 / h
                near = any(
                    x - 100 / w <= label[2] <= r + 10 / w
                    and y - 20 / h <= label[3] <= b + 10 / h
                    for label in labels
                )
                square = (
                    not line
                    and (r - x) * w <= 30
                    and 0.75 <= (r - x) * w / ((b - y) * h) <= 1.3
                )
                add(
                    [x, y, r, b],
                    "signature" if near else "checkbox" if square else "text",
                    "line" if line else "rectangle",
                )
            for x, y, r, b in labels:
                add(
                    [r + 3 / w, b - 22 / h, r + 115 / w, b + 3 / h],
                    "signature",
                    "label",
                )
            layout.close()
    return {"boxes": result, "count": len(result)}


def draw_text(canvas, entry, x, y, w, h):
    text = entry["text"].strip()
    if not text or any(ord(c) < 32 for c in text):
        raise ValueError("한 칸에 한 줄씩 입력하세요.")
    # CFF OTF isn't a ReportLab TrueType font. Paint Noto and retain a search layer.
    font_path = str(ROOT / "runtime/fonts/NotoSansCJKkr-Regular.otf")
    font = ImageFont.truetype(font_path, 100)
    size = min(
        entry.get("font_size", 12), h * 0.85, w * 96 / max(1, font.getlength(text))
    )
    if size < 3:
        raise ValueError("글자가 너무 작습니다. 칸을 넓히거나 내용을 줄이세요.")
    scale = min(4, 4096 / w)
    font = ImageFont.truetype(font_path, max(1, round(size * scale)))
    l, t, r, b = font.getbbox(text)
    image = Image.new("RGBA", (r - l + 2, b - t + 2))
    ImageDraw.Draw(image).text((1 - l, 1 - t), text, font=font, fill="black")
    width, height = min(w, image.width / scale), min(h, image.height / scale)
    y += (h - height) / 2
    canvas.drawImage(ImageReader(image), x, y, width, height, mask="auto")
    face = "HYSMyeongJo-Medium"
    if face not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(face))
    layer = canvas.beginText(x, y)
    layer.setFont(face, size)
    layer.setTextRenderMode(3)
    layer.setHorizScale(100 * width / max(1, pdfmetrics.stringWidth(text, face, size)))
    layer.textOut(text)
    canvas.drawText(layer)


def overlay(a, target, image=None):
    doc = source(a, target, ".pdf")
    writer = PdfWriter(clone_from=doc)
    groups = {}
    for entry in a.get("entries", [a]):
        index = page_numbers({"pages": [entry["page"]]}, len(doc.pages))[0]
        groups.setdefault(index, []).append(entry)
    for index, entries in groups.items():
        page = writer.pages[index]
        w, h, matrix = geometry(page)
        stream = BytesIO()
        canvas = Canvas(stream, pagesize=(w, h))
        for entry in entries:
            x, y, width, height = placement(page, entry)
            if image is not None:
                canvas.drawImage(
                    ImageReader(image),
                    x,
                    y,
                    width,
                    height,
                    mask="auto",
                    preserveAspectRatio=True,
                )
            elif entry.get("checkmark") is True:
                side = min(width, height)
                x, y = x + (width - side) / 2, y + (height - side) / 2
                canvas.setLineWidth(side * 0.11)
                canvas.setLineCap(1)
                canvas.lines(
                    [
                        (
                            x + 0.12 * side,
                            y + 0.5 * side,
                            x + 0.4 * side,
                            y + 0.2 * side,
                        ),
                        (
                            x + 0.4 * side,
                            y + 0.2 * side,
                            x + 0.9 * side,
                            y + 0.85 * side,
                        ),
                    ]
                )
            else:
                draw_text(canvas, entry, x, y, width, height)
        canvas.showPage()
        canvas.save()
        page.merge_transformed_page(PdfReader(stream).pages[0], matrix)
    writer.write(target)
    if len(PdfReader(target).pages) != len(doc.pages):
        raise ValueError("쪽 수가 일치하지 않습니다.")
    return dict(
        pages=len(doc.pages),
        applied=sum(map(len, groups.values())),
        visual_signature=image is not None,
    )


def apply_signature(a, target):
    if a.get("confirmed") is not True:
        raise ValueError("이 문서와 위치에 서명 이미지 사용을 명시적으로 확인하세요.")
    with Image.open(
        verify(path_of(a["signature_path"])), formats=["PNG", "JPEG"]
    ) as image:
        if image.width * image.height > 16000000:
            raise ValueError("서명 이미지가 너무 큽니다.")
        return overlay(a, target, ImageOps.exif_transpose(image).convert("RGBA"))


def packet(a, target):
    doc = source(a, target, ".pdf")
    writer = PdfWriter(clone_from=doc)
    form = writer.root_object.setdefault(
        N("/AcroForm"), DictionaryObject()
    ).get_object()
    fields = form.setdefault(N("/Fields"), ArrayObject()).get_object()
    form[N("/SigFlags")] = NumberObject(int(form.get("/SigFlags", 0)) | 1)
    existing = set(doc.get_fields() or {})
    added = []
    for entry in a.get("fields", [a]):
        name = entry["name"]
        if name in existing or any(n.startswith(name + ".") for n in existing):
            raise ValueError("필드 이름이 중복됩니다. " + name)
        existing.add(name)
        index = page_numbers({"pages": [entry["page"]]}, len(doc.pages))[0]
        page = writer.pages[index]
        x, y, w, h = placement(page, entry)
        matrix = geometry(page)[2]
        rect = bounds([matrix.apply_on((x, y)), matrix.apply_on((x + w, y + h))])
        widget = DictionaryObject(
            {
                N("/Type"): N("/Annot"),
                N("/Subtype"): N("/Widget"),
                N("/FT"): N("/Sig"),
                N("/F"): NumberObject(4),
                N("/T"): TextStringObject(name),
                N("/Rect"): RectangleObject(rect),
                N("/P"): page.indirect_reference,
            }
        )
        ref = writer._add_object(widget)
        fields.append(ref)
        page.setdefault(N("/Annots"), ArrayObject()).get_object().append(ref)
        added.append(name)
    writer.write(target)
    actual = PdfReader(target).get_fields() or {}
    if any(
        actual.get(k, {}).get("/FT") != "/Sig" or actual[k].get("/V") for k in added
    ):
        raise ValueError("빈 서명 필드 검증 실패")
    return dict(pages=len(doc.pages), signature_fields=added, signed=False)


def validate_required(a):
    fields = as_pdf(a["path"]).get_fields() or {}
    required, missing = [], []
    for name, field in fields.items():
        if not int(field.get_inherited("/Ff", 0)) & 2:
            continue
        required.append(name)
        value = field.get_inherited("/V")
        if (
            isinstance(value, NullObject)
            or not value
            or not str(value).strip()
            or (field.get_inherited("/FT") == "/Btn" and value == "/Off")
        ):
            missing.append(name)
    return dict(required=required, missing=missing, valid=not missing)


def safe_cell(value):
    text = str(value)
    if text.lstrip().lstrip("\ufeff").lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def extract_csv(a, target):
    doc = source(a, target, ".csv", mutate=False)
    values = {}
    for name, field in (doc.get_fields() or {}).items():
        if public_field(field):
            values[name] = field.get_inherited("/V", "")
    if not values:
        raise ValueError("내보낼 양식 필드가 없습니다.")
    with target.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, quoting=csv.QUOTE_ALL)
        writer.writerow(map(safe_cell, values))
        writer.writerow(map(safe_cell, values.values()))
    return dict(rows=1, columns=len(values))


def bulk(a, target):
    doc = source(a, target, ".zip")
    path = verify(path_of(a["csv_path"]))
    if path.suffix.lower() != ".csv" or path.stat().st_size > 5000000:
        raise ValueError("5 MB 이하 CSV가 필요합니다.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        names = next(reader, [])
        if not names or len(names) != len(set(names)) or not all(names):
            raise ValueError("빈 헤더 또는 중복 헤더입니다.")
        fields = doc.get_fields() or {}
        for name in names:
            field = fields.get(name)
            if not field or int(field.get_inherited("/Ff", 0)) & 1:
                raise ValueError("편집 가능한 필드가 아닙니다. " + name)
        count = 0
        total = 0
        with (
            tempfile.TemporaryDirectory(dir=target.parent) as folder,
            zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive,
        ):
            work = Path(folder) / "form.pdf"
            for count, row in enumerate(reader, 1):
                if (
                    count > 100
                    or len(row) != len(names)
                    or count * len(doc.pages) > 1500
                ):
                    raise ValueError("행 길이 또는 일괄 처리 한도를 확인하세요.")
                values = dict(zip(names, row))
                for name, value in values.items():
                    field = fields[name]
                    states = field.get("/_States_")
                    if field.get("/FT") == "/Btn" and (
                        not states or value not in states
                    ):
                        raise ValueError("지원하지 않는 버튼 값입니다. " + name)
                pdf_write({"path": a["path"], "fields": values}, work)
                total += work.stat().st_size
                if total > 200 * 1024 * 1024:
                    raise ValueError("압축 전 200 MB 한도를 초과했습니다.")
                archive.write(work, f"form-{count:03d}.pdf")
        if not count:
            raise ValueError("데이터 행이 없습니다.")
    return dict(rows=count, files=count)


def signature_zones(a):
    return detect(a, True)


def checkmark(a, target):
    return overlay({**a, "checkmark": True}, target)
