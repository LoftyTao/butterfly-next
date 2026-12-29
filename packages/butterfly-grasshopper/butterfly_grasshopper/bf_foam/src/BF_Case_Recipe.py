# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Prepare or solve a copy of an existing native OpenFOAM case directory.
_
Use only trusted OpenFOAM dictionaries. The template directory must contain
0, constant, and system subdirectories. Add meshing or preprocessing operations
via "BF Case Steps"; every meshed region runs checkMesh before solving.
-

    Args:
        _template: Directory path to an existing self-contained OpenFOAM case
            on Windows or inside WSL2 (Linux paths may begin with "~").
        _solver: Text name of the OpenFOAM solver module (for example,
            "incompressibleFluid", "fluid", "multicomponentFluid",
            "urbanMicroclimate", or multi-region application "foamMultiRun").
        steps_: Optional ordered list of operations from "BF Case Steps". Leave
            empty to reuse an existing mesh.
        settings_: Optional list of numeric dictionary overrides from
            "BF Case Value".
        runtime_: Optional text selecting the OpenFOAM runtime dialect.
            (Default: "foundation_v13").
        _folder_: Optional parent folder on this computer into which a fresh
            run directory will be created. Existing cases are preserved.
        _write_: Optional boolean. Set to True to write case files without
            solving, or False to block both writing and solving. Follows run_
            when left blank.
        run_: Set to True (or 1) to run with an interactive progress monitor
            console, or 2 to run silently in the background. Leave False (or 0)
            to remain idle.

    Returns:
        report: Check here to see a report of the OpenFOAM case run.
        case_dir: Path to the generated OpenFOAM case directory, ready for
            "BF Check Mesh", "BF Read Forces", or "BF Probe Series".
        regions: List of meshed region names (a single unlabelled mesh is
            reported as "default").
        mesh_ok: True if checkMesh passed in every meshed region.
"""

ghenv.Component.Name = 'BF Case Recipe'
ghenv.Component.NickName = 'CaseRecipe'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.jobs import begin_evaluation
    from butterfly_grasshopper.workflowutil import run_workflow
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

begin_evaluation(ghenv.Component)
case_dir = mesh_ok = None
regions = []
if all_required_inputs(ghenv.Component):
    try:
        request = dict(template=_template, solver=_solver, runtime=runtime_ or 'foundation_v13',
                       steps=list(steps_ or []), settings=list(settings_ or []))
        data = run_workflow(ghenv.Component, 'run-case', request, _folder_, run_, _write_)
        if data:
            case_dir = data['case_dir']
            checks = data.get('mesh', {})
            regions = sorted(checks)
            if regions:
                failed = [k for k in regions if not checks[k]['passed']]
                mesh_ok = not failed
                if failed:
                    give_warning(ghenv.Component, 'Inspect log.checkMesh for ' + ', '.join(failed))
                print(' | '.join('{}: {} cells'.format(k, checks[k]['cells']) for k in regions))
        elif ghenv.Component.Message == 'Ready':
            print('Ready | {} | {} preparation steps'.format(_solver, len(request['steps'])))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
