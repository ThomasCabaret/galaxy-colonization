from dataclasses import replace
import json
import numpy as np
import pytest
from numba import cuda

from galaxyspread.config import Config
from galaxyspread.engine import Engine, Replay


@pytest.fixture
def engine():
    if not cuda.is_available():
        pytest.skip("Tests du moteur : CUDA requis")
    c=replace(Config(),nx=8,ny=8,nz=8,origin_radius_pc=0,lifetime_myr=0,
              depletion_myr=0,recovery_myr=0,resource_contrast=0,spiral_contrast=0)
    e=Engine(c)
    env=np.zeros((e.count,5),np.float32)
    env[:,0]=100
    env[:,1]=1000
    env[:,2]=1
    env[:,3]=0.1
    env[:,4]=0.02
    state=np.zeros((e.count,4),np.float32)
    state[:,1]=1
    state[:,3]=-1
    e.env.copy_to_device(env)
    e.state.copy_to_device(state)
    return e


def seed(engine,index,count=10,ever=None):
    state=engine.state.copy_to_host()
    state[index]=[count,1,count if ever is None else ever,0]
    engine.state.copy_to_device(state)


def test_config_rejects_invalid_and_unknown():
    for values in ({"speed_c":1},{"nx":512.5},{"suitable_fraction":0},
                   {"lifetime_myr":-1},{"range_ly":float("nan")},{"made_up":1}):
        with pytest.raises((ValueError,TypeError)):
            Config.from_dict(values)


def test_empty_universe_is_absorbing(engine):
    engine.step(20)
    assert engine.metrics()["occupied"]==0
    assert engine.metrics()["ever_fraction"]==0


def test_relay_has_finite_speed_and_no_periodic_wrap(engine):
    seed(engine,0,100)
    engine.step(10)
    a=engine.state.copy_to_host()[:,0].reshape(8,8,8)
    # At t=.1 only the first face neighbours can have been seeded. Those
    # neighbours must wait until at least t=.11 before emitting in turn.
    z,y,x=np.nonzero(a)
    assert np.max(x+y+z)<=1
    assert a[0,0,-1]==0
    engine.step(20)
    assert (engine.state.copy_to_host()[:,0]>0).sum()>1


def test_extinction_does_not_erase_visit_history(engine):
    state=engine.state.copy_to_host()
    state[:,0]=100
    state[:,2]=100
    state[:,3]=0
    engine.state.copy_to_device(state)
    engine.config=replace(engine.config,lifetime_myr=1e-6)
    engine.step()
    m=engine.metrics()
    assert m["occupied"]==0
    assert m["ever_fraction"]==1


def test_recolonization_preserves_ever_fraction(engine):
    state=engine.state.copy_to_host()
    state[:,2]=100
    engine.state.copy_to_device(state)
    seed(engine,engine.origin_index,100,100)
    engine.step(30)
    m=engine.metrics()
    assert m["occupied_patches"]>1
    assert m["ever_fraction"]==1


def test_resources_and_counts_remain_bounded(engine):
    state=engine.state.copy_to_host()
    state[:,0]=100
    state[:,2]=100
    state[:,3]=0
    engine.state.copy_to_device(state)
    engine.config=replace(engine.config,depletion_myr=.1,recovery_myr=0,lifetime_myr=.15)
    prior=state[:,2]
    for _ in range(30):
        engine.step()
        state=engine.state.copy_to_host()
        assert np.isfinite(state).all()
        assert np.all((state[:,0]>=0)&(state[:,0]<=100))
        assert np.all((state[:,1]>=0)&(state[:,1]<=1))
        assert np.all(state[:,2]>=prior-1e-5)
        assert np.all(state[:,2]>=state[:,0]-1e-5)
        prior=state[:,2].copy()
    assert state[:,1].mean()<.5


def test_short_lived_parents_do_not_reproduce_for_the_whole_step(engine):
    # birth rate ln(2)/.002 = 347/Myr, death rate 1000/Myr.
    # With a .01 Myr step an uncorrected tau leap creates >3 offspring
    # per parent after it has died, spuriously turning decline into growth.
    env=engine.env.copy_to_host()
    env[:,4]=.002
    engine.env.copy_to_device(env)
    state=engine.state.copy_to_host()
    state[:,0]=10
    state[:,2]=10
    state[:,3]=1000  # isolate local reproduction from boundary transport
    engine.state.copy_to_device(state)
    engine.config=replace(engine.config,lifetime_myr=.001)
    engine.step()
    assert engine.metrics()["occupied"]<engine.count*5
    engine.step(30)
    assert engine.metrics()["occupied"]==0


def test_checkpoint_continuation_is_exact(tmp_path):
    c=replace(Config(),nx=8,ny=8,nz=8,origin_radius_pc=0,initial_systems=100)
    first=Engine(c)
    first.step(10)
    path=tmp_path/"state.npz"
    first.checkpoint(path)
    second=Engine.restore(path)
    first.step(10)
    second.step(10)
    np.testing.assert_array_equal(first.state.copy_to_host(),second.state.copy_to_host())
    assert first.time_myr==second.time_myr


def test_replay_roundtrip_and_bounded_recording(engine,tmp_path):
    replay=Replay(engine.config,max_frames=4)
    for _ in range(12):
        replay.append(engine.snapshot())
        engine.step()
    assert len(replay.frames)<=4
    path=tmp_path/"replay.npz"
    replay.save(path,engine.metrics_history)
    loaded=Replay.load(path)
    assert loaded.config==engine.config
    np.testing.assert_array_equal(loaded.frames[-1].volume,replay.frames[-1].volume)
    assert loaded.frames[-1].metrics==replay.frames[-1].metrics
