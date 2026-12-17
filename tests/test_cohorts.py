"""Independent Python oracle, edge cases, and reproducible example artifacts."""

import csv
import random
import tempfile
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree

from analyze import ROOT, Cohort, analyze, report
from demo import generate


def reference(sales, events, cutoff, days, pooled):
    """Compute per returned unit; deliberately avoid SQL and datetime strings."""
    sold = Counter()
    returned = Counter()
    open_units = Counter()
    available = Counter()
    by_event = Counter()
    index = {(order, sku): when for order, sku, when, _ in sales}

    def group(when, sku):
        return when.isoformat()[:7], "ALL" if pooled else sku

    for order, sku, when, qty in sales:
        if when <= cutoff:
            key = group(when, sku)
            sold[key] += qty
            if when + timedelta(days=days) > cutoff:
                open_units[key] += qty
                available[key] += qty
    for _, order, sku, when, qty in events:
        purchase = index[order, sku]
        if when <= cutoff and (when - purchase).days <= days:
            key = group(purchase, sku)
            returned[key] += qty
            by_event[group(when, sku)] += qty
            if purchase + timedelta(days=days) > cutoff:
                available[key] -= qty
    return [Cohort(*key, sold[key], returned[key], open_units[key], available[key], by_event[key])
            for key in sorted(sold)]


