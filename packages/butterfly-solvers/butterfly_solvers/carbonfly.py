"""Build the optional Carbonfly wall functions and excess transport in an isolated OF13 prefix."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distro", default="Ubuntu-24.04")
    args = parser.parse_args()
    if os.name == "nt":
        path = shlex.quote(str(Path(__file__).resolve()))
        command = (
            'if [ -z "${WM_PROJECT:-}" ]; then source /opt/openfoam13/etc/bashrc || exit 1; fi; '
            f'script=$(wslpath -u {path}) && exec python3 "$script"'
        )
        subprocess.run(["wsl", "-d", args.distro, "--exec", "bash", "-lc", command], check=True)
        return
    if os.environ.get("WM_PROJECT_VERSION") != "13":
        parser.error("Load OpenFOAM Foundation 13 before building.")
    prefix = Path.home() / ".local/share/butterfly-solvers/carbonfly13"
    prefix.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=prefix) as tmp:
        src = Path(tmp) / "bfCarbonflySteady"
        shutil.copytree(Path(__file__).parent / "modules" / src.name, src)
        env = dict(os.environ, FOAM_USER_LIBBIN=tmp, WM_NCOMPPROCS="2")
        subprocess.run(["wmake", "libso"], env=env, cwd=src, check=True)
        lib = Path(tmp) / "libbfCarbonflySteady.so"
        if "not found" in subprocess.check_output(["ldd", str(lib)], env=env, text=True):
            raise RuntimeError("Unresolved dependencies in the Carbonfly library")
        lib.replace(prefix / lib.name)
        print(prefix / lib.name)


if __name__ == "__main__":
    main()
