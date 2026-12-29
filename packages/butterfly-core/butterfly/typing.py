# coding: utf-8
"""Type and OpenFOAM-safe identifier validation helpers."""
import hashlib
import math
import re
import uuid

INFPOS = float('inf')
INFNEG = float('-inf')

try:
    _TEXT_TYPES = (basestring,)  # Python 2 / IronPython 2.7 (str and unicode)
except NameError:
    _TEXT_TYPES = (str,)  # Python 3

IDENTIFIER_PATTERN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')


def is_text(value):
    """Return True if value is a text string in both Python 2.7 (str/unicode) and 3.x."""
    return isinstance(value, _TEXT_TYPES)


def valid_identifier(value, input_name='identifier'):
    """Validate that a string is a safe OpenFOAM patch/zone/model identifier.

    Rules:
        - Must be a non-empty string, 1..64 characters.
        - Must start with ASCII letter or underscore ``[A-Za-z_]``.
        - May contain only ASCII letters, digits, and underscores ``[A-Za-z0-9_]``.
    """
    if not is_text(value):
        raise TypeError(
            'Input {} must be a text string. Got {}: {!r}.'.format(
                input_name, type(value), value
            )
        )
    if len(value) == 0:
        raise ValueError('Input {} cannot be empty.'.format(input_name))
    if len(value) > 64:
        raise ValueError(
            'Input {} "{}" must be at most 64 characters (got {}).'.format(
                input_name, value, len(value)
            )
        )
    if IDENTIFIER_PATTERN.match(value) is None:
        raise ValueError(
            'Input {} "{}" is not a valid OpenFOAM-safe identifier '
            '(must match ^[A-Za-z_][A-Za-z0-9_]{{0,63}}$).'.format(
                input_name, value
            )
        )
    return value


valid_string = valid_identifier


def clean_identifier(value, max_length=64, input_name='identifier'):
    """Convert an arbitrary string into a valid OpenFOAM-safe identifier."""
    if not is_text(value):
        raise TypeError(
            'Input {} must be a text string. Got {}: {!r}.'.format(
                input_name, type(value), value
            )
        )
    stripped = value.strip()
    cleaned = re.sub(r'[^A-Za-z0-9_]', '_', stripped)
    cleaned = re.sub(r'_+', '_', cleaned)
    if not cleaned or (cleaned.strip('_') == '' and stripped != '_'):
        raw_bytes = value.encode('utf-8') if (hasattr(value, 'encode') and not isinstance(value, bytes)) else value
        digest = hashlib.sha256(raw_bytes).hexdigest()[:8]
        cleaned = 'bf_' + digest
    elif cleaned[0].isdigit():
        cleaned = 'bf_' + cleaned
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned


clean_string = clean_identifier


def clean_and_id_identifier(value, input_name='identifier'):
    """Clean a string and append an 8-character unique hex suffix."""
    base = clean_identifier(value, max_length=55, input_name=input_name)
    return '{}_{}'.format(base, uuid.uuid4().hex[:8])


clean_and_id_string = clean_and_id_identifier


def _number_check(value, input_name=''):
    if isinstance(value, bool):
        raise TypeError(
            'Input {} must be a number, not bool: {!r}.'.format(input_name, value)
        )
    try:
        number = float(value)
    except (ValueError, TypeError):
        raise TypeError(
            'Input {} must be a number. Got {}: {!r}.'.format(
                input_name, type(value), value
            )
        )
    if math.isnan(number) or math.isinf(number):
        raise ValueError('Input {} must be a finite number (got {}).'.format(input_name, value))
    return number


def float_in_range(value, mi=INFNEG, ma=INFPOS, input_name=''):
    """Validate a float in inclusive range [mi, ma]."""
    number = _number_check(value, input_name)
    if not (mi <= number <= ma):
        raise ValueError(
            'Input {} must be between {} and {}. Got {}.'.format(
                input_name, mi, ma, value
            )
        )
    return number


def float_in_range_excl(value, mi=INFNEG, ma=INFPOS, input_name=''):
    """Validate a float in exclusive range (mi, ma)."""
    number = _number_check(value, input_name)
    if not (mi < number < ma):
        raise ValueError(
            'Input {} must be strictly between {} and {}. Got {}.'.format(
                input_name, mi, ma, value
            )
        )
    return number


def float_positive(value, input_name=''):
    """Validate a float >= 0."""
    return float_in_range(value, 0.0, INFPOS, input_name)


def float_strictly_positive(value, input_name=''):
    """Validate a float > 0."""
    return float_in_range_excl(value, 0.0, INFPOS, input_name)


def int_in_range(value, mi=INFNEG, ma=INFPOS, input_name=''):
    """Validate an integer in inclusive range [mi, ma]."""
    if isinstance(value, bool):
        raise TypeError(
            'Input {} must be an integer, not bool: {!r}.'.format(input_name, value)
        )
    try:
        number = int(value)
    except (ValueError, TypeError):
        raise TypeError(
            'Input {} must be an integer. Got {}: {!r}.'.format(
                input_name, type(value), value
            )
        )
    if not (mi <= number <= ma):
        raise ValueError(
            'Input integer {} must be between {} and {}. Got {}.'.format(
                input_name, mi, ma, value
            )
        )
    return number


def int_positive(value, input_name=''):
    """Validate an integer >= 0."""
    return int_in_range(value, 0, INFPOS, input_name)


def tuple_with_length(value, length=3, item_type=float, input_name=''):
    """Validate a sequence of exact length, casting items to item_type."""
    try:
        result = tuple(item_type(v) for v in value)
    except (ValueError, TypeError):
        raise TypeError(
            'Input {} must be a sequence of {}. Got {}: {!r}.'.format(
                input_name, item_type.__name__, type(value), value
            )
        )
    if len(result) != length:
        raise ValueError(
            'Input {} length must be {}, got {}.'.format(
                input_name, length, len(result)
            )
        )
    return result
