import base64
import json
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from core.files import NODE, ROOT, WINDOWS, digest, input_file
from core.rendering import office_pdf, run
from formats import FORMATS
from formats.hangul.conversion import hangul
from formats.pdf.operations import as_pdf, pdf_info
from formats.pdf.operations import tables as pdf_tables


def extract(a):
    p = input_file(a["path"])
    count = a.get("limit", 30)
    start = a.get("offset", 0)
    out = []
    if p.suffix.lower() == ".pdf":
        out.extend(pdf_tables(p, a))
    elif p.suffix.lower() == ".xlsx":
        from core.data import rows_of

        out.append(dict(id=a.get("sheet", "first"), rows=rows_of(a)))
    else:
        import re

        from templates.patch import Package

        tables = {}
        with zipfile.ZipFile(p) as z:
            d = Package(p, z)
            for key, (_, _, _, v) in d.targets.items():
                m = re.fullmatch(r"(.+/table\d+)/R(\d+)C(\d+)/p\d+", key)
                if not m:
                    continue
                table = tables.setdefault(m[1], {})
                table.setdefault((int(m[2]), int(m[3])), []).append(v)
        for name, values in tables.items():
            r = max(i for i, j in values)
            c = max(j for i, j in values)
            if r * c > 200000:
                raise ValueError("표가 너무 큽니다.")
            out.append(
                dict(
                    id=name,
                    rows=[
                        ["\n".join(values.get((i, j), [])) for j in range(1, c + 1)]
                        for i in range(1, r + 1)
                    ],
                )
            )
    return dict(total=len(out), tables=out[start : start + count])


def render(a):
    path = input_file(a["path"])
    page = a.get("page", 1)
    ext = path.suffix.lower()
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        if ext in {".hwp", ".hwpx"}:
            hangul(path, "render", work)
            png = work / f"page-{page:03d}.png"
            if not png.exists():
                raise ValueError("쪽 번호를 확인하세요.")
            im = Image.open(png).convert("RGB")
        elif ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
            from PIL import ImageOps

            with Image.open(path) as pic:
                pic.seek(page - 1)
                if pic.width * pic.height > 40_000_000:
                    raise ValueError("이미지가 너무 큽니다.")
                pic.thumbnail((2400, 2400))
                im = ImageOps.exif_transpose(pic).convert("RGB")
        elif ext == ".pdf" or ext in FORMATS:
            import pypdfium2 as pdf

            with pdf.PdfDocument(
                path if ext == ".pdf" else office_pdf(path, work)
            ) as doc:
                if page > len(doc):
                    raise ValueError("쪽 번호를 확인하세요.")
                p = doc[page - 1]
                im = (
                    p.render(scale=min(3, 2100 / max(p.get_size())))
                    .to_pil()
                    .convert("RGB")
                )
        else:
            raise ValueError("지원하지 않는 형식입니다.")
        if a.get("box"):
            x, y, x2, y2 = a["box"]
            if not (0 <= x < x2 <= 1 and 0 <= y < y2 <= 1):
                raise ValueError("영역은 왼쪽 위부터 0~1로 지정하세요.")
            im = im.crop(
                (
                    round(x * im.width),
                    round(y * im.height),
                    round(x2 * im.width),
                    round(y2 * im.height),
                )
            )
        if min(im.size) < 1:
            raise ValueError("영역이 너무 작습니다.")
        if a.get("ocr"):
            png = work / "scan.png"
            im.save(png)
            if WINDOWS:
                lines = json.loads(
                    run(
                        NODE,
                        ROOT / "native/scan.mjs",
                        png,
                        str(im.width),
                        str(im.height),
                    )
                )
            else:
                lines = json.loads(run(ROOT / "runtime/bin/oxx-scan", png))
            return dict(
                page=page, lines=lines, text="\n".join(l["text"] for l in lines)
            )
        buf = BytesIO()
        im.save(buf, format="PNG")
        return dict(
            page=page,
            width=im.width,
            height=im.height,
            png=base64.b64encode(buf.getvalue()).decode(),
        )


def compare(a):
    from templates.patch import Package

    def index(p):
        ext = p.suffix.lower()
        if ext == ".pdf":
            return {
                f"page{i}": p.extract_text()
                for i, p in enumerate(as_pdf(str(p)).pages, 1)
            }
        if ext == ".hwp":
            return {
                f"page{i}": v for i, v in enumerate(json.loads(hangul(p, "text")), 1)
            }
        with zipfile.ZipFile(p) as z:
            return {k: x[3] for k, x in Package(p, z).targets.items()}

    left = input_file(a["path"])
    right = input_file(a["other"])
    if left.suffix.lower() != right.suffix.lower():
        raise ValueError("같은 형식의 파일을 비교하세요.")
    b = index(left)
    c = index(right)
    changes = [
        {"id": k, "before": b.get(k), "after": c.get(k)}
        for k in dict.fromkeys([*b, *c])
        if b.get(k) != c.get(k)
    ]
    start = a.get("offset", 0)
    return dict(
        total=len(changes), changes=changes[start : start + a.get("limit", 100)]
    )


def validate(a):
    import re

    from core.xml import xml
    from templates.patch import Package

    p = input_file(a["path"])
    ext = p.suffix.lower()
    if ext == ".pdf":
        return pdf_info(a)
    if ext == ".hwp":
        return dict(pages=len(json.loads(hangul(p, "text"))))
    with zipfile.ZipFile(p) as z:
        if z.testzip():
            raise ValueError("손상된 압축 항목이 있습니다.")
        for member in z.namelist():
            if member.endswith((".xml", ".rels")):
                xml(z.read(member))
        d = Package(p, z)
        placeholders = [
            k for k, v in d.targets.items() if re.search(r"\{\{[^{}]+\}\}", v[3])
        ]
        return dict(
            sha256=digest(p),
            targets=len(d.targets),
            unfilled=placeholders[:200],
            unfilled_count=len(placeholders),
            package_members=len(z.infolist()),
        )


def ocr(a):
    return render({**a, "ocr": True})


def export_pdf(a, tmp):
    p = input_file(a["path"])
    if tmp.suffix != ".pdf" or p.suffix.lower() not in FORMATS | {".hwp"}:
        raise ValueError("문서 입력과 PDF 출력을 지정하세요.")
    if p.suffix.lower() in {".hwpx", ".hwp"}:
        from formats.hangul import conversion

        return conversion.export_pdf(p, tmp)
    pdf = office_pdf(p, tmp.parent)
    if pdf != tmp:
        pdf.rename(tmp)
    return {}
