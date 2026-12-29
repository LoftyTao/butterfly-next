# coding: utf-8
"""EN 16798-1:2019 Indoor Air Quality (IAQ) CO2 classification utilities (Carbonfly design).

Pure-Python IronPython 2.7 + CPython 3.12 dual-compatible module.
"""
import math

from .typing import float_positive, valid_identifier

EN16798_CATEGORIES = ('Category_I', 'Category_II', 'Category_III', 'Category_IV')
# EN 16798-1:2019 Table B.12 CO2 thresholds above outdoor baseline [ppm]
EN16798_DELTA_THRESHOLDS_PPM = (550.0, 800.0, 1350.0)


def _is_missing_scalar(val):
    if val is None:
        return True
    if isinstance(val, bool):
        return True
    try:
        num = float(val)
    except (TypeError, ValueError):
        return True
    return math.isnan(num) or math.isinf(num)


def _percentile(sorted_vals, pct):
    """Compute linear-interpolated percentile in [0, 100] from sorted numeric values."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    pos = (float(pct) / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo]) + frac * (float(sorted_vals[hi]) - float(sorted_vals[lo]))


class IAQResult(object):
    """EN 16798-1:2019 spatial indoor CO2 air quality classification result.

    Preserves ``None`` at missing / out-of-domain indices in both ``co2_ppm_values``
    and ``categories`` so 1:1 probe/mesh index alignment is never broken.
    """
    __slots__ = (
        '_identifier', '_outdoor_co2_ppm', '_co2_ppm_values', '_categories',
        '_category_fractions', '_mean_ppm', '_p95_ppm', '_max_ppm',
    )

    def __init__(
        self,
        identifier,
        outdoor_co2_ppm,
        co2_ppm_values,
        categories,
        category_fractions,
        mean_ppm=None,
        p95_ppm=None,
        max_ppm=None,
    ):
        self._identifier = valid_identifier(identifier, 'IAQResult identifier')
        self._outdoor_co2_ppm = float_positive(outdoor_co2_ppm, 'outdoor_co2_ppm')
        cleaned_vals = []
        for v in co2_ppm_values:
            cleaned_vals.append(None if _is_missing_scalar(v) else float(v))
        cleaned_cats = []
        for c in categories:
            if c is None:
                cleaned_cats.append(None)
            else:
                c_str = str(c)
                if c_str not in EN16798_CATEGORIES:
                    raise ValueError(
                        'Invalid EN 16798 category {!r}. Choose from: {}'.format(
                            c_str, ', '.join(EN16798_CATEGORIES)
                        )
                    )
                cleaned_cats.append(c_str)
        if len(cleaned_vals) != len(cleaned_cats):
            raise ValueError(
                'co2_ppm_values length ({}) must match categories length ({}).'.format(
                    len(cleaned_vals), len(cleaned_cats)
                )
            )
        self._co2_ppm_values = cleaned_vals
        self._categories = cleaned_cats
        self._category_fractions = {
            cat: float(category_fractions.get(cat, 0.0)) for cat in EN16798_CATEGORIES
        }
        self._mean_ppm = None if _is_missing_scalar(mean_ppm) else float(mean_ppm)
        self._p95_ppm = None if _is_missing_scalar(p95_ppm) else float(p95_ppm)
        self._max_ppm = None if _is_missing_scalar(max_ppm) else float(max_ppm)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'IAQResult':
            raise ValueError(
                'Expected IAQResult dict, got type={!r}.'.format(data.get('type'))
            )
        return cls(
            identifier=data['identifier'],
            outdoor_co2_ppm=data.get('outdoor_co2_ppm', 420.0),
            co2_ppm_values=data.get('co2_ppm_values', []),
            categories=data.get('categories', []),
            category_fractions=data.get('category_fractions', {}),
            mean_ppm=data.get('mean_ppm'),
            p95_ppm=data.get('p95_ppm'),
            max_ppm=data.get('max_ppm'),
        )

    @property
    def identifier(self):
        return self._identifier

    @property
    def outdoor_co2_ppm(self):
        return self._outdoor_co2_ppm

    @property
    def co2_ppm_values(self):
        return list(self._co2_ppm_values)

    @property
    def categories(self):
        return list(self._categories)

    @property
    def category_fractions(self):
        return dict(self._category_fractions)

    @property
    def mean_ppm(self):
        return self._mean_ppm

    @property
    def p95_ppm(self):
        return self._p95_ppm

    @property
    def max_ppm(self):
        return self._max_ppm

    @property
    def n_valid(self):
        return sum(1 for v in self._co2_ppm_values if v is not None)

    @property
    def n_missing(self):
        return sum(1 for v in self._co2_ppm_values if v is None)

    def to_dict(self):
        return {
            'type': 'IAQResult',
            'identifier': self._identifier,
            'outdoor_co2_ppm': self._outdoor_co2_ppm,
            'co2_ppm_values': list(self._co2_ppm_values),
            'categories': list(self._categories),
            'category_fractions': dict(self._category_fractions),
            'mean_ppm': self._mean_ppm,
            'p95_ppm': self._p95_ppm,
            'max_ppm': self._max_ppm,
        }

    def __eq__(self, other):
        return isinstance(other, IAQResult) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'IAQResult({}, valid={}/{}, mean={}ppm, p95={}ppm, max={}ppm)'.format(
            self._identifier,
            self.n_valid,
            len(self._co2_ppm_values),
            round(self._mean_ppm, 1) if self._mean_ppm is not None else None,
            round(self._p95_ppm, 1) if self._p95_ppm is not None else None,
            round(self._max_ppm, 1) if self._max_ppm is not None else None,
        )


def classify_en16798_co2(co2_ppm_values, outdoor_co2_ppm=420.0, identifier='en16798_iaq'):
    """Classify spatial CO2 concentrations per EN 16798-1:2019 above outdoor baseline.

    Delta CO2 = C_indoor - C_outdoor:
        - ``Category_I``:   delta <= 550 ppm
        - ``Category_II``:  550 < delta <= 800 ppm
        - ``Category_III``: 800 < delta <= 1350 ppm
        - ``Category_IV``:  delta > 1350 ppm

    Missing / NaN / None entries are preserved as ``None`` at their exact indices.

    Args:
        co2_ppm_values: Sequence of CO2 concentrations in ppm (may contain None / NaN).
        outdoor_co2_ppm: Outdoor baseline CO2 concentration in ppm. (Default: 420.0).
        identifier: OpenFOAM-safe identifier for the returned IAQResult.

    Returns:
        IAQResult instance with per-point categories, category percentage fractions,
        and summary statistics (mean_ppm, p95_ppm, max_ppm).
    """
    out_ppm = float_positive(outdoor_co2_ppm, 'outdoor_co2_ppm')
    ident = valid_identifier(identifier, 'identifier')
    t1, t2, t3 = EN16798_DELTA_THRESHOLDS_PPM

    cleaned_vals = []
    categories = []
    counts = {cat: 0 for cat in EN16798_CATEGORIES}
    valid_vals = []

    for raw in co2_ppm_values:
        if _is_missing_scalar(raw):
            cleaned_vals.append(None)
            categories.append(None)
            continue
        val = float(raw)
        cleaned_vals.append(val)
        valid_vals.append(val)
        delta = val - out_ppm
        if delta <= t1:
            cat = 'Category_I'
        elif delta <= t2:
            cat = 'Category_II'
        elif delta <= t3:
            cat = 'Category_III'
        else:
            cat = 'Category_IV'
        categories.append(cat)
        counts[cat] += 1

    n_valid = len(valid_vals)
    if n_valid > 0:
        fractions = {
            cat: round(100.0 * counts[cat] / float(n_valid), 4)
            for cat in EN16798_CATEGORIES
        }
        sorted_vals = sorted(valid_vals)
        mean_ppm = sum(sorted_vals) / float(n_valid)
        p95_ppm = _percentile(sorted_vals, 95.0)
        max_ppm = sorted_vals[-1]
    else:
        fractions = {cat: 0.0 for cat in EN16798_CATEGORIES}
        mean_ppm = None
        p95_ppm = None
        max_ppm = None

    return IAQResult(
        identifier=ident,
        outdoor_co2_ppm=out_ppm,
        co2_ppm_values=cleaned_vals,
        categories=categories,
        category_fractions=fractions,
        mean_ppm=mean_ppm,
        p95_ppm=p95_ppm,
        max_ppm=max_ppm,
    )


__all__ = [
    'EN16798_CATEGORIES',
    'EN16798_DELTA_THRESHOLDS_PPM',
    'IAQResult',
    'classify_en16798_co2',
]
