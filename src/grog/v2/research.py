"""Draft G01 development-only experiment registry and pinned input boundary.

The holdout is represented solely by its seal and interval. There is intentionally
no holdout reader, release gate, scoring or authority to run a qualified study.
"""

import json
import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from enum import StrEnum
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from grog.domain.ids import canonical_json, sha256_hex

APP_ID = 0x47524531
MAX_INT = (1 << 63) - 1
MAX_EVENT = 65_536
MAX_ATTEMPTS = 4096
PIN_NAMES = (
    "calendar", "cleaning", "contract", "costs", "environment", "lock", "policy",
    "report", "simulator", "strategy",
)


def _hash(value):
    return sha256_hex(canonical_json(value).encode("ascii"))


def input_pin(digests):
    """Preserve a one-file digest. A multi-segment set has its own versioned pin."""
    if type(digests) is not tuple or not digests:
        raise ValueError("segment digests")
    for item in digests:
        _pin(item)
    if len(set(digests)) != len(digests):
        raise ValueError("repeated segment")
    if len(digests) == 1:
        return digests[0]
    return _hash(["segment-set-v1", digests])


def _pin(value, lengths=(64,)):
    if (type(value) is not str or len(value) not in lengths
            or set(value) - set("0123456789abcdef")):
        raise ValueError("invalid provenance digest")


