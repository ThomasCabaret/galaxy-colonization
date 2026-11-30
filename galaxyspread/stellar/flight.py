"""Ballistic intercepts in the source rest frame, including periodic images."""
import math
import numpy as np
from numba import njit


@njit(cache=True)
def intercept_time(rx,ry,rz,vx,vy,vz,speed):
    c=rx*rx+ry*ry+rz*rz
    if c==0:
        return 0.0
    b=rx*vx+ry*vy+rz*vz
    a=vx*vx+vy*vy+vz*vz-speed*speed
    discriminant=b*b-a*c
    if discriminant<0:
        return math.inf
    denominator=math.sqrt(discriminant)-b
    return c/denominator if denominator>0 else math.inf


@njit(cache=True)
def feasible_intercepts(positions,velocities,candidates,source,time,box,periodic,speed,maximum_time):
    ids=np.empty(len(candidates),np.int64)
    times=np.empty(len(candidates),np.float64)
    count=0
    sx=positions[source,0]+velocities[source,0]*time
    sy=positions[source,1]+velocities[source,1]*time
    sz=positions[source,2]+velocities[source,2]*time
    for candidate in candidates:
        rx=positions[candidate,0]+velocities[candidate,0]*time-sx
        ry=positions[candidate,1]+velocities[candidate,1]*time-sy
        rz=positions[candidate,2]+velocities[candidate,2]*time-sz
        vx=velocities[candidate,0]-velocities[source,0]
        vy=velocities[candidate,1]-velocities[source,1]
        vz=velocities[candidate,2]-velocities[source,2]
        if periodic:
            rx-=box[0]*math.floor(rx/box[0]+.5)
            ry-=box[1]*math.floor(ry/box[1]+.5)
            rz-=box[2]*math.floor(rz/box[2]+.5)
        broad=(speed+math.sqrt(vx*vx+vy*vy+vz*vz))*maximum_time
        # Other images cannot intercept if their current distance exceeds the
        # ship range plus the maximum relative target displacement.
        kx=int(math.ceil(broad/box[0])) if periodic and broad>=box[0]/2 else 0
        ky=int(math.ceil(broad/box[1])) if periodic and broad>=box[1]/2 else 0
        kz=int(math.ceil(broad/box[2])) if periodic and broad>=box[2]/2 else 0
        best=math.inf
        for a in range(-kx,kx+1):
            for b in range(-ky,ky+1):
                for c in range(-kz,kz+1):
                    xx,yy,zz=rx+a*box[0],ry+b*box[1],rz+c*box[2]
                    if xx*xx+yy*yy+zz*zz>broad*broad*(1+1e-12):
                        continue
                    duration=intercept_time(xx,yy,zz,vx,vy,vz,speed)
                    if duration<best:
                        best=duration
        if best<=maximum_time*(1+1e-12):
            ids[count]=candidate
            times[count]=best
            count+=1
    return ids[:count],times[:count]
