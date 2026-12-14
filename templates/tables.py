"""Table templates share the same address space as inspect_document."""

import re
import zipfile
from collections import Counter
from copy import deepcopy

from lxml import etree as E
from openpyxl.utils import coordinate_to_tuple, get_column_letter, range_boundaries

from core.files import digest, norm, path_of, verify
from core.xml import local, parent, tag
from templates.patch import Package

CELL = re.compile(r"(.+/table\d+)/R([1-9]\d*)C([1-9]\d*)(?:/p1)?")
FIELD = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
LABEL = re.compile(r"[가-힣][가-힣a-zA-Z0-9 ().·/_-]{0,39}")


def address(d, anchor):
    if d.ext == ".xlsx":
        sheet, sep, ref = anchor.rpartition("!")
        if sep and sheet in d.sheets and re.fullmatch("[A-Z]{1,3}[1-9][0-9]{0,6}", ref):
            return sheet, *coordinate_to_tuple(ref)
    elif m := CELL.fullmatch(anchor):
        return m[1], int(m[2]), int(m[3])
    raise ValueError("표의 첫 입력 셀 ID를 확인하세요. " + anchor)


def cell_id(d, base, r, c):
    if d.ext == ".xlsx":
        return f"{base}!{get_column_letter(c)}{r}"
    return f"{base}/R{r}C{c}/p1"


def blocked(d, ident):
    if d.ext == ".xlsx":
        sheet, r, c = address(d, ident)
        if not hasattr(d, "_protected_ranges"):
            d._protected_ranges = {}
        if sheet not in d._protected_ranges:
            root = d.root(d.sheets[sheet])
            ranges = root.findall(".//{*}mergeCell") + root.findall(".//{*}f[@ref]")
            d._protected_ranges[sheet] = [
                range_boundaries(e.get("ref")) for e in ranges
            ]
        if any(
            x <= c <= xx and y <= r <= yy for x, y, xx, yy in d._protected_ranges[sheet]
        ):
            return True
        return ident in d.targets and d.targets[ident][1].find("{*}f") is not None
    if ident not in d.targets:
        return True
    tc = parent(d.targets[ident][1], "tc")
    if tc is None:
        return False
    return complex_cell(tc)


def complex_cell(tc):
    if tc.get("protect") == "1" or len(tc.findall(".//{*}p")) != 1:
        return True
    if any(tc.get(k, "0") in ("1", "true") for k in ("hMerge", "vMerge")):
        return True
    if any(tc.get(k, "1") != "1" for k in ("rowSpan", "gridSpan")):
        return True
    for el in tc.iter("*"):
        name = local(el.tag)
        if name in {
            "vMerge",
            "hMerge",
            "tbl",
            "fld",
            "fldSimple",
            "fldChar",
            "fieldBegin",
            "drawing",
            "object",
            "pic",
            "ctrl",
            "sdt",
            "hyperlink",
            "formula",
        }:
            return True
        if name == "gridSpan" and el.get(tag(el, "val")) != "1":
            return True
        if name == "cellSpan" and any(el.get(k) != "1" for k in ("rowSpan", "colSpan")):
            return True
    return False


def label_key(value):
    return norm(value).strip().rstrip(":：").strip()


def candidates(d):
    pairs = []
    for ident, (_, _, _, value) in d.targets.items():
        key = label_key(value)
        if not LABEL.fullmatch(key) or (d.ext != ".xlsx" and not CELL.fullmatch(ident)):
            continue
        base, r, c = address(d, ident)
        if d.ext == ".xlsx" and c >= 16384:
            continue
        dest = cell_id(d, base, r, c + 1)
        if d.ext != ".xlsx" and dest not in d.targets:
            continue
        old = d.targets[dest][3] if dest in d.targets else ""
        pairs.append(
            dict(
                kind="label",
                key=key,
                label_id=ident,
                id=dest,
                value=old,
                protected=blocked(d, ident) or blocked(d, dest),
            )
        )
    counts = Counter(p["key"] for p in pairs)
    for p in pairs:
        p["unique"] = counts[p["key"]] == 1
        p["writable"] = p["unique"] and not p["protected"] and not p["value"].strip()
    return pairs


