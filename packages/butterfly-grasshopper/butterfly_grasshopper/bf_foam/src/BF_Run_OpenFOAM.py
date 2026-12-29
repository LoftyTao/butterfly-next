# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Write, optionally mesh, and run an OpenFOAM Foundation v13 or ESI CFD case in
WSL2.
_
Invokes the CPython 3 Butterfly CLI bridge to translate a Butterfly Model into
an OpenFOAM case (including multi-region foamMultiRun cases), optionally run
meshing and checkMesh, and solve inside WSL2 Ubuntu-24.04 using native Linux
ext4 staging.
-

    Args:
        _model: A Butterfly Model object with MeshSettings and SolverSettings
            configured (for example, from "BF Model" paired with
            "BF Outdoor Wind Recipe" or "BF Indoor Airflow Recipe").
        _folder_: Optional output case directory. Defaults to
            <default_simulation_folder>/<model.identifier>.
        _distro_: Optional text name of the WSL2 Linux distribution.
            (Default: "Ubuntu-24.04").
        _run_mesh_: Boolean to run the meshing pipeline (blockMesh,
            snappyHexMesh, and checkMesh) before solving. Set False to reuse an
            existing mesh from "BF Run Mesh". (Default: True).
        _stage_: Boolean to stage the case to native WSL2 Linux ext4 for fast
            OpenFOAM I/O. (Default: True).
        _write: Boolean. Set to True to write the .bfjson and OpenFOAM case
            files to disk.
        run_: Boolean or integer controlling solver execution (requires
            _write = True). Choose from:
            * 0 - Do not run (default; write case only)
            * 1 - Interactive TUI console window with live residuals and
                  [W]/[S]/[K] controls (equivalent to True)
            * 2 - Silent background run with no console window (for parametric
                  or batch studies)
        force_: Optional boolean for "BF Wind Rose" models. Set True to re-solve
            every wind direction instead of resuming matching solutions.
            (Default: False).

    Returns:
        report: Check here to see a report of the OpenFOAM run.
        case_dir: Path to the OpenFOAM case directory (or the folder containing
            wind_study.json for wind rose studies).
        residuals_json: JSON text of final field residuals (such as U, p, k,
            epsilon/omega, and T).
        ok: Boolean indicating whether solver execution exited cleanly
            (code 0).
        solution: A ButterflySolution handle (or full wind study for
            "BF Wind Rose" models) for single-wire handoff to
            "BF Run PostProcess". Empty when idle, write-only, stopped, or
            failed.
        directions: List of wind study azimuth angles in degrees (in input
            order).
        case_dirs: List of sector OpenFOAM case directories for individual mesh
            and field inspection.
"""

ghenv.Component.Name = 'BF Run OpenFOAM'
ghenv.Component.NickName = 'RunOpenFOAM'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.diagnostics import format_waiting_report
    from butterfly_grasshopper.openfoamrun import run_openfoam
    from butterfly_grasshopper.windstudy import begin_evaluation
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


begin_evaluation(ghenv.Component)
if not all_required_inputs(ghenv.Component):
    case_dir, residuals_json, ok, solution, directions, case_dirs = None, '{}', False, None, [], []
    print(format_waiting_report(
        'BF Run OpenFOAM',
        ['_model', '_write'],
        'Connect a Butterfly Model (from BF Model) to _model and a Boolean Toggle to _write.',
    ))
else:
    case_dir, residuals_json, ok, solution, directions, case_dirs = run_openfoam(
        ghenv.Component, give_warning, _model, _folder_, _write, run_,
        distro=_distro_, stage=_stage_, mesh=globals().get('_run_mesh_'),
        force=globals().get('force_'), calc_lai=globals().get('_run_calc_lai_'),
    )
