"""One causal synthetic account per strategy and scenario. No caller continuity flag."""

import json
import sqlite3
from contextlib import closing
from fractions import Fraction

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book, Fact, project
from grog.v2.domain import _digest
from grog.v2.research_input import contract_boundary
from grog.v2.risk import _require, through_floor

_PIN = frozenset("0123456789abcdef")
_TEMPLATE_FIELDS = (
    "schema", "protocol", "source_tree", "lock", "calendar", "seed", "genesis_equity",
    "account", "evidence", "qualified", "predecessor_rule", "pins", "chains",
)


def _pin(value):
    _require(type(value) is str and len(value) == 64 and set(value) <= _PIN, "chain pin")


def _money(value):
    _require(type(value) is str, "chain money")
    number = Fraction(value)
    _require(str(number) == value and number > 0, "chain money")
    return number


def _window(item):
    fields = {"id", "phase", "start", "end", "contract"}
    _require(set(item) in (fields, fields | {"capacity"},
                           fields | {"capacity", "scoring_cell"}), "chain window")
    if "scoring_cell" in item:
        _pin(item["scoring_cell"])
        _require(item["phase"] == "FORWARD", "linked scoring window")
    start, end = item["start"], item["end"]
    _require(type(start) is int and type(end) is int and 0 <= start < end, "chain window")
    _require(item["phase"] in ("TRAIN", "FORWARD"), "chain phase")
    _require(type(item["id"]) is str and item["id"] and type(item["contract"]) is str, "window")
    # Keep old templates readable without manufacturing an execution budget.
    window = dict(item)
    if "capacity" in item:
        from grog.v2.path_exercise import window_capacity

        window["capacity"] = window_capacity(item["capacity"])
    return window


def make_template(body):
    """Freeze the roster before any result. Future window cash is not an input."""
    _require(type(body) is dict and set(body) == set(_TEMPLATE_FIELDS), "template")
    _require(body["schema"] == "study-template-v1", "template")
    _require(body["evidence"] == "SYNTHETIC" and body["qualified"] is False, "template")
    _require(body["predecessor_rule"] == "immediate-prior-forward-v1", "predecessor rule")
    for name in ("protocol", "source_tree", "lock", "calendar"):
        _pin(body[name])
    _require(type(body["seed"]) is int and body["seed"] >= 0, "seed")
    _money(body["genesis_equity"])
    _require(type(body["account"]) is str and body["account"], "account")
    pins = {}
    _require(type(body["pins"]) is dict and body["pins"], "template pins")
    for name in sorted(body["pins"]):
        spec = body["pins"][name]
        _require(set(spec) == {"class", "label", "value"}, "pin")
        _require(spec["class"] in ("verified-content", "placeholder"), "pin class")
        _require(spec["label"] in ("synthetic-fixture", "content"), "pin label")
        _pin(spec["value"])
        pins[name] = dict(spec)
    _require(type(body["chains"]) in (tuple, list) and body["chains"], "template chains")
    chains, seen = [], set()
    for chain in body["chains"]:
        _require(set(chain) == {"strategy", "scenario", "account", "profile", "windows"},
                 "template chain")
        key = (chain["strategy"], chain["scenario"], chain["account"])
        _require(key not in seen and chain["scenario"] in ("BASE", "ADVERSE", "SEVERE"),
                 "template chain")
        _require(chain["account"] == body["account"], "template account")
        _pin(chain["strategy"])
        _pin(chain["profile"])
        windows = tuple(_window(item) for item in chain["windows"])
        ids = tuple(item["id"] for item in windows)
        _require(windows and ids == tuple(dict.fromkeys(ids)), "template windows")
        chains.append({"strategy": chain["strategy"], "scenario": chain["scenario"],
                       "account": chain["account"], "profile": chain["profile"],
                       "windows": windows})
        seen.add(key)
    frozen = {name: body[name] for name in _TEMPLATE_FIELDS}
    frozen["pins"] = pins
    frozen["chains"] = tuple(chains)
    return frozen, _digest(["study-template-v1", frozen])


