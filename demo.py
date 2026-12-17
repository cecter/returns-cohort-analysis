"""Generate a volume shock with identical eventual unit rates every month."""

import csv
from datetime import date, timedelta
from pathlib import Path


def generate(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with (
        (folder / "sales.csv").open("w", newline="", encoding="utf-8") as sales,
        (folder / "returns.csv").open("w", newline="", encoding="utf-8") as events,
    ):
        sell = csv.writer(sales, lineterminator="\n")
        send_back = csv.writer(events, lineterminator="\n")
        sell.writerow(["order_id", "sku", "ordered_on", "units"])
        send_back.writerow(["event_id", "order_id", "sku", "returned_on", "units"])
        for month, volume in enumerate((1, 1, 3, 1), start=1):
            for day in (4, 7, 10, 13, 25):
                sale = date(2025, month, day)
                for i in range(20 * volume):
                    order = f"S{sale:%m%d}-{i:02}"
                    for sku, per_twenty in [("LARCH", 1), ("MAPLE", 3)]:
                        sell.writerow([order, sku, sale, 1])
                        if i % 20 < per_twenty:
                            event = f"R-{order}-{sku}"
                            send_back.writerow([event, order, sku, sale + timedelta(days=28), 1])


if __name__ == "__main__":
    generate(Path(__file__).parent / "data")
