"""Adapt RMBench's demo_clean evaluator to a fixed expert-accepted panel."""

import json
import os
import sys
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path

import numpy as np

from ..policy import Controller, Observation
from ..scoring import CoverOrder
from .events import Window, actors, snapshot
from .hand import Hand


def task_config(root, task):
    import yaml

    def read(name):
        return yaml.safe_load((root / "task_config" / name).read_text())

    args = read("demo_clean.yml")
    (embodiment,) = args["embodiment"]
    robot_file = read("_embodiment_config.yml")[embodiment]["file_path"]
    camera = read("_camera_config.yml")[args["camera"]["head_camera_type"]]
    for side in ("left", "right"):
        args[side + "_robot_file"] = robot_file
        args[side + "_embodiment_config"] = yaml.safe_load(
            (root / robot_file / "config.yml").read_text()
        )
    args.update(
        task_name=task,
        task_config="demo_clean",
        policy_name="roboram_benchmark",
        head_camera_h=camera["h"],
        head_camera_w=camera["w"],
        dual_arm_embodied=True,
        eval_mode=True,
        eval_video_log=False,
        render_freq=0,
    )
    return args


@contextmanager
def backend(root):
    root = Path(root).resolve()
    if not (root / "task_config/demo_clean.yml").is_file():
        raise FileNotFoundError(f"Expected an RMBench checkout at {root}")
    # The upstream loader opens asset paths relative to its working directory.
    original = Path.cwd()
    paths = [str(root / p) for p in (".", "script", "description/utils", "policy")]
    sys.path[:0] = paths
    try:
        os.chdir(root)
        import envs

        if not Path(envs.__file__).resolve().is_relative_to(root.resolve()):
            raise RuntimeError("Another envs package is loaded. Use a fresh process.")
        yield Runner(root)
    finally:
        os.chdir(original)
        for path in paths:
            sys.path.remove(path)


def observation(env):
    import cv2

    raw = env.get_obs()
    images = {}
    for view in ("head", "left", "right"):
        pixels = raw["observation"][view + "_camera"]["rgb"]
        # Match the author's demonstration encoder, including its channel order.
        ok, jpeg = cv2.imencode(
            ".jpg", np.ascontiguousarray(pixels[..., :3]), [cv2.IMWRITE_JPEG_QUALITY, 95]
        )
        if not ok:
            raise ValueError(f"JPEG encoding failed on {view}")
        images[view] = cv2.imdecode(jpeg, cv2.IMREAD_COLOR)
    return Observation(
        images, np.array(raw["joint_action"]["vector"], copy=True), int(env.take_action_cnt)
    )


class Runner:
    def __init__(self, root):
        self.root = root

    def run(self, policy, cell, seed, limit=None):
        task = cell.task
        cls = getattr(import_module(f"envs.{task}"), task)
        instruction = json.loads(
            (self.root / f"description/task_instruction/{task}.json").read_text()
        )["unseen"][0]
        env = cls()
        env.setup_demo(now_ep_num=0, seed=seed, is_test=True, **task_config(self.root, task))
        try:
            env.step_lim = limit or cell.limit
            env.set_instruction(instruction=instruction)
            controller = Controller(policy, cell.suite, task, instruction, seed)
            if cell.condition == "unshifted":
                return rollout(env, controller, cell, seed)
            # The shifted recorder samples the native predicate at the end
            # of each control step. Its side effects (e.g. press counts) still
            # run on every physics substep, without an early return mid-step.
            predicate = env.check_success

            def check():
                env.delta_success = bool(predicate())
                return False

            env.delta_success = False
            env.check_success = check
            try:
                return rollout(env, controller, cell, seed)
            finally:
                env.check_success = predicate
        finally:
            env.close_env(clear_cache=True)


def rollout(env, controller, cell, seed):
    items = actors(env, cell.task)
    current = snapshot(env, items)
    initial = current["poses"]
    window = Window(cell, seed, initial)
    facts = {}
    cover = None
    if cell.task == "cover_blocks":
        facts["open_lst"] = list(map(int, env.open_lst))
        if cell.condition == "backward":
            cover = CoverOrder(initial, facts["open_lst"])
    rows, events = [], []
    hand = success = None
    while env.take_action_cnt < env.step_lim:
        t = int(env.take_action_cnt)
        if hand is None and t % 8 == 0:
            move = window.due(env, current, rows)
            if move:
                key, target = move
                drag = cell.task == "blocks_ranking_try" or (
                    cell.condition == "backward"
                    and cell.task in ("put_back_block", "rearrange_blocks")
                )
                hand = Hand(env, items[key], target, drag)
                events.append(
                    dict(
                        t=t,
                        end_t=t + hand.path.duration,
                        actors=[key],
                        delay=window.delay,
                        style="drag" if drag else "carry",
                        target=target,
                    )
                )
                hand.step(0)
        action = controller.next_action(lambda: observation(env))
        if hand is not None and t > events[0]["t"]:
            hand.step(t - events[0]["t"])
        env.take_action(action)
        if env.take_action_cnt != t + 1:
            raise RuntimeError("Expected exactly one RMBench control step")
        current = snapshot(env, items)
        rows.append(current)
        if cover and events:
            if t + 1 > events[0]["end_t"] and cover.complete(current["poses"]):
                success = t + 1
                break
        elif env.eval_success or getattr(env, "delta_success", False):
            success = t + 1
            break
    return dict(
        initial_poses=initial,
        task_facts=facts,
        trace=rows,
        events=events,
        success_at=success,
        success_externally_imposed=bool(events and success and success <= events[0]["end_t"]),
    )
