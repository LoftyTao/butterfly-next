# coding: utf-8
"""Keyword search and nested attribute inspection utilities (LBT honeybee.search parity)."""


def any_keywords_in_string(name, keywords):
    """Return True if all uppercase keyword tokens exist within ``name``."""
    return all(kw in name for kw in keywords)


def filter_array_by_keywords(array, keywords, parse_phrases=True):
    """Filter an array of strings to entries matching all given keywords (case-insensitive)."""
    if parse_phrases:
        kw_list = [kw for words in keywords for kw in words.upper().split()]
    else:
        kw_list = [kw.upper() for kw in keywords]
    return [item for item in array if any_keywords_in_string(item.upper(), kw_list)]


def get_attr_nested(obj_instance, attr_name, decimal_count=None, cast_to_str=True):
    """Retrieve a possibly nested dot-separated attribute from a Butterfly object.

    Supports:
        - Nested attributes such as ``'boundary_condition.temperature_k'`` or
          ``'properties.umcf.land_cover'``.
        - Dictionary traversal into ``user_data`` or ``_raw_extensions`` (falling back
          to ``properties._raw_extensions`` when an extension is unloaded in IronPython).
        - Zero-arg or simple-arg callable methods such as ``'area'`` or ``'ToString()'``.

    Args:
        obj_instance: Target Butterfly object (``Model``, ``Room``, ``Face``, etc.).
        attr_name: Dot-separated attribute path string.
        decimal_count: Optional number of decimal places for rounding floats.
        cast_to_str: If True (default), cast non-float results to strings.

    Returns:
        Attribute value (or ``'None'`` / ``'N/A'`` when unset or missing).
    """
    attributes = attr_name.split('.')
    current_obj = obj_instance
    in_arg = None
    try:
        for attribute in attributes:
            if current_obj is None:
                return 'None' if cast_to_str else None
            if isinstance(current_obj, dict):
                if attribute not in current_obj:
                    return 'N/A' if cast_to_str else None
                current_obj = current_obj.get(attribute)
            elif '(' in attribute:
                attr_fn, raw_args = attribute.split('(', 1)
                current_obj = getattr(current_obj, attr_fn)
                arg_text = raw_args.replace(')', '').strip()
                in_arg = [a.strip() for a in arg_text.split(',')] if arg_text else []
            else:
                if hasattr(current_obj, attribute):
                    current_obj = getattr(current_obj, attribute)
                elif hasattr(current_obj, '_raw_extensions') and attribute in current_obj._raw_extensions:
                    current_obj = current_obj._raw_extensions[attribute]
                else:
                    raise AttributeError(
                        '{!r} object has no attribute {!r}'.format(
                            type(current_obj).__name__, attribute
                        )
                    )

        if callable(current_obj):
            if in_arg:
                clean_in = []
                for arg in in_arg:
                    try:
                        clean_in.append(float(arg))
                    except ValueError:
                        clean_in.append(arg)
                current_obj = current_obj(*clean_in)
            else:
                current_obj = current_obj()

        if isinstance(current_obj, float):
            if decimal_count is not None:
                if decimal_count == 0:
                    return int(round(current_obj))
                return round(current_obj, decimal_count)
            return current_obj
        if current_obj is None:
            return 'None' if cast_to_str else None
        return str(current_obj) if cast_to_str else current_obj
    except AttributeError:
        return 'N/A' if cast_to_str else None


__all__ = [
    'any_keywords_in_string',
    'filter_array_by_keywords',
    'get_attr_nested',
]