class ChainLog:
    """Append-only bindings. Continuity is recomputed and is not a caller input."""

    def __init__(self, path):
        self.path = path

    @classmethod
    def create(cls, path, template):
        frozen, digest = make_template(template)
        if path.exists():
            raise ValueError("chain exists")
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE meta(id INTEGER PRIMARY KEY, template TEXT, tip TEXT)")
            db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, tip TEXT, body TEXT)")
            db.execute("INSERT INTO meta VALUES(1,?,?)", (canonical_json(frozen), digest))
            db.commit()
        return cls(path)

    def tip(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT tip FROM meta WHERE id=1").fetchone()[0]

    def template(self):
        with closing(sqlite3.connect(self.path)) as db:
            return self._template(db)

    def bind(self, spec, *, expected_tip, book, quote, supplied=None, previous=None):
        """Bind the realized opening before this window's observations are accepted."""
        state = self._replay()
        event = self._binding(state, spec, book, quote, supplied, previous)
        return self._append(event, expected_tip)

    def finish(self, spec, *, expected_tip, book, facts, marks, authenticated=None,
               contain_halt=False):
        state = self._replay()
        event = self._terminal(state, spec, book, facts, marks, authenticated)
        _require(type(contain_halt) is bool, "halt containment")
        if contain_halt:
            _require(event["phase"] == "FORWARD" and event["halted"] is True,
                     "halt containment")
            row = state["chains"][tuple(event["chain"])]
            event["blocked_suffix"] = [w["id"] for w in row["windows"][row["index"] + 1:]]
            _apply(state, event, expected_tip)
        return self._append(event, expected_tip)

    def block(self, spec, *, expected_tip, cause):
        state = self._replay()
        event = self._blocked(state, spec, cause)
        return self._append(event, expected_tip)

    def _record_incident(self, spec, *, expected_tip, receipt, risk):
        """Append one containment event covering the failed binding and its entire suffix."""
        state, _ = self.verified_trace(expected_tip)
        key = (spec["strategy"], spec["scenario"], spec["account"])
        row = state["chains"][key]
        event = {
            "schema": "study-incident-v1", "chain": list(key), "window": spec["window"],
            "receipt": receipt, "risk_at_record": risk,
            "blocked": [w["id"] for w in row["windows"][row["index"] + 1:]],
        }
        _apply(state, event, expected_tip)
        return self._append(event, expected_tip)

    def verify(self):
        state, tip = self._walk()
        _require(tip == self.tip(), "chain tip")
        return state

    def performance_curve(self, strategy, scenario):
        """Combined curve only for a complete, unhalted, recomputed forward path."""
        state = self.verify()
        chain = state["chains"][strategy, scenario, state["account"]]
        _require(chain["open"] is None and chain["index"] == len(chain["windows"]),
                 "partial path")
        _require(not chain["halted"] and not chain["blocked"], "incident path")
        _require(all(slot["status"] == "finished" for slot in chain["slots"]), "partial path")
        bases = [slot.get("risk_basis", "template") for slot in chain["slots"]]
        distinct = tuple(dict.fromkeys(bases))
        return {"schema": "synthetic-path-v1", "qualified": False, "strategy": strategy,
                "scenario": scenario, "slots": chain["slots"], "cash": str(chain["cash"]),
                "peak": str(chain["peak"]), "evidence": "SYNTHETIC",
                "mark_clock": chain["mark_clock"],
                "risk_basis": distinct[0] if len(distinct) == 1 else "mixed",
                "template_daily_base": chain["slots"][0]["daily_base"],
                "template_weekly_base": chain["slots"][0]["weekly_base"]}

    def confirmed_series(self):
        state = self.verify()
        found = []
        for (strategy, scenario, _account), chain in state["chains"].items():
            complete = (chain["open"] is None and not chain["halted"] and not chain["blocked"]
                        and chain["index"] == len(chain["windows"]))
            if complete:
                found.append((chain["profile"], strategy, scenario))
        return frozenset(found)

    def _template(self, db):
        raw = db.execute("SELECT template FROM meta WHERE id=1").fetchone()[0]
        body = json.loads(raw)
        _require(canonical_json(body) == raw, "template bytes")
        for chain in body["chains"]:
            chain["windows"] = tuple(chain["windows"])
        frozen, digest = make_template(body)
        _require(_digest(["study-template-v1", frozen]) == digest, "template digest")
        _require(canonical_json(frozen) == raw, "template bytes")
        return frozen

    def _append(self, payload, expected_tip):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            tip = db.execute("SELECT tip FROM meta WHERE id=1").fetchone()[0]
            _require(tip == expected_tip, "stale chain tip")
            seq = db.execute("SELECT count(*) FROM events").fetchone()[0] + 1
            nxt = _digest([tip, seq, payload])
            db.execute("INSERT INTO events VALUES(?,?,?)", (seq, nxt, canonical_json(payload)))
            changed = db.execute(
                "UPDATE meta SET tip=? WHERE id=1 AND tip=?", (nxt, expected_tip)
            ).rowcount
            _require(changed == 1, "stale chain tip")
            db.commit()
        return nxt

    def _replay(self):
        return self._walk()[0]

    def verified_trace(self, expected_tip):
        """Return a pinned chain snapshot for artifact-bound reporting."""
        _require(self.path.is_file() and not self.path.is_symlink(), "chain store")
        trace = []
        state, tip = self._walk(trace)
        _require(tip == expected_tip == self.tip(), "stale chain tip")
        return state, tuple(trace)

    def _walk(self, trace=None):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            template = self._template(db)
            tip = _digest(["study-template-v1", template])
            state = _genesis(template)
            rows = db.execute("SELECT seq,tip,body FROM events ORDER BY seq")
            for seq, stored, raw in rows:
                payload = json.loads(raw)
                _require(canonical_json(payload) == raw, "noncanonical chain event")
                tip = _digest([tip, seq, payload])
                _require(tip == stored, "chain history")
                _apply(state, payload, tip)
                if trace is not None:
                    trace.append((tip, payload))
            _require(tip == db.execute("SELECT tip FROM meta WHERE id=1").fetchone()[0],
                     "chain tip")
            return state, tip

    def _binding(self, state, spec, book, quote, supplied, previous):
        _require(state["placeholders"] is False, "placeholder pins")
        _require(type(book) is Book and type(spec) is dict, "child binding")
        _require("observations" not in spec and "quotes" not in spec, "early observations")
        key = (spec["strategy"], spec["scenario"], spec["account"])
        chain = state["chains"][key]
        _require(chain["open"] is None, "open binding")
        _require(not chain["halted"] and not chain["blocked"], "halted path")
        _require(chain["index"] < len(chain["windows"]), "roster complete")
        window = chain["windows"][chain["index"]]
        _require(spec["window"] == window["id"] and spec["phase"] == window["phase"],
                 "window order")
        _require((spec["start"], spec["end"]) == (window["start"], window["end"]), "window")
        _require(book.contract.grid.identity.contract_id == window["contract"], "destination")
        _require(book.contract.account_currency == book.contract.settlement_currency, "currency")
        _require(book.scope == spec["book_scope"] and type(spec["policy_key"]) is str
                 and spec["policy_key"], "policy binding")
        if chain["last_end"] is not None:
            _require(window["start"] >= chain["last_end"], "overlapping window")
        if window["phase"] == "TRAIN":
            _require(spec["predecessor"] is None, "train cannot fund forward")
        else:
            _require(chain["mark_clock"] == "longest-v2", "legacy mark clock")
            _require(spec["predecessor"] == chain["last_forward"], "stale parent")
            _require(Fraction(book.initial) == chain["cash"], "opening cash")
        if chain["contract"] not in (None, window["contract"]):
            _require(previous is not None, "contract transition")
            _require(previous.grid.identity.contract_id == chain["contract"],
                     "contract transition")
            require_transition(previous, book.contract)
        observed = spec.get("observed", window["start"])
        _require(type(observed) is int and window["start"] <= observed < window["end"],
                 "observation")
        snapshot = derive_snapshot(book, (), quote, spec["policy_key"], 0, observed)
        if supplied is not None:
            _require(supplied == snapshot, "snapshot oracle")
        _require(spec.get("scoring_cell") == window.get("scoring_cell"),
                 "scoring cell binding")
        provenance = {}
        for field in ("trial_claim", "opening_quote", "scoring_cell"):
            if field in spec:
                _pin(spec[field])
                provenance[field] = spec[field]
        return {"schema": "study-child-v1", "chain": list(key), "window": window["id"],
                **provenance,
                **({"capacity": window["capacity"]} if "capacity" in window else {}),
                "phase": window["phase"], "start": window["start"], "observed": observed,
                "predecessor": spec["predecessor"], "book_scope": book.scope,
                "policy_key": spec["policy_key"], "snapshot": snapshot,
                "contract": window["contract"]}

    def _terminal(self, state, spec, book, facts, marks, authenticated):
        _require(type(book) is Book and type(facts) is tuple and type(marks) is tuple, "terminal")
        key = (spec["strategy"], spec["scenario"], spec["account"])
        chain = state["chains"][key]
        binding = chain["open"]
        _require(binding is not None and binding["window"] == spec["window"], "missing binding")
        _require(book.scope == binding["book_scope"], "changed destination")
        _require(all(type(fact) is Fact and fact.fx is None for fact in facts), "fill FX")
        _require(spec["external_flow"] == "0", "external flow")
        _require(type(spec["halted"]) is bool and type(spec["reason"]) is str, "terminal status")
        rows = project(book, facts)
        opening = Fraction(book.initial)
        if binding["phase"] == "FORWARD":
            _require(chain["mark_clock"] == "longest-v2", "legacy mark clock")
            _require(opening == chain["cash"], "opening cash")
        cash = rows[-1].cash if rows else opening
        peak, peak_at, underwater = _marks(
            chain["peak"], chain["peak_at"], chain["underwater_ms"], binding["start"], marks,
            cash, opening=opening)
        if through_floor(cash, 95, peak):
            _require(spec["halted"], "inconsistent drawdown")
        from grog.v2.domain import exact_units

        template_daily, template_weekly = str(chain["daily"]), str(chain["weekly"])
        if authenticated is None:
            basis, carry = "template", None
        else:
            from grog.v2.risk import CarriedRisk

            opening = exact_units(book.initial, book.quantum)
            _require(type(authenticated) is CarriedRisk, "authenticated risk")
            _require(authenticated.cash == opening and authenticated.peak >= opening,
                     "authenticated cash")
            _require(authenticated.halted is False, "authenticated halt")
            basis, carry = "authenticated", {
                "source": "gate-carry", "cash": str(authenticated.cash),
                "peak": str(authenticated.peak), "daily_base": str(authenticated.daily_base),
                "weekly_base": str(authenticated.weekly_base),
                "halted": authenticated.halted, "rewarm": authenticated.rewarm,
            }
        return {"schema": "study-terminal-v1", "chain": list(key), "window": spec["window"],
                "phase": binding["phase"], "cash": str(cash), "peak": str(peak),
                "peak_at": peak_at, "underwater_ms": underwater, "mark_clock": "longest-v2",
                "halted": spec["halted"],
                "reason": spec["reason"], "contract": binding["contract"],
                "daily_base": template_daily, "weekly_base": template_weekly,
                "risk_basis": basis, "authenticated_risk": carry, "external_flow": "0"}

    def _blocked(self, state, spec, cause):
        key = (spec["strategy"], spec["scenario"], spec["account"])
        chain = state["chains"][key]
        _require(chain["open"] is None and chain["halted"], "unjustified block")
        _require(chain["index"] < len(chain["windows"]), "roster complete")
        window = chain["windows"][chain["index"]]
        _require(spec["window"] == window["id"] and type(cause) is str and cause, "block")
        return {"schema": "study-block-v1", "chain": list(key), "window": window["id"],
                "cause": cause, "cash": str(chain["cash"]), "peak": str(chain["peak"])}


def _genesis(template):
    cash = _money(template["genesis_equity"])
    chains = {}
    for chain in template["chains"]:
        key = (chain["strategy"], chain["scenario"], chain["account"])
        chains[key] = {
            "windows": chain["windows"], "profile": chain["profile"], "index": 0,
            "cash": cash, "peak": cash, "peak_at": None, "underwater_ms": 0,
            "mark_clock": "longest-v2",
            "daily": cash, "weekly": cash, "halted": False, "blocked": False,
            "last_end": None, "last_forward": None, "contract": None, "open": None,
            "slots": [], "train_cash": None,
        }
    placeholders = any(spec["class"] == "placeholder" for spec in template["pins"].values())
    return {"chains": chains, "account": template["account"], "placeholders": placeholders,
            "genesis": cash}


def _apply(state, event, tip):
    key = tuple(event["chain"])
    chain = state["chains"][key]
    kind = event["schema"]
    if kind == "study-child-v1":
        _require(chain["open"] is None, "open binding")
        window = chain["windows"][chain["index"]]
        _require(event.get("capacity") == window.get("capacity"), "capacity binding")
        _require(event.get("scoring_cell") == window.get("scoring_cell"),
                 "scoring cell binding")
        chain["open"] = event
        return
    if kind == "study-terminal-v1":
        _require(chain["open"] and chain["open"]["window"] == event["window"], "terminal order")
        window = chain["windows"][chain["index"]]
        suffix = event.get("blocked_suffix", [])
        if "blocked_suffix" in event:
            _require(event["phase"] == window["phase"] == "FORWARD"
                     and event["halted"] is True and type(suffix) is list
                     and suffix == [w["id"] for w in chain["windows"][chain["index"] + 1:]],
                     "halt containment suffix")
        basis = event.get("risk_basis", "template")
        carry = event.get("authenticated_risk", None)
        _require(basis in ("template", "authenticated"), "risk basis")
        if basis == "template":
            _require(carry is None, "authenticated risk")
        else:
            _require(type(carry) is dict and set(carry) == {
                "source", "cash", "peak", "daily_base", "weekly_base", "halted", "rewarm",
            } and carry["source"] == "gate-carry", "authenticated risk")
        slot = {"window": event["window"], "status": "finished", "tip": tip}
        slot.update({name: event[name] for name in (
            "cash", "peak", "peak_at", "underwater_ms", "halted", "reason", "contract",
            "daily_base", "weekly_base", "phase")})
        clock = event.get("mark_clock", "legacy-v1")
        _require(clock in ("legacy-v1", "longest-v2"), "mark clock")
        slot["mark_clock"] = clock
        slot["risk_basis"] = basis
        slot["authenticated_risk"] = carry
        if event["phase"] == "FORWARD":
            chain["mark_clock"] = clock
            chain["cash"] = _money(event["cash"])
            chain["peak"] = _money(event["peak"])
            chain["peak_at"] = event["peak_at"]
            chain["underwater_ms"] = event["underwater_ms"]
            chain["halted"] = event["halted"]
            chain["last_forward"] = tip
        else:
            chain["train_cash"] = event["cash"]
        chain["daily"] = _money(event["daily_base"])
        chain["weekly"] = _money(event["weekly_base"])
        chain["last_end"] = window["end"]
        chain["contract"] = event["contract"]
        chain["slots"].append(slot)
        chain["open"] = None
        chain["index"] += 1
        if suffix:
            chain["slots"].extend(dict(window=name, status="blocked", tip=tip,
                                       cause=event["reason"], halted_window=event["window"])
                                  for name in suffix)
            chain["blocked"] = True
            chain["index"] = len(chain["windows"])
        return
    if kind == "study-incident-v1":
        _apply_incident(chain, event, tip)
        return
    if kind == "study-block-v1":
        _require(chain["halted"] and chain["open"] is None, "unjustified block")
        _require(chain["index"] < len(chain["windows"]), "roster complete")
        window = chain["windows"][chain["index"]]
        _require(event["window"] == window["id"] and type(event["cause"]) is str
                 and event["cause"] and event["cash"] == str(chain["cash"])
                 and event["peak"] == str(chain["peak"]), "blocked window")
        chain["blocked"] = True
        chain["slots"].append({"window": event["window"], "status": "blocked", "tip": tip,
                               "cause": event["cause"], "cash": event["cash"],
                               "peak": event["peak"]})
        chain["index"] += 1
        chain["last_end"] = window["end"]
        return
    raise ValueError("chain event")


def _apply_incident(chain, event, tip):
    """Keep only verified prefix money. An incident is never a financial terminal."""
    _require(set(event) == {"schema", "chain", "window", "receipt", "risk_at_record", "blocked"},
             "incident event")
    binding = chain["open"]
    _require(binding is not None and binding["phase"] == "FORWARD" and not chain["halted"]
             and not chain["blocked"] and chain["index"] < len(chain["windows"]),
             "missing incident binding")
    window = chain["windows"][chain["index"]]
    suffix = [w["id"] for w in chain["windows"][chain["index"] + 1:]]
    _require(event["window"] == binding["window"] == window["id"]
             and event["blocked"] == suffix, "incident window order")
    receipt, risk = event["receipt"], event["risk_at_record"]
    _require(type(receipt) is dict and set(receipt) == {
        "attempt", "registry", "artifact", "claim", "outcome", "reason",
    } and receipt["outcome"] == "FAILED" and type(receipt["reason"]) is str
        and receipt["reason"] and receipt["claim"] == binding.get("trial_claim"),
        "incident receipt")
    for field in ("attempt", "registry", "artifact", "claim"):
        _pin(receipt[field])
    _require(type(risk) is dict and set(risk) == {
        "state", "reserved_units", "attempts", "halted", "store",
    } and risk["halted"] is True and type(risk["state"]) is str and risk["state"]
        and all(type(risk[k]) is int and risk[k] >= 0 for k in ("reserved_units", "attempts")),
        "incident risk")
    _pin(risk["store"])
    chain["slots"].append(dict(window=event["window"], status="incident", tip=tip,
                               reason=receipt["reason"], receipt=receipt, risk_at_record=risk))
    chain["slots"].extend(dict(window=name, status="blocked", tip=tip,
                               cause=receipt["reason"], incident_window=event["window"])
                          for name in suffix)
    chain["halted"] = True
    chain["blocked"] = bool(suffix)
    chain["open"] = None
    chain["index"] = len(chain["windows"])


def _marks(peak, peak_at, underwater, start, marks, cash, *, opening):
    """Carry the latest high-water time and the longest historical underwater period."""
    _require(marks, "marks")
    current = peak
    seen = peak_at if peak_at is not None else start
    last = start
    equity = opening
    for at, value in marks:
        _require(type(at) is int and at >= last, "stale mark")
        previous = equity
        equity = value if type(value) is Fraction else Fraction(value)
        if equity < current or previous < current:
            underwater = max(underwater, at - seen)
        if equity >= current:
            current, seen = equity, at
        last = at
    _require(equity == cash, "mark cash")
    return current, seen, underwater


def derive_snapshot(book, facts, quote, policy_key, reservations, at):
    """Ledger, quote and reservations known at the decision. No supplied future list."""
    _require(type(book) is Book and type(facts) is tuple, "snapshot")
    _require(type(at) is int and type(reservations) is int and reservations >= 0, "snapshot")
    _require(type(quote) is dict and type(quote.get("available")) is int, "missing observation")
    _require(quote["available"] <= at and type(quote["bid"]) is int and type(quote["ask"]) is int
             and quote["bid"] < quote["ask"], "quote")
    rows = project(book, facts)
    if rows:
        statement = rows[-1]
        _require(statement.margin == abs(statement.position) * Fraction(book.margin_per_step),
                 "margin")
        cash, position = statement.cash, statement.position
    else:
        cash, position = Fraction(book.initial), 0
    return {"cash": str(cash), "position": position, "bid": quote["bid"], "ask": quote["ask"],
            "reserved": reservations, "policy": policy_key, "at": at,
            "currency": book.contract.account_currency}


def require_transition(previous, current):
    """Keep the overlap veto. A later contract rewarms and does not reset cash."""
    found = contract_boundary(previous, current)
    _require(found["flat"] is True and found["rewarm"] is True and found["cash"] == "continuous",
             "contract transition")
    return found
