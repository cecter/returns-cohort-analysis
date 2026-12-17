# Return rates by order cohort

**How can a return rate jump from 3.3% to 30% when customers return exactly the same share of purchases?** In this synthetic shop, sales triple in March and settle back down in April. Every return takes 28 days. Dividing this month's returns by this month's sales mixes two different groups of purchases.

This small Python and SQLite project follows each unit back to its original order, then shows how much the result could still change. Everything runs locally with the Python standard library.

![Synthetic shop on May 15. March's cohort has a 10% rate, while April's rate is between 8% and 28%. Calendar ratios for those months are 3.3% and 30%.](examples/cohorts.svg)

[Monthly totals](examples/monthly.csv) · [SKU breakdown](examples/by_sku.csv) · [SQL query](cohorts.sql) · [Independent checks](tests/test_cohorts.py)

## Run the experiment

Use Python 3.11 or newer with SQLite support. From the project root, run these commands.

```sh
python3 analyze.py --as-of 2025-05-15 --out out/early
python3 analyze.py --as-of 2025-05-25 --out out/final
python3 -m unittest discover -s tests -v
```

Open `cohorts.svg` in each output folder. The same folders contain `monthly.csv` and `by_sku.csv`. Rates in the CSVs are fractions, so `0.100000` means 10%.

| Original month | Units sold | Returns booked that month | Calendar ratio | Cohort on May 15 | Cohort on May 25 |
|---|---:|---:|---:|---:|---:|
| January | 200 | 0 | 0% | 10% | 10% |
| February | 200 | 20 | 10% | 10% | 10% |
| March | 600 | 20 | 3.3% | 10% | 10% |
| April | 200 | 60 | 30% | 8%–28% | 10% |

The 60 units received in April came from March's 600 sales. January starts with zero incoming returns because the simulation starts in January. There are no May sales, so May has no denominator and no row. Its 16 returns through May 15 are included in the April cohort.

The [generator](demo.py) creates two fictional SKUs with different return rates, LARCH at 5% and MAPLE at 15%. The sales mix stays fixed across months. Run `python3 demo.py` to regenerate the two sample files in `data/`.

## How much can April move?

A return counts if it falls between the order date and day 30, inclusive, and has occurred by the end of the snapshot date. The window is configurable with `--days`. Day zero includes same-day returns.

For each original order month and SKU, let $S$ be units sold, $R$ the eligible returns already observed and $U$ the units still within their return window **and** still unreturned. With the sales fixed, the eventual rate must satisfy

$$
\frac{R}{S} \leq p_{\mathrm{final}} \leq \frac{R+U}{S}.
$$

On May 15, April has 200 sales, 16 observed returns and 40 units still eligible. The lower limit is 16/200 = 8%. Even if all 40 come back, the rate can reach only 56/200 = 28%. That already rules out the calendar ratio of 30%. By May 25 the last window has closed and 20 units have come back.

These are **logical bounds**. They carry no probability or confidence level. A month is marked `mature` once every observed sale has reached the cutoff age. A fully returned line can have zero remaining capacity while its window is still open. For a month still taking orders, these bounds apply only to sales observed through the chosen date.

## Try another dataset

Put the two CSVs in a separate local directory and run the command below with your own cutoff. The command writes or replaces the three report files inside the requested output folder.

```sh
python3 analyze.py --input path/to/csvs --days 14 --as-of 2025-06-30 --out out/custom
```

| File | Exact header | Grain |
|---|---|---|
| `sales.csv` | `order_id,sku,ordered_on,units` | One row per order and SKU |
| `returns.csv` | `event_id,order_id,sku,returned_on,units` | One row per unique return event, including partial returns |

Use UTF-8, positive integer quantities and ISO calendar dates in a single business timezone. IDs start with a letter or digit and use ASCII letters, digits, periods, underscores, slashes or hyphens. Use opaque IDs and keep real exports outside the repository.

All SKUs in an order must share one purchase date. The loader rejects conflicting dates, duplicate keys, unmatched returns, returns dated before purchase and cumulative returns above units sold. It validates **all** input rows, including future ones. The analysis uses order and return dates, assumes complete reporting through the snapshot, and ignores the possibility of later corrections or reversals. To reconstruct exactly what someone knew on a past date, use a versioned export from that date.

## Why the joins matter

1. [Validate the ledger](schema.sql). The composite sale key prevents a return on one SKU from attaching to a different line of the same order.
2. [Classify events](classify.sql). The command prints counts of units classified as counted, late or future. A future event stays out of the calculation until its date arrives.
3. [Group returns before joining](cohorts.sql). Two partial returns must leave the original quantity intact. The left join also keeps all sales with zero returns.
4. [Pool counts](analyze.py). Sum units across SKUs before dividing. Both output tables must reconcile with the eligible sales and return ledgers. Rows are keyed by observed sales, so a month or SKU with zero sales has no ratio and no row. The calendar column can exceed 100% and is included only to demonstrate the mismatch.

The [tests](tests/test_cohorts.py) compare SQLite against a separate Python implementation at six cutoffs across four window sizes. They also check partial returns, leap day, sales mix changes, replayed events, bounds that tighten over time and byte-for-byte reproduction of the checked-in examples.

## License

[MIT](LICENSE) © 2026 Cecil Teran.
