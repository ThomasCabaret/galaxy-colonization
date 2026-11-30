"""Positive CUDA integration of delayed offspring production.

For prescribed arrival intensity S, dA/dt=S(1-A/K)-delta A is linear
and integrated exactly. Arrivals average the piecewise linear emission
history over the whole step (including the initial discontinuity).
"""
import math
from numba import cuda, float64, float32


@cuda.jit
def clear_history(history):
    i = cuda.grid(1)
    if i < history.size:
        history[i//history.shape[1],i % history.shape[1]] = 0.0


@cuda.jit(device=True)
def emission_average(history, index, step, lag, fraction):
    k = step-lag
    result = 0.0
    slots = history.shape[0]
    if k >= 1:
        result += .5*fraction*fraction*history[(k-1) % slots,index]
        result += (fraction-.5*fraction*fraction)*history[k % slots,index]
    if k >= 0:
        length = 1-fraction
        result += (length-.5*length*length)*history[k % slots,index]
        result += .5*length*length*history[(k+1) % slots,index]
    return result


@cuda.jit
def write_emissions(env, state, history, slot):
    i = cuda.grid(1)
    if i < env.shape[0]:
        history[slot,i] = env[i,3]*env[i,2]*state[i,1]*state[i,0]


@cuda.jit
def clear_arrivals(arrivals):
    i = cuda.grid(1)
    if i < arrivals.size:
        arrivals[i] = 0.0


@cuda.jit(device=True)
def log_slope(left,center,right,cell):
    # Exact for an exponential profile. One-sided continuation at vacuum;
    # extrema flatten. This is a spatial reconstruction, not another birth rate.
    if left > 0 and right > 0:
        dl = math.log(center/left)/cell
        dr = math.log(right/center)/cell
        if dl*dr <= 0:
            return 0.0
        value = .5*(dl+dr)
        return min(value,2*dl,2*dr) if value > 0 else max(value,2*dl,2*dr)
    if left > 0:
        return math.log(center/left)/cell
    if right > 0:
        return math.log(right/center)/cell
    return 0.0


@cuda.jit(device=True)
def slab_fraction(slope,cell,thickness):
    """Integral of a normalized exponential over the outgoing boundary slab."""
    if thickness <= 0:
        return 0.0
    if abs(slope*cell) < 1e-7:
        return thickness/cell
    if slope > 0:
        return (-math.expm1(-slope*thickness))/(-math.expm1(-slope*cell))
    return math.exp(slope*(cell-thickness))*(-math.expm1(slope*thickness))/(-math.expm1(slope*cell))


@cuda.jit(device=True)
def sample(history,x,y,z,nx,ny,nz,step,lag,fraction,periodic):
    if periodic:
        x,y,z = x % nx,y % ny,z % nz
    if x < 0 or x >= nx or y < 0 or y >= ny or z < 0 or z >= nz:
        return 0.0
    return emission_average(history,x+nx*(y+ny*z),step,lag,fraction)


@cuda.jit
def scatter_arrivals(history,arrivals,directions,weights,nx,ny,nz,
                     step,lag,fraction,cell,radius,periodic):
    i = cuda.grid(1)
    if i >= arrivals.size:
        return
    emission = emission_average(history,i,step,lag,fraction)
    if emission <= 0:
        return
    x,y,z = i % nx,(i//nx) % ny,i//(nx*ny)
    sx = log_slope(sample(history,x-1,y,z,nx,ny,nz,step,lag,fraction,periodic),emission,
                   sample(history,x+1,y,z,nx,ny,nz,step,lag,fraction,periodic),cell)
    sy = log_slope(sample(history,x,y-1,z,nx,ny,nz,step,lag,fraction,periodic),emission,
                   sample(history,x,y+1,z,nx,ny,nz,step,lag,fraction,periodic),cell)
    sz = log_slope(sample(history,x,y,z-1,nx,ny,nz,step,lag,fraction,periodic),emission,
                   sample(history,x,y,z+1,nx,ny,nz,step,lag,fraction,periodic),cell)
    # Aggregate the common subcell regime before atomics (27 destinations).
    compact = radius < cell
    sums = cuda.local.array(27,float32)
    if compact:
        for j in range(27):
            sums[j] = 0.0
    for j in range(weights.size):
        dx,dy,dz = directions[j,0],directions[j,1],directions[j,2]
        distance = radius/math.sqrt(dx*dx+dy*dy+dz*dz)
        lower = int(math.floor(distance/cell))
        remainder = distance-lower*cell
        px = slab_fraction(sx*dx,cell,remainder) if dx else 0.0
        py = slab_fraction(sy*dy,cell,remainder) if dy else 0.0
        pz = slab_fraction(sz*dz,cell,remainder) if dz else 0.0
        for a in range(2 if dx else 1):
            for b in range(2 if dy else 1):
                for c in range(2 if dz else 1):
                    probability = (px if a else 1-px)*(py if b else 1-py)*(pz if c else 1-pz)
                    if probability <= 0:
                        continue
                    ox,oy,oz = dx*(lower+a),dy*(lower+b),dz*(lower+c)
                    contribution = emission*weights[j]*probability
                    if compact:
                        sums[(ox+1)+3*((oy+1)+3*(oz+1))] += contribution
                    else:
                        xx,yy,zz = x+ox,y+oy,z+oz
                        if periodic:
                            xx,yy,zz = xx % nx,yy % ny,zz % nz
                        if xx >= 0 and xx < nx and yy >= 0 and yy < ny and zz >= 0 and zz < nz:
                            cuda.atomic.add(arrivals,xx+nx*(yy+ny*zz),contribution)
    if compact:
        for j in range(27):
            xx,yy,zz = x+(j % 3)-1,y+((j//3) % 3)-1,z+(j//9)-1
            if periodic:
                xx,yy,zz = xx % nx,yy % ny,zz % nz
            if xx >= 0 and xx < nx and yy >= 0 and yy < ny and zz >= 0 and zz < nz:
                cuda.atomic.add(arrivals,xx+nx*(yy+ny*zz),float64(sums[j]))


@cuda.jit
def moment_arrivals(history,arrivals,offsets,weights,nx,ny,nz,step,lag,fraction,periodic):
    i = cuda.grid(1)
    if i >= arrivals.size:
        return
    x,y,z = i % nx,(i//nx) % ny,i//(nx*ny)
    total = 0.0
    for j in range(weights.size):
        total += weights[j]*sample(history,x-offsets[j,0],y-offsets[j,1],z-offsets[j,2],
                                   nx,ny,nz,step,lag,fraction,periodic)
    arrivals[i] = total


@cuda.jit
def evolve(env, old, new, arrivals, dt, death, depletion, recovery):
    i = cuda.grid(1)
    if i >= env.shape[0]:
        return
    capacity = env[i,0]
    if capacity <= 0:
        for column in range(4):
            new[i,column] = old[i,column]
        return
    source = arrivals[i]/capacity
    rate = source+death
    a0 = old[i,0]/capacity
    a1 = a0
    amid = a0
    if rate > 0:
        equilibrium = source/rate
        a1 = a0*math.exp(-rate*dt)+equilibrium*(-math.expm1(-rate*dt))
        amid = a0*math.exp(-rate*dt/2)+equilibrium*(-math.expm1(-rate*dt/2))
    # Resource equation at midpoint occupation: second-order coupling.
    drain = 0.0 if depletion == 0 else amid/depletion
    renew = 0.0 if recovery == 0 else 1/recovery
    resource = old[i,1]
    if drain+renew > 0:
        equilibrium = renew/(drain+renew)
        resource = equilibrium+(resource-equilibrium)*math.exp(-(drain+renew)*dt)
    visited = old[i,2]+(capacity-old[i,2])*(-math.expm1(-source*dt))
    new[i,0] = min(capacity,max(0.0,a1*capacity))
    new[i,1] = min(1.0,max(0.0,resource))
    new[i,2] = min(capacity,max(visited,new[i,0]))
    new[i,3] = 0.0


@cuda.jit
def quality_reduction(env, state, parts):
    shared = cuda.shared.array((256,5),float64)
    tid = cuda.threadIdx.x
    i = cuda.grid(1)
    for j in range(5):
        shared[tid,j] = 0.0
    if i < env.shape[0]:
        shared[tid,0] = env[i,0]
        shared[tid,1] = env[i,0]*env[i,2]
        shared[tid,2] = env[i,2]
        shared[tid,3] = max(0.0,(state[i,0]-env[i,0])/max(env[i,0],1e-30))
        shared[tid,4] = state[i,0]
    cuda.syncthreads()
    stride = 128
    while stride:
        if tid < stride:
            shared[tid,0] += shared[tid+stride,0]
            shared[tid,1] += shared[tid+stride,1]
            shared[tid,2] = max(shared[tid,2],shared[tid+stride,2])
            shared[tid,3] = max(shared[tid,3],shared[tid+stride,3])
            shared[tid,4] += shared[tid+stride,4]
        cuda.syncthreads()
        stride //= 2
    if tid == 0:
        for j in range(5):
            parts[cuda.blockIdx.x,j] = shared[0,j]


@cuda.jit
def scale_quality(env, factor):
    i = cuda.grid(1)
    if i < env.shape[0]:
        env[i,2] *= factor
