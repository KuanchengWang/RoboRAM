"""Visual mocap hand and free-joint trajectory in the Arena simulator."""

import numpy as np

SKIN = "0.93 0.74 0.62 1"
HAND_XML = f'''<body name="ext_hand" mocap="true" pos="0 0 -3">
  <geom name="ext_hand_palm" type="box" size="0.045 0.035 0.012" pos="0 0 0.02" rgba="{SKIN}" contype="0" conaffinity="0" group="1" mass="0.001"/>
  <geom name="ext_hand_arm" type="capsule" fromto="0.03 0 0.03 0.30 0 0.30" size="0.03" rgba="{SKIN}" contype="0" conaffinity="0" group="1" mass="0.001"/>
  <geom name="ext_hand_f1" type="capsule" fromto="-0.045 -0.025 0.02 -0.075 -0.025 -0.01" size="0.009" rgba="{SKIN}" contype="0" conaffinity="0" group="1" mass="0.001"/>
  <geom name="ext_hand_f2" type="capsule" fromto="-0.045 0.0 0.02 -0.08 0.0 -0.01" size="0.009" rgba="{SKIN}" contype="0" conaffinity="0" group="1" mass="0.001"/>
  <geom name="ext_hand_f3" type="capsule" fromto="-0.045 0.025 0.02 -0.075 0.025 -0.01" size="0.009" rgba="{SKIN}" contype="0" conaffinity="0" group="1" mass="0.001"/>
  <geom name="ext_hand_th" type="capsule" fromto="0.0 0.04 0.02 -0.03 0.06 -0.01" size="0.01" rgba="{SKIN}" contype="0" conaffinity="0" group="1" mass="0.001"/>
</body>'''

PARK = np.array([0.0, 0.0, -3.0])
PHASES = (
    ("approach", 12),
    ("grip", 3),
    ("lift", 10),
    ("carry", 22),
    ("lower", 10),
    ("release", 3),
    ("retreat", 12),
)


def body_id(sim, name):
    for candidate in (name, name + "_main"):
        try:
            return sim.model.body_name2id(candidate)
        except (ValueError, KeyError):
            continue
    raise KeyError(f"Missing simulator body {name}")


def free_joint(sim, obj):
    for candidate in (obj + "_joint0", obj + "_joint"):
        try:
            j = sim.model.joint_name2id(candidate)
        except (ValueError, KeyError):
            continue
        if sim.model.jnt_type[j] == 0:
            return j
    body = body_id(sim, obj)
    for j in range(sim.model.njnt):
        if sim.model.jnt_bodyid[j] == body and sim.model.jnt_type[j] == 0:
            return j
    raise KeyError(f"No free joint for {obj}")


def pose(sim, obj):
    start = sim.model.jnt_qposadr[free_joint(sim, obj)]
    return sim.data.qpos[start : start + 7].copy()


def lerp(a, b, f):
    return a + (b - a) * f


class Carry:
    """One 72-step carry. Return the item to physics during retreat."""

    def __init__(self, sim, obj, target):
        self.sim = sim
        self.obj = obj
        self.joint = free_joint(sim, obj)
        self.mocap = sim.model.body_mocapid[body_id(sim, "ext_hand")]
        self.source = pose(sim, obj)
        self.target = target
        self.top = max(self.source[2], target[2]) + 0.18
        self.home = self.source[:3] + [0.30, 0.10, 0.36]
        self.frames = iter((phase, i / n) for phase, n in PHASES for i in range(1, n + 1))

    def item_pose(self, phase, f):
        p = self.source.copy()
        if phase == "lift":
            p[2] = lerp(p[2], self.top, f)
        elif phase == "carry":
            p[:2] = lerp(p[:2], self.target[:2], f)
            p[2] = self.top
            p[3:] = self.target[3:]
        elif phase in ("lower", "release"):
            p = self.target.copy()
            p[2] = lerp(self.top, p[2] + 0.005, f if phase == "lower" else 1)
        else:
            return None
        return p

    def step(self):
        phase, t = next(self.frames, ("done", 1.0))
        f = t * t * (3 - 2 * t)
        sim = self.sim
        p = self.item_pose(phase, f)
        if p is not None:
            q = sim.model.jnt_qposadr[self.joint]
            v = sim.model.jnt_dofadr[self.joint]
            sim.data.qpos[q : q + 7] = p
            sim.data.qvel[v : v + 6] = 0
        hand = pose(sim, self.obj)[:3] + [0, 0, 0.06]
        if phase == "approach":
            hand = lerp(self.home, hand, f)
        elif phase == "retreat":
            hand = lerp(hand, self.home, f)
        sim.data.mocap_pos[self.mocap] = PARK if phase == "done" else hand
        sim.data.mocap_quat[self.mocap] = [1, 0, 0, 0]
        sim.forward()
        return phase != "done"
