# coding: utf-8
"""Post-processed CFD result containers and pedestrian wind comfort classifiers."""
import math
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from .geometry import coerce_point3d
from .iaq import EN16798_CATEGORIES, IAQResult, classify_en16798_co2
from .mesh import MeshQualityReport
from .typing import valid_identifier


def _is_missing_value(val):
    if val is None:
        return True
    if isinstance(val, (int, float)):
        return math.isnan(val) or math.isinf(val)
    if isinstance(val, (list, tuple)):
        return any(v is None or (isinstance(v, (int, float)) and (math.isnan(v) or math.isinf(v))) for v in val)
    return False


def _sanitize_json_value(val):
    """Convert non-finite entries to None for RFC 8259 JSON validity."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return None if _is_missing_value(val) else float(val)
    if isinstance(val, (list, tuple)):
        if any(v is None or (isinstance(v, (int, float)) and (math.isnan(v) or math.isinf(v))) for v in val):
            return None
        return [float(v) for v in val]
    return val


class ProbeResult(object):
    """1:1 point-mapped scalar/vector post-processing result with NaN/None support.

    Out-of-domain probe points may be represented as ``float('nan')`` or ``None``
    in Python; ``to_dict()`` serializes them cleanly as JSON ``null`` (``None``).
    """
    __slots__ = ('_identifier', '_points', '_fields', '_mesh', '_time_step')

    def __init__(self, identifier, points, fields, mesh=None, time_step=None):
        self._identifier = valid_identifier(identifier, 'ProbeResult identifier')
        self._points = tuple(coerce_point3d(p, 'point') for p in points)
        if not isinstance(fields, dict):
            raise TypeError('fields must be a dict mapping field name to value list.')
        n_pts = len(self._points)
        cleaned_fields = {}
        for name, vals in fields.items():
            val_list = list(vals)
            if len(val_list) != n_pts:
                raise ValueError(
                    'Field {!r} has length {}, expected {} to match points.'.format(
                        name, len(val_list), n_pts
                    )
                )
            cleaned_fields[str(name)] = val_list
        self._fields = cleaned_fields
        if mesh is not None and not isinstance(mesh, Mesh3D):
            raise TypeError('mesh must be a Mesh3D or None. Got {}.'.format(type(mesh)))
        self._mesh = mesh
        self._time_step = None if time_step is None else float(time_step)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'ProbeResult':
            raise ValueError('Expected ProbeResult dict, got type={!r}.'.format(data.get('type')))
        pts = [Point3D.from_dict(p) for p in data['points']]
        mesh = Mesh3D.from_dict(data['mesh']) if data.get('mesh') else None
        return cls(
            identifier=data['identifier'],
            points=pts,
            fields=data['fields'],
            mesh=mesh,
            time_step=data.get('time_step'),
        )

    @property
    def identifier(self):
        return self._identifier

    @property
    def points(self):
        return self._points

    @property
    def fields(self):
        return self._fields

    @property
    def mesh(self):
        return self._mesh

    @property
    def time_step(self):
        return self._time_step

    def valid_mask(self, field_name):
        """Return list of booleans noting which probe points have valid (non-NaN/non-None) values."""
        return [not _is_missing_value(v) for v in self._fields[field_name]]

    def n_valid(self, field_name):
        """Return the count of valid in-domain samples for field_name."""
        return sum(1 for ok in self.valid_mask(field_name) if ok)

    def n_out_of_domain(self, field_name):
        """Return the count of missing or out-of-domain samples for field_name."""
        return sum(1 for ok in self.valid_mask(field_name) if not ok)

    def velocity_magnitudes(self, field_name='U', nan_for_missing=True):
        """Compute scalar speed ``|U|`` for a 3-component vector field, preserving indices."""
        missing = float('nan') if nan_for_missing else None
        result = []
        for val in self._fields[field_name]:
            if _is_missing_value(val):
                result.append(missing)
            elif isinstance(val, (list, tuple)) and len(val) == 3:
                result.append(math.sqrt(val[0] ** 2 + val[1] ** 2 + val[2] ** 2))
            else:
                result.append(abs(float(val)))
        return result

    def to_dict(self):
        return {
            'type': 'ProbeResult',
            'identifier': self._identifier,
            'points': [p.to_dict() for p in self._points],
            'fields': {
                name: [_sanitize_json_value(v) for v in vals]
                for name, vals in self._fields.items()
            },
            'mesh': self._mesh.to_dict() if self._mesh is not None else None,
            'time_step': self._time_step,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'ProbeResult({}, points={}, fields={})'.format(
            self._identifier, len(self._points), list(self._fields.keys())
        )


class MeshResult(object):
    """Surface/cutting-plane/iso-surface mesh field result."""
    __slots__ = ('_identifier', '_mesh', '_fields', '_time_step')

    def __init__(self, identifier, mesh, fields, time_step=None):
        self._identifier = valid_identifier(identifier, 'MeshResult identifier')
        if not isinstance(mesh, Mesh3D):
            raise TypeError('mesh must be a Mesh3D. Got {}.'.format(type(mesh)))
        self._mesh = mesh
        self._fields = {str(k): list(v) for k, v in fields.items()}
        self._time_step = None if time_step is None else float(time_step)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'MeshResult':
            raise ValueError('Expected MeshResult dict, got type={!r}.'.format(data.get('type')))
        return cls(
            identifier=data['identifier'],
            mesh=Mesh3D.from_dict(data['mesh']),
            fields=data['fields'],
            time_step=data.get('time_step'),
        )

    @property
    def identifier(self):
        return self._identifier

    @property
    def mesh(self):
        return self._mesh

    @property
    def fields(self):
        return self._fields

    @property
    def time_step(self):
        return self._time_step

    def to_dict(self):
        return {
            'type': 'MeshResult',
            'identifier': self._identifier,
            'mesh': self._mesh.to_dict(),
            'fields': {
                name: [_sanitize_json_value(v) for v in vals]
                for name, vals in self._fields.items()
            },
            'time_step': self._time_step,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'MeshResult({}, faces={}, fields={})'.format(
            self._identifier, len(self._mesh.faces), list(self._fields.keys())
        )


COMFORT_STANDARDS = ('lawson_lddc', 'nen8100')


_WIND_LIMITS = {'lawson_lddc': (4.0, 6.0, 8.0, 10.0, 15.0), 'nen8100': (5.0, 15.0)}


def _comfort_grade(standard, probabilities):
    """Use identical strict cutoffs for raw hourly and sector-weighted wind."""
    if standard == 'lawson_lddc':
        limits = ((4.0, 'Sitting'), (6.0, 'Standing'), (8.0, 'Strolling'),
                  (10.0, 'BusinessWalking'))
        for speed, grade in limits:
            if probabilities[speed] < 0.05:
                return grade
        return 'Uncomfortable'
    for limit, grade in ((0.025, 'A'), (0.05, 'B'), (0.10, 'C'), (0.20, 'D')):
        if probabilities[5.0] < limit:
            return grade
    return 'E'


def _weather_sector(sectors, speed, direction):
    """Resolve EPW records. A 999 code indicates missing data, never extreme wind."""
    if _is_missing_value(speed) or _is_missing_value(direction):
        return None
    speed, direction = float(speed), float(direction)
    if not (0 <= speed < 999 and 0 <= direction <= 360):
        return None
    return min(range(len(sectors)),
               key=lambda j: abs((direction - sectors[j] + 180.0) % 360.0 - 180.0))


def _count_above(speeds, factor, threshold):
    """Binary search on the actual products to preserve exact threshold ties."""
    lo, hi = 0, len(speeds)
    while lo < hi:
        mid = (lo + hi) // 2
        if speeds[mid] * factor > threshold:
            hi = mid
        else:
            lo = mid + 1
    return len(speeds) - lo


def _wind_counts(standard, hourly_wind_speeds):
    thresholds = _WIND_LIMITS[standard]
    for series in hourly_wind_speeds:
        vals = [float(v) for v in series if not _is_missing_value(v)]
        yield len(vals), {th: sum(1 for v in vals if v > th) for th in thresholds}


def _sector_counts(standard, grouped, factors, point_count):
    for idx in range(point_count):
        counts = {th: 0 for th in _WIND_LIMITS[standard]}
        total = 0
        for speeds, row in zip(grouped, factors):
            factor = row[idx]
            if _is_missing_value(factor):
                continue
            factor = float(factor)
            if factor < 0:
                raise ValueError('Wind speed amplification factors must be non-negative.')
            total += len(speeds)
            if factor > 0 and speeds:
                for th in counts:
                    counts[th] += _count_above(speeds, factor, th)
        yield total, counts


class WindComfortResult(object):
    """Pedestrian wind comfort classification result (Lawson LDDC 2001 & NEN 8100)."""
    __slots__ = (
        '_identifier', '_standard', '_points', '_categories',
        '_exceedance_probabilities', '_safety_exceeded', '_mesh',
    )

    def __init__(
        self,
        identifier,
        standard,
        points,
        categories,
        exceedance_probabilities,
        safety_exceeded,
        mesh=None,
    ):
        self._identifier = valid_identifier(identifier, 'WindComfortResult identifier')
        if standard not in COMFORT_STANDARDS:
            raise ValueError(
                'Invalid comfort standard {!r}. Choose from: {}'.format(
                    standard, ', '.join(COMFORT_STANDARDS)
                )
            )
        self._standard = standard
        self._points = tuple(coerce_point3d(p, 'point') for p in points)
        self._categories = [str(c) for c in categories]
        self._exceedance_probabilities = {
            str(k): [float(v) for v in vals]
            for k, vals in exceedance_probabilities.items()
        }
        self._safety_exceeded = [bool(s) for s in safety_exceeded]
        if mesh is not None and not isinstance(mesh, Mesh3D):
            raise TypeError('mesh must be a Mesh3D or None. Got {}.'.format(type(mesh)))
        self._mesh = mesh

    @classmethod
    def _from_counts(cls, identifier, standard, points, rows, mesh):
        exceed = {str(th): [] for th in _WIND_LIMITS[standard]}
        categories, unsafe = [], []
        safety_limit = 0.00025 if standard == 'lawson_lddc' else 0.0005
        for total, counts in rows:
            probs = {th: n / float(total) if total else 0.0 for th, n in counts.items()}
            for th, prob in probs.items():
                exceed[str(th)].append(prob)
            categories.append(_comfort_grade(standard, probs) if total else 'Unknown')
            unsafe.append(probs[15.0] > safety_limit)
        return cls(identifier, standard, points, categories, exceed, unsafe, mesh)

    @staticmethod
    def wind_at_hour(sector_angles_deg, amplification_by_sector, speed, direction):
        """Reconstruct just one weather record, keeping missing probes in place."""
        sectors = [float(angle) % 360 for angle in sector_angles_deg]
        if not sectors or len(sectors) != len(amplification_by_sector):
            raise ValueError('Provide one amplification row per sector.')
        idx = _weather_sector(sectors, speed, direction)
        if idx is None:
            return [None] * len(amplification_by_sector[0])
        return [None if _is_missing_value(f) else float(f) * float(speed)
                for f in amplification_by_sector[idx]]

    @classmethod
    def classify_lawson_lddc(cls, identifier, points, hourly_wind_speeds, mesh=None):
        """Classify per-point hourly pedestrian wind speeds using Lawson LDDC (2001).

        Criteria (5% exceedance threshold for comfort, 0.025% for >15 m/s safety):
            - ``Sitting``: P(U > 4 m/s) < 5%
            - ``Standing``: P(U > 6 m/s) < 5%
            - ``Strolling``: P(U > 8 m/s) < 5%
            - ``BusinessWalking``: P(U > 10 m/s) < 5%
            - ``Uncomfortable``: P(U > 10 m/s) >= 5%
            - ``safety_exceeded``: P(U > 15 m/s) > 0.025% (0.00025)

        Args:
            identifier: Result identifier.
            points: Sequence of N Point3D coordinates.
            hourly_wind_speeds: Sequence of N lists/iterables of wind speeds [m/s].
            mesh: Optional linked Mesh3D.
        """
        pts = tuple(points)
        if len(hourly_wind_speeds) != len(pts):
            raise ValueError('hourly_wind_speeds length must match points length.')
        rows = _wind_counts('lawson_lddc', hourly_wind_speeds)
        return cls._from_counts(identifier, 'lawson_lddc', pts, rows, mesh)

    @classmethod
    def classify_nen8100(cls, identifier, points, hourly_wind_speeds, mesh=None):
        """Classify per-point hourly pedestrian wind speeds using Dutch NEN 8100.

        Criteria on P(U > 5 m/s):
            - Grade ``A``: < 2.5%
            - Grade ``B``: 2.5% .. < 5.0%
            - Grade ``C``: 5.0% .. < 10.0%
            - Grade ``D``: 10.0% .. < 20.0%
            - Grade ``E``: >= 20.0%
            - ``safety_exceeded``: P(U > 15 m/s) > 0.05% (0.0005)
        """
        pts = tuple(points)
        if len(hourly_wind_speeds) != len(pts):
            raise ValueError('hourly_wind_speeds length must match points length.')
        rows = _wind_counts('nen8100', hourly_wind_speeds)
        return cls._from_counts(identifier, 'nen8100', pts, rows, mesh)

    @classmethod
    def from_amplification_factors(
        cls,
        identifier,
        points,
        sector_angles_deg,
        amplification_by_sector,
        epw_speeds,
        epw_directions,
        standard='lawson_lddc',
        mesh=None,
    ):
        """Combine directional CFD wind amplification factors with hourly meteorological data.

        Args:
            identifier: Result identifier.
            points: Sequence of N Point3D coordinates.
            sector_angles_deg: Sequence of M simulated wind direction angles [deg].
            amplification_by_sector: List of M lists (each length N) of ``|U_i|/U_ref``.
            epw_speeds: Sequence of T hourly reference wind speeds [m/s].
            epw_directions: Sequence of T hourly wind directions [deg].
            standard: ``'lawson_lddc'`` or ``'nen8100'``.
            mesh: Optional Mesh3D.
        """
        n_pts = len(points)
        sectors = [float(a) % 360.0 for a in sector_angles_deg]
        if len(amplification_by_sector) != len(sectors):
            raise ValueError('amplification_by_sector must match sector_angles_deg length.')
        if len(epw_speeds) != len(epw_directions):
            raise ValueError('epw_speeds and epw_directions must have equal length.')

        if standard not in _WIND_LIMITS:
            raise ValueError('Unsupported comfort standard {!r}.'.format(standard))
        if not sectors or any(_is_missing_value(a) for a in sectors) or len(set(sectors)) != len(sectors):
            raise ValueError('Provide distinct, finite wind directions (0 and 360 coincide).')
        if any(len(row) != n_pts for row in amplification_by_sector):
            raise ValueError('Each sector must have one amplification factor per point.')

        # One sorted list per sector instead of N copies of a full weather year.
        grouped = [[] for _ in sectors]
        for speed, direction in zip(epw_speeds, epw_directions):
            idx = _weather_sector(sectors, speed, direction)
            if idx is not None:
                grouped[idx].append(float(speed))
        for speeds in grouped:
            speeds.sort()
        rows = _sector_counts(standard, grouped, amplification_by_sector, n_pts)
        return cls._from_counts(identifier, standard, points, rows, mesh)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'WindComfortResult':
            raise ValueError(
                'Expected WindComfortResult dict, got type={!r}.'.format(data.get('type'))
            )
        pts = [Point3D.from_dict(p) for p in data['points']]
        mesh = Mesh3D.from_dict(data['mesh']) if data.get('mesh') else None
        return cls(
            identifier=data['identifier'],
            standard=data['standard'],
            points=pts,
            categories=data['categories'],
            exceedance_probabilities=data['exceedance_probabilities'],
            safety_exceeded=data['safety_exceeded'],
            mesh=mesh,
        )

    @property
    def identifier(self):
        return self._identifier

    @property
    def standard(self):
        return self._standard

    @property
    def points(self):
        return self._points

    @property
    def categories(self):
        return list(self._categories)

    @property
    def exceedance_probabilities(self):
        return {k: list(v) for k, v in self._exceedance_probabilities.items()}

    @property
    def safety_exceeded(self):
        return list(self._safety_exceeded)

    @property
    def mesh(self):
        return self._mesh

    def to_dict(self):
        return {
            'type': 'WindComfortResult',
            'identifier': self._identifier,
            'standard': self._standard,
            'points': [p.to_dict() for p in self._points],
            'categories': list(self._categories),
            'exceedance_probabilities': {
                k: list(v) for k, v in self._exceedance_probabilities.items()
            },
            'safety_exceeded': list(self._safety_exceeded),
            'mesh': self._mesh.to_dict() if self._mesh is not None else None,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'WindComfortResult({}, standard={!r}, points={})'.format(
            self._identifier, self._standard, len(self._points)
        )


class SimulationResult(object):
    """Top-level structured CFD simulation result container."""
    __slots__ = (
        '_case_id', '_time_step', '_converged', '_mesh_quality',
        '_residuals', '_probe_results', '_mesh_results', '_wind_comfort',
    )

    def __init__(
        self,
        case_id,
        time_step=None,
        converged=False,
        mesh_quality=None,
        residuals=None,
        probe_results=None,
        mesh_results=None,
        wind_comfort=None,
    ):
        self._case_id = valid_identifier(case_id, 'case_id')
        self._time_step = None if time_step is None else float(time_step)
        self._converged = bool(converged)
        if mesh_quality is not None and not isinstance(mesh_quality, MeshQualityReport):
            raise TypeError('mesh_quality must be MeshQualityReport or None.')
        self._mesh_quality = mesh_quality
        self._residuals = (
            {str(k): [float(v) for v in vals] for k, vals in residuals.items()}
            if residuals is not None
            else {}
        )
        self._probe_results = dict(probe_results) if probe_results is not None else {}
        self._mesh_results = dict(mesh_results) if mesh_results is not None else {}
        if wind_comfort is not None and not isinstance(wind_comfort, WindComfortResult):
            raise TypeError('wind_comfort must be WindComfortResult or None.')
        self._wind_comfort = wind_comfort

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'SimulationResult':
            raise ValueError(
                'Expected SimulationResult dict, got type={!r}.'.format(data.get('type'))
            )
        mq = MeshQualityReport.from_dict(data['mesh_quality']) if data.get('mesh_quality') else None
        probes = {
            k: ProbeResult.from_dict(v)
            for k, v in (data.get('probe_results') or {}).items()
        }
        meshes = {
            k: MeshResult.from_dict(v)
            for k, v in (data.get('mesh_results') or {}).items()
        }
        wc = WindComfortResult.from_dict(data['wind_comfort']) if data.get('wind_comfort') else None
        return cls(
            case_id=data['case_id'],
            time_step=data.get('time_step'),
            converged=data.get('converged', False),
            mesh_quality=mq,
            residuals=data.get('residuals'),
            probe_results=probes,
            mesh_results=meshes,
            wind_comfort=wc,
        )

    @property
    def case_id(self):
        return self._case_id

    @property
    def time_step(self):
        return self._time_step

    @property
    def converged(self):
        return self._converged

    @property
    def mesh_quality(self):
        return self._mesh_quality

    @property
    def residuals(self):
        return {k: list(v) for k, v in self._residuals.items()}

    @property
    def probe_results(self):
        return dict(self._probe_results)

    @property
    def mesh_results(self):
        return dict(self._mesh_results)

    @property
    def wind_comfort(self):
        return self._wind_comfort

    def to_dict(self):
        return {
            'type': 'SimulationResult',
            'case_id': self._case_id,
            'time_step': self._time_step,
            'converged': self._converged,
            'mesh_quality': self._mesh_quality.to_dict() if self._mesh_quality is not None else None,
            'residuals': {k: list(v) for k, v in self._residuals.items()},
            'probe_results': {k: v.to_dict() for k, v in self._probe_results.items()},
            'mesh_results': {k: v.to_dict() for k, v in self._mesh_results.items()},
            'wind_comfort': self._wind_comfort.to_dict() if self._wind_comfort is not None else None,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'SimulationResult(case_id={!r}, converged={}, probes={})'.format(
            self._case_id, self._converged, len(self._probe_results)
        )
