from math import ceil
from textwrap import wrap

from core.content import grid, weights


def create(path, title, sections, accent):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    def style(p, size, bold, color):
        p.font.name = "맑은 고딕"
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = RGBColor.from_string(color)

    def box(slide, label, left, top, width, height, size, bold=False, color="203547"):
        t = slide.shapes.add_textbox(
            *(Inches(n) for n in (left, top, width, height))
        ).text_frame
        t.word_wrap = True
        t.text = label
        t.auto_size = None
        for p in t.paragraphs:
            style(p, size, bold, color)

    def new(heading, suffix=""):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        box(s, title if heading else "", 0.6, 0.28, 11.4, 0.43, 12, True, accent)
        box(
            s,
            (heading or title) + suffix,
            0.58,
            0.77,
            12.1,
            0.85,
            27 if len(heading or title) < 30 else 21,
            True,
        )
        box(s, str(len(prs.slides)), 12.12, 6.96, 0.8, 0.3, 11, True, accent)
        return s

    for heading, paras, data in sections:
        lines = [
            s for p in paras for line in p.splitlines() for s in wrap(line, 43) or [""]
        ]
        for i in range(0, len(lines), 9):
            if data and len(lines) <= 2:
                break
            box(new(heading), "\n".join(lines[i : i + 9]), 0.62, 1.95, 12, 4.9, 19)
        if not data:
            if not lines:
                new(heading)
            continue
        rows = grid(data)
        n = len(rows[0])
        if n > 10:
            raise ValueError("발표 표는 10열 이하로 나누세요.")
        intro = "\n".join(lines) if len(lines) <= 2 else ""
        widths = weights(rows)
        font = 13 if n <= 6 else 11
        chunks = []
        chunk = []
        used = 0

        def height(row):
            return 0.2 + 0.24 * max(
                sum(
                    max(1, ceil(len(line) / max(3, int(12 * w * 72 / font) - 1)))
                    for line in v.split("\n")
                )
                for v, w in zip(row, widths)
            )

        available = 6.88 - (2.62 if intro else 1.82) - height(rows[0])
        for row in rows[1:]:
            h = height(row)
            if h > available:
                raise ValueError(
                    "한 행이 슬라이드보다 깁니다. 내용을 요약하거나 표를 나누세요."
                )
            if used + h > available:
                chunks.append(chunk)
                chunk = []
                used = 0
            chunk.append(row)
            used += h
        chunks.append(chunk)
        for idx, part in enumerate(chunks):
            s = new(
                heading,
                "  (" + str(idx + 1) + "/" + str(len(chunks)) + ")"
                if len(chunks) > 1
                else "",
            )
            if intro:
                box(s, intro, 0.62, 1.59, 12, 0.9, 16)
            matrix = [rows[0], *part]
            table = s.shapes.add_table(
                len(matrix),
                n,
                Inches(0.67),
                Inches(2.62 if intro else 1.82),
                Inches(12),
                Inches(4.5),
            ).table
            for j, w in enumerate(widths):
                table.columns[j].width = Inches(12 * w)
            for i, row in enumerate(matrix):
                table.rows[i].height = Inches(
                    max(height(row), min(0.72, (4.1 if intro else 4.9) / len(matrix)))
                )
                for j, v in enumerate(row):
                    c = table.cell(i, j)
                    c.text = v
                    c.vertical_anchor = MSO_ANCHOR.MIDDLE
                    c.fill.solid()
                    c.fill.fore_color.rgb = RGBColor.from_string(
                        accent if not i else "EDF3F7" if i % 2 else "FFFFFF"
                    )
                    for p in c.text_frame.paragraphs:
                        style(p, font, not i, "FFFFFF" if not i else "203547")
    prs.save(path)
    return len(prs.slides)


def add_slide(prs, heading):
    from pptx.util import Pt

    layout = min(prs.slide_layouts, key=lambda layout: len(layout.placeholders))
    slide = prs.slides.add_slide(layout)
    w = prs.slide_width
    h = prs.slide_height
    t = slide.shapes.add_textbox(
        int(0.055 * w), int(0.05 * h), int(0.88 * w), int(0.13 * h)
    )
    p = t.text_frame.paragraphs[0]
    p.text = heading
    p.font.size = Pt(23)
    p.font.bold = True
    p.font.name = "맑은 고딕"
    return slide


def insert_chart(p, target, kind, title, data):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    prs = Presentation(p)
    slide = add_slide(prs, title)
    values = CategoryChartData()
    values.categories = [str(r[0]) for r in data[1:]]
    for j in range(1, len(data[0])):
        values.add_series(str(data[0][j]), [r[j] for r in data[1:]])
    w, h = prs.slide_width, prs.slide_height
    chart = slide.shapes.add_chart(
        XL_CHART_TYPE.LINE_MARKERS
        if kind == "line"
        else XL_CHART_TYPE.COLUMN_CLUSTERED,
        int(w * 0.05),
        int(h * 0.2),
        int(w * 0.9),
        int(h * 0.72),
        values,
    ).chart
    chart.has_legend = len(data[0]) > 2
    prs.save(target)
    return {"slide": len(prs.slides), "categories": len(data) - 1}


def insert_image(a, p, target, buf, mm, ratio):
    from pptx import Presentation
    from pptx.util import Mm

    doc = Presentation(p)
    if "slide" in a:
        if a["slide"] > len(doc.slides):
            raise ValueError("슬라이드 번호가 범위를 벗어났습니다.")
        slide = doc.slides[a["slide"] - 1]
    else:
        slide = add_slide(doc, a.get("title", ""))
    w = int(min(Mm(mm), doc.slide_width * 0.9, doc.slide_height * 0.72 / ratio))
    slide.shapes.add_picture(
        buf,
        (doc.slide_width - w) // 2,
        int(doc.slide_height * 0.56 - w * ratio * 0.5),
        width=w,
    )
    doc.save(target)
