"""Small simulator-only interface examples. Neither policy solves a manipulation task."""

import numpy as np

from .policy import Observation


class WristSweep:
    """RMBench-Δ. Send eight absolute bimanual joint targets per inference."""

    def reset(self, *, task, instruction, seed):
        self.home = None

    def act(self, obs: Observation):
        if self.home is None:
            self.home = obs.state.astype(float).copy()
        targets = np.tile(self.home, (8, 1))
        phase = (obs.step + np.arange(1, 9)) * (2 * np.pi / 160)
        targets[:, 5] += 0.08 * np.sin(phase)
        targets[:, 12] -= 0.08 * np.sin(phase)
        targets[:, [6, 13]] = 1.0  # open both grippers
        return targets


class Reach:
    """RoboMemArena-Δ. Track a small vertical motion with one OSC action per frame."""

    def reset(self, *, task, instruction, seed):
        self.home = None

    def act(self, obs: Observation):
        xyz = obs.state[:3]
        if self.home is None:
            self.home = xyz.copy()
        target = self.home.copy()
        target[2] += 0.015 * (1 - np.cos(2 * np.pi * obs.step / 100))
        action = np.zeros(7)
        action[:3] = np.clip((target - xyz) / 0.05, -0.2, 0.2)
        action[-1] = -1.0  # open the gripper
        return action
