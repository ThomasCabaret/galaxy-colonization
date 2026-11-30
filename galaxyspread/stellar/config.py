from dataclasses import asdict,dataclass,fields
import json
import math
from pathlib import Path

from ..config import Config
from . import STELLAR_MODEL_VERSION


@dataclass(frozen=True)
class StellarConfig:
    backend: str = "stellar"
    target_count: int = 10000
    stellar_density_pc3: float = .08
    suitable_fraction: float = .03
    box_pc: tuple | None = None
    boundary: str = "periodic"
    motion: str = "ballistic"
    stellar_speed_kms: float = 30.0
    speed_convention: str = "mean_3d"
    seed: int = 42
    speed_c: float = .01
    range_ly: float = 10.0
    maturation_yr: float = 0.0
    launch_interval_yr: float = 1250.0
    launch_clock: str = "periodic"
    first_launch_wait: bool = True
    targeting: str = "nearest_intercept"
    reserve_targets: bool = True
    mission_success: float = 1.0
    lifetime_myr: float = .125
    lifetime_law: str = "exponential"
    colonizing_probability: float = 1.0
    trait_scope: str = "site"
    initial_mode: str = "fraction"
    initial_fraction: float = .01
    initial_systems: int = 1
    initial_group: int = -1
    type_labels: tuple = ("all",)
    type_fractions: tuple = (1.0,)
    allowed_types: tuple = ()
    initial_resource: float = 1.0
    launch_cost: float = 0.0
    depletion_myr: float = 0.0
    recovery_myr: float = 0.0
    encounter_check_yr: float = 250.0
    dt_myr: float = .01
    evidence_horizon_myr: float = 1.0
    center_x_pc: float = 8200.0
    center_y_pc: float = 0.0
    center_z_pc: float = 0.0
    render_cells: int = 64

    def validate(self):
        enums={"backend":("stellar",),"boundary":("periodic","isolated"),
               "motion":("static","ballistic"),"speed_convention":("mean_3d","sigma_1d"),
               "launch_clock":("periodic","poisson"),"targeting":("nearest_intercept","random"),
               "lifetime_law":("exponential","fixed"),"trait_scope":("site","episode"),
               "initial_mode":("fraction","count","half_space")}
        for key,choices in enums.items():
            if getattr(self,key) not in choices:
                raise ValueError(f"{key} : choix attendus {choices}")
        for key in ("reserve_targets","first_launch_wait"):
            if type(getattr(self,key)) is not bool:
                raise ValueError(f"Booléen requis : {key}")
        for key in ("target_count","seed","initial_systems","initial_group","render_cells"):
            if type(getattr(self,key)) is not int:
                raise ValueError(f"Entier requis : {key}")
        if not 1 <= self.target_count <= 1_000_000 or not 0 <= self.seed < 2**31:
            raise ValueError("Population ou graine hors limites")
        if not 8 <= self.render_cells <= 256 or not 0 <= self.initial_systems <= self.target_count:
            raise ValueError("Résolution d'affichage ou nombre initial invalide")
        excluded=set(enums)|{"reserve_targets","first_launch_wait","box_pc","type_labels","type_fractions","allowed_types"}
        for f in fields(self):
            if f.name not in excluded:
                value=getattr(self,f.name)
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
                    raise ValueError(f"Nombre fini requis : {f.name}")
        for key in ("stellar_density_pc3","suitable_fraction","speed_c","range_ly","launch_interval_yr","encounter_check_yr","dt_myr","evidence_horizon_myr"):
            if getattr(self,key) <= 0:
                raise ValueError(f"{key} doit être positif")
        if self.speed_c >= 1 or self.suitable_fraction > 1:
            raise ValueError("Vitesse < c et fraction exploitable ≤ 1 requises")
        for key in ("stellar_speed_kms","maturation_yr","lifetime_myr","depletion_myr","recovery_myr"):
            if getattr(self,key)<0:
                raise ValueError(f"{key} ne peut pas être négatif")
        for key in ("mission_success","colonizing_probability","initial_fraction","initial_resource","launch_cost"):
            if not 0 <= getattr(self,key) <= 1:
                raise ValueError(f"{key} doit être dans [0,1]")
        if len(self.type_labels)!=len(self.type_fractions) or not self.type_labels:
            raise ValueError("Catégories et proportions doivent avoir la même taille")
        if len(set(self.type_labels))!=len(self.type_labels) or not all(isinstance(s,str) and s for s in self.type_labels):
            raise ValueError("Noms de catégories non vides et distincts requis")
        if any(not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 for x in self.type_fractions) or not math.isclose(sum(self.type_fractions),1,abs_tol=1e-10):
            raise ValueError("Les proportions de catégories doivent sommer à 1")
        if any(type(x) is not int or not 0<=x<len(self.type_labels) for x in self.allowed_types):
            raise ValueError("Catégorie cible invalide")
        if not -1 <= self.initial_group < len(self.type_labels):
            raise ValueError("Catégorie initiale invalide")
        if self.box_pc is not None and (len(self.box_pc)!=3 or any(not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0 for x in self.box_pc)):
            raise ValueError("Trois côtés positifs requis pour la boîte")
        return self

    @property
    def box_size(self):
        if self.box_pc is not None:
            return tuple(float(x) for x in self.box_pc)
        length=(self.target_count/(self.stellar_density_pc3*self.suitable_fraction))**(1/3)
        return (length,)*3

    @property
    def center_pc(self):
        return self.center_x_pc,self.center_y_pc,self.center_z_pc

    @property
    def model_version(self):
        return STELLAR_MODEL_VERSION

    def display_config(self):
        # Rendering cells carry no physical interactions. An isotropic display
        # grid approximates rectangular box dimensions to its nearest cell.
        x,y,z=self.box_size
        h=x/self.render_cells
        n=max(4,round(y/h)); m=max(4,round(z/h))
        return Config(nx=self.render_cells,ny=n,nz=m,cell_pc=h,
                      center_x_pc=self.center_x_pc,center_y_pc=self.center_y_pc,center_z_pc=self.center_z_pc,
                      origin_radius_pc=math.hypot(self.center_x_pc,self.center_y_pc),
                      origin_angle_deg=math.degrees(math.atan2(self.center_y_pc,self.center_x_pc)),initial_systems=0)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls,values):
        unknown=set(values)-{f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Paramètres stellaires inconnus : {sorted(unknown)}")
        values=dict(values)
        for key in ("box_pc","type_labels","type_fractions","allowed_types"):
            if key in values and values[key] is not None:
                values[key]=tuple(values[key])
        return cls(**values).validate()

    @classmethod
    def load(cls,path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def save(self,path):
        Path(path).write_text(json.dumps(self.to_dict(),indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
