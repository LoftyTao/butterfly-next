# coding: utf-8
"""Unit tests for OpenFOAM v13 foamMultiRun multi-region models in butterfly-core."""
import ast
import io
import os
import pytest
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.dictutil import dict_to_object
from butterfly.solver import (
    MESHING_STRATEGIES,
    REGION_SOLVERS,
    SUPPORTED_SOLVERS,
    VALID_SOLVERS,
    MultiRegionSettings,
    RegionSpec,
    SolidMaterial,
    SolverSettings,
)


def test_solid_material_defaults_validation_and_roundtrip():
    mat = SolidMaterial('custom_concrete')
    assert mat.identifier == 'custom_concrete'
    assert mat.density == 2200.0
    assert mat.specific_heat == 900.0
    assert mat.thermal_conductivity == 1.5
    assert mat.mol_weight == 50.0
    assert mat.emissivity == 0.9

    d = mat.to_dict()
    assert d == {
        'type': 'SolidMaterial',
        'identifier': 'custom_concrete',
        'density': 2200.0,
        'specific_heat': 900.0,
        'thermal_conductivity': 1.5,
        'mol_weight': 50.0,
        'emissivity': 0.9,
    }
    assert SolidMaterial.from_dict(d) == mat
    assert dict_to_object(d) == mat
    assert mat.duplicate() == mat
    assert 'custom_concrete' in mat.ToString()

    # Lockable check
    mat.lock()
    with pytest.raises(AttributeError):
        mat.density = 2400.0
    copy = mat.duplicate()
    copy.density = 2400.0
    assert copy.density == 2400.0
    assert copy != mat

    # Validation errors
    with pytest.raises(ValueError):
        SolidMaterial('1bad-name')
    with pytest.raises(ValueError):
        SolidMaterial('ok', density=0.0)
    with pytest.raises(ValueError):
        SolidMaterial('ok', specific_heat=-10.0)
    with pytest.raises(ValueError):
        SolidMaterial('ok', thermal_conductivity=0.0)
    with pytest.raises(ValueError):
        SolidMaterial('ok', mol_weight=0.0)
    with pytest.raises(ValueError):
        SolidMaterial('ok', emissivity=1.1)
    with pytest.raises(ValueError):
        SolidMaterial('ok', emissivity=-0.01)


@pytest.mark.parametrize(
    'preset_name',
    ['concrete', 'asphalt', 'brick', 'soil', 'insulation', 'wood', 'steel'],
)
def test_solid_material_presets(preset_name):
    factory = getattr(SolidMaterial, preset_name)
    mat = factory()
    assert isinstance(mat, SolidMaterial)
    assert mat.identifier == preset_name
    assert mat.density > 0.0
    assert mat.specific_heat > 0.0
    assert mat.thermal_conductivity > 0.0
    assert mat.mol_weight > 0.0
    assert 0.0 <= mat.emissivity <= 1.0
    assert SolidMaterial.from_dict(mat.to_dict()) == mat

    custom = factory('my_' + preset_name)
    assert custom.identifier == 'my_' + preset_name
    assert custom.density == mat.density


def test_region_spec_mixed_steady_transient_and_options():
    # Fluid region inheriting global steady
    air = RegionSpec(name='air', solver='fluid')
    assert air.name == 'air'
    assert air.solver == 'fluid'
    assert air.steady is None
    assert air.solid_material is None
    assert air.initial_temperature_k == 293.15
    assert air.cell_zone_box is None
    assert air.outer_temperature_k is None
    assert air.surface_heat_flux_w_m2 is None
    assert air.thickness_layers == ()
    assert air.kappa_layers == ()
    assert RegionSpec.from_dict(air.to_dict()) == air

    # Solid region with explicit steady=False (OF13 mixed steady/transient),
    # cell_zone_box, outer_temperature_k, surface_heat_flux_w_m2, and thin-wall layers
    ground = RegionSpec(
        name='ground_solid',
        solver='solid',
        steady=False,
        solid_material=SolidMaterial.soil(),
        initial_temperature_k=288.15,
        cell_zone_box=(Point3D(-10, -10, -2), Point3D(10, 10, 0)),
        outer_temperature_k=285.15,
        surface_heat_flux_w_m2=-45.5,
        thickness_layers=[0.02, 0.05],
        kappa_layers=[0.04, 1.5],
    )
    assert ground.steady is False
    assert ground.cell_zone_box == ((-10.0, -10.0, -2.0), (10.0, 10.0, 0.0))
    d = ground.to_dict()
    assert d['type'] == 'RegionSpec'
    assert d['cell_zone_box'] == [[-10.0, -10.0, -2.0], [10.0, 10.0, 0.0]]
    assert d['thickness_layers'] == [0.02, 0.05]
    assert d['kappa_layers'] == [0.04, 1.5]
    assert d['surface_heat_flux_w_m2'] == -45.5
    assert RegionSpec.from_dict(d) == ground
    assert dict_to_object(d) == ground
    assert ground.duplicate() == ground
    assert 'ground_solid' in ground.ToString()

    # All valid region solvers
    for r_solver in REGION_SOLVERS:
        r = RegionSpec('reg_' + r_solver, r_solver, steady=True)
        assert r.solver == r_solver
        assert r.steady is True


