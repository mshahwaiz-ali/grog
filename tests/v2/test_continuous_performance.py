from decimal import Decimal
from fractions import Fraction

import pytest

from grog.v2.continuous_performance import _daily_returns, _join_eligibility, daily_risk_ratios


def test_exact_daily_ratios():
    values = (Fraction(1, 50), Fraction(-1, 100)) * 10
    result = daily_risk_ratios(values)
    assert result["mean_daily"] == "1/200"
    assert result["sample_variance"] == "9/38000"
    assert result["downside_second_moment"] == "1/20000"
    assert abs(Decimal(result["sharpe"]) ** 2 - Decimal("26.6")) < Decimal("1e-24")
    assert abs(Decimal(result["sortino"]) ** 2 - Decimal(126)) < Decimal("1e-24")
    negative = daily_risk_ratios(tuple(-r for r in values))
    assert Decimal(negative["sharpe"]) < 0 and Decimal(negative["sortino"]) < 0
    assert not result["qualified"]


def test_zero_short_and_missing_ratios():
    zeros = daily_risk_ratios((Fraction(0),) * 20)
    assert zeros["sharpe"] is zeros["sortino"] is None
    assert zeros["sharpe_reason"] == "zero sample variance"
    assert zeros["sortino_reason"] == "zero downside deviation"
    wins = daily_risk_ratios((Fraction(1, 100),) * 20)
    assert wins["sharpe"] is wins["sortino"] is None
    assert daily_risk_ratios((Fraction(0),) * 19)["sharpe_reason"].startswith("fewer")
    missing = daily_risk_ratios((Fraction(0),) * 20, unavailable="missing")
    assert missing["sharpe"] is missing["sortino"] is None
    assert missing["sharpe_reason"] == missing["sortino_reason"] == "missing"
    with pytest.raises(ValueError, match="exact daily returns"):
        daily_risk_ratios((0.1,) * 20)


def _day(start, opening, closing, *, complete=True):
    return dict(start=start, end=start + 10, opening=str(opening), closing=str(closing),
                return_fraction=str(Fraction(closing - opening, opening)),
                complete_scheduled_period=complete)


def test_complete_days_include_idle_and_compound_without_reset():
    reports = [{"days": [_day(0, 100, 110), _day(86_400_000, 110, 110)]},
               {"days": [_day(172_800_000, 110, 100)]}]
    assert _daily_returns(reports) == ((Fraction(1, 10), Fraction(0), Fraction(-1, 11)), None)
    reports[1]["days"][0] = _day(172_800_000, 100, 100)
    with pytest.raises(ValueError, match="daily cash continuity"):
        _daily_returns(reports)


@pytest.mark.parametrize("day,reason", [
    (_day(20, 110, 100), "ambiguous"),
    (_day(86_400_000, 110, 100, complete=False), "incomplete"),
    (None, "missing"),
])
def test_withhold_incomplete_or_duplicate_risk_days(day, reason):
    reports = [{"days": [_day(0, 100, 110)]}, {"days": [day] if day else None}]
    values, why = _daily_returns(reports)
    assert values == () and reason in why


def test_eligible_idle_requires_actual_financial_session_evidence():
    eligibility = {"sessions": [dict(start=0, end=10, eligible_bars=1),
                                dict(start=20, end=30, eligible_bars=1)]}
    report = _join_eligibility(eligibility, {"sessions": [dict(start=0, end=10, idle=True)]})
    assert [r["idle"] for r in report["sessions"]] == [True, None]
    assert report["observed_eligible_idle_sessions"] == 1
    assert not report["idle_coverage_complete"]
