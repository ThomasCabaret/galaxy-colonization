import math
from pathlib import Path
import numpy as np
import moderngl
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget


class VolumeView(QOpenGLWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(460, 300)
        self.yaw = -0.65
        self.pitch = 0.85
        self.distance = 2.5
        self.mode = 0
        self.exposure = 1.8
        self.thickness = 1.0
        self.slice_limit = 1.0
        self.config = None
        self.pending = None
        self.last_pos = None
        self.error = ""
        self.ctx = None
        self.texture = None

    def initializeGL(self):
        try:
            self.ctx = moderngl.create_context(require=330)
            self.program = self.ctx.program(
                vertex_shader="""#version 330
                out vec2 uv;
                void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
                uv=p; gl_Position=vec4(p*2.0-1.0,0,1); }""",
                fragment_shader=(Path(__file__).parent/"volume.glsl").read_text(encoding="utf-8"))
            self.vao = self.ctx.vertex_array(self.program, [])
            self.program["volume"] = 0
            self.renderer = self.ctx.info["GL_RENDERER"]
        except Exception as error:
            self.error = str(error)

    def show_frame(self, frame, config):
        self.pending = frame.volume
        self.config = config
        self.update()

    def paintGL(self):
        if self.ctx is not None and not self.error:
            try:
                # Qt owns the framebuffer; never render into framebuffer 0.
                self.ctx.detect_framebuffer(self.defaultFramebufferObject()).use()
                self.ctx.viewport = (0, 0, int(self.width()*self.devicePixelRatioF()), int(self.height()*self.devicePixelRatioF()))
                self.ctx.clear(0.018, 0.027, 0.046)
                if self.pending is not None:
                    data = self.pending
                    size = (data.shape[2], data.shape[1], data.shape[0])
                    if self.texture is None or self.texture.size != size:
                        if self.texture is not None:
                            self.texture.release()
                        self.texture = self.ctx.texture3d(size, 4, dtype="f2")
                        self.texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
                        self.texture.repeat_x = self.texture.repeat_y = self.texture.repeat_z = False
                    self.texture.write(data.tobytes())
                    self.pending = None
                if self.texture is not None and self.config is not None:
                    c = self.config
                    self.texture.use(0)
                    self.program["resolution"] = self.ctx.viewport[2:]
                    self.program["eye"] = (self.distance*math.cos(self.pitch)*math.cos(self.yaw),
                                           self.distance*math.cos(self.pitch)*math.sin(self.yaw),
                                           self.distance*math.sin(self.pitch))
                    self.program["box_size"] = (1, c.ny/c.nx, c.nz/c.nx*self.thickness)
                    self.program["mode"] = self.mode
                    self.program["exposure"] = self.exposure
                    self.program["density_norm"] = max(1.0, 0.05*c.cell_pc**3)
                    self.program["slice_limit"] = self.slice_limit
                    self.vao.render(moderngl.TRIANGLES, vertices=3)
            except Exception as error:
                self.error = str(error)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#8494a7"))
        painter.drawText(24, 30, "VOIE LACTÉE  /  VOLUME STELLAIRE")
        painter.drawText(24, self.height()-22, "Glisser : orbite   ·   Molette : zoom")
        if self.config:
            c = self.config
            painter.drawText(self.width()-265, self.height()-22,
                             f"{c.nx*c.cell_pc/1000:g} × {c.ny*c.cell_pc/1000:g} × {c.nz*c.cell_pc/1000:g} kpc")
            eye=np.array([self.distance*math.cos(self.pitch)*math.cos(self.yaw),
                          self.distance*math.cos(self.pitch)*math.sin(self.yaw),
                          self.distance*math.sin(self.pitch)])
            forward=-eye/np.linalg.norm(eye)
            right=np.cross(forward,np.array([0,0,1]))
            right/=np.linalg.norm(right)
            up=np.cross(right,forward)
            angle=math.radians(c.origin_angle_deg)
            scale=2/(c.nx*c.cell_pc)
            points=[("Origine",np.array([c.origin_radius_pc*math.cos(angle)*scale,
                                         c.origin_radius_pc*math.sin(angle)*scale,0]),"#f1bf78")]
            if c.nx*c.cell_pc/2>8200:
                points.append(("Soleil",np.array([8200*scale,0,0]),"#d6e7f7"))
            if self.slice_limit>=.5:
                for name,position,color in points:
                    q=position-eye
                    depth=np.dot(q,forward)
                    sx=self.width()/2+self.height()*.9*np.dot(q,right)/depth
                    sy=self.height()/2-self.height()*.9*np.dot(q,up)/depth
                    painter.setPen(QPen(QColor(color),1.2))
                    painter.drawEllipse(QPointF(sx,sy),3.5,3.5)
                    painter.drawText(QPointF(sx+8,sy-6),name)
        if self.thickness != 1:
            painter.setPen(QColor("#efb865"))
            painter.drawText(24, 53, f"Épaisseur visuelle ×{self.thickness:g}")
        if self.error:
            painter.setPen(QColor("#fa886f"))
            painter.drawText(self.rect().adjusted(30, 50, -30, -50), Qt.TextWordWrap, "Erreur de rendu : "+self.error)
        painter.end()

    def mousePressEvent(self, event):
        self.last_pos = event.position()

    def mouseMoveEvent(self, event):
        if self.last_pos is not None and event.buttons() & Qt.LeftButton:
            delta = event.position()-self.last_pos
            self.yaw -= delta.x()*0.006
            self.pitch = max(0.02, min(1.55, self.pitch+delta.y()*0.006))
            self.last_pos = event.position()
            self.update()

    def wheelEvent(self, event):
        self.distance = max(1.15, min(5.0, self.distance*math.exp(-event.angleDelta().y()/1600)))
        self.update()


class HistoryChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(135)
        self.history = []
        self.cursor_time = 0.0

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#101823"))
        left, top, width, height = 52, 24, self.width()-75, self.height()-48
        p.setPen(QColor("#293341"))
        for fraction in (0, 0.5, 1):
            y = top+height*(1-fraction)
            p.drawLine(QPointF(left,y), QPointF(left+width,y))
            p.setPen(QColor("#79889a"))
            p.drawText(8,int(y)+4,f"{100*fraction:g} %")
            p.setPen(QColor("#293341"))
        if self.history:
            end = max(self.history[-1]["time_myr"], 0.01)
            for key, color in (("ever_fraction", "#eab976"), ("occupied_fraction", "#6ce7c1")):
                path = QPainterPath()
                for i, m in enumerate(self.history):
                    x=left+width*m["time_myr"]/end
                    y=top+height*(1-m[key])
                    if i==0:
                        path.moveTo(x,y)
                    else:
                        path.lineTo(x,y)
                p.setPen(QPen(QColor(color),2))
                p.drawPath(path)
            p.setPen(QPen(QColor("#c0d0df"),1,Qt.DashLine))
            x=left+width*self.cursor_time/end
            p.drawLine(QPointF(x,top),QPointF(x,top+height))
            p.setPen(QColor("#8291a3"))
            p.drawText(left, self.height()-5,"0")
            p.drawText(left+width-100,self.height()-5,f"{end:,.2f} Ma")
        p.end()
