import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from roboram_benchmark.cli import main
from roboram_benchmark.policy import Controller, Observation
from roboram_benchmark.protocol import ARENA, RMB_SEEDS, cells
from roboram_benchmark.rmbench_delta.events import Window, about_to_grasp
from roboram_benchmark.rmbench_delta.hand import Trajectory
from roboram_benchmark.robomemarena_delta.events import Stages
from roboram_benchmark.robomemarena_delta.runner import observation


def test_original_rmbench_rosters():
    # Canonical digest of the five ordered expert-accepted seed lists.
    data = json.dumps(RMB_SEEDS, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(data).hexdigest() == (
        "1ad26f3f15f58862d12ebe15e28f9c3720ef4a445271a414285eea83bddb34fa"
    )


def test_paper_cells_and_seeds():
    assert len(list(cells("rmbench-delta"))) == 16
    assert len(list(cells("robomemarena-delta"))) == 24
    assert set(ARENA) == set(["5", "11", "12", "13", "14", "21", "22", "24"])
    assert all(len(seeds) == len(set(seeds)) == 100 for seeds in RMB_SEEDS.values())
    a, b = cells("rmbench-delta", "swap_blocks", "forward")
    assert a.quota == b.quota == 25
    assert a.seeds(3) == b.seeds(3) == [100001, 100002, 100008]
    assert a.delay(100001) == 0
    assert next(cells("rmbench-delta", "put_back_block", "forward")).delay(100000) == 8
    with pytest.raises(ValueError, match="even"):
        list(cells("rmbench-delta", "swap_blocks", "forward", 3))


@pytest.mark.parametrize("suite", ["rmbench-delta", "robomemarena-delta"])
def test_example_policy(suite):
    assert main(["check", suite, "--policy", "roboram_benchmark.hold:Hold"]) == 0


@pytest.mark.parametrize(
    "bad",
    [
        np.empty((0, 7)),
        np.zeros(14),
        np.array([[np.nan] * 7]),
        np.zeros((1, 2, 7)),
        np.full(7, 1j),
        np.full(7, "1"),
        np.ones(7, dtype=bool),
    ],
)
def test_bad_chunk(bad):
    policy = SimpleNamespace(reset=lambda **kwargs: None, act=lambda obs: bad)
    c = Controller(policy, "robomemarena-delta", "13", "", 1000)
    with pytest.raises(ValueError):
        c.next_action(lambda: None)


def test_chunked_policy_with_frame_history():
    seen, decisions = [], []

    def act(obs):
        decisions.append(obs.step)
        return np.array([[1.0] * 7, [2.0] * 7])

    policy = SimpleNamespace(
        reset=lambda **kwargs: seen.clear(), act=act, observe=lambda obs: seen.append(obs.step)
    )
    c = Controller(policy, "robomemarena-delta", "13", "", 1000)
    assert [c.next_action(lambda t=t: Observation({}, np.zeros(8), t))[0] for t in range(3)] == [
        1,
        2,
        1,
    ]
    assert seen == [0, 1, 2] and decisions == [0, 2]
    c = Controller(policy, "robomemarena-delta", "13", "", 1001)
    assert c.next_action(lambda: Observation({}, np.zeros(8), 0))[0] == 1 and seen == [0]


def test_arena_observation_filters_truth_and_flips_images():
    image = np.arange(12, dtype=np.uint8).reshape(2, 2, 3)
    obs = observation(
        dict(
            robot0_eef_pos=[0, 1, 2],
            robot0_eef_quat=[0, 0, 0, 1],
            robot0_gripper_qpos=[0.02, -0.02],
            agentview_image=image,
            robot0_eye_in_hand_image=image,
            secret_object_state=1,
        ),
        15,
    )
    assert set(obs.images) == {"agentview", "wrist"}
    np.testing.assert_array_equal(obs.images["wrist"][0], image[-1])
    np.testing.assert_allclose(obs.state, [0, 1, 2, 0, 0, 0, 0.02, -0.02])


@pytest.mark.parametrize("drag", [False, True])
def test_visible_motion(drag):
    start, end = [0.0, 0.0, 0.76, 1, 0, 0, 0], [0.16, 0.0, 0.76, 1, 0, 0, 0]
    trajectory = Trajectory(start, end, drag)
    p = np.array([trajectory.at(t)[0] for t in range(trajectory.duration + 1)])
    np.testing.assert_allclose(p[[0, -1]], [start[:3], end[:3]])
    assert np.max(np.abs(np.diff(p[:, 0]))) <= 0.01001
    assert np.max(p[:, 2]) == pytest.approx(0.76 if drag else 0.82)


@pytest.mark.parametrize("drag", [False, True])
def test_hand_preserves_endpoint_quaternions(drag):
    # A float32 simulator pose can have a norm slightly different from one.
    start = np.array([0.2, -0.1, 0.76, 1.0, 0, 0, 0.00037], dtype=np.float32)
    end = np.array([0.1, -0.1, 0.76, 1.0, 0, 0, -0.00041], dtype=np.float32)
    path = Trajectory(start, end, drag)
    first_move = path.approach + path.lift
    for t in range(first_move):
        np.testing.assert_array_equal(path.at(t)[1], start[3:])
    assert path.at(first_move)[1][-1] < start[-1]
    for t in range(first_move + path.move, path.duration + 1):
        np.testing.assert_array_equal(path.at(t)[1], end[3:])


def test_approaching_versus_leaving():
    def frame(t, x):
        return dict(
            t=t,
            tcp=[[x, 0, 0.76], [1, 0, 0.76]],
            grippers_open=[True, True],
            poses={"block": [0, 0, 0.76]},
        )

    trace = [frame(i, 0.2) for i in range(1, 16)] + [frame(16, 0.12)]
    assert about_to_grasp("block", trace[-1], trace)
    trace[1]["grippers_open"][0] = False
    assert not about_to_grasp("block", trace[-1], trace)


def test_swap_first_and_second_use_different_blocks():
    origin = {"block1": [0, 0, 0.76, 1, 0, 0, 0], "block2": [0.2, 0, 0.76, 1, 0, 0, 0]}
    env = SimpleNamespace(block3_pose=[0.4, 0], get_arm_pose=lambda side: [0, 1, 1])
    row = dict(poses=origin, t=0, grippers_open=[True, True], tcp=[[0, 1, 1]] * 2)
    a, b = cells("rmbench-delta", "swap_blocks", "forward")
    assert Window(a, 100001, origin).due(env, row, [])[0] == "block1"
    window = Window(b, 100001, origin)
    assert window.due(env, row, []) is None
    row["poses"] = dict(origin, block1=[0.4, 0, 0.76, 1, 0, 0, 0])
    window.delay = 0
    key, target = window.due(env, row, [])
    assert key == "block2" and target[:2] == origin["block1"][:2]


def test_arena_end_state_is_not_a_latched_success():
    holds = [True, True]
    checks = [
        SimpleNamespace(check_fn=lambda *args, i=i: holds[i], name=f"stage_{i}") for i in range(2)
    ]
    reference = SimpleNamespace(
        _build_initial_state=lambda env: {"step_idx": 0},
        _task_specs=lambda t: checks,
        _update_state=lambda obs, state: None,
    )
    stages = Stages(None, reference, 13, {"success_stages": [0, 1]})
    stages.update(None)
    stages.update(None)
    assert len(stages.latched) == 2
    holds[0] = False
    assert not any(stages.success(True) for _ in range(6))
    holds[0] = True
    assert [stages.success(True) for _ in range(5)] == [False] * 4 + [True]


def test_extra_pour_invalidates_episode():
    check = SimpleNamespace(check_fn=lambda *a: True, name="02_Pour_Two")
    reference = SimpleNamespace(
        _build_initial_state=lambda env: {"step_idx": 0},
        _task_specs=lambda t: [check],
        _update_state=lambda obs, state: None,
        _extra_pour_check=lambda task: lambda *a: True,
    )
    stages = Stages(None, reference, 22, {"success_stages": [0]})
    stages.update(None)
    assert not stages.extra_pour
    stages.update(None)
    assert stages.extra_pour and not stages.success(True)


@pytest.mark.parametrize("task", list(ARENA))
def test_arena_metadata_matches_events(task):
    spec = ARENA[task]
    assert max(spec["success_stages"]) < len(spec["stage_objects"])
    for direction in ("forward", "backward"):
        event = spec[direction]
        assert spec["stage_objects"][event["stage"]] in spec["truth"]
        cell = next(cells("robomemarena-delta", task, direction))
        assert event["delay_min"] <= cell.delay(1000) <= event["delay_max"]
    if task == "13":
        assert next(cells("robomemarena-delta", task, "forward")).delay(1000) == 2


@pytest.mark.parametrize(
    "task", ["put_back_block", "rearrange_blocks", "blocks_ranking_try", "cover_blocks"]
)
def test_hand_selects_released_item_only_in_open_window(task):
    initial = {}
    env = SimpleNamespace(get_arm_pose=lambda side: [0, 1, 1], press_cnt=0)
    for i in range(3):
        initial[f"block{i + 1}"] = [0.2 * i, 0, 0.76, 1, 0, 0, 0]
    key = "block1"
    dest = [0.16, 0]
    if task == "blocks_ranking_try":
        env.press_cnt = 1
        dest = [0, -0.1]
    if task == "put_back_block":
        key = "block"
        initial = {key: initial["block1"]}
    if task == "cover_blocks":
        env.blocks = [[-0.2, 0.08], [0, 0.08], [0.2, 0.08]]
        key = "cover0"
        initial = {f"cover{i}": [x, -0.05, 0.73, 1, 0, 0, 0] for i, x in enumerate([-0.2, 0, 0.2])}
        dest = env.blocks[0]
    moved = {**initial, key: dest + initial[key][2:]}
    row = dict(poses=moved, t=0, grippers_open=[True, True], tcp=[[0, 1, 1]] * 2)
    cell = next(cells("rmbench-delta", task, "backward"))
    window = Window(cell, 100000, initial)
    window.delay = 0
    assert window.due(env, row, []) == (key, initial[key])
    row["grippers_open"] = [False, False]
    assert window.due(env, row, []) is None


def test_check_all_tasks(capsys):
    assert (
        main(
            [
                "check",
                "robomemarena-delta",
                "--policy",
                "roboram_benchmark.hold:Hold",
                "--task",
                "all",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.count("Adapter OK") == len(ARENA)


def test_cli_lists_both_suites(capsys):
    assert main(["list"]) == 0
    output = capsys.readouterr().out
    assert "rmbench-delta" in output and "put_back_block" in output
    assert "robomemarena-delta" in output and "13" in output


@pytest.mark.parametrize("suite", ["rmbench-delta", "robomemarena-delta"])
def test_cli_loads_the_right_runner(suite, monkeypatch, tmp_path):
    from roboram_benchmark import cli
    from roboram_benchmark.rmbench_delta import runner as dual
    from roboram_benchmark.robomemarena_delta import runner as single

    runner = dual if suite == "rmbench-delta" else single
    monkeypatch.setattr(runner, "backend", lambda root: (suite, root))
    args = cli.parser().parse_args(
        ["smoke", suite, "--policy", "roboram_benchmark.hold:Hold", "--root", str(tmp_path)]
    )
    assert cli.simulator(args) == (suite, tmp_path)


@pytest.mark.parametrize(
    ("suite", "tasks", "unshifted"),
    [("rmbench-delta", RMB_SEEDS, 100), ("robomemarena-delta", ARENA, 50)],
)
def test_full_suite_and_single_condition_use_the_same_counts(suite, tasks, unshifted):
    full = list(cells(suite))
    for task in tasks:
        for condition, expected in [("unshifted", unshifted), ("forward", 50), ("backward", 50)]:
            selected = list(cells(suite, task, condition))
            assert selected == [c for c in full if c.task == task and c.condition == condition]
            assert sum(c.quota for c in selected) == expected
