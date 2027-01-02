"""Bounded historical archive diagnostics; no external access."""

from datetime import UTC, datetime
from hashlib import sha256
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from grog.v2.histdata_review import inspect_archive, parse_row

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
