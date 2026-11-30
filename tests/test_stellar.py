from dataclasses import replace
import math
import numpy as np
import pytest

from galaxyspread.stellar.config import StellarConfig
from galaxyspread.stellar.world import StellarWorld
from galaxyspread.stellar.engine import StellarEngine,EMPTY,IMMATURE,PRODUCTIVE,DORMANT
from galaxyspread.stellar.flight import intercept_time,feasible_intercepts


def small_world(points,velocities=None,**changes):
    positions=np.asarray(points,dtype=float)
    n=len(positions)
    c=replace(StellarConfig(),target_count=n,box_pc=(40.,40.,40.),motion="static",
              boundary="isolated",suitable_fraction=1,initial_mode="count",initial_systems=1,
              speed_c=1/306601.394,range_ly=2*3.26156378,launch_interval_yr=100000,
              lifetime_myr=0,render_cells=8,center_x_pc=0)
    c=replace(c,**changes)
    velocity=np.zeros_like(positions) if velocities is None else np.asarray(velocities,float)
    world=StellarWorld(positions,velocity,np.array(c.box_size),np.zeros(n,np.int16),np.ones(n))
    return c,world


def test_stellar_config_roundtrip_and_rejects_bad_modules(tmp_path):
    c=StellarConfig()
    p=tmp_path/"case.json"
    c.save(p)
    assert StellarConfig.load(p)==c
    for values in ({"motion":"magic"},{"launch_interval_yr":0},{"reserve_targets":1},
                   {"type_fractions":[.5]},{"allowed_types":[2]},{"target_count":3.5}):
        with pytest.raises((TypeError,ValueError)):
            StellarConfig.from_dict(values)


def test_intercept_solution_and_equal_speed_limits():
    assert intercept_time(1,0,0,0,0,0,1)==pytest.approx(1)
    assert intercept_time(1,0,0,-2,0,0,1)==pytest.approx(1/3)
    assert intercept_time(1,0,0,-1,0,0,1)==pytest.approx(.5)
    assert math.isinf(intercept_time(1,0,0,2,0,0,1))
    assert math.isinf(intercept_time(1,0,0,0,2,0,1))


def test_periodic_interception_considers_another_image_when_needed():
    p=np.array([[0.,0,0],[1.,0,0]])
    v=np.array([[0.,0,0],[2.,0,0]])
    ids,durations=feasible_intercepts(p,v,np.array([1]),0,0,np.array([10.,10,10]),True,1.,3.)
    assert ids.tolist()==[1]
    assert durations[0]==pytest.approx(3)


def test_no_arrival_or_relay_before_physical_flight_and_clock():
    c,w=small_world([[0,0,0],[1.5,0,0],[3,0,0]])
    e=StellarEngine(c,w,[0])
    e.advance(1.59)
    assert e.status.tolist()==[PRODUCTIVE,EMPTY,EMPTY]
    assert e.pending.tolist()==[0,1,0]
    e.advance(1.61)
    assert e.status[1]==PRODUCTIVE
    e.advance(3.19)
    assert e.status[2]==EMPTY
    e.advance(3.21)
    assert e.status[2]==PRODUCTIVE


def test_launched_mission_survives_parent_death():
    c,w=small_world([[0,0,0],[1.5,0,0]],lifetime_myr=.2,lifetime_law="fixed")
    e=StellarEngine(c,w,[0])
    e.advance(.3)
    assert not np.any(e.status)
    assert len(e.missions)==1
    e.advance(1.61)
    assert e.status[1]==PRODUCTIVE


@pytest.mark.parametrize("reserve,launches",[(True,1),(False,2)])
def test_destination_reservations_control_duplicate_missions(reserve,launches):
    c,w=small_world([[-.1,0,0],[.1,0,0],[0,0,0]],reserve_targets=reserve)
    e=StellarEngine(c,w,[0,1])
    e.advance(.15)
    assert e.pending[2]==launches
    assert e.counters["launches"]==launches
    e.advance(.21)
    assert e.status[2]==PRODUCTIVE
    assert e.counters["redundant_arrivals"]==launches-1


