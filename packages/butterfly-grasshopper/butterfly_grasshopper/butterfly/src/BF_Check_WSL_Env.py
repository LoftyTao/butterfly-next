# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Inspect the WSL2 OpenFOAM v13 and local UMCF solver environment through the
CPython 3 CLI bridge.
_
Verifies WSL2 distribution accessibility, OpenFOAM Foundation v13 binaries
(foamRun, blockMesh, snappyHexMesh, foamPostProcess), CPU count, and custom
UMCF libraries (liburbanMicroclimate.so, calcLAI, solarRayTracingGen).
-

    Args:
        _distro_: Optional text name of the WSL2 Linux distribution.
            (Default: "Ubuntu-24.04").
        _bashrc_: Optional path to the OpenFOAM bashrc script inside WSL2.
            (Default: "/opt/openfoam13/etc/bashrc").
        _check: Boolean. Set to True to probe the WSL2 OpenFOAM environment.

    Returns:
        report: Reports, errors, warnings, etc.
        env_json: JSON text containing the full WSL2, OpenFOAM, and UMCF
            environment probe results.
        openfoam_version: Detected OpenFOAM version string.
        has_umcf: Boolean indicating whether liburbanMicroclimate.so is
            available.
"""

ghenv.Component.Name = 'BF Check WSL Env'
ghenv.Component.NickName = 'CheckWSLEnv'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '3 :: Serialize'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import json

try:
    from butterfly.config import folders
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import run_butterfly_cli
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


env_json = '{}'
openfoam_version = None
has_umcf = False

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Check WSL Env',
        '_check',
        'Connect a Boolean Toggle to _check and set it to True to verify WSL2 and OpenFOAM.',
    ))
elif not _check:
    distro_preview = str(_distro_) if _distro_ else folders.wsl_distro
    bashrc_preview = str(_bashrc_) if _bashrc_ else folders.openfoam_bashrc
    print(format_idle_report(
        'BF Check WSL Env',
        'Set _check = True to inspect WSL2 distro "{}", OpenFOAM binaries, and UMCF libraries.'.format(distro_preview),
        ready_summary='Target distro: {} | bashrc: {}'.format(distro_preview, bashrc_preview),
    ))
else:
    distro = str(_distro_) if _distro_ else folders.wsl_distro
    bashrc = str(_bashrc_) if _bashrc_ else folders.openfoam_bashrc

    try:
        res = run_butterfly_cli(
            ['openfoam', 'check-env', '--distro', distro, '--bashrc', bashrc],
            parse_json=True,
            check=False,
        )
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Check WSL Env',
            exc,
            distro=distro,
            context='WSL2 environment probe',
        )
        res = None

    if res is not None:
        if res['returncode'] != 0:
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Check WSL Env',
                res,
                distro=distro,
                context='WSL2 environment probe',
            )
        else:
            data = res['data'] or {}
            env_json = json.dumps(data, indent=2)
            openfoam_version = data.get('openfoam_version') or data.get('version')
            libs = data.get('libraries') or {}
            has_umcf = bool(
                data.get('umcf_available')
                or libs.get('liburbanMicroclimate.so')
                or data.get('has_urban_microclimate')
                or data.get('has_umcf')
                or data.get('liburbanMicroclimate')
            )
            wsl_avail = data.get('wsl_available')
            probe_warnings = list(data.get('warnings') or [])

            if wsl_avail is False:
                err_text = '\n'.join(probe_warnings) if probe_warnings else (
                    'WSL2 distro "{}" is not reachable.'.format(distro)
                )
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Check WSL Env',
                    err_text,
                    distro=distro,
                    context='WSL2 environment probe',
                )
            elif not openfoam_version:
                short_w, rep_w = format_warning_report(
                    'BF Check WSL Env',
                    'WSL2 "{}" is reachable, but OpenFOAM was not detected.'.format(distro),
                    cause='Could not detect WM_PROJECT_VERSION after sourcing "{}".'.format(bashrc),
                    next_steps=[
                        'Check bashrc in PowerShell: wsl -d {} -- ls -l {}'.format(distro, bashrc),
                        'Update _bashrc_ to match your installed OpenFOAM version (e.g. /opt/openfoam13/etc/bashrc or /usr/lib/openfoam/openfoam2412/etc/bashrc).',
                    ],
                    details=probe_warnings,
                )
                give_warning(ghenv.Component, short_w)
                print(rep_w)
            else:
                dialect = data.get('dialect', 'foundation_v13')
                cpu_count = data.get('cpu_count', 1)
                summary_lines = [
                    'WSL2 distro: {} (OK)'.format(distro),
                    'OpenFOAM version: {} (dialect={}, CPUs={})'.format(openfoam_version, dialect, cpu_count),
                    'UMCF liburbanMicroclimate.so: {}'.format('AVAILABLE' if has_umcf else 'not installed'),
                ]
                for pw in probe_warnings:
                    summary_lines.append('Note: {}'.format(pw))
                print(format_success_report(
                    'BF Check WSL Env',
                    summary_lines,
                    next_step='Environment is ready for BF Run Mesh, BF Run OpenFOAM, and BF Run UMCF.',
                ))
