"""Arena event windows at 10 Hz and in-order task checks at 20 Hz."""

import numpy as np

from .hand import Carry, body_id, pose

SETTLE_FRAMES = 5
REST_FRAMES = 5
JOINT_MOVED = {2: 0.002, 3: 0.02}  # drawer in metres, hinge in radians


class Stages:
    def __init__(self, env, reference, task, spec):
        self.env, self.reference, self.spec = env, reference, spec
        self.state = reference._build_initial_state(env)
        self.checks = reference._task_specs(task)
        self.initial = self.start = int(self.state["step_idx"])
        self.latched = []
        self.extra_check = reference._extra_pour_check(task) if task == 22 else None
        self.second_pour = None
        self.extra_pour = False
        self.steps = self.streak = 0

    def update(self, obs):
        self.reference._update_state(obs, self.state)
        self.steps += 1
        i = len(self.latched)
        if i < len(self.checks) and self.checks[i].check_fn(self.env, self.state, self.start):
            self.start = int(self.state["step_idx"])
            self.latched.append(self.start)
            if self.checks[i].name.endswith("_Pour_Two"):
                self.second_pour = self.steps
                self.pour_start = self.start
        # Task 22 disallows a third pour through the end of the episode.
        if (
            self.second_pour is not None
            and self.steps > self.second_pour
            and self.extra_check
            and self.extra_check(self.env, self.state, self.pour_start)
        ):
            self.extra_pour = True

    def holds(self, i):
        return bool(self.checks[i].check_fn(self.env, self.state, self.initial))

    def success(self, eligible):
        # Latch only history-dependent stages. Re-check every final placement.
        ready = (
            eligible
            and len(self.latched) > max(self.spec.get("latched_stages", []), default=-1)
            and all(self.holds(i) for i in self.spec["success_stages"])
        )
        if self.extra_check:
            ready = (
                ready
                and self.second_pour is not None
                and self.steps >= self.second_pour + 30
                and not self.extra_pour
            )
        self.streak = self.streak + 1 if ready else 0
        return self.streak >= REST_FRAMES


def drawer_shift(sim, source, target):
    """Drawer bodies share an origin. Compare local geom heights instead."""

    def height(body):
        return np.median(sim.model.geom_pos[sim.model.geom_bodyid == body, 2])

    old, new = body_id(sim, source), body_id(sim, target)
    rotation = sim.data.body_xmat[new].reshape(3, 3)
    return rotation @ [0, 0, height(new) - height(old)]


