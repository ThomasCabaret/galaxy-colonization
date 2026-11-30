"""Reproducible diagnostics of the *unchanged* production model.

Synthetic homogeneous probes are not Milky Way predictions. Analytical limits
are identified separately from direct CUDA measurements in the JSON report.
"""
import argparse
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import warnings

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from galaxyspread.config import Config
from galaxyspread.engine import Engine, MODEL_VERSION, milky_way_parameters

if MODEL_VERSION != "mesoscopic-relay-0.1":
    raise SystemExit("Audit historique 0.1 : consulter research/audit-results.json ou exécuter ce script au commit 185d27d. Pour le moteur actuel : python scripts/validate_numerics.py")


def mean_field_equilibrium(cycle,crossing,quality,lifetime,depletion,recovery,dt,cutoff):
    """Positive fixed point of the homogeneous production mean map.

    Mature patches, same quality and stock everywhere; binomial means replace
    draws. This is a code-derived diagnostic, not an independent physical law.
    """
    death=1/lifetime
    survival=math.exp(-death*dt)
    exposure=-math.expm1(-death*dt)/(death*dt)
    beta=math.log(2)/cycle

    def residual(x):
        stock=1/(1+recovery/depletion*x*exposure)
        fuel=quality*max(0,(stock-cutoff)/(1-cutoff))
        hazard=x*(beta*fuel+fuel*fuel/crossing)*exposure
        return x*survival+(1-x)*(-math.expm1(-hazard*dt))-x

    lo,hi=1e-10,1.0
    if residual(lo)<=0:
        return 0.0
    for _ in range(100):
        mid=(lo+hi)/2
        if residual(mid)>0:
            lo=mid
        else:
            hi=mid
    return (lo+hi)/2


def analytical_probes():
    cycle=.1
    spacing=5.0
    death=7.5
    rows=[]
    for cell in (50,100,200):
        crossing=cell*cycle/spacing
        beta=math.log(2)/cycle+1/crossing
        rows.append(dict(cell_pc=cell,cycle_myr=cycle,crossing_myr=crossing,
                         total_birth_rate_per_myr=beta,death_rate_per_myr=death,
                         low_density_reproduction_ratio=beta/death,
                         mean_field_outcome="growth" if beta>death else "decline"))
    mu=10.0
    base_cycle=.012
    blocked_probability=math.exp(-mu)
    return dict(
        space_threshold=dict(kind="analytical homogeneous mature infinite-lattice linearization",
                             formula="beta = ln(2)/T + 1/T_cross; T_cross = h*T/ell; growth iff beta > delta",
                             rows=rows),
        static_mixture=dict(kind="analytical evaluation of the sigma=0 production closure",
                            expected_targets_in_range=mu,probability_any_target=1-blocked_probability,
                            base_cycle_myr=base_cycle,
                            production_cycle_myr=base_cycle+blocked_probability*1e15,
                            issue="A tiny isolated fraction is averaged into all cycle times. Connected systems are effectively blocked too."),
        face_lattice=dict(kind="geometric causal-envelope ratio, not measured wave velocity",
                          axis_path_over_euclidean=1.0,plane_diagonal_path_over_euclidean=math.sqrt(2),
                          space_diagonal_path_over_euclidean=math.sqrt(3)))


def temporal_probe():
    cycle=.011
    initial=.01
    horizon=.1
    beta=math.log(2)/cycle
    exact=1/(1+(1/initial-1)*math.exp(-beta*horizon))
    rows=[]
    for dt in (.05,.025,.0125,.00625,.003125,.0015625,.00078125,.000390625):
        samples=[]
        for seed in (0,1,2):
            config=replace(Config(),nx=8,ny=8,nz=8,cell_pc=400.0,origin_radius_pc=0.0,
                           lifetime_myr=0.0,depletion_myr=0.0,recovery_myr=0.0,
                           resource_contrast=0.0,spiral_contrast=0.0,dt_myr=dt,seed=seed)
            engine=Engine(config)
            env=np.zeros((engine.count,5),np.float32)
            env[:,0]=100_000
            env[:,1]=1_000_000
            env[:,2]=1
            env[:,3]=1000
            env[:,4]=cycle
            state=np.zeros((engine.count,4),np.float32)
            state[:,0]=1000
            state[:,1]=1
            state[:,2]=1000
            state[:,3]=1e9  # disable external flux, isolate local reproduction
            engine.env.copy_to_device(env)
            engine.state.copy_to_device(state)
            engine.step(round(horizon/dt))
            samples.append(float(engine.state.copy_to_host()[:,0].mean()/100_000))
            del engine
        average=float(np.mean(samples))
        rows.append(dict(dt_myr=dt,mean_occupied_fraction=average,
                         std_across_three_seeds=float(np.std(samples,ddof=1)),
                         exact_continuous_logistic_fraction=exact,
                         relative_error=(average-exact)/exact))
    return dict(kind="direct CUDA, 512 independent homogeneous patches, K=100000; no transport/death/resources",
                initial_fraction=initial,cycle_myr=cycle,horizon_myr=horizon,rows=rows)


