"""Plot our homogeneous checks; never label these as a figure-9 replication."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",default="research/literature-benchmark-2019.json")
    parser.add_argument("--output",default="research/figures/literature-equilibria-2019.png")
    args=parser.parse_args()
    report=json.loads(Path(args.input).read_text(encoding="utf-8"))
    rows=report["rows"]
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    fig,axes=plt.subplots(1,2,figsize=(11.5,4.7),gridspec_kw={"width_ratios":[1,1.35]})
    q=np.geomspace(.4,30,500)
    axes[0].plot(q,np.maximum(0,1-1/q),color="#283b52",lw=2,label="Loi d'équilibre commune")
    for level,marker in ((1,"o"),(2,"+")):
        selected=[r for r in rows if r["group"]=="shared_equilibrium_law" and r["substep_refinement"]==level]
        ratios=[r["parameters"]["lifetime_myr"]*1000 for r in selected]
        style={"facecolors":"none","edgecolors":"#008e82"} if level==1 else {"color":"#008e82"}
        axes[0].scatter(ratios,[r["measured_fraction"] for r in selected],marker=marker,s=52,
                        label="CUDA" if level==1 else "CUDA, pas interne divisé par 2",zorder=3,**style)
    axes[0].set(xscale="log",xlabel="Durée de vie / période effective de départ",ylabel="Fraction productive",
                ylim=(-.025,1.03),title="A. Même taux effectif")
    axes[0].grid(alpha=.18)
    axes[0].legend(loc="lower right",fontsize=8,frameon=False)
    cases=[("f0.03_Ts1e+06","f = 0,03\nDurée de vie = 1 Ma"),
           ("figure10_eta0.1_Ts125000","eta = 0,1\nDurée de vie = 0,125 Ma")]
    positions=np.arange(len(cases))
    width=.25
    colors=["#283b52","#008e82","#ca6d24"]
    groups=[[],[],[]]
    for case,label in cases:
        selected=[r for r in rows if r["case"]==case and r["substep_refinement"]==2]
        native=next(r for r in selected if r["rate_mode"]=="native_physical_settings")
        matched=next(r for r in selected if r["rate_mode"]=="matched_paper_effective_rate")
        groups[0].append(native["paper_comparison_target"])
        groups[1].append(matched["measured_fraction"])
        groups[2].append(native["measured_fraction"])
    for index,(values,color,label) in enumerate(zip(groups,colors,
        ["Formule homogène publiée (éq. 32)","CUDA, taux effectif du papier imposé","CUDA, règle native"])):
        bars=axes[1].bar(positions+(index-1)*width,values,width,color=color,label=label)
        axes[1].bar_label(bars,labels=[f"{v:.2%}" for v in values],padding=4,fontsize=8)
    axes[1].set(xticks=positions,xticklabels=[label for case,label in cases],ylim=(0,1.4),
                yticks=np.arange(0,1.01,.2),ylabel="Fraction productive",title="B. Les règles de taux diffèrent")
    axes[1].grid(axis="y",alpha=.18)
    axes[1].set_axisbelow(True)
    axes[1].legend(fontsize=8,loc="upper left",bbox_to_anchor=(0,1.01),frameon=False)
    fig.suptitle("Comparaison à la littérature : limites homogènes de GalaxySpread",fontsize=14,y=.99)
    fig.text(.5,.015,"Ces tests ne reproduisent pas les simulations d'étoiles mobiles, les amas ni les visites terrestres. Données : literature-benchmark-2019.json.",
             ha="center",fontsize=8,color="#455468")
    fig.tight_layout(rect=(0,.06,1,.94))
    output=Path(args.output)
    output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(output,dpi=160,metadata={"Description":"Our homogeneous CUDA equilibrium checks; not a reproduction of the published discrete moving-star simulations."})
    plt.close(fig)
    print(output.resolve())


if __name__=="__main__":
    main()
