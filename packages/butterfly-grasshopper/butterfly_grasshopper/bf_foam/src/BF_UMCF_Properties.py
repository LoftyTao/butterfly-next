# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure OpenFOAM Foundation v13 UMCF microclimate & coupled HAM properties on
a Butterfly Model.
_
Acts as the single cooperative assembly hub for all UMCF workflows:
- Single-region fast steady/transient urban microclimate
  (foamRun -solver urbanMicroclimate) with grass, water, soil, solar loads,
  vegetation canopies, Radiance coupling, and Wind Rose studies.
- Full multi-region coupled heat-air-moisture (bfUrbanHAM) combining the same
  Butterfly Model, "BF UMCF Weather", "BF UMCF Surface Props" (grass),
  "BF UMCF Vegetation" (canopies), and optional "BF HAM Region" porous solids.
-

    Args:
        _model: A Butterfly Model to configure for UMCF urban microclimate
            simulation.
        _init_humidity_: Optional number for initial air specific humidity
            ratio w in kg_v/kg_a. Defaults to the inlet value when available,
            otherwise 0.008.
        _ref_temp_c_: Optional number for reference ambient air temperature in
            degrees Celsius. Defaults to the inlet temperature when available,
            otherwise 25.0 C.
        _end_time_: Optional number for maximum steady SIMPLE iterations (or
            per-hour fluid iterations in bfUrbanHAM mode). (Default: 500 for
            urbanMicroclimate, 120 for bfUrbanHAM).
        _steady_: Boolean to select steady-state SIMPLE (True) or transient
            (False) simulation. (Default: True).
        _multi_region_: Boolean. Leave False for single-region OpenFOAM v13
            foamRun -solver urbanMicroclimate, or True for multi-region
            coupling. Automatically enabled when ham_regions_ are connected.
            (Default: False).
        epw_file_: Optional file path to an .epw weather file for diurnal
            meteorological forcing.
        _n_procs_: Optional positive integer number of MPI processors.
            (Default: 1).
        features_: Optional list of feature outputs from
            "BF UMCF Surface Props", "BF UMCF Vegetation", "BF HAM Set", or
            "BF HAM Region". Combine independent assignments here; a patch may
            receive land cover, porous HAM solid, and solar forcing.
        weather_: Optional "BF UMCF Weather" hourly meteorological forcing
            object (Zurich summer 24h reference, EPW, or Ladybug hourly data).
        ham_regions_: Optional list of porous solid "BF HAM Region" objects for
            coupled multi-region heat-air-moisture (bfUrbanHAM) simulation.
        ham_set_: Optional "BF HAM Set" default porous construction set applied
            to model buildings and ground with zero duplicate geometry wiring.
        _solver_: Optional solver backend selector:
            * auto (default; uses bfUrbanHAM when ham_set_, ham_regions_,
              weather_, or Room/Face HAM properties are present, otherwise
              urbanMicroclimate)
            * urbanMicroclimate (or 0) - single-region foamRun module
            * bfUrbanHAM (or 1) - full coupled multi-region CFD+HAM+radiation
        _hours_: Optional integer simulation duration in hours (1-24) for
            coupled bfUrbanHAM simulations. (Default: 1).
        _max_step_: Optional maximum porous solid HAM substep in seconds for
            bfUrbanHAM simulations. (Default: 30.0 s).
        damping_: Optional horizontal boundary blending thickness in metres for
            urban district bfUrbanHAM domains.
        fine_grid_: Optional boolean to use fine reference tutorial grid
            density in bfUrbanHAM mode. (Default: False).
        turbulence_: Optional closure from BF Turbulence Model. The coupled
            bfUrbanHAM solver uses a k-epsilon model for the air region.
        humidity_reference_: Optional name of a uniform fixed humidity inlet.
            Solve steady humidity differences from this inlet to reduce
            round-off in nearly uniform fields. Use auto to follow the wind
            in bfUrbanHAM. Outputs remain absolute.
        air_scheme_: Optional bfUrbanHAM air scheme. Use standard_second_order
            for limited linear enthalpy advection (U relaxation 0.7, h 0.72),
            or robust_first_order for bounded upwind (U 0.4, h 0.5).
        pressure_outlets_: Optional boolean for bfUrbanHAM districts. Use
            pressure-driven outlet velocity, hourly temperature and humidity
            on all lateral boundaries, and hourly temperature at the top.

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model configured with
            study_type="umcf".
