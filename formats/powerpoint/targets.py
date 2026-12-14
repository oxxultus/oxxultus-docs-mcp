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
