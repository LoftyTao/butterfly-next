# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure or directly solve an OpenFOAM v13 foamMultiRun conjugate heat
transfer (CHT) case.
_
Duplicates the input Butterfly Model immutably, combines the fluid region
(fluid, urbanMicroclimate, or multicomponentFluid) with one or more solid
RegionSpec objects from "BF Solid Region" into MultiRegionSettings, and
configures SolverSettings for steady or transient multi-region coupling.
-

    Args:
        _model: Base Butterfly Model representing the fluid domain.
        _solid_regions: List of Butterfly RegionSpec objects from
            "BF Solid Region".
        _fluid_name_: Optional text name for the fluid region.
            (Default: "air").
        _fluid_solver_: Optional text selecting the OpenFOAM v13 fluid region
            solver. Choose from:
            * fluid (default)
            * urbanMicroclimate
            * multicomponentFluid
        _fluid_box_: Optional Rhino Brep, Mesh, or Box defining the fluid
            cellZone box (converted to SI metres). Defaults to the _model
            surface bounding box in SI metres.
        _init_temp_c_: Optional number for initial fluid temperature in degrees
            Celsius. (Default: 22.0 C).
        _steady_: Boolean to select steady-state SIMPLE coupling (True) or
            transient PIMPLE coupling (False). (Default: True).
        _end_time_: Optional number for maximum iterations (steady) or physical
            seconds (transient). (Default: 50.0 steady, 10.0 transient).
        _delta_t_: Optional positive number for time step size. (Default: 1.0
            steady, 0.5 s transient).
        _n_outer_: Optional positive integer for global PIMPLE nOuterCorrectors
            (1 = SIMPLE/PISO, >1 = PIMPLE). (Default: 1 steady, 2 transient).
        _n_energy_: Optional positive integer for global PIMPLE
            nEnergyCorrectors. (Default: 1).
        _folder_: Optional parent case directory on this computer. Use a
            separate folder for each model or study.
        _write_: Optional boolean. Leave blank to follow run_; set True to
            write files without solving, or False to disable both writing and
            solving regardless of run_.
        run_: Set to True (or 1) to run with the interactive TUI monitor, or 2
            to run silently in the background. Leave False (or 0) to remain
            idle. Solving includes writing and meshing.
        linear_tolerance_: Optional positive absolute matrix tolerance in both
            the air and solid regions.
        residual_: Optional steady stopping target for velocity and energy.
            Leave empty for a fixed run length.
        turbulence_residual_: Optional steady target for the turbulence fields.
            Defaults to residual_ when steady stopping is enabled.

    Returns:
        report: Check here to see a report of the foamMultiRun CHT run.
        model: Duplicated Butterfly Model configured with MultiRegionSettings
            and solver="foamMultiRun".
        case_dir: Path to the written OpenFOAM case directory, or None before
            writing.
        solution: Completed ButterflySolution object for "BF Run PostProcess"
            _case_dir (select target region via region_). Empty when idle,
            write-only, stopped, or failed.
