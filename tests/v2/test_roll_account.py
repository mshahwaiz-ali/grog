"""Post-roll fills, calendar bases and adverse marks. Refusals stay refusals."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_account_chain import _chain, _template
from test_account_chain import _window as _plain_window
from test_trial_entry import H, _management_exits, setup
from test_trial_run import args_for

from grog.v2 import trial_run
from grog.v2.account_chain import ChainLog, require_transition
from grog.v2.cost_explain import account_report
from grog.v2.domain import exact_units
from grog.v2.evaluation import EquityMark, SessionNet, Stress, drawdown
from grog.v2.research import Outcome, Phase
from grog.v2.strategy import Rule, SessionWindow, Strategy
from grog.v2.trial_run import authenticate_opening, run_registered_forward, run_trial

SPAN = 116
GENESIS = Fraction(100000)


def _window(name, start, end, contract):
    return dict(_plain_window(name, start, end, contract),
                capacity=dict(attempts=1, cycles=2, bars=128, archive_bytes=262144,
                              terminal_bytes=65536, claim_bytes=4095))


def _money(cash):
    return Decimal(cash.numerator) / Decimal(cash.denominator)


def _body(args, receipt):
    return json.loads((args["artifacts"] / receipt.artifact).read_bytes())


def _prepare(path, origin, contract, start, until, sessions, periods, *, cash=None,
             previous=None, stress=Stress.BASE):
    changes = dict(
        time_stop=True, origin=origin, contract_id=contract, contract_from=start,
        contract_until=until, calendar=sessions, periods=periods, stress=stress,
        phase=Phase.FORWARD)
    if cash is not None:
        changes["initial"] = _money(cash)
    if previous is not None:
        changes["carried_from"] = dict(previous, now=origin)
    return args_for(path, **changes)


def _sessions(start, count, day):
    return tuple(
        SessionWindow(start + i * day, start + (i + 1) * day, start + (i + 1) * day - 100)
        for i in range(count))


def _marks(gate):
    with gate._transaction() as db:
        return [json.loads(row) for row, in db.execute(
            """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq""")]


def _path_marks(gate, window, closing):
    unit = Fraction(gate.policy.book.quantum)
    with gate._transaction() as db:
        rows = tuple((at, Fraction(json.loads(raw)[8]) * unit)
                     for at, raw in db.execute(
                         """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v1",%'
                         ORDER BY seq"""))
    return ((window["start"], Fraction(gate.policy.book.initial)),
            *rows, (window["end"] - 1, closing))


def test_controller_carries_the_session_and_the_roll(tmp_path, monkeypatch):
    first_at = 3 * H
    day = SPAN * H
    week_at = first_at + 2 * day
    roll_at = first_at + 3 * day
    covered = first_at + 6 * day
    periods = ((0, 0), (1, 0), (2, 1))
    same_contract = _sessions(first_at, 3, day)
    rolled_contract = _sessions(roll_at, 3, day)
    made = []

    def build(previous):
        i = len(made)
        origin = first_at + i * day
        if i < 3:
            contract, start, until, sessions = "C1", first_at, roll_at, same_contract
        else:
            contract, start, until, sessions = "C2", roll_at, covered, rolled_contract
        cash = None
        if previous is not None:
            cash = Fraction(_body(previous, previous["receipt"])["cash"])
        args = _prepare(
            tmp_path / str(i), origin, contract, start, until, sessions, periods,
            cash=cash, previous=previous)
        made.append(args)
        return args

    windows = (
        _window("day0", first_at, first_at + day, "C1"),
        _window("day1", first_at + day, week_at, "C1"),
        _window("week", week_at, roll_at, "C1"),
        _window("roll", roll_at, roll_at + day, "C2"),
    )
    template = _template((_chain(Strategy(Rule.S2).key, "BASE", "b" * 64, windows),))
    template["genesis_equity"] = "100000"
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    original = trial_run.run_trial

    def checked(**args):
        state = log.verify()["chains"][args["strategy"].key, "BASE", "A"]
        binding = state["open"]
        assert binding["window"] == windows[state["index"]]["id"]
        assert binding["predecessor"] == state["last_forward"]
        assert binding["snapshot"]["bid"] == args["snapshot"].bid
        assert binding["snapshot"]["ask"] == args["snapshot"].ask
        assert binding["observed"] == args["snapshot"].observed
        assert binding["phase"] == "FORWARD"
        assert binding["trial_claim"] == args["_expected_claim"]
        assert binding["capacity"] == args["capacity"] == windows[state["index"]]["capacity"]
        return original(**args)

    monkeypatch.setattr(trial_run, "run_trial", checked)
    receipts, _recorded, _tip = run_registered_forward(log, [build, build, build, build])
    assert len(made) == len(receipts) == 4
    bodies = [_body(args, receipt) for args, receipt in zip(made, receipts, strict=True)]
    book = made[0]["gate"].policy.book
    units = exact_units(book.initial, book.quantum)
    closes = []
    prior_cash = GENESIS
    for args, receipt, body in zip(made, receipts, bodies, strict=True):
        assert receipt.outcome is Outcome.COMPLETE
        assert receipt.reason == "reconciled synthetic replay"
        assert body["terminal_class"] == "reconciled" and body["qualified"] is False
        assert len(body["trips"]) == 1 and body["position"] == 0
        assert "time-stop" in _management_exits(args["gate"])
        assert args["gate"].status().attempts == 1
        opening = Fraction(body["economics"]["opening"])
        cash = Fraction(body["cash"])
        assert opening == prior_cash and cash == Fraction(body["economics"]["closing"])
        assert opening + Fraction(body["economics"]["net"]) == cash
        assert cash == Fraction(body["marks"]["last"]) and cash < prior_cash
        assert body["cost_explanation"]["reconciliation_residual"] == "0"
        assert body["cost_explanation"]["qualified"] is False
        closes.append(cash)
        prior_cash = cash
    day0, day1, week, final = closes
    day0_units = exact_units(_money(day0), book.quantum)
    day1_units = exact_units(_money(day1), book.quantum)
    same_day = authenticate_opening(
        made[0]["registry"], made[0]["attempt"], expected_tip=receipts[0].tip,
        artifacts=made[0]["artifacts"], book=replace(book, initial=_money(day0), run="same"),
        prior_gate=made[0]["gate"], now=first_at + H)
    assert same_day.daily_base == same_day.weekly_base == same_day.peak == units
    assert same_day.rewarm is False
    next_day, next_week, rolled = (args["gate"].carried() for args in made[1:])
    assert next_day.rewarm is False and next_week.rewarm is False and rolled.rewarm is True
    assert next_day.daily_base == day0_units and next_day.weekly_base == next_day.peak == units
    assert next_week.daily_base == next_week.weekly_base == day1_units
    assert next_week.peak == units
    assert rolled.cash == exact_units(_money(week), book.quantum)
    assert rolled.daily_base == rolled.weekly_base == day1_units and rolled.peak == units
    assert require_transition(made[2]["gate"].policy.book.contract,
                              made[3]["gate"].policy.book.contract)["cash"] == "continuous"

    curve = log.performance_curve(made[0]["strategy"].key, "BASE")
    assert curve["qualified"] is False and curve["risk_basis"] == "mixed"
    assert curve["template_daily_base"] == curve["template_weekly_base"] == "100000"
    assert Fraction(curve["cash"]) == final
    assert Fraction(curve["peak"]) == GENESIS
    assert curve["slots"][0]["risk_basis"] == "template"
    assert curve["slots"][0]["authenticated_risk"] is None
    assert all(slot["daily_base"] == slot["weekly_base"] == "100000" for slot in curve["slots"])
    assert curve["slots"][1]["risk_basis"] == "authenticated"
    assert int(curve["slots"][1]["authenticated_risk"]["daily_base"]) == day0_units
    assert int(curve["slots"][1]["authenticated_risk"]["weekly_base"]) == units
    assert int(curve["slots"][3]["authenticated_risk"]["daily_base"]) == day1_units
    assert curve["slots"][3]["authenticated_risk"]["rewarm"] is True
    state = log.verify()["chains"][made[0]["strategy"].key, "BASE", "A"]
    points = tuple(point for args, window, cash in zip(made, windows, closes, strict=True)
                   for point in _path_marks(args["gate"], window, cash))
    marks = tuple(EquityMark(at, i, equity) for i, (at, equity) in enumerate(points, 1))
    path = drawdown(marks)
    assert curve["mark_clock"] == "longest-v2"
    assert state["underwater_ms"] == path.duration_ms
    assert state["peak_at"] == max(mark.at for mark in marks if mark.equity == GENESIS)
    nets = tuple(Fraction(body["economics"]["net"]) for body in bodies)
    sessions = tuple(SessionNet(window["start"], net, 1)
                     for window, net in zip(windows, nets, strict=True))
    report = account_report(sessions, marks)
    assert report["qualified"] is False and report["idle"] == 0
    assert report["underwater_ms"] == path.duration_ms
    assert report["net"] == final - GENESIS == sum(nets, Fraction(0))


def test_adverse_hold_marks_the_open_position(tmp_path):
    args = args_for(tmp_path, time_stop=True, stress=Stress.ADVERSE)
    receipt = run_trial(**args)
    body = _body(args, receipt)
    rows = _marks(args["gate"])
    open_rows = [row for row in rows if row[5]]
    assert open_rows
    assert {(row[6], row[7]) for row in open_rows} == {(109, 112)}
    assert body["qualified"] is False
    if receipt.outcome is Outcome.COMPLETE:
        assert body["terminal_class"] == "reconciled" and body["position"] == 0
        assert Fraction(body["economics"]["opening"]) + Fraction(
            body["economics"]["net"]) == Fraction(body["cash"])
        assert body["cost_explanation"]["reconciliation_residual"] == "0"
        assert Fraction(body["marks"]["last"]) == Fraction(body["cash"])
    else:
        assert receipt.outcome is Outcome.FAILED
        assert body["terminal_class"] in ("protective_halt", "unresolved_exposure")
        assert body["verdict"] == "REJECT"


def _forward_fixture(tmp_path, *, phase=Phase.FORWARD, **changes):
    args = args_for(tmp_path / "trial", origin=3 * H, phase=phase, **changes)
    book = args["gate"].policy.book
    record = args["registry"].view(args["expected_tip"]).attempts[0].manifest
    part = args["registry"].plan.partition(record.phase, record.fold)
    window = _window("forward", part.window.start, part.window.end,
                     book.contract.grid.identity.contract_id)
    return args, record, window


def _forward_log(tmp_path, args, record, windows, scenario="BASE"):
    template = _template((_chain(args["strategy"].key, scenario, record.profile, windows),))
    template["genesis_equity"] = "100000"
    return ChainLog.create(tmp_path / "chain.sqlite", template)


@pytest.mark.parametrize("mismatch", ["phase", "window", "scenario"])
def test_forward_rejects_mismatched_cell_before_dispatch(tmp_path, mismatch):
    phase = Phase.TRAIN if mismatch == "phase" else Phase.FORWARD
    args, record, window = _forward_fixture(tmp_path, phase=phase, time_stop=True)
    if mismatch == "window":
        window["end"] += 1
    scenario = "ADVERSE" if mismatch == "scenario" else "BASE"
    log = _forward_log(tmp_path, args, record, (window,), scenario)
    tip = log.tip()
    with pytest.raises(ValueError, match="forward " + mismatch):
        run_registered_forward(log, [lambda _: args])
    assert log.tip() == tip
    assert args["gate"].status().attempts == 0


def test_forward_preserves_failed_binding_without_next_window(tmp_path):
    args, record, window = _forward_fixture(tmp_path, silence=True)
    later = _window("later", window["end"], window["end"] + H, window["contract"])
    log = _forward_log(tmp_path, args, record, (window, later))

    def unexpected(_):
        pytest.fail("opened window after failure")

    receipts, made, tip = run_registered_forward(log, [lambda _: args, unexpected])
    assert len(receipts) == len(made) == 1
    assert receipts[0].outcome is Outcome.FAILED
    assert tip == log.tip()
    state = log.verify()["chains"][args["strategy"].key, "BASE", "A"]
    assert state["open"]["window"] == window["id"] and not state["slots"]
    with pytest.raises(ValueError, match="forward study"):
        run_registered_forward(log, [unexpected, unexpected])


def test_forward_idle_window_keeps_cash(tmp_path):
    args, record, window = _forward_fixture(tmp_path, breakout=False)
    log = _forward_log(tmp_path, args, record, (window,))
    receipts, _, _ = run_registered_forward(log, [lambda _: args])
    assert receipts[0].outcome is Outcome.COMPLETE and receipts[0].reason == "no signal"
    assert args["gate"].status().attempts == 0
    assert log.performance_curve(args["strategy"].key, "BASE")["cash"] == "100000"


def test_forward_retains_intrawindow_peak_and_recovery_duration(tmp_path):
    # A 121-tick bid does not cover entry fees; use an actual higher quote
    # while the position is open, then the original trailing-stop exit.
    args, record, window = _forward_fixture(tmp_path, trailing=True, trailing_peak=200)
    log = _forward_log(tmp_path, args, record, (window,))
    receipts, _, _ = run_registered_forward(log, [lambda _: args])
    receipt, = receipts
    assert receipt.outcome is Outcome.COMPLETE
    body = _body(args, receipt)
    cash = Fraction(body["cash"])
    peak = Fraction(body["marks"]["peak"])
    assert peak > max(GENESIS, cash)
    curve = log.performance_curve(args["strategy"].key, "BASE")
    assert Fraction(curve["peak"]) == peak
    points = _path_marks(args["gate"], window, cash)
    marks = tuple(EquityMark(at, i, equity) for i, (at, equity) in enumerate(points, 1))
    assert curve["slots"][0]["underwater_ms"] == drawdown(marks).duration_ms


@pytest.mark.parametrize("tamper", ["timestamp", "reasons"])
def test_carry_rejects_altered_mark_evidence(tmp_path, tamper):
    args, _, window = _forward_fixture(tmp_path, closeout=True)
    receipt = run_trial(**args)
    assert receipt.outcome is Outcome.COMPLETE
    body = _body(args, receipt)
    gate = args["gate"]
    destination = replace(gate.policy.book, initial=_money(Fraction(body["cash"])), run="next")

    def opening():
        return authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=destination, prior_gate=gate, now=window["start"])

    assert opening().cash == exact_units(destination.initial, destination.quantum)
    with gate._transaction() as db:
        seq, at = db.execute(
            """SELECT seq,at FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq LIMIT 1"""
        ).fetchone()
        bound_seq, raw = db.execute(
            """SELECT seq,reason FROM audit WHERE reason LIKE '["mark-v2",%' ORDER BY seq LIMIT 1"""
        ).fetchone()
        if tamper == "timestamp":
            db.execute("UPDATE audit SET at=? WHERE seq IN (?,?)", (at - 1, seq, bound_seq))
        else:
            row = json.loads(raw)
            row[-1] = ["daily"]
            db.execute("UPDATE audit SET reason=? WHERE seq=?", (json.dumps(row), bound_seq))
    with pytest.raises(ValueError, match="marked path mismatch|mark reasons"):
        opening()


@pytest.mark.parametrize("change", [
    {"count": -1}, {"count": 999999}, {"tip": "z" * 64}, {}, None, ["invalid"],
])
def test_terminal_rejects_inconsistent_mark_evidence(tmp_path, change):
    args, manifest, _ = _forward_fixture(tmp_path, closeout=True)
    body = _body(args, run_trial(**args))
    plan = args["registry"].plan
    trial_run._validate_terminal(body, manifest, plan)
    body["mark_evidence"] = {**body["mark_evidence"], **change} if (
        isinstance(change, dict) and change) else change
    with pytest.raises(ValueError, match="mark evidence"):
        trial_run._validate_terminal(body, manifest, plan)


def test_chain_rejects_missing_binding_for_v2_rows(tmp_path):
    args, _, window = _forward_fixture(tmp_path, closeout=True)
    body = _body(args, run_trial(**args))
    gate = args["gate"]
    history = trial_run.read_history(gate, expected_tip=body["archive"])
    del body["mark_evidence"]
    with pytest.raises(ValueError, match="bound mark mismatch"):
        trial_run._chain_marks(gate, gate.policy.book, history.cash, window["start"],
                               window["end"], body=body, history=history)


def test_claimed_marks_cannot_fall_back_to_legacy(tmp_path):
    args, manifest, window = _forward_fixture(tmp_path, closeout=True)
    body = _body(args, run_trial(**args))
    gate = args["gate"]
    history = trial_run.read_history(gate, expected_tip=body["archive"])
    del body["mark_evidence"]
    with gate._transaction() as db:
        assert db.execute("""DELETE FROM audit WHERE reason LIKE '["mark-v2",%'""").rowcount

    def path():
        return trial_run._chain_marks(gate, gate.policy.book, history.cash, window["start"],
                                      window["end"], body=body, history=history)

    with pytest.raises(ValueError, match="mark evidence"):
        trial_run._validate_terminal(body, manifest, args["registry"].plan)
    with pytest.raises(ValueError, match="bound mark mismatch"):
        path()
    # Simulate a pre-declaration artifact at the reader boundary only.
    assert body.pop("mark_schema") == "mark-v2"
    assert path()[-1][1] == history.cash


def test_later_missing_forecast_stops_before_first_factory(tmp_path):
    args, record, window = _forward_fixture(tmp_path, time_stop=True)
    later = _window("later", window["end"], window["end"] + H, window["contract"])
    later.pop("capacity", None)
    log = _forward_log(tmp_path, args, record, (window, later))
    tip = log.tip()

    def unexpected(_):
        pytest.fail("opened a study with an unbudgeted later window")

    with pytest.raises(ValueError, match="capacity"):
        run_registered_forward(log, [unexpected, unexpected])
    assert log.tip() == tip


def test_registered_capacity_stop_retains_incident(tmp_path):
    args, record, window = _forward_fixture(tmp_path, closeout=True)
    window["capacity"]["archive_bytes"] = 1
    log = _forward_log(tmp_path, args, record, (window,))
    receipts, made, tip = run_registered_forward(log, [lambda _: args])
    receipt, = receipts
    assert receipt.outcome is Outcome.FAILED and receipt.reason == "explicit capacity stop"
    body = _body(made[0], receipt)
    assert body["terminal_class"] == "capacity_stop" and "cash" not in body
    row = log.verify()["chains"][args["strategy"].key, "BASE", "A"]
    assert row["open"] is None and row["halted"]
    incident, = row["slots"]
    assert incident["status"] == "incident" and incident["receipt"]["claim"] == body["claim"]
    assert tip == log.tip() and args["gate"].status().halted
    with pytest.raises(ValueError, match="incident path"):
        log.performance_curve(args["strategy"].key, "BASE")


def test_gain_idle_loss_across_two_checked_rolls(tmp_path):
    """Actual signed fills and a no-signal epoch, not supplied economic outcomes."""
    origins = tuple((3 + 102 * i) * H for i in range(3))
    windows = tuple(_window(f"roll-{i}", start, start + 101 * H, f"C{i + 1}")
                    for i, start in enumerate(origins))
    strategy = Strategy(Rule.S2)
    template = _template((_chain(strategy.key, "BASE", "b" * 64, windows),))
    template["genesis_equity"] = "100000"
    log = ChainLog.create(tmp_path / "rolls.sqlite", template)
    made = []

    def build(previous):
        i = len(made)
        start = origins[i]
        end = windows[i]["end"]
        cash = GENESIS
        if previous is not None:
            result = _body(previous, previous["receipt"])
            cash = Fraction(result.get("cash", previous["gate"].policy.book.initial))
        args = args_for(
            tmp_path / f"cell-{i}", phase=Phase.FORWARD, origin=start,
            contract_id=windows[i]["contract"], contract_until=end, breakout=i != 1,
            closeout=i != 1, closeout_bid=200 if i == 0 else 112, initial=_money(cash),
            carried_from=None if previous is None else dict(previous, now=start))
        args["contract_expiry_ms"] = end
        made.append(args)
        return args

    receipts, _, tip = run_registered_forward(log, [build] * 3)
    assert len(receipts) == 3 and all(r.outcome is Outcome.COMPLETE for r in receipts)
    gain, idle, loss = [_body(a, r) for a, r in zip(made, receipts, strict=True)]
    after_gain, final = Fraction(gain["cash"]), Fraction(loss["cash"])
    assert after_gain > GENESIS and final < after_gain
    assert idle["reason"] == "no signal" and "economics" not in idle
    assert made[1]["gate"].status().attempts == 0
    assert all(body["expiry_state"]["position"] == 0 for body in (gain, idle, loss))
    assert all(body["qualified"] is False for body in (gain, idle, loss))
    for args in made[1:]:
        carried = args["gate"].carried()
        assert carried.rewarm and carried.cash == exact_units(_money(after_gain), Decimal(".01"))
        assert carried.peak >= carried.cash and not carried.halted
    assert Fraction(loss["economics"]["opening"]) == after_gain
    net = Fraction(gain["economics"]["net"]) + Fraction(loss["economics"]["net"])
    assert net == final - GENESIS
    assert log.tip() == tip
    curve = log.performance_curve(strategy.key, "BASE")
    assert len(curve["slots"]) == 3 and Fraction(curve["cash"]) == final
    assert Fraction(curve["peak"]) >= after_gain and curve["qualified"] is False
    points = tuple(point for args, window, cash in zip(
        made, windows, (after_gain, after_gain, final), strict=True)
                   for point in _path_marks(args["gate"], window, cash))
    marks = tuple(EquityMark(at, i, equity) for i, (at, equity) in enumerate(points, 1))
    assert curve["slots"][-1]["underwater_ms"] == drawdown(marks).duration_ms


@pytest.mark.parametrize("gap", [0, H])
def test_idle_epoch_advances_only_authenticated_risk_periods(tmp_path, gap):
    from grog.v2.risk import CarriedRisk
    from grog.v2.trial_entry import check_epoch_window

    first = 3 * H
    span = 101 * H
    starts = tuple(first + i * (span + gap) for i in range(4))
    sessions = tuple(SessionWindow(at, at + span, at + 100 * H + 10) for at in starts)
    # Day one stays in the old week. The idle epoch then spans the week boundary
    # in the account chain. A subsequent same-day session must not reset again.
    periods = ((0, 0), (1, 0), (2, 1), (2, 1))
    windows = tuple(_window(f"day-{i}", at, at + span, "C1")
                    for i, at in enumerate(starts))
    strategy = Strategy(Rule.S2)
    template = _template((_chain(strategy.key, "BASE", "b" * 64, windows),))
    template["genesis_equity"] = "100000"
    log = ChainLog.create(tmp_path / "idle-chain.sqlite", template)
    made = []

    def build(previous):
        i = len(made)
        cash = GENESIS
        if previous is not None:
            body = _body(previous, previous["receipt"])
            cash = Fraction(body.get("cash", previous["gate"].policy.book.initial))
        args = args_for(
            tmp_path / f"epoch-{i}", origin=starts[i], phase=Phase.FORWARD,
            contract_id="C1", contract_from=first, contract_until=windows[-1]["end"],
            calendar=sessions, periods=periods, initial=_money(cash),
            breakout=i != 1, closeout=i != 1, closeout_bid=200 if i == 0 else 112,
            carried_from=None if previous is None else dict(previous, now=starts[i]))
        made.append(args)
        return args

    receipts, _, _ = run_registered_forward(log, [build] * 4)
    assert len(receipts) == 4 and all(r.outcome is Outcome.COMPLETE for r in receipts)
    gain, idle, loss, last = [_body(a, r) for a, r in zip(made, receipts, strict=True)]
    cash = Fraction(gain["cash"])
    units = exact_units(_money(cash), Decimal(".01"))
    assert cash > GENESIS and idle["reason"] == "no signal"
    assert made[1]["gate"].status().attempts == 0
    idle_link, week_link, last_link = (args["gate"].carried() for args in made[1:])
    assert idle_link.cash == week_link.cash == units
    assert idle_link.daily_base == units and idle_link.weekly_base == 10_000_000
    assert week_link.daily_base == week_link.weekly_base == units
    assert last_link.cash < units and last_link.daily_base == last_link.weekly_base == units
    assert idle_link.peak == week_link.peak == last_link.peak
    for i, link in enumerate((idle_link, week_link, last_link), 1):
        assert link.risk_anchor_ms == starts[i] and not link.rewarm
        assert json.loads(link.to_json())["schema"] == "carried-risk-v3"
        assert CarriedRisk.from_json(link.to_json()) == link
    assert Fraction(last["cash"]) < Fraction(loss["cash"])
    assert Fraction(log.performance_curve(strategy.key, "BASE")["cash"]) == Fraction(last["cash"])

    gate = made[2]["gate"]
    part = made[2]["registry"].plan.folds[0].forward.window
    check_epoch_window(gate, part)
    with pytest.raises(ValueError, match="risk anchor differs"):
        check_epoch_window(gate, replace(part, start=part.start + 1))
    # Older carry records remain decodable with the original schema and digest.
    legacy = replace(week_link, risk_anchor_ms=None)
    assert json.loads(legacy.to_json())["schema"] == "carried-risk-v2"
    assert CarriedRisk.from_json(legacy.to_json()) == legacy
    malformed = json.loads(week_link.to_json())
    for bad in (None, True, -1):
        with pytest.raises(ValueError, match="carried risk"):
            CarriedRisk.from_json(json.dumps(malformed | {"risk_anchor_ms": bad}))

    # An altered idle gate must not authorize a calendar reset.
    prior = made[1]
    idle_gate = prior["gate"]
    book = made[2]["gate"].policy.book

    def opening(destination=book, now=starts[2]):
        return authenticate_opening(
            prior["registry"], prior["attempt"], expected_tip=receipts[1].tip,
            artifacts=prior["artifacts"], book=destination, prior_gate=idle_gate, now=now)

    assert opening() == week_link
    with pytest.raises(ValueError, match="changed risk calendar"):
        opening(replace(book, contract=replace(book.contract, calendar="altered")))
    with pytest.raises(ValueError, match="unknown risk session"):
        opening(now=windows[-1]["end"])
    with idle_gate._transaction() as db:
        db.execute("INSERT INTO audit(reason,at) VALUES(?,?)", ("unexpected", starts[1]))
    with pytest.raises(ValueError, match="idle store evidence"):
        opening()


@pytest.mark.parametrize("prior_path", ["idle", "gain", "loss"])
@pytest.mark.parametrize("new_week", [False, True])
def test_delayed_first_signal_uses_authenticated_risk_period(tmp_path, prior_path, new_week):
    from grog.v2.cycle_history import read_history
    from grog.v2.risk import Snapshot
    from grog.v2.trial_run import opening_snapshot

    first = 3 * H
    second = first + 101 * H
    third = second + 99 * H
    end = second + 101 * H
    sessions = (SessionWindow(first, second, first + 100 * H + 10),
                SessionWindow(second, third, third - 100),
                SessionWindow(third, end, second + 100 * H + 10))
    periods = ((0, 0), (0, 0), (1, int(new_week)))
    common = dict(contract_id="C1", contract_from=first, contract_until=end,
                  calendar=sessions, periods=periods, phase=Phase.FORWARD)
    prior = args_for(tmp_path / "prior", origin=first, breakout=prior_path != "idle",
                     closeout=prior_path != "idle",
                     closeout_bid=200 if prior_path == "gain" else 112, **common)
    receipt = run_trial(**prior)
    assert receipt.outcome is Outcome.COMPLETE
    body = _body(prior, receipt)
    cash = Fraction(body.get("cash", prior["gate"].policy.book.initial))
    if prior_path == "gain":
        assert cash > GENESIS
    elif prior_path == "loss":
        assert cash < GENESIS
    else:
        assert body["reason"] == "no signal" and cash == GENESIS
    carried_from = dict(registry=prior["registry"], attempt=prior["attempt"], receipt=receipt,
                        artifacts=prior["artifacts"], gate=prior["gate"], now=second)
    q, args = setup(tmp_path / "later", origin=second, initial=_money(cash), checked=True,
                    closeout=True, carried_from=carried_from, **common)
    del args["checked"]
    args["artifacts"] = tmp_path / "later" / "artifacts"
    args["artifacts"].mkdir()
    link = args["gate"].carried()
    assert link.risk_anchor_ms == second
    assert link.daily_base == link.weekly_base == 10_000_000
    assert args["snapshot"].observed >= third
    derived = opening_snapshot(args["gate"].policy, args["ledger"], q,
                               q.stamp.received_time_ms, side="BUY", carried=link)
    assert derived.daily_base == link.cash
    assert derived.weekly_base == (link.cash if new_week else link.weekly_base)
    assert derived.peak == link.peak
    # Exercise both claim shapes: the original anchored pair, and a caller
    # snapshot already independently derived at the actual decision.
    if new_week:
        args["snapshot"] = derived
    result = run_trial(**args)
    terminal = _body(args, result)
    gate = args["gate"]
    assert result.outcome is Outcome.COMPLETE and gate.status().attempts == 1
    assert terminal["position"] == 0 and not gate.status().halted
    units = exact_units(_money(cash), gate.policy.book.quantum)
    expected = (units, units if new_week else 10_000_000)
    assert gate.carried() == link
    with gate._transaction() as db:
        raw, created = db.execute("SELECT snapshot,created FROM intents").fetchone()
        assert db.execute("SELECT daily_base,weekly_base FROM control").fetchone() == (
            link.daily_base, link.weekly_base)
    decision = Snapshot(**json.loads(raw))
    assert created == args["snapshot"].observed and created >= third
    assert (decision.daily_base, decision.weekly_base) == expected
    assert decision.equity == units and decision.peak == link.peak
    history = read_history(gate, expected_tip=terminal["archive"])
    assert history.cycles[0].closed.snapshot == decision
    assert Fraction(terminal["economics"]["opening"]) == cash
    assert terminal["cost_explanation"]["reconciliation_residual"] == "0"

    # Archive verification must use the immutable original carry, not accept
    # an arbitrary rewrite of the control's original baselines.
    with gate._transaction() as db:
        db.execute("UPDATE control SET daily_base=daily_base+1")
    with pytest.raises(ValueError, match="opening carry controls"):
        read_history(gate, expected_tip=terminal["archive"])


@pytest.mark.parametrize(("change", "reason"), [
    ("bases", "opening fixture bases"),
    ("quote", "quote mismatch"),
    ("peak", "baseline continuity"),
])
def test_delayed_first_entry_rejects_unverified_snapshot_facts(tmp_path, change, reason):
    from hashlib import sha256

    first = 3 * H
    second = first + 101 * H
    third = second + 99 * H
    end = second + 101 * H
    sessions = (SessionWindow(first, second, first + 100 * H + 10),
                SessionWindow(second, third, third - 100),
                SessionWindow(third, end, second + 100 * H + 10))
    common = dict(contract_id="C1", contract_from=first, contract_until=end,
                  calendar=sessions, periods=((0, 0), (0, 0), (1, 1)),
                  phase=Phase.FORWARD)
    prior = args_for(tmp_path / "prior", origin=first, closeout=True, closeout_bid=200, **common)
    receipt = run_trial(**prior)
    assert receipt.outcome is Outcome.COMPLETE
    cash = Fraction(_body(prior, receipt)["cash"])
    prior_link = dict(registry=prior["registry"], attempt=prior["attempt"], receipt=receipt,
                      artifacts=prior["artifacts"], gate=prior["gate"], now=second)
    args = args_for(tmp_path / "later", origin=second, initial=_money(cash),
                    closeout=True, carried_from=prior_link, **common)
    snap = args["snapshot"]
    if change == "bases":
        altered = replace(snap, daily_base=snap.daily_base + 1)
    elif change == "quote":
        altered = replace(snap, quote_observed=snap.quote_observed - 1)
    else:
        altered = replace(snap, peak=snap.peak + 1)
    args["snapshot"] = altered
    result = run_trial(**args)
    terminal = _body(args, result)
    gate = args["gate"]
    assert result.outcome is Outcome.FAILED and gate.status().halted
    assert terminal["error_digest"] == sha256(reason.encode()).hexdigest()
    assert gate.status().attempts == 0
    with gate._transaction() as db:
        assert not db.execute("SELECT 1 FROM intents").fetchone()
