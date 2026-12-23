"""End-to-end run: reconcile -> cash position -> 13-week forecast -> report."""
from pathlib import Path
import pandas as pd
from fx import load_rates, daily_rate_table
from reconcile import run as reconcile, load
from cash_position import daily_position
from forecast import forecast_account, backtest

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
AS_OF = pd.Timestamp("2026-11-30")


def fmt(x):
    return f"{x:,.0f}"


def main():
    OUT.mkdir(exist_ok=True)
    ledger, bank = load()
    accounts = pd.read_csv(ROOT / "data" / "accounts.csv")
    notices = pd.read_csv(ROOT / "data" / "notices.csv", parse_dates=["value_date"])
    rates = load_rates()

    recon = reconcile(ledger, bank)
    recon.to_csv(OUT / "reconciliation.csv", index=False)
    breaks = recon[recon["status"] != "MATCHED"]

    pos = daily_position(bank, accounts, rates, "2026-07-01", AS_OF)
    pos.to_csv(OUT / "daily_position.csv", index=False)
    today = pos[pos["date"] == AS_OF]

    rate_today = daily_rate_table(rates, AS_OF, AS_OF).set_index("ccy")["rate"]
    fcs, alerts, bts = [], [], []
    for _, a in accounts.iterrows():
        acc = a["account_id"]
        led = ledger[ledger["account_id"] == acc]
        opening = float(today.loc[today["account_id"] == acc, "balance"].iloc[0])
        fc = forecast_account(led[~led["scheduled"]], notices[notices["account_id"] == acc], opening, AS_OF)
        fc.insert(0, "account_id", acc)
        fcs.append(fc)
        low = fc[fc["closing_balance"] < a["min_buffer"]]
        if len(low):
            w = low.iloc[0]
            alerts.append(f"- **{acc}** drops below its {a['ccy']} {fmt(a['min_buffer'])} buffer in week ending "
                          f"{w['week_ending'].date()} (forecast {a['ccy']} {fmt(w['closing_balance'])}). "
                          f"Action: fund it before then (FX transfer or draw on facility).")
        bts.append(backtest(ledger, bank, acc, "2026-10-04"))
    fc_all = pd.concat(fcs, ignore_index=True)
    fc_all.to_csv(OUT / "forecast_13w.csv", index=False)

    L = ["# Treasury cash report (synthetic data)", "",
         f"As of **{AS_OF.date()}**. FX at ECB reference rates (USD {rate_today['USD']:.4f}, GBP {rate_today['GBP']:.4f} per EUR).", "",
         "## 1. Cash position", "", "| Account | Ccy | Balance | EUR equivalent | Below buffer? |", "|---|---|---:|---:|---|"]
    for _, r in today.iterrows():
        L.append(f"| {r['account_id']} | {r['ccy']} | {fmt(r['balance'])} | {fmt(r['balance_eur'])} | {'YES' if r['below_buffer'] else 'no'} |")
    L.append(f"| **Total** | EUR | | **{fmt(today['balance_eur'].sum())}** | |")
    L += ["", "## 2. Bank reconciliation (Jul-Nov)", "",
          f"{len(ledger)} ledger items vs {len(bank)} bank lines. "
          f"{(recon['status']=='MATCHED').sum()} matched first time; {len(breaks)} need attention:", "",
          "| Break type | Count | Net amount | What to do |", "|---|---:|---:|---|"]
    todo = {"TIMING": "No action if it clears within 2 days; chase if older",
            "AMOUNT_MISMATCH": "Check invoice vs payment; raise with AP",
            "MISSING_IN_BANK": "Payment booked but not released: check payment system queue",
            "DUPLICATE_IN_BANK": "Paid twice: request recall from bank / refund from vendor",
            "BANK_ONLY": "Bank charges: book to ledger. Unknown receipts: investigate before booking"}
    for st, g in breaks.groupby("status"):
        net = g["amount_diff"].sum() if st == "AMOUNT_MISMATCH" else g["amount"].sum()
        L.append(f"| {st} | {len(g)} | {fmt(net)} | {todo[st]} |")
    L += ["", "## 3. 13-week liquidity forecast", ""]
    L += ["| Account | Lowest forecast balance | Week ending | Min buffer | Headroom |", "|---|---:|---|---:|---:|"]
    for _, a in accounts.iterrows():
        f = fc_all[fc_all["account_id"] == a["account_id"]]
        lo = f.loc[f["closing_balance"].idxmin()]
        L.append(f"| {a['account_id']} | {a['ccy']} {fmt(lo['closing_balance'])} | {lo['week_ending'].date()} | "
                 f"{fmt(a['min_buffer'])} | {fmt(lo['closing_balance'] - a['min_buffer'])} |")
    L += [""] + (alerts or ["- No account breaches its minimum buffer in the next 13 weeks."])
    L += ["", "Back-test (stand at 4 Oct, forecast 8 weeks, compare with what hit the bank):", "",
          "| Account | Forecast MAE | Naive 'same as last week' MAE | Beats naive? |", "|---|---:|---:|---|"]
    for b in bts:
        L.append(f"| {b['account_id']} | {fmt(b['mae'])} | {fmt(b['naive_mae'])} | {'yes' if b['beats_naive'] else 'NO'} |")
    L += ["", "Caveat: weekly errors are driven by day-to-day payments; the scheduled LP flows are known in advance, "
          "so the method is only as good as the notice calendar."]
    (OUT / "treasury_report.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
