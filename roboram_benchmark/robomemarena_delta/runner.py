"""Bridge to the upstream RoboMemArena LIBERO fork and stage checker."""

import json
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..policy import Controller, Observation
from ..protocol import ARENA
from .events import Shift, Stages
from .hand import HAND_XML


@contextmanager
def backend(root):
    root = Path(root).resolve()
    base = root / "evaluation_benchmark"
    fork = base / "libero_fork"
    if not (base / "scripts/task2_26_reference_stage.py").is_file():
        raise FileNotFoundError(f"Expected a RoboMemArena checkout at {root}")
    with tempfile.TemporaryDirectory() as tmp:
        # The fork otherwise asks interactive questions or writes ~/.libero.
        lib = fork / "libero/libero"
        paths = dict(
            benchmark_root=lib,
            bddl_files=base / "bddl",
            assets=lib / "assets",
            init_states=lib,
            datasets=base,
        )
        Path(tmp, "config.yaml").write_text(json.dumps(paths, default=str))
        gl = os.environ.get("MUJOCO_GL", "egl")
        options = {"LIBERO_CONFIG_PATH": tmp, "MUJOCO_GL": gl}
        if gl in ("egl", "osmesa"):
            options["PYOPENGL_PLATFORM"] = os.environ.get("PYOPENGL_PLATFORM", gl)
        with patch.dict(os.environ, options):
            sys.path[:0] = [str(fork), str(base / "scripts")]
            try:
                import eval_common
                import libero
                import task2_26_reference_stage as ref
                from libero.libero.envs.bddl_base_domain import BDDLBaseDomain

                if not Path(libero.__file__).resolve().is_relative_to(fork.resolve()):
                    raise RuntimeError("Another LIBERO is already loaded. Use a fresh process.")
                with patch.object(libero, "config_file", str(Path(tmp, "config.yaml"))):
                    yield Runner(eval_common, ref, BDDLBaseDomain)
            finally:
                sys.path.remove(str(fork))
                sys.path.remove(str(base / "scripts"))


def observation(raw, step):
    q = np.array(raw["robot0_eef_quat"], dtype=float)
    w = np.clip(q[3], -1.0, 1.0)
    den = np.sqrt(1 - w * w)
    axis = np.zeros(3) if np.isclose(den, 0.0) else q[:3] * (2 * np.arccos(w) / den)
    state = np.r_[raw["robot0_eef_pos"], axis, raw["robot0_gripper_qpos"]]
    images = {
        "agentview": raw["agentview_image"][::-1].copy(),
        "wrist": raw["robot0_eye_in_hand_image"][::-1].copy(),
    }
    return Observation(images, state, step)


class Runner:
    def __init__(self, common, reference, domain):
        self.common, self.reference, self.domain = common, reference, domain

    @contextmanager
    def scene(self, task, seed):
        env_cls = self.common._get_env_class()
        original = self.domain._load_model

        def load_with_hand(domain):
            original(domain)
            domain.model.worldbody.append(ET.fromstring(HAND_XML))

        # The scene can be rebuilt by reset. Restore the upstream loader before inference.
        env = None
        try:
            np.random.seed(seed)
            with patch.object(self.domain, "_load_model", load_with_hand):
                env = env_cls(
                    bddl_file_name=str(self.common._resolve_bddl_path(task)),
                    ignore_done=True,
                    reward_shaping=True,
                    control_freq=20,
                    initialization_noise=None,
                    camera_heights=480,
                    camera_widths=640,
                )
                env.seed(seed)
                raw = env.reset()
            yield env, raw
        finally:
            if env is not None:
                env.close()

    def run(self, policy, cell, seed, limit=None):
        task = int(cell.task)
        with self.scene(task, seed) as (env, raw):
            stages = Stages(env, self.reference, task, ARENA[cell.task])
            shift = Shift(cell, seed, env.sim, stages)
            instruction = self.common.TASK_PROMPTS[f"task{task}"]
            controller = Controller(policy, cell.suite, cell.task, instruction, seed)
            success = False
            for step in range(limit or cell.limit):
                action = controller.next_action(lambda raw=raw, step=step: observation(raw, step))
                raw, _, _, _ = env.step(action.tolist())
                stages.update(raw)
                shift.step_hand()
                if step % 2 == 1:
                    success = shift.update(raw, bool(action[-1] < 0))
                    if success or "refused" in shift.log or stages.extra_pour:
                        break
            return dict(
                summary=dict(
                    success=success,
                    success_frame=shift.frame if success else None,
                    change=shift.log,
                    latch_steps=stages.latched,
                    extra_pour=stages.extra_pour,
                    sim_steps=stages.steps,
                ),
                trace=shift.trace,
            )
