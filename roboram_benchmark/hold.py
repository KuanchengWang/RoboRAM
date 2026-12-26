"""Wiring check. Hold the starting joints or command zero OSC motion."""

import numpy as np


class Hold:
    def reset(self, *, task, instruction, seed):
        self.action = None

    def act(self, obs):
        if self.action is None:
            self.action = obs.state.copy() if obs.state.size == 14 else np.array([0.0] * 6 + [-1.0])
        return self.action
