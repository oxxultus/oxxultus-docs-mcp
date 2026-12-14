from core.xml import node, tag, text_runs


def apply_font(d, element, nodes, style, cache):
    color = style.get("color", "").lstrip("#").upper()
    pt = style.get("size")
    bold = style.get("bold")
    for r in text_runs(nodes):
        pr = node(r, "rPr", True)
        if bold is not None:
            node(pr, "b").set(tag(pr, "val"), str(int(bold)))
        if color:
            c = node(pr, "color")
            c.attrib.clear()
            c.set(tag(pr, "val"), color)
        if pt:
            node(pr, "sz").set(tag(pr, "val"), str(round(pt * 2)))
