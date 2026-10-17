# ML trajectory gold dataset

`data/gold/` is built from the two clean observed-point sources:

- `data/processed/trajectory_points_international.csv`
- `data/processed/trajectory_points_indian.csv`

The combined legacy `trajectory_points.csv` is intentionally not an input: its
Indian portion contains a header-shift corruption. It remains untouched as an
auditable historical artifact.

`trajectory_points.parquet` contains only observed AeroDataBox FIDS locations.
No positions are interpolated or fabricated. `trajectory_metadata.parquet` has
one row per ordered trajectory. `rejected_records.parquet` retains rows without
valid observed coordinates, principally operational metadata-only records.

The split files contain points, but their assignments are made at trajectory
level, chronologically by start timestamp (70/15/15), so no trajectory spans
splits. `normalization.json` is fitted on train points only.

The current collection is sparse airport-FIDS observation data, not complete
gate-to-gate tracks. It is suitable for sparse-sequence modelling and kinematic
analysis, but not yet defensible as a dense full-flight generator corpus.
