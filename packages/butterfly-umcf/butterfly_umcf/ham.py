"""Parametric coupled air / porous solid / vegetation writer for OpenFOAM 13.

Generates self-contained OpenFOAM Foundation 13 cases for the ``bfUrbanHAM``
solver directly from pure-Python ``ladybug-geometry`` objects (``Polyface3D``,
``Mesh3D``, ``Face3D``, ``Point3D`` — bridged from native Rhino/Grasshopper
geometry via ``ladybug-rhino`` or constructed directly in Python), physical
material layers, and meteorological data (built-in Zurich summer preset or
Ladybug EPW files). No raw OpenFOAM dictionary JSON blobs or upstream tutorial
folders are required.
"""
import base64
import math
from pathlib import Path
import re

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly_openfoam.case_steps import validate_steps

SOLVER = "bfUrbanHAM"
# The previous HAM-only build is still usable when no solver bundle is active.
HAM_ROOT = '${BUTTERFLY_SOLVERS_ROOT:-$HOME/.local/share/butterfly-next/ham13-5da4b3a}'

# Built-in UMCF porous building & soil material presets (dry density kg/m3,
# specific heat J/(kg K), dry thermal conductivity W/(m K), moisture slope).
HAM_MATERIAL_PRESETS = {
    "Hamstad5Brick": {
        "density": 1600.0,
        "capacity": 1000.0,
        "conductivity": 0.682,
        "moisture": 0.0,
    },
    "Soil": {
        "density": 1150.0,
        "capacity": 650.0,
        "conductivity": 1.5,
        "moisture": 0.0,
    },
    "Hamstad5Insulation": {
        "density": 73.9,
        "capacity": 1000.0,
        "conductivity": 0.034,
        "moisture": 0.0,
    },
    "HamstadConcrete": {
        "density": 1980.0,
        "capacity": 820.0,
        "conductivity": 1.35,
        "moisture": 0.0,
    },
    "Concrete": {
        "density": 2300.0,
        "capacity": 880.0,
        "conductivity": 1.6,
        "moisture": 0.0,
    },
    "Asphalt": {
        "density": 2100.0,
        "capacity": 920.0,
        "conductivity": 0.75,
        "moisture": 0.0,
    },
    "Wood": {
        "density": 550.0,
        "capacity": 1600.0,
        "conductivity": 0.14,
        "moisture": 0.0,
    },
    "Plaster": {
        "density": 1400.0,
        "capacity": 1000.0,
        "conductivity": 0.5,
        "moisture": 0.0,
    },
}

# Built-in 24-hour Zurich summer reference forcing (25 hourly points, 0..86400 s),
# matching the meteorological boundary conditions of the UMCF tutorial suite.
ZURICH_SUMMER_24H = {
    "times": [3600 * h for h in range(25)],
    "Tambient": [
        286.5572, 285.769035, 285.1564905, 284.7420286, 284.6171755,
        284.730884, 285.1078768, 285.7077203, 286.5163272, 287.4314454,
        288.4290347, 289.4457062, 290.3588625, 291.1801675, 291.8112707,
        292.1874569, 292.3362322, 292.2228732, 291.8622437, 291.2418078,
        290.4575216, 289.5137459, 288.510519, 287.4982296, 286.5572,
    ],
    "wambient": [
        0.007612289, 0.00744764, 0.007317493, 0.007234193, 0.00720554,
        0.007234193, 0.007317493, 0.00744764, 0.007612289, 0.007795764,
        0.007980991, 0.008152011, 0.008296523, 0.008407589, 0.008483736,
        0.008527242, 0.008541273, 0.008527242, 0.008483736, 0.008407589,
        0.008296523, 0.008152011, 0.007980991, 0.007795764, 0.007612289,
    ],
    "IDN": [
        0.0, 0.0, 0.0, 0.0, 0.0,
        39.6313696684973, 426.648046551106, 635.274602195092, 742.703353938542,
        803.438263599227, 839.09596099618, 859.210136913615, 868.183855842073,
        867.764220533819, 857.872456789, 836.56847704308, 799.118996088052,
        735.282218114877, 621.633886776515, 398.69101514532, 15.3402501019625,
        0.0, 0.0, 0.0, 0.0,
    ],
    "Idif": [
        0.0, 0.0, 0.0, 0.0, 0.0,
        5.31060353557864, 57.1708382378482, 85.1267966941423, 99.5222494277647,
        107.660727322296, 112.438858773488, 115.134158346424, 116.336636682838,
        116.280405551532, 114.954909209726, 112.100175923773, 107.081945475799,
        98.5278172273936, 83.298940828053, 53.4245960294729, 2.05559351366297,
        0.0, 0.0, 0.0, 0.0,
    ],
    "sunPosVector": [
        (-0.1088158501, 0.9397063036, -0.3242085343),
        (0.1306587458, 0.9375906617, -0.3222608312),
        (0.361229164, 0.8899477701, -0.278399816),
        (0.5671824117, 0.8000244133, -0.1956145442),
        (0.7344831154, 0.6739487195, -0.0795466954),
        (0.8517300085, 0.5203125387, 0.0618938984),
        (0.9109329091, 0.3495859228, 0.2190682944),
        (0.9080572374, 0.1734036087, 0.3812653173),
        (0.8432989655, 0.0037721297, 0.537431508),
        (0.7210712628, -0.1477484091, 0.6769243987),
        (0.5497037451, -0.2708321334, 0.7902377795),
        (0.3408748256, -0.3570910908, 0.8696495306),
        (0.1088158501, -0.4006468759, 0.9097478725),
        (-0.1306587458, -0.3985312339, 0.9078001695),
        (-0.361229164, -0.3508883424, 0.8639391542),
        (-0.5671824117, -0.2609649856, 0.7811538825),
        (-0.7344831154, -0.1348892917, 0.6650860337),
        (-0.8517300085, 0.018746889, 0.5236454399),
        (-0.9109329091, 0.1894735049, 0.3664710439),
        (-0.9080572374, 0.3656558191, 0.204274021),
        (-0.8432989655, 0.535287298, 0.0481078303),
        (-0.7210712628, 0.6868078368, -0.0913850605),
        (-0.5497037451, 0.8098915611, -0.2046984412),
        (-0.3408748256, 0.8961505185, -0.2841101924),
        (-0.1088158501, 0.9397063036, -0.3242085343),
    ],
    "cloudCover": [0.0] * 25,
}


def name(value):
    """Validate an OpenFOAM identifier."""
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9.-]*", value) or ".." in value:
        raise ValueError("Invalid OpenFOAM identifier: " + str(value))
    return value


def number(x, low=0.0, allow_zero=False):
    """Validate and format a finite physical scalar."""
    x = float(x)
    if not math.isfinite(x) or x < low or (x == low and not allow_zero):
        raise ValueError("Invalid physical parameter: {}".format(x))
    return "{:.14g}".format(x)


def vector(values):
    """Format an OpenFOAM vector / list literal."""
    return "(" + " ".join(str(i) for i in values) + ")"


def dictionary(path, text, kind="dictionary", obj=None):
    """Write an OpenFOAM ASCII dictionary file with standard FoamFile header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "FoamFile\n{\n    format ascii;\n    version 2.0;\n"
        f"    class {name(kind)};\n    object {name(obj or path.name)};\n}}\n\n"
    )
    path.write_text(header + text.strip() + "\n", encoding="utf-8")


def _specific_humidity(temp_c, rel_humid_pct, pressure_pa=101325.0):
    """Compute humidity ratio w (kg/kg) from dry-bulb T (C) and RH (%)."""
    es = 610.94 * math.exp(17.625 * temp_c / (temp_c + 243.04))
    ea = max(0.0, min(100.0, rel_humid_pct)) / 100.0 * es
    denom = max(pressure_pa - ea, 1000.0)
    return 0.62198 * ea / denom


def _wind_flow_vector(wind_dir_deg):
    """Convert meteorological wind direction (deg, 0=N, 270=W) into flow vector (ux, uy, 0)."""
    rad = math.radians(float(wind_dir_deg))
    # Meteorological direction is where wind comes FROM; flow travels in opposite direction.
    ux = -math.sin(rad)
    uy = -math.cos(rad)
    mag = math.hypot(ux, uy) or 1.0
    ux, uy = ux / mag, uy / mag
    if abs(ux) < 1e-12:
        ux = 0.0
    if abs(uy) < 1e-12:
        uy = 0.0
    return (ux, uy, 0.0)


def _expand_25(series, default_series):
    """Normalize a scalar or hourly list into 25 hourly points (0..24)."""
    if series is None:
        return list(default_series)
    if isinstance(series, (int, float)):
        return [float(series)] * 25
    vals = [float(v) for v in series]
    if not vals:
        return list(default_series)
    if len(vals) == 1:
        return [vals[0]] * 25
    if len(vals) == 24:
        return vals + [vals[0]]
    if len(vals) >= 25:
        return vals[:25]
    # Linearly pad by repeating the last value
    return vals + [vals[-1]] * (25 - len(vals))


def _resolve_weather(weather):
    """Build 25-point hourly meteorological tables from preset, EPW, and overrides."""
    base = {
        "times": list(ZURICH_SUMMER_24H["times"]),
        "Tambient": list(ZURICH_SUMMER_24H["Tambient"]),
        "wambient": list(ZURICH_SUMMER_24H["wambient"]),
        "IDN": list(ZURICH_SUMMER_24H["IDN"]),
        "Idif": list(ZURICH_SUMMER_24H["Idif"]),
        "sunPosVector": list(ZURICH_SUMMER_24H["sunPosVector"]),
        "cloudCover": list(ZURICH_SUMMER_24H["cloudCover"]),
    }

    epw_file = weather.get("epw_file")
    if epw_file:
        from ladybug.epw import EPW
        from ladybug.sunpath import Sunpath

        epw = EPW(str(epw_file))
        month = int(weather.get("start_month", 7))
        day = int(weather.get("start_day", 21))
        # Calculate day-of-year start index (0-based hour of year)
        mdays = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
        doy_idx = sum(mdays[: max(0, min(month - 1, 11))]) + max(0, min(day - 1, 30))
        start_hoy = (doy_idx * 24) % 8760
        sp = Sunpath.from_location(epw.location)

        temps, humids, idns, idifs, suns, clouds = [], [], [], [], [], []
        for h in range(25):
            idx = (start_hoy + h) % 8760
            t_c = float(epw.dry_bulb_temperature[idx])
            rh = float(epw.relative_humidity[idx])
            p_pa = float(epw.atmospheric_station_pressure[idx]) or 101325.0
            temps.append(t_c + 273.15)
            humids.append(_specific_humidity(t_c, rh, p_pa))
            idns.append(max(0.0, float(epw.direct_normal_radiation[idx])))
            idifs.append(max(0.0, float(epw.diffuse_horizontal_radiation[idx])))
            cc = float(epw.total_sky_cover[idx]) / 10.0 if epw.total_sky_cover else 0.0
            clouds.append(max(0.0, min(1.0, cc)))
            sun = sp.calculate_sun(month, day, float(h % 24))
            # OpenFOAM sunPosVector points FROM ground TOWARD sun; Ladybug sun_vector points FROM sun TOWARD ground
            sv = sun.sun_vector
            suns.append((-float(sv.x), -float(sv.y), -float(sv.z)))
        base.update(
            Tambient=temps,
            wambient=humids,
            IDN=idns,
            Idif=idifs,
            sunPosVector=suns,
            cloudCover=clouds,
        )

    # Apply explicit user hourly/scalar overrides (e.g. wired from LB Import EPW)
    if weather.get("air_temp") is not None:
        raw_t = _expand_25(weather["air_temp"], [t - 273.15 for t in base["Tambient"]])
        # Accept Celsius (< 150) or Kelvin (>= 150)
        base["Tambient"] = [v + 273.15 if v < 150.0 else v for v in raw_t]
    if weather.get("rel_humid") is not None:
        rhs = _expand_25(weather["rel_humid"], [50.0] * 25)
        base["wambient"] = [
            _specific_humidity(t_k - 273.15, rh)
            for t_k, rh in zip(base["Tambient"], rhs)
        ]
    if weather.get("direct_rad") is not None:
        base["IDN"] = [max(0.0, v) for v in _expand_25(weather["direct_rad"], base["IDN"])]
    if weather.get("diffuse_rad") is not None:
        base["Idif"] = [max(0.0, v) for v in _expand_25(weather["diffuse_rad"], base["Idif"])]

    offset = float(weather.get("offset", 0.0) or 0.0)
    if offset:
        base["Tambient"] = [t + offset for t in base["Tambient"]]

    base["wind_speed"] = float(weather.get("speed", 5.0) or 5.0)
    base["wind_dir"] = float(weather.get("wind_dir", 270.0) if weather.get("wind_dir") is not None else 270.0)
    return base


def _format_scalar_table(times, values, semicolon=True):
    lines = ["("]
    for t, v in zip(times, values):
        lines.append(f"( {int(t)} {float(v):.12g} )")
    lines.append(");" if semicolon else ")")
    return "\n".join(lines)


def _format_vector_table(times, vectors):
    lines = ["("]
    for t, (vx, vy, vz) in zip(times, vectors):
        lines.append(f"( {int(t)} ( {vx:.10g} {vy:.10g} {vz:.10g} ) )")
    lines.append(")")
    return "\n".join(lines)


def _material_entry(item):
    return (
        "    {\n"
        f"        name {name(item['zone'])};\n"
        f"        buildingMaterialModel {name(item['model'])};\n"
        f"        rho {number(item['density'])};\n"
        f"        cap {number(item['capacity'])};\n"
        f"        lambda1 {number(item['conductivity'])};\n"
        f"        lambda2 {number(item.get('moisture', 0.0), allow_zero=True)};\n"
        "    }"
    )


def _district_inlets(direction):
    ux, uy, _ = _wind_flow_vector(direction)
    normals = {"west": (-1, 0), "east": (1, 0), "south": (0, -1), "north": (0, 1)}
    return [s for s, (x, y) in normals.items() if ux * x + uy * y < -1e-6] or ["west"]


def _control_dict(model, is_district, wind_dir):
    solids = [name(r["name"]) for r in model["regions"] if r["role"] == "solid"]
    vegs = [name(r["name"]) for r in model["regions"] if r["role"] == "vegetation"]
    hours = int(model["hours"])
    limit = int(model["iterations"])
    if not 1 <= hours <= 24 or limit < 1:
        raise ValueError("Choose 1 to 24 whole hours and a positive iteration limit.")

    role_lines = ["    fluid (air);"]
    if solids:
        role_lines.append("    solid " + vector(solids) + ";")
    if vegs:
        role_lines.append("    vegetation " + vector(vegs) + ";")

    blending = ""
    if is_district and model.get("damping") is not None:
        blending = (
            "blending true;\nblendingCoeffs\n{\n"
            f"    dampingThickness {number(model['damping'])};\n"
            "    alphaCoeffU 0.3;\n    alphaCoeffT 0.1;\n}\n"
        )
    reference = model.get("humidity_reference_patch")
    if reference == "auto":
        reference = _district_inlets(wind_dir)[0] if is_district else "inlet"
    datum = f"humidityReferencePatch {name(reference)};\n" if reference else ""
    return f"""application {SOLVER};
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {3600 * hours};
deltaT 3600;
writeControl timeStep;
writeInterval 1;
purgeWrite 0;
writeFormat ascii;
writePrecision {8 if is_district else 6};
writeCompression on;
timeFormat general;
timePrecision 12;
runTimeModifiable true;
initialSolidTimestepFactor 0.001666667;
minDeltaT 1e-6;
maxDeltaT {number(model['max_solid_step'])};
minFluidIteration 0;
maxFluidIteration {limit};
pcEqnForm pc-based;
{datum}{blending}regions
{{
{chr(10).join(role_lines)}
}}"""


def _air_thermophysical(p_ref=1e5):
    return f"""thermoType
{{
    type            heRhoThermo;
    mixture         pureMixture;
    transport       const;
    thermo          hConst;
    equationOfState incompressiblePerfectGas;
    specie          specie;
    energy          sensibleEnthalpy;
}}

mixture
{{
    specie
    {{
        molWeight       28.9;
    }}
    thermodynamics
    {{
        Cp              1000;
        Hf              0;
    }}
    transport
    {{
        mu              1.8e-5;
        Pr              0.7;
    }}
    equationOfState
    {{
        pRef            {number(p_ref)};
    }}
}}"""


def _air_momentum_transport(controls=None):
    controls = controls or {}
    closure = controls.get("model", "kEpsilon")
    if closure not in ("kEpsilon", "RNGkEpsilon", "realizableKE"):
        raise ValueError("bfUrbanHAM requires a k-epsilon closure.")
    limit = controls.get("nut_max_coeff")
    cap = f"\n    nutMaxCoeff         {number(limit)};" if limit is not None else ""
    return f"""simulationType RAS;

RAS
{{
    RASModel            {closure};{cap}
    turbulence          on;
    printCoeffs         on;
}}"""


def _gravity_dict():
    return "dimensions      [0 1 -2 0 0 0 0];\nvalue           (0 0 -9.81);"


def _radiation_properties():
    return """radiationModel  viewFactorSky;

viewFactorSkyCoeffs
{
    smoothing true;
    constantEmissivity true;
}

solverFreq 1;
absorptionEmissionModel none;
scatterModel none;"""


def _solar_load_properties():
    return """solarLoadModel  directAndDiffuse;

directAndDiffuseCoeffs
{
    smoothing true;
    constantAlbedo true;
}

