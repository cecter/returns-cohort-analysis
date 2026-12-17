"""Audit paired CSV exports and report return rates by order month."""

import argparse
import csv
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from chart import render

ROOT = Path(__file__).resolve().parent


def iso(value: str) -> str:
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("use YYYY-MM-DD")
    return value


def sql(name: str) -> str:
    return (ROOT / f"{name}.sql").read_text(encoding="utf-8")


def load(db: sqlite3.Connection, source: Path, table: str, columns: str) -> None:
    """Fail on the first bad row. A duplicated ID is never silently ignored."""
    names = columns.split()
    # The table name comes from fixed callers. All CSV fields are bound values.
    insert = f"INSERT INTO {table} VALUES ({', '.join('?' for _ in names)})"
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != names:
            raise ValueError(f"{source}: expected columns {columns}")
        for row in rows:
            try:
                if len(row) != len(names):
                    raise ValueError("incorrect column count")
                *ids, day, units = row
                if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", key) for key in ids):
                    raise ValueError("expected simple identifiers")
                if not re.fullmatch("[1-9][0-9]*", units):
                    raise ValueError("units must be positive integers")
                params = (*ids, iso(day), int(units))
                db.execute(insert, params)
            except (ValueError, OverflowError, sqlite3.IntegrityError) as err:
                raise ValueError(f"{source}:{rows.line_num}: {err}") from err


@dataclass(frozen=True)
class Cohort:
    month: str
    sku: str
    sold: int
    returned: int
    open_units: int
    still_returnable: int
    calendar_returns: int

    @property
    def status(self) -> str:
        return "open" if self.open_units else "mature"

    @property
    def observed(self) -> float:
        return self.returned / self.sold

    @property
    def upper(self) -> float:
        return (self.returned + self.still_returnable) / self.sold

    @property
    def calendar_ratio(self) -> float:
        return self.calendar_returns / self.sold

    def record(self):
        return dict(
            **asdict(self), status=self.status,
            observed=f"{self.observed:.6f}", upper=f"{self.upper:.6f}",
            calendar_ratio=f"{self.calendar_ratio:.6f}",
        )


def analyze(
    folder: Path, as_of: str, days: int = 30
) -> tuple[list[Cohort], list[Cohort], dict[str, int]]:
    if type(days) is not int or days < 0:
        raise ValueError("days must be a nonnegative integer")
    params = {"as_of": iso(as_of), "days": days}
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(sql("schema"))
        load(db, folder / "sales.csv", "sales", "order_id sku ordered_on units")
        inconsistent = db.execute("""
            SELECT order_id FROM sales
            GROUP BY order_id
            HAVING MIN(ordered_on) <> MAX(ordered_on)
            LIMIT 1
        """).fetchone()
        if inconsistent:
            raise ValueError(f"{inconsistent[0]}: conflicting order dates across SKUs")
        load(db, folder / "returns.csv", "return_events", "event_id order_id sku returned_on units")
        invalid = db.execute("""
            SELECT s.order_id, s.sku
            FROM sales s JOIN return_events r USING (order_id, sku)
            GROUP BY s.order_id, s.sku
            HAVING MIN(r.returned_on) < s.ordered_on OR SUM(r.units) > s.units
            LIMIT 1
        """).fetchone()
        if invalid:
            raise ValueError(f"{invalid}: returns predate the sale or exceed units sold")
        db.execute(sql("classify"), params)
        query = sql("cohorts")
        rows = [Cohort(*r) for r in db.execute(query, dict(params, by_sku=1))]
        monthly = [Cohort(*r) for r in db.execute(query, dict(params, by_sku=0))]
        if not rows:
            raise ValueError("no eligible sales at this cutoff")
        audit = dict(db.execute("SELECT disposition, SUM(units) FROM classified GROUP BY 1"))
        sold = db.execute(
            "SELECT SUM(units) FROM sales WHERE ordered_on <= :as_of", params
        ).fetchone()[0]
        if any(sum(r.sold for r in group) != sold for group in (rows, monthly)):
            raise RuntimeError("cohort totals do not reconcile with sales")
        counted = audit.get("counted", 0)
        if any(sum(r.returned for r in group) != counted for group in (rows, monthly)):
            raise RuntimeError("cohort totals do not reconcile with the event ledger")
        return rows, monthly, audit


def report(folder: Path, output: Path, as_of: str, days: int) -> dict[str, int]:
    rows, monthly, audit = analyze(folder, as_of, days)
    output.mkdir(exist_ok=True, parents=True)
    for name, records in (("by_sku", rows), ("monthly", monthly)):
        with (output / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=records[0].record(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(r.record() for r in records)
    (output / "cohorts.svg").write_text(render(monthly, as_of, days), encoding="utf-8")
    return audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data")
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--as-of", default="2025-05-15")
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    try:
        audit = report(args.input, args.out, args.as_of, args.days)
    except (ValueError, OSError, csv.Error, sqlite3.Error, OverflowError) as exc:
        parser.error(str(exc))
    groups = ("counted", "late", "future")
    print("Return units  " + "  ·  ".join(f"{k} {audit.get(k, 0)}" for k in groups))
    print(f"Report  {args.out}")
