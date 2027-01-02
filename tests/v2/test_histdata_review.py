"""Bounded historical archive diagnostics; no external access."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from grog.v2.histdata_review import _HourCoverage, inspect_archive, parse_row

MONTH = "201812"
STEM = f"DAT_ASCII_XAUUSD_T_{MONTH}"
ROW = b"20181202 180100900,1222.530000,1223.230000,0\n"


def make_archive(tmp_path, rows=ROW, extra=False):
    path = tmp_path / "sample.zip"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(STEM + ".csv", rows)
        archive.writestr(STEM + ".txt", b"fixture report\n")
        if extra:
            archive.writestr("unexpected.txt", b"unexpected")
    return path, sha256(path.read_bytes()).hexdigest()


def test_original_format_and_fixed_est():
    event, bid, ask = parse_row(ROW, MONTH)
    assert event == 1543791660900
    assert (bid, ask) == (1222530000, 1223230000)
    summer = ROW.replace(b"20181202", b"20180702")
    at, _, _ = parse_row(summer, "201807")
    assert datetime.fromtimestamp(at / 1000, UTC).isoformat() == (
        "2018-07-02T23:01:00.900000+00:00"
    )


def test_archive_diagnostics(tmp_path):
    rows = ROW + ROW + ROW.replace(b"180100900", b"180201900")
    path, pin = make_archive(tmp_path, rows)
    result = inspect_archive(path, month=MONTH, archive_sha256=pin)
    assert result["rows"] == 3
    assert result["same_ms"] == 1
    assert result["gaps_gt_60s"] == 1
    assert result["max_gap_ms"] == 61000
    assert result["csv_sha256"] == sha256(rows).hexdigest()
    assert result["spread_sum_micros"] == 2100000
    assert result["original_receipt"] is None
    assert result["executable_depth"] is None
    assert result["source_sequence"] is None
    assert result["qualified"] is False
    assert result["external_entry_enabled"] is False


@pytest.mark.parametrize(
    "row",
    [
        ROW.replace(b"20181202", b"20181102"),
        ROW.replace(b"20181202", b"20181232"),
        ROW.replace(b"1222.530000", b"1224.530000"),
        ROW.replace(b"1222.530000", b"0.000000"),
        ROW.replace(b",0\n", b",1\n"),
        ROW.replace(b",0\n", b",0\r\n"),
        ROW.rstrip(b"\n"),
    ],
)
def test_invalid_rows(row):
    with pytest.raises(ValueError):
        parse_row(row, MONTH)


def test_archive_rejections(tmp_path):
    path, pin = make_archive(tmp_path, extra=True)
    with pytest.raises(ValueError, match="archive members"):
        inspect_archive(path, month=MONTH, archive_sha256=pin)
    with pytest.raises(ValueError, match="archive digest"):
        inspect_archive(path, month=MONTH, archive_sha256="f" * 64)
    path, pin = make_archive(tmp_path, ROW + ROW.replace(b"180100900", b"180100899"))
    with pytest.raises(ValueError, match="timestamp regression"):
        inspect_archive(path, month=MONTH, archive_sha256=pin)


def test_hour_coverage_finalization_and_empty_hours(tmp_path):
    stamps = [b"180000000", b"183000000", b"185959000", b"190000000",
              b"193000000", b"195959000", b"210000000", b"220000000"]
    rows = b"".join(ROW.replace(b"180100900", stamp) for stamp in stamps)
    path, pin = make_archive(tmp_path, rows)
    original = path.read_bytes()
    first = inspect_archive(path, month=MONTH, archive_sha256=pin, hour_gap_ms=1800000)
    report = first["hour_coverage"]
    assert report["observed_hours"] == 4
    assert report["coverage_pass_hours"] == 2
    assert report["coverage_fail_hours"] == 1
    assert report["unfinalized_hours"] == 1
    assert report["empty_hours_between"] == 1
    assert report["longest_adjacent_passing_hours"] == 2
    assert report["original_receipt"] is None and report["executable_depth"] is None
    assert not report["verified_session_calendar"] and not report["qualified"]
    assert not report["external_entry_enabled"]
    assert first == inspect_archive(path, month=MONTH, archive_sha256=pin, hour_gap_ms=1800000)
    strict = inspect_archive(path, month=MONTH, archive_sha256=pin, hour_gap_ms=1799999)
    assert strict["hour_coverage"]["coverage_pass_hours"] == 0
    assert strict["hour_coverage"]["hour_records_sha256"] != report["hour_records_sha256"]
    assert path.read_bytes() == original
    assert "hour_coverage" not in inspect_archive(path, month=MONTH, archive_sha256=pin)


@pytest.mark.parametrize("gap", [True, 0, -1, 3600000, 1.5])
def test_hour_coverage_invalid_limits(tmp_path, gap):
    path, pin = make_archive(tmp_path)
    with pytest.raises(ValueError, match="historical hour gap"):
        inspect_archive(path, month=MONTH, archive_sha256=pin, hour_gap_ms=gap)


def test_hour_coverage_does_not_finalize_invalid_suffix(tmp_path):
    path, pin = make_archive(tmp_path, ROW + b"invalid\n")
    with pytest.raises(ValueError, match="historical row format"):
        inspect_archive(path, month=MONTH, archive_sha256=pin, hour_gap_ms=60000)


def test_hour_digest_finalizes_only_previous_prices():
    coverage = _HourCoverage(1800000)
    coverage.push(0, 100, 110)
    coverage.push(1800000, 120, 140)
    coverage.push(3599999, 90, 130)
    coverage.push(3600000, 999, 1000)
    expected = [
        ["histdata-hour-coverage-v1", 1800000],
        [0, 3600000, 0, 3599999, [100, 120, 90, 90], [110, 140, 110, 130],
         3, 1800000, 0, 1, 3600000, "coverage-pass"],
    ]
    raw = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in expected)
    assert coverage.digest.hexdigest() == sha256(raw.encode("ascii")).hexdigest()
    before = coverage.digest.hexdigest()
    coverage.push(3600001, 1001, 1002)
    assert coverage.digest.hexdigest() == before
    assert coverage.finish()["unfinalized_hours"] == 1
