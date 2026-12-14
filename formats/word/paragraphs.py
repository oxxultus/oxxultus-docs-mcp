"""Insert plain paragraphs without duplicating drawings, bookmarks or section breaks."""

import zipfile
from copy import deepcopy

from lxml import etree as E

from core.files import check_input, norm
from core.xml import local, tag
from templates.patch import Package


def insert(a, target):
    path = check_input(a, target, {".docx"})
    with zipfile.ZipFile(path) as z:
        doc = Package(path, z)
        item = doc.targets.get(norm(a["id"]))
        if not item or item[0] != "word/document.xml":
            raise ValueError("본문 또는 표의 문단 ID를 지정하세요.")
        part, anchor, _, _ = item
        container = anchor.getparent()
        if local(container) not in ("body", "tc"):
            raise ValueError("일반 본문과 표 문단에만 추가할 수 있습니다.")
        index = container.index(anchor) + int(a["position"] == "after")
        ppr = anchor.find(tag(anchor, "pPr"))
        rpr = anchor.find("./{*}r/{*}rPr")
        for offset, text in enumerate(a["paragraphs"]):
            paragraph = E.Element(anchor.tag)
            if ppr is not None:
                style = deepcopy(ppr)
                for child in list(style):
                    if local(child) in {"sectPr", "pPrChange", "pageBreakBefore"}:
                        style.remove(child)
                paragraph.append(style)
            run = E.SubElement(paragraph, tag(anchor, "r"))
            if rpr is not None:
                style = deepcopy(rpr)
                for old in style.findall("{*}rPrChange"):
                    style.remove(old)
                run.append(style)
            t = E.SubElement(run, tag(anchor, "t"))
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            t.text = text
            container.insert(index + offset, paragraph)
        doc.dirty.add(part)
        doc.save(target)
    return dict(inserted=len(a["paragraphs"]), changed_parts=[part])
