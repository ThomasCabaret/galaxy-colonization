import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import time

from .config import Config, PRESETS


def batch(args):
    from .engine import Engine, Replay
    config=Config.load(args.config) if args.config else Config()
    if args.demo:
        config=replace(config,nx=128,ny=128,nz=16,cell_pc=400,dt_myr=0.05,
                       range_ly=30.0, initial_systems=64, **PRESETS["Archipel de ressources"])
    elif args.quick:
        config=replace(config,nx=128,ny=128,nz=16,cell_pc=400,dt_myr=0.05)
    engine=Engine(config)
    if args.require_resolved:
        engine.require_resolved()
    replay=Replay(config)
    replay.append(engine.snapshot())
    steps=args.steps if args.steps is not None else (6000 if args.demo else 100)
    every=max(1,steps//80)
    timings=[]
    start=time.perf_counter()
    for step in range(steps):
        engine.step()
        if step>=min(10,steps//2):
            timings.append(engine.last_step_ms)
        if (step+1)%every==0 or step==steps-1:
            frame=engine.snapshot()
            replay.append(frame)
            if args.verbose:
                print(f"{step+1}/{steps}: {frame.time_myr:.2f} Ma, {frame.metrics['occupied_fraction']:.5%} occupés",flush=True)
    elapsed=time.perf_counter()-start
    output=Path(args.output or ("outputs/demo.replay.npz" if args.demo else "outputs/run.replay.npz"))
    output.parent.mkdir(parents=True,exist_ok=True)
    replay.save(output,engine.metrics_history)
    report=dict(device=engine.device,voxels=engine.count,steps=steps,elapsed_s=elapsed,
                mean_step_ms=elapsed*1000/max(steps,1),metrics=engine.metrics(),config=config.to_dict())
    if timings:
        import numpy as np
        report["warm_compute_ms"]=dict(median=float(np.median(timings)),p95=float(np.percentile(timings,95)))
    output.with_suffix(".json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0


def main():
    parser=argparse.ArgumentParser(description="GalaxySpread — laboratoire du paradoxe de Fermi")
    sub=parser.add_subparsers(dest="command")
    gui=sub.add_parser("gui")
    gui.add_argument("--config")
    gui.add_argument("--replay")
    run=sub.add_parser("batch")
    run.add_argument("--config")
    run.add_argument("--steps",type=int)
    run.add_argument("--quick",action="store_true")
    run.add_argument("--demo",action="store_true")
    run.add_argument("--verbose",action="store_true")
    run.add_argument("--require-resolved",action="store_true",help="Refuser les calculs dont le saut physique n'est pas résolu par au moins 4 cellules")
    run.add_argument("--output")
    args=parser.parse_args()
    if args.command=="batch":
        if args.steps is not None and args.steps<0:
            parser.error("--steps doit être positif ou nul")
        return batch(args)
    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtWidgets import QApplication
    from .ui import MainWindow
    fmt=QSurfaceFormat()
    fmt.setVersion(3,3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    QSurfaceFormat.setDefaultFormat(fmt)
    app=QApplication(sys.argv[:1])
    window=MainWindow(Config.load(args.config) if getattr(args,"config",None) else None,
                      getattr(args,"replay",None))
    window.show()
    return app.exec()


if __name__=="__main__":
    raise SystemExit(main())
