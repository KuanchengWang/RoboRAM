"""One visible, non-colliding hand transporting a single rigid body."""

from math import ceil, cos, radians, sin

import numpy as np

from ..scoring import xy

PALM = [0.022, 0.016, 0.007]
ARM = [0.014, 0.014, 0.075]


def interpolate(q0, q1, f):
    dot = np.dot(q0, q1)
    if dot < 0:
        q1, dot = -q1, -dot
    if dot > 0.9995:
        q = q0 + f * (q1 - q0)
        return q / np.linalg.norm(q)
    theta = np.arccos(dot)
    return (np.sin((1 - f) * theta) * q0 + np.sin(f * theta) * q1) / np.sin(theta)


class Trajectory:
    def __init__(self, start, target, drag):
        self.start, self.target = np.asarray(start, dtype=float), np.asarray(target, dtype=float)
        self.approach = 3 if drag else 4
        self.lift = 0 if drag else 4
        self.move = max(6 if drag else 8, ceil(xy(start, target) / (0.008 if drag else 0.010)))
        self.duration = 2 * (self.approach + self.lift) + self.move
        self.height = 0.15 if drag else 0.20

    def at(self, step):
        """Item pose and extra height of the palm during approach and retreat."""
        elapsed = step - self.approach + 1
        f = np.clip((elapsed - self.lift) / self.move, 0, 1)
        position = self.start[:3] + f * (self.target[:3] - self.start[:3])
        if self.lift:
            progress = min(elapsed, 2 * self.lift + self.move - elapsed)
            position[2] += 0.06 * np.clip(progress / self.lift, 0, 1)
        # Only the horizontal move interpolates orientation. Renormalizing
        # a stationary quaternion changes the pose passed to the physics engine.
        if elapsed <= self.lift:
            rotation = self.start[3:]
        elif elapsed <= self.lift + self.move:
            rotation = interpolate(self.start[3:], self.target[3:], f)
        else:
            rotation = self.target[3:]
        clearance = max(0, self.approach - step, step + 1 - (self.duration - self.approach))
        return position, rotation, self.height * min(1, clearance / self.approach)


class Hand:
    def __init__(self, env, item, target, drag):
        import sapien

        self.env = env
        self.entity = getattr(item, "actor", item)
        pose = self.entity.get_pose()
        self.path = Trajectory(np.r_[pose.p, pose.q], target, drag)
        self.tilt = radians(50 if pose.p[0] >= 0 else -50)
        self.body = self.entity.find_component_by_type(sapien.physx.PhysxRigidDynamicComponent)
        render = self.entity.find_component_by_type(sapien.render.RenderBodyComponent)
        self.offset = float(render.compute_global_aabb_tight()[1][2] - pose.p[2]) + PALM[2]
        self.material = sapien.render.RenderMaterial(base_color=[0.93, 0.76, 0.62, 1])
        self.park = sapien.Pose([0.8, 0.9, 2.0])
        self.palm, self.arm = self.part(PALM), self.part(ARM)
        self.body.set_kinematic(True)

    def part(self, size):
        import sapien

        part = sapien.Entity()
        shape = sapien.render.RenderBodyComponent()
        shape.attach(sapien.render.RenderShapeBox(size, self.material))
        part.add_component(shape)
        part.set_pose(self.park)
        self.env.scene.add_entity(part)
        return part

    def step(self, elapsed):
        import sapien

        if elapsed > self.path.duration:
            if elapsed == self.path.duration + 20:
                self.body.set_max_depenetration_velocity(self.old_speed)
            return
        p, q, h = self.path.at(elapsed)
        self.entity.set_pose(sapien.Pose(p.tolist(), q.tolist()))
        if elapsed == self.path.duration:
            self.palm.set_pose(self.park)
            self.arm.set_pose(self.park)
            self.body.set_kinematic(False)
            self.body.set_linear_velocity([0, 0, 0])
            self.body.set_angular_velocity([0, 0, 0])
            # Resolve any overlap with a gripper gently for the next 20 actions.
            self.old_speed = self.body.get_max_depenetration_velocity()
            self.body.set_max_depenetration_velocity(0.05)
            self.body.wake_up()
        else:
            center = p + [0, 0, self.offset + h]
            b = self.tilt
            self.palm.set_pose(sapien.Pose(center.tolist()))
            arm = center + [sin(b) * ARM[2], 0, cos(b) * ARM[2] + PALM[2]]
            self.arm.set_pose(sapien.Pose(arm.tolist(), [cos(b / 2), 0, sin(b / 2), 0]))
        self.env._update_render()