def test_noncolonizing_settlements_remain_inhabited_and_stop_branching():
    c,w=small_world([[0,0,0],[1,0,0],[2,0,0]],range_ly=1.1*3.26156378,colonizing_probability=0)
    e=StellarEngine(c,w,[0])
    e.advance(10)
    assert e.status.tolist()==[PRODUCTIVE,DORMANT,EMPTY]
    assert e.last_settlement[1]>=0 and e.last_settlement[2]<0


def test_resource_budget_limits_launches_without_blocking_immigration():
    c,w=small_world([[0,0,0],[.5,0,0],[1,0,0]],launch_cost=.6)
    w.efficiency[1:]=0
    e=StellarEngine(c,w,[0])
    e.advance(10)
    assert e.counters["launches"]==1
    assert e.status[1]==PRODUCTIVE
    assert e.status[2]==EMPTY
    assert e.stock[0]==pytest.approx(.4)


def test_an_incoming_star_outside_current_range_can_be_intercepted():
    c,w=small_world([[0,0,0],[2,0,0]],[[0,0,0],[-.5,0,0]],
                    motion="ballistic",range_ly=1.5*3.26156378)
    e=StellarEngine(c,w,[0])
    e.advance(.11)
    assert e.pending[1]==1
    mission=next(iter(e.missions.values()))
    assert mission["arrival"]==pytest.approx(1.4)


@pytest.mark.parametrize("targeting",["nearest_intercept","random"])
def test_immortal_static_spread_exactly_reaches_its_connected_component(targeting):
    c,w=small_world([[0,0,0],[.9,0,0],[1.8,0,0],[10,0,0],[10.9,0,0]],
                    range_ly=1.0*3.26156378,targeting=targeting)
    e=StellarEngine(c,w,[0])
    e.advance(20)
    assert (e.last_settlement>=0).tolist()==[True,True,True,False,False]


def test_empty_state_without_missions_is_absorbing():
    c,w=small_world([[0,0,0],[1,0,0]])
    e=StellarEngine(c,w,[])
    e.advance(100)
    assert e.occupied_count==0 and not e.missions


def test_render_and_output_mesh_do_not_change_physics_or_random_streams():
    c=replace(StellarConfig(),target_count=50,box_pc=(10,10,10),suitable_fraction=1,
              stellar_speed_kms=.01,speed_c=.0001,range_ly=5,launch_interval_yr=100,
              lifetime_myr=.01,initial_fraction=.1,encounter_check_yr=100,render_cells=8)
    a=StellarEngine(c)
    b=StellarEngine(replace(c,render_cells=16,dt_myr=.001))
    a.advance(.05)
    for t in (.007,.013,.027,.039,.05):
        b.advance(t)
        b.snapshot()
    np.testing.assert_array_equal(a.status,b.status)
    np.testing.assert_array_equal(a.last_settlement,b.last_settlement)
    assert a.counters==b.counters
    assert a.missions==b.missions


def test_checkpoint_continuation_preserves_events_and_random_streams(tmp_path):
    c=replace(StellarConfig(),target_count=80,box_pc=(10,10,10),suitable_fraction=1,
              stellar_speed_kms=.01,speed_c=.0001,range_ly=5,launch_interval_yr=100,
              lifetime_myr=.01,initial_fraction=.1,encounter_check_yr=100,render_cells=8)
    a=StellarEngine(c)
    a.advance(.007)
    path=tmp_path/"stars.npz"
    a.checkpoint(path)
    b=StellarEngine.restore(path)
    a.advance(.05); b.advance(.05)
    for name in a._arrays:
        np.testing.assert_array_equal(getattr(a,name),getattr(b,name))
    assert a.counters==b.counters and a.missions==b.missions
    assert a.occupation_integral()==b.occupation_integral()


def test_target_categories_allow_a_nonpreferred_founder():
    c,w=small_world([[0,0,0],[.5,0,0],[1,0,0]],
                    type_labels=("G","K"),type_fractions=(.5,.5),allowed_types=(1,),initial_group=0)
    w.groups[:]=[0,0,1]
    e=StellarEngine(c,w,[0])
    e.advance(3)
    assert e.status.tolist()==[PRODUCTIVE,EMPTY,PRODUCTIVE]
    m=e.metrics()
    assert m["occupied"]==2 and m["suitable"]==1 and m["occupied_fraction"]==1


