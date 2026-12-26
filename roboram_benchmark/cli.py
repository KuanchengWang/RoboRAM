"""Evaluate policies on RMBench-Δ and RoboMemArena-Δ."""

import argparse
import os
from contextlib import contextmanager
from functools import partial
from importlib import import_module
from pathlib import Path

import numpy as np

from .evaluation import evaluate, plan, prepare
from .policy import Controller, Observation, load_policy, local_adapter
from .protocol import CONDITIONS, REVISIONS, RMBENCH, SUITES, cells
from .storage import output_lock, policy_name, read_json, write_json


def parser():
    cli = argparse.ArgumentParser(prog="roboram-benchmark", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show tasks, action dimensions and conditions")
    doctor = sub.add_parser("doctor", help="diagnose simulator packages and assets without a GPU")
    doctor.add_argument("suite", choices=SUITES, nargs="?", help="default: configured suites")
    doctor.add_argument("--root", type=Path, help="checkout for the selected suite")
    sub.add_parser("score", help="rescore saved traces without any simulator").add_argument(
        "out", type=Path
    )
    for command, description in [
        ("check", "test your adapter with synthetic inputs"),
        ("smoke", "try short rendered rollouts without scoring"),
        ("run", "evaluate the ordered seed roster and save traces"),
    ]:
        p = sub.add_parser(command, help=description)
        p.add_argument("suite", choices=SUITES)
        p.add_argument(
            "--task",
            default="all" if command == "run" else None,
            help="task name or Arena number (default all)"
            if command == "run"
            else "task name, Arena number or all (default first)",
        )
        p.add_argument("--policy", required=True, help="importable module:factory")
        p.add_argument("--config", type=Path, help="JSON keyword arguments for the factory")
        if command != "check":
            p.add_argument(
                "--root", type=Path, help="base benchmark checkout (or RMB_ROOT / RMA_ROOT)"
            )
            p.add_argument(
                "--condition",
                choices=(*CONDITIONS, "all") if command == "run" else CONDITIONS,
                default="all" if command == "run" else "unshifted",
            )
        if command == "smoke":
            p.add_argument("--steps", type=int, default=16)
        if command == "run":
            p.add_argument(
                "--model-id",
                required=True,
                help="unique model and checkpoint revision for resume checks",
            )
            p.add_argument("--out", type=Path, required=True)
            p.add_argument(
                "--episodes",
                type=int,
                help="override the counted episodes per task and condition "
                "(default: 100 for unshifted RMBench, 50 otherwise)",
            )
            p.add_argument(
                "--attempts",
                type=int,
                default=100,
                help="seed budget per variant, including replacements",
            )
    return cli


def simulator(args):
    variable = REVISIONS[args.suite]["env"]
    root = args.root or os.environ.get(variable)
    if not root:
        raise ValueError(f"Set {variable} or pass --root with the base benchmark checkout.")
    module = args.suite.replace("-", "_")
    runner = import_module(f".{module}.runner", __package__)
    return runner.backend(Path(root).expanduser().resolve())


def check(policy, cell):
    dual = cell.suite == RMBENCH
    cameras = ("head", "left", "right") if dual else ("agentview", "wrist")
    shape = (240, 320, 3) if dual else (480, 640, 3)
    state = np.zeros(14 if dual else 8)
    if dual:
        state[[6, 13]] = 1
    ctrl = Controller(policy, cell.suite, cell.task, "Synthetic input for an interface check", 0)

    def sample(step):
        images = {k: np.zeros(shape, dtype=np.uint8) for k in cameras}
        return Observation(images, state.copy(), step)

    for step in range(2):
        ctrl.next_action(lambda step=step: sample(step))
    print(
        f"Adapter OK for {cell.suite}/{cell.task} ({ctrl.dimension} action values, synthetic inputs)"
    )


def report(out, summary):
    write_json(out / "summary.json", summary)
    for row in summary["results"]:
        rates = " ".join(
            f"{k}={v:.1%}" if v is not None else f"{k}=N/A" for k, v in row["metrics"].items()
        )
        status = "complete" if row["complete"] else "INCOMPLETE"
        target = sum(part["quota"] for part in row["parts"])
        print(
            row["task"],
            row["condition"],
            status,
            f"{row['counted']}/{target}",
            rates,
        )
    for shift, rates in summary["task_means"].items():
        print("Task mean", shift, " ".join(f"{k}={v:.1%}" for k, v in rates.items()))
    return 0 if summary["complete"] else 2


def trial_cells(args):
    """A smoke test tries each shift variant once, including both Swap Blocks variants."""
    task = args.task or SUITES[args.suite][0]
    condition = getattr(args, "condition", "unshifted")
    selected = list(cells(args.suite, task, condition, episodes=2))
    if args.command == "smoke":
        limit = min(cell.limit for cell in selected)
        if not 2 <= args.steps <= limit:
            raise ValueError(f"--steps must be between 2 and {limit}")
    return selected


@contextmanager
def backend_for(args, entrypoint, options):
    # Validate the checkout setting first. Load relative checkpoint paths
    # before RMBench enters its own working directory.
    context = simulator(args)
    policy = load_policy(entrypoint, options)
    with context as backend:
        yield policy, backend


def run(args, entrypoint, options):
    manifest = plan(
        args.suite,
        args.task,
        args.condition,
        args.episodes,
        args.attempts,
        entrypoint,
        options,
        args.model_id,
    )
    out = args.out.resolve()
    with output_lock(out, create=True):
        prepare(out, manifest, validate_only=True)
        with backend_for(args, entrypoint, options) as (policy, backend):
            summary = evaluate(out, partial(backend.run, policy), requested=manifest)
        return report(out, summary)


def execute(args):
    entrypoint = policy_name(args.policy)
    options = read_json(args.config) if args.config else {}
    if not isinstance(options, dict):
        raise ValueError("--config must be a JSON object")

    with local_adapter(entrypoint):
        if args.command == "run":
            return run(args, entrypoint, options)

        selected = trial_cells(args)
        if args.command == "check":
            policy = load_policy(entrypoint, options)
            for cell in selected:
                check(policy, cell)
            return 0

        with backend_for(args, entrypoint, options) as (policy, backend):
            for cell in selected:
                record = backend.run(policy, cell, cell.seeds(1)[0], args.steps)
                print(
                    f"Smoke check finished for {cell.key} "
                    f"({len(record['trace'])} trace frames, unscored)"
                )
        return 0


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    if args.command == "doctor":
        from .doctor import doctor

        if args.root and not args.suite:
            cli.error("Choose a suite with --root")
        return doctor(args.suite, args.root)
    if args.command == "list":
        for suite, tasks in SUITES.items():
            print(suite, "(14-D qpos)" if suite == RMBENCH else "(7-D OSC)", ", ".join(tasks))
        print("Conditions", ", ".join(CONDITIONS))
        return 0
    try:
        if args.command == "score":
            with output_lock(args.out):
                return report(args.out, evaluate(args.out))
        return execute(args)
    except (ValueError, OSError, ImportError) as exc:
        cli.error(str(exc))
