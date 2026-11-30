from dataclasses import asdict, dataclass, fields
import json
import math
from pathlib import Path


@dataclass(frozen=True)
class Config:
    nx: int = 512
    ny: int = 512
    nz: int = 64
    cell_pc: float = 100.0
    center_x_pc: float = 0.0
    center_y_pc: float = 0.0
    center_z_pc: float = 0.0
    seed: int = 42
    resource_seed: int = 42
    speed_c: float = 0.01
    range_ly: float = 10.0
    maturation_yr: float = 10000.0
    launch_interval_yr: float = 1000.0
    lifetime_myr: float = 10.0
    suitable_fraction: float = 0.10
    system_mass_msun: float = 0.8
    stellar_dispersion_kms: float = 30.0
    depletion_myr: float = 30.0
    recovery_myr: float = 100.0
    resource_contrast: float = 0.35
    resource_mean: float = 1.0
    spiral_contrast: float = 0.15
    origin_radius_pc: float = 8200.0
    origin_angle_deg: float = 180.0
    initial_systems: int = 1
    initial_radius_pc: float = 100.0
    dt_myr: float = 0.01
    solver_tolerance: float = 0.10
    observer_density_pc3: float = 1e-6
    boundary: str = "open"
    spatial_scheme: str = "exponential_fv"

    def validate(self):
        for f in fields(self):
            if f.name in ("boundary","spatial_scheme"):
                continue
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v):
                raise ValueError(f"Valeur numérique finie requise : {f.name}")
        for key in ("nx", "ny", "nz", "seed", "resource_seed", "initial_systems"):
            if not isinstance(getattr(self, key), int):
                raise ValueError(f"Entier requis : {key}")
        if not all(4 <= n <= 8192 for n in (self.nx, self.ny, self.nz)):
            raise ValueError("Chaque dimension doit être comprise entre 4 et 8192.")
        if self.nx * self.ny * self.nz > 134_217_728:
            raise ValueError("Cette version limite la grille à 134 millions de voxels ; la mémoire GPU est vérifiée avant allocation.")
        for key in ("cell_pc", "speed_c", "range_ly", "system_mass_msun", "dt_myr", "initial_radius_pc", "solver_tolerance", "observer_density_pc3"):
            if getattr(self, key) <= 0:
                raise ValueError(f"{key} doit être strictement positif.")
        if self.speed_c >= 1 or not 0 < self.suitable_fraction <= 1:
            raise ValueError("Vitesse < c et fraction exploitable dans ]0, 1].")
        for key in ("resource_contrast", "spiral_contrast"):
            if not 0 <= getattr(self, key) <= 1:
                raise ValueError(f"{key} doit être dans [0, 1].")
        for key in ("lifetime_myr", "depletion_myr", "recovery_myr", "maturation_yr", "launch_interval_yr", "stellar_dispersion_kms", "resource_mean"):
            if getattr(self, key) < 0:
                raise ValueError(f"{key} ne peut pas être négatif.")
        if not 0 <= self.seed < 2**31 or not 0 <= self.resource_seed < 2**31 or self.initial_systems < 0:
            raise ValueError("Graine invalide ou nombre initial négatif.")
        angle=math.radians(self.origin_angle_deg)
        origin=(self.origin_radius_pc*math.cos(angle),self.origin_radius_pc*math.sin(angle),0.0)
        if not self.contains(origin):
            raise ValueError("L'origine est hors de la grille.")
        if self.boundary not in ("open", "periodic"):
            raise ValueError("Frontière attendue : open ou periodic (tests de convergence).")
        if self.spatial_scheme not in ("exponential_fv","moment"):
            raise ValueError("Schéma spatial attendu : exponential_fv ou moment (comparaison numérique).")
        if not 0 < self.solver_tolerance <= 0.25:
            raise ValueError("solver_tolerance doit être dans ]0, 0.25].")
        return self

    @property
    def center_pc(self):
        return self.center_x_pc,self.center_y_pc,self.center_z_pc

    def contains(self,point):
        return all(-n*self.cell_pc/2 <= p-center < n*self.cell_pc/2
                   for p,center,n in zip(point,self.center_pc,(self.nx,self.ny,self.nz)))

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, values):
        unknown = set(values) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Paramètres inconnus : {', '.join(sorted(unknown))}")
        return cls(**values).validate()

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")


PRESETS = {
    "Expansion durable": dict(lifetime_myr=1000.0, depletion_myr=0.0, recovery_myr=0.0, resource_contrast=0.0),
    "Occupation intermittente": dict(lifetime_myr=0.08, depletion_myr=5.0, recovery_myr=10.0, resource_contrast=0.35),
    "Archipel de ressources": dict(lifetime_myr=10.0, depletion_myr=2.0, recovery_myr=100.0, resource_contrast=0.70),
    "Extinction précoce": dict(lifetime_myr=0.005, depletion_myr=30.0, recovery_myr=100.0, resource_contrast=0.35),
}


def local_lab_config():
    """Resolved physical test window around the Sun; also works in a wheel."""
    return Config(nx=128,ny=128,nz=128,cell_pc=.5,center_x_pc=8200,
                  origin_radius_pc=8200,origin_angle_deg=0,initial_radius_pc=5,
                  resource_contrast=0,dt_myr=.005,solver_tolerance=.05).validate()
