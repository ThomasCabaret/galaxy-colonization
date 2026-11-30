"""Explicit contracts for limited literature comparisons, not galaxy replicas.

The experiment injects a spatially uniform environment and, when requested,
an effective rate. It always uses Engine.step and the production CUDA kernels.
It does not convert a homogeneous mean field into a finite stellar graph.
"""
from dataclasses import replace
import math

import numpy as np
from numba import cuda

from .config import Config
from .dispersal import departure_rate, solver_plan, transport_parameters
from .engine import Engine
from . import renewal


PAPER_URL = "https://arxiv.org/html/1902.04450v2"


def carroll_2019_parameters(fraction, lifetime_yr, *, eta=None):
    """Sections V-VI and appendix X.2, in pc and Myr.

    Selected points follow the stated setup, not a digitization of figure 9.
    The mean stellar speed is inserted as the same characteristic speed in
    both closures. Matching its velocity distribution is outside this test.
    """
    rho = .08
    radius = 10/3.26156378
    speed = .01*306601.394
    stellar_speed = 30*1.022712
    if eta is not None:
        fraction = eta/(rho*radius**3)
    if not 0 < fraction <= 1 or lifetime_yr <= 0:
        raise ValueError("Fraction dans ]0,1] et durée de vie positive requises")
    lifetime = lifetime_yr/1e6
    density = fraction*rho
    eta = density*radius**3
    p0 = math.exp(-4*math.pi/3*eta)
    encounter = 1/(math.pi*density*radius**2*stellar_speed)
    launch = .01*min(lifetime,encounter)
    launch_effective = (1-p0)*launch+p0*encounter
    flight = radius/speed
    cadence = max(launch,flight)
    native_beta = float(departure_rate(density,radius,cadence,stellar_speed))
    return dict(fraction=fraction,lifetime_myr=lifetime,density_pc3=density,
                total_density_pc3=rho,range_ly=10.0,speed_c=.01,
                stellar_characteristic_kms=30.0,eta=eta,no_target_probability=p0,
                encounter_myr=encounter,launch_myr=launch,flight_myr=flight,
                paper_effective_launch_myr=launch_effective,
                paper_beta_per_myr=1/launch_effective,native_beta_per_myr=native_beta,
                paper_basic_equilibrium=max(0.0,1-launch_effective/lifetime),
                paper_targeted_equilibrium=max(0.0,(lifetime-launch_effective)/(lifetime+flight)),
                native_equilibrium=max(0.0,1.0-1/(native_beta*lifetime)))


def uniform_engine(parameters, beta, *, tolerance=.1, refinement=1, cell=.5, scheme="moment"):
    """Infinite homogeneous mean field represented by a periodic unit cell.

    Capacity is an expected density integral, not a finite collection of stars.
    The spatial kernel is irrelevant for this symmetry reduction. Its radius
    is nevertheless resolved; this experiment cannot validate spatial fronts.

    beta can be explicitly imposed for an equation-level comparison. The
    bound and the emission ring are rebuilt for that beta, including cases
    exceeding the default serialized-launch budget. This is an experimental
    adapter, NOT a configuration-only reproduction of the native model.
    """
    if not isinstance(refinement,int) or refinement < 1:
        raise ValueError("Facteur entier de raffinement positif requis")
    c=replace(Config(),nx=4,ny=4,nz=4,cell_pc=cell,
              center_x_pc=8200.0,origin_radius_pc=8200.0,origin_angle_deg=0.0,
              initial_systems=0,range_ly=parameters["range_ly"],speed_c=parameters["speed_c"],
              maturation_yr=0.0,launch_interval_yr=parameters["launch_myr"]*1e6,
              lifetime_myr=parameters["lifetime_myr"],suitable_fraction=parameters["fraction"],
              depletion_myr=0.0,recovery_myr=0.0,resource_mean=1.0,resource_contrast=0.0,
              spiral_contrast=0.0,stellar_dispersion_kms=parameters["stellar_characteristic_kms"],
              dt_myr=parameters["flight_myr"]*5,solver_tolerance=tolerance,
              boundary="periodic",spatial_scheme=scheme)
    e=Engine(c)
    _,cadence,_=transport_parameters(c)
    e.plan=solver_plan(c,quality_max=beta*cadence)
    # Halve the *actual* internal timestep, even when the physical delay is
    # more restrictive than the tolerance. Changing tolerance alone need not
    # change the integration mesh for slowly reacting systems.
    e.plan["substeps"] *= refinement
    e.plan["dt_myr"] = c.dt_myr/e.plan["substeps"]
    ratio=e.plan["delay_myr"]/e.plan["dt_myr"]
    e.plan["lag"]=int(math.floor(ratio+1e-10))
    e.plan["lag_fraction"]=max(0.0,ratio-e.plan["lag"])
    e.plan["history_slots"]=e.plan["lag"]+3
    env=np.zeros((e.count,5),np.float32)
    env[:,0]=parameters["density_pc3"]*cell**3
    env[:,1]=parameters["total_density_pc3"]*cell**3
    env[:,2]=1
    env[:,3]=beta
    env[:,4]=e.plan["delay_myr"]
    e.env.copy_to_device(env)
    state=np.zeros((e.count,4),np.float32)
    state[:,0]=env[:,0]*.01
    state[:,1]=1
    state[:,2]=state[:,0]
    e.state.copy_to_device(state)
    e.history_gpu=cuda.device_array((e.plan["history_slots"],e.count),np.float32)
    renewal.clear_history[(e.history_gpu.size+255)//256,256](e.history_gpu)
    renewal.write_emissions[e.blocks,256](e.env,e.state,e.history_gpu,0)
    return e


def run_uniform(parameters,beta,*,tolerance=.1,refinement=1,cell=.5,scheme="moment"):
    e=uniform_engine(parameters,beta,tolerance=tolerance,refinement=refinement,cell=cell,scheme=scheme)
    death=1/parameters["lifetime_myr"]
    gap=abs(beta-death)
    if gap < .001*max(beta,death):
        raise ValueError("Point trop près du seuil pour ce protocole d'équilibre fini")
    horizon=max(40*e.plan["delay_myr"],40*(1+beta*e.plan["delay_myr"])/gap)
    steps=max(10,math.ceil(horizon/e.config.dt_myr))
    first=steps*4//5
    capacity=parameters["density_pc3"]*cell**3
    e.step(first)
    before=e.state.copy_to_host()[:,0].astype(float)/capacity
    e.step(steps-first)
    after=e.state.copy_to_host()[:,0].astype(float)/capacity
    return dict(beta_per_myr=beta,equilibrium_prediction=max(0.0,1-death/beta),
                measured_fraction=float(after.mean()),
                absolute_equilibrium_error=float(abs(after.mean()-max(0.0,1-death/beta))),
                final_window_drift=float(abs(after.mean()-before.mean())),
                homogeneous_spread=float(np.ptp(after)),
                horizon_myr=e.time_myr,steps=steps,internal_steps=e.internal_step_index,
                internal_dt_myr=e.plan["dt_myr"],tolerance=tolerance,substep_refinement=refinement,cell_pc=cell,
                scheme=scheme,device=e.device,config=e.config.to_dict(),
                experimental_overrides=dict(uniform_density_pc3=parameters["density_pc3"],
                                            imposed_beta_per_myr=beta,initial_fraction=.01,
                                            negative_time_emissions=0.0))
