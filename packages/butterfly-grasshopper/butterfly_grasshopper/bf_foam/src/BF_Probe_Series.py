# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Sample a ProbeCloud at one or more existing OpenFOAM solution times.
_
Runs foamPostProcess independently of the solver, retaining input mesh
topology, missing-sample indices, and interpolation settings. Each resulting
JSON frame can be loaded with "BF Load Probe Result".
-

    Args:
        _case_dir: Solved Windows case folder path, absolute WSL2 path, or
            ButterflySolution object.
        _probe_cloud: A Butterfly ProbeCloud from "BF Post Probe Grid". Include
            "omegaX", "omegaY", or "omegaZ" to compute signed vorticity.
        times_: Optional list of written times, "latest", or "all" (time 0 is
            excluded). (Default: "all").
        region_: Optional text region identifier for a multi-region case.
        runtime_: Optional text overriding the OpenFOAM runtime for an external
            case. Cases from Butterfly recipes inherit their runtime.
        run_: Boolean or integer controlling execution. Choose from:
            * 0 - Idle (default)
            * 1 - Interactive monitor console (equivalent to True)
            * 2 - Silent background sampling

    Returns:
        report: Check here to see a report of the probe series sampling run.
        results: List of JSON file paths, one per written time in ascending
            order.
        times: List of actual sampled times in seconds or steady iterations.
"""

ghenv.Component.Name = 'BF Probe Series'
ghenv.Component.NickName = 'ProbeSeries'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '8 :: Post-Process'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.jobs import begin_evaluation
    from butterfly_grasshopper.workflowutil import probe_series
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

begin_evaluation(ghenv.Component)
results, times = [], []
if _case_dir is not None and all_required_inputs(ghenv.Component):
    try:
        results, times = probe_series(ghenv.Component, _case_dir, _probe_cloud,
                                      region_, times_, runtime_, run_)
        if results:
            print('{} sampled frames | {:g} to {:g}'.format(len(times), times[0], times[-1]))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
else:
    print('Waiting for a solved case and a probe cloud.')
