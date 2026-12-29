# coding: utf-8
"""Base class for all identifiable Butterfly domain objects."""
from .typing import valid_identifier


class _Base(object):
    """Base class for identifiable Butterfly objects (LBT Core SDK idiom).

    Args:
        identifier: Unique OpenFOAM-safe object ID (``^[A-Za-z_][A-Za-z0-9_]{0,63}$``).
        display_name: Optional unrestricted human-readable name.
        user_data: Optional JSON-serializable metadata dictionary.
    """
    __slots__ = ('_identifier', '_display_name', '_properties', '_user_data')

    def __init__(self, identifier, display_name=None, user_data=None):
        self.identifier = identifier
        self._display_name = None
        if display_name is not None:
            self.display_name = display_name
        self._properties = None
        self._user_data = None
        if user_data is not None:
            self.user_data = user_data

    @property
    def identifier(self):
        """Get or set the OpenFOAM-safe unique object identifier."""
        return self._identifier

    @identifier.setter
    def identifier(self, value):
        self._identifier = valid_identifier(value, 'butterfly object identifier')

    @property
    def display_name(self):
        """Get or set an unrestricted human-readable name (defaults to identifier)."""
        if self._display_name is None:
            return self._identifier
        return self._display_name

    @display_name.setter
    def display_name(self, value):
        if value is not None:
            try:
                value = str(value)
            except UnicodeEncodeError:
                pass  # Python 2 unicode with non-ASCII characters
        self._display_name = value

    @property
    def full_id(self):
        """Get display_name[identifier] or identifier if display_name is unset."""
        if self._display_name is None:
            return self._identifier
        return '{}[{}]'.format(self._display_name, self._identifier)

    @property
    def properties(self):
        """Get the extension properties container for this object."""
        return self._properties

    @property
    def user_data(self):
        """Get or set an optional metadata dictionary."""
        return self._user_data

    @user_data.setter
    def user_data(self, value):
        if value is not None and not isinstance(value, dict):
            raise TypeError(
                'Expected dict for user_data. Got {}.'.format(type(value))
            )
        self._user_data = value

    def duplicate(self):
        """Get a copy of this object."""
        return self.__copy__()

    def __copy__(self):
        new_obj = self.__class__(self.identifier)
        new_obj._display_name = self._display_name
        new_obj._user_data = None if self._user_data is None else dict(self._user_data)
        return new_obj

    def _base_dict(self):
        """Build the common base dictionary keys."""
        data = {
            'type': self.__class__.__name__,
            'identifier': self._identifier,
        }
        if self._display_name is not None:
            data['display_name'] = self._display_name
        if self._user_data is not None:
            data['user_data'] = dict(self._user_data)
        return data

    def ToString(self):
        """Overwrite .NET ToString for Grasshopper compatibility."""
        return self.__repr__()

    def __repr__(self):
        return '{}: {}'.format(self.__class__.__name__, self.display_name)


IDdBase = _Base
