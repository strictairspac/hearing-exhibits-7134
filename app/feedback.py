from collections import Counter
from uuid import uuid4

from app.errors import BusinessError, Forbidden, Missing
from app.jsoncodec import dump, load, text

EVENTS = {"opened", "selected", "completed", "rejected"}


def expose(db, actor, generation, result):
    impression = uuid4().hex
    ids = list(dict.fromkeys(item["id"] for item in result["items"]))
    db.execute("INSERT INTO impressions(id,actor,generation,ids) VALUES (?,?,?,?)",
               (impression, actor, generation, dump(ids)))
    return impression


def record(db, actor, payload):
    key = text(payload.get("impression_id"), "impression", 32)
    item = text(payload.get("item_id"), "item", 80)
    event = text(payload.get("event"), "event", 30)
    if event not in EVENTS:
        raise BusinessError("Unknown feedback event")
    return _record(db, actor, key, item, event)


def recorded(db, actor, payload):
    """Answer a replayed receipt from stored state without writing again.

    Mirrors record()'s checks, then reports whether this receipt contributes a
    new event.  A receipt already stored (for example an import retried with a
    different or absent idempotency key) is answered ``recorded: False`` and is
    not counted a second time.
    """
    key = text(payload.get("impression_id"), "impression", 32)
    item = text(payload.get("item_id"), "item", 80)
    event = text(payload.get("event"), "event", 30)
    if event not in EVENTS:
        raise BusinessError("Unknown feedback event")
    row = _impression(db, key)
    _authorize(row, actor, key, item)
    existing = db.execute(
        "SELECT 1 FROM responses WHERE impression=? AND item=? AND event=?",
        (key, item, event)).fetchone()
    return {"impression_id": key, "item_id": item, "event": event,
            "generation": row["generation"], "recorded": existing is None}


def _impression(db, key):
    row = db.execute("SELECT * FROM impressions WHERE id=?", (key,)).fetchone()
    if row is None:
        raise Missing("Impression does not exist")
    return row


def _authorize(row, actor, key, item):
    if row["actor"] != actor:
        raise Forbidden("Impression belongs to a different actor")
    if item not in load(row["ids"]):
        raise BusinessError("Item was absent from the recorded response")


def _record(db, actor, key, item, event):
    row = _impression(db, key)
    _authorize(row, actor, key, item)
    saved = db.execute("INSERT OR IGNORE INTO responses(impression,item,event) VALUES (?,?,?)",
                       (key, item, event)).rowcount == 1
    return {"impression_id": key, "item_id": item, "event": event,
            "generation": row["generation"], "recorded": saved}


def aggregate(db, generation):
    impressions = db.execute("SELECT COUNT(*) FROM impressions WHERE generation=?", (generation,)).fetchone()[0]
    events = Counter({row[0]: row[1] for row in db.execute(
        "SELECT event,COUNT(*) FROM responses JOIN impressions ON impressions.id=responses.impression "
        "WHERE generation=? GROUP BY event ORDER BY event", (generation,))})
    return {"generation": generation, "impressions": impressions, "events": dict(events)}
