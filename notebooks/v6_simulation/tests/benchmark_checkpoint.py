"""Small isolated benchmark; does not access the live simulation or database."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from time import perf_counter
import numpy as np
from v5_seed_builder import make_v5_seed
from v6_simulation.checkpoint import capture,save_atomic,load
from v6_simulation.scheduler import build_base_week
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from test_scheduled_engine import fixed_predictor

flights=build_base_week(traffic_multiplier=4)[:200]
histories={f.flight_id:make_v5_seed(f,seed=i) for i,f in enumerate(flights)}
engine=ScheduledRealtimeEngine(flights,histories,fixed_predictor,start_time=min(f.actual_departure for f in flights))
states={f.flight_id:SimpleNamespace(window=np.zeros((30,9),dtype=np.float32),timestamp=histories[f.flight_id].iloc[-1]['timestamp_utc'],step=0,reached=False,tabpfn_cache={'last_step':None,'prediction':None},last_output=None) for f in flights}
predictor=SimpleNamespace(states=states)
with TemporaryDirectory() as d:
 path=Path(d)/'checkpoint.pkl';start=perf_counter();data=capture(engine,predictor,prefix='test',signature={});created=perf_counter();save_atomic(path,data);written=perf_counter();load(path,{});loaded=perf_counter()
 print(f'flights={len(flights)} size_mb={path.stat().st_size/1048576:.2f} capture_ms={(created-start)*1000:.1f} write_ms={(written-created)*1000:.1f} read_ms={(loaded-written)*1000:.1f}')
