import csv
import io
import json

from core.files import digest, path_of, verify
from formats.hangul.conversion import hangul


def rows_of(source):
    if isinstance(source, list):
        data = source
    else:
        p = verify(path_of(source["path"]))
        ext = p.suffix.lower()
        if ext == ".xlsx":
            from formats.excel.read import read_rows

            data = read_rows(p, source)
        elif ext in {".csv", ".tsv", ".json"}:
            raw = p.read_bytes()
            try:
                s = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                s = raw.decode("cp949")
            data = (
                json.loads(s)
                if ext == ".json"
                else list(
                    csv.reader(io.StringIO(s), delimiter="\t" if ext == ".tsv" else ",")
                )
            )
            if isinstance(data, dict):
                data = [data]
        else:
            raise ValueError("XLSX, CSV, TSV, JSON 데이터를 사용하세요.")
    if not isinstance(data, list) or not data:
        raise ValueError("데이터가 비어 있습니다.")
    if all(isinstance(r, dict) for r in data):
        keys = list(dict.fromkeys(k for row in data for k in row))
        data = [keys] + [[r.get(k) for k in keys] for r in data]
    if not all(isinstance(r, list) for r in data):
        raise ValueError("행 배열이나 레코드 목록을 전달하세요.")
    width = max(map(len, data))
    if not width or width * len(data) > 200000:
        raise ValueError("표는 1~200,000셀을 지원합니다.")
    return [r + [None] * (width - len(r)) for r in data]


def read_data(a):
    p = verify(path_of(a["path"]))
    ext = p.suffix.lower()
    offset = max(int(a.get("offset", 0)), 0)
    limit = min(500, max(1, int(a.get("limit", 80))))
    info = {"sha256": digest(p)}
    if ext == ".xlsx":
        from formats.excel.read import sheets

        info["sheets"] = sheets(p)
    if ext in {".pptx", ".hwpx", ".docx"}:
        from templates.patch import inspect

        return inspect(a)
    if ext in {".txt", ".md"}:
        rows = p.read_text(encoding="utf-8-sig").splitlines()
    elif ext == ".pdf":
        from pypdf import PdfReader

        pdf = PdfReader(p)
        return dict(
            info,
            total=len(pdf.pages),
            offset=offset,
            pages=[
                pdf.pages[i].extract_text()
                for i in range(offset, min(len(pdf.pages), offset + limit))
            ],
        )
    elif ext == ".hwp":
        rows = json.loads(hangul(p, "text"))
    else:
        rows = rows_of(a)
    return dict(
        info, total=len(rows), offset=offset, rows=rows[offset : offset + limit]
    )
