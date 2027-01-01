# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure or directly solve steady outdoor Atmospheric Boundary Layer (ABL)
wind simulations.
_
Uses RealizableKE with atmospheric rough-wall treatment by default (COST 732 /
AIJ best practice), optional potentialFoam initialization, and OpenFOAM
Foundation v13 or ESI dialect selection. When model_ is connected, unset wind
inputs inherit from the existing tunnel or "BF Wind Rose"; explicit inputs must
agree with that source. With bare buildings, wind inputs drive the automatic
rectangular domain.
-

    Args:
        _wind_speed_: Optional number for reference wind speed Uref in m/s at
            _ref_height_. (Default: 5.0 m/s).
        _wind_dir_: Optional number for meteorological wind-from direction in
            degrees clockwise from North (0 = North, 90 = East, 180 = South,
            270 = West). (Default: 270.0 deg).
        _ref_height_: Optional number for reference height Zref in metres.
            (Default: 10.0 m).
        _z0_: Optional number for terrain aerodynamic roughness length z0 in
            metres. (Default: 0.1 m).
        turbulence_: Optional Butterfly TurbulenceModel from
            "BF Turbulence Model".
            (Default: RealizableKE(wall_treatment="atm_rough_wall")).
        _end_time_: Optional number for maximum steady SIMPLE iteration count.
            (Default: 1000).
        _potential_init_: Boolean to initialize the velocity field with
            potentialFoam before steady solving. (Default: True).
        _dialect_: Optional text selecting the OpenFOAM syntax dialect. Choose
            from:
            * foundation_v13 (default)
            * foundation_v12
            * esi_v2412
            * esi_v2406
        _n_procs_: Optional positive integer number of MPI processors.
            (Default: 1).
        model_: Optional Butterfly Model containing an ABL tunnel, a
            "BF Wind Rose" model, or bare wall-only buildings in metres for an
            automatic rectangular snappyHexMesh domain. Leave _wind_dir_ empty
            for a wind rose.
        _folder_: Optional parent case directory on this computer. Use a
            separate folder for each model or study.
        _write_: Optional boolean. Leave blank to follow run_; set True to
            write files without solving, or False to disable both writing and
            solving regardless of run_.
        run_: Set to True (or 1) to run with the interactive TUI monitor, or 2
            to run silently in the background. Leave False (or 0) to remain
            idle. Solving includes writing and meshing.
        momentum_relaxation_: Optional velocity equation under-relaxation
            from 0.01 to 1.0. (Default: 0.7).

    Returns:
        report: Check here to see a report of the outdoor wind run.
        solver_settings: Configured Butterfly SolverSettings object for
            "BF Model" solver_settings_ (solver, turbulence, dialect, and
            iteration controls only; does not configure wind-tunnel geometry
            or ABL boundary conditions).
        recipe: Underlying OutdoorWindRecipe wind-environment source (Uref,
            wind_dir, Zref, z0). Wire to "BF Wind Tunnel" wind_ or
            "BF Wind Rose" wind_ when model_ is disconnected.
        model: Independent duplicate outdoor Butterfly Model with the recipe
            applied (when model_ is connected).
        case_dir: Path to the written OpenFOAM case or wind-study directory, or
            None before writing.
        solution: Completed ButterflySolution or wind study for
            "BF Run PostProcess" _case_dir. Empty when idle, write-only,
            stopped, or failed.
"""

ghenv.Component.Name = 'BF Outdoor Wind Recipe'
ghenv.Component.NickName = 'OutdoorRecipe'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.config import folders
    from butterfly.solver import OutdoorWindRecipe
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import format_success_report
    from butterfly_grasshopper.openfoamrun import run_recipe, single_region_model
    from butterfly_grasshopper.windstudy import begin_evaluation, wind_settings
    from butterfly_grasshopper.windutil import prepare_recipe_domain, recipe_wind_inputs
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)
begin_evaluation(ghenv.Component)

model = case_dir = solution = recipe = solver_settings = None
source = globals().get('model_')
try:
    rose = wind_settings(source)
    wind = recipe_wind_inputs(source, rose, _wind_speed_, _wind_dir_, _ref_height_, _z0_)
    recipe = OutdoorWindRecipe(
        wind_speed=wind['wind_speed'],
        wind_direction_deg=wind['wind_direction_deg'],
        reference_height=wind['reference_height'],
        roughness_z0=wind['roughness_z0'],
        turbulence_model=turbulence_.duplicate() if turbulence_ is not None else None,
        end_time=float(_end_time_) if _end_time_ is not None else 1000.0,
        init_with_potential_foam=True if _potential_init_ is None else bool(_potential_init_),
        momentum_relaxation=(0.7 if globals().get('momentum_relaxation_') is None
                             else momentum_relaxation_),
        dialect=str(_dialect_) if _dialect_ else folders.openfoam_dialect,
        n_processors=int(_n_procs_) if _n_procs_ is not None else 1,
    )
    solver_settings = recipe.to_solver_settings()
    model = single_region_model(source, solver_settings, 'outdoor')
    direction = ('{} directions'.format(len(rose['directions_deg'])) if rose
                 else 'dir={:.1f} deg'.format(recipe.wind_direction_deg))
    lines = [
        'Wind: Uref={:.2f} m/s @ Zref={:.2f} m, {}, z0={:.3f} m'.format(
            recipe.wind_speed, recipe.reference_height, direction, recipe.roughness_z0),
        'Solver controls (solver_settings): {}'.format(solver_settings),
    ]
    hint = None
    if model is not None:
        lines.append(prepare_recipe_domain(model, wind))
    else:
        hint = ('For a direct solve, connect BF Model to model_. For configuration only, '
                'wire recipe to BF Wind Tunnel.wind_ and solver_settings to BF Model.solver_settings_.')
    print(format_success_report('BF Outdoor Wind Recipe', lines, next_step=hint))
except (TypeError, ValueError) as exc:
    model = recipe = solver_settings = None
    give_warning(ghenv.Component, str(exc))
    print('[ERROR] {}'.format(exc))
else:
    case_dir, solution = run_recipe(
        ghenv.Component, give_warning, model, globals().get('_folder_'),
        globals().get('_write_'), globals().get('run_'),
    )