solverFreq 1;
solarLoadAbsorptionEmissionModel none;
solarLoadScatterModel none;"""


def _view_factors_dict(patch_names):
    lines = [
        "writeFacesAgglomeration   true;",
        "writeViewFactorMatrix   true;",
        "debug                     1;",
        "dumpRays                  false;",
        "maxDynListLength          10000000;",
        "skyPosVector              (0 0 1);",
    ]
    for pname in patch_names:
        if pname in ("inlet", "outlet", "side1", "side2", "west", "east", "north", "south"):
            n_coarse, angle = 10, 10
        elif pname == "air_to_vegetation":
            n_coarse, angle = 100, 150
        elif pname in ("buildings",):
            n_coarse, angle = 100, 10
        else:
            n_coarse, angle = 50, 10
        lines.append(
            f"{pname}\n{{\n    nFacesInCoarsestLevel     {n_coarse};\n    featureAngle              {angle};\n}}"
        )
    return "\n".join(lines)


def _grass_properties(patches, lai):
    patch_block = "\n        ".join(name(p) for p in patches)
    return f"""grassModel  simpleGrass;

simpleGrassCoeffs
{{
    grassPatches
    (
        {patch_block}
    );

    Cd 0.2;
    LAI {number(lai)};
    LAD 20;
    nEvapSides 1;
    beta 0.5;
    betaLW 1000;
    albedoSoil 0.4;
}}

solverFreq 1;"""


def _vegetation_properties(kc=0.5):
    return f"""vegetationModel     simplifiedVegetation;

simplifiedVegetationCoeffs
{{
    a1                  a1     [1 0 -3 0 0 0 0] 169;
    a2                  a2     [1 0 -3 0 0 0 0] 18;
    a3                  a3     [1 -1 -2 0 0 0 0] 0.005;
    D0                  D0     [1 -1 -2 0 0 0 0] 1.2;
    C                   C      [0 -1 0.5 0 0 0 0] 131.035;
    betaP               betaP  [0 0 0 0 0 0 0] 1.0;
    betaD               betaD  [0 0 0 0 0 0 0] 5.1;
    H                   H      [0 1 0 0 0 0 0] 1.5;
    kc                  kc     [0 0 0 0 0 0 0] {number(kc)};
    l                   l      [0 1 0 0 0 0 0] 0.1;
    rsMin               rsMin  [0 -1 1 0 0 0 0] 150;
    Rg0                 Rg0    [1 0 -3 0 0 0 0] 800;
    Rl0                 Rl0    [1 0 -3 0 0 0 0] 350;
    nEvapSides          nEvapSides [0 0 0 0 0 0 0] 1;
}}"""


def _air_fv_schemes(has_lad=False, *, upwind=False):
    interp_extra = "\n    LAD             cell;" if has_lad else ""
    u_scheme = "upwind" if upwind else "linearUpwind grad(U)"
    h_scheme = "upwind" if upwind else "limitedLinear 1"
    return f"""ddtSchemes
{{
    default         steadyState;
}}

gradSchemes
{{
    default         Gauss linear;
    grad(U)         cellLimited Gauss linear {1 if upwind else 0.5};
}}

divSchemes
{{
    default         none;
    div(phi,U)      bounded Gauss {u_scheme};
    div(phi,h)      bounded Gauss {h_scheme};
    div(phi,e)      bounded Gauss upwind;
    div(phi,K)      bounded Gauss upwind;
    div(phi,Ekp)    bounded Gauss upwind;
    div(phi,k)      bounded Gauss upwind;
    div(phi,epsilon) bounded Gauss upwind;
    div(phi,w)      bounded Gauss upwind;
    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;
}}

laplacianSchemes
{{
    default         Gauss linear limited 0.333;
}}

interpolationSchemes
{{
    default         linear;{interp_extra}
}}

snGradSchemes
{{
    default         limited 0.333;
}}

fluxRequired
{{
    default         no;
    p_rgh;
}}"""


def _air_fv_solution(relaxed=True, has_veg=False, controls=None):
    controls = controls or {}
    relax = controls.get("relaxation_factors") or {}
    targets = controls.get("residual_controls") or {}

    def factor(field, default):
        value = float(relax.get(field, default))
        if not 0 < value <= 1:
            raise ValueError(f"Invalid relaxation factor for {field}")
        return number(value)

    def target(field, default="1e-4"):
        return number(targets[field]) if field in targets else default

    k_limit = target("k")
    epsilon_limit = target("epsilon", k_limit)
    turb_limits = (f'"(k|epsilon|omega)" {k_limit};' if k_limit == epsilon_limit else
                   f"k               {k_limit};\n        epsilon         {epsilon_limit};")
    linear = controls.get("linear_tolerance")
    pressure_tol = number(linear) if linear is not None else "1e-9"
    other_tol = number(linear) if linear is not None else "1e-12"
    tl_res = "\n        Tl 1e-4;" if has_veg else ""
    tl_rel = "\n    Tl  0.3;" if has_veg else ""
    return f"""solvers
{{
    p_rgh
    {{
        solver           GAMG;
        tolerance        {pressure_tol};
        relTol           0.01;
        smoother         DICGaussSeidel;
        cacheAgglomeration true;
        nCellsInCoarsestLevel 10;
        agglomerator     faceAreaPair;
        mergeLevels      1;
        maxIter          100;
    }}

    "(U|k|epsilon|w)"
    {{
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       {other_tol};
        relTol          0.01;
    }}

    "(h|e)"
    {{
        solver          PBiCGStab;
        preconditioner  DILU;
        tolerance       {other_tol};
        relTol          0.01;
        minIter         1;
        maxIter         100;
    }}
}}

SIMPLE
{{
    nNonOrthogonalCorrectors 0;

    residualControl
    {{
        p_rgh           {target("p_rgh", "1e-3")};
        U               {target("U")};
        "(h|e)"         {target("h")};
        w               {target("w")};
        {turb_limits}{tl_res}
    }}
}}

relaxationFactors
{{{tl_rel}
    fields
    {{
        rho             1.0;
        p_rgh           {factor("p_rgh", 0.5)};
    }}
    equations
    {{
        U               {factor("U", 0.4 if relaxed else 0.7)};
        "(h|e)"         {factor("h", 0.5 if relaxed else 0.9)};
        k               {factor("k", 0.5)};
        epsilon         {factor("epsilon", 0.5)};
        w               {factor("w", 0.9)};
    }}
}}"""


def _air_fv_constraints():
    return """limitp
{
    type            limitPressure;
    p               p_rgh;
    minFactor       0.8;
    maxFactor       1.2;
}

limitTemperature
{
    type            limitTemperature;
    active          true;
    cellZone all;
    min             240;
    max             360;
}"""


def _solid_fv_schemes():
    return """ddtSchemes
{
    default         Euler;
}

gradSchemes
{
    default         Gauss linear;
}

divSchemes
{
    default         none;
}

laplacianSchemes
{
    default             none;
    laplacian(Krel,pc) Gauss linear corrected;
}

interpolationSchemes
{
    default         linear;
}

snGradSchemes
{
    default         uncorrected;
}

fluxRequired
{
    default         no;
}"""


def _solid_fv_solution():
    return """solvers
{
    pc
    {
        solver          PCG;
        preconditioner  DIC;
        tolerance       1e-10;
        relTol          0;
        minIter         1;
    }

    Ts
    {
        solver          PCG;
        preconditioner  DIC;
        tolerance       1e-10;
        relTol          0;
        minIter         1;
    }
}"""


def _veg_fv_schemes():
    return _air_fv_schemes(has_lad=False).replace(
        "div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;",
        "div((muEff*dev2(T(grad(U))))) Gauss linear;",
    )


def _veg_fv_solution():
    return """solvers
{
    p_rgh
    {
        solver           GAMG;
        tolerance        1e-9;
        relTol           0.01;
        smoother         DIC;
        cacheAgglomeration true;
        nCellsInCoarsestLevel 10;
        agglomerator     faceAreaPair;
        mergeLevels      1;
        maxIter          100;
    }

    "(U|k|epsilon|w)"
    {
        solver          PBiCG;
        preconditioner  DILU;
        tolerance       1e-12;
        relTol          0.01;
    }

    "(h|e)"
    {
        solver          PBiCG;
        preconditioner  DILU;
        tolerance       1e-12;
        relTol          0.01;
        minIter         1;
        maxIter         100;
    }
}

SIMPLE
{
    nNonOrthogonalCorrectors 0;
    residualControl
    {
        p_rgh           1e-3;
        U               1e-3;
        h               1e-3;
        w               1e-3;
        "(k|epsilon|omega)" 1e-3;
    }
}

relaxationFactors
{
    fields
    {
        rho             1.0;
        p_rgh           0.5;
    }
    equations
    {
        U               0.7;
        "(h|e)"         0.95;
        k               0.5;
        epsilon         0.5;
        w               0.95;
    }
}"""


def _render_patch_block(patches):
    parts = []
    for pname, body in patches.items():
        indented = "\n".join("        " + line for line in body.strip().splitlines())
        parts.append(f"    {pname}\n    {{\n{indented}\n    }}")
    return "\n".join(parts)


def _write_field(path, dimensions, internal, patches, kind="volScalarField", header_include=None):
    inc = f'    #include "{header_include}"\n\n' if header_include else ""
    body = (
        f"dimensions      {dimensions};\n\n"
        f"internalField   {internal};\n\n"
        f"boundaryField\n{{\n{inc}{_render_patch_block(patches)}\n}}"
    )
    dictionary(path, body, kind=kind)


# ---------------------------------------------------------------------------
# Mode A: Structured Conformal Street Canyon Generator (UMCF Tutorials 01-04)
# ---------------------------------------------------------------------------

def _canyon_air_blockmesh(domain_bbox, bldg_bboxes, fine=False):
    """Build the 28-block conformal street canyon mesh directly from Rhino Box bounds."""
    (xmin, ymin, zmin), (xmax, ymax, zmax) = domain_bbox
    if len(bldg_bboxes) != 2:
        raise ValueError(
            "Structured street-canyon blockMesh expects 2 building boxes "
            "(windward-side and leeward-side buildings). Use mesh_mode='snappy' "
            "for arbitrary urban district geometries."
        )
    b1, b2 = sorted(bldg_bboxes, key=lambda bb: bb[0][0])
    xs = [xmin, b1[0][0], b1[1][0], b2[0][0], b2[1][0], xmax]
    ys = [ymin, min(b1[0][1], b2[0][1]), max(b1[1][1], b2[1][1]), ymax]
    roof_z = max(b1[1][2], b2[1][2])
    zs = [zmin, roof_z, zmax]

    if not (xs[0] < xs[1] < xs[2] < xs[3] < xs[4] < xs[5]):
        raise ValueError("Buildings must sit strictly inside the domain and be separated along X.")
    if not (ys[0] < ys[1] < ys[2] < ys[3]):
        raise ValueError("Buildings must sit strictly inside the domain along Y.")
    if not (zs[0] < zs[1] < zs[2]):
        raise ValueError("Building roof elevation must lie strictly between domain floor and top.")

    # Vertex indexing: vid(ix, iy, iz) = iz * 24 + iy * 6 + ix
    def vid(ix, iy, iz):
        return iz * 24 + iy * 6 + ix

    verts = []
    for iz, z in enumerate(zs):
        for iy, y in enumerate(ys):
            for ix, x in enumerate(xs):
                verts.append(f"  ({x:.10g} {y:.10g} {z:.10g})")

    # Cell counts and grading (fine matches official tutorial; default is fast verified teaching mesh)
    if fine:
        nx = [30, 34, 34, 34, 29]
        ny = [37, 52, 37]
        nz = [34, 30]
        gx = [
            "0.01455",
            "((0.5 0.5 6.34)(0.5 0.5 0.1577))",
            "((0.5 0.5 6.34)(0.5 0.5 0.1577))",
            "((0.5 0.5 6.34)(0.5 0.5 0.1577))",
            "273.16",
        ]
        gy = ["0.00789", "((0.5 0.5 33.67)(0.5 0.5 0.0297))", "126.72"]
        gz = ["((0.5 0.5 6.34)(0.5 0.5 0.1577))", "68.73"]
    else:
        nx = [10, 14, 14, 14, 12]
        ny = [12, 22, 12]
        nz = [14, 10]
        gx = [
            "0.12",
            "((0.5 0.5 2.5)(0.5 0.5 0.4))",
            "((0.5 0.5 2.5)(0.5 0.5 0.4))",
            "((0.5 0.5 2.5)(0.5 0.5 0.4))",
            "8.0",
        ]
        gy = ["0.1", "((0.5 0.5 4.0)(0.5 0.5 0.25))", "10.0"]
        gz = ["((0.5 0.5 2.5)(0.5 0.5 0.4))", "8.0"]

    blocks = []
    for iz in range(2):
        for iy in range(3):
            for ix in range(5):
                # Skip the two building volumes at (ix=1, iy=1, iz=0) and (ix=3, iy=1, iz=0)
                if iz == 0 and iy == 1 and ix in (1, 3):
                    continue
                v = (
                    vid(ix, iy, iz),
                    vid(ix + 1, iy, iz),
                    vid(ix + 1, iy + 1, iz),
                    vid(ix, iy + 1, iz),
                    vid(ix, iy, iz + 1),
                    vid(ix + 1, iy, iz + 1),
                    vid(ix + 1, iy + 1, iz + 1),
                    vid(ix, iy + 1, iz + 1),
                )
                blocks.append(
                    f"  hex {vector(v)} ({nx[ix]} {ny[iy]} {nz[iz]}) "
                    f"simpleGrading ({gx[ix]} {gy[iy]} {gz[iz]})"
                )

    def face_quad(a, b, c, d):
        return f"            ({a} {b} {c} {d})"

    inlet_f = [
        face_quad(vid(0, iy, iz), vid(0, iy, iz + 1), vid(0, iy + 1, iz + 1), vid(0, iy + 1, iz))
        for iz in range(2) for iy in range(3)
    ]
    outlet_f = [
        face_quad(vid(5, iy, iz), vid(5, iy + 1, iz), vid(5, iy + 1, iz + 1), vid(5, iy, iz + 1))
        for iz in range(2) for iy in range(3)
    ]
    top_f = [
        face_quad(vid(ix, iy, 2), vid(ix + 1, iy, 2), vid(ix + 1, iy + 1, 2), vid(ix, iy + 1, 2))
        for iy in range(3) for ix in range(5)
    ]
    ground_f = [
        face_quad(vid(ix, iy, 0), vid(ix, iy + 1, 0), vid(ix + 1, iy + 1, 0), vid(ix + 1, iy, 0))
        for iy in range(3) for ix in range(5)
        if not (iy == 1 and ix in (1, 2, 3))
    ]
    street_f = [face_quad(vid(2, 1, 0), vid(2, 2, 0), vid(3, 2, 0), vid(3, 1, 0))]
    leeward_f = [face_quad(vid(2, 1, 0), vid(2, 1, 1), vid(2, 2, 1), vid(2, 2, 0))]
    windward_f = [face_quad(vid(3, 1, 0), vid(3, 2, 0), vid(3, 2, 1), vid(3, 1, 1))]
    side1_f = [
        face_quad(vid(ix, 0, iz), vid(ix + 1, 0, iz), vid(ix + 1, 0, iz + 1), vid(ix, 0, iz + 1))
        for iz in range(2) for ix in range(5)
    ]
    side2_f = [
        face_quad(vid(ix, 3, iz), vid(ix, 3, iz + 1), vid(ix + 1, 3, iz + 1), vid(ix + 1, 3, iz))
        for iz in range(2) for ix in range(5)
    ]

    text = f"""convertToMeters 1;

vertices
(
{chr(10).join(verts)}
);

blocks
(
{chr(10).join(blocks)}
);

edges ();

boundary
(
    inlet
    {{
        type patch;
        faces
        (
{chr(10).join(inlet_f)}
        );
    }}
    outlet
    {{
        type patch;
        faces
        (
{chr(10).join(outlet_f)}
        );
    }}
    top
    {{
        type patch;
        faces
        (
{chr(10).join(top_f)}
        );
    }}
    ground
    {{
        type wall;
        faces
        (
{chr(10).join(ground_f)}
        );
    }}
    air_to_street
    {{
        type wall;
        faces
        (
{chr(10).join(street_f)}
        );
    }}
    air_to_windward
    {{
        type wall;
        faces
        (
{chr(10).join(windward_f)}
        );
    }}
    air_to_leeward
    {{
        type wall;
        faces
        (
{chr(10).join(leeward_f)}
        );
    }}
    side1
    {{
        type patch;
        faces
        (
{chr(10).join(side1_f)}
        );
    }}
    side2
    {{
        type patch;
        faces
        (
{chr(10).join(side2_f)}
        );
    }}
);

