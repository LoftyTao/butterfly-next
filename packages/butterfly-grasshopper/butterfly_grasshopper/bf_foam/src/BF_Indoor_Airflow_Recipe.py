# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure or directly solve indoor airflow, thermal buoyancy, or passive CO2
transport.
_
Supports steady isothermal HVAC ventilation (IndoorAirflowRecipe ->
incompressibleFluid / simpleFoam), steady thermal buoyancy and stack ventilation
(IndoorBuoyancyRecipe -> fluid / buoyantSimpleFoam /
buoyantBoussinesqSimpleFoam), and Carbonfly passive CO2 dispersion
(IndoorCO2Recipe -> OpenFOAM v13 scalarTransport(CO2)) using RNG k-epsilon.
-

    Args:
        _buoyant_: Boolean to enable buoyant thermal indoor CFD (stack
            ventilation, thermal stratification, radiant walls). Set False for
            isothermal HVAC airflow. (Default: False).
        _ref_temp_c_: Number for reference indoor air temperature in degrees
            Celsius when _buoyant_ is True. (Default: 20.0 C).
        _buoyancy_model_: Optional text selecting the buoyancy equation of
            state when _buoyant_ is True. Choose from:
            * incompressiblePerfectGas (default)
            * boussinesq
            * perfectGas
        turbulence_: Optional Butterfly TurbulenceModel from
            "BF Turbulence Model". (Default: RNGKEpsilon()).
        _end_time_: Optional number for maximum steady SIMPLE iteration count.
            (Default: 1000 isothermal, 1500 buoyant).
        _non_ortho_: Optional integer (0-10) for non-orthogonal pressure
            correctors. (Default: 1).
        _dialect_: Optional text selecting the OpenFOAM syntax dialect. Choose
            from:
            * foundation_v13 (default)
            * foundation_v12
            * esi_v2412
            * esi_v2406
        _n_procs_: Optional positive integer number of MPI processors for
            parallel solving. (Default: 1).
        _co2_transport_: Boolean to enable Carbonfly passive scalar CO2
            dispersion via IndoorCO2Recipe (writes 0/CO2 and system/functions
            scalarTransport). (Default: False).
        _ambient_co2_: Optional number for outdoor and initial indoor CO2
            concentration in ppm when _co2_transport_ is True.
            (Default: 420.0 ppm).
        model_: Optional Butterfly Model with room boundaries and mesh
            settings. Connect here to solve directly (leave "BF Model"
            solver_settings_ disconnected in this workflow).
        _folder_: Optional parent case directory on this computer. Use a
            separate folder for each model or study.
        _write_: Optional boolean. Leave blank to follow run_; set True to
            write files without solving, or False to disable both writing and
            solving regardless of run_.
        run_: Set to True (or 1) to run with the interactive TUI monitor, or 2
            to run silently in the background. Leave False (or 0) to remain
            idle. Solving includes writing and meshing.
        robust_buoyancy_: Optional boolean for steady thermal flow without CO2.
            Use bounded upwind convection, stronger relaxation and tighter
            linear solvers for natural convection. Retains the residual targets.

    Returns:
        report: Check here to see a report of the indoor OpenFOAM run.
        solver_settings: Butterfly SolverSettings object for "BF Model" when
            model_ is disconnected.
        recipe: Underlying IndoorAirflowRecipe, IndoorBuoyancyRecipe, or
            IndoorCO2Recipe object.
        model: Independent duplicate indoor Butterfly Model with the recipe
            applied (when model_ is connected).
        case_dir: Path to the written OpenFOAM case directory, or None before
            writing.
        solution: Completed ButterflySolution object for "BF Run PostProcess"
            _case_dir. Empty when idle, write-only, stopped, or failed.
"""

ghenv.Component.Name = 'BF Indoor Airflow Recipe'
ghenv.Component.NickName = 'IndoorRecipe'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.solver import IndoorAirflowRecipe, IndoorBuoyancyRecipe, IndoorCO2Recipe
    from butterfly.config import folders
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.openfoamrun import run_recipe, single_region_model
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)

buoyant = bool(_buoyant_) if _buoyant_ is not None else False
_co2_flag = globals().get('_co2_transport_')
_amb_co2_in = globals().get('_ambient_co2_')
co2_transport = bool(_co2_flag) if _co2_flag is not None else False
robust = bool(globals().get('robust_buoyancy_'))
if robust and (not buoyant or co2_transport):
    raise ValueError('robust_buoyancy_ requires buoyant flow without CO2 transport.')
turb = turbulence_.duplicate() if turbulence_ is not None else None
non_ortho = int(_non_ortho_) if _non_ortho_ is not None else 1
dialect = str(_dialect_) if _dialect_ else folders.openfoam_dialect
n_procs = int(_n_procs_) if _n_procs_ is not None else 1

if co2_transport:
    ref_temp_k = (float(_ref_temp_c_) + 273.15) if _ref_temp_c_ is not None else 293.15
    buoy_model = str(_buoyancy_model_) if _buoyancy_model_ else 'incompressiblePerfectGas'
    end_time = float(_end_time_) if _end_time_ is not None else (1500.0 if buoyant else 1000.0)
    ambient_co2 = float(_amb_co2_in) if _amb_co2_in is not None else 420.0
    recipe = IndoorCO2Recipe(
        buoyant=buoyant,
        steady=True,
        reference_temperature_k=ref_temp_k,
        buoyancy_model=buoy_model,
        ambient_co2_ppm=ambient_co2,
        turbulence_model=turb,
        end_time=end_time,
        n_non_orthogonal_correctors=non_ortho,
        dialect=dialect,
        n_processors=n_procs,
    )
elif buoyant:
    ref_temp_k = (float(_ref_temp_c_) + 273.15) if _ref_temp_c_ is not None else 293.15
    buoy_model = str(_buoyancy_model_) if _buoyancy_model_ else 'incompressiblePerfectGas'
    end_time = float(_end_time_) if _end_time_ is not None else 1500.0
    recipe = IndoorBuoyancyRecipe(
        robust_numerics=robust,
        reference_temperature_k=ref_temp_k,
        buoyancy_model=buoy_model,
        turbulence_model=turb,
        end_time=end_time,
        n_non_orthogonal_correctors=non_ortho,
        dialect=dialect,
        n_processors=n_procs,
    )
else:
    end_time = float(_end_time_) if _end_time_ is not None else 1000.0
    recipe = IndoorAirflowRecipe(
        turbulence_model=turb,
        end_time=end_time,
        n_non_orthogonal_correctors=non_ortho,
        dialect=dialect,
        n_processors=n_procs,
    )

solver_settings = recipe.to_solver_settings()
print(solver_settings)

model = case_dir = solution = None
try:
    model = single_region_model(globals().get('model_'), solver_settings, 'indoor')
except (TypeError, ValueError) as exc:
    give_warning(ghenv.Component, str(exc))
    print('[ERROR] {}'.format(exc))
else:
    case_dir, solution = run_recipe(
        ghenv.Component, give_warning, model, globals().get('_folder_'),
        globals().get('_write_'), globals().get('run_'),
    )
