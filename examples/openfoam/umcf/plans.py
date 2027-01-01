"""Unified UMCF + HAM official tutorial builders using Butterfly Model & butterfly_umcf.

Demonstrates the canonical cooperative Ladybug Tools + Butterfly-Next workflow:
- Air domain, buildings, ground, and meshing controls live on a standard
  ``butterfly.model.Model`` (pure Python ``ladybug_geometry``).
- Hourly meteorology lives on ``model.properties.umcf.weather`` (``BF UMCF Weather``).
- Porous solid walls and street/ground live on ``model.properties.umcf.ham.regions``
  (``BF HAM Material`` + ``BF HAM Region``).
- Grass evapotranspiration lives on ``model.properties.umcf.grass``
  (``BF UMCF Surface Props``).
- Tree canopy vegetation lives on ``model.properties.umcf.vegetation`` +
  ``Zone(role='vegetation_canopy')`` (``BF UMCF Vegetation``).
"""
import argparse
import json
from pathlib import Path
import struct

from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly.boundarycondition import WallBC
from butterfly.face import Face
from butterfly.geometry import BoundingBox3D
from butterfly.mesh import BlockMeshSettings, MeshSettings, SnappyHexMeshSettings
from butterfly.model import Model
from butterfly.solver import KEpsilon, RealizableKE, SolverSettings
from butterfly.zone import Zone
from butterfly_umcf.properties import (
    HAMCouplingSettings,
    HAMMaterialLayer,
    HAMRegionConfig,
    UMCFWeatherConfig,
)

INPUTS = Path(__file__).resolve().parent / "inputs"

TUTORIALS = (
    "streetCanyon_CFD",
    "streetCanyon_CFDHAM",
    "streetCanyon_CFDHAM_grass",
    "streetCanyon_CFDHAM_veg",
    "windAroundBuildings_CFDHAM",
    "windAroundBuildings_CFDHAM_veg",
)


def _load_stl_mesh3d(stl_path):
    """Fast O(N) binary STL loader returning a ladybug_geometry Mesh3D."""
    raw = Path(stl_path).read_bytes()
    verts = []
    vmap = {}
    faces = []
    for row in struct.iter_unpack("<12fH", raw[84:]):
        tri = []
        for j in (3, 6, 9):
            xyz = (row[j], row[j + 1], row[j + 2])
            vi = vmap.get(xyz)
            if vi is None:
                vi = len(verts)
                vmap[xyz] = vi
                verts.append(Point3D(*xyz))
            tri.append(vi)
        faces.append(tuple(tri))
    return Mesh3D(verts, faces)


def _box_polyface(x0, y0, z0, x1, y1, z1):
    """Create an axis-aligned ladybug_geometry Polyface3D box from min/max corners."""
    plane = Plane(n=Vector3D(0, 0, 1), o=Point3D(x0, y0, z0), x=Vector3D(1, 0, 0))
    return Polyface3D.from_box(x1 - x0, y1 - y0, z1 - z0, base_plane=plane)


def _box_faces(prefix, x0, y0, z0, x1, y1, z1):
    pf = _box_polyface(x0, y0, z0, x1, y1, z1)
    return [
        Face(f"{prefix}_{i}", f3d, WallBC(no_slip=True), surface_type="Building")
        for i, f3d in enumerate(pf.faces)
    ]


def plan(name, hours=1, fine=False, iterations=None):
    """Build a unified Butterfly ``Model`` (.bfjson dict) for one of the 6 official UMCF tutorials."""
    model = build_model(name, hours=hours, fine=fine, iterations=iterations)
    return model.to_dict()


def _air_settings(iterations, district=False):
    """Use the tutorial air residuals independently of the hourly iteration cap."""
    return SolverSettings(
        solver="bfUrbanHAM",
        dialect="foundation_v13",
        steady=True,
        end_time=float(iterations),
        write_interval=min(iterations, max(10.0, iterations / 5.0)),
        turbulence_model=(
            RealizableKE("atm_rough_wall", nut_max_coeff=1e7) if district
            else KEpsilon("atm_rough_wall", nut_max_coeff=1e6)
        ),
        residual_controls={"p_rgh": 1e-3, "U": 1e-4, "h": 1e-4, "w": 1e-4,
                           "k": 1e-4, "epsilon": 1e-4},
        relaxation_factors={"p_rgh": 0.5, "U": 0.4 if district else 0.7,
                            "h": 0.5 if district else 0.72, "w": 0.45 if district else 0.9,
                            "k": 0.5, "epsilon": 0.5},
        schemes_preset="robust_first_order" if district else "standard_second_order",
    )


