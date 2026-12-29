# coding: utf-8
"""Read and compare CFD results without a CAD host or a running solver."""
from __future__ import absolute_import

import hashlib
import io
import json
import math
import os

from .result import MeshResult, ProbeResult
from .typing import is_text
from ladybug_geometry.geometry3d.pointvector import Vector3D


def _read_json(path, checksum=None):
    with io.open(path, 'rb') as fp:
        content = fp.read()
    if checksum and hashlib.sha256(content).hexdigest() != checksum:
        raise ValueError('Sample changed on disk. Re-run post-processing before preview.')
    return json.loads(content.decode('utf-8-sig'))


def read_result_source(source):
    """Read a file, an unambiguous folder, or a sample internalized in a GH definition."""
    if isinstance(source, dict) and source.get('type') == 'ButterflyWindResults':
        return WindResults(source)
    if not is_text(source):
        return source
    if source.lstrip().startswith('{'):
        raw = json.loads(source)
        folder = None
    else:
        source = os.path.abspath(os.path.expandvars(source.strip()))
        if os.path.isdir(source):
            wind = os.path.join(source, 'wind_results.json')
            if os.path.isfile(wind) or os.path.isfile(os.path.join(source, 'wind_study.json')):
                source = wind
            else:
                matches = sorted(
                    name for name in os.listdir(source)
                    if name.startswith('bf_postprocess_') and name.endswith('.json')
                    and os.path.isfile(os.path.join(source, name)))
                if not matches:
                    raise ValueError('No bf_postprocess_*.json in {}.'.format(source))
                if len(matches) != 1:
                    raise ValueError('Select a region file explicitly: {}.'.format(', '.join(matches)))
                source = os.path.join(source, matches[0])
        if not os.path.isfile(source):
            raise ValueError('Result file not found: {}'.format(source))
        raw = _read_json(source)
        folder = os.path.dirname(source)
        if os.path.basename(source) in ('wind_results.json', 'wind_study.json'):
            study_file = os.path.join(folder, 'wind_study.json')
            if os.path.isfile(study_file):
                study = raw if source == study_file else _read_json(study_file)
                if source == study_file:
                    raw = _read_json(os.path.join(folder, 'wind_results.json'))
                if study.get('status') != 'complete' or study.get('study_id') != raw.get('study_id'):
                    raise ValueError('No complete samples for this study. Run BF Run PostProcess.')
    if not isinstance(raw, dict):
        raise ValueError('Expected a Butterfly result JSON object.')
    if raw.get('type') == 'ButterflyWindResults':
        return WindResults(raw, folder)
    if raw.get('type') == 'ButterflyWindSample':
        return raw['data']
    return raw


