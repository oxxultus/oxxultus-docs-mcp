from copy import deepcopy

from core.xml import node


def apply_font(d, element, nodes, style, cache):
    color = style.get("color", "").lstrip("#").upper()
    pt = style.get("size")
    bold = style.get("bold")
    key = tuple(sorted(style.items()))
    name = "xl/styles.xml"
    styles = d.root(name)
    xfs = styles.find("{*}cellXfs")
    fonts = styles.find("{*}fonts")
    idx = int(element.get("s", "0"))
    if (idx, key) not in cache:
        xf = deepcopy(xfs[idx])
        f = deepcopy(fonts[int(xf.get("fontId", "0"))])
        if pt:
            node(f, "sz").set("val", str(pt))
        if color:
            c = node(f, "color")
            c.attrib.clear()
            c.set("rgb", "FF" + color)
        if bold is not None:
            node(f, "b").set("val", "1" if bold else "0")
        xf.set("fontId", str(len(fonts)))
        xf.set("applyFont", "1")
        fonts.append(f)
        fonts.set("count", str(len(fonts)))
        cache[idx, key] = str(len(xfs))
        xfs.append(xf)
        xfs.set("count", str(len(xfs)))
    element.set("s", cache[idx, key])
    d.dirty.add(name)
    return
