"""Create the first durable checkpoint from a validated database export."""
import json
import sys
from pathlib import Path
from v6_simulation.bootstrap_recovery import build_snapshot
from v6_simulation.checkpoint import save_atomic
# Must equal run_v6.py's signature exactly (TabPFN interval is now compared too).
signature={'version':2,'motion_model':'v5-residual-smooth-2','week':2,'start_date':'2026-12-07','seed':42,'traffic_multiplier':4,'flights':None,'notebook':None,'tabpfn_interval':1200}
source,target=map(Path,sys.argv[1:])
if target.exists():raise RuntimeError('Checkpoint already exists; refusing to overwrite it')
with source.open(encoding='utf-8-sig') as stream:data=json.load(stream)
snapshot=build_snapshot(data,signature)
snapshot['migration']={'source':'database-telemetry','tabpfn_cache':'recomputed','precision':'database-rounded'}
save_atomic(target,snapshot)
print('Created initial recovery checkpoint:',snapshot['prefix'],snapshot['now'],'flights',len(snapshot['flights']),'completed',len(snapshot['completed']),flush=True)
