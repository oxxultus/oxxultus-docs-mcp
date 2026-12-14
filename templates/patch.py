import re
import zipfile

from lxml import etree as E

from core.files import digest, norm, path_of, verify
from core.xml import enc, parent, tag, value, xml
from formats import adapter


class Package:
    def __init__(self, p, z):
        self.ext = p.suffix.lower()
        self.z = z
        self.parts = {}
        self.dirty = set()
        self.targets = {}
        names = z.namelist()
        if len(set(names)) != len(names):
            raise ValueError("중복된 문서 항목이 있습니다.")
        if self.ext == ".xlsx":
            from formats.excel.cells import index

            index(self)
            return
        self.index_parts(adapter(self.ext, "targets").parts(self))

    def index_parts(self, parts):
        for base, part in parts:
            root = self.root(part)
            tables = {t: i for i, t in enumerate(root.findall(".//{*}tbl"), 1)}
            counts = {}
            for ptag in root.findall(".//{*}p"):
                uri = E.QName(ptag).namespace or ""
                if not any(
                    x in uri for x in ("drawingml", "wordprocessingml", "hwpml")
                ):
                    continue
                nodes = [n for n in ptag.iter(tag(ptag, "t")) if parent(n, "p") == ptag]
                tc = parent(ptag, "tc")
                sp = parent(ptag, "sp")
                prefix = base
                if tc is not None:
                    row = parent(tc, "tr")
                    table = parent(tc, "tbl")
                    if row is not None and table in tables:
                        r = row.getparent().findall(tag(row, "tr")).index(row) + 1
                        c = tc.getparent().findall(tag(tc, "tc")).index(tc) + 1
                        prefix += f"/table{tables[table]}/R{r}C{c}"
                elif sp is not None:
                    shape = sp.find("./{*}nvSpPr/{*}cNvPr")
                    if shape is not None:
                        prefix += "/shape" + shape.get("id")
                elif not nodes and len(ptag.findall(".//{*}tbl")):
                    continue
                counts[prefix] = counts.get(prefix, 0) + 1
                ident = prefix + "/p" + str(counts[prefix])
                self.targets[ident] = (part, ptag, nodes, value(nodes))

    def root(self, name):
        if name not in self.parts:
            self.parts[name] = xml(self.z.read(name))
        return self.parts[name]

    def missing_cell(self, ident):
        from formats.excel.cells import missing_cell

        return missing_cell(self, ident)

    def apply(self, change):
        ident = norm(change["id"])
        if (
            ident not in self.targets
            and self.ext == ".xlsx"
            and re.search(r"![A-Z]{1,3}[1-9]\d{0,6}$", ident)
        ):
            self.missing_cell(ident)
        if ident not in self.targets:
            raise ValueError("대상을 찾지 못했습니다. " + ident)
        part, element, nodes, old = self.targets[ident]
        if "before" in change and change["before"] != old:
            raise ValueError("기존 값이 바뀌었습니다. " + ident)
        raw = change["value"]
        v = "" if raw is None else str(raw)
        pos = 0
        end = len(old)
        if "span" in change:
            pos, end = change["span"]
            raw = old[:pos] + v + old[end:]
        if "find" in change:
            find = change["find"]
            if not find or old.count(find) != 1:
                raise ValueError("바꿀 문구가 한 곳에만 있어야 합니다. " + ident)
            pos = old.index(find)
            end = pos + len(find)
            raw = old[:pos] + v + old[end:]
        if self.ext == ".xlsx":
            from formats.excel.cells import replace

            replace(element, change, ident, raw)
        else:
            if not nodes:
                runname = "run" if self.ext == ".hwpx" else "r"
                run = element.find(tag(element, runname))
                if run is None:
                    run = E.Element(tag(element, runname))
                    if self.ext == ".hwpx":
                        run.set("charPrIDRef", "0")
                    marker = element.find(tag(element, "endParaRPr"))
                    element.insert(
                        len(element) if marker is None else element.index(marker), run
                    )
                nodes.append(E.SubElement(run, tag(element, "t")))
            cursor = 0
            inserted = False
            for n in nodes:
                s = n.text or ""
                finish = cursor + len(s)
                if (finish > pos and cursor < end) or (not old and not inserted):
                    n.text = (
                        s[: max(0, pos - cursor)]
                        + ("" if inserted else v)
                        + s[max(0, end - cursor) :]
                    )
                    inserted = True
                    if self.ext == ".docx":
                        n.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                cursor = finish
            if self.ext == ".hwpx":
                for ls in element.findall("{*}linesegarray"):
                    element.remove(ls)
        self.targets[ident] = (part, element, nodes, "" if raw is None else str(raw))
        self.dirty.add(part)

    def save(self, target):
        with zipfile.ZipFile(target, "w") as out:
            out.comment = self.z.comment
            for info in self.z.infolist():
                data = (
                    enc(self.parts[info.filename])
                    if info.filename in self.dirty
                    else self.z.read(info)
                )
                out.writestr(info, data)


def inspect(a):
    p = verify(path_of(a["path"]))
    needle = norm(a.get("query", "")).casefold()
    offset = max(0, int(a.get("offset", 0)))
    limit = min(max(1, int(a.get("limit", 80))), 500)
    with zipfile.ZipFile(p) as z:
        doc = Package(p, z)
        if doc.ext == ".pptx" and needle.startswith("ppt/"):
            doc.index_parts(adapter(doc.ext, "targets").supporting_parts(doc))
        items = [
            dict(id=i, text=v[3])
            for i, v in doc.targets.items()
            if needle in norm(i + " " + v[3]).casefold()
        ]
    return dict(
        sha256=digest(p),
        total=len(items),
        offset=offset,
        items=items[offset : offset + limit],
    )


def edit(a, target):
    p = verify(path_of(a["path"]))
    if target.suffix != p.suffix.lower():
        raise ValueError("원본과 같은 형식으로 저장하세요.")
    if not a["changes"]:
        raise ValueError("수정 대상을 지정하세요.")
    with zipfile.ZipFile(p) as z:
        doc = Package(p, z)
        if doc.ext == ".pptx" and any(c["id"].startswith("ppt/") for c in a["changes"]):
            doc.index_parts(adapter(doc.ext, "targets").supporting_parts(doc))
        for change in a["changes"]:
            if (
                doc.ext == ".pptx"
                and change["id"].startswith("ppt/")
                and "before" not in change
            ):
                raise ValueError("공유 서식과 발표자 노트는 수정 전 문구를 지정하세요.")
            doc.apply(change)
        doc.save(target)
    return dict(edited=len(a["changes"]), changed_parts=sorted(doc.dirty))
