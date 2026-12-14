from copy import deepcopy

from lxml import etree as E

from core.xml import tag, text_runs


def font_refs(header, family):
    # Font IDs are local to each script. Keep existing definitions for other runs.
    refs = {}
    for group in header.findall(".//{*}fontface"):
        fonts = group.findall("{*}font")
        match = next((f for f in fonts if f.get("face") == family), None)
        if match is None:
            idx = max((int(f.get("id")) for f in fonts), default=-1) + 1
            match = E.SubElement(
                group,
                tag(group, "font"),
                id=str(idx),
                face=family,
                type="TTF",
                isEmbedded="0",
            )
            group.set("fontCnt", str(len(fonts) + 1))
        refs[group.get("lang").lower()] = match.get("id")
    if "hangul" not in refs:
        raise ValueError("한글 글꼴 목록이 없는 HWPX입니다.")
    return refs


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
            if family := style.get("family"):
                ref = f.find("{*}fontRef")
                if ref is None:
                    ref = E.Element(tag(f, "fontRef"))
                    f.insert(0, ref)
                ref.attrib.update(font_refs(d.root(name), family))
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
