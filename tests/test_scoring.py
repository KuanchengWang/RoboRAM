import json

import pytest

from roboram_benchmark.cli import main
from roboram_benchmark.evaluation import evaluate, plan, prepare
from roboram_benchmark.protocol import RMB_SEEDS, cells
from roboram_benchmark.scoring import CoverOrder, score


def rm_trace():
    rows = [
        dict(
            t=t,
            poses={"block": [x, 0, 0]},
            grippers_open=[opened, True],
            tcp=[[0, 0, 0], [2, 2, 2]],
        )
        for t, x, opened in [
            (1, 0, True),
            (2, 0.15, True),
            (3, 0.15, False),
            (4, 0.15, True),
            (5, 0.15, True),
        ]
    ]
    return dict(success_at=5, events=[dict(t=1, end_t=2, actors=["block"])], trace=rows)


def arena_trace():
    rows = [
        dict(t=t, ee=[0, 0, 0], obj={"item": [x, 0, 0]}, open=opened)
        for t, x, opened in [(1, 0, True), (2, 0.1, False), (3, 0.1, False), (4, 0.1, True)]
    ]
    return dict(
        summary=dict(
            success_frame=4,
            success=True,
            change=dict(staged=True, start_pose=[0, 0, 0], start_frame=1, end_frame=2),
        ),
        trace=rows,
    )


def test_rm_ghost_is_success_but_not_clean():
    cell = next(cells("rmbench-delta", "put_back_block", "forward"))
    d = rm_trace()
    result = score(cell, d)
    assert result.success and not result.clean and result.ghost_step == 3
    d["trace"][3]["poses"]["block"][0] = 0
    assert score(cell, d).clean  # gripper carried the block
    d["success_externally_imposed"] = True
    assert not score(cell, d).success


def test_no_shift_or_short_motion_excluded():
    cell = next(cells("rmbench-delta", "put_back_block", "forward"))
    d = rm_trace()
    d["trace"][1]["poses"]["block"][0] = 0.02
    assert score(cell, d).excluded
    d["events"] = []
    assert score(cell, d).excluded


def test_arena_ghost_requires_no_carry():
    cell = next(cells("robomemarena-delta", "13", "backward"))
    d = arena_trace()
    assert score(cell, d).ghost_step == 2
    d["trace"][1]["obj"]["item"][0] = 0.03
    assert score(cell, d).clean
    d["summary"]["change"]["staged"] = False
    assert score(cell, d).excluded


def test_cover_sequence():
    def scene(bits):
        poses = {}
        for i, x in enumerate([-0.2, 0, 0.2]):
            poses[f"block{i}"] = [x, 0.08, 0.72]
            poses[f"cover{i}"] = [x, 0.08 if bits[i] == "1" else -0.05, 0.73]
        return poses

    for incorrect in (False, True):
        check = CoverOrder(scene("000"), [1, 0, 2])
        if incorrect:
            assert not check.complete(scene("010"))
        for bits in ("000", "100", "110", "111", "101", "001"):
            assert not check.complete(scene(bits))
        assert check.complete(scene("000")) == (not incorrect)


def test_resume_exclusions_and_rescore(tmp_path):
    manifest = plan("robomemarena-delta", "13", "backward", 2, 3, "test:model", {}, "v1")
    prepare(tmp_path, manifest)
    calls = []

    def run(cell, seed):
        calls.append(seed)
        d = arena_trace()
        if seed == 1000:
            d["summary"]["change"]["staged"] = False
        if seed == 1001 and len(calls) == 2:
            raise RuntimeError("simulator crashed")
        return d

    with pytest.raises(RuntimeError, match="crashed"):
        evaluate(tmp_path, run)
    assert not evaluate(tmp_path)["complete"]
    assert main(["score", str(tmp_path)]) == 2
    done = evaluate(tmp_path, run)
    assert calls == [1000, 1001, 1001, 1002]
    assert done["complete"] and done == evaluate(tmp_path)
    assert done["task_means"] == {"backward": {"TSR": 1.0, "BSR": 0.0}}
    assert main(["score", str(tmp_path)]) == 0
    with pytest.raises(ValueError, match="changed"):
        prepare(tmp_path, dict(manifest, model_id="v2"))
    trace = tmp_path / "13/backward/1001.json"
    trace.unlink()
    assert not evaluate(tmp_path)["complete"]  # cannot skip the missing seed
    assert json.loads((tmp_path / "summary.json").read_text()) == done