mergePatchPairs ();"""
    return text, {"xs": xs, "ys": ys, "zs": zs, "nx": nx, "ny": ny, "nz": nz}


def _canyon_solid_blockmesh(reg, canyon_grid, fine=False):
    """Build conformal solid region blockMeshDict & topoSetDict from box geometry and material layers."""
    rname = name(reg["name"])
    mats = reg["materials"]
    if not mats:
        raise ValueError(f"Solid HAM region '{rname}' requires at least one BF HAM Material.")

    bbox = reg.get("bbox")
    xs, ys, zs = canyon_grid["xs"], canyon_grid["ys"], canyon_grid["zs"]
    ny_canyon = 32 if not fine else 100
    n_span = 10 if not fine else 20

    # Determine orientation and interface plane from region name or box geometry
    # street lies below z = zs[0] (extruding downwards along -Z)
    # leeward lies behind x = xs[2] (extruding along -X)
    # windward lies behind x = xs[3] (extruding along +X)
    total_thick = sum(float(m.get("thickness", 0.1)) for m in mats)

    if rname == "street" or (bbox and bbox[1][2] <= zs[0] + 1e-4):
        x0 = bbox[0][0] if bbox else xs[2]
        x1 = bbox[1][0] if bbox else xs[3]
        y0 = bbox[0][1] if bbox else ys[1]
        y1 = bbox[1][1] if bbox else ys[2]
        z_top = zs[0]
        # Stack layers from top surface (z_top) downwards
        z_levels = [z_top]
        for m in mats:
            z_levels.append(z_levels[-1] - float(m.get("thickness", 0.1)))
        # Order z from bottom to top for right-handed hex blocks
        z_asc = list(reversed(z_levels))
        mats_asc = list(reversed(mats))

        verts = []
        for y in (y0, y1):
            for z in z_asc:
                for x in (x0, x1):
                    verts.append(f"  ({x:.10g} {y:.10g} {z:.10g})")
        n_z = len(z_asc)
        # vid(ix, iz, iy) = iy * (2 * n_z) + iz * 2 + ix
        def vid(ix, iz, iy):
            return iy * (2 * n_z) + iz * 2 + ix

        blocks = []
        side_faces = []
        topo_actions = []
        for k, mat in enumerate(mats_asc):
            v = (
                vid(0, k, 0), vid(1, k, 0), vid(1, k, 1), vid(0, k, 1),
                vid(0, k + 1, 0), vid(1, k + 1, 0), vid(1, k + 1, 1), vid(0, k + 1, 1),
            )
            n_lay = int(mat.get("n_layers", 10 if k == len(mats_asc) - 1 else 12))
            if not fine:
                n_lay = max(4, min(n_lay, 16))
            grad_z = "((0.5 0.5 3)(0.5 0.5 0.333333))" if k == len(mats_asc) - 1 else "0.05"
            blocks.append(f"  hex {vector(v)} ({n_span} {ny_canyon} {n_lay}) simpleGrading (1 1 {grad_z})")
            side_faces.extend([
                f"            ({vid(0, k, 0)} {vid(0, k + 1, 0)} {vid(0, k + 1, 1)} {vid(0, k, 1)})",
                f"            ({vid(1, k, 0)} {vid(1, k, 1)} {vid(1, k + 1, 1)} {vid(1, k + 1, 0)})",
                f"            ({vid(0, k, 0)} {vid(1, k, 0)} {vid(1, k + 1, 0)} {vid(0, k + 1, 0)})",
                f"            ({vid(0, k, 1)} {vid(0, k + 1, 1)} {vid(1, k + 1, 1)} {vid(1, k, 1)})",
            ])
            z_lo, z_hi = z_asc[k], z_asc[k + 1]
            zname = name(mat["zone"])
            topo_actions.append(f"""    {{
        name {zname};
        type cellSet;
        action new;
        source boxToCell;
        sourceInfo {{ box ({x0 - 0.5:.6g} {y0 - 0.5:.6g} {z_lo - 1e-4:.6g}) ({x1 + 0.5:.6g} {y1 + 0.5:.6g} {z_hi + 1e-4:.6g}); }}
    }}
    {{
        name {zname};
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set {zname}; }}
    }}""")

        top_k = n_z - 1
        bmd = f"""convertToMeters 1;
vertices
(
{chr(10).join(verts)}
);
blocks
(
{chr(10).join(blocks)}
);
edges ();
boundary
(
    {rname}_to_air
    {{
        type patch;
        faces
        (
            ({vid(0, top_k, 0)} {vid(1, top_k, 0)} {vid(1, top_k, 1)} {vid(0, top_k, 1)})
        );
    }}
    bottom
    {{
        type patch;
        faces
        (
            ({vid(0, 0, 0)} {vid(0, 0, 1)} {vid(1, 0, 1)} {vid(1, 0, 0)})
        );
    }}
    sides
    {{
        type patch;
        faces
        (
{chr(10).join(side_faces)}
        );
    }}
);
mergePatchPairs ();"""
        topo = "actions\n(\n" + "\n".join(topo_actions) + "\n);"
        return bmd, topo, "bottom"

    # Vertical canyon walls (leeward at x=xs[2] extruding -X, or windward at x=xs[3] extruding +X)
    is_leeward = rname == "leeward" or (bbox and bbox[1][0] <= xs[2] + 0.5)
    y0 = bbox[0][1] if bbox else ys[1]
    y1 = bbox[1][1] if bbox else ys[2]
    z0 = zs[0]
    z1 = zs[1]

    if is_leeward:
        x_air = xs[2]
        x_levels = [x_air]
        for m in mats:
            x_levels.append(x_levels[-1] - float(m.get("thickness", 0.09)))
        x_asc = list(reversed(x_levels))
        mats_asc = list(reversed(mats))
    else:
        x_air = xs[3]
        x_levels = [x_air]
        for m in mats:
            x_levels.append(x_levels[-1] + float(m.get("thickness", 0.09)))
        x_asc = x_levels
        mats_asc = list(mats)

    n_x = len(x_asc)
    verts = []
    for z in (z0, z1):
        for y in (y0, y1):
            for x in x_asc:
                verts.append(f"  ({x:.10g} {y:.10g} {z:.10g})")

    def vid(ix, iy, iz):
        return iz * (2 * n_x) + iy * n_x + ix

    blocks = []
    top_f, bot_f, side_f, topo_actions = [], [], [], []
    for k, mat in enumerate(mats_asc):
        v = (
            vid(k, 0, 0), vid(k + 1, 0, 0), vid(k + 1, 1, 0), vid(k, 1, 0),
            vid(k, 0, 1), vid(k + 1, 0, 1), vid(k + 1, 1, 1), vid(k, 1, 1),
        )
        n_lay = int(mat.get("n_layers", 10))
        if not fine:
            n_lay = max(4, min(n_lay, 10))
        blocks.append(
            f"  hex {vector(v)} ({n_lay} {ny_canyon} {n_span}) "
            "simpleGrading (((0.5 0.5 4)(0.5 0.5 0.25)) 1 1)"
        )
        bot_f.append(f"            ({vid(k, 0, 0)} {vid(k, 1, 0)} {vid(k + 1, 1, 0)} {vid(k + 1, 0, 0)})")
        top_f.append(f"            ({vid(k, 0, 1)} {vid(k + 1, 0, 1)} {vid(k + 1, 1, 1)} {vid(k, 1, 1)})")
        side_f.extend([
            f"            ({vid(k, 0, 0)} {vid(k + 1, 0, 0)} {vid(k + 1, 0, 1)} {vid(k, 0, 1)})",
            f"            ({vid(k, 1, 0)} {vid(k, 1, 1)} {vid(k + 1, 1, 1)} {vid(k + 1, 1, 0)})",
        ])
        x_lo, x_hi = x_asc[k], x_asc[k + 1]
        zname = name(mat["zone"])
        topo_actions.append(f"""    {{
        name {zname};
        type cellSet;
        action new;
        source boxToCell;
        sourceInfo {{ box ({x_lo - 1e-4:.6g} {y0 - 0.5:.6g} {z0 - 0.5:.6g}) ({x_hi + 1e-4:.6g} {y1 + 0.5:.6g} {z1 + 0.5:.6g}); }}
    }}
    {{
        name {zname};
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set {zname}; }}
    }}""")

    if is_leeward:
        air_f = f"            ({vid(n_x - 1, 0, 0)} {vid(n_x - 1, 1, 0)} {vid(n_x - 1, 1, 1)} {vid(n_x - 1, 0, 1)})"
        int_f = f"            ({vid(0, 0, 0)} {vid(0, 0, 1)} {vid(0, 1, 1)} {vid(0, 1, 0)})"
    else:
        air_f = f"            ({vid(0, 0, 0)} {vid(0, 0, 1)} {vid(0, 1, 1)} {vid(0, 1, 0)})"
        int_f = f"            ({vid(n_x - 1, 0, 0)} {vid(n_x - 1, 1, 0)} {vid(n_x - 1, 1, 1)} {vid(n_x - 1, 0, 1)})"

    bmd = f"""convertToMeters 1;
vertices
(
{chr(10).join(verts)}
);
blocks
(
{chr(10).join(blocks)}
);
edges ();
boundary
(
    {rname}_to_air
    {{
        type patch;
        faces
        (
{air_f}
        );
    }}
    interior
    {{
        type patch;
        faces
        (
{int_f}
        );
    }}
    top
    {{
        type patch;
        faces
        (
{chr(10).join(top_f)}
        );
    }}
    bottom
    {{
        type patch;
        faces
        (
{chr(10).join(bot_f)}
        );
    }}
    sides
    {{
        type patch;
        faces
        (
{chr(10).join(side_f)}
        );
    }}
);
mergePatchPairs ();"""
    topo = "actions\n(\n" + "\n".join(topo_actions) + "\n);"
    return bmd, topo, "interior"


def _weather_backflow(field, initial):
    """Use hourly inlet conditions whenever a pressure outlet reverses."""
    return (
        'type uniformInletOutlet;\nuniformInletValue tableFile;\n'
        f'uniformInletValueCoeffs {{ file "$FOAM_CASE/0/air/{field}ambient"; }}\n'
        f'value uniform {initial:.6g};'
    )


def _ambient_value(field, initial):
    """Hourly far-field conditions from the district tutorial weather tables."""
    return (
        'type uniformFixedValue;\nuniformValue tableFile;\n'
        f'uniformValueCoeffs {{ file "$FOAM_CASE/0/air/{field}ambient"; }}\n'
        f'value uniform {initial:.6g};'
    )


def _write_canyon_case(model, root, wx):
    """Write all OpenFOAM 13 dictionaries for a structured street canyon UMCF case."""
    domain = model["mesh"]
    regions = model["regions"]
    solids = [r for r in regions if r["role"] == "solid"]
    vegs = [r for r in regions if r["role"] == "vegetation"]
    has_ham = bool(solids or vegs)
    has_veg = bool(vegs)
    fine = bool(domain.get("fine", False))

    bmd_text, canyon_grid = _canyon_air_blockmesh(
        domain["domain_bbox"], domain["building_bboxes"], fine=fine
    )
    dictionary(root / "system/air/blockMeshDict", bmd_text)

    # Merge defaultFaces (non-coupled building walls & roofs) into 'buildings'
    dictionary(
        root / "system/air/createPatchDict",
        """pointSync false;
