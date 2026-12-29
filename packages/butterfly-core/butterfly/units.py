# coding: utf-8
"""Utility functions for length unit conversions."""

UNITS = ('Meters', 'Millimeters', 'Feet', 'Inches', 'Centimeters')
UNITS_ABBREVIATIONS = ('m', 'mm', 'ft', 'in', 'cm')
UNITS_TOLERANCES = {
    'Meters': 0.01,
    'Millimeters': 1.0,
    'Feet': 0.01,
    'Inches': 0.1,
    'Centimeters': 1.0,
}

_TO_METERS = {
    'Meters': 1.0,
    'Millimeters': 0.001,
    'Feet': 0.3048,
    'Inches': 0.0254,
    'Centimeters': 0.01,
}


def conversion_factor_to_meters(units):
    """Get multiplicative conversion factor from ``units`` to SI meters."""
    if units in _TO_METERS:
        return _TO_METERS[units]
    raise ValueError(
        'Unsupported units "{}". Choose from: {}'.format(units, ', '.join(UNITS))
    )
