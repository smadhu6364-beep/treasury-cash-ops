# Treasury cash ops: reconciliation, cash position and 13-week forecast

A small treasury operations toolkit for three fund vehicles (EUR fund, USD SPV, GBP management company).
It does the three jobs a treasury analyst does every morning:

1. **Reconcile** the bank statement against the ledger in SQL and sort every difference into a break type with a next action.
2. **Report the cash position** per account in its own currency and in EUR, at **real ECB reference rates** (ECB Data API).
3. **Forecast liquidity 13 weeks ahead**, flag any account that will fall below its minimum buffer, and **back-test** the forecast against what actually hit the bank.

> All fund, bank and payment data is **synthetic** (seeded, reproducible). The FX rates are real ECB fixings.

## Results (as of 30 Nov 2026)

| | |
|---|---|
| Ledger items vs bank lines | 409 vs 419 |
| Matched first time | 383 |
| Breaks found | 44: 12 timing, 6 amount mismatches, 8 payments not released, 2 duplicate payments, 16 bank-only lines |
| Matcher accuracy vs planted answer key | every planted break found, no false matches (tested) |
| Total cash | EUR 16.0m equivalent across 3 currencies |
| Forecast back-test (8 weeks from 4 Oct) | weekly error EUR 72k vs EUR 2.38m for a "same as last week" forecast |
| Tightest account | GBP ManCo: lowest forecast GBP 797k vs GBP 400k buffer (week ending 28 Feb 2027) |

Full report: [`output/treasury_report.md`](output/treasury_report.md).

## How it works

```
data/            synthetic ledger, bank statement, LP notices; cached ECB rates
sql/reconcile.sql  4-pass matcher (DuckDB): exact -> timing (<=5 days) -> amount mismatch -> leftovers
src/fx.py          ECB API fetch + cache; weekend/holiday rate carry-forward; EUR conversion
src/cash_position.py  daily balance per account from the bank, in native ccy and EUR
src/forecast.py    weekly forecast = scheduled LP flows + 8-week baseline of day-to-day payments; back-test vs naive
src/run.py         runs everything and writes output/
tests/             13 pytest tests, incl. scoring the matcher against the planted answer key
```

**Why the passes are ordered:** strongest evidence first (same reference, amount and date), so a bank line can never be claimed by two ledger items. A duplicate is the second bank posting of the same reference and amount.

**Why the bank, not the ledger, drives the position:** the bank is what you can actually spend. The ledger explains the gap.

**Why a back-test:** a forecast nobody has checked is a guess. The method has to beat the simplest alternative before anyone should trust it.

## Run it

```bash
pip install -r requirements.txt
python src/generate_data.py     # rebuild synthetic data (seed 42)
python src/run.py               # writes output/treasury_report.md + CSVs
python -m pytest -q             # 13 tests
```

## Limits (honest)

- Data is synthetic; real statements (MT940 / camt.053) would need a parser in front of this.
- The baseline is a simple trailing average. It works because the big flows (capital calls, distributions, fees) are noticed in advance; it would be weaker for a business with lumpy unscheduled flows.
- Matching relies on a shared payment reference. Real banks often truncate references, which would need fuzzy matching.

Built with AI coding tools; every number above is produced by the code and checked by the tests.