def _uint(value, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_INT:
        raise ValueError("invalid timestamp or integer")


def _label(value):
    if (type(value) is not str or not 1 <= len(value) <= 128
            or not value.isascii() or not value.isprintable() or value != value.strip()):
        raise ValueError("invalid research label")


@dataclass(frozen=True, slots=True)
class Window:
    """Effective half-open UTC interval after preregistered purge/embargo."""

    start: int
    end: int

    def __post_init__(self):
        _uint(self.start)
        _uint(self.end, self.start + 1)

    def check_observation(self, event_ms: int, available_ms: int):
        _uint(event_ms, self.start)
        _uint(available_ms, event_ms)
        if available_ms >= self.end:
            raise ValueError("observation outside partition")

    def check_label(self, decision_ms: int, resolved_ms: int):
        _uint(decision_ms, self.start)
        _uint(resolved_ms, decision_ms)
        if resolved_ms >= self.end:
            raise ValueError("label crosses partition boundary")


@dataclass(frozen=True, slots=True)
class Partition:
    window: Window
    digest: str

    def __post_init__(self):
        if type(self.window) is not Window:
            raise ValueError("invalid partition window")
        _pin(self.digest)


@dataclass(frozen=True, slots=True)
class Fold:
    train: Partition
    forward: Partition

    def __post_init__(self):
        if type(self.train) is not Partition or type(self.forward) is not Partition:
            raise ValueError("invalid fold")


class Phase(StrEnum):
    TRAIN = "TRAIN"
    FORWARD = "FORWARD"


@dataclass(frozen=True, slots=True)
class Plan:
    """Immutable development plan with no holdout location or access operation."""

    protocol: str
    scope: str
    calendar: str
    embargo_ms: int
    folds: tuple[Fold, ...]
    holdout: Partition
    trials: tuple[str, ...]
    profiles: tuple[str, ...]
    primary: str

    def __post_init__(self):
        for pin in (self.protocol, self.scope, self.calendar):
            _pin(pin)
        _uint(self.embargo_ms, 1)
        if (type(self.folds) is not tuple or not 1 <= len(self.folds) <= 128
                or type(self.holdout) is not Partition):
            raise ValueError("invalid development plan")
        for pins in (self.trials, self.profiles):
            if type(pins) is not tuple or not pins or len(pins) > 128:
                raise ValueError("missing preregistered trials or profiles")
            for pin in pins:
                _pin(pin)
            if tuple(sorted(set(pins))) != pins:
                raise ValueError("noncanonical preregistration")
        if self.primary not in self.trials:
            raise ValueError("primary must be registered")
        last_train = last_forward = None
        seen = {self.holdout.digest: self.holdout.window}
        for fold in self.folds:
            if type(fold) is not Fold:
                raise ValueError("invalid fold")
            train, forward = fold.train.window, fold.forward.window
            if (train.end + self.embargo_ms > forward.start
                    or forward.end + self.embargo_ms > self.holdout.window.start
                    or (last_forward is not None and forward.start < last_forward.end)
                    or (last_train is not None and (train.start <= last_train.start
                                                    or train.end <= last_train.end))):
                raise ValueError("overlap, purge or holdout violation")
            for partition in (fold.train, fold.forward):
                if partition.digest == self.holdout.digest:
                    raise ValueError("holdout digest in development")
                if (partition.digest in seen and seen[partition.digest] != partition.window):
                    raise ValueError("same bytes pinned to different intervals")
                seen[partition.digest] = partition.window
            last_train, last_forward = train, forward

    @property
    def body(self):
        return canonical_json({"schema": 1, "draft": True, "plan": asdict(self)})

    @property
    def key(self):
        return sha256_hex(self.body.encode("ascii"))

    def partition(self, phase: Phase, fold: int):
        if type(phase) is not Phase or type(fold) is not int or not 0 <= fold < len(self.folds):
            raise ValueError("development partitions only")
        selected = self.folds[fold]
        return selected.train if phase is Phase.TRAIN else selected.forward


class Evidence(StrEnum):
    SYNTHETIC = "SYNTHETIC"
    EXPLORATORY = "EXPLORATORY"


@dataclass(frozen=True, slots=True)
class Manifest:
    """One attempt; retries get new labels and may link a prior attempt."""

    plan: str
    attempt: str
    phase: Phase
    fold: int
    input_digest: str
    evidence: Evidence
    code_tree: str
    pins: tuple[tuple[str, str], ...]
    seed: int
    parent: str | None = None

    def __post_init__(self):
        _pin(self.plan)
        _label(self.attempt)
        _pin(self.input_digest)
        _pin(self.code_tree, (40, 64))
        _uint(self.fold)
        _uint(self.seed)
        if self.parent is not None:
            _pin(self.parent)
        if type(self.phase) is not Phase or type(self.evidence) is not Evidence:
            raise ValueError("development evidence only")
        if type(self.pins) is not tuple or any(type(p) is not tuple or len(p) != 2
                                               for p in self.pins):
            raise ValueError("invalid artifact pins")
        if tuple(name for name, _ in self.pins) != PIN_NAMES:
            raise ValueError("missing or unordered artifact pins")
        for _, digest in self.pins:
            _pin(digest)

    @property
    def key(self):
        return _hash(["g01-attempt-v1", asdict(self)])

    @property
    def profile(self):
        return _hash(["g01-profile-v1", self.code_tree, self.seed,
                      [p for p in self.pins if p[0] != "strategy"]])

    def check(self, plan: Plan):
        if (self.plan != plan.key or self.profile not in plan.profiles
                or dict(self.pins)["strategy"] not in plan.trials
                or dict(self.pins)["calendar"] != plan.calendar
                or self.input_digest != plan.partition(self.phase, self.fold).digest):
            raise ValueError("attempt outside pinned development plan")


class Outcome(StrEnum):
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"
    ABORTED = "ABORTED"


@dataclass(frozen=True, slots=True)
class Attempt:
    manifest: Manifest
    outcome: Outcome | None = None
    artifact: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class View:
    tip: str
    attempts: tuple[Attempt, ...]


def _decode_manifest(value):
    if type(value) is not dict:
        raise ValueError("invalid manifest body")
    data = dict(value)
    data["phase"] = Phase(data["phase"])
    data["evidence"] = Evidence(data["evidence"])
    data["pins"] = tuple(tuple(p) for p in data["pins"])
    result = Manifest(**data)
    if canonical_json(asdict(result)) != canonical_json(value):
        raise ValueError("noncanonical manifest")
    return result


@lru_cache(maxsize=512)
def _checked_manifest(plan, body):
    """Reuse immutable decoding only. Recheck history, ordering and tips on every read."""
    manifest = _decode_manifest(json.loads(body))
    manifest.check(plan)
    return manifest, manifest.key


def _apply(plan, attempts, labels, event):
    if type(event) is not list or len(event) != 2:
        raise ValueError("invalid event body")
    kind, payload = event
    if kind == "BEGIN":
        manifest, key = _checked_manifest(plan, canonical_json(payload))
        if (key in attempts or manifest.attempt in labels or len(attempts) >= MAX_ATTEMPTS
                or (manifest.parent is not None and manifest.parent not in attempts)):
            raise ValueError("duplicate, orphan or excessive research attempt")
        attempts[key] = Attempt(manifest)
        labels.add(manifest.attempt)
    elif kind == "FINISH":
        if type(payload) is not list or len(payload) != 4:
            raise ValueError("invalid terminal event")
        key, state, artifact, reason = payload
        _pin(key)
        outcome = Outcome(state)
        _pin(artifact)
        _label(reason)
        if key not in attempts or attempts[key].outcome is not None:
            raise ValueError("attempt absent or already terminal")
        attempts[key] = Attempt(attempts[key].manifest, outcome, artifact, reason)
    else:
        raise ValueError("unknown research event")


class Registry:
    """Dedicated append-only audit log; caller retains the last accepted tip independently."""

    def __init__(self, path: Path, plan: Plan):
        if path.suffix != ".grogresearch" or path.is_symlink() or type(plan) is not Plan:
            raise ValueError("dedicated research registry required")
        self.path, self.plan = path, plan

    @classmethod
    def create(cls, path: Path, plan: Plan):
        registry = cls(path, plan)
        with path.open("xb"):
            pass
        with registry._db(write=True) as db:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("PRAGMA user_version=1")
            db.execute("CREATE TABLE meta(id INTEGER PRIMARY KEY CHECK(id=1), plan, tip)")
            db.execute("INSERT INTO meta VALUES(1,?,?)", (plan.body, plan.key))
            db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, body, chain)")
        return registry

    @contextmanager
    def _db(self, *, write=False):
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError("missing or unsafe research registry")
        mode = "rw" if write else "ro"
        uri = self.path.resolve().as_uri() + f"?mode={mode}"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=0)) as db, db:
            if write:
                if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                    raise ValueError("unexpected journal mode")
                db.execute("PRAGMA synchronous=FULL")
                if db.execute("PRAGMA synchronous").fetchone() != (2,):
                    raise ValueError("durability unavailable")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def _load(self, db, expected_tip, *, predecessors=None):
        _pin(expected_tip)
        if (db.execute("PRAGMA application_id").fetchone() != (APP_ID,)
                or db.execute("PRAGMA user_version").fetchone() != (1,)):
            raise ValueError("invalid research schema")
        attempts, labels = {}, set()
        tip, count = self.plan.key, 0
        for seq, body, chain in db.execute("SELECT seq,body,chain FROM events ORDER BY seq"):
            count += 1
            if (seq != count or type(body) is not str or len(body) > MAX_EVENT
                    or count > 2 * MAX_ATTEMPTS):
                raise ValueError("invalid research history")
            try:
                event = json.loads(body)
                if canonical_json(event) != body:
                    raise ValueError("noncanonical research event")
                _apply(self.plan, attempts, labels, event)
                if predecessors is not None and event[0] == "FINISH":
                    predecessors[event[1][0]] = tip
            except (TypeError, KeyError, ValueError, RecursionError) as exc:
                raise ValueError("invalid research event") from exc
            tip = _hash([tip, seq, body])
            if chain != tip:
                raise ValueError("research chain mismatch")
        if (db.execute("SELECT plan,tip FROM meta WHERE id=1").fetchone()
                != (self.plan.body, tip) or tip != expected_tip):
            raise ValueError("research plan or independent tip mismatch")
        return attempts, labels, tip, count

    def finish_predecessors(self, expected_tip):
        """Return the verified pre-FINISH tip for each terminal attempt."""
        predecessors = {}
        with self._db() as db:
            self._load(db, expected_tip, predecessors=predecessors)
        return predecessors

    def view(self, expected_tip: str) -> View:
        with self._db() as db:
            attempts, _, tip, _ = self._load(db, expected_tip)
            return View(tip, tuple(attempts.values()))

    def _append(self, event, expected_tip):
        body = canonical_json(event)
        if len(body) > MAX_EVENT:
            raise ValueError("research event too large")
        with self._db(write=True) as db:
            attempts, labels, tip, count = self._load(db, expected_tip)
            _apply(self.plan, attempts, labels, json.loads(body))
            after = _hash([tip, count + 1, body])
            db.execute("INSERT INTO events VALUES(?,?,?)", (count + 1, body, after))
            db.execute("UPDATE meta SET tip=? WHERE id=1", (after,))
        return after

    def begin(self, manifest: Manifest, *, expected_tip: str) -> str:
        if type(manifest) is not Manifest:
            raise ValueError("invalid attempt")
        manifest.check(self.plan)
        return self._append(["BEGIN", asdict(manifest)], expected_tip)

    def finish(self, attempt: str, outcome: Outcome, artifact: str, reason: str,
               *, expected_tip: str) -> str:
        if type(outcome) is not Outcome:
            raise ValueError("invalid attempt outcome")
        return self._append(["FINISH", [attempt, outcome.value, artifact, reason]], expected_tip)


