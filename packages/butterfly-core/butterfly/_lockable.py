# coding: utf-8
"""Descriptor for locking and unlocking shared objects, preventing attribute mutation."""
from functools import wraps
from inspect import getmro


def lockable(cls):
    """Decorator for making a class lockable (LBT Core SDK convention).

    Classes start out unlocked and can be locked with ``obj.lock()`` so
    subsequent attribute assignments raise ``AttributeError``. Classes using
    ``__slots__`` must include ``'_locked'`` somewhere in their MRO ``__slots__``.
    """

    def lockedsetattr(self, key, value):
        if hasattr(self, '_locked') and self._locked and key != '_locked':
            raise AttributeError(
                'Failed to set {1} to {2}. {1} cannot be set on {0} while it is locked.'
                '\nUse duplicate() to create a mutable copy or unlock() at your own risk.'.format(
                    cls.__name__, key, value
                )
            )
        object.__setattr__(self, key, value)

    def init_decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            func(self, *args, **kwargs)
        return wrapper

    def lock(self):
        self._locked = True

    def unlock(self):
        self._locked = False

    cls.__setattr__ = lockedsetattr
    cls.__init__ = init_decorator(cls.__init__)
    if not hasattr(cls, 'lock'):
        cls.lock = lock
    if not hasattr(cls, 'unlock'):
        cls.unlock = unlock

    if hasattr(cls, '__slots__'):
        has_locked_slot = False
        for parent_class in getmro(cls)[:-1]:
            slots = getattr(parent_class, '__slots__', ())
            if '_locked' in slots:
                has_locked_slot = True
                break
        if not has_locked_slot:
            raise AttributeError(
                'When using @lockable on a class with __slots__, '
                '"_locked" must be specified within __slots__.'
            )

    return cls
