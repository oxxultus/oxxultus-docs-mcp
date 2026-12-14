"""Page-relative selection, layout checks and structural presentation edits."""

import re
import unicodedata
from copy import deepcopy
from io import BytesIO
from itertools import combinations
from math import ceil

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Mm, Pt

from core.files import digest, path_of, verify


def shape_id(n, s):
    return f"slide{n}/shape{s.shape_id}"


def bounds(s):
    return tuple(int(x or 0) for x in (s.left, s.top, s.width, s.height))


def text_risk(s):
    if not s.has_text_frame or not s.text.strip():
        return False
    f = s.text_frame
    width = max(1, s.width - f.margin_left - f.margin_right) / 12700
    height = max(1, s.height - f.margin_top - f.margin_bottom) / 12700
    lines = 0
    for p in f.paragraphs:
        pt = max(
            (r.font.size.pt for r in p.runs if r.font.size),
            default=p.font.size.pt if p.font.size else 14,
        )
        units = sum(
            1 if unicodedata.east_asian_width(c) in "WF" else 0.54 for c in p.text
        )
        lines += max(1, ceil(units * pt / width)) * pt * 1.15
    return lines > height + 2


def geometry(prs, n):
    width, height = prs.slide_width, prs.slide_height
    shapes = prs.slides[n - 1].shapes
    no = 0
    for s in shapes:
        x, y, w, h = bounds(s)
        if not w or not h:
            continue

        def box(l, t, r, b):
            return [l / width, t / height, r / width, b / height]

        item = dict(
            id=shape_id(n, s),
            name=s.name,
            box=box(x, y, x + w, y + h),
            mm=[round(v / 36000, 2) for v in (x, y, w, h)],
            kind=s.shape_type.name,
            text=s.text[:120] if s.has_text_frame else "",
        )
        if s.has_table:
            no += 1
            item["table"] = f"slide{n}/table{no}"
            table = s.table
            top = y
            for i, row in enumerate(table.rows, 1):
                left = x
                for j, cell in enumerate(row.cells, 1):
                    if not cell.is_spanned:
                        cw = sum(
                            table.columns[k].width
                            for k in range(j - 1, j - 1 + cell.span_width)
                        )
                        ch = sum(
                            table.rows[k].height
                            for k in range(i - 1, i - 1 + cell.span_height)
                        )
                        yield dict(
                            id=f"{item['table']}/R{i}C{j}/p1",
                            kind="cell",
                            box=box(left, top, left + cw, top + ch),
                            text=cell.text[:100],
                            owner=item["id"],
                        )
                    left += table.columns[j - 1].width
                top += row.height
        elif s.has_text_frame:
            item["text_id"] = item["id"] + "/p1"
            item["overflow_risk"] = text_risk(s)
        yield item


