import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from dataclasses import replace
from PySide6.QtWidgets import QApplication
from galaxyspread.config import Config
from galaxyspread.ui import MainWindow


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
