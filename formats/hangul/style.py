from copy import deepcopy

from lxml import etree as E

from core.xml import tag, text_runs


def apply_font(d, element, nodes, style, cache):
    color = style.get("color", "").lstrip("#").upper()
    pt = style.get("size")
    bold = style.get("bold")
    key = tuple(sorted(style.items()))
    for r in text_runs(nodes):
        name = "Contents/header.xml"
        props = d.root(name).find(".//{*}charProperties")
        idx = r.get("charPrIDRef", "0")
        if (idx, key) not in cache:
            f = deepcopy(next(p for p in props if p.get("id") == idx))
            new_id = str(1 + max(int(p.get("id")) for p in props))
            f.set("id", new_id)
            if pt:
                f.set("height", str(round(pt * 100)))
            if color:
                f.set("textColor", "#" + color)
            if bold is not None:
                b = f.find("{*}bold")
                if bold and b is None:
                    marker = f.find("{*}underline")
                    f.insert(
                        f.index(marker) if marker is not None else len(f),
                        E.Element(tag(f, "bold")),
                    )
                if not bold and b is not None:
                    f.remove(b)
            props.append(f)
            props.set("itemCnt", str(len(props)))
            cache[idx, key] = new_id
        r.set("charPrIDRef", cache[idx, key])
        d.dirty.add(name)
        for old in element.findall("{*}linesegarray"):
            element.remove(old)
