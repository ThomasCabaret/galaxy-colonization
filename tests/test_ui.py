import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from dataclasses import replace
from PySide6.QtWidgets import QApplication
from galaxyspread.config import Config
from galaxyspread.ui import MainWindow
from galaxyspread.engine import Frame
import numpy as np


def test_custom_configuration_survives_the_control_panel():
    app=QApplication.instance() or QApplication([])
    config=replace(Config(),nx=24,ny=16,nz=8,cell_pc=1000,origin_radius_pc=0,
                   speed_c=.2,dt_myr=.001,range_ly=150,initial_systems=123)
    window=MainWindow(config)
    try:
        assert window.control_config()==config
        assert window.config==config
        window.running=True
        window.busy=True
        window.toggle_play()
        assert window.running is False
    finally:
        window.close()


def test_focus_mode_preserves_canvas_and_legacy_replay_remains_readable(monkeypatch):
    app=QApplication.instance() or QApplication([])
    config=replace(Config(),nx=8,ny=8,nz=8,origin_radius_pc=0)
    window=MainWindow(config)
    # Do not create a platform OpenGL context in a headless layout test.
    for method in ("showFullScreen","showNormal","showMaximized"):
        monkeypatch.setattr(window,method,lambda:None)
    try:
        canvas=window.view.canvas
        window.toggle_focus()
        assert window.focus_mode
        assert all(w.isHidden() for w in window.focus_hidden)
        assert window.view.canvas is canvas
        window.leave_focus()
        assert not window.focus_mode
        assert window.view.canvas is canvas
        metrics=dict(occupied=1,occupied_fraction=.01,ever_fraction=.02,resource_fraction=.8,step_ms=0)
        frame=Frame(1,np.zeros((2,2,2,4),np.float16),metrics)
        window.display(frame)
        assert "Ancien replay" in window.earth_summary.text()
        window.chart_choice.setCurrentIndex(2)
        assert window.chart.mode==2
    finally:
        window.close()


def test_stellar_controls_switch_and_keep_advanced_configuration():
    from galaxyspread.stellar.config import StellarConfig
    from galaxyspread.stellar.engine import StellarEngine
    app=QApplication.instance() or QApplication([])
    c=replace(StellarConfig(),target_count=100,render_cells=8,type_labels=("G","K"),
              type_fractions=(.5,.5),allowed_types=(1,),speed_convention="sigma_1d",seed=97,
              suitable_fraction=.04336982200612153,launch_interval_yr=1234.56789123)
    window=MainWindow(c)
    try:
        assert window.control_config()==c
        window.display(StellarEngine(c).snapshot())
        assert "historique" not in window.model_notice.text()
        assert "Positions individuelles" in window.earth_summary.toolTip()
        window.chart_choice.setCurrentIndex(3)
        assert window.chart.mode==3 and "sans contact" in window.chart_caption.text()
        mean=replace(Config(),nx=8,ny=8,nz=8,origin_radius_pc=0)
        window.use_config(mean)
        assert window.control_config()==mean
        window.use_config(c)
        assert window.control_config()==c
        assert window.thread.isRunning()
    finally:
        window.close()