patches
(
    {
        name buildings;
        patchInfo { type wall; }
        constructFrom patches;
        patches (defaultFaces);
    }
);""",
    )

    solid_names = [name(r["name"]) for r in solids]
    if solid_names:
        cd_entries = []
        for sname in solid_names:
            cd_entries.append(
                f"    air_to_{sname}\n    {{\n"
                "        type            mappedWall;\n"
                f"        neighbourRegion {sname};\n"
                f"        neighbourPatch  {sname}_to_air;\n"
                "        offsetMode      uniform;\n"
                "        offset          (0 0 0);\n"
                "    }"
            )
        dictionary(root / "system/air/changeDictionaryDict", "boundary\n{\n" + "\n".join(cd_entries) + "\n}")

    # Air constant & system dictionaries
    dictionary(root / "constant/air/g", _gravity_dict(), kind="uniformDimensionedVectorField")
    dictionary(root / "constant/air/thermophysicalProperties", _air_thermophysical(1e5))
    controls = model.get("air_solver", {})
    dictionary(root / "constant/air/momentumTransport", _air_momentum_transport(controls))
    dictionary(root / "system/air/fvSchemes", _air_fv_schemes(
        has_lad=has_veg, upwind=controls.get("upwind", False)))
    dictionary(root / "system/air/fvSolution", _air_fv_solution(
        relaxed=not fine, has_veg=has_veg, controls=controls))
    dictionary(root / "system/air/fvConstraints", _air_fv_constraints())

    # Grass properties if any solid specifies grass_lai > 0
    grass_patches, grass_lai = [], None
    for reg in solids:
        if reg.get("grass_lai") is not None and float(reg["grass_lai"]) > 0:
            grass_patches.append(f"air_to_{name(reg['name'])}")
            grass_lai = float(reg["grass_lai"])
    if grass_patches:
        dictionary(root / "constant/air/grassProperties", _grass_properties(grass_patches, grass_lai))

    all_patches = [
        "inlet", "outlet", "top", "ground",
        "air_to_street", "air_to_windward", "air_to_leeward",
        "side1", "side2", "buildings",
    ]
    # Radiation & viewFactors
    if has_ham:
        vf_patches = all_patches + (["air_to_vegetation"] if has_veg else [])
        vf_txt = _view_factors_dict(vf_patches)
        dictionary(root / "system/viewFactorsDict", vf_txt)
        rad_target = "vegetation" if has_veg else "air"
        dictionary(root / f"constant/{rad_target}/radiationProperties", _radiation_properties())
        dictionary(root / f"constant/{rad_target}/solarLoadProperties", _solar_load_properties())
        dictionary(root / f"system/{rad_target}/viewFactorsDict", vf_txt)

    # ABL include
    z0 = float(domain.get("z0", 0.03) or 0.03)
    roof_z = canyon_grid["zs"][1]
    ux, uy, uz = _wind_flow_vector(wx["wind_dir"])
    (root / "0/air/include").mkdir(parents=True, exist_ok=True)
    (root / "0/air/include/ABLConditions").write_text(
        f"Uref                 {number(wx['wind_speed'])};\n"
        f"Zref                 {number(roof_z)};\n"
        "zDir                 (0 0 1);\n"
        f"flowDir              ({ux:.6g} {uy:.6g} {uz:.6g});\n"
        f"z0                   uniform {number(z0)};\n"
        f"zGround              uniform {canyon_grid['zs'][0]:.6g};\n"
        "value                $internalField;\n",
        encoding="utf-8",
    )

    # Air 0/* fields
    t_init = wx["Tambient"][0]
    w_init = wx["wambient"][0]
    u_vec = f"({wx['wind_speed'] * ux:.6g} {wx['wind_speed'] * uy:.6g} 0)"
    coupled_patches = {f"air_to_{s}" for s in solid_names}
    solid_by_patch = {f"air_to_{name(r['name'])}": r for r in solids}

    # U
    u_bc = {}
    for p in all_patches:
        if p == "inlet":
            u_bc[p] = 'type atmBoundaryLayerInletVelocity;\n#include "include/ABLConditions"'
        elif p == "outlet":
            u_bc[p] = f"type inletOutlet;\ninletValue uniform (0 0 0);\nvalue uniform {u_vec};"
        elif p in ("top", "side1", "side2"):
            u_bc[p] = "type slip;"
        else:
            u_bc[p] = "type fixedValue;\nvalue uniform (0 0 0);"
    _write_field(root / "0/air/U", "[0 1 -1 0 0 0 0]", f"uniform {u_vec}", u_bc,
                 kind="volVectorField", header_include="include/ABLConditions")

    # T
    t_bc = {}
    for p in all_patches:
        if p == "inlet":
            t_bc[p] = (
                'type uniformFixedValue;\nuniformValue tableFile;\n'
                'uniformValueCoeffs { file "$FOAM_CASE/0/air/Tambient"; }\n'
                f"value uniform {t_init:.6g};"
            )
        elif p == "outlet":
            t_bc[p] = f"type inletOutlet;\ninletValue uniform {t_init:.6g};\nvalue uniform {t_init:.6g};"
        elif p in ("top", "side1", "side2"):
            t_bc[p] = "type slip;"
        elif p == "ground":
            t_bc[p] = "type zeroGradient;"
        elif p in coupled_patches:
            t_bc[p] = "type compressible::CFDHAMfluidTemperatureCoupledMixed;\nvalue uniform 300.0;"
        else:
            t_bc[p] = "type fixedValue;\nvalue uniform 300.0;"
    _write_field(root / "0/air/T", "[0 0 0 1 0 0 0]", f"uniform {t_init:.6g}", t_bc)

    # w
    w_bc = {}
    for p in all_patches:
        if p == "inlet":
            w_bc[p] = (
                'type uniformFixedValue;\nuniformValue tableFile;\n'
                'uniformValueCoeffs { file "$FOAM_CASE/0/air/wambient"; }\n'
                f"value uniform {w_init:.6g};"
            )
        elif p == "outlet":
            w_bc[p] = (_weather_backflow("w", w_init) if model.get("humidity_reference_patch")
                       else f"type inletOutlet;\ninletValue uniform {w_init:.6g};\nvalue uniform {w_init:.6g};")
        elif p in ("top", "side1", "side2"):
            w_bc[p] = "type slip;"
        elif p == "ground":
            w_bc[p] = "type zeroGradient;"
        elif p in coupled_patches:
            w_bc[p] = "type compressible::CFDHAMfluidMoistureCoupledImpermeable;\nvalue uniform 0.008;"
        else:
            w_bc[p] = "type zeroGradient;" if has_ham else "type fixedValue;\nvalue uniform 0.008;"
    _write_field(root / "0/air/w", "[0 0 0 0 0 0 0]", f"uniform {w_init:.6g}", w_bc)

    # p_rgh & p
    prgh_bc, p_bc = {}, {}
    for p in all_patches:
        if p == "outlet":
            prgh_bc[p] = "type fixedValue;\nvalue uniform 1e5;"
            p_bc[p] = "type calculated;\nvalue uniform 1e5;"
        elif p in ("top", "side1", "side2"):
            prgh_bc[p] = "type slip;"
            p_bc[p] = "type slip;"
        else:
            prgh_bc[p] = "type fixedFluxPressure;\ngradient uniform 0;\nvalue uniform 1e5;"
            p_bc[p] = "type calculated;\nvalue uniform 1e5;"
    _write_field(root / "0/air/p_rgh", "[1 -1 -2 0 0 0 0]", "uniform 1e5", prgh_bc)
    _write_field(root / "0/air/p", "[1 -1 -2 0 0 0 0]", "uniform 1e5", p_bc)

    # k, epsilon, nut, alphat, gcr
    k_bc, eps_bc, nut_bc, at_bc, gcr_bc = {}, {}, {}, {}, {}
    for p in all_patches:
        if p == "inlet":
            k_bc[p] = 'type atmBoundaryLayerInletK;\n#include "include/ABLConditions"'
            eps_bc[p] = 'type atmBoundaryLayerInletEpsilon;\n#include "include/ABLConditions"'
            nut_bc[p] = "type calculated;\nvalue uniform 0;"
            at_bc[p] = "type calculated;\nvalue uniform 0;"
            gcr_bc[p] = "type fixedValue;\nvalue uniform 0;"
        elif p == "outlet":
            k_bc[p] = "type zeroGradient;"
            eps_bc[p] = "type zeroGradient;"
            nut_bc[p] = "type calculated;\nvalue uniform 0;"
            at_bc[p] = "type calculated;\nvalue uniform 0;"
            gcr_bc[p] = "type fixedValue;\nvalue uniform 0;"
        elif p in ("top", "side1", "side2"):
            k_bc[p] = eps_bc[p] = nut_bc[p] = at_bc[p] = gcr_bc[p] = "type slip;"
        else:
            k_bc[p] = "type kqRWallFunction;\nvalue uniform 0.1;"
            eps_bc[p] = "type epsilonWallFunction;\nCmu 0.09;\nkappa 0.41;\nE 9.8;\nvalue uniform 0.1;"
            if p == "ground":
                nut_bc[p] = "type nutkAtmRoughWallFunction;\nz0 $z0;\nvalue uniform 0.1;"
            else:
                nut_bc[p] = "type nutkWallFunction;\nCmu 0.09;\nkappa 0.41;\nE 9.8;\nvalue uniform 0.1;"
            at_bc[p] = "type compressible::alphatWallFunction;\nPrt 0.85;\nvalue uniform 0.1;"
            gcr_bc[p] = "type fixedValue;\nvalue uniform 0;"
    _write_field(root / "0/air/k", "[0 2 -2 0 0 0 0]", "uniform 0.1", k_bc, header_include="include/ABLConditions")
    _write_field(root / "0/air/epsilon", "[0 2 -3 0 0 0 0]", "uniform 0.1", eps_bc, header_include="include/ABLConditions")
    _write_field(root / "0/air/nut", "[0 2 -1 0 0 0 0]", "uniform 0.1", nut_bc, header_include="include/ABLConditions")
    _write_field(root / "0/air/alphat", "[1 -1 -1 0 0 0 0]", "uniform 0.1", at_bc)
    _write_field(root / "0/air/gcr", "[0 0 0 0 0 0 0]", "uniform 0", gcr_bc)

    # Radiation fields qr, qs (on air if no vegetation, or on vegetationInitial if vegetation exists)
    if has_ham:
        qr_bc, qs_bc = {}, {}
        for p in all_patches:
            if p in ("inlet", "outlet", "top", "side1", "side2"):
                em, alb = 1.0, 0.1
            elif p in solid_by_patch:
                em = float(solid_by_patch[p].get("emissivity", 0.9))
                alb = float(solid_by_patch[p].get("albedo", 0.15 if solid_by_patch[p].get("grass_lai") else 0.4))
            else:
                em, alb = 0.9, 0.4
            qr_bc[p] = f"type greyDiffusiveRadiationViewFactor;\nemissivityMode lookup;\nemissivity uniform {em:.4g};\nqro uniform 0;\nvalue uniform 0;"
            qs_bc[p] = f"type solarLoadRadiationViewFactor;\nalbedoMode lookup;\nalbedo uniform {alb:.4g};\nqso uniform 0;\nvalue uniform 0;"
        if not has_veg:
            _write_field(root / "0/air/qr", "[1 0 -3 0 0 0 0]", "uniform 0", qr_bc)
            _write_field(root / "0/air/qs", "[1 0 -3 0 0 0 0]", "uniform 0", qs_bc)

    # Solid regions
    for reg in solids:
        sname = name(reg["name"])
        bmd_s, topo_s, back_patch = _canyon_solid_blockmesh(reg, canyon_grid, fine=fine)
        dictionary(root / f"system/{sname}/blockMeshDict", bmd_s)
        dictionary(root / f"system/{sname}/topoSetDict", topo_s)
        dictionary(
            root / f"system/{sname}/changeDictionaryDict",
            f"""boundary
{{
    {sname}_to_air
    {{
        type            mappedWall;
        neighbourRegion air;
        neighbourPatch  air_to_{sname};
        offsetMode      uniform;
        offset          (0 0 0);
    }}
}}""",
        )
        dictionary(root / f"system/{sname}/fvSchemes", _solid_fv_schemes())
        dictionary(root / f"system/{sname}/fvSolution", _solid_fv_solution())
        dictionary(root / f"constant/{sname}/g", _gravity_dict(), kind="uniformDimensionedVectorField")
        layers = "\n".join(_material_entry(m) for m in reg["materials"])
        dictionary(root / f"constant/{sname}/transportProperties", f"buildingMaterials\n(\n{layers}\n);")

        t_s = float(reg.get("init_temp_k", 300.0))
        pc_s = float(reg.get("init_pc", -1e7))
        ws_s = float(reg.get("init_ws", 2.5))
        t_room = float(reg.get("indoor_temp_k", 293.15))

        ts_bc = {
            f"{sname}_to_air": f"type compressible::CFDHAMsolidTemperatureCoupledMixed;\nqrNbr qr;\nqsNbr qs;\nvalue uniform {t_s:.6g};",
            "sides": "type zeroGradient;",
        }
        pc_bc = {
            f"{sname}_to_air": f"type compressible::CFDHAMsolidMoistureCoupledImpermeable;\nvalue uniform {pc_s:.6g};",
            "sides": "type zeroGradient;",
        }
        ws_bc = {f"{sname}_to_air": "type zeroGradient;", "sides": "type zeroGradient;"}

        if back_patch == "bottom":
            ts_bc["bottom"] = "type zeroGradient;"
            pc_bc["bottom"] = "type zeroGradient;"
            ws_bc["bottom"] = "type zeroGradient;"
        else:
            (root / f"0/{sname}").mkdir(parents=True, exist_ok=True)
            (root / f"0/{sname}/T_room.dat").write_text(f"(\n(0 {t_room:.6g})\n(86400 {t_room:.6g})\n)\n", encoding="utf-8")
            ts_bc["interior"] = (
                "type compressible::CFDHAMsolidTemperatureTransferCoeffInterior;\n"
                f'hcoeff 0.405;\nTamb "$FOAM_CASE/0/{sname}/T_room.dat";\nvalue uniform {t_s:.6g};'
            )
            ts_bc["top"] = ts_bc["bottom"] = "type zeroGradient;"
            pc_bc["interior"] = pc_bc["top"] = pc_bc["bottom"] = "type zeroGradient;"
            ws_bc["interior"] = ws_bc["top"] = ws_bc["bottom"] = "type zeroGradient;"

        _write_field(root / f"0/{sname}/Ts", "[0 0 0 1 0 0 0]", f"uniform {t_s:.6g}", ts_bc)
        _write_field(root / f"0/{sname}/pc", "[1 -1 -2 0 0 0 0]", f"uniform {pc_s:.6g}", pc_bc)
        _write_field(root / f"0/{sname}/ws", "[1 -3 0 0 0 0 0]", f"uniform {ws_s:.6g}", ws_bc)

    # Vegetation region (canopy Box -> air cellZone 'trees' + radiation region 'vegetation')
    if has_veg:
        veg = vegs[0]
        v_bbox = veg.get("bbox")
        if not v_bbox:
            raise ValueError("Street-canyon vegetation region requires a canopy box geometry.")
        (vx0, vy0, vz0), (vx1, vy1, vz1) = v_bbox
        lad_val = float(veg.get("lad", 1.0))
        kc_val = float(veg.get("kc", 0.5) or 0.5)

        dictionary(root / "constant/air/vegetationProperties", _vegetation_properties(kc=kc_val))
        dictionary(
            root / "system/air/topoSetDict",
            f"""actions
(
    {{
        name trees;
        type cellSet;
        action new;
        source boxToCell;
        sourceInfo {{ box ({vx0:.6g} {vy0:.6g} {vz0:.6g}) ({vx1:.6g} {vy1:.6g} {vz1:.6g}); }}
    }}
    {{
        name trees;
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set trees; }}
    }}
);""",
        )
        dictionary(
            root / "system/air/setFieldsDict",
            "defaultFieldValues (volScalarFieldValue LAD 0);\n"
            f"regions (zoneToCell {{ zone trees; fieldValues (volScalarFieldValue LAD {number(lad_val)}); }});",
        )
        lad_bc = {p: ("type slip;" if p in ("top", "side1", "side2") else "type zeroGradient;") for p in all_patches}
        _write_field(root / "0/air/LAD", "[0 -1 0 0 0 0 0]", "uniform 0", lad_bc)

        # Vegetation region dictionaries
        dictionary(
            root / "system/vegetation/createPatchDict",
            """pointSync false;
patches
(
    {
        name air_to_vegetation;
        patchInfo { type wall; }
        constructFrom patches;
        patches ("region1_to_.*");
    }
);""",
        )
        v_cd = []
        for p in all_patches:
            ptype = "mapped" if p in ("inlet", "outlet", "top", "side1", "side2") else "mappedWall"
            v_cd.append(
                f"    {p}\n    {{\n        type {ptype};\n"
                f"        neighbourRegion air;\n        neighbourPatch {p};\n"
                "        transform none;\n        offset (0 0 0);\n    }"
            )
        v_cd.append(
            "    air_to_vegetation\n    {\n        type mappedInternal;\n"
            "        neighbourRegion air;\n        offsetMode normal;\n        distance 0;\n    }"
        )
        dictionary(root / "system/vegetation/changeDictionaryDict", "boundary\n{\n" + "\n".join(v_cd) + "\n}")
        dictionary(root / "system/vegetation/fvSchemes", _veg_fv_schemes())
        dictionary(root / "system/vegetation/fvSolution", _veg_fv_solution())

        veg_patches = all_patches + ["air_to_vegetation"]
        vt_bc = {p: f"type mappedValue;\nvalue uniform {t_init:.6g};" for p in all_patches}
        vt_bc["air_to_vegetation"] = (
            "type mappedLeafTemperature;\nfield Tl;\nsetAverage 0;\naverage 0;\n"
            f"interpolationScheme cell;\nvalue uniform {t_init:.6g};"
        )
        vqr_bc = dict(qr_bc)
        vqs_bc = dict(qs_bc)
        vqr_bc["air_to_vegetation"] = "type greyDiffusiveRadiationViewFactor;\nemissivityMode lookup;\nemissivity uniform 0.95;\nqro uniform 0;\nvalue uniform 0;"
        vqs_bc["air_to_vegetation"] = "type solarLoadRadiationViewFactor;\nalbedoMode lookup;\nalbedo uniform 0.2;\nqso uniform 0;\nvalue uniform 0;"
        _write_field(root / "0/vegetationInitial/T", "[0 0 0 1 0 0 0]", f"uniform {t_init:.6g}", vt_bc)
        _write_field(root / "0/vegetationInitial/qr", "[1 0 -3 0 0 0 0]", "uniform 0", vqr_bc)
        _write_field(root / "0/vegetationInitial/qs", "[1 0 -3 0 0 0 0]", "uniform 0", vqs_bc)


# ---------------------------------------------------------------------------
# Mode B: Urban District SnappyHexMesh + Extruded HAM Solids (UMCF 05-06)
# ---------------------------------------------------------------------------

def _extrusion_dict(surface_file, layer, first, fine=False):
    count = int(layer.get("n_layers", 6))
    if not fine:
        count = max(2, count // 2)
    return f"""constructFrom {'surface' if first else 'mesh'};
sourceCase ".";
sourcePatches (otherSide);
exposedPatchName movingWall;
surface "constant/triSurface/{name(surface_file)}";
flipNormals {'true' if first else 'false'};
extrudeModel linearNormal;
linearNormalCoeffs
{{
    nLayers {count};
    expansionRatio {number(layer.get('expansion_ratio', 1.2))};
    thickness {number(layer.get('thickness', 0.1))};
}}
mergeFaces false;
mergeTol 0;"""


def _snappy_dict(
    bldg_stls,
    tree_stl,
    ref_bbox,
    loc_pt,
    base_level=2,
    include_trees=False,
    fine=False,
):
    if isinstance(bldg_stls, str):
        bldg_entries = [("buildings", bldg_stls)]
    else:
        bldg_entries = list(bldg_stls)

    lvl_hi = base_level + (2 if fine else 1)
    lvl_lo = max(1, base_level)
    geo_bldg = "".join(
        f'    {name(pname)}\n    {{\n        type triSurfaceMesh;\n        file "{stl_name}";\n    }}\n'
        for pname, stl_name in bldg_entries
    )
    geo_trees = (
        f'    trees\n    {{\n        type triSurfaceMesh;\n        file "{tree_stl}";\n    }}\n'
        if tree_stl else ""
    )
    feat_bldg = "".join(
        f'      {{ file "{Path(stl_name).stem}.eMesh"; level {lvl_hi}; }}\n'
        for _, stl_name in bldg_entries
    )
    feat_trees = f'      {{ file "{Path(tree_stl).stem}.eMesh"; level {lvl_hi}; }}\n' if (tree_stl and include_trees) else ""
    surf_bldg = "".join(
        f"        {name(pname)}\n        {{\n            level ({lvl_lo} {lvl_hi});\n"
        "            patchInfo { type wall; }\n        }\n"
        for pname, _ in bldg_entries
    )
    surf_trees = (
        f"        trees\n        {{\n            level ({lvl_lo} {lvl_hi});\n"
        "            patchInfo { type wall; }\n        }\n"
        if (tree_stl and include_trees) else ""
    )
    reg_bldg = "".join(
        f"        {name(pname)}\n        {{\n            mode distance;\n"
        f"            levels ((3.0 {lvl_hi})(10.0 {lvl_lo}));\n        }}\n"
        for pname, _ in bldg_entries
    )
    reg_trees = (
        f"        trees\n        {{\n            mode distance;\n"
        f"            levels ((1.0 {lvl_hi})(2.0 {lvl_lo}));\n        }}\n"
        if tree_stl else ""
    )
    (rx0, ry0, rz0), (rx1, ry1, rz1) = ref_bbox
    lx, ly, lz = loc_pt
    return f"""#includeEtc "caseDicts/mesh/generation/snappyHexMeshDict.cfg"

castellatedMesh on;
snap            on;
addLayers       off;

geometry
{{
{geo_bldg}{geo_trees}
    refinementBox
    {{
        type searchableBox;
        min  ({rx0:.6g} {ry0:.6g} {rz0:.6g});
        max  ({rx1:.6g} {ry1:.6g} {rz1:.6g});
    }}
}};

castellatedMeshControls
{{
    minRefinementCells 0;
    nCellsBetweenLevels 1;
    features
    (
{feat_bldg}{feat_trees}    );

    refinementSurfaces
    {{
{surf_bldg}{surf_trees}    }}

    refinementRegions
    {{
        refinementBox
        {{
            mode inside;
            levels ((1E15 {max(1, lvl_lo - 1)}));
        }}
{reg_bldg}{reg_trees}    }}

    locationInMesh ({lx:.6g} {ly:.6g} {lz:.6g});
    resolveFeatureAngle 10;
    allowFreeStandingZoneFaces true;
}}

snapControls
{{
    nSmoothPatch 3;
    tolerance 1.0;
    nSolveIter 50;
    nRelaxIter 5;
    nFeatureSnapIter 10;
    explicitFeatureSnap true;
    implicitFeatureSnap false;
}}

addLayersControls
{{
    relativeSizes true;
    layers {{}}
    expansionRatio 1.2;
    finalLayerThickness 0.3;
    minThickness 0.1;
    nGrow 0;
    featureAngle 60;
    nRelaxIter 3;
    nSmoothSurfaceNormals 1;
    nSmoothNormals 3;
    nSmoothThickness 10;
    maxFaceThicknessRatio 0.5;
    maxThicknessToMedialRatio 0.3;
    minMedialAxisAngle 90;
    nBufferCellsNoExtrude 0;
    nLayerIter 50;
}}

meshQualityControls
{{
    #include "meshQualityDict"
}}

mergeTolerance 1e-6;"""


def _geometry_to_mesh3d(geo):
    """Convert a ladybug_geometry object (or its standard to_dict()) into a triangulated Mesh3D."""
    if geo is None:
        return None
    if isinstance(geo, dict):
        gtype = geo.get("type")
        if gtype == "Mesh3D":
            geo = Mesh3D.from_dict(geo)
        elif gtype == "Polyface3D":
            geo = Polyface3D.from_dict(geo)
        elif gtype == "Face3D":
            geo = Face3D.from_dict(geo)
        else:
            raise ValueError("Unsupported ladybug_geometry dict type: " + str(gtype))
    if isinstance(geo, Polyface3D):
        mesh = Mesh3D.join_meshes([f.triangulated_mesh3d for f in geo.faces])
    elif isinstance(geo, Face3D):
        mesh = geo.triangulated_mesh3d
    elif isinstance(geo, Mesh3D):
        mesh = geo
    else:
        raise ValueError("Expected ladybug_geometry Mesh3D, Polyface3D, or Face3D, got " + type(geo).__name__)

    # Ensure every face is a triangle for STL / OpenFOAM triSurface compatibility
    tri_faces = []
    needs_tri = False
    for f in mesh.faces:
        if len(f) == 3:
            tri_faces.append(f)
        elif len(f) == 4:
            needs_tri = True
            tri_faces.append((f[0], f[1], f[2]))
            tri_faces.append((f[0], f[2], f[3]))
    if needs_tri:
        mesh = Mesh3D(mesh.vertices, tri_faces)
    return mesh


def _write_tri_surface(target_path, mesh_or_dict=None, stl_b64=None):
    """Write a triSurface STL from a ladybug_geometry object/dict (or legacy base64 STL)."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if mesh_or_dict is not None:
        mesh = _geometry_to_mesh3d(mesh_or_dict)
        mesh.to_stl(str(target_path.parent), target_path.name)
        return
    if stl_b64 is not None:
        target_path.write_bytes(base64.b64decode(stl_b64, validate=True))
        return
    raise ValueError("Missing surface geometry for " + target_path.name)


