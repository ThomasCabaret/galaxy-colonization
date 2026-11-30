"""Small reproducible ensemble; CSV is intended for analysis, not predictions.

Usage: python scripts/compare.py --steps 2000 --seeds 4
"""
import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from galaxyspread.config import Config, PRESETS
from galaxyspread.engine import Engine


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--steps",type=int,default=2000)
    parser.add_argument("--seeds",type=int,default=4)
    parser.add_argument("--output",default="outputs/comparison.csv")
    args=parser.parse_args()
    if args.steps<1 or args.seeds<1:
        parser.error("steps et seeds doivent être strictement positifs")
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    columns=["scenario","seed","time_myr","occupied_fraction","ever_fraction",
             "resource_fraction","solar_occupied_fraction","solar_ever_fraction","occupied_patches"]
    manifest=[]
    with path.open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=columns)
        writer.writeheader()
        for name, settings in PRESETS.items():
            for seed in range(args.seeds):
                config=replace(Config(),nx=128,ny=128,nz=16,cell_pc=400,dt_myr=.05,
                               range_ly=30,seed=seed,initial_systems=64,**settings)
                engine=Engine(config)
                manifest.append(dict(scenario=name,config=config.to_dict()))
                engine.step(args.steps)
                m=engine.metrics()
                writer.writerow(dict(scenario=name,seed=seed,**{k:m[k] for k in columns[2:]}))
                stream.flush()
                print(f"{name}, graine {seed}: {m['occupied_fraction']:.2%} occupés, {m['ever_fraction']:.2%} visités",flush=True)
                del engine
    path.with_suffix(".json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(path.resolve())


if __name__=="__main__":
    main()
