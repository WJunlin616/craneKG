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

Only `import` writes to the database. It validates the record first, imports
one lift per transaction and rejects an existing lift ID. A conflicting
source kind rolls back the entire import. Run imports with a single writer.
The other database commands use read transactions.

The read command loads `lift_record.cypher` and binds `$liftId` as a parameter.
It returns the load category, counts of total, labelled and sourced
observations, and the ordered member list. A stored lift without members
returns zero counts; an unknown lift ID is reported as not found.
