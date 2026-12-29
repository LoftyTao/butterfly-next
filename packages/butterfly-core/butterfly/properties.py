# coding: utf-8
"""Dynamic extension property containers for Butterfly Model, BoundarySurface, and Zone.

Follows the exact ``honeybee.properties`` pattern so ``butterfly_<ext>`` packages
can attach lazy properties (e.g. ``model.properties.openfoam``, ``model.properties.umcf``)
either via classic attribute assignment in ``_extend_butterfly.py`` or via
``add_extension_property()``.
"""
import copy


class _Properties(object):
    """Base container for extension properties attached to a host Butterfly object."""

    _exclude = frozenset((
        'host', 'move', 'rotate', 'rotate_xy', 'reflect', 'scale',
        'is_equivalent', 'add_prefix', 'reset_to_default', 'to_dict',
        'apply_properties_from_dict', 'add_extension_property', 'ToString',
    ))

    def __init__(self, host):
        self._host = host
        self._raw_extensions = {}

    @property
    def host(self):
        """Get the Butterfly object hosting these properties."""
        return self._host

    @property
    def _extension_attributes(self):
        return tuple(
            atr for atr in dir(self)
            if not atr.startswith('_') and atr not in self._exclude
        )

    @classmethod
    def add_extension_property(cls, name, prop_class):
        """Dynamically register a lazy extension property on this Properties class.

        Args:
            name: Extension attribute name (e.g. ``'openfoam'``, ``'umcf'``).
            prop_class: Extension property class initialized with ``prop_class(host)``.
        """
        private_attr = '_' + name
        setattr(cls, private_attr, None)

        def _getter(self):
            val = getattr(self, private_attr)
            if val is None:
                val = prop_class(self.host)
                setattr(self, private_attr, val)
            return val

        def _setter(self, value):
            setattr(self, private_attr, value)

        setattr(cls, name, property(_getter, _setter))

    def move(self, moving_vec):
        """Move any attached extension properties along a 3D vector."""
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'move'):
                var.move(moving_vec)

    def rotate(self, axis, angle, origin):
        """Rotate any attached extension properties around an axis (angle in degrees)."""
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'rotate'):
                var.rotate(axis, angle, origin)

    def rotate_xy(self, angle, origin):
        """Rotate any attached extension properties in the XY plane (angle in degrees)."""
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'rotate_xy'):
                var.rotate_xy(angle, origin)

    def reflect(self, plane):
        """Reflect any attached extension properties across a plane."""
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'reflect'):
                var.reflect(plane)

    def scale(self, factor, origin=None):
        """Scale any attached extension properties by a factor from an origin."""
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'scale'):
                var.scale(factor, origin)

    def is_equivalent(self, other_properties):
        """Return a dict mapping each extension key to its equivalence boolean."""
        eq_dict = {}
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if not hasattr(var, 'is_equivalent'):
                continue
            other_var = getattr(other_properties, atr)
            eq_dict[atr] = var.is_equivalent(other_var)
        return eq_dict

    def _duplicate_extension_attr(self, original_properties):
        self._raw_extensions = copy.deepcopy(original_properties._raw_extensions)
        for atr in self._extension_attributes:
            # Only duplicate if already instantiated or always if accessible
            priv = '_' + atr
            if getattr(original_properties, priv, None) is None and not hasattr(original_properties, atr):
                continue
            var = getattr(original_properties, atr)
            if hasattr(var, 'duplicate'):
                setattr(self, priv, var.duplicate(self.host))

    def _add_prefix_extension_attr(self, prefix):
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'add_prefix'):
                var.add_prefix(prefix)

    def _reset_extension_attr_to_default(self):
        self._raw_extensions = {}
        for atr in self._extension_attributes:
            var = getattr(self, atr)
            if hasattr(var, 'reset_to_default'):
                var.reset_to_default()

    def _add_extension_attr_to_dict(self, base, abridged, include):
        # First include any preserved raw extension dicts not handled by loaded extensions
        loaded_attrs = set(self._extension_attributes)
        for raw_key, raw_val in self._raw_extensions.items():
            if raw_key in loaded_attrs:
                continue
            if include is None or raw_key in include:
                base[raw_key] = copy.deepcopy(raw_val)

        attrs = include if include is not None else self._extension_attributes
        for atr in attrs:
            if not hasattr(self, atr):
                continue
            var = getattr(self, atr)
            if not hasattr(var, 'to_dict'):
                continue
            ext_dict = var.to_dict(abridged) if abridged is not None else var.to_dict()
            if isinstance(ext_dict, dict):
                if atr in ext_dict and len(ext_dict) == 1:
                    base.update(ext_dict)
                else:
                    base[atr] = ext_dict
        return base

    def _load_extension_attr_from_dict(self, property_dict):
        if not isinstance(property_dict, dict):
            return
        loaded = set(self._extension_attributes)
        for key, val in property_dict.items():
            if key == 'type' or val is None:
                continue
            if key not in loaded:
                self._raw_extensions[key] = copy.deepcopy(val)
        for atr in self._extension_attributes:
            if atr not in property_dict or property_dict[atr] is None:
                continue
            var = getattr(self, atr)
            if hasattr(var, 'from_dict'):
                setattr(self, '_' + atr, var.__class__.from_dict(property_dict[atr], self.host))

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return '{}: {}'.format(
            self.__class__.__name__,
            self.host.display_name if self.host is not None else 'None',
        )


