# Trajectory schema

All timestamps are timezone-aware UTC. `data_origin` is always `observed` in
the initial gold build.

Point fields: `trajectory_id`, `timestamp_utc`, `elapsed_time_seconds`,
`latitude`, `longitude`, `altitude_ft`, `ground_speed_kt`, `track_deg`,
`vertical_speed_fpm`, consecutive-point distance/bearing/speed/acceleration/
turn-rate, `phase_of_flight`, observation and provenance fields.

Metadata has stable identity, flight/aircraft/route context, start/end time,
point count, quality score, explicit quality flags, and split.

`phase_of_flight` is deliberately conservative: `climb`, `descent`,
`approach`, `cruise_or_level`, `level_or_terminal`, or `unknown`. It must not
be interpreted as a labelled operational flight phase.
