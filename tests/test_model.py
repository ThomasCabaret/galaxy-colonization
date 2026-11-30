from dataclasses import replace
import json
import numpy as np
import pytest
from numba import cuda

from galaxyspread.config import Config
from galaxyspread.engine import Engine, Replay, LEGACY_MODEL
from galaxyspread import renewal
from galaxyspread.dispersal import shell_kernel, angular_shell, departure_rate, solver_plan, linear_front_speed
from galaxyspread.validation import homogeneous_engine, homogeneous_reference, planar_engine, front_position


GPU = pytest.mark.skipif(not cuda.is_available(),reason="CUDA requis")


def test_config_rejects_invalid_and_unknown():
    for values in ({"speed_c":1},{"nx":512.5},{"suitable_fraction":0},
                   {"lifetime_myr":-1},{"range_ly":float("nan")},{"made_up":1},
                   {"resource_seed":-1},{"resource_mean":-1},{"solver_tolerance":0},
                   {"boundary":"typo"}):
        with pytest.raises((ValueError,TypeError)):
            Config.from_dict(values)
    assert replace(Config(),nx=1024,ny=1024,nz=128,cell_pc=50).validate()


@pytest.mark.parametrize("cell",[.25,1,10,50,100,200,400])
def test_physical_budget_and_covariance_do_not_depend_on_mesh(cell):
    offsets,weights,info=shell_kernel(cell,3.0)
    assert (weights>=0).all()
    assert weights.sum()==pytest.approx(1,abs=1e-14)
    positions=offsets*cell
    np.testing.assert_allclose(weights@positions,0,atol=1e-13)
    np.testing.assert_allclose(np.einsum("i,ij,ik->jk",weights,positions,positions),
                               np.eye(3)*3,atol=1e-12)
    # beta*sum(w)-delta, rather than beta+an h-dependent extra growth rate.
    assert 7.0*weights.sum()-7.5==pytest.approx(-.5)


def test_static_connected_population_does_not_freeze():
    radius=3.0
    density=10/(4*np.pi/3*radius**3)
    assert departure_rate(density,radius,.012,0)==pytest.approx((1-np.exp(-10))/.012)
    assert departure_rate(0,radius,.012,0)==0


def test_linear_front_prediction_has_physical_speed_and_decline_limit():
    prediction=linear_front_speed(1000,.1,.011,10/3.26156378)
    assert 200 < prediction["speed_pc_myr"] < 210
    assert prediction["speed_pc_myr"] < prediction["causal_bound_pc_myr"]
    assert linear_front_speed(5,10,.01,3)["speed_pc_myr"]==0


def test_solver_accuracy_is_not_a_voxel_crossing_cfl():
    c=Config()
    assert solver_plan(c)==solver_plan(replace(c,cell_pc=50))
    plan=solver_plan(c)
    assert plan["dt_myr"] <= plan["delay_myr"]
    assert plan["substeps"]>1


def test_angular_quadrature_is_isotropic_to_degree_six():
    directions,weights=angular_shell()
    unit=directions/np.linalg.norm(directions,axis=1)[:,None]
    assert weights.sum()==pytest.approx(1)
    for axis in range(3):
        for power in (2,4,6):
            assert np.sum(weights*unit[:,axis]**power)==pytest.approx(1/(power+1))
    assert np.sum(weights*unit[:,0]**2*unit[:,1]**2)==pytest.approx(1/15)


@GPU
@pytest.mark.parametrize("radius",[3,100,200])
def test_finite_volume_scattering_conserves_the_departure_budget(radius):
    e=homogeneous_engine(radius=radius,cell=100,beta=1)
    rng=np.random.default_rng(57)
    emission=np.exp(rng.uniform(-10,10,e.count)).astype(np.float32)
    history=np.zeros(e.history_gpu.shape,np.float32)
    history[0]=history[1]=emission
    e.history_gpu.copy_to_device(history)
    renewal.clear_arrivals[e.blocks,256](e.arrivals)
    renewal.scatter_arrivals[e.blocks,256](e.history_gpu,e.arrivals,e.directions,e.angular_weights,
        8,8,8,1,1,0.0,100.0,float(radius),True)
    arrivals=e.arrivals.copy_to_host()
    assert (arrivals>=0).all()
    assert arrivals.sum()==pytest.approx(emission.sum(dtype=np.float64),rel=2e-7)


