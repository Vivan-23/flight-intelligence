# Synthetic trajectory data

The live worker reads `train.parquet`, `validation.parquet` and `test.parquet` from `data/gold/synthetic/`. These files supply training statistics, tabular model examples and a startup evaluation seed. The GRU weights are stored separately in `models/trajectory_gru_best.pt`.

## Data availability

The reference trajectory splits are separate data assets and must be supplied before starting the simulation. The calibrated generator below requires the observed input files. A fresh download of the source alone does not include these inputs.

For an illustrative example without observed data, install `requirements.txt` in a Python 3.12 environment and run `python scripts/build_demo_splits.py` from the repository root. This generates 30 deterministic synthetic trajectories from three airport locations and generic flight characteristics. Use `--output-dir` to select a different new directory. The script refuses to overwrite an existing directory. The demo changes the training statistics and HGB fitting data used by the worker and does not reproduce the original GRU training data or research results.

## Calibrated research dataset

The calibrated generator uses observed route and aircraft frequencies and observed cruise speeds and altitudes. It requires two input files, `trajectory_points.parquet` and `trajectory_metadata.parquet`. The [observed data pipeline](DATA_PIPELINE.md) describes their source columns and construction. Raw observations and the full reference splits are separate data assets.

With the observed files in `data/gold/`, run the following in an activated environment. Use a fresh output tree because the generator also writes split and normalization files into the parent of its output directory.

```sh
python scripts/generate_synthetic_trajectories.py --input-dir data/gold --output-dir data/generated/synthetic --num-trajectories 10000 --seed 42 --internal-timestep 20 --sampling-interval 20
```

This command specifies the size and sampling interval used by the reference audit. Exact values depend on the calibration inputs and software versions. To use a generated dataset in the live worker, copy the three splits from `data/generated/synthetic/` into a fresh `data/gold/synthetic/` directory.

## Outputs and interpretation

| Output | Contents |
| --- | --- |
| `train.parquet`, `validation.parquet`, `test.parquet` | Flight observations grouped into disjoint trajectory splits |
| `trajectory_points.parquet`, `trajectory_metadata.parquet` | All accepted points and one summary per trajectory from the calibrated generator |
| `rejected_trajectories.parquet`, `generation_config.json` | Rejection reasons and generation settings |
| `dataset_statistics.json`, `feature_schema.json`, `normalization.json` | Dataset counts, feature definitions and training-split statistics |

Aircraft pass through departure, climb, cruise, descent, approach and arrival along a perturbed great-circle corridor. Generic aircraft performance limits constrain the motion. The generated tracks represent simulated traffic. The historical calibration inputs are sparse airport observations. See the [architecture reference](../PROJECT_HANDOFF.md) for the model feature order, live seed window, training interval and known guidance limitations.
