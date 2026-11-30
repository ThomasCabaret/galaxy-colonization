"""Plot the saved campaign; analyze the optional local final checkpoint."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.spatial import cKDTree
from galaxyspread.stellar.engine import StellarEngine


def spatial_analysis(e):
    positions=e.world.at(e.time_myr,periodic=e.periodic)+e.world.box/2
    occupied=e.status!=0
    tree=cKDTree(positions,boxsize=e.world.box)
    pairs=tree.query_pairs(e.radius,output_type="ndarray")
    degree=np.bincount(pairs.ravel(),minlength=e.count)
    both=occupied[pairs].all(axis=1)
    denominator=int(degree[occupied].sum())
    neighbor=float(2*np.count_nonzero(both)/denominator) if denominator else None
    random_baseline=(int(occupied.sum())-1)/(e.count-1)
    empty_distances=cKDTree(positions[occupied],boxsize=e.world.box).query(positions[~occupied])[0] if occupied.any() else []
    return dict(model=e.model_version,time_myr=e.time_myr,config=e.config.to_dict(),
                occupied=int(occupied.sum()),neighbor_radius_pc=e.radius,
                occupied_neighbor_fraction=neighbor,uniform_label_baseline=random_baseline,
                neighbor_enrichment=neighbor/random_baseline if random_baseline and neighbor is not None else None,
                mean_degree_all=float(degree.mean()),mean_degree_occupied=float(degree[occupied].mean()) if occupied.any() else None,
                nearest_inhabited_distance_from_empty_pc_quantiles=np.quantile(empty_distances,[.1,.5,.9]).tolist() if len(empty_distances) else None,
                interpretation="Single final periodic snapshot; spatial clustering diagnostic, not ensemble significance or a terrestrial posterior",
                metrics=e.metrics())


def main():
    report=json.loads((ROOT/"research/stellar-benchmarks-0.3.json").read_text(encoding="utf-8"))
    rows=report["rows"]
    moving=[r for r in rows if r["family"]=="moving"]
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout="constrained")
    ax=axes[0,0]
    for r in moving:
        c=r["config"]
        if c["lifetime_law"]!="exponential" or c["speed_convention"]!="mean_3d":
            continue
        if c["target_count"]==1000 and c["encounter_check_yr"]!=250:
            continue
        color="#16875b" if c["target_count"]==10000 else "#8e9ba8"
        ax.plot([v["time_myr"] for v in r["series"]],[v["occupied"]/c["target_count"]*100 for v in r["series"]],
                color=color,alpha=.8,lw=1.5 if c["target_count"]==10000 else 1,
                linestyle="--" if c["encounter_check_yr"]==125 else "-",
                label=f"N={c['target_count']}, graine {c['seed']}, {c['encounter_check_yr']:g} ans")
    ax.axhline(0,color="#b84242",ls=":",label="Équilibre homogène : 0 %")
    ax.set(title="A · Étoiles mobiles avec extinction",xlabel="Temps (Ma)",ylabel="Systèmes habités (%)")
    ax.legend(fontsize=7)
    ax=axes[0,1]
    selected=[r for r in moving if r["config"]["seed"]==42 and r["config"]["lifetime_law"]=="exponential" and r["config"]["speed_convention"]=="mean_3d"]
    ax.bar(np.arange(len(selected)),[100*r["mean_final_tc_fraction"] for r in selected],color=["#7c93ad" if r["config"]["target_count"]==1000 else "#16875b" for r in selected])
    ax.set_xticks(np.arange(len(selected)),[f"N={r['config']['target_count']}\n{r['config']['encounter_check_yr']:g} ans" for r in selected],fontsize=8)
    ax.set(title="B · Moyenne sur le dernier temps Tc",ylabel="Habités (%) · une graine appariée")
    ax.text(.02,.97,"Ces barres ne prouvent pas la convergence d'un ensemble.",transform=ax.transAxes,va="top",fontsize=8)
    ax=axes[1,0]
    checkpoint=ROOT/"outputs/stellar-carroll-local.checkpoint.npz"
    if checkpoint.exists():
        e=StellarEngine.restore(checkpoint)
        positions=e.world.at(e.time_myr,periodic=True)
        for mask,color,label,size in ((e.visits==0,"#a8b8ce","Jamais habité",2),
                                     ((e.visits>0)&(e.status==0),"#ce479a","Abandonné",3),
                                     (e.status!=0,"#16875b","Habité",9)):
            ax.scatter(positions[mask,0],positions[mask,1],c=color,s=size,alpha=.6,label=label,rasterized=True,linewidths=0)
        ax.set_aspect("equal")
        ax.set(title=f"C · Projection XY à {e.time_myr:.2f} Ma (10 000 systèmes)",xlabel="x (pc)",ylabel="y (pc)")
        ax.legend(fontsize=7,loc="upper right")
        analysis=spatial_analysis(e)
        (ROOT/"research/stellar-spatial-0.3.json").write_text(json.dumps(analysis,indent=2)+"\n",encoding="utf-8",newline="\n")
    else:
        ax.text(.5,.5,"Checkpoint local absent : relancer la campagne",ha="center",va="center",transform=ax.transAxes)
        ax.axis("off")
    ax=axes[1,1]
    for eta,color in ((.1,"#8495ab"),(.88,"#ba8d32"),(1.5,"#5646a6")):
        means=[]; lows=[]; highs=[]
        for p in (0.,.25,1.):
            values=np.array([r["visited"]/r["config"]["target_count"]*100 for r in rows if r["family"]=="static" and r["eta"]==eta and r["colonizing_probability"]==p])
            means.append(values.mean()); lows.append(max(0.,values.mean()-values.min())); highs.append(max(0.,values.max()-values.mean()))
        ax.errorbar([0,.25,1],means,yerr=[lows,highs],color=color,marker="o",capsize=3,label=f"η={eta:g}")
    ax.set(title="D · Percolation statique, N=1 000",xlabel="Probabilité d'essaimage",ylabel="Fraction finale visitée (%)")
    ax.legend(fontsize=8,title="Moyenne et min–max, 3 graines",title_fontsize=8)
    for ax in axes.ravel():
        ax.spines[["right","top"]].set_visible(False)
        ax.grid(alpha=.15)
    fig.suptitle("Référence individuelle 0.3 · tests de familles, réplication publiée non certifiée",fontsize=14)
    output=ROOT/"research/figures/stellar-benchmarks-0.3.png"
    output.parent.mkdir(exist_ok=True)
    fig.savefig(output,dpi=160)
    print(output)


if __name__=="__main__":
    main()
