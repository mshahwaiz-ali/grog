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


def inspect_archive(path: Path, *, month: str, archive_sha256: str):
    """Verify a pinned original ZIP without extracting or retaining quotes in memory."""
    _require(type(month) is str and re.fullmatch(r"[0-9]{6}", month) is not None,
             "historical month")
    datetime(int(month[:4]), int(month[4:]), 1)
    _require(type(archive_sha256) is str
             and re.fullmatch(r"[0-9a-f]{64}", archive_sha256) is not None
             and archive_sha256 != "0" * 64, "historical archive pin")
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
    return dict(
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--month", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        report = inspect_archive(args.archive, month=args.month, archive_sha256=args.sha256)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError) as exc:
        print(f"Historical inspection blocked: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
