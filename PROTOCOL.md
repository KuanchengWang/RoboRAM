# Evaluation protocol

The reference is [RoboRAM, sections 4.1 and D.1–D.3](https://arxiv.org/html/2611.39179v1). Each shifted episode has one event. A visible hand slides or carries an item over time while the policy keeps controlling the robot. The unshifted control has no event. All directions retain the original instruction.

## Task coverage

| RMBench task | Backward | Forward |
|---|---|---|
| `put_back_block` | Return the placed block to its mat before the press | Move it to the center |
| `rearrange_blocks` | Return the first placed block before the press | Move it to the empty mat |
| `swap_blocks` | Return the first placed block from the spare tray | Move the first block to the spare tray or the second to the freed tray |
| `cover_blocks` | Remove the cover from the left block | Cover the middle block |
| `blocks_ranking_try` | Slide the block back from the spare position | Slide the middle block to the spare position after the first press |

| Arena ID | Backward item | Forward item | Destination of the placement |
|---|---|---|---|
| 5 | Butter | Butter | Opened empty drawer |
| 11 | Butter | Cookies | Middle drawer for butter, top for cookies |
| 12 | Cookies | Cookies | Middle drawer, followed by pudding |
| 13 | Cookies | Cookies | Middle drawer, followed by butter |
| 14 | Pudding | Cookies | Different drawer for pudding, top for cookies |
| 21 | Butter | Butter | Microwave, followed by pudding |
| 22 | Cookies | Cookies | Microwave after two pours |
| 24 | Cookies | Cookies | Microwave, followed by popcorn |

In Arena a backward shift removes the item after placement and returns it to its settled starting pose. A forward shift places it before the robot grasps it.

## Timing, counting and success

**Counted episodes per task.** Each benchmark counts 50 forward shifts and 50 backward shifts. The unshifted control uses 100 episodes in RMBench-Δ and 50 in RoboMemArena-Δ. These counts apply whether you run a full suite or select a single condition. A custom `--episodes` value overrides them.

**RMBench.** The [seed panels](roboram_benchmark/rmbench_delta/seeds.json) contain the first 100 expert-accepted seeds per task from the authors' `demo_clean` evaluation starting at 100000. Unshifted evaluation uses all 100 accepted seeds in their original order. The lists are task-specific and can contain gaps. This fixed-roster evaluation does not rerun the expert. The unshifted limits are 500, 700, 1000, 1500 and 3500 actions in the task order above. Shifted limits are 1100 for the first two tasks except 900 for Put Back Block forward. The other limits stay the same.

The hand checks for a window every eight actions, independently of policy chunk length. For the first two forward shifts the start is 0 or 8. The first Swap Blocks forward shift also allows 16. Other shifts draw an event-relative delay from 0 through 32 in increments of eight. Grasp and clearance checks can prevent staging. [Window logic](roboram_benchmark/rmbench_delta/events.py) and [motion](roboram_benchmark/rmbench_delta/hand.py) implement the task-specific tests. After a backward shift in Cover Blocks, the checker restarts the cover sequence after the hand leaves, then verifies uncovering in the original color order. The native checker would treat the external removal as a failure. Externally imposed completion never earns success.

**RoboMemArena.** Each variant starts with seed 1000. The simulator and upstream stage checks run at 20 Hz. Shift timing, gripper transitions and success use 10 Hz frames. At frame five the evaluator records the settled item poses. Backward shifts wait for the placement, release and 10 cm of gripper separation. Forward shifts wait for the preceding stage and clearance. The [task registry](roboram_benchmark/robomemarena_delta/tasks.json) stores the demonstration-derived timing windows and container-relative median placement offsets. The delay is drawn uniformly over integer frames in the given bounds. The hand moves over 72 control steps. [Event logic](roboram_benchmark/robomemarena_delta/events.py) handles approaching grasps and container closures.

Arena requires the final placement checks to hold together for five frames with the gripper open and no active shift. Earlier checks alone cannot preserve credit for an item that has been removed. Task 5 requires the drawer sequence in order and both candidate drawers closed at the end. Task 22 requires two pours, the final microwave close and at least 30 control steps of monitoring after the second pour. A third pour fails the episode.

**Denominators.** Every completed unshifted rollout counts. Shifted runs use the first eligible attempts in seed order, independently for each model and variant. RMBench requires event endpoints in the trace and more than 2 cm of horizontal displacement. Arena follows its runner's `staged` flag at hand start. Attempts without the required event are listed separately. A policy that rarely reaches an event can exhaust the seed budget. Compare reported coverage as well as success. Accepted subsets can differ between models. A matched-seed comparison requires their intersection. The two Swap Blocks forward variants start from the same roster and contribute 25 eligible rollouts apiece at the default quota.

## Scoring

| Metric | Numerator | Denominator |
|---|---|---|
| TSR | Task successes | Counted episodes for the condition |
| BSR | Backward successes without a ghost action | Counted backward episodes |
| FSR | Forward successes without a ghost action | Counted forward episodes |

A ghost action is an empty closing near a shifted item's former location after the shift starts and before success. The paper gives a 5 cm rule. The [scorers](roboram_benchmark/scoring.py) preserve each simulator's original operational test.

- RMBench checks both arms in the horizontal plane. The hand must have displaced the item by more than 5 cm. A closing within 5 cm of its former position with no object within 5 cm is a ghost unless the gripper later releases a nearby object carried over 5 cm.
- Arena checks horizontal distance to the former location (at most 5 cm), then 3-D object proximity (under 5 cm). Its reference implementation exempts a grasp when a nearby logged object moves over 2 cm during closure. Proximity alone does not exempt the closing.

The summary gives equal weight to each task when all requested cells are complete. No-shift and shifted TSR are separate. Trace times are action indices for RMBench and 10 Hz frame indices for Arena. These metrics describe behavior. A failed rollout by itself cannot distinguish a policy memory error from a missing manipulation skill.

## Comparability

Both simulation suites use **`roboram-benchmark` 0.3.0**. For each task and condition, report the number of attempted and counted episodes. For paired comparisons, use only seeds counted for both policies.

To reproduce a paper result, match the camera preprocessing, action controller and number of actions executed per policy call. RMBench-Δ uses JPEG quality 95 for all camera views, including tracker inputs, and absolute joint targets. RoboMemArena-Δ uses native OSC deltas. Some paper runs used different image compression or controllers, which can change the trajectory even with the same seed.
