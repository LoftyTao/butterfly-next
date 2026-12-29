# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a solid RegionSpec and SolidMaterial for OpenFOAM v13 foamMultiRun
conjugate heat transfer (CHT) cases.
_
Defines a solid thermal conduction region (OpenFOAM v13 heSolidThermo / solid
solver) from a Rhino Brep, Mesh, or Box bounding volume (converted to SI
metres), preset or custom thermophysical properties (rho, Cv, kappa), initial
temperature, optional fixed outer-boundary temperature, and optional
coupled-interface heat flux.
-

    Args:
        _name: Text identifier for the solid region (for example,
            "ground_solid" or "wall_solid").
        _geo: A Rhino Brep, Mesh, or Box defining the solid region bounding
            volume (converted to SI metres using active Rhino document units).
        _material_: Optional preset material name or existing Butterfly
            SolidMaterial object. Choose from:
            * concrete (default)
            * asphalt
            * brick
            * soil
            * insulation
            * wood
            * steel
        density_: Optional positive number for custom density rho in kg/m3,
            overriding the preset.
        cp_: Optional positive number for custom specific heat capacity Cv in
            J/(kg*K), overriding the preset.
        kappa_: Optional positive number for custom thermal conductivity kappa
            in W/(m*K), overriding the preset.
        _init_temp_c_: Optional number for initial solid temperature in degrees
            Celsius. (Default: 20.0 C).
        outer_temp_c_: Optional number for fixed outer-boundary temperature in
            degrees Celsius. Omit for adiabatic zeroGradient outer boundaries.
        heat_flux_: Optional number for coupled-interface surface heat flux qs
            in W/m2 (for example, absorbed solar flux on ground or facades).

    Returns:
        report: Reports, errors, warnings, etc.
        region: A Butterfly RegionSpec (solver="solid") ready for
            "BF MultiRegion Recipe".
        material: The configured Butterfly SolidMaterial object.
