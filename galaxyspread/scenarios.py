"""Common scenario/backend boundary; unsupported physics is never ignored."""
import json
from pathlib import Path
from typing import Protocol
import numpy as np

from .config import Config
from .stellar.config import StellarConfig
from .stellar import STELLAR_MODEL_VERSION


class SimulationBackend(Protocol):
    config: Config | StellarConfig
    time_myr: float
    metrics_history: list
    device: str
    def step(self,count:int=1): ...
    def metrics(self): ...
    def snapshot(self): ...
    def checkpoint(self,path): ...


def config_from_dict(values):
    if values.get("backend")=="stellar":
        return StellarConfig.from_dict(values)
    values=dict(values)
    backend=values.pop("backend","mean_field")
    if backend!="mean_field":
        raise ValueError(f"Moteur inconnu : {backend}")
    return Config.from_dict(values)


def load_config(path):
    return config_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def make_engine(config):
    if isinstance(config,StellarConfig):
        from .stellar.engine import StellarEngine
        return StellarEngine(config)
    from .engine import Engine
    return Engine(config)


def restore_engine(path):
    with np.load(path,allow_pickle=False) as data:
        meta=json.loads(str(data["metadata"]))
    if meta.get("model")==STELLAR_MODEL_VERSION:
        from .stellar.engine import StellarEngine
        return StellarEngine.restore(path)
    from .engine import Engine
    return Engine.restore(path)


def display_config(config):
    return config.display_config() if isinstance(config,StellarConfig) else config


def backend_name(config):
    return "stellar" if isinstance(config,StellarConfig) else "mean_field"