def _geometry_bbox(geo):
    """Extract ((xmin, ymin, zmin), (xmax, ymax, zmax)) from a ladybug_geometry object or dict."""
    if geo is None:
        return None
    if isinstance(geo, (list, tuple)) and len(geo) == 2:
        return ([float(v) for v in geo[0]], [float(v) for v in geo[1]])
    if isinstance(geo, dict):
        gtype = geo.get("type")
        if gtype == "Mesh3D":
            geo = Mesh3D.from_dict(geo)
        elif gtype == "Polyface3D":
            geo = Polyface3D.from_dict(geo)
        elif gtype == "Face3D":
            geo = Face3D.from_dict(geo)
    if hasattr(geo, "min") and hasattr(geo, "max"):
        mn, mx = geo.min, geo.max
        return ([float(mn.x), float(mn.y), float(mn.z)], [float(mx.x), float(mx.y), float(mx.z)])
    raise ValueError("Cannot extract bounding box from " + type(geo).__name__)


def _write_district_case(model, root, wx):
    """Write all OpenFOAM 13 dictionaries for an urban district SnappyHexMesh + HAM case."""
    domain = model["mesh"]
    regions = model["regions"]
    solids = [r for r in regions if r["role"] == "solid"]
    vegs = [r for r in regions if r["role"] == "vegetation"]
    has_ham = bool(solids or vegs)
    has_veg = bool(vegs)
    fine = bool(domain.get("fine", False))

    dom_bbox = domain.get("domain_bbox") or _geometry_bbox(domain.get("domain_geometry"))
    (xmin, ymin, zmin), (xmax, ymax, zmax) = dom_bbox
    cell_size = float(domain.get("cell_size", 15.0) or 15.0)
    nx = max(4, int(round((xmax - xmin) / cell_size)))
    ny = max(4, int(round((ymax - ymin) / cell_size)))
    nz = max(4, int(round((zmax - zmin) / cell_size)))

    # Write STL surfaces from ladybug_geometry Mesh3D/Polyface3D (or base64 STL)
    tri_dir = root / "constant/triSurface"
    tri_dir.mkdir(parents=True, exist_ok=True)
    bldg_mesh = domain.get("buildings_mesh")
    bldg_b64 = domain.get("buildings_stl")
    extra_bldg_groups = domain.get("building_groups") or []
    bldg_stls = []
    if extra_bldg_groups:
        for grp in extra_bldg_groups:
            gname = name(grp["name"])
            gstl = f"{gname}.stl"
            _write_tri_surface(tri_dir / gstl, mesh_or_dict=grp.get("mesh"), stl_b64=grp.get("stl"))
            bldg_stls.append((gname, gstl))
    else:
        if bldg_mesh is None and not bldg_b64:
            raise ValueError("District SnappyHexMesh mode requires buildings geometry.")
        _write_tri_surface(tri_dir / "buildings.stl", mesh_or_dict=bldg_mesh, stl_b64=bldg_b64)
        bldg_stls.append(("buildings", "buildings.stl"))

    ground_mesh = domain.get("ground_mesh")
    ground_b64 = domain.get("ground_stl")
    if ground_mesh is not None or ground_b64:
        _write_tri_surface(tri_dir / "ground.stl", mesh_or_dict=ground_mesh, stl_b64=ground_b64)

    tree_stl = None
    if has_veg:
        t_mesh = vegs[0].get("mesh")
        t_b64 = vegs[0].get("stl")
        if t_mesh is None and not t_b64:
            raise ValueError("District vegetation region requires a canopy Mesh3D/Polyface3D.")
        _write_tri_surface(tri_dir / "trees.stl", mesh_or_dict=t_mesh, stl_b64=t_b64)
        tree_stl = "trees.stl"

    # Background blockMeshDict
    dictionary(
        root / "system/blockMeshDict",
        f"""convertToMeters 1;
vertices
(
    ({xmin:.8g} {ymin:.8g} {zmin:.8g})
    ({xmax:.8g} {ymin:.8g} {zmin:.8g})
    ({xmax:.8g} {ymax:.8g} {zmin:.8g})
    ({xmin:.8g} {ymax:.8g} {zmin:.8g})
    ({xmin:.8g} {ymin:.8g} {zmax:.8g})
    ({xmax:.8g} {ymin:.8g} {zmax:.8g})
    ({xmax:.8g} {ymax:.8g} {zmax:.8g})
    ({xmin:.8g} {ymax:.8g} {zmax:.8g})
);
blocks
(
    hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1)
);
edges ();
boundary
(
    west {{ type patch; faces ((0 3 7 4)); }}
    east {{ type patch; faces ((1 5 6 2)); }}
    north {{ type patch; faces ((3 2 6 7)); }}
    south {{ type patch; faces ((0 4 5 1)); }}
    ground {{ type wall; faces ((0 1 2 3)); }}
    top {{ type patch; faces ((4 7 6 5)); }}
);
mergePatchPairs ();""",
    )

    surf_tokens = [f'"{stl}"' for _, stl in bldg_stls]
    if tree_stl:
        surf_tokens.append(f'"{tree_stl}"')
    surf_list = " ".join(surf_tokens)
    dictionary(
        root / "system/surfaceFeaturesDict",
        f'surfaces ({surf_list});\n#includeEtc "caseDicts/surface/surfaceFeaturesDict.cfg"',
    )
    dictionary(
        root / "system/meshQualityDict",
        """#includeEtc "caseDicts/mesh/generation/meshQualityDict.cfg"
minTetQuality -1e+30;
maxBoundarySkewness 4;
minTwist 0.02;
minVol 1e-12;
maxConcave 80;
maxInternalSkewness 4;
nSmoothScale 4;
errorReduction 0.75;
relaxed { maxNonOrtho 75; }""",
    )
    controls = model.get("air_solver", {})
    schemes = _air_fv_schemes(has_lad=has_veg, upwind=controls.get("upwind", False))
    solution = _air_fv_solution(relaxed=True, has_veg=has_veg, controls=controls)
    dictionary(root / "system/fvSchemes", schemes)
    dictionary(root / "system/fvSolution", solution)

    # Refinement box & safe locationInMesh
    b_bbox = domain.get("buildings_bbox") or domain["domain_bbox"]
    pad = max(10.0, cell_size)
    ref_bbox = (
        (max(xmin, b_bbox[0][0] - pad), max(ymin, b_bbox[0][1] - pad), zmin),
        (min(xmax, b_bbox[1][0] + pad), min(ymax, b_bbox[1][1] + pad), min(zmax, b_bbox[1][2] + 2.0 * pad)),
    )
    loc_pt = domain.get("location_in_mesh")
    if not loc_pt:
        loc_pt = (0.5 * (xmin + xmax), 0.5 * (ymin + ymax), zmin + 0.85 * (zmax - zmin))
    base_level = int(domain.get("refinement", 2) or 2)

    if has_veg:
        dictionary(
            root / "system/snappyHexMeshDict.air",
            _snappy_dict(bldg_stls, tree_stl, ref_bbox, loc_pt, base_level, include_trees=False, fine=fine),
            obj="snappyHexMeshDict",
        )
        dictionary(
            root / "system/snappyHexMeshDict.veg",
            _snappy_dict(bldg_stls, tree_stl, ref_bbox, loc_pt, base_level, include_trees=True, fine=fine),
            obj="snappyHexMeshDict",
        )
    else:
        dictionary(
            root / "system/snappyHexMeshDict",
            _snappy_dict(bldg_stls, None, ref_bbox, loc_pt, base_level, include_trees=False, fine=fine),
            obj="snappyHexMeshDict",
        )

    # Air region dictionaries
    solid_names = [name(r["name"]) for r in solids]
    if solid_names:
        cd_entries = [
            f"    {s}\n    {{\n        type mappedWall;\n"
            f"        neighbourRegion {s};\n        neighbourPatch {s}_to_air;\n"
            "        transform none;\n        matchTolerance 0.02;\n"
            "        offset (0 0 0);\n    }"
            for s in solid_names
        ]
        dictionary(root / "system/air/changeDictionaryDict", "boundary\n{\n" + "\n".join(cd_entries) + "\n}")

    dictionary(root / "constant/air/g", _gravity_dict(), kind="uniformDimensionedVectorField")
    dictionary(root / "constant/air/thermophysicalProperties", _air_thermophysical(101325.0))
    dictionary(root / "constant/air/momentumTransport", _air_momentum_transport(controls))
    dictionary(root / "system/air/fvSchemes", schemes)
    dictionary(root / "system/air/fvSolution", solution)
    dictionary(root / "system/air/fvConstraints", _air_fv_constraints())

    grass_patches, grass_lai = [], None
    for reg in solids:
        if reg.get("grass_lai") is not None and float(reg["grass_lai"]) > 0:
            grass_patches.append(name(reg["name"]))
            grass_lai = float(reg["grass_lai"])
    if grass_patches:
        dictionary(root / "constant/air/grassProperties", _grass_properties(grass_patches, grass_lai))

    all_patches = ["west", "east", "north", "south", "top", "ground"] + [
        pname for pname, _ in bldg_stls
    ]
    if has_ham:
        vf_patches = all_patches + (["air_to_vegetation"] if has_veg else [])
        vf_txt = _view_factors_dict(vf_patches)
        dictionary(root / "system/viewFactorsDict", vf_txt)
        rad_target = "vegetation" if has_veg else "air"
        dictionary(root / f"constant/{rad_target}/radiationProperties", _radiation_properties())
        dictionary(root / f"constant/{rad_target}/solarLoadProperties", _solar_load_properties())
        dictionary(root / f"system/{rad_target}/viewFactorsDict", vf_txt)

    # Wind direction -> inlet/outlet side patches
    ux, uy, uz = _wind_flow_vector(wx["wind_dir"])
    z0 = float(domain.get("z0", 0.05) or 0.05)
    (root / "0/air/include").mkdir(parents=True, exist_ok=True)
    (root / "0/air/include/ABLConditions").write_text(
        f"Uref                 {number(wx['wind_speed'])};\n"
        "Zref                 10.0;\n"
        "zDir                 (0 0 1);\n"
        f"flowDir              ({ux:.6g} {uy:.6g} {uz:.6g});\n"
        f"z0                   uniform {number(z0)};\n"
        f"zGround              uniform {zmin:.6g};\n"
        "value                $internalField;\n",
        encoding="utf-8",
    )

    inlet_sides = _district_inlets(wx["wind_dir"])

    t_init = wx["Tambient"][0]
    w_init = wx["wambient"][0]
    ambient_t = _ambient_value("T", t_init)
    ambient_w = _ambient_value("w", w_init)
    pressure_outlets = model.get("pressure_outlets", False)
    u_vec = f"({wx['wind_speed'] * ux:.6g} {wx['wind_speed'] * uy:.6g} 0)"
    solid_map = {name(r["name"]): r for r in solids}

    u_bc, t_bc, w_bc, prgh_bc, p_bc = {}, {}, {}, {}, {}
    k_bc, eps_bc, nut_bc, at_bc, gcr_bc = {}, {}, {}, {}, {}
    for p in all_patches:
        if p in inlet_sides:
            u_bc[p] = 'type atmBoundaryLayerInletVelocity;\n#include "include/ABLConditions"'
            t_bc[p] = ambient_t
            w_bc[p] = ambient_w
            prgh_bc[p] = "type fixedFluxPressure;\ngradient uniform 0;\nvalue uniform 101325;"
            p_bc[p] = "type calculated;\nvalue uniform 101325;"
            k_bc[p] = 'type atmBoundaryLayerInletK;\n#include "include/ABLConditions"'
            eps_bc[p] = 'type atmBoundaryLayerInletEpsilon;\n#include "include/ABLConditions"'
            nut_bc[p] = "type calculated;\nvalue uniform 0;"
            at_bc[p] = "type calculated;\nvalue uniform 0;"
            gcr_bc[p] = "type fixedValue;\nvalue uniform 0;"
        elif p in ("west", "east", "north", "south"):
            if pressure_outlets:
                u_bc[p] = f"type pressureInletOutletVelocity;\nvalue uniform {u_vec};"
                t_bc[p] = ambient_t
                w_bc[p] = ambient_w
            else:
                u_bc[p] = f"type inletOutlet;\ninletValue uniform (0 0 0);\nvalue uniform {u_vec};"
                t_bc[p] = f"type inletOutlet;\ninletValue uniform {t_init:.6g};\nvalue uniform {t_init:.6g};"
                w_bc[p] = (_weather_backflow("w", w_init) if model.get("humidity_reference_patch")
                           else f"type inletOutlet;\ninletValue uniform {w_init:.6g};\nvalue uniform {w_init:.6g};")
            prgh_bc[p] = "type fixedValue;\nvalue uniform 101325;"
            p_bc[p] = "type calculated;\nvalue uniform 101325;"
            k_bc[p] = "type zeroGradient;"
            eps_bc[p] = "type zeroGradient;"
            nut_bc[p] = "type calculated;\nvalue uniform 0;"
            at_bc[p] = "type calculated;\nvalue uniform 0;"
            gcr_bc[p] = "type fixedValue;\nvalue uniform 0;"
        elif p == "top":
            u_bc[p] = t_bc[p] = w_bc[p] = prgh_bc[p] = p_bc[p] = "type slip;"
            if pressure_outlets:
                t_bc[p] = ambient_t
            k_bc[p] = eps_bc[p] = nut_bc[p] = at_bc[p] = gcr_bc[p] = "type slip;"
        else:
            u_bc[p] = "type fixedValue;\nvalue uniform (0 0 0);"
            if p in solid_map:
                t_bc[p] = "type compressible::CFDHAMfluidTemperatureCoupledMixed;\nvalue uniform 298.15;"
                w_bc[p] = "type compressible::CFDHAMfluidMoistureCoupledImpermeable;\nvalue uniform 0.0075;"
            else:
                t_bc[p] = "type zeroGradient;"
                w_bc[p] = "type zeroGradient;"
            prgh_bc[p] = "type fixedFluxPressure;\ngradient uniform 0;\nvalue uniform 101325;"
            p_bc[p] = "type calculated;\nvalue uniform 101325;"
            k_bc[p] = "type kqRWallFunction;\nvalue uniform 0.1;"
            eps_bc[p] = "type epsilonWallFunction;\nCmu 0.09;\nkappa 0.41;\nE 9.8;\nvalue uniform 0.1;"
            if p == "ground":
                nut_bc[p] = "type nutkAtmRoughWallFunction;\nz0 $z0;\nvalue uniform 0.1;"
            else:
                nut_bc[p] = "type nutkWallFunction;\nCmu 0.09;\nkappa 0.41;\nE 9.8;\nvalue uniform 0.1;"
            at_bc[p] = "type compressible::alphatWallFunction;\nPrt 0.85;\nvalue uniform 0.1;"
            gcr_bc[p] = "type fixedValue;\nvalue uniform 0;"

    _write_field(root / "0/air/U", "[0 1 -1 0 0 0 0]", f"uniform {u_vec}", u_bc,
                 kind="volVectorField", header_include="include/ABLConditions")
    _write_field(root / "0/air/T", "[0 0 0 1 0 0 0]", f"uniform {t_init:.6g}", t_bc)
    _write_field(root / "0/air/w", "[0 0 0 0 0 0 0]", f"uniform {w_init:.6g}", w_bc)
    _write_field(root / "0/air/p_rgh", "[1 -1 -2 0 0 0 0]", "uniform 101325", prgh_bc)
    _write_field(root / "0/air/p", "[1 -1 -2 0 0 0 0]", "uniform 101325", p_bc)
    _write_field(root / "0/air/k", "[0 2 -2 0 0 0 0]", "uniform 0.1", k_bc, header_include="include/ABLConditions")
    _write_field(root / "0/air/epsilon", "[0 2 -3 0 0 0 0]", "uniform 0.1", eps_bc, header_include="include/ABLConditions")
    _write_field(root / "0/air/nut", "[0 2 -1 0 0 0 0]", "uniform 0.1", nut_bc, header_include="include/ABLConditions")
    _write_field(root / "0/air/alphat", "[1 -1 -1 0 0 0 0]", "uniform 0.1", at_bc)
    _write_field(root / "0/air/gcr", "[0 0 0 0 0 0 0]", "uniform 0", gcr_bc)

    if has_ham:
        qr_bc, qs_bc = {}, {}
        for p in all_patches:
            if p in ("west", "east", "north", "south", "top"):
                em, alb = 1.0, 0.1
            elif p in solid_map:
                em = float(solid_map[p].get("emissivity", 0.9))
                alb = float(solid_map[p].get("albedo", 0.3))
            else:
                em, alb = 0.9, 0.3
            qr_bc[p] = f"type greyDiffusiveRadiationViewFactor;\nemissivityMode lookup;\nemissivity uniform {em:.4g};\nqro uniform 0;\nvalue uniform 0;"
            qs_bc[p] = f"type solarLoadRadiationViewFactor;\nalbedoMode lookup;\nalbedo uniform {alb:.4g};\nqso uniform 0;\nvalue uniform 0;"
        if not has_veg:
            _write_field(root / "0/air/qr", "[1 0 -3 0 0 0 0]", "uniform 0", qr_bc)
            _write_field(root / "0/air/qs", "[1 0 -3 0 0 0 0]", "uniform 0", qs_bc)

    # Solid extruded regions
    for reg in solids:
        sname = name(reg["name"])
        mats = reg["materials"]
        if not mats or len(mats) > 2:
            raise ValueError(f"Extruded HAM region '{sname}' expects 1 or 2 BF HAM Materials.")
        # Write region-specific STL if supplied on the region, else reuse domain STL
        surf_file = f"{sname}.stl"
        if reg.get("mesh") is not None or reg.get("stl"):
            _write_tri_surface(tri_dir / surf_file, mesh_or_dict=reg.get("mesh"), stl_b64=reg.get("stl"))
        elif not (tri_dir / surf_file).exists():
            raise ValueError(f"Connect a Mesh3D/Polyface3D or Rhino Mesh to BF HAM Region '{sname}'.")

        for i, mat in enumerate(mats, 1):
            dictionary(
                root / f"system/{sname}/extrudeMeshDict_{sname}_layer{i}",
                _extrusion_dict(surf_file, mat, first=(i == 1), fine=fine),
                obj="extrudeMeshDict",
            )

        back_patch = "bottom" if sname == "ground" else "interior"
        dictionary(
            root / f"system/{sname}/createPatchDict",
            f"""pointSync false;
patches
(
    {{
        name {sname}_to_air;
        patchInfo {{ type patch; }}
        constructFrom patches;
        patches (originalPatch);
    }}
    {{
        name {back_patch};
        patchInfo {{ type patch; }}
        constructFrom patches;
        patches (otherSide);
    }}
);""",
        )
        dictionary(
            root / f"system/{sname}/changeDictionaryDict",
            f"""boundary
{{
    {sname}_to_air
    {{
        type            mappedWall;
        neighbourRegion air;
        neighbourPatch  {sname};
        transform       none;
        matchTolerance  0.02;
        offset          (0 0 0);
    }}
}}""",
        )

        # Build topoSetDict assigning layer1 (and optional layer2) cellZones
        z1 = name(mats[0]["zone"])
        box_lo = f"({xmin - 10:.6g} {ymin - 10:.6g} {zmin - 20:.6g})"
        box_hi = f"({xmax + 10:.6g} {ymax + 10:.6g} {zmax + 10:.6g})"
        if len(mats) == 2:
            z2 = name(mats[1]["zone"])
            topo_s = f"""actions
(
    {{
        name {z1};
        type cellSet;
        action new;
        source boxToCell;
        sourceInfo {{ box {box_lo} {box_hi}; }}
    }}
    {{
        name {z1};
        type cellSet;
        action delete;
        source cellToCell;
        sourceInfo {{ set addedCells_layer2; }}
    }}
    {{
        name {z1};
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set {z1}; }}
    }}
    {{
        name {z2};
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set addedCells_layer2; }}
    }}
);"""
        else:
            topo_s = f"""actions
(
    {{
        name {z1};
        type cellSet;
        action new;
        source boxToCell;
        sourceInfo {{ box {box_lo} {box_hi}; }}
    }}
    {{
        name {z1};
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set {z1}; }}
    }}
);"""
        dictionary(root / f"system/{sname}/topoSetDict", topo_s)
        dictionary(root / f"system/{sname}/fvSchemes", _solid_fv_schemes())
        dictionary(root / f"system/{sname}/fvSolution", _solid_fv_solution())
        dictionary(root / f"constant/{sname}/g", _gravity_dict(), kind="uniformDimensionedVectorField")
        layers_txt = "\n".join(_material_entry(m) for m in mats)
        dictionary(root / f"constant/{sname}/transportProperties", f"buildingMaterials\n(\n{layers_txt}\n);")

        t_s = float(reg.get("init_temp_k", 300.0))
        pc_s = float(reg.get("init_pc", -1e7))
        ws_s = float(reg.get("init_ws", 2.5))
        t_room = float(reg.get("indoor_temp_k", 295.15))

        ts_bc = {
            f"{sname}_to_air": f"type compressible::CFDHAMsolidTemperatureCoupledMixed;\nqrNbr qr;\nqsNbr qs;\nvalue uniform {t_s:.6g};",
            "sides": "type zeroGradient;",
        }
        if back_patch == "bottom":
            ts_bc["bottom"] = "type fixedValue;\nvalue uniform 283.15;"
        else:
            (root / f"0/{sname}").mkdir(parents=True, exist_ok=True)
            (root / f"0/{sname}/T_room.dat").write_text(f"(\n(0 {t_room:.6g})\n(86400 {t_room:.6g})\n)\n", encoding="utf-8")
            ts_bc["interior"] = (
                "type compressible::CFDHAMsolidTemperatureTransferCoeffInterior;\n"
                f'hcoeff 8;\nTamb "$FOAM_CASE/0/{sname}/T_room.dat";\nvalue uniform {t_s:.6g};'
            )
        pc_bc = {
            f"{sname}_to_air": f"type compressible::CFDHAMsolidMoistureCoupledImpermeable;\nvalue uniform {pc_s:.6g};",
            back_patch: "type zeroGradient;",
            "sides": "type zeroGradient;",
        }
        ws_bc = {f"{sname}_to_air": "type zeroGradient;", back_patch: "type zeroGradient;", "sides": "type zeroGradient;"}
        _write_field(root / f"0/{sname}/Ts", "[0 0 0 1 0 0 0]", f"uniform {t_s:.6g}", ts_bc)
        _write_field(root / f"0/{sname}/pc", "[1 -1 -2 0 0 0 0]", f"uniform {pc_s:.6g}", pc_bc)
        _write_field(root / f"0/{sname}/ws", "[1 -3 0 0 0 0 0]", f"uniform {ws_s:.6g}", ws_bc)

    # District vegetation region
    if has_veg:
        veg = vegs[0]
        lad_val = float(veg.get("lad", 1.0))
        kc_val = float(veg.get("kc", 0.5) or 0.5)
        dictionary(root / "constant/air/vegetationProperties", _vegetation_properties(kc=kc_val))
        out_x = 0.5 * (xmin + xmax)
        out_y = 0.5 * (ymin + ymax)
        out_z = zmin + 0.9 * (zmax - zmin)
        dictionary(
            root / "system/air/topoSetDict",
            f"""actions
(
    {{
        name trees;
        type cellSet;
        action new;
        source surfaceToCell;
        sourceInfo
        {{
            file "constant/triSurface/trees.stl";
            outsidePoints (({out_x:.6g} {out_y:.6g} {out_z:.6g}));
            includeCut true;
            includeInside true;
            includeOutside false;
            nearDistance -1;
            curvature -100;
        }}
    }}
    {{
        name trees;
        type cellZoneSet;
        action new;
        source setToCellZone;
        sourceInfo {{ set trees; }}
    }}
);""",
        )
        dictionary(
            root / "system/air/setFieldsDict",
            "defaultFieldValues (volScalarFieldValue LAD 0);\n"
            f"regions (zoneToCell {{ zone trees; fieldValues (volScalarFieldValue LAD {number(lad_val)}); }});",
        )
        lad_bc = {p: ("type slip;" if p == "top" else "type zeroGradient;") for p in all_patches}
        _write_field(root / "0/air/LAD", "[0 -1 0 0 0 0 0]", "uniform 0", lad_bc)

        dictionary(
            root / "system/vegetation/createPatchDict",
            """pointSync false;
patches
(
    {
        name air_to_vegetation;
        patchInfo { type wall; }
        constructFrom patches;
        patches (trees);
    }
);""",
        )
        v_cd = []
        for p in all_patches:
            ptype = "mapped" if p in ("west", "east", "north", "south", "top") else "mappedWall"
            v_cd.append(
                f"    {p}\n    {{\n        type {ptype};\n"
                f"        neighbourRegion air;\n        neighbourPatch {p};\n"
                "        transform none;\n        offset (0 0 0);\n    }"
            )
        v_cd.append(
            "    air_to_vegetation\n    {\n        type mappedInternal;\n"
            "        neighbourRegion air;\n        offsetMode normal;\n        distance 0;\n    }"
        )
        dictionary(root / "system/vegetation/changeDictionaryDict", "boundary\n{\n" + "\n".join(v_cd) + "\n}")
        dictionary(root / "system/vegetation/fvSchemes", _veg_fv_schemes())
        dictionary(root / "system/vegetation/fvSolution", _veg_fv_solution())

        veg_patches = all_patches + ["air_to_vegetation"]
        vt_bc = {p: f"type mappedValue;\nvalue uniform {t_init:.6g};" for p in all_patches}
        vt_bc["air_to_vegetation"] = (
            "type mappedLeafTemperature;\nfield Tl;\nsetAverage 0;\naverage 0;\n"
            f"interpolationScheme cell;\nvalue uniform {t_init:.6g};"
        )
        vqr_bc = dict(qr_bc)
        vqs_bc = dict(qs_bc)
        vqr_bc["air_to_vegetation"] = "type greyDiffusiveRadiationViewFactor;\nemissivityMode lookup;\nemissivity uniform 0.95;\nqro uniform 0;\nvalue uniform 0;"
        vqs_bc["air_to_vegetation"] = "type solarLoadRadiationViewFactor;\nalbedoMode lookup;\nalbedo uniform 0.2;\nqso uniform 0;\nvalue uniform 0;"
        _write_field(root / "0/vegetation/T", "[0 0 0 1 0 0 0]", f"uniform {t_init:.6g}", vt_bc)
        _write_field(root / "0/vegetation/qr", "[1 0 -3 0 0 0 0]", "uniform 0", vqr_bc)
        _write_field(root / "0/vegetation/qs", "[1 0 -3 0 0 0 0]", "uniform 0", vqs_bc)


