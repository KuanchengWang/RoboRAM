"""Install one simulator into a private directory with its own Python environment."""

import argparse
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
import venv
from pathlib import Path

SETUP = Path(__file__).resolve().parent
SOURCE = SETUP.parent
REQUIREMENTS = SOURCE / "roboram_benchmark" / "requirements"
SUITES = json.loads((REQUIREMENTS / "revisions.json").read_text())
ASSET_REVISION = "5d8ff21038fba32ea549e9eee8497aaba9aab5cf"
# RMBench loads shared object indices even with scene clutter turned off.
ASSETS = ["embodiments/aloha-agilex", "objects"]
CUROBO = "d64c4b005459db10c5dd867d8b30a87d5bda9bdb"


def run(*args, cwd=SOURCE):
    print("+", shlex.join(map(str, args)), flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def checkout(dest, repo, revision, *, tag=None):
    if not dest.exists():
        extra = ["--depth", "1", "--branch", tag] if tag else ["--no-checkout"]
        run("git", "clone", *extra, f"https://github.com/{repo}.git", dest)
        run("git", "checkout", "--detach", revision, cwd=dest)
    if (
        not (dest / ".git").is_dir()
        or subprocess.check_output(["git", "-C", dest, "rev-parse", "HEAD"], text=True).strip()
        != revision
    ):
        raise SystemExit(f"Unexpected checkout at {dest}. Choose a new --prefix.")


def patch_library(python, package, filename, old, new):
    # Restrict compatibility edits to the private virtual environment.
    site = subprocess.check_output(
        [python, "-c", "import sysconfig;print(sysconfig.get_path('purelib'))"], text=True
    ).strip()
    file = Path(site) / package / filename
    if not file.resolve().is_relative_to(python.parent.parent):
        raise SystemExit(f"Refusing to edit a file outside the environment: {file}")
    text = file.read_text()
    if old in text:
        file.write_text(text.replace(old, new))
    elif new not in text:
        raise SystemExit(f"Incompatible {file}, expected {old!r}")


def install_rmbench(prefix, python, root, assets):
    patch = SETUP / "rmbench.patch"
    applied = (
        subprocess.run(
            ["git", "apply", "-R", "--check", patch], cwd=root, stderr=subprocess.DEVNULL
        ).returncode
        == 0
    )
    if not applied:
        run("git", "apply", "--check", patch, cwd=root)
        run("git", "apply", patch, cwd=root)
    curobo = prefix / "curobo"
    checkout(curobo, "NVlabs/curobo", CUROBO, tag="v0.7.8")
    os.environ.setdefault("MAX_JOBS", "2")
    if subprocess.run(
        [python, "-m", "pip", "show", "nvidia-curobo"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode:
        run(python, "-m", "pip", "install", "--no-build-isolation", curobo)
    patch_library(
        python,
        "sapien",
        "wrapper/urdf_loader.py",
        'urdf_file[:-4] + "srdf"',
        'urdf_file[:-4] + ".srdf"',
    )
    patch_library(
        python,
        "mplib",
        "planner.py",
        "if np.linalg.norm(delta_twist) < 1e-4 or collide or not within_joint_limit:",
        "if np.linalg.norm(delta_twist) < 1e-4 or not within_joint_limit:",
    )
    patch_library(
        python,
        "curobo",
        "geom/sdf/world_mesh.py",
        "wp.torch.device_from_torch(self.tensor_args.device)",
        "wp.device_from_torch(self.tensor_args.device)",
    )
    if assets:
        for name in ASSETS:
            shutil.copytree(assets / name, root / "assets" / name, dirs_exist_ok=True)
    else:
        run(
            python,
            "-c",
            "from huggingface_hub import snapshot_download; "
            "snapshot_download('TianxingChen/RMBench', repo_type='dataset', "
            f"revision={ASSET_REVISION!r}, allow_patterns={[p + '/**' for p in ASSETS]!r}, "
            "local_dir='assets')",
            cwd=root,
        )
    run(python, "script/update_embodiment_config_path.py", cwd=root)
    run("bash", SETUP / "build_sync.sh", prefix / "libqueue_sync.so")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    parser.add_argument("--prefix", type=Path, help="Dedicated installation directory")
    parser.add_argument("--assets", type=Path, help="Copy an existing RMBench assets directory")
    args = parser.parse_args()
    spec = SUITES[args.suite]
    rm = args.suite == "rmbench-delta"
    if args.assets and not rm:
        parser.error("--assets is specific to RMBench")
    if args.assets:
        for name in ASSETS:
            if not (args.assets / name).is_dir():
                parser.error(f"Asset directory missing: {args.assets / name}")
    if (
        sys.version_info[:2] != (3, 11)
        or platform.system() != "Linux"
        or platform.machine() != "x86_64"
    ):
        parser.error("Use Python 3.11 on Linux. Set PYTHON to the Python 3.11 executable.")
    for tool in ["git", "cc", "c++", "nvcc"] if rm else ["git"]:
        if not shutil.which(tool):
            parser.error(f"Missing {tool} on PATH. See setup/README.md.")
    prefix = (args.prefix or SOURCE / ".simulators" / args.suite).expanduser().resolve()
    prefix.mkdir(parents=True, exist_ok=True)
    marker = prefix / ".roboram-installer"
    if any(prefix.iterdir()) and (not marker.is_file() or marker.read_text() != args.suite):
        parser.error(f"Choose an empty directory for --prefix. Refusing to modify {prefix}.")
    marker.write_text(args.suite)
    root = prefix / spec["repository"].split("/")[-1]
    checkout(root, spec["repository"], spec["revision"])
    os.environ.pop("PYTHONPATH", None)
    os.environ["PYTHONNOUSERSITE"] = "1"
    env = prefix / "venv"
    venv.create(env, with_pip=True)
    python = env / "bin/python"
    os.environ["PATH"] = str(env / "bin") + os.pathsep + os.environ["PATH"]
    run(python, "-m", "pip", "install", "-U", "pip")
    run(python, "-m", "pip", "install", "-r", REQUIREMENTS / (args.suite + ".txt"))
    settings = {spec["env"]: str(root)}
    if rm:
        install_rmbench(prefix, python, root, args.assets)
        settings["RMB_SYNC"] = str(prefix / "libqueue_sync.so")
    else:
        settings.update(MUJOCO_GL="egl", PYOPENGL_PLATFORM="egl")
    run(python, "-m", "pip", "install", "--upgrade", SOURCE)
    run(python, "-m", "pip", "check")
    activate = prefix / "activate"
    activate.write_text(
        "source "
        + shlex.quote(str(env / "bin/activate"))
        + "\n"
        + "".join(f"export {k}={shlex.quote(v)}\n" for k, v in settings.items())
    )
    print(f"Activate this simulator with\nsource {shlex.quote(str(activate))}", flush=True)
    os.environ.update(settings)
    run(env / "bin/roboram-benchmark", "doctor", args.suite, cwd=prefix)


if __name__ == "__main__":
    main()
