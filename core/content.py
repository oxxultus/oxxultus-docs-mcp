def text(v):
    return "" if v is None else str(v)


def grid(v):
    return [[text(x) for x in row] for row in v]


def weights(rows):
    values = [
        min(42, max(6, max(len(str(row[i])) for row in rows)))
        for i in range(len(rows[0]))
    ]
    return [v / sum(values) for v in values]
