"""CUDA kernels. Units: pc, Myr, solar masses, integer system counts.

The mesoscopic relay delay is a closure, not a resolved star-to-star trajectory.
All updates read the previous buffer; no within-step cascade is possible.
"""
import math
import numpy as np
from numba import cuda, float64


@cuda.jit(device=True)
def uniform(key):
    x = key & 0xFFFFFFFF
    x = ((x ^ (x >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
    x = ((x ^ (x >> 15)) * 0x846CA68B) & 0xFFFFFFFF
    x = x ^ (x >> 16)
    return (x + 0.5) / 4294967296.0


@cuda.jit(device=True)
def value_noise(x, y, z, seed):
    ix = int(math.floor(x))
    iy = int(math.floor(y))
    iz = int(math.floor(z))
    fx, fy, fz = x-ix, y-iy, z-iz
    fx = fx*fx*(3-2*fx)
    fy = fy*fy*(3-2*fy)
    fz = fz*fz*(3-2*fz)
    result = 0.0
    for a in range(2):
        for b in range(2):
            for c in range(2):
                weight = (fx if a else 1-fx)*(fy if b else 1-fy)*(fz if c else 1-fz)
                result += weight*(2*uniform((ix+a)*73856093+(iy+b)*19349663+(iz+c)*83492791+seed*977)-1)
    return result


@cuda.jit(device=True)
def binomial(n, p, key):
    n = int(max(0.0, math.floor(n)))
    p = min(1.0, max(0.0, p))
    if p <= 0.0 or n == 0:
        return 0
    if p >= 1.0:
        return n
    # Exact for sparse populations, including the single founding system.
    if n < 32:
        result = 0
        for j in range(n):
            if uniform(key + j * 977) < p:
                result += 1
        return result
    invert = p > 0.5
    q = 1.0 - p if invert else p
    mean = n * q
    if mean < 12.0:
        # Inverse binomial CDF, stable in this small-mean branch.
        prob = math.exp(n * math.log(1.0 - q))
        total = prob
        u = uniform(key)
        result = 0
        while total < u and result < n and result < 160:
            result += 1
            prob *= (n - result + 1) / result * q / (1.0 - q)
            total += prob
    else:
        # Bounded normal approximation for dense populations.
        g = math.sqrt(-2.0 * math.log(uniform(key))) * math.cos(6.283185307 * uniform(key + 4099))
        result = int(math.floor(mean + math.sqrt(n * q * (1.0 - q)) * g + 0.5))
        result = min(n, max(0, result))
    return n - result if invert else result


@cuda.jit
def initialize(env, state, nx, ny, nz, cell, seed, suitable, system_mass,
               speed, reach, maturity, launch, dispersion, contrast, spirals,
               origin_x, origin_y, initial, mw):
    idx = cuda.grid(1)
    if idx >= env.shape[0]:
        return
    ix = idx % nx
    iy = (idx // nx) % ny
    iz = idx // (nx * ny)
    x = (ix + 0.5 - nx / 2.0) * cell
    y = (iy + 0.5 - ny / 2.0) * cell
    z = (iz + 0.5 - nz / 2.0) * cell
    radius = math.sqrt(x*x + y*y)
    thin = mw[0] / (2*mw[2]) * math.exp(-radius/mw[1] - abs(z)/mw[2])
    thick = mw[3] / (2*mw[5]) * math.exp(-radius/mw[4] - abs(z)/mw[5])
    # Exact vertical averaging for the exponential disks (even grid dimensions).
    if abs(z) >= cell/2:
        thin *= 2*mw[2]/cell*math.sinh(cell/(2*mw[2]))
        thick *= 2*mw[5]/cell*math.sinh(cell/(2*mw[5]))
    else:
        thin = mw[0]/(2*mw[2])*math.exp(-radius/mw[1]) * mw[2]/cell * (2-math.exp(-(cell/2+z)/mw[2])-math.exp(-(cell/2-z)/mw[2]))
        thick = mw[3]/(2*mw[5])*math.exp(-radius/mw[4]) * mw[5]/cell * (2-math.exp(-(cell/2+z)/mw[5])-math.exp(-(cell/2-z)/mw[5]))
    rp = math.sqrt(x*x + y*y + (z/mw[10])**2)
    bulge = mw[6] / (1+rp/mw[7])**mw[9] * math.exp(-(rp/mw[8])**2)
    if radius < 8000 and abs(z) < 4000:
        bulge = 0.0
        for sx in range(2):
            for sy in range(2):
                for sz in range(2):
                    xx = x+(sx*2-1)*cell*0.2886751346
                    yy = y+(sy*2-1)*cell*0.2886751346
                    zz = z+(sz*2-1)*cell*0.2886751346
                    rr = math.sqrt(xx*xx+yy*yy+(zz/mw[10])**2)
                    bulge += mw[6]/(1+rr/mw[7])**mw[9]*math.exp(-(rr/mw[8])**2)/8
    angle = math.atan2(y, x)
    arm = 1.0 + spirals * math.cos(4*angle - 4.0/math.tan(0.21)*math.log(max(radius, 1000.0)/8200.0))
    mass = ((thin+thick)*arm + bulge) * cell**3
    systems = mass / system_mass
    expected = systems*suitable
    capacity = math.floor(expected)
    if uniform(idx*59359+seed*977) < expected-capacity:
        capacity += 1
    # Spatially correlated synthetic resource accessibility, not an observed map.
    noise = 2.0*(0.6*value_noise(x/1500.0,y/1500.0,z/1500.0,seed)
                 +0.3*value_noise(x/650.0,y/650.0,z/650.0,seed+101)
                 +0.1*value_noise(x/320.0,y/320.0,z/320.0,seed+211))
    abundance = max(0.0, min(1.0, 1.0 - contrast + contrast*noise))
    density = max(1e-15, systems*suitable / cell**3)
    spacing = min(reach, (3/(4*math.pi*density))**(1/3))
    no_neighbour = math.exp(-4*math.pi/3*density*reach**3)
    if dispersion > 0:
        wait = 1/(density*math.pi*reach*reach*dispersion)
    else:
        wait = 1e15
    cycle = spacing/speed + maturity + launch + no_neighbour*wait
    # Strict upper bound on front velocity and conservative relay crossing delay.
    crossing = max(cell/speed, cell/max(1e-12, spacing/cycle))
    env[idx, 0] = capacity
    env[idx, 1] = systems
    env[idx, 2] = abundance
    env[idx, 3] = crossing
    env[idx, 4] = cycle
    a = 0.0
    if ix == origin_x and iy == origin_y and iz == nz//2:
        a = min(float(initial), capacity)
    state[idx, 0] = a
    state[idx, 1] = 1.0
    state[idx, 2] = a
    state[idx, 3] = crossing if a > 0 else -1.0


@cuda.jit
def evolve(env, old, new, nx, ny, nz, dt, time, step, seed,
           lifetime, depletion, recovery):
    idx = cuda.grid(1)
    if idx >= env.shape[0]:
        return
    k = env[idx, 0]
    a = old[idx, 0]
    resource = old[idx, 1]
    ever = old[idx, 2]
    ready = old[idx, 3]
    if k < 1.0:
        new[idx, 0] = 0
        new[idx, 1] = resource
        new[idx, 2] = ever
        new[idx, 3] = -1
        return
    key = idx*747796405 + step*2891336453 + seed*277803737
    resource_factor = env[idx, 2] * max(0.0, (resource-0.05)/0.95)
    life_hazard = 0.0 if lifetime == 0 else 1/lifetime
    # An exhausted patch loses productive settlements on a 50 kyr timescale.
    life_hazard += max(0.0, (0.05-resource)/0.05) / 0.05
    deaths = binomial(a, 1-math.exp(-life_hazard*dt), key)
    exposure = 1.0
    if life_hazard*dt > 1e-7:
        exposure = (1-math.exp(-life_hazard*dt))/(life_hazard*dt)
    cycle = max(env[idx, 4], 1e-6)
    # Integrate a parent's survival during the step: a short-lived system
    # cannot launch as though it had lived through the entire timestep.
    local_hazard = math.log(2.0)/cycle * a/k * resource_factor * exposure
    incoming = 0.0
    ix = idx % nx
    iy = (idx//nx) % ny
    iz = idx//(nx*ny)
    for direction in range(6):
        n = -1
        if direction == 0 and ix > 0:
            n = idx-1
        elif direction == 1 and ix < nx-1:
            n = idx+1
        elif direction == 2 and iy > 0:
            n = idx-nx
        elif direction == 3 and iy < ny-1:
            n = idx+nx
        elif direction == 4 and iz > 0:
            n = idx-nx*ny
        elif direction == 5 and iz < nz-1:
            n = idx+nx*ny
        if n >= 0 and old[n, 0] > 0 and old[n, 3] >= 0 and time >= old[n, 3]:
            fuel = env[n, 2] * max(0.0, (old[n, 1]-0.05)/0.95)
            neighbour_hazard = (0.0 if lifetime == 0 else 1/lifetime) + max(0.0,(0.05-old[n,1])/0.05)/0.05
            neighbour_exposure = 1.0
            if neighbour_hazard*dt > 1e-7:
                neighbour_exposure = (1-math.exp(-neighbour_hazard*dt))/(neighbour_hazard*dt)
            incoming += old[n, 0]*fuel*neighbour_exposure / (6*max(env[n, 3], dt))
    hazard = local_hazard + incoming/k*resource_factor
    births = binomial(k-a, 1-math.exp(-hazard*dt), key+1337)
    occupied = max(0.0, min(k, a-deaths+births))
    new_ever = min(k, ever + births*max(0.0, k-ever)/max(1.0, k-a))
    # Resource depletion and effective recovery integrated in closed form.
    drain = 0.0 if depletion == 0 else (a*exposure/k)/depletion
    renew = 0.0 if recovery == 0 else 1/recovery
    rate = drain+renew
    if rate > 0:
        equilibrium = renew/rate
        resource = equilibrium+(resource-equilibrium)*math.exp(-rate*dt)
    if occupied <= 0:
        ready = -1.0
    elif a <= 0:
        ready = time+dt+env[idx, 3]
    new[idx, 0] = occupied
    new[idx, 1] = max(0.0, min(1.0, resource))
    new[idx, 2] = new_ever
    new[idx, 3] = ready


@cuda.jit
def summarize(env, state, parts, local, origin, observer, nx, ny, nz, cell,
              earth_indices,earth_volumes,earth_values):
    shared = cuda.shared.array((256, 10), float64)
    tid = cuda.threadIdx.x
    idx = cuda.grid(1)
    for c in range(8):
        shared[tid, c] = 0.0
    shared[tid,8] = math.inf
    shared[tid,9] = math.inf
    if idx < earth_indices.size:
        source=earth_indices[idx]
        fraction=earth_volumes[idx]/cell**3
        earth_values[idx,0]=state[source,0]*fraction
        earth_values[idx,1]=env[source,0]*fraction
    if idx < env.shape[0]:
        k = env[idx, 0]
        a = state[idx, 0]
        shared[tid, 0] = env[idx, 1]
        shared[tid, 1] = k
        shared[tid, 2] = a
        shared[tid, 3] = state[idx, 2]
        shared[tid, 4] = state[idx, 1]*k
        shared[tid, 5] = k if a == 0 else 0
        shared[tid, 6] = 1 if a > 0 else 0
        shared[tid, 7] = env[idx, 2]*k
        if a > 0:
            dx = abs((idx%nx+.5-nx/2)*cell-8200.0)
            dy = abs(((idx//nx)%ny+.5-ny/2)*cell)
            dz = abs((idx//(nx*ny)+.5-nz/2)*cell)
            shared[tid,8] = max(0.0,dx-cell/2)**2+max(0.0,dy-cell/2)**2+max(0.0,dz-cell/2)**2
            shared[tid,9] = (dx+cell/2)**2+(dy+cell/2)**2+(dz+cell/2)**2
        if idx == origin:
            local[0] = a
            local[1] = k
            local[2] = state[idx, 1]
            local[3] = state[idx, 2]
        if idx == observer:
            local[4] = a
            local[5] = k
            local[6] = state[idx, 1]
            local[7] = state[idx, 2]
    cuda.syncthreads()
    stride = 128
    while stride > 0:
        if tid < stride:
            for c in range(8):
                shared[tid, c] += shared[tid+stride, c]
            shared[tid,8] = min(shared[tid,8],shared[tid+stride,8])
            shared[tid,9] = min(shared[tid,9],shared[tid+stride,9])
        cuda.syncthreads()
        stride //= 2
    if tid == 0:
        for c in range(10):
            parts[cuda.blockIdx.x, c] = shared[0, c]


@cuda.jit
def pack_volume(env, state, volume, nx, ny, nz, vx, vy, vz):
    p = cuda.grid(1)
    if p >= vx*vy*vz:
        return
    ox = p % vx
    oy = (p//vx) % vy
    oz = p//(vx*vy)
    total = 0.0
    k = 0.0
    a = 0.0
    r = 0.0
    b = 0.0
    for z in range(oz*nz//vz, (oz+1)*nz//vz):
        for y in range(oy*ny//vy, (oy+1)*ny//vy):
            for x in range(ox*nx//vx, (ox+1)*nx//vx):
                i = x+nx*(y+ny*z)
                total += env[i, 1]
                k += env[i, 0]
                a += state[i, 0]
                r += state[i, 1]*env[i, 0]
                b += state[i, 2]
    cells = (nx//vx)*(ny//vy)*(nz//vz)
    # R: mean system density; G: occupied fraction; B: resource fraction;
    # A: estimated ever-visited fraction. Renderer never changes the simulation.
    volume[p, 0] = total/max(1, cells)
    volume[p, 1] = a/max(1.0, k)
    volume[p, 2] = r/max(1.0, k)
    volume[p, 3] = b/max(1.0, k)
