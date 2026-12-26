"""RMBench scene-event windows. Evaluate at fixed 8-action boundaries."""

import numpy as np

from ..scoring import xy


def actors(env, task):
    if task == "cover_blocks":
        return {
            **{f"cover{i}": c for i, c in enumerate(env.covers)},
            **{f"block{i}": b for i, b in enumerate(env.blocks)},
        }
    if task == "put_back_block":
        return {"block": env.block}
    n = 3 if task == "blocks_ranking_try" else 2
    return {f"block{i}": getattr(env, f"block{i}") for i in range(1, n + 1)}


def snapshot(env, items):
    poses = {}
    for name, item in items.items():
        p = item.get_pose()
        poses[name] = np.r_[p.p, p.q].tolist()
    tcp = [
        np.asarray(p, dtype=float)[:3].tolist()
        for p in (env.robot.get_left_tcp_pose(), env.robot.get_right_tcp_pose())
    ]
    grips = [bool(env.is_left_gripper_open()), bool(env.is_right_gripper_open())]
    return dict(t=int(env.take_action_cnt), poses=poses, tcp=tcp, grippers_open=grips)


def position(target):
    if hasattr(target, "get_pose"):
        target = target.get_pose()
    return np.asarray(getattr(target, "p", target), dtype=float)[:2].tolist()


def about_to_grasp(key, current, trace):
    t = current["t"]
    item = current["poses"][key][:3]
    old = trace[t - 9] if t > 8 else None  # trace starts at action one
    for i, tcp in enumerate(current["tcp"]):
        if not current["grippers_open"][i] or any(not r["grippers_open"][i] for r in trace[-25:-1]):
            continue
        d = np.linalg.norm(np.subtract(tcp, item))
        if d < 0.05:
            return True
        if old and xy(tcp, item) < 0.15:
            prev, prev_item = old["tcp"][i], old["poses"][key][:3]
            if (
                np.linalg.norm(np.subtract(prev, prev_item)) - d > 0.01
                and xy(tcp, item) <= xy(prev, prev_item) + 0.01
            ):
                return True
    return False


class Window:
    """The hand waits for the task event and a seed-specific delay."""

    def __init__(self, cell, seed, initial):
        self.cell, self.initial = cell, initial
        self.delay = cell.delay(seed)
        self.opened = None
        self.closed = False

    def held(self, key):
        return any(
            not opened and np.linalg.norm(np.subtract(tcp, self.p[key][:3])) < 0.09
            for opened, tcp in zip(self.grips, self.current["tcp"], strict=True)
        )

    def rest(self, key):
        return abs(self.p[key][2] - self.initial[key][2]) < 0.015 and not self.held(key)

    def home(self, key):
        return self.rest(key) and xy(self.p[key], self.initial[key]) < 0.02

    def clear(self, move, fingertips=True):
        key, target = move
        points = (target, self.p[key])
        if fingertips and any(xy(tcp, p) < 0.08 for tcp in self.current["tcp"] for p in points):
            return False
        return all(
            np.linalg.norm(np.subtract(self.env.get_arm_pose(side)[:3], p[:3])) > 0.12
            for side in ("left", "right")
            for p in points
        )

    def first_block(self):
        key = "block" if self.cell.task == "put_back_block" else "block1"
        item, origin = self.p[key], self.initial[key]
        if not all(self.grips) or abs(item[2] - origin[2]) >= 0.01:
            return
        if self.cell.condition == "forward":
            if self.delay <= self.t <= 8 and xy(item, origin) < 0.02:
                dest = self.env.center_pose if key == "block" else self.env.target_pose1
                return key, position(dest) + item[2:]
        elif (
            not self.env.press_cnt and xy(item, origin) > 0.05 and self.clear((key, origin), False)
        ):
            if self.opened is None:
                self.opened = self.t
            if self.t >= self.opened + self.delay:
                return key, origin

    def swap(self):
        spare = position(self.env.block3_pose)
        if self.cell.variant == "forward_first":
            if self.delay <= self.t <= 16 and self.home("block1") and self.home("block2"):
                return "block1", spare + self.p["block1"][2:]
        elif all(self.grips):
            for x, y in (("block1", "block2"), ("block2", "block1")):
                if (
                    xy(self.p[x], spare) < 0.04
                    and xy(self.p[y], self.initial[y]) < 0.04
                    and self.rest(x)
                    and self.rest(y)
                ):
                    if self.cell.condition == "backward":
                        return x, self.initial[x]
                    return y, self.initial[x][:2] + self.p[y][2:]

    def cover(self):
        left = position(self.env.blocks[0])
        first = next(
            (
                k
                for k in ("cover0", "cover1", "cover2")
                if xy(self.p[k], left) < 0.03 and not self.held(k)
            ),
            None,
        )
        if first and first != "cover1" and self.home("cover1") and all(self.grips):
            if self.cell.condition == "backward":
                return first, self.initial[first]
            return "cover1", position(self.env.blocks[1]) + self.p[first][2:]

    def ranking(self):
        if not self.env.press_cnt or not self.grips[1]:
            return
        if self.cell.condition == "forward":
            if all(self.home(k) for k in self.p):
                mid = sorted(self.p, key=lambda k: self.p[k][0])[1]
                item = self.p[mid]
                return mid, [item[0], item[1] - 0.10] + item[2:]
        else:
            for key, origin in self.initial.items():
                spare = (origin[0], origin[1] - 0.10)
                if (
                    xy(self.p[key], spare) < 0.03
                    and self.rest(key)
                    and all(self.home(k) for k in self.p if k != key)
                ):
                    return key, origin

    def due(self, env, current, trace):
        if self.closed or self.cell.condition == "unshifted":
            return
        self.env, self.current = env, current
        self.t, self.p, self.grips = current["t"], current["poses"], current["grippers_open"]
        if self.cell.task in ("put_back_block", "rearrange_blocks"):
            move = self.first_block()
        else:
            move = {
                "swap_blocks": self.swap,
                "cover_blocks": self.cover,
                "blocks_ranking_try": self.ranking,
            }[self.cell.task]()
            if self.cell.variant != "forward_first":
                if not move:
                    # A later re-opening refers to another task step.
                    self.closed = self.opened is not None
                    return
                if self.opened is None:
                    self.opened = self.t
                if self.t < self.opened + self.delay:
                    return
            if move and (self.held(move[0]) or not self.clear(move)):
                return
        if move and not about_to_grasp(move[0], current, trace):
            return move
