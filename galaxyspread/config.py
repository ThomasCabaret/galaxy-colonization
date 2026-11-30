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
    seed: int = 42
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
    spiral_contrast: float = 0.15
    origin_radius_pc: float = 8200.0
    origin_angle_deg: float = 180.0
    initial_systems: int = 1
    dt_myr: float = 0.01

    def validate(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v):
                raise ValueError(f"Valeur numérique finie requise : {f.name}")
        for key in ("nx", "ny", "nz", "seed", "initial_systems"):
            if not isinstance(getattr(self, key), int):
                raise ValueError(f"Entier requis : {key}")
        if not all(4 <= n <= 1024 for n in (self.nx, self.ny, self.nz)):
            raise ValueError("Chaque dimension doit être comprise entre 4 et 1024.")
        if self.nx * self.ny * self.nz > 32_000_000:
            raise ValueError("Cette version limite la grille à 32 millions de voxels.")
        for key in ("cell_pc", "speed_c", "range_ly", "system_mass_msun", "dt_myr"):
            if getattr(self, key) <= 0:
                raise ValueError(f"{key} doit être strictement positif.")
        if self.speed_c >= 1 or not 0 < self.suitable_fraction <= 1:
            raise ValueError("Vitesse < c et fraction exploitable dans ]0, 1].")
        for key in ("resource_contrast", "spiral_contrast"):
            if not 0 <= getattr(self, key) <= 1:
                raise ValueError(f"{key} doit être dans [0, 1].")
        for key in ("lifetime_myr", "depletion_myr", "recovery_myr", "maturation_yr", "launch_interval_yr", "stellar_dispersion_kms"):
            if getattr(self, key) < 0:
                raise ValueError(f"{key} ne peut pas être négatif.")
        if not 0 <= self.seed < 2**31 or self.initial_systems < 0:
            raise ValueError("Graine invalide ou nombre initial négatif.")
        if abs(self.origin_radius_pc) >= min(self.nx, self.ny) * self.cell_pc / 2:
            raise ValueError("L'origine est hors de la grille.")
        # At least two timesteps to cross one voxel, even before installation delays.
        if self.dt_myr > self.cell_pc / (2 * self.speed_c * 306601.394):
            raise ValueError("Pas de temps trop grand pour la vitesse : réduire dt_myr.")
        return self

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