def test_incomplete_split_not_averaged(tmp_path):
    prepare(tmp_path, plan("rmbench-delta", "swap_blocks", "forward", 2, 1, "test:model", {}, "v1"))

    def run(cell, seed):
        return (
            rm_trace()
            if cell.variant == "forward_first"
            else dict(rm_trace(), success_at=None, events=[])
        )

    summary = evaluate(tmp_path, run)
    assert not summary["complete"] and not summary["task_means"]
    assert summary["results"][0]["counted"] == 1


def test_extend_attempts_without_replaying_and_preserve_misses(tmp_path):
    manifest = plan("robomemarena-delta", "12", "forward", 1, 1, "test:model", {}, "v1")
    prepare(tmp_path, manifest)
    calls = []

    def runner(cell, seed):
        calls.append(seed)
        trace = arena_trace()
        trace["summary"]["change"]["staged"] = seed != 1000
        return trace

    assert not evaluate(tmp_path, runner)["complete"]
    prepare(tmp_path, dict(manifest, attempts=2))
    result = evaluate(tmp_path, runner)
    assert result["complete"] and calls == [1000, 1001]
    assert result["results"][0]["parts"][0]["attempts"][0]["excluded"]


def test_unshifted_failure_counts(tmp_path):
    prepare(
        tmp_path, plan("rmbench-delta", "put_back_block", "unshifted", 1, 2, "test:model", {}, "v1")
    )
    result = evaluate(tmp_path, lambda cell, seed: dict(rm_trace(), success_at=None, events=[]))
    assert result["complete"]
    assert result["task_means"] == {"unshifted": {"TSR": 0.0}}