@GPU
def test_reconstruction_integrates_exponential_profiles_without_spurious_spreading():
    e=homogeneous_engine(cell=100,radius=3,beta=1)
    kappa=.01
    x=(np.arange(8)+.5-4)*100
    emission=np.broadcast_to(np.exp(kappa*x),(8,8,8)).ravel().astype(np.float32)
    history=np.zeros(e.history_gpu.shape,np.float32)
    history[0]=history[1]=emission
    e.history_gpu.copy_to_device(history)
    renewal.clear_arrivals[e.blocks,256](e.arrivals)
    renewal.scatter_arrivals[e.blocks,256](e.history_gpu,e.arrivals,e.directions,e.angular_weights,
        8,8,8,1,1,0.0,100.0,3.0,False)
    directions,weights=angular_shell()
    unit=directions/np.linalg.norm(directions,axis=1)[:,None]
    multiplier=np.sum(weights*np.exp(-kappa*3*unit[:,0]))
    expected=emission.reshape(8,8,8)*multiplier
    actual=e.arrivals.copy_to_host().reshape(8,8,8)
    np.testing.assert_allclose(actual[2:6,2:6,2:6],expected[2:6,2:6,2:6],rtol=3e-7)


@GPU
def test_no_periodic_wrap_at_open_boundaries():
    e=homogeneous_engine(cell=100,radius=3,beta=1)
    history=np.zeros(e.history_gpu.shape,np.float32)
    history[0,0]=history[1,0]=1
    e.history_gpu.copy_to_device(history)
    renewal.clear_arrivals[e.blocks,256](e.arrivals)
    renewal.scatter_arrivals[e.blocks,256](e.history_gpu,e.arrivals,e.directions,e.angular_weights,
        8,8,8,1,1,0.0,100.0,3.0,False)
    arrivals=e.arrivals.copy_to_host().reshape(8,8,8)
    assert arrivals.sum()>0
    assert (arrivals[:,:,-1]==0).all()
    assert (arrivals[:,-1,:]==0).all()
    assert (arrivals[-1,:,:]==0).all()


@GPU
def test_local_physical_window_uses_galactic_coordinates_and_is_resolved():
    c=Config.load("examples/local-resolved.json")
    c=replace(c,nx=64,ny=64,nz=64)
    e=Engine(c)
    m=e.metrics()
    assert m["solar_in_domain"]
    assert m["spatial_resolution_ok"]
    assert m["occupied"]==pytest.approx(1)
    assert m["systems"]/((64*.5)**3)==pytest.approx(.07865,rel=.3)
    assert not m["model_warnings"]
    e.require_resolved()


@GPU
def test_coarse_grid_is_rejected_when_resolution_is_required():
    e=homogeneous_engine(radius=3,cell=100,beta=1)
    with pytest.raises(ValueError,match="sous-résolu"):
        e.require_resolved()


@GPU
def test_resolved_short_jump_front_speed_converges_under_refinement():
    speeds=[]
    for cell in (.78125,.390625):
        e=planar_engine(cell)
        e.step(50)
        start=front_position(e)
        e.step(50)
        end=front_position(e)
        assert start is not None and end is not None
        speeds.append(2*(end-start))
    assert speeds[0]==pytest.approx(speeds[1],rel=.001)


@GPU
def test_zero_state_with_zero_inflight_history_is_absorbing():
    e=homogeneous_engine(initial_fraction=0)
    e.step(10)
    assert e.metrics()["occupied"]==0
    assert e.metrics()["ever_fraction"]==0


@GPU
def test_first_arrivals_respect_physical_delay_and_initial_population():
    e=homogeneous_engine(radius=10,beta=20,dt=.001,lifetime=0)
    initial=e.state.copy_to_host()
    e.step(13)  # delay .01326156 Myr
    np.testing.assert_array_equal(e.state.copy_to_host()[:,0],initial[:,0])
    e.step()
    assert e.state.copy_to_host()[0,0]>initial[0,0]


@GPU
def test_homogeneous_solution_matches_independent_delayed_ode():
    e=homogeneous_engine(radius=10,beta=20,dt=.01,lifetime=.1,depletion=.2,recovery=1)
    e.step(50)
    actual=e.state.copy_to_host()[0,:3]/[1000,1,1000]
    reference=homogeneous_reference(20,e.plan["delay_myr"],.1,.2,1,.5,subdivisions=1000)
    np.testing.assert_allclose(actual,reference,rtol=1e-4,atol=1e-6)


@GPU
def test_homogeneous_criticality_is_identical_across_meshes():
    fractions=[]
    for cell in (50,100,200):
        e=homogeneous_engine(cell=cell,radius=10,beta=5,lifetime=.1,dt=.02)
        e.step(20)
        fractions.append(e.state.copy_to_host()[0,0]/(.001*cell**3))
    np.testing.assert_allclose(fractions,[fractions[0]]*3,rtol=2e-6)
    assert fractions[0]<.01


