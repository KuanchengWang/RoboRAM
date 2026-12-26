"""Keep the public guides in sync with the installed evaluator."""

import csv
import re
import shlex
from pathlib import Path

from roboram_benchmark.cli import parser
from roboram_benchmark.protocol import SUITES, cells

ROOT = Path(__file__).resolve().parents[1]


def test_one_published_protocol():
    project = (ROOT / "pyproject.toml").read_text()
    version = re.search(r'^version = "([^"]+)"', project, re.MULTILINE).group(1)
    section = (ROOT / "PROTOCOL.md").read_text().split("## Comparability", 1)[1]
    assert set(re.findall(r"\b\d+\.\d+\.\d+\b", section)) == {version}


def test_documented_tasks():
    readme = (ROOT / "README.md").read_text()
    section = readme.split('<a name="tasks">', 1)[1].split("\n<a name=", 1)[0]
    documented = re.findall(r"^\| `(\w+)` \|", section, re.MULTILINE)
    assert sorted(documented) == sorted(task for tasks in SUITES.values() for task in tasks)


def documented_commands():
    """Extract CLI arguments without executing any shell code in the guides."""
    for guide in ("README.md", "setup/README.md"):
        text = (ROOT / guide).read_text().replace("\\\n", " ")
        for block in re.findall(r"```bash\n(.*?)```", text, re.DOTALL):
            for line in block.splitlines():
                words = shlex.split(line)
                if "roboram-benchmark" in words:
                    yield words[words.index("roboram-benchmark") + 1 :]


def test_documented_commands():
    cli = parser()
    examples = set()
    for command in documented_commands():
        args = cli.parse_args(command)
        if args.command in ("check", "smoke", "run"):
            condition = getattr(args, "condition", "unshifted")
            episodes = getattr(args, "episodes", 2)
            assert list(cells(args.suite, args.task or "all", condition, episodes))
            examples.add((args.suite, args.command))
    assert examples == {(s, cmd) for s in SUITES for cmd in ("check", "smoke", "run")}


def test_documented_full_runs_use_standard_counts():
    cli = parser()
    totals = {}
    for command in documented_commands():
        args = cli.parse_args(command)
        if args.command == "run" and args.task == args.condition == "all":
            selected = list(cells(args.suite, episodes=args.episodes))
            assert args.attempts >= max(c.quota for c in selected)
            totals[args.suite] = sum(c.quota for c in selected)
    assert totals == {"rmbench-delta": 1000, "robomemarena-delta": 1200}


def test_rollout_index_covers_each_shift_variant_once():
    with (ROOT / "docs/rollouts.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    expected = [(c.suite, c.task, c.variant) for suite in SUITES for c in cells(suite)]
    actual = [(r["suite"], r["task"], r["variant"]) for r in rows]
    assert sorted(actual) == sorted(expected)
    assert len({r["video_url"] for r in rows}) == len(rows)
