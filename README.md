<h1 align="center">RoboRAM: Random-Access Memory<br>for Robots under Task-Progress Shifts</h1>

<p align="center">Kuancheng&nbsp;Wang, Seungho&nbsp;Yeom, Yuheng&nbsp;Zhi, Nikhil&nbsp;Shinde, Sainan&nbsp;Liu, Michael&nbsp;Yip</p>

<p align="center">
  <a href="https://arxiv.org/abs/2611.39179"><img alt="arXiv 2611.39179" src="https://img.shields.io/badge/arXiv-2611.39179-b31b1b?logo=arxiv&amp;logoColor=white"></a>
  &nbsp;
  <a href="https://kuanchengwang.github.io/RoboRAM/"><img alt="Project page" src="https://img.shields.io/badge/Project-Page-2f6fe4?logo=googlechrome&amp;logoColor=white"></a>
  &nbsp;
  <a href="https://kuanchengwang.github.io/RoboRAM/#rmbench"><img alt="RMBench-Δ videos" src="https://img.shields.io/badge/RMBench--%CE%94-Videos-c66b60"></a>
  &nbsp;
  <a href="https://kuanchengwang.github.io/RoboRAM/#rma"><img alt="RoboMemArena-Δ videos" src="https://img.shields.io/badge/RoboMemArena--%CE%94-Videos-9b602e"></a>
</p>

<p align="center">
  <a href="https://kuanchengwang.github.io/RoboRAM/#overview"><img src="https://kuanchengwang.github.io/RoboRAM/static/images/teaser.webp" width="100%" alt="A person cleans a plate for the robot or makes it dirty again. RoboRAM revises its memory to pick the next step."></a>
</p>

**What if someone cleans the plate just as the robot reaches for the sponge?**
RoboRAM revises its memory to skip a step someone else completed (*forward shift*) or repeat a step they undid (*backward shift*).
The instruction stays the same.

This repository contains **RMBench-Δ** and **RoboMemArena-Δ**, two benchmarks for testing your own policy across **13 simulation tasks**.
Use the video links above to compare **no shift**, **forward shift** and **backward shift** on the project website.

<p align="center">
  <a href="#quickstart">Quickstart</a> &nbsp;·&nbsp;
  <a href="#run-a-complete-episode">Run an episode</a> &nbsp;·&nbsp;
  <a href="#evaluate-your-policy">Evaluate your policy</a> &nbsp;·&nbsp;
  <a href="#tasks">Tasks</a> &nbsp;·&nbsp;
  <a href="#scoring">Scoring</a> &nbsp;·&nbsp;
  <a href="#citation">Citation</a>
</p>

<a name="quickstart"></a>

## 🛠️ Quickstart

Start with **Python 3.11**. Clone just the default branch to skip the website's video library.

```bash
git clone --single-branch https://github.com/KuanchengWang/RoboRAM.git
cd RoboRAM
```

### Try both policies on CPU

From the repository root, check both [example policies](roboram_benchmark/examples.py) with synthetic observations.
These commands run without a GPU, simulator or checkpoint.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"
roboram-benchmark list
roboram-benchmark check rmbench-delta --task all --policy roboram_benchmark.examples:WristSweep
roboram-benchmark check robomemarena-delta --task all --policy roboram_benchmark.examples:Reach
python -m pytest -q
```

**WristSweep** sends eight joint targets at a time. **Reach** follows a short vertical path using the current end-effector position. Both examples test the control interface and typically score zero.

<a name="run-a-complete-episode"></a>

## 🎥 Run a complete episode

Choose one suite and follow its [setup guide](setup/README.md). Each installer creates a separate Python environment on Linux.
Use a fresh shell for each suite and an allocated GPU for rendering.

| Benchmark | Robot | Tasks | Setup | Watch on the website |
|---|---|---:|---|---|
| [RMBench-Δ](roboram_benchmark/rmbench_delta/) | Dual arm | 5 | [SAPIEN](setup/README.md#rmbench-δ) | [▶ Rollouts](https://kuanchengwang.github.io/RoboRAM/#rmbench) |
| [RoboMemArena-Δ](roboram_benchmark/robomemarena_delta/) | Single arm | 8 | [MuJoCo](setup/README.md#robomemarena-δ) | [▶ Rollouts](https://kuanchengwang.github.io/RoboRAM/#rma) |

### RMBench-Δ · Put Back Block with a forward shift

```bash
bash setup/install_rmbench.sh
source .simulators/rmbench-delta/activate
roboram-benchmark doctor
LD_PRELOAD="$RMB_SYNC" roboram-benchmark run rmbench-delta \
    --task put_back_block --condition forward --episodes 1 --attempts 1 \
    --policy roboram_benchmark.examples:WristSweep --model-id wrist-sweep-v1 \
    --out runs/wrist-sweep
