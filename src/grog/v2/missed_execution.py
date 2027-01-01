"""Submitted-entry coverage only; never book a hypothetical missed profit or loss."""


_PHASES = frozenset({"FILLED", "CANCELLED", "EXPIRED", "REJECTED"})
_FIELDS = ("token", "side", "requested", "filled", "phase")


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def missed_entries(rows):
    """Count definitive unfilled quantity, independent of cash and counterfactuals."""
    _require(type(rows) in (tuple, list), "missed entry rows")
    seen = set()
    entries = []
    requested = filled = full = partial = unfilled = 0
    for row in rows:
        _require(type(row) is dict and set(_FIELDS) <= row.keys(), "missed entry row")
        entry = {key: row[key] for key in _FIELDS}
        token, side, qty, done, phase = (entry[k] for k in _FIELDS)
        _require(type(token) is str and token and token not in seen, "missed entry identity")
        seen.add(token)
        _require(type(side) is int and side in (-1, 1), "missed entry side")
        _require(type(qty) is int and type(done) is int and 0 <= done <= qty <= (1 << 63) - 1
                 and qty > 0, "missed entry quantity")
        _require(type(phase) is str and phase in _PHASES
                 and (phase == "FILLED") == (done == qty)
                 and (phase != "REJECTED" or done == 0), "missed entry terminal")
        requested += qty
        filled += done
        full += done == qty
        partial += 0 < done < qty
        unfilled += done == 0
        entries.append({**entry, "missed_steps": qty - done})
    missed = requested - filled
    return dict(scope="submitted-entry-quantity", rows=entries, submitted=len(entries),
                full=full, partial=partial, unfilled=unfilled, requested_steps=requested,
                filled_steps=filled, missed_steps=missed,
                opportunity_net=None if missed else "0",
                opportunity_basis="unpriced-counterfactual" if missed else "no-unfilled-quantity",
                opportunity_in_cash=False, qualified=False)


def archived_missed_entries(history):
    return missed_entries(tuple(dict(token=row.closed.proof.token,
                                     side=1 if row.closed.request.side == "BUY" else -1,
                                     requested=row.closed.request.quantity,
                                     filled=row.closed.proof.filled,
                                     phase=row.closed.proof.phase)
                                for row in history.cycles))


def verify_missed_entries(shown, execution, attribution):
    """Reconcile report totals against unique actual entry-fill quantities and counts."""
    _require(type(shown) is dict and type(execution) is dict
             and type(attribution) is list, "missed entry evidence")
    found = missed_entries(shown.get("rows"))
    _require(shown == found, "missed entry summary")
    _require(all(type(execution.get(k)) is int and execution[k] == found[k]
                 for k in ("submitted", "full", "partial", "unfilled")), "missed entry counts")
    actual = {}
    for row in attribution:
        if row["action"] == "ENTRY":
            key = row["token"], row["side"]
            actual[key] = actual.get(key, 0) + row["quantity"]
    expected = {(r["token"], r["side"]): r["filled"] for r in found["rows"] if r["filled"]}
    _require(actual == expected, "missed entry fills")
    return found
