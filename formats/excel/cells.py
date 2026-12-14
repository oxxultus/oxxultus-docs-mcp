from lxml import etree as E
from openpyxl.utils import coordinate_to_tuple, get_column_letter

from core.files import norm
from core.xml import local, tag, value


def index(package):
    import posixpath

    wb = package.root("xl/workbook.xml")
    rels = {
        r.get("Id"): posixpath.normpath(posixpath.join("xl", r.get("Target"))).lstrip(
            "/"
        )
        for r in package.root("xl/_rels/workbook.xml.rels")
    }
    strings = []
    if "xl/sharedStrings.xml" in package.z.namelist():
        strings = [
            value(t.findall(".//{*}t"))
            for t in package.root("xl/sharedStrings.xml").findall("{*}si")
        ]
    package.sheets = {}
    for sheet in wb.findall("./{*}sheets/{*}sheet"):
        name = norm(sheet.get("name"))
        part = rels[next(v for k, v in sheet.attrib.items() if k.endswith("}id"))]
        if "worksheets/" not in part:
            continue
        package.sheets[name] = part
        for c in package.root(part).findall("./{*}sheetData/{*}row/{*}c"):
            typ = c.get("t")
            v = c.findtext("{*}v", "")
            if c.find("{*}f") is not None:
                v = "=" + c.findtext("{*}f", "")
            elif typ == "s":
                v = strings[int(v)]
            elif typ == "inlineStr":
                v = value(c.findall(".//{*}t"))
            package.targets[name + "!" + c.get("r")] = (part, c, [], v)


def missing_cell(package, ident):
    name, ref = ident.rsplit("!", 1)
    r, c = coordinate_to_tuple(ref)
    if not 1 <= r <= 1048576 or not 1 <= c <= 16384:
        raise ValueError("셀 주소가 범위를 벗어났습니다.")
    part = package.sheets[name]
    root = package.root(part)
    sheet = root.find("{*}sheetData")
    row = sheet.find('./{*}row[@r="' + str(r) + '"]')
    if row is None:
        row = E.Element(tag(sheet, "row"), r=str(r))
        sheet.insert(
            next(
                (i for i, old in enumerate(sheet) if int(old.get("r")) > r),
                len(sheet),
            ),
            row,
        )
    cell = E.Element(tag(row, "c"), r=ref)
    row.insert(
        next(
            (
                i
                for i, e in enumerate(row)
                if local(e) == "c" and coordinate_to_tuple(e.get("r"))[1] > c
            ),
            len(row),
        ),
        cell,
    )
    dim = root.find("{*}dimension")
    if dim is not None:
        from openpyxl.utils.cell import range_boundaries

        a, b, x, y = range_boundaries(dim.get("ref"))
        dim.set(
            "ref",
            f"{get_column_letter(min(a, c))}{min(b, r)}:{get_column_letter(max(c, x))}{max(r, y)}",
        )
    package.targets[ident] = (part, cell, [], "")


def replace(element, change, ident, raw):
    if element.find("{*}f") is not None and not change.get("replace_formula"):
        raise ValueError("수식 보호 중입니다. " + ident)
    for e in list(element):
        if local(e) in {"is", "f", "v"}:
            element.remove(e)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        element.set("t", "n")
        E.SubElement(element, tag(element, "v")).text = str(raw)
    else:
        element.set("t", "inlineStr")
        new = E.SubElement(E.SubElement(element, tag(element, "is")), tag(element, "t"))
        new.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        new.text = "" if raw is None else str(raw)


def edited_value(path, ident, content):
    """Keep numeric cells numeric. Never interpret text as a formula."""
    import math
    import re
    import zipfile
    from pathlib import Path
    from templates.patch import Package

    with zipfile.ZipFile(path) as archive:
        item = Package(Path(path), archive).targets.get(ident)
        if not item:
            raise ValueError("목록에 있는 셀을 선택하세요.")
        cell = item[1]
        if (
            cell.get("t", "n") == "n"
            and item[3]
            and re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?", content)
        ):
            if len(content.replace("-", "").replace(".", "")) > 15:
                raise ValueError("15자리를 초과하는 값은 텍스트 셀에 입력하세요.")
            value = float(content) if "." in content else int(content)
            if math.isfinite(value):
                return value
    return content
