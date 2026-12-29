"""butterfly-carbonfly: Indoor CO2 dispersion, multicomponent OF13 CFD, 7-standard IAQ, Gagge comfort & manikin extension."""
from __future__ import annotations

__version__ = "0.1.0"

# Auto-extend butterfly-core on import (LBT extension discovery pattern)
try:
    import butterfly_carbonfly._extend_butterfly  # noqa: F401
except ImportError:
    pass

from .comfort import (
    evaluate_spatial_gagge,
    gagge_two_node,
    gagge_two_node_sleep,
    to_ladybug_data_collection,
)
from .iaq import (
    IAQ_STANDARD_METADATA,
    CarbonflyIAQResult,
    evaluate_co2_iaq,
    evaluate_probe_result_iaq,
)
from .manikin import (
    ACTIVITY_MET_DEFAULTS,
    ACTIVITY_MOUTH_AREA_M2,
    ManikinResult,
    create_lod0_manikin,
)
from .physiology import (
    MOLAR_MASS_AIR,
    MOLAR_MASS_CO2,
    PERSILY_MET_LEVELS,
    air_exchange_rate_maas1995,
    bsa_du_bois,
    co2_generation_rate,
    co2_mass_fraction_to_ppm,
    co2_ppm_to_mass_fraction,
    co2_ppm_to_volume_fraction,
    co2_volume_fraction_to_ppm,
    wind_pressure_en1991,
)
from .properties import (
    CARBONFLY_RADIATION_MODELS,
    CARBONFLY_SIMULATION_MODES,
    CARBONFLY_SOLVER_MODES,
    CARBONFLY_SURFACE_ROLES,
    CARBONFLY_TURBULENCE_MODELS,
    IAQ_STANDARDS,
    MANIKIN_ACTIVITIES,
    OCCUPANT_POSITIONS,
    CarbonflyModelProperties,
    CarbonflyRadiationSettings,
    CarbonflySurfaceProperties,
    CarbonflyZoneProperties,
    ManikinSpec,
    ModelCarbonflyProperties,
    SurfaceCarbonflyProperties,
    ZoneCarbonflyProperties,
)
from .writer import (
    check_carbonfly_solver,
    postprocess_carbonfly_case,
    run_carbonfly_case,
    write_carbonfly_case,
)

__all__ = [
    "__version__",
    "CARBONFLY_SIMULATION_MODES",
    "CARBONFLY_SOLVER_MODES",
    "CARBONFLY_TURBULENCE_MODELS",
    "CARBONFLY_RADIATION_MODELS",
    "CARBONFLY_SURFACE_ROLES",
    "IAQ_STANDARDS",
    "MANIKIN_ACTIVITIES",
    "OCCUPANT_POSITIONS",
    "CarbonflyRadiationSettings",
    "ManikinSpec",
    "ModelCarbonflyProperties",
    "SurfaceCarbonflyProperties",
    "ZoneCarbonflyProperties",
    "CarbonflyModelProperties",
    "CarbonflySurfaceProperties",
    "CarbonflyZoneProperties",
    "MOLAR_MASS_CO2",
    "MOLAR_MASS_AIR",
    "PERSILY_MET_LEVELS",
    "bsa_du_bois",
    "co2_generation_rate",
    "air_exchange_rate_maas1995",
    "wind_pressure_en1991",
    "co2_ppm_to_volume_fraction",
    "co2_volume_fraction_to_ppm",
    "co2_ppm_to_mass_fraction",
    "co2_mass_fraction_to_ppm",
    "ACTIVITY_MOUTH_AREA_M2",
    "ACTIVITY_MET_DEFAULTS",
    "ManikinResult",
    "create_lod0_manikin",
    "gagge_two_node",
    "gagge_two_node_sleep",
    "evaluate_spatial_gagge",
    "to_ladybug_data_collection",
    "IAQ_STANDARD_METADATA",
    "CarbonflyIAQResult",
    "evaluate_co2_iaq",
    "evaluate_probe_result_iaq",
    "write_carbonfly_case",
    "check_carbonfly_solver",
    "run_carbonfly_case",
    "postprocess_carbonfly_case",
]
