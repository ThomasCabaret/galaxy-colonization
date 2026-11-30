from dataclasses import replace
import math
import numpy as np
import pytest
from numba import cuda

from galaxyspread.config import Config
from galaxyspread.engine import Engine
from galaxyspread.earth import neighbourhood_weights, distance_bounds_for_voxels, PC_TO_LY


def test_solar_sphere_integrates_uniform_density_and_all_eight_octants():
    config=Config()
    ids,volumes=neighbourhood_weights(config)
    assert len(ids)==8
    full=4/3*math.pi*(50/PC_TO_LY)**3
    np.testing.assert_allclose(volumes,full/8,rtol=1e-10)
    assert volumes.sum()==pytest.approx(full)


def test_solar_neighbourhood_outside_domain_has_no_samples():
    ids,volumes=neighbourhood_weights(replace(Config(),nx=8,ny=8,nz=8,origin_radius_pc=0))
    assert len(ids)==len(volumes)==0


@pytest.mark.skipif(not cuda.is_available(),reason="CUDA requis")
def test_gpu_distance_bounds_match_box_geometry_and_extinction_is_missing():
    c=replace(Config(),nx=32,ny=8,nz=8,cell_pc=600,origin_radius_pc=0)
    engine=Engine(c)
    state=engine.state.copy_to_host()
    state[:,0]=0
    state[:,2]=0
    state[0,0]=432  # Above the physical density threshold, independent of h.
    state[0,2]=432
    engine.state.copy_to_device(state)
    metrics=engine.metrics()
    low,high=distance_bounds_for_voxels([0],c)
    assert metrics["earth_nearest_min_ly"]==pytest.approx(low)
    assert metrics["earth_nearest_max_ly"]==pytest.approx(high)
    assert low>0
    state[:,0]=0
    engine.state.copy_to_device(state)
    metrics=engine.metrics()
    assert metrics["earth_nearest_min_ly"] is None
    assert metrics["earth_nearest_max_ly"] is None


@pytest.mark.skipif(not cuda.is_available(),reason="CUDA requis")
def test_local_density_is_a_volume_expectation_not_a_voxel_count():
    c=replace(Config(),nx=32,ny=8,nz=8,cell_pc=600,origin_radius_pc=0)
    engine=Engine(c)
    env=engine.env.copy_to_host()
    env[:,0]=1000
    engine.env.copy_to_device(env)
    state=engine.state.copy_to_host()
    state[:,0]=100
    state[:,2]=100
    engine.state.copy_to_device(state)
    m=engine.metrics()
    expected=100/c.cell_pc**3*4/3*math.pi*(50/PC_TO_LY)**3
    assert m["earth_local_colonies"]==pytest.approx(expected)
    assert m["earth_local_colonies"]<1
    assert m["earth_local_density_per_1000_ly3"]==pytest.approx(100/(c.cell_pc*PC_TO_LY)**3*1000)
    assert m["earth_local_occupied_fraction"]==pytest.approx(.1)
    assert m["earth_local_coverage"]==pytest.approx(1)