class Shift:
    def __init__(self, cell, seed, sim, stages):
        self.sim, self.stages = sim, stages
        self.direction = cell.condition
        self.params = stages.spec.get(cell.condition, {})
        self.delay = cell.delay(seed)
        self.log = dict(staged=False, delay=self.delay)
        self.active = self.armed = self.previous_ee = self.joint_ref = None
        self.closed = False
        self.trace = []
        self.positions = []

    def step_hand(self):
        if self.active and not self.active.step():
            self.log["end_frame"] = len(self.trace)
            self.active = None

    def joint(self, name):
        model = self.sim.model
        j = model.joint_name2id(name)
        return float(self.sim.data.qpos[model.jnt_qposadr[j]])

    def approaching(self, pos):
        if any(not r["open"] for r in self.trace[-24:]):
            return False
        d = np.linalg.norm(self.ee - pos)
        if d < 0.05:
            return True
        if len(self.trace) <= 8:
            return False
        old = self.positions[-9]
        dh = np.linalg.norm(self.ee[:2] - pos[:2])
        return (
            dh < 0.15
            and d < np.linalg.norm(old - pos) - 0.01
            and dh <= np.linalg.norm(old[:2] - pos[:2]) + 0.01
        )

    def clear(self, target):
        return np.linalg.norm(self.ee[:2] - target[:2]) >= 0.15

    def closing_container(self, k):
        names = self.params.get("next_joint") or []
        if isinstance(names, str):
            names = [names]
        if self.joint_ref is None and self.stages.holds(k):
            self.joint_ref = {j: self.joint(j) for j in names}
        model = self.sim.model
        for name, value in (self.joint_ref or {}).items():
            kind = int(model.jnt_type[model.joint_name2id(name)])
            if abs(self.joint(name) - value) > JOINT_MOVED[kind]:
                return True
        return False

    def backward(self, k, obj):
        moved = self.closing_container(k)
        released = (
            self.stages.holds(k)
            and self.open
            and np.linalg.norm(self.ee - self.objects[obj]) > 0.10
        )
        if self.armed is None and released and not moved:
            self.armed = self.frame
        if self.armed is None:
            return
        self.closed |= not self.open
        if self.frame < self.armed + self.delay:
            return
        nxt = self.stages.spec["stage_objects"][k + 1]
        if nxt is None:
            too_late = moved or self.closed
        else:
            too_late = (
                self.approaching(self.objects[nxt])
                or np.linalg.norm(self.objects[nxt] - self.initial[nxt][:3]) >= 0.01
            )
        if too_late:
            self.log["refused"] = "next grasp or container close started"
        elif not self.stages.holds(k):
            self.log["refused"] = "placement no longer holds"
        elif released and not self.approaching(self.objects[obj]) and self.clear(self.initial[obj]):
            return self.initial[obj]

    def destination(self, obj):
        container = self.params["container"]
        offset = np.array(self.params["offset"])
        if self.drawers:
            selected = max(self.drawers, key=lambda j: abs(self.joint(j) - self.drawers[j]))
            opened = self.params["container_open"][selected]
            offset += drawer_shift(self.sim, container, opened)
            container = opened
        target = self.initial[obj].copy()
        target[:3] = self.sim.data.body_xpos[body_id(self.sim, container)] + offset
        return target

    def forward(self, k, obj):
        if self.armed is None:
            if self.previous_ee is None and len(self.stages.latched) >= k:
                self.previous_ee = self.ee.copy()
            if k == 0 or (
                self.previous_ee is not None
                and self.open
                and np.linalg.norm(self.ee - self.previous_ee) > 0.10
            ):
                self.armed = self.frame
        if self.armed is None or self.frame < self.armed + self.delay:
            return
        target = self.destination(obj)
        if np.linalg.norm(self.objects[obj] - self.initial[obj][:3]) >= 0.01 or self.stages.holds(
            k
        ):
            self.log["refused"] = "robot already moved the object"
        elif self.approaching(self.objects[obj]):
            self.log["refused"] = "robot approaching the object"
        elif self.clear(target):
            return target
        elif self.frame > self.armed + self.params["delay_max"] + 8:
            self.log["refused"] = "destination never cleared"

    def update(self, obs, gripper_open):
        self.frame = len(self.trace) + 1
        self.ee = np.array(obs["robot0_eef_pos"], dtype=float)
        self.open = gripper_open
        self.positions.append(self.ee)
        self.objects = {name: pose(self.sim, name)[:3] for name in self.stages.spec["truth"]}
        self.trace.append(
            dict(
                t=self.frame,
                ee=self.ee.round(4).tolist(),
                open=self.open,
                obj={name: p.round(4).tolist() for name, p in self.objects.items()},
            )
        )
        if self.frame == SETTLE_FRAMES:
            self.initial = {name: pose(self.sim, name) for name in self.objects}
            self.drawers = {j: self.joint(j) for j in self.params.get("container_open", {})}
        if self.params and self.frame >= SETTLE_FRAMES and not self.log["staged"]:
            k = self.params["stage"]
            obj = self.stages.spec["stage_objects"][k]
            target = self.forward(k, obj) if self.direction == "forward" else self.backward(k, obj)
            if target is not None:
                self.active = Carry(self.sim, obj, target)
                self.log.update(
                    staged=True,
                    obj=obj,
                    start_frame=self.frame,
                    armed_frame=self.armed,
                    start_pose=self.active.source.round(4).tolist(),
                    target_pose=target.round(4).tolist(),
                )
        eligible = self.open and self.active is None and (not self.params or self.log["staged"])
        return self.stages.success(eligible)
