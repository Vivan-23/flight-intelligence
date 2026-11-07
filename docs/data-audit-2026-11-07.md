# Airport and flight-history audit — 7 November 2026

## Corrected airport identities

| City | Previous ICAO | Correct ICAO |
|---|---|---|
| Mangaluru | VOHY | VOML |
| Pune | VANP | VAPO |
| Guwahati | VGAH | VEGT |
| Belagavi | VOBG | VABM |
| Vijayawada | VOJV | VOBZ |
| Shimla | VISP | VISM |
| Srinagar | VNSG | VISR |

Vadodara was previously corrected from VAJB to VABO. Existing airport primary keys and flight foreign keys are preserved. All 30 configured airports resolve in the installed airportsdata reference, within 2 km of the configured coordinates. Seed generation and V5 realtime destination initialization now use the same V6 catalogue. Regression tests enforce coordinate agreement and route resolution.

## Stored history checks

26,313 trajectory points examined: zero invalid latitude/longitude ranges, zero altitudes outside 0–50,000 ft, zero speeds outside 0–650 kt. 4,570 records labelled TERMINAL or APPROACH exceeded 18,000 ft. This is a diagnostic heuristic, not an aviation classification standard.

The model phase function is primarily distance-based. Its reported phase is not reliable evidence of flight stage. The UI flags conflicting phase/altitude and shows measured climb/descent instead. Flight dynamics and arrival behaviour need a separate model validation; bounds checks do not establish physical accuracy.

Historical runs used incorrect airport identities for some seeds and destinations. Their recorded coordinates have not been rewritten. The inspector warns when a saved path begins more than 20 km from its assigned origin; this can also indicate partial history. A new week-3 run starting 23 November 2026 uses corrected airport definitions and distinct flight IDs.

History is stored transactionally with RabbitMQ inbox acknowledgement, deduplicated by flight/timestamp, and retrieved via the covered-path API. Trails contain observations only. No future path is drawn.

## Scope and remaining limitations

This audit covers the 30-airport V6 catalogue, route references, coordinate consistency and stored position bounds. It is not an audit of every training row or proof of model accuracy. Historical phase conflicts are preserved. Schedule-based arrival still differs from physical model completion. Stale observations (over 60 simulated seconds behind the latest state) are excluded from the active list. A completely stalled stream still requires connection/clock monitoring.

Extra-flight provisioning also referenced a nonexistent base flight. Extra flights now submit a null parent reference; a regression test covers this case.

## Correction: model guidance labels

The earlier altitude warning was overly simplistic. V5's `get_flight_phase` uses destination distance to select a guidance region; its terminal-region target-altitude profile includes 24,000–34,000 ft. A terminal label above 18,000 ft therefore does not by itself prove a conflict. The UI now displays vertical motion from vertical rate separately and identifies the model output as a distance-based guidance region. This clarification does not validate the model's trajectories or arrival behavior. Historical stored model labels are unchanged.