def spatial_and_resource_probes():
    base=replace(Config(),nx=128,ny=128,nz=16,cell_pc=400.0,dt_myr=.05,
                 range_ly=30.0,initial_systems=64)
    rows=[]
    for contrast in (0,.35,.7,1):
        engine=Engine(replace(base,resource_contrast=float(contrast)))
        env=engine.env.copy_to_host()
        capacity=env[:,0].astype(np.float64)
        q=env[:,2]
        rows.append(dict(resource_contrast=contrast,
                         mean_quality_weighted_by_capacity=float(np.dot(capacity,q)/capacity.sum()),
                         permanently_zero_quality_capacity_fraction=float(capacity[q==0].sum()/capacity.sum()),
                         origin_quality=float(q[engine.origin_index])))
        del engine
    static=[]
    for sigma in (0.0,30.0):
        c=replace(base,nx=64,ny=64,nz=16,suitable_fraction=.05,resource_contrast=0.0,
                  origin_angle_deg=0.0,stellar_dispersion_kms=sigma)
        engine=Engine(c)
        env=engine.env.copy_to_host()[engine.origin_index]
        reach=c.range_ly/3.26156378
        density=float(env[1])*c.suitable_fraction/c.cell_pc**3
        static.append(dict(stellar_dispersion_kms=sigma,expected_targets_in_range=4/3*math.pi*density*reach**3,
                           cycle_myr=float(env[4]),crossing_myr=float(env[3])))
        del engine
    c=replace(base,resource_contrast=.7,depletion_myr=2,recovery_myr=100,lifetime_myr=10)
    engine=Engine(c)
    env=engine.env.copy_to_host()[engine.origin_index]
    sensitivity=[]
    for cutoff in (.01,.05,.10,.20):
        x=mean_field_equilibrium(float(env[4]),float(env[3]),float(env[2]),c.lifetime_myr,
                                 c.depletion_myr,c.recovery_myr,c.dt_myr,cutoff)
        sensitivity.append(dict(stock_cutoff=cutoff,homogeneous_occupied_fraction=x))
    result=dict(resource_contrast=dict(kind="direct production initialization, fixed seed and density",rows=rows),
                static_limit=dict(kind="direct production initialization near the Sun; only sigma changes",rows=static),
                resource_cutoff=dict(kind="code-derived homogeneous mean-map fixed point; no heterogeneous Milky Way prediction",
                                     origin_quality=float(env[2]),cycle_myr=float(env[4]),crossing_myr=float(env[3]),
                                     depletion_myr=c.depletion_myr,recovery_myr=c.recovery_myr,lifetime_myr=c.lifetime_myr,
                                     dt_myr=c.dt_myr,rows=sensitivity))
    del engine
    path=ROOT/"outputs/demo-earth.replay.json"
    if path.exists():
        demo=json.loads(path.read_text(encoding="utf-8"))
        m=demo["metrics"]
        dc=demo["config"]
        exposure=-math.expm1(-dc["dt_myr"]/dc["lifetime_myr"])/(dc["dt_myr"]/dc["lifetime_myr"])
        stock=m["origin_resource"]
        balance=dc["depletion_myr"]/dc["recovery_myr"]*(1-stock)/(stock*exposure)
        result["demo_resource_balance"]=dict(kind="stationary resource-balance diagnostic using the locally available recorded demo",
                                              time_myr=m["time_myr"],origin_stock=stock,
                                              recorded_origin_occupied_fraction=m["origin_occupied"]/m["origin_capacity"],
                                              resource_balance_fraction=balance)
        matching=next((row for row in rows if row["resource_contrast"]==dc["resource_contrast"]),None)
        fields=("nx","ny","nz","cell_pc","seed","suitable_fraction","system_mass_msun","spiral_contrast")
        if matching and all(getattr(base,key)==dc[key] for key in fields) and matching["origin_quality"]>0:
            forbidden=matching["permanently_zero_quality_capacity_fraction"]
            never=1-m["ever_fraction"]
            result["demo_forbidden_regions"]=dict(kind="exact structural exclusion plus recorded expected visit counts; matching density/resource-field configuration",
                                                 forbidden_capacity_fraction=forbidden,never_visited_fraction=never,
                                                 forbidden_share_of_never_visited=forbidden/max(never,1e-30),
                                                 maximum_visitable_capacity_fraction=1-forbidden)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="research/audit-results.json")
    parser.add_argument("--analytic-only",action="store_true")
    args=parser.parse_args()
    from numba import cuda
    from numba.core.errors import NumbaPerformanceWarning
    warnings.simplefilter("ignore",NumbaPerformanceWarning)  # deliberately tiny diagnostic grids
    head=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,capture_output=True,text=True).stdout.strip()
    report=dict(review_date="2026-11-30",baseline_commit=head,model_version=MODEL_VERSION,
                production_files_sha256={str(p.relative_to(ROOT)).replace("\\","/"):hashlib.sha256(p.read_bytes()).hexdigest()
                                          for p in [ROOT/"galaxyspread/config.py",ROOT/"galaxyspread/kernels.py",ROOT/"galaxyspread/engine.py"]},
                analytical=analytical_probes())
    if not args.analytic_only and cuda.is_available():
        report["temporal_convergence"]=temporal_probe()
        report.update(spatial_and_resource_probes())
    else:
        report["gpu_diagnostics"]="not run"
    mw=milky_way_parameters()
    density=sum(mw[i]/(2*mw[i+2])*math.exp(-8200/mw[i+1]) for i in (0,3))/Config().system_mass_msun
    report["local_density_order_check"]=dict(kind="axisymmetric disk-only mid-plane calculation, no arms or voxel averaging",
                                             model_systems_pc3=density,
                                             reyle_2021_systems_pc3=339/(4/3*math.pi*10**3),
                                             note="2021 sample definition includes substellar systems; use a versioned population selection for final calibration.")
    output=Path(args.output)
    if not output.is_absolute():
        output=ROOT/output
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    print(output,flush=True)
    print(json.dumps(report,indent=2,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
