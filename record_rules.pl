% Crane lift records: relations derived from recorded observations.
% Input facts refer to one lift at a time. Position is an ordinal.
% A missing label or source contributes no fact for that property.

:- dynamic has_observation/2, recorded_in/2, observation_behaviour/2.
:- dynamic observation_position/2, source_kind/2.

% Which sources contributed observations to a lift?
lift_source(Lift, Source) :-
    has_observation(Lift, Observation),
    recorded_in(Observation, Source).

% Which labels occur at least once in the lift record?
lift_behaviour(Lift, Behaviour) :-
    has_observation(Lift, Observation),
    observation_behaviour(Observation, Behaviour).

% Which observation supports a label, and where is it in the record?
label_evidence(Lift, Position, Observation, Behaviour) :-
    has_observation(Lift, Observation),
    observation_position(Observation, Position),
    observation_behaviour(Observation, Behaviour).

% Which source is associated with the observation at a given position?
position_source(Lift, Position, Source) :-
    has_observation(Lift, Observation),
    observation_position(Observation, Position),
    recorded_in(Observation, Source).

% Preserve the witness when relating a label to a source.
% Two different observations in the same lift cannot establish this relation.
label_source(Lift, Behaviour, Source) :-
    label_evidence(Lift, Position, Observation, Behaviour),
    recorded_in(Observation, Source).

% What kinds of sources contributed to the record?
lift_source_kind(Lift, Kind) :-
    lift_source(Lift, Source),
    source_kind(Source, Kind).
