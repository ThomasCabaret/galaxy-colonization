"""Physical, normalized offspring dispersal and solver accuracy controls.

The quadrature is our approximation, not an implementation of a cited solver.
Preserving its second moment prevents a hidden h-dependent diffusivity. It
does not make a sharp, unresolved colonization front accurate.
"""
from itertools import product
import math

import numpy as np

PC_PER_C_MYR = 306601.394
LY_PER_PC = 3.26156378


def angular_shell():
    directions = []
    weights = []
    for direction in product((-1,0,1),repeat=3):
        norm2 = sum(x*x for x in direction)
        if norm2:
            directions.append(direction)
            weights.append({1:1/21,2:4/105,3:9/280}[norm2])
    return np.array(directions,np.int32),np.array(weights,np.float64)


def shell_kernel(cell_pc, radius_pc):
    """Positive 26-direction shell, sum=1, covariance=r² I/3.

    Lebedev's 26 angular weights integrate spherical polynomials to degree 7.
    On each integer ray, interpolate in squared radius between adjacent grid
    nodes. Unlike ordinary linear interpolation, this preserves the physical
    covariance even for r < h. The fourth moment exposes under-resolution.
    """
    if cell_pc <= 0 or radius_pc <= 0:
        raise ValueError("Cellule et rayon strictement positifs requis")
    entries = {}
    for direction in product((-1, 0, 1), repeat=3):
        norm2 = sum(x*x for x in direction)
        if norm2 == 0:
            continue
        weight = {1: 1/21, 2: 4/105, 3: 9/280}[norm2]
        q = radius_pc / (cell_pc*math.sqrt(norm2))
        lower = math.floor(q)
        upper_weight = (q*q-lower*lower)/(2*lower+1)
        for n, fraction in ((lower, 1-upper_weight), (lower+1, upper_weight)):
            offset = tuple(n*x for x in direction)
            entries[offset] = entries.get(offset, 0.0)+weight*fraction
    entries = {k: v for k, v in entries.items() if v > 1e-16}
    offsets = np.array(list(entries), dtype=np.int32)
    weights = np.array(list(entries.values()), dtype=np.float64)
    positions = offsets.astype(float)*cell_pc
    covariance = np.einsum("i,ij,ik->jk", weights, positions, positions)
    fourth = float(np.sum(weights*np.sum(positions**2, axis=1)**2))
    info = dict(radius_pc=radius_pc, cell_pc=cell_pc, nodes=len(weights),
                weight_sum=float(weights.sum()), covariance_pc2=covariance.tolist(),
                fourth_moment_relative_error=fourth/radius_pc**4-1,
                cells_per_radius=radius_pc/cell_pc,
                max_numerical_jump_pc=float(np.linalg.norm(positions, axis=1).max()))
    return offsets, weights, info


def transport_parameters(config):
    radius = config.range_ly/LY_PER_PC
    flight = radius/(config.speed_c*PC_PER_C_MYR)
    # Explicit serialized launch budget: no second local birth mechanism.
    cadence = max(config.launch_interval_yr/1e6, flight)
    delay = flight+config.maturation_yr/1e6
    return radius, cadence, delay


def solver_plan(config, quality_max=None):
    """A priori temporal accuracy bound, independently of mesh size.

    Low-density renewal growth r satisfies r = beta exp(-r tau). Bound beta
    by maximum resource accessibility; mortality and resource rates also
    constrain coefficient variation. Convergence tests remain necessary.
    """
    radius, cadence, delay = transport_parameters(config)
    beta = (config.resource_mean*(1+config.resource_contrast) if quality_max is None else quality_max)/cadence
    lo, hi = 0.0, beta
    for _ in range(80):
        mid = (lo+hi)/2
        if mid > beta*math.exp(-mid*delay):
            hi = mid
        else:
            lo = mid
    variation = hi
    for duration in (config.lifetime_myr, config.depletion_myr, config.recovery_myr):
        if duration > 0:
            variation += 1/duration
    limit = min(delay, config.solver_tolerance/max(variation, 1e-30))
    substeps = max(1, math.ceil(config.dt_myr/limit))
    if substeps > 100000:
        raise ValueError("Paramètres trop raides : plus de 100 000 sous-pas par image temporelle")
    dt = config.dt_myr/substeps
    ratio = delay/dt
    lag = int(math.floor(ratio+1e-10))
    fraction = max(0.0, ratio-lag)
    return dict(radius_pc=radius, cadence_myr=cadence, delay_myr=delay,
                growth_bound_per_myr=hi, substeps=substeps, dt_myr=dt,
                lag=lag, lag_fraction=fraction, history_slots=lag+3)


def departure_rate(density, radius, cadence, dispersion_pc_myr):
    """Mean of connected/isolated *rates*, including the static limit.

    An annealed mean-field closure; it cannot predict static graph percolation.
    Its role is explicit and separate from numerical discretization.
    """
    no_target = np.exp(-4*math.pi/3*np.asarray(density)*radius**3)
    encounter_rate = np.asarray(density)*math.pi*radius**2*dispersion_pc_myr
    return (1-no_target)/cadence + no_target*encounter_rate/(1+cadence*encounter_rate)


def linear_front_speed(beta, death, delay, radius, direction=(1,0,0), angular=True):
    """Homogeneous linear spreading prediction, independent of h and dt.

    A leading edge exp[-p(x-ct)] gives H+death=beta M(p) exp(-tau H),
    c*=inf H(p)/p. This is a prediction for the continuous homogeneous
    renewal equation, not a proof for arbitrary heterogeneous resource fields.
    """
    if min(beta,death) < 0 or min(delay,radius) <= 0:
        raise ValueError("Taux positifs ou nuls, délai et rayon positifs requis")
    if beta <= death:
        return dict(speed_pc_myr=0.0,kappa_per_pc=None)
    directions,weights=angular_shell()
    unit=directions/np.linalg.norm(directions,axis=1)[:,None]
    direction=np.asarray(direction,dtype=float)
    direction=direction/np.linalg.norm(direction)
    projection=unit@direction

    def speed(logq):
        q=math.exp(logq)
        if angular:
            arguments=q*projection+np.log(weights)
            maximum=float(arguments.max())
            log_m=maximum+math.log(float(np.exp(arguments-maximum).sum()))
        else:
            log_m=math.log(math.sinh(q)/q) if q<20 else q-math.log(2*q)+math.log1p(-math.exp(-2*q))
        log_z=math.log(beta*delay)+log_m+death*delay
        lo,hi=1e-300,max(1.0,log_z+1)
        for _ in range(70):
            mid=(lo+hi)/2
            if mid+math.log(mid)>log_z:
                hi=mid
            else:
                lo=mid
        h=(lo+hi)/(2*delay)-death
        return h*radius/q

    grid=np.linspace(math.log(1e-4),math.log(1000),180)
    values=[speed(x) for x in grid]
    best=int(np.argmin(values))
    left,right=grid[max(0,best-1)],grid[min(len(grid)-1,best+1)]
    for _ in range(70):
        a=left+(right-left)/3
        b=right-(right-left)/3
        if speed(a)<speed(b):
            right=b
        else:
            left=a
    optimum=(left+right)/2
    return dict(speed_pc_myr=speed(optimum),kappa_per_pc=math.exp(optimum)/radius,
                causal_bound_pc_myr=radius/delay,
                angular_model="26 directions" if angular else "continuous spherical shell")
