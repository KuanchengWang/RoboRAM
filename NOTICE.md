# Attribution and scope

This evaluator accompanies [RoboRAM: Random-Access Memory for Robots under Task-Progress Shifts](https://arxiv.org/abs/2611.39179), Kuancheng Wang, Seungho Yeom, Yuheng Zhi, Nikhil Shinde, Sainan Liu and Michael Yip (2026). Please cite the paper and the base benchmark you use.

The evaluation code retains its [MIT license notice](LICENSE). The [project website and template credits](docs/website.md) are separate. [RMBench](https://github.com/RoboTwin-Platform/RMBench) source context in the compatibility patch carries its [upstream notice](setup/RMBench-LICENSE). [RoboMemArena](https://github.com/OpenHelix-Team/RoboMemArena), the LIBERO fork, simulators, assets and model weights are separate downloads. No third-party weights, demonstrations or simulator checkouts are bundled.

The public task registries contain only the expert-accepted RMBench seed IDs and the Arena task definitions and calibration values used by the evaluation. The Arena offsets are the coordinate-wise medians of released item positions relative to their containers. The delay limits derive from the tenth percentile of time available before the next grasp or close, allowing 36 frames for a backward carry and 8 frames of lead time for a forward carry. These are fixed evaluation parameters, shared across policies.

Watch the simulation rollouts on the RoboRAM website for [RMBench-Δ](https://kuanchengwang.github.io/RoboRAM/#rmbench) and [RoboMemArena-Δ](https://kuanchengwang.github.io/RoboRAM/#rma). The [rollout index](docs/rollouts.csv) records the task, variant, seed and source of each website video. These selected successes illustrate the tasks. Use the full seed panels for evaluation.