def build_model(name, hours=1, fine=False, iterations=None):
    """Build a unified Butterfly ``Model`` for one of the 6 official UMCF tutorials."""
    if name not in TUTORIALS:
        raise KeyError("Unknown UMCF tutorial: " + str(name))

    if name.startswith("streetCanyon"):
        surfaces = (
            _box_faces("bldg_west", 50.0, 100.0, 0.0, 60.0, 150.0, 10.0)
            + _box_faces("bldg_east", 70.0, 100.0, 0.0, 80.0, 150.0, 10.0)
        )
        mesh_settings = MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(
                min_point=Point3D(0.0, 0.0, 0.0),
                max_point=Point3D(230.0, 250.0, 60.0),
                cell_size=5.0,
            ),
        )
        iters = 1000 if iterations is None else iterations
        model = Model(
            identifier=name,
            surfaces=surfaces,
            mesh_settings=mesh_settings,
            solver_settings=_air_settings(iters),
            study_type="umcf",
        )
        umcf = model.properties.umcf
        umcf.solver_module = "bfUrbanHAM"
        umcf.weather = UMCFWeatherConfig(wind_speed=5.0, wind_dir=270.0)

        ham_regions = []
        if "HAM" in name:
            umcf.humidity_reference_patch = "auto"
            brick_wall = HAMMaterialLayer(
                zone="brick", model="Hamstad5Brick", thickness=0.09, n_layers=10,
                density=1600.0, capacity=1000.0, conductivity=0.682,
            )
            leeward = HAMRegionConfig(
                name="leeward",
                materials=[brick_wall],
                bbox=((59.91, 100.0, 0.0), (60.0, 150.0, 10.0)),
                albedo=0.4,
                emissivity=0.9,
                indoor_temp_k=293.15,
            )
            windward = HAMRegionConfig(
                name="windward",
                materials=[brick_wall],
                bbox=((70.0, 100.0, 0.0), (70.09, 150.0, 10.0)),
                albedo=0.4,
                emissivity=0.9,
                indoor_temp_k=293.15,
            )
            street_bbox = ((60.0, 100.0, -2.0), (70.0, 150.0, 0.0))
            if name.endswith("_grass"):
                soil_all = HAMMaterialLayer(
                    zone="soil", model="Soil", thickness=2.0, n_layers=16,
                    density=1150.0, capacity=650.0, conductivity=1.5,
                )
                street = HAMRegionConfig(
                    name="street",
                    materials=[soil_all],
                    bbox=street_bbox,
                    albedo=0.15,
                    emissivity=0.9,
                )
                # Cooperative UMCF GrassProperties (BF UMCF Surface Props)
                umcf.grass.add_feature("street_grass", ["street"], height=0.1, leaf_area_index=2.0)
            else:
                brick_top = HAMMaterialLayer(
                    zone="brick", model="Hamstad5Brick", thickness=0.10, n_layers=10,
                    density=1600.0, capacity=1000.0, conductivity=0.682,
                )
                soil_sub = HAMMaterialLayer(
                    zone="soil", model="Soil", thickness=1.90, n_layers=12,
                    density=1150.0, capacity=650.0, conductivity=1.5,
                )
                street = HAMRegionConfig(
                    name="street",
                    materials=[brick_top, soil_sub],
                    bbox=street_bbox,
                    albedo=0.4,
                    emissivity=0.9,
                )
            ham_regions = [street, leeward, windward]
            umcf.multi_region = True

        if name.endswith("_veg"):
            # Cooperative UMCF Vegetation (BF UMCF Vegetation)
            canopy_pf = _box_polyface(64.0, 120.0, 4.0, 66.0, 130.0, 8.0)
            veg_zone = Zone(
                identifier="trees",
                role="vegetation_canopy",
                faces=canopy_pf.faces,
                bounding_box=BoundingBox3D(Point3D(64.0, 120.0, 4.0), Point3D(66.0, 130.0, 8.0)),
            )
            veg_zone.properties.umcf.zone_kind = "vegetation"
            veg_zone.properties.umcf.leaf_area_density = 1.0
            model.add_zone(veg_zone)
            umcf.vegetation.kc = 0.5
            umcf.vegetation.add_feature(
                "trees", ["trees"], height=4.0, leaf_area_index=4.0, leaf_area_density=1.0
            )
            umcf.multi_region = True

        umcf.ham = HAMCouplingSettings(
            hours=hours,
            iterations=iters,
            max_solid_step=30.0,
            mesh_mode="block_mesh",
            fine_grid=fine,
            roughness_z0=0.03,
            regions=ham_regions,
        )
        return model

    # Urban district tutorials (windAroundBuildings_CFDHAM / _veg)
    bldg_mesh = _load_stl_mesh3d(INPUTS / "buildings_refined.stl")
    ground_mesh = _load_stl_mesh3d(INPUTS / "ground_refined.stl")
    f_bldgs = Face(
        "buildings", bldg_mesh, WallBC(no_slip=True), surface_type="Building", refinement_level=(2, 2)
    )
    f_ground = Face(
        "ground", ground_mesh, WallBC(no_slip=True, roughness_z0=0.05), surface_type="Ground"
    )
    mesh_settings = MeshSettings(
        backend="snappyHexMesh",
        block_mesh=BlockMeshSettings(
            min_point=Point3D(-115.0, -120.0, 0.0),
            max_point=Point3D(365.0, 300.0, 150.0),
            cell_size=15.0,
        ),
        snappy_hex_mesh=SnappyHexMeshSettings(location_in_mesh=Point3D(1.0, 1.0, 1.0)),
    )
    iters = 2000 if iterations is None else iterations
    model = Model(
        identifier=name,
        surfaces=[f_bldgs, f_ground],
        mesh_settings=mesh_settings,
        solver_settings=_air_settings(iters, district=True),
        study_type="umcf",
    )
    umcf = model.properties.umcf
    umcf.solver_module = "bfUrbanHAM"
    umcf.multi_region = True
    umcf.humidity_reference_patch = "auto"
    umcf.weather = UMCFWeatherConfig(wind_speed=5.0, wind_dir=270.0)

    b_l1 = HAMMaterialLayer(
        zone="buildings_layer1", model="Hamstad5Brick", thickness=0.10, n_layers=10,
        expansion_ratio=1.2, density=1600.0, capacity=1000.0, conductivity=0.682,
    )
    b_l2 = HAMMaterialLayer(
        zone="buildings_layer2", model="Hamstad5Insulation", thickness=0.08, n_layers=4,
        expansion_ratio=1.0, density=73.9, capacity=1000.0, conductivity=0.034,
    )
    g_l1 = HAMMaterialLayer(
        zone="ground_layer1", model="HamstadConcrete", thickness=0.10, n_layers=6,
        expansion_ratio=1.2, density=1980.0, capacity=820.0, conductivity=1.35,
    )
    g_l2 = HAMMaterialLayer(
        zone="ground_layer2", model="Soil", thickness=1.90, n_layers=14,
        expansion_ratio=1.2, density=1150.0, capacity=650.0, conductivity=1.5,
    )
    buildings_reg = HAMRegionConfig(
        name="buildings",
        materials=[b_l1, b_l2],
        albedo=0.3,
        emissivity=0.9,
        indoor_temp_k=295.15,
    )
    ground_reg = HAMRegionConfig(
        name="ground",
        materials=[g_l1, g_l2],
        albedo=0.3,
        emissivity=0.9,
    )

    if name.endswith("_veg"):
        tree_mesh = _load_stl_mesh3d(INPUTS / "trees.stl")
        veg_zone = Zone(
            identifier="trees",
            role="vegetation_canopy",
            bounding_box=BoundingBox3D(tree_mesh.min, tree_mesh.max),
            user_data={"canopy_mesh": tree_mesh.to_dict()},
        )
        veg_zone.properties.umcf.zone_kind = "vegetation"
        veg_zone.properties.umcf.leaf_area_density = 1.0
        model.add_zone(veg_zone)
        umcf.vegetation.kc = 0.5
        umcf.vegetation.add_feature(
            "trees", ["trees"], height=6.0, leaf_area_index=6.0, leaf_area_density=1.0
        )

    umcf.ham = HAMCouplingSettings(
        hours=hours,
        iterations=iters,
        max_solid_step=100.0,
        pressure_outlets=True,
        mesh_mode="snappy_hex_mesh",
        fine_grid=fine,
        roughness_z0=0.05,
        regions=[buildings_reg, ground_reg],
    )
    return model


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Write a unified UMCF + HAM tutorial Model (.bfjson).")
    cli.add_argument("name", choices=TUTORIALS)
    cli.add_argument("output")
    cli.add_argument("--hours", type=int, default=1)
    cli.add_argument("--iterations", type=int, help="Maximum air iterations per weather hour.")
    cli.add_argument("--fine", action="store_true")
    args = cli.parse_args()
    if args.iterations is not None and args.iterations < 1:
        cli.error("--iterations must be positive")
    Path(args.output).write_text(
        json.dumps(plan(args.name, args.hours, args.fine, args.iterations), indent=2) + "\n",
        encoding="utf-8",
    )
