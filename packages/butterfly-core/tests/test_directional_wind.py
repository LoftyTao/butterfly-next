"""Annual statistics must match direct per-hour sampling at every probe."""
import random
import math

import pytest
from ladybug_geometry.geometry3d.pointvector import Point3D
from butterfly.result import WindComfortResult, ProbeResult


@pytest.mark.parametrize('standard', ['lawson_lddc', 'nen8100'])
def test_sector_counts_match_brute_force(standard):
    rng = random.Random(2026)
    sectors = [0, 90, 180, 270]
    points = [Point3D(i, 0, 1.5) for i in range(28)]
    factors = [[None, 0, 1.0, None if j == 0 else 1.5] + [
        rng.choice([0.2, 0.7, 1.1, None, 4 / 3]) for _ in range(24)
    ] for j in range(4)]
    speeds = [rng.choice([0, 3, 4, 5, 6, 8, 10, 15, 17, 999]) for _ in range(8760)]
    directions = [rng.choice([0, 45, 90, 175, 270, 333, 360, 999]) for _ in speeds]
    ref = [[] for _ in points]
    for speed, direction in zip(speeds, directions):
        if speed == 999 or direction == 999:
            continue
        sector = min(range(len(sectors)), key=lambda i: min(
            abs(direction - sectors[i]), 360 - abs(direction - sectors[i])))
        for values, gamma in zip(ref, factors[sector]):
            if gamma is not None:
                values.append(speed * gamma)
    expected = getattr(WindComfortResult, 'classify_' + standard)('site', points, ref)
    result = WindComfortResult.from_amplification_factors(
        'site', points, sectors, factors, speeds, directions, standard)
    assert result.to_dict() == expected.to_dict()
    assert result.categories[0] == 'Unknown'
    assert result.categories[1] in ('Sitting', 'A')


def test_only_requested_hour_and_missing_values():
    snapshot = WindComfortResult.wind_at_hour
    assert snapshot([0, 180], [[1, None], [2, 1]], 4, 359) == [4.0, None]
    assert snapshot([0, 180], [[1, None], [2, 1]], 0, 190) == [0, 0]
    assert snapshot([0, 180], [[1, None], [2, 1]], 999, 0) == [None, None]
    assert snapshot([0, 180], [[1, None], [2, 1]], 2, 999) == [None, None]
    probe = ProbeResult('grid', [Point3D(0, 0, 0)], {'U': [(1, 2, math.inf)]})
    assert probe.valid_mask('U') == [False]
    assert probe.to_dict()['fields']['U'] == [None]


@pytest.mark.parametrize('directions,rows', [([], []), ([0, 360], [[1], [1]]),
                                             ([0], [[1, 2]]), ([30], [[-1]])])
def test_reject_ambiguous_sectors_and_misaligned_rows(directions, rows):
    with pytest.raises(ValueError):
        WindComfortResult.from_amplification_factors(
            'site', [Point3D(0, 0, 0)], directions, rows, [2], [0])


@pytest.mark.parametrize('steps', [17, 90, 100, 240, 301, 500, 1000, 1250])
def test_default_write_interval_includes_last_step(steps):
    from butterfly.solver import OutdoorWindRecipe, IndoorAirflowRecipe, IndoorBuoyancyRecipe
    for cls in (OutdoorWindRecipe, IndoorAirflowRecipe, IndoorBuoyancyRecipe):
        ss = cls(end_time=steps).to_solver_settings()
        assert ss.write_interval >= 1
        assert steps % ss.write_interval == 0
        assert steps / ss.write_interval <= 5