class WindResults(object):
    """Lazy wind result index. One direction is decoded for a normal field preview."""
    __slots__ = ('settings', 'directions', 'entries', 'folder', 'weather', '_index')

    def __init__(self, index, folder=None):
        if index.get('status') != 'complete' or index.get('version') != 1:
            raise ValueError('Incomplete or unsupported wind results. Finish sampling before preview.')
        self._index = index
        self.settings = index['settings']
        self.weather = index.get('wind_statistics')
        self.directions = [float(a) for a in self.settings['directions_deg']]
        self.entries = index['cases']
        self.folder = folder
        if (not self.directions or len(set(self.directions)) != len(self.directions)
                or any(not 0 <= d < 360 for d in self.directions)
                or [e['direction'] for e in self.entries] != self.directions):
            raise ValueError('Wind index contains missing, duplicate or misordered directions.')

    def select(self, selector=None):
        """Return one exact simulated azimuth or the requested summary name."""
        if selector is None or selector == '':
            return self.directions[0]
        mode = str(selector).strip().lower()
        if mode in ('mean', 'min', 'max', 'max_direction'):
            return mode
        if not _finite(selector):
            raise ValueError('Select a wind azimuth, mean, min, max or max_direction.')
        angle = float(selector) % 360
        if angle in self.directions:
            return angle
        raise ValueError('Unsolved direction. Choose one of: {}.'.format(
            ', '.join('{:g}'.format(a) for a in self.directions)))

    def data(self, direction):
        """Load and return the parsed post-processing JSON dictionary for direction."""
        entry = self.entries[self.directions.index(direction)]
        if 'data' in entry:
            return entry['data']
        if self.folder is None:
            raise ValueError('A portable wind index needs its result files or embedded samples.')
        name = entry['file']
        folder = os.path.normcase(os.path.realpath(self.folder))
        path = os.path.normcase(os.path.realpath(os.path.join(folder, name)))
        if os.path.isabs(name) or not path.startswith(folder.rstrip(os.sep) + os.sep):
            raise ValueError('Wind result file must be inside the study folder.')
        sample = _read_json(path, entry.get('file_sha256'))
        if (sample.get('type') != 'ButterflyWindSample' or sample.get('direction') != direction
                or sample.get('sample_key') != entry['sample_key'] or sample.get('time') != entry['time']):
            raise ValueError('Result metadata does not match the selected wind direction.')
        return sample['data']

    @property
    def context(self):
        """Outdoor geometry captured when this study was sampled."""
        return self._index.get('context', [])

    def field_range(self, name, field, ref_speed=None):
        """Return the shared scalar range without decoding the other directions."""
        ranges = self._index.get('ranges', {}).get(name, {})
        if field == 'VAF' and field not in ranges and 'U' in ranges:
            ref = float(ref_speed if ref_speed is not None else self.settings['reference_velocity'])
            if not _finite(ref) or ref <= 0:
                raise ValueError('VAF requires a positive reference speed.')
            return tuple(v / ref for v in ranges['U'])
        return tuple(ranges.get(field, ()))

    def probes(self, name=None):
        """Read a single grid across all angles. Never mix grids or reordered points."""
        ref = None
        for angle in self.directions:
            catalog = self.data(angle).get('probe_results') or {}
            result = select_result(catalog, name)
            if ref is None:
                ref = result
            elif ref.identifier != result.identifier or ref.points != result.points:
                raise ValueError('Wind directions must use identical probe coordinates in the same order.')
            yield result

    def statistic(self, name, field, mode, ref_speed):
        """Reduce equally weighted directions. Do not count a missing sector as calm."""
        if mode not in ('mean', 'min', 'max', 'max_direction'):
            raise ValueError('Choose mean, min, max or max_direction for a directional summary.')
        ref, reduced, governing = None, [], []
        common_time = None
        for angle, grid in zip(self.directions, self.probes(name)):
            values = field_data(grid, field, ref_speed)[1]
            if ref is None:
                ref = grid
                common_time = grid.time_step
                reduced = list(values)
                governing = [angle if v is not None else None for v in values]
                continue
            if grid.time_step != common_time:
                common_time = None
            for i, value in enumerate(values):
                if value is None or reduced[i] is None:
                    reduced[i] = governing[i] = None
                elif mode == 'mean':
                    reduced[i] += value
                elif ((mode in ('max', 'max_direction') and value > reduced[i])
                      or (mode == 'min' and value < reduced[i])):
                    reduced[i] = value
                    governing[i] = angle
        if mode == 'mean':
            reduced = [v / len(self.directions) if v is not None else None for v in reduced]
            governing = []
        elif mode == 'max_direction':
            reduced = list(governing)
        result = ProbeResult(ref.identifier, ref.points, {mode + '_' + field: reduced},
                             mesh=ref.mesh, time_step=common_time)
        return result, reduced, governing

    def to_dict(self, embedded=False):
        """Optionally bundle the full data for transport without the solver folders."""
        if not embedded:
            return dict(self._index)
        data = dict(self._index)
        data['settings'] = dict(self.settings)
        data['settings']['epw_file'] = None
        data['cases'] = []
        for entry in self.entries:
            item = dict(entry)
            for key in ('file', 'file_sha256', 'reused'):
                item.pop(key, None)
            item['data'] = self.data(entry['direction'])
            data['cases'].append(item)
        return data

    def ToString(self):
        return 'WindResults({} directions)'.format(len(self.directions))


