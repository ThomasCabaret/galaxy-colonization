"""Earth-related observables, with explicit voxel-scale uncertainty.

The Sun is the observer at (8200, 0, 0) pc. A colony's coordinates inside an
occupied voxel are unknown. Nearest-distance bounds use the closest/farthest
points of occupied voxel boxes, never pretend that a voxel centre is a star.
"""
import math
import numpy as np

PC_TO_LY=3.26156378
SOLAR_POSITION_PC=np.array([8200.0,0.0,0.0])
LOCAL_RADIUS_LY=50.0


def neighbourhood_weights(config):
    """Spherical quadrature: return voxel indices and intersected volumes in pc³.

    Gauss-Legendre in radius/cos(theta), midpoint azimuth integration. Uniform
    fields are integrated exactly in total volume; sub-voxel populations are
    expectations under the engine's homogeneous-within-voxel approximation.
    """
    radius=LOCAL_RADIUS_LY/PC_TO_LY
    r,wr=np.polynomial.legendre.leggauss(12)
    mu,wm=np.polynomial.legendre.leggauss(20)
    r=(r+1)*radius/2
    wr=wr*radius/2*r*r
    phi=(np.arange(80)+.5)*2*math.pi/80
    sin_theta=np.sqrt(1-mu*mu)
    x=r[:,None,None]*sin_theta[None,:,None]*np.cos(phi)[None,None,:]
    y=r[:,None,None]*sin_theta[None,:,None]*np.sin(phi)[None,None,:]
    z=np.broadcast_to(r[:,None,None]*mu[None,:,None],x.shape)
    points=np.stack((x,y,z),axis=-1).reshape(-1,3)+SOLAR_POSITION_PC
    weights=np.broadcast_to(wr[:,None,None]*wm[None,:,None]*2*math.pi/80,x.shape).ravel()
    dims=np.array([config.nx,config.ny,config.nz])
    cells=np.floor((points-np.array(config.center_pc))/config.cell_pc+dims/2).astype(np.int64)
    mask=np.all((cells>=0)&(cells<dims),axis=1)
    cells=cells[mask]
    linear=cells[:,0]+config.nx*(cells[:,1]+config.ny*cells[:,2])
    ids,inverse=np.unique(linear,return_inverse=True)
    volumes=np.bincount(inverse,weights=weights[mask])
    return ids.astype(np.int32),volumes.astype(np.float64)


def distance_bounds_for_voxels(indices, config):
    """CPU geometry reference, also usable for diagnostics of small grids."""
    indices=np.asarray(indices)
    if not len(indices):
        return None,None
    xyz=np.stack((indices%config.nx,(indices//config.nx)%config.ny,
                  indices//(config.nx*config.ny)),axis=-1)
    centres=(xyz+.5-np.array([config.nx,config.ny,config.nz])/2)*config.cell_pc+np.array(config.center_pc)
    delta=np.abs(centres-SOLAR_POSITION_PC)
    near=np.linalg.norm(np.maximum(0,delta-config.cell_pc/2),axis=1).min()
    far=np.linalg.norm(delta+config.cell_pc/2,axis=1).min()
    return float(near*PC_TO_LY),float(far*PC_TO_LY)
