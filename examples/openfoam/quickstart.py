"""Generate small Carbonfly, single-region UMCF and Honeybee inputs for the README."""
import json
from pathlib import Path

from honeybee.model import Model as HBModel
from honeybee.room import Room as HBRoom
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model
from butterfly.solver import KEpsilon, SolverSettings
from butterfly.surface import BoundarySurface


def _box(size, inlet, outlet, wall_temperature):
    """Set opposing x faces to supply and exhaust, keeping the floor identifiable."""
    surfaces = []
    for i, face in enumerate(Polyface3D.from_box(*size).faces):
        if face.normal.x < -0.5:
            name, bc, kind = "supply", inlet, "Inlet"
        elif face.normal.x > 0.5:
            name, bc, kind = "exhaust", outlet, "Outlet"
        elif face.normal.z < -0.5:
            name, bc, kind = "floor", WallBC(temperature_k=wall_temperature), "Floor"
        else:
            name, bc, kind = f"wall_{i}", WallBC(temperature_k=wall_temperature), "Wall"
        surfaces.append(BoundarySurface(name, face, bc, surface_type=kind))
    mesh = MeshSettings(backend="blockMesh", block_mesh=BlockMeshSettings(
        (0, 0, 0), size, cell_size=0.5))
    return surfaces, mesh


def classroom():
    """Unoccupied ventilated room with 500 ppm supply air."""
    surfaces, mesh = _box(
        (5, 4, 3),
        VelocityInletBC((0.5, 0, 0), temperature_k=295.15, co2_ppm=500),
        PressureOutletBC(0, temperature_k=295.15, co2_ppm=500),
        295.15,
    )
    model = Model("classroom", surfaces=surfaces, mesh_settings=mesh, study_type="indoor")
    cf = model.properties.carbonfly
    cf.simulation_mode = "steady"
    cf.ambient_co2_ppm = 500
    cf.ambient_temperature_k = 295.15
    cf.radiation.enabled = False
    cf.end_time = cf.write_interval = 500
    return model


def water_channel():
    """Short OF13 smoke case with a water surface and no vegetation."""
    surfaces, mesh = _box(
        (10, 4, 4),
        VelocityInletBC((5, 0, 0), temperature_k=300, humidity_ratio=0.0075),
        PressureOutletBC(0, temperature_k=300, humidity_ratio=0.0075),
        295,
    )
    model = Model(
        "umcf_demo", surfaces=surfaces, mesh_settings=mesh, study_type="umcf",
        solver_settings=SolverSettings(
            solver="urbanMicroclimate", steady=True, turbulence_model=KEpsilon(),
            end_time=300, write_interval=60,
            relaxation_factors={
                "p_rgh": 0.2, "U": 0.35, "h": 0.4, "w": 0.45, "k": 0.7, "epsilon": 0.5,
            },
        ),
    )
    umcf = model.properties.umcf
    umcf.initial_humidity_ratio = 0.0075
    umcf.water_surface.add_surface(
        "pond", ["floor"], temperature=295, depth=0.5, humidity_ratio=0.009)
    return model


if __name__ == "__main__":
    output = Path("runs")
    output.mkdir(exist_ok=True)
    print(classroom().to_bfjson(str(output)))
    print(water_channel().to_bfjson(str(output)))
    office = HBModel("office", rooms=[HBRoom.from_box("Office", 5, 4, 3)])
    print(office.to_hbjson(name="office", folder=str(output)))
    (output / "irradiance.json").write_text(json.dumps({"Office_Top": 300}), encoding="utf-8")