def development_cells(plan):
    """Ordered train and forward cells. The sealed holdout is not executable."""
    if type(plan) is not Plan:
        raise ValueError("development plan")
    cells = tuple((fold, phase, partition)
                  for fold, item in enumerate(plan.folds)
                  for phase, partition in ((Phase.TRAIN, item.train),
                                           (Phase.FORWARD, item.forward)))
    if any(partition.digest == plan.holdout.digest for _, _, partition in cells):
        raise ValueError("holdout in development")
    return cells


def walk_forward(plan, execute):
    """Run development cells in order. The caller cannot receive the holdout."""
    if not callable(execute):
        raise ValueError("cell executor")
    results = []
    for fold, phase, partition in development_cells(plan):
        if partition.digest == plan.holdout.digest:
            raise ValueError("holdout execution")
        results.append((fold, phase, execute(fold, phase, partition)))
    return tuple(results)


def run_registered_walk(registry, tip, execute, *, artifacts=None):
    """Finish one active registered attempt per development cell, in order.

    A FINISH hash is not success. The returned tip must resolve to a claimed
    artifact in ``artifacts``, or the executor may return ``(tip, folder)``.
    """
    if type(registry) is not Registry or not callable(execute):
        raise ValueError("registered walk")
    current = tip
    results = []
    for fold, phase, partition in development_cells(registry.plan):
        view = registry.view(current)
        matches = [item for item in view.attempts
                   if item.outcome is None and item.manifest.phase is phase
                   and item.manifest.fold == fold
                   and item.manifest.input_digest == partition.digest]
        if len(matches) != 1:
            raise ValueError("registered cell")
        attempt = matches[0].manifest
        produced = execute(registry, attempt, current)
        folder = artifacts
        if type(produced) is tuple:
            if len(produced) != 2:
                raise ValueError("terminal receipt")
            current, folder = produced
        else:
            current = produced
        if not isinstance(folder, Path):
            raise ValueError("unverified terminal")
        from grog.v2.trial_run import read_receipt

        receipt = read_receipt(registry, attempt.key, expected_tip=current, artifacts=folder)
        finished = [item for item in registry.view(current).attempts
                    if item.manifest.key == attempt.key]
        if (len(finished) != 1 or finished[0].outcome is None
                or finished[0].outcome is not receipt.outcome
                or finished[0].artifact != receipt.artifact):
            raise ValueError("cell not terminal")
        results.append((fold, phase, finished[0].outcome, finished[0].reason))
    return current, tuple(results)


