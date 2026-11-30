"""Exercise the shared worker contract without a desktop/OpenGL window."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from dataclasses import replace
import time
from PySide6.QtWidgets import QApplication
from galaxyspread.stellar.config import StellarConfig
from galaxyspread.ui import MainWindow
from galaxyspread.engine import Replay


def wait_until(app,predicate):
    deadline=time.perf_counter()+15
    while not predicate() and time.perf_counter()<deadline:
        app.processEvents()
        time.sleep(.005)
    assert predicate(),"Qt worker did not finish"


def test_stellar_worker_live_replay_and_resume(tmp_path,monkeypatch):
    app=QApplication.instance() or QApplication([])
    c=replace(StellarConfig(),target_count=100,render_cells=8)
    window=MainWindow(c)
    errors=[]
    monkeypatch.setattr(window,"show_error",errors.append)
    try:
        wait_until(app,lambda:bool(window.replay.frames) or bool(errors))
        assert not errors
        assert window.config==c and window.current_frame.time_myr==0
        window.single_step()
        wait_until(app,lambda:not window.busy)
        assert window.current_frame.time_myr==c.dt_myr
        p=tmp_path/"replay.npz"
        window.replay.save(p,window.history)
        window.load_replay(p)
        assert window.loaded_replay and window.form_stellar
        assert window.current_frame.metrics["population_representation"]=="individual"
        # A resumed backend is selected by metadata, not by the visible form.
        p=tmp_path/"checkpoint.npz"
        window.session+=1; window.busy=True
        window.request.emit(window.session,"init",c)
        wait_until(app,lambda:not window.busy)
        window.busy=True
        window.request.emit(window.session,"checkpoint",str(p))
        wait_until(app,lambda:not window.busy)
        assert p.is_file()
        window.busy=True
        window.request.emit(window.session,"restore",str(p))
        wait_until(app,lambda:not window.busy)
        assert not errors and window.config==c
    finally:
        window.close()
