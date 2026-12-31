"""One sparse eight-fold synthetic H1 development probe. No external data."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from test_research_input import H, source_for
from test_trial_study import roster

from grog.v2.strategy import SessionWindow
from grog.v2.trial_report import study_report
from grog.v2.trial_study import run_study


def main():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        start = perf_counter()
        registry, tip, execute, options = roster(root, folds=8)
        registered = perf_counter()
        tip, inventory = run_study(registry, tip, execute, **options)
        completed = perf_counter()
        calendar = tuple(SessionWindow(t, t + 101 * H, t + 100 * H + 10)
                         for t in range(0, 16 * 102 * H, 102 * H))
        source = source_for(b"", calendar, fees="aggregate-half-up-v1", tax="zero-v1",
                            settlement="variation-v1", margin="fixed-v1")
        report = study_report(registry, tip, artifacts=options["artifacts"], source=source,
                              calendar=calendar)
        reported = perf_counter()
        assert inventory.attempts == inventory.cells == inventory.complete == 32
        assert report["verdict"] == "INSUFFICIENT" and not report["qualified"]
        assert len(report["forward"]) == 2
        for series in report["forward"]:
            assert series["complete"] and len(series["fold_estimates"]) == 8
            assert series["intervals"] is None
        for row in report["cells"]:
            if row["primary"]:
                assert row["economics"]["net"] == "-39/5"
            else:
                assert row["reason"] == "no signal"
        size = sum((root / f"{i}-{phase}" / "development" / part.digest).stat().st_size
                   for i, fold in enumerate(registry.plan.folds)
                   for phase, part in (("TRAIN", fold.train), ("FORWARD", fold.forward)))
        # Linux process high-water mark excludes the launching shell's prior peak.
        status = Path("/proc/self/status").read_text().splitlines()
        peak = next(int(line.split()[1]) for line in status if line.startswith("VmHWM:"))
        print("cells", inventory.cells, "development_bytes", size,
              "setup_s", round(registered - start, 3),
              "replay_and_inventory_s", round(completed - registered, 3),
              "report_s", round(reported - completed, 3),
              "rss_KiB", peak,
              "inventory_digest", inventory.digest)


if __name__ == "__main__":
    main()
