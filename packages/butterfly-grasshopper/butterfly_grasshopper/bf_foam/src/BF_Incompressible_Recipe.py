# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure or solve a steady or transient isothermal incompressible CFD flow.
_
Accepts a Butterfly Model with mesh settings and boundary conditions, using the
standard OpenFOAM v13 writer. Laminar flows use central differences and fixed
time steps; turbulent transient flows adapt time step size by Courant number.
-

    Args:
        model_: Optional Butterfly Model to solve directly. Leave empty to
            output solver_settings only.
        _nu_: Optional positive number for kinematic viscosity in m2/s.
            (Default: 1.5e-5 m2/s for air).
        _end_time_: Optional number for final steady iteration count or final
            transient simulation time in seconds. (Default: 1000).
        time_step_: Optional positive number for seconds per time step in
            transient runs. Leave blank for a steady-state calculation.
        interval_: Optional positive number for write interval in iterations or
            seconds. Defaults to writing at end time. Choose an interval that
            captures the final step.
        keep_: Optional non-negative integer for maximum written time
            directories to keep (0 retains all). (Default: 0).
        turbulence_: Optional Butterfly TurbulenceModel from
            "BF Turbulence Model". (Default: laminar).
        forces_: Optional Butterfly ForceCoefficients settings from
            "BF Force Coefficients".
        _folder_: Optional parent folder on this computer for a fresh run
            directory. Existing cases are preserved.
        _write_: Optional boolean. Set to True to write case files without
            solving, or False to block both writing and solving. Follows run_
            when left blank.
        run_: Set to True (or 1) to run with an interactive progress monitor
            console, or 2 to run silently in the background. Leave False (or 0)
            to remain idle.
        linear_tolerance_: Optional positive absolute tolerance for the linear
            equation solvers. Leave empty to keep the individual tolerances.

    Returns:
        report: Check here to see a report of the incompressible OpenFOAM run.
        solver_settings: Butterfly SolverSettings usable by "BF Model" even
            without a direct solve.
        case_dir: Path to the generated OpenFOAM case directory, ready for
            "BF Check Mesh", "BF Read Forces", or "BF Probe Series".
        solution: Completed ButterflySolution object for "BF Run PostProcess".
"""

ghenv.Component.Name = 'BF Incompressible Recipe'
ghenv.Component.NickName = 'Incompressible'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.config import folders
    from butterfly.solver import incompressible_settings
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.jobs import begin_evaluation
    from butterfly_grasshopper.openfoamrun import single_region_model
    from butterfly_grasshopper.solution import ButterflySolution
    from butterfly_grasshopper.workflowutil import run_workflow
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)
begin_evaluation(ghenv.Component)
solver_settings = case_dir = solution = None
try:
    solver_settings = incompressible_settings(
        1.5e-5 if _nu_ is None else _nu_, 1000 if _end_time_ is None else _end_time_,
        time_step_, interval_, 0 if keep_ is None else keep_, forces_, turbulence_)
    solver_settings.linear_tolerance = globals().get('linear_tolerance_')
    source = single_region_model(model_, solver_settings, getattr(model_, 'study_type', 'indoor'))
    if source is not None:
        data = run_workflow(ghenv.Component, 'solve-model', source.to_dict(), _folder_, run_, _write_)
        if data:
            case_dir = data['case_dir']
            if data['stage'] == 'solved':
                solution = ButterflySolution(case_dir, source, distro=folders.wsl_distro,
                                             stage=True, solver=solver_settings.solver,
                                             dialect=solver_settings.dialect,
                                             result_time=data['times'][-1])
        elif ghenv.Component.Message == 'Ready':
            print('Ready | {} | {}'.format(source.identifier, solver_settings.ToString()))
    else:
        print('Settings only. Connect a BF Model to solve.')
except Exception as exc:
    emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
