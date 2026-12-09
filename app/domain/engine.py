from .excerpts import docket_id, parse, relevance, valid_record


def evaluate(query, records, policy, context):
    docket = docket_id(query["docket"]) if "docket" in query else None
    expressions = parse(query.get("text", ""), policy["minimum_prefix"])
    page = query.get("page")
    if page is not None and (type(page) is not int or not 1 <= page <= 5000):
        raise ValueError("页码须为 1 到 5000 的整数")
    category = query.get("type")
    if category is not None and category not in ("map", "statement", "reply"):
        raise ValueError("附件类别不支持")
    if not docket and not expressions:
        raise ValueError("请输入案号或检索词")
    limit = query.get("limit", policy["maximum_items"])
    if type(limit) is not int or not 1 <= limit <= policy["maximum_items"]:
        raise ValueError("返回条数超出范围")
    found = []
    quarantined = 0
    for row in records:
        if not valid_record(row):
            quarantined += 1
            continue
        if row["state"] != "public" or docket and row["docket"] != docket:
            continue
        if page is not None and not row["first"] <= page <= row["last"]:
            continue
        if category and category != row["type"]:
            continue
        ranked = relevance(row, expressions)
        if ranked is None:
            continue
        score, matches = ranked
        ref = f"{row['docket']}/{row['id']}@{row['revision']}#pp={row['first']}-{row['last']}"
        item = {"id": row["id"], "docket": row["docket"], "title": row["title"], "citation": ref,
                "revision": row["revision"], "pages": [row["first"], row["last"]],
                "correction": row.get("note"), "matching": matches, "relevance": score}
        found.append((-score, row["docket"], row["first"], row["id"], item))
    found.sort(key=lambda item: item[:-1])
    return {"items": [item[-1] for item in found[:limit]], "matched": len(found), "quarantined": quarantined}
