"""One parser for in-memory page proofs and the document saved by MCP."""


def compose(text, path):
    lines = text.splitlines()
    if not lines or not lines[0].startswith("# ") or not lines[0][2:].strip():
        raise ValueError("첫 줄에 # 문서 제목을 입력하세요.")
    sections = []
    for line in lines[1:]:
        if not line.strip():
            continue
        if line.startswith("## "):
            sections.append({"heading": line[3:]})
            continue
        if not sections or ("data" in sections[-1] and "\t" not in line):
            sections.append({})
        part = sections[-1]
        if "\t" in line:
            cells = line.split("\t")
            table = part.setdefault("data", [])
            if table and len(table[0]) != len(cells):
                raise ValueError("표의 행마다 열 수를 맞춰 주세요.")
            table.append(cells)
        else:
            part.setdefault("paragraphs", []).append(line)
    if len(sections) > 150:
        raise ValueError("절을 150개 이하로 나눠 주세요.")
    return dict(title=lines[0][2:].strip(), sections=sections or [{}], output=str(path))
