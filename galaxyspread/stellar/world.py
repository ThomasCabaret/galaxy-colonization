from dataclasses import dataclass
import math
import numpy as np


@dataclass
class StellarWorld:
    positions: np.ndarray
    velocities: np.ndarray
    box: np.ndarray
    groups: np.ndarray
    efficiency: np.ndarray

    @classmethod
    def generate(cls,c):
        rng=np.random.default_rng(np.random.SeedSequence([c.seed,1001]))
        box=np.asarray(c.box_size,dtype=float)
        positions=(rng.random((c.target_count,3))-.5)*box
        sigma=c.stellar_speed_kms*1.022712
        if c.speed_convention=="mean_3d":
            sigma *= math.sqrt(math.pi/8)
        velocities=rng.normal(0,sigma,(c.target_count,3)) if c.motion=="ballistic" else np.zeros_like(positions)
        groups=rng.choice(len(c.type_labels),c.target_count,p=c.type_fractions).astype(np.int16)
        return cls(positions,velocities,box,groups,np.ones(c.target_count))

    def validate(self,c):
        n=c.target_count
        self.positions=np.asarray(self.positions,dtype=np.float64).copy()
        self.velocities=np.asarray(self.velocities,dtype=np.float64).copy()
        self.box=np.asarray(self.box,dtype=np.float64).copy()
        self.groups=np.asarray(self.groups,dtype=np.int16).copy()
        self.efficiency=np.asarray(self.efficiency,dtype=np.float64).copy()
        if self.positions.shape!=(n,3) or self.velocities.shape!=(n,3) or self.box.shape!=(3,) or self.groups.shape!=(n,) or self.efficiency.shape!=(n,):
            raise ValueError("Dimensions du monde stellaire incompatibles")
        if not all(np.isfinite(a).all() for a in (self.positions,self.velocities,self.box,self.efficiency)) or (self.box<=0).any():
            raise ValueError("Monde stellaire non fini")
        if (self.groups<0).any() or (self.groups>=len(c.type_labels)).any() or (self.efficiency<0).any() or (self.efficiency>1).any():
            raise ValueError("Attributs stellaires invalides")
        if c.motion=="static" and np.any(self.velocities!=0):
            raise ValueError("Un monde statique doit avoir des vitesses nulles")
        if c.boundary=="periodic" and np.any((self.positions < -self.box/2)|(self.positions >= self.box/2)):
            raise ValueError("Positions périodiques initiales hors de la boîte")
        return self

    def at(self,time,indices=None,periodic=True):
        p=self.positions if indices is None else self.positions[indices]
        v=self.velocities if indices is None else self.velocities[indices]
        result=p+v*time
        return (result+self.box/2)%self.box-self.box/2 if periodic else result
