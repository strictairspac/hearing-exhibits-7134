import re

from .excerpts import docket_id, valid_record


CHANGING = frozenset({"title", "text", "first", "last"})


def check_overlap(proposed, records):
    if proposed["state"] != "public":
        return
    for record in records:
        if (record["id"] == proposed["id"] or record.get("state") != "public"
                or record.get("docket") != proposed["docket"] or not valid_record(record)):
            continue
        if max(record["first"], proposed["first"]) <= min(record["last"], proposed["last"]):
            raise ValueError(f"页段与当前公开附件 {record['id']} 重叠")


def apply(command, payload, records, policy, context):
    lookup = {row["id"]: row for row in records}
    key = payload.get("id")
    if not isinstance(key, str) or not re.fullmatch(r"HX-[A-Z0-9-]{2,20}", key):
        raise ValueError("附件编号无效")
    current = lookup.get(key)
    note = payload.get("note")
    if not isinstance(note, str) or not 4 <= len(note.strip()) <= 180:
        raise ValueError("请填写登记或更正缘由")
    if command == "append_exhibit":
        if current:
            raise ValueError("附件编号已被分配")
        record = {"id": key, "docket": docket_id(payload.get("docket")), "revision": 1, "state": "public",
                  "type": payload.get("type"), **{field: payload.get(field) for field in CHANGING}}
    else:
        if not current or not valid_record(current) or current["state"] != "public":
            raise ValueError("当前公开附件不存在")
        if type(payload.get("revision")) is not int or current["revision"] != payload["revision"]:
            raise ValueError("附件版号已变化")
        previous = {"revision": current["revision"], "pages": [current["first"], current["last"]]}
        record = {**current, "revision": current["revision"] + 1, "supersedes": previous}
        if command == "correct_exhibit":
            fields = payload.get("fields")
            if not isinstance(fields, dict) or not fields or fields.keys() - CHANGING:
                raise ValueError("只能更正正文、标题和页段")
            record.update(fields)
        elif command == "withdraw_exhibit":
            record["state"] = "withdrawn"
        else:
            raise ValueError("不支持该附件操作")
    if not valid_record(record) or len(record["text"]) > 12000:
        raise ValueError("附件结构或正文长度无效")
    check_overlap(record, records)
    record["note"] = note.strip()
    return {"changes": [record], "response": {"id": key, "docket": record["docket"], "revision": record["revision"],
            "state": record["state"], "supersedes": record.get("supersedes"), "note": record["note"]}}
