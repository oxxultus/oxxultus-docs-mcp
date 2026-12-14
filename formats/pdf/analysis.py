import json
import re
import zipfile
from io import BytesIO
from itertools import islice

from core.files import digest, expect, norm, path_of, source
from formats.pdf import operations


def identity(a):
    p = source(a)
    with p.open("rb") as f:
        if b"%PDF-" not in f.read(1024):
            raise ValueError("PDF 파일이 아닙니다.")
    return dict(path=str(p), sha256=digest(p), bytes=p.stat().st_size)


def listing(a, profiles=False):
    directory = path_of(a["path"])
    if not directory.is_dir():
        raise ValueError("로컬 폴더가 필요합니다.")
    items = sorted(
        str(p)
        for p in directory.iterdir()
        if not p.is_symlink()
        and p.is_file()
        and (
            p.name.lower().endswith(".profile.json")
            if profiles
            else p.suffix.lower() == ".pdf"
        )
    )
    off = a.get("offset", 0)
    return dict(total=len(items), paths=items[off : off + a.get("limit", 100)])


def page_range(doc, a):
    first = a.get("page", 1) - 1
    if first >= len(doc.pages):
        raise ValueError("쪽 번호를 확인하세요.")
    return range(first, min(first + a.get("count", 10), len(doc.pages)))


def layout(a):
    import pdfplumber

    p = source(a)
    identity(a)
    result = []
    with pdfplumber.open(p) as pdf:
        for i in page_range(pdf, a):
            page = pdf.pages[i]
            text = page.extract_text() or ""
            info = dict(
                page=i + 1,
                width=float(page.width),
                height=float(page.height),
                rotation=page.rotation,
                characters=len(text),
                sample=text[:240],
                images=len(page.images),
                vectors=len(page.lines) + len(page.rects) + len(page.curves),
                possible_scan=not text.strip() and bool(page.images),
            )
            if a.get("words", True):
                words = page.extract_words()
                info["truncated"] = len(words) > 1000
                info["words"] = [
                    dict(
                        text=w["text"][:180],
                        box=[
                            round(float(w[k]), 2) for k in ("x0", "top", "x1", "bottom")
                        ],
                    )
                    for w in words[:1000]
                ]
            result.append(info)
    return dict(sha256=digest(p), pages=result)


def search(a):
    pdf = operations.as_pdf(a["path"])
    out = []
    regex = re.compile(
        re.escape(a["query"]), 0 if a.get("case_sensitive") else re.IGNORECASE
    )
    for i in page_range(pdf, a):
        text = pdf.pages[i].extract_text() or ""
        for match in regex.finditer(text):
            out.append(
                dict(
                    page=i + 1,
                    offset=match.start(),
                    context=text[max(0, match.start() - 50) : match.end() + 50],
                )
            )
            if len(out) >= 250:
                return dict(matches=out, truncated=True)
    return dict(matches=out, truncated=False)


def accessibility(a):
    pdf = operations.as_pdf(a["path"])
    r = pdf.root_object
    return dict(
        language=str(r.get("/Lang", "")),
        title=(pdf.metadata or {}).get("/Title", ""),
        structure="/StructTreeRoot" in r,
        marked=bool(r.get("/MarkInfo") and r["/MarkInfo"].get("/Marked")),
        outlines="/Outlines" in r,
        metadata="/Metadata" in r,
        viewer_title=bool(
            r.get("/ViewerPreferences")
            and r["/ViewerPreferences"].get("/DisplayDocTitle")
        ),
        form="/AcroForm" in r,
        scope="카탈로그 구조 신호만 검사합니다. 접근성 인증 결과가 아닙니다.",
    )


def compare(a):
    import pypdfium2 as pdfium
    from PIL import ImageChops

    docs = [operations.as_pdf(a[k]) for k in ("path", "other")]
    pages = max(len(p.pages) for p in docs)
    start = a.get("page", 1) - 1
    if start >= pages:
        raise ValueError("페이지를 확인하세요.")
    result = []
    with pdfium.PdfDocument(a["path"]) as l, pdfium.PdfDocument(a["other"]) as r:
        for i in range(start, min(pages, start + a.get("count", 10))):
            if i >= min(len(l), len(r)):
                result.append(
                    dict(page=i + 1, change="added" if i >= len(l) else "removed")
                )
                continue
            left, right = l[i], r[i]
            images = [
                page.render(scale=1050 / max(page.get_size())).to_pil().convert("RGB")
                for page in (left, right)
            ]
            diff = (
                ImageChops.difference(*images).getbbox()
                if images[0].size == images[1].size
                else None
            )
            changed = left.get_size() != right.get_size()
            text = docs[0].pages[i].extract_text() != docs[1].pages[i].extract_text()
            if changed or text or diff:
                result.append(
                    dict(
                        page=i + 1,
                        size_changed=changed,
                        text_changed=text,
                        box=[round(v / s, 5) for v, s in zip(diff, images[0].size * 2)]
                        if diff
                        else None,
                    )
                )
    return dict(
        total_pages=pages,
        changes=result,
        first=start + 1,
        last=min(pages, start + a.get("count", 10)),
    )


