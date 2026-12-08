from typing import List, Dict, Any
from .config import V6Config
from .scheduler import build_base_week
from .randomizer import randomize_week
from .validator import validate_schedule
from .route_capacity import serialize_schedule

def build_seven_weeks(start_date="2026-09-07", seed=42, config=None):
    config=config or V6Config(seed=seed)
    base=build_base_week(start_date, traffic_multiplier=config.traffic_multiplier)
    base,base_events=serialize_schedule(base,config.min_turnaround_minutes)
    report1=validate_schedule(base,week=1,config=config)
    weeks=[base]; reports=[report1]; events=[base_events]
    for week in range(2,8):
        wf,we=randomize_week(base,week,seed+week*1009,config)
        wf,capacity_events=serialize_schedule(wf,config.min_turnaround_minutes)
        we.extend(capacity_events)
        vr=validate_schedule(wf,week=week,config=config)
        weeks.append(wf); reports.append(vr); events.append(we)
    return {"base_week":base,"weeks":weeks,"reports":reports,"events":events}

def flatten(weeks):
    return [f for week in weeks for f in week]

def export_simulation(sim, output_dir):
    from pathlib import Path
    import json
    out=Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for i,week in enumerate(sim["weeks"],1):
        rows=[f.to_dict() for f in week]
        import pandas as pd
        pd.DataFrame(rows).to_csv(out/f"week_{i:02d}_flight_instances.csv",index=False)
        with open(out/f"week_{i:02d}_events.json","w",encoding="utf-8") as fh:
            json.dump(sim["events"][i-1],fh,indent=2)
    with open(out/"validation_summary.json","w",encoding="utf-8") as fh:
        json.dump([{
            "week":i+1,"ok":r.ok,"errors":r.errors,"warnings":r.warnings,"stats":r.stats
        } for i,r in enumerate(sim["reports"])],fh,indent=2)
