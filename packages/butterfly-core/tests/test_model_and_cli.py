# coding: utf-8
"""Tests for Butterfly Model, bfjson round-trip, watertightness, Honeybee translation, and CLI."""
import json
import pytest
from click.testing import CliRunner
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from honeybee.model import Model as HBModel
from honeybee.room import Room as HBRoom
from honeybee.shade import Shade as HBShade

from butterfly.boundarycondition import OpeningBC, WallBC
from butterfly.cli import main as cli_main
from butterfly.mesh import MeshSettings, WindTunnelBuilder
from butterfly.model import Model
from butterfly.probe import PostProcessSettings, ProbeCloud
from butterfly.refinement import RefinementRegion
from butterfly.solver import OutdoorWindRecipe
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone


def _make_closed_box_surfaces(w=4.0, d=3.0, h=3.0):
    p000 = Point3D(0, 0, 0)
    p100 = Point3D(w, 0, 0)
    p110 = Point3D(w, d, 0)
    p010 = Point3D(0, d, 0)
    p001 = Point3D(0, 0, h)
    p101 = Point3D(w, 0, h)
    p111 = Point3D(w, d, h)
    p011 = Point3D(0, d, h)
    return [
        BoundarySurface('floor', Face3D([p000, p010, p110, p100]), WallBC(), surface_type='Floor'),
        BoundarySurface('ceiling', Face3D([p001, p101, p111, p011]), WallBC(), surface_type='Roof'),
        BoundarySurface('south', Face3D([p000, p100, p101, p001]), WallBC(), surface_type='Wall'),
        BoundarySurface('north', Face3D([p110, p010, p011, p111]), WallBC(), surface_type='Wall'),
        BoundarySurface('west', Face3D([p010, p000, p001, p011]), WallBC(), surface_type='Wall'),
        BoundarySurface('east', Face3D([p100, p110, p111, p101]), WallBC(), surface_type='Wall'),
    ]


def test_model_bfjson_roundtrip_and_watertightness(tmp_path):
    surfs = _make_closed_box_surfaces(5.0, 4.0, 3.0)
    wt = WindTunnelBuilder(surfs, wind_speed=5.0, wind_direction_deg=270.0).build_rectangular_domain()
    model = Model(
        identifier='Urban_Case_01',
        surfaces=surfs,
        zones=[Zone('Bldg_Zone', role='solid_building', location_point=(2.5, 2.0, 1.5))],
        refinement_regions=[RefinementRegion.from_box('Near_Wake', (-5, -5, 0), (20, 10, 5), level=2)],
        mesh_settings=MeshSettings(block_mesh=wt['block_mesh']),
        solver_settings=OutdoorWindRecipe().to_solver_settings(),
        post_process=PostProcessSettings(
            probe_clouds=[ProbeCloud.from_points('Ped_Line', [(10, 2, 1.5), (15, 2, 1.5)])]
        ),
        study_type='outdoor',
        units='Meters',
        display_name='Urban Case 01',
    )

    assert model.check_all() == []
    diag = model.check_watertightness()
    assert diag['is_watertight'] is True
    assert diag['n_open_edges'] == 0

    # Open surface fails watertightness
    open_model = Model('Open_Box', surfaces=surfs[:-1])
    open_diag = open_model.check_watertightness()
    assert open_diag['is_watertight'] is False
    assert open_diag['n_open_edges'] > 0

    # Round-trip to .bfjson
    bfjson_path = model.to_bfjson(str(tmp_path))
    reloaded = Model.from_bfjson(bfjson_path)
    assert reloaded.identifier == model.identifier
    assert len(reloaded.surfaces) == 6
    assert len(reloaded.zones) == 1
    assert len(reloaded.refinement_regions) == 1
    assert len(reloaded.post_process.probe_clouds) == 1
    assert reloaded.to_dict() == model.to_dict()

    # STL export
    stl = model.to_stl_string()
    assert 'solid floor' in stl
    assert 'endsolid east' in stl

    # Unit conversion
    m_mm = model.duplicate()
    m_mm.convert_to_units('Millimeters')
    assert m_mm.units == 'Millimeters'
    assert m_mm.bounding_box.dx == pytest.approx(5000.0)