def test_immature_colony_can_die_before_becoming_productive():
    c,w=small_world([[0,0,0],[1,0,0]],maturation_yr=500000,lifetime_myr=.2,lifetime_law="fixed")
    e=StellarEngine(c,w,[0])
    assert e.status[0]==IMMATURE
    e.advance(10)
    assert not e.status.any() and not e.missions
    assert e.counters["launches"]==0


def test_resource_recovery_schedules_its_exact_threshold():
    c,w=small_world([[0,0,0],[.5,0,0],[1,0,0]],launch_cost=.6,recovery_myr=1)
    w.efficiency[1:]=0
    e=StellarEngine(c,w,[0])
    # First launch at .1 leaves .4. Recovery reaches .6 at .1+log(1.5).
    threshold=.1+math.log(1.5)
    e.advance(threshold-1e-8)
    assert e.counters["launches"]==1
    e.advance(threshold+1e-8)
    assert e.counters["launches"]==2


def test_failed_arrival_releases_the_target_and_wakes_a_ready_source():
    c,w=small_world([[0,0,0],[1,0,0]],mission_success=0)
    e=StellarEngine(c,w,[0])
    e.advance(1.11)
    assert e.counters["failed_missions"]==1
    assert e.counters["launches"]==2 and e.pending[1]==1
    assert e.status[1]==EMPTY


def test_evidence_window_is_censored_until_fully_observed():
    c,w=small_world([[0,0,0],[10,0,0]],lifetime_myr=.2,lifetime_law="fixed",evidence_horizon_myr=1)
    e=StellarEngine(c,w,[0])
    assert e.metrics()["fraction_no_contact_for_horizon"] is None
    e.advance(1.01)
    # Founder has not been visited for a Myr but died less than a Myr ago.
    assert e.metrics()["fraction_no_contact_for_horizon"]==1
    assert e.metrics()["fraction_uninhabited_for_horizon"]==.5
    e.advance(1.21)
    assert e.metrics()["fraction_uninhabited_for_horizon"]==1


def test_scenario_replay_and_checkpoint_dispatch(tmp_path):
    from galaxyspread.scenarios import load_config,config_from_dict,make_engine,restore_engine,display_config
    from galaxyspread.engine import Replay
    c=replace(StellarConfig(),target_count=40,render_cells=8)
    p=tmp_path/"case.json"; c.save(p)
    assert load_config(p)==c
    with pytest.raises(ValueError):
        config_from_dict({"backend":"unknown"})
    e=make_engine(c); e.step()
    r=Replay(c); r.append(e.snapshot())
    p=tmp_path/"replay.npz"; r.save(p,e.metrics_history)
    loaded=Replay.load(p)
    assert loaded.config==c and loaded.model==e.model_version
    np.testing.assert_array_equal(loaded.frames[0].volume,r.frames[0].volume)
    assert display_config(c).nx==8
    p=tmp_path/"checkpoint.npz"; e.checkpoint(p)
    assert isinstance(restore_engine(p),StellarEngine)


def test_broad_phase_index_agrees_with_brute_force_for_moving_targets():
    c=replace(StellarConfig(),target_count=200,box_pc=(10,10,10),suitable_fraction=1,
              stellar_speed_kms=10,speed_c=.00001,range_ly=2,render_cells=8,initial_fraction=0)
    e=StellarEngine(c)
    # Stale spatial index, slow spacecraft and non-nearest periodic images.
    e.advance(.7)
    for source in (0,25,119):
        broad=e.radius+(e.vmax+np.linalg.norm(e.world.velocities[source]))*e.max_flight+e.vmax*(e.time_myr-e.index_time)
        candidates=e._query(e.world.at(e.time_myr,source,True),broad*(1+1e-12))
        args=(e.world.positions,e.world.velocities)
        tail=(source,e.time_myr,e.world.box,True,e.speed,e.max_flight)
        ids,times=feasible_intercepts(*args,candidates[candidates!=source],*tail)
        reference,ref_times=feasible_intercepts(*args,np.delete(np.arange(e.count),source),*tail)
        np.testing.assert_array_equal(ids,reference)
        np.testing.assert_allclose(times,ref_times,atol=1e-12)
