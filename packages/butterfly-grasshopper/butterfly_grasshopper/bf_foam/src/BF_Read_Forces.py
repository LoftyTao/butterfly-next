# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Read integrated drag and lift histories and optionally compute vortex-shedding
frequency and Strouhal number.
_
Request periodic frequency analysis only over a developed periodic portion of
a transient history containing at least two full cycles measured from rising
mean-lift crossings.
-

    Args:
        _source: Case directory, ButterflySolution, forceCoeffs.dat file path,
            or multiline forceCoeffs.dat text content.
        start_: Optional number specifying the first time or iteration to
            include.
        end_: Optional number specifying the last time or iteration to include.
        periodic_: Boolean to estimate shedding frequency and Strouhal number
            from the lift coefficient history. (Default: False).

    Returns:
        report: Reports, errors, warnings, etc.
        times: List of recorded simulation times or steady iterations.
        drag: List of dimensionless drag coefficients (Cd) per step.
        lift: List of dimensionless lift coefficients (Cl) per step.
        frequency: Estimated oscillation frequency in Hz when periodic_ is
            True.
        strouhal: Dimensionless Strouhal number (f * lRef / magUInf) when
            periodic_ is True.
"""

ghenv.Component.Name = 'BF Read Forces'
ghenv.Component.NickName = 'ReadForces'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '8 :: Post-Process'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.forces import shedding_frequency
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.workflowutil import force_values
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

times, drag, lift = [], [], []
frequency = strouhal = None
if _source is not None and all_required_inputs(ghenv.Component):
    try:
        times, drag, lift, meta = force_values(_source, start_, end_)
        print('{} steps | last Cd {:.6g}, Cl {:.6g}'.format(len(times), drag[-1], lift[-1]))
        if periodic_:
            if 'lRef' not in meta or 'magUInf' not in meta:
                raise ValueError('The history header must provide lRef and magUInf.')
            frequency, strouhal, cycles = shedding_frequency(times, lift, meta['lRef'], meta['magUInf'])
            if frequency is None:
                raise ValueError('Select at least two complete lift cycles.')
            print('{} cycles | f {:.6g} Hz | St {:.6g}'.format(cycles, frequency, strouhal))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
else:
    print('Connect a solved case or a force history to inspect lift and drag.')
