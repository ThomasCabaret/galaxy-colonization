"""A scoped, reproducible first comparison with Carroll-Nellenback et al.

python scripts/benchmark_literature.py
This does NOT reproduce the 117 discrete moving-star simulations or figure 9.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import warnings

from numba.core.errors import NumbaPerformanceWarning

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from galaxyspread.engine import MODEL_VERSION
from galaxyspread.literature import PAPER_URL,carroll_2019_parameters,run_uniform


def campaign():
    rows=[]
    # Same effective-rate equilibrium law; neutral resources; no fabricated
    # star counts, visit probabilities or spatial correlation measurements.
    for ratio in (.5,.8,1.2,2,5,20):
        p=carroll_2019_parameters(1,ratio*1000)
        for refinement in (1,2):
            result=run_uniform(p,1000.0,refinement=refinement)
            row=dict(group="shared_equilibrium_law",case=f"Ts_over_Tl_{ratio:g}",
                     rate_mode="imposed_effective_rate",parameters=p,
                     paper_comparison_target=max(0,1-1/ratio),**result)
            rows.append(row)
            print(f"shared Ts/Tl={ratio:g}, refinement={refinement}: X={row['measured_fraction']:.8f}",flush=True)
    points=[(f"f{f:g}_Ts{ts:g}",carroll_2019_parameters(f,ts))
            for f in (.01,.03,.1,.3,1) for ts in (1e4,1e5,1e6)]
    points.append(("figure10_eta0.1_Ts125000",carroll_2019_parameters(1,125000,eta=.1)))
    # Imposing the published effective rate changes a closure. We report the
    # adapter separately and do not call it a native parameter-only match.
    matched_cases={"f0.03_Ts10000","f0.03_Ts1e+06","f0.1_Ts100000",
                   "f1_Ts10000","figure10_eta0.1_Ts125000"}
    for name,p in points:
        modes=[("native_physical_settings",p["native_beta_per_myr"])]
        if name in matched_cases:
            modes.append(("matched_paper_effective_rate",p["paper_beta_per_myr"]))
        for mode,beta in modes:
            for refinement in (1,2):
                result=run_uniform(p,beta,refinement=refinement)
                rows.append(dict(group="selected_published_parameter_points",case=name,
                                 rate_mode=mode,parameters=p,
                                 paper_comparison_target=p["paper_basic_equilibrium"],**result))
                print(f"{name}, {mode}, refinement={refinement}: X={result['measured_fraction']:.8f}",flush=True)
    return rows


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="research/literature-benchmark-2019.json")
    args=parser.parse_args()
    warnings.simplefilter("ignore",NumbaPerformanceWarning)
    started=time.perf_counter()
    rows=campaign()
    comparisons={}
    for row in rows:
        key=(row["group"],row["case"],row["rate_mode"])
        comparisons.setdefault(key,[]).append(row)
    refinements=[abs(v[0]["measured_fraction"]-v[1]["measured_fraction"])
                 for v in comparisons.values() if len(v)==2]
    half_steps=all(abs(v[0]["internal_dt_myr"]-2*v[1]["internal_dt_myr"])<1e-12
                   for v in comparisons.values() if len(v)==2)
    shared=[r for r in rows if r["group"]=="shared_equilibrium_law"]
    matched=[r for r in rows if r["rate_mode"]=="matched_paper_effective_rate"]
    native=[r for r in rows if r["rate_mode"]=="native_physical_settings"]
    report=dict(model=MODEL_VERSION,source_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        source_url=PAPER_URL,elapsed_s=time.perf_counter()-started,
        scope="Equation-level homogeneous equilibrium comparison using the actual CUDA Engine, plus a comparison of different rate closures at selected physical settings. NOT a reproduction of the moving-star simulation panels.",
        comparability=dict(published_targets="section V equation 32; appendix X.2 target-reservation equilibrium shown only as a reference",
            published_figure9_replication=False,spatial_fronts_tested=False,stellar_clustering_tested=False,
            earth_visit_probabilities_tested=False,stochastic_population_tested=False,
            same_transient_equations=False,reason="Our renewal includes a fixed flight delay; the section V ODE has no delay. Their common equilibrium can be tested without claiming identical transients.",
            neutralized=["resource depletion","resource recovery","resource contrast","maturation after arrival","Galactic density gradients"],
            changed_by_experiment=["uniform periodic environment","effective rate imposed only in explicitly labelled adapter runs"]),
        acceptance=dict(shared_law_max_absolute_error=max(abs(r["measured_fraction"]-r["paper_comparison_target"]) for r in shared),
            matched_rate_max_absolute_error=max(abs(r["measured_fraction"]-r["paper_comparison_target"]) for r in matched),
            all_runs_max_error_to_own_equilibrium=max(r["absolute_equilibrium_error"] for r in rows),
            maximum_timestep_refinement_difference=max(refinements),
            all_refined_internal_steps_exactly_halved=half_steps,
            maximum_final_window_drift=max(r["final_window_drift"] for r in rows),
            native_max_difference_to_paper_basic_equilibrium=max(abs(r["measured_fraction"]-r["paper_comparison_target"]) for r in native),
            full_publication_simulation_reproduced=False),rows=rows)
    source_files=["galaxyspread/engine.py","galaxyspread/kernels.py","galaxyspread/renewal.py","galaxyspread/config.py","galaxyspread/dispersal.py","galaxyspread/literature.py","scripts/benchmark_literature.py"]
    report["source_sha256"]={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in source_files}
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    columns=["group","case","rate_mode","substep_refinement","internal_dt_myr","beta_per_myr","measured_fraction","paper_comparison_target","equilibrium_prediction","absolute_equilibrium_error","final_window_drift","horizon_myr","internal_steps"]
    with path.with_suffix(".csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=columns,lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:row[k] for k in columns})
    print(json.dumps(report["acceptance"],indent=2),flush=True)
    print(path.resolve(),flush=True)


if __name__=="__main__":
    main()
