"""Fixed task catalog, seed order and independent quotas for each shift."""

import json
from dataclasses import dataclass
from importlib.resources import files

import numpy as np

from . import rmbench_delta, robomemarena_delta

RMBENCH = "rmbench-delta"
ROBOMEMARENA = "robomemarena-delta"
RMB_SEEDS = json.loads(files(rmbench_delta).joinpath("seeds.json").read_text())
ARENA = json.loads(files(robomemarena_delta).joinpath("tasks.json").read_text())
SUITES = {RMBENCH: tuple(RMB_SEEDS), ROBOMEMARENA: tuple(ARENA)}
REQUIREMENTS = files(__package__).joinpath("requirements")
REVISIONS = json.loads(REQUIREMENTS.joinpath("revisions.json").read_text())
CONDITIONS = ("unshifted", "backward", "forward")
RMB_LIMITS = {
    "put_back_block": (500, 1100, 900),
    "rearrange_blocks": (700, 1100, 1100),
    "swap_blocks": (1000, 1000, 1000),
    "cover_blocks": (1500, 1500, 1500),
    "blocks_ranking_try": (3500, 3500, 3500),
}


@dataclass(frozen=True)
class Cell:
    suite: str
    task: str
    condition: str
    variant: str
    quota: int

    @property
    def limit(self):
        """In control steps. Arena tests shifts and success every two steps."""
        if self.suite == RMBENCH:
            return RMB_LIMITS[self.task][CONDITIONS.index(self.condition)]
        return 2 * ARENA[self.task]["max_frames"]

    @property
    def key(self):
        return f"{self.task}/{self.variant}"

    def seeds(self, attempts):
        if self.suite == RMBENCH:
            return RMB_SEEDS[self.task][:attempts]
        return range(1000, 1000 + attempts)

    def delay(self, seed):
        if self.condition == "unshifted":
            return None
        if self.suite == ROBOMEMARENA:
            params = ARENA[self.task][self.condition]
            rng = np.random.default_rng(1000003 * seed + 17)
            return int(rng.integers(params["delay_min"], params["delay_max"] + 1))
        # Keep the original recorder's RNG stream, including two earlier draws.
        rng = np.random.default_rng(seed + 7)
        rng.integers(8, 45)
        rng.integers(0, 65)
        delay, start = (int(rng.integers(0, 2**31 - 1)) for _ in range(2))
        if self.variant == "forward_first":
            return 8 * (start % 3)
        if self.condition == "forward" and self.task in ("put_back_block", "rearrange_blocks"):
            return 8 * (start % 2)
        return 8 * (delay % 5)


def default_episodes(suite, condition):
    """Use the full expert-accepted roster only for unshifted RMBench."""
    if suite == RMBENCH:
        if condition == "all":
            return {"unshifted": 100, "backward": 50, "forward": 50}
        if condition == "unshifted":
            return 100
    return 50


def cells(suite, task="all", condition="all", episodes=None):
    if suite not in SUITES or (task != "all" and task not in SUITES[suite]):
        raise ValueError(f"Unknown suite/task {suite}/{task}. Run 'roboram-benchmark list'.")
    if condition not in (*CONDITIONS, "all"):
        raise ValueError("Choose a valid condition.")
    if episodes is None:
        episodes = default_episodes(suite, condition)
    for name in SUITES[suite] if task == "all" else (task,):
        for shift in CONDITIONS if condition == "all" else (condition,):
            count = episodes[shift] if isinstance(episodes, dict) else episodes
            if type(count) is not int or count <= 0:
                raise ValueError("Choose a positive episode count.")
            if name == "swap_blocks" and shift == "forward":
                if count % 2:
                    raise ValueError("Swap Blocks forward needs an even count for the two shifts.")
                for variant in ("forward_first", "forward_second"):
                    yield Cell(suite, name, shift, variant, count // 2)
            else:
                yield Cell(suite, name, shift, shift, count)
