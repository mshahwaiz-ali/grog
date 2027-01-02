"""Read-only HistData Generic ASCII XAUUSD monthly archive diagnostics.

Historical event time only: no received time, depth, source sequence, runtime
admission or strategy scoring. Strict observed six-decimal/zero-volume profile.
"""

import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
import zipfile
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_CSV = 256 * 1024 * 1024
MAX_REPORT = 64 * 1024
MAX_ROWS = 5_000_000
MAX_ROW = 128
EST = timezone(timedelta(hours=-5))
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
ROW = re.compile(rb"([0-9]{8}) ([0-9]{9}),([0-9]{1,9}\.[0-9]{6}),"
                 rb"([0-9]{1,9}\.[0-9]{6}),0\n")


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def parse_row(raw, month):
    """Return historical event UTC milliseconds and exact millionth-price units."""
    match = ROW.fullmatch(raw)
    _require(match is not None, "historical row format")
    day, stamp, bid, ask = match.groups()
    _require(day[:6] == month.encode("ascii"), "historical row month")
    at = datetime(
        int(day[:4]), int(day[4:6]), int(day[6:8]), int(stamp[:2]),
        int(stamp[2:4]), int(stamp[4:6]), int(stamp[6:]) * 1000, tzinfo=EST,
    ) - EPOCH
    event_ms = (at.days * 86400 + at.seconds) * 1000 + at.microseconds // 1000
    b = int(bid.replace(b".", b""))
    a = int(ask.replace(b".", b""))
    _require(event_ms >= 0 and 0 < b <= a, "historical quote values")
    return event_ms, b, a


HOUR_MS = 3_600_000


class _HourCoverage:
    """Descriptive UTC-hour coverage, not a session calendar or a tradeable bar.

    Close an occupied hour only when a later source event is observed. Never
    invent a missing hour or equate source time with original receipt time.
    """

    def __init__(self, gap_ms):
        _require(type(gap_ms) is int and 0 < gap_ms < HOUR_MS, "historical hour gap")
        self.gap_ms = gap_ms
        self.current = None
        self.first = self.last = None
        self.hours = self.passed = self.failed = self.unfinalized = 0
        self.run = self.longest = 0
        self.previous_pass = None
        self.digest = hashlib.sha256()
        self._record(["histdata-hour-coverage-v1", gap_ms])

    def _record(self, record):
        self.digest.update((json.dumps(record, separators=(",", ":")) + "\n").encode("ascii"))

    def push(self, at, bid, ask):
        start = at - at % HOUR_MS
        if self.current is None or start != self.current[0]:
            if self.current is not None:
                self._close(at)
            self.current = [start, at, at, [bid] * 4, [ask] * 4, 1, 0]
            return
        bar = self.current
        bar[6] = max(bar[6], at - bar[2])
        bar[2] = at
        bar[5] += 1
        for prices, price in ((bar[3], bid), (bar[4], ask)):
            prices[1] = max(prices[1], price)
            prices[2] = min(prices[2], price)
            prices[3] = price

    def _close(self, later_event):
        start, first, last, bid, ask, rows, internal_gap = self.current
        end = start + HOUR_MS
        opening, closing = first - start, end - last
        self.hours += 1
        if self.first is None:
            self.first = start
        self.last = start
        if later_event is None:
            status = "unfinalized"
            self.unfinalized += 1
        elif max(opening, closing, internal_gap) > self.gap_ms:
            status = "coverage-fail"
            self.failed += 1
        else:
            status = "coverage-pass"
            self.passed += 1
        if status == "coverage-pass":
            self.run = self.run + 1 if self.previous_pass == start - HOUR_MS else 1
            self.longest = max(self.longest, self.run)
            self.previous_pass = start
        else:
            self.run = 0
            self.previous_pass = None
        self._record([start, end, first, last, bid, ask, rows, internal_gap,
                      opening, closing, later_event, status])

    def finish(self):
        self._close(None)
        return dict(
            schema="histdata-hour-coverage-v1", max_per_hour_gap_ms=self.gap_ms,
            observed_hours=self.hours, coverage_pass_hours=self.passed,
            coverage_fail_hours=self.failed, unfinalized_hours=self.unfinalized,
            empty_hours_between=(self.last - self.first) // HOUR_MS + 1 - self.hours,
            longest_adjacent_passing_hours=self.longest,
            hour_records_sha256=self.digest.hexdigest(),
            verified_session_calendar=False, original_receipt=None, executable_depth=None,
            qualified=False, external_entry_enabled=False,
        )