def _write_weather_files(root, wx, has_ham, is_district):
    """Write hourly meteorological forcing files for bfUrbanHAM."""
    times = wx["times"]
    (root / "0/air").mkdir(parents=True, exist_ok=True)
    (root / "0/air/Tambient").write_text(_format_scalar_table(times, wx["Tambient"], semicolon=True) + "\n", encoding="utf-8")
    (root / "0/air/wambient").write_text(_format_scalar_table(times, wx["wambient"], semicolon=True) + "\n", encoding="utf-8")
    if is_district:
        (root / "0/air/cloudCover").write_text(_format_scalar_table(times, wx["cloudCover"], semicolon=False) + "\n", encoding="utf-8")
    if has_ham:
        (root / "constant").mkdir(parents=True, exist_ok=True)
        (root / "constant/IDN").write_text(_format_scalar_table(times, wx["IDN"], semicolon=False) + "\n", encoding="utf-8")
        (root / "constant/Idif").write_text(_format_scalar_table(times, wx["Idif"], semicolon=False) + "\n", encoding="utf-8")
        (root / "constant/sunPosVector").write_text(_format_vector_table(times, wx["sunPosVector"]) + "\n", encoding="utf-8")


_OUTER_AIR_BCS = {
    "ABLInletBC",
    "VelocityInletBC",
    "PressureOutletBC",
    "OpeningBC",
    "SymmetryBC",
    "EmptyBC",
}
_OUTER_AIR_TYPES = {"Inlet", "Outlet", "Opening", "Symmetry"}
_OUTER_AIR_NAMES = {
    "inlet",
    "outlet",
    "top",
    "sky",
    "side1",
    "side2",
    "west",
    "east",
    "north",
    "south",
    "front",
    "back",
    "wind_tunnel_inlet",
    "wind_tunnel_outlet",
    "wind_tunnel_top",
    "wind_tunnel_side1",
    "wind_tunnel_side2",
    "wind_tunnel_sky",
}


def _flow_vector_to_wind_dir(vec):
    """Convert flow vector (ux, uy, uz) to meteorological wind-from direction [deg, 0=N, 270=W]."""
    ux = float(vec.x if hasattr(vec, "x") else vec[0])
    uy = float(vec.y if hasattr(vec, "y") else vec[1])
    if math.hypot(ux, uy) < 1e-12:
        return 270.0
    return math.degrees(math.atan2(-ux, -uy)) % 360.0


def _scale_mesh3d(mesh, scale):
    if abs(scale - 1.0) < 1e-12:
        return mesh
    return mesh.scale(scale)


def _surfaces_to_mesh3d(surfaces, scale=1.0):
    meshes = []
    for surf in surfaces:
        geo = surf.geometry
        m3d = _geometry_to_mesh3d(geo)
        if m3d is not None:
            meshes.append(_scale_mesh3d(m3d, scale))
    if not meshes:
        return None
    return meshes[0] if len(meshes) == 1 else Mesh3D.join_meshes(meshes)


def _cluster_surface_bboxes(surfaces, scale=1.0, tol=1e-3):
    """Group connected/touching BoundarySurfaces into distinct axis-aligned building boxes."""
    if not surfaces:
        return []
    boxes = []
    for s in surfaces:
        mn, mx = s.min, s.max
        boxes.append((
            [float(mn.x) * scale, float(mn.y) * scale, float(mn.z) * scale],
            [float(mx.x) * scale, float(mx.y) * scale, float(mx.z) * scale],
        ))

    def _touches(b1, b2):
        return (
            b1[0][0] - tol <= b2[1][0] and b1[1][0] + tol >= b2[0][0]
            and b1[0][1] - tol <= b2[1][1] and b1[1][1] + tol >= b2[0][1]
            and b1[0][2] - tol <= b2[1][2] and b1[1][2] + tol >= b2[0][2]
        )

    n = len(boxes)
    visited = [False] * n
    clusters = []
    for i in range(n):
        if visited[i]:
            continue
        stack = [i]
        visited[i] = True
        cur = (
            [boxes[i][0][0], boxes[i][0][1], boxes[i][0][2]],
            [boxes[i][1][0], boxes[i][1][1], boxes[i][1][2]],
        )
        while stack:
            u = stack.pop()
            for v in range(n):
                if not visited[v] and _touches(boxes[u], boxes[v]):
                    visited[v] = True
                    stack.append(v)
                    for k in range(3):
                        cur[0][k] = min(cur[0][k], boxes[v][0][k])
                        cur[1][k] = max(cur[1][k], boxes[v][1][k])
        clusters.append(cur)
    clusters.sort(key=lambda bb: (bb[0][0], bb[0][1], bb[0][2]))
    return clusters


def _has_ham_props_dict(umcf_dict):
    if not isinstance(umcf_dict, dict):
        return False
    if umcf_dict.get("solver_module") == SOLVER:
        return True
    if umcf_dict.get("ham_set"):
        return True
    ham = umcf_dict.get("ham")
    if isinstance(ham, dict) and ham.get("regions"):
        return True
    return False


def is_coupled_ham_model(model):
    """Return True when a Butterfly Model targets the coupled OF13 ``bfUrbanHAM`` solver."""
    if model is None:
        return False
    if isinstance(model, dict):
        if model.get("type") == "HAMModel":
            return True
        if model.get("type") == "Model":
            ss = model.get("solver_settings") or {}
            if ss.get("solver") == SOLVER:
                return True
            if _has_ham_props_dict((model.get("properties") or {}).get("umcf")):
                return True
            for z in model.get("zones") or ():
                z_u = (z.get("properties") or {}).get("umcf") or {}
                if z_u.get("ham_set"):
                    return True
            for s in model.get("surfaces") or ():
                s_u = (s.get("properties") or {}).get("umcf") or {}
                if s_u.get("ham_construction"):
                    return True
        return False

    ss = getattr(model, "solver_settings", None)
    if ss is not None and getattr(ss, "solver", None) == SOLVER:
        return True
    props = getattr(model, "properties", None)
    umcf = getattr(props, "umcf", None) if props is not None else None
    if umcf is not None:
        if getattr(umcf, "solver_module", None) == SOLVER:
            return True
        if getattr(umcf, "ham_set", None) is not None:
            return True
        ham_cfg = getattr(umcf, "ham", None)
        if ham_cfg is not None and getattr(ham_cfg, "regions", None):
            return True
    raw_umcf = getattr(props, "_raw_extensions", {}).get("umcf") if props is not None else None
    if _has_ham_props_dict(raw_umcf):
        return True

    for z in getattr(model, "zones", ()) or ():
        zprops = getattr(z, "properties", None)
        zu = getattr(zprops, "umcf", None) if zprops is not None else None
        if zu is not None and getattr(zu, "ham_set", None) is not None:
            return True
        zraw = getattr(zprops, "_raw_extensions", {}).get("umcf") if zprops is not None else None
        if isinstance(zraw, dict) and zraw.get("ham_set"):
            return True

    for s in getattr(model, "surfaces", ()) or ():
        sprops = getattr(s, "properties", None)
        su = getattr(sprops, "umcf", None) if sprops is not None else None
        if su is not None and getattr(su, "ham_construction", None) is not None:
            return True
        sraw = getattr(sprops, "_raw_extensions", {}).get("umcf") if sprops is not None else None
        if isinstance(sraw, dict) and sraw.get("ham_construction"):
            return True

    return False


def is_coupled_ham_case(case_dir):
    """Return True if ``case_dir/system/controlDict`` declares ``application bfUrbanHAM;``."""
    ctrl = Path(case_dir) / "system" / "controlDict"
    if not ctrl.is_file():
        return False
    try:
        txt = ctrl.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return bool(re.search(r"\bapplication\s+bfUrbanHAM\s*;", txt))


def _domain_ground_mesh3d(domain_bbox):
    """Build a triangulated Mesh3D spanning the bottom Z=zmin plane of ``domain_bbox``."""
    (xmin, ymin, zmin), (xmax, ymax, _zmax) = domain_bbox
    pts = [
        Point3D(xmin, ymin, zmin),
        Point3D(xmax, ymin, zmin),
        Point3D(xmax, ymax, zmin),
        Point3D(xmin, ymax, zmin),
    ]
    return Mesh3D(pts, [(0, 1, 2), (0, 2, 3)])


