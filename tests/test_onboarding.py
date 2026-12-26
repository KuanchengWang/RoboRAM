import sys
from pathlib import Path

import pytest

from roboram_benchmark import cli, doctor
from roboram_benchmark.protocol import RMBENCH, ROBOMEMARENA


@pytest.mark.parametrize(
    "suite,policy",
    [
        (RMBENCH, "WristSweep"),
        (ROBOMEMARENA, "Reach"),
    ],
)
def test_examples(suite, policy):
    assert (
        cli.main(
            ["check", suite, "--task", "all", "--policy", f"roboram_benchmark.examples:{policy}"]
        )
        == 0
    )


def test_cli_imports_local_adapter_and_restores_search_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p and Path(p).resolve() != tmp_path])
    original = sys.path[:]
    (tmp_path / "local_submission.py").write_text(
        "from roboram_benchmark.hold import Hold as MyPolicy\n"
    )
    try:
        assert cli.main(["check", RMBENCH, "--policy", "local_submission:MyPolicy"]) == 0
        assert sys.path == original
    finally:
        sys.modules.pop("local_submission", None)


def test_invalid_start_does_not_claim_output(tmp_path, monkeypatch):
    monkeypatch.delenv("RMB_ROOT", raising=False)
    out = tmp_path / "results"
    command = [
        "run",
        RMBENCH,
        "--out",
        str(out),
        "--task",
        "put_back_block",
        "--model-id",
        "test",
        "--policy",
        "roboram_benchmark.hold:Hold",
    ]
    for args in (
        command,
        command + ["--root", str(tmp_path)],
        command[:-1] + ["missing_module:Adapter", "--root", str(tmp_path)],
    ):
        with pytest.raises(SystemExit) as err:
            cli.main(args)
        assert err.value.code == 2
        assert not out.exists()


def test_doctor_missing_packages_and_root(tmp_path, monkeypatch, capsys):
    def missing(name):
        raise doctor.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(doctor.metadata, "version", missing)
    assert cli.main(["doctor", ROBOMEMARENA, "--root", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert "mujoco" in output and "missing BDDL" in output and "install_robomemarena.sh" in output


@pytest.mark.parametrize("suite", [RMBENCH, ROBOMEMARENA])
def test_doctor_finds_missing_assets(tmp_path, monkeypatch, suite, capsys):
    monkeypatch.setattr(doctor, "check_packages", lambda _: [])
    monkeypatch.delenv("RMB_ROOT", raising=False)
    monkeypatch.delenv("RMA_ROOT", raising=False)
    monkeypatch.setenv(doctor.REVISIONS[suite]["env"], str(tmp_path))
    for name in doctor.files(suite):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(tmp_path / "assets") + "\neval_video_log: false")
    if suite == RMBENCH:
        (tmp_path / "envs/_base_task.py").write_text('set_ray_tracing_denoiser("optix")')
        (tmp_path / "envs/robot").mkdir()
        (tmp_path / "envs/robot/planner.py").write_text("use_cuda_graph=False")
        shim = tmp_path / "sync.so"
        monkeypatch.setenv("RMB_SYNC", str(shim))
        shim.touch()
        assert cli.main(["doctor"]) == 1
        assert "empty synchronization library" in capsys.readouterr().out
        shim.write_bytes(b"fixture")
    else:
        base = tmp_path / "evaluation_benchmark/bddl"
        base.mkdir()
        for task in doctor.ARENA:
            (base / f"{task}_fixture.bddl").write_text("task")
    assert cli.main(["doctor"]) == 0
    target = tmp_path / list(doctor.files(suite))[-1]
    target.unlink()
    assert cli.main(["doctor"]) == 1
    assert target.name in capsys.readouterr().out


def test_lazy_scene_failure_then_retry(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    out = tmp_path / "experiment"
    cmd = [
        "run",
        RMBENCH,
        "--task",
        "put_back_block",
        "--condition",
        "unshifted",
        "--episodes",
        "1",
        "--out",
        str(out),
        "--policy",
        "roboram_benchmark.hold:Hold",
        "--model-id",
    ]

    def broken(*args):
        raise RuntimeError("renderer unavailable")

    runner = SimpleNamespace(run=broken)
    monkeypatch.setattr(cli, "simulator", lambda _: nullcontext(runner))
    with pytest.raises(RuntimeError, match="renderer"):
        cli.main([*cmd, "A"])
    assert not out.exists()
    runner.run = lambda *_: {"success_at": None, "trace": [{"t": 1}], "events": []}
    assert cli.main([*cmd, "B"]) == 0
    assert (out / "run.json").is_file()


@pytest.mark.parametrize("policy", ["roboram.hold:Hold", "delta_bench.hold:Hold"])
def test_hold_alias_still_loads(policy):
    assert cli.main(["check", ROBOMEMARENA, "--policy", policy]) == 0


def test_check_explains_invalid_config(tmp_path, capsys):
    config = tmp_path / "bad.json"
    config.write_text("{")
    with pytest.raises(SystemExit) as error:
        cli.main(["check", RMBENCH, "--config", str(config), "--policy", "model:Adapter"])
    assert error.value.code == 2
    assert str(config) in capsys.readouterr().err


def test_check_rejects_nonfinite_json(tmp_path, capsys):
    config = tmp_path / "config.json"
    config.write_text('{"threshold": NaN}')
    with pytest.raises(SystemExit) as error:
        cli.main(["check", RMBENCH, "--config", str(config), "--policy", "model:Adapter"])
    assert error.value.code == 2
    assert "Nonfinite" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != "linux", reason="Linux directory locks")
def test_concurrent_cli_writers_are_rejected(tmp_path, capsys):
    from roboram_benchmark.storage import output_lock

    command = [
        "run",
        RMBENCH,
        "--out",
        str(tmp_path),
        "--policy",
        "model:Adapter",
        "--model-id",
        "x",
    ]
    with output_lock(tmp_path):
        for args in (command, ["score", str(tmp_path)]):
            with pytest.raises(SystemExit) as error:
                cli.main(args)
            assert error.value.code == 2
            assert "Another evaluation" in capsys.readouterr().err
    with output_lock(tmp_path):
        assert list(tmp_path.iterdir()) == []
