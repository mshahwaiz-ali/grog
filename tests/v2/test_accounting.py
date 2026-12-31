"""Independent synthetic expectations from T0 logs and hand-calculated statement rows."""

from dataclasses import replace
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction as F

import pytest
from test_boundary import GRID, C

from grog.v2.accounting import Book, Fact, Kind, project
from grog.v2.boundary import FxFix


def book(multiplier="10", currency="USD", tick="0.01"):
    grid = replace(GRID, price_tick=D(tick), quantity_step=D("1"))
    contract = replace(
        C,
        grid=grid,
        multiplier=D(multiplier),
        account_currency=currency,
        max_ticks=100000,
        settlement="variation-v1",
        fees="aggregate-half-up-v1",
        tax="zero-v1",
        margin="fixed-v1",
    )
    return Book(
        contract, "run1", D("28000000" if currency == "PKR" else "100000"), D(".01"), D("25"), 10
    )


B = book()


def fact(i, qty=0, price=0, fee="0", *, kind=Kind.FILL, b=B, fx=None, link=None):
    return Fact(b.scope, str(i), i, kind, qty, price, D(fee), fx, link)


@pytest.mark.parametrize(
    ("mult", "qty", "start", "end", "fee", "opening", "closing"),
    [
        ("10", 2, 10100, 10400, "4", 99996, 100052),
        ("5", -3, 10000, 10500, "3.69", F("99996.31"), F("99917.62")),
        ("10", 2, 10100, 9000, "4", 99996, 99772),
        ("2", 1, 100, 105, "0", 100000, F("100002.50")),
    ],
)
def test_round_trip(mult, qty, start, end, fee, opening, closing):
    b = book(mult, tick=".25" if mult == "2" else ".01")
    with localcontext(prec=1):
        a, z = project(b, [fact(1, qty, start, fee, b=b), fact(2, -qty, end, fee, b=b)])
    assert (a.cash, a.position, a.basis, a.margin) == (opening, qty, start, abs(qty) * 25)
    assert (z.cash, z.position, z.basis, z.margin) == (closing, 0, None, 0)
    assert z.realized - z.fees == closing - 100000


@pytest.mark.parametrize(
    ("side", "day1", "day2", "exit_price"), [(1, 10400, 10200, 10500), (-1, 9800, 10000, 9700)]
)
def test_daily_settlement(side, day1, day2, exit_price):
    events = [
        fact(1, 2 * side, 10100, "4"),
        fact(2, price=day1, kind=Kind.SETTLE),
        fact(3, price=day2, kind=Kind.SETTLE),
        fact(4, -2 * side, exit_price, "4"),
    ]
    rows = project(B, events)
    assert [r.cash for r in rows] == [99996, 100056, 100016, 100072]
    assert [r.basis for r in rows] == [10100, day1, day2, None]
    assert [r.variation for r in rows] == [0, 60, 20, 20]
    assert [r.realized for r in rows] == [0, 0, 0, 60]
    assert all(r.cash == 100000 + r.realized + r.variation - r.fees for r in rows)


def test_partials_and_marks():
    rows = project(B, [fact(1, 2, 10100, "4"), fact(2, 1, 10100, "2"), fact(3, -3, 10400, "6")])
    assert [r.cash for r in rows] == [99996, 99994, 100078]
    assert rows[1].mark(B, 10000, 10200, 2).equity == 99964
    short = project(B, [fact(1, -2, 10100, "4")])[0]
    assert short.mark(B, 10000, 10200, 1).equity == 99976
    assert short.mark(B, 10000, 10200, 1).free == 99926


def test_weighted_basis_partial_close():
    rows = project(B, [fact(1, 2, 10000), fact(2, 1, 10003), fact(3, -1, 10101), fact(4, -2, 9901)])
    assert [r.basis for r in rows] == [10000, 10001, 10001, None]
    assert [r.cash for r in rows] == [100000, 100000, 100010, 99990]


