"""Daily cash position per account (native ccy and EUR) from the bank statement.

Treasury runs the morning position off the BANK (what is really there), and
uses the ledger to explain differences. Balances are converted at that day's
ECB reference rate (last fixing carried over weekends)."""
import pandas as pd
from fx import daily_rate_table, to_eur


def daily_position(bank: pd.DataFrame, accounts: pd.DataFrame, rates: pd.DataFrame,
                   start, end) -> pd.DataFrame:
    days = pd.date_range(start, end, freq="D")
    rt = daily_rate_table(rates, start, end)
    out = []
    for _, a in accounts.iterrows():
        flows = (bank[bank["account_id"] == a["account_id"]]
                 .groupby("value_date")["amount"].sum()
                 .reindex(days, fill_value=0.0))
        bal = a["opening"] + flows.cumsum()
        r = rt[rt["ccy"] == a["ccy"]].set_index("date")["rate"].reindex(days)
        out.append(pd.DataFrame({
            "date": days, "account_id": a["account_id"], "ccy": a["ccy"],
            "balance": bal.values.round(2),
            "balance_eur": [round(to_eur(b, x), 2) for b, x in zip(bal.values, r.values)],
            "below_buffer": bal.values < a["min_buffer"],
        }))
    return pd.concat(out, ignore_index=True)