def test_region_spec_validation_errors():
    with pytest.raises(ValueError):
        RegionSpec('1bad', 'fluid')
    with pytest.raises(ValueError):
        RegionSpec('air', 'invalidSolver')
    with pytest.raises(TypeError):
        RegionSpec('air', 'fluid', steady='yes')
    with pytest.raises(TypeError):
        RegionSpec('wall', 'solid', solid_material={'identifier': 'x'})
    with pytest.raises(ValueError):
        RegionSpec('air', 'fluid', initial_temperature_k=0.0)
    with pytest.raises(ValueError):
        RegionSpec('wall', 'solid', outer_temperature_k=-5.0)
    with pytest.raises(ValueError):
        RegionSpec('wall', 'solid', cell_zone_box=((10, 0, 0), (5, 10, 10)))
    with pytest.raises(ValueError):
        RegionSpec('wall', 'solid', cell_zone_box=((0, 0), (1, 1)))
    with pytest.raises(ValueError):
        RegionSpec('wall', 'solid', thickness_layers=[0.01, 0.02], kappa_layers=[0.5])
    with pytest.raises(ValueError):
        RegionSpec('wall', 'solid', thickness_layers=[0.0], kappa_layers=[0.5])
    with pytest.raises(ValueError):
        RegionSpec('wall', 'solid', thickness_layers=[0.01], kappa_layers=[-0.5])


def test_multi_region_settings_and_solver_settings_integration():
    air = RegionSpec('air', 'fluid', steady=True)
    ground = RegionSpec(
        'ground_solid',
        'solid',
        steady=False,
        solid_material=SolidMaterial.asphalt(),
        cell_zone_box=((0.0, 0.0, -1.0), (20.0, 20.0, 0.0)),
    )
    wall = RegionSpec(
        'wall_solid',
        'solid',
        steady=None,
        solid_material=SolidMaterial.brick(),
    )

    mr = MultiRegionSettings(
        regions=[air, ground, wall],
        n_outer_correctors=3,
        n_energy_correctors=2,
        meshing_strategy='snappyCellZones',
    )
    assert len(mr) == 3
    assert mr.region_names == ('air', 'ground_solid', 'wall_solid')
    assert len(mr.fluid_regions) == 1
    assert len(mr.solid_regions) == 2
    assert mr.get_region('ground_solid') == ground
    assert list(mr) == [air, ground, wall]
    assert MultiRegionSettings.from_dict(mr.to_dict()) == mr
    assert dict_to_object(mr.to_dict()) == mr
    assert mr.duplicate() == mr
    assert 'snappyCellZones' in mr.ToString()

    with pytest.raises(KeyError):
        mr.get_region('nonexistent')

    for strat in MESHING_STRATEGIES:
        m_strat = MultiRegionSettings([air, ground], meshing_strategy=strat)
        assert m_strat.meshing_strategy == strat

    # Validation errors
    with pytest.raises(ValueError):
        MultiRegionSettings([air])  # < 2 regions
    with pytest.raises(ValueError):
        MultiRegionSettings([air, RegionSpec('air', 'solid')])  # duplicate name
    with pytest.raises(ValueError):
        MultiRegionSettings([air, ground], n_outer_correctors=0)
    with pytest.raises(ValueError):
        MultiRegionSettings([air, ground], n_energy_correctors=0)
    with pytest.raises(ValueError):
        MultiRegionSettings([air, ground], meshing_strategy='unknownStrategy')

    # SolverSettings backward compatibility
    assert 'foamMultiRun' in SUPPORTED_SOLVERS
    assert 'foamMultiRun' in VALID_SOLVERS
    default_ss = SolverSettings()
    assert default_ss.multi_region is None
    default_dict = default_ss.to_dict()
    assert 'multi_region' not in default_dict
    assert SolverSettings.from_dict(default_dict).multi_region is None
    explicit_none = dict(default_dict)
    explicit_none['multi_region'] = None
    assert SolverSettings.from_dict(explicit_none).multi_region is None

    # SolverSettings with foamMultiRun + multi_region
    mr_ss = SolverSettings(
        solver='foamMultiRun',
        dialect='foundation_v13',
        steady=False,
        end_time=3600.0,
        delta_t=10.0,
        multi_region=mr,
    )
    assert mr_ss.solver == 'foamMultiRun'
    assert mr_ss.multi_region == mr
    mr_ss_dict = mr_ss.to_dict()
    assert 'multi_region' in mr_ss_dict
    rebuilt = SolverSettings.from_dict(mr_ss_dict)
    assert rebuilt == mr_ss
    assert rebuilt.multi_region == mr
    assert mr_ss.duplicate() == mr_ss

    with pytest.raises(TypeError):
        SolverSettings(multi_region={'type': 'MultiRegionSettings'})


def test_solver_module_ironpython27_syntax_compatibility():
    """Verify butterfly/solver.py contains no Python 3-only syntax (f-strings, annotations, pathlib)."""
    solver_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'butterfly',
        'solver.py',
    )
    with io.open(solver_path, 'r', encoding='utf-8') as fp:
        source = fp.read()
    tree = ast.parse(source, filename=solver_path)

    for node in ast.walk(tree):
        assert not isinstance(node, ast.JoinedStr), 'f-string found in butterfly/solver.py'
        assert not isinstance(node, ast.AnnAssign), 'variable type annotation found in butterfly/solver.py'
        if isinstance(node, ast.FunctionDef):
            assert node.returns is None, 'return annotation found on {}'.format(node.name)
            for arg in node.args.args:
                assert arg.annotation is None, 'arg annotation found on {}'.format(node.name)
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name != 'pathlib'
        if isinstance(node, ast.ImportFrom):
            assert node.module != 'pathlib'
