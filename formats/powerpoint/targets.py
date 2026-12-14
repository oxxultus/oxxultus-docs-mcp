def parts(package):
    pres = package.root("ppt/presentation.xml")
    import posixpath

    rels = {
        e.get("Id"): posixpath.normpath(posixpath.join("ppt", e.get("Target"))).lstrip(
            "/"
        )
        for e in package.root("ppt/_rels/presentation.xml.rels")
    }
    paths = [
        rels[next(v for k, v in n.attrib.items() if k.endswith("}id"))]
        for n in pres.findall(".//{*}sldIdLst/{*}sldId")
    ]
    return [(f"slide{idx}", part) for idx, part in enumerate(paths, 1)]


def supporting_parts(package):
    """Index existing package parts only. Never resolve a caller-supplied path."""
    import re

    for part in package.z.namelist():
        if re.fullmatch(
            r"ppt/(notesSlide|slideLayout|slideMaster)s/\1[0-9]+\.xml", part
        ):
            yield part, part
