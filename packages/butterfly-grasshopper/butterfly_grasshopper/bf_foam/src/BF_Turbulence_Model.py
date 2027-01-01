# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Select a CFD TurbulenceModel closure for OpenFOAM Foundation v13 or ESI
solvers.
_
Supports laminar flow, two-equation RANS models (kEpsilon, RNGkEpsilon,
realizableKE, kOmegaSST), one-equation RANS (SpalartAllmaras), and LES (WALE).
-

    Args:
        _model_: Text or integer selecting the turbulence model. Choose from:
            * 0 - Laminar (no turbulence closure)
            * 1 - KEpsilon (standard k-epsilon RANS)
            * 2 - RNGKEpsilon (RNG k-epsilon; recommended for indoor HVAC)
            * 3 - RealizableKE (Realizable k-epsilon; recommended for outdoor
                  wind)
            * 4 - KOmegaSST (default; Menter k-omega SST general-purpose & UMCF)
            * 5 - SpalartAllmaras (1-equation Spalart-Allmaras RANS)
            * 6 - WALE (Wall-Adapting Local Eddy-viscosity LES)
        _wall_treatment_: Optional text selecting the wall treatment label.
            Defaults to each model's recommended treatment. The writer selects
            OpenFOAM patch functions based on solver, boundary, and roughness
            settings. Choose from:
            * standard_wall_function
            * all_y_plus
            * low_re
            * atm_rough_wall
            * none
        _les_delta_: Optional text for the LES filter delta model used by WALE.
            (Default: "cubeRootVol").
        nut_max_coeff_: Optional positive Foundation v13 RAS limiter used in
            the lower bound on epsilon or omega. Changing it can alter the
            turbulence field. Leave blank for the OpenFOAM default (100000).

    Returns:
        report: Reports, errors, warnings, etc.
        turbulence: A Butterfly TurbulenceModel object.
"""

ghenv.Component.Name = 'BF Turbulence Model'
ghenv.Component.NickName = 'Turbulence'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.solver import (
        KEpsilon, KOmegaSST, Laminar, RealizableKE,
        RNGKEpsilon, SpalartAllmaras, WALE,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)

_TURB_MAP = {
    '0': 'Laminar',
    '1': 'KEpsilon',
    '2': 'RNGKEpsilon',
    '3': 'RealizableKE',
    '4': 'KOmegaSST',
    '5': 'SpalartAllmaras',
    '6': 'WALE',
    'laminar': 'Laminar',
    'kepsilon': 'KEpsilon',
    'rngkepsilon': 'RNGKEpsilon',
    'realizableke': 'RealizableKE',
    'komegasst': 'KOmegaSST',
    'spalartallmaras': 'SpalartAllmaras',
    'wale': 'WALE',
}

_CLS_MAP = {
    'Laminar': Laminar,
    'KEpsilon': KEpsilon,
    'RNGKEpsilon': RNGKEpsilon,
    'RealizableKE': RealizableKE,
    'KOmegaSST': KOmegaSST,
    'SpalartAllmaras': SpalartAllmaras,
    'WALE': WALE,
}

raw_key = str(_model_).strip() if _model_ is not None else 'KOmegaSST'
canonical = _TURB_MAP.get(raw_key, _TURB_MAP.get(raw_key.lower(), raw_key))
if canonical not in _CLS_MAP:
    raise ValueError(
        'Unknown turbulence model {!r}. Choose from: {}'.format(
            raw_key, ', '.join(sorted(_CLS_MAP.keys()))
        )
    )

cls = _CLS_MAP[canonical]
if canonical == 'WALE':
    delta = str(_les_delta_) if _les_delta_ else 'cubeRootVol'
    if _wall_treatment_:
        turbulence = cls(delta=delta, wall_treatment=str(_wall_treatment_))
    else:
        turbulence = cls(delta=delta)
else:
    if _wall_treatment_:
        turbulence = cls(wall_treatment=str(_wall_treatment_))
    else:
        turbulence = cls()

coefficient = globals().get('nut_max_coeff_')
if coefficient is not None:
    if not hasattr(turbulence, 'nut_max_coeff'):
        raise ValueError('nut_max_coeff_ requires KEpsilon, RNGKEpsilon, RealizableKE or KOmegaSST.')
    turbulence.nut_max_coeff = coefficient
    print('RAS nutMaxCoeff = {}'.format(turbulence.nut_max_coeff))
print(turbulence)
