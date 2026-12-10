"""Inspect lift records, derive provenance relations, and query a Neo4j store."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from jsonschema import Draft202012Validator
from neo4j_control import RecordStore

ROOT = Path(__file__).resolve().parent
ATOM = re.compile(r"([a-z][a-z0-9_]*)\(\s*([A-Z]\w*(?:\s*,\s*[A-Z]\w*)*)\s*\)")


def built_in_record():
    return {
        "lift": {"id": "lift-alpha", "loadCategory": "panel"},
        "sources": [{"id": "log-a", "kind": "log"}, {"id": "note-b", "kind": "note"}],
        "observations": [
            {"id": "m-c", "position": 30, "behaviour": "arrival", "sourceId": "note-b"},
            {"id": "m-a", "position": 10, "behaviour": "departure", "sourceId": "log-a"},
            {"id": "m-b", "position": 20, "sourceId": "log-a"},
        ],
    }


def load_record(path):
    record = json.loads(path.read_text(encoding="utf-8-sig")) if path else built_in_record()
    return validate_record(record)


def validate_record(record):
    schema = json.loads((ROOT / "schema.json").read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(record), key=lambda e: e.json_path)
    if errors:
        raise ValueError(f"{errors[0].json_path}: {errors[0].message}")
    for field, key in (("sources", "id"), ("observations", "id"), ("observations", "position")):
        values = [row[key] for row in record[field]]
        if len(set(values)) != len(values):
            raise ValueError(f"Duplicate {key} in {field}.")
    source_ids = {row["id"] for row in record["sources"]}
    for row in record["observations"]:
        if "sourceId" in row and row["sourceId"] not in source_ids:
            raise ValueError(f"Unknown source for observation {row['id']!r}.")
        row["position"] = int(row["position"])
    record["observations"].sort(key=lambda row: row["position"])
    return record


def observation_facts(record):
    lift_id = record["lift"]["id"]
    facts = defaultdict(set)
    for source in record["sources"]:
        facts["source_kind"].add((source["id"], source["kind"]))
    for row in record["observations"]:
        obs = row["id"]
        facts["has_observation"].add((lift_id, obs))
        facts["observation_position"].add((obs, row["position"]))
        if "sourceId" in row:
            facts["recorded_in"].add((obs, row["sourceId"]))
        if "behaviour" in row:
            facts["observation_behaviour"].add((obs, row["behaviour"]))
    return facts


def read_atom(text):
    match = ATOM.fullmatch(text.strip())
    if not match:
        raise ValueError(f"Unsupported rule atom: {text!r}")
    return match[1], tuple(re.split(r"\s*,\s*", match[2]))


def record_rules():
    """Read the ordered positive Horn clauses used by the record vocabulary."""
    lines = (ROOT / "record_rules.pl").read_text(encoding="utf-8").splitlines()
    text = " ".join(line.split("%", 1)[0] for line in lines if not line.startswith(":- dynamic"))
    for clause in filter(str.strip, text.split(".")):
        head, body = clause.split(":-", 1)
        yield read_atom(head), [read_atom(term) for term in re.split(r"(?<=\))\s*,", body)]


def derive(record):
    facts = observation_facts(record)
    derived = {}
    for (name, args), body in record_rules():
        bindings = [{}]
        for relation, names in body:
            joined = []
            for row in facts[relation]:
                for binding in bindings:
                    candidate = binding.copy()
                    if all(candidate.setdefault(k, v) == v for k, v in zip(names, row)):
                        joined.append(candidate)
            bindings = joined
        facts[name].update(tuple(b[k] for k in args) for b in bindings)
        derived[name] = sorted(facts[name])
    return derived


def report(record):
    return {
        "liftId": record["lift"]["id"],
        "observationCount": len(record["observations"]),
        "observations": record["observations"],
        "relations": derive(record),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    inspect = commands.add_parser("inspect", help="Validate a record and derive its relations.")
    inspect.add_argument("file", nargs="?", type=Path)
    imp = commands.add_parser("import", help="Append a validated JSON record to Neo4j.")
    imp.add_argument("file", type=Path)
    commands.add_parser("sample", help="Print the built-in record as input JSON.")
    commands.add_parser("check", help="Check access to the configured database.")
    infer = commands.add_parser("infer", help="Infer behaviours and one lift from a synthetic trace.")
    infer.add_argument("--save-as", metavar="LIFT_ID",
                       help="Keep the inferred record under a new lift ID; otherwise roll back.")
    listing = commands.add_parser("list", help="List stored lift records.")
    listing.add_argument("--limit", type=int, default=20)
    lookup = commands.add_parser("read", help="Run the Cypher query for a stored lift.")
    lookup.add_argument("lift_id")
    args = parser.parse_args()

    if args.command == "sample":
        result = built_in_record()
    elif args.command in (None, "inspect"):
        result = report(load_record(getattr(args, "file", None)))
    else:
        record = load_record(args.file) if args.command == "import" else None
        with RecordStore.from_environment() as store:
            if args.command == "import":
                result = store.import_lift(record)
            elif args.command == "infer":
                from hybrid_reasoning import infer_trace
                result = infer_trace(store, args.save_as, validate_record, derive)
            elif args.command == "read":
                result = store.read_lift(args.lift_id)
            elif args.command == "list":
                result = store.list_lifts(args.limit)
            else:
                result = {"database": store.database, "connected": store.check()}
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ImportError) as error:
        raise SystemExit(str(error)) from None