def control_comparison(primary, control):
    """Same cell, different strategy and simulator stress. No result ranking."""
    if type(primary) is not Manifest or type(control) is not Manifest:
        raise ValueError("control comparison")
    if (primary.phase, primary.fold, primary.input_digest) != (
            control.phase, control.fold, control.input_digest):
        raise ValueError("control cell")
    pins, other = dict(primary.pins), dict(control.pins)
    if pins["strategy"] == other["strategy"] or pins["simulator"] == other["simulator"]:
        raise ValueError("control identity")
    return primary.key, control.key


def copy_verified(root: Path, digest: str, max_bytes: int, destination: Path) -> int:
    """Copy one content-addressed development file before its bytes are parsed."""
    _pin(digest)
    _uint(max_bytes, 1)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(digest, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= max_bytes:
                raise ValueError("invalid development partition file")
            size = 0
            actual = sha256()
            with destination.open("xb") as verified:
                while chunk := source.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise ValueError("development partition too large")
                    actual.update(chunk)
                    verified.write(chunk)
            if size != info.st_size or actual.hexdigest() != digest:
                raise ValueError("development partition digest mismatch")
            return size
    finally:
        os.close(directory)


@contextmanager
def open_development(registry: Registry, attempt: str, *, expected_tip: str,
                     root: Path, max_bytes: int) -> Iterator[BinaryIO]:
    """Open only a registered development digest, verify before exposing any bytes.

    Root must be a trusted development-only directory of content-addressed files.
    This does not certify timestamps or enforce OS-level holdout separation. A
    controller must validate decoded observations against the declared interval.
    """
    _pin(attempt)
    _uint(max_bytes, 1)
    view = registry.view(expected_tip)
    matches = [a for a in view.attempts if a.manifest.key == attempt and a.outcome is None]
    if len(matches) != 1:
        raise ValueError("active registered attempt required")
    manifest = matches[0].manifest
    manifest.check(registry.plan)
    digest = manifest.input_digest
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(digest, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as source, TemporaryDirectory() as temp:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= max_bytes:
                raise ValueError("invalid development partition file")
            size = 0
            actual = sha256()
            copy = Path(temp) / "verified"
            with copy.open("xb") as verified:
                while chunk := source.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise ValueError("development partition too large")
                    actual.update(chunk)
                    verified.write(chunk)
            if size != info.st_size or actual.hexdigest() != digest:
                raise ValueError("development partition digest mismatch")
            with copy.open("rb") as verified:
                yield verified
    finally:
        os.close(directory)
