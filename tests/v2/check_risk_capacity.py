"""Independent exhaustive integer budgets for the synthetic B2b policy."""

import random
from dataclasses import replace

from test_risk import ORDER, P, S, assess, capacity


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rng = random.Random(731260)
    checked = 0
    for _ in range(400):
        gap = rng.randint(1, 100)
        fee = rng.randint(1, 900)
        buffer = rng.randint(0, 1000)
        p = replace(P, gap_ticks=gap, round_trip_fee=fee, buffer=buffer)
        equity = rng.randint(9000000, 10000000)
        side = rng.choice(["BUY", "SELL"])
        price = rng.randint(3000, 300000)
        distance = rng.randint(2, 2500)
        o = replace(
            ORDER,
            side=side,
            adverse_entry=price,
            stop=price + (-distance if side == "BUY" else distance),
        )
        s = replace(
            S,
            equity=equity,
            peak=equity + rng.randint(0, 450000),
            liquidity=rng.randint(0, 50),
            daily_base=equity + rng.randint(0, 110000),
            weekly_base=equity + rng.randint(0, 200000),
            bid=price - int(side == "BUY"),
            ask=price + int(side == "SELL"),
            available_margin=rng.randint(0, 2000000),
            margin_used=rng.randint(0, 1000000),
            other_risk=rng.randint(0, 25000),
        )
        maximum = 0
        budget = min(
            equity // 400,
            equity // 200 - s.other_risk,
            equity - (s.daily_base * 99 + 99) // 100 - s.other_risk,
            equity - (s.weekly_base * 98 + 99) // 100 - s.other_risk,
            equity - (s.peak * 95 + 99) // 100 - s.other_risk,
        )
        for n in range(1, 101):
            stress = n * (10 * (distance + gap) + fee)
            gross = n * 10 * s.ask
            margin = max(gross // 10, n * 2500)
            ok = (
                stress <= budget
                and gross <= equity
                and margin <= min(equity // 5 - s.margin_used, s.available_margin - buffer)
                and n <= s.liquidity
            )
            if ok:
                maximum = n
            try:
                r = assess(p, replace(o, quantity=n), s, 1000)
            except ValueError:
                assert not ok
            else:
                assert ok and (r.risk, r.notional, r.margin) == (stress, gross, margin)
            checked += 1
        assert capacity(p, o, s, 1000) == maximum
    print(checked, "checks; 400 maximum sizes matched")


if __name__ == "__main__":
    main()