def _map_surfaces_to_building_zones(model, building_surfs):
    """Map each building BoundarySurface identifier to its owning Room/solid_building Zone."""
    bldg_zones = [
        z for z in getattr(model, "zones", ()) or ()
        if getattr(z, "role", None) in ("room", "solid_building")
    ]
    if not bldg_zones:
        return {}

    surf_to_zone = {}
    zone_by_id = {str(z.identifier): z for z in bldg_zones}

    # 1. Direct Room.boundary_surfaces membership (live in-memory Room objects)
    for z in bldg_zones:
        for bs in getattr(z, "boundary_surfaces", ()) or ():
            surf_to_zone[str(bs.identifier)] = z

    # 2. Explicit user_data provenance / identifier prefix / bounding-box containment
    tol = 1e-3
    for surf in building_surfs:
        sid = str(surf.identifier)
        if sid in surf_to_zone:
            continue
        ud = getattr(surf, "user_data", None) or {}
        parent_id = ud.get("hb_parent_room") or ud.get("parent_room")
        if parent_id and str(parent_id) in zone_by_id:
            surf_to_zone[sid] = zone_by_id[str(parent_id)]
            continue
        matched = None
        for z in bldg_zones:
            zid = str(z.identifier)
            if sid == zid or sid.startswith(zid + "_"):
                matched = z
                break
        if matched is None:
            smin, smax = surf.min, surf.max
            for z in bldg_zones:
                bb = getattr(z, "bounding_box", None)
                if bb is None:
                    continue
                if (
                    smin.x >= bb.min_point.x - tol and smax.x <= bb.max_point.x + tol
                    and smin.y >= bb.min_point.y - tol and smax.y <= bb.max_point.y + tol
                    and smin.z >= bb.min_point.z - tol and smax.z <= bb.max_point.z + tol
                ):
                    matched = z
                    break
        if matched is not None:
            surf_to_zone[sid] = matched

    return surf_to_zone


def _ham_material_props_to_construction(ham_mat, surf_umcf=None, identifier="ham_material"):
    """Bridge legacy single-layer ``HAMMaterialProperties`` into ``HAMConstruction``."""
    from .properties import HAMConstruction, HAMMaterialLayer

    layer = HAMMaterialLayer(
        zone="layer1",
        model=str(ham_mat.material_model),
        thickness=float(ham_mat.thickness_m),
        n_layers=int(ham_mat.n_solid_layers),
        expansion_ratio=1.2,
        density=float(ham_mat.density),
        capacity=float(ham_mat.specific_heat),
        conductivity=float(ham_mat.thermal_conductivity),
        moisture=0.0,
    )
    albedo = float(getattr(surf_umcf, "albedo", 0.3)) if surf_umcf is not None else 0.3
    emissivity = float(getattr(surf_umcf, "emissivity", 0.9)) if surf_umcf is not None else 0.9
    return HAMConstruction(
        identifier=identifier,
        materials=[layer],
        init_temp_k=float(ham_mat.initial_temperature_k),
        init_pc=float(ham_mat.initial_capillary_pressure),
        init_ws=2.5,
        albedo=albedo,
        emissivity=emissivity,
        indoor_temp_k=293.15,
    )


def _resolve_surface_ham_construction(surf, parent_zone, model_umcf):
    """Resolve effective ``HAMConstruction`` via Face > Room/Zone > Model HAMSet hierarchy."""
    sp = getattr(getattr(surf, "properties", None), "umcf", None)
    zp = getattr(getattr(parent_zone, "properties", None), "umcf", None) if parent_zone is not None else None
    zone_ti = getattr(zp, "indoor_temp_k", None) if zp is not None else None
    stype = str(getattr(surf, "surface_type", "Wall"))

    # 1. Surface-level explicit HAMConstruction (highest priority)
    if sp is not None and getattr(sp, "ham_construction", None) is not None:
        return sp.ham_construction.with_indoor_temp(zone_ti)

    # 2. Zone / Room-level HAMSet
    if zp is not None and getattr(zp, "ham_set", None) is not None:
        cons = zp.ham_set.construction_for_surface_type(stype, indoor_temp_k=zone_ti)
        if cons is not None:
            return cons

    # 3. Model-level default HAMSet
    if model_umcf is not None and getattr(model_umcf, "ham_set", None) is not None:
        cons = model_umcf.ham_set.construction_for_surface_type(stype, indoor_temp_k=zone_ti)
        if cons is not None:
            return cons

    # 4. Backward-compatible single-layer HAMMaterialProperties fallback
    if sp is not None and getattr(sp, "ham_material", None) is not None:
        cons = _ham_material_props_to_construction(
            sp.ham_material, surf_umcf=sp, identifier=f"{surf.identifier}_ham"
        )
        return cons.with_indoor_temp(zone_ti)
    if zp is not None and getattr(zp, "ham_material", None) is not None:
        cons = _ham_material_props_to_construction(
            zp.ham_material, surf_umcf=sp, identifier=f"{parent_zone.identifier}_ham"
        )
        return cons.with_indoor_temp(zone_ti)

    return None


def _construction_to_region_dict(region_name, cons, *, bbox=None, mesh_dict=None):
    """Build a canonical solid ``HAMRegion`` dict from a ``HAMConstruction``."""
    mats = []
    used_zones = set()
    for idx, m in enumerate(cons.materials, 1):
        md = m.to_dict()
        zname = md["zone"]
        if zname in used_zones:
            zname = f"{zname}_{idx}"
            md["zone"] = zname
        used_zones.add(zname)
        mats.append(md)
    return {
        "type": "HAMRegion",
        "name": region_name,
        "role": "solid",
        "bbox": bbox,
        "mesh": mesh_dict,
        "materials": mats,
        "init_temp_k": cons.init_temp_k,
        "init_pc": cons.init_pc,
        "init_ws": cons.init_ws,
        "albedo": cons.albedo,
        "emissivity": cons.emissivity,
        "indoor_temp_k": cons.indoor_temp_k,
    }


def _safe_region_id(base, suffix, used_names):
    """Produce a unique OpenFOAM-safe region identifier."""
    clean_suf = re.sub(r"[^a-zA-Z0-9_]+", "_", str(suffix or "")).strip("_")
    cand = f"{base}_{clean_suf}" if clean_suf else base
    if not re.match(r"^[a-zA-Z_]", cand):
        cand = f"{base}_{cand}"
    cand = cand[:48]
    if cand not in used_names:
        used_names.add(cand)
        return cand
    idx = 2
    while True:
        alt = f"{cand[:44]}_{idx}"
        if alt not in used_names:
            used_names.add(alt)
            return alt
        idx += 1