roboram-benchmark score runs/wrist-sweep
```

### RoboMemArena-Δ · Task 13 without a shift

```bash
bash setup/install_robomemarena.sh
source .simulators/robomemarena-delta/activate
roboram-benchmark doctor
roboram-benchmark run robomemarena-delta \
    --task 13 --condition unshifted --episodes 1 --attempts 1 \
    --policy roboram_benchmark.examples:Reach --model-id reach-v1 \
    --out runs/reach
roboram-benchmark score runs/reach
```

> **Reading the output**<br>
> `complete 1/1` means the evaluator counted one episode. Check `TSR` for task success and `FSR` for a clean forward-shift success.

`doctor` checks installed packages, the simulator checkout and key assets without using a GPU. Use [`smoke`](setup/README.md) to test a few rendered steps before running a full episode.

<a name="evaluate-your-policy"></a>

## 🚀 Evaluate your policy

### Write an adapter

Save this template as `my_policy.py` in the repository root. Replace `my_project.load_model` with your checkpoint loader.
The evaluator loads the policy once, calls `reset` at the start of every episode, then asks `act` for a single action or an action chunk.

```python
# my_policy.py
from roboram_benchmark import Observation
from my_project import load_model


class Adapter:
    def __init__(self, checkpoint):
        self.model = load_model(checkpoint)

    def reset(self, *, task, instruction, seed):
        self.model.reset(instruction=instruction, seed=seed)

    def act(self, obs: Observation):
        return self.model.predict(obs.images, obs.state)
```

For a concrete implementation, see the [TorchScript adapter](examples/adapter.py) and its [JSON configuration](examples/adapter.json).

### Observations and actions

| Policy input or output | RMBench-Δ | RoboMemArena-Δ |
|---|---|---|
| Task passed to `reset` | Name, e.g. `"put_back_block"` | String ID, e.g. `"13"` |
| RGB views in order | `head`, `left`, `right` | `agentview`, `wrist` |
| Image shape (H × W × C) | 240 × 320 × 3 | 480 × 640 × 3 |
| `obs.state` | 14 joint and gripper targets | 8 values covering XYZ in metres, axis-angle in radians and two finger positions |
| Action | 14 absolute targets. Left six joints in radians and gripper, then right six joints and gripper | 7 values. Normalized translation and rotation deltas, then gripper, sent to the 20 Hz OSC controller |
| Gripper convention | **1 opens**, 0 closes | **−1 opens**, +1 closes |

Return a finite NumPy array of shape `[D]` or `[T, D]` on CPU. The evaluator executes all `T` actions unless the episode ends.
**A shift never flushes the action queue.** Slice the chunk to the horizon you want the robot to execute.

<details>
<summary><b>Camera preprocessing, recurrent policies and seeding</b></summary>

- `obs.images` contains upright RGB `uint8` arrays. RMBench applies JPEG quality 95 to all three views at native resolution. Arena uses the upright simulator pixels.
- `obs.step` counts executed actions from zero. A recurrent policy can implement `observe(self, obs)` to see every pre-action frame, including the one immediately before `act`. Store that frame only once.
- The adapter receives no shift flag, simulator handle, object poses or stage labels. Use the supplied seed for policy randomness and clear buffered actions and histories on reset.
- Resolve file paths in the constructor because RMBench opens assets relative to its checkout during rollout.

</details>

### Run a pilot

Create `model.json` next to `my_policy.py` with `{"checkpoint": "model.pt"}` and point it to your checkpoint.
From that directory, activate the appropriate simulator environment. Both `roboram-benchmark` and `python -m roboram_benchmark` accept `module:factory` and pass the JSON fields as keyword arguments.

**RMBench-Δ** · Check the adapter, run two forward shifts, then rescore.

```bash
roboram-benchmark check rmbench-delta --task put_back_block \
    --policy my_policy:Adapter --config model.json

