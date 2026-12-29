# coding: utf-8
"""Guard files owned by Butterfly installers, including in the Rhino runtime."""
from __future__ import absolute_import

import hashlib
import io
import os
import stat
import sys
import tempfile
import warnings


def is_link(path):
    """Include directory junctions and dangling Windows reparse points."""
    if os.path.islink(path):
        return True
    if sys.platform == 'cli':
        from System.IO import File, FileAttributes
        if os.path.exists(path):
            return bool(File.GetAttributes(path) & FileAttributes.ReparsePoint)
    if os.name == 'nt' and os.path.lexists(path):
        attrs = getattr(os.lstat(path), 'st_file_attributes', 0)
        return bool(attrs & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
    return False


def check_directory(path):
    """Do not install through a redirected or non-directory destination."""
    current = os.path.abspath(path)
    while True:
        if is_link(current) or (os.path.lexists(current) and not os.path.isdir(current)):
            raise IOError('Expected an ordinary directory: {}'.format(current))
        parent = os.path.dirname(current)
        if current == parent:
            break
        current = parent


def read_file(path):
    """Absence is distinct from an unreadable, linked or empty file."""
    check_directory(os.path.dirname(path))
    if is_link(path):
        raise IOError('Refusing to follow a linked file: {}'.format(path))
    if not os.path.lexists(path):
        return None
    if not os.path.isfile(path):
        raise IOError('Expected an ordinary file: {}'.format(path))
    with io.open(path, 'rb') as stream:
        return stream.read()


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


class FileChanges(object):
    """Stage and undo replacements without touching unlisted files or directories."""

    def __init__(self, root):
        self.root = os.path.abspath(root)
        self._saved = []
        self._created = []

    def mkdir(self, folder):
        check_directory(folder)
        if not os.path.isdir(folder):
            parent = os.path.dirname(folder)
            if parent == folder:
                raise IOError('Missing installation drive: {}'.format(folder))
            self.mkdir(parent)
            os.mkdir(folder)
            self._created.append(folder)

    def __enter__(self):
        try:
            self.mkdir(self.root)
            self.scratch = tempfile.mkdtemp(prefix='.bf-install-', dir=self.root)
        except BaseException:
            self._remove_created_dirs()
            raise
        return self

    def replace(self, path, expected, data):
        """An expected digest of None only permits creation. None data retires a file."""
        path = os.path.abspath(path)
        if not os.path.normcase(path).startswith(os.path.normcase(self.root + os.sep)):
            raise ValueError('File outside install root: {}'.format(path))
        if digest(read_file(path)) != expected:
            raise IOError('Install target changed: {}'.format(path))
        new_digest = digest(data)
        if new_digest == expected:
            return
        self.mkdir(os.path.dirname(path))
        backup = None
        if expected is not None:
            backup = os.path.join(self.scratch, str(len(self._saved)))
            os.rename(path, backup)
        self._saved.append((path, backup, None))
        if backup is not None and digest(read_file(backup)) != expected:
            raise IOError('Install target changed during backup: {}'.format(path))
        if data is not None:
            staged = os.path.join(self.scratch, 'new')
            with io.open(staged, 'wb') as stream:
                stream.write(data)
            # On Windows rename fails instead of overwriting a new competing file.
            if os.path.lexists(path):
                raise IOError('Install target appeared: {}'.format(path))
            os.rename(staged, path)
            self._saved[-1] = (path, backup, new_digest)

    def _remove_created_dirs(self):
        for folder in reversed(self._created):
            try:
                check_directory(folder)
                os.rmdir(folder)
            except (IOError, OSError):
                pass  # Leave redirected or non-empty directories intact.

    def _rollback(self):
        failed = []
        for path, backup, written in reversed(self._saved):
            try:
                current = read_file(path)
                if current is not None:
                    if digest(current) != written:
                        failed.append(path)
                        continue  # Preserve a competing write and our backup.
                    os.remove(path)
                if backup is not None:
                    os.rename(backup, path)
            except (IOError, OSError):
                failed.append(path)
        if failed:
            raise IOError('Could not restore {}. Backups: {}'.format(failed, self.scratch))

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self._rollback()
        try:
            if exc_type is None:
                for _, backup, _ in self._saved:
                    if backup is not None:
                        os.remove(backup)
            partial = os.path.join(self.scratch, 'new')
            if os.path.isfile(partial):
                os.remove(partial)
            os.rmdir(self.scratch)
        except OSError as error:
            # Cleanup failure must not undo proxies after their files were committed.
            warnings.warn('Install scratch retained at {}: {}'.format(self.scratch, error))
        if exc_type is not None:
            self._remove_created_dirs()
