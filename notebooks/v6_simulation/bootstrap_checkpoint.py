"""Create the first durable checkpoint from a validated database export."""
import json
import sys
from pathlib import Path
from v6_simulation.bootstrap_recovery import build_snapshot
from v6_simulation.checkpoint import save_atomic
# Must equal run_v6.py's signature exactly.
signature={'version':3,'motion_model':'gru-hgb-glide-4','network':{'routes':231,'separation_min':10,'max_airborne':200},'week':2,'start_date':'2026-12-07','seed':42,'traffic_multiplier':4,'flights':None,'notebook':None}
source,target=map(Path,sys.argv[1:])
if target.exists():raise RuntimeError('Checkpoint already exists; refusing to overwrite it')
with source.open(encoding='utf-8-sig') as stream:data=json.load(stream)
snapshot=build_snapshot(data,signature)
snapshot['migration']={'source':'database-telemetry','precision':'database-rounded'}
save_atomic(target,snapshot)
print('Created initial recovery checkpoint:',snapshot['prefix'],snapshot['now'],'flights',len(snapshot['flights']),'completed',len(snapshot['completed']),flush=True)
