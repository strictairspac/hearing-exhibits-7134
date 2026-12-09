"""Observation accounting for public searches.

A generation's monthly batch is every recorded observation (one row in
``impressions``) that is attributed to that generation.  Completion is
measured over that whole batch: an observation with no exposed attachment
(empty search, withdrawn attachment, or an otherwise blank result) is part of
the batch and counts as not completed.  The batch is scanned row by row so the
read-back cost stays bounded in memory regardless of the batch size.

Two generations are only compared over the population they share: case files
added by a catalog revamp belong to the newer generation alone and are
therefore excluded from the delta.  Each reported figure names the generation
it examined and its sample size.
"""

from collections import Counter

from app import feedback, releases
from app.errors import BusinessError, Conflict
from app.jsoncodec import load

EVENTS = feedback.EVENTS


def _invalid(generation):
    return Conflict("Stored observations failed validation", details={"generation": generation})


def _parse_ids(raw, generation):
    try:
        items = load(raw)
    except BusinessError as error:
        raise _invalid(generation) from error
    if (not isinstance(items, list)
            or any(not isinstance(item, str) or not item.strip() or len(item) > 1024
                   or any(ord(letter) < 32 for letter in item) for item in items)
            or len(set(items)) != len(items)):
        raise _invalid(generation)
    return items


def _withdrawn_items(db):
    return {row[0] for row in db.execute("SELECT id FROM documents WHERE withdrawn=1")}


def _scan(db, generation, comparable=None):
    """Stream one generation's observations and their receipts.

    ``comparable`` optionally restricts the batch to observations whose exposed
    attachments all belong to a shared population.  Rows outside it are still
    validated (so corrupt storage is reported) but contribute no counts.
    """
    sample = nonempty = exposures = empty = withdrawn = completed = 0
    counts = Counter()
    responders = Counter()
    withdrawn_items = _withdrawn_items(db)

    impression_rows = db.execute(
        "SELECT id, ids FROM impressions WHERE generation=? ORDER BY id", (generation,))
    receipt_rows = db.execute(
        "SELECT impressions.id AS impression, responses.item AS item, responses.event AS event "
        "FROM responses JOIN impressions ON impressions.id=responses.impression "
        "WHERE impressions.generation=? ORDER BY impressions.id, responses.item, responses.event",
        (generation,))
    pending = next(receipt_rows, None)
    for row in impression_rows:
        impression = row["id"]
        items = _parse_ids(row["ids"], generation)
        item_set = set(items)
        tracked = comparable is None or not (item_set - comparable)
        if tracked:
            sample += 1
            if items:
                nonempty += 1
                exposures += len(items)
                if any(item in withdrawn_items for item in items):
                    withdrawn += 1
            else:
                empty += 1
        events = set()
        while pending is not None and pending["impression"] == impression:
            event, item = pending["event"], pending["item"]
            if event not in EVENTS or item not in item_set:
                raise _invalid(generation)
            if tracked:
                counts[event] += 1
                events.add(event)
            pending = next(receipt_rows, None)
        if tracked:
            for event in events:
                responders[event] += 1
            if "completed" in events:
                completed += 1
    if pending is not None:
        # A receipt referenced an observation outside the scanned generation.
        raise _invalid(generation)
    return {"sample_size": sample, "nonempty_impressions": nonempty, "empty_impressions": empty,
            "exposures": exposures, "withdrawn_observations": withdrawn,
            "completed_observations": completed, "events": dict(counts),
            "responders": responders}


def _distinct_exposed(db, generation):
    # Aggregate in SQLite; does not build a Python set of every exposed item.
    return db.execute(
        "SELECT COUNT(DISTINCT exposed.value) FROM impressions, "
        "json_each(CASE WHEN json_valid(impressions.ids) "
        "AND json_type(impressions.ids, '$')='array' THEN impressions.ids ELSE '[]' END) AS exposed "
        "WHERE impressions.generation=? AND exposed.type='text'", (generation,)).fetchone()[0]


def _rate(numerator, denominator):
    return round(numerator / denominator, 6) if denominator else None


def _summarize(db, release, comparable=None):
    generation = release["generation"]
    scan = _scan(db, generation, comparable)
    sample = scan["sample_size"]
    rates = {event: _rate(scan["responders"][event], sample) for event in sorted(EVENTS)}
    summary = {
        "generation": generation,
        "sample_size": sample,
        "impressions": sample,
        "events": scan["events"],
        "exposures": scan["exposures"],
        "nonempty_impressions": scan["nonempty_impressions"],
        "empty_impressions": scan["empty_impressions"],
        "withdrawn_observations": scan["withdrawn_observations"],
        "completed_observations": scan["completed_observations"],
        "completion_rate": _rate(scan["completed_observations"], sample),
        "event_impression_rates": rates,
        "empty_result_rate": _rate(scan["empty_impressions"], sample),
    }
    if comparable is None:
        summary["distinct_exposed_items"] = _distinct_exposed(db, generation)
    return summary


def _item_ids(db, generation):
    return {row[0] for row in db.execute(
        "SELECT document_id FROM release_documents WHERE generation=?", (generation,))}


def _delta(release, parent, current, previous):
    old_rates, new_rates = previous["event_impression_rates"], current["event_impression_rates"]
    return {
        # Both sides use the shared population, so added case files cannot leak in.
        "generation": release["generation"],
        "previous_generation": parent["generation"],
        "population": "shared_items",
        "sample_size": current["sample_size"],
        "previous_sample_size": previous["sample_size"],
        "impressions": current["sample_size"] - previous["sample_size"],
        "exposures": current["exposures"] - previous["exposures"],
        "completed_observations": (current["completed_observations"]
                                    - previous["completed_observations"]),
        "events": {event: current["events"].get(event, 0) - previous["events"].get(event, 0)
                   for event in sorted(EVENTS)},
        "event_impression_rates": {event: (round(new - old_rates[event], 6)
                                           if new is not None and old_rates[event] is not None else None)
                                   for event, new in new_rates.items()},
        "completion_rate": (round(current["completion_rate"] - previous["completion_rate"], 6)
                            if current["completion_rate"] is not None
                            and previous["completion_rate"] is not None else None),
    }


def measurements(db, generation):
    release = releases.get_release(db, generation)
    current = _summarize(db, release)
    parent = release["parent"]
    if parent is None:
        return {**current, "previous": None, "delta": None}
    previous_release = releases.get_release(db, parent)
    previous = _summarize(db, previous_release)
    shared = _item_ids(db, generation) & _item_ids(db, previous_release["generation"])
    comparable_now = _summarize(db, release, shared)
    comparable_before = _summarize(db, previous_release, shared)
    delta = _delta(release, previous_release, comparable_now, comparable_before)
    delta["shared_items"] = len(shared)
    return {**current, "previous": previous, "delta": delta}