def test_model_from_honeybee_indoor_and_outdoor():
    # Create a Honeybee model in FEET with hyphens/dots in IDs, operable aperture, and context shade
    room = HBRoom.from_box('Office-Room.1', width=20.0, depth=15.0, height=10.0)
    room.faces[1].apertures_by_ratio(0.4)
    room.faces[1].apertures[0].is_operable = True
    shade = HBShade('Context-Bldg', Face3D.from_rectangle(10.0, 10.0))
    hb_model = HBModel('HB-Building-Test', [room], orphaned_shades=[shade], units='Feet', tolerance=0.01)

    # Indoor translation normalized to SI meters
    bf_in = Model.from_honeybee(hb_model, mode='indoor')
    assert bf_in.units == 'Meters'
    assert bf_in.study_type == 'indoor'
    assert bf_in.check_all() == []
    assert len(bf_in.zones) == 1
    assert bf_in.zones[0].location_point.x == pytest.approx(10.0 * 0.3048, rel=1e-4)

    # Operable aperture mapped to OpeningBC & wall punched so total area preserved
    opening_surfs = [s for s in bf_in.surfaces if isinstance(s.boundary_condition, OpeningBC)]
    assert len(opening_surfs) == 1
    wall_with_ap = [
        s for s in bf_in.surfaces
        if s.user_data and s.user_data.get('hb_identifier') == room.faces[1].identifier
    ][0]
    full_wall_area_m2 = room.faces[1].area * (0.3048 ** 2)
    assert wall_with_ap.area + opening_surfs[0].area == pytest.approx(full_wall_area_m2, rel=1e-3)

    # Outdoor translation extracts exterior envelope + context shade
    bf_out = Model.from_honeybee(hb_model, mode='outdoor')
    assert bf_out.units == 'Meters'
    assert bf_out.study_type == 'outdoor'
    context_surfs = [s for s in bf_out.surfaces if s.surface_type == 'Context']
    assert len(context_surfs) == 1


def test_cli_commands(tmp_path):
    runner = CliRunner()

    # --version
    res_ver = runner.invoke(cli_main, ['--version'])
    assert res_ver.exit_code == 0
    assert '0.1.0' in res_ver.output

    # info
    res_info = runner.invoke(cli_main, ['info'])
    assert res_info.exit_code == 0
    info_data = json.loads(res_info.output)
    assert info_data['version'] == '0.1.0'
    assert info_data['config']['wsl_distro'] == 'Ubuntu-24.04'

    # validate valid bfjson
    model = Model('CLI_Box', surfaces=_make_closed_box_surfaces())
    bf_path = model.to_bfjson(str(tmp_path))
    res_val = runner.invoke(cli_main, ['validate', bf_path])
    assert res_val.exit_code == 0
    val_data = json.loads(res_val.output)
    assert val_data['valid'] is True
    assert val_data['geometry_diagnostics']['is_watertight'] is True

    # translate from-hbjson
    room = HBRoom.from_box('CLI_Room', 6.0, 5.0, 3.0)
    hb_model = HBModel('CLI_HB', [room], units='Meters')
    hb_path = hb_model.to_hbjson('cli_hb', folder=str(tmp_path))
    out_bf = tmp_path / 'translated.bfjson'
    res_tr = runner.invoke(
        cli_main,
        ['translate', 'from-hbjson', hb_path, '--mode', 'indoor', '-f', str(out_bf)],
    )
    assert res_tr.exit_code == 0
    translated = Model.from_bfjson(str(out_bf))
    assert translated.units == 'Meters'
    assert len(translated.surfaces) == 6
