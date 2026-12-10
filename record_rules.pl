% Relations derived from observation membership and source links.
% has_observation/2 and recorded_in/2 correspond to the graph edges.
% observation_behaviour/2 reads the behaviour property of an observation.

:- dynamic has_observation/2, recorded_in/2, observation_behaviour/2.

lift_source(Lift, Source) :-
    has_observation(Lift, Observation),
    recorded_in(Observation, Source).

lift_behaviour(Lift, Behaviour) :-
    has_observation(Lift, Observation),
    observation_behaviour(Observation, Behaviour).
