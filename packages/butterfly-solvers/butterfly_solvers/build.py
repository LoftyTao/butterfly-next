#!/usr/bin/env python3
"""Build and check an isolated Butterfly Solvers installation for Foundation 13."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile


SOURCE = Path(__file__).resolve().parent
DEFAULT_PREFIX = Path.home() / ".local/share/butterfly-solvers/of13"
LIBRARIES = (
    "urbanMicroclimate", "blendingLayer", "buildingMaterialModel", "grassModel",
    "porousCompressibleRASModels", "simpleControlFluid", "solarLoad", "vegetationModels",
)
APPLICATIONS = ("bfUrbanHAM", "calcLAI", "solarRayTracingGen")


def environment(prefix):
    lib, bin_dir = prefix / "lib", prefix / "bin"
    return dict(os.environ, FOAM_USER_LIBBIN=str(lib), FOAM_USER_APPBIN=str(bin_dir),
                LD_LIBRARY_PATH=str(lib) + ":" + os.environ["LD_LIBRARY_PATH"],
                PATH=str(bin_dir) + ":" + os.environ["PATH"])


def check(prefix):
    env = environment(prefix)
    for name in LIBRARIES:
        lib = prefix / "lib" / f"lib{name}.so"
        if not lib.is_file():
            raise FileNotFoundError(lib)
        deps = subprocess.check_output(["ldd", str(lib)], env=env, text=True)
        if "not found" in deps:
            raise RuntimeError(f"Unresolved dependencies for {lib}:\n{deps}")
    for name in APPLICATIONS:
        subprocess.run([str(prefix / "bin" / name), "-help"], env=env,
                       check=True, stdout=subprocess.DEVNULL)


def build(prefix, jobs):
    if prefix.exists() or prefix.is_symlink():
        raise FileExistsError(f"{prefix} already exists. Use --check or choose a new --prefix.")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    # Keep the source checkout clean and build on Linux even for a checkout on NTFS.
    with tempfile.TemporaryDirectory(dir=prefix.parent, prefix=".build-") as tmp:
        stage = Path(tmp)
        module = stage / "modules/urbanMicroclimate"
        ham = stage / "bfUrbanHAM"
        ignore = shutil.ignore_patterns("lnInclude", "linux*Opt", "linux*Debug")
        shutil.copytree(SOURCE / "common", stage / "common", ignore=ignore)
        shutil.copytree(SOURCE / "modules/urbanMicroclimate", module, ignore=ignore)
        shutil.copytree(SOURCE / "bfUrbanHAM", ham, ignore=ignore)
        install = stage / "install"
        (install / "lib").mkdir(parents=True)
        (install / "bin").mkdir()
        env = environment(install)
        env["WM_NCOMPPROCS"] = str(jobs)
        for directory, command in (
            (module, ["wmake", "libso"]),
            (ham, ["sh", "-e", "_LIB/Allwmake"]),
            (ham, ["sh", "-e", "_APP/Allwmake"]),
            (ham, ["wmake"]),
        ):
            subprocess.run(command, env=env, cwd=directory, check=True)
        check(install)
        install.rename(prefix)


def run_wsl(args):
    """Run the same entry point from source or an installed wheel."""
    path = shlex.quote(str(Path(__file__).resolve()))
    options = ["--jobs", str(args.jobs)]
    if args.prefix:
        options.extend(["--prefix", args.prefix])
    if args.check:
        options.append("--check")
    command = (
        'if [ -z "${WM_PROJECT:-}" ]; then source /opt/openfoam13/etc/bashrc || exit 1; fi; '
        f'script=$(wslpath -u {path}) && exec python3 "$script" {shlex.join(options)}'
    )
    subprocess.run(["wsl", "-d", args.distro, "--exec", "bash", "-lc", command], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", "-j", type=int, default=4)
    parser.add_argument("--prefix", help="Linux install directory (default ~/.local/share/butterfly-solvers/of13)")
    parser.add_argument("--distro", default="Ubuntu-24.04", help="WSL distribution on Windows")
    parser.add_argument("--check", action="store_true", help="Only check an existing installation.")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive.")
    if os.name == "nt":
        return run_wsl(args)
    if os.environ.get("WM_PROJECT_VERSION") != "13" or not shutil.which("foamRun"):
        parser.error("Load OpenFOAM Foundation 13 before running this script.")
    prefix = Path(args.prefix).expanduser() if args.prefix else DEFAULT_PREFIX
    if not prefix.is_absolute():
        parser.error("--prefix must be an absolute Linux directory.")
    if ":" in str(prefix) or any(c.isspace() for c in str(prefix)):
        parser.error("wmake needs an installation path without whitespace or colons.")
    if not args.check:
        build(prefix, args.jobs)
    check(prefix)
    print(f"Butterfly Solvers | OpenFOAM Foundation 13 | {prefix}")


if __name__ == "__main__":
    main()
