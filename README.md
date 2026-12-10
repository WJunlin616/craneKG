# craneKG

A property graph vocabulary and tools for inspecting tower crane lift records.
Each lift contains ordered observations. A behaviour label and a source link
can be attached independently: an observation remains part of the lift even
when either is absent.

## Files

| File | Role |
| --- | --- |
| `schema.json` | JSON record contract and its mapping to graph labels, keys and edges. |
| `record_rules.pl` | Record-level relations for behaviour labels, observation positions and source provenance. |
| `lift_record.cypher` | Parameterised query returning the ordered observations of one lift. |
| `main.py` | Command-line entry point for validation, reasoning, import and retrieval. |
| `neo4j_control.py` | Neo4j driver, session and transaction management. |
| `hybrid_reasoning.py` | Cypher classification of neighbouring observations and Python assembly of a lift record. |

## Inspect a record offline

Use Python 3.10 or later. Install the validator and run the command from
the directory containing `main.py`:

```shell
python -m pip install "jsonschema>=4.18,<5"
python main.py inspect
```

With no file argument, the command reads a built-in record named `lift-alpha`.
It has three observations at positions 10, 20 and 30. The middle observation
has a source but no behaviour label. The output therefore contains three
observations but only two rows in `label_evidence`.

To inspect your own record, pass a UTF-8 JSON file. The `sample` command prints
the input format. In a UTF-8 shell you can redirect this output to a file:

```shell
python main.py sample > lift.json
python main.py inspect lift.json
```

## Record contract

- Lift and source identifiers are strings; an observation ID is local to its lift.
- Each position is a unique non-negative integer within its lift. Gaps are allowed.
- A source reference must resolve to an entry in the record's source list.
- Omit an unknown behaviour or source rather than supplying an invented value.
- A source identifier denotes the same kind of source across records.
- The import and query use the additional `CraneKG` label to scope their nodes.

## Rules and evidence

The rule file operates on recorded membership, labels and provenance. For
instance, `label_source` relates a behaviour to a source only if **the same
observation** carries the label and points to that source. Sharing a lift is
not enough. Missing facts produce no derived relation.

The CLI evaluates the file's positive, non-recursive rules in declaration
order. Each rule joins named variables and returns distinct tuples; no
external Prolog installation is needed. In the JSON output the tuple
columns follow the arguments of each rule head in `record_rules.pl`.

## Work with Neo4j

Install the driver for database commands:

```shell
python -m pip install "neo4j>=5.18,<6"
```

Set `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` and `NEO4J_DATABASE` in
the process environment. Select a database you control; use an encrypted
connection for a remote server. The command does not create databases.
With a UTF-8 input file named `lift.json`, the sequence is:

```shell
python main.py check
python main.py import lift.json
python main.py list --limit 10
python main.py read lift-alpha
```

`import` validates and appends one lift per transaction. An existing lift ID
is rejected; a conflicting source kind rolls back the entire transaction.
`check`, `list` and `read` use read transactions. The `infer` command below
requires write access even for a preview. Run imports with a single writer.

The read command loads `lift_record.cypher` and binds `$liftId` as a parameter.
It returns the load category, counts of total, labelled and sourced
observations, and the ordered member list. A stored lift without members
returns zero counts; an unknown lift ID is reported as not found.

## Follow one lift from measurements to evidence

With both Python dependencies installed and the four Neo4j environment
variables set, run the command against a writable database of your choice:

```shell
python main.py infer
```

The eight synthetic observations contain hook load, slew position, trolley
radius, hook height and a camera category. The load and motion channels use
unitless steps. The first observation has no predecessor and no local label.
The file includes the full Cypher text of Listing 1. At execution a run-key
and node-label filter is inserted after its first MATCH, so the SET operates
only on this run's observation pairs.

Two observations illustrate the distinction between holding and travelling:

| Observation | Preceding observation | Change while loaded | Local behaviour |
| --- | --- | --- | --- |
| f-3 | f-2 | No motion channel changes | loaded_hold |
| f-4 | f-3 | Slew position changes | moving_loaded |

Python pairs the pickup at f-2 with the release at f-5. Outside those
anchors, it tests just the immediate neighbour: steady empty-hook motion
and the same visible category are both required to include it as handling.
The resulting record starts at f-1, ends at f-6 and spans five synthetic
seconds. It contains six ordered observations. There is no short reversal
to calibrate in this trace. An unmatched pickup does not produce a lift.

In the output, `labelEvidence` gives the previous and current observation
for each local comparison; boundary assignments also identify their anchor.
`record.observations` is read back by `lift_record.cypher` before the
transaction ends. The `relations` section uses `record_rules.pl` to relate
the assigned labels to the observation positions and their source.

Preview mode rolls back both the scratch frames and the projected record.
To keep the record for subsequent queries, choose an unused lift ID:

```shell
python main.py infer --save-as lift-motion-a
python main.py read lift-motion-a
```

Even in save mode, the scratch frames are rolled back. Only the validated
lift, its member observations and their source links are retained.