def model_to_ham_request(model):
    """Translate a unified Butterfly ``Model`` (with ``properties.umcf``) into a ``bfUrbanHAM`` request.

    Cooperatively fuses:
    - Air computational domain, buildings (``BF Face`` or ``BF Room``), ground & meshing
      controls from ``Model`` (``surfaces``, ``zones``, ``mesh_settings``).
    - Hourly meteorological forcing from ``model.properties.umcf.weather`` (or ``ABLInletBC``).
    - Coupled porous solid layers resolved hierarchically via
      ``Face.properties.umcf.ham_construction`` > ``Room/Zone.properties.umcf.ham_set`` >
      ``Model.properties.umcf.ham_set`` (auto-grouped by construction signature with zero
      duplicate geometry wiring), plus optional explicit ``model.properties.umcf.ham.regions``
      overrides (``BF HAM Region``).
    - Grass evapotranspiration from ``model.properties.umcf.grass`` (``BF UMCF Surface Props``).
    - Tree canopy vegetation from ``model.properties.umcf.vegetation`` + ``Zone(role='vegetation_canopy')``
      (``BF UMCF Vegetation``).
    """
    from butterfly.model import Model
    from butterfly.units import conversion_factor_to_meters

    if isinstance(model, dict):
        if model.get("type") == "HAMModel":
            return model
        if model.get("type") == "Model":
            model = Model.from_dict(model)
        else:
            raise ValueError(f"Unsupported HAM input dict type: {model.get('type')!r}")

    scale = float(conversion_factor_to_meters(getattr(model, "units", "Meters")))
    umcf = getattr(getattr(model, "properties", None), "umcf", None)
    ham_cfg = getattr(umcf, "ham", None) if umcf is not None else None
    wx_cfg = getattr(umcf, "weather", None) if umcf is not None else None

    # 1. Domain bounding box (block_mesh first, fallback to model.bounding_box)
    ms = getattr(model, "mesh_settings", None)
    bm = getattr(ms, "block_mesh", None) if ms is not None else None
    shm = getattr(ms, "snappy_hex_mesh", None) if ms is not None else None
    if (
        bm is not None
        and getattr(bm, "min_point", None) is not None
        and getattr(bm, "max_point", None) is not None
    ):
        mn, mx = bm.min_point, bm.max_point
        domain_bbox = (
            [float(mn.x) * scale, float(mn.y) * scale, float(mn.z) * scale],
            [float(mx.x) * scale, float(mx.y) * scale, float(mx.z) * scale],
        )
    elif model.bounding_box is not None:
        mn, mx = model.bounding_box.min_point, model.bounding_box.max_point
        domain_bbox = (
            [float(mn.x) * scale, float(mn.y) * scale, float(mn.z) * scale],
            [float(mx.x) * scale, float(mx.y) * scale, float(mx.z) * scale],
        )
    else:
        raise ValueError(
            "Coupled UMCF-HAM model requires a domain bounding box via "
            "BF BlockMesh Settings / BF Wind Tunnel / BF Model surfaces."
        )

    # 2. Separate building surfaces, ground surfaces, and outer air boundaries
    building_surfs = []
    ground_surfs = []
    abl_bc = None
    ground_z0 = None
    surf_by_id = {}
    for surf in model.surfaces:
        sid = str(surf.identifier)
        surf_by_id[sid] = surf
        bc = getattr(surf, "boundary_condition", None)
        bc_name = type(bc).__name__
        stype = str(getattr(surf, "surface_type", "Wall"))
        if bc_name == "ABLInletBC" and abl_bc is None:
            abl_bc = bc
        if bc_name in _OUTER_AIR_BCS or stype in _OUTER_AIR_TYPES or sid.lower() in _OUTER_AIR_NAMES:
            continue
        if stype in ("Ground", "Terrain") or sid.lower() == "ground" or sid.lower().startswith("ground_"):
            ground_surfs.append(surf)
            if ground_z0 is None and getattr(bc, "roughness_z0", None):
                ground_z0 = float(bc.roughness_z0)
        else:
            building_surfs.append(surf)

    solid_bldg_zones = [
        z for z in model.zones
        if getattr(z, "role", None) in ("solid_building", "room")
        and getattr(z, "bounding_box", None) is not None
    ]
    if solid_bldg_zones:
        bldg_bboxes = [
            (
                [
                    float(z.bounding_box.min_point.x) * scale,
                    float(z.bounding_box.min_point.y) * scale,
                    float(z.bounding_box.min_point.z) * scale,
                ],
                [
                    float(z.bounding_box.max_point.x) * scale,
                    float(z.bounding_box.max_point.y) * scale,
                    float(z.bounding_box.max_point.z) * scale,
                ],
            )
            for z in solid_bldg_zones
        ]
        bldg_bboxes.sort(key=lambda bb: (bb[0][0], bb[0][1], bb[0][2]))
    else:
        bldg_bboxes = _cluster_surface_bboxes(building_surfs, scale=scale)

    surf_to_zone = _map_surfaces_to_building_zones(model, building_surfs)

    # 3. Resolve air-domain mesh mode
    req_mode = getattr(ham_cfg, "mesh_mode", "auto") if ham_cfg is not None else "auto"
    if req_mode == "auto":
        has_mesh_surf = any(isinstance(s.geometry, Mesh3D) for s in building_surfs + ground_surfs)
        if ms is not None and getattr(ms, "backend", None) == "blockMesh":
            mode = "block_mesh"
        elif has_mesh_surf or len(bldg_bboxes) != 2:
            mode = "snappy_hex_mesh"
        else:
            mode = "block_mesh"
    else:
        mode = req_mode

    default_z0 = 0.03 if mode == "block_mesh" else 0.05
    z0 = (
        float(ham_cfg.roughness_z0)
        if (ham_cfg is not None and ham_cfg.roughness_z0 is not None)
        else (
            float(abl_bc.roughness_z0)
            if (abl_bc is not None and getattr(abl_bc, "roughness_z0", None))
            else (ground_z0 if ground_z0 is not None else default_z0)
        )
    )

    cell_size = float(getattr(bm, "cell_size", 15.0) or 15.0) * scale if bm is not None else 15.0
    max_ref = 0
    for s in building_surfs:
        rlev = getattr(s, "refinement_level", (0, 0))
        if rlev:
            max_ref = max(max_ref, int(max(rlev)))
    refinement = max_ref if max_ref > 0 else 2

    mesh_dict = {
        "type": "HAMDomain",
        "mode": mode,
        "domain_bbox": domain_bbox,
        "building_bboxes": bldg_bboxes,
        "cell_size": cell_size,
        "refinement": refinement,
        "z0": z0,
        "fine": bool(getattr(ham_cfg, "fine_grid", False)) if ham_cfg is not None else False,
    }
    if shm is not None and getattr(shm, "location_in_mesh", None) is not None:
        lp = shm.location_in_mesh
        mesh_dict["location_in_mesh"] = [float(lp.x) * scale, float(lp.y) * scale, float(lp.z) * scale]

    if mode == "snappy_hex_mesh":
        bldg_mesh = _surfaces_to_mesh3d(building_surfs, scale=scale)
        if bldg_mesh is None:
            raise ValueError(
                "Coupled UMCF-HAM SnappyHexMesh mode requires building BF Face or BF Room geometry in BF Model."
            )
        mesh_dict["buildings_mesh"] = bldg_mesh.to_dict()
        mn, mx = bldg_mesh.min, bldg_mesh.max
        mesh_dict["buildings_bbox"] = (
            [float(mn.x), float(mn.y), float(mn.z)],
            [float(mx.x), float(mx.y), float(mx.z)],
        )
        gnd_mesh = _surfaces_to_mesh3d(ground_surfs, scale=scale)
        if gnd_mesh is not None:
            mesh_dict["ground_mesh"] = gnd_mesh.to_dict()

    # 4. Meteorological forcing (BF UMCF Weather -> ABLInletBC / epw_file fallback)
    if wx_cfg is not None:
        weather_dict = {
            "epw_file": wx_cfg.epw_file,
            "start_month": wx_cfg.start_month,
            "start_day": wx_cfg.start_day,
            "speed": wx_cfg.wind_speed,
            "wind_dir": wx_cfg.wind_dir,
            "offset": wx_cfg.temp_offset,
            "air_temp": wx_cfg.air_temp,
            "rel_humid": wx_cfg.rel_humid,
            "direct_rad": wx_cfg.direct_rad,
            "diffuse_rad": wx_cfg.diffuse_rad,
        }
    else:
        w_speed = float(getattr(abl_bc, "reference_velocity", 5.0)) if abl_bc is not None else 5.0
        w_dir = (
            _flow_vector_to_wind_dir(abl_bc.flow_direction)
            if (abl_bc is not None and getattr(abl_bc, "flow_direction", None) is not None)
            else 270.0
        )
        weather_dict = {
            "epw_file": getattr(umcf, "epw_file", None) if umcf is not None else None,
            "start_month": 7,
            "start_day": 21,
            "speed": w_speed,
            "wind_dir": w_dir,
            "offset": 0.0,
            "air_temp": None,
            "rel_humid": None,
            "direct_rad": None,
            "diffuse_rad": None,
        }

    # 5. Cooperative grass lookup from BF UMCF Surface Props (`umcf.grass`)
    grass_by_patch = {}
    if umcf is not None and getattr(umcf, "grass", None) is not None:
        for feat in umcf.grass.features.values():
            for pname in feat.patches:
                p_str = str(pname)
                grass_by_patch[p_str] = float(feat.leaf_area_index)
                if p_str.startswith("air_to_"):
                    grass_by_patch[p_str[len("air_to_"):]] = float(feat.leaf_area_index)
    for surf in model.surfaces:
        sp = getattr(getattr(surf, "properties", None), "umcf", None)
        if sp is not None and getattr(sp, "land_cover", None) == "grass":
            sid = str(surf.identifier)
            if sid not in grass_by_patch:
                grass_by_patch[sid] = float(getattr(umcf.grass, "leaf_area_index", 2.0) if umcf else 2.0)

    # 6. Porous solid HAM regions: explicit BF HAM Regions + auto-derived from Face/Room/Model HAMSet
    regions_out = []
    explicit_names = set()
    if ham_cfg is not None:
        for reg in ham_cfg.regions:
            r_dict = {
                "type": "HAMRegion",
                "name": reg.name,
                "role": "solid",
                "bbox": (
                    [
                        [c * scale for c in reg.bbox[0]],
                        [c * scale for c in reg.bbox[1]],
                    ]
                    if reg.bbox is not None
                    else None
                ),
                "mesh": reg.mesh,
                "materials": [m.to_dict() for m in reg.materials],
                "init_temp_k": reg.init_temp_k,
                "init_pc": reg.init_pc,
                "init_ws": reg.init_ws,
                "albedo": reg.albedo,
                "emissivity": reg.emissivity,
                "indoor_temp_k": reg.indoor_temp_k,
            }
            if mode == "snappy_hex_mesh" and r_dict["mesh"] is None:
                if reg.name == "buildings" and "buildings_mesh" in mesh_dict:
                    r_dict["mesh"] = mesh_dict["buildings_mesh"]
                elif reg.name == "ground" and "ground_mesh" in mesh_dict:
                    r_dict["mesh"] = mesh_dict["ground_mesh"]
                elif reg.name in surf_by_id:
                    m_auto = _surfaces_to_mesh3d([surf_by_id[reg.name]], scale=scale)
                    if m_auto is not None:
                        r_dict["mesh"] = m_auto.to_dict()

            # Couple UMCF GrassProperties onto matching HAM solid patch
            lai = grass_by_patch.get(reg.name) or grass_by_patch.get(f"air_to_{reg.name}")
            if lai is not None and lai > 0.0:
                r_dict["grass_lai"] = lai
            regions_out.append(r_dict)
            explicit_names.add(reg.name)

    # 6b. Auto-derive solid HAM regions from hierarchical Face > Room/Zone > Model HAMSet
    model_ham_set = getattr(umcf, "ham_set", None) if umcf is not None else None
    bldg_resolved = []
    for surf in building_surfs:
        cons = _resolve_surface_ham_construction(surf, surf_to_zone.get(str(surf.identifier)), umcf)
        if cons is not None:
            bldg_resolved.append((surf, cons))

    ground_resolved = []
    for surf in ground_surfs:
        cons = _resolve_surface_ham_construction(surf, None, umcf)
        if cons is not None:
            ground_resolved.append((surf, cons))

    if mode == "block_mesh":
        # Structured street canyon: derive street / leeward / windward unless explicitly overridden
        if "street" not in explicit_names:
            street_cons = (
                ground_resolved[0][1]
                if ground_resolved
                else (
                    model_ham_set.construction_for_surface_type("Ground")
                    if model_ham_set is not None
                    else None
                )
            )
            if street_cons is not None:
                sr = _construction_to_region_dict("street", street_cons)
                lai = grass_by_patch.get("street") or grass_by_patch.get("air_to_street") or grass_by_patch.get("ground")
                if lai is not None and lai > 0.0:
                    sr["grass_lai"] = lai
                regions_out.append(sr)

        if bldg_resolved or (model_ham_set is not None and model_ham_set.wall_construction is not None):
            # Split surfaces by canyon midpoint when two buildings exist so west (leeward)
            # and east (windward) Rooms can carry distinct HAM constructions / indoor temperatures.
            mid_x = None
            if len(bldg_bboxes) == 2:
                mid_x = 0.5 * (bldg_bboxes[0][1][0] + bldg_bboxes[1][0][0])

            lee_cons = None
            wind_cons = None
            for surf, cons in bldg_resolved:
                cx = 0.5 * (float(surf.min.x) + float(surf.max.x)) * scale
                if mid_x is not None:
                    if cx <= mid_x and lee_cons is None:
                        lee_cons = cons
                    elif cx > mid_x and wind_cons is None:
                        wind_cons = cons
                else:
                    if lee_cons is None:
                        lee_cons = cons
                    if wind_cons is None:
                        wind_cons = cons

            fallback_wall = (
                model_ham_set.construction_for_surface_type("Wall")
                if model_ham_set is not None
                else (lee_cons or wind_cons)
            )
            lee_cons = lee_cons or fallback_wall
            wind_cons = wind_cons or fallback_wall

            if "leeward" not in explicit_names and lee_cons is not None:
                regions_out.append(_construction_to_region_dict("leeward", lee_cons))
            if "windward" not in explicit_names and wind_cons is not None:
                regions_out.append(_construction_to_region_dict("windward", wind_cons))
    else:
        # Urban district (SnappyHexMesh): group buildings by identical HAMConstruction signature
        used_region_names = set(explicit_names)
        if bldg_resolved and "buildings" not in explicit_names:
            groups = {}
            group_order = []
            for surf, cons in bldg_resolved:
                sig = cons.signature()
                if sig not in groups:
                    groups[sig] = {"cons": cons, "surfs": []}
                    group_order.append(sig)
                groups[sig]["surfs"].append(surf)

            # Unassigned building surfaces (if any) still belong to the air mesh
            assigned_ids = {str(s.identifier) for s, _ in bldg_resolved}
            unassigned_bldg = [s for s in building_surfs if str(s.identifier) not in assigned_ids]

            if len(group_order) == 1 and not unassigned_bldg:
                only = groups[group_order[0]]
                reg_d = _construction_to_region_dict(
                    "buildings", only["cons"], mesh_dict=mesh_dict["buildings_mesh"]
                )
                lai = grass_by_patch.get("buildings") or grass_by_patch.get("air_to_buildings")
                if lai is not None and lai > 0.0:
                    reg_d["grass_lai"] = lai
                regions_out.append(reg_d)
                used_region_names.add("buildings")
            else:
                bldg_groups_mesh = []
                for idx, sig in enumerate(group_order):
                    grp = groups[sig]
                    g_mesh = _surfaces_to_mesh3d(grp["surfs"], scale=scale)
                    if g_mesh is None:
                        continue
                    g_mesh_dict = g_mesh.to_dict()
                    if idx == 0 and "buildings" not in used_region_names:
                        rname = "buildings"
                        used_region_names.add(rname)
                    else:
                        rname = _safe_region_id("buildings", grp["cons"].identifier, used_region_names)
                    bldg_groups_mesh.append({"name": rname, "mesh": g_mesh_dict})
                    reg_d = _construction_to_region_dict(rname, grp["cons"], mesh_dict=g_mesh_dict)
                    lai = grass_by_patch.get(rname) or grass_by_patch.get(f"air_to_{rname}")
                    if lai is not None and lai > 0.0:
                        reg_d["grass_lai"] = lai
                    regions_out.append(reg_d)
                if unassigned_bldg:
                    un_mesh = _surfaces_to_mesh3d(unassigned_bldg, scale=scale)
                    if un_mesh is not None:
                        un_name = _safe_region_id("buildings", "context", used_region_names)
                        bldg_groups_mesh.append({"name": un_name, "mesh": un_mesh.to_dict()})
                if len(bldg_groups_mesh) > 1 or (
                    len(bldg_groups_mesh) == 1 and bldg_groups_mesh[0]["name"] != "buildings"
                ):
                    mesh_dict["building_groups"] = bldg_groups_mesh

        if "ground" not in explicit_names:
            gnd_cons = (
                ground_resolved[0][1]
                if ground_resolved
                else (
                    model_ham_set.construction_for_surface_type("Ground")
                    if model_ham_set is not None
                    else None
                )
            )
            if gnd_cons is not None:
                g_mesh_dict = mesh_dict.get("ground_mesh")
                if g_mesh_dict is None:
                    g_mesh_dict = _domain_ground_mesh3d(domain_bbox).to_dict()
                    mesh_dict["ground_mesh"] = g_mesh_dict
                reg_g = _construction_to_region_dict("ground", gnd_cons, mesh_dict=g_mesh_dict)
                lai = grass_by_patch.get("ground") or grass_by_patch.get("air_to_ground")
                if lai is None:
                    for gs in ground_surfs:
                        lai = grass_by_patch.get(str(gs.identifier))
                        if lai is not None:
                            break
                if lai is not None and lai > 0.0:
                    reg_g["grass_lai"] = lai
                regions_out.append(reg_g)

    # 7. Cooperative tree canopy vegetation from BF UMCF Vegetation (`umcf.vegetation` + canopy Zones)
    veg_zones = [
        z for z in model.zones
        if getattr(z, "role", None) == "vegetation_canopy"
        or (
            getattr(z, "role", None) not in ("room", "solid_building", "solid_ground", "fluid_air")
            and getattr(getattr(getattr(z, "properties", None), "umcf", None), "zone_kind", None) == "vegetation"
        )
    ]
    veg_props = getattr(umcf, "vegetation", None) if umcf is not None else None
    veg_features = list(veg_props.features.values()) if veg_props is not None else []
    if veg_zones or veg_features:
        vz = veg_zones[0] if veg_zones else None
        vf = veg_features[0] if veg_features else None
        zp = getattr(getattr(vz, "properties", None), "umcf", None) if vz is not None else None

        lad_val = None
        if vf is not None and vf.leaf_area_density is not None:
            lad_val = float(vf.leaf_area_density)
        elif zp is not None and getattr(zp, "leaf_area_density", None) is not None:
            lad_val = float(zp.leaf_area_density)
        elif vf is not None:
            lad_val = float(vf.leaf_area_index) / max(float(vf.height), 1e-3)
        else:
            lad_val = 1.0

        v_bbox = None
        v_mesh = None
        if vz is not None:
            ud = getattr(vz, "user_data", None) or {}
            if isinstance(ud.get("canopy_mesh"), dict):
                v_mesh = ud["canopy_mesh"]
                if abs(scale - 1.0) >= 1e-12:
                    v_mesh = _scale_mesh3d(_geometry_to_mesh3d(v_mesh), scale).to_dict()
            if getattr(vz, "bounding_box", None) is not None:
                mn, mx = vz.bounding_box.min_point, vz.bounding_box.max_point
                v_bbox = (
                    [float(mn.x) * scale, float(mn.y) * scale, float(mn.z) * scale],
                    [float(mx.x) * scale, float(mx.y) * scale, float(mx.z) * scale],
                )
            if v_mesh is None and mode == "snappy_hex_mesh" and getattr(vz, "faces", None):
                f_meshes = [_scale_mesh3d(f.triangulated_mesh3d, scale) for f in vz.faces]
                if f_meshes:
                    joined = f_meshes[0] if len(f_meshes) == 1 else Mesh3D.join_meshes(f_meshes)
                    v_mesh = joined.to_dict()

        kc_val = float(getattr(veg_props, "kc", 0.5)) if veg_props is not None else 0.5
        regions_out.append({
            "type": "HAMRegion",
            "name": "vegetation",
            "role": "vegetation",
            "bbox": v_bbox,
            "mesh": v_mesh,
            "materials": [],
            "lad": lad_val,
            "kc": kc_val,
        })

    # 8. Solver time & coupling controls
    ss = getattr(model, "solver_settings", None)
    if ham_cfg is not None:
        hours = int(ham_cfg.hours)
        iterations = int(ham_cfg.iterations)
        max_solid_step = float(ham_cfg.max_solid_step)
        damping = ham_cfg.damping
    else:
        hours = 1
        iterations = int(getattr(ss, "end_time", 120)) if ss is not None else 120
        max_solid_step = 30.0
        damping = None

    request = {
        "type": "HAMModel",
        "identifier": getattr(model, "identifier", "umcf_ham"),
        "mesh": mesh_dict,
        "weather": weather_dict,
        "regions": regions_out,
        "hours": hours,
        "iterations": iterations,
        "max_solid_step": max_solid_step,
        "damping": damping,
    }
    if getattr(umcf, "humidity_reference_patch", None):
        request["humidity_reference_patch"] = umcf.humidity_reference_patch
    if getattr(ham_cfg, "pressure_outlets", False):
        request["pressure_outlets"] = True
    turb = getattr(ss, "turbulence_model", None)
    # Older models may carry the generic SST default. The HAM writer
    # supplies k and epsilon and cannot supply an omega equation.
    if (getattr(ss, "solver", None) == SOLVER and
            getattr(turb, "model_name", None) in ("kEpsilon", "RNGkEpsilon", "realizableKE")):
        request["air_solver"] = {
            "model": turb.model_name,
            "nut_max_coeff": turb.nut_max_coeff,
            "relaxation_factors": dict(ss.relaxation_factors),
            "residual_controls": dict(ss.residual_controls),
            "linear_tolerance": ss.linear_tolerance,
            "upwind": ss.schemes_preset == "robust_first_order",
        }
    return request


def _normalize_ham_request(model):
    """Accept a Butterfly Model, Model dict, or legacy HAMModel dict."""
    if isinstance(model, dict) and model.get("type") == "HAMModel":
        return model
    return model_to_ham_request(model)


def write_ham_case(model, root, *, overwrite=False):
    """Write a complete Foundation 13 ``bfUrbanHAM`` case and return ordered preparation steps."""
    import shutil

    model = _normalize_ham_request(model)
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        if not overwrite:
            raise FileExistsError("Use an empty output directory.")
        for child in ("0", "constant", "system"):
            target = root / child
            if target.exists():
                shutil.rmtree(target)

    domain = model["mesh"]
    mode = domain.get("mode", "block_mesh")
    is_district = mode == "snappy_hex_mesh"
    regions = model["regions"]
    has_ham = any(r["role"] in ("solid", "vegetation") for r in regions)
    wx = _resolve_weather(model["weather"])

    dictionary(root / "system/controlDict", _control_dict(model, is_district, wx["wind_dir"]))
    if is_district:
        _write_district_case(model, root, wx)
    else:
        _write_canyon_case(model, root, wx)
    _write_weather_files(root, wx, has_ham=has_ham, is_district=is_district)
    return preparation(model)


def preparation(model):
    """Return the validated OpenFOAM preparation sequence for the parametric HAM model."""
    model = _normalize_ham_request(model)
    domain = model["mesh"]
    is_district = domain.get("mode") == "snappy_hex_mesh"
    solids = [r for r in model["regions"] if r["role"] == "solid"]
    trees = any(r["role"] == "vegetation" for r in model["regions"])
    has_ham = bool(solids or trees)

    groups = {}
    if not is_district:
        groups["Air"] = ["blockMesh -region air", "createPatch -region air -overwrite"]
        if solids:
            groups["Air"].append("changeDictionary -region air")
        for reg in solids:
            rname = name(reg["name"])
            groups["solid:" + rname] = [
                f"blockMesh -region {rname}",
                f"changeDictionary -region {rname}",
                f"topoSet -region {rname}",
            ]
        if trees:
            groups["Canopy"] = [
                "copy constant/air/polyMesh constant/vegetation/polyMesh",
                "topoSet -region vegetation -dict system/air/topoSetDict",
                "splitMeshRegions -region vegetation -cellZones",
                "move constant/vegetation/polyMesh system/beforeSplit",
                "move constant/region1/polyMesh constant/vegetation/polyMesh",
                "move constant/trees system/otherRegions",
                "copy 0/vegetationInitial 0/vegetation",
                "createPatch -region vegetation -overwrite",
                "changeDictionary -region vegetation",
            ]
    else:
        air = ["blockMesh", "surfaceFeatures"]
        if trees:
            air += [
                "copy constant/polyMesh constant/background",
                "copy system/snappyHexMeshDict.air system/snappyHexMeshDict",
            ]
        air += ["snappyHexMesh -overwrite", "move constant/polyMesh constant/air/polyMesh"]
        if solids:
            air.append("changeDictionary -region air")
        groups["Air"] = air
        if trees:
            groups["Canopy"] = [
                "move constant/background constant/polyMesh",
                "copy system/snappyHexMeshDict.veg system/snappyHexMeshDict",
                "snappyHexMesh -overwrite",
                "move constant/polyMesh constant/vegetation/polyMesh",
                "createPatch -region vegetation -overwrite",
                "changeDictionary -region vegetation",
            ]
        for reg in solids:
            rname = name(reg["name"])
            n_mats = len(reg["materials"])
            s_steps = [
                f"copy system/{rname}/extrudeMeshDict_{rname}_layer1 system/extrudeMeshDict",
                "extrudeMesh",
            ]
            if n_mats == 2:
                s_steps += [
                    f"copy system/{rname}/extrudeMeshDict_{rname}_layer2 system/extrudeMeshDict",
                    "extrudeMesh",
                    "move constant/polyMesh/sets/addedCells.gz constant/polyMesh/sets/addedCells_layer2.gz",
                ]
            s_steps += [
                f"move constant/polyMesh constant/{rname}/polyMesh",
                f"createPatch -region {rname} -overwrite",
                f"changeDictionary -region {rname}",
                f"topoSet -region {rname}",
            ]
            groups["solid:" + rname] = s_steps

    # Hydrostatic pressure initialization improves first-hour stability
    p0 = 101325.0 if is_district else 100000.0
    groups["Initial conditions"] = [f"hydrostatic air {p0:g} 1.2 -9.81"]

    if trees:
        groups["Leaf area"] = ["topoSet -region air", "setFields -region air"]

    if has_ham:
        target = "vegetation" if trees else "air"
        solar = ["faceAgglomerate -region " + target]
        if trees:
            solar.append("calcLAI -region air")
        groups["Radiation"] = solar + [
            "viewFactorsGen -region " + target,
            "solarRayTracingGen -region " + target,
        ]

    steps = [line for group in groups.values() for line in group]
    validate_steps(steps)
    return steps


def run_ham(output_dir, request, action="solve", config=None, monitor=None):
    """Stage, prepare, and run a coupled ``bfUrbanHAM`` case on WSL2 OpenFOAM 13."""
    from tempfile import TemporaryDirectory
    from butterfly_openfoam.workflow import execute_case_plan, _new_directory, _save, _win_path

    ham_request = _normalize_ham_request(request)

    if action == "write":
        root = _new_directory(output_dir)
        steps = write_ham_case(ham_request, root)
        return _save(root, dict(runtime="foundation_v13", solver=SOLVER, stage="written", steps=steps))

    with TemporaryDirectory(prefix="bf_ham_") as tmp:
        steps = write_ham_case(ham_request, tmp)
        env = (
            f'ham="{HAM_ROOT}"\n'
            'test -x "$ham/bin/bfUrbanHAM" || { echo "Run python -m butterfly_solvers first" >&2; exit 1; }\n'
            'export PATH="$ham/bin:$PATH" LD_LIBRARY_PATH="$ham/lib:$LD_LIBRARY_PATH"\n'
        )
        plan = dict(template=_win_path(tmp), solver=SOLVER, steps=steps, settings=[])
        return execute_case_plan(output_dir, plan, "foundation_v13", action, config, monitor, env)


run_ham.long_solve = True
