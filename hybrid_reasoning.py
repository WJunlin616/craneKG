"""Local behaviour inference and single-cycle interpretation of an ordered trace."""

from uuid import uuid4


# Listing 1: Local inference of transient behaviours.
LISTING_1 = """MATCH (p:Frame)-[:NEXTIS]->(c:Frame)
WITH c, p.weightOnHook > $emptyHook AS wasLoaded,
     c.weightOnHook > $emptyHook AS isLoaded,
     abs(c.slewAngle-p.slewAngle) <= $slewTolerance
     AND abs(c.trolleyRadius-p.trolleyRadius) <= $radiusTolerance
     AND abs(c.hookHeight-p.hookHeight) <= $heightTolerance
     AS steady
SET c.transientBehaviour = CASE
  WHEN NOT wasLoaded AND isLoaded THEN 'takeup_load'
  WHEN wasLoaded AND NOT isLoaded THEN 'lower_load'
  WHEN isLoaded AND steady THEN 'loaded_hold'
  WHEN isLoaded THEN 'moving_loaded'
  WHEN steady THEN 'idle'
  ELSE 'moving_unloaded' END;"""

# The trace uses binary load and motion signals, not calibrated sensor units.
TRACE_PARAMETERS = dict(emptyHook=0.5, slewTolerance=0, radiusTolerance=0, heightTolerance=0)
SOURCE = "synchronised-trace-a"


def input_trace():
    # Each tuple is (hook load, slew position, visually recorded category).
    samples = [(0, 0, None), (0, 0, "panel"), (1, 0, "panel"), (1, 0, "panel"),
               (1, 1, "panel"), (0, 1, "panel"), (0, 1, "panel"), (0, 2, None)]
    return [
        {"id": f"f-{n}", "position": n, "second": n, "weightOnHook": w,
         "slewAngle": a, "trolleyRadius": 1, "hookHeight": 1, "category": category}
        for n, (w, a, category) in enumerate(samples)
    ]


def classify(store):
    """Execute the listing on this run's chain, then roll back the scratch frames."""
    run_key = uuid4().hex
    match, body = LISTING_1.rstrip(";").split("\n", 1)
    scope = ("WHERE p:CraneKGTrace AND c:CraneKGTrace "
             "AND p.runKey = $runKey AND c.runKey = $runKey")
    with store.driver.session(database=store.database) as session:
        with session.begin_transaction() as tx:
            try:
                tx.run("""
                    UNWIND $rows AS row
                    CREATE (f:CraneKGTrace:Frame)
                    SET f = row, f.runKey = $runKey
                    WITH f ORDER BY f.position
                    WITH collect(f) AS chain
                    UNWIND range(1, size(chain) - 1) AS i
                    WITH chain[i-1] AS p, chain[i] AS c
                    CREATE (p)-[:NEXTIS]->(c)
                """, rows=input_trace(), runKey=run_key).consume()
                tx.run("\n".join((match, scope, body)), runKey=run_key,
                       **TRACE_PARAMETERS).consume()
                return tx.run("""
                    MATCH (f:CraneKGTrace:Frame {runKey:$runKey})
                    OPTIONAL MATCH (p:CraneKGTrace:Frame {runKey:$runKey})-[:NEXTIS]->(f)
                    RETURN f.id AS id, f.position AS position, f.second AS second,
                           f.category AS category, f.transientBehaviour AS local,
                           p.id AS previous
                    ORDER BY position
                """, runKey=run_key).data()
            finally:
                tx.rollback()


def segment_one(rows, lift_id):
    """Pair a pickup with its next release. Inspect one neighbour at either end."""
    pickup = next((i for i, r in enumerate(rows) if r["local"] == "takeup_load"), None)
    if pickup is None:
        return None
    release = next((i for i in range(pickup + 1, len(rows))
                    if rows[i]["local"] in {"takeup_load", "lower_load"}), None)
    if release is None or rows[release]["local"] != "lower_load":
        return None

    def handling(neighbour, anchor):
        if not 0 <= neighbour < len(rows):
            return False
        candidate, event = rows[neighbour], rows[anchor]
        # "idle" comes from the empty-hook and steady-motion tests in Listing 1.
        return (candidate["local"] == "idle" and bool(event["category"])
                and candidate["category"] == event["category"])

    start = pickup - 1 if handling(pickup - 1, pickup) else pickup
    end = release + 1 if handling(release + 1, release) else release
    record = {"lift": {"id": lift_id}, "sources": [{"id": SOURCE, "kind": "aligned trace"}],
              "observations": []}
    if rows[pickup]["category"]:
        record["lift"]["loadCategory"] = rows[pickup]["category"]
    evidence = []
    for i in range(start, end + 1):
        r = rows[i]
        final = "loading" if i < pickup else "unloading" if i > release else r["local"]
        record["observations"].append(dict(id=r["id"], position=r["position"],
                                           behaviour=final, sourceId=SOURCE))
        witness = {"observationId": r["id"], "previous": r["previous"], "sourceId": SOURCE,
                   "local": r["local"], "final": final}
        if i < pickup or i > release:
            witness["handlingAnchor"] = rows[pickup if i < pickup else release]["id"]
            witness["visualCategory"] = r["category"]
        evidence.append(witness)
    bounds = {key: rows[i]["id"] for key, i in
              (("start", start), ("pickup", pickup), ("release", release), ("end", end))}
    return record, {"boundaries": bounds, "elapsedSeconds": rows[end]["second"] - rows[start]["second"],
                    "labelEvidence": evidence}


def infer_trace(store, save_as, validate_record, derive):
    rows = classify(store)
    result = segment_one(rows, save_as if save_as is not None else "preview-" + uuid4().hex)
    if result is None:
        raise ValueError("The trace does not contain an unambiguous pickup and release pair.")
    record, evidence = result
    record = validate_record(record)
    graph_record = store.write_and_read(record, persist=save_as is not None)
    return {**evidence, "persisted": save_as is not None, "record": graph_record,
            "relations": derive(record)}
