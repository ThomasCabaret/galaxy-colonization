from pathlib import Path
import numpy as np
import pytest
import moderngl

from galaxyspread.camera import Camera


def test_zoom_goes_inside_the_old_limit_and_pan_preserves_projection():
    camera=Camera()
    camera.zoom(120*80)
    assert camera.distance<.01
    camera.target=np.array([.32,0,0])
    np.testing.assert_allclose(camera.project(camera.target,1000,600),[500,300],atol=1e-9)
    original=camera.target.copy()
    camera.pan(100,20,600)
    assert not np.array_equal(camera.target,original)
    np.testing.assert_allclose(camera.project(camera.target,1000,600),[500,300],atol=1e-9)
    for _ in range(300):
        camera.zoom(120*100)
    assert np.isfinite(camera.basis()[0]).all()
    assert camera.distance>0


def test_render_palette_distinguishes_abandoned_active_and_unvisited():
    try:
        ctx=moderngl.create_standalone_context(require=330)
    except Exception as error:
        pytest.skip(f"OpenGL indisponible : {error}")
    try:
        program=ctx.program(vertex_shader="""#version 330
        out vec2 uv;
        void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);uv=p;gl_Position=vec4(p*2-1,0,1);}""",
                            fragment_shader=(Path(__file__).parents[1]/"galaxyspread/volume.glsl").read_text())
        vao=ctx.vertex_array(program,[])
        target=ctx.simple_framebuffer((16,16),components=4,dtype="f4")
        texture=ctx.texture3d((2,2,2),4,dtype="f4")
        program["volume"]=0
        program["resolution"]=(16,16)
        program["eye"]=(0,-2,2)
        program["target"]=(0,0,0)
        program["box_size"]=(1,1,1)
        program["mode"]=0
        program["exposure"]=1.8
        program["density_norm"]=1000
        program["slice_limit"]=1
        colours=[]
        for active,ever in ((.9,1),(.1,1),(0,0)):
            data=np.tile([np.log1p(1000),active,1,ever],(8,1)).astype("f4")
            texture.write(data.tobytes())
            texture.use(0)
            target.use()
            ctx.viewport=(0,0,16,16)
            vao.render(moderngl.TRIANGLES,vertices=3)
            rgb=np.frombuffer(target.read(components=4,dtype="f4"),np.float32).reshape(16,16,4)[8,8,:3]
            colours.append(rgb)
        living,dead,unvisited=colours
        assert living[1]>living[0] and living[1]>living[2]
        assert dead[0]>dead[1] and dead[2]>dead[1]
        assert unvisited[2]>unvisited[1]>unvisited[0]
        assert np.linalg.norm(living-dead)>.5
    finally:
        ctx.release()
