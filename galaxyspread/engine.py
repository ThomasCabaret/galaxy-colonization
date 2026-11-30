from dataclasses import dataclass
import json
import math
from pathlib import Path
import time

import numpy as np
from numba import cuda

from .config import Config
from . import kernels
from .earth import neighbourhood_weights, PC_TO_LY, LOCAL_RADIUS_LY

MODEL_VERSION = "mesoscopic-relay-0.1"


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
        required = self.count * (5+4+4)*4 + self.blocks*10*8
        free, _ = cuda.current_context().get_memory_info()
        if required > free*0.8:
            raise MemoryError(f"Grille trop grande : environ {required/2**30:.2f} Gio requis, {free/2**30:.2f} Gio libres.")
        self.env = cuda.device_array((self.count, 5), np.float32)
        self.state = cuda.device_array((self.count, 4), np.float32)
        self.spare = cuda.device_array_like(self.state)
        self.parts = cuda.device_array((self.blocks, 10), np.float64)
        self.local = cuda.device_array(8, np.float64)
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
        ox = int(c.nx/2+c.origin_radius_pc*math.cos(a)/c.cell_pc)
        oy = int(c.ny/2+c.origin_radius_pc*math.sin(a)/c.cell_pc)
        self.origin_index = ox+c.nx*(oy+c.ny*(c.nz//2))
        sx = min(c.nx-1,max(0,int(c.nx/2+8200/c.cell_pc)))
        self.observer_index = sx+c.nx*(c.ny//2+c.ny*(c.nz//2))
        kernels.initialize[self.blocks, 256](
            self.env, self.state, c.nx, c.ny, c.nz, float(c.cell_pc), c.seed,
            float(c.suitable_fraction), float(c.system_mass_msun), c.speed_c*306601.394,
            c.range_ly/3.26156378, c.maturation_yr/1e6, c.launch_interval_yr/1e6,
            c.stellar_dispersion_kms*1.022712, float(c.resource_contrast), float(c.spiral_contrast),
            ox, oy, c.initial_systems, cuda.to_device(milky_way_parameters()))
        cuda.synchronize()
        self.time_myr = 0.0
        self.step_index = 0
        self.last_step_ms = 0.0
        self.metrics_history = []

    def step(self, count=1):
        c = self.config
        start = time.perf_counter()
        for _ in range(count):
            kernels.evolve[self.blocks, 256](
                self.env, self.state, self.spare, c.nx, c.ny, c.nz,
                float(c.dt_myr), self.time_myr, self.step_index, c.seed,
                float(c.lifetime_myr), float(c.depletion_myr), float(c.recovery_myr))
            self.state, self.spare = self.spare, self.state
            self.step_index += 1
            self.time_myr = self.step_index*c.dt_myr
        cuda.synchronize()
        self.last_step_ms = (time.perf_counter()-start)*1000/max(1, count)

    def metrics(self):
        c = self.config
        kernels.summarize[self.blocks, 256](self.env, self.state, self.parts, self.local,
                                          self.origin_index, self.observer_index,c.nx,c.ny,c.nz,float(c.cell_pc),
                                          self.earth_indices,self.earth_volumes,self.earth_values)
        parts=self.parts.copy_to_host()
        sums = parts[:,:8].sum(axis=0)
        local = self.local.copy_to_host()
        k = max(1.0, sums[1])
        result = dict(time_myr=self.time_myr, systems=float(sums[0]), suitable=float(sums[1]),
                      occupied=float(sums[2]), occupied_fraction=float(sums[2]/k),
                      ever_fraction=float(sums[3]/k), resource_fraction=float(sums[4]/k),
                      empty_patch_capacity_fraction=float(sums[5]/k), occupied_patches=int(sums[6]),
                      mean_accessibility=float(sums[7]/k),
                      origin_occupied=float(local[0]), origin_capacity=float(local[1]),
                      origin_resource=float(local[2]), origin_ever=float(local[3]),
                      solar_occupied_fraction=float(local[4]/max(1,local[5])),
                      solar_ever_fraction=float(local[7]/max(1,local[5])),
                      solar_in_domain=bool(c.nx*c.cell_pc/2>8200),
                      step_ms=self.last_step_ms, steps=self.step_index)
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
        """Full state for exact continuation, unlike the decimated visual replay."""
        metadata = dict(model=MODEL_VERSION, config=self.config.to_dict(), steps=self.step_index,
                        history=self.metrics_history)
        with open(path, "wb") as f:
            np.savez_compressed(f, metadata=json.dumps(metadata), state=self.state.copy_to_host())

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
            engine.step_index = int(meta["steps"])
            engine.time_myr = engine.step_index*engine.config.dt_myr
            engine.metrics_history = meta.get("history", [])
            return engine


class Replay:
    """Bounded, explicitly visual recording. Every metric uses the full grid."""
    def __init__(self, config, max_frames=96):
        self.config = config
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
        meta = dict(model=MODEL_VERSION, config=self.config.to_dict(),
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
            if meta.get("model") != MODEL_VERSION:
                raise ValueError("Version de replay incompatible.")
            result = cls(Config.from_dict(meta["config"]))
            volumes, times = data["volumes"], data["times"]
            if volumes.ndim != 5 or volumes.shape[-1] != 4 or len(times)==0 or len(volumes) != len(times) or len(times) != len(meta["metrics"]):
                raise ValueError("Format de replay invalide.")
            if not np.isfinite(volumes).all() or not np.isfinite(times).all():
                raise ValueError("Replay contenant des valeurs non finies.")
            result.frames = [Frame(float(t), v.copy(), m) for t, v, m in zip(times, volumes, meta["metrics"])]
            result.history = meta.get("history", [])
            return result