def parse_form(a):
    p = verify(path_of(a["path"]))
    with zipfile.ZipFile(p) as z:
        d = Package(p, z)
        items = [
            dict(kind="placeholder", key=norm(m[1]), id=i, protected=blocked(d, i))
            for i, (_, _, _, v) in d.targets.items()
            for m in FIELD.finditer(v)
        ]
        items.extend(candidates(d))
    offset, limit = a.get("offset", 0), a.get("limit", 100)
    return dict(
        sha256=digest(p),
        total=len(items),
        offset=offset,
        items=items[offset : offset + limit],
    )


def fill_labels(d, a, used, original):
    labels = a.get("labels", {})
    if not labels:
        return
    pairs = {p["key"]: p for p in original}
    for name, value in labels.items():
        entry = pairs.get(label_key(name))
        if not entry or not entry["unique"]:
            raise ValueError("라벨이 없거나 여러 곳에 있습니다. " + name)
        ident = entry["id"]
        if (
            entry["protected"]
            or ident in used
            or (not entry["writable"] and not a.get("overwrite_labels"))
        ):
            raise ValueError("라벨 옆 셀을 보존했습니다. " + ident)
        d.apply(dict(id=ident, value=value))
        used.add(ident)


def distribute(values, count):
    # Keep the frame width (and slide height) exactly, including rounding.
    total = sum(values)
    if min(values) <= 0:
        raise ValueError("셀 크기가 0인 표는 확장할 수 없습니다.")
    weights = values + [values[-1]] * (count - len(values))
    denom = sum(weights)
    sizes = [v * total // denom for v in weights]
    sizes[-1] += total - sum(sizes)
    if min(sizes) < 1:
        raise ValueError("표 크기를 초과했습니다.")
    return list(map(str, sizes))


def clone(source, ids):
    copy = deepcopy(source)
    for el in copy.iter("*"):
        name = local(el.tag)
        if name in {
            "br",
            "tab",
            "cr",
            "sym",
            "bookmarkStart",
            "bookmarkEnd",
            "ins",
            "del",
            "pict",
            "ole",
            "equation",
            "line",
            "rect",
            "container",
            "shape",
            "chart",
            "rowId",
            "colId",
        }:
            raise ValueError("복합 개체가 포함된 표는 확장할 수 없습니다.")
        if name == "t":
            el.text = ""
        if name == "tc" and el.get("name"):
            el.set("name", "")
        if name in {"linesegarray", "tblHeader"}:
            el.getparent().remove(el)
        for attr, value in el.attrib.items():
            key = E.QName(attr).localname
            if not value or key not in {"id", "paraId", "textId"}:
                continue
            if name not in {"p", "subList", "tr"}:
                raise ValueError("식별자가 포함된 복합 표는 확장할 수 없습니다.")
            number = len(ids) + 1
            while True:
                new = str(number) if key == "id" else f"{number:08X}"
                if new not in ids:
                    break
                number += 1
            ids.add(new)
            el.set(attr, new)
    return copy


def grow_grid(d, base, rows, cols):
    first = cell_id(d, base, 1, 1)
    if first not in d.targets:
        raise ValueError("표를 찾을 수 없습니다. " + base)
    part, paragraph, _, _ = d.targets[first]
    tbl = parent(paragraph, "tbl")
    trs = tbl.findall("{*}tr")
    cells = [tr.findall("{*}tc") for tr in trs]
    h, w = len(trs), len(cells[0])
    rows, cols = max(h, rows), max(w, cols)
    if rows * cols > 20000 or cols > 63:
        raise ValueError("표 확장은 20,000셀, 63열까지 지원합니다.")
    if any(len(row) != w or any(complex_cell(tc) for tc in row) for row in cells):
        raise ValueError("병합·중첩·복합 표는 확장할 수 없습니다.")
    if (rows, cols) == (h, w):
        return
    ids = {
        v
        for root in d.parts.values()
        for el in root.iter("*")
        for k, v in el.attrib.items()
        if E.QName(k).localname in {"id", "paraId", "textId"}
    }
    hw = d.ext == ".hwpx"
    ppt = d.ext == ".pptx"
    if hw:
        for i, row in enumerate(cells):
            for j, tc in enumerate(row):
                addr = tc.find("{*}cellAddr")
                if addr is None or (addr.get("rowAddr"), addr.get("colAddr")) != (
                    str(i),
                    str(j),
                ):
                    raise ValueError("한글 표 셀 주소를 확인하세요.")
        widths = [int(tc.find("{*}cellSz").get("width")) for tc in cells[0]]
        tbl.set("rowCnt", str(rows))
        tbl.set("colCnt", str(cols))
        size = tbl.find("{*}sz")
        height = max(int(tc.find("{*}cellSz").get("height")) for tc in cells[-1])
        size.set("height", str(int(size.get("height")) + height * (rows - h)))
    else:
        grid = tbl.find("{*}tblGrid")
        columns = grid.findall("{*}gridCol") if grid is not None else []
        if len(columns) != w:
            raise ValueError("표 열 정의가 일치하지 않습니다.")
        key = "w" if ppt else tag(grid, "w")
        widths = [int(col.get(key, "0")) for col in columns]
        for _ in range(cols - w):
            grid.append(clone(columns[-1], ids))
        if cols > w:
            for col, size in zip(grid.findall("{*}gridCol"), distribute(widths, cols)):
                col.set(key, size)
    sizes = distribute(widths, cols) if cols > w else None
    heights = (
        distribute([int(tr.get("h")) for tr in trs], rows) if ppt and rows > h else None
    )
    for _ in range(rows - h):
        new = clone(trs[h - 1], ids)
        trs[-1].addnext(new)
        trs.append(new)
    for i, tr in enumerate(trs):
        if heights:
            tr.set("h", heights[i])
        row = tr.findall("{*}tc")
        for _ in range(cols - w):
            new = clone(row[w - 1], ids)
            row[-1].addnext(new)
            row.append(new)
        for j, tc in enumerate(row):
            if hw:
                tc.find("{*}cellAddr").attrib.update(
                    {"rowAddr": str(i), "colAddr": str(j)}
                )
                if sizes:
                    tc.find("{*}cellSz").set("width", sizes[j])
            elif sizes and not ppt:
                width = tc.find("./{*}tcPr/{*}tcW")
                if width is not None:
                    width.set(tag(width, "type"), "dxa")
                    width.set(tag(width, "w"), sizes[j])
            if i >= h or j >= w:
                p = tc.find(".//{*}p")
                ident = cell_id(d, base, i + 1, j + 1)
                d.targets[ident] = (part, p, list(p.iter(tag(p, "t"))), "")
    d.dirty.add(part)


def prepare(d, anchor, height, width, grow):
    base, y, x = address(d, norm(anchor))
    last_r, last_c = y + height - 1, x + width - 1
    if min(height, width) < 1 or height * width > 200000:
        raise ValueError("표는 200,000셀까지 지원합니다.")
    if d.ext == ".xlsx":
        if last_r > 1048576 or last_c > 16384:
            raise ValueError("셀 주소가 범위를 벗어났습니다.")
        if grow:
            part = d.sheets[base]
            if d.root(part).find("{*}tableParts") is not None:
                raise ValueError("구조화된 표가 있는 시트는 확장할 수 없습니다.")
            for r in range(y, last_r + 1):
                for c in range(x, last_c + 1):
                    ident = cell_id(d, base, r, c)
                    if blocked(d, ident):
                        raise ValueError("병합 셀 또는 수식 보호 중입니다. " + ident)
                    if ident in d.targets:
                        continue
                    d.missing_cell(ident)
                    for rr, cc in ((r - 1, c), (r, c - 1)):
                        if (
                            rr >= y
                            and cc >= x
                            and (src := d.targets.get(cell_id(d, base, rr, cc)))
                        ):
                            if "s" in src[1].attrib:
                                d.targets[ident][1].set("s", src[1].get("s"))
                            break
                    d.dirty.add(part)
    elif grow:
        grow_grid(d, base, last_r, last_c)
    return base, y, x


def expand_table(a, target):
    p = verify(path_of(a["path"]))
    if target.suffix != p.suffix.lower():
        raise ValueError("입출력 형식을 일치시키세요.")
    with zipfile.ZipFile(p) as z:
        d = Package(p, z)
        prepare(d, a["anchor"], a["rows"], a["columns"], True)
        if not d.dirty:
            raise ValueError("이미 요청 범위를 포함하는 표입니다.")
        d.save(target)
        return dict(changed_parts=sorted(d.dirty))
