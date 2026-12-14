import re

from core.xml import number


def parts(package):
    names = package.z.namelist()
    paths = sorted(
        (n for n in names if re.fullmatch(r"Contents/section\d+.xml", n)),
        key=number,
    )
    return [(f"section{idx}", part) for idx, part in enumerate(paths, 1)]