def inspect_archive(path: Path, *, month: str, archive_sha256: str, hour_gap_ms=None):
    """Verify a pinned original ZIP without extracting or retaining quotes in memory."""
    _require(type(month) is str and re.fullmatch(r"[0-9]{6}", month) is not None,
             "historical month")
    datetime(int(month[:4]), int(month[4:]), 1)
    _require(type(archive_sha256) is str
             and re.fullmatch(r"[0-9a-f]{64}", archive_sha256) is not None
             and archive_sha256 != "0" * 64, "historical archive pin")
    coverage = None if hour_gap_ms is None else _HourCoverage(hour_gap_ms)
    stem = f"DAT_ASCII_XAUUSD_T_{month}"
    csv_name, report_name = stem + ".csv", stem + ".txt"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as original:
        info = os.fstat(original.fileno())
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_ARCHIVE,
                 "historical archive bounds")
        _require(hashlib.file_digest(original, "sha256").hexdigest() == archive_sha256,
                 "historical archive digest")
        original.seek(0)
        with zipfile.ZipFile(original) as archive:
            members = archive.infolist()
            _require(len(members) == 2 and {m.filename for m in members} == {
                csv_name, report_name,
            }, "historical archive members")
            for member in members:
                limit = MAX_CSV if member.filename == csv_name else MAX_REPORT
                _require(not member.is_dir() and not member.flag_bits & 1
                         and 0 < member.file_size <= limit, "historical member bounds")
            report_hash = hashlib.sha256(archive.read(report_name)).hexdigest()
            digest = hashlib.sha256()
            first = previous = spread_min = spread_max = None
            rows = size = spread_sum = locked = same_ms = gap_max = gaps = grid = 0
            with archive.open(csv_name) as stream:
                while raw := stream.readline(MAX_ROW + 1):
                    rows += 1
                    size += len(raw)
                    _require(rows <= MAX_ROWS and size <= MAX_CSV and len(raw) <= MAX_ROW,
                             "historical row capacity")
                    digest.update(raw)
                    at, bid, ask = parse_row(raw, month)
                    if previous is not None:
                        gap = at - previous
                        _require(gap >= 0, "historical timestamp regression")
                        same_ms += gap == 0
                        gaps += gap > 60000
                        gap_max = max(gap_max, gap)
                    else:
                        first = at
                    previous = at
                    if coverage is not None:
                        coverage.push(at, bid, ask)
                    spread = ask - bid
                    locked += spread == 0
                    spread_sum += spread
                    spread_min = spread if spread_min is None else min(spread_min, spread)
                    spread_max = spread if spread_max is None else max(spread_max, spread)
                    grid = math.gcd(grid, bid, ask)
            _require(rows > 0 and size == archive.getinfo(csv_name).file_size,
                     "historical CSV coverage")
        original.seek(0)
        _require(hashlib.file_digest(original, "sha256").hexdigest() == archive_sha256,
                 "historical archive changed")
    result = dict(
        schema="histdata-reference-diagnostic-v1", month=month, archive_sha256=archive_sha256,
        csv_sha256=digest.hexdigest(), report_sha256=report_hash, rows=rows, csv_bytes=size,
        first_event_utc_ms=first, last_event_utc_ms=previous, same_ms=same_ms,
        max_gap_ms=gap_max, gaps_gt_60s=gaps, locked_quotes=locked,
        spread_min_micros=spread_min, spread_max_micros=spread_max,
        spread_sum_micros=spread_sum, observed_price_gcd_micros=grid,
        source_sequence=None, source_availability=None, original_receipt=None,
        executable_depth=None, rights_verified=False, qualified=False,
        external_entry_enabled=False,
    )

    if coverage is not None:
        result["hour_coverage"] = coverage.finish()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--month", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--hour-gap-ms", type=int)
    args = parser.parse_args()
    try:
        report = inspect_archive(args.archive, month=args.month, archive_sha256=args.sha256,
                                 hour_gap_ms=args.hour_gap_ms)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError) as exc:
        print(f"Historical inspection blocked: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
