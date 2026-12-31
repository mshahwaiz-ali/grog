"""Independent deterministic conservation check for synthetic USD statements."""

import random
from fractions import Fraction

from test_accounting import B, Kind, fact

from grog.v2.accounting import project


def main():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    rng = random.Random(260731)
    checks = 0
    for _case in range(200):
        orders = []
        side = rng.choice((-1, 1))
        qty = 0
        for i in range(1, 41):
            ticks = rng.randrange(9000, 11000)
            if qty and i % 7 == 0:
                orders.append(fact(i, price=ticks, kind=Kind.SETTLE))
                continue
            size = rng.randint(-qty, 10 - qty)
            if not size:
                size = -1 if qty else 1
            qty += size
            orders.append(fact(i, side * size, ticks, f"0.{rng.randrange(0, 30):03d}"))
        if qty:
            orders.append(fact(41, -qty * side, 10100, ".015"))
        signed_cost = balance = fee_mills = 0
        for event, row in zip(orders, project(B, orders), strict=True):
            signed_cost += event.steps * event.ticks
            balance += event.steps
            fee_mills += int(event.fee * 1000)
            expected_fee = Fraction((fee_mills + 5) // 10, 100)
            value = balance * (10000 if balance > 0 else 10001) - signed_cost
            expected = 100000 + Fraction(value, 10) - expected_fee
            mark = row.mark(B, 10000, 10001, event.at)
            assert (row.position, mark.equity, mark.free) == (
                balance,
                expected,
                expected - 25 * abs(balance),
            )
            checks += 1
        assert row.position == 0 and row.cash == expected
    print(f"200 seeded paths, {checks} independently reconciled rows, 0 discrepancies")


if __name__ == "__main__":
    main()
