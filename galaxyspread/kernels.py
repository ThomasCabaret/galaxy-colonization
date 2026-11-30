"""CUDA mean-field renewal equation. Units: pc, Myr, expected system counts."""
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


@cuda.jit
def initialize(env, state, nx, ny, nz, cell, seed, suitable, system_mass,
               speed, reach, maturity, launch, dispersion, contrast, spirals,
               origin_pc_x, origin_pc_y, initial, initial_radius, quality_mean, cx,cy,cz,mw):
    idx = cuda.grid(1)
    if idx >= env.shape[0]:
        return
    ix = idx % nx
    iy = (idx // nx) % ny
    iz = idx // (nx * ny)
    x = (ix + 0.5 - nx / 2.0) * cell+cx
    y = (iy + 0.5 - ny / 2.0) * cell+cy
    z = (iz + 0.5 - nz / 2.0) * cell+cz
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
    capacity = systems*suitable
    # Spatially correlated synthetic resource accessibility, not an observed map.
    noise = (0.6*value_noise(x/1500.0,y/1500.0,z/1500.0,seed)
                 +0.3*value_noise(x/650.0,y/650.0,z/650.0,seed+101)
                 +0.1*value_noise(x/320.0,y/320.0,z/320.0,seed+211))
    abundance = quality_mean * (1.0 + contrast*noise)
    density = capacity / cell**3
    no_neighbour = math.exp(-4*math.pi/3*density*reach**3)
    cadence = max(launch, reach/speed)
    encounter_rate = density*math.pi*reach*reach*dispersion
    beta = (1-no_neighbour)/cadence + no_neighbour*encounter_rate/(1+cadence*encounter_rate)
    env[idx, 0] = capacity
    env[idx, 1] = systems
    env[idx, 2] = abundance
    env[idx, 3] = beta
    # Reserved column keeps the environment layout of diagnostic tools simple.
    env[idx, 4] = reach/speed+maturity
    # Same compact physical initial distribution on every mesh: exact cell
    # integral of a box, not "one fully mixed voxel" with an h-dependent size.
    overlap_x = max(0.0, min(x+cell/2,origin_pc_x+initial_radius)-max(x-cell/2,origin_pc_x-initial_radius))
    overlap_y = max(0.0, min(y+cell/2,origin_pc_y+initial_radius)-max(y-cell/2,origin_pc_y-initial_radius))
    overlap_z = max(0.0, min(z+cell/2,initial_radius)-max(z-cell/2,-initial_radius))
    a = initial*overlap_x*overlap_y*overlap_z/(2*initial_radius)**3
    state[idx, 0] = a
    state[idx, 1] = 1.0
    state[idx, 2] = a
    state[idx, 3] = 0.0


@cuda.jit
def summarize(env, state, parts, local, origin, observer, nx, ny, nz, cell,
              earth_indices,earth_volumes,earth_values,density_threshold,cx,cy,cz):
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
        visible = a/cell**3 >= density_threshold
        shared[tid, 5] = k if not visible else 0
        shared[tid, 6] = 1 if visible else 0
        shared[tid, 7] = env[idx, 2]*k
        if visible:
            dx = abs((idx%nx+.5-nx/2)*cell+cx-8200.0)
            dy = abs(((idx//nx)%ny+.5-ny/2)*cell+cy)
            dz = abs((idx//(nx*ny)+.5-nz/2)*cell+cz)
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
    volume[p, 1] = a/max(1e-30, k)
    volume[p, 2] = r/max(1e-30, k)
    volume[p, 3] = b/max(1e-30, k)
