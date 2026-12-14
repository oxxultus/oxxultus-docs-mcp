from core.files import norm


def read_rows(p, source):
    from openpyxl import load_workbook
    from openpyxl.utils import range_boundaries

    wb = load_workbook(
        p,
        read_only=True,
        data_only=not source.get("formulas"),
        keep_links=False,
    )
    try:
        name = source.get("sheet")
        sh = (
            next((s for s in wb if norm(s.title) == norm(name)), None)
            if name
            else wb.worksheets[0]
        )
        if sh is None:
            raise ValueError("시트를 찾을 수 없습니다.")
        a, b, c, d = (
            range_boundaries(source["range"])
            if source.get("range")
            else (1, 1, sh.max_column, sh.max_row)
        )
        if (
            not all([a, b, c, d])
            or a > c
            or b > d
            or (d - b + 1) * (c - a + 1) > 200000
            or d > 1048576
            or c > 16384
        ):
            raise ValueError("20만 셀 이하의 A1:D20 형식 범위를 지정하세요.")
        data = [
            list(r)
            for r in sh.iter_rows(
                min_row=b, max_row=d, min_col=a, max_col=c, values_only=True
            )
        ]
    finally:
        wb.close()
    return data


def sheets(p):
    from openpyxl import load_workbook

    b = load_workbook(p, read_only=True, keep_links=False)
    try:
        return [dict(name=s.title, rows=s.max_row, columns=s.max_column) for s in b]
    finally:
        b.close()