class ModelProperties(_Properties):
    """Extension properties container for a Butterfly Model."""

    def to_dict(self, include=None):
        base = {'type': 'ModelProperties'}
        loaded_attrs = set(self._extension_attributes)
        for raw_key, raw_val in self._raw_extensions.items():
            if raw_key in loaded_attrs:
                continue
            if include is None or raw_key in include:
                base[raw_key] = copy.deepcopy(raw_val)

        attrs = include if include is not None else self._extension_attributes
        for atr in attrs:
            if not hasattr(self, atr):
                continue
            var = getattr(self, atr)
            if not hasattr(var, 'to_dict'):
                continue
            ext_dict = var.to_dict()
            if isinstance(ext_dict, dict):
                if atr in ext_dict and len(ext_dict) == 1:
                    base.update(ext_dict)
                else:
                    base[atr] = ext_dict
        return base

    def apply_properties_from_dict(self, data):
        """Apply extension properties from a Model dictionary to the host Model."""
        props_dict = data.get('properties') or {}
        loaded = set(self._extension_attributes)
        for key, val in props_dict.items():
            if key == 'type' or val is None:
                continue
            if key not in loaded:
                self._raw_extensions[key] = copy.deepcopy(val)
        for atr in self._extension_attributes:
            if atr not in props_dict or props_dict[atr] is None:
                continue
            var = getattr(self, atr)
            if var is not None and hasattr(var, 'apply_properties_from_dict'):
                var.apply_properties_from_dict(data)
            elif var is not None and hasattr(var, 'from_dict'):
                setattr(self, '_' + atr, var.__class__.from_dict(props_dict[atr], self.host))


class BoundarySurfaceProperties(_Properties):
    """Extension properties container for a Butterfly BoundarySurface."""

    def to_dict(self, abridged=False, include=None):
        base = {
            'type': 'BoundarySurfacePropertiesAbridged' if abridged else 'BoundarySurfaceProperties'
        }
        return self._add_extension_attr_to_dict(base, abridged, include)

    def add_prefix(self, prefix):
        """Prepend a prefix to extension identifiers on this object."""
        self._add_prefix_extension_attr(prefix)

    def reset_to_default(self):
        """Reset all attached extension properties to defaults."""
        self._reset_extension_attr_to_default()


class ZoneProperties(_Properties):
    """Extension properties container for a Butterfly Zone."""

    def to_dict(self, abridged=False, include=None):
        base = {
            'type': 'ZonePropertiesAbridged' if abridged else 'ZoneProperties'
        }
        return self._add_extension_attr_to_dict(base, abridged, include)

    def add_prefix(self, prefix):
        """Prepend a prefix to extension identifiers on this object."""
        self._add_prefix_extension_attr(prefix)

    def reset_to_default(self):
        """Reset all attached extension properties to defaults."""
        self._reset_extension_attr_to_default()


def add_extension_property(target_cls, name, prop_class):
    """Convenience helper to register a lazy extension property on a Properties class."""
    target_cls.add_extension_property(name, prop_class)