def test_fx():
    b = book(currency="PKR")
    x = FxFix("USD", "PKR", D(280), 1, 1, "v1")
    y = replace(x, rate=D(282), observed_ms=2, available_ms=2)
    events = [fact(1, 2, 10100, "4", b=b, fx=x), fact(2, -2, 10400, "4", b=b, fx=y)]
    a, z = project(b, events)
    assert (a.cash, z.cash, z.realized, z.fees) == (27998880, 28014672, 16920, 2248)
    assert a.mark(b, 10400, 10500, 2, y).equity == 28015800
    for bad in [None, y, replace(x, base="EUR")]:
        with pytest.raises(ValueError):
            project(b, [replace(events[0], fx=bad)])


@pytest.mark.parametrize(("fee", "total"), [(".004", ".01"), (".005", ".01"), (".015", ".03")])
def test_fractional_accrual(fee, total):
    a, z = project(B, [fact(1, 1, 10000, fee), fact(2, 1, 10000, fee)])
    assert a.accrued == F(fee)
    assert z.accrued == 2 * F(fee) and z.fees == F(total)
    assert z.cash == 100000 - F(total)


def test_correction_and_redelivery():
    a = fact(1, 2, 10100, "4")
    correction = fact(2, fee="7", kind=Kind.REVISE_FEE, link="1")
    next_fill = fact(3, 1, 10100, "2")
    revision = fact(4, fee="5", kind=Kind.REVISE_FEE, link="2")
    rows = project(B, [a, a, correction, correction, next_fill, revision, a])
    assert [r.cash for r in rows] == [99996, 99993, 99991, 99993]
    assert rows[-1].position == 3
    for bad in [
        replace(a, fee=D("7")),
        replace(a, ticks=10200),
        replace(revision, link="1"),
        replace(revision, link="unknown"),
    ]:
        with pytest.raises(ValueError):
            project(B, [a, correction, bad])


@pytest.mark.parametrize(
    "changes",
    [
        dict(steps=True),
        dict(steps=0),
        dict(steps=11),
        dict(ticks=0),
        dict(ticks=1.5),
        dict(fee=D("NaN")),
        dict(fee=D("-1")),
        dict(link="other"),
        dict(scope="foreign"),
        dict(at=10000000),
        dict(kind="FILL"),
    ],
)
def test_reject(changes):
    with pytest.raises(ValueError):
        project(B, [replace(fact(1, 2, 10100), **changes)])


def test_fail_closed():
    a = fact(1, 2, 10000)
    for other in [fact(2, -3, 10000), fact(2, 9, 10000), replace(fact(2, 1, 10000), at=0)]:
        with pytest.raises(ValueError):
            project(B, [a, other])
    with pytest.raises(ValueError):
        project(B, [fact(1, price=10000, kind=Kind.SETTLE)])
    for changes in [dict(margin="unknown"), dict(tax="real"), dict(settlement_currency="EUR")]:
        with pytest.raises(ValueError):
            replace(B, contract=replace(B.contract, **changes))


def test_persistent_ledger(tmp_path):
    from grog.v2.ledger import append, read

    path = tmp_path / "run.grogledger"
    first = fact(1, 2, 10100, "4")
    second = fact(2, price=10400, kind=Kind.SETTLE)
    last = fact(3, -2, 10500, "4")
    start = append(path, B, [first, second])
    assert start == read(path, B)
    assert start == append(path, B, [first])
    assert append(path, B, [second, last]).rows == project(B, [first, second, last])
    assert read(path, B).rows[-1].cash == 100072
    with pytest.raises(ValueError):
        read(path, B, expected_tip=start.tip)
    with pytest.raises(ValueError):
        append(path, replace(B, run="other"), [last])
    assert read(path, B).tip != start.tip


def test_persistent_conflict(tmp_path):
    from grog.v2.ledger import append, read

    path = tmp_path / "run.grogledger"
    first = fact(1, 2, 10100, "4")
    append(path, B, [first])
    with pytest.raises(ValueError):
        append(path, B, [replace(first, fee=D(7))])
    assert read(path, B).blocked
    assert read(path, B).rows[-1].cash == 99996
    with pytest.raises(ValueError):
        append(path, B, [fact(2, -2, 10200, "4")])


