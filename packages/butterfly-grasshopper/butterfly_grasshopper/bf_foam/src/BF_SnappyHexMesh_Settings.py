# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure three-stage OpenFOAM snappyHexMesh settings (castellated, snap, and
addLayers).
_
Bundles castellatedMeshControls, snapControls, explicit surfaceFeatures angles,
and optional prismatic boundary LayerSettings into a Butterfly MeshSettings
object.
-

    Args:
        block_mesh_: Optional background BlockMeshSettings from "BF Auto Mesh",
            "BF Mesh Grading", "BF BlockMesh Settings", or "BF Wind Tunnel".
            Per-axis segments are preserved.
        loc_in_mesh_: Optional Rhino Point3d inside the fluid domain to retain
            during castellated meshing.
        _castellated_: Boolean to enable the castellatedMesh stage.
            (Default: True).
        _snap_: Boolean to enable the surface snapping stage. (Default: True).
        _add_layers_: Boolean to enable the prismatic boundary layer addition
            stage. (Default: False).
        _n_layers_: Integer number of prismatic boundary layers when
            _add_layers_ is True. (Default: 3).
        _expansion_: Positive number for the boundary layer expansion ratio.
            (Default: 1.2).
        _feature_angle_: Number for the surface feature edge included angle in
            degrees for surfaceFeatures / surfaceFeatureExtract.
            (Default: 150.0 deg).
        _cells_between_: Integer number of buffer cells between consecutive
            refinement levels. (Default: 3).
        _max_global_cells_: Integer maximum global cell count limit.
            (Default: 2000000).
        _n_procs_: Integer number of MPI processors for parallel meshing.
            (Default: 1).

    Returns:
        report: Reports, errors, warnings, etc.
        mesh_settings: A Butterfly MeshSettings object configured for
            snappyHexMesh.
        snappy_settings: The underlying Butterfly SnappyHexMeshSettings object.
"""

ghenv.Component.Name = 'BF SnappyHexMesh Settings'
ghenv.Component.NickName = 'SnappyHexMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.mesh import LayerSettings, MeshSettings, SnappyHexMeshSettings
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.meshutil import block_summary, mesh_point
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)


add_layers = bool(_add_layers_) if _add_layers_ is not None else False
layers = LayerSettings(
    enabled=add_layers,
    n_surface_layers=int(_n_layers_) if _n_layers_ is not None else 3,
    expansion_ratio=float(_expansion_) if _expansion_ is not None else 1.2,
)

snappy_settings = SnappyHexMeshSettings(
    castellated_mesh=True if _castellated_ is None else bool(_castellated_),
    snap=True if _snap_ is None else bool(_snap_),
    add_layers=add_layers,
    location_in_mesh=mesh_point(loc_in_mesh_),
    max_global_cells=int(_max_global_cells_) if _max_global_cells_ is not None else 2000000,
    n_cells_between_levels=int(_cells_between_) if _cells_between_ is not None else 3,
    feature_included_angle=float(_feature_angle_) if _feature_angle_ is not None else 150.0,
    layers=layers,
)

mesh_settings = MeshSettings(
    backend='snappyHexMesh',
    block_mesh=block_mesh_.duplicate() if block_mesh_ is not None else None,
    snappy_hex_mesh=snappy_settings,
    n_processors=int(_n_procs_) if _n_procs_ is not None else 1,
)

print('SnappyHexMeshSettings(castellated={}, snap={}, layers={}, procs={})'.format(
    snappy_settings.castellated_mesh,
    snappy_settings.snap,
    snappy_settings.add_layers,
    mesh_settings.n_processors,
))
if mesh_settings.block_mesh is not None:
    print('\n'.join(block_summary(mesh_settings.block_mesh)))
