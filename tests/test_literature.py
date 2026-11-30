import pytest
from numba import cuda

from galaxyspread.literature import carroll_2019_parameters,uniform_engine,run_uniform


GPU=pytest.mark.skipif(not cuda.is_available(),reason="CUDA requis")


def test_published_snapshot_units_and_branching_threshold():
    # Section VI.1: eta=.1, Ts=125 kyr, Tc~318 kyr, Tl~210 kyr.
    p=carroll_2019_parameters(1,125000,eta=.1)
    assert p["eta"]==pytest.approx(.1)
    assert p["encounter_myr"]==pytest.approx(.318,rel=.005)
    assert p["paper_effective_launch_myr"]==pytest.approx(.21,rel=.005)
    assert p["launch_myr"]==pytest.approx(.00125)
    assert p["paper_basic_equilibrium"]==0
    assert p["paper_targeted_equilibrium"]==0
    assert p["native_equilibrium"]>.95


def test_launch_setup_uses_minimum_of_lifetime_and_encounter_time():
    p=carroll_2019_parameters(1,1e6)
    assert p["encounter_myr"]<p["lifetime_myr"]
    assert p["launch_myr"]==pytest.approx(.01*p["encounter_myr"])
    p=carroll_2019_parameters(.01,1e4)
    assert p["launch_myr"]==pytest.approx(.01*p["lifetime_myr"])


@GPU
def test_refinement_halves_actual_time_step_when_delay_is_binding():
    p=carroll_2019_parameters(.03,1e6)
    a=uniform_engine(p,p["paper_beta_per_myr"],refinement=1)
    b=uniform_engine(p,p["paper_beta_per_myr"],refinement=2)
    assert a.plan["dt_myr"]==pytest.approx(2*b.plan["dt_myr"])
    assert a.plan["substeps"]*2==b.plan["substeps"]
    assert a.plan["delay_myr"]==b.plan["delay_myr"]


@GPU
def test_actual_cuda_engine_recovers_shared_published_equilibrium():
    p=carroll_2019_parameters(1,2000)
    result=run_uniform(p,1000)
    assert result["measured_fraction"]==pytest.approx(.5,abs=1e-5)
    assert result["final_window_drift"]<1e-5
    assert result["homogeneous_spread"]<1e-5


@GPU
def test_native_closure_difference_is_not_hidden_by_rate_adapter():
    p=carroll_2019_parameters(.03,1e6)
    result=run_uniform(p,p["native_beta_per_myr"])
    assert result["measured_fraction"]==pytest.approx(p["native_equilibrium"],abs=1e-4)
    assert result["measured_fraction"]-p["paper_basic_equilibrium"]>.3
