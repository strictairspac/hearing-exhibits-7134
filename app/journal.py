from app.errors import Conflict
from app.jsoncodec import digest, dump, integer, load, text


def append(db, actor, action, generation, details):
    return db.execute(
        "INSERT INTO journal(actor,action,generation,details) VALUES (?,?,?,?)",
        (actor, action, generation, dump(details)),
    ).lastrowid


def recent(db, after=0, limit=50):
    integer(after, "after")
    integer(limit, "limit", 1, 100)
    return [{**row, "details": load(row["details"])} for row in db.execute(
        "SELECT * FROM journal WHERE event>? ORDER BY event LIMIT ?", (after, limit))]


def _identity(action, payload):
    return digest([action, payload])


def _key(key, identity):
    if key is None:
        # Callers without a retry key (CLI) still get content-level replay
        # protection. The leading control byte is rejected by text(), so a
        # caller-supplied key can never collide with this reserved one.
        return f"\x00content:{identity}"
    return text(key, "idempotency key", 96)


def _saved(db, actor, key, identity):
    saved = db.execute("SELECT fingerprint,response FROM requests WHERE actor=? AND key=?",
                       (actor, key)).fetchone()
    if saved is not None and saved["fingerprint"] != identity:
        raise Conflict("Idempotency key belongs to different content")
    return saved


def once(db, actor, key, action, payload, operation, after_replay=None):
    """Apply ``operation`` at most once for the actor/content retry identity.

    A replay returns the stored result.  When the caller supplies
    ``after_replay``, a replay answers through it instead, so callers can
    report read-consistent state (for example that a retried receipt was
    already counted) without writing again.
    """
    identity = _identity(action, payload)
    storage_key = _key(key, identity)
    saved = _saved(db, actor, storage_key, identity)
    if saved is not None:
        return load(saved["response"]) if after_replay is None else after_replay()
    result = operation()
    db.execute("INSERT INTO requests VALUES (?,?,?,?)", (actor, storage_key, identity, dump(result)))
    return result
