"""Check a RoboRAM Pages checkout against the benchmark's rollout index."""

import argparse
import csv
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://kuanchengwang.github.io/RoboRAM/"


def gallery(index):
    with index.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            yield (row["suite"], row["task"], row["variant"]), row["video_url"]


def simulations(data):
    for group, suite in (("rmbench", "rmbench-delta"), ("rma", "robomemarena-delta")):
        for task in data[group]:
            task_id = task["id"]
            if group == "rma":
                task_id = str(int(task_id.removeprefix("task")))
            variants = {"unperturbed": "unshifted"}
            if task_id == "swap_blocks":
                variants.update(forward="forward_first", forward2="forward_second")
            for clip in task["vids"]:
                yield (suite, task_id, variants.get(clip["c"], clip["c"])), clip


def check_site(site):
    def read(name):
        return json.loads((site / "static/data" / name).read_text(encoding="utf-8"))

    expected = dict(gallery(ROOT / "docs/rollouts.csv"))
    clips = []
    for key, clip in simulations(read("sim.json")):
        if expected.pop(key, None) != BASE + clip["v"]:
            raise ValueError(f"Unexpected or mismatched simulation clip: {key} {clip['v']}")
        clips.append(clip)
    if expected:
        raise ValueError(f"Missing simulation clips: {sorted(expected)}")
    simulation_count = len(clips)
    for task in read("real.json")["clips"].values():
        for method in task.values():
            for trials in method.values():
                clips.extend(trials)

    # In CI, Git lists the media in its index without downloading the video library.
    paths = subprocess.check_output(["git", "ls-files", "-t", "-z"], cwd=site).decode()
    tracked = {entry[2:]: entry[0] for entry in paths.split("\0") if entry}
    required = {".nojekyll", "index.html", "static/data/real.json", "static/data/sim.json"}
    for clip in clips:
        required.update([clip["v"], clip["p"]])
    for name in sorted(required):
        if name not in tracked:
            raise ValueError(f"Untracked website file: {name}")
        if tracked[name] == "S":  # Intentionally absent in a sparse checkout.
            continue
        path = site / name
        if not path.is_file() or (name != ".nojekyll" and path.stat().st_size == 0):
            raise ValueError(f"Missing or empty website file: {name}")
    print(f"Checked {simulation_count} simulation and {len(clips) - simulation_count} real clips.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="root of the gh-pages checkout")
    args = parser.parse_args()
    try:
        check_site(args.site)
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
