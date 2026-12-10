// Retrieve the observations of one lift in their recorded order.
// Parameter: $liftId (string).
MATCH (lift:Lift {id: $liftId})-[:HAS_OBSERVATION]->(obs:Observation)
OPTIONAL MATCH (obs)-[:RECORDED_IN]->(src:Source)
RETURN lift.id AS liftId, obs.position AS position,
       obs.id AS observationId, obs.behaviour AS behaviour, src.id AS sourceId
ORDER BY position, observationId, sourceId;