def intersect(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(
        0, min(a[3], b[3]) - max(a[1], b[1])
    )


def area(a):
    return max(0, (a[2] - a[0]) * (a[3] - a[1]))


def pick(path, n, box, sha):
    data = path.read_bytes()
    import hashlib

    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("문서가 변경되었습니다.")
    candidates = []
    for it in geometry(Presentation(BytesIO(data)), n):
        hit = intersect(box, it["box"])
        if hit:
            score = hit / (area(box) + area(it["box"]) - hit)
            candidates.append((score, it))
    return [it for _, it in sorted(candidates, key=lambda r: -r[0])[:8]]


def audit(prs, n):
    items = [i for i in geometry(prs, n) if i["kind"] != "cell"]
    issues = []
    for it in items:
        x, y, r, b = it["box"]
        if min(x, y) < -0.0001 or max(r, b) > 1.0001:
            issues.append(dict(issue="outside", id=it["id"]))
        if it.get("overflow_risk"):
            issues.append(dict(issue="text_overflow_risk", id=it["id"]))
    for a, b in combinations([i for i in items if i["text"] or "table" in i][:350], 2):
        if intersect(a["box"], b["box"]) > 0.08 * min(area(a["box"]), area(b["box"])):
            issues.append(dict(issue="possible_overlap", id=a["id"], other=b["id"]))
            if len(issues) > 200:
                break
    return dict(slide=n, objects=items, issues=issues)


def check(a):
    p = verify(path_of(a["path"]))
    prs = Presentation(p)
    if a.get("slide", 1) > len(prs.slides):
        raise ValueError("슬라이드 번호를 확인하세요.")
    ns = [a["slide"]] if "slide" in a else range(1, min(len(prs.slides), 150) + 1)
    return dict(
        sha256=digest(p),
        count=len(prs.slides),
        width_mm=prs.slide_width.mm,
        height_mm=prs.slide_height.mm,
        slides=[audit(prs, n) for n in ns],
    )


def duplicate(prs, src):
    # Sharing chart workbooks or embedded objects would couple future edits.
    if any(
        r.reltype.endswith(("/chart", "/oleObject", "/package", "/diagramData"))
        for r in src.part.rels.values()
    ):
        raise ValueError("차트·임베디드 개체가 있는 슬라이드는 독립 복제가 필요합니다.")
    slide = prs.slides.add_slide(src.slide_layout)
    mapping = {}
    for rel in src.part.rels.values():
        if rel.reltype in (RT.SLIDE_LAYOUT, RT.NOTES_SLIDE):
            continue
        mapping[rel.rId] = slide.part.relate_to(
            rel.target_ref if rel.is_external else rel.target_part,
            rel.reltype,
            rel.is_external,
        )
    root = slide._element
    for el in list(root):
        root.remove(el)
    for child in src._element:
        root.append(deepcopy(child))
    for el in root.iter():
        for key, val in el.attrib.items():
            if (
                key.startswith(
                    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
                )
                and val in mapping
            ):
                el.set(key, mapping[val])
    if src.has_notes_slide:
        old = src.notes_slide.notes_text_frame
        if old:
            slide.notes_slide.notes_text_frame.text = old.text
    return slide


def arrange(prs, order):
    ids = prs.slides._sldIdLst
    before = list(ids)
    if any(i > len(before) for i in order):
        raise ValueError("없는 슬라이드 번호입니다.")
    if len(before) != len(set(order)) and any(
        e.tag.endswith(("}sectionLst", "}custShowLst")) for e in prs._element.iter()
    ):
        raise ValueError("구역 또는 사용자 지정 쇼의 참조를 먼저 확인하세요.")
    chosen = []
    used = set()
    for n in order:
        if n in used:
            duplicate(prs, prs.slides[n - 1])
            chosen.append(ids[-1])
        else:
            used.add(n)
            chosen.append(before[n - 1])
    for j, node in enumerate(before, 1):
        if j in used:
            continue
        part = prs.slides[j - 1].part
        if any(
            r.reltype == RT.SLIDE and r.target_part == part
            for slide in prs.slides
            for r in slide.part.rels.values()
            if not r.is_external
        ):
            raise ValueError("다른 슬라이드가 삭제 대상을 참조합니다.")
        prs.part.drop_rel(node.rId)
    for node in list(ids):
        ids.remove(node)
    for node in chosen:
        ids.append(node)


def edit(a, target):
    p = verify(path_of(a["path"]))
    if p.suffix.lower() != ".pptx" or target.suffix != ".pptx":
        raise ValueError("PPTX 입출력이 필요합니다.")
    prs = Presentation(p)
    if "order" in a:
        if len(set(a["order"])) < len(prs.slides) and not a.get("allow_delete"):
            raise ValueError("생략한 슬라이드를 삭제하려면 allow_delete가 필요합니다.")
        arrange(prs, a["order"])
    if not a.get("order") and not a.get("changes"):
        raise ValueError("변경할 작업이 없습니다.")
    affected = []
    for c in a.get("changes", []):
        op = c["op"]
        n = c.get("slide")
        if "id" in c:
            n, k = map(int, re.fullmatch(r"slide(\d+)/shape(\d+)", c["id"]).groups())
        if n is None or n > len(prs.slides):
            raise ValueError("슬라이드 번호를 확인하세요.")
        shapes = prs.slides[n - 1].shapes
        if op == "add":
            rect = [Mm(c[key]) for key in ["x", "y", "width", "height"]]
            s = (
                shapes.add_textbox(*rect)
                if c["kind"] == "text"
                else shapes.add_shape(
                    MSO_SHAPE.OVAL if c["kind"] == "ellipse" else MSO_SHAPE.RECTANGLE,
                    *rect,
                )
            )
            if c.get("text"):
                s.text = c["text"]
        else:
            s = next((v for v in shapes if v.shape_id == k), None)
            if s is None:
                raise ValueError("없는 개체입니다. " + c["id"])
            if op == "delete":
                el = s._element
                el.getparent().remove(el)
                affected.append(c["id"])
                continue
            if op == "copy":
                if s.shape_type not in (
                    MSO_SHAPE_TYPE.AUTO_SHAPE,
                    MSO_SHAPE_TYPE.TEXT_BOX,
                    MSO_SHAPE_TYPE.PICTURE,
                    MSO_SHAPE_TYPE.TABLE,
                ):
                    raise ValueError("독립 복제를 지원하지 않는 개체입니다.")
                el = deepcopy(s._element)
                props = el.find(".//{*}cNvPr")
                props.set("id", str(shapes._next_shape_id))
                props.set("name", s.name + " copy")
                shapes._spTree.insert_element_before(el, "p:extLst")
                s = shapes[-1]
            for key, attr in [
                ("x", "left"),
                ("y", "top"),
                ("width", "width"),
                ("height", "height"),
            ]:
                if key in c:
                    setattr(s, attr, Mm(c[key]))
            if "rotate" in c:
                s.rotation = c["rotate"]
            if "text" in c:
                if not s.has_text_frame:
                    raise ValueError("텍스트를 담을 수 없는 개체입니다.")
                s.text = c["text"]
            if "align" in c:
                align = c["align"]
                if align in ["left", "center", "right"]:
                    s.left = int(
                        (prs.slide_width - s.width)
                        * {"left": 0, "center": 0.5, "right": 1}[align]
                    )
                else:
                    s.top = int(
                        (prs.slide_height - s.height)
                        * {"top": 0, "middle": 0.5, "bottom": 1}[align]
                    )
            if op == "fit":
                s.left = max(0, min(s.left, prs.slide_width - s.width))
                s.top = max(0, min(s.top, prs.slide_height - s.height))
                if s.has_text_frame:
                    s.text_frame.word_wrap = True
                    for _ in range(60):
                        if not text_risk(s):
                            break
                        for para in s.text_frame.paragraphs:
                            for r in para.runs:
                                r.font.size = Pt(
                                    max(
                                        c.get("min_pt", 9),
                                        (r.font.size or para.font.size or Pt(14)).pt
                                        - 1,
                                    )
                                )
        affected.append(shape_id(n, s))
    prs.save(target)
    saved = Presentation(target)
    if len(saved.slides) != len(prs.slides):
        raise ValueError("슬라이드 저장 검증 실패")
    return dict(slides=len(saved.slides), affected=affected)