def result_catalog(source):
    """Keep serialized entries lazy so selecting one grid builds only that geometry."""
    source = read_result_source(source)
    if isinstance(source, WindResults):
        source = source.data(source.directions[0])
    if hasattr(source, 'fields') and hasattr(source, 'identifier'):
        return {source.identifier: source}
    if not isinstance(source, dict):
        raise ValueError('Connect a ProbeResult, MeshResult, saved JSON or case directory.')
    if source.get('type') in ('ProbeResult', 'MeshResult'):
        return {source['identifier']: source}
    catalog = {}
    for key in ('probe_results', 'mesh_results', 'streamline_results'):
        records = source.get(key) or {}
        for name, record in records.items():
            if name in catalog:
                raise ValueError('Duplicate result identifier: {}.'.format(name))
            catalog[name] = record
    if not catalog:
        raise ValueError('No probes, mesh fields or streamlines in this file. Re-sample legacy name-only results.')
    return catalog


def select_result(catalog, name=None):
    """Never pick an arbitrary grid when a file contains several results."""
    if not name and len(catalog) == 1:
        name = next(iter(catalog))
    if name not in catalog:
        raise ValueError('Set result_name_ to one of: {}.'.format(', '.join(sorted(catalog))))
    record = catalog[name]
    if not isinstance(record, dict):
        return record
    if record.get('type') == 'MeshResult':
        return MeshResult.from_dict(record)
    if record.get('type') == 'StreamlineResult':
        if not record.get('lines') or not record.get('points'):
            raise ValueError('No streamline tracks. Check that the seeds are inside the fluid.')
        return ProbeResult(name, record['points'], record.get('point_data', {}),
                           time_step=record.get('time_step'))
    return ProbeResult.from_dict(record)


def result_points(result, length):
    """Prefer original probes, otherwise use the surface field association."""
    if hasattr(result, 'points'):
        return result.points
    if length == len(result.mesh.faces):
        return result.mesh.face_centroids
    if length == len(result.mesh.vertices):
        return result.mesh.vertices
    raise ValueError('Field length {} matches neither surface faces nor vertices.'.format(length))


def _finite(value):
    try:
        return value is not None and not math.isnan(float(value)) and not math.isinf(float(value))
    except (TypeError, ValueError):
        return False


def field_data(result, field, ref_speed=None):
    """Return native coordinates, scalar values and vectors. Missing entries stay None.

    Ux, Uy and Uz retain the sign of one velocity component, for example to
    identify reverse flow. Uxy, Uyz and Uxz project U into a plane. VAF divides
    the full speed by the reference speed. Native fields take precedence.
    """
    derived = field not in result.fields
    planes = ('Uxy', 'Uyz', 'Uxz')
    component = {'Ux': 0, 'Uy': 1, 'Uz': 2}.get(field) if derived else None
    key = field
    if derived:
        if component is not None or field in planes or field == 'VAF':
            key = 'U'
        elif field == 'T_C':
            key = 'T'
    if key not in result.fields:
        raise ValueError('Field "{}" unavailable. Sampled fields: {}.'.format(
            field, ', '.join(sorted(result.fields))))
    if derived and field == 'VAF' and (not _finite(ref_speed) or float(ref_speed) <= 0):
        raise ValueError('VAF requires a positive ref_speed_ in m/s for this wind direction.')
    raw = result.fields[key]
    points = result_points(result, len(raw))
    is_vector = any(isinstance(v, (list, tuple)) for v in raw)
    if key == 'U' and not is_vector:
        is_vector = not any(_finite(v) for v in raw)
    if derived and (component is not None or field in planes) and not is_vector:
        raise ValueError('{} needs a three-component U field.'.format(field))
    values, vectors = [], []
    for v in raw:
        if is_vector:
            if v is None or (not isinstance(v, (list, tuple)) and not _finite(v)):
                vector = None
            elif not isinstance(v, (list, tuple)) or len(v) != 3:
                raise ValueError('Expected three components for field "{}".'.format(key))
            elif not all(_finite(c) for c in v):
                vector = None
            else:
                x = 0.0 if derived and field == 'Uyz' else float(v[0])
                y = 0.0 if derived and field == 'Uxz' else float(v[1])
                z = 0.0 if derived and field == 'Uxy' else float(v[2])
                vector = Vector3D(x, y, z)
            if component is None:
                vectors.append(vector)
                val = vector.magnitude if vector is not None else None
            else:
                val = float(v[component]) if vector is not None else None
        else:
            val = float(v) if _finite(v) else None
        if derived and val is not None:
            if field == 'T_C':
                val -= 273.15
            elif field == 'VAF':
                val /= float(ref_speed)
        values.append(val)
    return points, values, vectors
