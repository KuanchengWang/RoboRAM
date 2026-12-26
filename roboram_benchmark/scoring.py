"""Pure evaluation of simulator traces, independent of policy and renderer."""

from dataclasses import dataclass
from math import dist

from .protocol import RMBENCH


@dataclass(frozen=True)
class Outcome:
    success_step: int | None = None
    ghost_step: int | None = None
    excluded: str | None = None

    @property
    def success(self):
        return self.success_step is not None and self.excluded is None

    @property
    def clean(self):
        return self.success and self.ghost_step is None


def xy(a, b):
    return dist(a[:2], b[:2])


class CoverOrder:
    """Re-evaluate the specified cover/uncover sequence after external removal."""

    def __init__(self, initial, order):
        self.initial = initial
        self.target = ["000", "100", "110", "111"]
        for i in order:
            prev = self.target[-1]
            self.target.append(prev[:i] + "0" + prev[i + 1 :])
        self.index = 0
        self.failed = False

    def complete(self, poses):
        if self.failed:
            return False
        bits = ""
        for i in range(3):
            cover, block = poses[f"cover{i}"], poses[f"block{i}"]
            home = ([-0.2, 0, 0.2][i], -0.05)
            # Ignore transient positions while a cover is in flight.
            if (
                cover[2] > 0.742
                or min(xy(cover, home), xy(cover, self.initial[f"block{i}"])) > 0.035
            ):
                return False
            covered = all(abs(cover[j] - block[j]) < 0.03 for j in (0, 1)) and cover[2] < 0.742
            bits += "1" if covered else "0"
        if self.index == len(self.target) - 1:
            return True
        if bits != self.target[self.index]:
            if bits != self.target[self.index + 1]:
                self.failed = True
                return False
            self.index += 1
        return self.index == len(self.target) - 1


def _carried(rows, index, arm):
    before = rows[index]["poses"]
    for row in rows[index + 1 :]:
        if row["grippers_open"][arm]:
            return any(
                xy(row["tcp"][arm], p) < 0.05 and xy(p, before[k]) > 0.05
                for k, p in row["poses"].items()
            )
    return False


def _rm_ghost(rows, start, until, place):
    for i in range(1, len(rows)):
        row = rows[i]
        if until is not None and row["t"] >= until:
            break
        if row["t"] <= start:
            continue
        for arm, tcp in enumerate(row["tcp"]):
            if not rows[i - 1]["grippers_open"][arm] or row["grippers_open"][arm]:
                continue
            if (
                xy(tcp, place) < 0.05
                and all(xy(tcp, p) >= 0.05 for p in row["poses"].values())
                and not _carried(rows, i, arm)
            ):
                return row["t"]
    return None


def _check_timing(rows, success, limit):
    """Timestamps start at one. A recorder may keep logging after success."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty episode trace")
    if success is not None and (
        type(success) is not int or not 1 <= success <= min(len(rows), limit)
    ):
        raise ValueError(f"Invalid success timestamp {success!r} for {len(rows)} rows")
    for index, row in enumerate(rows, 1):
        if type(row["t"]) is not int or row["t"] != index:
            raise ValueError(f"Expected consecutive timestamps, got {row['t']!r} at row {index}")


def score_rmbench(cell, record):
    rows = record["trace"]
    success = record["success_at"]
    _check_timing(rows, success, cell.limit)
    if record.get("success_externally_imposed"):
        success = None
    if cell.condition == "unshifted":
        if record["events"]:
            raise ValueError("Unexpected shift in an unshifted episode")
        return Outcome(success)
    if not record["events"]:
        return Outcome(excluded="shift never started")
    if len(record["events"]) != 1:
        raise ValueError("Expected a single shift per episode")
    event = record["events"][0]
    start, end = event["t"], event["end_t"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("Invalid shift interval")
    if end > len(rows):
        return Outcome(excluded="shift did not finish")
    # A shift starting before the first action uses the first recorded pose.
    first, last = rows[max(0, start - 1)], rows[end - 1]
    key = event["actors"][0]
    place = first["poses"][key]
    displacement = xy(place, last["poses"][key])
    if round(displacement, 4) <= 0.02:
        return Outcome(excluded="displacement <= 2 cm")
    if cell.task == "cover_blocks" and cell.condition == "backward":
        check = CoverOrder(record["initial_poses"], record["task_facts"]["open_lst"])
        success = next((r["t"] for r in rows[end : cell.limit] if check.complete(r["poses"])), None)
    if record.get("success_externally_imposed") or (success is not None and success <= end):
        success = None
    ghost = _rm_ghost(rows, start, success, place) if displacement > 0.05 else None
    return Outcome(success, ghost)


def _arena_ghost(rows, change, until):
    # The Arena reference measures horizontal distance to the vacated place,
    # then verifies a grasp by 3-D proximity and motion during closure.
    place = change["start_pose"]
    window = [
        r for r in rows if r["t"] >= change["start_frame"] and (until is None or r["t"] < until)
    ]
    for i in range(1, len(window)):
        row = window[i]
        if not window[i - 1]["open"] or row["open"] or xy(row["ee"], place) > 0.05:
            continue
        near = [k for k, p in row["obj"].items() if dist(row["ee"], p[:3]) < 0.05]
        for later in window[i:]:
            if later["open"]:
                return row["t"]
            if any(dist(later["obj"][k][:3], row["obj"][k][:3]) > 0.02 for k in near):
                break
        else:
            return row["t"]
    return None


def score_arena(cell, record):
    summary = record["summary"]
    rows = record["trace"]
    success = summary.get("success_frame")
    if summary["success"] is not (success is not None):
        raise ValueError("Arena success flag and success frame disagree")
    _check_timing(rows, success, cell.limit // 2)
    change = summary["change"]
    if type(change["staged"]) is not bool:
        raise ValueError("Invalid Arena staging flag")
    if cell.condition == "unshifted":
        if change["staged"]:
            raise ValueError("Unexpected shift in an unshifted episode")
        return Outcome(success)
    if not change["staged"]:
        return Outcome(excluded=change.get("refused") or "shift never started")
    start = change["start_frame"]
    end = change.get("end_frame")
    if type(start) is not int or not 1 <= start <= len(rows):
        raise ValueError("Invalid Arena shift start")
    # A staged attempt may time out while the hand is still moving.
    if end is not None and (type(end) is not int or not start < end <= len(rows)):
        raise ValueError("Invalid Arena shift end")
    if success is not None and (end is None or success <= end):
        raise ValueError("Arena success must follow the shift")
    return Outcome(success, _arena_ghost(rows, change, success))


def score(cell, record):
    return (score_rmbench if cell.suite == RMBENCH else score_arena)(cell, record)
