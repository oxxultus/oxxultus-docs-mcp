from core.xml import local, node, text_runs


def apply_font(d, element, nodes, style, cache):
    color = style.get("color", "").lstrip("#").upper()
    pt = style.get("size")
    bold = style.get("bold")
    for r in text_runs(nodes):
        pr = node(r, "rPr", True)
        if pt:
            pr.set("sz", str(round(pt * 100)))
        if bold is not None:
            pr.set("b", str(int(bold)))
        if color:
            for child in list(pr):
                if local(child) in {
                    "noFill",
                    "solidFill",
                    "gradFill",
                    "pattFill",
                    "blipFill",
                    "grpFill",
                }:
                    pr.remove(child)
            fill = node(pr, "solidFill", True)
            node(fill, "srgbClr").set("val", color)
