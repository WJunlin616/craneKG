"""Neo4j access for CraneKG records. No connection is opened at import time."""

import os
from pathlib import Path


class RecordStore:
    """Use one explicitly named database; reads and imports are separate operations."""

    def __init__(self, driver, database):
        self.driver = driver
        self.database = database

    @classmethod
    def from_environment(cls):
        from neo4j import GraphDatabase

        settings = {}
        for key in ("URI", "USER", "PASSWORD", "DATABASE"):
            name = "NEO4J_" + key
            value = os.environ.get(name)
            if not value:
                raise ValueError(f"Set {name} before using database commands.")
            settings[key] = value
        driver = GraphDatabase.driver(
            settings["URI"], auth=(settings["USER"], settings["PASSWORD"]),
            connection_timeout=10,
        )
        return cls(driver, settings["DATABASE"])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.driver.close()

    def check(self):
        with self.driver.session(database=self.database) as session:
            return session.execute_read(lambda tx: tx.run("RETURN 1 AS ok").single()["ok"] == 1)

    def list_lifts(self, limit=20):
        if not 1 <= limit <= 1000:
            raise ValueError("Limit must be between 1 and 1000.")
        query = """
        MATCH (l:CraneKG:Lift)
        OPTIONAL MATCH (l)-[:HAS_OBSERVATION]->(o:CraneKG:Observation)
        RETURN l.id AS liftId, l.loadCategory AS loadCategory, count(o) AS observationCount
        ORDER BY liftId LIMIT $limit
        """
        with self.driver.session(database=self.database) as session:
            return session.execute_read(lambda tx: tx.run(query, limit=limit).data())

    def read_lift(self, lift_id):
        with self.driver.session(database=self.database) as session:
            return session.execute_read(self._read, lift_id)

    @staticmethod
    def _read(tx, lift_id):
        query = Path(__file__).with_name("lift_record.cypher").read_text(encoding="utf-8")
        records = tx.run(query.strip().rstrip(";"), liftId=lift_id).data()
        if not records:
            raise ValueError(f"No CraneKG lift with id {lift_id!r}.")
        if len(records) != 1:
            raise ValueError("Multiple lift nodes share this id.")
        return records[0]

    def write_and_read(self, record, *, persist=False):
        """Read the new record in its own transaction; previews leave no stored data."""
        with self.driver.session(database=self.database) as session:
            with session.begin_transaction() as tx:
                self._append(tx, record)
                result = self._read(tx, record["lift"]["id"])
                if persist:
                    tx.commit()
                else:
                    tx.rollback()
                return result

    def import_lift(self, record):
        """Append one validated record atomically. Use a single writer."""
        with self.driver.session(database=self.database) as session:
            return session.execute_write(self._append, record)

    @staticmethod
    def _append(tx, record):
        lift = record["lift"]
        exists = tx.run("MATCH (l:CraneKG:Lift {id:$id}) RETURN l.id LIMIT 1",
                        id=lift["id"]).single()
        if exists:
            raise ValueError(f"Lift {lift['id']!r} already exists; nothing was written.")

        tx.run("CREATE (l:CraneKG:Lift) SET l = $properties", properties=lift).consume()
        conflicts = tx.run("""
            UNWIND $sources AS item
            MERGE (s:CraneKG:Source {id:item.id})
            ON CREATE SET s.kind = item.kind
            WITH s, item WHERE s.kind IS NULL OR s.kind <> item.kind
            RETURN s.id AS id
        """, sources=record["sources"]).data()
        if conflicts:
            raise ValueError(f"Source kind conflicts with stored source {conflicts[0]['id']!r}.")

        tx.run("""
            MATCH (l:CraneKG:Lift {id:$liftId})
            UNWIND $members AS item
            CREATE (l)-[:HAS_OBSERVATION]->(o:CraneKG:Observation)
            SET o.id = item.id, o.liftId = $liftId,
                o.position = item.position, o.behaviour = item.behaviour
            WITH o, item
            MATCH (s:CraneKG:Source {id:item.sourceId})
            CREATE (o)-[:RECORDED_IN]->(s)
        """, liftId=lift["id"], members=record["observations"]).consume()
        return {"imported": lift["id"], "observationCount": len(record["observations"])}
