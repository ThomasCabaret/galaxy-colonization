"""Convergence before calibration. All cases here are synthetic.

python scripts/validate_numerics.py --output research/numerics-0.2.json
No large numerical arrays are written to the repository.
"""
import argparse
from dataclasses import replace
import gc
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import warnings

import numpy as np
from numba.core.errors import NumbaPerformanceWarning

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from galaxyspread.engine import Engine,MODEL_VERSION
from galaxyspread.config import Config
from galaxyspread.dispersal import shell_kernel,linear_front_speed
from galaxyspread.validation import homogeneous_engine,homogeneous_reference,planar_engine,front_position


def temporal():
    e=homogeneous_engine(radius=10,beta=20,dt=.01,lifetime=.1,depletion=.2,recovery=1)
    reference=homogeneous_reference(20,e.plan["delay_myr"],.1,.2,1,.5,subdivisions=2000)
    finer=homogeneous_reference(20,e.plan["delay_myr"],.1,.2,1,.5,subdivisions=4000)
    rows=[]
    for tolerance in (.2,.1,.05,.025):
        e=homogeneous_engine(radius=10,beta=20,dt=.01,lifetime=.1,depletion=.2,recovery=1,tolerance=tolerance)
        e.step(50)
        values=e.state.copy_to_host()[0,:3].astype(float)/[1000,1,1000]
        rows.append(dict(tolerance=tolerance,internal_dt_myr=e.plan["dt_myr"],values=values.tolist(),
                         occupied_relative_error=float(abs(values[0]-finer[0])/finer[0])))
    return dict(kind="homogeneous delayed mean-field equation, independent fine CPU RK4 reference",
                horizon_myr=.5,reference=finer.tolist(),reference_refinement_max_difference=float(np.max(abs(reference-finer))),rows=rows)


def criticality():
    rows=[]
    for cell in (50,100,200):
        e=homogeneous_engine(cell=cell,radius=10,beta=5,lifetime=.1,dt=.02)
        e.step(20)
        rows.append(dict(cell_pc=cell,occupied_fraction=float(e.state.copy_to_host()[0,0]/(.001*cell**3)),
                         reproduction_ratio=.5))
    return dict(kind="direct GPU homogeneous declining case; same physical rates",rows=rows)


def spatial_3d():
    fields=[]
    rows=[]
    for cell in (100,50,25):
        n=round(3200/cell)
        e=homogeneous_engine(n=n,cell=cell,radius=400,beta=5,dt=.02,lifetime=1,
                             initial_systems=1000,tolerance=.05)
        start=time.perf_counter()
        e.step(100)
        state=e.state.copy_to_host()[:,0].reshape(n,n,n)
        fraction=state/(.001*cell**3)
        rows.append(dict(cell_pc=cell,voxels=e.count,time_myr=2,
                         expected_occupied=float(state.sum(dtype=np.float64)),elapsed_s=time.perf_counter()-start))
        fields.append(fraction)
        del e
        gc.collect()
    for i in (0,1):
        fine=fields[i+1]
        n=fields[i].shape[0]
        restricted=fine.reshape(n,2,n,2,n,2).mean(axis=(1,3,5))
        rows[i]["relative_L1_to_next_mesh"]=float(np.sum(abs(fields[i]-restricted))/np.sum(abs(restricted)))
        rows[i]["relative_total_difference_to_next_mesh"]=abs(rows[i]["expected_occupied"]-rows[i+1]["expected_occupied"])/rows[i+1]["expected_occupied"]
    return dict(kind="3D compact seed, homogeneous medium, radius 400 pc, same 3.2 kpc periodic cube; numerical benchmark, not Galactic assumptions",rows=rows)


