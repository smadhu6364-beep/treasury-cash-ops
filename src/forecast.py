"""13-week cash forecast with an honest back-test.

Method (simple on purpose, and how many treasury teams start):
  weekly net flow = known scheduled flows in that week (LP notices, fee calendar)
                  + baseline for day-to-day payments (trailing 8-week average)
Back-test: stand at an earlier date, forecast the weeks we already know, and
compare with what really hit the bank. If the method can't beat a naive
'same as last week' forecast, we say so.
"""
import numpy as np
import pandas as pd


def weekly(df: pd.DataFrame, col="amount") -> pd.Series:
    return df.set_index("value_date")[col].resample("W-SUN").sum()


def baseline(unsched: pd.DataFrame, as_of, weeks=8) -> float:
    w = weekly(unsched[unsched["value_date"] <= as_of])
    return float(w.tail(weeks).mean()) if len(w) else 0.0


def forecast_account(history_unsched, schedule, opening, as_of, horizon=13):
    """Weekly forecast of closing balance for one account."""
    base = baseline(history_unsched, as_of)
    start = pd.Timestamp(as_of) + pd.Timedelta(days=1)
    idx = pd.date_range(start, periods=horizon, freq="W-SUN")
    sched = (schedule[schedule["value_date"] > as_of]
             .set_index("value_date")["amount"].resample("W-SUN").sum()
             .reindex(idx, fill_value=0.0))
    net = sched + base
    return pd.DataFrame({"week_ending": idx, "scheduled": sched.values.round(2),
                         "baseline": round(base, 2), "net_flow": net.values.round(2),
                         "closing_balance": (opening + net.cumsum()).values.round(2)})


def backtest(ledger: pd.DataFrame, bank: pd.DataFrame, account_id, as_of, horizon=8):
    """Forecast `horizon` weeks from `as_of` using only info known then; score vs bank."""
    led = ledger[ledger["account_id"] == account_id]
    bk = bank[bank["account_id"] == account_id]
    unsched = led[~led["scheduled"]]
    sched = led[led["scheduled"]]
    fc = forecast_account(unsched, sched, 0.0, as_of, horizon)
    actual = weekly(bk[bk["value_date"] > as_of]).reindex(fc["week_ending"], fill_value=0.0)
    last_week = weekly(bk[bk["value_date"] <= as_of]).iloc[-1]
    err = fc["net_flow"].values - actual.values
    naive_err = last_week - actual.values
    return {
        "account_id": account_id, "as_of": str(pd.Timestamp(as_of).date()), "weeks": horizon,
        "mae": round(float(np.abs(err).mean()), 2),
        "naive_mae": round(float(np.abs(naive_err).mean()), 2),
        "beats_naive": bool(np.abs(err).mean() < np.abs(naive_err).mean()),
        "detail": pd.DataFrame({"week_ending": fc["week_ending"], "forecast": fc["net_flow"],
                                "actual": actual.values.round(2), "error": err.round(2)}),
    }
