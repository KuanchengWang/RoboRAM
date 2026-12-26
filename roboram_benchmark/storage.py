"""Run manifests, trace identity checks and atomic JSON writes."""

import hashlib
import json
import os
import warnings
from contextlib import contextmanager, suppress
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from .protocol import CONDITIONS, RMBENCH, ROBOMEMARENA

FORMAT = 2
_SUITE_ALIASES = {"rmbench": RMBENCH, "robomemarena": ROBOMEMARENA}


def policy_name(entrypoint):
    """Resolve only the exact built-in names stored in archived runs."""
    if entrypoint in {"roboram.hold:Hold", "delta_bench.hold:Hold"}:
        return "roboram_benchmark.hold:Hold"
    return entrypoint


def digest(settings):
    data = json.dumps(settings, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


@contextmanager
def output_lock(out, *, create=False):
    """Serialize CLI writers on Linux without leaving stale lock files after crashes."""
    if os.name != "posix":
        yield
        return

    import fcntl

    created = False
    if create:
        try:
            out.mkdir(parents=True)
            created = True
        except FileExistsError:
            pass
    fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(f"Another evaluation or scorer is using {out}") from exc
        try:
            yield
        finally:
            # Remove only an empty directory we created for a failed startup.
            if created:
                with suppress(OSError):
                    out.rmdir()
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def write_json(path, obj):
    """Publish a complete file, leaving the previous contents intact on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
            pending = Path(tmp.name)
            json.dump(obj, tmp, allow_nan=False, separators=(",", ":"))
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def read_json(path):
    def reject_constant(value):
        raise ValueError(f"Nonfinite number {value} in {path}")

    try:
        return json.loads(path.read_text(), parse_constant=reject_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc


def read_manifest(out):
    path = out / "run.json"
    saved = read_json(path)
    if (
        not isinstance(saved, dict)
        or type(saved.get("format")) is not int
        or saved["format"] not in (1, FORMAT)
    ):
        raise ValueError(f"Unknown run.json format in {path}")
    for key in ("suite", "task", "condition", "policy", "model_id", "config_sha256"):
        if not isinstance(saved.get(key), str):
            raise ValueError(f"Missing or invalid {key} in {path}")
    if type(saved.get("attempts")) is not int or saved["attempts"] <= 0:
        raise ValueError(f"Missing or invalid attempts in {path}")
    # Uniform runs store a single count. Mixed runs pin each condition's quota.
    episodes = saved.get("episodes")
    if isinstance(episodes, dict):
        if saved["condition"] != "all" or set(episodes) != set(CONDITIONS):
            raise ValueError(f"Invalid episode conditions in {path}")
        counts = episodes.values()
    else:
        counts = [episodes]
    if any(type(n) is not int or n <= 0 for n in counts):
        raise ValueError(f"Missing or invalid episodes in {path}")
    return saved


def settings(manifest):
    """Compare runs using current names without changing saved identifiers."""
    if manifest["format"] == 1:
        suite = manifest["suite"]
        return dict(
            manifest,
            format=FORMAT,
            suite=_SUITE_ALIASES.get(suite, suite),
            policy=policy_name(manifest["policy"]),
        )
    return manifest


class Traces:
    """Bind every attempt to its original manifest, task, variant and seed."""

    def __init__(self, manifest):
        # Increasing the replacement budget keeps every existing attempt valid.
        self.run_id = digest({k: v for k, v in manifest.items() if k != "attempts"})
        self.suite = manifest["suite"]
        self.allow_unbound = manifest["format"] == 1
        self.warned = False

    def identity(self, cell, seed):
        return dict(cell=dict(asdict(cell), suite=self.suite), seed=seed, run_id=self.run_id)

    def read(self, path, cell, seed):
        packet = read_json(path)
        if not isinstance(packet, dict) or not isinstance(packet.get("record"), dict):
            raise ValueError(f"Missing or invalid record in {path}")
        identity = self.identity(cell, seed)
        saved = packet.get("identity")
        if self.allow_unbound and isinstance(saved, dict) and "run_id" not in saved:
            del identity["run_id"]
            if not self.warned:
                warnings.warn(
                    "This run contains legacy traces without run IDs. Verify their source before reporting.",
                    stacklevel=2,
                )
                self.warned = True
        if saved != identity:
            raise ValueError(f"Trace identity mismatch in {path}")
        return packet["record"]

    def write(self, path, cell, seed, record):
        write_json(path, dict(identity=self.identity(cell, seed), record=record))
