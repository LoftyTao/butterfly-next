# coding: utf-8
"""Dictionary-to-object deserializer dispatching core Butterfly domain types (LBT parity)."""
from . import boundarycondition as _bc
from . import mesh as _mesh
from . import probe as _probe
from . import result as _result
from . import solver as _solver
from .iaq import IAQResult
from .model import Model
from .refinement import RefinementRegion
from .room import Room
from .surface import BoundarySurface
from .zone import Zone

_OBJECT_MAP = {
    'Model': Model,
    'BoundarySurface': BoundarySurface,
    'Face': BoundarySurface,
    'Zone': Zone,
    'Room': Room,
    'RefinementRegion': RefinementRegion,
    'ProbeCloud': _probe.ProbeCloud,
    'CuttingPlane': _probe.CuttingPlane,
    'IsoSurface': _probe.IsoSurface,
    'PatchSample': _probe.PatchSample,
    'StreamLines': _probe.StreamLines,
    'PostProcessSettings': _probe.PostProcessSettings,
    'ProbeResult': _result.ProbeResult,
    'MeshResult': _result.MeshResult,
    'WindComfortResult': _result.WindComfortResult,
    'SimulationResult': _result.SimulationResult,
    'IAQResult': IAQResult,
    'MeshSettings': _mesh.MeshSettings,
    'BlockMeshSettings': _mesh.BlockMeshSettings,
    'SnappyHexMeshSettings': _mesh.SnappyHexMeshSettings,
    'CFMeshSettings': _mesh.CFMeshSettings,
    'LayerSettings': _mesh.LayerSettings,
    'MeshQualityThresholds': _mesh.MeshQualityThresholds,
    'MeshQualityReport': _mesh.MeshQualityReport,
    'SolverSettings': _solver.SolverSettings,
    'FluidProperties': _solver.FluidProperties,
    'SolidMaterial': _solver.SolidMaterial,
    'RegionSpec': _solver.RegionSpec,
    'MultiRegionSettings': _solver.MultiRegionSettings,
    'OutdoorWindRecipe': _solver.OutdoorWindRecipe,
    'IndoorAirflowRecipe': _solver.IndoorAirflowRecipe,
    'IndoorBuoyancyRecipe': _solver.IndoorBuoyancyRecipe,
    'IndoorCO2Recipe': _solver.IndoorCO2Recipe,
}


def dict_to_object(data, raise_exception=True):
    """Deserialize a Butterfly dictionary into its corresponding Python domain object.

    Supports ``Model``, ``BoundarySurface``/``Face``, ``Zone``, ``Room``,
    ``RefinementRegion``, probe/result/mesh/solver objects, all ``BoundaryCondition``
    subclasses, and all ``TurbulenceModel`` subclasses.

    Args:
        data: Dictionary containing a ``'type'`` discriminator key.
        raise_exception: If True (default), raise ``ValueError`` for unrecognized types;
            otherwise return ``None``.

    Returns:
        Reconstructed Butterfly object (or ``None`` if unrecognized and
        ``raise_exception=False``).
    """
    if not isinstance(data, dict) or 'type' not in data:
        raise ValueError('Butterfly dictionary lacks required "type" key.')

    obj_type = data['type']
    if obj_type == 'Face':
        patched = dict(data)
        patched['type'] = 'BoundarySurface'
        return BoundarySurface.from_dict(patched)
    if obj_type in _OBJECT_MAP:
        return _OBJECT_MAP[obj_type].from_dict(data)
    if obj_type in _bc._BC_REGISTRY:
        return _bc.BoundaryCondition.from_dict(data)
    if obj_type in _solver._TURB_REGISTRY:
        return _solver.TurbulenceModel.from_dict(data)

    if raise_exception:
        raise ValueError('{!r} is not a recognized butterfly object type.'.format(obj_type))
    return None


__all__ = ['dict_to_object']