def pdf_fields(a):
    pdf = operations.as_pdf(a["path"])
    return dict(
        fields=[
            operations.field_info(k, f) for k, f in (pdf.get_fields() or {}).items()
        ]
    )


def profile(a, target):
    expect(target, ".json")
    if not a["output"].lower().endswith(".profile.json"):
        raise ValueError("출력은 .profile.json 파일이어야 합니다.")
    known = {
        f["name"]: f["value"] for f in pdf_fields(a)["fields"] if f["value"] is not None
    }
    fields = a.get("fields", known)
    if not fields or set(fields) - set(known):
        raise ValueError("입력 필드를 확인하세요.")
    target.write_text(
        json.dumps(
            dict(schema="oxxultus.pdf.values/1", fields=fields), ensure_ascii=False
        ),
        encoding="utf8",
    )
    return dict(count=len(fields))


def load_profile(a):
    p = source(a)
    if p.stat().st_size > 1_000_000 or not p.name.lower().endswith(".profile.json"):
        raise ValueError("프로필 파일을 확인하세요.")
    obj = json.loads(p.read_text(encoding="utf8"))
    if (
        obj.get("schema") != "oxxultus.pdf.values/1"
        or not isinstance(obj.get("fields"), dict)
        or any(not isinstance(v, str) for v in obj["fields"].values())
    ):
        raise ValueError("잘못된 프로필입니다.")
    return obj


def fill_profile(a, target):
    fields = load_profile(dict(path=a["profile"]))["fields"]
    return operations.pdf_write(
        dict(path=a["path"], fields={**fields, **a.get("fields", {})}), target
    )


def set_metadata(a, target):
    from pypdf import PdfWriter

    expect(target, ".pdf")
    pdf = operations.as_pdf(a["path"])
    operations.unsigned(pdf)
    if not a["metadata"]:
        raise ValueError("변경할 속성이 없습니다.")
    w = PdfWriter(clone_from=pdf)
    w.add_metadata({"/" + k.title(): v for k, v in a["metadata"].items()})
    w.write(target)
    return dict(pages=len(w.pages))


def split(a, target):
    from pypdf import PdfWriter

    expect(target, ".zip")
    pdf = operations.as_pdf(a["path"])
    operations.unsigned(pdf)
    if ("interval" in a) == ("groups" in a):
        raise ValueError("interval 또는 groups 중 하나를 사용하세요.")
    n = len(pdf.pages)
    if "interval" in a:
        step = a["interval"]
        groups = [list(range(i + 1, min(i + step, n) + 1)) for i in range(0, n, step)]
    else:
        groups = a["groups"]
    if not groups or len(groups) > 200 or sum(map(len, groups)) > 1500:
        raise ValueError("200개 파일, 1,500쪽 이내로 지정하세요.")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for i, g in enumerate(groups, 1):
            if max(g) > n:
                raise ValueError("페이지 범위를 벗어났습니다.")
            w = PdfWriter()
            w.append(pdf, pages=[j - 1 for j in g], import_outline=False)
            buf = BytesIO()
            w.write(buf)
            z.writestr(f"part-{i:03d}.pdf", buf.getvalue())
            if target.stat().st_size > 100 * 1024 * 1024:
                raise ValueError("결과가 100MB를 초과합니다.")
    return dict(files=len(groups))


def verify_table(a):
    p = source(a)
    if p.suffix.lower() != ".pdf" or digest(p) != a["source_sha256"]:
        raise ValueError("PDF 원본 버전을 확인하세요.")
    rows = list(
        islice(operations.tables(p, {"pages": [a["page"]]}), a["table"] - 1, a["table"])
    )
    if not rows:
        raise ValueError("대상 표가 없습니다.")
    rows = rows[0]["rows"]
    results = []
    for c in a["cells"]:
        r, k = c["row"] - 1, c["column"] - 1
        if r >= len(rows) or k >= len(rows[r]):
            raise ValueError("셀 범위를 벗어났습니다.")
        actual = rows[r][k]
        results.append(
            dict(
                row=r + 1,
                column=k + 1,
                actual=actual,
                match=actual is not None and norm(actual) == norm(c["value"]),
            )
        )
    return dict(verified=all(t["match"] for t in results), cells=results)


def list_profiles(a):
    return listing(a, True)
