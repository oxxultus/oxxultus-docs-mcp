import re

from lxml import etree as E


def xml(raw):
    return E.fromstring(
        raw, E.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
    )


def local(tag):
    return E.QName(tag).localname


def tag(el, name):
    return "{" + E.QName(el).namespace + "}" + name


def number(s):
    return int(re.search(r"(\d+)\.xml$", s)[1])


def parent(el, name):
    return next(
        (p for p in el.iterancestors() if isinstance(p.tag, str) and local(p) == name),
        None,
    )


def value(t):
    return "".join(n.text or "" for n in t)


def enc(root):
    return E.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def node(el, name, first=False):
    child = el.find(tag(el, name))
    if child is None:
        child = E.Element(tag(el, name))
        el.insert(0 if first else len(el), child)
    return child


def text_runs(nodes):
    runs = list(
        dict.fromkeys(
            t.getparent() for t in nodes if local(t.getparent()) in {"r", "run"}
        )
    )
    if not runs:
        raise ValueError("서식을 바꿀 수 있는 텍스트가 없습니다.")
    return runs
