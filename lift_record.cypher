// Retrieve one lift by $liftId (string).
// Missing source or behaviour information is returned as null.
// An existing lift without observations returns an empty observations list.
MATCH (lift:CraneKG:Lift {id: $liftId})

OPTIONAL MATCH (lift)-[:HAS_OBSERVATION]->(obs:CraneKG:Observation)
OPTIONAL MATCH (obs)-[:RECORDED_IN]->(src:CraneKG:Source)

WITH lift, obs, src
ORDER BY obs.position, obs.id, src.id

WITH lift,
     collect(
       CASE WHEN obs IS NULL THEN null
            ELSE {
              observationId: obs.id,
              position: obs.position,
              behaviour: obs.behaviour,
              sourceId: src.id,
              sourceKind: src.kind
            }
       END
     ) AS members

RETURN lift.id AS liftId,
       lift.loadCategory AS loadCategory,
       size(members) AS observationCount,
       size([m IN members WHERE m.behaviour IS NOT NULL]) AS labelledCount,
       size([m IN members WHERE m.sourceId IS NOT NULL]) AS sourcedCount,
       members AS observations;