LD_PRELOAD="$RMB_SYNC" roboram-benchmark run rmbench-delta \
    --task put_back_block --condition forward --episodes 2 --attempts 8 \
    --policy my_policy:Adapter --config model.json --model-id my-model-v1 \
    --out runs/put-back-pilot

roboram-benchmark score runs/put-back-pilot
```

**RoboMemArena-Δ** · Use a seven-value policy and its `arena.json` configuration for two backward shifts.

```bash
roboram-benchmark run robomemarena-delta --task 13 --condition backward \
    --policy my_policy:Adapter --config arena.json --model-id arena-v1 \
    --episodes 2 --attempts 8 --out runs/drawer-pilot
```

### Run the full benchmark

Omit `--episodes` to use the standard counts, even when selecting one task or condition. Each row gives **counted episodes per task**.

| Benchmark | No shift | Forward shift | Backward shift | Total across tasks |
|---|---:|---:|---:|---:|
| RMBench-Δ · 5 tasks | 100 | 50 | 50 | 1,000 |
| RoboMemArena-Δ · 8 tasks | 50 | 50 | 50 | 1,200 |

RMBench-Δ uses the [original 100 expert-accepted seeds for each task](roboram_benchmark/rmbench_delta/seeds.json) in order for no shift. The two Swap Blocks forward variants contribute 25 episodes each.

Run each command in its own simulator environment with the corresponding policy configuration.

```bash
LD_PRELOAD="$RMB_SYNC" roboram-benchmark run rmbench-delta \
    --policy my_policy:Adapter --config model.json --model-id my-model-v1 \
    --out runs/rmbench-full
```

```bash
roboram-benchmark run robomemarena-delta \
    --policy my_policy:Adapter --config arena.json --model-id arena-v1 \
    --out runs/arena-full
