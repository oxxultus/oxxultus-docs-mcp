from pypdf import PdfReader, PdfWriter

from core.files import input_file


def as_pdf(value):
    p = input_file(value)
    if p.suffix.lower() != ".pdf":
        raise ValueError("PDF 파일이 필요합니다.")
    doc = PdfReader(p)
    if doc.is_encrypted and not doc.decrypt(""):
        raise ValueError("암호화된 PDF입니다. 작업용 사본의 암호를 먼저 해제하세요.")
    return doc


def page_numbers(spec, count):
    selected = spec.get("pages", list(range(1, count + 1)))
    if not selected or any(i < 1 or i > count for i in selected):
        raise ValueError("쪽 번호가 범위를 벗어났습니다.")
    return [n - 1 for n in selected]


def public_field(field):
    kind = field.get_inherited("/FT")
    flags = int(field.get_inherited("/Ff", 0))
    return (
        kind in ("/Tx", "/Btn", "/Ch")
        and not (kind == "/Tx" and flags & 8192)
        and not (kind == "/Btn" and flags & 65536)
    )


def field_info(k, f):
    return dict(
        name=k,
        type=str(f.get_inherited("/FT")),
        required=bool(int(f.get_inherited("/Ff", 0)) & 2),
        value=str(f.get_inherited("/V", "")) if public_field(f) else None,
    )


def pdf_info(a):
    doc = as_pdf(a["path"])
    fields = doc.get_fields() or {}
    return dict(
        pages=len(doc.pages),
        metadata={k: str(v) for k, v in (doc.metadata or {}).items()},
        fields=[field_info(k, f) for k, f in fields.items()],
        sizes_pt=[
            [float(p.mediabox.width), float(p.mediabox.height)] for p in doc.pages[:200]
        ],
    )


def has_signature_marker(doc):
    stream = doc.stream
    original = stream.tell()
    try:
        stream.seek(0)
        tail = b""
        while block := stream.read(65536):
            if b"/ByteRange" in tail + block:
                return True
            tail = block[-10:]
        return False
    finally:
        stream.seek(original)


def unsigned(doc):
    if "/Perms" in doc.root_object or has_signature_marker(doc):
        raise ValueError("서명 또는 문서 권한이 설정된 PDF는 수정하지 않습니다.")
    if any(
        v.get("/FT") == "/Sig" and v.get("/V")
        for v in (doc.get_fields() or {}).values()
    ):
        raise ValueError(
            "이미 전자서명된 PDF는 서명을 무효화할 수 있어 수정하지 않습니다."
        )


def pdf_write(a, target):
    if target.suffix != ".pdf":
        raise ValueError("PDF 출력 경로가 필요합니다.")
    if "sources" in a:
        writer = PdfWriter()
        for i, entry in enumerate(a["sources"]):
            reader = as_pdf(entry["path"])
            unsigned(reader)
            ids = page_numbers(entry, len(reader.pages))
            if len(writer.pages) + len(ids) > 1500:
                raise ValueError("한 번에 최대 1,500쪽까지 편집합니다.")
            if len(a["sources"]) > 1 and reader.get_fields():
                reader.add_form_topname("document" + str(i + 1))
            start = len(writer.pages)
            writer.append(reader, pages=ids, import_outline=False)
            if entry.get("rotate"):
                for page in writer.pages[start:]:
                    page.rotate(entry["rotate"])
    else:
        reader = as_pdf(a["path"])
        unsigned(reader)
        known = reader.get_fields() or {}
        if not a["fields"]:
            raise ValueError("필드가 비었습니다.")
        for name, value in a["fields"].items():
            field = known.get(name)
            if not field or not public_field(field):
                raise ValueError("지원하지 않는 필드입니다. " + name)
            if int(field.get_inherited("/Ff", 0)) & 1:
                raise ValueError("읽기 전용 필드입니다. " + name)
        writer = PdfWriter(clone_from=reader)
        writer.update_page_form_field_values(None, a["fields"], auto_regenerate=False)
    if a.get("metadata"):
        writer.add_metadata({"/" + k.title(): v for k, v in a["metadata"].items()})
    writer.write(target)
    check = PdfReader(target)
    if len(check.pages) != len(writer.pages):
        raise ValueError("저장한 쪽 수가 다릅니다.")
    if "fields" in a:
        actual = check.get_fields() or {}
        if any(
            str(actual.get(k, {}).get("/V", "")) != v for k, v in a["fields"].items()
        ):
            raise ValueError("일부 필드에 값을 저장할 수 없습니다.")
    return dict(pages=len(check.pages))


def tables(p, a):
    import pdfplumber

    with pdfplumber.open(p) as doc:
        for i in page_numbers(a, len(doc.pages)):
            for n, rows in enumerate(doc.pages[i].extract_tables(), 1):
                yield (dict(id=f"page{i + 1}/table{n}", rows=rows))
