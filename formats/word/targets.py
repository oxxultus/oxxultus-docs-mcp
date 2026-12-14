import re


def parts(package):
    names = package.z.namelist()
    paths = ["word/document.xml"] + sorted(
        n for n in names if re.fullmatch(r"word/(header|footer)\d+.xml", n)
    )
    return [(part[5:-4], part) for idx, part in enumerate(paths, 1)]
