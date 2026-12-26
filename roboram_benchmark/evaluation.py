"""Ordered, resumable evaluation with one immutable run definition per directory."""

from collections import defaultdict
from dataclasses import asdict
from statistics import mean

from .protocol import RMBENCH, cells, default_episodes
from .scoring import score
from .storage import FORMAT, Traces, digest, read_manifest, settings, write_json


def plan(suite, task, condition, episodes, attempts, policy, options, model_id):
    if episodes is None:
        episodes = default_episodes(suite, condition)
    selected = list(cells(suite, task, condition, episodes))
    if not model_id.strip():
        raise ValueError("A nonempty model ID is required.")
    if attempts < max(c.quota for c in selected) or (suite == RMBENCH and attempts > 100):
        raise ValueError(
            "Attempts must cover the requested quota and fit the 100-seed RMBench roster."
        )
    manifest = dict(
        format=FORMAT,
        suite=suite,
        task=task,
        condition=condition,
        episodes=episodes,
        attempts=attempts,
        policy=policy,
        model_id=model_id,
        config_sha256=digest(options),
    )
    # Do not resume a shifted panel with a different hand trajectory.
    if suite == RMBENCH and condition != "unshifted":
        manifest["hand_motion_revision"] = 2
    return manifest


def prepare(out, manifest, *, validate_only=False):
    """Check early, then commit the run only after the policy and simulator load."""
    path = out / "run.json"
    if path.exists():
        previous = read_manifest(out)
        attempts = manifest["attempts"]
        if (
            attempts < previous["attempts"]
            or dict(settings(previous), attempts=attempts) != manifest
        ):
            raise ValueError("Run settings or model changed. Choose a different output directory.")
        if previous["attempts"] == attempts:
            return previous
        # Keep the original manifest and identifiers for existing trace files.
        manifest = dict(previous, attempts=attempts)
    elif out.exists() and any(out.iterdir()):
        raise ValueError("Output directory is nonempty and has no run.json.")
    if not validate_only:
        write_json(path, manifest)
    return manifest


def evaluate(out, run_episode=None, *, requested=None):
    """Rescore saved traces, or commit a new run only after its first episode returns."""
    manifest = (
        read_manifest(out) if requested is None else prepare(out, requested, validate_only=True)
    )
    selected = cells(
        settings(manifest)["suite"], manifest["task"], manifest["condition"], manifest["episodes"]
    )
    traces = Traces(manifest)
    groups = defaultdict(list)
    for cell in selected:
        results = []
        counted = 0
        for seed in cell.seeds(manifest["attempts"]):
            if counted == cell.quota:
                break
            path = out / cell.key / f"{seed}.json"
            saved = path.exists()
            if saved:
                record = traces.read(path, cell, seed)
            elif run_episode is None:
                break
            else:
                print(
                    f"Running {cell.key}, seed {seed} ({counted}/{cell.quota} counted)", flush=True
                )
                record = run_episode(cell, seed)

            try:
                outcome = score(cell, record)
            except (KeyError, IndexError, AttributeError, TypeError, ValueError) as exc:
                raise ValueError(f"Invalid episode record at {path}: {exc}") from exc
            if not saved:
                if requested is not None:
                    # The first episode can still fail during lazy renderer initialization.
                    prepare(out, requested)
                    requested = None
                traces.write(path, cell, seed, record)
            counted += int(outcome.excluded is None)
            results.append(dict(seed=seed, **asdict(outcome)))
        groups[(cell.task, cell.condition)].append(
            dict(variant=cell.variant, quota=cell.quota, counted=counted, attempts=results)
        )
    if requested is not None:
        prepare(out, requested)
    return summarize(manifest, groups)


def summarize(manifest, groups):
    rows = []
    for (task, condition), parts in groups.items():
        valid = [r for part in parts for r in part["attempts"] if r["excluded"] is None]
        successes = [r for r in valid if r["success_step"] is not None]
        clean = sum(r["ghost_step"] is None for r in successes)
        n = len(valid)
        metrics = {"TSR": len(successes) / n if n else None}
        if condition != "unshifted":
            metrics["BSR" if condition == "backward" else "FSR"] = clean / n if n else None
        rows.append(
            dict(
                task=task,
                condition=condition,
                complete=all(p["counted"] == p["quota"] for p in parts),
                counted=n,
                successes=len(successes),
                clean_successes=clean,
                metrics=metrics,
                parts=parts,
            )
        )
    complete = all(row["complete"] for row in rows)
    averages = {}
    if complete:
        for condition in sorted({r["condition"] for r in rows}):
            group = [r["metrics"] for r in rows if r["condition"] == condition]
            averages[condition] = {metric: mean(m[metric] for m in group) for metric in group[0]}
    return dict(run=manifest, complete=complete, results=rows, task_means=averages)
