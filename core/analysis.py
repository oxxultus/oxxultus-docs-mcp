import re
import zipfile
from itertools import islice

from core.data import read_data
from core.files import digest, expect, source
from core.xml import local, xml
from formats import FORMATS
from formats.pdf import operations
from templates.patch import Package


def detect(a):
    p = source(a)
    with p.open("rb") as f:
        buf = f.read(1024)
    kind = "unknown"
    if zipfile.is_zipfile(p):
        kind = "zip"
        with zipfile.ZipFile(p) as z:
            names = set(z.namelist())
            for member, typ in [
                ("word/document.xml", "docx"),
                ("xl/workbook.xml", "xlsx"),
                ("ppt/presentation.xml", "pptx"),
                ("Contents/section0.xml", "hwpx"),
            ]:
                if member in names:
                    kind = typ
                    break
            if (
                "mimetype" in names
                and z.getinfo("mimetype").file_size < 128
                and z.read("mimetype") == b"application/vnd.oasis.opendocument.text"
            ):
                kind = "odt"
    elif b"%PDF-" in buf:
        kind = "pdf"
    elif buf.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        ole = p.read_bytes()
        kind = next(
            (
                k
                for k, v in [
                    ("hwp", "FileHeader"),
                    ("xls", "Workbook"),
                    ("doc", "WordDocument"),
                    ("ppt", "PowerPoint Document"),
                ]
                if v.encode("utf-16-le") in ole
            ),
            "ole",
        )
    elif buf.startswith(b"HWP Document File"):
        kind = "hwp3"
    else:
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(p) as im:
                kind = im.format.lower()
        except UnidentifiedImageError:
            pass
    ext = p.suffix[1:].lower()
    return dict(
        format=kind,
        extension=ext,
        matches=kind == {"jpg": "jpeg", "tif": "tiff"}.get(ext, ext),
        sha256=digest(p),
    )


def metadata(a):
    p = source(a)
    result = detect(a)
    if result["format"] == "pdf":
        result.update(operations.pdf_info(a))
    elif result["format"] in ("docx", "xlsx", "pptx", "hwpx"):
        if not result["matches"]:
            raise ValueError("확장자를 확인하세요.")
        with zipfile.ZipFile(p) as z:
            item = (
                "Contents/content.hpf"
                if p.suffix.lower() == ".hwpx"
                else "docProps/core.xml"
            )
            values = {}
            if item in z.namelist():
                root = xml(z.read(item))
                for el in root.iter():
                    if (
                        isinstance(el.tag, str)
                        and el.text
                        and el.text.strip()
                        and not len(el)
                    ):
                        values[el.get("name") or local(el)] = el.text.strip()[:4096]
            result["metadata"] = values
    result["bytes"] = p.stat().st_size
    return result


def parts(p):
    suffix = p.suffix.lower()
    if suffix in FORMATS:
        with zipfile.ZipFile(p) as z:
            obj = Package(p, z)
            for ident, (_, _, _, value) in obj.targets.items():
                if value.strip():
                    path = (
                        ident.rsplit("!", 1)[0]
                        if suffix == ".xlsx"
                        else ident.rsplit("/", 1)[0]
                    )
                    yield dict(id=ident, path=path, text=value)
    elif suffix == ".pdf":
        for i, page in enumerate(operations.as_pdf(str(p)).pages, 1):
            yield dict(
                id=f"page{i}", path=f"page{i}", page=i, text=page.extract_text() or ""
            )
    elif suffix in (".hwp", ".txt", ".md"):
        start = 0
        while True:
            batch = read_data(dict(path=str(p), offset=start, limit=500))
            for i, line in enumerate(batch["rows"], start + 1):
                yield dict(id=f"block{i}", path="body", text=str(line))
            start += len(batch["rows"])
            if start >= batch["total"] or not batch["rows"]:
                break
    else:
        raise ValueError("지원하지 않는 문서 형식입니다.")


def chunks(a):
    p = source(a)
    i = a.get("offset", 0)
    n = a.get("limit", 80)
    items = list(islice(parts(p), i, i + n + 1))
    return dict(
        items=items[:n],
        offset=i,
        next_offset=i + n if len(items) > n else None,
        sha256=digest(p),
    )


def markdown(a, target):
    expect(target, ".md")
    p = source(a)
    if "pages" in a and p.suffix.lower() != ".pdf":
        raise ValueError("쪽 선택은 PDF만 지원합니다.")
    last = None
    total = 0
    with target.open("w", encoding="utf8") as f:
        for part in parts(p):
            if "pages" in a and part["page"] not in a["pages"]:
                continue
            heading = part["path"].split("/")[0]
            if last != heading:
                f.write("## " + heading + "\n\n")
                last = heading
            f.write(part["text"].replace("<", "&lt;") + "\n\n")
            total += 1
    if not total:
        raise ValueError("내보낼 내용이 없습니다.")
    return dict(blocks=total)


def mask(a, target):
    p = source(a)
    expect(target, p.suffix.lower())
    patterns = [
        r"(?<!\d)01[016789][ .-]?\d{3,4}[ .-]?\d{4}(?!\d)",
        r"(?<!\d)\d{6}[ -]?[1-8]\d{6}(?!\d)",
        r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}",
    ]
    patterns.extend(map(re.escape, sorted(a.get("terms", []), key=len, reverse=True)))
    regex = re.compile("|".join(patterns))
    count = 0
    with zipfile.ZipFile(p) as z:
        doc = Package(p, z)
        for k, (_, el, _, v) in list(doc.targets.items()):
            if doc.ext == ".xlsx" and el.find("{*}f") is not None:
                continue
            for hit in reversed(list(regex.finditer(v))):
                doc.apply(dict(id=k, span=hit.span(), value="*" * len(hit[0])))
                count += 1
        if not count:
            raise ValueError("마스킹할 표시 텍스트가 없습니다.")
        doc.save(target)
    return dict(
        masked=count,
        warning="표시 문자열만 마스킹했습니다. 메타데이터·미리보기·공유 문자열·변경 기록·이미지에 원문이 남을 수 있습니다. 외부 공개용 삭제가 아닙니다.",
    )
