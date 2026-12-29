# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure OpenFOAM v13 Carbonfly indoor CO2 dispersion and thermal radiation
properties on a Butterfly Model.
_
Duplicates the upstream Butterfly Model immutably, sets study_type="indoor",
and attaches schema-valid CarbonflyModelProperties (multicomponentFluid or
passive_scalar CO2 transport, RNGkEpsilon/kOmegaSST turbulence, P1 radiation,
native mapped BCs, and steady/transient time controls) in both CPython 3 and
Rhino 8 IronPython 2.7.
-

    Args:
        _model: A Butterfly Model to configure for Carbonfly indoor CFD
            simulation.
        _sim_mode_: Optional text selecting the time integration mode. Choose
            from:
            * steady (default)
            * transient
        _solver_mode_: Optional text selecting the CO2 transport formulation.
            Choose from:
            * multicomponent (default; OpenFOAM v13 foamRun -solver
              multicomponentFluid)
            * passive_scalar
        _amb_co2_ppm_: Optional number for ambient and initial indoor CO2
            concentration in ppm. (Default: 400.0 ppm).
        _amb_temp_c_: Optional number for ambient and initial indoor air
            temperature in degrees Celsius. (Default: 22.0 C).
        _radiation_: Boolean to enable P1 thermal radiation coupling.
            (Default: True).
        _turbulence_: Optional text selecting the turbulence closure model.
            Choose from:
            * RNGkEpsilon (default)
            * kEpsilon
            * kOmegaSST
            * laminar
        _mass_frac_: Boolean to convert CO2 ppm to mass fraction Y_CO2.
            (Default: True).
        _native_bcs_: Boolean to use native OpenFOAM mapped boundary conditions
            for recirculation and fan pairs. (Default: True).
        _end_time_: Optional number for simulation end time (iterations for
            steady, seconds for transient). (Default: 1000.0 steady, 120.0
            transient).
        _delta_t_: Optional number for time step size. (Default: 1.0 steady,
            0.01 s transient).
        _write_int_: Optional number for field output write interval.
            (Default: 100.0 steady, 10.0 s transient).

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model with study_type="indoor" and
            Carbonfly extension properties attached.
"""

ghenv.Component.Name = 'BF Carbonfly Properties'
ghenv.Component.NickName = 'CFProps'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

try:
    from butterfly_grasshopper.carbonflyutil import set_carbonfly_model_properties
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_success_report,
        format_waiting_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


model = None

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Carbonfly Properties',
        '_model',
        'Connect a Butterfly Model (from BF Model) to _model.',
    ))
else:
    try:
        model = _model.duplicate()
        model.study_type = 'indoor'

        sim_mode = str(_sim_mode_).strip().lower() if _sim_mode_ else 'steady'
        solver_mode = str(_solver_mode_).strip().lower() if _solver_mode_ else 'multicomponent'
        amb_co2 = float(_amb_co2_ppm_) if _amb_co2_ppm_ is not None else 400.0
        amb_temp_c = float(_amb_temp_c_) if _amb_temp_c_ is not None else 22.0
        rad_on = True if _radiation_ is None else bool(_radiation_)
        turb = str(_turbulence_).strip() if _turbulence_ else 'RNGkEpsilon'
        mass_frac = True if _mass_frac_ is None else bool(_mass_frac_)
        native_bcs = True if _native_bcs_ is None else bool(_native_bcs_)

        is_transient = sim_mode == 'transient'
        end_time = float(_end_time_) if _end_time_ is not None else (120.0 if is_transient else 1000.0)
        delta_t = float(_delta_t_) if _delta_t_ is not None else (0.01 if is_transient else 1.0)
        write_int = float(_write_int_) if _write_int_ is not None else (10.0 if is_transient else 100.0)

        set_carbonfly_model_properties(
            model,
            simulation_mode=sim_mode,
            solver_mode=solver_mode,
            ambient_co2_ppm=amb_co2,
            ambient_temperature_k=amb_temp_c + 273.15,
            reference_pressure_pa=100000.0,
            mass_fraction_conversion=mass_frac,
            turbulence_model=turb,
            radiation_enabled=rad_on,
            radiation_emissivity=0.98,
            use_native_mapped_bcs=native_bcs,
            end_time=end_time,
            delta_t=delta_t,
            write_interval=write_int,
        )

        print(format_success_report(
            'BF Carbonfly Properties',
            [
                'Model: "{}" (study_type=indoor)'.format(model.identifier),
                'Mode: {} | solver={} | turbulence={} | radiation={}'.format(
                    sim_mode, solver_mode, turb, 'P1' if rad_on else 'none'
                ),
                'Ambient: CO2={:.0f} ppm | T={:.1f} C ({:.2f} K) | mass_frac={} | native_bcs={}'.format(
                    amb_co2, amb_temp_c, amb_temp_c + 273.15, mass_frac, native_bcs
                ),
                'Controls: endTime={} | deltaT={} | writeInterval={}'.format(
                    end_time, delta_t, write_int
                ),
            ],
            next_step='Connect model to BF Run Carbonfly (_write = True, run_ = True) to write and solve the case.',
        ))
    except Exception as exc:
        model = None
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Carbonfly Properties',
            exc,
            context='configuring Carbonfly properties',
        )
