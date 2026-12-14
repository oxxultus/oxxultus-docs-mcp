import re

from core.content import text
from core.files import check_input, norm


def create(path, title, sections, accent):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.title = title
    for heading, paragraphs, data in sections:
        s = wb.create_sheet(
            re.sub(r"[\\/*?:\[\]]", " ", heading or title).strip()[:31] or "자료"
        )
        s.sheet_view.showGridLines = False
        for i, row in enumerate(data or [[title]]):
            for j, v in enumerate(row):
                c = s.cell(i + 1, j + 1, v)
                if isinstance(v, str):
                    c.data_type = "s"
                c.font = Font(
                    name="맑은 고딕",
                    size=10,
                    bold=not i,
                    color="FFFFFF" if not i else "1F3342",
                )
                c.fill = PatternFill(
                    "solid",
                    fgColor=accent if not i else "F0F5F8" if i % 2 else "FFFFFF",
                )
                c.alignment = Alignment(vertical="center", wrap_text=True)
            s.row_dimensions[i + 1].height = max(
                24, 16 * max(1 + len(text(v)) // 25 for v in row)
            )
        for j, col in enumerate(s.columns, 1):
            s.column_dimensions[get_column_letter(j)].width = max(
                14, min(52, max(len(text(c.value)) * 1.8 for c in col) + 4)
            )
        if data:
            s.auto_filter.ref = s.dimensions
            s.freeze_panes = "A2"
        for line in paragraphs:
            cell = s.cell(s.max_row + 1, 1, line)
            cell.data_type = "s"
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.page_setup.fitToWidth = 1
        s.page_setup.fitToHeight = 0
    wb.save(path)


def sheet(wb, name):
    if not name:
        return wb.worksheets[0]
    for s in wb:
        if norm(s.title) == norm(name):
            return s
    raise ValueError("요청한 시트를 찾지 못했습니다.")


def summarize(a, target):
    from openpyxl import load_workbook
    from openpyxl.utils.cell import coordinate_to_tuple, range_boundaries

    p = check_input(a, target, {".xlsx"})
    wb = load_workbook(p)
    s = sheet(wb, a.get("sheet"))
    x, y, right, bottom = range_boundaries(a["range"])
    row, col = coordinate_to_tuple(a["cell"])
    if x > right or y > bottom or max(right, col) > 16384 or max(bottom, row) > 1048576:
        raise ValueError("범위가 올바르지 않습니다.")
    if x <= col <= right and y <= row <= bottom:
        raise ValueError("수식 셀이 계산 범위에 포함됩니다.")
    cell = s[a["cell"]]
    if cell.value is not None:
        raise ValueError("비어 있는 결과 셀을 지정하세요.")
    cell.value = "=" + a["operation"] + "(" + a["range"] + ")"
    wb.calculation.fullCalcOnLoad = True
    wb.save(target)
    return {
        "sheet": s.title,
        "cell": cell.coordinate,
        "formula": cell.value,
        "recalculate_on_open": True,
    }


def insert_chart(p, target, kind, title, data):
    from openpyxl import load_workbook
    from openpyxl.chart import BarChart, LineChart, Reference

    wb = load_workbook(p)
    sh = wb.create_sheet("차트 자료")
    for i, row in enumerate(data, 1):
        for j, val in enumerate(row, 1):
            c = sh.cell(i, j, val)
            if isinstance(val, str):
                c.data_type = "s"
    c = LineChart() if kind == "line" else BarChart()
    c.title = title
    c.width = 19
    c.height = 11
    c.add_data(
        Reference(sh, min_col=2, max_col=len(data[0]), min_row=1, max_row=len(data)),
        titles_from_data=True,
    )
    c.set_categories(Reference(sh, min_col=1, min_row=2, max_row=len(data)))
    if len(data[0]) == 2:
        c.legend = None
    sh.add_chart(c, sh.cell(2, len(data[0]) + 2).coordinate)
    wb.save(target)
    return {"sheet": sh.title, "categories": len(data) - 1}


def insert_image(a, p, target, buf, mm, ratio):
    from openpyxl import load_workbook
    from openpyxl.drawing.image import Image as ExcelImage

    doc = load_workbook(p)
    s = sheet(doc, a.get("sheet"))
    image = ExcelImage(buf)
    image.width = mm * 96 / 25.4
    image.height = image.width * ratio
    s.add_image(image, a.get("cell", "B2"))
    doc.save(target)
