import math
from pathlib import Path
import numpy as np
import moderngl
from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget, QLabel

from .camera import Camera


class VolumeCanvas(QOpenGLWidget):
    """OpenGL only. Text is composed by normal Qt widgets in a sibling layer."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner=owner
        self.ctx=None
        self.texture=None
        self.error=""
        self.setFocusPolicy(Qt.StrongFocus)

    def initializeGL(self):
        try:
            self.ctx=moderngl.create_context(require=330)
            self.program=self.ctx.program(
                vertex_shader="""#version 330
                out vec2 uv;
                void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
                uv=p; gl_Position=vec4(p*2.0-1.0,0,1); }""",
                fragment_shader=(Path(__file__).parent/"volume.glsl").read_text(encoding="utf-8"))
            self.vao=self.ctx.vertex_array(self.program,[])
            self.program["volume"]=0
        except Exception as error:
            self.error=str(error)
            self.owner.overlay.refresh()

    def paintGL(self):
        v=self.owner
        if self.ctx is None or self.error:
            return
        try:
            self.ctx.detect_framebuffer(self.defaultFramebufferObject()).use()
            self.ctx.viewport=(0,0,int(self.width()*self.devicePixelRatioF()),int(self.height()*self.devicePixelRatioF()))
            self.ctx.enable_only(0)
            self.ctx.clear(.018,.027,.046)
            if v.pending is not None:
                data=v.pending
                size=(data.shape[2],data.shape[1],data.shape[0])
                if self.texture is None or self.texture.size!=size:
                    if self.texture is not None:
                        self.texture.release()
                    self.texture=self.ctx.texture3d(size,4,dtype="f2")
                    self.texture.filter=(moderngl.LINEAR,moderngl.LINEAR)
                    self.texture.repeat_x=self.texture.repeat_y=self.texture.repeat_z=False
                self.texture.write(data.tobytes())
                v.pending=None
            if self.texture is not None and v.config is not None:
                c=v.config
                self.texture.use(0)
                self.program["resolution"]=self.ctx.viewport[2:]
                self.program["eye"]=tuple(v.camera.basis()[0])
                self.program["target"]=tuple(v.camera.target)
                self.program["box_size"]=(1,c.ny/c.nx,c.nz/c.nx*v.thickness)
                self.program["mode"]=v.mode
                self.program["exposure"]=v.exposure
                self.program["density_norm"]=max(1e-20,.05*c.cell_pc**3)
                self.program["slice_limit"]=v.slice_limit
                self.vao.render(moderngl.TRIANGLES,vertices=3)
        except Exception as error:
            self.error=str(error)
            v.overlay.refresh()

    def mousePressEvent(self,event):
        self.owner.mousePressEvent(event)

    def mouseMoveEvent(self,event):
        self.owner.mouseMoveEvent(event)

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.owner.fullscreen_requested.emit()

    def wheelEvent(self,event):
        self.owner.wheelEvent(event)


class RenderOverlay(QWidget):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self.setObjectName("renderOverlay")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setStyleSheet("""
            QWidget#renderOverlay { background:transparent; }
            QLabel { background:rgba(7,13,22,205); color:#d2dfed;
                     padding:4px 7px; border-radius:4px; font-size:12px; }
        """)
        self.title=QLabel(self)
        self.help=QLabel("Glisser : orbite · Clic droit / Maj+glisser : déplacer · Molette : zoom · Double-clic / F11 : plein écran",self)
        self.info=QLabel(self)
        self.origin=QLabel("⊙ Origine",self)
        self.origin.setStyleSheet("color:#ffd296;")
        self.solar=QLabel("⊙ Terre / Soleil",self)
        self.failure=QLabel(self)
        self.failure.setWordWrap(True)
        for label in (self.title,self.help,self.info,self.origin,self.solar,self.failure):
            label.setTextFormat(Qt.PlainText)

    def refresh(self):
        v=self.owner
        c=v.config
        domain="VOIE LACTÉE · FENÊTRE LOCALE" if c is not None and any(c.center_pc) else "VOIE LACTÉE"
        self.title.setText(f"{domain}  ·  {v.time_myr:,.2f} Ma" + (f"  ·  Épaisseur ×{v.thickness:g}" if v.thickness!=1 else ""))
        self.title.adjustSize()
        self.title.move(16,16)
        self.help.setMaximumWidth(max(100,self.width()-32))
        self.help.adjustSize()
        self.help.move(16,max(50,self.height()-self.help.height()-12))
        self.failure.setVisible(bool(v.canvas.error))
        self.failure.setGeometry(24,80,max(100,self.width()-48),100)
        self.failure.setText("Erreur de rendu : "+v.canvas.error)
        if c is None:
            self.info.hide()
            self.origin.hide()
            self.solar.hide()
            return
        self.info.setText(f"{c.nx*c.cell_pc/1000:g} × {c.ny*c.cell_pc/1000:g} × {c.nz*c.cell_pc/1000:g} kpc"
                          f"  ·  Voxel : {c.cell_pc:g} pc  ·  Zoom ×{2.5/v.camera.distance:.2g}")
        self.info.adjustSize()
        self.info.move(16,self.title.y()+self.title.height()+6)
        self.info.show()
        angle=math.radians(c.origin_angle_deg)
        scale=2/(c.nx*c.cell_pc)
        points=[(self.origin,[c.origin_radius_pc*math.cos(angle),c.origin_radius_pc*math.sin(angle),0]),
                (self.solar,[8200,0,0])]
        for label,physical in points:
            point=(np.array(physical)-np.array(c.center_pc))*scale
            projected=v.camera.project(point,self.width(),self.height())
            valid=projected is not None and self.owner.slice_limit>=.5
            if not c.contains(physical):
                valid=False
            if valid:
                x,y=projected
                valid=0<=x<self.width() and 70<=y<self.height()-50
                if valid:
                    label.adjustSize()
                    label.move(int(min(x+6,self.width()-label.width()-8)),int(y-label.height()/2))
            label.setVisible(bool(valid))

    def resizeEvent(self,event):
        self.refresh()


class VolumeView(QWidget):
    fullscreen_requested=Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(460,300)
        self.camera=Camera()
        self.mode=0
        self.exposure=1.8
        self.thickness=1.0
        self.slice_limit=1.0
        self.config=None
        self.pending=None
        self.last_pos=None
        self.time_myr=0
        self.canvas=VolumeCanvas(self)
        self.overlay=RenderOverlay(self)

    def resizeEvent(self,event):
        self.canvas.setGeometry(self.rect())
        self.overlay.setGeometry(self.rect())
        self.overlay.raise_()

    def update(self,*args):
        super().update(*args)
        if hasattr(self,"canvas"):
            self.canvas.update()
            self.overlay.refresh()

    def show_frame(self,frame,config):
        self.pending=frame.volume
        self.config=config
        self.time_myr=frame.time_myr
        self.update()

    def focus_on(self,name):
        if name=="Galaxie" or self.config is None:
            self.camera=Camera()
        else:
            c=self.config
            a=math.radians(c.origin_angle_deg)
            p=[8200,0,0] if name=="Terre / Soleil" else [c.origin_radius_pc*math.cos(a),c.origin_radius_pc*math.sin(a),0]
            self.camera.target=(np.array(p)-np.array(c.center_pc))*2/(c.nx*c.cell_pc)
            self.camera.distance=min(self.camera.distance,.08)
        self.update()

    def mousePressEvent(self,event):
        self.last_pos=event.position()

    def mouseMoveEvent(self,event):
        if self.last_pos is None:
            return
        delta=event.position()-self.last_pos
        if event.buttons()&Qt.RightButton or (event.buttons()&Qt.LeftButton and event.modifiers()&Qt.ShiftModifier):
            self.camera.pan(delta.x(),delta.y(),self.height())
        elif event.buttons()&Qt.LeftButton:
            self.camera.yaw-=delta.x()*.006
            self.camera.pitch=max(-1.55,min(1.55,self.camera.pitch+delta.y()*.006))
        else:
            return
        self.last_pos=event.position()
        self.update()

    def wheelEvent(self,event):
        delta=event.angleDelta().y() or event.pixelDelta().y()*4
        self.camera.zoom(delta)
        self.update()
        event.accept()


CHART_MODES=("Domaine · occupation", "Terre · front de densité", "Terre · densité à 100 a.l.",
             "Fermi · absence prolongée")


class HistoryChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(135)
        self.history=[]
        self.cursor_time=0.0
        self.mode=0

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#101823"))
        left,top,width,height=64,18,max(1,self.width()-88),max(1,self.height()-45)
        history=self.history
        end=max(history[-1]["time_myr"] if history else .01,.01)
        if self.mode==0:
            series=[("ever_fraction","#eab976"),("occupied_fraction","#45f09b")]
            maximum=1.0
            ticks=[0,.5,1]
        elif self.mode==1:
            series=[("earth_nearest_max_ly","#ab8df8"),("earth_nearest_min_ly","#80b8ff")]
            maximum=max([m.get("earth_nearest_max_ly") or 0 for m in history]+[10])
            ticks=[0]+[10**n for n in range(7) if 10**n<=maximum]
        elif self.mode==3:
            series=[("fraction_uninhabited_for_horizon","#ff269e"),("fraction_no_contact_for_horizon","#80b8ff")]
            maximum=1.0
            ticks=[0,.5,1]
        else:
            series=[("earth_local_density_per_1000_ly3","#80b8ff")]
            maximum=max([m.get("earth_local_density_per_1000_ly3") or 0 for m in history]+[.001])*1.1
            ticks=[0,maximum/2,maximum]

        def vertical(value):
            fraction=math.log1p(value)/math.log1p(maximum) if self.mode==1 else value/maximum
            return top+height*(1-fraction)

        for value in ticks:
            y=vertical(value)
            p.setPen(QColor("#293341"))
            p.drawLine(QPointF(left,y),QPointF(left+width,y))
            p.setPen(QColor("#93a4b8"))
            text=f"{value*100:g} %" if self.mode in (0,3) else f"{value:.3g}"
            p.drawText(5,int(y)+4,text)
        any_data=False
        if self.mode==1:
            run=[]
            def draw_band(points):
                if not points:
                    return
                path=QPainterPath()
                path.moveTo(points[0][0],points[0][1])
                for x,low,high in points[1:]:
                    path.lineTo(x,low)
                for x,low,high in reversed(points):
                    path.lineTo(x,high)
                path.closeSubpath()
                p.fillPath(path,QColor(137,139,250,45))
            for m in history:
                low,high=m.get("earth_nearest_min_ly"),m.get("earth_nearest_max_ly")
                if low is None or high is None:
                    draw_band(run)
                    run=[]
                else:
                    run.append((left+width*m["time_myr"]/end,vertical(low),vertical(high)))
            draw_band(run)
        for key,color in series:
            path=QPainterPath()
            drawing=False
            for m in history:
                value=m.get(key)
                if value is None or not math.isfinite(value):
                    drawing=False
                    continue
                x=left+width*m["time_myr"]/end
                y=vertical(value)
                if drawing:
                    path.lineTo(x,y)
                else:
                    path.moveTo(x,y)
                drawing=True
                any_data=True
            p.setPen(QPen(QColor(color),2))
            p.drawPath(path)
        if not any_data and self.mode:
            p.setPen(QColor("#a6b5c6"))
            p.drawText(self.rect(),Qt.AlignCenter,"Métrique indisponible sur cet intervalle ou pour ce modèle")
        p.setPen(QPen(QColor("#c0d0df"),1,Qt.DashLine))
        x=left+width*self.cursor_time/end
        p.drawLine(QPointF(x,top),QPointF(x,top+height))
        p.setPen(QColor("#93a4b8"))
        p.drawText(left,self.height()-5,"0")
        p.drawText(left+width-100,self.height()-5,f"{end:,.2f} Ma")
        p.end()