def planar_fronts():
    rows=[]
    for scheme,cells in (("moment",(100,50,25)),("exponential_fv",(100,50,25,12.5,3.125,.78125,.390625,.1953125))):
        for cell in cells:
            e=planar_engine(cell,scheme=scheme)
            e.step(50)
            x0=front_position(e)
            e.step(50)
            x1=front_position(e)
            rows.append(dict(scheme=scheme,cell_pc=cell,voxels=e.count,
                             position_at_half_myr_pc=x0,position_at_one_myr_pc=x1,
                             measured_speed_pc_myr=None if x0 is None or x1 is None else 2*(x1-x0),
                             boundary_reached=x0 is None or x1 is None,
                             expected_occupation_fraction=float(e.metrics()["occupied_fraction"])))
            print(f"front {scheme} h={cell}: {x0} -> {x1}",flush=True)
            del e
            gc.collect()
    return dict(kind="planar front, physical radius 3.066 pc, same 1.6 kpc periodic length, threshold occupancy 0.1, speed measured over 0.5-1 Myr; boundary-filled runs have no measurable speed",
                coarse_grid_validation="FAILED: neither moment fitting nor exponential source reconstruction resolves a front much narrower than one voxel; the local nonlinear birth closure is also unresolved",rows=rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="research/numerics-0.2.json")
    parser.add_argument("--skip-3d",action="store_true")
    parser.add_argument("--benchmark",action="store_true")
    args=parser.parse_args()
    warnings.simplefilter("ignore",NumbaPerformanceWarning)
    report=dict(model=MODEL_VERSION,scope="Numerical verification, not empirical calibration; mean-field stochastic extinction and static percolation are not tested by these deterministic cases",
                temporal=temporal(),criticality=criticality(),planar=planar_fronts())
    radius=10/3.26156378
    delay=.01+radius/(.01*306601.394)
    report["linear_front_prediction"]={
        "kind":"homogeneous continuous linear spreading relation H+delta=beta M(p) exp(-tau H); minimum H(p)/p; no grid or timestep",
        "axis_26":linear_front_speed(1000,.1,delay,radius),
        "face_diagonal_26":linear_front_speed(1000,.1,delay,radius,direction=(1,1,0)),
        "body_diagonal_26":linear_front_speed(1000,.1,delay,radius,direction=(1,1,1)),
        "continuous_shell":linear_front_speed(1000,.1,delay,radius,angular=False)}
    if not args.skip_3d:
        report["spatial_3d"]=spatial_3d()
    if args.benchmark:
        e=Engine(Config())
        e.step(2)
        timings=[]
        for _ in range(3):
            e.step()
            timings.append(e.last_step_ms)
        report["benchmark"]=dict(device=e.device,voxels=e.count,internal_substeps=e.plan["substeps"],
                                 median_output_step_ms=float(np.median(timings)),internal_dt_myr=e.plan["dt_myr"])
    report["acceptance"]=dict(
        homogeneous_criticality_mesh_independent=max(r["occupied_fraction"] for r in report["criticality"]["rows"])-min(r["occupied_fraction"] for r in report["criticality"]["rows"])<1e-8,
        temporal_reference_relative_error_below_1e_4=report["temporal"]["rows"][1]["occupied_relative_error"]<1e-4,
        coarse_galactic_fronts_validated=False,
        empirical_parameters_calibrated=False)
    fine_fronts=report["planar"]["rows"][-2:]
    report["acceptance"]["resolved_planar_speed_change_below_0_1_percent"] = abs(fine_fronts[0]["measured_speed_pc_myr"]-fine_fronts[1]["measured_speed_pc_myr"])/fine_fronts[1]["measured_speed_pc_myr"]<.001
    predicted=report["linear_front_prediction"]["axis_26"]["speed_pc_myr"]
    report["acceptance"]["resolved_planar_speed_within_1_percent_of_linear_prediction"] = abs(fine_fronts[-1]["measured_speed_pc_myr"]-predicted)/predicted<.01
    if "spatial_3d" in report:
        report["acceptance"]["resolved_3d_L1_change_below_1_5_percent"] = report["spatial_3d"]["rows"][1]["relative_L1_to_next_mesh"]<.015
    root=Path(__file__).resolve().parents[1]
    source_files=["galaxyspread/config.py","galaxyspread/dispersal.py","galaxyspread/renewal.py","galaxyspread/kernels.py","galaxyspread/engine.py","galaxyspread/validation.py","scripts/validate_numerics.py"]
    report["source_sha256"]={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in source_files}
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(path.resolve(),flush=True)


if __name__=="__main__":
    main()
