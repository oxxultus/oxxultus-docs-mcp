from core.content import grid, weights


def create(path, title, sections, accent):
    from hwpx import HwpxDocument

    doc = HwpxDocument.new()

    def head(label, size):
        run = doc.add_paragraph(label).runs[0]
        run.size = size
        run.bold = True
        run.color = "#" + accent

    head(title, 19)
    for heading, paragraphs, data in sections:
        if heading:
            head(heading, 14)
        for line in paragraphs:
            doc.add_paragraph(line)
        if data:
            rows = grid(data)
            for start in range(1, max(2, len(rows)), 18):
                part = [rows[0], *rows[start : start + 18]]
                table = doc.add_table(len(part), len(part[0]))
                widths = [int(w * table.width) for w in weights(rows)]
                widths[-1] += table.width - sum(widths)
                table.set_column_widths(widths)
                for i, row in enumerate(part):
                    for j, v in enumerate(row):
                        c = table.cell(i, j)
                        c.set_text(v)
                        if not i:
                            table.set_cell_shading(i, j, "#E1EDF4")
                            if c.paragraphs and c.paragraphs[0].runs:
                                c.paragraphs[0].runs[0].bold = True
                doc.add_paragraph()
    doc.save(path)


def insert_image(a, p, target, buf, mm, ratio):
    from hwpx import HwpxDocument

    doc = HwpxDocument.open(p)
    doc.add_picture(buf.getvalue(), "png", width_mm=mm, height_mm=mm * ratio)
    doc.save(target)