"""

ghenv.Component.Name = 'BF UMCF Properties'
ghenv.Component.NickName = 'UMCFProps'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '6 :: UMCF Microclimate'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.boundarycondition import ABLInletBC, VelocityInletBC
    from butterfly.solver import (
        FluidProperties, KEpsilon, KOmegaSST, Laminar, RealizableKE, RNGKEpsilon,
        SolverSettings,
    )
    from butterfly.typing import is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.hamutil import HAMRegion, HAMSet
    from butterfly_grasshopper.umcfutil import (
        UMCFFeature,
        is_coupled_ham_model_gh,
        set_umcf_ham_coupling,
        set_umcf_ham_set,
        set_umcf_model_properties,
        set_umcf_weather,
        with_umcf_features,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


_SOLVER_ALIASES = {
    'auto': 'auto',
    '0': 'urbanMicroclimate',
    'urbanmicroclimate': 'urbanMicroclimate',
    'v1': 'urbanMicroclimate',
    'single': 'urbanMicroclimate',
    '1': 'bfUrbanHAM',
    'bfurbanham': 'bfUrbanHAM',
    'ham': 'bfUrbanHAM',
    'coupled': 'bfUrbanHAM',
}


def _resolve_solver_choice(raw_val, has_ham_regions, has_weather):
    if raw_val is None or (is_text(raw_val) and not str(raw_val).strip()):
        choice = 'auto'
    else:
        key = str(raw_val).strip().lower()
        choice = _SOLVER_ALIASES.get(key)
        if choice is None:
            raise ValueError(
                'Invalid _solver_ {!r}. Choose auto, urbanMicroclimate (0), or bfUrbanHAM (1).'.format(
                    raw_val
                )
            )
    if choice == 'auto':
        return 'bfUrbanHAM' if (has_ham_regions or has_weather) else 'urbanMicroclimate'
    return choice


if all_required_inputs(ghenv.Component):
    raw_features = globals().get('features_') or []
    raw_ham_regions = globals().get('ham_regions_') or []
    ham_set_in = globals().get('ham_set_')
    weather_in = globals().get('weather_')

    umcf_features = []
    ham_regions = []
    for item in raw_features:
        if item is None:
            continue
        if isinstance(item, HAMSet) or (isinstance(item, dict) and item.get('type') == 'HAMSet'):
            if ham_set_in is None:
                ham_set_in = item
        elif isinstance(item, HAMRegion) or (isinstance(item, dict) and item.get('type') == 'HAMRegionConfig'):
            ham_regions.append(item)
        else:
            umcf_features.append(item)
    for item in raw_ham_regions:
        if item is None:
            continue
        ham_regions.append(item)

    ham_names = [
        (r['name'] if isinstance(r, (HAMRegion, dict)) else getattr(r, 'name', None))
        for r in ham_regions
    ]
    extra_targets = list(ham_names)
    if ham_set_in is not None or is_coupled_ham_model_gh(_model):
        for auto_target in ('street', 'leeward', 'windward', 'buildings', 'ground'):
            if auto_target not in extra_targets:
                extra_targets.append(auto_target)
    model = with_umcf_features(_model, umcf_features, extra_targets=extra_targets)
    if umcf_features:
        print('Applied {} UMCF feature(s) to one copy of the model.'.format(len(umcf_features)))
    model.study_type = 'umcf'

    if ham_set_in is not None:
        set_umcf_ham_set(model, ham_set_in)

    has_any_ham = bool(ham_regions) or (ham_set_in is not None) or is_coupled_ham_model_gh(model)
    solver_choice = _resolve_solver_choice(
        globals().get('_solver_'), has_any_ham, weather_in is not None
    )

    # Match the first inlet used by the UMCF writer for initial fields.
    inlet = next((s.boundary_condition for s in model.surfaces
                  if isinstance(s.boundary_condition, (ABLInletBC, VelocityInletBC))), None)
    inlet_w = getattr(inlet, 'humidity_ratio', None)
    inlet_t = getattr(inlet, 'temperature_k', None)
    init_w = 0.008 if inlet_w is None else inlet_w
    ref_temp_k = 298.15 if inlet_t is None else inlet_t
    if _init_humidity_ is not None:
        init_w = float(_init_humidity_)
    if _ref_temp_c_ is not None:
        ref_temp_k = float(_ref_temp_c_) + 273.15
    if solver_choice == 'urbanMicroclimate':
        if inlet_t is not None and abs(inlet_t - ref_temp_k) > 1e-6:
            give_warning(ghenv.Component, 'Initial T follows the inlet ({:.2f} C). '
                         'Set BF ABL Inlet._temp_c_ to change it.'.format(inlet_t - 273.15))
        if inlet_w is not None and abs(inlet_w - init_w) > 1e-9:
            give_warning(ghenv.Component, 'Initial w follows the inlet ({}). '
                         'Set the inlet humidity to change it.'.format(inlet_w))

    default_end = 120.0 if solver_choice == 'bfUrbanHAM' else 500.0
    end_time = float(_end_time_) if _end_time_ is not None else default_end
    steady = True if _steady_ is None else bool(_steady_)
    multi_region = bool(_multi_region_) if _multi_region_ is not None else has_any_ham
    n_procs = int(_n_procs_) if _n_procs_ is not None else 1

    existing_ss = getattr(model, 'solver_settings', None)
    existing_turb = getattr(existing_ss, 'turbulence_model', None)
    is_untouched_default = (
        existing_ss is None
        or (
            isinstance(existing_turb, KOmegaSST)
            and existing_ss.to_dict() == SolverSettings().to_dict()
        )
    )
    requested = globals().get('turbulence_')
    if requested is not None:
        allowed = (KEpsilon, RealizableKE, RNGKEpsilon)
        if solver_choice != 'bfUrbanHAM':
            allowed += (KOmegaSST, Laminar)
        if not isinstance(requested, allowed):
            raise ValueError('Unsupported turbulence_ for {}.'.format(solver_choice))
        turb_model = requested.duplicate()
    elif (not is_untouched_default) and isinstance(existing_turb, (KEpsilon, KOmegaSST, Laminar)):
        turb_model = existing_turb.duplicate()
    else:
        turb_model = KEpsilon(wall_treatment='atm_rough_wall')

    if isinstance(turb_model, Laminar):
        res_ctrl = {'p_rgh': 1e-4, 'U': 1e-4, 'h': 1e-4, 'w': 1e-4}
        rel_fac = {'p_rgh': 0.3, 'U': 0.5, 'h': 0.5, 'w': 0.5}
    elif isinstance(turb_model, KOmegaSST):
        res_ctrl = {'p_rgh': 1e-4, 'U': 1e-4, 'h': 1e-4, 'w': 1e-4, 'k': 1e-4, 'omega': 1e-4}
        rel_fac = {'p_rgh': 0.3, 'U': 0.5, 'h': 0.5, 'w': 0.5, 'k': 0.5, 'omega': 0.5}
    else:
        res_ctrl = {'p_rgh': 1e-4, 'U': 1e-4, 'h': 1e-4, 'w': 1e-4, 'k': 1e-4, 'epsilon': 1e-4}
        rel_fac = {'p_rgh': 0.3, 'U': 0.5, 'h': 0.5, 'w': 0.5, 'k': 0.5, 'epsilon': 0.5}

    scheme = globals().get('air_scheme_')
    pressure_outlets = bool(globals().get('pressure_outlets_'))
    if solver_choice != 'bfUrbanHAM' and (scheme or pressure_outlets):
        raise ValueError('air_scheme_ and pressure_outlets_ require bfUrbanHAM.')
    if solver_choice == 'bfUrbanHAM':
        res_ctrl['p_rgh'] = 1e-3
        if scheme and scheme not in ('standard_second_order', 'robust_first_order'):
            raise ValueError('Choose standard_second_order or robust_first_order for air_scheme_.')
        robust = scheme == 'robust_first_order'
        second_order = scheme == 'standard_second_order' or (
            not scheme and bool(globals().get('fine_grid_')))
        h_factor = 0.9 if second_order else 0.5
        if scheme == 'standard_second_order':
            h_factor = 0.72
        rel_fac.update({'p_rgh': 0.5, 'U': 0.7 if second_order else 0.4,
                        'h': h_factor, 'w': 0.45 if robust else 0.9})

    model.solver_settings = SolverSettings(
        solver=solver_choice,
        dialect='foundation_v13',
        steady=steady,
        end_time=end_time,
        delta_t=1.0,
        write_interval=min(end_time, max(10.0, end_time / 5.0)),
        turbulence_model=turb_model,
        fluid_properties=FluidProperties(
            reference_temperature_k=ref_temp_k,
            buoyancy_model='incompressiblePerfectGas',
        ),
        residual_controls=res_ctrl,
        relaxation_factors=rel_fac,
        schemes_preset=scheme or 'standard_second_order',
        n_processors=n_procs,
    )

    set_umcf_model_properties(
        model,
        multi_region=multi_region,
        initial_humidity_ratio=init_w,
        epw_file=epw_file_,
        solver_module=solver_choice,
        humidity_reference_patch=globals().get('humidity_reference_'),
    )

    if weather_in is not None:
        set_umcf_weather(model, weather_in)

    if solver_choice == 'bfUrbanHAM':
        hours_in = globals().get('_hours_')
        max_step_in = globals().get('_max_step_')
        damping_in = globals().get('damping_')
        fine_in = globals().get('fine_grid_')
        hrs = 1 if hours_in is None else int(hours_in)
        max_step = 30.0 if max_step_in is None else float(max_step_in)
        damping_val = None if damping_in is None else float(damping_in)
        fine_flag = bool(fine_in) if fine_in is not None else False
        z0_val = getattr(inlet, 'roughness_z0', None) if inlet is not None else None
        set_umcf_ham_coupling(
            model,
            ham_regions=ham_regions,
            hours=hrs,
            iterations=max(1, int(round(end_time))),
            max_solid_step=max_step,
            damping=damping_val,
            mesh_mode='auto',
            fine_grid=fine_flag,
            roughness_z0=z0_val,
            pressure_outlets=pressure_outlets,
        )
        reg_parts = ['air'] + [str(n) for n in ham_names if n]
        if (ham_set_in is not None) or (has_any_ham and not ham_names):
            reg_parts.append('auto-HAMSet')
        reg_summary = ', '.join(reg_parts)
        print(
            'Configured UMCF + HAM (solver=bfUrbanHAM | regions={} | {} h | maxIter={})'.format(
                reg_summary, hrs, int(round(end_time))
            )
        )
    else:
        print('Configured UMCF v13 (multi_region={}, turb={}, w0={}, Tref={:.1f}K, endTime={})'.format(
            multi_region, turb_model.model_name, init_w, ref_temp_k, end_time
        ))
