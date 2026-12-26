"""Example for an exported PyTorch policy with a batch dimension and normalized CHW images.

Adapt the input ordering, normalization and action decoding to your checkpoint.
"""

import numpy as np


class Adapter:
    def __init__(self, checkpoint, device="cpu", execute=8):
        import torch

        self.torch = torch
        self.device = device
        self.net = torch.jit.load(checkpoint, map_location=device).eval()
        self.execute = execute

    def reset(self, *, task, instruction, seed):
        self.torch.manual_seed(seed)
        # For recurrent or language-conditioned policies, reset memory and
        # encode the instruction here. This example uses a single-task model.

    def act(self, obs):
        torch = self.torch
        views = np.stack(list(obs.images.values()))
        with torch.inference_mode():
            images = torch.as_tensor(views, device=self.device).permute(0, 3, 1, 2).float() / 255
            state = torch.tensor(obs.state, device=self.device, dtype=torch.float32)
            # [1, cameras, 3, H, W] and [1, state_dim] -> [1, horizon, action_dim]
            chunk = self.net(images.unsqueeze(0), state.unsqueeze(0))[0]
        return chunk[: self.execute].cpu().numpy()
