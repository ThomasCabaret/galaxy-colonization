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
    parser.add_argument("--config",help="Configuration physique de base, par exemple examples/local-resolved.json")
    parser.add_argument("--allow-underresolved",action="store_true",help="Exploration uniquement ; ne produit pas une étude convergée")
    args=parser.parse_args()
    if args.steps<1 or args.seeds<1:
        parser.error("steps et seeds doivent être strictement positifs")
    base=Config.load(args.config) if args.config else replace(Config(),nx=128,ny=128,nz=16,cell_pc=400,dt_myr=.05,range_ly=30,initial_systems=64)
    if base.range_ly/3.26156378 < 4*base.cell_pc and not args.allow_underresolved:
        parser.error("Noyau physique sous-résolu. Fournir --config examples/local-resolved.json, ou --allow-underresolved pour une exploration explicitement non quantitative.")
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    columns=["scenario","resource_seed","time_myr","occupied_fraction","ever_fraction",
             "resource_fraction","solar_occupied_fraction","solar_ever_fraction","occupied_patches"]
    manifest=[]
    with path.open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=columns)
        writer.writeheader()
        for name, settings in PRESETS.items():
            for seed in range(args.seeds):
                config=replace(base,resource_seed=seed,**settings)
                engine=Engine(config)
                manifest.append(dict(scenario=name,config=config.to_dict()))
                engine.step(args.steps)
                m=engine.metrics()
                writer.writerow(dict(scenario=name,resource_seed=seed,**{k:m[k] for k in columns[2:]}))
                stream.flush()
                print(f"{name}, graine {seed}: {m['occupied_fraction']:.2%} occupés, {m['ever_fraction']:.2%} visités",flush=True)
                del engine
    path.with_suffix(".json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(path.resolve())


if __name__=="__main__":
    main()
