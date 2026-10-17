# Data pipeline

1. AeroDataBox airport FIDS snapshots are saved under `data/raw/`.
2. Existing scripts extract point observations into `data/processed/`.
3. `scripts/build_ml_gold_dataset.py` reads the two clean processed files,
   validates timestamps/coordinates, preserves rejection records, deduplicates
   exact observations, derives consecutive-point kinematics without
   interpolation, builds trajectory metadata, then creates chronological
   trajectory-level train/validation/test splits.

Run from a clean environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\build_ml_gold_dataset.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

API keys stay in `.env`. Do not add it to source control. The collector uses
the documented API.Market gateway and must be run only after estimating quota.