@GPU
def test_unproductive_target_can_receive_already_launched_missions():
    e=homogeneous_engine(radius=100,beta=5,dt=.01,lifetime=.1,initial_fraction=.1)
    e.step(5)
    env=e.env.copy_to_host()
    env[:,2]=0  # No future departures, not an immigration barrier.
    e.env.copy_to_device(env)
    state=e.state.copy_to_host()
    state[:,0]=0
    e.state.copy_to_device(state)
    e.step()
    assert e.metrics()["occupied"]>0
    assert e.metrics()["ever_fraction"]>=.1-1e-6


@GPU
def test_no_resource_cutoff_or_added_starvation_death():
    e=homogeneous_engine(radius=10,beta=5,dt=.01,lifetime=0,initial_fraction=.1)
    state=e.state.copy_to_host()
    state[:,1]=.01  # Below the old artificial 5% cutoff.
    e.state.copy_to_device(state)
    renewal.clear_history[(e.history_gpu.size+255)//256,256](e.history_gpu)
    renewal.write_emissions[e.blocks,256](e.env,e.state,e.history_gpu,0)
    e.step(30)
    assert e.metrics()["occupied_fraction"]>.1


@GPU
def test_resources_and_visit_expectations_remain_bounded():
    e=homogeneous_engine(radius=10,beta=20,lifetime=.1,depletion=.1,recovery=1,dt=.02)
    previous=e.state.copy_to_host()[:,2]
    for _ in range(50):
        e.step()
        state=e.state.copy_to_host()
        assert np.isfinite(state).all()
        assert np.all((state[:,0]>=0)&(state[:,0]<=1000))
        assert np.all((state[:,1]>=0)&(state[:,1]<=1))
        assert np.all(state[:,2]>=previous-1e-5)
        assert np.all(state[:,2]>=state[:,0]-1e-5)
        previous=state[:,2].copy()


@GPU
def test_resource_contrast_preserves_mean_and_has_no_forbidden_capacity():
    c=replace(Config(),nx=16,ny=16,nz=8,origin_radius_pc=0)
    for contrast in (0,.35,.7,1):
        e=Engine(replace(c,resource_contrast=contrast))
        env=e.env.copy_to_host()
        assert np.min(env[:,2])>0
        assert np.average(env[:,2],weights=env[:,0])==pytest.approx(1,abs=2e-7)


@GPU
def test_initial_condition_is_integrated_in_physical_space():
    for cell,n in ((100,8),(50,16),(25,32)):
        c=replace(Config(),nx=n,ny=n,nz=n,cell_pc=cell,origin_radius_pc=0,initial_systems=64)
        e=Engine(c)
        state=e.state.copy_to_host()
        assert state[:,0].sum()==pytest.approx(64)
        xyz=np.indices((n,n,n)).transpose(1,2,3,0).reshape(-1,3)
        centers=(xyz+.5-n/2)*cell
        assert np.max(np.abs(centers[state[:,0]>0]))<=100


@GPU
def test_checkpoint_preserves_inflight_missions_exactly(tmp_path):
    c=replace(Config(),nx=8,ny=8,nz=8,origin_radius_pc=0,initial_systems=100)
    first=Engine(c)
    first.step(3)
    path=tmp_path/"state.npz"
    first.checkpoint(path)
    second=Engine.restore(path)
    first.step(3)
    second.step(3)
    np.testing.assert_array_equal(first.state.copy_to_host(),second.state.copy_to_host())
    np.testing.assert_array_equal(first.history_gpu.copy_to_host(),second.history_gpu.copy_to_host())
    assert first.time_myr==second.time_myr


@GPU
def test_replay_roundtrip_and_legacy_provenance(tmp_path):
    e=homogeneous_engine()
    replay=Replay(e.config,max_frames=4)
    for _ in range(12):
        replay.append(e.snapshot())
        e.step()
    assert len(replay.frames)<=4
    path=tmp_path/"replay.npz"
    replay.save(path,e.metrics_history)
    loaded=Replay.load(path)
    assert loaded.config==e.config
    np.testing.assert_array_equal(loaded.frames[-1].volume,replay.frames[-1].volume)
    assert loaded.frames[-1].metrics==replay.frames[-1].metrics
    loaded.model=LEGACY_MODEL
    loaded.save(path)
    assert Replay.load(path).model==LEGACY_MODEL