```

Use `--episodes N` for a custom run. It overrides the count for every selected condition. An excluded shift triggers a replacement attempt within the [seed budget](#scoring).

<a name="tasks"></a>

## 🎯 Tasks

Use the values below with `--task`. The [evaluation protocol](PROTOCOL.md) describes the changes the hand can make and how each episode is scored.

### Dual-arm tasks

[Watch all five RMBench-Δ tasks on the project website →](https://kuanchengwang.github.io/RoboRAM/#rmbench)

| `--task` | Goal |
|---|---|
| `put_back_block` | Move the block to the center, press the button, then return it to its original mat. |
| `rearrange_blocks` | Move the middle block to the empty mat, press the button, then bring the other block to the center. |
| `swap_blocks` | Exchange two blocks using a spare tray, then press the button. |
| `cover_blocks` | Cover three blocks from left to right, then uncover red, green and blue in that order. |
| `blocks_ranking_try` | Press the button to test the order, swap the misplaced pair, then press again. |

For a custom `swap_blocks` forward run, choose an even episode count so the two variants contribute equally.

### Single-arm tasks

[Watch all eight RoboMemArena-Δ tasks on the project website →](https://kuanchengwang.github.io/RoboRAM/#rma)

| `--task` | Goal |
|---|---|
| `5` | Check drawers from top to bottom and put the butter in the empty one. |
| `11` | Put the cookies in the top drawer and the butter in the middle drawer. |
| `12` | Put the cookies in the middle drawer, then add the chocolate pudding. |
| `13` | Put the cookies in the middle drawer, then add the butter. |
| `14` | Put the cookies in the top drawer and the chocolate pudding in a different drawer. |
| `21` | Put the butter in the microwave, then put the chocolate pudding where the butter was placed. |
| `22` | Pour tomato sauce over the cookies exactly twice, then microwave them. |
| `24` | Put the cookies in the microwave, then put the popcorn where the cookies were placed. |

<a name="scoring"></a>

## 📊 Scoring

A **ghost action** occurs when the robot closes an empty gripper where a shifted object used to be. In Put Back Block, the robot might grasp at the empty mat even though the hand has already moved the block to the center. The robot could still finish the task, earning TSR credit while losing FSR credit.

| Metric | Which episodes count as successes? | Denominator |
|---|---|---|
| **TSR** · Task success rate | The task's success condition is met | Counted episodes in that condition |
| **FSR** · Forward success rate | The task succeeds after a forward shift with no ghost action | Counted forward episodes |
| **BSR** · Backward success rate | The task succeeds after a backward shift with no ghost action | Counted backward episodes |

A shifted episode enters the denominator only when the event meets the [staging rules](PROTOCOL.md). The evaluator records exclusions and tries the next seed in order. Models can reach different subsets of seeds. Report attempted and counted totals alongside the scores. Use the intersection for paired comparisons.

### Resume and rescore

Rerun the same command to continue an interrupted evaluation. Use one writer per directory. On Linux, `run` and `score` lock the output directory while they work.

The evaluator checks the model ID, adapter, configuration, task and seed. Give each adapter or checkpoint revision a distinct model ID and output directory, even if you reuse the same filename. Increasing the attempt budget preserves completed attempts.

| File | Contents |
|---|---|
| `run.json` | Run identity and requested episode counts |
| `<task>/<variant>/<seed>.json` | Completed attempt, event details and simulator trace |
| `summary.json` | Rates as fractions, counts, excluded seeds, first ghost and success steps, and task means when complete |

`roboram-benchmark score runs/put-back-pilot` recomputes the scores without the model or simulator. It stops at the first missing seed in each variant. A partial run returns exit code 2 and marks the result **INCOMPLETE**. The default budget is 100 attempts per variant. You can increase `--attempts` for Arena. RMBench has 100 expert-accepted seeds per task.

Rescoring uses the recorded simulator outcomes and trajectories. It checks trace identity and timing, but cannot verify which weights produced the actions. For reproducibility, report the checkpoint identifier, policy revision, execution horizon, simulator revision and any protocol changes. See [how to compare with the paper](PROTOCOL.md#comparability).

<a name="citation"></a>

## 📚 Citation

If you use these benchmarks, please cite RoboRAM and the base benchmark you evaluated on, [RMBench](https://github.com/RoboTwin-Platform/RMBench) or [RoboMemArena](https://github.com/OpenHelix-Team/RoboMemArena).

```bibtex
@misc{wang2026roboram,
  title = {{RoboRAM}: Random-Access Memory for Robots under Task-Progress Shifts},
  author = {Wang, Kuancheng and Yeom, Seungho and Zhi, Yuheng and
            Shinde, Nikhil and Liu, Sainan and Yip, Michael},
  year = {2026},
  eprint = {2611.39179},
  archivePrefix = {arXiv},
  url = {https://arxiv.org/abs/2611.39179}
}
```

---

<p align="center">
  <a href="LICENSE">Evaluator license</a> &nbsp;·&nbsp;
  <a href="NOTICE.md">Attribution and upstream assets</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contributing</a> &nbsp;·&nbsp;
  <a href="docs/website.md">Website credits</a> &nbsp;·&nbsp;
  <a href="#quickstart">Back to quickstart ↑</a>
</p>
