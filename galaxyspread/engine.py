from dataclasses import dataclass
import json
import math
from pathlib import Path
import time

import numpy as np
from numba import cuda

from .config import Config
from . import kernels
from . import renewal
from .dispersal import shell_kernel, angular_shell, solver_plan
from .earth import neighbourhood_weights, PC_TO_LY, LOCAL_RADIUS_LY

MODEL_VERSION = "mean-field-renewal-0.2"
LEGACY_MODEL = "mesoscopic-relay-0.1"


def milky_way_parameters():
    data = json.loads((Path(__file__).parent / "data/milky_way.json").read_text(encoding="utf-8"))
    return np.array([
        data["thin"]["surface_msun_pc2"], data["thin"]["scale_length_pc"], data["thin"]["scale_height_pc"],
        data["thick"]["surface_msun_pc2"], data["thick"]["scale_length_pc"], data["thick"]["scale_height_pc"],
        data["bulge"]["central_msun_pc3"], data["bulge"]["r0_pc"], data["bulge"]["cutoff_pc"],
        data["bulge"]["alpha"], data["bulge"]["flattening"],
    ], dtype=np.float64)


@dataclass
class Frame:
    time_myr: float
    volume: np.ndarray
    metrics: dict


class Engine:
    """Independent CUDA engine. No Qt/OpenGL dependency; usable for batch runs."""

    def __init__(self, config: Config):
        self.config = config.validate()
        if not cuda.is_available():
            raise RuntimeError("CUDA indisponible : GPU NVIDIA, pilote et toolkit CUDA requis. Voir README.md.")
        self.device = cuda.get_current_device().name.decode(errors="replace")
        c = config
        self.count = c.nx*c.ny*c.nz
        self.blocks = (self.count+255)//256
        self.plan = solver_plan(c)
        offsets, weights, self.dispersal_info = shell_kernel(c.cell_pc,self.plan["radius_pc"])
        # Moment figures describe the comparison stencil, not the nonlinear FV
        # reconstruction. Never present them as a proof of front convergence.
        self.dispersal_info["scheme"] = c.spatial_scheme
        self.dispersal_info["moment_figures_apply_to"] = "moment comparison stencil"
        self.dispersal_info["angular_nodes"] = 26
        required = self.count * (15+self.plan["history_slots"])*4 + self.blocks*10*8
        free, _ = cuda.current_context().get_memory_info()
        if required > free*0.8:
            raise MemoryError(f"Grille trop grande : environ {required/2**30:.2f} Gio requis, {free/2**30:.2f} Gio libres.")
        self.env = cuda.device_array((self.count, 5), np.float32)
        self.state = cuda.device_array((self.count, 4), np.float32)
        self.spare = cuda.device_array_like(self.state)
        self.parts = cuda.device_array((self.blocks, 10), np.float64)
        self.offsets = cuda.to_device(offsets)
        self.weights = cuda.to_device(weights)
        directions,angular_weights = angular_shell()
        self.directions = cuda.to_device(directions)
        self.angular_weights = cuda.to_device(angular_weights)
        self.arrivals = cuda.device_array(self.count,np.float64)
        self.local = cuda.to_device(np.zeros(8,np.float64))
        indices,volumes=neighbourhood_weights(c)
        self.earth_indices=cuda.to_device(indices)
        self.earth_volumes=cuda.to_device(volumes)
        self.earth_values=cuda.device_array((len(indices),2),np.float64)
        self.earth_sample_volume_pc3=float(volumes.sum())
        self.volume_shape = (min(128, c.nx), min(128, c.ny), min(32, c.nz))
        # Use divisors to preserve exact block averaging for arbitrary configs.
        self.volume_shape = tuple(max(d for d in range(1, target+1) if n % d == 0)
                                  for n, target in zip((c.nx, c.ny, c.nz), self.volume_shape))
        self.volume_gpu = cuda.device_array((math.prod(self.volume_shape), 4), np.float32)
        a = math.radians(c.origin_angle_deg)
        ox = int(c.nx/2+(c.origin_radius_pc*math.cos(a)-c.center_x_pc)/c.cell_pc)
        oy = int(c.ny/2+(c.origin_radius_pc*math.sin(a)-c.center_y_pc)/c.cell_pc)
        oz = int(c.nz/2-c.center_z_pc/c.cell_pc)
        self.origin_index = ox+c.nx*(oy+c.ny*oz)
        sx = int(c.nx/2+(8200-c.center_x_pc)/c.cell_pc)
        sy = int(c.ny/2-c.center_y_pc/c.cell_pc)
        sz = int(c.nz/2-c.center_z_pc/c.cell_pc)
        self.observer_index = sx+c.nx*(sy+c.ny*sz) if c.contains((8200,0,0)) else -1
        kernels.initialize[self.blocks, 256](
            self.env, self.state, c.nx, c.ny, c.nz, float(c.cell_pc), c.resource_seed,
            float(c.suitable_fraction), float(c.system_mass_msun), c.speed_c*306601.394,
            c.range_ly/3.26156378, c.maturation_yr/1e6, c.launch_interval_yr/1e6,
            c.stellar_dispersion_kms*1.022712, float(c.resource_contrast), float(c.spiral_contrast),
            c.origin_radius_pc*math.cos(a), c.origin_radius_pc*math.sin(a), c.initial_systems,
            float(c.initial_radius_pc),float(c.resource_mean),float(c.center_x_pc),float(c.center_y_pc),float(c.center_z_pc),cuda.to_device(milky_way_parameters()))
        # Keep the capacity-weighted mean fixed when changing heterogeneity.
        renewal.quality_reduction[self.blocks,256](self.env,self.state,self.parts)
        quality_parts = self.parts.copy_to_host()[:,:5]
        if quality_parts[:,3].max() > 1e-6:
            raise ValueError("La distribution initiale dépasse la capacité locale : augmenter initial_radius_pc ou réduire initial_systems.")
        quality_total = quality_parts[:,1].sum()
        factor = c.resource_mean*quality_parts[:,0].sum()/quality_total if quality_total > 0 else 1.0
        renewal.scale_quality[self.blocks,256](self.env,float(factor))
        self.plan = solver_plan(c,quality_max=float(quality_parts[:,2].max()*factor))
        required = self.count*(15+self.plan["history_slots"])*4+self.blocks*80
        free, _ = cuda.current_context().get_memory_info()
        if self.count*self.plan["history_slots"]*4 > free*.8:
            raise MemoryError(f"Historique de délais trop grand : mémoire totale estimée {required/2**30:.2f} Gio")
        self.history_gpu = cuda.device_array((self.plan["history_slots"],self.count),np.float32)
        renewal.clear_history[(self.history_gpu.size+255)//256,256](self.history_gpu)
        # Negative-time history is zero and is never read from the ring.
        renewal.write_emissions[self.blocks,256](self.env,self.state,self.history_gpu,0)
        cuda.synchronize()
        self.time_myr = 0.0
        self.step_index = 0
        self.internal_step_index = 0
        self.last_step_ms = 0.0
        self.metrics_history = []
        self.model_warnings = []
        if self.dispersal_info["cells_per_radius"] < 4:
            self.model_warnings.append("Front sous-résolu : portée < 4 voxels. Une convergence locale résolue ou un modèle sous-maille validé est nécessaire avant toute conclusion galactique.")
        if c.stellar_dispersion_kms == 0:
            self.model_warnings.append("Graphe statique : fermeture de taux moyens, percolation non résolue.")
        if c.initial_systems and (abs(c.origin_radius_pc*math.cos(a)-c.center_x_pc)+c.initial_radius_pc > c.nx*c.cell_pc/2 or abs(c.origin_radius_pc*math.sin(a)-c.center_y_pc)+c.initial_radius_pc > c.ny*c.cell_pc/2 or abs(c.center_z_pc)+c.initial_radius_pc > c.nz*c.cell_pc/2):
            raise ValueError("La distribution initiale physique dépasse le domaine ; agrandir la boîte ou réduire initial_radius_pc.")

    def step(self, count=1):
        c = self.config
        start = time.perf_counter()
        for _ in range(count):
            for _ in range(self.plan["substeps"]):
                if c.spatial_scheme == "exponential_fv":
                    renewal.clear_arrivals[self.blocks,256](self.arrivals)
                    renewal.scatter_arrivals[self.blocks,256](
                        self.history_gpu,self.arrivals,self.directions,self.angular_weights,c.nx,c.ny,c.nz,
                        self.internal_step_index,self.plan["lag"],float(self.plan["lag_fraction"]),
                        float(c.cell_pc),float(self.plan["radius_pc"]),c.boundary == "periodic")
                else:
                    renewal.moment_arrivals[self.blocks,256](self.history_gpu,self.arrivals,self.offsets,self.weights,
                        c.nx,c.ny,c.nz,self.internal_step_index,self.plan["lag"],float(self.plan["lag_fraction"]),c.boundary == "periodic")
                renewal.evolve[self.blocks, 256](
                    self.env,self.state,self.spare,self.arrivals,float(self.plan["dt_myr"]),
                    0.0 if c.lifetime_myr == 0 else 1.0/c.lifetime_myr,
                    float(c.depletion_myr),float(c.recovery_myr))
                self.state, self.spare = self.spare, self.state
                self.internal_step_index += 1
                renewal.write_emissions[self.blocks,256](self.env,self.state,self.history_gpu,
                                                        self.internal_step_index%self.plan["history_slots"])
            self.step_index += 1
            self.time_myr = self.step_index*c.dt_myr
        cuda.synchronize()
        self.last_step_ms = (time.perf_counter()-start)*1000/max(1, count)

    def require_resolved(self):
        if self.dispersal_info["cells_per_radius"] < 4:
            raise ValueError("Noyau physique sous-résolu : utiliser examples/local-resolved.json ou affiner la maille à portée/4 avant une étude quantitative.")

    def metrics(self):
        c = self.config
        kernels.summarize[self.blocks, 256](self.env, self.state, self.parts, self.local,
                                          self.origin_index, self.observer_index,c.nx,c.ny,c.nz,float(c.cell_pc),
                                          self.earth_indices,self.earth_volumes,self.earth_values,
                                          float(c.observer_density_pc3),float(c.center_x_pc),float(c.center_y_pc),float(c.center_z_pc))
        parts=self.parts.copy_to_host()
        sums = parts[:,:8].sum(axis=0)
        local = self.local.copy_to_host()
        k = max(1e-30, sums[1])
        result = dict(time_myr=self.time_myr, systems=float(sums[0]), suitable=float(sums[1]),
                      occupied=float(sums[2]), occupied_fraction=float(sums[2]/k),
                      ever_fraction=float(sums[3]/k), resource_fraction=float(sums[4]/k),
                      empty_patch_capacity_fraction=float(sums[5]/k), occupied_patches=int(sums[6]),
                      mean_accessibility=float(sums[7]/k),
                      origin_occupied=float(local[0]), origin_capacity=float(local[1]),
                      origin_resource=float(local[2]), origin_ever=float(local[3]),
                      solar_occupied_fraction=float(local[4]/max(1e-30,local[5])),
                      solar_ever_fraction=float(local[7]/max(1e-30,local[5])),
                      solar_in_domain=c.contains((8200,0,0)),
                      step_ms=self.last_step_ms, steps=self.step_index)
        result.update(model=MODEL_VERSION,occupation_interpretation="expected productive systems",
                      internal_dt_myr=self.plan["dt_myr"],internal_substeps=self.plan["substeps"],
                      dispersal=self.dispersal_info,model_warnings=self.model_warnings,
                      spatial_resolution_ok=self.dispersal_info["cells_per_radius"]>=4,
                      earth_distance_definition="expected density threshold",
                      earth_density_threshold_pc3=c.observer_density_pc3)
        bounds=np.sqrt(parts[:,8:10].min(axis=0))*PC_TO_LY
        result.update(earth_nearest_min_ly=float(bounds[0]) if np.isfinite(bounds[0]) else None,
                      earth_nearest_max_ly=float(bounds[1]) if np.isfinite(bounds[1]) else None,
                      earth_local_diameter_ly=2*LOCAL_RADIUS_LY,earth_metrics_resolution_pc=c.cell_pc,
                      earth_local_colonies=None,earth_local_density_per_1000_ly3=None,
                      earth_local_occupied_fraction=None,earth_local_coverage=0.0)
        if self.earth_indices.size:
            totals=self.earth_values.copy_to_host().sum(axis=0)
            full_volume_ly3=4/3*math.pi*LOCAL_RADIUS_LY**3
            covered_volume_ly3=self.earth_sample_volume_pc3*PC_TO_LY**3
            result.update(earth_local_colonies=float(totals[0]),
                          earth_local_density_per_1000_ly3=float(totals[0]/covered_volume_ly3*1000),
                          earth_local_occupied_fraction=float(totals[0]/max(1e-12,totals[1])),
                          earth_local_coverage=min(1.0,covered_volume_ly3/full_volume_ly3))
        return result

    def snapshot(self):
        c = self.config
        vx, vy, vz = self.volume_shape
        kernels.pack_volume[(vx*vy*vz+255)//256, 256](
            self.env, self.state, self.volume_gpu, c.nx, c.ny, c.nz, vx, vy, vz)
        data = self.volume_gpu.copy_to_host().reshape(vz, vy, vx, 4)
        # Log density compression avoids float16 overflow in the bulge.
        data[..., 0] = np.log1p(data[..., 0])
        metrics = self.metrics()
        self.metrics_history.append(metrics)
        return Frame(self.time_myr, data.astype(np.float16), metrics)

    def checkpoint(self, path):
        """Full state including delayed emissions, unlike the visual replay."""
        metadata = dict(model=MODEL_VERSION, config=self.config.to_dict(), steps=self.step_index,
                        internal_steps=self.internal_step_index,solver_plan=self.plan,
                        history=self.metrics_history)
        with open(path, "wb") as f:
            np.savez_compressed(f, metadata=json.dumps(metadata), state=self.state.copy_to_host(),
                                emissions=self.history_gpu.copy_to_host())

    @classmethod
    def restore(cls, path):
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(str(data["metadata"]))
            if meta.get("model") != MODEL_VERSION:
                raise ValueError("Version de modèle incompatible.")
            engine = cls(Config.from_dict(meta["config"]))
            state = data["state"]
            if state.shape != (engine.count, 4) or not np.isfinite(state).all():
                raise ValueError("État de checkpoint invalide.")
            env = engine.env.copy_to_host()
            if (state[:, 0] < 0).any() or (state[:, 0] > env[:, 0]).any() or (state[:, 2] < state[:, 0]).any():
                raise ValueError("Comptages de checkpoint invalides.")
            if (state[:, 2] > env[:, 0]+1e-3).any() or (state[:, 1] < 0).any() or (state[:, 1] > 1).any() or int(meta["steps"]) < 0:
                raise ValueError("Bornes de checkpoint invalides.")
            engine.state.copy_to_device(state)
            emissions = data["emissions"]
            if meta.get("solver_plan") != engine.plan or emissions.shape != engine.history_gpu.shape or not np.isfinite(emissions).all() or (emissions < 0).any():
                raise ValueError("Historique de départs incompatible ou invalide.")
            engine.history_gpu.copy_to_device(emissions)
            engine.step_index = int(meta["steps"])
            engine.internal_step_index = int(meta["internal_steps"])
            if engine.internal_step_index != engine.step_index*engine.plan["substeps"]:
                raise ValueError("Horloge interne de checkpoint invalide.")
            engine.time_myr = engine.step_index*engine.config.dt_myr
            engine.metrics_history = meta.get("history", [])
            return engine


class Replay:
    """Bounded, explicitly visual recording. Every metric uses the full grid."""
    def __init__(self, config, max_frames=96):
        self.config = config
        self.model = getattr(config,"model_version",MODEL_VERSION)
        self.max_frames = max_frames
        self.frames = []
        self.stride = 1
        self.seen = 0

    def append(self, frame):
        self.seen += 1
        if (self.seen-1) % self.stride:
            self.frames[-1] = frame
            return
        self.frames.append(frame)
        if len(self.frames) > self.max_frames:
            self.frames = self.frames[::2]
            self.stride *= 2

    def save(self, path, history=None):
        if not self.frames:
            raise ValueError("Aucune image enregistrée.")
        meta = dict(model=self.model, config=self.config.to_dict(),
                    metrics=[f.metrics for f in self.frames], history=history or [],
                    recording="block-averaged visual replay, not a resumable state")
        with open(path, "wb") as stream:
            np.savez_compressed(stream, metadata=json.dumps(meta),
                                times=np.array([f.time_myr for f in self.frames]),
                                volumes=np.stack([f.volume for f in self.frames]))

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(str(data["metadata"]))
            from .scenarios import config_from_dict
            from .stellar import STELLAR_MODEL_VERSION
            if meta.get("model") not in (MODEL_VERSION,LEGACY_MODEL,STELLAR_MODEL_VERSION):
                raise ValueError("Version de replay incompatible.")
            result = cls(config_from_dict(meta["config"]))
            result.model = meta["model"]
            volumes, times = data["volumes"], data["times"]
            if volumes.ndim != 5 or volumes.shape[-1] != 4 or len(times)==0 or len(volumes) != len(times) or len(times) != len(meta["metrics"]):
                raise ValueError("Format de replay invalide.")
            if not np.isfinite(volumes).all() or not np.isfinite(times).all():
                raise ValueError("Replay contenant des valeurs non finies.")
            result.frames = [Frame(float(t), v.copy(), m) for t, v, m in zip(times, volumes, meta["metrics"])]
            result.history = meta.get("history", [])
            return result