"""

ghenv.Component.Name = 'BF MultiRegion Recipe'
ghenv.Component.NickName = 'MultiRegion'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

try:
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.mesh import Mesh3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.geometry import BoundingBox3D
    from butterfly.solver import MultiRegionSettings, RegionSpec
    from butterfly.typing import clean_identifier
    from butterfly.units import conversion_factor_to_meters
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        format_success_report,
        format_waiting_report,
    )
    from butterfly_grasshopper.openfoamrun import run_recipe
    from butterfly_grasshopper.rhinoutil import coerce_geometry
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import conversion_to_meters
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
    from ladybug_rhino.togeometry import to_face3d, to_mesh3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


_FLUID_SOLVER_MAP = {
    'fluid': 'fluid',
    'urbanmicroclimate': 'urbanMicroclimate',
    'umcf': 'urbanMicroclimate',
    'multicomponentfluid': 'multicomponentFluid',
    'multicomponent': 'multicomponentFluid',
}


def _extract_bbox_si(geo_item, scale):
    """Extract an axis-aligned ((xmin, ymin, zmin), (xmax, ymax, zmax)) box in SI meters."""
    geo_val = coerce_geometry(geo_item)
    if isinstance(geo_val, BoundingBox3D):
        mn = (geo_val.min_point.x, geo_val.min_point.y, geo_val.min_point.z)
        mx = (geo_val.max_point.x, geo_val.max_point.y, geo_val.max_point.z)
    elif isinstance(geo_val, (Mesh3D, Face3D)) or (
        hasattr(geo_val, 'min') and hasattr(geo_val, 'max')
        and hasattr(geo_val.min, 'x') and hasattr(geo_val.max, 'x')
    ):
        mn = (geo_val.min.x, geo_val.min.y, geo_val.min.z)
        mx = (geo_val.max.x, geo_val.max.y, geo_val.max.z)
    elif hasattr(geo_val, 'GetBoundingBox'):
        rbox = geo_val.GetBoundingBox(True)
        mn = (float(rbox.Min.X), float(rbox.Min.Y), float(rbox.Min.Z))
        mx = (float(rbox.Max.X), float(rbox.Max.Y), float(rbox.Max.Z))
    elif (
        isinstance(geo_val, (list, tuple))
        and len(geo_val) == 2
        and isinstance(geo_val[0], (list, tuple))
        and isinstance(geo_val[1], (list, tuple))
        and len(geo_val[0]) == 3
        and len(geo_val[1]) == 3
    ):
        mn = (float(geo_val[0][0]), float(geo_val[0][1]), float(geo_val[0][2]))
        mx = (float(geo_val[1][0]), float(geo_val[1][1]), float(geo_val[1][2]))
    else:
        try:
            m3d = to_mesh3d(geo_val)
            mn = (m3d.min.x, m3d.min.y, m3d.min.z)
            mx = (m3d.max.x, m3d.max.y, m3d.max.z)
        except Exception:
            faces = to_face3d(geo_val)
            pts = []
            for f in faces:
                pts.extend(f.vertices)
            bb = BoundingBox3D.from_points(pts)
            mn = (bb.min_point.x, bb.min_point.y, bb.min_point.z)
            mx = (bb.max_point.x, bb.max_point.y, bb.max_point.z)

    min_xyz = (float(mn[0]) * scale, float(mn[1]) * scale, float(mn[2]) * scale)
    max_xyz = (float(mx[0]) * scale, float(mx[1]) * scale, float(mx[2]) * scale)
    return (min_xyz, max_xyz)


model = case_dir = solution = None

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF MultiRegion Recipe',
        ['_model', '_solid_regions'],
        'Connect a Butterfly Model to _model and one or more RegionSpec objects from BF Solid Region to _solid_regions.',
    ))
else:
    raw_solids = (
        list(_solid_regions)
        if isinstance(_solid_regions, (list, tuple))
        else [_solid_regions]
    )
    solid_regs = []
    for item in raw_solids:
        if item is None:
            continue
        if not isinstance(item, RegionSpec):
            raise TypeError(
                'Every element in _solid_regions must be a Butterfly RegionSpec. Got {}.'.format(
                    type(item)
                )
            )
        solid_regs.append(item.duplicate())

    if not solid_regs:
        raise ValueError(
            '_solid_regions must contain at least one RegionSpec from BF Solid Region.'
        )

    model = _model.duplicate()

    fname_in = globals().get('_fluid_name_')
    fluid_name = (
        clean_identifier(str(fname_in).strip())
        if (fname_in is not None and str(fname_in).strip())
        else 'air'
    )

    fsolver_in = globals().get('_fluid_solver_')
    if fsolver_in is None or not str(fsolver_in).strip():
        fluid_solver = 'fluid'
    else:
        key = str(fsolver_in).strip().lower()
        fluid_solver = _FLUID_SOLVER_MAP.get(key)
        if fluid_solver is None:
            raise ValueError(
                'Invalid _fluid_solver_ {!r}. Choose from: fluid, urbanMicroclimate, multicomponentFluid.'.format(
                    fsolver_in
                )
            )

    fbox_in = globals().get('_fluid_box_')
    if fbox_in is not None:
        conv = float(conversion_to_meters())
        scale = conv if conv > 0.0 else 1.0
        fluid_box = _extract_bbox_si(fbox_in, scale)
    else:
        bb = model.bounding_box
        if bb is not None:
            model_scale = float(conversion_factor_to_meters(model.units))
            fluid_box = (
                (
                    bb.min_point.x * model_scale,
                    bb.min_point.y * model_scale,
                    bb.min_point.z * model_scale,
                ),
                (
                    bb.max_point.x * model_scale,
                    bb.max_point.y * model_scale,
                    bb.max_point.z * model_scale,
                ),
            )
        else:
            fluid_box = None

    init_t_in = globals().get('_init_temp_c_')
    init_temp_k = (float(init_t_in) + 273.15) if init_t_in is not None else 295.15

    steady_in = globals().get('_steady_')
    steady = True if steady_in is None else bool(steady_in)

    end_t_in = globals().get('_end_time_')
    dt_in = globals().get('_delta_t_')
    n_outer_in = globals().get('_n_outer_')
    n_energy_in = globals().get('_n_energy_')

    end_time = float(end_t_in) if end_t_in is not None else (50.0 if steady else 10.0)
    delta_t = float(dt_in) if dt_in is not None else (1.0 if steady else 0.5)
    n_outer = int(n_outer_in) if n_outer_in is not None else (1 if steady else 2)
    n_energy = int(n_energy_in) if n_energy_in is not None else 1
    write_interval = min(end_time, max(delta_t, end_time / 5.0))

    fluid_reg = RegionSpec(
        name=fluid_name,
        solver=fluid_solver,
        steady=steady,
        initial_temperature_k=init_temp_k,
        cell_zone_box=fluid_box,
    )

    mr_settings = MultiRegionSettings(
        regions=[fluid_reg] + solid_regs,
        n_outer_correctors=n_outer,
        n_energy_correctors=n_energy,
    )

    ss = model.solver_settings
    ss.solver = 'foamMultiRun'
    ss.steady = steady
    ss.end_time = end_time
    ss.delta_t = delta_t
    ss.write_interval = write_interval
    ss.multi_region = mr_settings
    if globals().get('linear_tolerance_') is not None:
        ss.linear_tolerance = linear_tolerance_
    target = globals().get('residual_')
    turb_target = globals().get('turbulence_residual_')
    if turb_target is not None and target is None:
        raise ValueError('Connect residual_ before setting turbulence_residual_.')
    if target is not None:
        if not steady:
            raise ValueError('residual_ is for steady runs only.')
        controls = {'U': target, 'h': target}
        if ss.turbulence_model.regime == 'RAS':
            turb_target = target if turb_target is None else turb_target
            if ss.turbulence_model.model_name == 'SpalartAllmaras':
                controls['nuTilda'] = turb_target
            else:
                controls['k'] = turb_target
                field = 'omega' if ss.turbulence_model.model_name == 'kOmegaSST' else 'epsilon'
                controls[field] = turb_target
        fluid_reg.residual_controls = controls
        for solid_reg in solid_regs:
            solid_reg.residual_controls = {'e': target}

    if fluid_solver == 'urbanMicroclimate':
        model.study_type = 'umcf'

    reg_desc = ', '.join(
        '{} ({})'.format(r.name, r.solver) for r in mr_settings.regions
    )
    summary_lines = [
        'Model: {} | solver="foamMultiRun" | mode={}'.format(
            model.identifier, 'steady' if steady else 'transient'
        ),
        'Regions ({}): {}'.format(len(mr_settings.regions), reg_desc),
        'Time controls: endTime={}, deltaT={}, writeInterval={}'.format(
            end_time, delta_t, write_interval
        ),
        'PIMPLE coupling: nOuterCorrectors={}, nEnergyCorrectors={}'.format(
            n_outer, n_energy
        ),
    ]
    if fluid_solver == 'urbanMicroclimate':
        summary_lines.append('Study type updated to "umcf" for urbanMicroclimate fluid region.')

    print(format_success_report('BF MultiRegion Recipe', summary_lines))
    case_dir, solution = run_recipe(
        ghenv.Component, give_warning, model, globals().get('_folder_'),
        globals().get('_write_'), globals().get('run_'),
    )