class Fixture(unittest.TestCase):
    def setUp(self):
        # Put scratch files outside the tracked examples.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)

    def write(self, sales, events):
        for file, header, rows in (
            ("sales.csv", "order_id sku ordered_on units", sales),
            ("returns.csv", "event_id order_id sku returned_on units", events),
        ):
            with (self.data / file).open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header.split())
                writer.writerows(rows)

    def test_controlled_volume_shock(self):
        rows, monthly, ledger = analyze(ROOT / "data", "2025-05-15")
        self.assertEqual([c.observed for c in monthly], [0.1, 0.1, 0.1, 0.08])
        self.assertEqual([c.calendar_ratio for c in monthly], [0, 0.1, 1 / 30, 0.3])
        self.assertEqual(ledger, {"counted": 116, "future": 4})
        self.assertEqual(monthly[-1].upper, 0.28)
        self.assertEqual([r.observed for r in rows[:2]], [0.05, 0.15])
        _, later, _ = analyze(ROOT / "data", "2025-05-25")
        self.assertEqual({c.status for c in later}, {"mature"})
        self.assertEqual({c.observed for c in later}, {0.1})

    def test_artifacts_match_source(self):
        generate(self.data)
        report(self.data, self.data, "2025-05-15", 30)
        for path in ["data/sales.csv", "data/returns.csv", "examples/cohorts.svg",
                     "examples/monthly.csv", "examples/by_sku.csv"]:
            self.assertEqual((ROOT / path).read_bytes(), (self.data / Path(path).name).read_bytes())
        ElementTree.parse(self.data / "cohorts.svg")

    def test_partial_returns_do_not_duplicate_sales(self):
        self.write([("A", "S", "2024-02-29", 5)], [
            ("r1", "A", "S", "2024-02-29", 1),
            ("r2", "A", "S", "2024-03-30", 2),
            ("r3", "A", "S", "2024-03-31", 1),
        ])
        _, (early,), _ = analyze(self.data, "2024-03-29")
        self.assertEqual((early.sold, early.returned, early.still_returnable), (5, 1, 4))
        _, (final,), _ = analyze(self.data, "2024-03-30")
        self.assertEqual((final.status, final.observed, final.upper), ("mature", 0.6, 0.6))
        _, _, ledger = analyze(self.data, "2024-04-01")
        self.assertEqual(ledger, {"counted": 3, "late": 1})

    def test_staggered_windows(self):
        self.write([("a", "K", "2025-01-01", 80), ("b", "K", "2025-01-28", 20)],
                   [("r1", "b", "K", "2025-01-30", 3)])
        _, (c,), _ = analyze(self.data, "2025-02-08")
        self.assertEqual((c.open_units, c.still_returnable), (20, 17))
        self.assertEqual((c.observed, c.upper), (0.03, 0.20))

    def test_pooled_rates_and_sku_turnover(self):
        self.write([("x", "A", "2025-01-30", 30), ("x", "B", "2025-01-30", 10),
                    ("z", "C", "2025-02-02", 2)],
                   [("r", "x", "B", "2025-02-01", 10)])
        _, (jan, feb), _ = analyze(self.data, "2025-04-03")
        self.assertEqual(jan.observed, 0.25)
        self.assertEqual(feb.calendar_ratio, 5.0)
        self.assertEqual(feb.observed, 0)

    def test_day_zero_and_future_orders(self):
        self.write([("x", "A", "2025-04-01", 2), ("y", "A", "2025-04-03", 7)],
                   [("r", "x", "A", "2025-04-01", 1)])
        _, (c,), _ = analyze(self.data, "2025-04-01", 0)
        self.assertEqual((c.sold, c.returned, c.status), (2, 1, "mature"))

    def test_one_order_cannot_span_multiple_dates(self):
        for second_date in ("2025-01-31", "2025-02-01"):
            self.write([("x", "A", "2025-01-30", 1), ("x", "B", second_date, 2)], [])
            with self.subTest(second_date=second_date), self.assertRaisesRegex(
                ValueError, "conflicting order dates"
            ):
                analyze(self.data, "2025-01-31")

    def test_invalid_input_fails_closed(self):
        s = ("A", "N", "2025-01-02", 2)
        r = ("r", "A", "N", "2025-01-03", 1)
        for sales, events in [
            ([], []), ([s, s], []), ([s], [r, r]),
            ([s], [("f", "A", "X", "2025-01-03", 1)]),
            ([s], [("f", "A", "N", "2025-01-01", 1)]),
            ([s], [r, ("f", "A", "N", "2025-01-08", 2)]),
            ([(s[0], s[1], s[2], 0)], []), ([(s[0], s[1], s[2], "1.5")], []),
            ([("=BAD", "N", "2025-01-02", 1)], []),
            ([("A", "N", "2025-02-29", 1)], []),
        ]:
            with self.subTest(sales=sales, events=events), self.assertRaises(ValueError):
                self.write(sales, events)
                analyze(self.data, "2025-01-04")

    def test_snapshot_parameters_and_missing_columns(self):
        self.write([("a", "s", "2025-01-01", 3)], [])
        for cutoff, days in [("20250101", 30), ("2025-01-01", -1), ("2025-01-01", 1.5)]:
            with self.subTest(cutoff=cutoff, days=days), self.assertRaises(ValueError):
                analyze(self.data, cutoff, days)
        (self.data / "sales.csv").write_text("order_id,sku,units\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "expected columns"):
            analyze(self.data, "2025-02-01")

    def test_fully_returned_open_line_and_same_sku_group(self):
        self.write([("a", "K", "2025-04-01", 4), ("b", "K", "2025-04-28", 6)],
                   [("first", "b", "K", "2025-04-29", 6)])
        _, (c,), _ = analyze(self.data, "2025-05-03")
        self.assertEqual((c.open_units, c.still_returnable), (6, 0))
        self.assertEqual((c.observed, c.upper, c.status), (0.6, 0.6, "open"))

    def test_seeded_random_ledger_against_python(self):
        rng = random.Random(1301)
        start = date(2023, 12, 1)
        sales = []
        events = []
        for order in range(100):
            when = start + timedelta(days=rng.randrange(100))
            for sku in rng.sample(["A", "B", "C"], rng.randint(1, 3)):
                qty = rng.randint(1, 8)
                sales.append((order, sku, when, qty))
                for _ in range(rng.randint(0, qty)):
                    day = when + timedelta(days=rng.randrange(45))
                    events.append((len(events), order, sku, day, 1))
        rng.shuffle(events)
        self.write(sales, events)
        for days in (0, 7, 30, 45):
            previous = {}
            for offset in (16, 31, 62, 91, 114, 150):
                cutoff = start + timedelta(days=offset)
                rows, monthly, _ = analyze(self.data, cutoff.isoformat(), days)
                self.assertEqual(rows, reference(sales, events, cutoff, days, False))
                self.assertEqual(monthly, reference(sales, events, cutoff, days, True))
                for c in monthly:
                    self.assertTrue(0 <= c.observed <= c.upper <= 1)
                    if c.month in previous and previous[c.month].sold == c.sold:
                        self.assertGreaterEqual(c.observed, previous[c.month].observed)
                        self.assertLessEqual(c.upper, previous[c.month].upper)
                    previous[c.month] = c


if __name__ == "__main__":
    unittest.main()
