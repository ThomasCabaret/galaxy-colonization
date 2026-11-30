"""Camera geometry shared by the renderer and ordinary Qt annotations."""
from dataclasses import dataclass, field
import math
import numpy as np


@dataclass
class Camera:
    yaw: float = -0.65
    pitch: float = 0.85
    distance: float = 2.5
    target: np.ndarray = field(default_factory=lambda: np.zeros(3))

    def basis(self):
        offset=np.array([math.cos(self.pitch)*math.cos(self.yaw),
                         math.cos(self.pitch)*math.sin(self.yaw), math.sin(self.pitch)])
        eye=self.target+self.distance*offset
        forward=-offset
        right=np.cross(forward,[0,0,1])
        right/=np.linalg.norm(right)
        up=np.cross(right,forward)
        return eye,forward,right,up

    def zoom(self,delta):
        # Only floating-point safety guards; allow travel far inside the volume.
        self.distance=math.exp(max(-16.0,min(16.0,math.log(self.distance)-delta/1600)))

    def pan(self,dx,dy,height):
        _,_,right,up=self.basis()
        self.target+=(-dx*right+dy*up)*self.distance/(0.9*max(1,height))

    def project(self,position,width,height):
        eye,forward,right,up=self.basis()
        q=np.asarray(position)-eye
        depth=float(np.dot(q,forward))
        if depth<=max(1e-12,self.distance*1e-7):
            return None
        return (width/2+height*.9*np.dot(q,right)/depth,
                height/2-height*.9*np.dot(q,up)/depth)
