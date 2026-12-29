# coding: utf-8
"""Honeybee, HB-Energy, and HB-Radiance coupling extension for Butterfly."""
from __future__ import annotations

__version__ = "0.1.0"

# Auto-extend butterfly-core when imported (matches LBT SDK convention)
import butterfly_honeybee._extend_butterfly  # noqa: F401

from .convert import hb_model_to_butterfly, hbjson_to_butterfly
from .energy import (
    EnergyCouplingReport,
    apply_energy_sql,
    read_energy_sql_variables,
)
from .properties import (
    BoundarySurfaceHoneybeeProperties,
    ModelHoneybeeProperties,
    ZoneHoneybeeProperties,
)
from .radiance import (
    RadianceCouplingReport,
    SpatialPMVResult,
    SpatialUTCIResult,
    apply_radiance_solar_flux,
    compute_spatial_pmv,
    compute_spatial_utci,
    probe_cloud_from_pts,
    probe_cloud_from_sensor_grid,
    read_radiance_results,
)

__all__ = [
    "__version__",
    "ModelHoneybeeProperties",
    "BoundarySurfaceHoneybeeProperties",
    "ZoneHoneybeeProperties",
    "hb_model_to_butterfly",
    "hbjson_to_butterfly",
    "EnergyCouplingReport",
    "apply_energy_sql",
    "read_energy_sql_variables",
    "RadianceCouplingReport",
    "SpatialUTCIResult",
    "SpatialPMVResult",
    "probe_cloud_from_sensor_grid",
    "probe_cloud_from_pts",
    "read_radiance_results",
    "apply_radiance_solar_flux",
    "compute_spatial_utci",
    "compute_spatial_pmv",
]
