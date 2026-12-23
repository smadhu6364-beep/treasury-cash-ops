# Treasury cash report (synthetic data)

As of **2026-11-30**. FX at ECB reference rates (USD 1.0894, GBP 0.8349 per EUR).

## 1. Cash position

| Account | Ccy | Balance | EUR equivalent | Below buffer? |
|---|---|---:|---:|---|
| ACC-EUR-01 | EUR | 9,558,407 | 9,558,407 | no |
| ACC-USD-01 | USD | 5,539,326 | 5,084,750 | no |
| ACC-GBP-01 | GBP | 1,143,171 | 1,369,231 | no |
| **Total** | EUR | | **16,012,388** | |

## 2. Bank reconciliation (Jul-Nov)

409 ledger items vs 419 bank lines. 383 matched first time; 44 need attention:

| Break type | Count | Net amount | What to do |
|---|---:|---:|---|
| AMOUNT_MISMATCH | 6 | 994 | Check invoice vs payment; raise with AP |
| BANK_ONLY | 16 | 121,712 | Bank charges: book to ledger. Unknown receipts: investigate before booking |
| DUPLICATE_IN_BANK | 2 | -96,595 | Paid twice: request recall from bank / refund from vendor |
| MISSING_IN_BANK | 8 | -181,165 | Payment booked but not released: check payment system queue |
| TIMING | 12 | -359,060 | No action if it clears within 2 days; chase if older |

## 3. 13-week liquidity forecast

| Account | Lowest forecast balance | Week ending | Min buffer | Headroom |
|---|---:|---|---:|---:|
| ACC-EUR-01 | EUR 9,148,843 | 2026-12-13 | 2,000,000 | 7,148,843 |
| ACC-USD-01 | USD 3,561,636 | 2027-02-28 | 1,000,000 | 2,561,636 |
| ACC-GBP-01 | GBP 797,422 | 2027-02-28 | 400,000 | 397,422 |

- No account breaches its minimum buffer in the next 13 weeks.

Back-test (stand at 4 Oct, forecast 8 weeks, compare with what hit the bank):

| Account | Forecast MAE | Naive 'same as last week' MAE | Beats naive? |
|---|---:|---:|---|
| ACC-EUR-01 | 71,878 | 2,382,835 | yes |
| ACC-USD-01 | 73,802 | 1,001,767 | yes |
| ACC-GBP-01 | 28,500 | 350,238 | yes |

Caveat: weekly errors are driven by day-to-day payments; the scheduled LP flows are known in advance, so the method is only as good as the notice calendar.