"""

ghenv.Component.Name = 'BF Solid Region'
ghenv.Component.NickName = 'SolidRegion'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

try:
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.mesh import Mesh3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.geometry import BoundingBox3D
    from butterfly.solver import RegionSpec, SolidMaterial
    from butterfly.typing import clean_identifier, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        format_success_report,
        format_waiting_report,
    )
    from butterfly_grasshopper.rhinoutil import coerce_geometry
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import conversion_to_meters
    from ladybug_rhino.grasshopper import all_required_inputs
    from ladybug_rhino.togeometry import to_face3d, to_mesh3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


_MATERIAL_PRESETS = {
    'concrete': SolidMaterial.concrete,
    'asphalt': SolidMaterial.asphalt,
    'brick': SolidMaterial.brick,
    'soil': SolidMaterial.soil,
    'insulation': SolidMaterial.insulation,
    'wood': SolidMaterial.wood,
    'steel': SolidMaterial.steel,
}


def _extract_bbox_si(geo_item, scale):
    """Extract an axis-aligned ((xmin, ymin, zmin), (xmax, ymax, zmax)) box in SI meters."""
    geo_val = coerce_geometry(geo_item)
    if isinstance(geo_val, BoundingBox3D):
        mn = (geo_val.min_point.x, geo_val.min_point.y, geo_val.min_point.z)
        mx = (geo_val.max_point.x, geo_val.max_point.y, geo_val.max_point.z)
    elif isinstance(geo_val, (Mesh3D, Face3D)) or (
        hasattr(geo_val, 'min') and hasattr(geo_val, 'max')
        and hasattr(geo_val.min, 'x') and hasattr(geo_val.max, 'x')
    ):
        mn = (geo_val.min.x, geo_val.min.y, geo_val.min.z)
        mx = (geo_val.max.x, geo_val.max.y, geo_val.max.z)
    elif hasattr(geo_val, 'GetBoundingBox'):
        rbox = geo_val.GetBoundingBox(True)
        mn = (float(rbox.Min.X), float(rbox.Min.Y), float(rbox.Min.Z))
        mx = (float(rbox.Max.X), float(rbox.Max.Y), float(rbox.Max.Z))
    elif (
        isinstance(geo_val, (list, tuple))
        and len(geo_val) == 2
        and isinstance(geo_val[0], (list, tuple))
        and isinstance(geo_val[1], (list, tuple))
        and len(geo_val[0]) == 3
        and len(geo_val[1]) == 3
    ):
        mn = (float(geo_val[0][0]), float(geo_val[0][1]), float(geo_val[0][2]))
        mx = (float(geo_val[1][0]), float(geo_val[1][1]), float(geo_val[1][2]))
    else:
        try:
            m3d = to_mesh3d(geo_val)
            mn = (m3d.min.x, m3d.min.y, m3d.min.z)
            mx = (m3d.max.x, m3d.max.y, m3d.max.z)
        except Exception:
            faces = to_face3d(geo_val)
            pts = []
            for f in faces:
                pts.extend(f.vertices)
            bb = BoundingBox3D.from_points(pts)
            mn = (bb.min_point.x, bb.min_point.y, bb.min_point.z)
            mx = (bb.max_point.x, bb.max_point.y, bb.max_point.z)

    min_xyz = (float(mn[0]) * scale, float(mn[1]) * scale, float(mn[2]) * scale)
    max_xyz = (float(mx[0]) * scale, float(mx[1]) * scale, float(mx[2]) * scale)
    return (min_xyz, max_xyz)


region = None
material = None

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Solid Region',
        ['_name', '_geo'],
        'Connect a solid region name (e.g. "ground_solid") to _name and a Rhino Brep/Mesh/Box to _geo.',
    ))
else:
    reg_name = clean_identifier(str(_name).strip())

    # Resolve base SolidMaterial from preset name or SolidMaterial object
    mat_in = globals().get('_material_')
    if isinstance(mat_in, SolidMaterial):
        base_mat = mat_in.duplicate()
    elif mat_in is None or (is_text(mat_in) and not mat_in.strip()):
        base_mat = SolidMaterial.concrete()
    elif is_text(mat_in):
        mat_key = mat_in.strip().lower()
        factory = _MATERIAL_PRESETS.get(mat_key)
        if factory is None:
            raise ValueError(
                'Unknown solid material preset {!r}. Choose from: {}'.format(
                    mat_in, ', '.join(sorted(_MATERIAL_PRESETS.keys()))
                )
            )
        base_mat = factory()
    else:
        raise TypeError(
            '_material_ must be a preset name or Butterfly SolidMaterial. Got {}.'.format(
                type(mat_in)
            )
        )

    rho_in = globals().get('density_')
    cp_in = globals().get('cp_')
    kappa_in = globals().get('kappa_')
    if rho_in is not None or cp_in is not None or kappa_in is not None:
        material = SolidMaterial(
            identifier=base_mat.identifier,
            density=float(rho_in) if rho_in is not None else base_mat.density,
            specific_heat=float(cp_in) if cp_in is not None else base_mat.specific_heat,
            thermal_conductivity=float(kappa_in) if kappa_in is not None else base_mat.thermal_conductivity,
            mol_weight=base_mat.mol_weight,
            emissivity=base_mat.emissivity,
        )
    else:
        material = base_mat

    conv = float(conversion_to_meters())
    scale = conv if conv > 0.0 else 1.0
    cell_zone_box = _extract_bbox_si(_geo, scale)

    init_t_in = globals().get('_init_temp_c_')
    outer_t_in = globals().get('outer_temp_c_')
    flux_in = globals().get('heat_flux_')

    init_temp_k = (float(init_t_in) + 273.15) if init_t_in is not None else 293.15
    outer_temp_k = (float(outer_t_in) + 273.15) if outer_t_in is not None else None
    heat_flux = float(flux_in) if flux_in is not None else None

    region = RegionSpec(
        name=reg_name,
        solver='solid',
        solid_material=material,
        initial_temperature_k=init_temp_k,
        cell_zone_box=cell_zone_box,
        outer_temperature_k=outer_temp_k,
        surface_heat_flux_w_m2=heat_flux,
    )

    summary_lines = [
        'Region: {} (solver="solid")'.format(region.name),
        'Material: {} (rho={} kg/m3, Cv={} J/(kg*K), kappa={} W/(m*K))'.format(
            material.identifier,
            material.density,
            material.specific_heat,
            material.thermal_conductivity,
        ),
        'CellZone box [m]: min=({:.3f}, {:.3f}, {:.3f}) max=({:.3f}, {:.3f}, {:.3f})'.format(
            cell_zone_box[0][0], cell_zone_box[0][1], cell_zone_box[0][2],
            cell_zone_box[1][0], cell_zone_box[1][1], cell_zone_box[1][2],
        ),
        'Initial T: {:.2f} C ({:.2f} K)'.format(init_temp_k - 273.15, init_temp_k),
    ]
    if outer_temp_k is not None:
        summary_lines.append(
            'Outer boundary T: {:.2f} C ({:.2f} K)'.format(outer_temp_k - 273.15, outer_temp_k)
        )
    else:
        summary_lines.append('Outer boundary T: adiabatic (zeroGradient)')
    if heat_flux is not None:
        summary_lines.append('Coupled interface heat flux qs: {:.2f} W/m2'.format(heat_flux))

    print(format_success_report(
        'BF Solid Region',
        summary_lines,
        next_step='Connect region to BF MultiRegion Recipe (_solid_regions).',
    ))
