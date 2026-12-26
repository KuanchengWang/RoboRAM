"""The only interface a submitted policy needs to implement."""

import sys
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Protocol

import numpy as np

from .protocol import RMBENCH


@dataclass(frozen=True)
class Observation:
    images: dict[str, np.ndarray]
    state: np.ndarray
    step: int


class Policy(Protocol):
    def reset(self, *, task: str, instruction: str, seed: int) -> None:
        """Clear episode history and seed policy randomness."""

    def act(self, obs: Observation) -> np.ndarray:
        """Return one action [D] or a nonempty chunk [T,D] in native units."""


@contextmanager
def local_adapter(entrypoint):
    """Allow an explicitly named local adapter and its imports during a CLI run."""
    module = entrypoint.partition(":")[0]
    root = Path.cwd()
    package = root.joinpath(*module.split("."))
    local = package.with_suffix(".py").is_file() or (package / "__init__.py").is_file()
    if not local or str(root) in sys.path:
        yield
        return
    sys.path.insert(0, str(root))
    try:
        yield
    finally:
        sys.path.remove(str(root))


def load_policy(entrypoint, options):
    module, sep, factory = entrypoint.partition(":")
    if not sep or not module or not factory:
        raise ValueError("Use --policy module:factory, e.g. roboram_benchmark.hold:Hold")
    try:
        create = getattr(import_module(module), factory)
    except AttributeError as exc:
        raise ValueError(f"Policy factory {entrypoint} was not found.") from exc
    try:
        policy = create(**options)
    except TypeError as exc:
        raise ValueError(f"Cannot initialize {entrypoint}: {exc}") from exc
    if getattr(policy, "observe", None) is not None and not callable(policy.observe):
        raise ValueError(f"{entrypoint}.observe must be callable")
    for name in ("reset", "act"):
        if not callable(getattr(policy, name, None)):
            raise ValueError(f"{entrypoint} must return a policy with a {name} method")
    return policy


class Controller:
    """Queue actions per episode. Optional observe() receives every sensor frame."""

    def __init__(self, policy, suite, task, instruction, seed):
        self.policy = policy
        self.dimension = 14 if suite == RMBENCH else 7
        self.observe = getattr(policy, "observe", None)
        self.queue = deque()
        policy.reset(task=task, instruction=instruction, seed=seed)

    def next_action(self, observation):
        if self.observe is not None or not self.queue:
            obs = observation()
            if self.observe is not None:
                self.observe(obs)
            if not self.queue:
                chunk = np.asarray(self.policy.act(obs))
                if chunk.dtype.kind not in "iuf":
                    raise ValueError(f"Expected real numeric actions, got {chunk.dtype}")
                chunk = chunk.astype(np.float64, copy=False)
                if chunk.ndim == 1:
                    chunk = chunk[None, :]
                if chunk.ndim != 2 or not len(chunk) or chunk.shape[1] != self.dimension:
                    raise ValueError(
                        f"Expected a nonempty [T,{self.dimension}] action chunk, got {chunk.shape}"
                    )
                if not np.isfinite(chunk).all():
                    raise ValueError("Nonfinite action returned by policy")
                self.queue.extend(chunk.copy())
        return self.queue.popleft()
