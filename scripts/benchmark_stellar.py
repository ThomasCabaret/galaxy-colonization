"""Discrete model-family checks. No published panel is declared replicated.

Run from the repository root: python scripts/benchmark_stellar.py
Reports contain full configurations, seeds, numerical controls and raw results.
"""
import argparse
import csv
from dataclasses import replace
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
import scipy
from scipy.spatial import cKDTree
from galaxyspread.engine import Replay
from galaxyspread.stellar.engine import StellarEngine
from galaxyspread.stellar.profiles import carroll_local,static_percolation,selective_k,PROFILES
from galaxyspread.stellar.world import StellarWorld


def graph_reference(world,radius,traits,founder):
    n=len(world.positions)
    pairs=cKDTree(world.positions+world.box/2,boxsize=world.box).query_pairs(radius,output_type="ndarray")
    adjacency=[[] for _ in range(n)]
    parent=np.arange(n)
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]; i=parent[i]
        return i
    for i,j in pairs:
        adjacency[i].append(j); adjacency[j].append(i)
        a,b=find(i),find(j)
        if a!=b:
            parent[a]=b
    sizes=np.bincount([find(i) for i in range(n)])
    reached=np.zeros(n,bool); reached[founder]=True
    stack=[founder]
    while stack:
        i=stack.pop()
        if not traits[i] and i!=founder:
            continue
        for j in adjacency[i]:
            if not reached[j]:
                reached[j]=True; stack.append(j)
    return reached,float(np.sum(sizes*(sizes-1))/n),int(sizes.max())


def static_cases(quick):
    rows=[]
    for seed in ((42,) if quick else (11,42,73)):
        for eta in (.1,.88,1.5):
            for probability in (0.,.25,1.):
                c=replace(static_percolation(),target_count=300 if quick else 1000,seed=seed,
                          stellar_density_pc3=eta/(10/3.26156378)**3,
                          colonizing_probability=probability,render_cells=8)
                e=StellarEngine(c)
                expected,neighbors,largest=graph_reference(e.world,e.radius,e.site_trait,int(e.initial_indices[0]))
                e.advance(e.count*(e.max_flight+c.launch_interval_yr/1e6)*1.01)
                match=bool(np.array_equal(expected,e.last_settlement>=0))
                row=dict(family="static",seed=seed,eta=eta,colonizing_probability=probability,
                         config=c.to_dict(),reachable=int(expected.sum()),visited=int(np.count_nonzero(e.visits)),
                         graph_match=match,mean_additional_reachable=neighbors,largest_component=largest,
                         occupied=e.occupied_count,dormant=int(np.count_nonzero(e.status==3)))
                rows.append(row)
                if not match:
                    raise AssertionError(f"Independent graph mismatch: {row}")
    return rows


def moving_case(c,label,record=False):
    started=time.perf_counter()
    radius=c.range_ly/3.26156378
    eta=float(c.target_count/np.prod(c.box_size)*radius**3)
    # Published characteristic time, using its stated scalar vs = 30 km/s.
    tc=radius/(math.pi*eta*30*1.022712)
    tl=(1-math.exp(-4*math.pi/3*eta))*c.launch_interval_yr/1e6+math.exp(-4*math.pi/3*eta)*tc
    homogeneous=max(0.,1-tl/c.lifetime_myr)
    e=StellarEngine(c)
    replay=Replay(c)
    series=[]
    integral_start=None
    for k in range(81):
        e.advance(k*tc/4)
        if k==76:
            integral_start=e.occupation_integral()
        series.append(dict(time_myr=e.time_myr,occupied=e.occupied_count,productive=int(np.count_nonzero(e.status==2)),
                           inflight=len(e.missions),visited=int(np.count_nonzero(e.visits))))
        if record and k%2==0:
            replay.append(e.snapshot())
        if k and k%20==0:
            print(f"  {label}: {k/4:g}/20 Tc, occupied={e.occupied_count}, {time.perf_counter()-started:.1f}s",flush=True)
    average=(e.occupation_integral()-integral_start)/(tc*np.count_nonzero(e.eligible))
    late_unique=int(np.count_nonzero(e.last_settlement>=10*tc))
    row=dict(family="moving",label=label,config=c.to_dict(),eta=float(eta),tc_myr=tc,tl_myr=tl,
             homogeneous_prediction=homogeneous,mean_final_tc_fraction=average,
             distinct_settled_latter_half=late_unique,
             paper_six_system_filter_fraction=average if late_unique>=6 else 0.,
             elapsed_s=time.perf_counter()-started,metrics=e.metrics(),series=series)
    if record:
        path=ROOT/"outputs/stellar-carroll-local.replay.npz"
        path.parent.mkdir(exist_ok=True)
        replay.save(path,e.metrics_history)
        e.checkpoint(ROOT/"outputs/stellar-carroll-local.checkpoint.npz")
        row["local_replay"]=str(path.relative_to(ROOT))
    return row


