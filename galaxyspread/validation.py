"""Small, independent scientific verification problems (no Qt dependency)."""
from dataclasses import replace
import math

import numpy as np
from numba import cuda

from .config import Config
from .engine import Engine
from . import renewal


def homogeneous_engine(*, n=8, cell=100.0, radius=400.0, dt=.01,
                       beta=5.0, lifetime=1.0, depletion=0.0, recovery=0.0,
                       initial_fraction=.01, initial_systems=None, tolerance=.1):
    """Periodic uniform density; optionally use the compact physical seed.

    The artificial long jumps are a numerical test, not Galactic parameters.
    beta must obey the serialized flight budget of the configured problem.
    """
    c = replace(Config(),nx=n,ny=n,nz=n,cell_pc=cell,origin_radius_pc=0,
                initial_systems=0 if initial_systems is None else initial_systems,
                initial_radius_pc=200.0,range_ly=radius*3.26156378,
                launch_interval_yr=1e6/beta,maturation_yr=10000,
                resource_contrast=0,spiral_contrast=0,dt_myr=dt,
                lifetime_myr=lifetime,depletion_myr=depletion,recovery_myr=recovery,
                boundary="periodic",solver_tolerance=tolerance)
    e = Engine(c)
    if beta > 1/e.plan["cadence_myr"]*(1+1e-8):
        raise ValueError("Le taux test dépasse le budget physique de vol")
    env = np.zeros((e.count,5),np.float32)
    env[:,0] = .001*cell**3
    env[:,1] = .01*cell**3
    env[:,2] = 1.0
    env[:,3] = beta
    env[:,4] = e.plan["delay_myr"]
    e.env.copy_to_device(env)
    state = e.state.copy_to_host()
    if initial_systems is None:
        state[:,0] = initial_fraction*env[:,0]
    state[:,1] = 1
    state[:,2] = state[:,0]
    state[:,3] = 0
    e.state.copy_to_device(state)
    renewal.clear_history[(e.history_gpu.size+255)//256,256](e.history_gpu)
    renewal.write_emissions[e.blocks,256](e.env,e.state,e.history_gpu,0)
    cuda.synchronize()
    return e


def homogeneous_reference(beta, delay, lifetime, depletion, recovery,
                          horizon, initial_fraction=.01, subdivisions=2000):
    """Independent CPU method-of-steps + classical RK4, tiny reference dt.

    It directly integrates the continuous equations, with no GPU exponential
    updates and no spatial kernel. The first arrival discontinuity is aligned.
    """
    # Make delay an integer number of fine reference steps.
    dt = delay/subdivisions
    steps = math.ceil(horizon/dt)
    dt = horizon/steps
    death = 0 if lifetime == 0 else 1/lifetime
    emissions = [beta*initial_fraction]
    y = np.array([initial_fraction,1.0,initial_fraction],dtype=float)

    def source(time):
        query = (time-delay)/dt
        if query < -1e-8:
            return 0.0
        query = max(0.0,query)
        left = min(int(query),len(emissions)-1)
        fraction = query-left
        right = min(left+1,len(emissions)-1)
        return emissions[left]*(1-fraction)+emissions[right]*fraction

    def rhs(time,state,arrival_enabled=True):
        x,r,b = state
        s = source(time) if arrival_enabled else 0.0
        return np.array([s*(1-x)-death*x,
                         (0 if recovery == 0 else (1-r)/recovery)-(0 if depletion == 0 else x*r/depletion),
                         s*(1-b)])

    # Integration intervals include tau explicitly to avoid endpoint quadrature
    # of the discontinuous initial emission history.
    for step in range(steps):
        t = step*dt
        length = dt
        if t < delay < t+dt:
            pieces = ((t,delay-t,False),(delay,t+dt-delay,True))
        else:
            pieces = ((t,length,t >= delay-1e-14),)
        for start,length,enabled in pieces:
            k1=rhs(start,y,enabled)
            k2=rhs(start+length/2,y+length*k1/2,enabled)
            k3=rhs(start+length/2,y+length*k2/2,enabled)
            k4=rhs(start+length,y+length*k3,enabled)
            y += length*(k1+2*k2+2*k3+k4)/6
        emissions.append(beta*y[0]*y[1])
    return y


def planar_engine(cell, *, scheme="exponential_fv",dt=.01,tolerance=.1):
    """A 1D planar front in a 3D periodic box, with true short jumps."""
    n=round(1600/cell)
    c=replace(Config(),nx=n,ny=4,nz=4,cell_pc=cell,origin_radius_pc=0,
              initial_systems=0,resource_contrast=0,spiral_contrast=0,
              lifetime_myr=10,depletion_myr=0,recovery_myr=0,
              boundary="periodic",spatial_scheme=scheme,dt_myr=dt,solver_tolerance=tolerance)
    e=Engine(c)
    env=np.zeros((e.count,5),np.float32)
    env[:,0]=.001*cell**3
    env[:,1]=.01*cell**3
    env[:,2]=1
    env[:,3]=1/e.plan["cadence_myr"]
    e.env.copy_to_device(env)
    state=np.zeros((4,4,n,4),np.float32)
    coordinates=(np.arange(n)+.5-n/2)*cell
    state[:,:,:,1]=1
    overlap=np.maximum(0,np.minimum(coordinates+cell/2,0)-np.maximum(coordinates-cell/2,-400))/cell
    state[:,:,:,0]=env[0,0]*.2*overlap
    state[:,:,:,2]=state[:,:,:,0]
    e.state.copy_to_device(state.reshape(-1,4))
    renewal.clear_history[(e.history_gpu.size+255)//256,256](e.history_gpu)
    renewal.write_emissions[e.blocks,256](e.env,e.state,e.history_gpu,0)
    return e


def front_position(engine,threshold=.1):
    c=engine.config
    x=(np.arange(c.nx)+.5-c.nx/2)*c.cell_pc
    values=engine.state.copy_to_host()[:,0].reshape(c.nz,c.ny,c.nx).mean(axis=(0,1))
    capacity=.001*c.cell_pc**3
    values=values/capacity
    selected=np.where((x>=0)&(values>=threshold))[0]
    if not selected.size:
        return None
    last=selected[-1]
    if last+1==len(x):
        return None  # The periodic domain has filled: speed is unmeasurable.
    a,b=values[last],values[last+1]
    return float(x[last]+c.cell_pc*(a-threshold)/max(a-b,1e-30))
