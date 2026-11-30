from dataclasses import replace
import gc
import json
from pathlib import Path
import traceback

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QSlider, QSpinBox, QVBoxLayout, QWidget, QSizePolicy,
)

from .config import Config, PRESETS, local_lab_config
from .engine import Engine, Replay
from .viewer import VolumeView, HistoryChart, CHART_MODES

STYLE = """
QWidget { background:#0b111a; color:#d9e3ee; font-family:'Segoe UI'; font-size:13px; }
QLabel#eyebrow { color:#74dfbd; font-size:11px; font-weight:600; letter-spacing:2px; }
QLabel#title { font-size:27px; font-weight:650; }
QLabel#muted { color:#8999ac; }
QLabel#metric { font-size:25px; font-weight:600; }
QFrame#card { background:#121c28; border:1px solid #263340; border-radius:10px; }
QFrame#card QLabel { background:transparent; }
QPushButton { background:#182636; border:1px solid #304456; border-radius:6px; padding:8px 12px; }
QPushButton:hover { background:#253b4c; border-color:#5c9d92; }
QPushButton#primary { background:#71dfbd; color:#0c2420; font-weight:650; border:0; }
QPushButton:disabled { color:#596a7b; background:#111b26; }
QComboBox,QDoubleSpinBox,QSpinBox { background:#14202e; border:1px solid #2c3a4c; border-radius:4px; padding:5px; }
QComboBox QAbstractItemView { background:#192737; selection-background-color:#326555; }
QScrollArea { border:0; } QScrollBar:vertical { width:8px; background:#0b111a; }
QScrollBar::handle:vertical { background:#344759; border-radius:4px; min-height:30px; }
QSlider::groove:horizontal { background:#2d3d4d; height:4px; }
QSlider::handle:horizontal { background:#77dfbf; width:12px; margin:-4px 0; border-radius:5px; }
QToolTip { background:#203344; color:#e5edf5; border:1px solid #4b667b; }
"""


class Worker(QObject):
    result = Signal(int, str, object)
    error = Signal(int, str)

    def __init__(self):
        super().__init__()
        self.engine = None

    @Slot(int, str, object)
    def handle(self, session, command, payload):
        try:
            if command in ("init", "restore"):
                self.engine = None
                gc.collect()
                self.engine = Engine(payload) if command == "init" else Engine.restore(payload)
                self.result.emit(session, "ready", (self.engine.config, self.engine.device, self.engine.snapshot()))
            elif command == "step":
                self.engine.step(payload)
                self.result.emit(session, "frame", self.engine.snapshot())
            elif command == "checkpoint":
                self.engine.checkpoint(payload)
                self.result.emit(session, "saved", payload)
            elif command == "release":
                self.engine = None
                gc.collect()
        except Exception:
            self.error.emit(session, traceback.format_exc())


def human_count(value):
    if 0 < value < 1:
        return f"{value:.3g}"
    if value >= 1e9:
        return f"{value/1e9:.2f} Md"
    if value >= 1e6:
        return f"{value/1e6:.2f} M"
    if value >= 1e3:
        return f"{value/1e3:.1f} k"
    return f"{value:.0f}"