def test_cli_without_simulator(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from roboram_benchmark import cli

    def fake_episode(policy, cell, seed):
        record = arena_trace()
        if cell.condition == "unshifted":
            record["summary"]["change"] = {"staged": False}
        return record

    monkeypatch.setattr(
        cli, "simulator", lambda args: nullcontext(SimpleNamespace(run=fake_episode))
    )
    options = [
        "run",
        "robomemarena-delta",
        "--task",
        "13",
        "--episodes",
        "1",
        "--model-id",
        "fixture",
        "--policy",
        "roboram_benchmark.hold:Hold",
        "--out",
        str(tmp_path),
    ]
    assert main(options) == 0
    report = json.loads((tmp_path / "summary.json").read_text())
    assert len(report["results"]) == 3
    assert main(["score", str(tmp_path)]) == 0
    assert json.loads((tmp_path / "summary.json").read_text()) == report


def test_reject_mixed_hand_revisions_but_rescore_old_runs(tmp_path):
    current = plan("rmbench-delta", "put_back_block", "forward", 1, 1, "test:model", {}, "v1")
    old = {k: v for k, v in current.items() if k != "hand_motion_revision"}
    prepare(tmp_path, old)
    assert not evaluate(tmp_path)["complete"]
    with pytest.raises(ValueError, match="settings"):
        prepare(tmp_path, current)


@pytest.mark.parametrize(
    "suite,task,trace",
    [("rmbench", "put_back_block", rm_trace), ("robomemarena", "13", arena_trace)],
)
def test_resume_and_score_pre_rename_traces(tmp_path, suite, task, trace):
    current = plan(f"{suite}-delta", task, "forward", 2, 2, "test:model", {}, "v1")
    previous = dict(current, suite=suite, format=1)
    prepare(tmp_path, previous)
    seen = []

    def runner(cell, seed):
        assert cell.suite == current["suite"]
        seen.append(seed)
        return trace()

    # A partial run with the old suite identifier already has a first trace.
    cell = next(cells(current["suite"], task, "forward", 2))
    first, second = cell.seeds(2)
    path = tmp_path / cell.key / f"{first}.json"
    path.parent.mkdir(parents=True)
    before = json.dumps(
        {
            "identity": {"cell": dict(vars(cell), suite=suite), "seed": first},
            "record": trace(),
        }
    )
    path.write_text(before)
    with pytest.warns(UserWarning, match="legacy trace"):
        assert not evaluate(tmp_path)["complete"]
        prepare(tmp_path, current)
        result = evaluate(tmp_path, runner)
        assert seen == [second]
        assert result["complete"] and result == evaluate(tmp_path)
    assert result["run"] == previous
    assert path.read_text() == before
    assert (
        json.loads(path.with_name(f"{second}.json").read_text())["identity"]["cell"]["suite"]
        == suite
    )
    with pytest.raises(ValueError, match="changed"):
        prepare(tmp_path, dict(current, model_id="different"))


@pytest.mark.parametrize(
    "key,other",
    [("model_id", "model-B"), ("options", {"weights": "other.pt"}), ("policy", "other:Model")],
)
@pytest.mark.parametrize(
    "suite,task,record",
    [
        ("rmbench-delta", "put_back_block", rm_trace),
        ("robomemarena-delta", "13", arena_trace),
    ],
)
def test_trace_bound_to_model_and_configuration(tmp_path, key, other, suite, task, record):
    args = dict(policy="mine:Model", options={}, model_id="model-A")
    source, dest = tmp_path / "source", tmp_path / "dest"
    for folder, overrides in [(source, {}), (dest, {key: other})]:
        prepare(folder, plan(suite, task, "forward", 1, 1, **(args | overrides)))
        evaluate(folder, lambda *_: record())
    path = next((dest / task).glob("*/*.json"))
    path.write_bytes((source / path.relative_to(dest)).read_bytes())
    with pytest.raises(ValueError, match="identity mismatch"):
        evaluate(dest)
    packet = json.loads(path.read_text())
    del packet["identity"]["run_id"]
    path.write_text(json.dumps(packet))
    with pytest.raises(ValueError, match="identity mismatch"):
        evaluate(dest)


@pytest.mark.parametrize("old", ["roboram", "delta_bench"])
def test_legacy_hold_entrypoint(tmp_path, old):
    new = plan(
        "rmbench-delta",
        "put_back_block",
        "unshifted",
        1,
        1,
        "roboram_benchmark.hold:Hold",
        {},
        "demo",
    )
    legacy = dict(new, format=1, suite="rmbench", policy=f"{old}.hold:Hold")
    prepare(tmp_path, legacy)
    prepare(tmp_path, new)
    assert evaluate(tmp_path, lambda *_: dict(rm_trace(), success_at=None, events=[]))["complete"]
    assert json.loads((tmp_path / "run.json").read_text()) == legacy
    with pytest.raises(ValueError, match="changed"):
        prepare(tmp_path, dict(new, policy="someone:Hold"))


def test_score_explains_invalid_files(tmp_path, capsys):
    command = ["score", str(tmp_path)]
    manifest = plan("robomemarena-delta", "13", "unshifted", 1, 1, "model:Policy", {}, "model")
    prepare(tmp_path, manifest)
    record = arena_trace()
    record["summary"]["change"] = {"staged": False}
    evaluate(tmp_path, lambda *_: record)
    for path in (tmp_path / "13/unshifted/1000.json", tmp_path / "run.json"):
        path.write_text("{}")
        with pytest.raises(SystemExit) as error:
            main(command)
        assert error.value.code == 2
        assert str(path) in capsys.readouterr().err


def test_failed_write_preserves_saved_result(tmp_path):
    from roboram_benchmark.storage import write_json

    path = tmp_path / "summary.json"
    write_json(path, {"complete": False})
    with pytest.raises(ValueError):
        write_json(path, {"score": float("nan")})
    assert json.loads(path.read_text()) == {"complete": False}
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("step", [False, True, -1, 0, 1.5, "2", 6, 10_000])
def test_unusable_success_timestamps_are_not_wins(step):
    rm = next(cells("rmbench-delta", "put_back_block", "unshifted"))
    arena = next(cells("robomemarena-delta", "13", "unshifted"))
    with pytest.raises(ValueError, match="timestamp"):
        score(rm, dict(rm_trace(), success_at=step))
    record = arena_trace()
    record["summary"]["success_frame"] = step
    with pytest.raises(ValueError, match="timestamp"):
        score(arena, record)


def test_success_can_precede_the_last_recorded_step():
    cell = next(cells("rmbench-delta", "put_back_block", "forward"))
    assert score(cell, dict(rm_trace(), success_at=4)).success_step == 4


def test_reject_success_after_episode_budget():
    cell = next(cells("rmbench-delta", "put_back_block", "unshifted"))
    rows = [{"t": t} for t in range(1, cell.limit + 2)]
    with pytest.raises(ValueError, match="timestamp"):
        score(cell, {"trace": rows, "success_at": len(rows)})


def test_gap_cannot_hide_a_ghost_action():
    cell = next(cells("rmbench-delta", "put_back_block", "forward"))
    record = rm_trace()
    record["trace"][2]["t"] = 4
    with pytest.raises(ValueError, match="consecutive"):
        score(cell, record)


def test_arena_requires_consistent_success_after_the_hand_leaves():
    cell = next(cells("robomemarena-delta", "13", "forward"))
    record = arena_trace()
    summary = record["summary"]
    summary["success"] = False
    with pytest.raises(ValueError, match="disagree"):
        score(cell, record)
    summary["success"] = True
    summary["change"].update(start_frame=2, end_frame=3)
    for frame in (1, 2, 3):
        summary["success_frame"] = frame
        with pytest.raises(ValueError, match="follow"):
            score(cell, record)
    summary["success_frame"] = 4
    assert score(cell, record).success


def test_nested_trace_error_identifies_file_and_preserves_summary(tmp_path, capsys):
    manifest = plan("rmbench-delta", "put_back_block", "forward", 1, 1, "test:Policy", {}, "x")
    prepare(tmp_path, manifest)
    evaluate(tmp_path, lambda *_: rm_trace())
    command = ["score", str(tmp_path)]
    assert main(command) == 0
    before = (tmp_path / "summary.json").read_bytes()
    path = next(tmp_path.glob("*/*/*.json"))
    packet = json.loads(path.read_text())
    del packet["record"]["events"][0]["actors"]
    path.write_text(json.dumps(packet))
    with pytest.raises(SystemExit) as error:
        main(command)
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert str(path) in message and "actors" in message
    assert (tmp_path / "summary.json").read_bytes() == before


def test_empty_failure_cannot_fill_a_quota():
    cell = next(cells("rmbench-delta", "put_back_block", "unshifted"))
    with pytest.raises(ValueError, match="nonempty episode trace"):
        score(cell, dict(success_at=None, trace=[], events=[]))


def test_staged_episodes_cannot_count_as_unshifted():
    for suite, task, record in [
        ("rmbench-delta", "put_back_block", rm_trace()),
        ("robomemarena-delta", "13", arena_trace()),
    ]:
        with pytest.raises(ValueError, match="Unexpected shift"):
            score(next(cells(suite, task, "unshifted")), record)


def test_arena_timeout_during_shift_counts_as_a_failure():
    cell = next(cells("robomemarena-delta", "13", "forward"))
    record = arena_trace()
    summary = record["summary"]
    del summary["change"]["end_frame"]
    with pytest.raises(ValueError, match="follow"):
        score(cell, record)
    summary.update(success=False, success_frame=None)
    result = score(cell, record)
    assert result.excluded is None and not result.success


def test_rmbench_default_run_resumes_and_rescores_with_mixed_counts(tmp_path, capsys):
    args = ("rmbench-delta", "swap_blocks", "all")
    policy = ("test:Policy", {}, "one")
    run = plan(*args, None, 100, *policy)
    assert run["episodes"] == {"unshifted": 100, "forward": 50, "backward": 50}
    prepare(tmp_path, run)
    seen = []

    def episode(cell, seed):
        if cell.condition == "unshifted":
            seen.append(seed)
            return dict(rm_trace(), events=[])
        return rm_trace()

    original = evaluate(tmp_path, episode)
    assert seen == RMB_SEEDS["swap_blocks"]
    assert [r["counted"] for r in original["results"]] == [100, 50, 50]
    assert evaluate(tmp_path, episode, requested=run) == original
    assert len(seen) == 100
    assert main(["score", str(tmp_path)]) == 0
    assert json.loads((tmp_path / "summary.json").read_text()) == original
    output = capsys.readouterr().out
    assert "unshifted complete 100/100" in output
    assert "forward complete 50/50" in output
    assert "backward complete 50/50" in output
    with pytest.raises(ValueError, match="settings"):
        prepare(tmp_path, plan(*args, 50, 100, *policy))


def test_rmbench_default_unshifted_requires_full_roster():
    args = ("rmbench-delta", "put_back_block", "unshifted")
    policy = ("test:Policy", {}, "one")
    assert plan(*args, None, 100, *policy)["episodes"] == 100
    with pytest.raises(ValueError, match="Attempts"):
        plan(*args, None, 99, *policy)
    assert plan(*args, 1, 1, *policy)["episodes"] == 1


@pytest.mark.parametrize(
    "bad", [{"unshifted": 100}, {"unshifted": 100, "forward": 50, "backward": False}]
)
def test_rescore_rejects_invalid_counts(tmp_path, bad):
    run = plan("rmbench-delta", "all", "all", None, 100, "test:Policy", {}, "one")
    prepare(tmp_path, dict(run, episodes=bad))
    with pytest.raises(ValueError, match="run.json"):
        evaluate(tmp_path)
