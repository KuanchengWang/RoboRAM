"""Inspect a simulator installation without importing it or allocating a GPU."""

import os
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

from .protocol import ARENA, REQUIREMENTS, REVISIONS, RMB_SEEDS, RMBENCH, SUITES


def check_packages(suite):
    specs = REQUIREMENTS.joinpath(f"{suite}.txt").read_text().splitlines()
    if suite == RMBENCH:
        specs.append("nvidia-curobo==0.7.8")
    for line in specs:
        if not line or line.startswith("#"):
            continue
        req = Requirement(line)
        try:
            installed = metadata.version(req.name)
        except metadata.PackageNotFoundError:
            yield f"missing dependency {req}"
        else:
            if installed not in req.specifier:
                yield f"{req.name} {installed} installed, expected {req}"


def files(suite):
    if suite == RMBENCH:
        for name in ("demo_clean", "_embodiment_config", "_camera_config", "_eval_step_limit"):
            yield f"task_config/{name}.yml"
        for task in RMB_SEEDS:
            yield f"envs/{task}.py"
            yield f"description/task_instruction/{task}.json"
        arm = "assets/embodiments/aloha-agilex"
        yield f"{arm}/config.yml"
        yield f"{arm}/urdf/arx5_description_isaac.urdf"
        for side in ("left", "right"):
            yield f"{arm}/curobo_{side}.yml"
            yield f"{arm}/collision_aloha_{side}.yml"
        # Imported at startup, including for uncluttered scenes.
        yield "assets/objects/objaverse/list.json"
        yield "assets/objects/same.json"
        yield "assets/objects/005_button/10124/mobility.urdf"
        yield "assets/objects/005_button/10124/model_data.json"
        for obj, number in (("002_breadbasket", 1), ("003_cover", 0)):
            for kind in ("collision", "visual"):
                yield f"assets/objects/{obj}/{kind}/base{number}.glb"
            yield f"assets/objects/{obj}/model_data{number}.json"
    else:
        base = "evaluation_benchmark"
        for name in ("eval_common", "policy_adapter", "task2_26_reference_stage"):
            yield f"{base}/scripts/{name}.py"
        yield f"{base}/libero_fork/libero/libero/envs/bddl_base_domain.py"
        assets = f"{base}/libero_fork/libero/libero/assets"
        for obj in ("wooden_cabinet", "microwave"):
            yield f"{assets}/articulated_objects/{obj}.xml"
        for obj in ("butter", "cookies", "chocolate_pudding", "popcorn", "tomato_sauce"):
            yield f"{assets}/stable_hope_objects/{obj}/{obj}.xml"


def check_checkout(suite, root):
    if not root.is_dir():
        yield f"checkout directory missing: {root}"
        return
    if (root / ".git").exists() and shutil.which("git"):
        actual = subprocess.run(
            ["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True
        )
        if actual.stdout.strip() != REVISIONS[suite]["revision"]:
            yield f"expected upstream commit {REVISIONS[suite]['revision']}"
    for name in files(suite):
        path = root / name
        if not path.is_file() or path.stat().st_size == 0:
            yield f"missing or empty file {name}"
    if suite == RMBENCH:
        for side in ("left", "right"):
            config = root / f"assets/embodiments/aloha-agilex/curobo_{side}.yml"
            if config.is_file() and str(root / "assets") not in config.read_text():
                yield f"stale {config.name} paths, rerun script/update_embodiment_config_path.py"
        for name, marker in (
            ("envs/_base_task.py", 'set_ray_tracing_denoiser("optix")'),
            ("envs/robot/planner.py", "use_cuda_graph=False"),
            ("task_config/demo_clean.yml", "eval_video_log: false"),
        ):
            path = root / name
            if not path.is_file() or marker not in path.read_text():
                yield f"missing setup/rmbench.patch change in {name}"
        shim = Path(os.environ.get("RMB_SYNC", "setup/libqueue_sync.so"))
        if not shim.is_file() or not shim.stat().st_size:
            yield "missing or empty synchronization library. Run bash setup/build_sync.sh or set RMB_SYNC"
    else:
        base = root / "evaluation_benchmark/bddl"
        for task in ARENA:
            if not any(p.stat().st_size for p in base.glob(f"{task}_*.bddl")):
                yield f"missing BDDL for task {task} in {base}"
        gl = os.getenv("MUJOCO_GL", "egl")
        if gl in ("egl", "osmesa") and os.getenv("PYOPENGL_PLATFORM", gl) != gl:
            yield f"set PYOPENGL_PLATFORM={gl} to match MUJOCO_GL"


def diagnose(suite, root=None):
    var = REVISIONS[suite]["env"]
    print(f"{suite} · Python {sys.version.split()[0]} · {sys.executable}")
    problems = list(check_packages(suite))
    location = root or os.getenv(var)
    if location:
        path = Path(location).expanduser().resolve()
        print(f"  {var}={path}")
        problems.extend(check_checkout(suite, path))
    else:
        problems.append(f"set {var} or supply --root pointing to the upstream checkout")
    if problems:
        for problem in problems:
            print(f"  FAIL  {problem}")
        print(f"  See setup/README.md or run bash setup/install_{suite.removesuffix('-delta')}.sh")
        return False
    print("  OK  package versions, checkout files and required assets")
    print("  Use smoke to check the renderer in a GPU allocation.")
    return True


def doctor(suite=None, root=None):
    targets = [suite] if suite else [s for s in SUITES if os.getenv(REVISIONS[s]["env"])]
    results = [diagnose(name, root) for name in targets or SUITES]
    return 0 if all(results) else 1