def test_rollback_and_tamper(tmp_path):
    import sqlite3

    from grog.v2.ledger import append, read

    path = tmp_path / "run.grogledger"
    before = append(path, B, [fact(1, 2, 10100, "4")])
    with pytest.raises(ValueError):
        append(path, B, [fact(2, -1, 10400), fact(3, -2, 10400)])
    assert read(path, B) == before
    with sqlite3.connect(path) as db:
        db.execute("UPDATE facts SET body='{}'")
    with pytest.raises(ValueError):
        read(path, B)
    with pytest.raises(ValueError):
        append(path, B, [fact(2, -1, 10400)])


def test_fx_correction_keeps_original_rate(tmp_path):
    from grog.v2.ledger import append, read

    b = book(currency="PKR")
    x = FxFix("USD", "PKR", D(280), 1, 1, "v1")
    y = replace(x, rate=D(282), observed_ms=2, available_ms=2)
    events = [
        fact(1, 2, 10100, "4", b=b, fx=x),
        fact(2, -2, 10400, "4", b=b, fx=y),
        fact(3, fee="7", kind=Kind.REVISE_FEE, link="1", b=b),
    ]
    path = tmp_path / "fx.grogledger"
    state = append(path, b, events)
    assert state == read(path, b, expected_tip=state.tip)
    assert state.rows[-1].cash == 28013832
    assert state.rows[-1].fees == 3088


def test_duplicate_settlement_timestamp():
    with pytest.raises(ValueError):
        project(
            B,
            [
                fact(1, 1, 10000),
                fact(2, price=10200, kind=Kind.SETTLE),
                replace(fact(3, price=10300, kind=Kind.SETTLE), at=2),
            ],
        )


@pytest.mark.parametrize("direction", [-1, 1])
def test_independent_mark_conservation(direction):
    # Independent signed cash-flow valuation ignores average basis and settlement resets.
    events = [
        fact(1, 2 * direction, 10000, ".005"),
        fact(2, direction, 10001, ".005"),
        fact(3, -direction, 9999, ".001"),
        fact(4, price=10100, kind=Kind.SETTLE),
        fact(5, -direction, 10050, ".004"),
        fact(6, -direction, 10060, ".005"),
    ]
    flow = position = 0
    expected_fees = [F(".01"), F(".01"), F(".01"), F(".01"), F(".02"), F(".02")]
    for event, row, fees in zip(events, project(B, events), expected_fees, strict=True):
        flow -= event.steps * event.ticks
        position += event.steps
        value = flow + position * (10010 if position > 0 else 10020)
        assert row.position == position
        assert row.fees == fees
        assert row.mark(B, 10010, 10020, event.at).equity == 100000 + F(value, 10) - fees


def test_lost_response_and_lock(tmp_path):
    import sqlite3

    from grog.v2.ledger import append, read

    path = tmp_path / "retry.grogledger"
    entry = fact(1, 2, 10100, "4")
    state = append(path, B, [entry])
    exit_fact = fact(2, -2, 10400, "4")
    with sqlite3.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError):
            append(path, B, [exit_fact])
    assert read(path, B) == state
    append(path, B, [exit_fact], expected_tip=state.tip)
    with pytest.raises(ValueError):
        append(path, B, [exit_fact], expected_tip=state.tip)
    current = read(path, B)
    assert append(path, B, [exit_fact]) == current
    assert len(current.rows) == 2 and current.rows[-1].cash == 100052


def test_conflict_inside_batch(tmp_path):
    from grog.v2.ledger import append, read

    path = tmp_path / "conflict.grogledger"
    entry = fact(1, 2, 10100, "4")
    with pytest.raises(ValueError):
        append(path, B, [entry, replace(entry, ticks=10200), fact(2, -2, 10400, "4")])
    current = read(path, B)
    assert current.blocked and len(current.rows) == 1
    assert current.rows[0].position == 2


def test_invalid_marks():
    row = project(B, [fact(1, 1, 10000)])[0]
    for bid, ask, at in [
        (100, 100, 2),
        (110, 100, 2),
        (0, 100, 2),
        (100, 110, 0),
        (100, 110, 8000000),
    ]:
        with pytest.raises(ValueError):
            row.mark(B, bid, ask, at)


def test_fractional_step():
    b = replace(
        B, contract=replace(B.contract, grid=replace(B.contract.grid, quantity_step=D(".25")))
    )
    rows = project(b, [fact(1, 2, 10000, b=b), fact(2, -2, 10010, b=b)])
    assert rows[-1].cash == F("100000.50")
