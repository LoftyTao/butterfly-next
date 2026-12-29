# coding: utf-8
"""Butterfly configuration and folder paths."""
import io
import json
import os
import tempfile

from . import logutil
from .typing import is_text

_logger = logutil.get_logger(__name__)

VALID_DIALECTS = ('foundation_v13', 'foundation_v12', 'esi_v2412', 'esi_v2406')


class Folders(object):
    """Butterfly configuration container (LBT Core SDK ``Folders`` pattern).

    Args:
        config_file: Optional path to a JSON config file. Defaults to the
            bundled ``config.json`` inside ``butterfly``.
        mute: If True, suppress console prints on path changes.
    """

    def __init__(self, config_file=None, mute=True):
        self.mute = bool(mute)
        self._default_simulation_folder = None
        self._wsl_distro = 'Ubuntu-24.04'
        self._openfoam_dialect = 'foundation_v13'
        self._openfoam_version = '13'
        self._openfoam_bashrc = '/opt/openfoam13/etc/bashrc'
        self._linux_work_root = '~/OpenFOAM/butterfly_runs'
        self._config_file = None
        self.config_file = config_file

    @property
    def default_simulation_folder(self):
        """Get or set the default local simulation folder."""
        return self._default_simulation_folder

    @default_simulation_folder.setter
    def default_simulation_folder(self, path):
        if not path:
            path = self._find_default_simulation_folder()
        self._default_simulation_folder = path

    @property
    def wsl_distro(self):
        """Get or set the default WSL2 distribution name (default: Ubuntu-24.04)."""
        return self._wsl_distro

    @wsl_distro.setter
    def wsl_distro(self, value):
        if not is_text(value) or not value.strip():
            raise ValueError('wsl_distro must be a non-empty string.')
        self._wsl_distro = value.strip()

    @property
    def openfoam_dialect(self):
        """Get or set the OpenFOAM dialect (e.g. 'foundation_v13', 'esi_v2412')."""
        return self._openfoam_dialect

    @openfoam_dialect.setter
    def openfoam_dialect(self, value):
        if value not in VALID_DIALECTS:
            raise ValueError(
                'Unsupported openfoam_dialect "{}". Choose from: {}'.format(
                    value, ', '.join(VALID_DIALECTS)
                )
            )
        self._openfoam_dialect = value

    @property
    def openfoam_version(self):
        """Get or set the OpenFOAM version string (e.g. '13', 'v2412')."""
        return self._openfoam_version

    @openfoam_version.setter
    def openfoam_version(self, value):
        if not is_text(value) or not value.strip():
            raise ValueError('openfoam_version must be a non-empty string.')
        self._openfoam_version = value.strip()

    @property
    def openfoam_bashrc(self):
        """Get or set the path to OpenFOAM's etc/bashrc inside WSL2/Linux."""
        return self._openfoam_bashrc

    @openfoam_bashrc.setter
    def openfoam_bashrc(self, value):
        if not is_text(value) or not value.strip():
            raise ValueError('openfoam_bashrc must be a non-empty string.')
        self._openfoam_bashrc = value.strip()

    @property
    def linux_work_root(self):
        """Get or set the native Linux working root for WSL2 simulation staging."""
        return self._linux_work_root

    @linux_work_root.setter
    def linux_work_root(self, value):
        if not is_text(value) or not value.strip():
            raise ValueError('linux_work_root must be a non-empty string.')
        self._linux_work_root = value.strip()

    @property
    def config_file(self):
        """Get or set the JSON configuration file path."""
        return self._config_file

    @config_file.setter
    def config_file(self, cfg):
        if cfg is None:
            cfg = os.path.join(os.path.dirname(__file__), 'config.json')
        self._load_from_file(cfg)
        self._config_file = cfg

    def _load_from_file(self, file_path):
        if not os.path.isfile(file_path):
            raise ValueError('No config file found at {}'.format(file_path))
        with io.open(file_path, 'r', encoding='utf-8') as fp:
            data = json.load(fp)
        self.default_simulation_folder = data.get('default_simulation_folder', '')
        if data.get('wsl_distro'):
            self.wsl_distro = data['wsl_distro']
        if data.get('openfoam_dialect'):
            self.openfoam_dialect = data['openfoam_dialect']
        if data.get('openfoam_version'):
            self.openfoam_version = str(data['openfoam_version'])
        if data.get('openfoam_bashrc'):
            self.openfoam_bashrc = data['openfoam_bashrc']
        if data.get('linux_work_root'):
            self.linux_work_root = data['linux_work_root']

    @staticmethod
    def _find_default_simulation_folder():
        home_folder = os.getenv('HOME') or os.path.expanduser('~')
        if not home_folder or not os.access(home_folder, os.W_OK):
            home_folder = tempfile.gettempdir()
        sim_folder = os.path.join(home_folder, 'simulation', 'butterfly')
        try:
            if not os.path.isdir(sim_folder):
                os.makedirs(sim_folder)
        except OSError:
            sim_folder = os.path.join(tempfile.gettempdir(), 'butterfly')
            if not os.path.isdir(sim_folder):
                os.makedirs(sim_folder)
        return sim_folder

    def to_dict(self):
        """Return a JSON-serializable dictionary of current settings."""
        return {
            'default_simulation_folder': self.default_simulation_folder,
            'wsl_distro': self.wsl_distro,
            'openfoam_dialect': self.openfoam_dialect,
            'openfoam_version': self.openfoam_version,
            'openfoam_bashrc': self.openfoam_bashrc,
            'linux_work_root': self.linux_work_root,
            'config_file': self.config_file,
        }

    def __repr__(self):
        return 'Butterfly Folders(wsl_distro={!r}, dialect={!r})'.format(
            self.wsl_distro, self.openfoam_dialect
        )


folders = Folders()