def mechanism_cases():
    rows=[]
    for family,c in (("selective_k",replace(selective_k(),target_count=1000,render_cells=8)),
                     ("resource_budget",replace(static_percolation(),target_count=1000,render_cells=8,
                                                colonizing_probability=1,launch_cost=.6))):
        e=StellarEngine(c)
        e.advance(.5)
        m=e.metrics()
        if family=="selective_k":
            foreign=(e.last_settlement>=0)&~e.eligible
            foreign[e.initial_indices]=False
            assert not foreign.any()
        rows.append(dict(family=family,config=c.to_dict(),metrics=m))
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick",action="store_true",help="Development smoke campaign, not the reference report")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    output=args.output or ROOT/("outputs/stellar-smoke.json" if args.quick else "research/stellar-benchmarks-0.3.json")
    rows=static_cases(args.quick)+mechanism_cases()
    cases=[(1000,42,250),(1000,42,125),(1000,42,62.5),(1000,11,250),(1000,73,250),
           (10000,42,250),(10000,42,125)] if not args.quick else [(200,42,1000)]
    for n,seed,check in cases:
        c=replace(carroll_local(target_count=n,seed=seed,check_yr=check),render_cells=48)
        label=f"N{n}-seed{seed}-check{check:g}yr"
        print(label,flush=True)
        rows.append(moving_case(c,label,record=(n==10000 and check==250)))
        output.parent.mkdir(parents=True,exist_ok=True)
        (ROOT/"outputs/stellar-progress.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
    if not args.quick:
        for label,changes in (("fixed-lifetime",dict(lifetime_law="fixed")),
                              ("sigma-1d-speed",dict(speed_convention="sigma_1d"))):
            print(label,flush=True)
            rows.append(moving_case(replace(carroll_local(target_count=1000),render_cells=8,**changes),label))
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((ROOT/"galaxyspread/stellar").glob("*.py"))}
    hashes[str(Path(__file__).relative_to(ROOT))]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    contracts={key:{k:v for k,v in values.items() if k!="factory"} for key,values in PROFILES.items()}
    report=dict(model="stellar-events-0.3",created_utc=datetime.now(timezone.utc).isoformat(),
                python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
                source_hashes=hashes,profile_contracts=contracts,rows=rows,
                limitations=["Rule-level local reference, not a certified replication of a published panel",
                             "One seed at N=10000 and paired refinements do not establish ensemble convergence",
                             "Finite box, no galactic rotation, ballistic velocities, specified lifetime assumption",
                             "No digitized published figure data used; static comparisons use an independent graph algorithm"])
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    flat=[]
    for r in rows:
        c=r["config"]
        flat.append(dict(family=r["family"],label=r.get("label",""),N=c["target_count"],seed=c["seed"],
                         check_yr=c["encounter_check_yr"],lifetime_law=c["lifetime_law"],speed_convention=c["speed_convention"],
                         eta=r.get("eta",""),colonizing_probability=c["colonizing_probability"],
                         graph_match=r.get("graph_match",""),visited=r.get("visited",""),
                         average_fraction=r.get("mean_final_tc_fraction",""),
                         filtered_fraction=r.get("paper_six_system_filter_fraction",""),elapsed_s=r.get("elapsed_s","")))
    with output.with_suffix(".csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(flat[0]),lineterminator="\n")
        writer.writeheader(); writer.writerows(flat)
    print(output,flush=True)


if __name__=="__main__":
    main()