class MainWindow(QMainWindow):
    request = Signal(int, str, object)

    def __init__(self, config=None, replay_path=None):
        super().__init__()
        self.setWindowTitle("GalaxySpread — laboratoire du paradoxe de Fermi")
        self.resize(1450, 940)
        self.setMinimumSize(1080, 750)
        self.setStyleSheet(STYLE)
        self.config = config or Config()
        self.replay = Replay(self.config)
        self.session = 0
        self.busy = False
        self.running = False
        self.replaying = False
        self.history = []
        self.controls = {}
        self.loaded_replay = False
        self.pending_config = self.config
        self.focus_mode = False
        self.current_frame = None
        self.thread = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.request.connect(self.worker.handle)
        self.worker.result.connect(self.received)
        self.worker.error.connect(self.failed)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.start()
        self.build_ui()
        self.fullscreen_shortcut=QShortcut(QKeySequence("F11"),self)
        self.fullscreen_shortcut.activated.connect(self.toggle_focus)
        self.escape_shortcut=QShortcut(QKeySequence("Escape"),self)
        self.escape_shortcut.activated.connect(self.leave_focus)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(140)
        if replay_path:
            QTimer.singleShot(0, lambda: self.load_replay(replay_path))
        else:
            QTimer.singleShot(0, self.rebuild)

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        self.outer_layout=outer
        self.focus_hidden=[]
        outer.setContentsMargins(22,18,22,18)
        heading=QHBoxLayout()
        names=QVBoxLayout()
        names.addWidget(self.label("GALAXYSPREAD  /  LABORATOIRE 01", "eyebrow"))
        names.addWidget(self.label("Une galaxie peut-elle rester vide ?", "title"))
        heading.addLayout(names)
        heading.addStretch()
        help_btn=QPushButton("Modèle && limites")
        help_btn.clicked.connect(self.about)
        heading.addWidget(help_btn)
        heading_widget=self.layout_widget(heading)
        outer.addWidget(heading_widget)
        self.focus_hidden.append(heading_widget)
        body=QHBoxLayout()
        outer.addLayout(body,1)
        sidebar=QWidget()
        sidebar.setFixedWidth(310)
        sl=QVBoxLayout(sidebar)
        sl.setContentsMargins(0,4,14,0)
        sl.addWidget(self.label("EXPÉRIENCE", "eyebrow"))
        self.presets=QComboBox()
        self.presets.addItems(["Personnalisé"]+list(PRESETS))
        self.presets.currentTextChanged.connect(self.preset_selected)
        sl.addWidget(self.presets)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        form_widget=QWidget()
        form=QFormLayout(form_widget)
        form.setContentsMargins(0,8,5,8)
        form.setVerticalSpacing(9)
        self.resolution=QComboBox()
        self.resolution.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        for title, n in (("Rapide · 0,26 M",128),("Équilibre · 2,10 M",256),("Fin · 16,78 M",512),("Très fin · 134,22 M · selon VRAM",1024)):
            self.resolution.addItem(title,(n,n,n//8,51200/n))
        self.resolution.setCurrentIndex(2)
        form.addRow("Grille 3D",self.resolution)
        specs=[
            ("speed_c","Vitesse / c",0.0001,0.1,4,"Vitesse de croisière des véhicules ; pas la vitesse du front."),
            ("range_ly","Saut typique (a.l.)",0.1,100,1,"Rayon physique du noyau de dispersion. Une portée inférieure à 4 voxels est signalée comme sous-résolue."),
            ("maturation_yr","Installation (ans)",10,1e6,0,"Délai de construction de la capacité industrielle locale."),
            ("launch_interval_yr","Départs (ans)",10,1e6,0,"Intervalle caractéristique entre départs d'un système."),
            ("lifetime_myr","Vie productive (Ma)",0,1000,3,"Durée moyenne avant extinction/perte de capacité ; 0 = immortel."),
            ("suitable_fraction","Fraction exploitable",0.0001,1,4,"Hypothèse de scénario ; inclut les destinations accessibles à cette civilisation."),
            ("depletion_myr","Épuisement (Ma)",0,1000,3,"Temps d'épuisement à occupation complète ; 0 = consommation désactivée."),
            ("recovery_myr","Récupération (Ma)",0,1000,2,"Accès à de nouveaux stocks / recyclage effectif ; 0 = aucune récupération."),
            ("resource_contrast","Contraste ressources",0,1,2,"Champ synthétique corrélé spatialement. Ce n'est pas une mesure astronomique."),
            ("resource_mean","Productivité moyenne",0,10,2,"Facteur moyen d'émission, conservé quand le contraste change. Zéro désactive les départs."),
            ("origin_angle_deg","Origine (degrés)",0,360,1,"Angle de l'origine autour du centre. Le Soleil est à 0°. Rayon configurable en JSON."),
            ("initial_systems","Systèmes initiaux",0,100000,0,"Effectif attendu initial, réparti dans une boîte physique de taille fixe ; aucune taille liée au voxel."),
            ("initial_radius_pc","Étendue initiale (pc)",.01,10000,2,"Demi-côté de la boîte initiale, intégré exactement sur les voxels."),
            ("dt_myr","Pas affiché (Ma)",0.000001,1.0,6,"Intervalle de sortie. Le solveur choisit automatiquement des sous-pas selon les taux physiques et le délai."),
        ]
        for key, title, lo, hi, decimals, tooltip in specs:
            spin=QDoubleSpinBox()
            spin.setRange(lo,hi)
            spin.setDecimals(decimals)
            spin.setValue(getattr(self.config,key))
            spin.setToolTip(tooltip)
            spin.setKeyboardTracking(False)
            self.controls[key]=spin
            form.addRow(title,spin)
        self.seed=QSpinBox()
        self.seed.setRange(0,2147483647)
        self.seed.setValue(self.config.resource_seed)
        form.addRow("Graine ressources",self.seed)
        scroll.setWidget(form_widget)
        sl.addWidget(scroll,1)
        self.apply_btn=QPushButton("Nouvelle simulation")
        self.apply_btn.setObjectName("primary")
        self.apply_btn.clicked.connect(self.rebuild)
        sl.addWidget(self.apply_btn)
        local_btn=QPushButton("Laboratoire local · maille 0,5 pc")
        local_btn.setToolTip("Expérience autour du Soleil, à une résolution qui représente les sauts de 10 a.l. ; ce domaine ne couvre pas toute la galaxie.")
        local_btn.clicked.connect(self.local_lab)
        sl.addWidget(local_btn)
        row=QHBoxLayout()
        b=QPushButton("Importer config")
        b.clicked.connect(self.import_config)
        row.addWidget(b)
        b=QPushButton("Exporter")
        b.clicked.connect(self.export_config)
        row.addWidget(b)
        sl.addLayout(row)
        note=self.label("Les paramètres ci-dessus s'appliquent à une nouvelle expérience.\n1 Ma = 1 million d'années.","muted")
        note.setWordWrap(True)
        sl.addWidget(note)
        self.set_controls(self.config)
        body.addWidget(sidebar)
        self.focus_hidden.append(sidebar)
        main=QVBoxLayout()
        body.addLayout(main,1)
        cards=QHBoxLayout()
        self.metric_values=[]
        for title in ("TEMPS SIMULÉ","OCCUPÉS · ESPÉRANCE","INOCCUPÉS / EXPLOITABLES","DÉJÀ VISITÉS · ESTIMATION"):
            card=QFrame()
            card.setObjectName("card")
            layout=QVBoxLayout(card)
            layout.addWidget(self.label(title,"muted"))
            value=self.label("—","metric")
            layout.addWidget(value)
            self.metric_values.append(value)
            cards.addWidget(card)
        card_widget=self.layout_widget(cards)
        main.addWidget(card_widget)
        self.focus_hidden.append(card_widget)
        toolbar=QHBoxLayout()
        self.viewmode=QComboBox()
        self.viewmode.addItems(["Occupation & abandons","Ressources restantes","Visites passées","Densité stellaire"])
        self.viewmode.currentIndexChanged.connect(self.change_view)
        toolbar.addWidget(self.viewmode)
        self.orientation=QComboBox()
        self.orientation.addItems(["Vue oblique","Vue de dessus","Vue de tranche"])
        self.orientation.currentIndexChanged.connect(self.orient)
        toolbar.addWidget(self.orientation)
        self.thickness=QCheckBox("Épaisseur ×4")
        self.thickness.toggled.connect(self.change_view)
        toolbar.addWidget(self.thickness)
        self.target=QComboBox()
        self.target.addItems(["Galaxie","Terre / Soleil","Origine"])
        self.target.setToolTip("Cible de la caméra. Clic droit pour déplacer le cadrage librement.")
        self.target.currentTextChanged.connect(lambda name:self.view.focus_on(name))
        toolbar.addWidget(self.target)
        toolbar.addStretch()
        toolbar.addWidget(self.label("Coupe Z", "muted"))
        self.slice=QSlider(Qt.Horizontal)
        self.slice.setRange(5,100)
        self.slice.setValue(100)
        self.slice.setFixedWidth(65)
        self.slice.valueChanged.connect(self.change_view)
        toolbar.addWidget(self.slice)
        self.fullscreen=QPushButton("⛶ Vue · F11")
        self.fullscreen.clicked.connect(self.toggle_focus)
        toolbar.addWidget(self.fullscreen)
        main.addLayout(toolbar)
        self.view=VolumeView()
        self.view.fullscreen_requested.connect(self.toggle_focus)
        main.addWidget(self.view,1)
        self.legend=self.label("", "muted")
        self.legend.setWordWrap(True)
        main.addWidget(self.legend)
        self.details=self.label("Initialisation du moteur…", "muted")
        self.details.setWordWrap(True)
        main.addWidget(self.details)
        self.focus_hidden.extend([self.legend,self.details])
        chart_group=QWidget()
        chart_layout=QVBoxLayout(chart_group)
        chart_layout.setContentsMargins(0,0,0,0)
        self.chart_choice=QComboBox()
        self.chart_choice.addItems(CHART_MODES)
        self.chart_choice.currentIndexChanged.connect(self.change_chart)
        self.chart_caption=self.label("Vert : occupation actuelle · Ambre : fraction déjà visitée", "muted")
        self.chart_caption.setWordWrap(True)
        chart_controls=QHBoxLayout()
        chart_controls.addWidget(self.chart_choice)
        chart_controls.addWidget(self.chart_caption,1)
        chart_layout.addLayout(chart_controls)
        self.chart=HistoryChart()
        chart_layout.addWidget(self.chart)
        self.earth_summary=self.label("", "muted")
        self.earth_summary.setWordWrap(True)
        chart_layout.addWidget(self.earth_summary)
        main.addWidget(chart_group)
        self.focus_hidden.append(chart_group)
        transport=QHBoxLayout()
        self.play=QPushButton("▶ Démarrer")
        self.play.setObjectName("primary")
        self.play.clicked.connect(self.toggle_play)
        transport.addWidget(self.play)
        self.single=QPushButton("+ 1 pas")
        self.single.clicked.connect(self.single_step)
        transport.addWidget(self.single)
        self.pace=QComboBox()
        for title, n in (("×1",1),("×4",4),("×16",16),("×64",64)):
            self.pace.addItem(title,n)
        self.pace.setCurrentIndex(1)
        transport.addWidget(self.pace)
        self.timeline=QSlider(Qt.Horizontal)
        self.timeline.setRange(0,0)
        self.timeline.valueChanged.connect(self.seek)
        transport.addWidget(self.timeline,1)
        self.live=QPushButton("Direct")
        self.live.clicked.connect(self.return_live)
        transport.addWidget(self.live)
        main.addLayout(transport)
        files=QHBoxLayout()
        for text, callback in (("Enregistrer replay",self.save_replay),("Ouvrir replay",self.open_replay),
                               ("Checkpoint",self.save_checkpoint),("Reprendre",self.open_checkpoint)):
            button=QPushButton(text)
            button.clicked.connect(callback)
            files.addWidget(button)
        demo=QPushButton("Démo")
        demo.clicked.connect(self.demo)
        files.addWidget(demo)
        file_widget=self.layout_widget(files)
        main.addWidget(file_widget)
        self.focus_hidden.append(file_widget)
        self.status=self.label("", "muted")
        outer.addWidget(self.status)
        self.focus_hidden.append(self.status)
        self.model_notice=self.label("", "muted")
        self.model_notice.setWordWrap(True)
        outer.addWidget(self.model_notice)
        self.change_view()

    @staticmethod
    def layout_widget(layout):
        widget=QWidget()
        layout.setContentsMargins(0,0,0,0)
        widget.setLayout(layout)
        return widget

    def toggle_focus(self):
        self.focus_mode=not self.focus_mode
        if self.focus_mode:
            self.normal_geometry=self.saveGeometry()
            self.was_maximized=self.isMaximized()
            for widget in self.focus_hidden:
                widget.hide()
            self.outer_layout.setContentsMargins(8,8,8,8)
            self.fullscreen.setText("↙ Quitter · Échap")
            self.showFullScreen()
        else:
            for widget in self.focus_hidden:
                widget.show()
            self.outer_layout.setContentsMargins(22,18,22,18)
            self.fullscreen.setText("⛶ Vue · F11")
            self.showNormal()
            self.restoreGeometry(self.normal_geometry)
            if self.was_maximized:
                self.showMaximized()
        self.view.update()

    def leave_focus(self):
        if self.focus_mode:
            self.toggle_focus()

    @staticmethod
    def label(text, name):
        label=QLabel(text)
        label.setObjectName(name)
        return label

    def preset_selected(self, name):
        if name in PRESETS:
            for key,value in PRESETS[name].items():
                self.controls[key].setValue(value)
            self.status.setText("Scénario sélectionné. Cliquer sur Nouvelle simulation pour l'appliquer.")

    def control_config(self):
        nx,ny,nz,cell=self.resolution.currentData()
        values={key:spin.value() for key,spin in self.controls.items()}
        values["initial_systems"]=int(values["initial_systems"])
        values.update(nx=nx,ny=ny,nz=nz,cell_pc=cell,resource_seed=self.seed.value())
        return replace(self.pending_config, **values).validate()

    def set_controls(self,c):
        for key,spin in self.controls.items():
            value=getattr(c,key)
            if value<spin.minimum():
                spin.setMinimum(value)
            if value>spin.maximum():
                spin.setMaximum(value)
            spin.setValue(value)
        self.seed.setValue(c.resource_seed)
        dims=(c.nx,c.ny,c.nz,c.cell_pc)
        index=next((i for i in range(self.resolution.count())
                    if tuple(self.resolution.itemData(i))==dims),-1)
        if index<0:
            self.resolution.addItem(f"Importée · {c.nx} × {c.ny} × {c.nz}",dims)
            index=self.resolution.count()-1
        self.resolution.setCurrentIndex(index)

    def rebuild(self):
        if self.busy:
            return
        try:
            self.config=self.control_config()
        except Exception as error:
            self.show_error(str(error))
            return
        self.running=False
        self.replaying=False
        self.loaded_replay=False
        self.session+=1
        self.busy=True
        self.history=[]
        self.replay=Replay(self.config)
        self.apply_btn.setEnabled(False)
        self.play.setText("▶ Démarrer")
        self.status.setText("Création de la galaxie et compilation CUDA… le premier démarrage prend quelques secondes.")
        self.request.emit(self.session,"init",self.config)

    def local_lab(self):
        if self.busy:
            return
        self.pending_config=local_lab_config()
        self.set_controls(self.pending_config)
        self.view.camera.target[:]=0
        self.view.camera.distance=2.5
        self.rebuild()

    @Slot(int,str,object)
    def received(self,session,kind,payload):
        if session!=self.session:
            return
        self.busy=False
        self.apply_btn.setEnabled(True)
        if kind=="ready":
            self.config,device,frame=payload
            self.pending_config=self.config
            self.set_controls(self.config)
            self.replay=Replay(self.config)
            self.history=[]
            self.status.setText(f"Calcul : {device}  ·  {self.config.nx*self.config.ny*self.config.nz:,} voxels  ·  Renouvellement à retard, densités moyennes")
            self.add_frame(frame)
        elif kind=="frame":
            self.add_frame(payload)
            # Already-launched missions can arrive after all productive sites
            # have disappeared; zero current occupation is not absorbing alone.
        elif kind=="saved":
            self.status.setText(f"Checkpoint complet enregistré : {payload}")

    @Slot(int,str)
    def failed(self,session,message):
        if session!=self.session:
            return
        self.busy=False
        self.running=False
        self.apply_btn.setEnabled(True)
        self.play.setText("▶ Démarrer")
        self.show_error(message)

    def show_error(self,message):
        self.status.setText("Opération interrompue. Voir les détails de l'erreur.")
        box=QMessageBox(self)
        box.setWindowTitle("GalaxySpread")
        box.setText(message.splitlines()[-1])
        box.setDetailedText(message)
        box.exec()

    def add_frame(self,frame):
        self.replay.append(frame)
        self.history.append(frame.metrics)
        self.timeline.blockSignals(True)
        self.timeline.setRange(0,len(self.replay.frames)-1)
        if not self.replaying:
            self.timeline.setValue(len(self.replay.frames)-1)
        self.timeline.blockSignals(False)
        if not self.replaying:
            self.display(frame)

    def display(self,frame):
        self.current_frame=frame
        self.view.show_frame(frame,self.config)
        m=frame.metrics
        current = m.get("occupation_interpretation") == "expected productive systems"
        self.chart_choice.setItemText(1,"Terre · front de densité" if current else "Terre · colonie la plus proche")
        self.model_notice.setText("  ·  ".join(m.get("model_warnings",[])) if current else "Replay historique du modèle 0.1 ; résultats antérieurs à la correction numérique.")
        texts=(f"{frame.time_myr:.2f} Ma",human_count(m["occupied"]),
               f"{100*(1-m['occupied_fraction']):.2f} %",f"{100*m['ever_fraction']:.2f} %")
        for label,text in zip(self.metric_values,texts):
            label.setText(text)
        self.details.setText(f"Occupation : {m['occupied_fraction']*100:.3f} %  ·  Ressources : {m['resource_fraction']*100:.1f} %  ·  "
                             f"Au Soleil : {m.get('solar_occupied_fraction',0)*100:.1f} % du voxel occupé  ·  {m['step_ms']:.1f} ms/pas")
        self.chart.history=self.history
        self.chart.cursor_time=frame.time_myr
        self.chart.update()
        self.update_earth_summary(m)

    def update_earth_summary(self,m):
        if "earth_nearest_min_ly" not in m:
            self.earth_summary.setText("Ancien replay : métriques Terre non enregistrées. Recalculer pour les obtenir.")
            return
        low,high=m["earth_nearest_min_ly"],m["earth_nearest_max_ly"]
        current = m.get("earth_distance_definition") == "expected density threshold"
        name = "Front de densité" if current else "Colonie la plus proche"
        distance=("Aucune zone au-dessus du seuil" if current else "Aucune colonie") if low is None else f"{name} : {low:,.0f}–{high:,.0f} a.l."
        if current:
            distance += f" (≥ {m['earth_density_threshold_pc3']:g} colonie/pc³ attendue)"
        count=m.get("earth_local_colonies")
        density=m.get("earth_local_density_per_1000_ly3")
        if count is None:
            local="voisinage terrestre hors domaine"
        else:
            local=f"Voisinage Ø100 a.l. : {count:.3g} colonies attendues · {density:.3g} pour 1 000 a.l.³"
            if m.get("earth_local_coverage",1)<.999:
                local+=f" (volume couvert : {100*m['earth_local_coverage']:.0f} %)"
        self.earth_summary.setText(distance+"  ·  "+local)
        self.earth_summary.setToolTip(f"Résolution : {m['earth_metrics_resolution_pc']:g} pc. "
                                     +("Distance aux régions dépassant le seuil de densité attendu ; " if current else "Distance encadrée par les voxels occupés ; ")
                                     +"le comptage local suppose une densité uniforme dans chaque voxel.")

    def change_chart(self,index):
        self.chart.mode=index
        captions=["Vert : occupation actuelle · Ambre : fraction déjà visitée",
                  "Distance en a.l. · échelle logarithmique · bande : incertitude de position à la résolution des voxels",
                  "Colonies pour 1 000 a.l.³ · sphère de 100 a.l. de diamètre · estimation homogène à l'intérieur des voxels"]
        self.chart_caption.setText(captions[index])
        self.chart.update()

    def tick(self):
        if not self.running or self.busy:
            return
        if self.replaying:
            if self.timeline.value()<self.timeline.maximum():
                index=self.timeline.value()+1
                self.timeline.blockSignals(True)
                self.timeline.setValue(index)
                self.timeline.blockSignals(False)
                self.display(self.replay.frames[index])
            else:
                self.running=False
                self.play.setText("▶ Relire")
        else:
            self.busy=True
            self.request.emit(self.session,"step",self.pace.currentData())

    def toggle_play(self):
        if self.running:
            self.running=False
            self.play.setText("▶ Démarrer")
            return
        if self.busy:
            return
        if self.replaying and self.timeline.value()==self.timeline.maximum():
            self.timeline.setValue(0)
        self.running=not self.running
        self.play.setText("⏸ Pause" if self.running else "▶ Démarrer")

    def single_step(self):
        self.running=False
        self.play.setText("▶ Démarrer")
        if self.busy:
            return
        if self.replaying:
            self.timeline.setValue(min(self.timeline.maximum(),self.timeline.value()+1))
        else:
            self.busy=True
            self.request.emit(self.session,"step",1)

    def seek(self,index):
        if self.replay.frames:
            self.running=False
            self.play.setText("▶ Relire")
            self.replaying=True
            self.display(self.replay.frames[index])

    def return_live(self):
        if getattr(self,"loaded_replay",False):
            self.status.setText("Replay visuel : utiliser Nouvelle simulation pour démarrer une expérience, ou Reprendre pour charger un checkpoint.")
            return
        self.replaying=False
        if self.replay.frames:
            self.display(self.replay.frames[-1])

    def change_view(self,*args):
        self.view.mode=self.viewmode.currentIndex()
        self.view.thickness=4.0 if self.thickness.isChecked() else 1.0
        self.view.slice_limit=self.slice.value()/100
        legends=["<span style='color:#45f09b'>● Occupé</span>   ·   <span style='color:#ff269e'>● Éteint / abandonné</span>   ·   <span style='color:#7599ce'>● Jamais visité</span>   — couleur de l'état majoritaire parmi les systèmes visités",
                 "● Bleu : ressources disponibles   ● Rouge : épuisement  ·  stocks synthétiques",
                 "● Ambre : fraction estimée déjà visitée   ● Gris : jamais visité",
                 "Densité de systèmes dérivée du modèle de masse stellaire de McMillan"]
        self.legend.setText(legends[self.view.mode])
        self.view.update()

    def orient(self,index):
        self.view.camera.pitch=(0.85,1.54,0.04)[index]
        self.view.update()

    def import_config(self):
        path,_=QFileDialog.getOpenFileName(self,"Importer une configuration","","JSON (*.json)")
        if path:
            try:
                self.pending_config=Config.load(path)
                self.set_controls(self.pending_config)
                self.status.setText("Configuration importée. Nouvelle simulation pour l'appliquer.")
            except Exception as error:
                self.show_error(str(error))

    def export_config(self):
        path,_=QFileDialog.getSaveFileName(self,"Exporter la configuration","scenario.json","JSON (*.json)")
        if path:
            try:
                self.control_config().save(path)
            except Exception as error:
                self.show_error(str(error))

    def save_replay(self):
        path,_=QFileDialog.getSaveFileName(self,"Enregistrer le replay visuel","galaxie.replay.npz","Replay (*.npz)")
        if path:
            try:
                self.replay.save(path,self.history)
                self.status.setText("Replay visuel enregistré (volume réduit ; utiliser Checkpoint pour reprendre le calcul).")
            except Exception as error:
                self.show_error(str(error))

    def open_replay(self):
        path,_=QFileDialog.getOpenFileName(self,"Ouvrir un replay","","Replay (*.npz)")
        if path:
            self.load_replay(path)

    def load_replay(self,path):
        if self.busy:
            return
        try:
            replay=Replay.load(path)
            self.running=False
            self.replaying=True
            self.loaded_replay=True
            self.session+=1
            self.request.emit(self.session,"release",None)
            self.replay=replay
            self.config=replay.config
            self.pending_config=self.config
            self.set_controls(self.config)
            self.history=replay.history or [f.metrics for f in replay.frames]
            self.timeline.setRange(0,len(replay.frames)-1)
            self.timeline.setValue(len(replay.frames)-1)
            self.display(replay.frames[-1])
            self.play.setText("▶ Relire")
            self.status.setText(f"REPLAY VISUEL  ·  {len(replay.frames)} images  ·  {Path(path).name}  ·  Les statistiques proviennent de la grille entière.")
        except Exception as error:
            self.show_error(str(error))

    def demo(self):
        path=Path(__file__).parent.parent/"outputs/demo-earth.replay.npz"
        if not path.exists():
            path=Path(__file__).parent.parent/"outputs/demo.replay.npz"
        if path.exists():
            self.load_replay(path)
        else:
            self.status.setText("Générer la démo avec : python -m galaxyspread batch --demo")

    def save_checkpoint(self):
        if self.busy or self.replaying:
            self.status.setText("Revenir au direct et mettre en pause pour enregistrer un checkpoint.")
            return
        self.running=False
        self.play.setText("▶ Démarrer")
        path,_=QFileDialog.getSaveFileName(self,"Sauvegarder l'état complet","galaxie.checkpoint.npz","Checkpoint (*.npz)")
        if path:
            self.busy=True
            self.request.emit(self.session,"checkpoint",path)

    def open_checkpoint(self):
        if self.busy:
            return
        path,_=QFileDialog.getOpenFileName(self,"Reprendre un checkpoint","","Checkpoint (*.npz)")
        if path:
            self.running=False
            self.replaying=False
            self.loaded_replay=False
            self.busy=True
            self.session+=1
            self.request.emit(self.session,"restore",path)

    def about(self):
        QMessageBox.information(self,"Modèle & limites",
            "GalaxySpread 0.2 — laboratoire exploratoire\n\n"
            "Densité : disques mince/épais et bulbe de McMillan (2017). Les ressources et la fraction exploitable sont des hypothèses.\n\n"
            "Occupation : équation de renouvellement en densités moyennes, un seul budget de départs et un délai de voyage/installation. Les ressources réduisent progressivement les départs. Les visites cumulées sont une estimation par mélange local.\n\n"
            "La dispersion stellaire intervient dans le temps d'attente des rencontres ; les orbites et la rotation différentielle ne sont pas encore transportées. La connectivité sous le voxel n'est pas résolue.\n\n"
            "La maille doit résoudre le noyau physique ; les grilles galactiques usuelles restent sous-résolues pour des sauts de quelques parsecs. Pas de probabilité d'extinction individuelle ni de percolation stellaire prédite par cette fermeture moyenne.\n\n"
            "Détails, équations et références : docs/MODEL.md.")

    def closeEvent(self,event):
        self.timer.stop()
        self.running=False
        self.thread.quit()
        self.thread.wait()
        event.accept()
