"""Reviewed model families with explicit replication contracts."""
from dataclasses import replace
import math
from .config import StellarConfig


CARROLL_URL="https://arxiv.org/html/1902.04450v2"


def carroll_local(*,eta=.1,lifetime_myr=.125,target_count=10000,seed=42,check_yr=250):
    radius=10/3.26156378
    fraction=eta/(.08*radius**3)
    encounter=radius/(math.pi*eta*30*1.022712)
    launch=.01*min(lifetime_myr,encounter)
    p0=math.exp(-4*math.pi/3*eta)
    effective=(1-p0)*launch+p0*encounter
    initial=max(.01,1-effective/lifetime_myr)
    return replace(StellarConfig(),target_count=target_count,suitable_fraction=fraction,
                   lifetime_myr=lifetime_myr,launch_interval_yr=launch*1e6,
                   initial_fraction=initial,seed=seed,encounter_check_yr=check_yr).validate()


def static_percolation():
    radius=10/3.26156378
    return replace(StellarConfig(),target_count=1000,suitable_fraction=1,
                   stellar_density_pc3=1.5/radius**3,motion="static",stellar_speed_kms=0,
                   lifetime_myr=0,colonizing_probability=.25,trait_scope="site",
                   initial_mode="count",initial_systems=1,launch_interval_yr=1000).validate()


def selective_k():
    return replace(StellarConfig(),target_count=4000,suitable_fraction=1,
                   type_labels=("G","K","M","other"),type_fractions=(.06,.13,.73,.08),
                   allowed_types=(1,),initial_mode="count",initial_systems=1,initial_group=0,
                   lifetime_myr=0,launch_interval_yr=1000,range_ly=10).validate()


PROFILES={
    "carroll_2019_local":dict(factory=carroll_local,reference=CARROLL_URL,
        status="rule-level local reference; full published panel replication not certified",
        includes=["moving viable systems","bounded ballistic intercepts","shortest intercept targeting",
                  "target reservations","independent periodic departures","finite settlement episodes"],
        assumptions=["lifetime law exponential: distribution not specified in the text used",
                     "30 km/s interpreted as mean individual 3D speed",
                     "250 yr encounter checks require refinement",
                     "no original seeds or numerical source code matched"]),
    "static_percolation":dict(factory=static_percolation,
        reference="https://ntrs.nasa.gov/citations/19940022867",
        status="percolation-family extension on a random geometric stellar graph; no universal lattice threshold claimed",
        includes=["static graph","inhabited noncolonizers","persistent site traits","finite reach"],
        assumptions=["random geometric graph is an explicit topology choice"]),
    "selective_k":dict(factory=selective_k,
        reference="https://arxiv.org/abs/2210.10656",
        status="target-preference mechanism; not a reproduction of the analytical expansion-wave tables",
        includes=["typed stellar population","G founder","K-only destinations"],
        assumptions=["independent type labels with stated approximate fractions",
                     "no claim to reproduce the paper's branching-wave assumptions"]),
}
