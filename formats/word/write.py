from core.content import grid, weights


def create(path, title, sections, accent):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    page = doc.sections[0]
    page.page_width = Cm(21)
    page.page_height = Cm(29.7)
    page.left_margin = page.right_margin = Cm(2.1)
    page.top_margin = page.bottom_margin = Cm(2)
    for style, size, color in [
        ("Normal", 10.5, "263442"),
        ("Title", 23, accent),
        ("Heading 1", 15, accent),
    ]:
        s = doc.styles[style]
        s.font.name = "맑은 고딕"
        s.font.size = Pt(size)
        s.font.color.rgb = RGBColor.from_string(color)
        s.element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    doc.add_heading(title, 0)
    for heading, paragraphs, data in sections:
        if heading:
            doc.add_heading(heading, 1)
        for line in paragraphs:
            doc.add_paragraph(line)
        if not data:
            continue
        rows = grid(data)
        t = doc.add_table(rows=len(data), cols=len(data[0]))
        t.style = "Table Grid"
        t.autofit = False
        widths = weights(rows)
        for col, w in zip(t.columns, widths):
            col.width = Cm(16.8 * w)
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for i, (tr, row) in enumerate(zip(t.rows, rows)):
            for c, value, w in zip(tr.cells, row, widths):
                c.width = Cm(16.8 * w)
                sh = OxmlElement("w:shd")
                sh.set(
                    qn("w:fill"), accent if not i else "F0F5F8" if i % 2 else "FFFFFF"
                )
                c._tc.get_or_add_tcPr().append(sh)
                p = c.paragraphs[0]
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.space_before = Pt(4)
                r = p.add_run(value)
                r.font.size = Pt(9)
                r.bold = not i
                if not i:
                    r.font.color.rgb = RGBColor.from_string("FFFFFF")
    doc.save(path)


def insert_image(a, p, target, buf, mm, ratio):
    from docx import Document
    from docx.shared import Mm

    doc = Document(p)
    doc.add_picture(buf, width=Mm(mm))
    doc.save(target)
